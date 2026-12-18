# Provenance — SYNTH-FEDERATED-001

Every merged record lists its member records (database, file, JSON pointer, query) and which source
supplied each chosen field. Field values never change without a field_sources entry.

| cluster | title | sources | merge type | members (db / file / pointer) |
|---|---|---|---|---|
| M001 | Community walking groups and hypertension control in primary care | europepmc, pubmed | identifier | europepmc / europepmc_response.json / $.resultList.result[1]; pubmed / pubmed_response.json / $.result['33333333'] |
| M002 | Deep learning for protein folding | crossref | single | crossref / crossref_response.json / $.message.items[3] |
| M003 | Effects of aerobic training on systolic blood pressure: a meta-analysis | crossref, openalex | identifier | crossref / crossref_response.json / $.message.items[1]; openalex / openalex_response.json / $.results[0] |
| M004 | Exercise adherence in older adults: a cohort study | existing_state | single | existing_state / existing_import_state.json / $.existing_records[1] |
| M005 | Exercise intensity and blood pressure response: a dose-response study | openalex | single | openalex / openalex_response.json / $.results[1] |
| M006 | Machine learning for early cancer detection | crossref | single | crossref / crossref_response.json / $.message.items[4] |
| M007 | Machine learning for early cancer detection: a review | crossref | single | crossref / crossref_response.json / $.message.items[5] |
| M008 | Supervised exercise and blood pressure in older adults: a randomised trial | crossref, europepmc, existing_state, pubmed | identifier | crossref / crossref_response.json / $.message.items[0]; europepmc / europepmc_response.json / $.resultList.result[0]; pubmed / pubmed_response.json / $.result['11111111']; existing_state / existing_import_state.json / $.existing_records[0] |
| M009 | Walking programmes for older adults: a pilot study | crossref | single | crossref / crossref_response.json / $.message.items[2] |

## Field-level sources (first 40 multi-source records)

- **M001**: doi<-europepmc, pmid<-europepmc, title<-europepmc, authors<-europepmc, journal<-europepmc, volume<-pubmed, issue<-pubmed, pages<-pubmed, url<-europepmc, year<-europepmc, date<-pubmed, type<-europepmc, abstract<-europepmc
- **M002**: doi<-crossref, title<-crossref, authors<-crossref, url<-crossref, year<-crossref, date<-crossref, type<-crossref, abstract<-crossref
- **M003**: doi<-crossref, openalex_id<-openalex, title<-crossref, authors<-crossref, journal<-crossref, volume<-openalex, issue<-openalex, pages<-openalex, url<-crossref, year<-crossref, date<-crossref, type<-crossref
- **M004**: doi<-existing_state, title<-existing_state, authors<-existing_state, journal<-existing_state, url<-existing_state, year<-existing_state, type<-existing_state
- **M005**: doi<-openalex, openalex_id<-openalex, title<-openalex, authors<-openalex, journal<-openalex, url<-openalex, year<-openalex, type<-openalex, abstract<-openalex
- **M006**: doi<-crossref, title<-crossref, authors<-crossref, url<-crossref, year<-crossref, date<-crossref, type<-crossref
- **M007**: doi<-crossref, title<-crossref, authors<-crossref, url<-crossref, year<-crossref, date<-crossref, type<-crossref
- **M008**: doi<-crossref, pmid<-europepmc, title<-crossref, authors<-crossref, journal<-crossref, volume<-crossref, issue<-crossref, pages<-crossref, url<-crossref, year<-crossref, date<-crossref, type<-crossref, abstract<-crossref
- **M009**: doi<-crossref, title<-crossref, authors<-crossref, journal<-crossref, url<-crossref, year<-crossref, date<-crossref, type<-crossref, abstract<-crossref

## Merge reasons

- M001 europepmc:00008 vs pubmed:00014: identifier pmid=33333333 (pmid match)
- M003 crossref:00002 vs openalex:00011: identifier doi=10.1000/b2 (doi match)
- M008 crossref:00001 vs europepmc:00007: identifier doi=10.1000/a1 (doi match)
- M008 crossref:00001 vs existing_state:00009: identifier doi=10.1000/a1 (doi match)
- M008 crossref:00001 vs pubmed:00013: identifier doi=10.1000/a1 (doi match)
