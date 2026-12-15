"""Show each plant's recorded range in terms of natural regions.   (`make ranges`)"""

from __future__ import annotations

import psycopg

from flora_pipeline.db import database_url

EXPLAIN = {
    "narrowed": "research names its ecoregions",
    "single": "only one ecoregion is possible",
    "broad": "many are possible, none researched: don't read the list as its habitat",
    "unknown": "no recorded native range, or no ecoregions overlap it",
}


def main() -> None:
    with psycopg.connect(database_url()) as conn:
        plants = conn.execute(
            "SELECT p.*, r.units, r.area_km2, (SELECT c.statement FROM claim c "
            "  JOIN assertion a ON a.id = c.assertion_id WHERE a.taxon_id = p.taxon_id "
            "  AND c.value->>'wcvp_field' = 'geographic_area') "
            "FROM range_precision p LEFT JOIN native_range r USING (taxon_id) ORDER BY slug"
        ).fetchall()
        for taxon, slug, precision, _, count, slivers, outside, units, area, words in plants:
            print(f"\n{slug}: {precision} ({EXPLAIN[precision]})")
            if units is None:
                continue
            print(f"  Recorded in {', '.join(units)}: {area:,.0f} km²")
            if words:
                print(f"  Kew: {words.removeprefix('Geographic distribution: ')}")
            print(
                f"  Candidate ecoregions: {count}. Slivers ignored: {slivers}. "
                f"Outside every ecoregion: {outside:.1%}"
            )
            rows = conn.execute(
                "SELECT eco_name, overlap_km2, share_of_range, EXISTS ("
                "  SELECT FROM home_ecoregion h "
                "  JOIN published_assertion a ON a.id = h.assertion_id "
                "  WHERE a.taxon_id = c.taxon_id AND h.eco_id = c.eco_id) AS is_home "
                "FROM candidate_ecoregion c WHERE taxon_id = %s AND NOT is_sliver "
                "ORDER BY is_home DESC, eco_name",
                (taxon,),
            )
            for name, km2, share, is_home in rows:
                print(f"    {'★' if is_home else ' '} {name:<58} {km2:>11,.0f} km² {share:>6.1%}")
    print("\n★ home ecoregion, from research. The others only lie inside the recorded units.")


if __name__ == "__main__":
    main()
