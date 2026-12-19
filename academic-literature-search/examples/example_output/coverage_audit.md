# Coverage audit — SYNTH-SEARCH-001

**Question**: Does supervised exercise reduce blood pressure in older adults, and what is the dose-response?

- identified records: 17 -> unique: 14 -> included: 8 / maybe: 4 / excluded: 2 (returned: 8)

## Concept coverage

| concept | records hit | included hits | % of included |
|---|---|---|---|
| exercise | 9 | 8 | 100.0% |
| blood pressure | 11 | 8 | 100.0% |
| older adults | 11 | 8 | 100.0% |
| dose-response | 1 | 1 | 12.5% |

## Gaps (1)

- **dose-response**: only 12.5% of included candidates match this concept (any records: 1, included: 1)

## Query effectiveness

| query | dbs | records | unique | included | precision proxy |
|---|---|---|---|---|---|
| supervised exercise blood pressure older adults | europepmc, openalex | 6 | 6 | 3 | 0.5 |
| exercise training[Title/Abstract] AND blood pressure[Title/Abstract] AND aged 60 | openalex, pubmed | 4 | 4 | 3 | 0.75 |
| exercise blood pressure older adults | crossref | 4 | 4 | 2 | 0.5 |
| (exercise OR physical activity) AND (blood pressure OR hypertension) AND (older adults OR elderly) | europepmc | 2 | 2 | 2 | 1.0 |
| exercise training blood pressure older adults dose-response | openalex | 1 | 1 | 1 | 1.0 |

## Source coverage

| database | unique | included | include rate | single-db only |
|---|---|---|---|---|
| crossref | 4 | 2 | 0.5 | 4 |
| europepmc | 2 | 2 | 1.0 | 1 |
| openalex | 7 | 4 | 0.571 | 4 |
| pubmed | 4 | 3 | 0.75 | 2 |

## Metadata gaps (included candidates)

| field | present % | missing |
|---|---|---|
| doi | 100.0% | 0 |
| authors | 100.0% | 0 |
| year | 87.5% | 1 |
| venue | 87.5% | 1 |
| abstract | 87.5% | 1 |
| url | 100.0% | 0 |

## Year distribution (included)

0: 1, 2019: 1, 2020: 2, 2021: 1, 2022: 2, 2023: 1

## Seed / known-paper recall: 3/4 included (+0 maybe, 1 missed; recall=0.75)

| seed | status | matched / best candidate | similarity |
|---|---|---|---|
| Supervised exercise training and blood pressure in older adults: a randomized trial | included | 2: Supervised exercise training and blood pressure in older adults — a randomised t | 1.0 |
| Aerobic training lowers systolic blood pressure in older people: a meta-analysis | included | 4: Aerobic training lowers systolic blood pressure in older people: a meta-analysis | 1.0 |
| Blood pressure response to exercise training in older adults | included | 3: Blood pressure response to exercise training in older adults | 1.0 |
| Exercise and hypertension in older adults: the EXER-HTN trial | missed | 7: Supervised exercise and blood pressure in older adults | 0.54 |

## Next-round suggestions (2)

- only 12.5% of included candidates match this concept → `"dose-response" AND "supervised exercise" AND "blood pressure" AND "older adults"` (terms: dose-response, dose response, exercise dose, dose-response relationship)
- seed/known paper not retrieved → `"Exercise and hypertension in older adults: the EXER-HTN trial"`

## Planned round-1 queries without an attached stored query (may be unexecuted)

- [crossref] ("supervised exercise" OR "supervised-exercise" OR "supervised exercises") AND ("blood pressure" OR "blood-pressure" OR "blood pressures") AND ("older adults" O
- [europepmc] ("supervised exercise" OR "supervised-exercise" OR "supervised exercises") AND ("blood pressure" OR "blood-pressure" OR "blood pressures") AND ("older adults" O
- [openalex] ("supervised exercise" OR "supervised-exercise" OR "supervised exercises") AND ("blood pressure" OR "blood-pressure" OR "blood pressures") AND ("older adults" O
- [pubmed] ("supervised exercise"[Title/Abstract] OR "supervised-exercise"[Title/Abstract] OR "supervised exercises"[Title/Abstract]) AND ("blood pressure"[Title/Abstract]
- [semantic_scholar] ("supervised exercise" OR "supervised-exercise" OR "supervised exercises") AND ("blood pressure" OR "blood-pressure" OR "blood pressures") AND ("older adults" O

## Failed / unusable result files

- semantic_scholar_results.json [semantic_scholar]: error Too Many Requests

## Limitations

- Coverage is measured only against the candidates actually retrieved/ingested; it is not a global recall estimate.
- Precision proxy = included/unique per query, not a human relevance judgement.
- Seed recall is computed only if known/seed papers were supplied in /input; otherwise it is null.
- Scores use lexical concept matching; semantic equivalents outside the term list are missed unless added to concepts/overrides.
- No live remote coverage claim; stored results or runtime-authorized retrieval only.
