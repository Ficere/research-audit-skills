# Examples — SYNTHETIC, not official cases

`synthetic_case/` is a self-authored demo (fictional serum-biomarker analytical comparison: P1 ELISA,
P2 automated analyzer, P3 LC-MS/MS) used by `scripts/selfcheck.py`. It is **not** a real lab decision,
not an organizer fixed case and not a prepared answer.

- `synthetic_case/case.json` — 3 versioned candidate plans, budget 12000 CNY, deadline 30 d,
  resource/price/booking contracts, finite parameter domains, required validation.
- `synthetic_case/materials/preliminary_data.md` — source paragraphs (block anchors b0001–b0004).
- `synthetic_case/analysis.json` — analysis map of the input (what the agent writes after reading).
- `synthetic_case/review.json` — comparison matrix (9 fields × 3 plans), selection, numbers cited,
  evidence quotes, risks, confirmations, unknowns, limitations.
- `example_output/` — key files from a real run on the synthetic case.

Reproduce:

```bash
python3 scripts/selfcheck.py --work /tmp/compare-selfcheck
# expected: RESULT: PASS (32/32 checks)
```
