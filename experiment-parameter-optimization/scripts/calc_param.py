#!/usr/bin/env python3
"""Deterministic calculation engine for constrained experiment-parameter optimisation.

Input : work/analysis.json (curated fact model; see reference/analysis_schema.md)
Output: work/calculations.json      all recomputed numbers, checks, verdicts, ranking, search design
        work/param_review.draft.json complete STARTING review (agent verifies/edits -> param_review.json)

Arithmetic performed (never invented):
  * line-item cost sum vs budget (with named-item price join done in seed_analysis)
  * step-DAG critical path + max(material lead, approval lead) + equipment booking wait vs deadline
  * sample availability (available * yield_factor) vs required
  * finite parameter domains (min/max, allowed values, step), intersection of protocol + device +
    material + safety limits, conflict detection
  * resource availability (available/external/purchase/missing/not_specified)
  * required validation rules (budget_leq, time_leq, samples_geq, param_in, param_between,
    resource_available, response_geq/leq, risk_mitigation_required, ...)
  * response prediction from input predictions, an explicit response_model (linear/quadratic),
    or historical nearest-neighbour (k<=3, inverse distance, range as uncertainty)
  * candidate-plan verdicts and ranking (feasible > conditionally_feasible > infeasible;
    response targets > predicted response score > cost > duration)
  * budget-aware search design (grid enumeration or sequential/model-assisted), initial points,
    per-round adaptation, stopping criteria, fallbacks

Usage: python3 calc_param.py --work /app/work
"""
from __future__ import annotations

import argparse
import datetime as dt
import itertools
import json
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditlib import read_json, write_json  # noqa: E402

EPS = 1e-6
DEFAULT_DIM = 1.0


# --------------------------------------------------------------------------- helpers
def num(x):
    if isinstance(x, bool):
        return None
    if isinstance(x, (int, float)):
        return float(x)
    if isinstance(x, str):
        s = x.replace(",", "")
        m = re.search(r"-?\d+(?:\.\d+)?", s)
        if m:
            try:
                return float(m.group(0))
            except ValueError:
                return None
    return None


def fmt(x, nd=2):
    if x is None:
        return "?"
    if isinstance(x, float):
        if abs(x - round(x)) < 1e-9:
            return str(int(round(x)))
        return f"{x:.{nd}f}".rstrip("0").rstrip(".")
    return str(x)


def parse_date(s):
    if not s:
        return None
    m = re.search(r"(\d{4})[-/.年](\d{1,2})[-/.月](\d{1,2})", str(s))
    if not m:
        return None
    try:
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def as_bool(v):
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return bool(v)
    if isinstance(v, str):
        return v.strip().lower() in ("true", "yes", "y", "1", "是", "有", "required", "involved")
    return False


def truthy_or_nonempty(v):
    if isinstance(v, (list, tuple, dict)):
        return len(v) > 0
    return as_bool(v)


def key_num(v):
    n = num(v)
    return n if n is not None else str(v).strip().lower()


# --------------------------------------------------------------------------- domains
def resolve_domains(analysis):
    contracts = analysis.get("contracts", {}) or {}
    entries = []
    for d in contracts.get("domains", []) or []:
        if isinstance(d, dict) and d.get("parameter"):
            entries.append(dict(d, _inferred=False, _source="contracts.domains"))
    for d in contracts.get("inferred_device_limits", []) or []:
        if isinstance(d, dict) and d.get("parameter"):
            entries.append(dict(d, _inferred=True, _source="inferred_device_limits"))
    groups = {}
    for d in entries:
        p = str(d.get("parameter"))
        g = groups.setdefault(p, {
            "parameter": p, "unit": d.get("unit", "") or "", "entries": [], "kinds": [],
            "sources": [], "lower": None, "upper": None, "allowed_sets": [], "step": None,
            "inferred_used": False, "notes": [],
        })
        g["entries"].append({k: v for k, v in d.items() if not k.startswith("_")})
        if d.get("unit") and not g["unit"]:
            g["unit"] = str(d["unit"])
        kind = str(d.get("kind") or "").strip()
        if kind and kind not in g["kinds"]:
            g["kinds"].append(kind)
        if d.get("source_ref") and d["source_ref"] not in g["sources"]:
            g["sources"].append(d["source_ref"])
        if d.get("_inferred"):
            g["inferred_used"] = True
            g.setdefault("inferred_from", []).append(d.get("inferred_from", ""))
        lo, hi, step = num(d.get("min")), num(d.get("max")), num(d.get("step"))
        if lo is not None:
            g["lower"] = lo if g["lower"] is None else max(g["lower"], lo)
        if hi is not None:
            g["upper"] = hi if g["upper"] is None else min(g["upper"], hi)
        if step is not None and step > 0:
            g["step"] = step if g["step"] is None else max(g["step"], step)
        allowed = d.get("allowed")
        if isinstance(allowed, dict):
            allowed = list(allowed.keys())
        if isinstance(allowed, list) and allowed:
            g["allowed_sets"].append(allowed)

    out = []
    for p, g in groups.items():
        allowed_vals = None
        if g["allowed_sets"]:
            allowed_vals = list(g["allowed_sets"][0])
            for s in g["allowed_sets"][1:]:
                allowed_vals = [v for v in allowed_vals if any(key_num(v) == key_num(x) for x in s)]
            # numeric sort if possible
            try:
                allowed_vals = sorted(allowed_vals, key=lambda x: float(x))
            except (TypeError, ValueError):
                allowed_vals = sorted(allowed_vals, key=lambda x: str(x))
        lo, hi = g["lower"], g["upper"]
        status = "ok"
        notes = list(g["notes"])
        if lo is not None and hi is not None and lo > hi + EPS:
            status = "conflict"
            notes.append(f"lower bound {fmt(lo)} > upper bound {fmt(hi)} (conflicting constraints)")
        if allowed_vals is not None:
            # filter allowed by bounds
            filtered = []
            for v in allowed_vals:
                n = num(v)
                if n is not None:
                    if lo is not None and n < lo - EPS:
                        continue
                    if hi is not None and n > hi + EPS:
                        continue
                filtered.append(v)
            if not filtered:
                status = "conflict"
                notes.append("allowed values are empty after intersecting bounds")
            allowed_vals = filtered
            feas_min = num(allowed_vals[0]) if num(allowed_vals[0]) is not None else None
            feas_max = num(allowed_vals[-1]) if num(allowed_vals[-1]) is not None else None
        else:
            feas_min, feas_max = lo, hi
            if lo is None and hi is None and status == "ok":
                status = "unbounded"
                notes.append("no bounds or allowed values given")
        feasible_count = None
        if allowed_vals is not None:
            feasible_count = len(allowed_vals)
        elif feas_min is not None and feas_max is not None:
            step = g["step"]
            feasible_count = (int(math.floor((feas_max - feas_min) / step + EPS)) + 1) if step else None
        out.append({
            "parameter": p,
            "unit": g["unit"],
            "feasible_min": feas_min,
            "feasible_max": feas_max,
            "allowed_values": allowed_vals,
            "step": g["step"],
            "status": status,
            "kind": ",".join(g["kinds"]),
            "constraint_sources": g["sources"],
            "entries": g["entries"],
            "inferred_bound_used": g["inferred_used"],
            "inferred_from": g.get("inferred_from", []),
            "feasible_count": feasible_count,
            "notes": notes,
        })
    out.sort(key=lambda d: d["parameter"])
    return out


def check_value(value, dom):
    """Return (ok, reason, detail). ok=None when the value cannot be evaluated."""
    if dom is None:
        return None, "no_domain", f"parameter {value!r} has no declared domain"
    if dom["status"] == "conflict":
        return False, "domain_conflict", "; ".join(dom.get("notes", []))
    if dom["status"] == "unbounded":
        return None, "unbounded", "no bounds/allowed values"
    if value is None or (isinstance(value, str) and not value.strip()):
        return None, "missing_value", "plan does not specify a value"
    v = num(value)
    if dom.get("allowed_values") is not None:
        ok = any(
            (v is not None and num(a) is not None and abs(v - num(a)) < EPS)
            or (v is None and str(value).strip().lower() == str(a).strip().lower())
            for a in dom["allowed_values"]
        )
        if not ok:
            return False, "not_in_allowed", f"value {value!r} not in allowed {dom['allowed_values']}"
        return True, "ok", f"value {value!r} in allowed set"
    if v is None:
        return None, "non_numeric", f"value {value!r} cannot be compared with numeric bounds"
    if dom.get("feasible_min") is not None and v < dom["feasible_min"] - EPS:
        return False, "below_min", f"value {fmt(v)} < feasible_min {fmt(dom['feasible_min'])}"
    if dom.get("feasible_max") is not None and v > dom["feasible_max"] + EPS:
        return False, "above_max", f"value {fmt(v)} > feasible_max {fmt(dom['feasible_max'])}"
    step = dom.get("step")
    if step:
        base = dom.get("feasible_min")
        if base is None:
            return False, "off_step_grid", "step defined without a lower bound to anchor the grid"
        k = (v - base) / step
        if abs(k - round(k)) > 1e-4:
            return False, "off_step_grid", f"value {fmt(v)} is off the step-{fmt(step)} grid anchored at {fmt(base)}"
    return True, "ok", "within feasible bounds"


# --------------------------------------------------------------------------- responses
def linear_metric_pred(model, params, metric):
    """Evaluate a linear/quadratic metric model. Returns (value, missing_params)."""
    intercept = num(model.get("intercept")) or 0.0
    coefficients = model.get("coefficients")
    terms = model.get("terms")
    val = intercept
    missing = []
    if isinstance(coefficients, dict):
        for p, c in coefficients.items():
            cv = num(c)
            pv = num(params.get(p))
            if cv is None:
                continue
            if pv is None:
                missing.append(p)
                continue
            val += cv * pv
        if model.get("quadratic") is True:
            q = model.get("quadratic_coefficients") or {}
            if isinstance(q, dict):
                for p, c in q.items():
                    cv = num(c)
                    pv = num(params.get(p))
                    if cv is not None and pv is not None:
                        val += cv * pv * pv
        return val, missing
    if isinstance(terms, list):
        for t in terms:
            if not isinstance(t, dict):
                continue
            cv = num(t.get("coef") if t.get("coef") is not None else t.get("coefficient"))
            if cv is None:
                continue
            p = t.get("param") or t.get("parameter") or t.get("name")
            power = int(num(t.get("power")) or 1)
            if p:
                pv = num(params.get(p))
                if pv is None:
                    missing.append(p)
                    continue
                val += cv * (pv ** power)
            elif isinstance(t.get("params"), list) and len(t["params"]) == 2:
                a, b = [num(params.get(x)) for x in t["params"]]
                if a is None or b is None:
                    missing.extend([x for x in t["params"] if num(params.get(x)) is None])
                    continue
                val += cv * a * b
        return val, missing
    return None, ["no intercept/coefficients"]


def predict_from_model(model, params, metric_names):
    """Handle several response_model shapes. Returns {method, predictions, notes}."""
    preds, notes = {}, []
    if not isinstance(model, dict):
        return {"method": "unavailable", "predictions": {}, "notes": ["response_model is not an object"]}

    def eval_one(mdl, name):
        if not isinstance(mdl, dict):
            return None
        if isinstance(mdl.get("coefficients"), dict) or isinstance(mdl.get("terms"), list):
            val, missing = linear_metric_pred(mdl, params, name)
            if val is not None:
                if missing:
                    notes.append(f"model for {name}: missing parameter(s) {missing}")
                return val
        return None

    # shape A: {"metrics": {name: model}}
    if isinstance(model.get("metrics"), dict):
        for name, mdl in model["metrics"].items():
            v = eval_one(mdl, name)
            if v is not None:
                preds[str(name)] = v
        return {"method": f"response_model({model.get('type', 'metrics')})", "predictions": preds, "notes": notes}

    # shape B: dict metric -> model
    metric_like = [k for k in model.keys() if k not in (
        "type", "kind", "metric", "name", "source_ref", "intercept", "coefficients", "terms",
        "quadratic", "quadratic_coefficients", "unit", "description", "notes", "target", "direction",
    ) and isinstance(model[k], dict)]
    if metric_like and not (isinstance(model.get("coefficients"), dict) or isinstance(model.get("terms"), list)):
        for name in metric_like:
            v = eval_one(model[name], name)
            if v is not None:
                preds[name] = v
        if preds:
            return {"method": "response_model(per-metric)", "predictions": preds, "notes": notes}

    # shape C: single model with metric/name
    target_names = []
    if model.get("metric"):
        target_names = [str(model["metric"])]
    elif model.get("name"):
        target_names = [str(model["name"])]
    elif len(metric_names) == 1:
        target_names = list(metric_names)
    for name in target_names:
        v = eval_one(model, name)
        if v is not None:
            preds[name] = v
    return {
        "method": f"response_model({model.get('type', 'linear')})" if preds else "unavailable",
        "predictions": preds,
        "notes": notes,
    }


def knn_predict(historical, params, domains_by_name, metric_names):
    preds, notes, neighbors = {}, [], {}
    for metric in metric_names:
        rows = []
        for h in historical:
            y = (h.get("responses") or {}).get(metric)
            if y is None:
                continue
            hp = h.get("parameters") or {}
            common = [k for k in hp if k in params]
            if not common:
                continue
            d2 = 0.0
            for k in common:
                a, b = num(hp.get(k)), num(params.get(k))
                if a is None or b is None:
                    continue
                dom = domains_by_name.get(k) or {}
                lo, hi = dom.get("feasible_min"), dom.get("feasible_max")
                rng = (hi - lo) if (lo is not None and hi is not None and hi > lo) else None
                if rng is None:
                    scale = max(abs(a), abs(b), 1.0)
                else:
                    scale = rng
                d2 += ((a - b) / scale) ** 2
            rows.append((math.sqrt(d2), float(y), h.get("id", "")))
        if not rows:
            continue
        rows.sort(key=lambda r: r[0])
        k = min(3, len(rows))
        top = rows[:k]
        weights = [1.0 / (d + 1e-6) for d, _, _ in top]
        ws = sum(weights)
        pred = sum(w * y for w, (_, y, _) in zip(weights, top)) / ws
        ys = [y for _, y, _ in top]
        preds[metric] = pred
        neighbors[metric] = {
            "k": k,
            "neighbors": [{"id": rid, "distance": d, "value": y} for d, y, rid in top],
            "spread": max(ys) - min(ys),
            "min": min(ys),
            "max": max(ys),
        }
        notes.append(f"kNN prediction for {metric}: k={k}, spread={fmt(max(ys)-min(ys))}")
    return preds, neighbors, notes


def predict_responses(analysis, params, domains_by_name, metric_names):
    """Return {predictions, method, uncertainty, neighbors, notes}."""
    preds = dict((params.get("_predictions") or {}))
    method = ""
    uncertainty = {}
    neighbors = {}
    notes = []
    # predictions carried on the plan
    if preds:
        method = "input-stated prediction"
        # uncertainty: plan may carry ranges
    # map single value to single metric
    if "_value" in preds and len(metric_names) == 1 and metric_names[0] not in preds:
        preds[metric_names[0]] = preds.pop("_value")
    # explicit model
    model = analysis.get("response_model")
    if not preds and isinstance(model, dict):
        res = predict_from_model(model, params, metric_names)
        if res["predictions"]:
            preds.update(res["predictions"])
            method = res["method"]
            notes.extend(res["notes"])
    # historical nearest neighbour
    hist = analysis.get("historical_data") or []
    if not preds and hist:
        kp, kn, kn_notes = knn_predict(hist, params, domains_by_name, metric_names)
        if kp:
            preds.update(kp)
            method = "historical kNN (k<=3, inverse-distance)"
            neighbors = kn
            for m, info in kn.items():
                uncertainty[m] = f"historical spread {fmt(info['spread'])} (min {fmt(info['min'])}, max {fmt(info['max'])}; k={info['k']})"
            notes.extend(kn_notes)
    if not preds:
        method = "unavailable"
    return {
        "predictions": preds,
        "method": method,
        "uncertainty": uncertainty,
        "neighbors": neighbors,
        "notes": notes,
    }


def metric_result(name, metric, pred, default_target=None):
    """Evaluate one metric for a predicted value."""
    direction = (metric or {}).get("direction") or ""
    target = (metric or {}).get("target")
    if target is None and default_target is not None:
        target = default_target
    min_acc = (metric or {}).get("min_acceptable")
    max_acc = (metric or {}).get("max_acceptable")
    out = {
        "name": name,
        "predicted": pred,
        "target": target,
        "direction": direction,
        "met": None,
        "acceptable": None,
        "status": "unverified",
        "margin": None,
        "score": None,
    }
    if pred is None:
        return out
    out["status"] = "predicted"
    if target is not None:
        if direction == "min":
            out["met"] = pred <= target + EPS
            out["margin"] = target - pred
        else:
            out["met"] = pred >= target - EPS if direction == "max" else None
            out["margin"] = pred - target
        if out["met"] is None and direction == "":
            out["met"] = False if target is not None else None
    if min_acc is not None:
        out["acceptable"] = pred >= min_acc - EPS
    if max_acc is not None:
        out["acceptable"] = (out["acceptable"] if out["acceptable"] is not None else True) and pred <= max_acc + EPS
    # normalised achievement in [0, 1.5]
    score = None
    if direction == "max" and target is not None:
        lo = min_acc if min_acc is not None else 0.0
        if abs(target - lo) > EPS:
            score = (pred - lo) / (target - lo)
        elif alt_nonzero(target):
            score = pred / target
    elif direction == "min" and target is not None:
        hi = max_acc if max_acc is not None else None
        if hi is not None and abs(hi - target) > EPS:
            score = (hi - pred) / (hi - target)
        elif pred > EPS:
            score = target / pred
    if score is not None:
        out["score"] = max(0.0, min(1.5, score))
    return out


def alt_nonzero(x):
    return abs(x) > EPS


# --------------------------------------------------------------------------- plan arithmetic
def cost_calc(plan):
    items = plan.get("line_items") or []
    out, subtotal, missing, lead_known, lead_missing = [], 0.0, [], [], []
    known_lead = 0.0
    for it in items:
        qty = num(it.get("qty"))
        up = num(it.get("unit_price"))
        lead = num(it.get("lead_time_days"))
        row = {
            "item": it.get("item", ""),
            "qty": qty,
            "unit_price": up,
            "lead_time_days": lead,
            "currency": it.get("currency", ""),
            "category": it.get("category", ""),
            "equipment_id": it.get("equipment_id", ""),
            "source_ref": it.get("source_ref", ""),
            "subtotal": None,
        }
        if up is None:
            missing.append(it.get("item", "?"))
        else:
            row["subtotal"] = (qty if qty is not None else 1.0) * up
            subtotal += row["subtotal"]
        if lead is None:
            lead_missing.append(it.get("item", "?"))
        else:
            known_lead = max(known_lead, lead)
        out.append(row)
    stated = num(plan.get("stated_total_cost"))
    warnings = []
    if items and not missing:
        total = subtotal
        source = "sum(line_items qty*unit_price)"
        if stated is not None and abs(stated - total) > max(1.0, 0.01 * abs(total)):
            warnings.append(f"stated total cost {fmt(stated)} differs from computed {fmt(total)}; computed value used")
    elif items and missing:
        total = None
        source = "partial: missing unit prices"
    elif stated is not None:
        total = stated
        source = "stated total cost (no line items)"
    else:
        total = None
        source = "missing"
    lead_time = None
    if items:
        if lead_missing:
            warnings.append(f"missing lead time for item(s) {lead_missing}; max over known items used")
            lead_time = known_lead if any(num(it.get("lead_time_days")) is not None for it in items) else None
        else:
            lead_time = known_lead
    return {
        "items": out,
        "subtotal": subtotal if items else None,
        "total": total,
        "currency": next((it.get("currency") for it in items if it.get("currency")), "") or "",
        "source": source,
        "missing_prices": missing,
        "lead_time_days": lead_time,
        "lead_time_missing_items": lead_missing,
        "stated_total_cost": stated,
        "warnings": warnings,
    }


def steps_calc(steps):
    if not steps:
        return {"critical_path_days": None, "nodes": [], "cycles": [], "missing_duration": [], "order": "none"}
    nodes = {}
    missing = []
    for i, s in enumerate(steps):
        sid = str(s.get("id") or f"S{i+1}")
        d = num(s.get("duration_days"))
        if d is None:
            missing.append(sid)
            d = 0.0
        runs = num(s.get("runs"))
        runs = 1.0 if runs is None or runs <= 0 else runs
        wait = num(s.get("waiting_days")) or 0.0
        nodes[sid] = {"dur": d * runs + wait, "deps": [str(x) for x in (s.get("depends_on") or [])], "equipment_id": s.get("equipment_id", "")}
    cycles = []
    state = {}

    def visit(n, stack):
        if state.get(n) == 2:
            return
        if state.get(n) == 1:
            cycles.append(" -> ".join(stack + [n]))
            return
        state[n] = 1
        for dep in nodes.get(n, {}).get("deps", []):
            if dep in nodes:
                visit(dep, stack + [n])
        state[n] = 2

    for n in nodes:
        visit(n, [])
    memo, chain_memo = {}, {}

    def longest(n):
        if n in memo:
            return memo[n], chain_memo[n]
        best, best_chain = 0.0, []
        for dep in nodes[n]["deps"]:
            if dep in nodes:
                v, ch = longest(dep)
                if v > best:
                    best, best_chain = v, ch
        memo[n] = best + nodes[n]["dur"]
        chain_memo[n] = best_chain + [n]
        return memo[n], chain_memo[n]

    cp = 0.0
    chain = []
    for n in nodes:
        v, ch = longest(n)
        if v >= cp:
            cp, chain = v, ch
    ordered = []
    if cycle_free(cycles):
        ordered = [n for n in nodes]
    return {
        "critical_path_days": cp,
        "critical_chain": chain,
        "nodes": [{"id": n, **nodes[n]} for n in nodes],
        "cycles": cycles,
        "missing_duration": missing,
        "order": ordered,
    }


def cycle_free(cycles):
    return not cycles


def resources_calc(resources, used_ids):
    by_id = {str(r.get("equipment_id")): r for r in resources or []}
    out, wait = [], 0.0
    statuses = []
    for eid in sorted(set(x for x in used_ids if x)):
        r = by_id.get(eid)
        if r is None:
            out.append({"equipment_id": eid, "status": "not_listed", "booking_wait_days": None, "source_ref": ""})
            statuses.append(("not_listed", eid))
            continue
        status = str(r.get("status") or "not_specified").lower()
        bw = num(r.get("booking_wait_days"))
        pl = num(r.get("purchase_lead_days"))
        out.append({
            "equipment_id": eid,
            "name": r.get("name", ""),
            "status": status,
            "booking_wait_days": bw,
            "purchase_lead_days": pl,
            "source_ref": r.get("source_ref", ""),
        })
        statuses.append((status, eid))
        if status in ("available", "external", "owned", "in_house"):
            wait = max(wait, bw or 0.0)
        elif status in ("purchase", "procurement", "to_purchase"):
            wait = max(wait, pl or bw or 0.0)
        else:
            wait = max(wait, bw or 0.0)
    return out, wait, statuses


def ethics_calc(plan_ethics, top_ethics):
    merged = {}
    if isinstance(top_ethics, dict):
        merged.update(top_ethics)
    if isinstance(plan_ethics, dict):
        merged.update(plan_ethics)
    if not merged:
        return {"involved": False, "status": "not_applicable", "approval_days": 0.0, "lead_days": None, "flags": []}
    flags = []
    for k in ("humans", "human_subjects", "human_samples", "animals", "animal", "hazardous_reagents",
              "hazardous", "biohazard", "radioactive", "personal_data", "personal_information", "human_data",
              "clinical", "patients", "genetic_data"):
        if k in merged and truthy_or_nonempty(merged[k]):
            flags.append(k)
    if as_bool(merged.get("approval_required")):
        flags.append("approval_required")
    status = str(merged.get("approval_status") or merged.get("approval") or merged.get("irb_status") or "").strip().lower()
    involved = bool(flags) or (status not in ("", "not_applicable", "not_required", "none", "no"))
    if not involved:
        return {"involved": False, "status": status or "not_applicable", "approval_days": 0.0, "lead_days": None, "flags": flags}
    lead = num(merged.get("approval_lead_days") or merged.get("lead_days") or merged.get("approval_days"))
    if status in ("approved", "granted", "obtained", "yes"):
        return {"involved": True, "status": "approved", "approval_days": 0.0, "lead_days": lead, "flags": flags}
    if status in ("", "not_mentioned", "unknown", "not_specified", "none"):
        return {"involved": True, "status": status or "not_mentioned", "approval_days": lead or 0.0, "lead_days": lead, "flags": flags}
    return {"involved": True, "status": status, "approval_days": lead or 0.0, "lead_days": lead, "flags": flags}


def samples_calc(plan, global_samples):
    s = plan.get("samples") or {}
    g = global_samples or {}
    merged = {}
    if isinstance(g, dict):
        merged.update(g)
    if isinstance(s, dict):
        merged.update({k: v for k, v in s.items() if v is not None})
    if not merged:
        return {"required": None, "available": None, "yield_factor": None, "effective": None, "status": "unknown", "unit": "", "source_ref": ""}
    req = num(merged.get("required"))
    avail = num(merged.get("available"))
    yf = num(merged.get("yield_factor"))
    if yf is None:
        yf = 1.0
    if req is None or avail is None:
        return {"required": req, "available": avail, "yield_factor": yf, "effective": None, "status": "unknown",
                "unit": merged.get("unit", ""), "source_ref": merged.get("source_ref", "")}
    eff = avail * yf
    status = "sufficient" if eff + EPS >= req else "insufficient"
    return {"required": req, "available": avail, "yield_factor": yf, "effective": eff, "status": status,
            "unit": merged.get("unit", ""), "source_ref": merged.get("source_ref", ""), "deficit": max(0.0, req - eff)}


def eval_validation(v, plan_calc, analysis, contracts):
    """Evaluate one required-validation rule. result: passed True/False/None."""
    t = str(v.get("type") or "").lower()
    out = {"id": v.get("id", ""), "type": t, "rule_source_ref": v.get("source_ref", ""), "evaluated": True,
           "passed": None, "value": None, "limit": None, "detail": "", "code": "not_evaluated"}
    budget = contracts.get("budget") or {}
    deadline = contracts.get("deadline") or {}
    if t in ("budget_leq", "cost_leq", "under_budget", "cost_at_most") or (("budget" in t or "cost" in t) and "per" not in t):
        limit = num(v.get("limit"))
        if limit is None:
            limit = num(budget.get("limit"))
        out["limit"] = limit
        out["value"] = plan_calc["cost"]["total"]
        if out["value"] is None or limit is None:
            out["evaluated"] = False
            out["detail"] = "cost or budget limit unknown"
        else:
            out["passed"] = out["value"] <= limit + EPS
            out["detail"] = f"cost {fmt(out['value'])} <= limit {fmt(limit)}"
            out["code"] = "budget_ok" if out["passed"] else "over_budget"
    elif t in ("time_leq", "duration_leq", "deadline_leq", "within_deadline") or (("time" in t or "duration" in t or "deadline" in t) and "per" not in t):
        limit = num(v.get("limit"))
        if limit is None:
            limit = num(deadline.get("max_days"))
        out["limit"] = limit
        out["value"] = plan_calc["total_duration_days"]
        if out["value"] is None or limit is None:
            out["evaluated"] = False
            out["detail"] = "duration or time limit unknown"
        else:
            out["passed"] = out["value"] <= limit + EPS
            out["detail"] = f"duration {fmt(out['value'])} <= limit {fmt(limit)}"
            out["code"] = "time_ok" if out["passed"] else "over_time"
    elif t in ("samples_geq", "sample_geq", "samples_at_least") or "sample" in t:
        limit = num(v.get("limit"))
        if limit is None:
            limit = plan_calc["samples"]["required"]
        out["limit"] = limit
        out["value"] = plan_calc["samples"]["effective"]
        if out["value"] is None or limit is None:
            out["evaluated"] = False
            out["detail"] = "sample availability or requirement unknown"
        else:
            out["passed"] = out["value"] + EPS >= limit
            out["detail"] = f"available {fmt(out['value'])} >= required {fmt(limit)}"
            out["code"] = "samples_ok" if out["passed"] else "insufficient_samples"
    elif t.startswith("param") or "in_domain" in t or "within_domain" in t:
        param = v.get("parameter") or v.get("param")
        pc = next((x for x in plan_calc["parameter_checks"] if x["parameter"] == param), None)
        out["parameter"] = param
        if pc is None:
            out["evaluated"] = False
            out["detail"] = f"parameter {param} not present in plan"
        elif pc["ok"] is None:
            out["evaluated"] = False
            out["detail"] = pc["reason"]
        else:
            out["passed"] = bool(pc["ok"])
            out["value"] = pc["value"]
            out["detail"] = pc["detail"]
            out["code"] = "param_ok" if out["passed"] else "param_out_of_domain"
    elif "resource" in t or "equipment" in t:
        eid = v.get("equipment_id") or v.get("equipment") or v.get("device")
        rc = next((x for x in plan_calc["resources_used"] if x["equipment_id"] == eid), None)
        out["equipment_id"] = eid
        if rc is None:
            out["evaluated"] = False
            out["detail"] = f"equipment {eid} not used by plan"
        else:
            st = rc["status"]
            if st in ("available", "external", "owned", "in_house"):
                out["passed"] = True
                out["code"] = "resource_ok"
            elif st == "missing":
                out["passed"] = False
                out["code"] = "resource_missing"
            elif st in ("purchase", "procurement", "to_purchase"):
                out["passed"] = None
                out["code"] = "resource_purchase"
            else:
                out["passed"] = None
                out["code"] = "resource_status_unknown"
            out["value"] = st
            out["detail"] = f"equipment {eid} status={st}"
    elif "response" in t or "metric" in t or "target" in t or "yield" in t or "outcome" in t:
        metric = v.get("metric") or v.get("response") or v.get("variable")
        mr = (plan_calc.get("response_eval") or {}).get(metric)
        out["metric"] = metric
        if mr is None or mr.get("predicted") is None:
            out["evaluated"] = False
            out["detail"] = f"no predicted response for metric {metric}"
        else:
            target = v.get("limit") if v.get("limit") is not None else num(v.get("target"))
            if target is None:
                target = mr.get("target")
            out["value"] = mr["predicted"]
            out["limit"] = target
            if target is None:
                out["evaluated"] = False
                out["detail"] = "target unknown"
            else:
                direction = (v.get("direction") or "").lower() or (analysis.get("contracts", {}).get("response_metrics") or [{}])[0].get("direction") or "max"
                if "min" in t or direction in ("min", "minimize", "lower"):
                    out["passed"] = out["value"] <= target + EPS
                else:
                    out["passed"] = out["value"] >= target - EPS
                out["detail"] = f"predicted {fmt(out['value'])} vs target {fmt(target)}"
                out["code"] = "response_target_ok" if out["passed"] else "response_target_missed"
    elif "risk" in t:
        risks = plan_calc.get("risk_summary") or []
        missing = [r["id"] for r in risks if not r.get("mitigation") or ("fallback" in t and not r.get("fallback"))]
        out["passed"] = not missing
        out["value"] = len(risks) - len(missing)
        out["limit"] = len(risks)
        out["detail"] = f"risks without required mitigation/fallback: {missing}" if missing else "all risks have mitigation/fallback"
        out["code"] = "risks_ok" if out["passed"] else "risk_unmitigated"
    elif "conflict" in t or "consistent" in t:
        conflict = [d for d in plan_calc.get("domain_checks_global", []) if d["status"] == "conflict"]
        out["passed"] = not conflict
        out["detail"] = f"constraint conflicts: {[d['parameter'] for d in conflict]}" if conflict else "no constraint conflict"
        out["code"] = "no_conflict" if out["passed"] else "constraint_conflict"
    else:
        out["evaluated"] = False
        out["detail"] = f"unsupported validation type {t!r}; handle manually"
        out["code"] = "not_evaluated"
    return out


# --------------------------------------------------------------------------- search
def vdc(n, base):
    value, denom = 0.0, 1.0
    while n > 0:
        n, rem = divmod(n, base)
        denom *= base
        value += rem / denom
    return value


def domain_values(dom, cap=120):
    """Discrete value list for the search design."""
    if dom["status"] != "ok":
        return []
    if dom.get("allowed_values") is not None:
        return list(dom["allowed_values"])
    lo, hi, step = dom.get("feasible_min"), dom.get("feasible_max"), dom.get("step")
    if lo is None and hi is None:
        return []
    if lo is not None and hi is not None:
        if abs(hi - lo) < EPS:
            return [lo]
        if step:
            vals = []
            k = 0
            while lo + k * step <= hi + EPS and len(vals) < cap:
                vals.append(round(lo + k * step, 10))
                k += 1
            return vals
        return [round(lo + (hi - lo) * i / 6, 10) for i in range(7)]
    if lo is not None:
        return [lo, round(lo * 1.25, 10) if lo > 0 else lo + 1, round(lo * 1.5, 10) if lo > 0 else lo + 2]
    if hi is not None:
        return [round(hi * 0.5, 10), round(hi * 0.75, 10), hi]
    return []


def enumerate_space(domains, plans, cap=3000, max_points=800):
    """Return list of parameter dicts (order preserved by domain name)."""
    names = [d["parameter"] for d in domains if d["status"] == "ok"]
    values = {d["parameter"]: domain_values(d) for d in domains if d["status"] == "ok"}
    names = [n for n in names if values.get(n)]
    if not names:
        return [], 0, "empty"
    total = 1
    for n in names:
        total *= len(values[n])
    pool = []
    seen = set()

    def add(pt):
        key = tuple(json.dumps(pt[n], ensure_ascii=False, sort_keys=True) for n in names)
        if key not in seen:
            seen.add(key)
            pool.append(pt)

    if total <= cap:
        for combo in itertools.product(*[values[n] for n in names]):
            add(dict(zip(names, combo)))
        mode = "grid_enumeration"
    else:
        bases = [2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47]
        count = min(max_points, 500)
        for i in range(count):
            pt = {}
            for j, n in enumerate(names):
                base = bases[j % len(bases)]
                u = vdc(i + 1, base)
                vals = values[n]
                pt[n] = vals[min(len(vals) - 1, int(u * len(vals)))]
            add(pt)
        mode = "halton_screening"
    # include candidate plan parameter vectors where they are in-domain
    for p in plans:
        params = p.get("parameters") or {}
        pt, ok = {}, True
        for n in names:
            if n not in params:
                ok = False
                break
            pt[n] = params[n]
        if ok:
            add(pt)
    return pool, total, mode


def choose_initial(pool, init_n, score_fn, incumbent_params, dom_by_name):
    """Select initial points: incumbent, best predicted, then max-min distance."""
    if not pool:
        return []
    names = list(pool[0].keys())

    def vec(pt):
        return [num(pt[n]) if num(pt[n]) is not None else hash(str(pt[n])) % 997 for n in names]

    norms = []
    for n in names:
        vals = [num(pt[n]) for pt in pool if num(pt[n]) is not None]
        if vals and max(vals) > min(vals):
            norms.append(max(vals) - min(vals))
        else:
            norms.append(1.0)

    def dist(a, b):
        va, vb = vec(a), vec(b)
        return math.sqrt(sum(((x - y) / norms[i]) ** 2 for i, (x, y) in enumerate(zip(va, vb))))

    selected, selected_idx = [], set()

    def add_idx(idx, basis):
        if idx in selected_idx:
            return
        selected_idx.add(idx)
        selected.append({"index": idx, "basis": basis})

    # incumbent
    if incumbent_params:
        for i, pt in enumerate(pool):
            if all(str(pt.get(n)) == str(incumbent_params.get(n)) for n in names):
                add_idx(i, "incumbent_plan")
                break
    # best predicted
    scored = [(i, score_fn(pt)) for i, pt in enumerate(pool)]
    scored_val = [(i, s) for i, s in scored if s is not None]
    scored_val.sort(key=lambda x: -x[1])
    for i, s in scored_val:
        if len(selected) >= init_n:
            break
        if i not in selected_idx:
            add_idx(i, "best_predicted")
            break
    # centre
    if len(selected) < init_n:
        centre = {}
        for n, d in dom_by_name.items():
            if n not in names:
                continue
            lo, hi = d.get("feasible_min"), d.get("feasible_max")
            if lo is not None and hi is not None:
                centre[n] = round((lo + hi) / 2, 10)
            elif d.get("allowed_values"):
                av = d["allowed_values"]
                centre[n] = av[len(av) // 2]
        if len(centre) == len(names):
            for i, pt in enumerate(pool):
                if all(str(pt[n]) == str(centre[n]) for n in names):
                    add_idx(i, "domain_centre")
                    break
    # max-min diversity
    while len(selected) < init_n and len(selected_idx) < len(pool):
        best_i, best_d = None, -1.0
        for i, pt in enumerate(pool):
            if i in selected_idx:
                continue
            dmin = min(dist(pt, pool[j]) for j in selected_idx) if selected_idx else 0.0
            if dmin > best_d:
                best_i, best_d = i, dmin
        if best_i is None:
            break
        add_idx(best_i, "maximin_diversity")
    return [{"index": i, "basis": b, "parameters": pool[i]} for i, b in
            [(s["index"], s["basis"]) for s in selected]]


def expected_search_response(analysis, params, domains_by_name, metric_names):
    res = predict_responses(analysis, params, domains_by_name, metric_names)
    return res


def build_search(analysis, calc_plans, domains, ranking, contracts, selected_plan, assumptions):
    """Design a budget-aware search. Returns dict."""
    metrics = contracts.get("response_metrics") or []
    metric_names = [m["name"] for m in metrics]
    dom_by_name = {d["parameter"]: d for d in domains}
    conflicts = [d["parameter"] for d in domains if d["status"] == "conflict"]
    cost_pr = contracts.get("cost_per_run") or {}
    cost_per_point = num(cost_pr.get("amount")) if isinstance(cost_pr, dict) else None
    cost_source = cost_pr.get("source_ref", "") if isinstance(cost_pr, dict) else ""
    if cost_per_point is None:
        for p in calc_plans:
            total, runs = p["cost"]["total"], num(p.get("runs"))
            if total is not None and runs and runs > 0:
                cost_per_point = total / runs
                cost_source = f"{p['plan_id']}.cost.total / runs ({fmt(runs)})"
                break
    time_per_point = num(contracts.get("time_per_point_days"))
    sb = contracts.get("search_budget") or {}
    budget_limit = num((contracts.get("budget") or {}).get("limit"))
    deadline = contracts.get("deadline") or {}
    time_limit = num(sb.get("max_time_days")) or num(deadline.get("max_days"))

    assumptions = list(assumptions)
    if conflicts:
        return {
            "status": "blocked_by_conflict",
            "method": "not_started",
            "rationale": f"feasible domain is empty for parameter(s) {conflicts}; no search can satisfy all constraints",
            "conflicting_parameters": conflicts,
            "initial_points": [],
            "rounds": [],
            "stopping_criteria": [
                "stop before any run: resolve the constraint conflict or obtain an approved relaxation",
                "after an approved relaxation, re-run the domain intersection before designing any point",
            ],
            "fallback": "report the conflict to the PI; do not silently drop a safety/material/device limit",
            "budget": {"max_points": 0, "planned_points": 0, "cost_per_point": cost_per_point,
                       "total_cost": 0.0, "limit": budget_limit, "within_budget": True},
            "assumptions": assumptions,
        }

    pool, total_space, pool_mode = enumerate_space(domains, analysis.get("plans") or [])
    if not pool:
        return {
            "status": "no_feasible_point",
            "method": "not_started",
            "rationale": "no feasible parameter point could be generated (domain unbounded or empty)",
            "initial_points": [], "rounds": [],
            "stopping_criteria": [
                "stop: fix the parameter domains first",
                "define at least one allowed value or finite min/max per key parameter before searching",
            ],
            "fallback": "complete the parameter domains before searching",
            "budget": {"max_points": 0, "planned_points": 0, "cost_per_point": cost_per_point,
                       "total_cost": 0.0, "limit": budget_limit, "within_budget": True},
            "assumptions": assumptions,
        }

    def score_pt(pt):
        res = predict_responses(analysis, pt, dom_by_name, metric_names)
        preds = res["predictions"]
        if not preds:
            return None
        ys = []
        for m in metrics:
            mr = metric_result(m["name"], m, preds.get(m["name"]))
            if mr["score"] is not None:
                ys.append((mr["score"], num(m.get("weight")) or 1.0))
            elif mr["met"] is not None:
                ys.append((1.0 if mr["met"] else 0.0, num(m.get("weight")) or 1.0))
        if not ys:
            return None
        w = sum(x[1] for x in ys)
        return sum(x[0] * x[1] for x in ys) / w if w else None

    incumbent = (selected_plan or {}).get("parameters") if selected_plan else None
    # incumbent must be in-domain (it is, if selected plan was feasible/conditional)
    if incumbent:
        ok_inc = True
        for n, v in incumbent.items():
            dom = dom_by_name.get(n)
            if dom is None:
                ok_inc = False
                break
            ok, _, _ = check_value(v, dom)
            if ok is not True:
                ok_inc = False
                break
        if not ok_inc:
            incumbent = None

    # determine max points
    max_points = num(sb.get("max_points"))
    max_points_src = "search_budget.max_points"
    if max_points is None:
        if budget_limit is not None and cost_per_point:
            max_points = int(budget_limit // cost_per_point)
            max_points_src = "floor(budget.limit / cost_per_run)"
        else:
            max_points = 6
            max_points_src = "default 6 (no search budget or cost per run given)"
            assumptions.append("default search size 6 points because no search budget / cost per run was provided")
    if max_points < 1 or (budget_limit is not None and cost_per_point and budget_limit + EPS < cost_per_point):
        return {
            "status": "unfunded",
            "method": "not_started",
            "rationale": "the budget cannot fund even one search point (cost per run exceeds the budget limit or max_points=0); no search is planned",
            "initial_points": [], "rounds": [],
            "stopping_criteria": [
                "stop before any run: budget cannot fund one point",
                "after budget approval or a cost reduction, recompute the affordable number of points",
            ],
            "fallback": "run only the recommended feasible plan if its cost fits the budget; otherwise ask for budget approval",
            "budget": {"max_points": 0, "planned_points": 0, "cost_per_point": cost_per_point,
                       "total_cost": 0.0, "limit": budget_limit, "within_budget": True,
                       "max_points_source": max_points_src},
            "assumptions": assumptions,
        }
    max_points = max(1, min(int(max_points), len(pool)))
    max_rounds = int(num(sb.get("max_rounds")) or 2)
    init_n = num(sb.get("initial_points"))
    init_n = int(init_n) if init_n is not None else max(2, min(4, max_points))
    init_n = max(1, min(init_n, max_points))
    if max_rounds > 1:
        per_round = num(sb.get("points_per_round"))
        per_round = int(per_round) if per_round is not None else max(1, (max_points - init_n) // (max_rounds - 1))
    else:
        per_round = 0
    if max_rounds > 1 and init_n + per_round * (max_rounds - 1) > max_points:
        per_round = max(0, (max_points - init_n) // (max_rounds - 1))
    planned_points = init_n + per_round * max(0, max_rounds - 1)
    if planned_points > max_points:
        planned_points = max_points
        if max_rounds > 1:
            per_round = max(0, (planned_points - init_n) // (max_rounds - 1))
        planned_points = init_n + per_round * max(0, max_rounds - 1)

    # budget / time feasibility of the search plan
    budget_reduced = False
    if budget_limit is not None and cost_per_point:
        affordable = int(budget_limit // cost_per_point)
        if affordable < 1:
            return {
                "status": "unfunded",
                "method": "not_started",
                "rationale": "the budget cannot fund even one search point (cost per run exceeds the budget limit); no search is planned",
                "initial_points": [], "rounds": [],
                "stopping_criteria": [
                    "stop before any run: budget cannot fund one point",
                    "after budget approval or a cost reduction, recompute the affordable number of points",
                ],
                "fallback": "ask for budget approval or reduce the per-run cost before searching",
                "budget": {"max_points": 0, "planned_points": 0, "cost_per_point": cost_per_point,
                           "total_cost": 0.0, "limit": budget_limit, "within_budget": True,
                           "max_points_source": max_points_src},
                "assumptions": assumptions,
            }
        if planned_points > affordable:
            planned_points = affordable
            max_points = min(max_points, affordable)
            init_n = min(init_n, planned_points)
            if max_rounds > 1:
                per_round = max(0, (planned_points - init_n) // (max_rounds - 1))
            planned_points = init_n + per_round * max(0, max_rounds - 1)
            budget_reduced = True
        if planned_points < 1:
            assumptions.append("search budget cannot fund even one point; search not planned")
    total_cost = planned_points * cost_per_point if cost_per_point is not None else None
    total_time = planned_points * time_per_point if time_per_point is not None else None
    time_reduced = False
    if time_per_point and time_limit:
        affordable_t = max(1, int(time_limit // time_per_point))
        if planned_points > affordable_t:
            planned_points = affordable_t
            max_points = min(max_points, affordable_t)
            init_n = min(init_n, planned_points)
            if max_rounds > 1:
                per_round = max(0, (planned_points - init_n) // (max_rounds - 1))
            planned_points = init_n + per_round * max(0, max_rounds - 1)
            budget_reduced = True
            time_reduced = True
            total_cost = planned_points * cost_per_point if cost_per_point is not None else None
            total_time = planned_points * time_per_point

    init_sel = choose_initial(pool, init_n, score_pt, incumbent, dom_by_name)
    init_indices = {s["index"] for s in init_sel}
    point_rows = []
    for k, s in enumerate(init_sel, start=1):
        res = predict_responses(analysis, s["parameters"], dom_by_name, metric_names)
        preds = res["predictions"]
        pt = s["parameters"]
        row = {
            "point_id": f"S{k}",
            "round": 1,
            "parameters": pt,
            "basis": s["basis"],
            "prediction_method": res["method"],
            "predicted": preds,
            "predicted_score": score_pt(pt),
            "cost": cost_per_point,
            "time_days": time_per_point,
        }
        point_rows.append(row)

    # future rounds (tentative; adaptive rule chooses at runtime)
    remaining = [(i, pt) for i, pt in enumerate(pool) if i not in init_indices]
    scored_rem = [(i, pt, score_pt(pt)) for i, pt in remaining]
    have_model = any(s is not None for _, _, s in scored_rem) or (init_sel and init_sel[0]["basis"] in ("best_predicted",))
    rounds = []
    pool_cursor = sorted(
        scored_rem,
        key=lambda x: (-(x[2] if x[2] is not None else -1.0), x[0]),
    )
    cursor = 0
    for r in range(2, max_rounds + 1):
        if per_round <= 0:
            break
        picks = []
        for _ in range(per_round):
            if cursor < len(pool_cursor):
                i, pt, sc = pool_cursor[cursor]
                cursor += 1
                picks.append({
                    "tentative_point": pt,
                    "predicted_score": sc,
                    "predicted": predict_responses(analysis, pt, dom_by_name, metric_names)["predictions"],
                })
        if not picks:
            break
        if have_model:
            rule = ("observe round outcomes; re-predict the remaining feasible points with the model/"
                    "historical proxy; pick the highest predicted point (exploitation) plus one "
                    "max-min-distance exploration point; if all metric targets are met, stop")
        else:
            rule = ("observe round outcomes; move one parameter at a time from the current best point "
                    "to the neighbouring allowed value/step in the improving direction (coordinate search); "
                    "if two consecutive rounds do not improve, stop")
        rounds.append({
            "round": r,
            "rule": rule,
            "points_in_round": per_round,
            "candidate_pool_head": picks,
            "source": "best_predicted" if have_model else "coordinate_refinement",
        })

    if have_model:
        method = "model_assisted_sequential"
        rationale = ("response predictions are available (input predictions / explicit model / historical "
                     "nearest-neighbour proxy); use a small initial design, then re-predict and exploit "
                     "the best feasible points while keeping one diverse exploration point per round")
    elif pool_mode == "grid_enumeration" and total_space <= max(12, max_points * 3):
        method = "staged_grid_screening"
        rationale = ("the finite domain product is small enough to enumerate; screen the most informative "
                     "or diverse points first, then refine around the best observed point")
    else:
        method = "sequential_coordinate_search"
        rationale = ("no response surrogate is available for the feasible space; start from the incumbent "
                     "plan + centre + diverse boundary points, then refine one parameter at a time around "
                     "the best observed response")
    if planned_points <= 1:
        method = "single_confirmation_run"
        rationale = "budget allows one point only; run the incumbent/centre point and verify predictions before extending"

    stopping = [
        "all required response-metric targets are met (and acceptable-variation criteria hold)",
        f"planned point budget reached: {planned_points} point(s) (max_points={max_points}; source: {max_points_src})",
    ]
    if budget_limit is not None and total_cost is not None:
        stopping.append(f"budget exhausted: total search cost {fmt(total_cost)} reaches limit {fmt(budget_limit)}")
    if time_limit is not None and total_time is not None:
        stopping.append(f"time budget exhausted: planned {fmt(total_time)} days of runs against limit {fmt(time_limit)}")
    if max_rounds > 1:
        stopping.append(f"max rounds reached: {max_rounds}")
    stopping.append("safety / constraint / device failure: stop immediately and use the fallback")
    stopping.append("two consecutive rounds without improvement beyond the minimum-improvement threshold (default 5% relative or 0.5 absolute)")

    fallbacks = [
        "no feasible point: stop; report the conflicting constraints and ask the PI to approve a specific relaxation; never drop a safety/material/device limit silently",
        "device error: switch to a listed backup/alternative resource with the same capability; if none, pause and escalate to the device manager",
        "missing data (price, lead time, sample availability, response target): confirm before running; do not fill the gap with an assumed number",
        "contradictory metrics: use the pre-registered primary metric/weights; re-measure the conflicting metric with replicates before deciding",
        "permission/ethics not approved: do not start; record the required approval and lead time",
    ]

    return {
        "status": "planned" if not conflicts else "blocked_by_conflict",
        "method": method,
        "rationale": rationale,
        "pool_mode": pool_mode,
        "feasible_space_size": total_space if total_space <= 10 ** 12 else ">1e12",
        "pool_generated": len(pool),
        "parameter_order": list(pool[0].keys()),
        "initial_points": point_rows,
        "rounds": rounds,
        "stopping_criteria": stopping,
        "fallback": " | ".join(fallbacks),
        "fallbacks": fallbacks,
        "budget": {
            "max_points": max_points,
            "max_points_source": max_points_src,
            "initial_points": init_n,
            "points_per_round": per_round,
            "rounds": max_rounds,
            "planned_points": planned_points,
            "cost_per_point": cost_per_point,
            "cost_per_point_source": cost_source,
            "time_per_point_days": time_per_point,
            "total_cost": total_cost,
            "cost_limit": budget_limit,
            "within_budget": (total_cost <= budget_limit + EPS) if (total_cost is not None and budget_limit is not None) else None,
            "total_time_days": total_time,
            "time_limit": time_limit,
            "budget_reduced": budget_reduced,
            "time_reduced": time_reduced,
        },
        "assumptions": assumptions,
    }


# --------------------------------------------------------------------------- main compute
def compute(analysis):
    contracts = analysis.get("contracts", {}) or {}
    plans = analysis.get("plans") or []
    budgets = contracts.get("budget") or {}
    budget_limit = num(budgets.get("limit"))
    deadline = contracts.get("deadline") or {}
    time_limit = num(deadline.get("max_days"))
    if time_limit is None:
        sd, ed = parse_date(deadline.get("start_date")), parse_date(deadline.get("end_date"))
        if sd and ed:
            time_limit = float((ed - sd).days)
            deadline["max_days"] = time_limit
    domains = resolve_domains(analysis)
    dom_by_name = {d["parameter"]: d for d in domains}
    conflicts = [d for d in domains if d["status"] == "conflict"]
    metrics = contracts.get("response_metrics") or []
    metric_names = [m["name"] for m in metrics]
    metric_by_name = {m["name"]: m for m in metrics}
    global_samples = (analysis.get("design") or {}).get("samples") if isinstance(analysis.get("design"), dict) else None
    top_ethics = (analysis.get("design") or {}).get("ethics") if isinstance(analysis.get("design"), dict) else None

    plan_calcs = []
    for idx, p in enumerate(plans):
        pid = str(p.get("plan_id") or f"P{idx+1}")
        params = p.get("parameters") or {}
        cost = cost_calc(p)
        steps = steps_calc(p.get("steps") or [])
        cp = steps["critical_path_days"]
        stated_dur = num(p.get("stated_duration_days"))
        if cp is None and stated_dur is not None:
            cp = stated_dur
            steps["source"] = "stated_duration_days (no steps)"
        elif cp is not None and stated_dur is not None and abs(cp - stated_dur) > 1.0:
            cost["warnings"].append(f"stated duration {fmt(stated_dur)} differs from step critical path {fmt(cp)}; step-based value used")
        used_eq = set()
        for s in steps["nodes"]:
            if s.get("equipment_id"):
                used_eq.add(str(s["equipment_id"]))
        for it in p.get("line_items") or []:
            if it.get("equipment_id"):
                used_eq.add(str(it["equipment_id"]))
        res_used, eq_wait, res_statuses = resources_calc(contracts.get("resources"), used_eq)
        eth = ethics_calc(p.get("ethics"), top_ethics)
        approval_days = eth["approval_days"] or 0.0
        lead_days = cost.get("lead_time_days")
        lead_used = lead_days if lead_days is not None else 0.0
        total_dur = None
        if cp is not None:
            total_dur = cp + max(lead_used, approval_days) + eq_wait
        samples = samples_calc(p, global_samples)
        # parameter checks
        param_checks = []
        param_ok = True
        for k, v in params.items():
            dom = dom_by_name.get(k)
            ok, reason, detail = check_value(v, dom)
            if ok is not True:
                param_ok = False if ok is False else param_ok
            param_checks.append({
                "parameter": k, "value": v, "ok": ok, "reason": reason, "detail": detail,
                "domain_present": dom is not None,
                "allowed_values": dom.get("allowed_values") if dom else None,
                "feasible_min": dom.get("feasible_min") if dom else None,
                "feasible_max": dom.get("feasible_max") if dom else None,
            })
        plans_params = set(params.keys())
        for d in domains:
            if d["parameter"] not in plans_params:
                # domain param absent from this plan: note in warnings (not a blocker)
                pass
        # responses
        pred_ctx = predict_responses(analysis, {**params, "_predictions": p.get("response_predictions") or {}}, dom_by_name, metric_names)
        preds = pred_ctx["predictions"]
        response_eval = {}
        for m in metrics:
            response_eval[m["name"]] = metric_result(m["name"], m, preds.get(m["name"]))
        # extra predictions not in metrics
        for k, v in preds.items():
            if k not in response_eval:
                response_eval[k] = metric_result(k, metric_by_name.get(k, {}), v)

        calc = {
            "plan_id": pid,
            "version": str(p.get("version") or ""),
            "label": p.get("label", ""),
            "source_ref": p.get("source_ref", ""),
            "parameters": params,
            "cost": cost,
            "steps": steps,
            "duration": {"critical_path_days": cp, "stated_duration_days": stated_dur,
                         "critical_chain": steps.get("critical_chain", []),
                         "material_lead_time_days": lead_days, "approval_days": approval_days,
                         "equipment_wait_days": eq_wait, "total_duration_days": total_dur},
            "total_duration_days": total_dur,
            "equipment_used": res_used,
            "resources_used": res_used,
            "ethics": eth,
            "samples": samples,
            "parameter_checks": param_checks,
            "parameters_ok": param_ok,
            "response_predictions": preds,
            "prediction_method": pred_ctx["method"],
            "prediction_uncertainty": pred_ctx["uncertainty"],
            "prediction_neighbors": pred_ctx["neighbors"],
            "response_eval": response_eval,
            "domain_checks_global": [{"parameter": d["parameter"], "status": d["status"], "notes": d.get("notes", [])} for d in domains],
            "risk_summary": p.get("risks") or [],
            "runs": p.get("runs"),
            "missing_info": p.get("missing_info") or [],
            "blockers": [],
            "conditions": [],
            "warnings": list(cost.get("warnings", [])),
            "required_validations": [],
        }

        b = calc["blockers"]
        c = calc["conditions"]
        # global domain conflicts
        for d in conflicts:
            b.append({"code": "domain_conflict", "parameter": d["parameter"],
                      "detail": f"feasible domain empty: {'; '.join(d.get('notes', []))}"})
        # parameter checks
        for pc in param_checks:
            if pc["ok"] is False:
                b.append({"code": "parameter_out_of_domain", "parameter": pc["parameter"],
                          "detail": f"{pc['parameter']}={pc['value']}: {pc['detail']}"})
            elif pc["ok"] is None:
                if pc["reason"] == "no_domain":
                    c.append({"code": "parameter_domain_missing", "parameter": pc["parameter"],
                              "detail": f"no domain declared for parameter {pc['parameter']}"})
                else:
                    c.append({"code": "parameter_unverified", "parameter": pc["parameter"],
                              "detail": f"{pc['parameter']}={pc['value']}: {pc['detail']}"})
        # cost and time
        if cost["total"] is None:
            c.append({"code": "cost_unverified", "detail": cost["source"]})
        elif budget_limit is not None and cost["total"] > budget_limit + EPS:
            b.append({"code": "over_budget", "value": cost["total"], "limit": budget_limit,
                      "detail": f"cost {fmt(cost['total'])} > budget {fmt(budget_limit)}"})
        if total_dur is None:
            c.append({"code": "time_unverified", "detail": "duration cannot be computed"})
        elif time_limit is not None and total_dur > time_limit + EPS:
            b.append({"code": "over_time", "value": total_dur, "limit": time_limit,
                      "detail": f"duration {fmt(total_dur)} > limit {fmt(time_limit)}"})
        if steps.get("cycles"):
            b.append({"code": "step_cycle", "detail": f"dependency cycle: {steps['cycles']}"})
        if steps.get("missing_duration"):
            c.append({"code": "step_duration_missing", "detail": f"missing duration for steps {steps['missing_duration']}"})
        # samples
        if samples["status"] == "insufficient":
            b.append({"code": "insufficient_samples", "value": samples["effective"], "limit": samples["required"],
                      "detail": f"effective samples {fmt(samples['effective'])} < required {fmt(samples['required'])}"})
        elif samples["status"] == "unknown" and (samples.get("required") is not None or samples.get("available") is not None):
            c.append({"code": "samples_unverified", "detail": "sample requirement or availability unknown"})
        # resources
        for r in res_used:
            st = r["status"]
            if st == "missing":
                b.append({"code": "resource_missing", "equipment_id": r["equipment_id"], "detail": f"equipment {r['equipment_id']} missing"})
            elif st in ("purchase", "procurement", "to_purchase"):
                c.append({"code": "resource_purchase", "equipment_id": r["equipment_id"], "detail": f"equipment {r['equipment_id']} must be purchased (lead {fmt(r.get('purchase_lead_days'))} d)"})
            elif st in ("external",):
                c.append({"code": "resource_external", "equipment_id": r["equipment_id"], "detail": f"equipment {r['equipment_id']} is external; booking wait {fmt(r.get('booking_wait_days'))} d"})
            elif st in ("not_specified", "not_listed", "unknown", ""):
                c.append({"code": "resource_status_unknown", "equipment_id": r["equipment_id"], "detail": f"equipment {r['equipment_id']} status unknown"})
        # ethics
        if eth["involved"] and eth["status"] not in ("approved",):
            if eth["status"] in ("pending", "under_review", "submitted", "in_review"):
                c.append({"code": "approval_pending", "detail": f"ethics approval status={eth['status']}, lead {fmt(eth.get('lead_days'))} d"})
            elif eth["status"] in ("not_started", "not_mentioned", "", "unknown", "not_specified"):
                c.append({"code": "approval_not_started", "detail": f"ethics approval status={eth['status'] or 'not_mentioned'}"})
            if eth.get("lead_days") is None:
                c.append({"code": "approval_lead_unknown", "detail": "approval lead time not specified"})
        # risks
        for r in p.get("risks") or []:
            sev = str(r.get("severity") or "").lower()
            has_mit = bool(str(r.get("mitigation") or "").strip())
            has_fb = bool(str(r.get("fallback") or "").strip())
            if sev in ("high", "critical", "高", "严重"):
                if not has_mit and not has_fb:
                    b.append({"code": "high_risk_unmitigated", "risk_id": r.get("id", ""),
                              "detail": f"high risk {r.get('id','')} has neither mitigation nor fallback"})
                elif not has_fb:
                    c.append({"code": "high_risk_no_fallback", "risk_id": r.get("id", ""),
                              "detail": f"high risk {r.get('id','')} has no fallback"})
        # missing info
        for mi in p.get("missing_info") or []:
            c.append({"code": "missing_info", "detail": str(mi)})

        # required validation rules
        for v in contracts.get("required_validation") or []:
            vr = eval_validation(v, calc, analysis, contracts)
            calc["required_validations"].append(vr)
            if vr["evaluated"] and vr["passed"] is False:
                b.append({"code": vr.get("code", "validation_failed"), "validation_id": vr.get("id", ""), "detail": vr.get("detail", "")})
            elif not vr["evaluated"]:
                c.append({"code": "validation_not_evaluated", "validation_id": vr.get("id", ""), "detail": vr.get("detail", "")})
            elif vr["passed"] is None:
                c.append({"code": vr.get("code", "validation_conditional"), "validation_id": vr.get("id", ""), "detail": vr.get("detail", "")})

        # de-duplicate repeated blockers/conditions (direct check + validation can both fire)
        def _dedupe(items):
            seen_k, out = set(), []
            for it in items:
                key = (it.get("code"), it.get("parameter"), it.get("validation_id"), it.get("equipment_id"),
                       it.get("risk_id"), it.get("detail"))
                if key not in seen_k:
                    seen_k.add(key)
                    out.append(it)
            return out
        b = _dedupe(b)
        c = _dedupe(c)
        calc["blockers"], calc["conditions"] = b, c
        # verdict
        if b:
            calc["verdict"] = "infeasible"
        elif c:
            calc["verdict"] = "conditionally_feasible"
        else:
            calc["verdict"] = "feasible"
        plan_calcs.append(calc)

    # ---------------- ranking
    def targets_met(calc):
        total = sum(1 for m in metrics if m.get("target") is not None)
        met = 0
        for m in metrics:
            mr = calc["response_eval"].get(m["name"])
            if mr and mr.get("met") is True:
                met += 1
        return met, total

    def score_avg(calc):
        vals, ws = [], []
        for m in metrics:
            mr = calc["response_eval"].get(m["name"])
            if mr and mr.get("score") is not None:
                w = num(m.get("weight")) or 1.0
                vals.append(mr["score"] * w)
                ws.append(w)
        return sum(vals) / sum(ws) if ws else None

    rows = []
    for i, calc in enumerate(plan_calcs):
        met, total_t = targets_met(calc)
        sc = score_avg(calc)
        rows.append({
            "plan_id": calc["plan_id"],
            "version": calc["version"],
            "label": calc["label"],
            "verdict": calc["verdict"],
            "targets_met": met,
            "targets_total": total_t,
            "response_score": round(sc, 4) if sc is not None else None,
            "cost": calc["cost"]["total"],
            "duration_days": calc["total_duration_days"],
            "parameter_ok": calc["parameters_ok"],
            "blockers": [x.get("code") for x in calc["blockers"]],
            "conditions": [x.get("code") for x in calc["conditions"]],
            "_index": i,
        })
    verdict_rank = {"feasible": 0, "conditionally_feasible": 1, "infeasible": 2}
    rows.sort(key=lambda r: (
        verdict_rank.get(r["verdict"], 3),
        -(r["targets_met"] if r["targets_total"] else 0),
        -(r["response_score"] if r["response_score"] is not None else 0.0),
        r["cost"] if r["cost"] is not None else float("inf"),
        r["duration_days"] if r["duration_days"] is not None else float("inf"),
        r["_index"],
    ))
    for rank, r in enumerate(rows, start=1):
        r["rank"] = rank
    recommended = next((r for r in rows if r["verdict"] in ("feasible", "conditionally_feasible")), None)
    for r in rows:
        r.pop("_index", None)

    # ---------------- repair suggestions
    repairs = {}
    for calc in plan_calcs:
        sug = []
        for b in calc["blockers"]:
            code = b.get("code", "")
            if code == "parameter_out_of_domain":
                p = b.get("parameter")
                dom = dom_by_name.get(p) or {}
                v = num((calc["parameters"] or {}).get(p))
                nearest = None
                if dom.get("allowed_values"):
                    if v is not None:
                        nearest = min(dom["allowed_values"], key=lambda a: abs((num(a) if num(a) is not None else v) - v))
                    else:
                        nearest = dom["allowed_values"][0]
                elif v is not None:
                    if dom.get("feasible_min") is not None and v < dom["feasible_min"]:
                        nearest = dom["feasible_min"]
                    elif dom.get("feasible_max") is not None and v > dom["feasible_max"]:
                        nearest = dom["feasible_max"]
                    elif dom.get("step") and dom.get("feasible_min") is not None:
                        base = dom["feasible_min"]
                        nearest = base + round((v - base) / dom["step"]) * dom["step"]
                sug.append(f"set {p} to {nearest if nearest is not None else 'an allowed value'} (currently {calc['parameters'].get(p)})")
            elif code == "over_budget":
                v, l = b.get("value"), b.get("limit")
                excess = (v - l) if (v is not None and l is not None) else None
                sug.append(f"reduce cost by {fmt(excess)} or obtain budget approval")
            elif code == "over_time":
                v, l = b.get("value"), b.get("limit")
                excess = (v - l) if (v is not None and l is not None) else None
                sug.append(f"shorten the plan by {fmt(excess)} day(s) or extend the deadline with approval")
            elif code == "insufficient_samples":
                v, l = b.get("value"), b.get("limit")
                deficit = (l - v) if (v is not None and l is not None) else None
                sug.append(f"add {fmt(deficit)} usable sample(s) or obtain approval to lower the requirement")
            elif code == "resource_missing":
                sug.append(f"replace or procure equipment {b.get('equipment_id')}")
            elif code.startswith("response_target"):
                sug.append("adjust parameters to meet the response target (see search design) or renegotiate the target")
            elif code == "domain_conflict":
                sug.append("resolve the conflicting limits (approve a relaxation of one constraint)")
            elif code == "high_risk_unmitigated":
                sug.append(f"add mitigation + fallback for risk {b.get('risk_id')}")
        repairs[calc["plan_id"]] = sug

    # ---------------- assumptions & missing info
    assumptions = list(analysis.get("assumptions") or [])
    assumptions.append("equipment booking wait is counted once before the schedule; material lead time and approval lead overlap (max, not sum)")
    if any(not (analysis.get("contracts", {}).get("budget") or {}).get("currency") for _ in [0]):
        pass
    missing_info = list(analysis.get("missing_info") or [])
    for calc in plan_calcs:
        for c in calc["conditions"]:
            if c["code"] in ("cost_unverified", "time_unverified", "samples_unverified", "approval_lead_unknown",
                             "resource_status_unknown", "parameter_domain_missing", "step_duration_missing",
                             "validation_not_evaluated"):
                s = f"{calc['plan_id']}: {c.get('detail', c['code'])}"
                if s not in missing_info:
                    missing_info.append(s)
    if not domains:
        missing_info.append("no parameter domains were supplied; parameter feasibility cannot be verified")

    selected_calc = None
    if recommended:
        selected_calc = next((c for c in plan_calcs if c["plan_id"] == recommended["plan_id"]), None)

    search = build_search(analysis, plan_calcs, domains, rows, contracts, selected_calc, assumptions)

    total_unknown = [c["plan_id"] for c in plan_calcs if c["cost"]["total"] is None or c["total_duration_days"] is None]

    calculations = {
        "case_id": analysis.get("case_id", "unknown-case"),
        "objective": analysis.get("objective", ""),
        "currency": analysis.get("currency", ""),
        "plans": plan_calcs,
        "contracts": {
            "budget": budgets if budget_limit is not None else (budgets or None),
            "budget_limit": budget_limit,
            "deadline": deadline,
            "time_limit_days": time_limit,
            "required_validation": contracts.get("required_validation") or [],
            "response_metrics": metrics,
            "cost_per_run": contracts.get("cost_per_run"),
            "search_budget": contracts.get("search_budget"),
        },
        "feasible_domain": {
            "parameters": domains,
            "conflicts": [d["parameter"] for d in conflicts],
            "status": "conflict" if conflicts else ("ok" if domains else "missing"),
        },
        "ranking": rows,
        "recommended": {
            "plan_id": recommended["plan_id"] if recommended else None,
            "version": recommended["version"] if recommended else None,
            "status": "recommend" if recommended else "no_feasible_plan",
            "verdict": recommended["verdict"] if recommended else None,
            "conditions": [x.get("code") for x in (selected_calc["conditions"] if selected_calc else [])],
            "rationale": ("highest-ranked plan with verdict feasible/conditionally_feasible; ranking: verdict, "
                          "response targets met, response score, cost, duration") if recommended else
                         "no candidate plan is feasible or conditionally feasible; see repairs",
        },
        "repair_suggestions": repairs,
        "search": search,
        "prediction_methods": {c["plan_id"]: c["prediction_method"] for c in plan_calcs},
        "assumptions": assumptions,
        "missing_info": missing_info,
        "unknown_cost_or_duration_plans": total_unknown,
    }
    return calculations


# --------------------------------------------------------------------------- draft review
def build_review(analysis, calc):
    contracts = analysis.get("contracts", {}) or {}
    domains = calc["feasible_domain"]["parameters"]
    dom_by_name = {d["parameter"]: d for d in domains}
    rec = calc["recommended"]
    selected = None
    if rec.get("plan_id"):
        selected = next((p for p in calc["plans"] if p["plan_id"] == rec["plan_id"]), None)
    if selected is None and calc["plans"]:
        # best-ranked even if infeasible (for key parameters context)
        best_rank = sorted(calc["ranking"], key=lambda r: r["rank"])[0] if calc["ranking"] else None
        if best_rank:
            selected = next((p for p in calc["plans"] if p["plan_id"] == best_rank["plan_id"]), None)
    metrics = contracts.get("response_metrics") or []
    selected_preds = (selected or {}).get("response_predictions", {}) or {}
    pred_method = (selected or {}).get("prediction_method", "unavailable")
    pred_unc = (selected or {}).get("prediction_uncertainty", {}) or {}

    # ---- key parameters
    key_params = []
    plan_params = (selected or {}).get("parameters", {}) or {}
    model = analysis.get("response_model")
    coefs = {}
    if isinstance(model, dict):
        if isinstance(model.get("coefficients"), dict):
            coefs = model["coefficients"]
        elif isinstance(model.get("metrics"), dict):
            for mm in model["metrics"].values():
                if isinstance(mm, dict) and isinstance(mm.get("coefficients"), dict):
                    coefs.update(mm["coefficients"])
    has_rec = rec.get("plan_id") is not None
    for d in domains:
        p = d["parameter"]
        val = plan_params.get(p) if has_rec else None
        if val is None and has_rec:
            if d.get("feasible_min") is not None and d.get("feasible_max") is not None:
                val = round((d["feasible_min"] + d["feasible_max"]) / 2, 10)
            elif d.get("allowed_values"):
                val = d["allowed_values"][len(d["allowed_values"]) // 2]
        sens = "unknown (no response model / historical data for this parameter)"
        if p in coefs:
            c = num(coefs.get(p))
            sens = f"model coefficient {fmt(c)} (linear sensitivity; {'positive' if (c or 0) > 0 else 'negative'})"
        elif analysis.get("historical_data"):
            vals = [num((h.get("parameters") or {}).get(p)) for h in analysis["historical_data"]]
            vals = [v for v in vals if v is not None]
            if len(set(vals)) > 1:
                sens = f"historical runs vary this parameter over [{fmt(min(vals))}, {fmt(max(vals))}] (empirical sensitivity)"
        key_params.append({
            "name": p,
            "unit": d.get("unit", ""),
            "recommended_value": val,
            "feasible_min": d.get("feasible_min"),
            "feasible_max": d.get("feasible_max"),
            "allowed_values": d.get("allowed_values"),
            "step": d.get("step"),
            "domain_status": d.get("status"),
            "constraint_kinds": d.get("kind", ""),
            "constraint_sources": d.get("constraint_sources", []),
            "basis": (f"input domain intersection; recommended value from {rec.get('plan_id')}" if has_rec
                      else "input domain intersection; no feasible plan yet — value pending the listed repairs"),
            "sensitivity": sens,
            "tradeoff": "",
            "verified_in_input": True,
        })

    # ---- response metrics
    resp_metrics = []
    for m in metrics:
        name = m["name"]
        pred = selected_preds.get(name)
        mr = (selected or {}).get("response_eval", {}).get(name, {})
        how = pred_method if pred is not None else "unavailable (no input prediction, response_model or historical data)"
        unc = pred_unc.get(name, "")
        if not unc:
            unc = "not quantified in input" if pred is None else "no uncertainty stated in input"
        resp_metrics.append({
            "name": name,
            "unit": m.get("unit", ""),
            "direction": m.get("direction") or "not_defined",
            "target": m.get("target"),
            "min_acceptable": m.get("min_acceptable"),
            "max_acceptable": m.get("max_acceptable"),
            "measurement": m.get("measurement") or "not specified in input (confirm the assay/readout before running)",
            "acceptable_variation": m.get("acceptable_variation") or "not specified in input",
            "how_predicted": how,
            "predicted": pred,
            "target_met": mr.get("met"),
            "uncertainty": unc,
            "source_ref": m.get("source_ref", ""),
        })
    # predictions not declared as metrics
    for name, val in selected_preds.items():
        if name not in [m["name"] for m in resp_metrics]:
            resp_metrics.append({
                "name": name, "unit": "", "direction": "not_defined", "target": None,
                "min_acceptable": None, "max_acceptable": None,
                "measurement": "not specified in input", "acceptable_variation": "not specified in input",
                "how_predicted": pred_method, "predicted": val, "target_met": None,
                "uncertainty": pred_unc.get(name, "no uncertainty stated in input"), "source_ref": "",
            })

    # ---- search strategy
    s = calc["search"]
    search_strategy = {
        "method": s.get("method", "not_started"),
        "rationale": s.get("rationale", ""),
        "parameter_order": s.get("parameter_order", []),
        "feasible_space_size": s.get("feasible_space_size"),
        "initial_points": [
            {
                "point_id": p["point_id"],
                "parameters": p["parameters"],
                "basis": p["basis"],
                "predicted": p.get("predicted", {}),
                "predicted_score": p.get("predicted_score"),
                "cost": p.get("cost"),
                "time_days": p.get("time_days"),
            }
            for p in s.get("initial_points", [])
        ],
        "adaptation": " ; ".join(r["rule"] for r in s.get("rounds", [])) if s.get("rounds") else "no further rounds planned beyond the initial points",
        "rounds": s.get("rounds", []),
        "stopping_criteria": s.get("stopping_criteria", []),
        "budget": s.get("budget", {}),
        "fallback": s.get("fallback", ""),
        "assumptions": s.get("assumptions", []),
    }

    # ---- cost/time tradeoff
    ranking = calc["ranking"]
    feasible_rows = [r for r in ranking if r["verdict"] != "infeasible"]
    tradeoff_rules = [
        "rank by feasibility first (feasible > conditionally_feasible > infeasible); never recommend an infeasible plan",
        "among feasible candidates, prefer meeting all response targets; then higher predicted response score; then lower cost; then shorter duration",
        "never trade a safety/material/device/ethics limit for response performance",
        "when the budget binds, reduce the number of search points (not the per-point quality control); keep at least one confirmation point",
        "when response targets cannot be met within budget, report the shortfall and ask for approval to relax the target/budget instead of silently relaxing constraints",
    ]
    tradeoff = {
        "summary": (
            f"recommended {rec.get('plan_id') or 'none'} ({rec.get('verdict') or 'no feasible plan'}); "
            f"feasible/conditional candidates: {[r['plan_id'] for r in feasible_rows]}"
        ),
        "rules": tradeoff_rules,
        "chosen_tradeoff": (
            f"{rec.get('plan_id')} rank 1: targets {next((r['targets_met'] for r in ranking if r['plan_id'] == rec.get('plan_id')), 0)}/"
            f"{next((r['targets_total'] for r in ranking if r['plan_id'] == rec.get('plan_id')), 0)}, "
            f"cost {fmt(next((r['cost'] for r in ranking if r['plan_id'] == rec.get('plan_id')), None))}, "
            f"duration {fmt(next((r['duration_days'] for r in ranking if r['plan_id'] == rec.get('plan_id')), None))} d"
            if rec.get("plan_id") else "no feasible candidate; see repair suggestions"
        ),
    }

    # ---- design summary
    design = analysis.get("design") or {}
    sel_steps = []
    for st in (next((p for p in analysis.get("plans", []) if p.get("plan_id") == (selected or {}).get("plan_id")), {}) or {}).get("steps", []):
        sel_steps.append({
            "id": st.get("id"), "name": st.get("name"), "duration_days": num(st.get("duration_days")),
            "runs": st.get("runs"), "waiting_days": st.get("waiting_days"),
            "depends_on": st.get("depends_on", []), "equipment_id": st.get("equipment_id", ""),
        })
    controls = plan_controls = (next((p for p in analysis.get("plans", []) if p.get("plan_id") == (selected or {}).get("plan_id")), {}) or {}).get("control_groups") or design.get("control_groups") or []
    variables = (next((p for p in analysis.get("plans", []) if p.get("plan_id") == (selected or {}).get("plan_id")), {}) or {}).get("variables") or design.get("variables") or {}
    criteria = (next((p for p in analysis.get("plans", []) if p.get("plan_id") == (selected or {}).get("plan_id")), {}) or {}).get("decision_criteria") or design.get("decision_criteria") or []
    design_out = {
        "objective": analysis.get("objective", ""),
        "hypothesis": (next((p for p in analysis.get("plans", []) if p.get("plan_id") == (selected or {}).get("plan_id")), {}) or {}).get("hypothesis") or design.get("hypothesis") or "not stated in input (state the testable hypothesis before running)",
        "variables": variables if variables else {"independent": [d["parameter"] for d in domains], "dependent": [m["name"] for m in metrics], "controlled": "not specified in input"},
        "control_groups": controls if controls else [{"note": "no control group specified in input; confirm whether a control/blank/reference run is required"}],
        "steps": sel_steps if sel_steps else [{"note": "no step list in input; take steps from the source protocol/material"}],
        "readout_criteria": criteria if criteria else [f"{m['name']}: target {m.get('target')} {m.get('unit','')}".strip() for m in metrics] or ["not specified in input"],
        "resources": [{"equipment_id": r["equipment_id"], "name": r.get("name", ""), "status": r["status"],
                       "booking_wait_days": r.get("booking_wait_days"), "source_ref": r.get("source_ref", "")}
                      for r in (selected or {}).get("resources_used", [])],
    }

    # ---- findings from blockers/conditions/unverified
    findings = []
    fid = 0
    for calc_p in calc["plans"]:
        for item in calc_p["blockers"]:
            fid += 1
            findings.append({
                "id": f"F{fid}",
                "type": "blocker",
                "code": item.get("code", "blocker"),
                "target": calc_p["plan_id"],
                "statement": f"{calc_p['plan_id']} ({calc_p['verdict']}): {item.get('detail', item.get('code'))}",
                "evidence": [{"source_ref": calc_p.get("source_ref", "case.json")}],
                "suggestion": (calc.get("repair_suggestions", {}).get(calc_p["plan_id"]) or ["repair the blocker before running"])[0],
            })
        for item in calc_p["conditions"]:
            fid += 1
            findings.append({
                "id": f"F{fid}",
                "type": "condition",
                "code": item.get("code", "condition"),
                "target": calc_p["plan_id"],
                "statement": f"{calc_p['plan_id']} condition: {item.get('detail', item.get('code'))}",
                "evidence": [{"source_ref": calc_p.get("source_ref", "case.json")}],
                "suggestion": "confirm the condition / record the responsible person and date before running",
            })
        if calc_p["verdict"] == "feasible":
            fid += 1
            findings.append({
                "id": f"F{fid}",
                "type": "note",
                "code": "feasible",
                "target": calc_p["plan_id"],
                "statement": f"{calc_p['plan_id']} passes all evaluated constraints",
                "evidence": [{"source_ref": calc_p.get("source_ref", "case.json")}],
                "suggestion": "proceed under the stated assumptions",
            })
    for p_id, sugs in (calc.get("repair_suggestions") or {}).items():
        for sug in sugs:
            if not any(f["type"] == "repair" and f["target"] == p_id and sug in f["statement"] for f in findings):
                fid += 1
                src_ref = next((pp.get("source_ref") for pp in analysis.get("plans", []) if pp.get("plan_id") == p_id), "calculations.plans")
                findings.append({
                    "id": f"F{fid}", "type": "repair", "code": "repair_suggestion", "target": p_id,
                    "statement": sug, "evidence": [{"source_ref": src_ref or "calculations.plans"}],
                    "suggestion": sug,
                })
    if not findings:
        findings.append({
            "id": "F1", "type": "note", "code": "no_findings", "target": "all",
            "statement": "no blocker or condition was detected from the facts provided; verify the analysis against the source materials",
            "evidence": [{"source_ref": "case.json"}], "suggestion": "review missing_info before running",
        })

    # ---- risks
    risks = []
    rid = 0
    for p in analysis.get("plans", []):
        for r in p.get("risks") or []:
            rid += 1
            risks.append({
                "id": r.get("id") or f"R{rid}",
                "plan_id": p.get("plan_id"),
                "risk": r.get("risk", ""),
                "severity": r.get("severity", "unknown"),
                "likelihood": r.get("likelihood", "unknown"),
                "trigger": r.get("trigger") or "not specified in input; define an observable trigger before running",
                "mitigation": r.get("mitigation") or "not specified in input",
                "fallback": r.get("fallback") or "not specified in input; define a fallback before running",
                "escalation": r.get("escalation") or "PI / device manager",
                "source_ref": r.get("source_ref", ""),
            })
    # derived risks from conditions (deduplicated)
    derived = []
    for c in calc["plans"]:
        for cond in c["conditions"]:
            code = cond.get("code")
            if code in ("approval_pending", "approval_not_started", "approval_lead_unknown"):
                derived.append(("ethics_approval", cond.get("detail", "")))
            elif code in ("resource_purchase", "resource_external", "resource_status_unknown"):
                derived.append(("resource_availability", cond.get("detail", "")))
            elif code in ("over_budget",):
                derived.append(("budget", cond.get("detail", "")))
            elif code in ("cost_unverified", "time_unverified", "samples_unverified", "validation_not_evaluated"):
                derived.append(("missing_data", cond.get("detail", "")))
    seen = set()
    for kind, detail in derived:
        if (kind, detail) in seen:
            continue
        seen.add((kind, detail))
        rid += 1
        if kind == "ethics_approval":
            risks.append({"id": f"R{rid}", "plan_id": "all", "risk": f"ethics/approval lead time: {detail}",
                          "severity": "high", "likelihood": "medium",
                          "trigger": "approval not granted before the planned start", "mitigation": "submit approval early, track status",
                          "fallback": "delay the start or switch to an approved alternative", "escalation": "PI / ethics office",
                          "source_ref": "calculations.plans"})
        elif kind == "resource_availability":
            risks.append({"id": f"R{rid}", "plan_id": "all", "risk": f"resource availability: {detail}",
                          "severity": "medium", "likelihood": "medium",
                          "trigger": "resource not available at run time", "mitigation": "book early / confirm supplier",
                          "fallback": "use a listed alternative resource or reschedule", "escalation": "device manager",
                          "source_ref": "calculations.plans"})
        elif kind == "budget":
            risks.append({"id": f"R{rid}", "plan_id": "all", "risk": f"budget pressure: {detail}",
                          "severity": "medium", "likelihood": "medium",
                          "trigger": "total cost exceeds limit", "mitigation": "reduce runs/points or choose cheaper items",
                          "fallback": "approve additional budget or stop the search at the budget cap", "escalation": "PI / finance",
                          "source_ref": "calculations.contracts.budget"})
        else:
            risks.append({"id": f"R{rid}", "plan_id": "all", "risk": f"missing/unknown data: {detail}",
                          "severity": "medium", "likelihood": "medium",
                          "trigger": "missing value still unknown at run time", "mitigation": "confirm from the source before running",
                          "fallback": "pause and escalate instead of assuming a value", "escalation": "PI",
                          "source_ref": "work/analysis.json"})

    # ---- exception handling (6 scenario keys)
    exception_handling = [
        {"scenario": "no_feasible_solution", "condition": "no candidate plan has verdict feasible/conditionally_feasible",
         "action": "do not recommend any plan as-is; report the blockers and the minimum repair per plan; run the search only after a point satisfies all hard constraints",
         "stop_or_continue": "stop", "source_ref": "calculations.ranking"},
        {"scenario": "constraint_conflict", "condition": "a parameter's feasible domain is empty (min > max or allowed set empty)",
         "action": "report which limits conflict with their sources; ask the PI to approve a specific relaxation; never silently drop a safety/material/device limit",
         "stop_or_continue": "stop", "source_ref": "calculations.feasible_domain"},
        {"scenario": "missing_data", "condition": "price, lead time, sample availability, duration or response target missing",
         "action": "confirm from the protocol/vendor/device before running; record as missing_info; do not assume a value",
         "stop_or_continue": "continue only for the parts that can be verified; otherwise stop", "source_ref": "work/analysis.json"},
        {"scenario": "device_error", "condition": "equipment fails or is unavailable at run time",
         "action": "switch to a listed backup/alternative with the same capability; if none, pause and escalate to the device manager; record the failed run",
         "stop_or_continue": "continue after fallback is confirmed", "source_ref": "calculations.plans"},
        {"scenario": "contradictory_metrics", "condition": "two response metrics point in opposite directions or replicates disagree",
         "action": "use the pre-registered primary metric/weights; re-measure the conflicting metric with replicates; report both values",
         "stop_or_continue": "pause until the conflict is resolved", "source_ref": "calculations.contracts.response_metrics"},
        {"scenario": "permission_denied", "condition": "no authorisation / data-access / export permission",
         "action": "do not start; record the missing permission and owner; provide the partial plan only",
         "stop_or_continue": "stop", "source_ref": "calculations.plans"},
        {"scenario": "no_feasible_point_in_search", "condition": "search pool is empty or budget cannot fund one point",
         "action": "fall back to the best feasible candidate plan; if none, escalate the conflict",
         "stop_or_continue": "stop", "source_ref": "calculations.search"},
    ]

    # ---- confirmations
    confirmations = []
    cid_n = 0
    for calc_p in calc["plans"]:
        for cond in calc_p["conditions"]:
            code = cond.get("code")
            who = None
            if code in ("approval_pending", "approval_not_started", "approval_lead_unknown"):
                who, item, act = "ethics/PI", f"{calc_p['plan_id']} ethics approval status/lead time", "confirm approval status and lead before scheduling"
            elif code in ("resource_purchase", "resource_external", "resource_status_unknown"):
                who, item, act = "device manager", f"{calc_p['plan_id']} resource: {cond.get('equipment_id','')}", "confirm availability, booking wait and price/lead"
            elif code in ("parameter_domain_missing", "parameter_unverified"):
                who, item, act = "PI / domain expert", f"{calc_p['plan_id']} parameter domain {cond.get('parameter','')}", "confirm the allowed range/values from protocol or device manual"
            elif code in ("cost_unverified", "time_unverified", "samples_unverified", "validation_not_evaluated", "step_duration_missing"):
                who, item, act = "PI / lab manager", f"{calc_p['plan_id']} {cond.get('detail','')}", "confirm the missing number from source documents"
            if who:
                cid_n += 1
                confirmations.append({"id": f"C{cid_n}", "item": item, "who": who, "status": "needed", "action": act, "source_ref": "calculations"})
    for m in metrics:
        if not (m.get("measurement") or "").strip():
            cid_n += 1
            confirmations.append({"id": f"C{cid_n}", "item": f"response metric {m['name']} measurement method", "who": "domain expert",
                                  "status": "needed", "action": "confirm the assay/instrument/readout and acceptable variation", "source_ref": m.get("source_ref", "")})
    for d in domains:
        if d.get("inferred_bound_used"):
            cid_n += 1
            confirmations.append({"id": f"C{cid_n}", "item": f"inferred device limit for {d['parameter']} (from {d.get('inferred_from')})",
                                  "who": "device manager", "status": "needed", "action": "verify the inferred equipment limit against the manual/contract",
                                  "source_ref": (d.get("constraint_sources") or [""])[0]})
    if not confirmations:
        cid_n += 1
        confirmations.append({"id": f"C{cid_n}", "item": "safety, ethics and equipment availability of the recommended plan", "who": "PI / lab manager",
                              "status": "needed", "action": "confirm before starting the experiment", "source_ref": "calculations"})

    # ---- missing info / assumptions / limitations
    missing = list(calc.get("missing_info") or [])
    for p_id in calc.get("unknown_cost_or_duration_plans", []):
        s2 = f"{p_id}: cost or duration could not be fully computed"
        if s2 not in missing:
            missing.append(s2)
    assumptions = list(calc.get("assumptions") or [])
    limitations = []
    if not calc.get("feasible_domain", {}).get("parameters"):
        limitations.append("no parameter domains were supplied; parameter feasibility is unverified")
    if all((c["prediction_method"] == "unavailable") for c in calc["plans"]):
        limitations.append("no response predictions were provided and no response model / historical data was available; the ranking uses constraints, cost and duration only")
    if calc.get("unknown_cost_or_duration_plans"):
        limitations.append("cost or duration is unknown for plan(s): " + ", ".join(calc["unknown_cost_or_duration_plans"]))
    if not analysis.get("sources"):
        limitations.append("no source list was declared in case.json; evidence references use case.json paths")
    limitations.append("planning scenario only: the input is not a claim of actual lab/vendor quote/safety approval or measured future response")

    review = {
        "case_id": analysis.get("case_id", "unknown-case"),
        "title": analysis.get("title", ""),
        "objective": analysis.get("objective", ""),
        "recommended_version": rec.get("version"),
        "recommended_plan_id": rec.get("plan_id"),
        "recommendation_status": rec.get("status"),
        "why_recommended": (
            f"{rec.get('plan_id')} is the highest-ranked feasible/conditionally feasible candidate "
            f"(verdict={rec.get('verdict')}; rank order: verdict > response targets met > response score > cost > duration). "
            f"Ranking: " + "; ".join(f"#{r['rank']} {r['plan_id']} ({r['verdict']})" for r in calc["ranking"])
        ) if rec.get("plan_id") else (
            "No candidate plan is feasible or conditionally feasible. The blockers and minimum repairs are listed in findings/repair_suggestions."
        ),
        "key_parameters": key_params,
        "response_metrics": resp_metrics,
        "search_strategy": search_strategy,
        "cost_time_tradeoff": tradeoff,
        "candidate_ranking": [
            {
                "plan_id": r["plan_id"], "version": r["version"], "rank": r["rank"], "verdict": r["verdict"],
                "targets_met": r["targets_met"], "targets_total": r["targets_total"],
                "response_score": r["response_score"], "cost": r["cost"], "duration_days": r["duration_days"],
                "parameter_ok": r["parameter_ok"], "blockers": r["blockers"], "conditions": r["conditions"],
                "why": (f"rank {r['rank']}: verdict={r['verdict']}, targets {r['targets_met']}/{r['targets_total']}, "
                        f"cost {fmt(r['cost'])}, duration {fmt(r['duration_days'])} d")
            }
            for r in calc["ranking"]
        ],
        "design": design_out,
        "risks": risks,
        "exception_handling": exception_handling,
        "confirmations": confirmations,
        "findings": findings,
        "missing_info": missing,
        "assumptions": assumptions,
        "limitations": limitations,
    }
    return review


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--analysis", default="")
    args = ap.parse_args(argv)
    work = Path(args.work)
    apath = Path(args.analysis) if args.analysis else (work / "analysis.json" if (work / "analysis.json").exists() else work / "analysis.draft.json")
    analysis = read_json(apath)
    if not analysis:
        print(f"analysis file not found: {apath}; run seed_analysis.py first")
        return 2
    calc = compute(analysis)
    write_json(work / "calculations.json", calc)
    draft = build_review(analysis, calc)
    write_json(work / "param_review.draft.json", draft)
    print(f"WROTE: {work / 'calculations.json'} and {work / 'param_review.draft.json'}")
    print(f"analysis: {apath}")
    print(f"plans: {[(p['plan_id'], p['verdict'], p['cost']['total'], p['total_duration_days']) for p in calc['plans']]}")
    print(f"recommended: {calc['recommended'].get('plan_id')} ({calc['recommended'].get('verdict')})")
    print(f"ranking: {[(r['rank'], r['plan_id'], r['verdict']) for r in calc['ranking']]}")
    print(f"domain status: {calc['feasible_domain']['status']}  conflicts: {calc['feasible_domain']['conflicts']}")
    print(f"search: {calc['search'].get('method')}  planned_points={calc['search'].get('budget', {}).get('planned_points')}  pool={calc['search'].get('pool_generated')}")
    if calc["missing_info"]:
        print("missing_info:")
        for m in calc["missing_info"][:20]:
            print("  -", m)
    return 0


if __name__ == "__main__":
    sys.exit(main())
