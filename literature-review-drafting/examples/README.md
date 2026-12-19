# Examples — synthetic only

These files are a **synthetic example** created by the Skill author to show the
input shape and a complete review-drafting output. They are **not** a
formal/hidden case and **not** an expected answer; do not copy them into real
cases.

- `synthetic_case/` — made-up literature set (`case.json` + a source file):
  8 records (two randomised trials with opposite weight comparisons, a preprint
  duplicate, an HbA1c trial in type 2 diabetes, a mechanistic feeding study, a
  narrative review, a mouse study and a protocol with no abstract).
- `example_output/` — exact output of `discover_input.py` → `extract_sources.py`
  → `make_analysis.py` → `build_lr.py` → `assemble_outputs.py` on the synthetic
  case with author-written `analysis.json`, including `draft.md` rendered from
  the structured claims. All files are text.

Reproduce / self-check the whole pipeline:

```bash
python3 scripts/selfcheck.py --work /tmp/lr_selfcheck
# -> RESULT: PASS (35/35 checks)
```
