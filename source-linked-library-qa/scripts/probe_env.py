#!/usr/bin/env python3
"""Environment probe: which text extractors are available for PDF/DOCX/HTML."""
from __future__ import annotations

import argparse
import importlib.metadata as md
import json
import os
import platform
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from libqa import now_iso, write_json  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--input", default="/input")
    a = ap.parse_args()
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    pkgs = {}
    for p in ["numpy", "pandas", "pypdf", "PyPDF2", "python-docx", "PyYAML", "chardet"]:
        try:
            pkgs[p] = md.version(p)
        except Exception:
            pkgs[p] = None
    tools = {t: shutil.which(t) for t in ["pdftotext", "pandoc", "unzip", "python3", "git"]}
    snap = {"captured_at": now_iso(),
            "python": {"version": sys.version.split()[0], "executable": sys.executable},
            "platform": {"system": platform.system(), "release": platform.release(),
                         "machine": platform.machine()},
            "cpu_count": os.cpu_count(), "tools": tools, "packages": pkgs,
            "extractors": {
                "text": True,
                "docx": "zipfile+xml (stdlib)",
                "pdf": "pdftotext" if tools.get("pdftotext") else ("pypdf" if pkgs.get("pypdf") else
                                                                    ("PyPDF2" if pkgs.get("PyPDF2") else None)),
                "html": "stdlib regex+unescape",
            }}
    write_json(work / "env_snapshot.json", snap)
    print("ENV " + json.dumps({"python": snap["python"]["version"],
                               "extractors": snap["extractors"],
                               "tools": {k: bool(v) for k, v in tools.items()}}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
