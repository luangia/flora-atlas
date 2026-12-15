# Stage 4 — Species Identity & Authoritative Distributions

Status: **Complete** · Prepared 2026-12-14
Plan reference: PROJECT_PLAN.md → Stage 4

---

## 1. Objective and expected outcome

**Objective:** bring the first three real plants into the atlas, with names, identifiers and native ranges from Kew's World Checklist of Vascular Plants (WCVP).

**Expected outcome:**

```bash
make species       # import identity, synonyms and distributions from WCVP
make crosscheck    # ask GBIF and Wikidata whether they mean the same plant
make curate        # load our hand-researched claims
```

You could then ask the database "where is *Welwitschia* native, and who says so?" and get an answer with a citation. There's still no map (Stage 6).

---

## 2. Why this stage exists

Everything later hangs on two facts: **which plant** we mean, and **where it's native**. Stage 5 intersects that range with ecoregions. Stage 7 compares millions of observations against it. A wrong identifier or a misread flag here would spread silently into every map.

---

## 3. Dependencies

- **Stage 2:** `ref.wgsrpd_l3`, because WCVP records ranges in those units.
- **Stage 3:** taxa, assertions, citations, coverage and the YAML loader.
- **ADR-002** (WCVP records the range) and **ADR-009** (observations never do).

---

## 4. What the live sources say

Checked through GBIF's copy of WCVP (published 2026-06-04) and Wikidata, while preparing this lesson.

| | *Coffea arabica* | *Welwitschia mirabilis* | *Lysimachia minoricensis* |
|---|---|---|---|
| Author | L. | Hook.f. | J.J.Rodr. |
| Published | *Sp. Pl.*: 172 (1753) | *Gard. Chron.* 1862: 71 | *Bull. Soc. Bot. France* 25: 240 (1878) |
| Family | Rubiaceae | Welwitschiaceae | Primulaceae |
| WCVP ID | 45400 | 339841 | 2492948 |
| IPNI ID | 747038-1 | 383591-1 | 701239-1 |
| GBIF key | 2895345 | 5275521 | 4007266 |
| Wikidata | Q47685 | Q156926 | Q5492398 |
| Synonyms | 32 | 4 | 0 |
| Native units | Ethiopia, Sudan, Kenya | Angola, Namibia | Balearic Islands, **extinct** |
| Introduced units | 68 | 0 | 0 |

All three IPNI and GBIF identifiers agree across the sources. The "native **and** extinct" case that shaped Stage 3 is real.

### Four things in the data that could mislead us

**1. Blank means native.** In GBIF's copy, introduced units say `INTRODUCED`. Native ones say *nothing at all*. WCVP's own file uses flags (`introduced` = 0 or 1). Reading a blank as "unknown" would erase every native range.

**2. "Sudan" includes South Sudan.** The WGSRPD unit predates South Sudan's independence in 2011. I checked its shape: it contains both Khartoum and the Boma Plateau, where wild coffee is reported. So a 2.5-million-km² unit, much of it desert, is marked native because of one forested corner. Added together, coffee's native units cover about 4.2 million km². The real wild range is a tiny part of that.

**3. Coffee's list leaves out famous coffee countries.** Yemen, India, Java and Vietnam aren't in it at all. WCVP tracks where plants grow as part of the flora, not where they're farmed. So:
- this list is **not a map of coffee cultivation**, and must never be labelled as one;
- a unit that isn't listed means "not recorded", not "absent".

Cultivation will come from curated history (Stage 11) and observations (Stage 7).

**4. Common names need a human.** Wikidata's only English name for *Lysimachia minoricensis* is "Loosestrife", which is a name for the whole genus. It has no English name at all for *Welwitschia*. Importing names automatically would look finished and be wrong.

---

## 5. Concepts, from intuition to detail

### 5.1 Scientific names, authors and synonyms

**Intuition:** one person can have a maiden name, a nickname and a misspelling on an old letter. A plant can have dozens of published names, and only one is currently accepted.

**Detail:** *Welwitschia mirabilis* Hook.f. breaks down as:

```
Welwitschia    mirabilis         Hook.f.
genus          species epithet   author: J.D. Hooker ("filius", son of W.J. Hooker)
```

Its synonym *Tumboa bainesii* also refers to this plant in older books, so search must find it. Which name is accepted is a scientific judgement that changes over time. That's why we record *who* says so and *which version*.

### 5.2 Identifiers, not strings

**Intuition:** match people by passport number, not by name.

**Detail:** names collide, change and get misspelled, so each database issues IDs. The risk is linking an ID to the wrong plant. The defence is **triangulation**:

```
        WCVP 45400 ────── IPNI 747038-1
             │                  │
      scientific name      same IPNI ID?
             │                  │
       GBIF 2895345 ◄──── Wikidata Q47685
                 same GBIF key?
```

If Wikidata, reached by name, gives the same IPNI and GBIF IDs we already hold, all four mean the same plant. `make crosscheck` tests that and reports any disagreement.

### 5.3 From flags to our model

WCVP has three separate flags per plant and unit. They map straight onto Stage 3:

| WCVP | Our column |
|---|---|
| `introduced` = 0 | `establishment_means` = native |
| `introduced` = 1 | `establishment_means` = introduced |
| `extinct` = 1 | `extinct` = true |
| `location_doubtful` = 1 | `location_doubtful` = true, evidence class `uncertain` |

`degree_of_establishment` stays empty. WCVP doesn't say whether a plant is cultivated or invasive, so neither do we.

### 5.4 Streaming a large file

**Intuition:** to find three people in a phone book, you don't memorize the phone book.

**Detail:** WCVP holds over a million names in an 84 MB zip. We need about 40 rows of names and 75 of distributions. Python can read the compressed file line by line and keep only matching IDs, using almost no memory. Loading it all into PostGIS would add a large table that nothing uses.

### 5.5 A moving download

`wcvp.zip` always means "the latest", so its contents change when Kew publishes a new version. Our checksum then refuses the file, which is what we want: we review the new version, then accept it. Older releases are kept in Kew's `Archive/` folder, so the pinned version stays obtainable.

---

## 6. Design decisions to approve

### 6.1 One owner per fact

> **Changed after discussion (ADR-015):** all plants are listed in one `plants.yaml`, one line each. A plant gets its own file only when there is research to record. The example below shows the original idea.

Stage 3 has you type the accepted name, author and family into the YAML. But WCVP is the authority, so the same fact would live in two places and drift apart. Proposal: the YAML names the plant only by ID, and WCVP supplies the rest.

```yaml
taxon:
  slug: welwitschia-mirabilis
  wcvp_id: "339841"          # WCVP fills in name, author, family, IPNI ID, synonyms, range
  gbif_taxon_key: 5275521    # checked by `make crosscheck`
  wikidata_qid: Q156926
```

### 6.2 Are imported rows "verified"?

`verified_on` means "we checked the source". For a WCVP row, the dataset **is** the source, and the import copies it exactly. Proposal: set `verified_on` to the day the file was retrieved, with evidence class `documented` (or `uncertain` when the location is doubtful). This verifies that *Kew says so*. It isn't an independent check that Kew is right, and the citation makes that clear.

### 6.3 A small, honest set of curated claims

For each plant, I'd draft two or three claims about its form, each from a source I have actually opened, with the page or section noted. If I can't open a source, the claim stays an unverified lead and won't be published. You'd review them before the commit.

Common names get the same treatment: picked by hand, with a source.

---

## 7. How the pieces relate

```
 data/curated/<slug>.yaml ── wcvp_id ──┐
                                       ▼
 wcvp.zip ── checksum ── stream & filter ──► taxon, synonyms
 (84 MB)                               └───► assertion + distribution + citation
                                             origin = 'ingested'
                                                     │ level3_cod
                                                     ▼
                                              ref.wgsrpd_l3

 data/curated/<slug>.yaml ── claims, names, coverage ──► origin = 'curated'

 GBIF + Wikidata ── crosscheck ──► report only, writes nothing
```

The `origin` column from Stage 3 pays off here: re-importing WCVP never touches your claims, and reloading your YAML never touches WCVP's rows.

---

## 8. Fit with the architecture

- It fills the model from Stage 3 for the first time.
- Stage 5 reads the native units, and Stage 6 exports them.
- The website never calls GBIF or Wikidata. They're consulted at build time only (ADR-001).

---

## 9. Implementation approach

1. **Manifest:** add WCVP to `sources.yaml` with its checksum. **Download:** `wcvp.zip`, 84 MB, from `sftp.kew.org`.
2. **Inspect first:** confirm column names, flags and the licence in the file itself.
3. **Importer:** `ingest/wcvp.py` streams, filters and maps flags, replacing only `ingested` rows.
4. **YAML change:** identity by ID, as in §6.1. Update the models, loader, fixtures and editor schema.
5. **Crosscheck:** `ingest/crosscheck.py`, with polite, low-volume requests. It uses Wikidata's entity API, because its query service is in an outage and limits clients to one request per minute.
6. **Content:** three species files and their bibliography.
7. **Commands:** `make species`, `make crosscheck`.

**Not in this stage:** ecoregions (5), maps (6), observations (7), history events (11), illustrations (9), Ginkgo (after 12).

---

## 10. Expected files

```
pipeline/sources.yaml                              (+ WCVP)
pipeline/src/flora_pipeline/ingest/wcvp.py
pipeline/src/flora_pipeline/ingest/crosscheck.py
pipeline/src/flora_pipeline/curate/{models,load}.py  (identity by ID)
pipeline/tests/{test_wcvp,test_crosscheck,test_species}.py
data/curated/{coffea-arabica,welwitschia-mirabilis,lysimachia-minoricensis}.yaml
data/curated/bibliography.yaml
Makefile                                           (+ species, crosscheck)
```

---

## 11. Testing and acceptance criteria

| # | Criterion | Check |
|---|---|---|
| 1 | Native units match §4 | ETH, KEN, SUD · ANG, NAM · BAL |
| 2 | *Lysimachia* is native **and** extinct in BAL | Database test |
| 3 | Coffee has 68 introduced units, and none for Yemen, India, Java or Vietnam | Test, so the limitation stays visible |
| 4 | Doubtful locations become `uncertain` | Unit test with made-up rows |
| 5 | Every imported row cites WCVP with version and retrieval date | Database test |
| 6 | Searching "Tumboa bainesii" finds *Welwitschia* | Database test |
| 7 | All identifiers agree | `make crosscheck`; tests use saved answers, not the network |
| 8 | A deliberate mismatch is reported | Unit test |
| 9 | Importing twice changes nothing and spares curated rows | Counts before and after |
| 10 | An unknown WCVP ID, or one that points to a synonym, gives a clear error | Unit test |
| 11 | Every published claim cites a source that was opened | Review before commit |
| 12 | Ranges match the public POWO pages | Manual check, all three |

---

## 12. Questions to test your understanding

1. Why is "blank" the most dangerous value in this dataset?
2. Coffee isn't listed for Yemen. Name two wrong conclusions someone could draw.
3. Why does finding the same IPNI ID through two routes tell us more than two matching names?
4. The map will show all of "Sudan" as native for coffee. What should it say next to that?
5. What exactly does `verified_on` promise for a WCVP row?

---

## 13. Lessons learned

1. **The raw file was clearer than GBIF's copy.** Kew uses 0 and 1, so "blank means native" never reached our code. The importer still refuses a blank rather than guess.
2. **Read the README inside the dataset.** It gave the licence (CC BY 3.0, where GBIF says 4.0), the rule that quotes are plain text (860 rows contain one), and the real meaning of `reviewed`: the plant's *family* was peer reviewed, not the plant.
3. **Kew also describes ranges in words.** "SW. Ethiopia, E. South Sudan, N. Kenya (Mt. Marsibit)" is far more precise than the three map units, and can correct the impression the map gives.
4. **A skipped check is not a passed check.** This came up twice: Wikidata's refusal and tests without a database.
5. **Respect a refusal.** Wikidata blocked us for a stated reason. The fix was to meet its policy, not to disguise the client.
6. **Sources disagree, and that is content.** *Welwitschia*'s lifespan and coffee in Yemen are recorded as `uncertain`, with the disagreement in the text.
7. **"Not listed" is not "contradicts".** Kew omits Yemen, so it isn't cited as evidence against Yemen.
