#!/usr/bin/env python3
"""Assemble the final deliverables from the validated plan + built deck.

Usage: python3 assemble_outputs.py --input /input --work /app/work --output /app/output

Reads plan.json, plan_validation.json, build_report.json, render_report.json,
sources/blocks and writes to --output:
  deck.pptx (+ preview/ PNG/PDF)      editable presentation
  evidence_map.json                   page -> claim -> source locator -> verbatim quote
  render_record.json                  render route, previews, deck sha256, template/version
  change_log.json                     every adaptation decision + reason
  speaker_notes.md / qa_prep.md       spoken script + Q&A bank
  deck_outline.md                     one-page text outline
  uncertainties.json                  limitations, source gaps, unverified items
  result.json                         case_id + every original output_contract field + status
Exit 1 if the plan is invalid or the deck is missing (never ship an unvalidated deck).
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from skilllib import now_iso, read_json, sha256_file, truncate, write_json  # noqa: E402

SKILL = {"name": "evidence-based-presentation-organizer", "version": "1.0.0"}


def rel(p, base):
    try:
        return str(Path(p).resolve().relative_to(Path(base).resolve()))
    except Exception:
        return str(p)


def build_evidence_map(plan, sources):
    src_name = {s["source_id"]: s["name"] for s in sources}
    out = []
    for s in plan.get("slides") or []:
        ev = []
        for e in s.get("evidence") or []:
            ev.append({
                "source_id": e.get("source_id"),
                "source_file": src_name.get(e.get("source_id"), ""),
                "block": e.get("block"),
                "locator": e.get("locator") or e.get("block"),
                "quote": e.get("quote"),
                "supports": e.get("supports"),
                "note": e.get("note") or "",
            })
        out.append({
            "slide_id": s.get("id"),
            "title": s.get("title"),
            "claim": s.get("claim"),
            "strength": s.get("strength"),
            "evidence": ev,
            "visual": s.get("visual") or {"kind": "none"},
            "time_sec": s.get("time_sec"),
        })
    return {"schema": "page-evidence-map/v1", "narrative": plan.get("narrative") or {},
            "slides": out,
            "coverage": {"slides": len(out), "slides_with_evidence": sum(1 for x in out if x["evidence"]),
                         "evidence_items": sum(len(x["evidence"]) for x in out)}}


def write_speaker_notes(plan, path, aud):
    lines = [f"# 讲稿与备注 — {plan.get('title','')}", ""]
    lines.append(f"- 听众：{aud.get('who','')}")
    lines.append(f"- 目标：{(plan.get('goal') or {}).get('objective','')}")
    lines.append(f"- 时长：{(plan.get('constraints') or {}).get('duration_min','')} 分钟；"
                 f"页数：{len(plan.get('slides') or [])}")
    lines.append("")
    for s in plan.get("slides") or []:
        lines.append(f"## {s.get('id')} · {s.get('title','')}  ({s.get('time_sec','?')}s)")
        if s.get("claim"):
            lines.append(f"**页面主张**：{s['claim']}")
        if s.get("bullets"):
            lines.append("**页面要点**：" + "；".join(s["bullets"]))
        lines.append("")
        lines.append("**讲解**：")
        lines.append("")
        lines.append(str(s.get("notes") or "").strip())
        lines.append("")
        if s.get("evidence"):
            lines.append("**证据**：")
            for e in s["evidence"]:
                lines.append(f"- {e.get('source_id')} {e.get('locator') or e.get('block')} "
                             f"[{e.get('supports','')}]：\"{truncate(e.get('quote',''), 300)}\"")
            lines.append("")
        if s.get("qa"):
            lines.append("**本页问答准备**：")
            for q in s["qa"]:
                lines.append(f"- Q: {q.get('question','')} → A: {q.get('answer','')}"
                             + (f"（备页 {q.get('backup')}）" if q.get("backup") else ""))
            lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def write_qa_prep(plan, path):
    lines = ["# 问答准备（建议答案 + 证据定位）", ""]
    items = []
    for s in plan.get("slides") or []:
        for q in s.get("qa") or []:
            q2 = dict(q)
            q2["slide"] = s.get("id")
            items.append(q2)
    for q in plan.get("qa_prep") or []:
        q2 = dict(q)
        q2["slide"] = q.get("refer_to") or q.get("slide") or "backup"
        items.append(q2)
    if not items:
        lines.append("（未准备问答项；至少应准备 3 条针对机制、数据、对照与局限的追问）")
    for i, q in enumerate(items, 1):
        lines.append(f"## Q{i}. {q.get('question','')}")
        lines.append("")
        lines.append(f"- 适用页面：{q.get('slide')}" + (f"；备页：{q.get('backup')}" if q.get("backup") else ""))
        lines.append(f"- 建议回答：{q.get('answer','')}")
        for e in q.get("evidence") or []:
            lines.append(f"- 证据：{e.get('source_id','')} {e.get('locator') or e.get('block','')}：\"{truncate(e.get('quote',''), 260)}\"")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def write_outline(plan, path):
    lines = [f"# {plan.get('title','')} — 页级大纲", ""]
    lines.append(f"故事线：{' → '.join((plan.get('narrative') or {}).get('arc') or [])}")
    lines.append(f"主线页：{' → '.join((plan.get('narrative') or {}).get('mainline') or [])}")
    lines.append("")
    for s in plan.get("slides") or []:
        lines.append(f"## {s.get('id')} [{s.get('kind','')}] {s.get('title','')} ({s.get('time_sec','?')}s)")
        if s.get("claim"):
            lines.append(f"- 主张：{s['claim']}")
        for b in s.get("bullets") or []:
            lines.append(f"  - {b}")
        if s.get("evidence"):
            for e in s["evidence"]:
                lines.append(f"- 证据：{e.get('source_id')} {e.get('locator') or e.get('block')} [{e.get('supports')}] "
                             f"“{truncate(e.get('quote',''), 160)}”")
        vis = s.get("visual") or {}
        if str(vis.get("kind") or "none") not in ("none", ""):
            lines.append(f"- 图表：{vis.get('ref','')} {vis.get('caption','')} {vis.get('note','')}".strip())
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    args = ap.parse_args()
    inp, work, out = Path(args.input), Path(args.work), Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    manifest = read_json(work / "input_manifest.json", {}) or {}
    plan = read_json(work / "plan.json", {}) or {}
    pv = read_json(work / "plan_validation.json", {}) or {}
    build = read_json(work / "build_report.json", {}) or {}
    render = read_json(work / "render_report.json", {}) or {}
    sources = read_json(work / "sources.json", []) or []
    env = read_json(work / "env_report.json", {}) or {}
    spec_t = read_json(work / "template_spec.json", {}) or {}

    errors = []
    if not plan:
        errors.append("plan.json missing")
    if not pv.get("ok"):
        errors.append("plan_validation.json is not PASS: run check_plan.py and fix the reported errors first")
    deck_work = work / "deck.pptx"
    if not deck_work.exists():
        errors.append("work/deck.pptx missing: run build_deck.py first")
    if errors:
        print("RESULT: FAIL (assemble refused)")
        for e in errors:
            print("  -", e)
        # still write an honest partial result to the output directory
        write_json(out / "result.json", {
            "case_id": manifest.get("case_id", plan.get("case_id", "")),
            "status": "failed", "summary": "assembly refused: " + "; ".join(errors),
            "errors": errors, "generated_at": now_iso(), "skill": SKILL,
        })
        return 1

    constraints = plan.get("constraints") or {}
    deck_name = str(constraints.get("deliverable_name") or "deck.pptx")
    if not deck_name.lower().endswith(".pptx"):
        deck_name = "deck.pptx"
    out_deck = out / deck_name
    shutil.copy2(deck_work, out_deck)

    # previews
    prev_out = out / "preview"
    if prev_out.exists():
        shutil.rmtree(prev_out)
    prev_out.mkdir(parents=True, exist_ok=True)
    images_out = []
    for img in render.get("images") or []:
        f = Path(img.get("file", ""))
        if f.exists():
            dst = prev_out / f.name
            shutil.copy2(f, dst)
            images_out.append({"slide": img.get("slide"), "file": rel(dst, out)})
    pdf_out = None
    if render.get("pdf") and Path(render["pdf"]).exists():
        pdf_out = prev_out / Path(render["pdf"]).name
        shutil.copy2(render["pdf"], pdf_out)
        pdf_out = rel(pdf_out, out)

    # evidence map / notes / qa / outline
    em = build_evidence_map(plan, sources)
    write_json(out / "evidence_map.json", em)
    write_speaker_notes(plan, out / "speaker_notes.md", plan.get("audience") or {})
    write_qa_prep(plan, out / "qa_prep.md")
    write_outline(plan, out / "deck_outline.md")

    # change log: plan decisions + build transformations + render route
    changes = []
    for c in plan.get("change_log") or []:
        if isinstance(c, dict):
            changes.append({"source": "plan", **c})
        else:
            changes.append({"source": "plan", "action": str(c)})
    if build:
        changes.append({"source": "build", "action": f"built deck from {build.get('base_deck')} base with template "
                        f"{Path(build.get('template') or '').name or '-'}", "reason": "organizer template/layout constraints"})
        for s in build.get("slides") or []:
            if s.get("reused_source_slide"):
                changes.append({"source": "build", "action": f"reused starting slide {s['reused_source_slide']} as {s['id']}",
                                "reason": "kept the starting deck design/figures and replaced text",
                                "replaced_text_shapes": s.get("replaced_old_text_shapes", 0)})
            if s.get("layout"):
                changes.append({"source": "build", "slide": s["id"], "action": f"layout={s['layout']}"})
    changes.append({"source": "render", "action": f"render route={render.get('route')}", "reason": "inspection previews",
                    "images": len(images_out), "pdf": pdf_out})
    write_json(out / "change_log.json", {"schema": "change-log/v1", "generated_at": now_iso(),
                                         "entries": changes})

    render_record = {
        "schema": "render-record/v1",
        "deck": deck_name, "deck_sha256": sha256_file(out_deck),
        "render": {"route": render.get("route"), "ok": render.get("ok"),
                   "pdf": pdf_out, "images": images_out, "font_file": render.get("font_file"),
                   "overflow_warnings": render.get("overflow_warnings") or [],
                   "warnings": render.get("warnings") or [], "errors": render.get("errors") or [],
                   "note": render.get("note")},
        "template": {"file": Path(spec_t.get("file") or "").name if spec_t else None,
                     "sha256": spec_t.get("sha256"), "slide_size": spec_t.get("slide_size"),
                     "layouts": [l.get("name") for l in spec_t.get("layouts", [])],
                     "theme_fonts": (spec_t.get("theme") or {}).get("fonts_major")},
        "version": {"skill": SKILL, "built_at": build.get("built_at"), "plan_checksum_ok": pv.get("ok"),
                    "slides": build.get("slide_count"), "base_deck": build.get("base_deck"),
                    "python": env.get("python"), "python_pptx": env.get("python_modules", {}).get("pptx")},
        "generated_at": now_iso(),
    }
    write_json(out / "render_record.json", render_record)

    uncertainties = {
        "schema": "uncertainties/v1",
        "limitations": plan.get("limitations") or [],
        "uncertainties": plan.get("uncertainties") or [],
        "source_gaps": plan.get("source_gaps") or [],
        "source_parse_issues": [{"source_id": s["source_id"], "file": s["name"], "status": s.get("parse_status"),
                                 "warnings": s.get("warnings")} for s in sources
                                if s.get("parse_status") in ("failed", "low_quality")],
        "render_limitations": ([render.get("note")] if render.get("note") else []) +
                              [w for w in (render.get("warnings") or [])],
        "build_warnings": build.get("warnings") or [],
    }
    write_json(out / "uncertainties.json", uncertainties)

    # status
    partial_reasons = []
    if not render.get("ok"):
        partial_reasons.append(f"render route {render.get('route')} did not produce inspectable images")
    if build.get("warnings"):
        partial_reasons.append(f"{len(build['warnings'])} build warnings")
    if uncertainties["source_parse_issues"]:
        partial_reasons.append("some sources parsed with low quality / failed")
    status = "ok" if not partial_reasons else "partial"
    if not render.get("ok"):
        status = "partial"

    # contract mapping
    contract = manifest.get("output_contract") or {}
    artifact_map = {
        "deck": deck_name, "evidence_map": "evidence_map.json", "render_record": "render_record.json",
        "change_log": "change_log.json", "speaker_notes": "speaker_notes.md", "qa_prep": "qa_prep.md",
        "status": status, "summary": None, "uncertainties": "uncertainties.json",
    }
    summary = (f"{len(plan.get('slides') or [])} slides, {em['coverage']['evidence_items']} evidence links, "
               f"{em['coverage']['slides_with_evidence']} evidenced slides, {pv.get('stats', {}).get('qa_items', 0)} Q&A, "
               f"{constraints.get('duration_min','?')} min, template layouts used: "
               f"{len(set((s.get('layout') or '') for s in build.get('slides') or []))}, render={render.get('route')}, "
               f"status={status}.")
    result = {
        "case_id": manifest.get("case_id") or plan.get("case_id"),
        "status": status,
        "summary": summary,
        "title": plan.get("title"),
        "goal": plan.get("goal"),
        "audience": plan.get("audience"),
        "slide_count": len(plan.get("slides") or []),
        "duration_min": constraints.get("duration_min"),
        "deliverable": deck_name,
        "evidence_map": "evidence_map.json",
        "render_record": "render_record.json",
        "change_log": "change_log.json",
        "speaker_notes": "speaker_notes.md",
        "qa_prep": "qa_prep.md",
        "deck_outline": "deck_outline.md",
        "uncertainties_file": "uncertainties.json",
        "artifacts": {"deck": deck_name, "preview_images": images_out, "preview_pdf": pdf_out,
                      "evidence_map": "evidence_map.json", "render_record": "render_record.json",
                      "change_log": "change_log.json", "speaker_notes": "speaker_notes.md",
                      "qa_prep": "qa_prep.md", "deck_outline": "deck_outline.md",
                      "uncertainties": "uncertainties.json"},
        "sources": [{"source_id": s["source_id"], "file": s["name"], "sha256": s.get("sha256"),
                     "pages": s.get("page_count"), "parse_status": s.get("parse_status")} for s in sources],
        "limitations": plan.get("limitations") or [],
        "uncertainties": plan.get("uncertainties") or [],
        "source_gaps": plan.get("source_gaps") or [],
        "partial_reasons": partial_reasons,
        "generated_at": now_iso(),
        "skill": SKILL,
        "run": {"python": env.get("python"), "python_pptx": env.get("python_modules", {}).get("pptx"),
                "pdf_route": env.get("pdf_route"), "slide_size_in": build.get("slide_size_in")},
    }
    # every original output_contract field
    for field, info in contract.items():
        kind = info.get("kind") if isinstance(info, dict) else "other"
        if kind == "case_id":
            result[field] = result["case_id"]
        elif kind in artifact_map and artifact_map.get(kind):
            result[field] = artifact_map[kind]
        elif kind == "summary":
            result[field] = summary
        else:
            fn = f"contract_{field}.md"
            spec_txt = info.get("spec") if isinstance(info, dict) else info
            (out / fn).write_text(f"# {field}\n\n- 题面/契约说明：{spec_txt}\n\n"
                                  f"- 对应产物：\n  - {deck_name}\n  - evidence_map.json\n  - render_record.json\n"
                                  f"  - change_log.json\n  - speaker_notes.md\n\n详见 result.json 与 deck_outline.md。\n",
                                  encoding="utf-8")
            result[field] = fn
            result["artifacts"][field] = fn
    write_json(out / "result.json", result)

    print(f"RESULT: {'PASS' if status != 'failed' else 'FAIL'} status={status}")
    print("OUTPUT_FILES:", sorted(p.name for p in out.iterdir()))
    print("SLIDES:", len(plan.get("slides") or []), "| EVIDENCE:", em["coverage"]["evidence_items"],
          "| PREVIEWS:", len(images_out), "| PDF:", bool(pdf_out), "| ROUTE:", render.get("route"))
    if partial_reasons:
        print("PARTIAL_REASONS:", partial_reasons)
    return 0


if __name__ == "__main__":
    sys.exit(main())
