#!/usr/bin/env python3
"""Verify the target SQLite state against task checks.

work/checks.json: {"checks": [{"id","description","query","params":[...],
                                "expect": scalar | {"equals"|"min"|"max"|"in"|"contains"|"rows"|"exists"|"min_rows"|"max_rows": ...}}]}

Always runs integrity_check and foreign_key_check, and compares table counts / schema with
work/state_before.json. Writes work/verification.json. Prints RESULT: PASS/FAIL.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ensure_dir, parse_args, read_json, sha256_file, sqlite_connect, write_json  # noqa: E402
from dbutil import row_dict, snapshot  # noqa: E402


def scalar_equal(a, b):
    if a == b:
        return True
    if a is None or b is None:
        return False
    try:
        return abs(float(a) - float(b)) < 1e-9
    except Exception:
        return str(a) == str(b)


def evaluate(conn, spec):
    query = spec.get("query")
    params = spec.get("params") or []
    if not query:
        return {"status": "fail", "error": "missing query"}
    try:
        cur = conn.execute(query, params)
        rows = [row_dict(r) if not isinstance(r, tuple) else list(r) for r in cur.fetchall()]
    except Exception as exc:
        return {"status": "fail", "error": "SQL error: %s: %s" % (type(exc).__name__, exc)}
    actual = None
    if rows:
        first = rows[0]
        if isinstance(first, dict):
            actual = first[list(first.keys())[0]]
        elif isinstance(first, (list, tuple)):
            actual = first[0] if first else None
        else:
            actual = first
    expect = spec.get("expect", "__query_only__")
    res = {"rows_returned": len(rows), "actual": actual}
    if expect == "__query_only__" or expect is None:
        res["status"] = "pass"
        return res
    if isinstance(expect, dict):
        ok = True
        reasons = []
        if "equals" in expect:
            ok = ok and scalar_equal(actual, expect["equals"])
            if not scalar_equal(actual, expect["equals"]):
                reasons.append("expected equals %r" % (expect["equals"],))
        if "min" in expect:
            try:
                ok = ok and actual is not None and float(actual) >= float(expect["min"])
            except Exception:
                ok = False
            if not ok:
                reasons.append("expected >= %r" % expect["min"])
        if "max" in expect:
            try:
                ok = ok and actual is not None and float(actual) <= float(expect["max"])
            except Exception:
                ok = False
            if not ok:
                reasons.append("expected <= %r" % expect["max"])
        if "in" in expect:
            ok = ok and any(scalar_equal(actual, x) for x in expect["in"])
            if not ok:
                reasons.append("expected in %r" % (expect["in"],))
        if "exists" in expect:
            got = len(rows) > 0
            ok = ok and got == bool(expect["exists"])
            if got != bool(expect["exists"]):
                reasons.append("expected exists=%r" % expect["exists"])
        if "contains" in expect:
            cell = str(actual) if actual is not None else ""
            if not isinstance(actual, str):
                cell = " | ".join(str(v) for r in rows[:5] for v in
                                  (r.values() if isinstance(r, dict) else r))
            got = str(expect["contains"]) in cell
            ok = ok and got
            if not got:
                reasons.append("expected to contain %r" % expect["contains"])
        if "rows" in expect:
            ok = ok and len(rows) == int(expect["rows"])
            if len(rows) != int(expect["rows"]):
                reasons.append("expected rows=%r" % expect["rows"])
        if "min_rows" in expect:
            ok = ok and len(rows) >= int(expect["min_rows"])
            if len(rows) < int(expect["min_rows"]):
                reasons.append("expected min_rows=%r" % expect["min_rows"])
        if "max_rows" in expect:
            ok = ok and len(rows) <= int(expect["max_rows"])
            if len(rows) > int(expect["max_rows"]):
                reasons.append("expected max_rows=%r" % expect["max_rows"])
        res["status"] = "pass" if ok else "fail"
        if reasons:
            res["error"] = "; ".join(reasons)
        return res
    ok = scalar_equal(actual, expect)
    res["status"] = "pass" if ok else "fail"
    if not ok:
        res["error"] = "expected %r" % (expect,)
    return res


def main():
    opts, _ = parse_args()
    work = ensure_dir(opts.get("work", "/app/work"))
    manifest = read_json(work / "input_manifest.json", {}) or {}
    db = opts.get("db")
    if not db and (work / "db_path.txt").exists():
        try:
            db = (work / "db_path.txt").read_text(encoding="utf-8").strip() or None
        except OSError:
            db = None
    if not db:
        cands = manifest.get("db_candidates") or []
        if cands:
            db = cands[0].get("abs_path") or cands[0].get("path")
    before = read_json(work / "state_before.json", {}) or {}
    if not db:
        db = before.get("path")
    if opts.get("checks"):
        checks_path = Path(opts["checks"])
        if not checks_path.is_absolute():
            checks_path = work / checks_path
    else:
        checks_path = work / "checks.json"
    raw = read_json(checks_path, None)
    specs = []
    if isinstance(raw, dict):
        specs = raw.get("checks") or []
    elif isinstance(raw, list):
        specs = raw
    report = {"db": db, "checks": [], "passed": 0, "failed": 0, "result": "FAIL",
              "integrity": None, "foreign_key_violations": [], "state_diff": [],
              "custom_checks_provided": bool(specs), "checks_file": str(checks_path)}
    if not db or not Path(db).exists():
        report["error"] = "database not found: %s" % db
        write_json(work / "verification.json", report)
        print("RESULT: FAIL (database not found)")
        return 1
    report["db_sha256"] = sha256_file(db)
    snap = snapshot(db, sample_limit=1)
    report["integrity"] = snap.get("integrity")
    conn = sqlite_connect(db, readonly=True, timeout=10)
    try:
        try:
            fk = [list(r) for r in conn.execute("PRAGMA foreign_key_check").fetchall()]
        except Exception:
            fk = []
        report["foreign_key_violations"] = fk[:50]
        report["checks"].append({"id": "integrity_check", "description": "PRAGMA integrity_check",
                                 "status": "pass" if snap.get("integrity") == "ok" else "fail",
                                 "actual": snap.get("integrity"),
                                 "error": None if snap.get("integrity") == "ok" else "integrity_check failed"})
        report["checks"].append({"id": "foreign_key_check", "description": "PRAGMA foreign_key_check empty",
                                 "status": "pass" if not fk else "fail", "actual": len(fk),
                                 "error": None if not fk else "%d foreign key violation(s)" % len(fk)})
        for i, spec in enumerate(specs):
            cid = spec.get("id") or "check_%d" % (i + 1)
            res = evaluate(conn, spec)
            rec = {"id": cid, "description": spec.get("description", ""), "query": spec.get("query"),
                   "params": spec.get("params", []), "expected": spec.get("expect"),
                   "actual": res.get("actual"), "rows_returned": res.get("rows_returned"),
                   "status": res.get("status"), "error": res.get("error")}
            report["checks"].append(rec)
    finally:
        conn.close()
    # state diff vs before
    before_tables = {t["name"]: t.get("count") for t in (before.get("tables") or [])}
    after_tables = {t["name"]: t.get("count") for t in (snap.get("tables") or [])}
    for name in sorted(set(before_tables) | set(after_tables)):
        b, a = before_tables.get(name), after_tables.get(name)
        if b != a:
            report["state_diff"].append({"table": name, "before": b, "after": a,
                                         "delta": (a - b) if isinstance(a, int) and isinstance(b, int) else None})
    report["schema_fingerprint_before"] = before.get("schema_fingerprint")
    report["schema_fingerprint_after"] = snap.get("schema_fingerprint")
    report["schema_changed"] = bool(before.get("schema_fingerprint") and
                                    before.get("schema_fingerprint") != snap.get("schema_fingerprint"))
    report["passed"] = sum(1 for c in report["checks"] if c["status"] == "pass")
    report["failed"] = sum(1 for c in report["checks"] if c["status"] != "pass")
    report["result"] = "PASS" if report["failed"] == 0 else "FAIL"
    write_json(work / "verification.json", report)
    print("RESULT: %s (%d passed, %d failed; custom=%s; schema_changed=%s)" % (
        report["result"], report["passed"], report["failed"],
        report["custom_checks_provided"], report["schema_changed"]))
    for c in report["checks"]:
        if c["status"] != "pass":
            print("  FAIL [%s] %s | actual=%r | %s" % (c["id"], c["description"], c.get("actual"),
                                                       c.get("error")))
    if not specs:
        print("  NOTE no custom checks supplied; only integrity/FK checked")
    return 0 if report["result"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
