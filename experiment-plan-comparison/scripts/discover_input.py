#!/usr/bin/env python3
"""Step 0: scan /input and write an input map for the plan-comparison skill.

Usage: python3 discover_input.py --input /input --work /app/work

Detects: case_id, research objective, candidate-plan lists, comparison contracts
(budget, deadline, resources, prices, parameter domains, required validation),
output_contract, and material files. Does not decide anything; it only maps.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from clib import find_key, load_json, now_iso, save_json, sha256_text, _s

PLAN_LIST_KEYS = ("candidate_plans", "candidate_versions", "experimental_plans", "plans", "options", "alternatives", "candidates", "designs")
CONTRACT_KEYS = ("budget", "deadline", "timeline", "resources", "resource_contracts", "price_contracts", "prices",
                 "price_list", "parameter_domains", "required_validation", "validations", "allowed_parameters",
                 "equipment", "equipment_contract", "booking_contract", "cost_contract", "weights", "priorities",
                 "evaluation_criteria", "metrics", "criteria", "constraints", "risk_policy")


def looks_like_plan_list(lst):
    if not isinstance(lst, list) or not lst:
        return False
    dicts = [x for x in lst if isinstance(x, dict)]
    if len(dicts) < max(1, int(0.6 * len(lst))):
        return False
    planish = 0
    for d in dicts:
        keys = {str(k).lower() for k in d}
        if keys & {"plan_id", "plan", "version", "steps", "procedure", "protocol", "parameters", "cost", "budget", "costs", "resources", "name", "id"}:
            planish += 1
    return planish >= max(1, int(0.5 * len(dicts)))


def collect_plan_lists(obj, path="case.json", out=None):
    out = [] if out is None else out
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{path}.{k}" if path else str(k)
            if str(k).lower() in PLAN_LIST_KEYS and isinstance(v, list) and looks_like_plan_list(v):
                out.append((v, p))
            collect_plan_lists(v, p, out)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            collect_plan_lists(v, f"{path}[{i}]", out)
    return out


def normalize_contract(raw):
    out = {}
    if isinstance(raw, dict):
        for k, v in raw.items():
            out[str(k)] = v
    elif isinstance(raw, list):
        for it in raw:
            if isinstance(it, str):
                out[it] = it
            elif isinstance(it, dict):
                name = it.get("field") or it.get("key") or it.get("name") or it.get("file")
                if name:
                    out[str(name)] = it
    elif isinstance(raw, str):
        for tok in re.split(r"[,\s]+", raw):
            if tok:
                out[tok] = tok
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    inp, work = Path(args.input), Path(args.work)
    work.mkdir(parents=True, exist_ok=True)

    files = [p for p in sorted(inp.rglob("*")) if p.is_file() and ".git" not in p.parts]
    case_path = None
    for p in files:
        if p.name.lower() == "case.json":
            case_path = p
            break
    case = load_json(case_path) if case_path else {}
    if not isinstance(case, dict):
        case = {"_raw_root": case}
    case_id = _s(find_key(case, ["case_id", "id", "task_id"]) or (case_path.parent.name if case_path else inp.name))

    # plan lists
    plan_lists = collect_plan_lists(case) if case else []
    plans_outline = []
    for lst, path in plan_lists:
        entries = []
        for i, p in enumerate(lst):
            if not isinstance(p, dict):
                continue
            pid = _s(p.get("plan_id") or p.get("id") or p.get("name") or f"P{i + 1}")
            entries.append({
                "index": i, "plan_id": pid,
                "version": _s(p.get("version") or p.get("plan_version") or p.get("v") or ""),
                "name": _s(p.get("name") or p.get("title") or ""),
                "keys": sorted(str(k) for k in p.keys()),
            })
        plans_outline.append({"path": path, "count": len(entries), "plans": entries})

    contract_present = {}
    for key in CONTRACT_KEYS:
        got = find_key(case, [key])
        if got is not None:
            contract_present[key] = type(got).__name__
    # top-level contract shapes
    for key in ("budget", "deadline", "resources", "parameter_domains", "required_validation", "price_contracts", "resource_contracts"):
        if key in case:
            v = case[key]
            if isinstance(v, dict):
                contract_present[key] = {"type": "dict", "keys": sorted(str(k) for k in v.keys())[:20]}
            elif isinstance(v, list):
                contract_present[key] = {"type": "list", "count": len(v), "sample_keys": sorted(str(k) for k in v[0].keys())[:20] if v and isinstance(v[0], dict) else []}

    rq = find_key(case, ["research_question", "question", "objective", "research_objective", "aim", "goal", "task"])
    if isinstance(rq, dict):
        rq = " | ".join(f"{k}: {_s(v)}" for k, v in rq.items())
    rq = _s(rq).strip()

    raw_contract, contract_path = None, None
    c = find_key(case, ["output_contract", "outputs_contract", "deliverable_contract"])
    if c is not None:
        raw_contract = normalize_contract(c)
    contract_fields = raw_contract or {}

    # materials
    material_files = []
    for p in files:
        if p == case_path:
            continue
        material_files.append({"path": str(p.relative_to(inp)), "bytes": p.stat().st_size, "sha256": sha256_text(p.read_bytes().decode("utf-8", errors="ignore")) if p.stat().st_size < 2_000_000 and p.suffix.lower() in (".txt", ".md", ".csv", ".json", ".yaml", ".yml") else None})

    input_map = {
        "case_id": case_id,
        "input_dir": str(inp),
        "case_path": str(case_path.relative_to(inp)) if case_path else None,
        "case_sha256": sha256_text(case_path.read_text(encoding="utf-8", errors="replace")) if case_path else None,
        "top_level_keys": sorted(case.keys()) if isinstance(case, dict) else [],
        "research_question_or_objective": rq,
        "plan_lists": plans_outline,
        "contract_shapes": contract_present,
        "output_contract_fields": contract_fields,
        "output_contract_source_path": contract_path,
        "material_files": material_files,
        "task_md_present": any(p.name.lower() == "task.md" for p in files),
        "generated_at": now_iso(),
    }
    save_json(work / "input_map.json", input_map)
    save_json(work / "output_contract.json", {"fields": contract_fields, "source_path": contract_path})
    if case_path:
        save_json(work / "case.pretty.json", case)
    save_json(work / "plan_outline.json", {"case_id": case_id, "plan_lists": plans_outline})

    print(f"CASE_ID: {case_id}")
    print(f"FILES: {len(files)}  material_files={len(material_files)}  task.md={'yes' if input_map['task_md_present'] else 'no'}")
    print(f"RESEARCH_QUESTION/OBJECTIVE: {rq[:240] or '(not found; read task.md and record in analysis.json)'}")
    print(f"PLAN_LISTS: {len(plans_outline)}")
    for pl in plans_outline:
        print(f"  - {pl['path']}: {pl['count']} plans")
        for e in pl["plans"]:
            print(f"      {e['plan_id']} (version={e['version'] or '?'}) keys={','.join(e['keys'])[:180]}")
    print(f"CONTRACT_SHAPES: {json.dumps(contract_present, ensure_ascii=False)[:800]}")
    print(f"MATERIAL_FILES: {[m['path'] for m in material_files][:20]}")
    print(f"OUTPUT_CONTRACT: {list(contract_fields.keys()) or '(none found; default deliverables)'}")
    print(f"WROTE: {work}/input_map.json plan_outline.json output_contract.json case.pretty.json")
    if not plans_outline:
        print("WARNING: no candidate-plan list detected. Read case.json/task.md and write analysis.json from the actual inputs (or write work/plans_raw.json).")


if __name__ == "__main__":
    main()
