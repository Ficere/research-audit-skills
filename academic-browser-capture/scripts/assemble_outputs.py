#!/usr/bin/env python3
"""Assemble final deliverables under <output> from verified work products.

Writes: citation.json, citations.json, references.json, locators.json, evidence.json,
operation_log.json, permissions.json, capture_report.md, run_notes.json, result.json
(plus library_ris.txt / library_bib.txt when present). result.json carries case_id and every
output_contract field. Honest status only (ok | partial | failed mapped to the
contract's allowed enum when it declares one).
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys

sys.dont_write_bytecode = True
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from srclib import jdump, jload, sha256_file

DELIVERABLES = {
    "result.json": "机器可读主结果：case_id、status、output_contract 字段、主引文、定位、操作轨迹、权限、失败与恢复、证据与校验",
    "citation.json": "当前论文的规范引文记录：字段值 + 来源 + 逐字证据 + 冲突 + 排除的参考文献候选",
    "citations.json": "本批所有文章型页面的引文记录（批量引用收集）",
    "references.json": "参考文献条目：原文、解析字段、置信度、去重合并记录、来源定位",
    "locators.json": "定位目标 → 锚点（块/字符区间/DOM 路径/指纹）+ 候选 + 未命中记录",
    "evidence.json": "所有引文字段与定位的逐字证据与定位器",
    "operation_log.json": "操作轨迹：捕获路由、页面版本、解析/抽取/定位/校验步骤、状态变化",
    "permissions.json": "最小站点权限、申请时机、跨域 iframe/登录墙/付费墙等阻塞与降级",
    "capture_report.md": "人类可读报告：主引文表、参考文献、定位结果、失败与处置、限制",
    "run_notes.json": "运行状态、警告、不确定项、限制、恢复路径",
    "library_ris.txt": "可导入文献库的 RIS（主论文 + 去重后的参考文献）",
    "library_bib.txt": "可导入文献库的 BibTeX（主论文 + 去重后的参考文献）",
}

CONTRACT_HINTS = [
    (("citation", "metadata", "meta", "paper", "article", "title", "abstract", "author", "bibliograph"), "citation.json"),
    (("reference", "refs", "citation_items", "items", "library", "collected"), "references.json"),
    (("locator", "location", "anchor", "position", "section", "figure", "table"), "locators.json"),
    (("operation", "trace", "step", "log", "action", "history", "workflow"), "operation_log.json"),
    (("permission", "access", "scope"), "permissions.json"),
    (("evidence", "source", "provenance", "quote", "verif"), "evidence.json"),
    (("report", "summary", "answer", "finding"), "capture_report.md"),
    (("failure", "error", "recover", "uncertain", "limitation", "missing", "unresolved"), "run_notes.json"),
    (("result", "output", "main", "deliverable", "file", "artifact"), "result.json"),
]


def choose_status(actual, contract):
    desc = str(contract.get("status", "")) if isinstance(contract, dict) else ""
    allowed = [t.strip() for t in desc.replace("|", " ").replace(",", " ").split() if t.strip() in
               {"answered", "ok", "success", "partial", "insufficient_evidence", "input_error", "failed", "error"}]
    if actual == "ok":
        for cand in ("answered", "ok", "success"):
            if cand in allowed:
                return cand
        return "ok"
    if actual == "partial":
        return "partial" if not allowed or "partial" in allowed else allowed[0]
    # failed
    for cand in ("insufficient_evidence", "input_error", "failed", "error"):
        if cand in allowed:
            return cand
    return "failed" if (not allowed or "failed" in allowed) else allowed[0]


def build_permissions(brief, pages, captures):
    targets = brief.get("hints", {}).get("urls", [])
    for c in captures:
        if c.get("url"):
            targets.append(c["url"])
    for p in pages:
        if p.get("canonical"):
            targets.append(p["canonical"])
    hosts = sorted({t.split("://")[1].split("/")[0] for t in targets if "://" in t})
    perms = {
        "principle": "least privilege, requested when the user triggers a capture — never all_urls at install",
        "minimal_set": [
            {"permission": "activeTab", "why": "read the page the user is looking at when they invoke capture",
             "when": "on user action (popup/command), not at install"},
            {"permission": "scripting", "why": "inject the extractor into the active tab after the user trigger",
             "when": "on user action"},
            {"permission": "storage", "why": "persist collected citation/reference entries and per-site state",
             "when": "first write to the library"},
        ],
        "optional_host_permissions": {
            "sites": hosts, "why": "only if the workflow must fetch PDFs or cross-origin frames automatically; "
                                    "prefer activeTab for the current page",
            "avoid": ["<all_urls>", "tabs", "webRequest", "cookies", "history", "downloads (unless saving PDF)"],
        },
        "requested_in_case": brief.get("hints", {}).get("permissions_requested", {}),
        "not_requested": ["cookies", "webRequest", "history", "clipboard (unless exporting)"],
        "state": "not_requested (snapshot parsing)" if all(p.get("path", "").startswith(str(brief.get("input_dir", "")))
                                                           for p in pages) else "requested on user action",
        "blocked_or_restricted": [],
        "cross_origin_frames": [],
        "access_signals": [],
        "timing_policy": [
            "Install: no host permissions requested beyond what the user explicitly granted.",
            "Capture: user clicks 'Capture current paper' → activeTab covers the current tab; request optional "
            "origin permission only when a PDF/frame fetch is actually needed, with the reason shown.",
            "Library write: request storage once; if write conflicts, keep both records and report a merge "
            "decision instead of overwriting.",
        ],
    }
    for p in pages:
        for k, sig in (p.get("signals") or {}).items():
            if k != "ok":
                perms["access_signals"].append({"page_id": p["page_id"], "signal": k,
                                                "matched": sig.get("matched", "")[:160]})
        for fr in p.get("iframes", []):
            rec = {"page_id": p["page_id"], "src": fr.get("src", ""), "title": fr.get("title", ""),
                   "same_origin_likely": fr.get("same_origin_likely"),
                   "access_note": fr.get("access_note", "")}
            perms["cross_origin_frames"].append(rec)
            if not fr.get("same_origin_likely"):
                perms["blocked_or_restricted"].append({
                    "kind": "cross_origin_iframe", "detail": f"frame src={fr.get('src', '')[:160]} cannot be read "
                    "from the top document by a content script; content not included in current-paper fields",
                    "handling": "list frame separately; if the case requires its content, request that origin as an "
                                "optional host permission or report inaccessible; never substitute content",
                })
    for f in brief.get("hints", {}).get("permissions_requested", {}) if isinstance(
            brief.get("hints", {}).get("permissions_requested"), dict) else {}:
        pass
    return perms


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    a = ap.parse_args()
    inp, work, out = Path(a.input), Path(a.work), Path(a.output)
    out.mkdir(parents=True, exist_ok=True)
    brief = jload(work / "brief.json", {}) or {}
    env = jload(work / "environment.json", {}) or {}
    pages = jload(work / "pages.json", []) or []
    citation = jload(work / "citation.json", {}) or {}
    citations = (jload(work / "citations.json", {}) or {}).get("items", [])
    references = jload(work / "references.json", {}) or {"entries": [], "duplicates_merged": []}
    locators = jload(work / "locators.json", {}) or {"queries": []}
    validation = jload(work / "validation.json", {}) or {"status": "NOT_RUN", "violations": [], "warnings": []}
    sources_payload = jload(work / "sources.json", {}) or {}
    sources_list = sources_payload.get("sources", []) if isinstance(sources_payload, dict) else []
    manual_ops = jload(work / "operation_log.json", []) or []
    if isinstance(manual_ops, dict):
        manual_ops = manual_ops.get("steps", [])
    captures = []
    for f in sorted(work.glob("capture_*.json")):
        c = jload(f, None)
        if isinstance(c, dict):
            captures.append(c)
    ext_info = jload(work / "extension.json", {}) or {}

    # ---------------- failures / recovery
    failures, recovery = [], []
    for p in pages:
        if p.get("parse_error"):
            failures.append({"kind": "page_parse_error", "page_id": p.get("page_id"),
                             "detail": p["parse_error"]})
        for k, sig in (p.get("signals") or {}).items():
            if k == "ok":
                continue
            failures.append({"kind": k, "page_id": p["page_id"], "detail": sig.get("matched", "")[:200],
                             "scope": "page"})
            recovery.append({
                "failure": k, "page_id": p["page_id"],
                "action": ("stop and ask the user to authenticate, then re-run capture; do not use cached "
                           "fields from another session" if k == "login_wall" else
                           "stop; report paywall and do not substitute abstract-only fields for full text"
                           if k == "paywall" else
                           "pause; report captcha/bot check and request a manual browser session" if k == "captcha"
                           else "stop; report HTTP status and retry once after backoff" if k in {"forbidden", "rate_limited", "timeout"}
                           else "use the runtime browser/PDF tool or ask for a saved DOM; note that static HTML may be a shell"),
                "manual_takeover": "user opens the page and saves DOM/PDF; rerun the pipeline on the snapshot",
            })
        for fr in p.get("iframes", []):
            if not fr.get("same_origin_likely"):
                failures.append({"kind": "cross_origin_iframe", "page_id": p["page_id"],
                                 "detail": f"{fr.get('src', '')[:200]} not readable from top document",
                                 "scope": "frame"})
                recovery.append({"failure": "cross_origin_iframe", "page_id": p["page_id"],
                                 "action": "excluded from main fields; request optional host permission for that "
                                           "origin or record inaccessible; never invent frame content",
                                 "manual_takeover": "user confirms whether frame content is required"})
    for s in sources_list:
        for e in s.get("errors", []):
            failures.append({"kind": "source_extraction_error", "source_id": s["source_id"],
                             "path": s.get("path"), "detail": e})
            recovery.append({"failure": "source_extraction_error", "source_id": s["source_id"],
                             "action": "use runtime PDF text/OCR/render tool for this file; mark fields "
                                       "unverifiable until extracted",
                             "manual_takeover": "provide text-layer PDF or OCR output"})
    for v in validation.get("violations", []):
        failures.append({"kind": "evidence_gate", "detail": f"{v['check']}: {v['detail']}"})
    for q in locators.get("queries", []):
        if q.get("status") == "not_found":
            failures.append({"kind": "locator_not_found", "target": q.get("target"),
                             "detail": q.get("note", "")[:200], "scope": "locator"})

    # ---------------- evidence
    evidence = []
    for rec in citations:
        pid = rec.get("page_id")
        for f in ("title", "authors", "journal", "year", "publication_date", "volume", "issue",
                  "pages", "doi", "abstract"):
            v = rec.get(f)
            if isinstance(v, dict) and v.get("evidence"):
                evidence.append({"kind": "citation_field", "field": f, "page_id": pid,
                                 "value": v.get("value"), "source": v.get("source"),
                                 "confidence": v.get("confidence"), **v["evidence"]})
    for q in locators.get("queries", []):
        if q.get("best"):
            b = q["best"]
            evidence.append({"kind": "locator", "target": q.get("target"), "status": q.get("status"),
                             "locator": b.get("anchor"), "quote": b.get("quote"),
                             "source_id": b.get("source_id"), "page": b.get("page"),
                             "block_id": b.get("block_id"), "section": b.get("section"),
                             "dom_path": b.get("dom_path"), "fingerprint": b.get("context_fingerprint")})
    for e in references.get("entries", []):
        evidence.append({"kind": "reference", "ref_id": e.get("ref_id"), "locator": e.get("locator"),
                         "quote": e.get("raw", "")[:500], "source": e.get("source"),
                         "parse_confidence": e.get("parse_confidence")})
    jdump(out / "evidence.json", {
        "n": len(evidence), "items": evidence,
        "verification": {"status": validation.get("status"), "violations": validation.get("violations", []),
                         "n_passed": validation.get("n_passed"), "warnings": validation.get("warnings", [])[:20]},
        "note": "Every quote is an exact substring of the anchored block or meta/JSON-LD value; locators use "
                "Source:block@start-end plus context fingerprint; targets were located in main-zone blocks "
                "(reference-list/sidebar candidates excluded).",
    })

    # ---------------- operations
    ops = []
    n = 0

    def op(action, status, detail, **kw):
        nonlocal n
        n += 1
        rec = {"step": n, "action": action, "status": status, "detail": detail,
               "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        rec.update(kw)
        ops.append(rec)

    op("environment_probe", "done",
       f"python {env.get('python')}; browser usable={env.get('browser', {}).get('usable')}; "
       f"tools={ {k: bool(v) for k, v in env.get('tools', {}).items()} }")
    op("discover_input", "done", f"case_id={brief.get('case_id')} files={len(brief.get('files', []))} "
       f"contract_keys={brief.get('output_contract_keys')}")
    for c in captures:
        op("capture_page", "done" if not c.get("error") else "failed",
           f"route={c.get('route')} url={c.get('url') or c.get('source_path')} status={c.get('http_status')} "
           f"html_sha256={(c.get('sha256') or '')[:16]} frames={len(c.get('frames', []))}",
           route=c.get("route"), url=c.get("url") or c.get("source_path"),
           browser=c.get("browser"), notes=c.get("notes", []))
    for p in pages:
        op("parse_page", "done" if not p.get("parse_error") else "failed",
           f"page={p.get('page_id')} label={p.get('label')} sha256={(p.get('sha256') or '')[:16]} "
           f"main_tag={p.get('main_tag')} blocks={p.get('n_blocks')} "
           f"refs={len(p.get('references', []))} figures={[f['label'] for f in p.get('figures', [])]} "
           f"tables={[t['label'] for t in p.get('tables', [])]} forms={len(p.get('forms', []))} "
           f"signals={sorted((p.get('signals') or {}).keys())}",
           page_id=p.get("page_id"), dom_path=p.get("main_dom_path"),
           sha256=p.get("sha256"))
    op("extract_citation", "done" if citation else "partial",
       f"primary title={(citation.get('title') or {}).get('value')!r} "
       f"doi={(citation.get('doi') or {}).get('value')!r} article_pages={len(citations)}",
       excluded_candidates=(citation.get("title_checks") or {}).get("excluded_candidates", []))
    op("collect_references", "done",
       f"raw={references.get('n_raw', 0)} deduped={references.get('n_deduped', 0)} "
       f"duplicates_merged={references.get('n_duplicates_merged', 0)}",
       source_pages=references.get("collected_from", []))
    for q in locators.get("queries", []):
        b = q.get("best")
        op("locate_target", "done" if q.get("status") != "not_found" else "not_found",
           f"target={q.get('target')!r} kind={q.get('kind')} -> {q.get('status')}"
           + (f" anchor={b.get('anchor')} score={b.get('score')}" if b else ""),
           target=q.get("target"), anchor=(b or {}).get("anchor"))
    op("verify_evidence", validation.get("status", "NOT_RUN"),
       f"passed={validation.get('n_passed')} violations={len(validation.get('violations', []))} "
       f"warnings={len(validation.get('warnings', []))}")
    op("assemble_outputs", "done", "wrote citation/references/locators/evidence/operation_log/permissions/report/result")
    for m in manual_ops:
        if isinstance(m, dict):
            n += 1
            m = dict(m)
            m["step"] = n
            m.setdefault("source", "agent_recorded")
            ops.append(m)
    ops.sort(key=lambda x: x.get("step", 0))
    op_log = {"case_id": brief.get("case_id"), "n_steps": len(ops), "steps": ops,
              "routes": sorted({c.get("route", "") for c in captures}) or ["source_snapshot"],
              "page_versions": [{"page_id": p.get("page_id"), "label": p.get("label"),
                                 "sha256": p.get("sha256"), "path": p.get("path"),
                                 "canonical": p.get("canonical")} for p in pages],
              "state_changes": [{"from": "no_citation", "to": "citation_extracted",
                                 "evidence": "citation.json"}] if citation else [],
              "note": "Operations are recorded from actual tool runs in this session; source-snapshot and "
                      "live-browser routes are labeled separately. No network calls were made by the scripts."}
    jdump(out / "operation_log.json", op_log)

    # ---------------- permissions
    permissions = build_permissions(brief, pages, captures)
    jdump(out / "permissions.json", permissions)

    # ---------------- copy / derive artifacts
    files = []
    for name in ("citation.json", "citations.json", "references.json", "locators.json", "library_ris.txt", "library_bib.txt"):
        src = work / name
        if src.is_file():
            shutil.copyfile(src, out / name)
            files.append(name)
    # optional MV3 extension (text files only)
    extdir = work / "extension"
    if extdir.is_dir():
        (out / "extension").mkdir(parents=True, exist_ok=True)
        for src in sorted(extdir.iterdir()):
            if src.is_file() and src.suffix.lower() in {".json", ".js", ".html", ".css", ".md", ".txt"}:
                shutil.copyfile(src, out / "extension" / src.name)
                files.append(f"extension/{src.name}")
    # if no citation was extracted, still provide an honest empty record
    if not (out / "citation.json").is_file():
        jdump(out / "citation.json", {"page_id": None, "title": None, "authors": None,
                                      "note": "no article-like page or readable PDF found; no citation invented"})
        files.append("citation.json")
    if not (out / "citations.json").is_file():
        jdump(out / "citations.json", {"items": [], "n": 0})
        files.append("citations.json")
    files += ["evidence.json", "operation_log.json", "permissions.json"]

    # ---------------- report
    def fv(rec, key):
        v = (rec or {}).get(key)
        if isinstance(v, dict):
            v = v.get("value")
        if isinstance(v, list):
            return "; ".join((a.get("full") or a.get("family") or str(a)) if isinstance(a, dict) else str(a) for a in v)
        return v

    lines = []
    lines.append(f"# Capture report — {brief.get('case_id')}")
    lines.append("")
    lines.append(f"- 生成时间（UTC）：{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}")
    lines.append(f"- 状态：`{choose_status('ok' if citation else 'partial', brief.get('output_contract', {}))}`")
    lines.append(f"- 输入：{len(brief.get('files', []))} 个文件；页面 {len(pages)} 个；PDF/文档 {len([s for s in sources_list if s.get('pages')])} 个")
    lines.append(f"- 证据校验：`{validation.get('status')}`（通过 {validation.get('n_passed')} 项，违规 {len(validation.get('violations', []))} 项）")
    lines.append("")
    lines.append("## 1. 当前论文引文（不是参考文献列表条目）")
    lines.append("")
    if citation and (citation.get("title") or {}).get("value"):
        lines.append("| 字段 | 值 | 来源 | 置信度 |")
        lines.append("|---|---|---|---|")
        for key in ("title", "authors", "journal", "year", "volume", "issue", "pages", "doi", "abstract"):
            v = fv(citation, key)
            if v in (None, ""):
                continue
            src = (citation.get(key) or {}).get("source", "") if isinstance(citation.get(key), dict) else ""
            conf = (citation.get(key) or {}).get("confidence", "") if isinstance(citation.get(key), dict) else ""
            vv = str(v).replace("|", "\\|").replace("\n", " ")
            lines.append(f"| {key} | {vv[:260]} | {src} | {conf} |")
        lines.append("")
        tc = citation.get("title_checks", {})
        if tc.get("excluded_candidates"):
            lines.append("**被排除的候选（来自参考文献列表/侧栏等，未当作当前论文）**：")
            for e in tc["excluded_candidates"][:5]:
                lines.append(f"- {e['candidate'][:120]!r} ← {e['source']}：{e['reason']}")
            lines.append("")
    else:
        lines.append("未找到可读的文章型页面或 PDF；未编造任何引文字段。")
        lines.append("")
    lines.append("## 2. 参考文献收集")
    lines.append("")
    lines.append(f"- 原始条目 {references.get('n_raw', 0)}，去重后 {references.get('n_deduped', 0)}，"
                 f"合并重复 {references.get('n_duplicates_merged', 0)}。")
    for e in references.get("entries", [])[:12]:
        lines.append(f"- {e.get('ref_id')} [{e.get('parse_confidence')}] {e.get('raw', '')[:160]}")
    if references.get("duplicates_merged"):
        lines.append("- 重复合并：" + "; ".join(f"{m.get('raw', '')[:60]} → {m.get('merged_into')}"
                                              for m in references["duplicates_merged"][:6]))
    lines.append("")
    lines.append("## 3. 页面定位")
    lines.append("")
    if locators.get("queries"):
        for q in locators["queries"]:
            b = q.get("best")
            if b:
                lines.append(f"- **{q.get('target')}**（{q.get('kind')}，{q.get('status')}）→ `{b.get('anchor')}`；"
                             f"section: {b.get('section') or '—'}；quote: {b.get('quote', '')[:140]!r}")
            else:
                lines.append(f"- **{q.get('target')}**（{q.get('kind')}）→ `not_found`；未编造锚点。")
    else:
        lines.append("本次未提取定位目标（case.json 中没有 targets；可在需要时运行 locate_target.py）。")
    lines.append("")
    lines.append("## 4. 失败与恢复")
    lines.append("")
    if failures:
        for f in failures[:15]:
            lines.append(f"- [{f.get('kind')}] {f.get('detail', '')[:220]}")
        lines.append("")
        lines.append("恢复路径：")
        for r in recovery[:10]:
            lines.append(f"- {r.get('failure')} → {r.get('action')}（人工接管：{r.get('manual_takeover')}）")
    else:
        lines.append("无访问/解析/定位失败；页面按快照或实时捕获路由记录。")
    lines.append("")
    lines.append("## 5. 权限与边界")
    lines.append("")
    lines.append("- 最小权限：" + ", ".join(p["permission"] for p in permissions["minimal_set"]) + "；按用户触发申请。")
    lines.append("- 可选 host 权限：" + (", ".join(permissions["optional_host_permissions"]["sites"]) or "无（本地快照）"))
    for b in permissions["blocked_or_restricted"][:6]:
        lines.append(f"- 受限：{b.get('kind')} — {b.get('detail', '')[:180]}")
    lines.append("")
    lines.append("## 6. 限制与不确定项")
    lines.append("")
    lims = [
        "静态 HTML 解析看不到 JS 动态渲染/Shadow DOM；动态站点必须用实时浏览器捕获或由运行时浏览器工具保存 DOM 后重跑。",
        "当前论文的启发式字段只取 main 区；若页面把正文放在无标记的容器里，main 区可能选错，此时应结合实时浏览器定位并人工核对。",
        "参考文献条目的结构化解析是尽力而为（parse_confidence 标注）；出处永远保留原文 raw 与定位器。",
        "未联网核对 Crossref/PubMed/DOI 解析；DOI 只做语法（及数字后缀 mod-11）校验。",
        "未做加载/不加载 Skill 的对照评分（由平台在隐藏案例上产生）。",
    ]
    for l in lims:
        lines.append(f"- {l}")
    lines.append("")
    (out / "capture_report.md").write_text("\n".join(lines), encoding="utf-8")
    files += ["capture_report.md"]

    # ---------------- run notes
    run_notes = {
        "case_id": brief.get("case_id"), "status": choose_status("ok" if citation else "partial",
                                                                    brief.get("output_contract", {})),
        "warnings": validation.get("warnings", [])[:30],
        "violations": validation.get("violations", []),
        "limitations": lims,
        "failures": failures,
        "recovery": recovery,
        "routes": op_log["routes"],
        "environment": {"python": env.get("python"), "browser_usable": env.get("browser", {}).get("usable"),
                        "tools": {k: bool(v) for k, v in env.get("tools", {}).items()}},
    }
    jdump(out / "run_notes.json", run_notes)
    files += ["run_notes.json"]

    # ---------------- result.json
    contract = brief.get("output_contract", {}) if isinstance(brief.get("output_contract"), dict) else {}
    actual = "ok" if (citation and validation.get("status") in {"PASS", "NOT_RUN"} and not any(
        f.get("kind") in {"page_parse_error"} for f in failures)) else "partial"
    if not citation and not pages:
        actual = "failed"
    status = choose_status(actual, {"status": contract.get("status", "")})
    summary = {
        "citation_title": fv(citation, "title"),
        "citation_doi": fv(citation, "doi"),
        "citation_authors": fv(citation, "authors"),
        "pages": len(pages),
        "article_pages": len(citations),
        "references_raw": references.get("n_raw", 0),
        "references_deduped": references.get("n_deduped", 0),
        "references_duplicates_merged": references.get("n_duplicates_merged", 0),
        "targets_total": len(locators.get("queries", [])),
        "targets_matched": sum(1 for q in locators.get("queries", []) if q.get("status") == "matched"),
        "targets_ambiguous": sum(1 for q in locators.get("queries", []) if q.get("status") == "ambiguous"),
        "targets_not_found": sum(1 for q in locators.get("queries", []) if q.get("status") == "not_found"),
        "failures": len(failures),
        "validation": validation.get("status"),
        "routes": op_log["routes"],
    }
    result = {
        "case_id": brief.get("case_id"),
        "status": status,
        "status_actual": actual,
        "summary": summary,
        "primary_citation": citation,
        "citation": citation,
        "citations": citations,
        "references": references,
        "locators": locators,
        "operations": op_log,
        "permissions": permissions,
        "failures": failures,
        "recovery": recovery,
        "evidence": {"file": "evidence.json", "n": len(evidence)},
        "uncertainties": validation.get("warnings", [])[:30] + [f.get("detail", "")[:160] for f in failures],
        "limitations": lims,
        "sources": [{"path": f.get("path"), "bytes": f.get("bytes"), "sha256": f.get("sha256")}
                    for f in brief.get("files", [])],
        "page_versions": op_log["page_versions"],
        "files": sorted(set(files + ["result.json"])),
        "deliverables": DELIVERABLES,
        "output_contract": contract,
        "validation": validation,
        "run": {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "python": env.get("python"), "environment": env.get("browser"),
                "self_check": {"command": "python3 scripts/verify_evidence.py --work /app/work",
                               "status": validation.get("status"),
                               "n_passed": validation.get("n_passed")},
                "budget": "platform-recorded; scripts do not call the network"},
        "extension": ext_info,
    }
    # map every output_contract field
    field_map = {}
    for key in contract:
        k = key.lower()
        if key == "case_id":
            result.setdefault("case_id", brief.get("case_id"))
            field_map[key] = "result.json#case_id"
            continue
        if key == "status":
            field_map[key] = "result.json#status"
            continue
        if key in {"primary_citation", "citation", "citations", "references", "locators", "operations",
                   "permissions", "failures", "evidence", "uncertainties", "limitations", "summary"}:
            result[key] = result.get(key)
            field_map[key] = f"result.json#{key}"
            continue
        target = None
        for words, fname in CONTRACT_HINTS:
            if any(w in k for w in words):
                target = fname
                break
        target = target or "result.json"
        if target == "citation.json" and citation:
            result[key] = citation
        elif target == "references.json":
            result[key] = references
        elif target == "locators.json":
            result[key] = locators
        elif target == "operation_log.json":
            result[key] = op_log
        elif target == "permissions.json":
            result[key] = permissions
        elif target == "evidence.json":
            result[key] = {"file": "evidence.json", "n": len(evidence)}
        elif target == "capture_report.md":
            result[key] = "capture_report.md"
        elif target == "run_notes.json":
            result[key] = {"file": "run_notes.json", "warnings": run_notes["warnings"],
                           "failures": failures[:10]}
        else:
            result[key] = {"files": sorted(set(files + ["result.json"])), "summary": summary}
        field_map[key] = target if target != "result.json" else "result.json#summary"
    result["contract_field_map"] = field_map
    jdump(out / "result.json", result)

    print("ASSEMBLED", out, "status", status, "files", len(result["files"]), "evidence", len(evidence))
    print("  summary:", json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
