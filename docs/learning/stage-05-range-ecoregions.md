# Stage 5 — From Recorded Range to Natural Geography

Status: **Complete** · Prepared 2026-12-14
Plan reference: PROJECT_PLAN.md → Stage 5

---

## 1. Objective and expected outcome

**Objective:** say which natural regions a plant belongs to, starting from a range recorded in botanical countries.

**Expected outcome:** `make ranges` computes, for every listed plant:
- one merged range shape, without the internal borders;
- every ecoregion that overlaps it, with areas and shares;
- a clear label for how far that answer can be trusted.

There's still no map. That's Stage 6.

---

## 2. Why this stage exists

This is the project's central promise: plants belong to natural regions, not countries. Kew records ranges in units that mostly follow political borders. Stage 5 translates.

It's also where the atlas could most easily mislead people. I ran the plain calculation on our data while preparing this lesson, and **it gives correct numbers and wrong conclusions.**

---

## 3. What the real data says

| Plant | Overlapping ecoregions | Largest overlap | Where it really grows |
|---|---|---|---|
| *Welwitschia* | 20 | Angolan wet miombo **woodlands**, 20% | Kaokoveld and Namib **deserts**: 5.5% together |
| Coffee | 26 | Sahelian Acacia **savanna**, 32% | Includes Ethiopian montane **forests**: 1.6% |
| *Lysimachia* | 1 | Mediterranean forests, 94% | The same, but on Menorca only |

*Welwitschia* grows in the desert corner of Angola. The calculation gets the whole country, most of which is woodland. The geometry isn't wrong. The question was.

**The overlap answers:** "which ecoregions are inside the units where this plant is recorded?"
**People will read it as:** "which ecoregions does this plant live in?"

---

## 4. Dependencies

- **Stage 2:** valid geometry and spatial indexes.
- **Stage 3:** evidence classes, citations, `method`.
- **Stage 4:** native units and Kew's range descriptions.

---

## 5. Concepts, from intuition to detail

### 5.1 Overlay analysis

**Intuition:** lay one transparent map over another and colour in where the shapes overlap.

**Detail:** three PostGIS functions do the work.

| Function | Result |
|---|---|
| `ST_Union` | Merges shapes into one and removes shared borders |
| `ST_Intersects` | Yes or no: do they touch? Fast, uses the GiST index |
| `ST_Intersection` | The overlapping shape itself. Slow |

```sql
SELECT e.eco_name, ST_Area(ST_Intersection(r.geom, e.geom)::geography) / 1e6 AS km2
FROM native_range r
JOIN ref.resolve_ecoregion e ON ST_Intersects(r.geom, e.geom);  -- index first, then cut
```

The index compares bounding boxes to discard most of the 847 ecoregions, and only the rest are cut. All three plants took 18 seconds.

Merging is also where the political border disappears. Angola and Namibia go in as two units and come out as one range.

### 5.2 Measuring area on a round Earth

**Intuition:** flatten an orange peel and something has to stretch.

**Detail:** longitude and latitude are angles, so "square degrees" aren't a fixed size. Web Mercator, used by most web maps, keeps shapes but inflates areas away from the equator. Measured on our data, in km²:

| Ecoregion | On the spheroid | Equal-area (EPSG:6933) | Web Mercator |
|---|---|---|---|
| Ethiopian montane forests (near the equator) | 67,663 | 67,663 | 69,377 |
| Namib Desert | 79,230 | 79,231 | 95,490 |
| Our Mediterranean forests | 90,851 | 90,851 | 168,549 |
| Scandinavian and Russian taiga | 2,170,289 | 2,170,288 | **10,545,830** |

Web Mercator makes the taiga almost five times too big. Both proper methods agree within 1 km². We'll use EPSG:6933, and use the spheroid as a test.

### 5.3 Scale mismatch

**Intuition:** "lives in Europe" is true of someone in Lisbon. It doesn't make them partly Finnish.

**Detail:** a coarse record can't be made precise by cutting it into finer pieces. Precision has to come from other evidence. This is a form of the **ecological fallacy**: assuming that what's true of an area is true of everything in it.

### 5.4 The modifiable areal unit problem (MAUP)

**Intuition:** redraw voting districts and the winner can change, though no voter moved.

**Detail:** results that depend on area units change when the units change. "Sudan" in WGSRPD covers two modern countries. With a separate South Sudan unit, coffee's Sahel share would collapse, while the coffee stayed where it is. So a share of a recorded range describes the *recording system* at least as much as the plant.

### 5.5 Slivers and gaps

**Intuition:** two people tracing the same coastline never draw the same line.

**Detail:** layers from different sources don't line up exactly.
- **Slivers** are tiny false overlaps. Kenya overlaps "Zambezian flooded grasslands" by 0.4 km².
- **Gaps** are places only one layer covers. 5.7% of the Balearic unit lies outside every ecoregion, because the coastlines differ.

Slivers get flagged, not deleted. Gaps get reported, so shares never quietly fail to add up to 100%.

---

## 6. Design decisions to approve

### 6.1 Two separate answers

| | **Candidate ecoregions** | **Home ecoregions** |
|---|---|---|
| Comes from | Calculation, for every plant | Research, with a source |
| Means | "Within the recorded range" | "This plant grows here" |
| Evidence class | Always `inferred` | `documented`, `inferred` or `uncertain` |
| Scales to new plants | Automatic | When someone researches it |
| How the atlas uses it | Background detail | **The headline** |

A home ecoregion must also be a candidate. If it isn't, the database refuses it, because either the research or the range is wrong and someone should look.

```yaml
# data/curated/welwitschia-mirabilis.yaml
ecoregions:
  - name: Kaokoveld desert
    evidence: documented
    citations: [{source: ..., locator: ...}]
```

For each plant the atlas can then say one of three things:

| State | When | Example |
|---|---|---|
| **Narrowed** | Home ecoregions are researched | *Welwitschia*, coffee |
| **Single** | Only one candidate exists | *Lysimachia* |
| **Broad** | Many candidates, no research yet | Most future plants |

"Broad" plants show Kew's own words ("SW. Angola to NW. & WC. Namibia") and never a ranked list of ecoregions.

### 6.2 No automatic filtering by habitat

Kew calls *Welwitschia*'s habitat "desert or dry shrubland", so we could keep only desert ecoregions. That works nicely there. But Kew calls coffee's habitat "seasonally dry tropical", and the same rule would likely **remove the moist montane forests where coffee is native**. A rule that works on one plant and fails silently on the next isn't reliable.

### 6.3 A sliver rule

An overlap is a sliver if it's under 0.1% of the range **and** under 1% of the ecoregion. Both matter: a tiny ecoregion can lie entirely inside a huge range and still be real.

---

## 7. How the pieces relate

```
distribution (native units)          ref.resolve_ecoregion
          │                                   │
          ▼ ST_Union                          │
   derived_range ────── ST_Intersection ──────┤
   one shape, no borders                      ▼
                                       derived_overlap
                                       candidates · always 'inferred'
                                              │ must contain
data/curated/<slug>.yaml ── ecoregions: ──►  home ecoregions
                                             sourced assertions
                                              │
                                              ▼
                              view: narrowed · single · broad
```

---

## 8. Fit with the architecture

- Implements ADR-002: record in WGSRPD, express in ecoregions.
- Everything computed can be deleted and rebuilt. Research lives in YAML.
- Stage 6 draws the merged range, Stage 7 checks home ecoregions against observations, and Stage 8 samples climate inside them.

---

## 9. Implementation approach

> **Changed while building (ADR-016):** instead of computing overlaps per plant, we cut all units by all ecoregions once, and each plant's candidates are a view. `make reference` does the cutting, and `make ranges` prints the result.

1. **Migration `0003`:** `derived_range`, `derived_overlap`, a new `ecoregion` kind of assertion, and the view.
2. **Computation:** `analyse/ranges.py` with the SQL, for all listed plants at once.
3. **YAML:** an `ecoregions:` section, with names checked against RESOLVE.
4. **Research:** home ecoregions for coffee and *Welwitschia*, only from sources I can open.
5. ***Lysimachia*:** a note that Menorca is only 14% of its recording unit (727 of 5,102 km²).
6. **Report:** `make range-report` prints each plant's state, candidates and gaps.

**Not in this stage:** maps or export (6), occurrence points (7), climate (8).

---

## 10. Expected files

```
db/migrations/0003_ranges_and_ecoregions.sql
pipeline/src/flora_pipeline/analyse/{__init__,ranges}.py
pipeline/src/flora_pipeline/curate/{models,load}.py   (+ ecoregions)
pipeline/tests/test_ranges.py
data/curated/{coffea-arabica,welwitschia-mirabilis,lysimachia-minoricensis}.yaml
data/curated/{bibliography.yaml,species.schema.json}
Makefile                                              (+ ranges, range-report)
```

---

## 11. Testing and acceptance criteria

| # | Criterion | Check |
|---|---|---|
| 1 | Every listed plant has one valid merged range | Runs on all plants |
| 2 | Overlaps plus the reported gap equal the range area | Runs on all plants, within 0.1% |
| 3 | Equal-area and spheroid areas agree | Within 0.1% |
| 4 | Every computed row is `inferred`, with its method | Database constraint |
| 5 | *Welwitschia* overlaps the Namib and Kaokoveld deserts | Test |
| 6 | The largest overlap is **not** a home ecoregion for *Welwitschia* | Test, so the trap stays visible |
| 7 | A home ecoregion outside the candidates is refused | Database test |
| 8 | A misspelled ecoregion gets a helpful error | Unit test |
| 9 | Kenya's 0.4 km² overlap is flagged as a sliver | Test |
| 10 | *Lysimachia*'s coarse unit is stated | Test |
| 11 | Running twice changes nothing | Counts before and after |
| 12 | A plant without research is "broad", not an error | Test with a fictional plant |

---

## 12. Questions to test your understanding

1. Why is "20% of *Welwitschia*'s range is wet woodland" both true and misleading?
2. Why would splitting "Sudan" in two change coffee's numbers but not the coffee?
3. Why does the sliver rule need two conditions?
4. Why must a home ecoregion also be a candidate?
5. Which would you trust more for a new plant: 26 computed ecoregions or one sentence from Kew?

---

## 13. Lessons learned

1. **Look for the shared work.** Per plant, the overlay took about 6 seconds. Plants share units, so doing the whole planet once (about a minute) makes every later plant a quick sum.
2. **Views can't go stale.** Candidates are recalculated from current data each time they're read, so nobody has to remember to refresh them.
3. **Check the extremes.** Sorting by the largest gap showed Magadan at 8.5 million km². The cause was an outline passing 180° by about a metre.
4. **"Straight" depends on the method.** For units with long straight borders, like Wyoming, equal-area and spheroid areas differ by up to 1.4%. Neither is broken; they connect distant points differently. My planned 0.1% tolerance was wrong.
5. **Coordinates beat names.** A paper's table of 29 *Welwitschia* sites could be tested directly: 13 in the Namib, 8 in the Kaokoveld, 7 in savanna woodland mostly at the desert's edge, 1 in mopane, 0 in miombo.
6. **Maps have a resolution.** RESOLVE has no forest on the Boma Plateau, though wild coffee grows there. The map is too coarse; the plant isn't wrong.
7. **New reading can change old claims.** Research for this stage turned up a paper that contradicts the Yemen claim from Stage 4.
