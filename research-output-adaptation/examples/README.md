# Examples (synthetic, NOT evaluation cases)

These files are a **made-up** end-to-end example used by `scripts/selfcheck.py` to prove the
pipeline runs and the guardrails fire. They are not the platform's fixed cases and must never
be submitted as answers.

- `synthetic_case/` — a fabricated source paper (`source.md`), a task (`task.md`) and a
  `case.json` with the same contract shape as the runtime input (audience = general public,
  genre = news summary, max 430 words, required section `Summary`).
- `example_output/` — what `assemble.py` produced from a hand-written acceptable draft:
  `deliverable.md`, `preserved_facts.json/.md`, `evidence_map.json`, `change_log.md/.json`,
  `audience_brief.md`, `limitations.md`, `terminology.json`, `fidelity_report.json/.md`,
  `contract_fields/*.json`, and `result.json`.

Reproduce:

```bash
cd <skill-pack-root>
python3 scripts/selfcheck.py --work /tmp/writing_check
# -> RESULT: PASS (31/31 checks)
```

The example output is illustrative only; real deliverables depend on the case's actual
`/input/case.json`, `task.md` and source files.
