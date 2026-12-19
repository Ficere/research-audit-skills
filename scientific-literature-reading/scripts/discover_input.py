#!/usr/bin/env python3
"""Discover reading-task inputs: case_id, output_contract -> artifact mapping, task.md,
material inventory, and any question list declared in case.json.

Writes <work>/input_manifest.json.
"""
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
    (("translat",), "translations", "translations.json"),
    (("extract", "field", "structur", "table"), "extractions", "extractions.json"),
    (("evidence", "citation", "quote", "source", "locator", "page", "location"), "evidence", "evidence.json"),
    (("uncertain", "missing", "limitation", "conflict", "caveat"), "uncertainties", "uncertainties.json"),
    (("plan", "question", "subquestion", "task"), "reading_plan", "reading_plan.json"),
    (("answer", "response", "qa", "result", "main", "output"), "reading_report", "reading_report.md"),
    (("report", "summary", "findings"), "reading_report", "reading_report.md"),
]
DEFAULTS = {"evidence": "evidence.json", "uncertainties": "uncertainties.json", "reading_plan": "reading_plan.json",
            "reading_report": "reading_report.md", "translations": "translations.json", "extractions": "extractions.json",
            "answers": "answers.json", "result": "result.json"}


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
        m = re.search(r"([A-Za-z0-9_\-]+\.(?:md|json|txt|csv))", s)
        return "result", (m.group(1) if m else "result.json")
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
    fname = m.group(1) if m else DEFAULTS.get(hint or "reading_report", "reading_report.md")
    if fname == "result.json":
        hint = "result"
    return hint or "reading_report", fname


def extract_questions(case):
    """Find a list of questions/tasks in case.json."""
    out = []
    for key in ("questions", "subquestions", "question_list", "queries", "tasks", "prompts", "question"):
        v = case.get(key) if isinstance(case, dict) else None
        if isinstance(v, str) and len(v) > 3:
            out.append({"question_id": "Q1", "text": v, "origin": f"case.json#{key}"})
        elif isinstance(v, list):
            for i, item in enumerate(v, 1):
                if isinstance(item, str) and item.strip():
                    out.append({"question_id": f"Q{i}", "text": item.strip(), "origin": f"case.json#{key}[{i-1}]"})
                elif isinstance(item, dict):
                    text = item.get("question") or item.get("text") or item.get("prompt") or item.get("task") or item.get("query")
                    qid = item.get("id") or item.get("question_id") or f"Q{i}"
                    if text:
                        out.append({"question_id": str(qid), "text": str(text).strip(),
                                    "origin": f"case.json#{key}[{i-1}]",
                                    "type": item.get("type") or item.get("task_type")})
    if not out:
        v = find_key(case, ["questions", "subquestions"])
        if isinstance(v, list):
            for i, item in enumerate(v, 1):
                if isinstance(item, str):
                    out.append({"question_id": f"Q{i}", "text": item, "origin": "case.json#(nested)"})
    return out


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
    questions = extract_questions(case)
    write_json(work / "questions.json", questions)

    manifest = {
        "case_id": str(case_id),
        "case_path": str(case_path),
        "case_exists": case_path.exists(),
        "case_keys": sorted(case.keys()) if isinstance(case, dict) else [],
        "output_contract_raw": contract_raw if isinstance(contract_raw, (dict, list, str)) else None,
        "output_contract": mapped,
        "task_md_present": task_md.exists(),
        "task_md_excerpt": task_txt[:5000],
        "materials": materials,
        "n_materials": len(materials),
        "questions_from_case": questions,
    }
    write_json(work / "input_manifest.json", manifest)

    print(f"CASE_ID: {manifest['case_id']}")
    print(f"CASE_KEYS: {', '.join(manifest['case_keys'][:40])}")
    print("OUTPUT_CONTRACT:")
    for field, info in mapped.items():
        print(f"  {field} -> kind={info['kind']} file={info['filename']}")
    print(f"MATERIALS: {len(materials)}")
    for m in materials[:40]:
        print(f"  {m['path']} ({m['bytes']} bytes)")
    if questions:
        print(f"QUESTIONS_FROM_CASE: {len(questions)}")
        for q in questions[:12]:
            print(f"  {q['question_id']}: {re.sub(chr(10), ' ', q['text'])[:160]}")
    else:
        print("QUESTIONS_FROM_CASE: (none declared in case.json; read /input/task.md and materials for the task)")
    if task_txt:
        print("TASK_MD_EXCERPT: " + re.sub(r"\s+", " ", task_txt[:800]))


if __name__ == "__main__":
    main()
