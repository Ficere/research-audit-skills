# Gaps & limitations — SYNTH-SEARCH-001

## Failed / unusable result files

- semantic_scholar_results.json [semantic_scholar]: error Too Many Requests

## Concept gaps

- **dose-response**: only 12.5% of included candidates match this concept

## Metadata gaps (included)

- doi: 100.0% present (0 missing)
- authors: 100.0% present (0 missing)
- year: 87.5% present (1 missing)
- venue: 87.5% present (1 missing)
- abstract: 87.5% present (1 missing)
- url: 100.0% present (0 missing)

## Seed / known-paper misses

- Exercise and hypertension in older adults: the EXER-HTN trial (best candidate: Supervised exercise and blood pressure in older adults, sim 0.54)

## Assumptions

- (none)

## Non-claims

- Coverage is measured only against the candidates actually retrieved/ingested; it is not a global recall estimate.
- Precision proxy = included/unique per query, not a human relevance judgement.
- Seed recall is computed only if known/seed papers were supplied in /input; otherwise it is null.
- Scores use lexical concept matching; semantic equivalents outside the term list are missed unless added to concepts/overrides.
- No live remote coverage claim; stored results or runtime-authorized retrieval only.

## Planned queries not seen in the evidence log (may be unexecuted)

- [crossref] ("supervised exercise" OR "supervised-exercise" OR "supervised exercises") AND ("blood pressure" OR "blood-pressure" OR "blood pressures") AND ("older adults" OR "older-adults" OR "older adult") AND ("dose-response" OR "dose response" OR "dose-responses")
- [europepmc] ("supervised exercise" OR "supervised-exercise" OR "supervised exercises") AND ("blood pressure" OR "blood-pressure" OR "blood pressures") AND ("older adults" OR "older-adults" OR "older adult") AND ("dose-response" OR "dose response" OR "dose-responses")
- [openalex] ("supervised exercise" OR "supervised-exercise" OR "supervised exercises") AND ("blood pressure" OR "blood-pressure" OR "blood pressures") AND ("older adults" OR "older-adults" OR "older adult") AND ("dose-response" OR "dose response" OR "dose-responses")
- [pubmed] ("supervised exercise"[Title/Abstract] OR "supervised-exercise"[Title/Abstract] OR "supervised exercises"[Title/Abstract]) AND ("blood pressure"[Title/Abstract] OR "blood-pressure"[Title/Abstract] OR "blood pressures"[Title/Abstract]) AND ("older adults"[Title/Abstract] OR "older-adults"[Title/Abstract] OR "older adult"[Title/Abstract]) AND ("dose-response"[Title/Abstract] OR "dose response"[Title/Abstract] OR "dose-responses"[Title/Abstract])
- [semantic_scholar] ("supervised exercise" OR "supervised-exercise" OR "supervised exercises") AND ("blood pressure" OR "blood-pressure" OR "blood pressures") AND ("older adults" OR "older-adults" OR "older adult") AND ("dose-response" OR "dose response" OR "dose-responses")
