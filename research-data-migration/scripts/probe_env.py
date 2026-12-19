#!/usr/bin/env python3
"""Probe the runtime for the research-data migration skill.

Usage:
    python3 scripts/probe_env.py [--work DIR] [--out JSON]

Best-effort: never fails hard. Writes <work>/env_report.json and prints a
one-line summary so SKILL.md Step 0 can route PDF/text extraction.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shutil
import sqlite3
import sys
from pathlib import Path


def probe() -> dict:
    mods = {m: importlib.util.find_spec(m) is not None
            for m in ("fitz", "pypdf", "PyPDF2", "pdfplumber", "bs4", "lxml", "PIL")}
    bins = {b: shutil.which(b) for b in
            ("pdftotext", "mutool", "qpdf", "gs", "sqlite3", "python3", "node")}
    dirs = {}
    for d in ("/input", "/app", "/app/work", "/app/output", "/skills/weekly-skill"):
        p = Path(d)
        dirs[d] = {"exists": p.is_dir(),
                   "writable": os.access(d, os.W_OK) if p.exists() else False}
    routes = []
    if bins.get("pdftotext"):
        routes.append("pdftotext")
    for m in ("fitz", "pypdf", "PyPDF2", "pdfplumber"):
        if mods.get(m):
            routes.append(m)
    routes.append("builtin-pdf-fallback")
    return {
        "python": sys.version.split()[0],
        "platform": sys.platform,
        "sqlite3": sqlite3.sqlite_version,
        "modules": mods,
        "binaries": bins,
        "pdf_routes": routes,
        "dirs": dirs,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    rep = probe()
    out = Path(a.out) if a.out else Path(a.work) / "env_report.json"
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(rep, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    except OSError:
        pass
    print("python:", rep["python"], "| sqlite:", rep["sqlite3"],
          "| pdf routes:", ", ".join(rep["pdf_routes"]))
    print("report:", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
