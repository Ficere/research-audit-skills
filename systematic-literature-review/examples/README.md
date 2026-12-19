# Examples — synthetic only

These files are a **synthetic example** created by the Skill author to show the
input shape and a complete two-stage systematic review output. They are **not**
a formal/hidden case and **not** an expected answer; do not copy them into real
cases.

- `synthetic_case/` — made-up SLR case (`case.json` + a source file): 7 records
  (two randomised trials with opposing 90-day results, a preprint duplicate of
  one trial, a narrative review, an animal study, a case series excluded at
  full text, and a record with no abstract), 3 supplied constraints and a
  bounded proposal request (is a meta-analysis justified?).
- `example_output/` — exact output of `discover_input.py` → `extract_sources.py`
  → `make_analysis.py` → `build_slr.py` → `assemble_outputs.py` on the synthetic
  case with author-written `analysis.json`. All files are text.

Reproduce / self-check the whole pipeline:

```bash
python3 scripts/selfcheck.py --work /tmp/slr_selfcheck
# -> RESULT: PASS (34/34 checks)
```
