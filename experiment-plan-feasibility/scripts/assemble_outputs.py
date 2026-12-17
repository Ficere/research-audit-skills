#!/usr/bin/env python3
"""Assemble /app/output deliverables for the experiment-plan feasibility review.

Writes feasibility_report.md, findings.json, calculations.json, plan.json,
risks.json, evidence.json, checklist.json, result.json (+ contract-mapped files).
Gate must print RESULT: PASS.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditlib import read_json, write_json  # noqa: E402

SEVEN_LABEL = {
    "assumptions_variables": "假设与变量", "controls": "对照组", "equipment_materials": "设备与材料",
    "time_cost": "时间与成本", "parameter_ranges": "参数范围", "risk_exceptions": "风险与异常处置",
    "ethics_safety": "伦理与安全",
}
VERDICT_LABEL = {"feasible": "可行", "conditionally_feasible": "有条件可行", "infeasible": "不可行",
                 "not_assessable": "无法评估"}
SEV_LABEL = {"critical": "严重（阻断）", "major": "重要", "minor": "轻微"}
TYPE_LABEL = {"error": "错误/违反约束", "insufficient_evidence": "证据不足/未说明",
              "suggestion": "建议性意见", "unverifiable": "待复核"}
CAT_LABEL = {
    "budget": "预算", "timeline": "时间", "samples": "样本", "equipment": "设备", "materials": "材料",
    "parameters": "参数范围", "controls": "对照", "variables": "变量/假设", "risk": "风险与异常",
    "ethics": "伦理与安全", "missing_info": "缺失信息", "source_consistency": "来源一致性", "other": "其他",
}


def md_table(rows, header):
    out = ["| " + " | ".join(header) + " |", "|" + "|".join(["---"] * len(header)) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(x).replace("|", "/").replace("\n", " ") for x in r) + " |")
    return out


def fmt(x):
    if x is None:
        return "—"
    if isinstance(x, float):
        return f"{x:g}"
    return str(x)


def build_report(case_id, status, materials, analysis, calcs, review, validation, now):
    L = []
    add = L.append
    add("# 实验方案可行性评估报告")
    add("")
    add(f"- **case_id**: `{case_id}`")
    add(f"- **运行状态 (status)**: `{status}`")
    add(f"- **生成时间 (UTC)**: {now}")
    add(f"- **研究目标**: {analysis.get('objective', '（见输入材料）')}")
    add(f"- **材料**: " + "; ".join(f"{d.get('file')}（{d.get('blocks', 0)} 块）" for d in (materials.get("documents") or []))
        + f"；case.json 顶层键: {materials.get('case_json_top_keys', [])}")
    add("")

    plans = calcs.get("plans") or []
    pvs = {str(p.get("plan_id")): p for p in (review.get("plan_verdicts") or [])}
    rec = review.get("recommended_plan")
    add("## 1. 结论摘要")
    add("")
    add(str(review.get("summary") or ""))
    add("")
    if rec:
        rp = next((p for p in plans if str(p.get("plan_id")) == str(rec)), {})
        add(f"- **推荐方案**: `{rec}`（{VERDICT_LABEL.get(rp.get('verdict'), rp.get('verdict'))}）")
    else:
        add("- **推荐方案**: 无（见各方案不可行/待确认原因）")
    if plans:
        add("- **方案对比**（重算结果 + 审查判定）:")
        rows = []
        for p in plans:
            pid = str(p.get("plan_id"))
            pv = pvs.get(pid, {})
            ch = p.get("checks", {})
            b = ch.get("budget", {})
            t = ch.get("timeline", {})
            s = ch.get("samples", {})
            rows.append([pid, p.get("version", ""),
                         VERDICT_LABEL.get(pv.get("verdict", p.get("verdict")), pv.get("verdict", p.get("verdict"))),
                         f"{fmt(b.get('total_cost'))} / {fmt(b.get('limit'))} {b.get('currency', '')}".strip(),
                         f"{fmt(t.get('total_days'))} / {fmt(t.get('limit_days'))} d",
                         f"{fmt(s.get('usable'))} / {fmt(s.get('required'))}",
                         "; ".join((p.get("blockers") or [])[:2]) or "—"])
        L.extend(md_table(rows, ["方案", "版本", "判定", "预算(实际/上限)", "工期(实际/上限)", "样本(可用/需求)", "主要阻断"]))
    add("")

    add("## 2. 七类约束覆盖与结论")
    add("")
    seven = review.get("seven_constraints") or {}
    rows = []
    for key, label in SEVEN_LABEL.items():
        v = seven.get(key) or {}
        rows.append([label + f" (`{key}`)", v.get("status", "unknown"), ", ".join(v.get("finding_ids") or []) or "—",
                     v.get("summary", "")])
    L.extend(md_table(rows, ["约束类别", "状态", "关联问题", "摘要"]))
    add("")
    add("> 状态 `gap` = 存在问题/条件未满足；`unknown` = 无法从材料判断（不是“满足”）；`not_applicable` = 本方案不涉及。")
    add("")

    add("## 3. 逐条问题、依据与计算")
    add("")
    findings = review.get("findings") or []
    if findings:
        rows = []
        for f in findings:
            rows.append([f.get("id"), f.get("plan_id", "—"), SEV_LABEL.get(f.get("severity"), f.get("severity")),
                         CAT_LABEL.get(f.get("category"), f.get("category")), TYPE_LABEL.get(f.get("type"), f.get("type")),
                         f.get("title")])
        L.extend(md_table(rows, ["ID", "方案", "严重度", "类别", "类型", "问题"]))
        add("")
        for f in findings:
            add(f"### {f.get('id')} [{SEV_LABEL.get(f.get('severity'), f.get('severity'))}] "
                f"[{CAT_LABEL.get(f.get('category'), f.get('category'))}/{TYPE_LABEL.get(f.get('type'), f.get('type'))}] "
                f"{f.get('title')}（方案 `{f.get('plan_id', '—')}`）")
            add("")
            ev = f.get("evidence") or {}
            add(f"- **来源定位**: `{ev.get('source_ref', '')}`")
            if ev.get("quote"):
                add("- **材料原文**:")
                for line in str(ev["quote"]).splitlines():
                    add(f"  > {line}")
            if ev.get("value") is not None:
                add(f"- **来源取值**: `{json.dumps(ev.get('value'), ensure_ascii=False)}`")
            calc = f.get("calculation")
            if isinstance(calc, dict):
                add(f"- **计算**: `{calc.get('formula', '')}`；输入 `{json.dumps(calc.get('inputs', {}), ensure_ascii=False)}` "
                    f"→ 结果 `{fmt(calc.get('result'))}`；限值 `{fmt(calc.get('limit'))}` {calc.get('unit', '')}；"
                    f"判定 `{calc.get('verdict', '')}`")
            add(f"- **判断依据**: {f.get('why', '')}")
            add(f"- **修改/处置建议**: {f.get('suggestion', '')}")
            add("")
    else:
        add("（无问题条目）")
        add("")

    add("## 4. 推荐方案 / 可执行实验方案")
    add("")
    plan = review.get("plan") or {}
    add(f"- **假设**: {plan.get('hypothesis', '')}")
    var = plan.get("variables") or {}
    add(f"- **变量**: 自变量 {var.get('independent', [])}；因变量 {var.get('dependent', [])}；控制变量 {var.get('controlled', [])}")
    add(f"- **对照**: " + "; ".join(str(c) if isinstance(c, str) else json.dumps(c, ensure_ascii=False) for c in (plan.get("controls") or [])))
    add(f"- **版本依据**: {plan.get('version_basis', '')}")
    add("- **步骤**:")
    for s in plan.get("steps") or []:
        if isinstance(s, str):
            add(f"  - {s}")
        else:
            deps = s.get("depends_on") or []
            add(f"  - `{s.get('id', '')}` {s.get('name', '')}；时长 {s.get('duration_days', '')} d"
                + (f" × {s.get('runs')} 次" if s.get("runs") else "")
                + (f"；等待 {s.get('waiting_days', 0)} d" if s.get("waiting_days") else "")
                + (f"；依赖 {deps}" if deps else "")
                + (f"；设备 {s.get('equipment_id')}" if s.get("equipment_id") else "")
                + (f"；参数 {json.dumps(s.get('parameters'), ensure_ascii=False)}" if s.get("parameters") else "")
                + (f"；来源 `{s.get('source_ref')}`" if s.get("source_ref") else ""))
    add("- **参数**: " + json.dumps(plan.get("parameters") or {}, ensure_ascii=False))
    add("- **资源**:")
    for r in plan.get("resources") or []:
        add(f"  - {r if isinstance(r, str) else json.dumps(r, ensure_ascii=False)}")
    add("- **判读标准**:")
    for d in plan.get("decision_criteria") or []:
        add(f"  - {d}")
    add("")

    add("## 5. 风险与异常处置")
    add("")
    risks = review.get("risks") or []
    if risks:
        rows = []
        for r in risks:
            rows.append([r.get("id", ""), r.get("plan_id", ""), r.get("risk", ""), r.get("severity", ""),
                         r.get("trigger", ""), r.get("mitigation", ""), r.get("fallback", ""),
                         r.get("escalation", r.get("owner", ""))])
        L.extend(md_table(rows, ["ID", "方案", "风险", "严重度", "触发条件", "缓解措施", "降级/替代", "升级/负责人"]))
    else:
        add("（未列出风险）")
    add("")

    add("## 6. 待确认项（不得当作已满足）")
    add("")
    confs = review.get("confirmations") or []
    if confs:
        rows = []
        for c in confs:
            if isinstance(c, str):
                c = {"item": c}
            rows.append([c.get("id", ""), c.get("item") or c.get("what", ""), c.get("why") or c.get("detail", ""),
                         c.get("who", c.get("owner", "")), c.get("source_ref", "")])
        L.extend(md_table(rows, ["ID", "确认项", "原因", "责任方", "依据"]))
    else:
        add("（无）")
    add("")

    add("## 7. 缺失信息与限制")
    add("")
    missing = review.get("missing_info") or []
    if missing:
        add("**方案/材料缺失信息**：")
        for m in missing:
            add(f"- {m}")
    else:
        add("- 无记录的缺失信息。")
    add("")
    limits = review.get("limitations") or []
    if limits:
        add("**本轮审查的限制**：")
        for m in limits:
            add(f"- {m}")
    else:
        add("- 无限制记录（请确认是否确已核对全部材料与契约）。")
    add("")

    add("## 8. 方法与可复核记录")
    add("")
    add("- 流程：`discover_input` → `extract_docs`（材料块 + JSON 事实表）→ 人工/Agent 整理 `analysis.json` "
        "（方案版本、资源/价格/排期契约、参数域、必需验证）→ `calc_checks`（确定性算术）→ "
        "`validate_review`（逐条校验来源定位、算术一致性、七类覆盖）→ `assemble_outputs`。")
    add("- 计算公式：费用 = Σ(数量×单价)；工期 = 步骤关键路径 + max(材料货期, 审批周期) + 设备预约等待；"
        "样本可用量 = 可得样本 × 得率；参数按 finite domain 判定；每项重算写在 `calculations.json`。")
    add("- 审查结论基于重算结果；与重算不一致的判定需在 `plan_verdicts[].override_reason` 说明。")
    add(f"- 校验：{validation.get('counts', {})}，错误 {len(validation.get('errors') or [])}，"
        f"警告 {len(validation.get('warnings') or [])}。")
    add("- 中间产物在 `/app/work`：`materials.txt`、`case.pretty.json`、`case_tables.txt`、`facts.json`、"
        "`analysis.json`、`calculations.json`、`feasibility_review.json`、`review.validated.json`、"
        "`validation_report.json`、`checklist.json`、`run_notes.json`。")
    add("")
    return "\n".join(L) + "\n"


def norm_checklist(checklist, findings):
    cats = ["assumptions_variables", "controls", "equipment_materials", "time_cost",
            "parameter_ranges", "risk_exceptions", "ethics_safety"]
    by_map = {"assumptions_variables": ["variables"], "controls": ["controls"],
              "equipment_materials": ["equipment", "materials"], "time_cost": ["budget", "timeline"],
              "parameter_ranges": ["parameters"], "risk_exceptions": ["risk"], "ethics_safety": ["ethics"]}
    out = []
    provided = {}
    if isinstance(checklist, dict):
        entries = checklist.get("checks") or checklist.get("items") or checklist.get("categories") or []
        if isinstance(entries, dict):
            entries = [{"category": k, **v} if isinstance(v, dict) else {"category": k, "status": v} for k, v in entries.items()]
    elif isinstance(checklist, list):
        entries = checklist
    else:
        entries = []
    for e in entries or []:
        if not isinstance(e, dict):
            continue
        key = str(e.get("category") or e.get("check") or "")
        provided[key] = e
    for c in cats:
        found = [f["id"] for f in findings if f.get("category") in by_map[c]]
        e = provided.get(c) or provided.get(SEVEN_LABEL[c]) or {}
        st = e.get("status") or ("issues_found" if found else "not_recorded")
        out.append({"category": c, "label": SEVEN_LABEL[c], "status": st,
                    "findings": found, "method": e.get("method", ""), "note": e.get("note", "")})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    args = ap.parse_args()
    work, outdir = Path(args.work), Path(args.output)
    outdir.mkdir(parents=True, exist_ok=True)
    manifest = read_json(work / "input_manifest.json", {}) or {}
    materials = read_json(work / "materials.json", {}) or {}
    analysis = read_json(work / "analysis.json", {}) or {}
    calcs = read_json(work / "calculations.json", {}) or {}
    validated = read_json(work / "review.validated.json", None)
    validation = read_json(work / "validation_report.json", {}) or {}
    notes = read_json(work / "run_notes.json", {}) or {}
    checklist = read_json(work / "checklist.json", None)
    case_id = manifest.get("case_id") or analysis.get("case_id") or "unknown-case"
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    gate_errors = []
    if validated is None:
        gate_errors.append("review.validated.json missing: run validate_review.py on work/feasibility_review.json")
        review = {"case_id": case_id, "summary": "", "plan_verdicts": [], "seven_constraints": {}, "findings": [],
                  "plan": {}, "risks": [], "confirmations": [], "missing_info": [], "limitations": []}
    else:
        review = validated.get("review") or {}
    if validation.get("errors"):
        gate_errors.append(f"validation errors remain ({len(validation['errors'])}): {validation['errors'][:2]}")
    if not materials.get("blocks") and not materials.get("json_leaves"):
        status = "failed"
    elif validation.get("errors") or validation.get("warnings") and not calcs.get("plans"):
        status = "partial"
    elif notes.get("partial") or notes.get("truncated"):
        status = "partial"
    else:
        status = "ok"
    if not calcs.get("plans"):
        gate_errors.append("calculations.json has no plans")
    if not review.get("plan_verdicts"):
        gate_errors.append("review has no plan_verdicts")

    findings = review.get("findings") or []
    checks = norm_checklist(checklist, findings)
    sev_counts = {s: sum(1 for f in findings if f.get("severity") == s) for s in ("critical", "major", "minor")}
    summary = {
        "recommended_plan": review.get("recommended_plan"),
        "plan_verdicts": {str(p.get("plan_id")): p.get("verdict") for p in (review.get("plan_verdicts") or [])},
        "findings_total": len(findings),
        "severity": sev_counts,
        "recomputed_verdicts": {str(p.get("plan_id")): p.get("verdict") for p in (calcs.get("plans") or [])},
        "seven_constraints_status": {k: (v.get("status") if isinstance(v, dict) else v)
                                     for k, v in (review.get("seven_constraints") or {}).items()},
        "confirmations": len(review.get("confirmations") or []),
        "missing_info": len(review.get("missing_info") or []),
    }

    findings_doc = {"case_id": case_id, "generated_at": now, "status": status, "summary": summary, "findings": findings}
    plan_doc = {
        "case_id": case_id, "generated_at": now, "status": status,
        "recommended_plan": review.get("recommended_plan"),
        "plan_verdicts": review.get("plan_verdicts") or [],
        "seven_constraints": review.get("seven_constraints") or {},
        "plan": review.get("plan") or {},
        "calculations": [{"plan_id": p.get("plan_id"), "verdict": p.get("verdict"),
                          "budget": p.get("checks", {}).get("budget"),
                          "timeline": p.get("checks", {}).get("timeline"),
                          "samples": p.get("checks", {}).get("samples"),
                          "parameters": p.get("checks", {}).get("parameters"),
                          "equipment": p.get("checks", {}).get("equipment"),
                          "ethics": p.get("checks", {}).get("ethics"),
                          "required_validation": p.get("checks", {}).get("required_validation"),
                          "blockers": p.get("blockers"), "conditions": p.get("conditions")}
                         for p in (calcs.get("plans") or [])],
    }
    risks_doc = {"case_id": case_id, "generated_at": now, "status": status,
                 "risks": review.get("risks") or [], "confirmations": review.get("confirmations") or [],
                 "missing_info": review.get("missing_info") or []}
    evidence_doc = {
        "case_id": case_id, "generated_at": now, "status": status,
        "sources": materials.get("documents") or [], "case_tables": materials.get("tables") or [],
        "evidence": [{"finding_id": f.get("id"), "plan_id": f.get("plan_id"), "evidence": f.get("evidence"),
                      "calculation": f.get("calculation"), "why": f.get("why")} for f in findings],
        "confirmations": review.get("confirmations") or [],
        "limitations": review.get("limitations") or [],
        "unverified": validation.get("warnings") or [],
    }
    checklist_doc = {"case_id": case_id, "generated_at": now, "categories": checks,
                     "note": "not_recorded = no explicit check record; do not treat it as satisfied."}
    report_md = build_report(case_id, status, materials, analysis, calcs, review, validation, now)

    # base artifacts
    write_json(outdir / "findings.json", findings_doc)
    write_json(outdir / "calculations.json", {"case_id": case_id, "generated_at": now, "status": status,
                                              "plans": calcs.get("plans") or [],
                                              "ranking": calcs.get("ranking") or [],
                                              "recommended_order": calcs.get("recommended_order") or []})
    write_json(outdir / "plan.json", plan_doc)
    write_json(outdir / "risks.json", risks_doc)
    write_json(outdir / "evidence.json", evidence_doc)
    write_json(outdir / "checklist.json", checklist_doc)
    (outdir / "feasibility_report.md").write_text(report_md, encoding="utf-8")
    (outdir / "review_report.md").write_text(report_md, encoding="utf-8")

    contract = manifest.get("output_contract") or {}
    artifact_by_kind = {
        "findings": findings_doc, "plan": plan_doc, "risks": risks_doc, "calculations":
            {"case_id": case_id, "generated_at": now, "status": status, "plans": calcs.get("plans") or []},
        "review_report": report_md, "evidence": evidence_doc, "checklist": checklist_doc,
        "audit_log": "# audit log\n\n" + "\n".join(f"- {k}: {v}" for k, v in
                                                    {"case_id": case_id, "status": status, "generated_at": now,
                                                     "findings": len(findings),
                                                     "validation_errors": len(validation.get("errors") or []),
                                                     "validation_warnings": len(validation.get("warnings") or [])}.items()) + "\n",
    }
    contract_outputs = {}
    for field, info in contract.items():
        kind = info.get("kind") or "review_report"
        fname = info.get("filename") or "feasibility_report.md"
        if kind == "result" or fname == "result.json":
            contract_outputs[field] = fname
            continue
        content = artifact_by_kind.get(kind, report_md)
        ext = fname.rsplit(".", 1)[-1].lower() if "." in fname else "md"
        if ext == "json":
            write_json(outdir / fname, content)
        else:
            text = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False, indent=2)
            (outdir / fname).write_text(text if text.endswith("\n") else text + "\n", encoding="utf-8")
        contract_outputs[field] = fname

    result = {
        "case_id": case_id, "status": status, "generated_at": now, "summary": summary,
        "outputs": contract_outputs, "plan_verdicts": review.get("plan_verdicts") or [],
        "recommended_plan": review.get("recommended_plan"),
        "seven_constraints": review.get("seven_constraints") or {},
        "finding_items": findings, "plan": review.get("plan") or {},
        "risks": review.get("risks") or [], "confirmations": review.get("confirmations") or [],
        "missing_info": review.get("missing_info") or [], "limitations": review.get("limitations") or [],
        "sources": {"documents": materials.get("documents") or [], "json_tables": materials.get("tables") or [],
                    "case_json_top_keys": materials.get("case_json_top_keys") or []},
        "run": {"skill": "experiment-plan-feasibility-review", "work_dir": str(work),
                "input_case": manifest.get("case_json"), "task_md": manifest.get("task_md")},
    }
    for field, fname in contract_outputs.items():
        result[field] = fname
    write_json(outdir / "result.json", result)

    # gate
    if not (review.get("plan_verdicts")):
        pass
    for field, fname in contract_outputs.items():
        p = outdir / fname
        if not p.exists() or p.stat().st_size == 0:
            gate_errors.append(f"contract output missing/empty: {field} -> {fname}")
    for f in findings:
        if not (f.get("evidence") or {}).get("source_ref"):
            gate_errors.append(f"{f.get('id')}: missing evidence.source_ref")
    rp = outdir / "result.json"
    if not rp.exists():
        gate_errors.append("result.json not written")

    print(f"STATUS: {status}")
    print(f"FINDINGS: {len(findings)} severity={sev_counts}")
    print(f"CONTRACT: {contract_outputs or '(none; defaults written)'}")
    print("FILES:", sorted(p.name for p in outdir.iterdir() if p.is_file()))
    for e in gate_errors:
        print("GATE_ERROR:", e)
    print("RESULT: PASS" if not gate_errors else "RESULT: FAIL")
    return 0 if not gate_errors else 1


if __name__ == "__main__":
    sys.exit(main())
