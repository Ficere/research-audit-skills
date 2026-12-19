#!/usr/bin/env python3
"""Step 4: assemble the comparison deliverables and result.json.

Usage: python3 assemble_outputs.py --input /input --work /app/work --output /app/output

Requires calculations.json, analysis.json, review.json, validation.json.
Writes comparison_matrix.json, comparison_report.md, selection.json, plan.json,
risks.json, confirmations.json, calculations.json, evidence.json, validation.json,
result.json (+ output_contract files).
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
from pathlib import Path

from clib import load_json, now_iso, save_json, save_text, _s

CONTRACT_HINTS = [
    ("matrix", "comparison_matrix.json"), ("compar", "comparison_matrix.json"), ("score", "comparison_matrix.json"),
    ("rank", "comparison_matrix.json"), ("select", "selection.json"), ("recommend", "selection.json"), ("choice", "selection.json"),
    ("experimental_plan", "plan.json"), ("plan", "plan.json"), ("protocol", "plan.json"),
    ("risk", "risks.json"), ("confirm", "confirmations.json"),
    ("calcul", "calculations.json"), ("cost", "calculations.json"), ("budget", "calculations.json"), ("time", "calculations.json"),
    ("evidence", "evidence.json"), ("source", "evidence.json"), ("provenance", "evidence.json"),
    ("report", "comparison_report.md"), ("label", "comparison_report.md"), ("summary", "comparison_report.md"),
    ("valid", "validation.json"),
    ("result", "result.json"),
]

MATRIX_FIELDS = [("objective", "目标与可检验问题"), ("hypothesis", "假设"), ("variables", "变量"), ("controls", "对照"),
                 ("steps_readout", "步骤与判读标准"), ("parameters", "参数与范围"), ("resources_time_cost", "资源、时间与成本"),
                 ("risks_exceptions", "风险与异常"), ("evidence", "证据与来源")]


def cell_text(v):
    if isinstance(v, dict):
        return _s(v.get("value") or v.get("summary") or v.get("text") or "")
    if isinstance(v, list):
        return " ; ".join(_s(x) for x in v)
    return _s(v)


def esc(v):
    return _s(v).replace("|", "\\|").replace("\n", " ")


def map_contract(fields):
    mapping = {}
    for field, spec in (fields or {}).items():
        s = f"{field} {json.dumps(spec, ensure_ascii=False) if not isinstance(spec, str) else spec}".lower()
        target = None
        for kw, fname in CONTRACT_HINTS:
            if kw in field.lower():
                target = fname
                break
        if target is None:
            for kw, fname in CONTRACT_HINTS:
                if kw in s:
                    target = fname
                    break
        target = target or "result.json"
        mapping[field] = target
    return mapping


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    args = ap.parse_args()
    work, out = Path(args.work), Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    calc = load_json(work / "calculations.json")
    analysis = load_json(work / "analysis.json")
    review = load_json(work / "review.json")
    validation = load_json(work / "validation.json", {"ok": False, "errors": ["validation.json missing"]})
    contract_obj = load_json(work / "output_contract.json", {"fields": {}})
    input_map = load_json(work / "input_map.json", {})
    materials_meta = load_json(work / "materials.json", {})
    run_notes = load_json(work / "run_notes.json", {}) or {}
    if not calc or not review:
        raise SystemExit("ERROR: calculations.json and review.json are required before assembly")
    case_id = _s(calc.get("case_id") or analysis.get("case_id") or input_map.get("case_id"))
    plans = calc.get("plans", [])
    plan_map = {p["plan_id"]: p for p in plans}
    sel_calc = calc.get("selection", {})
    sel_rev = review.get("selection", {})
    recommended = _s(sel_rev.get("recommended_plan") or sel_calc.get("recommended_plan"))

    # ---- comparison matrix
    matrix_plans = []
    mp = (review.get("matrix") or {}).get("plans") or {}
    filled, total = 0, 0
    for p in plans:
        row = mp.get(p["plan_id"], {}) if isinstance(mp, dict) else {}
        cells = {}
        for fid, _label in MATRIX_FIELDS:
            txt = cell_text(row.get(fid))
            cells[fid] = {"text": txt, "status": "stated" if txt else "gap"}
            total += 1
            filled += 1 if txt else 0
        matrix_plans.append({
            "plan_id": p["plan_id"], "version": p["version"], "name": p["name"], "source_ref": p["source_ref"],
            "cells": cells,
            "computed": {
                "cost_total": p["cost"]["total"], "cost_source": p["cost"]["source"],
                "budget_ok": p["budget_check"].get("ok"), "total_days": p["timeline"]["total_days"],
                "deadline_ok": p["timeline"].get("ok"), "risk_score": p["risk"]["risk_score"],
                "high_risks_without_fallback": p["risk"]["high_without_fallback"],
                "score": p["score"], "score_coverage": p["score_coverage"], "rank": p["rank"],
                "verdict": p["verdict"], "blockers": p["blockers"], "conditions": p["conditions"],
                "ethics": p["ethics"], "equipment": p["equipment"],
            },
        })
    matrix = {
        "generated_at": now_iso(), "case_id": case_id, "research_question": calc.get("research_question"),
        "objective": calc.get("objective"),
        "fields": [{"id": fid, "label": label} for fid, label in MATRIX_FIELDS],
        "metrics": calc.get("metrics", []), "weights_source": calc.get("weights_source"),
        "contracts": calc.get("contracts", {}),
        "plans": matrix_plans,
        "completeness": {"plans": len(plans), "fields": len(MATRIX_FIELDS), "cells_filled": filled, "cells_total": total,
                         "ratio": round(filled / total, 3) if total else 0},
    }
    save_json(out / "comparison_matrix.json", matrix)

    # ---- selection.json
    selection = {
        "generated_at": now_iso(), "case_id": case_id,
        "status": sel_rev.get("status") or sel_calc.get("status"),
        "recommended_plan": recommended,
        "ranked_plans": sel_calc.get("ranked", []),
        "ranking": calc.get("ranking", []),
        "scores": {p["plan_id"]: p.get("score") for p in plans},
        "verdicts": {p["plan_id"]: p["verdict"] for p in plans},
        "rationale": sel_rev.get("rationale"),
        "why_not_others": sel_rev.get("why_not_others"),
        "binding_constraints": sel_calc.get("binding_constraints", []),
        "recommended_conditions": (plan_map.get(recommended, {}) or {}).get("conditions", []),
        "recommended_blockers": (plan_map.get(recommended, {}) or {}).get("blockers", []),
        "tie_breaker_used": sel_rev.get("tie_breaker_used"),
        "sensitivity_statement": sel_rev.get("sensitivity_statement"),
        "confidence": sel_rev.get("confidence") or sel_calc.get("confidence"),
        "near_tie": sel_calc.get("near_tie", False),
        "override_reason": sel_rev.get("override_reason"),
        "weights_source": calc.get("weights_source"),
        "sensitivity": calc.get("sensitivity", {}),
        "assumptions": calc.get("assumptions", []),
    }
    save_json(out / "selection.json", selection)

    # ---- plan.json (recommended plan as an executable profile)
    rec_analysis = None
    for p in analysis.get("candidate_plans") or []:
        pid = _s(p.get("plan_id") or p.get("id") or p.get("name"))
        if pid == recommended:
            rec_analysis = p
            break
    if rec_analysis and recommended in plan_map:
        rec_calc = plan_map[recommended]
        plan_out = {
            "generated_at": now_iso(), "case_id": case_id,
            "selected": True, "plan_id": recommended, "version": rec_calc["version"], "name": rec_calc["name"],
            "fields": rec_analysis.get("fields") or {},
            "parameters": (rec_analysis.get("fields") or {}).get("parameters") if isinstance(rec_analysis.get("fields"), dict) else None,
            "metrics": rec_calc.get("metrics"),
            "cost": rec_calc["cost"], "timeline": rec_calc["timeline"],
            "equipment": rec_calc["equipment"], "ethics": rec_calc["ethics"],
            "validations": rec_calc["validations"], "risk": rec_calc["risk"],
            "conditions_to_close": rec_calc["conditions"],
            "blockers": rec_calc["blockers"],
            "source_ref": rec_calc.get("source_ref"),
            "note": "Recommended plan profile. Conditions must be closed and confirmations resolved before execution; not an execution approval.",
        }
    else:
        plan_out = {
            "generated_at": now_iso(), "case_id": case_id, "selected": False,
            "plan_id": "none", "status": sel_calc.get("status"),
            "binding_constraints": sel_calc.get("binding_constraints", []),
            "per_plan_blockers": {p["plan_id"]: p["blockers"] for p in plans},
            "per_plan_conditions": {p["plan_id"]: p["conditions"] for p in plans},
            "minimal_remediation": sel_calc.get("remediation") or [
                "No candidate is feasible under the current contracts. Relax or fix the binding constraints listed above, then re-run the comparison; do not execute an infeasible plan."
            ],
        }
    save_json(out / "plan.json", plan_out)

    # ---- risks.json
    rv_risks = review.get("risks") or []
    risks_out = {
        "generated_at": now_iso(), "case_id": case_id, "recommended_plan": recommended,
        "risk_policy": "high risk needs trigger/mitigation/fallback/escalation; high risk without mitigation or fallback blocks the plan",
        "review_risks": rv_risks,
        "computed_risks": {p["plan_id"]: {"risk_score": p["risk"]["risk_score"], "high_without_fallback": p["risk"]["high_without_fallback"],
                                        "items": p["risk"]["items"]} for p in plans},
        "risk_gate": (calc.get("contracts") or {}).get("risk_gate") or {},
    }
    save_json(out / "risks.json", risks_out)

    # ---- confirmations.json
    confs = review.get("confirmations") or []
    auto = []
    for p in plans:
        for e in p["equipment"]:
            if e["required"] and e["status"] in ("external", "purchase", "outsourced", "procurement", "not_specified", "unknown"):
                auto.append({"plan_id": p["plan_id"], "item": f"equipment {e['id']} ({e['status']})", "why": "availability/lead time not confirmed by the lab", "who": "lab manager"})
            elif e["required"] and e["status"] == "available" and e["wait_days"] > 0:
                auto.append({"plan_id": p["plan_id"], "item": f"equipment {e['id']} booking", "why": f"booking wait {e['wait_days']} d", "who": "facility scheduler"})
        if p["ethics"].get("result") in ("pending", "not_started", "submitted", "in_review", "unknown", "not_specified"):
            auto.append({"plan_id": p["plan_id"], "item": "ethics/safety approval", "why": f"status={p['ethics'].get('result')}; not an approval", "who": "PI / IRB"})
    confirmations = {"generated_at": now_iso(), "case_id": case_id, "items": confs,
                     "auto_pending_items": auto,
                     "note": "Nothing here is an approval or a real vendor quote; all must be confirmed by the named humans."}
    save_json(out / "confirmations.json", confirmations)

    # ---- evidence.json
    quotes = review.get("evidence_quotes") or []
    evidence = {
        "generated_at": now_iso(), "case_id": case_id,
        "case_sha256": input_map.get("case_sha256"),
        "material_files": [{"path": f.get("path"), "kind": f.get("kind")} for f in (materials_meta.get("files") or [])],
        "plan_source_refs": {p["plan_id"]: p.get("source_ref") for p in plans},
        "evidence_quotes": quotes,
        "selection_evidence": (review.get("selection") or {}).get("evidence", []),
        "metric_sources": [{"id": m["id"], "source_ref": m.get("source_ref")} for m in calc.get("metrics", [])],
        "materials_index": "materials.json",
    }
    save_json(out / "evidence.json", evidence)

    # ---- report
    analysis_raw = { _s(p.get("plan_id") or p.get("id") or p.get("name")): p for p in (analysis.get("candidate_plans") or []) }
    L = []
    L.append(f"# 实验方案比较与选择报告 — {case_id}")
    L.append("")
    L.append(f"生成时间：{now_iso()}  ")
    L.append(f"推荐方案：**{recommended}**（状态：{selection['status']}，置信度：{selection.get('confidence')}）")
    L.append("")
    L.append("## 1. 研究问题与目标")
    L.append("")
    L.append(calc.get("research_question") or "(见 task.md)")
    L.append("")
    if calc.get("objective"):
        L.append(calc["objective"])
        L.append("")
    L.append("## 2. 比较口径（评价指标与权重）")
    L.append("")
    if calc.get("metrics"):
        L.append("| 指标 | 方向 | 单位 | 权重 | 归一化权重 | 来源 |")
        L.append("|---|---|---|---|---|---|")
        for m in calc["metrics"]:
            L.append(f"| {esc(m['name'])} (`{m['id']}`) | {m.get('direction')} | {esc(m.get('unit'))} | {m.get('weight')} | {m.get('weight_normalized')} | {esc(m.get('source_ref'))} |")
        L.append("")
        L.append(f"权重来源：**{calc.get('weights_source')}**" + ("（输入未给权重，采用等权并作为假设记录）" if calc.get("weights_source") == "default_equal" else ""))
    else:
        L.append("输入未给出可量化的评价指标；仅做硬约束/成本/时间/风险比较，未计算加权分。")
    L.append("")
    L.append("## 3. 候选方案横向对比")
    L.append("")
    L.append("| 方案 | 版本 | 总成本 | 预算 | 总工期(天) | 期限 | 风险分 | 高风险无兜底 | 得分 | 排名 | 判定 |")
    L.append("|---|---|---:|---|---:|---|---:|---|---:|---|---|---|")
    for p in plans:
        bc = p["budget_check"]
        tl = p["timeline"]
        bstat = "—" if bc.get("ok") is None else ("PASS" if bc["ok"] else "FAIL")
        tstat = "—" if tl.get("ok") is None else ("PASS" if tl["ok"] else "FAIL")
        L.append(f"| {p['plan_id']} | {p.get('version') or ''} | {p['cost']['total'] if p['cost']['total'] is not None else 'unknown'} | {bstat} | {tl['total_days'] if tl['total_days'] is not None else 'unknown'} | {tstat} | {p['risk']['risk_score']:.0f} | {', '.join(p['risk']['high_without_fallback']) or '—'} | {p['score'] if p['score'] is not None else '—'} | {p['rank'] if p['rank'] else '—'} | {p['verdict']} |")
    L.append("")
    L.append("### 3.1 硬约束与条件（逐方案）")
    L.append("")
    for p in plans:
        L.append(f"**{p['plan_id']}**（{p['verdict']}）")
        if p["blockers"]:
            L.append("- 阻断：" + "；".join(p["blockers"]))
        if p["conditions"]:
            L.append("- 条件/待确认：" + "；".join(p["conditions"]))
        if p["unknowns"]:
            L.append("- 未知：" + "、".join(p["unknowns"]))
        if not (p["blockers"] or p["conditions"]):
            L.append("- 无阻断、无待确认条件")
        L.append("")
    L.append("### 3.2 九字段比较矩阵")
    L.append("")
    for fid, label in MATRIX_FIELDS:
        L.append(f"**{label}** (`{fid}`)")
        L.append("")
        for p in plans:
            txt = cell_text((mp.get(p["plan_id"]) or {}).get(fid)) if isinstance(mp, dict) else ""
            L.append(f"- **{p['plan_id']}**：{txt or '（未提供/待补充）'}")
        L.append("")
    L.append("### 3.3 成本与时间核算")
    L.append("")
    for p in plans:
        c = p["cost"]
        tl = p["timeline"]
        items_txt = "; ".join("%s %s x %s" % (i["item"], i["qty"], i["unit_price"]) for i in c["line_items"]) or "无"
        L.append("- **%s**：成本 %s %s（来源：%s；明细：%s）；物料最长货期 %g d，设备等待 %g d，伦理周期 %g d，关键路径 %s d → 总工期 %s d（上限 %s d，差值 %s）。公式：%s。" % (
            p["plan_id"], c["total"], p.get("currency") or "", c["source"], items_txt,
            tl["material_lead_days"], tl["equipment_wait_days"], tl["ethics_lead_days"], tl["steps_days"],
            tl["total_days"], tl["limit_days"], tl.get("margin_days", "—"), tl["formula"]))
    L.append("")
    L.append("## 4. 选择结论与理由")
    L.append("")
    L.append(f"- 推荐：**{recommended}**；状态：**{selection['status']}**；置信度：**{selection.get('confidence')}**")
    L.append(f"- 理由：{sel_rev.get('rationale')}")
    if sel_rev.get("why_not_others"):
        L.append("- 未选其他方案的原因：")
        for pid, why in sel_rev["why_not_others"].items():
            L.append(f"  - **{pid}**：{why}")
    L.append(f"- 必须满足的限制（binding constraints）：{', '.join(sel_calc.get('binding_constraints') or []) or '无'}")
    if (plan_map.get(recommended, {}) or {}).get("conditions"):
        L.append("- 推荐方案的前置条件：")
        for cnd in plan_map[recommended]["conditions"]:
            L.append(f"  - {cnd}")
    if sel_rev.get("tie_breaker_used"):
        L.append(f"- 接近平手时的决胜规则：{sel_rev.get('tie_breaker_used')}")
    L.append(f"- 敏感性说明：{sel_rev.get('sensitivity_statement') or '未提供'}")
    if sel_rev.get("override_reason"):
        L.append(f"- 覆盖重算推荐的理由：{sel_rev.get('override_reason')}")
    L.append("")
    L.append("## 5. 敏感性分析（替换/权重变化时是否换选）")
    L.append("")
    sens = calc.get("sensitivity") or {}
    if sens.get("scenarios"):
        L.append("| 场景 | 排名第一 | 是否改变推荐 |")
        L.append("|---|---|---|")
        for s in sens["scenarios"]:
            L.append(f"| {esc(s['scenario'])} | {s.get('top')} | {'YES' if s.get('changes_recommendation') else 'no'} |")
        L.append("")
        L.append(f"单指标最优：{', '.join(f'{k}={v}' for k, v in (sens.get('metric_winners') or {}).items()) or '无'}")
        L.append("")
        for t in sens.get("tradeoffs") or []:
            if t.get("note"):
                L.append(f"- {t['pair'][0]} vs {t['pair'][1]}：{t['note']}（{t['pair'][0]} 更优：{t['a_better_metrics'] or '—'}；{t['pair'][1]} 更优：{t['b_better_metrics'] or '—'}）")
    else:
        L.append("无可量化指标或可用权重，未做权重敏感性分析；硬约束敏感性见未选原因。")
    L.append("")
    L.append("## 6. 风险与异常处置")
    L.append("")
    if rv_risks:
        L.append("| 方案 | 风险 | 描述 | 可能性 | 影响 | 触发条件 | 缓解 | 兜底 | 升级 |")
        L.append("|---|---|---|---|---|---|---|---|---|")
        for r in rv_risks:
            L.append(f"| {r.get('plan_id')} | {r.get('id')} | {esc(r.get('description'))} | {r.get('likelihood')} | {r.get('impact')} | {esc(r.get('trigger'))} | {esc(r.get('mitigation'))} | {esc(r.get('fallback'))} | {esc(r.get('escalation'))} |")
    else:
        L.append("review.json 未列风险。")
    L.append("")
    L.append("## 7. 确认项（安全、伦理、设备、采购、专家）")
    L.append("")
    if confs:
        L.append("| 项目 | 原因 | 由谁确认 | 来源 |")
        L.append("|---|---|---|---|")
        for c in confs:
            L.append(f"| {esc(c.get('item'))} | {esc(c.get('why'))} | {esc(c.get('who'))} | {esc(c.get('source_ref'))} |")
    else:
        L.append("无待确认项（未经确认的建议不得写成可执行事实）。")
    L.append("")
    L.append("## 8. 依据（逐字引文与来源定位）")
    L.append("")
    if quotes:
        L.append("| 方案 | 来源定位 | 引文 |")
        L.append("|---|---|---|")
        for q in quotes:
            L.append(f"| {q.get('plan_id')} | {esc(q.get('source_ref'))} | {esc(q.get('quote'))} |")
    else:
        L.append("无逐字引文（见 evidence.json）。")
    L.append("")
    L.append("## 9. 未知、局限与假设")
    L.append("")
    for u in review.get("unknowns") or []:
        L.append(f"- 未知：{u}")
    for lim in review.get("limitations") or []:
        L.append(f"- 局限：{lim}")
    for a in calc.get("assumptions") or []:
        L.append(f"- 假设：{a}")
    if calc.get("weights_source") == "default_equal":
        L.append("- 假设：输入未给指标权重，采用等权；权重变化对选择的影响见第 5 节。")
    L.append("")
    L.append("## 10. 复现与文件")
    L.append("")
    for f in ("comparison_matrix.json", "selection.json", "plan.json", "risks.json", "confirmations.json", "calculations.json", "evidence.json", "validation.json", "result.json"):
        L.append(f"- `{f}`")
    L.append("")
    L.append("重算：`python3 scripts/calc_compare.py --work /app/work && python3 scripts/validate_review.py --work /app/work && python3 scripts/assemble_outputs.py --input /input --work /app/work --output /app/output`")
    L.append("")
    report = "\n".join(L)
    save_text(out / "comparison_report.md", report)

    # ---- contract mapping
    contract_fields = (contract_obj or {}).get("fields") or {}
    mapping = map_contract(contract_fields)
    contract_outputs = {}
    for field, target in mapping.items():
        if target != "result.json" and (out / target).exists():
            contract_outputs[field] = target
        elif (out / "result.json").exists():
            contract_outputs[field] = "result.json"
        else:
            contract_outputs[field] = target
        if target != "result.json" and field.lower() in ("", field.lower()) and contract_fields.get(field):
            spec = contract_fields[field]
            s = f"{field} {json.dumps(spec, ensure_ascii=False) if not isinstance(spec, str) else spec}"
            m = re.search(r"([A-Za-z0-9_\-]+\.(?:md|json|txt|csv))", s)
            if m and m.group(1) != target and (out / target).exists():
                shutil.copyfile(out / target, out / m.group(1))
                contract_outputs[field] = m.group(1)

    # ---- result.json
    uncertainties = []
    if sel_calc.get("status") == "no_feasible_plan":
        uncertainties.append("All candidate plans are infeasible under the current contracts; recommendation is 'none' with remediation only.")
    if (plan_map.get(recommended, {}) or {}).get("conditions"):
        uncertainties.append(f"Recommended plan {recommended} is conditionally feasible with {len(plan_map[recommended]['conditions'])} condition(s) to close.")
    if sel_calc.get("near_tie"):
        uncertainties.append("Top two plans are a near tie; selection relies on the stated tie-breaker.")
    if sel_calc.get("confidence") in ("medium", "low"):
        uncertainties.append(f"Selection confidence is {sel_calc.get('confidence')}.")
    for p in plans:
        for u in p.get("unknowns", []):
            uncertainties.append(f"{p['plan_id']}: unknown {u}")
    for u in review.get("unknowns") or []:
        uncertainties.append(_s(u))
    for u in run_notes.get("uncertainties") or []:
        uncertainties.append(_s(u))
    missing_info = []
    for p in plans:
        if p["cost"]["total"] is None:
            missing_info.append(f"{p['plan_id']}: total cost could not be computed")
        if p["timeline"]["total_days"] is None:
            missing_info.append(f"{p['plan_id']}: total duration could not be computed")
    if calc.get("weights_source") == "default_equal":
        missing_info.append("evaluation metric weights were not supplied; equal weights assumed and sensitivity reported")
    for x in run_notes.get("missing_info") or []:
        missing_info.append(_s(x))
    limitations = list(review.get("limitations") or []) + [str(x) for x in (run_notes.get("limitations") or [])]
    limitations.append("Planning scenario: organizer prospective resource/price/booking contracts are not actual lab availability, vendor quotes or safety approvals; no measured future response is claimed.")
    status = "ok" if (validation.get("ok") and calc.get("closure", {}).get("all_plans_judged") and plans) else "partial"
    if not plans:
        status = "failed"

    result = {
        "case_id": case_id,
        "status": status,
        "generated_at": now_iso(),
        "task": "Compare candidate experimental plans on a common matrix (objective, hypothesis, variables, controls, steps/readout, parameters, resources/time/cost, risks, evidence), evaluate hard constraints with real arithmetic, rank by weighted score, test weight sensitivity, and justify one selection.",
        "research_question": calc.get("research_question"),
        "objective": calc.get("objective"),
        "recommended_plan": recommended,
        "selection_status": selection["status"],
        "ranking": calc.get("ranking", []),
        "verdicts": {p["plan_id"]: p["verdict"] for p in plans},
        "scores": {p["plan_id"]: p.get("score") for p in plans},
        "costs": {p["plan_id"]: p["cost"]["total"] for p in plans},
        "total_days": {p["plan_id"]: p["timeline"]["total_days"] for p in plans},
        "binding_constraints": sel_calc.get("binding_constraints", []),
        "confidence": selection.get("confidence"),
        "outputs": contract_outputs or {f: f for f in ("comparison_matrix.json", "selection.json", "plan.json", "risks.json", "confirmations.json", "calculations.json", "evidence.json", "comparison_report.md", "validation.json")},
        "sources": {
            "case_path": input_map.get("case_path"), "case_sha256": input_map.get("case_sha256"),
            "plan_source_refs": {p["plan_id"]: p.get("source_ref") for p in plans},
            "material_files": [f.get("path") for f in (materials_meta.get("files") or [])],
            "evidence_file": "evidence.json",
        },
        "uncertainties": uncertainties,
        "missing_info": missing_info,
        "limitations": limitations,
        "change_records": [
            {"change": "weights_recorded", "source": calc.get("weights_source"), "weights": {m["id"]: m.get("weight_normalized") for m in calc.get("metrics", [])}},
            {"change": "constraint_results", "verdicts": {p["plan_id"]: p["verdict"] for p in plans}},
            {"change": "selection", "recommended": recommended, "override_reason": sel_rev.get("override_reason")},
        ] + list(run_notes.get("change_records") or []),
        "stage_status": {"discover": "ok", "extract": "ok", "calc": True, "validate": bool(validation.get("ok")), "assemble": True},
        "validation": {"ok": bool(validation.get("ok")), "errors": validation.get("errors", []), "warnings": validation.get("warnings", [])},
        "run": {"work_dir": str(work), "output_dir": str(out), "generated_at": now_iso(), "tool": "skill:plan-comparison"},
    }
    for field, fname in contract_outputs.items():
        result[field] = fname
    save_json(out / "result.json", result)
    save_json(out / "validation.json", validation)
    save_json(out / "calculations.json", calc)

    print(f"RECOMMENDED: {recommended} ({selection['status']})  ranking={calc.get('ranking')}")
    print(f"MATRIX: {filled}/{total} cells filled across {len(plans)} plans")
    print(f"CONTRACT: {contract_outputs or '(none; default deliverables written)'}")
    print(f"OUTPUTS: {sorted(p.name for p in out.iterdir() if p.is_file())}")
    if not validation.get("ok"):
        for e in validation.get("errors", []):
            print(f"VALIDATION_ERROR: {e}")
        print(f"FINALIZE: PARTIAL (review gate failed) -> {out}")
        raise SystemExit(1)
    print(f"FINALIZE: PASS -> {out}")


if __name__ == "__main__":
    main()
