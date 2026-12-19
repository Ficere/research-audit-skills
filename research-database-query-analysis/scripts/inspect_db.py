#!/usr/bin/env python3
"""Build a reproducible SQLite snapshot from the input databases/CSVs and profile it.

  * copies every SQLite table (and CSV/TSV table) into work/snapshot.sqlite, recording
    the source file, sha256 and table name for each snapshot table;
  * profiles rows/columns (nulls, distinct, min/max, sample values, duplicates,
    candidate keys);
  * discovers join candidates between tables (declared FKs + name matches) with
    overlap / uniqueness / cardinality so a query can pick a safe join path;
  * normalises a data dictionary from case.json / documentation into field-level
    descriptions and produces work/field_dictionary.{json,md} for every column.

Usage: python3 inspect_db.py --work /app/work
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditlib import read_json, read_text, write_json  # noqa: E402

NUM_RE = re.compile(r"^-?\d+(?:\.\d+)?$")


def q(name: str) -> str:
    return '"' + str(name).replace('"', '""') + '"'


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def infer_value_type(values):
    vals = [v for v in values if v is not None and str(v).strip() != ""]
    if not vals:
        return "unknown"
    n_num = 0
    n_date = 0
    for v in vals[:500]:
        s = str(v)
        if NUM_RE.match(s.strip()):
            n_num += 1
        elif re.match(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}", s) or re.match(r"^\d{1,2}/\d{1,2}/\d{4}", s):
            n_date += 1
    if n_num >= 0.95 * len(vals[:500]):
        return "numeric"
    if n_date >= 0.95 * len(vals[:500]):
        return "date"
    return "text"


def sanitize_table_name(name: str) -> str:
    s = re.sub(r"[^A-Za-z0-9_]+", "_", name).strip("_")
    return s or "table"


def load_sqlite_into(conn, path: Path, snapshot_tables: dict, sources: list):
    src = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    src.row_factory = sqlite3.Row
    try:
        objs = src.execute(
            "SELECT type, name, sql FROM sqlite_master WHERE type IN ('table','view') AND name NOT LIKE 'sqlite_%' ORDER BY type, name"
        ).fetchall()
        prefix = sanitize_table_name(path.stem)
        for obj in objs:
            typ, name, sql = obj["type"], obj["name"], obj["sql"] or ""
            target = sanitize_table_name(name)
            if target in snapshot_tables:
                target = f"{prefix}__{target}"
            if typ == "table":
                ddl = re.sub(r"^CREATE\s+TABLE\s+(IF\s+NOT\s+EXISTS\s+)?", "CREATE TABLE ", sql, count=1, flags=re.I)
                # strip schema qualifier on the table name if any
                ddl = re.sub(r'^(CREATE TABLE\s+)(?:"?[\w]+"?\.)("?[\w]+"?)', r"\1\2", ddl)
                try:
                    conn.execute(ddl)
                except sqlite3.Error:
                    # fallback: recreate columns from PRAGMA
                    cols = src.execute(f"PRAGMA table_info({q(name)})").fetchall()
                    coldefs = ", ".join(
                        q(c["name"]) + (" TEXT" if not c["type"] else " " + str(c["type"]))
                        for c in cols
                    )
                    conn.execute(f"CREATE TABLE {q(target)} ({coldefs})")
                cols = [c["name"] for c in src.execute(f"PRAGMA table_info({q(name)})").fetchall()]
                if cols:
                    placeholders = ",".join("?" for _ in cols)
                    select_cols = ",".join(q(c) for c in cols)
                    cur = src.execute(f"SELECT {select_cols} FROM {q(name)}")
                    n = 0
                    for row in cur:
                        vals = []
                        for v in row:
                            vals.append(v if not isinstance(v, (bytes, bytearray, memoryview)) else "0x" + bytes(v).hex()[:80])
                        conn.execute(f"INSERT INTO {q(target)} VALUES ({placeholders})", vals)
                        n += 1
                    sources.append({"snapshot_table": target, "source_file": path.name, "source_table": name,
                                    "source_kind": "sqlite", "rows": n, "sha256": sha256_file(path)})
                    snapshot_tables[target] = {"source_file": path.name, "source_table": name, "kind": "sqlite"}
            elif typ == "view":
                try:
                    conn.execute(f"CREATE VIEW {q(target)} AS " + re.sub(r"^CREATE\s+VIEW\s+\S+\s+AS\s+", "", sql, flags=re.I))
                    sources.append({"snapshot_table": target, "source_file": path.name, "source_table": name,
                                    "source_kind": "sqlite_view", "rows": None, "sha256": sha256_file(path)})
                    snapshot_tables[target] = {"source_file": path.name, "source_table": name, "kind": "sqlite_view"}
                except sqlite3.Error:
                    pass
    finally:
        src.close()


def load_csv_into(conn, path: Path, snapshot_tables: dict, sources: list):
    raw = read_text(path)
    delim = "\t" if path.suffix.lower() == ".tsv" else ","
    rows = list(csv.reader(raw.splitlines(), delimiter=delim))
    if not rows:
        return
    header = [sanitize_table_name(h) or f"col{i+1}" for i, h in enumerate(rows[0])]
    data = rows[1:]
    target = sanitize_table_name(path.stem)
    base = target
    k = 1
    while target in snapshot_tables:
        k += 1
        target = f"{base}_{k}"
    type_tests = [[] for _ in header]
    for r in data:
        for i in range(len(header)):
            type_tests[i].append(r[i] if i < len(r) else None)
    types = [infer_value_type(vals) for vals in type_tests]
    coldefs = []
    for h, t in zip(header, types):
        sqltype = "REAL" if t == "numeric" else "TEXT"
        coldefs.append(f"{q(h)} {sqltype}")
    conn.execute(f"CREATE TABLE {q(target)} ({', '.join(coldefs)})")
    n = 0
    ph = ",".join("?" for _ in header)
    for r in data:
        vals = []
        for i, t in enumerate(types):
            v = r[i] if i < len(r) else None
            if v is None or str(v).strip() == "":
                vals.append(None)
            elif t == "numeric":
                try:
                    f = float(v)
                    vals.append(int(f) if f.is_integer() and "." not in str(v) and "e" not in str(v).lower() else f)
                except ValueError:
                    vals.append(v)
            else:
                vals.append(v)
        conn.execute(f"INSERT INTO {q(target)} VALUES ({ph})", vals)
        n += 1
    sources.append({"snapshot_table": target, "source_file": path.name, "source_table": path.stem,
                    "source_kind": path.suffix.lstrip("."), "rows": n, "sha256": sha256_file(path)})
    snapshot_tables[target] = {"source_file": path.name, "source_table": path.stem, "kind": path.suffix.lstrip(".")}


def collect_dictionary(case_obj, doc_files: list, case_path: str):
    """Normalise data dictionary entries from case.json and documentation files."""
    entries = []

    def add(table, column, description, unit="", dtype="", allowed=None, source=""):
        if not column:
            return
        entries.append({
            "table": str(table or ""),
            "column": str(column),
            "description": str(description or "").strip(),
            "unit": str(unit or "").strip(),
            "type": str(dtype or "").strip(),
            "allowed_values": allowed,
            "source": source,
        })

    def from_obj(obj, source, table=""):
        if isinstance(obj, dict):
            # dict column -> description/spec
            for k, v in obj.items():
                if isinstance(v, (str, int, float)) and len(str(k)) < 80:
                    add(table, k, str(v), source=source)
                elif isinstance(v, dict) and any(x in v for x in ("description", "desc", "meaning", "unit", "type", "values", "allowed", "说明", "含义")):
                    add(
                        table or v.get("table", ""), v.get("column", k),
                        v.get("description") or v.get("desc") or v.get("meaning") or v.get("说明") or v.get("含义") or "",
                        v.get("unit") or "", v.get("type") or "",
                        v.get("values") or v.get("allowed") or v.get("allowed_values"), source,
                    )
                elif isinstance(v, (list, dict)):
                    # nested: table -> {column: spec}
                    from_obj(v, source, table=table or (k if isinstance(v, dict) else ""))
        elif isinstance(obj, list):
            for item in obj:
                if isinstance(item, dict):
                    col = item.get("column") or item.get("field") or item.get("name") or item.get("variable")
                    if col:
                        add(
                            item.get("table") or table, col,
                            item.get("description") or item.get("desc") or item.get("meaning") or item.get("说明") or item.get("含义") or "",
                            item.get("unit") or "", item.get("type") or "",
                            item.get("values") or item.get("allowed") or item.get("allowed_values"),
                            item.get("source") or source,
                        )
                elif isinstance(item, str):
                    parse_line(item, source)

    def parse_line(line, source):
        line = line.strip()
        if not line or line.startswith("#"):
            return
        # markdown table row | column | type | description |
        if line.startswith("|") and line.count("|") >= 3:
            cells = [c.strip() for c in line.strip("|").split("|")]
            if not cells or set(cells[0]) <= set("-: "):
                return
            col = cells[0].strip("`")
            if col.lower() in ("column", "field", "name", "variable", "列", "字段"):
                return
            desc = " | ".join(cells[2:]) if len(cells) > 2 else cells[1]
            dtype = cells[1] if len(cells) > 2 else ""
            add("", col, desc, dtype=dtype, source=source)
            return
        # `column: description` or `column - description`
        m = re.match(r"^[-*]?\s*`?([A-Za-z_][\w\s]*?)`?\s*[:：\-–—]\s*(.+)$", line)
        if m and len(m.group(1)) < 60:
            add("", m.group(1).strip(), m.group(2).strip(), source=source)
            return
        # `column (unit): description`
        m = re.match(r"^[-*]?\s*`?([A-Za-z_]\w*)`?\s*\(([^)]+)\)\s*[:：\-–—]?\s*(.+)$", line)
        if m:
            add("", m.group(1), m.group(3), unit=m.group(2), source=source)

    for key in ("data_dictionary", "dictionary", "codebook", "field_descriptions", "column_descriptions",
                "column_metadata", "variables_metadata", "schema_definition"):
        v = find_key(case_obj, [key])
        if v is not None:
            from_obj(v, f"case.json#{key}")
    for f in doc_files or []:
        p = Path(f)
        if p.suffix.lower() in (".md", ".txt", ".rst", ".tex", ".html", ".htm", ".yaml", ".yml", ".csv", ".tsv"):
            txt = read_text(p)
            for line in txt.splitlines():
                parse_line(line, p.name)
        elif p.suffix.lower() == ".json":
            obj = read_json(p)
            if obj is not None:
                from_obj(obj, p.name)
    return entries


def find_key(obj, names):
    if isinstance(obj, dict):
        for n in names:
            for k, v in obj.items():
                if str(k).lower() == n.lower():
                    return v
        for v in obj.values():
            got = find_key(v, names)
            if got is not None:
                return got
    elif isinstance(obj, list):
        for v in obj:
            got = find_key(v, names)
            if got is not None:
                return got
    return None


def profile_table(conn, table):
    cols = conn.execute(f"PRAGMA table_info({q(table)})").fetchall()
    n = conn.execute(f"SELECT COUNT(*) FROM {q(table)}").fetchone()[0]
    profile = {"table": table, "rows": n, "columns": []}
    for c in cols:
        name = c[1]
        typ = c[2] or ""
        nulls = conn.execute(f"SELECT COUNT(*) FROM {q(table)} WHERE {q(name)} IS NULL OR {q(name)} = ''").fetchone()[0]
        distinct = conn.execute(f"SELECT COUNT(DISTINCT {q(name)}) FROM {q(table)}").fetchone()[0]
        mn = conn.execute(f"SELECT MIN({q(name)}) FROM {q(table)}").fetchone()[0]
        mx = conn.execute(f"SELECT MAX({q(name)}) FROM {q(table)}").fetchone()[0]
        try:
            top = conn.execute(
                f"SELECT {q(name)} AS v, COUNT(*) AS c FROM {q(table)} WHERE {q(name)} IS NOT NULL GROUP BY {q(name)} ORDER BY c DESC, v LIMIT 5"
            ).fetchall()
            top_vals = [{"value": r[0] if not isinstance(r[0], (bytes, bytearray)) else "0x" + bytes(r[0]).hex()[:40], "count": r[1]} for r in top]
        except sqlite3.Error:
            top_vals = []
        nonnull = n - nulls
        # infer numeric min/max only when the column is numeric
        numeric_ok = False
        if nonnull > 0:
            try:
                bad = conn.execute(
                    f"SELECT COUNT(*) FROM {q(table)} WHERE {q(name)} IS NOT NULL AND {q(name)} != '' AND typeof({q(name)}) NOT IN ('integer','real')"
                ).fetchone()[0]
                numeric_ok = bad == 0
            except sqlite3.Error:
                numeric_ok = False
        profile["columns"].append({
            "name": name,
            "declared_type": typ,
            "numeric": numeric_ok,
            "n": n,
            "missing": nulls,
            "missing_pct": round(100.0 * nulls / n, 3) if n else 0.0,
            "distinct": distinct,
            "unique_key_candidate": bool(n > 0 and distinct == n and nulls == 0),
            "min": mn if numeric_ok else None,
            "max": mx if numeric_ok else None,
            "top_values": top_vals,
        })
    try:
        dup = conn.execute(
            f"SELECT COUNT(*) FROM (SELECT 1 FROM {q(table)} GROUP BY {', '.join(q(c[1]) for c in cols)} HAVING COUNT(*) > 1)"
        ).fetchone()[0]
    except sqlite3.Error:
        dup = None
    profile["duplicate_groups_full_row"] = dup
    sample = conn.execute(f"SELECT * FROM {q(table)} LIMIT 3").fetchall()
    profile["sample_rows"] = [[v if not isinstance(v, (bytes, bytearray)) else "0x" + bytes(v).hex()[:40] for v in row] for row in sample]
    profile["column_names"] = [c[1] for c in cols]
    return profile


def join_candidates(conn, profiles):
    out = []
    tables = {p["table"]: p for p in profiles}
    names = list(tables.keys())
    fk_set = set()
    for t in names:
        try:
            fks = conn.execute(f"PRAGMA foreign_key_list({q(t)})").fetchall()
        except sqlite3.Error:
            fks = []
        for fk in fks:
            fk_set.add((t, fk[3], fk[2], fk[4], fk[3], fk[4]))
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if a == b:
                continue
            for ca in tables[a]["columns"]:
                for cb in tables[b]["columns"]:
                    na, nb = ca["name"].lower(), cb["name"].lower()
                    name_score = 0
                    reason = ""
                    if na == nb:
                        name_score, reason = 3, "same column name"
                    elif na.endswith("_id") and nb == "id":
                        name_score, reason = 2, f"{ca['name']} references id"
                    elif nb.endswith("_id") and na == "id":
                        name_score, reason = 2, f"{cb['name']} references id"
                    elif na.endswith("_id") and nb.endswith("_id") and na[:-3] == nb[:-3]:
                        name_score, reason = 2, "same *_id key"
                    elif na.endswith("_key") and nb == na[:-4]:
                        name_score, reason = 2, "key name match"
                    elif na.endswith("_code") and nb.endswith("_code") and na[:-5] == nb[:-5]:
                        name_score, reason = 2, "code name match"
                    if not name_score:
                        continue
                    try:
                        ld = conn.execute(f"SELECT COUNT(DISTINCT {q(ca['name'])}) FROM {q(a)} WHERE {q(ca['name'])} IS NOT NULL AND {q(ca['name'])} != ''").fetchone()[0]
                        rd = conn.execute(f"SELECT COUNT(DISTINCT {q(cb['name'])}) FROM {q(b)} WHERE {q(cb['name'])} IS NOT NULL AND {q(cb['name'])} != ''").fetchone()[0]
                        if ld == 0 or rd == 0:
                            continue
                        overlap = conn.execute(
                            f"SELECT COUNT(*) FROM (SELECT DISTINCT {q(ca['name'])} AS k FROM {q(a)} WHERE {q(ca['name'])} IS NOT NULL) x "
                            f"WHERE x.k IN (SELECT {q(cb['name'])} FROM {q(b)} WHERE {q(cb['name'])} IS NOT NULL)"
                        ).fetchone()[0]
                    except sqlite3.Error:
                        continue
                    if overlap == 0:
                        continue
                    right_unique = bool(ca["unique_key_candidate"] and False)  # placeholder; computed below
                    ru = conn.execute(
                        f"SELECT COUNT(*) FROM (SELECT {q(cb['name'])} FROM {q(b)} WHERE {q(cb['name'])} IS NOT NULL GROUP BY {q(cb['name'])} HAVING COUNT(*) > 1)"
                    ).fetchone()[0]
                    lu = conn.execute(
                        f"SELECT COUNT(*) FROM (SELECT {q(ca['name'])} FROM {q(a)} WHERE {q(ca['name'])} IS NOT NULL GROUP BY {q(ca['name'])} HAVING COUNT(*) > 1)"
                    ).fetchone()[0]
                    if lu == 0 and ru == 0:
                        card = "1:1"
                    elif lu == 0 and ru > 0:
                        card = "1:N"
                    elif lu > 0 and ru == 0:
                        card = "N:1"
                    else:
                        card = "N:M"
                    is_fk = (a, ca["name"], b, cb["name"]) in {(x[0], x[1], x[2], x[3]) for x in fk_set}
                    out.append({
                        "left_table": a, "left_column": ca["name"],
                        "right_table": b, "right_column": cb["name"],
                        "name_reason": ("declared foreign key; " + reason) if is_fk else reason,
                        "declared_fk": is_fk, "name_score": name_score + (2 if is_fk else 0),
                        "left_distinct": ld, "right_distinct": rd,
                        "overlap_values": overlap, "coverage_left": round(overlap / ld, 4) if ld else None,
                        "coverage_right": round(overlap / rd, 4) if rd else None,
                        "left_has_duplicates": lu > 0, "right_has_duplicates": ru > 0,
                        "cardinality": card,
                        "fanout_risk": card in ("1:N", "N:M"),
                        "safe_join_hint": ("aggregate the N side first" if card in ("1:N", "N:M") else "ok"),
                    })
    # declared foreign keys that were not already captured by name matching
    covered = {(j["left_table"], j["left_column"], j["right_table"], j["right_column"]) for j in out}
    for (lt, lc, rt, rc, _a, _b) in fk_set:
        if (lt, lc, rt, rc) in covered:
            continue
        try:
            ld = conn.execute(f"SELECT COUNT(DISTINCT {q(lc)}) FROM {q(lt)} WHERE {q(lc)} IS NOT NULL AND {q(lc)} != ''").fetchone()[0]
            rd = conn.execute(f"SELECT COUNT(DISTINCT {q(rc)}) FROM {q(rt)} WHERE {q(rc)} IS NOT NULL AND {q(rc)} != ''").fetchone()[0]
            overlap = conn.execute(
                f"SELECT COUNT(*) FROM (SELECT DISTINCT {q(lc)} AS k FROM {q(lt)} WHERE {q(lc)} IS NOT NULL) x "
                f"WHERE x.k IN (SELECT {q(rc)} FROM {q(rt)} WHERE {q(rc)} IS NOT NULL)"
            ).fetchone()[0]
            lu = conn.execute(f"SELECT COUNT(*) FROM (SELECT {q(lc)} FROM {q(lt)} WHERE {q(lc)} IS NOT NULL GROUP BY {q(lc)} HAVING COUNT(*) > 1)").fetchone()[0]
            ru = conn.execute(f"SELECT COUNT(*) FROM (SELECT {q(rc)} FROM {q(rt)} WHERE {q(rc)} IS NOT NULL GROUP BY {q(rc)} HAVING COUNT(*) > 1)").fetchone()[0]
        except sqlite3.Error:
            ld = rd = overlap = None
            lu = ru = 0
        if lu == 0 and ru == 0:
            card = "1:1"
        elif lu == 0 and ru > 0:
            card = "1:N"
        elif lu > 0 and ru == 0:
            card = "N:1"
        else:
            card = "N:M"
        out.append({
            "left_table": lt, "left_column": lc, "right_table": rt, "right_column": rc,
            "name_reason": "declared foreign key", "declared_fk": True, "name_score": 4,
            "left_distinct": ld, "right_distinct": rd, "overlap_values": overlap,
            "coverage_left": round(overlap / ld, 4) if (ld and overlap is not None) else None,
            "coverage_right": round(overlap / rd, 4) if (rd and overlap is not None) else None,
            "left_has_duplicates": lu > 0, "right_has_duplicates": ru > 0,
            "cardinality": card, "fanout_risk": card in ("1:N", "N:M"),
            "safe_join_hint": ("aggregate the N side first" if card in ("1:N", "N:M") else "ok"),
        })
    out.sort(key=lambda x: (-x.get("name_score", 0), -x.get("overlap_values", 0)))
    return out[:60]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--rebuild", action="store_true", help="rebuild snapshot.sqlite")
    args = ap.parse_args(argv)
    work = Path(args.work)
    manifest = read_json(work / "input_manifest.json", {}) or {}
    case = read_json(manifest.get("case_json", ""), {}) if manifest.get("case_json") else {}
    case = case if isinstance(case, dict) else {}
    snap_path = work / "snapshot.sqlite"
    if snap_path.exists() and not args.rebuild:
        snap_path.unlink()
    conn = sqlite3.connect(str(snap_path))
    conn.execute("PRAGMA foreign_keys=OFF")
    snapshot_tables, sources = {}, []
    errors = []
    for f in manifest.get("db_files") or []:
        try:
            load_sqlite_into(conn, Path(f), snapshot_tables, sources)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"db {f}: {exc}")
    for f in manifest.get("data_files") or []:
        p = Path(f)
        if p.suffix.lower() in (".csv", ".tsv"):
            try:
                load_csv_into(conn, p, snapshot_tables, sources)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"csv {f}: {exc}")
        elif p.suffix.lower() in (".xlsx", ".xls", ".parquet"):
            errors.append(f"{f}: binary spreadsheet format not read by the stdlib loader; export it to CSV or read it with an available tool")
    conn.commit()

    table_names = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type IN ('table','view') AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()]
    profiles = []
    for t in table_names:
        try:
            profiles.append(profile_table(conn, t))
        except sqlite3.Error as exc:
            errors.append(f"profile {t}: {exc}")
    joins = join_candidates(conn, profiles)

    dict_entries = collect_dictionary(case, manifest.get("doc_files") or [], manifest.get("case_json", ""))
    profile_by_table = {p["table"]: p for p in profiles}
    field_rows = []
    for p in profiles:
        for c in p["columns"]:
            desc, unit, dtype, allowed, src = "", "", "", None, ""
            for e in dict_entries:
                if e["column"].lower() == c["name"].lower() and (not e["table"] or e["table"] == p["table"]):
                    desc, unit, dtype, allowed, src = e["description"], e["unit"], e["type"], e["allowed_values"], e["source"]
                    break
            field_rows.append({
                "table": p["table"],
                "column": c["name"],
                "inferred_type": "numeric" if c["numeric"] else "text",
                "declared_type": c["declared_type"],
                "unit": unit,
                "description": desc,
                "allowed_values": allowed,
                "dictionary_status": "documented" if desc else "inferred_from_data",
                "dictionary_source": src,
                "n": c["n"],
                "missing": c["missing"],
                "missing_pct": c["missing_pct"],
                "distinct": c["distinct"],
                "min": c["min"],
                "max": c["max"],
                "top_values": c["top_values"][:3],
            })
    total_cols = len(field_rows)
    documented = sum(1 for r in field_rows if r["description"])
    schema = {
        "case_id": manifest.get("case_id"),
        "snapshot": str(snap_path),
        "snapshot_tables": [{"table": t, **meta} for t, meta in snapshot_tables.items()],
        "table_sources": sources,
        "tables": profiles,
        "join_candidates": joins,
        "dictionary_entries": dict_entries,
        "dictionary_coverage": {"documented_columns": documented, "total_columns": total_cols,
                                "fraction": round(documented / total_cols, 4) if total_cols else None},
        "errors": errors,
    }
    write_json(work / "schema.json", schema)
    write_json(work / "data_dictionary.json", {"case_id": schema["case_id"], "entries": dict_entries,
                                              "coverage": schema["dictionary_coverage"]})
    write_json(work / "field_dictionary.json", {"case_id": schema["case_id"], "columns": field_rows,
                                              "dictionary_coverage": schema["dictionary_coverage"]})

    # readable schema.md
    lines = [f"# 数据库快照与字段画像 — {schema['case_id']}", ""]
    lines.append("## 表与来源")
    lines.append("")
    for s in sources:
        lines.append(f"- `{s['snapshot_table']}` ← {s['source_file']}:{s['source_table']} ({s['source_kind']}, rows={s['rows']}, sha256={str(s['sha256'])[:16]}…)")
    if not sources:
        lines.append("- （未找到 SQLite / CSV 数据源）")
    lines.append("")
    lines.append("## 表概览")
    for p in profiles:
        lines.append("")
        lines.append(f"### {p['table']}  (rows={p['rows']}, columns={len(p['columns'])}, full-row duplicate groups={p.get('duplicate_groups_full_row')})")
        lines.append("")
        lines.append("| column | type | missing | distinct | min | max | unique? | top values |")
        lines.append("|---|---|---|---|---|---|---|---|")
        for c in p["columns"]:
            top = "; ".join(f"{tv['value']}×{tv['count']}" for tv in c["top_values"][:3])
            lines.append(f"| {c['name']} | {'num' if c['numeric'] else 'text'} | {c['missing']} ({c['missing_pct']}%) | {c['distinct']} | {c['min'] if c['min'] is not None else '—'} | {c['max'] if c['max'] is not None else '—'} | {'yes' if c['unique_key_candidate'] else ''} | {top[:80]} |")
        if p.get("sample_rows"):
            lines.append("")
            lines.append(f"- sample: {json.dumps(p['sample_rows'][0], ensure_ascii=False)[:400]}")
    if joins:
        lines.append("")
        lines.append("## 连接候选（join candidates）")
        lines.append("")
        lines.append("| left | right | reason | overlap | coverage(L/R) | cardinality | fan-out risk | hint |")
        lines.append("|---|---|---|---|---|---|---|---|")
        for j in joins[:30]:
            lines.append(f"| {j['left_table']}.{j['left_column']} | {j['right_table']}.{j['right_column']} | {j.get('name_reason','')} | {j.get('overlap_values','?')} | {j.get('coverage_left','?')}/{j.get('coverage_right','?')} | {j.get('cardinality','?')} | {'yes' if j.get('fanout_risk') else 'no'} | {j.get('safe_join_hint','')} |")
    lines.append("")
    lines.append(f"字典覆盖：{documented}/{total_cols} 列有说明")
    (work / "schema.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (work / "field_dictionary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    conn.close()

    print(f"snapshot: {snap_path}")
    print(f"tables: {[(p['table'], p['rows']) for p in profiles]}")
    print(f"join candidates: {len(joins)}  dictionary coverage: {documented}/{total_cols}")
    if errors:
        print("errors:")
        for e in errors:
            print("  -", e)
    return 0


if __name__ == "__main__":
    sys.exit(main())
