#!/usr/bin/env python3
"""Inventory /input: case.json contract, task.md, material files.
Writes <work>/inventory.json and prints a compact summary for the agent."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from srclib import file_kind, jdump, sha256_file, walk_files


def collect_requirement_strings(obj, out, path=""):
    """Find organizer-supplied scope hints (required files/table ids/facets)."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{path}.{k}" if path else k
            kl = k.lower()
            if isinstance(v, str) and ("task" in kl or "source_fidelity" in kl or "completion" in kl
                                       or "unprovided" in kl or "instruction" in kl):
                out.append({"path": p, "text": v})
            elif isinstance(v, list) and ("required" in kl or "scope" in kl or "facet" in kl
                                          or "checklist" in kl or "target" in kl):
                out.append({"path": p, "items": v})
            else:
                collect_requirement_strings(v, out, p)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            collect_requirement_strings(v, out, f"{path}[{i}]")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    inp, work = Path(a.input), Path(a.work)
    work.mkdir(parents=True, exist_ok=True)

    inventory = {"input_dir": str(inp), "files": [], "case_json": None, "task_md": None}
    case = None
    for p in walk_files(inp):
        rel = p.relative_to(inp).as_posix()
        rec = {"path": rel, "abs": str(p), "bytes": p.stat().st_size,
               "kind": file_kind(p), "sha256": sha256_file(p)}
        inventory["files"].append(rec)
        if rel == "case.json":
            case = json.loads(p.read_text(encoding="utf-8"))
        if rel == "task.md":
            inventory["task_md"] = {"chars": len(p.read_text(encoding="utf-8", errors="replace"))}

    if case is None:
        print("CASE_JSON missing (ok if the task has no case.json)")
    else:
        inventory["case_json"] = case
        contract = case.get("output_contract") or {}
        inventory["case_id"] = case.get("case_id")
        inventory["contract_fields"] = list(contract.keys()) if isinstance(contract, dict) else []
        inventory["contract_status_enum"] = []
        if isinstance(contract, dict) and isinstance(contract.get("status"), str) \
                and "|" in contract["status"]:
            inventory["contract_status_enum"] = [s.strip() for s in contract["status"].split("|") if s.strip()]
        inventory["case_keys"] = list(case.keys())
        reqs = []
        collect_requirement_strings(case, reqs)
        inventory["scope_hints"] = reqs
        print("CASE_ID", inventory.get("case_id"))
        print("CASE_KEYS", ", ".join(inventory["case_keys"]))
        print("CONTRACT_FIELDS", ", ".join(inventory["contract_fields"]))
        if inventory["contract_status_enum"]:
            print("STATUS_ENUM", "|".join(inventory["contract_status_enum"]))
        task = case.get("task_instruction") or case.get("task") or ""
        if task:
            print("INSTRUCTION", str(task)[:600])

    jdump(work / "inventory.json", inventory)
    print("FILES", len(inventory["files"]))
    for f in inventory["files"]:
        print(f"  {f['kind']:8s} {f['bytes']:>9d} {f['path']}")
    print("TASK_MD", inventory["task_md"])
    print("WROTE", work / "inventory.json")


if __name__ == "__main__":
    main()
