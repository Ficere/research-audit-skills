#!/usr/bin/env python3
"""Probe the runtime: Python, PDF/OCR/LaTeX tools, modules, environment/resources.yaml."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from skillkit import probe_env, write_json  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    report = probe_env(args.input, str(work))
    write_json(work / "env_report.json", report)
    print("PYTHON:", report["python"])
    print("TOOLS:", {k: bool(v) for k, v in report["tools"].items()})
    print("PY_MODULES:", report["python_modules"])
    print("PDF_ROUTE:", report["pdf_route"], "| DOCX_ROUTE:", report["docx_route"])
    if report.get("resources_yaml"):
        print("RESOURCES_YAML:", report["resources_yaml"]["path"], len(report["resources_yaml"]["content"]), "chars")
    else:
        print("RESOURCES_YAML: not found (looked in /input/environment, /app/environment, /environment)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
