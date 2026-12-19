#!/usr/bin/env python3
"""Probe the runtime for browser capture and document parsing capabilities.

Writes <work>/environment.json. Python 3 stdlib only; optional tools are detected,
never installed, never assumed.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from srclib import jdump


def which(x):
    return shutil.which(x) or ""


def cmd_out(cmd, timeout=10):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return (r.stdout + r.stderr).strip()[:400]
    except Exception as e:  # noqa: BLE001
        return f"error: {type(e).__name__}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    env = {
        "python": sys.version.split()[0],
        "python_executable": sys.executable,
        "platform": platform.platform(),
        "cwd": os.getcwd(),
        "tools": {
            "pdftotext": which("pdftotext"), "pdfinfo": which("pdfinfo"),
            "node": which("node"), "npm": which("npm"), "npx": which("npx"),
            "chromium": which("chromium") or which("chromium-browser") or which("google-chrome"),
            "curl": which("curl"),
        },
        "python_modules": {},
        "browser": {},
        "notes": [],
    }
    for mod in ("playwright", "pypdf", "PyPDF2", "fitz", "pdfplumber", "bs4", "lxml",
                "PIL", "docx", "openpyxl"):
        try:
            __import__(mod)
            env["python_modules"][mod] = True
        except Exception:
            env["python_modules"][mod] = False
    env["browser"]["playwright_python"] = env["python_modules"]["playwright"]
    if env["tools"]["node"]:
        r = cmd_out([env["tools"]["node"], "-e",
                     "try{console.log(require.resolve('playwright'))}catch(e){console.log('no')}"])
        env["browser"]["playwright_node"] = r if r and r != "no" else ""
        env["browser"]["node_version"] = cmd_out([env["tools"]["node"], "--version"]) if env["tools"]["node"] else ""
    else:
        env["browser"]["playwright_node"] = ""
    env["browser"]["playwright_browsers_dir"] = str(Path.home() / "Library/Caches/ms-playwright") if os.name == "darwin" else str(Path.home() / ".cache/ms-playwright")
    env["browser"]["usable"] = bool(env["browser"]["playwright_python"] or env["browser"]["playwright_node"])
    if not env["browser"]["usable"]:
        env["notes"].append(
            "No Python/Node Playwright detected: parse saved HTML snapshots with page_parser.py; "
            "No browser is required for library organization: files are inventoried by hash and "
            "parsed by extract_docs.py. If a PDF needs OCR/rendering, use the runtime tools and record "
            "the route; never fabricate metadata or text.")
    env["notes"].append(
        "Skill scripts never call the network and never modify /input. Planned moves are applied to a "
        "working copy under /app/output/library and recorded in a reversible journal.")
    jdump(work / "environment.json", env)
    print("PYTHON", env["python"])
    print("TOOLS", json.dumps(env["tools"], ensure_ascii=False))
    print("MODULES", json.dumps(env["python_modules"], ensure_ascii=False))
    print("BROWSER", json.dumps(env["browser"], ensure_ascii=False))
    for n in env["notes"]:
        print("NOTE", n)
    print("WROTE", work / "environment.json")


if __name__ == "__main__":
    main()
