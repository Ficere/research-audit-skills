#!/usr/bin/env python3
"""Inventory the input: case.json keys, research question/proposal, records,
protocol, constraints, output_contract and source files."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from assesslib import DOC_EXT, TEXT_EXT, now_iso, read_json, read_text, sha256_file, write_json  # noqa: E402

KEY_HINTS = {
    "question": ["research_question", "researchquestion", "question", "topic", "problem_statement"],
    "proposal": ["proposal", "idea", "hypothesis", "proposed", "contribution", "novelty_claim", "claim"],
    "records": ["records", "literature", "corpus", "papers", "evidence_records", "sources"],
    "protocol": ["screening_protocol", "screening", "search_protocol", "protocol",
                 "inclusion", "exclusion", "eligibility"],
    "constraints": ["constraints", "feasibility", "resources", "budget", "prerequisites"],
    "conflicts": ["conflicts", "opposing", "contradict", "counter_evidence"],
    "contract": ["output_contract", "outputcontract", "deliverables"],
}


def find_key(obj, hints):
    """Return (path, value) for the first key containing a hint."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            lk = str(k).lower()
            if any(h in lk for h in hints):
                return str(k), v
        for k, v in obj.items():
            got = find_key(v, hints)
            if got is not None:
                return got
    elif isinstance(obj, list):
        for v in obj:
            got = find_key(v, hints)
            if got is not None:
                return got
    return None


def contract_fields(raw):
    if isinstance(raw, dict):
        return [str(k) for k in raw.keys()]
    if isinstance(raw, list):
        out = []
        for x in raw:
            if isinstance(x, str):
                out.append(x)
            elif isinstance(x, dict):
                n = x.get("field") or x.get("key") or x.get("name") or x.get("file")
                if n:
                    out.append(str(n))
        return out
    if isinstance(raw, str):
        return [t for t in re.split(r"[,\s]+", raw) if t]
    return []


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    root, work = Path(a.input), Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    files, errors = [], []
    if root.exists():
        for p in sorted(root.rglob("*")):
            if not p.is_file():
                continue
            rel = str(p.relative_to(root))
            try:
                files.append({"path": rel, "ext": p.suffix.lower(), "bytes": p.stat().st_size,
                              "sha256": sha256_file(p),
                              "readable": True})
            except OSError as e:
                errors.append(f"{rel}: {e}")
                files.append({"path": rel, "ext": p.suffix.lower(), "bytes": None,
                              "sha256": None, "readable": False})
    else:
        errors.append(f"input directory missing: {root}")

    case = read_json(root / "case.json", {}) or {}
    case_id = case.get("case_id") or case.get("id") or case.get("caseId")
    found = {}
    for k, hints in KEY_HINTS.items():
        got = find_key(case, hints) if isinstance(case, dict) else None
        if got:
            found[k] = {"key": got[0]}
    records = None
    for k in ("records", "literature_records", "literature", "corpus", "papers"):
        if isinstance(case, dict) and isinstance(case.get(k), list):
            records = case[k]
            break
    contract = None
    if isinstance(case, dict):
        for k in ("output_contract", "outputContract", "deliverables"):
            if k in case:
                contract = case[k]
                break
    if contract is None:
        got = find_key(case, KEY_HINTS["contract"]) if isinstance(case, dict) else None
        contract = got[1] if got else None

    task_text = read_text(root / "task.md")
    task_hits = []
    for pat in (r"[^\n]{0,60}(?:inclusion|exclusion|screening|search protocol|纳入|排除|筛选)[^\n]{0,100}",
                r"[^\n]{0,60}(?:novelty|first to|no prior|创新性|首创|尚无人)[^\n]{0,100}",
                r"[^\n]{0,60}(?:feasib|constraint|budget|compute|personnel|可行|约束|算力)[^\n]{0,100}"):
        for m in re.finditer(pat, task_text, re.I):
            task_hits.append(m.group(0).strip())
    manifest = {
        "generated_at": now_iso(), "input_root": str(root), "case_id": case_id,
        "files": files,
        "counts": {"total": len(files),
                   "text": sum(1 for f in files if f["ext"] in TEXT_EXT),
                   "document": sum(1 for f in files if f["ext"] in DOC_EXT),
                   "other": sum(1 for f in files if f["ext"] not in TEXT_EXT and f["ext"] not in DOC_EXT)},
        "case_keys": sorted(case.keys()) if isinstance(case, dict) else [],
        "found_sections": found,
        "records_count": len(records) if isinstance(records, list) else 0,
        "record_titles": [str(r.get("title") or r.get("name") or r.get("id") or "")[:100]
                          for r in (records or []) if isinstance(r, dict)][:30],
        "output_contract_fields": contract_fields(contract),
        "output_contract_raw": contract,
        "task_md_present": bool(task_text),
        "task_hits": task_hits[:30],
        "errors": errors,
    }
    write_json(work / "input_manifest.json", manifest)
    print("DISCOVER " + json.dumps({
        "case_id": case_id, "counts": manifest["counts"], "case_keys": manifest["case_keys"],
        "found_sections": found, "records_count": manifest["records_count"],
        "output_contract": manifest["output_contract_fields"],
        "task_hits": len(task_hits), "errors": errors,
    }, ensure_ascii=False))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
