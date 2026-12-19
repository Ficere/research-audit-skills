#!/usr/bin/env python3
"""End-to-end self-check on a synthetic parameter-optimisation case.

  python3 scripts/selfcheck.py --work /tmp/opt-selfcheck

Builds a synthetic case (3 candidate versions, finite parameter domains + material
limit, price/lead contracts, resources with booking waits, budget/deadline,
required validation rules, a linear response model, search budget and an
output_contract), runs the full pipeline and exercises negative gates plus the
conflict / kNN / no-feasible branches.
"""
from __future__ import annotations

import argparse
import copy
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from auditlib import read_json, write_json  # noqa: E402
import calc_param  # noqa: E402


def run_script(name, *args, expect_ok=True, cwd=None):
    cmd = [sys.executable, str(SCRIPT_DIR / name), *args]
    p = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd)
    if expect_ok and p.returncode != 0:
        raise RuntimeError(f"{name} failed ({p.returncode}):\n{p.stdout}\n{p.stderr}")
    return p


def build_case(case_id="SELF-OPT-01"):
    def line_items(sub, cat, vial, csub, ccat, cvial):
        return [
            {"item": "substrate", "qty": sub, "unit_price": csub, "currency": "CNY", "lead_time_days": 4, "category": "material"},
            {"item": "catalyst", "qty": cat, "unit_price": ccat, "currency": "CNY", "lead_time_days": 2, "category": "material"},
            {"item": "vial", "qty": vial, "unit_price": cvial, "currency": "CNY", "lead_time_days": 1, "category": "consumable"},
        ]

    steps = [
        {"id": "S1", "name": "charge and heat", "duration_days": 5, "runs": 1, "waiting_days": 0, "depends_on": [], "equipment_id": "EQ-REACTOR"},
        {"id": "S2", "name": "HPLC analysis", "duration_days": 4, "runs": 1, "waiting_days": 0, "depends_on": ["S1"], "equipment_id": "EQ-HPLC"},
    ]
    return {
        "case_id": case_id,
        "title": "Catalytic coupling yield optimisation (synthetic self-check case)",
        "objective": "Maximise HPLC yield_pct of the coupling reaction by choosing temperature_C, catalyst_mg and time_min under a 6,000 CNY budget and a 30-day deadline.",
        "source_documents": [{"id": "SRC-1", "title": "Protocol excerpt", "path": "materials/protocol.txt"}],
        "budget": {"limit": 6000, "currency": "CNY", "source_ref": "case.json#budget"},
        "deadline": {"start_date": "2027-03-01", "end_date": "2027-03-31", "max_days": 30, "source_ref": "case.json#deadline"},
        "parameter_domains": [
            {"parameter": "temperature_C", "min": 20, "max": 35, "unit": "°C", "kind": "protocol", "source_ref": "case.json#parameter_domains[0]"},
            {"parameter": "catalyst_mg", "min": 0.5, "max": 2.0, "step": 0.5, "unit": "mg", "kind": "protocol", "source_ref": "case.json#parameter_domains[1]"},
            {"parameter": "time_min", "allowed": [15, 30, 45, 60], "unit": "min", "kind": "protocol", "source_ref": "case.json#parameter_domains[2]"},
        ],
        "material_limits": [
            {"parameter": "temperature_C", "max": 30, "kind": "material_heat_limit", "source_ref": "case.json#material_limits[0]"}
        ],
        "resource_contracts": {
            "resources": [
                {"equipment_id": "EQ-REACTOR", "name": "jacketed reactor", "status": "available", "booking_wait_days": 2, "max_runs": 20, "source_ref": "case.json#resource_contracts.resources[0]"},
                {"equipment_id": "EQ-HPLC", "name": "HPLC", "status": "available", "booking_wait_days": 3, "source_ref": "case.json#resource_contracts.resources[1]"},
            ]
        },
        "price_contracts": [
            {"item": "substrate", "unit_price": 1200, "currency": "CNY", "lead_time_days": 4, "source_ref": "case.json#price_contracts[0]"},
            {"item": "catalyst", "unit_price": 300, "currency": "CNY", "lead_time_days": 2, "source_ref": "case.json#price_contracts[1]"},
            {"item": "vial", "unit_price": 5, "currency": "CNY", "lead_time_days": 1, "source_ref": "case.json#price_contracts[2]"},
        ],
        "response_metrics": [
            {"name": "yield_pct", "unit": "%", "direction": "max", "target": 80, "min_acceptable": 65,
             "measurement": "HPLC peak area ratio against an internal standard (3 injections)",
             "acceptable_variation": "±3% relative", "weight": 1, "source_ref": "case.json#response_metrics[0]"}
        ],
        "response_model": {"type": "linear", "metric": "yield_pct", "intercept": 20,
                           "coefficients": {"temperature_C": 1.2, "catalyst_mg": 12, "time_min": 0.4},
                           "source_ref": "case.json#response_model"},
        "historical_data": [
            {"id": "H1", "parameters": {"temperature_C": 22, "catalyst_mg": 0.5, "time_min": 15}, "responses": {"yield_pct": 49.0}},
            {"id": "H2", "parameters": {"temperature_C": 25, "catalyst_mg": 1.0, "time_min": 30}, "responses": {"yield_pct": 62.0}},
            {"id": "H3", "parameters": {"temperature_C": 28, "catalyst_mg": 1.5, "time_min": 45}, "responses": {"yield_pct": 82.0}},
        ],
        "cost_per_run": {"amount": 500, "currency": "CNY", "includes": "reactor time + consumables + HPLC run", "source_ref": "case.json#cost_per_run"},
        "search_budget": {"max_points": 6, "max_rounds": 3, "initial_points": 3, "points_per_round": 2,
                          "min_improvement": 2.0, "max_time_days": 30, "source_ref": "case.json#search_budget"},
        "required_validation": [
            {"id": "V1", "type": "budget_leq", "limit": 6000, "source_ref": "case.json#required_validation[0]"},
            {"id": "V2", "type": "time_leq", "limit": 30, "source_ref": "case.json#required_validation[1]"},
            {"id": "V3", "type": "samples_geq", "limit": 24, "source_ref": "case.json#required_validation[2]"},
            {"id": "V4", "type": "param_in", "parameter": "temperature_C", "source_ref": "case.json#required_validation[3]"},
            {"id": "V5", "type": "response_geq", "metric": "yield_pct", "limit": 80, "source_ref": "case.json#required_validation[4]"},
            {"id": "V6", "type": "resource_available", "equipment_id": "EQ-HPLC", "source_ref": "case.json#required_validation[5]"},
        ],
        "candidate_plans": [
            {
                "plan_id": "P1", "version": "v1",
                "parameters": {"temperature_C": 37, "catalyst_mg": 2.0, "time_min": 45},
                "samples": {"required": 24, "available": 30, "unit": "vials", "yield_factor": 1.0},
                "line_items": line_items(2, 2, 30, 1200, 300, 5),
                "steps": steps,
                "risks": [{"id": "R1", "risk": "exotherm at high temperature", "severity": "high", "likelihood": "medium",
                           "mitigation": "add a temperature probe and a cooling bath", "fallback": "stop heating and quench",
                           "trigger": "temperature > 35 C", "escalation": "PI"}],
                "ethics": {"humans": False, "hazardous_reagents": ["Pd catalyst"], "approval_status": "not_mentioned"},
                "source_ref": "case.json#candidate_plans[0]",
            },
            {
                "plan_id": "P2", "version": "v2",
                "parameters": {"temperature_C": 28, "catalyst_mg": 1.5, "time_min": 30},
                "samples": {"required": 24, "available": 30, "unit": "vials", "yield_factor": 1.0},
                "line_items": line_items(2, 1, 25, 1200, 300, 5),
                "steps": steps,
                "risks": [{"id": "R2", "risk": "catalyst lot variability", "severity": "high", "likelihood": "low",
                           "mitigation": "use one lot and run a blank", "fallback": "re-run with a second lot",
                           "trigger": "blank yield deviation > 5%", "escalation": "PI"}],
                "ethics": {"humans": False, "hazardous_reagents": ["Pd catalyst"], "approval_status": "approved"},
                "source_ref": "case.json#candidate_plans[1]",
            },
            {
                "plan_id": "P3", "version": "v3",
                "parameters": {"temperature_C": 25, "catalyst_mg": 1.0, "time_min": 60},
                "samples": {"required": 24, "available": 30, "unit": "vials", "yield_factor": 1.0},
                "line_items": line_items(3, 2, 400, 1200, 300, 5),
                "steps": steps,
                "risks": [{"id": "R3", "risk": "prolonged heating degrades product", "severity": "medium", "likelihood": "medium",
                           "mitigation": "monitor by TLC", "fallback": "stop at 45 min", "trigger": "degradation peak > 2%", "escalation": "PI"}],
                "ethics": {"humans": False, "hazardous_reagents": ["Pd catalyst"], "approval_status": "approved"},
                "source_ref": "case.json#candidate_plans[2]",
            },
        ],
        "output_contract": {
            "parameter_plan": "parameter_plan.json",
            "response_metrics": "response_metrics.json",
            "search_plan": "search_plan.json",
            "cost_analysis": "cost_analysis.json",
            "ranking": "ranking.json",
            "risks": "risks.json",
            "report": "report.md",
            "result": "result.json",
        },
        "sources": [{"id": "SRC-1", "title": "Protocol excerpt", "path": "materials/protocol.txt"}],
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/tmp/opt-selfcheck")
    args = ap.parse_args(argv)
    root = Path(args.work)
    if root.exists():
        shutil.rmtree(root)
    work = root / "case"
    inp = work / "input"
    (inp / "materials").mkdir(parents=True, exist_ok=True)
    passed = failed = 0

    def check(cond, name, detail=""):
        nonlocal passed, failed
        if cond:
            passed += 1
            print("  PASS", name)
        else:
            failed += 1
            print("  FAIL", name, detail)

    case = build_case()
    write_json(inp / "case.json", case)
    (inp / "materials" / "protocol.txt").write_text(
        "Synthetic protocol excerpt: coupling reaction, 20-35 C reactor range, 25 mL vial, "
        "HPLC readout yield_pct, 24 vials required; material heat limit 30 C.\n", encoding="utf-8"
    )
    (inp / "task.md").write_text("# Constrained parameter optimisation (synthetic self-check)\n\n"
                                 "Design the parameters, search and cost/time trade-off; read actual files.\n", encoding="utf-8")

    # ---------------- discovery + extraction + seeding
    run_script("discover_input.py", "--input", str(inp), "--work", str(work))
    manifest = read_json(work / "input_manifest.json")
    check(manifest.get("case_id") == "SELF-OPT-01", "discover: case_id")
    check((manifest.get("output_contract") or {}).get("search_plan", {}).get("filename") == "search_plan.json", "discover: contract mapping")
    check((manifest.get("output_contract") or {}).get("ranking", {}).get("kind") == "candidate_ranking", "discover: contract kind")

    run_script("extract_docs.py", "--input", str(inp), "--work", str(work))
    mats = read_json(work / "materials.json")
    check(mats is not None and len(mats.get("blocks", [])) >= 1, "extract: materials parsed")
    check((work / "case_tables.txt").exists() and "candidate_plans" in (work / "case_tables.txt").read_text(encoding="utf-8"), "extract: case tables")

    run_script("seed_analysis.py", "--work", str(work))
    seeded = read_json(work / "analysis.draft.json")
    check(len(seeded["plans"]) == 3 and [p["plan_id"] for p in seeded["plans"]] == ["P1", "P2", "P3"], "seed: 3 plans")
    dom_params = sorted({d["parameter"] for d in seeded["contracts"]["domains"]})
    check(dom_params == ["catalyst_mg", "temperature_C", "time_min"] and len(seeded["contracts"]["domains"]) == 4, "seed: 3 parameters + 4 domain entries (protocol + material limit)", str([d["parameter"] for d in seeded["contracts"]["domains"]]))
    check(len(seeded["contracts"]["resources"]) == 2, "seed: resources")
    check(len(seeded["contracts"]["required_validation"]) == 6, "seed: validations")
    check(len(seeded["contracts"]["response_metrics"]) == 1 and seeded["contracts"]["response_metrics"][0]["target"] == 80.0, "seed: response metric")
    check((seeded["contracts"]["budget"] or {}).get("limit") == 6000.0, "seed: budget")
    check((seeded["contracts"]["deadline"] or {}).get("max_days") == 30.0, "seed: deadline")
    check(seeded["response_model"] is not None and seeded["response_model"].get("coefficients"), "seed: response model")
    check(len(seeded["historical_data"]) == 3, "seed: historical data")
    check((seeded["contracts"]["cost_per_run"] or {}).get("amount") == 500.0, "seed: cost_per_run")
    check((seeded["contracts"]["search_budget"] or {}).get("max_points") == 6.0, "seed: search budget")
    check(len(seeded["plans"][0]["line_items"]) == 3, "seed: line items")
    check(seeded["plans"][1]["parameters"]["temperature_C"] == 28, "seed: parameters")
    check(seeded["plans"][0]["control_groups"] == [], "seed: controls empty (not invented)")

    # ---------------- calculation
    run_script("calc_param.py", "--work", str(work))
    calc = read_json(work / "calculations.json")
    plans = {p["plan_id"]: p for p in calc["plans"]}
    check(plans["P1"]["verdict"] == "infeasible", "calc: P1 infeasible", plans["P1"]["verdict"])
    check(plans["P2"]["verdict"] == "feasible", "calc: P2 feasible", plans["P2"]["verdict"])
    check(plans["P3"]["verdict"] == "infeasible", "calc: P3 infeasible", plans["P3"]["verdict"])
    check(abs(plans["P1"]["cost"]["total"] - 3150) < 1e-6, "calc: P1 cost 3150", plans["P1"]["cost"]["total"])
    check(abs(plans["P2"]["cost"]["total"] - 2825) < 1e-6, "calc: P2 cost 2825", plans["P2"]["cost"]["total"])
    check(abs(plans["P3"]["cost"]["total"] - 6200) < 1e-6, "calc: P3 cost 6200", plans["P3"]["cost"]["total"])
    check(abs(plans["P2"]["total_duration_days"] - 16) < 1e-6, "calc: P2 duration 16 (9 steps + 4 lead + 3 wait)", plans["P2"]["total_duration_days"])
    check(plans["P2"]["parameters_ok"] is True, "calc: P2 parameters ok")
    check(plans["P1"]["parameters_ok"] is False, "calc: P1 parameter out of domain")
    check(any(b["code"] == "over_budget" for b in plans["P3"]["blockers"]), "calc: P3 over budget")
    check(any(b["code"] == "parameter_out_of_domain" for b in plans["P1"]["blockers"]), "calc: P1 out of domain")
    check(abs(plans["P1"]["response_predictions"]["yield_pct"] - 106.4) < 1e-6, "calc: P1 linear prediction 106.4", plans["P1"]["response_predictions"])
    check(abs(plans["P2"]["response_predictions"]["yield_pct"] - 83.6) < 1e-6, "calc: P2 linear prediction 83.6", plans["P2"]["response_predictions"])
    check(abs(plans["P3"]["response_predictions"]["yield_pct"] - 86.0) < 1e-6, "calc: P3 linear prediction 86.0", plans["P3"]["response_predictions"])
    check(plans["P2"]["response_eval"]["yield_pct"]["met"] is True, "calc: P2 target met")
    check(plans["P1"]["steps"]["critical_path_days"] == 9, "calc: critical path 9")
    check(plans["P2"]["samples"]["status"] == "sufficient", "calc: samples sufficient")
    dom = {d["parameter"]: d for d in calc["feasible_domain"]["parameters"]}
    check(dom["temperature_C"]["feasible_min"] == 20 and dom["temperature_C"]["feasible_max"] == 30, "calc: temperature domain intersected [20,30] (material limit 30)", (dom["temperature_C"]["feasible_min"], dom["temperature_C"]["feasible_max"]))
    check(dom["catalyst_mg"]["step"] == 0.5 and dom["catalyst_mg"]["feasible_count"] == 4, "calc: catalyst step grid 4 values")
    check(dom["time_min"]["allowed_values"] == [15, 30, 45, 60], "calc: time allowed values")
    check(calc["recommended"]["plan_id"] == "P2", "calc: recommends P2", calc["recommended"])
    check(calc["ranking"][0]["plan_id"] == "P2" and calc["ranking"][0]["rank"] == 1, "calc: ranking P2 first")
    check(calc["search"]["method"] == "model_assisted_sequential", "calc: model-assisted search", calc["search"].get("method"))
    sb = calc["search"]["budget"]
    check(sb["planned_points"] == 5 and sb["total_cost"] == 2500 and sb["within_budget"] is True and sb["planned_points"] <= sb["max_points"], "calc: search budget 5 pts / 2500 CNY within 6-pt cap", sb)
    check(len(calc["search"]["initial_points"]) == 3, "calc: 3 initial points")
    check(calc["search"]["initial_points"][0]["basis"] == "incumbent_plan", "calc: incumbent first initial point")
    check(calc["search"]["initial_points"][1]["basis"] == "best_predicted", "calc: best predicted second initial point")
    check(calc["search"]["budget"]["max_points"] == 6, "calc: max points from search budget")

    # ---------------- validate + assemble
    run_script("validate_review.py", "--work", str(work))
    val = read_json(work / "validation.json")
    check(val["ok"] is True, "validate: draft passes", json.dumps(val["errors"], ensure_ascii=False))
    out = work / "output"
    run_script("assemble_outputs.py", "--work", str(work), "--output", str(out))
    result = read_json(out / "result.json")
    check(result["case_id"] == "SELF-OPT-01", "assemble: case_id")
    check(result["status"] == "ok", "assemble: status ok", result["status"])
    check(result["result"]["recommended_plan_id"] == "P2", "assemble: recommended P2")
    check(len(result["result"]["key_parameters"]) == 3, "assemble: 3 key parameters")
    check(abs(result["result"]["key_parameters"][0].get("recommended_value", 0) - 28) < 1e-6 or abs(result["result"]["key_parameters"][1].get("recommended_value", 0) - 28) < 1e-6, "assemble: recommended temperature 28")
    check(result["result"]["response_metrics"][0]["predicted"] == 83.6, "assemble: predicted yield 83.6")
    check(result["result"]["search_strategy"]["budget"]["planned_points"] == 5, "assemble: search points")
    check(len(result["result"]["candidate_ranking"]) == 3, "assemble: ranking 3")
    check(len(result["result"]["findings"]) >= 3, "assemble: findings")
    check(len(result["result"]["exception_handling"]) >= 6, "assemble: exception scenarios")
    for f in ("parameter_plan.json", "response_metrics.json", "search_plan.json", "cost_analysis.json", "ranking.json", "risks.json", "report.md"):
        check((out / f).exists(), f"assemble: contract file {f}")
    check(result["output_contract_map"].get("search_plan", {}).get("file") == "search_plan.json", "assemble: contract map")
    check(result.get("ranking") == "ranking.json", "assemble: contract field echoed in result.json")
    check("推荐版本" in (out / "report.md").read_text(encoding="utf-8"), "assemble: report content")
    binary_ext = {".png", ".pdf", ".docx", ".pptx", ".xlsx", ".jpg", ".zip"}
    check(not any(p.suffix.lower() in binary_ext for p in out.rglob("*")), "assemble: outputs text only")

    # ---------------- negative gates
    review = read_json(work / "param_review.draft.json")
    cobj = copy.deepcopy(case)

    def neg(name, mutate, needle):
        rv = copy.deepcopy(review)
        mutate(rv)
        rpath = work / "neg_review.json"
        write_json(rpath, rv)
        p = run_script("validate_review.py", "--work", str(work), "--review", str(rpath), expect_ok=False)
        ok = p.returncode != 0 and needle in p.stdout
        check(ok, f"negative: {name}", p.stdout[-300:] if not ok else "")

    def wrong_rec(r):
        r["recommended_plan_id"] = "P3"
        r["recommended_version"] = "v3"

    def out_of_domain_value(r):
        for k in r["key_parameters"]:
            if k["name"] == "temperature_C":
                k["recommended_value"] = 40

    def wrong_bound(r):
        for k in r["key_parameters"]:
            if k["name"] == "temperature_C":
                k["feasible_max"] = 35

    def wrong_pred(r):
        r["response_metrics"][0]["predicted"] = 99.0

    def drop_metric(r):
        r["response_metrics"] = []

    def bad_search_point(r):
        r["search_strategy"]["initial_points"][0]["parameters"]["temperature_C"] = 40

    def bad_search_cost(r):
        r["search_strategy"]["budget"]["total_cost"] = 1234

    def drop_blocker(r):
        for row in r["candidate_ranking"]:
            if row["plan_id"] == "P3":
                row["blockers"] = []

    def bad_rank(r):
        r["candidate_ranking"][0]["rank"] = 2

    def drop_exception(r):
        r["exception_handling"] = [e for e in r["exception_handling"] if "permission" not in str(e.get("scenario", ""))]

    def risk_no_fallback(r):
        r["risks"][0]["fallback"] = ""

    def bad_ref(r):
        r["findings"][0]["evidence"][0]["source_ref"] = "case.json#no_such_path[9]"

    def drop_missing(r):
        r["missing_info"] = []

    def drop_finding(r):
        codes = {f.get("code") for f in r["findings"]}
        keep = {"parameter_out_of_domain", "over_budget"}
        if "parameter_out_of_domain" in codes and "over_budget" in codes:
            r["findings"] = [f for f in r["findings"] if f.get("code") in keep or f.get("type") in ("repair",)]

    def fake_ranking_cost(r):
        r["candidate_ranking"][0]["cost"] = 999

    neg("recommended plan contradicts calculations", wrong_rec, "contradicts calculations")
    neg("recommended value outside feasible domain", out_of_domain_value, "outside the feasible domain")
    neg("feasible bound disagrees with calculations", wrong_bound, "disagrees with calculations")
    neg("predicted response disagrees with calculations", wrong_pred, "disagrees with calculations")
    neg("declared response metric missing", drop_metric, "missing declared metric")
    neg("search point outside domain", bad_search_point, "outside the feasible domain")
    neg("search total cost inconsistent", bad_search_cost, "total_cost")
    neg("blocker dropped from ranking", drop_blocker, "blockers dropped")
    neg("ranks not 1..n", bad_rank, "ranks must be")
    neg("permission scenario missing", drop_exception, "permission")
    neg("risk without fallback", risk_no_fallback, "fallback missing")
    neg("unresolvable source_ref", bad_ref, "source_ref does not resolve")
    neg("missing_info dropped", drop_missing, "missing_info")
    neg("calculation issue code dropped", drop_finding, "not addressed")
    neg("ranking cost disagrees", fake_ranking_cost, "cost")

    # ---------------- branch: constraint conflict
    conflict_case = copy.deepcopy(case)
    conflict_case["case_id"] = "SELF-OPT-CONFLICT"
    conflict_case["material_limits"] = [{"parameter": "temperature_C", "max": 15, "kind": "material_heat_limit", "source_ref": "case.json#material_limits[0]"}]
    cw = root / "conflict"
    cin = cw / "input"
    (cin / "materials").mkdir(parents=True, exist_ok=True)
    write_json(cin / "case.json", conflict_case)
    (cin / "materials" / "protocol.txt").write_text("conflict case\n", encoding="utf-8")
    (cin / "task.md").write_text("# conflict\n", encoding="utf-8")
    run_script("discover_input.py", "--input", str(cin), "--work", str(cw))
    run_script("extract_docs.py", "--input", str(cin), "--work", str(cw))
    run_script("seed_analysis.py", "--work", str(cw))
    run_script("calc_param.py", "--work", str(cw))
    ccalc = read_json(cw / "calculations.json")
    check(ccalc["feasible_domain"]["status"] == "conflict" and "temperature_C" in ccalc["feasible_domain"]["conflicts"], "conflict: domain conflict detected")
    check(ccalc["recommended"]["plan_id"] is None and ccalc["recommended"]["status"] == "no_feasible_plan", "conflict: no recommendation")
    check(ccalc["search"]["status"] == "blocked_by_conflict" and ccalc["search"]["initial_points"] == [], "conflict: search blocked")
    p = run_script("validate_review.py", "--work", str(cw), expect_ok=False)
    check(p.returncode == 0, "conflict: draft review validates", p.stdout[-500:])

    # ---------------- branch: no feasible plan due to budget (unfunded search)
    tight = copy.deepcopy(case)
    tight["case_id"] = "SELF-OPT-TIGHT"
    tight["budget"] = {"limit": 100, "currency": "CNY", "source_ref": "case.json#budget"}
    tw = root / "tight"
    tin = tw / "input"
    (tin / "materials").mkdir(parents=True, exist_ok=True)
    write_json(tin / "case.json", tight)
    (tin / "materials" / "protocol.txt").write_text("tight budget case\n", encoding="utf-8")
    (tin / "task.md").write_text("# tight\n", encoding="utf-8")
    run_script("discover_input.py", "--input", str(tin), "--work", str(tw))
    run_script("extract_docs.py", "--input", str(tin), "--work", str(tw))
    run_script("seed_analysis.py", "--work", str(tw))
    run_script("calc_param.py", "--work", str(tw))
    tcalc = read_json(tw / "calculations.json")
    check(tcalc["recommended"]["plan_id"] is None, "tight: no feasible plan")
    check(tcalc["search"]["status"] == "unfunded" and tcalc["search"]["initial_points"] == [], "tight: search unfunded", tcalc["search"].get("status"))
    p = run_script("validate_review.py", "--work", str(tw), expect_ok=False)
    check(p.returncode == 0, "tight: draft review validates", p.stdout[-500:])

    # ---------------- unit: kNN prediction when no response_model
    analysis = read_json(work / "analysis.draft.json")
    a2 = copy.deepcopy(analysis)
    a2["response_model"] = None
    dom_by = {d["parameter"]: d for d in calc_param.resolve_domains(a2)}
    res = calc_param.predict_responses(a2, {"temperature_C": 28, "catalyst_mg": 1.5, "time_min": 30}, dom_by, ["yield_pct"])
    check(res["method"].startswith("historical kNN") and res["predictions"].get("yield_pct") is not None, "knn: historical nearest-neighbour prediction", res)
    check("spread" in res["uncertainty"].get("yield_pct", ""), "knn: uncertainty from neighbour spread", res["uncertainty"])

    # ---------------- unit: cross-domain conflict -> no feasible
    a3 = copy.deepcopy(analysis)
    a3["contracts"]["domains"].append({"parameter": "temperature_C", "min": 32, "max": 35, "source_ref": "case.json#parameter_domains[0]"})
    c3 = calc_param.compute(a3)
    check(c3["feasible_domain"]["status"] == "conflict", "unit: domain conflict detected")

    # ---------------- unit: missing prices -> cost unverified condition, not invented
    a4 = copy.deepcopy(analysis)
    for p in a4["plans"]:
        for it in p["line_items"]:
            it["unit_price"] = None
        p.pop("stated_total_cost", None)
    c4 = calc_param.compute(a4)
    check(c4["plans"][0]["cost"]["total"] is None, "unit: missing price -> cost None (not invented)")
    check(any(c["code"] == "cost_unverified" for c in c4["plans"][0]["conditions"]), "unit: missing price -> condition")

    print(f"\nRESULT: {'PASS' if failed == 0 else 'FAIL'} ({passed}/{passed + failed} checks)")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
