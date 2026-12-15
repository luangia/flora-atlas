import pytest

from flora_pipeline.curate.dates import year_bounds


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1714", (1714, 1714, False)),
        ("1714-06-03", (1714, 1714, False)),
        ("15XX", (1500, 1599, False)),
        ("1690~", (1690, 1690, True)),  # flagged, with no invented margin
        ("1690~/1700~", (1690, 1700, True)),
        ("-0800", (-800, -800, False)),
        ("../1600", (None, 1600, False)),
        ("1600/..", (1600, None, False)),
    ],
)
def test_year_bounds(text, expected):
    assert year_bounds(text) == expected


@pytest.mark.parametrize(
    "text", ["", "around 1690", "c. 1690", "1714-13", "1700/1600", "../..", "/1600", "XXXX"]
)
def test_nonsense_is_refused(text):
    with pytest.raises(ValueError):
        year_bounds(text)
