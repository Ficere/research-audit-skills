#!/usr/bin/env python3
"""End-to-end self-check on a synthetic manuscript-review case (self-made, non-hidden).

Usage:
  python3 scripts/selfcheck.py --work /tmp/msreview-selfcheck

Builds a synthetic manuscript with known, deliberately planted problems (abstract vs body
numbers, missing reference [3], author-year/marker mismatch, p-value without test/CI, missing
randomization/blinding report, missing disclosures, figure without caption, one needs_review
claim), runs discover -> extract -> checks -> validate -> finalize, and asserts: block anchoring,
verbatim quote hard gates, facet coverage/status computation, evidence char offsets, report
contents, contract gate, determinism, and 7 negative cases.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def run(script, *args, expect=0):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    p = subprocess.run([sys.executable, str(HERE / script), *map(str, args)],
                       capture_output=True, text=True, env=env)
    if expect is not None and p.returncode != expect:
        raise AssertionError(f"{script} exit={p.returncode} (expected {expect})\nSTDOUT:\n{p.stdout}\nSTDERR:\n{p.stderr}")
    return p


MANUSCRIPT = """# Effects of compound Z on plant growth under drought

## Abstract

We investigated whether compound Z improves drought tolerance in wheat. In a greenhouse experiment with n = 120 plants, compound Z increased shoot biomass by 25% compared with controls (p = 0.04). These results suggest compound Z is a promising treatment for drought-prone agriculture.

## Introduction

Drought reduces crop yields. Previous work has shown that compound Z can affect root growth [1]. Smith et al. (2019) reported that compound Z doubles yield under field conditions [2]. However, the mechanism remains unclear.

## Methods

We grew 110 wheat plants in a greenhouse and assigned them to control or compound Z treatment. Shoot biomass was measured after 21 days. Plants were watered every two days.

## Results

Across n = 110 plants, compound Z increased shoot biomass by 18% compared with controls (p = 0.04). Root length was also higher in treated plants. The effect was consistent across three harvests (Figure 1).

## Discussion

Our results show that compound Z improves drought tolerance. This is consistent with Jones [2] who found similar effects. A recent meta-analysis [3] also supports this. The study has limitations, including a single cultivar and one greenhouse. Future work should test field conditions.

## References

[1] Smith JA, et al. (2019). Compound Z and root growth in wheat. Journal of Plant Science.

[2] Jones B. (2020). Drought responses in cereals. Agricultural Research.
"""

FACETS = [
    {"name": "numeric_consistency", "description": "Numbers agree across abstract, text, tables and figures.",
     "checklist": ["abstract vs methods/results", "text vs tables/figures"]},
    {"name": "citation_support", "description": "Citation markers resolve to references and cited sources support claims.",
     "checklist": ["markers vs reference list", "author/year match"]},
    {"name": "statistics_reporting", "description": "Tests, n, effect sizes, uncertainty and p-values are reported correctly.",
     "checklist": ["test named", "test statistic/df", "effect size/CI"]},
    {"name": "methodology", "description": "Design, randomization, blinding, sample size and controls are described.",
     "checklist": ["randomization/blinding", "sample size"]},
    {"name": "logical_consistency", "description": "Claims follow from evidence and limitations are stated honestly.",
     "checklist": ["claim strength vs design", "limitations"]},
    {"name": "reporting_norms", "description": "Required disclosures are present (data availability, funding, competing interests, ethics).",
     "checklist": ["data availability", "funding", "competing interests", "ethics/consent"]},
    {"name": "data_integrity", "description": "No duplicated text or fabricated/internally inconsistent data.",
     "checklist": ["duplicate sentences", "counts add up"]},
]


def build_case(root):
    inp = root / "input"
    inp.mkdir(parents=True, exist_ok=True)
    (inp / "manuscript.md").write_text(MANUSCRIPT, encoding="utf-8")
    case = {
        "case_id": "SELF-MSR-01",
        "output_contract": ["review_report", "findings", "evidence", "revisions", "coverage",
                            "needs_review", "result_status", "summary"],
        "review_facets": FACETS,
        "required_finding_fields": ["facet", "type", "severity", "location", "issue", "evidence",
                                    "suggested_revision"],
        "manuscript": "manuscript.md",
    }
    (inp / "case.json").write_text(json.dumps(case, ensure_ascii=False, indent=2), encoding="utf-8")
    (inp / "task.md").write_text(
        "# Synthetic manuscript review task (self-check fixture)\nReview the manuscript on the listed "
        "facets. Return typed findings with verbatim block-anchored evidence and executable revisions; "
        "mark unresolved items needs_review and list unchecked facets.\n", encoding="utf-8")
    return inp


def block_of(man, fragment):
    for b in man["blocks"]:
        if fragment in b["text"]:
            return b["block_id"]
    raise KeyError(fragment)


def make_findings(man):
    return {
        "findings": [
            {"finding_id": "F001", "facet": "numeric_consistency", "type": "statistics_issue",
             "severity": "major", "confidence": 0.95,
             "location": {"block_id": block_of(man, "25% compared with controls"),
                          "quote": "compound Z increased shoot biomass by 25% compared with controls"},
             "issue": "Abstract reports a 25% biomass increase, but the Results section reports 18% for the same comparison.",
             "evidence": "Results state 'compound Z increased shoot biomass by 18% compared with controls'; the abstract's 25% is not found anywhere in the body.",
             "suggested_revision": "Align the abstract with the Results (18%), or correct the Results and explain the recalculation in the Methods."},
            {"finding_id": "F002", "facet": "numeric_consistency", "type": "statistics_issue",
             "severity": "major", "confidence": 0.9,
             "location": {"block_id": block_of(man, "n = 120 plants"), "quote": "n = 120 plants"},
             "issue": "Abstract reports n = 120 plants while Methods and Results report n = 110.",
             "evidence": "Methods say 'We grew 110 wheat plants' and Results say 'Across n = 110 plants'; 120 does not appear in the body.",
             "suggested_revision": "Use the actual analysed sample size (110) consistently in the abstract, or explain the 10 excluded plants with a flow statement."},
            {"finding_id": "F003", "facet": "citation_support", "type": "citation_mismatch",
             "severity": "major", "confidence": 0.9,
             "location": {"block_id": block_of(man, "Smith et al. (2019)"),
                          "quote": "Smith et al. (2019) reported that compound Z doubles yield under field conditions [2]"},
             "issue": "The sentence attributes a field-yield claim to Smith et al. (2019) but the marker [2] points to Jones (2020), a different paper.",
             "evidence": "Reference [2] is 'Jones B. (2020). Drought responses in cereals'; Smith et al. (2019) is reference [1], which is about root growth.",
             "suggested_revision": "Cite the Smith et al. (2019) reference ([1]) if it truly reports field yield, or reword the claim to match Jones (2020)."},
            {"finding_id": "F004", "facet": "citation_support", "type": "citation_mismatch",
             "severity": "major", "confidence": 0.98,
             "location": {"block_id": block_of(man, "A recent meta-analysis [3]"),
                          "quote": "A recent meta-analysis [3] also supports this."},
             "issue": "Citation marker [3] has no corresponding entry in the reference list.",
             "evidence": "The reference list contains only [1] and [2].",
             "suggested_revision": "Add the full meta-analysis reference as [3] or remove the unsupported sentence."},
            {"finding_id": "F005", "facet": "statistics_reporting", "type": "statistics_issue",
             "severity": "major", "confidence": 0.85,
             "location": {"block_id": block_of(man, "p = 0.04"), "quote": "p = 0.04"},
             "issue": "A p-value is reported without naming the statistical test, its statistic/df, or an effect size/confidence interval.",
             "evidence": "The text contains 'p = 0.04' but no test name (t-test, ANOVA, etc.), no test statistic and no confidence interval.",
             "suggested_revision": "State the test used, the test statistic and df, the effect size with 95% CI, and how the 18%/25% difference was estimated."},
            {"finding_id": "F006", "facet": "methodology", "type": "method_gap",
             "severity": "major", "confidence": 0.8,
             "location": {"block_id": block_of(man, "assigned them to control"),
                          "quote": "We grew 110 wheat plants in a greenhouse and assigned them to control or compound Z treatment."},
             "issue": "Assignment to treatment groups is described without randomization, allocation concealment or blinding, so allocation bias cannot be ruled out.",
             "evidence": "The Methods mention assignment to control or compound Z treatment but never mention randomization or blinding.",
             "suggested_revision": "Report how plants were randomized to groups, whether outcome assessment was blinded, and any allocation concealment; if not done, state this as a limitation."},
            {"finding_id": "F007", "facet": "reporting_norms", "type": "norm_issue",
             "severity": "minor", "confidence": 0.85,
             "location": {"block_id": block_of(man, "The study has limitations"),
                          "quote": "The study has limitations, including a single cultivar and one greenhouse."},
             "issue": "Required disclosure statements are missing: data availability, funding, competing interests and ethics/consent.",
             "evidence": "No data-availability, funding, competing-interests or ethics/consent statement appears anywhere in the manuscript.",
             "suggested_revision": "Add data availability, funding, competing interests and ethics/consent statements (or explicit 'not applicable' statements)."},
            {"finding_id": "F008", "facet": "logical_consistency", "type": "needs_review",
             "severity": "info", "confidence": 0.5,
             "location": {"block_id": block_of(man, "promising treatment for drought-prone agriculture"),
                          "quote": "These results suggest compound Z is a promising treatment for drought-prone agriculture."},
             "issue": "The abstract conclusion generalizes from a single greenhouse experiment to drought-prone agriculture; field relevance is not established by the supplied text.",
             "evidence": "The manuscript reports one greenhouse trial in one cultivar and mentions future field work, but no field data are supplied.",
             "question": "Does the case's review requirements treat this greenhouse-only result as sufficient support for the 'promising treatment' claim, or should it be qualified?",
             "suggested_revision": "Consider qualifying the conclusion as preliminary greenhouse evidence."},
        ]
    }


def make_coverage(data_integrity_checked=True):
    return {
        "numeric_consistency": {"checked": True,
                                "notes": "Compared abstract numbers with Methods/Results: 25% vs 18% and n=120 vs n=110."},
        "citation_support": {"checked": True,
                             "notes": "Compared numeric markers and author-year cites with the reference list."},
        "statistics_reporting": {"checked": True,
                                 "notes": "Checked test name, statistic/df, effect size, CI and p-value reporting."},
        "methodology": {"checked": True,
                        "notes": "Checked design, randomization, blinding and sample size reporting."},
        "logical_consistency": {"checked": True,
                                "notes": "Checked claim strength vs greenhouse design and limitations."},
        "reporting_norms": {"checked": True,
                            "notes": "Checked data availability, funding, competing interests and ethics/consent."},
        "data_integrity": {"checked": data_integrity_checked,
                           "notes": "Checked duplicate sentences and count consistency; no duplicate sentences found."},
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/tmp/msreview-selfcheck")
    a = ap.parse_args()
    root = Path(a.work)
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    inp = build_case(root)
    work, out = root / "work", root / "out"
    work.mkdir(); out.mkdir()
    checks = []

    def ok(name, cond, detail=""):
        checks.append({"name": name, "ok": bool(cond), "detail": str(detail)[:400]})
        if not cond:
            print(f"FAIL {name}: {detail}")

    # 0. discover
    p = run("discover.py", "--input", inp, "--output", out)
    info = json.loads(p.stdout)
    ok("discover.case_id", info["case_id"] == "SELF-MSR-01")
    ok("discover.contract_fields", len(info["contract_fields"]) == 8, info["contract_fields"])

    # 1. extract
    p = run("extract.py", "--input", inp, "--work", work)
    ex = json.loads(p.stdout)
    man = json.loads((work / "manuscript.json").read_text())
    ok("extract.method", ex["method"] == "plain_text", ex["method"])
    ok("extract.blocks", man["n_blocks"] >= 6, man["n_blocks"])
    ok("extract.sections", [s["title"] for s in man["sections"]][1:6] ==
       ["Abstract", "Introduction", "Methods", "Results", "Discussion"], [s["title"] for s in man["sections"]])
    ok("extract.references", len(man["references"]) == 2, man["references"])
    ok("extract.facets", ex["facets_source"].endswith("#review_facets") and len(ex["facets"]) == 7, ex["facets"])
    ok("extract.no_heading_blocks", all(not b["text"].startswith("#") for b in man["blocks"]),
       [b["text"][:20] for b in man["blocks"] if b["text"].startswith("#")])
    ok("extract.abstract_flag", sum(1 for b in man["blocks"] if b["is_abstract"]) == 1)
    names = {b["block_id"]: b["section"] for b in man["blocks"]}
    quote_block = block_of(man, "compound Z increased shoot biomass by 25%")
    ok("extract.block_section", names[quote_block] == "Abstract", names[quote_block])
    ok("extract.blocks_txt", (work / "manuscript_blocks.txt").exists())

    # 2. checks
    p = run("checks.py", "--work", work)
    auto = json.loads((work / "auto_checks.json").read_text())
    kinds = {}
    for s in auto["signals"]:
        kinds[s["kind"]] = kinds.get(s["kind"], 0) + 1
    for k, n in [("abstract_number_not_in_body", 1), ("abstract_sample_size_not_in_body", 1),
                 ("p_value_without_test", 1), ("p_value_without_test_statistic", 1),
                 ("p_value_without_uncertainty", 1), ("citation_marker_without_reference", 1),
                 ("citation_marker_author_year_mismatch", 1),
                 ("figure_or_table_ref_without_caption", 1), ("allocation_blinding_not_reported", 1),
                 ("missing_disclosure", 4)]:
        ok(f"checks.{k}", kinds.get(k) == n, kinds)
    ok("checks.pct_values", auto["numbers"]["percentages"] == {"18": 1, "25": 1}, auto["numbers"]["percentages"])
    ok("checks.not_findings", "signals are" in auto["note"].lower() or "not findings" in auto["note"].lower())
    missing_ref_sig = next(s for s in auto["signals"] if s["kind"] == "citation_marker_without_reference")
    ok("checks.signal_block", missing_ref_sig["blocks"] and all(b in names for b in missing_ref_sig["blocks"]),
       missing_ref_sig["blocks"])

    # 3. write findings + coverage -> validate
    findings_doc = make_findings(man)
    (work / "findings.json").write_text(json.dumps(findings_doc, ensure_ascii=False, indent=2))
    (work / "coverage.json").write_text(json.dumps(make_coverage(), ensure_ascii=False, indent=2))
    p = run("validate.py", "--work", work)
    review = json.loads((work / "review.json").read_text())
    ok("validate.ok", review["validation"]["ok"], review["validation"]["errors"][:2])
    ok("validate.n_findings", review["summary"]["n_findings"] == 8, review["summary"]["n_findings"])
    ok("validate.status", review["result_status"] == "issues_found", review["result_status"])
    ok("validate.severity", review["summary"]["by_severity"] == {"critical": 0, "major": 6, "minor": 1, "info": 1},
       review["summary"]["by_severity"])
    ok("validate.types", review["summary"]["by_type"] == {
        "citation_mismatch": 2, "statistics_issue": 3, "method_gap": 1, "norm_issue": 1, "needs_review": 1},
       review["summary"]["by_type"])
    ok("validate.coverage_status", {k: v["status"] for k, v in review["coverage"].items()} == {
        "numeric_consistency": "issues", "citation_support": "issues", "statistics_reporting": "issues",
        "methodology": "issues", "logical_consistency": "needs_review", "reporting_norms": "issues",
        "data_integrity": "pass"}, {k: v["status"] for k, v in review["coverage"].items()})
    ok("validate.needs_review", review["needs_review"] == ["F008"], review["needs_review"])
    ok("validate.unchecked", review["unchecked_facets"] == [], review["unchecked_facets"])
    ok("validate.quotes_verified", all(f["verified"] for f in review["findings"]))
    ok("validate.char_offsets", all(isinstance(f["location"]["char_start"], int)
                                    and f["location"]["char_end"] > f["location"]["char_start"]
                                    for f in review["findings"]),
       [(f["finding_id"], f["location"]["char_start"]) for f in review["findings"]])
    f001 = next(f for f in review["findings"] if f["finding_id"] == "F001")
    abs_block = next(b for b in man["blocks"] if b["block_id"] == f001["location"]["block_id"])
    ok("validate.char_offsets_in_block",
       abs_block["start"] <= f001["location"]["char_start"] < f001["location"]["char_end"] <= abs_block["end"],
       (f001["location"]["char_start"], abs_block["start"], abs_block["end"]))
    ok("validate.facet_notes", all(v["notes"] for v in review["coverage"].values()))

    # 4. finalize
    p = run("finalize.py", "--input", inp, "--work", work, "--output", out)
    result = json.loads((out / "result.json").read_text())
    ok("finalize.case_id", result["case_id"] == "SELF-MSR-01")
    ok("finalize.contract_fields", all(f in result for f in [
        "review_report", "findings", "evidence", "revisions", "coverage", "needs_review",
        "result_status", "summary"]), sorted(result.keys()))
    ok("finalize.status", result["status"] == "complete" and result["result_status"] == "issues_found",
       (result.get("status"), result.get("result_status")))
    ok("finalize.validation", json.loads((out / "validation.json").read_text())["gate"] == "PASS")
    ev = json.loads((out / "evidence.json").read_text())
    ok("finalize.evidence", ev["n_evidence"] == 8 and ev["all_verified"] is True, ev["n_evidence"])
    ok("finalize.evidence_offsets", all(e["char_start"] is not None for e in ev["evidence"]))
    rev = json.loads((out / "revisions.json").read_text())
    ok("finalize.revisions", rev["n_revisions"] == 8
       and sum(1 for r in rev["revisions"] if r["requires_human_review"]) == 1, rev["n_revisions"])
    ok("finalize.needs_review_items", len(result["needs_review"]) == 1
       and result["needs_review"][0]["question"], result["needs_review"])
    fs = json.loads((out / "facet_status.json").read_text())
    ok("finalize.facet_status", fs["result_status"] == "issues_found" and fs["facets"]["data_integrity"]["status"] == "pass")
    rep = (out / "review_report.md").read_text(encoding="utf-8")
    ok("finalize.report_findings", "F001" in rep and "F008" in rep and "needs_review" in rep)
    ok("finalize.report_quotes", "25% compared with controls" in rep and "p = 0.04" in rep)
    ok("finalize.report_coverage", "data_integrity" in rep and "issues" in rep)
    ok("finalize.sources", len(result["sources"]) >= 2 and all(s["sha256"] for s in result["sources"]))
    ok("finalize.limitations", len(result["limitations"]) >= 4)

    # 5. determinism
    work2, out2 = root / "work2", root / "out2"
    shutil.copytree(work, work2); out2.mkdir()
    run("extract.py", "--input", inp, "--work", work2)
    run("checks.py", "--work", work2)
    run("validate.py", "--work", work2)
    run("finalize.py", "--input", inp, "--work", work2, "--output", out2)
    ok("determinism.manuscript", (work / "manuscript.json").read_bytes() == (work2 / "manuscript.json").read_bytes())
    ok("determinism.auto_checks", (work / "auto_checks.json").read_bytes() == (work2 / "auto_checks.json").read_bytes())
    ok("determinism.review", (work / "review.json").read_bytes() == (work2 / "review.json").read_bytes())

    # 6. negative cases
    def neg(name, mutate, script="validate.py", expect_err=None, out_dir=None):
        bad = json.loads(json.dumps(findings_doc))
        cov = make_coverage()
        if mutate == "quote":
            bad["findings"][0]["location"]["quote"] = "this sentence was never written in the manuscript"
        elif mutate == "block":
            bad["findings"][0]["location"]["block_id"] = "B9999"
        elif mutate == "facet":
            bad["findings"][0]["facet"] = "not_a_defined_facet"
        elif mutate == "no_revision":
            bad["findings"][0]["type"] = "fact_error"
            bad["findings"][0].pop("suggested_revision", None)
        elif mutate == "no_question":
            bad["findings"][7].pop("question", None)
        elif mutate == "no_coverage_facet":
            cov.pop("methodology", None)
        elif mutate == "unchecked":
            cov["data_integrity"]["checked"] = False
            bad["findings"] = [f for f in bad["findings"] if f["facet"] != "data_integrity"]
        (work / "findings.json").write_text(json.dumps(bad, ensure_ascii=False))
        (work / "coverage.json").write_text(json.dumps(cov, ensure_ascii=False))
        p = run("validate.py", "--work", work, expect=1 if mutate != "unchecked" else 0)
        rv = json.loads((work / "review.json").read_text())
        if mutate == "unchecked":
            ok(f"negative.{name}", rv["result_status"] == "partial"
               and rv["unchecked_facets"] == ["data_integrity"], (rv["result_status"], rv["unchecked_facets"]))
            return rv
        errs = [e["error"] for e in rv["validation"]["errors"]]
        ok(f"negative.{name}", expect_err in errs, errs[:4])
        return rv

    neg("forged_quote_rejected", "quote", expect_err="quote_not_in_block")
    neg("unknown_block_rejected", "block", expect_err="unknown_block_id")
    neg("unknown_facet_rejected", "facet", expect_err="unknown_facet")
    neg("missing_revision_rejected", "no_revision", expect_err="suggested_revision_missing")
    neg("needs_review_without_question_rejected", "no_question", expect_err="needs_review_question_missing")
    neg("missing_coverage_facet_rejected", "no_coverage_facet", expect_err="facet_missing_in_coverage")
    rv = neg("unchecked_facet_partial", "unchecked")
    # finalize on the partial work copy: status partial, gate PASS, unchecked listed
    out3 = root / "out_partial"
    p = run("finalize.py", "--input", inp, "--work", work, "--output", out3)
    r3 = json.loads((out3 / "result.json").read_text())
    ok("negative.partial_status", r3["result_status"] == "partial" and r3["unchecked_facets"] == ["data_integrity"],
       (r3["result_status"], r3["unchecked_facets"]))
    ok("negative.partial_gate_pass", json.loads((out3 / "validation.json").read_text())["gate"] == "PASS")
    ok("negative.partial_report_unchecked", "not_checked" in (out3 / "review_report.md").read_text()
       or "not checked" in (out3 / "review_report.md").read_text())

    # restore good findings/coverage, then finalize with a contract field we cannot produce -> FAIL
    (work / "findings.json").write_text(json.dumps(findings_doc, ensure_ascii=False))
    (work / "coverage.json").write_text(json.dumps(make_coverage(), ensure_ascii=False))
    run("validate.py", "--work", work)
    bad_inp = root / "bad_input"
    shutil.copytree(inp, bad_inp)
    bad_case = json.loads((bad_inp / "case.json").read_text())
    bad_case["output_contract"] = ["nonexistent_review_field_xyz"]
    (bad_inp / "case.json").write_text(json.dumps(bad_case))
    out_bad = root / "out_bad"; out_bad.mkdir()
    shutil.copyfile(out / "input_manifest.json", out_bad / "input_manifest.json")
    p = run("finalize.py", "--input", bad_inp, "--work", work, "--output", out_bad, expect=1)
    ok("negative.finalize_missing_field_fails",
       json.loads((out_bad / "validation.json").read_text())["gate"] == "FAIL")
    # contract with a "status" field: status carries the review status, run_status stays complete
    ok("finalize.status_semantics", result["result_status"] == "issues_found"
       and result["status"] == "complete" and result["run_status"] == "complete",
       (result.get("status"), result.get("run_status")))

    passed = sum(1 for c in checks if c["ok"])
    print(f"RESULT: {'PASS' if passed == len(checks) else 'FAIL'} ({passed}/{len(checks)} checks)")
    print(json.dumps({"work": str(root), "checks": len(checks), "passed": passed,
                      "failed": [c["name"] for c in checks if not c["ok"]]}, ensure_ascii=False))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
