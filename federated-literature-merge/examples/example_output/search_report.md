# Search & merge report — SYNTH-FEDERATED-001

**Research question**: Does supervised exercise reduce blood pressure in older adults?

**Status**: partial (degraded: some sources missing/failed; see limitations) | unique works: 9 | input records: 14

## Sources

| database | files | records parsed | available |
|---|---|---|---|
| crossref | 1 | 6 | yes |
| europepmc | 1 | 2 | yes |
| existing_state | 1 | 2 | yes |
| openalex | 1 | 2 | yes |
| pubmed | 1 | 2 | yes |
| semantic_scholar | 1 | 0 | no |

Failed/empty sources: 1; missing databases: ['semantic_scholar']

## De-duplication & merge

- unique works: **9** from 14 records (duplicates removed 5; rate 0.357)
- clusters by size: {'1': 6, '2': 2, '4': 1}; identifier merges 3, fuzzy merges 0, multi-source clusters 3
- field conflicts: 3 (resolutions in conflicts.json); borderline pairs awaiting human review: 1
- state: {'new': 7, 'updated': 1, 'existing_only': 1}

### Merged works

| cluster | year | title | sources | DOI | type |
|---|---|---|---|---|---|
| M001 | 2022 | Community walking groups and hypertension control in primary care | europepmc, pubmed | 10.1000/c3 | article |
| M002 | 2022 | Deep learning for protein folding | crossref | 10.1000/f6 | article |
| M003 | 2021 | Effects of aerobic training on systolic blood pressure: a meta-analysis | crossref, openalex | 10.1000/b2 | article |
| M004 | 2018 | Exercise adherence in older adults: a cohort study | existing_state | 10.1000/z9 | article |
| M005 | 2019 | Exercise intensity and blood pressure response: a dose-response study | openalex | 10.1000/e5 | article |
| M006 | 2022 | Machine learning for early cancer detection | crossref | 10.1000/g7 | article |
| M007 | 2022 | Machine learning for early cancer detection: a review | crossref | 10.1000/h8 | review |
| M008 | 2023 | Supervised exercise and blood pressure in older adults: a randomised trial | crossref, europepmc, existing_state, pubmed | 10.1000/a1 | article |
| M009 | 2020 | Walking programmes for older adults: a pilot study | crossref | 10.1000/d4 | article |

## Coverage

- overlap matrix and per-field coverage: see coverage_report.md; field coverage (merged): title=100.0%, authors=100.0%, journal=66.7%, year=100.0%, volume=33.3%, issue=33.3%, pages=33.3%, type=100.0%, abstract=55.6%, url=100.0%
- single-database-only works: 6 (listed in coverage_report.md)
- retained reference graph: 3 references, matched 2 (66.7%); 1 missed and listed

## Query record

- execution mode: stored_responses
- queries by database: {"europepmc": ["exercise AND blood pressure AND older adults"], "pubmed": ["exercise[Title/Abstract] AND blood pressure[Title/Abstract] AND aged"], "crossref": ["supervised exercise blood pressure older adults"], "openalex": ["supervised exercise blood pressure older adults"], "semantic_scholar": ["supervised exercise blood pressure older adults"]}
- per-db planned syntax: query_plan.json / search_plan.md

## How to verify

1. `merged_records.json` -> `provenance.json`: each cluster lists member file + JSON pointer + query, and field_sources for chosen values.
2. `dedup_report.json` -> rules/thresholds; borderline pairs are in `arbitration_queue.json` (never silently merged).
3. `coverage_report.json`: per-db counts, overlap matrix, field coverage, single-db-only works, failed sources, reference coverage.
4. `conflicts.json`: every field disagreement, its source values and the resolution rule applied.
5. Re-run `normalize.py` + `dedupe_merge.py` + `assemble.py` on the same /input to obtain byte-identical outputs.

## Limits

- Coverage is computed only over the supplied responses/import files; there is no live remote search and no claim of complete global coverage.
- A missing field means none of the supplied sources provided it; it does not mean the work lacks it.
- Citation counts are per-source snapshots and not comparable across databases (kept in cited_by per record).
- Database failure/limit responses are reported under failed_sources/missing_dbs instead of being silently dropped.
- No credentials are stored in this package; any live retrieval must use runtime-authorized access.
- This report was produced from the supplied /input files only; it makes no live-network or global-completeness claim.
