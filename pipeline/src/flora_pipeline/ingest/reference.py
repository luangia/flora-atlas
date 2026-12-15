"""Load the reference geography: download → staging → repair in PostGIS → ref.

Geometry is repaired in PostGIS only. Shapely bundles a different GEOS version, so repairing
in both places could give two slightly different answers.

Run with:  uv run python -m flora_pipeline.ingest.reference [--force]   (or `make reference`)
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

import geopandas as gpd
import psycopg
import sqlalchemy
from psycopg import sql
from psycopg.types.json import Jsonb

from flora_pipeline.db import database_url
from flora_pipeline.ingest.download import Source, fetch_source, load_manifest


@dataclass(frozen=True)
class Layer:
    source_key: str
    table: str  # in both `staging` and `ref`
    key: str  # primary key column in `ref`
    columns: dict[str, str]  # ref column -> SQL expression over the staging row
    polygonal: bool = True
    exclude: str | None = None  # SQL condition for source rows we deliberately leave out


# `sid` is the row number in the source file, added when staging.
LAYERS = (
    Layer(
        "wgsrpd_l3",
        "wgsrpd_l3",
        "level3_cod",
        {c: c for c in ("level3_cod", "level3_nam", "level2_cod", "level1_cod")},
    ),
    Layer(
        "resolve_ecoregions_2017",
        "resolve_ecoregion",
        "eco_id",
        {
            "eco_id": "eco_id",
            "eco_name": "eco_name",
            # "Rock and Ice" carries Tundra's number (11) but the name "N/A": not a biome.
            "biome_num": "CASE WHEN biome_name <> 'N/A' THEN biome_num END",
            "biome_name": "NULLIF(biome_name, 'N/A')",
            "realm": "NULLIF(realm, 'N/A')",
        },
    ),
    Layer(
        "ne_10m_land",
        "ne_land",
        "id",
        {"id": "sid", "featurecla": "featurecla", "min_zoom": "min_zoom"},
        # A fictional square at 0,0 that cartographers use to catch bad coordinates.
        exclude="featurecla = 'Null island'",
    ),
    Layer(
        "ne_10m_lakes",
        "ne_lakes",
        "id",
        {"id": "sid", "featurecla": "featurecla", "name": "name", "min_zoom": "min_zoom"},
    ),
    Layer(
        "ne_10m_rivers",
        "ne_rivers",
        "id",
        {"id": "sid", "featurecla": "featurecla", "name": "name", "min_zoom": "min_zoom"},
        polygonal=False,
    ),
    Layer(
        "ne_10m_admin0_lines",
        "ne_admin0_lines",
        "id",
        {"id": "sid", "featurecla": "featurecla", "min_zoom": "min_zoom"},
        polygonal=False,
    ),
)


def to_wgs84(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Return the data in EPSG:4326. Refuses to guess a missing CRS."""
    if gdf.crs is None:
        raise ValueError("Layer has no CRS (missing .prj?). Refusing to guess.")
    if gdf.crs.to_epsg() == 4326:
        return gdf
    return gdf.to_crs(4326)


def stage(paths: list[Path], layer: Layer, engine: sqlalchemy.Engine) -> None:
    """Copy the file into staging exactly as delivered, plus a row number."""
    path = next(p for p in paths if p.suffix in {".zip", ".shp"})
    gdf = to_wgs84(gpd.read_file(path))
    gdf.columns = [c.lower() for c in gdf.columns]
    gdf = gdf.rename_geometry("geom")
    gdf.insert(0, "sid", range(1, len(gdf) + 1))
    gdf.to_postgis(layer.table, engine, schema="staging", if_exists="replace", chunksize=100)


def upsert_source(conn: psycopg.Connection, source: Source, retrieved_at: datetime) -> int:
    values = asdict(source)
    values["files"] = Jsonb(values["files"])
    values["retrieved_at"] = retrieved_at
    names = list(values)
    query = sql.SQL(
        "INSERT INTO source ({cols}) VALUES ({vals}) "
        "ON CONFLICT (key) DO UPDATE SET {sets}, loaded_at = now() RETURNING id"
    ).format(
        cols=sql.SQL(", ").join(map(sql.Identifier, names)),
        vals=sql.SQL(", ").join(map(sql.Placeholder, names)),
        sets=sql.SQL(", ").join(
            sql.SQL("{0} = EXCLUDED.{0}").format(sql.Identifier(n)) for n in names
        ),
    )
    return conn.execute(query, values).fetchone()[0]


def promote(conn: psycopg.Connection, layer: Layer, source_id: int) -> tuple[int, int]:
    """Repair and copy staging rows into ref. Returns (rows loaded, rows repaired)."""
    staging = sql.Identifier("staging", layer.table)
    ref = sql.Identifier("ref", layer.table)
    if layer.exclude:
        conn.execute(sql.SQL("DELETE FROM {} WHERE {}").format(staging, sql.SQL(layer.exclude)))
    conn.execute(
        "CREATE TEMP TABLE repaired "
        "(sid integer PRIMARY KEY, reason text, area_before float8, geom geometry)"
    )
    if layer.polygonal:
        # Repair once and keep the result: this is by far the slowest step. Repair can leave
        # stray lines and points behind, so keep only the polygons (type 3).
        conn.execute(
            sql.SQL(
                "INSERT INTO repaired SELECT sid, ST_IsValidReason(geom), ST_Area(geom), "
                "ST_CollectionExtract(ST_MakeValid(geom, 'method=structure'), 3) "
                "FROM {} WHERE NOT ST_IsValid(geom)"
            ).format(staging)
        )
    conn.execute("DELETE FROM ref.geometry_repair WHERE layer = %s", (layer.table,))
    repairs = conn.execute(
        sql.SQL(
            "INSERT INTO ref.geometry_repair (layer, feature_key, reason, area_before, area_after) "
            "SELECT {layer}, ({key})::text, r.reason, r.area_before, ST_Area(r.geom) "
            "FROM repaired r JOIN {staging} s USING (sid)"
        ).format(
            layer=sql.Literal(layer.table),
            key=sql.SQL(layer.columns[layer.key]),
            staging=staging,
        )
    ).rowcount

    # Update in place, then remove rows the source no longer has. Species distributions point
    # at these rows, so PostgreSQL refuses to remove one that is still in use.
    key_expr = sql.SQL(layer.columns[layer.key])
    columns = [*layer.columns, "source_id", "geom"]
    loaded = conn.execute(
        sql.SQL(
            "INSERT INTO {ref} ({cols}) "
            "SELECT {exprs}, {source_id}, ST_Multi(COALESCE(r.geom, s.geom)) "
            "FROM {staging} s LEFT JOIN repaired r USING (sid) "
            "ON CONFLICT ({key}) DO UPDATE SET {sets}"
        ).format(
            ref=ref,
            cols=sql.SQL(", ").join(map(sql.Identifier, columns)),
            exprs=sql.SQL(", ").join(map(sql.SQL, layer.columns.values())),
            source_id=sql.Literal(source_id),
            staging=staging,
            key=sql.Identifier(layer.key),
            sets=sql.SQL(", ").join(
                sql.SQL("{0} = EXCLUDED.{0}").format(sql.Identifier(c)) for c in columns
            ),
        )
    ).rowcount
    conn.execute(
        sql.SQL("DELETE FROM {} WHERE {} NOT IN (SELECT {} FROM {})").format(
            ref, sql.Identifier(layer.key), key_expr, staging
        )
    )
    conn.execute("DROP TABLE repaired")
    conn.execute(sql.SQL("DROP TABLE {}").format(staging))
    return loaded, repairs


def already_loaded(conn: psycopg.Connection, source: Source) -> bool:
    row = conn.execute("SELECT files FROM source WHERE key = %s", (source.key,)).fetchone()
    return row is not None and row[0] == [asdict(f) for f in source.files]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--force", action="store_true", help="reload layers already loaded")
    force = parser.parse_args().force

    url = database_url()
    engine = sqlalchemy.create_engine(url.replace("postgresql://", "postgresql+psycopg://", 1))
    manifest = load_manifest()

    with psycopg.connect(url, autocommit=True) as conn:
        for layer in LAYERS:
            source = manifest[layer.source_key]
            paths, retrieved_at = fetch_source(source)
            if already_loaded(conn, source) and not force:
                print(f"{layer.table:<20} unchanged, skipped")
                continue
            stage(paths, layer, engine)
            with conn.transaction():  # provenance and data land together, or not at all
                source_id = upsert_source(conn, source, retrieved_at)
                loaded, repaired = promote(conn, layer, source_id)
            conn.execute(sql.SQL("ANALYZE {}").format(sql.Identifier("ref", layer.table)))
            print(f"{layer.table:<20} {loaded:>5} features, {repaired} repaired")


if __name__ == "__main__":
    main()
