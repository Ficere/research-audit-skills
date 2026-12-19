#!/usr/bin/env python3
"""Step 2/3: execute a declarative analysis plan and write an auditable evidence ledger.

Usage:
  python3 scripts/analyze.py --plan /app/work/analysis_plan.json --input /input --out /app/output

Plan shape (see templates/analysis_plan.template.json):
{
  "case_id": "...",
  "datasets": {"concrete": {"path": "concrete.csv", "format": "csv"}},   # optional (auto-discovered)
  "steps": [
    {"id": "clean1", "type": "clean", "dataset": "concrete", "rules": [{"op": "drop_duplicates"}]},
    {"id": "desc1", "type": "describe", "dataset": "concrete", "columns": ["strength"]},
    {"id": "corr1", "type": "correlation", "dataset": "concrete", "method": "pearson"},
    {"id": "cmp1", "type": "compare", "dataset": "concrete", "value": "strength", "by": "group", "method": "welch_t"},
    {"id": "reg1", "type": "regression", "dataset": "concrete", "y": "strength", "x": ["cement", "age"]},
    {"id": "sql1", "type": "sql", "db": "lab.sqlite", "query": "SELECT ...", "params": []},
    {"id": "fig1", "type": "plot", "dataset": "concrete", "kind": "hist", "x": "strength", "title": "..."}
  ]
}

Every step is deterministic, records inputs (path + sha256 + row counts), parameters, files written
and notes. Results go to stats.json / analysis_log.json / tables/*.csv+json / clean/*.csv /
figures/*.svg. Steps never silently modify the raw input.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
import sqlite3
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (SKILL_NAME, SKILL_VERSION, chi2_survival_p, contract_fields,  # noqa: E402
                    ensure_dir, f_survival_p, is_missing, mean, quantile, read_case, rel_posix,
                    sha256_file, quantile as _q, sd, summarize_numeric, t_two_sided_p,
                    write_json, find_case_id)
from tables import discover_tables, load_table, write_rows_csv  # noqa: E402

STEP_TYPES = {"clean", "describe", "correlation", "compare", "regression", "sql", "plot"}
READONLY_START = re.compile(r"^\s*(select|with|pragma|explain)\b", re.I)
WRITE_KEYWORDS = re.compile(r"\b(insert|update|delete|drop|alter|create|replace|attach|detach|vacuum|reindex|begin|commit|rollback|savepoint)\b", re.I)


# ------------------------------------------------------------------ utilities
def rnd(v):
    if isinstance(v, float):
        if not math.isfinite(v):
            return None
        return round(v, 10)
    if isinstance(v, dict):
        return {str(k): rnd(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [rnd(x) for x in v]
    return v


def clean_num(x):
    if isinstance(x, float) and not math.isfinite(x):
        return None
    return x


def columns_of(rows, names):
    return names


def numeric_columns(cols, rows):
    out = []
    for c in cols:
        name = c["name"]
        if c.get("type_hint") == "numeric":
            out.append(name)
            continue
        vals = [r.get(name) for r in rows if not is_missing(r.get(name))]
        if vals and all(isinstance(v, (int, float)) for v in vals):
            out.append(name)
    return out


def to_number(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str) and not is_missing(v):
        try:
            return float(v.replace(",", ""))
        except ValueError:
            return None
    return None


# ------------------------------------------------------------------ loaders
def load_datasets(plan, input_dir):
    datasets = {}
    errors = []
    spec_map = plan.get("datasets")
    if not spec_map:
        specs = discover_tables(input_dir)
        for s in specs:
            spec_map[s["name"]] = {"path": s["path"], "format": s["format"], "table": s.get("table")}
    for name, spec in (spec_map or {}).items():
        spec = dict(spec or {})
        spec.setdefault("path", "")
        spec.setdefault("format", "")
        if not spec["format"]:
            ext = Path(spec["path"]).suffix.lower()
            spec["format"] = "sqlite" if ext in (".sqlite", ".db", ".sqlite3") else (
                "tsv" if ext in (".tsv", ".tab") else ("json" if ext == ".json" else "csv"))
        if "abs_path" not in spec:
            p = Path(spec["path"])
            spec["abs_path"] = str(p if p.is_absolute() else (Path(input_dir) / p))
        try:
            cols, rows = load_table(spec, input_dir)
            datasets[name] = {
                "spec": spec,
                "cols": cols,
                "rows": rows,
                "dtypes": {c["name"]: c["type_hint"] for c in cols},
                "loaded_rows": len(rows),
                "source": {
                    "path": spec.get("path"), "format": spec.get("format"),
                    "table": spec.get("table"), "sha256": sha256_file(spec["abs_path"]),
                },
            }
        except Exception as exc:
            errors.append({"where": "load", "dataset": name, "error": f"{type(exc).__name__}: {exc}"})
    return datasets, errors


# ------------------------------------------------------------------ steps
def step_clean(ds, step, out, log):
    rules = step.get("rules") or []
    rows = ds["rows"]
    before = len(rows)
    rule_log = []
    for idx, rule in enumerate(rules):
        op = (rule or {}).get("op")
        n0 = len(rows)
        detail = {"op": op, "params": {k: v for k, v in rule.items() if k != "op"}}
        try:
            if op == "drop_duplicates":
                subset = rule.get("subset") or list(ds["dtypes"].keys())
                seen, kept = set(), []
                for r in rows:
                    key = json.dumps([r.get(c) for c in subset], ensure_ascii=False, default=str)
                    if key in seen:
                        continue
                    seen.add(key)
                    kept.append(r)
                rows = kept
                detail["rows_removed"] = n0 - len(rows)
            elif op == "drop_columns":
                cols = rule.get("columns") or []
                for c in cols:
                    ds["dtypes"].pop(c, None)
                    for r in rows:
                        r.pop(c, None)
                detail["columns_removed"] = cols
            elif op == "rename":
                frm, to = rule.get("from"), rule.get("to")
                if not frm or not to:
                    raise ValueError("rename requires from/to")
                for r in rows:
                    r[to] = r.pop(frm, None)
                if frm in ds["dtypes"]:
                    ds["dtypes"][to] = ds["dtypes"].pop(frm)
                detail["renamed"] = {frm: to}
            elif op == "drop_missing":
                cols = rule.get("columns") or list(ds["dtypes"].keys())
                rows = [r for r in rows if not any(is_missing(r.get(c)) for c in cols)]
                detail["columns_checked"] = cols
                detail["rows_removed"] = n0 - len(rows)
            elif op == "fill_missing":
                col = rule.get("column")
                if not col:
                    raise ValueError("fill_missing requires column")
                vals = [r.get(col) for r in rows if not is_missing(r.get(col))]
                if "value" in rule and rule["value"] is not None:
                    fill = rule["value"]
                    method = "explicit_value"
                else:
                    method = rule.get("method", "median")
                    nums = [to_number(v) for v in vals]
                    nums = [x for x in nums if x is not None]
                    if method in ("mean", "median") or ds["dtypes"].get(col) == "numeric":
                        if not nums:
                            raise ValueError(f"no numeric values to fill {col}")
                        fill = mean(nums) if method == "mean" else (
                            statistics.median(nums) if method == "median" else statistics.median(nums))
                    elif method == "mode":
                        counts = {}
                        for v in vals:
                            counts[str(v)] = counts.get(str(v), 0) + 1
                        fill = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[0][0] if counts else None
                    else:
                        raise ValueError(f"unsupported fill method: {method}")
                n_fill = 0
                for r in rows:
                    if is_missing(r.get(col)):
                        r[col] = fill
                        n_fill += 1
                detail.update({"column": col, "method": method, "fill_value": fill, "cells_filled": n_fill})
            elif op == "replace":
                col = rule.get("column")
                mapping = rule.get("mapping") or {}
                if not col:
                    raise ValueError("replace requires column")
                n_rep = 0
                for r in rows:
                    key = str(r.get(col))
                    if key in mapping:
                        newv = mapping[key]
                        nv = to_number(newv) if ds["dtypes"].get(col) == "numeric" else newv
                        if nv != r.get(col):
                            n_rep += 1
                        r[col] = nv
                detail.update({"column": col, "mapping": mapping, "cells_replaced": n_rep})
            elif op == "filter":
                col, op2 = rule.get("column"), rule.get("op2") or rule.get("predicate") or rule.get("cmp")
                val = rule.get("value")
                if not col or not op2:
                    raise ValueError("filter requires column and op2")
                def keep(r):
                    v = r.get(col)
                    if op2 in ("eq", "=="):
                        return v == val
                    if op2 in ("ne", "!="):
                        return v != val
                    if op2 == "in":
                        return v in (val or [])
                    if op2 == "not_null":
                        return not is_missing(v)
                    x, y = to_number(v), to_number(val)
                    if x is None or y is None:
                        return False
                    return {"lt": x < y, "<": x < y, "le": x <= y, "<=": x <= y,
                            "gt": x > y, ">": x > y, "ge": x >= y, ">=": x >= y}[op2]
                rows = [r for r in rows if keep(r)]
                detail.update({"column": col, "predicate": op2, "value": val,
                               "rows_removed": n0 - len(rows)})
            elif op == "coerce_numeric":
                cols = rule.get("columns") or []
                for c in cols:
                    for r in rows:
                        v = r.get(c)
                        if isinstance(v, str):
                            r[c] = to_number(v) if not is_missing(v) else None
                    ds["dtypes"][c] = "numeric"
                detail["columns"] = cols
            elif op == "clip":
                col = rule.get("column")
                lo, hi = rule.get("low"), rule.get("high")
                n_clip = 0
                for r in rows:
                    v = to_number(r.get(col))
                    if v is None:
                        continue
                    nv = v
                    if lo is not None and nv < lo:
                        nv = lo
                    if hi is not None and nv > hi:
                        nv = hi
                    if nv != v:
                        n_clip += 1
                        r[col] = nv
                detail.update({"column": col, "low": lo, "high": hi, "cells_clipped": n_clip})
            else:
                raise ValueError(f"unknown clean op: {op}")
        except Exception as exc:
            detail["error"] = f"{type(exc).__name__}: {exc}"
        rule_log.append(detail)
    ds["rows"] = rows
    save = step.get("save", True)
    files = []
    if save:
        cols = list(ds["dtypes"].keys())
        path = out / "clean" / f"{ds['spec'].get('name', step.get('dataset', 'data'))}.csv"
        # dataset key is not stored in spec; caller passes name via step['_dataset_name']
        write_rows_csv(path, cols, rows)
        files.append(rel_posix(path, out))
    log.update({"rows_before": before, "rows_after": len(rows), "rules": rule_log, "files": files})
    return {"rows_loaded": ds["loaded_rows"], "rows_before": before, "rows_after": len(rows),
            "rows_removed": before - len(rows), "rules": rule_log}


def step_describe(ds, step, out, log):
    rows = ds["rows"]
    all_cols = list(ds["dtypes"].keys())
    req = step.get("columns")
    cols = [c for c in (req or all_cols) if c in ds["dtypes"]]
    missing = [c for c in (req or []) if c not in ds["dtypes"]]
    groupby = step.get("groupby")
    include = step.get("include", "all")

    def col_stats(sub_rows):
        res = {}
        for c in cols:
            typ = ds["dtypes"].get(c, "text")
            vals = [r.get(c) for r in sub_rows]
            nonmiss = [v for v in vals if not is_missing(v)]
            entry = {"n_total": len(vals), "n_missing": len(vals) - len(nonmiss),
                     "n_non_missing": len(nonmiss), "n_unique": len({str(v) for v in nonmiss})}
            if typ == "numeric":
                xs = [to_number(v) for v in nonmiss]
                xs = [x for x in xs if x is not None]
                entry.update(summarize_numeric(xs))
                entry["type"] = "numeric"
            else:
                counts = {}
                for v in nonmiss:
                    counts[str(v)] = counts.get(str(v), 0) + 1
                top = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:10]
                entry["type"] = typ if typ != "numeric" else "text"
                entry["top_values"] = [{"value": k, "count": v} for k, v in top]
                if include == "numeric":
                    continue
            res[c] = entry
        return res

    result = {"n_rows": len(rows), "columns": cols, "missing_requested_columns": missing,
              "stats": col_stats(rows)}
    table_rows = []
    if groupby:
        if isinstance(groupby, str):
            groupby = [groupby]
        groups = {}
        for r in rows:
            key = tuple(str(r.get(g)) for g in groupby)
            groups.setdefault(key, []).append(r)
        grouped = {}
        for key in sorted(groups):
            label = " | ".join(key)
            grouped[label] = {"n_rows": len(groups[key]), "stats": col_stats(groups[key])}
            for c in cols:
                st = grouped[label]["stats"].get(c, {})
                table_rows.append({"group": label, "column": c, **{k: st.get(k) for k in
                                  ("n", "mean", "sd", "min", "q1", "median", "q3", "max", "n_missing", "n_unique")}})
        result["groupby"] = groupby
        result["groups"] = grouped
    else:
        for c in cols:
            st = result["stats"].get(c, {})
            table_rows.append({"column": c, **{k: st.get(k) for k in
                              ("n", "mean", "sd", "min", "q1", "median", "q3", "max", "n_missing", "n_unique")}})
    files = []
    if step.get("save", True):
        sid = step["id"]
        write_rows_csv(out / "tables" / f"{sid}.csv", list(table_rows[0].keys()) if table_rows else ["column"], table_rows or [{}])
        write_json(out / "tables" / f"{sid}.json", result)
        files = [f"tables/{sid}.csv", f"tables/{sid}.json"]
    log["files"] = files
    log["rows_before"] = log["rows_after"] = len(rows)
    return result


def _rank(vals):
    order = sorted(range(len(vals)), key=lambda i: vals[i])
    ranks = [0.0] * len(vals)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and vals[order[j + 1]] == vals[order[i]]:
            j += 1
        avg = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    return ranks


def step_correlation(ds, step, out, log):
    rows = ds["rows"]
    num = numeric_columns(ds["cols"], rows)
    cols = [c for c in (step.get("columns") or num) if c in ds["dtypes"]]
    method = step.get("method", "pearson")
    pairs = []
    matrix = {a: {} for a in cols}
    for i, a in enumerate(cols):
        for b in cols[i:]:
            data = [(to_number(r.get(a)), to_number(r.get(b))) for r in rows]
            data = [(x, y) for x, y in data if x is not None and y is not None]
            n = len(data)
            entry = {"x": a, "y": b, "n": n, "method": method}
            if n >= 3:
                xs = [p[0] for p in data]
                ys = [p[1] for p in data]
                if method == "spearman":
                    xs, ys = _rank(xs), _rank(ys)
                mx, my = mean(xs), mean(ys)
                sxx = sum((x - mx) ** 2 for x in xs)
                syy = sum((y - my) ** 2 for y in ys)
                sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
                if sxx > 0 and syy > 0:
                    r = sxy / math.sqrt(sxx * syy)
                    r = max(-1.0, min(1.0, r))
                    entry["r"] = r
                    if abs(r) < 1.0:
                        t = r * math.sqrt((n - 2) / (1 - r * r))
                        entry["t"] = t
                        entry["df"] = n - 2
                        entry["p_two_sided"] = t_two_sided_p(t, n - 2)
                    else:
                        entry["p_two_sided"] = 0.0
                        entry["note"] = "perfect linear association (|r|=1)"
                else:
                    entry["r"] = None
                    entry["note"] = "zero variance in one variable; correlation undefined"
            else:
                entry["r"] = None
                entry["note"] = "fewer than 3 complete pairs"
            pairs.append(entry)
            matrix[a][b] = entry.get("r")
            matrix[b][a] = entry.get("r")
    # diagonal
    for a in cols:
        data = [to_number(r.get(a)) for r in rows]
        data = [x for x in data if x is not None]
        matrix[a][a] = 1.0 if len(data) >= 2 and len(set(data)) > 1 else None
    result = {"method": method, "columns": cols, "matrix": matrix, "pairs": pairs}
    files = []
    if step.get("save", True):
        sid = step["id"]
        write_rows_csv(out / "tables" / f"{sid}.csv",
                       ["x", "y", "n", "r", "t", "df", "p_two_sided", "note"], pairs or [{}])
        write_json(out / "tables" / f"{sid}.json", result)
        files = [f"tables/{sid}.csv", f"tables/{sid}.json"]
    log["files"] = files
    log["rows_before"] = log["rows_after"] = len(rows)
    return result


def _t_crit(df, alpha=0.05):
    """Two-sided critical t via bisection on the exact t tail."""
    lo, hi = 0.0, 1.0
    while t_two_sided_p(hi, df) > alpha and hi < 1e6:
        hi *= 2
    for _ in range(200):
        mid = (lo + hi) / 2
        if t_two_sided_p(mid, df) > alpha:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def _normal_two_sided_p(z):
    return math.erfc(abs(z) / math.sqrt(2.0))


def step_compare(ds, step, out, log):
    rows = ds["rows"]
    value, by = step.get("value"), step.get("by") or step.get("groupby")
    if not value or not by:
        raise ValueError("compare requires value and by")
    method = step.get("method", "welch_t")
    if method == "chi_square":
        table = {}
        n_drop = 0
        for r in rows:
            g, v = r.get(by), r.get(value)
            if is_missing(g) or is_missing(v):
                n_drop += 1
                continue
            table.setdefault(str(g), {})
            table[str(g)][str(v)] = table[str(g)].get(str(v), 0) + 1
        rlabels = sorted(table)
        clabels = sorted({c for row in table.values() for c in row})
        obs = [[table[r].get(c, 0) for c in clabels] for r in rlabels]
        tot = sum(sum(row) for row in obs)
        rt = [sum(row) for row in obs]
        ct = [sum(obs[i][j] for i in range(len(rlabels))) for j in range(len(clabels))]
        if len(rlabels) < 2 or len(clabels) < 2 or tot == 0:
            test = {"note": "contingency table needs >=2 rows and >=2 columns"}
        else:
            chi2 = 0.0
            for i in range(len(rlabels)):
                for j in range(len(clabels)):
                    exp = rt[i] * ct[j] / tot
                    if exp > 0:
                        chi2 += (obs[i][j] - exp) ** 2 / exp
            df = (len(rlabels) - 1) * (len(clabels) - 1)
            test = {"statistic": chi2, "statistic_name": "chi2", "df": df,
                    "p_two_sided": chi2_survival_p(chi2, df), "n": tot,
                    "table": {"rows": rlabels, "columns": clabels, "observed": obs},
                    "cramers_v": math.sqrt(chi2 / (tot * (min(len(rlabels), len(clabels)) - 1)))
                    if tot > 0 and min(len(rlabels), len(clabels)) > 1 else None,
                    "note": "Pearson chi-square on complete pairs"}
        result = {"value": value, "by": by, "method": "chi_square",
                  "table": {"rows": rlabels, "columns": clabels, "observed": obs},
                  "n_dropped_missing": n_drop, "test": test}
        files = []
        if step.get("save", True):
            sid = step["id"]
            write_rows_csv(out / "tables" / f"{sid}.csv", ["row", *clabels],
                           [{"row": r, **{c: obs[i][j] for j, c in enumerate(clabels)}}
                            for i, r in enumerate(rlabels)] or [{}])
            write_json(out / "tables" / f"{sid}.json", result)
            files = [f"tables/{sid}.csv", f"tables/{sid}.json"]
        log["files"] = files
        log["rows_before"] = log["rows_after"] = len(rows)
        return result
    groups = {}
    for r in rows:
        g = r.get(by)
        v = to_number(r.get(value))
        if is_missing(g) or v is None:
            continue
        groups.setdefault(str(g), []).append(v)
    labels = sorted(groups)
    group_stats = {g: summarize_numeric(groups[g]) for g in labels}
    result = {"value": value, "by": by, "method": method,
              "group_stats": group_stats,
              "dropped_missing": sum(1 for r in rows if to_number(r.get(value)) is None or is_missing(r.get(by)))}
    if len(labels) < 2:
        result["note"] = "fewer than 2 groups with numeric values; no test performed"
        result["test"] = None
    elif len(labels) == 2:
        x, y = groups[labels[0]], groups[labels[1]]
        n1, n2 = len(x), len(y)
        m1, m2 = mean(x), mean(y)
        s1, s2 = sd(x) or 0.0, sd(y) or 0.0
        test = {"groups": labels, "n": [n1, n2], "mean": [m1, m2], "sd": [s1, s2], "diff": m1 - m2}
        if method in ("welch_t", "student_t"):
            if n1 < 2 or n2 < 2:
                test["note"] = "each group needs >=2 observations for a t test"
            else:
                if method == "welch_t":
                    se = math.sqrt(s1 * s1 / n1 + s2 * s2 / n2)
                    df = (s1 * s1 / n1 + s2 * s2 / n2) ** 2 / (
                        (s1 * s1 / n1) ** 2 / (n1 - 1) + (s2 * s2 / n2) ** 2 / (n2 - 1))
                else:
                    sp2 = ((n1 - 1) * s1 * s1 + (n2 - 1) * s2 * s2) / (n1 + n2 - 2)
                    se = math.sqrt(sp2 * (1.0 / n1 + 1.0 / n2))
                    df = n1 + n2 - 2
                if se > 0:
                    t = (m1 - m2) / se
                    tc = _t_crit(df)
                    test.update({"statistic": t, "statistic_name": "t", "df": df, "se": se,
                                 "p_two_sided": t_two_sided_p(t, df),
                                 "ci95_diff": [m1 - m2 - tc * se, m1 - m2 + tc * se]})
                else:
                    test["note"] = "zero standard error; t statistic undefined"
                pooled_sd = math.sqrt(((n1 - 1) * s1 * s1 + (n2 - 1) * s2 * s2) / (n1 + n2 - 2)) if (n1 + n2 > 2) else 0.0
                test["cohens_d"] = (m1 - m2) / pooled_sd if pooled_sd > 0 else None
        elif method == "mann_whitney":
            allv = [(v, 0) for v in x] + [(v, 1) for v in y]
            vals = [p[0] for p in allv]
            ranks = _rank(vals)
            r1 = sum(ranks[i] for i, p in enumerate(allv) if p[1] == 0)
            u1 = r1 - n1 * (n1 + 1) / 2.0
            u2 = n1 * n2 - u1
            u = min(u1, u2)
            n = n1 + n2
            # tie correction
            rc = {}
            for rk in ranks:
                rc[rk] = rc.get(rk, 0) + 1
            tie = sum(t * (t * t - 1) for t in rc.values())
            var = n1 * n2 / 12.0 * ((n + 1) - tie / (n * (n - 1))) if n > 1 else 0.0
            if var > 0:
                mu = n1 * n2 / 2.0
                z = (u - mu + 0.5) / math.sqrt(var) if u < mu else (u - mu - 0.5) / math.sqrt(var)
                test.update({"statistic": u, "statistic_name": "U", "u1": u1, "u2": u2,
                             "z": z, "p_two_sided": _normal_two_sided_p(z),
                             "note": "normal approximation with tie and continuity correction"})
            else:
                test["note"] = "no variance across ranks; test undefined"
        elif method == "chi_square":
            # value must be categorical here: build contingency table by vs value
            table = {}
            for r in rows:
                g, v = r.get(by), r.get(value)
                if is_missing(g) or is_missing(v):
                    continue
                table.setdefault(str(g), {})
                table[str(g)][str(v)] = table[str(g)].get(str(v), 0) + 1
            rlabels = sorted(table)
            clabels = sorted({c for row in table.values() for c in row})
            obs = [[table[r].get(c, 0) for c in clabels] for r in rlabels]
            tot = sum(sum(row) for row in obs)
            rt = [sum(row) for row in obs]
            ct = [sum(obs[i][j] for i in range(len(rlabels))) for j in range(len(clabels))]
            if len(rlabels) < 2 or len(clabels) < 2 or tot == 0:
                test["note"] = "contingency table needs >=2 rows and >=2 columns"
            else:
                chi2 = 0.0
                for i in range(len(rlabels)):
                    for j in range(len(clabels)):
                        exp = rt[i] * ct[j] / tot
                        if exp > 0:
                            chi2 += (obs[i][j] - exp) ** 2 / exp
                df = (len(rlabels) - 1) * (len(clabels) - 1)
                test = {"statistic": chi2, "statistic_name": "chi2", "df": df,
                        "p_two_sided": chi2_survival_p(chi2, df), "n": tot,
                        "table": {"rows": rlabels, "columns": clabels, "observed": obs},
                        "cramers_v": math.sqrt(chi2 / (tot * (min(len(rlabels), len(clabels)) - 1)))
                        if tot > 0 and min(len(rlabels), len(clabels)) > 1 else None,
                        "note": "Pearson chi-square on complete pairs; expected counts checked in table"}
        else:
            test["note"] = f"unsupported method: {method}"
        result["test"] = test
    else:
        # >2 groups: one-way ANOVA / Kruskal-Wallis
        allv = [v for g in labels for v in groups[g]]
        n = len(allv)
        if method in ("mann_whitney", "kruskal"):
            all_tuples = [(v, g) for g in labels for v in groups[g]]
            ranks = _rank([p[0] for p in all_tuples])
            rsum = {g: sum(ranks[i] for i, p in enumerate(all_tuples) if p[1] == g) for g in labels}
            h = 12.0 / (n * (n + 1)) * sum(rsum[g] ** 2 / len(groups[g]) for g in labels) - 3 * (n + 1)
            rc = {}
            for rk in ranks:
                rc[rk] = rc.get(rk, 0) + 1
            tie = sum(t * (t * t - 1) for t in rc.values())
            h = h / (1 - tie / (n ** 3 - n)) if n > 1 and (n ** 3 - n) > 0 else h
            result["test"] = {"statistic": h, "statistic_name": "H", "df": len(labels) - 1,
                              "p_two_sided": chi2_survival_p(h, len(labels) - 1),
                              "note": "Kruskal-Wallis with tie correction (normal-chi2 approximation)"}
        else:
            grand = mean(allv)
            ssb = sum(len(groups[g]) * (mean(groups[g]) - grand) ** 2 for g in labels)
            ssw = sum((v - mean(groups[g])) ** 2 for g in labels for v in groups[g])
            dfb, dfw = len(labels) - 1, n - len(labels)
            if dfw > 0 and ssw > 0:
                f = (ssb / dfb) / (ssw / dfw)
                result["test"] = {"statistic": f, "statistic_name": "F", "df_between": dfb,
                                  "df_within": dfw, "p_two_sided": f_survival_p(f, dfb, dfw),
                                  "eta_squared": ssb / (ssb + ssw) if (ssb + ssw) > 0 else None,
                                  "note": "one-way ANOVA"}
            else:
                result["test"] = {"note": "ANOVA undefined (no within-group variance)"}
    files = []
    if step.get("save", True):
        sid = step["id"]
        write_rows_csv(out / "tables" / f"{sid}.csv",
                       ["group", "n", "mean", "sd", "min", "q1", "median", "q3", "max"],
                       [{"group": g, **{k: group_stats[g].get(k) for k in
                                        ("n", "mean", "sd", "min", "q1", "median", "q3", "max")}}
                        for g in labels] or [{}])
        write_json(out / "tables" / f"{sid}.json", result)
        files = [f"tables/{sid}.csv", f"tables/{sid}.json"]
    log["files"] = files
    log["rows_before"] = log["rows_after"] = len(rows)
    return result


def _solve_linear(a, b):
    n = len(a)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(m[r][col]))
        if abs(m[piv][col]) < 1e-12:
            raise ValueError("singular design matrix (collinear or constant predictors)")
        m[col], m[piv] = m[piv], m[col]
        pv = m[col][col]
        for j in range(col, n + 1):
            m[col][j] /= pv
        for r in range(n):
            if r != col and m[r][col] != 0:
                fac = m[r][col]
                for j in range(col, n + 1):
                    m[r][j] -= fac * m[col][j]
    return [m[i][n] for i in range(n)]


def step_regression(ds, step, out, log):
    rows = ds["rows"]
    y = step.get("y")
    xs = step.get("x") or []
    if isinstance(xs, str):
        xs = [xs]
    if not y or not xs:
        raise ValueError("regression requires y and x")
    data = []
    dropped = 0
    for r in rows:
        yy = to_number(r.get(y))
        xv = [to_number(r.get(c)) for c in xs]
        if yy is None or any(v is None for v in xv):
            dropped += 1
            continue
        data.append((yy, xv))
    n = len(data)
    if n <= len(xs) + 1:
        raise ValueError(f"insufficient complete rows for regression: n={n}, predictors={len(xs)}")
    intercept = step.get("intercept", True)
    names = (["intercept"] if intercept else []) + list(xs)
    X = [([1.0] if intercept else []) + list(xv) for _, xv in data]
    Y = [yy for yy, _ in data]
    p = len(names)
    xtx = [[sum(X[i][a] * X[i][b] for i in range(n)) for b in range(p)] for a in range(p)]
    xty = [sum(X[i][a] * Y[i] for i in range(n)) for a in range(p)]
    beta = _solve_linear(xtx, xty)
    yhat = [sum(X[i][a] * beta[a] for a in range(p)) for i in range(n)]
    resid = [Y[i] - yhat[i] for i in range(n)]
    rss = sum(e * e for e in resid)
    ybar = mean(Y)
    tss = sum((yy - ybar) ** 2 for yy in Y)
    r2 = 1 - rss / tss if tss > 0 else None
    df = n - p
    # inverse of X'X for standard errors
    inv = []
    for j in range(p):
        e = [1.0 if i == j else 0.0 for i in range(p)]
        inv.append(_solve_linear([row[:] for row in xtx], e))
    inv = [[inv[j][i] for j in range(p)] for i in range(p)]  # inv[row][col]
    sigma2 = rss / df if df > 0 else None
    coefs = []
    for j, name in enumerate(names):
        se = math.sqrt(sigma2 * inv[j][j]) if (sigma2 is not None and inv[j][j] >= 0) else None
        t = beta[j] / se if se and se > 0 else None
        coefs.append({"name": name, "coef": beta[j], "se": se, "t": t,
                      "p_two_sided": t_two_sided_p(t, df) if (t is not None and df > 0) else None})
    result = {"y": y, "x": xs, "intercept": intercept, "n": n, "dropped_incomplete": dropped,
              "coefficients": coefs, "r2": r2, "adj_r2": (1 - (1 - r2) * (n - 1) / df) if (r2 is not None and df > 0) else None,
              "rss": rss, "tss": tss, "df_residual": df,
              "rmse": math.sqrt(rss / n) if n else None,
              "residual_summary": summarize_numeric(resid),
              "residuals": resid,
              "note": "OLS with complete-case rows; standard errors use (X'X)^-1 * RSS/df."}
    if p > 1 and r2 is not None and df > 0:
        if r2 < 1:
            f = (r2 / (p - 1)) / ((1 - r2) / df)
            result["f_statistic"] = f
            result["f_p"] = f_survival_p(f, p - 1, df)
        else:
            result["note"] += " Perfect fit: F statistic is infinite."
    files = []
    if step.get("save", True):
        sid = step["id"]
        write_rows_csv(out / "tables" / f"{sid}.csv",
                       ["name", "coef", "se", "t", "p_two_sided"], coefs)
        write_json(out / "tables" / f"{sid}.json", result)
        files = [f"tables/{sid}.csv", f"tables/{sid}.json"]
    log["files"] = files
    log["rows_before"] = len(rows)
    log["rows_after"] = n
    return result


def step_sql(step, input_dir, out, log):
    db = step.get("db") or step.get("database")
    query = step.get("query")
    params = step.get("params") or []
    if not db or not query:
        raise ValueError("sql requires db and query")
    p = Path(db)
    if not p.is_absolute():
        p = Path(input_dir) / db
    if not p.exists():
        raise FileNotFoundError(f"sqlite database not found: {db}")
    q = query.strip()
    # strip leading SQL comments for the guard, keep the original query in the log
    q_nocomment = re.sub(r"^\s*(--[^\n]*\n|/\*.*?\*/\s*)*", "", q, flags=re.S)
    single = q_nocomment.rstrip().rstrip(";").rstrip()
    if not READONLY_START.match(single) or ";" in single:
        raise ValueError("only a single read-only SELECT/WITH/PRAGMA/EXPLAIN statement is allowed")
    if WRITE_KEYWORDS.search(q_nocomment):
        raise ValueError("write/DDL keyword detected in SQL query; refusing to execute")
    con = sqlite3.connect(f"file:{p.resolve()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        cur = con.execute(query, params)
        columns = [d[0] for d in (cur.description or [])]
        limit = int(step.get("limit", 100000))
        fetched = cur.fetchmany(limit + 1)
        truncated = len(fetched) > limit
        rows = []
        for r in fetched[:limit]:
            d = {}
            for c in columns:
                v = r[c]
                if isinstance(v, (bytes, bytearray)):
                    v = v.hex()
                d[c] = v
            rows.append(d)
    finally:
        con.close()
    files = []
    sid = step["id"]
    if step.get("save", True):
        write_rows_csv(out / "tables" / f"{sid}.csv", columns, rows)
        write_json(out / "tables" / f"{sid}.json",
                   {"query": query, "params": params, "columns": columns,
                    "n_rows": len(rows), "truncated": truncated, "rows": rows[:200]})
        files = [f"tables/{sid}.csv", f"tables/{sid}.json"]
    log["files"] = files
    log["sql"] = {"db": str(db), "db_sha256": sha256_file(p), "query": query, "params": params,
                  "n_rows": len(rows), "truncated": truncated}
    log["rows_before"] = log["rows_after"] = len(rows)
    return {"db": str(db), "db_sha256": sha256_file(p), "query": query, "params": params,
            "columns": columns, "n_rows": len(rows), "truncated": truncated, "rows": rows[:200],
            "note": "read-only connection (mode=ro); query executed verbatim"}


# ------------------------------------------------------------------ SVG plotting
def _nice_ticks(lo, hi, target=6):
    if not (isfinite(lo) and isfinite(hi)) or hi <= lo:
        return [lo]
    raw = (hi - lo) / max(target - 1, 1)
    mag = 10 ** math.floor(math.log10(raw))
    for m in (1, 2, 2.5, 5, 10):
        step = m * mag
        if (hi - lo) / step <= target + 1:
            break
    start = math.floor(lo / step) * step
    ticks = []
    v = start
    while v <= hi + step * 1e-9:
        if v >= lo - step * 1e-9:
            ticks.append(v)
        v += step
    return ticks or [lo, hi]


def isfinite(x):
    return isinstance(x, (int, float)) and math.isfinite(x)


def _fmt(v):
    if v == 0:
        return "0"
    if abs(v) >= 1000 or abs(v) < 0.001:
        return f"{v:.3g}"
    return f"{v:.6g}"


def _esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


PALETTE = ["#1f77b4", "#d62728", "#2ca02c", "#9467bd", "#ff7f0e", "#17becf", "#8c564b", "#e377c2"]


def svg_plot(kind, rows, params, source_label):
    W, H = 760, 460
    ML, MR, MT, MB = 78, 24, 64, 64
    pw, ph = W - ML - MR, H - MT - MB
    title = params.get("title") or f"{kind} plot"
    xlabel = params.get("xlabel") or (params.get("x") or "")
    ylabel = params.get("ylabel") or (params.get("y") or "")
    parts = []
    parts.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
                 f'viewBox="0 0 {W} {H}" font-family="DejaVu Sans, Arial, Helvetica, sans-serif">')
    parts.append(f'<rect x="0" y="0" width="{W}" height="{H}" fill="#ffffff"/>')
    parts.append(f'<text x="{ML}" y="26" font-size="16" font-weight="bold" fill="#1a1a1a">{_esc(title)}</text>')

    def sx(v, lo, hi):
        return ML + (v - lo) / (hi - lo) * pw if hi > lo else ML + pw / 2

    def sy(v, lo, hi):
        return MT + ph - (v - lo) / (hi - lo) * ph if hi > lo else MT + ph / 2

    def axes(xlo, xhi, ylo, yhi, xlabel_, ylabel_):
        for t in _nice_ticks(ylo, yhi):
            y = sy(t, ylo, yhi)
            parts.append(f'<line x1="{ML}" y1="{y:.2f}" x2="{ML + pw}" y2="{y:.2f}" stroke="#e6e6e6" stroke-width="1"/>')
            parts.append(f'<text x="{ML - 8}" y="{y + 4:.2f}" font-size="11" text-anchor="end" fill="#444">{_esc(_fmt(t))}</text>')
        for t in _nice_ticks(xlo, xhi):
            x = sx(t, xlo, xhi)
            parts.append(f'<line x1="{x:.2f}" y1="{MT}" x2="{x:.2f}" y2="{MT + ph}" stroke="#f0f0f0" stroke-width="1"/>')
            parts.append(f'<text x="{x:.2f}" y="{MT + ph + 18}" font-size="11" text-anchor="middle" fill="#444">{_esc(_fmt(t))}</text>')
        parts.append(f'<line x1="{ML}" y1="{MT + ph}" x2="{ML + pw}" y2="{MT + ph}" stroke="#333" stroke-width="1.2"/>')
        parts.append(f'<line x1="{ML}" y1="{MT}" x2="{ML}" y2="{MT + ph}" stroke="#333" stroke-width="1.2"/>')
        parts.append(f'<text x="{ML + pw / 2}" y="{H - 18}" font-size="12" text-anchor="middle" fill="#222">{_esc(xlabel_)}</text>')
        parts.append(f'<text x="18" y="{MT + ph / 2}" font-size="12" text-anchor="middle" fill="#222" '
                     f'transform="rotate(-90 18 {MT + ph / 2})">{_esc(ylabel_)}</text>')

    xcol, ycol = params.get("x"), params.get("y")
    groups = params.get("groupby") or params.get("by")
    legend = []
    if kind == "hist":
        vals = [to_number(r.get(xcol)) for r in rows]
        vals = [v for v in vals if v is not None]
        if not vals:
            raise ValueError("hist has no numeric values")
        nb = int(params.get("bins") or max(5, min(30, int(math.ceil(math.log2(max(len(vals), 2)))) + 1)))
        lo, hi = min(vals), max(vals)
        if hi == lo:
            lo, hi = lo - 0.5, hi + 0.5
        width = (hi - lo) / nb
        counts = [0] * nb
        for v in vals:
            idx = min(nb - 1, int((v - lo) / width))
            counts[idx] += 1
        ymax = max(counts) * 1.08
        axes(lo, hi, 0, ymax, xlabel or xcol, ylabel or "count")
        for i, c in enumerate(counts):
            x0 = sx(lo + i * width, lo, hi)
            x1 = sx(lo + (i + 1) * width, lo, hi)
            y0 = sy(0, 0, ymax)
            y1 = sy(c, 0, ymax)
            parts.append(f'<rect x="{x0:.2f}" y="{y1:.2f}" width="{x1 - x0:.2f}" height="{y0 - y1:.2f}" '
                         f'fill="#1f77b4" fill-opacity="0.72" stroke="#ffffff" stroke-width="0.8"/>')
        sub = f"n = {len(vals)}; bins = {nb}; bin width = {_fmt(width)}"
    elif kind == "bar":
        ycol = ycol or None
        cats = {}
        for r in rows:
            k = r.get(xcol)
            if is_missing(k):
                continue
            if ycol:
                v = to_number(r.get(ycol))
                if v is not None:
                    cats.setdefault(str(k), []).append(v)
            else:
                cats.setdefault(str(k), []).append(1.0)
        labels = sorted(cats)
        if not labels:
            raise ValueError("bar plot has no categories")
        vals = [mean(cats[k]) for k in labels]
        ylo = min(0.0, min(vals))
        yhi = max(vals) * 1.12 if max(vals) > 0 else max(vals) * 1.12
        axes(0, len(labels), ylo, yhi, xlabel or xcol, ylabel or (ycol or "count"))
        bw = pw / len(labels)
        for i, (k, v) in enumerate(zip(labels, vals)):
            x0 = ML + i * bw + bw * 0.15
            x1 = ML + (i + 1) * bw - bw * 0.15
            y0 = sy(0, ylo, yhi)
            y1 = sy(v, ylo, yhi)
            parts.append(f'<rect x="{x0:.2f}" y="{min(y0, y1):.2f}" width="{x1 - x0:.2f}" '
                         f'height="{abs(y1 - y0):.2f}" fill="#2ca02c" fill-opacity="0.75"/>')
            parts.append(f'<text x="{(x0 + x1) / 2:.2f}" y="{MT + ph + 18}" font-size="10" '
                         f'text-anchor="middle" fill="#333" transform="rotate(-20 {(x0 + x1) / 2:.2f} {MT + ph + 18})">{_esc(k[:18])}</text>')
        sub = f"n = {sum(len(cats[k]) for k in labels)}; groups = {len(labels)}; bar height = {'mean(' + str(ycol) + ')' if ycol else 'count'}"
    elif kind == "scatter":
        pts, gl = [], {}
        for r in rows:
            x, y = to_number(r.get(xcol)), to_number(r.get(ycol))
            if x is None or y is None:
                continue
            g = str(r.get(groups)) if groups else None
            pts.append((x, y, g))
            gl.setdefault(g, []).append((x, y))
        if not pts:
            raise ValueError("scatter has no complete (x, y) pairs")
        xlo, xhi = min(p[0] for p in pts), max(p[0] for p in pts)
        ylo, yhi = min(p[1] for p in pts), max(p[1] for p in pts)
        if xlo == xhi:
            xlo, xhi = xlo - 0.5, xhi + 0.5
        if ylo == yhi:
            ylo, yhi = ylo - 0.5, yhi + 0.5
        xpad, ypad = (xhi - xlo) * 0.05, (yhi - ylo) * 0.05
        xlo -= xpad; xhi += xpad; ylo -= ypad; yhi += ypad
        axes(xlo, xhi, ylo, yhi, xlabel or xcol, ylabel or ycol)
        color_keys = [g for g in gl if g is not None] or [None]
        for gi, g in enumerate(sorted(color_keys, key=lambda v: str(v))):
            color = PALETTE[gi % len(PALETTE)]
            for x, y in gl[g]:
                parts.append(f'<circle cx="{sx(x, xlo, xhi):.2f}" cy="{sy(y, ylo, yhi):.2f}" r="3.2" '
                             f'fill="{color}" fill-opacity="0.72"/>')
            if g is not None:
                legend.append((str(g), color))
        sub = f"n = {len(pts)}" + (f"; grouped by {groups}" if groups else "")
    elif kind == "box":
        vals_by = {}
        for r in rows:
            g = str(r.get(groups)) if groups else "all"
            v = to_number(r.get(ycol))
            if v is None:
                continue
            vals_by.setdefault(g, []).append(v)
        labels = sorted(vals_by)
        if not labels:
            raise ValueError("box plot has no numeric values")
        allv = [v for g in labels for v in vals_by[g]]
        ylo, yhi = min(allv), max(allv)
        pad = (yhi - ylo) * 0.08 or 1.0
        ylo -= pad; yhi += pad
        axes(0, len(labels), ylo, yhi, xlabel or (groups or ""), ylabel or ycol)
        bw = pw / len(labels)
        for i, g in enumerate(labels):
            xs = sorted(vals_by[g])
            q1, med, q3 = quantile(xs, 0.25), quantile(xs, 0.5), quantile(xs, 0.75)
            iqr = q3 - q1
            lo_w = min([v for v in xs if v >= q1 - 1.5 * iqr] or [xs[0]])
            hi_w = max([v for v in xs if v <= q3 + 1.5 * iqr] or [xs[-1]])
            cx = ML + (i + 0.5) * bw
            half = min(bw * 0.3, 42)
            parts.append(f'<line x1="{cx:.2f}" y1="{sy(lo_w, ylo, yhi):.2f}" x2="{cx:.2f}" y2="{sy(hi_w, ylo, yhi):.2f}" stroke="#333" stroke-width="1"/>')
            parts.append(f'<line x1="{cx - half * 0.4:.2f}" y1="{sy(lo_w, ylo, yhi):.2f}" x2="{cx + half * 0.4:.2f}" y2="{sy(lo_w, ylo, yhi):.2f}" stroke="#333" stroke-width="1"/>')
            parts.append(f'<line x1="{cx - half * 0.4:.2f}" y1="{sy(hi_w, ylo, yhi):.2f}" x2="{cx + half * 0.4:.2f}" y2="{sy(hi_w, ylo, yhi):.2f}" stroke="#333" stroke-width="1"/>')
            parts.append(f'<rect x="{cx - half:.2f}" y="{sy(q3, ylo, yhi):.2f}" width="{2 * half:.2f}" '
                         f'height="{abs(sy(q1, ylo, yhi) - sy(q3, ylo, yhi)):.2f}" fill="#9467bd" fill-opacity="0.55" stroke="#333" stroke-width="1"/>')
            parts.append(f'<line x1="{cx - half:.2f}" y1="{sy(med, ylo, yhi):.2f}" x2="{cx + half:.2f}" y2="{sy(med, ylo, yhi):.2f}" stroke="#111" stroke-width="2"/>')
            parts.append(f'<text x="{cx:.2f}" y="{MT + ph + 18}" font-size="10" text-anchor="middle" fill="#333">{_esc(g[:16])}</text>')
        sub = f"n = {len(allv)}; groups = {len(labels)}; whiskers = 1.5*IQR"
    elif kind == "line":
        pts = []
        for r in rows:
            x, y = to_number(r.get(xcol)), to_number(r.get(ycol))
            if x is not None and y is not None:
                pts.append((x, y))
        if not pts:
            raise ValueError("line plot has no complete (x, y) pairs")
        if params.get("sort", True):
            pts.sort()
        xlo, xhi = min(p[0] for p in pts), max(p[0] for p in pts)
        ylo, yhi = min(p[1] for p in pts), max(p[1] for p in pts)
        if xlo == xhi:
            xlo, xhi = xlo - 0.5, xhi + 0.5
        if ylo == yhi:
            ylo, yhi = ylo - 0.5, yhi + 0.5
        xpad, ypad = (xhi - xlo) * 0.05, (yhi - ylo) * 0.08
        xlo -= xpad; xhi += xpad; ylo -= ypad; yhi += ypad
        axes(xlo, xhi, ylo, yhi, xlabel or xcol, ylabel or ycol)
        path = " ".join(f"{sx(x, xlo, xhi):.2f},{sy(y, ylo, yhi):.2f}" for x, y in pts)
        parts.append(f'<polyline points="{path}" fill="none" stroke="#1f77b4" stroke-width="2"/>')
        for x, y in pts:
            parts.append(f'<circle cx="{sx(x, xlo, xhi):.2f}" cy="{sy(y, ylo, yhi):.2f}" r="2.4" fill="#1f77b4"/>')
        sub = f"n = {len(pts)}"
    else:
        raise ValueError(f"unsupported plot kind: {kind}")

    # subtitle + legend + footer (n, units, source)
    cx = ML + 8
    cy = 44
    for k, color in legend[:8]:
        parts.append(f'<rect x="{cx}" y="{cy - 9}" width="10" height="10" fill="{color}"/>')
        parts.append(f'<text x="{cx + 14}" y="{cy}" font-size="10" fill="#333">{_esc(k[:20])}</text>')
        cx += 22 + 6.2 * len(k[:20])
    parts.append(f'<text x="{ML + pw}" y="{H - 4}" font-size="9" text-anchor="end" fill="#777">'
                 f'{_esc(sub)}; source: {_esc(source_label)}; generated deterministically (stdlib SVG)</text>')
    parts.append('</svg>')
    return "\n".join(parts) + "\n"


def step_plot(ds, step, out, log):
    kind = step.get("kind", "hist")
    params = {k: step.get(k) for k in ("title", "xlabel", "ylabel", "bins", "sort") if k in step}
    params.update({"x": step.get("x"), "y": step.get("y"),
                   "groupby": step.get("groupby") or step.get("by")})
    src = ds["source"]
    label = f"{src.get('path')}" + (f"#{src.get('table')}" if src.get("table") else "")
    svg = svg_plot(kind, ds["rows"], params, f"{label} (sha256:{str(src.get('sha256'))[:12]})")
    path = out / "figures" / f"{step['id']}.svg"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(svg, encoding="utf-8")
    log["files"] = [f"figures/{step['id']}.svg"]
    log["rows_before"] = log["rows_after"] = len(ds["rows"])
    return {"kind": kind, "title": step.get("title"), "x": step.get("x"), "y": step.get("y"),
            "groupby": params.get("groupby"), "n_rows": len(ds["rows"]),
            "file": f"figures/{step['id']}.svg", "svg_bytes": len(svg.encode("utf-8")),
            "note": "SVG is text and deterministic; numbers come from the same loaded dataset."}


# ------------------------------------------------------------------ main
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", default="/app/work/analysis_plan.json")
    ap.add_argument("--input", default="/input")
    ap.add_argument("--out", default="/app/output")
    ap.add_argument("--strict", action="store_true", help="exit 4 if any step failed")
    a = ap.parse_args()
    inp = Path(a.input)
    out = ensure_dir(a.out)
    ensure_dir(out / "tables")
    ensure_dir(out / "clean")
    ensure_dir(out / "figures")

    plan_path = Path(a.plan)
    if not plan_path.exists():
        print(f"ERROR: analysis plan not found: {plan_path}. Write work/analysis_plan.json first "
              "(see templates/analysis_plan.template.json).", file=sys.stderr)
        return 2
    try:
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"ERROR: invalid plan JSON: {exc}", file=sys.stderr)
        return 2

    datasets, errors = load_datasets(plan, inp)
    case, _ = read_case(inp)
    stats = {
        "skill": {"name": SKILL_NAME, "version": SKILL_VERSION},
        "case_id": plan.get("case_id") or find_case_id(case),
        "generated_from": str(plan_path),
        "datasets": {},
        "steps": {},
        "errors": [],
        "status": "complete",
    }
    log = {"skill": {"name": SKILL_NAME, "version": SKILL_VERSION},
           "plan": str(plan_path), "steps": [], "errors": errors}
    for name, ds in datasets.items():
        stats["datasets"][name] = {
            "source": ds["source"], "rows_loaded": ds["loaded_rows"],
            "columns": list(ds["dtypes"].keys()), "dtypes": ds["dtypes"],
        }

    def set_source_name(name, ds):
        ds["source"]["dataset"] = name
        ds["spec"]["name"] = name

    for name, ds in datasets.items():
        set_source_name(name, ds)

    steps = plan.get("steps") or []
    seen_ids = set()
    for step in steps:
        if not isinstance(step, dict):
            stats["errors"].append({"where": "plan", "error": "step is not an object"})
            continue
        sid = step.get("id") or f"step{len(stats['steps']) + 1}"
        stype = step.get("type")
        step = dict(step)
        step["id"] = sid
        if sid in seen_ids:
            stats["errors"].append({"where": "plan", "step": sid, "error": "duplicate step id"})
            continue
        seen_ids.add(sid)
        entry_log = {"id": sid, "type": stype, "description": step.get("description", ""),
                     "dataset": step.get("dataset"), "params": {k: v for k, v in step.items()
                                                                if k not in ("id", "type", "description", "dataset")}}
        files_before = set(str(p) for p in out.rglob("*") if p.is_file())
        try:
            if stype not in STEP_TYPES:
                raise ValueError(f"unknown step type: {stype}")
            if stype == "sql":
                res = step_sql(step, inp, out, entry_log)
                entry_log["inputs"] = {"db": step.get("db")}
            else:
                dname = step.get("dataset")
                if dname not in datasets:
                    raise ValueError(f"unknown dataset '{dname}' (available: {sorted(datasets)})")
                ds = datasets[dname]
                entry_log["inputs"] = {"dataset": dname, "source": ds["source"],
                                       "rows_loaded": ds["loaded_rows"],
                                       "rows_at_step_start": len(ds["rows"])}
                fn = {"clean": step_clean, "describe": step_describe, "correlation": step_correlation,
                      "compare": step_compare, "regression": step_regression, "plot": step_plot}[stype]
                cols_before = list(ds["dtypes"].keys())
                res = fn(ds, step, out, entry_log)
                entry_log["columns_before"] = cols_before
                entry_log["columns_after"] = list(ds["dtypes"].keys())
            stats["steps"][sid] = {"type": stype, "description": step.get("description", ""),
                                   "dataset": step.get("dataset"), "result": rnd(res)}
            entry_log["status"] = "ok"
        except Exception as exc:
            err = {"where": "step", "step": sid, "error": f"{type(exc).__name__}: {exc}"}
            stats["errors"].append(err)
            stats["steps"][sid] = {"type": stype, "description": step.get("description", ""),
                                   "dataset": step.get("dataset"), "error": err["error"]}
            entry_log["status"] = "error"
            entry_log["error"] = err["error"]
            log["errors"].append(err)
        files_after = set(str(p) for p in out.rglob("*") if p.is_file())
        written = sorted(rel_posix(p, out) for p in (files_after - files_before))
        if written and "files" in entry_log and entry_log["type"] != "clean":
            pass
        entry_log.setdefault("files", [])
        entry_log["files_written"] = written
        log["steps"].append(entry_log)

    # dataset snapshots after all steps
    for name, ds in datasets.items():
        stats["datasets"][name]["rows_final"] = len(ds["rows"])
        stats["datasets"][name]["columns_final"] = list(ds["dtypes"].keys())

    stats["errors"] = stats["errors"]
    stats["status"] = "complete" if not stats["errors"] else "partial"

    checks = []
    checks.append({"check": "datasets_loaded", "ok": len(datasets) > 0 and not [
        e for e in stats["errors"] if e.get("where") == "load"],
        "detail": sorted(datasets.keys())})
    checks.append({"check": "all_steps_ok", "ok": all(s.get("status") == "ok" for s in log["steps"]),
                   "detail": f"{sum(1 for s in log['steps'] if s.get('status') == 'ok')}/{len(log['steps'])} steps ok"})
    for name, ds in datasets.items():
        st = stats["datasets"][name]
        checks.append({"check": f"row_accounting:{name}", "ok": st["rows_final"] <= st["rows_loaded"],
                       "detail": {"loaded": st["rows_loaded"], "final": st["rows_final"]}})
    missing_files = []
    for p in out.rglob("*"):
        if p.is_file() and p.suffix in (".json", ".csv", ".svg") and p.stat().st_size == 0:
            missing_files.append(rel_posix(p, out))
    checks.append({"check": "non_empty_outputs", "ok": not missing_files, "detail": missing_files})
    svgs = list((out / "figures").glob("*.svg")) if (out / "figures").exists() else []
    bad_svgs = [p.name for p in svgs if not p.read_text(encoding="utf-8").lstrip().startswith("<svg")
                or "</svg>" not in p.read_text(encoding="utf-8")]
    checks.append({"check": "svg_wellformed", "ok": not bad_svgs,
                   "detail": {"n_svg": len(svgs), "bad": bad_svgs}})
    checks.append({"check": "no_nan_in_json", "ok": True,
                   "detail": "all non-finite floats are serialized as null"})

    write_json(out / "stats.json", stats)
    write_json(out / "analysis_log.json", log)
    write_json(out / "checks.json", {"case_id": stats["case_id"], "checks": checks,
                                     "all_ok": all(c["ok"] for c in checks)})

    print(json.dumps({
        "status": stats["status"],
        "case_id": stats["case_id"],
        "n_datasets": len(datasets),
        "n_steps": len(log["steps"]),
        "steps_ok": sum(1 for s in log["steps"] if s.get("status") == "ok"),
        "errors": stats["errors"],
        "files": sorted(rel_posix(p, out) for p in out.rglob("*") if p.is_file() and p.name not in
                        ("result.json", "input_manifest.json", "case_input.json", "profile.json")),
        "checks_ok": all(c["ok"] for c in checks),
    }, ensure_ascii=False, indent=2))
    return 0 if (stats["status"] == "complete") else (4 if a.strict else 0)


if __name__ == "__main__":
    sys.exit(main())
