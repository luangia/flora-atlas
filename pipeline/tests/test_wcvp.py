"""WCVP import rules, using a tiny made-up checklist. No network."""

import re
import zipfile
from datetime import date

import pytest

from flora_pipeline.curate.load import CurationError
from flora_pipeline.curate.models import Plant
from flora_pipeline.ingest.wcvp import (
    distribution_details,
    find_name,
    import_plants,
    problems_with,
    read_wcvp,
    slugify,
)

NAMES = """\
plant_name_id|ipni_id|taxon_rank|taxon_status|family|genus|taxon_name|taxon_authors|\
accepted_plant_name_id|geographic_area|lifeform_description|climate_description|reviewed
1|1-1|Species|Accepted|Exemplaceae|Exempla|Exempla abundans|L.|1|Nowhere "proper"|shrub||Y
2|2-1|Species|Synonym|Exemplaceae|Exempla|Exempla copiosa|Mill.|1||||Y
3|3-1|Species|Misapplied|Exemplaceae|Exempla|Exempla falsa|Auct.|1||||Y
4|4-1|Species|Accepted|Exemplaceae|Exempla|Exempla nusquam|L.|4||||N
"""
DISTRIBUTIONS = """\
plant_name_id|area_code_l3|introduced|extinct|location_doubtful
1|BAL|0|1|0
1|SPA|1|0|0
1|FRA|0|0|1
1||0|0|0
"""
PLANT = Plant(slug="exempla-abundans", wcvp_id="1")
UNITS = {"BAL", "SPA", "FRA"}


@pytest.fixture
def checklist(tmp_path):
    path = tmp_path / "wcvp.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("wcvp_names.csv", NAMES)
        archive.writestr("wcvp_distribution.csv", DISTRIBUTIONS)
    return path


def test_reads_only_the_requested_plants(checklist):
    records = read_wcvp(checklist, {"1", "999"})
    assert set(records) == {"1"}
    assert records["1"].name["geographic_area"] == 'Nowhere "proper"'  # quotes are plain text
    assert len(records["1"].distributions) == 4


def test_misapplied_names_are_not_synonyms(checklist):
    synonyms = read_wcvp(checklist, {"1"})["1"].synonyms
    assert [s["taxon_name"] for s in synonyms] == ["Exempla copiosa"]


def test_find_name_ignores_case_and_spacing(checklist):
    assert [r["plant_name_id"] for r in find_name(checklist, " exempla  ABUNDANS ")] == ["1"]


@pytest.mark.parametrize(
    ("flags", "expected"),
    [
        ("000", ("native_range", "documented", "native")),
        ("100", ("present_distribution", "documented", "introduced")),
        ("010", ("native_range", "documented", "native")),
        ("001", ("native_range", "uncertain", "native")),
        ("101", ("present_distribution", "uncertain", "introduced")),
    ],
)
def test_flags_become_our_model(flags, expected):
    row = dict(zip(("introduced", "extinct", "location_doubtful"), flags, strict=True))
    topic, evidence, details = distribution_details(row | {"area_code_l3": "BAL"})
    assert (topic, evidence, details["establishment_means"]) == expected
    assert details["extinct"] is (flags[1] == "1")


def test_a_blank_flag_is_refused_rather_than_guessed():
    row = {"area_code_l3": "BAL", "introduced": "", "extinct": "0", "location_doubtful": "0"}
    with pytest.raises(ValueError, match="introduced should be 0 or 1"):
        distribution_details(row)


@pytest.mark.parametrize(
    ("slug", "wcvp_id", "units", "expected"),
    [
        ("exempla-abundans", "1", UNITS, None),
        ("exempla-copiosa", "1", UNITS, None),  # renamed by Kew: the old slug keeps working
        ("exempla-abundans", "999", UNITS, "no plant with id 999"),
        ("exempla-copiosa", "2", UNITS, "not an accepted name.*'Synonym'.*accepted id is 1"),
        ("exempla-aliena", "1", UNITS, "Is it the right plant"),
        ("exempla-nusquam", "4", UNITS, "no distribution units"),
        ("exempla-abundans", "1", {"BAL", "SPA"}, "unknown distribution units: FRA"),
    ],
)
def test_rules_every_plant_must_meet(checklist, slug, wcvp_id, units, expected):
    record = read_wcvp(checklist, {wcvp_id}).get(wcvp_id)
    problems = problems_with(Plant(slug=slug, wcvp_id=wcvp_id), record, units)
    if expected is None:
        assert problems == []
    else:
        assert len(problems) == 1
        assert re.search(expected, problems[0])


def test_slugs_are_plain_letters():
    assert slugify("Isoëtes × brittonii") == "isoetes-brittonii"


def test_one_bad_plant_stops_the_whole_import(ref_db, checklist):
    before = ref_db.execute("SELECT array_agg(slug ORDER BY slug) FROM taxon").fetchone()
    plants = [PLANT, Plant(slug="exempla-nemo", wcvp_id="999")]
    with pytest.raises(CurationError, match="exempla-nemo: WCVP has no plant"):
        import_plants(ref_db, plants, read_wcvp(checklist, {"1"}), 1, date(2026, 1, 1))
    assert ref_db.execute("SELECT array_agg(slug ORDER BY slug) FROM taxon").fetchone() == before
