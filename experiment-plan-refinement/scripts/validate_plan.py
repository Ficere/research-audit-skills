#!/usr/bin/env python3
"""Hard gate for the refined experimental plan (final_plan.json + revisions.json).

Usage:
    python3 scripts/validate_plan.py --work /app/work

Checks (see reference/six_elements.md and reference/plan_schema.md):
  E_PLAN_MISSING / E_REVISIONS_MISSING
  six elements: hypotheses+variables, controls, equipment/materials, time/cost, parameter ranges,
  risks+exceptions -> E_SIX_ELEMENTS_MISSING (details in checks)
  hypotheses (statement+falsifiable_by+basis), variables (roles/operational definitions/units/ranges),
  controls (>=2, excludes each, not only blanks), parameters in domains + parameter_sources,
  steps (>=3, durations, DAG, readout), samples, decision criteria (success+failure), risks (>=3,
  trigger+alternative), confirmations (safety/ethics + equipment + expert; open)
  constraint consistency with recompute.py: all required validations pass, no negatives unless
  accepted_deviation with justification; declared totals must equal recomputed values; line item
  prices must match the organizer price contract
  revisions: every candidate version has a verdict consistent with calculations, recommended is
  viable, every change from the recommended candidate to final_plan is documented with reason+evidence
  anchors: case.json#..., calc:..., source ids, material paths (+ quote verbatim when given) resolve
Writes <work>/validation.json, <work>/evidence.json, <work>/audit_report.md.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

ANCHOR_KEYS = ("basis", "anchor", "anchors", "source_ref", "evidence", "calc_ref", "ref")
ROLE_OK = {"independent", "dependent", "confounder", "control", "covariate", "moderator",
           "mediator", "outcome", "exposure"}
CONTROL_TYPES = {"blank", "positive", "negative", "vehicle", "dose_gradient", "reference", "sham",
                 "background", "空白", "阳性", "阴性", "溶剂", "剂量梯度", "参比", "参照"}
SEV_OK = {"high", "medium", "low", "高", "中", "低", "critical", "major", "minor"}
OPEN_STATUS = {"open", "pending", "unresolved", "待确认", "未解决", "to_confirm"}
TOPIC_PATTERNS = {
    "safety_ethics": r"safety|ethic|biosafety|ibc|irb|安全|伦理|生物|废弃物|审批|许可",
    "equipment": r"equip|booking|availability|reader|incubator|centrifuge|设备|预约|排期|可用|仪器|外协",
    "expert": r"expert|pi\b|principal|supervisor|expert|专家|负责人|评审|pi",
    "materials": r"reagent|material|kit|stock|lead time|试剂|耗材|货期|库存|采购",
    "applicant": r"applicant|preliminary|prior|申请人|前期|自有|既有",
}


def cjk(s: str) -> int:
    return len(re.findall(r"[\u4e00-\u9fff]", s or ""))


def textlen(s) -> int:
    return cjk(str(s or "")) + min(len(str(s or "")), 200) // 4


def jload(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return default


def tokens_path(path: str):
    out = []
    for part in re.split(r"\.", path):
        if not part:
            continue
        m = re.match(r"^([^\[]+)?((?:\[\d+\])*)$", part)
        if not m:
            out.append(part); continue
        if m.group(1):
            out.append(m.group(1))
        for idx in re.findall(r"\[(\d+)\]", m.group(2) or ""):
            out.append(int(idx))
    return out


def resolve_path(obj, path: str):
    cur = obj
    for tok in tokens_path(path):
        if isinstance(tok, int):
            if not isinstance(cur, list) or tok >= len(cur):
                return None, False
            cur = cur[tok]
        else:
            if not isinstance(cur, dict) or tok not in cur:
                return None, False
            cur = cur[tok]
    return cur, True


def collect_anchors(obj, path="", out=None):
    out = [] if out is None else out
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{path}.{k}" if path else k
            if k.lower() in ANCHOR_KEYS:
                for x in (v if isinstance(v, list) else [v]):
                    if isinstance(x, str) and x.strip():
                        out.append((p, x.strip()))
                    elif isinstance(x, dict):
                        for kk in ("ref", "anchor", "source_ref", "basis"):
                            if isinstance(x.get(kk), str) and x[kk].strip():
                                out.append((p + "." + kk, x[kk].strip()))
            collect_anchors(v, p, out)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            collect_anchors(v, f"{path}[{i}]", out)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()
    work = Path(a.work)
    brief = jload(work / "case_brief.json")
    contracts = jload(work / "contracts.json")
    plans = jload(work / "plans.json")
    calc = jload(work / "calculations.json")
    final = jload(work / "final_plan.json")
    revs = jload(work / "revisions.json")
    violations: list[dict] = []
    warnings: list[dict] = []
    checks: list[dict] = []

    def bad(code, where, msg):
        violations.append({"code": code, "where": where, "message": msg})

    def warn(code, where, msg):
        warnings.append({"code": code, "where": where, "message": msg})

    def check(cid, ok, detail=""):
        checks.append({"id": cid, "ok": bool(ok), "detail": str(detail)[:300]})
        return bool(ok)

    if final is None:
        bad("E_PLAN_MISSING", "final_plan.json", "missing or invalid final_plan.json (run extract_plan.py + recompute.py first)")
        final = {}
    if revs is None:
        bad("E_REVISIONS_MISSING", "revisions.json", "missing or invalid revisions.json")
        revs = {}
    cands = {c["plan_id"]: c for c in (plans or {}).get("candidates", [])}
    cand_calc = (calc or {}).get("candidates", {})
    fc = (calc or {}).get("final_plan") or {}

    # ---------------- basic ----------------
    check("C01_plan_objective", textlen(final.get("objective", "")) >= 8, final.get("objective", ""))
    if textlen(final.get("objective", "")) < 8:
        bad("E_OBJECTIVE_THIN", "final_plan.objective", "objective/研究目标过短，需写清要回答什么问题")
    based = str(final.get("based_on") or "")
    if based and based not in cands:
        bad("E_BAD_BASED_ON", "final_plan.based_on", f"based_on {based!r} 不在候选中: {list(cands)}")
    if not based and cands:
        warn("W_NO_BASED_ON", "final_plan.based_on", "未声明 based_on；无法核对 refinement 差异")

    # ---------------- hypotheses + variables ----------------
    hyps = final.get("hypotheses") or []
    if not hyps:
        bad("E_NO_HYPOTHESES", "final_plan.hypotheses", "至少 1 条可检验假设（statement + falsifiable_by + basis）")
    hyp_ids = set()
    for i, h in enumerate(hyps):
        if not isinstance(h, dict):
            continue
        hid = str(h.get("id") or f"H{i+1}")
        hyp_ids.add(hid)
        if textlen(h.get("statement", "")) < 12:
            bad("E_HYPOTHESIS_THIN", f"hypotheses[{hid}]", "假设陈述过短，需可检验（写清变量关系/条件）")
        if not str(h.get("falsifiable_by") or h.get("falsify_by") or h.get("refuted_if") or "").strip():
            bad("E_HYPOTHESIS_NO_FALSIFIER", f"hypotheses[{hid}]", "假设需写出什么结果会证否它（falsifiable_by）")
        if not str(h.get("basis") or "").strip():
            bad("E_HYPOTHESIS_NO_BASIS", f"hypotheses[{hid}]", "假设需有依据 basis（case.json#…/calc:…/来源 id）")
    vars_ = final.get("variables") or []
    roles = {}
    for i, v in enumerate(vars_):
        if not isinstance(v, dict):
            continue
        name = str(v.get("name") or f"var{i+1}")
        role = str(v.get("role") or "").lower()
        roles[role] = roles.get(role, 0) + 1
        if role not in ROLE_OK:
            bad("E_VAR_ROLE", f"variables[{name}]", f"role {role!r} 需为 independent/dependent/confounder/control 之一")
        for f in ("operational_definition", "measurement", "unit", "range"):
            if not str(v.get(f) or "").strip():
                bad("E_VAR_FIELD", f"variables[{name}]", f"变量缺 {f}（操作定义/测量方式/单位/取值范围）")
    if roles.get("independent", 0) < 1:
        bad("E_NO_INDEPENDENT_VAR", "final_plan.variables", "至少 1 个自变量（independent）")
    if roles.get("dependent", 0) < 1:
        bad("E_NO_DEPENDENT_VAR", "final_plan.variables", "至少 1 个因变量（dependent）")
    if roles.get("confounder", 0) < 1:
        bad("E_NO_CONFOUNDER", "final_plan.variables", "至少列出 1 个混杂因素（confounder）")
    check("C02_hypotheses_variables",
          bool(hyps) and roles.get("independent", 0) >= 1 and roles.get("dependent", 0) >= 1
          and roles.get("confounder", 0) >= 1, f"hyps={len(hyps)} roles={roles}")

    # ---------------- controls ----------------
    ctrls = final.get("controls") or []
    ctypes = []
    for i, c in enumerate(ctrls):
        if not isinstance(c, dict):
            continue
        cid = str(c.get("id") or f"CT{i+1}")
        ct = str(c.get("type") or "").lower()
        ctypes.append(ct)
        if ct not in CONTROL_TYPES:
            bad("E_CONTROL_TYPE", f"controls[{cid}]", f"对照类型 {ct!r} 需为 blank/positive/negative/vehicle/dose_gradient 等")
        if textlen(c.get("description", "")) < 6:
            bad("E_CONTROL_THIN", f"controls[{cid}]", "对照需写清怎么做（description）")
        if not str(c.get("excludes") or c.get("excludes_confounder") or "").strip():
            bad("E_CONTROL_NO_EXCLUDES", f"controls[{cid}]", "每个对照需写明排除哪类混杂（excludes）")
    if len(ctrls) < 2:
        bad("E_CONTROLS_TOO_FEW", "final_plan.controls", "至少 2 种对照（不能只有一组空白）")
    if ctrls and not any(t not in ("blank", "空白", "negative", "阴性") for t in ctypes):
        warn("W_ONLY_BLANK_CONTROLS", "final_plan.controls",
             "只有空白/阴性对照；建议加阳性或溶剂/剂量梯度对照")
    check("C03_controls", len(ctrls) >= 2 and all(
        isinstance(c, dict) and str(c.get("excludes") or c.get("excludes_confounder") or "").strip()
        for c in ctrls), f"controls={len(ctrls)} types={ctypes}")

    # ---------------- parameters + sources ----------------
    domains = {d["parameter"]: d for d in (contracts or {}).get("parameter_domains", [])}
    params = final.get("parameters") or {}
    psources = final.get("parameter_sources") or {}
    na_params = set(final.get("not_applicable_parameters") or [])
    for name in domains:
        if name not in params and name not in na_params:
            bad("E_PARAM_MISSING", f"parameters.{name}", f"domain 参数 {name} 未赋值；若本方案不适用请写入 not_applicable_parameters 并给理由")
        if name in params and not str(psources.get(name) or "").strip():
            bad("E_PARAM_NO_SOURCE", f"parameter_sources.{name}",
                "每个参数需写明依据来源（equipment_manual / literature / pilot / contract）")
    for name in na_params:
        entry = (final.get("not_applicable_parameters") or {})
        if isinstance(entry, dict) and not str(entry.get(name, "")).strip():
            bad("E_PARAM_NA_NO_REASON", f"not_applicable_parameters.{name}", "不适用的参数需给理由")
    for name in params:
        if name not in domains:
            warn("W_PARAM_NO_DOMAIN", f"parameters.{name}", "参数不在给定的 parameter_domains 中，请确认")
    check("C04_parameters",
          all(n in params or n in na_params for n in domains)
          and all(str(psources.get(n, "")).strip() for n in params),
          f"{len(params)} parameters, {len(psources)} sources, domains={len(domains)}")

    # ---------------- steps ----------------
    steps = final.get("steps") or []
    step_ids = {str(s.get("id")) for s in steps if isinstance(s, dict)}
    if len(steps) < 3:
        bad("E_STEPS_TOO_FEW", "final_plan.steps", "至少 3 个步骤（否则无法排期/绑定设备与判读）")
    for i, s in enumerate(steps):
        if not isinstance(s, dict):
            continue
        sid = str(s.get("id") or f"S{i+1}")
        if not str(s.get("name") or "").strip():
            bad("E_STEP_NO_NAME", f"steps[{sid}]", "步骤缺 name")
        d = s.get("duration_days")
        if not isinstance(d, (int, float)) or d < 0:
            bad("E_STEP_DURATION", f"steps[{sid}]", "步骤需有非负 duration_days（用于排期）")
        for dep in (s.get("depends_on") or []):
            if str(dep) not in step_ids:
                bad("E_STEP_DEP", f"steps[{sid}]", f"depends_on 引用不存在的步骤 {dep}")
        if not str(s.get("criterion") or s.get("output") or s.get("outputs") or "").strip():
            bad("E_STEP_NO_READOUT", f"steps[{sid}]", "步骤需写清输入/输出或判读标准（criterion/outputs）")
        if str(s.get("equipment_id") or "") and "equipment_id" not in s and not str(s.get("equipment_id")).strip():
            bad("E_STEP_EQUIPMENT", f"steps[{sid}]", "equipment_id 为空字符串")
    check("C05_steps", len(steps) >= 3 and all(
        isinstance(s, dict) and isinstance(s.get("duration_days"), (int, float))
        and str(s.get("criterion") or s.get("output") or s.get("outputs") or "").strip()
        for s in steps), f"steps={len(steps)}")

    # ---------------- samples / line items / declared numbers ----------------
    samples = final.get("samples") or {}
    try:
        s_req, s_av = float(samples.get("required")), float(samples.get("available"))
        if s_av < s_req:
            bad("E_SAMPLES_SHORTAGE", "final_plan.samples",
                f"required {s_req:g} > available {s_av:g}（修正样本量或写明 accepted_deviations）")
    except (TypeError, ValueError):
        bad("E_SAMPLES_MISSING", "final_plan.samples", "需给 samples.required 与 samples.available")
    if not str(samples.get("unit") or "").strip():
        bad("E_SAMPLES_UNIT", "final_plan.samples", "samples 需给 unit")
    if not final.get("line_items"):
        bad("E_NO_LINE_ITEMS", "final_plan.line_items", "需给 line_items（qty×合同单价）以复核成本")
    # declared totals must equal recomputed values
    declared_pairs = [("cost_total", "cost_total"), ("total_cost", "cost_total"),
                      ("duration_days", "duration_days"), ("total_duration_days", "duration_days")]
    for key, calc_key in declared_pairs:
        if key in final and isinstance(final[key], (int, float)) and calc_key in fc:
            if abs(float(final[key]) - float(fc[calc_key])) > 0.01:
                bad("E_DECLARED_MISMATCH", f"final_plan.{key}",
                    f"声明 {final[key]} 与重算 {fc[calc_key]:g} 不一致（calc:final_plan.{calc_key}）")
    # price mismatches
    pmis = [it for it in (fc.get("items") or []) if it.get("price_mismatch")]
    if pmis:
        bad("E_PRICE_MISMATCH", "final_plan.line_items",
            "以下条目单价与 organizer price contract 不一致，须改用合同价: "
            + "; ".join(f"{x['item']}: 列表 {x['price_mismatch']['list']} vs 合同 {x['price_mismatch']['contract']}"
                        for x in pmis[:6]))
    for it in (fc.get("items") or []):
        if it.get("match") == "plan_only":
            warn("W_UNCONTRACTED_ITEM", "line_items", f"{it['item']!r} 无价格合同匹配，使用了计划内单价")
        if it.get("lead_time_days") is None:
            warn("W_ITEM_NO_LEAD", "line_items", f"{it['item']!r} 缺少 lead_time_days")
    check("C06_cost_samples",
          bool(final.get("line_items")) and not pmis and fc.get("budget_within") is not False,
          f"cost={fc.get('cost_total')} budget_ok={fc.get('budget_within')} samples={fc.get('samples')}")

    # ---------------- decision criteria ----------------
    dcs = final.get("decision_criteria") or []
    if len(dcs) < max(1, len(hyps)):
        bad("E_DECISION_CRITERIA_COUNT", "final_plan.decision_criteria",
            f"至少为每条假设给 1 条判读标准（当前 {len(dcs)} vs 假设 {len(hyps)}）")
    for i, d in enumerate(dcs):
        if not isinstance(d, dict):
            continue
        did = str(d.get("id") or f"D{i+1}")
        if not str(d.get("endpoint") or d.get("metric") or "").strip():
            bad("E_DC_NO_ENDPOINT", f"decision_criteria[{did}]", "判读标准需有 endpoint/metric")
        for f in ("success_criterion", "failure_criterion"):
            if not str(d.get(f) or "").strip():
                bad("E_DC_FIELD", f"decision_criteria[{did}]", f"判读标准缺 {f}（成功/失败的判据）")
        if d.get("hypothesis_id") and str(d["hypothesis_id"]) not in hyp_ids:
            bad("E_DC_HYPOTHESIS", f"decision_criteria[{did}]", f"hypothesis_id {d['hypothesis_id']} 未定义")
    check("C07_decision_criteria", len(dcs) >= max(1, len(hyps)) and all(
        isinstance(d, dict) and str(d.get("success_criterion") or "").strip()
        and str(d.get("failure_criterion") or "").strip() for d in dcs), f"{len(dcs)} criteria")

    # ---------------- risks / confirmations ----------------
    risks = final.get("risks") or []
    if len(risks) < 3:
        bad("E_RISKS_TOO_FEW", "final_plan.risks", f"至少 3 项风险（当前 {len(risks)}）")
    for i, r in enumerate(risks):
        if not isinstance(r, dict):
            continue
        rid = str(r.get("id") or f"R{i+1}")
        if textlen(r.get("risk", "")) < 6:
            bad("E_RISK_THIN", f"risks[{rid}]", "风险描述过短")
        if not str(r.get("trigger") or r.get("indicator") or "").strip():
            bad("E_RISK_NO_TRIGGER", f"risks[{rid}]", "风险需有可观察触发判据 trigger")
        if textlen(r.get("alternative", "") or r.get("fallback", ""), ) < 6:
            bad("E_RISK_NO_ALTERNATIVE", f"risks[{rid}]", "风险需有备选/止损路径 alternative（不能只写“注意安全”）")
        sev = str(r.get("severity") or "").lower()
        if sev not in SEV_OK:
            bad("E_RISK_SEVERITY", f"risks[{rid}]", "severity 需为 high/medium/low")
    cons = final.get("confirmations") or []
    if len(cons) < 3:
        bad("E_CONFIRMATIONS_TOO_FEW", "final_plan.confirmations", "至少 3 项确认（安全/伦理、设备可用性、专家）")
    conf_blob = ""
    for i, c in enumerate(cons):
        if not isinstance(c, dict):
            continue
        cid = str(c.get("id") or f"C{i+1}")
        q = str(c.get("question") or c.get("item") or "")
        if textlen(q) < 6:
            bad("E_CONF_THIN", f"confirmations[{cid}]", "确认项需写清要确认什么（question）")
        if not str(c.get("why") or c.get("reason") or "").strip():
            bad("E_CONF_NO_WHY", f"confirmations[{cid}]", "确认项需写清为什么/不确认的影响")
        if not str(c.get("owner") or "").strip():
            bad("E_CONF_NO_OWNER", f"confirmations[{cid}]", "确认项需指定 owner")
        if str(c.get("status") or "open").lower() not in OPEN_STATUS:
            bad("E_CONF_STATUS", f"confirmations[{cid}]", "未确认项 status 须为 open/pending（不得写成已完成）")
        conf_blob += " " + " ".join(str(x) for x in (c.get("topic"), q, c.get("why"), c.get("owner")))
    for topic, pat in (("safety_ethics", TOPIC_PATTERNS["safety_ethics"]),
                       ("equipment", TOPIC_PATTERNS["equipment"]),
                       ("expert", TOPIC_PATTERNS["expert"])):
        if cons and not re.search(pat, conf_blob, re.I):
            bad("E_CONF_TOPIC_MISSING", "final_plan.confirmations",
                f"确认项缺少 {topic} 类（安全/伦理、设备可用性、专家确认至少各一项）")
    check("C08_risks_confirmations",
          len(risks) >= 3 and all(isinstance(r, dict) and str(r.get("trigger") or "").strip()
                                  and str(r.get("alternative") or r.get("fallback") or "").strip()
                                  for r in risks) and len(cons) >= 3,
          f"risks={len(risks)} confirmations={len(cons)}")

    # ---------------- six elements summary ----------------
    six = {
        "hypotheses_variables": bool(hyps) and bool(vars_),
        "controls": len(ctrls) >= 2,
        "equipment_materials": bool(final.get("line_items")) and any(
            isinstance(s, dict) and s.get("equipment_id") for s in steps) or bool(final.get("line_items")),
        "time_cost": bool(steps) and bool(final.get("line_items")),
        "parameter_ranges": bool(params) and all(str(psources.get(n, "")).strip() for n in params),
        "risks_exceptions": len(risks) >= 3 and len(cons) >= 1,
    }
    if not all(six.values()):
        missing = [k for k, v in six.items() if not v]
        bad("E_SIX_ELEMENTS_MISSING", "final_plan", f"六类要素缺失: {missing}")
    check("C09_six_elements", all(six.values()), six)

    # ---------------- constraints from recompute ----------------
    if not fc:
        bad("E_NO_FINAL_CALC", "calculations.json", "missing final_plan calculations; run recompute.py after writing final_plan.json")
    accepted = final.get("accepted_deviations") or []
    acc_map = {}
    for d in accepted:
        if isinstance(d, dict):
            key = str(d.get("constraint") or d.get("id") or d.get("code") or "")
            if key:
                acc_map[key] = d
    for n in (fc.get("negatives") or []):
        code = n.get("code")
        key = None
        for k in acc_map:
            if k == code or (n.get("parameter") and k.endswith(str(n["parameter"])) and code in k) or \
                    (n.get("parameter") and code in k and str(n["parameter"]) in k):
                key = k
                break
        if key is None and code == "samples_shortage" and "samples_shortage" in acc_map:
            key = "samples_shortage"
        if key is None:
            bad("E_NEGATIVE_CONSTRAINT", f"calc.final_plan.{code}", f"{n.get('detail')}；若无法避免，写入 accepted_deviations 并说明替代路径")
        elif not str(acc_map[key].get("justification") or "").strip():
            bad("E_DEVIATION_NO_JUSTIFICATION", f"accepted_deviations[{key}]", "accepted_deviation 需有 justification")
        else:
            warn("W_ACCEPTED_DEVIATION", f"accepted_deviations[{key}]", f"已接受偏差: {n.get('detail')}")
    for r in (fc.get("validation_results") or []):
        rid = r.get("id")
        if r.get("passed") is False:
            key = rid if rid in acc_map else next((k for k in acc_map if k == r.get("type")), None)
            if key is None:
                bad("E_VALIDATION_FAILED", f"validation[{rid}]",
                    f"{r.get('type')} 未通过: {r.get('detail')}（calc:final_plan.validation_results）")
            elif not str(acc_map[key].get("justification") or "").strip():
                bad("E_DEVIATION_NO_JUSTIFICATION", f"accepted_deviations[{key}]", "需 justification")
            else:
                warn("W_ACCEPTED_DEVIATION", f"accepted_deviations[{key}]", f"required validation {rid} 未通过但声明偏差")
        elif r.get("passed") is None:
            manual = final.get("manual_validations") or {}
            entry = None
            if isinstance(manual, dict):
                entry = manual.get(rid) or manual.get(str(r.get("type")))
            elif isinstance(manual, list):
                entry = next((m for m in manual if isinstance(m, dict) and (m.get("id") == rid or m.get("rule") == rid)), None)
            if entry and ((entry.get("result") or entry.get("outcome") or "").lower() in ("pass", "failed_check_ok", "verified")
                          or entry.get("passed") is True):
                warn("W_MANUAL_VALIDATION", f"validation[{rid}]", "规则无法自动判定，采用 manual_validations 的人工核验记录")
            else:
                bad("E_VALIDATION_UNVERIFIED", f"validation[{rid}]",
                    f"必需验证 {rid} ({r.get('type')}) 无法自动求值（{r.get('detail')}）：在 final_plan.manual_validations 中写 {{id, method, result:\"pass\", evidence}}")
    check("C10_constraints", not any(v["code"] in ("E_NEGATIVE_CONSTRAINT", "E_VALIDATION_FAILED",
                                                   "E_VALIDATION_UNVERIFIED") for v in violations),
          f"negatives={[n.get('code') for n in fc.get('negatives', [])]} "
          f"failed={fc.get('failed_validations')} unverified={fc.get('unverified_validations')}")

    # ---------------- revisions ----------------
    versions = revs.get("versions") or []
    if not versions:
        bad("E_REVISIONS_MISSING", "revisions.json", "revisions.json 需含 versions（每个候选版本的 verdict/reasons/constraint_failures）")
    by_pid = {}
    for v in versions:
        if not isinstance(v, dict):
            continue
        pid = str(v.get("plan_id") or v.get("id") or "")
        by_pid[pid] = v
        verdict = str(v.get("verdict") or v.get("decision") or "").lower()
        cc = cand_calc.get(pid)
        if pid not in cands:
            bad("E_REVISION_UNKNOWN_PLAN", f"revisions.versions[{pid}]", f"未知候选 {pid}")
            continue
        if not verdict:
            bad("E_REVISION_NO_VERDICT", f"revisions.versions[{pid}]", "需 verdict（viable/recommended/conditional/rejected）")
        if not (v.get("reasons") or v.get("reason")):
            bad("E_REVISION_NO_REASON", f"revisions.versions[{pid}]", "需 reasons（为什么这样判定）")
        if cc:
            hard_fail = bool(cc.get("negatives")) or bool(cc.get("failed_validations"))
            if verdict in ("viable", "recommended", "conditional", "feasible", "ok") and hard_fail:
                bad("E_REVISION_CONTRADICTS_CALC", f"revisions.versions[{pid}]",
                    f"verdict={verdict} 但重算显示约束失败: negatives={[n['code'] for n in cc['negatives']]} "
                    f"failed_rules={cc['failed_validations']}")
            if verdict in ("rejected", "infeasible", "not_viable") and not hard_fail:
                warn("W_REJECTION_WITHOUT_CONSTRAINT", f"revisions.versions[{pid}]",
                     "重算未发现约束失败；若因科学原因否决，请在 reasons 中给出可核验理由")
    missing_versions = [p for p in cands if p not in by_pid]
    if cands and missing_versions:
        bad("E_REVISION_MISSING_VERSION", "revisions.json", f"以下候选版本未给出判定: {missing_versions}")
    recommended = str(revs.get("recommended") or revs.get("recommendation") or "")
    if recommended and recommended not in cands:
        bad("E_RECOMMENDED_UNKNOWN", "revisions.recommended", f"{recommended} 不在候选中")
    if recommended in cand_calc and (cand_calc[recommended].get("negatives") or
                                     cand_calc[recommended].get("failed_validations")):
        if recommended not in acc_map:
            bad("E_RECOMMENDED_NOT_VIABLE", "revisions.recommended",
                f"推荐 {recommended} 仍有约束失败: negatives={[n['code'] for n in cand_calc[recommended]['negatives']]} "
                f"failed_rules={cand_calc[recommended]['failed_validations']}")
    if recommended and based and recommended != based:
        warn("W_RECOMMENDED_VS_BASED_ON", "revisions.recommended",
             f"recommended={recommended} 但 final_plan.based_on={based}")
    check("C11_revisions", bool(versions) and all(p in by_pid for p in cands),
          f"versions={len(versions)} recommended={recommended}")

    # ---------------- refinements (changes vs based_on must be documented) ----------------
    refs_doc = revs.get("refinements") or final.get("refinements") or []
    documented = set()
    doc_entries: dict[str, list] = {}
    for r in refs_doc:
        if isinstance(r, dict):
            for k in ("field", "fields", "changes"):
                v = r.get(k)
                if isinstance(v, str):
                    documented.add(v)
                    doc_entries.setdefault(v, []).append(r)
                elif isinstance(v, list):
                    documented.update(str(x) for x in v)
                    for x in v:
                        doc_entries.setdefault(str(x), []).append(r)
            if not str(r.get("reason") or "").strip():
                bad("E_REFINEMENT_NO_REASON", "revisions.refinements", "每条 refinement 需 reason")
            if not str(r.get("evidence") or r.get("basis") or "").strip():
                bad("E_REFINEMENT_NO_EVIDENCE", "revisions.refinements", "每条 refinement 需 evidence（calc:/anchor）")

    def _num_eq(a, b):
        try:
            return abs(float(a) - float(b)) < 1e-9
        except (TypeError, ValueError):
            return str(a) == str(b)

    def _documented(c: str) -> bool:
        for r in doc_entries.get(c, []):
            if "to" not in r:
                return True
            to = r.get("to")
            if c.startswith("parameters."):
                val = params.get(c.split(".", 1)[1])
            elif c.startswith("samples."):
                val = (final.get("samples") or {}).get(c.split(".", 1)[1])
            else:
                return True
            if not _num_eq(val, to):
                continue
            if "from" in r:
                if c.startswith("parameters."):
                    baseval = ((cands.get(based) or {}).get("parameters") or {}).get(c.split(".", 1)[1])
                elif c.startswith("samples."):
                    baseval = ((cands.get(based) or {}).get("samples") or {}).get(c.split(".", 1)[1])
                else:
                    baseval = r.get("from")
                if not _num_eq(baseval, r.get("from")):
                    continue
            return True
        return False
    if based and based in cands:
        base = cands[based]
        changed = []
        for k in sorted(set(base.get("parameters") or {}) | set(params)):
            if (base.get("parameters") or {}).get(k) != params.get(k):
                changed.append(f"parameters.{k}")
        for k in ("required", "available"):
            if (base.get("samples") or {}).get(k) != (final.get("samples") or {}).get(k):
                changed.append(f"samples.{k}")
        b_items = {it["item"]: sum(float(x.get("qty") or 0) for x in base["line_items"] if x["item"] == it["item"])
                   for it in base["line_items"]}
        f_items = {}
        for it in final.get("line_items") or []:
            f_items[it.get("item")] = f_items.get(it.get("item"), 0.0) + float(it.get("qty") or 0)
        for k in sorted(set(b_items) | set(f_items)):
            if abs(b_items.get(k, 0) - f_items.get(k, 0)) > 1e-9:
                changed.append(f"line_items[{k}].qty")
        undocumented = [c for c in changed if not _documented(c)]
        if undocumented:
            bad("E_UNDOCUMENTED_REFINEMENT", "revisions.refinements",
                f"final_plan 相对 {based} 改了但未在 refinements 说明（或记录的 from/to 与实际不符）: {undocumented}"
                "（每条含 field/from/to/reason/evidence）")
        if changed and not refs_doc:
            bad("E_NO_REFINEMENTS", "revisions.refinements", "final_plan 相对候选版本有改动，需 refinements 逐项说明")
        if not changed and not refs_doc and not str(final.get("no_change_reason") or "").strip():
            warn("W_NO_REFINEMENTS", "revisions.refinements",
                 "未给 refinements 且与候选无差异；建议写明为何无需调整（no_change_reason）")
        check("C12_refinements", not undocumented, f"changed={changed} documented={sorted(documented)}")

    # ---------------- anchors ----------------
    case_raw = jload(work / "case.json", {}) or {}
    materials_index = jload(work / "materials_index.json", []) or []
    mat_texts = {}
    for m in materials_index:
        tf = work / "materials" / m["text_file"]
        if tf.is_file():
            mat_texts[m["source_path"]] = tf.read_text(encoding="utf-8", errors="replace")
    sources = (contracts or {}).get("sources") or []
    source_ids = set()
    for s in sources:
        if isinstance(s, dict):
            for k in ("id", "source_id", "name", "path"):
                if s.get(k):
                    source_ids.add(str(s[k]))
                    source_ids.add(Path(str(s[k])).name)
        elif isinstance(s, str):
            source_ids.add(s)
            source_ids.add(Path(s).name)
    case_text = json.dumps(case_raw, ensure_ascii=False)

    def norm_ws(s):
        return re.sub(r"\s+", " ", s or "").strip()

    evidence_items = []

    def resolve_anchor(ref: str, where: str, quote: str | None = None):
        ref = ref.strip()
        ok = False
        kind = ""
        resolved = None
        if ref.lower().startswith(("calc:", "calculation:")):
            kind = "calc"
            path = ref.split(":", 1)[1].strip()
            resolved, ok = resolve_path(calc or {}, path)
        elif ref.lower().startswith("case.json"):
            kind = "case.json"
            path = ref.split("#", 1)[1] if "#" in ref else ""
            resolved, ok = resolve_path(case_raw, path)
        elif ref.lower().startswith(("source:", "src:")):
            kind = "source"
            sid = ref.split(":", 1)[1].strip()
            ok = sid in source_ids or any(sid in k for k in mat_texts)
        else:
            # source id or material path/name
            if ref in source_ids or any(ref == k or ref == Path(k).name for k in mat_texts):
                kind = "source"
                ok = True
            elif ref.lower() in {str(s.get("id", "")).lower() for s in sources if isinstance(s, dict)}:
                kind = "source"
                ok = True
        if not ok:
            bad("E_UNKNOWN_ANCHOR", where, f"锚点 {ref!r} 无法解析（支持 case.json#路径 / calc:路径 / 来源 id / 材料路径）")
        else:
            if quote:
                q = norm_ws(quote)
                hay = norm_ws(case_text if kind == "case.json" else "\n".join(mat_texts.values()))
                if q and q not in hay and q not in norm_ws(json.dumps(resolved, ensure_ascii=False) if resolved is not None else ""):
                    bad("E_QUOTE_NOT_IN_SOURCE", where, f"引文不是来源原文: {quote!r}")
                    ok = False
        evidence_items.append({"where": where, "anchor": ref, "kind": kind, "resolved": ok,
                               "value_preview": (json.dumps(resolved, ensure_ascii=False)[:160]
                                                 if resolved is not None else ""),
                               "quote": quote or ""})
        return ok

    anchors = collect_anchors(final, "final_plan") + collect_anchors(revs, "revisions")
    n_ok = 0
    for where, ref in anchors:
        if resolve_anchor(ref, where):
            n_ok += 1
    # hypotheses basis mandatory resolution
    for h in hyps:
        if isinstance(h, dict) and str(h.get("basis") or "").strip():
            b = str(h["basis"]).strip()
            if not any(e["where"].startswith("final_plan.hypotheses") and e["anchor"] == b and e["resolved"]
                       for e in evidence_items):
                bad("E_HYPOTHESIS_BASIS_UNRESOLVED", f"hypotheses[{h.get('id')}]", f"basis {b!r} 无法解析")
    if n_ok < 3:
        bad("E_TOO_FEW_ANCHORS", "final_plan", f"至少 3 个可解析锚点（case.json#/calc:/来源 id）；当前 {n_ok}")
    check("C13_anchors", n_ok >= 3, f"{n_ok}/{len(anchors)} anchors resolved")

    # ---------------- final status ----------------
    status = "PASS" if not violations else "FAIL"
    validation = {
        "case_id": (brief or {}).get("case_id") or (contracts or {}).get("case_id") or "case",
        "status": status, "generated_by": "validate_plan.py",
        "final_plan_based_on": based, "recommended": recommended,
        "checks": checks, "violations": violations, "warnings": warnings,
        "six_elements": six,
        "inputs_sha256": {
            "final_plan": hashlib.sha256((work / "final_plan.json").read_bytes()).hexdigest()
            if (work / "final_plan.json").is_file() else "",
            "revisions": hashlib.sha256((work / "revisions.json").read_bytes()).hexdigest()
            if (work / "revisions.json").is_file() else "",
            "calculations": hashlib.sha256((work / "calculations.json").read_bytes()).hexdigest()
            if (work / "calculations.json").is_file() else "",
        },
        "stats": {
            "hypotheses": len(hyps), "variables": len(vars_), "controls": len(ctrls),
            "parameters": len(params), "steps": len(steps),
            "line_items": len(final.get("line_items") or []),
            "decision_criteria": len(dcs), "risks": len(risks), "confirmations": len(cons),
            "cost_total": fc.get("cost_total"), "budget_limit": fc.get("budget_limit"),
            "duration_days": fc.get("duration_days"), "critical_path_days": fc.get("critical_path_days"),
            "lead_time_max_days": fc.get("lead_time_max_days"),
            "booking_wait_days": fc.get("booking_wait_days"),
            "approval_lead_days": fc.get("approval_lead_days"),
            "samples": fc.get("samples"), "window_days": fc.get("window_days"),
            "final_negatives": [n.get("code") for n in (fc.get("negatives") or [])],
            "final_failed_validations": fc.get("failed_validations") or [],
            "final_unverified_validations": fc.get("unverified_validations") or [],
            "anchors_resolved": n_ok, "anchors_total": len(anchors),
            "versions": len(versions), "recommended": recommended,
        },
    }
    evidence = {
        "case_id": validation["case_id"], "generated_by": "validate_plan.py",
        "anchors": evidence_items,
        "sources": {"declared_sources": sources,
                    "materials": [{"source_path": m["source_path"], "sha256": m["sha256"],
                                   "chars": m["chars"], "backend": m["backend"]} for m in materials_index]},
        "contract_refs": {
            "price_contracts": [{"item": p["item"], "unit_price": p["unit_price"],
                                 "lead_time_days": p["lead_time_days"], "ref": p["source_ref"]}
                                for p in (contracts or {}).get("price_contracts", [])],
            "resources": [{"equipment_id": r["equipment_id"], "status": r["status"],
                           "booking_wait_days": r["booking_wait_days"], "limits": r["limits"],
                           "ref": r["source_ref"]} for r in (contracts or {}).get("resources", [])],
            "parameter_domains": (contracts or {}).get("parameter_domains", []),
            "required_validation": [{"id": v["id"], "type": v["type"], "limit": v["limit"],
                                     "parameter": v["parameter"], "ref": v["source_ref"]}
                                    for v in (contracts or {}).get("required_validation", [])],
            "budget": (contracts or {}).get("budget"),
            "deadline": (contracts or {}).get("deadline"),
        },
        "recompute_ref": "calculations.json",
    }
    (work / "validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=1),
                                          encoding="utf-8")
    (work / "evidence.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=1),
                                        encoding="utf-8")

    # ---------------- audit report ----------------
    L = [f"# Audit report — {validation['case_id']} (experimental plan generation & refinement)", ""]
    L.append(f"- status: **{status}** (violations {len(violations)}, warnings {len(warnings)})")
    st = validation["stats"]
    L.append(f"- final plan: based_on={based or '—'} recommended={recommended or '—'} | cost "
             f"{st['cost_total']} / {st['budget_limit']} {fc.get('currency','')} | duration {st['duration_days']} d "
             f"(critical path {st['critical_path_days']} + lead {st['lead_time_max_days']} / approval "
             f"{st['approval_lead_days']} + booking {st['booking_wait_days']}) / window {st['window_days']} d")
    L.append(f"- six elements: {six}")
    L.append(f"- elements: hyps={st['hypotheses']} vars={st['variables']} controls={st['controls']} "
             f"steps={st['steps']} decision_criteria={st['decision_criteria']} risks={st['risks']} "
             f"confirmations={st['confirmations']} line_items={st['line_items']}")
    L.append("")
    L.append("## Candidate versions (recomputed)")
    L.append("")
    L.append("| plan | version | cost | budget ok | duration d | time ok | samples req/avail | negatives | failed validations | viable | revisions verdict |")
    L.append("|---|---|---:|---|---:|---|---|---|---|---|---|")
    for pid, cc in cand_calc.items():
        vv = by_pid.get(pid, {})
        L.append(f"| {pid} | {cands.get(pid, {}).get('version', '')} | {cc.get('cost_total'):g} | "
                 f"{cc.get('budget_within')} | {cc.get('duration_days'):g} | {cc.get('time_within')} | "
                 f"{cc.get('samples', {}).get('required')}/{cc.get('samples', {}).get('available')} | "
                 f"{[n['code'] for n in cc.get('negatives', [])]} | {cc.get('failed_validations')} | "
                 f"{cc.get('viable')} | {vv.get('verdict', '—')} |")
    L.append("")
    L.append("## Required validations (final plan)")
    L.append("")
    L.append("| id | type | param | limit | computed | passed | detail |")
    L.append("|---|---|---|---:|---:|---|---|")
    for r in fc.get("validation_results", []):
        L.append(f"| {r.get('id')} | {r.get('type')} | {r.get('parameter', '')} | {r.get('limit')} | "
                 f"{r.get('computed')} | {r.get('passed')} | {str(r.get('detail'))[:80]} |")
    L.append("")
    L.append("## Checks")
    L.append("")
    L.append("| check | ok | detail |")
    L.append("|---|---|---|")
    for c in checks:
        L.append(f"| {c['id']} | {'PASS' if c['ok'] else 'FAIL'} | {str(c['detail'])[:120]} |")
    L.append("")
    if violations:
        L.append("## Violations (must fix)")
        L.append("")
        for v in violations:
            L.append(f"- **{v['code']}** @ {v['where']}: {v['message']}")
        L.append("")
    if warnings:
        L.append("## Warnings")
        L.append("")
        for w in warnings:
            L.append(f"- **{w['code']}** @ {w['where']}: {w['message']}")
        L.append("")
    (work / "audit_report.md").write_text("\n".join(L), encoding="utf-8")
    if not a.quiet:
        print(f"VALIDATION {status}: {len(violations)} violations, {len(warnings)} warnings | "
              f"cost={fc.get('cost_total')} dur={fc.get('duration_days')}d samples={fc.get('samples')} "
              f"six={all(six.values())} anchors={n_ok}/{len(anchors)}")
        for v in violations:
            print(f"  VIOLATION {v['code']} @ {v['where']}: {v['message']}")
        for w in warnings:
            print(f"  warning   {w['code']} @ {w['where']}: {w['message']}")
        print("wrote", work / "validation.json", "|", work / "evidence.json", "|", work / "audit_report.md")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
