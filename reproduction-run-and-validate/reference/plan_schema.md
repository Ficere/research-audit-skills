# `repro_plan.json` schema

Agent-authored single source of truth for what the paper declares, what the
candidates are, what will be run and how results are judged. Every evidence
string must resolve with `resolve_ref`:

- `paper.md#bNNNN` — a block id from `work/materials.json` for that file;
- `candidate.py#L12` or `#L12-L20` — 1-based line(s);
- `case.json#claims[0].value` — dot/bracket path into `case.json` (nested or flat).

```json
{
  "case_id": "string",
  "objective": "one sentence: what is being reproduced and judged",
  "sources": [
    {"id": "S1", "name": "paper.pdf", "kind": "paper|code|data|dependency|license|repo|other",
     "location": "relative path or URL", "version": "commit/tag/hash or provided copy",
     "status": "present|missing|not_declared", "evidence_ref": "...", "notes": "..."}
  ],
  "environment": {
    "declared": {"python": "3.10", "numpy": "1.24", "precision": "float64", "hardware": "..."},
    "mismatches": [
      {"field": "numpy", "declared": "1.24", "observed": "2.0.1",
       "evidence_ref": "paper.md#b0009", "next_check": "rerun with numpy 1.24"}
    ]
  },
  "parameters": [
    {"name": "lr", "candidate_id": "A", "paper_value": 0.1, "code_default": 0.1,
     "effective_value": 0.1, "origin": "paper_explicit|code_inferred|agent_assumed|unresolved",
     "conflict": false, "evidence_ref": "paper.md#b0002",
     "code_locator": "candidate_a.py#L20", "note": "..."}
  ],
  "candidates": [
    {"candidate_id": "A", "name": "candidate A", "entrypoint": "candidates/a.py",
     "is_original_author_code": false, "notes": "organizer-synthesized",
     "evidence_ref": "candidates/a.py#L1"}
  ],
  "runs": [
    {"run_id": "run_A", "candidate_id": "A",
     "command": ["python3", "candidates/a.py"], "cwd": "stage",
     "seed": 42, "timeout_s": 120, "env": {}}
  ],
  "metrics": [
    {"name": "final_loss", "candidate_id": "A", "unit": null,
     "paper_value": 0.0316, "paper_locator": "paper.md#b0018",
     "tolerance": {"abs": 0.005},
     "tolerance_source": "case.json#claims[0].tolerance",
     "predeclared": true, "note": "tolerance declared in case.json before running"}
  ],
  "attributions": [
    {"comparison_id": "cmp_003", "candidate_id": "B",
     "category": "parameter_discrepancy",
     "claim": "code default lr=0.05 conflicts with paper lr=0.1",
     "evidence_refs": ["paper.md#b0016", "candidates/candidate_b.py#L20"],
     "confidence": "supported",
     "next_check": "re-run with --lr 0.1 under the same tolerance"}
  ],
  "verdicts": {
    "A": {"status": "reproducible", "reasons": ["both metrics pass"]},
    "B": {"status": "not_reproducible", "reasons": ["both metrics fail; lr default conflict"]}
  },
  "acknowledged_unresolved": [],
  "missing": ["original author code repository (not provided)"],
  "limitations": ["candidate methods are organizer-synthesized, not author code"],
  "status": "partial"
}
```

Field notes:

- `parameters[].candidate_id` may be `null` for shared parameters. Put a separate
  entry per candidate when code defaults differ.
- `runs[].cwd="stage"` copies `/input` into `$W/runs/<run_id>/stage` and runs
  there (input stays read-only); commands whose arguments equal a candidate path
  are remapped to the staged copy. Absolute paths and custom `cwd` are respected.
- `metrics[]` drives `compare_metrics.py`; one entry per (metric, candidate).
  Omit `candidate_id` to compare against every `ok` run.
- `predeclared=true` only when the tolerance existed in the case/task before the
  run. Tolerance found only after seeing results must be `predeclared=false` and
  cannot produce `pass/fail`.
- `unresolved_acknowledged` on a metric entry (or `acknowledged_unresolved[]` of
  comparison ids) permits a `fail` without a named cause, but the report must
  still say what evidence is missing.

## Auto mode (`run_candidates.py --auto`)

When no `runs` are authored, each code file under `/input` is executed with its
defaults in a staged copy (`run_id=auto_<stem>`). Useful for a first look, but
explicit `runs` with the paper-declared arguments are required for a fair
comparison; auto mode does not pass paper parameters for you.
