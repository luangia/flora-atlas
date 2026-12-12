# Flora Atlas — Data Sources

Status: **Initial research (Stage 0)** · Last updated: 2026-12-11

> **Verification note.** This evaluation is based on my working knowledge of these sources, not on a fresh read of each site's current terms. Licences and APIs change. Before each source is ingested (Stages 2–8), we re-read its current terms page and record the exact licence and retrieval date in the `source` table. Items marked **⚠ verify** need particular care.

---

## Summary: MVP vs. postponed

| Source | Role | MVP? |
|---|---|---|
| WCVP (Kew) | Taxonomy + authoritative native/introduced distribution | ✅ Core |
| WGSRPD (TDWG) | Geometry for the distribution units | ✅ Core |
| RESOLVE Ecoregions 2017 | Ecoregions, biomes, realms | ✅ Core |
| Natural Earth | Basemap (land, coast, rivers, lakes, optional borders) | ✅ Core |
| GBIF | Occurrence records | ✅ Core |
| Wikidata | ID crosswalk, multilingual common names | ✅ Core |
| POWO (website) | Human-readable reference & manual cross-check | ✅ Reference only |
| Copernicus DEM / GMTED2010 | Elevation | ✅ |
| WorldClim 2.1 | Climate | ✅ (ADR-012) |
| Consortium of Pacific Northwest Herbaria | Vetted regional specimens | ⏸ Postponed (PNW species dropped) |
| NatureServe Explorer | Conservation ranks (G/S ranks), North America | ⏸ Postponed (no North American species) |
| Wikimedia Commons / BHL | Illustrations, historical literature | ✅ Curated |
| IUCN Red List | Conservation status | ⚠ Manual citation only |
| GloBI | Ecological interactions (leads) | ⚠ Leads only, curated |
| Open Tree of Life | Phylogenetic placement | ⏸ Postponed |
| TimeTree | Divergence-time estimates | ⏸ Postponed |
| IUCN spatial range maps | Range polygons | ⏸ Postponed / likely not |

---

## Core sources

### 1. World Checklist of Vascular Plants (WCVP) — Royal Botanic Gardens, Kew
1. **Provides:** Accepted names, synonyms, authorship, family; distribution per WGSRPD Level-3 unit with flags for introduced, extinct, location-doubtful. This is the data behind POWO's distribution maps.
2. **Access:** Bulk download (zipped pipe-delimited tables) from Kew; also published as a dataset on GBIF; `rWCVP` (R) exists.
3. **API:** No official REST API for WCVP itself (POWO has an undocumented one — avoid depending on it).
4. **Formats:** CSV/TSV-like text tables.
5. **Coverage:** Global, all vascular plants.
6. **Licence:** CC BY 4.0 (⚠ verify current version) — cite Govaerts et al. (2021) *Scientific Data* and the version/date.
7. **Limitations:** Distribution is coded to coarse units (botanical countries), so ranges are blocky; "native" in a unit doesn't mean present throughout it; taxonomy is periodically revised.
8. **MVP:** ✅ The authoritative source of native vs. introduced range.

### 2. World Geographical Scheme for Recording Plant Distributions (WGSRPD) — TDWG
1. **Provides:** Hierarchical units: 9 continents → 52 regions → ~369 "botanical countries" (L3) → L4 units, with boundaries.
2. **Access:** Shapefiles/GeoJSON in the TDWG `wgsrpd` GitHub repository.
3. **API:** No; static files.
4. **Formats:** Shapefile, GeoJSON.
5. **Coverage:** Global.
6. **Licence:** ⚠ verify (repository licence file); TDWG standard, widely reused with attribution to Brummitt (2001).
7. **Limitations:** Boundaries are generalised and partly politically derived; dated coastlines; some slivers/invalid geometries; antimeridian-crossing units (e.g. Fiji, Chukotka) need care.
8. **MVP:** ✅ Geometry for WCVP distributions.

### 3. RESOLVE Ecoregions 2017
1. **Provides:** 846 terrestrial ecoregions nested in 14 biomes and 8 biogeographic realms (Dinerstein et al. 2017, *BioScience*).
2. **Access:** Shapefile download (Google storage link from ecoregions.appspot.com); also in Google Earth Engine.
3. **API:** No (EE catalog only).
4. **Formats:** Shapefile (~150 MB uncompressed).
5. **Coverage:** Global terrestrial.
6. **Licence:** CC BY 4.0 (⚠ verify).
7. **Limitations:** Fixed boundaries at one point in time; ecoregions are broad; boundaries are expert interpretation, not observed lines; some invalid geometries.
8. **MVP:** ✅ The natural-geography backbone.

### 4. Natural Earth
1. **Provides:** Land, coastlines, rivers, lakes, relief, and admin boundaries at 1:10m/50m/110m.
2. **Access:** Direct downloads; GitHub mirror.
3. **API:** No.
4. **Formats:** Shapefile, GeoPackage.
5. **Coverage:** Global.
6. **Licence:** Public domain.
7. **Limitations:** Small-scale only (not for local detail); admin boundaries embody de-facto political choices — another reason they stay optional.
8. **MVP:** ✅ Basemap.

### 5. GBIF — Global Biodiversity Information Facility
1. **Provides:** Occurrence records (specimens, observations, living collections), each with coordinates, date, basis of record, dataset, licence, quality flags; also the GBIF Backbone Taxonomy and density map tiles.
2. **Access:** REST API (`api.gbif.org/v1`), asynchronous downloads (account required), map tile API.
3. **API:** ✅ Free. Search API is paginated with a hard offset cap; use downloads for larger sets.
4. **Formats:** JSON (API), Darwin Core Archive / simple CSV (downloads), vector/raster tiles.
5. **Coverage:** Global, but strongly biased toward Europe, North America, roads, cities and botanical gardens.
6. **Licence:** Per record: CC0, CC BY, or CC BY-NC. Using a download **requires citing its DOI**. ⚠ CC BY-NC records need a decision for a public site.
7. **Limitations:** Cultivated plants recorded as if wild; coordinate errors (0,0; country centroids; herbarium locations); duplicate records; `establishmentMeans` often missing. **Occurrence ≠ native.**
8. **MVP:** ✅ For observations, clearly separated from range.

### 6. Wikidata
1. **Provides:** Identifier crosswalk (POWO/IPNI/GBIF/iNaturalist/Wikimedia), multilingual common names, links to Commons images.
2. **Access:** SPARQL endpoint, REST API, dumps.
3. **API:** ✅.
4. **Formats:** JSON, RDF.
5. **Coverage:** Global, uneven.
6. **Licence:** CC0.
7. **Limitations:** Crowd-edited; common names can be wrong or regional; must be cross-checked.
8. **MVP:** ✅ For IDs and names, never for scientific claims.

### 7. Plants of the World Online (POWO)
1. **Provides:** Human-readable profiles, distribution maps, descriptions, images, links.
2. **Access:** Website; undocumented API (used by `pykew`).
3. **API:** Unofficial.
4. **Formats:** HTML / JSON.
5. **Coverage:** Global.
6. **Licence:** Website content has mixed rights (images often © RBG Kew or contributors) ⚠ verify per item.
7. **Limitations:** Descriptive text and images may not be reusable; unofficial API may change.
8. **MVP:** ✅ As a cross-check and link target; we ingest WCVP instead.

### 8. Elevation — Copernicus DEM GLO-90 (or USGS GMTED2010)
1. **Provides:** Global digital elevation model (~90 m / ~250 m–1 km).
2. **Access:** Copernicus DEM via AWS open data / ESA; GMTED via USGS EarthExplorer.
3. **API:** Cloud-optimised GeoTIFFs readable over HTTP.
4. **Formats:** GeoTIFF / COG.
5. **Coverage:** Global land.
6. **Licence:** Copernicus DEM GLO-90: free with attribution (⚠ verify wording); GMTED2010: public domain.
7. **Limitations:** Surface (not bare-earth) model; voids in steep terrain; resolution far finer than occurrence uncertainty in many records.
8. **MVP:** ✅ Point sampling only; no raster redistribution.

### 9. Climate — WorldClim 2.1 vs. CHELSA
1. **Provides:** Monthly climate and 19 bioclimatic variables (1970–2000 for WorldClim; 1981–2010 for CHELSA v2.1), plus future projections.
2. **Access:** Direct downloads.
3. **API:** No.
4. **Formats:** GeoTIFF.
5. **Coverage:** Global land, ~1 km.
6. **Licence:** WorldClim (✅ verified on worldclim.org on 2026-12-12): free for academic and other non-commercial use. **Redistribution and commercial use need prior permission.** Maps made with the data may be published in academic research articles, including under CC-BY. Questions go to info@worldclim.org. CHELSA: reportedly more permissive (⚠ verify).
7. **Limitations:** Interpolated surfaces — poor in data-sparse and mountainous regions (relevant to the Namib and Ethiopian highlands); climatologies, not weather.
8. **MVP:** ✅ **WorldClim 2.1 chosen** (ADR-012): summary envelopes only, cite Fick & Hijmans (2017).

### 10. Illustrations — Wikimedia Commons and Biodiversity Heritage Library (BHL)
1. **Provides:** Scans of 18th–19th-century botanical plates and literature (e.g. *Curtis's Botanical Magazine*, Köhler's *Medizinal-Pflanzen*, Hooker's papers).
2. **Access:** Commons API; BHL API (free key) and IIIF image service.
3. **API:** ✅ both.
4. **Formats:** JPEG/TIFF, IIIF, OCR text, metadata JSON.
5. **Coverage:** Strong for economically important and spectacular plants; weak for obscure endemics.
6. **Licence:** Old works are usually public domain, but **each file's** licence and the scanning institution's terms must be checked; BHL metadata is CC0.
7. **Limitations:** Historical misidentifications; plate captions may use outdated names; colour shifts in scans.
8. **MVP:** ✅ Hand-selected, one per species, with `depicts_taxon_verified`.

---

### 10a. Consortium of Pacific Northwest Herbaria (CPNWH)
1. **Provides:** Digitized specimen records (and some images) from herbaria across the Pacific Northwest, including the University of Washington (WTU) and Oregon State (OSC). This is the specialist source for regional endemics.
2. **Access:** Web portal at pnwherbaria.org with search and download; many member collections are also published to GBIF (⚠ verify which ones, to avoid double-counting).
3. **API:** No documented public API (⚠ verify); CSV export from searches.
4. **Formats:** CSV / Darwin Core-like fields.
5. **Coverage:** Pacific Northwest (WA, OR, ID, BC, and parts of MT, AK).
6. **Licence:** ⚠ verify per portal terms; specimen images often have separate rights.
7. **Limitations:** Historic specimens may have coarse or retro-georeferenced coordinates; some rare-plant localities are generalized.
8. **MVP:** ⏸ Postponed; only needed if a Pacific Northwest species is added.

### 10b. NatureServe Explorer
1. **Provides:** Conservation status ranks for North American taxa: global (G1–G5) and state/provincial (S1–S5).
2. **Access:** Website; NatureServe Explorer API.
3. **API:** ✅ (⚠ verify terms).
4. **Formats:** JSON.
5. **Coverage:** USA and Canada.
6. **Licence:** ⚠ verify; attribution required.
7. **Limitations:** Ranks may be years old; state ranks differ from global.
8. **MVP:** ⏸ Postponed; only needed for North American species.

## Conditional / postponed sources

### 11. IUCN Red List
1. **Provides:** Global conservation assessments (category, criteria, year), threats, sometimes range maps.
2. **Access:** Website; API v4 with a token on request.
3. **API:** ✅ (token; terms of use).
4. **Formats:** JSON; spatial data as shapefiles on request.
5. **Coverage:** Only a fraction of plant species are assessed; "Not Evaluated" is itself informative.
6. **Licence:** Restrictive — non-commercial, attribution required, limits on redistribution of data and derivatives ⚠ verify.
7. **Limitations:** Assessments can be decades old; regional assessments differ from global.
8. **MVP:** ⚠ **Manual**: record category, year and citation link per species; no API ingestion.

### 12. GloBI — Global Biotic Interactions
1. **Provides:** Aggregated species-interaction records (pollinators, herbivores, hosts) from literature and datasets.
2. **Access:** API, data dumps.
3. **API:** ✅.
4. **Formats:** JSON, TSV.
5. **Coverage:** Global, very uneven.
6. **Licence:** Varies per contributing source.
7. **Limitations:** Interactions are only as good as each original source; "flower visitor" ≠ "effective pollinator".
8. **MVP:** ⚠ As a **lead finder**: a claim enters the atlas only after we read the underlying source.

### 13. Open Tree of Life
- Phylogenetic placement API; licence permissive (⚠ verify). Useful for "closest relatives" context. **Postponed** — curated text is enough for MVP.

### 14. TimeTree
- Divergence-time estimates from published studies. Terms ⚠ verify. **Postponed**; cite primary literature directly instead.

### 15. Primary literature
- Peer-reviewed papers (via DOI) are the main source for ecology, evolution and history claims. Tracked as `source.kind = publication`. Only short excerpts stored.

---

## Provenance fields retained

For every ingested dataset and curated claim we keep: source name, URL, DOI / dataset key, version, taxon identifier in that source, retrieval date, licence + licence URL, attribution text, checksum (datasets), evidence class, verification status, and method text for derived results.
