#!/usr/bin/env python3
"""Step 1: profile every table found under the input directory (read-only).

Usage:
  python3 scripts/profile.py --input /input --out /app/work/profile.json [--out /app/output/profile.json]

For each table: n_rows, n_columns, per-column type hint, n_missing, n_unique, numeric summary
(n/mean/sd/min/q1/median/q3/max), IQR outlier count + example row indices, constant columns,
duplicate-row count, top categorical values. SQLite tables are listed with schema + row counts.
The profile is evidence: every later cleaning decision should point at a finding here.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (SKILL_NAME, SKILL_VERSION, is_missing, mean, quantile, sd,  # noqa: E402
                    sha256_file, summarize_numeric, write_json)
from tables import discover_tables, load_table, sqlite_tables  # noqa: E402

MAX_TOP = 12


def profile_table(spec, input_dir):
    cols, rows = load_table(spec, input_dir)
    names = [c["name"] for c in cols]
    types = {c["name"]: c["type_hint"] for c in cols}
    n = len(rows)
    col_profiles = {}
    for name in names:
        vals = [r.get(name) for r in rows]
        nonmissing = [v for v in vals if not is_missing(v)]
        missing = n - len(nonmissing)
        uniq = []
        seen = set()
        for v in nonmissing:
            k = str(v)
            if k not in seen:
                seen.add(k)
                uniq.append(v)
        prof = {"type_hint": types[name], "n_missing": missing,
                "missing_pct": (round(100.0 * missing / n, 4) if n else None),
                "n_unique": len(uniq)}
        if types[name] == "numeric":
            xs = [float(v) for v in nonmissing if isinstance(v, (int, float))]
            prof.update(summarize_numeric(xs))
            if len(xs) >= 4:
                s = sorted(xs)
                q1, q3 = quantile(s, 0.25), quantile(s, 0.75)
                iqr = q3 - q1
                lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
                out_idx = [i for i, r in enumerate(rows)
                           if isinstance(r.get(name), (int, float)) and (r[name] < lo or r[name] > hi)]
                prof["iqr_outlier_rule"] = {"q1": q1, "q3": q3, "iqr": iqr, "low": lo, "high": hi}
                prof["iqr_outlier_count"] = len(out_idx)
                prof["iqr_outlier_row_indices_0based"] = out_idx[:20]
            neg = [x for x in xs if x < 0]
            prof["n_negative"] = len(neg)
            prof["n_zero"] = sum(1 for x in xs if x == 0)
            if len(set(xs)) <= 1 and xs:
                prof["constant"] = True
                prof["constant_value"] = xs[0]
        else:
            # top values, stable order by count then value
            counts = {}
            for v in nonmissing:
                counts[str(v)] = counts.get(str(v), 0) + 1
            top = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:MAX_TOP]
            prof["top_values"] = [{"value": k, "count": c} for k, c in top]
            if len(uniq) == 1 and uniq:
                prof["constant"] = True
                prof["constant_value"] = uniq[0]
        col_profiles[name] = prof

    keyed = {}
    dup_rows = 0
    for r in rows:
        k = json.dumps([r.get(c) for c in names], ensure_ascii=False, default=str)
        keyed[k] = keyed.get(k, 0) + 1
    dup_rows = sum(v - 1 for v in keyed.values() if v > 1)

    out = {
        "name": spec["name"], "path": spec["path"], "format": spec["format"],
        "sha256": spec.get("sha256"), "bytes": spec.get("bytes"),
        "n_rows": n, "n_columns": len(names), "columns": names, "column_profiles": col_profiles,
        "n_duplicate_rows": dup_rows,
        "n_complete_rows": sum(1 for r in rows if all(not is_missing(r.get(c)) for c in names)),
    }
    if spec.get("format") == "sqlite":
        out["sqlite_table"] = spec.get("table")
        out["sqlite_table_type"] = spec.get("table_type")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--out", default="/app/work/profile.json")
    a = ap.parse_args()
    inp = Path(a.input)

    specs = discover_tables(inp)
    tables = []
    errors = []
    for spec in specs:
        try:
            tables.append(profile_table(spec, inp))
        except Exception as exc:  # keep going; record the failure honestly
            errors.append({"name": spec.get("name"), "path": spec.get("path"),
                           "format": spec.get("format"), "error": f"{type(exc).__name__}: {exc}"})

    sqlite_files = []
    for p in sorted(inp.rglob("*")):
        if p.suffix.lower() in (".sqlite", ".sqlite3", ".db") and p.is_file():
            try:
                sqlite_files.append({
                    "path": str(p.relative_to(inp)).replace("\\", "/"),
                    "sha256": sha256_file(p),
                    "tables": [{"name": t, "type": ty} for t, ty in sqlite_tables(p)],
                })
            except Exception as exc:
                sqlite_files.append({"path": str(p.relative_to(inp)).replace("\\", "/"),
                                     "error": f"{type(exc).__name__}: {exc}"})
    text_documents = []
    for p in sorted(inp.rglob("*")):
        if p.suffix.lower() in (".md", ".txt", ".json", ".yaml", ".yml", ".html") and p.is_file():
            if p.suffix.lower() == ".json" and p.name.lower() in ("case.json",):
                continue
            try:
                text_documents.append({"path": str(p.relative_to(inp)).replace("\\", "/"),
                                       "bytes": p.stat().st_size, "first_line": p.read_text(
                                           encoding="utf-8", errors="replace").splitlines()[0][:160]
                                       if p.stat().st_size else ""})
            except Exception:
                pass

    profile = {
        "skill": {"name": SKILL_NAME, "version": SKILL_VERSION},
        "input_dir": str(inp),
        "n_tables": len(tables),
        "tables": tables,
        "sqlite_files": sqlite_files,
        "text_documents": text_documents,
        "errors": errors,
        "notes": [
            "n_missing counts explicit missing tokens (empty, NA, N/A, NaN, null, none, ?, ., -) as missing.",
            "IQR outliers use the 1.5*IQR rule on non-missing numeric values; counts are advisory, not deletion rules.",
            "type_hint=numeric requires every non-missing value to parse and preserves leading-zero codes as text.",
        ],
    }
    write_json(a.out, profile)
    brief = {
        "n_tables": len(tables),
        "tables": [{"name": t["name"], "format": t["format"], "n_rows": t["n_rows"],
                    "n_columns": t["n_columns"], "n_duplicate_rows": t["n_duplicate_rows"],
                    "missing_cols": {c: p["n_missing"] for c, p in t["column_profiles"].items()
                                     if p["n_missing"]},
                    "outlier_cols": {c: p.get("iqr_outlier_count", 0)
                                     for c, p in t["column_profiles"].items()
                                     if p.get("iqr_outlier_count")},
                    } for t in tables],
        "sqlite_files": sqlite_files,
        "errors": errors,
    }
    print(json.dumps(brief, ensure_ascii=False, indent=2))
    if errors:
        print("WARN: some tables could not be profiled; see errors in " + a.out, file=sys.stderr)
    return 0 if not errors else 3


if __name__ == "__main__":
    sys.exit(main())
