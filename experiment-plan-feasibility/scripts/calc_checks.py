#!/usr/bin/env python3
"""Deterministic arithmetic / constraint engine for feasibility review.

Input : work/analysis.json  (curated by the agent from the case materials)
Output: work/calculations.json with per-plan budget, lead times, timeline,
        sample sufficiency, parameter-domain checks, resource status,
        required-validation results, risk/ethics gaps and a verdict.

The agent must fill analysis.json from the actual input; this script NEVER
invents prices, capacities or dates. Missing data is reported as such.
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditlib import read_json, write_json  # noqa: E402

EPS = 1e-6


def num(x):
    try:
        if isinstance(x, bool):
            return None
        return float(x)
    except Exception:
        return None


def parse_date(s):
    if not s:
        return None
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except Exception:
        return None


def find_domain(domains, param):
    for d in domains:
        if str(d.get("parameter", "")).strip().lower() == str(param).strip().lower():
            return d
    return None


def check_domain(domains, parameter, value):
    d = find_domain(domains, parameter)
    if d is None:
        return {"parameter": parameter, "value": value, "checked": False, "verdict": "no_domain",
                "reason": "no domain provided for this parameter"}
    v = num(value)
    if v is None:
        return {"parameter": parameter, "value": value, "checked": False, "verdict": "not_numeric",
                "source_ref": d.get("source_ref", "")}
    allowed = d.get("allowed")
    if allowed:
        ok = any(abs(v - num(a)) < EPS for a in allowed if num(a) is not None)
        return {"parameter": parameter, "value": v, "checked": True,
                "verdict": "pass" if ok else "fail", "allowed": allowed,
                "source_ref": d.get("source_ref", "")}
    lo, hi = num(d.get("min")), num(d.get("max"))
    ok = (lo is None or v >= lo - EPS) and (hi is None or v <= hi + EPS)
    return {"parameter": parameter, "value": v, "checked": True, "verdict": "pass" if ok else "fail",
            "min": lo, "max": hi, "source_ref": d.get("source_ref", "")}


def schedule_steps(plan):
    steps = plan.get("steps") or []
    st = {}
    for s in steps:
        sid = str(s.get("id") or s.get("name") or f"S{len(st) + 1}")
        dur = (num(s.get("duration_days")) or 0.0) * (num(s.get("runs")) or 1.0) + (num(s.get("waiting_days")) or 0.0)
        st[sid] = {"id": sid, "name": s.get("name", ""), "dur": dur,
                   "deps": [str(d) for d in (s.get("depends_on") or [])],
                   "equipment_id": s.get("equipment_id", ""), "source_ref": s.get("source_ref", "")}
    warnings = []
    for sid, s in st.items():
        for d in s["deps"]:
            if d not in st:
                warnings.append(f"step {sid} depends on unknown step {d}")
    done, finish = set(), {}

    def calc(sid, stack):
        if sid in finish:
            return finish[sid]
        if sid in stack:
            warnings.append(f"dependency cycle involving {sid}")
            return 0.0
        s = st[sid]
        start = max([calc(d, stack + [sid]) for d in s["deps"] if d in st] or [0.0])
        finish[sid] = start + s["dur"]
        return finish[sid]

    for sid in st:
        calc(sid, [])
    total = max(finish.values()) if finish else 0.0
    critical = None
    if finish:
        critical = max(finish, key=finish.get)
    return {"total_steps_days": round(total, 2), "finish_by_step": {k: round(v, 2) for k, v in finish.items()},
            "critical_step": critical, "warnings": warnings, "steps_count": len(st)}


def evaluate_plan(plan, contracts, global_currency=""):
    c = contracts or {}
    out = {"plan_id": str(plan.get("plan_id") or plan.get("version") or "plan"),
           "version": plan.get("version", ""), "label": plan.get("label", ""),
           "source_ref": plan.get("source_ref", ""), "blockers": [], "conditions": [], "notes": [], "checks": {}}

    # ---------------- budget ----------------
    items = plan.get("line_items") or []
    cost_total = 0.0
    cost_known = True
    unpriced = []
    currencies = set()
    by_cat = {}
    for it in items:
        qty = num(it.get("qty"))
        price = num(it.get("unit_price"))
        qty = 1.0 if qty is None else qty
        if price is None:
            cost_known = False
            unpriced.append(it.get("item") or it.get("id") or "?")
            continue
        if it.get("currency"):
            currencies.add(it["currency"])
        cost = qty * price
        cost_total += cost
        cat = it.get("category") or "other"
        by_cat[cat] = round(by_cat.get(cat, 0.0) + cost, 2)
    budget = c.get("budget") or {}
    limit = num(budget.get("limit"))
    cur = budget.get("currency") or global_currency or (next(iter(currencies)) if len(currencies) == 1 else "")
    if currencies and any(x != cur for x in currencies) and cur:
        out["notes"].append(f"mixed currencies in line items {sorted(currencies)} vs budget {cur}; no conversion applied")
    if not cost_known:
        out["conditions"].append(f"missing unit_price for: {unpriced}")
    budget_check = {"total_cost": round(cost_total, 2), "by_category": by_cat, "currency": cur,
                    "limit": limit, "unpriced_items": unpriced, "source_ref": budget.get("source_ref", "")}
    if limit is None:
        budget_check["verdict"] = "no_limit"
        out["conditions"].append("budget limit not specified")
    else:
        budget_check["verdict"] = "pass" if cost_total <= limit + EPS else "fail"
        budget_check["margin"] = round(limit - cost_total, 2)
        if budget_check["verdict"] == "fail":
            out["blockers"].append(f"budget over by {round(cost_total - limit, 2)} {cur}")
    out["checks"]["budget"] = budget_check

    # ---------------- lead times & timeline ----------------
    resources = {(r.get("equipment_id") or r.get("id") or r.get("name")): r for r in (c.get("resources") or []) if isinstance(r, dict)}
    lead_times = [(num(it.get("lead_time_days")) or 0.0, it.get("item") or it.get("id") or "?")
                  for it in items if (num(it.get("lead_time_days")) or 0) > 0]
    material_lead = max([x[0] for x in lead_times], default=0.0)
    lead_source = max(lead_times, key=lambda x: x[0])[1] if lead_times else ""
    sched = schedule_steps(plan)
    for w in sched.get("warnings") or []:
        out["conditions"].append(w)

    # equipment usage: line items with equipment_id and steps with equipment_id
    used_eq = []
    for it in items:
        if it.get("equipment_id"):
            used_eq.append(it["equipment_id"])
    for s in plan.get("steps") or []:
        if s.get("equipment_id"):
            used_eq.append(s["equipment_id"])
    eq_reports = []
    booking_wait = 0.0
    seen_eq = set()
    for eq in used_eq:
        if eq in seen_eq:
            continue
        seen_eq.add(eq)
        r = resources.get(eq)
        if r is None:
            eq_reports.append({"equipment_id": eq, "status": "not_specified",
                               "verdict": "unknown", "source_ref": ""})
            out["conditions"].append(f"equipment {eq}: no contract entry (status unknown, not assumed available)")
            continue
        status = str(r.get("status") or "not_specified").lower()
        wait = num(r.get("booking_wait_days")) or 0.0
        booking_wait = max(booking_wait, wait) if status in ("available", "external") else booking_wait
        verdict = "pass" if status == "available" else ("conditional" if status in ("external", "purchase") else "fail")
        eq_reports.append({"equipment_id": eq, "name": r.get("name", ""), "status": status,
                           "booking_wait_days": wait, "purchase_lead_days": num(r.get("purchase_lead_days")),
                           "verdict": verdict, "source_ref": r.get("source_ref", "")})
        if status == "missing" or status == "not_specified":
            out["blockers"].append(f"equipment {eq} status={status}")
        elif status == "purchase":
            out["conditions"].append(f"equipment {eq} must be purchased (lead {r.get('purchase_lead_days')} days)")
        elif status == "external":
            out["conditions"].append(f"equipment {eq} external booking (wait {wait} days)")

    # ethics ---
    eth = plan.get("ethics") or {}
    approval_lead = num(eth.get("approval_lead_days")) or 0.0
    approval_status = str(eth.get("approval_status") or "not_mentioned").lower()
    needs_irb = bool(eth.get("humans") or eth.get("human_samples"))
    needs_animal = bool(eth.get("animals"))
    hazards = eth.get("hazardous_reagents") or []
    personal_data = bool(eth.get("personal_data"))
    required_approvals = []
    if needs_irb:
        required_approvals.append("human-subjects/IRB approval + informed consent")
    if needs_animal:
        required_approvals.append("animal ethics (IACUC) approval")
    if hazards:
        required_approvals.append("hazardous-reagent safety review (SDS, training, waste)")
    if personal_data:
        required_approvals.append("personal-data protection / privacy review + consent")
    ethics_unknown = False
    if required_approvals:
        if approval_status == "approved":
            pass
        elif approval_status in ("pending", "submitted", "in_review"):
            out["conditions"].append(f"ethics approval pending; budget lead {approval_lead} days before start")
        elif approval_status in ("not_started",):
            out["conditions"].append(f"ethics approval not started; budget lead {approval_lead} days before start")
        else:
            ethics_unknown = True
            out["conditions"].append("ethics/safety approval status not mentioned in the plan: confirm before start")
    approval_days = approval_lead if (required_approvals and approval_status != "approved") else 0.0

    steps_days = num(sched.get("total_steps_days")) or 0.0
    prep_days = max(material_lead, approval_days)
    total_days = round(steps_days + prep_days + booking_wait, 2)
    deadline = c.get("deadline") or {}
    limit_days = num(deadline.get("max_days"))
    start_date = parse_date(deadline.get("start_date"))
    end_date = parse_date(deadline.get("end_date"))
    projected_end = None
    if start_date and end_date:
        limit_days = (end_date - start_date).days
        projected_end = (start_date + dt.timedelta(days=int(total_days + 0.999))).isoformat()
    timeline_check = {
        "steps_days": round(steps_days, 2), "critical_step": sched.get("critical_step"),
        "material_lead_days": round(material_lead, 2), "material_lead_item": lead_source,
        "approval_lead_days": round(approval_days, 2), "booking_wait_days": round(booking_wait, 2),
        "total_days": total_days, "limit_days": limit_days,
        "start_date": deadline.get("start_date", ""), "end_date": deadline.get("end_date", ""),
        "projected_end_date": projected_end, "source_ref": deadline.get("source_ref", ""),
        "finish_by_step": sched.get("finish_by_step"),
        "formula": "steps_critical_path_days + max(material_lead_days, approval_lead_days) + booking_wait_days",
    }
    if limit_days is None:
        timeline_check["verdict"] = "no_limit"
        out["conditions"].append("deadline not specified")
    else:
        timeline_check["verdict"] = "pass" if total_days <= limit_days + EPS else "fail"
        timeline_check["margin_days"] = round(limit_days - total_days, 2)
        if timeline_check["verdict"] == "fail":
            out["blockers"].append(f"timeline exceeds deadline by {round(total_days - limit_days, 2)} days")
    if sched.get("steps_count", 0) == 0:
        out["conditions"].append("no steps provided in the plan: timeline covers only lead/approval/booking")
    out["checks"]["timeline"] = timeline_check
    out["checks"]["equipment"] = {"required": used_eq, "results": eq_reports}

    # ---------------- samples ----------------
    smp = plan.get("samples") or {}
    req = num(smp.get("required"))
    avail = num(smp.get("available"))
    yf = num(smp.get("yield_factor"))
    yf = 1.0 if yf is None else yf
    usable = None if avail is None else avail * yf
    sample_check = {"required": req, "available": avail, "yield_factor": yf,
                    "usable": None if usable is None else round(usable, 2),
                    "unit": smp.get("unit", ""), "source_ref": smp.get("source_ref", "")}
    if req is None and avail is None:
        sample_check["verdict"] = "not_specified"
        out["conditions"].append("sample requirement/availability not specified")
    elif req is None or avail is None:
        sample_check["verdict"] = "incomplete"
        out["conditions"].append("sample required/available incomplete")
    else:
        ok = usable >= req - EPS
        sample_check["verdict"] = "pass" if ok else "fail"
        sample_check["shortfall"] = round(max(0.0, req - usable), 2)
        sample_check["surplus"] = round(max(0.0, usable - req), 2)
        if not ok:
            out["blockers"].append(f"sample shortfall {sample_check['shortfall']} {sample_check['unit']}".strip())
    out["checks"]["samples"] = sample_check

    # ---------------- parameter domains ----------------
    domains = c.get("domains") or []
    params = plan.get("parameters") or {}
    dom_results = [check_domain(domains, k, v) for k, v in params.items()]
    dom_fails = [d for d in dom_results if d["verdict"] == "fail"]
    dom_unchecked = [d["parameter"] for d in dom_results if d["verdict"] in ("no_domain", "not_numeric")]
    for d in dom_fails:
        out["blockers"].append(f"parameter {d['parameter']}={d['value']} outside domain "
                               f"{d.get('min')}..{d.get('max')} {d.get('allowed', '')}".strip())
    missing_params = [d for d in domains if str(d.get("parameter")) not in params and not d.get("optional")]
    for k in dom_unchecked:
        out["conditions"].append(f"parameter {k}: no domain/ numeric check")
    if domains and missing_params:
        out["conditions"].append("plan does not specify parameters with domains: " +
                                 ", ".join(str(d.get('parameter')) for d in missing_params))
    out["checks"]["parameters"] = {"checked": dom_results, "violations": [d["parameter"] for d in dom_fails],
                                   "missing_from_plan": [str(d.get('parameter')) for d in missing_params]}

    # ---------------- required validation ----------------
    val_results = []
    for v in (c.get("required_validation") or []):
        vid = v.get("id") or f"V{len(val_results) + 1}"
        vtype = str(v.get("type") or "").lower()
        limit = num(v.get("limit"))
        res = {"id": vid, "type": vtype, "limit": v.get("limit"), "source_ref": v.get("source_ref", "")}
        if vtype == "budget_leq":
            res["actual"] = round(cost_total, 2)
            res["verdict"] = "pass" if (limit is not None and cost_total <= limit + EPS) else "fail"
        elif vtype == "time_leq":
            res["actual"] = total_days
            res["verdict"] = "pass" if (limit is not None and total_days <= limit + EPS) else "fail"
        elif vtype == "samples_geq":
            res["actual"] = None if usable is None else round(usable, 2)
            res["verdict"] = "pass" if (limit is not None and usable is not None and usable >= limit - EPS) else "fail"
        elif vtype == "param_in":
            param = v.get("parameter") or v.get("target")
            r = check_domain(domains, param, params.get(param))
            res["actual"] = params.get(param)
            res["verdict"] = "pass" if r["verdict"] == "pass" else "fail"
            res["domain"] = r
        elif vtype == "resource_available":
            eq = v.get("equipment_id") or v.get("target")
            r = next((x for x in eq_reports if x["equipment_id"] == eq), None)
            res["actual"] = r["status"] if r else "not_required_or_unknown"
            res["verdict"] = "pass" if r and r["status"] == "available" else "fail"
        elif vtype == "param_count" or vtype == "count_geq":
            res["actual"] = len(params)
            res["verdict"] = "pass" if (limit is not None and len(params) >= limit) else "fail"
        elif vtype == "risk_mitigation_required":
            missing = [r.get("id") or r.get("risk") for r in (plan.get("risks") or []) if not r.get("mitigation")]
            res["actual"] = missing
            res["verdict"] = "pass" if not missing else "fail"
        else:
            res["verdict"] = "not_evaluated"
            res["note"] = "unsupported validation type; evaluate manually and record the arithmetic"
        if res["verdict"] == "fail":
            out["blockers"].append(f"required validation {vid} ({vtype}) failed")
        val_results.append(res)

    # ---------------- risks ----------------
    risks = plan.get("risks") or []
    risk_rows = []
    for i, r in enumerate(risks, 1):
        row = {"id": r.get("id") or f"R{i}", "risk": r.get("risk") or r.get("description") or "",
               "severity": r.get("severity", ""), "likelihood": r.get("likelihood", ""),
               "mitigation": r.get("mitigation", ""), "trigger": r.get("trigger", ""),
               "fallback": r.get("fallback", ""), "escalation": r.get("escalation", ""),
               "source_ref": r.get("source_ref", "")}
        gaps = [k for k in ("mitigation", "trigger", "fallback") if not str(row[k]).strip()]
        row["gaps"] = gaps
        if gaps:
            out["conditions"].append(f"risk {row['id']} missing {','.join(gaps)}")
        if str(row["severity"]).lower() in ("high", "critical") and "fallback" in gaps:
            out["blockers"].append(f"high-severity risk {row['id']} has no fallback")
        risk_rows.append(row)
    if not risks:
        out["conditions"].append("no risks listed for this plan (not assumed risk-free)")

    # ---------------- controls & variables ----------------
    controls = plan.get("control_groups") or []
    ctrl_rows = []
    for i, g in enumerate(controls, 1):
        if isinstance(g, str):
            g = {"name": g, "present": None}
        present = g.get("present", None)
        ctrl_rows.append({"id": g.get("id") or f"C{i}", "name": g.get("name", ""), "present": present,
                          "matches": g.get("matches", ""), "source_ref": g.get("source_ref", "")})
        if present is False:
            out["conditions"].append(f"control '{g.get('name', '')}' declared absent")
    if not controls:
        out["conditions"].append("control groups not specified")
    variables = plan.get("variables") or {}
    for vk in ("independent", "dependent", "controlled"):
        if not (variables.get(vk) or []):
            out["conditions"].append(f"variables.{vk} not specified")
    out["checks"]["controls"] = {"groups": ctrl_rows, "variables": variables,
                                 "decision_criteria": plan.get("decision_criteria") or []}

    # ---------------- ethics summary ----------------
    out["checks"]["ethics"] = {
        "required_approvals": required_approvals, "approval_status": approval_status,
        "approval_lead_days": approval_lead, "hazardous_reagents": hazards,
        "personal_data": personal_data, "human": needs_irb, "animal": needs_animal,
        "source_ref": eth.get("source_ref", ""),
        "verdict": ("not_applicable" if not required_approvals else
                    ("pass" if approval_status == "approved" else
                     ("unknown" if ethics_unknown else "conditional"))),
    }
    out["checks"]["missing_info"] = plan.get("missing_info") or []
    for m in plan.get("missing_info") or []:
        out["conditions"].append(f"plan missing info: {m}")
    out["checks"]["required_validation"] = val_results

    # ---------------- verdict ----------------
    hard_blockers = len(out["blockers"]) > 0
    unknown_critical = (not cost_known and limit is not None) or \
                       (sample_check.get("verdict") == "incomplete") or \
                       (not items and not (plan.get("steps") or []))
    if hard_blockers:
        verdict = "infeasible"
    elif unknown_critical:
        verdict = "not_assessable"
    elif out["conditions"]:
        verdict = "conditionally_feasible"
    else:
        verdict = "feasible"
    out["verdict"] = verdict
    out["score_hint"] = {"total_cost": round(cost_total, 2) if cost_known else None,
                         "total_days": total_days, "sample_usable": None if usable is None else round(usable, 2),
                         "blockers": len(out["blockers"]), "conditions": len(out["conditions"])}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    work = Path(args.work)
    analysis = read_json(work / "analysis.json", None)
    if analysis is None:
        print("ERROR: work/analysis.json missing. Build it from the case materials first "
              "(see reference/analysis_schema.md and templates/analysis.template.json).")
        return 2
    plans = analysis.get("plans") or []
    if not plans:
        print("ERROR: analysis.json has no plans[]; nothing to evaluate.")
        return 2
    contracts = analysis.get("contracts") or {}
    currency = analysis.get("currency") or ""
    results = [evaluate_plan(p, contracts, currency) for p in plans]
    ranking = []
    for r in results:
        h = r.get("score_hint", {})
        ranking.append({"plan_id": r["plan_id"], "verdict": r["verdict"],
                        "total_cost": h.get("total_cost"), "total_days": h.get("total_days"),
                        "blockers": h.get("blockers"), "conditions": h.get("conditions")})
    feasible = [r for r in results if r["verdict"] == "feasible"]
    conditional = [r for r in results if r["verdict"] == "conditionally_feasible"]
    recommended = feasible or conditional
    recommended_sorted = sorted(recommended, key=lambda r: (
        (r.get("score_hint", {}).get("total_cost") if r.get("score_hint", {}).get("total_cost") is not None else 1e18),
        r.get("score_hint", {}).get("total_days") or 1e18))
    out = {
        "case_id": analysis.get("case_id"),
        "generated_by": "calc_checks.py",
        "plans": results,
        "ranking": ranking,
        "recommended_order": [r["plan_id"] for r in recommended_sorted],
        "complete_plan_versions": [p.get("version") or p.get("plan_id") for p in plans],
    }
    write_json(work / "calculations.json", out)

    print(f"PLANS_EVALUATED: {len(results)}")
    for r in results:
        h = r.get("score_hint", {})
        print(f"- {r['plan_id']} [{r.get('version')}] verdict={r['verdict']} "
              f"cost={h.get('total_cost')} days={h.get('total_days')} samples_usable={h.get('sample_usable')} "
              f"blockers={h.get('blockers')} conditions={h.get('conditions')}")
        for b in r["blockers"][:6]:
            print(f"    BLOCKER: {b}")
        for c in r["conditions"][:6]:
            print(f"    CONDITION: {c}")
    print("RECOMMENDED_ORDER:", out["recommended_order"])
    print(f"WROTE: {work / 'calculations.json'}")
    print("NEXT: fill work/feasibility_review.json with verdicts, evidence and calculations; run validate_review.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
