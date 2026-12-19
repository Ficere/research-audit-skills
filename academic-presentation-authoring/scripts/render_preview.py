#!/usr/bin/env python3
"""Render the built deck to PDF/PNG (LibreOffice -> pdftoppm/PyMuPDF) or structural preview.

Usage:
    python3 scripts/render_preview.py --work /app/work --output /app/output

Routes (in order): soffice / libreoffice / unoconv / macOS LibreOffice app ->
PDF; then PDF->PNG via pdftoppm / PyMuPDF / sips. If no renderer exists, writes
<output>/preview/deck_preview.html (structural preview from deck_plan.json) and
records status=unavailable honestly. Writes <work>/render_manifest.json.
"""
from __future__ import annotations

import argparse
import html
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from common import load_json, normalize_space, now_iso, save_json, save_text

RENDER_TIMEOUT = 240


def find_renderers():
    out = []
    for name in ("soffice", "libreoffice", "unoconv"):
        p = shutil.which(name)
        if p:
            out.append((name, p))
    for p in ("/Applications/LibreOffice.app/Contents/MacOS/soffice",
              "/usr/bin/libreoffice", "/usr/bin/soffice",
              "/opt/libreoffice/program/soffice"):
        if Path(p).is_file() and all(x[1] != p for x in out):
            out.append(("soffice-app", p))
    return out


def convert_pdf(renderer: tuple, deck: Path, preview_dir: Path, attempts: list) -> Path | None:
    name, exe = renderer
    target = preview_dir / (deck.stem + ".pdf")
    if target.exists():
        target.unlink()
    env = dict(os.environ)
    env.setdefault("HOME", str(preview_dir / "_home"))
    env["HOME"] = str(preview_dir / "_home")
    (preview_dir / "_home").mkdir(parents=True, exist_ok=True)
    try:
        if name == "unoconv":
            cmd = [exe, "-f", "pdf", "-o", str(preview_dir), str(deck)]
        else:
            profile = Path(tempfile.gettempdir()) / f"lo_profile_{os.getpid()}"
            cmd = [exe, f"-env:UserInstallation=file://{profile}", "--headless",
                   "--convert-to", "pdf", "--outdir", str(preview_dir), str(deck)]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=RENDER_TIMEOUT,
                             env=env)
        attempts.append({"renderer": name, "exe": exe, "rc": res.returncode,
                         "stderr": (res.stderr or "")[-500:], "stdout": (res.stdout or "")[-300:]})
        if target.is_file() and target.stat().st_size > 0:
            return target
    except Exception as exc:  # noqa: BLE001
        attempts.append({"renderer": name, "exe": exe, "error": str(exc)[:300]})
    return None


def pdf_pages(pdf: Path) -> int | None:
    try:
        import fitz  # type: ignore
        doc = fitz.open(str(pdf))
        n = doc.page_count
        doc.close()
        return n
    except Exception:  # noqa: BLE001
        pass
    try:
        from pypdf import PdfReader  # type: ignore
        return len(PdfReader(str(pdf)).pages)
    except Exception:  # noqa: BLE001
        pass
    try:
        data = pdf.read_bytes()
        n = len(re.findall(rb"/Type\s*/Page\b", data))
        return n or None
    except Exception:  # noqa: BLE001
        return None


def pdf_to_png(pdf: Path, preview_dir: Path, attempts: list) -> list:
    pngs = []
    if shutil.which("pdftoppm"):
        try:
            prefix = preview_dir / "slide"
            res = subprocess.run(["pdftoppm", "-png", "-r", "110", str(pdf), str(prefix)],
                                 capture_output=True, text=True, timeout=RENDER_TIMEOUT)
            attempts.append({"png": "pdftoppm", "rc": res.returncode,
                             "stderr": (res.stderr or "")[-300:]})
            pngs = sorted(preview_dir.glob("slide-*.png"))
            if pngs:
                # normalise names slide-01.png...
                for i, p in enumerate(pngs, 1):
                    p.rename(preview_dir / f"slide_{i:02d}.png")
                pngs = sorted(preview_dir.glob("slide_*.png"))
                return pngs
        except Exception as exc:  # noqa: BLE001
            attempts.append({"png": "pdftoppm", "error": str(exc)[:200]})
    try:
        import fitz  # type: ignore
        doc = fitz.open(str(pdf))
        for i, page in enumerate(doc, 1):
            pix = page.get_pixmap(dpi=110)
            out = preview_dir / f"slide_{i:02d}.png"
            pix.save(str(out))
            pngs.append(out)
        doc.close()
        if pngs:
            attempts.append({"png": "pymupdf", "count": len(pngs)})
            return pngs
    except Exception as exc:  # noqa: BLE001
        attempts.append({"png": "pymupdf", "error": str(exc)[:200]})
    if shutil.which("sips"):
        try:
            out = preview_dir / "slide_01.png"
            res = subprocess.run(["sips", "-s", "format", "png", str(pdf), "--out", str(out)],
                                 capture_output=True, text=True, timeout=120)
            attempts.append({"png": "sips", "rc": res.returncode})
            if out.is_file() and out.stat().st_size > 0:
                return [out]
        except Exception as exc:  # noqa: BLE001
            attempts.append({"png": "sips", "error": str(exc)[:200]})
    return pngs


def locator_text(loc) -> str:
    if not isinstance(loc, dict):
        return ""
    if str(loc.get("type")).lower() == "page":
        return f"p.{loc.get('value')}"
    return str(loc.get("value", ""))


def structural_preview(plan: dict, preview_dir: Path) -> Path:
    css = """
body{font-family:-apple-system,'Segoe UI','Helvetica Neue',Arial,'PingFang SC','Microsoft YaHei',sans-serif;background:#eef1f5;margin:0;padding:24px;color:#1c2733}
.slide{background:#fff;max-width:960px;margin:0 auto 22px;padding:28px 36px;border-radius:8px;box-shadow:0 2px 10px rgba(0,0,0,.08);page-break-after:always}
.slide h2{margin:0 0 14px;font-size:24px;color:#123a5c}
ul{margin:8px 0 12px 22px;line-height:1.5}
.cols{display:flex;gap:24px}.cols>div{flex:1}
.notes{margin-top:16px;padding:10px 12px;background:#f5f7fa;border-left:3px solid #6b8fb5;font-size:13px;color:#333}
.src{margin-top:10px;font-size:11px;color:#5a5a5a;border-top:1px solid #e1e6ec;padding-top:6px}
.tag{display:inline-block;font-size:11px;color:#8a5a00;background:#fff4d6;border-radius:3px;padding:2px 6px;margin-left:6px}
.unc{margin-top:6px;font-size:12px;color:#8a5a00}
"""
    parts = ["<!doctype html><html lang='en'><head><meta charset='utf-8'>",
             "<title>Structural slide preview</title>", f"<style>{css}</style></head><body>"]
    for i, s in enumerate(plan.get("slides", []), 1):
        role = s.get("role", "")
        parts.append(f"<div class='slide' data-slide='{i}' data-role='{html.escape(role)}'>")
        parts.append(f"<h2>{html.escape(str(s.get('title', '')))}"
                     f"<span class='tag'>{html.escape(role)} · {i}/{len(plan.get('slides', []))}</span></h2>")
        if s.get("subtitle"):
            parts.append(f"<p><em>{html.escape(str(s.get('subtitle')))}</em></p>")
        if s.get("left_bullets") or s.get("right_bullets"):
            parts.append("<div class='cols'>")
            for key in ("left_bullets", "right_bullets"):
                parts.append("<div><ul>" + "".join(
                    f"<li>{html.escape(str(b))}</li>" for b in (s.get(key) or [])) + "</ul></div>")
            parts.append("</div>")
        elif s.get("bullets"):
            parts.append("<ul>" + "".join(f"<li>{html.escape(str(b))}</li>"
                                          for b in s.get("bullets") or []) + "</ul>")
        if s.get("notes"):
            parts.append(f"<div class='notes'><b>Notes:</b> {html.escape(str(s.get('notes')))}</div>")
        ev = s.get("evidence") or []
        if ev:
            parts.append("<div class='src'>来源: " + html.escape(" | ".join(
                f"{e.get('source_id')} {locator_text(e.get('locator'))}" for e in ev)) + "</div>")
        if s.get("uncertainty"):
            parts.append(f"<div class='unc'>不确定: {html.escape(str(s.get('uncertainty')))}</div>")
        parts.append("</div>")
    parts.append("</body></html>")
    path = preview_dir / "deck_preview.html"
    save_text(path, "\n".join(parts))
    return path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    a = ap.parse_args()
    work, out = Path(a.work), Path(a.output)
    build = load_json(work / "build_state.json", default={}) or {}
    plan = load_json(work / "deck_plan.json", default={}) or {}
    deck = Path(build.get("deck", "")) if build.get("deck") else out / build.get(
        "deck_filename", "presentation.pptx")
    preview_dir = out / "preview"
    preview_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "generated_at": now_iso(), "deck": str(deck), "slide_count": len(plan.get("slides", [])),
        "renderer": "", "status": "", "preview_mode": "", "pdf": "", "pngs": [],
        "pages": None, "structural_preview": "", "attempts": [], "notes": "",
        "python_pptx": None,
    }
    try:
        import pptx  # noqa: F401
        manifest["python_pptx"] = True
    except Exception:  # noqa: BLE001
        manifest["python_pptx"] = False

    if not deck.is_file():
        manifest.update(status="unavailable", preview_mode="none",
                        notes="deck file missing; cannot render")
        manifest["structural_preview"] = str(structural_preview(plan, preview_dir))
        save_json(work / "render_manifest.json", manifest)
        print("RENDER: deck missing; structural preview only")
        return 1

    pdf = None
    renderers = find_renderers()
    for r in renderers:
        pdf = convert_pdf(r, deck, preview_dir, manifest["attempts"])
        if pdf:
            manifest["renderer"] = r[0]
            break
    if pdf is not None:
        manifest["pdf"] = str(pdf)
        manifest["pages"] = pdf_pages(pdf)
        pngs = pdf_to_png(pdf, preview_dir, manifest["attempts"])
        manifest["pngs"] = [str(p) for p in pngs]
        if manifest["pages"] is not None and manifest["pages"] == manifest["slide_count"]:
            manifest["status"] = "rendered"
            manifest["preview_mode"] = "pdf+png" if pngs else "pdf"
            manifest["notes"] = f"rendered via {manifest['renderer']}"
        else:
            manifest["status"] = "partial"
            manifest["preview_mode"] = "pdf" if not pngs else "pdf+png"
            manifest["notes"] = (f"PDF pages={manifest['pages']} != slides="
                                 f"{manifest['slide_count']}")
    else:
        manifest["status"] = "unavailable"
        manifest["preview_mode"] = "structural_html"
        manifest["notes"] = ("no LibreOffice/soffice renderer found; structural HTML preview "
                             "written from deck_plan.json; install LibreOffice for real "
                             "PDF/PNG previews")
    sp = structural_preview(plan, preview_dir)
    manifest["structural_preview"] = str(sp)
    save_json(work / "render_manifest.json", manifest)
    print("RENDER:", manifest["status"], "| mode:", manifest["preview_mode"],
          "| pages:", manifest["pages"], "| pngs:", len(manifest["pngs"]),
          "| pdf:", manifest["pdf"] or "(none)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
