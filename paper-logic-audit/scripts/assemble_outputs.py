#!/usr/bin/env python3
"""Assemble /app/output deliverables from the validated findings.

Writes: review_report.md, findings.json, evidence.json, checklist.json,
claims.json, audit_log.md, result.json — plus every field required by the
case's output_contract (mapped to files). Its own gate must print RESULT: PASS.

Usage: assemble_outputs.py --input /input --work /app/work --output /app/output
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditlib import norm_text, read_json, write_json  # noqa: E402

CATEGORY_LABEL = {
    "fact": "事实核验", "citation": "引用支持", "method": "方法设计", "statistics": "统计报告",
    "argument": "论证链", "norms": "学术规范", "consistency": "跨章节一致性",
}
SEVERITY_LABEL = {"critical": "严重", "major": "重要", "minor": "轻微"}
TYPE_LABEL = {"error": "事实/逻辑错误", "insufficient_evidence": "证据不足", "norm": "规范问题",
              "suggestion": "建议性意见", "unverifiable": "待复核"}
CATEGORY_ORDER = ["fact", "citation", "method", "statistics", "argument", "norms", "consistency"]
SEV_ORDER = {"critical": 0, "major": 1, "minor": 2}


def load_inputs(work: Path):
    paper = read_json(work / "paper.json", {}) or {}
    validated = read_json(work / "findings.validated.json", None)
    manifest = read_json(work / "input_manifest.json", {}) or {}
    validation = read_json(work / "validation_report.json", {}) or {}
    signals = read_json(work / "signals.json", {}) or {}
    candidates = read_json(work / "candidates.json", []) or []
    notes = read_json(work / "run_notes.json", {}) or {}
    claims = read_json(work / "claims.json", None)
    checklist = read_json(work / "checklist.json", None)
    return paper, validated, manifest, validation, signals, candidates, notes, claims, checklist


def derive_claims(findings, signals):
    claims = []
    for i, f in enumerate(findings, 1):
        claims.append({
            "claim_id": f"C{i}", "claim": f.get("quote", ""), "locator": f.get("locator", {}),
            "support": "challenged" if f.get("type") in ("error", "insufficient_evidence") else f.get("type"),
            "note": f.get("why", "")[:240], "finding_id": f.get("id"),
        })
    if not claims:
        for i, c in enumerate((signals.get("claims_seed") or [])[:12], 1):
            claims.append({"claim_id": f"C{i}", "claim": c.get("text", ""), "locator": {"sentence_id": c.get("sid")},
                           "support": "not_assessed", "note": ""})
    return claims


def norm_checklist(checklist, findings):
    by_cat = {}
    for f in findings:
        by_cat.setdefault(f.get("category"), []).append(f)
    out = []
    if isinstance(checklist, dict):
        entries = checklist.get("checks") or checklist.get("items") or checklist.get("categories")
    elif isinstance(checklist, list):
        entries = checklist
    else:
        entries = None
    seen = set()
    if entries:
        if isinstance(entries, dict):
            entries = [{"category": k, **v} if isinstance(v, dict) else {"category": k, "status": v}
                       for k, v in entries.items()]
        for e in entries:
            cat = str(e.get("category") or e.get("check") or "").strip().lower()
            if cat not in CATEGORY_LABEL or cat in seen:
                continue
            seen.add(cat)
            found = by_cat.get(cat, [])
            out.append({
                "category": cat, "label": CATEGORY_LABEL[cat],
                "status": e.get("status") or ("issues_found" if found else "checked_no_issue"),
                "findings": [f["id"] for f in found],
                "method": e.get("method") or e.get("scope") or "",
                "note": e.get("note") or "",
            })
    for cat in CATEGORY_ORDER:
        if cat in seen:
            continue
        found = by_cat.get(cat, [])
        out.append({
            "category": cat, "label": CATEGORY_LABEL[cat],
            "status": "issues_found" if found else "not_recorded",
            "findings": [f["id"] for f in found],
            "method": "",
            "note": "" if found else "no checklist entry provided by the reviewer; treat as not checked",
        })
    return out


def build_report(case_id, status, paper, findings, claims, checks, notes, validation, manifest, now):
    lines = []
    add = lines.append
    add("# 论文逻辑与论证审查报告")
    add("")
    add(f"- **case_id**: `{case_id}`")
    add(f"- **运行状态 (status)**: `{status}`")
    add(f"- **生成时间 (UTC)**: {now}")
    src = paper.get("source", {})
    add(f"- **稿件来源**: `{src.get('path')}`（{src.get('kind')}, extractor={src.get('extractor')}, sha256={str(src.get('sha256'))[:16]}…）")
    add(f"- **解析状态 (parse_status)**: `{paper.get('parse_status')}`；段落块 {paper.get('stats', {}).get('blocks', 0)}，词数 {paper.get('stats', {}).get('words', 0)}，页数 {paper.get('stats', {}).get('pages', 0)}")
    add("")

    sev_counts = {s: sum(1 for f in findings if f.get("severity") == s) for s in ("critical", "major", "minor")}
    open_count = sum(1 for f in findings if f.get("status") == "open")
    review_count = sum(1 for f in findings if f.get("status") == "needs_review")
    checked_n = sum(1 for c in checks if c["status"] in ("checked_no_issue", "issues_found"))
    missing_cats = [c["label"] for c in checks if c["status"] == "not_recorded"]
    add("## 1. 审查结论摘要")
    add("")
    if findings:
        add(f"本轮审查共报告 **{len(findings)}** 个可定位问题：严重 {sev_counts['critical']} 个、重要 {sev_counts['major']} 个、"
            f"轻微 {sev_counts['minor']} 个（已确认 {open_count}，待复核 {review_count}）。"
            f"六类检查 + 跨章节一致性中，已记录完成 {checked_n}/7 项"
            + (f"；未记录：{'、'.join(missing_cats)}（见第 7 节，不声称已检查）。" if missing_cats else "。"))
    else:
        add("未报告成立的问题。请同时查看第 2 节覆盖表与第 7 节未检查项——若覆盖表存在 `not_recorded`，"
            "则不能把本轮视为“论文无问题”。")
    add("")
    top = [f for f in findings if f.get("severity") in ("critical", "major")][:3]
    if top:
        add("**优先处理（按严重度）**：")
        for f in top:
            loc = f.get("locator", {})
            add(f"- `{f.get('id')}` [{SEVERITY_LABEL.get(f.get('severity'), f.get('severity'))}] "
                f"{f.get('title')}（{loc.get('section')} · {loc.get('block_id')} · p.{loc.get('page')}）")
        add("")

    add("## 2. 检查项覆盖与结果（六类 + 跨章节一致性）")
    add("")
    add("| 检查项 | 状态 | 发现 | 说明 |")
    add("|---|---|---|---|")
    for c in checks:
        status_txt = {"issues_found": "发现问题", "checked_no_issue": "已检查，未记录问题",
                      "not_recorded": "未记录（未检查）"}.get(c["status"], c["status"])
        add(f"| {c['label']} (`{c['category']}`) | {status_txt} | {', '.join(c.get('findings') or []) or '—'} | {c.get('note') or c.get('method') or ''} |")
    add("")
    add("> 覆盖表说明：`not_recorded` 表示本轮没有留下该检查项的实际检查记录；评审不得把它当成“无问题”。")
    add("")

    add("## 3. 问题清单（按严重度排序）")
    add("")
    if findings:
        add("| ID | 严重度 | 类别 | 类型 | 标题 | 定位（章节/页/块） | 置信度 | 状态 |")
        add("|---|---|---|---|---|---|---|---|")
        for f in findings:
            loc = f.get("locator", {})
            add(f"| {f.get('id')} | {SEVERITY_LABEL.get(f.get('severity'), f.get('severity'))} | {CATEGORY_LABEL.get(f.get('category'), f.get('category'))} | "
                f"{TYPE_LABEL.get(f.get('type'), f.get('type'))} | {f.get('title')} | {loc.get('section', '')} · p.{loc.get('page', '')} · {loc.get('block_id', '')} | "
                f"{f.get('confidence', '')} | {f.get('status', '')} |")
    else:
        add("（无成立的问题条目）")
    add("")

    add("## 4. 逐条证据与修改建议")
    add("")
    for f in findings:
        loc = f.get("locator", {})
        add(f"### {f.get('id')} [{SEVERITY_LABEL.get(f.get('severity'), f.get('severity'))}] "
            f"[{CATEGORY_LABEL.get(f.get('category'), f.get('category'))}/{TYPE_LABEL.get(f.get('type'), f.get('type'))}] {f.get('title')}")
        add("")
        add(f"- **定位**: {loc.get('section', '')} · p.{loc.get('page', '')} · 块 `{loc.get('block_id', '')}`"
            + (f" · 句 {loc.get('sentence_index')}" if loc.get("sentence_index") else "")
            + (f" · 句柄 `{loc.get('sentence_id')}`" if loc.get("sentence_id") else ""))
        add("- **原文摘录**（逐字核对）:")
        for qline in str(f.get("quote", "")).splitlines():
            add(f"  > {qline}")
        add(f"- **判断依据**: {f.get('why', '')}")
        ev = f.get("evidence")
        if isinstance(ev, dict):
            add(f"- **证据/来源**: kind=`{ev.get('kind', '')}`；{ev.get('detail', '')}")
        elif ev:
            add(f"- **证据/来源**: {ev}")
        sb = f.get("severity_basis")
        if isinstance(sb, dict):
            add(f"- **严重度依据**: 影响主结论={sb.get('affects_main_conclusion')}；"
                f"无需新实验即可修正={sb.get('fixable_without_new_experiment')}；"
                f"影响可复现性={sb.get('affects_reproducibility')}；{sb.get('text', '')}")
        add(f"- **修改建议（可执行）**: {f.get('suggestion', '')}")
        add(f"- **置信度 / 状态**: {f.get('confidence', '')} / {f.get('status', '')}")
        add("")

    add("## 5. 主张—证据矩阵")
    add("")
    if claims:
        add("| 主张 ID | 主张（摘录） | 定位 | 证据/支撑状态 | 备注 |")
        add("|---|---|---|---|---|")
        for c in claims[:60]:
            loc = c.get("locator") or {}
            loc_txt = f"{loc.get('section', '')} {loc.get('block_id', '')} {loc.get('sentence_id', '')}".strip()
            add(f"| {c.get('claim_id', '')} | {str(c.get('claim', ''))[:160].replace('|', '/')} | {loc_txt} | {c.get('support', '')} | {str(c.get('note', ''))[:160].replace('|', '/')} |")
    else:
        add("（未提供主张—证据矩阵）")
    add("")

    add("## 6. 待复核项（needs_review / unverifiable）")
    add("")
    pending = [f for f in findings if f.get("status") == "needs_review" or f.get("type") == "unverifiable"]
    if pending:
        for f in pending:
            add(f"- `{f.get('id')}` {f.get('title')}：{f.get('why', '')[:300]}")
    else:
        add("- 无")
    add("")

    add("## 7. 未检查项、限制与缺失材料")
    add("")
    limitations = list(notes.get("limitations") or [])
    if paper.get("parse_status") not in ("ok",):
        limitations.append(f"稿件解析状态为 {paper.get('parse_status')}：{'; '.join(paper.get('warnings') or [])}")
    for w in paper.get("warnings") or []:
        if w not in limitations:
            limitations.append(w)
    if paper.get("missing_required_sections"):
        limitations.append("未检测到必需章节：" + ", ".join(paper["missing_required_sections"]))
    for c in checks:
        if c["status"] == "not_recorded":
            limitations.append(f"检查项未记录/未检查：{CATEGORY_LABEL.get(c['category'])}")
    if not limitations:
        limitations.append("无额外限制记录；仍建议按第 7 节逐项人工复核。")
    for item in limitations:
        add(f"- {item}")
    unchecked = notes.get("unchecked") or []
    if unchecked:
        add("")
        add("**未检查项**：")
        for u in unchecked:
            add(f"- {u}")
    add("")

    add("## 8. 方法与可复核记录")
    add("")
    add("- 工作流：discover_input → extract_paper（分块锚点 [bNNNN]）→ scan_signals（候选线索，仅供核对）→ "
        "全文逐段审查（主张/证据/推理链/跨章节/统计/引用/规范）→ validate_findings（逐字引文与定位门禁）→ assemble_outputs。")
    add("- 引文可复核：每条 `quote` 均经 `validate_findings.py` 在规范化全文里逐字匹配；`locator.block_id` 指向 `paper.txt` 的块。")
    add("- 定位粒度：章节 + 页码 + 段块 ID + 句序号 + 句柄。评审可按 `locator` 回到原文核对。")
    add("- 每条发现保留「类型（错误/证据不足/规范/建议/待复核）」与「严重度依据（是否影响主结论、是否可修正、是否影响可复现性）」。")
    add(f"- 校验结果：{validation.get('count', len(findings))} 条，错误 {len(validation.get('errors') or [])}，"
        f"警告 {len(validation.get('warnings') or [])}。")
    add("- 原始输入与脚本输出保存在 `/app/work`（paper.txt、paper.json、sentences.json、signals.json、candidates.json、"
        "findings.validated.json、validation_report.json、claims.json、checklist.json）。")
    add("")
    return "\n".join(lines) + "\n"


def write_contract_file(kind, filename, outdir, content):
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "md"
    path = outdir / filename
    if ext == "json":
        write_json(path, content)
    else:
        text = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False, indent=2)
        path.write_text(text if text.endswith("\n") else text + "\n", encoding="utf-8")
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    args = ap.parse_args()
    work, outdir = Path(args.work), Path(args.output)
    outdir.mkdir(parents=True, exist_ok=True)
    paper, validated, manifest, validation, signals, candidates, notes, claims, checklist = load_inputs(work)
    case_id = manifest.get("case_id") or "unknown-case"
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    errors = []

    findings = (validated or {}).get("findings") or []
    if validated is None:
        # no findings file: produce an honest partial/failed package
        errors.append("findings.validated.json missing: run validate_findings.py on work/findings.json first")
    if validation.get("errors"):
        errors.append(f"validation still has {len(validation['errors'])} errors: {validation['errors'][:2]}")
    parse_status = paper.get("parse_status", "failed")

    if parse_status in ("failed", "empty"):
        status = "failed" if not findings else "partial"
    elif parse_status == "empty_or_scanned":
        status = "blocked" if not findings else "partial"
    elif parse_status != "ok" or validation.get("errors"):
        status = "partial"
    elif findings:
        status = "ok"
    else:
        status = "partial"

    if claims is None:
        claims = derive_claims(findings, signals)
    checks = norm_checklist(checklist, findings)

    sev_counts = {s: sum(1 for f in findings if f.get("severity") == s) for s in ("critical", "major", "minor")}
    type_counts = {}
    for f in findings:
        type_counts[f.get("type")] = type_counts.get(f.get("type"), 0) + 1
    summary = {
        "findings_total": len(findings),
        "severity": sev_counts,
        "type": type_counts,
        "categories_with_findings": sorted({f.get("category") for f in findings if f.get("category")}),
        "categories_checked": [c["category"] for c in checks if c["status"] in ("checked_no_issue", "issues_found")],
        "categories_not_recorded": [c["category"] for c in checks if c["status"] == "not_recorded"],
        "needs_review": sum(1 for f in findings if f.get("status") == "needs_review"),
        "review_status": "issues_found" if findings else "no_findings_recorded",
    }

    findings_doc = {"case_id": case_id, "generated_at": now, "status": status, "summary": summary,
                    "findings": findings}
    evidence_doc = {
        "case_id": case_id, "generated_at": now, "status": status,
        "source": paper.get("source", {}), "parse_status": parse_status,
        "evidence": [{"finding_id": f.get("id"), "quote": f.get("quote"),
                      "quote_check": f.get("quote_check"), "locator": f.get("locator"),
                      "evidence": f.get("evidence"), "why": f.get("why"),
                      "confidence": f.get("confidence"), "status": f.get("status")} for f in findings],
        "pending_review": [{"finding_id": f.get("id"), "title": f.get("title"), "reason": f.get("why")}
                           for f in findings if f.get("status") == "needs_review" or f.get("type") == "unverifiable"],
        "unchecked": notes.get("unchecked") or [c["label"] for c in checks if c["status"] == "not_recorded"],
        "limitations": notes.get("limitations") or [],
        "reference_coverage": {"references_parsed": (paper.get("references") or []).__len__()},
    }
    checklist_doc = {"case_id": case_id, "generated_at": now, "categories": checks,
                     "note": "not_recorded means no check record was produced for that category; do not read it as clean."}
    claims_doc = {"case_id": case_id, "generated_at": now, "claims": claims}
    report_md = build_report(case_id, status, paper, findings, claims, checks, notes, validation, manifest, now)

    # base artifacts always written
    write_contract_file("review_report", "review_report.md", outdir, report_md)
    write_contract_file("findings", "findings.json", outdir, findings_doc)
    write_contract_file("evidence", "evidence.json", outdir, evidence_doc)
    write_contract_file("checklist", "checklist.json", outdir, checklist_doc)
    write_contract_file("claims", "claims.json", outdir, claims_doc)

    # audit log
    log_lines = ["# audit_log", "", f"- case_id: {case_id}", f"- generated_at: {now}",
                 f"- parse_status: {parse_status}", f"- status: {status}",
                 f"- blocks: {paper.get('stats', {}).get('blocks', 0)}; words: {paper.get('stats', {}).get('words', 0)}",
                 f"- candidates_scanned: {len(candidates)}",
                 f"- findings_validated: {len(findings)}",
                 f"- validation_errors: {len(validation.get('errors') or [])}; warnings: {len(validation.get('warnings') or [])}",
                 "", "## validation warnings"]
    for w in validation.get("warnings") or []:
        log_lines.append(f"- {w}")
    if validation.get("errors"):
        log_lines.append("")
        log_lines.append("## validation errors")
        for e in validation.get("errors") or []:
            log_lines.append(f"- {e}")
    audit_log = "\n".join(log_lines) + "\n"
    write_contract_file("audit_log", "audit_log.md", outdir, audit_log)

    # contract-mapped files
    contract = manifest.get("output_contract") or {}
    contract_outputs = {}
    artifact_by_kind = {
        "findings": findings_doc, "review_report": report_md, "evidence": evidence_doc,
        "checklist": checklist_doc, "claims": claims_doc, "audit_log": audit_log,
    }
    for field, info in contract.items():
        kind = info.get("kind") or "review_report"
        fname = info.get("filename") or "review_report.md"
        if kind == "result" or fname == "result.json":
            contract_outputs[field] = fname
            continue
        content = artifact_by_kind.get(kind, report_md)
        if fname.endswith(".json") and isinstance(content, str):
            content = {"case_id": case_id, "generated_at": now, "status": status, "markdown": content}
        write_contract_file(kind, fname, outdir, content)
        contract_outputs[field] = fname

    result = {
        "case_id": case_id,
        "status": status,
        "review_status": summary["review_status"],
        "generated_at": now,
        "summary": summary,
        "outputs": contract_outputs,
        "finding_items": findings,
        "claim_matrix": claims,
        "checks": checks,
        "pending_review": evidence_doc["pending_review"],
        "unchecked": evidence_doc["unchecked"],
        "limitations": evidence_doc["limitations"],
        "sources": {"paper": paper.get("source", {}), "parse_status": parse_status,
                    "reference_count": len(paper.get("references") or [])},
        "run": {"skill": "paper-logic-argument-audit", "work_dir": str(work),
                "input_case": manifest.get("case_json"), "task_md": manifest.get("task_md")},
    }
    for field, fname in contract_outputs.items():
        result[field] = fname

    write_json(outdir / "result.json", result)

    # ------------------------------ gate ------------------------------------ #
    gate_errors = list(errors)
    for field, fname in contract_outputs.items():
        p = outdir / fname
        if not p.exists() or p.stat().st_size == 0:
            gate_errors.append(f"contract output missing/empty: {field} -> {fname}")
    for f in findings:
        if not f.get("quote") or not f.get("locator", {}).get("block_id"):
            gate_errors.append(f"{f.get('id')}: missing quote or block locator")
    rp = outdir / "result.json"
    if not rp.exists():
        gate_errors.append("result.json not written")
    status_line = "RESULT: PASS" if not gate_errors else "RESULT: FAIL"
    print(f"STATUS: {status}")
    print(f"FINDINGS: {len(findings)}  severity={sev_counts}  types={type_counts}")
    print(f"CONTRACT: {contract_outputs or '(no contract; default files written)'}")
    print("FILES:", sorted(p.name for p in outdir.iterdir() if p.is_file()))
    for e in gate_errors:
        print("GATE_ERROR:", e)
    print(status_line)
    return 0 if not gate_errors else 1


if __name__ == "__main__":
    sys.exit(main())
