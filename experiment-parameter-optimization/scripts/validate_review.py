#!/usr/bin/env python3
"""Hard gates for the parameter-optimisation review (param_review.json).

Checks (errors block assembly):
  * case_id matches; recommended plan equals the recomputed best feasible/conditional plan
    (or null when none is feasible)
  * key parameters cover the selected plan, lie inside the recomputed feasible domain, and
    match the recomputed bounds/allowed values; constraint sources resolve
  * declared response metrics are all covered, with unit/direction/measurement/prediction
    method; predicted values agree with calculations; targets agree with the input
  * search strategy: initial/round points lie in the feasible domain, budget/points/cost/time
    arithmetic is consistent and within the budget/time limits; stopping criteria + fallback
  * candidate ranking: all plans, ranks 1..n, verdicts/costs/durations agree with calculations,
    blockers not dropped, recommended plan is rank 1 and feasible/conditional
  * design (hypothesis, variables, controls, steps, readout, resources) present
  * risks: trigger/mitigation/fallback/escalation; high-severity input risks preserved
  * exception scenarios: no feasible solution, constraint conflict, missing data, device
    error, contradictory metrics, permission — all covered
  * confirmations, findings (with resolvable evidence), missing_info (all calculation gaps),
    assumptions, limitations
  * every `case.json#...` source_ref resolves in the actual case JSON; `file#bNNNN` resolves
    to an extracted material block; no fabricated source references

Usage: python3 validate_review.py --work /app/work [--review work/param_review.json]
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditlib import read_json, write_json  # noqa: E402

EPS = 1e-4
SCENARIO_ALIASES = [
    ("no_feasible_solution", r"no[_\s-]?feasible[_\s-]?solution|无可行解|没有可行|no feasible plan|no feasible candidate"),
    ("constraint_conflict", r"constraint[_\s-]?conflict|约束冲突|conflict"),
    ("missing_data", r"missing[_\s-]?data|数据缺失|missing info|missing value"),
    ("device_error", r"device[_\s-]?error|设备报错|equipment fail|device fail"),
    ("contradictory_metrics", r"contradict|指标.*矛盾|metric.*conflict|opposite direction"),
    ("permission_denied", r"permission|权限|authori[sz]ation|access denied"),
]


def num(x):
    if isinstance(x, bool):
        return None
    if isinstance(x, (int, float)):
        return float(x)
    if isinstance(x, str):
        m = re.search(r"-?\d+(?:\.\d+)?", x.replace(",", ""))
        if m:
            return float(m.group(0))
    return None


def close(a, b, eps=EPS):
    if a is None and b is None:
        return True
    if a is None or b is None:
        return False
    try:
        return abs(float(a) - float(b)) <= eps * max(1.0, abs(float(a)), abs(float(b)))
    except (TypeError, ValueError):
        return False


def case_ref_resolve(ref: str, case_obj: dict) -> bool:
    """Resolve case.json#a.b[0].c style references."""
    r = str(ref)
    if not r.startswith("case.json"):
        return False
    path = r[len("case.json"):].lstrip("#").lstrip(".")
    if not path:
        return True
    cur = case_obj
    for tok in re.findall(r"[^.\[\]]+|\[\d+\]", path):
        if tok.startswith("["):
            idx = int(tok[1:-1])
            if not isinstance(cur, list) or idx >= len(cur):
                return False
            cur = cur[idx]
        else:
            if isinstance(cur, dict) and tok in cur:
                cur = cur[tok]
            else:
                return False
    return True


def source_ref_ok(ref, case_obj, manifest, block_ids, base_dir):
    if ref is None or str(ref).strip() == "":
        return True
    r = str(ref).strip()
    if r.startswith("case.json"):
        return case_ref_resolve(r, case_obj)
    if re.match(r"^[a-zA-Z]+://", r):
        return True
    if "#b" in r:
        f, b = r.split("#b", 1)
        return ("b" + b) in block_ids
    if r.startswith(("calculations", "work/", "param_review", "analysis")):
        return True
    if r in (manifest.get("all_files") or []):
        return True
    p = Path(base_dir) / r
    return p.exists()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--review", default="")
    args = ap.parse_args(argv)
    work = Path(args.work)
    manifest = read_json(work / "input_manifest.json", {}) or {}
    calc = read_json(work / "calculations.json")
    analysis_path = work / "analysis.json" if (work / "analysis.json").exists() else work / "analysis.draft.json"
    analysis = read_json(analysis_path)
    if not calc or not analysis:
        print("missing calculations.json / analysis; run calc_param.py first")
        return 2
    rpath = Path(args.review) if args.review else (
        work / "param_review.json" if (work / "param_review.json").exists() else work / "param_review.draft.json"
    )
    review = read_json(rpath)
    if not review:
        print(f"review not found: {rpath}")
        return 2
    case_path = manifest.get("case_json")
    case_obj = read_json(case_path, {}) if case_path else {}
    materials = read_json(work / "materials.json", {}) or {}
    block_ids = {b.get("id") for b in materials.get("blocks", [])}
    base_dir = manifest.get("input_dir") or "/input"

    errors, warnings = [], []
    counts = {}

    def err(msg):
        errors.append(msg)

    def warn(msg):
        warnings.append(msg)

    def refs_from(obj, out):
        if isinstance(obj, dict):
            for k, v in obj.items():
                if k in ("source_ref", "rule_source_ref", "constraint_sources", "sources") or k.endswith("_ref"):
                    for x in (v if isinstance(v, list) else [v]):
                        if isinstance(x, str) and x.strip():
                            out.append(x)
                else:
                    refs_from(v, out)
        elif isinstance(obj, list):
            for x in obj:
                refs_from(x, out)

    # ---------------- basic
    if review.get("case_id") != calc.get("case_id"):
        err(f"case_id mismatch: review={review.get('case_id')!r} calculations={calc.get('case_id')!r}")

    domains = {d["parameter"]: d for d in calc.get("feasible_domain", {}).get("parameters", [])}
    calc_plans = {p["plan_id"]: p for p in calc.get("plans", [])}
    calc_rec = calc.get("recommended", {}) or {}
    review_rec = review.get("recommended_plan_id")
    rec_calc = calc_rec.get("plan_id")
    if rec_calc:
        if review_rec != rec_calc:
            err(f"recommended_plan_id={review_rec!r} contradicts calculations (expected {rec_calc!r})")
        elif review.get("recommended_version") != calc_rec.get("version"):
            err(f"recommended_version={review.get('recommended_version')!r} contradicts calculations ({calc_rec.get('version')!r})")
    else:
        if review_rec not in (None, "", "null"):
            err(f"no feasible plan exists in calculations, but review recommends {review_rec!r}")
    if len(str(review.get("why_recommended") or "")) < 10:
        err("why_recommended missing or too short")
    if rec_calc and review_rec == rec_calc:
        sel_calc = calc_plans.get(rec_calc)
        if sel_calc and review.get("recommendation_status") not in (None, "recommend"):
            warn(f"recommendation_status={review.get('recommendation_status')!r} while a plan is recommended")

    # ---------------- key parameters
    key_params = review.get("key_parameters") or []
    counts["key_parameters"] = len(key_params)
    if not key_params:
        err("key_parameters is empty (must identify the key parameters, recommended values and feasible intervals)")
    seen_kp = set()
    for kp in key_params:
        name = kp.get("name") or kp.get("parameter")
        if not name:
            err("key_parameters entry without name")
            continue
        if name in seen_kp:
            err(f"duplicate key parameter {name}")
        seen_kp.add(name)
        dom = domains.get(name)
        if dom is None:
            if domains:
                err(f"key parameter {name} has no domain in calculations")
            else:
                warn(f"key parameter {name}: no domains exist in calculations")
            continue
        if kp.get("recommended_value") is not None and dom.get("status") == "ok":
            v = kp.get("recommended_value")
            n = num(v)
            ok = True
            if dom.get("allowed_values") is not None:
                ok = any((n is not None and num(a) is not None and abs(n - num(a)) < 1e-6) or str(v) == str(a) for a in dom["allowed_values"])
            else:
                if dom.get("feasible_min") is not None and n is not None and n < dom["feasible_min"] - 1e-6:
                    ok = False
                if dom.get("feasible_max") is not None and n is not None and n > dom["feasible_max"] + 1e-6:
                    ok = False
            if not ok:
                err(f"key parameter {name}: recommended_value {v!r} is outside the feasible domain")
        for fld, dfld in (("feasible_min", "feasible_min"), ("feasible_max", "feasible_max")):
            if fld in kp and not close(kp.get(fld), dom.get(dfld)):
                err(f"key parameter {name}: {fld}={kp.get(fld)!r} disagrees with calculations ({dom.get(dfld)!r})")
        if kp.get("allowed_values") is not None and dom.get("allowed_values") is not None:
            if sorted(map(str, kp["allowed_values"])) != sorted(map(str, dom["allowed_values"])):
                err(f"key parameter {name}: allowed_values disagree with calculations")
        if dom.get("status") == "ok":
            if not (kp.get("constraint_sources") or dom.get("constraint_sources")):
                warn(f"key parameter {name}: no constraint source recorded")
    if review_rec and review_rec in calc_plans:
        plan_params = set((calc_plans[review_rec].get("parameters") or {}).keys())
        missing_kp = sorted(plan_params - seen_kp)
        if missing_kp:
            err(f"key_parameters does not cover selected plan parameter(s): {missing_kp}")

    # ---------------- response metrics
    declared = {m["name"]: m for m in (analysis.get("contracts", {}).get("response_metrics") or [])}
    rmetrics = review.get("response_metrics") or []
    counts["response_metrics"] = len(rmetrics)
    seen_m = set()
    sel_preds = (calc_plans.get(review_rec) or {}).get("response_predictions", {}) if review_rec else {}
    for rm in rmetrics:
        name = rm.get("name")
        if not name:
            err("response_metrics entry without name")
            continue
        if name in seen_m:
            err(f"duplicate response metric {name}")
        seen_m.add(name)
        if not str(rm.get("direction") or "").strip():
            err(f"response metric {name}: direction missing (max/min/not_defined)")
        elif str(rm.get("direction")).lower() not in ("max", "min", "not_defined", "none", ""):
            warn(f"response metric {name}: unusual direction {rm.get('direction')!r}")
        if len(str(rm.get("measurement") or "")) < 4:
            err(f"response metric {name}: measurement method missing")
        if len(str(rm.get("how_predicted") or "")) < 4:
            err(f"response metric {name}: how_predicted missing")
        if name in declared:
            dm = declared[name]
            if not close(rm.get("target"), dm.get("target")):
                err(f"response metric {name}: target {rm.get('target')!r} disagrees with input ({dm.get('target')!r})")
            if (dm.get("direction") or "") and str(rm.get("direction") or "").lower() != dm.get("direction") and str(rm.get("direction")).lower() != "not_defined":
                if not (rm.get("direction") in (None, "") and not dm.get("direction")):
                    warn(f"response metric {name}: direction {rm.get('direction')!r} differs from input {dm.get('direction')!r}")
        if name in sel_preds and sel_preds[name] is not None:
            if rm.get("predicted") is not None and not close(rm.get("predicted"), sel_preds[name]):
                err(f"response metric {name}: predicted {rm.get('predicted')!r} disagrees with calculations ({sel_preds[name]!r})")
        elif rm.get("predicted") is not None and review_rec:
            err(f"response metric {name}: predicted {rm.get('predicted')!r} has no basis in calculations")
    missing_metrics = sorted(set(declared) - seen_m)
    if missing_metrics:
        err(f"response_metrics missing declared metric(s): {missing_metrics}")

    # ---------------- search strategy
    ss = review.get("search_strategy") or {}
    calc_search = calc.get("search") or {}
    search_blocked = calc_search.get("status") in ("blocked_by_conflict", "no_feasible_point", "unfunded")
    if not str(ss.get("method") or "").strip():
        err("search_strategy.method missing")
    if len(str(ss.get("rationale") or "")) < 10:
        err("search_strategy.rationale missing or too short")
    init_pts = ss.get("initial_points") or []
    if not search_blocked and not init_pts:
        err("search_strategy.initial_points is empty")
    if search_blocked and init_pts:
        warn("search is blocked by a conflict/no-feasible-point, yet initial_points are listed")
    for i, pt in enumerate(init_pts):
        params = pt.get("parameters")
        if not isinstance(params, dict) or not params:
            err(f"search initial point {pt.get('point_id', i)} has no parameters")
            continue
        for pname, pv in params.items():
            dom = domains.get(pname)
            if dom is None:
                err(f"search initial point {pt.get('point_id', i)}: parameter {pname} has no domain")
                continue
            if dom.get("status") == "ok":
                n = num(pv)
                ok = True
                if dom.get("allowed_values") is not None:
                    ok = any((n is not None and num(a) is not None and abs(n - num(a)) < 1e-6) or str(pv) == str(a) for a in dom["allowed_values"])
                else:
                    if dom.get("feasible_min") is not None and n is not None and n < dom["feasible_min"] - 1e-6:
                        ok = False
                    if dom.get("feasible_max") is not None and n is not None and n > dom["feasible_max"] + 1e-6:
                        ok = False
                if not ok:
                    err(f"search initial point {pt.get('point_id', i)}: {pname}={pv!r} outside the feasible domain")
    if not str(ss.get("adaptation") or "").strip() or len(str(ss.get("adaptation"))) < 8:
        err("search_strategy.adaptation missing (how later rounds use previous results)")
    stopping = ss.get("stopping_criteria") or []
    if len([s for s in stopping if str(s).strip()]) < 2:
        err("search_strategy.stopping_criteria needs at least 2 explicit criteria")
    if len(str(ss.get("fallback") or "")) < 6:
        err("search_strategy.fallback missing")
    rounds = ss.get("rounds") or []
    budget = ss.get("budget") or {}
    # arithmetic consistency
    planned = len(init_pts) + sum(int(num(r.get("points_in_round")) or 0) for r in rounds if isinstance(r, dict))
    if not search_blocked:
        if planned < 1:
            err("search strategy plans zero points")
        max_points = budget.get("max_points")
        if max_points is not None and planned > float(max_points) + 1e-6:
            err(f"search plans {planned} points > max_points {max_points}")
        cpp = budget.get("cost_per_point")
        if cpp is not None and budget.get("total_cost") is not None:
            if not close(budget.get("total_cost"), planned * float(cpp)):
                err(f"search total_cost {budget.get('total_cost')!r} != planned points ({planned}) * cost_per_point ({cpp})")
            lim = budget.get("cost_limit")
            if lim is not None and float(budget["total_cost"]) > float(lim) + 1e-6:
                err(f"search total_cost {budget.get('total_cost')} exceeds budget limit {lim}")
        lim = budget.get("cost_limit")
        if lim is None:
            lim = (calc.get("contracts", {}).get("budget_limit"))
        tpp = budget.get("time_per_point_days")
        if tpp is not None and budget.get("total_time_days") is not None:
            if not close(budget.get("total_time_days"), planned * float(tpp)):
                err("search total_time_days != planned points * time_per_point_days")
            tlim = budget.get("time_limit")
            if tlim is not None and float(budget["total_time_days"]) > float(tlim) + 1e-6:
                err("search total_time_days exceeds the time limit")
        if ss.get("method") in ("not_started", "blocked") and init_pts:
            err("search method is not_started/blocked but initial points are listed")

    # ---------------- candidate ranking
    ranking = review.get("candidate_ranking") or []
    counts["ranking"] = len(ranking)
    if not ranking:
        err("candidate_ranking is empty (must rank all candidate plan versions)")
    seen_r = set()
    for r in ranking:
        pid = r.get("plan_id")
        if pid not in calc_plans:
            err(f"candidate_ranking: unknown plan_id {pid!r}")
            continue
        if pid in seen_r:
            err(f"candidate_ranking: duplicate plan_id {pid}")
        seen_r.add(pid)
        cp = calc_plans[pid]
        if r.get("verdict") != cp.get("verdict"):
            err(f"candidate_ranking {pid}: verdict {r.get('verdict')!r} disagrees with calculations ({cp.get('verdict')!r})")
        if r.get("cost") is not None and cp.get("cost", {}).get("total") is not None:
            if not close(r.get("cost"), cp["cost"]["total"]):
                err(f"candidate_ranking {pid}: cost {r.get('cost')!r} disagrees with calculations ({cp['cost']['total']!r})")
        if r.get("duration_days") is not None and cp.get("total_duration_days") is not None:
            if not close(r.get("duration_days"), cp.get("total_duration_days")):
                err(f"candidate_ranking {pid}: duration_days disagrees with calculations")
        calc_blockers = {b.get("code") for b in cp.get("blockers", [])}
        rev_blockers = set(r.get("blockers") or [])
        missing_b = calc_blockers - rev_blockers
        if missing_b:
            err(f"candidate_ranking {pid}: blockers dropped vs calculations: {sorted(missing_b)}")
        if not str(r.get("why") or "").strip():
            warn(f"candidate_ranking {pid}: why is empty")
    missing_plans = sorted(set(calc_plans) - seen_r)
    if missing_plans:
        err(f"candidate_ranking missing plan(s): {missing_plans}")
    ranks = sorted(r.get("rank") for r in ranking if isinstance(r.get("rank"), int))
    if ranks != list(range(1, len(ranking) + 1)):
        err(f"candidate_ranking ranks must be 1..{len(ranking)} unique, got {ranks}")
    if review_rec:
        rr = next((r for r in ranking if r.get("plan_id") == review_rec), None)
        if not rr:
            err("recommended plan is not in candidate_ranking")
        else:
            if rr.get("rank") != 1:
                err(f"recommended plan {review_rec} must be rank 1, got {rr.get('rank')}")
            if rr.get("verdict") not in ("feasible", "conditionally_feasible"):
                err(f"recommended plan {review_rec} has verdict {rr.get('verdict')!r}; only feasible/conditionally_feasible plans may be recommended")

    # ---------------- cost/time tradeoff
    ctt = review.get("cost_time_tradeoff") or {}
    if len(str(ctt.get("summary") or "")) < 10:
        err("cost_time_tradeoff.summary missing or too short")
    if not (ctt.get("rules") or []):
        err("cost_time_tradeoff.rules is empty")
    if not str(ctt.get("chosen_tradeoff") or "").strip():
        err("cost_time_tradeoff.chosen_tradeoff missing")

    # ---------------- design
    design = review.get("design") or {}
    for fld in ("objective", "hypothesis"):
        if not str(design.get(fld) or "").strip():
            err(f"design.{fld} missing")
    if not design.get("variables"):
        err("design.variables missing")
    if not design.get("control_groups"):
        err("design.control_groups missing (state the control or explicitly note that none is specified)")
    if not design.get("steps"):
        err("design.steps missing")
    if not design.get("readout_criteria"):
        err("design.readout_criteria missing")
    if design.get("resources") is None:
        err("design.resources missing")

    # ---------------- risks
    risks = review.get("risks") or []
    counts["risks"] = len(risks)
    if not risks:
        err("risks is empty")
    for r in risks:
        for fld in ("risk", "severity", "trigger", "mitigation", "fallback", "escalation"):
            if not str(r.get(fld) or "").strip():
                err(f"risk {r.get('id', '?')}: {fld} missing")
    # high-severity input risks must be preserved by text
    high_input = []
    for plan in analysis.get("plans", []):
        for r in plan.get("risks") or []:
            if str(r.get("severity") or "").lower() in ("high", "critical", "高", "严重"):
                high_input.append(r.get("risk", ""))
    blob = " ".join(str(r.get("risk", "")) for r in risks)
    for h in high_input:
        if h and h not in blob:
            err(f"high-severity input risk not represented in review.risks: {h[:80]!r}")

    # ---------------- exception handling
    ex = review.get("exception_handling") or []
    counts["exception_scenarios"] = len(ex)
    ex_blob = " ".join(str(e.get("scenario", "")) + " " + str(e.get("condition", "")) for e in ex).lower()
    for key, pat in SCENARIO_ALIASES:
        if not re.search(pat, ex_blob, re.I):
            err(f"exception_handling does not cover required scenario: {key}")
    for e in ex:
        if not str(e.get("action") or "").strip():
            err(f"exception scenario {e.get('scenario', '?')}: action missing")
        if not str(e.get("stop_or_continue") or "").strip():
            warn(f"exception scenario {e.get('scenario', '?')}: stop_or_continue missing")

    # ---------------- confirmations
    confs = review.get("confirmations") or []
    counts["confirmations"] = len(confs)
    if not confs:
        err("confirmations is empty (safety, ethics, equipment availability and expert confirmations must be listed)")
    for c in confs:
        for fld in ("item", "who", "status", "action"):
            if not str(c.get(fld) or "").strip():
                err(f"confirmation {c.get('id', '?')}: {fld} missing")

    # ---------------- findings
    findings = review.get("findings") or []
    counts["findings"] = len(findings)
    if not findings:
        err("findings is empty")
    fids = set()
    for f in findings:
        fid = f.get("id")
        if not fid:
            err("finding without id")
        elif fid in fids:
            err(f"duplicate finding id {fid}")
        fids.add(fid)
        for fld in ("type", "target", "statement", "suggestion"):
            if not str(f.get(fld) or "").strip():
                err(f"finding {fid}: {fld} missing")
        ev = f.get("evidence") or []
        if not ev:
            err(f"finding {fid}: evidence missing")
        for e in ev:
            if not isinstance(e, dict):
                continue
            sr = e.get("source_ref")
            if not sr:
                err(f"finding {fid}: evidence source_ref missing")
            elif not source_ref_ok(sr, case_obj, manifest, block_ids, base_dir):
                err(f"finding {fid}: source_ref does not resolve: {sr!r}")
        # optional calculation cross-check
        cal = f.get("calculation")
        if isinstance(cal, dict) and cal.get("key") and cal.get("value") is not None:
            pid = f.get("target")
            key = str(cal["key"]).lower()
            cp = calc_plans.get(pid)
            expected = None
            if cp:
                if key in ("cost", "total_cost"):
                    expected = cp["cost"]["total"]
                elif key in ("duration", "time", "total_duration_days"):
                    expected = cp["total_duration_days"]
                elif key == "budget":
                    expected = (calc["contracts"].get("budget_limit"))
                else:
                    expected = None
            if expected is not None and not close(cal.get("value"), expected):
                err(f"finding {fid}: calculation.value={cal.get('value')!r} disagrees with calculations ({expected!r})")

    # all calculation blocker/condition codes must be addressed
    all_codes = set()
    for p in calc.get("plans", []):
        for b in p.get("blockers", []):
            all_codes.add(b.get("code"))
        for c in p.get("conditions", []):
            all_codes.add(c.get("code"))
    blob_f = " ".join(
        " ".join([str(f.get("code", "")), str(f.get("statement", "")), str(f.get("type", ""))])
        for f in findings
    ) + " " + " ".join(str(x) for x in review.get("missing_info", []))
    for code in sorted(c for c in all_codes if c):
        if code not in blob_f:
            err(f"calculation issue code not addressed in findings/missing_info: {code}")

    # ---------------- missing info / assumptions / limitations
    for m in calc.get("missing_info", []):
        if not any(str(m) in str(x) or str(x) in str(m) for x in review.get("missing_info", [])):
            err(f"calculation missing_info not carried into review.missing_info: {m!r}")
    if not (review.get("missing_info") is not None):
        err("missing_info missing")
    if not review.get("assumptions"):
        err("assumptions is empty (state at least the calculation assumptions)")
    if not review.get("limitations"):
        err("limitations is empty")

    # ---------------- source refs resolvable (whole review)
    refs = []
    refs_from(review, refs)
    bad = []
    for r in refs:
        if not source_ref_ok(r, case_obj, manifest, block_ids, base_dir):
            bad.append(r)
    if bad:
        err(f"unresolvable source_ref(s): {sorted(set(bad))[:10]}")

    # ---------------- domain conflicts
    if calc.get("feasible_domain", {}).get("conflicts"):
        if review_rec not in (None, "", "null"):
            err("domain conflict exists but a plan is recommended as if feasible")
        if not any("conflict" in str(f.get("code", "")).lower() or "冲突" in str(f.get("statement", "")) for f in findings):
            err("domain conflict exists but no finding mentions it")

    result = {
        "ok": not errors,
        "case_id": calc.get("case_id"),
        "review_path": str(rpath),
        "counts": counts,
        "errors": errors,
        "warnings": warnings,
    }
    write_json(work / "validation.json", result)
    print(f"validate: {'PASS' if result['ok'] else 'FAIL'}  {json.dumps(counts, ensure_ascii=False)}")
    for e in errors:
        print("  ERROR:", e)
    for w in warnings[:20]:
        print("  warn :", w)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
