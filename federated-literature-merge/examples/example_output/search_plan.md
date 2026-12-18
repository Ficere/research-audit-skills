# Query plan — SYNTH-FEDERATED-001

- This file is generated **before/independently of execution**; `execution_mode`: stored_responses
- Stored responses/import state are provided: use them as the evidence of what was retrieved; the plan below records the intended per-database syntax and should be reconciled with query_log.json. Do not claim live execution you did not perform.

## Concepts

- **supervised**: supervised, superviseds
- **exercise**: exercise, exercises
- **reduce**: reduce, reduces
- **blood**: blood, bloods
- **pressure**: pressure, pressures
- **older**: older, olders
- **adults**: adults, adult

## Per-database queries

### crossref

- endpoint: https://api.crossref.org/works
- syntax: `query.bibliographic=<terms>; filter=from-pub-date,until-pub-date,type; rows=<n>; select=DOI,title,author,issued,container-title,volume,issue,page,type,abstract,publisher,URL`
- budget: 2 queries, max 50 results
- URL (round 1): `https://api.crossref.org/works?query.bibliographic=%22supervised%22+%22superviseds%22+%22exercise%22+%22exercises%22+%22reduce%22+%22reduces%22+%22blood%22+%22bloods%22+%22pressure%22+%22pressures%22+%22older%22+%22olders%22+%22adults%22+%22adult%22&rows=50&select=DOI,title,author,issued,container-title,volume,issue,page,type,abstract,publisher,URL&mailto=research@example.org`
- notes: Bibliographic search is fuzzy; use one query per concept block and combine rows; follow cursor=* for paging.

| round | purpose | query |
|---|---|---|
| 1 | core terms (AND between concepts, OR within synonyms) | `(supervised OR superviseds) AND (exercise OR exercises) AND (reduce OR reduces) AND (blood OR bloods) AND (pressure OR pressures) AND (older OR olders) AND (adults OR adult)` |
| 2 | recall: drop the most restrictive concept / add major synonyms | `"supervised" OR "superviseds" OR "exercise" OR "exercises" OR "reduce" OR "reduces" OR "blood" OR "bloods" OR "pressure" OR "pressures"` |
| 3 | precision: exact title phrase + year filter | `"supervised" "superviseds" "exercise" "exercises" "reduce"` |

### europepmc

- endpoint: https://www.ebi.ac.uk/europepmc/webservices/rest/search
- syntax: `query=(term OR synonym) AND (...) AND (FIRST_PDATE:[Y-01-01 TO Y-12-31]); format=json; pageSize=<n>; resultType=core`
- budget: 2 queries, max 50 results
- URL (round 1): `https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=%28%22supervised%22+OR+%22superviseds%22%29+AND+%28%22exercise%22+OR+%22exercises%22%29+AND+%28%22reduce%22+OR+%22reduces%22%29+AND+%28%22blood%22+OR+%22bloods%22%29+AND+%28%22pressure%22+OR+%22pressures%22%29+AND+%28%22older%22+OR+%22olders%22%29+AND+%28%22adults%22+OR+%22adult%22%29&format=json&pageSize=50&resultType=core`
- notes: Field tags: TITLE_ABS, AUTH, JOURNAL; use resultType=core to get abstracts; cursorMark for paging.

| round | purpose | query |
|---|---|---|
| 1 | core terms (AND between concepts, OR within synonyms) | `(supervised OR superviseds) AND (exercise OR exercises) AND (reduce OR reduces) AND (blood OR bloods) AND (pressure OR pressures) AND (older OR olders) AND (adults OR adult)` |
| 2 | recall: drop the most restrictive concept / add major synonyms | `"supervised" OR "superviseds" OR "exercise" OR "exercises" OR "reduce" OR "reduces" OR "blood" OR "bloods" OR "pressure" OR "pressures"` |
| 3 | precision: exact title phrase + year filter | `"supervised" "superviseds" "exercise" "exercises" "reduce"` |

### pubmed

- endpoint: https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi
- syntax: `term=("term"[Title/Abstract] OR synonym[Title/Abstract]) AND (...) AND ("Y/01/01"[Date - Publication] : "Y/12/31"[Date - Publication]); retmax=<n>; retmode=json; then esummary/efetch`
- budget: 2 queries, max 50 results
- URL (round 1): `https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?db=pubmed&term=%28%22supervised%22%5BTitle%2FAbstract%5D+OR+%22superviseds%22%5BTitle%2FAbstract%5D%29+AND+%28%22exercise%22%5BTitle%2FAbstract%5D+OR+%22exercises%22%5BTitle%2FAbstract%5D%29+AND+%28%22reduce%22%5BTitle%2FAbstract%5D+OR+%22reduces%22%5BTitle%2FAbstract%5D%29+AND+%28%22blood%22%5BTitle%2FAbstract%5D+OR+%22bloods%22%5BTitle%2FAbstract%5D%29+AND+%28%22pressure%22%5BTitle%2FAbstract%5D+OR+%22pressures%22%5BTitle%2FAbstract%5D%29+AND+%28%22older%22%5BTitle%2FAbstract%5D+OR+%22olders%22%5BTitle%2FAbstract%5D%29+AND+%28%22adults%22%5BTitle%2FAbstract%5D+OR+%22adult%22%5BTitle%2FAbstract%5D%29&retmax=50&retmode=json&sort=relevance`
- notes: Run esearch then esummary (or efetch for abstracts); respect the 3 req/s limit and record run(s).

| round | purpose | query |
|---|---|---|
| 1 | core terms (AND between concepts, OR within synonyms) | `(supervised OR superviseds) AND (exercise OR exercises) AND (reduce OR reduces) AND (blood OR bloods) AND (pressure OR pressures) AND (older OR olders) AND (adults OR adult)` |
| 2 | recall: drop the most restrictive concept / add major synonyms | `"supervised" OR "superviseds" OR "exercise" OR "exercises" OR "reduce" OR "reduces" OR "blood" OR "bloods" OR "pressure" OR "pressures"` |
| 3 | precision: exact title phrase + year filter | `"supervised" "superviseds" "exercise" "exercises" "reduce"` |

### openalex

- endpoint: https://api.openalex.org/works
- syntax: `filter=title_and_abstract.search:<terms>,from_publication_date:Y-01-01,to_publication_date:Y-12-31,type:article; per-page=<n>; select=...`
- budget: 2 queries, max 50 results
- URL (round 1): `https://api.openalex.org/works?filter=title_and_abstract.search%3A%28%22supervised%22+OR+%22superviseds%22%29+AND+%28%22exercise%22+OR+%22exercises%22%29+AND+%28%22reduce%22+OR+%22reduces%22%29+AND+%28%22blood%22+OR+%22bloods%22%29+AND+%28%22pressure%22+OR+%22pressures%22%29+AND+%28%22older%22+OR+%22olders%22%29+AND+%28%22adults%22+OR+%22adult%22%29&per-page=50&select=id,doi,title,display_name,authorships,publication_year,primary_location,biblio,type,abstract_inverted_index,cited_by_count,ids`
- notes: Use title_and_abstract.search for precision; add a second query with fulltext.search only if recall is too low.

| round | purpose | query |
|---|---|---|
| 1 | core terms (AND between concepts, OR within synonyms) | `(supervised OR superviseds) AND (exercise OR exercises) AND (reduce OR reduces) AND (blood OR bloods) AND (pressure OR pressures) AND (older OR olders) AND (adults OR adult)` |
| 2 | recall: drop the most restrictive concept / add major synonyms | `"supervised" OR "superviseds" OR "exercise" OR "exercises" OR "reduce" OR "reduces" OR "blood" OR "bloods" OR "pressure" OR "pressures"` |
| 3 | precision: exact title phrase + year filter | `"supervised" "superviseds" "exercise" "exercises" "reduce"` |

### semantic_scholar

- endpoint: https://api.semanticscholar.org/graph/v1/paper/search
- syntax: `query=<terms>; year=Y-Y; limit=<n>; fields=title,authors,year,venue,externalIds,abstract,citationCount,publicationTypes`
- budget: 2 queries, max 50 results
- URL (round 1): `https://api.semanticscholar.org/graph/v1/paper/search?query=%28%22supervised%22+OR+%22superviseds%22%29+AND+%28%22exercise%22+OR+%22exercises%22%29+AND+%28%22reduce%22+OR+%22reduces%22%29+AND+%28%22blood%22+OR+%22bloods%22%29+AND+%28%22pressure%22+OR+%22pressures%22%29+AND+%28%22older%22+OR+%22olders%22%29+AND+%28%22adults%22+OR+%22adult%22%29&limit=50&fields=title,authors,year,venue,journal,externalIds,abstract,citationCount,publicationTypes,url`
- notes: Unofficial rate limit is tight; back off on 429 and record the failed query rather than dropping it.

| round | purpose | query |
|---|---|---|
| 1 | core terms (AND between concepts, OR within synonyms) | `(supervised OR superviseds) AND (exercise OR exercises) AND (reduce OR reduces) AND (blood OR bloods) AND (pressure OR pressures) AND (older OR olders) AND (adults OR adult)` |
| 2 | recall: drop the most restrictive concept / add major synonyms | `"supervised" OR "superviseds" OR "exercise" OR "exercises" OR "reduce" OR "reduces" OR "blood" OR "bloods" OR "pressure" OR "pressures"` |
| 3 | precision: exact title phrase + year filter | `"supervised" "superviseds" "exercise" "exercises" "reduce"` |

## Rounds & stop rules

- round 1: core concepts per database (stop: stop when a round adds <5% new unique records)
- round 2: synonym/abbreviation expansion + broader terms (stop: stop when new unique records <5 or budget reached)
- round 3: targeted gap-filling from single-db-only works and missed seed references (stop: stop when top concepts are covered)
