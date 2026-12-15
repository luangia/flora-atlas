"""Stage 2 acceptance tests. Those using `ref_db` need `make reference` to have run."""

from dataclasses import replace

import geopandas as gpd
import pytest
from psycopg import errors, sql
from shapely.geometry import Point

from flora_pipeline.db import migrate
from flora_pipeline.ingest.download import load_manifest
from flora_pipeline.ingest.reference import LAYERS, Layer, promote, to_wgs84, upsert_source

POINT = "ST_SetSRID(ST_MakePoint(%s, %s), 4326)"
layers = pytest.mark.parametrize("layer", LAYERS, ids=lambda layer: layer.table)


def ref_table(layer: Layer) -> sql.Identifier:
    return sql.Identifier("ref", layer.table)


# --- CRS handling -------------------------------------------------------------------------


def test_missing_crs_is_refused():
    with pytest.raises(ValueError, match="no CRS"):
        to_wgs84(gpd.GeoDataFrame(geometry=[Point(0, 0)]))


def test_other_crs_is_reprojected_not_relabelled():
    mercator = gpd.GeoDataFrame(geometry=[Point(15.04, -23.56)], crs=4326).to_crs(3857)
    point = to_wgs84(mercator).geometry.iloc[0]
    assert (point.x, point.y) == pytest.approx((15.04, -23.56))


# --- Migrations and repair ----------------------------------------------------------------


def test_failed_migration_leaves_nothing_behind(db, tmp_path):
    (tmp_path / "9999_broken.sql").write_text("CREATE TABLE half_done (id int); SELECT 1/0;")
    with pytest.raises(errors.DivisionByZero):
        migrate(db, tmp_path)
    assert db.execute("SELECT to_regclass('half_done')").fetchone()[0] is None


def test_bow_tie_is_repaired_and_logged(ref_db):
    """A polygon that crosses itself becomes two triangles, and the repair is recorded."""
    layer = next(x for x in LAYERS if x.table == "ne_land")
    ref_db.execute(
        "CREATE TABLE staging.ne_land AS SELECT 1 AS sid, 'Land' AS featurecla, 0.0 AS min_zoom,"
        " ST_GeomFromText('POLYGON((0 0, 2 2, 2 0, 0 2, 0 0))', 4326) AS geom"
    )
    source_id = ref_db.execute("SELECT source_id FROM ref.ne_land LIMIT 1").fetchone()[0]
    assert promote(ref_db, layer, source_id) == (1, 1)
    parts, area = ref_db.execute(
        "SELECT ST_NumGeometries(geom), ST_Area(geom) FROM ref.ne_land"
    ).fetchone()
    assert (parts, area) == (2, pytest.approx(2.0))
    reason = ref_db.execute(
        "SELECT reason FROM ref.geometry_repair WHERE layer = 'ne_land'"
    ).fetchone()[0]
    assert reason.startswith("Self-intersection")


# --- The loaded layers --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("table", "expected"),
    [
        ("wgsrpd_l3", 369),
        ("resolve_ecoregion", 847),  # 846 ecoregions + "Rock and Ice"
        ("ne_land", 10),  # the file has 11, including the fictional "Null island"
        ("ne_lakes", 1355),
        ("ne_rivers", 1473),
        ("ne_admin0_lines", 515),
    ],
)
def test_feature_counts(ref_db, table, expected):
    query = sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier("ref", table))
    assert ref_db.execute(query).fetchone()[0] == expected


@layers
def test_geometries_are_valid_nonempty_wgs84(ref_db, layer):
    bad = ref_db.execute(
        sql.SQL(
            "SELECT count(*) FROM {} "
            "WHERE NOT ST_IsValid(geom) OR ST_IsEmpty(geom) OR ST_SRID(geom) <> 4326"
        ).format(ref_table(layer))
    ).fetchone()[0]
    assert bad == 0


@layers
def test_provenance_matches_manifest(ref_db, layer):
    rows = ref_db.execute(
        sql.SQL(
            "SELECT DISTINCT s.key, s.license, s.files->0->>'sha256', s.retrieved_at IS NOT NULL "
            "FROM {} r JOIN source s ON s.id = r.source_id"
        ).format(ref_table(layer))
    ).fetchall()
    source = load_manifest()[layer.source_key]
    assert rows == [(source.key, source.license, source.files[0].sha256, True)]


def test_every_invalid_source_geometry_was_logged(ref_db):
    """Counts of invalid features found when inspecting the pinned files with Shapely."""
    rows = ref_db.execute(
        "SELECT layer, count(*) FROM ref.geometry_repair GROUP BY layer"
    ).fetchall()
    assert dict(rows) == {"wgsrpd_l3": 6, "resolve_ecoregion": 69, "ne_lakes": 2}


def test_rock_and_ice_is_not_tundra(ref_db):
    row = ref_db.execute(
        "SELECT biome_num, biome_name, realm FROM ref.resolve_ecoregion WHERE eco_id = 0"
    ).fetchone()
    assert row == (None, None, None)


def test_null_island_is_not_land(ref_db):
    on_land = ref_db.execute(
        f"SELECT EXISTS (SELECT FROM ref.ne_land WHERE ST_Intersects(geom, {POINT}))", (0, 0)
    ).fetchone()[0]
    assert on_land is False


def test_accented_names_survive(ref_db):
    row = ref_db.execute("SELECT level3_nam FROM ref.wgsrpd_l3 WHERE level3_cod = 'QUE'")
    assert row.fetchone()[0] == "Québec"


def test_point_query_uses_spatial_index(ref_db):
    plan = ref_db.execute(
        f"EXPLAIN SELECT eco_name FROM ref.resolve_ecoregion WHERE ST_Intersects(geom, {POINT})",
        (15.04, -23.56),
    ).fetchall()
    assert "resolve_ecoregion_geom_idx" in "\n".join(line for (line,) in plan)


@pytest.mark.parametrize(
    ("lon", "lat", "unit", "ecoregion", "biome"),
    [
        pytest.param(
            15.04, -23.56, "NAM", "Namib Desert", "Deserts & Xeric Shrublands", id="Gobabeb"
        ),
        pytest.param(
            36.24,
            7.26,
            "ETH",
            "East Sudanian savanna",  # 1.3 km outside the forest: see the next test
            "Tropical & Subtropical Grasslands, Savannas & Shrublands",
            id="Bonga",
        ),
        pytest.param(
            4.26,
            39.89,
            "BAL",
            "Northeast Spain and Southern France Mediterranean forests",  # no Balearic ecoregion
            "Mediterranean Forests, Woodlands & Scrub",
            id="Mao",
        ),
    ],
)
def test_known_places(ref_db, lon, lat, unit, ecoregion, biome):
    units = ref_db.execute(
        f"SELECT level3_cod FROM ref.wgsrpd_l3 WHERE ST_Intersects(geom, {POINT})", (lon, lat)
    ).fetchall()
    ecoregions = ref_db.execute(
        "SELECT eco_name, biome_name FROM ref.resolve_ecoregion "
        f"WHERE ST_Intersects(geom, {POINT})",
        (lon, lat),
    ).fetchall()
    assert units == [(unit,)]
    assert ecoregions == [(ecoregion, biome)]


def test_ecoregion_edges_are_approximate(ref_db):
    """Bonga is in coffee-forest country, yet falls just outside the montane forest polygon.

    Boundaries are generalised, so a single point near an edge is weak evidence of habitat.
    """
    km = ref_db.execute(
        f"SELECT ST_Distance(geom::geography, {POINT}::geography) / 1000 "
        "FROM ref.resolve_ecoregion WHERE eco_name = 'Ethiopian montane forests'",
        (36.24, 7.26),
    ).fetchone()[0]
    assert 0 < km < 5


def test_area_methods_agree_with_published_area(ref_db):
    """Namibia is about 825,000 km². WGSRPD splits off the Caprivi Strip (CPV) as its own unit."""
    spheroid, equal_area = ref_db.execute(
        "SELECT sum(ST_Area(geom::geography)) / 1e6, sum(ST_Area(ST_Transform(geom, 6933))) / 1e6 "
        "FROM ref.wgsrpd_l3 WHERE level3_cod IN ('NAM', 'CPV')"
    ).fetchone()
    assert spheroid == pytest.approx(825_000, rel=0.005)
    assert equal_area == pytest.approx(spheroid, rel=0.001)


def test_a_corrected_licence_reaches_the_database_without_a_reload(ref_db):
    query = "SELECT id, license, loaded_at, retrieved_at FROM source WHERE key = 'wgsrpd_l3'"
    before = ref_db.execute(query).fetchone()
    corrected = replace(load_manifest()["wgsrpd_l3"], license="corrected")
    upsert_source(ref_db, corrected, before[3], loaded=False)
    assert ref_db.execute(query).fetchone() == (before[0], "corrected", *before[2:])
