#!/usr/bin/env python3
"""Step 0: probe the runtime before doing any work.

Reports Python version, optional modules (pypdf/fitz/docx/PIL), binaries
(pdftotext/pandoc), input/output directories and the resource-size budget.
Writes `env_report.json` to the work dir when --work is given.

Usage:
  python3 probe_env.py --input /input --output /app/output --work /app/work
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--output", default="/app/output")
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    work = Path(args.work)
    try:
        work.mkdir(parents=True, exist_ok=True)
    except Exception:  # noqa: BLE001
        pass

    mods = {}
    for m in ("pypdf", "fitz", "docx", "PIL", "numpy", "pandas", "yaml", "lxml"):
        try:
            __import__(m)
            mods[m] = True
        except Exception:  # noqa: BLE001
            mods[m] = False
    bins = {b: shutil.which(b) for b in ("pdftotext", "pandoc", "libreoffice", "soffice", "tesseract")}
    inp = Path(args.input)
    files = []
    if inp.exists():
        for p in sorted(inp.rglob("*")):
            if p.is_file() and not str(p.relative_to(inp)).startswith("."):
                files.append({"path": str(p.relative_to(inp)), "suffix": p.suffix.lower(), "bytes": p.stat().st_size})
    res = {
        "python": sys.version.split()[0],
        "executable": sys.executable,
        "cwd": os.getcwd(),
        "modules": mods,
        "binaries": bins,
        "input_exists": inp.exists(),
        "output_exists": Path(args.output).exists(),
        "work_writable": os.access(str(work), os.W_OK),
        "input_files": files,
        "text_capable": any(f["suffix"] in (".md", ".txt", ".json", ".csv", ".html", ".tex") for f in files),
        "pdf_capable": bool(bins.get("pdftotext") or mods.get("pypdf") or mods.get("fitz")),
        "notes": [],
    }
    if any(f["suffix"] == ".pdf" for f in files) and not res["pdf_capable"]:
        res["notes"].append("PDF input present but no PDF text extractor found; use the runtime PDF tool and save text as work/source.txt")
    try:
        (work / "env_report.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    print(f"PY {res['python']} | modules: " + ", ".join(k for k, v in mods.items() if v))
    print(f"BIN " + ", ".join(f"{k}={'yes' if v else 'no'}" for k, v in bins.items()))
    print(f"INPUT {len(files)} files | text_capable={res['text_capable']} pdf_capable={res['pdf_capable']} | work_writable={res['work_writable']}")
    for n in res["notes"]:
        print("NOTE " + n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
