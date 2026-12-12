# Flora Atlas — Implementation Log

Chronological record of what was built, problems encountered, and how they were resolved. One entry per stage (or session within a stage).

Template:

```
## YYYY-MM-DD — Stage N: <title>
**Goal:**
**Done:**
**Files:**
**Problems & resolutions:**
**Verification:** (how acceptance criteria were checked, with results)
**Lessons:** (also copied into LEARNING_GUIDE.md §7)
**Next:**
```

---

## 2026-12-11 — Stage 0: Project initialization (planning only)

**Goal:** Assess the environment, propose architecture, data sources, species, and a staged roadmap. No application code.

**Done:**
- Inspected repository: empty directory, not a git repository, no configuration.
- Inspected toolchain: Node 25.6, pnpm 11.2, Python 3.12.7, uv 0.10, Docker 29.9, git 2.53 present; `psql`, GDAL CLI, tippecanoe absent (PostGIS will run in Docker; GDAL comes bundled with Python wheels; tippecanoe via Homebrew or Docker in Stage 6).
- Wrote planning documents: `PROJECT_PLAN.md`, `ARCHITECTURE.md`, `DATA_SOURCES.md`, `LEARNING_GUIDE.md`, `DECISIONS.md`, this log.

**Files:** `docs/*.md`

**Problems & resolutions:**
- *Tension:* WGSRPD units (the standard for plant ranges) are partly political. Resolved in ADR-002 by separating *recording* (WGSRPD) from *expression* (ecoregions/biomes).
- *Risk:* source licences were evaluated from working knowledge; each is flagged for re-verification at ingestion time.

**Verification:** Documents only; awaiting your review of open questions in `PROJECT_PLAN.md §8`.

**Next:** On approval, prepare Stage 1 (scaffold & reproducible environment).

## 2026-12-11 — Stage 0: Planning decisions

**Goal:** Record your answers to the open planning questions.

**Done:**
- Timeline set as loose (side project). Astro accepted. WorldClim chosen (ADR-012). Cloudflare Pages + Web Analytics chosen; server deferred, with criteria for a future host (ADR-011).
- Localized species changed from *Lysimachia minoricensis* to a Pacific Northwest endemic: *Campanula piperi* proposed, *Kalmiopsis leachiana* as alternative.
- New proposed ADR-013 (specimen-based EOO/AOO for narrow endemics); ADR-009 clarified so it stays compatible.
- Added CPNWH and NatureServe to data sources.
- `git init -b main` with a minimal `.gitignore`. Nothing committed yet.

**Problems & resolutions:** The PNW species revealed that WGSRPD units can be whole US states. Resolved by proposing ADR-013.

**Next:** Confirm the species, ADR-013 and GitHub repo settings, then prepare Stage 1.

## 2026-12-12 — Stage 0: Species reverted; raster permission requested

**Done:**
- Reverted the localized species to *Lysimachia minoricensis*, at your request. ADR-013 is deferred, and the Pacific Northwest data sources (CPNWH, NatureServe) are postponed.
- ADR-012 updated: you want WorldClim rasters shown on the map. A permission email to the WorldClim authors was drafted for you to send. Summaries only until they reply.

**Next:** Create the GitHub repo (needs public/private and a name), then prepare Stage 1.
