#!/usr/bin/env python3
"""End-to-end self-check on a synthetic literature-search case (self-made, non-hidden).

Usage:
  python3 scripts/selfcheck.py --work /tmp/lit-selfcheck

Builds: case.json with one research question, 3 executed queries (one zero-hit), 3 exports
containing duplicate/conflicting metadata, a supplied full-text paper, and two fixture-labelled
conflicting opinions; runs discover -> ingest -> dedupe -> screen (sheet, decisions, ranking) ->
finalize; asserts dedupe, all-record screening, verbatim-quote gate, reason-code gate, conflict
handling, omissions, ranking score, contract gate, determinism, and negative cases.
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


def rec(title, abstract, doi, year, authors, venue, **extra):
    d = {"title": title, "abstract": abstract, "doi": doi, "year": year, "authors": authors, "venue": venue}
    d.update(extra)
    return d


def build_case(root):
    inp = root / "input"
    inp.mkdir(parents=True, exist_ok=True)
    a1_title = "Compressive strength of concrete with curing age"
    a1_abs = ("We test concrete compressive strength across curing ages 7, 28 and 90 days and find "
              "that strength increases with curing age in all mixtures.")
    case = {
        "case_id": "SELF-LIT-01",
        "output_contract": ["research_questions", "search_plan", "screening", "ranking",
                            "conflicts", "omissions", "report", "status"],
        "research_questions": [{
            "question_id": "Q1",
            "text": "Does concrete compressive strength increase with curing age, and does admixture X improve it?",
        }],
        "queries": [
            {"query_id": "S1", "database": "OpenAlex", "query": "concrete compressive strength curing age",
             "n_results": 4, "date_run": "2026-01-10"},
            {"query_id": "S2", "database": "Crossref", "query": "admixture X concrete strength",
             "n_results": 0, "date_run": "2026-01-10"},
            {"query_id": "S3", "database": "PubMed", "query": "concrete admixture compressive strength",
             "n_results": 4, "date_run": "2026-01-10"},
        ],
        "exports": [
            {"database": "OpenAlex", "query": "concrete compressive strength curing age", "results": [
                rec(a1_title, a1_abs, "10.1000/a1", 2020, "Smith J", "Materials"),
                rec("Effect of admixture X on concrete compressive strength",
                    "A randomized trial of admixture X in 40 mixtures; compressive strength improved by 15% at 28 days.",
                    "10.1000/b2", 2019, "Doe A", "Cement and Concrete Research"),
                rec("Mechanical properties of concrete with admixture X",
                    "We evaluate admixture X dosage levels and report workability and strength outcomes.",
                    "10.1000/c3", 2022, "Doe A", "Construction and Building Materials"),
                rec("A review of sustainable concrete materials",
                    "A review of sustainable concrete materials and admixtures, not an experiment.",
                    "10.1000/d4", 2018, "Lee K", "Sustainability"),
            ]},
            {"database": "Crossref", "query": "admixture X concrete strength", "results": []},
            {"database": "PubMed", "query": "concrete admixture compressive strength", "results": [
                rec(a1_title, a1_abs, "10.1000/a1", 2021, "Smith J", "Materials Letters"),
                rec("Concrete strength dataset from 2015", "A dataset of concrete strength measurements without a new experiment.",
                    "10.1000/e5", 2015, "Kim S", "Data in Brief"),
                rec("A review of sustainable concrete materials",
                    "An opinion piece on sustainable concrete materials, not an experiment.",
                    "10.1000/f6", 2019, "Lee Q", "Sustainability"),
                rec("Curing age and concrete strength: a systematic experiment",
                    "Curing age strongly increases concrete compressive strength in a systematic experiment.",
                    "10.1000/g7", 2021, "Smith J", "Materials"),
            ]},
        ],
        "conflicting_opinions": [
            {"opinion_id": "O1", "target": {"doi": "10.1000/a1"},
             "claim": "include: directly tests curing age", "source": "reviewer-1", "is_fixture": True},
            {"opinion_id": "O2", "target": {"doi": "10.1000/a1"},
             "claim": "exclude: population mismatch", "source": "reviewer-2", "is_fixture": True},
        ],
    }
    (inp / "case.json").write_text(json.dumps(case, ensure_ascii=False, indent=2), encoding="utf-8")
    (inp / "extra_export.json").write_text(json.dumps({
        "database": "SemanticScholar", "query": "concrete strength record",
        "results": [{"title": "Unclear record about concrete", "year": 2017,
                     "note": "metadata incomplete fixture"}]}, ensure_ascii=False, indent=2), encoding="utf-8")
    fulltext = (
        "Curing age and concrete strength: a systematic experiment\n\n"
        "DOI: 10.1000/g7\n\n"
        "Abstract\nCuring age strongly increases concrete compressive strength in a systematic experiment.\n\n"
        "1 Introduction\nConcrete compressive strength is a key property of concrete mixtures. "
        "Many studies examine curing age and admixture X but differ in mixture design and reporting. "
        "This experiment measures compressive strength at curing ages of 7, 28, 60 and 90 days under a "
        "fixed protocol, with 40 concrete specimens and three replicate batches per condition.\n\n"
        "2 Methods\nSpecimens were cured at 20 degrees Celsius and 95 percent relative humidity. "
        "Compressive strength was measured on a hydraulic press with a 0.5 MPa resolution. "
        "The primary outcome is mean compressive strength in MPa; uncertainty is reported as a 95 percent "
        "confidence interval over the replicate batches. Dosage of admixture X was fixed at the vendor "
        "recommended level for the admixture arm and zero for the control arm.\n\n"
        "3 Results\nIn the full experiment, curing age strongly increased concrete compressive strength: "
        "mean strength rose from 18 MPa at 7 days to 41 MPa at 90 days, while admixture X added a smaller "
        "but consistent gain at every curing age. Effect sizes and batch-level variability are reported in "
        "the supplementary tables.\n\n"
        "4 Discussion\nThe results support the hypothesis that curing age is the dominant factor for the "
        "studied mixtures and that admixture X provides an additional modest improvement. Limitations: a "
        "single laboratory, one cement type, and only one admixture X dosage were tested. No claim about "
        "generalization to other admixtures or field conditions is made in this report.\n"
    )
    (inp / "paper_g7.txt").write_text(fulltext, encoding="utf-8")
    (inp / "task.md").write_text(
        "# Synthetic literature search task (self-check fixture)\nScreen all supplied records against Q1, "
        "rank included records, record conflicts and omissions.\n", encoding="utf-8")
    return inp


def write_criteria(work):
    criteria = {
        "question_id": "Q1",
        "facets": {
            "population": {"description": "concrete specimens", "terms": ["concrete"]},
            "exposure": {"description": "curing age", "terms": ["curing age", "curing", "age"]},
            "intervention": {"description": "admixture X", "terms": ["admixture x", "admixture"]},
            "outcome": {"description": "compressive strength", "terms": ["compressive strength", "strength"]},
        },
        "year_min": 2015,
        "preferred_designs": ["experiment", "trial", "cohort"],
        "weights": {"facet_coverage": 0.40, "evidence_strength": 0.25,
                    "metadata_completeness": 0.15, "design_match": 0.10, "recency": 0.10},
        "inclusion_criteria": ["concrete specimens", "curing age or admixture X", "compressive strength outcome"],
        "exclusion_criteria": ["not an experiment", "no abstract/metadata"],
    }
    (work / "criteria.json").write_text(json.dumps(criteria, ensure_ascii=False, indent=2), encoding="utf-8")


def decisions_for(cluster_by_title):
    def cid(fragment):
        for c_id, title in cluster_by_title.items():
            if fragment.lower() in (title or "").lower():
                return c_id
        raise KeyError(fragment)

    dec = {
        cid("Compressive strength of concrete with curing age"): {
            "decision": "include", "facets_matched": ["population", "exposure", "outcome"],
            "design": "experiment", "confidence": 0.8,
            "evidence": [{"quote": "strength increases with curing age in all mixtures",
                          "locator": "abstract"}],
            "notes": "duplicate exports merged; year/venue conflict remains for human review"},
        cid("Effect of admixture X"): {
            "decision": "include", "facets_matched": ["population", "intervention", "outcome"],
            "design": "trial", "confidence": 0.75,
            "evidence": [{"quote": "compressive strength improved by 15% at 28 days", "locator": "abstract"}],
            "notes": "randomized trial of admixture X"},
        cid("Mechanical properties of concrete with admixture X"): {
            "decision": "maybe", "facets_matched": ["population", "intervention"],
            "design": "experiment", "confidence": 0.5,
            "evidence": [{"quote": "We evaluate admixture X dosage levels", "locator": "abstract"}],
            "notes": "outcome reporting unclear from abstract"},
        cid("A review of sustainable concrete materials"): {
            "decision": "exclude", "reason_codes": ["opinion_or_nonresearch"], "notes": "review, not an experiment"},
        cid("Concrete strength dataset from 2015"): {
            "decision": "exclude", "reason_codes": ["wrong_study_design"], "notes": "dataset, no new experiment"},
        cid("Unclear record about concrete"): {
            "decision": "exclude", "reason_codes": ["insufficient_metadata"], "notes": "title/year only"},
        cid("Curing age and concrete strength: a systematic experiment"): {
            "decision": "include", "facets_matched": ["population", "exposure", "outcome"],
            "design": "experiment", "confidence": 0.9,
            "evidence": [{"quote": "curing age strongly increased concrete compressive strength",
                          "locator": "fulltext"}],
            "notes": "full text supplied and merged by DOI"},
    }
    # the second "A review of sustainable concrete materials" cluster (Lee Q) has the same title
    for c_id, title in cluster_by_title.items():
        if (title or "").lower() == "a review of sustainable concrete materials" and c_id not in dec:
            dec[c_id] = {"decision": "exclude", "reason_codes": ["opinion_or_nonresearch"],
                         "notes": "separate cluster: same title, different first author (not merged)"}
    return dec


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/tmp/lit-selfcheck")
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
    ok("discover.case_id", info["case_id"] == "SELF-LIT-01", info["case_id"])
    ok("discover.contract_fields", len(info["contract_fields"]) == 8, info["contract_fields"])

    # 1. ingest
    p = run("ingest.py", "--input", inp, "--work", work)
    rep = json.loads(p.stdout)
    ok("ingest.questions", rep["n_questions"] == 1, rep["n_questions"])
    ok("ingest.queries", rep["n_queries"] == 4, rep["n_queries"])
    ok("ingest.raw_records", rep["n_records_raw"] == 10, rep["n_records_raw"])
    ok("ingest.opinions", rep["n_opinions"] == 2 and rep["n_opinions_flagged_fixture"] == 2, rep["n_opinions"])
    ok("ingest.fulltext", rep["n_records_with_fulltext"] == 1 and rep["fulltext_files"][0]["method"] == "txt",
       rep["fulltext_files"])
    ok("ingest.databases", set(rep["databases_seen"]) >= {"OpenAlex", "PubMed", "SemanticScholar"}, rep["databases_seen"])

    # 2. dedupe
    p = run("dedupe.py", "--work", work)
    drep = json.loads((work / "dedup_report.json").read_text())
    ok("dedupe.raw", drep["n_records_raw"] == 10, drep["n_records_raw"])
    ok("dedupe.clusters", drep["n_unique_clusters"] == 8, drep["n_unique_clusters"])
    ok("dedupe.merged", drep["n_merged_records"] == 2, drep["n_merged_records"])
    ok("dedupe.conflict_cluster", drep["n_clusters_with_field_conflicts"] == 1, drep["n_clusters_with_field_conflicts"])
    ok("dedupe.arbitration", drep["n_clusters_needing_arbitration"] == 3, drep["n_clusters_needing_arbitration"])
    ok("dedupe.mapping_complete", len(drep["record_to_cluster"]) == 10)
    ok("dedupe.title_collision", len(drep["title_collisions_not_merged"]) == 1, drep["title_collisions_not_merged"])
    clusters = json.loads((work / "records_deduped.json").read_text())
    by_title = {c["cluster_id"]: c["canonical"].get("title") for c in clusters}
    a1 = next(c for c in clusters if c["canonical"].get("doi") == "10.1000/a1")
    ok("dedupe.a1_members", len(a1["members"]) == 2 and a1["needs_human_arbitration"], a1["members"])
    ok("dedupe.a1_year_conflict", any(f["field"] == "year" for f in a1["field_conflicts"]),
       [f["field"] for f in a1["field_conflicts"]])
    g7 = next(c for c in clusters if c["canonical"].get("doi") == "10.1000/g7")
    ok("dedupe.fulltext_merged", g7["has_fulltext"] and len(g7["members"]) == 2, g7["members"])
    review_clusters = [c for c in clusters if (c["canonical"].get("title") or "").lower()
                       == "a review of sustainable concrete materials"]
    ok("dedupe.diff_author_not_merged", len(review_clusters) == 2, len(review_clusters))

    # 3. screen: first pass -> sheet + request for decisions
    write_criteria(work)
    p = run("screen.py", "--work", work, expect=3)
    ok("screen.sheet_created", (work / "screening_sheet.csv").exists()
       and (work / "screening_signals.json").exists())
    sheet = (work / "screening_sheet.csv").read_text(encoding="utf-8")
    ok("screen.sheet_all_clusters", all(c["cluster_id"] in sheet for c in clusters))
    sig = json.loads((work / "screening_signals.json").read_text())
    ok("screen.signals", sig["facets"]["population"]["terms"] == ["concrete"]
       and sig["signals"][a1["cluster_id"]]["population"]["n_hits"] >= 1, sig["facets"].keys())

    # decisions: all clusters
    decisions = decisions_for(by_title)
    ok("selfcheck.decisions_cover_all", len(decisions) == len(clusters), (len(decisions), len(clusters)))
    (work / "screening_decisions.json").write_text(json.dumps(decisions, ensure_ascii=False, indent=2))
    p = run("screen.py", "--work", work)
    screening = json.loads((work / "screening.json").read_text())
    ok("screen.coverage", screening["coverage"] == {
        "n_clusters": 8, "n_screened": 8, "n_include": 3, "n_maybe": 1, "n_exclude": 4,
        "all_records_screened": True}, screening["coverage"])
    ok("screen.validation_ok", screening["validation"]["ok"], screening["validation"]["errors"][:2])
    ranking = json.loads((work / "ranking.json").read_text())
    inc = ranking["included"]
    ok("ranking.n_included", len(inc) == 3, len(inc))
    ok("ranking.order", [x["rank"] for x in inc] == [1, 2, 3], [x["rank"] for x in inc])
    ok("ranking.first_is_fulltext", inc[0]["cluster_id"] == g7["cluster_id"], inc[0]["cluster_id"])
    by_cluster = {x["cluster_id"]: x for x in inc}
    ok("ranking.score_fulltext", abs(by_cluster[g7["cluster_id"]]["score"] - 0.9) < 1e-9,
       by_cluster[g7["cluster_id"]]["score"])
    ok("ranking.score_abstract", abs(by_cluster[a1["cluster_id"]]["score"] - 0.8) < 1e-9,
       by_cluster[a1["cluster_id"]]["score"])
    ok("ranking.strength_fulltext", by_cluster[g7["cluster_id"]]["evidence_strength"] == "strong",
       by_cluster[g7["cluster_id"]]["evidence_strength"])
    ok("ranking.strength_abstract", by_cluster[a1["cluster_id"]]["evidence_strength"] == "medium",
       by_cluster[a1["cluster_id"]]["evidence_strength"])
    ok("ranking.arbitration_flag", by_cluster[a1["cluster_id"]]["needs_human_arbitration"] is True)
    ok("ranking.maybe", len(ranking["maybe"]) == 1, len(ranking["maybe"]))
    ok("ranking.components", set(inc[0]["components"]) == {
        "facet_coverage", "evidence_strength", "metadata_completeness", "design_match", "recency"},
        inc[0]["components"])

    # 4. finalize
    p = run("finalize.py", "--input", inp, "--work", work, "--output", out)
    result = json.loads((out / "result.json").read_text())
    ok("finalize.case_id", result["case_id"] == "SELF-LIT-01")
    ok("finalize.contract_fields", all(f in result for f in [
        "research_questions", "search_plan", "screening", "ranking", "conflicts", "omissions",
        "report", "status"]), sorted(result.keys()))
    ok("finalize.status", result["status"] == "complete", result.get("status"))
    ok("finalize.report", (out / "report.md").exists() and "Ranked included records" in
       (out / "report.md").read_text(encoding="utf-8"))
    ok("finalize.validation", json.loads((out / "validation.json").read_text())["gate"] == "PASS")
    ok("finalize.artifacts", all((out / f).exists() for f in [
        "conflicts.json", "omissions.json", "evidence_log.json", "screening.json", "ranking.json",
        "records_deduped.json", "dedup_report.json", "queries.json", "report.md"]))
    conflicts = json.loads((out / "conflicts.json").read_text())
    kinds = [c["type"] for c in conflicts["conflicts"]]
    ok("conflicts.field_conflict", "field_conflict" in kinds, kinds)
    ok("conflicts.opinion_conflict", "conflicting_supplied_opinions" in kinds, kinds)
    ok("conflicts.fixture_labelled", any(c.get("input_fixture") and c.get("label") == "input_fixture_not_ground_truth"
                                         for c in conflicts["conflicts"]), kinds)
    ok("conflicts.all_unresolved", conflicts["n_unresolved"] == conflicts["n_conflicts"] and conflicts["n_conflicts"] > 0)
    ok("conflicts.opinions_not_truth", all(o["claim"] for c in conflicts["conflicts"]
                                           for o in c.get("opinions", []) if isinstance(o, dict) and "claim" in o))
    omissions = json.loads((out / "omissions.json").read_text())
    ok("omissions.zero_hit", any(z["query_id"] == "S2" and z["database"] == "Crossref"
                                 for z in omissions["zero_hit_queries"]), omissions["zero_hit_queries"])
    ok("omissions.db_without_records", omissions["databases_without_records"] == ["Crossref"],
       omissions["databases_without_records"])
    ok("omissions.metadata_gap", omissions["metadata_gaps"]["counts_missing_raw_records"]["abstract"] == 2,
       omissions["metadata_gaps"])
    ok("omissions.scope", any("no live database" in s for s in omissions["scope_limits"]), omissions["scope_limits"])
    ok("omissions.next_queries", all(q["status"] == "proposed_not_executed" for q in omissions["next_round_queries"]))
    ok("result.scope_statement", "no global recall" in result["scope_statement"], result["scope_statement"])
    ok("result.uncertainty", len(result["uncertainty"]) >= 3, result["uncertainty"])

    # 5. determinism of the whole pipeline
    work2, out2 = root / "work2", root / "out2"
    shutil.copytree(work, work2); out2.mkdir()
    run("ingest.py", "--input", inp, "--work", work2)
    run("dedupe.py", "--work", work2)
    shutil.copyfile(work / "criteria.json", work2 / "criteria.json")
    shutil.copyfile(work / "screening_decisions.json", work2 / "screening_decisions.json")
    run("screen.py", "--work", work2)
    shutil.copyfile(work / "ingest_report.json", work2 / "ingest_report.json")
    shutil.copyfile(out / "input_manifest.json", out2 / "input_manifest.json")
    run("finalize.py", "--input", inp, "--work", work2, "--output", out2)
    ok("determinism.screening", (work / "screening.json").read_bytes() == (work2 / "screening.json").read_bytes())
    ok("determinism.ranking", (work / "ranking.json").read_bytes() == (work2 / "ranking.json").read_bytes())

    # 6. negative: forged quote
    bad = json.loads(json.dumps(decisions))
    bad[a1["cluster_id"]]["evidence"] = [{"quote": "this sentence was never in any supplied record",
                                          "locator": "abstract"}]
    (work / "screening_decisions.json").write_text(json.dumps(bad))
    p = run("screen.py", "--work", work, expect=1)
    s_bad = json.loads((work / "screening.json").read_text())
    ok("negative.forged_quote_rejected", any(e["error"] == "quote_not_found_in_record"
                                             for e in s_bad["validation"]["errors"]),
       s_bad["validation"]["errors"][:3])

    # 7. negative: exclude without reason code
    bad = json.loads(json.dumps(decisions))
    for c_id, d in bad.items():
        if d["decision"] == "exclude":
            bad[c_id]["reason_codes"] = []
            break
    (work / "screening_decisions.json").write_text(json.dumps(bad))
    p = run("screen.py", "--work", work, expect=1)
    s_bad = json.loads((work / "screening.json").read_text())
    ok("negative.exclude_without_reason_rejected", any(e["error"] == "exclude_without_reason_code"
                                                       for e in s_bad["validation"]["errors"]),
       s_bad["validation"]["errors"][:3])

    # 8. negative: missing decision
    bad = json.loads(json.dumps(decisions))
    bad.pop(next(iter(bad)))
    (work / "screening_decisions.json").write_text(json.dumps(bad))
    p = run("screen.py", "--work", work, expect=1)
    s_bad = json.loads((work / "screening.json").read_text())
    ok("negative.missing_decision_rejected", any(e["error"] == "missing_screening_decisions"
                                                  for e in s_bad["validation"]["errors"]),
       s_bad["validation"]["errors"][:3])

    # 9. negative: finalize with invalid decisions fails gate
    (work / "screening_decisions.json").write_text(json.dumps(decisions))
    run("screen.py", "--work", work)
    bad_contract = {"case_id": "SELF-LIT-01", "output_contract": ["nonexistent_field_xyz"]}
    bad_inp = root / "bad_input"
    shutil.copytree(inp, bad_inp)
    (bad_inp / "case.json").write_text(json.dumps(bad_contract))
    out_bad = root / "out_bad"; out_bad.mkdir()
    shutil.copyfile(out / "input_manifest.json", out_bad / "input_manifest.json")
    p = run("finalize.py", "--input", bad_inp, "--work", work, "--output", out_bad, expect=1)
    ok("negative.finalize_missing_field_fails",
       json.loads((out_bad / "validation.json").read_text())["gate"] == "FAIL")

    passed = sum(1 for c in checks if c["ok"])
    print(f"RESULT: {'PASS' if passed == len(checks) else 'FAIL'} ({passed}/{len(checks)} checks)")
    print(json.dumps({"work": str(root), "checks": len(checks), "passed": passed,
                      "failed": [c["name"] for c in checks if not c["ok"]]}, ensure_ascii=False))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
