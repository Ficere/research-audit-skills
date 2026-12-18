#!/usr/bin/env python3
"""Probe the runtime: python version, PDF text backends, writable dirs, fonts.

Usage:
    python3 scripts/probe_env.py [--work DIR] [--out JSON]

Writes <work>/env_report.json and prints a short human summary. Never fails hard:
all probes are best-effort and reported as booleans/strings.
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
    py = sys.version.split()[0]
    mods = {}
    for m in ("fitz", "pypdf", "PyPDF2", "pdfplumber", "pdfminer", "docx", "PIL", "yaml"):
        mods[m] = importlib.util.find_spec(m) is not None
    bins = {}
    for b in ("pdftotext", "pdfinfo", "python3", "node", "git", "curl"):
        bins[b] = shutil.which(b)
    fonts = []
    for d in ("/usr/share/fonts", "/usr/local/share/fonts", "/Library/Fonts",
              "/System/Library/Fonts", str(Path.home() / ".fonts")):
        p = Path(d)
        if p.is_dir():
            for f in list(p.rglob("*.ttf"))[:15] + list(p.rglob("*.otf"))[:15] + \
                     list(p.rglob("*.ttc"))[:10]:
                fonts.append(str(f))
        if len(fonts) >= 40:
            break
    cjk_fonts = [f for f in fonts if any(
        k in Path(f).name.lower() for k in ("cjk", "noto", "hei", "song", "unicode",
                                            "wqy", "simsun", "ming", "pingfang"))]
    dirs = {}
    for d in ("/input", "/app", "/app/work", "/app/output", "/skills/weekly-skill"):
        p = Path(d)
        dirs[d] = {"exists": p.is_dir(), "writable": os.access(d, os.W_OK) if p.exists() else False}
    return {
        "python": py,
        "platform": sys.platform,
        "modules": mods,
        "binaries": bins,
        "fonts_found": len(fonts),
        "cjk_fonts": cjk_fonts[:10],
        "dirs": dirs,
        "pdf_backends": ([b for b in ("pdftotext",) if bins.get(b)]
                         + [m for m in ("fitz", "pypdf", "PyPDF2", "pdfplumber", "pdfminer")
                            if mods.get(m)]
                         + ["builtin-fallback"]),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    rep = probe()
    work = Path(a.work)
    out = Path(a.out) if a.out else work / "env_report.json"
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass
    print("python:", rep["python"], "| pdf backends:", ", ".join(rep["pdf_backends"]))
    print("cjk fonts:", len(rep["cjk_fonts"]), "| dirs:",
          ", ".join(f"{d}={'ok' if v['exists'] else 'missing'}" for d, v in rep["dirs"].items()))
    print("report:", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
