# Examples (synthetic, NOT evaluation cases)

Made-up stored results used by `scripts/selfcheck.py` to prove the pipeline and guardrails work.
They are not the platform's fixed cases and must never be submitted as answers.

- `synthetic_case/` — fabricated OpenAlex (2 files), Europe PMC, PubMed and Crossref responses; a
  failing Semantic Scholar response; a query log (`queries.json`); a known/key-paper list
  (`known_key_papers.json`); `case.json` (4 concepts, years 2015–2025, max 20 results); `task.md`.
- `example_output/` — what `assemble.py` produced: `candidates.json/.csv`, `ranked.json`,
  `screening_decisions.json`, `evidence_log.json`, `query_plan.json`, `query_expansion.json`,
  `search_strategy.md`, `coverage_audit.json/.md`, `seed_coverage.json`, `dedupe_report.json`,
  `next_round_queries.json`, `search_report.md`, `limitations.md`, `result.json` (per-contract
  summaries in `contract_fields/` are generated at runtime and omitted here).

Reproduce:

```bash
cd <skill-pack-root>
python3 scripts/selfcheck.py --work /tmp/search_check
# -> RESULT: PASS (44/44 checks)
```

The example shows 17 records -> 14 unique works, 8 included / 4 maybe / 2 excluded, a dose-response
concept gap, 3/4 seed recall (EXER-HTN missed), one failing source (Semantic Scholar 429) and
deterministic, byte-identical reruns.
