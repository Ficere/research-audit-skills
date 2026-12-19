#!/usr/bin/env python3
"""Gate design_input.json + design_review.json against calculations.json.

Covers: candidate verdicts vs recomputation, recommendation must be feasible/conditionally
feasible, hypothesis/variables/controls, steps/decision criteria, risks with fallback,
confirmations for conditions/ethics/equipment/safety, required validation (incl. custom),
resolvable source refs, and honest missing/limitations.

Exit 0 only on RESULT: PASS.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import norm_text, read_json, verify_ref, write_json  # noqa: E402

CONTROL_ROLES = {"negative", "vehicle", "untreated", "baseline", "sham", "positive", "reference", "blinded", "control"}
NEG_ROLES = {"negative", "vehicle", "untreated", "baseline", "sham", "control"}
CONF_STATUS = {"needed", "pending", "obtained", "not_applicable"}
VERDICTS = {"feasible", "conditionally_feasible", "infeasible"}
SEVERITY = {"high", "medium", "low"}

CONDITION_KEYWORDS = {
    "C_ETHICS": ["ethic", "irb", "iacuc", "伦理", "审批", "备案"],
    "C_EQUIPMENT_EXTERNAL": ["equipment", "设备", "预约", "booking", "外协", "采购"],
    "C_EQUIPMENT_UNKNOWN": ["equipment", "设备", "预约", "booking", "可用性"],
    "C_BUDGET_UNKNOWN": ["budget", "预算", "额度"],
    "C_DEADLINE_UNKNOWN": ["deadline", "timeline", "工期", "排期", "截止", "schedule"],
    "C_TIMELINE_UNKNOWN": ["timeline", "工期", "排期", "schedule", "步骤"],
    "C_SAMPLES_UNKNOWN": ["sample", "样本"],
    "C_PARAM_MISSING": ["parameter", "参数"],
    "C_COST_INCOMPLETE": ["price", "报价", "cost", "采购", "purchase", "单价"],
    "C_COST_UNKNOWN": ["cost", "budget", "费用", "预算"],
    "C_CONTROLS": ["control", "对照"],
    "C_EQUIPMENT_UNKNOWN": ["equipment", "设备", "预约", "booking"],
    "C_MISSING_INFO": ["missing", "确认", "confirm", "缺失"],
    "C_RISK": ["risk", "风险"],
    "C_POWER_LOW": ["power", "样本量", "功效"],
    "C_ETHICS_PENDING": ["ethic", "irb", "伦理", "审批"],
}


def _err(errors, code, msg, where=""):
    errors.append({"code": code, "msg": msg, "where": where})


def _num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).replace(",", "").replace("%", ""))
    except Exception:
        return None


def collect_refs(obj, prefix="", out=None, ignore_underscore=True):
    """Collect every source_ref / evidence_ref(s) value with its json path."""
    if out is None:
        out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            key = str(k)
            if ignore_underscore and key.startswith("_"):
                continue
            path = f"{prefix}.{key}" if prefix else key
            if key in ("source_ref", "evidence_ref"):
                if isinstance(v, str) and v.strip():
                    out.append((path, v.strip()))
            elif key in ("evidence_refs",):
                if isinstance(v, list):
                    for i, x in enumerate(v):
                        if isinstance(x, str) and x.strip():
                            out.append((f"{path}[{i}]", x.strip()))
                elif isinstance(v, str) and v.strip():
                    out.append((path, v.strip()))
            else:
                collect_refs(v, path, out, ignore_underscore)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            collect_refs(v, f"{prefix}[{i}]", out, ignore_underscore)
    return out


def run_validation(work):
    work = Path(work)
    errors, warnings = [], []
    manifest = read_json(work / "input_manifest.json", {}) or {}
    di = read_json(work / "design_input.json", None)
    review = read_json(work / "design_review.json", None)
    calcs = read_json(work / "calculations.json", None)
    blocks = read_json(work / "blocks.json", []) or []
    if not blocks:
        _err(errors, "E_NO_MATERIALS", "blocks.json missing/empty; run extract_docs.py first")
    if di is None:
        _err(errors, "E_INPUT_MISSING", "design_input.json not found; copy draft_design_input.json and normalise it")
    if review is None:
        _err(errors, "E_REVIEW_MISSING", "design_review.json not found; write it per reference/design_review_schema.md")
    if calcs is None:
        _err(errors, "E_CALC_MISSING", "calculations.json not found; run design_calc.py after design_input.json")
    if di is None or review is None or calcs is None:
        return {"ok": False, "errors": errors, "warnings": warnings}
    if not isinstance(di, dict) or not isinstance(review, dict) or not isinstance(calcs, dict):
        _err(errors, "E_STRUCTURE", "design_input/design_review/calculations must be JSON objects")
        return {"ok": False, "errors": errors, "warnings": warnings}

    case_obj = read_json(manifest.get("case_path"), None) if manifest.get("case_path") else None

    def ref_ok(ref, where, code="E_REF"):
        ok, detail = verify_ref(ref, work, case_obj)
        if not ok:
            _err(errors, code, f"unresolved source ref {ref!r}: {detail}", where)
        return ok

    cid = manifest.get("case_id")
    for name, doc in (("design_input.json", di), ("design_review.json", review)):
        if cid and str(doc.get("case_id")) != str(cid):
            _err(errors, "E_CASE_ID", f"{name}: case_id={doc.get('case_id')!r} != manifest {cid!r}", name)

    # ---------- input structure
    cands = [c for c in (di.get("candidates") or []) if isinstance(c, dict)]
    cand_ids = []
    for i, c in enumerate(cands):
        pid = str(c.get("plan_id") or c.get("id") or c.get("version") or "")
        if not pid:
            _err(errors, "E_CANDIDATE_ID", f"candidates[{i}] missing plan_id", "design_input")
        cand_ids.append(pid)
    if len(cands) < 1:
        _err(errors, "E_CANDIDATES", "design_input.candidates[] needs at least one candidate plan", "design_input")
    if len(set(cand_ids)) != len(cand_ids):
        _err(errors, "E_CANDIDATE_DUP", f"duplicate candidate plan_ids: {cand_ids}", "design_input")
    if len(cands) < 3:
        warnings.append({"code": "W_CANDIDATES_FEW", "msg": f"only {len(cands)} candidate plan(s) modelled; the cases typically provide 3", "where": "design_input"})
    if not str(di.get("objective") or "").strip():
        _err(errors, "E_OBJECTIVE", "design_input.objective missing (quote the research goal)", "design_input")
    for k, rule in enumerate(di.get("required_validation") or []):
        if not isinstance(rule, dict):
            _err(errors, "E_RULE", f"required_validation[{k}] must be an object", "design_input")
            continue
        if not str(rule.get("rule_id") or rule.get("id") or "").strip():
            _err(errors, "E_RULE", f"required_validation[{k}] needs rule_id", "design_input")
        if not str(rule.get("kind") or rule.get("type") or "").strip():
            _err(errors, "E_RULE", f"required_validation[{k}] needs kind", "design_input")
    for k, d in enumerate(di.get("parameter_domains") or []):
        if isinstance(d, dict) and not str(d.get("parameter") or d.get("name") or "").strip():
            _err(errors, "E_DOMAIN", f"parameter_domains[{k}] needs parameter name", "design_input")

    # input refs
    for where, ref in collect_refs(di, "design_input"):
        ref_ok(ref, where, "E_INPUT_REF")

    # ---------- calc vs input consistency
    calc_plans = [p for p in (calcs.get("plans") or []) if isinstance(p, dict)]
    calc_by_id = {str(p.get("plan_id")): p for p in calc_plans}
    for pid in cand_ids:
        if pid not in calc_by_id:
            _err(errors, "E_CALC_STALE", f"candidate {pid} missing from calculations.json; rerun design_calc.py", "calculations")
    for pid in calc_by_id:
        if pid not in cand_ids:
            _err(errors, "E_CALC_STALE", f"calculations.json has plan {pid} not in design_input; rerun design_calc.py", "calculations")
    if di.get("contracts") and not isinstance(di.get("contracts"), dict):
        _err(errors, "E_CONTRACTS", "design_input.contracts must be an object", "design_input")
    # changed calculations: recompute and compare? if calcs older than design_input, warn
    try:
        if (work / "design_input.json").stat().st_mtime > (work / "calculations.json").stat().st_mtime + 1:
            warnings.append({"code": "W_CALC_STALE_MTIME", "msg": "design_input.json is newer than calculations.json; rerun design_calc.py", "where": "calculations"})
    except Exception:
        pass

    # ---------- review: objective / hypothesis
    if len(norm_text(review.get("objective") or "")) < 10:
        _err(errors, "E_OBJECTIVE", "design_review.objective missing/too short (restate the research goal)", "design_review")
    if len(norm_text(review.get("testable_question") or "")) < 10:
        _err(errors, "E_TESTABLE_Q", "design_review.testable_question missing/too short", "design_review")
    hyp = review.get("hypothesis")
    if not isinstance(hyp, dict):
        _err(errors, "E_HYPOTHESIS", "design_review.hypothesis object missing (statement/null/alternative/falsification)", "design_review")
    else:
        for k in ("statement", "null", "alternative", "falsification"):
            if len(norm_text(hyp.get(k) or "")) < 6:
                _err(errors, "E_HYPOTHESIS", f"hypothesis.{k} missing/too short", "design_review")

    # ---------- variables
    var = review.get("variables")
    if not isinstance(var, dict):
        _err(errors, "E_VARIABLES", "design_review.variables object missing (independent/dependent/controlled/randomization/blinding)", "design_review")
        var = {}
    ind = var.get("independent") or []
    dep = var.get("dependent") or []
    ctl = var.get("controlled") or []
    if not isinstance(ind, list) or not ind:
        _err(errors, "E_VARIABLES", "variables.independent[] empty (at least one factor with levels)", "design_review")
    else:
        for i, v in enumerate(ind):
            if not isinstance(v, dict) or not str(v.get("name") or "").strip():
                _err(errors, "E_VARIABLES", f"independent[{i}] needs name", "design_review")
                continue
            lv = v.get("levels")
            if not ((isinstance(lv, list) and len(lv) >= 2) or (_num(v.get("n_levels")) or 0) >= 2 or
                    (isinstance(lv, str) and len(lv.strip()) >= 2)):
                _err(errors, "E_VARIABLES", f"independent[{i}] ({v.get('name')}) needs >=2 levels (list, n_levels or description)", "design_review")
    if not isinstance(dep, list) or not dep:
        _err(errors, "E_VARIABLES", "variables.dependent[] empty", "design_review")
    else:
        for i, v in enumerate(dep):
            if not isinstance(v, dict) or not str(v.get("name") or "").strip() or not str(v.get("metric") or v.get("how_measured") or "").strip():
                _err(errors, "E_VARIABLES", f"dependent[{i}] needs name + metric/how_measured", "design_review")
    if not isinstance(ctl, list) or not ctl:
        _err(errors, "E_VARIABLES", "variables.controlled[] empty (what is held constant)", "design_review")
    for rk in ("randomization", "blinding"):
        if len(norm_text(var.get(rk) or "")) < 3:
            _err(errors, "E_VARIABLES", f"variables.{rk} missing (state the scheme; 'not applicable: <reason>' is allowed)", "design_review")

    # ---------- controls
    controls = review.get("controls") or []
    roles = []
    if not isinstance(controls, list) or len(controls) < 2:
        _err(errors, "E_CONTROLS", "controls[] needs >=2 control groups with distinct roles", "design_review")
        controls = controls if isinstance(controls, list) else []
    for i, c in enumerate(controls):
        if not isinstance(c, dict):
            _err(errors, "E_CONTROLS", f"controls[{i}] must be an object", "design_review")
            continue
        role = str(c.get("role") or "").lower()
        if role not in CONTROL_ROLES:
            _err(errors, "E_CONTROLS", f"controls[{i}] role {role!r} invalid (allowed: {sorted(CONTROL_ROLES)})", "design_review")
        roles.append(role)
        if not str(c.get("name") or "").strip() or len(norm_text(c.get("description") or "")) < 8:
            _err(errors, "E_CONTROLS", f"controls[{i}] needs name + description (>=8 chars)", "design_review")
    if controls:
        if len(set(roles)) < 2:
            _err(errors, "E_CONTROLS", "control roles must include at least two distinct kinds (e.g. negative/vehicle + positive/baseline)", "design_review")
        if not (set(roles) & NEG_ROLES):
            _err(errors, "E_CONTROLS", "no negative/vehicle/baseline/untreated control group", "design_review")
        if not (set(roles) & {"positive", "reference", "blinded"}):
            warnings.append({"code": "W_CONTROLS_POS", "msg": "no positive/reference control: justify in controls or caveats", "where": "design_review"})

    # ---------- verdicts
    pv = review.get("plan_verdicts") or []
    if not isinstance(pv, list) or not pv:
        _err(errors, "E_VERDICTS", "plan_verdicts[] missing (one per candidate)", "design_review")
        pv = []
    pv_by_id = {}
    for i, item in enumerate(pv):
        if not isinstance(item, dict):
            _err(errors, "E_VERDICTS", f"plan_verdicts[{i}] must be an object", "design_review")
            continue
        pid = str(item.get("plan_id") or "")
        pv_by_id[pid] = item
        if pid not in calc_by_id:
            _err(errors, "E_VERDICTS", f"plan_verdicts references unknown plan {pid!r}", "design_review")
            continue
        calc = calc_by_id[pid]
        verdict = item.get("verdict")
        if verdict not in VERDICTS:
            _err(errors, "E_VERDICT", f"{pid}: verdict must be one of {sorted(VERDICTS)}", "design_review")
            continue
        if verdict != calc.get("verdict"):
            override = str(item.get("override_reason") or "").strip()
            if len(override) < 10:
                _err(errors, "E_VERDICT_CONFLICT", f"{pid}: review verdict {verdict} != recomputed {calc.get('verdict')} "
                                                   f"(set override_reason + evidence_refs if you intentionally deviate)", "design_review")
            else:
                warning = {"code": "W_OVERRIDE", "msg": f"{pid}: verdict overridden ({calc.get('verdict')} -> {verdict}): {override[:120]}",
                           "where": "design_review"}
                warnings.append(warning)
                if not item.get("evidence_refs"):
                    _err(errors, "E_OVERRIDE_REFS", f"{pid}: override_reason requires evidence_refs", "design_review")
        if verdict == "infeasible":
            br = item.get("blocking_reasons") or []
            if not isinstance(br, list) or not br or all(len(str(x).strip()) < 6 for x in br):
                _err(errors, "E_BLOCKING_REASONS", f"{pid}: infeasible verdict needs blocking_reasons (what blocks it)", "design_review")
            calc_codes = {b.get("code") for b in calc.get("blockers") or []}
            blob = " ".join(str(x) for x in br).lower()
            for b in calc.get("blockers") or []:
                code = b.get("code") or ""
                if code.replace("B_", "").lower().split("_")[0] not in blob and code.lower() not in blob and \
                        not any(w in blob for w in str(b.get("msg", "")).lower().split()[:6]):
                    warnings.append({"code": "W_BLOCKER_MENTION", "msg": f"{pid}: recomputed blocker {code} ({b.get('msg')}) not clearly mentioned in blocking_reasons", "where": "design_review"})
        if verdict == "conditionally_feasible":
            conds = item.get("conditions") or []
            if not isinstance(conds, list) or not conds or all(len(str(x).strip()) < 5 for x in conds):
                _err(errors, "E_CONDITIONS", f"{pid}: conditionally_feasible verdict needs conditions (who/what must confirm)", "design_review")
    for pid in cand_ids:
        if pid and pid not in pv_by_id:
            _err(errors, "E_VERDICTS", f"missing plan_verdicts entry for candidate {pid}", "design_review")

    # ---------- recommendation
    rec_id = str(review.get("recommended_plan") or "")
    if rec_id not in calc_by_id:
        _err(errors, "E_RECOMMEND", f"recommended_plan {rec_id!r} is not a candidate plan id ({cand_ids})", "design_review")
        rec_calc = None
    else:
        rec_calc = calc_by_id[rec_id]
        if rec_calc.get("verdict") == "infeasible":
            _err(errors, "E_RECOMMEND_INFEASIBLE",
                 f"recommended plan {rec_id} is infeasible by recomputation: {[b.get('code') + ': ' + b.get('msg') for b in rec_calc.get('blockers') or []]}", "design_review")
        rv = pv_by_id.get(rec_id, {})
        if rv.get("verdict") not in ("feasible", "conditionally_feasible") and not rv.get("override_reason"):
            _err(errors, "E_RECOMMEND_VERDICT", f"recommended plan {rec_id}: plan_verdicts verdict must be feasible/conditionally_feasible", "design_review")
        if rec_calc.get("verdict") == "conditionally_feasible" and rec_calc.get("conditions"):
            # confirmations must cover every condition of the recommended plan
            conf_blob = " ".join(str(c.get(k) or "") for c in (review.get("confirmations") or []) if isinstance(c, dict)
                                 for k in ("item", "why", "who", "condition_code", "note")).lower()
            for cond in rec_calc.get("conditions") or []:
                code = cond.get("code") or ""
                kws = CONDITION_KEYWORDS.get(code) or [code.lower()]
                if not any(k.lower() in conf_blob for k in kws + [code.lower()]):
                    _err(errors, "E_CONFIRM_MISSING", f"recommended plan {rec_id}: condition {code} ({cond.get('msg')}) "
                                                     f"has no matching confirmations[] item (mention it in item/why or set condition_code)", "design_review")

    just = review.get("justification")
    if not isinstance(just, dict) or len(norm_text(just.get("why") or "")) < 20:
        _err(errors, "E_JUSTIFICATION", "justification.why missing/too short (why this plan vs the others)", "design_review")
    else:
        if not just.get("tradeoffs"):
            _err(errors, "E_JUSTIFICATION", "justification.tradeoffs[] required", "design_review")
        matrix = just.get("comparison_matrix") or []
        if not isinstance(matrix, list) or len(matrix) < 2:
            _err(errors, "E_MATRIX", "justification.comparison_matrix needs >=2 criteria rows comparing the candidate plans", "design_review")
        else:
            for i, row in enumerate(matrix):
                if not isinstance(row, dict) or not str(row.get("criterion") or "").strip():
                    _err(errors, "E_MATRIX", f"comparison_matrix[{i}] needs criterion", "design_review")
                    continue
                missing = [pid for pid in cand_ids if pid and pid not in row and str(row.get(pid, "")).strip() == ""]
                if len(cand_ids) >= 2 and len(missing) == len(cand_ids):
                    _err(errors, "E_MATRIX", f"comparison_matrix[{i}] has no values for candidate ids {cand_ids}", "design_review")

    # ---------- steps & decision criteria
    steps = review.get("steps") or []
    if not isinstance(steps, list) or len(steps) < 3:
        _err(errors, "E_STEPS", "steps[] needs >=3 executable steps for the recommended design", "design_review")
        steps = steps if isinstance(steps, list) else []
    for i, s in enumerate(steps):
        if not isinstance(s, dict) or not str(s.get("name") or s.get("step") or "").strip() or len(norm_text(s.get("action") or s.get("details") or "")) < 8:
            _err(errors, "E_STEPS", f"steps[{i}] needs name + action (>=8 chars)", "design_review")
    dc = review.get("decision_criteria") or []
    if not isinstance(dc, list) or not dc:
        _err(errors, "E_DECISION", "decision_criteria[] missing (metric + threshold + action)", "design_review")
        dc = []
    for i, c in enumerate(dc):
        if not isinstance(c, dict):
            _err(errors, "E_DECISION", f"decision_criteria[{i}] must be an object", "design_review")
            continue
        for k in ("metric", "threshold"):
            if not str(c.get(k) or "").strip():
                _err(errors, "E_DECISION", f"decision_criteria[{i}] needs {k}", "design_review")
        if not (str(c.get("action_if_met") or "").strip() or str(c.get("action") or "").strip()):
            _err(errors, "E_DECISION", f"decision_criteria[{i}] needs action_if_met/action", "design_review")
        if not str(c.get("action_if_not_met") or "").strip():
            _err(errors, "E_DECISION", f"decision_criteria[{i}] needs action_if_not_met", "design_review")

    # ---------- risks
    risks = review.get("risks") or []
    if not isinstance(risks, list) or len(risks) < 2:
        _err(errors, "E_RISKS", "risks[] needs >=2 entries (trigger/mitigation/fallback/escalation)", "design_review")
        risks = risks if isinstance(risks, list) else []
    rec_risks = 0
    for i, r in enumerate(risks):
        if not isinstance(r, dict):
            _err(errors, "E_RISKS", f"risks[{i}] must be an object", "design_review")
            continue
        rid = str(r.get("plan_id") or "")
        if rid and rid not in calc_by_id:
            _err(errors, "E_RISKS", f"risks[{i}] plan_id {rid!r} unknown", "design_review")
        if rid == rec_id:
            rec_risks += 1
        sev = str(r.get("severity") or "").lower()
        if sev not in SEVERITY:
            _err(errors, "E_RISKS", f"risks[{i}] severity must be high/medium/low", "design_review")
        for k in ("risk", "trigger", "mitigation", "fallback"):
            if len(norm_text(r.get(k) or "")) < 4:
                _err(errors, "E_RISKS", f"risks[{i}] needs {k}", "design_review")
        if sev == "high" and not str(r.get("escalation") or "").strip():
            warnings.append({"code": "W_RISK_ESCALATION", "msg": f"risks[{i}] high severity has no escalation path", "where": "design_review"})
        if sev == "high" and rid == rec_id and not str(r.get("fallback") or "").strip():
            _err(errors, "E_RISKS", f"risks[{i}] high severity risk for the recommended plan needs a fallback", "design_review")
    if rec_id and rec_risks == 0:
        _err(errors, "E_RISKS", f"no risk registered for the recommended plan {rec_id}", "design_review")

    # ---------- confirmations
    confs = review.get("confirmations") or []
    if not isinstance(confs, list) or not confs:
        _err(errors, "E_CONFIRMATIONS", "confirmations[] missing (ethics/safety/equipment/procurement/expert)", "design_review")
        confs = []
    for i, c in enumerate(confs):
        if not isinstance(c, dict):
            _err(errors, "E_CONFIRMATIONS", f"confirmations[{i}] must be an object", "design_review")
            continue
        for k in ("item", "why", "who"):
            if not str(c.get(k) or "").strip():
                _err(errors, "E_CONFIRMATIONS", f"confirmations[{i}] needs {k}", "design_review")
        if c.get("status") and c.get("status") not in CONF_STATUS:
            _err(errors, "E_CONFIRMATIONS", f"confirmations[{i}] status must be one of {sorted(CONF_STATUS)}", "design_review")
    conf_blob_all = " ".join(str(c.get(k) or "") for c in confs if isinstance(c, dict) for k in ("item", "why", "who", "condition_code", "note")).lower()
    # ethics required
    rec_ethics = (rec_calc or {}).get("checks", {}).get("ethics", {})
    if rec_ethics.get("required"):
        if not any(w in conf_blob_all for w in ("ethic", "irb", "iacuc", "伦理", "审批", "备案")):
            _err(errors, "E_CONFIRM_ETHICS", "ethics approval is required: add a confirmations[] item for ethics/IRB/IACUC", "design_review")
    # used equipment external/unknown
    for eq in (rec_calc or {}).get("checks", {}).get("equipment", []) or []:
        if eq.get("status") in ("external", "purchase", "outsourced", "not_specified", "unknown", "tbd", "not_in_contract"):
            if not any(w in conf_blob_all for w in ("equipment", "设备", "预约", "booking", "外协", "采购", "可用性")):
                _err(errors, "E_CONFIRM_EQUIPMENT", f"equipment {eq.get('equipment_id')} status {eq.get('status')}: add a confirmations[] item for equipment availability/booking", "design_review")
                break

    # ---------- safety
    safety = review.get("safety")
    if not isinstance(safety, dict):
        _err(errors, "E_SAFETY", "safety object missing (hazards/safety_measures/requires_training/expert_confirmation)", "design_review")
    else:
        for k in ("hazards", "safety_measures", "requires_training", "expert_confirmation"):
            if not isinstance(safety.get(k), list):
                _err(errors, "E_SAFETY", f"safety.{k} must be a list", "design_review")
        if safety.get("hazards"):
            if not safety.get("safety_measures"):
                _err(errors, "E_SAFETY", "safety.hazards given but safety.safety_measures empty", "design_review")
            if not safety.get("expert_confirmation"):
                _err(errors, "E_SAFETY", "safety.hazards given but safety.expert_confirmation empty (who must sign off)", "design_review")

    # ---------- required validation (incl. custom)
    cv = review.get("custom_validation") or []
    if not isinstance(cv, list):
        _err(errors, "E_CUSTOM", "custom_validation must be a list", "design_review")
        cv = []
    cv_by_id = {}
    for i, item in enumerate(cv):
        if not isinstance(item, dict) or not str(item.get("rule_id") or "").strip():
            _err(errors, "E_CUSTOM", f"custom_validation[{i}] needs rule_id", "design_review")
            continue
        cv_by_id[str(item["rule_id"])] = item
        if not isinstance(item.get("pass"), bool):
            _err(errors, "E_CUSTOM", f"custom_validation[{item.get('rule_id')}]: pass must be true/false", "design_review")
        if not str(item.get("actual") or "").strip() or not str(item.get("note") or "").strip():
            _err(errors, "E_CUSTOM", f"custom_validation[{item.get('rule_id')}]: actual and note required", "design_review")
    rec_rules = (rec_calc or {}).get("checks", {}).get("validations", []) or []
    for rule in rec_rules:
        rid = str(rule.get("rule_id"))
        if rule.get("status") == "manual":
            item = cv_by_id.get(rid)
            if item is None:
                _err(errors, "E_CUSTOM_MISSING", f"rule {rid} ({rule.get('kind')}) is not evaluated by design_calc: add custom_validation{{rule_id:{rid}, pass, actual, note}}", "design_review")
            elif item.get("pass") is False:
                _err(errors, "E_CUSTOM_FAIL", f"rule {rid} fails in custom_validation for the recommended plan", "design_review")
        else:
            if rid in cv_by_id and cv_by_id[rid].get("pass") != rule.get("pass"):
                _err(errors, "E_CUSTOM_CONFLICT", f"rule {rid}: custom_validation pass={cv_by_id[rid].get('pass')} contradicts recomputed {rule.get('pass')}", "design_review")

    # ---------- review refs
    for where, ref in collect_refs(review, "design_review"):
        ref_ok(ref, where, "E_REVIEW_REF")

    # ---------- missing/limitations
    for k in ("missing_info", "limitations"):
        v = review.get(k)
        if not (isinstance(v, list) and v and all(str(x).strip() for x in v)):
            _err(errors, "E_"+k.upper(), f"{k}[] must be a non-empty list", "design_review")
    rn = review.get("run_notes")
    if isinstance(rn, dict) and rn.get("partial"):
        warnings.append({"code": "W_PARTIAL", "msg": f"run_notes.partial=true: {rn.get('reason') or 'state what is unfinished'}", "where": "design_review"})

    # ---------- summary stats
    res = {"ok": not errors, "errors": errors, "warnings": warnings,
           "n_candidates": len(cands), "n_verdicts": len(pv_by_id), "recommended": rec_id,
           "recommended_verdict": (rec_calc or {}).get("verdict"),
           "n_rules": len(rec_rules), "n_custom_validation": len(cv_by_id)}
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    work = Path(a.work)
    res = run_validation(work)
    write_json(work / "validation.json", res)
    if res.get("ok"):
        print(f"RESULT: PASS (0 errors, {len(res.get('warnings') or [])} warnings; candidates={res.get('n_candidates')}; "
              f"recommended={res.get('recommended')} -> {res.get('recommended_verdict')}; rules={res.get('n_rules')})")
    else:
        print(f"RESULT: FAIL ({len(res.get('errors') or [])} errors, {len(res.get('warnings') or [])} warnings)")
        for e in res.get("errors") or []:
            print(f"ERROR {e['code']} [{e.get('where')}] {e['msg']}")
    for w in res.get("warnings") or []:
        print(f"WARN {w['code']} [{w.get('where')}] {w['msg']}")
    sys.exit(0 if res.get("ok") else 1)


if __name__ == "__main__":
    main()
