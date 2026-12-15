"""Write one JSON file and one range file per plant, plus the shared index.

Reads only published (verified) assertions. Files are the same every time the data is.

Run with:  uv run python -m flora_pipeline.export.plants   (part of `make export`)
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from flora_pipeline.db import REPO_ROOT, database_url
from flora_pipeline.export.models import Atlas, Contract, Plant

OUTPUT = REPO_ROOT / "web" / "public" / "atlas"
SCHEMA = REPO_ROOT / "web" / "src" / "generated" / "contract.schema.json"

# Datasets drawn on every map. WCVP is here because it decides which units are drawn.
MAP_SOURCES = (
    "resolve_ecoregions_2017",
    "wcvp",
    "wgsrpd_l3",
    "ne_10m_land",
    "ne_10m_lakes",
    "ne_10m_rivers",
    "ne_10m_admin0_lines",
)


def sources(conn: psycopg.Connection, keys: set[str]) -> list[dict]:
    return (
        conn.cursor(row_factory=dict_row)
        .execute(
            "SELECT key, title, citation, license, license_url, "
            "COALESCE(url, 'https://doi.org/' || doi) AS url "
            "FROM source WHERE key = ANY(%s) ORDER BY citation",
            (list(keys),),
        )
        .fetchall()
    )


def bounds(conn: psycopg.Connection, taxon_id: int) -> tuple[float, float, float, float]:
    """Frame the plant's well-supported regions, or else its recorded range.

    A shape on both sides of 180° would seem to span the world, so measure it with longitudes
    from 0 to 360 as well and keep the narrower box.
    """
    west, south, east, north, west360, east360 = conn.execute(
        """
        WITH homes AS (
            SELECT e.geom FROM home_ecoregion h
            JOIN published_assertion a ON a.id = h.assertion_id
            JOIN ref.resolve_ecoregion e USING (eco_id)
            WHERE a.taxon_id = %(id)s AND a.evidence_class <> 'uncertain'
        ), shown AS (
            SELECT geom FROM homes
            UNION ALL
            SELECT geom FROM native_range WHERE taxon_id = %(id)s AND NOT EXISTS (TABLE homes)
        ), box AS (
            SELECT ST_Extent(geom) AS b, ST_Extent(ST_ShiftLongitude(geom)) AS b360 FROM shown
        )
        SELECT ST_XMin(b), ST_YMin(b), ST_XMax(b), ST_YMax(b), ST_XMin(b360), ST_XMax(b360)
        FROM box
        """,
        {"id": taxon_id},
    ).fetchone()
    if east360 - west360 < east - west:
        west, east = west360, east360
    return tuple(round(v, 3) for v in (west, south, east, north))


def build_plant(conn: psycopg.Connection, slug: str) -> Plant:
    cursor = conn.cursor(row_factory=dict_row)

    def rows(query: str) -> list[dict]:
        return cursor.execute(query, {"id": taxon["id"]}).fetchall()

    taxon = cursor.execute(
        "SELECT t.id, t.slug, t.accepted_name AS name, t.authorship, t.family, p.precision, s.key "
        "FROM taxon t JOIN range_precision p ON p.taxon_id = t.id "
        "JOIN source s ON s.id = t.source_id WHERE t.slug = %s",
        (slug,),
    ).fetchone()
    citations = """
        (SELECT json_agg(json_build_object('source', s.key, 'locator', c.locator,
                                           'stance', c.stance)
                         ORDER BY c.stance DESC, s.key, c.locator)
         FROM citation c JOIN source s ON s.id = c.source_id WHERE c.assertion_id = a.id)
        AS citations"""
    statements = rows(
        f"""
        SELECT a.topic, t.label AS topic_label, c.statement, a.evidence_class AS evidence,
               a.method, {citations}
        FROM published_assertion a JOIN claim c ON c.assertion_id = a.id
        JOIN topic t ON t.key = a.topic
        WHERE a.taxon_id = %(id)s ORDER BY t.sort_order, a.origin, a.evidence_class, c.statement
        """
    )
    regions = rows(
        f"""
        SELECT e.eco_id, e.eco_name AS name, e.biome_name AS biome, h.note,
               a.evidence_class AS evidence, a.method, {citations}
        FROM published_assertion a JOIN home_ecoregion h ON h.assertion_id = a.id
        JOIN ref.resolve_ecoregion e USING (eco_id)
        WHERE a.taxon_id = %(id)s ORDER BY a.evidence_class, e.eco_name
        """
    )
    names = rows(
        "SELECT n.name, n.kind, n.language, s.key FROM taxon_name n "
        "JOIN source s ON s.id = n.source_id WHERE taxon_id = %(id)s ORDER BY n.name, n.language"
    )
    units = rows(
        """
        SELECT w.level3_cod AS code, w.level3_nam AS name, bool_and(d.extinct) AS extinct
        FROM native_unit n JOIN ref.wgsrpd_l3 w USING (level3_cod)
        JOIN published_assertion a ON a.taxon_id = n.taxon_id
        JOIN distribution d ON d.assertion_id = a.id AND d.level3_cod = n.level3_cod
                           AND d.establishment_means = 'native'
        WHERE n.taxon_id = %(id)s GROUP BY 1, 2 ORDER BY 2
        """
    )
    illustrations = rows(
        """
        SELECT i.description, i.kind, i.creator, i.work_title, i.year, i.license, i.license_url,
               s.key AS source
        FROM illustration i JOIN source s ON s.id = i.source_id
        WHERE i.taxon_id = %(id)s AND i.taxon_checked_on IS NOT NULL ORDER BY i.id LIMIT 1
        """
    )
    gaps = rows(
        """
        SELECT k.topic, t.label AS topic_label, c.note,
               CASE k.status WHEN 'undocumented' THEN 'nothing_found' ELSE k.status END AS state,
               COALESCE(k.sources_searched, '{}') AS sources_searched
        FROM knowledge_state k JOIN topic t ON t.key = k.topic
        LEFT JOIN coverage c ON c.taxon_id = k.taxon_id AND c.topic = k.topic
        WHERE k.taxon_id = %(id)s AND k.status <> 'known' ORDER BY k.sort_order
        """
    )
    area = rows("SELECT area_km2 FROM native_range WHERE taxon_id = %(id)s")
    cited = {c["source"] for item in (*statements, *regions) for c in item["citations"]}
    cited |= {taxon["key"]} | {n["key"] for n in names} | {i["source"] for i in illustrations}
    return Plant(
        **{k: taxon[k] for k in ("slug", "name", "authorship", "family", "precision")},
        common_names=[
            {"name": n["name"], "language": n["language"]} for n in names if n["kind"] == "common"
        ],
        synonyms=[n["name"] for n in names if n["kind"] == "synonym"],
        illustration=illustrations[0] if illustrations else None,
        regions=regions,
        recorded_units=units,
        recorded_area_km2=round(area[0]["area_km2"]),
        bounds=bounds(conn, taxon["id"]),
        statements=statements,
        gaps=gaps,
        sources=sources(conn, cited),
    )


def build_range(conn: psycopg.Connection, slug: str) -> str:
    """The recorded range as GeoJSON. Five decimals is about a metre."""
    return conn.execute(
        "SELECT json_build_object('type', 'Feature', 'properties', json_build_object(), "
        "'geometry', ST_AsGeoJSON(geom, 5)::json)::text "
        "FROM native_range JOIN taxon ON id = taxon_id WHERE slug = %s",
        (slug,),
    ).fetchone()[0]


def summary(p: Plant) -> dict:
    english = next((n.name for n in p.common_names if n.language == "en"), None)
    others = {n.name for n in p.common_names} | set(p.synonyms)
    return {
        "slug": p.slug,
        "name": p.name,
        "common_name": english,
        "other_names": sorted(others - {english}),
        "family": p.family,
    }


def export_plants(conn: psycopg.Connection, directory: Path) -> list[Plant]:
    """Write every plant, and remove files of plants that are no longer listed."""
    folder = directory / "plants"
    folder.mkdir(parents=True, exist_ok=True)
    slugs = [s for (s,) in conn.execute("SELECT slug FROM taxon ORDER BY accepted_name")]
    plants = [build_plant(conn, slug) for slug in slugs]
    for old in folder.iterdir():
        old.unlink()
    for plant in plants:
        (folder / f"{plant.slug}.json").write_text(plant.model_dump_json(indent=1))
        (folder / f"{plant.slug}.range.geojson").write_text(build_range(conn, plant.slug))
    atlas = Atlas(
        plants=[summary(p) for p in plants],
        map_sources=sources(conn, set(MAP_SOURCES)),
    )
    (directory / "atlas.json").write_text(atlas.model_dump_json(indent=1))
    return plants


def contract_schema() -> str:
    return json.dumps(Contract.model_json_schema(mode="serialization"), indent=2) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write-schema", action="store_true", help=f"regenerate {SCHEMA.name}")
    if parser.parse_args().write_schema:
        SCHEMA.write_text(contract_schema())
        print(f"Wrote {SCHEMA.name}")
        return
    with psycopg.connect(database_url()) as conn:
        plants = export_plants(conn, OUTPUT)
        hidden = conn.execute(
            "SELECT DISTINCT kind FROM published_assertion "
            "WHERE kind NOT IN ('claim', 'distribution', 'home_ecoregion')"
        ).fetchall()
    print(f"Exported {len(plants)} plants")
    if hidden:
        print(f"Not exported yet: {', '.join(k for (k,) in hidden)}")


if __name__ == "__main__":
    main()
