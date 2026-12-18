#!/usr/bin/env python3
"""Probe runtime tools available for citation/claim verification.
Writes nothing outside --work; prints a compact report and environment.json."""
from __future__ import annotations

import argparse
import importlib.util
import json
import platform
import shutil
import sys
from pathlib import Path


def probe_bin(name):
    p = shutil.which(name)
    return p or ""


def probe_mod(name):
    try:
        return bool(importlib.util.find_spec(name))
    except Exception:
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    info = {
        "python": sys.version.split()[0],
        "python_exe": sys.executable,
        "platform": platform.platform(),
        "tools": {b: probe_bin(b) for b in
                  ["pdftotext", "pdftoppm", "mutool", "pdfinfo", "tesseract", "ocr",
                   "pandoc", "libreoffice", "soffice", "qlmanage", "git", "curl"]},
        "modules": {m: probe_mod(m) for m in
                    ["pypdf", "PyPDF2", "pdfplumber", "fitz", "pdfminer", "docx",
                     "PIL", "numpy", "pandas", "cv2", "pytesseract", "lxml"]},
    }
    # Extraction routes: first available wins; builtin fallback always exists.
    pdf_route = ("pdftotext" if info["tools"]["pdftotext"] else
                 "pypdf" if info["modules"]["pypdf"] else
                 "pdfplumber" if info["modules"]["pdfplumber"] else
                 "fitz" if info["modules"]["fitz"] else "builtin")
    info["routes"] = {
        "pdf_text": pdf_route,
        "docx": "python-docx" if info["modules"]["docx"] else "stdlib-zip-xml",
        "ocr": "tesseract" if info["tools"]["tesseract"] else "unavailable",
        "pdf_render": "pdftoppm" if info["tools"]["pdftoppm"] else
                      "mutool" if info["tools"]["mutool"] else "unavailable",
    }
    (work / "environment.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    print("PYTHON", info["python"])
    for k, v in info["routes"].items():
        print(f"ROUTE {k}={v}")
    print("TOOLS", " ".join(k for k, v in info["tools"].items() if v) or "(none)")
    print("MODULES", " ".join(k for k, v in info["modules"].items() if v) or "(none)")
    print("WROTE", work / "environment.json")


if __name__ == "__main__":
    main()
