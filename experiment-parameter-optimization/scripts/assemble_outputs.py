#!/usr/bin/env python3
"""Assemble /app/output deliverables for the constrained parameter-optimisation skill.

Writes:
  parameter_plan.json, feasible_domain.json, response_metrics.json, search_strategy.json,
  cost_analysis.json, candidate_ranking.json, risks.json, findings.json, evidence.json,
  calculations.json, validation_results.json, checklist.json, report.md, result.json
plus one file per `output_contract` field (mapped to the matching standard file).

Usage: python3 assemble_outputs.py --work /app/work --output /app/output
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditlib import read_json, write_json  # noqa: E402

KIND_FILE = {
    "calculations": "calculations.json",
    "parameter_plan": "parameter_plan.json",
    "feasible_domain": "feasible_domain.json",
    "response_metrics": "response_metrics.json",
    "search_strategy": "search_strategy.json",
    "cost_analysis": "cost_analysis.json",
    "candidate_ranking": "candidate_ranking.json",
    "risks": "risks.json",
    "findings": "findings.json",
    "report": "report.md",
    "evidence": "evidence.json",
    "validation_results": "validation_results.json",
    "checklist": "checklist.json",
    "result": "result.json",
}
RESERVED = {"case_id", "result", "evidence", "status", "status_code", "status_zh", "status_reason",
            "uncertainties", "output_contract_map", "output_files", "source_document", "generated_by"}


def fmt(x, nd=2):
    if x is None:
        return "?"
    if isinstance(x, float):
        if abs(x - round(x)) < 1e-9:
            return str(int(round(x)))
        return f"{x:.{nd}f}".rstrip("0").rstrip(".")
    return str(x)


def esc(v):
    return str(v if v is not None else "").replace("|", "\\|").replace("\n", " ")


def build_report(analysis, calc, review, validation):
    L = []
    rec = calc.get("recommended", {})
    L.append(f"# 实验参数优化报告 — {analysis.get('case_id', '')}")
    L.append("")
    L.append(f"**状态**：{('ok' if validation.get('ok') else 'partial')} ｜ 推荐方案：{rec.get('plan_id') or '无（no_feasible_plan）'}")
    L.append("")
    if analysis.get("title"):
        L.append(f"**题目**：{analysis['title']}  ")
    L.append(f"**目标**：{analysis.get('objective') or '（输入未给出）'}")
    L.append("")
    L.append("## 1. 结论先行")
    L.append("")
    L.append(f"- 推荐版本：**{rec.get('plan_id') or '无'}**（{rec.get('verdict') or rec.get('status')}）")
    L.append(f"- 理由：{review.get('why_recommended', '')}")
    sel = next((p for p in calc.get("plans", []) if p.get("plan_id") == rec.get("plan_id")), None)
    if sel:
        L.append(f"- 成本 {fmt(sel['cost']['total'])} / 预算上限 {fmt(calc['contracts'].get('budget_limit'))}；"
                 f"工期 {fmt(sel['total_duration_days'])} 天 / 期限 {fmt(calc['contracts'].get('time_limit_days'))} 天；"
                 f"参数域检查：{'通过' if sel.get('parameters_ok') else '存在问题'}")
        conds = [c.get("detail") for c in sel.get("conditions", [])]
        if conds:
            L.append("- 前置条件：" + "；".join(conds))
    L.append("")
    L.append("## 2. 候选方案对比")
    L.append("")
    L.append("| 排名 | 方案 | 版本 | 判定 | 命中目标 | 预测得分 | 成本 | 工期(天) | 阻断 | 条件 |")
    L.append("|---|---|---|---|---|---|---|---|---|---|")
    for r in review.get("candidate_ranking", []):
        L.append("| " + " | ".join(esc(x) for x in (
            r.get("rank"), r.get("plan_id"), r.get("version", ""), r.get("verdict"),
            f"{r.get('targets_met', 0)}/{r.get('targets_total', 0)}",
            fmt(r.get("response_score")) if r.get("response_score") is not None else "—",
            fmt(r.get("cost")), fmt(r.get("duration_days")),
            ",".join(r.get("blockers") or []) or "—",
            ",".join(r.get("conditions") or []) or "—",
        )) + " |")
    L.append("")
    L.append("## 3. 关键参数与可行域")
    L.append("")
    L.append("| 参数 | 单位 | 推荐值 | 可行域 | 允许值 | 步长 | 约束来源 | 灵敏度/依据 |")
    L.append("|---|---|---|---|---|---|---|---|")
    for kp in review.get("key_parameters", []):
        dom_txt = f"[{fmt(kp.get('feasible_min'))}, {fmt(kp.get('feasible_max'))}]" if (kp.get("feasible_min") is not None or kp.get("feasible_max") is not None) else "—"
        L.append("| " + " | ".join(esc(x) for x in (
            kp.get("name"), kp.get("unit", ""), fmt(kp.get("recommended_value")), dom_txt,
            ",".join(str(a) for a in (kp.get("allowed_values") or [])) or "—",
            fmt(kp.get("step")) if kp.get("step") is not None else "—",
            "; ".join(kp.get("constraint_sources") or []) or "—",
            kp.get("sensitivity", ""),
        )) + " |")
    L.append("")
    conflicts = calc.get("feasible_domain", {}).get("conflicts") or []
    L.append(f"- 约束交集状态：**{calc.get('feasible_domain', {}).get('status')}**" + (f"；冲突参数：{conflicts}" if conflicts else ""))
    if any(kp.get("domain_status") == "unbounded" for kp in review.get("key_parameters", [])):
        L.append("- 注意：存在无上下界的参数，可行性无法完全验证。")
    L.append("")
    L.append("## 4. 响应指标与预测")
    L.append("")
    L.append("| 指标 | 单位 | 方向 | 目标 | 预测值 | 是否达标 | 测量方法 | 可接受波动 | 预测方式 | 不确定度 |")
    L.append("|---|---|---|---|---|---|---|---|---|---|")
    for m in review.get("response_metrics", []):
        L.append("| " + " | ".join(esc(x) for x in (
            m.get("name"), m.get("unit", ""), m.get("direction", ""),
            fmt(m.get("target")) if m.get("target") is not None else "—",
            fmt(m.get("predicted")) if m.get("predicted") is not None else "—",
            {True: "是", False: "否", None: "—"}.get(m.get("target_met"), "—"),
            m.get("measurement", ""), m.get("acceptable_variation", ""),
            m.get("how_predicted", ""), m.get("uncertainty", ""),
        )) + " |")
    L.append("")
    if not review.get("response_metrics"):
        L.append("（输入未声明响应指标；排名仅基于可行性、成本与工期，需在启动前确认响应指标与目标。）")
        L.append("")
    L.append("## 5. 搜索策略")
    L.append("")
    ss = review.get("search_strategy", {})
    L.append(f"- 方法：**{ss.get('method')}**")
    L.append(f"- 依据：{ss.get('rationale', '')}")
    L.append(f"- 可行空间规模：{ss.get('feasible_space_size', '?')}；参数顺序：{ss.get('parameter_order', [])}")
    L.append("")
    if ss.get("initial_points"):
        L.append("| 初始点 | 参数 | 选取依据 | 预测响应 | 成本 | 时间(天) |")
        L.append("|---|---|---|---|---|---|")
        for p in ss["initial_points"]:
            L.append("| " + " | ".join(esc(x) for x in (
                p.get("point_id"), json.dumps(p.get("parameters", {}), ensure_ascii=False),
                p.get("basis", ""), json.dumps(p.get("predicted", {}), ensure_ascii=False),
                fmt(p.get("cost")), fmt(p.get("time_days")),
            )) + " |")
        L.append("")
    L.append(f"- 后续轮次调整：{ss.get('adaptation', '')}")
    if ss.get("rounds"):
        for r in ss["rounds"]:
            L.append(f"  - 第 {r.get('round')} 轮（{r.get('points_in_round')} 点，{r.get('source', '')}）：{r.get('rule', '')}")
    L.append("- 停止判据：")
    for s in ss.get("stopping_criteria", []):
        L.append(f"  - {s}")
    b = ss.get("budget", {}) or {}
    L.append(f"- 预算：计划 {b.get('planned_points')} 点（上限 {b.get('max_points')}，来源: {b.get('max_points_source', '')}）；"
             f"单点成本 {fmt(b.get('cost_per_point'))}；总成本 {fmt(b.get('total_cost'))} / 预算上限 {fmt(b.get('cost_limit'))}；"
             f"单点时间 {fmt(b.get('time_per_point_days'))} 天；总时间 {fmt(b.get('total_time_days'))} 天 / 期限 {fmt(b.get('time_limit'))} 天"
             + ("；已按预算/期限缩减点数" if b.get("budget_reduced") or b.get("time_reduced") else ""))
    L.append(f"- 回退：{ss.get('fallback', '')}")
    L.append("")
    L.append("## 6. 成本–时间权衡")
    L.append("")
    ctt = review.get("cost_time_tradeoff", {})
    L.append(f"- 摘要：{ctt.get('summary', '')}")
    L.append(f"- 已选权衡：{ctt.get('chosen_tradeoff', '')}")
    for rule in ctt.get("rules", []):
        L.append(f"- 规则：{rule}")
    L.append("")
    L.append("## 7. 实验设计（推荐方案）")
    L.append("")
    d = review.get("design", {})
    L.append(f"- 假设 / 可检验问题：{d.get('hypothesis', '')}")
    L.append(f"- 变量：{json.dumps(d.get('variables', {}), ensure_ascii=False)}")
    L.append(f"- 对照：{json.dumps(d.get('control_groups', []), ensure_ascii=False)}")
    L.append(f"- 判读标准：{json.dumps(d.get('readout_criteria', []), ensure_ascii=False)}")
    if d.get("steps"):
        L.append("- 步骤：")
        for s in d["steps"]:
            if isinstance(s, dict) and s.get("id"):
                L.append(f"  - {s.get('id')} {s.get('name', '')}（{fmt(s.get('duration_days'))} 天 × {fmt(s.get('runs'))}；依赖 {s.get('depends_on', [])}；设备 {s.get('equipment_id', '') or '—'}）")
            else:
                L.append(f"  - {json.dumps(s, ensure_ascii=False)}")
    if d.get("resources"):
        L.append("- 资源：")
        for r in d["resources"]:
            L.append(f"  - {r.get('equipment_id')} ({r.get('status')}, 预约等待 {fmt(r.get('booking_wait_days'))} 天) {r.get('source_ref', '')}")
    L.append("")
    L.append("## 8. 风险与异常处理")
    L.append("")
    L.append("| 编号 | 方案 | 风险 | 严重度 | 触发 | 缓解 | 回退 | 升级 |")
    L.append("|---|---|---|---|---|---|---|---|")
    for r in review.get("risks", []):
        L.append("| " + " | ".join(esc(x) for x in (
            r.get("id"), r.get("plan_id", ""), r.get("risk"), r.get("severity"),
            r.get("trigger"), r.get("mitigation"), r.get("fallback"), r.get("escalation"),
        )) + " |")
    L.append("")
    L.append("| 异常场景 | 触发条件 | 处置 | 停止/继续 |")
    L.append("|---|---|---|---|")
    for e in review.get("exception_handling", []):
        L.append("| " + " | ".join(esc(x) for x in (
            e.get("scenario"), e.get("condition"), e.get("action"), e.get("stop_or_continue"),
        )) + " |")
    L.append("")
    L.append("## 9. 待确认项")
    L.append("")
    for c in review.get("confirmations", []):
        L.append(f"- [{c.get('id')}] {c.get('item')} — {c.get('who')}（{c.get('status')}）：{c.get('action')}")
    L.append("")
    L.append("## 10. 发现与修复建议")
    L.append("")
    for f in review.get("findings", []):
        L.append(f"- **{f.get('id')}** [{f.get('type')}] {f.get('target')}：{f.get('statement')} → {f.get('suggestion')}")
    L.append("")
    L.append("## 11. 缺失信息、假设与限制")
    L.append("")
    L.append("- 缺失信息：")
    for m in review.get("missing_info", []):
        L.append(f"  - {m}")
    L.append("- 假设：")
    for a in review.get("assumptions", []):
        L.append(f"  - {a}")
    L.append("- 限制：")
    for x in review.get("limitations", []):
        L.append(f"  - {x}")
    L.append("")
    L.append("## 12. 证据与复现")
    L.append("")
    L.append(f"- 输入 case：`{analysis.get('case_id', '')}`；计算脚本：`calc_param.py`（确定性算术）；校验：`validate_review.py`。")
    if analysis.get("sources"):
        L.append("- 来源：")
        for s in analysis["sources"]:
            if isinstance(s, dict):
                L.append(f"  - {s.get('id', '')} {s.get('title', '')} {s.get('path', '')}")
            else:
                L.append(f"  - {s}")
    L.append("")
    L.append("> 本报告为规划场景下的参数优化建议：所有数字来自输入契约/材料并可重算；未声称实际实验室、供应商报价或安全审批；缺失数据不填数。")
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    ap.add_argument("--allow-invalid", action="store_true")
    args = ap.parse_args(argv)
    work = Path(args.work)
    output = Path(args.output)
    manifest = read_json(work / "input_manifest.json", {}) or {}
    analysis_path = work / "analysis.json" if (work / "analysis.json").exists() else work / "analysis.draft.json"
    analysis = read_json(analysis_path)
    calc = read_json(work / "calculations.json")
    validation = read_json(work / "validation.json")
    review_path = work / "param_review.json" if (work / "param_review.json").exists() else work / "param_review.draft.json"
    review = read_json(review_path)
    if not (analysis and calc and review):
        print("missing analysis/calculations/review; run the pipeline first")
        return 2
    if validation is None:
        print("missing validation.json; run validate_review.py first")
        return 2
    if not validation.get("ok") and not args.allow_invalid:
        print("validation failed; fix param_review.json and re-run validate_review.py")
        for e in validation.get("errors", []):
            print("  ERROR:", e)
        return 1

    output.mkdir(parents=True, exist_ok=True)
    rec = calc.get("recommended", {})
    # ---------------- standard files
    parameter_plan = {
        "case_id": calc["case_id"],
        "objective": analysis.get("objective", ""),
        "recommended_plan_id": rec.get("plan_id"),
        "recommended_version": rec.get("version"),
        "recommendation_status": rec.get("status"),
        "why_recommended": review.get("why_recommended", ""),
        "key_parameters": review.get("key_parameters", []),
        "design": review.get("design", {}),
        "feasible_domain": calc.get("feasible_domain", {}),
        "cost_time_tradeoff": review.get("cost_time_tradeoff", {}),
    }
    write_json(output / "parameter_plan.json", parameter_plan)
    write_json(output / "feasible_domain.json", {
        "case_id": calc["case_id"],
        "status": calc.get("feasible_domain", {}).get("status"),
        "conflicts": calc.get("feasible_domain", {}).get("conflicts", []),
        "parameters": calc.get("feasible_domain", {}).get("parameters", []),
        "note": "feasible interval = intersection of protocol, device, material and safety limits; sources listed per parameter",
    })
    write_json(output / "response_metrics.json", {
        "case_id": calc["case_id"],
        "prediction_methods": calc.get("prediction_methods", {}),
        "metrics": review.get("response_metrics", []),
    })
    write_json(output / "search_strategy.json", {"case_id": calc["case_id"], **review.get("search_strategy", {})})
    write_json(output / "cost_analysis.json", {
        "case_id": calc["case_id"],
        "currency": analysis.get("currency", ""),
        "budget_limit": calc["contracts"].get("budget_limit"),
        "time_limit_days": calc["contracts"].get("time_limit_days"),
        "plans": [
            {
                "plan_id": p["plan_id"], "version": p["version"], "verdict": p["verdict"],
                "cost": p["cost"], "duration": p["duration"], "total_duration_days": p["total_duration_days"],
                "samples": p["samples"], "equipment_used": p["equipment_used"],
                "required_validations": p.get("required_validations", []),
                "source_ref": p.get("source_ref", ""),
            }
            for p in calc["plans"]
        ],
        "search_budget": calc.get("search", {}).get("budget", {}),
        "repair_suggestions": calc.get("repair_suggestions", {}),
    })
    write_json(output / "candidate_ranking.json", {
        "case_id": calc["case_id"],
        "ranking_rule": "verdict (feasible > conditionally_feasible > infeasible) > response targets met > response score > cost > duration",
        "recommended": rec,
        "ranking": review.get("candidate_ranking", []),
    })
    write_json(output / "risks.json", {
        "case_id": calc["case_id"],
        "risks": review.get("risks", []),
        "exception_handling": review.get("exception_handling", []),
        "confirmations": review.get("confirmations", []),
    })
    write_json(output / "findings.json", {
        "case_id": calc["case_id"],
        "findings": review.get("findings", []),
        "repair_suggestions": calc.get("repair_suggestions", {}),
    })
    write_json(output / "calculations.json", calc)
    write_json(output / "validation_results.json", {
        "case_id": calc["case_id"],
        "gate": validation,
        "required_validation": calc.get("contracts", {}).get("required_validation", []),
        "per_plan": {p["plan_id"]: p.get("required_validations", []) for p in calc["plans"]},
    })
    checklist = []
    for item, ok, ev in [
        ("candidate plans evaluated (all versions)", bool(calc.get("plans")), [p["plan_id"] for p in calc.get("plans", [])]),
        ("parameter domains intersected (protocol/device/material/safety)", bool(calc.get("feasible_domain", {}).get("parameters")) or not analysis.get("plans"), calc.get("feasible_domain", {}).get("conflicts", [])),
        ("cost recomputed vs budget", all(p["cost"]["total"] is not None or "cost_unverified" in [c["code"] for c in p["conditions"]] for p in calc.get("plans", [])), [p["cost"]["total"] for p in calc.get("plans", [])]),
        ("duration recomputed vs deadline", all(p["total_duration_days"] is not None or "time_unverified" in [c["code"] for c in p["conditions"]] for p in calc.get("plans", [])), [p["total_duration_days"] for p in calc.get("plans", [])]),
        ("samples checked", all(p["samples"]["status"] in ("sufficient", "insufficient", "unknown") for p in calc.get("plans", [])), [p["samples"]["status"] for p in calc.get("plans", [])]),
        ("required validation rules evaluated", True, [f"{v.get('id')}:{v.get('passed')}" for p in calc.get("plans", []) for v in p.get("required_validations", [])]),
        ("response metrics defined with measurement", bool(review.get("response_metrics")) or not (analysis.get("contracts", {}).get("response_metrics") or []), [m.get("name") for m in review.get("response_metrics", [])]),
        ("search strategy with initial points/adaptation/stopping", bool(review.get("search_strategy", {}).get("stopping_criteria")), review.get("search_strategy", {}).get("method")),
        ("risks with trigger/mitigation/fallback", bool(review.get("risks")), len(review.get("risks", []))),
        ("exception scenarios covered", bool(review.get("exception_handling")), len(review.get("exception_handling", []))),
        ("confirmations listed", bool(review.get("confirmations")), len(review.get("confirmations", []))),
        ("missing_info/assumptions/limitations recorded", bool(review.get("missing_info") is not None) and bool(review.get("assumptions")), len(review.get("missing_info", []))),
        ("evidence source_refs resolvable", validation.get("ok", False), "validation gate"),
    ]:
        checklist.append({"item": item, "status": "ok" if ok else "gap", "evidence": ev})
    write_json(output / "checklist.json", {"case_id": calc["case_id"], "items": checklist})

    # ---------------- evidence register
    evidence = []
    for f in review.get("findings", []):
        for e in f.get("evidence", []) or []:
            if isinstance(e, dict):
                evidence.append({
                    "finding_id": f.get("id"),
                    "target": f.get("target"),
                    "source_ref": e.get("source_ref", ""),
                    "quote": e.get("quote", ""),
                    "locator": e.get("locator", ""),
                    "note": e.get("note", ""),
                })
    for s in analysis.get("sources") or []:
        if isinstance(s, dict):
            evidence.append({"source_ref": s.get("path", ""), "title": s.get("title", ""), "note": "declared source"})
    write_json(output / "evidence.json", {"case_id": calc["case_id"], "evidence": evidence})

    report = build_report(analysis, calc, review, validation)
    (output / "report.md").write_text(report, encoding="utf-8")

    # ---------------- result.json (contract fields first)
    status = "ok" if validation.get("ok") else "partial"
    status_zh = "成功" if status == "ok" else "部分完成"
    status_reason = "all gates passed" if validation.get("ok") else "validation has issues: " + "; ".join(validation.get("errors", [])[:3])
    uncertainties = []
    for x in (review.get("missing_info") or []) + (review.get("limitations") or []) + (validation.get("warnings") or []):
        s = str(x)
        if s and s not in uncertainties:
            uncertainties.append(s)
    result_body = {
        "case_id": calc["case_id"],
        "task": "Constrained optimization of experimental parameters: propose a plan with basis, trade-offs and risks",
        "recommended_plan_id": rec.get("plan_id"),
        "recommended_version": rec.get("version"),
        "recommendation_status": rec.get("status"),
        "why_recommended": review.get("why_recommended", ""),
        "key_parameters": review.get("key_parameters", []),
        "feasible_domain": calc.get("feasible_domain", {}),
        "response_metrics": review.get("response_metrics", []),
        "search_strategy": review.get("search_strategy", {}),
        "cost_time_tradeoff": review.get("cost_time_tradeoff", {}),
        "candidate_ranking": review.get("candidate_ranking", []),
        "design": review.get("design", {}),
        "risks": review.get("risks", []),
        "exception_handling": review.get("exception_handling", []),
        "confirmations": review.get("confirmations", []),
        "findings": review.get("findings", []),
        "missing_info": review.get("missing_info", []),
        "assumptions": review.get("assumptions", []),
        "limitations": review.get("limitations", []),
        "plans": [
            {
                "plan_id": p["plan_id"], "version": p["version"], "verdict": p["verdict"],
                "cost": p["cost"]["total"], "duration_days": p["total_duration_days"],
                "parameters_ok": p["parameters_ok"],
                "blockers": [b.get("code") for b in p["blockers"]],
                "conditions": [c.get("code") for c in p["conditions"]],
                "source_ref": p.get("source_ref", ""),
            }
            for p in calc["plans"]
        ],
        "validation": {"ok": validation.get("ok"), "errors": validation.get("errors", [])},
    }
    result = {
        "case_id": calc["case_id"],
        "result": result_body,
        "evidence": evidence,
        "status": status,
        "status_code": status,
        "status_zh": status_zh,
        "status_reason": status_reason,
        "uncertainties": uncertainties,
        "output_contract_map": {},
        "output_files": [],
        "generated_by": "experiment-parameter-optimization skill (stdlib pipeline)",
    }

    # ---------------- output_contract mapped files
    contract = manifest.get("output_contract") or {}
    written = {}
    for field, info in contract.items():
        kind = info.get("kind") if isinstance(info, dict) else "report"
        fname = info.get("filename") if isinstance(info, dict) else str(info)
        if not fname:
            continue
        safe = re.sub(r"[^A-Za-z0-9._\-/]+", "_", fname).strip("/").replace("..", "_")
        if not safe:
            continue
        src = KIND_FILE.get(kind, "report.md")
        target = output / safe
        if safe != src:
            target.parent.mkdir(parents=True, exist_ok=True)
            src_path = output / src
            if src_path.exists():
                if safe.endswith(".md") and src == "report.md":
                    target.write_text(src_path.read_text(encoding="utf-8"), encoding="utf-8")
                else:
                    target.write_bytes(src_path.read_bytes())
        written[field] = {"file": safe, "kind": kind}
        if field not in RESERVED:
            result[field] = safe
    result["output_contract_map"] = written
    result["output_files"] = sorted(
        set(["result.json", "parameter_plan.json", "feasible_domain.json", "response_metrics.json",
             "search_strategy.json", "cost_analysis.json", "candidate_ranking.json", "risks.json",
             "findings.json", "evidence.json", "calculations.json", "validation_results.json",
             "checklist.json", "report.md"])
        | {v["file"] for v in written.values()}
    )
    write_json(output / "result.json", result)
    print(f"assembled: case_id={calc['case_id']} status={status} recommended={rec.get('plan_id')} -> {output}")
    print("files:", ", ".join(result["output_files"]))
    if written:
        print("output_contract:", json.dumps(written, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
