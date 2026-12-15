# Flora Atlas — Questions People Might Ask

For anyone curious about the project: visitors, reviewers, interviewers. Updated at the end of every stage. "ADR" numbers refer to the project's decision log, which isn't published.

## The idea

**Why ecoregions and not countries?**
Plants don't follow borders. *Welwitschia* has one desert range that happens to cross Angola and Namibia. (ADR-002, ADR-010)

**Then why does the data use country-like units?**
Botanists record ranges in "botanical countries" (WGSRPD), and Kew's global checklist uses them. We record in those units and express the result as natural regions.

**Why only three plants?**
Each tests a different case: famous and well documented (coffee), geographically striking (*Welwitschia*), extinct in the wild (*Lysimachia*). Adding one takes a line in `plants.yaml`; researching one takes longer.

## Trusting the content

**How do I know a statement is true?**
Each one names its source and where in it to look. The database refuses statements without one. That shows where a claim comes from, not that the source is right.

**Who checked the claims?**
So far Claude (AI) read the cited passages and wrote them. They haven't had an independent human review yet, and every plant page says so. For some papers only the abstract was open to read; the citation then says "Abstract".

**What do documented, inferred and uncertain mean?**
A source says it directly; we or the source worked it out, with the method stated; or sources conflict.

**What if nothing is known?**
"Nobody has looked yet" and "we looked and found nothing" are stored differently, and neither means "no". (ADR-003)

**What if you searched and still found nothing?**
The page says so and names the sources. For *Lysimachia minoricensis* we looked for how its seeds spread; four sources describe the plant, and none says.

**Why not just cite whatever a search finds?**
Search summaries make mistakes. One said *Lysimachia* makes 466 seeds where the paper's abstract says 46.6. We only use sources we opened.

**Why not use GBIF sightings as the range?**
A sighting may be a garden or a farm. Most coffee records are outside its native range. (ADR-009)

## Geography

**Why does the atlas separate "candidate" and "home" ecoregions?**
Overlaying *Welwitschia*'s recorded range says it mostly lives in wet woodland, because the record covers all of Angola. Of 29 published sites, none is there. Calculation gives candidates; research picks homes. (ADR-016)

**Is coffee native to Yemen?**
Sources disagree. One genomic study describes a native population; another paper says it was brought from Ethiopia; Kew doesn't list it. We record it as uncertain.

**How are areas measured?**
In an equal-area projection (EPSG:6933). Web Mercator would make the northern taiga almost five times too big. (ADR-007)

**What was the strangest bug?**
Magadan, in Russia, measured 8.5 million km² instead of 1.2. Its outline passed the 180° line by about a metre, and the projection wrapped it around the world.

**Why do some maps show country borders and others don't?**
If research tells us which natural regions a plant lives in, those lead and borders are off. If not, we show the area it was recorded in, with faint dashed borders so you can tell where it is. A switch turns borders on or off for any plant. Dotted lines are disputed.

**Why is it a globe?**
Flat web maps stretch land near the poles. A globe doesn't.

## Engineering

**How does the map work without a map server?**
All the shapes sit in one 15 MB file. The browser asks for only the small pieces it needs (PMTiles and HTTP range requests). Every plant shares that file, and its page just says which regions to colour.

**Why a database if the site is static?**
PostGIS does the heavy spatial work once, at build time. Visitors only download finished files, so hosting is cheap and simple. (ADR-001)

**Will it scale to hundreds of plants?**
The slow step cuts all 369 units by all 847 ecoregions once, in about a minute. Each plant is then a quick sum. Research is the real bottleneck.

**How much storage does each plant need?**
About 0.2 to 0.35 MB on the website, nearly all of it the illustration. The map file (15 MB) is shared, so it doesn't grow. A free Cloudflare Pages site holds 20,000 files, and a plant uses six or seven, so roughly 2,800 plants would fit.

## Design

**Why does it look like a herbarium sheet?**
Botanists have labelled pressed plants this way for centuries: name, family, who named it, where it's from. The atlas holds the same kind of information.

**Why does each evidence label have a shape as well as a colour?**
Some people can't tell the colours apart. A filled square means documented, an empty one inferred, a dashed one uncertain, and the word is always next to it.

**Where do the illustrations come from?**
Wikimedia Commons: two public-domain plates from the 1800s and one Creative Commons photo. Each was looked at to check it shows the right plant. We found no old plate of *Lysimachia minoricensis*, so its photo comes from a botanical garden, and the caption says that.

**Does the site track visitors?**
No. Fonts, map and search all come from the site itself, so no other company sees your visit.

**Can someone else reproduce it?**
Yes. Datasets are pinned by checksum, and GitHub rebuilds everything from scratch and runs the tests on every push. If Kew replaces its file, the build stops until the new version is reviewed.

**How was AI used?**
Claude wrote the code and drafted the content under the author's direction, stage by stage, with every significant decision written down.
