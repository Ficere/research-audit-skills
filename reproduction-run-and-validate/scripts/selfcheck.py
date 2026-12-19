#!/usr/bin/env python3
"""End-to-end self-check on the shipped synthetic case (not an organizer case).

Runs the full pipeline on examples/synthetic_case, asserts the expected
pass/fail comparisons and attributions, then exercises negative gates.
Usage: python3 selfcheck.py [--work /tmp/repro-selfcheck]
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
sys.path.insert(0, str(HERE))
from reprolib import read_json, write_json  # noqa: E402

PY = sys.executable
CHECKS = []


def check(name, cond, extra=""):
    CHECKS.append((name, bool(cond), extra))
    if not cond:
        print(f"FAIL: {name} {extra}")


def run(cmd, cwd, expect=0, quiet=True):
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    p = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, env=env)
    if not quiet:
        print(p.stdout[-2000:], p.stderr[-1000:])
    if expect is not None:
        check(f"{Path(cmd[1]).name} rc=={expect}", p.returncode == expect,
              f"rc={p.returncode} out={p.stdout[-300:]} err={p.stderr[-300:]}")
    return p


def find_block(blocks, source, needle):
    for b in blocks:
        if b["source"] == source and needle in b["text"]:
            return b
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="")
    a = ap.parse_args()
    work = Path(a.work).resolve() if a.work else Path("/tmp/repro-selfcheck")
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    inp = work / "input"
    shutil.copytree(SKILL / "examples" / "synthetic_case", inp)
    out = work / "out"
    W = str(work)
    I = str(inp)
    scripts = HERE

    # 0. env + discovery + extraction
    run([PY, str(scripts / "probe_env.py"), "--work", W, "--input", I], work)
    check("env_snapshot.json", (work / "env_snapshot.json").exists())
    p = run([PY, str(scripts / "discover_input.py"), "--work", W, "--input", I], work)
    manifest = read_json(work / "input_manifest.json", {})
    check("case_id discovered", manifest.get("case_id") == "SYN-REPRO-01")
    check("2 candidates discovered", len(manifest.get("candidates", [])) == 2,
          str(manifest.get("candidates")))
    check("output_contract fields", set(manifest.get("output_contract_fields", [])) >=
          {"reproduction_report", "comparisons", "attributions", "result"})
    run([PY, str(scripts / "extract_materials.py"), "--work", W, "--input", I], work)
    mats = read_json(work / "materials.json", {})
    blocks = mats.get("blocks", [])
    b_method = find_block(blocks, "paper.md", "learning rate is")
    b_results = find_block(blocks, "paper.md", "Table 1 reports")
    b_avail = find_block(blocks, "paper.md", "original author code")
    check("paper method block", b_method is not None)
    check("paper results block", b_results is not None)
    check("paper availability block", b_avail is not None)
    code_map = read_json(work / "code_map.json", {})
    check("argparse lr captured for B",
          code_map.get("candidates/candidate_b.py", {}).get("argparse_defaults", {}).get("lr", {}).get("default") == "0.05")
    check("argparse lr captured for A",
          code_map.get("candidates/candidate_a.py", {}).get("argparse_defaults", {}).get("lr", {}).get("default") == "0.1")
    b_lines = (inp / "candidates" / "candidate_b.py").read_text().splitlines()
    b_lr_line = next(i for i, ln in enumerate(b_lines, 1) if "default=0.05" in ln)
    a_lr_line = next(i for i, ln in enumerate((inp / "candidates" / "candidate_a.py").read_text().splitlines(), 1)
                     if "default=0.1" in ln)

    case = read_json(inp / "case.json", {})
    claims = case["claims"]
    # 1. author the reproduction plan from the extracted evidence (as an Agent would)
    plan = {
        "case_id": case["case_id"],
        "objective": "Run both synthetic candidates against the paper-reported final_loss/accuracy under pre-declared tolerances and attribute mismatches.",
        "sources": [
            {"id": "S1", "name": "paper.md", "kind": "paper_excerpt", "location": "paper.md",
             "version": "provided copy", "status": "present", "evidence_ref": f"paper.md#{find_block(blocks, 'paper.md', '# Synthetic Paper')['id']}"},
            {"id": "S2", "name": "candidate A", "kind": "candidate_method", "location": "candidates/candidate_a.py",
             "version": "sha256:" + code_map["candidates/candidate_a.py"]["sha256"][:16], "status": "present",
             "evidence_ref": "candidates/candidate_a.py#L2"},
            {"id": "S3", "name": "candidate B", "kind": "candidate_method", "location": "candidates/candidate_b.py",
             "version": "sha256:" + code_map["candidates/candidate_b.py"]["sha256"][:16], "status": "present",
             "evidence_ref": "candidates/candidate_b.py#L2"},
            {"id": "S4", "name": "original author code repository", "kind": "code",
             "status": "missing", "evidence_ref": f"paper.md#{b_avail['id']}",
             "notes": "not provided; candidates are organizer-synthesized"},
            {"id": "S5", "name": "original data repository", "kind": "data",
             "status": "missing", "evidence_ref": f"paper.md#{b_avail['id']}",
             "notes": "not provided"},
        ],
        "environment": {"declared": case.get("declared_environment"),
                        "mismatches": []},
        "parameters": [
            {"name": "lr", "candidate_id": "A", "paper_value": 0.1, "code_default": 0.1,
             "effective_value": 0.1, "origin": "paper_explicit", "conflict": False,
             "evidence_ref": f"paper.md#{b_method['id']}",
             "code_locator": f"candidates/candidate_a.py#L{a_lr_line}"},
            {"name": "lr", "candidate_id": "B", "paper_value": 0.1, "code_default": 0.05,
             "effective_value": 0.05, "origin": "paper_explicit", "conflict": True,
             "evidence_ref": f"paper.md#{b_method['id']}",
             "code_locator": f"candidates/candidate_b.py#L{b_lr_line}"},
            {"name": "steps", "candidate_id": None, "paper_value": 8, "code_default": 8,
             "effective_value": 8, "origin": "paper_explicit", "conflict": False,
             "evidence_ref": f"paper.md#{b_method['id']}"},
            {"name": "seed", "candidate_id": None, "paper_value": 42, "code_default": 42,
             "effective_value": 42, "origin": "paper_explicit", "conflict": False,
             "evidence_ref": f"paper.md#{b_method['id']}"},
        ],
        "candidates": [
            {"candidate_id": "A", "name": "candidate A", "entrypoint": "candidates/candidate_a.py",
             "is_original_author_code": False, "notes": "organizer-synthesized candidate",
             "evidence_ref": "candidates/candidate_a.py#L2"},
            {"candidate_id": "B", "name": "candidate B", "entrypoint": "candidates/candidate_b.py",
             "is_original_author_code": False, "notes": "organizer-synthesized candidate",
             "evidence_ref": "candidates/candidate_b.py#L2"},
        ],
        "runs": [
            {"run_id": "run_A", "candidate_id": "A", "command": [PY, "candidates/candidate_a.py"],
             "cwd": "stage", "seed": 42, "timeout_s": 60},
            {"run_id": "run_B", "candidate_id": "B", "command": [PY, "candidates/candidate_b.py"],
             "cwd": "stage", "seed": 42, "timeout_s": 60},
        ],
        "metrics": [],
        "attributions": [],
        "verdicts": {},
        "missing": ["original author code repository (not provided; candidates are organizer-synthesized)",
                    "original data repository (not provided)"],
        "limitations": ["Synthetic self-check case; not an organizer case.",
                        "Candidate methods are re-implementations, not original author code."],
        "status": "partial",
    }
    for cid in ("A", "B"):
        for cl in claims:
            plan["metrics"].append({
                "name": cl["metric"], "candidate_id": cid,
                "paper_value": cl["value"], "paper_locator": f"paper.md#{b_results['id']}",
                "tolerance": cl["tolerance"], "tolerance_source": cl["tolerance_source"],
                "predeclared": True, "unit": None,
            })
    write_json(work / "repro_plan.json", plan)

    # 2. run candidates, compare
    p = run([PY, str(scripts / "run_candidates.py"), "--work", W, "--input", I], work, expect=0)
    run_log = read_json(work / "run_log.json", {})
    check("2 runs ok", all(r["status"] == "ok" for r in run_log.get("runs", [])) and len(run_log.get("runs", [])) == 2,
          json.dumps([(r["run_id"], r["status"], r["stderr_tail"][-120:]) for r in run_log.get("runs", [])]))
    check("metrics parsed for A", "final_loss" in run_log["run_metrics"].get("run_A", {}))
    run([PY, str(scripts / "compare_metrics.py"), "--work", W], work)
    comp = read_json(work / "comparisons.json", {})
    cmps = comp.get("comparisons", [])
    check("4 comparisons", len(cmps) == 4, str(len(cmps)))
    a_c = [c for c in cmps if c["candidate_id"] == "A"]
    b_c = [c for c in cmps if c["candidate_id"] == "B"]
    check("A passes both metrics", len(a_c) == 2 and all(c["status"] == "pass" for c in a_c),
          json.dumps([(c["metric"], c["observed"], c["paper_value"], c["status"]) for c in a_c]))
    check("B fails both metrics", len(b_c) == 2 and all(c["status"] == "fail" for c in b_c),
          json.dumps([(c["metric"], c["observed"], c["paper_value"], c["status"]) for c in b_c]))
    # 3. explicit attribution for B's failures from evidence
    for c in b_c:
        plan["attributions"].append({
            "comparison_id": c["comparison_id"], "candidate_id": "B",
            "category": "parameter_discrepancy",
            "claim": "candidate B's code default lr=0.05 conflicts with the paper-declared lr=0.1; the default run is therefore off-spec.",
            "evidence_refs": [f"paper.md#{b_method['id']}", f"candidates/candidate_b.py#L{b_lr_line}"],
            "confidence": "supported",
            "next_check": "Re-run candidate B with --lr 0.1 and compare again under the same tolerances.",
        })
    plan["verdicts"] = {
        "A": {"status": "reproducible",
              "reasons": ["Both metrics match the paper within the pre-declared tolerances using paper-declared parameters."]},
        "B": {"status": "not_reproducible",
              "reasons": ["Both metrics fail; parameter default lr=0.05 vs paper lr=0.1 is evidence-linked.",
                          "Re-run with --lr 0.1 would separate parameter error from other causes."]},
    }
    write_json(work / "repro_plan.json", plan)
    run([PY, str(scripts / "compare_metrics.py"), "--work", W], work)
    run([PY, str(scripts / "attribute_diffs.py"), "--work", W], work)
    att = read_json(work / "attributions.json", {})
    check("B failures attributed parameter_discrepancy",
          all(any(x["comparison_id"] == c["comparison_id"] and x["category"] == "parameter_discrepancy"
                  and not x.get("auto") for x in att["attributions"]) for c in b_c))
    p = run([PY, str(scripts / "validate_report.py"), "--work", W, "--input", I], work, expect=0)
    check("validate PASS", "RESULT: PASS" in p.stdout, p.stdout[-500:])
    p = run([PY, str(scripts / "assemble_outputs.py"), "--work", W, "--input", I, "--output", str(out)], work, expect=0)
    res = read_json(out / "result.json", {})
    check("result status partial", res.get("status") == "partial", str(res.get("status")))
    check("result contract fields mapped",
          all(k in res.get("contract_fields", {}) and res["contract_fields"][k] for k in
              ["reproduction_report", "comparisons", "attributions", "run_log", "provenance", "checklist", "result"]),
          str(res.get("contract_fields")))
    check("report has comparison table", "容差比较" in (out / "reproduction_report.md").read_text())
    check("checklist 10 items", len(read_json(out / "checklist.json", {}).get("items", [])) == 10)
    # determinism: rerun compare+assemble into out2
    out2 = work / "out2"
    run([PY, str(scripts / "compare_metrics.py"), "--work", W], work)
    run([PY, str(scripts / "assemble_outputs.py"), "--work", W, "--input", I, "--output", str(out2)], work)
    c1 = read_json(out / "comparisons.json", {})
    c2 = read_json(out2 / "comparisons.json", {})
    check("comparison determinism", c1.get("comparisons") == c2.get("comparisons"))

    # 4. negative gates
    def neg(tag, mutate, needle):
        nw = work / f"neg_{tag}"
        if nw.exists():
            shutil.rmtree(nw)
        shutil.copytree(work, nw, ignore=shutil.ignore_patterns("neg_*", "out", "out2", "runs"))
        mutate(nw)
        p = run([PY, str(scripts / "validate_report.py"), "--work", str(nw), "--input", I], work, expect=1)
        check(f"negative[{tag}] rejected with '{needle}'", needle in p.stdout, p.stdout[-400:])

    def m_no_attr(nw):
        pl = read_json(nw / "repro_plan.json", {})
        pl["attributions"] = []
        write_json(nw / "repro_plan.json", pl)
        at = read_json(nw / "attributions.json", {})
        at["attributions"] = [x for x in at["attributions"] if x.get("auto")]
        write_json(nw / "attributions.json", at)

    def m_bad_locator(nw):
        c = read_json(nw / "comparisons.json", {})
        c["comparisons"][0]["paper_locator"] = "paper.md#b9999"
        write_json(nw / "comparisons.json", c)

    def m_bad_verdict(nw):
        pl = read_json(nw / "repro_plan.json", {})
        pl["verdicts"]["B"]["status"] = "reproducible"
        write_json(nw / "repro_plan.json", pl)

    def m_no_tol_source(nw):
        c = read_json(nw / "comparisons.json", {})
        c["comparisons"][0]["tolerance_source"] = ""
        write_json(nw / "comparisons.json", c)

    def m_missing_run(nw):
        c = read_json(nw / "comparisons.json", {})
        c["comparisons"][0]["run_id"] = "run_missing"
        write_json(nw / "comparisons.json", c)

    def m_missing_unregistered(nw):
        pl = read_json(nw / "repro_plan.json", {})
        pl["missing"] = [x for x in pl["missing"] if "author code" not in x]
        write_json(nw / "repro_plan.json", pl)

    neg("no_attribution", m_no_attr, "fail without explicit attribution")
    neg("bad_locator", m_bad_locator, "does not resolve/quote")
    neg("bad_verdict", m_bad_verdict, "verdict reproducible but")
    neg("no_tolerance_source", m_no_tol_source, "pass/fail without tolerance_source")
    neg("missing_run", m_missing_run, "no matching run_id")
    neg("missing_unregistered", m_missing_unregistered, "missing but not listed")

    n_ok = sum(1 for _, ok, _ in CHECKS if ok)
    for name, ok, extra in CHECKS:
        if ok:
            print(f"ok   {name}")
    print(f"RESULT: {'PASS' if n_ok == len(CHECKS) else 'FAIL'} ({n_ok}/{len(CHECKS)} checks)")
    return 0 if n_ok == len(CHECKS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
