#!/usr/bin/env python3
"""run_all.py — run the full citation tracing workflow in order.

  probe_env -> read_case -> make_request -> collect_sources -> resolve_identity
            -> trace_graph -> assemble_outputs -> validate_output

Exit code is non-zero only when validate_output fails. Missing seed is not a crash:
trace_graph records status=failed and assemble_outputs writes an honest failed deliverable.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

SD = Path(__file__).resolve().parent


def run(script, args):
    cmd = [sys.executable, str(SD / script)] + args
    print("== %s" % script)
    return subprocess.call(cmd)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    ap.add_argument("--skip-validate", action="store_true")
    a = ap.parse_args()
    common = ["--work", a.work]
    run("probe_env.py", ["--input", a.input, "--work", a.work, "--output", a.output])
    run("read_case.py", ["--input", a.input, "--work", a.work])
    run("make_request.py", ["--input", a.input, "--work", a.work])
    run("collect_sources.py", ["--input", a.input] + common)
    rc = run("resolve_identity.py", common)
    if rc != 0:
        print("RUN_ALL resolved_identity failed rc=%d" % rc)
    run("trace_graph.py", common)
    run("assemble_outputs.py", ["--input", a.input] + common + ["--output", a.output])
    if a.skip_validate:
        return 0
    return run("validate_output.py", ["--input", a.input] + common + ["--output", a.output])


if __name__ == "__main__":
    sys.exit(main())
