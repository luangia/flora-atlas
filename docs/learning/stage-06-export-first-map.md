# Stage 6 — Export and First Map

Status: **Complete** · Prepared 2026-12-14
Plan reference: PROJECT_PLAN.md → Stage 6

---

## 1. Objective and expected outcome

**Objective:** see a real plant on a real map.

**Expected outcome:** `make export` turns the database into files, and the site gets one page per plant, such as `/plants/welwitschia-mirabilis/`. Each shows a map with land, rivers and lakes, the plant's natural regions, no political borders, and credits for every source.

It's a *vertical slice*: thin, but it goes all the way from raw data to the browser. Styling comes in Stage 9, and the full map in Stage 10.

---

## 2. Why this stage exists

So far everything lives in a database that visitors never see. This stage builds the bridge, and it checks our biggest assumption early: that static files alone can carry the atlas.

---

## 3. Dependencies

- **Stage 2:** land, lakes, rivers, ecoregions.
- **Stages 3 and 4:** published assertions, names, sources.
- **Stage 5:** merged ranges, home ecoregions, and how precise each range is.

---

## 4. What the data looks like

Measured in our database, as GeoJSON text:

| Layer | Points | Size |
|---|---|---|
| *Welwitschia*'s merged range | 1,435 | 30 KB |
| Coffee's merged range | 1,896 | 37 KB |
| Namib Desert ecoregion | 3,074 | 64 KB |
| Ethiopian montane forests ecoregion | 126,189 | **2.3 MB** |
| All land | 446,170 | 9 MB |
| All 847 ecoregions | 15,165,727 | **297 MB** |

So the two kinds of data need different treatment:
- **Ranges are tiny.** Send each one whole, with no simplification.
- **Ecoregions are enormous.** Nobody can download 297 MB to look at one plant.

---

## 5. Concepts, from intuition to detail

### 5.1 Vector tiles

**Intuition:** a street atlas doesn't print the country on one giant sheet. It has an overview page and many detailed pages, and you open only the ones you need.

**Detail:** at zoom 0 the world is one square tile. Each zoom level splits every tile into four, so zoom *z* has 4^z tiles.

```
zoom 0        zoom 1          zoom 2
┌────┐      ┌──┬──┐       ┌─┬─┬─┬─┐
│    │      ├──┼──┤       ├─┼─┼─┼─┤   … a screen shows only
└────┘      └──┴──┘       ├─┼─┼─┼─┤     a handful at any zoom
 1 tile      4 tiles      └─┴─┴─┴─┘ 16
```

*Vector* tiles hold shapes and attributes, not pictures. The browser draws them, so we control every colour and can highlight one ecoregion without a new download.

### 5.2 PMTiles

**Intuition:** one thick book with a good index, instead of a million loose pages.

**Detail:** tiles normally need a server or a huge number of small files. PMTiles packs them into one file. The browser reads the index, then asks for just the bytes it needs with an HTTP **range request** (`Range: bytes=5000-9000`). Any static host that supports range requests works.

### 5.3 Simplification

**Intuition:** from an aeroplane you can't see every bend in a coastline, so a small-scale map shouldn't draw them.

**Detail:** Douglas–Peucker draws a straight line between two points and keeps a point in between only if it's farther from that line than a tolerance. Applied to one shape at a time it breaks shared edges: two neighbours get simplified differently, and gaps or overlaps appear. **tippecanoe**, the tool that builds our tiles, simplifies shared borders together and chooses a tolerance for each zoom level.

```sql
-- Ethiopian montane forests at a 0.01° tolerance: 2.3 MB → 59 KB
SELECT ST_AsGeoJSON(ST_SimplifyPreserveTopology(geom, 0.01), 4)
```

Simplified shapes are for looking at. Every measurement still uses the originals.

### 5.4 Web Mercator and the globe

**Intuition:** a globe has no stretched corners.

**Detail:** tiles are cut in Web Mercator, which made the northern taiga almost five times too big in Stage 5. MapLibre can draw the same tiles on a **globe** when zoomed out, and it blends into a flat map as you zoom in, where distortion no longer shows.

### 5.5 A map style is data

**Intuition:** a painting-by-numbers sheet: the shapes are fixed, and a list says which colour goes where, in what order.

```js
{ id: 'home', type: 'fill', source: 'atlas', 'source-layer': 'ecoregions',
  filter: ['in', ['get', 'eco_id'], ['literal', homeIds]],   // only this plant's regions
  paint: { 'fill-color': '#5d7a5a', 'fill-opacity': 0.55 } }
```

This is what keeps the atlas scalable. Every plant uses the *same* ecoregion tiles, and its own file only lists ecoregion numbers.

### 5.6 A contract between two languages

**Intuition:** a plug and a socket made to one drawing.

**Detail:** Python writes the files and TypeScript reads them. One Pydantic model defines the shape, gives a JSON Schema, and that generates the TypeScript types. The build also refuses files with a different format number. (Astro doesn't check types while building; see §14.)

---

## 6. Design decisions to approve

### 6.1 What the map shows first

*Welwitschia*'s recorded range has the exact outline of Angola and Namibia. Drawing it prominently would put political borders back on our border-free map, and repeat the mistake Stage 5 avoided.

| Plant's range is… | Shown first | Behind a switch |
|---|---|---|
| Narrowed (*Welwitschia*, coffee) | Home ecoregions | "Recorded within" area |
| Single (*Lysimachia*) | Recorded range, with its coarse-unit note | – |
| Broad (future plants) | Recorded range, labelled "recorded somewhere within" | – |

Even a home ecoregion doesn't mean the plant grows all over it, so the legend says "natural regions where it grows", and the method is one click away.

> **Changed at approval:** country borders are available now, as a switch, instead of waiting for Stage 10. They're off for plants with researched regions. For plants without them, the recorded area shows with faint dashed borders, just enough to see where it is today. Disputed lines are dotted.

### 6.2 Globe by default

It avoids misleading sizes and suits an atlas. It needs a browser with WebGL; without one, the page still shows the same facts as text.

### 6.3 Generated files stay out of git

Tiles and plant files can be rebuilt, so GitHub builds them from scratch along with the site. The cost is that the website checks have to wait for the pipeline. Plants' *research* stays in git as before.

### 6.4 No React yet

The architecture plans React for interactive parts. One map needs only a small script, so React waits until Stage 9 or 10 shows a real need.

### 6.5 New tools

| Tool | Used for | Where |
|---|---|---|
| tippecanoe | Builds the tiles | Homebrew on the Mac, also on GitHub |
| maplibre-gl | Draws the map | Website |
| pmtiles | Lets MapLibre read PMTiles | Website |
| json-schema-to-typescript | Generates the types | Development only |

---

## 7. How the pieces relate

```
PostGIS
  ├─ land · lakes · rivers · ecoregions ─► tippecanoe ─► atlas.pmtiles   (shared by all plants)
  ├─ native_range ─────────────────────────────────────► <slug>.range.geojson
  └─ published assertions, names, sources ─► Pydantic ─► <slug>.json
                                                │
                                          JSON Schema ─► TypeScript types
                                                              │
web/ (Astro) ── one static page per plant ◄──────────────────┘
   └─ MapLibre: base layers + ecoregions filtered by this plant's numbers + range
```

---

## 8. Fit with the architecture

- Delivers ADR-001 (static site) and ADR-004 (MapLibre and PMTiles).
- The export reads only `published_assertion`, so unverified leads can't reach the site.
- Follows ADR-010: borders are off for researched plants, and faint and dashed otherwise. They sit in their own layer of the shared tile file.

---

## 9. Implementation approach

1. Install the tools.
2. `export/models.py`: the contract, and its generated schema.
3. `export/plants.py`: a JSON and a range file for every listed plant, with only the sources it uses.
4. `export/tiles.py`: the shared tile file, zooms 0–6. (Zoom 8 made it 51 MB; zoom 6 is 14.6 MB and the browser enlarges it.)
5. The page: static facts first, then the map on top.
6. Credits, generated from each source's recorded licence and citation.
7. GitHub: export, then build the site.

**Not in this stage:** search, design (9), filters and place labels (10), observations (7).

---

## 10. Expected files

```
pipeline/src/flora_pipeline/export/{__init__,models,plants,tiles}.py
pipeline/tests/test_export.py
web/src/pages/plants/[slug].astro
web/src/scripts/plant-map.ts
web/src/lib/{map-style,plants}.ts
web/src/generated/plant.d.ts
web/package.json · Makefile · .github/workflows/check.yml · .gitignore
```

---

## 11. Testing and acceptance criteria

| # | Criterion | Check |
|---|---|---|
| 1 | Every listed plant exports and matches the schema | Runs on all plants |
| 2 | Unverified claims are never exported | Test |
| 3 | Every claim's sources are in its file, with licence and citation | Runs on all plants |
| 4 | Each range file is under 200 KB | Runs on all plants |
| 5 | The tile file is under 25 MB (Cloudflare Pages' limit per file) | Test |
| 6 | No borders shown for researched plants; dashed for the others | Test |
| 7 | Every home ecoregion exists in the tiles at every zoom | Test: small shapes can vanish when simplified |
| 8 | The page loads in under 2 s on the local server | Measured in the browser |
| 9 | The map credits every source it shows | Browser check |
| 10 | Without WebGL, the facts are still readable | Browser check |
| 11 | Exporting twice gives identical plant files | Test |
| 12 | It works at phone width | Browser check |

---

## 12. Known issues to handle

- **Coastlines don't match.** About 1,200 km² of *Welwitschia*'s recorded range falls in the sea on Natural Earth's coastline, because the two outlines were drawn separately. It's 0.06% of the range, so we accept it and say so.
- **Shapes at 180°.** None of our plants reach it, but the tiles do. Check Fiji and Chukotka by eye.

---

## 13. Questions to test your understanding

1. Why send ranges as whole files but ecoregions as tiles?
2. Why does highlighting an ecoregion need no new download?
3. What goes wrong if neighbouring shapes are simplified separately?
4. Why would drawing the recorded range first undermine the project's idea?
5. Why should the website fail to build when the data format changes?

---

## 14. Lessons learned

1. **Measure before choosing a zoom.** Zoom 8 gave 51 MB, twice the host's limit. Zoom 6 gives 14.6 MB, and few people will notice, because ecoregion edges are approximate anyway.
2. **Simplification is a judgement made by eye.** The smallest file made Mallorca look like a cut gem. A little more data fixed it.
3. **Types only help if something checks them.** Astro strips TypeScript types without checking them, so a renamed field would not stop the build by itself. The format number and the schema test cover part of this. A type checker would cover the rest.
4. **Don't depend on the folder you start in.** The site looked for its data relative to the current folder, and failed when started from elsewhere. Asking Astro for its public folder fixed it.
5. **Check your instrument.** The map first looked blank because the hidden browser pane had paused drawing, not because the code was broken.
6. **A box around a shape can be wrong.** Around Fiji, a simple box spans the whole world. Measuring longitudes from 0 to 360 as well, and keeping the narrower box, fixes it.
7. **Choose what sets the frame.** Coffee's uncertain region reaches Malawi. Framing only the well-supported region keeps the map about what we know.
