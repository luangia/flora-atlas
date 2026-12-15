"""Import identity, synonyms and distributions from Kew's World Checklist of Vascular Plants.

Only plants listed in data/curated/plants.yaml are read from the 1.4 million names. Every
problem is reported at once, and nothing is saved unless all plants pass.

Run with:  uv run python -m flora_pipeline.ingest.wcvp   (part of `make species`)
"""

from __future__ import annotations

import io
import sys
import unicodedata
import zipfile
from collections.abc import Collection, Iterable, Iterator
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

from flora_pipeline.curate.load import CurationError, read_curated
from flora_pipeline.curate.models import Plant
from flora_pipeline.db import database_url, insert, upsert
from flora_pipeline.ingest.download import fetch_source, load_manifest
from flora_pipeline.ingest.reference import upsert_source

Row = dict[str, str]

# Other published names for the same plant. "Misapplied" is left out: those are names of
# *other* plants that were used for this one by mistake.
SYNONYM_STATUSES = {"Synonym", "Illegitimate", "Invalid", "Orthographic"}

# WCVP text fields worth keeping: column → (topic, how we introduce it).
DESCRIPTIONS = {
    "geographic_area": ("native_range", "Geographic distribution"),
    "lifeform_description": ("characteristics", "Life form"),
    "climate_description": ("habitat", "Habitat type"),
}


@dataclass
class Record:
    """Everything WCVP says about one plant."""

    name: Row
    synonyms: list[Row] = field(default_factory=list)
    distributions: list[Row] = field(default_factory=list)


def _rows(archive: zipfile.ZipFile, member: str) -> Iterator[Row]:
    """Stream one table. Fields are split on '|'; quotes have no special meaning (README)."""
    with archive.open(member) as raw:
        lines = io.TextIOWrapper(raw, "utf-8", newline="\n")
        header = next(lines).rstrip("\r\n").split("|")
        for number, line in enumerate(lines, start=2):
            values = line.rstrip("\r\n").split("|")
            if len(values) != len(header):
                raise ValueError(f"{member}, line {number}: expected {len(header)} fields")
            yield dict(zip(header, values, strict=True))


def read_wcvp(path: Path, ids: Collection[str]) -> dict[str, Record]:
    """Records for the given plant_name_ids. Unknown ids are simply missing from the result."""
    ids = set(ids)
    records: dict[str, Record] = {}
    synonyms: list[Row] = []
    with zipfile.ZipFile(path) as archive:
        for row in _rows(archive, "wcvp_names.csv"):
            if row["plant_name_id"] in ids:
                records[row["plant_name_id"]] = Record(row)
            elif row["accepted_plant_name_id"] in ids and row["taxon_status"] in SYNONYM_STATUSES:
                synonyms.append(row)
        for row in _rows(archive, "wcvp_distribution.csv"):
            if row["plant_name_id"] in records:
                records[row["plant_name_id"]].distributions.append(row)
    for row in synonyms:
        if record := records.get(row["accepted_plant_name_id"]):
            record.synonyms.append(row)
    return records


def find_name(path: Path, name: str) -> list[Row]:
    """Every WCVP row with exactly this name (ignoring case). Homonyms can give several."""
    wanted = " ".join(name.split()).casefold()
    with zipfile.ZipFile(path) as archive:
        rows = _rows(archive, "wcvp_names.csv")
        return [row for row in rows if row["taxon_name"].casefold() == wanted]


def slugify(name: str) -> str:
    """'Isoëtes × brittonii' → 'isoetes-brittonii'"""
    plain = unicodedata.normalize("NFKD", name.replace("×", " "))
    letters = "".join(c if c.isalpha() else " " for c in plain if not unicodedata.combining(c))
    return "-".join(letters.lower().split())


def problems_with(plant: Plant, record: Record | None, known_units: Collection[str]) -> list[str]:
    """The rules every plant in the atlas must meet."""
    if record is None:
        return [f"WCVP has no plant with id {plant.wcvp_id}"]
    name = record.name
    if name["taxon_status"] != "Accepted":
        accepted = name["accepted_plant_name_id"] or "none"
        return [
            f"{name['taxon_name']} ({plant.wcvp_id}) is not an accepted name in WCVP: "
            f"its status is {name['taxon_status']!r} and its accepted id is {accepted}"
        ]
    problems = []
    slugs = {slugify(r["taxon_name"]) for r in (name, *record.synonyms)}
    if plant.slug not in slugs:
        problems.append(
            f"id {plant.wcvp_id} is {name['taxon_name']}, and the slug matches neither that name "
            "nor any synonym. Is it the right plant?"
        )
    units = {d["area_code_l3"] for d in record.distributions} - {""}
    if not units:
        problems.append("WCVP records no distribution units")
    if unknown := units - set(known_units):
        problems.append(f"unknown distribution units: {', '.join(sorted(unknown))}")
    return problems


def _flag(row: Row, column: str) -> bool:
    if row[column] not in {"0", "1"}:
        raise ValueError(f"WCVP {column} should be 0 or 1, not {row[column]!r}")
    return row[column] == "1"


def distribution_details(row: Row) -> tuple[str, str, Row]:
    """(topic, evidence class, distribution row) for one WCVP distribution line."""
    introduced = _flag(row, "introduced")
    doubtful = _flag(row, "location_doubtful")
    # degree_of_establishment stays empty: WCVP does not say cultivated, invasive and so on.
    details = {
        "level3_cod": row["area_code_l3"],
        "establishment_means": "introduced" if introduced else "native",
        "extinct": _flag(row, "extinct"),
        "location_doubtful": doubtful,
    }
    topic = "present_distribution" if introduced else "native_range"
    return topic, "uncertain" if doubtful else "documented", details


def save_plant(
    conn: psycopg.Connection, plant: Plant, record: Record, source_id: int, retrieved: date
) -> None:
    """Replace what WCVP says about a plant. Curated rows and other sources are left alone."""
    name = record.name
    taxon_id = upsert(
        conn,
        "taxon",
        "slug",
        {
            "slug": plant.slug,
            "accepted_name": name["taxon_name"],
            "authorship": name["taxon_authors"] or None,
            "rank": name["taxon_rank"].lower(),
            "family": name["family"],
            "genus": name["genus"],
            "wcvp_id": plant.wcvp_id,
            "ipni_id": name["ipni_id"] or None,
            "gbif_taxon_key": plant.gbif,
            "wikidata_qid": plant.wikidata,
            "source_id": source_id,
        },
    )
    conn.execute(
        "DELETE FROM assertion a WHERE taxon_id = %s AND origin = 'ingested' AND EXISTS "
        "(SELECT FROM citation c WHERE c.assertion_id = a.id AND c.source_id = %s)",
        (taxon_id, source_id),
    )
    conn.execute(
        "DELETE FROM taxon_name WHERE taxon_id = %s AND origin = 'ingested' AND source_id = %s",
        (taxon_id, source_id),
    )

    # The same name can be published twice by different authors; searching needs it once.
    for synonym in sorted({s["taxon_name"] for s in record.synonyms} - {name["taxon_name"]}):
        conn.execute(
            "INSERT INTO taxon_name (taxon_id, name, kind, origin, source_id) "
            "VALUES (%s, %s, 'synonym', 'ingested', %s) ON CONFLICT DO NOTHING",
            (taxon_id, synonym, source_id),
        )

    def assert_(kind: str, topic: str, evidence: str, details: dict) -> None:
        # The dataset is the source and we copy it exactly, so it counts as checked on the day
        # it was retrieved. That verifies "Kew says so", not that Kew is right.
        assertion_id = conn.execute(
            "INSERT INTO assertion (taxon_id, kind, topic, evidence_class, verified_on, origin) "
            "VALUES (%s, %s, %s, %s, %s, 'ingested') RETURNING id",
            (taxon_id, kind, topic, evidence, retrieved),
        ).fetchone()[0]
        insert(conn, kind, details | {"assertion_id": assertion_id})
        insert(
            conn,
            "citation",
            {
                "assertion_id": assertion_id,
                "source_id": source_id,
                "locator": f"plant_name_id {plant.wcvp_id}",
            },
        )

    for row in record.distributions:
        if row["area_code_l3"]:  # a few WCVP rows name only a continent or region
            topic, evidence, details = distribution_details(row)
            assert_("distribution", topic, evidence, details)
    for column, (topic, label) in DESCRIPTIONS.items():
        if text := name[column].strip():
            value = {"wcvp_field": column, "text": text}
            # README: whether the plant's FAMILY has been peer reviewed, not the plant itself.
            value["family_peer_reviewed"] = name["reviewed"] == "Y"
            assert_(
                "claim",
                topic,
                "documented",
                {"statement": f"{label}: {text}", "value": Jsonb(value)},
            )


def import_plants(
    conn: psycopg.Connection,
    plants: Iterable[Plant],
    records: dict[str, Record],
    source_id: int,
    retrieved: date,
) -> list[str]:
    """Make the database match the plant list. Returns the slugs that were removed."""
    plants = list(plants)
    units = {code for (code,) in conn.execute("SELECT level3_cod FROM ref.wgsrpd_l3")}
    if not units:
        raise CurationError("The reference geography isn't loaded. Run `make reference` first.")
    problems = [
        f"{plant.slug}: {problem}"
        for plant in plants
        for problem in problems_with(plant, records.get(plant.wcvp_id), units)
    ]
    if problems:
        raise CurationError("\n".join(problems))

    with conn.transaction():
        removed = conn.execute(
            "DELETE FROM taxon WHERE slug <> ALL(%s) RETURNING slug", ([p.slug for p in plants],)
        ).fetchall()
        for plant in plants:
            save_plant(conn, plant, records[plant.wcvp_id], source_id, retrieved)
    return sorted(slug for (slug,) in removed)


def main() -> int:
    try:
        plants = read_curated().plants
        source = load_manifest()["wcvp"]
        paths, retrieved_at = fetch_source(source)
        records = read_wcvp(paths[0], {p.wcvp_id for p in plants})
        with psycopg.connect(database_url()) as conn:
            source_id = upsert_source(conn, source, retrieved_at)
            removed = import_plants(conn, plants, records, source_id, retrieved_at.date())
    except (CurationError, psycopg.errors.IntegrityConstraintViolation) as exc:
        print(f"Plants could not be imported:\n{exc}", file=sys.stderr)
        return 1

    for plant in plants:
        record = records[plant.wcvp_id]
        native = sum(d["introduced"] == "0" for d in record.distributions)
        print(
            f"{record.name['taxon_name']:<28} {native:>3} native, "
            f"{len(record.distributions) - native:>3} introduced, "
            f"{len(record.synonyms):>3} synonyms"
        )
    if removed:
        print(f"Removed (no longer listed): {', '.join(removed)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
