#!/usr/bin/env python3
"""Step 2: deterministic comparison engine.

Usage: python3 calc_compare.py --work /app/work

Reads  work/analysis.json  (authored from the actual input materials)
Writes work/calculations.json with, per candidate plan:
  cost breakdown & budget gate, critical-path timeline & deadline gate,
  equipment/ethics status, finite parameter-domain checks, required-validation
  results, risk score & fallback gate, hard blockers vs conditions, verdict,
  normalized weighted score, rank, dominance, and a weight-sensitivity analysis
  plus the selection recommendation.

All arithmetic uses numbers copied into analysis.json from the input; nothing is
estimated or invented. Missing values become conditions/unknowns, never silent
defaults.
"""
from __future__ import annotations

import argparse
import datetime as _dt
from pathlib import Path

from clib import load_json, now_iso, save_json, _s

SEV = {"high": 3, "medium": 2, "moderate": 2, "low": 1, "critical": 4, "negligible": 0}
NEAR_TIE = 0.02


def num(x):
    if isinstance(x, bool):
        return None
    if isinstance(x, (int, float)):
        return float(x)
    if isinstance(x, str):
        try:
            return float(x.strip().replace(",", ""))
        except Exception:  # noqa: BLE001
            return None
    return None


def plan_field(plan, name, default=None):
    if name in plan and plan[name] is not None:
        return plan[name]
    fields = plan.get("fields") or {}
    if isinstance(fields, dict) and name in fields and fields[name] is not None:
        return fields[name]
    return default


def parse_days(deadline):
    if not isinstance(deadline, dict):
        return None
    d = num(deadline.get("max_days") or deadline.get("days") or deadline.get("limit_days"))
    if d is not None:
        return d
    s, e = deadline.get("start_date") or deadline.get("start"), deadline.get("end_date") or deadline.get("end")
    if s and e:
        try:
            sd = _dt.date.fromisoformat(_s(s)[:10])
            ed = _dt.date.fromisoformat(_s(e)[:10])
            return float((ed - sd).days)
        except Exception:  # noqa: BLE001
            return None
    return None


def critical_path(steps):
    if not steps:
        return None
    norm = []
    for i, s in enumerate(steps):
        if not isinstance(s, dict):
            continue
        norm.append({"id": _s(s.get("id") or s.get("step") or f"S{i + 1}"), "days": num(s.get("days") or s.get("duration_days") or s.get("duration")),
                     "depends_on": s.get("depends_on") or s.get("after") or []})
    if not norm:
        return None
    by_id = {s["id"]: s for s in norm}
    memo = {}

    def dur(sid, stack):
        if sid in memo:
            return memo[sid]
        if sid in stack:
            raise SystemExit(f"ERROR: cyclic depends_on at step {sid}")
        s = by_id[sid]
        base = 0.0
        for dep in s["depends_on"]:
            if _s(dep) in by_id:
                base = max(base, dur(_s(dep), stack | {sid}))
        memo[sid] = base + (s["days"] or 0.0)
        return memo[sid]

    total = max(dur(sid, set()) for sid in by_id)
    return total


def evaluate_plan(plan, metrics, contracts):
    blockers, conditions, unknowns = [], [], []
    cur = contracts.get("currency") or plan.get("currency")
    fields = plan.get("fields") or {}
    params = plan_field(plan, "parameters", {}) or {}
    if not isinstance(params, dict):
        params = {}
    metric_vals = plan.get("metrics") or plan.get("outcomes") or {}

    # ---------------- cost
    line_items = plan.get("line_items") or plan.get("cost_items") or []
    cost_total, cost_source, material_lead = None, None, 0.0
    clean_items = []
    for it in line_items:
        if not isinstance(it, dict):
            continue
        qty = num(it.get("qty") or it.get("quantity"))
        price = num(it.get("unit_price") or it.get("price") or it.get("unit_cost"))
        lead = num(it.get("lead_days") or it.get("lead_time_days")) or 0.0
        clean_items.append({"item": _s(it.get("item") or it.get("name")), "qty": qty, "unit_price": price, "lead_days": lead})
        if lead > material_lead:
            material_lead = lead
    if clean_items:
        if any(it["qty"] is None or it["unit_price"] is None for it in clean_items):
            conditions.append("cost_incomplete: line item without qty/unit_price")
            unknowns.append("total_cost")
        else:
            cost_total = round(sum(it["qty"] * it["unit_price"] for it in clean_items), 2)
            cost_source = "line_items"
    else:
        c = num(plan.get("cost"))
        if c is not None:
            cost_total, cost_source = round(c, 2), "plan.cost"
        else:
            conditions.append("cost_unknown: no cost or line_items supplied")
            unknowns.append("total_cost")

    budget = contracts.get("budget") or {}
    budget_amount = num(budget.get("amount") or budget.get("limit") or budget.get("total")) if isinstance(budget, dict) else None
    budget_check = {"amount": budget_amount, "currency": (budget.get("currency") if isinstance(budget, dict) else None) or cur}
    if cost_total is not None and budget_amount is not None:
        budget_check.update({"total": cost_total, "ok": cost_total <= budget_amount, "margin": round(budget_amount - cost_total, 2)})
        if cost_total > budget_amount:
            blockers.append(f"budget_exceeded: cost {cost_total} > budget {budget_amount} {budget_check['currency'] or ''}".strip())
    elif budget_amount is None:
        budget_check["ok"] = None
        budget_check["note"] = "budget not specified in input"
    else:
        budget_check["ok"] = None

    # ---------------- time
    steps_timing = plan.get("steps_timing") or plan.get("timing") or []
    steps_days = critical_path(steps_timing)
    if steps_days is None:
        t = num(plan.get("time_days") or plan.get("duration_days") or fields.get("time_days"))
        if t is not None:
            steps_days = t
        else:
            conditions.append("time_unknown: no steps_timing or time_days supplied")
            unknowns.append("total_days")

    # ---------------- equipment
    resources = contracts.get("resources") or {}
    eq_rows = []
    equipment_wait = 0.0
    for eq in plan.get("equipment") or []:
        if isinstance(eq, str):
            eq = {"id": eq}
        if not isinstance(eq, dict):
            continue
        eid = _s(eq.get("id") or eq.get("equipment_id") or eq.get("name"))
        required = eq.get("required", True)
        contract = resources.get(eid) if isinstance(resources, dict) else None
        if contract is None:
            # try matching by name/label in resource contracts
            contract = {}
            if isinstance(resources, dict):
                for k, v in resources.items():
                    if isinstance(v, dict) and (v.get("label") == eid or v.get("name") == eid):
                        contract = v
                        break
        if not isinstance(contract, dict):
            contract = {}
        status = _s(contract.get("status") or eq.get("status") or "not_specified").lower()
        wait = num(contract.get("wait_days", eq.get("wait_days"))) or 0.0
        row = {"id": eid, "required": bool(required), "status": status, "wait_days": wait, "label": contract.get("label") or eq.get("label") or eid}
        eq_rows.append(row)
        if not required:
            continue
        if status == "missing":
            blockers.append(f"equipment_missing: {eid} is not available")
        elif status in ("external", "purchase", "outsourced", "procurement"):
            conditions.append(f"equipment_{status}: {eid} requires external/purchase lead time {wait:g} d")
            equipment_wait = max(equipment_wait, wait)
        elif status == "available":
            if wait > 0:
                conditions.append(f"equipment_wait: {eid} booking wait {wait:g} d")
                equipment_wait = max(equipment_wait, wait)
        elif status in ("not_specified", "unknown", ""):
            conditions.append(f"equipment_status_unknown: {eid} status not specified in resource contract")
            equipment_wait = max(equipment_wait, wait)
            unknowns.append(f"equipment_status:{eid}")
        else:
            conditions.append(f"equipment_status_{status}: {eid}")
            equipment_wait = max(equipment_wait, wait)

    # ---------------- ethics
    ethics = plan.get("ethics") or {}
    if isinstance(ethics, str):
        ethics = {"required": ethics}
    eth_required = ethics.get("required")
    eth_status = _s(ethics.get("status") or "not_specified").lower()
    eth_lead = num(ethics.get("lead_days") or ethics.get("review_days")) or 0.0
    ethics_check = {"required": eth_required, "status": eth_status, "lead_days": eth_lead}
    if eth_required in (False, None, "", "no", "none", "not_required") and eth_status in ("not_required", "approved", "none"):
        ethics_check["result"] = "not_applicable"
    elif eth_required in (False, "", "no", "none", "not_required"):
        ethics_check["result"] = "not_required"
        if not ethics:
            # plan said nothing about ethics: do not assume it is not required
            conditions.append("ethics_not_specified: plan does not state whether ethics/safety approval is required")
            ethics_check["result"] = "not_specified"
            unknowns.append("ethics_status")
    elif eth_status in ("approved", "exempt", "not_required", "waived"):
        ethics_check["result"] = "approved"
    elif eth_status in ("rejected", "denied"):
        ethics_check["result"] = "rejected"
        blockers.append("ethics_rejected: approval was denied")
    elif eth_status in ("pending", "not_started", "submitted", "in_review"):
        ethics_check["result"] = eth_status
        conditions.append(f"ethics_{eth_status}: approval needed, lead time {eth_lead:g} d")
        if eth_lead <= 0:
            unknowns.append("ethics_lead_days")
    else:
        ethics_check["result"] = "unknown"
        conditions.append("ethics_status_unknown: approval status not specified")
        unknowns.append("ethics_status")

    # ---------------- parameter domains
    domains = contracts.get("parameter_domains") or {}
    param_checks = []
    for key, dom in (domains.items() if isinstance(domains, dict) else []):
        if key not in params:
            continue
        v = params.get(key)
        if isinstance(dom, dict):
            lo, hi = num(dom.get("min")), num(dom.get("max"))
            allowed = dom.get("allowed") or dom.get("values") or dom.get("enum")
        else:
            lo = hi = None
            allowed = dom
        check = {"parameter": key, "value": v, "domain": dom, "ok": True}
        if allowed is not None:
            ok = v in allowed if not isinstance(allowed, str) else _s(v) == allowed
            check["ok"] = ok
            if not ok:
                blockers.append(f"parameter_out_of_domain: {key}={v} not in allowed {allowed}")
        elif lo is not None or hi is not None:
            vn = num(v)
            ok = vn is not None and (lo is None or vn >= lo) and (hi is None or vn <= hi)
            check["ok"] = ok
            if not ok:
                blockers.append(f"parameter_out_of_domain: {key}={v} outside [{lo}, {hi}]")
        else:
            check["ok"] = None
            check["note"] = "domain has no min/max/allowed"
        param_checks.append(check)
    for key in params:
        if isinstance(domains, dict) and key not in domains:
            param_checks.append({"parameter": key, "value": params[key], "domain": None, "ok": None, "note": "no finite domain supplied; recorded only"})

    # ---------------- required validation
    validation_rows = []
    for rule in contracts.get("required_validation") or []:
        if not isinstance(rule, dict):
            continue
        vid = _s(rule.get("id") or rule.get("rule_id") or f"V{len(validation_rows) + 1}")
        rtype = _s(rule.get("type") or rule.get("kind") or "").lower()
        target = rule.get("parameter") or rule.get("metric") or rule.get("field")
        if target in params:
            val = params.get(target)
        elif target in metric_vals:
            val = metric_vals.get(target)
        elif rule.get("field") in fields:
            val = fields.get(rule.get("field"))
        else:
            val = None
        row = {"id": vid, "type": rtype, "target": target, "value": val, "status": "not_evaluated", "ok": None, "source_ref": rule.get("source_ref")}
        if val is None:
            row["status"] = "not_evaluable"
            row["note"] = "target value missing in plan"
            conditions.append(f"validation_not_evaluable: {vid} target {target} missing")
            unknowns.append(f"validation:{vid}")
        elif rtype in ("range", "between"):
            lo, hi = num(rule.get("min")), num(rule.get("max"))
            vn = num(val)
            ok = vn is not None and (lo is None or vn >= lo) and (hi is None or vn <= hi)
            row.update({"status": "pass" if ok else "fail", "ok": ok, "limit": {"min": lo, "max": hi}})
            if not ok:
                blockers.append(f"validation_failed: {vid} {target}={val} outside [{lo}, {hi}]")
        elif rtype in ("allowed", "enum", "one_of"):
            allowed = rule.get("allowed") or rule.get("values") or []
            ok = val in allowed
            row.update({"status": "pass" if ok else "fail", "ok": ok, "limit": allowed})
            if not ok:
                blockers.append(f"validation_failed: {vid} {target}={val} not in {allowed}")
        elif rtype in ("equals", "equal", "eq"):
            expected = rule.get("value", rule.get("expected"))
            ok = _s(val) == _s(expected) if not isinstance(val, (int, float)) or not isinstance(expected, (int, float)) else float(val) == float(expected)
            row.update({"status": "pass" if ok else "fail", "ok": ok, "limit": expected})
            if not ok:
                blockers.append(f"validation_failed: {vid} {target}={val} != {expected}")
        elif rtype in ("present", "non_empty", "required"):
            ok = val not in (None, "", [], {})
            row.update({"status": "pass" if ok else "fail", "ok": ok})
            if not ok:
                blockers.append(f"validation_failed: {vid} {target} is empty/missing")
        else:
            row["status"] = "not_evaluated"
            row["note"] = f"unsupported validation type '{rtype}' in this engine; evaluate manually and record in review"
            conditions.append(f"validation_not_evaluated: {vid} type {rtype} unsupported")
        validation_rows.append(row)

    # ---------------- risks
    risks = plan_field(plan, "risks", []) or []
    risk_score = 0.0
    high_no_fallback, risk_rows = [], []
    gate = contracts.get("risk_gate") or {}
    block_high = gate.get("high_without_fallback_blocks", True)
    for i, r in enumerate(risks):
        if not isinstance(r, dict):
            continue
        rid = _s(r.get("id") or f"R{i + 1}")
        lik = _s(r.get("likelihood") or r.get("probability") or "").lower()
        imp = _s(r.get("impact") or r.get("severity") or "").lower()
        ls, is_ = SEV.get(lik, 0), SEV.get(imp, 0)
        score = ls * is_
        if ls == 0 or is_ == 0:
            unknowns.append(f"risk_severity:{rid}")
        risk_score += score
        row = {"id": rid, "description": _s(r.get("description") or r.get("risk")), "likelihood": lik, "impact": imp,
               "score": score, "trigger": _s(r.get("trigger") or r.get("trigger_condition")), "mitigation": _s(r.get("mitigation") or r.get("control")),
               "fallback": _s(r.get("fallback") or r.get("alternative")), "escalation": _s(r.get("escalation") or r.get("owner_escalation") or r.get("owner"))}
        risk_rows.append(row)
        if imp == "high" and not row["fallback"] and not row["mitigation"]:
            high_no_fallback.append(rid)
            if block_high:
                blockers.append(f"high_risk_without_fallback: {rid} {row['description'][:60]}")
            else:
                conditions.append(f"high_risk_without_fallback: {rid} needs mitigation/fallback")
        elif imp == "high" and not row["fallback"]:
            high_no_fallback.append(rid)
            conditions.append(f"high_risk_without_fallback: {rid} has mitigation but no fallback")
        if imp == "high" and (not row["trigger"] or not row["mitigation"]):
            conditions.append(f"risk_plan_incomplete: {rid} high risk lacks trigger/mitigation")
        if imp == "medium" and not row["mitigation"] and not row["fallback"]:
            conditions.append(f"medium_risk_uncontrolled: {rid} lacks mitigation/fallback")

    # ---------------- time total & deadline
    deadline = contracts.get("deadline") or {}
    limit_days = parse_days(deadline)
    total_days = None
    if steps_days is not None:
        total_days = round(steps_days + material_lead + equipment_wait + (eth_lead if ethics_check["result"] in ("pending", "not_started", "submitted", "in_review") else 0.0), 2)
    timeline = {"steps_days": steps_days, "material_lead_days": material_lead, "equipment_wait_days": equipment_wait,
                "ethics_lead_days": eth_lead if ethics_check["result"] in ("pending", "not_started", "submitted", "in_review") else 0.0,
                "total_days": total_days, "limit_days": limit_days,
                "formula": "critical_path(steps_timing) + max(material lead_days) + max(required equipment wait_days) + ethics lead_days if approval pending"}
    if total_days is not None and limit_days is not None:
        timeline["ok"] = total_days <= limit_days
        timeline["margin_days"] = round(limit_days - total_days, 2)
        if total_days > limit_days:
            blockers.append(f"deadline_exceeded: total {total_days:g} d > limit {limit_days:g} d")
    else:
        timeline["ok"] = None
        if limit_days is None:
            timeline["note"] = "deadline not specified in input"
        else:
            unknowns.append("total_days")

    # ---------------- metrics raw
    metric_raw = {}
    for m in metrics:
        mid = m["id"]
        v = num(metric_vals.get(mid)) if isinstance(metric_vals, dict) else None
        if v is None and isinstance(metric_vals, dict) and mid in metric_vals:
            conditions.append(f"metric_not_numeric: {mid}={metric_vals.get(mid)!r}")
        metric_raw[mid] = v

    verdict = "infeasible" if blockers else ("conditionally_feasible" if conditions else "feasible")
    return {
        "plan_id": _s(plan.get("plan_id") or plan.get("id") or plan.get("name")),
        "version": _s(plan.get("version") or ""),
        "name": _s(plan.get("name") or plan.get("title") or ""),
        "source_ref": plan.get("source_ref"),
        "currency": cur,
        "cost": {"total": cost_total, "source": cost_source, "line_items": clean_items, "material_lead_days": material_lead},
        "budget_check": budget_check,
        "timeline": timeline,
        "equipment": eq_rows,
        "ethics": ethics_check,
        "parameter_checks": param_checks,
        "validations": validation_rows,
        "risk": {"risk_score": risk_score, "high_without_fallback": high_no_fallback, "items": risk_rows},
        "metrics": metric_raw,
        "blockers": blockers,
        "conditions": conditions,
        "unknowns": sorted(set(unknowns)),
        "verdict": verdict,
    }


def score_plans(plans, metrics):
    """Normalized min-max per metric, weighted score, rank, dominance, tie flag."""
    weights = []
    for m in metrics:
        w = num(m.get("weight"))
        weights.append(w if (w is not None and w > 0) else None)
    weights_source = "input" if all(w is not None for w in weights) and sum(weights) > 0 else "default_equal"
    if weights_source == "default_equal":
        n = max(1, len(metrics))
        weights = [1.0 / n] * len(metrics)
    else:
        tot = sum(weights)
        weights = [w / tot for w in weights]
    for m, w in zip(metrics, weights):
        m["weight_normalized"] = round(w, 6)
    norms = {m["id"]: {} for m in metrics}
    for m in metrics:
        mid, direction = m["id"], (m.get("direction") or "max").lower()
        vals = [(p["plan_id"], p["metrics"].get(mid)) for p in plans if p["metrics"].get(mid) is not None]
        if not vals:
            continue
        vmin, vmax = min(v for _, v in vals), max(v for _, v in vals)
        for pid, v in vals:
            norms[mid][pid] = 0.5 if vmax == vmin else ((v - vmin) / (vmax - vmin) if direction != "min" else (vmax - v) / (vmax - vmin))
    for p in plans:
        pid = p["plan_id"]
        total_w, weighted = 0.0, 0.0
        per_metric = {}
        missing = []
        for m, w in zip(metrics, weights):
            mid = m["id"]
            nv = norms.get(mid, {}).get(pid)
            per_metric[mid] = {"raw": p["metrics"].get(mid), "normalized": None if nv is None else round(nv, 4)}
            if nv is None:
                missing.append(mid)
            else:
                total_w += w
                weighted += w * nv
        p["score"] = None if total_w <= 0 else round(weighted / total_w, 4)
        p["score_coverage"] = round(total_w, 4)
        p["metrics_missing"] = missing
        p["metric_scores"] = per_metric
        if missing and p["score"] is not None:
            p["conditions"].append(f"score_partial: missing metrics {missing}; score uses {total_w:.2f} of weights")
        elif not metrics:
            p["score"] = None
            p["conditions"].append("no_evaluation_metrics: cannot compute weighted score")
    # dominance on metrics (+ lower cost/time when both known), among all plans
    for p in plans:
        dominated = []
        for q in plans:
            if q["plan_id"] == p["plan_id"]:
                continue
            better_or_equal, strictly_better = True, False
            for m in metrics:
                pv, qv = p["metrics"].get(m["id"]), q["metrics"].get(m["id"])
                if pv is None or qv is None:
                    continue
                direction = (m.get("direction") or "max").lower()
                if direction == "min":
                    pv, qv = -pv, -qv
                if qv < pv:
                    better_or_equal = False
                    break
                if qv > pv:
                    strictly_better = True
            if better_or_equal:
                pc, qc = p["cost"]["total"], q["cost"]["total"]
                if pc is not None and qc is not None:
                    if qc > pc:
                        better_or_equal = False
                    elif qc < pc:
                        strictly_better = True
                pt, qt = p["timeline"]["total_days"], q["timeline"]["total_days"]
                if better_or_equal and pt is not None and qt is not None:
                    if qt > pt:
                        better_or_equal = False
                    elif qt < pt:
                        strictly_better = True
            if better_or_equal and strictly_better:
                dominated.append(q["plan_id"])
        p["dominated_by"] = dominated
    # rank non-infeasible plans
    eligible = [p for p in plans if p["verdict"] != "infeasible" and p["score"] is not None]
    eligible.sort(key=lambda p: (-p["score"], p["cost"]["total"] if p["cost"]["total"] is not None else float("inf"),
                                 p["timeline"]["total_days"] if p["timeline"]["total_days"] is not None else float("inf"),
                                 p["risk"]["risk_score"], p["plan_id"]))
    for p in plans:
        p["rank"] = None
    for i, p in enumerate(eligible):
        p["rank"] = i + 1
        p["near_tie"] = False
    if len(eligible) >= 2 and abs(eligible[0]["score"] - eligible[1]["score"]) < NEAR_TIE:
        eligible[0]["near_tie"] = True
        eligible[1]["near_tie"] = True
    return eligible, weights_source


def sensitivity(plans, metrics, base_top):
    scenarios = []
    if not metrics:
        return {"scenarios": [], "metric_winners": {}, "base_top": base_top}
    elig = [p for p in plans if p["verdict"] != "infeasible" and p["metrics"]]
    # equal weights
    def top_for(weights):
        best, best_score = None, None
        for p in elig:
            tw, ws = 0.0, 0.0
            for m, w in zip(metrics, weights):
                v = p["metrics"].get(m["id"])
                if v is None:
                    continue
                vals = [q["metrics"].get(m["id"]) for q in plans if q["metrics"].get(m["id"]) is not None]
                vmin, vmax = min(vals), max(vals)
                direction = (m.get("direction") or "max").lower()
                nv = 0.5 if vmax == vmin else ((v - vmin) / (vmax - vmin) if direction != "min" else (vmax - v) / (vmax - vmin))
                tw += w
                ws += w * nv
            s = ws / tw if tw > 0 else -1
            if best_score is None or s > best_score + 1e-12:
                best, best_score = p["plan_id"], s
        return best
    n = len(metrics)
    scen_defs = [("equal_weights", [1.0 / n] * n)]
    for i, m in enumerate(metrics):
        w2 = [1.0] * n
        w2[i] = 2.0
        scen_defs.append((f"weight_x2:{m['id']}", w2))
        w3 = [1.0] * n
        w3[i] = 0.5
        scen_defs.append((f"weight_x0.5:{m['id']}", w3))
    for name, raw_w in scen_defs:
        tot = sum(raw_w)
        w = [x / tot for x in raw_w]
        top = top_for(w)
        scenarios.append({"scenario": name, "weights": {m["id"]: round(x, 4) for m, x in zip(metrics, w)},
                          "top": top, "changes_recommendation": bool(base_top and top != base_top)})
    metric_winners = {}
    for m in metrics:
        vals = [(p["plan_id"], p["metrics"].get(m["id"])) for p in plans if p["metrics"].get(m["id"]) is not None]
        if vals:
            rev = (m.get("direction") or "max").lower() == "min"
            metric_winners[m["id"]] = sorted(vals, key=lambda kv: kv[1], reverse=not rev)[0][0]
    # pairwise tradeoffs among eligible
    tradeoffs = []
    for i in range(len(elig)):
        for j in range(i + 1, len(elig)):
            a, b = elig[i], elig[j]
            a_better, b_better, incomparable = [], [], []
            for m in metrics:
                av, bv = a["metrics"].get(m["id"]), b["metrics"].get(m["id"])
                if av is None or bv is None:
                    incomparable.append(m["id"])
                    continue
                d = 1 if (m.get("direction") or "max").lower() != "min" else -1
                if av * d > bv * d:
                    a_better.append(m["id"])
                elif av * d < bv * d:
                    b_better.append(m["id"])
            tradeoffs.append({"pair": [a["plan_id"], b["plan_id"]], "a_better_metrics": a_better, "b_better_metrics": b_better,
                              "incomparable_metrics": incomparable,
                              "note": "metrics cross: neither plan dominates on these metrics" if a_better and b_better else ""})
    return {"scenarios": scenarios, "metric_winners": metric_winners, "tradeoffs": tradeoffs, "base_top": base_top,
            "changes_on_other_weights": [s["scenario"] for s in scenarios if s["changes_recommendation"]]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    work = Path(args.work)
    analysis = load_json(work / "analysis.json")
    if not analysis:
        raise SystemExit("ERROR: work/analysis.json missing. Copy the input numbers into analysis.json first (see reference/analysis_schema.md).")
    metrics = []
    for i, m in enumerate(analysis.get("evaluation_metrics") or []):
        if not isinstance(m, dict):
            continue
        mid = _s(m.get("id") or f"M{i + 1}")
        metrics.append({"id": mid, "name": _s(m.get("name") or mid), "direction": _s(m.get("direction") or "max").lower(),
                        "unit": _s(m.get("unit")), "weight": m.get("weight"), "source_ref": m.get("source_ref"), "note": _s(m.get("note"))})
    contracts = {k: analysis.get(k) for k in ("budget", "deadline", "resources", "parameter_domains", "required_validation", "risk_gate", "currency")}
    plans_in = analysis.get("candidate_plans") or analysis.get("plans") or []
    if not plans_in:
        raise SystemExit("ERROR: analysis.json has no candidate_plans")
    plans = [evaluate_plan(p, metrics, contracts) for p in plans_in if isinstance(p, dict)]

    eligible, weights_source = score_plans(plans, metrics)
    base_top = eligible[0]["plan_id"] if eligible else None
    sens = sensitivity(plans, metrics, base_top)

    # selection
    if not eligible:
        selection = {"status": "no_feasible_plan", "recommended_plan": "none", "ranked": [],
                     "binding_constraints": sorted({b.split(":", 1)[0] for p in plans for b in p["blockers"]}),
                     "note": "All candidate plans have at least one hard blocker. Do not recommend an infeasible plan; state the binding constraints and minimal remediation options.",
                     "why_not_others": {p["plan_id"]: p["blockers"] for p in plans},
                     "confidence": "medium"}
    else:
        top = eligible[0]
        why = {}
        for p in plans:
            if p["plan_id"] == top["plan_id"]:
                continue
            if p["verdict"] == "infeasible":
                why[p["plan_id"]] = {"reason": "blocked by hard constraints", "blockers": p["blockers"], "conditions": p["conditions"]}
            elif p["score"] is not None and top["score"] is not None:
                why[p["plan_id"]] = {"reason": f"lower weighted score ({p['score']} vs {top['score']})",
                                     "score_gap": round(top["score"] - p["score"], 4),
                                     "dominated_by": p["dominated_by"]}
            else:
                why[p["plan_id"]] = {"reason": "not scored"}
        binding = sorted({b.split(":", 1)[0] for p in plans for b in p["blockers"]})
        selection = {"status": "selected", "recommended_plan": top["plan_id"], "ranked": [p["plan_id"] for p in eligible],
                     "binding_constraints": binding, "recommended_conditions": top["conditions"],
                     "near_tie": bool(top.get("near_tie")), "why_not_others": why,
                     "confidence": "high" if (not top["conditions"] and not top.get("near_tie") and top["score_coverage"] >= 0.999) else "medium"}
        if any(p["score_coverage"] < 0.75 for p in eligible):
            selection["confidence"] = "low"

    out = {
        "generated_at": now_iso(),
        "case_id": _s(analysis.get("case_id") or ""),
        "research_question": _s(analysis.get("research_question") or ""),
        "objective": _s(analysis.get("objective") or ""),
        "metrics": metrics,
        "weights_source": weights_source,
        "contracts": contracts,
        "assumptions": analysis.get("assumptions") or [],
        "plans": plans,
        "ranking": [p["plan_id"] for p in eligible],
        "selection": selection,
        "sensitivity": sens,
        "binding_constraints": sorted({b.split(":", 1)[0] for p in plans for b in p["blockers"]}),
        "closure": {
            "plans_in": len(plans_in), "plans_evaluated": len(plans),
            "verdicts": {p["plan_id"]: p["verdict"] for p in plans},
            "all_plans_judged": len(plans) == len(plans_in),
        },
    }
    save_json(work / "calculations.json", out)
    print(f"PLANS: {len(plans)}")
    for p in plans:
        c = p["cost"]["total"]
        t = p["timeline"]["total_days"]
        print(f"  {p['plan_id']} ({p['version'] or '?'}): cost={c} days={t} risk={p['risk']['risk_score']} score={p['score']} rank={p['rank']} verdict={p['verdict']}")
        for b in p["blockers"]:
            print(f"      BLOCKER: {b}")
        for cnd in p["conditions"]:
            print(f"      condition: {cnd}")
    print(f"WEIGHTS_SOURCE: {weights_source}  weights={ {m['id']: m.get('weight_normalized') for m in metrics} }")
    print(f"SELECTION: {selection['status']} -> {selection['recommended_plan']} (confidence {selection['confidence']})")
    print(f"SENSITIVITY: scenarios={len(sens.get('scenarios', []))} changes_on={sens.get('changes_on_other_weights')}")
    print(f"WROTE: {work}/calculations.json")


if __name__ == "__main__":
    main()
