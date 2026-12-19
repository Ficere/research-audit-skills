#!/usr/bin/env python3
"""Hard gates for the applied library before assembly.

Checks:
  * every input file is accounted for (manifest exactly once) and /input is unmodified;
  * every final_path exists with matching sha256; final paths unique and safe (no traversal,
    no illegal chars, length <= 180);
  * duplicates and non-canonical versions are archived (never deleted) and point to a
    canonical file in the manifest; version families have exactly one canonical;
  * supplements/errata point to parent works; unreadable files are in _quarantine with status;
  * admin/metadata files are in _admin;
  * tags are normalized (<=8, lowercase, no duplicates);
  * metadata values carry a source; DOI syntax; no field without provenance;
  * the journal is reversible: simulating reverse moves restores every original path+sha;
  * search results reference existing files.

Writes <work>/validation.json; exits 1 on violations.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from srclib import jdump, jload, sha256_file

DOI_RX = re.compile(r"^10\.\d{4,9}/\S+$")
SAFE_NAME = re.compile(r"[\\/:*?\"<>|#%{}^~`$!@+;=,]")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    a = ap.parse_args()
    inp, work, out = Path(a.input), Path(a.work), Path(a.output)
    brief = jload(work / "brief.json", {}) or {}
    files = jload(work / "files.json", []) or []
    plan = jload(work / "plan.json", {}) or {}
    apply_result = jload(work / "apply_result.json", {}) or {}
    manifest = (jload(work / "manifest.json", {}) or {}).get("records", [])
    records_payload = jload(work / "records.json", {}) or {}
    rec_by_id = {r["file_id"]: r for r in records_payload.get("records", [])}
    index = jload(work / "index.json", {}) or {}
    search = jload(work / "search_results.json", {}) or {}
    lib = out / "library"
    if not lib.is_dir() and apply_result.get("library_dir"):
        lib = Path(apply_result["library_dir"])
    input_root = Path(brief.get("library_dir") or inp)
    passed, violations, warnings = [], [], []

    def ok(n):
        passed.append(n)

    def bad(n, d):
        violations.append({"check": n, "detail": str(d)[:400]})

    # 1. every input file accounted for
    in_files = {f["path"]: f for f in files if f.get("role") != "task_or_case"}
    m_by_id = {r["file_id"]: r for r in manifest}
    if len(m_by_id) != len(in_files):
        bad("manifest:count", f"manifest has {len(m_by_id)} records but input has {len(in_files)} files")
    for f in files:
        if f.get("role") == "task_or_case":
            continue
        r = m_by_id.get(f["file_id"])
        if not r:
            bad(f"manifest:missing:{f['file_id']}", f"input file {f['path']} is not in manifest")
            continue
        if r["sha256"] != f["sha256"] or r["original_path"] != f["path"]:
            bad(f"manifest:identity:{f['file_id']}", "sha256/original_path mismatch with input inventory")
        # input unchanged
        src = input_root / f["path"]
        if not src.is_file() or sha256_file(src) != f["sha256"]:
            bad("input:unmodified", f"/input file {f['path']} missing or changed (must stay read-only)")
    ok("input files accounted for and /input unmodified")

    # 2. final files exist, hashes, uniqueness, safety
    finals = set()
    for r in manifest:
        fp = r["final_path"]
        if fp in finals:
            bad(f"final:duplicate_path:{fp}", "two records share a final_path")
        finals.add(fp)
        p = lib / fp
        if not p.is_file():
            bad(f"final:missing:{fp}", "final file does not exist in the library")
            continue
        if sha256_file(p) != r["sha256"]:
            bad(f"final:hash:{fp}", "final file sha256 differs from input (content changed)")
        if any(part == ".." for part in Path(fp).parts) or fp.startswith("/"):
            bad(f"final:unsafe:{fp}", "path traversal / absolute path")
        if SAFE_NAME.search(Path(fp).name):
            bad(f"final:unsafe_name:{fp}", "final filename contains illegal characters")
        if len(Path(fp).name) > 180:
            bad(f"final:name_too_long:{fp}", f"filename length {len(Path(fp).name)} > 180")
        if r["role_final"] in {"metadata", "admin_notes"} and not fp.startswith("_admin/"):
            bad(f"admin:folder:{fp}", "metadata/admin file not under _admin/")
        if r["status"] != "ok" and r["role_final"] == "quarantined" and not fp.startswith("_quarantine/"):
            bad(f"quarantine:folder:{fp}", "unreadable file not under _quarantine/")
        if r["role_final"] not in {"metadata", "admin_notes"} and r.get("doc_type") is None:
            bad(f"classify:{fp}", "document has no doc_type/category")
        if r["role_final"] == "document" and not r.get("tags"):
            warnings.append(f"{r['file_id']} has no tags")
        tags = r.get("tags") or []
        if len(tags) > 8:
            bad(f"tags:limit:{r['file_id']}", f"{len(tags)} tags > 8")
        if len(tags) != len(set(tags)) or any(t != t.lower() for t in tags):
            bad(f"tags:normalized:{r['file_id']}", "tags not lowercase/unique")
    ok(f"final files exist with matching hashes; {len(finals)} unique safe paths")

    # 3. duplicates / versions
    by_id = {r["file_id"]: r for r in manifest}
    for r in manifest:
        if r["role_final"] == "archived_duplicate":
            if not r.get("duplicate_of"):
                bad(f"dup:target:{r['file_id']}", "archived duplicate has no canonical target")
            elif r["duplicate_of"] not in by_id:
                bad(f"dup:target:{r['file_id']}", f"duplicate_of {r['duplicate_of']} not in manifest")
            elif by_id[r["duplicate_of"]].get("sha256") != r["sha256"]:
                bad(f"dup:hash:{r['file_id']}", "archived duplicate content differs from canonical (should be version, not duplicate)")
            if not r["final_path"].startswith("_archive/duplicates/"):
                bad(f"dup:folder:{r['file_id']}", "duplicate not under _archive/duplicates/")
        if r["role_final"] == "archived_version":
            if not r.get("family_id"):
                bad(f"version:family:{r['file_id']}", "archived version has no family")
            if not r["final_path"].startswith("_archive/versions/"):
                bad(f"version:folder:{r['file_id']}", "archived version not under _archive/versions/")
    for fam in plan.get("version_families", []):
        canon = fam["canonical_file_id"]
        if canon not in by_id:
            bad(f"family:canonical:{fam['family_id']}", "canonical file missing from manifest")
        else:
            if by_id[canon].get("role_final") in {"archived_duplicate", "archived_version"}:
                bad(f"family:canonical_archived:{fam['family_id']}", "canonical is itself archived")
        for m in fam.get("members", []):
            if m["file_id"] not in by_id:
                bad(f"family:member:{fam['family_id']}", f"member {m['file_id']} missing")
        # exactly one member kept as role_final document for non-supplement works
        kept = [m for m in fam.get("members", []) if by_id.get(m["file_id"], {}).get("role_final") == "document"]
        canon_role = by_id.get(canon, {}).get("role_final")
        if len(kept) != 1 and not (len(kept) == 0 and canon_role == "quarantined"):
            bad(f"family:kept:{fam['family_id']}", f"expected exactly 1 canonical document, got {len(kept)}"
                                                      f" (canonical role {canon_role})")
        for s in fam.get("supplements", []):
            if s not in by_id:
                bad(f"family:supplement:{fam['family_id']}", f"supplement {s} missing")
            elif by_id[s]["role_final"] != "supplement":
                bad(f"family:supplement_role:{fam['family_id']}", f"{s} is not role supplement")
    ok("duplicates archived with sha match, families have one canonical, supplements linked")

    # 4. metadata provenance
    for r in manifest:
        rid = r["file_id"]
        rec = rec_by_id.get(rid, {})
        fields = rec.get("fields", {}) or {}
        for fld, fv in fields.items():
            if isinstance(fv, dict) and fv.get("value") not in (None, "", []):
                if not fv.get("source"):
                    bad(f"provenance:{rid}:{fld}", "field value without source")
        if r.get("doi") and not DOI_RX.match(r["doi"]):
            bad(f"doi:syntax:{rid}", f"invalid DOI {r['doi']!r}")
        if r.get("status") != "ok" and r["role_final"] != "quarantined":
            bad(f"status:{rid}", f"unreadable status {r['status']} but role_final={r['role_final']}")
        if r["status"] != "ok" and not r.get("recovered_fields") and rec.get("fields"):
            warnings.append(f"{rid}: unreadable file has metadata fields but recovered_fields empty")
    ok("metadata fields carry provenance; DOIs syntax-valid; unreadable files quarantined")

    # 5. journal reversibility
    journal = (jload(lib / "_journal.json", {}) or {}).get("operations", [])
    if not journal:
        bad("journal:empty", "no journal operations found")
    sim = {r["final_path"]: r["sha256"] for r in manifest}
    for op in reversed(journal):
        if op.get("action") == "move":
            fp, op_orig = op["final_path"], op["original_path"]
            if fp in sim:
                sha = sim.pop(fp)
                sim[op_orig] = sha
    expected = {f["path"]: f["sha256"] for f in files if f.get("role") != "task_or_case"}
    if sim != expected:
        missing = sorted(set(expected) - set(sim))[:5]
        extra = sorted(set(sim) - set(expected))[:5]
        diff = [k for k in set(sim) & set(expected) if sim[k] != expected[k]][:5]
        bad("journal:reversible", f"reverse simulation differs from original library: missing={missing} extra={extra} hash_diff={diff}")
    else:
        ok("journal reverse simulation restores all original paths/hashes")
    for r in manifest:
        if r["final_path"] != r["original_path"]:
            hit = [op for op in journal if op.get("file_id") == r["file_id"] and op.get("final_path") == r["final_path"]]
            if not hit:
                bad(f"journal:coverage:{r['file_id']}", "moved file has no journal entry with its final path")
    # 6. searches reference existing files
    for q in search.get("queries", []):
        for m in q.get("matches", []):
            if m.get("file_id") not in by_id:
                bad(f"search:{q.get('query')}", f"match {m.get('file_id')} not in manifest")
            elif m.get("final_path") != by_id[m["file_id"]]["final_path"]:
                bad(f"search:path:{q.get('query')}", "search result path differs from manifest")
    ok(f"search results reference existing files ({search.get('n_queries', 0)} queries)")

    status = "PASS" if not violations else "FAIL"
    outv = {"status": status, "n_passed": len(passed), "n_violations": len(violations),
            "violations": violations, "warnings": warnings[:40], "passed": passed,
            "n_manifest": len(manifest), "n_input_files": len(in_files),
            "note": "Gate checks invariants (presence, hashes, uniqueness, provenance, reversibility, queries); "
                    "semantic classification/naming quality still needs human review against the task rules."}
    jdump(work / "validation.json", outv)
    print("VALIDATION", status, f"passed={len(passed)} violations={len(violations)} manifest={len(manifest)}")
    for v in violations[:15]:
        print("  VIOLATION", v["check"], "::", v["detail"][:240])
    print("WROTE", work / "validation.json")
    sys.exit(0 if not violations else 1)


if __name__ == "__main__":
    sys.exit(main())
