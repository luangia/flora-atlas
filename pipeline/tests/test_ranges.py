"""Stage 5: recorded ranges and natural regions. Needs `make reference` and `make species`."""

import pytest
from psycopg import errors

from flora_pipeline.analyse.overlay import compute, current_inputs, is_current
from flora_pipeline.curate.load import CurationError, load_species, read_curated
from flora_pipeline.curate.models import Species

PLANTS = read_curated().plants
every_plant = pytest.mark.parametrize("slug", [p.slug for p in PLANTS])
NAMIB = "Namib Desert"
BALEARIC = "Northeast Spain and Southern France Mediterranean forests"


@pytest.fixture
def atlas(ref_db):
    if not ref_db.execute("SELECT EXISTS (SELECT FROM ref.unit_ecoregion)").fetchone()[0]:
        pytest.skip("Overlay not computed (run `make reference`)")
    if not ref_db.execute("SELECT EXISTS (SELECT FROM taxon)").fetchone()[0]:
        pytest.skip("No plants loaded (run `make species`)")
    return ref_db


def candidates(conn, slug):
    """Ecoregion name → (share of range, is it a sliver?)"""
    rows = conn.execute(
        "SELECT eco_name, share_of_range, is_sliver FROM candidate_ecoregion "
        "JOIN taxon ON id = taxon_id WHERE slug = %s",
        (slug,),
    )
    return {name: (share, sliver) for name, share, sliver in rows}


def homes(conn, slug):
    rows = conn.execute(
        "SELECT eco_name FROM home_ecoregion JOIN assertion a ON a.id = assertion_id "
        "JOIN taxon t ON t.id = a.taxon_id JOIN ref.resolve_ecoregion USING (eco_id) "
        "WHERE slug = %s",
        (slug,),
    )
    return {name for (name,) in rows}


def precision(conn, slug):
    return conn.execute(
        "SELECT precision FROM range_precision WHERE slug = %s", (slug,)
    ).fetchone()[0]


def in_ecoregion(name):
    """A research file that names one home ecoregion."""
    entry = {"name": name, "evidence": "documented", "citations": [{"source": "wcvp"}]}
    return Species.model_validate({"ecoregions": [entry | {"verified_on": "2026-01-01"}]})


# --- Areas --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("table", "key"), [("wgsrpd_l3", "level3_cod"), ("resolve_ecoregion", "eco_id")]
)
def test_equal_area_agrees_with_the_spheroid(atlas, table, key):
    """Within 2%. The gap is largest for units with long straight borders, such as Wyoming,
    because the two methods draw a straight line between distant points differently."""
    worst = atlas.execute(
        f"SELECT {key}, abs(area_km2 / (ST_Area(geom::geography) / 1e6) - 1) AS gap "
        f"FROM ref.{table} ORDER BY gap DESC LIMIT 1"
    ).fetchone()
    assert worst[1] < 0.02, worst


def test_crossing_180_degrees_does_not_inflate_area(atlas):
    """Magadan's outline passes the line by about a metre, which made it 7 times too big."""
    area = atlas.execute("SELECT area_km2 FROM ref.wgsrpd_l3 WHERE level3_cod = 'MAG'").fetchone()[
        0
    ]
    assert area == pytest.approx(1_180_000, rel=0.01)


# --- The planet-wide overlay --------------------------------------------------------------


def test_overlay_matches_the_loaded_geography(atlas):
    assert is_current(atlas, current_inputs(atlas))


def test_overlaps_never_exceed_the_unit(atlas):
    worst = atlas.execute(
        "SELECT max(covered / area_km2) FROM ref.wgsrpd_l3 JOIN "
        "(SELECT level3_cod, sum(area_km2) AS covered FROM ref.unit_ecoregion GROUP BY 1) u "
        "USING (level3_cod)"
    ).fetchone()[0]
    assert worst < 1.001


def test_overlay_can_be_redone(atlas):
    """Same method on a few small units, so the test stays quick."""
    query = "SELECT level3_cod, eco_id, round(area_km2) FROM ref.unit_ecoregion ORDER BY 1, 2"
    atlas.execute("DELETE FROM taxon")
    few = "('BAL', 'COR', 'SAR')"
    atlas.execute(f"DELETE FROM ref.unit_ecoregion WHERE level3_cod NOT IN {few}")
    before = atlas.execute(query).fetchall()
    atlas.execute(f"DELETE FROM ref.wgsrpd_l3 WHERE level3_cod NOT IN {few}")
    inputs = {"method": "test"}
    assert compute(atlas, inputs) == len(before) > 0
    assert atlas.execute(query).fetchall() == before
    assert is_current(atlas, inputs)


# --- Every plant --------------------------------------------------------------------------


@every_plant
def test_range_is_one_valid_shape_matching_its_overlaps(atlas, slug):
    valid, area, merged_area, outside = atlas.execute(
        "SELECT ST_IsValid(geom), area_km2, ref.area_km2(geom), share_outside_ecoregions "
        "FROM native_range JOIN range_precision USING (taxon_id) WHERE slug = %s",
        (slug,),
    ).fetchone()
    assert valid
    assert merged_area == pytest.approx(area, rel=0.001)
    covered = sum(share for share, _ in candidates(atlas, slug).values())
    assert covered + outside == pytest.approx(1)
    assert outside > -0.001


@every_plant
def test_home_ecoregions_are_candidates(atlas, slug):
    assert homes(atlas, slug) <= set(candidates(atlas, slug))


def test_candidates_are_always_inferred_and_say_how(atlas):
    rows = atlas.execute("SELECT DISTINCT evidence_class, method FROM candidate_ecoregion")
    ((evidence, method),) = rows.fetchall()
    assert evidence == "inferred"
    assert "not where in them the plant grows" in method


# --- Known-good examples ------------------------------------------------------------------


def test_the_largest_overlap_is_not_where_welwitschia_lives(atlas):
    """The reason candidates and homes are kept apart."""
    found = candidates(atlas, "welwitschia-mirabilis")
    largest = max(found, key=lambda name: found[name][0])
    assert largest == "Angolan wet miombo woodlands"
    assert largest not in homes(atlas, "welwitschia-mirabilis")
    assert {NAMIB, "Kaokoveld desert"} <= homes(atlas, "welwitschia-mirabilis")


def test_kenyas_tiny_overlap_is_a_sliver(atlas):
    assert candidates(atlas, "coffea-arabica")["Zambezian flooded grasslands"][1] is True


def test_small_but_real_overlaps_are_kept(atlas):
    share, sliver = candidates(atlas, "coffea-arabica")["Eastern Arc forests"]
    assert share < 0.001
    assert sliver is False


def test_precision_of_each_plant(atlas):
    assert precision(atlas, "coffea-arabica") == "narrowed"
    assert precision(atlas, "welwitschia-mirabilis") == "narrowed"
    assert precision(atlas, "lysimachia-minoricensis") == "single"


def test_lysimachias_coarse_unit_is_stated(atlas):
    evidence, value = atlas.execute(
        "SELECT evidence_class, value FROM claim JOIN assertion a ON a.id = assertion_id "
        "JOIN taxon t ON t.id = taxon_id "
        "WHERE slug = 'lysimachia-minoricensis' AND value ? 'menorca_km2'"
    ).fetchone()
    measured = atlas.execute(
        "SELECT w.area_km2, ref.area_km2(d.geom) FROM ref.wgsrpd_l3 w, ST_Dump(geom) d "
        "WHERE level3_cod = 'BAL' AND ST_Intersects(d.geom, 'SRID=4326;POINT(4.07 39.95)')"
    ).fetchone()
    assert evidence == "inferred"
    assert (value["unit_km2"], value["menorca_km2"]) == tuple(round(x) for x in measured)


# --- Rules --------------------------------------------------------------------------------


def test_a_plant_without_research_is_broad_not_an_error(atlas):
    load_species(atlas, "welwitschia-mirabilis", Species())
    assert precision(atlas, "welwitschia-mirabilis") == "broad"


def test_an_unverified_home_does_not_narrow_the_range(atlas):
    species = in_ecoregion(NAMIB)
    species.ecoregions[0].verified_on = None
    load_species(atlas, "welwitschia-mirabilis", species)
    assert precision(atlas, "welwitschia-mirabilis") == "broad"


def test_a_home_outside_the_range_is_refused(atlas):
    with pytest.raises(CurationError, match='lysimachia-minoricensis: .*"Namib Desert" is outside'):
        load_species(atlas, "lysimachia-minoricensis", in_ecoregion(NAMIB))


def test_losing_the_unit_under_a_home_is_refused(atlas):
    """If Kew drops a unit, the import fails instead of leaving research that contradicts it."""
    load_species(atlas, "lysimachia-minoricensis", in_ecoregion(BALEARIC))
    atlas.execute(
        "DELETE FROM assertion WHERE kind = 'distribution' AND taxon_id = "
        "(SELECT id FROM taxon WHERE slug = 'lysimachia-minoricensis')"
    )
    with pytest.raises(errors.IntegrityConstraintViolation, match="outside the recorded native"):
        atlas.execute("SET CONSTRAINTS ALL IMMEDIATE")


def test_a_misspelled_ecoregion_gets_a_suggestion(atlas):
    with pytest.raises(CurationError, match=r"'Namib desert'\. Did you mean: .*Namib Desert"):
        load_species(atlas, "welwitschia-mirabilis", in_ecoregion("Namib desert"))
