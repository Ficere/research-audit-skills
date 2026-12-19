#!/usr/bin/env python3
"""End-to-end self-check on a synthetic (self-made, non-hidden) case.

Usage:
  python3 scripts/selfcheck.py --work /tmp/da-selfcheck

Builds a 38-row synthetic CSV + a SQLite DB from schema.sql, runs discover -> profile ->
analyze -> finalize with the real scripts, independently re-computes expected statistics,
and asserts: cleaning accounting, descriptive stats, perfect correlation/regression, group
comparison, SQL result, SVG figures, determinism, contract gate, a rejected write query and
a rejected missing-field finalize. Prints RESULT: PASS (n/n checks).
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent


def run(script, *args, expect=0):
    cmd = [sys.executable, str(HERE / script), *map(str, args)]
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    p = subprocess.run(cmd, capture_output=True, text=True, env=env)
    if expect is not None and p.returncode != expect:
        raise AssertionError(f"{script} exit={p.returncode} (expected {expect})\nSTDOUT:\n{p.stdout}\nSTDERR:\n{p.stderr}")
    return p


def build_case(root):
    inp = root / "input"
    inp.mkdir(parents=True, exist_ok=True)
    rows = []
    for i in range(1, 31):
        rows.append({"id": i, "site": "A" if i <= 15 else "B", "x": i, "y": 2 * i + 1, "note": "ok"})
    for i in (1, 2, 3):
        rows.append({"id": i, "site": "A" if i <= 15 else "B", "x": i, "y": 2 * i + 1, "note": "ok"})
    for i in (34, 35, 36):
        rows.append({"id": i, "site": "B", "x": i, "y": "NA", "note": "missing_y"})
    rows.append({"id": 37, "site": "A", "x": "NA", "y": 75, "note": "missing_x"})
    rows.append({"id": 38, "site": "A", "x": 38, "y": 999, "note": "excluded"})
    with open(inp / "measurements.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["id", "site", "x", "y", "note"])
        w.writeheader()
        w.writerows(rows)
    (inp / "schema.sql.txt").write_text(
        "CREATE TABLE measurements_raw (id INTEGER PRIMARY KEY, site TEXT NOT NULL, x REAL, y REAL);\n"
        "-- values are inserted by the caller's script; this file documents the DB schema.\n",
        encoding="utf-8")
    # create the actual sqlite database at runtime (never shipped in the package)
    db = inp / "lab.sqlite"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE measurements_raw (id INTEGER PRIMARY KEY, site TEXT NOT NULL, x REAL, y REAL)")
    con.executemany("INSERT INTO measurements_raw VALUES (?,?,?,?)",
                    [(1, "A", 1, 3), (2, "A", 2, 5), (3, "B", 3, 7),
                     (4, "B", 4, 9), (5, "C", 5, 11), (6, "A", 6, 13)])
    con.commit()
    con.close()
    (inp / "data_dictionary.md").write_text(
        "# Data dictionary (synthetic)\n\n- `id`: specimen id (integer, unique before duplicates)\n"
        "- `site`: collection site A/B\n- `x`: dose level (numeric)\n- `y`: response (numeric)\n"
        "- `note`: `ok` | `missing_y` | `missing_x` | `excluded` (fixture labels)\n", encoding="utf-8")
    (inp / "task.md").write_text(
        "# Synthetic task (self-check fixture)\nClean the table, describe it, correlate x/y, compare y "
        "between sites, regress y on x, run the SQL count, and draw figures.\n", encoding="utf-8")
    case = {
        "case_id": "SELF-DA-01",
        "output_contract": [
            "cleaning_summary", "descriptive_statistics", "correlation", "group_comparison",
            "regression", "sql_result", "figures", "findings",
        ],
    }
    (inp / "case.json").write_text(json.dumps(case, ensure_ascii=False, indent=2), encoding="utf-8")
    return inp


def plan_obj(input_dir, plan_path):
    plan = {
        "case_id": "SELF-DA-01",
        "datasets": {
            "measurements": {"path": "measurements.csv", "format": "csv"},
            "lab.measurements_raw": {"path": "lab.sqlite", "format": "sqlite", "table": "measurements_raw"},
        },
        "steps": [
            {"id": "clean1", "type": "clean", "dataset": "measurements",
             "description": "drop exact duplicates, drop rows missing x or y, drop the fixture-excluded row",
             "rules": [
                 {"op": "drop_duplicates"},
                 {"op": "drop_missing", "columns": ["x", "y"]},
                 {"op": "filter", "column": "note", "cmp": "ne", "value": "excluded"},
             ]},
            {"id": "desc1", "type": "describe", "dataset": "measurements",
             "columns": ["x", "y"], "groupby": "site"},
            {"id": "corr1", "type": "correlation", "dataset": "measurements", "columns": ["x", "y"],
             "method": "pearson"},
            {"id": "cmp1", "type": "compare", "dataset": "measurements", "value": "y", "by": "site",
             "method": "welch_t"},
            {"id": "reg1", "type": "regression", "dataset": "measurements", "y": "y", "x": ["x"]},
            {"id": "sql1", "type": "sql", "db": "lab.sqlite",
             "query": "SELECT site, COUNT(*) AS n, AVG(y) AS mean_y FROM measurements_raw GROUP BY site ORDER BY site"},
            {"id": "fig_hist", "type": "plot", "dataset": "measurements", "kind": "hist", "x": "y",
             "title": "Response distribution", "xlabel": "y (units)", "ylabel": "specimens"},
            {"id": "fig_scatter", "type": "plot", "dataset": "measurements", "kind": "scatter",
             "x": "x", "y": "y", "groupby": "site", "title": "Response vs dose"},
            {"id": "fig_box", "type": "plot", "dataset": "measurements", "kind": "box",
             "y": "y", "by": "site", "title": "Response by site"},
            {"id": "fig_bar", "type": "plot", "dataset": "measurements", "kind": "bar",
             "x": "site", "title": "Specimens per site"},
        ],
    }
    plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    return plan


def close(a, b, tol=1e-9):
    return a is not None and abs(a - b) <= tol * max(1.0, abs(b))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/tmp/da-selfcheck")
    a = ap.parse_args()
    root = Path(a.work)
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    inp = build_case(root)
    work, out, out2 = root / "work", root / "out", root / "out_repeat"
    work.mkdir(); out.mkdir()
    checks = []

    def ok(name, cond, detail=""):
        checks.append({"name": name, "ok": bool(cond), "detail": str(detail)[:300]})
        if not cond:
            print(f"FAIL {name}: {detail}")

    # 0. discover
    p = run("discover.py", "--input", inp, "--output", out)
    info = json.loads(p.stdout)
    ok("discover.case_id", info["case_id"] == "SELF-DA-01", info["case_id"])
    ok("discover.contract_fields", info["contract_fields"] == [
        "cleaning_summary", "descriptive_statistics", "correlation", "group_comparison",
        "regression", "sql_result", "figures", "findings"], info["contract_fields"])
    ok("discover.manifest", (out / "input_manifest.json").exists())

    # 1. profile
    p = run("profile.py", "--input", inp, "--out", work / "profile.json")
    profile = json.loads((work / "profile.json").read_text())
    by_name = {t["name"]: t for t in profile["tables"]}
    ok("profile.discovers_csv_and_sqlite", "measurements" in by_name and "lab.measurements_raw" in by_name,
       sorted(by_name))
    m = by_name["measurements"]
    ok("profile.rows", m["n_rows"] == 38, m["n_rows"])
    ok("profile.missing_y", m["column_profiles"]["y"]["n_missing"] == 3,
       m["column_profiles"]["y"]["n_missing"])
    ok("profile.numeric_type", m["column_profiles"]["x"]["type_hint"] == "numeric")
    ok("profile.duplicates", m["n_duplicate_rows"] == 3, m["n_duplicate_rows"])
    ok("profile.sqlite_rows", by_name["lab.measurements_raw"]["n_rows"] == 6)
    ok("profile.text_doc", any("data_dictionary" in d["path"] for d in profile["text_documents"]))

    # 2. analyze
    plan_path = work / "analysis_plan.json"
    plan_obj(inp, plan_path)
    run("analyze.py", "--plan", plan_path, "--input", inp, "--out", out)
    stats = json.loads((out / "stats.json").read_text())
    ok("analyze.status", stats["status"] == "complete", stats.get("errors"))
    st = stats["steps"]
    clean = st["clean1"]["result"]
    ok("clean.rows_before", clean["rows_before"] == 38, clean["rows_before"])
    ok("clean.rows_after", clean["rows_after"] == 30, clean["rows_after"])
    rules = {r["op"]: r for r in clean["rules"]}
    ok("clean.drop_duplicates", rules["drop_duplicates"]["rows_removed"] == 3, rules["drop_duplicates"])
    ok("clean.drop_missing", rules["drop_missing"]["rows_removed"] == 4, rules["drop_missing"])
    ok("clean.filter", rules["filter"]["rows_removed"] == 1, rules["filter"])

    # independent recomputation: y = 2*x + 1 for x = 1..30
    xs = list(range(1, 31))
    ys = [2 * x + 1 for x in xs]
    mean_x, mean_y = sum(xs) / 30.0, sum(ys) / 30.0
    sd_x = math.sqrt(sum((v - mean_x) ** 2 for v in xs) / 29)
    desc = st["desc1"]["result"]["stats"]
    ok("describe.n", desc["x"]["n"] == 30 and desc["y"]["n"] == 30, (desc["x"]["n"], desc["y"]["n"]))
    ok("describe.mean_x", close(desc["x"]["mean"], mean_x), desc["x"]["mean"])
    ok("describe.mean_y", close(desc["y"]["mean"], mean_y), desc["y"]["mean"])
    ok("describe.sd_x", close(desc["x"]["sd"], sd_x), desc["x"]["sd"])
    ok("describe.median_y", close(desc["y"]["median"], 32.0), desc["y"]["median"])
    ok("describe.group_y_means",
       close(st["desc1"]["result"]["groups"]["A"]["stats"]["y"]["mean"], 17.0)
       and close(st["desc1"]["result"]["groups"]["B"]["stats"]["y"]["mean"], 47.0),
       {k: v["stats"]["y"]["mean"] for k, v in st["desc1"]["result"]["groups"].items()})

    corr = st["corr1"]["result"]["pairs"][0]
    ok("correlation.perfect", close(corr["r"], 1.0, 1e-12), corr.get("r"))
    ok("correlation.n", corr["n"] == 30, corr.get("n"))
    ok("correlation.p", corr.get("p_two_sided") == 0.0, corr.get("p_two_sided"))

    cmp_ = st["cmp1"]["result"]
    test = cmp_["test"]
    ok("compare.means", close(test["mean"][0], 17.0) and close(test["mean"][1], 47.0), test["mean"])
    ok("compare.diff", close(test["diff"], -30.0), test["diff"])
    ok("compare.p_small", test["p_two_sided"] < 1e-6, test["p_two_sided"])
    ok("compare.ci_excludes_zero", test["ci95_diff"][1] < 0, test["ci95_diff"])
    ok("compare.cohens_d", close(test.get("cohens_d"), -30.0 / (2 * math.sqrt(20.0))), test.get("cohens_d"))

    reg = st["reg1"]["result"]
    coefs = {c["name"]: c for c in reg["coefficients"]}
    ok("regression.intercept", close(coefs["intercept"]["coef"], 1.0), coefs["intercept"]["coef"])
    ok("regression.slope", close(coefs["x"]["coef"], 2.0), coefs["x"]["coef"])
    ok("regression.r2", close(reg["r2"], 1.0), reg["r2"])
    ok("regression.n", reg["n"] == 30, reg["n"])
    ok("regression.residual_zero", max(abs(e) for e in reg["residuals"]) < 1e-9)

    sql = st["sql1"]["result"]
    ok("sql.rows", sql["n_rows"] == 3, sql["n_rows"])
    ok("sql.columns", sql["columns"] == ["site", "n", "mean_y"], sql["columns"])
    ok("sql.group_a", sql["rows"][0] == {"site": "A", "n": 3, "mean_y": 7.0}, sql["rows"][0])
    ok("sql.db_readonly_hash", len(sql["db_sha256"]) == 64)

    svgs = sorted(p.name for p in (out / "figures").glob("*.svg"))
    ok("figures.four_svgs", svgs == ["fig_bar.svg", "fig_box.svg", "fig_hist.svg", "fig_scatter.svg"], svgs)
    for name in svgs:
        text = (out / "figures" / name).read_text(encoding="utf-8")
        ok(f"figure.{name}.svg", text.lstrip().startswith("<svg") and "</svg>" in text and len(text) > 800,
           len(text))
    ok("figure.legend_group", "A" in (out / "figures" / "fig_scatter.svg").read_text())
    ok("clean.csv_written", (out / "clean" / "measurements.csv").exists()
       and len(list(csv.DictReader(open(out / "clean" / "measurements.csv")))) == 30)
    ok("analysis_log.steps", len(json.loads((out / "analysis_log.json").read_text())["steps"]) == 10)
    ok("checks.all_ok", json.loads((out / "checks.json").read_text())["all_ok"])

    # 3. determinism: same plan -> byte-identical stats.json
    run("analyze.py", "--plan", plan_path, "--input", inp, "--out", out2)
    ok("determinism.stats_bytes", (out / "stats.json").read_bytes() == (out2 / "stats.json").read_bytes())
    ok("determinism.svg_bytes",
       (out / "figures" / "fig_hist.svg").read_bytes() == (out2 / "figures" / "fig_hist.svg").read_bytes())

    # 4. finalize gate + result.json
    result_fields = {
        "cleaning_summary": {"rows_loaded": clean["rows_before"], "rows_final": clean["rows_after"],
                             "rules": clean["rules"]},
        "descriptive_statistics": {"n": 30, "mean_y": mean_y, "sd_y": math.sqrt(
            sum((v - mean_y) ** 2 for v in ys) / 29)},
        "correlation": {"pearson_r": 1.0, "n": 30},
        "group_comparison": {"diff_A_minus_B": -30.0, "p_two_sided": test["p_two_sided"],
                             "method": "welch_t"},
        "regression": {"intercept": 1.0, "slope": 2.0, "r2": 1.0},
        "sql_result": {"group_counts": {"A": 3, "B": 2, "C": 1}},
        "figures": ["figures/fig_hist.svg", "figures/fig_scatter.svg",
                    "figures/fig_box.svg", "figures/fig_bar.svg"],
        "findings": ["y increases linearly with x (slope 2, r=1); site B has higher y than site A"],
    }
    (work / "result_fields.json").write_text(json.dumps(result_fields, ensure_ascii=False, indent=2))
    p = run("finalize.py", "--input", inp, "--work", work, "--output", out)
    result = json.loads((out / "result.json").read_text())
    ok("finalize.case_id", result["case_id"] == "SELF-DA-01")
    ok("finalize.all_contract_fields", all(f in result for f in result_fields), sorted(result))
    ok("finalize.status", result["status"] == "complete", result.get("status"))
    ok("finalize.artifacts", len(result["artifacts"]) >= 15, len(result["artifacts"]))
    ok("finalize.sources", len(result["sources"]) >= 1 and result["sources"][0]["sha256"])
    ok("finalize.change_records", [c["op"] for c in result["change_records"]] ==
       ["drop_duplicates", "drop_missing", "filter"], result["change_records"])
    ok("finalize.validation_pass", json.loads((out / "validation.json").read_text())["gate"] == "PASS")

    # 5. negative: missing contract field -> gate FAIL (exit 1)
    bad_fields = dict(result_fields)
    bad_fields.pop("findings")
    (work / "result_fields.json").write_text(json.dumps(bad_fields))
    out_bad = root / "out_bad"
    shutil.copytree(out, out_bad)
    p = run("finalize.py", "--input", inp, "--work", work, "--output", out_bad, expect=1)
    ok("negative.finalize_missing_field_fails",
       json.loads((out_bad / "validation.json").read_text())["gate"] == "FAIL")

    # 6. negative: write SQL is refused, status becomes partial, no table written
    neg_plan = {
        "case_id": "SELF-DA-NEG",
        "datasets": {"measurements": {"path": "measurements.csv", "format": "csv"}},
        "steps": [{"id": "bad_sql", "type": "sql", "db": "lab.sqlite",
                   "query": "DELETE FROM measurements_raw"}],
    }
    (work / "neg_plan.json").write_text(json.dumps(neg_plan))
    neg_out = root / "out_neg"
    p = run("analyze.py", "--plan", work / "neg_plan.json", "--input", inp, "--out", neg_out, expect=0)
    neg_stats = json.loads((neg_out / "stats.json").read_text())
    ok("negative.sql_write_rejected", neg_stats["status"] == "partial"
       and "read-only" in neg_stats["errors"][0]["error"], neg_stats["errors"])
    con = sqlite3.connect(inp / "lab.sqlite")
    ok("negative.db_untouched", con.execute("SELECT COUNT(*) FROM measurements_raw").fetchone()[0] == 6)
    con.close()
    ok("negative.no_table_written", not (neg_out / "tables" / "bad_sql.csv").exists())

    # 7. missing (not zero) is preserved by the loader
    ok("missing.token_not_zero", m["column_profiles"]["y"]["n_missing"] == 3
       and m["column_profiles"]["y"]["mean"] < 70,
       (m["column_profiles"]["y"]["n_missing"], m["column_profiles"]["y"]["mean"]))

    passed = sum(1 for c in checks if c["ok"])
    print(f"RESULT: {'PASS' if passed == len(checks) else 'FAIL'} ({passed}/{len(checks)} checks)")
    print(json.dumps({"work": str(root), "checks": len(checks), "passed": passed,
                      "failed": [c["name"] for c in checks if not c["ok"]]}, ensure_ascii=False))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
