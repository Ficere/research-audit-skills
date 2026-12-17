#!/usr/bin/env python3
"""Validate work/feasibility_review.json against inputs + recomputed calculations.

Hard errors: schema, missing seven-constraint coverage, plan verdicts that
contradict the recomputation, source_ref that does not resolve, quotes not
found verbatim, arithmetic results that disagree with calc_checks.py,
non-executable suggestions, missing confirmations.

Usage: validate_review.py --work /app/work
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditlib import norm_key, norm_text, read_json, write_json  # noqa: E402

SEVEN = ["assumptions_variables", "controls", "equipment_materials", "time_cost",
         "parameter_ranges", "risk_exceptions", "ethics_safety"]
SEVEN_ALIASES = {
    "assumptions_variables": "assumptions_variables", "assumptions": "assumptions_variables",
    "variables": "assumptions_variables", "hypothesis_variables": "assumptions_variables",
    "controls": "controls", "control_groups": "controls", "controls_comparators": "controls",
    "equipment_materials": "equipment_materials", "equipment": "equipment_materials",
    "materials": "equipment_materials", "resources": "equipment_materials",
    "time_cost": "time_cost", "timeline": "time_cost", "time": "time_cost", "schedule_cost": "time_cost",
    "parameter_ranges": "parameter_ranges", "parameters": "parameter_ranges", "params": "parameter_ranges",
    "risk_exceptions": "risk_exceptions", "risks": "risk_exceptions", "risk": "risk_exceptions",
    "ethics_safety": "ethics_safety", "ethics": "ethics_safety", "safety": "ethics_safety",
    "compliance": "ethics_safety",
}
VERDICTS = ["feasible", "conditionally_feasible", "infeasible", "not_assessable"]
VERDICT_ALIASES = {
    "feasible": "feasible", "可行": "feasible", "go": "feasible",
    "conditionally_feasible": "conditionally_feasible", "conditional": "conditionally_feasible",
    "有条件可行": "conditionally_feasible", "conditionally feasible": "conditionally_feasible",
    "infeasible": "infeasible", "不可行": "infeasible", "no_go": "infeasible", "not_feasible": "infeasible",
    "not_assessable": "not_assessable", "unknown": "not_assessable", "inconclusive": "not_assessable",
    "无法评估": "not_assessable",
}
CATEGORY_ALIASES = {
    "budget": "budget", "cost": "budget", "费用": "budget", "预算": "budget",
    "timeline": "timeline", "time": "timeline", "schedule": "timeline", "时间": "timeline",
    "samples": "samples", "sample": "samples", "样本": "samples",
    "equipment": "equipment", "device": "equipment", "设备": "equipment",
    "materials": "materials", "material": "materials", "consumables": "materials", "材料": "materials",
    "parameters": "parameters", "parameters_range": "parameters", "parameter": "parameters", "参数": "parameters",
    "controls": "controls", "control": "controls", "对照": "controls",
    "variables": "variables", "variable": "variables", "hypothesis": "variables", "变量": "variables",
    "risk": "risk", "risks": "risk", "exception": "risk", "风险": "risk",
    "ethics": "ethics", "safety": "ethics", "compliance": "ethics", "伦理": "ethics", "安全": "ethics",
    "missing_info": "missing_info", "missing": "missing_info", "缺失": "missing_info",
    "source_consistency": "source_consistency", "consistency": "source_consistency", "source": "source_consistency",
    "other": "other",
}
TYPE_ALIASES = {
    "error": "error", "fail": "error", "violation": "error", "错误": "error",
    "insufficient_evidence": "insufficient_evidence", "not_specified": "insufficient_evidence",
    "insufficient": "insufficient_evidence", "gap": "insufficient_evidence", "证据不足": "insufficient_evidence",
    "suggestion": "suggestion", "advice": "suggestion", "建议": "suggestion",
    "unverifiable": "unverifiable", "needs_review": "unverifiable", "unknown": "unverifiable", "待复核": "unverifiable",
}
SEVERITY_ALIASES = {
    "critical": "critical", "blocker": "critical", "high": "critical", "严重": "critical", "阻断": "critical",
    "major": "major", "medium": "major", "moderate": "major", "重要": "major",
    "minor": "minor", "low": "minor", "轻微": "minor",
}
STATUS_ALIASES = {"covered": "covered", "ok": "covered", "pass": "covered", "done": "covered",
                  "已覆盖": "covered", "gap": "gap", "issue": "gap", "problem": "gap", "缺失": "gap",
                  "not_applicable": "not_applicable", "na": "not_applicable", "n/a": "not_applicable",
                  "unknown": "unknown", "unchecked": "unknown", "not_checked": "unknown"}
ACTION_VERBS = re.compile(
    r"\b(add|report|provide|state|specify|change|replace|revise|rewrite|reduce|lower|swap|substitute|"
    r"source|procure|purchase|book|order|re-?run|run|use|choose|select|adopt|drop|remove|confirm|verify|"
    r"check|validate|recompute|recalculate|recalculate|extend|shorten|increase|decrease|recruit|obtain|"
    r"request|apply|submit|schedule|pre-?book|reserve|re-?sequence|split|parallelize|monitor|record|"
    r"define|document|justify|include|exclude|test|calibrate|cite)\b|"
    r"补充|报告|写明|说明|修改|改为|改成|删除|减少|降低|提高|增加|采购|预订|预约|更换|替换|选择|采用|确认|核实|复核|"
    r"重算|重新计算|延长|缩短|招募|获取|申请|提交|排期|拆分|并行|监测|记录|定义|论证|纳入|排除|校准|引用|补充",
    re.I,
)
GENERIC = ["建议进一步确认", "完善方案", "加强论证", "建议补充", "please confirm", "improve the plan",
           "further analysis", "consider improving", "建议优化", "加强可行性"]


def resolve_source_ref(ref, case_obj, materials):
    """Check case.json#path or file#block. Return (ok, detail)."""
    if not ref or not isinstance(ref, str):
        return False, "missing source_ref"
    ref = ref.strip()
    blocks = materials.get("blocks") or []
    block_ids = {b["id"]: b for b in blocks}
    files = {d["file"] for d in (materials.get("documents") or [])}
    # file#block_id
    m = re.match(r"^(.+?)#(b\d{4}|[A-Za-z0-9_\-]+)$", ref)
    if m and m.group(1) in files:
        fid, bid = m.group(1), m.group(2)
        if bid in block_ids:
            return True, f"block {bid}"
        return False, f"block id {bid} not found in {fid}"
    if m and m.group(1) == "case.json":
        path = m.group(2)
    elif ref.startswith("case.json#"):
        path = ref.split("#", 1)[1]
    elif not ref.startswith("case.json") and "#" in ref:
        # maybe json path without file prefix, or doc file#block
        path = ref
    else:
        path = ref
    path = path.strip()
    if path.startswith("case.json#"):
        path = path.split("#", 1)[1]
    path = path.lstrip(".#/")
    if not case_obj:
        return False, "case.json not loaded"
    cur = case_obj
    tokens = re.findall(r"[^.\[\]]+|\[\d+\]", path)
    if not tokens:
        return False, f"empty path in {ref}"
    for tok in tokens:
        if tok.startswith("["):
            idx = int(tok[1:-1])
            if not isinstance(cur, list) or idx >= len(cur):
                return False, f"path token {tok} out of range in {ref}"
            cur = cur[idx]
        else:
            if isinstance(cur, dict) and tok in cur:
                cur = cur[tok]
            else:
                return False, f"path token '{tok}' not found in {ref}"
    return True, f"json value={json.dumps(cur, ensure_ascii=False)[:80]}"


def quote_found(quote, case_obj, materials):
    q = norm_key(norm_text(quote))
    if not q:
        return False
    blob = []
    for b in materials.get("blocks") or []:
        blob.append(b.get("text", ""))
    blob.append(json.dumps(case_obj or {}, ensure_ascii=False))
    return q in norm_key(norm_text(" ".join(blob)))


def find_plan(calcs, plan_id):
    for p in (calcs.get("plans") or []):
        if str(p.get("plan_id")) == str(plan_id):
            return p
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    work = Path(args.work)
    manifest = read_json(work / "input_manifest.json", {}) or {}
    materials = read_json(work / "materials.json", {}) or {}
    calcs = read_json(work / "calculations.json", {}) or {}
    analysis = read_json(work / "analysis.json", {}) or {}
    case_obj = read_json(work / "case.pretty.json", {}) or {}
    review = read_json(work / "feasibility_review.json", None)
    errors, warnings = [], []
    if review is None:
        print("ERROR: work/feasibility_review.json missing. Write it first (see templates/feasibility_review.template.json).")
        return 2
    if isinstance(review, list):
        errors.append("feasibility_review.json must be an object, not a list")
        review = {}

    case_id = manifest.get("case_id")
    if str(review.get("case_id") or "") != str(case_id or ""):
        errors.append(f"case_id mismatch: review={review.get('case_id')} manifest={case_id}")

    plans_known = {str(p.get("plan_id")): p for p in (calcs.get("plans") or [])}
    if not plans_known:
        errors.append("calculations.json has no plans (run calc_checks.py first)")

    # ---------------- summary & recommended ----------------
    if not str(review.get("summary") or "").strip():
        errors.append("summary is missing")
    rec = review.get("recommended_plan")
    if rec is not None:
        rec = str(rec)
        if rec not in plans_known:
            errors.append(f"recommended_plan '{rec}' is not a candidate plan {list(plans_known)}")
        else:
            rv = str(plans_known[rec].get("verdict"))
            if rv == "infeasible":
                errors.append(f"recommended_plan '{rec}' is infeasible in the recomputation "
                              f"({'; '.join((plans_known[rec].get('blockers') or [])[:3])})")
            if rv == "not_assessable":
                errors.append(f"recommended_plan '{rec}' is not_assessable in the recomputation")

    # ---------------- plan verdicts ----------------
    pvs = review.get("plan_verdicts") or review.get("plans") or []
    if not isinstance(pvs, list) or not pvs:
        errors.append("plan_verdicts is missing/empty: give a verdict for every candidate plan")
        pvs = []
    pv_by_id = {}
    for i, pv in enumerate(pvs):
        if not isinstance(pv, dict):
            errors.append(f"plan_verdicts[{i}] is not an object")
            continue
        pid = str(pv.get("plan_id") or pv.get("version") or "")
        if pid in pv_by_id:
            errors.append(f"duplicate plan verdict for {pid}")
        pv_by_id[pid] = pv
        if pid not in plans_known:
            # allow version matching
            match = next((k for k, p in plans_known.items() if str(p.get("version")) == pid), None)
            if match:
                pid = match
            else:
                errors.append(f"plan_verdicts references unknown plan '{pid}' (known: {list(plans_known)})")
                continue
        raw_v = str(pv.get("verdict") or "").strip().lower()
        verdict = VERDICT_ALIASES.get(raw_v)
        if verdict is None:
            errors.append(f"{pid}: unknown verdict '{pv.get('verdict')}' (use {VERDICTS})")
            continue
        pv["plan_id"] = pid
        pv["verdict"] = verdict
        calc = plans_known[pid]
        calc_v = calc.get("verdict")
        override = str(pv.get("override_reason") or "").strip()
        if verdict != calc_v:
            if verdict == "infeasible" and override:
                warnings.append(f"{pid}: review says infeasible while recomputation says {calc_v}; override_reason recorded")
            elif calc_v == "infeasible" and verdict != "infeasible":
                errors.append(f"{pid}: recomputation finds blockers ({'; '.join((calc.get('blockers') or [])[:3])}) "
                              f"but review verdict is '{verdict}'")
            elif calc_v in ("conditionally_feasible", "not_assessable") and verdict == "feasible":
                errors.append(f"{pid}: recomputation has unresolved conditions "
                              f"({'; '.join((calc.get('conditions') or [])[:3])}) but review verdict is 'feasible'; "
                              "use conditionally_feasible/not_assessable or add override_reason")
            elif verdict == "infeasible" and not override:
                errors.append(f"{pid}: review verdict 'infeasible' contradicts recomputation '{calc_v}'; "
                              "add override_reason explaining which recomputation input is wrong")
            else:
                warnings.append(f"{pid}: review verdict '{verdict}' differs from recomputation '{calc_v}'")
        if verdict == "conditionally_feasible" and not (pv.get("conditions") or pv.get("summary")):
            warnings.append(f"{pid}: conditionally_feasible without conditions listed")
        if verdict in ("infeasible", "conditionally_feasible") and not (pv.get("blocking_reasons") or pv.get("conditions") or pv.get("summary")):
            warnings.append(f"{pid}: {verdict} verdict should list blocking_reasons/conditions")
    for pid in plans_known:
        if pid not in pv_by_id:
            errors.append(f"missing verdict for candidate plan {pid}: all candidate versions must be reviewed")

    # ---------------- seven constraints ----------------
    seven_raw = review.get("seven_constraints") or review.get("constraints") or {}
    if not isinstance(seven_raw, dict):
        errors.append("seven_constraints must be an object keyed by the seven categories")
        seven_raw = {}
    seven = {}
    for k, v in seven_raw.items():
        key = SEVEN_ALIASES.get(str(k).strip().lower())
        if key is None:
            warnings.append(f"seven_constraints: unknown category '{k}'")
            continue
        if isinstance(v, str):
            v = {"status": "covered", "summary": v}
        if not isinstance(v, dict):
            errors.append(f"seven_constraints.{k} must be an object/string")
            continue
        st = STATUS_ALIASES.get(str(v.get("status") or "covered").strip().lower())
        if st is None:
            errors.append(f"seven_constraints.{k}: unknown status '{v.get('status')}' (covered|gap|not_applicable|unknown)")
            st = "unknown"
        if not str(v.get("summary") or "").strip():
            warnings.append(f"seven_constraints.{k}: summary is empty")
        ids = v.get("finding_ids") or []
        if not isinstance(ids, list):
            errors.append(f"seven_constraints.{k}.finding_ids must be a list")
            ids = []
        v["status"] = st
        v["finding_ids"] = [str(x) for x in ids]
        seven[key] = v
    for key in SEVEN:
        if key not in seven:
            errors.append(f"seven_constraints missing '{key}' (seven constraint classes must all be recorded)")
    # shorthand: if a constraint has finding_ids referencing missing findings
    findings = review.get("findings") or []
    if not isinstance(findings, list):
        errors.append("findings must be a list")
        findings = []
    fids = {str(f.get("id")) for f in findings if isinstance(f, dict)}
    for key, v in seven.items():
        for fid in v.get("finding_ids") or []:
            if fid not in fids:
                errors.append(f"seven_constraints.{key} references unknown finding '{fid}'")
    if len(findings) < 1:
        errors.append("findings is empty: a feasibility review must document at least one check result/gap")

    # ---------------- findings ----------------
    out_findings = []
    seen = set()
    for i, f in enumerate(findings, 1):
        if not isinstance(f, dict):
            errors.append(f"findings[{i}] is not an object")
            continue
        fid = str(f.get("id") or f"F{i}")
        if fid in seen:
            errors.append(f"duplicate finding id {fid}")
        seen.add(fid)
        f = dict(f)
        f["id"] = fid
        cat = CATEGORY_ALIASES.get(str(f.get("category") or "").strip().lower())
        if cat is None:
            errors.append(f"{fid}: unknown category '{f.get('category')}'")
        else:
            f["category"] = cat
        typ = TYPE_ALIASES.get(str(f.get("type") or "").strip().lower())
        if typ is None:
            errors.append(f"{fid}: unknown type '{f.get('type')}' (error|insufficient_evidence|suggestion|unverifiable)")
        else:
            f["type"] = typ
        sev = SEVERITY_ALIASES.get(str(f.get("severity") or "").strip().lower())
        if sev is None:
            errors.append(f"{fid}: unknown severity '{f.get('severity')}' (critical|major|minor)")
        else:
            f["severity"] = sev
        if not str(f.get("title") or "").strip():
            errors.append(f"{fid}: title missing")
        plan_id = f.get("plan_id")
        if plan_id not in (None, "GLOBAL", "global", "all", "", "case"):
            pid = str(plan_id)
            if pid not in plans_known:
                match = next((k for k, p in plans_known.items() if str(p.get("version")) == pid), None)
                if match:
                    f["plan_id"] = match
                else:
                    errors.append(f"{fid}: plan_id '{plan_id}' is not a candidate plan")
        ev = f.get("evidence")
        if isinstance(ev, str):
            ev = {"source_ref": ev}
        if not isinstance(ev, dict):
            ev = {}
        ref = ev.get("source_ref") or f.get("source_ref") or ""
        ok, detail = resolve_source_ref(ref, case_obj, materials)
        if not ok:
            errors.append(f"{fid}: evidence.source_ref unresolved: {detail}")
        ev["source_ref"] = ref
        quote = ev.get("quote") or ""
        if quote:
            if not quote_found(quote, case_obj, materials):
                errors.append(f"{fid}: evidence.quote is not verbatim in the input materials: {str(quote)[:80]!r}")
        f["evidence"] = ev
        why = str(f.get("why") or "").strip()
        if len(why) < 20:
            errors.append(f"{fid}: 'why' missing/too short: state the constraint and how the input supports the judgment")
        sug = str(f.get("suggestion") or "").strip()
        generic_only = any(g.lower() in sug.lower() for g in GENERIC) and len(sug) < 40
        if len(sug) < 18 or generic_only:
            errors.append(f"{fid}: suggestion missing/generic: say what to change, buy, book or confirm")
        elif not ACTION_VERBS.search(sug):
            warnings.append(f"{fid}: suggestion has no concrete action verb")
        if f.get("type") == "unverifiable" and sev == "critical":
            warnings.append(f"{fid}: critical severity marked unverifiable; verify or downgrade")
        # calculation cross-check
        calc_f = f.get("calculation")
        if isinstance(calc_f, dict):
            pid = f.get("plan_id") or ""
            cp = find_plan(calcs, pid)
            if cp and f.get("category") in ("budget", "timeline", "samples"):
                checks = cp.get("checks", {})
                if f["category"] == "budget":
                    related = [checks.get("budget", {}).get("total_cost"), checks.get("budget", {}).get("limit"),
                               checks.get("budget", {}).get("margin")]
                elif f["category"] == "timeline":
                    t = checks.get("timeline", {})
                    related = [t.get("total_days"), t.get("limit_days"), t.get("margin_days"), t.get("steps_days")]
                else:
                    s = checks.get("samples", {})
                    related = [s.get("required"), s.get("available"), s.get("usable"), s.get("shortfall")]
                try:
                    res = float(calc_f.get("result"))
                except Exception:
                    res = None
                if res is not None and not any(r is not None and abs(res - float(r)) < 0.011 for r in related if r is not None):
                    errors.append(f"{fid}: calculation.result={res} does not match recomputed values {related} "
                                  f"for plan {pid} ({f['category']}); copy the recomputed number or fix analysis.json")
        out_findings.append(f)
    review["findings"] = out_findings

    # ---------------- plan (executable experiment plan) ----------------
    plan = review.get("plan") or {}
    if not isinstance(plan, dict):
        errors.append("plan must be an object (hypothesis/variables/controls/steps/parameters/resources/decision_criteria)")
        plan = {}
    if not str(plan.get("hypothesis") or "").strip():
        errors.append("plan.hypothesis is missing")
    vars_ = plan.get("variables") or {}
    if not isinstance(vars_, dict) or not (vars_.get("independent") or []) or not (vars_.get("dependent") or []):
        errors.append("plan.variables must include non-empty independent and dependent lists")
    if not (plan.get("controls") or []):
        errors.append("plan.controls is missing/empty")
    if not (plan.get("steps") or []):
        errors.append("plan.steps is missing/empty")
    if not (plan.get("parameters") or {}):
        errors.append("plan.parameters is missing/empty")
    if not (plan.get("decision_criteria") or []):
        errors.append("plan.decision_criteria is missing/empty")
    if not str(plan.get("version_basis") or "").strip():
        warnings.append("plan.version_basis missing: state which candidate version/parameters the plan is based on")
    review["plan"] = plan

    # ---------------- risks ----------------
    risks = review.get("risks") or []
    if not isinstance(risks, list):
        errors.append("risks must be a list")
        risks = []
    if not risks:
        warnings.append("risks is empty: list at least the material/equipment/sample/parameter risks of the recommended plan")
    for i, r in enumerate(risks, 1):
        if not isinstance(r, dict):
            errors.append(f"risks[{i}] is not an object")
            continue
        rid = str(r.get("id") or f"R{i}")
        if not str(r.get("risk") or "").strip():
            errors.append(f"risks[{rid}]: risk missing")
        for k in ("trigger", "mitigation", "fallback"):
            if not str(r.get(k) or "").strip():
                if str(r.get("severity") or "").lower() in ("high", "critical") or k != "fallback":
                    errors.append(f"risks[{rid}]: '{k}' missing (risk/exception handling must be executable)")
                else:
                    warnings.append(f"risks[{rid}]: no fallback for non-high risk")
    review["risks"] = risks

    # ---------------- confirmations / missing / limits ----------------
    confs = review.get("confirmations") or review.get("pending_confirmations") or []
    if not isinstance(confs, list) or not confs:
        errors.append("confirmations is missing/empty: list ethics/safety/equipment-availability/expert items to confirm")
        confs = []
    for i, c in enumerate(confs, 1):
        if isinstance(c, str):
            c = {"item": c}
        if not isinstance(c, dict):
            errors.append(f"confirmations[{i}] must be an object/string")
            continue
        if not str(c.get("item") or c.get("what") or "").strip():
            errors.append(f"confirmations[{i}]: item missing")
        if not str(c.get("why") or c.get("detail") or c.get("reason") or "").strip():
            warnings.append(f"confirmations[{i}]: why/detail missing")
        if not c.get("source_ref") and not c.get("evidence"):
            warnings.append(f"confirmations[{i}]: source_ref missing (cite the contract/plan line or the fact that it is absent)")
    review["confirmations"] = confs
    missing = review.get("missing_info")
    if missing is None:
        warnings.append("missing_info field missing (use [] if none)")
    limitations = review.get("limitations")
    if limitations is None or (isinstance(limitations, list) and not limitations):
        warnings.append("limitations is empty: state what could not be verified from the provided materials")

    # warn if unknown/conditions in calculations are not represented in review
    for pid, cp in plans_known.items():
        pv = pv_by_id.get(pid, {})
        if pv.get("verdict") in ("feasible",) and (cp.get("conditions") or []):
            warnings.append(f"{pid}: computations list conditions but verdict is feasible")
    # check requirement that omitted != satisfied: confirmations or conditions mention not-specified items
    missing_specs = []
    for pid, cp in plans_known.items():
        for c in cp.get("conditions") or []:
            if "not specified" in c or "not mentioned" in c or "no contract entry" in c or "incomplete" in c:
                missing_specs.append((pid, c))
    if missing_specs:
        blob = json.dumps(review, ensure_ascii=False).lower()
        unrepresented = [(pid, c) for pid, c in missing_specs
                         if not any(tok in blob for tok in c.lower().split()[:4])]
        if unrepresented:
            warnings.append("some 'not specified' conditions may not be addressed in the review: " +
                            "; ".join(f"{p}:{c}" for p, c in unrepresented[:4]))
    # at least one missing_info/confirmation related to unspecified items is desirable
    if missing_specs and not (missing or confs):
        errors.append("inputs have unspecified requirements but neither missing_info nor confirmations records them "
                      "(do not treat 'not written in the plan' as satisfied)")

    validation = {
        "case_id": case_id,
        "counts": {"findings": len(out_findings), "risks": len(risks), "confirmations": len(confs),
                   "plan_verdicts": len(pvs)},
        "calcs_verdicts": {pid: cp.get("verdict") for pid, cp in plans_known.items()},
        "seven_covered": sorted(seven.keys()),
        "errors": errors, "warnings": warnings,
    }
    write_json(work / "review.validated.json", {"case_id": case_id, "review": review, "validation": validation})
    write_json(work / "validation_report.json", validation)

    print(f"VALIDATED: findings={len(out_findings)} risks={len(risks)} confirmations={len(confs)} "
          f"errors={len(errors)} warnings={len(warnings)}")
    print("CALC_VERDICTS:", validation["calcs_verdicts"])
    print("SEVEN:", sorted(seven.keys()))
    for e in errors:
        print("ERROR:", e)
    for w in warnings:
        print("WARNING:", w)
    if errors:
        print("RESULT: FAIL")
        return 1
    print("RESULT: PASS")
    print("NEXT: run assemble_outputs.py --input /input --work /app/work --output /app/output")
    return 0


if __name__ == "__main__":
    sys.exit(main())
