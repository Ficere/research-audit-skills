#!/usr/bin/env python3
"""Hard gates for the database analysis outputs.

Checks (errors block assembly):
  * snapshot tables exist and raw row count / missing / duplicate groups in the quality
    report match a fresh read of snapshot.sqlite
  * row-count reconciliation balances and cleaned_data.csv has n_cleaned rows with the
    table's columns; summary statistics are recomputed from cleaned_data.csv and must agree
  * every SQL query has a status; write/DDL statements are rejected; failed queries must be
    fixed (later ok attempt with the same id) or explained in query_notes.json /
    uncertainties; fan-out warnings must be explained
  * if case.json declares questions, answers.json covers each id exactly once, each answer
    has a non-empty answer + resolvable evidence (query/stat/test/field/chart/quality/group),
    and numeric answers that cite a stat must match the recomputed value
  * quality topic coverage (missing, duplicates, outliers, assumptions, charts, queries,
    fields/joins) is present in the report; chart files exist and carry a rationale; every
    main-table column has a field-dictionary row
  * source hashes match the input files; query_log.jsonl parses; snapshot is not modified

Usage: python3 validate_outputs.py --work /app/work
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditlib import read_json, write_json  # noqa: E402
import statslib as st  # noqa: E402

WRITE_RE = re.compile(r"^\s*(INSERT|UPDATE|DELETE|REPLACE|DROP|ALTER|CREATE|ATTACH|DETACH|VACUUM|REINDEX|ANALYZE|PRAGMA\s+\w+\s*=)", re.I)


def is_missing(v):
    return v is None or (isinstance(v, str) and v.strip() == "")


def close(a, b, eps=1e-6, abs_tol=1e-6):
    if a is None and b is None:
        return True
    if a is None or b is None:
        return False
    try:
        return abs(float(a) - float(b)) <= max(abs_tol, eps * max(abs(float(a)), abs(float(b)), 1.0))
    except (TypeError, ValueError):
        return False


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args(argv)
    work = Path(args.work)
    errors, warnings = [], []

    def err(m):
        errors.append(m)

    def warn(m):
        warnings.append(m)

    manifest = read_json(work / "input_manifest.json", {}) or {}
    schema = read_json(work / "schema.json", {}) or {}
    fields = read_json(work / "field_dictionary.json", {}) or {}
    queries = read_json(work / "query_results.json", {}) or {}
    qdir = work / "queries.json"
    raw_queries = read_json(qdir, {}) if qdir.exists() else {}
    stats = read_json(work / "stats_results.json", {}) or {}
    answers = read_json(work / "answers.json", {}) or {}
    notes = read_json(work / "query_notes.json", {}) or {}
    plan_path = work / "analysis_plan.json" if (work / "analysis_plan.json").exists() else work / "analysis_plan.draft.json"
    plan = read_json(plan_path, {}) or {}
    snap = work / "snapshot.sqlite"
    counts = {}

    # ---------------- schema
    tables = {t["table"]: t for t in schema.get("tables", [])}
    if not tables:
        err("schema has no tables (no DB/CSV source loaded)")
    if not snap.exists():
        err("snapshot.sqlite missing")
    table = stats.get("table") or plan.get("table")
    tprof = tables.get(table)
    if tprof is None:
        err(f"main table {table!r} not in schema")
    counts["tables"] = len(tables)

    # ---------------- raw table verification against snapshot
    if tprof and snap.exists():
        conn = sqlite3.connect(f"file:{snap}?mode=ro", uri=True)
        try:
            cols = [c["name"] for c in tprof["columns"]]
            n_raw_sql = conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
            rows_db = conn.execute(f'SELECT {", ".join(chr(34)+c.replace(chr(34),chr(34)*2)+chr(34) for c in cols)} FROM "{table}"').fetchall()
            if stats.get("n_raw") is not None and stats.get("n_raw") != n_raw_sql:
                err(f"stats.n_raw={stats.get('n_raw')} != snapshot row count {n_raw_sql}")
            q = stats.get("quality") or {}
            for c in cols:
                raw_missing = sum(1 for r in rows_db if is_missing(r[cols.index(c)]))
                reported = (q.get("missing_raw") or {}).get(c, {}).get("count")
                if reported is not None and reported != raw_missing:
                    err(f"quality.missing_raw[{c}]={reported} != recomputed {raw_missing}")
            from collections import Counter
            keys = Counter(tuple("" if v is None else str(v) for v in r) for r in rows_db)
            dup_groups = sum(1 for _k, n in keys.items() if n > 1)
            try:
                rep_dup = (q.get("duplicates") or {}).get("full_row_duplicate_groups")
                if rep_dup is not None and rep_dup != dup_groups:
                    err(f"duplicate groups reported {rep_dup} != recomputed {dup_groups}")
            except Exception:  # noqa: BLE001
                pass
        except sqlite3.Error as exc:
            err(f"cannot read snapshot table {table}: {exc}")
        finally:
            conn.close()

    # ---------------- row reconciliation + cleaned CSV + summary recomputation
    q = stats.get("quality") or {}
    rec = q.get("row_count_reconciliation") or {}
    if rec:
        try:
            bal = rec.get("raw", 0) - rec.get("removed_duplicates", 0) - rec.get("removed_missing", 0) == rec.get("cleaned")
            if not bal or rec.get("balanced") is False:
                err(f"row-count reconciliation does not balance: {rec.get('identity')}")
            if rec.get("cleaned") != stats.get("n_cleaned"):
                err("reconciliation.cleaned != stats.n_cleaned")
        except Exception:  # noqa: BLE001
            err("malformed row_count_reconciliation")
    else:
        err("quality.row_count_reconciliation missing")
    cleaned_path = work / "cleaned_data.csv"
    if not cleaned_path.exists():
        err("cleaned_data.csv missing")
        rows = []
        header = []
    else:
        with open(cleaned_path, encoding="utf-8") as fh:
            rr = list(csv.reader(fh))
        header = rr[0] if rr else []
        rows = rr[1:] if len(rr) > 1 else []
        if len(rows) != stats.get("n_cleaned"):
            err(f"cleaned_data.csv has {len(rows)} rows but n_cleaned={stats.get('n_cleaned')}")
        if tprof and header and set(header) != {c["name"] for c in tprof["columns"]}:
            err("cleaned_data.csv columns do not match the main table columns")
        # recompute summary stats
        idx = {c: i for i, c in enumerate(header)}
        for s in stats.get("summary_stats", []):
            c = s["column"]
            if c not in idx:
                err(f"summary_stats column {c} not in cleaned_data.csv")
                continue
            vals = []
            for r in rows:
                v = r[idx[c]] if idx[c] < len(r) else ""
                if v == "":
                    continue
                try:
                    vals.append(float(v))
                except ValueError:
                    err(f"non-numeric value in cleaned_data.csv column {c}: {v!r}")
            if s.get("n") is not None and s["n"] != len(vals):
                err(f"summary_stats[{c}].n={s['n']} != recomputed {len(vals)}")
            if not close(s.get("mean"), st.mean(vals), eps=1e-6, abs_tol=1e-6):
                err(f"summary_stats[{c}].mean={s.get('mean')} != recomputed {st.mean(vals)}")
            if not close(s.get("sd"), st.sd(vals), eps=1e-5, abs_tol=1e-5):
                err(f"summary_stats[{c}].sd={s.get('sd')} != recomputed {st.sd(vals)}")
            if not close(s.get("median"), st.median(vals), eps=1e-6, abs_tol=1e-6):
                err(f"summary_stats[{c}].median={s.get('median')} != recomputed {st.median(vals)}")

    # ---------------- cleaning rules logged
    rules = stats.get("cleaning_rules") or []
    rule_names = {r.get("rule") for r in rules}
    if "drop_duplicates" not in rule_names:
        err("cleaning_rules must record the duplicate rule (applied or not)")
    if not any(str(r.get("rule", "")).startswith("missing") or "drop_rows" in str(r.get("rule", "")) or "impute" in str(r.get("rule", "")) for r in rules):
        err("cleaning_rules must record the missing-value policy")
    if not any("outlier" in str(r.get("rule", "")) or "clip" in str(r.get("rule", "")) for r in rules):
        err("cleaning_rules must record the outlier policy")
    removed_any = (stats.get("n_raw") or 0) - (stats.get("n_cleaned") or 0)
    if removed_any > 0:
        logged = sum((r.get("rows_removed") or 0) for r in rules)
        if logged != removed_any:
            err(f"rows removed ({removed_any}) not fully explained by cleaning_rules (logged {logged})")

    # ---------------- SQL queries
    qlist = queries.get("queries") or []
    qids = [r.get("id") for r in qlist]
    counts["queries"] = len(qlist)
    if len(qids) != len(set(qids)):
        err("duplicate query ids in query_results.json")
    raw_list = []
    if isinstance(raw_queries, dict):
        raw_list = raw_queries.get("queries") or []
    elif isinstance(raw_queries, list):
        raw_list = raw_queries
    for qd in raw_list:
        sql = str(qd.get("sql") or "") if isinstance(qd, dict) else ""
        if WRITE_RE.match(sql):
            # must have been rejected
            qid = qd.get("id") if isinstance(qd, dict) else ""
            res = next((r for r in qlist if r.get("id") == qid), None)
            if res is None or res.get("status") != "rejected":
                err(f"write/DDL statement in queries.json was not rejected: {qid}")
    for r in qlist:
        if r.get("status") not in ("ok", "ok_empty", "error", "rejected"):
            err(f"query {r.get('id')}: invalid status {r.get('status')!r}")
        sql = str(r.get("sql") or "")
        if r.get("status") in ("ok", "ok_empty") and WRITE_RE.match(sql):
            err(f"query {r.get('id')}: write/DDL statement executed read-only? status={r.get('status')}")
        if r.get("status") in ("error", "rejected"):
            if not r.get("error"):
                err(f"query {r.get('id')}: failed without an error message")
            # resolved later?
            log_path = work / "query_log.jsonl"
            resolved = False
            if log_path.exists():
                entries = []
                for line in log_path.read_text(encoding="utf-8").splitlines():
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        entries.append(json.loads(line))
                    except json.JSONDecodeError:
                        err("query_log.jsonl has an unparsable line")
                err_ts = min((e.get("executed_at", "") for e in entries if e.get("id") == r.get("id") and e.get("status") in ("error", "rejected")), default="")
                resolved = any(e.get("id") == r.get("id") and str(e.get("status", "")).startswith("ok") and str(e.get("executed_at", "")) > err_ts for e in entries)
            explained = (isinstance(notes, dict) and r.get("id") in notes) or any(
                r.get("id") in str(u) for u in (answers.get("uncertainties") or []) + (stats.get("notes") or [])
            )
            if not resolved and not explained:
                err(f"query {r.get('id')}: unresolved {r.get('status')} (fix and re-run, or explain in query_notes.json/uncertainties)")
        if r.get("fanout_warning"):
            explained = (isinstance(notes, dict) and r.get("id") in notes) or any(r.get("id") in str(u) for u in (answers.get("uncertainties") or []))
            if not explained:
                warn(f"query {r.get('id')}: fan-out warning not explained in query_notes/uncertainties")
    if (work / "all_queries.sql").exists() is False and qlist:
        err("all_queries.sql missing")

    # ---------------- questions / answers
    questions = manifest.get("questions") or []
    answers_list = answers.get("answers") or []
    counts["answers"] = len(answers_list)
    if answers.get("case_id") and answers.get("case_id") != manifest.get("case_id"):
        err("answers.json case_id mismatch")
    if questions:
        q_by_id = {str(q.get("id")): q for q in questions}
        ans_ids = [str(a.get("question_id")) for a in answers_list]
        if len(ans_ids) != len(set(ans_ids)):
            err("duplicate question_id in answers.json")
        for qid, qq in q_by_id.items():
            if qid not in ans_ids:
                err(f"question {qid} has no answer in answers.json")
        for a in answers_list:
            if str(a.get("question_id")) not in q_by_id:
                err(f"answer for unknown question_id {a.get('question_id')!r}")
    # always validate answers evidence
    stat_by_col = {s["column"]: s for s in stats.get("summary_stats", [])}
    charts_m = {c["id"]: c for c in stats.get("charts_manifest", [])}
    field_set = {(f["table"], f["column"]) for f in fields.get("columns", [])}
    group_stats = stats.get("group_stats") or []
    tests = stats.get("tests") or {}
    quality = stats.get("quality") or {}
    query_by_id = {r["id"]: r for r in qlist}

    def resolve_evidence(e):
        if not isinstance(e, dict):
            return False, "not an object"
        typ = str(e.get("type") or "").lower()
        ref = str(e.get("ref") or "")
        if typ == "query":
            r = query_by_id.get(ref)
            if not r:
                return False, f"unknown query {ref}"
            if r.get("status") not in ("ok", "ok_empty"):
                return False, f"query {ref} status {r.get('status')}"
            return True, ""
        if typ in ("stat", "summary", "summary_stats"):
            parts = ref.split(":")
            if len(parts) >= 2 and parts[0] in ("summary_stats", "summary", "stat"):
                parts = parts[1:]
            if len(parts) >= 2 and parts[0] in stat_by_col and parts[1] in ("n", "mean", "sd", "median", "q1", "q3", "min", "max", "skew", "kurtosis", "n_missing"):
                return True, ""
            return False, f"unknown summary stat ref {ref}"
        if typ == "test":
            rr = ref
            for pref in ("tests.", "test."):
                if rr.startswith(pref):
                    rr = rr[len(pref):]
            if rr in ("regression", "group_comparison", "categorical_association", "assumptions"):
                return True, ""
            for k in ("regression", "group_comparison", "categorical_association", "assumptions"):
                if rr.startswith(k + ".") or rr.startswith(k + ":"):
                    return True, ""
            return False, f"unknown test ref {ref}"
        if typ == "field":
            parts = ref.split(".", 1)
            if len(parts) == 2 and (parts[0], parts[1]) in field_set:
                return True, ""
            return False, f"unknown field ref {ref}"
        if typ == "chart":
            return (ref in charts_m), ("" if ref in charts_m else f"unknown chart {ref}")
        if typ == "quality":
            return (ref.split(".")[0] in quality), ("" if ref.split(".")[0] in quality else f"unknown quality key {ref}")
        if typ in ("group", "group_stats"):
            if ref.startswith("group_stats:"):
                ref = ref[len("group_stats:"):]
            parts = ref.split(":")
            if len(parts) >= 4:
                for g in group_stats:
                    if str(g.get("group_by")) == parts[0] and str(g.get("group")) == parts[1] and parts[2] in (g.get("metrics") or {}) and parts[3] in (g["metrics"][parts[2]] or {}):
                        return True, ""
            return False, f"unknown group stat ref {ref}"
        if typ == "snapshot":
            return any(ref == s["snapshot_table"] for s in schema.get("table_sources") or []), f"unknown snapshot table {ref}"
        return False, f"unknown evidence type {typ}"

    for a in answers_list:
        qid = a.get("question_id")
        if not str(a.get("answer") or "").strip():
            err(f"answer {qid}: answer text empty")
        ev = a.get("evidence") or []
        if not ev:
            err(f"answer {qid}: evidence missing")
        for e in ev:
            ok, why = resolve_evidence(e)
            if not ok:
                err(f"answer {qid}: evidence does not resolve: {why}")
            elif isinstance(e, dict) and str(e.get("type", "")).lower() in ("stat", "summary", "summary_stats"):
                ref = str(e.get("ref") or "")
                parts = ref.split(":")
                if len(parts) >= 3 and parts[0] in ("summary_stats", "summary", "stat"):
                    parts = parts[1:]
                if len(parts) >= 2 and parts[0] in stat_by_col and a.get("value") is not None:
                    sv = stat_by_col[parts[0]].get(parts[1])
                    if sv is not None and not close(a.get("value"), sv, eps=1e-3, abs_tol=1e-3):
                        err(f"answer {qid}: value {a.get('value')} disagrees with {ref} ({sv})")
            elif isinstance(e, dict) and str(e.get("type", "")).lower() in ("group", "group_stats") and a.get("value") is not None:
                ref = str(e.get("ref") or "")
                if ref.startswith("group_stats:"):
                    ref = ref[len("group_stats:"):]
                parts = ref.split(":")
                if len(parts) >= 4:
                    for g in group_stats:
                        if str(g.get("group_by")) == parts[0] and str(g.get("group")) == parts[1]:
                            mm = (g.get("metrics") or {}).get(parts[2]) or {}
                            sv = mm.get(parts[3])
                            if sv is not None and not close(a.get("value"), sv, eps=1e-3, abs_tol=1e-3):
                                err(f"answer {qid}: value {a.get('value')} disagrees with {ref} ({sv})")
                            break

    # ---------------- report topic coverage
    rep_path = work / "report.md"
    if not rep_path.exists():
        # report.md is generated by the assembler; check the assembled output if present
        rep_path = work / "output" / "report.md"
    if rep_path.exists():
        txt = rep_path.read_text(encoding="utf-8")
        for label, pat in [("missing values", r"缺失"), ("duplicates", r"重复"), ("outliers", r"异常值|离群"),
                           ("statistical assumptions", r"假设"), ("charts", r"图表"), ("queries/code", r"查询|SQL"),
                           ("fields", r"字段"), ("joins", r"连接")]:
            if not re.search(pat, txt):
                err(f"report does not cover topic: {label}")
    else:
        warn("report.md not found yet (assembler creates it); topic coverage not checked")

    # ---------------- charts
    charts_manifest = stats.get("charts_manifest") or []
    counts["charts"] = len(charts_manifest)
    numeric_cols = [c["name"] for c in (tprof or {}).get("columns", []) if c.get("numeric")]
    if numeric_cols and not charts_manifest and not (stats.get("quality", {}).get("categorical_summary")):
        warn("no charts produced although numeric columns exist")
    for c in charts_manifest:
        f = work / c.get("file", "")
        if not f.exists() or f.stat().st_size == 0:
            err(f"chart {c.get('id')}: file missing/empty: {c.get('file')}")
        elif not str(c.get("file", "")).lower().endswith((".svg", ".png")):
            err(f"chart {c.get('id')}: unsupported file type {c.get('file')}")
        if len(str(c.get("rationale") or "")) < 4:
            err(f"chart {c.get('id')}: rationale missing")
        for col in c.get("columns") or []:
            if col and col not in [x["name"] for x in (tprof or {}).get("columns", [])]:
                err(f"chart {c.get('id')}: column {col} not in table")
    if not (stats.get("tests") or {}).get("assumptions"):
        err("statistical assumption checks missing from tests")
    # group_by/columns sanity
    for g in plan.get("group_by") or []:
        if g not in [c["name"] for c in (tprof or {}).get("columns", [])]:
            err(f"plan.group_by {g} not a column")
    if plan.get("target") and plan.get("target") not in [c["name"] for c in (tprof or {}).get("columns", [])]:
        err(f"plan.target {plan.get('target')} not a column")

    # ---------------- field dictionary coverage
    if tprof:
        have = {(f["table"], f["column"]) for f in fields.get("columns", [])}
        missing_cols = [(tprof["table"], c["name"]) for c in tprof["columns"] if (tprof["table"], c["name"]) not in have]
        if missing_cols:
            err(f"field_dictionary missing column(s) of the main table: {missing_cols[:8]}")
    cov = schema.get("dictionary_coverage") or {}
    if cov.get("total_columns") and cov.get("documented_columns", 0) == 0:
        warn("no column has an explicit data-dictionary description; all field explanations are inferred from data")

    # ---------------- source hashes
    inp = manifest.get("input_dir") or "/input"
    for s in schema.get("table_sources") or []:
        p = Path(inp) / s["source_file"]
        if p.exists():
            if sha256_file(p) != s.get("sha256"):
                err(f"snapshot source hash mismatch for {s['source_file']} (input changed?)")

    # ---------------- query log parse
    log_path = work / "query_log.jsonl"
    if log_path.exists():
        for i, line in enumerate(log_path.read_text(encoding="utf-8").splitlines(), 1):
            if line.strip():
                try:
                    json.loads(line)
                except json.JSONDecodeError:
                    err(f"query_log.jsonl line {i} is not JSON")
    elif qlist:
        err("query_log.jsonl missing although queries were run")

    result = {
        "ok": not errors,
        "case_id": manifest.get("case_id"),
        "counts": counts,
        "errors": errors,
        "warnings": warnings,
    }
    write_json(work / "validation.json", result)
    print(f"validate: {'PASS' if result['ok'] else 'FAIL'}  {json.dumps(counts, ensure_ascii=False)}")
    for e in errors:
        print("  ERROR:", e)
    for w in warnings[:20]:
        print("  warn :", w)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
