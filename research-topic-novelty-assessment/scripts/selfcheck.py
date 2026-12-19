#!/usr/bin/env python3
"""End-to-end self-check on the shipped synthetic topic-assessment case."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
sys.path.insert(0, str(HERE))
from assesslib import read_json, write_json  # noqa: E402

PY = sys.executable
CHECKS = []


def check(name, cond, extra=""):
    CHECKS.append((name, bool(cond), extra))
    if not cond:
        print(f"FAIL: {name} {extra}")


def run(cmd, cwd, expect=0):
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    p = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, env=env)
    if expect is not None:
        check(f"{Path(cmd[1]).name} rc=={expect}", p.returncode == expect,
              f"rc={p.returncode} out={p.stdout[-400:]} err={p.stderr[-300:]}")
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
    work = Path(a.work).resolve() if a.work else Path("/tmp/topic-selfcheck")
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    inp = work / "input"
    shutil.copytree(SKILL / "examples" / "synthetic_case", inp)
    out = work / "out"
    W, I = str(work), str(inp)
    S = HERE

    run([PY, str(S / "probe_env.py"), "--work", W, "--input", I], work)
    check("env snapshot", (work / "env_snapshot.json").exists())
    run([PY, str(S / "discover_input.py"), "--work", W, "--input", I], work)
    man = read_json(work / "input_manifest.json", {})
    check("case id", man.get("case_id") == "SYN-TOPIC-01")
    check("6 records discovered", man.get("records_count") == 6, str(man.get("records_count")))
    check("contract fields", set(man.get("output_contract_fields", [])) >=
          {"novelty_assessment", "question_definition", "screening", "comparison_matrix",
           "novelty_claims", "feasibility", "conflicts", "evidence_matrix", "result"})
    p = run([PY, str(S / "extract_sources.py"), "--work", W, "--input", I], work)
    recs_doc = read_json(work / "records.json", {})
    check("6 normalized records", len(recs_doc.get("records", [])) == 6)
    check("protocol extracted", bool(recs_doc.get("protocol")))
    check("3 constraints extracted", len(recs_doc.get("constraints", [])) == 3)
    check("conflicts hint extracted", bool(recs_doc.get("conflicts_hint")))
    mats = read_json(work / "materials.json", {})
    blocks = mats.get("blocks", [])
    b2 = find_block(blocks, "sources/R2_reranker.md", "cross-encoder")
    b3 = find_block(blocks, "sources/R3_hybrid.md", "no recall gain")
    check("R2 source block", b2 is not None)
    check("R3 source block", b3 is not None)

    cpath = lambda i, k: f"case.json#records[{i}].{k}"
    decisions = [
        {"record_id": "R1", "decision": "include",
         "reasons": ["BM25 baseline for title/abstract screening with recall@20 and WSS@95 evaluation"],
         "locator": cpath(0, "conclusion")},
        {"record_id": "R2", "decision": "include",
         "reasons": ["cross-encoder reranking on title/abstract screening with F1 and recall evaluation"],
         "locator": cpath(1, "conclusion")},
        {"record_id": "R3", "decision": "include",
         "reasons": ["hybrid BM25+dense retrieval on title/abstract screening with recall/nDCG evaluation"],
         "locator": cpath(2, "conclusion")},
        {"record_id": "R4", "decision": "include",
         "reasons": ["labeled screening dataset release; included for the data-novelty claim, no method evaluation"],
         "locator": cpath(3, "conclusion")},
        {"record_id": "R5", "decision": "maybe",
         "reasons": ["screening-adjacent but outcome is workload (labels to 95% recall), not fixed-pipeline accuracy; kept as adjacent"],
         "locator": cpath(4, "conclusion")},
        {"record_id": "R6", "decision": "exclude",
         "reasons": ["full-text question answering, not title/abstract screening (exclusion rule: different task)"],
         "locator": cpath(5, "conclusion")},
    ]
    matrix = [
        {"record_id": "R1", "task": "title/abstract screening prioritization", "method": "BM25",
         "data": "3,000 English abstracts", "evaluation": "recall@20, WSS@95",
         "conclusion": "BM25 strong baseline, recall@20 0.62", "comparability": "comparable",
         "why_not": "", "locator": cpath(0, "conclusion")},
        {"record_id": "R2", "task": "title/abstract screening prioritization",
         "method": "BM25 first stage + cross-encoder reranker", "data": "5,000 English abstracts",
         "evaluation": "F1, recall@20", "conclusion": "reranking +12 F1 over BM25",
         "comparability": "comparable", "why_not": "", "locator": f"sources/R2_reranker.md#{b2['id']}"},
        {"record_id": "R3", "task": "title/abstract screening prioritization",
         "method": "hybrid BM25+dense retrieval", "data": "2,500 biomedical abstracts",
         "evaluation": "recall@20, nDCG@10", "conclusion": "no recall gain over dense alone; reranking not tested",
         "comparability": "partially_comparable",
         "why_not": "hybrid first stage without reranking; different corpus and metric set",
         "locator": f"sources/R3_hybrid.md#{b3['id']}"},
        {"record_id": "R4", "task": "labeled dataset release for screening", "method": "manual dual annotation",
         "data": "1,200 English abstracts", "evaluation": "inter-annotator agreement 0.82",
         "conclusion": "small English-only labeled screening dataset", "comparability": "partially_comparable",
         "why_not": "data contribution only; no method accuracy comparison",
         "locator": cpath(3, "conclusion")},
        {"record_id": "R5", "task": "reducing screening workload under annotation budget",
         "method": "active learning", "data": "4,000 abstracts across two reviews",
         "evaluation": "labels to 95% recall", "conclusion": "30% fewer labels; fixed-pipeline accuracy not evaluated",
         "comparability": "not_comparable",
         "why_not": "outcome is annotation cost, not screening accuracy of a fixed retrieval pipeline",
         "locator": cpath(4, "conclusion")},
    ]
    assessment = {
        "case_id": "SYN-TOPIC-01",
        "research_question": {
            "original": "Does a hybrid sparse+dense retrieval pipeline with a cross-encoder reranker improve small-corpus title/abstract screening accuracy over BM25 in materials science?",
            "source_locator": "case.json#research_question.original",
        },
        "question_decomposition": {
            "object": "title/abstract screening of small materials-science corpora (<= 5,000 abstracts)",
            "variables": ["retrieval pipeline: BM25 vs hybrid BM25+dense with cross-encoder reranking",
                          "evaluation metric: recall@20 and F1"],
            "comparator": "BM25 baseline (R1) under the same corpus and metric",
            "expected_outcome": "hybrid+reranker increases recall@20/F1 over BM25 by a pre-specified margin",
            "falsification_condition": "if hybrid+reranker does not exceed BM25 by the pre-specified margin on held-out labels, the claim is false",
            "scope": "materials-science title/abstract screening, English, provided records only; not full-text QA or annotation-cost outcomes",
            "testable_statement": "On the provided 1,200-abstract materials-science corpus with fixed splits, hybrid BM25+dense + cross-encoder reranking achieves higher recall@20 and F1 than BM25 alone by at least the pre-specified margin.",
        },
        "screening": {
            "protocol_source": "case.json#screening_protocol",
            "criteria": {
                "include": ["evaluated retrieval/screening component on title/abstract screening",
                            "reports method, data and an evaluation metric"],
                "exclude": ["no screening evaluation", "non-research opinion", "different task (e.g. QA over full texts without screening)"],
            },
            "decisions": decisions,
        },
        "comparison_matrix": matrix,
        "nearest_works": [
            {"record_id": "R2", "relation": "closest",
             "overlap": ["title/abstract screening", "BM25 first stage", "reranking evaluated"],
             "difference": ["no dense retrieval stage", "different corpus; does not release labels"],
             "locator": f"sources/R2_reranker.md#{b2['id']}"},
            {"record_id": "R3", "relation": "closest",
             "overlap": ["title/abstract screening", "hybrid BM25+dense retrieval"],
             "difference": ["reranker not evaluated", "biomedical corpus", "no labeled dataset release"],
             "locator": f"sources/R3_hybrid.md#{b3['id']}"},
            {"record_id": "R1", "relation": "adjacent",
             "overlap": ["BM25 baseline", "screening metrics"],
             "difference": ["no reranking or hybrid retrieval", "not materials science"],
             "locator": cpath(0, "conclusion")},
            {"record_id": "R4", "relation": "adjacent",
             "overlap": ["labeled screening data"],
             "difference": ["data-only contribution", "no retrieval or reranking evaluation"],
             "locator": cpath(3, "conclusion")},
        ],
        "novelty_claims": [
            {"claim_id": "C1",
             "statement": "A hybrid BM25+dense pipeline with cross-encoder reranking improves small-corpus screening accuracy over BM25.",
             "type": "method", "status": "partially_covered", "covered_by": ["R2", "R3"],
             "rationale": "Both components are individually covered in screening (R2 reranking; R3 hybrid first stage), but no provided record evaluates their combination on a small materials-science corpus.",
             "locator": f"sources/R2_reranker.md#{b2['id']}"},
            {"claim_id": "C2",
             "statement": "A labeled screening dataset of about 1,200 abstracts is released.",
             "type": "data", "status": "covered", "covered_by": ["R4"],
             "rationale": "R4 already releases a 1,200-abstract labeled screening dataset (English-only).",
             "locator": cpath(3, "conclusion")},
            {"claim_id": "C3",
             "statement": "No provided record evaluates hybrid screening deployment in materials science (within the provided records).",
             "type": "application_transfer", "status": "not_covered_in_scope", "covered_by": [],
             "rationale": "Within the provided records, R1-R4 are not materials-science deployments; this is a gap in the provided evidence, not a global novelty claim.",
             "locator": cpath(5, "conclusion")},
        ],
        "feasibility": {
            "verdict": "conditionally_feasible",
            "prerequisites": [
                {"name": "labeled screening corpus", "category": "data", "status": "supported",
                 "evidence_ref": cpath(3, "data"),
                 "note": "1,200 labeled English abstracts available (R4/constraint); materials-science labels must be checked"},
                {"name": "single GPU for 2 weeks", "category": "compute", "status": "assumed",
                 "evidence_ref": None,
                 "note": "no GPU reservation yet; schedule must be confirmed before comparing rerankers"},
                {"name": "one research assistant for 3 months", "category": "personnel", "status": "supported",
                 "evidence_ref": "case.json#constraints[2].status",
                 "note": "RA time confirmed for annotation support"},
                {"name": "annotation time for 200 calibration abstracts", "category": "time", "status": "assumed",
                 "evidence_ref": None, "note": "estimated at 2 weeks; to be confirmed with the RA"},
                {"name": "BM25 baseline implementation", "category": "experiment", "status": "supported",
                 "evidence_ref": cpath(0, "method"),
                 "note": "BM25 baseline evaluated in R1; can be re-run locally"},
            ],
            "conditions": [
                "Confirm the single-GPU reservation before starting reranker experiments (assumed compute).",
                "Confirm RA availability and the two-week annotation estimate for 200 calibration abstracts (assumed time).",
                "Pre-register the inclusion/exclusion protocol and the primary metric (recall@20 or F1) before running.",
            ],
            "blockers": [],
        },
        "conflicts": [
            {"id": "CF1", "claim_or_record_ids": ["R2", "R3"],
             "conflict": "R2 reports cross-encoder reranking +12 F1 over BM25; R3 reports hybrid BM25+dense gives no recall gain over dense alone and did not evaluate reranking.",
             "resolution": "kept_as_conflict",
             "rationale": "Different pipelines, corpora and metrics (F1 vs recall@20); cannot be combined into a single conclusion; keep both and test the exact combination.",
             "locators": [cpath(1, "conclusion"), cpath(2, "conclusion")]},
        ],
        "gaps": [
            {"gap": "No provided record evaluates the exact hybrid BM25+dense + cross-encoder reranker combination on a small materials-science screening corpus, nor reports the interaction between the two stages.",
             "evidence": [cpath(1, "conclusion"), cpath(2, "conclusion"), f"sources/R2_reranker.md#{b2['id']}"],
             "note": "Gap is relative to the provided records; a global literature search is still required."},
            {"gap": "No provided record reports sensitivity of screening accuracy to corpus size (<=1,200 vs 5,000 abstracts).",
             "evidence": [cpath(0, "conclusion"), cpath(1, "conclusion")],
             "note": "R1 uses 3,000, R2 uses 5,000, R4 releases 1,200; no head-to-head size study."},
        ],
        "coverage": {
            "question_definition": {"status": "covered", "evidence": ["case.json#research_question.original"]},
            "search_coverage": {"status": "covered", "evidence": ["case.json#screening_protocol.include[0]", cpath(0, "title")]},
            "evidence_backlink": {"status": "covered", "evidence": [f"sources/R2_reranker.md#{b2['id']}", f"sources/R3_hybrid.md#{b3['id']}"]},
            "conflict_evidence": {"status": "covered", "evidence": ["case.json#conflicts[0].issue"]},
            "synthesis": {"status": "covered", "evidence": [cpath(2, "conclusion"), cpath(1, "conclusion")]},
            "research_gap": {"status": "covered", "evidence": [cpath(2, "conclusion"), cpath(3, "conclusion")]},
        },
        "uncertainties": [
            "The effect of the exact hybrid+reranker combination is not measured in the provided records; R2 and R3 test different components.",
            "Global literature coverage is not established; only the provided records were screened.",
            "Materials-science labels in a 1,200-abstract corpus are not confirmed in the constraints; the dataset constraint may refer to a general corpus.",
        ],
        "limitations": [
            "Synthetic self-check case (6 records); organizer cases contain real source records and are not represented here.",
            "No live database search was performed; screening decisions rely on the provided protocol and records.",
            "No experiments were run; feasibility is a judgement from stated constraints, not a completed pilot.",
        ],
        "status": "ok",
    }
    write_json(work / "assessment.json", assessment)

    p = run([PY, str(S / "validate_assessment.py"), "--work", W, "--input", I], work, expect=0)
    check("validate PASS", "RESULT: PASS" in p.stdout, p.stdout[-600:])
    p = run([PY, str(S / "assemble_outputs.py"), "--work", W, "--input", I, "--output", str(out)], work)
    res = read_json(out / "result.json", {})
    check("status ok", res.get("status") == "ok", str(res.get("status")))
    check("feasibility conditional", res.get("summary", {}).get("feasibility_verdict") == "conditionally_feasible")
    check("novelty counts", res.get("summary", {}).get("novelty") ==
          {"covered": 1, "partially_covered": 1, "not_covered_in_scope": 1, "unclear": 0},
          str(res.get("summary", {}).get("novelty")))
    check("screening counts", res.get("summary", {}).get("screening") ==
          {"include": 4, "exclude": 1, "maybe": 1, "unclear": 0},
          str(res.get("summary", {}).get("screening")))
    check("contract fields mapped", all(res.get("contract_fields", {}).get(k) for k in
          ["novelty_assessment", "question_definition", "screening", "comparison_matrix",
           "novelty_claims", "feasibility", "conflicts", "evidence_matrix", "result"]),
          str(res.get("contract_fields")))
    check("report sections", all(s in (out / "novelty_assessment_report.md").read_text() for s in
          ["研究问题定义", "已有工作比较矩阵", "创新点识别", "可行性判断", "冲突证据", "研究空白与六类覆盖"]))
    check("evidence matrix covers all records",
          read_json(out / "evidence_matrix.json", {}).get("all_record_ids_covered") is True)
    # determinism of assessment content across runs
    out2 = work / "out2"
    run([PY, str(S / "assemble_outputs.py"), "--work", W, "--input", I, "--output", str(out2)], work)
    check("coverage determinism",
          read_json(out / "coverage.json", {}).get("coverage") == read_json(out2 / "coverage.json", {}).get("coverage"))
    check("novelty determinism",
          read_json(out / "novelty_claims.json", {}).get("claims") == read_json(out2 / "novelty_claims.json", {}).get("claims"))

    def neg(tag, mutate, needle):
        nw = work / f"neg_{tag}"
        if nw.exists():
            shutil.rmtree(nw)
        shutil.copytree(work, nw, ignore=shutil.ignore_patterns("neg_*", "out", "out2", "input"))
        mutate(nw)
        p = run([PY, str(S / "validate_assessment.py"), "--work", str(nw), "--input", I], work, expect=1)
        check(f"negative[{tag}] rejected with '{needle}'", needle in p.stdout, p.stdout[-400:])

    def mut_assess(fn):
        def _m(nw):
            a = read_json(nw / "assessment.json", {})
            fn(a)
            write_json(nw / "assessment.json", a)
        return _m

    neg("missing_decision", mut_assess(lambda a: a["screening"]["decisions"].pop(2)),
        "records without a decision")
    neg("absolute_novelty",
        mut_assess(lambda a: a["novelty_claims"][0].update({"statement": "We are the first to propose hybrid screening."})),
        "absolute novelty wording")
    neg("supported_without_evidence",
        mut_assess(lambda a: a["feasibility"]["prerequisites"][0].update({"evidence_ref": None})),
        "supported requires evidence_ref")
    neg("feasible_with_assumed",
        mut_assess(lambda a: a["feasibility"].update({"verdict": "feasible"})),
        "contradicts assumed/missing/blocked")
    neg("missing_coverage", mut_assess(lambda a: a["coverage"].pop("research_gap")),
        "coverage.research_gap missing")
    neg("bad_locator",
        mut_assess(lambda a: a["comparison_matrix"][0].update({"locator": "nope.md#b9999"})),
        "does not resolve")
    def m_scope(a):
        a["novelty_claims"][2]["statement"] = "Hybrid screening in materials science is unexplored."
        a["novelty_claims"][2]["rationale"] = "No record covers it."
    neg("unscoped_gap", mut_assess(m_scope), "must state the scope")
    neg("missing_conflicts", mut_assess(lambda a: a.update({"conflicts": []})),
        "competing/opposing evidence")
    neg("empty_reason",
        mut_assess(lambda a: a["screening"]["decisions"][0].update({"reasons": []})),
        "reasons empty")

    def m_constraint(nw):
        r = read_json(nw / "records.json", {})
        r["constraints"].append({"name": "ethical review for human annotation", "category": "other"})
        write_json(nw / "records.json", r)
    neg("unaddressed_constraint", m_constraint, "case constraint")

    n_ok = sum(1 for _, ok, _ in CHECKS if ok)
    for name, ok, extra in CHECKS:
        if ok:
            print(f"ok   {name}")
    print(f"RESULT: {'PASS' if n_ok == len(CHECKS) else 'FAIL'} ({n_ok}/{len(CHECKS)} checks)")
    return 0 if n_ok == len(CHECKS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
