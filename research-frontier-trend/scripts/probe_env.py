#!/usr/bin/env python3
"""Environment probe: Python, PDF/DOCX routes, optional tools, /input inventory.

Writes <work>/env.json and prints a compact summary. Never fails hard.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import platform
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import write_json  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--input", default="/input")
    a = ap.parse_args()
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)

    def has_mod(name):
        return importlib.util.find_spec(name) is not None

    tools = {}
    for exe in ("pdftotext", "pdfinfo", "pdftoppm", "tesseract", "soffice", "libreoffice",
                "pandoc", "curl", "wget", "rg", "grep", "python3", "node"):
        tools[exe] = bool(shutil.which(exe))

    pdf_route = "failed"
    if tools["pdftotext"]:
        pdf_route = "pdftotext"
    elif has_mod("fitz"):
        pdf_route = "PyMuPDF"
    elif has_mod("pdfplumber"):
        pdf_route = "pdfplumber"
    elif has_mod("pypdf"):
        pdf_route = "pypdf"
    elif has_mod("PyPDF2"):
        pdf_route = "PyPDF2"
    else:
        pdf_route = "builtin-stream (no page split)"

    inp = Path(a.input)
    inventory = []
    if inp.exists():
        for p in sorted(inp.rglob("*")):
            if p.is_file():
                inventory.append({"path": p.relative_to(inp).as_posix(), "bytes": p.stat().st_size})
    env = {
        "checked_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "pdf_route": pdf_route,
        "docx_route": "zip+xml" if True else "failed",
        "modules": {m: has_mod(m) for m in ("fitz", "pdfplumber", "pypdf", "PyPDF2", "docx",
                                            "openpyxl", "PIL", "pandas", "numpy", "scipy")},
        "tools": tools,
        "input_dir": str(inp),
        "input_dir_exists": inp.exists(),
        "input_inventory": inventory,
    }
    write_json(work / "env.json", env)
    print(f"PYTHON: {env['python']} ({env['platform']})")
    print(f"PDF_ROUTE: {pdf_route}; DOCX_ROUTE: zip+xml")
    print(f"MODULES: {json.dumps(env['modules'])}")
    print(f"TOOLS: {json.dumps({k: v for k, v in tools.items() if v})}")
    print(f"INPUT: {inp} exists={inp.exists()} files={len(inventory)}")
    for it in inventory[:40]:
        print(f"  {it['path']} ({it['bytes']} bytes)")


if __name__ == "__main__":
    main()
