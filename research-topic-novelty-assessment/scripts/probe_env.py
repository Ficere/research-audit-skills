#!/usr/bin/env python3
"""Record a portable environment snapshot (stdlib only)."""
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
from assesslib import now_iso, write_json  # noqa: E402

PKGS = ["numpy", "scipy", "pandas", "scikit-learn", "requests", "sympy", "torch"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--input", default="/input")
    a = ap.parse_args()
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    pkgs = {}
    for p in PKGS:
        try:
            pkgs[p] = md.version(p)
        except Exception:
            pkgs[p] = None
    snap = {
        "captured_at": now_iso(),
        "python": {"version": sys.version.split()[0], "executable": sys.executable,
                   "implementation": platform.python_implementation()},
        "platform": {"system": platform.system(), "release": platform.release(),
                     "machine": platform.machine()},
        "cpu_count": os.cpu_count(),
        "tools": {t: shutil.which(t) for t in
                  ["python3", "curl", "pdftotext", "pandoc", "git", "node"]},
        "packages": pkgs,
        "env": {k: os.environ.get(k) for k in ["PYTHONHASHSEED", "TZ", "LANG"]},
    }
    write_json(work / "env_snapshot.json", snap)
    print("ENV " + json.dumps({"python": snap["python"]["version"],
                               "system": snap["platform"]["system"],
                               "packages": {k: v for k, v in pkgs.items() if v},
                               "tools": {k: bool(v) for k, v in snap["tools"].items()}},
                              ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
