# Stage 3 — Evidence-Driven Data Model

Status: **Complete** · Prepared 2026-12-14, implemented 2026-12-14

> §12 lists where the build differs from this lesson.
Plan reference: PROJECT_PLAN.md → Stage 3

---

## 1. Objective and expected outcome

**Objective:** a database in which a richly documented plant, a barely documented plant and a plant nobody has researched yet are all *valid*, and are all *different*.

**Expected outcome:** you write one YAML file per species and run:

```bash
make validate     # check curated files, no database needed
make curate       # load them into PostGIS
```

The database can then answer "what do we know about this plant, how do we know it, and what is missing?" The database itself refuses a claim that has no source.

This stage uses **fictional test plants only**. Real species arrive in Stage 4, so no scientific claim is made here.

---

## 2. Why this stage exists

The brief's central promise is that missing information is never presented as proof of absence. That can't be bolted on in the UI. If the database can't tell "no pollinator is documented" from "we haven't looked", no amount of design can.

It's also cheap to get right now and expensive later, because Stages 4–11 all write into this model.

---

## 3. Dependencies

- **Stage 2:** the `source` table, the migration runner, and `ref.wgsrpd_l3` (distributions point at its units).
- **Stage 1:** the Python package, tests and Makefile.
- **Decisions:** ADR-003 (evidence-driven model), ADR-008 (curated YAML in git), ADR-009 (occurrences never set native status).

---

## 4. Four corrections to the planned model

Re-reading ARCHITECTURE.md §4 before building it turned up four problems.

### 4.1 One column can't say "native *and* extinct"

The plan had a single `establishment_means` column with the values native, introduced, naturalized, cultivated, extinct, doubtful… But these answer **different questions**. *Lysimachia minoricensis* is native to the Balearic unit *and* extinct there. One column forces us to pick one and lose the other.

| Question | Column | Values |
|---|---|---|
| How did it get here? | `establishment_means` | native · introduced · uncertain |
| How settled is it? | `degree_of_establishment` (optional) | cultivated · established · invasive… |
| Is it gone from here? | `extinct` | true / false |
| Is the record itself doubtful? | `location_doubtful` | true / false |

Darwin Core, the biodiversity data standard, makes the same split between `establishmentMeans` and `degreeOfEstablishment`. WCVP also publishes introduced, extinct and doubtful as separate flags, so Stage 4 loads cleanly.

### 4.2 "Undocumented" isn't a kind of claim

The plan listed `undocumented` as an evidence class. But a claim *asserts* something, and "undocumented" means there's nothing to assert. So:
- claims are `documented`, `inferred` or `uncertain`;
- `undocumented` is a property of a **topic**, and comes from the coverage table (§5.3).

Users still see all four states. They just come from the right places.

### 4.3 "Disputed" mixes up two axes

| Axis | Question | Values |
|---|---|---|
| **Evidence class** | How well does the *world's evidence* support this? | documented · inferred · uncertain |
| **Verification** | Have *we* read the source? | unverified · verified |

A coffee legend can be `uncertain` **and** `verified`: we read the source, and it is indeed a legend. "Disputed" is about the evidence, so it belongs under `uncertain`. Citations get a `stance` (supports or contradicts), so a conflict can show both sides.

### 4.4 Build only what we can test now

The plan creates `occurrence` and `derived_overlap` here too. Stage 2 showed that schemas designed before seeing the data need fixing (the null land class, Null island). I propose moving those tables to the stages that fill them: overlaps to Stage 5, occurrences to Stage 7.

---

## 5. Concepts, from intuition to detail

### 5.1 An assertion and its evidence

**Intuition:** a museum label. The statement is printed large, and the small print says who established it and where it was published. Flora Atlas never prints a label without small print.

**Detail:** claims, interactions, events, distributions and conservation assessments differ in *content*, but all need the *same* evidence fields. Three ways to model that:

| Option | Problem |
|---|---|
| Repeat evidence columns and a citation join table for each type | Five copies of the same rules, which will drift apart |
| One citation table with `(table_name, row_id)` | The database can't check that the row exists. No real foreign key. |
| **A shared parent table (proposed)** | One extra join |

The third is the *supertype/subtype* pattern:

```
                     ┌────────────── assertion ──────────────┐
 taxon ◄─────────────│ taxon · kind · topic                  │◄──── citation ────► source
                     │ evidence_class · verification · method│     locator · stance
                     └───┬──────┬───────┬───────┬────────┬───┘
                   1:1   │      │       │       │        │
                      claim  inter-  distri-  histor-  conservation
                             action  bution   ical     _assessment
                                              event
```

One set of evidence rules, enforced once, for everything the atlas says.

### 5.2 Constraints as guarantees

**Intuition:** a rule in a document is a request. A rule in the database is a wall.

Most rules are simple:

```sql
evidence_class text NOT NULL CHECK (evidence_class IN ('documented','inferred','uncertain')),
CHECK (evidence_class <> 'inferred' OR method IS NOT NULL),       -- inferred? say how
CHECK ((verification = 'verified') = (verified_on IS NOT NULL))   -- verified? say when
```

"Every assertion has at least one citation" is harder, because it spans **two tables**. It also has a chicken-and-egg problem: the citation needs the assertion's ID, so the assertion must be inserted first, at a moment when it has no citation.

The answer is a **deferred constraint trigger**. The check waits until the transaction commits:

```
BEGIN
  INSERT assertion          ← no citation yet: allowed for now
  INSERT citation           ← fixed
COMMIT                      ← checked here. No citation? The whole transaction is undone.
```

It also has to fire when a citation is *deleted* or moved, or the last one could quietly be removed later.

### 5.3 Coverage: the difference between "unknown" and "not looked"

**Intuition:** an explorer's map. "Here is a mountain", "we surveyed this area and it's empty", and "nobody has been here" are three different things. A blank patch shouldn't stand for both of the last two.

**Detail:** a small `topic` table lists what we could know about any plant (pollination, seed dispersal, domestication…), grouped by the five dimensions. A `coverage` row records that we searched for a topic, **when** and **where we looked**.

A view, `knowledge_state`, combines every plant with every topic:

| Coverage row | Assertions on the topic | Result shown |
|---|---|---|
| none | none | **Not yet researched** |
| nothing found + date + places searched | none | **Undocumented** |
| any | verified | **Known**, with its strongest evidence class |
| any | only unverified | **In review** (never published) |
| nothing found | some exist | **Contradiction**: validation fails |

"Not yet researched" needs no row at all. It's what the view returns when nothing matches (a `CROSS JOIN` of plants and topics, then `LEFT JOIN`s). So forgetting to record something can never turn into a false claim that it's undocumented.

### 5.4 Uncertain dates: EDTF

**Intuition:** "around 1690" isn't a worse version of "1690". It's a different, honest fact.

**Detail:** EDTF (Extended Date/Time Format, part of ISO 8601) has a notation for this. I tested the Python `edtf` library (5.0.2, MIT) on the forms we need:

| Written | Means | Earliest | Latest |
|---|---|---|---|
| `1714` | in 1714 | 1714 | 1714 |
| `15XX` | sometime in the 1500s | 1500 | 1599 |
| `1690~` | about 1690 | 1690 | 1690, flagged approximate |
| `1690~/1700~` | about 1690 to about 1700 | 1690 | 1700, flagged approximate |
| `-0800` | astronomical year −800 (801 BCE) | −800 | −800 |
| `../1600` | some time up to 1600 | *(open)* | 1600. The library's year lookup crashes here, so we handle open ends ourselves. |

We store the original text **and** the computed years. The text is the truth; the years are for sorting and drawing. For `1690~` we don't invent a margin such as ±10 years. We store the flag, and Stage 11 can draw a soft edge.

### 5.5 Controlled vocabularies

**Intuition:** if one file says "pollinated by" and another says "pollinator", no query finds both.

**Detail:** two tools for two situations:
- **`CHECK` lists** for small, fixed sets the code depends on (evidence class, verification).
- **Lookup tables** for lists that grow and need labels (topics). Adding a topic is a data change, not a schema change.

### 5.6 Two gates: Pydantic and PostgreSQL

**Intuition:** airport check-in and the boarding gate. The first catches problems early with a helpful message. The second makes sure nothing slips through.

- **Pydantic** checks the YAML and reports the file, field and reason. It rejects unknown fields, so a typo like `evidnce:` is an error, not silently ignored.
- **PostgreSQL** enforces the rules whatever writes to it: the YAML loader, Stage 4's WCVP import, or you in `make db-psql`.

YAML has traps that strict types catch: an unquoted `no` (the language code for Norwegian) becomes `false`, and an unquoted `1714` becomes a number instead of a date string.

### 5.7 Changing a published schema

Migration `0001` is on GitHub, so it's frozen. `source` needs to hold books and papers as well as datasets, and those have no checksum or data licence. We change it in `0002`:

```sql
ALTER TABLE source ADD COLUMN kind text NOT NULL DEFAULT 'dataset' …;
ALTER TABLE source ALTER COLUMN files DROP NOT NULL;
-- …but datasets must still have them:
ALTER TABLE source ADD CHECK (kind <> 'dataset' OR (files IS NOT NULL AND license IS NOT NULL));
```

Your existing database upgrades in place, and Stage 2's data stays.

---

## 6. How the pieces relate

```
 data/curated/bibliography.yaml ─┐
 data/curated/<species>.yaml ────┤
                                 ▼
                    Pydantic models (gate 1) ──► clear error, file + field
                                 │
                                 ▼  one transaction per species
   ┌──────────────── PostgreSQL constraints (gate 2) ────────────────┐
   │ taxon ─ taxon_name                                              │
   │ assertion ─ claim / interaction / distribution / event / status │
   │ citation ─ source          topic ─ coverage                     │
   └───────────────┬──────────────────────────────┬──────────────────┘
                   ▼                              ▼
          knowledge_state (view)        published_assertion (view)
          what's known, missing,        verified only: the one thing
          or not looked for             Stage 6 may export
```

**Reloading is safe.** The YAML is the truth, so loading a species replaces its *curated* assertions in one transaction. An `origin` column (`curated` or `ingested`) keeps WCVP's rows from being touched.

---

## 7. Fit with the architecture

- It's the middle of the pipeline: Stages 4, 5, 7, 8 and 11 write into it, and Stage 6 reads from it.
- `published_assertion` is the publishing gate. Unverified leads can't reach the website, because the export never sees them.
- Build-time only, as before (ADR-001).

---

## 8. Implementation approach

1. **Migration `0002_evidence_model.sql`:** extend `source`; create `taxon`, `taxon_name`, `topic`, `assertion`, `citation`, the five detail tables, `place`, `illustration` and `coverage`; add the deferred trigger and the two views; insert the starting topics.
2. **Models:** `curate/models.py` (Pydantic) and `curate/dates.py` (EDTF to year bounds).
3. **Loader:** `curate/load.py`, with `make validate` and `make curate`.
4. **Editor help:** generate a JSON Schema from the models, so VS Code can autocomplete and check the YAML.
5. **Stage 2 loader change:** switch `ref.wgsrpd_l3` from delete-and-insert to insert-or-update, because distributions now point at its rows.
6. **Fixtures:** three fictional plants (rich, thin, unresearched), kept under `tests/`, never in `data/curated/`.

**Not in this stage:** real species, WCVP import, occurrences, overlaps, any website work.

---

## 9. Expected files

```
db/migrations/0002_evidence_model.sql
pipeline/src/flora_pipeline/curate/{__init__,models,dates,load}.py
pipeline/src/flora_pipeline/ingest/reference.py      (WGSRPD upsert)
pipeline/tests/fixtures/{bibliography,rich,thin,unresearched}.yaml
pipeline/tests/{test_dates,test_curated_models,test_evidence_db}.py
data/curated/species.schema.json                     (generated)
Makefile                                             (+ validate, curate)
```

---

## 10. Testing and acceptance criteria

| # | Criterion | Check |
|---|---|---|
| 1 | Migrates from empty **and** from your current Stage 2 database, keeping its data | Both paths; layer counts unchanged |
| 2 | An assertion without a citation is rejected | Commit fails |
| 3 | Deleting the last citation is rejected | Commit fails |
| 4 | Missing evidence class, or `inferred` without a method, is rejected | Constraint error |
| 5 | Native **and** extinct can both be recorded | Fixture distribution |
| 6 | A plant with no ecology or history is valid | The thin fixture loads |
| 7 | "Undocumented" and "not yet researched" differ | `knowledge_state` on two fixtures |
| 8 | "Nothing found" requires a date and places searched | Constraint error without them |
| 9 | "Nothing found" alongside an assertion fails validation | `make validate` names the topic |
| 10 | Unverified assertions never appear in `published_assertion` | View test |
| 11 | Every date form in §5.4 gives the right bounds; nonsense is refused | Unit tests |
| 12 | A misspelled field gives an error naming the file and field | Unit test |
| 13 | Loading twice gives identical results and leaves `ingested` rows alone | Counts before and after |

Database tests roll back, so fictional plants never stay in your database.

---

## 11. Questions to test your understanding

1. Why can't "every assertion needs a citation" be a plain `CHECK` constraint?
2. A coffee legend is `uncertain` and `verified`. What does each word tell you?
3. Why is it safer for "not yet researched" to be the result of *no row*, rather than a status someone must set?
4. What would go wrong if `1690~` were stored only as the number 1690?
5. Why have PostgreSQL enforce rules that Pydantic already checks?

---

## 12. Lessons learned

**Differences from the plan above**
- **No `verification` column.** `verified_on` alone says whether and when we checked. Two fields that must agree can drift apart.
- **No `place` table.** An event carries its own place name, point and `precision_km`.
- **Details are checked too.** The deferred trigger also requires the matching detail row, and a composite foreign key stops event details being attached to a claim.
- **At least one citation must *support* the statement.** A contradicting citation alone isn't enough.

**Lessons**
- **Deferred checks don't run at a savepoint.** Inside a larger transaction they wait for the outer `COMMIT`. `SET CONSTRAINTS ALL IMMEDIATE` runs them on demand. The loader uses it so an error names the species, and the tests use it so they can roll back.
- **YAML guesses types.** Unquoted `no` becomes false and unquoted `1690` becomes a number. The models refuse both and say to add quotes.
- **A topic list lives in two places** (Python, for offline validation and editor help, and the `topic` table). A test fails if they differ.
- **`TRUNCATE` skips row triggers,** so it could remove citations unnoticed. Don't use it on evidence tables.
