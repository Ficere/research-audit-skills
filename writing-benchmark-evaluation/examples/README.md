# Examples — synthetic self-check case (NOT a hidden/organizer case)

Self-made fixture for local verification only. It is not one of the platform's 3 fixed cases
and must not be presented as formal results.

- `synthetic_case/` — 1 synthetic source paper, 2 provided task prompts (`tasks.json`),
  4 provided candidate submissions (`submissions.json`: S1/S2 for W1, S3/S4 for W2),
  `case.json` (item_count=2, score scale 0–3, 5 dimensions, output_contract), `task.md`.
- `synthetic_case/authored/` — the Agent-authored design and rating files for the run:
  `items.json` (2 items, source-anchored must_include, variants, forbidden errors,
  completion rules), `reference_answers.json` (2 primary + 2 acceptable variants),
  `anchors.json` (5 dimensions x levels 0–3 observable + examples), `submissions.json`
  (4 provided submissions preserved verbatim), `rater_a.json` / `rater_b.json`
  (independent blind passes, 20 pairs), `adjudication.json` (2 major disagreements:
  one `anchor_ambiguity` with an anchor revision, one `prompt_ambiguity`).
- `example_output/` — complete output of `build_report.py`: `evaluation_report.md`,
  `items.json`, `reference_answers.json`, `anchors.json`, `anchor_revisions.json`,
  `submissions.json`, `ratings.json`, `agreement.json`, `scores.json`,
  `failure_analysis.json`, `evidence_map.json`, `change_log.json`,
  `reproducibility.json`, `status.json`, `result.json`.

Synthetic run results: W1 mean 70.0% (S1 93.3%, S2 46.7%); W2 mean 73.3% (S3 93.3%,
S4 53.3%); 20 rating pairs with exact agreement 75.0%, adjacent agreement 90.0%, quadratic
weighted kappa 0.6497; 2 major + 3 minor disagreements, 2 adjudicated; 1 anchor revision
(`source_fidelity` level 1); failure counts execution_error 19, prompt_ambiguity 3,
anchor_ambiguity 1, reference_gap 1; two deterministic scoring runs with identical digest.

Reproduce end to end:

```bash
python3 scripts/selfcheck.py --work /tmp/writing-bench-selfcheck
# RESULT: PASS (76/76 checks)
```

The self-check includes 12 negative cases: non-verbatim must_include quote, fabricated
number in a reference answer, non-observable anchor, reference answer missing required
points, altered provided submission, missing provided task id, unresolved major
disagreement, adjudication evidence not in the submission, `anchor_ambiguity` without an
anchor revision, scores differing from recomputation, report silencing an item mean, and
fewer than 2 calibration submissions per item when no official submissions exist.
