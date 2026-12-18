#!/usr/bin/env python3
"""Inventory /input for latest-literature tracking and surface likely structures.

Prints case_id, output_contract fields/status enum, task instruction, top-level
case keys, and recursively summarizes keys that look like subscriptions, windows,
records, previous snapshots and alerts. Writes <work>/inventory.json.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from normlib import jdump, sha256_file

KEY_HINTS = ("subscription", "query", "window", "snapshot", "previous", "prev", "baseline",
             "records", "candidates", "items", "results", "papers", "works", "entries",
             "alerts", "digest", "notifications", "sources", "source_status", "failures",
             "errors", "policy", "output_contract", "task_instruction")


def summarize(obj, depth=0, max_depth=3, path=""):
    out = []
    if depth > max_depth:
        return out
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{path}.{k}" if path else k
            if isinstance(v, dict):
                out.append(f"{p}: dict keys={list(v.keys())[:12]}")
                out += summarize(v, depth + 1, max_depth, p)
            elif isinstance(v, list):
                first = v[0] if v else None
                fdesc = ""
                if isinstance(first, dict):
                    fdesc = f" first_keys={list(first.keys())[:10]}"
                out.append(f"{p}: list len={len(v)}{fdesc}")
                if v and isinstance(first, dict):
                    out += summarize(first, depth + 1, max_depth, p + "[0]")
            elif isinstance(v, str):
                s = v.replace("\n", " ")
                if len(s) > 160:
                    s = s[:160] + "…"
                if any(h in k.lower() for h in KEY_HINTS) or depth == 0:
                    out.append(f"{p}: str={s!r}")
            elif isinstance(v, (int, float, bool)) or v is None:
                if any(h in k.lower() for h in KEY_HINTS) or depth == 0:
                    out.append(f"{p}: {v!r}")
    elif isinstance(obj, list):
        out.append(f"{path}: list len={len(obj)}")
    return out


def walk_files(root: Path, max_depth=6):
    out = []
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(root)
        if len(rel.parts) > max_depth + 1 or any(x.startswith(".") for x in rel.parts) or "__pycache__" in rel.parts:
            continue
        out.append(p)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    inp, work = Path(a.input), Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    files = walk_files(inp)
    inv = {"input_dir": str(inp), "files": [], "case_json": None, "task_md": None}
    case = None
    for p in files:
        rel = p.relative_to(inp).as_posix()
        inv["files"].append({"path": rel, "bytes": p.stat().st_size, "sha256": sha256_file(p),
                             "suffix": p.suffix.lower()})
        if rel == "case.json":
            case = json.loads(p.read_text(encoding="utf-8"))
        if rel == "task.md":
            inv["task_md"] = {"chars": len(p.read_text(encoding="utf-8", errors="replace"))}
    inv["case_json"] = case
    if isinstance(case, dict):
        contract = case.get("output_contract") or {}
        inv["case_id"] = case.get("case_id")
        inv["contract_fields"] = list(contract.keys()) if isinstance(contract, dict) else []
        inv["contract_status_enum"] = []
        if isinstance(contract, dict) and isinstance(contract.get("status"), str) and "|" in contract["status"]:
            inv["contract_status_enum"] = [s.strip() for s in contract["status"].split("|") if s.strip()]
        inv["case_keys"] = list(case.keys())
        inv["task_instruction"] = case.get("task_instruction") or case.get("task") or ""
        inv["summary"] = summarize(case)
    jdump(work / "inventory.json", inv)
    print("CASE_ID", inv.get("case_id"))
    print("CASE_KEYS", ", ".join(inv.get("case_keys", [])))
    print("CONTRACT_FIELDS", ", ".join(inv.get("contract_fields", [])))
    if inv.get("contract_status_enum"):
        print("STATUS_ENUM", "|".join(inv["contract_status_enum"]))
    if inv.get("task_instruction"):
        print("INSTRUCTION", str(inv["task_instruction"])[:800])
    print("FILES", len(inv["files"]))
    for f in inv["files"]:
        print(f"  {f['bytes']:>9d} {f['path']}")
    print("STRUCTURE:")
    for line in inv.get("summary", []):
        print("  " + line)
    print("WROTE", work / "inventory.json")


if __name__ == "__main__":
    main()
