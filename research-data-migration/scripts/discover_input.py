#!/usr/bin/env python3
"""Discover the case: sources, SQLite target, contract, required operations.

Usage:
    python3 scripts/discover_input.py --input /input --work /app/work

Writes <work>/case_brief.json and prints a summary:
  CASE_ID, OUTPUT_CONTRACT keys, SOURCES (path/kind/bytes/sha), TARGET DB
  (path/tables/columns/counts), OPERATIONS (any hints found in case.json/task.md).

Tolerant by design: hidden case layouts vary. It never assumes a fixed schema;
the SQLite target is discovered by extension or by case.json path hints, and
all non-catalog files under /input are treated as candidate sources.
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
from pathlib import Path

from common import (SKIP_DIRS, load_json, now_iso, read_text_any, rel, save_json,
                    sha256_file, slugify)

DB_EXT = (".sqlite", ".sqlite3", ".db")
SOURCE_EXT = {".html": "html", ".htm": "html", ".json": "json", ".jsonl": "jsonl",
              ".ndjson": "jsonl", ".csv": "csv", ".tsv": "tsv", ".txt": "text",
              ".md": "text", ".markdown": "text", ".xml": "xml", ".bib": "bib",
              ".ris": "ris", ".pdf": "pdf", ".xlsx": "xlsx", ".yaml": "yaml",
              ".yml": "yaml"}
CATALOG_NAMES = {"case.json", "task.md", "output-contract.md", "resources.yaml",
                 "env_report.json", "readme.md"}


def list_files(root: Path) -> list[Path]:
    out = []
    for p in sorted(root.rglob("*")):
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        if p.is_file():
            out.append(p)
    return out


def db_info(path: Path) -> dict:
    info = {"path": str(path), "tables": [], "error": None}
    try:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        con.row_factory = sqlite3.Row
        cur = con.cursor()
        tables = [r[0] for r in cur.execute(
            "SELECT name FROM sqlite_master WHERE type IN ('table','view') "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        for t in tables:
            cols = [dict(r) for r in cur.execute(f'PRAGMA table_info("{t}")')]
            try:
                cnt = cur.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
            except sqlite3.Error:
                cnt = None
            info["tables"].append({
                "name": t, "columns": cols, "rows": cnt,
                "primary_key": [c["name"] for c in cols if c.get("pk")],
            })
        con.close()
    except sqlite3.Error as exc:
        info["error"] = str(exc)
    return info


def find_hint(case: dict, keys: tuple, inputs: list[Path]) -> Path | None:
    """Find a file referenced by any of `keys` in case.json (string or dict)."""
    if not isinstance(case, dict):
        return None
    for key in keys:
        v = case.get(key)
        cands = []
        if isinstance(v, str):
            cands.append(v)
        elif isinstance(v, list):
            cands += [x if isinstance(x, str) else json.dumps(x, ensure_ascii=False) for x in v]
        elif isinstance(v, dict):
            for kk in ("path", "file", "filename", "target", "db", "name"):
                if isinstance(v.get(kk), str):
                    cands.append(v[kk])
        for c in cands:
            if not c:
                continue
            name = Path(c).name
            for p in inputs:
                if p.name == name or str(p).endswith(c.lstrip("/")):
                    return p
    return None


def classify(path: Path, db_paths: set[Path]) -> str:
    if path in db_paths:
        return "sqlite"
    ext = path.suffix.lower()
    return SOURCE_EXT.get(ext, "other")


def contract_keys(case: dict) -> list[str]:
    v = None
    if isinstance(case, dict):
        for k in ("output_contract", "outputContract", "contract", "outputs"):
            if k in case:
                v = case[k]
                break
    if isinstance(v, dict):
        return [str(k) for k in v.keys()]
    if isinstance(v, list):
        out = []
        for item in v:
            if isinstance(item, str):
                out.append(item)
            elif isinstance(item, dict):
                for k in ("key", "name", "field", "id"):
                    if item.get(k):
                        out.append(str(item[k]))
                        break
        return out
    return []


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--case", default="")
    a = ap.parse_args()
    inp, work = Path(a.input), Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    all_files = list_files(inp)
    case_path = Path(a.case) if a.case else (inp / "case.json")
    case = load_json(case_path, default={}) or {}
    brief_path = work / "case_brief.json"

    task_md = next((p for p in all_files if p.name == "task.md"), None)
    task_text = read_text_any(task_md) if task_md else ""

    # target DB: path hints first, then any sqlite file
    hinted = find_hint(case, ("target_db", "target_sqlite", "target", "database", "db",
                              "target_path", "sqlite", "target_database", "destination"),
                       all_files)
    db_paths = {p for p in all_files if p.suffix.lower() in DB_EXT}
    if hinted is not None and hinted.suffix.lower() in DB_EXT:
        db_paths.add(hinted)
    targets = []
    for p in sorted(db_paths):
        if p == case_path:
            continue
        di = db_info(p)
        di["sha256"] = sha256_file(p)
        di["bytes"] = p.stat().st_size
        di["role"] = "target" if (hinted is None or p == hinted) else "candidate"
        targets.append(di)

    sources = []
    for p in all_files:
        if p == case_path or p == task_md or p in db_paths or p.name.lower() in CATALOG_NAMES:
            continue
        kind = classify(p, set())
        sources.append({
            "source_id": "", "path": rel(p, inp), "kind": kind,
            "bytes": p.stat().st_size, "sha256": sha256_file(p),
            "name": p.name,
        })
    # stable IDs S1.. in path order
    for i, s in enumerate(sources, 1):
        s["source_id"] = f"S{i}"

    # hints about required operations / aliases / conflicts
    ops = []
    blob = json.dumps(case, ensure_ascii=False) + "\n" + task_text
    for kw in ("collect", "migrat", "identity", "identif", "alias", "dedup", "restor",
               "recover", "resume", "conflict", "backup", "rollback", "integrity",
               "audit", "attachment", "checkpoint", "transaction"):
        if re.search(kw, blob, re.I):
            ops.append(kw)
    hints = {}
    if isinstance(case, dict):
        for k in ("aliases", "identities", "conflicts", "required_operations",
                  "operations", "checks", "required_outputs", "notes", "mapping",
                  "field_mapping", "rules"):
            if k in case:
                hints[k] = case[k]

    brief = {
        "generated_at": now_iso(),
        "input_dir": str(inp),
        "case_path": str(case_path),
        "case_id": str(case.get("case_id") or case.get("id") or slugify(
            (case.get("title") if isinstance(case, dict) else "") or inp.name)),
        "case_keys": sorted(case.keys()) if isinstance(case, dict) else [],
        "output_contract": case.get("output_contract") if isinstance(case, dict) else None,
        "output_contract_keys": contract_keys(case),
        "required_outputs": (case.get("required_outputs") if isinstance(case, dict) else None),
        "task_md": str(task_md) if task_md else "",
        "task_md_excerpt": task_text[:4000],
        "sources": sources,
        "targets": targets,
        "target_hint": str(hinted) if hinted else "",
        "operations_detected": ops,
        "case_hints": hints,
        "case_raw": case,
    }
    save_json(brief_path, brief)

    print("CASE_ID:", brief["case_id"])
    print("CASE_KEYS:", ", ".join(brief["case_keys"]) or "(none)")
    print("OUTPUT_CONTRACT_KEYS:", ", ".join(brief["output_contract_keys"]) or "(none)")
    for t in targets:
        tab = "; ".join(f"{x['name']}({x['rows']})[" + ",".join(
            c["name"] for c in x["columns"]) + "]" for x in t["tables"])
        print(f"TARGET[{t['role']}]: {Path(t['path']).name} bytes={t['bytes']} tables: {tab or '(none)'}")
    for s in sources:
        print(f"SOURCE {s['source_id']}: {s['path']} kind={s['kind']} bytes={s['bytes']}")
    print("OPERATIONS_DETECTED:", ", ".join(ops) or "(none)")
    print("brief:", brief_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
