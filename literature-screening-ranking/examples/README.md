# Examples — synthetic only

These files are a **synthetic example** created by the Skill author to show the
input shape and a complete output. They are **not** a formal/hidden case and
**not** an expected answer; do not copy the judgments into real cases.

- `synthetic_case/` — a small made-up case (`case.json` + two source files) with
  8 records across two search containers, including an explicitly labelled
  duplicate/preprint pair, a keyword-trap record, a missing-abstract record, and
  a record with conflicting synthetic reviewer opinions (input fixture).
- `example_output/` — the exact output produced by running
  `scripts/discover_input.py` → `extract_sources.py` → `make_worklist.py` →
  `screen_rank.py` → `assemble_outputs.py` on the synthetic case with author
  written judgments. All files are text; no binary artifacts.

Reproduce / self-check the whole pipeline:

```bash
python3 scripts/selfcheck.py --work /tmp/lit_selfcheck
# -> RESULT: PASS (32/32 checks)
```
