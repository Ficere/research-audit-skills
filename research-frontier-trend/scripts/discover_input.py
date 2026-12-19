#!/usr/bin/env python3
"""Discover runtime inputs: case_id, output_contract -> artifact mapping, task.md,
and the material inventory. Writes <work>/input_manifest.json."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import find_key, iter_input_files, read_json, read_text, write_json  # noqa: E402

CONTRACT_HINTS = [
    (("year", "count", "trend", "growth", "timeseries", "time_series", "statistic"), "year_counts", "year_counts.json"),
    (("topic", "theme", "evolution", "term"), "topic_evolution", "topic_evolution.json"),
    (("represent", "pioneer", "landmark", "classic", "key_work", "keywork"), "representative_works", "representative_works.json"),
    (("gap", "blank", "open", "frontier", "white", "question"), "gaps", "gaps.json"),
    (("evidence", "matrix", "source", "locator", "provenance", "row"), "evidence_matrix", "evidence_matrix.csv"),
    (("claim", "finding", "conclusion", "summary", "answer", "report"), "trend_report", "trend_report.md"),
    (("uncertain", "limitation", "conflict", "caveat"), "uncertainties", "uncertainties.json"),
    (("period", "stage", "window", "slice"), "year_counts", "year_counts.json"),
]

DEFAULTS = {
    "year_counts": "year_counts.json",
    "topic_evolution": "topic_evolution.json",
    "representative_works": "representative_works.json",
    "gaps": "gaps.json",
    "evidence_matrix": "evidence_matrix.csv",
    "trend_report": "trend_report.md",
    "uncertainties": "uncertainties.json",
    "result": "result.json",
}


def normalise_contract(raw):
    out = {}
    if isinstance(raw, dict):
        for k, v in raw.items():
            out[str(k)] = v if isinstance(v, (str, dict, list)) else str(v)
    elif isinstance(raw, list):
        for item in raw:
            if isinstance(item, str):
                out[item] = item
            elif isinstance(item, dict):
                name = item.get("field") or item.get("key") or item.get("name") or item.get("file")
                if name:
                    out[str(name)] = item
    elif isinstance(raw, str):
        for tok in re.split(r"[,\s]+", raw):
            if tok:
                out[tok] = tok
    return out


def contract_target(field, spec):
    s = f"{field} {json.dumps(spec, ensure_ascii=False) if not isinstance(spec, str) else spec}"
    low = field.lower()
    if low in ("case_id", "status", "run_status", "result", "result_json", "final_result", "main_result"):
        fname = re.search(r"([A-Za-z0-9_\-]+\.(?:md|json|txt|csv))", s)
        return "result", (fname.group(1) if fname else "result.json")
    hint = None
    for kws, kind, _ in CONTRACT_HINTS:
        if any(k in low for k in kws):
            hint = kind
            break
    if hint is None:
        for kws, kind, _ in CONTRACT_HINTS:
            if any(k in s.lower() for k in kws):
                hint = kind
                break
    m = re.search(r"([A-Za-z0-9_\-]+\.(?:md|json|txt|csv|jsonl))", s)
    fname = m.group(1) if m else DEFAULTS.get(hint or "trend_report", "trend_report.md")
    kind = hint or ("trend_report" if fname.endswith((".md", ".txt")) else "trend_report")
    if fname == "result.json":
        kind = "result"
    return kind, fname


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    inp, work = Path(a.input), Path(a.work)
    work.mkdir(parents=True, exist_ok=True)

    case_path = inp / "case.json"
    case = read_json(case_path, {}) or {}
    if not isinstance(case, dict):
        case = {"_raw": case}

    case_id = case.get("case_id") or case.get("id") or case.get("task_id") or "unknown"
    contract_raw = None
    for key in ("output_contract", "outputs", "output_files", "required_outputs", "deliverables"):
        if key in case:
            contract_raw = case[key]
            break
    if contract_raw is None:
        contract_raw = find_key(case, ["output_contract", "outputs", "required_outputs"])
    contract = normalise_contract(contract_raw)
    mapped = {}
    for field, spec in contract.items():
        kind, fname = contract_target(field, spec)
        mapped[field] = {"kind": kind, "filename": fname}
    if "result" not in mapped:
        mapped["result"] = {"kind": "result", "filename": "result.json"}

    task_md = inp / "task.md"
    task_txt = read_text(task_md) if task_md.exists() else ""
    materials = []
    for p, rel in iter_input_files(inp):
        materials.append({"path": rel, "bytes": p.stat().st_size, "ext": p.suffix.lower()})

    manifest = {
        "case_id": str(case_id),
        "case_path": str(case_path),
        "case_exists": case_path.exists(),
        "case_keys": sorted(case.keys()) if isinstance(case, dict) else [],
        "output_contract_raw": contract_raw if isinstance(contract_raw, (dict, list, str)) else None,
        "output_contract": mapped,
        "task_md_present": task_md.exists(),
        "task_md_chars": len(task_txt),
        "task_md_excerpt": task_txt[:3000],
        "materials": materials,
        "n_materials": len(materials),
        "files_without_case": sorted(p.name for p in inp.glob("*")) if inp.exists() else [],
    }
    write_json(work / "input_manifest.json", manifest)

    print(f"CASE_ID: {manifest['case_id']}")
    print(f"CASE_KEYS: {', '.join(manifest['case_keys'][:40])}")
    print("OUTPUT_CONTRACT:")
    for field, info in mapped.items():
        print(f"  {field} -> kind={info['kind']} file={info['filename']}")
    if not contract:
        print("OUTPUT_CONTRACT: (none found; defaults year_counts/topic_evolution/representative_works/gaps/evidence_matrix/trend_report/result.json)")
    print(f"MATERIALS: {len(materials)}")
    for m in materials[:40]:
        print(f"  {m['path']} ({m['bytes']} bytes)")
    print(f"TASK_MD: present={task_md.exists()} chars={len(task_txt)}")
    if task_txt:
        print("TASK_MD_EXCERPT: " + re.sub(r"\s+", " ", task_txt[:600]))


if __name__ == "__main__":
    main()
