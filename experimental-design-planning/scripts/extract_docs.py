#!/usr/bin/env python3
"""Extract documents into [bNNNN] blocks, dump case.json facts/tables, and build a
draft_design_input.json (heuristic containers: candidate plans, resources, price items,
parameter domains, required validation, budget, deadline, ethics).

Writes materials.txt, blocks.json, materials.json, doc_index.json, case.pretty.json,
case_facts.txt, draft_design_input.json.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import (extract_documents, find_key, iter_leaves, json_tables, print_materials_summary,
                    read_json, write_json, write_text)  # noqa: E402

CONTAINER_HINTS = {
    "price_items": ("price", "cost", "quote", "procure", "item", "reagent", "consumable", "purchase", "supply"),
    "resources": ("resource", "equipment", "instrument", "device", "machine", "facility", "booking"),
    "parameter_domains": ("domain", "range", "allowed", "limit", "parameter", "constraint"),
    "required_validation": ("validat", "check", "acceptance", "requirement", "criterion", "verify"),
    "controls": ("control", "group", "arm"),
    "candidates": ("candidate", "plan", "version", "arm", "option", "protocol"),
}


def match_container(path):
    low = path.lower()
    for name, kws in CONTAINER_HINTS.items():
        if any(k in low for k in kws):
            return name
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    inp, work = Path(a.input), Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    manifest = read_json(work / "input_manifest.json", {}) or {}
    summary = extract_documents(inp, work)
    print_materials_summary(summary)
    blocks = read_json(work / "blocks.json", []) or []

    by_file = {}
    for b in blocks:
        e = by_file.setdefault(b["file"], {"file": b["file"], "kind": b["kind"], "blocks": [],
                                           "locators": [], "chars": 0})
        e["blocks"].append(b["id"])
        if b["locator"] not in e["locators"]:
            e["locators"].append(b["locator"])
        e["chars"] += len(b["text"])
    for f in summary.get("files", []):
        e = by_file.setdefault(f["file"], {"file": f["file"], "kind": f["kind"], "blocks": [],
                                           "locators": [], "chars": 0})
        e["route"] = f["route"]
    doc_index = {"files": sorted(by_file.values(), key=lambda x: x["file"]),
                 "errors": summary.get("errors", []), "n_blocks": len(blocks)}
    write_json(work / "doc_index.json", doc_index)

    case = read_json(inp / "case.json", {}) or {}
    if not isinstance(case, dict):
        case = {"_raw": case}
    write_json(work / "case.pretty.json", case)

    lines = []
    for path, val in iter_leaves(case):
        sval = json.dumps(val, ensure_ascii=False) if not isinstance(val, str) else val
        lines.append(f"{path} = {sval[:700]}")
    tables = json_tables(case)
    tlines = []
    for t in tables:
        rows = t["rows"]
        if not rows:
            continue
        keys = sorted({k for r in rows[:20] for k in r.keys()})
        tlines.append(f"TABLE {t['path']} rows={len(rows)} columns={keys}")
        for r in rows[:5]:
            tlines.append("  " + json.dumps(r, ensure_ascii=False)[:600])
        if len(rows) > 5:
            tlines.append(f"  ... ({len(rows)-5} more rows in case.json)")
        lines.append(f"[TABLE] {t['path']} rows={len(rows)} columns={keys}")
    write_text(work / "case_facts.txt",
               "# case.json leaves\n\n" + "\n".join(lines) + "\n\n# tables\n\n" + "\n".join(tlines) + "\n")

    # ---------------- draft design_input ----------------
    draft = {
        "case_id": manifest.get("case_id") or case.get("case_id") or "unknown",
        "objective": None, "research_question": None,
        "sources": [], "candidates": [], "resources": [], "price_items": [],
        "parameter_domains": [], "required_validation": [], "budget": None, "deadline": None,
        "ethics": None, "design_requirements": {}, "assumptions": [], "missing_info": [],
        "_draft_notes": [],
    }
    obj = find_key(case, ["objective", "research_goal", "study_goal", "research_objective", "goal", "aim",
                          "background", "title", "study_title", "summary"])
    if isinstance(obj, str):
        draft["objective"] = obj
    for key in ("research_question", "question", "testable_question"):
        if isinstance(case.get(key), str):
            draft["research_question"] = case[key]
    for k in ("budget", "budget_contract", "cost_contract", "financial_contract"):
        if k in case:
            draft["budget"] = case[k]
            break
    if draft["budget"] is None:
        b = find_key(case, ["budget_limit", "budget_contract", "total_budget", "budget"])
        if b is not None:
            draft["budget"] = b
    for k in ("deadline", "schedule", "time_contract", "timeline_contract", "timeframe"):
        if k in case:
            draft["deadline"] = case[k]
            break
    if draft["deadline"] is None:
        d = find_key(case, ["deadline", "schedule", "time_contract", "max_days", "end_date"])
        if d is not None:
            draft["deadline"] = d
    for k in ("ethics", "ethics_contract", "safety", "safety_contract", "irb", "compliance"):
        if k in case:
            draft["ethics"] = case[k]
            break
    if draft["ethics"] is None:
        e = find_key(case, ["ethics", "ethics_contract", "safety", "irb", "approval_required"])
        if e is not None:
            draft["ethics"] = e
    for k in ("design_requirements", "requirements", "design_constraints", "constraints"):
        if isinstance(case.get(k), dict):
            draft["design_requirements"].update(case[k])
    req_effect = find_key(case, ["effect_size", "power_analysis", "sample_size_target", "alpha", "power"])
    if req_effect is not None:
        draft["_draft_notes"].append("design_requirements hints found: " + json.dumps(req_effect, ensure_ascii=False)[:300])

    seen = {}
    for t in tables:
        name = match_container(t["path"])
        if not name:
            continue
        if name == "controls" and len(t["rows"]) and any(k in t["rows"][0] for k in ("parameters", "steps", "line_items", "samples")):
            name = "candidates"
        target = draft.setdefault(name, [])
        if not isinstance(target, list):
            continue
        rows = t["rows"]
        # candidate plans can also be stored as a dict keyed by plan id -> list
        for i, r in enumerate(rows):
            item = dict(r) if isinstance(r, dict) else {"value": r}
            item["_source_ref"] = f"case.json#{t['path']}[{i}]"
            target.append(item)
        seen.setdefault(name, []).append({"path": t["path"], "rows": len(rows),
                                          "columns": sorted({k for r in rows[:20] for k in r.keys()})})

    # plans may be a dict (plan_id -> plan object) rather than a list
    for key in ("candidate_plans", "candidates", "plans", "versions", "design_versions", "options"):
        v = case.get(key)
        if isinstance(v, dict) and all(isinstance(x, dict) for x in v.values()):
            for pid, plan in v.items():
                item = dict(plan)
                item.setdefault("plan_id", str(pid))
                item["_source_ref"] = f"case.json#{key}.{pid}"
                draft["candidates"].append(item)
            seen.setdefault("candidates", []).append({"path": key, "rows": len(v), "columns": "dict"})
    if isinstance(case.get("candidate_plans"), list):
        for i, plan in enumerate(case["candidate_plans"]):
            if isinstance(plan, dict) and not any(c.get("_source_ref") == f"case.json#candidate_plans[{i}]" for c in draft["candidates"]):
                item = dict(plan)
                item["_source_ref"] = f"case.json#candidate_plans[{i}]"
                draft["candidates"].append(item)
        seen.setdefault("candidates", []).append({"path": "candidate_plans", "rows": len(case["candidate_plans"]), "columns": "list"})

    # nested containers inside candidate plans (line_items, resources, parameter_domains, required_validation, controls)
    NESTED_MAP = {
        "line_items": "price_items", "items": "price_items", "price_items": "price_items", "cost_items": "price_items",
        "resources": "resources", "equipment": "resources",
        "parameter_domains": "parameter_domains", "domains": "parameter_domains",
        "required_validation": "required_validation", "validations": "required_validation", "validation": "required_validation",
        "control_groups": "controls", "controls": "controls",
    }
    nested_added = 0
    for c in list(draft.get("candidates") or []):
        if not isinstance(c, dict):
            continue
        base = c.get("_source_ref") or "case.json#candidates"
        for key, val in c.items():
            if key.startswith("_") or not isinstance(val, list) or not val or not all(isinstance(x, dict) for x in val):
                continue
            target_name = NESTED_MAP.get(str(key).lower())
            if not target_name:
                continue
            target = draft.setdefault(target_name, [])
            if not isinstance(target, list):
                continue
            for j, item in enumerate(val):
                it = dict(item)
                it["_source_ref"] = f"{base}.{key}[{j}]"
                target.append(it)
                nested_added += 1
            seen.setdefault(target_name, []).append({"path": f"{base}.{key}", "rows": len(val), "columns": "nested"})
    if nested_added:
        draft["_draft_notes"].append(f"collected {nested_added} nested container rows from candidate plans")

    if not draft["sources"]:
        draft["sources"] = [{"id": f"F{i}", "path": f["file"], "kind": f["kind"], "blocks": f["blocks"]}
                            for i, f in enumerate(summary.get("files", []), 1)]
    draft["_draft_tables"] = seen
    write_json(work / "draft_design_input.json", draft)

    # ---- print summary
    print(f"CASE_FACTS: {len(lines)} lines -> case_facts.txt; TABLES: {len(tables)}")
    for t in tables[:25]:
        print(f"  TABLE {t['path']} rows={len(t['rows'])} columns={sorted({k for r in t['rows'][:10] for k in r.keys()})[:12]}")
    print("DRAFT containers:")
    for name, places in seen.items():
        print(f"  {name}: {[(p['path'], p['rows']) for p in places]}")
    for k in ("budget", "deadline", "ethics"):
        if draft.get(k) is not None:
            print(f"DRAFT {k}: {json.dumps(draft[k], ensure_ascii=False)[:250]}")
    print("DRAFT_NOTES:")
    for n in draft["_draft_notes"][:10]:
        print("  " + n)
    for e in summary.get("errors", []):
        print(f"EXTRACT_ERROR: {e['file']}: {e['error']}")
    print("NEXT: read task.md + case_facts.txt + materials.txt; copy draft_design_input.json to design_input.json,")
    print("      map/normalise candidates, contracts, parameter_domains, required_validation (reference/design_input_schema.md);")
    print("      then python3 scripts/design_calc.py --work $W")


if __name__ == "__main__":
    main()
