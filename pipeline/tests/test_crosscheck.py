"""Crosscheck rules, using saved answers. No network."""

import pytest

from flora_pipeline.curate.load import CurationError
from flora_pipeline.curate.models import Plant
from flora_pipeline.ingest.crosscheck import (
    GBIF,
    GBIF_MATCH,
    IPNI,
    WIKIDATA,
    accepted_row,
    as_line,
    check,
    compare,
    headers,
    look_up,
)

PLANT = Plant(slug="coffea-arabica", wcvp_id="45400", gbif=2895345, wikidata="Q47685")
NAME = {
    "plant_name_id": "45400",
    "ipni_id": "747038-1",
    "taxon_name": "Coffea arabica",
    "taxon_authors": "L.",
    "taxon_status": "Accepted",
    "accepted_plant_name_id": "45400",
}
MATCH = {"matchType": "EXACT", "status": "ACCEPTED", "usageKey": 2895345}
ITEM = {IPNI: {"747038-1"}, GBIF: {"2895345"}}


def test_agreement_is_silent():
    assert compare(PLANT, NAME, MATCH, ITEM) == ([], [])


@pytest.mark.parametrize(
    ("match", "item", "expected"),
    [
        (MATCH | {"usageKey": 1}, ITEM, "GBIF gives 1"),
        (MATCH | {"status": "SYNONYM"}, ITEM, "GBIF treats this name as SYNONYM"),
        (MATCH, ITEM | {IPNI: {"9-9"}}, "IPNI id is 747038-1, but Q47685 has 9-9"),
        (MATCH, ITEM | {GBIF: {"7"}}, "GBIF key is 2895345, but Q47685 has 7"),
    ],
)
def test_a_mismatch_is_reported(match, item, expected):
    wrong, _ = compare(PLANT, NAME, match, item)
    assert len(wrong) == 1
    assert expected in wrong[0]


def test_a_skipped_source_is_a_gap_not_an_agreement(capsys):
    assert check(lambda url, params: MATCH, [PLANT], {"45400": NAME}, ask_wikidata=False) == 0
    out = capsys.readouterr().out
    assert out.startswith("? coffea-arabica")
    assert "Wikidata was not asked" in out


def test_contact_details_go_to_wikidata_only():
    assert "me@example.org" in headers(WIKIDATA, "me@example.org")["User-Agent"]
    assert "me@example.org" not in headers(GBIF_MATCH, "me@example.org")["User-Agent"]


def test_look_up_builds_the_line():
    def get(url, params):
        if "gbif" in url:
            return MATCH
        assert params["srsearch"] == "haswbstatement:P961=747038-1"
        return {"query": {"search": [{"title": "Q47685"}]}}

    assert look_up(get, NAME) == PLANT
    assert as_line(PLANT) == (
        '- {slug: coffea-arabica, wcvp_id: "45400", gbif: 2895345, wikidata: Q47685}\n'
    )


def test_an_unsure_gbif_match_is_left_out():
    plant = look_up(lambda url, params: {"matchType": "FUZZY", "usageKey": 5}, NAME, False)
    assert (plant.gbif, plant.wikidata) == (None, None)


def test_synonyms_point_to_the_accepted_plant():
    row = NAME | {"taxon_status": "Synonym", "accepted_plant_name_id": "1"}
    with pytest.raises(CurationError, match="not an accepted name[\\s\\S]*accepted id 1"):
        accepted_row([row], "Coffea arabica")
    with pytest.raises(CurationError, match="Check the spelling"):
        accepted_row([], "Coffea arabicca")
