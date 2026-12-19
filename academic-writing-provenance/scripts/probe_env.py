#!/usr/bin/env python3
"""Environment probe: Python version, standard-library tools and optional document readers.

Never fails: writes env.json and prints a compact summary.
"""
from __future__ import annotations

import json
import platform
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ensure_dir, parse_args, write_json  # noqa: E402


def which(name):
    return shutil.which(name) or ""


def module_available(name):
    try:
        __import__(name)
        return True
    except Exception:
        return False


def main():
    opts, _ = parse_args()
    work = ensure_dir(opts.get("work", "/app/work"))
    info = {
        "python": sys.version.split()[0],
        "executable": sys.executable,
        "platform": platform.platform(),
        "tools": {
            "pdftotext": which("pdftotext"),
            "pdftoppm": which("pdftoppm"),
            "tesseract": which("tesseract"),
            "pandoc": which("pandoc"),
            "soffice": which("soffice") or which("libreoffice"),
            "latex": which("pdflatex") or which("xelatex"),
            "git": which("git"),
        },
        "modules": {
            m: module_available(m)
            for m in ("fitz", "pdfplumber", "pypdf", "PyPDF2", "docx", "openpyxl",
                      "yaml", "PIL", "lxml", "bs4")
        },
    }
    info["routes"] = {
        "pdf": "pdftotext" if info["tools"]["pdftotext"] else (
            "pymupdf" if info["modules"]["fitz"] else (
                "pdfplumber" if info["modules"]["pdfplumber"] else (
                    "pypdf" if (info["modules"]["pypdf"] or info["modules"]["PyPDF2"]) else
                    "builtin-minimal-pdf"))),
        "docx": "python-docx" if info["modules"]["docx"] else "zip+xml",
        "xlsx": "openpyxl" if info["modules"]["openpyxl"] else "zip+xml",
    }
    write_json(work / "env.json", info)
    print("ENV python=%s pdf_route=%s docx=%s xlsx=%s" % (
        info["python"], info["routes"]["pdf"], info["routes"]["docx"], info["routes"]["xlsx"]))
    print("TOOLS " + " ".join("%s=%s" % (k, "yes" if v else "no")
                              for k, v in info["tools"].items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
