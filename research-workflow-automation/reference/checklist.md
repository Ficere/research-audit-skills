# Pre-flight and delivery checklist

Use before writing any plan and before calling `finalize.py`. The deterministic gates cover
schema/integrity/HTTP recording; this checklist covers the task judgement the gates cannot.

## Pre-flight (before any write)

- [ ] `task.md` and all `case.json` strings read; goal, target state, required operations
      (collect/migrate/identity/alias/restore/recover/conflict) and required HTTP modes
      (pagination/filter/CSV/HTML) written into `work/automation_plan.json`.
- [ ] DB located, snapshot taken, schema/FKs/triggers/candidate tables inspected; backup
      exists (`work/backups/state_before.sqlite`) and its sha256 is recorded.
- [ ] All three sources registered: file sha256, attribution (title/authors/year/DOI),
      which target collection/record they map to. Heuristic metadata corrected if wrong.
- [ ] Local Datasette service probed; database/table names confirmed; base URL is
      organizer-local (no live external host).
- [ ] HTTP data pulled for the needed tables with pagination; filters tested; CSV and HTML
      captured; row counts cross-checked with SQLite; differences explained.
- [ ] Plan is minimal and explicit: for each op, why it is needed, which rows it touches,
      expected values, conflict policy. Dry-run when unsure.

## Operations quality

- [ ] Collection/migration: three sources attached to the target collection/records with
      provenance (source file + sha256) where the schema allows; no duplicate rows.
- [ ] Identity/alias: keep/drop choice justified by DOI/key or explainable match; all
      dependent rows repointed (creators/tags/notes/provenance counts checked); alias row
      records the dropped identity; kept row still has its identifiers.
- [ ] Restoration/recovery: deleted row restored from the real backup with original values;
      backup file and before/after hashes recorded; no hand-forged row values.
- [ ] Conflict: every conflict/failure has a status, an error and a recovery outcome in
      `failure_recovery.json`; no silent overwrite of another value; optimistic `expected`
      fields come from the actual current rows.
- [ ] Idempotency: re-running the plan either skips duplicates/no-ops or produces the same
      end state (test with a second run; verify counts and hashes).
- [ ] Transaction: atomic mode ends with `committed` true and integrity ok; rollback tests
      leave the DB hash unchanged; per_op recoveries are explicit and intentional.
- [ ] `PRAGMA integrity_check` = ok; `PRAGMA foreign_key_check` empty; `state_diff` matches
      the intended changes exactly (no accidental row loss).

## HTTP / Datasette quality

- [ ] Every required request recorded with URL, status, bytes, sha256, elapsed time;
      retries visible; failures have a kind (timeout/auth/permission/not_found/cross-origin).
- [ ] Pagination covers all pages (`partial:false`, no repeated URL).
- [ ] At least one filtered fetch with correct rows and preserved filters in summary.
- [ ] CSV export ok and row count consistent; HTML snapshot contains a table.
- [ ] Cross-origin redirects refused and reported (no data fetched from another origin).
- [ ] Page content hashes make each result reproducible; no reliance on live external data.

## Evidence, trace, honesty

- [ ] `operation_trace.jsonl` has HTTP + SQLite steps in order with before/after rows for
      writes and errors for failures.
- [ ] `workflow_result.json` states DB before/after hashes, op summary, state diff, HTTP
      fetch summary and verification result.
- [ ] `evidence_map.json` links each source file (sha256 + attribution), each HTTP page
      (URL + sha256), each DB change (before/after) and each verification query.
- [ ] `uncertainties.json` lists missing data, unresolved failures, schema changes, partial
      fetches and author/service-owner confirmations; no fabricated states.
- [ ] `result.json` has `case_id`, all `output_contract` fields, honest `status`
      (`ok|partial|failed`), limitations; unknown custom fields have real content or a stub
      listed in limitations.
- [ ] Task-required filenames/fields also exist under `/app/output` (use
      `automation_plan.json` `db_output_name` or `work/<field>.*`).

## Common mistakes to avoid

| Mistake | Correction |
|---|---|
| writing to the DB before inspecting/backing up | inspect → backup → plan → dry-run |
| deleting a duplicate without repointing children | use `merge` (auto FK repoint + alias) |
| restoring by inventing values | `restore` reads the actual backup row |
| treating HTTP 404/403 as "no rows" | failures are recorded; empty success requires a valid 200 with `rows: []` |
| following a redirect to another host | refused by the client; record it |
| ignoring filters on subsequent pages | client preserves them; verify returned rows |
| calling a live external site | only the organizer-local URL from `/input` |
| hand-editing result.json or ops_trace.json | re-run the scripts |
| dropping failed checks from `checks.json` | keep them and record the unresolved reason |
| reporting success with a partial fetch | `partial:true` → uncertainty/limitations, no ok status |
