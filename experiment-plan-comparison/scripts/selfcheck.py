#!/usr/bin/env python3
"""End-to-end self-check on the bundled SYNTHETIC plan-comparison case.

Usage: python3 selfcheck.py --work /tmp/compare-selfcheck
Expected: RESULT: PASS (n/n checks)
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
SYN = SKILL / "examples" / "synthetic_case"


def run(args, expect_ok=True):
    proc = subprocess.run([sys.executable] + [str(a) for a in args], cwd=str(HERE), capture_output=True, text=True, env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'})
    return proc, (proc.returncode == 0) == expect_ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    base = Path(args.work).resolve()
    root = base if base.name == "_selfcheck" else base / "_selfcheck"
    if root.exists():
        shutil.rmtree(root)
    INP = root / "input"
    W = root / "work"
    O = root / "out"
    (INP / "materials").mkdir(parents=True)
    shutil.copyfile(SYN / "case.json", INP / "case.json")
    shutil.copyfile(SYN / "task.md", INP / "task.md")
    for p in (SYN / "materials").iterdir():
        shutil.copyfile(p, INP / "materials" / p.name)
    W.mkdir(parents=True)
    checks = []

    def check(name, cond, detail=""):
        checks.append(bool(cond))
        print(f"[{'PASS' if cond else 'FAIL'}] {name}" + (f" — {detail}" if detail and not cond else ""))

    p, ok = run([HERE / "discover_input.py", "--input", INP, "--work", W])
    check("discover_input runs", ok, p.stdout + p.stderr)
    im = json.loads((W / "input_map.json").read_text())
    check("3 plans detected with versions", len(im["plan_lists"]) == 1 and im["plan_lists"][0]["count"] == 3 and {x["version"] for x in im["plan_lists"][0]["plans"]} == {"v1", "v2", "v3"})
    check("contract shapes found (budget/deadline/resources/domains/validation)", all(k in im["contract_shapes"] for k in ("budget", "deadline", "resources", "parameter_domains", "required_validation")))

    p, ok = run([HERE / "extract_docs.py", "--input", INP, "--work", W])
    check("extract_docs runs with block anchors", ok and (W / "materials.txt").exists(), p.stdout + p.stderr)
    blocks = (W / "materials.txt").read_text()
    check("preliminary data quotes anchored as blocks b0002-b0004", "[b0002]" in blocks and "[b0004]" in blocks and "ELISA workflow recovered 92%" in blocks)

    shutil.copyfile(SYN / "analysis.json", W / "analysis.json")
    shutil.copyfile(SYN / "review.json", W / "review.json")
    p, ok = run([HERE / "calc_compare.py", "--work", W])
    check("calc_compare runs", ok, p.stdout + p.stderr)
    calc = json.loads((W / "calculations.json").read_text())
    cp = {x["plan_id"]: x for x in calc["plans"]}
    check("P1 conditionally feasible: cost 10400, 20 d, score 0.5", cp["P1"]["verdict"] == "conditionally_feasible" and cp["P1"]["cost"]["total"] == 10400 and cp["P1"]["timeline"]["total_days"] == 20 and cp["P1"]["score"] == 0.5 and any("high_risk_without_fallback" in c for c in cp["P1"]["conditions"]))
    check("P2 conditionally feasible: 6600, 23 d (=4+3+4+12), score 0.65", cp["P2"]["cost"]["total"] == 6600 and cp["P2"]["timeline"]["total_days"] == 23 and cp["P2"]["score"] == 0.65 and any("equipment_external" in c for c in cp["P2"]["conditions"]) and any("ethics_pending" in c for c in cp["P2"]["conditions"]))
    check("P3 infeasible with 2 blockers (domain + deadline)", cp["P3"]["verdict"] == "infeasible" and len(cp["P3"]["blockers"]) == 2 and any("parameter_out_of_domain" in b for b in cp["P3"]["blockers"]) and any("deadline_exceeded" in b for b in cp["P3"]["blockers"]))
    check("ranking P2 > P1; P3 not ranked", calc["ranking"] == ["P2", "P1"] and cp["P3"]["rank"] is None)
    check("selection P2 with confidence medium", calc["selection"]["recommended_plan"] == "P2" and calc["selection"]["confidence"] == "medium")
    check("sensitivity detects weight_x2:M1 flip to P1", calc["sensitivity"]["changes_on_other_weights"] == ["weight_x2:M1"] and any(s["top"] == "P1" for s in calc["sensitivity"]["scenarios"] if s["scenario"] == "weight_x2:M1"))
    check("weights source = input, normalized 0.35/0.40/0.25", calc["weights_source"] == "input" and [round(m["weight_normalized"], 2) for m in calc["metrics"]] == [0.35, 0.40, 0.25])

    p, ok = run([HERE / "validate_review.py", "--work", W])
    check("review validates against recomputation", ok and "RESULT: PASS" in p.stdout, p.stdout + p.stderr)

    p, ok = run([HERE / "assemble_outputs.py", "--input", INP, "--work", W, "--output", O])
    check("assemble PASS", ok and "FINALIZE: PASS" in p.stdout, p.stdout + p.stderr)
    res = json.loads((O / "result.json").read_text())
    check("result.json: case_id/status/recommended P2", res["case_id"] == "SELF-CMP-01" and res["status"] == "ok" and res["recommended_plan"] == "P2" and res["selection_status"] == "selected")
    need = ["comparison_matrix.json", "selection.json", "plan.json", "risks.json", "confirmations.json", "calculations.json", "evidence.json", "comparison_report.md", "validation.json", "result.json"]
    check("all 10 deliverables present and non-empty", all((O / f).exists() and (O / f).stat().st_size > 0 for f in need))
    mat = json.loads((O / "comparison_matrix.json").read_text())
    check("matrix: 3 plans x 9 fields, 27/27 filled", len(mat["plans"]) == 3 and len(mat["fields"]) == 9 and mat["completeness"]["cells_filled"] == 27)
    check("plan.json = recommended P2 profile with conditions", json.loads((O / "plan.json").read_text())["plan_id"] == "P2" and json.loads((O / "plan.json").read_text())["conditions_to_close"])
    report = (O / "comparison_report.md").read_text()
    check("report contains recomputed numbers and selection", "6600" in report and "23" in report and "P2" in report and "0.65" in report)

    # ---------------- negative tests
    review = json.loads((SYN / "review.json").read_text())

    def write_review(obj, name):
        (W / name).write_text(json.dumps(obj, ensure_ascii=False, indent=2))
        return name

    def validate_with(obj):
        name = write_review(obj, "neg_review.json")
        return run([HERE / "validate_review.py", "--work", W, "--review", name]) if False else run([HERE / "validate_review.py", "--work", W])

    # The validator reads work/review.json; swap in mutated copies then restore.
    orig_review = (W / "review.json").read_text()

    def with_mutation(mutate, name):
        r = copy.deepcopy(review)
        mutate(r)
        (W / "review.json").write_text(json.dumps(r, ensure_ascii=False, indent=2))
        p, ok = run([HERE / "validate_review.py", "--work", W], expect_ok=False)
        (W / "review.json").write_text(orig_review)
        return p, ok

    p, ok = with_mutation(lambda r: r["matrix"]["plans"]["P2"].pop("parameters"), "missing_cell")
    check("negative: missing matrix cell rejected", ok and "parameters" in p.stdout and "empty" in p.stdout, p.stdout)

    p, ok = with_mutation(lambda r: [n.__setitem__("value", 6000) for n in r["numbers_cited"] if n["plan_id"] == "P2" and n["field"] == "cost.total"], "wrong_number")
    check("negative: wrong number rejected", ok and "does not match recomputed" in p.stdout, p.stdout)

    p, ok = with_mutation(lambda r: r["evidence_quotes"][1].__setitem__("quote", "The automated analyzer recovered 99% of spiked analyte"), "fake_quote")
    check("negative: fabricated evidence quote rejected", ok and "not verbatim" in p.stdout, p.stdout)

    p, ok = with_mutation(lambda r: r["selection"].__setitem__("recommended_plan", "P1"), "bad_rec")
    check("negative: recommendation contradicting calculations rejected", ok and "contradicts calculations" in p.stdout, p.stdout)

    p, ok = with_mutation(lambda r: (r["selection"].__setitem__("recommended_plan", "P3"), r["selection"].__setitem__("override_reason", "prefer higher sensitivity"), r["selection"].__setitem__("why_not_others", {"P1": "lower score in the weighted matrix", "P2": "lower sensitivity than P3"})), "override_infeasible")
    check("negative: override to infeasible plan rejected", ok and "infeasible plan P3" in p.stdout, p.stdout)

    p, ok = with_mutation(lambda r: r.__setitem__("risks", [x for x in r["risks"] if not (x["plan_id"] == "P2" and x["id"] == "R2")]), "missing_high_risk")
    check("negative: high risk of recommended plan missing rejected", ok and "R2" in p.stdout and "missing" in p.stdout, p.stdout)

    p, ok = with_mutation(lambda r: (r.__setitem__("confirmations", []), r["selection"].__setitem__("confidence", "medium")), "no_confs")
    check("negative: missing confirmations rejected", ok and "confirmations empty" in p.stdout, p.stdout)

    p, ok = with_mutation(lambda r: r.__setitem__("limitations", []), "no_limits")
    check("negative: missing limitations rejected", ok and "limitations missing" in p.stdout, p.stdout)
    run([HERE / "validate_review.py", "--work", W])  # refresh validation.json after restored review

    # arithmetic gate: make P2 exceed the budget -> P2 infeasible, P1 becomes selected
    ana = json.loads((SYN / "analysis.json").read_text())
    W2 = root / "work_budget"
    shutil.copytree(W, W2)
    for pl in ana["candidate_plans"]:
        if pl["plan_id"] == "P2":
            pl["line_items"][0]["qty"] = 10  # 10*1200 + 600 + 1200 = 13800 > 12000
    (W2 / "analysis.json").write_text(json.dumps(ana, ensure_ascii=False, indent=2))
    p, ok = run([HERE / "calc_compare.py", "--work", W2])
    calc2 = json.loads((W2 / "calculations.json").read_text())
    cp2 = {x["plan_id"]: x for x in calc2["plans"]}
    check("budget arithmetic: P2 13800 > 12000 -> infeasible, P1 selected", ok and cp2["P2"]["cost"]["total"] == 13800 and cp2["P2"]["verdict"] == "infeasible" and any("budget_exceeded" in b for b in cp2["P2"]["blockers"]) and calc2["selection"]["recommended_plan"] == "P1", p.stdout + p.stderr)

    # parameter domain gate: P2 incubation 45 -> infeasible
    ana2 = json.loads((SYN / "analysis.json").read_text())
    W3 = root / "work_domain"
    shutil.copytree(W, W3)
    for pl in ana2["candidate_plans"]:
        if pl["plan_id"] == "P2":
            pl["fields"]["parameters"]["incubation_temp_C"] = 45
    (W3 / "analysis.json").write_text(json.dumps(ana2, ensure_ascii=False, indent=2))
    p, ok = run([HERE / "calc_compare.py", "--work", W3])
    cp3 = {x["plan_id"]: x for x in json.loads((W3 / "calculations.json").read_text())["plans"]}
    check("parameter domain: P2 45 outside [20,40] -> infeasible", ok and cp3["P2"]["verdict"] == "infeasible" and any("parameter_out_of_domain" in b for b in cp3["P2"]["blockers"]), p.stdout + p.stderr)

    # unknown / unsupported validation type -> not_evaluated, never silent pass
    ana3 = json.loads((SYN / "analysis.json").read_text())
    W4 = root / "work_unknown"
    shutil.copytree(W, W4)
    ana3["required_validation"].append({"id": "V9", "type": "linearity_r2", "parameter": "sample_volume_uL", "min": 0.99})
    (W4 / "analysis.json").write_text(json.dumps(ana3, ensure_ascii=False, indent=2))
    p, ok = run([HERE / "calc_compare.py", "--work", W4])
    cp4 = {x["plan_id"]: x for x in json.loads((W4 / "calculations.json").read_text())["plans"]}
    v9 = [v for v in cp4["P1"]["validations"] if v["id"] == "V9"]
    check("unsupported validation type recorded as not_evaluated (not passed)", ok and v9 and v9[0]["status"] == "not_evaluated" and any("validation_not_evaluated" in c for c in cp4["P1"]["conditions"]), p.stdout + p.stderr)

    # output contract mapping
    W5 = root / "work_contract"
    shutil.copytree(W, W5)
    (W5 / "output_contract.json").write_text(json.dumps({"fields": {"comparison_matrix": "matrix.json", "selection_conclusion": "selection.json", "risk_register": "risk_register.json", "experimental_plan": "plan.json"}}))
    p, ok = run([HERE / "assemble_outputs.py", "--input", INP, "--work", W5, "--output", root / "out_contract"])
    res5 = json.loads((root / "out_contract" / "result.json").read_text()) if ok else {}
    check("output_contract fields mapped/copied", ok and res5.get("comparison_matrix") == "matrix.json" and (root / "out_contract" / "matrix.json").exists() and res5.get("risk_register") == "risk_register.json" and res5.get("experimental_plan") == "plan.json", p.stdout + p.stderr)

    passed = sum(1 for c in checks if c)
    print(f"RESULT: {'PASS' if passed == len(checks) else 'FAIL'} ({passed}/{len(checks)} checks)")
    sys.exit(0 if passed == len(checks) else 1)


if __name__ == "__main__":
    main()
