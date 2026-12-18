#!/usr/bin/env python3
"""render_proposal.py - turn proposal.json into an editable proposal + previews.

Usage:
  python3 scripts/render_proposal.py --proposal /app/work/proposal.json \
      --out-dir /app/output --report /app/work/render_report.json

Writes:
  * proposal.md     - editable markdown with numbered sections and evidence markers
  * proposal.docx   - editable Word document (if python-docx is available)
  * preview.png (+ preview_p2.png ...) - real rendered page images (Pillow)
  * proposal.pdf    - PDF (LibreOffice docx->pdf when available, else page images)
  * evidence_map.json - claim -> evidence -> citation/source mapping
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import core  # noqa: E402
import figlib  # noqa: E402

PAGE_W, PAGE_H = 1654, 2339
MARGIN = 120
DPI = 150


def esc(s):
    return str(s).replace("|", "\\|").replace("\n", " ").strip()


def money(v):
    try:
        f = float(v)
    except Exception:
        return str(v)
    if abs(f - round(f)) < 1e-6:
        return "{:,}".format(int(round(f)))
    return "{:,.2f}".format(f)


def ev_text(e, cits):
    et = e.get("type")
    ref = e.get("ref") or e.get("source") or ""
    if et == "citation":
        c = cits.get(ref, {})
        return "[%s] %s" % (ref, c.get("ref", "")) if c else "[%s]" % ref
    if et == "source_data":
        q = e.get("quote") or ""
        return "源数据 %s%s" % (ref, ("：\"" + str(q)[:80] + "\"") if q else "")
    if et == "assumption":
        return "假设：%s" % (e.get("why") or e.get("reason") or "需人工确认")
    return "判断：%s" % (e.get("why") or e.get("reason") or "作者判断")


def claim_refs(ids):
    ids = ids or []
    return (" " + " ".join("[%s]" % str(x) for x in ids)) if ids else ""


def build_markdown(p):
    cits = {c.get("id"): c for c in (p.get("citations") or [])}
    claims = {k.get("id"): k for k in (p.get("claims") or [])}
    cons = p.get("constraints") or {}
    L = []
    L.append("# %s" % p.get("title", "Untitled proposal"))
    L.append("")
    L.append("**Case**: `%s` · **Version**: %s · **Language**: %s" % (
        p.get("case_id", ""), p.get("version", "v1"), p.get("language", "zh")))
    if p.get("subtitle"):
        L.append("")
        L.append("> %s" % p["subtitle"])
    if p.get("summary"):
        L.append("")
        L.append("## 摘要 摘要 / Executive summary")
        L.append("")
        L.append(p["summary"])
    else:
        dur = cons.get("duration_months", "?")
        bt = cons.get("budget_total", "?")
        cur = cons.get("currency", "")
        L.append("")
        L.append("## 摘要 / Executive summary")
        L.append("")
        L.append("本计划在 %s 个月周期与 %s %s 预算内，围绕 %d 个可证伪研究问题提出 %d 个"
                 "可考核目标，按 %d 个工作包与 %d 个里程碑推进，并给出 %d 类风险的触发信号与"
                 "备选方案。" % (dur, money(bt), cur, len(p.get("research_questions") or []),
                                 len(p.get("objectives") or []),
                                 len((p.get("technical_route") or {}).get("work_packages") or []),
                                 len(p.get("milestones") or []), len(p.get("risks") or [])))
    L.append("")

    bg = p.get("background") or {}
    L.append("## 1. 研究背景与问题缺口 Background & gap")
    L.append("")
    L.append("### 已知 Known")
    L.append("")
    for s in bg.get("known") or []:
        L.append("- %s" % s)
    if not bg.get("known"):
        L.append("- （材料未提供；需人工补充）")
    L.append("")
    L.append("### 未知 Unknown")
    L.append("")
    for s in bg.get("unknown") or []:
        L.append("- %s" % s)
    if not bg.get("unknown"):
        L.append("- （无）")
    L.append("")
    L.append("**问题缺口 Gap**: %s%s" % (bg.get("gap", ""), claim_refs(bg.get("claims"))))
    L.append("")

    L.append("## 2. 研究问题与可证伪性 Research questions")
    L.append("")
    L.append("| ID | 研究问题 | 可证伪判据（什么结果会否定它） | 证据 |")
    L.append("|---|---|---|---|")
    for r in p.get("research_questions") or []:
        ev = "；".join(ev_text(e, cits) for k in (r.get("claims") or [])
                      for e in (claims.get(k, {}).get("evidence") or []))
        L.append("| %s | %s | %s | %s |" % (esc(r.get("id", "")), esc(r.get("question", "")),
                                            esc(r.get("falsifiable", "")),
                                            esc(ev or " ".join(r.get("claims") or []))))
    L.append("")

    L.append("## 3. 研究目标与考核指标 Objectives")
    L.append("")
    L.append("| ID | 对应问题 | 目标 | 指标 | 阈值 | 样本 | 对照 | 时间点 | 证据 |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    for o in p.get("objectives") or []:
        L.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            esc(o.get("id", "")), esc(o.get("maps_to", "")), esc(o.get("objective", "")),
            esc(o.get("metric", "")), esc(o.get("threshold", "")), esc(o.get("sample", "")),
            esc(o.get("control", "")), esc(o.get("timepoint", "")),
            esc(" ".join(o.get("claims") or []))))
    L.append("")

    route = p.get("technical_route") or {}
    wps = route.get("work_packages") or []
    L.append("## 4. 技术路线 Technical route")
    L.append("")
    for w in wps:
        L.append("### %s %s" % (w.get("id", ""), w.get("name", "")))
        L.append("")
        if w.get("covers"):
            L.append("- 支撑问题：%s" % ", ".join(w.get("covers") or []))
        L.append("- 输入：%s" % "；".join(str(x) for x in (w.get("inputs") or [])))
        L.append("- 方法：%s" % "；".join(str(x) for x in (w.get("methods") or [])))
        L.append("- 输出：%s" % "；".join(str(x) for x in (w.get("outputs") or [])))
        L.append("- 前置依赖：%s" % (", ".join(w.get("depends_on") or []) or "无"))
        if w.get("notes"):
            L.append("- 说明：%s" % w["notes"])
        L.append("")
    if route.get("notes"):
        L.append(route["notes"])
        L.append("")

    L.append("## 5. 阶段计划与里程碑 Stage plan & milestones")
    L.append("")
    L.append("**周期**: %s 个月 ｜ **截止**: %s" % (
        cons.get("duration_months", "?"), cons.get("deadline", "未说明")))
    L.append("")
    L.append("| ID | 月份 | 工作包 | 交付物 | 验收标准 |")
    L.append("|---|---|---|---|---|")
    for m in p.get("milestones") or []:
        L.append("| %s | %s | %s | %s | %s |" % (
            esc(m.get("id", "")), esc(m.get("month", "")), esc(m.get("wp", "")),
            esc(m.get("deliverable", "")), esc(m.get("acceptance", ""))))
    L.append("")

    L.append("## 6. 预算与资源契合度 Budget & resources")
    L.append("")
    budget = p.get("budget") or []
    total = sum(float(b.get("amount") or 0) for b in budget)
    L.append("| 项目 | 类别 | 金额 (%s) | 月数 | 依据 |" % cons.get("currency", ""))
    L.append("|---|---|---|---|---|")
    for b in budget:
        L.append("| %s | %s | %s | %s | %s |" % (
            esc(b.get("item", "")), esc(b.get("category", "")), money(b.get("amount", 0)),
            esc(b.get("months", "-")), esc(b.get("basis", ""))))
    L.append("")
    L.append("**合计**: %s %s ／ **预算上限**: %s %s ／ **剩余**: %s %s" % (
        money(total), cons.get("currency", ""),
        money(cons.get("budget_total", 0)), cons.get("currency", ""),
        money(float(cons.get("budget_total") or 0) - total), cons.get("currency", "")))
    L.append("")
    if cons.get("personnel") or cons.get("data") or cons.get("equipment"):
        L.append("### 资源条件")
        L.append("")
        for label, key in (("人员", "personnel"), ("数据", "data"), ("设备", "equipment")):
            vals = cons.get(key)
            if vals:
                if isinstance(vals, list):
                    L.append("- %s：%s" % (label, "；".join(str(x) for x in vals)))
                else:
                    L.append("- %s：%s" % (label, vals))
        L.append("")

    L.append("## 7. 风险与备选方案 Risks & fallbacks")
    L.append("")
    L.append("| ID | 类别 | 风险 | 触发信号 | 影响 | 备选方案 | 决策点 |")
    L.append("|---|---|---|---|---|---|---|")
    for r in p.get("risks") or []:
        dp = r.get("decision_point", "")
        if r.get("decision_month"):
            dp = "%s（第 %s 月）" % (dp, r["decision_month"])
        L.append("| %s | %s | %s | %s | %s | %s | %s |" % (
            esc(r.get("id", "")), esc(r.get("category", "")), esc(r.get("risk", "")),
            esc(r.get("trigger", "")), esc(r.get("impact", "")), esc(r.get("fallback", "")),
            esc(dp)))
    L.append("")

    L.append("## 8. 预期成果与考核方式 Expected outcomes")
    L.append("")
    L.append("| ID | 预期成果 | 对应目标 | 考核方式 | 时间 |")
    L.append("|---|---|---|---|---|")
    for d in p.get("expected_outcomes") or []:
        tm = d.get("timeline") or (("第 %s 月" % d["month"]) if d.get("month") else "")
        L.append("| %s | %s | %s | %s | %s |" % (
            esc(d.get("id", "")), esc(d.get("outcome", "")),
            esc(", ".join(d.get("maps_to") or [])), esc(d.get("verification", "")),
            esc(tm)))
    L.append("")

    L.append("## 9. 证据与引用 Evidence & citations")
    L.append("")
    L.append("### 9.1 关键论断与证据映射")
    L.append("")
    L.append("| 论断 | 内容 | 证据 | 置信度 |")
    L.append("|---|---|---|---|")
    for k in p.get("claims") or []:
        ev = "；".join(ev_text(e, cits) for e in (k.get("evidence") or []))
        L.append("| %s | %s | %s | %s |" % (
            esc(k.get("id", "")), esc(k.get("text", "")), esc(ev),
            esc(k.get("confidence", "-"))))
    L.append("")
    L.append("### 9.2 引用列表")
    L.append("")
    for c in p.get("citations") or []:
        flag = "" if c.get("verified") is not False else "（未核验）"
        L.append("- [%s] %s%s%s" % (c.get("id", ""), c.get("ref", ""),
                                     (" · " + c["source"]) if c.get("source") else "", flag))
    if not (p.get("citations") or []):
        L.append("- （无）")
    L.append("")

    L.append("## 10. 不确定性与人工确认 Uncertainties")
    L.append("")
    for u in p.get("uncertainties") or []:
        L.append("- %s" % u)
    if not (p.get("uncertainties") or []):
        L.append("- 材料范围内未发现未决问题。")
    L.append("")

    L.append("## 11. 修改记录 Change log")
    L.append("")
    cl = p.get("change_log") or []
    if cl:
        for c in cl:
            if isinstance(c, dict):
                L.append("- %s：%s%s" % (
                    c.get("action", ""), c.get("reason", ""),
                    ("（人工确认：%s）" % c["manual_confirmation"])
                    if c.get("manual_confirmation") else ""))
            else:
                L.append("- %s" % c)
    else:
        L.append("- v1：依据输入材料与约束生成初稿；所有数字/引用来源见第 9 节。")
    L.append("")
    L.append("---")
    L.append("")
    L.append("生成器：research-proposal-plan/1.0 ｜ case: `%s` ｜ 本文件可继续在 Markdown/"
             "Word 中编辑；修改后请同步 evidence_map.json 与 change_log。" % p.get("case_id", ""))
    L.append("")
    return "\n".join(L)


def add_docx(md_text, p, out_path):
    try:
        import docx  # type: ignore
        from docx.shared import Pt, RGBColor
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.oxml.ns import qn
    except Exception:
        return False, "python-docx unavailable"
    try:
        doc = docx.Document()
        st = doc.styles["Normal"]
        st.font.name = "Arial Unicode MS"
        st.font.size = Pt(10.5)
        st.element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        for s in doc.sections:
            s.left_margin = s.right_margin = docx.shared.Cm(2.0)
        lines = md_text.splitlines()
        i = 0
        while i < len(lines):
            ln = lines[i].rstrip()
            if not ln.strip():
                i += 1
                continue
            if ln.startswith("|") and i + 1 < len(lines) and re_match_sep(lines[i + 1]):
                header = [c.strip() for c in ln.strip("|").split("|")]
                rows = []
                i += 2
                while i < len(lines) and lines[i].strip().startswith("|"):
                    rows.append([c.strip() for c in lines[i].strip("|").split("|")])
                    i += 1
                table = doc.add_table(rows=1, cols=len(header))
                table.style = "Table Grid"
                for j, h in enumerate(header):
                    cell = table.rows[0].cells[j]
                    cell.text = h
                    for par in cell.paragraphs:
                        for run in par.runs:
                            run.bold = True
                for row in rows:
                    cells = table.add_row().cells
                    for j in range(min(len(row), len(header))):
                        cells[j].text = row[j].replace("\\|", "|")
                doc.add_paragraph("")
                continue
            if ln.startswith("### "):
                doc.add_heading(ln[4:].strip(), level=2)
            elif ln.startswith("## "):
                doc.add_heading(ln[3:].strip(), level=1)
            elif ln.startswith("# "):
                doc.add_heading(ln[2:].strip(), level=0)
            elif ln.startswith("- "):
                doc.add_paragraph(ln[2:].strip(), style="List Bullet")
            elif ln.startswith("> "):
                par = doc.add_paragraph(ln[2:].strip())
                par.runs[0].italic = True
            elif ln.startswith("---"):
                pass
            else:
                doc.add_paragraph(ln.strip())
            i += 1
        cp = doc.core_properties
        cp.title = p.get("title", "")
        cp.subject = "Research proposal / study plan (%s)" % p.get("case_id", "")
        cp.author = "research-proposal-plan skill"
        cp.comments = "Generated from proposal.json; edit in Word and update evidence_map."
        doc.save(str(out_path))
        return True, "python-docx"
    except Exception as exc:
        return False, "docx error: %s" % str(exc)[:160]


def re_match_sep(line):
    s = line.strip()
    return bool(s.startswith("|") and set(s.replace("|", "").replace(":", "").replace("-", "")
                                          .replace(" ", "")) == set())


def render_pages(md_text, out_dir, prefix="preview"):
    font_main = figlib.find_font(cjk=True) or figlib.find_font(cjk=False) or ""
    font_bold = figlib.find_font(cjk=True, bold=True) or font_main
    pages = []
    img = None
    draw = None
    y = 0

    def new_page():
        nonlocal img, draw, y
        from PIL import Image, ImageDraw
        img = Image.new("RGB", (PAGE_W, PAGE_H), "#FFFFFF")
        draw = ImageDraw.Draw(img)
        y = MARGIN
        pages.append(img)

    def ensure(h):
        if img is None or y + h > PAGE_H - MARGIN:
            new_page()

    def put(text, size, font, fill="#1F2937", indent=0, gap=0, bold=False):
        nonlocal y
        text = str(text).replace("**", "").replace("__", "")
        width = PAGE_W - 2 * MARGIN - indent
        lines = figlib.wrap_text(text, width, size, font, bold=bold)
        for ln in lines:
            ensure(size * 1.55)
            figlib_draw_text(draw, MARGIN + indent, y, ln, size, fill, font)
            y += size * 1.55
        y += gap

    new_page()
    for raw in md_text.splitlines():
        ln = raw.rstrip()
        if not ln.strip():
            y += 12
            continue
        if ln.startswith("---"):
            continue
        if ln.startswith("# "):
            put(ln[2:], 36, font_bold, "#10233A", gap=18, bold=True)
        elif ln.startswith("## "):
            ensure(60)
            if y > MARGIN + 120:
                y += 16
            put(ln[3:], 27, font_bold, "#1E3A5F", gap=8, bold=True)
        elif ln.startswith("### "):
            put(ln[4:], 22, font_bold, "#2E4A6B", gap=4, bold=True)
        elif ln.startswith("> "):
            put(ln[2:], 19, font_main, "#4B5563", indent=18, gap=4)
        elif ln.startswith("- "):
            put("• " + ln[2:], 19, font_main, "#1F2937", indent=14)
        elif ln.startswith("|"):
            cells = [c.strip() for c in ln.strip("|").split("|")]
            if re_match_sep(ln):
                continue
            put(" ｜ ".join(cells), 17, font_main, "#111827")
        else:
            put(ln, 20, font_main, "#1F2937", gap=6)
    # footer page numbers
    for i, pg in enumerate(pages):
        from PIL import ImageDraw
        d = ImageDraw.Draw(pg)
        d.text((MARGIN, PAGE_H - MARGIN // 2), "page %d / %d" % (i + 1, len(pages)),
               fill="#9CA3AF", font=_pil_font(font_main, 14))
    files = []
    for i, pg in enumerate(pages):
        name = "%s.png" % prefix if i == 0 else "%s_p%d.png" % (prefix, i + 1)
        pg.save(str(Path(out_dir) / name), "PNG")
        files.append(name)
    return pages, files


def figlib_draw_text(draw, x, y, text, size, fill, font_path):
    f = _pil_font(font_path, size)
    if f is not None:
        try:
            draw.text((x, y), text, font=f, fill=fill)
            return
        except Exception:
            pass
    draw.text((x, y), text, fill=fill)


_FONT_CACHE = {}


def _pil_font(path, size):
    key = (path, int(size))
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    try:
        from PIL import ImageFont
        f = ImageFont.truetype(path, int(size)) if path else ImageFont.load_default()
    except Exception:
        try:
            from PIL import ImageFont
            f = ImageFont.load_default()
        except Exception:
            f = None
    _FONT_CACHE[key] = f
    return f


def build_evidence_map(p):
    cits = {c.get("id"): c for c in (p.get("citations") or [])}
    out = []
    for k in p.get("claims") or []:
        evs = []
        for e in k.get("evidence") or []:
            et = e.get("type")
            ref = e.get("ref") or e.get("source") or ""
            row = {"type": et, "ref": ref,
                   "quote": e.get("quote", ""),
                   "why": e.get("why") or e.get("reason", "")}
            if et == "citation":
                row["citation"] = cits.get(ref, {})
                row["resolved"] = ref in cits
            elif et == "source_data":
                row["resolved"] = None  # validated by validate_proposal.py
            else:
                row["resolved"] = True
            evs.append(row)
        out.append({"claim_id": k.get("id"), "text": k.get("text", ""),
                    "confidence": k.get("confidence"), "evidence": evs})
    return {
        "case_id": p.get("case_id"),
        "claims": out,
        "citations": p.get("citations") or [],
        "citation_usage": {cid: [k.get("id") for k in (p.get("claims") or [])
                                 if any((e.get("type") == "citation" and
                                         (e.get("ref") or e.get("source")) == cid)
                                        for e in (k.get("evidence") or []))]
                           for cid in cits},
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--proposal", default="/app/work/proposal.json")
    ap.add_argument("--out-dir", default="/app/output")
    ap.add_argument("--report", default="/app/work/render_report.json")
    args = ap.parse_args()

    p = core.read_json(args.proposal, None)
    if not p:
        print("ERROR: cannot read", args.proposal)
        return 2
    outdir = core.ensure_dir(args.out_dir)
    md = build_markdown(p)
    md_path = outdir / "proposal.md"
    md_path.write_text(md, encoding="utf-8")

    docx_ok, docx_backend = add_docx(md, p, outdir / "proposal.docx")
    pages, preview_files = render_pages(md, outdir)
    # PDF: prefer LibreOffice conversion of the docx (true editable text); else page images
    pdf_backend = ""
    pdf_ok = False
    for exe in ("soffice", "libreoffice"):
        if shutil.which(exe):
            r = subprocess.run([exe, "--headless", "--convert-to", "pdf",
                                "--outdir", str(outdir), str(outdir / "proposal.docx")],
                               capture_output=True, text=True, timeout=120)
            if r.returncode == 0 and (outdir / "proposal.pdf").exists():
                pdf_ok, pdf_backend = True, "libreoffice-docx"
                break
    if not pdf_ok:
        try:
            pages[0].save(str(outdir / "proposal.pdf"), "PDF", save_all=True,
                          append_images=pages[1:], resolution=float(DPI))
            pdf_ok, pdf_backend = True, "pillow-pages(%d)" % len(pages)
        except Exception as exc:
            pdf_backend = "failed: %s" % str(exc)[:120]
    if not pdf_ok:
        print("WARN: PDF export failed; deliver proposal.md/docx + preview.png")

    ev = build_evidence_map(p)
    core.write_json(outdir / "evidence_map.json", ev)

    report = {
        "case_id": p.get("case_id"),
        "markdown": {"path": "proposal.md", "bytes": md_path.stat().st_size,
                     "sha256": core.sha256_file(md_path)},
        "docx": {"ok": docx_ok, "backend": docx_backend,
                 "bytes": (outdir / "proposal.docx").stat().st_size
                 if (outdir / "proposal.docx").exists() else 0},
        "preview_pages": len(preview_files), "preview_files": preview_files,
        "pdf": {"ok": pdf_ok, "backend": pdf_backend,
                "bytes": (outdir / "proposal.pdf").stat().st_size
                if (outdir / "proposal.pdf").exists() else 0},
        "sections": {
            "background": "## 1. 研究背景" in md,
            "questions": "## 2. 研究问题" in md,
            "objectives": "## 3. 研究目标" in md,
            "technical_route": "## 4. 技术路线" in md,
            "stage_plan": "## 5. 阶段计划" in md,
            "budget": "## 6. 预算" in md,
            "risks": "## 7. 风险" in md,
            "outcomes": "## 8. 预期成果" in md,
            "evidence": "## 9. 证据与引用" in md,
            "uncertainties": "## 10. 不确定性" in md,
            "change_log": "## 11. 修改记录" in md,
        },
        "evidence_claims": len(ev["claims"]),
        "citations": len(ev["citations"]),
    }
    core.write_json(args.report, report)
    print("== render proposal ==")
    print("markdown :", md_path, "(%d bytes, %d chars)" % (len(md.encode("utf-8")), len(md)))
    print("docx     :", docx_ok, docx_backend)
    print("preview  :", len(preview_files), "page(s):", ", ".join(preview_files[:6]))
    print("pdf      :", pdf_ok, pdf_backend)
    print("wrote    :", outdir / "evidence_map.json")
    print("RESULT:", "PASS" if docx_ok and pdf_ok else "PARTIAL")
    return 0 if docx_ok else 1


if __name__ == "__main__":
    sys.exit(main())
