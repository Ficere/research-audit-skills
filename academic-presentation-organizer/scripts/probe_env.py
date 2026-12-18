#!/usr/bin/env python3
"""Probe the runtime: Python, PDF extractors, Office builder/renderer, fonts.

Writes <work>/env_report.json. Never installs anything; missing tools are
reported as unavailable so the skill can degrade honestly (status=partial).
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from skilllib import write_json  # noqa: E402


def module_version(mod):
    try:
        m = __import__(mod)
        return getattr(m, "__version__", True)
    except Exception:
        return False


def find_fonts():
    candidates = []
    for d in ("/usr/share/fonts", "/usr/local/share/fonts", "/Library/Fonts", "/System/Library/Fonts",
              os.path.expanduser("~/.fonts"), os.path.expanduser("~/Library/Fonts")):
        p = Path(d)
        if p.is_dir():
            for f in list(p.rglob("*.ttf"))[:4000] + list(p.rglob("*.otf"))[:4000] + list(p.rglob("*.ttc"))[:2000]:
                candidates.append(str(f))
    keys = {
        "cjk": ("Noto Sans CJK", "NotoSansCJK", "SourceHan", "simhei", "simsun", "msyh", "wqy",
                "Arial Unicode", "Songti", "PingFang", "Heiti", "STHeiti"),
        "serif": ("DejaVuSerif", "LiberationSerif", "Times", "Georgia", "NotoSerif", "SourceSerif"),
        "sans": ("DejaVuSans", "LiberationSans", "Arial", "Helvetica", "Roboto", "NotoSans"),
    }
    found = {}
    for k, pats in keys.items():
        found[k] = [c for c in candidates if any(p.lower() in os.path.basename(c).lower() for p in pats)][:8]
    return found


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    report = {
        "python": sys.version.split()[0],
        "python_exe": sys.executable,
        "platform": sys.platform,
        "tools": {},
        "python_modules": {},
        "fonts": {},
    }
    for tool in ("pdftotext", "mutool", "pdftoppm", "tesseract", "soffice", "libreoffice",
                 "pandoc", "unzip", "gs", "qlmanage"):
        report["tools"][tool] = shutil.which(tool) or ""
    for mod in ("pptx", "docx", "PIL", "fitz", "pdfplumber", "pypdf", "PyPDF2", "pdfminer", "lxml"):
        report["python_modules"][mod] = module_version(mod)
    pdf_route = "builtin-pdf-fallback"
    if report["tools"]["pdftotext"]:
        pdf_route = "pdftotext"
    elif any(report["python_modules"].get(m) for m in ("fitz", "pdfplumber", "pypdf", "PyPDF2", "pdfminer")):
        pdf_route = "python-pdf-lib"
    report["pdf_route"] = pdf_route
    report["slides_builder"] = "python-pptx" if report["python_modules"].get("pptx") else "missing (no python-pptx)"
    report["preview_renderer"] = (
        "libreoffice+pdf-to-png" if (report["tools"]["soffice"] or report["tools"]["libreoffice"]) and
        (report["tools"]["pdftoppm"] or report["python_modules"].get("fitz"))
        else "libreoffice-pdf-only" if (report["tools"]["soffice"] or report["tools"]["libreoffice"])
        else "pillow-object-preview" if report["python_modules"].get("PIL")
        else "html-preview-only"
    )
    report["fonts"] = find_fonts()
    write_json(work / "env_report.json", report)
    print("PYTHON:", report["python"], "|", report["python_exe"])
    print("TOOLS:", {k: bool(v) for k, v in report["tools"].items()})
    print("PY_MODULES:", report["python_modules"])
    print("PDF_ROUTE:", pdf_route)
    print("SLIDES_BUILDER:", report["slides_builder"])
    print("PREVIEW_RENDERER:", report["preview_renderer"])
    print("FONTS:", {k: bool(v) for k, v in report["fonts"].items()})
    if report["slides_builder"].startswith("missing"):
        print("NOTE: python-pptx not importable. Before building, try: python3 -m pip install --quiet python-pptx Pillow")
        print("      (or run with the interpreter that has python-pptx). Without it build_deck.py writes an HTML/Markdown")
        print("      outline and the run must be reported as status=partial.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
