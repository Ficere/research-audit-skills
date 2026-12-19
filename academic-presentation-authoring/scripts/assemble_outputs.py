#!/usr/bin/env python3
"""Assemble presentation deliverables under /app/output after validation.

Usage:
    python3 scripts/assemble_outputs.py --input /input --work /app/work --output /app/output

Runs validate_workspace(work, output) (plan + built deck + render manifest) first and
refuses on errors. Then writes: deck_plan.json, slide_evidence_map.json/.csv, source_map.json,
template_report.json, notes.md, render_manifest.json, change_log.json, presentation_report.md,
validation_report.json, run_notes.json, result.json (case_id + every output_contract key).
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
from pathlib import Path

from common import load_json, normalize_space, now_iso, save_json, save_text, sha256_file, slugify
from validate_deck import deck_filename, find_quote, time_estimate, validate_workspace

SKILL_VERSION = "1.0.0"


def locator_text(loc) -> str:
    if not isinstance(loc, dict):
        return ""
    if str(loc.get("type")).lower() == "page":
        return f"p.{loc.get('value')}"
    return str(loc.get("value", ""))


def artifact_for_key(key: str) -> str:
    k = re.sub(r"[^a-z0-9]+", "", key.lower())
    rules = [
        (("result",), "result.json"),
        (("template", "master", "layout"), "template_report.json"),
        (("source", "citation", "reference"), "source_map.json"),
        (("slideevidence", "evidence", "mapping", "provenance"), "slide_evidence_map.json"),
        (("speakernote", "speakernotes", "speaker"), "notes.md"),
        (("render", "preview"), "render_manifest.json"),
        (("changelog", "change", "buildlog"), "change_log.json"),
        (("deckplan", "plan"), "deck_plan.json"),
        (("report", "summary", "readme", "notes"), "presentation_report.md"),
        (("deck", "presentation", "pptx", "slides", "slide"), "presentation.pptx"),
    ]
    for keys, artifact in rules:
        if any(x in k for x in keys):
            return artifact
    return ""


def build_contract_map(brief: dict, work: Path, deck_name: str) -> dict:
    keys = brief.get("output_contract_keys", []) or []
    overrides = load_json(work / "contract_overrides.json", default={}) or {}
    hints = brief.get("output_contract_hints", {}) or {}
    out = {}
    for key in keys:
        artifact = overrides.get(key) or artifact_for_key(key)
        if artifact == "presentation.pptx":
            artifact = deck_name
        if not artifact:
            artifact = "presentation_report.md" if "report" in key.lower() else ""
        out[key] = {"artifact": artifact, "filename": hints.get(key, "")}
    return out


def report_text(brief, plan, validation, slide_rows, summary, template_report, render,
                change_log, sources) -> str:
    L = []
    L.append("# 学术汇报报告：组织页面，也保留证据映射\n")
    L.append(f"- case_id: `{brief.get('case_id','')}`")
    L.append(f"- 主题：{normalize_space(plan.get('title') or brief.get('topic'))}")
    L.append(f"- 受众：{normalize_space(brief.get('audience') or plan.get('audience')) or '（未指定）'}"
             f" ｜ 时长目标：{brief.get('duration_min') or plan.get('duration_min') or '—'} 分钟"
             f" ｜ 页数：{len(plan.get('slides', []))}")
    L.append(f"- 模式：{plan.get('mode', 'new')} ｜ 状态：**{summary.get('status')}**"
             f" ｜ 渲染：{render.get('status')}（{render.get('preview_mode')}）")
    L.append(f"- 生成时间：{now_iso()}\n")

    L.append("## 1. 页面主线\n")
    L.append("| 页 | 角色 | 版式 | 标题 | 要点数 | 证据数 | 讲稿字数 | 预计分钟 |")
    L.append("|---:|---|---|---|---:|---:|---:|---:|")
    for row in slide_rows:
        sp = next((s for s in plan.get("slides", [])
                   if s.get("slide_no") == row["slide_no"]), {})
        nb = len(sp.get("bullets") or []) + len(sp.get("left_bullets") or []) \
            + len(sp.get("right_bullets") or [])
        L.append(f"| {row['slide_no']} | {row['role']} | {row['layout']} | "
                 f"{normalize_space(row['title']).replace('|', '/')} | {nb} | "
                 f"{len(row['evidence'])} | {row['notes_chars']} | {row['time_estimate_min']} |")
    L.append("")
    L.append(f"- 讲稿预计总时长：{summary.get('time_estimate_min')} 分钟"
             f"（目标 {brief.get('duration_min') or '—'} 分钟）")
    L.append("")

    L.append("## 2. 页级证据映射（每页内容 → 材料定位 + 逐字引文）\n")
    L.append("| 页 | 标题 | 来源·定位 | 引文（verbatim） | 匹配 | 支撑的页面主张 |")
    L.append("|---:|---|---|---|---|---|")
    for row in slide_rows:
        for e in row["evidence"]:
            q = normalize_space(e.get("quote")).replace("|", "/")
            if len(q) > 220:
                q = q[:217] + "…"
            L.append(f"| {row['slide_no']} | {normalize_space(row['title'])[:40]} | "
                     f"{e.get('source_id')} {locator_text(e.get('locator'))} | {q} | "
                     f"{e.get('quote_match')} | "
                     f"{normalize_space(e.get('supports') or e.get('paraphrase'))} |")
    L.append("")

    L.append("## 3. 不确定性与适用边界\n")
    for i, x in enumerate(plan.get("limitations", []) or [], 1):
        L.append(f"- L{i}: {normalize_space(x)}")
    L.append("")
    L.append("| 页 | 不确定性/边界说明 |")
    L.append("|---:|---|")
    for row in slide_rows:
        if row.get("uncertainty"):
            L.append(f"| {row['slide_no']} | {normalize_space(row['uncertainty']).replace('|', '/')} |")
    for x in plan.get("sources_not_used", []) or []:
        L.append(f"- 未引用材料 {x.get('source_id')}：{normalize_space(x.get('reason'))}")
    L.append("")

    L.append("## 4. 模板、可编辑性与改动记录\n")
    tr = template_report
    L.append(f"- 模板：`{brief.get('template_path') or brief.get('starting_deck_path') or '—'}`"
             f" ｜ 页面尺寸：{tr.get('slide_size_in', '—')} in")
    L.append(f"- 起始 deck：`{brief.get('starting_deck_path') or '（无，按模板新建）'}`")
    used = {}
    for s in (template_report.get("used_layouts") or []):
        used[s.get("layout", "")] = used.get(s.get("layout", ""), 0) + 1
    L.append("- 使用的版式：" + ("；".join(f"{k} ×{v}" for k, v in used.items()) or "—"))
    L.append("- 模板版式（可用）：" + "、".join(
        l.get("name", "") for m in tr.get("masters", []) for l in m.get("layouts", [])))
    cl = change_log or {}
    L.append(f"- 改动：复用 {len(cl.get('reused_slides', []))} 页；新建 "
             f"{len(cl.get('created_slides', []))} 页；重建 {len(cl.get('recreated_slides', []))} 页；"
             f"删除起始页 {len(cl.get('deleted_starting_slides', []))} 页；"
             f"移除非空占位 {cl.get('removed_empty_placeholders', 0)} 个")
    L.append("- 每页均有讲稿备注（见 `notes.md`）与来源/不确定脚注（`SourceFooter` 文本框）。")
    L.append("")

    L.append("## 5. 导出渲染与预览\n")
    L.append(f"- 状态：**{render.get('status')}** ｜ 模式：{render.get('preview_mode')} ｜ "
             f"渲染器：{render.get('renderer') or '—'}")
    L.append(f"- PDF：`{render.get('pdf') or '—'}` ｜ 页数：{render.get('pages')} ｜ "
             f"PNG 数：{len(render.get('pngs') or [])}")
    if render.get("structural_preview"):
        L.append(f"- 结构预览：`{render.get('structural_preview')}`（非真实渲染，仅供文本检查）")
    if render.get("notes"):
        L.append(f"- 说明：{normalize_space(render.get('notes'))}")
    L.append("")

    L.append("## 6. 来源清单\n")
    L.append("| 来源 | 类型 | 标题 | sha256(12) | 块数 | 引用页 |")
    L.append("|---|---|---|---|---:|---|")
    for s in sources:
        L.append(f"| {s['source_id']} | {s['kind']} | {normalize_space(s.get('title'))[:70]} | "
                 f"{s.get('sha256','')[:12]} | {s.get('blocks', 0)} | "
                 f"{', '.join(map(str, s.get('slides_used', []))) or '—'} |")
    L.append("")

    L.append("## 7. 复跑命令\n")
    L.append("```bash")
    L.append("SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input")
    L.append('python3 "$SKILL/scripts/probe_env.py" --work "$W"')
    L.append('python3 "$SKILL/scripts/read_case.py" --input "$I" --work "$W"')
    L.append('python3 "$SKILL/scripts/extract_sources.py" --input "$I" --work "$W"')
    L.append('python3 "$SKILL/scripts/inspect_template.py" --work "$W"')
    L.append('# 写 $W/deck_plan.json（页级标题/要点/讲稿/证据/不确定性/版式）')
    L.append('python3 "$SKILL/scripts/validate_deck.py" --work "$W"')
    L.append('python3 "$SKILL/scripts/build_deck.py" --work "$W" --output "$O"')
    L.append('python3 "$SKILL/scripts/render_preview.py" --work "$W" --output "$O"')
    L.append('python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"')
    L.append("```")
    L.append("")

    L.append("## 8. 限制与诚实说明\n")
    L.append("- 幻灯片内容来自 `/input` 提供的材料与 `deck_plan.json`；不生成材料中没有的数据/引用。")
    L.append("- 没有真实渲染器时仅生成结构预览（HTML），状态为 partial，并在 `result.json` 的 "
             "`uncertainty.preview` 中注明。")
    L.append("- 模板版式名称若与 plan 的 layout 不同，`build_deck.py` 按名称模糊匹配并在 "
             "`build_state.json` 记录实际使用的版式。")
    L.append(f"- 技能版本 {SKILL_VERSION}；生成于 {now_iso()}。")
    return "\n".join(L) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    a = ap.parse_args()
    inp, work, out = Path(a.input), Path(a.work), Path(a.output)
    out.mkdir(parents=True, exist_ok=True)

    res = validate_workspace(work, out)
    for c in res["checks"]:
        if not c["ok"]:
            print(f"[{'FAIL' if c['severity']=='error' else 'WARN'}] {c['id']}: {c['message']}")
    if not res["ok"]:
        print("VALIDATION FAILED:", len(res["errors"]), "errors; refusing to assemble")
        for e in res["errors"]:
            print(" -", e)
        return 1

    brief = load_json(work / "case_brief.json") or {}
    plan = load_json(work / "deck_plan.json") or {}
    docs = load_json(work / "extracted" / "documents.json", default=[]) or []
    build = load_json(work / "build_state.json", default={}) or {}
    render = load_json(work / "render_manifest.json", default={}) or {}
    change_log = load_json(work / "change_log.json", default={}) or {}
    env = load_json(work / "env_report.json", default={}) or {}
    dname = build.get("deck_filename", deck_filename(work))
    valid = load_json(out / "validation_report.json", default={}) or res

    # template report
    template_report = {"generated_at": now_iso(),
                       "base": build.get("base", ""),
                       "template_path": brief.get("template_path", ""),
                       "starting_deck_path": brief.get("starting_deck_path", ""),
                       "mode": plan.get("mode", "new"),
                       "slide_size_emu": build.get("slide_size", {}),
                       "masters": [], "used_layouts": build.get("slides", [])}
    try:
        from inspect_template import describe
        base = Path(build.get("base", "")) if build.get("base") else None
        if base and base.is_file():
            info = describe(base)
            template_report["slide_size_in"] = info["slide_size_in"]
            template_report["masters"] = info["masters"]
            template_report["starting_slides"] = info["slides"]
        tp = Path(brief.get("template", "")) if brief.get("template") else None
        if tp and tp.is_file() and tp != base:
            template_report["template_info"] = describe(tp)
    except Exception as exc:  # noqa: BLE001
        template_report["error"] = str(exc)
    save_json(out / "template_report.json", template_report)

    # slide evidence map
    slide_rows = []
    for i, sp in enumerate(plan.get("slides", []), 1):
        ev_rows = []
        for e in sp.get("evidence") or []:
            mode, err = find_quote(docs, e.get("source_id", ""), e.get("quote"),
                                   e.get("locator"))
            ev_rows.append({
                "source_id": e.get("source_id"), "locator": e.get("locator"),
                "locator_text": locator_text(e.get("locator")), "quote": e.get("quote"),
                "quote_match": mode or "unresolved", "supports": e.get("supports", ""),
                "paraphrase": e.get("paraphrase", ""),
            })
        slide_rows.append({
            "slide_no": sp.get("slide_no", i), "role": sp.get("role"),
            "title": sp.get("title"), "layout": sp.get("layout", ""),
            "bullets": sp.get("bullets", []), "left_bullets": sp.get("left_bullets", []),
            "right_bullets": sp.get("right_bullets", []),
            "notes": sp.get("notes", ""), "notes_chars": len(sp.get("notes") or ""),
            "time_estimate_min": time_estimate(sp.get("notes", "")),
            "uncertainty": sp.get("uncertainty", ""), "evidence": ev_rows,
            "source_line": sp.get("source_line", ""),
        })
    evidence_flat = [dict(e, slide_no=r["slide_no"], title=r["title"])
                     for r in slide_rows for e in r["evidence"]]
    save_json(out / "slide_evidence_map.json", {
        "generated_at": now_iso(), "case_id": brief.get("case_id", ""),
        "slides": slide_rows,
        "summary": {
            "slides": len(slide_rows),
            "content_slides": sum(1 for r in slide_rows
                                  if r["role"] in ("content", "agenda", "limitations", "section")),
            "evidence_rows": len(evidence_flat),
            "exact_quotes": sum(1 for e in evidence_flat if e["quote_match"] == "exact"),
            "normalized_quotes": sum(1 for e in evidence_flat if e["quote_match"] == "loose"),
            "uncertainty_slides": sum(1 for r in slide_rows if r.get("uncertainty")),
        },
    })
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["slide_no", "title", "role", "source_id", "locator", "quote", "quote_match",
                "supports", "uncertainty"])
    for r in slide_rows:
        if not r["evidence"]:
            w.writerow([r["slide_no"], r["title"], r["role"], "", "", "", "", "",
                        r.get("uncertainty", "")])
        for e in r["evidence"]:
            w.writerow([r["slide_no"], r["title"], r["role"], e["source_id"],
                        e["locator_text"], e["quote"], e["quote_match"], e["supports"],
                        r.get("uncertainty", "")])
    save_text(out / "slide_evidence_map.csv", buf.getvalue())

    # source map
    used_by = {}
    for r in slide_rows:
        for e in r["evidence"]:
            used_by.setdefault(e["source_id"], []).append(r["slide_no"])
    src_map = []
    for s in brief.get("sources", []):
        doc = next((d for d in docs if d["source_id"] == s["source_id"]), {})
        src_map.append({
            "source_id": s["source_id"], "path": s["path"], "kind": s["kind"],
            "bytes": s["bytes"], "sha256": s["sha256"], "title": doc.get("title", s.get("title")),
            "blocks": len(doc.get("blocks", [])), "pages": doc.get("page_count"),
            "slides_used": sorted(set(used_by.get(s["source_id"], []))),
            "quotes": [e["quote"] for r in slide_rows for e in r["evidence"]
                       if e["source_id"] == s["source_id"]],
        })
    save_json(out / "source_map.json", {
        "generated_at": now_iso(), "sources": src_map,
        "not_used": plan.get("sources_not_used", []),
        "attribution_rule": "every slide evidence row carries source_id + locator + verbatim quote",
    })

    # notes.md
    notes = [f"# Speaker notes — {plan.get('title', '')}\n",
             f"- case_id: `{brief.get('case_id','')}`"]
    notes.append(f"- audience: {plan.get('audience') or brief.get('audience') or '—'}")
    notes.append(f"- duration target: {brief.get('duration_min') or plan.get('duration_min') or '—'} min\n")
    for r in slide_rows:
        notes.append(f"## Slide {r['slide_no']} — {r['title']}\n")
        notes.append(str(r.get("notes") or ""))
        if r["evidence"]:
            notes.append("\n来源: " + " | ".join(
                f"{e['source_id']} {e['locator_text']}" for e in r["evidence"]))
        if r.get("uncertainty"):
            notes.append(f"\n不确定: {r['uncertainty']}")
        notes.append("")
    save_text(out / "notes.md", "\n".join(notes) + "\n")

    # copies of plan + build state
    save_json(out / "deck_plan.json", plan)
    save_json(out / "change_log.json", change_log)
    save_json(out / "render_manifest.json", render)
    save_json(out / "validation_report.json", valid)

    summary = {
        "status": "ok" if render.get("status") == "rendered" else "partial",
        "summary": {
            "slides": len(slide_rows),
            "content_slides": sum(1 for r in slide_rows
                                  if r["role"] in ("content", "agenda", "limitations", "section")),
            "evidence_rows": len(evidence_flat),
            "exact_quotes": sum(1 for e in evidence_flat if e["quote_match"] == "exact"),
            "normalized_quotes": sum(1 for e in evidence_flat if e["quote_match"] == "loose"),
            "sources": len(brief.get("sources", [])),
            "time_estimate_min": round(sum(r["time_estimate_min"] for r in slide_rows), 2),
            "render_status": render.get("status", ""),
            "preview_mode": render.get("preview_mode", ""),
            "validation": "pass",
        },
    }
    run_notes = {
        "generated_at": now_iso(), "skill": "academic-presentation-authoring",
        "skill_version": SKILL_VERSION, "case_id": brief.get("case_id", ""),
        "status": summary["status"], "python": env.get("python", ""),
        "python_pptx": env.get("prerequisites", {}).get("python_pptx"),
        "render": {"status": render.get("status"), "renderer": render.get("renderer"),
                   "preview_mode": render.get("preview_mode"), "notes": render.get("notes")},
        "limitations": list(plan.get("limitations", []) or []) + [
            "speaker-note duration is an estimate (CJK 220 chars/min + English 130 words/min); "
            "rehearse to confirm",
        ] + ([] if render.get("status") == "rendered" else [
            "real PDF/PNG rendering unavailable in this runtime; structural HTML preview only"]),
    }
    save_json(out / "run_notes.json", run_notes)

    report = report_text(brief, plan, valid, slide_rows, summary, template_report, render,
                         change_log, src_map)
    save_text(out / "presentation_report.md", report)

    result = {
        "case_id": brief.get("case_id", ""),
        "status": summary["status"],
        "deck": dname,
        "deck_path": dname,
        "audience": plan.get("audience") or brief.get("audience", ""),
        "duration_min": brief.get("duration_min") or plan.get("duration_min"),
        "slide_count": len(slide_rows),
        "title": plan.get("title", ""),
        "summary": summary["summary"],
        "template": {"template": brief.get("template_path", ""),
                     "starting_deck": brief.get("starting_deck_path", ""),
                     "mode": plan.get("mode", "new")},
        "sources": [{"source_id": s["source_id"], "path": s["path"], "sha256": s["sha256"]}
                    for s in brief.get("sources", [])],
        "uncertainty": {
            "limitations": plan.get("limitations", []),
            "per_slide": [{"slide_no": r["slide_no"], "uncertainty": r["uncertainty"]}
                          for r in slide_rows if r.get("uncertainty")],
            "sources_not_used": plan.get("sources_not_used", []),
            "preview": {"status": render.get("status"), "preview_mode": render.get("preview_mode"),
                        "notes": render.get("notes", "")},
        },
        "limitations": run_notes["limitations"],
        "run": {"generated_at": now_iso(), "skill_version": SKILL_VERSION,
                "scripts": ["probe_env.py", "read_case.py", "extract_sources.py",
                            "inspect_template.py", "validate_deck.py", "build_deck.py",
                            "render_preview.py", "assemble_outputs.py"]},
    }
    cmap = build_contract_map(brief, work, dname)
    for key, spec in cmap.items():
        artifact = spec["artifact"]
        fname = spec["filename"] or ""
        if artifact and (out / artifact).is_file():
            if fname and fname != artifact:
                if not (out / fname).is_file():
                    (out / fname).write_bytes((out / artifact).read_bytes())
                result[key] = fname
            else:
                result[key] = artifact
        else:
            # unknown contract key -> bounded summary JSON
            fn = fname or f"{slugify(key)}.json"
            save_json(out / fn, {"key": key, "case_id": brief.get("case_id", ""),
                                 "deck": dname, "summary": result["summary"],
                                 "artifacts": [p.name for p in sorted(out.iterdir())
                                               if p.is_file()]})
            result[key] = fn
    save_json(out / "result.json", result)

    missing = []
    for key in brief.get("output_contract_keys", []) or []:
        if key not in result or not (out / str(result[key])).is_file():
            missing.append(f"{key}->{result.get(key)}")
    for f in ("result.json", "presentation_report.md", "slide_evidence_map.json",
              "source_map.json", "template_report.json", "render_manifest.json", "notes.md",
              "deck_plan.json", "change_log.json", "validation_report.json", "run_notes.json"):
        if not (out / f).is_file() or (out / f).stat().st_size == 0:
            missing.append(f)
    if not (out / dname).is_file():
        missing.append(dname)
    if missing:
        print("ASSEMBLE FAILED: missing/empty:", missing)
        return 1
    print("ASSEMBLED:", out, "| deck:", dname, "| status:", result["status"],
          "| render:", render.get("status"))
    print("CONTRACT:", {k: result.get(k) for k in (brief.get("output_contract_keys") or [])})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
