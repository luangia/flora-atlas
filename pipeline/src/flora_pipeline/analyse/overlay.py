"""Cut every plant-recording unit by every ecoregion, once for the whole planet.

Takes about a minute and only runs when the reference geography changed. Each plant's
ecoregions are then a quick sum in the `candidate_ecoregion` view.

Run with:  uv run python -m flora_pipeline.analyse.overlay   (part of `make reference`)
"""

from __future__ import annotations

import argparse

import psycopg
from psycopg.types.json import Jsonb

from flora_pipeline.db import database_url

INPUTS = ("wgsrpd_l3", "resolve_ecoregions_2017")
METHOD = 1  # raise this when the SQL below changes, so existing databases redo the overlay


def current_inputs(conn: psycopg.Connection) -> dict:
    """What the overlay depends on: the exact files loaded, and how we process them."""
    rows = conn.execute(
        "SELECT key, files FROM source WHERE key = ANY(%s)", (list(INPUTS),)
    ).fetchall()
    if len(rows) != len(INPUTS):
        raise RuntimeError("The reference geography isn't loaded. Run `make reference`.")
    files = {key: sorted(f["sha256"] for f in files) for key, files in rows}
    return {"method": METHOD, "files": files}


def is_current(conn: psycopg.Connection, inputs: dict) -> bool:
    row = conn.execute("SELECT inputs FROM ref.overlay_run").fetchone()
    return row is not None and row[0] == inputs


def compute(conn: psycopg.Connection, inputs: dict) -> int:
    """Replace the overlay. Returns the number of unit × ecoregion pairs."""
    with conn.transaction():
        conn.execute("DELETE FROM ref.unit_ecoregion")
        # The index finds pairs whose bounding boxes meet; only those are compared exactly.
        # Ecoregions lying wholly inside a unit needn't be cut at all.
        pairs = conn.execute(
            """
            INSERT INTO ref.unit_ecoregion (level3_cod, eco_id, area_km2)
            SELECT level3_cod, eco_id, area_km2 FROM (
                SELECT w.level3_cod, e.eco_id,
                       CASE WHEN ST_CoveredBy(e.geom, w.geom) THEN e.area_km2
                            ELSE ref.area_km2(
                                ST_CollectionExtract(ST_Intersection(w.geom, e.geom), 3))
                       END AS area_km2
                FROM ref.wgsrpd_l3 w
                JOIN ref.resolve_ecoregion e ON ST_Intersects(w.geom, e.geom)
            ) cut
            WHERE area_km2 > 0
            """
        ).rowcount
        outside = conn.execute("SELECT slug, eco_name FROM home_outside_range").fetchall()
        if outside:
            listing = "; ".join(f"{slug}: {name}" for slug, name in outside)
            raise RuntimeError(f"Home ecoregions are no longer in the recorded range: {listing}")
        conn.execute("DELETE FROM ref.overlay_run")
        conn.execute("INSERT INTO ref.overlay_run (inputs) VALUES (%s)", (Jsonb(inputs),))
    return pairs


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--force", action="store_true", help="redo it even if nothing changed")
    force = parser.parse_args().force
    with psycopg.connect(database_url(), autocommit=True) as conn:
        inputs = current_inputs(conn)
        if is_current(conn, inputs) and not force:
            print(f"{'unit_ecoregion':<20} unchanged, skipped")
            return
        print(f"{'unit_ecoregion':<20} computing, about a minute…", flush=True)
        pairs = compute(conn, inputs)
        conn.execute("ANALYZE ref.unit_ecoregion")
        print(f"{'unit_ecoregion':<20} {pairs:>5} overlaps")


if __name__ == "__main__":
    main()
