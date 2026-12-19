#!/usr/bin/env python3
"""Reverse an applied library plan using the journal (final_path -> original_path).

Moves files back in reverse operation order, verifies sha256 for each restored file,
removes empty directories, and writes _rollback_log.json (+ <output>/rollback_log.json if
--output given). Never deletes content: conflicting destinations are reported and left
untouched for manual resolution.

Usage: rollback.py --library /app/output/library [--output /app/output]
"""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from srclib import jdump, jload, sha256_file


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--library", default="/app/output/library")
    ap.add_argument("--output", default="")
    a = ap.parse_args()
    lib = Path(a.library)
    journal_path = lib / "_journal.json"
    if not journal_path.is_file():
        print("NO_JOURNAL", journal_path)
        return 2
    j = jload(journal_path, {}) or {}
    ops = j.get("operations", [])
    manifest = (jload(lib / "_manifest.json", {}) or {}).get("records", [])
    by_id = {r["file_id"]: r for r in manifest}
    log = []
    restored, conflicts = 0, 0
    for op in reversed(ops):
        if op.get("action") not in {"move"}:
            log.append({"file_id": op.get("file_id"), "action": op.get("action"), "result": "noop"})
            continue
        final = lib / op["final_path"]
        orig = lib / op["original_path"]
        sha = op.get("sha256") or by_id.get(op["file_id"], {}).get("sha256")
        rec = {"file_id": op.get("file_id"), "final_path": op["final_path"], "original_path": op["original_path"],
               "sha256": sha}
        if not final.is_file():
            if orig.is_file() and sha and sha256_file(orig) == sha:
                rec["result"] = "already_restored"
                restored += 1
            else:
                rec["result"] = "missing_final_and_original"
                conflicts += 1
            log.append(rec)
            continue
        if orig.exists():
            if sha and sha256_file(orig) == sha and sha == sha256_file(final):
                rec["result"] = "original_already_identical"
                rec["note"] = "final kept as archive copy (no deletion)"
                restored += 1
            else:
                rec["result"] = "conflict_destination_exists"
                conflicts += 1
            log.append(rec)
            continue
        orig.parent.mkdir(parents=True, exist_ok=True)
        os.replace(final, orig)
        actual = sha256_file(orig)
        if sha and actual != sha:
            rec["result"] = "hash_mismatch_after_move"
            conflicts += 1
        else:
            rec["result"] = "restored"
            restored += 1
        log.append(rec)
    # remove empty directories created by the plan (keep library root)
    removed_dirs = 0
    for d in sorted([p for p in lib.rglob("*") if p.is_dir()], key=lambda p: len(p.parts), reverse=True):
        if d.name in {"_archive", "_inprogress"}:
            continue
        try:
            d.rmdir()
            removed_dirs += 1
        except OSError:
            pass
    out = {"library": str(lib), "rolled_back_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "n_ops": len(ops), "n_restored": restored, "n_conflicts": conflicts,
           "n_empty_dirs_removed": removed_dirs, "operations": log,
           "note": "Rollback restores original_path for every move; files are moved, never deleted. "
                   "Conflicting destinations are left untouched."}
    jdump(lib / "_rollback_log.json", out)
    if a.output:
        jdump(Path(a.output) / "rollback_log.json", out)
    print(f"ROLLBACK restored={restored} conflicts={conflicts} ops={len(ops)}")
    for x in log:
        if x.get("result") not in {"restored", "noop", "already_restored"}:
            print("  ", x.get("file_id"), x.get("result"), x.get("final_path"))
    return 0 if conflicts == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
