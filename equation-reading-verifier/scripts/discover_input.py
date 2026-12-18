#!/usr/bin/env python3
"""Discover /input: case_id, output_contract, task.md, material files. Writes input_manifest.json."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from skillkit import discover_input, write_json  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    manifest = discover_input(args.input)
    manifest.pop("case", None)
    manifest["task_chars"] = len(manifest.get("task_md", ""))
    manifest.pop("task_md", None)
    write_json(work / "input_manifest.json", manifest)
    print("CASE_ID:", manifest["case_id"])
    print("CASE_JSON:", manifest.get("case_path"))
    print("TASK_MD:", manifest["task_chars"], "chars")
    print("OUTPUT_CONTRACT:", list(manifest.get("output_contract", {}).keys()) or "(none)")
    for f in manifest["files"]:
        print(f"  {f['rel']}  [{f['kind']}, {f['bytes']} bytes]")
    print("N_FILES:", len(manifest["files"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
