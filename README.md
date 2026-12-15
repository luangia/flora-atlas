# Flora Atlas

An interactive botanical atlas that connects plants to the natural world: where they naturally belong, the ecosystems they live in, and how their relationship with people has changed. Its geography is grounded in natural regions, not political borders. Every claim carries its evidence.

> *Every plant has a place. Every plant has a story. Not every story is fully documented.*

**Status:** Stage 2 of 12 complete (reference geography). Next: the evidence-driven data model.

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
make reference # download and load the reference geography (~160 MB, first run takes several minutes)
make check     # verify the database, the Python geo stack, tests and the web build
```

`make help` lists every command.

## Repository layout

| Path | Contents |
|---|---|
| `pipeline/` | Python data pipeline (uv-managed) |
| `db/` | SQL: `init/` runs on first database start, `migrations/` in order via `make migrate` |
| `data/curated/` | Hand-researched species content (committed) |
| `data/raw`, `interim`, `build` | Downloads and generated files (git-ignored; some sources forbid redistribution) |
| `web/` | Astro static site |

## Data and licensing

Every dataset's version, licence, citation and checksum is in [pipeline/sources.yaml](pipeline/sources.yaml). Raw datasets are never committed.

- **Ecoregions:** RESOLVE Ecoregions 2017, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Dinerstein et al. (2017), *BioScience* 67(6): 534–545.
- **Plant distribution units:** WGSRPD, 2nd edition (TDWG). Brummitt (2001).
- **Basemap:** made with Natural Earth.
