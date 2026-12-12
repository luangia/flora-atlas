# Flora Atlas — Architecture Decision Records

Format: Context → Decision → Alternatives → Consequences.
Status values: **Proposed** (awaiting your approval) · **Accepted** · **Superseded**.

| ADR | Title | Status |
|---|---|---|
| 001 | Spatial pipeline + static atlas (no runtime backend) | Proposed |
| 002 | WCVP/WGSRPD as authoritative range; ecoregions as natural expression | Proposed |
| 003 | Evidence-driven model with explicit coverage records | Proposed |
| 004 | MapLibre GL JS + PMTiles, self-built Natural Earth basemap | Proposed |
| 005 | Astro + React islands + TypeScript | Accepted (2026-12-11) |
| 006 | Python (uv, GeoPandas) + PostGIS for the pipeline | Proposed |
| 007 | Store in EPSG:4326, measure in equal-area | Proposed |
| 008 | Curated content as YAML in git | Proposed |
| 009 | Occurrences never establish native status | Proposed |
| 010 | Political boundaries optional and off by default | Proposed |
| 011 | Cloudflare Pages hosting; server deferred | Accepted (2026-12-11) |
| 012 | WorldClim 2.1 for climate (non-commercial, summaries only) | Accepted (2026-12-11) |
| 013 | Narrow endemics: specimen-based EOO/AOO as inferred extent | Deferred (2026-12-12) |

---

<a id="adr-001"></a>
## ADR-001 — Spatial pipeline + static atlas

**Context.** The analytical work (overlays, cleaning, raster sampling) happens only when data changes. The MVP has 3–4 species. Free hosting and low operational burden matter; learning spatial SQL matters too.

**Decision.** Run PostGIS at build time as the analytical source of truth; export versioned, schema-validated artifacts (JSON, GeoJSON, PMTiles); serve a static site.

**Alternatives.** (a) FastAPI + PostGIS at runtime — realistic, but adds hosting, cold starts and ops with no MVP feature that needs it. (b) No database, GeoPandas only — simpler, but loses the spatial-SQL learning goal and index-backed analysis. (c) Supabase — managed PostGIS, but vendor coupling and free-tier limits.

**Consequences.** + Free, fast, robust hosting; + clear boundary (the export contract). − No user-driven spatial queries at runtime (post-MVP). Upgrade path: put FastAPI in front of the same database.

---

## ADR-002 — Authoritative range from WCVP/WGSRPD, expressed via ecoregions

**Context.** The product must present natural, not political, geography, but the scientific standard for plant ranges (WCVP) records them in WGSRPD units, many of which follow political lines.

**Decision.** Use WCVP/WGSRPD as the *recording* of native/introduced status. Present the range as one dissolved shape. Express natural identity through RESOLVE ecoregions, biomes and realms derived by spatial overlay (labelled `inferred`).

**Alternatives.** (a) Draw ranges from GBIF points (convex hulls/alpha shapes) — conflates observations with nativeness. (b) IUCN range polygons — finer, but exist for few plants and carry restrictive terms. (c) Hand-digitise ranges from literature — accurate for a few species but unscalable and error-prone.

**Consequences.** + Authoritative, citable, consistent across species. − Coarse; needs explicit caveats and occurrence corroboration.

---

## ADR-003 — Evidence-driven model with explicit coverage

**Context.** Species differ wildly in documentation. A rigid schema would force invented content or render broken pages.

**Decision.** Independent entity tables (claims, interactions, events, distributions, occurrences, assessments), each row carrying `evidence_class`, `verification`, and citations; plus a `coverage` table recording what was searched and found per topic.

**Alternatives.** (a) One wide `species` table — forces fixed fields. (b) Document store (one JSON blob per species) — flexible but hard to query, validate, and attach provenance per claim.

**Consequences.** + Thin and rich profiles are equally valid; + "undocumented" is a recorded finding. − More joins; more authoring discipline.

---

## ADR-004 — MapLibre GL JS + PMTiles, Natural Earth basemap

**Context.** We need full cartographic control (parchment land, no borders), vector data, and serverless delivery.

**Decision.** MapLibre GL JS with the `pmtiles` protocol; basemap built from Natural Earth via tippecanoe. GBIF density tiles may be considered later as an optional live layer.

**Alternatives.** Leaflet (simpler, raster-centric), OpenLayers (strong projections, heavier), deck.gl (big data, overkill), Mapbox GL (non-open licence).

**Consequences.** + Open, styleable, globe projection. − Steeper style-spec learning curve; we own basemap generation.

---

## ADR-005 — Astro + React islands + TypeScript

**Context.** Mostly editorial content with a few highly interactive components.

**Decision.** Astro for static pages; React for the map, search and timeline islands; TypeScript types generated from the export JSON Schema.

**Alternatives.** Next.js (popular; server features unused), SvelteKit (excellent; smaller map ecosystem), plain Vite SPA (worse SEO/first paint for content).

**Consequences.** + Minimal JS on prose pages; + React skills transferable. − Two component models (Astro + React) to learn. *Accepted 2026-12-11: you left the choice to engineering judgment.*

---

## ADR-006 — Python + PostGIS pipeline

**Context.** Need to load, repair, analyse vector and raster data reproducibly on macOS arm64 without a system GDAL.

**Decision.** `uv`-managed Python 3.12 with GeoPandas, Shapely 2, pyogrio, rasterio, h3; PostGIS 3 in Docker; Make as the orchestrator.

**Alternatives.** R (sf/terra) — excellent for analysis, weaker for web tooling; DuckDB Spatial — great lightweight alternative; Dagster/Prefect — unnecessary orchestration.

**Consequences.** + Industry-standard stack; + wheels bundle GDAL. − Docker required.

---

## ADR-007 — EPSG:4326 storage, equal-area measurement

**Decision.** Store all geometries as SRID 4326. Compute areas/overlaps in EPSG:6933 (or `geography`). Record the CRS used in every derived row.

**Consequences.** + Interoperable storage; + correct km². − Transform cost at analysis time (negligible at our scale).

---

## ADR-008 — Curated content as YAML in git

**Context.** Ecology, history and characteristics require human research; we need reviewable diffs and validation.

**Decision.** One YAML file per species under `data/curated/`, validated by Pydantic, loaded into PostGIS. Claims marked `unverified_lead` cannot be exported.

**Alternatives.** Headless CMS (overkill), editing rows directly in SQL (no review trail), Markdown with front-matter (weaker structure for citations).

**Consequences.** + Git history is the editorial audit log. − YAML authoring needs a schema reference.

---

## ADR-009 — Occurrences never establish native status

**Decision.** GBIF occurrences never establish or change *establishment status* (native/introduced). They are classified *relative to* the WCVP range (`inside_native`, `inside_introduced`, `outside_recorded`) and shown as observations. They never extend a native range beyond WCVP's native units, and "outside recorded range" is never labelled "introduced". (ADR-013 allows vetted specimens to describe the *extent within* a native unit. That narrows the shape; it does not change the status.)

**Consequences.** + Scientifically honest. − Some users may expect dots to "be" the range; UI copy must explain.

---

## ADR-010 — Political boundaries optional, off by default

**Decision.** Natural Earth admin-0 lines available as a toggle, styled as a faint hairline beneath natural features. Country names never label a species' range.

**Consequences.** + Natural geography leads. − Some users want country context; the toggle and optional place labels cover it.

---

## ADR-011 — Cloudflare Pages hosting; server deferred

**Context.** You already run a free Cloudflare Pages site with Web Analytics and like the visit tracking. ADR-001 means the MVP is static.

**Decision.** Deploy to Cloudflare Pages and enable Cloudflare Web Analytics (cookie-less, so no consent banner is needed). If a PMTiles file exceeds the Pages per-file limit (25 MiB at time of writing, ⚠ verify), serve it from Cloudflare R2 with CORS and range requests.

**Will a server be needed later?** Not for the MVP. A server becomes worth it only if we add:
- runtime spatial queries, such as "plants whose range intersects the area I drew";
- a collection too large to pre-build as static files (hundreds of species or more);
- live data, such as fresh GBIF queries per visit.

**If a free host lead appears**, check it for: PostgreSQL with the **PostGIS extension** (many managed Postgres free tiers lack it), persistent storage, at least ~1 GB RAM, and no sleep-on-idle (or acceptable cold starts). The upgrade path would be FastAPI in front of the same PostGIS schema, with the static site staying on Cloudflare. Cloudflare Workers + D1 cannot do this, because D1 is SQLite without spatial functions.

**Consequences.** + Free, fast, uses your existing account and analytics. − A runtime API, if ever needed, will live on a second host.

---

## ADR-012 — WorldClim 2.1 for climate

**Context.** WorldClim allows academic and non-commercial use and forbids redistribution or commercial use without prior permission (verified on worldclim.org on 2026-12-12). The licence explicitly allows maps in *academic research articles*; a public web atlas isn't covered by that clause. Flora Atlas is a non-commercial portfolio project.

**Decision.** Use WorldClim 2.1 (30 arc-second bioclim variables). Ship only derived **summaries** (per-species envelopes), never raster tiles or files. Cite Fick & Hijmans (2017).

**Alternatives.** CHELSA: more permissive, but it has a different baseline period and larger files.

**Consequences.** + Most widely cited climate dataset. − If the project ever becomes commercial, revisit this (switch to CHELSA or ask for permission).

**Update 2026-12-12 — raster display requested.** You want to show WorldClim rasters on the map as a climate overlay. That counts as redistribution, so it needs the authors' permission. A permission email has been drafted, to be sent to info@worldclim.org.
- **Until permission is granted:** the plan above stands, with summaries only.
- **If granted:** add a downsampled, clipped raster overlay. Use a few bioclim variables (e.g. BIO1 annual mean temperature, BIO12 annual precipitation) at reduced resolution, served as raster PMTiles or a COG (cloud-optimized GeoTIFF) for display only, with no download link. Record the permission (date, who granted it, scope) as a `source` note.
- **If declined:** keep summaries only, or use CHELSA for the overlay (⚠ verify its licence).

---

## ADR-013 — Narrow endemics: specimen-based extent within the recorded unit

> **Deferred 2026-12-12.** The Pacific Northwest species was dropped and *Lysimachia minoricensis* restored. The approach is kept on file for any future narrow endemic. Lysimachia is Extinct in the Wild, so a specimen-based extent would only describe its *historical* wild sites.

**Context.** WCVP records *Campanula piperi* as native to the WGSRPD unit "Washington", which is the entire state. Shown as is, the plant's range would be a state outline. That is political geography and is badly misleading. The same will happen for any narrow endemic whose unit is a large state or country.

**Decision.** When a species occupies a small fraction of its recorded unit(s), show two layers:
1. **Recording unit** (WCVP/WGSRPD, `documented` status): drawn as a faint outline labelled "recorded in", never as a filled range.
2. **Inferred extent** (`inferred`): computed from *vetted* herbarium specimens (preserved specimens, low coordinate uncertainty, inside the native unit) using IUCN-style methods. **EOO** is the minimum convex polygon; **AOO** is the count of occupied 2 × 2 km cells. Both are computed in an equal-area CRS and carry method text, specimen counts and a date range.

The ecoregion overlap (Stage 5) uses the inferred extent for these species, with the method stated.

**Alternatives.** (a) Show the state as the range: political, wrong. (b) Hand-digitize a range from flora descriptions: accurate but not reproducible. (c) Use the occurrence hull for all species: contradicts ADR-009 for widespread and cultivated species.

**Consequences.** + Honest, reproducible, uses a real conservation-science method. − Extent depends on collecting effort, so a small EOO can partly reflect under-collection. The UI must say so.
