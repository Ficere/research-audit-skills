#!/usr/bin/env python3
"""probe_env.py -- read-only environment / input probe (optional Step 0).

Usage: python3 probe_env.py --work /app/work [--input /input]
Writes work/env_report.json and prints a short JSON summary.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import platform
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import litlib as L  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--input", default="/input")
    args = ap.parse_args()
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    inp = Path(args.input)
    files = []
    if inp.exists():
        for p in sorted(inp.rglob("*")):
            if p.is_file():
                try:
                    files.append({"path": str(p.relative_to(inp)), "bytes": p.stat().st_size})
                except Exception:
                    pass
    tools = {
        "pdftotext": bool(shutil.which("pdftotext")),
        "python_pdf_modules": {m: bool(importlib.util.find_spec(m)) for m in ("fitz", "pdfplumber", "pypdf", "PyPDF2")},
        "git": bool(shutil.which("git")),
        "node": bool(shutil.which("node")),
    }
    report = {
        "python": sys.version.split()[0],
        "executable": sys.executable,
        "platform": platform.platform(),
        "cwd": str(Path.cwd()),
        "input_dir_exists": inp.exists(),
        "case_json_exists": (inp / "case.json").exists(),
        "task_md_exists": (inp / "task.md").exists(),
        "n_input_files": len(files),
        "input_files": files[:200],
        "tools": tools,
        "skill_scripts": sorted(p.name for p in Path(__file__).resolve().parent.glob("*.py")),
    }
    L.write_json(work / "env_report.json", report)
    print(json.dumps({"python": report["python"], "input_files": len(files), "tools": tools, "env_report": str(work / "env_report.json")}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
