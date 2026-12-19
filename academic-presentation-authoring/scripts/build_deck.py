#!/usr/bin/env python3
"""Build an editable PPTX from deck_plan.json using the professor's template master/layouts.

Usage:
    python3 scripts/build_deck.py --work /app/work --output /app/output

Modes (deck_plan.mode):
  new   - start from the template (all template sample slides removed), add one slide per
          plan slide using the named layout (fuzzy matched), fill title/body/subtitle,
          add speaker notes and a SourceFooter with citations + uncertainty.
  adapt - start from the existing starting deck (preserving its master/layouts), edit the
          existing slides in place when the layout fits, recreate a slide when the plan
          asks for a different layout, append new slides for extra plan slides, delete
          leftovers, and reorder to match the plan.

Requires python-pptx (probe_env reports it). Writes build_state.json + change_log.json.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

from common import load_json, normalize_space, now_iso, save_json

try:
    from pptx import Presentation
    from pptx.util import Inches, Pt
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import PP_PLACEHOLDER
except ImportError as exc:  # noqa: BLE001
    raise SystemExit("ERROR: python-pptx is required for build_deck.py (" + str(exc) + "); "
                     "install python-pptx or use a runtime that provides it") from None

from validate_deck import match_layout, validate_plan

GRAY = RGBColor(0x5A, 0x5A, 0x5A)
BODY_TYPES = {PP_PLACEHOLDER.BODY, PP_PLACEHOLDER.OBJECT}


def placeholder_kind(ph):
    t = ph.placeholder_format.type
    if t in (PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.CENTER_TITLE):
        return "title"
    if t == PP_PLACEHOLDER.SUBTITLE:
        return "subtitle"
    if t in BODY_TYPES:
        return "body"
    if t in (PP_PLACEHOLDER.DATE, PP_PLACEHOLDER.FOOTER, PP_PLACEHOLDER.SLIDE_NUMBER):
        return "meta"
    # vertical text / content placeholders behave like body
    if "TEXT" in str(t) or "CONTENT" in str(t):
        return "body"
    return "other"


def slide_placeholders(slide):
    out = []
    for ph in slide.placeholders:
        out.append((ph, placeholder_kind(ph)))
    return out


def set_text(tf, lines, size=None, bold=False, color=None):
    tf.clear()
    lines = [str(x) for x in (lines or [""])]
    if not lines:
        lines = [""]
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = line
        p.level = 0
        for r in p.runs:
            if size:
                r.font.size = Pt(size)
            if bold:
                r.font.bold = True
            if color is not None:
                r.font.color.rgb = color
    return tf


def body_size(n):
    if n <= 3:
        return 21
    if n <= 5:
        return 18
    if n <= 7:
        return 16
    return 14


def title_size(t):
    n = len(t or "")
    if n > 70:
        return 24
    if n > 45:
        return 28
    return None


def add_textbox(slide, left, top, width, height, lines, size=18, bold=False,
                color=None, name=""):
    box = slide.shapes.add_textbox(left, top, width, height)
    if name:
        box.name = name
    tf = box.text_frame
    tf.word_wrap = True
    set_text(tf, lines, size=size, bold=bold, color=color)
    return box


def remove_shape(shape):
    el = shape._element
    el.getparent().remove(el)


def fill_title(slide, text, slide_w, title_size_override=None):
    phs = slide_placeholders(slide)
    title_ph = next((ph for ph, k in phs if k == "title"), None)
    size = title_size_override or title_size(text)
    if title_ph is not None:
        set_text(title_ph.text_frame, [text], size=size)
        return title_ph
    box = add_textbox(slide, Inches(0.6), Inches(0.35), slide_w - Inches(1.2), Inches(0.9),
                      [text], size=size or 30, bold=True, name="TitleBox")
    return box


def fill_subtitle(slide, text, slide_w, slide_h):
    if not normalize_space(text):
        return None
    phs = slide_placeholders(slide)
    sub = next((ph for ph, k in phs if k == "subtitle"), None)
    if sub is not None:
        set_text(sub.text_frame, [text], size=20)
        return sub
    return add_textbox(slide, Inches(0.8), slide_h - Inches(2.2), slide_w - Inches(1.6),
                       Inches(1.1), [text], size=20, name="SubtitleBox")


def fill_body(slide, bullets, slide_w, slide_h, size=None):
    if not bullets:
        return None
    phs = slide_placeholders(slide)
    bodies = sorted([ph for ph, k in phs if k == "body"], key=lambda x: x.placeholder_format.idx)
    lines = [str(b) for b in bullets]
    if bodies:
        ph = bodies[0]
        set_text(ph.text_frame, lines, size=size or body_size(len(lines)))
        return ph
    return add_textbox(slide, Inches(0.7), Inches(1.45), slide_w - Inches(1.4),
                       slide_h - Inches(2.3), lines, size=size or body_size(len(lines)),
                       name="BodyBox")


def fill_two_content(slide, left, right, slide_w, slide_h):
    phs = slide_placeholders(slide)
    bodies = sorted([ph for ph, k in phs if k == "body"], key=lambda x: x.placeholder_format.idx)
    if len(bodies) >= 2:
        set_text(bodies[0].text_frame, left or [""], size=body_size(max(len(left), len(right), 1)))
        set_text(bodies[1].text_frame, right or [""], size=body_size(max(len(left), len(right), 1)))
        return bodies[:2]
    # one content area: stack both groups with separators
    combined = list(left or []) + ([""] if left and right else []) + list(right or [])
    fill_body(slide, combined, slide_w, slide_h)
    return []


def remove_empty_body_placeholders(slide, keep_ids=()):
    removed = 0
    for ph, kind in slide_placeholders(slide):
        if kind != "body":
            continue
        if id(ph) in keep_ids or ph.placeholder_format.idx in keep_ids:
            continue
        if ph.has_text_frame and not normalize_space(ph.text_frame.text):
            remove_shape(ph)
            removed += 1
    return removed


def footer_text(slide_plan, total, idx):
    parts = []
    evidence = slide_plan.get("evidence") or []
    if evidence:
        refs = []
        for e in evidence:
            loc = e.get("locator") or {}
            lt = str(loc.get("type", "")).lower()
            lv = loc.get("value", "")
            refs.append(f"{e.get('source_id','')} " + (f"p.{lv}" if lt == "page" else str(lv)))
        parts.append("来源: " + " | ".join(dict.fromkeys(refs)))
    unc = normalize_space(slide_plan.get("uncertainty"))
    if unc:
        parts.append("不确定: " + unc)
    parts.append(f"{idx}/{total}")
    return "   ｜   ".join(parts)


def add_footer(slide, text, slide_w, slide_h):
    for shp in slide.shapes:
        if shp.name == "SourceFooter" and shp.has_text_frame:
            set_text(shp.text_frame, [text], size=9, color=GRAY)
            return shp
    box = add_textbox(slide, Inches(0.45), slide_h - Inches(0.52), slide_w - Inches(0.9),
                      Inches(0.4), [text], size=9, color=GRAY, name="SourceFooter")
    box.text_frame.word_wrap = True
    return box


def get_layouts(prs):
    out = {}
    for master in prs.slide_masters:
        for lay in master.slide_layouts:
            out.setdefault(lay.name, lay)
    return out


def delete_slide(prs, sldId):
    try:
        rId = sldId.rId
        prs.part.drop_rel(rId)
    except Exception:  # noqa: BLE001
        pass
    prs.slides._sldIdLst.remove(sldId)


def default_layout(layouts, kind="content"):
    keys = {
        "title": [r"^title slide$", r"title.*slide", r"标题"],
        "content": [r"^title and content$", r"title and content", r"content", r"正文",
                    r"标题和内容"],
        "two": [r"^two content$", r"two content", r"两栏", r"两内容"],
        "section": [r"section", r"节"],
        "title_only": [r"^title only$", r"title only", r"仅标题"],
    }.get(kind, [r"content"])
    for pat in keys:
        for name in layouts:
            if re.search(pat, name, re.I):
                return name
    return next(iter(layouts), "")


def build(work: Path, out: Path) -> int:
    brief = load_json(work / "case_brief.json") or {}
    plan = load_json(work / "deck_plan.json")
    if not plan:
        print("ERROR: deck_plan.json missing")
        return 1
    res = validate_plan(work)
    if not res["ok"]:
        print("PLAN VALIDATION FAILED:")
        for e in res["errors"]:
            print(" -", e)
        return 1

    from validate_deck import deck_filename
    deck_name = deck_filename(work)
    out.mkdir(parents=True, exist_ok=True)
    mode = plan.get("mode", "new")
    template = Path(brief.get("template_path", "")) if brief.get("template_path") else None
    starting = Path(brief.get("starting_deck", "")) if brief.get("starting_deck") else None
    base = starting if (mode == "adapt" and starting and starting.is_file()) else template
    if base is None or not Path(base).is_file():
        print("ERROR: neither template nor starting deck found under /input")
        return 1
    prs = Presentation(str(base))
    layouts = get_layouts(prs)
    slide_w, slide_h = prs.slide_width, prs.slide_height
    change_log = {"generated_at": now_iso(), "mode": mode, "base": str(base),
                  "template": str(template or ""), "starting_deck": str(starting or ""),
                  "deleted_starting_slides": [], "reused_slides": [], "created_slides": [],
                  "recreated_slides": [], "removed_empty_placeholders": 0, "notes": []}

    if mode == "adapt" and base == starting:
        existing = list(prs.slides)
        sldIds = list(prs.slides._sldIdLst)
        existing_pairs = list(zip(existing, sldIds))
    else:
        # remove every template sample slide
        for sldId in list(prs.slides._sldIdLst):
            delete_slide(prs, sldId)
        existing_pairs = []

    slides_plan = plan.get("slides", [])
    chosen_ids = []
    build_slides = []
    for i, sp in enumerate(slides_plan):
        requested = sp.get("layout", "") or ""
        if str(requested).startswith("starting:"):
            requested = ""
        existing_slide = existing_pairs[i][0] if i < len(existing_pairs) else None
        existing_id = existing_pairs[i][1] if i < len(existing_pairs) else None
        if i < len(existing_pairs):
            ex_name = existing_slide.slide_layout.name
            desired = match_layout(requested, layouts) if requested else ex_name
            if desired and desired == ex_name:
                slide = existing_slide
                chosen_ids.append(existing_id)
                change_log["reused_slides"].append({"slide_no": sp.get("slide_no", i + 1),
                                                    "layout": ex_name})
                created = False
            else:
                # layout differs: recreate this slide with the requested layout
                delete_slide(prs, existing_id)
                lay = layouts.get(desired) or layouts.get(ex_name)
                slide = prs.slides.add_slide(lay)
                chosen_ids.append(list(prs.slides._sldIdLst)[-1])
                change_log["recreated_slides"].append(
                    {"slide_no": sp.get("slide_no", i + 1), "from": ex_name, "to": lay.name})
                created = True
        else:
            if not requested:
                requested = default_layout(layouts, "content")
            desired = match_layout(requested, layouts) or default_layout(layouts, "content")
            lay = layouts.get(desired) or next(iter(layouts.values()))
            slide = prs.slides.add_slide(lay)
            chosen_ids.append(list(prs.slides._sldIdLst)[-1])
            change_log["created_slides"].append({"slide_no": sp.get("slide_no", i + 1),
                                                 "layout": lay.name})
            created = True

        # fill placeholders
        fill_title(slide, sp.get("title", ""), slide_w)
        if sp.get("subtitle"):
            fill_subtitle(slide, sp.get("subtitle"), slide_w, slide_h)
        keep = []
        if sp.get("left_bullets") or sp.get("right_bullets"):
            phs = fill_two_content(slide, sp.get("left_bullets") or [],
                                   sp.get("right_bullets") or [], slide_w, slide_h)
            keep = [getattr(p, "placeholder_format", None) for p in (phs or [])]
            keep = [p.idx for p in keep if p is not None]
        elif sp.get("bullets"):
            ph = fill_body(slide, sp.get("bullets"), slide_w, slide_h)
            if ph is not None and hasattr(ph, "placeholder_format"):
                keep = [ph.placeholder_format.idx]
        change_log["removed_empty_placeholders"] += remove_empty_body_placeholders(slide, keep)
        # footer
        ftxt = footer_text(sp, len(slides_plan), i + 1)
        add_footer(slide, ftxt, slide_w, slide_h)
        # notes
        slide.notes_slide.notes_text_frame.text = sp.get("notes", "")
        build_slides.append({
            "slide_no": sp.get("slide_no", i + 1), "role": sp.get("role"),
            "title": sp.get("title"), "layout": slide.slide_layout.name,
            "created": created, "evidence": len(sp.get("evidence") or []),
            "notes_chars": len(sp.get("notes") or ""),
            "has_uncertainty": bool(normalize_space(sp.get("uncertainty"))),
        })

    # delete leftover existing slides
    used_ids = set(id(x) for x in chosen_ids)
    for _, sid in existing_pairs:
        if id(sid) not in used_ids and sid.getparent() is not None:
            change_log["deleted_starting_slides"].append(
                {"rId": getattr(sid, "rId", ""), "reason": "plan has fewer slides"})
            delete_slide(prs, sid)

    # reorder slides to plan order
    sldIdLst = prs.slides._sldIdLst
    for el in list(sldIdLst):
        sldIdLst.remove(el)
    for el in chosen_ids:
        sldIdLst.append(el)

    deck_path = out / deck_name
    prs.save(str(deck_path))

    state = {
        "generated_at": now_iso(), "deck_filename": deck_name, "deck": str(deck_path),
        "mode": mode, "base": str(base), "slide_size": {"width": int(slide_w),
                                                        "height": int(slide_h)},
        "slide_count": len(build_slides), "slides": build_slides,
        "layouts_available": sorted(layouts.keys()),
    }
    save_json(work / "build_state.json", state)
    save_json(work / "change_log.json", change_log)
    print("BUILD:", "OK" if deck_path.is_file() else "FAILED", "| mode:", mode,
          "| slides:", len(build_slides), "| deck:", deck_path, f"({deck_path.stat().st_size} bytes)")
    print("change_log:", {k: v for k, v in change_log.items()
                          if k in ("reused_slides", "created_slides", "recreated_slides",
                                   "deleted_starting_slides", "removed_empty_placeholders")})
    return 0 if deck_path.is_file() else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    a = ap.parse_args()
    return build(Path(a.work), Path(a.output))


if __name__ == "__main__":
    raise SystemExit(main())
