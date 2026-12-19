#!/usr/bin/env python3
"""Draft a cleaning / statistics / chart plan from the schema and case hints.

Writes work/analysis_plan.draft.json. The agent should review it against the
task and data dictionary and save work/analysis_plan.json (or keep the draft
and note that in limitations). Nothing here invents data; it only chooses the
main table, a plausible target/group column and chart types by data shape.

Usage: python3 plan_analysis.py --work /app/work
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditlib import read_json, write_json  # noqa: E402

TARGET_NAMES = {"target", "label", "class", "quality", "strength", "response", "outcome", "y",
                "concrete_compressive_strength", "compressive_strength", "species", "type", "wine", "grade",
                "result", "score", "value", "price", "yield"}


def choose_target(table_profile, hints):
    cols = {c["name"]: c for c in table_profile["columns"]}
    for h in hints or []:
        if h and h in cols:
            return h
    lower = {k.lower(): k for k in cols}
    for h in hints or []:
        if h and str(h).lower() in lower:
            return lower[str(h).lower()]
    for name in TARGET_NAMES:
        if name in lower:
            return lower[name]
    for c in table_profile["columns"]:
        n = c["name"].lower()
        if any(k in n for k in ("target", "label", "class", "quality", "strength", "response", "outcome", "species")):
            return c["name"]
    return ""


def plan_charts(table_profile, target, features, group_by, max_charts=8):
    cols = {c["name"]: c for c in table_profile["columns"]}
    numeric = [f for f in features if cols[f]["numeric"]]
    cats = [g for g in group_by if not cols[g]["numeric"]]
    charts = []
    n = 0

    def add(ctype, **kw):
        nonlocal n
        if n >= max_charts:
            return
        n += 1
        charts.append({"id": f"CH{n}", "type": ctype, **kw})

    target_num = bool(target and cols.get(target, {}).get("numeric"))
    target_cat = bool(target and not cols.get(target, {}).get("numeric"))
    if target_num:
        add("histogram", column=target, rationale="target distribution shape / skew / outliers before modelling")
        if cats:
            add("boxplot", column=target, group_by=cats[0], rationale="compare target distribution across groups (median/spread/outliers)")
        if numeric:
            add("scatter", x=numeric[0], y=target, rationale="inspect relationship and non-linearity between the first predictor and the target")
        if len(numeric) >= 2:
            add("heatmap", columns=numeric[:8], rationale="correlation matrix across numeric variables (direction/magnitude/ collinearity)")
        for f in numeric[:2]:
            add("histogram", column=f, rationale="check predictor distribution (skew/outliers) before regression")
    elif target_cat:
        add("bar", column=target, rationale="class balance / counts of the categorical target")
        for f in numeric[:3]:
            add("boxplot", column=f, group_by=target, rationale="compare numeric distribution across target classes")
        if len(numeric) >= 2:
            add("heatmap", columns=numeric[:8], rationale="correlation matrix across numeric variables")
    else:
        for f in numeric[:3]:
            add("histogram", column=f, rationale="univariate distribution of a numeric variable")
        for c in cats[:2]:
            if cols[c]["distinct"] <= 30:
                add("bar", column=c, rationale="counts of a categorical variable")
        if len(numeric) >= 2:
            add("scatter", x=numeric[0], y=numeric[1], rationale="pairwise relationship between two numeric variables")
            add("heatmap", columns=numeric[:8], rationale="correlation matrix across numeric variables")
    # de-duplicate scatter pairs
    seen, out = set(), []
    for c in charts:
        key = (c["type"], c.get("column"), c.get("x"), c.get("y"), c.get("group_by"))
        if key in seen:
            continue
        seen.add(key)
        out.append(c)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args(argv)
    work = Path(args.work)
    manifest = read_json(work / "input_manifest.json", {}) or {}
    schema = read_json(work / "schema.json")
    if not schema:
        print("missing schema.json; run inspect_db.py first")
        return 2
    tables = schema.get("tables", [])
    if not tables:
        print("no tables in snapshot; check input db/csv files")
        return 2
    hints = manifest.get("target_hints", {}) or {}
    table_name = hints.get("table")
    if not table_name or table_name not in {t["table"] for t in tables}:
        table_name = max(tables, key=lambda t: t.get("rows") or 0)["table"]
    table_profile = next(t for t in tables if t["table"] == table_name)
    target = choose_target(table_profile, [hints.get("target")] + list(hints.get("features") or []))
    cols = {c["name"]: c for c in table_profile["columns"]}
    features = [f for f in (hints.get("features") or []) if f in cols]
    if not features:
        features = [c["name"] for c in table_profile["columns"] if c["name"] != target and c["numeric"]]
    group_by = [g for g in (hints.get("group_by") or []) if g in cols]
    if not group_by and target and not cols[target]["numeric"]:
        group_by = [target]
    if not group_by:
        group_by = [c["name"] for c in table_profile["columns"]
                    if c["name"] != target and not c["numeric"] and 2 <= c["distinct"] <= 20][:2]
    plan = {
        "case_id": manifest.get("case_id") or schema.get("case_id"),
        "table": table_name,
        "target": target,
        "features": features,
        "group_by": group_by,
        "key_columns": [c["name"] for c in table_profile["columns"] if c["unique_key_candidate"]],
        "cleaning": {
            "drop_duplicates": True,
            "required_columns": [],
            "missing_policy": "report",
            "outlier_policy": "report",
            "iqr_k": 1.5,
            "notes": "default: exact duplicate rows dropped (logged); missing/outliers reported, not dropped or imputed",
        },
        "charts": plan_charts(table_profile, target, features, group_by),
        "questions": manifest.get("questions") or [],
        "notes": [
            "Review this draft against the task and data dictionary before running clean_and_stats.py.",
            "Set cleaning.missing_policy/outlier_policy explicitly if the task asks for cleaning; every action is logged.",
        ],
    }
    out = work / "analysis_plan.draft.json"
    write_json(out, plan)
    print(f"wrote {out}")
    print(f"table: {table_name}  target: {target or '(none)'}  features: {features[:8]}  group_by: {group_by}")
    print(f"charts: {[(c['id'], c['type'], c.get('column') or c.get('x')) for c in plan['charts']]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
