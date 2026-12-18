# Examples (synthetic, NOT evaluation cases)

Made-up stored responses used by `scripts/selfcheck.py` to prove the pipeline and guardrails work.
They are not the platform's fixed cases and must never be submitted as answers.

- `synthetic_case/` — fabricated responses for Crossref, Europe PMC, PubMed, OpenAlex, and a failing
  Semantic Scholar response; an organizer-local `existing_import_state.json`; a `reference_graph.json`;
  `queries.json`; `case.json`; `task.md`.
- `example_output/` — what `assemble.py` produced: `merged_records.json/.csv`, `provenance.json/.md`,
  `dedup_report.json/.md`, `arbitration_queue.json`, `coverage_report.json/.md`, `conflicts.json`,
  `query_log.json`, `query_plan.json`, `search_plan.md`, `db_config.json`, `field_mapping.json`,
  `search_report.md`, `limitations.md`, `result.json` (the per-contract-field artifacts in
  `contract_fields/` are generated at runtime and omitted here).

Reproduce:

```bash
cd <skill-pack-root>
python3 scripts/selfcheck.py --work /tmp/fedsearch_check
# -> RESULT: PASS (43/43 checks)
```

The example shows one failing database (Semantic Scholar 429) and a borderline duplicate pair kept in
the arbitration queue, so `result.json.status` is `partial` and `degraded`/`needs_review` are true.
