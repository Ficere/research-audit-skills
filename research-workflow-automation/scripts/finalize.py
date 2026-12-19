#!/usr/bin/env python3
"""Assemble /app/output for the automation skill. Always writes result.json with every
output_contract field, even when the DB/service is missing or steps failed.

Outputs: workflow_state.sqlite (copy of the final target), state_after.json,
workflow_result.json, workflow_report.md, operation_trace.jsonl, operation_trace.md,
failure_recovery.json, evidence_map.json, uncertainties.json, verification.json, result.json.
"""
from __future__ import annotations

import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (ensure_dir, now_iso, parse_args, read_json, read_jsonl, sha256_file,  # noqa: E402
                    write_json, write_text)
from dbutil import backup_db, snapshot  # noqa: E402

SKILL_NAME = "research-workflow-automation"
SKILL_VERSION = "1.0.0"
KNOWN_MAP = {
    "workflow_result": "workflow_result.json",
    "result": "workflow_result.json",
    "state": "workflow_result.json",
    "target_state": "workflow_result.json",
    "summary": "workflow_result.json",
    "operation_trace": "operation_trace.jsonl",
    "trace": "operation_trace.jsonl",
    "operation_log": "operation_trace.jsonl",
    "log": "operation_trace.jsonl",
    "failure_recovery": "failure_recovery.json",
    "failures": "failure_recovery.json",
    "recovery": "failure_recovery.json",
    "evidence_map": "evidence_map.json",
    "evidence": "evidence_map.json",
    "sources": "evidence_map.json",
    "source_registry": "evidence_map.json",
    "uncertainties": "uncertainties.json",
    "verification": "verification.json",
    "checks": "verification.json",
    "deliverable": "workflow_report.md",
    "report": "workflow_report.md",
    "workflow_report": "workflow_report.md",
    "output": "workflow_report.md",
    "database": "workflow_state.sqlite",
    "db": "workflow_state.sqlite",
    "sqlite": "workflow_state.sqlite",
    "library": "workflow_state.sqlite",
    "library_sqlite": "workflow_state.sqlite",
}


def safe_name(name):
    import re
    return re.sub(r"[^A-Za-z0-9._-]+", "_", str(name)).strip("._") or "field"


def load_items(path, keys):
    data = read_json(path, None)
    if data is None:
        return []
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for k in keys:
            if isinstance(data.get(k), list):
                return data[k]
    return []


def main():
    opts, _ = parse_args()
    input_dir = Path(opts.get("input", "/input"))
    work = ensure_dir(opts.get("work", "/app/work"))
    out = ensure_dir(opts.get("output", "/app/output"))
    manifest = read_json(work / "input_manifest.json", {}) or {}
    case = read_json(work / "case.json", {}) or read_json(input_dir / "case.json", {}) or {}
    if not isinstance(case, dict):
        case = {}
    plan = read_json(work / "automation_plan.json", {}) or {}
    state_before = read_json(work / "state_before.json", {}) or {}
    ops_trace = read_json(work / "ops_trace.json", {}) or {}
    verification = read_json(work / "verification.json", None)
    http_trace = read_jsonl(work / "http_trace.jsonl")
    http_index = read_json(work / "http_fetches.json", {}) or {}
    datasette_probe = read_json(work / "datasette_probe.json", {}) or {}
    registry = read_json(work / "source_registry.json", {}) or {}
    journal = read_jsonl(work / "journal.jsonl")
    if not journal:
        journal = read_jsonl(work / "journal.jsonl.txt")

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
    if not db and state_before.get("path"):
        db = state_before.get("path")
    limitations, uncertainties = [], []
    case_id = manifest.get("case_id") or case.get("case_id") or "UNKNOWN"
    contract = manifest.get("output_contract") or []
    if not contract:
        raw = case.get("output_contract")
        if isinstance(raw, list):
            contract = [str(x) for x in raw]
        elif isinstance(raw, dict):
            contract = [str(k) for k in raw.keys()]
        if not contract:
            contract = ["case_id", "status", "workflow_result", "operation_trace",
                        "failure_recovery", "evidence_map", "uncertainties"]

    # ---------------- final DB
    db_exists = bool(db) and Path(db).exists()
    state_after = None
    final_db_name = "workflow_state.sqlite"
    if db_exists:
        snapshot_after = snapshot(db, sample_limit=3)
        state_after = {k: v for k, v in snapshot_after.items()}
        custom = safe_name(plan.get("db_output_name") or "") if plan.get("db_output_name") else ""
        try:
            backup_db(db, out / final_db_name)
            if custom and custom != final_db_name:
                backup_db(db, out / custom)
        except Exception as exc:
            try:
                shutil.copyfile(db, out / final_db_name)
                if custom and custom != final_db_name:
                    shutil.copyfile(db, out / custom)
            except Exception as exc2:
                limitations.append("could not copy final database: %s / %s" % (exc, exc2))
        write_json(out / "state_after.json", state_after)
    else:
        limitations.append("no SQLite target available (no database found or it could not be read)")
        write_json(out / "state_after.json", {"exists": False, "error": "no database"})
        state_after = {"exists": False, "tables": []}

    if verification is not None:
        write_json(out / "verification.json", verification)
    else:
        write_json(out / "verification.json", {
            "case_id": case_id, "result": "not_run", "checks": [], "passed": 0, "failed": 0,
            "note": "verify_ops.py was not run; the target state was not gated"})

    # ---------------- operation trace
    steps = []
    for rec in http_trace:
        steps.append({
            "step_id": rec.get("step_id") or "http", "phase": "http", "action": rec.get("action", "GET"),
            "target": rec.get("url"), "ok": bool(rec.get("ok")), "status": rec.get("status"),
            "kind": rec.get("kind"), "timestamp": rec.get("timestamp"),
            "attempt": rec.get("attempt"), "bytes": rec.get("bytes"),
            "sha256": rec.get("sha256"), "elapsed_ms": rec.get("elapsed_ms"),
            "error": rec.get("error", ""), "label": rec.get("label", ""),
            "redirects": rec.get("redirects", []),
        })
    for i, op in enumerate(ops_trace.get("operations") or [], 1):
        status = op.get("status", "")
        ok = status in ("applied", "updated_duplicate", "restored", "merged", "noted",
                        "skipped_duplicate", "skipped_no_match")
        steps.append({
            "step_id": "op_%04d" % i, "phase": "sqlite", "action": op.get("op"),
            "target": op.get("table"), "ok": ok, "status": status,
            "timestamp": ops_trace.get("finished_at"), "error": op.get("error", ""),
            "details": {"index": op.get("index"), "before": op.get("before", []),
                        "after": op.get("after", []), "repointed": op.get("repointed", []),
                        "aliases": op.get("aliases", []), "detail": op.get("detail", ""),
                        "target": op.get("target")},
        })
    for j, jr in enumerate(journal, 1):
        if not isinstance(jr, dict):
            jr = {"note": str(jr)}
        steps.append({
            "step_id": "journal_%04d" % j, "phase": jr.get("phase", "journal"),
            "action": jr.get("action", "note"), "target": jr.get("target", ""),
            "ok": jr.get("ok", True), "status": jr.get("status", "noted"),
            "timestamp": jr.get("timestamp", now_iso()), "details": jr,
        })
    for i, st in enumerate(steps, 1):
        st["step_order"] = i
    with open(out / "operation_trace.jsonl", "w", encoding="utf-8") as fh:
        for st in steps:
            fh.write(json.dumps(st, ensure_ascii=False, default=str) + "\n")

    # human-readable trace
    md = ["# Operation trace", "", "Case: `%s`" % case_id, ""]
    md.append("## HTTP requests (%d)" % len(http_trace))
    md.append("")
    md.append("| # | step | status | kind | bytes | sha256(12) | url |")
    md.append("|---|---|---|---|---|---|---|")
    for i, r in enumerate(http_trace, 1):
        md.append("| %d | %s | %s | %s | %s | %s | %s |" % (
            i, r.get("step_id", ""), r.get("status", "-"), r.get("kind", ""),
            r.get("bytes", ""), (r.get("sha256") or "")[:12], str(r.get("url", ""))[:120]))
    md.append("")
    md.append("## SQLite operations (%d)" % len(ops_trace.get("operations") or []))
    md.append("")
    md.append("Mode: %s | committed: %s | dry_run: %s | before=%s after=%s" % (
        ops_trace.get("mode"), ops_trace.get("committed"), ops_trace.get("dry_run"),
        (ops_trace.get("state", {}).get("before_sha256") or "")[:12],
        (ops_trace.get("state", {}).get("after_sha256") or "")[:12]))
    md.append("")
    md.append("| # | op | table | status | detail |")
    md.append("|---|---|---|---|---|")
    for op in ops_trace.get("operations") or []:
        md.append("| %s | %s | %s | %s | %s |" % (
            op.get("index"), op.get("op"), op.get("table"), op.get("status"),
            str(op.get("error") or op.get("detail", ""))[:140].replace("|", "/")))
    if journal:
        md.append("")
        md.append("## Journal notes (%d)" % len(journal))
        for jr in journal:
            md.append("- %s" % json.dumps(jr, ensure_ascii=False)[:300])
    write_text(out / "operation_trace.md", "\n".join(md) + "\n")

    # ---------------- failure / recovery
    failures = []
    for rec in http_trace:
        if rec.get("ok"):
            continue
        url = rec.get("url")
        retried = [r for r in http_trace if r.get("url") == url]
        succeeded_later = any(r.get("ok") for r in retried if r.get("step_order", 0) > rec.get("step_order", 0))
        failures.append({"phase": "http", "kind": rec.get("kind"), "target": url,
                         "status": rec.get("status"), "error": rec.get("error", ""),
                         "attempt": rec.get("attempt"), "attempts_for_url": len(retried),
                         "retried": len(retried) > 1, "recovered": succeeded_later,
                         "recovery": "a later retry succeeded" if succeeded_later else
                         "not recovered; recorded and continued"})
    for op in ops_trace.get("operations") or []:
        if op.get("status") in ("applied", "updated_duplicate", "restored", "merged", "noted",
                                "skipped_duplicate", "skipped_no_match"):
            continue
        recovered = ops_trace.get("mode") == "per_op" and ops_trace.get("committed")
        failures.append({"phase": "sqlite", "kind": op.get("status"),
                         "target": "%s#%s" % (op.get("table"), op.get("index")),
                         "op": op.get("op"), "error": op.get("error", ""),
                         "recovered": recovered,
                         "recovery": ("transaction continued in per_op mode; failed op rolled back to savepoint"
                                      if recovered else "atomic transaction rolled back; target unchanged")})
    if not db_exists:
        failures.append({"phase": "input", "kind": "no_database", "target": str(db),
                         "error": "SQLite target not found or unreadable", "recovered": False,
                         "recovery": "local DB operations skipped; HTTP/other artifacts still recorded"})
    for d in (datasette_probe.get("failures") or []):
        failures.append({"phase": "datasette", "kind": d.get("kind"), "target": d.get("url"),
                         "status": d.get("status"), "error": d.get("error", ""),
                         "recovered": False, "recovery": "probe continued with remaining endpoints"})
    for f in load_items(work / "failure_recovery.json", ("failures", "items", "entries")):
        if isinstance(f, dict):
            failures.append(f)
    dedup, seen = [], set()
    for f in failures:
        key = (f.get("phase"), f.get("kind"), f.get("target"), f.get("status"))
        if key in seen:
            continue
        seen.add(key)
        dedup.append(f)
    unresolved = [f for f in dedup if not f.get("recovered")]
    recovery = {"case_id": case_id, "failures": dedup, "unresolved": unresolved,
                "summary": {"total": len(dedup), "recovered": len(dedup) - len(unresolved),
                            "unresolved": len(unresolved)},
                "note": "each failure records where, kind, status, attempts and what the workflow did"}
    write_json(out / "failure_recovery.json", recovery)

    # ---------------- uncertainties
    uncertainties = load_items(work / "uncertainties.json", ("uncertainties", "items", "entries"))
    if not db_exists:
        uncertainties.append({"item": "SQLite target missing", "type": "missing_material",
                              "detail": "no readable SQLite database was found in /input or supplied via --db",
                              "impact": "database operations and state changes could not be performed"})
    for f in unresolved:
        uncertainties.append({"item": "unresolved %s failure" % f.get("phase"),
                              "type": "other", "detail": "%s: %s" % (f.get("kind"), f.get("error", "")),
                              "impact": "the affected target state could not be confirmed",
                              "source_ref": f.get("target")})
    for key, fs in (http_index or {}).items():
        if fs.get("partial"):
            uncertainties.append({"item": "partial HTTP fetch for %s" % key, "type": "other",
                                  "detail": "pagination stopped early or failed",
                                  "impact": "records may be incomplete", "source_ref": key})
    # dedupe
    uq, useen = [], set()
    for u in uncertainties:
        k = json.dumps(u, sort_keys=True, ensure_ascii=False) if isinstance(u, dict) else str(u)
        if k in useen:
            continue
        useen.add(k)
        uq.append(u)
    write_json(out / "uncertainties.json", {"case_id": case_id, "count": len(uq), "items": uq})

    # ---------------- evidence map
    files = []
    for m in manifest.get("materials") or []:
        files.append({"path": m.get("path"), "kind": m.get("kind"), "sha256": m.get("sha256"),
                      "size": m.get("size"), "attribution": None})
    reg_entries = registry.get("entries") or []
    reg_by_path = {e.get("path"): e for e in reg_entries}
    for f in files:
        e = reg_by_path.get(f["path"])
        if e:
            f["attribution"] = e.get("attribution")
            f["metadata"] = e.get("metadata")
            f["extraction_route"] = e.get("extraction_route")
    http_evidence = [{"step_id": r.get("step_id"), "url": r.get("url"), "status": r.get("status"),
                      "ok": r.get("ok"), "bytes": r.get("bytes"), "sha256": r.get("sha256"),
                      "timestamp": r.get("timestamp"), "label": r.get("label", "")}
                     for r in http_trace]
    sqlite_evidence = {"db": db, "before": state_before.get("sha256"),
                       "after": state_after.get("sha256") if isinstance(state_after, dict) else None,
                       "ops": [{"index": op.get("index"), "op": op.get("op"), "table": op.get("table"),
                                "status": op.get("status"), "before": op.get("before", [])[:1],
                                "after": op.get("after", [])[:1]}
                               for op in (ops_trace.get("operations") or [])],
                       "integrity_check": (ops_trace.get("state") or {}).get("integrity_check"),
                       "foreign_key_violations": (ops_trace.get("state") or {}).get("foreign_key_violations")}
    verify_evidence = []
    if verification:
        for c in verification.get("checks") or []:
            verify_evidence.append({"id": c.get("id"), "query": c.get("query"),
                                    "params": c.get("params"), "actual": c.get("actual"),
                                    "status": c.get("status")})
    evidence = {"case_id": case_id, "sources": files, "source_registry_count": len(reg_entries),
                "http_requests": http_evidence,
                "http_fetches": http_index,
                "datasette_probe": datasette_probe,
                "sqlite": sqlite_evidence,
                "verification_queries": verify_evidence,
                "note": "source file sha256 + extracted attribution; HTTP URLs/page sha256; DB state hashes and "
                        "operation before/after rows; verification queries"}
    write_json(out / "evidence_map.json", evidence)

    # ---------------- workflow result
    state_diff = []
    before_tables = {t["name"]: t.get("count") for t in (state_before.get("tables") or [])}
    after_tables = {t["name"]: t.get("count") for t in (state_after.get("tables") or [])}
    for name in sorted(set(before_tables) | set(after_tables)):
        if before_tables.get(name) != after_tables.get(name):
            state_diff.append({"table": name, "before": before_tables.get(name),
                               "after": after_tables.get(name)})
    target_state = read_json(work / "target_state.json", None)
    workflow_result = {
        "case_id": case_id,
        "database": {"path": db, "exists": db_exists,
                     "before_sha256": state_before.get("sha256"),
                     "after_sha256": state_after.get("sha256") if isinstance(state_after, dict) else None,
                     "committed": ops_trace.get("committed"),
                     "dry_run": ops_trace.get("dry_run"),
                     "mode": ops_trace.get("mode"),
                     "integrity_check": (ops_trace.get("state") or {}).get("integrity_check") or
                     (verification or {}).get("integrity"),
                     "foreign_key_violations": (ops_trace.get("state") or {}).get("foreign_key_violations")
                     if ops_trace else (verification or {}).get("foreign_key_violations"),
                     "tables_after": [{"name": t["name"], "count": t.get("count")}
                                      for t in (state_after.get("tables") or [])],
                     "state_diff": state_diff},
        "operations": {"summary": ops_trace.get("summary"), "mode": ops_trace.get("mode"),
                       "committed": ops_trace.get("committed"), "dry_run": ops_trace.get("dry_run"),
                       "description": ops_trace.get("description")},
        "http": {"fetches": http_index, "probe": {"base_url": datasette_probe.get("base_url"),
                                                  "root_ok": datasette_probe.get("root_ok"),
                                                  "databases": datasette_probe.get("databases")}},
        "verification": ({"result": verification.get("result"), "passed": verification.get("passed"),
                          "failed": verification.get("failed"),
                          "failed_checks": [c.get("id") for c in verification.get("checks") or []
                                            if c.get("status") != "pass"]}
                         if verification else None),
        "sources": {"count": len(files), "registry_count": len(reg_entries)},
        "target_state": target_state,
        "failures": {"total": len(dedup), "unresolved": len(unresolved)},
        "generated_at": now_iso(),
    }
    write_json(out / "workflow_result.json", workflow_result)

    # ---------------- status
    http_rows = sum(int(v.get("rows") or 0) for v in (http_index or {}).values())
    if verification is not None:
        vres = verification.get("result")
        if vres == "PASS":
            status = "ok"
        else:
            status = "partial"
            limitations.append("verification failed: %s" % ", ".join(
                c.get("id") for c in verification.get("checks") or [] if c.get("status") != "pass")[:200])
    else:
        vres = "not_run"
        ops_ok = bool(ops_trace.get("committed")) and not ops_trace.get("dry_run")
        if db_exists and (ops_ok or http_rows > 0 or not ops_trace):
            status = "ok"
        elif db_exists or http_rows > 0 or steps:
            status = "partial"
            limitations.append("verification not run; status inferred from artifacts")
        else:
            status = "failed"
        if verification is None:
            limitations.append("verification not run (verify_ops.py was not invoked)")
    if not db_exists and http_rows == 0 and not steps:
        status = "failed"
    elif not db_exists and status == "ok":
        status = "partial"
    if unresolved and status == "ok" and verification is None:
        status = "partial"
        limitations.append("%d unresolved failure(s) recorded in failure_recovery.json" % len(unresolved))

    # ---------------- markdown report
    rep = ["# Workflow report — %s" % case_id, "", "Status: **%s**" % status, ""]
    rep.append("## Target database")
    rep.append("")
    if db_exists:
        rep.append("- path: `%s` (copy: `%s`)" % (db, final_db_name))
        rep.append("- sha256 before: `%s`" % state_before.get("sha256"))
        rep.append("- sha256 after: `%s`" % (state_after or {}).get("sha256"))
        rep.append("- operations: %s" % json.dumps(ops_trace.get("summary"), ensure_ascii=False))
        rep.append("- committed: %s | dry_run: %s | mode: %s" % (
            ops_trace.get("committed"), ops_trace.get("dry_run"), ops_trace.get("mode")))
        rep.append("- integrity: %s | FK violations: %s" % (
            (ops_trace.get("state") or {}).get("integrity_check"),
            len((ops_trace.get("state") or {}).get("foreign_key_violations") or [])))
        if state_diff:
            rep.append("")
            rep.append("| table | before | after |")
            rep.append("|---|---:|---:|")
            for d in state_diff:
                rep.append("| %s | %s | %s |" % (d["table"], d["before"], d["after"]))
    else:
        rep.append("- no SQLite target available")
    rep.append("")
    rep.append("## HTTP / Datasette")
    rep.append("")
    if http_index:
        rep.append("| table | rows | pages | partial | csv | html | failures |")
        rep.append("|---|---:|---:|---|---|---|---:|")
        for key, fs in http_index.items():
            rep.append("| %s | %s | %s | %s | %s | %s | %s |" % (
                key, fs.get("rows"), fs.get("pages"), fs.get("partial"),
                "ok" if (fs.get("csv") or {}).get("ok") else "fallback/missing",
                "ok" if (fs.get("html") or {}).get("ok") else "missing",
                len(fs.get("failures") or [])))
    elif datasette_probe:
        rep.append("Probe: root_ok=%s, databases=%s" % (
            datasette_probe.get("root_ok"),
            [d.get("name") for d in datasette_probe.get("databases") or []]))
    else:
        rep.append("No Datasette requests were made.")
    rep.append("")
    rep.append("## Verification")
    rep.append("")
    if verification:
        rep.append("- result: **%s** (%s passed, %s failed)" % (
            verification.get("result"), verification.get("passed"), verification.get("failed")))
        for c in verification.get("checks") or []:
            rep.append("  - `%s`: %s (actual=%r)" % (c.get("id"), c.get("status"), c.get("actual")))
    else:
        rep.append("- not run")
    rep.append("")
    rep.append("## Failures and recovery")
    rep.append("")
    if dedup:
        for f in dedup:
            rep.append("- [%s] %s %s — %s (recovered=%s)" % (
                f.get("phase"), f.get("kind"), f.get("target"), f.get("error"), f.get("recovered")))
    else:
        rep.append("- none recorded")
    rep.append("")
    rep.append("## Sources")
    rep.append("")
    for f in files:
        rep.append("- `%s` sha256=%s — %s" % (f.get("path"), (f.get("sha256") or "")[:16],
                                               f.get("attribution") or "(attribution not extracted)"))
    if limitations:
        rep.append("")
        rep.append("## Limitations")
        for l in limitations:
            rep.append("- " + l)
    write_text(out / "workflow_report.md", "\n".join(rep) + "\n")

    # ---------------- result.json
    contract_values = read_json(work / "contract_values.json", {}) or {}
    if not isinstance(contract_values, dict):
        contract_values = {}
    field_map = {"case_id": case_id, "status": status}
    extra_files = []
    for cf in contract:
        if cf in field_map:
            continue
        if cf in contract_values:
            field_map[cf] = contract_values[cf]
            continue
        if cf in KNOWN_MAP:
            target = KNOWN_MAP[cf]
            if target == "workflow_state.sqlite" and not db_exists:
                field_map[cf] = None
                limitations.append("contract field %r maps to the final database, but no database was available" % cf)
            else:
                field_map[cf] = target
            continue
        hit = None
        for ext in (".md", ".json", ".txt", ".csv", ".jsonl", ".sqlite"):
            cand = work / (safe_name(cf) + ext)
            if cand.exists():
                target = out / cand.name
                if not target.exists():
                    shutil.copyfile(str(cand), str(target))
                hit = cand.name
                break
        if hit:
            field_map[cf] = hit
            extra_files.append(hit)
            continue
        low = cf.lower()
        heuristic = None
        if any(k in low for k in ("trace", "log", "journal", "operation")):
            heuristic = "operation_trace.jsonl"
        elif any(k in low for k in ("recover", "failure", "conflict", "error")):
            heuristic = "failure_recovery.json"
        elif any(k in low for k in ("evidence", "source", "proof", "attribution", "citation")):
            heuristic = "evidence_map.json"
        elif any(k in low for k in ("uncertain", "limit", "risk", "gap", "open_question")):
            heuristic = "uncertainties.json"
        elif any(k in low for k in ("verif", "check", "gate")):
            heuristic = "verification.json"
        elif any(k in low for k in ("database", "sqlite", "library", "db")):
            heuristic = final_db_name if db_exists else None
        elif any(k in low for k in ("state", "result", "summary", "target", "workflow")):
            heuristic = "workflow_result.json"
        elif any(k in low for k in ("report", "deliverable", "output", "manifest", "note")):
            heuristic = "workflow_report.md"
        if heuristic is not None or "database" in low or "sqlite" in low:
            field_map[cf] = heuristic
            continue
        stub = safe_name(cf) + ".json"
        write_json(out / stub, {"field": cf, "status": "not_produced",
                                "reason": "no artifact was generated for this contract field"})
        field_map[cf] = stub
        limitations.append("contract field %r has no dedicated artifact (stub written)" % cf)

    # regenerate report if limitations grew after mapping
    if limitations and "## Limitations" not in "\n".join(rep):
        rep += ["", "## Limitations"] + ["- " + l for l in limitations]
        write_text(out / "workflow_report.md", "\n".join(rep) + "\n")

    output_files = sorted(p.name for p in out.iterdir() if p.is_file())
    result = {"case_id": case_id, "status": status, "output_contract": contract}
    for cf in contract:
        result[cf] = field_map.get(cf)
    for k, v in field_map.items():
        result.setdefault(k, v)
    result.update({
        "summary": ("%s | db=%s | ops=%s | http_rows=%s | verify=%s | failures=%d unresolved=%d" % (
            status, "yes" if db_exists else "no",
            json.dumps(ops_trace.get("summary") or {}, ensure_ascii=False),
            sum(int(v.get("rows") or 0) for v in (http_index or {}).values()),
            vres, len(dedup), len(unresolved))),
        "verification": ({"result": vres, "passed": verification.get("passed"),
                          "failed": verification.get("failed"), "file": "verification.json"}
                         if verification else {"result": vres, "file": None}),
        "artifacts": {"database": final_db_name if db_exists else None,
                      "report": "workflow_report.md", "trace": "operation_trace.jsonl",
                      "failure_recovery": "failure_recovery.json",
                      "evidence_map": "evidence_map.json"},
        "files": output_files,
        "limitations": limitations,
        "run": {"skill": SKILL_NAME, "version": SKILL_VERSION,
                "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "python": sys.version.split()[0], "stdlib_only": True,
                "agent_contract_files": extra_files},
    })
    write_json(out / "result.json", result)
    print("RESULT: %s status=%s contract=%s files=%d ops_committed=%s verify=%s failures=%d unresolved=%d" % (
        "PASS" if status == "ok" else ("PARTIAL" if status == "partial" else "FAIL"),
        status, ",".join(contract), len(output_files), ops_trace.get("committed"), vres,
        len(dedup), len(unresolved)))
    for l in limitations[:8]:
        print("  LIMIT " + l)
    return 0


if __name__ == "__main__":
    sys.exit(main())
