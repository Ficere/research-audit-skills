#!/usr/bin/env python3
"""probe_env.py — report the local runtime capabilities this Skill relies on.

Usage: python3 probe_env.py [--work DIR]
Writes <work>/env_report.json when --work is given; always prints a one-line summary.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mslib  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="")
    a = ap.parse_args()
    tools = {}
    for name in ["pdftotext", "pdftoppm", "pandoc", "soffice", "libreoffice", "python3", "git"]:
        tools[name] = shutil.which(name) or ""
    py_mods = {}
    for mod in ["fitz", "pypdf", "pdfplumber", "docx", "PIL", "yaml"]:
        try:
            __import__(mod)
            py_mods[mod] = True
        except Exception:
            py_mods[mod] = False
    fonts = []
    for cand in ["/usr/share/fonts", "/usr/local/share/fonts", "/Library/Fonts", "/System/Library/Fonts"]:
        p = Path(cand)
        if p.exists():
            fonts.append(cand)
    report = {
        "python": sys.version.split()[0],
        "platform": sys.platform,
        "tools": tools,
        "python_modules": py_mods,
        "font_dirs": fonts,
        "cjk_font_hint": "search for NotoSansCJK / WenQuanYi / Arial Unicode; HTML preview falls back to sans-serif",
        "notes": [
            "PDF text extraction: pdftotext, then PyMuPDF, pypdf, pdfplumber; scanned PDFs need OCR (not bundled).",
            "DOCX: parsed with zipfile + ElementTree; no python-docx required.",
            "HTML preview is always written; optional PDF export only when pandoc/weasyprint exists.",
        ],
    }
    if a.work:
        mslib.write_json(Path(a.work) / "env_report.json", report)
    print("ENV:", json.dumps({"python": report["python"], "tools": {k: bool(v) for k, v in tools.items()}, "mods": py_mods}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
