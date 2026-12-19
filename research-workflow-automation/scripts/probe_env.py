#!/usr/bin/env python3
"""Environment probe: Python, sqlite3, optional CLI tools. Never fails."""
from __future__ import annotations

import platform
import shutil
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ensure_dir, parse_args, write_json  # noqa: E402


def which(name):
    return shutil.which(name) or ""


def main():
    opts, _ = parse_args()
    work = ensure_dir(opts.get("work", "/app/work"))
    info = {
        "python": sys.version.split()[0],
        "executable": sys.executable,
        "platform": platform.platform(),
        "sqlite3_module": sqlite3.sqlite_version,
        "tools": {t: which(t) for t in ("curl", "sqlite3", "pdftotext", "pdftoppm", "tesseract",
                                        "pandoc", "soffice", "libreoffice", "node", "python3")},
        "modules": {},
    }
    for m in ("requests", "yaml", "fitz", "pdfplumber", "pypdf", "docx", "openpyxl", "PIL"):
        try:
            __import__(m)
            info["modules"][m] = True
        except Exception:
            info["modules"][m] = False
    info["routes"] = {
        "http": "urllib (stdlib)",
        "sqlite": "sqlite3 (stdlib %s)" % sqlite3.sqlite_version,
        "pdf": "pdftotext" if info["tools"]["pdftotext"] else (
            "pymupdf" if info["modules"]["fitz"] else (
                "pdfplumber" if info["modules"]["pdfplumber"] else (
                    "pypdf" if info["modules"]["pypdf"] else "builtin-minimal-pdf"))),
    }
    write_json(work / "env.json", info)
    print("ENV python=%s sqlite=%s http=urllib pdf_route=%s" % (
        info["python"], info["sqlite3_module"], info["routes"]["pdf"]))
    print("TOOLS " + " ".join("%s=%s" % (k, "yes" if v else "no")
                              for k, v in info["tools"].items() if k in ("curl", "sqlite3", "pdftotext")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
