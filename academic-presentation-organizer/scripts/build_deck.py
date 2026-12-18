#!/usr/bin/env python3
"""Build an editable PPTX deck from work/plan.json using the organizer template.

Usage:
  python3 build_deck.py --work /app/work [--plan work/plan.json]
        [--template /input/template.pptx] [--starting /input/deck.pptx]
        [--out work/deck.pptx]

Behaviour:
  * template mode  : open the template so masters/layouts/theme are inherited;
                     existing template slides are removed; plan slides are added
                     with the layout named in plan (or a kind-based heuristic).
  * starting-deck  : open the starting deck; a plan slide with source_slide=N
                     reuses slide N (keeps its design/pictures, replaces text
                     placeholders, drops stale non-placeholder text boxes);
                     other plan slides are new. Unused original slides are removed.
  * Every slide gets: title, claim (bold lead line), bullets, an evidence footer
    (source locators + strength), speaker notes (script + source list + Q&A cues).
  * If plan.visual.asset exists it is placed on the right; otherwise a small
    caption box cites the figure/table reference (or states the asset is missing).

Requires python-pptx. If it is unavailable the script exits 2 and prints the
install hint; the caller must then mark the run partial (assemble still writes a
text outline). Writes <work>/build_report.json.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from skilllib import read_json, sha256_file, truncate, write_json  # noqa: E402

STRENGTH_LABEL = {"strong": "strong evidence", "moderate": "moderate evidence", "weak": "weak/preliminary evidence"}


def fail(msg, code=2):
    print("BUILD_FAILED:", msg)
    sys.exit(code)


def get_title_ph(slide):
    from pptx.enum.shapes import PP_PLACEHOLDER  # type: ignore
    title_types = {PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.CENTER_TITLE}
    for ph in slide.placeholders:
        try:
            if ph.placeholder_format.type in title_types:
                return ph
        except Exception:
            continue
    for ph in slide.placeholders:
        try:
            if ph.placeholder_format.idx == 0:
                return ph
        except Exception:
            continue
    return None


def get_body_ph(slide):
    from pptx.enum.shapes import PP_PLACEHOLDER  # type: ignore
    title_types = {PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.CENTER_TITLE}
    body_types = {PP_PLACEHOLDER.BODY, PP_PLACEHOLDER.OBJECT, PP_PLACEHOLDER.SUBTITLE}
    for ph in slide.placeholders:
        try:
            t = ph.placeholder_format.type
            if t in body_types:
                return ph
        except Exception:
            continue
    for ph in slide.placeholders:
        try:
            if ph.placeholder_format.type not in title_types and ph.placeholder_format.idx == 1:
                return ph
        except Exception:
            continue
    return None


def choose_layout(prs, plan_slide, spec):
    layouts = list(prs.slide_layouts)
    if not layouts:
        return None
    want = str(plan_slide.get("layout") or "").strip().lower()
    if want:
        for l in layouts:
            if l.name.strip().lower() == want:
                return l
        for l in layouts:
            if want in l.name.strip().lower():
                return l
    kind = str(plan_slide.get("kind") or "").lower()
    vis = str((plan_slide.get("visual") or {}).get("kind") or "").lower()

    def find(*keys):
        for k in keys:
            for l in layouts:
                if k in l.name.strip().lower():
                    return l
        return None

    if kind == "title":
        return find("title slide", "title only", "title") or layouts[0]
    if kind == "section":
        return find("section", "title only", "title") or layouts[0]
    if vis in ("figure", "table", "diagram"):
        return find("two content", "picture", "content with caption", "title and content", "content") or layouts[min(1, len(layouts) - 1)]
    cand = find("title and content", "content", "body")
    if cand:
        return cand
    # any layout with title + body placeholder
    for l in layouts:
        try:
            types = [str(ph.placeholder_format.type) for ph in l.placeholders]
        except Exception:
            types = []
        if any("TITLE" in t for t in types) and len(types) >= 2:
            return l
    return layouts[min(1, len(layouts) - 1)]


def set_title(title_ph, text):
    tf = title_ph.text_frame
    tf.clear()
    p = tf.paragraphs[0]
    run = p.add_run()
    run.text = text
    try:
        tf.word_wrap = True
    except Exception:
        pass


def fill_body(ph, claim, bullets, font_sizes=(20, 16)):
    from pptx.util import Pt  # type: ignore
    tf = ph.text_frame
    tf.clear()
    try:
        tf.word_wrap = True
    except Exception:
        pass
    first = True
    if claim:
        p = tf.paragraphs[0]
        r = p.add_run()
        r.text = claim
        r.font.bold = True
        r.font.size = Pt(font_sizes[0])
        first = False
    for b in bullets:
        p = tf.add_paragraph() if not first else tf.paragraphs[0]
        first = False
        r = p.add_run()
        r.text = b
        r.font.size = Pt(font_sizes[1])
        try:
            p.level = 0
        except Exception:
            pass


def add_body_textbox(slide, claim, bullets, font_sizes=(20, 16)):
    from pptx.util import Inches, Pt  # type: ignore
    left = Inches(0.6)
    top = Inches(1.45)
    width = Inches(12.1)
    height = Inches(4.9)
    tb = slide.shapes.add_textbox(left, top, width, height)
    tb.name = "PlanBody"
    tf = tb.text_frame
    tf.word_wrap = True
    first = True
    if claim:
        p = tf.paragraphs[0]
        r = p.add_run()
        r.text = claim
        r.font.bold = True
        r.font.size = Pt(font_sizes[0])
        first = False
    for b in bullets:
        p = tf.add_paragraph() if not first else tf.paragraphs[0]
        first = False
        r = p.add_run()
        r.text = "• " + b
        r.font.size = Pt(font_sizes[1])
    return tb


def add_footer(slide, text, sw, sh):
    from pptx.util import Inches, Pt  # type: ignore
    from pptx.dml.color import RGBColor  # type: ignore
    tb = slide.shapes.add_textbox(Inches(0.45), sh - Inches(0.52), sw - Inches(0.9), Inches(0.34))
    tb.name = "EvidenceFooter"
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    r = p.add_run()
    r.text = text
    r.font.size = Pt(8.5)
    r.font.color.rgb = RGBColor(0x66, 0x66, 0x66)
    return tb


def add_visual_note(slide, vis, sw, sh):
    from pptx.util import Inches, Pt  # type: ignore
    from pptx.dml.color import RGBColor  # type: ignore
    ref = str(vis.get("ref") or "")
    caption = str(vis.get("caption") or "")
    note = str(vis.get("note") or "")
    asset = str(vis.get("asset") or "")
    label = " — ".join(x for x in [ref, caption] if x)
    if not label and not note:
        return None
    text = (label + ("\n" + note if note else "")) if label else note
    if asset and not Path(asset).exists():
        text += f"\n[asset not found: {Path(asset).name}]"
    tb = slide.shapes.add_textbox(sw - Inches(5.9), Inches(1.45), Inches(5.4), Inches(4.9))
    tb.name = "VisualNote"
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    r = p.add_run()
    r.text = text
    r.font.size = Pt(14)
    r.font.italic = True
    r.font.color.rgb = RGBColor(0x44, 0x44, 0x44)
    return tb


def add_visual_asset(slide, vis, sw, sh):
    from pptx.util import Inches, Pt  # type: ignore
    from pptx.dml.color import RGBColor  # type: ignore
    asset = str(vis.get("asset") or "")
    if not asset or not Path(asset).exists():
        return None
    try:
        left = sw - Inches(5.9)
        top = Inches(1.45)
        max_w, max_h = Inches(5.4), Inches(4.2)
        pic = slide.shapes.add_picture(asset, left, top, width=max_w)
        if pic.height > max_h:
            try:
                pic.height = max_h
            except Exception:
                pass
        cap = " — ".join(x for x in [str(vis.get("ref") or ""), str(vis.get("caption") or "")] if x)
        if cap:
            tb = slide.shapes.add_textbox(left, Inches(5.75), max_w, Inches(0.5))
            tb.name = "VisualCaption"
            tf = tb.text_frame
            tf.word_wrap = True
            r = tf.paragraphs[0].add_run()
            r.text = cap
            r.font.size = Pt(10)
            r.font.color.rgb = RGBColor(0x55, 0x55, 0x55)
        return pic
    except Exception as exc:  # noqa: BLE001
        print(f"WARN: could not place visual asset {asset}: {type(exc).__name__}: {exc}")
        return None


def footer_text(s):
    ev = s.get("evidence") or []
    locs = []
    for e in ev:
        loc = e.get("locator") or f"{e.get('source_id','')} {e.get('block','')}"
        if loc not in locs:
            locs.append(loc)
    parts = []
    if locs:
        parts.append("Sources: " + "; ".join(locs[:4]))
    strength = str(s.get("strength") or "").lower()
    if strength in STRENGTH_LABEL:
        parts.append("Evidence: " + STRENGTH_LABEL[strength])
    return "  |  ".join(parts)


def notes_text(s, aud):
    parts = [str(s.get("notes") or "").strip()]
    if s.get("evidence"):
        lines = ["[Evidence]"]
        for e in s["evidence"]:
            lines.append(f"- {e.get('source_id','')} {e.get('locator') or e.get('block','')} "
                         f"[{str(e.get('supports','')).lower()}]: \"{truncate(e.get('quote',''), 240)}\"")
        parts.append("\n".join(lines))
    strength = str(s.get("strength") or "").lower()
    if strength:
        parts.append(f"[Strength] {STRENGTH_LABEL.get(strength, strength)}")
    vis = s.get("visual") or {}
    if vis and str(vis.get("kind") or "none").lower() not in ("", "none"):
        vtxt = " ".join(x for x in [str(vis.get("ref") or ""), str(vis.get("caption") or ""), str(vis.get("note") or "")] if x)
        parts.append(f"[Visual] {vtxt}")
    qa = s.get("qa") or []
    if qa:
        parts.append("[Q&A cues] " + " / ".join(f"Q: {q.get('question','')} -> {truncate(q.get('answer',''), 120)}" for q in qa))
    return "\n\n".join(p for p in parts if p)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--plan", default="")
    ap.add_argument("--template", default="")
    ap.add_argument("--starting", default="")
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    work = Path(args.work)
    plan_path = Path(args.plan) if args.plan else work / "plan.json"
    plan = read_json(plan_path, {}) or {}
    if not plan:
        fail(f"plan not found: {plan_path}")
    spec_t = read_json(work / "template_spec.json", {}) or {}
    spec_s = read_json(work / "starting_deck_spec.json", {}) or {}
    template = args.template or (spec_t.get("file") if spec_t else "")
    starting = args.starting or (spec_s.get("file") if spec_s else "")
    out = Path(args.out) if args.out else work / "deck.pptx"
    constraints = plan.get("constraints") or {}
    base_mode = str(constraints.get("base_deck") or ("starting_deck" if starting else "template")).lower()
    if base_mode == "starting_deck" and not (starting and Path(starting).exists()):
        if template and Path(template).exists():
            base_mode = "template"
        else:
            base_mode = "none"
    elif base_mode == "template" and not (template and Path(template).exists()):
        base_mode = "starting_deck" if starting and Path(starting).exists() else "none"

    try:
        from pptx import Presentation  # type: ignore
        from pptx.util import Inches, Pt  # type: ignore
    except Exception as exc:  # noqa: BLE001
        print("BUILD_FAILED: python-pptx is not importable: " + repr(exc))
        print("Try: python3 -m pip install --quiet python-pptx Pillow   (or use the interpreter that has it)")
        print("Then re-run build_deck.py. No PPTX was written.")
        return 2

    warnings = []
    if base_mode == "template":
        prs = Presentation(template)
        xml_slides = prs.slides._sldIdLst
        for sldId in list(xml_slides):
            try:
                rId = sldId.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
                prs.part.drop_rel(rId)
            except Exception:
                pass
            xml_slides.remove(sldId)
        orig_slides, orig_ids = [], []
    elif base_mode == "starting_deck":
        prs = Presentation(starting)
        xml_slides = prs.slides._sldIdLst
        orig_ids = list(xml_slides)
        orig_slides = list(prs.slides)
    else:
        warnings.append("no template or starting deck found: created a blank deck (no master/layout template inherited)")
        prs = Presentation()
        xml_slides = prs.slides._sldIdLst
        orig_slides, orig_ids = [], []

    sw, sh = prs.slide_width, prs.slide_height
    plan_slides = plan.get("slides") or []
    used_orig = set()
    order_ids = []
    report_slides = []
    aud = plan.get("audience") or {}

    for idx, ps in enumerate(plan_slides):
        sid = str(ps.get("id") or f"S{idx+1:02d}")
        kind = str(ps.get("kind") or "other").lower()
        reuse = ps.get("source_slide") if base_mode == "starting_deck" else None
        slide = None
        layout_name = ""
        reused = False
        removed_old_text = 0
        if reuse and isinstance(reuse, int) and 1 <= reuse <= len(orig_slides) and reuse not in used_orig:
            slide = orig_slides[reuse - 1]
            order_ids.append(orig_ids[reuse - 1])
            used_orig.add(reuse)
            layout_name = slide.slide_layout.name
            reused = True
            # drop stale non-placeholder text boxes (old content), keep design/pictures
            for shp in list(slide.shapes):
                try:
                    if shp == get_title_ph(slide):
                        continue
                    if shp.has_text_frame and shp.text_frame.text.strip() and not shp.is_placeholder:
                        shp._element.getparent().remove(shp._element)
                        removed_old_text += 1
                except Exception:
                    continue
        else:
            layout = choose_layout(prs, ps, spec_t)
            if layout is None:
                fail("no slide layouts available in template")
            slide = prs.slides.add_slide(layout)
            order_ids.append(xml_slides[-1])
            layout_name = layout.name
            if str(ps.get("layout") or "") and str(ps.get("layout")).lower() not in layout_name.lower():
                warnings.append(f"slide {sid}: requested layout {ps.get('layout')!r} not found, used {layout_name!r}")

        # title
        tph = get_title_ph(slide)
        if tph is not None:
            set_title(tph, str(ps.get("title") or ps.get("claim") or ""))
        else:
            tb = slide.shapes.add_textbox(Inches(0.5), Inches(0.3), sw - Inches(1.0), Inches(0.9))
            tb.name = "PlanTitle"
            tf = tb.text_frame
            tf.word_wrap = True
            r = tf.paragraphs[0].add_run()
            r.text = str(ps.get("title") or "")
            r.font.bold = True
            r.font.size = Pt(28)
            warnings.append(f"slide {sid}: layout {layout_name!r} has no title placeholder; used a text box")

        claim = str(ps.get("claim") or "").strip()
        bullets = [str(b) for b in (ps.get("bullets") or [])]
        # subtitle placeholder (title slides) -> plan.subtitle / audience / duration
        if kind == "title":
            for ph in slide.placeholders:
                try:
                    t = str(ph.placeholder_format.type)
                except Exception:
                    continue
                if "SUBTITLE" in t:
                    sub = str(ps.get("subtitle") or f"{aud.get('who','')} · {constraints.get('duration_min','')} min")
                    ph.text_frame.text = sub
        bph = get_body_ph(slide)
        vkind_now = str((ps.get("visual") or {}).get("kind") or "none").lower()
        has_visual = vkind_now in ("figure", "table", "diagram")
        fsize = (20, 16) if len(bullets) <= 4 else (19, 14)
        if has_visual:
            fsize = (18, 14)
        if bph is not None and kind != "title":
            if has_visual:
                # keep the right column free for the figure/table/caption box
                try:
                    new_w = max(Inches(5.6), sw - Inches(6.4))
                    old_h = bph.height if bph.height is not None else Inches(4.6)
                    if bph.width and bph.width > new_w:
                        bph.width = new_w
                        bph.height = old_h
                except Exception:
                    pass
            fill_body(bph, claim, bullets, fsize)
        elif kind != "title":
            if claim or bullets:
                # keep right side free when a visual is present
                tb = add_body_textbox(slide, claim, bullets, fsize)
                if has_visual:
                    try:
                        tb.width = max(Inches(5.6), sw - Inches(6.4))
                    except Exception:
                        pass

        # visual
        if kind != "title":
            vis = ps.get("visual") or {}
            vkind = str(vis.get("kind") or "none").lower()
            if vkind in ("figure", "table", "diagram"):
                if vis.get("asset") and Path(str(vis["asset"])).exists():
                    add_visual_asset(slide, vis, sw, sh)
                else:
                    add_visual_note(slide, vis, sw, sh)

        # footer + notes
        ft = footer_text(ps)
        if ft:
            add_footer(slide, ft, sw, sh)
        try:
            slide.notes_slide.notes_text_frame.text = notes_text(ps, aud)
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"slide {sid}: could not set speaker notes: {type(exc).__name__}: {exc}")

        report_slides.append({
            "id": sid, "title": str(ps.get("title") or ""), "kind": kind,
            "layout": layout_name, "reused_source_slide": reuse if reused else None,
            "replaced_old_text_shapes": removed_old_text,
            "shape_count": len(slide.shapes), "has_notes": True,
            "footer": ft, "time_sec": ps.get("time_sec"),
        })

    # drop unused original slides (starting-deck mode)
    if base_mode == "starting_deck":
        keep = set(order_ids)
        for oid in orig_ids:
            if oid not in keep:
                try:
                    rId = oid.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
                    prs.part.drop_rel(rId)
                except Exception:
                    pass
                xml_slides.remove(oid)

    # reorder to plan order
    for el in list(xml_slides):
        xml_slides.remove(el)
    for el in order_ids:
        xml_slides.append(el)

    out.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out))
    report = {
        "ok": True,
        "built_at": __import__("datetime").datetime.utcnow().isoformat() + "Z",
        "file": str(out), "sha256": sha256_file(out), "bytes": out.stat().st_size,
        "base_deck": base_mode, "template": template if base_mode == "template" else None,
        "starting_deck": starting if base_mode == "starting_deck" else None,
        "slide_count": len(plan_slides),
        "slide_size_in": [round(sw / 914400, 2), round(sh / 914400, 2)],
        "slides": report_slides, "warnings": warnings,
    }
    write_json(work / "build_report.json", report)
    print(f"RESULT: PASS built {len(plan_slides)} slides -> {out} "
          f"({out.stat().st_size} bytes, base={base_mode}, layouts={len(set(s['layout'] for s in report_slides))})")
    if warnings:
        print(f"WARNINGS ({len(warnings)}):")
        for w in warnings[:12]:
            print("  -", w)
    return 0


if __name__ == "__main__":
    sys.exit(main())
