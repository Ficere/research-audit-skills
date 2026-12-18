#!/usr/bin/env python3
"""End-to-end self-check for the experimental-plan skill on a synthetic case (NOT hidden).

Usage:
    python3 scripts/selfcheck.py --work /app/work [--examples examples]

Runs read_case -> extract_plan -> recompute -> (write final_plan.json + revisions.json from
fixtures) -> recompute -> validate_plan -> assemble, asserts the deterministic arithmetic,
six elements, version consistency, anchors, determinism, and negative tests.
"""
from __future__ import annotations

import argparse
import copy
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, cond: bool, detail: str = "") -> bool:
    RESULTS.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + ((" — " + detail) if detail else ""))
    return bool(cond)


def run(script: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(HERE / script), *args], capture_output=True, text=True)


def jload(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return default


def jdump(p, obj):
    Path(p).write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--examples", default=str(ROOT / "examples"))
    a = ap.parse_args()
    work = Path(a.work)
    ex = Path(a.examples)
    syn = ex / "synthetic_case"
    if not (syn / "input" / "case.json").is_file():
        print("ERROR: synthetic case missing at", syn); return 2
    base = work / "_selfcheck"
    if base.exists():
        shutil.rmtree(base)
    run_dir = base / "run"
    inp = run_dir / "input"
    wdir = run_dir / "work"
    out = run_dir / "output"
    shutil.copytree(syn / "input", inp)
    wdir.mkdir(parents=True)

    r = run("probe_env.py", "--work", str(wdir))
    check("probe_env runs", r.returncode == 0)
    r = run("read_case.py", "--input", str(inp), "--work", str(wdir))
    brief = jload(wdir / "case_brief.json", {})
    check("read_case runs and finds 3 candidate plans",
          r.returncode == 0 and brief.get("counts", {}).get("candidate_plans") == 3
          and len(brief.get("sources", [])) == 2,
          f"counts={brief.get('counts')}")
    check("materials extracted (protocol + report)", len(jload(wdir / "materials_index.json", [])) >= 2)
    r = run("extract_plan.py", "--work", str(wdir))
    contracts = jload(wdir / "contracts.json", {})
    plans = jload(wdir / "plans.json", {})
    diffs = jload(wdir / "version_diffs.json", {})
    check("extract_plan normalises contracts",
          r.returncode == 0 and len(contracts.get("resources", [])) == 4
          and len(contracts.get("price_contracts", [])) == 4
          and len(contracts.get("parameter_domains", [])) == 6
          and len(contracts.get("required_validation", [])) == 6
          and contracts.get("budget", {}).get("limit") == 24000
          and contracts.get("deadline", {}).get("window_days") == 42,
          f"res={len(contracts.get('resources', []))} prices={len(contracts.get('price_contracts', []))} "
          f"domains={len(contracts.get('parameter_domains', []))} validations={len(contracts.get('required_validation', []))} "
          f"window={contracts.get('deadline', {}).get('window_days')}")
    check("extract_plan normalises 3 candidates",
          len(plans.get("candidates", [])) == 3 and
          [c["plan_id"] for c in plans["candidates"]] == ["P1", "P2", "P3"])
    check("version diffs detected (P1->P2, P2->P3)",
          len(diffs.get("consecutive", [])) == 2 and
          {"parameters.centrifuge_rpm", "parameters.seeding_density_per_well"} <=
          {d["field"] for d in diffs["consecutive"][0]["diffs"]} and
          {"parameters.incubation_temp_C", "samples.required"} <=
          {d["field"] for d in diffs["consecutive"][1]["diffs"]},
          str([len(d["diffs"]) for d in diffs.get("consecutive", [])]))
    r = run("recompute.py", "--work", str(wdir))
    calc = jload(wdir / "calculations.json", {})
    c = calc.get("candidates", {})
    p1 = c.get("P1", {})
    p2 = c.get("P2", {})
    p3 = c.get("P3", {})
    check("recompute costs from price contracts (P1 8090, P2 4310, P3 4310)",
          r.returncode == 0 and p1.get("cost_total") == 8090 and p2.get("cost_total") == 4310
          and p3.get("cost_total") == 4310,
          f"{p1.get('cost_total')}/{p2.get('cost_total')}/{p3.get('cost_total')}")
    check("P2 duration = 7.5 + 6 + 3 = 16.5 d, within 42",
          abs(p2.get("duration_days", 0) - 16.5) < 1e-9 and p2.get("time_within") is True,
          str(p2.get("duration_days")))
    check("P1 negatives include rpm/time domain + samples + equipment cap",
          {"param_out_of_domain", "samples_shortage", "equipment_limit_exceeded"} <=
          {n["code"] for n in p1.get("negatives", [])} and
          set(p1.get("failed_validations", [])) >= {"V4", "V5"},
          f"neg={[n['code'] for n in p1.get('negatives', [])]} failed={p1.get('failed_validations')}")
    check("P2 viable (no negatives, all validations pass)",
          p2.get("negatives") == [] and p2.get("failed_validations") == [] and p2.get("viable") is True)
    check("P3 negatives include temp domain + samples; V6 fails",
          {"param_out_of_domain", "samples_shortage"} <= {n["code"] for n in p3.get("negatives", [])}
          and "V6" in p3.get("failed_validations", []),
          f"neg={[n['code'] for n in p3.get('negatives', [])]} failed={p3.get('failed_validations')}")
    cap2 = p2.get("capability_checks", [])
    check("equipment capability checks: 4000<=15000 rpm, 37<=37 C",
          any(x["parameter"] == "centrifuge_rpm" and x["passed"] for x in cap2)
          and any(x["parameter"] == "incubation_temp_C" and x["passed"] for x in cap2),
          str([(x["limit"], x["passed"]) for x in cap2]))

    shutil.copyfile(syn / "final_plan.json", wdir / "final_plan.json")
    shutil.copyfile(syn / "revisions.json", wdir / "revisions.json")
    r = run("recompute.py", "--work", str(wdir))
    calc = jload(wdir / "calculations.json", {})
    fc = calc.get("final_plan") or {}
    check("final plan recompute: cost 4310, duration 16.5 d, samples 48/48, no negatives",
          abs(fc.get("cost_total", 0) - 4310) < 1e-9 and abs(fc.get("duration_days", 0) - 16.5) < 1e-9
          and fc.get("samples", {}).get("required") == 48 and fc.get("samples", {}).get("available") == 48
          and fc.get("negatives") == [] and fc.get("failed_validations") == [],
          f"cost={fc.get('cost_total')} dur={fc.get('duration_days')} neg={[n['code'] for n in fc.get('negatives', [])]}")
    check("all 6 required validations pass for final plan",
          len(fc.get("validation_results", [])) == 6 and all(
              x["passed"] is True for x in fc["validation_results"]),
          str([(x["id"], x["passed"]) for x in fc.get("validation_results", [])]))
    r = run("validate_plan.py", "--work", str(wdir))
    val = jload(wdir / "validation.json", {})
    codes = sorted({v["code"] for v in val.get("violations", [])})
    check("validate_plan PASS", r.returncode == 0 and val.get("status") == "PASS", f"violations={codes}")
    if val.get("violations"):
        print(r.stdout[-3000:])
    st = val.get("stats", {})
    check("six elements complete", all(val.get("six_elements", {}).values()), str(val.get("six_elements")))
    check("plan element counts (2 hyps, 4 vars, 3 controls, 6 steps, 2 DCs, 3 risks, 4 confirmations)",
          (st.get("hypotheses"), st.get("variables"), st.get("controls"), st.get("steps"),
           st.get("decision_criteria"), st.get("risks"), st.get("confirmations")) == (2, 4, 3, 6, 2, 3, 4),
          str((st.get("hypotheses"), st.get("variables"), st.get("controls"), st.get("steps"),
               st.get("decision_criteria"), st.get("risks"), st.get("confirmations"))))
    check("anchors resolved >= 3", st.get("anchors_resolved", 0) >= 3,
          f"{st.get('anchors_resolved')}/{st.get('anchors_total')}")
    ev = jload(wdir / "evidence.json", {})
    check("evidence resolves contract refs + anchors",
          len(ev.get("contract_refs", {}).get("price_contracts", [])) == 4
          and any(a["kind"] == "calc" and a["resolved"] for a in ev.get("anchors", []))
          and any(a["kind"] == "source" and a["resolved"] for a in ev.get("anchors", [])))

    # determinism
    w2 = base / "det"
    shutil.copytree(wdir, w2)
    run("recompute.py", "--work", str(w2), "--quiet")
    run("validate_plan.py", "--work", str(w2), "--quiet")
    check("deterministic recompute+validate",
          jload(w2 / "calculations.json") == calc and jload(w2 / "validation.json") == val)

    # assemble
    r = run("assemble.py", "--work", str(wdir), "--output", str(out))
    expected = {"experimental_plan.md", "plan.json", "calculations.json", "revisions.json",
                "risks.json", "confirmations.json", "evidence.json", "audit_report.md",
                "validation.json", "change_log.json", "result.json"}
    files = {p.name for p in out.iterdir() if p.is_file()} if out.is_dir() else set()
    check("assemble PASS with 11 deliverables",
          r.returncode == 0 and expected <= files and all((out / f).stat().st_size > 0 for f in expected),
          f"missing={sorted(expected - files)}")
    result = jload(out / "result.json", {})
    contract = brief.get("output_contract", {})
    check("result has case_id + all contract keys",
          result.get("case_id") == brief["case_id"] and all(k in result for k in contract),
          f"keys_missing={sorted(set(contract) - set(result))}")
    check("result contract mapping",
          result.get("experimental_plan") == "experimental_plan.md"
          and result.get("basis_and_risks") == "risks.json"
          and result.get("confirmations") == "confirmations.json"
          and result.get("evidence") == "evidence.json"
          and result.get("change_log") == "change_log.json",
          str({k: result.get(k) for k in contract}))
    plan_md = (out / "experimental_plan.md").read_text(encoding="utf-8")
    check("executable plan has all sections",
          all(f"## {i}." in plan_md for i in range(1, 13)) and "边界声明" in plan_md,
          f"chars={len(plan_md)}")
    check("plan shows recomputed numbers (4310, 16.5, 42)",
          "4310" in plan_md and "16.5" in plan_md and "42" in plan_md)
    pj = jload(out / "plan.json", {})
    check("plan.json has recomputed summary + final plan",
          pj.get("recomputed", {}).get("cost_total") == 4310 and pj.get("final_plan", {}).get("based_on") == "P2")
    rj = jload(out / "revisions.json", {})
    check("revisions.json has versions + refinements + version_diffs",
          len(rj.get("versions", [])) == 3 and len(rj.get("refinements", [])) == 1
          and len(rj.get("version_diffs", [])) == 2)
    cl = jload(out / "change_log.json", {})
    check("change_log has actions + unresolved (open confirmations)",
          len(cl.get("actions", [])) >= 6 and len(cl.get("unresolved", [])) >= 4)

    # stale assemble refusal
    w_stale = base / "stale"
    shutil.copytree(wdir, w_stale)
    fp = jload(w_stale / "final_plan.json")
    fp["title"] = fp.get("title", "") + "（改动）"
    jdump(w_stale / "final_plan.json", fp)
    r = run("assemble.py", "--work", str(w_stale), "--output", str(base / "stale_out"))
    check("assemble refuses stale validation", r.returncode != 0 and "changed after validate" in (r.stdout + r.stderr),
          (r.stdout + r.stderr).strip()[:120])

    # ---- negative tests ----
    def neg(name, mutate, expected, rerun_recompute=True, mutate_work=None):
        w3 = base / ("neg_" + name)
        shutil.copytree(wdir, w3)
        fp3 = jload(w3 / "final_plan.json")
        rv3 = jload(w3 / "revisions.json")
        res = mutate(fp3, rv3, w3) if mutate else None
        if mutate_work:
            mutate_work(w3)
        jdump(w3 / "final_plan.json", fp3)
        jdump(w3 / "revisions.json", rv3)
        if rerun_recompute:
            run("recompute.py", "--work", str(w3), "--quiet")
        rr = run("validate_plan.py", "--work", str(w3), "--quiet")
        vv = jload(w3 / "validation.json", {}) or {}
        got = {x["code"] for x in vv.get("violations", [])}
        check(f"NEG {name}: {expected}", rr.returncode == 1 and expected in got,
              f"rc={rr.returncode} got={sorted(got)[:8]}")

    def m_cost(fp, rv, w):
        fp["cost_total"] = 9999
    neg("declared_cost_mismatch", m_cost, "E_DECLARED_MISMATCH")

    def m_price(fp, rv, w):
        fp["line_items"][0]["unit_price"] = 3000
    neg("price_mismatch", m_price, "E_PRICE_MISMATCH")

    def m_param(fp, rv, w):
        fp["parameters"]["centrifuge_rpm"] = 20000
    neg("parameter_out_of_domain", m_param, "E_NEGATIVE_CONSTRAINT")

    def m_falsifier(fp, rv, w):
        fp["hypotheses"][0].pop("falsifiable_by", None)
    neg("hypothesis_without_falsifier", m_falsifier, "E_HYPOTHESIS_NO_FALSIFIER")

    def m_controls(fp, rv, w):
        fp["controls"] = [fp["controls"][2]]
    neg("only_blank_control", m_controls, "E_CONTROLS_TOO_FEW")

    def m_risk(fp, rv, w):
        fp["risks"][0].pop("alternative", None)
    neg("risk_without_alternative", m_risk, "E_RISK_NO_ALTERNATIVE")

    def m_conf(fp, rv, w):
        fp["confirmations"] = [c for c in fp["confirmations"] if c["id"] != "C2"]
    neg("confirmation_missing_equipment_topic", m_conf, "E_CONF_TOPIC_MISSING")

    def m_rev(fp, rv, w):
        rv["versions"][0]["verdict"] = "viable"
    neg("revision_contradicts_calc", m_rev, "E_REVISION_CONTRADICTS_CALC")

    def m_refine(fp, rv, w):
        fp["parameters"]["seeding_density_per_well"] = 7000
    neg("undocumented_refinement", m_refine, "E_UNDOCUMENTED_REFINEMENT")

    def m_anchor(fp, rv, w):
        fp["hypotheses"][0]["basis"] = "SRC-99"
    neg("unknown_anchor", m_anchor, "E_UNKNOWN_ANCHOR")

    def m_dc(fp, rv, w):
        fp["decision_criteria"][0].pop("failure_criterion", None)
    neg("decision_criterion_incomplete", m_dc, "E_DC_FIELD")

    def m_dep(fp, rv, w):
        fp["steps"][0]["depends_on"] = ["S99"]
    neg("step_unknown_dependency", m_dep, "E_STEP_DEP")

    def m_ver(fp, rv, w):
        rv["versions"] = [v for v in rv["versions"] if v["plan_id"] != "P3"]
    neg("revision_missing_version", m_ver, "E_REVISION_MISSING_VERSION")

    def m_unknown_rule(fp, rv, w):
        cw = jload(w / "contracts.json")
        cw["required_validation"].append({"id": "V7", "type": "custom_lab_check", "limit": 1,
                                          "parameter": "", "operator": "", "raw": {}, "source_ref": "test"})
        jdump(w / "contracts.json", cw)
    neg("unverifiable_required_rule", m_unknown_rule, "E_VALIDATION_UNVERIFIED")

    # ---- ship example output (clearly marked synthetic) ----
    ex_out = ex / "example_output"
    if ex_out.exists():
        shutil.rmtree(ex_out)
    ex_out.mkdir(parents=True)
    for f in expected:
        shutil.copyfile(out / f, ex_out / f)
    (ex_out / "README.md").write_text(
        "# Example output (SYNTHETIC — self-check fixture, NOT a hidden/formal case result)\n\n"
        "Produced by `python3 scripts/selfcheck.py --work <work>` from `examples/synthetic_case/` "
        "(invented A549 LDH assay case with organizer contracts). It demonstrates the interface "
        "and full flow only; not a prepared answer.\n", encoding="utf-8")

    passed = sum(1 for _, ok, _ in RESULTS if ok)
    total = len(RESULTS)
    print(f"\nRESULT: {'PASS' if passed == total else 'FAIL'} ({passed}/{total} checks)")
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
