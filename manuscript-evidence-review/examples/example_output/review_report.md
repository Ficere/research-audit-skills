# Manuscript evidence review — SELF-MSR-01

> Review scope: only the supplied manuscript text was audited. No external database, raw data, figure files or reference full texts were retrieved; items that cannot be resolved from the text are marked `needs_review` (not guessed).

## 1. Manuscript and status
- Source: `manuscript.md` (sha256 `64f5a1352ff81feb`, 1487 chars, 7 blocks)
- Title: Effects of compound Z on plant growth under drought
- Review status: **issues_found**
- Findings: 8 (severity {'critical': 0, 'major': 6, 'minor': 1, 'info': 1}); needs_review: 1; unchecked facets: 0
- Facets: 7 (source: case.json#review_facets)

## 2. Facet coverage

| facet | status | findings | notes |
|---|---|---|---|
| numeric_consistency | issues | F001, F002 | Compared abstract numbers with Methods/Results: 25% vs 18% and n=120 vs n=110. |
| citation_support | issues | F003, F004 | Compared numeric markers and author-year cites with the reference list. |
| statistics_reporting | issues | F005 | Checked test name, statistic/df, effect size, CI and p-value reporting. |
| methodology | issues | F006 | Checked design, randomization, blinding and sample size reporting. |
| logical_consistency | needs_review | F008 | Checked claim strength vs greenhouse design and limitations. |
| reporting_norms | issues | F007 | Checked data availability, funding, competing interests and ethics/consent. |
| data_integrity | pass | — | Checked duplicate sentences and count consistency; no duplicate sentences found. |

## 3. Findings (block-anchored, verbatim evidence)

### F001 — [major] statistics_issue · facet `numeric_consistency`

- **Location**: `B0001` (section: Abstract; chars 188–252)
- **Quote**: "compound Z increased shoot biomass by 25% compared with controls"
- **Issue**: Abstract reports a 25% biomass increase, but the Results section reports 18% for the same comparison.
- **Evidence**: Results state 'compound Z increased shoot biomass by 18% compared with controls'; the abstract's 25% is not found anywhere in the body.
- **Suggested revision**: Align the abstract with the Results (18%), or correct the Results and explain the recalculation in the Methods.
- **Confidence**: 0.95

### F002 — [major] statistics_issue · facet `numeric_consistency`

- **Location**: `B0001` (section: Abstract; chars 172–186)
- **Quote**: "n = 120 plants"
- **Issue**: Abstract reports n = 120 plants while Methods and Results report n = 110.
- **Evidence**: Methods say 'We grew 110 wheat plants' and Results say 'Across n = 110 plants'; 120 does not appear in the body.
- **Suggested revision**: Use the actual analysed sample size (110) consistently in the abstract, or explain the 10 excluded plants with a flow statement.
- **Confidence**: 0.9

### F003 — [major] citation_mismatch · facet `citation_support`

- **Location**: `B0002` (section: Introduction; chars 469–554)
- **Quote**: "Smith et al. (2019) reported that compound Z doubles yield under field conditions [2]"
- **Issue**: The sentence attributes a field-yield claim to Smith et al. (2019) but the marker [2] points to Jones (2020), a different paper.
- **Evidence**: Reference [2] is 'Jones B. (2020). Drought responses in cereals'; Smith et al. (2019) is reference [1], which is about root growth.
- **Suggested revision**: Cite the Smith et al. (2019) reference ([1]) if it truly reports field yield, or reword the claim to match Jones (2020).
- **Confidence**: 0.9

### F004 — [major] citation_mismatch · facet `citation_support`

- **Location**: `B0005` (section: Discussion; chars 1140–1186)
- **Quote**: "A recent meta-analysis [3] also supports this."
- **Issue**: Citation marker [3] has no corresponding entry in the reference list.
- **Evidence**: The reference list contains only [1] and [2].
- **Suggested revision**: Add the full meta-analysis reference as [3] or remove the unsupported sentence.
- **Confidence**: 0.98

### F005 — [major] statistics_issue · facet `statistics_reporting`

- **Location**: `B0001` (section: Abstract; chars 254–262)
- **Quote**: "p = 0.04"
- **Issue**: A p-value is reported without naming the statistical test, its statistic/df, or an effect size/confidence interval.
- **Evidence**: The text contains 'p = 0.04' but no test name (t-test, ANOVA, etc.), no test statistic and no confidence interval.
- **Suggested revision**: State the test used, the test statistic and df, the effect size with 95% CI, and how the 18%/25% difference was estimated.
- **Confidence**: 0.85

### F006 — [major] method_gap · facet `methodology`

- **Location**: `B0003` (section: Methods; chars 609–703)
- **Quote**: "We grew 110 wheat plants in a greenhouse and assigned them to control or compound Z treatment."
- **Issue**: Assignment to treatment groups is described without randomization, allocation concealment or blinding, so allocation bias cannot be ruled out.
- **Evidence**: The Methods mention assignment to control or compound Z treatment but never mention randomization or blinding.
- **Suggested revision**: Report how plants were randomized to groups, whether outcome assessment was blinded, and any allocation concealment; if not done, state this as a limitation.
- **Confidence**: 0.8

### F007 — [minor] norm_issue · facet `reporting_norms`

- **Location**: `B0005` (section: Discussion; chars 1187–1261)
- **Quote**: "The study has limitations, including a single cultivar and one greenhouse."
- **Issue**: Required disclosure statements are missing: data availability, funding, competing interests and ethics/consent.
- **Evidence**: No data-availability, funding, competing-interests or ethics/consent statement appears anywhere in the manuscript.
- **Suggested revision**: Add data availability, funding, competing interests and ethics/consent statements (or explicit 'not applicable' statements).
- **Confidence**: 0.85

### F008 — [info] needs_review · facet `logical_consistency`

- **Location**: `B0001` (section: Abstract; chars 265–353)
- **Quote**: "These results suggest compound Z is a promising treatment for drought-prone agriculture."
- **Issue**: The abstract conclusion generalizes from a single greenhouse experiment to drought-prone agriculture; field relevance is not established by the supplied text.
- **Evidence**: The manuscript reports one greenhouse trial in one cultivar and mentions future field work, but no field data are supplied.
- **Suggested revision**: Consider qualifying the conclusion as preliminary greenhouse evidence.
- **Human review question**: Does the case's review requirements treat this greenhouse-only result as sufficient support for the 'promising treatment' claim, or should it be qualified?
- **Confidence**: 0.5

## 4. Needs human review

- **F008** at `B0001`: Does the case's review requirements treat this greenhouse-only result as sufficient support for the 'promising treatment' claim, or should it be qualified? (quote: "These results suggest compound Z is a promising treatment for drought-prone agriculture.")

## 5. Not checked / limitations

- All defined facets were checked.
- External verification was out of scope: cited sources were checked only against the manuscript's own reference list and text; raw data, figures, supplements and reviewer reports were not available.
- Heuristic pre-review signals were used only as prompts; each finding above was verified against the block-anchored text and is backed by a verbatim quote.

## 6. Pre-review signals (not findings)

- Signal counts: abstract_number_not_in_body=1, abstract_sample_size_not_in_body=1, allocation_blinding_not_reported=1, citation_marker_author_year_mismatch=1, citation_marker_without_reference=1, figure_or_table_ref_without_caption=1, missing_disclosure=4, p_value_without_test=1, p_value_without_test_statistic=1, p_value_without_uncertainty=1
- Signals are deterministic text checks; a signal without a corresponding finding above was either verified as a false alarm or judged outside the case requirements.

## 7. Reproducibility
- Pipeline: `extract.py` -> `checks.py` -> validate (`findings.json` + `coverage.json`) -> `finalize.py`; manuscript sha256, block ids and char offsets are recorded in `evidence.json`.
