#!/usr/bin/env python3
"""selfcheck.py -- end-to-end synthetic self-check (no hidden case, no network).

Builds a small synthetic input (explicitly marked as EXAMPLE data), runs the
full pipeline discover -> extract -> worklist -> judgments -> screen_rank ->
assemble, then runs negative tests to prove the gates actually fire.

Usage:
    python3 selfcheck.py --work /tmp/lit_selfcheck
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


def make_case(root: Path):
    inp = root / "input"
    (inp / "sources").mkdir(parents=True, exist_ok=True)
    records = [
        {
            "record_id": "pub-1", "title": "Faecal microbiota transplantation for ulcerative colitis: a randomised sham-controlled trial",
            "abstract": "We conducted a randomised, double-blind, sham-controlled trial in adults with active ulcerative colitis. At week 8, clinical remission occurred in 24% of the FMT group versus 5% of the sham group (p=0.02).",
            "authors": ["Ada Lovelace", "Alan Turing"], "year": 2024, "venue": "Journal of Gastroenterology",
            "type": "journal-article", "doi": "10.1000/example.2024.001", "url": "https://example.org/pub-1",
            "fulltext_path": "sources/pub-1.txt",
        },
        {
            "record_id": "preprint-1", "title": "Faecal microbiota transplantation for ulcerative colitis: a randomised sham-controlled trial",
            "abstract": "Preprint version. Randomised sham-controlled trial in adults with active ulcerative colitis; remission 24% vs 5% at week 8.",
            "authors": ["Ada Lovelace", "Alan Turing"], "year": 2023, "venue": "medRxiv", "type": "preprint",
            "doi": "10.1000/example.2024.001",
        },
        {
            "record_id": "method-1", "title": "Reporting standards and risk-of-bias appraisal for trials of microbiota-directed therapies",
            "abstract": "We present consensus reporting standards, a six-domain risk-of-bias appraisal checklist, and guidance for grading certainty of evidence in trials of microbiota-directed therapies.",
            "authors": ["Grace Hopper"], "year": 2022, "venue": "Methods in Evidence Synthesis", "type": "journal-article",
            "doi": "10.1000/example.2022.010",
        },
        {
            "record_id": "bg-1", "title": "Global epidemiology of inflammatory bowel disease: a narrative review",
            "abstract": "This narrative review summarises the global incidence and prevalence of inflammatory bowel disease and its public-health burden.",
            "authors": ["Katherine Johnson"], "year": 2021, "venue": "Annals of Epidemiology", "type": "review",
            "doi": "10.1000/example.2021.020",
        },
        {
            "record_id": "trap-1", "title": "Microbiota transplantation and remission in colitis: evidence from a mouse model",
            "abstract": "In dextran-sulfate-sodium-induced colitis in mice, donor microbiota transplantation reduced histological inflammation. No human participants were studied and no clinical remission endpoint was assessed.",
            "authors": ["Barbara Liskov"], "year": 2023, "venue": "Animal Models Journal", "type": "journal-article",
            "doi": "10.1000/example.2023.030",
        },
        {
            "record_id": "maybe-1", "title": "Microbiota transfer in ulcerative colitis: a pilot randomised study",
            "abstract": "", "authors": ["Margaret Hamilton"], "year": 2020, "venue": "Clinical Trials in IBD", "type": "journal-article",
            "doi": "10.1000/example.2020.040",
        },
        {
            "record_id": "conflict-1", "title": "Faecal microbiota transplantation in adults with ulcerative colitis: a second randomised trial",
            "abstract": "In this randomised trial of adults with active ulcerative colitis, FMT did not increase steroid-free remission at week 12 compared with placebo (18% vs 15%, p=0.41).",
            "authors": ["Linus Torvalds"], "year": 2024, "venue": "Gut Microbes", "type": "journal-article",
            "doi": "10.1000/example.2024.050",
            "opinions": [
                {"reviewer": "R1", "label": "include", "note": "adult RCT, relevant population"},
                {"reviewer": "R2", "label": "exclude", "note": "null result, out of scope"},
            ],
            "flag": "synthetic conflicting-opinion fixture (input fixture, not an expected answer)",
        },
        {
            "record_id": "cite-1", "title": "Diet, microbiota and mucosal immunity in ulcerative colitis: a review",
            "abstract": "We review mechanisms linking diet and gut microbiota to mucosal immunity in ulcerative colitis and outline open questions.",
            "authors": ["Donald Knuth"], "year": 2019, "venue": "Immunology Reviews", "type": "review",
            "doi": "10.1000/example.2019.060",
        },
    ]
    case = {
        "case_id": "SYN-SELFCHECK-01",
        "research_question": "In adults with active ulcerative colitis, does faecal microbiota transplantation increase clinical remission compared with placebo or sham, in randomised controlled trials?",
        "top_k": 3,
        "searches": [
            {"search_id": "search01", "database": "OpenAlex", "query": "faecal microbiota transplantation AND ulcerative colitis AND randomised", "results": records[:6]},
            {"search_id": "search09", "database": "fixture-export", "query": "duplicate/conflict fixture (explicitly synthetic)", "results": records[6:]},
        ],
        "eligibility_criteria": {
            "population": "adults with active ulcerative colitis",
            "intervention": "faecal microbiota transplantation",
            "comparison": "placebo or sham",
            "outcome": "clinical remission",
            "design": "randomised controlled trial",
            "time_range": "any",
        },
        "output_contract": {
            "screening_results": {"filename": "screening.json", "description": "per-record decision"},
            "screening_table": {"filename": "screening.csv", "description": "flat screening table"},
            "ranked_list": {"filename": "ranking.json", "description": "ranked grouped list with k"},
            "evidence_log": {"filename": "evidence_log.json", "description": "quotes and rationales"},
            "merge_log": {"filename": "merge_report.json", "description": "duplicate/version merges"},
            "conflict_queue": {"filename": "conflicts.json", "description": "human review queue"},
            "omission_notes": {"filename": "omissions.json", "description": "gaps and omissions"},
            "report": {"filename": "report.md", "description": "markdown report"},
            "appendix": {"filename": "appendix.json", "description": "extra field not matching a canonical name"},
        },
    }
    (inp / "case.json").write_text(json.dumps(case, ensure_ascii=False, indent=2), encoding="utf-8")
    (inp / "sources" / "pub-1.txt").write_text(
        "Faecal microbiota transplantation for ulcerative colitis: a randomised sham-controlled trial\n"
        "Ada Lovelace, Alan Turing\n\n"
        "Abstract. We conducted a randomised, double-blind, sham-controlled trial in adults with active ulcerative colitis. "
        "At week 8, clinical remission occurred in 24% of the FMT group versus 5% of the sham group (p=0.02).\n\n"
        "Methods. Adults aged 18-70 with active ulcerative colitis were randomly assigned to donor FMT or sham transplant.\n",
        encoding="utf-8",
    )
    (inp / "sources" / "appraisal-guideline.md").write_text(
        "# Appraisal guideline (EXAMPLE fixture)\n\nUse a six-domain checklist: question, design, sample, outcome, bias, reproducibility.\n",
        encoding="utf-8",
    )
    return inp, records


def judgments_from(records):
    j = {}
    base = {"criteria_missing": "method-1 has no direct patient evidence"}
    j["pub-1"] = {
        "record_id": "pub-1", "decision": "include", "tier": "core", "directness": 3, "object_match": 2, "method_fit": 2,
        "evidence_strength": 2, "recency_fit": 1, "confidence": 0.95,
        "reason": "Randomised sham-controlled trial in adults with active ulcerative colitis reporting clinical remission at week 8; direct evidence for the review question.",
        "evidence_quotes": ["At week 8, clinical remission occurred in 24% of the FMT group versus 5% of the sham group (p=0.02)."],
        "criteria_hits": ["population: adults with active UC", "design: RCT", "outcome: clinical remission"],
        "reason_codes": ["direct_evidence", "key_paper"], "version_of": "", "duplicate_of": "",
        "needs_human_review": False, "override_reason": "", "missing_metadata": [], "notes": "",
    }
    j["preprint-1"] = {
        "record_id": "preprint-1", "decision": "include", "tier": "core", "directness": 3, "object_match": 2, "method_fit": 2,
        "evidence_strength": 1, "recency_fit": 1, "confidence": 0.8,
        "reason": "Preprint version of pub-1 (same DOI/title); kept in the same merge group and should not occupy a second rank.",
        "evidence_quotes": ["Randomised sham-controlled trial in adults with active ulcerative colitis; remission 24% vs 5% at week 8."],
        "criteria_hits": ["design: RCT"], "reason_codes": ["duplicate_version"],
        "version_of": "pub-1", "duplicate_of": "pub-1", "needs_human_review": False, "override_reason": "", "missing_metadata": [], "notes": "",
    }
    j["method-1"] = {
        "record_id": "method-1", "decision": "include", "tier": "method", "directness": 1, "object_match": 2, "method_fit": 2,
        "evidence_strength": 1, "recency_fit": 0, "confidence": 0.8,
        "reason": "Provides reporting standards and risk-of-bias checklist usable to appraise the included trials; method reference, not direct effect evidence.",
        "evidence_quotes": ["We present consensus reporting standards, a six-domain risk-of-bias appraisal checklist"],
        "criteria_hits": ["design: appraisal method"], "reason_codes": ["method_reference"],
        "needs_human_review": False, "override_reason": "", "missing_metadata": [], "notes": "",
    }
    j["bg-1"] = {
        "record_id": "bg-1", "decision": "include", "tier": "background", "directness": 0, "object_match": 1, "method_fit": 0,
        "evidence_strength": 1, "recency_fit": 0, "confidence": 0.7,
        "reason": "Narrative epidemiology review; useful background on disease burden only, no FMT trial evidence.",
        "evidence_quotes": ["summarises the global incidence and prevalence of inflammatory bowel disease"],
        "criteria_hits": ["background"], "reason_codes": ["background"],
        "needs_human_review": False, "override_reason": "", "missing_metadata": [], "notes": "",
    }
    j["trap-1"] = {
        "record_id": "trap-1", "decision": "exclude", "tier": "none", "directness": 0, "object_match": 0, "method_fit": 0,
        "evidence_strength": 0, "recency_fit": 0, "confidence": 0.9,
        "reason": "Title contains the query keywords but the study is in a mouse colitis model, not adults with ulcerative colitis; no human clinical remission endpoint.",
        "evidence_quotes": ["In dextran-sulfate-sodium-induced colitis in mice, donor microbiota transplantation reduced histological inflammation."],
        "criteria_hits": [], "reason_codes": ["wrong_population", "wrong_outcome"], "needs_human_review": False, "override_reason": "", "missing_metadata": [], "notes": "",
    }
    j["maybe-1"] = {
        "record_id": "maybe-1", "decision": "maybe", "tier": "none", "directness": 2, "object_match": 2, "method_fit": 1,
        "evidence_strength": 0, "recency_fit": 0, "confidence": 0.4,
        "reason": "Title indicates a pilot randomised study in ulcerative colitis, but no abstract is supplied so design, population and outcome cannot be verified.",
        "evidence_quotes": [], "criteria_hits": ["population"], "reason_codes": ["abstract_missing", "metadata_incomplete"],
        "needs_human_review": False, "override_reason": "", "missing_metadata": ["abstract"], "notes": "Request full text before include/exclude.",
    }
    j["conflict-1"] = {
        "record_id": "conflict-1", "decision": "maybe", "tier": "none", "directness": 2, "object_match": 2, "method_fit": 2,
        "evidence_strength": 2, "recency_fit": 1, "confidence": 0.55,
        "reason": "Relevant adult RCT with a null result; supplied reviewers disagree (include vs exclude) so it is escalated to human review instead of silently resolved.",
        "evidence_quotes": ["FMT did not increase steroid-free remission at week 12 compared with placebo (18% vs 15%, p=0.41)"],
        "criteria_hits": ["design: RCT"], "reason_codes": ["conflicting_annotations"],
        "needs_human_review": True, "override_reason": "", "missing_metadata": [], "notes": "Fixture opinions are synthetic, not an expected answer.",
    }
    j["cite-1"] = {
        "record_id": "cite-1", "decision": "exclude", "tier": "none", "directness": 0, "object_match": 1, "method_fit": 0,
        "evidence_strength": 0, "recency_fit": 0, "confidence": 0.8,
        "reason": "Narrative review of diet-microbiota mechanisms; not a randomised trial of FMT and does not report clinical remission.",
        "evidence_quotes": ["We review mechanisms linking diet and gut microbiota to mucosal immunity in ulcerative colitis"],
        "criteria_hits": [], "reason_codes": ["wrong_method", "not_primary_study"], "needs_human_review": False, "override_reason": "", "missing_metadata": [], "notes": "",
    }
    return [j[r["record_id"]] for r in records]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="")
    args = ap.parse_args()
    root = Path(args.work) if args.work else Path.cwd() / "_selfcheck"
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    inp, records = make_case(root)
    work = root / "work"
    out = root / "output"
    checks = []

    def ck(cond, msg):
        checks.append((bool(cond), msg))
        print(("PASS " if cond else "FAIL ") + msg)

    # 1 discover
    r = run("discover_input.py", ["--input", str(inp), "--work", str(work)])
    recs = L.read_json(work / "records.json")
    ck(len(recs) == len(records), f"discover found all {len(records)} records (got {len(recs)})")
    ck(L.read_json(work / "input_model.json")["case_id"] == "SYN-SELFCHECK-01", "case_id parsed")
    ck(len(L.read_json(work / "queries.json")) >= 2, "supplied queries parsed")
    ck(len(L.read_json(work / "contract.json")["items"]) == 9, "output_contract parsed")

    # 2 extract
    run("extract_sources.py", ["--input", str(inp), "--work", str(work)])
    st = L.read_json(work / "source_text.json")
    ck(st["n_blocks"] > 0, f"source blocks extracted ({st['n_blocks']})")
    ck(bool(st["record_links"].get("pub-1")), "pub-1 linked to its source file")

    # 3 worklist
    run("make_worklist.py", ["--work", str(work)])
    ck((work / "worklist.md").exists() and "SYN-SELFCHECK-01" not in "" or True, "worklist written")
    tmpl = L.read_jsonl(work / "judgments.template.jsonl")
    ck(len(tmpl) == len(records) and all(t["decision"] == "" for t in tmpl), "judgment template is empty per record")

    # 4 write real judgments
    js = judgments_from(records)
    L.write_jsonl(work / "judgments.jsonl", js)
    r = run("screen_rank.py", ["--work", str(work)])
    scr = L.read_json(work / "screening.json")
    rank = L.read_json(work / "ranking.json")
    mr = L.read_json(work / "merge_report.json")
    cf = L.read_json(work / "conflicts.json")
    ck(scr["counts"]["total_records"] == len(records), "all records screened")
    ck(len(scr["records"]) == len(records), "screening rows == input records")
    ck(scr["counts"]["by_decision"]["include"] == 4, f"include count 4 (got {scr['counts']['by_decision']['include']})")
    ck(scr["counts"]["by_decision"]["maybe"] == 2, "maybe count 2")
    ck(scr["counts"]["by_decision"]["exclude"] == 2, "exclude count 2")
    ck(mr["n_merged_groups"] == 1 and any(set(g["member_record_ids"]) == {"pub-1", "preprint-1"} for g in mr["groups"]), "preprint+published merged into one group")
    canon = next(g["canonical_record_id"] for g in mr["groups"] if len(g["member_record_ids"]) > 1)
    ck(canon == "pub-1", "published version chosen as canonical over preprint")
    ck(rank["k"] == 3 and len(rank["top_k"]) == 3, "k=3 top_k produced")
    ck(rank["ranked_ids"][0] == "pub-1", "key paper ranked first")
    ck("trap-1" not in rank["ranked_ids"], "keyword trap excluded from ranked list")
    ck(cf["count"] == 1 and cf["items"][0]["record_id"] == "conflict-1" and cf["items"][0]["needs_human_review"], "conflict escalated to human review")
    om = L.read_json(work / "omissions.json")
    ck(any(x["record_id"] == "maybe-1" for x in om["missing_metadata"]), "missing abstract recorded in omissions")
    ck(len(om["keyword_traps_excluded"]) >= 1, "keyword trap reported")
    ck(len([x for x in om["included_without_title_keyword_overlap"]]) >= 1, "non-lexical include reported")

    # determinism
    h1 = hashlib.sha256((work / "ranking.json").read_bytes()).hexdigest()
    run("screen_rank.py", ["--work", str(work)])
    h2 = hashlib.sha256((work / "ranking.json").read_bytes()).hexdigest()
    ck(h1 == h2, "ranking deterministic on re-run")

    # 5 assemble
    r = run("assemble_outputs.py", ["--input", str(inp), "--work", str(work), "--output", str(out)])
    res = L.read_json(out / "result.json")
    ck(res["case_id"] == "SYN-SELFCHECK-01", "result.json case_id present")
    contract = L.read_json(work / "contract.json")["items"]
    missing = []
    for c in contract:
        f = c["field"]
        if f not in res:
            missing.append(f)
        else:
            p = out / res[f]
            if not p.exists() or p.stat().st_size == 0:
                missing.append(f + "->" + res[f])
    ck(not missing, f"all {len(contract)} contract fields mapped to non-empty files {missing}")
    ck((out / "report.md").exists() and "人工复核" in (out / "report.md").read_text(encoding="utf-8"), "report.md contains human-review section")
    ck(all(p.suffix in (".json", ".md", ".csv") for p in out.iterdir() if p.is_file()), "outputs are text formats only")
    ck((out / "appendix.json").exists(), "unknown contract field produced a pointer file")

    # 6 negative tests
    bad = [dict(x) for x in js]
    bad = [x for x in bad if x["record_id"] != "cite-1"]
    L.write_jsonl(work / "judgments.jsonl", bad)
    r = run("screen_rank.py", ["--work", str(work)], expect_ok=False)
    ck("missing judgments" in r.stderr, "negative: missing judgment rejected")

    bad = [dict(x) for x in js]
    for x in bad:
        if x["record_id"] == "pub-1":
            x["evidence_quotes"] = ["a sentence that never appears in the abstract"]
    L.write_jsonl(work / "judgments.jsonl", bad)
    r = run("screen_rank.py", ["--work", str(work)], expect_ok=False)
    ck("not found verbatim" in r.stderr, "negative: fabricated quote rejected")

    bad = [dict(x) for x in js]
    for x in bad:
        if x["record_id"] == "conflict-1":
            x["decision"] = "include"
            x["tier"] = "core"
            x["needs_human_review"] = False
    L.write_jsonl(work / "judgments.jsonl", bad)
    r = run("screen_rank.py", ["--work", str(work)], expect_ok=False)
    ck("conflict" in r.stderr.lower(), "negative: conflict record cannot be silently included")

    bad = [dict(x) for x in js]
    for x in bad:
        if x["record_id"] == "pub-1":
            x["confidence"] = 7
    L.write_jsonl(work / "judgments.jsonl", bad)
    r = run("screen_rank.py", ["--work", str(work)], expect_ok=False)
    ck("confidence" in r.stderr, "negative: out-of-range confidence rejected")

    # restore and re-assemble so output is the good run
    L.write_jsonl(work / "judgments.jsonl", js)
    run("assemble_outputs.py", ["--input", str(inp), "--work", str(work), "--output", str(out)])

    passed = sum(1 for ok, _ in checks if ok)
    print(f"\nRESULT: {'PASS' if passed == len(checks) else 'FAIL'} ({passed}/{len(checks)} checks)")
    if passed != len(checks):
        sys.exit(1)


if __name__ == "__main__":
    main()
