# Workflow patterns: collection, migration, identity/alias, restoration, recovery, conflict

Read the task statement first. The three fixed cases share this shape: three actual published
sources with retained files, an actual initial SQLite target, transactional operations on that
target, and an organizer-local Datasette target that must be queried over HTTP with
pagination/filter/CSV/HTML. **Only use the inputs and URLs given in `/input`** — never call
live external services, never assume a Bohrium/remote scientific-space endpoint.

## 0. Always start with observation

1. `discover_input.py` → where is the DB, which URLs are local services, what is the contract.
2. `inspect_db.py` → schema, counts, FKs, triggers, candidate tables; consistent read-only
   backup at `work/backups/state_before.sqlite`; `state_before.json`.
3. `source_registry.py` → sha256 + attribution hints for the retained source files.
4. `datasette_client.py probe` → root, database list, tables, versions; all requests traced.

Write `work/automation_plan.json` before mutating anything: goal, target tables/columns, the
three sources and where they should end up, expected end-state checks, service base URLs,
and the backup/rollback strategy. Then use `datasette_client.py fetch` to pull the table(s)
needed for collection/migration decisions (pagination + filters + CSV + HTML) and compare
HTTP rows against SQLite before planning writes.

## 1. Collection / migration

Typical tasks: "add the three published sources to collection X with provenance", "migrate
records from an old table/collection to a new one, keeping identity", "normalize fields".

- Resolve the target collection row first (`SELECT`), create it only if the task says to and
  it does not exist (insert with `conflict_keys` and `on_conflict: fail` or `ignore`).
- Insert records with explicit values from the source registry / inspected HTTP records.
  Use `conflict_keys` (`key`, `doi`, or the table's natural key) and `on_conflict`:
  `fail` to surface an unexpected duplicate, `ignore` for idempotent re-runs, `update` to
  enrich an existing record.
- Add provenance rows linking each new record to source file + sha256 (from
  `source_registry.json`) when a provenance/attribution table exists. Never fabricate a
  source hash; use the registry value.
- Migration between tables/collections: prefer `insert ... on_conflict: fail` + `update`
  of the old rows or collection FK, then mark old rows (`migrated=1`, `merged_into=…`) or
  delete them only if the task asks; keep a `change` record in provenance if available.
- Unknown schema/column → the op fails with "unknown column"; inspect and fix the plan
  instead of bypassing with blind SQL. `exec` is allowed but must be explicit, minimal, and
  verified; prefer structured ops so before/after are captured.
- `PRAGMA foreign_keys=ON` + `defer_foreign_keys=ON` are set by `apply_ops.py`; a bad FK
  blocks the transaction and is recorded as a conflict.

## 2. Identity merge and alias

Typical tasks: "merge the duplicate identity into the canonical record and keep an alias",
"unify author identities / duplicates across sources".

- Find candidate pairs via exact identifiers (DOI, key, UUID) and explainable fuzzy
  matches (normalised title + year + first author). Never merge on title alone. Record the
  match reason in the alias/provenance row or `alias.reason`.
- `merge` op: `keep` and `drop` are `{table, where}` (each must match exactly one row).
  - Relationships are repointed automatically: for every table whose `PRAGMA
    foreign_key_list` points at the kept table, rows referencing the dropped key are
    updated to the kept key. Add explicit `refs: [{table, fk, to?}]` for unconstrained
    linking tables that have no declared FK.
  - The dropped row is deleted after repointing. The kept row keeps its identifiers.
  - `alias: {table, values}` inserts an alias/merge record; values support templates
    `{keep.<col>}`, `{drop.<col>}`, `{keep_pk}`, `{drop_pk}` (resolved from the actual rows).
  - Idempotent: if the drop row is already absent → `skipped_no_match`; if keep/drop are the
    same row → skipped.
  - Ambiguity (multiple keep/drop rows) → `conflict`, transaction handles it (rollback in
    atomic mode; savepoint rollback in per_op).
- Do not delete creators/tags/aliases attached to the kept identity. Keep alias rows as
  evidence of the merge and never reuse the dropped key for a different work.
- If identity tables exist (e.g. `authors`, `creator_aliases`), apply the same pattern to
  them; the merge op is table-agnostic.

## 3. Restoration and recovery

Typical tasks: "restore the record deleted by the failed migration", "recover the target to
its pre-operation state after an error", "make the operation resumable".

- `inspect_db.py` creates `work/backups/state_before.sqlite`; `apply_ops.py` also creates
  `work/backups/before_ops.sqlite` before every run. Both are consistent SQLite backups
  (online backup API), not raw file copies.
- `restore` op: `{op: restore, table, where, from_backup?}` reads the matching row from the
  pre-ops backup (default `state_before.sqlite`) and re-inserts it if absent, or updates
  the existing row with restored values. Status `restored`; idempotent on re-run.
- Full rollback: use `--mode atomic` (any failed/conflicting op rolls back the whole
  transaction) — verify `committed: false` / `rolled_back: true` and that DB sha256 is
  unchanged. Full restore from backup: `cp work/backups/state_before.sqlite <db>` is a
  last-resort recovery; record it in `journal.jsonl` if used (prefer the structured ops).
- Partial recovery: `--mode per_op` lets valid ops commit while failed ops roll back to
  their savepoint; the failed op stays in `ops_trace.json` with status/conflict, and the
  remaining ops continue. Use for independent operations; do not use it to hide a failed
  critical step.
- Timeouts/network failures: the HTTP client retries only retryable failures (timeouts,
  connection errors, 429/5xx); retries and final outcome are in `http_trace.jsonl`.
  Database locks: `busy_timeout` is 15 s; if still locked, the transaction fails cleanly
  and is recorded — do not loop blindly.
- After recovery run `verify_ops.py` and compare state before/after (`workflow_result.json`
  `state_diff`, hashes, integrity, FK check).

## 4. Conflict handling

| Conflict | Where detected | Default | Options |
|---|---|---|---|
| duplicate natural key/DOI on insert | `conflict_keys` lookup or UNIQUE constraint | `conflict` (fail) | `on_conflict: ignore` (skip, idempotent) or `update` (enrich existing) |
| optimistic version/field mismatch | `expected` on update/delete | `conflict`, op not applied | fix expectations from current `SELECT`; do not overwrite blindly |
| update/delete matched nothing | `where` | `update` fails; `delete` skips | `on_no_match: skip|fail` |
| merge ambiguity | `keep`/`drop` match count | `conflict` | narrow `where` to a single row; inspect via HTTP/DB |
| FK/UNIQUE violation at delete/insert | SQLite | `conflict`; atomic rollback | repoint dependents first (merge does this), then retry |
| several rows matched by update | `fetch_rows` | all matched rows updated after `expected` check | narrow `where`; record count in trace |
| HTTP 401/403 | HTTP client | stop, `auth_required`/`permission_denied` | do not retry; report required credential/role; continue other work |
| HTTP 404 / schema change | HTTP client / JSON columns | `not_found` / `schema_change` | check table/column names from `probe`; re-fetch with correct names; log gap |
| cross-origin redirect | HTTP client | refused (`cross_origin_redirect`) | do not follow outside organizer-local origin; report URL |
| timeout / connection refused | HTTP client | retry (retries default 1), then record | continue local DB work; record unresolved; retry once manually if service recovers |
| partial pagination | fetch | `partial: true` | re-run with larger `--max-pages`, or fetch by filter slices; do not treat partial as complete |

Every conflict/failure must end up in `failure_recovery.json` (with recovered true/false and
what was done) and, if it affects the result, in `uncertainties.json`; never edit the target
to make a check pass and never silently drop a failure.

## 5. Datasette HTTP requirements

The task explicitly requires HTTP pagination, filter, CSV and HTML. For each required table:

```bash
python3 "$SKILL/scripts/datasette_client.py" probe --base-url "$BASE" --work "$W"
python3 "$SKILL/scripts/datasette_client.py" fetch --base-url "$BASE" --work "$W" \
  --database "$DB" --table "$TABLE" --out "$W/http/$TABLE" --size 50 --max-pages 50 \
  --filter "collection_id__exact=1"
```

`fetch` writes (under `--out`): `raw/page_NNN.json` (each raw page), `records.json`
(normalized rows + columns + pages + failures), `table.csv` (real CSV endpoint or fallback
marked as such), `page_001.html`, `fetch_summary.json`, and appends to `work/http_trace.jsonl`.
Use `records.json` (not raw page files) for decision-making; use CSV/HTML existence and row
counts in verification.

## 6. Verification (task-specific checks)

Write `work/checks.json` from the task's target state before finalize. Each check is a real
SQL query with a declarative expectation; the auto checks (`integrity_check`,
`foreign_key_check`) always run. Typical checks:

- each of the three sources is present exactly once (by DOI/key) and attached to the target
  collection;
- duplicate identities are gone, alias rows exist, dependent rows (creators/tags/notes/
  provenance) reference the kept id (count invariant: total rows unchanged after merge
  except intended deletes);
- restored row matches its backup values;
- no duplicate DOI remains; required field values (title/year/collection/status) exact;
- after-state counts equal expected before + inserts − deletes − merges.

A check that you cannot satisfy because the input lacks the table should be recorded as an
unresolved uncertainty, not deleted from the checks file.

## 7. Finalize and contract

```bash
python3 "$SKILL/scripts/verify_ops.py" --work "$W"
python3 "$SKILL/scripts/finalize.py" --input "$I" --work "$W" --output "$O"
```

`finalize` copies the final DB, writes state before/after, merges HTTP + SQLite + journal
steps into `operation_trace.jsonl`, writes `failure_recovery.json`, `evidence_map.json`,
`uncertainties.json`, `workflow_result.json`, `workflow_report.md` and `result.json` with
every `output_contract` field (unchanged contract fields become stubs listed in
`limitations` — supply `work/contract_values.json` or `work/<field>.*` for custom fields).
