#!/usr/bin/env python3
"""Analyze a PPTX template / starting deck: size, layouts, placeholders, theme, slides.

Usage:
  python3 analyze_template.py --work /app/work --role template /input/template.pptx
  python3 analyze_template.py --work /app/work --role starting_deck /input/deck.pptx

Writes <work>/template_spec.json or <work>/starting_deck_spec.json (and appends
to <work>/deck_specs.json). Requires python-pptx for full geometry; without it
a zip-XML fallback still lists slide count and slide text.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from skilllib import (  # noqa: E402
    extract_pptx_text, read_json, sha256_file, truncate, write_json,
)

NS = {
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
}


def theme_info(path: Path):
    info = {"fonts_major": None, "fonts_minor": None, "colors": {}, "route": "zip-xml"}
    try:
        with zipfile.ZipFile(str(path)) as zf:
            names = [n for n in zf.namelist() if re.match(r"ppt/theme/theme\d+\.xml$", n)]
            if not names:
                return info
            root = ET.fromstring(zf.read(sorted(names)[0]))
        fs = root.find(".//a:fontScheme", NS)
        if fs is not None:
            maj = fs.find("a:majorFont/a:latin", NS)
            mino = fs.find("a:minorFont/a:latin", NS)
            maj_ea = fs.find("a:majorFont/a:ea", NS)
            info["fonts_major"] = (maj.get("typeface") if maj is not None else None) or \
                                  (maj_ea.get("typeface") if maj_ea is not None else None)
            info["fonts_minor"] = mino.get("typeface") if mino is not None else None
        cs = root.find(".//a:clrScheme", NS)
        if cs is not None:
            for child in list(cs):
                tag = child.tag.split("}")[-1]
                v = None
                for sub in list(child):
                    v = sub.get("val") or sub.get("lastClr")
                if v:
                    info["colors"][tag] = v
    except Exception as exc:  # noqa: BLE001
        info["error"] = f"{type(exc).__name__}: {exc}"
    return info


def analyze_with_pptx(path: Path):
    from pptx import Presentation  # type: ignore
    from pptx.util import Emu  # type: ignore

    prs = Presentation(str(path))
    spec = {
        "file": str(path),
        "sha256": sha256_file(path)[:16],
        "route": "python-pptx",
        "slide_size": {
            "width_emu": int(prs.slide_width), "height_emu": int(prs.slide_height),
            "width_in": round(int(prs.slide_width) / 914400, 3),
            "height_in": round(int(prs.slide_height) / 914400, 3),
            "ratio": "16:9" if abs(int(prs.slide_width) / max(1, int(prs.slide_height)) - 16 / 9) < 0.05
            else "4:3" if abs(int(prs.slide_width) / max(1, int(prs.slide_height)) - 4 / 3) < 0.05 else "custom",
        },
        "masters": [],
        "layouts": [],
        "existing_slides": [],
        "placeholder_types": {},
    }
    for mi, master in enumerate(prs.slide_masters):
        shapes = []
        for sh in master.shapes:
            shapes.append({"name": sh.name, "shape_type": str(sh.shape_type),
                           "has_text": bool(sh.has_text_frame and sh.text_frame.text.strip())})
        spec["masters"].append({"index": mi, "name": getattr(master, "name", f"master{mi}"),
                                "shapes": shapes[:30]})
    for li, layout in enumerate(prs.slide_layouts):
        phs = []
        for ph in layout.placeholders:
            try:
                ptype = str(ph.placeholder_format.type)
                idx = int(ph.placeholder_format.idx)
            except Exception:
                ptype, idx = "UNKNOWN", -1
            phs.append({
                "idx": idx, "type": ptype, "name": ph.name,
                "x": round(ph.left / 914400, 2) if ph.left is not None else None,
                "y": round(ph.top / 914400, 2) if ph.top is not None else None,
                "w": round(ph.width / 914400, 2) if ph.width is not None else None,
                "h": round(ph.height / 914400, 2) if ph.height is not None else None,
            })
            spec["placeholder_types"][ptype] = spec["placeholder_types"].get(ptype, 0) + 1
        spec["layouts"].append({"index": li, "name": layout.name, "placeholders": phs,
                                "has_title": any("TITLE" in p["type"] for p in phs)})
    for si, slide in enumerate(prs.slides):
        texts = []
        for sh in slide.shapes:
            if sh.has_text_frame and sh.text_frame.text.strip():
                texts.append({"name": sh.name, "text": truncate(sh.text_frame.text, 500)})
        notes = ""
        try:
            if slide.has_notes_slide:
                notes = slide.notes_slide.notes_text_frame.text if slide.notes_slide.notes_text_frame else ""
        except Exception:
            pass
        spec["existing_slides"].append({
            "index": si + 1,
            "layout": slide.slide_layout.name,
            "texts": texts,
            "notes": truncate(notes, 800),
            "shape_count": len(slide.shapes),
            "has_pictures": any(str(sh.shape_type).startswith("PICTURE") for sh in slide.shapes),
            "has_tables": any(getattr(sh, "has_table", False) for sh in slide.shapes),
        })
    spec["slide_count"] = len(prs.slides)
    return spec


def analyze_fallback(path: Path):
    items = extract_pptx_text(path)
    slides = [{"index": no, "text": truncate(t, 1200)} for no, t in items if isinstance(no, int)]
    return {
        "file": str(path), "sha256": sha256_file(path)[:16], "route": "zip-xml-fallback",
        "note": "python-pptx unavailable: layout/placeholder geometry not extracted; inspect the deck visually if needed.",
        "existing_slides": slides, "slide_count": len(slides),
        "texts_by_part": {str(no): truncate(t, 600) for no, t in items},
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--role", default="template", choices=["template", "starting_deck", "other"])
    args = ap.parse_args()
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    specs = read_json(work / "deck_specs.json", {}) or {}
    for f in args.files:
        p = Path(f)
        if not p.exists():
            print(f"MISSING: {p}")
            continue
        try:
            spec = analyze_with_pptx(p)
        except Exception as exc:  # noqa: BLE001
            spec = analyze_fallback(p)
            spec["pptx_error"] = f"{type(exc).__name__}: {exc}"
        spec.update({"role": args.role, "name": p.name, "theme": theme_info(p)})
        out_name = "template_spec.json" if args.role == "template" else (
            "starting_deck_spec.json" if args.role == "starting_deck" else f"deck_spec_{p.stem}.json")
        write_json(work / out_name, spec)
        specs[args.role] = {"file": str(p), "out": out_name}
        print(f"{args.role.upper()}: {p.name} | route={spec['route']} | slides={spec.get('slide_count')} "
              f"| layouts={len(spec.get('layouts', []))} | size={spec.get('slide_size', {}).get('ratio')}")
        if spec.get("layouts"):
            print("  LAYOUTS:", [f"{l['index']}:{l['name']}" for l in spec["layouts"]][:14])
            print("  PLACEHOLDERS:", sorted(spec.get("placeholder_types", {}).keys())[:12])
        if spec.get("existing_slides"):
            print("  EXISTING SLIDES:", [(s["index"], truncate(" / ".join(t["text"] for t in s.get("texts", [])), 60))
                                         for s in spec["existing_slides"][:10]])
        if spec.get("theme"):
            print("  THEME FONTS:", spec["theme"].get("fonts_major"), "/", spec["theme"].get("fonts_minor"))
    write_json(work / "deck_specs.json", specs)
    return 0


if __name__ == "__main__":
    sys.exit(main())
