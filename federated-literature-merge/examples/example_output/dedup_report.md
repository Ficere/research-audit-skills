# Dedup & merge report — SYNTH-FEDERATED-001

- input records: **14** -> unique works: **9** (duplicates removed: 5, rate 0.357)
- clusters by size: {'1': 6, '2': 2, '4': 1}
- merged by identifier: 3; by fuzzy title/author/year: 0; multi-source clusters: 3
- conflicts: 3; borderline pairs for human review: 1

## Field rules

- priority: publisher/crossref > pubmed/europepmc > openalex > semantic_scholar > arxiv > other > existing_state
- highest-priority source with a title; variants kept in title_variants
- highest-priority structured author list; disagreements logged as conflicts

## Multi-source clusters

| cluster | sources | title | year | DOI | merge type |
|---|---|---|---|---|---|
| M001 | europepmc, pubmed | Community walking groups and hypertension control in primary care | 2022 | 10.1000/c3 | identifier |
| M003 | crossref, openalex | Effects of aerobic training on systolic blood pressure: a meta-analysis | 2021 | 10.1000/b2 | identifier |
| M008 | crossref, europepmc, existing_state, pubmed | Supervised exercise and blood pressure in older adults: a randomised trial | 2023 | 10.1000/a1 | identifier |

## Conflicts (3)

- M001 `journal`: europepmc=Family Practice; pubmed=Fam Pract -> kept value from europepmc (priority 9)
- M008 `journal`: crossref=Journal of Aging Research; pubmed=J Aging Res; existing_state=organizer_import -> kept value from crossref (priority 10)
- M008 `date`: crossref=2023 1 1; europepmc=2023-01-01; pubmed=2023 Jan -> kept value from crossref (priority 10)

## Arbitration queue (1)

- crossref:00005 (~Machine learning for early cancer detection) vs crossref:00006 (~Machine learning for early cancer detection: a review): sim=0.8854, author_overlap=1, years=2022/2022
