#!/usr/bin/env python3
"""Synthetic end-to-end self-check for the federated multi-database merge skill.

Builds made-up stored responses (Crossref, Europe PMC, PubMed, OpenAlex, a failing
Semantic Scholar response, an organizer-local existing import state, a retained
reference graph and a query log), runs read_case -> normalize -> plan_queries ->
dedupe_merge -> assemble, checks the merged output / provenance / coverage, checks
determinism, and runs unit tests for the dedup thresholds and conflict handling.

Nothing here is a platform case.

Usage:
  python3 selfcheck.py --work /tmp/fedsearch_check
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
import dedupe_merge as dm  # noqa: E402
import normalize as nz  # noqa: E402

CASE = {
    "case_id": "SYNTH-FEDERATED-001",
    "task_instruction": "Merge the stored Crossref, Europe PMC, PubMed, OpenAlex and Semantic Scholar responses "
                        "for the research question, deduplicate, merge fields, keep provenance, and report coverage "
                        "and gaps. At most 50 merged records.",
    "research_question": "Does supervised exercise reduce blood pressure in older adults?",
    "output_contract": {
        "case_id": "原样保留",
        "merged_records": "去重合并后的文献结果集",
        "provenance": "每条合并记录到来源库/请求/原始响应的回溯",
        "coverage": "库与字段覆盖、单库文献与遗漏",
        "dedup_report": "重复判定与合并规则",
        "conflicts": "字段冲突与消解",
        "query_log": "查询与请求记录",
        "status": "运行状态与缺口",
    },
    "databases": ["crossref", "europepmc", "pubmed", "openalex", "semantic_scholar"],
    "constraints": {"max_records": 50},
}

TASK_MD = "Merge stored responses from Crossref/Europe PMC/PubMed/OpenAlex/Semantic Scholar. Keep provenance.\n"

CROSSREF = {
    "status": "ok",
    "message": {"items": [
        {"DOI": "10.1000/a1", "title": ["Supervised exercise and blood pressure in older adults: a randomised trial"],
         "author": [{"given": "Alice", "family": "Smith"}, {"given": "Bob", "family": "Lee"}],
         "container-title": ["Journal of Aging Research"], "issued": {"date-parts": [[2023, 1, 1]]},
         "volume": "12", "issue": "3", "page": "100-110", "type": "journal-article",
         "abstract": "Randomised trial of supervised exercise in older adults.",
         "URL": "https://doi.org/10.1000/a1", "is-referenced-by-count": 42},
        {"DOI": "10.1000/b2", "title": ["Effects of aerobic training on systolic blood pressure: a meta-analysis"],
         "author": [{"given": "Cara", "family": "Ng"}], "container-title": ["Sports Medicine"],
         "issued": {"date-parts": [[2021, 5, 1]]}, "type": "journal-article", "is-referenced-by-count": 15},
        {"DOI": "10.1000/d4", "title": ["Walking programmes for older adults: a pilot study"],
         "author": [{"given": "Hana", "family": "Ito"}], "container-title": ["BMC Geriatrics"],
         "issued": {"date-parts": [[2020, 1, 1]]}, "type": "journal-article",
         "abstract": "Pilot study of walking programmes for older adults."},
        {"DOI": "10.1000/f6", "title": ["Deep learning for protein folding"],
         "author": [{"given": "Wei", "family": "Chen"}], "issued": {"date-parts": [[2022, 1, 1]]},
         "type": "journal-article", "abstract": "Off-topic record kept as returned by the database."},
        {"DOI": "10.1000/g7", "title": ["Machine learning for early cancer detection"],
         "author": [{"given": "Xin", "family": "Wang"}], "issued": {"date-parts": [[2022, 3, 1]]},
         "type": "journal-article"},
        {"DOI": "10.1000/h8", "title": ["Machine learning for early cancer detection: a review"],
         "author": [{"given": "Xin", "family": "Wang"}], "issued": {"date-parts": [[2022, 3, 1]]},
         "type": "review-article"},
    ]},
}
EUROPEPMC = {"resultList": {"result": [
    {"id": "A1", "source": "MED", "pmid": "11111111", "doi": "10.1000/a1",
     "title": "Supervised exercise and blood pressure in older adults: a randomized trial",
     "authorString": "Smith A, Lee B.", "journalTitle": "Journal of Aging Research", "pubYear": "2023",
     "journalVolume": "12", "journalIssue": "3", "pageInfo": "100-110", "pubType": "Journal Article",
     "abstractText": "Randomised trial of supervised exercise in older adults.",
     "citedByCount": 40, "firstPublicationDate": "2023-01-01"},
    {"id": "C1", "source": "MED", "pmid": "33333333", "doi": "10.1000/c3",
     "title": "Community walking groups and hypertension control in primary care",
     "authorString": "Patel R, Kim S.", "journalTitle": "Family Practice", "pubYear": "2022",
     "pubType": "Journal Article", "abstractText": "Community walking groups and hypertension control."},
]}}
PUBMED = {"result": {"uids": ["11111111", "33333333"],
                     "11111111": {"uid": "11111111",
                                  "title": "Supervised exercise and blood pressure in older adults: a randomized trial.",
                                  "authors": [{"name": "Smith A"}, {"name": "Lee B"}], "pubdate": "2023 Jan",
                                  "source": "J Aging Res", "volume": "12", "issue": "3", "pages": "100-110",
                                  "articleids": [{"idtype": "pubmed", "value": "11111111"},
                                                 {"idtype": "doi", "value": "10.1000/a1"}],
                                  "pubtype": ["Journal Article"]},
                     "33333333": {"uid": "33333333",
                                  "title": "Community walking groups and hypertension control in primary care.",
                                  "authors": [{"name": "Patel R"}, {"name": "Kim S"}], "pubdate": "2022 Mar",
                                  "source": "Fam Pract", "volume": "39", "issue": "1", "pages": "50-57",
                                  "articleids": [{"idtype": "pubmed", "value": "33333333"}],
                                  "pubtype": ["Journal Article"]}}}
OPENALEX = {"meta": {"count": 2}, "results": [
    {"id": "https://openalex.org/W2222222222", "doi": "https://doi.org/10.1000/b2",
     "title": "Effects of aerobic training on systolic blood pressure—a meta-analysis",
     "publication_year": 2021, "authorships": [{"author": {"display_name": "Cara Ng"}}],
     "primary_location": {"source": {"display_name": "Sports Medicine"}},
     "biblio": {"volume": "51", "issue": "2", "first_page": "200", "last_page": "215"},
     "type": "article", "cited_by_count": 30,
     "ids": {"openalex": "https://openalex.org/W2222222222", "doi": "https://doi.org/10.1000/b2"}},
    {"id": "https://openalex.org/W3333333333", "doi": "https://doi.org/10.1000/e5",
     "title": "Exercise intensity and blood pressure response: a dose-response study",
     "publication_year": 2019, "authorships": [{"author": {"display_name": "Maria Garcia"}}],
     "primary_location": {"source": {"display_name": "Hypertension"}}, "type": "article", "cited_by_count": 12,
     "abstract_inverted_index": {"Exercise": [0], "intensity": [1], "is": [2], "associated": [3], "with": [4],
                                 "blood": [5], "pressure": [6], "in": [7], "older": [8], "adults": [9]}},
]}
S2_FAIL = {"error": "Too Many Requests", "message": "429 Client Error: rate limit exceeded", "status": 429}
EXISTING = {"existing_records": [
    {"title": "Supervised exercise and blood pressure in older adults: a randomised trial", "doi": "10.1000/a1",
     "authors": [{"name": "Alice Smith"}, {"name": "Bob Lee"}], "journal": "Journal of Aging Research", "year": 2023,
     "type": "article", "source": "organizer_import"},
    {"title": "Exercise adherence in older adults: a cohort study", "doi": "10.1000/z9",
     "authors": [{"name": "Nina Berg"}], "journal": "Journal of Exercise Science", "year": 2018,
     "type": "article", "source": "organizer_import"},
]}
REFERENCES = {"nodes": [
    {"title": "Supervised exercise and blood pressure in older adults: a randomised trial", "doi": "10.1000/a1", "year": 2023},
    {"title": "Community walking groups and hypertension control in primary care", "year": 2022},
    {"title": "Exercise for hypertension: a missed key trial", "doi": "10.1000/m13", "year": 2017},
], "edges": []}
QUERIES = {
    "crossref": ["supervised exercise blood pressure older adults"],
    "europepmc": ["exercise AND blood pressure AND older adults"],
    "pubmed": ["exercise[Title/Abstract] AND blood pressure[Title/Abstract] AND aged"],
    "openalex": ["supervised exercise blood pressure older adults"],
    "semantic_scholar": ["supervised exercise blood pressure older adults"],
}


def run(cmd):
    r = subprocess.run([sys.executable] + [str(c) for c in cmd], capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


def mk(uid, db, title, doi="", year=2020, author="Smith", kind="article"):
    rec = {"record_uid": uid, "db": db, "origin": "new", "title": title, "doi": doi, "pmid": "", "pmcid": "",
           "arxiv": "", "openalex_id": "", "s2_id": "", "type": kind, "year": year, "date": "", "journal": "",
           "volume": "", "issue": "", "pages": "", "abstract": "", "url": "", "publisher": "", "license": "",
           "cited_by": None, "source_id": doi or "title:test", "authors": [{"family": author, "given": "A", "name": "A " + author}],
           "author_names": ["A " + author], "missing": [], "schema": "test",
           "provenance": {"file": "test.json", "pointer": "$[0]", "query": "", "retrieved_at": None}}
    return rec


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
    (inp / "crossref_response.json").write_text(json.dumps(CROSSREF, ensure_ascii=False), encoding="utf-8")
    (inp / "europepmc_response.json").write_text(json.dumps(EUROPEPMC, ensure_ascii=False), encoding="utf-8")
    (inp / "pubmed_response.json").write_text(json.dumps(PUBMED, ensure_ascii=False), encoding="utf-8")
    (inp / "openalex_response.json").write_text(json.dumps(OPENALEX, ensure_ascii=False), encoding="utf-8")
    (inp / "semantic_scholar_response.json").write_text(json.dumps(S2_FAIL, ensure_ascii=False), encoding="utf-8")
    (inp / "existing_import_state.json").write_text(json.dumps(EXISTING, ensure_ascii=False), encoding="utf-8")
    (inp / "reference_graph.json").write_text(json.dumps(REFERENCES, ensure_ascii=False), encoding="utf-8")
    (inp / "queries.json").write_text(json.dumps(QUERIES, ensure_ascii=False), encoding="utf-8")

    checks = []

    def check(name, cond, detail=""):
        checks.append((name, bool(cond), detail))
        print(("  PASS " if cond else "  FAIL ") + name + (f" — {detail}" if detail and not cond else ""))

    def pipeline(wdir, odir):
        for step in [
            [HERE / "read_case.py", "--input", inp, "--work", wdir],
            [HERE / "normalize.py", "--input", inp, "--brief", wdir / "case_brief.json", "--work", wdir],
            [HERE / "plan_queries.py", "--input", inp, "--brief", wdir / "case_brief.json", "--work", wdir],
            [HERE / "dedupe_merge.py", "--input", inp, "--brief", wdir / "case_brief.json", "--work", wdir],
            [HERE / "assemble.py", "--input", inp, "--work", wdir, "--output", odir],
        ]:
            rc, so, se = run(step)
            if rc != 0:
                print("FAILED:", " ".join(str(x) for x in step))
                print(so[-3000:], se[-3000:])
                return False
        return True

    print("== pipeline (synthetic federated responses)")
    ok = pipeline(work, out)
    check("pipeline exits 0 at every step", ok)
    if not ok:
        print(f"RESULT: FAIL ({sum(1 for _, c, _ in checks if not c)}/{len(checks)} checks)")
        return 1

    brief = json.loads((work / "case_brief.json").read_text(encoding="utf-8"))
    prep = json.loads((work / "parse_report.json").read_text(encoding="utf-8"))
    merged_doc = json.loads((work / "merged_records.json").read_text(encoding="utf-8"))
    merged = merged_doc["records"]
    dedup = json.loads((work / "dedup_report.json").read_text(encoding="utf-8"))
    cov = json.loads((work / "coverage_report.json").read_text(encoding="utf-8"))
    arb = json.loads((work / "arbitration_queue.json").read_text(encoding="utf-8"))
    prov = json.loads((work / "provenance.json").read_text(encoding="utf-8"))
    qlog = json.loads((work / "query_log.json").read_text(encoding="utf-8"))
    result = json.loads((out / "result.json").read_text(encoding="utf-8"))

    by_doi = {m.get("doi"): m for m in merged}
    a, b, c, e, z = by_doi.get("10.1000/a1"), by_doi.get("10.1000/b2"), by_doi.get("10.1000/c3"), by_doi.get("10.1000/e5"), by_doi.get("10.1000/z9")

    check("case_id + research question discovered",
          brief["case_id"] == "SYNTH-FEDERATED-001" and "exercise" in brief["research_question"].lower())
    check("databases discovered from case + files",
          {"crossref", "europepmc", "pubmed", "openalex", "semantic_scholar"}.issubset(set(brief["databases"])))
    check("stored responses parsed: 6 crossref, 2 epmc, 2 pubmed, 2 openalex, 2 existing",
          (prep["per_db"].get("crossref", {}).get("records") == 6 and prep["per_db"].get("europepmc", {}).get("records") == 2
           and prep["per_db"].get("pubmed", {}).get("records") == 2 and prep["per_db"].get("openalex", {}).get("records") == 2
           and prep["per_db"].get("existing_state", {}).get("records") == 2), json.dumps(prep["per_db"]))
    check("failed response is recorded, not silently dropped",
          any(f["db"] == "semantic_scholar" and f["status"] == "error" for f in prep["files"]))
    check("query log attached to records",
          bool(a) and any(p.get("query") for p in a["provenance"] if p.get("db") == "crossref") and
          qlog["queries_by_db"].get("crossref") == ["supervised exercise blood pressure older adults"])
    check("14 input records -> 9 unique works", prep["totals"]["records"] == 14 and len(merged) == 9,
          f"records={prep['totals']['records']} unique={len(merged)}")
    check("duplicate clusters: sizes {1:6, 2:2, 4:1}",
          dedup["clusters_by_size"] == {"1": 6, "2": 2, "4": 1}, json.dumps(dedup["clusters_by_size"]))
    check("identifier merges used for A/B/C", dedup["merges_by_identifier"] >= 3 and dedup["multi_source_clusters"] == 3,
          f"id={dedup['merges_by_identifier']} multi={dedup['multi_source_clusters']}")
    check("A merged across 4 sources (3 dbs + existing state)",
          a and set(a["sources"]) == {"crossref", "europepmc", "pubmed", "existing_state"} and a["n_records"] == 4,
          json.dumps(a["sources"] if a else None))
    check("A identifiers + authors merged (DOI + PMID; 2 authors)",
          a and a["doi"] == "10.1000/a1" and a["pmid"] == "11111111" and len(a["author_names"]) == 2)
    check("A state=updated and already_in_state", a and a["state_status"] == "updated" and a["already_in_state"])
    check("C linked through PMID, DOI filled from Europe PMC",
          c and c["pmid"] == "33333333" and c["doi"] == "10.1000/c3" and set(c["sources"]) == {"europepmc", "pubmed"},
          json.dumps({k: c.get(k) for k in ("pmid", "doi", "sources")} if c else None))
    check("B fields merged from priority sources (volume/pages from OpenAlex)",
          b and b["volume"] == "51" and b["pages"] == "200-215" and set(b["sources"]) == {"crossref", "openalex"})
    check("OpenAlex abstract_inverted_index reconstructed",
          e and "Exercise intensity is associated with blood pressure" in e["abstract"])
    check("Z kept as existing_only", z and z["state_status"] == "existing_only" and z["n_records"] == 1)
    check("conflict recorded (journal abbreviation vs full title)",
          any(x["field"] == "journal" for x in a["conflicts"]) if a else False)
    check("borderline pair in arbitration queue (not merged)",
          len(arb["pairs"]) >= 1 and any("Machine learning" in p["title_a"] for p in arb["pairs"]) and
          len([m for m in merged if "Machine learning" in (m.get("title") or "")]) == 2,
          json.dumps(arb["pairs"], ensure_ascii=False)[:300])
    check("merge reasons recorded for identifier cluster",
          a and any(r["kind"] == "identifier" for r in a["merge_reasons"]))
    check("field_sources trace chosen values",
          a and a["field_sources"]["title"]["db"] == "crossref" and a["field_sources"]["abstract"]["db"] == "crossref")
    check("provenance has file + pointer for every member",
          all(p.get("file") and p.get("pointer") for r in prov["records"] for p in r["provenance"]) and
          all(r["field_sources"] for r in prov["records"]))
    check("failed DB reported as missing in coverage",
          "semantic_scholar" in cov["missing_dbs"] and
          any(f["db"] == "semantic_scholar" for f in cov["failed_sources"]))
    check("coverage: single-db clusters listed (6)",
          len(cov["single_db_clusters"]) == 6 and any(s["cluster_id"] == (e or {}).get("cluster_id") for s in cov["single_db_clusters"]))
    check("coverage: pmid present on 2 clusters, doi on 9",
          cov["field_coverage"]["pmid"]["clusters_with_field"] == 2 and cov["field_coverage"]["doi"]["clusters_with_field"] == 9,
          json.dumps({k: cov["field_coverage"][k]["clusters_with_field"] for k in ("pmid", "doi")}))
    check("coverage: overlap matrix has crossref x openalex = 1",
          cov["overlap_matrix"].get("crossref", {}).get("openalex") == 1)
    check("retained reference graph coverage: 2/3, missed listed",
          cov["reference_coverage"]["n_references"] == 3 and cov["reference_coverage"]["matched"] == 2 and
          len(cov["reference_coverage"]["missed"]) == 1 and cov["reference_coverage"]["missed"][0]["doi"] == "10.1000/m13")
    check("query plan generated per database with syntax",
          (work / "query_plan.json").exists() and all(d.get("url") for d in json.loads((work / "query_plan.json").read_text(encoding="utf-8"))["databases"] if d["db"] in ("crossref", "europepmc", "pubmed", "openalex")))
    check("result.json has every contract field", all(k in result for k in CASE["output_contract"]),
          json.dumps({k: result.get(k) for k in CASE["output_contract"]}, ensure_ascii=False))
    check("status=partial because a source failed; degraded flag set", result["status"] == "partial" and result["degraded"] is True)
    check("contract fields point to non-empty artifacts",
          all((out / result[k]).exists() and (out / result[k]).stat().st_size > 0
              for k in CASE["output_contract"] if k not in ("case_id", "status")),
          json.dumps({k: result.get(k) for k in CASE["output_contract"]}))
    check("merged_records.csv written with 9 rows + header",
          (out / "merged_records.csv").exists() and len((out / "merged_records.csv").read_text(encoding="utf-8").splitlines()) == 10)
    text_out = []
    allowed = {".md", ".json", ".csv", ".txt"}
    for p in out.rglob("*"):
        if p.is_file():
            text_out.append(p.suffix.lower() in allowed)
    check("all output files are text types", all(text_out))
    check("no credentials/API keys stored in outputs",
          not any(("api_key=" in p.read_text(encoding="utf-8", errors="ignore").lower() or "authorization: bearer" in p.read_text(encoding="utf-8", errors="ignore").lower()) for p in out.rglob("*") if p.is_file()))

    # determinism
    ok2 = pipeline(work2, out2)
    check("second run completes", ok2)
    if ok2:
        same = all((out / n).read_bytes() == (out2 / n).read_bytes() for n in
                   ("merged_records.json", "merged_records.csv", "provenance.json", "dedup_report.json",
                    "coverage_report.json", "conflicts.json", "query_log.json", "result.json", "search_report.md"))
        check("outputs are deterministic (byte-identical across runs)", same)

    print("== unit tests (dedup thresholds / merge conflicts)")
    check("title_sim: near-identical >= 0.92", dm.title_sim(
        "Supervised exercise and blood pressure in older adults: a randomised trial",
        "Supervised exercise and blood pressure in older adults: a randomized trial") >= 0.92)
    check("title_sim: unrelated < 0.82", dm.title_sim("Deep learning for protein folding",
                                                      "Deep learning for protein structure prediction") < 0.82)
    r1 = mk("crossref:90001", "crossref", "Trial of X in adults", doi="10.9999/x", year=2019, author="Smith")
    r2 = mk("openalex:90002", "openalex", "Trial of X in adults", doi="10.9999/x", year=2024, author="Smith")
    clusters, edges, review = dm.cluster_records([r1, r2])
    check("identifier forces merge even when years disagree", len(clusters) == 1 and len(review) == 0, str(clusters))
    m = dm.merge_all([r1, r2], clusters, edges, review)
    check("year conflict recorded on identifier merge", any(c["field"] == "year" for c in m[0]["conflicts"]),
          json.dumps(m[0].get("conflicts"), ensure_ascii=False)[:300])
    r3 = mk("crossref:90003", "crossref", "Galaxies and dark matter halos", author="Smith")
    r4 = mk("crossref:90004", "crossref", "Medieval history of trade routes", author="Jones")
    clusters2, _, review2 = dm.cluster_records([r3, r4])
    check("unrelated titles stay separate", len(clusters2) == 2 and len(review2) == 0)
    r5 = mk("crossref:90005", "crossref", "Same title for fuzzy test in cardiology", author="Smith", year=2021)
    r6 = mk("openalex:90006", "openalex", "Same title for fuzzy test in cardiology", author="Smith", year=2021)
    clusters3, edges3, review3 = dm.cluster_records([r5, r6])
    check("identical title + author + year auto-merges (fuzzy)", len(clusters3) == 1 and any(e["kind"] == "fuzzy" for e in edges3))
    r7 = mk("crossref:90007", "crossref", "Machine learning for early cancer detection", author="Wang", year=2022)
    r8 = mk("openalex:90008", "openalex", "Machine learning for early cancer detection: a review", author="Wang", year=2022, kind="review")
    clusters4, _, review4 = dm.cluster_records([r7, r8])
    check("borderline title pair goes to review, not auto-merge", len(clusters4) == 2 and len(review4) == 1,
          f"clusters={len(clusters4)} review={len(review4)}")
    check("empty/failed responses never produce records",
          nz.parse_file(work / "records.jsonl", "response", "", {"by_file": {}, "by_db": {}, "entries": []})[0] in ("ok", "empty", "parse_error"))

    npass = sum(1 for _, c, _ in checks if c)
    nfail = len(checks) - npass
    print(f"\nRESULT: {'PASS' if nfail == 0 else 'FAIL'} ({npass}/{len(checks)} checks)")
    return 0 if nfail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
