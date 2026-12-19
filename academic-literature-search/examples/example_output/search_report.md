# Literature search report — SYNTH-SEARCH-001

**Research question**: Does supervised exercise reduce blood pressure in older adults, and what is the dose-response?

**Status**: partial (degraded: some result files failed; see limitations.md) | included candidates: **8** | maybe: 4 | unique screened: 14

## Scope & constraints

- year window: 2015–2025; max results: 20; language: None
- databases/sources seen: crossref, europepmc, openalex, pubmed

## Strategy

- concepts: **exercise** (16 terms); **blood pressure** (10 terms); **older adults** (13 terms); **dose-response** (12 terms)
- planned queries: 15; rounds: 4; execution mode: stored_results
- queries with attached results: 5

## PRISMA-like flow

| stage | count |
|---|---|
| records identified | 17 |
| unique after dedup | 14 |
| screened | 14 |
| included | 8 |
| maybe (not returned as candidates) | 4 |
| excluded | 2 |

## Top candidates

| # | score | year | title | venue | DOI | matched concepts |
|---|---|---|---|---|---|---|
| 1 | 83.7 | 2022 | Dose-response relationship between exercise intensity and blood pressure in older adults | Journal of Hypertension | 10.1000/a16 | exercise, blood pressure, older adults, dose-response |
| 2 | 78.0 | 2023 | Supervised exercise training and blood pressure in older adults — a randomised trial | Journal of Aging and Health | 10.1000/a1 | exercise, blood pressure, older adults |
| 3 | 78.0 | 2022 | Blood pressure response to exercise training in older adults | Hypertension | 10.1000/a11 | exercise, blood pressure, older adults |
| 4 | 78.0 | 2021 | Aerobic training lowers systolic blood pressure in older people: a meta-analysis | Sports Medicine | 10.1000/a3 | exercise, blood pressure, older adults |
| 5 | 75.0 | 2020 | Walking programmes for blood pressure control in seniors | BMC Geriatrics | 10.1000/a4 | exercise, blood pressure, older adults |
| 6 | 75.0 | 2019 | Physical activity and hypertension in the elderly: a cohort study | Family Practice | 10.1000/a2 | exercise, blood pressure, older adults |
| 7 | 70.0 | - | Supervised exercise and blood pressure in older adults | - | 10.1000/a13 | exercise, blood pressure, older adults |
| 8 | 64.7 | 2020 | Resistance training and blood pressure in adults aged 60 years and older. | J Aging Phys Act | 10.1000/a12 | exercise, blood pressure, older adults |

## Why each top candidate was included

- **1. Dose-response relationship between exercise intensity and blood pressure in older adults** — matches 4/4 concepts: exercise (abstract_phrase), blood pressure (title_phrase), older adults (title_phrase), dose-response (title_phrase); score=83.7 [concept=0.90, title=0.75, type=1.0, meta=1.00, recency=1.0, corroboration=0.00]
- **2. Supervised exercise training and blood pressure in older adults — a randomised trial** — matches 3/4 concepts: exercise (title_phrase), blood pressure (title_phrase), older adults (title_phrase); missing: dose-response; score=78.0 [concept=0.75, title=0.75, type=1.0, meta=1.00, recency=1.0, corroboration=0.50]
- **3. Blood pressure response to exercise training in older adults** — matches 3/4 concepts: exercise (title_phrase), blood pressure (title_phrase), older adults (title_phrase); missing: dose-response; score=78.0 [concept=0.75, title=0.75, type=1.0, meta=1.00, recency=1.0, corroboration=0.50]
- **4. Aerobic training lowers systolic blood pressure in older people: a meta-analysis** — matches 3/4 concepts: exercise (title_phrase), blood pressure (title_phrase), older adults (title_phrase); missing: dose-response; score=78.0 [concept=0.75, title=0.75, type=1.0, meta=1.00, recency=1.0, corroboration=0.50]
- **5. Walking programmes for blood pressure control in seniors** — matches 3/4 concepts: exercise (title_phrase), blood pressure (title_phrase), older adults (title_phrase); missing: dose-response; score=75.0 [concept=0.75, title=0.75, type=1.0, meta=1.00, recency=1.0, corroboration=0.00]
- **6. Physical activity and hypertension in the elderly: a cohort study** — matches 3/4 concepts: exercise (title_phrase), blood pressure (abstract_phrase), older adults (abstract_phrase); missing: dose-response; score=75.0 [concept=0.75, title=0.75, type=1.0, meta=1.00, recency=1.0, corroboration=0.00]
- **7. Supervised exercise and blood pressure in older adults** — matches 3/4 concepts: exercise (title_phrase), blood pressure (title_phrase), older adults (title_phrase); missing: dose-response; score=70.0 [concept=0.75, title=0.75, type=1.0, meta=0.67, recency=0.5, corroboration=0.00]
- **8. Resistance training and blood pressure in adults aged 60 years and older.** — matches 3/4 concepts: exercise (abstract_phrase), blood pressure (title_phrase), older adults (title_tokens); missing: dose-response; score=64.7 [concept=0.65, title=0.50, type=1.0, meta=1.00, recency=1.0, corroboration=0.00]

## Coverage & gaps

| concept | included hits | % of included |
|---|---|---|
| exercise | 8 | 100.0% |
| blood pressure | 8 | 100.0% |
| older adults | 8 | 100.0% |
| dose-response | 1 | 12.5% |

- gaps: 1: dose-response (only 12.5% of included candidates match this concept)
- metadata gaps: doi 100.0%, authors 100.0%, year 87.5%, venue 87.5%, abstract 87.5%, url 100.0%
- seed/known-paper recall: 3/4 included (maybe 0, missed 1; recall=0.75)
- failed result files: 1 — semantic_scholar_results.json

## Query effectiveness

| query | unique | included | precision proxy |
|---|---|---|---|
| supervised exercise blood pressure older adults | 6 | 3 | 0.5 |
| exercise training[Title/Abstract] AND blood pressure[Title/Abstract] AND aged 60 | 4 | 3 | 0.75 |
| exercise blood pressure older adults | 4 | 2 | 0.5 |
| (exercise OR physical activity) AND (blood pressure OR hypertension) AND (older adults OR elderly) | 2 | 2 | 1.0 |
| exercise training blood pressure older adults dose-response | 1 | 1 | 1.0 |

## Next-round suggestions (2)

- only 12.5% of included candidates match this concept → `"dose-response" AND "supervised exercise" AND "blood pressure" AND "older adults"`
- seed/known paper not retrieved → `"Exercise and hypertension in older adults: the EXER-HTN trial"`

## How to verify

1. `candidates.json` / `ranked.json`: each candidate has `relevance.matched_concepts`, `missing_concepts`, `score`, `reason` and `provenance_all` (source/query/pointer).
2. `evidence_log.json`: every query with per-query unique/included counts, and the stored result files it came from.
3. `coverage_audit.json`: concept coverage, query effectiveness, source coverage, metadata gaps, seed recall, gaps, next-round suggestions.
4. `screening_decisions.json`: include/maybe/exclude for every unique candidate; `dedupe_report.json`: duplicate clusters and thresholds.
5. Re-run `search_collect.py` (without --fetch) + `rank.py` + `audit.py` + `assemble.py` on the same inputs to get byte-identical outputs.

## Limits

- Coverage is measured only against the candidates actually retrieved/ingested; it is not a global recall estimate.
- Precision proxy = included/unique per query, not a human relevance judgement.
- Seed recall is computed only if known/seed papers were supplied in /input; otherwise it is null.
- Scores use lexical concept matching; semantic equivalents outside the term list are missed unless added to concepts/overrides.
- No live remote coverage claim; stored results or runtime-authorized retrieval only.
- This report covers only the records retrieved from the supplied/saved result files; no fabricated papers, no live-coverage claim.
