#!/usr/bin/env python3
"""Walk the runtime input, identify case.json/task.md/materials/candidates/data,
and surface output_contract plus declared tolerances and metrics hints."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from reprolib import (CODE_EXT, DATA_EXT, DOC_EXT, TEXT_EXT, now_iso, read_json,  # noqa: E402
                      read_text, sha256_file, write_json)

META = {"case.json", "task.md", "config.json", "manifest.json", "readme.md"}


def kind_of(ext: str) -> str:
    if ext in CODE_EXT:
        return "code"
    if ext in DATA_EXT:
        return "data"
    if ext in DOC_EXT:
        return "document"
    if ext in TEXT_EXT:
        return "text"
    return "other"


def first_existing(root: Path, names) -> str | None:
    for n in names:
        for p in root.rglob(n):
            return str(p.relative_to(root))
    return None


def find_any_key(obj, key_hints):
    """Recursively find first value whose key contains any hint (case-insensitive)."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            lk = str(k).lower()
            if any(h in lk for h in key_hints):
                return v
        for v in obj.values():
            got = find_any_key(v, key_hints)
            if got is not None:
                return got
    elif isinstance(obj, list):
        for v in obj:
            got = find_any_key(v, key_hints)
            if got is not None:
                return got
    return None


def contract_fields(raw):
    out = []
    if isinstance(raw, dict):
        out = [str(k) for k in raw.keys()]
    elif isinstance(raw, list):
        for item in raw:
            if isinstance(item, str):
                out.append(item)
            elif isinstance(item, dict):
                n = item.get("field") or item.get("key") or item.get("name") or item.get("file")
                if n:
                    out.append(str(n))
    elif isinstance(raw, str):
        out = [t for t in re.split(r"[,\s]+", raw) if t]
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    root = Path(a.input)
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)

    files, errors = [], []
    if not root.exists():
        errors.append(f"input directory missing: {root}")
    else:
        for p in sorted(root.rglob("*")):
            if not p.is_file():
                continue
            rel = str(p.relative_to(root))
            try:
                st = p.stat()
                sha = sha256_file(p)
            except OSError as e:
                errors.append(f"{rel}: {e}")
                continue
            files.append({
                "path": rel, "ext": p.suffix.lower(), "bytes": st.st_size,
                "sha256": sha, "kind": kind_of(p.suffix.lower()),
                "readable": os.access(p, os.R_OK),
            })

    case_path = root / "case.json"
    case = read_json(case_path, {}) or {}
    case_id = case.get("case_id") or case.get("id") or case.get("caseId") or first_existing(root, ["case.json"])
    contract = None
    for k in ("output_contract", "outputContract", "outputs_contract", "deliverables"):
        if isinstance(case, dict) and k in case:
            contract = case[k]
            break
    if contract is None:
        contract = find_any_key(case, ["output_contract", "outputcontract"])
    contract_names = contract_fields(contract)

    declared_tol = find_any_key(case, ["tolerance", "tolerances"])
    declared_metrics = find_any_key(case, ["paper_metric", "reported_metric", "declared_metric",
                                            "claimed_metric", "target_metric", "expected_metric"])

    task_md = root / "task.md"
    task_text = read_text(task_md)
    tol_hits = []
    for m in re.finditer(r"[^\n]{0,80}(?:tolerance|tolerances|容差|within\s*±|±\s*\d)[^\n]{0,120}",
                         task_text, re.I):
        tol_hits.append(m.group(0).strip())
    tol_hits = tol_hits[:20]

    manifest = {
        "generated_at": now_iso(),
        "input_root": str(root),
        "case_id": case_id,
        "files": files,
        "counts": {
            "total": len(files),
            "code": sum(1 for f in files if f["kind"] == "code"),
            "data": sum(1 for f in files if f["kind"] == "data"),
            "document": sum(1 for f in files if f["kind"] == "document"),
            "text": sum(1 for f in files if f["kind"] == "text"),
            "other": sum(1 for f in files if f["kind"] == "other"),
        },
        "task_md_present": task_md.exists(),
        "case_json_present": case_path.exists(),
        "case_keys": sorted(case.keys()) if isinstance(case, dict) else [],
        "output_contract_fields": contract_names,
        "output_contract_raw": contract,
        "declared_tolerances": declared_tol,
        "declared_metrics_hint": declared_metrics,
        "task_tolerance_hits": tol_hits,
        "candidates": [f["path"] for f in files if f["kind"] == "code"],
        "data_files": [f["path"] for f in files if f["kind"] == "data"],
        "document_files": [f["path"] for f in files if f["kind"] == "document"],
        "errors": errors,
    }
    write_json(work / "input_manifest.json", manifest)
    print("DISCOVER " + json.dumps({
        "case_id": case_id,
        "counts": manifest["counts"],
        "candidates": manifest["candidates"],
        "data_files": manifest["data_files"][:20],
        "documents": manifest["document_files"],
        "output_contract": contract_names,
        "declared_tolerances": bool(declared_tol),
        "declared_metrics": bool(declared_metrics),
        "task_tolerance_hits": len(tol_hits),
        "errors": errors,
    }, ensure_ascii=False))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
