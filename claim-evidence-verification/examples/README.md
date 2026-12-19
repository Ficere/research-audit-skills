# Examples (synthetic only — not hidden/organizer cases)

- `synthetic_case/`: self-made `claims-to-verify.json` (8 claims, some compound), `task.md`, and two
  synthetic source texts: `paper_source.txt` (2024 crossover trial in 64 healthy adults; −7.5 min,
  p=0.004; total sleep time not different; memory not assessed; no >14-day follow-up) and
  `second_source.txt` (120-adult cohort with +2.1 min, opposite direction).
- `example_output/`: real output of the pipeline on the synthetic case with a reviewed assessment
  fixture (`case_id=SELF-CLAIMS-01`). Demonstrates the evidence-card interface and verdict shapes:
  2 supported atoms, 2 partially_supported, 3 contradicted, 2 insufficient_evidence; one conflict
  with both locations.

Reproduce:

```bash
python3 scripts/selfcheck.py --work /tmp/claims-selfcheck
```

The self-check asserts 31 checks including negative gates: fabricated quote, supported with a
missing quantity, unsupported extrapolation called contradicted, conflict collapsed into plain
supported, claim verdict inconsistent with atoms, altered preserved negation, too-short rationale,
and empty input.
