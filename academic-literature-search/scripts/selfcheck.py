#!/usr/bin/env python3
"""Synthetic end-to-end self-check for the academic literature search skill.

Builds made-up stored results (OpenAlex x2 files, Europe PMC, PubMed, Crossref, a failing
Semantic Scholar response), a query log, a known/seed paper list, a case.json and task.md;
runs read_case -> plan_queries -> search_collect -> rank -> audit -> assemble; checks
dedupe/ranking/coverage/seed recall/contract fields; checks determinism; then runs unit
tests for concept derivation, dedupe thresholds, relevance scoring and web-style parsing.

Nothing here is a platform case.

Usage:
  python3 selfcheck.py --work /tmp/search_check
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import rank as rk  # noqa: E402
import search_collect as sc  # noqa: E402
import read_case as rc  # noqa: E402


def inv(text):
    pos = {}
    for i, w in enumerate(text.split()):
        pos.setdefault(w, []).append(i)
    return pos


CASE = {
    "case_id": "SYNTH-SEARCH-001",
    "task_instruction": "Find the literature on whether supervised exercise reduces blood pressure in older adults "
                        "and what the dose-response is. Return up to 20 ranked candidates with relevance evidence "
                        "and report coverage and gaps.",
    "research_question": "Does supervised exercise reduce blood pressure in older adults, and what is the dose-response?",
    "output_contract": {
        "case_id": "原样保留",
        "candidates": "排序后的候选文献与选择依据",
        "evidence_log": "查询与每条结果的来源记录",
        "query_plan": "多轮检索策略与关键词扩展",
        "coverage_audit": "概念/来源覆盖与遗漏说明",
        "seed_coverage": "关键文献召回",
        "dedup_report": "去重记录",
        "status": "运行状态与局限",
    },
    "concepts": [
        {"label": "exercise", "terms": ["supervised exercise", "exercise training", "physical activity", "walking", "aerobic training"]},
        {"label": "blood pressure", "terms": ["blood pressure", "systolic blood pressure", "hypertension", "BP"]},
        {"label": "older adults", "terms": ["older adults", "elderly", "aged 60", "older people", "seniors"]},
        {"label": "dose-response", "terms": ["dose-response", "dose response", "exercise dose", "dose-response relationship"]},
    ],
    "constraints": {"max_results": 20, "year_from": 2015, "year_to": 2025},
}

TASK_MD = ("Search the literature on supervised exercise, blood pressure and older adults including dose-response. "
           "Rank candidates with relevance evidence. Up to 20 results, years 2015-2025.\n")


def oa(wid, doi, title, year, authors, venue, abstract, cited=10, kind="article"):
    return {"id": f"https://openalex.org/{wid}", "doi": f"https://doi.org/{doi}", "title": title,
            "publication_year": year, "authorships": [{"author": {"display_name": a}} for a in authors],
            "primary_location": {"source": {"display_name": venue}}, "type": kind, "cited_by_count": cited,
            "abstract_inverted_index": inv(abstract) if abstract else None}


OPENALEX_MAIN = {"meta": {"count": 6}, "results": [
    oa("W1001", "10.1000/a1", "Supervised exercise training and blood pressure in older adults: a randomized trial",
       2023, ["Alice Smith", "Bo Lei"], "Journal of Aging and Health",
       "Supervised exercise training lowered blood pressure in older adults in this randomized trial.", 42),
    oa("W1003", "10.1000/a3", "Aerobic training lowers systolic blood pressure in older people: a meta-analysis",
       2021, ["Cara Ng"], "Sports Medicine", "Aerobic training reduces systolic blood pressure in older people.", 50, "review"),
    oa("W1007", "10.1000/a7", "Exercise interventions in older adults: a systematic review",
       2018, ["Wei Chen"], "Ageing Research Reviews",
       "This systematic review summarizes supervised exercise interventions and their effects on blood pressure in older adults.",
       25, "review"),
    oa("W1010", "10.1000/a10", "Sedentary behaviour and cardiometabolic risk in older adults",
       2017, ["Maria Garcia"], "Preventive Medicine", "Sedentary behaviour and cardiometabolic risk.", 20),
    oa("W1011", "10.1000/a11", "Blood pressure response to exercise training in older adults",
       2022, ["Nina Berg"], "Hypertension", "Exercise training lowers blood pressure in older adults.", 33),
    oa("W1099", "10.1000/x1", "Deep learning for protein structure prediction",
       2022, ["Li Wang"], "Nature Methods", "Deep learning predicts protein structures.", 900),
]}
OPENALEX_DR = {"meta": {"count": 1}, "results": [
    oa("W1016", "10.1000/a16", "Dose-response relationship between exercise intensity and blood pressure in older adults",
       2022, ["Omar Haddad"], "Journal of Hypertension",
       "Exercise training showed a dose-response relation with blood pressure in older adults.", 61),
]}
EUROPEPMC = {"resultList": {"result": [
    {"id": "A1", "source": "MED", "pmid": "40000001", "doi": "10.1000/a1",
     "title": "Supervised exercise training and blood pressure in older adults — a randomised trial",
     "authorString": "Smith A, Lei B.", "journalTitle": "Journal of Aging and Health", "pubYear": "2023",
     "pubType": "Journal Article",
     "abstractText": "Supervised exercise training lowered blood pressure in older adults in this randomised trial.",
     "citedByCount": 30, "firstPublicationDate": "2023-04-01"},
    {"id": "A2", "source": "MED", "pmid": "40000002", "doi": "10.1000/a2",
     "title": "Physical activity and hypertension in the elderly: a cohort study",
     "authorString": "Patel R, Kim S.", "journalTitle": "Family Practice", "pubYear": "2019",
     "pubType": "Journal Article",
     "abstractText": "Physical activity was associated with lower blood pressure in older adults.", "citedByCount": 18},
]}}
PUBMED = {"result": {"uids": ["33333333", "40000009", "40000011", "40000012"],
                     "33333333": {"uid": "33333333",
                                  "title": "Aerobic training lowers systolic blood pressure in older people: a meta-analysis.",
                                  "authors": [{"name": "Ng C"}], "pubdate": "2021 May", "source": "Sports Med",
                                  "volume": "51", "pages": "100-120",
                                  "articleids": [{"idtype": "pubmed", "value": "33333333"}], "pubtype": ["Review"]},
                     "40000009": {"uid": "40000009",
                                  "title": "Blood pressure and cognitive decline in older men.",
                                  "authors": [{"name": "Diaz M"}], "pubdate": "2016 Jan", "source": "J Hypertens",
                                  "articleids": [{"idtype": "pubmed", "value": "40000009"}, {"idtype": "doi", "value": "10.1000/a9"}],
                                  "pubtype": ["Journal Article"],
                                  "abstractText": "Blood pressure trajectories and cognitive decline were studied in older adults."},
                     "40000011": {"uid": "40000011", "title": "Blood pressure response to exercise training in older adults.",
                                  "authors": [{"name": "Berg N"}], "pubdate": "2022 Jun", "source": "Hypertension",
                                  "articleids": [{"idtype": "pubmed", "value": "40000011"}], "pubtype": ["Journal Article"]},
                     "40000012": {"uid": "40000012",
                                  "title": "Resistance training and blood pressure in adults aged 60 years and older.",
                                  "authors": [{"name": "Rossi L"}], "pubdate": "2020 Sep", "source": "J Aging Phys Act",
                                  "articleids": [{"idtype": "pubmed", "value": "40000012"}, {"idtype": "doi", "value": "10.1000/a12"}],
                                  "pubtype": ["Journal Article"],
                                  "abstractText": "Resistance exercise training and blood pressure were assessed in older adults."}}}
CROSSREF = {"status": "ok", "message": {"items": [
    {"DOI": "10.1000/a4", "title": ["Walking programmes for blood pressure control in seniors"],
     "author": [{"given": "Hana", "family": "Ito"}], "container-title": ["BMC Geriatrics"],
     "issued": {"date-parts": [[2020, 2, 1]]}, "type": "journal-article",
     "abstract": "Walking programmes reduced blood pressure in seniors."},
    {"DOI": "10.1000/a8", "title": ["Hypertension management in primary care"],
     "author": [{"given": "Paul", "family": "Adams"}], "container-title": ["Lancet"],
     "issued": {"date-parts": [[2017, 1, 1]]}, "type": "journal-article"},
    {"DOI": "10.1000/a13", "title": ["Supervised exercise and blood pressure in older adults"],
     "author": [{"given": "Eva", "family": "Klein"}], "type": "journal-article"},
    {"DOI": "10.1000/x2", "title": ["Machine learning for early cancer detection"],
     "author": [{"given": "Xin", "family": "Wang"}], "issued": {"date-parts": [[2022, 3, 1]]},
     "type": "journal-article"},
]}}
S2_FAIL = {"error": "Too Many Requests", "message": "429 Client Error: rate limit exceeded", "status": 429}
SEEDS = {"known_papers": [
    {"title": "Supervised exercise training and blood pressure in older adults: a randomized trial", "doi": "10.1000/a1", "year": 2023},
    {"title": "Aerobic training lowers systolic blood pressure in older people: a meta-analysis", "year": 2021},
    {"title": "Blood pressure response to exercise training in older adults", "year": 2022},
    {"title": "Exercise and hypertension in older adults: the EXER-HTN trial", "doi": "10.1000/missed", "year": 2024},
]}
QUERIES = [
    {"db": "openalex", "query": "supervised exercise blood pressure older adults", "file": "openalex_results.json", "round": 1},
    {"db": "openalex", "query": "exercise training blood pressure older adults dose-response", "file": "openalex_dose_response.json", "round": 3},
    {"db": "europepmc", "query": "(exercise OR physical activity) AND (blood pressure OR hypertension) AND (older adults OR elderly)", "file": "europepmc_results.json", "round": 2},
    {"db": "pubmed", "query": "exercise training[Title/Abstract] AND blood pressure[Title/Abstract] AND aged 60", "file": "pubmed_results.json", "round": 1},
    {"db": "crossref", "query": "exercise blood pressure older adults", "file": "crossref_results.json", "round": 1},
    {"db": "semantic_scholar", "query": "exercise blood pressure older adults", "file": "semantic_scholar_results.json", "round": 1},
]


def run(cmd):
    r = subprocess.run([sys.executable] + [str(c) for c in cmd], capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="work")
    args = ap.parse_args()
    root = Path(args.work).resolve() / "_selfcheck"
    if root.exists():
        shutil.rmtree(root)
    inp, work, work2, out, out2 = root / "input", root / "work", root / "work2", root / "output", root / "output2"
    for d in (inp, work, work2, out, out2):
        d.mkdir(parents=True, exist_ok=True)
    (inp / "case.json").write_text(json.dumps(CASE, ensure_ascii=False, indent=2), encoding="utf-8")
    (inp / "task.md").write_text(TASK_MD, encoding="utf-8")
    (inp / "openalex_results.json").write_text(json.dumps(OPENALEX_MAIN, ensure_ascii=False), encoding="utf-8")
    (inp / "openalex_dose_response.json").write_text(json.dumps(OPENALEX_DR, ensure_ascii=False), encoding="utf-8")
    (inp / "europepmc_results.json").write_text(json.dumps(EUROPEPMC, ensure_ascii=False), encoding="utf-8")
    (inp / "pubmed_results.json").write_text(json.dumps(PUBMED, ensure_ascii=False), encoding="utf-8")
    (inp / "crossref_results.json").write_text(json.dumps(CROSSREF, ensure_ascii=False), encoding="utf-8")
    (inp / "semantic_scholar_results.json").write_text(json.dumps(S2_FAIL, ensure_ascii=False), encoding="utf-8")
    (inp / "known_key_papers.json").write_text(json.dumps(SEEDS, ensure_ascii=False), encoding="utf-8")
    (inp / "queries.json").write_text(json.dumps(QUERIES, ensure_ascii=False), encoding="utf-8")

    checks = []

    def check(name, cond, detail=""):
        checks.append((name, bool(cond), detail))
        print(("  PASS " if cond else "  FAIL ") + name + (f" — {detail}" if detail and not cond else ""))

    def pipeline(wdir, odir):
        for step in [
            [HERE / "read_case.py", "--input", inp, "--work", wdir],
            [HERE / "plan_queries.py", "--input", inp, "--brief", wdir / "case_brief.json", "--work", wdir],
            [HERE / "search_collect.py", "--input", inp, "--brief", wdir / "case_brief.json", "--work", wdir],
            [HERE / "rank.py", "--brief", wdir / "case_brief.json", "--work", wdir],
            [HERE / "audit.py", "--input", inp, "--brief", wdir / "case_brief.json", "--work", wdir],
            [HERE / "assemble.py", "--input", inp, "--work", wdir, "--output", odir],
        ]:
            rc, so, se = run(step)
            if rc != 0:
                print("FAILED:", " ".join(str(x) for x in step))
                print(so[-3000:], se[-3000:])
                return False
        return True

    print("== pipeline (synthetic stored results + seeds + query log)")
    ok = pipeline(work, out)
    check("pipeline exits 0 at every step", ok)
    if not ok:
        print(f"RESULT: FAIL ({sum(1 for _, c, _ in checks if not c)}/{len(checks)} checks)")
        return 1

    brief = json.loads((work / "case_brief.json").read_text(encoding="utf-8"))
    plan = json.loads((work / "query_plan.json").read_text(encoding="utf-8"))
    ingest = json.loads((work / "ingest_report.json").read_text(encoding="utf-8"))
    ranked = json.loads((work / "ranked.json").read_text(encoding="utf-8"))
    cand_doc = json.loads((work / "candidates.json").read_text(encoding="utf-8"))
    screen = json.loads((work / "screening_decisions.json").read_text(encoding="utf-8"))
    dedup = json.loads((work / "dedupe_report.json").read_text(encoding="utf-8"))
    audit = json.loads((work / "coverage_audit.json").read_text(encoding="utf-8"))
    seed = json.loads((work / "seed_coverage.json").read_text(encoding="utf-8"))
    evidence = json.loads((work / "evidence_log.json").read_text(encoding="utf-8"))
    result = json.loads((out / "result.json").read_text(encoding="utf-8"))
    cands = cand_doc.get("candidates", [])
    by_title = {c.get("title"): c for c in cands}
    all_records = ranked.get("records", [])

    check("case_id + question + constraints discovered",
          brief["case_id"] == "SYNTH-SEARCH-001" and "exercise" in brief["research_question"].lower()
          and brief["constraints"]["year_from"] == 2015 and brief["constraints"]["year_to"] == 2025
          and brief["constraints"]["max_results"] == 20, json.dumps(brief["constraints"]))
    check("4 concepts preserved from case", [c["label"] for c in brief["concepts"]] == ["exercise", "blood pressure", "older adults", "dose-response"])
    check("file classification: results / seeds / query log",
          len(brief["stored_result_files"]) == 6 and len(brief["seed_files"]) == 1 and len(brief["query_files"]) == 1,
          json.dumps({"r": brief["stored_result_files"], "s": brief["seed_files"], "q": brief["query_files"]}))
    check("query plan has 4 rounds and per-db queries with syntax",
          len(plan["rounds"]) == 4 and len(plan["queries"]) >= 8 and
          any(q["db"] == "openalex" and "title_and_abstract.search" in q.get("url", "") for q in plan["queries"]))
    check("query plan expansion includes synonyms/abbreviations and dose-response terms",
          any(c["label"] == "exercise" and "physical activity" in c["terms"] for c in plan["concepts"]) and
          any("dose response" in t or "dose-response" in t for t in plan["concepts"][-1]["terms"]))
    check("stored results parsed: 17 records (7 openalex, 2 epmc, 4 pubmed, 4 crossref)",
          ingest["totals"]["records"] == 17 and ingest["per_db"].get("openalex", {}).get("records") == 7
          and ingest["per_db"].get("europepmc", {}).get("records") == 2
          and ingest["per_db"].get("pubmed", {}).get("records") == 4
          and ingest["per_db"].get("crossref", {}).get("records") == 4, json.dumps(ingest["per_db"]))
    check("failing Semantic Scholar response recorded, not fabricated",
          any(f["db"] == "semantic_scholar" and f["status"] == "error" for f in ingest["files"]))
    check("queries attached per file; dose-response query reaches A16",
          evidence["queries_by_db"].get("openalex") and len(evidence["queries_by_db"]["openalex"]) == 2 and
          any("dose-response" in e.get("query", "") for e in evidence["query_log_entries"]))
    check("17 records -> 14 unique works, 3 duplicates removed (A1/A3/A11)",
          dedup["input_records"] == 17 and dedup["unique_works"] == 14 and dedup["duplicates_removed"] == 3
          and dedup["clusters_by_size"] == {"1": 11, "2": 3}, json.dumps(dedup["clusters_by_size"]))
    check("duplicates merged by DOI/fuzzy with multiple queries",
          dedup["merges_by_identifier"] == 1 and dedup["merges_by_fuzzy"] == 2 and dedup["multi_query_clusters"] == 3,
          f"id={dedup['merges_by_identifier']} fuzzy={dedup['merges_by_fuzzy']} multi={dedup['multi_query_clusters']}")
    a1 = next((r for r in all_records if r.get("doi") == "10.1000/a1"), None)
    check("A1 merged: 2 sources, 2 queries, title variants kept",
          a1 and set(a1["db_sources"]) == {"openalex", "europepmc"} and a1["n_queries"] == 2
          and len(a1["title_variants"]) >= 1 and a1["pmid"] == "40000001", json.dumps({k: a1.get(k) for k in ("db_sources", "n_queries", "pmid")}) if a1 else "")
    a3 = next((r for r in all_records if (r.get("doi") == "10.1000/a3")), None)
    check("A3 merged from openalex + pubmed (no DOI in pubmed) via title/author/year",
          a3 and set(a3["db_sources"]) == {"openalex", "pubmed"} and a3["n_queries"] == 2)
    check("ranking counts: include 8, maybe 4, exclude 2",
          ranked["counts"]["include"] == 8 and ranked["counts"]["maybe"] == 4 and ranked["counts"]["exclude"] == 2,
          json.dumps(ranked["counts"]))
    titles_inc = [c.get("title") for c in cands]
    check("off-topic records excluded",
          not any("protein structure" in (t or "") or "cancer detection" in (t or "") for t in titles_inc))
    check("top candidate includes the dose-response paper",
          any("Dose-response relationship" in (c.get("title") or "") for c in cands[:3]),
          json.dumps([c.get("title") for c in cands[:3]], ensure_ascii=False))
    check("every candidate carries a relevance breakdown and reason",
          all(c.get("relevance", {}).get("score") is not None and c["relevance"].get("reason")
              and c["relevance"].get("matched_concepts") is not None for c in cands))
    check("candidate evidence includes provenance (file + pointer) from at least one source",
          all(any((p or {}).get("file") and (p or {}).get("pointer") for p in c.get("provenance_all", [])) for c in cands))
    check("partial-metadata candidate A13 still included (no year)",
          any("Supervised exercise and blood pressure in older adults" == (c.get("title") or "") for c in cands) and
          any(r.get("doi") == "10.1000/a13" and r["relevance"]["decision"] == "include" for r in all_records))
    check("A7 (review covering 3 concepts only in the abstract) is maybe (below include threshold)",
          any("Exercise interventions in older adults" in (r.get("title") or "") and r["relevance"]["decision"] == "maybe" for r in all_records))
    check("single-concept records (hypertension only / sedentary older adults only) stay maybe, not candidates",
          sum(1 for r in all_records if r["relevance"]["decision"] == "maybe") == 4 and
          any("Hypertension management" in (r.get("title") or "") and r["relevance"]["decision"] == "maybe" for r in all_records) and
          not any("Hypertension management" in (c.get("title") or "") for c in cands))
    check("concept coverage: exercise/blood pressure/older adults 100%, dose-response gap",
          audit["concept_coverage"]["exercise"]["included_pct"] == 100.0 and
          audit["concept_coverage"]["blood pressure"]["included_pct"] == 100.0 and
          audit["concept_coverage"]["older adults"]["included_pct"] == 100.0 and
          audit["concept_coverage"]["dose-response"]["included_pct"] == 12.5 and
          [g["concept"] for g in audit["gaps"]] == ["dose-response"],
          json.dumps(audit["concept_coverage"], ensure_ascii=False)[:400])
    check("query effectiveness: 5 executed queries; dose-response query precision=1",
          len(audit["query_effectiveness"]) == 5 and
          any("dose-response" in q["query"] and q["included"] == 1 and q["precision_proxy"] == 1.0 for q in audit["query_effectiveness"]),
          json.dumps(audit["query_effectiveness"], ensure_ascii=False)[:400])
    check("source coverage: 4 dbs, openalex 7 records / 7 unique",
          set(audit["source_coverage"].keys()) == {"openalex", "europepmc", "pubmed", "crossref"} and
          audit["source_coverage"]["openalex"]["unique"] == 7, json.dumps(audit["source_coverage"]))
    check("metadata gaps: year + abstract missing on 1/8 included",
          audit["metadata_gaps_included"]["year"]["missing"] == 1 and
          audit["metadata_gaps_included"]["abstract"]["missing"] == 1 and
          audit["metadata_gaps_included"]["doi"]["pct_present"] == 100.0, json.dumps(audit["metadata_gaps_included"]))
    check("seed recall 3/4 included, EXER-HTN missed",
          seed["n_seeds"] == 4 and seed["matched_included"] == 3 and seed["missed"] == 1 and
          seed["seed_recall"] == 0.75 and any(r["status"] == "missed" and "EXER-HTN" in r["seed"]["title"] for r in seed["rows"]),
          json.dumps({k: seed.get(k) for k in ("n_seeds", "matched_included", "missed", "seed_recall")}))
    check("next-round suggestions cover gap concept + missed seed",
          any(s.get("gap_concept") == "dose-response" for s in audit["next_round_suggestions"]) and
          any("seed" in s.get("reason", "") for s in audit["next_round_suggestions"]))
    check("result.json has every contract field", all(k in result for k in CASE["output_contract"]),
          json.dumps({k: result.get(k) for k in CASE["output_contract"]}, ensure_ascii=False))
    check("status=partial (failed S2 file) and degraded flag set", result["status"] == "partial" and result["degraded"] is True)
    check("contract fields point to non-empty artifacts",
          all((out / result[k]).exists() and (out / result[k]).stat().st_size > 0
              for k in CASE["output_contract"] if k not in ("case_id", "status")),
          json.dumps({k: result.get(k) for k in CASE["output_contract"]}, ensure_ascii=False))
    check("seed_coverage mapped to seed_coverage.json", result.get("seed_coverage") == "seed_coverage.json")
    allowed = {".md", ".json", ".csv", ".txt"}
    check("all output files are text types", all(p.suffix.lower() in allowed for p in out.rglob("*") if p.is_file()))
    check("candidates.csv written with 8 rows + header",
          (out / "candidates.csv").exists() and len((out / "candidates.csv").read_text(encoding="utf-8").splitlines()) == 9)

    ok2 = pipeline(work2, out2)
    check("second run completes", ok2)
    if ok2:
        same = all((out / n).read_bytes() == (out2 / n).read_bytes() for n in
                   ("candidates.json", "candidates.csv", "ranked.json", "screening_decisions.json", "evidence_log.json",
                    "query_plan.json", "query_expansion.json", "coverage_audit.json", "coverage_audit.md",
                    "seed_coverage.json", "dedupe_report.json", "next_round_queries.json", "search_report.md",
                    "search_strategy.md", "limitations.md", "result.json"))
        check("outputs are deterministic (byte-identical across runs)", same)

    print("== unit tests")
    derived = rc.derive_concepts("Does supervised exercise reduce blood pressure in older adults?")
    labels = [c["label"] for c in derived]
    check("concept derivation keeps phrases, drops question verbs",
          "blood pressure" in labels and "older adults" in labels and not any("reduce" in x for x in labels),
          str(labels))
    derived2 = rc.derive_concepts("What is the effect of exercise on blood pressure?")
    check("concept derivation: exercise vs blood pressure", any("exercise" in x for x in [c["label"] for c in derived2]),
          str([c["label"] for c in derived2]))
    r_web = sc.parse_record({"title": "Exercise and blood pressure in older adults", "url": "https://doi.org/10.1000/web1",
                             "snippet": "A plain web snippet.", "published_date": "2023-05-01"}, "web")
    check("web-style result parsed: DOI from URL, year from date, snippet as abstract",
          r_web["doi"] == "10.1000/web1" and r_web["year"] == 2023 and "snippet" in r_web["abstract"])

    def mk(rid, db, title, doi="", year=2020, author="Smith"):
        return {"rid": rid, "db": db, "title": title, "doi": doi, "pmid": "", "pmcid": "", "arxiv_id": "",
                "openalex_id": "", "s2_id": "", "authors": [{"family": author, "given": "A", "name": "A " + author}],
                "author_names": ["A " + author], "year": year, "venue": "", "type": "article", "abstract": "",
                "keywords": "", "url": "", "cited_by": None, "source_id": doi or rid,
                "provenance": {"file": "t.json", "pointer": "$[0]", "query": "q"}, "missing": []}

    cfg = rk.DEFAULT_CONFIG
    r1 = mk("a:1", "openalex", "Same title for identifier merge", doi="10.9/x", year=2019)
    r2 = mk("b:2", "pubmed", "Different title wording entirely", doi="10.9/x", year=2024)
    cl, edges, review = rk.cluster_records([r1, r2], cfg)
    check("identifier match merges even with different title/year", len(cl) == 1 and len(review) == 0)
    r3 = mk("a:3", "openalex", "Machine learning for early cancer detection", author="Wang", year=2022)
    r4 = mk("b:4", "crossref", "Machine learning for early cancer detection: a review", author="Wang", year=2022)
    cl2, _, rev2 = rk.cluster_records([r3, r4], cfg)
    check("borderline title pair (no id) -> review, not merged", len(cl2) == 2 and len(rev2) == 1,
          f"clusters={len(cl2)} review={len(rev2)}")
    r5 = mk("a:5", "openalex", "Identical title for fuzzy merge test", author="Lee", year=2021)
    r6 = mk("b:6", "crossref", "Identical title for fuzzy merge test", author="Lee", year=2021)
    cl3, edges3, rev3 = rk.cluster_records([r5, r6], cfg)
    check("identical title + author + year auto-merges", len(cl3) == 1 and any(e["kind"] == "fuzzy" for e in edges3))
    r7 = mk("a:7", "openalex", "Unrelated topic about galaxies", author="Lee")
    r8 = mk("b:8", "crossref", "History of medieval trade routes", author="Kim")
    cl4, _, _ = rk.cluster_records([r7, r8], cfg)
    check("unrelated records stay separate", len(cl4) == 2)
    concepts_u = [{"label": "alpha", "terms": ["alpha"]}, {"label": "beta", "terms": ["beta"]}]
    rec_good = mk("g:1", "openalex", "Alpha and beta in a title")
    rec_bad = mk("g:2", "openalex", "Gamma and delta in a title")
    sc_good = rk.score_record(rec_good, concepts_u, {}, cfg)
    sc_bad = rk.score_record(rec_bad, concepts_u, {}, cfg)
    check("score: record with all concepts includes; record with none excludes",
          sc_good["decision"] == "include" and sc_bad["decision"] == "exclude",
          f"good={sc_good['score']}/{sc_good['decision']} bad={sc_bad['score']}/{sc_bad['decision']}")
    check("score breakdown exposes matched/missing concepts and a reason",
          len(sc_good["matched_concepts"]) == 2 and len(sc_bad["missing_concepts"]) == 2 and "score=" in sc_bad["reason"])

    npass = sum(1 for _, c, _ in checks if c)
    nfail = len(checks) - npass
    print(f"\nRESULT: {'PASS' if nfail == 0 else 'FAIL'} ({npass}/{len(checks)} checks)")
    return 0 if nfail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
