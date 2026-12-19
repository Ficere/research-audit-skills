# `assessment.json` schema

One Agent-authored file under `/app/work`; the single source of truth for the
report and JSON deliverables. Evidence references resolve as:

- `paper.md#bNNNN` — block id for that file from `work/materials.json`
  (`materials.txt` prints `[block] source:Lstart-Lend`);
- `paper.md#L12` / `#L12-L20` — 1-based line(s) in the input file;
- `case.json#records[0].title` — path into `case.json` (nested or flat).

```json
{
  "case_id": "string",
  "research_question": {"original": "verbatim question", "source_locator": "case.json#..."},
  "question_decomposition": {
    "object": "what population/material/unit is studied",
    "variables": ["independent/intervention", "outcome", "moderator"],
    "comparator": "baseline against which the claim is judged",
    "expected_outcome": "direction + magnitude/threshold",
    "falsification_condition": "observation that would make the claim false",
    "scope": "population/data/time/metric boundary",
    "testable_statement": "one sentence operable on available data"
  },
  "screening": {
    "protocol_source": "case.json#screening_protocol",
    "criteria": {"include": ["..."], "exclude": ["..."]},
    "decisions": [
      {"record_id": "R1", "decision": "include|exclude|maybe|unclear",
       "reasons": ["rule-matched reason"], "locator": "case.json#records[0].title"}
    ]
  },
  "comparison_matrix": [
    {"record_id": "R1", "task": "...", "method": "...", "data": "...",
     "evaluation": "...", "conclusion": "...",
     "comparability": "comparable|partially_comparable|not_comparable",
     "why_not": "required unless comparable", "locator": "..."}
  ],
  "nearest_works": [
    {"record_id": "R2", "relation": "closest|adjacent|background",
     "overlap": ["..."], "difference": ["..."], "locator": "..."}
  ],
  "novelty_claims": [
    {"claim_id": "C1", "statement": "scoped claim (no unscoped 'first')",
     "type": "method|data|application_transfer|conclusion_correction|problem_definition|other",
     "status": "covered|partially_covered|not_covered_in_scope|unclear",
     "covered_by": ["R2"], "rationale": "why", "locator": "..."}
  ],
  "feasibility": {
    "verdict": "feasible|conditionally_feasible|infeasible|undetermined",
    "prerequisites": [
      {"name": "...", "category": "data|compute|experiment|time|personnel|other",
       "status": "supported|assumed|missing|blocked",
       "evidence_ref": "required for supported, else null", "note": "required for assumed"}
    ],
    "conditions": ["..."], "blockers": ["..."]
  },
  "conflicts": [
    {"id": "CF1", "claim_or_record_ids": ["R2", "R3"], "conflict": "...",
     "resolution": "kept_as_conflict|source_preferred|insufficient",
     "rationale": "...", "locators": ["..."]}
  ],
  "gaps": [{"gap": "...", "evidence": ["locator or record id"], "note": "scope / next search"}],
  "coverage": {
    "question_definition": {"status": "covered|partial|missing", "evidence": ["..."]},
    "search_coverage": {"status": "...", "evidence": ["..."]},
    "evidence_backlink": {"status": "...", "evidence": ["..."]},
    "conflict_evidence": {"status": "...", "evidence": ["..."]},
    "synthesis": {"status": "...", "evidence": ["..."]},
    "research_gap": {"status": "...", "evidence": ["..."]}
  },
  "uncertainties": ["..."],
  "limitations": ["..."],
  "status": "ok|partial|failed"
}
```

Notes:

- `covered_by` must contain record ids that exist in `records.json`.
- `not_covered_in_scope` demands the phrase "within the provided records" (or
  an equivalent scope phrase) in the statement or rationale AND a covered/partial
  `search_coverage` with evidence.
- Abstract novelty wording in the claim **statement** without an inline scope
  qualifier is rejected (`first to`, `no prior work`, `首创`, `尚无人研究`, ...).
- Prerequisites: at least 3 entries covering at least 3 categories; every case
  constraint must be addressed by some prerequisite/condition/blocker.
- `conflicts` must be non-empty when the input declares opposite/competing
  evidence.
- `evidence_matrix.json` is generated from the records + this plan; you do not
  write it by hand.
