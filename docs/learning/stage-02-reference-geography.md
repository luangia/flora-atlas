# Stage 2 — Reference Geography in PostGIS

Status: **Complete** · Prepared 2026-12-12, implemented 2026-12-14

> §10 keeps the original hypotheses. Two of them were wrong; §12 explains what we found.
Plan reference: PROJECT_PLAN.md → Stage 2

---

## 1. Objective and expected outcome

**Objective:** load the "natural world" layers into PostGIS. Every species will be measured against them: the plant-range recording units, the ecoregions and the basemap features. Load them correctly, reproducibly and with their provenance recorded.

**Expected outcome:**

```bash
make reference     # download (once), verify, load, repair, index, record provenance
```

After this, PostGIS can answer questions like these:

```sql
-- Which ecoregion, biome and WGSRPD unit contain this point in the Namib?
SELECT e.eco_name, e.biome_name, w.level3_nam
FROM ref.resolve_ecoregion e, ref.wgsrpd_l3 w
WHERE ST_Intersects(e.geom, ST_SetSRID(ST_MakePoint(15.04, -23.56), 4326))
  AND ST_Intersects(w.geom, ST_SetSRID(ST_MakePoint(15.04, -23.56), 4326));
```

There are still no plants in the database. That's Stage 4.

---

## 2. Why this stage exists

Stages 4–8 all join species data to these layers:
- distributions → WGSRPD units;
- ranges → ecoregions;
- occurrences → both.

If these layers are wrong, everything downstream is quietly wrong: invalid polygons make overlays fail, a mismatched CRS puts points on the wrong continent, missing provenance means we can't cite our maps. So we do it once, carefully, and test it.

It's also where the core geospatial concepts start: vector data, CRS, validity, spatial indexes, and geometry vs. geography.

---

## 3. Dependencies

- **Stage 1** (done): PostGIS in Docker, the uv pipeline, the Makefile.
- **Decisions:** ADR-002 (WGSRPD records the range, RESOLVE expresses it), ADR-007 (store in 4326, measure equal-area), ADR-010 (political boundaries optional), and the Stage 1 lesson: **repair geometries in one place, PostGIS**.
- **Network:** about 155 MB of downloads, once. They're cached in git-ignored `data/raw/`.

### A scope adjustment to approve
The plan says Stage 2 writes `source` rows, but the full data model is Stage 3. I propose that **Stage 2 creates only two pieces of schema**: a tiny migration runner, and the `source` table plus the `ref` schema. Stage 3 then builds the evidence model (taxa, claims, coverage) on top. This is the natural split: provenance has to exist before *anything* is loaded.

---

## 4. The datasets (verified 2026-12-12)

| Layer | Source file | Size | CRS | Licence | Role |
|---|---|---|---|---|---|
| WGSRPD Level 3 (369 "botanical countries") | `tdwg/wgsrpd` GitHub, `level3/level3.shp` | 7.3 MB | WGS 84 (geographic) | ⚠ **No licence stated** in the repository | Geometry for WCVP distributions |
| RESOLVE Ecoregions 2017 (846 ecoregions, 14 biomes, 8 realms) | `storage.googleapis.com/teow2016/Ecoregions2017.zip` | 149 MB | WGS 84 (⚠ confirm from `.prj`) | CC BY 4.0 (⚠ confirm in download) | Natural geography backbone |
| Natural Earth 1:10m land, lakes, rivers | `naciscdn.org/naturalearth/10m/physical/…` | ~3 MB each | WGS 84 | Public domain | Basemap (Stage 6) |
| Natural Earth 1:10m admin-0 land boundary lines | `…/10m/cultural/ne_10m_admin_0_boundary_lines_land.zip` | 1 MB | WGS 84 | Public domain | Optional political layer (ADR-010) |

**On WGSRPD's licence:** TDWG publishes it as a standard, Kew distributes the shapefiles, and it's cited everywhere as Brummitt (2001). But the repository has no licence file. My proposal: cite it fully, record `license = 'unstated (TDWG standard; cited as Brummitt 2001)'`, keep raw files out of git (already our policy), and add a follow-up to ask TDWG. This is exactly the "public doesn't mean freely reusable" caution from the brief.

**On WGSRPD's nature,** in its README's own words: units "are bounded either by political boundaries which appear on modern maps or by coast lines". So it is a political-boundary scheme by design. That's why ADR-002 uses it only for *recording* status.

---

## 5. Concepts, from intuition to detail

### 5.1 Vector data and the Shapefile

**Intuition:** a vector layer is a table where one column is a shape.

**Detail:** a "shapefile" is really a bundle of files that only work together:

```
level3.shp   geometry (the coordinates)
level3.shx   index into .shp (where each shape starts)
level3.dbf   attribute table (names, codes), dBASE format, column names ≤ 10 chars
level3.prj   the CRS, as WKT text      ← without this, coordinates are just numbers
```

GeoPandas (via pyogrio → GDAL) reads the bundle into a `GeoDataFrame`, a pandas table with a `geometry` column and a `.crs`.

### 5.2 CRS checking, not assuming

The WGSRPD `.prj` says `GEOGCS["GCS_WGS_1984", …]`. That's an Esri-style description of WGS 84 lon/lat *without* an EPSG code. pyproj can usually recognise it as EPSG:4326, but we **assert** that instead of hoping:

```python
gdf = gpd.read_file(path)
assert gdf.crs is not None, "missing .prj — refuse to guess"
if gdf.crs.to_epsg() != 4326:
    gdf = gdf.to_crs(4326)          # reproject, and log that we did
```

Rule: **never assign a CRS to make an error go away.** `set_crs` *labels* data, while `to_crs` *transforms* it. Labelling metres as degrees is how a dataset ends up off the coast of Africa at (0, 0)-ish coordinates.

### 5.3 Geometry validity

**Intuition:** a polygon is a fence around a field. A fence that crosses itself (a "bow-tie") has no clear inside, so "how big is the field?" has no answer.

**Detail:** the OGC Simple Features rules say rings must close, must not self-intersect, holes must sit inside their shell, and so on. Real datasets break these rules. They're digitised by hand, simplified and converted between formats.

```
 valid            invalid "bow-tie"         invalid: hole outside shell
 ┌──────┐           ┌──╲  ╱──┐              ┌──────┐   ┌──┐
 │      │           │   ╳    │              │      │   └──┘
 └──────┘           └──╱  ╲──┘              └──────┘
```

PostGIS gives us three tools:
- `ST_IsValid(geom)` checks a geometry;
- `ST_IsValidReason(geom)` explains what's wrong, e.g. `Self-intersection[23.1 -17.9]`;
- `ST_MakeValid(geom, 'method=structure')` repairs it. The "structure" method (GEOS ≥ 3.10) rebuilds the polygon from its rings, treating inner rings as holes, which suits area data.

Repair can return a *GeometryCollection*, a mix of polygons plus stray lines and points left over from the old self-intersections. So the full idiom is:

```sql
ST_Multi(                          -- 3. always MultiPolygon, so the column has one type
  ST_CollectionExtract(            -- 2. keep only polygonal parts (type 3)
    ST_MakeValid(geom, 'method=structure'), 3))   -- 1. repair
```

We **log every repair** (feature, reason, area before and after) to `ref.geometry_repair`. A repair that changes area by more than 0.1% is flagged for a human to look at.

### 5.4 Spatial indexes (GiST)

**Intuition:** to find which of 846 ecoregions contains a point, you don't test 846 complicated polygons. You first ask which ecoregions' *bounding rectangles* contain it, which narrows it to two or three, and only test those exactly.

**Detail:** a GiST index stores each geometry's bounding box in an R-tree, a tree of nested rectangles:

```
                [ whole world ]
              /                \
     [ Africa-ish box ]     [ Eurasia-ish box ] …
       /        \
 [Namib box] [Congo box] …        → exact ST_Intersects only on the leaves that match
```

`ST_Intersects` uses the index automatically: a fast `&&` bounding-box check, then the exact test. We'll prove it with `EXPLAIN`:

```sql
EXPLAIN SELECT eco_name FROM ref.resolve_ecoregion
WHERE ST_Intersects(geom, ST_SetSRID(ST_MakePoint(15.04,-23.56),4326));
-- want:  Index Scan using resolve_ecoregion_geom_idx …
-- not:   Seq Scan on resolve_ecoregion
```

And then `ANALYZE` the table, so Postgres's query planner knows the index is worth using.

### 5.5 `geometry` vs. `geography`

**Intuition:** `geometry` thinks the world is a flat sheet of graph paper measured in degrees. `geography` knows it's a round ball measured in metres.

**Detail:**

```sql
SELECT ST_Area(geom)                       AS square_degrees,   -- meaningless as an area
       ST_Area(geom::geography) / 1e6      AS km2_on_spheroid,  -- correct, slower
       ST_Area(ST_Transform(geom, 6933)) / 1e6 AS km2_equal_area -- correct, fast, projected
FROM ref.wgsrpd_l3 WHERE level3_cod = 'NAM';
```

We store `geometry(MultiPolygon, 4326)`, because it's fast, indexable and has the full function set. We **measure** with `geography` or EPSG:6933 (ADR-007). Stage 2 includes a test that Namibia's computed area comes out near its published ~825,000 km². That's how we know our area method works.

### 5.6 Antimeridian-crossing features

Some units straddle the 180° line: Fiji, Chukotka, the Aleutians. In lon/lat they can appear as a polygon stretching from −180 to +180, a band around the whole planet. We won't fix that in Stage 2. We **detect and list** them (`ST_XMax − ST_XMin > 180`) so that Stage 5's areas and Stage 6's map tiles handle them deliberately.

### 5.7 Raw vs. reference tables (staging pattern)

```
 data/raw/*.zip ──► GeoDataFrame ──► staging.<layer>   (as delivered, untouched)
                                          │  SQL: validate · repair · normalise · rename
                                          ▼
                                     ref.<layer>       (clean, typed, indexed, provenance FK)
```

Why two steps? `staging` preserves *what the source gave us*, so any repair can be compared against it. `ref` is what the rest of the system trusts. The `staging` tables are disposable and get dropped after a successful load.

### 5.8 Provenance and checksums

Each dataset has an entry in a committed manifest, `pipeline/sources.yaml`:

```yaml
- key: resolve_ecoregions_2017
  title: RESOLVE Ecoregions 2017
  url: https://storage.googleapis.com/teow2016/Ecoregions2017.zip
  license: CC-BY-4.0
  citation: "Dinerstein, E. et al. (2017) BioScience 67(6):534–545"
  sha256: null          # filled on first download ("trust on first use"), then enforced
```

A **checksum** (SHA-256) is a fingerprint of the file. If the publisher silently changes the file, the next run fails loudly instead of quietly producing different maps. The loader then writes a `source` row: URL, version, licence, checksum and `retrieved_at`. Every `ref` row links back to it.

### 5.9 Migrations

**Intuition:** a numbered diary of schema changes that replays in order on any fresh database.

**Detail:** files like `db/migrations/0001_source_and_ref.sql`, applied by a ~40-line Python runner that records each applied file in `schema_migrations`. Each migration runs in one transaction: all of it or none of it. We use plain SQL rather than Alembic, because SQL is the skill we're learning and an ORM migration tool would hide it.

---

## 6. How the pieces relate

```
 pipeline/sources.yaml ─┐
                        ▼
  download (httpx) ──► data/raw/  ── sha256 verify
                        │
                        ▼
  read (GeoPandas/pyogrio) ── assert CRS = 4326
                        │
                        ▼ to_postgis (SQLAlchemy + GeoAlchemy2)
  staging.<layer> ─── SQL (repair in PostGIS) ──► ref.<layer> ── GiST index ── ANALYZE
                        │                            │
                        └─► ref.geometry_repair      └─► source (provenance)
                                                         ▲
  db/migrations/*.sql ── migration runner ── creates ────┘ schema
```

---

## 7. Fit with the architecture

- **Build-time only** (ADR-001). The website never queries these tables. Stage 6 exports *from* them (e.g. ecoregions → PMTiles).
- **Natural geography first** (ADR-002/010). WGSRPD is loaded as *recording units*; RESOLVE is the expression layer; Natural Earth political lines go in their own table, `ref.ne_admin0_lines`, never mixed with the natural layers.
- **Provenance first-class** (ADR-003). The `source` table is born here and reused by every later stage.

---

## 8. Implementation approach

1. **Dependencies:** add `httpx`, `pyyaml`, `sqlalchemy`, `geoalchemy2`.
2. **Migration runner:** `flora_pipeline/db.py` (connection from `DATABASE_URL`, plus `migrate()`), and `make migrate`.
3. **Migration 0001:** schemas `ref` and `staging`; tables `source`, `ref.wgsrpd_l3`, `ref.resolve_ecoregion`, `ref.ne_land`, `ref.ne_lakes`, `ref.ne_rivers`, `ref.ne_admin0_lines`, `ref.geometry_repair`. Typed geometry columns (`geometry(MultiPolygon,4326)` / `MultiLineString`), GiST indexes, and `CHECK (ST_IsValid(geom))` on the polygon tables.
4. **Manifest + downloader:** `pipeline/sources.yaml`; `ingest/download.py` streams to `data/raw/`, skips files already present, and verifies or pins sha256.
5. **Loaders:** `ingest/reference.py`, one small function per layer: read → assert CRS → staging → SQL repair into `ref` → log repairs → index → ANALYZE → upsert `source`.
6. **Reports:** `make reference-report` prints feature counts, repairs, antimeridian features and the index check.
7. **Tests** (below) and docs.

Not in this stage: dissolving biomes or realms into their own geometries (do it when a map needs it, in Stage 6), WGSRPD Levels 1, 2 and 4 (add if Stage 4 needs them), tiles, rasters, any species data.

---

## 9. Expected files

```
db/migrations/0001_source_and_ref.sql
pipeline/sources.yaml
pipeline/src/flora_pipeline/db.py                 # connection + migration runner
pipeline/src/flora_pipeline/ingest/__init__.py
pipeline/src/flora_pipeline/ingest/download.py
pipeline/src/flora_pipeline/ingest/reference.py
pipeline/src/flora_pipeline/ingest/report.py
pipeline/tests/test_download.py                   # checksum logic (no network)
pipeline/tests/test_reference.py                  # integration, needs the loaded DB
Makefile                                          # + migrate, reference, reference-report
docs/learning/stage-02-reference-geography.md     # lessons added
```

---

## 10. Testing and acceptance criteria

| # | Criterion | Check |
|---|---|---|
| 1 | Migrations apply from scratch and are idempotent | `make db-reset && make migrate && make migrate` (the second run is a no-op) |
| 2 | Feature counts match the sources | WGSRPD L3 = 369 (⚠ confirm) · RESOLVE = 846 or 847 (one is "Rock & Ice") · counts printed for NE |
| 3 | All `ref` geometries are SRID 4326 and the right type | `Find_SRID` / `GeometryType` tests |
| 4 | 100% valid after repair, every repair logged | `ST_IsValid` true for all rows; `ref.geometry_repair` count = number of invalid rows in staging |
| 5 | Indexes exist and are used | `EXPLAIN` shows an index scan for a point query |
| 6 | Point checks (our *hypotheses*, to be confirmed) | Gobabeb, Namib (15.04, −23.56) → ecoregion "Namib Desert" (Deserts & Xeric Shrublands) and WGSRPD `NAM` · Bonga, SW Ethiopia (36.24, 7.26) → "Ethiopian montane forests" and `ETH` · Maó, Menorca (4.26, 39.89) → "Balearic sclerophyllous and mixed forests" and `BAL` |
| 7 | Area method works | WGSRPD `NAM` area via `geography` ≈ 825,000 km² (± 3%); the square-degree value is shown alongside for contrast |
| 8 | Provenance recorded | Every `ref` table's rows reference a `source` row with URL, licence, sha256, `retrieved_at` |
| 9 | Checksums enforced | A unit test with a tampered file → the loader refuses |
| 10 | Antimeridian features listed | The report names them (Fiji etc.) |
| 11 | Re-runnable | `make reference` a second time skips downloads and gives identical counts |

Test 6 is a real scientific check. If Gobabeb doesn't fall in the Namib ecoregion, either our load is wrong or our expectation is, and both are worth knowing.

---

## 11. Questions to test your understanding

1. What's the difference between `set_crs(4326)` and `to_crs(4326)`, and when would each be a bug?
2. Why can `ST_MakeValid` return lines or points, and why do we throw them away for ecoregions?
3. Why does a point-in-polygon query need *both* the `&&` bounding-box test and the exact test?
4. Why store `geometry` rather than `geography` if `geography` gives correct areas?
5. Why keep `staging` tables at all, instead of repairing in Python before writing?
6. WGSRPD is political by design. Why are we still using it?

---

## 12. Lessons learned

- **Two of our ecological expectations were wrong.** RESOLVE has no Balearic ecoregion; Menorca is in "Northeast Spain and Southern France Mediterranean forests". Bonga falls 1.3 km *outside* "Ethiopian montane forests", in "East Sudanian savanna". Edges are generalized, so a point near one is weak evidence of habitat.
- **Understand a pass, too.** Namibia's area passed a 3% tolerance but was 2.5% low. WGSRPD makes the Caprivi Strip its own unit; adding it gives 824,742 km² against ~825,000 published. The test now sums both at 0.5%.
- **"Null island" is fake land.** Natural Earth ships a tiny square at 0°, 0° to catch bad coordinates. We exclude it. The strict `NOT NULL` constraint on the same table is what led us to it.
- **Codes can collide.** "Rock and Ice" has biome number 11, the same as Tundra, with the name "N/A". We store its biome and realm as NULL.
- **Repair the slow thing once.** The first loader called `ST_MakeValid` twice per broken shape. Keeping the result in a temp table fixed that. The full load, with files already downloaded, takes 1:46.
- **Repairs were harmless.** 77 shapes were repaired (69 RESOLVE, 6 WGSRPD, 2 lakes), and none changed area by more than 0.1%.
- **Reloads are skipped when the checksums match.** If loader code changes, use `--force`. Once species rows reference `ref` tables (Stage 4), the loader's delete-and-insert will need revisiting.
