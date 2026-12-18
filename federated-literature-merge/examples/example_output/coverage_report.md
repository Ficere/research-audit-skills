# Coverage report — SYNTH-FEDERATED-001

- database scope: ['crossref', 'europepmc', 'openalex', 'pubmed', 'semantic_scholar']
- available (records parsed): ['crossref', 'europepmc', 'existing_state', 'openalex', 'pubmed']
- missing / failed: ['semantic_scholar']

| db | records | clusters | single-db only | title | abstract | doi |
|---|---|---|---|---|---|---|
| crossref | 6 | 6 | 4 | 6 | 3 | 6 |
| europepmc | 2 | 2 | 0 | 2 | 2 | 2 |
| existing_state | 2 | 2 | 1 | 2 | 1 | 2 |
| openalex | 2 | 2 | 1 | 2 | 1 | 2 |
| pubmed | 2 | 2 | 0 | 2 | 2 | 2 |

## Overlap matrix (shared unique works)

| | crossref | europepmc | existing_state | openalex | pubmed |
|---|---|---|---|---|---|
| crossref | 6 | 1 | 1 | 1 | 1 |
| europepmc | 1 | 2 | 1 | 0 | 2 |
| existing_state | 1 | 1 | 2 | 0 | 1 |
| openalex | 1 | 0 | 0 | 2 | 0 |
| pubmed | 1 | 2 | 1 | 0 | 2 |

## Field coverage after merge

| field | clusters with field | % | provided by |
|---|---|---|---|
| title | 9 | 100.0% | {'europepmc': 1, 'crossref': 6, 'existing_state': 1, 'openalex': 1} |
| authors | 9 | 100.0% | {'europepmc': 1, 'crossref': 6, 'existing_state': 1, 'openalex': 1} |
| journal | 6 | 66.7% | {'europepmc': 1, 'crossref': 3, 'existing_state': 1, 'openalex': 1} |
| year | 9 | 100.0% | {'europepmc': 1, 'crossref': 6, 'existing_state': 1, 'openalex': 1} |
| volume | 3 | 33.3% | {'pubmed': 1, 'openalex': 1, 'crossref': 1} |
| issue | 3 | 33.3% | {'pubmed': 1, 'openalex': 1, 'crossref': 1} |
| pages | 3 | 33.3% | {'pubmed': 1, 'openalex': 1, 'crossref': 1} |
| type | 9 | 100.0% | {'europepmc': 1, 'crossref': 6, 'existing_state': 1, 'openalex': 1} |
| abstract | 5 | 55.6% | {'europepmc': 1, 'crossref': 3, 'openalex': 1} |
| url | 9 | 100.0% | {'europepmc': 1, 'crossref': 6, 'existing_state': 1, 'openalex': 1} |
| doi | 9 | 100.0% | {'europepmc': 1, 'crossref': 6, 'existing_state': 1, 'openalex': 1} |
| pmid | 2 | 22.2% | {'europepmc': 2} |
| pmcid | 0 | 0.0% | {} |
| arxiv | 0 | 0.0% | {} |
| openalex_id | 2 | 22.2% | {'openalex': 2} |
| s2_id | 0 | 0.0% | {} |
| license | 0 | 0.0% | {} |
| publisher | 0 | 0.0% | {} |

## Single-database-only works (6)

- M002 [crossref] Deep learning for protein folding (2022) doi=10.1000/f6
- M004 [existing_state] Exercise adherence in older adults: a cohort study (2018) doi=10.1000/z9
- M005 [openalex] Exercise intensity and blood pressure response: a dose-response study (2019) doi=10.1000/e5
- M006 [crossref] Machine learning for early cancer detection (2022) doi=10.1000/g7
- M007 [crossref] Machine learning for early cancer detection: a review (2022) doi=10.1000/h8
- M009 [crossref] Walking programmes for older adults: a pilot study (2020) doi=10.1000/d4

## Failed / empty sources (1)

- semantic_scholar_response.json [semantic_scholar] status=error error=Too Many Requests

## Retained reference graph coverage

- references supplied: 3; matched: 2 (66.7%); method: DOI exact match or title similarity >= 0.85 against merged records

| missed reference | year | best candidate | similarity |
|---|---|---|---|
| Exercise for hypertension: a missed key trial | 2017 | M008: Supervised exercise and blood pressure in older adults: a randomised trial | 0.399 |

## Limitations

- Coverage is computed only over the supplied responses/import files; there is no live remote search and no claim of complete global coverage.
- A missing field means none of the supplied sources provided it; it does not mean the work lacks it.
- Citation counts are per-source snapshots and not comparable across databases (kept in cited_by per record).
- Database failure/limit responses are reported under failed_sources/missing_dbs instead of being silently dropped.
