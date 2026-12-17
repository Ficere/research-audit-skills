#!/usr/bin/env python3
"""Probe the runtime: Python version, PDF extractors, OCR, fonts, available tools."""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditlib import write_json  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    report = {"python": sys.version.split()[0], "python_exe": sys.executable, "tools": {}, "python_modules": {}}
    for tool in ("pdftotext", "mutool", "tesseract", "pdftoppm", "libreoffice", "pandoc", "unzip"):
        report["tools"][tool] = shutil.which(tool) or ""
    for mod in ("fitz", "pdfplumber", "pypdf", "PyPDF2", "pdfminer", "docx", "PIL"):
        try:
            __import__(mod)
            report["python_modules"][mod] = True
        except Exception:
            report["python_modules"][mod] = False
    pdf_route = "builtin-pdf-fallback"
    if report["tools"]["pdftotext"]:
        pdf_route = "pdftotext"
    elif any(report["python_modules"].get(m) for m in ("fitz", "pdfplumber", "pypdf", "PyPDF2", "pdfminer")):
        pdf_route = "python-pdf-lib"
    report["pdf_route"] = pdf_route
    report["ocr_route"] = ("pdftoppm+tesseract" if report["tools"]["pdftoppm"] and report["tools"]["tesseract"] else
                           ("tesseract" if report["tools"]["tesseract"] else "none"))
    report["docx_route"] = "stdlib-zip-xml"
    if pdf_route == "builtin-pdf-fallback":
        report["pdf_note"] = ("No external PDF extractor found: the stdlib fallback handles simple text PDFs "
                              "(Helvetica/Tj/TJ, FlateDecode, basic ToUnicode). Complex/subset-font PDFs may yield "
                              "low-quality text: extract_paper.py then reports parse_status=low_quality. If the harness "
                              "offers its own PDF reader tool, read the PDF with it and pass the text via --material.")
    write_json(work / "env_report.json", report)
    print("PYTHON:", report["python"], "|", report["python_exe"])
    print("TOOLS:", {k: bool(v) for k, v in report["tools"].items()})
    print("PY_MODULES:", report["python_modules"])
    print("PDF_ROUTE:", pdf_route)
    print("OCR_ROUTE:", report["ocr_route"])
    print("DOCX_ROUTE:", report["docx_route"])
    if report.get("pdf_note"):
        print("NOTE:", report["pdf_note"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
