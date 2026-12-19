#!/usr/bin/env python3
"""Assemble the experimental-design deliverables: design_report.md, design_plan.json,
comparison.json, calculations.json, risks.json, confirmations.json, evidence.json,
checklist.json, result.json (+ output_contract mapped files)."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import read_json, write_json, write_text  # noqa: E402
from validate_design import collect_refs, run_validation  # noqa: E402


def md(s):
    return str(s if s is not None else "").replace("|", "\\|").replace("\n", " ").strip()


def table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for r in rows:
        out.append("| " + " | ".join(md(x) for x in r) + " |")
    return "\n".join(out)


def fmt(x, digits=2):
    if x is None:
        return "n/a"
    if isinstance(x, float):
        return f"{x:.{digits}f}".rstrip("0").rstrip(".")
    return str(x)


def render_report(cid, di, review, calcs, validation, status, doc_index):
    di = di or {}
    review = review or {}
    calcs = calcs or {}
    calc_by_id = {str(p.get("plan_id")): p for p in (calcs.get("plans") or [])}
    rec_id = str(review.get("recommended_plan") or "")
    rec = calc_by_id.get(rec_id, {})
    checks = rec.get("checks", {})
    L = []
    L.append(f"# 实验方案设计报告：{md(review.get('testable_question') or di.get('objective') or '(未填写)')}")
    L.append("")
    L.append(f"- **case_id**：`{cid}`　**状态**：`{status}`　**生成**：{datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}")
    L.append(f"- **推荐方案**：`{rec_id}`（重算判定：**{rec.get('verdict', 'n/a')}**）；"
             f"候选 {len(calc_by_id)} 个；输入材料 {len(doc_index.get('files') or [])} 个文档 / {doc_index.get('n_blocks', 0)} 块。")
    L.append("- 本报告数字全部来自 `design_input.json` 与 `calculations.json` 的确定性重算；方案未写明的约束记为缺失/条件，不默认满足。")
    L.append("")

    L.append("## 摘要（结论先行）")
    L.append("")
    just = review.get("justification") or {}
    L.append(f"- **为什么推荐 {rec_id}**：{md(just.get('why'))}")
    for t in just.get("tradeoffs") or []:
        L.append(f"- 取舍：{md(t)}")
    if rec.get("blockers"):
        L.append("- **需解决的阻断项**：" + "；".join(f"`{b['code']}` {md(b['msg'])}" for b in rec["blockers"]))
    if rec.get("conditions"):
        L.append("- **有条件前置项**：" + "；".join(f"`{c['code']}` {md(c['msg'])}" for c in rec["conditions"]))
    for pid, p in calc_by_id.items():
        L.append(f"- `{pid}`：{p.get('verdict')}" +
                 (f"（阻断 {len(p.get('blockers') or [])}，条件 {len(p.get('conditions') or [])}）" if p.get("blockers") or p.get("conditions") else ""))
    L.append("")

    L.append("## 1. 研究目标与可检验问题")
    L.append("")
    L.append(f"- **研究目标**：{md(review.get('objective') or di.get('objective'))}")
    L.append(f"- **可检验问题**：{md(review.get('testable_question'))}")
    hyp = review.get("hypothesis") or {}
    if hyp:
        L.append("")
        L.append(table(["假设要素", "内容"], [
            ["H1（statement）", hyp.get("statement")], ["零假设（null）", hyp.get("null")],
            ["备择假设（alternative）", hyp.get("alternative")], ["可证否条件（falsification）", hyp.get("falsification")],
        ]))
    L.append("")

    L.append("## 2. 变量、对照与设计结构")
    L.append("")
    var = review.get("variables") or {}
    rows = []
    for v in var.get("independent") or []:
        if isinstance(v, dict):
            rows.append(["自变量", v.get("name"), json.dumps(v.get("levels"), ensure_ascii=False), v.get("unit") or ""])
    for v in var.get("dependent") or []:
        if isinstance(v, dict):
            rows.append(["因变量", v.get("name"), json.dumps(v.get("metric") or v.get("how_measured"), ensure_ascii=False), v.get("unit") or ""])
    for v in var.get("controlled") or []:
        if isinstance(v, dict):
            rows.append(["控制变量", v.get("name"), json.dumps(v.get("how"), ensure_ascii=False), ""])
    if rows:
        L.append(table(["类别", "变量", "水平/指标/控制方式", "单位"], rows))
        L.append("")
    L.append(f"- **随机化**：{md(var.get('randomization'))}")
    L.append(f"- **盲法**：{md(var.get('blinding'))}")
    if var.get("blocking"):
        L.append(f"- **区组/批次**：{md(var.get('blocking'))}")
    L.append("")
    ctrls = review.get("controls") or []
    if ctrls:
        L.append("**对照组**：")
        L.append("")
        L.append(table(["名称", "角色", "n/组", "说明"],
                       [[c.get("name"), c.get("role"), c.get("n_per_group"), c.get("description")]
                        for c in ctrls if isinstance(c, dict)]))
        L.append("")

    L.append("## 3. 候选方案对比（确定性重算）")
    L.append("")
    rows = []
    for pid, p in calc_by_id.items():
        c = p.get("checks", {})
        b = c.get("budget", {})
        t = c.get("timeline", {})
        s = c.get("samples", {})
        pw = c.get("power", {})
        pa = c.get("parameters", {})
        fails = [v["rule_id"] for v in c.get("validations", []) if v.get("status") == "fail"]
        rows.append([pid, p.get("verdict"),
                     f"{fmt(b.get('total'))}/{fmt(b.get('limit'))}",
                     f"{fmt(t.get('total_days'))}/{fmt(t.get('allowed_days'))}",
                     f"{fmt(s.get('required'))}/{fmt(s.get('available'))}",
                     fmt(pw.get("achieved_power")),
                     "pass" if pa.get("all_pass") else ("fail" if pa.get("failed") else "n/a"),
                     ",".join(fails) or "-",
                     "；".join(x["code"] for x in p.get("blockers") or []) or "-",
                     "；".join(x["code"] for x in p.get("conditions") or []) or "-"])
    L.append(table(["方案", "判定", "预算(总/限)", "工期(总/限)", "样本(需/可)", "功效", "参数域", "未过校验", "阻断", "条件"], rows))
    L.append("")
    matrix = just.get("comparison_matrix") or []
    if matrix:
        L.append("**对比矩阵（评审维度）**：")
        L.append("")
        cand_ids = list(calc_by_id.keys())
        L.append(table(["维度"] + cand_ids,
                       [[r.get("criterion")] + [r.get(pid) for pid in cand_ids] for r in matrix if isinstance(r, dict)]))
        L.append("")
    pv = review.get("plan_verdicts") or []
    if pv:
        L.append("**逐方案判定与理由**：")
        L.append("")
        for item in pv:
            if not isinstance(item, dict):
                continue
            pid = item.get("plan_id")
            L.append(f"- `{pid}` → **{item.get('verdict')}**"
                     + ("；阻断：" + "；".join(md(x) for x in item.get("blocking_reasons") or []) if item.get("blocking_reasons") else "")
                     + ("；条件：" + "；".join(md(x) for x in item.get("conditions") or []) if item.get("conditions") else "")
                     + (f"；覆盖理由：{md(item.get('override_reason'))}" if item.get("override_reason") else ""))
        L.append("")

    L.append("## 4. 推荐方案与执行步骤")
    L.append("")
    steps = review.get("steps") or []
    if steps:
        L.append(table(["#", "步骤", "操作", "参数/条件", "时长/依赖"],
                       [[s.get("n") or i + 1, s.get("name") or s.get("step"), s.get("action") or s.get("details"),
                         s.get("parameters") or s.get("condition") or "", s.get("duration_days") or s.get("timing") or ""]
                        for i, s in enumerate(steps) if isinstance(s, dict)]))
        L.append("")
    L.append("**推荐方案的重算参数**：")
    L.append("")
    dchk = checks.get("design", {})
    L.append(f"- 条件数：{fmt(dchk.get('conditions'))}；每组重复：{fmt(dchk.get('replicates_per_group'))}；"
             f"区组：{fmt(dchk.get('blocks'))}；总样本需求：{fmt(dchk.get('samples_required'))}")
    pr = checks.get("parameters", {}).get("domains") or []
    if pr:
        L.append("")
        L.append(table(["参数", "取值", "域", "判定"],
                       [[r.get("parameter"), r.get("value"),
                         (f"[{r.get('min')}, {r.get('max')}]" if r.get("min") is not None or r.get("max") is not None else f"allowed={r.get('allowed')}"),
                         r.get("status")] for r in pr]))
        L.append("")
    eq = checks.get("equipment") or []
    if eq:
        L.append(table(["设备/资源", "状态", "预约等待(d)", "采购/货期(d)"],
                       [[e.get("equipment_id"), e.get("status"), fmt(e.get("booking_wait_days")), fmt(e.get("lead_time_days"))]
                        for e in eq]))
        L.append("")

    L.append("## 5. 预算、工期、样本量与功效的重算")
    L.append("")
    b = checks.get("budget", {})
    if b:
        L.append(f"- **预算**：小计 {fmt(b.get('subtotal'))} × (1 + overhead {fmt(b.get('overhead_rate'))}) = "
                 f"**{fmt(b.get('total'))}** {b.get('currency') or ''}；上限 {fmt(b.get('limit'))}；差额 {fmt(b.get('delta'))}；"
                 f"口径：{b.get('cost_basis')}；判定：{'满足' if b.get('within') else ('未定价/未知' if b.get('within') is None else '超预算')}。")
        if b.get("incomplete_items"):
            L.append(f"- 未完整定价的条目：{json.dumps(b['incomplete_items'], ensure_ascii=False)}")
        if b.get("priced_items"):
            L.append("")
            L.append(table(["条目", "数量", "单价", "小计", "货期(d)"],
                           [[it.get("item"), fmt(it.get("qty")), fmt(it.get("unit_price")), fmt(it.get("line_total")), fmt(it.get("lead_time_days"))]
                            for it in b["priced_items"]]))
            L.append("")
    t = checks.get("timeline", {})
    if t:
        L.append(f"- **工期**：{md(t.get('total_days_formula') or 'n/a')}；允许 {fmt(t.get('allowed_days'))} d；"
                 f"余量 {fmt(t.get('slack_days'))} d；判定：{'满足' if t.get('within') else ('未知' if t.get('within') is None else '超期')}。")
        if t.get("critical_path"):
            L.append(f"- 关键路径：{' → '.join(t['critical_path'])}")
    s = checks.get("samples", {})
    if s:
        L.append(f"- **样本**：需求 {fmt(s.get('required'))}，可得 {fmt(s.get('available'))}；差 {fmt(s.get('delta'))}；"
                 f"判定：{'充足' if s.get('sufficient') else ('未知' if s.get('sufficient') is None else '不足')}。")
    pw = checks.get("power", {})
    if pw:
        L.append(f"- **功效/样本量**（两组均值比较，α={fmt(pw.get('alpha'))}，目标功效={fmt(pw.get('target_power'))}，"
                 f"脱落率={fmt(pw.get('dropout_rate'))}）：每组需要 {fmt(pw.get('required_n_per_group'))}"
                 f"（脱落校正后 {fmt(pw.get('required_n_per_group_dropout_adjusted'))}），总需 {fmt(pw.get('required_total'))}；"
                 f"本方案每组 {fmt(pw.get('n_per_group_used'))}，达到功效 {fmt(pw.get('achieved_power'), 3)}；"
                 f"判定：{'满足' if pw.get('adequate') else ('未知' if pw.get('adequate') is None else '不足')}。")
        if pw.get("effect_size"):
            L.append(f"- 效应量输入：{json.dumps(pw['effect_size'], ensure_ascii=False)}（来自 design_requirements.effect_size）")
        if pw.get("note"):
            L.append(f"- 说明：{pw.get('note')}")
    L.append("")
    L.append("**必需验证规则（推荐方案）**：")
    L.append("")
    vr = checks.get("validations") or []
    if vr:
        L.append(table(["规则", "类型", "实际值", "阈值", "结果", "原文要求"],
                       [[v.get("rule_id"), v.get("kind"), fmt(v.get("actual"), 4), fmt(v.get("target"), 4), v.get("status"), v.get("text")]
                        for v in vr]))
        L.append("")
        cvi = {str(x.get("rule_id")): x for x in (review.get("custom_validation") or []) if isinstance(x, dict)}
        for rid, item in cvi.items():
            L.append(f"- 自定义验证 `{rid}`：pass={item.get('pass')}；actual={md(item.get('actual'))}；note={md(item.get('note'))}")
    L.append("")

    L.append("## 6. 判读标准与决策规则")
    L.append("")
    dcs = review.get("decision_criteria") or []
    if dcs:
        L.append(table(["指标", "判定阈值", "时间点", "达到时动作", "未达到时动作"],
                       [[c.get("metric"), c.get("threshold"), c.get("timepoint") or "",
                         c.get("action_if_met") or c.get("action"), c.get("action_if_not_met")]
                        for c in dcs if isinstance(c, dict)]))
    else:
        L.append("- （未填写 decision_criteria）")
    L.append("")

    L.append("## 7. 风险、异常处置与安全边界")
    L.append("")
    risks = review.get("risks") or []
    if risks:
        L.append(table(["方案", "风险", "严重度", "触发条件", "缓解", "降级/替代", "升级/负责人"],
                       [[r.get("plan_id"), r.get("risk"), r.get("severity"), r.get("trigger"), r.get("mitigation"),
                         r.get("fallback"), r.get("escalation") or ""] for r in risks if isinstance(r, dict)]))
    else:
        L.append("- （未登记风险表）")
    L.append("")
    safety = review.get("safety") or {}
    if safety:
        L.append("**安全边界**：")
        L.append("")
        L.append(table(["项", "内容"], [
            ["危害（hazards）", "；".join(str(x) for x in safety.get("hazards") or []) or "（无/未列出）"],
            ["安全措施（safety_measures）", "；".join(str(x) for x in safety.get("safety_measures") or []) or "（无/未列出）"],
            ["培训/资质（requires_training）", "；".join(str(x) for x in safety.get("requires_training") or []) or "（无/未列出）"],
            ["专家确认（expert_confirmation）", "；".join(str(x) for x in safety.get("expert_confirmation") or []) or "（无/未列出）"],
        ]))
        L.append("")

    L.append("## 8. 确认项（不把未经确认的建议写成已批准事实）")
    L.append("")
    confs = review.get("confirmations") or []
    if confs:
        L.append(table(["确认项", "为什么", "谁确认", "状态", "关联条件"],
                       [[c.get("item"), c.get("why"), c.get("who"), c.get("status") or "needed", c.get("condition_code") or ""]
                        for c in confs if isinstance(c, dict)]))
    else:
        L.append("- （未填写 confirmations）")
    L.append("")
    eth = checks.get("ethics") or {}
    if eth:
        L.append(f"- 伦理/安全审批：required={eth.get('required')}，status={eth.get('status')}，计入工期 {fmt(eth.get('approval_days'))} d。")
    L.append("")

    L.append("## 9. 依据、缺失与局限")
    L.append("")
    if review.get("missing_info"):
        L.append("**缺失信息**：")
        for x in review.get("missing_info") or []:
            L.append(f"- {md(x)}")
        L.append("")
    if review.get("limitations"):
        L.append("**局限**：")
        for x in review.get("limitations") or []:
            L.append(f"- {md(x)}")
        L.append("")
    if di.get("assumptions"):
        L.append("**假设**：")
        for x in di.get("assumptions") or []:
            L.append(f"- {md(x)}")
        L.append("")
    L.append(f"**证据与来源引用**：`design_input.json` 与 `design_review.json` 中的 source_ref 全部经校验器解析"
             f"（见 `evidence.json`）；共有 {len(collect_refs(di)) + len(collect_refs(review))} 条引用。")
    L.append("")
    L.append("## 10. 运行状态与校验")
    L.append("")
    L.append(f"- 校验门禁：ok={validation.get('ok')}，errors={len(validation.get('errors') or [])}，"
             f"warnings={len(validation.get('warnings') or [])}；推荐判定={validation.get('recommended_verdict')}。")
    rn = review.get("run_notes") or {}
    if rn:
        L.append(f"- run_notes：`{md(json.dumps(rn, ensure_ascii=False))}`")
    if validation.get("errors"):
        L.append("")
        L.append("**未通过项（交付前应修复；本报告如实保留）**：")
        for e in validation["errors"]:
            L.append(f"- `{e['code']}` [{e.get('where')}] {md(e['msg'])}")
    if validation.get("warnings"):
        L.append("")
        L.append("**警告**：")
        for w in validation["warnings"]:
            L.append(f"- `{w['code']}` [{w.get('where')}] {md(w['msg'])}")
    L.append("")
    return "\n".join(L) + "\n"


def build_checklist(di, review, calcs, validation):
    calc_by_id = {str(p.get("plan_id")): p for p in (calcs.get("plans") or [])}
    rec = calc_by_id.get(str((review or {}).get("recommended_plan") or ""), {})
    c = rec.get("checks", {})
    rows = []

    def add(name, status, summary):
        rows.append({"constraint": name, "status": status, "summary": summary})

    var = (review or {}).get("variables") or {}
    add("假设与变量", "covered" if (review.get("hypothesis") and var.get("independent") and var.get("dependent")) else "gap",
        "hypothesis + independent/dependent/controlled variables; randomization/blinding recorded")
    ctrls = (review or {}).get("controls") or []
    add("对照", "covered" if len(ctrls) >= 2 else ("gap" if not ctrls else "unknown"),
        f"{len(ctrls)} control groups: {[x.get('role') for x in ctrls if isinstance(x, dict)]}")
    eq = c.get("equipment") or []
    if not eq:
        add("设备与材料", "unknown", "no equipment/items in contract for the recommended plan")
    else:
        bad = [e for e in eq if e.get("status") in ("missing", "not_in_contract", "not_specified", "unknown")]
        add("设备与材料", "gap" if bad else "covered",
            f"equipment statuses: {[(e.get('equipment_id'), e.get('status')) for e in eq]}; "
            f"items priced={len(c.get('budget', {}).get('priced_items') or [])}, incomplete={len(c.get('budget', {}).get('incomplete_items') or [])}")
    tl = c.get("timeline", {})
    bd = c.get("budget", {})
    if tl.get("within") is None or bd.get("within") is None:
        add("时间与成本", "unknown", f"timeline within={tl.get('within')}, budget within={bd.get('within')}")
    elif tl.get("within") and bd.get("within"):
        add("时间与成本", "covered", f"timeline {tl.get('total_days')}/{tl.get('allowed_days')} d; budget {bd.get('total')}/{bd.get('limit')}")
    else:
        add("时间与成本", "gap", f"timeline within={tl.get('within')}, budget within={bd.get('within')}")
    pa = c.get("parameters", {})
    add("参数范围", "covered" if pa.get("all_pass") and not pa.get("not_specified") else
        ("unknown" if not pa.get("failed") else "gap"),
        f"failed={pa.get('failed')}, not_specified={pa.get('not_specified')}")
    risks = (review or {}).get("risks") or []
    add("风险与异常", "covered" if len(risks) >= 2 and all(str(r.get("fallback") or "").strip() for r in risks if isinstance(r, dict)) else
        ("gap" if not risks else "unknown"), f"{len(risks)} risks registered; fallback/trigger/mitigation fields")
    safety = (review or {}).get("safety") or {}
    eth = c.get("ethics") or {}
    add("伦理与安全", "covered" if safety and (not eth.get("required") or any("ethic" in str(x).lower() or "伦理" in str(x) or "审批" in str(x)
                                                                              for x in ((c2.get("item") or "") + (c2.get("why") or "")
                                                                                        for c2 in (review or {}).get("confirmations") or [] if isinstance(c2, dict)))) else
        ("unknown" if not eth.get("required") else "gap"),
        f"ethics required={eth.get('required')}, status={eth.get('status')}; safety keys={list(safety.keys())}")
    required = (di or {}).get("required_validation") or []
    vres = c.get("validations") or []
    add("必需验证", "covered" if required and all(v.get("status") in ("pass", "manual") or v.get("pass") for v in vres) else
        ("unknown" if not required else "gap"), f"{sum(1 for v in vres if v.get('status') == 'pass')}/{len(vres)} pass")
    return {"case_id": (di or {}).get("case_id"), "constraints": rows,
            "validation": {"ok": validation.get("ok"), "n_errors": len(validation.get("errors") or []),
                           "n_warnings": len(validation.get("warnings") or [])}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    a = ap.parse_args()
    work, out = Path(a.work), Path(a.output)
    out.mkdir(parents=True, exist_ok=True)
    manifest = read_json(work / "input_manifest.json", {}) or {}
    di = read_json(work / "design_input.json", {}) or {}
    review = read_json(work / "design_review.json", {}) or {}
    calcs = read_json(work / "calculations.json", {}) or {}
    doc_index = read_json(work / "doc_index.json", {}) or {}
    validation = run_validation(work)
    cid = manifest.get("case_id") or di.get("case_id") or "unknown"
    if not (di.get("candidates") or []):
        status = "failed"
    elif validation.get("ok"):
        status = "ok"
    else:
        status = "partial"
    if (review.get("run_notes") or {}).get("partial") and status == "ok":
        status = "partial"

    report = render_report(cid, di, review, calcs, validation, status, doc_index)
    calc_by_id = {str(p.get("plan_id")): p for p in (calcs.get("plans") or [])}
    rec_id = str(review.get("recommended_plan") or "")
    rec = calc_by_id.get(rec_id, {})

    design_plan = {
        "case_id": cid, "objective": review.get("objective") or di.get("objective"),
        "testable_question": review.get("testable_question"), "hypothesis": review.get("hypothesis"),
        "variables": review.get("variables"), "controls": review.get("controls"),
        "recommended_plan": rec_id, "recommended_label": rec.get("label"),
        "recommended_verdict": rec.get("verdict"),
        "steps": review.get("steps"), "decision_criteria": review.get("decision_criteria"),
        "parameters": (rec.get("checks", {}).get("parameters") or {}).get("domains"),
        "resources": (rec.get("checks", {}).get("equipment") or []),
        "design_structure": (rec.get("checks", {}).get("design") or {}),
        "assumptions": di.get("assumptions") or [],
        "missing_info": review.get("missing_info") or [],
        "limitations": review.get("limitations") or [],
    }
    comparison_doc = {
        "case_id": cid, "recommended_plan": rec_id,
        "candidates": [{
            "plan_id": pid, "label": p.get("label"), "verdict": p.get("verdict"),
            "blockers": p.get("blockers") or [], "conditions": p.get("conditions") or [],
            "budget": {k: p.get("checks", {}).get("budget", {}).get(k) for k in ("total", "limit", "within", "currency", "delta")},
            "timeline": {k: p.get("checks", {}).get("timeline", {}).get(k) for k in ("critical_path_days", "procurement_wait_days",
                                                                                    "booking_wait_days_used", "ethics_approval_days",
                                                                                    "total_days", "allowed_days", "within", "slack_days")},
            "samples": {k: p.get("checks", {}).get("samples", {}).get(k) for k in ("required", "available", "sufficient")},
            "power": {k: p.get("checks", {}).get("power", {}).get(k) for k in ("required_n_per_group", "required_total",
                                                                               "achieved_power", "adequate", "target_power")},
            "parameters": p.get("checks", {}).get("parameters"),
            "validations": p.get("checks", {}).get("validations"),
            "controls": p.get("checks", {}).get("controls"),
            "ethics": p.get("checks", {}).get("ethics"),
        } for pid, p in calc_by_id.items()],
        "review_verdicts": review.get("plan_verdicts") or [],
        "recommendation_basis": review.get("justification") or {},
    }
    risks_doc = {"case_id": cid, "risks": review.get("risks") or [], "safety": review.get("safety") or {},
                 "high_severity_without_fallback": [
                     r.get("risk") for r in (review.get("risks") or [])
                     if isinstance(r, dict) and str(r.get("severity", "")).lower() == "high" and not str(r.get("fallback") or "").strip()]}
    confirmations_doc = {"case_id": cid, "confirmations": review.get("confirmations") or [],
                         "missing_info": review.get("missing_info") or [],
                         "recommended_conditions": rec.get("conditions") or [],
                         "recommended_blockers": rec.get("blockers") or []}
    refs = []
    for where, ref in collect_refs(di, "design_input") + collect_refs(review, "design_review"):
        refs.append({"where": where, "ref": ref})
    evidence_doc = {"case_id": cid, "sources": [{"id": s.get("id"), "path": s.get("path"), "kind": s.get("kind"),
                                                 "blocks": s.get("blocks")} for s in (di.get("sources") or []) if isinstance(s, dict)],
                    "documents": doc_index.get("files") or [], "material_errors": doc_index.get("errors") or [],
                    "refs": refs, "n_refs": len(refs)}
    checklist_doc = build_checklist(di, review, calcs, validation)
    calcs_out = dict(calcs)
    calcs_out["case_id"] = cid
    calcs_out["validation_ok"] = validation.get("ok")

    write_text(out / "design_report.md", report)
    write_json(out / "design_plan.json", design_plan)
    write_json(out / "comparison.json", comparison_doc)
    write_json(out / "calculations.json", calcs_out)
    write_json(out / "risks.json", risks_doc)
    write_json(out / "confirmations.json", confirmations_doc)
    write_json(out / "evidence.json", evidence_doc)
    write_json(out / "checklist.json", checklist_doc)

    result = {
        "case_id": cid, "status": status,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "summary": (f"recommended {rec_id} ({rec.get('verdict')}); {len(calc_by_id)} candidates; "
                    f"{len(review.get('confirmations') or [])} confirmations; {len(review.get('risks') or [])} risks; "
                    f"validation_ok={validation.get('ok')}"),
        "recommended_plan": rec_id, "recommended_verdict": rec.get("verdict"),
        "objective": design_plan["objective"], "testable_question": design_plan["testable_question"],
        "hypothesis": review.get("hypothesis"),
        "variables": design_plan["variables"], "controls": design_plan["controls"],
        "plan_verdicts": review.get("plan_verdicts") or [],
        "candidate_summary": comparison_doc["candidates"],
        "key_calculations": {
            "budget": {k: (rec.get("checks", {}).get("budget", {}) or {}).get(k) for k in ("total", "limit", "within", "currency", "delta")},
            "timeline": {k: (rec.get("checks", {}).get("timeline", {}) or {}).get(k) for k in ("total_days", "allowed_days", "within", "slack_days",
                                                                                            "critical_path_days", "procurement_wait_days",
                                                                                            "booking_wait_days_used", "ethics_approval_days")},
            "samples": {k: (rec.get("checks", {}).get("samples", {}) or {}).get(k) for k in ("required", "available", "sufficient")},
            "power": {k: (rec.get("checks", {}).get("power", {}) or {}).get(k) for k in ("required_n_per_group", "required_n_per_group_dropout_adjusted",
                                                                                       "required_total", "achieved_power", "adequate")},
            "validations": (rec.get("checks", {}).get("validations") or []),
        },
        "design_plan": {"steps_count": len(review.get("steps") or []),
                        "decision_criteria_count": len(review.get("decision_criteria") or [])},
        "risks": risks_doc["risks"], "safety": risks_doc["safety"],
        "confirmations": review.get("confirmations") or [],
        "missing_info": review.get("missing_info") or [],
        "limitations": review.get("limitations") or [],
        "sources": evidence_doc["sources"],
        "validation": {"ok": validation.get("ok"), "n_errors": len(validation.get("errors") or []),
                       "n_warnings": len(validation.get("warnings") or []),
                       "errors": validation.get("errors") or []},
        "run": {"case_id": cid, "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "n_candidates": len(calc_by_id), "n_documents": len(doc_index.get("files") or []),
                "n_blocks": doc_index.get("n_blocks", 0)},
    }
    write_json(out / "result.json", result)

    contract = manifest.get("output_contract") or {}
    artifact_by_kind = {"comparison": comparison_doc, "calculations": calcs_out, "risks": risks_doc,
                        "confirmations": confirmations_doc, "checklist": checklist_doc, "evidence": evidence_doc,
                        "design_plan": design_plan, "design_report": report}
    default_names = {"comparison": "comparison.json", "calculations": "calculations.json", "risks": "risks.json",
                     "confirmations": "confirmations.json", "checklist": "checklist.json", "evidence": "evidence.json",
                     "design_plan": "design_plan.json", "design_report": "design_report.md", "result": "result.json"}
    contract_outputs = {}
    for field, info in contract.items():
        kind = info.get("kind") or "design_report"
        fname = info.get("filename") or default_names.get(kind, "design_report.md")
        if kind == "result" or fname == "result.json":
            contract_outputs[field] = "result.json"
            continue
        content = artifact_by_kind.get(kind, report)
        if fname.endswith(".json"):
            write_json(out / fname, content)
        elif fname.endswith(".csv"):
            write_text(out / fname, content if isinstance(content, str) else json.dumps(content, ensure_ascii=False))
        else:
            text = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False, indent=2)
            write_text(out / fname, text if text.endswith("\n") else text + "\n")
        contract_outputs[field] = fname
    result["outputs"] = contract_outputs
    for field, fname in contract_outputs.items():
        if field not in result:
            result[field] = fname
    write_json(out / "result.json", result)

    missing = [{"field": f, "file": n} for f, n in contract_outputs.items()
               if not (out / n).exists() or (out / n).stat().st_size == 0]
    if missing:
        result["status"] = "partial"
        result["contract_errors"] = missing
        write_json(out / "result.json", result)

    print(f"OUTPUTS: {sorted(p.name for p in out.iterdir() if p.is_file())}")
    print(f"CONTRACT: {contract_outputs}")
    print(f"STATUS: {result['status']} (validation ok={validation.get('ok')}, errors={len(validation.get('errors') or [])})")
    for m in missing:
        print(f"CONTRACT_ERROR: {m}")
    print("ASSEMBLE: PASS" if not missing else "ASSEMBLE: PARTIAL")
    sys.exit(0 if not missing else 1)


if __name__ == "__main__":
    main()
