# Examples (synthetic, not formal cases)

Everything here is synthetic and is only an interface/hand-off example. It is not a real
library, a formal evaluation case, or a submitted answer. The SQLite database is binary, so it
is **not** shipped in this skill package; `selfcheck.py` recreates it from `init_db.sql.txt` in a
temporary directory and serves it over a local Datasette-like HTTP server.

- `synthetic_case/`:
  - `case.json` / `task.md`: synthetic automation task (collect three sources, merge duplicate
    identity with alias, restore a deleted record, Datasette pagination/filter/CSV/HTML).
  - `materials/*.txt`: three synthetic "published source" text files with title/authors/year/DOI
    headers (not real papers).
  - `init_db.sql.txt`: schema + initial rows of the synthetic Zotero-like library
    (`collections`, `items`, `creators`, `item_aliases`, `provenance`).
  - `ops_plan.json` / `checks.json`: the operations and verification queries used by the
    self-check.
- `example_work/`: selected intermediate records from a run (`source_registry.json`,
  `ops_trace.json`).
- `example_output/`: text artifacts produced by `finalize.py` for the synthetic run
  (`result.json`, `workflow_result.json`, `workflow_report.md`, `operation_trace.jsonl.txt`/`operation_trace.md`,
  `failure_recovery.json`, `evidence_map.json`, `uncertainties.json`, `verification.json`,
  `state_after.json`, `http/items/records.json|table.csv|page_001.html|fetch_summary.json`).
  `result.json` has `case_id=SELF-AUTO-01`, `status=ok`; the binary `workflow_state.sqlite`
  is not included — run the self-check to reproduce it.

Reproduce the whole self-check (local HTTP server + SQLite DB + 73 checks):

```bash
python3 ../scripts/selfcheck.py --base /tmp/auto-selfcheck --keep
# RESULT: PASS (73/73 checks)
```

The self-check also exercises the failure paths (cross-origin redirect, timeout, 403, 404,
missing table, atomic rollback, per_op recovery, dry-run, no database/unreachable service,
task-only input), so its `failure_recovery.json` intentionally contains those recorded
failures even though the final status is `ok`.
