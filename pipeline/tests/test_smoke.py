"""Stage 1 smoke tests: the environment itself works."""

import os

import geopandas as gpd
import psycopg
import pytest
from shapely.geometry import Point

from flora_pipeline.check import geo_stack_versions, postgis_version


def test_geo_stack_imports():
    versions = geo_stack_versions()
    assert all(versions.values())


def test_reprojection_uses_bundled_proj():
    # Windhoek, Namibia, in lon/lat (EPSG:4326) → an equal-area CRS (EPSG:6933, metres).
    # Proves PROJ's CRS database shipped inside the pyproj wheel.
    gdf = gpd.GeoDataFrame(geometry=[Point(17.08, -22.56)], crs="EPSG:4326")
    projected = gdf.to_crs("EPSG:6933")
    assert projected.crs.axis_info[0].unit_name == "metre"
    assert abs(projected.geometry.x.iloc[0]) > 1_000_000  # metres, not degrees


def _database_url_or_skip() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        pytest.skip("DATABASE_URL not set")
    try:
        with psycopg.connect(url, connect_timeout=2):
            pass
    except psycopg.OperationalError:
        pytest.skip("PostGIS not reachable (run `make db-up`)")
    return url


def test_postgis_reachable():
    url = _database_url_or_skip()
    assert postgis_version(url).startswith("3.")


def test_postgis_point_in_polygon():
    # Our first spatial SQL: is Windhoek inside a 1°×1° box around it?
    url = _database_url_or_skip()
    with psycopg.connect(url) as conn:
        (inside,) = conn.execute(
            "SELECT ST_Within("
            "  ST_SetSRID(ST_MakePoint(17.08, -22.56), 4326),"
            "  ST_MakeEnvelope(16.5, -23.0, 17.5, -22.0, 4326))"
        ).fetchone()
    assert inside is True
