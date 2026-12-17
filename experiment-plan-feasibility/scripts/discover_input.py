#!/usr/bin/env python3
"""Discover the runtime inputs: case_id, output_contract, task.md, materials.

Writes <work>/input_manifest.json and prints a compact summary the agent can
read without dumping the whole case.json.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditlib import read_json, read_text, write_json  # noqa: E402

DOC_EXT = {".pdf", ".docx", ".doc", ".html", ".htm", ".xml"}
TEXT_EXT = {".txt", ".md", ".markdown", ".rst", ".tex", ".csv", ".tsv", ".json"}
META_NAMES = {"case.json", "task.md", "readme.md", "config.json", "manifest.json"}

CONTRACT_FIELD_HINTS = [
    ("calculat", "calculations"), ("budget", "calculations"), ("timeline", "calculations"),
    ("experimental_plan", "plan"), ("experiment_plan", "plan"), ("plan", "plan"),
    ("risk", "risks"), ("confirm", "risks"), ("feasib", "review_report"),
    ("finding", "findings"), ("issue", "findings"), ("problem", "findings"),
    ("review", "review_report"), ("report", "review_report"),
    ("evidence", "evidence"), ("source", "evidence"),
    ("checklist", "checklist"), ("coverage", "checklist"), ("matrix", "checklist"),
    ("claim", "claims"), ("result", "result"),
    ("log", "audit_log"), ("summary", "review_report"),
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
    """Return {field_name: spec} from dict/str/list shapes."""
    out = {}
    if isinstance(raw, dict):
        for k, v in raw.items():
            if isinstance(v, (str, dict, list)):
                out[str(k)] = v
            else:
                out[str(k)] = str(v)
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
    if m:
        fname = m.group(1)
        ext = fname.rsplit(".", 1)[-1].lower()
        if hint is None:
            hint = "review_report" if ext in ("md", "txt") else "findings" if ext == "json" else "review_report"
        return hint, fname
    default_names = {
        "findings": "findings.json",
        "review_report": "feasibility_report.md",
        "evidence": "evidence.json",
        "checklist": "checklist.json",
        "claims": "claims.json",
        "plan": "plan.json",
        "risks": "risks.json",
        "calculations": "calculations.json",
        "result": "result.json",
        "audit_log": "audit_log.md",
    }
    return hint or "review_report", default_names.get(hint or "review_report", f"output_{len(field)}.md")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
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

    contract_raw = find_key(case_obj, ["output_contract", "outputs", "output_files", "required_outputs", "deliverables"], default=None)
    contract = normalise_contract(contract_raw)
    mapped = {}
    for field, spec in contract.items():
        kind, fname = contract_target(field, spec)
        mapped[field] = {"kind": kind, "filename": fname, "spec": spec}

    material_files = []
    meta_files = []
    all_files = []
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
            elif ext in DOC_EXT:
                material_files.append(str(p))
            elif ext in TEXT_EXT and ext != ".json":
                material_files.append(str(p))
            elif ext == ".json":
                meta_files.append(rel)
    elif inp.is_file():
        all_files = [inp.name]
        material_files = [str(inp)]

    # task.md highlights (output / status requirements often live there)
    task_notes = []
    for pat in [r"(?im)^.*output_contract.*$", r"(?im)^.*result\.json.*$",
                r"(?im)^.*/app/output.*$", r"(?im)^.*(?:status|待复核|不确定).*$"]:
        for m in re.finditer(pat, task_text):
            line = m.group(0).strip()
            if 10 < len(line) < 300 and line not in task_notes:
                task_notes.append(line)
            if len(task_notes) >= 12:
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
        print("OUTPUT_CONTRACT: (none found in case.json; will use defaults review_report.md/findings.json/evidence.json/checklist.json)")
    if task_notes:
        print("TASK_NOTES:")
        for line in task_notes[:10]:
            print("  *", line[:240])
    print("WROTE:", work / "input_manifest.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
