"""Gate 1: what `make validate` accepts and how it explains problems. No database."""

import shutil
from pathlib import Path

import pytest

from flora_pipeline.curate.load import (
    CURATED_DIR,
    SCHEMA_FILE,
    CurationError,
    read_curated,
    species_schema,
)

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def curated(tmp_path):
    """An editable copy of the fixtures."""
    return Path(shutil.copytree(FIXTURES, tmp_path / "curated"))


def edit(directory: Path, name: str, old: str, new: str) -> None:
    path = directory / f"{name}.yaml"
    text = path.read_text()
    assert old in text
    path.write_text(text.replace(old, new, 1))


def test_fixtures_are_valid(curated):
    result = read_curated(curated)
    assert len(result.plants) == 3
    assert set(result.species) == {"exempla-abundans", "exempla-pauca"}  # ignota needs no file


@pytest.mark.parametrize(
    ("name", "old", "new", "expected"),
    [
        pytest.param(
            "exempla-abundans",
            "evidence: documented",
            "evidnce: documented",
            r"exempla-abundans\.yaml: claims\.0\.evidnce: Extra inputs",
            id="misspelled field",
        ),
        pytest.param(
            "exempla-abundans",
            'language: "no"',
            "language: no",
            r"names\.1\.language: .*put the value in quotes",
            id="unquoted Norwegian",
        ),
        pytest.param(
            "exempla-abundans",
            "date: 1690~/1700~",
            "date: 1690",
            r"events\.0\.date: .*put the value in quotes",
            id="unquoted year",
        ),
        pytest.param(
            "exempla-abundans",
            "    method: Invented for a test.\n",
            "",
            r"claims\.1: inferred evidence needs a `method`",
            id="inferred without method",
        ),
        pytest.param(
            "exempla-abundans",
            "citations: [{source: example-flora, locator: p. 1}]",
            "citations: []",
            r"claims\.0\.citations: ",
            id="no citation",
        ),
        pytest.param(
            "exempla-abundans",
            "source: example-garden-page",
            "source: nobody-2020",
            r"unknown source 'nobody-2020'",
            id="unknown source",
        ),
        pytest.param(
            "exempla-pauca",
            "    sources_searched: [A Flora of Nowhere, Nowhere Reconsidered]\n",
            "",
            r"coverage\.0\.sources_searched: Field required",
            id="nothing found, but where did we look?",
        ),
        pytest.param(
            "exempla-pauca",
            "outcome: nothing_found",
            "outcome: partial",
            r"pollination is partial, but there is no content",
            id="claimed content missing",
        ),
        pytest.param(
            "plants",
            "slug: exempla-pauca",
            "slug: exempla-alia",
            r"exempla-pauca\.yaml: no plant has the slug 'exempla-pauca'",
            id="file for an unlisted plant",
        ),
        pytest.param(
            "plants",
            "900000002",
            "900000001",
            r"plants\.yaml: wcvp_id 900000001 is listed twice",
            id="same plant listed twice",
        ),
    ],
)
def test_problems_are_explained(curated, name, old, new, expected):
    edit(curated, name, old, new)
    with pytest.raises(CurationError, match=expected):
        read_curated(curated)


def test_nothing_found_cannot_sit_beside_content(curated):
    path = curated / "exempla-abundans.yaml"
    path.write_text(
        path.read_text() + "\ncoverage:\n  - {topic: pollination, outcome: nothing_found, "
        "reviewed_on: 2026-01-01, sources_searched: [somewhere]}\n"
    )
    with pytest.raises(CurationError, match="nothing was found on pollination, but content"):
        read_curated(curated)


def test_all_problems_are_reported_together(curated):
    edit(curated, "exempla-abundans", "claims:", "clams:")
    edit(curated, "exempla-pauca", "coverage:", "covrage:")
    with pytest.raises(CurationError) as caught:
        read_curated(curated)
    assert "exempla-abundans.yaml" in str(caught.value)
    assert "exempla-pauca.yaml" in str(caught.value)


def test_real_curated_files_are_valid():
    read_curated()


def test_editor_schema_is_current():
    assert (CURATED_DIR / SCHEMA_FILE).read_text() == species_schema(), "run `make curated-schema`"
