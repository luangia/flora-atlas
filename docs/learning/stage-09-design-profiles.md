# Stage 9 — Design and Profile Pages

Status: **Complete** · Prepared and implemented 2026-12-15
Plan reference: PROJECT_PLAN.md → Stage 9. (Stages 7 and 8 were dropped.)

---

## 1. Objective and expected outcome

**Objective:** make the atlas look like a modern botanical archive, and give every plant a full profile that stays honest about what isn't known.

**Expected outcome:** each plant page has an illustration, a specimen-style label, the map, sourced sections, and one clear panel for what's missing. The home page gets a search that forgives spelling mistakes.

---

## 2. Why this stage exists

The facts and the map work, but the pages look like a plain report. Design here isn't decoration: it decides whether a visitor can tell "a source says so" from "we worked it out" at a glance.

---

## 3. Dependencies

- **Stage 3:** topics, evidence classes, and `coverage` (what was searched for and not found).
- **Stage 4:** names and synonyms, which search uses.
- **Stage 6:** pages, the contract, and the map.

---

## 4. What we have to work with

Published statements per topic:

| | Coffee | *Welwitschia* | *Lysimachia* |
|---|---|---|---|
| Form and characteristics | 1 | 4 | 3 |
| Native range | 2 | 1 | 2 |
| Habitat | 1 | 1 | 1 |
| Evolution | 2 | 0 | 0 |
| Conservation | 0 | 0 | 1 |
| Adaptations, pollination, seed dispersal, associated organisms | 0 | 0 | 0 |

**The profiles are thin.** No plant has any ecology yet, and the `coverage` table is empty, so we can't honestly say "we looked and found nothing" about anything. A beautiful page would mostly show gaps. Section 6.4 proposes what to do.

### Illustrations found on Wikimedia Commons

| Plant | Candidate | Licence |
|---|---|---|
| Coffee | Plate from Köhler's *Medizinal-Pflanzen* | Public domain |
| *Welwitschia* | Plate 5368, W. H. Fitch, *Curtis's Botanical Magazine*, 1863 | Public domain |
| *Lysimachia* | No old plate found. Photos by Krzysztof Ziarnek (Kenraiz) in Polish botanic gardens | CC BY-SA 4.0 |

Kew also sells plate 5368 as "rights managed". We'd use the Commons scan, not Kew's.

---

## 5. Concepts, from intuition to detail

### 5.1 Design tokens

**Intuition:** a painter mixes a few colours first, then paints only from that palette.

**Detail:** colours, sizes and spacing get names in one place, and everything refers to the names. Changing `--forest` once changes the page, the legend and the map.

```css
:root { --paper: #f5f0e6; --ink: #2a2723; --forest: #3f5a45; }
h1    { color: var(--ink); }
```

MapLibre can't read CSS variables by itself, so a small script will pass the same values to the map.

### 5.2 Contrast

**Intuition:** pale grey on white is elegant until you read it in sunlight.

**Detail:** contrast compares the brightness of text and background, from 1 to 21. The accessibility standard WCAG AA asks for at least 4.5 for normal text. We measured the planned palette on our paper colour:

| Colour | Contrast | As text |
|---|---|---|
| Ink `#2a2723` | 13.1 | ✅ |
| Forest `#3f5a45` | 6.7 | ✅ |
| Terracotta `#a9603f` | 4.2 | ❌ |
| Ochre `#b89a5a` | 2.4 | ❌ |
| Dark terracotta `#8c4a2c` | 5.9 | ✅ |
| Dark ochre `#75591f` | 5.8 | ✅ |

So the pale versions are for fills and lines, and the dark ones for words.

### 5.3 Never by colour alone

**Intuition:** traffic lights also differ by position.

**Detail:** about 1 in 12 men can't easily tell some colours apart. Each evidence class therefore gets a *shape* and a *word* as well: solid mark for documented, outline for inferred, dashed for uncertain.

### 5.4 Pages that adapt to content

**Intuition:** a museum doesn't hang ten empty frames.

**Detail:** a section appears only if it has content. Gaps are gathered in one panel, which keeps two cases apart:

| Case | The page says |
|---|---|
| We searched and found nothing | "We looked in these sources and found nothing" |
| Nobody has looked yet | "Not researched for this atlas yet" |

### 5.5 Search that forgives

**Intuition:** a good librarian knows what you meant by "welwichia".

**Detail:** an index lists every word and which plants contain it. Fuzzy matching accepts words a few letters away (*edit distance*). All names and synonyms fit in a tiny file, so search runs in the browser with no server.

### 5.6 Self-hosted fonts

Fonts loaded from Google tell Google who visits. We'd serve open-licensed fonts from our own site instead. Italic matters: scientific names are always set in italics.

---

## 6. Design decisions to approve

### 6.1 Look

Warm paper, dark ink, forest green; thin rules instead of boxes and shadows; a specimen label like those on herbarium sheets. A mockup was shown in chat.

### 6.2 Fonts

*Newsreader* for headings and scientific names, *Source Sans 3* for text, *IBM Plex Mono* for label data. All have the open OFL licence.

### 6.3 Illustrations

Use the three above. The photo's caption would say *Lysimachia* was photographed in a botanic garden, because it's extinct in the wild. CC BY-SA asks us to credit the photographer, link the licence, and share changed versions under the same licence.

The alternative for *Lysimachia* is an honest empty frame.

### 6.4 Research ecology now

Research four topics for each plant: adaptations, pollination, seed dispersal and conservation. That gives up to 12 topic checks. Where nothing reliable turns up, we record *that*, with the sources searched. Every claim comes from a source that was opened, and is marked as not yet reviewed by a person.

Without this, the new design would mostly frame empty space. Cultivation and trade stay in Stage 11.

### 6.5 Search with MiniSearch

A small library (MIT licence). For three plants a plain filter would do, but it wouldn't forgive typos, and you want to add more plants.

---

## 7. How the pieces relate

```
research files (claims · coverage · illustrations)
        └─► PostGIS ─► export, format 2 ─┬─► plant pages
                                         │     label · illustration · map · sections · gaps panel
                                         └─► search index ─► home page
design tokens ─► page styles, legend and map colours
```

---

## 8. Fit with the architecture

- Uses the evidence model from Stage 3 as designed; no new tables expected.
- The contract grows (illustration, coverage, search names), so its format becomes 2.
- Still no React (ADR-018): pages are static, and search is a small script.

---

## 9. Implementation approach

1. Tokens, fonts and base styles.
2. Download the three images, shrink them for the web, and record their credit.
3. Research the four topics, with sources.
4. Extend the export and contract.
5. Components: label, evidence mark, citation, gaps panel, illustration.
6. Search on the home page.
7. Check contrast, keyboard use and phone width.

**Not in this stage:** clicking regions or the introduced-range layer (10), history and timeline (11), deployment (12).

---

## 10. Expected files

```
web/src/styles/{tokens,base}.css
web/src/components/{SpecimenLabel,Evidence,Illustration,Gaps,Search}.astro
web/src/scripts/search.ts
web/public/illustrations/*.jpg
web/src/pages/{index,plants/[slug]}.astro
pipeline export/{models,plants}.py · tests
data/curated/*.yaml · bibliography.yaml
```

New packages: `minisearch`, and three `@fontsource` font packages.

---

## 11. Testing and acceptance criteria

| # | Criterion | Check |
|---|---|---|
| 1 | Every text colour has at least 4.5 contrast on its background | Test on the tokens |
| 2 | Every statement shows its evidence class in words and shape, with its source | Test and browser |
| 3 | Empty topics appear only in the gaps panel, in the right group | Runs on all plants |
| 4 | "Found nothing" always names the sources searched | Runs on all plants |
| 5 | Every illustration shows creator, year, source and licence | Runs on all plants |
| 6 | A plant without an illustration still looks complete | Test plant |
| 7 | Search finds each plant by scientific name, common name and synonym | Runs on all plants |
| 8 | Search forgives a typo | Test |
| 9 | Search works with the keyboard alone | Browser check |
| 10 | No request leaves our site for fonts | Browser check |
| 11 | Works at phone width | Browser check |
| 12 | Natural regions still lead, with borders off for researched plants | Existing tests |

---

## 12. Questions to test your understanding

1. Why can't terracotta be used for small text here?
2. Why give evidence classes a shape as well as a colour?
3. What's the difference between the two kinds of gap?
4. Why host the fonts ourselves?
5. Why must *Lysimachia*'s caption say where the photo was taken?

---

## 13. Lessons learned

1. **Keep colours in one place, in code.** CSS variables can't reach the map, so the values live in a small TypeScript file that writes the CSS variables too. A test then checks contrast, so nobody can add a pale text colour by accident.
2. **Search results are leads, not sources.** One summary said 466 seeds where the abstract says 46.6. Every claim comes from text we opened.
3. **Read your own sentence against the source again.** Four drafts said slightly more than the source did, such as "habitat spoiled" for "quality reduced by 69%".
4. **An abstract is a source with limits.** Seven papers were only open as abstracts. The citation says so.
5. **"Nothing found" is content.** *Lysimachia*'s seed dispersal is the first such entry. It names four sources, so someone can continue from there.
6. **Originals are big; visitors needn't download them.** The *Lysimachia* photo went from 2.1 MB to about 100 KB or less. Git keeps a medium copy, and the build makes the small ones.
7. **A test can hold an idea.** One checks that every topic is either shown or listed as a gap, so no page can be silent without saying why.

**Changed from the plan:** colours live in `web/src/lib/tokens.ts` instead of a CSS file, and illustrations in `web/src/assets/`, where Astro can resize them. One small migration was needed (a description and licence link).
