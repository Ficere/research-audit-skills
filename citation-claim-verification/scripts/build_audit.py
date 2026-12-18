#!/usr/bin/env python3
"""Validate audit.json and assemble deliverable artifacts.

Reads  <work>/audit.json + sources.json + inventory.json (+ /input/case.json)
Writes <out>/audit_report.md, findings.json, claims.json, evidence.json,
       run_notes.md, result.json (all text, UTF-8).

Exit 1 (and writes nothing) when validation fails.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from srclib import jdump, jload
from validate_audit import CATEGORIES, validate_audit

CAT_LABEL = {
    "factual_verification": "事实核验",
    "citation_support": "引用支持",
    "method_design": "方法设计",
    "statistical_reporting": "统计报告",
    "argument_chain": "论证链",
    "academic_norms": "学术规范",
}
STATUS_LABEL = {"issue": "问题", "no_issue": "已核查无问题", "needs_review": "待复核"}
VERDICT_LABEL = {
    "supported": "引文/原文支持",
    "partially_supported": "部分支持",
    "not_supported": "不支持",
    "contradicted": "与来源矛盾",
    "unverifiable": "无法判定",
    "no_defect_found": "未发现问题",
}


def loc_string(d):
    if not isinstance(d, dict):
        return ""
    return d.get("locator") or (
        f"{d.get('source_id')}:p{d.get('page')}:{d.get('block_id')}"
        if d.get("source_id") and d.get("block_id") else "")


def md_escape(s):
    return str(s).replace("|", "\\|").replace("\n", " ")


def render_finding(f):
    cat = f.get("category")
    lines = []
    title = f.get("title") or f.get("claim", "")[:60]
    lines.append(f"### {f.get('finding_id', '')} · {title}")
    lines.append("")
    lines.append(f"- **类别**：{CAT_LABEL.get(cat, cat)} (`{cat}`)  ")
    lines.append(f"- **状态**：{STATUS_LABEL.get(f.get('status'), f.get('status'))} · "
                 f"**判定**：{VERDICT_LABEL.get(f.get('verdict'), f.get('verdict'))} (`{f.get('verdict')}`) · "
                 f"**严重度**：`{f.get('severity')}` · **置信度**：`{f.get('confidence')}`")
    cl = f.get("claim_location") or {}
    lines.append(f"- **被核验主张**：{md_escape(f.get('claim', ''))}")
    lines.append(f"  - 定位：`{loc_string(cl)}`")
    if cl.get("quote"):
        lines.append(f"  - 原文：「{md_escape(cl['quote'])}」")
    if f.get("cited_work"):
        lines.append(f"- **涉及引文**：{md_escape(f['cited_work'])}")
    if f.get("support_gap"):
        lines.append(f"- **支持缺口**：{md_escape(f['support_gap'])}")
    qs = f.get("quantities")
    if isinstance(qs, list) and qs:
        lines.append("- **数值对照**：")
        for q in qs:
            if isinstance(q, dict):
                lines.append(f"  - {md_escape(q.get('label'))}: 报告值 `{md_escape(q.get('reported'))}`；"
                             f"另处/重算 `{md_escape(q.get('elsewhere', q.get('recomputed', '')))}`；"
                             f"{md_escape(q.get('note', ''))}")
    lines.append("- **证据**：")
    for ev in f.get("evidence") or []:
        if not isinstance(ev, dict):
            continue
        if ev.get("external_source"):
            ext = ev["external_source"]
            lines.append(f"  - 外部来源：{md_escape(ext.get('url', ''))}"
                         f"（{md_escape(ext.get('kind', ''))}；获取 {md_escape(ext.get('accessed', '未记录'))}；"
                         f"{md_escape(ext.get('note', ''))}）")
        else:
            q = ev.get("quote", "")
            note = ev.get("note") or ev.get("why") or ""
            lines.append(f"  - `{loc_string(ev)}`：「{md_escape(q)}」"
                         + (f" — {md_escape(note)}" if note else ""))
    lines.append(f"- **判断依据**：{md_escape(f.get('why', ''))}")
    lines.append(f"- **修改建议**：{md_escape(f.get('suggestion', '—'))}")
    if f.get("reviewer_note"):
        lines.append(f"- **复核备注**：{md_escape(f['reviewer_note'])}")
    lines.append("")
    return "\n".join(lines)


def render_report(audit, sources, counts, case_id, status, warnings):
    lines = []
    lines.append(f"# 引用与事实核验审查报告 — {case_id}")
    lines.append("")
    lines.append("> 由 `citation-claim-verification` Skill 生成；所有判定附原文定位串与逐字引文，"
                 "可回到 `materials.txt` / `sources.json` 复核。示例输出不代表任何正式案例答案。")
    lines.append("")
    lines.append("## 0. 结论摘要")
    lines.append("")
    targets = audit.get("review_targets") or []
    lines.append("| 角色 | 来源 | 标题 / 版本 | 标识 |")
    lines.append("|---|---|---|---|")
    for t in targets:
        ident = t.get("doi") or t.get("url") or t.get("identifier") or "—"
        title = " / ".join(x for x in [t.get("title"), t.get("version")] if x) or "—"
        lines.append(f"| {md_escape(t.get('role', 'under_review'))} | `{t.get('source_id', '')}` | "
                     f"{md_escape(title)} | {md_escape(ident)} |")
    lines.append("")
    lines.append(f"- 运行状态：`{status}`")
    lines.append(f"- 审查条目：{counts['total']}（问题 {counts['issue']}、已核查无问题 {counts['no_issue']}、"
                 f"待复核 {counts['needs_review']}）；六类覆盖："
                 + "、".join(f"{CAT_LABEL[c]} {counts['by_category'][c]}" for c in CATEGORIES))
    sev = counts["by_severity"]
    lines.append(f"- 问题严重度：critical {sev.get('critical', 0)}、major {sev.get('major', 0)}、"
                 f"minor {sev.get('minor', 0)}、info {sev.get('info', 0)}")
    lines.append("")
    lines.append("## 1. 审查范围与方法")
    lines.append("")
    scope = audit.get("review_scope") or {}
    secs = scope.get("sections") or []
    if secs:
        lines.append("| 章节 | 已核查 | 备注 |")
        lines.append("|---|---|---|")
        for s in secs:
            if isinstance(s, dict):
                lines.append(f"| {md_escape(s.get('section', ''))} | "
                             f"{'✓' if s.get('checked') else '—'} | {md_escape(s.get('note', ''))} |")
        lines.append("")
    if scope.get("method"):
        lines.append(f"方法：{md_escape(scope['method'])}")
        lines.append("")
    lines.append("材料与抽取（只读输入，不存在于输入的内容不补造）：")
    lines.append("")
    lines.append("| 来源 | 路径 | 类型 | 抽取路径 | 页数 | 块数 | sha256 |")
    lines.append("|---|---|---|---|---:|---:|---|")
    for s in sources.get("sources", []):
        nb = sum(len(p.get("blocks", [])) for p in s.get("pages", []))
        lines.append(f"| `{s['source_id']}` | `{md_escape(s['path'])}` | {s['kind']} | "
                     f"{s.get('route', '')} | {len(s.get('pages', []))} | {nb} | `{s['sha256'][:16]}…` |")
    lines.append("")
    if sources.get("errors"):
        lines.append("**抽取异常（已记录，未把失败当成功）**：")
        for e in sources["errors"]:
            lines.append(f"- {md_escape(e)}")
        lines.append("")

    lines.append("## 2. 六类检查项覆盖")
    lines.append("")
    lines.append("| 类别 | 覆盖状态 | 条目数 | 说明 |")
    lines.append("|---|---|---:|---|")
    cov = audit.get("category_coverage") or {}
    for cat in CATEGORIES:
        c = cov.get(cat) or {}
        lines.append(f"| {CAT_LABEL[cat]} (`{cat}`) | `{c.get('status', '')}` | "
                     f"{counts['by_category'][cat]} | {md_escape(c.get('note', ''))} |")
    lines.append("")

    lines.append("## 3. 问题清单（按严重度与类别）")
    lines.append("")
    order = {"critical": 0, "major": 1, "minor": 2, "info": 3, "none": 4}
    issues = [f for f in audit.get("findings", []) if f.get("status") == "issue"]
    issues.sort(key=lambda f: (order.get(f.get("severity"), 9),
                               CATEGORIES.index(f.get("category")) if f.get("category") in CATEGORIES else 99))
    if not issues:
        lines.append("本次输入未发现可立证的「问题」条目；已核查项与待复核项见下。")
        lines.append("")
    for f in issues:
        lines.append(render_finding(f))

    lines.append("## 4. 已核查、未发现问题的条目")
    lines.append("")
    oks = [f for f in audit.get("findings", []) if f.get("status") == "no_issue"]
    if not oks:
        lines.append("（无）")
        lines.append("")
    for f in oks:
        lines.append(render_finding(f))

    lines.append("## 5. 待复核 / 证据不足的条目")
    lines.append("")
    nrs = [f for f in audit.get("findings", []) if f.get("status") == "needs_review"]
    if not nrs:
        lines.append("（无）")
        lines.append("")
    for f in nrs:
        lines.append(render_finding(f))

    lines.append("## 6. 不确定性与限制")
    lines.append("")
    und = audit.get("uncertainties") or []
    if und:
        for u in und:
            lines.append(f"- {md_escape(u)}")
    else:
        lines.append("- 未记录额外不确定性（不代表不存在；见上方待复核项与抽取异常）。")
    lines.append("")
    for lim in (audit.get("review_scope") or {}).get("limits", []):
        lines.append(f"- 限制：{md_escape(lim)}")
    lines.append("")
    if warnings:
        lines.append("校验警告（非阻断）：")
        for w in warnings:
            lines.append(f"- {md_escape(w)}")
        lines.append("")

    lines.append("## 7. 运行记录")
    lines.append("")
    lines.append("- 流程：probe_env → discover_input → extract_sources → Agent 逐条核验 → "
                 "validate_audit → build_audit。")
    lines.append("- 产物：`audit_report.md`、`findings.json`、`claims.json`、`evidence.json`、"
                 "`run_notes.md`、`result.json`。")
    lines.append("- 离线环境不会访问外部数据库；外部撤稿/版本核验若无法在输入中找到依据，"
                 "一律记为 `needs_review`，不写成已核实事实。")
    lines.append("")
    return "\n".join(lines)


def compute_counts(findings):
    by_cat = Counter()
    by_status = Counter()
    by_sev = Counter()
    for f in findings:
        by_cat[f.get("category")] += 1
        by_status[f.get("status")] += 1
        by_sev[f.get("severity")] += 1
    return {"total": len(findings), "by_category": {c: by_cat.get(c, 0) for c in CATEGORIES},
            "by_status": {s: by_status.get(s, 0) for s in ("issue", "no_issue", "needs_review")},
            "by_severity": {s: by_sev.get(s, 0) for s in ("critical", "major", "minor", "info", "none")},
            "issue": by_status.get("issue", 0), "no_issue": by_status.get("no_issue", 0),
            "needs_review": by_status.get("needs_review", 0)}


def compute_status(audit, sources, inventory):
    enum = inventory.get("contract_status_enum") or ["ok", "partial", "failed"]
    is_standard = bool(inventory.get("contract_status_enum"))
    ok_v, partial_v, fail_v = enum[0], enum[1], enum[2]
    insufficient_v = enum[2] if len(enum) > 2 and "insufficient" in enum[2] else partial_v
    blocks = (sources or {}).get("block_index", {})
    errs = (sources or {}).get("errors", [])
    if not blocks:
        base = insufficient_v
    elif errs:
        base = partial_v
    else:
        base = ok_v
    rank = {ok_v: 0, partial_v: 1, insufficient_v: 1, fail_v: 2}
    asked = audit.get("status")
    if asked in rank and rank[asked] > rank.get(base, 0):
        base = asked
    if asked in rank and rank[asked] < rank.get(base, 0):
        # do not allow the agent to upgrade status past what extraction supports
        pass
    return base


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default="/app/output")
    ap.add_argument("--input", default="/input")
    a = ap.parse_args()
    work, out, inp = Path(a.work), Path(a.out), Path(a.input)
    out.mkdir(parents=True, exist_ok=True)

    audit = jload(work / "audit.json")
    if audit is None:
        raise SystemExit(f"missing {work / 'audit.json'} (agent must write it after reading materials)")
    sources = jload(work / "sources.json") or {}
    inventory = jload(work / "inventory.json") or {}
    case = jload(inp / "case.json") if (inp / "case.json").exists() else None
    if isinstance(case, dict) and not audit.get("case_id") and case.get("case_id"):
        audit["case_id"] = case["case_id"]

    errors, warnings = validate_audit(audit, sources, case)
    if errors:
        for w in warnings:
            print("WARN", w)
        for e in errors:
            print("ERROR", e)
        print(f"BUILD REFUSED: {len(errors)} validation errors")
        raise SystemExit(1)

    case_id = audit.get("case_id") or (case or {}).get("case_id") or "case"
    findings = audit["findings"]
    counts = compute_counts(findings)
    status = compute_status(audit, sources, inventory)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    report = render_report(audit, sources, counts, case_id, status, warnings)

    claims = []
    for f in findings:
        claims.append({
            "claim_id": f.get("finding_id"),
            "category": f.get("category"),
            "claim": f.get("claim"),
            "location": loc_string(f.get("claim_location")),
            "quote": (f.get("claim_location") or {}).get("quote"),
            "verdict": f.get("verdict"),
            "status": f.get("status"),
            "severity": f.get("severity"),
            "support_basis": [{"location": loc_string(ev),
                               "quote": ev.get("quote"),
                               "note": ev.get("note") or ev.get("why")}
                              for ev in (f.get("evidence") or []) if isinstance(ev, dict)],
            "suggestion": f.get("suggestion"),
        })

    evidence = {
        "case_id": case_id,
        "generated_at": now,
        "sources": [{k: s.get(k) for k in ("source_id", "path", "kind", "route", "sha256",
                                          "bytes", "errors")} for s in sources.get("sources", [])],
        "review_targets": audit.get("review_targets"),
        "locators": [{"finding_id": f.get("finding_id"), "claim_location": loc_string(f.get("claim_location")),
                      "evidence": [loc_string(ev) for ev in (f.get("evidence") or [])
                                   if isinstance(ev, dict) and not ev.get("external_source")]}
                     for f in findings],
    }
    findings_doc = {"case_id": case_id, "generated_at": now, "status": status,
                    "counts": counts, "findings": findings}

    result = {
        "case_id": case_id,
        "status": status,
        "skill": "citation-claim-verification",
        "generated_at": now,
        "result": {
            "review_targets": audit.get("review_targets"),
            "summary": {
                "total_items": counts["total"],
                "issue": counts["issue"],
                "no_issue": counts["no_issue"],
                "needs_review": counts["needs_review"],
                "by_category": counts["by_category"],
                "by_severity": counts["by_severity"],
            },
            "findings": findings,
            "report": "audit_report.md",
        },
        "claims": claims,
        "uncertainties": audit.get("uncertainties", []),
        "findings": findings,
        "artifacts": {
            "report": "audit_report.md",
            "findings": "findings.json",
            "claims": "claims.json",
            "evidence": "evidence.json",
            "run_notes": "run_notes.md",
        },
    }
    # Map every output_contract field required by the case.
    contract = (case or {}).get("output_contract") or {}
    if isinstance(contract, dict):
        extra = audit.get("contract_fields") or {}
        for key in contract:
            if key in result:
                continue
            if key in extra:
                result[key] = extra[key]
            elif key in ("issues", "audit_items", "items"):
                result[key] = findings
            elif key in ("evidence", "evidence_index", "sources"):
                result[key] = evidence
            elif key in ("report", "report_path", "audit_report"):
                result[key] = "audit_report.md"
            else:
                result[key] = {"note": "not separately provided by this skill; see findings.json and audit_report.md",
                               "contract_key": key}

    jdump(out / "findings.json", findings_doc)
    jdump(out / "claims.json", {"case_id": case_id, "generated_at": now, "claims": claims})
    jdump(out / "evidence.json", evidence)
    jdump(out / "result.json", result)
    (out / "audit_report.md").write_text(report + "\n", encoding="utf-8")

    run_notes = [
        f"# run_notes — {case_id}",
        "",
        f"- generated_at: {now}",
        f"- skill: citation-claim-verification",
        f"- status: {status}",
        f"- findings: {counts['total']} (issue={counts['issue']}, no_issue={counts['no_issue']}, "
        f"needs_review={counts['needs_review']})",
        f"- validation: PASS; warnings={len(warnings)}",
        f"- sources: {len(sources.get('sources', []))}; blocks: {len(sources.get('block_index', {}))}",
        f"- extraction_errors: {len(sources.get('errors', []))}",
    ]
    for w in warnings:
        run_notes.append(f"- warning: {w}")
    for e in sources.get("errors", []):
        run_notes.append(f"- extraction_error: {e}")
    run_notes += ["", "## files", ""] + [f"- {p.name}" for p in sorted(out.iterdir()) if p.is_file()]
    (out / "run_notes.md").write_text("\n".join(run_notes) + "\n", encoding="utf-8")

    print(f"CASE_ID {case_id}")
    print(f"STATUS {status}")
    print(f"FINDINGS total={counts['total']} issue={counts['issue']} no_issue={counts['no_issue']} "
          f"needs_review={counts['needs_review']}")
    print("CATEGORY_COUNTS", json.dumps(counts["by_category"], ensure_ascii=False))
    print("WARNINGS", len(warnings))
    print("WROTE", out)


if __name__ == "__main__":
    main()
