# Tolerance and difference-attribution rules

## 1. Pre-declared tolerance (the only basis for pass/fail)

A tolerance counts only if it is in the case/task **before** any candidate run and
has a resolvable source:

- `abs`: `|obs - paper| <= abs_tol`
- `rel`: `|obs - paper| / |paper| <= rel_tol` (undefined when `paper == 0`)
- `both`: both must hold
- a bare number is treated as absolute; a string with `%` is relative; `±x` is
  absolute. A structured `{"abs": a, "rel": r}` is both.

If no tolerance exists: `no_predeclared_tolerance` (delta still reported, no
verdict). If tolerance exists but `predeclared=false`: `tolerance_not_predeclared`
(delta reported, no verdict). Never move the goalposts after seeing the result.

## 2. What `run_log.json` must prove

For each `observed` value used in a comparison:

- a run with that `run_id` exists in `run_log.json`;
- `status == "ok"` (exit code 0, not timed out);
- `observed_metrics` contains the metric (from a produced JSON artifact or stdout);
- command, cwd, seed, env overrides, duration and artifact hashes are recorded.

A `failed`/`timeout` run may be cited as a cause (`run_failure`) but never as a
measured value.

## 3. Attribution categories

| category | meaning | typical evidence |
|---|---|---|
| `parameter_discrepancy` | paper / appendix / code defaults disagree or run used a different value | paper block + code line / argparse default |
| `environment_difference` | runtime Python/deps/hardware/precision differs from declared | env_snapshot + paper environment block |
| `data_or_split_difference` | data version, split, filters or preprocessing differ | data hash / description block |
| `implementation_difference` | candidate is a re-implementation or differs in algorithm | candidate notes + source locator |
| `randomness_or_seed` | seeds differ or stochastic spread | seed locator + run seed |
| `numerical_precision` | float32/float64, tolerances/iteration truncation | code/precision evidence |
| `paper_description_insufficient` | metric definition, aggregation, or tolerance missing | block showing the gap |
| `source_unavailable` | original code/data/repo not provided | availability block |
| `tolerance_not_predeclared` | no tolerance existed before the run | case/task |
| `run_failure` | metric not observed because run failed | run_log stderr/exit code |
| `unresolved` | no available evidence identifies the cause | keep unsupported + next_check |

## 4. Confidence

- `supported`: at least one resolvable evidence ref directly establishes the
  claimed cause AND the logic connecting it to the metric is stated in `claim`.
- `plausible`: a lead exists but the causal link needs a follow-up run
  (`next_check` must say what to run/check).
- `unsupported`: used for `unresolved` only (never `supported`).

Every `fail` needs either an explicit (`auto=false`) attribution with a
non-`unresolved` category, or `unresolved_acknowledged=true` on that metric /
`acknowledged_unresolved` listing the comparison id. Auto-proposed leads do not
satisfy the gate until you confirm them in `repro_plan.attributions[]`.

## 5. Grading the reproduction verdict

- `reproducible`: all judged metrics pass, all required runs ok, no key missing.
- `partially_reproducible`: mix of pass and fail/unjudged, or only a subset of
  the paper's claims could be checked.
- `not_reproducible`: at least one judged metric fails and none passes (or the
  key claim fails), with a named/acknowledged cause.
- `cannot_determine`: no judged metric because materials/runtime/tolerances are
  missing; state exactly what is missing.

The verdict must list concrete reasons and must not contradict `comparisons`.

## 6. Honesty boundaries

Organizer-synthesized trials are not original-author code, physical experiments
or a full benchmark reproduction. Missing repositories remain registered as
missing. A close number does not prove reproduction when parameters or the
environment differ; say which part is reproduced and which is not.
