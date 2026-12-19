#!/usr/bin/env python3
"""Probe the runtime for the academic-presentation skill: python-pptx, renderers, PDF tools.

Usage: python3 scripts/probe_env.py [--work DIR]
Writes <work>/env_report.json; best effort, never fails hard.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shutil
import sys
from pathlib import Path


def probe() -> dict:
    mods = {m: importlib.util.find_spec(m) is not None
            for m in ("pptx", "fitz", "pypdf", "PyPDF2", "pdfplumber", "PIL", "docx",
                      "lxml", "openpyxl")}
    bins = {b: shutil.which(b) for b in
            ("soffice", "libreoffice", "unoconv", "pdftoppm", "pdftotext", "mutool",
             "qlmanage", "sips", "python3", "node")}
    apps = [p for p in ("/Applications/LibreOffice.app/Contents/MacOS/soffice",
                        "/usr/bin/libreoffice", "/usr/bin/soffice",
                        "/opt/libreoffice/program/soffice") if Path(p).is_file()]
    renderers = []
    for cand in ("soffice", "libreoffice", "unoconv"):
        if bins.get(cand):
            renderers.append(cand)
    renderers += apps
    dirs = {}
    for d in ("/input", "/app", "/app/work", "/app/output", "/skills/weekly-skill"):
        p = Path(d)
        dirs[d] = {"exists": p.is_dir(),
                   "writable": os.access(d, os.W_OK) if p.exists() else False}
    return {
        "python": sys.version.split()[0], "platform": sys.platform, "modules": mods,
        "binaries": bins, "renderers": renderers, "apps": apps, "dirs": dirs,
        "prerequisites": {
            "python_pptx": bool(mods.get("pptx")),
            "renderer": bool(renderers),
            "pdf_to_png": bool(bins.get("pdftoppm") or mods.get("fitz") or bins.get("sips")),
        },
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    rep = probe()
    out = Path(a.work) / "env_report.json"
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(rep, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    except OSError:
        pass
    print("python:", rep["python"], "| python-pptx:", rep["modules"]["pptx"],
          "| renderers:", ", ".join(rep["renderers"]) or "none",
          "| pdf->png:", rep["prerequisites"]["pdf_to_png"])
    print("report:", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
