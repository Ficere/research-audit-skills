#!/usr/bin/env python3
"""Deterministic re-computation of cost, duration, samples, parameter domains and validations.

Usage:
    python3 scripts/recompute.py --work /app/work

Reads work/contracts.json and work/plans.json (and work/final_plan.json when present),
writes work/calculations.json. Every number comes from the case contracts / plan fields:
  cost_total      = sum(qty * contract unit_price)   (contract price is authoritative; listed
                    plan price mismatches are reported as price_mismatch)
  duration_days   = critical_path(steps) + max(material lead time, ethics approval lead time)
                    + max(equipment booking wait)   (conservative lower bound; formula recorded)
  samples         = required vs available (shortage = max(0, required - available))
  domains         = min/max/allowed checks per parameter
  equipment caps  = max_*/min_* limits from resource contracts matched to plan parameters
  validations     = rule-by-rule evaluation (budget_leq, time_leq, samples_geq, param_in,
                    param_leq/param_geq, equipment_available, ethics_approved, lead_time_leq;
                    generic parameter+operator; unknown -> passed=None + manual note)
Nothing is guessed: unknown/missing inputs are recorded as such in `notes`.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

OPS = {
    ">=": lambda a, b: a >= b, "<=": lambda a, b: a <= b, ">": lambda a, b: a > b,
    "<": lambda a, b: a < b, "==": lambda a, b: a == b, "=": lambda a, b: a == b,
    "!=": lambda a, b: a != b, "geq": lambda a, b: a >= b, "leq": lambda a, b: a <= b,
    "gt": lambda a, b: a > b, "lt": lambda a, b: a < b, "eq": lambda a, b: a == b,
    ">=": lambda a, b: a >= b,
}


def norm_item(s: str) -> str:
    return re.sub(r"[\s_\-]+", " ", str(s or "").strip().lower())


def match_item(name: str, prices: list[dict]) -> dict | None:
    n = norm_item(name)
    if not n:
        return None
    best = None
    for p in prices:
        pn = norm_item(p.get("item"))
        if not pn:
            continue
        if n == pn:
            return p
        if n in pn or pn in n:
            if best is None or len(pn) > len(norm_item(best.get("item"))):
                best = p
    return best


def eq_match(eid: str, resources: list[dict]) -> dict | None:
    if not eid:
        return None
    n = norm_item(eid)
    for r in resources:
        if norm_item(r.get("equipment_id")) == n or norm_item(r.get("name")) == n:
            return r
    for r in resources:
        if n and (n in norm_item(r.get("equipment_id")) or n in norm_item(r.get("name"))):
            return r
    return None


def critical_path(steps: list[dict]) -> dict:
    """Longest path in days over steps (depends_on DAG). Explicit start_day/end_day wins."""
    if not steps:
        return {"days": 0.0, "method": "no_steps", "order": [], "notes": []}
    notes = []
    if all(s.get("start_day") is not None and s.get("end_day") is not None for s in steps):
        lo = min(float(s["start_day"]) for s in steps)
        hi = max(float(s["end_day"]) for s in steps)
        return {"days": hi - lo, "method": "explicit_start_end_day", "order": [s["id"] for s in steps],
                "notes": notes}
    by_id = {str(s["id"]): s for s in steps}
    missing = []
    for s in steps:
        for d in s.get("depends_on") or []:
            if str(d) not in by_id:
                missing.append((s["id"], d))
    if missing:
        notes.append(f"depends_on references unknown step ids: {missing} (ignored)")
    memo: dict[str, float] = {}
    visiting: set[str] = set()

    def longest(sid: str) -> float:
        if sid in memo:
            return memo[sid]
        if sid in visiting:
            notes.append(f"cycle detected at {sid}; treated as 0")
            return 0.0
        visiting.add(sid)
        s = by_id[sid]
        deps = [str(d) for d in (s.get("depends_on") or []) if str(d) in by_id and not str(d).startswith(f"{sid}=")]
        base = max((longest(d) for d in deps), default=0.0)
        val = base + float(s.get("duration_days") or 0)
        visiting.discard(sid)
        memo[sid] = val
        return val

    days = max(longest(str(s["id"])) for s in steps)
    return {"days": days, "method": "longest_path_dag", "per_step_end": {k: round(v, 4) for k, v in memo.items()},
            "notes": notes}


def compute_plan(plan: dict, contracts: dict) -> dict:
    resources = contracts.get("resources") or []
    prices = contracts.get("price_contracts") or []
    budget = contracts.get("budget") or {}
    deadline = contracts.get("deadline") or {}
    domains = contracts.get("parameter_domains") or []
    notes = []
    # ---- line items / cost
    items_detail = []
    cost_total = 0.0
    lead_max = 0.0
    for it in plan.get("line_items") or []:
        qty = float(it.get("qty") or 0)
        listed_price = it.get("unit_price")
        listed_lead = it.get("lead_time_days")
        cp = match_item(it.get("item", ""), prices)
        if cp is not None:
            price = float(cp.get("unit_price") or 0)
            lead = float(cp.get("lead_time_days") or 0)
            currency = cp.get("currency") or it.get("currency") or ""
            ref = cp.get("source_ref") or ""
            match = "contract"
        else:
            price = float(listed_price or 0)
            lead = float(listed_lead or 0)
            currency = it.get("currency") or ""
            ref = it.get("source_ref") or ""
            match = "plan_only"
            notes.append(f"line item {it.get('item')!r} has no price contract match; used plan price")
        subtotal = qty * price
        cost_total += subtotal
        if qty > 0:
            lead_max = max(lead_max, lead)
        price_mismatch = None
        if cp is not None and listed_price is not None and abs(float(listed_price) - price) > 1e-6:
            price_mismatch = {"list": listed_price, "contract": price}
            notes.append(f"line item {it.get('item')!r}: listed unit_price {listed_price} != contract {price}")
        items_detail.append({"item": it.get("item"), "qty": qty, "spec": it.get("spec", ""),
                             "unit_price_listed": listed_price, "unit_price_used": price,
                             "currency": currency, "subtotal": subtotal, "lead_time_days": lead,
                             "lead_time_listed": listed_lead, "match": match, "contract_ref": ref,
                             "price_mismatch": price_mismatch,
                             "contract_lead_mismatch": (None if cp is None or listed_lead is None or
                                                        abs(float(listed_lead) - lead) < 1e-6 else
                                                        {"list": listed_lead, "contract": lead})})
    budget_limit = budget.get("limit")
    budget_within = (cost_total <= float(budget_limit)) if budget_limit is not None else None
    # ---- equipment/booking
    used_eq = []
    for s in plan.get("steps") or []:
        eid = s.get("equipment_id") or ""
        if not eid:
            continue
        r = eq_match(eid, resources)
        if r is None:
            used_eq.append({"equipment_id": eid, "step": s.get("id"), "status": "not_in_contract",
                            "booking_wait_days": 0.0, "match": None})
            notes.append(f"step {s.get('id')} uses equipment {eid!r} not found in resource contracts")
        else:
            used_eq.append({"equipment_id": r.get("equipment_id"), "name": r.get("name"),
                            "step": s.get("id"), "status": r.get("status"),
                            "booking_wait_days": float(r.get("booking_wait_days") or 0),
                            "source_ref": r.get("source_ref"), "match": r, "limit_spec": r.get("limits") or {}})
    # unique by equipment id (keep max wait)
    eq_unique: dict[str, dict] = {}
    for u in used_eq:
        k = str(u["equipment_id"])
        if k not in eq_unique:
            eq_unique[k] = dict(u)
        else:
            eq_unique[k]["booking_wait_days"] = max(eq_unique[k]["booking_wait_days"], u["booking_wait_days"])
    booking_wait_max = max([u["booking_wait_days"] for u in eq_unique.values()], default=0.0)
    unavailable = [u["equipment_id"] for u in eq_unique.values()
                   if str(u.get("status", "")).lower() in ("missing", "unavailable", "not_available",
                                                          "not specified", "unknown", "absent")]
    # ---- ethics / approval
    ethics = plan.get("ethics") if isinstance(plan.get("ethics"), dict) else {}
    approval_status = str(ethics.get("approval_status", "not_specified")).lower()
    approval_lead = 0.0
    if approval_status not in ("approved", "not_required", "not applicable", "not_applicable", "exempt", ""):
        approval_lead = float(ethics.get("approval_lead_days") or 0)
    involves = {k: bool(ethics.get(k)) for k in ("humans", "human_samples", "animals", "personal_data",
                                                 "dangerous_reagents", "biological_material")
                if k in ethics}
    needs_review = any(v for k, v in involves.items() if k in ("humans", "human_samples", "animals",
                                                                "personal_data", "dangerous_reagents"))
    ethics_ok = True
    if needs_review and approval_status in ("not_mentioned", "not_specified", "pending", "required",
                                            "submitted", "in_review", ""):
        ethics_ok = None if approval_status in ("pending", "submitted", "in_review") else False
    # ---- steps / duration
    steps = plan.get("steps") or []
    cp = critical_path(steps)
    cp_days = float(cp["days"])
    duration = cp_days + max(lead_max, approval_lead) + booking_wait_max
    window = deadline.get("window_days")
    time_within = (duration <= float(window)) if window is not None else None
    # ---- samples
    samples = plan.get("samples") or {}
    req = samples.get("required")
    av = samples.get("available")
    shortage = None
    if req is not None and av is not None:
        shortage = max(0.0, float(req) - float(av))
    # ---- parameters vs domains
    params = plan.get("parameters") or {}
    domain_checks = []
    for d in domains:
        name = d["parameter"]
        v = params.get(name)
        status = "ok"
        if v is None:
            status = "missing_value"
        else:
            try:
                fv = float(v)
                if d.get("min") is not None and fv < float(d["min"]):
                    status = "out_of_domain"
                if d.get("max") is not None and fv > float(d["max"]):
                    status = "out_of_domain"
            except (TypeError, ValueError):
                fv = v
            if d.get("allowed") is not None and v not in d["allowed"]:
                status = "out_of_domain"
        domain_checks.append({"parameter": name, "value": v, "min": d.get("min"), "max": d.get("max"),
                              "allowed": d.get("allowed"), "unit": d.get("unit", ""), "status": status,
                              "domain_ref": d.get("source_ref", "")})
    extra_params = [k for k in params if k not in {d["parameter"] for d in domains}]
    if extra_params:
        notes.append(f"parameters without a domain: {extra_params}")
    # ---- equipment capability checks (max_*/min_* limits vs plan parameters)
    cap_checks = []
    for eid, u in eq_unique.items():
        spec = (u.get("match") or {}).get("limits") or {}
        for lim_key, lim_val in spec.items():
            if lim_val is None:
                continue
            lk = str(lim_key).lower()
            m = re.match(r"^(max|min)_(.+)$", lk)
            if m:
                kind, base = m.group(1), m.group(2)
            elif lk.endswith("_max"):
                kind, base = "max", lk[:-4]
            elif lk.endswith("_min"):
                kind, base = "min", lk[:-4]
            else:
                continue
            base_norm = base.replace("_", "")
            cand = None
            for pname, pval in params.items():
                pn = str(pname).lower()
                if pn == base or pn.replace("_", "") == base_norm or base_norm in pn.replace("_", ""):
                    cand = (pname, pval)
                    break
            if cand is None:
                continue
            pname, pval = cand
            try:
                fv = float(pval)
                lim = float(lim_val)
            except (TypeError, ValueError):
                continue
            ok = (fv <= lim) if kind == "max" else (fv >= lim)
            cap_checks.append({"equipment_id": eid, "limit": f"{kind}_{base}", "limit_value": lim,
                               "parameter": pname, "value": fv, "passed": ok,
                               "source_ref": u.get("source_ref", "")})
    # ---- negatives
    negatives = []
    if budget_within is False:
        negatives.append({"code": "budget_exceeded", "detail": f"cost {cost_total:g} > limit {budget_limit}",
                          "value": cost_total, "limit": float(budget_limit)})
    if time_within is False:
        negatives.append({"code": "duration_exceeded", "detail": f"duration {duration:g} d > window {window} d",
                          "value": duration, "limit": float(window)})
    if shortage is not None and shortage > 0:
        negatives.append({"code": "samples_shortage", "detail": f"required {req} > available {av}",
                          "value": shortage})
    for d in domain_checks:
        if d["status"] == "out_of_domain":
            negatives.append({"code": "param_out_of_domain", "parameter": d["parameter"], "value": d["value"],
                              "detail": f"{d['parameter']}={d['value']} not in domain "
                                        f"{d['min']}..{d['max']} allowed={d['allowed']}"})
        elif d["status"] == "missing_value":
            negatives.append({"code": "param_missing", "parameter": d["parameter"],
                              "detail": f"{d['parameter']} has no value"})
    for c in cap_checks:
        if not c["passed"]:
            negatives.append({"code": "equipment_limit_exceeded", "parameter": c["parameter"],
                              "value": c["value"], "limit": c["limit_value"],
                              "detail": f"{c['equipment_id']} {c['limit']}={c['limit_value']} but "
                                        f"{c['parameter']}={c['value']}"})
    for eid in unavailable:
        negatives.append({"code": "equipment_unavailable", "equipment_id": eid,
                          "detail": f"{eid} status is not available"})
    if ethics_ok is False:
        negatives.append({"code": "ethics_unaddressed",
                          "detail": f"ethics approval status {approval_status!r} while review required "
                                    f"({involves and [k for k, v in involves.items() if v]})"})
    conditions = []
    if ethics_ok is None:
        conditions.append({"code": "ethics_pending", "detail": f"approval status {approval_status!r}; "
                          f"lead {approval_lead:g} d included in duration"})
    for u in eq_unique.values():
        st = str(u.get("status", "")).lower()
        if st in ("external", "purchase", "to_book", "booked", "shared"):
            conditions.append({"code": "equipment_condition", "equipment_id": u["equipment_id"],
                               "detail": f"status {st}; booking wait {u['booking_wait_days']:g} d"})
    cond_missing = [u["equipment_id"] for u in eq_unique.values()
                    if str(u.get("status", "")).lower() in ("not_specified", "unknown", "")]
    if cond_missing:
        conditions.append({"code": "equipment_status_unknown", "equipment_ids": cond_missing,
                           "detail": "resource status not specified"})
    calc = {
        "plan_id": plan.get("plan_id") or plan.get("id"),
        "version": plan.get("version", ""),
        "cost_total": cost_total,
        "currency": budget.get("currency") or next((i["currency"] for i in items_detail if i["currency"]), ""),
        "budget_limit": budget_limit, "budget_delta": (float(budget_limit) - cost_total) if budget_limit is not None else None,
        "budget_within": budget_within,
        "items": items_detail,
        "lead_time_max_days": lead_max,
        "critical_path_days": cp_days,
        "critical_path_method": cp["method"],
        "critical_path_notes": cp.get("notes", []),
        "per_step_end": cp.get("per_step_end", {}),
        "approval_lead_days": approval_lead,
        "approval_status": approval_status,
        "booking_wait_days": booking_wait_max,
        "booking_wait_by_equipment": {k: v["booking_wait_days"] for k, v in eq_unique.items()},
        "duration_days": duration,
        "duration_formula": "critical_path + max(material lead time, ethics approval lead) + max(equipment booking wait)",
        "window_days": window,
        "time_within": time_within,
        "samples": {"required": req, "available": av, "shortage": shortage,
                    "unit": samples.get("unit", "")},
        "domain_checks": domain_checks,
        "capability_checks": cap_checks,
        "equipment_used": [{k: (v if k != "match" else None) for k, v in u.items()} for u in used_eq],
        "unavailable_equipment": unavailable,
        "ethics": {"flags": involves, "approval_status": approval_status,
                   "approval_lead_days": approval_lead, "ok": ethics_ok},
        "negatives": negatives,
        "conditions": conditions,
        "notes": notes,
        "parameters": params,
        "step_count": len(steps), "line_item_count": len(items_detail),
    }
    return calc


def evaluate_rules(contracts: dict, calc: dict, plan: dict) -> list[dict]:
    budget = contracts.get("budget") or {}
    deadline = contracts.get("deadline") or {}
    domains = {d["parameter"]: d for d in (contracts.get("parameter_domains") or [])}
    params = plan.get("parameters") or {}
    out = []

    def result(rule, passed, computed, detail, formula=""):
        out.append({"id": rule.get("id"), "type": rule.get("type"), "parameter": rule.get("parameter") or "",
                    "limit": rule.get("limit"), "operator": rule.get("operator") or "",
                    "passed": passed, "computed": computed, "detail": detail, "formula": formula,
                    "source_ref": rule.get("source_ref") or ""})

    for rule in contracts.get("required_validation") or []:
        t = str(rule.get("type") or "").lower().replace("-", "_").replace(" ", "_")
        lim = rule.get("limit")
        param = rule.get("parameter") or ""
        op = str(rule.get("operator") or "").lower()
        raw = rule.get("raw") or {}
        if t in ("budget_leq", "budget_within", "cost_leq", "budget"):
            limit = lim if lim is not None else budget.get("limit")
            passed = None if limit is None else calc["cost_total"] <= float(limit)
            result(rule, passed, calc["cost_total"], f"cost {calc['cost_total']:g} <= {limit}",
                   "sum(qty*contract_unit_price)")
        elif t in ("time_leq", "duration_leq", "time_within", "deadline", "within_window", "time"):
            limit = lim if lim is not None else deadline.get("window_days")
            passed = None if limit is None else calc["duration_days"] <= float(limit)
            result(rule, passed, calc["duration_days"], f"duration {calc['duration_days']:g} d <= {limit} d",
                   calc.get("duration_formula", ""))
        elif t in ("samples_geq", "samples_available_geq", "sample_size_geq", "samples"):
            avail = calc["samples"].get("available")
            limit = lim if lim is not None else raw.get("min")
            passed = None if (avail is None or limit is None) else float(avail) >= float(limit)
            extra = ""
            short = calc["samples"].get("shortage")
            if short and short > 0:
                passed = False
                extra = f"; shortage {short:g} (required {calc['samples'].get('required')})"
            result(rule, passed, avail, f"available samples {avail} >= {limit}{extra}")
        elif t in ("samples_required_leq_available", "samples_enough", "samples_within"):
            short = calc["samples"].get("shortage")
            passed = None if short is None else short == 0
            result(rule, passed, calc["samples"].get("required"), f"required {calc['samples'].get('required')} "
                   f"<= available {calc['samples'].get('available')} (shortage {short})")
        elif t in ("param_in", "parameter_in", "param_in_domain", "param_range", "param_allowed"):
            d = domains.get(param)
            if d is None:
                result(rule, None, params.get(param), f"no domain defined for parameter {param!r}")
                continue
            chk = next((c for c in calc["domain_checks"] if c["parameter"] == param), None)
            passed = None if chk is None else chk["status"] == "ok"
            result(rule, passed, params.get(param), f"{param}={params.get(param)} in {d.get('min')}..{d.get('max')} "
                   f"allowed={d.get('allowed')} -> {chk['status'] if chk else '?'}")
        elif t in ("param_leq", "param_max", "param_geq", "param_min") or (param and op and lim is not None):
            if not param and raw.get("parameter"):
                param = raw["parameter"]
            name = param or raw.get("parameter") or ""
            val = params.get(name)
            if val is None:
                result(rule, None, None, f"parameter {name!r} missing from plan")
                continue
            limit = lim if lim is not None else raw.get("max", raw.get("min"))
            cmp_op = op or ("<=" if "leq" in t or "max" in t else ">=")
            fn = OPS.get(cmp_op)
            try:
                passed = fn(float(val), float(limit)) if fn else None
            except (TypeError, ValueError):
                passed = None
            result(rule, passed, val, f"{name}={val} {cmp_op} {limit}")
        elif t in ("equipment_available", "equipment_ok", "resources_available"):
            unavail = calc.get("unavailable_equipment") or []
            unknown = [c for c in calc.get("conditions", []) if c.get("code") == "equipment_status_unknown"]
            passed = (len(unavail) == 0) if not unknown else (False if unavail else None)
            result(rule, passed, unavail, f"unavailable={unavail}; unknown={[c.get('equipment_ids') for c in unknown]}")
        elif t in ("ethics_approved", "ethics_ok", "approval_ok"):
            ok = calc["ethics"].get("ok")
            result(rule, ok if ok is not None else None, calc["ethics"].get("approval_status"),
                   f"approval_status={calc['ethics'].get('approval_status')}")
        elif t in ("lead_time_leq", "lead_leq"):
            passed = None if lim is None else calc["lead_time_max_days"] <= float(lim)
            result(rule, passed, calc["lead_time_max_days"], f"lead {calc['lead_time_max_days']:g} <= {lim}")
        elif t in ("booking_wait_leq", "booking_leq"):
            passed = None if lim is None else calc["booking_wait_days"] <= float(lim)
            result(rule, passed, calc["booking_wait_days"], f"booking wait {calc['booking_wait_days']:g} <= {lim}")
        else:
            # generic: parameter + operator + limit anywhere in raw
            p2 = param or raw.get("parameter") or raw.get("param") or ""
            o2 = op or str(raw.get("operator") or raw.get("op") or "").lower()
            l2 = lim if lim is not None else raw.get("limit", raw.get("max", raw.get("threshold")))
            if p2 and o2 in OPS and l2 is not None and p2 in params:
                try:
                    passed = OPS[o2](float(params[p2]), float(l2))
                except (TypeError, ValueError):
                    passed = None
                result(rule, passed, params.get(p2), f"{p2}={params.get(p2)} {o2} {l2}")
            else:
                result(rule, None, None, "unrecognized rule type; manual verification required")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()
    work = Path(a.work)
    contracts = json.loads((work / "contracts.json").read_text(encoding="utf-8"))
    plans = json.loads((work / "plans.json").read_text(encoding="utf-8"))
    out = {"case_id": contracts.get("case_id"), "generated_by": "recompute.py",
           "contracts_digest": {
               "budget": contracts.get("budget", {}).get("limit"),
               "currency": contracts.get("budget", {}).get("currency"),
               "deadline": contracts.get("deadline", {}),
               "resources": [{"equipment_id": r["equipment_id"], "status": r["status"],
                              "booking_wait_days": r["booking_wait_days"], "limits": r["limits"]}
                             for r in contracts.get("resources", [])],
               "price_contracts": [{"item": p["item"], "unit_price": p["unit_price"],
                                    "lead_time_days": p["lead_time_days"], "spec": p["spec"]}
                                   for p in contracts.get("price_contracts", [])],
               "parameter_domains": contracts.get("parameter_domains", []),
               "required_validation": contracts.get("required_validation", []),
               "notes": contracts.get("notes", []),
           },
           "candidates": {}, "validations": {}, "final_plan": None}
    for c in plans.get("candidates", []):
        calc = compute_plan(c, contracts)
        rules = evaluate_rules(contracts, calc, c)
        calc["validation_results"] = rules
        failed = [r["id"] for r in rules if r["passed"] is False]
        unverified = [r["id"] for r in rules if r["passed"] is None]
        calc["failed_validations"] = failed
        calc["unverified_validations"] = unverified
        calc["viable"] = (len(calc["negatives"]) == 0 and not failed and not unverified)
        out["candidates"][c["plan_id"]] = calc
        out["validations"][c["plan_id"]] = rules
    fp = work / "final_plan.json"
    if fp.is_file():
        try:
            final = json.loads(fp.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            final = None
        if isinstance(final, dict):
            calc = compute_plan(final, contracts)
            rules = evaluate_rules(contracts, calc, final)
            calc["validation_results"] = rules
            calc["failed_validations"] = [r["id"] for r in rules if r["passed"] is False]
            calc["unverified_validations"] = [r["id"] for r in rules if r["passed"] is None]
            out["final_plan"] = calc
            out["validations"]["final_plan"] = rules
    (work / "calculations.json").write_text(json.dumps(out, ensure_ascii=False, indent=1),
                                            encoding="utf-8")
    if not a.quiet:
        for pid, c in out["candidates"].items():
            print(f"{pid}{'/' + c['version'] if c.get('version') else ''}: cost={c['cost_total']:g} "
                  f"budget_ok={c['budget_within']} dur={c['duration_days']:g}d (cp={c['critical_path_days']:g}, "
                  f"lead={c['lead_time_max_days']:g}, approval={c['approval_lead_days']:g}, booking={c['booking_wait_days']:g}) "
                  f"time_ok={c['time_within']} samples={c['samples']} negatives={[n['code'] for n in c['negatives']]} "
                  f"failed_rules={c['failed_validations']} viable={c['viable']}")
        if out["final_plan"]:
            f = out["final_plan"]
            print(f"FINAL: cost={f['cost_total']:g} dur={f['duration_days']:g}d samples={f['samples']} "
                  f"negatives={[n['code'] for n in f['negatives']]} failed_rules={f['failed_validations']} "
                  f"unverified={f['unverified_validations']}")
        print("wrote", work / "calculations.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
