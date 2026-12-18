#!/usr/bin/env python3
"""Normalise the case's contracts and candidate plan versions into work/*.json.

Usage:
    python3 scripts/extract_plan.py --work /app/work

Writes:
    work/contracts.json      resources, price_contracts, budget, deadline, parameter_domains,
                             required_validation, sources (+ human-readable notes)
    work/plans.json          candidates[] normalised (plan_id, version, parameters, samples,
                             line_items, steps, risks, ethics, raw) with source refs
    work/version_diffs.json  field-level diff between consecutive candidate versions

Tolerant of naming variants; every normalised field keeps its origin (`source_ref`,
`field_sources`) so a reviewer can trace it back to case.json or a material file. Nothing is
invented: absent fields stay empty and are reported in `notes`.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


def first_key(d: dict, *names, default=None):
    for n in names:
        if isinstance(d, dict) and n in d and d[n] is not None:
            return d[n]
    return default


def unwrap(v, *names):
    if isinstance(v, dict):
        for n in names:
            if n in v and isinstance(v[n], (list, dict)):
                return v[n]
    return v


def as_list(v):
    if v is None:
        return []
    if isinstance(v, list):
        return v
    if isinstance(v, dict):
        # dict keyed by id -> list of records carrying the key
        items = []
        for k, val in v.items():
            if isinstance(val, dict):
                rec = dict(val)
                rec.setdefault("id", k)
                rec.setdefault("name", k)
                items.append(rec)
            else:
                items.append({"id": k, "value": val})
        return items
    return [v]


def num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        m = re.match(r"^\s*([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)", v)
        if m:
            return float(m.group(1))
    return None


def pick(d: dict, *names, default=None):
    for n in names:
        if n in d and d[n] not in (None, "", [], {}):
            return d[n]
    return default


def normalize_resources(raw, src_prefix):
    out = []
    for i, r in enumerate(as_list(raw)):
        if not isinstance(r, dict):
            continue
        eid = str(pick(r, "equipment_id", "id", "resource_id", "code", default=f"EQ-{i+1}"))
        limits = {}
        for k, v in r.items():
            if re.match(r"^(max|min)_", str(k)) and num(v) is not None:
                limits[k] = num(v)
            elif isinstance(v, dict) and str(k).lower() in ("limits", "range", "ranges", "capability",
                                                            "capabilities", "specs", "spec"):
                for kk, vv in v.items():
                    if num(vv) is not None and not isinstance(vv, (dict, list)):
                        limits[str(kk)] = num(vv)
        out.append({
            "equipment_id": eid,
            "name": str(pick(r, "name", "equipment_name", "title", default=eid)),
            "status": str(pick(r, "status", "availability", "state", default="not_specified")),
            "booking_wait_days": num(pick(r, "booking_wait_days", "wait_days", "booking_days",
                                          "queue_days", default=0)) or 0.0,
            "lead_time_days": num(pick(r, "lead_time_days", "procurement_days", default=0)) or 0.0,
            "limits": limits,
            "raw": r,
            "source_ref": f"{src_prefix}[{i}]",
        })
    return out


def normalize_prices(raw, src_prefix):
    out = []
    for i, r in enumerate(as_list(raw)):
        if not isinstance(r, dict):
            continue
        out.append({
            "item": str(pick(r, "item", "name", "material", "reagent", "description", default=f"item-{i}")),
            "spec": str(pick(r, "spec", "specification", "size", "pack", default="")),
            "unit": str(pick(r, "unit", "uom", default="unit")),
            "unit_price": num(pick(r, "unit_price", "price", "cost", "unit_cost", default=0)) or 0.0,
            "currency": str(pick(r, "currency", "ccy", default="")),
            "lead_time_days": num(pick(r, "lead_time_days", "lead_time", "supply_days", "delivery_days",
                                       default=0)) or 0.0,
            "stock": num(pick(r, "stock", "in_stock", "quantity_available", default=None)),
            "category": str(pick(r, "category", "type", "kind", default="")),
            "raw": r,
            "source_ref": f"{src_prefix}[{i}]",
        })
    return out


def normalize_domains(raw):
    out = []
    for i, d in enumerate(as_list(raw)):
        if not isinstance(d, dict):
            continue
        name = str(pick(d, "parameter", "name", "param", "key", default=f"param_{i}"))
        allowed = pick(d, "allowed", "allowed_values", "values", "enum", "options")
        lo = num(pick(d, "min", "minimum", "low", "lower"))
        hi = num(pick(d, "max", "maximum", "high", "upper"))
        if allowed is not None:
            allowed = [a for a in as_list(allowed)]
        out.append({"parameter": name, "min": lo, "max": hi,
                    "allowed": allowed, "unit": str(pick(d, "unit", "units", default="")),
                    "source_ref": f"case.json#{d.get('_path', 'parameter_domains')}[{i}]"})
    return out


def normalize_validations(raw):
    out = []
    for i, r in enumerate(as_list(raw)):
        if not isinstance(r, dict):
            continue
        rtype = str(pick(r, "type", "rule", "kind", "check", "metric", default="")).strip()
        rec = {
            "id": str(pick(r, "id", "name", "code", default=f"V{i+1}")),
            "type": rtype,
            "limit": num(pick(r, "limit", "max", "threshold", "bound", "value")),
            "parameter": str(pick(r, "parameter", "param", "target", default="")),
            "operator": str(pick(r, "operator", "op", "comparison", "relation", default="")),
            "description": str(pick(r, "description", "text", "statement", default="")),
            "raw": r,
            "source_ref": f"case.json#required_validation[{i}]",
        }
        out.append(rec)
    return out


def normalize_steps(raw, plan_idx):
    out = []
    for i, s in enumerate(as_list(raw)):
        if isinstance(s, str):
            s = {"name": s}
        if not isinstance(s, dict):
            continue
        sid = str(pick(s, "id", "step_id", "code", default=f"S{i+1}"))
        params = {}
        p = pick(s, "parameters", "params", "conditions")
        if isinstance(p, dict):
            params = {str(k): v for k, v in p.items()}
        out.append({
            "id": sid,
            "name": str(pick(s, "name", "title", "action", "description", default=sid)),
            "duration_days": num(pick(s, "duration_days", "days", "duration", "time_days",
                                      "lead_days", default=0)) or 0.0,
            "depends_on": [str(x) for x in as_list(pick(s, "depends_on", "dependencies", "after",
                                                         "depends", default=[]))],
            "equipment_id": str(pick(s, "equipment_id", "equipment", "device", "instrument",
                                     "resource_id", default="")),
            "parameters": params,
            "start_day": num(pick(s, "start_day", "start")),
            "end_day": num(pick(s, "end_day", "end")),
            "criterion": str(pick(s, "criterion", "readout", "acceptance", "output", default="")),
            "raw": s,
            "field_sources": {"duration_days": f"case.json#candidate_plans[{plan_idx}].steps[{i}].duration_days"},
        })
    return out


def normalize_line_items(raw, plan_idx):
    out = []
    for i, it in enumerate(as_list(raw)):
        if not isinstance(it, dict):
            continue
        out.append({
            "item": str(pick(it, "item", "name", "material", "reagent", "description", default=f"item-{i}")),
            "spec": str(pick(it, "spec", "specification", default="")),
            "qty": num(pick(it, "qty", "quantity", "count", "amount", default=1)) or 0.0,
            "unit_price": num(pick(it, "unit_price", "price", "unit_cost", default=None)),
            "currency": str(pick(it, "currency", default="")),
            "lead_time_days": num(pick(it, "lead_time_days", "lead_time", "supply_days", default=None)),
            "category": str(pick(it, "category", "type", default="")),
            "raw": it,
            "source_ref": f"case.json#candidate_plans[{plan_idx}].line_items[{i}]",
        })
    return out


def normalize_candidate(c, idx, domains):
    pid = str(pick(c, "plan_id", "id", "candidate_id", "name", default=f"P{idx+1}"))
    ver = str(pick(c, "version", "ver", "revision", default=f"v{idx+1}"))
    params = pick(c, "parameters", "params", "parameter_values")
    params = dict(params) if isinstance(params, dict) else {}
    # parameters may live inside steps
    if not params:
        for s in as_list(pick(c, "steps", "procedure", "workflow", default=[])):
            if isinstance(s, dict) and isinstance(s.get("parameters"), dict):
                params.update(s["parameters"])
    for d in domains:
        if d["parameter"] not in params and d["parameter"] in c:
            params[d["parameter"]] = c[d["parameter"]]
    samples = pick(c, "samples", "sample", "n", "sample_size")
    if isinstance(samples, dict):
        samples = {"required": num(pick(samples, "required", "needed", "n_required", "planned")),
                   "available": num(pick(samples, "available", "n_available", "supplied", "obtained")),
                   "unit": str(pick(samples, "unit", "units", default=""))}
    elif num(samples) is not None:
        samples = {"required": num(samples), "available": num(pick(c, "available_samples", "samples_available")),
                   "unit": ""}
    else:
        samples = {"required": num(pick(c, "sample_required", "required_samples", "n_required")),
                   "available": num(pick(c, "sample_available", "available_samples", "n_available")),
                   "unit": ""}
    steps = normalize_steps(pick(c, "steps", "procedure", "workflow", default=[]), idx)
    line_items = normalize_line_items(pick(c, "line_items", "items", "costs", "materials",
                                           "reagents", default=[]), idx)
    risks = as_list(pick(c, "risks", "risk_items", "failure_modes", default=[]))
    ethics = pick(c, "ethics", "safety", "compliance", default={})
    if not isinstance(ethics, dict):
        ethics = {"notes": ethics}
    return {
        "plan_id": pid, "version": ver,
        "parameters": params,
        "samples": samples,
        "line_items": line_items,
        "steps": steps,
        "risks": risks,
        "ethics": ethics,
        "controls": as_list(pick(c, "controls", "control_groups", default=[])),
        "hypotheses": as_list(pick(c, "hypotheses", default=[])),
        "variables": as_list(pick(c, "variables", default=[])),
        "decision_criteria": as_list(pick(c, "decision_criteria", "acceptance_criteria", default=[])),
        "objective": str(pick(c, "objective", "goal", "aim", default="")),
        "source_ref": f"case.json#candidate_plans[{idx}]",
        "raw": c,
    }


def parameter_key(d: dict) -> str:
    return str(pick(d, "parameter", "name", "param", "key", default=""))


def diff_candidates(a: dict, b: dict) -> dict:
    diffs = []
    pa, pb = a["parameters"], b["parameters"]
    for k in sorted(set(pa) | set(pb)):
        if pa.get(k) != pb.get(k):
            diffs.append({"field": f"parameters.{k}", "from": pa.get(k), "to": pb.get(k)})
    for k in ("required", "available", "unit"):
        if a["samples"].get(k) != b["samples"].get(k):
            diffs.append({"field": f"samples.{k}", "from": a["samples"].get(k), "to": b["samples"].get(k)})

    def item_map(plan):
        m = {}
        for it in plan["line_items"]:
            key = it["item"]
            q = m.setdefault(key, {"qty": 0.0, "unit_price": it.get("unit_price")})
            q["qty"] += it.get("qty") or 0.0
        return m

    ia, ib = item_map(a), item_map(b)
    for k in sorted(set(ia) | set(ib)):
        qa = ia.get(k, {}).get("qty", 0)
        qb = ib.get(k, {}).get("qty", 0)
        if qa != qb:
            diffs.append({"field": f"line_items[{k}].qty", "from": qa, "to": qb})
        pa_, pb_ = ia.get(k, {}).get("unit_price"), ib.get(k, {}).get("unit_price")
        if pa_ != pb_:
            diffs.append({"field": f"line_items[{k}].unit_price", "from": pa_, "to": pb_})
    sa = {s["id"]: s for s in a["steps"]}
    sb = {s["id"]: s for s in b["steps"]}
    for k in sorted(set(sa) | set(sb)):
        if (sa.get(k) or {}).get("duration_days") != (sb.get(k) or {}).get("duration_days"):
            diffs.append({"field": f"steps[{k}].duration_days",
                          "from": (sa.get(k) or {}).get("duration_days"),
                          "to": (sb.get(k) or {}).get("duration_days")})
        if (sa.get(k) or {}).get("equipment_id") != (sb.get(k) or {}).get("equipment_id"):
            diffs.append({"field": f"steps[{k}].equipment_id",
                          "from": (sa.get(k) or {}).get("equipment_id"),
                          "to": (sb.get(k) or {}).get("equipment_id")})
        if (sa.get(k) or {}).get("depends_on") != (sb.get(k) or {}).get("depends_on"):
            diffs.append({"field": f"steps[{k}].depends_on",
                          "from": (sa.get(k) or {}).get("depends_on"),
                          "to": (sb.get(k) or {}).get("depends_on")})
    for k in ("approval_status", "humans", "animals", "human_samples", "dangerous_reagents",
              "approval_lead_days"):
        va = a["ethics"].get(k) if isinstance(a["ethics"], dict) else None
        vb = b["ethics"].get(k) if isinstance(b["ethics"], dict) else None
        if va != vb:
            diffs.append({"field": f"ethics.{k}", "from": va, "to": vb})
    if len(a["risks"]) != len(b["risks"]):
        diffs.append({"field": "risks.count", "from": len(a["risks"]), "to": len(b["risks"])})
    return {"from": a["plan_id"], "to": b["plan_id"],
            "from_version": a["version"], "to_version": b["version"], "diffs": diffs}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()
    work = Path(a.work)
    case_p = work / "case.json"
    if not case_p.is_file():
        print("ERROR: run read_case.py first"); return 2
    case = json.loads(case_p.read_text(encoding="utf-8"))
    notes = []

    raw_res = first_key(case, "resource_contracts", "resources", "equipment", "equipment_list",
                        "resource_inventory", default=[])
    raw_res = unwrap(raw_res, "resources", "equipment", "items")
    raw_price = first_key(case, "price_contracts", "prices", "price_catalog", "catalog",
                          "material_costs", "cost_contracts", default=[])
    raw_price = unwrap(raw_price, "price_contracts", "prices", "items", "catalog")
    raw_dom = first_key(case, "parameter_domains", "parameter_domain", "domains", "parameter_limits",
                        "parameter_ranges", default=[])
    raw_dom = unwrap(raw_dom, "domains", "parameter_domains", "items")
    raw_val = first_key(case, "required_validation", "required_validations", "validations",
                        "validation_rules", "required_checks", "validation", default=[])
    raw_val = unwrap(raw_val, "rules", "validations", "required_validation", "checks", "items")
    budget_raw = first_key(case, "budget", "budget_contract", "budget_limit", default={})
    if isinstance(budget_raw, (int, float)):
        budget = {"limit": float(budget_raw), "currency": ""}
    else:
        budget = {"limit": num(pick(budget_raw, "limit", "max", "amount", "total", "cap")) if isinstance(budget_raw, dict) else None,
                  "currency": str(pick(budget_raw, "currency", "ccy", default="")) if isinstance(budget_raw, dict) else "",
                  "raw": budget_raw, "source_ref": "case.json#budget"}
    deadline_raw = first_key(case, "deadline", "time_window", "window", "schedule_window", default={})
    if isinstance(deadline_raw, dict):
        deadline = {"start_date": str(pick(deadline_raw, "start_date", "start", "from", default="")),
                    "end_date": str(pick(deadline_raw, "end_date", "end", "to", default="")),
                    "window_days": num(pick(deadline_raw, "window_days", "days", "duration_days")),
                    "raw": deadline_raw, "source_ref": "case.json#deadline"}
    else:
        deadline = {"start_date": "", "end_date": "", "window_days": num(deadline_raw),
                    "raw": deadline_raw, "source_ref": "case.json#deadline"}
    if num(deadline.get("window_days")) is None and deadline.get("start_date") and deadline.get("end_date"):
        try:
            from datetime import date
            d1 = date.fromisoformat(deadline["start_date"][:10])
            d2 = date.fromisoformat(deadline["end_date"][:10])
            deadline["window_days"] = float((d2 - d1).days + 1)
            deadline["window_inclusive"] = True
        except Exception:  # noqa: BLE001
            notes.append("deadline dates unparsable; window_days left empty")

    resources = normalize_resources(raw_res, f"case.json#resource_contracts")
    prices = normalize_prices(raw_price, "case.json#price_contracts")
    domains = normalize_domains(raw_dom)
    validations = normalize_validations(raw_val)
    # attach actual key names used for source_ref readability
    res_key = next((k for k in ("resource_contracts", "resources", "equipment", "equipment_list") if k in case), "resource_contracts")
    price_key = next((k for k in ("price_contracts", "prices", "price_catalog", "catalog") if k in case), "price_contracts")
    val_key = next((k for k in ("required_validation", "validations", "validation_rules") if k in case), "required_validation")
    for i, r in enumerate(resources):
        r["source_ref"] = f"case.json#{res_key}[{i}]"
    for i, p in enumerate(prices):
        p["source_ref"] = f"case.json#{price_key}[{i}]"
    for i, v in enumerate(validations):
        v["source_ref"] = f"case.json#{val_key}[{i}]"
    plans_key = next((k for k in ("candidate_plans", "candidate_versions", "plans", "versions",
                                  "plan_versions") if k in case), "candidate_plans")
    raw_plans = case.get(plans_key) or []
    raw_plans = unwrap(raw_plans, "plans", "candidate_plans", "versions", "items")
    if isinstance(raw_plans, dict):
        raw_plans = as_list(raw_plans)
    candidates = []
    for i, c in enumerate(raw_plans):
        if not isinstance(c, dict):
            continue
        cand = normalize_candidate(c, i, domains)
        cand["source_ref"] = f"case.json#{plans_key}[{i}]"
        candidates.append(cand)
    if not candidates:
        notes.append("no candidate plans found in case.json (keys: " + ", ".join(case.keys()) + ")")
    if not resources:
        notes.append("no resource contracts found")
    if not prices:
        notes.append("no price contracts found")
    if not domains:
        notes.append("no parameter domains found")
    if not validations:
        notes.append("no required validation found")
    sources = first_key(case, "sources", "materials", "documents", default=[])
    contracts = {
        "case_id": str(case.get("case_id") or case.get("id") or "case"),
        "resources": resources, "price_contracts": prices,
        "budget": budget, "deadline": deadline,
        "parameter_domains": domains, "required_validation": validations,
        "sources": sources if isinstance(sources, list) else [],
        "notes": notes,
        "objective": case.get("objective") or case.get("research_objective") or case.get("goal") or "",
    }
    (work / "contracts.json").write_text(json.dumps(contracts, ensure_ascii=False, indent=1),
                                         encoding="utf-8")
    plans = {"case_id": contracts["case_id"], "candidates": candidates}
    (work / "plans.json").write_text(json.dumps(plans, ensure_ascii=False, indent=1), encoding="utf-8")
    diffs = []
    for i in range(len(candidates) - 1):
        diffs.append(diff_candidates(candidates[i], candidates[i + 1]))
    # also describe each candidate vs the first (for revision narrative)
    (work / "version_diffs.json").write_text(json.dumps({"case_id": contracts["case_id"],
                                                        "consecutive": diffs}, ensure_ascii=False, indent=1),
                                             encoding="utf-8")
    if not a.quiet:
        print(f"resources={len(resources)} prices={len(prices)} domains={len(domains)} "
              f"validations={len(validations)} candidates={len(candidates)} budget={budget.get('limit')} "
              f"window_days={deadline.get('window_days')}")
        for c in candidates:
            items = sum((it.get("qty") or 0) * ((it.get("unit_price") or 0)) for it in c["line_items"])
            print(f"  {c['plan_id']} ({c['version']}): params={c['parameters']} samples={c['samples']} "
                  f"items_sum={items:g} items={len(c['line_items'])} steps={len(c['steps'])} risks={len(c['risks'])}")
        for d in diffs:
            print(f"  diff {d['from']}->{d['to']}: {[x['field'] for x in d['diffs']]}")
        if notes:
            print("notes:", notes)
        print("wrote", work / "contracts.json", "|", work / "plans.json", "|", work / "version_diffs.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
