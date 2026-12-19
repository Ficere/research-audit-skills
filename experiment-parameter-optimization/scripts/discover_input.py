#!/usr/bin/env python3
"""Discover runtime inputs: case_id, output_contract, task.md, materials.

Writes <work>/input_manifest.json with contract field -> {kind, filename, spec}
so the assembler can materialise every required output file.

Usage: python3 discover_input.py --input /input --work /app/work
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditlib import read_json, read_text, write_json  # noqa: E402

DOC_EXT = {".pdf", ".docx", ".doc", ".html", ".htm", ".xml", ".pptx", ".xlsx"}
TEXT_EXT = {".txt", ".md", ".markdown", ".rst", ".tex", ".csv", ".tsv", ".json"}
META_NAMES = {"case.json", "task.md", "readme.md", "config.json", "manifest.json", "resources.yaml"}

CONTRACT_FIELD_HINTS = [
    ("calculat", "calculations"), ("arithmetic", "calculations"),
    ("parameter_plan", "parameter_plan"), ("param_plan", "parameter_plan"),
    ("parameter", "parameter_plan"), ("design", "parameter_plan"),
    ("feasible_domain", "feasible_domain"), ("domain", "feasible_domain"),
    ("space", "feasible_domain"), ("constraint", "feasible_domain"),
    ("response_metric", "response_metrics"), ("response", "response_metrics"),
    ("metric", "response_metrics"), ("outcome", "response_metrics"),
    ("search", "search_strategy"), ("strategy", "search_strategy"), ("optimis", "search_strategy"),
    ("optimiz", "search_strategy"), ("acquisition", "search_strategy"),
    ("cost", "cost_analysis"), ("budget", "cost_analysis"), ("econom", "cost_analysis"),
    ("rank", "candidate_ranking"), ("compar", "candidate_ranking"), ("candidate", "candidate_ranking"),
    ("risk", "risks"), ("confirm", "risks"), ("exception", "risks"), ("contingenc", "risks"),
    ("finding", "findings"), ("issue", "findings"), ("problem", "findings"), ("risk", "findings"),
    ("report", "report"), ("summary", "report"), ("review", "report"), ("narrative", "report"),
    ("evidence", "evidence"), ("source", "evidence"), ("trace", "evidence"),
    ("validation", "validation_results"), ("check", "validation_results"),
    ("plan", "parameter_plan"), ("result", "result"),
]


def find_key(obj, names, default=None):
    """Recursively look for the first dict key matching any name."""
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
    return default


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
    """Heuristic mapping contract field -> (kind, filename)."""
    s = f"{field} {json.dumps(spec, ensure_ascii=False) if not isinstance(spec, str) else spec}".lower()
    m = re.search(r"([A-Za-z0-9_\-]+\.(?:md|json|txt|csv|jsonl))", s)
    hint = None
    low = field.lower()
    for kw, kind in CONTRACT_FIELD_HINTS:
        if kw in low:
            hint = kind
            break
    if hint is None:
        for kw, kind in CONTRACT_FIELD_HINTS:
            if kw in s:
                hint = kind
                break
    if hint == "report" and m and m.group(1).endswith(".json"):
        hint = "findings"
    if m:
        fname = m.group(1)
        ext = fname.rsplit(".", 1)[-1].lower()
        if hint is None:
            hint = "report" if ext in ("md", "txt") else "findings" if ext == "json" else "report"
        return hint, fname
    default_names = {
        "calculations": "calculations.json",
        "parameter_plan": "parameter_plan.json",
        "feasible_domain": "feasible_domain.json",
        "response_metrics": "response_metrics.json",
        "search_strategy": "search_strategy.json",
        "cost_analysis": "cost_analysis.json",
        "candidate_ranking": "candidate_ranking.json",
        "risks": "risks.json",
        "findings": "findings.json",
        "report": "report.md",
        "evidence": "evidence.json",
        "validation_results": "validation_results.json",
        "checklist": "checklist.json",
        "result": "result.json",
    }
    return hint or "report", default_names.get(hint or "report", f"output_{len(field)}.md")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args(argv)
    inp = Path(args.input)
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)

    case_path = inp / "case.json" if inp.is_dir() else inp
    case_obj = read_json(case_path, {}) or {}
    task_path = inp / "task.md" if inp.is_dir() else inp.with_name("task.md")
    task_text = read_text(task_path) if task_path.exists() else ""

    case_id = find_key(case_obj, ["case_id", "caseId", "id", "case_name"])
    if not case_id and inp.is_dir():
        case_id = inp.name
    if isinstance(case_id, (dict, list)):
        case_id = json.dumps(case_id, ensure_ascii=False)[:100]
    case_id = str(case_id or "unknown-case")

    contract_raw = find_key(
        case_obj,
        ["output_contract", "outputs", "output_files", "required_outputs", "deliverables"],
        default=None,
    )
    contract = normalise_contract(contract_raw)
    mapped = {}
    for field, spec in contract.items():
        kind, fname = contract_target(field, spec)
        mapped[field] = {"kind": kind, "filename": fname, "spec": spec}

    material_files, meta_files, all_files = [], [], []
    if inp.is_dir():
        for p in sorted(inp.rglob("*")):
            if not p.is_file():
                continue
            rel = str(p.relative_to(inp))
            all_files.append(rel)
            low = p.name.lower()
            ext = p.suffix.lower()
            if low in META_NAMES:
                meta_files.append(rel)
            elif ext in DOC_EXT or (ext in TEXT_EXT and ext != ".json"):
                material_files.append(str(p))
            elif ext == ".json":
                meta_files.append(rel)
    elif inp.is_file():
        all_files = [inp.name]
        material_files = [str(inp)]

    task_notes = []
    for pat in [r"(?im)^.*output_contract.*$", r"(?im)^.*result\.json.*$", r"(?im)^.*/app/output.*$",
                r"(?im)^.*(?:status|待复核|不确定).*$", r"(?im)^.*(?:parameter|参数).*$"]:
        for m in re.finditer(pat, task_text):
            line = m.group(0).strip()
            if 10 < len(line) < 300 and line not in task_notes:
                task_notes.append(line)
            if len(task_notes) >= 14:
                break

    manifest = {
        "input_dir": str(inp),
        "case_json": str(case_path) if case_path.exists() else None,
        "case_id": case_id,
        "task_md": str(task_path) if task_path.exists() else None,
        "task_chars": len(task_text),
        "task_notes": task_notes,
        "output_contract_raw": contract_raw if isinstance(contract_raw, (dict, list, str)) else None,
        "output_contract": mapped,
        "material_files": material_files,
        "meta_files": meta_files,
        "all_files": all_files[:200],
        "case_keys": sorted(case_obj.keys()) if isinstance(case_obj, dict) else [],
    }
    write_json(work / "input_manifest.json", manifest)

    print("CASE_ID:", case_id)
    print("ALL_FILES:", all_files[:60])
    print("MATERIAL_FILES:", material_files)
    if mapped:
        print("OUTPUT_CONTRACT:")
        for field, info in mapped.items():
            spec_txt = json.dumps(info["spec"], ensure_ascii=False) if not isinstance(info["spec"], str) else info["spec"]
            print(f"  - {field} -> {info['filename']}  [{info['kind']}]  spec={spec_txt[:200]}")
    else:
        print("OUTPUT_CONTRACT: none (use the standard output files)")
    print("CASE_KEYS:", manifest["case_keys"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
