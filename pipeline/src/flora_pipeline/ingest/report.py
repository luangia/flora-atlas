"""Summarise the loaded reference geography.   (`make reference-report`)"""

from __future__ import annotations

import psycopg
from psycopg import sql

from flora_pipeline.db import database_url
from flora_pipeline.ingest.reference import LAYERS

REVIEW_THRESHOLD_PCT = 0.1
NAMES = {"wgsrpd_l3": "level3_nam", "resolve_ecoregion": "eco_name"}


def main() -> None:
    with psycopg.connect(database_url()) as conn:
        print("Layers")
        for layer in LAYERS:
            count, version, licence = conn.execute(
                sql.SQL(
                    "SELECT (SELECT count(*) FROM {}), version, license FROM source WHERE key = %s"
                ).format(sql.Identifier("ref", layer.table)),
                (layer.source_key,),
            ).fetchone() or (0, "not loaded", "")
            print(f"  {layer.table:<20} {count:>5}  {version} · {licence}")

        print(f"\nRepairs that changed area by more than {REVIEW_THRESHOLD_PCT}% (review these)")
        flagged = conn.execute(
            "SELECT layer, feature_key, area_change_pct, reason FROM ref.geometry_repair "
            "WHERE area_change_pct IS NULL OR area_change_pct > %s ORDER BY 3 DESC",
            (REVIEW_THRESHOLD_PCT,),
        ).fetchall()
        for table, key, pct, reason in flagged:
            print(f"  {table} {key}: {pct}%  {reason}")
        total = conn.execute("SELECT count(*) FROM ref.geometry_repair").fetchone()[0]
        print(f"  {len(flagged)} of {total} repairs flagged")

        print("\nFeatures spanning or passing the 180° line (handle in Stages 5 and 6)")
        for table, name in NAMES.items():
            rows = conn.execute(
                sql.SQL(
                    "SELECT {name} FROM {table} WHERE ST_XMax(geom) - ST_XMin(geom) > 180 "
                    "OR ST_XMin(geom) < -180 OR ST_XMax(geom) > 180 ORDER BY 1"
                ).format(name=sql.Identifier(name), table=sql.Identifier("ref", table))
            ).fetchall()
            print(f"  {table}: {', '.join(r[0] for r in rows)}")


if __name__ == "__main__":
    main()
