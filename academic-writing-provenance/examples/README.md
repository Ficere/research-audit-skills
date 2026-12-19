# Examples (synthetic, not formal cases)

Everything here is synthetic and exists only to show the interface and the gates. None of it is
a real study, a formal evaluation case, or a submitted answer.

- `synthetic_case/`: a fictional sleep-extension fact sheet, two BibTeX entries and a draft with
  a deliberate factual error (45 participants instead of 48) and overclaiming. `case.json` has
  the same `output_contract` shape as the runtime contract.
- `example_work/`: the files an agent would author for the drafting variant
  (`writing_plan.json`, `deliverable.md`, `evidence_map.json`, `change_log.json`,
  `uncertainties.json`). `evidence_map.json` here is agent-authored only; the assembled
  version in `example_output/` adds the auto-generated number/citation evidence.
- `example_output/`: the result of running the pipeline on the synthetic case
  (`deliverable.md`, `evidence_map.json`, `change_log.json`, `uncertainties.json`,
  `sources.json`, `references.json`, `verification.json`, `result.json`, `writing_plan.json`).
  `result.json` has `case_id=SELF-WRITE-01`, `status=ok`.

Reproduce the full self-check (3 synthetic cases + 7 negative gates + degraded paths):

```bash
python3 ../scripts/selfcheck.py --base /tmp/write-selfcheck --keep
# RESULT: PASS (45/45 checks)
```

Re-run just the example:

```bash
I=examples/synthetic_case; W=/tmp/example-work; O=/tmp/example-output
python3 ../scripts/discover_input.py --input "$I" --work "$W"
python3 ../scripts/extract_materials.py --input "$I" --work "$W"
cp examples/example_work/* "$W"/     # writing_plan, deliverable, evidence_map, change_log, uncertainties
python3 ../scripts/build_ledger.py --work "$W"
python3 ../scripts/verify_writing.py --work "$W"
python3 ../scripts/assemble_outputs.py --input "$I" --work "$W" --output "$O"
```
