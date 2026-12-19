#!/usr/bin/env python3
"""selfcheck.py — end-to-end self-check on a synthetic research-question search case (no hidden data).

Builds a synthetic /input (question + concepts + 3 provided queries with stored results, duplicate
exports, preprint/journal duplicate, an off-topic record, a wrong-timeframe record, a retracted/
fixture record and conflicting findings), runs the whole pipeline, asserts decomposition, term
expansion, query planning, all-record screening, coverage, stopping, conflicts and contract mapping,
then runs negative validation cases and an honest-failure case (empty case).
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

SD = Path(__file__).resolve().parent
sys.path.insert(0, str(SD))
import searchlib as L  # noqa: E402

PASS, FAIL = [], []


def check(name, ok, detail=""):
    (PASS if ok else FAIL).append(name)
    print(("PASS " if ok else "FAIL ") + name + ((" :: " + str(detail)[:240]) if (detail and not ok) else ""))


def build_case(input_dir: Path):
    L.ensure_dir(input_dir)
    r1 = {
        "doi": "10.5555/r1.2021", "title": "Pretraining Graph Neural Networks for Molecular Property Prediction",
        "authors": ["A. Lee", "B. Park"], "year": 2021, "venue": "Journal of Molecular ML",
        "study_type": "benchmark", "sample_size": 1200, "stance": "positive",
        "claim": "GNN pretraining improves molecular property prediction over training from scratch.",
        "abstract": "Pretraining graph neural networks improves molecular property prediction accuracy across "
                    "three benchmarks. We evaluate transfer from self-supervised pretraining on 1200 molecules. "
                    "N = 1200 molecules.",
    }
    r2_dup = {"doi": "10.5555/r1.2021", "title": "Pretraining graph neural networks for molecular property prediction",
              "year": 2021, "venue": "Journal of Molecular ML"}
    r2_pre = {"arxiv_id": "2101.00001",
              "title": "Pretraining Graph Neural Networks for Molecular Property Prediction: A Large-Scale Study",
              "authors": ["A. Lee"], "year": 2022, "venue": "arXiv", "type": "preprint", "stance": "positive",
              "sample_size": 1500,
              "abstract": "We study self-supervised pretraining of graph neural networks for molecular property "
                          "prediction; pretraining improves accuracy. N = 1500 molecules."}
    r3_old = {"doi": "10.5555/r3.2015", "title": "Graph Neural Networks for Molecular Property Prediction",
              "authors": ["I. Novak"], "year": 2015, "venue": "Early ML Workshop", "study_type": "benchmark",
              "abstract": "An early study of graph neural networks for molecular property prediction. N = 300 molecules."}
    r4 = {"doi": "10.5555/r4.2022",
          "title": "Self-Supervised Pretraining of Graph Neural Networks for Molecular Property Prediction",
          "authors": ["B. Chen"], "year": 2022, "venue": "NeurIPS Workshop", "study_type": "benchmark",
          "sample_size": 4500, "stance": "positive",
          "claim": "Self-supervised pretraining improves molecular property prediction by 7% over training from scratch.",
          "abstract": "Self-supervised pretraining of graph neural networks improves molecular property prediction "
                      "by 7% over training from scratch. Mechanism analysis shows atom-level representations "
                      "transfer across tasks. N = 4500 molecules."}
    r5 = {"doi": "10.5555/r5.2023",
          "title": "Pretraining Does Not Improve Molecular Property Prediction Generalization",
          "authors": ["C. Diaz"], "year": 2023, "venue": "Journal of Molecular ML", "study_type": "benchmark",
          "sample_size": 600, "stance": "negative",
          "claim": "No significant improvement from pretraining.",
          "abstract": "Graph neural network pretraining shows no significant improvement in molecular property "
                      "prediction generalization. Our negative result holds across five datasets. N = 600 molecules."}
    r6 = {"doi": "10.5555/r6.2022",
          "title": "Mechanisms of Graph Neural Network Pretraining: Transfer of Atom Representations",
          "authors": ["D. Kim"], "year": 2022, "venue": "ICML Workshop", "study_type": "analysis",
          "sample_size": 900, "stance": "positive",
          "abstract": "We analyze the mechanism of graph neural network pretraining: learned atom-level "
                      "representations transfer across molecular property prediction tasks and explain the gain. "
                      "N = 900 molecules."}
    r7 = {"doi": "10.5555/r7.2020", "title": "A Benchmark of Molecular Property Prediction Datasets",
          "authors": ["E. Ito"], "year": 2020, "venue": "Benchmark Letters", "study_type": "benchmark",
          "abstract": "We benchmark molecular property prediction datasets and evaluation metrics for graph neural "
                      "networks, with recommendations for dataset splits. N = 14 datasets."}
    r8 = {"doi": "10.5555/r8.2023",
          "title": "Limitations of Pretraining in Graph Neural Networks for Molecular Property Prediction",
          "authors": ["E. Wang"], "year": 2023, "venue": "Journal of Molecular ML", "study_type": "benchmark",
          "sample_size": 800, "stance": "negative",
          "abstract": "We report limitations of graph neural network pretraining for molecular property prediction: "
                      "pretraining can fail to generalize and yields no consistent improvement under distribution "
                      "shift. N = 800 molecules."}
    r9_dup = {"doi": "10.5555/r1.2021", "title": "Pretraining Graph Neural Networks for Molecular Property Prediction",
              "year": 2021}
    r10_off = {"doi": "10.5555/r10.2019", "title": "Causal Inference for Epidemiological Cohort Studies",
               "authors": ["F. Gomez"], "year": 2019, "venue": "Epidemiology Journal", "study_type": "cohort",
               "abstract": "We review causal inference methods for confounding adjustment in epidemiological "
                           "cohort studies of cardiovascular disease. N = 12000 participants."}
    r11_fix = {"doi": "10.5555/fixture.op.2024",
               "title": "Opinion: Graph Neural Network Pretraining Does Not Help Molecular Property Prediction",
               "authors": ["G. Anonymous"], "year": 2024, "venue": "Opinion Letters", "study_type": "opinion",
               "stance": "negative", "is_fixture": True,
               "label": "synthetic conflicting opinion (input fixture, not expected answer)",
               "abstract": "This opinion argues that graph neural network pretraining is not worth the cost and "
                           "does not help molecular property prediction."}
    r12 = {"doi": "10.5555/r12.2024",
           "title": "Systematic Review of Pretraining Strategies for Molecular Property Prediction with Graph Neural Networks",
           "authors": ["H. Sato"], "year": 2024, "venue": "Reviews in Molecular ML", "study_type": "systematic review",
           "stance": "mixed",
           "abstract": "We systematically review pretraining strategies for graph neural networks in molecular "
                       "property prediction. Evidence is mixed: most studies report gains from pretraining, while "
                       "several report no significant improvement."}
    case = {
        "case_id": "SYN-SEARCH-01",
        "title": "Synthetic research-question search selfcheck (not a real benchmark case)",
        "research_question": "Does graph neural network (GNN) pretraining improve molecular property prediction "
                             "compared with training from scratch, and what mechanisms explain any gain?",
        "concepts": [
            {"name": "graph neural network", "variants": ["GNN", "graph neural networks"]},
            {"name": "pretraining", "variants": ["pre-training", "self-supervised pretraining"]},
            {"name": "molecular property prediction", "variants": ["molecular property", "property prediction"]},
        ],
        "time_range": {"from": 2018, "to": 2024},
        "databases": ["openalex", "europepmc", "pubmed"],
        "evidence_requirement": "each must-have subquestion needs at least 2 independent included records",
        "known_papers": [{"title": "Pretraining Graph Neural Networks for Molecular Property Prediction",
                          "doi": "10.5555/r1.2021"}],
        "queries": [
            {"query_id": "q1", "query": "graph neural network pretraining molecular property prediction",
             "database": "openalex", "results": [r1, r2_dup, r4, r3_old]},
            {"query_id": "q2", "query": "GNN self-supervised pretraining molecular property",
             "database": "europepmc", "results": [r2_pre, r5, r6, r7, r12]},
            {"query_id": "q3", "query": "graph neural network pretraining limitations negative results",
             "database": "pubmed", "results": [r8, r9_dup, r10_off, r11_fix]},
        ],
        "conflicts": [
            {"conflict_id": "case-c1", "type": "case_provided", "fixture": True,
             "topic": "does GNN pretraining improve molecular property prediction",
             "sides": [{"doi": "10.5555/r1.2021", "stance": "positive"},
                       {"doi": "10.5555/fixture.op.2024", "stance": "negative"}],
             "note": "input fixture illustrating conflicting opinions; not ground truth"},
        ],
        "output_contract": {
            "question_breakdown": "plan/question_breakdown.json",
            "query_plan": "plan/query_plan.json",
            "screening_table": "plan/screening.csv",
            "evidence_map": "plan/evidence.json",
            "coverage": "plan/coverage.json",
            "conflicts": "plan/conflicts.json",
            "report": "plan/report.md",
        },
    }
    L.write_json(input_dir / "case.json", case)
    L.write_text(input_dir / "task.md",
                 "# Synthetic research-question search selfcheck\nPlan queries, screen every record, map evidence to subquestions, and report coverage, conflicts and stopping.\n")


def run(script, *args):
    return subprocess.run([sys.executable, str(SD / script)] + list(args), capture_output=True, text=True)


def pipeline(inp, wdir, odir):
    L.ensure_dir(wdir)
    L.ensure_dir(odir)
    steps = [("probe_env.py", ["--input", str(inp), "--work", str(wdir), "--output", str(odir)]),
             ("read_case.py", ["--input", str(inp), "--work", str(wdir)]),
             ("decompose_question.py", ["--input", str(inp), "--work", str(wdir)]),
             ("collect_results.py", ["--input", str(inp), "--work", str(wdir)]),
             ("screen_records.py", ["--work", str(wdir)]),
             ("assess_results.py", ["--input", str(inp), "--work", str(wdir)]),
             ("assemble_outputs.py", ["--input", str(inp), "--work", str(wdir), "--output", str(odir)]),
             ("validate_output.py", ["--input", str(inp), "--work", str(wdir), "--output", str(odir)])]
    for script, extra in steps:
        r = run(script, *extra)
        line = (r.stdout.strip().splitlines() or ["(no output)"])[-1]
        print("  [%s] %s" % (script, line))
        if r.returncode != 0 and script != "validate_output.py":
            print(r.stdout[-1500:])
            print(r.stderr[-1500:])
            return script, r
        if script == "validate_output.py":
            return script, r
    return "done", None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="work")
    a = ap.parse_args()
    base = Path(a.work) / "_selfcheck"
    if base.exists():
        shutil.rmtree(base)
    inp, wdir, odir = base / "input", base / "work", base / "output"
    build_case(inp)
    script, r = pipeline(inp, wdir, odir)
    if script != "validate_output.py" or r is None:
        check("pipeline_completed", False, "aborted at " + str(script))
        print("RESULT: FAIL (pipeline aborted)")
        return 1
    check("validator_pass", r.returncode == 0, r.stdout[-600:])

    rq = L.read_json(odir / "research_question.json") or {}
    terms = L.read_json(odir / "term_expansion.json") or {}
    qp = L.read_json(odir / "query_plan.json") or {}
    recs_doc = L.read_json(odir / "records.json") or {}
    scr = L.read_json(odir / "screening.json") or {}
    ev = L.read_json(odir / "evidence.json") or {}
    cov = L.read_json(odir / "coverage.json") or {}
    stop = L.read_json(odir / "stopping.json") or {}
    cf = L.read_json(odir / "conflicts.json") or {}
    res = L.read_json(odir / "result.json") or {}
    report = (odir / "search_report.md").read_text(encoding="utf-8")
    records = scr.get("records") or []
    by_title = {r.get("title"): r for r in records}
    rq_subs = rq.get("subquestions") or []
    facets = {s["facet"] for s in rq_subs}
    queries = qp.get("queries") or []
    perf = {q["query_id"]: q for q in queries}

    check("status_ok", res.get("status") == "ok", res.get("status"))
    check("subquestions_derived", len(rq_subs) >= 4 and {"core", "mechanism", "counter"} <= facets, facets)
    check("constraints_time_range", (rq.get("constraints") or {}).get("year_from") == 2018
          and (rq.get("constraints") or {}).get("year_to") == 2024, rq.get("constraints"))
    check("concepts_and_terms", len(terms.get("concepts") or []) == 3 and terms.get("n_terms", 0) >= 9
          and any(v["term"] == "GNN" and v["verified"] for c in terms["concepts"] for v in c["variants"]),
          terms.get("n_terms"))
    check("provided_queries_preserved", {q["query_id"] for q in queries if q.get("provided")} == {"q1", "q2", "q3"}
          and all(q.get("mapping_basis") in ("declared", "lexical", "default_core") for q in queries if q.get("provided")),
          [(q["query_id"], q.get("mapping_basis")) for q in queries if q.get("provided")])
    check("planned_queries_exist", any(not q.get("provided") for q in queries) and len(queries) <= 24, len(queries))
    check("query_performance", perf["q1"].get("unique_records") == 3 and perf["q2"].get("unique_records") == 5
          and perf["q3"].get("unique_records") == 4 and perf["q2"].get("precision") == 1.0,
          {k: (v.get("unique_records"), v.get("precision")) for k, v in perf.items() if k.startswith("q")})

    check("records_unique_10", scr.get("counts", {}).get("total_records") == 10 and len(recs_doc.get("records") or []) == 10,
          scr.get("counts"))
    check("screening_counts", scr.get("counts", {}).get("include") == 8 and scr.get("counts", {}).get("exclude") == 2
          and scr.get("counts", {}).get("maybe") == 0, scr.get("counts"))
    check("all_records_have_reasons", all(r.get("reasons") for r in records) and all(r.get("decision") for r in records))
    check("include_have_evidence", all(r.get("matched_terms") and r.get("subquestions") and r.get("provenance")
                                       for r in records if r["decision"] == "include"))
    r10 = by_title.get("Causal Inference for Epidemiological Cohort Studies", {})
    check("offtopic_excluded", r10.get("decision") == "exclude" and r10.get("decision_code") == "off_topic", r10.get("decision_code"))
    r3 = by_title.get("Graph Neural Networks for Molecular Property Prediction", {})
    check("wrong_timeframe_excluded", r3.get("decision") == "exclude" and r3.get("decision_code") == "wrong_timeframe",
          r3.get("decision_code"))
    r1 = next((r for r in records if "10.5555/r1.2021" in (r.get("ids") or {}).get("doi", [])), {})
    check("duplicate_exports_merged", r1.get("decision") == "include" and "duplicate_exports" in (r1.get("flags") or [])
          and len(r1.get("raw_ids") or []) >= 3 and r1.get("query_ids"), (r1.get("raw_ids"), r1.get("query_ids")))
    check("duplicate_report_present", len(scr.get("duplicates") or []) >= 2, len(scr.get("duplicates") or []))
    r11 = next((r for r in records if "Opinion:" in (r.get("title") or "")), {})
    check("fixture_flagged_not_dropped", r11.get("fixture") is True and "input_fixture" in (r11.get("flags") or [])
          and r11.get("decision") == "include", (r11.get("decision"), r11.get("flags")))
    r6 = by_title.get("Mechanisms of Graph Neural Network Pretraining: Transfer of Atom Representations", {})
    check("mechanism_record_mapped", "S2" in (r6.get("subquestions") or []) or any(
        s.get("facet") == "mechanism" for s in rq_subs if s["subquestion_id"] in (r6.get("subquestions") or [])),
        r6.get("subquestions"))

    check("conflicts_detected", cf.get("n_conflicts", 0) >= 2, cf.get("n_conflicts"))
    check("fixture_conflict_flagged", any(c.get("fixture") for c in cf.get("conflicts", [])),
          [(c.get("conflict_id"), c.get("fixture")) for c in cf.get("conflicts", [])])
    check("conflicts_unresolved_with_locators", all(c.get("status") == "unresolved" and
          c["sides"]["a"].get("locator", {}).get("file") and c["sides"]["b"].get("locator", {}).get("file")
          for c in cf.get("conflicts", [])))
    check("conflict_sides_have_records", all(c["sides"]["a"].get("record_id") and c["sides"]["b"].get("record_id")
                                             for c in cf.get("conflicts", [])))

    check("coverage_all_covered", cov.get("totals", {}).get("covered") == len(rq_subs) and
          cov.get("totals", {}).get("gap") == 0, cov.get("totals"))
    core = next((c for c in cov.get("subquestions", []) if c.get("facet") == "core"), {})
    check("core_has_enough_records", core.get("included", 0) >= 2 and core.get("satisfied") is True, core.get("included"))
    counter = next((c for c in cov.get("subquestions", []) if c.get("facet") == "counter"), {})
    check("counter_evidence_present", counter.get("counter_evidence", 0) >= 1, counter.get("counter_evidence"))
    check("stopping_global_human_review", (stop.get("global") or {}).get("decision") == "stop_with_human_review"
          and (stop.get("global") or {}).get("human_review_required") is True, stop.get("global"))
    check("stopping_core_conflict_escalated", any(s["subquestion_id"] == core.get("subquestion_id") and
          s["decision"] == "escalate_conflict_review" for s in stop.get("subquestions", [])),
          [(s["subquestion_id"], s["decision"]) for s in stop.get("subquestions", [])])
    check("stopping_has_iterations", len(stop.get("iterations") or []) >= 1, stop.get("iterations"))
    check("evidence_matches_coverage", len(ev.get("subquestions") or []) == len(rq_subs) and
          all(e.get("included") is not None for e in ev.get("subquestions") or []))
    check("known_paper_tracked", any(k.get("status") == "include" and k.get("record_id") for k in ev.get("known_papers") or []),
          ev.get("known_papers"))

    check("contract_fields_mapped", res.get("question_breakdown") == "plan/question_breakdown.json"
          and res.get("query_plan") == "plan/query_plan.json"
          and res.get("screening_table") == "plan/screening.csv"
          and res.get("evidence_map") == "plan/evidence.json"
          and res.get("coverage") == "plan/coverage.json"
          and res.get("conflicts") == "plan/conflicts.json"
          and res.get("report") == "plan/report.md",
          {k: res.get(k) for k in ("question_breakdown", "query_plan", "screening_table", "evidence_map",
                                   "coverage", "conflicts", "report")})
    check("contract_files_exist", all((odir / p).exists() for p in
          ("plan/question_breakdown.json", "plan/query_plan.json", "plan/screening.csv", "plan/evidence.json",
           "plan/coverage.json", "plan/conflicts.json", "plan/report.md")))
    check("report_sections", all(k in report for k in ("问题拆解", "术语扩展", "全记录筛选", "冲突", "停止", "缺口", "限制",
                                                       "总 10 条记录")))
    check("screening_csv_rows", len((odir / "screening.csv").read_text(encoding="utf-8").strip().splitlines()) == 11)

    # determinism: rerun full pipeline in second dir, compare screening decisions + coverage + conflicts
    inp2, w2, o2 = base / "input2", base / "work2", base / "out2"
    shutil.copytree(inp, inp2)
    _, r2 = pipeline(inp2, w2, o2)
    scr2 = L.read_json(o2 / "screening.json") or {}
    cov2 = L.read_json(o2 / "coverage.json") or {}
    cf2 = L.read_json(o2 / "conflicts.json") or {}
    check("deterministic_screening", [(r["record_id"], r["decision"], r["score"], r["subquestions"]) for r in scr["records"]]
          == [(r["record_id"], r["decision"], r["score"], r["subquestions"]) for r in scr2.get("records", [])])
    check("deterministic_coverage_conflicts", json.dumps(cov, sort_keys=True) == json.dumps(cov2, sort_keys=True)
          and json.dumps(cf, sort_keys=True) == json.dumps(cf2, sort_keys=True))
    check("deterministic_validator", r2 is not None and r2.returncode == 0)

    # negative validation cases
    def mutate_and_validate(tag, mutator):
        d = base / ("neg_" + tag)
        if d.exists():
            shutil.rmtree(d)
        shutil.copytree(odir, d)
        mutator(d)
        rr = run("validate_output.py", "--input", str(inp), "--work", str(wdir), "--output", str(d))
        check("negative_" + tag, rr.returncode != 0, rr.stdout[-300:])

    def m_evidence(d):
        s = L.read_json(d / "screening.json")
        for r in s["records"]:
            if r["decision"] == "include":
                r["matched_terms"] = []
                r["concept_hits"] = {}
                break
        L.write_json(d / "screening.json", s)

    def m_query(d):
        q = L.read_json(d / "query_plan.json")
        q["queries"] = [x for x in q["queries"] if x.get("query_id") != "q2"]
        L.write_json(d / "query_plan.json", q)

    def m_coverage(d):
        c = L.read_json(d / "coverage.json")
        c["subquestions"][0]["included"] += 1
        L.write_json(d / "coverage.json", c)

    def m_conflict(d):
        c = L.read_json(d / "conflicts.json")
        c["conflicts"][0]["sides"].pop("b", None)
        L.write_json(d / "conflicts.json", c)

    def m_contract(d):
        r_ = L.read_json(d / "result.json")
        r_.pop("query_plan", None)
        L.write_json(d / "result.json", r_)

    def m_record(d):
        s = L.read_json(d / "screening.json")
        s["records"] = s["records"][:-1]
        L.write_json(d / "screening.json", s)

    for tag, fn in (("include_without_evidence", m_evidence), ("missing_provided_query", m_query),
                    ("coverage_count_mismatch", m_coverage), ("conflict_missing_side", m_conflict),
                    ("missing_contract_field", m_contract), ("record_removed_from_screening", m_record)):
        mutate_and_validate(tag, fn)

    # honest failure: empty case (no question, no records)
    inpe, we, oe = base / "input_empty", base / "work_empty", base / "out_empty"
    L.ensure_dir(inpe)
    L.write_json(inpe / "case.json", {"case_id": "SYN-EMPTY-00", "output_contract": {"report": "report.md"}})
    L.write_text(inpe / "task.md", "# empty case\nNo question and no records.\n")
    _, re_ = pipeline(inpe, we, oe)
    rese = L.read_json(oe / "result.json") or {}
    check("empty_case_status_failed", rese.get("status") == "failed", rese.get("status"))
    check("empty_case_still_validates", re_ is not None and re_.returncode == 0,
          re_.stdout[-400:] if re_ else "no run")

    print("RESULT: %s (%d/%d checks)" % ("PASS" if not FAIL else "FAIL", len(PASS), len(PASS) + len(FAIL)))
    if FAIL:
        print("FAILED: " + ", ".join(FAIL))
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
