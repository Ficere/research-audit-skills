#!/usr/bin/env python3
"""run_all.py — run the full research-question search workflow in order.

  probe_env -> read_case -> decompose_question -> collect_results -> screen_records
            -> assess_results -> assemble_outputs -> validate_output

Exit code is non-zero only when validate_output fails. Missing question/records do not crash:
assemble_outputs writes an honest failed deliverable.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

SD = Path(__file__).resolve().parent


def run(script, args):
    print("== %s" % script)
    return subprocess.call([sys.executable, str(SD / script)] + args)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    ap.add_argument("--skip-validate", action="store_true")
    a = ap.parse_args()
    run("probe_env.py", ["--input", a.input, "--work", a.work, "--output", a.output])
    run("read_case.py", ["--input", a.input, "--work", a.work])
    run("decompose_question.py", ["--input", a.input, "--work", a.work])
    run("collect_results.py", ["--input", a.input, "--work", a.work])
    run("screen_records.py", ["--work", a.work])
    run("assess_results.py", ["--input", a.input, "--work", a.work])
    run("assemble_outputs.py", ["--input", a.input, "--work", a.work, "--output", a.output])
    if a.skip_validate:
        return 0
    return run("validate_output.py", ["--input", a.input, "--work", a.work, "--output", a.output])


if __name__ == "__main__":
    sys.exit(main())
