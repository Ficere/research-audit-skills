#!/usr/bin/env python3
"""Assemble final deliverables under /app/output (text only) + contract-mapped result.json.

Usage: python3 assemble_outputs.py --input /input --work /app/work --output /app/output

Generated: translation.md (editable target-language manuscript, paragraph-grouped with segment
comment markers), bilingual.md (source/translation side by side per segment),
preserved_facts.json, evidence_map.json, change_log.json, report.md, run_notes.json,
result.json + one file per output_contract field. Never emits binary files. Exit 0 only when
validation.json has no errors.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from skillkit import discover_input, map_contract, norm_ws, now_iso, read_json, slug, write_json  # noqa: E402

CONTRACT_RULES = [
    ("preserved", "preserved_facts.json"), ("preserve", "preserved_facts.json"), ("fact", "preserved_facts.json"),
    ("number", "preserved_facts.json"), ("terminolog", "preserved_facts.json"), ("glossary", "preserved_facts.json"),
    ("term", "preserved_facts.json"),
    ("evidence", "evidence_map.json"), ("source", "evidence_map.json"), ("map", "evidence_map.json"),
    ("citation", "evidence_map.json"),
    ("change", "change_log.json"), ("log", "change_log.json"), ("modif", "change_log.json"),
    ("revision", "change_log.json"), ("track", "change_log.json"), ("diff", "change_log.json"),
    ("bilingual", "bilingual.md"), ("align", "bilingual.md"), ("对照", "bilingual.md"), ("parall", "bilingual.md"),
    ("deliverable", "translation.md"), ("translation", "translation.md"), ("transl", "translation.md"),
    ("manuscript", "translation.md"), ("draft", "translation.md"), ("target", "translation.md"), ("译文", "translation.md"),
    ("report", "report.md"), ("summary", "report.md"), ("review", "report.md"), ("qa", "report.md"),
    ("check", "report.md"),
    ("result", "result.json"), ("case_id", "result.json"),
]


def esc(x):
    return str(x if x is not None else "").replace("|", "\\|").replace("\n", " ")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    args = ap.parse_args()
    work, outdir = Path(args.work), Path(args.output)
    outdir.mkdir(parents=True, exist_ok=True)
    manifest = discover_input(args.input)
    case_id = manifest["case_id"]
    contract = manifest["output_contract"]
    ts = now_iso()

    src_doc = read_json(work / "source_segments.json", default={}) or {}
    bilingual = read_json(work / "bilingual.json", default={}) or {}
    checks = read_json(work / "translation_checks.json", default={}) or {}
    validation = read_json(work / "validation.json", default={"ok": False, "errors": ["validation.json missing"]})
    claims_doc = read_json(work / "claims.json", default={}) or {}
    change_log = read_json(work / "change_log.json", default={}) or {}
    overview = read_json(work / "overview.json", default={}) or {}

    segments = src_doc.get("segments", [])
    target_lang = (bilingual.get("target_language") or src_doc.get("target_language_hint") or "zh").lower()[:2]
    source_lang = src_doc.get("language", "")
    translations = {}
    notes_by_seg = {}
    for s in bilingual.get("segments", []) or []:
        if isinstance(s, dict) and s.get("segment_id"):
            translations[s["segment_id"]] = s.get("translation") or ""
            if s.get("notes"):
                notes_by_seg[s["segment_id"]] = s["notes"]
    omissions = {o["segment_id"]: o.get("reason", "") for o in (bilingual.get("omissions") or []) if isinstance(o, dict)}
    flags = checks.get("flags", [])
    unack = checks.get("unacknowledged_flags", [])
    acked = checks.get("acknowledged_flags", [])
    claims = claims_doc.get("claims", []) if isinstance(claims_doc, dict) else (claims_doc if isinstance(claims_doc, list) else [])
    term_usage = checks.get("term_usage", [])
    glossary_conflicts = checks.get("glossary_conflicts", [])
    warnings = checks.get("warnings", []) + validation.get("warnings", [])

    # ---- status ----
    if not segments:
        status, reason = "failed", "no source segments extracted"
    elif overview.get("status") in ("partial", "insufficient_evidence"):
        status, reason = overview["status"], "declared in overview.json"
    elif validation.get("ok") and checks.get("counts", {}).get("omitted", 0) == 0 and not change_log.get("unresolved"):
        status, reason = "ok", "all source segments translated; checks passed (flags acknowledged with human confirmations if any)"
    else:
        status, reason = "partial", "validation errors, omissions, or unresolved items"
    if overview.get("status") == "ok" and status != "ok":
        status, reason = "partial", "overview status ok downgraded: " + reason

    # ---- deliverable: translation.md ----
    def tr(sid):
        return translations.get(sid) or ""

    lines = []
    lines.append(f"<!-- translation deliverable | case_id: {case_id} | source: {source_lang} -> target: {target_lang} | "
                 f"generated: {ts} | segment markers are HTML comments for traceability (see bilingual.md) -->")
    lines.append("")
    current_para = None
    para_buf = []

    def flush_para():
        nonlocal current_para, para_buf
        if current_para is not None and para_buf:
            ids = " ".join(x[0] for x in para_buf)
            joiner = "" if target_lang == "zh" else " "
            text = joiner.join(x[1] for x in para_buf)
            lines.append(f"<!-- {ids} -->")
            lines.append(text)
            lines.append("")
        current_para, para_buf = None, []

    for s in segments:
        sid = s["segment_id"]
        kind = s.get("kind", "paragraph")
        text = tr(sid)
        if not text:
            flush_para()
            if sid in omissions:
                lines.append(f"<!-- OMITTED {sid}: {omissions[sid]} -->")
                lines.append("")
            else:
                lines.append(f"<!-- MISSING {sid} -->")
                lines.append("")
            continue
        if kind == "title":
            flush_para()
            lines.append(f"<!-- {sid} -->")
            lines.append("# " + text.strip())
            lines.append("")
        elif kind == "heading":
            flush_para()
            lines.append(f"<!-- {sid} -->")
            lines.append("## " + text.strip().lstrip("#").strip())
            lines.append("")
        elif kind in ("reference", "formula", "table"):
            flush_para()
            lines.append(f"<!-- {sid} -->")
            lines.append(text.strip())
            lines.append("")
        else:
            pid = s.get("para_id")
            if current_para is not None and pid != current_para:
                flush_para()
            current_para = pid
            para_buf.append((sid, text.strip()))
    flush_para()
    (outdir / "translation.md").write_text("\n".join(lines), encoding="utf-8")

    # ---- bilingual.md ----
    B = ["# 双语对照稿（Bilingual aligned manuscript）", ""]
    B.append(f"- case_id: `{case_id}` | source: `{source_lang}` → target: `{target_lang}` | status: `{status}`")
    B.append("- 每段以 segment id 对齐；`原文` 来自 source_segments.json（逐字），`译文` 来自 bilingual.json。")
    B.append("")
    cur_section = None
    for s in segments:
        sid = s["segment_id"]
        kind = s.get("kind", "paragraph")
        if s.get("section") != cur_section:
            cur_section = s.get("section")
            if cur_section:
                B.append(f"## {cur_section}")
                B.append("")
        B.append(f"### {sid} [{kind}]")
        B.append("")
        B.append(f"**原文**：{s['text']}")
        B.append("")
        if sid in translations and translations[sid].strip():
            B.append(f"**译文**：{translations[sid].strip()}")
        elif sid in omissions:
            B.append(f"**译文**：（略）{omissions[sid]}")
        else:
            B.append("**译文**：（缺失）")
        if sid in notes_by_seg:
            B.append("")
            B.append(f"**说明**：{notes_by_seg[sid]}")
        seg_flags = [f for f in flags if f["segment_id"] == sid]
        if seg_flags:
            B.append("")
            for f in seg_flags:
                mark = "已确认" if any(x["id"] == f["id"] for x in acked) else "未确认"
                B.append(f"- ⚑ {f['id']} {f['type']}（{mark}）：{f['detail']}")
        B.append("")
    (outdir / "bilingual.md").write_text("\n".join(B), encoding="utf-8")

    # ---- preserved_facts.json ----
    facts = {
        "case_id": case_id, "generated_at": ts, "status": status,
        "note": "deterministic per-segment preservation records: every source number/unit/citation/term is compared "
                "with its translation; unmatched items are flags (see translation_checks.json)",
        "numbers": {"matched_per_segment": [{
            "segment_id": p["segment_id"], "source": p.get("source_numbers", []), "target": p.get("target_numbers", [])
        } for p in checks.get("per_segment", [])]},
        "units": {"per_segment": [{
            "segment_id": p["segment_id"], "source": p.get("source_units", []), "target": p.get("target_units", [])
        } for p in checks.get("per_segment", [])]},
        "citations": {"flags": [f for f in flags if f["type"].startswith("citation")]},
        "terms": term_usage,
        "flags": {"total": checks.get("counts", {}).get("flags_total", 0),
                  "unacknowledged": unack, "acknowledged": acked},
        "claims": claims,
    }
    write_json(outdir / "preserved_facts.json", facts)

    # ---- evidence_map.json ----
    em = {
        "case_id": case_id, "generated_at": ts, "status": status,
        "note": "key claims mapped to source segments + verbatim quotes; glossary terms mapped to source segments; "
                "acknowledged flags and omissions are listed for human review",
        "claims": [{
            "id": c.get("id"), "claim": c.get("claim"), "segment_id": c.get("segment_id"),
            "source_anchor": (next((s.get("source_ref") for s in segments if s["segment_id"] == c.get("segment_id")), None)),
            "source_quote": c.get("source_quote"), "translation_quote": c.get("translation_quote"),
            "translation_segment_id": c.get("segment_id"), "case_id": case_id,
        } for c in claims if isinstance(c, dict)],
        "glossary": [{
            "source_term": g.get("source_term"), "target_term": g.get("target_term"),
            "segments": next((t.get("segments", []) for t in term_usage if t["source_term"] == g.get("source_term")), []),
            "source_refs": [s.get("source_ref") for s in segments if g.get("source_term", "\u0000") in s.get("text", "")][:8],
            "locked": g.get("locked", False),
        } for g in checks.get("glossary_effective", [])],
        "acknowledged_flags": acked,
        "omissions": [{"segment_id": k, "reason": v, "source_ref": next((s.get("source_ref") for s in segments if s["segment_id"] == k), None)}
                      for k, v in omissions.items()],
    }
    write_json(outdir / "evidence_map.json", em)

    # ---- change_log.json ----
    log_out = {
        "case_id": case_id, "generated_at": ts, "status": status,
        "modifications": change_log.get("modifications", []),
        "term_decisions": change_log.get("term_decisions", []),
        "acknowledged_flags": change_log.get("acknowledged_flags", []),
        "human_confirmations": change_log.get("human_confirmations", []),
        "unresolved": change_log.get("unresolved", []),
        "omitted_segments": [{"segment_id": k, "reason": v} for k, v in omissions.items()],
        "flags_summary": {"total": checks.get("counts", {}).get("flags_total", 0),
                          "unacknowledged": len(unack), "acknowledged": len(acked),
                          "by_type": checks.get("counts", {}).get("by_type", {})},
        "glossary_terms": len(checks.get("glossary_effective", [])),
        "auto_resolved_flags": acked,
        "note": "modifications/term_decisions/human_confirmations/unresolved are authored by the agent; "
                "acknowledged flags must match translation_checks.json entries; omissions come from bilingual.json",
    }
    write_json(outdir / "change_log.json", log_out)

    # ---- report.md ----
    c = checks.get("counts", {})
    R = ["# 学术翻译与双语写作报告", ""]
    R.append(f"- **case_id**: `{case_id}`")
    R.append(f"- **status**: `{status}` — {reason}")
    R.append(f"- **language**: {source_lang} → {target_lang}")
    R.append(f"- **segments**: source {c.get('segments_source')} | translated {c.get('translated')} | omitted {c.get('omitted')}")
    R.append(f"- **flags**: total {c.get('flags_total')} | unacknowledged {c.get('flags_unacknowledged')} | "
             f"acknowledged {c.get('flags_acknowledged')} | by_type {c.get('by_type')}")
    R.append(f"- **glossary terms**: {len(checks.get('glossary_effective', []))} | **claims**: {len(claims)}")
    R.append("")
    if overview.get("summary"):
        R.append("## 摘要")
        R.append("")
        R.append(str(overview["summary"]))
        R.append("")
    R.append("## 术语表（锁定译法）")
    R.append("")
    R.append("| source term | target term | locked | source segments | missing | exceptions |")
    R.append("|---|---|---|---|---|---|")
    for te in term_usage:
        R.append(f"| {esc(te['source_term'])} | {esc(te['target_term'])} | {'yes' if te.get('locked') else 'no'} | "
                 f"{len(te.get('segments', []))} | {len(te.get('missing_segments', []))} | {len(te.get('exceptions', []))} |")
    R.append("")
    R.append("## 数字、单位、引用与语义边界核验")
    R.append("")
    R.append("| 检查 | 说明 | 未确认标记 |")
    R.append("|---|---|---|")
    by_type = c.get("by_type", {})
    R.append(f"| 数字 | 每段源文数值与译文数值一一比对（科学计数、千分位、万/亿、million/billion） | {by_type.get('number_missing', 0) + by_type.get('number_added', 0)} |")
    R.append(f"| 单位 | 规范单位（mg/L、%、°C、min、USD 等及中文对应）保留 | {by_type.get('unit_missing', 0) + by_type.get('unit_added', 0)} |")
    R.append(f"| 引用 | 数字引用 [n]/[a–b] 与作者—年份（含“等”）保留 | {by_type.get('citation_missing', 0) + by_type.get('citation_added', 0)} |")
    R.append(f"| 术语 | 锁定源术语出现时目标术语必须出现 | {by_type.get('term_missing', 0)} |")
    R.append(f"| 模糊限制语/否定 | 源文 hedge / 否定在译文中的保留与不增译 | {sum(v for k, v in by_type.items() if k.startswith('hedge') or k.startswith('negation'))} |")
    R.append("")
    if flags:
        R.append("### 标记明细")
        R.append("")
        for f in flags:
            mark = "已确认" if any(x["id"] == f["id"] for x in acked) else "未确认"
            R.append(f"- {f['id']} [{f['segment_id']}] `{f['type']}`（{mark}）：{f['detail']}")
        R.append("")
    else:
        R.append("_未产生任何核验标记。_")
        R.append("")
    R.append("## 关键论断与来源映射")
    R.append("")
    for cl in claims:
        if isinstance(cl, dict):
            R.append(f"- **{cl.get('id')}**（{cl.get('segment_id')}）：{cl.get('claim')} \n  - 原文：“{cl.get('source_quote')}”"
                     + (f"\n  - 译文：“{cl.get('translation_quote')}”" if cl.get("translation_quote") else ""))
    if not claims:
        R.append("_无 claims。_")
    R.append("")
    R.append("## 修改记录、人工确认与未解决项")
    R.append("")
    for m in change_log.get("modifications", []) or []:
        if isinstance(m, dict):
            R.append(f"- 修改（{m.get('segment_id', '-')}）：{m.get('description') or m.get('change')} — 原因：{m.get('reason')}")
    for td in change_log.get("term_decisions", []) or []:
        if isinstance(td, dict):
            R.append(f"- 术语决策：{td.get('source_term') or td.get('term')} — {td.get('decision') or td.get('reason')}")
    for hc in change_log.get("human_confirmations", []) or []:
        R.append(f"- 人工确认项：{hc.get('item') if isinstance(hc, dict) else hc}")
    for u in change_log.get("unresolved", []) or []:
        R.append(f"- 未解决项：{u.get('item') if isinstance(u, dict) else u}" + (f" — {u.get('reason')}" if isinstance(u, dict) else ""))
    for o in em["omissions"]:
        R.append(f"- 略译：{o['segment_id']} — {o['reason']}")
    if not (change_log.get("modifications") or change_log.get("term_decisions") or change_log.get("human_confirmations")
            or change_log.get("unresolved") or em["omissions"]):
        R.append("_无修改记录、人工确认项或未解决项。_")
    R.append("")
    R.append("## 缺口与限制")
    R.append("")
    for lim in overview.get("limitations") or []:
        R.append(f"- {lim}")
    for wn in warnings:
        R.append(f"- 警告：{wn}")
    for cf in glossary_conflicts:
        R.append(f"- 术语冲突：{cf}")
    if not (overview.get("limitations") or warnings or glossary_conflicts):
        R.append("_无额外限制。_")
    R.append("")
    R.append("## 来源与复用")
    R.append("")
    for d in src_doc.get("source_files", []):
        R.append(f"- `{d['rel']}` ({d['kind']}, {d['status']}, {d['method']}, {d['chars']} chars)")
    R.append("- 逐段对齐：`bilingual.md`；可编辑译文：`translation.md`；核验数据：`preserved_facts.json`；")
    R.append("  论断来源：`evidence_map.json`；修改/确认记录：`change_log.json`；重跑：`validate_outputs.py` → `assemble_outputs.py`。")
    R.append("")
    (outdir / "report.md").write_text("\n".join(R), encoding="utf-8")

    # ---- run notes ----
    write_json(outdir / "run_notes.json", {
        "case_id": case_id, "generated_at": ts, "status": status, "status_reason": reason,
        "validation_ok": bool(validation.get("ok")), "validation_errors": validation.get("errors", []),
        "validation_warnings": validation.get("warnings", []),
        "counts": validation.get("counts", {}),
        "files": ["translation.md", "bilingual.md", "preserved_facts.json", "evidence_map.json", "change_log.json",
                  "report.md", "run_notes.json", "result.json"],
        "run": {"budget": "64 model requests / 900 s / 16384 tokens per response",
                "transport": "official DeepSeek Harness; skill installed at /skills/weekly-skill"},
    })

    # ---- contract mapping ----
    cmap = map_contract(contract, CONTRACT_RULES, {})
    available = {"translation.md", "bilingual.md", "preserved_facts.json", "evidence_map.json", "change_log.json",
                 "report.md", "run_notes.json", "result.json"}
    for field, fname in list(cmap.items()):
        if fname not in available:
            content = "\n".join([
                f"# {field}", "",
                f"- case_id: `{case_id}`", f"- status: `{status}` — {reason}", f"- language: {source_lang} → {target_lang}",
                f"- segments: {c.get('segments_source')} source, {c.get('translated')} translated, {c.get('omitted')} omitted",
                f"- flags: {c.get('flags_total')} total, {c.get('flags_unacknowledged')} unacknowledged", "",
                "Substantive deliverables:",
                "- translation.md — editable target-language manuscript",
                "- bilingual.md — sentence-level bilingual alignment with segment ids",
                "- preserved_facts.json — numbers/units/citations/terms preservation records",
                "- evidence_map.json — key claims mapped to source segments and verbatim quotes",
                "- change_log.json — modifications, term decisions, acknowledged flags, human confirmations, unresolved",
                ""])
            (outdir / fname).write_text(content, encoding="utf-8")
            available.add(fname)

    result = {
        "case_id": case_id, "status": status, "status_reason": reason, "generated_at": ts,
        "summary": overview.get("summary") or (
            f"{source_lang}->{target_lang} translation: {c.get('translated')}/{c.get('segments_source')} segments translated; "
            f"{len(checks.get('glossary_effective', []))} locked terms; {c.get('flags_total', 0)} flags "
            f"({c.get('flags_unacknowledged', 0)} unacknowledged)"),
        "output_contract": {k: cmap[k] for k in cmap},
        "outputs": {k: cmap[k] for k in cmap},
        "files": sorted(available),
        "source_language": source_lang, "target_language": target_lang,
        "counts": {"segments_source": c.get("segments_source", 0), "translated": c.get("translated", 0),
                   "omitted": c.get("omitted", 0), "flags_total": c.get("flags_total", 0),
                   "flags_unacknowledged": c.get("flags_unacknowledged", 0),
                   "flags_acknowledged": c.get("flags_acknowledged", 0),
                   "glossary_terms": len(checks.get("glossary_effective", [])), "claims": len(claims)},
        "flags": {"by_type": c.get("by_type", {}), "unacknowledged": unack, "acknowledged": acked},
        "glossary": checks.get("glossary_effective", []),
        "claims": claims,
        "human_confirmations": change_log.get("human_confirmations", []),
        "unresolved": change_log.get("unresolved", []),
        "limitations": overview.get("limitations", []),
        "sources": [d.get("rel") for d in src_doc.get("source_files", [])],
        "validation": {"ok": bool(validation.get("ok")), "errors": validation.get("errors", []),
                       "warnings": validation.get("warnings", [])},
        "run_notes": "run_notes.json",
    }
    for field, fname in cmap.items():
        fl = field.lower()
        if fl == "case_id":
            result["case_id"] = case_id
            result[field] = case_id
        elif fl in ("status", "summary", "generated_at"):
            result.setdefault(field, result.get(fl, ""))
        else:
            result[field] = fname
    write_json(outdir / "result.json", result)

    # ---- gate ----
    gate_errors = []
    if not validation.get("ok"):
        gate_errors.extend(validation.get("errors", []) or ["validation did not pass"])
    for field, fname in cmap.items():
        p = outdir / fname
        if not p.exists() or p.stat().st_size == 0:
            gate_errors.append(f"contract output missing/empty: {field} -> {fname}")
    bad_ext = [p.name for p in outdir.iterdir() if p.is_file() and p.suffix.lower() in
               (".png", ".jpg", ".jpeg", ".pdf", ".docx", ".xlsx", ".pptx", ".gif", ".zip", ".pyc")]
    if bad_ext:
        gate_errors.append("binary files in outputs: " + ", ".join(bad_ext))
    print(f"STATUS: {status} ({reason})")
    print("FILES:", ", ".join(sorted(p.name for p in outdir.iterdir() if p.is_file())))
    print(f"CONTRACT: {cmap or '(none; defaults written)'}")
    if gate_errors:
        for e in gate_errors[:20]:
            print("GATE_ERROR:", e)
        print(f"RESULT: FAIL ({len(gate_errors)} gate errors)")
        return 1
    print("RESULT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
