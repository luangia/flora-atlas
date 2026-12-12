# Flora Atlas — Architecture

Status: **Proposed (Stage 0)** · Last updated: 2026-12-11
Decisions referenced here are recorded in [DECISIONS.md](DECISIONS.md). Sources are evaluated in [DATA_SOURCES.md](DATA_SOURCES.md).

---

## 1. Architectural thesis

Flora Atlas has **two very different workloads**:

1. **Heavy, infrequent, analytical work** — loading large reference datasets, repairing geometries, intersecting ranges with ecoregions, cleaning occurrence records, sampling rasters. This happens when *data* changes, not when a *user visits*.
2. **Light, frequent, presentational work** — rendering a profile, panning a map, searching 3–4 species.

So the architecture is **"spatial pipeline + static atlas"** (ADR-001):

- A **build-time geospatial pipeline** (Python + PostGIS) is the analytical engine and the source of truth.
- It **exports versioned, schema-validated artifacts** (JSON, GeoJSON, PMTiles).
- A **static frontend** (Astro + React islands + MapLibre) renders them. No runtime server, free hosting, nothing to keep alive.

PostGIS is used for exactly what it is good at — spatial SQL, indexes, overlays — rather than as a request-serving database we don't yet need. If the collection grows past what static artifacts can carry, the same database can sit behind an API later without changing the data model.

```
                        ┌────────────────────────── BUILD TIME ───────────────────────────┐
                        │                                                                 │
 External sources       │   ingest/            PostGIS (Docker)            export/         │     Static site
 ─────────────────      │   ───────            ────────────────            ───────         │     ───────────
 WCVP / WGSRPD   ──────▶│   download+checksum  reference geography  ───▶  species/*.json ─┼──▶  Astro pages
 RESOLVE         ──────▶│   validate/repair    taxa, names              (schema-validated) │     (profiles,
 Natural Earth   ──────▶│   normalise CRS      claims + evidence         ranges/*.geojson ─┼──▶   search)
 GBIF            ──────▶│   clean occurrences  distributions             tiles/*.pmtiles ─┼──▶  MapLibre map
 Wikidata        ──────▶│                      occurrences               credits.json ────┼──▶  Credits page
 DEM / climate   ──────▶│   analysis/          derived overlaps                            │
                        │   overlays, joins,   coverage / gaps                             │
 Curated YAML    ──────▶│   raster sampling    sources (provenance)                        │
 (hand-researched,      │                                                                 │
  in git)               └─────────────────────────────────────────────────────────────────┘
```

---

## 2. Components

| Component | Responsibility | Technology |
|---|---|---|
| **Downloader** | Fetch raw datasets reproducibly; record URL, version, checksum, retrieval date, license into `sources`. | Python, `httpx` |
| **Reference geography loader** | Load WGSRPD, RESOLVE, Natural Earth; reproject; validate/repair; index. | GeoPandas + pyogrio → PostGIS |
| **Taxon loader** | WCVP names & distributions; identifier crosswalk; Wikidata common names. | Python, `pandas`, SPARQL |
| **Curated content loader** | Read hand-researched YAML (ecology, history, characteristics, illustrations) and validate it. | Pydantic models |
| **Occurrence pipeline** | GBIF fetch, cleaning, range classification, hex aggregation. | `pygbif`/`httpx`, `h3`, PostGIS |
| **Analysis** | Range dissolve, ecoregion overlap, environmental envelopes. | PostGIS SQL, `rasterio`, `numpy` |
| **Exporter** | Produce artifacts with an explicit, versioned contract. | Python, tippecanoe, JSON Schema |
| **Frontend** | Profiles, search, atlas map, timeline, credits. | Astro, React (islands), TypeScript, MapLibre GL JS, PMTiles |

### Repository layout (target)

```
FloraAtlas/
├── docs/                    # this documentation
├── docker-compose.yml       # PostGIS
├── Makefile                 # one entry point for every pipeline step
├── db/
│   └── migrations/          # numbered plain-SQL migrations
├── pipeline/                # uv-managed Python package
│   ├── pyproject.toml
│   └── src/flora_pipeline/
│       ├── ingest/          # one module per source
│       ├── curate/          # YAML loading + validation
│       ├── analysis/        # overlays, occurrence classification, rasters
│       └── export/          # artifact builders
├── data/
│   ├── raw/                 # git-ignored downloads
│   ├── interim/             # git-ignored
│   ├── curated/             # COMMITTED: hand-researched YAML per species
│   └── build/               # git-ignored artifacts copied into web/public
└── web/                     # Astro site
    ├── src/content/         # (generated) species JSON consumed at build
    ├── src/components/
    └── public/tiles/        # PMTiles
```

---

## 3. How the five dimensions interact

The five content dimensions are **views**, not tables. Underneath, a small number of entity types connect through the **taxon** (who) and **geographic features** (where), and everything is qualified by **evidence** (how we know).

```
                      ┌──────────────┐
                      │    SOURCE    │◀───────────── every row of every kind cites ≥1 source
                      └──────┬───────┘
                             │ cited by
     ┌───────────────────────┼─────────────────────────────────────────┐
     │                       │                                         │
┌────▼─────┐   has     ┌─────┴──────┐  located in  ┌──────────────────┐ │
│  TAXON   │──────────▶│DISTRIBUTION│─────────────▶│ GEOGRAPHIC       │ │
│ (identity)│  range   │ (establish-│              │ FEATURE          │ │
└────┬─────┘  records  │  ment means)│             │ WGSRPD unit,     │ │
     │                 └────────────┘              │ ecoregion, biome,│ │
     │ observed as     ┌────────────┐  falls in    │ realm, place     │ │
     ├────────────────▶│ OCCURRENCE │─────────────▶│                  │ │
     │                 └────────────┘  (derived)   └────────▲─────────┘ │
     │ described by    ┌────────────┐                       │ at place  │
     ├────────────────▶│   CLAIM    │ (characteristics,     │ (optional)│
     │                 └────────────┘  adaptations, …)      │           │
     │ interacts with  ┌────────────┐                       │           │
     ├────────────────▶│INTERACTION │                       │           │
     │                 └────────────┘                ┌──────┴─────┐     │
     │ experienced     ─────────────────────────────▶│ HISTORICAL │     │
     │                                               │   EVENT    │     │
     │ assessed by     ┌────────────┐                └────────────┘     │
     ├────────────────▶│CONSERVATION│                                   │
     │                 └────────────┘                                   │
     │ knowledge state ┌────────────┐                                   │
     └────────────────▶│  COVERAGE  │◀──────────────────────────────────┘
                       │  / GAP     │  "what have we looked for, and found?"
                       └────────────┘
```

| Dimension (view) | Built from |
|---|---|
| A. Botanical identity | `taxon`, `taxon_name`, `claim` (category = characteristic), `illustration` |
| B. Natural geography | `distribution` (native) → `geographic_feature` (WGSRPD); `derived_overlap` → ecoregion / biome / realm; environmental envelope claims |
| C. Ecological relationships | `interaction`, `claim` (category = adaptation, habitat) |
| D. History & movement | `historical_event` (+ optional place), `claim` (category = evolutionary) |
| E. Present-day & knowledge | `distribution` (introduced/naturalized/cultivated), `occurrence` aggregates, `conservation_assessment`, `coverage` |

Interaction examples:

- *Natural geography × ecology:* the ecoregions overlapping a native range give the **biome context** that ecological claims are read against ("fog-dependent" means something in the Namib).
- *Natural geography × present-day:* occurrences are **classified relative to** the authoritative range, producing the native-vs-elsewhere comparison — the occurrence never *changes* the range.
- *History × geography:* an event may reference a place feature (Mocha, Yemen; Amsterdam Hortus); the map shows *events at places*, not inferred routes.

---

## 4. Data model

Plain PostgreSQL + PostGIS. Storage CRS **EPSG:4326**; area/length calculations in an **equal-area CRS** (EPSG:6933 or `geography`) — ADR-007.

### 4.1 Provenance core

```sql
source            -- a dataset, publication, web page, or image repository
  id, kind (dataset|publication|webpage|image_repository|expert_curation),
  title, publisher, url, doi, version, license, license_url,
  attribution_text, retrieved_at, checksum, notes

citation          -- a specific use of a source (page, record id, figure)
  id, source_id → source, locator (e.g. "p. 412", "occurrence 1234"), quote_excerpt (short)

evidence_class    -- enum: documented | inferred | uncertain | undocumented
verification      -- enum: unverified_lead | verified | disputed
```

Every content row has `evidence_class`, `verification`, and ≥1 `citation` via a join table. A DB constraint + validator reject rows without them.

### 4.2 Identity

```sql
taxon             -- id, accepted_name, authorship, rank, family, genus,
                  -- wcvp_id, ipni_id, gbif_taxon_key, wikidata_qid, slug
taxon_name        -- taxon_id, name, kind (synonym|common), language (BCP-47), source
illustration      -- taxon_id, image_url, creator, work_title, year, license,
                  -- depicts_taxon_verified (bool), kind (plate|herbarium_specimen|photo)
```

### 4.3 Space

```sql
geographic_feature   -- id, scheme (wgsrpd_l3|resolve_ecoregion|resolve_biome|
                     --           resolve_realm|place|natural_earth_land…),
                     -- code, name, parent_id, geom (MultiPolygon/Point, 4326), source_id
distribution         -- taxon_id, feature_id (WGSRPD unit), establishment_means
                     -- (native|introduced|naturalized|cultivated|extinct|doubtful|
                     --  location_doubtful), evidence_class, source
occurrence           -- gbif_id, taxon_id, geom (Point), coordinate_uncertainty_m,
                     -- event_date, basis_of_record, establishment_means_reported,
                     -- dataset_key, license, issues[], kept (bool), drop_reason,
                     -- range_relation (inside_native|inside_introduced|outside_recorded)
derived_extent       -- taxon_id, kind (eoo|aoo), geom, area_km2, n_specimens,
                     -- year_min, year_max, method, crs_used, run_id,
                     -- evidence_class='inferred'   (post-MVP, ADR-013 deferred)
derived_overlap      -- taxon_id, feature_id (ecoregion/biome/realm), overlap_km2,
                     -- share_of_range, method, crs_used, run_id, evidence_class='inferred'
```

### 4.4 Ecology, time, conservation

```sql
claim                -- taxon_id, category (characteristic|adaptation|habitat|
                     -- evolutionary|environmental_envelope), statement, structured_value (jsonb),
                     -- evidence_class, verification
interaction          -- taxon_id, interaction_type (pollinated_by|dispersed_by|
                     -- symbiont_of|host_of|…), partner_name, partner_external_id,
                     -- evidence_class, verification
historical_event     -- taxon_id, event_type (domestication|cultivation|introduction|
                     -- naturalization|description|trade|extinction_in_wild|…),
                     -- date_edtf (e.g. "15XX", "1714", "1690~/1700~"),
                     -- year_earliest, year_latest, place_feature_id (nullable),
                     -- narrative, evidence_class, verification
conservation_assessment -- taxon_id, assessor (IUCN|national…), category, scope
                     -- (global|regional), assessed_year, criteria, source
```

### 4.5 Knowledge state — the crucial table

```sql
coverage             -- taxon_id, dimension (identity|geography|ecology|history|present_day),
                     -- topic (e.g. 'pollination', 'domestication', 'illustration'),
                     -- status: not_reviewed | reviewed_nothing_found | partial | substantial,
                     -- reviewed_at, reviewer_note, sources_consulted[]
```

**Why this exists:** the *absence* of `interaction` rows is ambiguous — it could mean "we never looked" or "we looked carefully and the pollinator is undocumented". Those are scientifically different statements and the UI must say different things. `coverage` makes "undocumented" a **recorded finding with its own provenance** ("searched GloBI, BHL and Google Scholar on 2026-12-20; no pollination studies found"), never an inference from emptiness.

### 4.6 Curated YAML (authoring format)

Hand-researched content lives in `data/curated/<slug>.yaml`, reviewed in git diffs, validated by Pydantic, loaded into PostGIS. Example shape (illustrative only — not real data):

```yaml
taxon: coffea-arabica
claims:
  - category: adaptation
    statement: "…"
    evidence: documented
    verification: unverified_lead      # becomes 'verified' after reading the source
    citations: [{source: davis-2019, locator: "p. 3"}]
coverage:
  - {dimension: ecology, topic: pollination, status: partial, sources_consulted: [globi, bhl]}
```

---

## 5. Handling incomplete information

| Situation | Data state | UI behaviour |
|---|---|---|
| Rich, verified content | rows, `verified` | Full section. Evidence badge on each claim. |
| Content from a credible source but not directly established | `inferred` (e.g. ecoregion overlap) | Shown with an "inferred" marker and a one-line method note. |
| Conflicting sources / legend | `uncertain` | Shown, explicitly framed ("traditionally told…; no contemporary record"). |
| Looked for, nothing found | `coverage.status = reviewed_nothing_found` | A designed "Not yet documented" panel naming what was searched and when — framed as a research gap, not an absence. |
| Not looked for yet | `coverage.status = not_reviewed` or no coverage row | Section hidden or collapsed with "Not yet researched for this atlas" (only in a dev/"show gaps" mode for MVP). |
| Unverified lead | `verification = unverified_lead` | **Never published.** Build fails if exported. |

Navigation stays constant (the same five sections in the same order for every plant); **section bodies adapt**. A thin profile should look like a deliberate archive card with honest blanks, not a broken page.

---

## 6. Geospatial design

### 6.1 Authoritative range vs. observations (ADR-002, ADR-009)

- **Range (polygons)** = WCVP distribution coded to WGSRPD Level-3 units. Expert-curated, coarse, authoritative for *establishment means*.
- **Observations (points)** = GBIF occurrences. Precise-ish, biased by where people look, mixed native/cultivated, **never** used to create or alter a native range.
- The map visually separates them: ranges are fills/hatching; observations are binned density, never confused by color.

### 6.2 Natural geography as identity

WGSRPD Level-3 units often coincide with political units (that is a known property of the scheme). To keep identity natural:

1. Dissolve all native units into **one range geometry** — users see a shape, not a country list.
2. Intersect it with **RESOLVE ecoregions/biomes/realms**, reported by area share.
3. Corroborate with occurrences inside the range (which ecoregions actually contain cleaned records?).
4. **Coarse recording units**: when a unit is larger than the plant's real native area (e.g. Lysimachia, likely recorded as all the Balearic Islands), say so in the method note. ADR-013 (deferred) describes a specimen-based extent for future narrow endemics.
5. Political boundaries: Natural Earth admin-0, **off by default**, a thin muted line when on.

### 6.3 Projections

| Purpose | CRS | Why |
|---|---|---|
| Storage & exchange | EPSG:4326 (WGS 84 lon/lat) | Universal; what sources ship in; GeoJSON spec. |
| Area & overlap | EPSG:6933 (WGS 84 / NSIDC EASE-Grid 2.0 Global) or PostGIS `geography` | Equal-area: km² are comparable at any latitude. |
| Interactive map | Web Mercator / MapLibre globe | Tiling standard; globe avoids high-latitude area inflation at low zoom. |
| Static overview "plates" (optional) | Equal Earth (EPSG:8857) via d3-geo | Equal-area, attractive for atlas-style figures. |

### 6.4 MVP spatial capabilities

| Capability | MVP? | Notes |
|---|---|---|
| Overlay native range with biogeographical regions | ✅ | Stage 5 |
| Ecoregions overlapping a native range | ✅ | Stage 5, with scale-mismatch caveat |
| Explore occurrences geographically | ✅ | Stage 7, H3-binned |
| Native vs. introduced comparison | ✅ | Stage 10 |
| Climate / elevation relationships | ✅ (summary) | Stage 8, envelopes only |
| Visualising change over time | ⚠️ minimal | Stage 11: historical events only; no occurrence time series |
| Runtime spatial filtering by user-drawn area | ❌ | Post-MVP (needs API or client-side spatial index) |
| Species distribution models | ❌ | Non-goal |

### 6.5 Delivery formats

- **PMTiles** for reference layers (ecoregions, land, rivers): a single static file served with HTTP range requests — vector tiles without a tile server.
- **GeoJSON** for small per-species layers (simplified range, H3 cells) — easy to inspect and style.
- **JSON** for profile content, validated against a schema shared by pipeline and frontend.

---

## 7. Technology recommendations

| Area | Recommendation | Alternatives considered | Why this choice |
|---|---|---|---|
| **Frontend framework** | **Astro** + **React islands** + TypeScript | Next.js; SvelteKit; plain Vite + React | Content-first, static by default, ships zero JS for prose sections; React only where interactive (map, search, timeline). Next.js is more popular but optimised for server/runtime features we're deliberately not using. SvelteKit is excellent but React has the larger map ecosystem (react-map-gl). |
| **Interactive maps** | **MapLibre GL JS** (+ `pmtiles` protocol) | Leaflet; OpenLayers; deck.gl; Mapbox GL | Open-source vector rendering, full style control (needed for a border-free, parchment cartography), globe projection. Leaflet is simpler but raster-oriented and weaker at styling. OpenLayers has superb projection support but a heavier API. deck.gl is for very large data — overkill here, can be added as a layer later. Mapbox GL is non-open since v2. |
| **Basemap** | Self-built from **Natural Earth** → PMTiles | Protomaps/OSM basemap; MapTiler; Stadia | We need *natural* features without political clutter; Natural Earth is public domain and small at the scales we use. OSM basemaps are street-centric and carry ODbL obligations. |
| **Backend** | **None at runtime** (static) | FastAPI + PostGIS; Supabase; pg_featureserv/Martin | Nothing in the MVP needs per-request computation. Avoids hosting cost and ops. FastAPI is the natural upgrade path (ADR-001). |
| **Spatial database** | **PostGIS 3.x** in Docker | SpatiaLite; DuckDB Spatial; GeoPackage files only | Industry standard, best learning value, mature overlay functions. DuckDB Spatial is a strong, lighter alternative for analytics — worth a learning aside later. |
| **Spatial processing** | **GeoPandas, Shapely 2, pyogrio, rasterio, h3** | GDAL CLI only; R (sf, terra); QGIS | Python is scriptable, testable, and the dominant geospatial-data language. QGIS used as a **visual inspection tool**, not in the pipeline. |
| **Vector tiling** | **tippecanoe** → PMTiles | Martin (tile server); GDAL MVT driver | Best-in-class generalisation for static tiles. |
| **Data ingestion** | Python scripts orchestrated by **Make** | Prefect/Dagster; Airflow; dbt | A handful of idempotent steps doesn't justify an orchestrator. Make is transparent. |
| **Validation** | **Pydantic** (Python) + **JSON Schema** → TS types | Zod only; protobuf | One contract checked on both sides of the export boundary. |
| **Search** | **MiniSearch** (client-side) | Pagefind; Algolia; Postgres FTS | 3–4 species and their synonyms fit in a few KB. |
| **Visualisation extras** | d3-scale / d3-geo where needed | Chart.js; Vega-Lite | Small, composable; d3-geo enables Equal Earth plates. |
| **Hosting** | **Cloudflare Pages** + Web Analytics; R2 for oversized PMTiles (ADR-011) | GitHub Pages; Netlify; Vercel | You already use it; free; handles range requests for PMTiles; cookie-less analytics. |

---

## 8. Visual design direction

**Concept:** an archive drawer opened in a modern reading room.

| Token | Value (starting point) | Use |
|---|---|---|
| `--paper` | `#F5F0E6` | page background (warm ivory) |
| `--paper-deep` | `#EAE2D0` | panels, specimen labels |
| `--ink` | `#2A2723` | body text (charcoal-brown) |
| `--ink-soft` | `#5B5248` | secondary text |
| `--forest` | `#3F5A45` | native range, primary accent |
| `--terracotta` | `#A9603F` | introduced range, highlights |
| `--ochre` | `#B89A5A` | uncertainty, annotations |
| `--water` | `#C8D2CF` | oceans (desaturated) |
| `--rule` | `#8A7A66` at 0.5px | cartographic hairlines |

Typography (all open-licensed, to be finalised in Stage 9):
- **Serif** — *Newsreader* or *EB Garamond* for headings and italic binomials.
- **Sans** — *Source Sans 3* or *IBM Plex Sans* for navigation and UI.
- **Mono / label** — *IBM Plex Mono* for specimen-label data (IDs, coordinates, dates).

Cartography: parchment land, desaturated water, hairline coastlines, subtle hillshade, rivers as fine lines; ranges as flat fills with fine-line edges; uncertainty as hatching or dashed edges; political lines off by default. Avoid heavy shadows, gradients and pill-shaped cards; prefer rules, labels and whitespace.

Evidence styling (consistent across text and map):
- **Documented** — solid mark. **Inferred** — outlined mark. **Uncertain** — dashed/hatched in ochre. **Undocumented** — empty frame with a label.

Illustrations: species-specific public-domain plates, credited with creator, work, year and repository; if none exists, use a herbarium specimen image or an honest empty plate.
