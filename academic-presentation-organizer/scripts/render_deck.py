#!/usr/bin/env python3
"""Render the built deck to inspection previews.

Route priority:
  1. LibreOffice (soffice) -> PDF -> PNG (pdftoppm or PyMuPDF)
  2. Pillow object preview: draw the actual slide shapes/text/fonts/colors to PNG
  3. HTML preview (textarea of slide text) when neither is available
Also estimates text overflow per shape (geometry-based) so the agent can fix
overloaded slides before delivery.

Usage: python3 render_deck.py --work /app/work [--deck work/deck.pptx] [--preview-dir work/preview]
Writes <work>/render_report.json.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from skilllib import extract_pptx_text, read_json, truncate, write_json  # noqa: E402


def find_font(env, bold=False, cjk=False):
    cands = []
    if cjk:
        cands += env.get("fonts", {}).get("cjk", [])
    cands += env.get("fonts", {}).get("sans", []) + env.get("fonts", {}).get("serif", [])
    if bold:
        cands = [c for c in cands if "bold" in c.lower()] + cands
    cands = [c for c in cands if Path(c).exists()]
    return cands[0] if cands else None


def emu_to_px(v, scale):
    return int(round((v or 0) * scale))


def approx_text_height(text, font_px, box_w_px):
    lines = 0
    for para in str(text or "").split("\n"):
        if not para.strip():
            lines += 1
            continue
        # width estimate: CJK 1.0*font, latin 0.55*font
        w = 0.0
        for ch in para:
            w += (1.02 if ord(ch) > 0x2E80 else 0.56) * font_px
        lines += max(1, int(w / max(1, box_w_px - 8)) + 1)
    return lines * font_px * 1.22 + 8


def shape_color(sh, default=(30, 30, 30)):
    try:
        c = sh.fill.fore_color
        if c.type is not None and c.rgb is not None:
            rgb = c.rgb
            return (rgb[0], rgb[1], rgb[2])
    except Exception:
        pass
    return None


def run_color(run, default=(30, 30, 30)):
    try:
        c = run.font.color
        if c is not None and c.rgb is not None:
            rgb = c.rgb
            return (rgb[0], rgb[1], rgb[2])
    except Exception:
        pass
    return default


def pillow_preview(src, preview_dir, env):
    from PIL import Image, ImageDraw, ImageFont  # type: ignore
    from pptx import Presentation  # type: ignore

    prs = Presentation(str(src))
    W = 1600
    scale = W / float(prs.slide_width)
    H = int(round(prs.slide_height * scale))
    font_path = find_font(env)
    font_cjk = find_font(env, cjk=True)
    warnings = []
    images = []

    def get_font(px, bold=False, cjk=False):
        fp = (font_cjk if cjk else None) or font_path
        if not fp:
            return ImageFont.load_default()
        try:
            return ImageFont.truetype(fp, max(6, int(px)))
        except Exception:
            try:
                return ImageFont.load_default()
            except Exception:
                return ImageFont.load_default()

    for idx, slide in enumerate(prs.slides):
        img = Image.new("RGB", (W, H), (255, 255, 255))
        dr = ImageDraw.Draw(img)
        for sh in slide.shapes:
            try:
                x, y = emu_to_px(sh.left, scale), emu_to_px(sh.top, scale)
                w = emu_to_px(sh.width, scale) if sh.width else 0
                h = emu_to_px(sh.height, scale) if sh.height else max(1, H - y)
            except Exception:
                continue
            if w <= 0 or h <= 0:
                continue
            # picture
            try:
                if str(sh.shape_type).startswith("PICTURE"):
                    from io import BytesIO
                    im = Image.open(BytesIO(sh.image.blob)).convert("RGB")
                    im = im.resize((max(1, w), max(1, h)))
                    img.paste(im, (x, y))
                    continue
            except Exception:
                pass
            # table
            try:
                if getattr(sh, "has_table", False) and sh.has_table:
                    tbl = sh.table
                    rows, cols = len(tbl.rows), len(tbl.columns)
                    cw = max(1, w // max(1, cols))
                    rh = max(1, h // max(1, rows))
                    for ri, row in enumerate(tbl.rows):
                        for ci in range(cols):
                            cell = row.cells[ci]
                            dr.rectangle([x + ci * cw, y + ri * rh, x + (ci + 1) * cw, y + (ri + 1) * rh],
                                         outline=(120, 120, 120), width=1)
                            txt = str(cell.text or "")
                            try:
                                f = get_font(max(8, min(16, rh // 3)), cjk=any(ord(c) > 0x2E80 for c in txt))
                                dr.text((x + ci * cw + 3, y + ri * rh + 2), txt[:40], fill=(20, 20, 20), font=f)
                            except Exception:
                                pass
                    continue
            except Exception:
                pass
            # fill
            fill = shape_color(sh)
            if fill:
                dr.rectangle([x, y, x + w, y + h], fill=fill)
            if not getattr(sh, "has_text_frame", False) or not sh.text_frame.text.strip():
                continue
            tf = sh.text_frame
            # available height for overflow check
            cursor_y = y + 6
            any_cjk = any(ord(c) > 0x2E80 for c in tf.text)
            est_total = 0.0
            for pi, para in enumerate(tf.paragraphs):
                txt = "".join(r.text for r in para.runs) or para.text or ""
                if not txt.strip():
                    cursor_y += 6
                    continue
                runs = para.runs or [None]
                sizes = []
                for r in runs:
                    try:
                        sizes.append(r.font.size.pt if r and r.font.size else None)
                    except Exception:
                        sizes.append(None)
                pt = next((s for s in sizes if s), 20 if pi == 0 else 16)
                is_title = sh.is_placeholder and _is_title(sh)
                if is_title:
                    pt = max(pt, 28)
                px = max(7, int(pt * scale * 12700))
                bold = bool(runs and runs[0] is not None and getattr(runs[0].font, "bold", False)) or is_title or pi == 0
                base_rgb = (20, 20, 20)
                if runs and runs[0] is not None:
                    base_rgb = run_color(runs[0])
                f = get_font(px, bold=bold, cjk=any(ord(c) > 0x2E80 for c in txt))
                # wrap
                maxw = max(10, w - 10)
                words = re.findall(r"[\u4e00-\u9fff]|[^\s\u4e00-\u9fff]+|\s+", txt)
                lines, cur = [], ""
                for wd in words:
                    trial = cur + wd
                    try:
                        tw = dr.textlength(trial, font=f)
                    except Exception:
                        tw = len(trial) * px * 0.55
                    if tw > maxw and cur:
                        lines.append(cur)
                        cur = wd
                    else:
                        cur = trial
                if cur:
                    lines.append(cur)
                prefix = ""
                if (not sh.is_placeholder) and pi > 0 and not txt.lstrip().startswith(("•", "-", "–")):
                    pass
                for ln in lines:
                    try:
                        tw = dr.textlength(prefix + ln, font=f)
                    except Exception:
                        tw = 0
                    dr.text((x + 6, cursor_y), prefix + ln, fill=base_rgb, font=f)
                    cursor_y += int(px * 1.22)
                    est_total += px * 1.22
            need = approx_text_height(tf.text, max(10, int(12 * scale * 12700)), w)
            if est_total > h * 1.12 and h > 0:
                warnings.append({"slide": idx + 1, "shape": sh.name,
                                 "estimated_text_px": int(est_total), "shape_height_px": h,
                                 "text": truncate(tf.text, 80)})
        out = Path(preview_dir) / f"slide-{idx + 1:02d}.png"
        img.save(out)
        images.append({"slide": idx + 1, "file": str(out)})
    return images, warnings, font_path


def _is_title(sh):
    try:
        t = str(sh.placeholder_format.type)
        return "TITLE" in t
    except Exception:
        return False


def lo_render(pptx, preview_dir, env):
    soffice = env.get("tools", {}).get("soffice") or env.get("tools", {}).get("libreoffice")
    if not soffice:
        return None
    preview_dir = Path(preview_dir)
    pdf = None
    try:
        r = subprocess.run([soffice, "--headless", "--convert-to", "pdf", "--outdir", str(preview_dir), str(pptx)],
                           capture_output=True, timeout=300)
        cand = preview_dir / (Path(pptx).stem + ".pdf")
        if r.returncode == 0 and cand.exists() and cand.stat().st_size > 0:
            pdf = cand
    except Exception as exc:  # noqa: BLE001
        return {"route": "libreoffice-failed", "errors": [f"{type(exc).__name__}: {exc}"], "images": [], "pdf": None}
    if not pdf:
        return {"route": "libreoffice-failed", "errors": ["no PDF produced"], "images": [], "pdf": None}
    images = []
    if shutil.which("pdftoppm"):
        try:
            subprocess.run(["pdftoppm", "-png", "-r", "110", str(pdf), str(preview_dir / "slide")],
                           capture_output=True, timeout=300)
            for f in sorted(preview_dir.glob("slide-*.png")):
                images.append({"file": str(f)})
            return {"route": "libreoffice+pdftoppm", "images": images, "pdf": str(pdf), "errors": []}
        except Exception as exc:  # noqa: BLE001
            err = f"pdftoppm: {exc}"
    else:
        err = "pdftoppm not found"
    try:
        import fitz  # type: ignore
        doc = fitz.open(str(pdf))
        for i, page in enumerate(doc):
            pix = page.get_pixmap(dpi=110)
            p = preview_dir / f"slide-{i+1:02d}.png"
            pix.save(str(p))
            images.append({"file": str(p)})
        return {"route": "libreoffice+pymupdf", "images": images, "pdf": str(pdf), "errors": []}
    except Exception as exc:  # noqa: BLE001
        err = (err + "; " if err else "") + f"pdf->png: {type(exc).__name__}: {exc}"
    return {"route": "libreoffice-pdf-only", "images": [], "pdf": str(pdf), "errors": [err]}


def html_preview(pptx, preview_dir):
    items = extract_pptx_text(pptx)
    slides = {}
    for no, text in items:
        slides.setdefault(no, []).append(text)
    body = []
    for no in sorted([k for k in slides if isinstance(k, int)]):
        body.append(f"<section><h2>Slide {no}</h2><pre>{html.escape(chr(10).join(slides[no]))}</pre></section>")
    out = Path(preview_dir) / "preview.html"
    out.write_text("<!doctype html><meta charset='utf-8'><title>deck preview (text fallback)</title>"
                   "<style>body{font-family:sans-serif;max-width:960px;margin:2rem auto}section{margin-bottom:2rem;"
                   "border:1px solid #ddd;padding:1rem}pre{white-space:pre-wrap}</style>"
                   "<h1>Text preview (no renderer available)</h1>" + "".join(body), encoding="utf-8")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--deck", default="")
    ap.add_argument("--preview-dir", default="")
    args = ap.parse_args()
    work = Path(args.work)
    deck = Path(args.deck) if args.deck else work / "deck.pptx"
    preview_dir = Path(args.preview_dir) if args.preview_dir else work / "preview"
    preview_dir.mkdir(parents=True, exist_ok=True)
    env = read_json(work / "env_report.json", {}) or {}
    report = {"ok": False, "deck": str(deck), "route": None, "pdf": None, "images": [],
              "overflow_warnings": [], "errors": [], "warnings": [],
              "rendered_at": __import__("datetime").datetime.utcnow().isoformat() + "Z"}
    if not deck.exists():
        report["errors"].append(f"deck not found: {deck}")
        write_json(work / "render_report.json", report)
        print("RENDER_FAILED: deck not found:", deck)
        return 1

    # geometry/overflow analysis + Pillow preview
    pillow_images, overflow, font_path = [], [], None
    try:
        import PIL  # noqa: F401
        import pptx  # noqa: F401
        have_pil = True
    except Exception:
        have_pil = False
    if not env.get("fonts"):
        env = dict(env)
        env["fonts"] = {"cjk": ["/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
                                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                                "/Library/Fonts/Arial Unicode.ttf"],
                        "sans": ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                                 "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
                                 "/System/Library/Fonts/Helvetica.ttc"], "serif": []}
    if have_pil:
        try:
            pillow_images, overflow, font_path = pillow_preview(deck, preview_dir, env)
            report["font_file"] = font_path
        except Exception as exc:  # noqa: BLE001
            report["warnings"].append(f"pillow preview failed: {type(exc).__name__}: {exc}")
    report["overflow_warnings"] = overflow

    lo = lo_render(deck, preview_dir, env)
    if lo and lo.get("images"):
        report.update({"ok": True, "route": lo["route"], "pdf": lo.get("pdf"),
                       "images": [{"slide": i + 1, "file": x["file"]} for i, x in enumerate(lo["images"])]})
        if lo.get("errors"):
            report["warnings"].extend(lo["errors"])
    elif lo and lo.get("pdf"):
        # real PDF rendered but PNG conversion unavailable
        report.update({"ok": True, "route": lo["route"], "pdf": lo.get("pdf"),
                       "images": [{"slide": i + 1, "file": x["file"]} for i, x in enumerate(pillow_images)]})
        report["note"] = ("LibreOffice produced a real PDF; PNG previews are Pillow object previews because no "
                          "PDF->PNG converter was found.")
        report["warnings"].extend(lo.get("errors", []))
    elif pillow_images:
        report.update({"ok": True, "route": "pillow-object-preview",
                       "images": [{"slide": i + 1, "file": x["file"]} for i, x in enumerate(pillow_images)]})
        report["note"] = ("LibreOffice not available: previews are drawn from the PPTX object geometry/text with "
                          "Pillow. They are inspection aids, not a pixel-exact PowerPoint render.")
        if lo and lo.get("errors"):
            report["warnings"].extend(lo["errors"])
    else:
        hp = html_preview(deck, preview_dir)
        report.update({"ok": False, "route": "html-text-preview",
                       "images": [{"slide": None, "file": str(hp)}]})
        report["warnings"].append("No renderer available (LibreOffice/Pillow): only an HTML text preview was written; "
                                  "mark the export/render check as limited.")
        if lo and lo.get("errors"):
            report["errors"].extend(lo["errors"])

    write_json(work / "render_report.json", report)
    print(f"RENDER: {'PASS' if report['ok'] else 'PARTIAL'} route={report['route']} images={len(report['images'])} "
          f"overflow_warnings={len(report['overflow_warnings'])}")
    for w in report["overflow_warnings"][:10]:
        print(f"  - overflow slide {w['slide']} shape {w['shape']}: text ~{w['estimated_text_px']}px vs box {w['shape_height_px']}px")
    if report.get("errors"):
        print("ERRORS:", report["errors"][:5])
    return 0 if report["ok"] else 0


if __name__ == "__main__":
    sys.exit(main())
