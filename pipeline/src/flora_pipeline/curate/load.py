"""Validate curated YAML and load it into PostGIS.

The YAML is the truth: loading a species replaces everything curated about it in a single
transaction, and leaves rows imported from datasets (origin = 'ingested') alone.

    uv run python -m flora_pipeline.curate.load --check    (`make validate`, no database)
    uv run python -m flora_pipeline.curate.load            (`make curate`)
"""

from __future__ import annotations

import argparse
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
    Interaction,
    Reference,
    Species,
)
from flora_pipeline.db import REPO_ROOT, database_url
from flora_pipeline.ingest.download import load_manifest

CURATED_DIR = REPO_ROOT / "data" / "curated"
BIBLIOGRAPHY = "bibliography.yaml"
SCHEMA_FILE = "species.schema.json"


class CurationError(Exception):
    """Curated files are invalid. The message lists every problem found."""


@dataclass(frozen=True)
class Curated:
    bibliography: list[Reference]
    species: list[Species]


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

    bib_path = directory / BIBLIOGRAPHY
    bibliography = (parse(bib_path, list[Reference]) if bib_path.exists() else []) or []
    datasets = set(load_manifest())
    keys = [r.key for r in bibliography]
    for key in sorted({k for k in keys if keys.count(k) > 1 or k in datasets}):
        problems.append(f"{BIBLIOGRAPHY}: key {key!r} is already used")
    known = datasets | set(keys)

    species = []
    for path in sorted(directory.glob("*.yaml")):
        if path.name == BIBLIOGRAPHY or (item := parse(path, Species)) is None:
            continue
        if item.taxon.slug != path.stem:
            problems.append(
                f"{path.name}: taxon.slug is {item.taxon.slug!r}; it must match the file"
            )
        for key in sorted(item.cited_sources() - known):
            problems.append(f"{path.name}: unknown source {key!r} (add it to {BIBLIOGRAPHY})")
        species.append(item)

    if problems:
        raise CurationError("\n".join(problems))
    return Curated(bibliography, species)


# --- Gate 2: database -----------------------------------------------------------------------


def _insert(conn: psycopg.Connection, table: str, row: dict[str, Any]) -> None:
    conn.execute(
        sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
            sql.Identifier(table),
            sql.SQL(", ").join(map(sql.Identifier, row)),
            sql.SQL(", ").join(map(sql.Placeholder, row)),
        ),
        row,
    )


def _upsert(conn: psycopg.Connection, table: str, key: str, row: dict[str, Any]) -> int:
    """Insert a row, or update the one with the same key. Returns its id, which stays stable."""
    query = sql.SQL(
        "INSERT INTO {table} ({cols}) VALUES ({vals}) "
        "ON CONFLICT ({key}) DO UPDATE SET {sets} RETURNING id"
    ).format(
        table=sql.Identifier(table),
        cols=sql.SQL(", ").join(map(sql.Identifier, row)),
        vals=sql.SQL(", ").join(map(sql.Placeholder, row)),
        key=sql.Identifier(key),
        sets=sql.SQL(", ").join(
            sql.SQL("{0} = EXCLUDED.{0}").format(sql.Identifier(c)) for c in row
        ),
    )
    return conn.execute(query, row).fetchone()[0]


def load_reference(conn: psycopg.Connection, ref: Reference) -> int:
    row = ref.model_dump(exclude={"retrieved_on"}) | {"retrieved_at": ref.retrieved_on}
    return _upsert(conn, "source", "key", row)


def _details(item: Assertion) -> tuple[str, dict[str, Any]]:
    """The detail table for an assertion, and its row."""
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


def load_species(conn: psycopg.Connection, species: Species) -> int:
    """Replace everything curated about one species. Returns its taxon id."""
    with conn.transaction():
        source_ids = dict(conn.execute("SELECT key, id FROM source").fetchall())
        missing = species.cited_sources() - set(source_ids)
        if missing:
            raise CurationError(
                f"{species.taxon.slug}: sources not in the database: {', '.join(sorted(missing))}. "
                "If they are datasets, load them first (`make reference`)."
            )

        row = species.taxon.model_dump(exclude={"source"})
        row["source_id"] = source_ids[species.taxon.source]
        taxon_id = _upsert(conn, "taxon", "slug", row)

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
            _insert(conn, "taxon_name", row)
        for image in species.illustrations:
            row = image.model_dump(exclude={"source"})
            _insert(conn, "illustration", row | owner | {"source_id": source_ids[image.source]})
        for item in species.coverage:
            _insert(conn, "coverage", item.model_dump() | owner)

        for item in species.assertions():
            table, details = _details(item)
            assertion_id = conn.execute(
                "INSERT INTO assertion "
                "(taxon_id, kind, topic, evidence_class, method, verified_on, origin) "
                "VALUES (%s, %s, %s, %s, %s, %s, 'curated') RETURNING id",
                (taxon_id, table, item.topic, item.evidence, item.method, item.verified_on),
            ).fetchone()[0]
            _insert(conn, table, details | {"assertion_id": assertion_id})
            for c in item.citations:
                _insert(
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
            raise CurationError(
                f"{species.taxon.slug}: coverage contradicts the database: {topics}"
            )
        # Run the deferred completeness checks now, so an error names this species.
        conn.execute("SET CONSTRAINTS ALL IMMEDIATE")
        conn.execute("SET CONSTRAINTS ALL DEFERRED")
    return taxon_id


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
        found = f"{len(curated.species)} species, {len(curated.bibliography)} references"
        if args.check:
            print(f"Curated files are valid: {found}")
            return 0
        with psycopg.connect(database_url(), autocommit=True) as conn, conn.transaction():
            for reference in curated.bibliography:
                load_reference(conn, reference)
            for species in curated.species:
                load_species(conn, species)
    except CurationError as exc:
        print(f"Curated content has problems:\n{exc}", file=sys.stderr)
        return 1
    print(f"Loaded {found}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
