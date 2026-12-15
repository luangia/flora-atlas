"""Check that Kew, GBIF and Wikidata mean the same plant, and look up new plants.

Names can collide, so we compare identifiers reached by separate routes. This never writes to
the database. `add` writes one line to plants.yaml, after asking.

Run with:  uv run python -m flora_pipeline.ingest.crosscheck check
           uv run python -m flora_pipeline.ingest.crosscheck add "Coffea canephora"

Wikidata refuses automated clients that give no contact details, so it is asked only when
WIKIDATA_CONTACT is set in .env. Policy: https://wikitech.wikimedia.org/wiki/Robot_policy
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from itertools import batched
from typing import Any

import httpx
from pydantic import ValidationError

from flora_pipeline.curate.load import CURATED_DIR, PLANTS, CurationError, read_curated
from flora_pipeline.curate.models import Plant
from flora_pipeline.ingest.download import fetch_source, load_manifest
from flora_pipeline.ingest.wcvp import Row, find_name, read_wcvp, slugify

GBIF_MATCH = "https://api.gbif.org/v1/species/match"
WIKIDATA = "https://www.wikidata.org/w/api.php"
# Wikidata properties: IPNI plant ID and GBIF taxon key.
IPNI, GBIF = "P961", "P846"

NO_CONTACT = "Wikidata was not asked: WIKIDATA_CONTACT is not set in .env"

Get = Callable[[str, dict[str, Any]], dict[str, Any]]  # (url, params) → parsed JSON


def headers(url: str, contact: str) -> dict[str, str]:
    """Identify ourselves. Contact details go to Wikidata only, which requires them."""
    agent = "botanical-data-check-bot/0.1"
    return {"User-Agent": f"{agent} ({contact})" if url == WIKIDATA and contact else agent}


def gbif_match(get: Get, name: Row) -> dict[str, Any]:
    """GBIF's best match for a name. The author is included, to tell homonyms apart."""
    full_name = f"{name['taxon_name']} {name['taxon_authors']}".strip()
    return get(GBIF_MATCH, {"kingdom": "Plantae", "strict": "true", "name": full_name})


def wikidata_ids(get: Get, qids: list[str]) -> dict[str, dict[str, set[str]]]:
    """The IPNI and GBIF ids each Wikidata item holds. 50 items fit in one request."""
    found = {}
    for batch in batched(qids, 50):
        reply = get(
            WIKIDATA,
            {
                "action": "wbgetentities",
                "format": "json",
                "props": "claims",
                "ids": "|".join(batch),
            },
        )
        if "error" in reply:
            raise CurationError(f"Wikidata: {reply['error'].get('info', reply['error'])}")
        for qid, item in reply["entities"].items():
            claims = item.get("claims", {})
            found[qid] = {
                prop: {
                    str(c["mainsnak"]["datavalue"]["value"])
                    for c in claims.get(prop, [])
                    if "datavalue" in c["mainsnak"]
                }
                for prop in (IPNI, GBIF)
            }
    return found


def compare(
    plant: Plant,
    name: Row,
    match: dict[str, Any],
    wikidata: dict[str, set[str]] | None,
    ask_wikidata: bool = True,
) -> tuple[list[str], list[str]]:
    """(disagreements, gaps) for one plant. A gap is an id nobody could confirm."""
    wrong, gaps = [], []

    if plant.gbif is None:
        gaps.append("no GBIF key listed")
    elif match.get("matchType") != "EXACT":
        gaps.append(f"GBIF has no exact match for {name['taxon_name']}")
    elif match["usageKey"] != plant.gbif:
        wrong.append(f"GBIF key is listed as {plant.gbif}, but GBIF gives {match['usageKey']}")
    elif match.get("status") != "ACCEPTED":
        wrong.append(f"GBIF treats this name as {match.get('status')}, but Kew accepts it")

    if not ask_wikidata:
        gaps.append(NO_CONTACT)
        return wrong, gaps
    if plant.wikidata is None or wikidata is None:
        gaps.append("no Wikidata item listed")
        return wrong, gaps
    for label, prop, ours in (
        ("IPNI id", IPNI, name["ipni_id"]),
        ("GBIF key", GBIF, str(plant.gbif or "")),
    ):
        theirs = wikidata[prop]
        if not ours or not theirs:
            gaps.append(f"{label} can't be compared with Wikidata")
        elif ours not in theirs:
            wrong.append(f"{label} is {ours}, but {plant.wikidata} has {', '.join(sorted(theirs))}")
    return wrong, gaps


def check(get: Get, plants: list[Plant], names: dict[str, Row], ask_wikidata: bool = True) -> int:
    """Print a line per plant. Returns the number of plants with a disagreement."""
    items = wikidata_ids(get, [p.wikidata for p in plants if p.wikidata]) if ask_wikidata else {}
    failed = 0
    for plant in plants:
        name = names.get(plant.wcvp_id)
        if name is None:
            wrong, gaps = [f"WCVP has no plant with id {plant.wcvp_id}"], []
        else:
            wrong, gaps = compare(
                plant,
                name,
                gbif_match(get, name),
                items.get(plant.wikidata or ""),
                ask_wikidata,
            )
        failed += bool(wrong)
        print(f"{'✗' if wrong else '?' if gaps else '✓'} {plant.slug}")
        for line in wrong:
            print(f"    disagrees: {line}")
        for line in gaps:
            print(f"    unconfirmed: {line}")
    return failed


def accepted_row(rows: list[Row], name: str) -> Row:
    """The one accepted species among same-named rows, or an error that says what to do."""
    accepted = [r for r in rows if r["taxon_status"] == "Accepted"]
    if len(accepted) == 1:
        return accepted[0]
    if not rows:
        raise CurationError(f"WCVP has no plant called {name!r}. Check the spelling.")
    if accepted:
        raise CurationError(f"WCVP accepts {len(accepted)} plants called {name!r}.")
    listing = "\n".join(
        f"  {r['taxon_name']} {r['taxon_authors']}: {r['taxon_status']}, "
        f"accepted id {r['accepted_plant_name_id'] or 'none'}"
        for r in rows
    )
    raise CurationError(f"{name!r} is not an accepted name in WCVP:\n{listing}")


def look_up(get: Get, name: Row, ask_wikidata: bool = True) -> Plant:
    """Build the plant-list entry for an accepted WCVP name."""
    match = gbif_match(get, name)
    exact = match.get("matchType") == "EXACT" and match.get("status") == "ACCEPTED"
    qids = []
    if ask_wikidata and name["ipni_id"]:
        # Search Wikidata by IPNI id and not by name, so the match can't be a namesake.
        reply = get(
            WIKIDATA,
            {
                "action": "query",
                "list": "search",
                "format": "json",
                "srsearch": f"haswbstatement:{IPNI}={name['ipni_id']}",
            },
        )
        qids = [hit["title"] for hit in reply.get("query", {}).get("search", [])]
    return Plant(
        slug=slugify(name["taxon_name"]),
        wcvp_id=name["plant_name_id"],
        gbif=match["usageKey"] if exact else None,
        wikidata=qids[0] if len(qids) == 1 else None,
    )


def as_line(plant: Plant) -> str:
    """The plants.yaml line for a plant. Unknown ids are left out."""
    parts = [f"slug: {plant.slug}", f'wcvp_id: "{plant.wcvp_id}"']
    if plant.gbif is not None:
        parts.append(f"gbif: {plant.gbif}")
    if plant.wikidata is not None:
        parts.append(f"wikidata: {plant.wikidata}")
    return f"- {{{', '.join(parts)}}}\n"


def add(
    get: Get, name: str, ask_wikidata: bool = True, confirm: Callable[[str], str] = input
) -> int:
    listed = read_curated().plants
    paths, _ = fetch_source(load_manifest()["wcvp"])
    row = accepted_row(find_name(paths[0], name), name)
    if row["taxon_rank"] != "Species":
        raise CurationError(f"{name!r} is a {row['taxon_rank'].lower()}, not a species.")
    for plant in listed:
        if plant.wcvp_id == row["plant_name_id"]:
            raise CurationError(f"{row['taxon_name']} is already listed as {plant.slug}.")

    plant = look_up(get, row, ask_wikidata)
    print(f"{row['taxon_name']} {row['taxon_authors']} ({row['family']})")
    failed = check(get, [plant], {plant.wcvp_id: row}, ask_wikidata)
    print(f"\n{as_line(plant)}")
    if failed:
        raise CurationError("The sources disagree, so nothing was added. Look into it first.")
    if confirm(f"Add this line to {PLANTS}? [y/N] ").strip().lower() not in {"y", "yes"}:
        print("Nothing was added.")
        return 0
    path = CURATED_DIR / PLANTS
    text = path.read_text()
    path.write_text(text + ("" if text.endswith("\n") else "\n") + as_line(plant))
    print("Added. Run `make species` to import it.")
    return 0


def main(args: list[str]) -> int:
    contact = os.environ.get("WIKIDATA_CONTACT", "").strip()
    with httpx.Client(timeout=30, follow_redirects=True) as client:

        def get(url: str, params: dict[str, Any]) -> dict[str, Any]:
            reply = client.get(url, params=params, headers=headers(url, contact))
            return reply.raise_for_status().json()

        try:
            match args:
                case ["check"]:
                    plants = read_curated().plants
                    paths, _ = fetch_source(load_manifest()["wcvp"])
                    records = read_wcvp(paths[0], {p.wcvp_id for p in plants})
                    names = {k: r.name for k, r in records.items()}
                    return int(check(get, plants, names, bool(contact)) > 0)
                case ["add", name] if name.strip():
                    return add(get, name, bool(contact))
                case _:
                    print('Usage: make crosscheck, or make add-plant NAME="Genus species"')
                    return 2
        except (CurationError, ValidationError) as exc:
            print(exc, file=sys.stderr)
        except httpx.HTTPError as exc:
            print(f"A source could not be reached, so nothing was checked: {exc}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
