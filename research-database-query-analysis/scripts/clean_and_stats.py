#!/usr/bin/env python3
"""Apply the explicit cleaning plan, compute statistics/tests, and draw SVG charts.

Input : work/analysis_plan.json (or .draft.json), work/schema.json, work/snapshot.sqlite
Output: work/stats_results.json, work/cleaned_data.csv, work/summary_statistics.csv,
        work/charts_manifest.json, work/chart_selection.json, work/charts/*.svg

Every cleaning action is recorded (rule name, rows affected, before/after). By default
missing values and outliers are only reported; dropping/imputing/clipping happens only
when the plan asks for it. Statistics are computed on the cleaned rows; the quality
report describes the raw rows and reconciles the row counts.

Usage: python3 clean_and_stats.py --work /app/work
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sqlite3
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditlib import read_json, write_json  # noqa: E402
import statslib as st  # noqa: E402
import charts_svg as charts  # noqa: E402


def is_missing(v):
    return v is None or (isinstance(v, str) and v.strip() == "")


def to_float(v):
    if is_missing(v):
        return None
    if isinstance(v, bool):
        return float(v)
    if isinstance(v, (int, float)):
        return float(v)
    try:
        s = str(v).strip().replace(",", "")
        if s.endswith("%"):
            s = s[:-1]
        return float(s)
    except ValueError:
        return None


def q(name):
    return '"' + str(name).replace('"', '""') + '"'


def fmt_num(x, nd=6):
    if x is None:
        return ""
    if isinstance(x, float):
        if math.isnan(x) or math.isinf(x):
            return ""
        if abs(x - round(x)) < 1e-9:
            return str(int(round(x)))
        return f"{x:.{nd}f}".rstrip("0").rstrip(".")
    return str(x)


def fetch_rows(conn, table, cols):
    cur = conn.execute(f"SELECT {', '.join(q(c) for c in cols)} FROM {q(table)}")
    return [dict(zip(cols, row)) for row in cur.fetchall()]


def mode_of(values):
    vals = [v for v in values if not is_missing(v)]
    if not vals:
        return None
    c = Counter(vals)
    return c.most_common(1)[0][0]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args(argv)
    work = Path(args.work)
    manifest = read_json(work / "input_manifest.json", {}) or {}
    schema = read_json(work / "schema.json", {}) or {}
    plan_path = work / "analysis_plan.json" if (work / "analysis_plan.json").exists() else work / "analysis_plan.draft.json"
    plan = read_json(plan_path, {}) or {}
    snap = work / "snapshot.sqlite"
    if not schema or not snap.exists():
        print("missing schema.json/snapshot.sqlite; run inspect_db.py first")
        return 2
    table = plan.get("table")
    tprof = next((t for t in schema.get("tables", []) if t["table"] == table), None)
    if tprof is None:
        print(f"table {table!r} not in snapshot; available: {[t['table'] for t in schema.get('tables', [])]}")
        return 2
    cols = [c["name"] for c in tprof["columns"]]
    col_numeric = {c["name"]: bool(c["numeric"]) for c in tprof["columns"]}
    target = plan.get("target") or ""
    features = [f for f in (plan.get("features") or []) if f in cols and f != target]
    group_cols = [g for g in (plan.get("group_by") or []) if g in cols]
    cleaning = plan.get("cleaning") or {}
    key_cols = [k for k in (plan.get("key_columns") or []) if k in cols]

    conn = sqlite3.connect(f"file:{snap}?mode=ro", uri=True)
    rows_raw = fetch_rows(conn, table, cols)
    conn.close()
    n_raw = len(rows_raw)
    notes = []

    # ------------------------------------------------------------ cleaning
    rules = []
    rows = [dict(r) for r in rows_raw]

    # drop exact duplicates
    if cleaning.get("drop_duplicates", True):
        seen, keep, dropped = set(), [], 0
        for r in rows:
            key = tuple("" if r[c] is None else str(r[c]) for c in cols)
            if key in seen:
                dropped += 1
                continue
            seen.add(key)
            keep.append(r)
        rows = keep
        rules.append({"rule": "drop_duplicates", "applied": True, "rows_removed": dropped,
                      "detail": "exact duplicate rows on all columns removed"})
    else:
        rules.append({"rule": "drop_duplicates", "applied": False, "rows_removed": 0, "detail": "not applied (plan)"})

    n_after_dupes = len(rows)
    required = [c for c in (cleaning.get("required_columns") or []) if c in cols]
    missing_policy = str(cleaning.get("missing_policy") or "report").lower()
    if missing_policy in ("report", "", "none"):
        rules.append({"rule": "missing_policy", "applied": False, "detail": "missing values reported, not dropped/imputed"})
    elif missing_policy in ("drop_rows", "drop", "complete_cases"):
        use_cols = required or cols
        before = len(rows)
        rows = [r for r in rows if not any(is_missing(r[c]) for c in use_cols)]
        removed = before - len(rows)
        rules.append({"rule": "drop_rows_with_missing", "applied": True, "rows_removed": removed,
                      "columns": use_cols, "detail": f"rows with any missing value in {use_cols} removed"})
    elif missing_policy in ("impute_median", "impute_mean", "impute_mode"):
        use_cols = required or cols
        per_col = []
        for c in use_cols:
            missing_n = sum(1 for r in rows if is_missing(r[c]))
            if missing_n == 0:
                continue
            if missing_policy == "impute_mode" or not col_numeric.get(c, False):
                fill = mode_of([r[c] for r in rows])
            else:
                vals = [to_float(r[c]) for r in rows if not is_missing(r[c])]
                vals = [v for v in vals if v is not None]
                fill = st.mean(vals) if missing_policy == "impute_mean" else st.median(vals)
            if fill is None:
                continue
            for r in rows:
                if is_missing(r[c]):
                    r[c] = fill
            per_col.append({"column": c, "missing_filled": missing_n, "fill_value": fill})
        rules.append({"rule": missing_policy, "applied": True, "columns": per_col,
                      "detail": "missing values filled only in the listed columns with the stated statistic"})
    else:
        notes.append(f"unknown missing_policy {missing_policy!r}; treated as report")
        rules.append({"rule": "missing_policy", "applied": False, "detail": f"unknown policy {missing_policy}; reported only"})

    # numeric casting
    cast_failures = {}
    numeric_cols = [c for c in cols if col_numeric.get(c, False)]
    for c in numeric_cols:
        fails = 0
        for r in rows:
            if is_missing(r[c]):
                r[c] = None
            else:
                f = to_float(r[c])
                if f is None:
                    fails += 1
                    r[c] = None
                else:
                    r[c] = f
        if fails:
            cast_failures[c] = fails
    if cast_failures:
        rules.append({"rule": "numeric_cast", "applied": True, "failures": cast_failures,
                      "detail": "non-numeric strings in numeric columns set to missing (counted)"})

    # outliers
    outlier_policy = str(cleaning.get("outlier_policy") or "report").lower()
    iqr_k = float(cleaning.get("iqr_k") or 1.5)
    clip_log = []
    if outlier_policy in ("clip_iqr", "winsorize_iqr"):
        check_cols = [c for c in ([target] + features if target in numeric_cols else []) if c in numeric_cols]
        check_cols = list(dict.fromkeys(check_cols)) or numeric_cols
        for c in check_cols:
            vals = [r[c] for r in rows if r[c] is not None]
            if len(vals) < 4:
                continue
            q1, q3 = st.quantile(vals, 0.25), st.quantile(vals, 0.75)
            iqr = q3 - q1
            lo, hi = q1 - iqr_k * iqr, q3 + iqr_k * iqr
            n_clip = 0
            for r in rows:
                if r[c] is not None:
                    if r[c] < lo:
                        r[c] = lo
                        n_clip += 1
                    elif r[c] > hi:
                        r[c] = hi
                        n_clip += 1
            if n_clip:
                clip_log.append({"column": c, "clipped": n_clip, "low": lo, "high": hi})
        rules.append({"rule": "clip_iqr", "applied": True, "columns": clip_log,
                      "detail": f"values outside [q1-{iqr_k}*IQR, q3+{iqr_k}*IQR] clipped to the fence"})
    else:
        rules.append({"rule": "outlier_policy", "applied": False, "detail": "outliers reported, not clipped/dropped"})

    n_cleaned = len(rows)

    # ------------------------------------------------------------ quality (raw)
    missing_raw, missing_cleaned = {}, {}
    for c in cols:
        mr = sum(1 for r in rows_raw if is_missing(r[c]))
        mc = sum(1 for r in rows if is_missing(r[c]))
        missing_raw[c] = {"count": mr, "pct": round(100.0 * mr / n_raw, 3) if n_raw else 0.0}
        missing_cleaned[c] = {"count": mc, "pct": round(100.0 * mc / n_cleaned, 3) if n_cleaned else 0.0}
    dup_groups = 0
    if n_raw:
        keys = Counter(tuple("" if r[c] is None else str(r[c]) for c in cols) for r in rows_raw)
        dup_groups = sum(1 for k, n in keys.items() if n > 1)
    key_dup = {}
    for kc in key_cols:
        vals = [r[kc] for r in rows_raw if not is_missing(r[kc])]
        cc = Counter(vals)
        key_dup[kc] = {"duplicate_values": sum(1 for v, n in cc.items() if n > 1), "distinct": len(cc)}
    outliers = {}
    for c in numeric_cols:
        vals = [to_float(r[c]) for r in rows_raw if not is_missing(r[c])]
        vals = [v for v in vals if v is not None]
        o = st.outlier_stats(vals, iqr_k)
        outliers[c] = o | {"n": len(vals)}
    cat_summary = {}
    for c in cols:
        if not col_numeric.get(c, False):
            cc = Counter(("" if is_missing(r[c]) else str(r[c])) for r in rows_raw)
            top = cc.most_common(10)
            cat_summary[c] = {"distinct": len(cc) - (1 if "" in cc else 0), "top_values": top,
                              "n": n_raw, "missing": missing_raw[c]["count"]}

    # ------------------------------------------------------------ stats (cleaned)
    summary_stats = []
    for c in cols:
        if col_numeric.get(c, False):
            vals = [r[c] for r in rows if r[c] is not None]
            s = st.summary(vals)
            summary_stats.append({"column": c, **s, "n_missing": missing_cleaned[c]["count"]})
    numeric_present = [c for c in cols if col_numeric.get(c, False)]

    group_stats = []
    for g in group_cols:
        groups = {}
        for r in rows:
            gv = r[g]
            if is_missing(gv):
                continue
            groups.setdefault(str(gv), []).append(r)
        if len(groups) > 50:
            notes.append(f"group_by {g} has {len(groups)} groups (>50); group stats skipped")
            continue
        for gv in sorted(groups, key=lambda x: (len(x), x)):
            recs = groups[gv]
            metrics = {}
            for c in numeric_present:
                vals = [rec[c] for rec in recs if rec[c] is not None]
                if vals:
                    metrics[c] = {"n": len(vals), "mean": st.mean(vals), "sd": st.sd(vals),
                                  "median": st.median(vals), "min": min(vals), "max": max(vals)}
            group_stats.append({"group_by": g, "group": gv, "n": len(recs), "metrics": metrics})

    # correlations
    corr_cols = numeric_present
    corr_matrix = [[None] * len(corr_cols) for _ in corr_cols]
    for i, a in enumerate(corr_cols):
        for j, b in enumerate(corr_cols):
            if i == j:
                corr_matrix[i][j] = 1.0
            elif j > i:
                r = st.pearson([to_float(x[a]) for x in rows], [to_float(x[b]) for x in rows])
                corr_matrix[i][j] = corr_matrix[j][i] = r
    corr_pairs = []
    for i, a in enumerate(corr_cols):
        for j in range(i + 1, len(corr_cols)):
            r = corr_matrix[i][j]
            if r is not None:
                corr_pairs.append({"a": a, "b": corr_cols[j], "r": r, "n": sum(1 for x in rows if x[a] is not None and x[corr_cols[j]] is not None)})
    corr_pairs.sort(key=lambda p: -abs(p["r"]))

    # tests
    tests = {"regression": None, "group_comparison": [], "categorical_association": [], "assumptions": []}
    if target and target in numeric_present:
        feats = [f for f in features if f in numeric_present]
        if feats:
            use = [r for r in rows if r[target] is not None and all(r[f] is not None for f in feats)]
            if len(use) > len(feats) + 1:
                res = st.ols([r[target] for r in use], [[r[f] for f in feats] for r in use])
                if res:
                    names = ["intercept"] + feats
                    tests["regression"] = {
                        "target": target, "features": feats, "n": res["n"],
                        "r2": res["r2"], "adj_r2": res["adj_r2"],
                        "intercept": res["beta"][0],
                        "coefficients": {names[i]: {"coef": res["beta"][i], "se": res["se"][i]} for i in range(1, len(names))},
                        "method": "OLS via normal equations (listwise complete cases)",
                        "notes": "estimates are associational; check assumptions before causal claims",
                    }
                else:
                    tests["regression"] = {"target": target, "features": feats, "error": "singular design matrix (collinear features) or too few rows"}
            else:
                tests["regression"] = {"target": target, "features": feats, "error": "insufficient complete rows"}
        else:
            tests["regression"] = {"target": target, "error": "no numeric features selected"}
    # ANOVA: group_by × numeric columns
    for g in group_cols:
        for c in numeric_present[:8]:
            groups = {}
            for r in rows:
                if is_missing(r[g]) or r[c] is None:
                    continue
                groups.setdefault(str(r[g]), []).append(r[c])
            res = st.anova(groups)
            if res:
                # variance ratio (max/min sd) as a homogeneity indicator
                sds = [st.sd(vs) for vs in groups.values() if len(vs) > 1]
                sds = [s for s in sds if s is not None and s > 0]
                tests["group_comparison"].append({
                    "target": c, "group_by": g, "F": res["F"], "p": res["p"],
                    "df1": res["df1"], "df2": res["df2"], "n": res["n"], "groups": res["k"],
                    "sd_ratio_max_min": (max(sds) / min(sds)) if len(sds) > 1 and min(sds) > 0 else None,
                    "method": "one-way ANOVA; F-test p-value via incomplete beta",
                })
    # chi-square between categorical columns (including categorical target)
    cat_cols = [c for c in cols if not col_numeric.get(c, False)]
    cat_use = []
    for c in cat_cols:
        distinct = len({str(r[c]) for r in rows if not is_missing(r[c])})
        if 2 <= distinct <= 30:
            cat_use.append(c)
    for i, a in enumerate(cat_use):
        for b in cat_use[i + 1:]:
            va = sorted({str(r[a]) for r in rows if not is_missing(r[a])})
            vb = sorted({str(r[b]) for r in rows if not is_missing(r[b])})
            idx_a = {v: k for k, v in enumerate(va)}
            idx_b = {v: k for k, v in enumerate(vb)}
            table_c = [[0] * len(vb) for _ in va]
            for r in rows:
                if is_missing(r[a]) or is_missing(r[b]):
                    continue
                table_c[idx_a[str(r[a])]][idx_b[str(r[b])]] += 1
            res = st.chi_square(table_c)
            if res:
                tests["categorical_association"].append({
                    "a": a, "b": b, "chi2": res["chi2"], "p": res["p"], "dof": res["dof"], "n": res["n"],
                    "levels_a": len(va), "levels_b": len(vb),
                    "method": "chi-square test of independence",
                })
    # assumptions
    a_assump = []
    a_assump.append({"check": "sample size", "value": n_cleaned, "ok": n_cleaned >= 30,
                     "note": "n>=30 is a rule-of-thumb for CLT-based inference, not a guarantee"})
    if target and target in numeric_present:
        vals = [r[target] for r in rows if r[target] is not None]
        a_assump.append({"check": "target skewness", "value": st.skewness(vals),
                         "ok": st.skewness(vals) is not None and abs(st.skewness(vals)) < 1,
                         "note": "|skew|<1 is a rough symmetry check; consider a transform if strongly skewed"})
        a_assump.append({"check": "target kurtosis (excess)", "value": st.kurtosis(vals),
                         "ok": st.kurtosis(vals) is not None and abs(st.kurtosis(vals)) < 2,
                         "note": "heavy tails can affect OLS/ANOVA p-values"})
        o = outliers.get(target, {})
        a_assump.append({"check": "target IQR outliers", "value": o.get("n_iqr"),
                         "ok": (o.get("n_iqr") or 0) == 0,
                         "note": "outliers were reported; test sensitivity with/without them"})
    if tests["regression"] and not tests["regression"].get("error"):
        r2 = tests["regression"].get("r2")
        a_assump.append({"check": "regression R^2", "value": r2, "ok": r2 is not None,
                         "note": "R^2 is descriptive; residual diagnostics are not computed by the stdlib engine"})
    top_corr = next((p for p in corr_pairs if p["a"] != target and p["b"] != target), None)
    if top_corr:
        a_assump.append({"check": "max |correlation| among features", "value": abs(top_corr["r"]),
                         "ok": abs(top_corr["r"]) < 0.9,
                         "note": f"pair {top_corr['a']}~{top_corr['b']} r={top_corr['r']:.3f}; |r|>0.9 suggests collinearity"})
    if group_cols:
        a_assump.append({"check": "independence / random sampling", "value": "not testable from the table",
                         "ok": None, "note": "verify the study design; no test can establish independence from the snapshot alone"})
    tests["assumptions"] = a_assump

    # ------------------------------------------------------------ charts
    chart_dir = work / "charts"
    chart_dir.mkdir(parents=True, exist_ok=True)
    charts_manifest = []
    chart_selection = []
    rows_by_group = lambda g: {str(r[g]): [] for r in rows}
    for spec in plan.get("charts") or []:
        ctype = str(spec.get("type") or "").lower()
        cid = str(spec.get("id") or f"CH{len(charts_manifest)+1}")
        rationale = str(spec.get("rationale") or "")
        title = str(spec.get("title") or "")
        fname = f"{cid}_{ctype}.svg"
        fpath = chart_dir / fname
        svg = None
        cols_used, n_points = [], 0
        if ctype == "histogram" and spec.get("column") in numeric_present:
            c = spec["column"]
            vals = [r[c] for r in rows if r[c] is not None]
            svg = charts.histogram(vals, title or f"Histogram of {c}", c)
            cols_used, n_points = [c], len(vals)
        elif ctype == "bar" and spec.get("column") in cols:
            c = spec["column"]
            cnt = Counter(("" if is_missing(r[c]) else str(r[c])) for r in rows)
            top = cnt.most_common(15)
            svg = charts.bar([k for k, _ in top], [v for _, v in top], title or f"Counts of {c}", c)
            cols_used, n_points = [c], sum(v for _, v in top)
        elif ctype == "boxplot" and spec.get("column") in numeric_present and spec.get("group_by") in cols:
            c, g = spec["column"], spec["group_by"]
            groups = {}
            for r in rows:
                if r[c] is None or is_missing(r[g]):
                    continue
                groups.setdefault(str(r[g]), []).append(r[c])
            if len(groups) > 20:
                groups = dict(sorted(groups.items(), key=lambda kv: -len(kv[1]))[:20])
            svg = charts.boxplot(groups, title or f"{c} by {g}", c)
            cols_used, n_points = [c, g], sum(len(v) for v in groups.values())
        elif ctype == "scatter" and spec.get("x") in numeric_present and spec.get("y") in numeric_present:
            x, y = spec["x"], spec["y"]
            g = spec.get("group_by") if spec.get("group_by") in cols else None
            pairs = [(r[x], r[y], str(r[g]) if g and not is_missing(r[g]) else "") for r in rows if r[x] is not None and r[y] is not None]
            svg = charts.scatter([p[0] for p in pairs], [p[1] for p in pairs], title or f"{y} vs {x}", x, y,
                                 [p[2] for p in pairs] if g else None)
            cols_used, n_points = ([x, y, g] if g else [x, y]), len(pairs)
        elif ctype == "heatmap":
            cs = [c for c in (spec.get("columns") or numeric_present) if c in numeric_present][:10]
            if len(cs) >= 2:
                idx = {c: i for i, c in enumerate(corr_cols)}
                sub = [[corr_matrix[idx[a]][idx[b]] for b in cs] for a in cs]
                svg = charts.heatmap(cs, sub, title or "Correlation matrix")
                cols_used, n_points = cs, n_cleaned
        elif ctype == "line" and spec.get("column") in numeric_present:
            c = spec["column"]
            vals = [r[c] for r in rows]
            svg = charts.line([str(i) for i in range(len(vals))], vals, title or f"Line of {c} (row order)", "row index", c)
            cols_used, n_points = [c], len(vals)
        if svg is None:
            notes.append(f"chart {cid} ({ctype}) skipped: required columns/types not available")
            continue
        fpath.write_text(svg, encoding="utf-8")
        charts_manifest.append({
            "id": cid, "type": ctype, "file": f"charts/{fname}", "title": title or f"{ctype}",
            "columns": cols_used, "group_by": spec.get("group_by"), "rationale": rationale,
            "n_points": n_points, "format": "svg",
        })
        chart_selection.append({"chart_id": cid, "type": ctype, "why": rationale or "selected by the analysis plan"})
    if not charts_manifest:
        # fallback: one histogram of the target / first numeric
        c = target if target in numeric_present else (numeric_present[0] if numeric_present else None)
        if c:
            vals = [r[c] for r in rows if r[c] is not None]
            svg = charts.histogram(vals, f"Histogram of {c}", c)
            fname = f"CH1_histogram.svg"
            (chart_dir / fname).write_text(svg, encoding="utf-8")
            charts_manifest.append({"id": "CH1", "type": "histogram", "file": f"charts/{fname}", "title": f"Histogram of {c}",
                                    "columns": [c], "group_by": None, "rationale": "fallback chart: numeric distribution", "n_points": len(vals), "format": "svg"})
            chart_selection.append({"chart_id": "CH1", "type": "histogram", "why": "fallback: numeric distribution"})

    # ------------------------------------------------------------ write outputs
    results = {
        "case_id": manifest.get("case_id") or schema.get("case_id"),
        "table": table,
        "target": target,
        "features": features,
        "group_by": group_cols,
        "key_columns": key_cols,
        "n_raw": n_raw,
        "n_cleaned": n_cleaned,
        "cleaning_rules": rules,
        "quality": {
            "missing_raw": missing_raw,
            "missing_cleaned": missing_cleaned,
            "duplicates": {"full_row_duplicate_groups": dup_groups,
                           "rows_removed_as_duplicates": n_raw - n_after_dupes},
            "key_duplicates": key_dup,
            "outliers": outliers,
            "categorical_summary": cat_summary,
            "row_count_reconciliation": {
                "raw": n_raw,
                "removed_duplicates": n_raw - n_after_dupes,
                "removed_missing": n_after_dupes - n_cleaned if missing_policy in ("drop_rows", "drop", "complete_cases") else 0,
                "cleaned": n_cleaned,
                "identity": f"{n_raw} - {n_raw - n_after_dupes} - {n_after_dupes - n_cleaned if missing_policy in ('drop_rows', 'drop', 'complete_cases') else 0} = {n_cleaned}",
                "balanced": n_raw - (n_raw - n_after_dupes) - (n_after_dupes - n_cleaned if missing_policy in ("drop_rows", "drop", "complete_cases") else 0) == n_cleaned,
            },
            "cast_failures": cast_failures,
        },
        "summary_stats": summary_stats,
        "categorical_summary": cat_summary,
        "group_stats": group_stats,
        "correlations": {"columns": corr_cols, "matrix": corr_matrix, "top_pairs": corr_pairs[:15]},
        "tests": tests,
        "charts_manifest": charts_manifest,
        "chart_selection": chart_selection,
        "notes": notes,
        "plan_source": str(plan_path),
    }
    write_json(work / "stats_results.json", results)
    write_json(work / "charts_manifest.json", {"case_id": results["case_id"], "charts": charts_manifest, "selection": chart_selection})
    write_json(work / "chart_selection.json", {"case_id": results["case_id"], "charts": chart_selection})

    # cleaned CSV
    with open(work / "cleaned_data.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        for r in rows:
            w.writerow([fmt_num(r[c]) if col_numeric.get(c, False) else ("" if r[c] is None else r[c]) for c in cols])

    # summary CSV
    with open(work / "summary_statistics.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["column", "n", "n_missing", "mean", "sd", "median", "q1", "q3", "min", "max", "skew", "kurtosis"])
        for s in summary_stats:
            w.writerow([s["column"], s["n"], s["n_missing"]] + [fmt_num(s[k]) for k in ("mean", "sd", "median", "q1", "q3", "min", "max", "skew", "kurtosis")])
        for c, info in cat_summary.items():
            w.writerow([c, info["n"], info["missing"], "", "", "", "", "", "", "", "", ""])

    print(f"stats: table={table} n_raw={n_raw} n_cleaned={n_cleaned} target={target or '(none)'} features={features[:6]}")
    print(f"rules: {[(r['rule'], r['applied']) for r in rules]}")
    print(f"charts: {[(c['id'], c['type']) for c in charts_manifest]}")
    print(f"tests: regression={'yes' if tests['regression'] and not tests['regression'].get('error') else 'no'} "
          f"anova={len(tests['group_comparison'])} chi2={len(tests['categorical_association'])}")
    if notes:
        print("notes:", notes[:10])
    return 0


if __name__ == "__main__":
    sys.exit(main())
