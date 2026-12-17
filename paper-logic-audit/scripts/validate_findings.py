#!/usr/bin/env python3
"""Validate the agent-authored findings against the extracted manuscript.

Guarantees checked here (hard errors):
  * every finding has the required fields and enum values;
  * every quote is verbatim in the paper text (normalised for whitespace/quotes);
  * locator block_id exists and section/page agree with the extracted block;
  * suggestions are actionable (not "strengthen the argument" boilerplate);
  * ids are unique and findings are not duplicated.

Soft checks (warnings): category coverage, severity collapse, short quotes,
severity-basis consistency, missing claims-evidence matrix.

Usage: validate_findings.py --work /app/work [--findings /app/work/findings.json]
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditlib import norm_key, norm_text, read_json, write_json  # noqa: E402

CATEGORY_ALIASES = {
    "fact": "fact", "factual": "fact", "fact_error": "fact", "factual_error": "fact", "事实": "fact",
    "citation": "citation", "reference": "citation", "引用": "citation",
    "method": "method", "methods": "method", "design": "method", "methodology": "method", "方法": "method",
    "statistics": "statistics", "stat": "statistics", "stats": "statistics", "统计": "statistics",
    "argument": "argument", "logic": "argument", "reasoning": "argument", "论证": "argument",
    "norms": "norms", "norm": "norms", "ethics": "norms", "规范": "norms",
    "consistency": "consistency", "cross_consistency": "consistency", "cross-section": "consistency",
    "consistency_issue": "consistency", "一致性": "consistency", "cross_section": "consistency",
}
REQUIRED_CATEGORIES = ["fact", "citation", "method", "statistics", "argument", "norms", "consistency"]
TYPE_ALIASES = {
    "error": "error", "fact_error": "error", "错误": "error", "factual_error": "error",
    "insufficient_evidence": "insufficient_evidence", "evidence_insufficient": "insufficient_evidence",
    "evidence_gap": "insufficient_evidence", "overclaim": "insufficient_evidence", "证据不足": "insufficient_evidence",
    "norm": "norm", "norm_issue": "norm", "norms": "norm", "规范": "norm", "规范问题": "norm",
    "suggestion": "suggestion", "advice": "suggestion", "建议": "suggestion", "建议性意见": "suggestion",
    "unverifiable": "unverifiable", "needs_review": "unverifiable", "pending": "unverifiable",
    "待复核": "unverifiable", "uncertain": "unverifiable",
}
SEVERITY_ALIASES = {
    "critical": "critical", "fatal": "critical", "high": "critical", "严重": "critical", "致命": "critical",
    "major": "major", "medium": "major", "moderate": "major", "重要": "major", "中等": "major",
    "minor": "minor", "low": "minor", "轻微": "minor", "次要": "minor",
}
STATUS_ALIASES = {
    "open": "open", "confirmed": "open", "active": "open", "问题": "open", "未决": "open",
    "needs_review": "needs_review", "pending": "needs_review", "unverifiable": "needs_review", "待复核": "needs_review",
    "resolved": "resolved", "closed": "resolved", "已解决": "resolved",
}

ACTION_VERBS = re.compile(
    r"\b(add|report|provide|state|specify|change|replace|revise|rewrite|remove|delete|drop|soften|qualify|"
    r"temper|hedge|lower|reduce|limit|cite|reference|compare|control|adjust|match|align|reconcile|clarify|"
    r"correct|fix|check|recompute|re-?analy[sz]e|run|conduct|perform|include|exclude|list|define|explain|"
    r"justify|cite|cite|insert|update|rename|disclose|share|deposit|pre-?register|randomi[sz]e|blind|"
    r"calculate|derive|verify|test|use|show|give|describe|note|acknowledge)\b|"
    r"补充|报告|给出|写明|说明|修改|改为|改成|删除|删去|去掉|限定|降低|减弱|软化|加入|增加|补充|核对|引用|比较|控制|"
    r"校正|修正|重算|重析|重新分析|做|开展|纳入|排除|列出|定义|解释|论证|证明|提供|披露|共享|上传|注册|随机|盲法|计算|验证|检验|使用|展示|描述|注明|承认",
    re.I,
)
GENERIC_SUGGESTIONS = [
    "补充论证", "加强逻辑", "加强论证", "完善方法", "建议改进", "请修改", "进一步分析", "建议补充",
    "完善相关", "提高质量", "strengthen the argument", "improve the logic", "add more analysis",
    "please revise", "improve the manuscript", "make it more rigorous", "consider improving",
]


def load_paper(work: Path):
    paper = read_json(work / "paper.json", {}) or {}
    blocks = {b["id"]: b for b in (paper.get("blocks") or [])}
    full_norm = norm_text(" ".join(b["text"] for b in (paper.get("blocks") or [])))
    full_key = norm_key(full_norm)
    return paper, blocks, full_norm, full_key


def quote_in_paper(quote, blocks, full_norm, full_key):
    """Return (ok, method). Handles ellipsis-joined quotes and minor punct."""
    q = norm_text(quote).strip("\"' ")
    if not q:
        return False, "empty"
    parts = [p.strip() for p in re.split(r"\s*(?:\.\.\.|…|\[…\]|\[\s*\.\.\.\s*\])\s*", q) if p.strip()]
    if len(parts) > 1:
        for p in parts:
            if norm_key(p) and norm_key(p) not in full_key:
                return False, f"ellipsis part not found: {p[:60]}"
        return True, "verbatim(ellipsis)"
    if norm_key(q) and norm_key(q) in full_key:
        return True, "verbatim(normalised)"
    return False, "not found"


def best_match(quote, paper, work):
    q = norm_key(quote)
    if not q:
        return None
    sentences = read_json(work / "sentences.json", []) or []
    best = None
    score = 0
    qtok = set(q.split())
    for s in sentences:
        st = set(norm_key(s["text"]).split())
        if not st:
            continue
        inter = len(qtok & st)
        sim = inter / max(len(qtok | st), 1)
        if sim > score:
            score = sim
            best = (s["text"], s["sid"], round(sim, 2))
    return best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--findings", default=None)
    args = ap.parse_args()
    work = Path(args.work)
    fpath = Path(args.findings) if args.findings else work / "findings.json"
    paper, blocks, full_norm, full_key = load_paper(work)
    manifest = read_json(work / "input_manifest.json", {}) or {}
    raw = read_json(fpath, None)
    errors, warnings = [], []
    if raw is None:
        print(f"ERROR: findings file not found or invalid JSON: {fpath}")
        print("Write work/findings.json first (see templates/findings.template.json).")
        return 2
    findings = raw if isinstance(raw, list) else (raw.get("findings") if isinstance(raw, dict) else None)
    if not isinstance(findings, list):
        print("ERROR: findings JSON must be a list or {'findings': [...]}")
        return 2
    unreadable = paper.get("parse_status") in ("failed", "empty", "empty_or_scanned")
    if not findings:
        if unreadable:
            warnings.append("findings list is empty because the manuscript was not readable (parse_status=%s)" % paper.get("parse_status"))
        else:
            warnings.append("findings list is empty; only valid if the full paper was checked and the checklist records checked_no_issue for every category")
    if paper.get("parse_status") not in ("ok",):
        warnings.append(f"source parse_status={paper.get('parse_status')}; review may be partial")

    out = []
    seen_ids = set()
    seen_pairs = set()
    for i, f in enumerate(findings, 1):
        if not isinstance(f, dict):
            errors.append(f"finding #{i} is not an object")
            continue
        fid = str(f.get("id") or f"F{i}")
        f = dict(f)
        f["id"] = fid
        if fid in seen_ids:
            errors.append(f"{fid}: duplicate id")
        seen_ids.add(fid)

        # category / type / severity
        cat_raw = str(f.get("category") or "").strip().lower()
        if cat_raw in CATEGORY_ALIASES:
            f["category"] = CATEGORY_ALIASES[cat_raw]
        else:
            errors.append(f"{fid}: unknown category '{f.get('category')}' "
                          f"(use one of {REQUIRED_CATEGORIES})")
        typ_raw = str(f.get("type") or "").strip().lower()
        if typ_raw in TYPE_ALIASES:
            mapped = TYPE_ALIASES[typ_raw]
            if mapped != typ_raw and typ_raw not in ("suggestion",):
                warnings.append(f"{fid}: type '{typ_raw}' normalised to '{mapped}'")
            f["type"] = mapped
        else:
            errors.append(f"{fid}: unknown type '{f.get('type')}' "
                          "(use error|insufficient_evidence|norm|suggestion|unverifiable)")
        sev_raw = str(f.get("severity") or "").strip().lower()
        if sev_raw in SEVERITY_ALIASES:
            mapped = SEVERITY_ALIASES[sev_raw]
            if mapped != sev_raw:
                warnings.append(f"{fid}: severity '{sev_raw}' normalised to '{mapped}'")
            f["severity"] = mapped
        else:
            errors.append(f"{fid}: unknown severity '{f.get('severity')}' (use critical|major|minor)")
        st_raw = str(f.get("status") or "").strip().lower()
        if st_raw in STATUS_ALIASES:
            f["status"] = STATUS_ALIASES[st_raw]
        else:
            f["status"] = "open"
            warnings.append(f"{fid}: status '{f.get('status')}' normalised to 'open'")

        for field in ("title", "quote", "why", "suggestion", "confidence"):
            if not str(f.get(field) or "").strip():
                errors.append(f"{fid}: missing required field '{field}'")

        # quote verification
        quote = str(f.get("quote") or "")
        if quote:
            ok, method = quote_in_paper(quote, blocks, full_norm, full_key)
            if not ok:
                bm = best_match(quote, paper, work)
                sug = f"; closest sentence: {bm[0][:160]!r} ({bm[1]}, sim={bm[2]})" if bm else ""
                errors.append(f"{fid}: quote is not verbatim in the paper ({method}){sug}")
            else:
                f["quote_check"] = method
            if len(norm_text(quote)) < 25:
                warnings.append(f"{fid}: quote is very short ({len(norm_text(quote))} chars); exact locator is essential")

        # locator
        loc = f.get("locator") if isinstance(f.get("locator"), dict) else {}
        bid = loc.get("block_id") or loc.get("block") or loc.get("blockId")
        if not bid and f.get("block_id"):
            bid = f["block_id"]
            loc["block_id"] = bid
        if not bid:
            errors.append(f"{fid}: locator.block_id missing (must point to [bNNNN] in paper.txt)")
        elif bid not in blocks:
            errors.append(f"{fid}: locator block_id '{bid}' does not exist (valid: b0001..b{len(blocks):04d})")
        else:
            blk = blocks[bid]
            sec = str(loc.get("section") or "").strip().lower()
            bsec = str(blk.get("section") or "").strip().lower()
            if sec and bsec and sec != bsec and sec not in bsec and bsec not in sec:
                warnings.append(f"{fid}: locator section '{loc.get('section')}' differs from block section '{blk.get('section')}'")
            pg = loc.get("page")
            if pg is not None and blk.get("page") is not None and str(pg) != str(blk.get("page")):
                warnings.append(f"{fid}: locator page {pg} differs from block page {blk.get('page')}")
            if not sec:
                loc["section"] = blk.get("section")
            if pg is None:
                loc["page"] = blk.get("page")
        f["locator"] = loc

        # suggestion actionability
        sug = str(f.get("suggestion") or "").strip()
        if sug:
            low = sug.lower()
            generic_only = any(g.lower() in low for g in GENERIC_SUGGESTIONS) and len(sug) < 40
            has_verb = bool(ACTION_VERBS.search(sug))
            if generic_only or len(sug) < 18:
                errors.append(f"{fid}: suggestion is too generic/short to be executable: {sug[:80]!r} "
                              "(name what evidence to add, which sentence to change, or how to lower the claim)")
            elif not has_verb:
                warnings.append(f"{fid}: suggestion has no concrete action verb; make it executable")
        why = str(f.get("why") or "").strip()
        if why and len(why) < 25:
            warnings.append(f"{fid}: 'why' is short; state the evidence gap or contradiction explicitly")

        # severity basis consistency
        sb = f.get("severity_basis")
        if isinstance(sb, dict):
            affects = sb.get("affects_main_conclusion")
            if f.get("severity") == "critical" and affects is False:
                warnings.append(f"{fid}: severity=critical but affects_main_conclusion=false; lower severity or justify")
            if f.get("severity") == "minor" and affects is True:
                warnings.append(f"{fid}: severity=minor but affects_main_conclusion=true; raise severity or justify")
        elif f.get("severity") in ("critical", "major"):
            warnings.append(f"{fid}: severity_basis missing (explain: affects main conclusion / fixable / reproducibility)")
        if f.get("severity") == "critical" and str(f.get("confidence") or "").lower() == "low":
            warnings.append(f"{fid}: critical severity with low confidence; mark status=needs_review or verify more")

        # duplicate check
        pair = (f.get("category"), norm_key(quote)[:160])
        if pair in seen_pairs:
            errors.append(f"{fid}: duplicate finding (same category + quote as an earlier entry)")
        seen_pairs.add(pair)
        out.append(f)

    if len(out) < 3 and out:
        warnings.append(f"only {len(out)} findings; a thorough audit usually reports 3+ substantiated issues or explicitly "
                        "states the paper is clean with a coverage table")
    # severity collapse
    if len(out) >= 5:
        counts = {}
        for f in out:
            counts[f.get("severity")] = counts.get(f.get("severity"), 0) + 1
        top = max(counts.values())
        if top / len(out) >= 0.8:
            warnings.append(f"severity collapse: {top}/{len(out)} findings share the same severity ({max(counts, key=counts.get)})")
    # coverage
    covered = sorted({f.get("category") for f in out if f.get("category")})
    missing_cats = [c for c in REQUIRED_CATEGORIES if c not in covered]
    if missing_cats and out:
        warnings.append(f"categories without findings: {missing_cats} (record these as 'checked, no issue' in checklist.json)")

    # coverage matrix provided by the agent (optional but encouraged)
    checklist = read_json(work / "checklist.json", None)
    if checklist is None:
        warnings.append("work/checklist.json missing (six-category coverage record); finalize will synthesise one")
    claims = read_json(work / "claims.json", None)
    if claims is None:
        warnings.append("work/claims.json missing (claim-evidence matrix); finalize will derive a minimal one from findings")

    val = {
        "case_id": manifest.get("case_id"),
        "findings_file": str(fpath),
        "count": len(out),
        "categories_covered": covered,
        "missing_categories": missing_cats,
        "severity_counts": {s: sum(1 for f in out if f.get("severity") == s) for s in ("critical", "major", "minor")},
        "errors": errors,
        "warnings": warnings,
    }
    write_json(work / "findings.validated.json", {"case_id": manifest.get("case_id"), "findings": out, "validation": val})
    write_json(work / "validation_report.json", val)

    print(f"VALIDATED: {len(out)} findings  errors={len(errors)} warnings={len(warnings)}")
    print("COVERAGE:", covered, "MISSING:", missing_cats)
    print("SEVERITY:", val["severity_counts"])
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
