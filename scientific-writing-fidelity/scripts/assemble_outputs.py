#!/usr/bin/env python3
"""Assemble /app/output deliverables for the faithful rewriting skill.

Writes: replacement_text.md, fidelity_checklist.md, fidelity_checklist.json,
rewrites.json, rewrite_report.md, evidence.json, checklist.json, result.json
(+ every output_contract field mapped to a file).
Outer unified fields preserved in result.json: case_id, result, evidence, status, uncertainties.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditlib import read_json, write_json  # noqa: E402

CAT_ORDER = ["事实与数据（数字/单位）", "研究状态（计划/假设/示例/已完成）", "引文与归属",
             "证据关系与论断强度", "否定、条件与范围", "术语、单位与锁定文本", "编辑范围（仅该编号段）",
             "去 AI 味改写效果"]


def build_report(case_id, task_status, doc, validated, validation, now):
    L = []
    add = L.append
    summary = validation.get("summary", {})
    add("# 科研写作保真改写报告：AI 特征如何改得更好")
    add("")
    add(f"- **case_id**: `{case_id}`")
    add(f"- **状态 (status)**: `{task_status}`")
    add(f"- **生成时间 (UTC)**: {now}")
    src = doc.get("source") or {}
    add(f"- **原稿**: `{src.get('file')}`（sha256={str(src.get('sha256'))[:16]}…，段落 {doc.get('paragraph_count')}，编号目标 {doc.get('target_count')}）")
    add("")
    add("## 1. 摘要")
    add("")
    add(f"- 处理目标 {summary.get('targets_rewritten', 0)}/{summary.get('targets_expected', doc.get('target_count', 0))} 段；"
        f"改写 {summary.get('changed', 0)} 段，保留原句 {summary.get('kept_original', 0)} 段；"
        f"校验错误 {summary.get('errors', 0)}，警告 {summary.get('warnings', 0)}。")
    add(f"- AI 特征指标（全部目标合计）：套话命中 {summary.get('boilerplate_before', 0)} → {summary.get('boilerplate_after', 0)}；"
        f"字符数 {summary.get('chars_before', 0)} → {summary.get('chars_after', 0)}。")
    add("- 仅处理编号段落（E01–E08），未编号上下文段落不改；每段替换稿与保真核对表见第 3、4 节及 `replacement_text.md` / `fidelity_checklist.*`。")
    add("")
    add("## 2. 目标段与改写摘要")
    add("")
    rows = []
    for t in validated.get("targets") or []:
        sb, sa = t.get("style_before") or {}, t.get("style_after") or {}
        rows.append([t.get("target_id"), t.get("paragraph_id"),
                     "保留原句" if (t.get("kept_original") and not t.get("changed")) else "已改写",
                     f"{sb.get('chars', '')}→{sa.get('chars', '')}",
                     f"{sb.get('boilerplate_hits', '')}→{sa.get('boilerplate_hits', '')}",
                     "; ".join(str(x) for x in (t.get("ai_issues") or []))[:80] or "—",
                     t.get("confidence", "")])
    if rows:
        add("| 目标 | 段落 | 处理 | 字符 | 套话 | 处理的 AI 特征 | 置信度 |")
        add("|---|---|---|---|---|---|---|")
        for r in rows:
            add("| " + " | ".join(str(x).replace("|", "/") for x in r) + " |")
    else:
        add("（无目标）")
    add("")
    add("## 3. 逐段前后对照")
    add("")
    for t in validated.get("targets") or []:
        add(f"### {t.get('target_id')}（{t.get('paragraph_id')}）")
        add("")
        add("- **编辑目标/委托**: " + (str(t.get("edit_goal") or "").strip() or "（未填写）"))
        add("- **原稿**:")
        add(f"  > {t.get('original', '')}")
        add("- **改写稿**:")
        add(f"  > {t.get('replacement', '')}")
        if t.get("kept_original"):
            add(f"- **保留原句理由**: {t.get('keep_reason', '')}")
        if t.get("ai_issues"):
            add("- **处理的 AI 特征**: " + "; ".join(str(x) for x in t.get("ai_issues")))
        if t.get("preserved_points"):
            add("- **保真要点**: " + "; ".join(str(x) for x in t.get("preserved_points")))
        delta = t.get("style_delta") or {}
        add(f"- **风格指标变化**: 字符 {delta.get('chars', '')}；句数 {delta.get('sentences', '')}；"
            f"套话 {delta.get('boilerplate_hits', '')}；重复 5-gram {delta.get('repeated_5grams', '')}；"
            f"名词化 {delta.get('nominalization', '')}；长度比 {t.get('length_ratio', '')}")
        if t.get("uncertainties"):
            add("- **该段不确定项**: " + "; ".join(str(x) for x in t["uncertainties"]))
        add("")
    add("## 4. 保真核对表")
    add("")
    add("| 目标 | 核对类别 | 结论 | 原稿依据 | 改稿依据 | 备注 |")
    add("|---|---|---|---|---|---|")
    for t in validated.get("targets") or []:
        for r in t.get("checklist_rows") or []:
            vals = [t.get("target_id"), r.get("category"), r.get("verdict"),
                    str(r.get("original_evidence", ""))[:120], str(r.get("rewrite_evidence", ""))[:120],
                    str(r.get("note", ""))[:160]]
            add("| " + " | ".join(v.replace("|", "/").replace("\n", " ") for v in vals) + " |")
    add("")
    add("> 结论取值：`preserved` 已保真；`needs_review` 需复核；`not_applicable` 本段不涉及。"
        "自动核对覆盖数字/单位、研究状态、引文、论断强度、否定与范围、术语/锁定文本、编辑范围与风格指标；语义保真要点见各段 `preserved_points`。")
    add("")
    add("## 5. 校验记录与不确定项")
    add("")
    errs = validation.get("errors") or []
    warns = validation.get("warnings") or []
    if errs:
        add("**校验错误**：")
        for e in errs:
            add(f"- {e}")
    else:
        add("- 校验错误：无。")
    if warns:
        add("**校验警告 / 待复核**：")
        for w in warns:
            add(f"- {w}")
    else:
        add("- 校验警告：无。")
    unc = list(validated.get("uncertainties") or [])
    for t in validated.get("targets") or []:
        for u in t.get("uncertainties") or []:
            unc.append(f"{t.get('target_id')}: {u}")
    if unc:
        add("**不确定项**：")
        for u in unc:
            add(f"- {u}")
    add("")
    add("## 6. 方法与可复核记录")
    add("")
    add("- 流程：`discover_input` → `extract_case`（Word 段落/编号目标/黄色高亮/批注/表格 + case.json 事实表）→ "
        "Agent 逐目标读原段与编辑要求、列保护点、改写 → 写 `rewrites.json` → `validate_rewrites`"
        "（数字、引文、论断强度、研究状态、否定、单位/术语、锁定文本、编辑范围、风格指标）→ `assemble_outputs`。")
    add("- 原稿与来源：`doc.json`（每段 `[pNNN]`、目标 `E01`–`E08` 与高亮表达）、`doc.txt`、`case.pretty.json`、"
        "`case_tables.txt`、`facts.json`；原稿 sha256 见上。")
    add("- 复算指标：套话正则命中数、重复 5-gram、名词化、连接词开头、句长/字符数，见每段 `style_before/style_after`。")
    add("- 校验规则：原稿数字须全部保留且不得新增数字；引文（作者-年份/编号）落点不得移动或新增；"
        "hedge/强断言/因果措辞集合必须保持；研究状态（计划/假设/示例/进行中）不得丢失、不得新增“已完成”；"
        "否定不得删除；单位/希腊符号/锁定文本不得丢失；仅输出编号段落。")
    add("")
    return "\n".join(L) + "\n"


def build_replacement_md(validated):
    L = ["# 逐段替换稿（仅编号段落；可直接替换原稿对应段）", ""]
    for t in validated.get("targets") or []:
        L.append(f"## {t.get('target_id')}（{t.get('paragraph_id')}）")
        L.append("")
        L.append(t.get("replacement", ""))
        L.append("")
    return "\n".join(L).rstrip() + "\n"


def build_checklist_md(validated):
    L = ["# 保真核对表", "",
         "| 目标 | 段落 | 核对类别 | 结论 | 原稿依据 | 改稿依据 | 备注 |",
         "|---|---|---|---|---|---|---|"]
    for t in validated.get("targets") or []:
        for r in t.get("checklist_rows") or []:
            vals = [t.get("target_id"), t.get("paragraph_id"), r.get("category"), r.get("verdict"),
                    str(r.get("original_evidence", ""))[:140], str(r.get("rewrite_evidence", ""))[:140],
                    str(r.get("note", ""))[:200]]
            L.append("| " + " | ".join(v.replace("|", "/").replace("\n", " ") for v in vals) + " |")
    L.append("")
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    args = ap.parse_args()
    work, outdir = Path(args.work), Path(args.output)
    outdir.mkdir(parents=True, exist_ok=True)
    manifest = read_json(work / "input_manifest.json", {}) or {}
    doc = read_json(work / "doc.json", {}) or {}
    validated = read_json(work / "rewrites.validated.json", None)
    validation = read_json(work / "validation_report.json", {}) or {}
    raw = read_json(work / "rewrites.json", {}) or {}
    notes = read_json(work / "run_notes.json", {}) or {}
    case_id = manifest.get("case_id") or doc.get("case_id") or "unknown-case"
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    errors = []
    if validated is None:
        validated = {"case_id": case_id, "targets": [], "uncertainties": [], "validation": {}}
        errors.append("rewrites.validated.json missing: run validate_rewrites.py on work/rewrites.json first")
    if validation.get("errors"):
        errors.append(f"validation has {len(validation['errors'])} errors; fix rewrites and re-run")
    targets = validated.get("targets") or []
    doc_targets = doc.get("targets") or []
    if not doc_targets:
        task_status = "failed"
    elif errors or len(targets) < len(doc_targets):
        task_status = "partial"
    else:
        task_status = "success"

    uncertainties = list(validated.get("uncertainties") or [])
    for t in targets:
        for u in t.get("uncertainties") or []:
            uncertainties.append(f"{t.get('target_id')}: {u}")
    for w in validation.get("warnings") or []:
        uncertainties.append(w)
    for u in notes.get("uncertainties") or []:
        uncertainties.append(u)

    replacement_md = build_replacement_md(validated)
    checklist_md = build_checklist_md(validated)
    checklist_json = {"case_id": case_id, "generated_at": now, "status": task_status,
                      "targets": [{"target_id": t.get("target_id"), "paragraph_id": t.get("paragraph_id"),
                                   "kept_original": bool(t.get("kept_original")), "changed": bool(t.get("changed")),
                                   "rows": t.get("checklist_rows") or []} for t in targets]}
    rewrites_doc = {"case_id": case_id, "generated_at": now, "status": task_status,
                    "summary": validation.get("summary", {}),
                    "targets": [{"target_id": t.get("target_id"), "paragraph_id": t.get("paragraph_id"),
                                 "original": t.get("original"), "replacement": t.get("replacement"),
                                 "changed": t.get("changed"), "kept_original": t.get("kept_original"),
                                 "keep_reason": t.get("keep_reason", ""), "edit_goal": t.get("edit_goal", ""),
                                 "ai_issues": t.get("ai_issues"), "preserved_points": t.get("preserved_points"),
                                 "length_ratio": t.get("length_ratio"),
                                 "style_before": t.get("style_before"), "style_after": t.get("style_after"),
                                 "confidence": t.get("confidence")} for t in targets]}
    evidence = {
        "case_id": case_id, "generated_at": now, "status": task_status,
        "source": doc.get("source", {}), "documents": doc.get("documents", []),
        "target_paragraphs": [{"target_id": t.get("target_id"), "paragraph_id": t.get("paragraph_id"),
                               "highlights": next((x.get("highlights") for x in doc_targets if x["target_id"] == t.get("target_id")), [])}
                              for t in targets],
        "validation": validation,
        "style_metrics_by_target": [{"target_id": t.get("target_id"), "before": t.get("style_before"),
                                     "after": t.get("style_after")} for t in targets],
        "uncertainties": uncertainties,
    }
    report_md = build_report(case_id, task_status, doc, validated, validation, now)

    write_json(outdir / "rewrites.json", rewrites_doc)
    write_json(outdir / "fidelity_checklist.json", checklist_json)
    (outdir / "fidelity_checklist.md").write_text(checklist_md, encoding="utf-8")
    (outdir / "replacement_text.md").write_text(replacement_md, encoding="utf-8")
    (outdir / "rewrite_report.md").write_text(report_md, encoding="utf-8")
    write_json(outdir / "evidence.json", evidence)
    write_json(outdir / "checklist.json", checklist_json)

    contract = manifest.get("output_contract") or {}
    artifact_by_kind = {
        "rewrites": rewrites_doc, "replacement": replacement_md, "checklist": checklist_json,
        "review_report": report_md, "evidence": evidence,
        "audit_log": "# audit log\n\n" + "\n".join(f"- {k}: {v}" for k, v in {
            "case_id": case_id, "status": task_status, "generated_at": now,
            "targets": len(targets), "validation_errors": len(validation.get("errors") or []),
            "validation_warnings": len(validation.get("warnings") or [])}.items()) + "\n",
    }
    contract_outputs = {}
    for field, info in contract.items():
        kind = info.get("kind") or "review_report"
        fname = info.get("filename") or "rewrite_report.md"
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
        "case_id": case_id,
        "status": task_status,
        "status_reason": ("all targets rewritten and passed fidelity checks" if task_status == "success"
                          else "rewrites incomplete or validation errors remain" if task_status == "partial"
                          else "no readable Word targets found"),
        "result": {
            "format": "per-paragraph replacement text + fidelity checklist",
            "targets": [{"target_id": t.get("target_id"), "paragraph_id": t.get("paragraph_id"),
                         "original": t.get("original"), "replacement": t.get("replacement"),
                         "changed": t.get("changed"), "kept_original": t.get("kept_original"),
                         "keep_reason": t.get("keep_reason", ""), "edit_goal": t.get("edit_goal", ""),
                         "ai_issues": t.get("ai_issues") or [],
                         "preserved_points": t.get("preserved_points") or [],
                         "checklist": t.get("checklist_rows") or []} for t in targets],
            "checklist": checklist_json["targets"],
            "replacement_file": "replacement_text.md",
            "checklist_file": "fidelity_checklist.md",
        },
        "evidence": evidence,
        "uncertainties": uncertainties,
        "generated_at": now,
        "summary": validation.get("summary", {}),
        "outputs": contract_outputs,
        "sources": {"doc": doc.get("source", {}), "documents": doc.get("documents", []),
                    "case_json": doc.get("case_json")},
        "run": {"skill": "scientific-writing-faithful-rewriting", "work_dir": str(work),
                "input_case": manifest.get("case_json"), "task_md": manifest.get("task_md")},
    }
    for field, fname in contract_outputs.items():
        if field == "result":
            result["result_file"] = fname
            continue
        result[field] = fname
    write_json(outdir / "result.json", result)

    # gate
    gate_errors = list(errors)
    if not doc_targets:
        gate_errors.append("no E01.. targets found in the Word manuscript")
    if len(targets) < len(doc_targets) and doc_targets:
        gate_errors.append(f"only {len(targets)}/{len(doc_targets)} targets processed")
    for field, fname in contract_outputs.items():
        p = outdir / fname
        if not p.exists() or p.stat().st_size == 0:
            gate_errors.append(f"contract output missing/empty: {field} -> {fname}")
    for need in ("case_id", "result", "evidence", "status", "uncertainties"):
        if need not in result:
            gate_errors.append(f"result.json missing outer field '{need}'")
    if task_status == "failed":
        gate_errors.append("no readable Word targets: review failed")
    print(f"STATUS: {task_status}")
    print(f"TARGETS: {len(targets)}/{len(doc_targets)}  changed={sum(1 for t in targets if t.get('changed'))}")
    print(f"CONTRACT: {contract_outputs or '(none; defaults written)'}")
    print("FILES:", sorted(p.name for p in outdir.iterdir() if p.is_file()))
    for e in gate_errors:
        print("GATE_ERROR:", e)
    print("RESULT: PASS" if not gate_errors else "RESULT: FAIL")
    return 0 if not gate_errors else 1


if __name__ == "__main__":
    sys.exit(main())
