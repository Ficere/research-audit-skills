#!/usr/bin/env python3
"""selfcheck.py -- end-to-end synthetic self-check for the systematic review skill.

Builds a small synthetic SLR case (explicitly EXAMPLE data), runs
discover -> extract -> make_analysis -> build_slr -> assemble, then negative
tests to prove the gates fire. No hidden cases, no network, stdlib only.

Usage:
    python3 selfcheck.py --work /tmp/slr_selfcheck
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
sys.path.insert(0, str(HERE))
import litlib as L  # noqa: E402


def run(script, args, expect_ok=True):
    cmd = [sys.executable, str(HERE / script)] + args
    r = subprocess.run(cmd, capture_output=True, text=True)
    if expect_ok and r.returncode != 0:
        print("FAILED:", " ".join(cmd))
        print("STDOUT:", r.stdout[-3000:])
        print("STDERR:", r.stderr[-3000:])
        raise SystemExit(1)
    if not expect_ok and r.returncode == 0:
        print("EXPECTED FAILURE BUT SUCCEEDED:", " ".join(cmd))
        raise SystemExit(1)
    return r


Q = "In adults with acute ischaemic stroke, does remote ischaemic conditioning reduce 90-day disability compared with sham or standard care?"


def make_case(root: Path):
    inp = root / "input"
    (inp / "sources").mkdir(parents=True, exist_ok=True)
    recs = [
        {
            "record_id": "rct-1", "title": "Remote ischaemic conditioning after acute ischaemic stroke: a randomised sham-controlled trial",
            "abstract": "We randomly assigned 540 adults with acute ischaemic stroke to remote ischaemic conditioning or sham. At 90 days, the modified Rankin Scale score was lower with remote ischaemic conditioning (common odds ratio 1.42, 95% CI 1.05 to 1.92). The trial was single-centre and allocation concealment was adequate.",
            "authors": ["Ada Lovelace", "Alan Turing"], "year": 2020, "venue": "Stroke Trials", "type": "journal-article",
            "doi": "10.1000/slr.example.001", "fulltext_path": "sources/rct-1.txt",
        },
        {
            "record_id": "preprint-1", "title": "Remote ischaemic conditioning after acute ischaemic stroke: a randomised sham-controlled trial",
            "abstract": "Preprint. We randomly assigned 540 adults with acute ischaemic stroke to remote ischaemic conditioning or sham. At 90 days, the modified Rankin Scale score was lower (common odds ratio 1.42, 95% CI 1.05 to 1.92).",
            "authors": ["Ada Lovelace", "Alan Turing"], "year": 2019, "venue": "medRxiv", "type": "preprint",
            "doi": "10.1000/slr.example.001",
        },
        {
            "record_id": "rct-2", "title": "Remote ischaemic conditioning in acute ischaemic stroke: a multicentre randomised trial",
            "abstract": "In this multicentre randomised trial, 1200 adults with acute ischaemic stroke received remote ischaemic conditioning or standard care. At 90 days there was no significant difference in the modified Rankin Scale (common odds ratio 0.94, 95% CI 0.72 to 1.23).",
            "authors": ["Grace Hopper"], "year": 2023, "venue": "Neurology Evidence", "type": "journal-article",
            "doi": "10.1000/slr.example.002",
        },
        {
            "record_id": "review-1", "title": "Remote ischaemic conditioning for stroke: a narrative review",
            "abstract": "This narrative review summarises preclinical and clinical studies of remote ischaemic conditioning in stroke and discusses possible mechanisms.",
            "authors": ["Katherine Johnson"], "year": 2021, "venue": "Review Journal", "type": "review",
            "doi": "10.1000/slr.example.003",
        },
        {
            "record_id": "animal-1", "title": "Remote ischaemic conditioning reduces infarct volume in a rat model of stroke",
            "abstract": "In male Sprague-Dawley rats subjected to middle cerebral artery occlusion, remote ischaemic conditioning reduced infarct volume by 31% compared with sham. No human participants were studied.",
            "authors": ["Barbara Liskov"], "year": 2018, "venue": "Animal Stroke Models", "type": "journal-article",
            "doi": "10.1000/slr.example.004",
        },
        {
            "record_id": "case-1", "title": "Remote ischaemic conditioning for acute ischaemic stroke: a single-centre case series",
            "abstract": "We report five adults with acute ischaemic stroke who received remote ischaemic conditioning. The intervention was feasible and no serious adverse events occurred; no control group was included and disability was not compared.",
            "authors": ["Margaret Hamilton"], "year": 2017, "venue": "Case Reports", "type": "journal-article",
            "doi": "10.1000/slr.example.005",
        },
        {
            "record_id": "noabs-1", "title": "Remote ischaemic conditioning in acute ischaemic stroke: protocol for a pilot randomised study",
            "abstract": "", "authors": ["Linus Torvalds"], "year": 2022, "venue": "Trials", "type": "journal-article",
            "doi": "10.1000/slr.example.006",
        },
    ]
    case = {
        "case_id": "SYN-SLR-01",
        "research_question": Q,
        "searches": [
            {"search_id": "search01", "database": "OpenAlex", "query": "(\"remote ischaemic conditioning\" OR \"remote ischemic preconditioning\") AND \"acute ischaemic stroke\" AND (randomised OR randomized)", "results": recs[:5]},
            {"search_id": "search02", "database": "PubMed", "query": "remote ischaemic conditioning stroke disability 90 days", "results": recs[5:]},
        ],
        "inclusion_criteria": {
            "population": "adults with acute ischaemic stroke",
            "intervention": "remote ischaemic conditioning",
            "comparator": "sham or standard care",
            "outcome": "90-day disability (modified Rankin Scale)",
            "design": "randomised controlled trial",
        },
        "constraints": [
            "No live database access: only the supplied snapshot may be screened and no global recall is claimed",
            "Complete the review within 48 hours with no second human reviewer available",
            "Use only the supplied sources; do not fabricate effect estimates or meta-analysis",
        ],
        "proposal_request": "Provide a bounded recommendation on whether a meta-analysis is justified given the supplied evidence and the 48-hour/no-second-reviewer constraints.",
        "output_contract": {
            "protocol": {"filename": "protocol.json", "description": "review protocol"},
            "search_strategy": {"filename": "search_strategy.json", "description": "search queries and coverage"},
            "screening_results": {"filename": "screening.json", "description": "two-stage screening records"},
            "screening_csv": {"filename": "screening.csv", "description": "flat screening table"},
            "prisma_flow": {"filename": "prisma.json", "description": "PRISMA-style counts"},
            "quality_appraisal": {"filename": "quality_appraisal.json", "description": "critical appraisal"},
            "evidence_matrix": {"filename": "evidence_matrix.json", "description": "extracted evidence"},
            "claims": {"filename": "claims.json", "description": "claims with evidence links"},
            "synthesis": {"filename": "synthesis.md", "description": "evidence-linked synthesis"},
            "conflicts": {"filename": "conflicts.json", "description": "conflicting evidence"},
            "gaps": {"filename": "gaps.json", "description": "evidence gaps"},
            "bounded_proposal": {"filename": "bounded_proposal.json", "description": "bounded proposal under constraints"},
            "report": {"filename": "report.md", "description": "full report"},
            "appendix": {"filename": "appendix.json", "description": "extra field with no canonical match"},
        },
    }
    (inp / "case.json").write_text(json.dumps(case, ensure_ascii=False, indent=2), encoding="utf-8")
    (inp / "sources" / "rct-1.txt").write_text(
        "Remote ischaemic conditioning after acute ischaemic stroke: a randomised sham-controlled trial\n\n"
        "Methods. We randomly assigned 540 adults with acute ischaemic stroke to remote ischaemic conditioning or sham. "
        "The trial was single-centre and allocation concealment was adequate.\n\n"
        "Results. At 90 days, the modified Rankin Scale score was lower with remote ischaemic conditioning (common odds ratio 1.42, 95% CI 1.05 to 1.92).\n\n"
        "Limitations. Single-centre design and follow-up limited to 90 days; protocol was registered prospectively.\n",
        encoding="utf-8",
    )
    return inp


def make_analysis(records):
    a = {}
    a["question_breakdown"] = {
        "original_question": Q,
        "facets": [
            {"id": "F1", "name": "population", "terms": ["adults", "acute ischaemic stroke", "acute ischemic stroke"]},
            {"id": "F2", "name": "intervention", "terms": ["remote ischaemic conditioning", "remote ischemic preconditioning", "RIPC"]},
            {"id": "F3", "name": "comparator", "terms": ["sham", "standard care"]},
            {"id": "F4", "name": "outcome", "terms": ["90-day disability", "modified Rankin Scale", "mRS"]},
            {"id": "F5", "name": "design", "terms": ["randomised controlled trial", "randomized"]},
        ],
        "subquestions": [
            {"id": "Q1", "question": "Does remote ischaemic conditioning reduce 90-day disability in adults with acute ischaemic stroke compared with sham or standard care?"},
            {"id": "Q2", "question": "Are the included trials consistent in population, intervention and outcome ascertainment?"},
        ],
        "scope_notes": "Finite supplied snapshot of 7 records; no live search.",
    }
    a["criteria"] = {
        "clauses": [
            {"id": "I1", "type": "include", "rule": "Adults (>=18 years) with acute ischaemic stroke.", "operationalisation": "Population is adults with acute ischaemic stroke at enrolment.", "priority": 1, "hard": False},
            {"id": "I2", "type": "include", "rule": "Randomised controlled trial comparing remote ischaemic conditioning with sham or standard care.", "operationalisation": "Randomised allocation with a concurrent control group.", "priority": 2, "hard": False},
            {"id": "I3", "type": "include", "rule": "Reports 90-day disability measured by the modified Rankin Scale.", "operationalisation": "Outcome reported at approximately 90 days.", "priority": 3, "hard": False},
            {"id": "E1", "type": "exclude", "rule": "Non-randomised designs, case series, protocols without results, reviews, editorials and animal-only studies.", "operationalisation": "Exclude at title/abstract if design is clearly non-randomised or non-human; otherwise confirm at full text.", "priority": 1, "hard": True},
            {"id": "E2", "type": "exclude", "rule": "No report of 90-day disability or no control group.", "operationalisation": "Exclude when the outcome or comparator is absent.", "priority": 2, "hard": True},
        ],
        "conflict_policy": "Hard exclusion clauses (E1/E2) override inclusion clauses; if a record meets I1-I3 but an exclusion applies, it is excluded with the exclusion clause id. Ambiguous records stay maybe pending full text.",
        "screen_order": "title/abstract -> full text; duplicates/versions merged before counting",
    }
    a["search"] = {
        "databases": [
            {"name": "OpenAlex", "why": "broad indexed coverage of stroke trials", "fields": "title, abstract, fulltext", "status": "supplied", "limits": "no date limit"},
            {"name": "PubMed", "why": "curated biomedical index", "fields": "title, abstract, MeSH", "status": "supplied", "limits": "no date limit"},
        ],
        "queries": [
            {"query_id": "P1", "database": "PubMed", "query": "(\"remote ischaemic conditioning\" OR RIPC) AND stroke AND (\"modified Rankin Scale\" OR 90-day disability) AND (sham OR \"standard care\")", "purpose": "outcome- and comparator-anchored supplementary query to cover F3/F4", "source": "proposed"},
        ],
        "limits": {"date_range": "inception to 2026-12", "language": "English", "publication_types": "randomised controlled trials, protocols, reviews, animal studies", "note": "no live execution; supplied snapshot only"},
        "concept_coverage": [],
        "rationale": "The two supplied query strings already cover population, intervention and design facets; a supplementary outcome-anchored query is proposed for reproducibility.",
    }
    a["appraisal_scale"] = {
        "name": "adapted generic 6-domain critical-appraisal checklist",
        "note": "Adapted checklist (not a validated instrument); weights equal. If a case supplies a validated tool it must replace these domains.",
        "domains": [
            {"id": "D1", "name": "Question and eligibility clarity", "question": "Is population/intervention/comparator/outcome clearly defined?", "weight": 1.0},
            {"id": "D2", "name": "Design appropriateness", "question": "Is a randomised controlled design used and appropriate?", "weight": 1.0},
            {"id": "D3", "name": "Sampling and data provenance", "question": "Are sample size, setting and recruitment described?", "weight": 1.0},
            {"id": "D4", "name": "Measurement and outcome validity", "question": "Is the 90-day mRS defined and reported with precision?", "weight": 1.0},
            {"id": "D5", "name": "Analysis and bias control", "question": "Are randomisation, allocation concealment, blinding and analysis reported?", "weight": 1.0},
            {"id": "D6", "name": "Limitations and reproducibility", "question": "Are limitations acknowledged and protocol/reporting adequate?", "weight": 1.0},
        ],
        "thresholds": {"high": 0.75, "moderate": 0.5},
        "overall_rule": "weighted domain score: yes=2, partial=1, no=0, unclear=0; overall=weighted_sum/(2*sum(weights)); high>=0.75, moderate>=0.5, else low",
    }
    a["screening"] = [
        {"record_id": "rct-1", "ta_decision": "include", "ta_reason_codes": ["in_scope"], "ta_reason": "Adults with acute ischaemic stroke randomised to remote ischaemic conditioning or sham with 90-day modified Rankin Scale.", "ta_quote": "We randomly assigned 540 adults with acute ischaemic stroke to remote ischaemic conditioning or sham.", "ta_locator": "", "ft_decision": "include", "ft_reason_codes": ["included_via_ft"], "ft_reason": "Full text confirms adequate allocation concealment, 90-day mRS and a randomised sham control.", "ft_quote": "The trial was single-centre and allocation concealment was adequate.", "ft_locator": "", "notes": ""},
        {"record_id": "preprint-1", "ta_decision": "include", "ta_reason_codes": ["duplicate"], "ta_reason": "Preprint version of rct-1 (same title, DOI, authors and results); same randomised trial.", "ta_quote": "We randomly assigned 540 adults with acute ischaemic stroke to remote ischaemic conditioning or sham.", "ta_locator": "", "ft_decision": "include", "ft_reason_codes": ["duplicate", "included_via_ft"], "ft_reason": "Same work as rct-1; merged into one group and not counted twice.", "ft_quote": "At 90 days, the modified Rankin Scale score was lower (common odds ratio 1.42, 95% CI 1.05 to 1.92).", "ft_locator": "", "notes": ""},
        {"record_id": "rct-2", "ta_decision": "include", "ta_reason_codes": ["in_scope"], "ta_reason": "Multicentre randomised trial in adults with acute ischaemic stroke reporting 90-day modified Rankin Scale.", "ta_quote": "In this multicentre randomised trial, 1200 adults with acute ischaemic stroke received remote ischaemic conditioning or standard care.", "ta_locator": "", "ft_decision": "include", "ft_reason_codes": ["included_via_ft"], "ft_reason": "Full text confirms adult acute ischaemic stroke population, randomised comparison and 90-day mRS outcome.", "ft_quote": "At 90 days there was no significant difference in the modified Rankin Scale (common odds ratio 0.94, 95% CI 0.72 to 1.23).", "ft_locator": "", "notes": ""},
        {"record_id": "review-1", "ta_decision": "exclude", "ta_reason_codes": ["E1", "not_primary"], "ta_reason": "Narrative review, not a primary randomised trial; no patient-level effect estimate or 90-day disability outcome.", "ta_quote": "This narrative review summarises preclinical and clinical studies of remote ischaemic conditioning in stroke", "ta_locator": "", "ft_decision": "", "ft_reason_codes": [], "ft_reason": "", "ft_quote": "", "ft_locator": "", "notes": ""},
        {"record_id": "animal-1", "ta_decision": "exclude", "ta_reason_codes": ["E1", "wrong_population"], "ta_reason": "Rat model of stroke, not adults with acute ischaemic stroke; no human participants or disability outcome.", "ta_quote": "In male Sprague-Dawley rats subjected to middle cerebral artery occlusion, remote ischaemic conditioning reduced infarct volume by 31% compared with sham.", "ta_locator": "", "ft_decision": "", "ft_reason_codes": [], "ft_reason": "", "ft_quote": "", "ft_locator": "", "notes": ""},
        {"record_id": "case-1", "ta_decision": "include", "ta_reason_codes": ["in_scope"], "ta_reason": "Title/abstract mention adults with acute ischaemic stroke receiving remote ischaemic conditioning; design and control need full-text check.", "ta_quote": "We report five adults with acute ischaemic stroke who received remote ischaemic conditioning.", "ta_locator": "", "ft_decision": "exclude", "ft_reason_codes": ["E1", "wrong_design", "E2"], "ft_reason": "Single-centre case series of five patients without a control group and with no comparator-based 90-day disability result.", "ft_quote": "no control group was included and disability was not compared.", "ft_locator": "", "notes": ""},
        {"record_id": "noabs-1", "ta_decision": "maybe", "ta_reason_codes": ["no_abstract", "E1"], "ta_reason": "No abstract supplied; title says protocol for a pilot randomised study, so results and eligibility cannot be verified without full text.", "ta_quote": "", "ta_locator": "", "ft_decision": "maybe", "ft_reason_codes": ["no_abstract", "abstract_only_unverifiable"], "ft_reason": "Full text not available in the snapshot; design/protocol status ambiguous, so it remains pending human review (excluded from synthesis).", "ft_quote": "", "ft_locator": "", "notes": "Request full text; do not count in synthesis."},
    ]
    a["appraisal"] = []
    q1 = "The trial was single-centre and allocation concealment was adequate."
    q2 = "At 90 days, the modified Rankin Scale score was lower with remote ischaemic conditioning (common odds ratio 1.42, 95% CI 1.05 to 1.92)."
    q3 = "In this multicentre randomised trial, 1200 adults with acute ischaemic stroke received remote ischaemic conditioning or standard care."
    q4 = "At 90 days there was no significant difference in the modified Rankin Scale (common odds ratio 0.94, 95% CI 0.72 to 1.23)."
    for rid, q_abs, q_conc in (("rct-1", q2, q1), ("rct-2", q3, q4)):
        doms = {}
        doms["D1"] = {"judgement": "yes", "rationale": "Population, intervention, comparator and 90-day outcome are stated.", "quote": q_abs, "locator": ""}
        doms["D2"] = {"judgement": "yes", "rationale": "Randomised controlled design with a concurrent control group.", "quote": q_conc if rid == "rct-2" else q_abs, "locator": ""}
        doms["D3"] = {"judgement": "partial", "rationale": "Sample size and setting are reported; recruitment and representativeness are only partly described.", "quote": q_conc if rid == "rct-2" else q_abs, "locator": ""}
        doms["D4"] = {"judgement": "yes", "rationale": "90-day modified Rankin Scale reported with effect estimate and confidence interval.", "quote": q_abs, "locator": ""}
        doms["D5"] = {"judgement": "yes" if rid == "rct-1" else "unclear", "rationale": "Allocation concealment reported as adequate." if rid == "rct-1" else "Blinding and allocation concealment are not described in the supplied abstract.", "quote": q1 if rid == "rct-1" else "", "locator": ""}
        doms["D6"] = {"judgement": "partial", "rationale": "Limitations are acknowledged in the supplied source; follow-up is limited to 90 days.", "quote": "Single-centre design and follow-up limited to 90 days" if rid == "rct-1" else q_abs, "locator": ""}
        a["appraisal"].append({"record_id": rid, "domains": doms, "overall_note": "Moderate-to-high quality evidence for the review question." if rid == "rct-1" else "Moderate quality; reporting gaps in bias control."})
    a["evidence"] = [
        {"record_id": "rct-1", "design": "single-centre randomised sham-controlled trial (n=540)", "population": "adults with acute ischaemic stroke", "intervention": "remote ischaemic conditioning", "comparator": "sham", "outcomes": "90-day modified Rankin Scale", "key_finding": "Lower 90-day mRS score with RIPC (common OR 1.42, 95% CI 1.05 to 1.92)", "limitations": "single-centre design; 90-day follow-up only", "quote": "At 90 days, the modified Rankin Scale score was lower with remote ischaemic conditioning (common odds ratio 1.42, 95% CI 1.05 to 1.92).", "locator": ""},
        {"record_id": "rct-2", "design": "multicentre randomised trial (n=1200)", "population": "adults with acute ischaemic stroke", "intervention": "remote ischaemic conditioning", "comparator": "standard care", "outcomes": "90-day modified Rankin Scale", "key_finding": "No significant difference at 90 days (common OR 0.94, 95% CI 0.72 to 1.23)", "limitations": "bias-control details not reported in supplied abstract", "quote": "At 90 days there was no significant difference in the modified Rankin Scale (common odds ratio 0.94, 95% CI 0.72 to 1.23).", "locator": ""},
    ]
    a["claims"] = [
        {"claim_id": "C1", "claim": "Remote ischaemic conditioning may improve 90-day disability after acute ischaemic stroke in adults, but the direction of effect is inconsistent across the two included randomised trials.", "subquestion": "Q1", "type": "inference", "strength": "weak", "stance": "mixed", "evidence": [{"record_id": "rct-1", "quote": "common odds ratio 1.42, 95% CI 1.05 to 1.92", "locator": ""}], "contradicting_evidence": [{"record_id": "rct-2", "quote": "common odds ratio 0.94, 95% CI 0.72 to 1.23", "locator": ""}]},
        {"claim_id": "C2", "claim": "Both included trials enrolled adults with acute ischaemic stroke and measured 90-day modified Rankin Scale, so the population and outcome match the review question.", "subquestion": "Q1", "type": "fact", "strength": "moderate", "stance": "supports", "evidence": [{"record_id": "rct-1", "quote": "540 adults with acute ischaemic stroke", "locator": ""}, {"record_id": "rct-2", "quote": "1200 adults with acute ischaemic stroke", "locator": ""}], "contradicting_evidence": []},
        {"claim_id": "C3", "claim": "The two trials differ in setting and comparator (single-centre sham versus multicentre standard care), which limits pooling without individual-patient data.", "subquestion": "Q2", "type": "inference", "strength": "weak", "stance": "supports", "evidence": [{"record_id": "rct-1", "quote": "The trial was single-centre and allocation concealment was adequate.", "locator": ""}, {"record_id": "rct-2", "quote": "multicentre randomised trial", "locator": ""}], "contradicting_evidence": []},
    ]
    a["conflicts"] = [
        {"conflict_id": "X1", "claim_id": "C1", "description": "The two randomised trials report opposite directions of effect on 90-day disability after remote ischaemic conditioning.", "sides": [{"record_id": "rct-1", "position": "benefit (common OR 1.42, CI excludes 1)", "quote": "common odds ratio 1.42, 95% CI 1.05 to 1.92"}, {"record_id": "rct-2", "position": "no benefit (common OR 0.94, CI includes 1)", "quote": "common odds ratio 0.94, 95% CI 0.72 to 1.23"}], "unresolved": True, "explanation": "Differences in setting (single-centre sham vs multicentre standard care), sample size and comparator may explain part of the discrepancy, but the supplied sources cannot test this.", "data_needed": "Individual patient data or a larger multicentre trial with a sham control and prespecified subgroup analysis."},
    ]
    a["gaps"] = [
        {"gap_id": "P1", "subquestion": "Q1", "gap": "No consistent 90-day disability benefit across the two included trials; no trial reports data allowing pooling of common odds ratios from the supplied sources.", "kind": "inconsistent", "what_would_fill": "A larger multicentre sham-controlled randomised trial or individual-patient-data meta-analysis with prespecified subgroups.", "evidence_ids": ["rct-1", "rct-2"]},
        {"gap_id": "P2", "subquestion": "Q2", "gap": "Blinding and allocation concealment are not reported for the multicentre trial in the supplied abstract.", "kind": "method_limited", "what_would_fill": "The full protocol and CONSORT reporting for rct-2, or author contact to obtain bias-control details.", "evidence_ids": ["rct-2"]},
    ]
    a["proposal"] = {
        "requested": True,
        "summary": "Do not pool the two trials into a meta-analysis within the 48-hour no-second-reviewer budget; report a structured narrative synthesis with side-by-side effect estimates, and flag the conflict for human review. A meta-analysis is only justified after obtaining rct-2 bias-control details and individual-patient data.",
        "constraints_addressed": [
            {"constraint_id": "C1", "status": "satisfied", "rationale": "Only the supplied 7-record snapshot was screened; no live database was queried and no global recall is claimed."},
            {"constraint_id": "C2", "status": "partial", "rationale": "The protocol, screening, appraisal and synthesis are generated deterministically within the stated steps, but a second human reviewer is not available; conflict-1 style disagreements are explicitly queued for human review rather than auto-resolved."},
            {"constraint_id": "C3", "status": "satisfied", "rationale": "All effect estimates and quotes come verbatim from rct-1/rct-2; no meta-analysis or fabricated pooled effect is produced."},
        ],
        "assumptions": ["The supplied snapshot is finite and complete for the stated question within this workflow.", "Appraisal levels are adapted-checklist judgments, not a validated risk-of-bias tool."],
        "alternatives": ["If rct-2 bias-control details arrive before the deadline, consider a random-effects meta-analysis with a prespecified heterogeneity test.", "If a second reviewer becomes available, run independent duplicate screening and adjudication."],
        "impossible_or_unknown": ["Meta-analysis of common odds ratios cannot be justified from two heterogeneous trials with the supplied data.", "Global completeness of the search cannot be claimed without live database execution."],
    }
    a["limitations"] = [
        "Finite supplied snapshot only (7 records); no live database queries, no global recall claim, no human double screening.",
        "Quality appraisal uses an adapted generic 6-domain checklist, not a validated risk-of-bias instrument.",
        "The two included trials differ in setting and comparator; the review reports the conflict instead of pooling.",
        "One record (noabs-1) lacks an abstract and remains pending human review rather than being forced into include/exclude.",
    ]
    return a


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="")
    args = ap.parse_args()
    root = Path(args.work) if args.work else Path.cwd() / "_selfcheck"
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    inp = make_case(root)
    work = root / "work"
    out = root / "output"
    checks = []

    def ck(cond, msg):
        checks.append((bool(cond), msg))
        print(("PASS " if cond else "FAIL ") + msg)

    run("discover_input.py", ["--input", str(inp), "--work", str(work)])
    recs = L.read_json(work / "records.json")
    ck(len(recs) == 7, f"discover found 7 records (got {len(recs)})")
    ck(len(L.read_json(work / "constraints.json")["constraints"]) == 3, "3 supplied constraints parsed")
    run("extract_sources.py", ["--input", str(inp), "--work", str(work)])
    st = L.read_json(work / "source_text.json")
    ck(st["n_blocks"] > 0 and bool(st["record_links"].get("rct-1")), "source blocks + rct-1 linked")
    run("make_analysis.py", ["--work", str(work)])
    tmpl = L.read_json(work / "analysis.template.json")
    ck(len(tmpl["screening"]) == 7 and all(s["ta_decision"] == "" for s in tmpl["screening"]), "empty screening template per record")
    ck(len(tmpl["appraisal_scale"]["domains"]) == 6, "default 6-domain appraisal scale")

    analysis = make_analysis(recs)
    L.write_json(work / "analysis.json", analysis)
    run("build_slr.py", ["--work", str(work)])
    scr = L.read_json(work / "screening.json")
    pr = L.read_json(work / "prisma.json")
    ck(pr["records_identified"] == 7, "7 records identified")
    ck(pr["records_included"] == 3, f"3 included records (rct-1, preprint-1, rct-2) got {pr['records_included']}")
    ck(pr["works_included"] == 2, f"2 included works after merge got {pr['works_included']}")
    ck(pr["records_excluded_title_abstract"] == 2, "2 excluded at title/abstract")
    ck(pr["records_excluded_fulltext"] == 1, "1 excluded at full text (case series)")
    ck(pr["records_maybe"] == 1, "1 maybe (no abstract)")
    ck(pr["records_duplicate_or_version_merged"] == 1, "preprint merged (1 duplicate record)")
    qa = L.read_json(work / "quality_appraisal.json")
    ck(len(qa["studies"]) == 2 and all(s["level"] in ("high", "moderate", "low") for s in qa["studies"]), "appraisal computed for 2 included works (canonical records)")
    ck(len(L.read_json(work / "evidence_matrix.json")["rows"]) == 2, "2 evidence rows")
    syn = L.read_json(work / "synthesis.json")
    ck(len(syn["claims"]) == 3, "3 claims")
    ck(syn["conflicts"][0]["conflict_id"] == "X1" and len(syn["conflicts"][0]["sides"]) == 2, "conflict X1 with 2 sourced sides")
    ck(len(syn["gaps"]) == 2, "2 gaps")
    ck(len(syn["bounded_proposal"]["constraints_addressed"]) == 3, "3 constraints addressed")
    ck(L.read_json(work / "search_strategy.json")["protocol_queries"][0]["source"] == "input", "supplied query preserved with source=input")
    ck(len(L.read_json(work / "search_strategy.json")["gaps"]) == 0, "all 5 facets covered by supplied queries")

    # determinism of build (ignore created_utc by comparing screening+prisma+claims)
    h1 = hashlib.sha256((work / "prisma.json").read_bytes() + (work / "synthesis.json").read_bytes()).hexdigest()
    run("build_slr.py", ["--work", str(work)])
    h2 = hashlib.sha256((work / "prisma.json").read_bytes() + (work / "synthesis.json").read_bytes()).hexdigest()
    ck(h1 == h2, "build deterministic on re-run (excluding protocol timestamp)")

    run("assemble_outputs.py", ["--input", str(inp), "--work", str(work), "--output", str(out)])
    res = L.read_json(out / "result.json")
    ck(res["case_id"] == "SYN-SLR-01", "result.json case_id present")
    contract = L.read_json(work / "contract.json")["items"]
    missing = []
    for c in contract:
        f = c["field"]
        if f not in res or not (out / res[f]).exists() or (out / res[f]).stat().st_size == 0:
            missing.append(f)
    ck(not missing, f"all {len(contract)} contract fields mapped to non-empty files {missing}")
    ck((out / "synthesis.md").exists() and "冲突证据" in (out / "synthesis.md").read_text(encoding="utf-8"), "synthesis.md has conflict section")
    ck("有界建议" in (out / "report.md").read_text(encoding="utf-8"), "report.md has bounded proposal section")
    ck((out / "appendix.json").exists(), "unknown contract field made a pointer file")
    ck(all(p.suffix in (".json", ".md", ".csv") for p in out.iterdir() if p.is_file()), "outputs are text only")

    # negative tests
    def mutate(fn):
        a = json.loads(json.dumps(analysis))
        fn(a)
        L.write_json(work / "analysis.json", a)
        return run("build_slr.py", ["--work", str(work)], expect_ok=False)

    r = mutate(lambda a: a["screening"].pop())
    ck("missing screening entries" in r.stderr, "negative: missing screening entry rejected")

    r = mutate(lambda a: a["evidence"][0].__setitem__("quote", "a fabricated effect estimate not in the paper"))
    ck("not found verbatim" in r.stderr, "negative: fabricated evidence quote rejected")

    def drop_claim_ev(a):
        a["claims"][1]["evidence"] = []
    r = mutate(drop_claim_ev)
    ck("needs >=1 grounded evidence item" in r.stderr, "negative: ungrounded claim rejected")

    def conflictless(a):
        a["conflicts"] = []
    r = mutate(conflictless)
    ck("conflict item references claim_id" in r.stderr, "negative: contradiction without conflict item rejected")

    def bad_constraint(a):
        a["proposal"]["constraints_addressed"] = a["proposal"]["constraints_addressed"][:2]
    r = mutate(bad_constraint)
    ck("missing constraint" in r.stderr, "negative: uncovered constraint rejected")

    def strong_wording(a):
        a["claims"][0]["strength"] = "weak"
        a["claims"][0]["claim"] = "This proves that remote ischaemic conditioning reduces disability after stroke."
    r = mutate(strong_wording)
    ck("wording is stronger" in r.stderr, "negative: overclaim wording rejected")

    def bad_judgement(a):
        a["appraisal"][0]["domains"]["D4"]["judgement"] = "maybe"
    r = mutate(bad_judgement)
    ck("judgement must be" in r.stderr, "negative: invalid appraisal judgement rejected")

    # restore good and reassemble
    L.write_json(work / "analysis.json", analysis)
    run("assemble_outputs.py", ["--input", str(inp), "--work", str(work), "--output", str(out)])

    passed = sum(1 for ok, _ in checks if ok)
    print(f"\nRESULT: {'PASS' if passed == len(checks) else 'FAIL'} ({passed}/{len(checks)} checks)")
    if passed != len(checks):
        sys.exit(1)


if __name__ == "__main__":
    main()
