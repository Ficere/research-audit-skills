#!/usr/bin/env python3
"""End-to-end synthetic self-check (stdlib only, local HTTP server + SQLite DB).

Serves a Datasette-like API (JSON pagination + filter, CSV, HTML, 403/404, slow, cross-origin
redirect) from the same SQLite library used as the target, then runs:
  probe -> discover -> inspect -> source_registry -> datasette probe/fetch (paginated, filtered)
  -> http failure modes -> ops plan (insert/upsert/merge/alias/delete/restore/update)
  -> verify -> finalize; plus atomic rollback, per_op recovery, dry-run and degraded paths.
Prints RESULT: PASS (n/n checks).
"""
from __future__ import annotations

import csv
import io
import json
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import parse_args, read_json, write_json, write_text  # noqa: E402
from datasette_client import HttpClient  # noqa: E402

CHECKS = []


def check(cond, name, detail=""):
    CHECKS.append((bool(cond), name, detail))
    if not cond:
        print("  FAIL %s %s" % (name, detail))


def run(script, *args, expect_rc=0):
    proc = subprocess.run([sys.executable, str(HERE / script)] + [str(a) for a in args],
                          capture_output=True, text=True)
    if expect_rc is not None and proc.returncode != expect_rc:
        print("  [%s rc=%d] %s" % (script, proc.returncode, proc.stdout[-900:]))
        print("  stderr: " + proc.stderr[-900:])
    return proc


# ------------------------------------------------------------------ test DB
SCHEMA = """
CREATE TABLE collections(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, key TEXT);
CREATE TABLE items(id INTEGER PRIMARY KEY, key TEXT UNIQUE NOT NULL, title TEXT, doi TEXT,
                   year INTEGER, collection_id INTEGER REFERENCES collections(id));
CREATE TABLE creators(id INTEGER PRIMARY KEY, item_id INTEGER REFERENCES items(id), name TEXT,
                      role TEXT);
CREATE TABLE item_aliases(id INTEGER PRIMARY KEY, item_id INTEGER REFERENCES items(id),
                          alias TEXT, reason TEXT);
CREATE TABLE provenance(id INTEGER PRIMARY KEY, item_id INTEGER REFERENCES items(id),
                        source_file TEXT, sha256 TEXT);
"""


def make_db(path):
    conn = sqlite3.connect(str(path))
    conn.executescript(SCHEMA)
    conn.execute("INSERT INTO collections VALUES (1,'Sleep','C1')")
    conn.execute("INSERT INTO collections VALUES (2,'Memory','C2')")
    rows = [
        (1, "src-a", "Sleep extension and episodic memory: a randomised trial", "10.5555/selfcheck.2024.001", 2024, 1),
        (2, "src-b", "Word-pair recall under controlled sleep schedules", "10.5555/selfcheck.2023.002", 2023, 2),
        (3, "dup-b", "Word-pair recall under controlled sleep schedules (preprint)", "10.5555/selfcheck.2023.002", 2023, 2),
        (4, "src-c", "Earlier sleep and memory study", "10.5555/selfcheck.2024.004", 2024, 1),
        (5, "restore-me", "Record deleted during migration then restored", "10.5555/selfcheck.2020.005", 2020, 2),
    ]
    conn.executemany("INSERT INTO items VALUES (?,?,?,?,?,?)", rows)
    conn.executemany("INSERT INTO creators VALUES (?,?,?,?)", [
        (1, 1, "Smith, Jane", "author"), (2, 1, "Lee, Wei", "author"),
        (3, 2, "Chen, Mei", "author"), (4, 3, "Chen, Mei", "author"),
        (5, 4, "Registry", "contributor"), (6, 5, "Former, Author", "author")])
    conn.commit()
    conn.close()


# ------------------------------------------------------------------ Datasette-like server
class Handler(BaseHTTPRequestHandler):
    db_path = ""

    def log_message(self, *args):
        pass

    def _send(self, code, body, ctype="application/json", extra=None):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        try:
            self.wfile.write(body)
        except Exception:
            pass

    def _table(self, path, q):
        rest = path[len("/lib/"):]
        if rest == "":
            html = "<html><body><h1>lib</h1><ul>" + "".join(
                '<li><a href="/lib/%s">%s</a></li>' % (t, t)
                for t in ("items", "collections", "creators", "item_aliases", "provenance")) + \
                "</ul></body></html>"
            return self._send(200, html, "text/html; charset=utf-8")
        if rest.endswith(".json"):
            table, mode = rest[:-5], "json"
        elif rest.endswith(".csv"):
            table, mode = rest[:-4], "csv"
        else:
            table, mode = rest, "html"
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            cols = [r[1] for r in conn.execute('PRAGMA table_info("%s")' % table).fetchall()]
            if not cols:
                return self._send(404, json.dumps({"error": "table not found"}), "application/json")
            where, params = [], []
            for k, vals in q.items():
                if k.startswith("_") or k in ("q", "next"):
                    continue
                v = vals[0]
                if k.endswith("__exact"):
                    col = k[:-7]
                    if col not in cols:
                        return self._send(400, json.dumps({"error": "bad column " + col}), "application/json")
                    where.append('"%s" = ?' % col)
                    params.append(v)
                elif k.endswith("__contains"):
                    col = k[:-10]
                    if col not in cols:
                        return self._send(400, json.dumps({"error": "bad column " + col}), "application/json")
                    where.append('"%s" LIKE ?' % col)
                    params.append("%" + v + "%")
                elif k == "q":
                    where.append('title LIKE ?')
                    params.append("%" + v + "%")
                else:
                    return self._send(400, json.dumps({"error": "unsupported filter " + k}), "application/json")
            wsql = (" WHERE " + " AND ".join(where)) if where else ""
            if mode == "json":
                size = int((q.get("_size") or ["50"])[0])
                size = min(size, 2)  # force pagination on the synthetic server
                offset = int((q.get("_next") or ["0"])[0])
                total = conn.execute("SELECT COUNT(*) FROM \"%s\"%s" % (table, wsql), params).fetchone()[0]
                rows = conn.execute('SELECT * FROM "%s"%s LIMIT ? OFFSET ?' % (table, wsql),
                                    params + [size, offset]).fetchall()
                data = {"database": "lib", "table": table, "columns": cols,
                        "rows": [[r[c] for c in cols] for r in rows],
                        "next": str(offset + size) if offset + size < total else None,
                        "next_url": None}
                if data["next"] is not None:
                    pairs = []
                    for k, vals in q.items():
                        if k == "_next":
                            continue
                        for v in vals:
                            pairs.append((k, v))
                    pairs.append(("_next", data["next"]))
                    data["next_url"] = "http://%s%s?%s" % (
                        self.headers.get("Host"), path, urllib.parse.urlencode(pairs))
                return self._send(200, json.dumps(data), "application/json")
            rows = conn.execute('SELECT * FROM "%s"%s' % (table, wsql), params).fetchall()
            if mode == "csv":
                buf = io.StringIO()
                writer = csv.writer(buf)
                writer.writerow(cols)
                for r in rows:
                    writer.writerow([r[c] for c in cols])
                return self._send(200, buf.getvalue(), "text/csv; charset=utf-8")
            html = ["<html><body><h1>lib: %s</h1><table><thead><tr>" % table]
            html += ["<th>%s</th>" % c for c in cols]
            html.append("</tr></thead><tbody>")
            for r in rows[:10]:
                html.append("<tr>" + "".join("<td>%s</td>" % r[c] for c in cols) + "</tr>")
            html.append("</tbody></table></body></html>")
            return self._send(200, "".join(html), "text/html; charset=utf-8")
        finally:
            conn.close()

    def do_GET(self):
        p = urllib.parse.urlsplit(self.path)
        path = urllib.parse.unquote(p.path)
        q = urllib.parse.parse_qs(p.query, keep_blank_values=True)
        if path == "/":
            html = '<html><body><h1>Datasette (synthetic)</h1><a href="/lib">lib</a></body></html>'
            return self._send(200, html, "text/html; charset=utf-8")
        if path == "/-/versions.json":
            return self._send(200, json.dumps({"python": "synthetic", "datasette": "0.0-synthetic"}),
                              "application/json")
        if path == "/redir":
            return self._send(302, "", "text/plain", {"Location": "http://example.invalid/elsewhere"})
        if path == "/slow.json":
            time.sleep(1.5)
            return self._send(200, json.dumps({"slow": True}), "application/json")
        if path == "/forbidden.json":
            return self._send(403, json.dumps({"error": "forbidden"}), "application/json")
        if path == "/missing.json":
            return self._send(404, json.dumps({"error": "not found"}), "application/json")
        if path == "/badjson.json":
            return self._send(200, "this is not json", "application/json")
        if path == "/lib" or path.startswith("/lib/"):
            if path == "/lib":
                html = "<html><body><h1>lib</h1><a href='/lib/items'>items</a></body></html>"
                return self._send(200, html, "text/html; charset=utf-8")
            return self._table(path, q)
        return self._send(404, json.dumps({"error": "not found"}), "application/json")


def start_server(db_path):
    Handler.db_path = str(db_path)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, "http://127.0.0.1:%d" % port


def copy_db(src, dst):
    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)


def make_case(root, case, materials, task):
    root = Path(root)
    write_json(root / "input" / "case.json", case)
    write_text(root / "input" / "task.md", task)
    for name, content in materials.items():
        write_text(root / "input" / "materials" / name, content)
    return root / "input", root / "work", root / "output"


def main():
    opts, _ = parse_args()
    base = Path(opts.get("base") or tempfile.mkdtemp(prefix="auto-selfcheck-"))
    base.mkdir(parents=True, exist_ok=True)

    materials = {
        "sleep_extension_trial.txt": (
            "Sleep extension and episodic memory: a randomised trial\n"
            "Authors: Smith, Jane; Lee, Wei\n"
            "Journal of Synthetic Sleep Research, 2024\n"
            "doi: 10.5555/selfcheck.2024.001\n\n"
            "In a two-arm randomised study, 48 healthy adults (24 per arm) completed 14 days.\n"),
        "word_pair_recall.txt": (
            "Word-pair recall under controlled sleep schedules\n"
            "Authors: Chen, Mei; Patel, Arjun\n"
            "Synthetic Memory, 2023\n"
            "doi: 10.5555/selfcheck.2023.002\n\n"
            "Recall of 60 word pairs was measured after the sleep protocol.\n"),
        "trial_registry.txt": (
            "Trial registry record for sleep extension\n"
            "Authors: Registry Team\n"
            "2024\n"
            "doi: 10.5555/selfcheck.2024.003\n\n"
            "Registration record for the sleep extension trial (synthetic).\n"),
    }
    contract = ["case_id", "status", "workflow_result", "operation_trace", "failure_recovery",
                "evidence_map", "uncertainties", "verification", "database"]
    case = {
        "case_id": "SELF-AUTO-01",
        "task_instruction": "Collect the three published sources into the SQLite library, migrate the "
                            "duplicate identity, restore the deleted record, and fetch the library table "
                            "from Datasette with pagination/filter/CSV/HTML.",
        "output_contract": contract,
        "database_path": "/input/library.sqlite",
    }
    inp, work, out = make_case(base / "caseA", case, materials,
                               "Synthetic automation task: library migration + Datasette fetch.")
    db_path = inp / "library.sqlite"
    make_db(db_path)
    copy_db(db_path, base / "pristine.sqlite")
    srv, base_url = start_server(db_path)
    case["datasette_url"] = base_url
    write_json(inp / "case.json", case)

    # ---------------- pipeline part 1
    run("probe_env.py", "--work", work)
    p = run("discover_input.py", "--input", inp, "--work", work)
    man = read_json(work / "input_manifest.json", {})
    check(man.get("case_id") == "SELF-AUTO-01", "A.case_id")
    check(any(d["path"].endswith("library.sqlite") for d in man.get("db_candidates", [])), "A.db_discovered")
    check(any(base_url in u for u in man.get("urls", [])), "A.url_discovered", str(man.get("urls")))
    run("inspect_db.py", "--work", work)
    sb = read_json(work / "state_before.json", {})
    check(sb.get("exists") and sb.get("integrity") == "ok", "A.inspect")
    check(len(sb.get("tables", [])) == 5, "A.tables", str([t["name"] for t in sb.get("tables", [])]))
    check(sb.get("backup", {}).get("path") and Path(sb["backup"]["path"]).exists(), "A.backup")
    run("source_registry.py", "--input", inp, "--work", work)
    reg = read_json(work / "source_registry.json", {})
    check(reg.get("count") == 3, "A.registry_count", str(reg.get("count")))
    check(all(e.get("metadata", {}).get("doi") for e in reg.get("entries", [])), "A.registry_dois")
    check(all(e.get("metadata", {}).get("authors") for e in reg.get("entries", [])), "A.registry_authors",
          json.dumps([e.get("metadata", {}).get("authors") for e in reg.get("entries", [])]))

    # ---------------- datasette probe + fetch
    run("datasette_client.py", "probe", "--base-url", base_url, "--work", work, "--retries", "0")
    probe = read_json(work / "datasette_probe.json", {})
    check(probe.get("root_ok") is True, "A.probe_root")
    dbs = {d["name"]: d for d in probe.get("databases", [])}
    check("lib" in dbs and "items" in dbs["lib"].get("tables", []), "A.probe_tables", str(dbs))
    run("datasette_client.py", "fetch", "--base-url", base_url, "--database", "lib", "--table", "items",
        "--work", work, "--out", work / "http" / "items", "--size", "2", "--max-pages", "10",
        "--retries", "0")
    fs = read_json(work / "http" / "items" / "fetch_summary.json", {})
    check(len(fs.get("pages", [])) >= 2, "A.fetch_pages", str(len(fs.get("pages", []))))
    check(fs.get("rows") == 5, "A.fetch_rows", str(fs.get("rows")))
    check(len(fs.get("columns", [])) == 6, "A.fetch_columns", str(fs.get("columns")))
    check((fs.get("csv") or {}).get("ok") is True and (fs.get("csv") or {}).get("rows") == 5,
          "A.fetch_csv", str(fs.get("csv")))
    check((fs.get("html") or {}).get("ok") is True and (fs.get("html") or {}).get("has_table") is True,
          "A.fetch_html", str(fs.get("html")))
    recs = read_json(work / "http" / "items" / "records.json", {})
    check(recs.get("row_count") == 5 and all(isinstance(r, dict) for r in recs.get("rows", [])),
          "A.fetch_records")
    # filtered fetch
    run("datasette_client.py", "fetch", "--base-url", base_url, "--database", "lib", "--table", "items",
        "--work", work, "--out", work / "http" / "items_2024", "--size", "2", "--filter",
        "year__exact=2024", "--no-html", "--no-csv", "--retries", "0")
    fs2 = read_json(work / "http" / "items_2024" / "fetch_summary.json", {})
    check(fs2.get("rows") == 2, "A.fetch_filter_rows", str(fs2.get("rows")))
    check(all(r.get("year") == 2024 for r in read_json(
        work / "http" / "items_2024" / "records.json", {}).get("rows", [])), "A.fetch_filter_values")
    # missing table -> recorded failure, no crash
    run("datasette_client.py", "fetch", "--base-url", base_url, "--database", "lib", "--table", "nope",
        "--work", work, "--out", work / "http" / "nope", "--max-pages", "2", "--retries", "0")
    fsn = read_json(work / "http" / "nope" / "fetch_summary.json", {})
    check(any(f.get("kind") == "not_found" for f in fsn.get("failures", [])), "A.fetch_missing_recorded",
          str(fsn.get("failures")))

    # ---------------- direct client failure modes
    c = HttpClient(base_url, work, timeout=0.4, retries=0)
    r_redir = c.request("redir")
    check(r_redir["kind"] == "cross_origin_redirect" and not r_redir["ok"], "A.cross_origin",
          r_redir.get("kind"))
    r_slow = c.request("slow.json")
    check(r_slow["kind"] == "timeout" and not r_slow["ok"], "A.timeout", r_slow.get("kind"))
    r_403 = c.request("forbidden.json")
    check(r_403["kind"] == "permission_denied" and r_403["status"] == 403, "A.permission", r_403.get("kind"))
    r_404 = c.request("missing.json")
    check(r_404["kind"] == "not_found" and r_404["status"] == 404, "A.not_found", r_404.get("kind"))
    c2 = HttpClient(base_url, work, timeout=3, retries=1)
    r_bad = c2.request("badjson.json")
    check(r_bad["kind"] == "ok", "A.badjson_http_ok")

    # ---------------- ops plan (atomic success)
    plan = {
        "description": "Collect source C, merge duplicate identity into src-b, restore deleted record",
        "operations": [
            {"op": "insert", "table": "items", "conflict_keys": ["key"],
             "values": {"key": "src-c2", "title": "Trial registry record (migrated)",
                        "doi": "10.5555/selfcheck.2024.003", "year": 2024, "collection_id": 1},
             "on_conflict": "fail"},
            {"op": "insert", "table": "items", "conflict_keys": ["key"], "on_conflict": "ignore",
             "values": {"key": "src-c2", "title": "duplicate insert attempt",
                        "doi": "10.5555/selfcheck.2024.004", "year": 2024, "collection_id": 1}},
            {"op": "update", "table": "items", "where": {"key": "src-a"},
             "expected": {"year": 2024}, "set": {"title": "Sleep extension and episodic memory: a randomised trial"}},
            {"op": "merge", "keep": {"table": "items", "where": {"key": "src-b"}},
             "drop": {"table": "items", "where": {"key": "dup-b"}},
             "alias": {"table": "item_aliases",
                       "values": {"item_id": "{keep.id}", "alias": "{drop.key}",
                                  "reason": "duplicate identity merged during migration"}}},
            {"op": "delete", "table": "items", "where": {"key": "restore-me"}},
            {"op": "restore", "table": "items", "where": {"key": "restore-me"}},
            {"op": "exec", "sql": "SELECT COUNT(*) FROM items", "params": []},
        ],
    }
    write_json(work / "ops_plan.json", plan)
    run("apply_ops.py", "--work", work, "--mode", "atomic")
    ot = read_json(work / "ops_trace.json", {})
    check(ot.get("committed") is True and ot.get("rolled_back") is False, "A.ops_committed")
    statuses = [o.get("status") for o in ot.get("operations", [])]
    check(statuses == ["applied", "skipped_duplicate", "applied", "merged", "applied", "restored", "applied"],
          "A.ops_statuses", str(statuses))
    merged = ot["operations"][3]
    check(any(r.get("table") == "creators" and r.get("rows") == 1 for r in merged.get("repointed", [])),
          "A.merge_repointed", str(merged.get("repointed")))
    check((merged.get("aliases") or [{}])[0].get("values", {}).get("alias") == "dup-b", "A.merge_alias",
          str(merged.get("aliases")))
    check((ot.get("state") or {}).get("integrity_check") == "ok", "A.ops_integrity")
    check(not (ot.get("state") or {}).get("foreign_key_violations"), "A.ops_fk")
    # target state checks
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    items = {r["key"]: dict(r) for r in conn.execute("SELECT * FROM items").fetchall()}
    check("src-c2" in items and items["src-c2"]["title"] == "Trial registry record (migrated)",
          "A.insert_state", str(sorted(items)))
    check("dup-b" not in items, "A.merge_drop_deleted")
    check("restore-me" in items and items["restore-me"]["title"].startswith("Record deleted"),
          "A.restore_state", str(items.get("restore-me")))
    aliases = [dict(r) for r in conn.execute("SELECT * FROM item_aliases").fetchall()]
    check(len(aliases) == 1 and aliases[0]["alias"] == "dup-b" and aliases[0]["item_id"] == 2,
          "A.alias_state", str(aliases))
    creators = conn.execute("SELECT COUNT(*) FROM creators WHERE item_id=2").fetchone()[0]
    check(creators == 2, "A.creator_repoint_state", str(creators))
    conn.close()

    # checks + verify
    checks = {"checks": [
        {"id": "new_item_present", "query": "SELECT COUNT(*) FROM items WHERE key=?", "params": ["src-c2"],
         "expect": {"equals": 1}, "description": "migrated source C present"},
        {"id": "duplicate_merged", "query": "SELECT COUNT(*) FROM items WHERE key=?", "params": ["dup-b"],
         "expect": {"equals": 0}, "description": "duplicate identity removed"},
        {"id": "alias_recorded", "query": "SELECT alias FROM item_aliases WHERE item_id=2",
         "expect": "dup-b", "description": "alias recorded for the kept identity"},
        {"id": "creators_repointed", "query": "SELECT COUNT(*) FROM creators WHERE item_id=2",
         "expect": {"equals": 2}, "description": "creators repointed to kept item"},
        {"id": "restored_row", "query": "SELECT COUNT(*) FROM items WHERE key='restore-me' AND year=2020",
         "expect": {"equals": 1}, "description": "deleted row restored from backup"},
        {"id": "no_duplicate_doi", "query": "SELECT COUNT(*) FROM (SELECT doi FROM items WHERE doi IS NOT NULL "
                                             "GROUP BY doi HAVING COUNT(*)>1)",
         "expect": {"equals": 0}, "description": "no duplicate DOI remains"},
        {"id": "sources_collected", "query": "SELECT COUNT(DISTINCT doi) FROM items WHERE doi IN "
                                              "('10.5555/selfcheck.2024.001','10.5555/selfcheck.2023.002',"
                                              "'10.5555/selfcheck.2024.003')",
         "expect": {"min": 3}, "description": "all three sources have a row"},
    ]}
    write_json(work / "checks.json", checks)
    run("verify_ops.py", "--work", work, expect_rc=0)
    ver = read_json(work / "verification.json", {})
    check(ver.get("result") == "PASS" and ver.get("failed") == 0, "A.verify_pass",
          json.dumps(ver.get("checks"), ensure_ascii=False)[:500])
    run("verify_ops.py", "--work", work, expect_rc=0)  # idempotent verification
    run("finalize.py", "--input", inp, "--work", work, "--output", out)
    res = read_json(out / "result.json", {})
    for f in contract:
        check(f in res, "A.field_" + f, str(res.get(f)))
    check(res.get("status") == "ok", "A.status_ok", str(res.get("status")))
    check((out / "workflow_state.sqlite").exists(), "A.db_copied")
    check((out / "workflow_report.md").exists() and (out / "operation_trace.md").exists(), "A.reports")
    check((out / "verification.json").exists() and res.get("verification", {}).get("result") == "PASS",
          "A.verification_file")
    tr = [json.loads(l) for l in (out / "operation_trace.jsonl").read_text().splitlines() if l.strip()]
    check(any(s["phase"] == "sqlite" for s in tr) and any(s["phase"] == "http" for s in tr),
          "A.trace_phases", str(sorted({s['phase'] for s in tr})))
    check([s["step_order"] for s in tr] == list(range(1, len(tr) + 1)), "A.trace_order")
    fr = read_json(out / "failure_recovery.json", {})
    kinds = {f.get("kind") for f in fr.get("failures", [])}
    check({"cross_origin_redirect", "timeout", "permission_denied", "not_found"} <= kinds,
          "A.failure_kinds", str(kinds))
    ev = read_json(out / "evidence_map.json", {})
    check(ev.get("source_registry_count") == 3 and len(ev.get("sources", [])) == 3, "A.evidence_sources",
          str(ev.get("source_registry_count")))
    check(len(ev.get("http_requests", [])) >= 10, "A.evidence_http", str(len(ev.get("http_requests", []))))
    check(len(ev.get("verification_queries", [])) >= 7, "A.evidence_verify")

    # ---------------- negative: atomic rollback
    neg = base / "neg_atomic"
    copy_db(base / "pristine.sqlite", neg / "library.sqlite")
    nwork = neg / "work"
    nwork.mkdir(parents=True, exist_ok=True)
    write_json(nwork / "input_manifest.json", {
        "case_id": "SELF-AUTO-NEG", "output_contract": contract,
        "db_candidates": [{"path": "library.sqlite", "abs_path": str(neg / "library.sqlite")}],
        "materials": [], "urls": []})
    run("inspect_db.py", "--work", nwork)
    bad_plan = {"operations": [
        {"op": "insert", "table": "items", "conflict_keys": ["key"], "on_conflict": "fail",
         "values": {"key": "neg-new", "title": "Should be rolled back", "doi": None, "year": 2024,
                    "collection_id": 1}},
        {"op": "update", "table": "items", "where": {"key": "src-a"}, "expected": {"year": 1999},
         "set": {"title": "should not apply"}},
    ]}
    write_json(nwork / "ops_plan.json", bad_plan)
    run("apply_ops.py", "--work", nwork, "--mode", "atomic")
    nt = read_json(nwork / "ops_trace.json", {})
    check(nt.get("committed") is False and nt.get("rolled_back") is True, "N.atomic_rollback_flag")
    check(nt.get("state", {}).get("before_sha256") == nt.get("state", {}).get("after_sha256"),
          "N.atomic_unchanged")
    check(any(o.get("status") == "conflict" for o in nt.get("operations", [])), "N.atomic_conflict_recorded",
          str([o.get("status") for o in nt.get("operations", [])]))
    c3 = sqlite3.connect(str(neg / "library.sqlite"))
    check(c3.execute("SELECT COUNT(*) FROM items WHERE key='neg-new'").fetchone()[0] == 0,
          "N.atomic_no_insert")
    c3.close()

    # ---------------- per_op recovery
    copy_db(base / "pristine.sqlite", neg / "library2.sqlite")
    nwork2 = neg / "work2"
    shutil.copytree(nwork, nwork2)
    write_json(nwork2 / "state_before.json", {**read_json(nwork / "state_before.json", {}),
                                              "path": str(neg / "library2.sqlite")})
    per_plan = {"operations": [
        {"op": "update", "table": "items", "where": {"key": "src-a"}, "expected": {"year": 1999},
         "set": {"title": "conflict"}},
        {"op": "insert", "table": "items", "conflict_keys": ["key"], "on_conflict": "fail",
         "values": {"key": "per-op-new", "title": "Applied after a conflict", "doi": None,
                    "year": 2024, "collection_id": 1}},
    ]}
    write_json(nwork2 / "ops_plan.json", per_plan)
    run("apply_ops.py", "--work", nwork2, "--db", neg / "library2.sqlite", "--mode", "per_op")
    pt = read_json(nwork2 / "ops_trace.json", {})
    check(pt.get("committed") is True and pt.get("rolled_back") is False, "P.per_op_commit")
    check([o.get("status") for o in pt.get("operations", [])] == ["conflict", "applied"], "P.per_op_statuses",
          str([o.get("status") for o in pt.get("operations", [])]))
    c4 = sqlite3.connect(str(neg / "library2.sqlite"))
    check(c4.execute("SELECT COUNT(*) FROM items WHERE key='per-op-new'").fetchone()[0] == 1,
          "P.per_op_inserted")
    check(c4.execute("SELECT title FROM items WHERE key='src-a'").fetchone()[0].startswith("Sleep extension"),
          "P.conflict_op_rolled_back")
    c4.close()

    # ---------------- dry-run changes nothing
    copy_db(base / "pristine.sqlite", neg / "library3.sqlite")
    nwork3 = neg / "work3"
    shutil.copytree(nwork, nwork3)
    dry_plan = {"operations": [
        {"op": "insert", "table": "items", "conflict_keys": ["key"], "on_conflict": "fail",
         "values": {"key": "dry-new", "title": "Dry run", "doi": None, "year": 2024, "collection_id": 1}}]}
    write_json(nwork3 / "ops_plan.json", dry_plan)
    run("apply_ops.py", "--work", nwork3, "--db", neg / "library3.sqlite", "--dry-run")
    dt = read_json(nwork3 / "ops_trace.json", {})
    check(dt.get("committed") is False and dt.get("state", {}).get("changed") is False, "D.dry_run_no_change")
    check(dt.get("summary", {}).get("applied") == 1, "D.dry_run_simulated", str(dt.get("summary")))

    # ---------------- degraded: no DB, unreachable service
    d_inp, d_work, d_out = make_case(base / "caseD", {
        "case_id": "SELF-AUTO-DEGRADED",
        "output_contract": contract,
        "datasette_url": "http://127.0.0.1:%d" % 1}, {"source.txt": "A source without a database."},
        "Degraded synthetic task.")
    run("probe_env.py", "--work", d_work)
    run("discover_input.py", "--input", d_inp, "--work", d_work)
    run("inspect_db.py", "--work", d_work)
    run("source_registry.py", "--input", d_inp, "--work", d_work)
    run("datasette_client.py", "probe", "--base-url", "http://127.0.0.1:1", "--work", d_work,
        "--retries", "0", "--timeout", "1")
    run("apply_ops.py", "--work", d_work)
    run("verify_ops.py", "--work", d_work, expect_rc=1)
    run("finalize.py", "--input", d_inp, "--work", d_work, "--output", d_out)
    dres = read_json(d_out / "result.json", {})
    check(dres.get("status") in ("failed", "partial"), "E.degraded_status", str(dres.get("status")))
    check(all(f in dres for f in contract), "E.degraded_contract")
    dfr = read_json(d_out / "failure_recovery.json", {})
    dkinds = {f.get("kind") for f in dfr.get("failures", [])}
    check("no_database" in dkinds and "connection_refused" in dkinds, "E.degraded_failures", str(dkinds))
    du = read_json(d_out / "uncertainties.json", {})
    check(any("SQLite target missing" in str(u.get("item", "")) for u in du.get("items", [])),
          "E.degraded_uncertainty")

    # ---------------- odd inputs: only task.md
    e_inp = base / "caseE" / "input"
    write_text(e_inp / "task.md", "No case.json, no database, no materials.")
    e_work, e_out = base / "caseE" / "work", base / "caseE" / "output"
    run("discover_input.py", "--input", e_inp, "--work", e_work)
    em = read_json(e_work / "input_manifest.json", {})
    check(em.get("case_id") == "UNKNOWN" and em.get("output_contract"), "F.defaults")
    run("inspect_db.py", "--work", e_work)
    run("finalize.py", "--input", e_inp, "--work", e_work, "--output", e_out)
    eres = read_json(e_out / "result.json", {})
    check(eres.get("status") == "failed" and eres.get("case_id") == "UNKNOWN", "F.graceful",
          str(eres.get("status")))
    check(all(f in eres for f in ["case_id", "status", "workflow_result", "operation_trace",
                                  "failure_recovery", "evidence_map", "uncertainties"]), "F.contract_fields")

    srv.shutdown()
    passed = sum(1 for c in CHECKS if c[0])
    total = len(CHECKS)
    print("RESULT: %s (%d/%d checks)" % ("PASS" if passed == total else "FAIL", passed, total))
    if opts.get("keep"):
        print("BASE=" + str(base))
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
