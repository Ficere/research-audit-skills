#!/usr/bin/env python3
"""Assemble final deliverables for the refined experimental plan into /app/output.

Usage:
    python3 scripts/assemble.py --work /app/work --output /app/output

Refuses to assemble unless validation.json is PASS and final_plan.json / revisions.json /
calculations.json are unchanged since validate_plan.py ran.
Writes: experimental_plan.md, plan.json, calculations.json, revisions.json, risks.json,
confirmations.json, evidence.json, audit_report.md, validation.json, change_log.json,
result.json (+ work/change_log_extra.json merged when present, work/attachments.json overrides
contract fields).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

CONTRACT_HINTS = [
    (("experimental", "plan", "protocol", "deliverable", "main"), "experimental_plan.md"),
    (("revision", "refine", "version", "optimi"), "revisions.json"),
    (("risk", "exception"), "risks.json"),
    (("confirm", "human", "uncertain"), "confirmations.json"),
    (("evidence", "basis", "source", "trace"), "evidence.json"),
    (("calcul", "cost", "budget", "time", "schedule", "validation", "metric"), "calculations.json"),
    (("change", "log"), "change_log.json"),
    (("audit", "check"), "audit_report.md"),
]


def jload(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return default


def dump(p, obj):
    Path(p).write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(c).replace("|", "\\|").replace("\n", " ") for c in r) + " |")
    return "\n".join(out)


def fmt(v):
    if v is None:
        return "—"
    if isinstance(v, float) and abs(v - round(v)) < 1e-9:
        return str(int(round(v)))
    return str(v)


def render_plan(final, fc, contracts, revs, cands, cand_calc):
    L = []
    title = final.get("title") or final.get("objective") or "实验方案"
    L.append(f"# 实验方案（生成与优化）：{title}")
    L.append("")
    if final.get("boundary_statement"):
        L.append(f"> 边界声明：{final['boundary_statement']}")
        L.append("")
    L.append(f"- 方案 id：`{final.get('plan_id', 'FP1')}`；基于候选版本：`{final.get('based_on', '—')}`；"
             f"状态：**{final.get('status', 'ready_with_confirmations')}**")
    L.append(f"- 研究目标：{final.get('objective', '')}")
    L.append(f"- 成本：**{fmt(fc.get('cost_total'))} {fc.get('currency', '')}**（预算上限 {fmt(fc.get('budget_limit'))}）；"
             f"工期：**{fmt(fc.get('duration_days'))} 天** = 关键路径 {fmt(fc.get('critical_path_days'))} + "
             f"max(物料货期 {fmt(fc.get('lead_time_max_days'))}, 审批 {fmt(fc.get('approval_lead_days'))}) + "
             f"设备等待 {fmt(fc.get('booking_wait_days'))}；时间窗 {fmt(fc.get('window_days'))} 天")
    L.append("")
    L.append("## 1. 假设（可检验、可证否、有依据）")
    L.append("")
    rows = []
    for h in final.get("hypotheses") or []:
        rows.append([h.get("id", ""), h.get("statement", ""), h.get("falsifiable_by", ""), h.get("basis", "")])
    L.append(table(["ID", "假设陈述", "什么结果会证否它", "依据（锚点）"], rows))
    L.append("")
    L.append("## 2. 变量（操作定义、测量方式、单位、取值范围）")
    L.append("")
    rows = []
    for v in final.get("variables") or []:
        rows.append([v.get("name", ""), v.get("role", ""), v.get("operational_definition", ""),
                     v.get("measurement", ""), f"{v.get('unit', '')}；{v.get('range', '')}"])
    L.append(table(["变量", "角色", "操作定义", "测量方式", "单位与范围"], rows))
    L.append("")
    L.append("## 3. 对照（每个对照排除哪类混杂）")
    L.append("")
    rows = [[c.get("id", ""), c.get("type", ""), c.get("description", ""), c.get("excludes", "")]
            for c in final.get("controls") or []]
    L.append(table(["ID", "类型", "怎么做", "排除的混杂"], rows))
    L.append("")
    L.append("## 4. 参数、允许范围与依据")
    L.append("")
    doms = {d["parameter"]: d for d in contracts.get("parameter_domains", [])}
    rows = []
    for name, val in (final.get("parameters") or {}).items():
        d = doms.get(name, {})
        rng = d.get("allowed") if d.get("allowed") is not None else (
            f"{fmt(d.get('min'))}–{fmt(d.get('max'))}" if d else "—")
        rows.append([name, fmt(val), d.get("unit", ""), rng, (final.get("parameter_sources") or {}).get(name, "")])
    L.append(table(["参数", "取值", "单位", "允许范围（organizer domain）", "依据来源"], rows))
    if final.get("not_applicable_parameters"):
        L.append("")
        L.append("不适用的 domain 参数及理由：" + json.dumps(final["not_applicable_parameters"], ensure_ascii=False))
    L.append("")
    L.append("## 5. 步骤、设备、时间与判读")
    L.append("")
    rows = []
    for s in final.get("steps") or []:
        rows.append([s.get("id", ""), s.get("name", ""), fmt(s.get("duration_days")),
                     ", ".join(str(x) for x in (s.get("depends_on") or [])) or "—",
                     s.get("equipment_id", "") or "—", s.get("criterion", "") or s.get("outputs", "")])
    L.append(table(["ID", "步骤", "时长(天)", "依赖", "设备", "输入/输出或判读标准"], rows))
    L.append("")
    cp = fc.get("critical_path_notes") or []
    if cp:
        L.append("排期说明：" + "；".join(str(x) for x in cp))
        L.append("")
    L.append("## 6. 样本与物料成本（按 organizer 价格合同重算）")
    L.append("")
    sm = fc.get("samples") or {}
    L.append(f"- 样本：需要 {fmt(sm.get('required'))}，可得 {fmt(sm.get('available'))}，"
             f"缺口 {fmt(sm.get('shortage'))}（单位 {sm.get('unit', '')}）")
    L.append("")
    rows = []
    for it in fc.get("items") or []:
        rows.append([it.get("item", ""), it.get("spec", ""), fmt(it.get("qty")), fmt(it.get("unit_price_used")),
                     fmt(it.get("subtotal")), fmt(it.get("lead_time_days")), it.get("contract_ref", "")])
    rows.append(["**合计**", "", "", "", f"**{fmt(fc.get('cost_total'))}**", f"预算 {fmt(fc.get('budget_limit'))}", ""])
    L.append(table(["物料/试剂", "规格", "数量", "合同单价", "小计", "货期(天)", "价格合同定位"], rows))
    L.append("")
    L.append("## 7. 判读标准（成功/失败与后续动作）")
    L.append("")
    rows = [[d.get("id", ""), d.get("hypothesis_id", ""), d.get("endpoint", ""), d.get("analysis", ""),
             d.get("success_criterion", ""), d.get("failure_criterion", "")] for d in final.get("decision_criteria") or []]
    L.append(table(["ID", "假设", "终点/指标", "分析", "成功判据", "失败判据"], rows))
    L.append("")
    L.append("## 8. 风险、触发判据与备选路径")
    L.append("")
    rows = [[r.get("id", ""), r.get("risk", ""), r.get("trigger", ""), r.get("alternative", "") or r.get("fallback", ""),
             r.get("severity", "")] for r in final.get("risks") or []]
    L.append(table(["ID", "风险", "触发判据", "备选/止损路径", "等级"], rows))
    L.append("")
    L.append("## 9. 人工确认项（未确认前不得写成已具备事实）")
    L.append("")
    rows = [[c.get("id", ""), c.get("topic", ""), c.get("question", ""), c.get("why", ""), c.get("owner", ""),
             c.get("status", "open")] for c in final.get("confirmations") or []]
    L.append(table(["ID", "类别", "确认什么", "为什么/影响", "谁确认", "状态"], rows))
    L.append("")
    L.append("## 10. 约束核验（由 recompute.py 重算）")
    L.append("")
    rows = []
    for r in fc.get("validation_results") or []:
        rows.append([r.get("id", ""), r.get("type", ""), r.get("parameter", ""), fmt(r.get("limit")),
                     fmt(r.get("computed")), "PASS" if r.get("passed") is True else ("FAIL" if r.get("passed") is False else "UNVERIFIED"),
                     r.get("detail", "")])
    L.append(table(["ID", "规则", "参数", "限值", "重算值", "结果", "说明"], rows))
    L.append("")
    negs = fc.get("negatives") or []
    L.append(f"- 硬约束违背：{len(negs)} 项" + (": " + "; ".join(n.get("detail", "") for n in negs) if negs else "（无）"))
    for d in final.get("accepted_deviations") or []:
        L.append(f"- 已声明可接受偏差 `{d.get('constraint')}`：{d.get('justification', '')}；替代路径：{d.get('alternative', '')}")
    for m in (final.get("manual_validations") or [] if isinstance(final.get("manual_validations"), list) else []):
        L.append(f"- 人工核验 `{m.get('id')}`：{m.get('method', '')} → {m.get('result', '')}")
    L.append("")
    L.append("## 11. 版本比较与优化记录（为什么选它、改了什么）")
    L.append("")
    rows = []
    for pid, cc in cand_calc.items():
        vv = next((v for v in (revs.get("versions") or []) if str(v.get("plan_id")) == pid), {})
        rows.append([pid, cands.get(pid, {}).get("version", ""), fmt(cc.get("cost_total")),
                     fmt(cc.get("duration_days")), f"{fmt(cc.get('samples', {}).get('required'))}/{fmt(cc.get('samples', {}).get('available'))}",
                     ", ".join(n.get("code", "") for n in cc.get("negatives") or []) or "—",
                     ", ".join(cc.get("failed_validations") or []) or "—",
                     vv.get("verdict", "—"), "；".join(str(x) for x in (vv.get("reasons") or []))[:80]])
    L.append(table(["候选", "版本", "成本", "工期(天)", "样本需/得", "硬约束违背", "未通过必需验证", "判定", "理由"], rows))
    L.append("")
    L.append(f"- 推荐版本：**{revs.get('recommended', '—')}**；最终方案基于：**{final.get('based_on', '—')}**")
    L.append("")
    if revs.get("refinements"):
        L.append("### 优化（refinements）")
        L.append("")
        rows = [[r.get("field", ", ".join(r.get("fields", [])) if isinstance(r.get("fields"), list) else ""),
                 fmt(r.get("from")), fmt(r.get("to")), r.get("reason", ""), r.get("evidence", "") or r.get("basis", "")]
                for r in revs.get("refinements") or []]
        L.append(table(["改动字段", "原值", "新值", "原因", "证据"], rows))
        L.append("")
    if final.get("assumptions"):
        L.append("### 假设与不确定性")
        L.append("")
        for x in final["assumptions"]:
            L.append(f"- {x}")
        L.append("")
    L.append("## 12. 依据与来源")
    L.append("")
    L.append("- 合同（价格/资源/预算/期限/参数域/必需验证）与候选版本均来自 `case.json`；重算见 `calculations.json`，"
             "锚点解析见 `evidence.json`。")
    L.append("- 本方案不声称真实实验室/供应商/审批已就绪；organizer 合同是可复核的规划口径。")
    L.append("")
    return "\n".join(L)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()
    work = Path(a.work)
    out = Path(a.output)
    brief = jload(work / "case_brief.json")
    contracts = jload(work / "contracts.json")
    plans = jload(work / "plans.json")
    calc = jload(work / "calculations.json")
    final = jload(work / "final_plan.json")
    revs = jload(work / "revisions.json")
    val = jload(work / "validation.json")
    if not all([brief, contracts, plans, calc, final, revs, val]):
        print("ERROR: missing inputs; run read_case -> extract_plan -> recompute -> validate_plan first"); return 2
    if val.get("status") != "PASS":
        print("ERROR: validation status is", val.get("status"), "— fix violations and rerun validate_plan.py"); return 1
    for name, p in (("final_plan", work / "final_plan.json"), ("revisions", work / "revisions.json"),
                    ("calculations", work / "calculations.json")):
        if val.get("inputs_sha256", {}).get(name) != sha(p):
            print(f"ERROR: {p.name} changed after validate_plan.py ran; rerun validate_plan.py."); return 1
    fc = calc.get("final_plan") or {}
    cands = {c["plan_id"]: c for c in plans.get("candidates", [])}
    cand_calc = calc.get("candidates", {})
    out.mkdir(parents=True, exist_ok=True)

    plan_md = render_plan(final, fc, contracts, revs, cands, cand_calc)
    (out / "experimental_plan.md").write_text(plan_md, encoding="utf-8")

    plan_json = {
        "case_id": brief["case_id"], "status": final.get("status", "ready_with_confirmations"),
        "plan_id": final.get("plan_id", "FP1"), "based_on": final.get("based_on"),
        "objective": final.get("objective"),
        "recomputed": {
            "cost_total": fc.get("cost_total"), "currency": fc.get("currency"),
            "budget_limit": fc.get("budget_limit"), "budget_within": fc.get("budget_within"),
            "duration_days": fc.get("duration_days"), "duration_formula": fc.get("duration_formula"),
            "critical_path_days": fc.get("critical_path_days"),
            "lead_time_max_days": fc.get("lead_time_max_days"),
            "approval_lead_days": fc.get("approval_lead_days"),
            "booking_wait_days": fc.get("booking_wait_days"),
            "window_days": fc.get("window_days"), "time_within": fc.get("time_within"),
            "samples": fc.get("samples"), "negatives": fc.get("negatives"),
            "validation_results": fc.get("validation_results"),
        },
        "final_plan": final,
        "revisions_ref": "revisions.json", "calculations_ref": "calculations.json",
        "evidence_ref": "evidence.json",
    }
    dump(out / "plan.json", plan_json)
    shutil.copyfile(work / "calculations.json", out / "calculations.json")
    dump(out / "revisions.json", {**{k: v for k, v in revs.items()},
                                  "version_diffs": (jload(work / "version_diffs.json", {}) or {}).get("consecutive", []),
                                  "recomputed_candidates": {pid: {"cost_total": c.get("cost_total"),
                                                                  "duration_days": c.get("duration_days"),
                                                                  "samples": c.get("samples"),
                                                                  "negatives": [n.get("code") for n in c.get("negatives") or []],
                                                                  "failed_validations": c.get("failed_validations"),
                                                                  "viable": c.get("viable")}
                                                            for pid, c in cand_calc.items()}})
    dump(out / "risks.json", {"case_id": brief["case_id"], "risks": final.get("risks") or []})
    dump(out / "confirmations.json", {"case_id": brief["case_id"],
                                      "confirmations": final.get("confirmations") or [],
                                      "policy": "open 项在人工确认前不得写成已具备事实。"})
    ev = jload(work / "evidence.json", {}) or {}
    ev["final_plan_sha256"] = sha(work / "final_plan.json")
    dump(out / "evidence.json", ev)
    shutil.copyfile(work / "audit_report.md", out / "audit_report.md")
    dump(out / "validation.json", val)

    extra = jload(work / "change_log_extra.json", {}) or {}
    unresolved = []
    for c in final.get("confirmations") or []:
        if str(c.get("status", "open")).lower() in ("open", "pending", "unresolved", "待确认", "未解决"):
            unresolved.append(f"{c.get('id')}: {c.get('question')}")
    for d in final.get("accepted_deviations") or []:
        unresolved.append(f"accepted deviation {d.get('constraint')}: {d.get('justification', '')[:120]}")
    for u in final.get("uncertainties") or []:
        unresolved.append(str(u))
    change_log = {
        "case_id": brief["case_id"],
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "actions": [
            {"what": "读取 case 与材料", "by": "read_case.py",
             "detail": f"case {brief['case_id']}; 材料 {len(brief.get('all_files', []))} 个；"
                       f"output_contract 字段 {list((brief.get('output_contract') or {}).keys())}"},
            {"what": "归一 contracts 与候选版本", "by": "extract_plan.py",
             "detail": f"候选 {len(plans.get('candidates', []))} 个；参数域 {len(contracts.get('parameter_domains', []))}；"
                       f"必需验证 {len(contracts.get('required_validation', []))}；价格合同 {len(contracts.get('price_contracts', []))}；"
                       f"资源合同 {len(contracts.get('resources', []))}"},
            {"what": "确定性重算", "by": "recompute.py",
             "detail": "成本=sum(qty×合同单价)；工期=关键路径+max(货期,审批)+设备等待；参数域/设备上限/必需验证逐条求值"},
            {"what": "生成并优化实验方案（Agent）", "by": "agent (this run)",
             "detail": f"最终方案基于 {final.get('based_on')}；假设 {len(final.get('hypotheses') or [])}、变量 "
                       f"{len(final.get('variables') or [])}、对照 {len(final.get('controls') or [])}、步骤 "
                       f"{len(final.get('steps') or [])}、判读标准 {len(final.get('decision_criteria') or [])}、风险 "
                       f"{len(final.get('risks') or [])}、确认 {len(final.get('confirmations') or [])}"},
            {"what": "版本判定与 optimize 记录（Agent）", "by": "agent (this run)",
             "detail": f"versions {len(revs.get('versions') or [])}；recommended {revs.get('recommended')}；"
                       f"refinements {len(revs.get('refinements') or [])}"},
            {"what": "自动校验", "by": "validate_plan.py",
             "detail": f"status={val.get('status')}；violations={len(val.get('violations', []))}；"
                       f"warnings={len(val.get('warnings', []))}"},
            {"what": "组装交付", "by": "assemble.py", "detail": "experimental_plan.md + plan/calculations/revisions/"
                                                              "risks/confirmations/evidence/result"},
        ],
        "agent_edits": extra.get("edits", []),
        "human_confirmations": [{"id": c.get("id"), "topic": c.get("topic"), "question": c.get("question"),
                                 "owner": c.get("owner"), "status": c.get("status", "open")}
                                for c in final.get("confirmations") or []],
        "unresolved": unresolved,
        "unresolved_notes": extra.get("unresolved", []),
        "assumptions": extra.get("assumptions", [
            "方案数值只来自 case 合同与候选计划字段；重算公式见 calculations.json。",
            "organizer 资源/价格/排期合同是规划口径，不是实际实验室、供应商或审批结论。",
            "所有未确认事项（安全/伦理、设备可用性、专家口径）保持 open，不写成已完成事实。",
        ]),
        "warnings": [w["code"] + " @ " + w["where"] for w in val.get("warnings", [])],
    }
    dump(out / "change_log.json", change_log)

    # ---------- result.json ----------
    contract = brief.get("output_contract") or {}
    attachments = jload(work / "attachments.json", {}) or {}
    deliverables = {
        "experimental_plan.md": "可执行实验方案（假设/变量/对照/参数/步骤/样本与成本/判读标准/风险/确认项/核验/版本比较）",
        "plan.json": "最终方案 + 重算摘要（机器可读）",
        "calculations.json": "确定性重算：成本/工期/样本/参数域/设备上限/必需验证（候选与最终）",
        "revisions.json": "版本判定、优化记录（refinements）、逐版差异与重算对照",
        "risks.json": "风险清单（触发判据+备选路径）",
        "confirmations.json": "人工确认项（安全/伦理、设备、专家；open）",
        "evidence.json": "锚点解析与合同/来源定位",
        "audit_report.md": "校验与覆盖报告",
        "validation.json": "机器可读校验结果",
        "change_log.json": "生成/修改记录、人工确认项与未解决问题",
    }
    result = {
        "case_id": brief["case_id"],
        "status": "ok",
        "plan_status": final.get("status", "ready_with_confirmations"),
        "summary": {
            "objective": final.get("objective"),
            "based_on": final.get("based_on"),
            "recommended_version": revs.get("recommended"),
            "cost_total": fc.get("cost_total"), "currency": fc.get("currency"),
            "budget_limit": fc.get("budget_limit"), "budget_within": fc.get("budget_within"),
            "duration_days": fc.get("duration_days"), "window_days": fc.get("window_days"),
            "time_within": fc.get("time_within"),
            "samples": fc.get("samples"),
            "counts": {"hypotheses": len(final.get("hypotheses") or []),
                       "variables": len(final.get("variables") or []),
                       "controls": len(final.get("controls") or []),
                       "steps": len(final.get("steps") or []),
                       "decision_criteria": len(final.get("decision_criteria") or []),
                       "risks": len(final.get("risks") or []),
                       "confirmations": len(final.get("confirmations") or [])},
            "validations_passed": all(r.get("passed") is not False for r in fc.get("validation_results") or []),
            "six_elements": val.get("six_elements"),
        },
    }
    field_map = {}
    for key in contract:
        if key == "case_id":
            field_map[key] = "result.json#case_id"
            continue
        if key in attachments:
            result[key] = attachments[key]
            field_map[key] = "attachments.json"
            continue
        k = key.lower()
        target = None
        for words, fname in CONTRACT_HINTS:
            if any(w in k for w in words):
                target = fname
                break
        target = target or "experimental_plan.md"
        result[key] = target
        field_map[key] = target
    result["deliverables"] = deliverables
    result["files"] = sorted(list(deliverables) + ["result.json"])
    result["output_contract"] = contract
    result["contract_field_map"] = field_map
    result["sources"] = {
        "inputs": [{"path": m["source_path"], "sha256": m["sha256"], "kind": m["kind"]}
                   for m in (jload(work / "materials_index.json", []) or [])],
        "contracts_ref": "evidence.json#contract_refs",
        "anchors_ref": "evidence.json#anchors",
    }
    result["uncertainty"] = {
        "open_confirmations": [{"id": c.get("id"), "question": c.get("question")}
                               for c in final.get("confirmations") or []
                               if str(c.get("status", "open")).lower() not in ("resolved", "confirmed")],
        "accepted_deviations": final.get("accepted_deviations") or [],
        "warnings": [w["code"] for w in val.get("warnings", [])],
        "limitations": [
            "工期为保守下界模型（关键路径 + max(货期,审批) + 设备等待）；不是日历级多设备排程。",
            "organizer 合同是规划口径，不代表真实实验室/供应商/审批已就绪。",
            "参数依据写出类别或来源锚点；具体设备手册条款需人工确认后再用于执行。",
        ],
        "statement": "未确认的安全/伦理、设备可用性与专家口径均保持 open，未写成已具备事实；接受偏差与方案数值均可由 calculations.json 复核。",
    }
    result["validation"] = {"status": val.get("status"), "checks": val.get("checks", []),
                            "violations": len(val.get("violations", [])),
                            "warnings": len(val.get("warnings", []))}
    result["self_check"] = {
        "commands": [
            "python3 scripts/probe_env.py --work /app/work",
            "python3 scripts/read_case.py --input /input --work /app/work",
            "python3 scripts/extract_plan.py --work /app/work",
            "python3 scripts/recompute.py --work /app/work        # after writing final_plan.json once; rerun after edits",
            "python3 scripts/validate_plan.py --work /app/work",
            "python3 scripts/assemble.py --work /app/work --output /app/output",
        ],
        "final_plan_sha256": sha(work / "final_plan.json"),
        "revisions_sha256": sha(work / "revisions.json"),
        "calculations_sha256": sha(work / "calculations.json"),
    }
    dump(out / "result.json", result)

    missing = [f for f in list(deliverables) + ["result.json"] if not (out / f).is_file()]
    keys_missing = [k for k in contract if k not in result]
    gate = not missing and not keys_missing
    if not a.quiet:
        print("ASSEMBLE", "PASS" if gate else "FAIL", "| files:", len(deliverables) + 1,
              "| contract keys:", list(contract.keys()), "| missing:", missing, "| keys_missing:", keys_missing)
        for f in sorted(out.iterdir()):
            if f.is_file():
                print(f"  {f.name}: {f.stat().st_size} bytes")
    return 0 if gate else 1


if __name__ == "__main__":
    raise SystemExit(main())
