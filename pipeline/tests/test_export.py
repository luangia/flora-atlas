"""Stage 6: the files the website reads. Tile tests need `make export`."""

import json
import re
import shutil
import subprocess

import pytest
from pydantic import ValidationError

from flora_pipeline.curate.load import load_species, read_curated
from flora_pipeline.curate.models import Illustration, Species
from flora_pipeline.db import REPO_ROOT
from flora_pipeline.export.models import Atlas, Plant
from flora_pipeline.export.plants import (
    MAP_SOURCES,
    SCHEMA,
    build_plant,
    build_range,
    contract_schema,
    export_plants,
)
from flora_pipeline.export.tiles import LAYERS, MAX_BYTES, TILES

SLUGS = [p.slug for p in read_curated().plants]
every_plant = pytest.mark.parametrize("slug", SLUGS)


@pytest.fixture
def atlas(ref_db):
    if not ref_db.execute("SELECT EXISTS (SELECT FROM taxon)").fetchone()[0]:
        pytest.skip("No plants loaded (run `make species`)")
    return ref_db


@pytest.fixture(scope="module")
def tiles():
    if not TILES.exists() or shutil.which("tippecanoe-decode") is None:
        pytest.skip("No map tiles (run `make export`)")
    return TILES


def decode(*options) -> str:
    command = ["tippecanoe-decode", "-c", *options, str(TILES)]
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout


# --- The contract -------------------------------------------------------------------------


def test_published_schema_matches_the_models():
    assert SCHEMA.read_text() == contract_schema(), "run `make export-schema`"


def test_files_match_the_contract(atlas, tmp_path):
    export_plants(atlas, tmp_path)
    index = Atlas.model_validate_json((tmp_path / "atlas.json").read_text())
    assert {p.slug for p in index.plants} >= set(SLUGS)
    for p in index.plants:
        Plant.model_validate_json((tmp_path / "plants" / f"{p.slug}.json").read_text())


def test_exporting_twice_gives_identical_files(atlas, tmp_path):
    def files():
        export_plants(atlas, tmp_path)
        return {f.name: f.read_bytes() for f in tmp_path.rglob("*") if f.is_file()}

    assert files() == files()


def test_removed_plants_lose_their_files(atlas, tmp_path):
    (tmp_path / "plants").mkdir()
    old = tmp_path / "plants" / "long-gone.json"
    old.write_text("{}")
    export_plants(atlas, tmp_path)
    assert not old.exists()


# --- Evidence -----------------------------------------------------------------------------


@every_plant
def test_every_citation_has_its_source(atlas, slug):
    plant = build_plant(atlas, slug)
    sources = {s.key: s for s in plant.sources}
    for item in (*plant.statements, *plant.regions):
        assert any(c.stance == "supports" for c in item.citations)
        assert {c.source for c in item.citations} <= set(sources)
        assert item.evidence != "inferred" or item.method
    assert all(s.citation for s in sources.values())


def test_unverified_research_is_not_exported(atlas):
    def species(verified_on):
        shared = {"evidence": "documented", "citations": [{"source": "wcvp"}]}
        shared |= {"verified_on": verified_on}
        return Species.model_validate(
            {
                "claims": [{"topic": "habitat", "statement": "A lead to check."} | shared],
                "ecoregions": [{"name": "Namib Desert"} | shared],
            }
        )

    for verified_on, expected in (("2026-01-01", True), (None, False)):
        load_species(atlas, "welwitschia-mirabilis", species(verified_on))
        plant = build_plant(atlas, "welwitschia-mirabilis")
        assert ("A lead to check." in {s.statement for s in plant.statements}) is expected
        assert bool(plant.regions) is expected


def test_map_credits_every_dataset_it_draws(atlas, tmp_path):
    export_plants(atlas, tmp_path)
    index = Atlas.model_validate_json((tmp_path / "atlas.json").read_text())
    credited = {s.key for s in index.map_sources if s.license}
    assert credited == set(MAP_SOURCES)
    assert {source for _, _, source in LAYERS.values()} <= credited


@every_plant
def test_every_topic_is_either_shown_or_listed_as_a_gap(atlas, slug):
    """A silent topic must say why it is silent, and never both ways."""
    plant = build_plant(atlas, slug)
    gaps = [g.topic for g in plant.gaps]
    shown = {s.topic for s in plant.statements}
    shown |= {"habitat"} if plant.regions else set()
    shown |= {"illustration"} if plant.illustration else set()
    topics = {t for (t,) in atlas.execute("SELECT key FROM topic")}
    assert len(gaps) == len(set(gaps)) and not shown & set(gaps)
    # The imported range fills these two without a statement.
    assert topics - shown - set(gaps) <= {"native_range", "present_distribution"}
    for gap in plant.gaps:
        assert bool(gap.sources_searched) >= (gap.state == "nothing_found")


@every_plant
def test_illustrations_carry_their_credit(atlas, slug):
    plant = build_plant(atlas, slug)
    if image := plant.illustration:
        assert image.creator and image.year and image.description and image.license
        assert image.source in {s.key for s in plant.sources}
        assert (REPO_ROOT / "web/src/assets/illustrations" / f"{slug}.jpg").exists()


def test_unchecked_illustrations_stay_hidden(atlas):
    atlas.execute("UPDATE illustration SET taxon_checked_on = NULL")
    plant = build_plant(atlas, "coffea-arabica")
    assert plant.illustration is None
    assert "illustration" in {g.topic for g in plant.gaps}


def test_creative_commons_needs_credit():
    image = {
        "description": "A leaf",
        "kind": "photo",
        "image_url": "https://example.org/leaf.jpg",
        "license": "CC BY-SA 4.0",
        "source": "wcvp",
    }
    with pytest.raises(ValidationError, match="creator"):
        Illustration.model_validate(image)


# --- Geometry -----------------------------------------------------------------------------


@every_plant
def test_range_file_is_small(atlas, slug):
    text = build_range(atlas, slug)
    assert json.loads(text)["geometry"]["type"] in ("Polygon", "MultiPolygon")
    assert len(text) < 200_000


def test_map_frames_the_supported_regions(atlas):
    """Coffee's uncertain region stretches to Malawi, so it must not set the frame."""
    _, south, _, _ = build_plant(atlas, "coffea-arabica").bounds
    assert south > 0


def test_a_range_across_180_degrees_is_framed_tightly(atlas):
    """Fiji lies on both sides of the line. A simple box would span the whole world."""
    atlas.execute(
        "UPDATE distribution SET level3_cod = 'FIJ' WHERE assertion_id IN "
        "(SELECT a.id FROM assertion a JOIN taxon t ON t.id = taxon_id "
        " WHERE slug = 'lysimachia-minoricensis')"
    )
    west, _, east, _ = build_plant(atlas, "lysimachia-minoricensis").bounds
    assert 170 < west < 180 < east < 190


# --- Tiles --------------------------------------------------------------------------------


def test_tile_file_fits_the_host(tiles):
    assert tiles.stat().st_size < MAX_BYTES


@pytest.mark.parametrize("zoom", [0, 2, 4, 6])
def test_no_region_disappears_when_zoomed_out(atlas, tiles, zoom):
    """Simplifying can erase small shapes, and one may be a plant's only region."""
    text = decode(f"-Z{zoom}", f"-z{zoom}", "-lecoregions")
    drawn = {int(n) for n in re.findall(r'"eco_id": ?(\d+)', text)}
    homes = {i for (i,) in atlas.execute("SELECT DISTINCT eco_id FROM home_ecoregion")}
    assert homes <= drawn


def test_borders_stay_in_a_layer_of_their_own(tiles):
    """So the map can leave them out. No other layer may carry political attributes."""
    attributes = {name: columns for name, (_, columns, _) in LAYERS.items()}
    assert attributes.pop("borders") == ["featurecla"]
    assert {c for columns in attributes.values() for c in columns} == {"name", "eco_id"}
