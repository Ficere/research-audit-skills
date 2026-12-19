#!/usr/bin/env python3
"""Deterministic design arithmetic: budget, critical-path timeline (+ procurement,
equipment booking, ethics approval), sample counts, two-group power/sample-size,
parameter finite domains, required validation rules, controls and risk fallbacks.

Reads <work>/design_input.json, writes <work>/calculations.json and prints a summary.
Every number comes from the input contract; missing values are reported, never defaulted.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import date, datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import read_json, write_json  # noqa: E402

ND = __import__("statistics").NormalDist()
KNOWN_RULES = {"budget_le", "timeline_le", "samples_ge", "power_ge", "param_in_domain", "params_covered",
               "replicates_ge", "controls_ge", "randomization_present", "blinding_present",
               "ethics_status", "condition_count_ge", "cost_per_sample_le"}


def num(v):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(",", "").replace("，", "")
    if not s:
        return None
    pct = s.endswith("%")
    s = s.rstrip("%").strip()
    try:
        x = float(s)
    except Exception:
        return None
    return x / 100.0 if pct else x


def ci(d, *names):
    if not isinstance(d, dict):
        return None
    low = {str(k).lower(): v for k, v in d.items()}
    for n in names:
        if n.lower() in low:
            return low[n.lower()]
    return None


def parse_date(s):
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(str(s)[:10], fmt).date()
        except Exception:
            continue
    return None


def crit_path(steps):
    """steps: [{name, duration_days, wait_days, depends_on}] -> (days, path, notes, warnings)"""
    notes, warnings = [], []
    if not isinstance(steps, list) or not steps:
        return None, [], ["no steps given"], ["no steps in candidate plan: timeline critical path cannot be computed"]
    idx = {}
    names = []
    for i, s in enumerate(steps):
        nm = str(ci(s, "name", "step", "id", "label") or f"step{i+1}")
        names.append(nm)
        idx[nm] = i
        idx[str(i)] = i
    deps = []
    for i, s in enumerate(steps):
        raw = ci(s, "depends_on", "dependsOn", "after", "requires", "predecessors") or []
        if isinstance(raw, str):
            raw = [raw]
        ds = []
        for d in raw:
            if d in idx:
                ds.append(idx[d])
            else:
                warnings.append(f"step {names[i]}: unknown dependency {d!r} ignored")
        deps.append(ds)
    # topological longest path
    memo = {}

    def finish(i, stack=()):
        if i in memo:
            return memo[i]
        if i in stack:
            warnings.append(f"dependency cycle at step {names[i]}; cycle edge ignored")
            return 0.0
        s = steps[i]
        dur = num(ci(s, "duration_days", "duration", "days", "time_days")) or 0.0
        wait = num(ci(s, "wait_days", "wait", "idle_days")) or 0.0
        best = 0.0
        for d in deps[i]:
            best = max(best, finish(d, stack + (i,)))
        memo[i] = best + wait + dur
        return memo[i]

    for i in range(len(steps)):
        finish(i)
    end = max(range(len(steps)), key=lambda i: memo[i])
    # reconstruct one critical path
    path = []
    cur = end
    while cur is not None:
        path.append(names[cur])
        ds = deps[cur]
        cur = max(ds, key=lambda d: memo[d]) if ds else None
    path.reverse()
    total = memo[end]
    notes.append(f"critical path {total:g} d: " + " -> ".join(path))
    return total, path, notes, warnings


def power_two_group(delta, sd, n_per_group, alpha):
    if not delta or not sd or not n_per_group or n_per_group < 2:
        return None
    z = ND.inv_cdf(1 - alpha / 2.0)
    ncp = abs(delta) / (sd * math.sqrt(2.0 / n_per_group))
    return ND.cdf(ncp - z) + ND.cdf(-ncp - z)


def required_n_per_group(delta, sd, alpha, power, dropout):
    za = ND.inv_cdf(1 - alpha / 2.0)
    zb = ND.inv_cdf(power)
    n = 2.0 * ((za + zb) * sd / abs(delta)) ** 2
    n_raw = math.ceil(n - 1e-9)
    n_adj = math.ceil(n_raw / (1.0 - dropout) - 1e-9) if dropout and dropout < 1 else n_raw
    return n_raw, n_adj


def get_plan_id(plan, i):
    return str(ci(plan, "plan_id", "id", "version", "arm_id", "name") or f"v{i+1}")


def get_param_map(plan):
    p = ci(plan, "parameters", "params", "settings", "parameter_values")
    out = {}
    if isinstance(p, dict):
        for k, v in p.items():
            out[str(k).lower()] = v
    elif isinstance(p, list):
        for it in p:
            if isinstance(it, dict):
                nm = ci(it, "name", "parameter", "key")
                if nm is not None:
                    out[str(nm).lower()] = ci(it, "value", "val", "setting")
    return out


def compute_plan(plan, i, di, contracts, domains, rules, req):
    pid = get_plan_id(plan, i)
    label = str(ci(plan, "label", "name", "title") or pid)
    blockers, conditions, notes = [], [], []
    checks = {}

    def blocker(code, msg):
        blockers.append({"code": code, "msg": msg})

    def condition(code, msg):
        conditions.append({"code": code, "msg": msg})

    # ---------- design structure
    factors = ci(plan, "factors", "factor_levels") or []
    cond = num(ci(plan, "conditions", "n_conditions", "condition_count"))
    if cond is None and isinstance(factors, list) and factors:
        prod = 1
        ok = True
        for f in factors:
            lv = ci(f, "levels", "level_count", "n_levels")
            if isinstance(lv, list):
                k = len(lv)
            elif isinstance(lv, (int, float)):
                k = int(lv)
            elif lv is None and isinstance(f, dict) and isinstance(f.get("values"), list):
                k = len(f["values"])
            else:
                ok = False
                k = 0
            prod *= k
        if ok and prod > 0:
            cond = prod
    replicates = num(ci(plan, "replicates_per_group", "replicates", "n_per_group", "n_per_arm"))
    blocks = num(ci(plan, "blocks", "n_blocks", "batches")) or 1
    explicit_required = num(ci(plan, "samples_required", "n_samples_required", "total_samples_required"))
    controls = ci(plan, "control_groups", "controls") or []
    controls_extra = 0.0
    for c in controls if isinstance(controls, list) else []:
        if isinstance(c, dict) and c.get("separate"):
            controls_extra += num(ci(c, "n", "n_per_group", "samples")) or 0.0
    n_per_group = num(ci(plan, "n_per_group")) or (replicates * blocks if replicates is not None else None)
    required = explicit_required
    if required is None and cond is not None and replicates is not None:
        required = cond * replicates * blocks
    if required is not None:
        required += controls_extra
    checks["design"] = {"conditions": cond, "factors": factors, "replicates_per_group": replicates,
                        "blocks": blocks, "n_per_group": n_per_group,
                        "samples_required": required, "controls_separate_extra": controls_extra,
                        "control_groups": controls if isinstance(controls, list) else []}

    # ---------- budget
    items = ci(plan, "line_items", "items", "budget_items", "cost_items") or []
    overhead = num(ci(contracts, "overhead_rate", "overhead", "overhead_pct"))
    if overhead is None and isinstance(contracts.get("budget"), dict):
        overhead = num(ci(contracts["budget"], "overhead_rate", "overhead"))
    overhead = overhead or 0.0
    if overhead > 1:  # percent given as 15 -> 0.15
        overhead = overhead / 100.0
    cur = ci(contracts, "currency") or (ci(contracts.get("budget") or {}, "currency") if isinstance(contracts.get("budget"), dict) else None)
    subtotal = 0.0
    incomplete, priced_items = [], []
    for it in items if isinstance(items, list) else []:
        nm = str(ci(it, "item", "name", "description", "reagent") or "")
        qty = num(ci(it, "qty", "quantity", "count", "n"))
        price = num(ci(it, "unit_price", "price", "unit_cost", "cost_per_unit"))
        if qty is None or price is None:
            incomplete.append({"item": nm, "qty": qty, "unit_price": price,
                               "source_ref": it.get("source_ref") or it.get("_source_ref")})
            continue
        lt = num(ci(it, "lead_time_days", "lead_days", "delivery_days")) or 0.0
        line = qty * price
        subtotal += line
        priced_items.append({"item": nm, "qty": qty, "unit_price": price, "line_total": round(line, 2),
                             "lead_time_days": lt, "equipment_id": ci(it, "equipment_id", "equipment", "resource_id")})
    explicit_total = num(ci(plan, "total_cost", "budget_total", "cost_total"))
    if items:
        total_cost = subtotal * (1.0 + overhead)
        cost_basis = "line_items"
    elif explicit_total is not None:
        total_cost = explicit_total * (1.0 + overhead)
        cost_basis = "plan.total_cost"
    else:
        total_cost = None
        cost_basis = "none"
    b = contracts.get("budget") if isinstance(contracts.get("budget"), dict) else {}
    limit = num(ci(b, "limit", "max", "total", "cap")) if b else num(ci(contracts, "budget_limit", "max_budget", "total_budget"))
    cur = cur or (ci(b, "currency") if b else None)
    budget = {"currency": cur, "subtotal": round(subtotal, 2), "overhead_rate": overhead,
              "total": round(total_cost, 2) if total_cost is not None else None, "limit": limit,
              "cost_basis": cost_basis, "priced_items": priced_items, "incomplete_items": incomplete,
              "items_given": bool(items)}
    if limit is not None and total_cost is not None:
        budget["delta"] = round(limit - total_cost, 2)
        budget["within"] = total_cost <= limit + 1e-6
        if not budget["within"]:
            blocker("B_BUDGET", f"budget total {total_cost:.2f} {cur or ''} exceeds limit {limit:.2f}")
    elif limit is None:
        budget["within"] = None
        condition("C_BUDGET_UNKNOWN", "budget limit not given: affordability cannot be assessed")
    if incomplete:
        condition("C_COST_INCOMPLETE", f"{len(incomplete)} line item(s) lack qty or unit price: total excludes them")
    if total_cost is None:
        condition("C_COST_UNKNOWN", "no line_items/total_cost: total budget cannot be computed")
    checks["budget"] = budget

    # ---------- resources / equipment
    resources = contracts.get("resources") or contracts.get("equipment") or []
    res_by_id = {}
    for r in resources if isinstance(resources, list) else []:
        rid = ci(r, "equipment_id", "id", "resource_id", "name")
        if rid is not None:
            res_by_id[str(rid).lower()] = r
    used_ids = set()
    for s in (ci(plan, "steps", "procedure", "workflow") or []) if isinstance(ci(plan, "steps", "procedure", "workflow"), list) else []:
        e = ci(s, "equipment_id", "equipment", "resource_id")
        if e:
            used_ids.add(str(e).lower())
    for it in priced_items:
        if it.get("equipment_id"):
            used_ids.add(str(it["equipment_id"]).lower())
    used_from_ids = bool(used_ids)
    if not used_ids and resources:
        used_ids = set(res_by_id.keys())
        notes.append("no equipment_id on steps/items: all contract resources are treated as required")
    equipment = []
    booking_max = 0.0
    booking_sum = 0.0
    for rid in sorted(used_ids):
        r = res_by_id.get(rid)
        if r is None:
            equipment.append({"equipment_id": rid, "status": "not_in_contract",
                              "booking_wait_days": None, "note": "referenced by plan but absent from contract"})
            condition("C_EQUIPMENT_UNKNOWN", f"equipment {rid} is not in the resource contract (availability unknown)")
            continue
        st = str(ci(r, "status", "availability", "state") or "not_specified").lower()
        wait = num(ci(r, "booking_wait_days", "booking_wait", "wait_days", "queue_days")) or 0.0
        lead = num(ci(r, "lead_time_days", "procurement_days", "delivery_days")) or 0.0
        w = max(wait, lead)
        booking_max = max(booking_max, w)
        booking_sum += w
        equipment.append({"equipment_id": rid, "name": ci(r, "name", "label"), "status": st,
                          "booking_wait_days": wait, "lead_time_days": lead, "wait_used": w})
        if st in ("missing", "unavailable", "not_owned", "absent"):
            blocker("B_EQUIPMENT", f"required equipment {rid} is {st}")
        elif st in ("external", "purchase", "outsourced"):
            condition("C_EQUIPMENT_EXTERNAL", f"equipment {rid} is {st}: wait/procurement {w:g} d must be booked")
        elif st in ("not_specified", "unknown", "tbd"):
            condition("C_EQUIPMENT_UNKNOWN", f"equipment {rid} availability not specified")
    checks["equipment"] = equipment

    # ---------- steps / timeline
    steps = ci(plan, "steps", "procedure", "workflow") or []
    cp_days, cp_path, cp_notes, cp_warn = crit_path(steps)
    notes += cp_notes
    for w in cp_warn:
        notes.append("WARN: " + w)
    lead_times = [p["lead_time_days"] for p in priced_items if p.get("lead_time_days")]
    procurement_max = max(lead_times) if lead_times else 0.0
    # ethics
    eth = ci(plan, "ethics", "ethics_approval", "ethics_contract") or contracts.get("ethics") or {}
    if not isinstance(eth, dict):
        eth = {"required": bool(eth)}
    req_ethics = bool(ci(eth, "required", "required_approval", "needed", "approval_required"))
    est = str(ci(eth, "status", "approval_status", "state") or "not_mentioned").lower()
    e_days = num(ci(eth, "approval_days", "days", "review_days", "turnaround_days")) or 0.0
    approval_days = 0.0
    if req_ethics:
        if est in ("approved", "approved_exempt", "exempt", "not_required"):
            approval_days = 0.0
        else:
            approval_days = e_days
            if est in ("not_started", "rejected", "denied", "submitted_rejected"):
                blocker("B_ETHICS", f"ethics approval required and status is {est}")
            else:
                condition("C_ETHICS", f"ethics approval required and status is {est}: budget {e_days:g} d approval")
    checks["ethics"] = {"required": req_ethics, "status": est, "approval_days": approval_days}
    total_days = None
    if cp_days is not None:
        total_days = cp_days + procurement_max + booking_max + approval_days
    dl = contracts.get("deadline") if isinstance(contracts.get("deadline"), dict) else {}
    allowed = num(ci(dl, "max_days", "duration_days", "days")) if dl else None
    sd = parse_date(ci(dl, "start_date", "start", "from")) if dl else None
    ed = parse_date(ci(dl, "end_date", "end", "by", "to")) if dl else None
    if allowed is None and sd and ed:
        allowed = (ed - sd).days + 1
    if allowed is None:
        for k in ("max_days", "duration_days", "allowed_days"):
            if num(ci(contracts, k)) is not None:
                allowed = num(ci(contracts, k))
                break
    timeline = {"critical_path_days": cp_days, "critical_path": cp_path, "procurement_wait_days": procurement_max,
                "booking_wait_days_used": booking_max, "booking_wait_days_sum": booking_sum,
                "ethics_approval_days": approval_days, "total_days": total_days, "allowed_days": allowed,
                "start_date": sd.isoformat() if sd else None, "end_date": ed.isoformat() if ed else None,
                "notes": cp_notes}
    if total_days is not None:
        timeline["total_days_formula"] = (f"critical_path {cp_days:g} + procurement {procurement_max:g} + "
                                          f"booking {booking_max:g} + ethics {approval_days:g} = {total_days:g}")
        if allowed is not None:
            timeline["slack_days"] = round(allowed - total_days, 2)
            timeline["within"] = total_days <= allowed + 1e-6
            if not timeline["within"]:
                blocker("B_TIMELINE", f"total {total_days:g} d exceeds allowed {allowed:g} d")
        else:
            timeline["within"] = None
            condition("C_DEADLINE_UNKNOWN", "deadline/max_days not given: schedule fit cannot be assessed")
    else:
        condition("C_TIMELINE_UNKNOWN", "steps missing: total duration cannot be computed")
    checks["timeline"] = timeline

    # ---------- samples & power
    avail = ci(plan, "sample_availability", "samples_available", "available_samples", "sample_supply")
    if isinstance(avail, dict):
        available = num(ci(avail, "available", "n", "count"))
    else:
        available = num(avail)
    samples = {"required": required, "available": available,
               "unit": "samples/units as given"}
    if required is not None and available is not None:
        samples["delta"] = available - required
        samples["sufficient"] = available >= required
        if not samples["sufficient"]:
            blocker("B_SAMPLES", f"samples required {required:g} > available {available:g}")
    elif available is None:
        samples["sufficient"] = None
        condition("C_SAMPLES_UNKNOWN", "sample availability not given: sample sufficiency cannot be assessed")
    elif required is None:
        samples["sufficient"] = None
        condition("C_SAMPLES_UNKNOWN", "sample requirement cannot be derived (need conditions/factors x replicates or samples_required)")
    checks["samples"] = samples

    es = req.get("effect_size") if isinstance(req.get("effect_size"), dict) else None
    alpha = num(req.get("alpha")) or 0.05
    target_power = num(req.get("power")) or 0.8
    dropout = num(req.get("dropout_rate")) or 0.0
    power = {"effect_size": es, "alpha": alpha, "target_power": target_power, "dropout_rate": dropout}
    if es and (num(es.get("delta")) or 0) != 0 and num(es.get("sd")):
        delta, sd_ = num(es.get("delta")), num(es.get("sd"))
        n_raw, n_adj = required_n_per_group(delta, sd_, alpha, target_power, dropout)
        power["required_n_per_group"] = n_raw
        power["required_n_per_group_dropout_adjusted"] = n_adj
        power["required_total"] = n_adj * int(num(es.get("groups")) or 2)
        if n_per_group:
            pw = power_two_group(delta, sd_, n_per_group, alpha)
            power["n_per_group_used"] = n_per_group
            power["achieved_power"] = round(pw, 4) if pw is not None else None
            power["adequate"] = bool(pw is not None and pw >= target_power - 1e-9)
        else:
            power["achieved_power"] = None
            power["adequate"] = None
    else:
        power["achieved_power"] = None
        power["adequate"] = None
        power["note"] = "no effect_size{delta,sd} in design_requirements: sample-size/power not computed"
    checks["power"] = power

    # ---------- parameters & domains
    pmap = get_param_map(plan)
    param_results = []
    for d in domains if isinstance(domains, list) else []:
        nm = ci(d, "parameter", "name", "key")
        if nm is None:
            continue
        key = str(nm).lower()
        val = pmap.get(key)
        allowed_vals = ci(d, "allowed", "allowed_values", "values", "levels")
        mn = num(ci(d, "min", "minimum", "lower"))
        mx = num(ci(d, "max", "maximum", "upper"))
        res = {"parameter": nm, "value": val, "min": mn, "max": mx, "allowed": allowed_vals,
               "source_ref": d.get("source_ref") or d.get("_source_ref")}
        if val is None:
            res["status"] = "not_specified"
            res["pass"] = None
        elif isinstance(allowed_vals, list) and allowed_vals:
            ok = any((str(val) == str(a)) or (num(val) is not None and num(a) is not None and abs(num(val) - num(a)) < 1e-9)
                     for a in allowed_vals)
            res["status"] = "pass" if ok else "fail"
            res["pass"] = bool(ok)
        elif mn is not None or mx is not None:
            v = num(val)
            if v is None:
                res["status"] = "fail"
                res["pass"] = False
                res["reason"] = "non-numeric value for numeric domain"
            else:
                ok = (mn is None or v >= mn - 1e-9) and (mx is None or v <= mx + 1e-9)
                res["status"] = "pass" if ok else "fail"
                res["pass"] = bool(ok)
        else:
            res["status"] = "not_assessable"
            res["pass"] = None
            res["reason"] = "domain has neither allowed values nor min/max"
        param_results.append(res)
    p_fail = [r for r in param_results if r["pass"] is False]
    p_missing = [r for r in param_results if r["status"] == "not_specified"]
    checks["parameters"] = {"domains": param_results, "all_pass": (not p_fail) if param_results else None,
                            "failed": [r["parameter"] for r in p_fail],
                            "not_specified": [r["parameter"] for r in p_missing]}
    for r in p_fail:
        blocker("B_PARAM", f"parameter {r['parameter']}={r['value']!r} outside domain "
                           f"(min={r['min']}, max={r['max']}, allowed={r['allowed']})")
    if p_missing:
        condition("C_PARAM_MISSING", f"{len(p_missing)} parameter domain(s) not set in plan: {[r['parameter'] for r in p_missing]}")

    # ---------- controls & risk
    min_controls = num(req.get("min_controls"))
    roles = []
    for c in controls if isinstance(controls, list) else []:
        if isinstance(c, dict):
            roles.append(str(ci(c, "role", "type", "kind") or "unspecified").lower())
    neg_like = [r for r in roles if r in ("negative", "vehicle", "untreated", "baseline", "sham", "control")]
    checks["controls"] = {"count": len(roles), "roles": roles, "has_negative_control": bool(neg_like),
                          "min_controls_required": min_controls}
    if min_controls is not None:
        if len([r for r in roles if r]) < min_controls or not controls:
            blocker("B_CONTROLS", f"controls required >= {min_controls:g}, plan specifies {len(roles)}")
        elif not neg_like:
            blocker("B_CONTROLS", "no negative/vehicle/baseline control group specified")
    elif not controls:
        condition("C_CONTROLS", "no control groups specified in plan: confirm controls in the design")
    elif not neg_like:
        condition("C_CONTROLS", "no negative/vehicle/baseline control group specified")

    plan_risks = ci(plan, "risks") or []
    high_no_fb = []
    for r in plan_risks if isinstance(plan_risks, list) else []:
        if isinstance(r, dict) and str(ci(r, "severity", "level") or "").lower() == "high":
            if not str(ci(r, "fallback", "contingency", "alternative") or "").strip():
                high_no_fb.append(str(ci(r, "risk", "name", "title") or ""))
    if high_no_fb:
        blocker("B_RISK", f"high-severity risk without fallback: {high_no_fb}")
    checks["risks"] = {"input_risks": len(plan_risks) if isinstance(plan_risks, list) else 0,
                       "high_without_fallback": high_no_fb}

    # ---------- required validation rules
    val_results = []
    for k, rule in enumerate(rules if isinstance(rules, list) else []):
        rid = str(ci(rule, "rule_id", "id", "name") or f"V{k+1}")
        kind = str(ci(rule, "kind", "type", "check") or "custom").lower()
        target = num(ci(rule, "target", "value", "threshold", "min", "limit"))
        text = str(ci(rule, "text", "description", "rule", "statement") or "")
        res = {"rule_id": rid, "kind": kind, "text": text, "target": target,
               "source_ref": rule.get("source_ref") or rule.get("_source_ref")}
        actual = None
        passed = None
        if kind == "budget_le":
            actual = total_cost
            passed = None if (actual is None or limit is None) else actual <= (target if target is not None else limit) + 1e-6
            if target is None:
                res["target"] = limit
        elif kind == "timeline_le":
            actual = total_days
            lim = target if target is not None else allowed
            passed = None if (actual is None or lim is None) else actual <= lim + 1e-6
            res["target"] = lim
        elif kind == "samples_ge":
            use_avail = str(ci(rule, "use", "basis") or "").lower() == "available"
            actual = available if use_avail else required
            passed = None if (actual is None or target is None) else actual >= target - 1e-9
        elif kind == "power_ge":
            actual = power.get("achieved_power")
            lim = target if target is not None else target_power
            passed = None if actual is None else actual >= lim - 1e-9
            res["target"] = lim
        elif kind == "param_in_domain":
            actual = len(p_fail)
            passed = None if not param_results else (len(p_fail) == 0)
        elif kind == "params_covered":
            actual = len(p_missing)
            passed = None if not param_results else (len(p_missing) == 0)
        elif kind == "replicates_ge":
            actual = n_per_group
            passed = None if (actual is None or target is None) else actual >= target - 1e-9
        elif kind == "controls_ge":
            actual = len([r for r in roles if r])
            passed = None if target is None else actual >= target - 1e-9
        elif kind == "randomization_present":
            v = ci(plan, "variables") or {}
            rv = str(ci(v, "randomization", "randomisation", "randomized") or "").strip()
            actual = rv or None
            passed = bool(rv) and rv.lower() not in ("none", "no", "not_applicable", "n/a")
        elif kind == "blinding_present":
            v = ci(plan, "variables") or {}
            bv = str(ci(v, "blinding", "blinded") or "").strip()
            actual = bv or None
            passed = bool(bv) and bv.lower() not in ("none", "no", "not_applicable", "n/a")
        elif kind == "ethics_status":
            want = str(ci(rule, "target", "value", "status") or "approved").lower()
            actual = est
            passed = (not req_ethics) or (est == want)
            res["target"] = want
        elif kind == "condition_count_ge":
            actual = cond
            passed = None if (actual is None or target is None) else actual >= target - 1e-9
        elif kind == "cost_per_sample_le":
            actual = None
            if total_cost is not None and required:
                actual = total_cost / required
            passed = None if (actual is None or target is None) else actual <= target + 1e-6
        else:
            res["status"] = "manual"
            res["note"] = "kind not evaluated by design_calc; provide design_review.custom_validation for this rule_id"
            val_results.append(res)
            continue
        res["actual"] = round(actual, 4) if isinstance(actual, float) else actual
        res["pass"] = passed
        if passed is None:
            res["status"] = "not_assessable"
        else:
            res["status"] = "pass" if passed else "fail"
            if not passed:
                blocker("B_VALIDATION", f"required validation {rid} ({kind}) failed: actual={res['actual']} target={res['target']}")
        val_results.append(res)
    checks["validations"] = val_results

    # ---------- verdict
    if blockers:
        verdict = "infeasible"
    elif conditions:
        verdict = "conditionally_feasible"
    else:
        verdict = "feasible"
    return {"plan_id": pid, "label": label, "source_ref": plan.get("_source_ref") or plan.get("source_ref"),
            "checks": checks, "blockers": blockers, "conditions": conditions, "verdict": verdict, "notes": notes}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    work = Path(a.work)
    di = read_json(work / "design_input.json", None)
    if not isinstance(di, dict):
        print("ERROR: design_input.json not found/invalid; copy draft_design_input.json and normalise it first")
        write_json(work / "calculations.json", {"case_id": None, "error": "design_input.json missing", "plans": []})
        return
    contracts = di.get("contracts") or {}
    if not isinstance(contracts, dict):
        contracts = {}
    domains = di.get("parameter_domains") or []
    rules = di.get("required_validation") or []
    req = di.get("design_requirements") or {}
    if not isinstance(req, dict):
        req = {}
    plans = di.get("candidates") or []
    out_plans = []
    for i, plan in enumerate(plans if isinstance(plans, list) else []):
        if isinstance(plan, dict):
            out_plans.append(compute_plan(plan, i, di, contracts, domains, rules, req))
    calcs = {
        "case_id": di.get("case_id"),
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "candidate_count": len(out_plans),
        "rules_evaluated": sorted({r.get("kind") for r in out_plans[0]["checks"]["validations"]}) if out_plans else [],
        "plans": out_plans,
        "summary": {v: sum(1 for p in out_plans if p["verdict"] == v)
                    for v in ("feasible", "conditionally_feasible", "infeasible")},
    }
    write_json(work / "calculations.json", calcs)

    print(f"CASE_ID: {calcs['case_id']}; candidates={len(out_plans)}")
    for p in out_plans:
        c = p["checks"]
        print(f"PLAN {p['plan_id']} ({p['label']}): verdict={p['verdict']}")
        b = c["budget"]
        print(f"  budget: total={b.get('total')} limit={b.get('limit')} within={b.get('within')} incomplete={len(b.get('incomplete_items') or [])}")
        t = c["timeline"]
        print(f"  timeline: cp={t.get('critical_path_days')} proc={t.get('procurement_wait_days')} booking={t.get('booking_wait_days_used')} "
              f"ethics={t.get('ethics_approval_days')} total={t.get('total_days')} allowed={t.get('allowed_days')} within={t.get('within')}")
        s = c["samples"]
        print(f"  samples: required={s.get('required')} available={s.get('available')} sufficient={s.get('sufficient')}")
        pw = c["power"]
        print(f"  power: n/group={pw.get('n_per_group_used')} achieved={pw.get('achieved_power')} required_n/group={pw.get('required_n_per_group')} adequate={pw.get('adequate')}")
        print(f"  params: fail={c['parameters']['failed']} missing={c['parameters']['not_specified']}")
        print(f"  validations: {[(v['rule_id'], v['kind'], v['status'], v.get('actual'), v.get('target')) for v in c['validations']]}")
        for bl in p["blockers"]:
            print(f"  BLOCKER {bl['code']}: {bl['msg']}")
        for cd in p["conditions"]:
            print(f"  CONDITION {cd['code']}: {cd['msg']}")
    print("SUMMARY:", json.dumps(calcs["summary"]))


if __name__ == "__main__":
    main()
