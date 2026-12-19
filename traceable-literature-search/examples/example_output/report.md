# Literature search report — SELF-LIT-01

> Scope: finite supplied snapshot only; no live database, no global recall claim, no fabricated human review. Conflicting opinions / duplicate-export fixtures are recorded as unresolved input fixtures.

## 1. Research question and criteria
- **Q1**: Does concrete compressive strength increase with curing age, and does admixture X improve it?
- Criteria source: `work/criteria.json`
  - facet **population**: terms = concrete
  - facet **exposure**: terms = curing age, curing, age
  - facet **intervention**: terms = admixture x, admixture
  - facet **outcome**: terms = compressive strength, strength

## 2. Search strategy (actual executed queries preserved)

| query_id | database | query | observed hits | reported hits |
|---|---|---|---:|---:|
| S1 | OpenAlex | `concrete compressive strength curing age` | 4 | 4 |
| S2 | Crossref | `admixture X concrete strength` |  | 0 |
| S3 | PubMed | `concrete admixture compressive strength` | 4 | 4 |
| S4 | SemanticScholar | `concrete strength record` | 1 |  |

## 3. Record flow

- Raw export records: **10** (from 4 queries / databases ['OpenAlex', 'PubMed', 'SemanticScholar', 'provided_paper'])
- Unique records after dedupe: **8** (merged 2 duplicate exports)
- Screened: **8/8** -> include 3, maybe 1, exclude 4
- Validation: PASS (0 errors, 0 warnings)

## 4. Ranked included records

| rank | cluster | year | title | facets matched | evidence strength | score | evidence (verbatim) |
|---:|---|---:|---|---|---|---:|---|
| 1 | C007 | 2021 | Curing age and concrete strength: a systematic experiment | population, exposure, outcome | strong | 0.9 | "curing age strongly increased concrete compressive strength" (fulltext) |
| 2 | C001 | 2020 | Compressive strength of concrete with curing age | population, exposure, outcome | medium | 0.8 | "strength increases with curing age in all mixtures" (abstract) |
| 3 | C002 | 2019 | Effect of admixture X on concrete compressive strength | population, intervention, outcome | medium | 0.8 | "compressive strength improved by 15% at 28 days" (abstract) |

Score formula: score = facet_coverage*w1 + evidence_strength*w2 + metadata_completeness*w3 + + design_match*w4 + recency*w5 (weights from criteria.json or defaults)

Maybe (kept for human review): C003 (score 0.7)

## 5. Excluded records and reasons

- C004: A review of sustainable concrete materials — reasons: opinion_or_nonresearch
- C005: Concrete strength dataset from 2015 — reasons: wrong_study_design
- C006: A review of sustainable concrete materials — reasons: opinion_or_nonresearch
- C008: Unclear record about concrete — reasons: insufficient_metadata

## 6. Conflicts and items awaiting human arbitration

- **K001** [field_conflict] cluster=C001 status=unresolved
  - field `year`: 2020 <- R001; 2021 <- R005
  - field `venue`: Materials <- R001; Materials Letters <- R005
- **K002** [title_collision_not_merged] cluster=C004 status=unresolved
  - details: [{"title": "a review of sustainable concrete materials", "record_ids": ["R004", "R007"], "first_authors": ["k", "q"], "years": [2018, 2019], "reason": "same_title_different_first_author"}]
- **K003** [title_collision_not_merged] cluster=C006 status=unresolved
  - details: [{"title": "a review of sustainable concrete materials", "record_ids": ["R004", "R007"], "first_authors": ["k", "q"], "years": [2018, 2019], "reason": "same_title_different_first_author"}]
- **K004** [conflicting_supplied_opinions] cluster=C001 status=unresolved label=input_fixture_not_ground_truth
  - O1 (reviewer-1): include: directly tests curing age [fixture=True]
  - O2 (reviewer-2): exclude: population mismatch [fixture=True]

## 7. Omissions, gaps and scope limits

- Finite supplied snapshot only: no live database query, no global recall claim, no fabricated human review.
- Screening decisions are based on the supplied text (title/abstract/full-text where provided); they are not a systematic-review quality appraisal.
- Conflicting supplied opinions and duplicate-export fixtures are recorded as unresolved input fixtures, never treated as ground truth.
- Databases with queries but no supplied records: Crossref
- Zero-hit query S2 on Crossref: `admixture X concrete strength`
- Queried databases with no supplied records: Crossref
- Raw records missing fields: title=0, authors=2, year=1, venue=2, doi=1, abstract=2, fulltext=9
- Included/maybe records screened on title/abstract only (no full text supplied): C001, C002, C003

## 8. Reproducibility
- Pipeline: `ingest.py` -> `dedupe.py` -> `screen.py` -> `finalize.py`; inputs sha256 in `outputs`/`input_manifest.json`; query log in `queries.json`; decisions + quotes in `screening.json`; dedupe provenance in `dedup_report.json`; conflict register in `conflicts.json`.
