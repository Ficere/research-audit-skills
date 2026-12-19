# Judgement rules (novelty, feasibility, conflicts, gaps)

## 1. From vague idea to a testable question

Every decomposition must make the claim falsifiable on data that could actually
be collected:

- **object**: what is being studied (corpus, material, population) with size/unit.
- **variables**: intervention/retrieval pipeline vs comparator; outcome metric;
  any moderator (e.g. corpus size).
- **comparator**: the strongest existing baseline from the records, not a strawman.
- **expected_outcome**: direction AND a threshold/margin (e.g. "+5 points F1 on
  the same 1,200-abstract held-out set").
- **falsification_condition**: the outcome that would make the claim false.
- **scope**: domain, language, task, metric, time window; explicitly excludes
  adjacent tasks (e.g. full-text QA, annotation cost).
- **testable_statement**: one sentence someone could implement and check.

## 2. Screening

- Apply the given protocol; do not invent new inclusion rules as if provided.
- Each decision has a reason tied to a rule and a record locator.
- `maybe` is for adjacent work that should still be compared for context;
  `exclude` needs a rule (e.g. different task) and the reason; `unclear` needs
  the missing information and goes into uncertainties.
- Never drop a record silently.

## 3. Comparison matrix

- Fields: task, method, data, evaluation, conclusion; use `not_reported` when
  the record truly does not state it (then note the missing field in
  limitations).
- `comparability`: `comparable` (same task/data/metric), `partially_comparable`
  (component-level or different corpus/metric), `not_comparable` (different
  outcome). The last two require `why_not`.
- `nearest_works`: identify what truly overlaps (task, method components, data)
  and what differs; "closest" should be at component level, not just topic words.

## 4. Novelty claims

- Split the proposal into independently checkable claims; a method claim and a
  data claim are judged separately.
- Type: method, data, application transfer, conclusion correction, problem
  definition, other.
- Status: covered, partially_covered, not_covered_in_scope, unclear.
- Components covered separately do **not** cover the combination: use
  `partially_covered` unless a single record evaluates the same combination on
  the same task and reports a comparable metric.
- Moving an existing method to a new domain is `application_transfer`; it is
  not a method innovation unless the method changes.
- A claim not found in the provided records is `not_covered_in_scope` with
  explicit scope wording and a covered/partial `search_coverage`; it is never
  evidence of global novelty.
- Unscoped absolute wording in the statement is a gate failure. Rewrite the
  statement (e.g. "No provided record evaluates X within the provided records")
  and mention the original wording only as a quotation, if needed.

## 5. Feasibility

- Prerequisites must cover at least three of data / compute / experiment /
  time / personnel, and address every constraint stated in the case.
- `supported` needs a resolvable evidence reference (a record field, constraint
  entry, or source block). If the support is a plan or an estimate, it is
  `assumed` with a note.
- `assumed`/`missing`/`blocked` preclude a `feasible` verdict. Use
  `conditionally_feasible` with conditions when the gap can be closed by a
  confirmation/action; `infeasible` with blockers when the core comparison is
  impossible; `undetermined` when information is insufficient.
- Each condition states who/what must be confirmed before starting.

## 6. Conflicts and gaps

- Opposite evidence: register the involved records, the conflict point, the
  resolution (kept / preferred / insufficient), the rationale, and locators.
  When records use different metrics or corpora, keep the conflict and say so;
  do not average or silently pick the convenient one.
- Gaps are relative to the provided records and must say what search/experiment
  would be needed to establish them more broadly.
- `search_coverage` is about the provided protocol and records, not a claim of
  exhaustive database search.

## 7. Uncertainty and boundaries

Separate: (a) material facts from records; (b) reasonable inferences (e.g.
comparability judgements) — mark them; (c) unknown/undetermined items. State
that only the provided records were assessed, no live global search or new
experiment was performed, and no benchmark score is claimed.
