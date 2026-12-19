#!/usr/bin/env python3
"""Table discovery and loading (CSV / TSV / JSON / SQLite) using the standard library only."""
from __future__ import annotations

import csv
import io
import json
import re
import sqlite3
from pathlib import Path

from common import MISSING_TOKENS, sha256_file, to_float

NUMERIC_NAME_RE = re.compile(r"^[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?$")


def _safe_name(s):
    return re.sub(r"[^0-9A-Za-z_.-]+", "_", s)


def _is_numeric_string(s):
    s = s.strip()
    if not NUMERIC_NAME_RE.match(s):
        return False
    if re.match(r"^[+-]?0\d", s):  # leading zero -> identifier/code, keep as text
        return False
    if len(s.split(".")[0].lstrip("+-")) > 15:  # long integer id
        return False
    return True


def sqlite_tables(path):
    uri = f"file:{Path(path).resolve()}?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    try:
        rows = con.execute(
            "SELECT name, type FROM sqlite_master WHERE type IN ('table','view') "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
        return [(r[0], r[1]) for r in rows]
    finally:
        con.close()


def look_like_table_json(path):
    try:
        obj = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return False
    if isinstance(obj, list):
        return bool(obj) and all(isinstance(x, dict) for x in obj)
    if isinstance(obj, dict):
        for k in ("data", "rows", "records", "items", "results"):
            v = obj.get(k)
            if isinstance(v, list) and v and all(isinstance(x, dict) for x in v):
                return True
        return False
    return False


def discover_tables(input_dir):
    """Return a list of table specs: {name, path, format, table?, sha256, bytes}."""
    inp = Path(input_dir)
    specs = []
    used = set()

    def unique(name):
        base, i = name, 2
        while name in used:
            name = f"{base}_{i}"
            i += 1
        used.add(name)
        return _safe_name(name)

    for p in sorted(inp.rglob("*")):
        if not p.is_file() or any(part.startswith(".") for part in p.relative_to(inp).parts):
            continue
        rel = str(p.relative_to(inp)).replace("\\", "/")
        suffix = p.suffix.lower()
        parent = "" if p.parent == inp else _safe_name(p.parent.relative_to(inp).as_posix().replace("/", "_"))
        stem = _safe_name(p.stem)
        if suffix in (".csv", ".tsv", ".tab"):
            specs.append({"name": unique((parent + "_" if parent else "") + stem), "path": rel,
                          "format": "tsv" if suffix in (".tsv", ".tab") else "csv",
                          "abs_path": str(p), "sha256": sha256_file(p), "bytes": p.stat().st_size})
        elif suffix == ".json" and p.name.lower() not in ("case.json", "config.json", "package.json") \
                and look_like_table_json(p):
            specs.append({"name": unique((parent + "_" if parent else "") + stem), "path": rel,
                          "format": "json", "abs_path": str(p), "sha256": sha256_file(p),
                          "bytes": p.stat().st_size})
        elif suffix in (".sqlite", ".sqlite3", ".db"):
            try:
                tables = sqlite_tables(p)
            except Exception:
                tables = []
            for tname, ttype in tables:
                specs.append({"name": unique(f"{stem}.{tname}"), "path": rel, "format": "sqlite",
                              "table": tname, "table_type": ttype, "abs_path": str(p),
                              "sha256": sha256_file(p), "bytes": p.stat().st_size})
    return specs


def _infer_columns(raw_columns, rows):
    cols = []
    for c in raw_columns:
        vals = [r.get(c) for r in rows if not (isinstance(r.get(c), str) and r.get(c).strip().lower() in MISSING_TOKENS)]
        if vals and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in vals):
            typ = "numeric"
        elif vals and all(isinstance(v, str) and _is_numeric_string(v) for v in vals):
            typ = "numeric"
        elif vals and all(isinstance(v, str) and re.match(r"^\d{4}-\d{2}-\d{2}", v) for v in vals):
            typ = "date"
        else:
            typ = "text"
        cols.append({"name": c, "type_hint": typ})
    return cols


def load_table(spec, input_dir):
    """Load a spec into (columns:[{name,type_hint}], rows:[dict]). Missing -> None; numeric parsed."""
    fmt = spec["format"]
    raw_rows = []
    raw_columns = []
    if fmt in ("csv", "tsv"):
        path = Path(spec.get("abs_path") or (Path(input_dir) / spec["path"]))
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        delimiter = spec.get("delimiter") or ("\t" if fmt == "tsv" else None)
        if delimiter is None:
            try:
                delimiter = csv.Sniffer().sniff(text[:20000], delimiters=",;\t|").delimiter
            except Exception:
                delimiter = ","
        reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
        raw_columns = [c.strip() if isinstance(c, str) else c for c in (reader.fieldnames or [])]
        for r in reader:
            raw_rows.append({(k.strip() if isinstance(k, str) else k): v for k, v in r.items() if k is not None})
    elif fmt == "json":
        path = Path(spec.get("abs_path") or (Path(input_dir) / spec["path"]))
        obj = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(obj, dict):
            for k in ("data", "rows", "records", "items", "results"):
                if isinstance(obj.get(k), list):
                    obj = obj[k]
                    break
        if isinstance(obj, list):
            raw_rows = [dict(x) for x in obj if isinstance(x, dict)]
        if raw_rows:
            seen = []
            for r in raw_rows:
                for k in r:
                    if k not in seen:
                        seen.append(k)
            raw_columns = seen
    elif fmt == "sqlite":
        path = Path(spec.get("abs_path") or (Path(input_dir) / spec["path"]))
        uri = f"file:{path.resolve()}?mode=ro"
        con = sqlite3.connect(uri, uri=True)
        con.row_factory = sqlite3.Row
        try:
            table = spec.get("table")
            q = 'SELECT * FROM "' + str(table).replace('"', '""') + '"'
            cur = con.execute(q)
            raw_columns = [d[0] for d in (cur.description or [])]
            for r in cur.fetchall():
                d = {}
                for k in raw_columns:
                    v = r[k]
                    if isinstance(v, (bytes, bytearray)):
                        v = v.hex()
                    d[k] = v
                raw_rows.append(d)
        finally:
            con.close()
    else:
        raise ValueError(f"unsupported table format: {fmt}")

    raw_columns = [c for c in raw_columns if c is not None]
    cols = _infer_columns(raw_columns, raw_rows)
    numeric_cols = {c["name"] for c in cols if c["type_hint"] == "numeric"}
    rows = []
    for r in raw_rows:
        out = {}
        for c in raw_columns:
            v = r.get(c)
            if isinstance(v, str):
                if v.strip().lower() in MISSING_TOKENS:
                    v = None
                elif c in numeric_cols:
                    v = to_float(v)
                    if v is None and isinstance(r.get(c), str) and r.get(c).strip():
                        v = r.get(c)
                else:
                    v = v.strip() if v != v.strip() else v
            elif isinstance(v, float) and v != v:
                v = None
            out[c] = v
        rows.append(out)
    return cols, rows


def write_rows_csv(path, columns, rows):
    """Write rows (list of dicts) as CSV with a stable column order."""
    from pathlib import Path as _P
    _P(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(columns), extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({c: ("" if r.get(c) is None else r.get(c)) for c in columns})
