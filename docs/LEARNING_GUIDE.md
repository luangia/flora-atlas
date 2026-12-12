# Flora Atlas — Learning Guide

A living document: concepts are introduced here *before* the stage that needs them, and "lessons learned" are added *after* each stage.

Last updated: 2026-12-11 (Stage 0)

---

## 1. Learning objectives

By the end of the MVP you should be able to explain, and implement without help:

1. How geographic data is represented (vector vs. raster), stored (PostGIS), and exchanged (GeoJSON, GeoPackage, GeoTIFF, PMTiles).
2. What a coordinate reference system is, why area calculations need an equal-area projection, and how to reproject safely.
3. Core spatial operations: containment, intersection, union/dissolve, spatial joins, aggregation, and when each is the right tool.
4. Why spatial indexes exist and how to read a query plan that uses one.
5. How to sample rasters at points and summarise rasters over polygons.
6. How vector tiles work and how to deliver them without a server.
7. How to model scientific data with provenance and uncertainty as first-class concepts.
8. The biogeography behind the app: native range, establishment means, ecoregions, biomes, sampling bias.

---

## 2. Concept map by stage

| Stage | Concepts to learn | Difficulty |
|---|---|---|
| 1 | Docker volumes, PostGIS extension, reproducible Python (uv lockfile), monorepo layout | Low |
| 2 | Vector model, CRS/SRID, EPSG:4326, geometry validity, spatial indexes (GiST, R-tree), `geometry` vs `geography` | Medium |
| 3 | Provenance modelling, controlled vocabularies, Darwin Core terms, EDTF dates, constraints as guarantees | Medium |
| 4 | Taxonomic names, synonymy, identifiers vs. strings, establishment means, WGSRPD | Medium |
| 5 | Overlay (union, intersection), equal-area projections, slivers, scale mismatch, MAUP | **High** |
| 6 | Vector tiles, zoom pyramids, simplification algorithms, Web Mercator, map styles | Medium |
| 7 | Point data, sampling bias, coordinate cleaning, spatial joins, H3 hex binning, EOO/AOO (convex hulls, grid occupancy) | Medium |
| 8 | Raster model, resolution, NoData, point sampling vs. zonal stats, bioclim variables | Medium |
| 9 | Static generation, typed contracts, accessible colour | Low–Med |
| 10 | Data-driven styling, feature state, cartographic hierarchy, encoding uncertainty | Medium |
| 11 | Temporal uncertainty, historical place names, events vs. routes | Medium |
| 12 | Range requests, caching, attribution compliance | Low |

---

## 3. Geospatial foundations (primer)

### 3.1 Vector vs. raster
- **Vector**: discrete features as points, lines, polygons, each with attributes. Good for things with edges — ranges, ecoregions, coastlines, occurrences.
- **Raster**: a grid of cells, each holding a value. Good for continuous fields — elevation, temperature, precipitation.
- Flora Atlas uses both: vector for *where* (ranges, regions, records), raster for *what conditions* (climate, elevation).

### 3.2 Coordinate reference systems (CRS)
- A CRS defines how numbers map to places on Earth: a **datum** (model of the Earth's shape, e.g. WGS 84) plus either **geographic** coordinates (lon/lat in degrees) or a **projection** to a flat plane (metres).
- An **SRID** / **EPSG code** is just an ID for a CRS. `4326` = WGS 84 lon/lat. `3857` = Web Mercator. `6933` = equal-area global grid. `8857` = Equal Earth.
- **Every projection distorts** area, shape, distance or direction; you choose which to preserve for the task.
- **Classic bug:** computing area with degrees in EPSG:4326. A "square degree" near the equator is ~12,300 km²; near the poles it's a sliver. Always compute area in an equal-area CRS or with `geography`.
- **Axis order:** GeoJSON and PostGIS use *lon, lat* (x, y). Many humans and some APIs use *lat, lon*. Swapping them is the most common geospatial bug.

### 3.3 Geometry validity
- Polygons must not self-intersect, rings must close, holes must sit inside shells. Real-world data often violates this.
- Invalid geometries cause overlay operations to fail or silently produce wrong results. Check with `ST_IsValid`, explain with `ST_IsValidReason`, repair with `ST_MakeValid` — and log what you repaired.

### 3.4 Spatial indexes
- Comparing every range polygon against every ecoregion is O(n·m). A **spatial index** (PostGIS uses GiST, an R-tree variant) stores bounding boxes in a tree so the database first finds *candidate* pairs whose boxes overlap, then does the exact (expensive) geometry test only on those.
- `ST_Intersects` uses the index; `ST_Intersection` computes the shape. Pattern: filter with the former, compute with the latter.

### 3.5 Core operations
| Operation | Question it answers | PostGIS |
|---|---|---|
| Containment | Is this point inside this region? | `ST_Within`, `ST_Contains`, `ST_Covers` |
| Intersection test | Do these touch/overlap at all? | `ST_Intersects` |
| Intersection | What is the shared area? | `ST_Intersection` |
| Union / dissolve | Merge many units into one shape | `ST_Union` |
| Spatial join | Attach region attributes to points | `JOIN … ON ST_Intersects(…)` |
| Aggregation | How many records per cell/region? | `GROUP BY` after a spatial join; H3 |
| Simplification | Fewer vertices for display | `ST_SimplifyPreserveTopology`, tippecanoe |

### 3.6 Scale and the Modifiable Areal Unit Problem (MAUP)
- Results depend on the size and shape of the units you aggregate into. A native range recorded as a whole WGSRPD unit (say, an entire large territory) will "overlap" ecoregions the plant never grows in.
- That's why ecoregion overlap is `inferred`, reported with area share, and corroborated with occurrences.

### 3.6a Extent of Occurrence (EOO) and Area of Occupancy (AOO)
- Two IUCN Red List measures of how much space a species uses. **EOO** is the area of the smallest convex polygon around all known sites; it measures *spread*. **AOO** is the number of occupied 2 × 2 km grid cells × 4 km²; it measures *occupied habitat*.
- Relevant for narrow endemics where the official recording unit is too coarse (ADR-013, deferred). Both depend on collecting effort, so they are `inferred`.

### 3.7 Vector tiles & PMTiles
- Vector tiles cut data into a pyramid: zoom 0 = whole world in one tile; each zoom level quadruples the tile count. Each tile contains geometry simplified for that zoom.
- **PMTiles** packs the whole pyramid into one file with an internal index; the browser fetches only the byte ranges it needs (HTTP range requests). Result: vector tiles from plain static hosting.

### 3.8 Rasters
- **Resolution** = cell size (e.g. 30 arc-seconds ≈ 1 km at the equator). **NoData** marks cells without values (oceans, voids) — treat them explicitly, never as zero.
- **Point sampling**: read the cell under each occurrence. **Zonal statistics**: summarise all cells inside a polygon. Zonal stats over a coarse WGSRPD range would include unsuitable terrain, so we prefer sampling at cleaned occurrences inside the native range.

---

## 4. Biogeography foundations (primer)

- **Native range**: where a taxon occurs without human introduction. Distinct from where it is *observed* or *grown*.
- **Establishment means** (Darwin Core): native, introduced, naturalised (introduced and self-sustaining), invasive, managed/cultivated, uncertain.
- **Ecoregion**: a large area with a distinct assemblage of natural communities. **Biome**: a broad class of ecosystems (e.g. *Deserts & Xeric Shrublands*). **Realm**: a continental-scale biogeographic division (e.g. *Afrotropic*).
- **Endemic**: restricted to a particular area. **Extinct in the Wild**: survives only in cultivation.
- **Sampling bias**: occurrence density reflects where people look as much as where plants grow.
- **Taxonomic synonymy**: the same plant may have several scientific names; databases differ in which they accept. Identifiers prevent silent mismatches.

---

## 5. Data-modelling foundations

- **Separate facts from their evidence.** A claim ("pollinated by X") and the reason we believe it (a source, a method) are different things.
- **Absence is not evidence.** Empty tables are ambiguous; record what was searched (`coverage`).
- **Derived ≠ documented.** Anything computed (overlaps, envelopes) is labelled `inferred` with its method.
- **Uncertain dates are data, not errors.** EDTF lets us write `1690~` (approximately 1690) or `15XX` (sometime in the 1500s) and still sort them.

---

## 6. Reading list (to verify and expand)

- PostGIS documentation — "Introduction to PostGIS" workshop.
- *Geocomputation with Python* (open online book).
- Dinerstein et al. 2017, "An Ecoregion-Based Approach to Protecting Half the Terrestrial Realm", *BioScience*.
- Govaerts et al. 2021, "The World Checklist of Vascular Plants…", *Scientific Data*.
- Brummitt 2001, *World Geographical Scheme for Recording Plant Distributions*, 2nd ed.
- GBIF data-quality and citation guidelines.
- Darwin Core terms reference (TDWG).
- Extended Date/Time Format (ISO 8601-2) overview.

---

## 7. Lessons learned (by stage)

*Added after each stage is completed.*

### Stage 1 — Scaffold (details in [learning/stage-01-scaffold.md](learning/stage-01-scaffold.md) §11)
- The official PostGIS image is amd64-only; `imresamu/postgis` gives native arm64 builds.
- Python (shapely, GEOS 3.14) and PostGIS (GEOS 3.11) run different GEOS versions, so pick one place for geometry repair.
- Reproducibility was proven by running the quick-start in a fresh copy, not assumed.

### Stage 0 — Initialization
- The tension between *natural* geography and the partly political WGSRPD recording units is the central design problem of the project; it's handled by layering (record in WGSRPD, express in ecoregions) rather than by pretending the units are natural.
- Considering a Pacific Northwest endemic exposed a scale problem: a WGSRPD "botanical country" can be an entire US state, so for narrow endemics the recording unit is context, not range (ADR-013, deferred when the original species was kept).
- The `coverage` concept emerged from asking "how do we distinguish *unknown* from *not yet researched*?"
