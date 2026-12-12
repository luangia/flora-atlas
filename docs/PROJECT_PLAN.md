# Flora Atlas — Project Plan

> *Every plant has a place. Every plant has a story. Not every story is fully documented.*

Status: **Stage 1 complete (2026-12-12)** · next: Stage 2, reference geography
Last updated: 2026-12-11

Related documents:
[ARCHITECTURE.md](ARCHITECTURE.md) · [DATA_SOURCES.md](DATA_SOURCES.md) · [LEARNING_GUIDE.md](LEARNING_GUIDE.md) · [DECISIONS.md](DECISIONS.md) · [IMPLEMENTATION_LOG.md](IMPLEMENTATION_LOG.md)

---

## 1. Project assessment (starting point)

| Item | Finding |
|---|---|
| Repository | Empty directory `FloraAtlas/`. No files, no configuration, **not a git repository**. |
| Existing stack | None. Greenfield. |
| Machine | macOS 26.5 on Apple Silicon (arm64). |
| Available tooling | Node 25.6, npm 11.9, pnpm 11.2, Python 3.12.7, uv 0.10, Docker 29.9, git 2.53. |
| Missing tooling | PostgreSQL/PostGIS client (`psql`), GDAL/OGR (`ogr2ogr`, `gdalinfo`), tippecanoe. |
| Implications | PostGIS runs in **Docker** (no local Postgres install needed). Python geospatial libs (GeoPandas via `pyogrio`, `rasterio`) ship wheels with bundled GDAL, so a system GDAL is optional. tippecanoe can be installed with Homebrew or run from a Docker image. Node 25 is a "current" (odd-numbered) release; we will pin the frontend to the **Node LTS** line via `.nvmrc`/`engines` to avoid ecosystem surprises. |

Constraints we are designing around:

- **Learning-first.** Each stage is small enough to understand completely.
- **Free and open-source** tooling; free hosting for the deployed site.
- **Scientific responsibility.** No invented ranges, dates, routes or relationships.
- **Licensing.** Several sources are public but *not* freely redistributable (see [DATA_SOURCES.md](DATA_SOURCES.md)).
- **Timeline:** loose; this is a side project. The full roadmap is ≈ 50–70 hours plus content research. Quality and understanding come before speed.

---

## 2. Problem and intended users

### The problem
Plant information online is fragmented and flattened:

- **Taxonomic databases** (POWO, GBIF) are authoritative but read like spreadsheets.
- **Encyclopedic pages** say "native to Ethiopia", collapsing a natural range into a modern country.
- **Occurrence maps** show dots without explaining that a dot is an *observation*, not proof of nativeness.
- **Narratives** (popular history articles) present legends and documented history with equal confidence, and they rarely say what is *unknown*.

Nobody connects *where a plant naturally belongs*, *what ecosystem that place is*, *how humans moved it*, and *how confident we are* in one coherent, beautiful, explorable view.

### Intended users

| User | Need | What Flora Atlas gives them |
|---|---|---|
| Curious learner / museum-goer | "Where does coffee actually come from?" | A narrative profile grounded in natural regions, with a map that explains itself. |
| Student (biology, geography, environmental science) | Understand biogeography concepts with real examples. | Native vs. introduced vs. observed, ecoregions, biomes, explicit evidence levels. |
| Gardener / plant enthusiast | Context for plants they grow. | Native habitat, climate envelope, cultivation history. |
| Hiring manager / reviewer (portfolio) | Evidence of engineering depth. | A real spatial pipeline, a provenance-aware data model, and a distinctive UI. |

---

## 3. MVP definition

### MVP features (in scope)

1. **Botanical search** — by scientific name, synonym, or common name (client-side index over the curated collection).
2. **Botanical profile** — identity, taxonomy, family, characteristics, illustration with attribution.
3. **Native-range interactive map** — authoritative native range (WCVP/WGSRPD), shown as one natural geographic concept, not a country list.
4. **Biogeographical exploration** — which RESOLVE ecoregions / biomes / realms intersect the native range, with area share and an honest "coarse-unit" caveat.
5. **Basic ecology** — curated, sourced claims (pollination, dispersal, habitat, adaptations) only where supported.
6. **History & movement** — adaptive: timeline + mapped events *only* for species with documented history.
7. **Present-day distribution comparison** — native vs. introduced (WCVP) vs. GBIF occurrence density, clearly labelled as different kinds of data.
8. **Environmental context** — elevation and climate envelope summarised from occurrences inside the native range.
9. **Evidence & attribution** — every claim carries an evidence class (documented / inferred / uncertain / undocumented) and source; a sources panel per species and a global credits page.
10. **Distinctive visual experience** — botanical archive × editorial × atlas.

### Non-goals (explicitly out of MVP)

- A global or searchable-everything botanical database (we curate 3–4 species).
- User accounts, editing UI, comments, or a CMS.
- A runtime backend server / public API (see [ADR-001](DECISIONS.md#adr-001)).
- Species distribution modelling (SDMs / niche models) or predictive range maps.
- Live calls to third-party APIs from the browser (all data is pre-built with provenance; GBIF density tiles are the one considered exception — see ADR-004).
- Animated time-series of occurrence data ("range change over time" from GBIF is too sampling-biased to be honest at MVP scope).
- Mobile apps, i18n beyond storing multilingual common names, offline support.
- IUCN API integration (conservation status is curated manually with citation for MVP).

---

## 4. Initial plant collection

Selected to stress-test the **adaptive content model**: each species is rich in a different dimension and thin in another.

| # | Species | Role in the test suite | Rich in | Thin in |
|---|---|---|---|---|
| 1 | ***Coffea arabica*** L. (Rubiaceae) | "The traveller" — well-documented cultivated plant | Human history, native vs. cultivated contrast, introductions | Wild ecology detail |
| 2 | ***Welwitschia mirabilis*** Hook.f. (Welwitschiaceae) | "The place-bound" — distinctive natural range & ecology | Natural geography (Namib), adaptations, evolutionary lineage | Human history |
| 3 | ***Lysimachia minoricensis*** J.J.Rodr. (Primulaceae) | "The vanishing endemic" — obscure, localized | Knowledge gaps, conservation context | Almost everything else |
| 4 *(stretch)* | ***Ginkgo biloba*** L. (Ginkgoaceae) | "The survivor" — uncertain native range | Evolutionary/fossil history, uncertainty | Reliable wild range |

**Why each is a good test case** (facts below are *working understanding* to be verified against sources in Stage 4; none will be published as "documented" until verified):

1. **Coffea arabica** — Its native range (montane forests of southwestern Ethiopia, the Boma Plateau in South Sudan, and possibly Mount Marsabit in Kenya) differs hugely from its cultivated range (the tropics worldwide). That contrast *is* the lesson. Its history mixes documented events (cultivation in Yemen, Dutch and French introductions) with legends (the Kaldi goatherd story) — perfect for exercising the `uncertain` evidence class. It is a natural allotetraploid (*C. canephora* × *C. eugenioides*), giving an evolutionary story. Wild populations were assessed as threatened by Kew researchers. **Data:** WCVP ✓, GBIF ✓ (very many records, mostly cultivated — a great lesson in why occurrences ≠ native range), public-domain plates ✓ (e.g. Köhler's *Medizinal-Pflanzen*, 1887).
2. **Welwitschia mirabilis** — Confined to the Namib desert, straddling the Namibia–Angola border: the clearest demonstration that a natural range is *one* ecological concept that modern borders cut through. Strong adaptations (fog, longevity, two leaves), an isolated gymnosperm lineage (Gnetales), sparse human history (European description in the 1860s). **Data:** WCVP ✓, GBIF ✓ (moderate), RESOLVE ecoregion overlap is meaningful, public-domain plates ✓ (Hooker, *Transactions of the Linnean Society*, 1863).
3. **Lysimachia minoricensis** — A Menorcan endemic considered Extinct in the Wild, surviving in botanical-garden cultivation. Its native range exists but its present-day *wild* distribution is empty, and its cultivated distribution is scattered gardens. History is limited to description, decline and conservation efforts. This tests empty states, "absence of evidence", and conservation-driven framing. **Data:** WCVP ✓, GBIF sparse (likely mostly garden/herbarium records — another lesson), illustration availability **uncertain** (may require a herbarium specimen image instead of a plate — itself an honest design case).
   - *Recording-unit note:* WCVP's unit for Menorca is likely "Baleares", which also covers Mallorca and Ibiza (⚠ verify in Stage 4). Stage 5 flags this as a coarse recording unit.
4. **Ginkgo biloba** (stretch) — Rich fossil history, cultivated globally, but whether truly wild populations persist in China is debated. Tests a native range with `uncertain` evidence status. Add only if Stages 1–11 land on schedule.

Alternative localized species are welcome — see the open questions in §8.

---

## 5. Development roadmap

Legend — **Complexity**: implementation effort. **Learning**: conceptual difficulty for someone new to geospatial work. Scale: Low / Medium / High.

Ordering principle: build the **data foundation first**, reach a **visible vertical slice early** (Stage 6: a real range on a real map), then widen.

---

### Stage 1 — Project scaffold & reproducible environment ✅ *Complete 2026-12-12*
- **Objective:** A repository anyone can clone and run with three commands.
- **Deliverables:** `git init`; monorepo layout (`pipeline/`, `db/`, `web/`, `data/`, `docs/`); `docker-compose.yml` with PostGIS; `uv` Python project with GeoPandas/Shapely/pyogrio; empty Astro + TypeScript app; `.gitignore` for raw data; `Makefile` (or `justfile`) with `make db-up`, `make pipeline`, `make web`; README quick-start.
- **Concepts:** containers for stateful services, reproducible Python envs, why raw data is not committed, what PostGIS adds to PostgreSQL.
- **Dependencies:** none.
- **Acceptance criteria:**
  - `make db-up` starts PostGIS; `SELECT postgis_full_version();` succeeds.
  - `uv run python -c "import geopandas; print(geopandas.__version__)"` succeeds.
  - `pnpm dev` in `web/` serves a placeholder page.
  - Raw data paths are git-ignored; curated data paths are not.
- **Complexity:** Low · **Learning:** Low

### Stage 2 — Reference geography in PostGIS
- **Objective:** Load the "natural world" layers that every species will be measured against.
- **Deliverables:** Ingestion scripts for WGSRPD Level 3 (botanical countries), RESOLVE Ecoregions 2017 (with biome & realm attributes), Natural Earth land/coastline/rivers/lakes (+ optional admin-0 for the toggleable political layer). Geometry validation & repair; GiST indexes; `sources` rows recording each dataset's URL, version, license and retrieval date.
- **Concepts:** vector data model, CRS & SRID, EPSG:4326, geometry validity (self-intersections), `ST_MakeValid`, spatial indexes, `geometry` vs `geography`, dataset provenance.
- **Dependencies:** Stage 1.
- **Acceptance criteria:**
  - All layers loaded with SRID 4326; `ST_IsValid` true for 100% of rows after repair (repairs logged).
  - A spatial query ("which ecoregion contains this lon/lat?") returns the right answer for 3 hand-checked points.
  - Every layer has a `sources` record with license and retrieval date.
- **Complexity:** Medium · **Learning:** Medium

### Stage 3 — Evidence-driven data model
- **Objective:** A schema in which "rich", "thin" and "unknown" are all valid states.
- **Deliverables:** SQL migrations for taxa, names, sources, citations, claims, distributions, occurrences, interactions, historical events, conservation assessments, coverage/knowledge-gap records (see [ARCHITECTURE.md §4](ARCHITECTURE.md#4-data-model)); JSON Schema / Pydantic models for curated YAML; a validator command.
- **Concepts:** separating identity / space / time / evidence; provenance as a first-class entity; "not reviewed" vs. "reviewed, nothing documented"; EDTF for uncertain dates; controlled vocabularies (Darwin Core `establishmentMeans`).
- **Dependencies:** Stage 1 (Stage 2 for FK to geographic features).
- **Acceptance criteria:**
  - Migrations apply cleanly to an empty DB and are re-runnable from scratch.
  - A test fixture species with *zero* history and ecology rows validates and is representable.
  - Inserting a claim without a source or evidence class is rejected by a constraint.
- **Complexity:** Medium · **Learning:** Medium

### Stage 4 — Species identity & authoritative distributions
- **Objective:** Load taxonomy, names and native/introduced ranges for the collection.
- **Deliverables:** WCVP extract for the 3 species (accepted names, synonyms, family, WGSRPD L3 distribution with native/introduced/extinct/doubtful flags); identifier crosswalk (WCVP/POWO ID ↔ IPNI ↔ GBIF taxonKey ↔ Wikidata QID); common names from Wikidata with language tags; first curated YAML per species (identity + characteristics, sourced).
- **Concepts:** taxonomic name resolution, accepted names vs. synonyms, why identifiers beat strings, establishment means, WGSRPD as a *recording scheme*.
- **Dependencies:** Stages 2–3.
- **Acceptance criteria:**
  - Each species has an accepted name, family, ≥1 external ID per source, and a native distribution that matches POWO's website for a manual spot-check.
  - Every distribution row references a source record with retrieval date.
  - Synonym search resolves (e.g. a known synonym returns the accepted species).
- **Complexity:** Medium · **Learning:** Medium

### Stage 5 — Spatial analysis: range ↔ ecoregions
- **Objective:** Translate a recorded range into *natural* geography.
- **Deliverables:** SQL/PostGIS analysis producing: dissolved native range geometry; per-ecoregion intersection area and share of range; biome & realm roll-ups; a `derived_overlap` table recording method, CRS used for area, and evidence class `inferred`.
- **Concepts:** overlay analysis, `ST_Union`/`ST_Intersection`, area distortion and equal-area projections (EPSG:6933 / Equal Earth 8857), sliver polygons, **scale mismatch** (a coarse WGSRPD unit overlaps ecoregions the plant may never occupy), the Modifiable Areal Unit Problem.
- **Dependencies:** Stage 4.
- **Acceptance criteria:**
  - Welwitschia's native range intersects Namib-desert ecoregions and the result is explained in a short markdown note.
  - For Lysimachia, the analysis flags that the recording unit (likely all the Balearic Islands) is larger than its native island, Menorca, and says so in the method note.
  - Areas computed in an equal-area CRS; difference vs. naive degree-area documented in the learning log.
  - Every derived row is labelled `inferred` with method text — never `documented`.
- **Complexity:** Medium–High · **Learning:** High

### Stage 6 — Export pipeline & first map (vertical slice)
- **Objective:** See one real species range on a real, styled map.
- **Deliverables:** Export step producing per-species GeoJSON (simplified), reference layers as **PMTiles** (via tippecanoe), and a species JSON validated against a schema; a minimal MapLibre page in `web/` showing Welwitschia's native range over a custom, border-free basemap.
- **Concepts:** vector tiles, tile pyramids & zoom levels, geometry simplification (Douglas–Peucker / Visvalingam) and its trade-offs, file-size budgets, Web Mercator vs. globe projection, map styles as data.
- **Dependencies:** Stage 5.
- **Acceptance criteria:**
  - The page loads in < 2 s on a local dev server; species range GeoJSON < 200 KB.
  - No political boundaries visible by default.
  - Map attribution lists every data source shown.
- **Complexity:** Medium · **Learning:** Medium

### Stage 7 — Occurrence records (GBIF)
- **Objective:** Add point observations *without* confusing them with range.
- **Deliverables:** GBIF fetch by taxonKey (API for small sets; download with DOI for citation); cleaning rules (missing/zero coordinates, high coordinate uncertainty, centroid & institution coordinates, `basisOfRecord` filtering, flagged issues); storage with per-record license and dataset key; classification **relative to** the WCVP range (`inside_native_range`, `inside_introduced_range`, `outside_recorded_range`); aggregation to a hexagonal grid (H3) for display.
- **Concepts:** point vs. polygon data, sampling bias, spatial joins (`ST_Within`/`ST_Intersects`), aggregation & binning, why "outside native range" ≠ "introduced", record-level licensing (CC0 / CC-BY / CC-BY-NC).
- **Dependencies:** Stages 4–6.
- **Acceptance criteria:**
  - Cleaning steps are reported as counts (fetched → kept, with reasons dropped).
  - Coffee's records show the expected pattern (majority outside native range) and the UI copy explains why.
  - GBIF download DOI stored and displayed in the sources panel.
- **Complexity:** Medium–High · **Learning:** Medium

### Stage 8 — Environmental context (raster)
- **Objective:** Answer "what kind of place is this?" with elevation and climate.
- **Deliverables:** Sample elevation (Copernicus DEM or GMTED2010) and climate (WorldClim or CHELSA, per licensing decision) at cleaned native-range occurrences; summary envelopes (median, 5th–95th percentile) for annual mean temperature, annual precipitation, elevation; stored as derived, `inferred` claims with method.
- **Concepts:** raster data model, resolution & cell size, NoData, point sampling vs. zonal statistics, bioclimatic variables, why we summarise rather than redistribute rasters.
- **Dependencies:** Stage 7.
- **Acceptance criteria:**
  - Welwitschia's envelope is arid/hot, Coffee's is montane-tropical; values sanity-checked against literature.
  - No raw raster files are committed or shipped to the browser.
- **Complexity:** Medium · **Learning:** Medium

### Stage 9 — Design system & profile page
- **Objective:** The visual identity and the adaptive species profile.
- **Deliverables:** Design tokens (color, type, spacing); typography (open-licensed serif + sans + mono); components: specimen label, evidence badge, citation footnote, knowledge-gap panel, section shell that adapts to content; species profile pages generated from exported JSON; search (MiniSearch) over names & synonyms.
- **Concepts:** static site generation, content-driven pages, typed data contracts, accessible color contrast, progressive disclosure.
- **Dependencies:** Stage 6 (JSON contract); content from Stages 4–8.
- **Acceptance criteria:**
  - All three profiles render; Lysimachia's thin profile looks *intentional*, not broken.
  - Every visible claim shows evidence class + source on demand.
  - WCAG AA contrast for text; keyboard-navigable search.
- **Complexity:** Medium · **Learning:** Low–Medium

### Stage 10 — Full atlas map experience
- **Objective:** Exploration, not a dashboard.
- **Deliverables:** Layer system: native range, introduced range, ecoregion overlay (hover/click to explore an ecoregion), occurrence density, optional political boundaries toggle (off by default); a legend that explains *kinds of data*, not just colors; linked interaction between map and profile sections.
- **Concepts:** data-driven styling, feature state & hit-testing, layer ordering, cartographic hierarchy, visual encoding of uncertainty (hatching, dashed edges, opacity).
- **Dependencies:** Stages 6, 7, 9.
- **Acceptance criteria:**
  - A user can answer, from the map alone, "is this dot native?" and get the honest answer ("observed here; not evidence of native status").
  - Clicking an ecoregion shows its name, biome, realm and the share of the species' range.
- **Complexity:** Medium–High · **Learning:** Medium

### Stage 11 — History & movement (adaptive)
- **Objective:** Geographically grounded history where evidence exists — and nothing invented where it doesn't.
- **Deliverables:** Curated historical events (EDTF dates, optional place geometry, evidence class, sources) for Coffee; timeline component that renders date uncertainty; map events layer; "undocumented history" treatment for Welwitschia/Lysimachia that points to what *is* known (evolutionary context, description, conservation).
- **Concepts:** temporal data with uncertainty, EDTF, representing places that no longer match modern names, why we draw *events at places* rather than speculative *routes*.
- **Dependencies:** Stages 3, 9, 10.
- **Acceptance criteria:**
  - Every event has ≥1 verified source; legends are marked `uncertain`.
  - No routes are drawn unless a source documents the route.
- **Complexity:** Medium · **Learning:** Medium

### Stage 12 — Polish, credits, deploy
- **Objective:** Ship it.
- **Deliverables:** Credits/licensing page generated from the `sources` table; accessibility & performance pass; deploy the static site to **Cloudflare Pages** (ADR-011), with large PMTiles on R2 if they exceed the per-file limit, and Cloudflare Web Analytics for visit tracking; portfolio README with architecture diagram and screenshots.
- **Concepts:** static hosting, HTTP range requests (PMTiles), caching, attribution compliance.
- **Dependencies:** all prior.
- **Acceptance criteria:** Public URL; Lighthouse performance & accessibility ≥ 90; every dataset's attribution requirement satisfied.
- **Complexity:** Low–Medium · **Learning:** Low

### Summary

| Stage | Title | Complexity | Learning | Est. hours |
|---|---|---|---|---|
| 1 | Scaffold & environment | Low | Low | 2–3 |
| 2 | Reference geography | Medium | Medium | 4–6 |
| 3 | Evidence data model | Medium | Medium | 4–6 |
| 4 | Identity & distributions | Medium | Medium | 5–7 |
| 5 | Range ↔ ecoregions | Med–High | **High** | 5–7 |
| 6 | Export & first map | Medium | Medium | 4–6 |
| 7 | GBIF occurrences | Med–High | Medium | 5–7 |
| 8 | Raster environment | Medium | Medium | 3–5 |
| 9 | Design system & profile | Medium | Low–Med | 6–8 |
| 10 | Atlas map experience | Med–High | Medium | 5–7 |
| 11 | History & movement | Medium | Medium | 4–6 (+ research) |
| 12 | Polish & deploy | Low–Med | Low | 3–4 |

**Content research is a separate, parallel workload.** Curating sourced ecology/history claims for each species takes real reading time (≈ 2–4 h per species). It runs alongside Stages 4–11.

---

## 6. Pacing

The timeline is loose, so the full roadmap is in scope. If momentum drops, the smallest complete MVP is Stages **1–7, 9, 10, 12**. Ginkgo is added after Stage 12 as a test that the pipeline generalizes: adding a species should mostly mean adding a YAML file and re-running `make`.

---

## 7. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| **WGSRPD units are partly political** (many Level-3 units coincide with countries/states). | Undercuts "natural geography first". | Treat WGSRPD as the authoritative *recording scheme*; present the dissolved range as one shape; express identity via ecoregions/biomes; explain the caveat in the UI. |
| **Coarse range × fine ecoregions** overstates ecoregion membership. | Misleading ecological claims. | Label overlaps `inferred`; show area share; corroborate with occurrences inside each ecoregion. |
| **Licensing** (WorldClim non-commercial, IUCN terms, GBIF CC-BY-NC records). | Compliance issues for a public site. | Licensing check per source before ingestion; summarise rather than redistribute; filter or flag NC records. |
| **AI-recalled citations may be wrong.** | Fabricated-looking scholarship. | Any source I suggest is a *lead*; a claim becomes `documented` only after you (or I, by reading the source) verify it. Verification status is tracked per claim. |
| **Coarse recording units for narrow endemics** (Lysimachia: likely "Baleares"). | The range shape is larger than the real native area. | Flag coarse units in the method note; ADR-013 (deferred) describes a specimen-based extent if this proves misleading. |
| **Cloudflare Pages per-file size limit** (25 MiB at time of writing, ⚠ verify). | A detailed ecoregion PMTiles file may exceed it. | Cap max zoom and simplify; otherwise host PMTiles on Cloudflare R2 (free tier). |
| **Sensitive locations.** | Precise coordinates of rare plants can enable collection. | Respect GBIF/herbarium coordinate generalization; display binned cells, not raw points, for rare species. |
| **Illustration gaps** (e.g. Lysimachia). | Temptation to use decorative imagery. | Fallback hierarchy: period plate → herbarium specimen image → none, with an honest "no illustration available" label. |
| **Scope creep** (it's a rich domain). | Missed timeline. | Non-goals list; one stage at a time; stretch items explicitly marked. |
| **Large raw files** (RESOLVE, rasters). | Slow pipeline, repo bloat. | Raw data git-ignored; download scripts with checksums; clip rasters to species extents. |

---

## 8. Decisions and open questions

Resolved 2026-12-11:

| Question | Decision |
|---|---|
| Timeline | Loose, side project (§6). |
| Species | Original set kept: Coffee, Welwitschia, *Lysimachia minoricensis* (+ Ginkgo after Stage 12). A Pacific Northwest swap was considered and dropped on 2026-12-12. |
| Frontend | Astro + React islands (ADR-005, accepted). |
| Climate | WorldClim 2.1, non-commercial, summaries only (ADR-012). |
| Hosting | Cloudflare Pages + Web Analytics (ADR-011). |
| Git | Initialized locally on `main`; GitHub remote from Stage 1. |

Still open:
1. GitHub repository: public or private, and what name?
2. WorldClim's reply to the raster display request (ADR-012).
