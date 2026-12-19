#!/usr/bin/env python3
"""End-to-end self-check on the SYNTHETIC 9-file library example.

Runs the real pipeline (discover → extract → metadata → plan → apply → query → verify →
assemble), then tests rollback, idempotent rerun and negative gate cases. Python 3 stdlib only.

Usage: python3 scripts/selfcheck.py --work /tmp/library-selfcheck
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
sys.path.insert(0, str(HERE))
from srclib import jload, sha256_file

CHECKS = []


def check(name, cond, detail=""):
    CHECKS.append({"name": name, "ok": bool(cond), "detail": str(detail)[:300]})
    print(("PASS " if cond else "FAIL ") + name + (f" :: {detail}" if detail and not cond else ""))


def run(cmd, expect=0):
    r = subprocess.run([sys.executable] + cmd, capture_output=True, text=True)
    if expect is not None and r.returncode != expect:
        print("CMD FAILED:", " ".join(map(str, cmd)), "rc=", r.returncode)
        print((r.stdout + r.stderr)[-1500:])
    return r


def write_json(p: Path, obj):
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/tmp/library-selfcheck")
    a = ap.parse_args()
    base = Path(a.work)
    if base.exists():
        shutil.rmtree(base)
    w, o = base / "work", base / "out"
    w.mkdir(parents=True)
    case_dir = base / "case"
    shutil.copytree(SKILL / "examples" / "synthetic_case", case_dir)

    run([str(HERE / "probe_env.py"), "--work", str(w)])
    run([str(HERE / "discover_input.py"), "--input", str(case_dir), "--work", str(w)])
    run([str(HERE / "extract_docs.py"), "--input", str(case_dir), "--work", str(w)])
    run([str(HERE / "extract_metadata.py"), "--input", str(case_dir), "--work", str(w)])
    run([str(HERE / "plan_library.py"), "--work", str(w)])
    run([str(HERE / "apply_library.py"), "--input", str(case_dir), "--work", str(w), "--output", str(o)])
    run([str(HERE / "query_library.py"), "--input", str(case_dir), "--work", str(w), "--output", str(o)])
    r = run([str(HERE / "verify_library.py"), "--input", str(case_dir), "--work", str(w), "--output", str(o)], expect=0)
    run([str(HERE / "assemble_outputs.py"), "--input", str(case_dir), "--work", str(w), "--output", str(o)])

    brief = jload(w / "brief.json", {})
    files = jload(w / "files.json", [])
    records = jload(w / "records.json", {})
    plan = jload(w / "plan.json", {})
    manifest = (jload(w / "manifest.json", {}) or {}).get("records", [])
    apply_res = jload(w / "apply_result.json", {})
    index = jload(w / "index.json", {})
    search = jload(o / "search_results.json", {})
    val = jload(w / "validation.json", {})
    result = jload(o / "result.json", {})
    by_id = {r["file_id"]: r for r in manifest}
    rec_by_id = {r["file_id"]: r for r in records["records"]}
    plan_by_id = {r["file_id"]: r for r in plan["records"]}

    # ---------------- discovery / rules
    check("9 library files discovered", len(files) == 9, len(files))
    check("roles: 7 documents + metadata.csv + admin notes",
          sum(1 for f in files if f["role"] == "document") == 7
          and any(f["role"] == "metadata" for f in files) and any(f["role"] == "admin_notes" for f in files),
          [(f["path"], f["role"]) for f in files])
    check("naming template parsed from task.md", brief["rules"]["naming_template"] == "{first_author}-{year}-{short_title}",
          brief["rules"]["naming_template"])
    check("organize_by=type parsed from task.md", brief["rules"]["organize_by"] == "type", brief["rules"]["organize_by"])
    check("8 queries parsed from task.md Questions section", len(brief["rules"]["queries"]) == 8,
          brief["rules"]["queries"])

    # ---------------- metadata / relations / aliases
    by_path = {f["path"]: f["file_id"] for f in files}
    f_final, f_pre, f_dup, f_kim, f_sup, f_jones, f_scan = (by_path[p] for p in (
        "paper_final_v3.txt", "Smith2023_preprint.txt", "smith_2023_duplicate_copy.txt",
        "Kim2020_blue-light.txt", "supplementary_table_S1.txt", "Jones2021_memory.txt", "old_scan.txt"))
    check("published record: title/authors/year/venue/doi from metadata",
          rec_by_id[f_final]["title"] == "Rhythmic Light and Sleep Onset: A Randomized Crossover Trial"
          and rec_by_id[f_final]["doi"] == "10.5555/sleep.2024.001"
          and rec_by_id[f_final]["year"] == 2024
          and rec_by_id[f_final]["venue"] == "Journal of Sleep Research"
          and len(rec_by_id[f_final]["authors"]) == 3,
          (rec_by_id[f_final]["title"], rec_by_id[f_final]["doi"], rec_by_id[f_final]["authors"]))
    check("preprint version=preprint, doc_type=preprint, arxiv id present",
          rec_by_id[f_pre]["version"] == "preprint" and rec_by_id[f_pre]["doc_type"] == "preprint"
          and rec_by_id[f_pre]["arxiv_id"] == "2301.00001")
    check("old_scan status=empty and recovered title from metadata.csv",
          rec_by_id[f_scan]["status"] == "empty" and rec_by_id[f_scan]["title"] == "Archived Sleep Survey 1998"
          and "title" in rec_by_id[f_scan]["recovered_fields"],
          (rec_by_id[f_scan]["status"], rec_by_id[f_scan]["title"], rec_by_id[f_scan]["recovered_fields"]))
    rels = records["relations"]
    rel_types = {(x["type"], x["source_file"], x["target_file"]) for x in rels}
    check("admin relations parsed: published_version_of / supplement_to / duplicate_of",
          ("published_version_of", f_final, f_pre) in rel_types
          and ("supplement_to", f_sup, f_final) in rel_types
          and ("duplicate_of", f_dup, f_pre) in rel_types, rel_types)
    check("exact duplicate detected by sha256",
          by_id[f_dup]["duplicate_of"] == f_pre and by_id[f_dup]["sha256"] == by_id[f_pre]["sha256"])
    check("aliases include publisher_final.pdf and smith2023preprint",
          records["aliases"].get("publisher_final.pdf") == f_final
          and records["aliases"].get("smith2023preprint") == f_pre, records["aliases"])
    check("admin/metadata records have null title/doi (no garbage metadata)",
          rec_by_id[by_path["metadata.csv"]]["title"] is None and rec_by_id[by_path["README_versions.md"]]["title"] is None)

    # ---------------- plan
    check("published classified journal-article -> articles/",
          plan_by_id[f_final]["role_final"] == "document" and plan_by_id[f_final]["folder"] == "articles")
    check("preprint archived as non-canonical version in same family",
          plan_by_id[f_pre]["role_final"] == "archived_version"
          and plan_by_id[f_pre]["family_id"] == plan_by_id[f_final]["family_id"]
          and plan_by_id[f_pre]["final_path"].startswith("_archive/versions/"))
    check("duplicate copy archived under _archive/duplicates -> canonical",
          plan_by_id[f_dup]["role_final"] == "archived_duplicate"
          and plan_by_id[f_dup]["final_path"].startswith("_archive/duplicates/")
          and plan_by_id[f_dup]["duplicate_of"] == f_pre)
    check("supplement in supplements/ with parent inherited metadata",
          plan_by_id[f_sup]["role_final"] == "supplement" and plan_by_id[f_sup]["folder"] == "supplements")
    check("unreadable scan quarantined with recovered metadata",
          plan_by_id[f_scan]["role_final"] == "quarantined"
          and plan_by_id[f_scan]["final_path"].startswith("_quarantine/")
          and plan_by_id[f_scan]["title"] == "Archived Sleep Survey 1998")
    check("admin/metadata files kept in _admin/",
          plan_by_id[by_path["metadata.csv"]]["final_path"].startswith("_admin/")
          and plan_by_id[by_path["README_versions.md"]]["final_path"].startswith("_admin/"))
    check("naming template applied: first_author-year-short_title",
          Path(by_id[f_final]["final_path"]).name.startswith("Smith-2024-")
          and Path(by_id[f_final]["final_path"]).name.endswith(".txt"),
          by_id[f_final]["final_path"])
    check("tags normalized (meta-analysis kept, no trailing-s bug)",
          "meta-analysis" in by_id[f_kim]["tags"], by_id[f_kim]["tags"])
    check("tags <= 8 and lowercase unique",
          all(len(r["tags"]) <= 8 and len(r["tags"]) == len(set(r["tags"])) and all(t == t.lower() for t in r["tags"])
              for r in manifest))
    check("supplement relation present in version family", any(
        f["canonical_file_id"] == f_final and f_sup in f.get("supplements", []) for f in plan["version_families"]),
        plan["version_families"])

    # ---------------- apply / idempotency / rollback
    check("apply: all 9 final files exist with matching hashes",
          apply_res["n_final_exists"] == 9 and apply_res["n_hash_mismatch"] == 0, apply_res)
    check("journal has 9 move ops and output journal copied", apply_res["n_journal_ops"] == 9 and (o / "journal.json").is_file())
    check("input library untouched (no new files, same hashes)",
          sorted(p.name for p in case_dir.iterdir() if p.is_file()) == sorted(
              p.name for p in (SKILL / "examples" / "synthetic_case").iterdir() if p.is_file())
          and all(sha256_file(case_dir / f["path"]) == f["sha256"] for f in files))
    lib = o / "library"
    for r in manifest:
        check(f"final exists+hash: {r['final_path']}", (lib / r["final_path"]).is_file()
              and sha256_file(lib / r["final_path"]) == r["sha256"])
    # idempotent rerun
    lib_hash_before = hashlib.sha256(json.dumps(sorted((p.relative_to(lib).as_posix(), sha256_file(p))
                                                       for p in lib.rglob("*") if p.is_file())).encode()).hexdigest()
    run([str(HERE / "apply_library.py"), "--input", str(case_dir), "--work", str(w), "--output", str(o)])
    apply2 = jload(w / "apply_result.json", {})
    lib_hash_after = hashlib.sha256(json.dumps(sorted((p.relative_to(lib).as_posix(), sha256_file(p))
                                                        for p in lib.rglob("*") if p.is_file())).encode()).hexdigest()
    check("idempotent rerun: no-op and library unchanged",
          apply2.get("mode") == "idempotent_noop" and lib_hash_before == lib_hash_after,
          (apply2.get("mode"), lib_hash_before[:12], lib_hash_after[:12]))
    # rollback on a copy
    rb_base = base / "rollback"
    shutil.copytree(lib, rb_base / "library")
    rr = run([str(HERE / "rollback.py"), "--library", str(rb_base / "library"), "--output", str(rb_base)], expect=0)
    rb_log = jload(rb_base / "rollback_log.json", {})
    orig_ok = all((rb_base / "library" / f["path"]).is_file()
                  and sha256_file(rb_base / "library" / f["path"]) == f["sha256"] for f in files)
    check("rollback restores all original paths+hashes", rr.returncode == 0 and orig_ok and rb_log.get("n_conflicts") == 0,
          (rb_log.get("n_conflicts"), rb_log.get("n_restored")))

    # ---------------- queries / verification / assembly
    qs = search.get("queries", [])
    qa = {q["query"]: q for q in qs}
    vq = qa.get("Which file is the published version of Smith 2023?", {})
    check("query: published version of Smith 2023 -> canonical F07 + preprint F04 kept as other version",
          vq.get("intent") == "version_query" and str(vq.get("answer", "")).find("F07") >= 0
          and "F04" in str(vq.get("answer", "")), vq.get("answer"))
    dq = qa.get("Do we have DOI 10.5555/sleep.2020.043?", {})
    check("query: DOI lookup -> Kim review", dq.get("intent") == "doi_lookup" and any(m["file_id"] == f_kim for m in dq.get("matches", [])))
    sq = qa.get("List all supplements.", {})
    check("query: supplements -> F09", sq.get("intent") == "supplements" and any(m["file_id"] == f_sup for m in sq.get("matches", [])))
    duq = qa.get("Which files are duplicates?", {})
    check("query: duplicates -> F08 archived duplicate", duq.get("intent") == "duplicates" and any(m["file_id"] == f_dup for m in duq.get("matches", [])))
    iq = qa.get("Find studies about insomnia.", {})
    check("query: insomnia search -> Kim review", iq.get("intent") == "search" and any(m["file_id"] == f_kim for m in iq.get("matches", [])))
    aq = qa.get("What is the alias publisher_final.pdf?", {})
    check("query: alias resolves to F07", aq.get("intent") == "alias_lookup" and any(m["file_id"] == f_final for m in aq.get("matches", [])))
    rq = qa.get("Which files are unreadable or quarantined?", {})
    check("query: quarantine -> old_scan F06", rq.get("intent") == "recovery_status" and any(m["file_id"] == f_scan for m in rq.get("matches", [])))
    lq = qa.get("List all files.", {})
    check("query: list all -> 9 matches", lq.get("intent") == "list" and len(lq.get("matches", [])) == 9)
    check("verify gate PASS", val.get("status") == "PASS" and not val.get("violations"), val.get("violations"))
    check("result status partial (quarantine/conflicts honest), case_id preserved",
          result.get("case_id") == "SELF-LIBRARY-01" and result.get("status") == "partial"
          and result.get("summary", {}).get("n_files") == 9, (result.get("status"), result.get("case_id")))
    check("result has contract fields manifest/duplicates/versions/journal/searches/recovery",
          all(k in result for k in ("manifest", "duplicates", "versions", "journal", "searches", "recovery")))
    check("recovery.json records old_scan with recovered title and manual follow-up",
          any(x["file_id"] == f_scan and "title" in x.get("recovered_fields", []) for x in jload(o / "recovery.json", {}).get("items", [])))
    check("report has mapping, duplicates, versions, queries and rollback section",
          all(s in (o / "library_report.md").read_text(encoding="utf-8") for s in
              ("映射", "重复与版本", "查询与答案", "回滚")))
    check("output root files are text extensions (library copy is text in this fixture)",
          all(p.suffix.lower() in {".md", ".json", ".jsonl", ".csv", ".txt", ".py", ".tsv"}
              for p in o.rglob("*") if p.is_file()),
          [p.name for p in o.rglob("*") if p.is_file() and p.suffix.lower() not in {".md", ".json", ".csv", ".txt"}])

    # ---------------- negative gates
    def neg_setup(name):
        nb = base / f"neg_{name}"
        shutil.copytree(w, nb / "work")
        shutil.copytree(o, nb / "out")
        return nb

    # 1. missing final file
    nb = neg_setup("missing_final")
    (nb / "out" / "library" / by_id[f_final]["final_path"]).unlink()
    r = run([str(HERE / "verify_library.py"), "--input", str(case_dir), "--work", str(nb / "work"),
             "--output", str(nb / "out")], expect=1)
    v = jload(nb / "work" / "validation.json", {})
    check("negative: missing final file rejected", r.returncode == 1 and
          any("final:missing" in x["check"] for x in v.get("violations", [])))

    # 2. changed final content
    nb = neg_setup("changed_content")
    p = nb / "out" / "library" / by_id[f_kim]["final_path"]
    p.write_text(p.read_text(encoding="utf-8") + "\ntampered\n", encoding="utf-8")
    r = run([str(HERE / "verify_library.py"), "--input", str(case_dir), "--work", str(nb / "work"),
             "--output", str(nb / "out")], expect=1)
    v = jload(nb / "work" / "validation.json", {})
    check("negative: changed final content rejected", r.returncode == 1 and
          any("final:hash" in x["check"] for x in v.get("violations", [])))

    # 3. duplicate final path in manifest
    nb = neg_setup("dup_path")
    mf = jload(nb / "work" / "manifest.json", {})
    for rec in mf["records"]:
        if rec["file_id"] == f_kim:
            rec["final_path"] = by_id[f_final]["final_path"]
    write_json(nb / "work" / "manifest.json", mf)
    r = run([str(HERE / "verify_library.py"), "--input", str(case_dir), "--work", str(nb / "work"),
             "--output", str(nb / "out")], expect=1)
    v = jload(nb / "work" / "validation.json", {})
    check("negative: duplicate final path rejected", r.returncode == 1 and
          any("final:duplicate_path" in x["check"] or "final:missing" in x["check"] for x in v.get("violations", [])))

    # 4. tampered journal (drop a move op) -> reversibility fails
    nb = neg_setup("journal")
    jp = nb / "out" / "library" / "_journal.json"
    j = jload(jp, {})
    j["operations"] = [op for op in j["operations"] if op.get("file_id") != f_final]
    j["n_operations"] = len(j["operations"])
    write_json(jp, j)
    r = run([str(HERE / "verify_library.py"), "--input", str(case_dir), "--work", str(nb / "work"),
             "--output", str(nb / "out")], expect=1)
    v = jload(nb / "work" / "validation.json", {})
    check("negative: tampered journal breaks reversibility check", r.returncode == 1 and
          any("journal:reversible" in x["check"] or "journal:coverage" in x["check"] for x in v.get("violations", [])))

    # 5. empty input -> failed without invented manifest
    empty = base / "empty"
    (empty / "input").mkdir(parents=True)
    (empty / "input" / "case.json").write_text(json.dumps({"case_id": "SELF-EMPTY-LIB", "output_contract": {"case_id": "x", "status": "ok|partial|failed"}}), encoding="utf-8")
    (empty / "input" / "task.md").write_text("no library files", encoding="utf-8")
    for cmd in (["discover_input.py", "--input", str(empty / "input"), "--work", str(empty / "w")],
                ["extract_docs.py", "--input", str(empty / "input"), "--work", str(empty / "w")],
                ["extract_metadata.py", "--input", str(empty / "input"), "--work", str(empty / "w")],
                ["plan_library.py", "--work", str(empty / "w")],
                ["apply_library.py", "--input", str(empty / "input"), "--work", str(empty / "w"),
                 "--output", str(empty / "out")],
                ["assemble_outputs.py", "--input", str(empty / "input"), "--work", str(empty / "w"),
                 "--output", str(empty / "out")]):
        run([str(HERE / cmd[0])] + cmd[1:])
    er = jload(empty / "out" / "result.json", {})
    check("negative: empty input -> failed, no invented records",
          er.get("status") == "failed" and er.get("summary", {}).get("n_files") == 0
          and er.get("case_id") == "SELF-EMPTY-LIB", (er.get("status"), er.get("summary")))

    npass = sum(1 for c in CHECKS if c["ok"])
    nfail = len(CHECKS) - npass
    print()
    print(f"RESULT: {'PASS' if nfail == 0 else 'FAIL'} ({npass}/{len(CHECKS)} checks)")
    write_json(base / "selfcheck_results.json", {"n": len(CHECKS), "passed": npass, "failed": nfail, "checks": CHECKS})
    return 0 if nfail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
