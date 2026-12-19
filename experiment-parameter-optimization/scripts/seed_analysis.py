#!/usr/bin/env python3
"""Seed work/analysis.draft.json from case.json / materials (no invention).

Maps common organizer field names (candidate_plans, parameter_domains,
resource_contracts, price_contracts, booking_contracts, required_validation,
budget, deadline, response_metrics, historical_data ...) into the fact model
consumed by calc_param.py. Every seeded value keeps a source_ref.

The draft is a STARTING POINT: the agent must verify it against the actual
input, add anything the seeder could not infer, and copy it to analysis.json.
The seeder never fabricates prices, dates, limits or response predictions.

Usage: python3 seed_analysis.py --work /app/work [--out work/analysis.draft.json]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditlib import read_json, write_json  # noqa: E402

PLAN_KEYS = [
    "candidate_plans", "candidateplans", "candidate_versions", "candidate_parameter_sets",
    "candidate_parameter_combinations", "candidate_points", "plans", "versions", "proposals",
    "parameter_sets", "designs", "experiments", "candidates", "arms", "conditions",
]
DOMAIN_KEYS = [
    "parameter_domains", "parameter_space", "parameter_spaces", "parameter_limits",
    "parameter_ranges", "parameter_bounds", "domains", "finite_domains", "factor_levels",
    "factors", "parameter_constraints", "hard_constraints", "safety_limits", "material_limits",
    "material_constraints", "equipment_limits", "equipment_constraints", "constraints",
]
METRIC_KEYS = [
    "response_metrics", "response_metric", "response_definitions", "response_variables",
    "response_outputs", "targets", "performance_metrics", "objectives", "metrics", "outcomes",
    "responses", "target_responses", "objective_values",
]
RESOURCE_KEYS = [
    "resource_contracts", "resources", "equipment", "equipment_list", "instruments", "devices",
    "facilities", "resource_catalog", "equipment_catalog",
]
PRICE_KEYS = [
    "price_contracts", "price_list", "prices", "cost_contracts", "procurement", "procurement_contracts",
    "supplier_quotes", "unit_prices", "material_prices",
]
BOOKING_KEYS = ["booking_contracts", "bookings", "booking", "scheduling_contracts", "queue_contracts"]
VALIDATION_KEYS = [
    "required_validation", "required_validations", "validation_rules", "validations",
    "required_checks", "acceptance_checks", "required_validation_rules", "hard_checks",
]
META_PLAN_KEYS = {
    "plan_id", "id", "name", "version", "label", "title", "description", "source_ref", "parameters",
    "params", "parameter_values", "settings", "parameter_set", "cost", "total_cost", "budget",
    "estimated_cost", "price", "duration", "duration_days", "time_days", "total_days", "runs",
    "n_runs", "replicates", "steps", "phases", "procedures", "work_packages", "timeline",
    "line_items", "cost_items", "items", "price_items", "costs", "materials", "consumables",
    "risks", "risk_register", "ethics", "compliance", "notes", "response", "responses",
    "predicted_response", "predicted_responses", "expected_response", "expected_responses",
    "outcomes", "predicted", "prediction", "response_predictions", "expected", "outcome",
    "predicted_outcome", "measured_response", "sample", "samples", "sample_size", "samples_required",
    "samples_available", "variables", "variable", "factors", "factor", "control_groups", "controls",
    "comparators", "decision_criteria", "readout", "success_criteria", "acceptance_criteria",
    "hypothesis", "rationale", "assumptions", "missing_info", "unit", "cost_per_run",
    "source", "reference", "notes_zh", "comment", "label_zh",
}


def num(x):
    if isinstance(x, bool):
        return None
    if isinstance(x, (int, float)):
        return float(x)
    if isinstance(x, str):
        m = re.search(r"-?\d+(?:\.\d+)?", x.replace(",", ""))
        if m:
            try:
                return float(m.group(0))
            except ValueError:
                return None
    return None


def get_any(d, keys, default=None):
    if not isinstance(d, dict):
        return default
    lowered = {str(k).lower(): k for k in d.keys()}
    for k in keys:
        kk = lowered.get(str(k).lower())
        if kk is not None and d.get(kk) is not None:
            return d[kk]
    return default


def find_paths(obj, names, path="case.json"):
    """Recursively find (path, value) for matching dict keys (first match wins per name)."""
    found = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{path}.{k}"
            if str(k).lower() in names:
                found.append((p, v))
            found.extend(find_paths(v, names, p))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            found.extend(find_paths(v, names, f"{path}[{i}]"))
    return found


def first_value(case, names):
    for key in names:
        if isinstance(case, dict):
            for k, v in case.items():
                if str(k).lower() == key:
                    return v, f"case.json#{k}"
        # nested under contracts / other dicts
    for path, v in find_paths(case, set(names)):
        return v, path
    return None, ""


def norm_domains(raw, base_path):
    out = []
    if raw is None:
        return out
    if isinstance(raw, dict):
        for k, v in raw.items():
            p = f"{base_path}.{k}"
            if isinstance(v, dict):
                d = {"parameter": str(k)}
                d.update({kk: vv for kk, vv in v.items() if kk not in ("parameter", "name", "param")})
                out.append(normalise_domain(d, p))
            elif isinstance(v, list):
                nums = [num(x) for x in v]
                if len(v) == 2 and all(n is not None for n in nums) and not isinstance(v[0], str):
                    out.append({"parameter": str(k), "min": nums[0], "max": nums[1], "source_ref": p})
                else:
                    out.append({"parameter": str(k), "allowed": v, "source_ref": p})
            elif isinstance(v, (int, float)):
                out.append({"parameter": str(k), "max": float(v), "source_ref": p})
        return [x for x in out if x]
    if not isinstance(raw, list):
        return out
    for i, item in enumerate(raw):
        p = f"{base_path}[{i}]"
        if isinstance(item, dict):
            d = normalise_domain(item, item.get("source_ref") or p)
            if d:
                out.append(d)
        elif isinstance(item, (int, float)):
            continue
    return out


def normalise_domain(item: dict, path: str):
    param = get_any(item, ["parameter", "name", "param", "key", "field", "factor", "variable", "参数"])
    if not param:
        return None
    d = {"parameter": str(param)}
    for key, aliases in [
        ("min", ["min", "lower", "low", "min_value", "minimum", "lower_bound", "lo", "最小"]),
        ("max", ["max", "upper", "high", "max_value", "maximum", "upper_bound", "hi", "最大"]),
        ("step", ["step", "increment", "granularity", "delta", "spacing", "步长"]),
        ("unit", ["unit", "units", "单位"]),
        ("kind", ["kind", "type", "category", "source_kind", "constraint_type", "limit_source"]),
    ]:
        v = get_any(item, aliases)
        if v is not None:
            d[key] = num(v) if key in ("min", "max", "step") else v
    allowed = get_any(item, ["allowed", "values", "enum", "choices", "levels", "options", "allowed_values", "list"])
    if allowed is not None:
        if isinstance(allowed, dict):
            allowed = list(allowed.keys())
        if isinstance(allowed, list):
            d["allowed"] = allowed
    # expression like "temperature_C <= 30"
    expr = get_any(item, ["expression", "rule", "constraint", "condition", "formula", "text", "description"])
    if isinstance(expr, str):
        m = re.search(r"([A-Za-z_][A-Za-z0-9_\-\.]*)\s*(<=|>=|<|>|≤|≥)\s*(-?\d+(?:\.\d+)?)", expr)
        if m and not any(k in d for k in ("min", "max", "allowed")):
            d["parameter"] = m.group(1)
            val = float(m.group(3))
            if m.group(2) in ("<=", "<", "≤"):
                d["max"] = val
            else:
                d["min"] = val
            d["kind"] = d.get("kind", "constraint")
        elif expr:
            d["_expression"] = expr
    if "source_ref" not in item:
        d["source_ref"] = path
    else:
        d["source_ref"] = item.get("source_ref")
    return d if any(k in d for k in ("min", "max", "allowed")) or d.get("_expression") else d


def normalise_plans(raw, base_path, price_map):
    out = []
    if isinstance(raw, dict):
        items = []
        for k, v in raw.items():
            if isinstance(v, dict):
                vv = dict(v)
                vv.setdefault("plan_id", k)
                items.append(vv)
        raw = items
    if not isinstance(raw, list):
        return out
    for i, p in enumerate(raw):
        if not isinstance(p, dict):
            continue
        path = p.get("source_ref") or f"{base_path}[{i}]"
        plan_id = get_any(p, ["plan_id", "id", "name", "label", "version", "plan", "name_zh"]) or f"P{i+1}"
        version = get_any(p, ["version", "label", "revision", "version_label"]) or plan_id
        params = get_any(p, ["parameters", "params", "parameter_values", "settings", "parameter_set", "parameter"])
        if isinstance(params, list):
            pd = {}
            for it in params:
                if isinstance(it, dict):
                    pname = get_any(it, ["name", "parameter", "param", "key"])
                    if pname:
                        pd[str(pname)] = get_any(it, ["value", "val", "level", "setting"])
                elif isinstance(it, (int, float, str)):
                    pd[str(len(pd) + 1)] = it
            params = pd
        if not isinstance(params, dict):
            params = {}
        params = {str(k): v for k, v in params.items() if v is not None}
        if not params:
            # numeric scalar fields that are not metadata
            for k, v in p.items():
                if str(k).lower() in META_PLAN_KEYS:
                    continue
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    params[str(k)] = v
        if not params and isinstance(p.get("parameter_values"), list):
            pass

        items_out = []
        raw_items = get_any(p, ["line_items", "cost_items", "items", "price_items", "costs", "materials", "consumables"])
        if isinstance(raw_items, dict):
            raw_items = list(raw_items.values())
        if isinstance(raw_items, list):
            for j, it in enumerate(raw_items):
                if not isinstance(it, dict):
                    continue
                name = get_any(it, ["item", "name", "description", "material", "consumable", "reagent", "kit"])
                qty = num(get_any(it, ["qty", "quantity", "count", "units", "n"]))
                unit_price = num(get_any(it, ["unit_price", "price", "unit_cost", "cost_per_unit", "cost"]))
                lead = num(get_any(it, ["lead_time_days", "lead_time", "lead_days", "delivery_days", "shipping_days"]))
                if unit_price is None and name and name in price_map:
                    unit_price = price_map[name].get("unit_price")
                if lead is None and name and name in price_map:
                    lead = price_map[name].get("lead_time_days")
                items_out.append(
                    {
                        "item": name or f"item{j+1}",
                        "qty": qty if qty is not None else 1,
                        "unit_price": unit_price,
                        "currency": get_any(it, ["currency"]) or "",
                        "lead_time_days": lead,
                        "category": get_any(it, ["category", "type", "kind"]) or "",
                        "equipment_id": get_any(it, ["equipment_id", "equipment", "device_id"]) or "",
                        "source_ref": it.get("source_ref") or f"{path}.line_items[{j}]",
                    }
                )

        steps_raw = get_any(p, ["steps", "phases", "procedures", "work_packages", "timeline"])
        steps_out = []
        if isinstance(steps_raw, list):
            for j, s in enumerate(steps_raw):
                if not isinstance(s, dict):
                    continue
                steps_out.append(
                    {
                        "id": str(get_any(s, ["id", "step_id", "name", "phase"]) or f"S{j+1}"),
                        "name": str(get_any(s, ["name", "title", "description", "step"]) or f"step {j+1}"),
                        "duration_days": num(get_any(s, ["duration_days", "duration", "days", "duration_day", "time_days"])),
                        "runs": num(get_any(s, ["runs", "replicates", "n_runs", "batches"])) or 1,
                        "waiting_days": num(get_any(s, ["waiting_days", "wait_days", "queue_days", "waiting", "turnaround_days"])) or 0,
                        "depends_on": get_any(s, ["depends_on", "dependencies", "after", "predecessors"]) or [],
                        "equipment_id": get_any(s, ["equipment_id", "equipment", "device_id", "instrument"]) or "",
                        "source_ref": s.get("source_ref") or f"{path}.steps[{j}]",
                    }
                )

        samples_raw = get_any(p, ["samples", "sample", "sample_size", "sampling"])
        samples = None
        if isinstance(samples_raw, dict):
            samples = {
                "required": num(get_any(samples_raw, ["required", "needed", "target", "n_required", "size"])),
                "available": num(get_any(samples_raw, ["available", "have", "n_available", "collected", "enrolled"])),
                "unit": get_any(samples_raw, ["unit", "units"]) or "",
                "yield_factor": num(get_any(samples_raw, ["yield_factor", "yield", "success_rate", "usable_rate"])),
                "source_ref": samples_raw.get("source_ref") or f"{path}.samples",
            }
        elif samples_raw is not None and num(samples_raw) is not None:
            samples = {"required": num(samples_raw), "available": None, "unit": "", "yield_factor": None, "source_ref": f"{path}.samples"}
        else:
            req = num(get_any(p, ["samples_required", "required_samples", "n_samples"]))
            avail = num(get_any(p, ["samples_available", "available_samples"]))
            if req is not None or avail is not None:
                samples = {"required": req, "available": avail, "unit": "", "yield_factor": None, "source_ref": path}

        response = get_any(p, ["response_predictions", "predicted_response", "predicted_responses",
                               "expected_response", "expected_responses", "responses", "response",
                               "outcomes", "predicted", "prediction", "expected", "outcome",
                               "predicted_outcome", "measured_response"])
        preds = {}
        if isinstance(response, dict):
            for k, v in response.items():
                n = num(v)
                if n is not None:
                    preds[str(k)] = n
                elif isinstance(v, dict):
                    nn = num(get_any(v, ["value", "mean", "predicted", "estimate", "expected"]))
                    if nn is not None:
                        preds[str(k)] = nn
        elif isinstance(response, (int, float)) and not isinstance(response, bool):
            preds["_value"] = float(response)

        risks = []
        for j, r in enumerate(get_any(p, ["risks", "risk_register", "risk_items"]) or [] if isinstance(get_any(p, ["risks", "risk_register", "risk_items"]), list) else []):
            if isinstance(r, dict):
                risks.append(
                    {
                        "id": str(get_any(r, ["id", "risk_id", "name"]) or f"R{j+1}"),
                        "risk": str(get_any(r, ["risk", "description", "statement", "name", "title"]) or f"risk {j+1}"),
                        "severity": str(get_any(r, ["severity", "level", "priority", "rank"]) or "unknown"),
                        "likelihood": str(get_any(r, ["likelihood", "probability"]) or "unknown"),
                        "mitigation": str(get_any(r, ["mitigation", "control", "prevention", "response"]) or ""),
                        "trigger": str(get_any(r, ["trigger", "threshold", "early_warning"]) or ""),
                        "fallback": str(get_any(r, ["fallback", "contingency", "backup", "alternative"]) or ""),
                        "escalation": str(get_any(r, ["escalation", "owner", "escalate_to"]) or ""),
                        "source_ref": r.get("source_ref") or f"{path}.risks[{j}]",
                    }
                )

        ethics = get_any(p, ["ethics", "compliance", "approval", "regulatory"])
        if isinstance(ethics, dict):
            ethics = dict(ethics)
            ethics.setdefault("source_ref", f"{path}.ethics")

        plan = {
            "plan_id": str(plan_id),
            "version": str(version),
            "label": str(get_any(p, ["label", "name", "title", "description"]) or plan_id),
            "source_ref": path,
            "parameters": params,
            "response_predictions": preds,
            "line_items": items_out,
            "steps": steps_out,
            "samples": samples,
            "control_groups": get_any(p, ["control_groups", "controls", "comparators"]) or [],
            "variables": get_any(p, ["variables", "variable", "factors", "factor"]) or {},
            "decision_criteria": get_any(p, ["decision_criteria", "readout", "success_criteria", "acceptance_criteria", "stopping_criteria"]) or [],
            "hypothesis": get_any(p, ["hypothesis", "rationale", "assumption"]) or "",
            "risks": risks,
            "ethics": ethics or {},
            "missing_info": get_any(p, ["missing_info"]) or [],
        }
        stated_cost = num(get_any(p, ["total_cost", "cost", "budget", "estimated_cost", "price"]))
        if stated_cost is not None:
            plan["stated_total_cost"] = stated_cost
            plan["stated_total_cost_source_ref"] = path
        stated_dur = num(get_any(p, ["duration_days", "total_days", "time_days", "duration"]))
        if stated_dur is not None:
            plan["stated_duration_days"] = stated_dur
            plan["stated_duration_source_ref"] = path
        runs = num(get_any(p, ["runs", "n_runs", "replicates", "replicates_total"]))
        if runs is not None:
            plan["runs"] = runs
        out.append(plan)
    return out


def normalise_resources(raw, base_path):
    out = []
    if isinstance(raw, dict):
        raw = raw.get("resources") or raw.get("equipment") or raw.get("items") or raw
    if isinstance(raw, dict):
        items = []
        for k, v in raw.items():
            if isinstance(v, dict):
                vv = dict(v)
                vv.setdefault("equipment_id", k)
                items.append(vv)
        raw = items
    if not isinstance(raw, list):
        return out
    for i, r in enumerate(raw):
        if not isinstance(r, dict):
            continue
        eid = get_any(r, ["equipment_id", "id", "device_id", "instrument_id", "name", "equipment"]) or f"EQ{i+1}"
        out.append(
            {
                "equipment_id": str(eid),
                "name": str(get_any(r, ["name", "title", "equipment", "device", "description"]) or eid),
                "status": str(get_any(r, ["status", "availability", "state", "owned"]) or "not_specified"),
                "booking_wait_days": num(get_any(r, ["booking_wait_days", "booking_wait", "wait_days", "queue_days", "waiting_days"])),
                "purchase_lead_days": num(get_any(r, ["purchase_lead_days", "purchase_lead", "delivery_days", "lead_time_days"])),
                "max_runs": num(get_any(r, ["max_runs", "capacity_runs", "max_batches"])),
                "capacity_per_run": get_any(r, ["capacity_per_run", "capacity", "throughput"]),
                "source_ref": r.get("source_ref") or f"{base_path}[{i}]",
                "_raw": {k: v for k, v in r.items() if k not in ("source_ref",)},
            }
        )
    return out


def normalise_prices(raw, base_path):
    out = []
    if isinstance(raw, dict):
        raw = raw.get("items") or raw.get("prices") or raw.get("price_contracts") or raw
    if isinstance(raw, dict):
        items = []
        for k, v in raw.items():
            if isinstance(v, dict):
                vv = dict(v)
                vv.setdefault("item", k)
                items.append(vv)
        raw = items
    if not isinstance(raw, list):
        return out
    for i, it in enumerate(raw):
        if not isinstance(it, dict):
            continue
        out.append(
            {
                "item": str(get_any(it, ["item", "name", "description", "material", "reagent", "kit"]) or f"item{i+1}"),
                "spec": get_any(it, ["spec", "specification", "size", "package"]) or "",
                "unit_price": num(get_any(it, ["unit_price", "price", "unit_cost", "cost"])),
                "currency": get_any(it, ["currency"]) or "",
                "lead_time_days": num(get_any(it, ["lead_time_days", "lead_time", "lead_days", "delivery_days"])),
                "equipment_id": get_any(it, ["equipment_id", "equipment"]) or "",
                "source_ref": it.get("source_ref") or f"{base_path}[{i}]",
            }
        )
    return out


def normalise_metrics(raw, base_path):
    out = []
    if isinstance(raw, dict):
        for k, v in raw.items():
            if isinstance(v, dict):
                d = {"name": str(k)}
                d.update({kk: vv for kk, vv in v.items() if kk not in ("name", "metric")})
                out.append(normalise_metric(d, f"{base_path}.{k}"))
            elif isinstance(v, (int, float, str)) and num(v) is not None:
                out.append(normalise_metric({"name": str(k), "target": v}, f"{base_path}.{k}"))
        return [x for x in out if x]
    if not isinstance(raw, list):
        return out
    for i, it in enumerate(raw):
        if isinstance(it, dict):
            out.append(normalise_metric(dict(it), it.get("source_ref") or f"{base_path}[{i}]"))
        elif isinstance(it, str):
            out.append({"name": it, "source_ref": f"{base_path}[{i}]"})
    return [x for x in out if x]


def normalise_metric(item: dict, path: str):
    name = get_any(item, ["name", "metric", "response", "variable", "output", "id", "key"])
    if not name:
        return None
    direction = get_any(item, ["direction", "goal", "sense", "optimize", "optimization", "maximize", "minimize", "preference"])
    if isinstance(direction, bool):
        direction = "max" if direction else "min"
    d = str(direction or "").lower()
    if d in ("higher_better", "higher", "more", "increase", "maximize", "maximise", "up", "越大越好"):
        direction = "max"
    elif d in ("lower_better", "lower", "less", "decrease", "minimize", "minimise", "down", "越小越好"):
        direction = "min"
    elif d in ("max", "min"):
        pass
    else:
        direction = ""
    m = {
        "name": str(name),
        "unit": get_any(item, ["unit", "units"]) or "",
        "direction": direction,
        "target": num(get_any(item, ["target", "target_value", "goal_value", "limit", "threshold", "goal", "desired"])),
        "min_acceptable": num(get_any(item, ["min_acceptable", "minimum_acceptable", "acceptable_min", "floor", "lower_limit", "min_value"])),
        "max_acceptable": num(get_any(item, ["max_acceptable", "maximum_acceptable", "acceptable_max", "ceiling", "upper_limit", "max_value"])),
        "measurement": str(get_any(item, ["measurement", "measurement_method", "method", "assay", "instrument", "procedure", "readout", "how_measured"]) or ""),
        "acceptable_variation": str(get_any(item, ["acceptable_variation", "variation", "tolerance", "cv", "precision", "repeatability", "error"]) or ""),
        "weight": num(get_any(item, ["weight", "importance"])),
        "formula": str(get_any(item, ["formula", "definition", "expression"]) or ""),
        "source_ref": item.get("source_ref") or path,
    }
    if item.get("description") and not m["measurement"]:
        m["measurement"] = str(item["description"])
    return m


def normalise_validations(raw, base_path):
    out = []
    if isinstance(raw, dict):
        items = []
        for k, v in raw.items():
            if isinstance(v, dict):
                vv = dict(v)
                vv.setdefault("id", k)
                items.append(vv)
            elif isinstance(v, str):
                items.append({"id": k, "type": v})
        raw = items
    if not isinstance(raw, list):
        return out
    for i, it in enumerate(raw):
        if isinstance(it, str):
            it = {"type": it}
        if not isinstance(it, dict):
            continue
        v = {
            "id": str(get_any(it, ["id", "name", "code", "rule_id"]) or f"V{i+1}"),
            "type": str(get_any(it, ["type", "kind", "rule", "check", "validation", "operator", "name"]) or ""),
            "parameter": get_any(it, ["parameter", "param", "field"]),
            "metric": get_any(it, ["metric", "response", "variable", "target_metric"]),
            "limit": num(get_any(it, ["limit", "threshold", "value", "target", "max", "min_value", "bound"])),
            "min": num(get_any(it, ["min", "lower", "minimum"])),
            "max": num(get_any(it, ["max", "upper", "maximum"])),
            "allowed": get_any(it, ["allowed", "values", "enum"]),
            "equipment_id": get_any(it, ["equipment_id", "equipment", "device"]),
            "direction": get_any(it, ["direction", "sense"]),
            "source_ref": it.get("source_ref") or f"{base_path}[{i}]",
        }
        raw_extra = {k: v for k, v in it.items() if k not in {
            "id", "name", "code", "rule_id", "type", "kind", "rule", "check", "validation", "operator",
            "parameter", "param", "field", "metric", "response", "variable", "target_metric", "limit",
            "threshold", "value", "target", "max", "min_value", "bound", "min", "lower", "minimum",
            "upper", "maximum", "allowed", "values", "enum", "equipment_id", "equipment", "device",
            "direction", "sense", "source_ref",
        }}
        for k, vv in raw_extra.items():
            v.setdefault(k, vv)
        out.append(v)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default="")
    args = ap.parse_args(argv)
    work = Path(args.work)
    manifest = read_json(work / "input_manifest.json", {}) or {}
    case_path = manifest.get("case_json") or "/input/case.json"
    case = read_json(case_path, {}) or {}
    if not isinstance(case, dict):
        case = {"_raw": case}
    notes = []

    # ---------------- source refs helper
    def ref_for(key):
        return f"case.json#{key}"

    # ---------------- price map (join by item name)
    prices_raw, prices_path = first_value(case, PRICE_KEYS)
    prices = normalise_prices(prices_raw, prices_path or "case.json#price_contracts")
    price_map = {p["item"]: p for p in prices}

    # ---------------- plans
    plans_raw, plans_path = first_value(case, PLAN_KEYS)
    plans = normalise_plans(plans_raw, (plans_path or "case.json#candidate_plans").replace("case.json#", "case.json#"), price_map)
    if not plans:
        notes.append("no candidate plans found automatically; fill plans[] in analysis.json from the materials")

    # ---------------- domains
    domains = []
    for key in DOMAIN_KEYS:
        if isinstance(case, dict) and key in case:
            d = norm_domains(case[key], ref_for(key))
            domains.extend(d)
    if not domains:
        for key in DOMAIN_KEYS:
            for path, v in find_paths(case, {key}):
                if path.count(".") <= 1 and isinstance(v, (list, dict)):
                    domains.extend(norm_domains(v, path))
                    break
    # de-duplicate
    seen = set()
    uniq_domains = []
    for d in domains:
        k = json.dumps(d, ensure_ascii=False, sort_keys=True)
        if k not in seen:
            seen.add(k)
            uniq_domains.append(d)
    domains = uniq_domains

    # ---------------- resources
    resources = []
    resources_raw, resources_path = first_value(case, RESOURCE_KEYS)
    if resources_raw is not None:
        resources = normalise_resources(resources_raw, resources_path or "case.json#resource_contracts")
    bookings_raw, bookings_path = first_value(case, BOOKING_KEYS)
    if isinstance(bookings_raw, dict):
        bookings_raw = bookings_raw.get("bookings") or bookings_raw.get("items") or bookings_raw
    if isinstance(bookings_raw, dict):
        items = []
        for k, v in bookings_raw.items():
            if isinstance(v, dict):
                vv = dict(v)
                vv.setdefault("equipment_id", k)
                items.append(vv)
        bookings_raw = items
    if isinstance(bookings_raw, list):
        for i, b in enumerate(bookings_raw):
            if not isinstance(b, dict):
                continue
            eid = str(get_any(b, ["equipment_id", "equipment", "device", "id", "resource"]) or f"EQ{i+1}")
            wait = num(get_any(b, ["booking_wait_days", "wait_days", "queue_days", "waiting_days", "lead_time_days", "delay_days"]))
            status = get_any(b, ["status", "availability"])
            found = next((r for r in resources if r["equipment_id"] == eid or r["name"] == eid), None)
            if found is not None:
                if wait is not None:
                    found["booking_wait_days"] = wait
                if status:
                    found["status"] = str(status)
            else:
                resources.append(
                    {
                        "equipment_id": eid,
                        "name": str(get_any(b, ["name", "equipment_name"]) or eid),
                        "status": str(status or "not_specified"),
                        "booking_wait_days": wait,
                        "purchase_lead_days": num(get_any(b, ["purchase_lead_days", "purchase_lead"])),
                        "max_runs": num(get_any(b, ["max_runs", "capacity_runs"])),
                        "capacity_per_run": get_any(b, ["capacity_per_run", "capacity", "throughput"]),
                        "source_ref": b.get("source_ref") or f"{(bookings_path or 'case.json#booking_contracts')}[{i}]",
                        "_raw": {},
                    }
                )

    # ---------------- inferred device limits from resource fields (max_rpm etc.)
    inferred = []
    for r in resources:
        raw = r.get("_raw") or {}
        for k, v in raw.items():
            n = num(v)
            if n is None:
                continue
            m = re.match(r"^(max|min)_(.+)$", str(k).lower()) or re.match(r"^(.+?)_(max|min)$", str(k).lower())
            if not m:
                continue
            if str(k).lower().startswith(("max_", "min_")):
                bound, suffix = m.group(1), m.group(2)
            else:
                suffix, bound = m.group(1), m.group(2)
            for d in domains:
                pn = str(d.get("parameter", "")).lower()
                if pn == suffix or pn.endswith("_" + suffix) or pn.endswith(suffix):
                    inferred.append(
                        {
                            "parameter": d["parameter"],
                            "min" if bound == "min" else "max": n,
                            "kind": "device_limit",
                            "inferred_from": f"{r['equipment_id']}.{k}",
                            "source_ref": r.get("source_ref", ""),
                            "note": "inferred by suffix match; verify against equipment manual/contract",
                        }
                    )

    # ---------------- contracts
    budget_raw, budget_path = first_value(case, ["budget", "cost_budget", "budget_limit", "max_budget", "price_limit"])
    budget = None
    if isinstance(budget_raw, dict):
        budget = {
            "limit": num(get_any(budget_raw, ["limit", "max", "total", "value", "amount", "budget"])),
            "currency": get_any(budget_raw, ["currency"]) or "",
            "source_ref": budget_raw.get("source_ref") or budget_path,
        }
    elif budget_raw is not None and num(budget_raw) is not None:
        budget = {"limit": num(budget_raw), "currency": "", "source_ref": budget_path}

    deadline_raw, deadline_path = first_value(case, ["deadline", "time_budget", "schedule", "duration_limit", "time_limit", "timeframe"])
    deadline = None
    if isinstance(deadline_raw, dict):
        deadline = {
            "start_date": get_any(deadline_raw, ["start_date", "start", "begin", "from", "start_at"]) or "",
            "end_date": get_any(deadline_raw, ["end_date", "end", "finish", "to", "due", "deadline_date"]) or "",
            "max_days": num(get_any(deadline_raw, ["max_days", "limit", "days", "duration_days", "budget_days", "total_days", "max_duration_days"])),
            "source_ref": deadline_raw.get("source_ref") or deadline_path,
        }
    elif deadline_raw is not None and num(deadline_raw) is not None:
        deadline = {"start_date": "", "end_date": "", "max_days": num(deadline_raw), "source_ref": deadline_path}

    validation_raw, validation_path = first_value(case, VALIDATION_KEYS)
    validations = normalise_validations(validation_raw, validation_path or "case.json#required_validation")

    metrics = []
    metric_paths = []
    for key in METRIC_KEYS:
        if isinstance(case, dict) and key in case:
            v = case[key]
            if key in ("metrics", "outcomes", "responses", "objectives") and isinstance(v, (list, dict)) and not isinstance(v, dict):
                pass
            m = normalise_metrics(v, ref_for(key))
            if m:
                metrics.extend(m)
                metric_paths.append(key)
    # de-duplicate metrics by name (prefer first)
    seen_m = set()
    uniq_metrics = []
    for m in metrics:
        if m["name"] in seen_m:
            continue
        seen_m.add(m["name"])
        uniq_metrics.append(m)
    metrics = uniq_metrics
    # metrics implied by required validations
    for v in validations:
        t = str(v.get("type", "")).lower()
        if v.get("metric") and not any(m["name"] == v["metric"] for m in metrics):
            metrics.append(
                {
                    "name": str(v["metric"]),
                    "unit": "",
                    "direction": "max" if ("geq" in t or "min" in t or ">=" in t) else ("min" if ("leq" in t or "<=" in t) else ""),
                    "target": v.get("limit"),
                    "min_acceptable": None,
                    "max_acceptable": None,
                    "measurement": "",
                    "acceptable_variation": "",
                    "weight": None,
                    "formula": "",
                    "source_ref": v.get("source_ref", ""),
                }
            )

    cost_per_run_raw = first_value(case, ["cost_per_run", "run_cost", "per_run_cost", "cost_per_candidate", "per_point_cost", "cost_per_experiment"])
    cost_per_run = None
    if cost_per_run_raw[0] is not None:
        v, p = cost_per_run_raw
        if isinstance(v, dict):
            cost_per_run = {
                "amount": num(get_any(v, ["amount", "value", "cost", "unit_cost"])),
                "currency": get_any(v, ["currency"]) or "",
                "includes": get_any(v, ["includes", "description", "note"]) or "",
                "source_ref": v.get("source_ref") or p,
            }
        elif num(v) is not None:
            cost_per_run = {"amount": num(v), "currency": "", "includes": "", "source_ref": p}

    time_per_point_raw = first_value(case, ["time_per_point_days", "days_per_run", "duration_per_run", "time_per_candidate_days"])
    time_per_point = num(time_per_point_raw[0]) if time_per_point_raw[0] is not None else None

    search_raw = first_value(case, ["search_budget", "search_plan", "experiment_budget", "optimization_budget", "search"])
    search_budget = {}
    if isinstance(search_raw[0], dict):
        sb = search_raw[0]
        search_budget = {
            "max_points": num(get_any(sb, ["max_points", "max_runs", "max_experiments", "budget_runs", "n_points", "max_trials"])),
            "max_rounds": num(get_any(sb, ["max_rounds", "rounds", "n_rounds"])),
            "initial_points": num(get_any(sb, ["initial_points", "n_initial", "initial_count"])),
            "points_per_round": num(get_any(sb, ["points_per_round", "per_round", "batch_size"])),
            "min_improvement": num(get_any(sb, ["min_improvement", "improvement_threshold", "tolerance"])),
            "max_time_days": num(get_any(sb, ["max_time_days", "time_limit_days", "max_days"])),
            "source_ref": search_raw[1],
        }

    historical_raw, historical_path = first_value(case, ["historical_data", "history", "historical_runs", "pilot_data", "previous_experiments", "historical"])
    historical = []
    if isinstance(historical_raw, list):
        for i, h in enumerate(historical_raw):
            if not isinstance(h, dict):
                continue
            params = get_any(h, ["parameters", "params", "x", "inputs", "settings", "conditions"])
            resps = get_any(h, ["responses", "response", "y", "outputs", "measurements", "outcomes", "results", "metrics"])
            if isinstance(resps, (int, float)) and not isinstance(resps, bool):
                resps = {"_value": float(resps)}
            historical.append(
                {
                    "id": str(get_any(h, ["id", "run_id", "name"]) or f"H{i+1}"),
                    "parameters": params if isinstance(params, dict) else {},
                    "responses": {
                        str(k): num(v) for k, v in (resps or {}).items() if num(v) is not None
                    } if isinstance(resps, dict) else {},
                    "source_ref": h.get("source_ref") or f"{(historical_path or 'case.json#historical_data')}[{i}]",
                }
            )

    response_model_raw, response_model_path = first_value(case, ["response_model", "predictive_model", "surrogate_model", "proxy_model", "model"])
    response_model = None
    if isinstance(response_model_raw, dict):
        response_model = dict(response_model_raw)
        response_model.setdefault("source_ref", response_model_path)

    sources_raw = first_value(case, ["sources", "references", "documents", "source_documents"])[0]
    sources = sources_raw if isinstance(sources_raw, list) else ([] if sources_raw is None else [sources_raw])

    objective = first_value(case, ["objective", "goal", "research_goal", "research_question", "aim", "purpose", "background", "title"])[0]
    title = first_value(case, ["title", "title_zh", "name"])[0]

    # top-level design helpers
    design = {
        "variables": first_value(case, ["variables", "variable_definitions"])[0] or {},
        "control_groups": first_value(case, ["control_groups", "controls", "required_controls", "comparators"])[0] or [],
        "decision_criteria": first_value(case, ["decision_criteria", "success_criteria", "acceptance_criteria", "readout"])[0] or [],
        "hypothesis": first_value(case, ["hypothesis", "research_hypothesis"])[0] or "",
        "steps": first_value(case, ["steps", "protocol", "experimental_procedure"])[0] or [],
        "ethics": first_value(case, ["ethics", "compliance", "approvals"])[0] or {},
        "samples": first_value(case, ["samples", "sample", "sample_size"])[0] or None,
    }

    analysis = {
        "case_id": manifest.get("case_id") or case.get("case_id") or "unknown-case",
        "title": str(title or ""),
        "objective": str(objective or ""),
        "currency": (budget or {}).get("currency") or "CNY",
        "plans": plans,
        "contracts": {
            "budget": budget,
            "deadline": deadline,
            "resources": [{k: v for k, v in r.items() if k != "_raw"} for r in resources],
            "domains": domains,
            "inferred_device_limits": inferred,
            "required_validation": validations,
            "response_metrics": metrics,
            "price_contracts": prices,
            "cost_per_run": cost_per_run,
            "time_per_point_days": time_per_point,
            "search_budget": search_budget,
        },
        "response_model": response_model,
        "historical_data": historical,
        "design": design,
        "sources": sources,
        "assumptions": [],
        "missing_info": [],
    }

    out_path = Path(args.out) if args.out else work / "analysis.draft.json"
    write_json(out_path, analysis)

    print(f"seeded analysis -> {out_path}")
    print(f"  plans: {len(plans)} {[p['plan_id'] for p in plans]}")
    print(f"  domains: {len(domains)}  params: {sorted({d['parameter'] for d in domains})}")
    print(f"  resources: {len(resources)}  prices: {len(prices)}  validations: {len(validations)}")
    print(f"  metrics: {[m['name'] for m in metrics]}")
    print(f"  budget: {budget}  deadline: {deadline}")
    print(f"  cost_per_run: {cost_per_run}  search_budget: {search_budget}")
    print(f"  response_model: {type(response_model).__name__}  historical: {len(historical)}")
    if inferred:
        print(f"  inferred_device_limits: {len(inferred)} (for review)")
    for n in notes:
        print("  note:", n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
