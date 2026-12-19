#!/usr/bin/env python3
"""selfcheck.py -- end-to-end synthetic self-check for the review-drafting skill.

Builds a small synthetic literature set (explicitly EXAMPLE data), runs
discover -> extract -> make_analysis -> build_lr -> assemble, then negative
tests to prove the gates fire. No hidden cases, no network, stdlib only.

Usage:
    python3 selfcheck.py --work /tmp/lr_selfcheck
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

Q = "In adults with obesity or type 2 diabetes, what are the effects of time-restricted eating on body weight, glycaemic control and cardiometabolic risk, and what mechanisms are supported by the supplied literature?"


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


def make_case(root: Path):
    inp = root / "input"
    (inp / "sources").mkdir(parents=True, exist_ok=True)
    recs = [
        {
            "record_id": "trial-1", "title": "Time-restricted eating and cardiometabolic risk in adults with obesity: a randomised controlled trial",
            "abstract": "We randomly assigned 120 adults with obesity to 8-hour time-restricted eating or usual care for 12 weeks. At 12 weeks, time-restricted eating reduced body weight by 3.1 kg vs 1.2 kg with usual care (difference -1.9 kg, 95% CI -2.8 to -1.0). Adherence was 86% and no serious adverse events occurred.",
            "authors": ["Ada Lovelace", "Alan Turing"], "year": 2022, "venue": "Metabolism Trials", "type": "journal-article",
            "doi": "10.1000/lr.example.001", "fulltext_path": "sources/trial-1.txt",
        },
        {
            "record_id": "preprint-1", "title": "Time-restricted eating and cardiometabolic risk in adults with obesity: a randomised controlled trial",
            "abstract": "Preprint. We randomly assigned 120 adults with obesity to 8-hour time-restricted eating or usual care for 12 weeks. At 12 weeks, time-restricted eating reduced body weight by 3.1 kg vs 1.2 kg (difference -1.9 kg, 95% CI -2.8 to -1.0).",
            "authors": ["Ada Lovelace", "Alan Turing"], "year": 2021, "venue": "medRxiv", "type": "preprint",
            "doi": "10.1000/lr.example.001",
        },
        {
            "record_id": "null-1", "title": "Time-restricted eating in adults with obesity: a 12-month randomised trial",
            "abstract": "In this 12-month randomised trial, 300 adults with obesity received time-restricted eating or daily caloric restriction. At 12 months, there was no significant difference in weight change between time-restricted eating and daily caloric restriction (difference -0.2 kg, 95% CI -1.3 to 0.9).",
            "authors": ["Grace Hopper"], "year": 2021, "venue": "Obesity Evidence", "type": "journal-article",
            "doi": "10.1000/lr.example.002",
        },
        {
            "record_id": "trial-2", "title": "Early time-restricted eating in adults with type 2 diabetes: a randomised trial",
            "abstract": "We randomised 90 adults with type 2 diabetes to early time-restricted eating (eating window 08:00-15:00) or standard dietary advice for 16 weeks. At 16 weeks, HbA1c decreased by 0.3 percentage points with time-restricted eating versus 0.1 with standard dietary advice (difference -0.2, 95% CI -0.4 to 0.0).",
            "authors": ["Katherine Johnson"], "year": 2024, "venue": "Diabetes Care Trials", "type": "journal-article",
            "doi": "10.1000/lr.example.003",
        },
        {
            "record_id": "mech-1", "title": "Time-restricted eating improves hepatic insulin sensitivity in adults: a mechanistic feeding study",
            "abstract": "In a mechanistic within-person feeding study of 20 adults with obesity, 4 weeks of time-restricted eating improved hepatic insulin sensitivity by 23% compared with a matched isocaloric eating window, without change in body weight.",
            "authors": ["Barbara Liskov"], "year": 2023, "venue": "Mechanistic Metabolism", "type": "journal-article",
            "doi": "10.1000/lr.example.004",
        },
        {
            "record_id": "review-1", "title": "Intermittent fasting and cardiometabolic health: a narrative review",
            "abstract": "This narrative review summarises observational and trial evidence on intermittent fasting, time-restricted eating and cardiometabolic risk factors in humans.",
            "authors": ["Donald Knuth"], "year": 2020, "venue": "Nutrition Reviews", "type": "review",
            "doi": "10.1000/lr.example.005",
        },
        {
            "record_id": "animal-1", "title": "Time-restricted feeding improves glucose tolerance in diet-induced obese mice",
            "abstract": "In diet-induced obese mice, 8-hour time-restricted feeding improved glucose tolerance and reduced body fat compared with ad libitum feeding. No human participants were studied.",
            "authors": ["Margaret Hamilton"], "year": 2019, "venue": "Animal Metabolism", "type": "journal-article",
            "doi": "10.1000/lr.example.006",
        },
        {
            "record_id": "noabs-1", "title": "Time-restricted eating in adults with obesity: protocol for a pilot randomised study",
            "abstract": "", "authors": ["Linus Torvalds"], "year": 2023, "venue": "Trials", "type": "journal-article",
            "doi": "10.1000/lr.example.007",
        },
    ]
    case = {
        "case_id": "SYN-LR-01",
        "research_question": Q,
        "searches": [
            {"search_id": "search01", "database": "OpenAlex", "query": "(\"time-restricted eating\" OR \"time restricted feeding\" OR \"intermittent fasting\") AND (obesity OR \"type 2 diabetes\")", "results": recs[:5]},
            {"search_id": "search02", "database": "PubMed", "query": "time-restricted eating HbA1c weight adults randomised", "results": recs[5:]},
        ],
        "output_contract": {
            "criteria": {"filename": "criteria.json", "description": "screening standards written before writing"},
            "screening_results": {"filename": "screening.json", "description": "screening decisions"},
            "screening_csv": {"filename": "screening.csv", "description": "flat screening table"},
            "themes": {"filename": "themes.json", "description": "induced themes"},
            "evidence_table": {"filename": "evidence_table.json", "description": "evidence table"},
            "evidence_csv": {"filename": "evidence_table.csv", "description": "flat evidence table"},
            "claims": {"filename": "claims.json", "description": "claims with evidence links"},
            "paragraph_map": {"filename": "paragraph_map.json", "description": "paragraph to claim/evidence map"},
            "draft": {"filename": "draft.md", "description": "review draft"},
            "conflicts": {"filename": "conflicts.json", "description": "conflicting evidence"},
            "gaps": {"filename": "gaps.json", "description": "research gaps"},
            "report": {"filename": "report.md", "description": "process and audit report"},
            "appendix": {"filename": "appendix.json", "description": "extra field with no canonical match"},
        },
    }
    (inp / "case.json").write_text(json.dumps(case, ensure_ascii=False, indent=2), encoding="utf-8")
    (inp / "sources" / "trial-1.txt").write_text(
        "Time-restricted eating and cardiometabolic risk in adults with obesity: a randomised controlled trial\n\n"
        "Methods. We randomly assigned 120 adults with obesity to 8-hour time-restricted eating or usual care for 12 weeks. Adherence was 86% and no serious adverse events occurred.\n\n"
        "Results. At 12 weeks, time-restricted eating reduced body weight by 3.1 kg vs 1.2 kg with usual care (difference -1.9 kg, 95% CI -2.8 to -1.0).\n\n"
        "Limitations. Single-centre design and follow-up limited to 12 weeks.\n",
        encoding="utf-8",
    )
    return inp


def make_analysis(records):
    a = {}
    a["criteria"] = {
        "clauses": [
            {"id": "I1", "type": "include", "rule": "Adults (>=18 years) with obesity or type 2 diabetes.", "operationalisation": "Human adult population with obesity or T2D stated in title/abstract.", "priority": 1, "hard": False},
            {"id": "I2", "type": "include", "rule": "Time-restricted eating or intermittent fasting as the exposure/intervention.", "operationalisation": "An eating-window or fasting intervention is compared or examined.", "priority": 2, "hard": False},
            {"id": "I3", "type": "include", "rule": "Reports body weight/body composition, glycaemic control (HbA1c) or insulin sensitivity/cardiometabolic risk.", "operationalisation": "At least one relevant outcome is reported with a result.", "priority": 3, "hard": False},
            {"id": "E1", "type": "exclude", "rule": "Animal-only studies, narrative reviews/editorials, protocols without results.", "operationalisation": "Exclude at screening if design is clearly non-human, non-primary or result-free.", "priority": 1, "hard": True},
            {"id": "E2", "type": "exclude", "rule": "No relevant human adult outcome reported.", "operationalisation": "Exclude when no weight/glycaemic/insulin-sensitivity outcome is reported.", "priority": 2, "hard": True},
        ],
        "conflict_policy": "Hard exclusion clauses (E1/E2) override inclusion; ambiguous records stay maybe (no_abstract) and never enter the draft as evidence.",
        "application_order": "All records screened against the same clause set; include only when I1-I3 are met and no hard exclude applies; duplicates merged but every record screened.",
        "version": "1.0",
    }
    a["screening"] = [
        {"record_id": "trial-1", "decision": "include", "reason_codes": ["in_scope", "I1", "I2", "I3"], "reason": "Randomised trial in 120 adults with obesity reporting 12-week body weight with 8-hour time-restricted eating versus usual care.", "quote": "At 12 weeks, time-restricted eating reduced body weight by 3.1 kg vs 1.2 kg with usual care (difference -1.9 kg, 95% CI -2.8 to -1.0).", "locator": "", "notes": ""},
        {"record_id": "preprint-1", "decision": "include", "reason_codes": ["in_scope", "duplicate", "I1", "I2", "I3"], "reason": "Preprint version of trial-1 (same title, DOI, authors and results); merged into one work for themes/evidence.", "quote": "At 12 weeks, time-restricted eating reduced body weight by 3.1 kg vs 1.2 kg (difference -1.9 kg, 95% CI -2.8 to -1.0).", "locator": "", "notes": ""},
        {"record_id": "null-1", "decision": "include", "reason_codes": ["in_scope", "I1", "I2", "I3"], "reason": "12-month randomised trial in 300 adults with obesity comparing time-restricted eating with daily caloric restriction and reporting weight change.", "quote": "At 12 months, there was no significant difference in weight change between time-restricted eating and daily caloric restriction (difference -0.2 kg, 95% CI -1.3 to 0.9).", "locator": "", "notes": ""},
        {"record_id": "trial-2", "decision": "include", "reason_codes": ["in_scope", "I1", "I2", "I3"], "reason": "Randomised trial in 90 adults with type 2 diabetes reporting 16-week HbA1c for early time-restricted eating versus standard dietary advice.", "quote": "At 16 weeks, HbA1c decreased by 0.3 percentage points with time-restricted eating versus 0.1 with standard dietary advice (difference -0.2, 95% CI -0.4 to 0.0).", "locator": "", "notes": ""},
        {"record_id": "mech-1", "decision": "include", "reason_codes": ["in_scope", "I1", "I2", "I3", "method_reference"], "reason": "Mechanistic within-person feeding study in 20 adults with obesity reporting hepatic insulin sensitivity under time-restricted eating.", "quote": "4 weeks of time-restricted eating improved hepatic insulin sensitivity by 23% compared with a matched isocaloric eating window", "locator": "", "notes": ""},
        {"record_id": "review-1", "decision": "exclude", "reason_codes": ["E1", "not_primary"], "reason": "Narrative review, not a primary study and reports no new weight, HbA1c or insulin-sensitivity result.", "quote": "This narrative review summarises observational and trial evidence on intermittent fasting", "locator": "", "notes": ""},
        {"record_id": "animal-1", "decision": "exclude", "reason_codes": ["E1", "wrong_population"], "reason": "Diet-induced obese mice, not human adults; animal-only study.", "quote": "In diet-induced obese mice, 8-hour time-restricted feeding improved glucose tolerance", "locator": "", "notes": ""},
        {"record_id": "noabs-1", "decision": "maybe", "reason_codes": ["no_abstract", "E1"], "reason": "No abstract supplied; title indicates a pilot study protocol, so results and eligibility cannot be verified.", "quote": "", "locator": "", "notes": "Request protocol/full text; not used in draft."},
    ]
    a["themes"] = [
        {"theme_id": "T1", "name": "Weight change with time-restricted eating in adults with obesity", "definition": "Trials in adults with obesity reporting body weight change under time-restricted eating compared with usual care or daily caloric restriction, including short-term and 12-month follow-up.", "inclusion_rule": "Included human trial in adults with obesity with a weight or body-composition outcome under a time-restricted eating window.", "boundary_note": "Excludes glycaemic-only trials in type 2 diabetes and mechanistic feeding studies without weight change outcomes.", "member_records": ["trial-1", "preprint-1", "null-1"], "subthemes": ["short-term weight loss (12 weeks)", "longer-term comparison with caloric restriction (12 months)"], "overlaps_with": []},
        {"theme_id": "T2", "name": "Glycaemic control in adults with type 2 diabetes", "definition": "Randomised trials in adults with type 2 diabetes reporting HbA1c or glucose outcomes under early time-restricted eating versus standard dietary advice.", "inclusion_rule": "Included human trial in adults with type 2 diabetes with an HbA1c or glucose outcome under an eating-window intervention.", "boundary_note": "Excludes trials in adults with obesity without diabetes and mechanistic studies in non-diabetic adults.", "member_records": ["trial-2"], "subthemes": [], "overlaps_with": []},
        {"theme_id": "T3", "name": "Mechanistic evidence on hepatic insulin sensitivity", "definition": "Mechanistic human feeding studies testing whether time-restricted eating changes hepatic insulin sensitivity independent of weight loss.", "inclusion_rule": "Included human mechanistic feeding study reporting insulin sensitivity under an isocaloric time-restricted versus control eating window.", "boundary_note": "Excludes clinical trials reporting only weight or HbA1c and excludes animal studies.", "member_records": ["mech-1"], "subthemes": [], "overlaps_with": []},
    ]
    a["evidence"] = [
        {"record_id": "trial-1", "theme_id": "T1", "design": "single-centre randomised controlled trial (n=120, 12 weeks)", "population": "adults with obesity", "intervention": "8-hour time-restricted eating", "comparator": "usual care", "outcomes": "body weight change at 12 weeks", "key_finding": "Greater weight loss with time-restricted eating (-1.9 kg difference, 95% CI -2.8 to -1.0)", "limitations": "single-centre; 12-week follow-up only", "evidence_strength": "moderate", "quote": "At 12 weeks, time-restricted eating reduced body weight by 3.1 kg vs 1.2 kg with usual care (difference -1.9 kg, 95% CI -2.8 to -1.0).", "locator": ""},
        {"record_id": "null-1", "theme_id": "T1", "design": "12-month randomised trial (n=300)", "population": "adults with obesity", "intervention": "time-restricted eating", "comparator": "daily caloric restriction", "outcomes": "weight change at 12 months", "key_finding": "No significant difference versus daily caloric restriction (-0.2 kg, 95% CI -1.3 to 0.9)", "limitations": "comparator is daily caloric restriction, not usual care; results not reported by adherence", "evidence_strength": "moderate", "quote": "At 12 months, there was no significant difference in weight change between time-restricted eating and daily caloric restriction (difference -0.2 kg, 95% CI -1.3 to 0.9).", "locator": ""},
        {"record_id": "trial-2", "theme_id": "T2", "design": "randomised trial (n=90, 16 weeks)", "population": "adults with type 2 diabetes", "intervention": "early time-restricted eating (08:00-15:00)", "comparator": "standard dietary advice", "outcomes": "HbA1c change at 16 weeks", "key_finding": "HbA1c -0.2 percentage points lower than standard advice (95% CI -0.4 to 0.0)", "limitations": "confidence interval reaches zero; no continuous glucose monitoring or hypoglycaemia data", "evidence_strength": "weak", "quote": "At 16 weeks, HbA1c decreased by 0.3 percentage points with time-restricted eating versus 0.1 with standard dietary advice (difference -0.2, 95% CI -0.4 to 0.0).", "locator": ""},
        {"record_id": "mech-1", "theme_id": "T3", "design": "within-person mechanistic feeding study (n=20, 4 weeks)", "population": "adults with obesity", "intervention": "time-restricted eating", "comparator": "matched isocaloric eating window", "outcomes": "hepatic insulin sensitivity", "key_finding": "23% improvement in hepatic insulin sensitivity without weight change", "limitations": "small sample; 4-week exposure; mechanism not tested in type 2 diabetes", "evidence_strength": "moderate", "quote": "4 weeks of time-restricted eating improved hepatic insulin sensitivity by 23% compared with a matched isocaloric eating window, without change in body weight.", "locator": ""},
    ]
    a["claims"] = [
        {"claim_id": "C1", "claim": "Time-restricted eating may reduce body weight over 12 weeks in adults with obesity compared with usual care, but the difference is not consistent with longer-term comparisons against daily caloric restriction.", "theme_id": "T1", "paragraph_id": "P1", "type": "inference", "strength": "weak", "stance": "mixed", "evidence": [{"record_id": "trial-1", "quote": "At 12 weeks, time-restricted eating reduced body weight by 3.1 kg vs 1.2 kg with usual care (difference -1.9 kg, 95% CI -2.8 to -1.0).", "locator": ""}], "contradicting_evidence": [{"record_id": "null-1", "quote": "At 12 months, there was no significant difference in weight change between time-restricted eating and daily caloric restriction (difference -0.2 kg, 95% CI -1.3 to 0.9).", "locator": ""}]},
        {"claim_id": "C2", "claim": "In adults with obesity, a 12-month randomised trial found no significant weight difference between time-restricted eating and daily caloric restriction.", "theme_id": "T1", "paragraph_id": "P1", "type": "fact", "strength": "moderate", "stance": "supports", "evidence": [{"record_id": "null-1", "quote": "At 12 months, there was no significant difference in weight change between time-restricted eating and daily caloric restriction (difference -0.2 kg, 95% CI -1.3 to 0.9).", "locator": ""}], "contradicting_evidence": []},
        {"claim_id": "C3", "claim": "Whether time-restricted eating reduces cardiovascular events in adults is unknown from the supplied literature.", "theme_id": "T1", "paragraph_id": "P1", "type": "unknown", "strength": "insufficient", "stance": "neutral", "evidence": [], "contradicting_evidence": []},
        {"claim_id": "C4", "claim": "In adults with type 2 diabetes, early time-restricted eating may produce a small reduction in HbA1c compared with standard dietary advice, although the confidence interval reaches zero.", "theme_id": "T2", "paragraph_id": "P2", "type": "inference", "strength": "weak", "stance": "supports", "evidence": [{"record_id": "trial-2", "quote": "At 16 weeks, HbA1c decreased by 0.3 percentage points with time-restricted eating versus 0.1 with standard dietary advice (difference -0.2, 95% CI -0.4 to 0.0).", "locator": ""}], "contradicting_evidence": []},
        {"claim_id": "C5", "claim": "Mechanistic human feeding studies suggest that time-restricted eating improves hepatic insulin sensitivity independently of weight change.", "theme_id": "T3", "paragraph_id": "P3", "type": "inference", "strength": "weak", "stance": "supports", "evidence": [{"record_id": "mech-1", "quote": "4 weeks of time-restricted eating improved hepatic insulin sensitivity by 23% compared with a matched isocaloric eating window, without change in body weight.", "locator": ""}], "contradicting_evidence": []},
    ]
    a["sections"] = [
        {"section_id": "S1", "heading": "Weight outcomes: short-term loss but inconsistent long-term comparisons", "theme_id": "T1", "order": 1},
        {"section_id": "S2", "heading": "Glycaemic control in type 2 diabetes", "theme_id": "T2", "order": 2},
        {"section_id": "S3", "heading": "Mechanistic evidence on hepatic insulin sensitivity", "theme_id": "T3", "order": 3},
    ]
    a["paragraphs"] = [
        {"paragraph_id": "P1", "section_id": "S1", "theme_id": "T1", "topic": "12-week weight loss versus 12-month null comparison and unknown cardiovascular outcomes", "claim_ids": ["C1", "C2", "C3"]},
        {"paragraph_id": "P2", "section_id": "S2", "theme_id": "T2", "topic": "small HbA1c reduction with confidence interval reaching zero", "claim_ids": ["C4"]},
        {"paragraph_id": "P3", "section_id": "S3", "theme_id": "T3", "topic": "hepatic insulin sensitivity improvement without weight change", "claim_ids": ["C5"]},
    ]
    a["conflicts"] = [
        {"conflict_id": "X1", "claim_id": "C1", "description": "Short-term 12-week weight loss versus a 12-month null comparison against daily caloric restriction; the effect on body weight depends on duration and comparator.", "sides": [{"record_id": "trial-1", "position": "greater 12-week weight loss versus usual care (-1.9 kg, CI excludes 0)", "quote": "difference -1.9 kg, 95% CI -2.8 to -1.0"}, {"record_id": "null-1", "position": "no 12-month difference versus daily caloric restriction (-0.2 kg, CI includes 0)", "quote": "difference -0.2 kg, 95% CI -1.3 to 0.9"}], "unresolved": True, "explanation": "The trials differ in follow-up (12 weeks vs 12 months) and comparator (usual care vs daily caloric restriction); the supplied sources cannot separate these explanations.", "data_needed": "A head-to-head randomised trial of time-restricted eating versus daily caloric restriction with >=12-month follow-up and cardiovascular endpoints."},
    ]
    a["gaps"] = [
        {"gap_id": "P1", "theme_id": "T1", "gap": "Long-term (>=12 months) head-to-head trials are inconsistent and no trial reports cardiovascular events, so the effect of time-restricted eating on cardiometabolic hard outcomes cannot be determined.", "kind": "inconsistent", "what_would_fill": "A >=12-month randomised trial comparing time-restricted eating with daily caloric restriction and reporting cardiovascular events and adherence.", "evidence_ids": ["trial-1", "null-1"]},
        {"gap_id": "P2", "theme_id": "T2", "gap": "The HbA1c confidence interval reaches zero and continuous glucose monitoring/hypoglycaemia data are missing in adults with type 2 diabetes.", "kind": "measurement_gap", "what_would_fill": "A larger, longer randomised trial reporting continuous glucose monitoring metrics and hypoglycaemia events.", "evidence_ids": ["trial-2"]},
    ]
    a["draft_metadata"] = {
        "title": "Time-restricted eating and cardiometabolic risk in adults: a structured review of the supplied evidence",
        "audience": "clinical researchers and dietitians",
        "scope_statement": "This review is based only on the supplied 8-record snapshot (4 included works). It synthesises weight, glycaemic and mechanistic outcomes of time-restricted eating in adults with obesity or type 2 diabetes; no live database search, global completeness or human dual screening is claimed.",
        "abstract_summary": "Across four included works, time-restricted eating was associated with short-term weight loss and a small, uncertain HbA1c reduction, while longer-term weight comparisons were null and mechanistic studies suggested improved hepatic insulin sensitivity.",
        "limitations": ["Draft rendered from structured claims; literature set is a finite snapshot and may miss relevant studies.", "Confidence intervals for HbA1c and long-term weight include no effect."],
    }
    a["limitations"] = [
        "Finite supplied snapshot (8 records, 4 included works); no live search, global recall claim or human dual screening.",
        "One preprint was merged with its published version; evidence rows are attached to the published record only.",
        "The type 2 diabetes trial's HbA1c confidence interval reaches zero; the long-term weight comparison is null.",
        "Mechanistic evidence comes from a small within-person feeding study and is not established in type 2 diabetes.",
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
    ck(len(recs) == 8, f"discover found 8 records (got {len(recs)})")
    run("extract_sources.py", ["--input", str(inp), "--work", str(work)])
    st = L.read_json(work / "source_text.json")
    ck(st["n_blocks"] > 0 and bool(st["record_links"].get("trial-1")), "source blocks + trial-1 linked")
    run("make_analysis.py", ["--work", str(work)])
    tmpl = L.read_json(work / "analysis.template.json")
    ck(len(tmpl["screening"]) == 8 and all(s["decision"] == "" for s in tmpl["screening"]), "empty screening template per record")
    ck(len(tmpl["evidence"]) == 8, "evidence template row per record")

    analysis = make_analysis(recs)
    L.write_json(work / "analysis.json", analysis)
    run("build_lr.py", ["--work", str(work)])
    scr = L.read_json(work / "screening.json")
    c = scr["counts"]
    ck(c["records_screened"] == 8, "8 records screened")
    ck(c["include"] == 5, f"5 included records got {c['include']}")
    ck(c["works_included"] == 4, f"4 included works after merge got {c['works_included']}")
    ck(c["maybe"] == 1 and c["exclude"] == 2, "1 maybe + 2 exclude")
    ck(c["duplicates_or_versions_merged"] == 1, "preprint merged (1 duplicate record)")
    th = L.read_json(work / "themes.json")
    ck(len(th["themes"]) == 3 and th["coverage"]["uncovered"] == [], "3 themes, all 4 works covered")
    ev = L.read_json(work / "evidence_table.json")
    ck(len(ev["rows"]) == 4, "4 evidence rows (one per included work)")
    ck(sum(1 for r in ev["rows"] if r["evidence_strength"] in ("strong", "moderate", "weak")) == 4, "evidence strength set for all rows")
    cl = L.read_json(work / "claims.json")["claims"]
    ck(len(cl) == 5, "5 claims")
    ck(len(L.read_json(work / "conflicts.json")["items"]) == 1, "1 conflict")
    ck(len(L.read_json(work / "gaps.json")["items"]) == 2, "2 gaps")
    pm = L.read_json(work / "paragraph_map.json")
    ck(len(pm["sections"]) == 3 and sum(len(s["paragraphs"]) for s in pm["sections"]) == 3, "paragraph map: 3 sections / 3 paragraphs")

    # determinism
    h1 = hashlib.sha256((work / "screening.json").read_bytes() + (work / "paragraph_map.json").read_bytes()).hexdigest()
    run("build_lr.py", ["--work", str(work)])
    h2 = hashlib.sha256((work / "screening.json").read_bytes() + (work / "paragraph_map.json").read_bytes()).hexdigest()
    ck(h1 == h2, "build deterministic on re-run")

    run("assemble_outputs.py", ["--input", str(inp), "--work", str(work), "--output", str(out)])
    res = L.read_json(out / "result.json")
    ck(res["case_id"] == "SYN-LR-01", "result.json case_id present")
    contract = L.read_json(work / "contract.json")["items"]
    missing = []
    for cc in contract:
        f = cc["field"]
        if f not in res or not (out / res[f]).exists() or (out / res[f]).stat().st_size == 0:
            missing.append(f)
    ck(not missing, f"all {len(contract)} contract fields mapped to non-empty files {missing}")
    draft = (out / "draft.md").read_text(encoding="utf-8")
    ck("Time-restricted eating may reduce body weight" in draft and "[trial-1]" in draft, "draft contains claims with citation keys")
    ck("## 争议与不一致（Conflicts）" in draft and "## 研究空白（Gaps）" in draft, "draft has conflicts and gaps sections")
    ck("X1" in draft and "P1" in draft, "draft links conflict/gap ids")
    ck((out / "appendix.json").exists(), "unknown contract field made a pointer file")
    ck(all(p.suffix in (".json", ".md", ".csv") for p in out.iterdir() if p.is_file()), "outputs are text only")
    # draft determinism
    d1 = hashlib.sha256(draft.encode()).hexdigest()
    run("assemble_outputs.py", ["--input", str(inp), "--work", str(work), "--output", str(out)])
    d2 = hashlib.sha256((out / "draft.md").read_bytes()).hexdigest()
    ck(d1 == d2, "draft deterministic on re-render")

    # negative tests
    def mutate(fn):
        a = json.loads(json.dumps(analysis))
        fn(a)
        L.write_json(work / "analysis.json", a)
        return run("build_lr.py", ["--work", str(work)], expect_ok=False)

    r = mutate(lambda a: a["screening"].pop())
    ck("missing screening entries" in r.stderr, "negative: missing screening entry rejected")

    r = mutate(lambda a: a["claims"][1]["evidence"][0].__setitem__("quote", "a quote not present in the source"))
    ck("not found verbatim" in r.stderr, "negative: fabricated claim quote rejected")

    r = mutate(lambda a: a["themes"][0].__setitem__("name", "Background"))
    ck("generic framework label" in r.stderr, "negative: generic theme label rejected")

    def uncover(a):
        a["themes"][1]["member_records"] = []
    r = mutate(uncover)
    ck("not assigned to any theme" in r.stderr, "negative: included work must be covered by a theme")

    r = mutate(lambda a: a["claims"][1].__setitem__("evidence", []))
    ck("needs >=1 grounded evidence" in r.stderr, "negative: ungrounded claim rejected")

    def overclaim(a):
        a["claims"][2]["claim"] = "This proves that time-restricted eating reduces cardiovascular events."
        a["claims"][2]["strength"] = "weak"
        a["claims"][2]["type"] = "fact"
    r = mutate(overclaim)
    ck("wording is stronger" in r.stderr, "negative: weak claim with strong wording rejected")

    def no_conflict(a):
        a["conflicts"] = []
    r = mutate(no_conflict)
    ck("conflict item references claim_id" in r.stderr, "negative: contradiction without conflict rejected")

    def bad_theme(a):
        a["claims"][0]["theme_id"] = "T2"
    r = mutate(bad_theme)
    ck("differs from paragraph" in r.stderr, "negative: claim theme must match paragraph theme")

    def empty_para(a):
        a["paragraphs"][0]["claim_ids"] = []
    r = mutate(empty_para)
    ck("claim_ids must be a non-empty list" in r.stderr, "negative: paragraph without claims rejected")

    def dup_claim(a):
        a["paragraphs"][1]["claim_ids"].append("C1")
    r = mutate(dup_claim)
    ck("listed in 2 paragraphs" in r.stderr, "negative: claim in two paragraphs rejected")

    # restore good and reassemble
    L.write_json(work / "analysis.json", analysis)
    run("assemble_outputs.py", ["--input", str(inp), "--work", str(work), "--output", str(out)])

    passed = sum(1 for ok, _ in checks if ok)
    print(f"\nRESULT: {'PASS' if passed == len(checks) else 'FAIL'} ({passed}/{len(checks)} checks)")
    if passed != len(checks):
        sys.exit(1)


if __name__ == "__main__":
    main()
