# Search strategy — SYNTH-SEARCH-001

**Question**: Does supervised exercise reduce blood pressure in older adults, and what is the dose-response?

- execution mode: stored_results
- Stored results are provided: the plan documents the intended query strategy; the actual queries that produced stored files are in evidence_log.json. Do not claim live execution you did not perform.

## Concepts and expanded terms

- **exercise**: supervised exercise, supervised-exercise, supervised exercises, supervized exercize, exercise training, exercise-training, exercise trainings, exercize training, physical activity, physical-activity, physical activitys, walking, walkings, aerobic training, aerobic-training, aerobic trainings
- **blood pressure**: blood pressure, blood-pressure, blood pressures, systolic blood pressure, systolic-blood-pressure, systolic blood pressures, hypertension, hypertensions, BP, BPs
- **older adults**: older adults, older-adults, older adult, elderly, elderlys, aged 60, aged-60, aged 60s, older people, older-people, older peoples, seniors, senior
- **dose-response**: dose-response, dose response, dose-responses, dose responses, exercise dose, exercise-dose, exercise doses, exercize dose, dose-response relationship, dose-response-relationship, dose response relationship, dose-response relationships

## Rounds

### Round 1: core concepts (AND) with primary terms

`("supervised exercise" OR "supervised-exercise" OR "supervised exercises") AND ("blood pressure" OR "blood-pressure" OR "blood pressures") AND ("older adults" OR "older-adults" OR "older adult") AND ("dose-response" OR "dose response" OR "dose-responses")`

### Round 2: synonym/abbreviation/spelling expansion (recall)

`("supervised exercise" OR "supervised-exercise" OR "supervised exercises" OR "supervized exercize" OR "exercise training" OR "exercise-training" OR "exercise trainings" OR "exercize training") AND ("blood pressure" OR "blood-pressure" OR "blood pressures" OR "systolic blood pressure" OR "systolic-blood-pressure" OR "systolic blood pressures" OR "hypertension" OR "hypertensions") AND ("older adults" OR "older-adults" OR "older adult" OR "elderly" OR "elderlys" OR "aged 60" OR "aged-60" OR "aged 60s") AND ("dose-response" OR "dose response" OR "dose-responses" OR "dose responses" OR "exercise do`

### Round 3: gap-filling: drop the narrowest concept; add gap/case keywords

`("supervised exercise" OR "supervised-exercise" OR "supervised exercises" OR "supervized exercize" OR "exercise training" OR "exercise-training") AND ("blood pressure" OR "blood-pressure" OR "blood pressures" OR "systolic blood pressure" OR "systolic-blood-pressure" OR "systolic blood pressures") AND ("older adults" OR "older-adults" OR "older adult" OR "elderly" OR "elderlys" OR "aged 60")`

### Round 4: seed/snowball (optional): if key papers become known, re-query their exact titles/DOIs

``

## Per-database queries (planned)

| db | round | purpose | query | endpoint |
|---|---|---|---|---|
| crossref | 1 | core concepts (AND) with primary terms | `("supervised exercise" OR "supervised-exercise" OR "supervised exercises") AND ("blood pressure" OR "blood-pressure" OR "blood pressures") AND ("older adults" OR "older-adults" OR "older adult") AND (` | https://api.crossref.org/works |
| europepmc | 1 | core concepts (AND) with primary terms | `("supervised exercise" OR "supervised-exercise" OR "supervised exercises") AND ("blood pressure" OR "blood-pressure" OR "blood pressures") AND ("older adults" OR "older-adults" OR "older adult") AND (` | https://www.ebi.ac.uk/europepmc/webservices/rest/search |
| openalex | 1 | core concepts (AND) with primary terms | `("supervised exercise" OR "supervised-exercise" OR "supervised exercises") AND ("blood pressure" OR "blood-pressure" OR "blood pressures") AND ("older adults" OR "older-adults" OR "older adult") AND (` | https://api.openalex.org/works |
| pubmed | 1 | core concepts (AND) with primary terms | `("supervised exercise"[Title/Abstract] OR "supervised-exercise"[Title/Abstract] OR "supervised exercises"[Title/Abstract]) AND ("blood pressure"[Title/Abstract] OR "blood-pressure"[Title/Abstract] OR ` | https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi |
| semantic_scholar | 1 | core concepts (AND) with primary terms | `("supervised exercise" OR "supervised-exercise" OR "supervised exercises") AND ("blood pressure" OR "blood-pressure" OR "blood pressures") AND ("older adults" OR "older-adults" OR "older adult") AND (` | https://api.semanticscholar.org/graph/v1/paper/search |
| crossref | 2 | synonym/abbreviation/spelling expansion (recall) | `("supervised exercise" OR "supervised-exercise" OR "supervised exercises" OR "supervized exercize" OR "exercise training" OR "exercise-training" OR "exercise trainings" OR "exercize training") AND ("b` | https://api.crossref.org/works |
| europepmc | 2 | synonym/abbreviation/spelling expansion (recall) | `("supervised exercise" OR "supervised-exercise" OR "supervised exercises" OR "supervized exercize" OR "exercise training" OR "exercise-training" OR "exercise trainings" OR "exercize training") AND ("b` | https://www.ebi.ac.uk/europepmc/webservices/rest/search |
| openalex | 2 | synonym/abbreviation/spelling expansion (recall) | `("supervised exercise" OR "supervised-exercise" OR "supervised exercises" OR "supervized exercize" OR "exercise training" OR "exercise-training" OR "exercise trainings" OR "exercize training") AND ("b` | https://api.openalex.org/works |
| pubmed | 2 | synonym/abbreviation/spelling expansion (recall) | `("supervised exercise"[Title/Abstract] OR "supervised-exercise"[Title/Abstract] OR "supervised exercises"[Title/Abstract] OR "supervized exercize"[Title/Abstract] OR "exercise training"[Title/Abstract` | https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi |
| semantic_scholar | 2 | synonym/abbreviation/spelling expansion (recall) | `("supervised exercise" OR "supervised-exercise" OR "supervised exercises" OR "supervized exercize" OR "exercise training" OR "exercise-training" OR "exercise trainings" OR "exercize training") AND ("b` | https://api.semanticscholar.org/graph/v1/paper/search |
| crossref | 3 | gap-filling: drop the narrowest concept; add gap/case keywor | `("supervised exercise" OR "supervised-exercise" OR "supervised exercises" OR "supervized exercize" OR "exercise training" OR "exercise-training") AND ("blood pressure" OR "blood-pressure" OR "blood pr` | https://api.crossref.org/works |
| europepmc | 3 | gap-filling: drop the narrowest concept; add gap/case keywor | `("supervised exercise" OR "supervised-exercise" OR "supervised exercises" OR "supervized exercize" OR "exercise training" OR "exercise-training") AND ("blood pressure" OR "blood-pressure" OR "blood pr` | https://www.ebi.ac.uk/europepmc/webservices/rest/search |
| openalex | 3 | gap-filling: drop the narrowest concept; add gap/case keywor | `("supervised exercise" OR "supervised-exercise" OR "supervised exercises" OR "supervized exercize" OR "exercise training" OR "exercise-training") AND ("blood pressure" OR "blood-pressure" OR "blood pr` | https://api.openalex.org/works |
| pubmed | 3 | gap-filling: drop the narrowest concept; add gap/case keywor | `("supervised exercise"[Title/Abstract] OR "supervised-exercise"[Title/Abstract] OR "supervised exercises"[Title/Abstract] OR "supervized exercize"[Title/Abstract] OR "exercise training"[Title/Abstract` | https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi |
| semantic_scholar | 3 | gap-filling: drop the narrowest concept; add gap/case keywor | `("supervised exercise" OR "supervised-exercise" OR "supervised exercises" OR "supervized exercize" OR "exercise training" OR "exercise-training") AND ("blood pressure" OR "blood-pressure" OR "blood pr` | https://api.semanticscholar.org/graph/v1/paper/search |

## Stop rules

- stop a database round when it adds < 5% new unique included records
- stop expansion when the last round's new included count is 0
- stop when all concept groups have >= 3 included candidates or the query budget is exhausted
- always keep within max_queries and mark any unexecuted planned query as not_run

## Actual queries seen in evidence_log.json

- [openalex] supervised exercise blood pressure older adults → openalex_results.json
- [openalex] exercise training blood pressure older adults dose-response → openalex_dose_response.json
- [europepmc] (exercise OR physical activity) AND (blood pressure OR hypertension) AND (older adults OR elderly) → europepmc_results.json
- [pubmed] exercise training[Title/Abstract] AND blood pressure[Title/Abstract] AND aged 60 → pubmed_results.json
- [crossref] exercise blood pressure older adults → crossref_results.json
- [semantic_scholar] exercise blood pressure older adults → semantic_scholar_results.json
