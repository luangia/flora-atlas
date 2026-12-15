"""Build the one tile file that every plant's map shares. Needs tippecanoe.

Skipped when the data and settings are unchanged.

Run with:  uv run python -m flora_pipeline.export.tiles   (part of `make export`)
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import psycopg
from psycopg import sql

from flora_pipeline.db import database_url
from flora_pipeline.export.plants import OUTPUT

TILES = OUTPUT / "atlas.pmtiles"
STAMP = OUTPUT / "atlas.pmtiles.inputs.json"
MAX_BYTES = 25 * 1024 * 1024  # Cloudflare Pages' limit for one file

# Tile layer → (table, attributes to keep, source).
LAYERS = {
    "land": ("ne_land", [], "ne_10m_land"),
    "lakes": ("ne_lakes", ["name"], "ne_10m_lakes"),
    "rivers": ("ne_rivers", ["name"], "ne_10m_rivers"),
    "ecoregions": ("resolve_ecoregion", ["eco_id"], "resolve_ecoregions_2017"),
    "borders": ("ne_admin0_lines", ["featurecla"], "ne_10m_admin0_lines"),
}
OPTIONS = [
    "--minimum-zoom=0",
    # Zoom 6 keeps detail to about 150 m. Browsers enlarge it for closer zooms; storing zoom 8
    # as well would make the file four times bigger.
    "--maximum-zoom=6",
    # Simplify more when zoomed out. Higher than 4 made island coasts look angular.
    "--simplification=4",
    "--simplification-at-maximum-zoom=1",
    # Neighbours must keep the same shared border, or gaps appear between them.
    "--no-simplification-of-shared-nodes",
    # Never drop or merge shapes to save space: a plant's only region may be a small one.
    "--no-tiny-polygon-reduction",
    "--no-feature-limit",
    "--no-tile-size-limit",
]


def current_inputs(conn: psycopg.Connection) -> dict:
    keys = [source for _, _, source in LAYERS.values()]
    rows = conn.execute("SELECT key, files FROM source WHERE key = ANY(%s) ORDER BY key", (keys,))
    files = {key: sorted(f["sha256"] for f in files) for key, files in rows}
    return {"files": files, "options": OPTIONS, "layers": {k: v[:2] for k, v in LAYERS.items()}}


def write_layer(conn: psycopg.Connection, table: str, columns: list[str], path: Path) -> None:
    """One GeoJSON feature per line, streamed so 300 MB never sits in memory."""
    properties = sql.SQL(", ").join(
        part for c in columns for part in (sql.Literal(c), sql.Identifier(c))
    )
    query = sql.SQL(
        "SELECT json_build_object('type', 'Feature', "
        "'properties', json_strip_nulls(json_build_object({})), "
        "'geometry', ST_AsGeoJSON(geom, 6)::json)::text FROM {}"
    ).format(properties, sql.Identifier("ref", table))
    with conn.cursor(name="layer") as cursor, path.open("w") as out:
        cursor.itersize = 20
        for (feature,) in cursor.execute(query):
            out.write(feature + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--force", action="store_true", help="rebuild even if nothing changed")
    force = parser.parse_args().force

    with psycopg.connect(database_url()) as conn:
        inputs = json.loads(json.dumps(current_inputs(conn)))
        if not force and TILES.exists() and STAMP.exists():
            if json.loads(STAMP.read_text()) == inputs:
                print("Map tiles unchanged, skipped")
                return 0
        if shutil.which("tippecanoe") is None:
            print("tippecanoe is missing. On a Mac: brew install tippecanoe", file=sys.stderr)
            return 1
        print("Building map tiles, about a minute…", flush=True)
        TILES.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as folder:
            layers = []
            for name, (table, columns, _) in LAYERS.items():
                path = Path(folder, f"{name}.ndjson")
                write_layer(conn, table, columns, path)
                layers.append(f"--named-layer={name}:{path}")
            built = Path(folder, TILES.name)
            command = ["tippecanoe", "--quiet", "--read-parallel", f"--output={built}"]
            subprocess.run([*command, *OPTIONS, *layers], check=True)
            if built.stat().st_size > MAX_BYTES:
                size = built.stat().st_size / 1024**2
                print(f"The tile file is {size:.0f} MB. The limit is 25 MB.", file=sys.stderr)
                return 1
            shutil.copy(built, TILES)
    STAMP.write_text(json.dumps(inputs, indent=1))
    print(f"Map tiles: {TILES.stat().st_size / 1024**2:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
