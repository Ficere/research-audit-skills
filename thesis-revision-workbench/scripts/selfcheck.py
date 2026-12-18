#!/usr/bin/env python3
"""selfcheck.py — end-to-end synthetic self-check (no hidden/formal case data).

Runs the complete local workflow on examples/synthetic_case:
  read_case → import → audit → propose/accept/reject → compare → rollback/reapply →
  controlled invalid operations (state unchanged) → finalize → determinism check.

Usage: python3 selfcheck.py [--work DIR]   (default: ./work)
Prints `RESULT: PASS (n/n checks)` on success; exits 1 otherwise.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
sys.path.insert(0, str(HERE))
import mslib  # noqa: E402

CHECKS = []
FAILS = []


def check(name, cond, detail=""):
    CHECKS.append(name)
    if cond:
        print(f"  ok  {name}")
    else:
        FAILS.append(name)
        print(f"FAIL  {name} {detail}")


def run(args, expect=0):
    env = dict(**__import__("os").environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    r = subprocess.run([sys.executable, *args], capture_output=True, text=True, env=env)
    if r.returncode != expect:
        print("CMD:", " ".join(args))
        print("STDOUT:", r.stdout[-2000:])
        print("STDERR:", r.stderr[-2000:])
        raise AssertionError(f"exit {r.returncode} != {expect}")
    return r.stdout.strip()


def parse(out):
    for line in reversed(out.splitlines()):
        line = line.strip()
        if line.startswith("{"):
            return json.loads(line)
        if " " in line and line.split(" ", 1)[1].startswith("{"):
            return json.loads(line.split(" ", 1)[1])
    return {}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default=str(SKILL.parent / "work"))
    ap.add_argument("--keep", action="store_true")
    a = ap.parse_args()
    work = Path(a.work) / "_selfcheck"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    inp = SKILL / "examples" / "synthetic_case" / "input"
    scripts = HERE

    # 0. probe env (never fails the run)
    run([str(scripts / "probe_env.py"), "--work", str(work)])

    # 1. read_case
    out = run([str(scripts / "read_case.py"), "--input", str(inp), "--work", str(work)])
    facts = mslib.read_json(work / "case_facts.json")
    check("read_case finds case_id", facts["case_id"] == "SYN-W16-C01")
    check("read_case finds both targets", facts["target_ids"] == ["C01-P002", "C01-P057"])
    check("read_case finds manuscript", facts["manuscript_files"] == ["manuscript.md"], facts["manuscript_files"])
    check("target ids present in material scan", all(v["present_in_material"] for v in mslib.read_json(work / "target_scan.json").values()))

    # 2. import
    r = run([str(scripts / "revision.py"), "import", "--input", str(inp), "--work", str(work)])
    j = parse(r)
    check("import ok", j.get("ok") is True)
    check("import resolves targets", j.get("targets_resolved") == 2, j)
    check("import version v001", j.get("version") == "v001")
    check("import block count >= 12", j.get("blocks", 0) >= 12, j.get("blocks"))
    receipt = mslib.read_json(work / "revision" / "import_receipt.json")
    check("import receipt written", receipt.get("kind") == "import_receipt" and receipt.get("target_map") == {"C01-P002": "C01-P002", "C01-P057": "C01-P057"})
    # state-unchanged baseline for invalid operations
    state_path = work / "revision" / "state.json"

    # 3. audit
    r = run([str(scripts / "audit.py"), "--work", str(work)])
    audit = mslib.read_json(work / "audit.json")
    check("audit finds 2 resolved targets", len([t for t in audit["targets"] if t.get("resolved")]) == 2)
    check("audit detects spelling/compound variants", any(f["type"] == "spelling_variant" for f in audit["findings"]))
    check("audit report written", (work / "audit_report.md").exists() and (work / "audit.json").exists())

    # 4. invalid proposals leave state unchanged
    h0 = sha(state_path)
    bad_quote = run([str(scripts / "revision.py"), "propose", "--work", str(work), "--target", "C01-P057",
                     "--text", "This annotation is long enough to pass the length check but cites an invented quotation that does not exist in the target block.",
                     "--evidence", "C01-P057::no such sentence exists in the supplied manuscript"], expect=2)
    e = parse(bad_quote)["error"]["code"]
    check("bad quote rejected", e == "E_EVIDENCE_QUOTE_NOT_FOUND", e)
    check("bad quote leaves state unchanged", sha(state_path) == h0)
    bad_target = run([str(scripts / "revision.py"), "propose", "--work", str(work), "--target", "NO-SUCH-TARGET",
                      "--text", "This annotation is long enough to pass the length check but points at a target that does not exist.",
                      "--evidence", "C01-P002::fill compositing was applied to 12 rectangular specimens"], expect=2)
    check("unknown target rejected", parse(bad_target)["error"]["code"] == "E_TARGET_NOT_FOUND")
    short = run([str(scripts / "revision.py"), "propose", "--work", str(work), "--target", "C01-P002",
                 "--text", "too short", "--evidence", "C01-P002::fill compositing"], expect=2)
    check("too-short annotation rejected", parse(short)["error"]["code"] == "E_ANNOTATION_TOO_SHORT")
    check("invalid proposals leave state unchanged", sha(state_path) == h0)

    ann1 = ("This sentence reports tensile strength for a single teaching batch at a fixed nozzle temperature "
            "(210 °C) and layer height (0.2 mm); it does not establish a general process-property relationship. "
            "The 41.2 MPa value should be read together with the 33.8 MPa control value in the same paragraph, "
            "and the difference remains batch-specific because the paragraph itself limits the report to the tested batch.")
    ann2 = ("The stated sample size (n = 6 per group) was chosen for a teaching demonstration rather than for "
            "statistical power, and the study explicitly did not evaluate long-term creep or moisture uptake. "
            "Any durability claim therefore exceeds the reported evidence; a follow-up should report a power "
            "analysis, filler batch identity and humidity conditioning before extrapolating.")
    ann3 = ("The limitation statement also notes that the filler was handled in ambient air and that no uncertainty "
            "budget was reported for manual dispensing. These conditions bound the interpretation of the 7.4 MPa "
            "difference in the Results section and should be confirmed with the original laboratory records.")
    (work / "ann1.txt").write_text(ann1, encoding="utf-8")
    (work / "ann2.txt").write_text(ann2, encoding="utf-8")
    (work / "ann3.txt").write_text(ann3, encoding="utf-8")

    # 5. propose valid changes
    q1 = "The mean tensile strength of the composited group was 41.2 MPa, compared with 33.8 MPa for the control group"
    q2 = "The sample size (n = 6 per group) was chosen for a teaching demonstration rather than for statistical power; the study did not evaluate long-term creep or moisture uptake"
    q3 = "No uncertainty budget was reported for the manual dispensing step"
    r = run([str(scripts / "revision.py"), "propose", "--work", str(work), "--target", "C01-P002", "--text-file", str(work / "ann1.txt"),
             "--rationale", "Clarify batch scope and paired control value for the reported strength gain.",
             "--evidence", f"C01-P002::{q1}", "--evidence", f"C01-P003::{q1[:40]}" if False else "C01-P002::at a nozzle temperature of 210 °C and a layer height of 0.2 mm"])
    j1 = parse(r)
    check("propose CHG-001 accepted into state", j1.get("ok") and j1.get("change_id") == "CHG-001", j1)
    r = run([str(scripts / "revision.py"), "propose", "--work", str(work), "--target", "C01-P057", "--text-file", str(work / "ann2.txt"),
             "--rationale", "State the sample-size and durability limits.", "--evidence", f"C01-P057::{q2}"])
    j2 = parse(r)
    check("propose CHG-002", j2.get("change_id") == "CHG-002", j2)
    # duplicate open target rejected
    dup = run([str(scripts / "revision.py"), "propose", "--work", str(work), "--target", "C01-P057", "--text-file", str(work / "ann2.txt"),
               "--evidence", f"C01-P057::{q2}"], expect=2)
    check("second open change on same target rejected", parse(dup)["error"]["code"] == "E_TARGET_BUSY", parse(dup))

    # 6. individually accept / reject
    r = run([str(scripts / "revision.py"), "accept", "--work", str(work), "--id", "CHG-001", "--by", "author-a"])
    check("accept CHG-001", parse(r).get("status") == "accepted")
    r = run([str(scripts / "revision.py"), "reject", "--work", str(work), "--id", "CHG-002", "--by", "author-a", "--reason", "Overlaps with the limitations paragraph; rewrite there."])
    check("reject CHG-002", parse(r).get("status") == "rejected")
    r = run([str(scripts / "revision.py"), "compare", "--work", str(work), "--from", "v001", "--to", "v005",
             "--out", str(work / "compare_v001_v005.md"), "--json-out", str(work / "compare_v001_v005.json")])
    cmp = parse(r)
    check("compare sees manuscript change and one annotation", cmp.get("manuscript_changed") is True and cmp.get("annotations_added") == ["CHG-001"], cmp)
    check("compare sees zero block text modifications", cmp.get("blocks_modified") == [], cmp)
    check("compare markdown exists", (work / "compare_v001_v005.md").exists())

    # 7. fault demo: controlled invalid operations with unchanged state
    r = run([str(scripts / "revision.py"), "fault-demo", "--work", str(work)])
    fd = parse(r)
    check("fault-demo all state unchanged", fd.get("ok") is True and fd.get("all_state_unchanged") is True, fd)
    fr = mslib.read_json(work / "revision" / "fault_receipts.json")["receipts"][-1]
    check("fault receipts carry error codes", all(x.get("error_code") for x in fr["receipts"]) and len(fr["receipts"]) >= 4, fr)

    # 8. rollback to v003 (both changes proposed) then reapply CHG-001; reject CHG-002; add CHG-003 and accept
    r = run([str(scripts / "revision.py"), "rollback", "--work", str(work), "--to", "v003", "--reason", "Reopen decisions after review."])
    jr = parse(r)
    check("rollback to v003", jr.get("ok") and jr.get("to") == "v003" and jr.get("accepted") == [], jr)
    st = json.loads(run([str(scripts / "revision.py"), "status", "--work", str(work), "--json"]))
    check("rollback restored proposed state", sorted(st["proposed"]) == ["CHG-001", "CHG-002"] and st["accepted"] == [], st)
    r = run([str(scripts / "revision.py"), "reapply", "--work", str(work), "--id", "CHG-001", "--by", "author-b"])
    check("reapply CHG-001 after rollback", parse(r).get("status") == "accepted")
    r = run([str(scripts / "revision.py"), "reject", "--work", str(work), "--id", "CHG-002", "--by", "author-b", "--reason", "Keep the limitation discussion in C01-P057; add the uncertainty sentence there instead."])
    check("re-reject CHG-002", parse(r).get("status") == "rejected")
    r = run([str(scripts / "revision.py"), "propose", "--work", str(work), "--target", "C01-P057", "--text-file", str(work / "ann3.txt"),
             "--rationale", "Record the manual-dispensing uncertainty limit at the limitations target.", "--evidence", f"C01-P057::{q3}",
             "--evidence", "C01-P011::The fill material was dispensed by hand"])
    j3 = parse(r)
    check("propose CHG-003 on target 2", j3.get("change_id") == "CHG-003", j3)
    r = run([str(scripts / "revision.py"), "accept", "--work", str(work), "--id", "CHG-003", "--by", "author-b"])
    check("accept CHG-003", parse(r).get("status") == "accepted")

    # 9. verify + status
    v = parse(run([str(scripts / "revision.py"), "verify", "--work", str(work)]))
    check("workspace verify ok", v.get("ok") is True, v)
    st = json.loads(run([str(scripts / "revision.py"), "status", "--work", str(work), "--json"]))
    check("final status covers both targets", st["targets_uncovered"] == [] and sorted(st["accepted"]) == ["CHG-001", "CHG-003"], st)

    # 10. finalize
    out = work / "_out"
    r = run([str(scripts / "finalize.py"), "--work", str(work), "--input", str(inp), "--out", str(out), "--strict"])
    fj = parse(r)
    check("finalize strict ok", fj.get("ok") is True and fj.get("status") == "ok", fj)
    expected = ["original_manuscript.md", "revised_manuscript.md", "change_log.json", "evidence_map.json",
                "preserved_facts.json", "version_diff.json", "export_preview.html", "uncertainties.json",
                "deliverable_manifest.json", "result.json"]
    for fn in expected:
        check(f"output exists: {fn}", (out / fn).exists() and (out / fn).stat().st_size > 0)
    orig = (out / "original_manuscript.md").read_text(encoding="utf-8")
    rev = (out / "revised_manuscript.md").read_text(encoding="utf-8")
    check("original target texts present in revised", "The mean tensile strength of the composited group was 41.2 MPa" in rev and "The sample size (n = 6 per group)" in rev)
    check("accepted annotations marked and present", rev.count("Editorial annotation · CHG-001") == 1 and rev.count("Editorial annotation · CHG-003") == 1)
    check("rejected annotation absent from revised", "Any durability claim therefore exceeds the reported evidence" not in rev)
    check("original manuscript unchanged vs source blocks", orig.count("Fused deposition modelling") == 1 and orig.count("The sample size (n = 6 per group)") == 1)
    pres = mslib.read_json(out / "preserved_facts.json")
    check("preserved facts: zero mutated blocks", pres["blocks_mutated"] == 0 and pres["original_blocks"] == pres["current_blocks"])
    check("preserved facts: target evidence", [t["target_id"] for t in pres["targets"]] == ["C01-P002", "C01-P057"] and all(t["resolved"] for t in pres["targets"]))
    ev = mslib.read_json(out / "evidence_map.json")
    check("evidence map all verified", ev["all_quotes_verified"] is True and len(ev["entries"]) == 2)
    check("evidence map quotes exist in blocks", all(
        e["evidence"] and all(x["verified"] for x in e["evidence"]) for e in ev["entries"]))
    cl = mslib.read_json(out / "change_log.json")
    check("change log records accept/reject decision", sorted(cl["accepted"]) == ["CHG-001", "CHG-003"] and cl["rejected"] == ["CHG-002"] and any(c["id"] == "CHG-002" and c.get("decision_reason") for c in cl["changes"]))
    check("change log records rollback/reapply and faults", any(v["op"] == "rollback" for v in cl["versions"]) and any(v["op"] == "reapply" for v in cl["versions"]) and cl["receipts"]["fault_injection"]["records"] >= 1 and cl["receipts"]["fault_injection"]["all_unchanged"] is True)
    diff = mslib.read_json(out / "version_diff.json")
    check("version diff: only annotations added", diff["blocks_modified"] == [] and sorted(diff["annotations_added"]) == ["CHG-001", "CHG-003"])
    html = (out / "export_preview.html").read_text(encoding="utf-8")
    check("html preview contains annotation and block ids", "CHG-001" in html and "CHG-003" in html and 'data-block="C01-P002"' in html and "Any durability claim" not in html)
    result = mslib.read_json(out / "result.json")
    contract = mslib.read_json(inp / "case.json")["output_contract"]
    check("result.json preserves case_id", result["case_id"] == "SYN-W16-C01")
    check("result.json covers every output_contract field", all(k in result for k in contract), [k for k in contract if k not in result])
    check("result.json status ok", result["status"] == "ok")
    check("result.json deliverable points to revised manuscript", result["deliverable"]["path"] == "revised_manuscript.md")

    # 11. determinism of finalize
    before = {p.name: sha(p) for p in sorted(out.iterdir()) if p.is_file()}
    run([str(scripts / "finalize.py"), "--work", str(work), "--input", str(inp), "--out", str(out), "--strict"])
    after = {p.name: sha(p) for p in sorted(out.iterdir()) if p.is_file()}
    check("finalize deterministic (same bytes)", before == after, [k for k in before if before.get(k) != after.get(k)])

    # 12. text-only check for examples + no workspace leaks
    text_ext = {".md", ".json", ".py", ".txt", ".html", ".svg", ".csv", ".opml", ".mmd", ".yaml", ".yml"}
    bad = [p.name for p in out.iterdir() if p.is_file() and p.suffix.lower() not in text_ext]
    check("outputs are text-only", not bad, bad)

    # copy sample outputs for the shipped example
    ex_out = SKILL / "examples" / "example_output"
    ex_out.mkdir(parents=True, exist_ok=True)
    for p in sorted(out.iterdir()):
        if p.is_file() and p.name in expected:
            shutil.copy2(p, ex_out / p.name)
    print()
    if FAILS:
        print(f"RESULT: FAIL ({len(CHECKS) - len(FAILS)}/{len(CHECKS)} checks) failed={FAILS}")
        return 1
    print(f"RESULT: PASS ({len(CHECKS)}/{len(CHECKS)} checks)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
