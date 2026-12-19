# Examples (synthetic, not benchmark answers)

- `synthetic_case/`: a small synthetic input built by `scripts/selfcheck.py` — one complex research
  question, three concepts with a few synonyms, a 2018–2024 time window, three provided query inputs
  with stored results, duplicate exports of the same paper across queries/databases, a journal/preprint
  duplicate pair, an off-topic record, a wrong-timeframe record, an opinion record explicitly labelled
  as an input fixture, and conflicting findings (positive vs negative/null). DOIs use the reserved test
  prefix `10.5555/`; titles/authors are invented. **Not a real or official case.**
- `example_output/`: the files the skill actually produced for `synthetic_case` (`case_id = SYN-SEARCH-01`),
  including the contract-mapped copies under `plan/`.

Reproduce:

```bash
python3 scripts/selfcheck.py --work work
# or, step by step, with synthetic_case/ as /input:
python3 scripts/run_all.py --input examples/synthetic_case --work /tmp/search-work --output /tmp/search-out
```

What it demonstrates: deterministic question decomposition into five subquestions (core / mechanism /
comparison / methods / counter), controlled term expansion (case variants verified, rule variants not),
a query plan that keeps the three provided query inputs and adds planned template queries, all-record
screening with reasons and subquestion mapping, duplicate-export merging with provenance, coverage and
per-round marginal yield, an unresolved positive-vs-negative conflict plus a fixture conflict, and a
`stop_with_human_review` stopping decision.
