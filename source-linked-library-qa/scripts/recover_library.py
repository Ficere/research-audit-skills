#!/usr/bin/env python3
"""Recovery / organization operations on a COPY of the library (never /input):

- copy readable files into <work>/recovered/library (full mirror)
- classify by version: current / superseded / draft / archived / unknown / duplicates
- resolve aliases to document ids, record unreadable/restricted files and
  extraction failures instead of silently dropping them
- optional repair_plan.json: canonical_override, alias_add, exclude
Writes <work>/library_ops.json and <work>/recovered/recovery_report.json.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from libqa import now_iso, read_json, sha256_file, write_json  # noqa: E402

BUCKET = {"current": "current", "current_inferred": "current", "superseded": "superseded",
          "superseded_inferred": "superseded", "draft": "drafts", "archived": "archived",
          "unknown": "unclassified", "restricted": "restricted"}


def safe(s):
    return "".join(c if c.isalnum() or c in "._-" else "_" for c in str(s))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    root, work = Path(a.input), Path(a.work)
    inv = read_json(work / "library_inventory.json", {}) or {}
    plan = read_json(work / "repair_plan.json", {}) or {}
    rec = work / "recovered"
    if rec.exists():
        shutil.rmtree(rec)
    rec.mkdir(parents=True)
    ops, issues = [], []
    n = 0

    def op(kind, target, detail, source=None, result="ok", evidence=None):
        nonlocal n
        n += 1
        ops.append({"op_id": f"OP{n:03d}", "op": kind, "target": target, "detail": detail,
                    "source": source, "result": result, "evidence": evidence})

    docs = inv.get("docs", [])
    by_path = {d["path"]: d for d in docs}
    overrides = plan.get("canonical_override") or {}
    excludes = set(plan.get("exclude") or [])
    extra_aliases = plan.get("alias_add") or {}

    for d in docs:
        rel = d["path"]
        if d["kind"] in ("control", "metadata"):
            continue
        if rel in excludes:
            op("exclude", rel, "excluded by repair_plan", source=rel, result="skipped",
               evidence="repair_plan.json#exclude")
            continue
        src = root / rel
        if not d.get("readable"):
            op("skip_unreadable", rel, d.get("access_reason") or "unreadable", source=rel,
               result="skipped", evidence="library_inventory.json#issues")
            issues.append({"path": rel, "issue": "unreadable", "reason": d.get("access_reason")})
            continue
        try:
            dst = rec / "library" / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            ok = sha256_file(dst) == d.get("sha256")
            op("copy_mirror", rel, f"copied to recovered/library/{rel}", source=rel,
               result="ok" if ok else "hash_mismatch",
               evidence=f"sha256:{d.get('sha256')}")
            if not ok:
                issues.append({"path": rel, "issue": "copy_hash_mismatch"})
        except OSError as e:
            op("copy_mirror", rel, f"copy failed: {e}", source=rel, result="failed")
            issues.append({"path": rel, "issue": "copy_failed", "reason": str(e)})
            continue

        if d["kind"] in ("document", "version_notes") and d.get("extraction", {}).get("error"):
            issues.append({"path": rel, "issue": "extraction_error", "reason": d["extraction"]["error"]})
            op("index_skip", rel, d["extraction"]["error"], source=rel, result="failed",
               evidence=f"{rel}")

        # classify (skip version_notes from canonical classification)
        if d["kind"] == "version_notes":
            continue
        status = str(d.get("version_status"))
        lid = str(d.get("logical_id"))
        if lid in overrides and rel == overrides[lid]:
            status = "current"
            op("canonical_override", rel, f"plan overrides current version for logical {lid}",
               source=rel, result="ok", evidence="repair_plan.json#canonical_override")
        bucket = BUCKET.get(status, "unclassified")
        if d.get("duplicate_of"):
            bucket = "duplicates"
        dst2 = rec / bucket / safe(lid) / Path(rel).name
        try:
            dst2.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst2)
            inf = " (inferred from version order; verify notes)" if status.endswith("_inferred") else ""
            op("classify", rel, f"status={status} -> recovered/{bucket}/{safe(lid)}/{Path(rel).name}{inf}",
               source=rel, result="ok" if not status.endswith("_inferred") else "inferred",
               evidence=d.get("status_source") or f"{rel}#metadata")
            if d.get("duplicate_of"):
                op("dedupe", rel, f"duplicate of {d['duplicate_of']} (same sha256); kept canonical copy only in current/superseded buckets",
                   source=rel, result="ok", evidence=f"sha256:{d.get('sha256')}")
        except OSError as e:
            op("classify", rel, f"copy failed: {e}", source=rel, result="failed")

    aliases = {}
    for alias, info in (inv.get("alias_map") or {}).items():
        targets = info.get("targets") or []
        ids = info.get("doc_ids") or []
        resolved = [by_path[t] for t in targets if t in by_path]
        aliases[alias] = {"targets": targets, "doc_ids": ids,
                          "resolved_status": [t.get("version_status") for t in resolved],
                          "resolved_logical": [t.get("logical_id") for t in resolved]}
        op("alias_resolve", alias, f"alias -> {targets} (doc_ids={ids}, status={aliases[alias]['resolved_status']})",
           source="library_inventory.json#alias_map", result="ok" if ids else "unresolved",
           evidence="library_inventory.json#alias_map")
    for alias, tgt in extra_aliases.items():
        aliases[str(alias)] = {"targets": [str(tgt)], "doc_ids": [by_path[str(tgt)]["doc_id"]] if str(tgt) in by_path else [],
                               "added_by": "repair_plan"}
        op("alias_add", str(alias), f"added alias -> {tgt}", source="repair_plan.json#alias_add",
           result="ok" if str(tgt) in by_path else "unresolved")

    write_json(rec / "aliases.json", {"generated_at": now_iso(), "aliases": aliases})
    report = {
        "generated_at": now_iso(), "input_root": str(root),
        "recovered_root": str(rec),
        "operations": ops,
        "summary": {
            "operations": len(ops),
            "by_op": {k: sum(1 for x in ops if x["op"] == k) for k in sorted({x["op"] for x in ops})},
            "by_result": {k: sum(1 for x in ops if x["result"] == k) for k in sorted({x["result"] for x in ops})},
            "unreadable": [i["path"] for i in issues if i["issue"] == "unreadable"],
            "issues": issues,
            "aliases": len(aliases),
        },
        "recovered_layout": {
            "current": "recovered/current/<logical_id>/<file>",
            "superseded": "recovered/superseded/<logical_id>/<file>",
            "drafts": "recovered/drafts/<logical_id>/<file>",
            "archived": "recovered/archived/<logical_id>/<file>",
            "duplicates": "recovered/duplicates/<logical_id>/<file>",
            "unclassified": "recovered/unclassified/<logical_id>/<file>",
        },
    }
    write_json(work / "library_ops.json", report)
    write_json(rec / "recovery_report.json", report)
    print("RECOVER " + json.dumps({"summary": report["summary"], "recovered_root": str(rec)},
                                  ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
