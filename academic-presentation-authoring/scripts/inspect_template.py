#!/usr/bin/env python3
"""Inspect the template and starting deck: masters, layouts, placeholders, slides, notes.

Usage:
    python3 scripts/inspect_template.py --work /app/work [--json out.json]

Prints layout names (choose deck_plan.slides[].layout from these), placeholder
types/indices per layout, slide size, and the starting deck's current slides
(layout + title + text) so plan.mode=adapt can reuse/edit them.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from common import load_json, normalize_space

try:
    from pptx import Presentation
except ImportError as exc:  # noqa: BLE001
    raise SystemExit("ERROR: python-pptx is required for inspect_template.py: " + str(exc)) from None


def describe(path: Path) -> dict:
    prs = Presentation(str(path))
    out = {"path": str(path), "slide_size_emu": [int(prs.slide_width), int(prs.slide_height)],
           "slide_size_in": [round(prs.slide_width / 914400, 2),
                             round(prs.slide_height / 914400, 2)],
           "masters": [], "slides": []}
    for mi, master in enumerate(prs.slide_masters, 1):
        m = {"master": mi, "name": master.name, "layouts": []}
        for li, lay in enumerate(master.slide_layouts, 1):
            m["layouts"].append({
                "layout_index": li, "name": lay.name,
                "placeholders": [{"idx": ph.placeholder_format.idx,
                                  "type": str(ph.placeholder_format.type),
                                  "name": ph.name} for ph in lay.placeholders],
            })
        out["masters"].append(m)
    for si, slide in enumerate(prs.slides, 1):
        texts = []
        title = ""
        for shp in slide.shapes:
            if shp.has_text_frame and normalize_space(shp.text_frame.text):
                texts.append({"shape": shp.name, "text": normalize_space(
                    shp.text_frame.text)[:400]})
                if not title and ("title" in shp.name.lower() or
                                  (shp.is_placeholder and str(shp.placeholder_format.type)
                                   .lower().find("title") >= 0)):
                    title = normalize_space(shp.text_frame.text)[:200]
        notes = ""
        if slide.has_notes_slide:
            notes = normalize_space(slide.notes_slide.notes_text_frame.text)[:300]
        out["slides"].append({"slide_no": si, "layout": slide.slide_layout.name,
                              "title": title, "texts": texts[:8], "notes": notes})
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--json", default="")
    a = ap.parse_args()
    brief = load_json(Path(a.work) / "case_brief.json", {}) or {}
    result = {}
    for role in ("template", "starting_deck"):
        p = brief.get(role, "")
        if not p or not Path(p).is_file():
            print(f"{role.upper()}: (none)")
            continue
        info = describe(Path(p))
        result[role] = info
        print(f"== {role.upper()}: {p} | size={info['slide_size_in']} in ==")
        for m in info["masters"]:
            for lay in m["layouts"]:
                phs = ", ".join(f"{x['type']}#{x['idx']}" for x in lay["placeholders"])
                print(f"  layout[{m['master']}.{lay['layout_index']}] {lay['name']!r} :: {phs}")
        for s in info["slides"]:
            print(f"  slide {s['slide_no']} layout={s['layout']!r} title={s['title'][:80]!r}")
            for t in s["texts"][:4]:
                print(f"     - {t['shape']}: {t['text'][:100]}")
            if s["notes"]:
                print(f"     notes: {s['notes'][:80]}")
    if a.json:
        Path(a.json).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                                encoding="utf-8")
        print("written:", a.json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
