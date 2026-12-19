#!/usr/bin/env python3
"""Apply the plan to a working copy of the library under <output>/library.

Safety:
  * /input is read-only and never modified (sources are copied into library/_inprogress first);
  * nothing is deleted: duplicates and non-canonical versions are moved into _archive/…;
  * every move is recorded in <library>/_journal.json with original/final paths and sha256;
  * rerunning with the same plan is idempotent (no-op; manifest regenerated);
  * a different plan moves the previous working copy aside to _superseded/<hash> before rebuilding.

Outputs: <output>/library/*, <work>/apply_result.json, <output>/journal.json
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from srclib import jdump, jload, sha256_file


def plan_hash(plan, files):
    h = hashlib.sha256()
    h.update(json.dumps(plan.get("rules"), ensure_ascii=False, sort_keys=True).encode())
    for r in sorted(plan.get("records", []), key=lambda x: x["file_id"]):
        h.update((r["file_id"] + "|" + r["sha256"] + "|" + r["final_path"]).encode())
    for f in sorted(files, key=lambda x: x["path"]):
        h.update((f["path"] + "|" + f["sha256"]).encode())
    return h.hexdigest()


def write_csv(path: Path, rows, cols):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({c: (json.dumps(r.get(c), ensure_ascii=False) if isinstance(r.get(c), (list, dict)) else r.get(c))
                        for c in cols})


def build_index(records, relations, aliases):
    idx = []
    for r in records:
        idx.append({
            "file_id": r["file_id"], "path": r["final_path"], "final_path": r["final_path"],
            "original_path": r["original_path"],
            "title": r.get("title"), "authors": r.get("authors"), "year": r.get("year"),
            "venue": r.get("venue"), "doi": r.get("doi"), "arxiv_id": r.get("arxiv_id"),
            "doc_type": r.get("doc_type"), "version": r.get("version"),
            "tags": r.get("tags", []), "keywords": r.get("keywords") or [],
            "status": r.get("status"), "role_final": r.get("role_final"),
            "sha256": r["sha256"], "bytes": r["bytes"],
            "duplicate_of": r.get("duplicate_of"), "family_id": r.get("family_id"),
            "aliases": r.get("aliases", []), "abstract": None,
        })
    return {"records": idx, "relations": relations, "aliases": aliases,
            "n": len(idx), "note": "Index of final library paths; searchable by query_library.py."}


def do_apply(plan, files, input_root, lib_dir, plan_h):
    lib_dir.mkdir(parents=True, exist_ok=True)
    stage = lib_dir / "_inprogress"
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True)
    journal = []
    # copy every input file into the staging area first (no modification of /input)
    by_id = {r["file_id"]: r for r in plan["records"]}
    missing_src = []
    for f in files:
        fid = f["file_id"]
        rec = by_id.get(fid)
        if not rec:
            # include unexpected files under _unlisted/ so nothing is lost
            dst = stage / "_unlisted" / f["path"]
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(input_root / f["path"], dst)
            continue
        src = input_root / f["path"]
        if not src.is_file():
            missing_src.append(f["path"])
            continue
        dst = stage / f["path"]
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        if sha256_file(dst) != f["sha256"]:
            raise SystemExit(f"copy hash mismatch for {f['path']} (source changed while copying?)")
    if missing_src:
        raise SystemExit(f"input files missing: {missing_src}")
    # apply moves in deterministic order (documents first, admin last)
    order = sorted(plan["records"], key=lambda r: (0 if r["role_final"] not in {"metadata", "admin_notes"} else 1,
                                                    r["file_id"]))
    for rec in order:
        src = stage / rec["original_path"]
        if not src.is_file():
            continue
        dst = lib_dir / rec["final_path"]
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.exists():
            # never overwrite: if identical hash, keep existing and record skip; else disambiguate
            if sha256_file(dst) == rec["sha256"]:
                journal.append({"seq": len(journal) + 1, "file_id": rec["file_id"], "action": "skip_existing_identical",
                                "original_path": rec["original_path"], "staged_path": f"_inprogress/{rec['original_path']}",
                                "final_path": rec["final_path"], "sha256": rec["sha256"],
                                "reason": "destination already has identical content (idempotent)"})
                src.unlink()
                continue
            base = dst.with_name(dst.stem + "-" + rec["sha256"][:8] + dst.suffix)
            dst = base
            rec["final_path"] = f"{dst.parent.relative_to(lib_dir).as_posix()}/{dst.name}"
        os.replace(src, dst)
        journal.append({"seq": len(journal) + 1, "file_id": rec["file_id"], "action": "move",
                        "original_path": rec["original_path"], "staged_path": f"_inprogress/{rec['original_path']}",
                        "final_path": rec["final_path"], "sha256": rec["sha256"],
                        "reason": rec.get("reason", ""), "reversible": True})
    # remove empty staging dirs
    for d in sorted([p for p in stage.rglob("*") if p.is_dir()], key=lambda p: len(p.parts), reverse=True):
        try:
            d.rmdir()
        except OSError:
            pass
    try:
        stage.rmdir()
    except OSError:
        pass
    # manifest + state
    manifest = []
    for rec in plan["records"]:
        p = lib_dir / rec["final_path"]
        exists = p.is_file()
        actual_sha = sha256_file(p) if exists else None
        manifest.append({
            "file_id": rec["file_id"], "original_path": rec["original_path"], "final_path": rec["final_path"],
            "library_path": str(p), "exists": exists, "sha256": rec["sha256"], "actual_sha256": actual_sha,
            "bytes": rec["bytes"], "action": rec["action"], "role_final": rec["role_final"],
            "category": rec["category"], "folder": rec["folder"], "tags": rec["tags"],
            "doc_type": rec["doc_type"], "version": rec["version"], "title": rec["title"],
            "authors": rec["authors"], "year": rec["year"], "venue": rec["venue"], "doi": rec["doi"],
            "arxiv_id": rec["arxiv_id"], "aliases": rec["aliases"], "status": rec["status"],
            "duplicate_of": rec.get("duplicate_of"), "family_id": rec.get("family_id"),
            "archive_reason": rec.get("archive_reason"), "naming_degraded": rec.get("naming_degraded"),
            "reason": rec.get("reason"), "inherited_from_parent": rec.get("inherited_from_parent"),
            "field_conflicts": rec.get("field_conflicts", []), "recovered_fields": rec.get("recovered_fields", []),
        })
    jdump(lib_dir / "_journal.json", {"library_root": str(lib_dir), "input_root": str(input_root),
                                      "plan_hash": plan_h, "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                      "operations": journal, "n_operations": len(journal),
                                      "rollback": "python3 scripts/rollback.py --library <library_dir> (moves final_path -> original_path in reverse order)"})
    jdump(lib_dir / "_manifest.json", {"n": len(manifest), "records": manifest})
    jdump(lib_dir / "_state.json", {"plan_hash": plan_h, "input_root": str(input_root),
                                    "applied_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                    "n_records": len(manifest)})
    return journal, manifest


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    a = ap.parse_args()
    work, out = Path(a.work), Path(a.output)
    out.mkdir(parents=True, exist_ok=True)
    brief = jload(work / "brief.json", {}) or {}
    plan = jload(work / "plan.json", {}) or {}
    files = jload(work / "files.json", []) or []
    input_root = Path(brief.get("library_dir") or a.input)
    lib_dir = out / "library"
    plan_h = plan_hash(plan, files)
    journal, manifest = [], []
    if lib_dir.exists():
        state = jload(lib_dir / "_state.json", {}) or {}
        if state.get("plan_hash") == plan_h and (lib_dir / "_manifest.json").is_file():
            # idempotent: reuse existing journal/manifest
            journal = (jload(lib_dir / "_journal.json", {}) or {}).get("operations", [])
            manifest = (jload(lib_dir / "_manifest.json", {}) or {}).get("records", [])
            mode = "idempotent_noop"
        else:
            old = jload(lib_dir / "_state.json", {}) or {}
            tag = (old.get("plan_hash") or "previous")[:8]
            sup = out / "_superseded" / f"library-{tag}"
            if sup.exists():
                shutil.rmtree(sup)
            sup.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(lib_dir), str(sup))
            journal, manifest = do_apply(plan, files, input_root, lib_dir, plan_h)
            mode = "rebuilt_previous_moved_aside"
    else:
        journal, manifest = do_apply(plan, files, input_root, lib_dir, plan_h)
        mode = "applied"
    result = {
        "library_dir": str(lib_dir), "mode": mode, "plan_hash": plan_h,
        "n_records": len(plan.get("records", [])), "n_journal_ops": len(journal),
        "n_final_exists": sum(1 for r in manifest if r.get("exists")),
        "n_hash_mismatch": sum(1 for r in manifest if r.get("exists") and r.get("actual_sha256") != r.get("sha256")),
        "n_archived_duplicates": sum(1 for r in manifest if r["role_final"] == "archived_duplicate"),
        "n_archived_versions": sum(1 for r in manifest if r["role_final"] == "archived_version"),
        "n_quarantined": sum(1 for r in manifest if r["role_final"] == "quarantined"),
        "n_admin": sum(1 for r in manifest if r["role_final"] in {"metadata", "admin_notes"}),
        "library_sha256": hashlib.sha256(json.dumps([(r["final_path"], r["sha256"]) for r in manifest],
                                                    sort_keys=True).encode()).hexdigest(),
        "journal": "_journal.json (inside library) and journal.json (output root)",
        "idempotent": mode == "idempotent_noop",
    }
    jdump(work / "apply_result.json", result)
    # copy journal to output root as well
    if (lib_dir / "_journal.json").is_file():
        shutil.copyfile(lib_dir / "_journal.json", out / "journal.json")
    # build/index
    relations = plan.get("relations", [])
    aliases = plan.get("aliases", {})
    index = build_index(manifest, relations, aliases)
    jdump(work / "index.json", index)
    # manifest csv (root)
    cols = ["file_id", "original_path", "final_path", "role_final", "category", "doc_type", "version",
            "status", "title", "authors", "year", "venue", "doi", "tags", "duplicate_of", "family_id",
            "sha256", "bytes", "reason"]
    write_csv(work / "manifest.csv", manifest, cols)
    jdump(work / "manifest.json", {"n": len(manifest), "records": manifest})
    print("APPLY", mode, "records", len(manifest), "journal", len(journal),
          "exists", result["n_final_exists"], "mismatch", result["n_hash_mismatch"],
          "dups", result["n_archived_duplicates"], "versions", result["n_archived_versions"],
          "quarantine", result["n_quarantined"], "admin", result["n_admin"])
    print("LIBRARY", lib_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
