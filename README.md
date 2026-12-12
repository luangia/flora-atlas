# Flora Atlas

An interactive botanical atlas that connects plants to the natural world: where they naturally belong, the ecosystems they live in, and how their relationship with people has changed. Its geography is grounded in natural regions, not political borders. Every claim carries its evidence.

> *Every plant has a place. Every plant has a story. Not every story is fully documented.*

**Status:** Stage 1 of 12 (project scaffold). See [the roadmap](docs/PROJECT_PLAN.md).

## Architecture in one picture

```
External datasets ──► pipeline/ (Python) ──► PostGIS (Docker) ──► exported JSON/GeoJSON/PMTiles ──► web/ (Astro, static)
                       ingest · analyse · export      build time only                              deployed to Cloudflare Pages
```

Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · decisions: [docs/DECISIONS.md](docs/DECISIONS.md)

## Quick start

Requirements: Docker, [uv](https://docs.astral.sh/uv/), [fnm](https://github.com/Schniz/fnm) (`fnm install 24`), pnpm, make.

```bash
make setup    # install Python + Node dependencies (creates .env)
make db-up    # start PostGIS on localhost:5433
make check    # verify the database, the Python geo stack, tests and the web build
```

`make help` lists every command.

## Repository layout

| Path | Contents |
|---|---|
| `pipeline/` | Python data pipeline (uv-managed) |
| `db/` | SQL: `init/` runs on first database start, `migrations/` from Stage 3 |
| `data/curated/` | Hand-researched species content (committed) |
| `data/raw`, `interim`, `build` | Downloads and generated files (git-ignored; some sources forbid redistribution) |
| `web/` | Astro static site |
| `docs/` | Plan, architecture, decisions, learning guides, implementation log |

## Data and licensing

Data sources and their licences are listed in [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md). Raw datasets are never committed.
