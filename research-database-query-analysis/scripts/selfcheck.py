#!/usr/bin/env python3
"""End-to-end self-check on a synthetic database-analysis case.

  python3 scripts/selfcheck.py --work /tmp/db-selfcheck

Builds a synthetic SQLite database (measurements + batches) and a sites.csv, with
missing values, an exact duplicate row, an outlier, a broken join-less query, a
write attempt and a fan-out query. Runs the full pipeline (snapshot profile →
draft plan → SQL → cleaning/stats/SVG charts → answers → validate → assemble)
and exercises the validator's negative gates.
"""
from __future__ import annotations

import argparse
import copy
import csv
import json
import math
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from auditlib import read_json, write_json  # noqa: E402


def run_script(name, *args, expect_ok=True):
    p = subprocess.run([sys.executable, str(SCRIPT_DIR / name), *args], capture_output=True, text=True)
    if expect_ok and p.returncode != 0:
        raise RuntimeError(f"{name} failed ({p.returncode}):\n{p.stdout}\n{p.stderr}")
    return p


def build_inputs(inp: Path):
    (inp / "materials").mkdir(parents=True, exist_ok=True)
    db = inp / "materials" / "lab.sqlite"
    if db.exists():
        db.unlink()
    conn = sqlite3.connect(str(db))
    conn.execute("""CREATE TABLE batches (
        batch_id TEXT PRIMARY KEY, operator TEXT NOT NULL, reactor TEXT, site TEXT,
        started_on TEXT)""")
    conn.executemany(
        "INSERT INTO batches VALUES (?,?,?,?,?)",
        [("B1", "Alice", "R1", "North", "2027-01-05"), ("B2", "Bob", "R1", "North", "2027-01-12"),
         ("B3", "Carol", "R2", "South", "2027-01-19"), ("B4", "Dave", "R2", "South", "2027-01-26")],
    )
    conn.execute("""CREATE TABLE measurements (
        sample_id TEXT NOT NULL, batch_id TEXT NOT NULL, treatment TEXT, temp_C REAL,
        yield_pct REAL, impurity_pct REAL, measured_at TEXT,
        FOREIGN KEY (batch_id) REFERENCES batches(batch_id))""")
    rows = []
    for i in range(1, 41):
        batch = f"B{(i - 1) // 10 + 1}"
        treatment = "ABC"[i % 3]
        temp = 20.0 + i * 0.25
        imp = 0.8 + (i % 7) * 0.15
        effect = {"A": 0.0, "B": 2.5, "C": -1.5}[treatment]
        y = 45.0 + 1.15 * temp + effect + 2.0 * math.sin(i * 0.7) - 1.2 * imp
        rows.append([f"S{i:03d}", batch, treatment, round(temp, 2), round(y, 2), round(imp, 3),
                     f"2027-02-{(i % 28) + 1:02d}"])
    # missing values
    rows[4][4] = None   # S005 yield missing
    rows[16][4] = None  # S017 yield missing
    rows[22][3] = None  # S023 temp missing
    # outlier
    rows[29][4] = 150.0
    # exact duplicate row of S010 (all columns identical)
    rows.append(list(rows[9]))
    conn.executemany("INSERT INTO measurements VALUES (?,?,?,?,?,?,?)", rows)
    conn.commit()
    conn.close()
    with open(inp / "materials" / "sites.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["site", "country", "region"])
        w.writerow(["North", "China", "East Asia"])
        w.writerow(["South", "China", "East Asia"])
    case = {
        "case_id": "SELF-DB-01",
        "title": "Reaction yield database analysis (synthetic self-check)",
        "objective": "Query the lab database and analyse the determinants of yield_pct across treatments and batches.",
        "table": "measurements",
        "target": "yield_pct",
        "features": ["temp_C", "impurity_pct"],
        "group_by": ["treatment"],
        "data_dictionary": {
            "measurements": {
                "sample_id": {"description": "Unique sample identifier", "type": "text"},
                "batch_id": {"description": "Batch identifier; joins to batches.batch_id", "type": "text"},
                "treatment": {"description": "Catalyst treatment arm (A/B/C)", "type": "category"},
                "temp_C": {"description": "Reaction temperature", "unit": "°C", "type": "numeric"},
                "yield_pct": {"description": "HPLC yield of the target product", "unit": "%", "type": "numeric"},
                "impurity_pct": {"description": "Total impurity area percent", "unit": "%", "type": "numeric"},
                "measured_at": {"description": "Measurement date (YYYY-MM-DD, synthetic)", "type": "date"},
            },
            "batches": {
                "batch_id": {"description": "Batch identifier (primary key)", "type": "text"},
                "operator": {"description": "Operator who ran the batch", "type": "category"},
                "reactor": {"description": "Reactor identifier", "type": "category"},
                "site": {"description": "Site code; joins to sites.site", "type": "text"},
                "started_on": {"description": "Batch start date", "type": "date"},
            },
        },
        "questions": [
            {"id": "Q1", "question": "How many measurements are in the database, and how many per treatment?"},
            {"id": "Q2", "question": "What is the mean yield_pct per treatment (after removing exact duplicate rows)?"},
            {"id": "Q3", "question": "What is the R-squared of the OLS regression of yield_pct on temp_C and impurity_pct?"},
        ],
        "output_contract": {
            "analysis_results": "analysis_results.json",
            "cleaned_data": "cleaned_data.csv",
            "summary_statistics": "summary_statistics.csv",
            "quality_report": "quality_report.json",
            "query_results": "query_results.json",
            "sql_queries": "sql_queries.sql",
            "charts": "charts_manifest.json",
            "data_dictionary": "data_dictionary.json",
            "report": "report.md",
            "result": "result.json",
        },
    }
    write_json(inp / "case.json", case)
    (inp / "materials" / "codebook.md").write_text(
        "# Codebook\n\n| column | type | description |\n|---|---|---|\n"
        "| yield_pct | numeric | HPLC yield percentage of the target product |\n"
        "| temp_C | numeric | Reaction temperature in degrees Celsius |\n",
        encoding="utf-8",
    )
    (inp / "task.md").write_text(
        "# Research database querying and analysis (synthetic self-check)\n\n"
        "Read the data dictionary, run SQL queries, clean with logged rules, compute statistics, "
        "draw charts, and report answers with evidence.\n",
        encoding="utf-8",
    )
    return case


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/tmp/db-selfcheck")
    args = ap.parse_args(argv)
    root = Path(args.work)
    if root.exists():
        shutil.rmtree(root)
    work = root / "case"
    inp = work / "input"
    passed = failed = 0

    def check(cond, name, detail=""):
        nonlocal passed, failed
        if cond:
            passed += 1
            print("  PASS", name)
        else:
            failed += 1
            print("  FAIL", name, detail)

    case = build_inputs(inp)

    # ---------------- discovery / snapshot / profile
    run_script("discover_input.py", "--input", str(inp), "--work", str(work))
    manifest = read_json(work / "input_manifest.json")
    check(manifest.get("case_id") == "SELF-DB-01", "discover: case_id")
    check(len(manifest.get("questions") or []) == 3, "discover: 3 questions")
    check(any(f.endswith("lab.sqlite") for f in manifest.get("db_files") or []), "discover: sqlite found")
    check(any(f.endswith("sites.csv") for f in manifest.get("data_files") or []), "discover: csv found")
    check((manifest.get("output_contract") or {}).get("sql_queries", {}).get("filename") == "sql_queries.sql", "discover: contract mapping")

    run_script("inspect_db.py", "--work", str(work))
    schema = read_json(work / "schema.json")
    tables = {t["table"]: t for t in schema["tables"]}
    check(set(tables) == {"measurements", "batches", "sites"}, "inspect: snapshot tables", str(set(tables)))
    check(tables["measurements"]["rows"] == 41, "inspect: 41 raw measurement rows (40 + duplicate)", tables["measurements"]["rows"])
    check(tables["batches"]["rows"] == 4, "inspect: batches rows")
    check(tables["sites"]["rows"] == 2, "inspect: csv table rows")
    cols_m = {c["name"]: c for c in tables["measurements"]["columns"]}
    check(cols_m["yield_pct"]["missing"] == 2, "inspect: yield_pct missing 2", cols_m["yield_pct"]["missing"])
    check(cols_m["yield_pct"]["max"] == 150.0, "inspect: outlier max 150", cols_m["yield_pct"]["max"])
    check(tables["measurements"]["duplicate_groups_full_row"] == 1, "inspect: duplicate group detected", tables["measurements"]["duplicate_groups_full_row"])
    jc = schema["join_candidates"]
    jm = next((j for j in jc if j["left_table"] == "measurements" and j["left_column"] == "batch_id" and j["right_table"] == "batches"), None)
    check(jm is not None and jm["right_column"] == "batch_id" and jm["cardinality"] == "N:1" and not jm["fanout_risk"], "inspect: join candidate measurements->batches N:1", str(jm)[:200])
    check(schema["dictionary_coverage"]["documented_columns"] >= 8, "inspect: dictionary coverage", schema["dictionary_coverage"])
    fields = read_json(work / "field_dictionary.json")
    yf = next(f for f in fields["columns"] if f["table"] == "measurements" and f["column"] == "yield_pct")
    check(yf["dictionary_status"] == "documented" and "HPLC" in (yf["description"] or ""), "inspect: field description from dictionary")
    check((work / "schema.md").exists() and "join candidates" in (work / "schema.md").read_text(encoding="utf-8"), "inspect: schema.md")

    # ---------------- draft plan
    run_script("plan_analysis.py", "--work", str(work))
    plan = read_json(work / "analysis_plan.draft.json")
    check(plan["table"] == "measurements" and plan["target"] == "yield_pct", "plan: table/target")
    check(plan["features"][:2] == ["temp_C", "impurity_pct"], "plan: features", plan["features"])
    check(plan["group_by"] == ["treatment"], "plan: group_by", plan["group_by"])
    ctypes = [c["type"] for c in plan["charts"]]
    check("histogram" in ctypes and "boxplot" in ctypes and "scatter" in ctypes and "heatmap" in ctypes, "plan: chart types", ctypes)
    write_json(work / "analysis_plan.json", plan)

    # ---------------- queries (bad column first, then fixed; write attempt; fan-out)
    write_json(work / "queries.json", {"queries": [
        {"id": "Q1", "purpose": "count measurements per treatment", "sql": "SELECT treatment, COUNT(*) AS n FROM measurements GROUP BY treatment ORDER BY treatment"},
        {"id": "Q2", "purpose": "mean yield_pct per treatment (raw; duplicates visible)", "sql": "SELECT treatment, ROUND(AVG(yield_pct), 4) AS mean_yield, COUNT(yield_pct) AS n FROM measurements GROUP BY treatment ORDER BY treatment"},
        {"id": "Q3", "purpose": "join measurements to batches (operator) — limited", "sql": "SELECT m.sample_id, m.yield_pct, b.operator FROM measurements m JOIN batches b ON m.batch_id = b.batch_id ORDER BY m.sample_id LIMIT 5"},
        {"id": "Q4", "purpose": "count rows (first attempt has a typo)", "sql": "SELECT COUNT(*) AS n FROM measurements WHERE nonexistent_col = 1"},
        {"id": "Q5", "purpose": "attempted delete must be rejected (read-only)", "sql": "DELETE FROM measurements"},
        {"id": "Q6", "purpose": "cross join count (fan-out demo)", "sql": "SELECT COUNT(*) AS n FROM measurements m JOIN batches b ON 1 = 1"},
    ]})
    run_script("run_queries.py", "--work", str(work))
    qr = read_json(work / "query_results.json")
    q = {r["id"]: r for r in qr["queries"]}
    check(q["Q1"]["status"] == "ok" and q["Q1"]["row_count"] == 3, "queries: Q1 grouped counts")
    check(q["Q4"]["status"] == "error" and "no such column" in (q["Q4"].get("error") or ""), "queries: bad column error captured")
    check("nonexistent_col" in (q["Q4"].get("suggestion") or "") or "closest" in (q["Q4"].get("suggestion") or ""), "queries: error suggestion", q["Q4"].get("suggestion"))
    check(q["Q5"]["status"] == "rejected", "queries: write attempt rejected")
    check(q["Q6"]["status"] == "ok" and q["Q6"].get("fanout_warning"), "queries: fan-out warning", q["Q6"].get("fanout_warning"))
    check((work / "query_log.jsonl").exists() and (work / "all_queries.sql").exists(), "queries: log + all_queries.sql")
    # fix Q4 and re-run; add notes for Q5/Q6
    fixed = copy.deepcopy(json.loads((work / "queries.json").read_text()))
    for qd in fixed["queries"]:
        if qd["id"] == "Q4":
            qd["sql"] = "SELECT COUNT(*) AS n FROM measurements"
            qd["purpose"] = "count rows (fixed: unknown column removed); returns 41 raw rows, 40 after duplicate removal"
    write_json(work / "queries.json", fixed)
    run_script("run_queries.py", "--work", str(work))
    qr = read_json(work / "query_results.json")
    q = {r["id"]: r for r in qr["queries"]}
    check(q["Q4"]["status"] == "ok" and q["Q4"]["row_count"] == 1 and q["Q4"]["rows"][0][0] == 41, "queries: Q4 fixed -> 41")
    write_json(work / "query_notes.json", {
        "Q5": "DELETE is rejected by the read-only guard (mode=ro + query_only); kept in the log as a guarded attempt, no data changed.",
        "Q6": "Deliberate cross join (no join key) — demonstrates row inflation 41x4=164; used only as a fan-out check, not for analysis.",
    })

    # ---------------- cleaning / stats / charts
    run_script("clean_and_stats.py", "--work", str(work))
    st = read_json(work / "stats_results.json")
    check(st["n_raw"] == 41 and st["n_cleaned"] == 40, "stats: n_raw 41 -> n_cleaned 40", (st["n_raw"], st["n_cleaned"]))
    check(st["quality"]["duplicates"]["rows_removed_as_duplicates"] == 1, "stats: duplicate removed")
    check(st["quality"]["row_count_reconciliation"]["balanced"] is True, "stats: row reconciliation balanced")
    check(st["quality"]["missing_raw"]["yield_pct"]["count"] == 2, "stats: missing count reported")
    check(st["quality"]["outliers"]["yield_pct"]["n_iqr"] >= 1, "stats: outlier flagged")
    sm = {s["column"]: s for s in st["summary_stats"]}
    check("yield_pct" in sm and sm["yield_pct"]["n"] == 38, "stats: yield n=38 (2 missing)", sm.get("yield_pct", {}).get("n"))
    check(st["tests"]["regression"] is not None and not st["tests"]["regression"].get("error"), "stats: regression computed")
    reg = st["tests"]["regression"]
    check(reg["target"] == "yield_pct" and reg["features"] == ["temp_C", "impurity_pct"] and reg["r2"] is not None, "stats: regression target/features/r2")
    check(any(g["group_by"] == "treatment" and g["group"] == "A" and "yield_pct" in g["metrics"] for g in st["group_stats"]), "stats: group stats by treatment")
    check(len(st["tests"]["group_comparison"]) >= 1 and st["tests"]["group_comparison"][0]["p"] is not None, "stats: ANOVA with p")
    check(len(st["tests"]["assumptions"]) >= 3, "stats: assumption checks")
    cm = st["charts_manifest"]
    check(len(cm) >= 4 and all((work / c["file"]).exists() for c in cm), "charts: svg files created", [c["type"] for c in cm])
    check(all(c["rationale"] for c in cm), "charts: rationale present")
    check((work / "cleaned_data.csv").exists() and len((work / "cleaned_data.csv").read_text(encoding="utf-8").splitlines()) == 41, "stats: cleaned csv 40 rows + header")

    # ---------------- answers (computed values + evidence)
    mean_a = next(g["metrics"]["yield_pct"]["mean"] for g in st["group_stats"] if g["group_by"] == "treatment" and g["group"] == "A")
    rows_q1 = q["Q1"]["rows"]
    answers = {"case_id": "SELF-DB-01", "answers": [
        {"question_id": "Q1", "question": case["questions"][0]["question"],
         "answer": "41 rows raw (one exact duplicate); " + ", ".join(f"{r[0]}={r[1]}" for r in rows_q1),
         "value": 41, "evidence": [{"type": "query", "ref": "Q1"}, {"type": "query", "ref": "Q4"}],
         "uncertainty": "row count includes one exact duplicate row; 40 unique rows after the logged dedup rule"},
        {"question_id": "Q2", "question": case["questions"][1]["question"],
         "answer": f"Treatment A mean yield_pct after dedup = {mean_a:.4f} (group_stats); see summary/group stats.",
         "value": round(mean_a, 6), "evidence": [{"type": "group", "ref": f"group_stats:treatment:A:yield_pct:mean"}, {"type": "query", "ref": "Q2"}],
         "uncertainty": "means use raw missing handling (report; no imputation); outlier 150% retained in mean"},
        {"question_id": "Q3", "question": case["questions"][2]["question"],
         "answer": f"OLS R^2 = {reg['r2']:.4f} on n={reg['n']} complete rows (temp_C + impurity_pct).",
         "value": round(reg["r2"], 6), "evidence": [{"type": "test", "ref": "tests.regression.r2"}],
         "uncertainty": "associational fit; residual diagnostics not computed"},
    ], "uncertainties": ["Q5 write attempt rejected by read-only guard", "Q6 cross-join fan-out warning is expected and explained in query_notes"]}
    write_json(work / "answers.json", answers)

    # ---------------- validate + assemble
    run_script("validate_outputs.py", "--work", str(work))
    val = read_json(work / "validation.json")
    check(val["ok"] is True, "validate: passes", json.dumps(val["errors"], ensure_ascii=False)[:500])
    out = work / "output"
    run_script("assemble_outputs.py", "--work", str(work), "--output", str(out))
    result = read_json(out / "result.json")
    check(result["case_id"] == "SELF-DB-01" and result["status"] == "ok", "assemble: case_id/status", result["status"])
    check(len(result["result"]["answers"]) == 3, "assemble: 3 answers")
    for f in ("analysis_results.json", "cleaned_data.csv", "summary_statistics.csv", "quality_report.json",
              "query_results.json", "query_log.jsonl", "sql_queries.sql", "charts_manifest.json",
              "data_dictionary.json", "field_dictionary.md", "schema.md", "evidence.json", "code_manifest.json",
              "reproduce.sh", "checklist.json", "report.md", "charts"):
        check((out / f).exists(), f"assemble: {f}")
    check(len(result["result"]["summary"]["charts"]) >= 4, "assemble: charts in result")
    check(result["output_contract_map"].get("sql_queries", {}).get("file") == "sql_queries.sql", "assemble: contract map")
    check(result.get("charts") == "charts_manifest.json", "assemble: contract field echoed")
    rep = (out / "report.md").read_text(encoding="utf-8")
    for topic in ("缺失", "重复", "异常值", "假设", "图表", "查询", "字段"):
        check(topic in rep, f"report covers {topic}")
    binary_ext = {".png", ".pdf", ".docx", ".pptx", ".xlsx", ".jpg"}
    check(not any(p.suffix.lower() in binary_ext for p in out.rglob("*")), "assemble: outputs text only")
    # post-assembly validation with report present
    shutil.copy(out / "report.md", work / "report.md")
    run_script("validate_outputs.py", "--work", str(work))
    check(read_json(work / "validation.json")["ok"] is True, "validate: passes with report present")

    # ---------------- negative gates
    base_work = work

    def neg(name, mutate, needle):
        nw = root / ("neg_" + name.replace(" ", "_").replace("/", "_")[:40])
        if nw.exists():
            shutil.rmtree(nw)
        shutil.copytree(base_work, nw)
        mutate(nw)
        p = run_script("validate_outputs.py", "--work", str(nw), expect_ok=False)
        ok = p.returncode != 0 and needle in p.stdout
        check(ok, f"negative: {name}", p.stdout[-400:] if not ok else "")

    def edit_json(nw, fname, fn):
        p = nw / fname
        d = read_json(p)
        fn(d)
        write_json(p, d)

    def n_nraw(nw):
        edit_json(nw, "stats_results.json", lambda d: d.__setitem__("n_raw", d["n_raw"] + 1))

    def n_mean(nw):
        edit_json(nw, "stats_results.json", lambda d: d["summary_stats"][0].__setitem__("mean", d["summary_stats"][0]["mean"] + 5))

    def n_drop_answer(nw):
        edit_json(nw, "answers.json", lambda d: d["answers"].pop())

    def n_bad_ref(nw):
        edit_json(nw, "answers.json", lambda d: d["answers"][0]["evidence"].append({"type": "query", "ref": "Q99"}))

    def n_wrong_value(nw):
        def f(d):
            for a in d["answers"]:
                if a["question_id"] == "Q2":
                    a["value"] = a["value"] + 3
        edit_json(nw, "answers.json", f)

    def n_write_executed(nw):
        def f(d):
            for r in d["queries"]:
                if r["id"] == "Q5":
                    r["status"] = "ok"
                    r["error"] = None
        edit_json(nw, "query_results.json", f)

    def n_unresolved_query(nw):
        def f(d):
            d["queries"].append({"id": "Q99", "purpose": "unknown table", "sql": "SELECT * FROM nope", "status": "error",
                                 "error": "no such table: nope", "columns": [], "rows": [], "row_count": 0,
                                 "truncated": False, "fanout_warning": None, "elapsed_ms": 1})
        edit_json(nw, "query_results.json", f)

    def n_chart_missing(nw):
        for p in (nw / "charts").glob("*.svg"):
            p.write_text("", encoding="utf-8")
            break

    def n_field_missing(nw):
        def f(d):
            d["columns"] = [c for c in d["columns"] if c["column"] != "impurity_pct"]
        edit_json(nw, "field_dictionary.json", f)

    def n_rules_missing(nw):
        edit_json(nw, "stats_results.json", lambda d: d.__setitem__("cleaning_rules", []))

    def n_reconcile(nw):
        edit_json(nw, "stats_results.json", lambda d: d.__setitem__("n_cleaned", d["n_cleaned"] - 1))

    def n_report_topic(nw):
        p = nw / "report.md"
        if p.exists():
            p.write_text(p.read_text(encoding="utf-8").replace("缺失值", "值").replace("缺失", "空"), encoding="utf-8")

    def n_cleaned_rows(nw):
        p = nw / "cleaned_data.csv"
        lines = p.read_text(encoding="utf-8").splitlines()
        p.write_text("\n".join(lines[:-2]) + "\n", encoding="utf-8")

    neg("raw row count mismatch", n_nraw, "stats.n_raw")
    neg("summary mean mismatch", n_mean, "mean")
    neg("missing answer", n_drop_answer, "has no answer")
    neg("bad evidence ref", n_bad_ref, "does not resolve")
    neg("answer value disagrees with stat", n_wrong_value, "disagrees")
    neg("write SQL marked ok", n_write_executed, "write/DDL")
    neg("unresolved query error", n_unresolved_query, "unresolved")
    neg("empty chart file", n_chart_missing, "file missing/empty")
    neg("field dictionary missing column", n_field_missing, "field_dictionary missing")
    neg("cleaning rules dropped", n_rules_missing, "cleaning_rules")
    neg("row reconciliation broken", n_reconcile, "cleaned_data.csv has")
    neg("report topic missing", n_report_topic, "does not cover topic")
    neg("cleaned csv row count", n_cleaned_rows, "cleaned_data.csv has")

    print(f"\nRESULT: {'PASS' if failed == 0 else 'FAIL'} ({passed}/{passed + failed} checks)")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
