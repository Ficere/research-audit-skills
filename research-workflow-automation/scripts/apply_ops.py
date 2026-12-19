#!/usr/bin/env python3
"""Apply a transactional operations plan to the SQLite target and record every step.

Plan (work/ops_plan.json): a list or {"operations": [...]} of operations:

  insert   {op, table, values, conflict_keys?, on_conflict: fail|ignore|update}
  upsert   {op, table, keys, values}
  update   {op, table, where, set, expected?, on_no_match: fail|skip}
  delete   {op, table, where, expected?, on_no_match: fail|skip}
  merge    {op, keep:{table,where}, drop:{table,where}, refs?:[{table,fk,to?}],
            alias?:{table,values}}      # identity merge: repoint FKs, delete drop, optional alias
  restore  {op, table, where, from_backup?}  # restore a row from the pre-ops backup
  exec     {op, sql, params?}          # raw SQL escape hatch

Modes: --mode atomic (default; any failure/conflict rolls back the whole transaction) or
--mode per_op (SAVEPOINT per op; failed ops roll back alone and the rest continue).
--dry-run executes then rolls back (useful to validate a plan).
Records before/after rows, status, conflicts, retries; writes work/ops_trace.json.
"""
from __future__ import annotations

import json
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (ensure_dir, now_iso, parse_args, read_json, sha256_file, sqlite_connect,  # noqa: E402
                    write_json)
from dbutil import backup_db, foreign_keys, pk_columns, row_dict, table_info  # noqa: E402

WRITE_STATUS = {"applied", "updated_duplicate", "restored", "merged"}


class OpError(Exception):
    def __init__(self, kind, message):
        super().__init__(message)
        self.kind = kind


def q(name):
    return '"' + str(name).replace('"', '""') + '"'


def columns_of(conn, table):
    return [c["name"] for c in table_info(conn, table)]


def table_exists(conn, table):
    row = conn.execute("SELECT 1 FROM sqlite_master WHERE type IN ('table','view') AND name=?",
                       (table,)).fetchone()
    return row is not None


def where_sql(where):
    if not isinstance(where, dict) or not where:
        raise OpError("failed", "where clause must be a non-empty object")
    parts, params = [], []
    for k, v in where.items():
        if v is None:
            parts.append("%s IS NULL" % q(k))
        else:
            parts.append("%s = ?" % q(k))
            params.append(v)
    return " AND ".join(parts), params


def fetch_rows(conn, table, where):
    clause, params = where_sql(where)
    rows = conn.execute("SELECT * FROM %s WHERE %s" % (q(table), clause), params).fetchall()
    return [row_dict(r) for r in rows]


def check_columns(conn, table, values):
    if not isinstance(values, dict) or not values:
        raise OpError("failed", "values must be a non-empty object")
    cols = set(columns_of(conn, table))
    if not cols:
        raise OpError("failed", "table %r does not exist or has no columns" % table)
    unknown = [k for k in values if k not in cols]
    if unknown:
        raise OpError("failed", "unknown column(s) %s for table %r (schema: %s)" % (
            unknown, table, sorted(cols)))
    return cols


def vals_equal(a, b):
    if a == b:
        return True
    if a is None or b is None:
        return False
    if isinstance(a, bool) or isinstance(b, bool):
        return str(a).lower() == str(b).lower()
    try:
        return abs(float(a) - float(b)) < 1e-9
    except Exception:
        return str(a) == str(b)


def check_expected(row, expected):
    for k, v in (expected or {}).items():
        if k not in row:
            raise OpError("conflict", "expected column %r not in row" % k)
        if not vals_equal(row[k], v):
            raise OpError("conflict", "expected %s=%r but row has %r" % (k, v, row[k]))


def resolve_template(value, keep_row, drop_row):
    if not isinstance(value, str):
        return value
    out = value
    for prefix, row in (("keep", keep_row), ("drop", drop_row)):
        out = out.replace("{%s_pk}" % prefix, str(next(iter(row.values())) if row else ""))
        for k, v in (row or {}).items():
            out = out.replace("{%s.%s}" % (prefix, k), "" if v is None else str(v))
    return out


def do_insert(conn, op, status_override=None):
    table = op.get("table")
    values = op.get("values") or {}
    if not table or not table_exists(conn, table):
        raise OpError("failed", "table %r does not exist" % table)
    check_columns(conn, table, values)
    ckeys = op.get("conflict_keys") or op.get("keys") or []
    policy = (op.get("on_conflict") or ("update" if op.get("op") == "upsert" else "fail")).lower()
    if op.get("op") == "upsert" and not ckeys:
        raise OpError("failed", "upsert requires keys/conflict_keys")
    existing = []
    if ckeys:
        where = {k: values.get(k) for k in ckeys}
        existing = fetch_rows(conn, table, where)
    if existing:
        if policy == "fail":
            raise OpError("conflict", "row already exists by %s=%s" % (ckeys, {k: values.get(k) for k in ckeys}))
        if policy == "ignore":
            return {"status": "skipped_duplicate", "before": existing[:3], "after": existing[:3],
                    "detail": "duplicate by %s; left unchanged" % ckeys}
        if policy == "update":
            sets = ", ".join("%s = ?" % q(k) for k in values)
            clause, params = where_sql({k: values.get(k) for k in ckeys})
            conn.execute("UPDATE %s SET %s WHERE %s" % (q(table), sets, clause),
                         list(values.values()) + params)
            after = fetch_rows(conn, table, {k: values.get(k) for k in ckeys})
            return {"status": "updated_duplicate", "before": existing[:3], "after": after[:3],
                    "detail": "duplicate by %s updated" % ckeys}
        raise OpError("failed", "unknown on_conflict policy %r" % policy)
    cols = list(values.keys())
    try:
        cur = conn.execute("INSERT INTO %s (%s) VALUES (%s)" % (
            q(table), ", ".join(q(c) for c in cols), ", ".join("?" for _ in cols)),
            [values[c] for c in cols])
    except sqlite3.IntegrityError as exc:
        if policy == "ignore":
            return {"status": "skipped_duplicate", "before": [], "after": [],
                    "detail": "integrity conflict ignored: %s" % exc}
        raise OpError("conflict", "insert violated a constraint: %s" % exc)
    pks = pk_columns(conn, table)
    if pks and all(pk in values for pk in pks):
        after = fetch_rows(conn, table, {pk: values[pk] for pk in pks})
    else:
        after = [row_dict(r) for r in conn.execute(
            "SELECT * FROM %s WHERE rowid = ?" % q(table), (cur.lastrowid,)).fetchall()]
    return {"status": "applied", "before": [], "after": after[:3], "detail": "inserted"}


def do_update(conn, op):
    table = op.get("table")
    values = op.get("set") or op.get("values") or {}
    where = op.get("where")
    if not table or not table_exists(conn, table):
        raise OpError("failed", "table %r does not exist" % table)
    cols = check_columns(conn, table, values)
    matched = fetch_rows(conn, table, where)
    if not matched:
        if (op.get("on_no_match") or "fail").lower() == "skip":
            return {"status": "skipped_no_match", "before": [], "after": [],
                    "detail": "no row matched where"}
        raise OpError("no_match", "no row matched where %s" % where)
    for row in matched:
        check_expected(row, op.get("expected"))
    sets = ", ".join("%s = ?" % q(k) for k in values)
    clause, params = where_sql(where)
    conn.execute("UPDATE %s SET %s WHERE %s" % (q(table), sets, clause),
                 list(values.values()) + params)
    after = fetch_rows(conn, table, where)
    return {"status": "applied", "before": matched[:5], "after": after[:5],
            "detail": "updated %d row(s)" % len(matched)}


def do_delete(conn, op):
    table = op.get("table")
    where = op.get("where")
    if not table or not table_exists(conn, table):
        raise OpError("failed", "table %r does not exist" % table)
    matched = fetch_rows(conn, table, where)
    if not matched:
        if (op.get("on_no_match") or "skip").lower() == "fail":
            raise OpError("no_match", "no row matched where %s" % where)
        return {"status": "skipped_no_match", "before": [], "after": [],
                "detail": "no row matched where"}
    for row in matched:
        check_expected(row, op.get("expected"))
    clause, params = where_sql(where)
    try:
        conn.execute("DELETE FROM %s WHERE %s" % (q(table), clause), params)
    except sqlite3.IntegrityError as exc:
        raise OpError("conflict", "delete violated a constraint: %s" % exc)
    return {"status": "applied", "before": matched[:5], "after": [],
            "detail": "deleted %d row(s)" % len(matched)}


def do_restore(conn, op, work):
    table = op.get("table")
    where = op.get("where")
    if not table or not table_exists(conn, table):
        raise OpError("failed", "table %r does not exist" % table)
    if op.get("from_backup"):
        bp = Path(op["from_backup"])
        if not bp.is_absolute():
            bp = work / bp
    else:
        bp = work / "backups" / "state_before.sqlite"
    if not bp.exists():
        raise OpError("failed", "backup database not found: %s" % bp)
    bconn = sqlite_connect(bp, readonly=True, timeout=5)
    try:
        if not table_exists(bconn, table):
            raise OpError("failed", "table %r not in backup" % table)
        clause, params = where_sql(where)
        rows = bconn.execute("SELECT * FROM %s WHERE %s" % (q(table), clause), params).fetchall()
        if not rows:
            raise OpError("no_match", "no row in backup matched where %s" % where)
        bcols = columns_of(bconn, table)
        restored = row_dict(rows[0])
    finally:
        bconn.close()
    tcols = set(columns_of(conn, table))
    values = {k: restored[k] for k in bcols if k in tcols}
    existing = fetch_rows(conn, table, where)
    pks = pk_columns(conn, table)
    if existing:
        key_where = {pk: restored[pk] for pk in pks if pk in restored and restored[pk] is not None}
        if not key_where:
            key_where = where
        sets = ", ".join("%s = ?" % q(k) for k in values)
        clause, params = where_sql(key_where)
        conn.execute("UPDATE %s SET %s WHERE %s" % (q(table), sets, clause),
                     list(values.values()) + params)
        after = fetch_rows(conn, table, key_where)
        return {"status": "restored", "before": existing[:3], "after": after[:3],
                "detail": "existing row restored from %s" % bp.name, "backup": str(bp)}
    cols = list(values.keys())
    try:
        conn.execute("INSERT INTO %s (%s) VALUES (%s)" % (
            q(table), ", ".join(q(c) for c in cols), ", ".join("?" for _ in cols)),
            [values[c] for c in cols])
    except sqlite3.IntegrityError as exc:
        raise OpError("conflict", "restore insert violated a constraint: %s" % exc)
    after = fetch_rows(conn, table, where)
    return {"status": "restored", "before": [], "after": after[:3],
            "detail": "row re-inserted from %s" % bp.name, "backup": str(bp)}


def do_merge(conn, op, work):
    keep = op.get("keep") or {}
    drop = op.get("drop") or {}
    if not keep.get("table") or not drop.get("table"):
        raise OpError("failed", "merge requires keep.table and drop.table")
    if keep["table"] != drop["table"]:
        raise OpError("failed", "merge keep/drop must be in the same table")
    table = keep["table"]
    if not table_exists(conn, table):
        raise OpError("failed", "table %r does not exist" % table)
    keeps = fetch_rows(conn, table, keep.get("where"))
    if len(keeps) != 1:
        raise OpError("conflict" if len(keeps) > 1 else "no_match",
                      "keep matched %d row(s) (expected exactly 1)" % len(keeps))
    drops = fetch_rows(conn, table, drop.get("where"))
    if not drops:
        return {"status": "skipped_no_match", "before": [], "after": [],
                "detail": "drop row already absent (idempotent)"}
    if len(drops) > 1:
        raise OpError("conflict", "drop matched %d rows (expected 1)" % len(drops))
    keep_row, drop_row = keeps[0], drops[0]
    pks = pk_columns(conn, table) or [next(iter(keep_row.keys()))]
    if all(keep_row.get(pk) == drop_row.get(pk) for pk in pks):
        return {"status": "skipped_no_match", "before": [keep_row, drop_row],
                "after": [keep_row], "detail": "keep and drop are the same row"}
    if any(keep_row.get(pk) is None for pk in pks):
        raise OpError("failed", "keep row has no primary key value: %s" % pks)
    repointed = []
    # auto-detect declared foreign keys pointing at this table
    all_tables = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    refs = []
    for t in all_tables:
        for fk in foreign_keys(conn, t):
            if fk.get("table") == table:
                refs.append({"table": t, "fk": fk.get("from"), "to": fk.get("to") or pks[0]})
    refs.extend(op.get("refs") or [])
    seen = set()
    for ref in refs:
        t, fk, to = ref.get("table"), ref.get("fk"), ref.get("to") or pks[0]
        if not (t and fk) or (t, fk) in seen or t == table and False:
            continue
        seen.add((t, fk))
        if not table_exists(conn, t):
            raise OpError("failed", "referencing table %r does not exist" % t)
        if fk not in columns_of(conn, t):
            raise OpError("failed", "referencing column %s.%s does not exist" % (t, fk))
        if to not in drop_row or to not in keep_row:
            raise OpError("failed", "join column %r missing in keep/drop row" % to)
        cur = conn.execute("UPDATE %s SET %s = ? WHERE %s = ?" % (q(t), q(fk), q(fk)),
                           (keep_row[to], drop_row[to]))
        if cur.rowcount:
            repointed.append({"table": t, "fk": fk, "rows": cur.rowcount,
                              "from": drop_row[to], "to": keep_row[to]})
    # delete the drop row
    drop_where = {pk: drop_row.get(pk) for pk in pks}
    clause, params = where_sql(drop_where)
    try:
        conn.execute("DELETE FROM %s WHERE %s" % (q(table), clause), params)
    except sqlite3.IntegrityError as exc:
        raise OpError("conflict", "deleting merged row violated a constraint: %s" % exc)
    aliases = []
    alias = op.get("alias")
    if alias and alias.get("table"):
        at = alias["table"]
        if not table_exists(conn, at):
            raise OpError("failed", "alias table %r does not exist" % at)
        avals = {k: resolve_template(v, keep_row, drop_row) for k, v in (alias.get("values") or {}).items()}
        check_columns(conn, at, avals)
        acols = list(avals.keys())
        conn.execute("INSERT INTO %s (%s) VALUES (%s)" % (
            q(at), ", ".join(q(c) for c in acols), ", ".join("?" for _ in acols)),
            [avals[c] for c in acols])
        aliases.append({"table": at, "values": avals})
    after = fetch_rows(conn, table, {pk: keep_row.get(pk) for pk in pks})
    return {"status": "merged", "before": [keep_row, drop_row], "after": after[:2],
            "repointed": repointed, "aliases": aliases,
            "detail": "merged drop row into keep row and repointed %d reference group(s)" % len(repointed)}


def do_exec(conn, op):
    sql = op.get("sql")
    if not sql:
        raise OpError("failed", "exec requires sql")
    params = op.get("params") or []
    try:
        cur = conn.execute(sql, params)
        rows = []
        if cur.description:
            rows = [row_dict(r) for r in cur.fetchmany(20)]
        return {"status": "applied", "before": [], "after": rows,
                "detail": "exec rows_affected=%s" % (cur.rowcount,)}
    except sqlite3.Error as exc:
        raise OpError("failed", "exec failed: %s" % exc)


def apply_one(conn, op, work):
    kind = (op.get("op") or op.get("action") or "").lower()
    if kind == "insert":
        return do_insert(conn, op)
    if kind == "upsert":
        op2 = dict(op, op="upsert")
        return do_insert(conn, op2)
    if kind == "update":
        return do_update(conn, op)
    if kind == "delete":
        return do_delete(conn, op)
    if kind == "restore":
        return do_restore(conn, op, work)
    if kind == "merge":
        return do_merge(conn, op, work)
    if kind == "exec":
        return do_exec(conn, op)
    if kind == "note":
        return {"status": "noted", "before": [], "after": [], "detail": op.get("text", "")}
    raise OpError("failed", "unknown op type %r" % kind)


def main():
    opts, _ = parse_args()
    work = ensure_dir(opts.get("work", "/app/work"))
    db = opts.get("db")
    manifest = read_json(work / "input_manifest.json", {}) or {}
    if not db and (work / "db_path.txt").exists():
        try:
            db = (work / "db_path.txt").read_text(encoding="utf-8").strip() or None
        except OSError:
            db = None
    if not db and (work / "state_before.json").exists():
        db = (read_json(work / "state_before.json", {}) or {}).get("path")
    if not db:
        cands = manifest.get("db_candidates") or []
        if cands:
            db = cands[0].get("abs_path") or cands[0].get("path")
    if not db or not Path(db).exists():
        trace = {"db": db, "plan_file": str(work / "ops_plan.json"), "mode": "atomic", "dry_run": False,
                 "started_at": now_iso(), "finished_at": now_iso(), "committed": False,
                 "rolled_back": False, "aborted": True, "operations": [],
                 "summary": {"total": 0, "applied": 0, "skipped": 0, "conflict": 0, "failed": 1,
                             "rolled_back": 0, "noted": 0},
                 "state": {"before_sha256": None, "after_sha256": None, "changed": False,
                           "integrity_check": None, "foreign_key_violations": [], "backup": None},
                 "error": "no SQLite database found (--db or /input)"}
        write_json(work / "ops_trace.json", trace)
        print("OPS total=0 applied=0 skipped=0 conflict=0 failed=1 committed=False dry_run=False (no database)")
        return 0
    if opts.get("plan"):
        plan_path = Path(opts["plan"])
        if not plan_path.is_absolute():
            plan_path = work / plan_path
    else:
        plan_path = work / "ops_plan.json"
    raw = read_json(plan_path, None)
    if raw is None:
        print("ERROR: ops plan not found: %s" % plan_path)
        return 2
    if isinstance(raw, dict):
        ops = raw.get("operations") or raw.get("ops") or []
        meta = {k: v for k, v in raw.items() if k not in ("operations", "ops")}
    elif isinstance(raw, list):
        ops, meta = raw, {}
    else:
        print("ERROR: ops plan must be a list or {operations:[...]}")
        return 2
    mode = (opts.get("mode") or meta.get("mode") or "atomic").lower()
    dry_run = bool(opts.get("dry-run") or opts.get("dry_run") or meta.get("dry_run"))
    target = Path(db)
    if not target.exists():
        print("ERROR: database not found: %s" % target)
        return 2
    backup = work / "backups" / "before_ops.sqlite"
    try:
        backup_db(target, backup)
    except Exception as exc:
        print("WARN backup before ops failed: %s" % exc)
    before_sha = sha256_file(target)
    conn = sqlite_connect(target, readonly=False, timeout=15)
    conn.isolation_level = None
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA defer_foreign_keys = ON")
    results, aborted = [], False
    started = now_iso()
    try:
        conn.execute("BEGIN IMMEDIATE")
        for i, op in enumerate(ops):
            res = {"index": i, "op": op.get("op") or op.get("action"), "table": op.get("table") or
                   (op.get("keep") or {}).get("table") or op.get("alias", {}).get("table"),
                   "target": op.get("where") or op.get("values") or op.get("keep", {}).get("where")}
            sp = "sp_%d" % i
            try:
                conn.execute("SAVEPOINT %s" % sp)
                out = apply_one(conn, op, work)
                conn.execute("RELEASE %s" % sp)
                res.update(out)
            except OpError as exc:
                try:
                    conn.execute("ROLLBACK TO %s" % sp)
                    conn.execute("RELEASE %s" % sp)
                except sqlite3.Error:
                    pass
                res.update({"status": exc.kind, "error": str(exc), "before": [], "after": []})
                results.append(res)
                if mode == "atomic":
                    aborted = True
                    break
                continue
            except Exception as exc:
                try:
                    conn.execute("ROLLBACK TO %s" % sp)
                    conn.execute("RELEASE %s" % sp)
                except sqlite3.Error:
                    pass
                res.update({"status": "failed", "error": "%s: %s" % (type(exc).__name__, exc),
                            "before": [], "after": []})
                results.append(res)
                if mode == "atomic":
                    aborted = True
                    break
                continue
            results.append(res)
        if mode == "atomic" and len(results) < len(ops):
            for i in range(len(results), len(ops)):
                results.append({"index": i, "op": ops[i].get("op") or ops[i].get("action"),
                                "table": ops[i].get("table"), "status": "not_run",
                                "before": [], "after": [],
                                "detail": "transaction aborted by an earlier failure"})
        if aborted or dry_run:
            conn.execute("ROLLBACK")
            rolled_back = True
            committed = False
        else:
            conn.execute("COMMIT")
            rolled_back = False
            committed = True
    except Exception as exc:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        committed, rolled_back = False, True
        results.append({"index": len(results), "op": "transaction", "status": "failed",
                        "error": "%s: %s" % (type(exc).__name__, exc), "before": [], "after": []})
    integrity, fk_violations = None, []
    try:
        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        fk_violations = [list(r) for r in conn.execute("PRAGMA foreign_key_check").fetchall()][:20]
    except Exception:
        pass
    conn.close()
    after_sha = sha256_file(target)
    for r in results:
        if committed and r.get("status") in WRITE_STATUS:
            pass
        elif not committed and not dry_run and r.get("status") in WRITE_STATUS:
            r["status_before_rollback"] = r["status"]
            r["status"] = "rolled_back"
    summary = {"total": len(ops), "applied": 0, "skipped": 0, "conflict": 0, "failed": 0,
               "rolled_back": 0, "noted": 0, "not_run": 0}
    for r in results:
        st = r.get("status", "")
        if st in WRITE_STATUS:
            summary["applied"] += 1
        elif st.startswith("skipped") or st == "noted":
            summary["skipped"] += 1
        elif st == "conflict":
            summary["conflict"] += 1
        elif st == "rolled_back":
            summary["rolled_back"] += 1
        elif st == "not_run":
            summary["not_run"] += 1
        else:
            summary["failed"] += 1
    trace = {"db": str(target), "plan_file": str(plan_path), "mode": mode, "dry_run": dry_run,
             "description": meta.get("description", ""), "started_at": started,
             "finished_at": now_iso(), "committed": committed, "rolled_back": rolled_back,
             "aborted": aborted, "operations": results, "summary": summary,
             "state": {"before_sha256": before_sha, "after_sha256": after_sha,
                       "changed": before_sha != after_sha, "integrity_check": integrity,
                       "foreign_key_violations": fk_violations,
                       "backup": str(backup) if backup.exists() else None}}
    write_json(work / "ops_trace.json", trace)
    print("OPS total=%d applied=%d skipped=%d conflict=%d failed=%d rolled_back=%d committed=%s dry_run=%s integrity=%s fk_violations=%d" % (
        summary["total"], summary["applied"], summary["skipped"], summary["conflict"],
        summary["failed"], summary["rolled_back"], committed, dry_run, integrity,
        len(fk_violations)))
    for r in results:
        if r.get("status") not in WRITE_STATUS and r.get("status") not in ("skipped_duplicate", "skipped_no_match", "noted"):
            print("  OP[%s] %s %s: %s" % (r.get("index"), r.get("op"), r.get("status"), r.get("error", "")[:200]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
