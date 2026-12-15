"""The real plants, as loaded by `make species`.

The first tests are rules for EVERY listed plant, so new plants are covered automatically. The
rest pin exact facts about our first three, as known-good examples.
"""

from datetime import date

import pytest

from flora_pipeline.curate.load import load_species, read_curated
from flora_pipeline.curate.models import Species
from flora_pipeline.ingest.download import load_manifest
from flora_pipeline.ingest.wcvp import Record, import_plants

CURATED = read_curated()
every_plant = pytest.mark.parametrize("plant", CURATED.plants, ids=lambda p: p.slug)


@pytest.fixture
def atlas(ref_db):
    listed = {p.slug for p in CURATED.plants}
    loaded = {s for (s,) in ref_db.execute("SELECT slug FROM taxon")}
    if not loaded:
        pytest.skip("No plants loaded (run `make species`)")
    assert loaded == listed, "the database is out of date: run `make species`"
    return ref_db


def units(conn, slug, means):
    rows = conn.execute(
        "SELECT level3_cod FROM distribution d JOIN assertion a ON a.id = d.assertion_id "
        "JOIN taxon t ON t.id = a.taxon_id WHERE t.slug = %s AND establishment_means = %s",
        (slug, means),
    )
    return {code for (code,) in rows}


# --- Every plant --------------------------------------------------------------------------


@every_plant
def test_identity_is_complete(atlas, plant):
    row = atlas.execute(
        "SELECT wcvp_id, gbif_taxon_key, wikidata_qid, accepted_name <> '' AND family <> '' "
        "FROM taxon WHERE slug = %s",
        (plant.slug,),
    ).fetchone()
    assert row == (plant.wcvp_id, plant.gbif, plant.wikidata, True)


@every_plant
def test_has_a_native_range(atlas, plant):
    assert units(atlas, plant.slug, "native")


@every_plant
def test_imported_rows_cite_this_wcvp_version(atlas, plant):
    rows = atlas.execute(
        "SELECT DISTINCT s.key, s.version, a.verified_on = s.retrieved_at::date, c.locator "
        "FROM assertion a JOIN taxon t ON t.id = a.taxon_id "
        "LEFT JOIN citation c ON c.assertion_id = a.id LEFT JOIN source s ON s.id = c.source_id "
        "WHERE t.slug = %s AND a.origin = 'ingested'",
        (plant.slug,),
    ).fetchall()
    version = load_manifest()["wcvp"].version
    assert rows == [("wcvp", version, True, f"plant_name_id {plant.wcvp_id}")]


# --- Known-good examples ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("slug", "native", "introduced"),
    [
        ("coffea-arabica", {"ETH", "KEN", "SUD"}, 68),
        ("welwitschia-mirabilis", {"ANG", "NAM"}, 0),
        ("lysimachia-minoricensis", {"BAL"}, 0),
    ],
)
def test_known_ranges(atlas, slug, native, introduced):
    assert units(atlas, slug, "native") == native
    assert len(units(atlas, slug, "introduced")) == introduced


def test_lysimachia_is_native_and_extinct(atlas):
    row = atlas.execute(
        "SELECT establishment_means, extinct FROM distribution d "
        "JOIN assertion a ON a.id = d.assertion_id JOIN taxon t ON t.id = a.taxon_id "
        "WHERE t.slug = 'lysimachia-minoricensis'"
    ).fetchone()
    assert row == ("native", True)


def test_coffee_range_is_not_a_map_of_coffee_farming(atlas):
    """WCVP omits major growing regions. If this fails, Kew changed: revisit our labels."""
    listed = units(atlas, "coffea-arabica", "native") | units(atlas, "coffea-arabica", "introduced")
    assert listed.isdisjoint({"YEM", "IND", "JAW", "VIE"})


def test_old_names_find_the_plant(atlas):
    row = atlas.execute(
        "SELECT t.slug FROM taxon_name n JOIN taxon t ON t.id = n.taxon_id "
        "WHERE lower(n.name) = 'tumboa bainesii'"
    ).fetchone()
    assert row == ("welwitschia-mirabilis",)


def test_importing_again_spares_research_and_replaces_only_wcvp_rows(atlas):
    slug = "lysimachia-minoricensis"
    plant = next(p for p in CURATED.plants if p.slug == slug)
    source_id = atlas.execute("SELECT id FROM source WHERE key = 'wcvp'").fetchone()[0]
    claim = {
        "topic": "characteristics",
        "statement": "Fictional.",
        "evidence": "documented",
        "citations": [{"source": "wcvp"}],
    }
    load_species(atlas, slug, Species.model_validate({"claims": [claim]}))
    name = {
        "taxon_name": "Lysimachia minoricensis", "taxon_authors": "J.J.Rodr.",
        "taxon_rank": "Species", "taxon_status": "Accepted", "family": "Primulaceae",
        "genus": "Lysimachia", "ipni_id": "701239-1", "reviewed": "N", "geographic_area": "",
        "lifeform_description": "", "climate_description": "",
    }  # fmt: skip
    unit = {
        "area_code_l3": "BAL",
        "introduced": "0",
        "extinct": "1",
        "location_doubtful": "0",
    }
    records = {plant.wcvp_id: Record(name, distributions=[unit])}

    def run():
        removed = import_plants(atlas, [plant], records, source_id, date(2026, 1, 1))
        rows = atlas.execute(
            "SELECT a.origin, a.kind, count(*) FROM assertion a JOIN taxon t ON t.id = a.taxon_id "
            "WHERE t.slug = %s GROUP BY 1, 2 ORDER BY 1, 2",
            (slug,),
        ).fetchall()
        return removed, rows

    expected = [("curated", "claim", 1), ("ingested", "distribution", 1)]
    assert run() == (["coffea-arabica", "welwitschia-mirabilis"], expected)
    assert run() == ([], expected)
