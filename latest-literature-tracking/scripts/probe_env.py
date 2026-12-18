#!/usr/bin/env python3
"""Probe runtime environment for literature tracking (stdlib only)."""
from __future__ import annotations

import argparse
import importlib.util
import json
import platform
import shutil
import sys
from pathlib import Path


def which(n):
    return shutil.which(n) or ""


def has(m):
    try:
        return bool(importlib.util.find_spec(m))
    except Exception:
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    info = {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "tools": {b: which(b) for b in ["curl", "wget", "git", "jq", "pdftotext", "tesseract"]},
        "modules": {m: has(m) for m in ["requests", "feedparser", "bs4", "pandas", "yaml", "dateutil"]},
        "network": "not probed here; this skill is designed for offline case inputs. Use runtime network tools only if the platform provides them.",
        "routes": {
            "ingest": "stdlib-json-csv",
            "engine": "stdlib-deterministic",
            "timezone": "zoneinfo" if has("zoneinfo") else "stdlib",
        },
    }
    (work / "environment.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    print("PYTHON", info["python"])
    for k, v in info["routes"].items():
        print(f"ROUTE {k}={v}")
    print("TOOLS", " ".join(k for k, v in info["tools"].items() if v) or "(none)")
    print("MODULES", " ".join(k for k, v in info["modules"].items() if v) or "(none)")
    print("WROTE", work / "environment.json")


if __name__ == "__main__":
    main()
