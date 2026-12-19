#!/usr/bin/env python3
"""Capture an honest, portable environment snapshot for the reproduction run.

Usage: python3 probe_env.py --work /app/work [--input /input]
Writes <work>/env_snapshot.json and prints a compact summary.
"""
from __future__ import annotations

import argparse
import importlib.metadata as md
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from reprolib import now_iso, read_json, write_json  # noqa: E402

PKGS = ["numpy", "scipy", "pandas", "scikit-learn", "statsmodels", "matplotlib",
        "sympy", "torch", "jax", "numba", "pytest"]


def pkg_version(name: str) -> str | None:
    try:
        return md.version(name)
    except Exception:
        return None


def git_commit(path: Path) -> str | None:
    if not (path / ".git").exists() and not (path.parent / ".git").exists():
        return None
    try:
        out = subprocess.run(["git", "-C", str(path), "rev-parse", "HEAD"],
                             capture_output=True, text=True, timeout=5)
        return out.stdout.strip() or None
    except Exception:
        return None


def declared_from_case(case: dict):
    """Best-effort extraction of environment/tolerance declarations from case.json."""
    out = {"declared_environment": None, "declared_tolerances": None, "notes": []}
    if not isinstance(case, dict):
        return out
    for key in ("environment", "paper_environment", "runtime", "declared_environment"):
        if isinstance(case.get(key), dict):
            out["declared_environment"] = case[key]
            break
    for key in ("tolerances", "declared_tolerances", "tolerance", "acceptance_tolerances"):
        if case.get(key) is not None:
            out["declared_tolerances"] = case[key]
            out["notes"].append(f"{key} found in case.json")
            break
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--input", default="/input")
    a = ap.parse_args()
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)

    case = read_json(Path(a.input) / "case.json", {}) or {}
    snap = {
        "captured_at": now_iso(),
        "python": {
            "version": sys.version.split()[0],
            "executable": sys.executable,
            "implementation": platform.python_implementation(),
        },
        "platform": {
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
            "processor": platform.processor(),
            "mac_ver": platform.mac_ver()[0] if platform.system() == "Darwin" else None,
        },
        "cpu_count": os.cpu_count(),
        "gpu": None,
        "tools": {name: shutil.which(name) for name in
                  ["python3", "pip3", "pdftotext", "pandoc", "Rscript", "julia", "octave", "git"]},
        "packages": {p: pkg_version(p) for p in PKGS},
        "env": {k: os.environ.get(k) for k in
                ["PYTHONHASHSEED", "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS",
                 "MKL_NUM_THREADS", "CUDA_VISIBLE_DEVICES", "MPLBACKEND", "LC_ALL", "TZ"]},
        "git_commit": git_commit(Path(a.input)),
        "case_declarations": declared_from_case(case),
    }
    try:
        import torch  # noqa: F401
        if torch.cuda.is_available():
            snap["gpu"] = [torch.cuda.get_device_name(i) for i in range(torch.cuda.device_count())]
    except Exception:
        pass
    write_json(work / "env_snapshot.json", snap)
    print("ENV " + json.dumps({
        "python": snap["python"]["version"], "platform": snap["platform"]["system"],
        "cpu": snap["cpu_count"], "gpu": snap["gpu"],
        "packages": {k: v for k, v in snap["packages"].items() if v},
        "case_declarations": {k: bool(v) for k, v in snap["case_declarations"].items() if k != "notes"},
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
