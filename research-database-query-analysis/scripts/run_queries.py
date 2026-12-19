#!/usr/bin/env python3
"""Execute task-specific SQL read-only against work/snapshot.sqlite.

Input : work/queries.json  {"queries":[{"id":"Q1","purpose":"...","sql":"SELECT ..."}]}
Output: work/query_results.json, work/query_log.jsonl, work/all_queries.sql,
        work/query_outputs/<id>.csv

Guarantees:
  * read-only connection (sqlite3 URI mode=ro + PRAGMA query_only=ON); write/DDL
    statements are rejected before execution and logged;
  * SQL errors are captured with the SQLite message and a suggested fix
    (closest column/table names from schema.json);
  * every execution is logged (timestamp, id, sql, status, row_count, error);
  * a JOIN whose result exceeds the largest referenced table is flagged as a
    possible fan-out (missing join condition / 1:N join) and recorded as a warning.

Usage: python3 run_queries.py --work /app/work
"""
from __future__ import annotations

import argparse
import csv
import difflib
import json
import re
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditlib import read_json, write_json  # noqa: E402

WRITE_RE = re.compile(r"^\s*(INSERT|UPDATE|DELETE|REPLACE|DROP|ALTER|CREATE|ATTACH|DETACH|VACUUM|REINDEX|ANALYZE|PRAGMA\s+\w+\s*=)", re.I)
WRITE_WORDS = re.compile(r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|ATTACH|DETACH|VACUUM|REPLACE)\b", re.I)
TABLE_RE = re.compile(r"\b(?:FROM|JOIN)\s+([A-Za-z_][\w]*|\"[^\"]+\")", re.I)


def json_value(v):
    if isinstance(v, (bytes, bytearray, memoryview)):
        return "0x" + bytes(v).hex()
    return v


def suggestion_for_error(msg: str, schema: dict) -> str:
    tables = [t["table"] for t in schema.get("tables", [])]
    cols = []
    for t in schema.get("tables", []):
        for c in t["columns"]:
            cols.append(f"{t['table']}.{c['name']}")
    m = re.search(r"no such column: ([^\s]+)", msg)
    if m:
        target = m.group(1).split(".")[-1].strip('"')
        close = difflib.get_close_matches(target, [c.split(".")[-1] for c in cols], n=5, cutoff=0.5)
        return "unknown column '" + target + "'; closest existing columns: " + ", ".join(close or ["(check schema.md)"])
    m = re.search(r"no such table: ([^\s]+)", msg)
    if m:
        close = difflib.get_close_matches(m.group(1), tables, n=5, cutoff=0.4)
        return "unknown table '" + m.group(1) + "'; tables in snapshot: " + ", ".join(close or tables)
    if "syntax error" in msg:
        return "SQL syntax error; check commas, quotes and keyword order (see all_queries.sql)"
    if "ambiguous column" in msg:
        return "ambiguous column; qualify the column as table.column"
    return "inspect the SQL and schema.md; fix and re-run (attempts are logged)"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--max-rows", type=int, default=2000)
    args = ap.parse_args(argv)
    work = Path(args.work)
    schema = read_json(work / "schema.json", {}) or {}
    snap = work / "snapshot.sqlite"
    if not snap.exists():
        print("missing snapshot.sqlite; run inspect_db.py first")
        return 2
    qpath = work / "queries.json"
    queries = []
    if qpath.exists():
        data = read_json(qpath, {}) or {}
        if isinstance(data, list):
            queries = data
        elif isinstance(data, dict):
            for k in ("queries", "sql_queries", "tasks", "items"):
                if isinstance(data.get(k), list):
                    queries = data[k]
                    break
    if not queries:
        print("no queries.json (or empty); writing empty query results")
    results, log = [], []
    outdir = work / "query_outputs"
    outdir.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(f"file:{snap}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA query_only=ON")
    except sqlite3.Error:
        pass
    table_rows = {t["table"]: t.get("rows") or 0 for t in schema.get("tables", [])}

    for i, qd in enumerate(queries):
        if isinstance(qd, str):
            qd = {"id": f"Q{i+1}", "sql": qd}
        if not isinstance(qd, dict):
            continue
        qid = str(qd.get("id") or qd.get("query_id") or f"Q{i+1}")
        sql = str(qd.get("sql") or qd.get("query") or "").strip()
        purpose = str(qd.get("purpose") or qd.get("description") or "")
        rec = {"id": qid, "purpose": purpose, "sql": sql, "status": "error", "error": None,
               "columns": [], "rows": [], "row_count": 0, "truncated": False, "fanout_warning": None,
               "elapsed_ms": 0, "executed_at": datetime.now(timezone.utc).isoformat()}
        ts = time.time()
        if not sql:
            rec["error"] = "empty SQL"
        elif WRITE_RE.match(sql) or (WRITE_WORDS.search(sql) and re.match(r"^\s*WITH\b", sql) and WRITE_WORDS.search(sql)):
            rec["status"] = "rejected"
            rec["error"] = "write/DDL statement rejected: this skill runs only read-only SELECT queries on the snapshot"
        else:
            try:
                cur = conn.execute(sql)
                cols = [d[0] for d in cur.description or []]
                rows = cur.fetchall()
                rec["columns"] = cols
                rec["row_count"] = len(rows)
                rec["rows"] = [[json_value(v) for v in row] for row in rows[: args.max_rows]]
                rec["truncated"] = len(rows) > args.max_rows
                rec["status"] = "ok_empty" if len(rows) == 0 else "ok"
                # fan-out heuristic
                refs = [m.group(1).strip('"') for m in TABLE_RE.finditer(sql)]
                refs = [r for r in refs if r in table_rows]
                if "join" in sql.lower() and refs:
                    biggest = max(table_rows[r] for r in refs)
                    low = re.sub(r"\s+", " ", sql.lower())
                    cross = (" on 1=1" in low) or (" on 1 = 1" in low) or (
                        " cross join " in low and " on " not in low
                    )
                    if cross:
                        rec["fanout_warning"] = (
                            "join without an equality condition (cross join): rows are multiplied by the other table; "
                            "use a join key and aggregate the N side before joining"
                        )
                    elif len(rows) > biggest:
                        rec["fanout_warning"] = (
                            f"result rows {len(rows)} exceed the largest referenced table ({biggest}); "
                            "check the join keys and whether the N side needs aggregation before joining"
                        )
            except sqlite3.Error as exc:
                msg = str(exc)
                rec["error"] = msg
                rec["suggestion"] = suggestion_for_error(msg, schema)
        rec["elapsed_ms"] = round((time.time() - ts) * 1000, 2)
        results.append(rec)
        log.append({k: rec[k] for k in ("id", "status", "error", "row_count", "elapsed_ms", "executed_at", "fanout_warning")} | {"sql": sql})
        # CSV export
        try:
            with open(outdir / f"{re.sub(r'[^A-Za-z0-9_\\-]', '_', qid)}.csv", "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                if rec["columns"]:
                    w.writerow(rec["columns"])
                for row in rec["rows"]:
                    w.writerow(row)
        except OSError:
            pass
    conn.close()

    write_json(work / "query_results.json", {"case_id": schema.get("case_id"), "queries": results,
                                             "summary": {"total": len(results),
                                                         "ok": sum(1 for r in results if r["status"].startswith("ok")),
                                                         "rejected": sum(1 for r in results if r["status"] == "rejected"),
                                                         "error": sum(1 for r in results if r["status"] == "error")}})
    # append to query log
    with open(work / "query_log.jsonl", "a", encoding="utf-8") as fh:
        for entry in log:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    # all SQL text
    lines = [f"-- case {schema.get('case_id')}: read-only queries against work/snapshot.sqlite", ""]
    for r in results:
        lines.append(f"-- {r['id']}: {r['purpose']}")
        lines.append(f"-- status: {r['status']}  rows: {r['row_count']}" + (f"  error: {r['error']}" if r.get("error") else ""))
        lines.append(r["sql"].rstrip(";") + ";")
        lines.append("")
    (work / "all_queries.sql").write_text("\n".join(lines), encoding="utf-8")

    print(f"queries: {len(results)}  ok: {sum(1 for r in results if r['status'].startswith('ok'))}  "
          f"errors: {sum(1 for r in results if r['status'] == 'error')}  rejected: {sum(1 for r in results if r['status'] == 'rejected')}")
    for r in results:
        extra = f"  error={r['error']}" if r.get("error") else ""
        extra += f"  fanout_warning" if r.get("fanout_warning") else ""
        print(f"  {r['id']}: {r['status']} rows={r['row_count']}{extra}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
