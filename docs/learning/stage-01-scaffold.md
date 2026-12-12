# Stage 1 — Project Scaffold & Reproducible Environment

Status: **Complete** · Prepared and implemented 2026-12-12
Plan reference: [PROJECT_PLAN.md → Stage 1](../PROJECT_PLAN.md#stage-1--project-scaffold--reproducible-environment)

---

## 1. Objective and expected outcome

**Objective:** turn an empty repository into a workspace where every later stage has a place to live and a single command to run.

**Expected outcome:** anyone, including future-you on a new laptop, can do this:

```bash
git clone https://github.com/luangia/flora-atlas.git && cd flora-atlas
make setup     # install Python + Node dependencies
make db-up     # start PostGIS in Docker
make check     # prove all three parts work
```

At the end of the stage the project still does nothing botanical. It has three working, empty rooms (database, pipeline, website) and a hallway (the Makefile) connecting them.

---

## 2. Why this stage exists

Geospatial projects fail early in boring ways: the "works on my machine" GDAL install, a database someone set up by hand and nobody can rebuild, a 400 MB shapefile committed to git. Every one of those becomes harder to fix later, once code depends on it.

This stage settles three questions once, so later stages can focus on geography:

| Question | Answer we lock in |
|---|---|
| Where does each kind of code live? | `pipeline/` (Python), `db/` (SQL), `web/` (Astro), `data/` (files) |
| How does each part get its exact dependencies? | `uv.lock`, `pnpm-lock.yaml`, a pinned Docker image tag, `.nvmrc` |
| What is committed, and what is regenerated? | Code, SQL, curated YAML and docs are committed. Downloads and build outputs are not. |

---

## 3. Dependencies

- **Previous stages:** Stage 0 (the architecture decisions: ADR-001 static + pipeline, ADR-005 Astro, ADR-006 Python + PostGIS).
- **Machine:** Docker Desktop running; Homebrew; git. All present.
- **Nothing botanical yet.** No datasets are downloaded in this stage.

---

## 4. Concepts, from intuition to detail

### 4.1 Monorepo

**Intuition:** one house with separate rooms, not three houses on different streets.

**Detail:** the pipeline and the website are different languages with different toolchains, but they share one contract: the exported JSON/GeoJSON. Keeping them in one repository means a change to the contract and the code on both sides lands in one commit and one review. Each room keeps its own manifest (`pipeline/pyproject.toml`, `web/package.json`), so neither toolchain needs to know about the other.

### 4.2 Docker: images, containers, volumes, ports

**Intuition:** an *image* is a frozen, pre-installed computer. A *container* is that computer switched on. A *volume* is an external hard drive plugged into it, so data survives when you switch it off.

**Detail:**

```
 ┌──────────── your Mac ────────────────────────────────────────┐
 │                                                               │
 │   localhost:5433 ──────┐                                      │
 │                        │ port mapping                         │
 │   ┌────────────────────▼───────────────────┐                  │
 │   │ container "db"  (Linux VM, arm64)      │                  │
 │   │   PostgreSQL 17 listening on :5432     │                  │
 │   │   + PostGIS 3.5 extension              │                  │
 │   │   /var/lib/postgresql/data ───────┐    │                  │
 │   └───────────────────────────────────┼────┘                  │
 │                                       ▼                       │
 │                      named volume "pgdata" (persists)         │
 └───────────────────────────────────────────────────────────────┘
```

- **Image tag pinning:** `imresamu/postgis:17-3.5` means PostgreSQL 17 + PostGIS 3.5. Pinning the tag means the database doesn't silently upgrade under us.
- **Port mapping `5433:5432`:** inside the container Postgres uses its normal port 5432. We expose it on your Mac as 5433, so it can't collide with any other Postgres you might install later.
- **Named volume:** `docker compose down` removes the container but keeps the data. `docker compose down -v` deletes the data too. In this project that is safe, because the database is always rebuildable from scripts (that is the point of the pipeline).
- **Healthcheck:** `pg_isready` lets `make` wait until the database actually accepts connections. Containers "start" before the service inside is ready.

**A real finding on your machine:** the official `postgis/postgis` images are published for **amd64 only** (checked 2026-12-12). On your Apple Silicon Mac they would run under emulation: slower, but it works. `imresamu/postgis` publishes the same PostGIS Dockerfiles built for **arm64 and amd64**, so it runs natively. That's the recommendation; the official image is the fallback.

### 4.3 PostgreSQL vs. PostGIS

**Intuition:** PostgreSQL is a spreadsheet engine that's very good at rows. PostGIS teaches it *shapes*.

**Detail:** PostGIS is a Postgres **extension**: a library loaded into the database that adds:
- **types:** `geometry`, `geography` (and `raster` in a separate extension);
- **functions:** around a thousand of them, e.g. `ST_Intersects`, `ST_Area`, `ST_Transform`;
- **index support:** GiST indexes over bounding boxes;
- **a CRS catalogue:** the `spatial_ref_sys` table of about 8,500 EPSG definitions.

It is enabled per database:

```sql
CREATE EXTENSION IF NOT EXISTS postgis;
SELECT postgis_full_version();   -- Stage 1 acceptance test
```

A taste of Stage 2, to show why we want it:

```sql
-- "Is this point (Windhoek) inside this polygon?" — in one line of SQL
SELECT ST_Within(ST_SetSRID(ST_MakePoint(17.08, -22.56), 4326), geom) FROM some_region;
```

### 4.4 uv, `pyproject.toml` and lockfiles

**Intuition:** `pyproject.toml` is the shopping list ("geopandas, version 1.x or newer"). `uv.lock` is the receipt (the exact version of every package, including the ones geopandas pulled in). Commit both. The receipt is what makes your environment reproducible.

**Detail:**
- `uv sync` reads the lockfile and builds `pipeline/.venv`, a private Python environment that ignores whatever else is installed on the Mac.
- `uv run <cmd>` runs a command inside that environment without "activating" anything.
- Python itself is pinned with `.python-version` (3.12), and uv can download that interpreter if needed.

### 4.5 Wheels and the "GDAL problem"

**Intuition:** GDAL is the C library that reads almost every geospatial file format. Installing C libraries by hand is where geospatial setups traditionally go wrong.

**Detail:** a Python *wheel* is a pre-compiled package. The wheels for `pyogrio` (vector I/O), `pyproj` (CRS maths, bundles PROJ) and `shapely` (geometry, bundles GEOS) each ship their own copy of the C library. So `uv sync` gives you working GDAL/GEOS/PROJ with no Homebrew installs. That's why your missing `ogr2ogr` doesn't matter yet. If we want the GDAL command line later (handy for inspecting files), we can add it then.

```
geopandas ──► pandas            (tables)
          ├─► shapely  ──► GEOS (geometry operations: union, intersection…)
          ├─► pyogrio  ──► GDAL (read/write Shapefile, GeoPackage, GeoJSON…)
          └─► pyproj   ──► PROJ (coordinate reference systems, reprojection)
```

These same three C libraries sit inside PostGIS too. That's why results agree between Python and SQL.

### 4.6 Node version pinning, pnpm and Astro

**Intuition:** the website is built by Node. If your laptop and Cloudflare's build server use different Node versions, the site can build on one and fail on the other.

**Detail:**
- You have **Node 25** from Homebrew. Odd-numbered Node releases are short-lived "current" versions; frameworks officially target the **LTS** (long-term support) even versions.
- **Recommendation:** install `fnm` (Fast Node Manager, via Homebrew) and pin **Node 24 LTS** in `web/.nvmrc`. fnm switches version automatically when you `cd` into `web/`, and Cloudflare Pages reads the same file. Your Homebrew Node 25 stays installed and untouched for other projects.
- **pnpm** is the package manager (already installed). Its lockfile pins every JS dependency, just like `uv.lock`.
- **Astro** scaffold: the minimal template, TypeScript `strict`. React and MapLibre are *not* added yet; they arrive in Stage 6 when the first map needs them.

### 4.7 Make as the task runner

**Intuition:** a menu of named commands, so you don't memorize long ones.

**Detail:** `make` is already on your Mac. Each target is a short recipe:

```make
db-up:   ## Start PostGIS and wait until it is ready
	docker compose up -d --wait db

db-psql: ## Open a SQL shell inside the database container
	docker compose exec db psql -U flora -d flora_atlas
```

Because `psql` isn't installed on your Mac, we run it *inside the container* (`docker compose exec`). The database ships with its own client. Make is chosen over alternatives (`just`, npm scripts) because it's preinstalled and language-neutral (ADR-006).

### 4.8 Configuration and secrets

- Connection settings live in `.env` (git-ignored), e.g. `DATABASE_URL=postgresql://flora:…@localhost:5433/flora_atlas`.
- `.env.example` (committed) documents the variables with harmless local defaults.
- The local DB password is a throwaway development value, never reused anywhere real.

### 4.9 What goes into git (data policy)

```
data/
├── raw/       ✗ ignored    downloads (can be re-fetched; may be large or licence-restricted)
├── interim/   ✗ ignored    intermediate files
├── build/     ✗ ignored    exported artifacts (regenerated by `make`)
└── curated/   ✓ committed  hand-researched YAML. This is original work and can't be regenerated.
```

There's a licensing reason as well as a size reason. WorldClim forbids redistribution (ADR-012), and a public GitHub repo *is* redistribution. Ignoring `data/raw/` protects against that.

---

## 5. How the pieces relate

```
                    make  (one entry point)
         ┌────────────┼──────────────────┐
         ▼            ▼                  ▼
   docker compose   uv (Python 3.12)   fnm + pnpm (Node 24)
         │            │                  │
         ▼            ▼                  ▼
   PostGIS 17/3.5   pipeline/.venv     web/node_modules
   (container,      geopandas, psycopg astro
    volume pgdata)        │                  ▲
         ▲                │ SQL over         │ reads exported files
         └──── :5433 ─────┘ DATABASE_URL     │ (from Stage 6)
                          │                  │
                          └──► data/build/ ──┘
```

- In Stage 1 only the **vertical** arrows exist: each tool can create its own environment.
- The **horizontal** connection (Python → PostGIS) is checked with one smoke test.
- The pipeline → `data/build/` → web path stays empty until Stage 6.

---

## 6. How it fits the architecture

This stage builds the frame of the "spatial pipeline + static atlas" (ADR-001):
- `db/` + `docker-compose.yml` = the **analytical engine** (build time only, never deployed).
- `pipeline/` = the **ingest / analysis / export** code.
- `web/` = the **static site** that gets deployed to Cloudflare Pages.

Note what's *not* in the deploy path: Docker, Python and PostGIS never run in production. Only `web/dist/` is uploaded.

---

## 7. Implementation approach

1. **Repository skeleton:** create the folders, with `.gitkeep` files so git tracks empty ones; expand `.gitignore`.
2. **Database:** `docker-compose.yml` with one `db` service (pinned image, named volume, healthcheck, port 5433); `db/init/001_extensions.sql` to enable PostGIS on first start.
3. **Pipeline:** `uv init --package` in `pipeline/`, src layout (`src/flora_pipeline/`); dependencies `geopandas` and `psycopg[binary]`; dev dependencies `pytest` and `ruff`; one smoke-test module, `flora_pipeline.check`, that imports the geo stack and asks PostGIS for its version.
4. **Web:** install fnm, pin Node 24; `pnpm create astro` (minimal, strict TypeScript) in `web/`; a placeholder page with the project name.
5. **Glue:** `Makefile` (`setup`, `db-up`, `db-down`, `db-reset`, `db-psql`, `check`, `web-dev`, `help`); `.env.example`; `README.md` with quick-start.
6. **Docs:** implementation log entry, lessons learned, and a commit.

Deliberately **not** in this stage: database tables (Stage 3), any downloads (Stage 2), React/MapLibre (Stage 6), CI and deploy (Stage 12).

---

## 8. Expected files

```
flora-atlas/
├── .gitignore               (expanded)
├── .env.example
├── README.md
├── Makefile
├── docker-compose.yml
├── db/
│   ├── init/001_extensions.sql
│   └── migrations/.gitkeep
├── data/{raw,interim,build,curated}/.gitkeep
├── pipeline/
│   ├── .python-version
│   ├── pyproject.toml
│   ├── uv.lock
│   ├── src/flora_pipeline/{__init__.py, check.py}
│   └── tests/test_smoke.py
└── web/
    ├── .nvmrc
    ├── package.json, pnpm-lock.yaml, astro.config.mjs, tsconfig.json
    └── src/pages/index.astro
```

---

## 9. Testing and acceptance criteria

| # | Criterion | How we check it |
|---|---|---|
| 1 | PostGIS starts and is healthy | `make db-up` returns; `docker compose ps` shows `healthy` |
| 2 | PostGIS is enabled | `make db-psql` → `SELECT postgis_full_version();` shows PostGIS 3.5 and its GEOS/PROJ versions |
| 3 | Container runs natively | `docker compose exec db uname -m` prints `aarch64` |
| 4 | Data persists | Create a scratch table, run `make db-down && make db-up`, and the table is still there |
| 5 | Python geo stack works | `uv run python -m flora_pipeline.check` prints geopandas/shapely/pyproj/GDAL versions |
| 6 | Python ↔ PostGIS connects | The same check prints the PostGIS version over `DATABASE_URL` |
| 7 | Tests run | `uv run pytest` passes (skips the DB test cleanly if the DB is down) |
| 8 | Web builds | `pnpm build` in `web/` succeeds; `pnpm dev` serves the placeholder |
| 9 | Node is pinned | `node -v` inside `web/` prints v24.x |
| 10 | Data policy holds | `git check-ignore data/raw/x.zip` matches; `git check-ignore data/curated/x.yaml` does not |
| 11 | One-command health | `make check` runs 2, 5, 6 and 8 together |
| 12 | Fresh clone works | Clone to a temporary folder, run the README quick-start, and it passes |

---

## 10. Questions to test your understanding

1. If you run `docker compose down -v`, what is lost, and why is that acceptable in *this* project?
2. Why commit `uv.lock` but not `pipeline/.venv/`?
3. Why don't we need Homebrew's GDAL for GeoPandas to read a shapefile?
4. Why expose the database on 5433 instead of 5432?
5. Why would committing `data/raw/` to a *public* repo be a licensing problem, not just a size problem?

---

## 11. Lessons learned

- **Mounting `db/init/` replaces the image's own init scripts.** The image would otherwise have enabled `postgis_topology` and `postgis_tiger_geocoder` too. Now `001_extensions.sql` is the single, explicit list of extensions we use.
- **Two GEOS versions.** shapely bundles GEOS 3.14.1, while PostGIS uses GEOS 3.11.1. Python and SQL use the same engine but at different versions, so edge cases (validity repair, slivers) can differ. In Stage 2, decide on *one* place to repair geometries (PostGIS) and test against it.
- **Astro scaffolding into a non-empty folder** silently creates a randomly named folder instead. Scaffold first, then add files like `.nvmrc`.
- **Astro 7's dev server goes to the background** when it isn't attached to a terminal. Stop it with `astro dev stop`, not `kill`. In a normal terminal, `make web-dev` runs in the foreground as usual.
- **Dev HTML differs from build HTML:** dev mode adds `data-astro-source-*` attributes to tags. Test against `pnpm build` output, not dev output.
- **`-include .env` is read when make starts.** On a fresh clone, the first `make setup` creates `.env`, but that same run doesn't see its values. Later commands do, which is why the quick-start is three separate commands.
