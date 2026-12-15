"""Uncertain dates, written in EDTF (ISO 8601-2) and reduced to year bounds.

The text stays the truth. The bounds exist only for sorting and drawing, and never invent a
margin: "1690~" (about 1690) gives 1690–1690 with `approximate` set, not 1680–1700.
"""

from __future__ import annotations

from typing import NamedTuple

from edtf import parse_edtf
from edtf.parser.edtf_exceptions import EDTFParseException


class YearBounds(NamedTuple):
    earliest: int | None  # None = open-ended
    latest: int | None
    approximate: bool


def _single(text: str) -> tuple[int, int]:
    if text.startswith("XXXX"):
        raise ValueError("a date with no known digits says nothing: leave the date out")
    try:
        parsed = parse_edtf(text)
        return parsed.lower_strict()[0], parsed.upper_strict()[0]
    except (EDTFParseException, AttributeError, TypeError, ValueError) as exc:
        raise ValueError(f"{text!r} is not a valid EDTF date") from exc


def year_bounds(edtf: str) -> YearBounds:
    """Year bounds of an EDTF date or interval. `..` marks an open end, as in `../1600`."""
    approximate = any(mark in edtf for mark in "~?%")
    start, slash, end = edtf.partition("/")
    if not slash:
        return YearBounds(*_single(edtf), approximate)

    # Intervals are split here because the library cannot give bounds for open ends.
    earliest = None if start == ".." else _single(start)[0]
    latest = None if end == ".." else _single(end)[1]
    if earliest is None and latest is None:
        raise ValueError("an interval needs at least one known end")
    if earliest is not None and latest is not None and earliest > latest:
        raise ValueError(f"{edtf!r} ends before it starts")
    return YearBounds(earliest, latest, approximate)
