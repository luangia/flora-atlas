"""Environment smoke check: is the geospatial stack installed, and can we reach PostGIS?

Run with:  uv run python -m flora_pipeline.check
"""

from __future__ import annotations

import os
import sys

import geopandas
import psycopg
import pyogrio
import pyproj
import shapely


def geo_stack_versions() -> dict[str, str]:
    """Versions of the Python libraries and the C libraries bundled inside their wheels."""
    return {
        "geopandas": geopandas.__version__,
        "shapely": shapely.__version__,
        "GEOS (via shapely)": shapely.geos_version_string,
        "pyogrio": pyogrio.__version__,
        "GDAL (via pyogrio)": pyogrio.__gdal_version_string__,
        "pyproj": pyproj.__version__,
        "PROJ (via pyproj)": pyproj.proj_version_str,
    }


def postgis_version(database_url: str) -> str:
    """Ask the database which PostGIS version it is running."""
    with psycopg.connect(database_url, connect_timeout=5) as conn:
        row = conn.execute("SELECT postgis_lib_version()").fetchone()
    assert row is not None
    return row[0]


def main() -> int:
    print("Geospatial Python stack")
    for name, version in geo_stack_versions().items():
        print(f"  {name:<20} {version}")

    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        print("\nDATABASE_URL is not set (copy .env.example to .env, then use `make check`).")
        return 1
    try:
        version = postgis_version(database_url)
    except psycopg.OperationalError as exc:
        print(f"\nCould not connect to PostGIS: {exc}\nIs it running? Try `make db-up`.")
        return 1
    print(f"\nPostGIS reachable      {version}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
