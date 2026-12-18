#!/usr/bin/env python3
"""Synthetic end-to-end self-check (does NOT use any hidden/fixed case).

Builds a made-up source paper + an acceptable adaptation draft in work/_selfcheck,
runs read_case -> extract_source -> plan_retention -> verify_fidelity -> assemble,
asserts the deliverables and contract fields, checks determinism, then mutates the
draft to confirm that every guardrail fires.

Usage:
  python3 selfcheck.py --work /tmp/writing_check
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

SOURCE = """# Effects of a 12-week walking program on blood pressure in older adults: a single-centre prospective study

## Abstract
Hypertension is common in older adults, and regular walking is widely recommended. We examined whether a supervised 12-week walking program was associated with lower systolic blood pressure in adults aged 50-75 years.

## Introduction
Systolic blood pressure (SBP) rises with age and is a major risk factor for cardiovascular disease [1]. Physical activity may lower blood pressure, but evidence from community programmes is limited. Body mass index (BMI) and baseline SBP are often used to describe the study population.

## Methods
We recruited 240 adults aged 50-75 years from a single-centre outpatient clinic between March 2021 and June 2022. Participants were randomized to a supervised 12-week walking program (n = 120) or usual care (n = 120); the study was prospective. Weight and height were measured at baseline to calculate BMI. SBP was measured three times at each visit and the mean was recorded.

## Results
At 12 weeks, the walking group showed a mean reduction in SBP of 7.5 mmHg (95% confidence interval (CI) 4.2-10.8; p = 0.002) compared with usual care (Figure 2). BMI changed by -0.4 kg/m2 in the walking group and by 0.1 kg/m2 in the usual care group. The difference between groups remained similar after adjustment for baseline SBP (Table 1). 18 participants (7.5%) did not complete the 12-week assessment.

## Discussion
These findings suggest that a supervised walking program may be associated with a modest reduction in SBP in this population. The study was observational in design, and the observed association may be explained by differences in unmeasured health behaviours.

## Limitations
This was a single-centre study with a 12-week follow-up, and loss to follow-up was 18 participants (7.5%) [2]. The sample included only adults aged 50-75 years, so the findings may not generalize to younger people.

## Conclusion
A 12-week supervised walking program may be associated with a small reduction in systolic blood pressure among older adults, but larger and longer studies are needed before clinical recommendations can change.

## Acknowledgements
We thank the clinic staff. This work was supported by a local grant.

## References
1. Smith A. et al. Blood pressure in older adults. 2020.
2. Lee B. et al. Physical activity and ageing. 2021.
"""

DRAFT = """# Walking for 12 weeks may modestly lower blood pressure in older adults

## Summary
A single-centre, prospective study of 240 adults aged 50-75 years suggests that a supervised walking program may be linked to lower systolic blood pressure (SBP). The study was observational, so the finding does not prove that walking itself caused the change.

## What the study did
Researchers recruited 240 adults aged 50-75 years from a single-centre outpatient clinic between March 2021 and June 2022. Participants were randomized to a 12-week supervised walking program (n = 120) or usual care (n = 120). The study was prospective. Body mass index (BMI) was calculated at baseline using weight and height. SBP was measured three times at each visit.

## What they found
At 12 weeks, the walking group had a mean reduction in SBP of 7.5 mmHg, compared with usual care. The 95% confidence interval (CI) was 4.2-10.8, and p = 0.002. BMI changed by -0.4 kg/m2 in the walking group and by 0.1 kg/m2 in the usual care group. The difference between groups was similar after adjustment for baseline SBP (Table 1), and Figure 2 shows the comparison. 18 participants (7.5%) did not complete the 12-week assessment.

## What it means
The findings suggest that a supervised walking program may be associated with a modest reduction in SBP in this population. The study was observational in design, and the observed association may be explained by differences in unmeasured health behaviours. The sample included only adults aged 50-75 years, so the findings may not generalize to younger people. The 12-week supervised walking program may be associated with a small reduction in systolic blood pressure among older adults, but larger and longer studies are needed before clinical recommendations can change.

## Limitations
This was a single-centre study with a 12-week follow-up, and 18 participants (7.5%) were lost to follow-up [2].
"""

CASE = {
    "case_id": "SYNTH-WRITING-001",
    "task_instruction": "Adapt the source study into a short public-facing news summary for a general audience. "
                        "At most 430 words. Include a Summary section. Preserve all key numbers, conditions, "
                        "citations and limitations.",
    "output_contract": {
        "case_id": "原样保留",
        "deliverable": "面向公众的可编辑科普稿",
        "preserved_facts": "必须保留的数字、限定与引用",
        "evidence_map": "关键论断到来源的定位",
        "change_log": "修改动作、原因与待确认项",
    },
    "source": {"title": "Synthetic walking study", "doi": None},
    "audience": "general public (lay readers)",
    "genre": "public-facing news summary",
    "constraints": {"max_words": 430, "min_words": 200, "required_sections": ["Summary"]},
}

TASK_MD = "Adapt the source paper for a general audience in at most 430 words. Keep a Summary section.\n"


def run(cmd, cwd=None):
    r = subprocess.run([sys.executable] + [str(c) for c in cmd], capture_output=True, text=True, cwd=cwd)
    return r.returncode, r.stdout, r.stderr


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="work")
    args = ap.parse_args()
    root = Path(args.work).resolve() / "_selfcheck"
    if root.exists():
        shutil.rmtree(root)
    inp = root / "input"
    work = root / "work"
    work2 = root / "work2"
    out = root / "output"
    out2 = root / "output2"
    for d in (inp, work, work2, out, out2):
        d.mkdir(parents=True, exist_ok=True)
    (inp / "case.json").write_text(json.dumps(CASE, ensure_ascii=False, indent=2), encoding="utf-8")
    (inp / "task.md").write_text(TASK_MD, encoding="utf-8")
    (inp / "source.md").write_text(SOURCE, encoding="utf-8")

    checks = []

    def check(name, cond, detail=""):
        checks.append((name, bool(cond), detail))
        print(("  PASS " if cond else "  FAIL ") + name + (f" — {detail}" if detail and not cond else ""))

    def pipeline(wdir, odir):
        rc, so, se = run([HERE / "read_case.py", "--input", inp, "--work", wdir])
        if rc != 0:
            print(so, se)
            return False
        rc, so, se = run([HERE / "extract_source.py", "--brief", wdir / "case_brief.json", "--input", inp,
                          "--out", wdir / "source_model.json"])
        if rc != 0:
            print(so, se)
            return False
        rc, so, se = run([HERE / "plan_retention.py", "--source", wdir / "source_model.json",
                          "--brief", wdir / "case_brief.json", "--overrides", wdir / "retention_overrides.json",
                          "--out", wdir / "retention_plan.json"])
        if rc != 0:
            print(so, se)
            return False
        (wdir / "draft.md").write_text(DRAFT, encoding="utf-8")
        rc, so, se = run([HERE / "verify_fidelity.py", "--draft", wdir / "draft.md",
                          "--brief", wdir / "case_brief.json", "--source", wdir / "source_model.json",
                          "--retention", wdir / "retention_plan.json", "--work", wdir,
                          "--out", wdir / "fidelity_report.json", "--md", wdir / "fidelity_report.md"])
        if rc != 0:
            print(so, se)
            return False
        rc, so, se = run([HERE / "assemble.py", "--input", inp, "--work", wdir, "--output", odir])
        if rc != 0:
            print(so, se)
            return False
        return True

    print("== pipeline (synthetic case)")
    ok = pipeline(work, out)
    check("pipeline exits 0 at every step", ok)
    if not ok:
        print(f"RESULT: FAIL ({sum(1 for _, c, _ in checks if not c)}/{len(checks)} checks)")
        return 1

    brief = json.loads((work / "case_brief.json").read_text(encoding="utf-8"))
    model = json.loads((work / "source_model.json").read_text(encoding="utf-8"))
    plan = json.loads((work / "retention_plan.json").read_text(encoding="utf-8"))
    report = json.loads((work / "fidelity_report.json").read_text(encoding="utf-8"))
    result = json.loads((out / "result.json").read_text(encoding="utf-8"))
    check("case_id preserved", brief["case_id"] == "SYNTH-WRITING-001" and result["case_id"] == "SYNTH-WRITING-001")
    check("output_contract keys discovered", set(CASE["output_contract"]).issubset(set(brief["contract_keys"])))
    check("constraints parsed", brief["constraints"]["max_words"] == 430 and
          brief["constraints"]["required_sections"] == ["Summary"], json.dumps(brief["constraints"]))
    check("source model has blocks/atoms", model["stats"]["blocks"] >= 10 and model["stats"]["numbers"] >= 20
          and model["stats"]["citations"] >= 1 and model["stats"]["figure_refs"] >= 2,
          json.dumps(model["stats"]))
    check("retention keeps results/limits and drops boilerplate",
          plan["summary"]["keep"] >= 8 and plan["summary"]["drop"] >= 2, json.dumps(plan["summary"]))
    check("must-keep has numbers/citations/figures/conditions",
          len(plan["must_keep"]["numbers"]) >= 8 and len(plan["must_keep"]["citations"]) >= 1
          and len(plan["must_keep"]["figure_refs"]) >= 2 and len(plan["must_keep"]["conditions"]) >= 1,
          json.dumps(plan["summary"]))
    check("fidelity report has zero errors", report["summary"]["errors"] == 0,
          json.dumps([i for i in report["issues"] if i["severity"] == "error"][:5]))
    check("result.json has every contract field + case_id",
          all(k in result for k in CASE["output_contract"]) and result.get("status") == "ok",
          json.dumps({k: result.get(k) for k in CASE["output_contract"]}))
    dfiles = [result.get(k) for k in ("deliverable", "preserved_facts", "evidence_map", "change_log")]
    check("contract fields point at non-empty artifacts",
          all(isinstance(f, str) and (out / f).exists() and (out / f).stat().st_size > 0 for f in dfiles), str(dfiles))
    pf = json.loads((out / "preserved_facts.json").read_text(encoding="utf-8"))
    check("all must-keep atoms preserved", pf["summary"]["total"] >= 10 and pf["summary"]["missing"] == 0,
          json.dumps(pf["summary"]))
    em = json.loads((out / "evidence_map.json").read_text(encoding="utf-8"))
    matched = sum(1 for it in em["items"] if it["status"] in ("matched", "weak_match"))
    check("evidence map links draft sentences to source locators",
          len(em["items"]) >= 10 and matched >= len(em["items"]) * 0.6, f"{matched}/{len(em['items'])}")
    check("must-keep claims located in evidence map",
          sum(1 for c in em["must_keep_claims"] if c["status"] == "covered") >= len(em["must_keep_claims"]) * 0.6,
          f"{sum(1 for c in em['must_keep_claims'] if c['status']=='covered')}/{len(em['must_keep_claims'])}")
    cl = json.loads((out / "change_log.json").read_text(encoding="utf-8"))
    decs = {r["decision"] for r in cl["source_edits"]}
    check("change log has keep/compress/drop decisions with reasons",
          {"keep", "compress", "drop"}.issubset(decs) and all(r["reason"] for r in cl["source_edits"]), str(decs))
    check("human confirmations / limitations recorded",
          isinstance(cl["human_confirmations"], list) and len(cl["limitations"]) >= 2 and (out / "limitations.md").exists())
    check("contract field summary artifacts exist",
          all((out / "contract_fields" / (re.sub(r"[^A-Za-z0-9_.\-]+", "_", k).strip("_") + ".json")).exists()
              for k in CASE["output_contract"]))
    check("deliverable is editable markdown and word limit respected",
          (out / "deliverable.md").read_text(encoding="utf-8").lstrip().startswith("#") and
          report["metrics"]["words"] <= 430, str(report["metrics"].get("words")))

    # determinism: byte-identical outputs on a second run
    ok2 = pipeline(work2, out2)
    check("second run completes", ok2)
    if ok2:
        same = True
        for name in ("deliverable.md", "preserved_facts.json", "evidence_map.json", "change_log.json",
                     "change_log.md", "audience_brief.md", "limitations.md", "terminology.json", "result.json"):
            if (out / name).read_bytes() != (out2 / name).read_bytes():
                same = False
                print(f"    differs: {name}")
        check("outputs are deterministic (byte-identical across runs)", same)

    # negative tests: every guardrail must fire
    print("== negative tests")
    base = DRAFT

    def negative(name, draft_text, expected_code):
        wp = work / "neg"
        wp.mkdir(exist_ok=True)
        (wp / "draft.md").write_text(draft_text, encoding="utf-8")
        rc, so, se = run([HERE / "verify_fidelity.py", "--draft", wp / "draft.md",
                          "--brief", work / "case_brief.json", "--source", work / "source_model.json",
                          "--retention", work / "retention_plan.json", "--work", work,
                          "--out", wp / "report.json", "--md", wp / "report.md"])
        rep = json.loads((wp / "report.json").read_text(encoding="utf-8"))
        codes = {i["code"] for i in rep["issues"] if i["severity"] == "error"}
        check(f"{name} -> {expected_code}", rc == 1 and expected_code in codes, f"rc={rc} codes={sorted(codes)}")

    negative("dropped key number", base.replace("7.5 mmHg", "a modest amount").replace("7.5%", "a minority"),
             "number_missing")
    negative("unsupported causal claim", base + "\nThis proves that walking cures high blood pressure.\n",
             "causal_overclaim")
    negative("fabricated statistic", base + "\nThe risk fell by 40%.\n", "number_unsupported")
    negative("dropped citation", base.replace(" [2]", ""), "citation_missing")
    negative("dropped figure reference", base.replace("Table 1", "the table"), "figure_ref_missing")
    negative("dropped scope condition", base.replace("single-centre", "hospital"), "condition_missing")
    negative("hedging removed", re.sub(r"\bmay\b", "will", base).replace("suggest", "show")
             .replace("suggests", "shows").replace("showed", "showed")
             .replace("associated with", "the cause of").replace("linked to", "the cause of"), "hedge_lost")
    negative("abbreviation not expanded", base.replace("Body mass index (BMI)", "BMI"), "abbrev_not_expanded")
    negative("unexplained jargon", base + "\nThe hazard ratio was 0.72.\n", "jargon_unexplained")
    negative("over word limit", base + "\n" + "This summary repeats background information without adding new facts. " * 30,
             "length_exceeded")
    negative("must-keep claim omitted",
             base.replace("The study was observational in design, and the observed association may be explained by "
                          "differences in unmeasured health behaviours. ", ""), "must_keep_claim_missing")
    negative("required section missing", base.replace("## Summary", "## Overview"), "section_missing")

    npass = sum(1 for _, c, _ in checks if c)
    nfail = len(checks) - npass
    print(f"\nRESULT: {'PASS' if nfail == 0 else 'FAIL'} ({npass}/{len(checks)} checks)")
    return 0 if nfail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
