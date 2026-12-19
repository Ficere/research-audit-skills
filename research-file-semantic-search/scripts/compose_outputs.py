#!/usr/bin/env python3
"""Assemble final deliverables in <output>: answers, evidence, library_index, report, operations,
issues, run_notes and result.json (mapped to the case output_contract). Gate must print RESULT: PASS.

Usage: compose_outputs.py --input /input --work /app/work --output /app/output
Writes : answers.json, evidence.json, library_index.json, search_report.md, operations_log.json,
         issues.json, run_notes.json, result.json (+ contract-mapped filenames).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from skilllib import (append_op, read_json, read_jsonl, utcnow, write_json)  # noqa: E402
from verify_outputs import load_answer_plan, verify  # noqa: E402

SKILL_NAME = "research-file-semantic-search"
SKILL_VERSION = "1.0.0"


def md_table(rows, header):
    def cell(x):
        return str(x if x is not None else "—").replace("|", "/").replace("\n", " ")
    out = ["| " + " | ".join(header) + " |", "|" + "|".join(["---"] * len(header)) + "|"]
    for r in rows:
        out.append("| " + " | ".join(cell(x) for x in r) + " |")
    return out


def short_sha(s):
    return (s or "")[:12]


def build_answers(results, plan, plan_present, evidence):
    out = []
    for r in results:
        rid = r["id"]
        pa = plan.get(rid) or {}
        hits = r.get("hits") or []
        status = r.get("status")
        if hits:
            if pa.get("status") in ("answered", "partial"):
                status = pa["status"]
        else:
            status = pa.get("status") if pa.get("status") in ("not_found", "needs_review") else status
        answer_text = pa.get("answer") or pa.get("summary") or pa.get("answer_text") or ""
        claims = pa.get("claims")
        if isinstance(claims, str):
            claims = [{"text": claims}]
        if not isinstance(claims, list):
            claims = []
        norm_claims = []
        for c in claims:
            if isinstance(c, str):
                c = {"text": c, "hit_ids": []}
            if not isinstance(c, dict):
                continue
            ids = c.get("hit_ids") or c.get("citations") or c.get("evidence_hit_ids") or []
            if isinstance(ids, str):
                ids = [ids]
            norm_claims.append({"text": str(c.get("text") or c.get("claim") or "").strip(),
                                "hit_ids": [str(x) for x in ids],
                                "auto": False})
        auto = False
        if not answer_text and not norm_claims:
            auto = True
            if hits:
                answer_text = ("No human/agent synthesis was supplied; the claims below are verbatim source excerpts "
                               "ranked by relevance (未提供综合结论；下列为按相关性排序的原文证据摘录，可直接按引用复核).")
                for h in hits[:3]:
                    norm_claims.append({"text": h.get("first_sentence") or h.get("quote"), "hit_ids": [h["hit_id"]],
                                        "auto": True, "excerpt_from_source": True})
            else:
                answer_text = ("No supporting passage was found under the given constraints (未找到满足约束的证据)。"
                               "See filters / blockers / unsearchable files below.")
        out.append({
            "id": rid, "question": r.get("question"), "status": status, "reason": r.get("reason"),
            "answer": answer_text, "claims": norm_claims, "auto_generated": auto,
            "filters": r.get("filters"), "filter_audit": r.get("filter_audit"),
            "filter_blockers": r.get("filter_blockers") or {},
            "unsearchable_after_filter": r.get("unsearchable_after_filter") or [],
            "coverage": r.get("coverage"),
            "independent_evidence": r.get("independent_evidence"),
            "hits": hits,
            "relaxation_preview": r.get("relaxation_preview"),
        })
    return out


def build_issues(docs, works, versions, results, verification, manifest):
    issues = []
    n = 0

    def add(sev, typ, target, detail, action=""):
        nonlocal n
        n += 1
        issues.append({"id": "IS%03d" % n, "severity": sev, "type": typ, "target": target,
                       "detail": detail, "action": action})
    for d in docs:
        st = d.get("status")
        if st == "indexed":
            continue
        sev = "high" if st in ("inaccessible", "parse_failed", "needs_ocr", "unsupported") else "medium"
        action = {
            "inaccessible": "check file permissions/encryption; do not cite this file as evidence",
            "needs_ocr": "run runtime pdf-render-tool + ocr-tool, save text to work/sidecars/<sha256>.json, re-run extract_library.py",
            "parse_failed": "inspect errors; try runtime pdf-text-tool/office-renderer or save sidecar text",
            "empty_text": "verify the file is not blank; use sidecar text if available",
            "unsupported": "convert with runtime office-renderer or add sidecar text; do not fabricate content",
        }.get(st, "inspect errors")
        add(sev, "document_" + str(st), d.get("path"),
            "; ".join(d.get("errors") or []) or ("status=" + str(st)), action)
    for w in works:
        for c in w.get("conflicts") or []:
            add("medium", "metadata_conflict", w.get("work_id"),
                "field %s differs across versions: %s" % (c.get("field"), json.dumps(c.get("values"), ensure_ascii=False)),
                "work-level metadata prefers canonical document; document-level values retained")
    for a in versions.get("aliases") or []:
        if not a.get("resolved"):
            add("medium", "alias_unresolved", a.get("alias"), "alias target not found: %s" % a.get("target"),
                "confirm alias in case notes or metadata_overrides.json")
    for u in versions.get("unresolved_notes") or []:
        add("low", "version_note_unresolved", u.get("raw", "")[:80], "no known file mentioned in version note",
            "annotate manually if the note affects version ranking")
    for r in results:
        st = r.get("status")
        if st in ("partial", "needs_review", "not_found"):
            detail = "status=%s reason=%s" % (st, r.get("reason"))
            if r.get("filter_blockers"):
                detail += " blockers=%s" % json.dumps(r["filter_blockers"], ensure_ascii=False)
            if r.get("unsearchable_after_filter"):
                detail += " unsearchable=%s" % [u["path"] for u in r["unsearchable_after_filter"]]
            if (r.get("coverage") or {}).get("missing_aspects"):
                detail += " missing_aspects=%s" % json.dumps(r["coverage"]["missing_aspects"], ensure_ascii=False)[:400]
            add("medium" if st != "not_found" else "low", "question_" + st, r["id"], detail,
                "inspect filters/query plan/unsearchable files; never relax hard filters silently")
        if r.get("relaxation_preview"):
            add("low", "relaxation_preview_generated", r["id"],
                "candidates exist only if hard filters are ignored; they are NOT answers", "do not cite; user may relax filters explicitly")
    for e in verification.get("errors") or []:
        add("high", "verification_error", e.get("code"), e.get("message"), "fix before delivery")
    return issues


def build_report(case_id, status, docs, versions, results, answers, issues, ops, manifest, verification, limitations, now):
    L = []
    add = L.append
    add("# 科研文件语义检索报告 / Research File Semantic Search Report")
    add("")
    add("- **case_id**: `%s`" % case_id)
    add("- **status**: `%s`" % status)
    add("- **generated_at (UTC)**: %s" % now)
    add("- **输入目录**: `%s`" % manifest.get("input_dir"))
    add("- **问题数**: %d；**文件数**: %d" % (len(results), len(docs)))
    add("")
    add("## 1. 范围、方法与可复核约定")
    add("")
    add("- **盘点**：遍历输入目录全部文件；计算 sha256/大小/权限位；记录格式、文本块数、页数、抽取路线与错误。")
    add("- **抽取**：PDF（PyMuPDF/pypdf → pdflite 回退 → 运行工具 sidecar/OCR）、DOCX/XLSX/PPTX（zip+XML）、TXT/MD/CSV/JSON/HTML/XML。"
        "每条证据锚定到 `block_id`（文档+段落/行）+ 章节 + 页码/印刷页码（可得时）。")
    add("- **版本/去重**：sha256 相同=副本；别名/`version_notes`/文件名版本标记/标题或 DOI 相同=同一作品；"
        "只有每个作品的最新可读版本（canonical）计为独立证据；副本与旧版本仍可检索，但标记 `independent=false` 并共享 `evidence_group`。")
    add("- **过滤**：题目/查询计划中的每个过滤键都是硬约束；文档缺该字段记 `field_missing`（不默认满足），"
        "条件无法满足时如实返回 `not_found` + `filter_blockers`；`relaxation_preview` 仅供诊断，绝不作为答案。")
    add("- **检索**：概念词组 + 同义词/缩写/中英变体（来自 `query_plan.json`）、分词（英文词形+中文二元组）、"
        "BM25 + 概念覆盖 + 章节/标题加权；命中是 block 级并可逐字复核。")
    add("- **回链**：每条命中含 `path / sha256 / version / page / printed_page / section / block_id / quote_start-end / quote`；"
        "`verify_outputs.py` 复核引文逐字存在、定位一致、过滤器满足、副本/版本不冒充独立证据。")
    add("")
    inv = manifest.get("output_contract") or {}
    add("## 2. 资料库清单与抽取状态")
    add("")
    dsum = {}
    for d in docs:
        dsum[d["status"]] = dsum.get(d["status"], 0) + 1
    add("- 状态计数: `%s`" % json.dumps(dsum, ensure_ascii=False))
    routes = sorted({str(d.get("extraction_route") or "none") for d in docs})
    add("- 抽取路线: `%s`" % json.dumps({k: sum(1 for d in docs if str(d.get("extraction_route") or "none") == k) for k in routes}, ensure_ascii=False))
    add("")
    rows = []
    for d in docs:
        m = d.get("metadata") or {}
        rows.append([d["doc_id"], d["path"], d.get("type"), d.get("status"), d.get("blocks"),
                     str(d.get("text_chars")), short_sha(d.get("sha256")),
                     "%s / %s / %s / v%s / %s" % (m.get("project", "—"), m.get("year", "—"), m.get("batch", "—"),
                                                    m.get("version", "—"), m.get("doc_type", "—"))])
    L.extend(md_table(rows, ["ID", "文件", "类型", "状态", "块", "字符", "sha256", "project/year/batch/version/type"]))
    add("")
    for d in docs:
        if d.get("status") != "indexed":
            add("- **%s** `%s`: %s — %s" % (d["doc_id"], d["path"], d.get("status"),
                                            "; ".join(d.get("errors") or []) or "no detail"))
    add("")
    add("## 3. 版本、副本与别名")
    add("")
    st = versions.get("stats") or {}
    add("- 作品数 %s；版本链作品 %s；sha256 重复组 %s；别名 %s；元数据冲突 %s" % (
        st.get("works"), st.get("versioned_works"), st.get("duplicates"), st.get("aliases"), st.get("conflicts")))
    add("")
    rows = []
    for w in versions.get("works") or []:
        rows.append([w["work_id"], w["title"][:60], w["canonical_doc_id"],
                     ", ".join("%s(%s%s)" % (m["doc_id"], m["role"], "" if m["independent"] else "*)") for m in w["members"]),
                     ", ".join(c["field"] for c in w.get("conflicts") or []) or "—"])
    L.extend(md_table(rows, ["作品", "标题", "canonical", "成员(role, * = 非独立)", "冲突字段"]))
    add("")
    if versions.get("aliases"):
        for a in versions["aliases"]:
            add("- 别名 `%s` → `%s`（%s）" % (a.get("alias"), a.get("target"), "resolved" if a.get("resolved") else "UNRESOLVED"))
    for d in versions.get("note_directives") or []:
        add("- 版本说明（%s, docs=%s）: %s" % (d.get("kind"), d.get("docs"), d.get("raw", "")[:200]))
    add("")
    add("## 4. 问题与答案（逐条证据回链）")
    add("")
    if not results:
        add("（无问题结果）")
    for r in results:
        a = answers.get(r["id"]) or {}
        add("### %s — %s" % (r["id"], (r.get("question") or "(no text)").strip()))
        add("")
        add("- **状态**: `%s`（%s）" % (a.get("status"), a.get("reason") or ""))
        filters = r.get("filters") or {}
        add("- **硬过滤**: `%s`" % (json.dumps(filters, ensure_ascii=False) if filters else "(none)"))
        fa = r.get("filter_audit") or {}
        add("- **过滤审计**: 通过 %s / 共 %s；排除 %s；原因 %s" % (
            fa.get("passed"), fa.get("total_docs"), fa.get("excluded_count"),
            json.dumps(fa.get("excluded_by_reason") or {}, ensure_ascii=False)))
        if r.get("filter_blockers"):
            add("- **过滤阻断**: `%s`" % json.dumps(r["filter_blockers"], ensure_ascii=False))
        add("")
        add("**答案**:")
        add("")
        add(str(a.get("answer") or ""))
        add("")
        if a.get("claims"):
            add("**可核验论断（claims）**:")
            add("")
            for c in a["claims"]:
                tag = " *(auto excerpt)*" if c.get("auto") else ""
                add("- %s `[%s]`%s" % (c.get("text"), ", ".join(c.get("hit_ids") or []), tag))
            add("")
        cov = r.get("coverage") or {}
        if cov.get("required_aspects") or cov.get("missing_aspects"):
            add("- **必须覆盖要点**: 已覆盖 %d；缺失 %d %s" % (
                len(cov.get("required_aspects") or []), len(cov.get("missing_aspects") or []),
                json.dumps([m.get("aspect") for m in cov.get("missing_aspects") or []], ensure_ascii=False)))
        ie = r.get("independent_evidence") or {}
        add("- **独立证据源（作品）**: %d %s" % (ie.get("count", 0), ie.get("distinct_works")))
        if r.get("unsearchable_after_filter"):
            add("- **通过过滤但无可检索文本**: %s" % json.dumps(r["unsearchable_after_filter"], ensure_ascii=False))
        add("")
        hits = a.get("hits") or []
        if hits:
            rows = []
            for h in hits:
                rows.append(["%d" % h["rank"], h["hit_id"], h["path"], "v%s" % (h.get("version") or "—"),
                             h.get("role") or "—", "yes" if h.get("independent") else "no",
                             h.get("page") if h.get("page") is not None else "—",
                             h.get("printed_page") if h.get("printed_page") is not None else "—",
                             (h.get("section") or "")[:50], short_sha(h.get("sha256"))])
            L.extend(md_table(rows, ["#", "hit", "文件", "版本", "角色", "独立", "页", "印刷页", "章节", "sha256"]))
            add("")
            for h in hits:
                add("**%s** `%s` (block `%s`, score %.2f, 独立=%s, work `%s`)" % (
                    h["hit_id"], h["path"], h["block_id"], h["score"], h["independent"], h.get("work_id")))
                add("")
                add("> " + h["quote"].replace("\n", " "))
                add("")
                if h.get("also_in"):
                    add("- 同一段也出现在（同作品副本/版本，不重复计为独立证据）: %s" % ", ".join(
                        "%s(%s)" % (x["doc_id"], x.get("role")) for x in h["also_in"]))
                add("- 回链: page=%s printed_page=%s section=`%s` quote_span=[%s,%s) sha256=`%s`" % (
                    h.get("page"), h.get("printed_page"), h.get("section"), h.get("quote_start"), h.get("quote_end"),
                    h.get("sha256")))
                add("")
        else:
            add("（无命中。按硬过滤与检索范围如实报告；未放宽任何过滤器。）")
            add("")
        rp = r.get("relaxation_preview")
        if rp:
            add("**仅诊断：忽略过滤后的候选（不是答案，不可引用）**")
            add("")
            for c in rp.get("candidates") or []:
                add("- `%s`: %s — 违反: %s" % (c.get("doc_id"), (c.get("quote") or "")[:200].replace("\n", " "),
                                             json.dumps(c.get("violated_filters") or [], ensure_ascii=False)))
            add("")
    add("## 5. 问题与限制（issues / limitations）")
    add("")
    if issues:
        rows = [[i["id"], i["severity"], i["type"], i["target"], i["detail"][:220], i["action"][:140]] for i in issues]
        L.extend(md_table(rows, ["ID", "严重度", "类型", "对象", "详情", "处置"]))
    else:
        add("（无记录到的问题）")
    add("")
    if limitations:
        for lim in limitations:
            add("- %s" % lim)
        add("")
    add("## 6. 操作记录与恢复（operations）")
    add("")
    by_step = {}
    for o in ops:
        k = "%s/%s/%s" % (o.get("step"), o.get("action"), o.get("status"))
        by_step[k] = by_step.get(k, 0) + 1
    add("- 操作条数 %d；按 step/action/status 汇总: `%s`" % (len(ops), json.dumps(by_step, ensure_ascii=False)))
    add("")
    rows = [[o.get("ts"), o.get("step"), o.get("action"), o.get("target"), o.get("status"), (o.get("detail") or "")[:160]]
            for o in ops[-40:]]
    L.extend(md_table(rows, ["time", "step", "action", "target", "status", "detail"]))
    add("")
    add("## 7. 复核方法")
    add("")
    add("1. `python3 scripts/verify_outputs.py --work /app/work` — 逐条复核引文逐字、定位、sha256、过滤器、独立性、claim 引用。")
    add("2. 打开 `library_index.json` 查文件清单/哈希/权限/版本关系；打开 `evidence.json` 按 `block_id` 与 `quote` 回到原文；")
    add("3. 对 `needs_ocr`/`inaccessible` 文件按 `issues.json` 的处置复跑并重索引。")
    add("")
    add("_本报告由 Skill 脚本根据实际输入与抽取结果生成；未预置任何案例答案，未编造未读到的内容。_")
    add("")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    args = ap.parse_args()
    work = Path(args.work)
    outdir = Path(args.output)
    outdir.mkdir(parents=True, exist_ok=True)
    manifest = read_json(work / "input_manifest.json", {}) or {}
    docs_obj = read_json(work / "library" / "documents.json", {}) or {}
    docs = docs_obj.get("documents") or []
    versions = read_json(work / "library" / "versions.json", {}) or {}
    sr = read_json(work / "search_results.json", {}) or {}
    results = sr.get("questions") or []
    plan, plan_present = load_answer_plan(work)
    verification = verify(work, verbose=True)
    case_id = str(manifest.get("case_id") or "unknown-case")
    now = utcnow()
    answers = build_answers(results, plan, plan_present, None)
    answers_by_id = {a["id"]: a for a in answers}

    ops = read_jsonl(work / "operations.jsonl")
    recovery = read_json(work / "recovery_log.json", None)
    if recovery:
        for r in (recovery if isinstance(recovery, list) else [recovery]):
            if isinstance(r, dict):
                ops.append({"ts": r.get("ts") or now, "step": "recovery", "action": r.get("action") or "manual_recovery",
                            "target": r.get("target") or "", "status": r.get("status") or "ok",
                            "detail": r.get("detail") or json.dumps(r, ensure_ascii=False)[:300]})
    issues = build_issues(docs, versions.get("works") or [], versions, results, verification, manifest)

    # limitations
    limitations = []
    dstat = docs_obj.get("summary") or {}
    if dstat.get("needs_ocr"):
        limitations.append("%d PDF(s) have no text layer; they are searchable only after OCR sidecar text is saved and re-indexed." % dstat["needs_ocr"])
    if dstat.get("inaccessible"):
        limitations.append("%d file(s) are unreadable (permission/encryption); they were not searched and cannot support any answer." % dstat["inaccessible"])
    if dstat.get("unsupported"):
        limitations.append("%d file(s) use an unsupported binary format; no text was invented." % dstat["unsupported"])
    limitations.append("Retrieval is lexical (phrase + token BM25 + concept coverage) with agent-supplied concept expansions; "
                       "no embedding model is available. Recall depends on the variants listed in query_plan.json.")
    if not plan_present:
        limitations.append("No answer_plan.json was supplied: answers are evidence-only extracts, not a synthesized answer.")
    if any(a.get("auto_generated") for a in answers):
        limitations.append("Some answers are evidence-only extracts (auto_generated=true) and still need human synthesis.")
    limitations.append("Metadata inferred from filenames is marked in metadata_provenance; missing filter fields exclude documents rather than assuming a match.")

    # evidence.json
    ev = []
    for r in results:
        for h in r.get("hits") or []:
            ev.append(dict(**h, question_id=r["id"], question=r.get("question")))
    evidence_doc = {"case_id": case_id, "generated_at": now, "evidence": ev, "count": len(ev),
                    "independent_sources": sorted({h["work_id"] for h in ev if h.get("independent")})}

    # library_index.json
    lib_index = {
        "case_id": case_id, "generated_at": now,
        "input_dir": manifest.get("input_dir"),
        "summary": dstat,
        "documents": [{
            "doc_id": d["doc_id"], "path": d["path"], "name": d.get("name"), "ext": d.get("ext"), "type": d.get("type"),
            "size": d.get("size"), "sha256": d.get("sha256"), "readable": d.get("readable"), "mode": d.get("mode"),
            "status": d.get("status"), "blocks": d.get("blocks"), "pages": d.get("pages"), "text_chars": d.get("text_chars"),
            "title": d.get("title"), "metadata": d.get("metadata"), "metadata_provenance": d.get("metadata_provenance"),
            "inferred": d.get("inferred"), "extraction_route": d.get("extraction_route"), "errors": d.get("errors"),
            "sidecar": d.get("sidecar"),
        } for d in docs],
        "works": versions.get("works") or [],
        "duplicates": versions.get("duplicates") or [],
        "aliases": versions.get("aliases") or [],
        "version_note_directives": versions.get("note_directives") or [],
        "unresolved_version_notes": versions.get("unresolved_notes") or [],
        "doc_membership": versions.get("doc_membership") or {},
        "permissions": [{"doc_id": d["doc_id"], "path": d["path"], "mode": d.get("mode"),
                         "readable": d.get("readable"),
                         "permission": (d.get("metadata") or {}).get("permission")} for d in docs],
        "stats": versions.get("stats") or {},
    }

    # operations log
    operations_doc = {"case_id": case_id, "generated_at": now, "count": len(ops), "operations": ops}
    run_notes = {
        "skill": SKILL_NAME, "skill_version": SKILL_VERSION, "case_id": case_id,
        "status": None, "generated_at": now, "python": sys.version.split()[0],
        "inputs": {"input_dir": manifest.get("input_dir"), "case_json": manifest.get("case_json"),
                   "task_md": manifest.get("task_md"), "documents": [d["path"] for d in docs]},
        "answer_plan_present": plan_present,
        "verification": verification,
        "limitations": limitations,
        "recovery_log_present": bool(recovery),
    }

    # overall status
    status = "ok"
    if not docs or dstat.get("indexed", 0) == 0:
        status = "failed"
    lit = [a["status"] for a in answers]
    if status != "failed":
        if (any(s in ("partial", "needs_review") for s in lit) or
                any(d.get("status") != "indexed" for d in docs) or
                any(i["severity"] == "high" for i in issues) or
                any(i["type"] in ("metadata_conflict", "alias_unresolved") for i in issues) or
                verification.get("errors")):
            status = "partial"
    if not results and status != "failed":
        status = "partial"
        limitations.append("No question results were produced (no questions found or search not run).")

    summary = {
        "documents": len(docs), "indexed": dstat.get("indexed"), "needs_ocr": dstat.get("needs_ocr"),
        "inaccessible": dstat.get("inaccessible"), "unsupported": dstat.get("unsupported"),
        "works": (versions.get("stats") or {}).get("works"),
        "duplicates": (versions.get("stats") or {}).get("duplicates"),
        "aliases": (versions.get("stats") or {}).get("aliases"),
        "questions": len(answers),
        "answered": sum(1 for a in answers if a["status"] == "answered"),
        "partial": sum(1 for a in answers if a["status"] == "partial"),
        "not_found": sum(1 for a in answers if a["status"] == "not_found"),
        "needs_review": sum(1 for a in answers if a["status"] == "needs_review"),
        "hits": len(ev),
        "issues": len(issues),
        "verification_errors": len(verification.get("errors") or []),
    }

    # report
    report = build_report(case_id, status, docs, versions, results, answers_by_id, issues, ops, manifest,
                          verification, limitations, now)

    artifacts = {
        "answers": {"case_id": case_id, "generated_at": now, "status": status, "questions": answers},
        "evidence": evidence_doc,
        "library_index": lib_index,
        "operations": operations_doc,
        "issues": {"case_id": case_id, "generated_at": now, "count": len(issues), "issues": issues},
        "report": report,
        "run_notes": run_notes,
    }
    # default files
    write_json(outdir / "answers.json", artifacts["answers"])
    write_json(outdir / "evidence.json", artifacts["evidence"])
    write_json(outdir / "library_index.json", artifacts["library_index"])
    write_json(outdir / "operations_log.json", artifacts["operations"])
    write_json(outdir / "issues.json", artifacts["issues"])
    write_json(outdir / "run_notes.json", artifacts["run_notes"])
    (outdir / "search_report.md").write_text(report, encoding="utf-8")

    # contract mapping
    contract = manifest.get("output_contract") or {}
    contract_outputs = {}
    for field, info in contract.items():
        kind = info.get("kind") or "answers"
        fname = info.get("filename") or "answers.json"
        if kind == "result" or fname == "result.json":
            contract_outputs[field] = "result.json"
            continue
        content = artifacts.get(kind, artifacts["answers"])
        if fname.rsplit(".", 1)[-1].lower() == "json":
            write_json(outdir / fname, content)
        else:
            text = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False, indent=2)
            (outdir / fname).write_text(text if text.endswith("\n") else text + "\n", encoding="utf-8")
        contract_outputs[field] = fname
    # ensure result.json is always in outputs even if not in contract
    if "result.json" not in contract_outputs.values():
        pass

    result = {
        "case_id": case_id, "status": status, "generated_at": now,
        "summary": summary,
        "outputs": contract_outputs,
        "answer_status": {a["id"]: a["status"] for a in answers},
        "library_summary": {"documents": len(docs), "works": summary["works"], "duplicates": summary["duplicates"],
                            "aliases": summary["aliases"], "summary": dstat},
        "evidence_summary": {"hits": len(ev), "independent_sources": evidence_doc["independent_sources"]},
        "issue_items": issues,
        "limitations": limitations,
        "sources": {"input_dir": manifest.get("input_dir"), "case_json": manifest.get("case_json"),
                    "task_md": manifest.get("task_md"),
                    "documents": [{"doc_id": d["doc_id"], "path": d["path"], "sha256": d.get("sha256")} for d in docs]},
        "run": {"skill": SKILL_NAME, "skill_version": SKILL_VERSION, "work_dir": str(work),
                "generated_at": now, "python": sys.version.split()[0]},
    }
    for field, fname in contract_outputs.items():
        result[field] = fname
    write_json(outdir / "result.json", result)

    append_op(work, "compose", "assemble_outputs", str(outdir), "ok",
              "status=%s answers=%d hits=%d issues=%d contract=%d" % (status, len(answers), len(ev), len(issues), len(contract_outputs)))

    # gate
    gate_errors = []
    for e in verification.get("errors") or []:
        gate_errors.append("verification: %s %s" % (e.get("code"), e.get("message")))
    for field, fname in contract_outputs.items():
        p = outdir / fname
        if not p.exists() or p.stat().st_size == 0:
            gate_errors.append("contract output missing/empty: %s -> %s" % (field, fname))
    for req in ("result.json", "answers.json", "search_report.md", "library_index.json", "evidence.json", "issues.json"):
        p = outdir / req
        if not p.exists() or p.stat().st_size == 0:
            gate_errors.append("required deliverable missing/empty: %s" % req)
    rp = outdir / "result.json"
    if rp.exists():
        rj = read_json(rp, {}) or {}
        if not rj.get("case_id"):
            gate_errors.append("result.json missing case_id")
        for field in contract_outputs:
            if field not in rj:
                gate_errors.append("result.json missing contract field %s" % field)
    print("STATUS:", status)
    print("ANSWERS:", summary["answered"], "answered /", summary["partial"], "partial /", summary["not_found"], "not_found /", summary["needs_review"], "needs_review")
    print("CONTRACT:", contract_outputs or "(none)")
    print("FILES:", sorted(p.name for p in outdir.iterdir() if p.is_file()))
    for e in gate_errors:
        print("GATE_ERROR:", e)
    print("RESULT: PASS" if not gate_errors else "RESULT: FAIL")
    return 0 if not gate_errors else 1


if __name__ == "__main__":
    sys.exit(main())
