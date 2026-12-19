#!/usr/bin/env python3
"""probe_env.py — report runtime facts and the input inventory (no network, no writes outside --work)."""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import citationlib as L


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    a = ap.parse_args()
    inp = Path(a.input)
    files = []
    if inp.exists():
        for p in sorted(inp.rglob("*")):
            if p.is_file():
                files.append({
                    "rel": str(p.relative_to(inp)),
                    "bytes": p.stat().st_size,
                    "ext": p.suffix.lower(),
                })
    info = {
        "python": sys.version.split()[0],
        "implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "stdlib_only": True,
        "network_used": False,
        "input_dir": str(inp),
        "input_exists": inp.exists(),
        "input_files": files,
        "n_input_files": len(files),
        "work_dir": a.work,
        "output_dir": a.output,
        "write_work": os.access(Path(a.work).exists() and a.work or ".", os.W_OK),
        "tools": {"python3": shutil.which("python3") or "", "git": shutil.which("git") or ""},
    }
    L.ensure_dir(a.work)
    L.write_json(Path(a.work) / "env.json", info)
    print("ENV python=%s stdlib_only=True network_used=False" % info["python"])
    print("INPUT dir=%s files=%d" % (a.input, len(files)))
    for f in files:
        print("  - %s (%d bytes)" % (f["rel"], f["bytes"]))
    print("WORK dir=%s writable=%s" % (a.work, info["write_work"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
