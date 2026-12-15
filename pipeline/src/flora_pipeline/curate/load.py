"""Validate curated YAML and load it into PostGIS.

The YAML is the truth: loading a species replaces everything curated about it in a single
transaction, and leaves rows imported from datasets (origin = 'ingested') alone.

    uv run python -m flora_pipeline.curate.load --check    (`make validate`, no database)
    uv run python -m flora_pipeline.curate.load            (`make curate`)
"""

from __future__ import annotations

import argparse
import difflib
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import psycopg
import yaml
from psycopg import sql
from psycopg.types.json import Jsonb
from pydantic import TypeAdapter, ValidationError

from flora_pipeline.curate.dates import year_bounds
from flora_pipeline.curate.models import (
    Assertion,
    Claim,
    ConservationAssessment,
    Distribution,
    HistoricalEvent,
    HomeEcoregion,
    Interaction,
    Plant,
    Reference,
    Species,
)
from flora_pipeline.db import REPO_ROOT, database_url, insert, upsert
from flora_pipeline.ingest.download import load_manifest

CURATED_DIR = REPO_ROOT / "data" / "curated"
PLANTS = "plants.yaml"
BIBLIOGRAPHY = "bibliography.yaml"
SCHEMA_FILE = "species.schema.json"


class CurationError(Exception):
    """Curated files are invalid. The message lists every problem found."""


@dataclass(frozen=True)
class Curated:
    plants: list[Plant]
    bibliography: list[Reference]
    species: dict[str, Species]  # by slug; plants without a file are simply not researched yet


# --- Gate 1: files --------------------------------------------------------------------------


def _problems(path: Path, error: ValidationError) -> list[str]:
    lines = []
    for e in error.errors():
        where = ".".join(str(part) for part in e["loc"]) or "file"
        hint = " (put the value in quotes)" if e["type"] == "string_type" else ""
        lines.append(f"{path.name}: {where}: {e['msg'].removeprefix('Value error, ')}{hint}")
    return lines


def read_curated(directory: Path = CURATED_DIR) -> Curated:
    """Parse and cross-check every curated file, reporting all problems at once."""
    problems: list[str] = []

    def parse(path: Path, kind: Any) -> Any:
        try:
            return TypeAdapter(kind).validate_python(yaml.safe_load(path.read_text()) or [])
        except yaml.YAMLError as exc:
            problems.append(f"{path.name}: not valid YAML: {exc}")
        except ValidationError as exc:
            problems.extend(_problems(path, exc))
        return None

    plants = parse(directory / PLANTS, list[Plant])
    for field in ("slug", "wcvp_id", "gbif", "wikidata"):
        values = [v for p in plants or [] if (v := getattr(p, field)) is not None]
        for value in sorted({v for v in values if values.count(v) > 1}):
            problems.append(f"{PLANTS}: {field} {value} is listed twice")

    bib_path = directory / BIBLIOGRAPHY
    bibliography = (parse(bib_path, list[Reference]) if bib_path.exists() else []) or []
    datasets = set(load_manifest())
    keys = [r.key for r in bibliography]
    for key in sorted({k for k in keys if keys.count(k) > 1 or k in datasets}):
        problems.append(f"{BIBLIOGRAPHY}: key {key!r} is already used")
    known = datasets | set(keys)

    species = {}
    for path in sorted(directory.glob("*.yaml")):
        if path.name in {PLANTS, BIBLIOGRAPHY} or (item := parse(path, Species)) is None:
            continue
        if plants is not None and path.stem not in {p.slug for p in plants}:
            problems.append(f"{path.name}: no plant has the slug {path.stem!r} in {PLANTS}")
        for key in sorted(item.cited_sources() - known):
            problems.append(f"{path.name}: unknown source {key!r} (add it to {BIBLIOGRAPHY})")
        species[path.stem] = item

    if problems:
        raise CurationError("\n".join(problems))
    return Curated(plants, bibliography, species)


# --- Gate 2: database -----------------------------------------------------------------------


def load_reference(conn: psycopg.Connection, ref: Reference) -> int:
    row = ref.model_dump(exclude={"retrieved_on"}) | {"retrieved_at": ref.retrieved_on}
    return upsert(conn, "source", "key", row)


def _ecoregion_id(conn: psycopg.Connection, name: str) -> int:
    ids = dict(conn.execute("SELECT eco_name, eco_id FROM ref.resolve_ecoregion").fetchall())
    if name in ids:
        return ids[name]
    close = difflib.get_close_matches(name, ids, n=3)
    hint = f" Did you mean: {'; '.join(close)}?" if close else ""
    raise CurationError(f"RESOLVE has no ecoregion called {name!r}.{hint}")


def _details(conn: psycopg.Connection, item: Assertion) -> tuple[str, dict[str, Any]]:
    """The detail table for an assertion, and its row."""
    if isinstance(item, HomeEcoregion):
        return "home_ecoregion", {"eco_id": _ecoregion_id(conn, item.name), "note": item.note}
    if isinstance(item, HistoricalEvent):
        bounds = year_bounds(item.date) if item.date else (None, None, False)
        place = item.place
        has_point = place is not None and place.lon is not None
        return "historical_event", {
            "event_type": item.event_type,
            "narrative": item.narrative,
            "date_edtf": item.date,
            "year_earliest": bounds[0],
            "year_latest": bounds[1],
            "date_approximate": bounds[2],
            "place_name": place.name if place else None,
            "place_geom": f"SRID=4326;POINT({place.lon} {place.lat})" if has_point else None,
            "place_precision_km": place.precision_km if place else None,
        }
    tables = {
        Claim: "claim",
        Interaction: "interaction",
        Distribution: "distribution",
        ConservationAssessment: "conservation_assessment",
    }
    row = item.model_dump(exclude=set(Assertion.model_fields) | {"topic"})
    if isinstance(item, Claim):
        row["value"] = Jsonb(item.value) if item.value is not None else None
    return tables[type(item)], row


def load_species(conn: psycopg.Connection, slug: str, species: Species) -> None:
    """Replace everything curated about one plant. An empty Species clears it."""
    with conn.transaction():
        row = conn.execute("SELECT id FROM taxon WHERE slug = %s", (slug,)).fetchone()
        if row is None:
            raise CurationError(f"{slug}: not in the database yet. Run `make species`.")
        taxon_id = row[0]
        source_ids = dict(conn.execute("SELECT key, id FROM source").fetchall())
        missing = species.cited_sources() - set(source_ids)
        if missing:
            raise CurationError(
                f"{slug}: sources not in the database: {', '.join(sorted(missing))}. "
                "If they are datasets, load them first (`make reference` or `make species`)."
            )

        for table in ("assertion", "taxon_name"):
            conn.execute(
                sql.SQL("DELETE FROM {} WHERE taxon_id = %s AND origin = 'curated'").format(
                    sql.Identifier(table)
                ),
                (taxon_id,),
            )
        for table in ("illustration", "coverage"):
            conn.execute(
                sql.SQL("DELETE FROM {} WHERE taxon_id = %s").format(sql.Identifier(table)),
                (taxon_id,),
            )

        owner = {"taxon_id": taxon_id}
        for name in species.names:
            row = name.model_dump(exclude={"source"})
            row |= owner | {"origin": "curated", "source_id": source_ids[name.source]}
            insert(conn, "taxon_name", row)
        for image in species.illustrations:
            row = image.model_dump(exclude={"source"})
            insert(conn, "illustration", row | owner | {"source_id": source_ids[image.source]})
        for item in species.coverage:
            insert(conn, "coverage", item.model_dump() | owner)

        for item in species.assertions():
            table, details = _details(conn, item)
            assertion_id = conn.execute(
                "INSERT INTO assertion "
                "(taxon_id, kind, topic, evidence_class, method, verified_on, origin) "
                "VALUES (%s, %s, %s, %s, %s, %s, 'curated') RETURNING id",
                (taxon_id, table, item.topic, item.evidence, item.method, item.verified_on),
            ).fetchone()[0]
            insert(conn, table, details | {"assertion_id": assertion_id})
            for c in item.citations:
                insert(
                    conn,
                    "citation",
                    {
                        "assertion_id": assertion_id,
                        "source_id": source_ids[c.source],
                        "locator": c.locator,
                        "stance": c.stance,
                    },
                )

        # Curated coverage can also clash with imported rows, which the files can't show.
        clashes = conn.execute(
            "SELECT topic FROM knowledge_state WHERE taxon_id = %s AND status = 'inconsistent'",
            (taxon_id,),
        ).fetchall()
        if clashes:
            topics = ", ".join(t for (t,) in clashes)
            raise CurationError(f"{slug}: coverage contradicts the database: {topics}")
        # Run the deferred checks now, so an error names this species.
        try:
            conn.execute("SET CONSTRAINTS ALL IMMEDIATE")
        except psycopg.errors.IntegrityConstraintViolation as exc:
            raise CurationError(exc.diag.message_primary) from exc
        conn.execute("SET CONSTRAINTS ALL DEFERRED")


def species_schema() -> str:
    """JSON Schema for species files, so editors can autocomplete and check them."""
    return json.dumps(Species.model_json_schema(), indent=2) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="validate files only")
    parser.add_argument("--write-schema", action="store_true", help=f"regenerate {SCHEMA_FILE}")
    args = parser.parse_args()

    if args.write_schema:
        (CURATED_DIR / SCHEMA_FILE).write_text(species_schema())
        print(f"Wrote {SCHEMA_FILE}")
        return 0
    try:
        curated = read_curated()
        found = (
            f"{len(curated.plants)} plants ({len(curated.species)} researched), "
            f"{len(curated.bibliography)} references"
        )
        if args.check:
            print(f"Curated files are valid: {found}")
            return 0
        with psycopg.connect(database_url(), autocommit=True) as conn, conn.transaction():
            for reference in curated.bibliography:
                load_reference(conn, reference)
            for plant in curated.plants:
                load_species(conn, plant.slug, curated.species.get(plant.slug, Species()))
    except CurationError as exc:
        print(f"Curated content has problems:\n{exc}", file=sys.stderr)
        return 1
    print(f"Loaded {found}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
