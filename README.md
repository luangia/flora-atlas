# Flora Atlas

An interactive botanical atlas that connects plants to the natural world: where they naturally belong, the ecosystems they live in, and how their relationship with people has changed. Its geography is grounded in natural regions, not political borders. Every claim carries its evidence.

> *Every plant has a place. Every plant has a story. Not every story is fully documented.*

**Status:** Stage 9 complete. Three plants have illustrated profiles with a map, sourced facts and a list of what isn't known yet, and you can search them. (Stages 7 and 8 were dropped.) Next: the full map experience.

## Architecture in one picture

```
External datasets ──► pipeline/ (Python) ──► PostGIS (Docker) ──► exported JSON/GeoJSON/PMTiles ──► web/ (Astro, static)
                       ingest · analyse · export      build time only                              deployed to Cloudflare Pages
```

PostGIS does the analysis at build time. The published site is static files, with no server.

## Quick start

Requirements: Docker, [uv](https://docs.astral.sh/uv/), [fnm](https://github.com/Schniz/fnm) (`fnm install 24`), pnpm, make.

```bash
make setup     # install Python + Node dependencies (creates .env)
make db-up     # start PostGIS on localhost:5433
make reference # download and load the reference geography and compare it (~160 MB, first run takes several minutes)
make species   # import the listed plants from Kew's checklist (~84 MB, first run only)
make ranges    # show which ecoregions each plant's recorded range covers
make export    # write the website's files (needs tippecanoe: brew install tippecanoe)
make web-dev   # open the site at http://localhost:4321
make check     # verify the database, the Python geo stack, tests and the web build
```

`make help` lists every command.

## Adding a plant

```bash
make add-plant NAME="Coffea canephora"   # looks up and cross-checks its identifiers
make species                             # imports its names and range
```

Each plant is one line in `data/curated/plants.yaml`. It gets its own research file only when there is something to add by hand. Until then, the atlas says it hasn't been researched yet.

## Repository layout

| Path | Contents |
|---|---|
| `pipeline/` | Python data pipeline (uv-managed) |
| `db/` | SQL: `init/` runs on first database start, `migrations/` in order via `make migrate` |
| `data/curated/` | Hand-researched species content (committed) |
| `data/raw`, `interim`, `build` | Downloads and generated files (git-ignored; some sources forbid redistribution) |
| `web/` | Astro static site |

## Learn more

- [Questions people might ask](docs/FAQ.md)
- [Lessons from each stage](docs/learning/): the concepts, decisions and mistakes behind the code

## Data and licensing

Every dataset's version, licence, citation and checksum is in [pipeline/sources.yaml](pipeline/sources.yaml). Raw datasets are never committed.

- **Ecoregions:** RESOLVE Ecoregions 2017, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Dinerstein et al. (2017), *BioScience* 67(6): 534–545.
- **Plant distribution units:** WGSRPD, 2nd edition (TDWG), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Brummitt (2001).
- **Names and ranges:** World Checklist of Vascular Plants, version 16, [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). Govaerts, R. (ed.) (2026), Royal Botanic Gardens, Kew. <https://doi.org/10.34885/egs6-cp24>
- **Basemap:** made with Natural Earth.
- **Illustrations:** from Wikimedia Commons. The coffee plate (Köhler, 1887) and *Welwitschia* plate (W. H. Fitch, 1863) are in the public domain. The [*Lysimachia minoricensis* photo](https://commons.wikimedia.org/wiki/File:Lysimachia_minoricensis_kz03.jpg) is by Krzysztof Ziarnek, Kenraiz, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0), resized.
