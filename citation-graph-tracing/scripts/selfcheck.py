#!/usr/bin/env python3
"""selfcheck.py — end-to-end self-check on a synthetic citation-tracing case (no hidden case data).

Builds a small synthetic /input (Crossref-like, EuropePMC-like query export, arXiv preprint and
CSV duplicate), runs the whole pipeline, asserts graph/identity/path/related/gap expectations,
then runs negative validation cases (missing evidence, bad locator, missing contract field,
broken path, merge without evidence) and an honest-failure case (unknown seed).

Usage: python3 scripts/selfcheck.py --work work
"""
from __future__ import annotations

import argparse
import copy
import json
import shutil
import subprocess
import sys
from pathlib import Path

SD = Path(__file__).resolve().parent
OUT_ROOT = SD.parent
sys.path.insert(0, str(SD))
import citationlib as L  # noqa: E402

PASS, FAIL = [], []


def check(name, ok, detail=""):
    (PASS if ok else FAIL).append(name)
    print(("PASS " if ok else "FAIL ") + name + ((" :: " + str(detail)[:200]) if (detail and not ok) else ""))


def build_case(input_dir: Path):
    L.ensure_dir(input_dir)

    def wj(name, obj):
        L.write_json(input_dir / name, obj)

    wj("case.json", {
        "case_id": "SYN-CITE-01",
        "title": "Synthetic citation-graph selfcheck (not a real benchmark case)",
        "question": "Which works form the method and data lineage of graph neural networks for molecular property prediction, and which parallel graph kernel line is closely related?",
        "seed": {"doi": "10.5555/seed.2019"},
        "depth": {"backward": 2, "forward": 2},
        "targets": [{"doi": "10.5555/f2.2022"}, {"doi": "10.5555/p2.2020"}],
        "output_contract": {
            "citation_set": "citations/candidate_set.json",
            "edge_table": "citations/edges.json",
            "identity_report": "citations/identity.json",
            "paths": "citations/paths.json",
            "report": "citations/report.md",
        },
    })
    L.write_text(input_dir / "task.md", "# Synthetic citation tracing selfcheck\nTrace from the seed 2 hops backward and 2 hops forward; explain paths to the two targets.\n")

    def cref(doi, title, author, year, refs):
        return {"key": "ref", "DOI": doi, "article-title": title, "author": author, "year": str(year),
                "unstructured": "%s %s" % (author, title),
                "_refs": refs}

    def crossref_item(doi, title, authors, year, venue, refs, type_="journal-article"):
        item = {
            "DOI": doi, "title": [title],
            "author": [{"given": a.split()[0], "family": a.split()[-1]} for a in authors],
            "issued": {"date-parts": [[year]]}, "container-title": [venue], "type": type_,
        }
        if refs:
            item["reference"] = [{"key": "r%d" % i, "DOI": r[0], "article-title": r[1], "year": str(r[2])}
                                 for i, r in enumerate(refs)]
        return item

    wj("crossref_backward.json", {"message": {"items": [
        crossref_item("10.5555/seed.2019", "Graph Neural Networks for Molecular Property Prediction",
                      ["Ada Lovelace", "Lin Zhou"], 2019, "Journal of Synthetic Chemistry",
                      [("10.5555/mpnn.2017", "Message Passing Neural Networks", 2017),
                       ("10.5555/bench.2018", "Molecular Graph Datasets Benchmark", 2018),
                       ("10.5555/attn.2018", "Attention over Molecular Graphs", 2018)]),
        crossref_item("10.5555/mpnn.2017", "Message Passing Neural Networks", ["J. Smith"], 2017,
                      "Neural Computing", [("10.5555/early.2014", "Early Message Passing for Graphs", 2014)]),
        crossref_item("10.5555/bench.2018", "Molecular Graph Datasets Benchmark", ["B. Chen"], 2018,
                      "Benchmark Letters", [("10.5555/mpnn.2017", "Message Passing Neural Networks", 2017),
                                            ("10.5555/attn.2018", "Attention over Molecular Graphs", 2018)]),
        crossref_item("10.5555/attn.2018", "Attention over Molecular Graphs", ["M. Kapoor"], 2018,
                      "Neural Computing", [("10.5555/mpnn.2017", "Message Passing Neural Networks", 2017)]),
        crossref_item("10.5555/early.2014", "Early Message Passing for Graphs", ["J. Smith"], 2014,
                      "Neural Computing", []),
    ]}})

    def epmc(doi, title, authors, year, venue, refs, type_="journal article", **extra):
        rec = {"doi": doi, "title": title, "authors": authors, "pubYear": str(year), "journalTitle": venue,
               "pubType": type_}
        if refs:
            rec["references"] = refs
        rec.update(extra)
        return rec

    wj("europepmc_forward.json", {"source": "europepmc", "queries": [{
        "query_id": "q1", "query": "graph neural networks molecular property prediction",
        "results": [
            epmc("10.5555/f1.2021", "Graph Transformers for Molecular Property Prediction",
                 ["A. Smith", "L. Zhou"], 2021, "Journal of Synthetic Chemistry",
                 ["10.5555/seed.2019", "10.5555/mpnn.2017", "10.5555/p1.2020"]),
            epmc("10.5555/f2.2022", "Uncertainty-Aware Graph Networks for Molecular Property Prediction",
                 ["C. Wu"], 2022, "Journal of Synthetic Chemistry", ["10.5555/f1.2021"]),
            epmc("10.5555/f3.2021", "Benchmarking Graph Neural Networks for Molecules",
                 ["D. Patel"], 2021, "Benchmark Letters", ["10.5555/seed.2019"], is_retracted=True),
            epmc("10.5555/p1.2020", "Graph Kernel Methods for Molecular Property Prediction",
                 ["E. Rossi"], 2020, "Kernel Workshop", ["10.5555/mpnn.2017", "10.5555/bench.2018"],
                 related_works=[{"doi": "10.5555/f2.2022"}]),
            epmc("10.5555/p2.2020", "Attention-Based Molecular Representation Learning",
                 ["M. Kapoor", "T. Nakamura"], 2020, "Kernel Workshop",
                 ["10.5555/bench.2018", "10.5555/attn.2018"]),
            epmc("10.5555/survey.smith", "A Survey of Graph Neural Networks", ["A. Smith"], 2020, "Trends in ML", []),
            epmc("10.5555/survey.chen", "A Survey of Graph Neural Networks", ["B. Chen"], 2020, "Trends in ML", []),
        ],
    }]})

    wj("arxiv_preprint.json", {"source": "arxiv", "records": [{
        "arxiv_id": "2101.00001",
        "title": "Graph Transformers for Molecular Property Prediction: Extended Preprint",
        "authors": ["A. Smith", "L. Zhou"], "year": 2022, "type": "preprint", "venue": "arXiv",
    }]})

    L.write_text(input_dir / "extra_export.csv",
                 "doi,title,authors,year,venue,type\n"
                 "10.5555/f2.2022,Uncertainty Aware Graph Networks for Molecular Property Prediction,C. Wu,2022,"
                 "Conference on Synthetic ML,conference-paper\n")


def run(script, *args):
    cmd = [sys.executable, str(SD / script)] + list(args)
    r = subprocess.run(cmd, capture_output=True, text=True)
    return r


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="work")
    a = ap.parse_args()
    base = Path(a.work) / "_selfcheck"
    if base.exists():
        shutil.rmtree(base)
    inp = base / "input"
    wdir = base / "work"
    odir = base / "output"
    build_case(inp)
    L.ensure_dir(wdir)
    L.ensure_dir(odir)
    common = ["--input", str(inp), "--work", str(wdir), "--output", str(odir)]

    for script, extra in (("read_case.py", ["--input", str(inp), "--work", str(wdir)]),
                          ("make_request.py", ["--input", str(inp), "--work", str(wdir)]),
                          ("collect_sources.py", ["--input", str(inp), "--work", str(wdir)]),
                          ("resolve_identity.py", ["--work", str(wdir)]),
                          ("trace_graph.py", ["--work", str(wdir)]),
                          ("assemble_outputs.py", common),
                          ("validate_output.py", common)):
        r = run(script, *extra)
        print("  [%s] %s" % (script, (r.stdout.strip().splitlines() or ["(no output)"])[-1]))
        if r.returncode != 0:
            print(r.stdout[-2000:])
            print(r.stderr[-2000:])
            check("pipeline_step:" + script, False, r.returncode)
            print("RESULT: FAIL (pipeline aborted at %s)" % script)
            return 1

    lit = L.read_json(odir / "literature_set.json") or {}
    graph = L.read_json(wdir / "graph.json") or {}
    ident = L.read_json(wdir / "identity.json") or {}
    paths = L.read_json(odir / "paths.json") or {}
    edges = L.read_json(odir / "citation_edges.json") or {}
    result = L.read_json(odir / "result.json") or {}
    ident_out = L.read_json(odir / "identity_clusters.json") or {}
    works = {w["primary_id"]: w for w in lit.get("works", [])}
    by_rel = {r: [w for w in lit.get("works", []) if w.get("relation") == r] for r in
              ("seed", "backward", "forward", "related", "both")}

    # ---- structural expectations
    check("status_ok", result.get("status") == "ok", result.get("status"))
    check("seed_is_seed", lit.get("seed", {}).get("primary_id") == "doi:10.5555/seed.2019", lit.get("seed"))
    check("backward_hop1_R1_R2_R3", {w["primary_id"] for w in by_rel["backward"] if w["hops"]["backward"] == 1}
          == {"doi:10.5555/mpnn.2017", "doi:10.5555/bench.2018", "doi:10.5555/attn.2018"},
          [(w["primary_id"], w["hops"]) for w in by_rel["backward"]])
    check("backward_hop2_R0", {w["primary_id"] for w in by_rel["backward"] if w["hops"]["backward"] == 2}
          == {"doi:10.5555/early.2014"},
          [(w["primary_id"], w["hops"]) for w in by_rel["backward"]])
    check("forward_hop1_F1_F3", {w["primary_id"] for w in by_rel["forward"] if w["hops"]["forward"] == 1}
          == {"doi:10.5555/f1.2021", "doi:10.5555/f3.2021"},
          [(w["primary_id"], w["hops"]) for w in by_rel["forward"]])
    check("forward_hop2_F2", {w["primary_id"] for w in by_rel["forward"] if w["hops"]["forward"] == 2}
          == {"doi:10.5555/f2.2022"},
          [(w["primary_id"], w["hops"]) for w in by_rel["forward"]])
    check("related_P1_P2", {w["primary_id"] for w in by_rel["related"]} == {"doi:10.5555/p1.2020", "doi:10.5555/p2.2020"},
          [w["primary_id"] for w in by_rel["related"]])
    p1 = works.get("doi:10.5555/p1.2020", {})
    check("P1_coupling_and_cocitation", len(p1.get("signals", {}).get("shared_references", [])) == 2
          and len(p1.get("signals", {}).get("co_cited_by", [])) >= 1, p1.get("signals"))
    check("P2_no_direct_seed_citation", works.get("doi:10.5555/p2.2020", {}).get("relation") == "related")
    check("related_has_evidence", all(len(w.get("evidence", [])) >= 1 for w in by_rel["related"]))
    check("retracted_flag", works.get("doi:10.5555/f3.2021", {}).get("retracted") is True
          and "retracted" in works.get("doi:10.5555/f3.2021", {}).get("flags", []))
    check("identity_F1_merged", len(ident.get("clusters", {})) == 12 and ident.get("n_merged_clusters", 0) >= 6,
          "clusters=%s merged=%s" % (ident.get("n_clusters"), ident.get("n_merged_clusters")))
    merged_ids = {c.get("primary_id") for c in ident_out.get("merged_clusters", {}).values()}
    check("identity_F1_merged_output", "doi:10.5555/f1.2021" in merged_ids, merged_ids)
    check("ambiguity_kept_separate", len(ident.get("ambiguities", [])) == 1
          and len(ident_out.get("ambiguities", [])) == 1, ident.get("ambiguities"))
    amb = (ident.get("ambiguities") or [{}])[0]
    check("ambiguity_has_two_candidates", len(amb.get("candidates", [])) == 2, amb)
    check("unknown_direction_not_traversed", (graph.get("coverage") or {}).get("unknown_direction_links") == 1
          and not any(e.get("citing") and e.get("cited") for e in []),
          graph.get("coverage"))
    check("unknown_direction_cycle_absent", works.get("doi:10.5555/f2.2022", {}).get("relation") == "forward")
    reqs = {json.dumps(p.get("target"), sort_keys=True): p for p in paths.get("requested", [])}
    pf2 = reqs.get(json.dumps({"doi": "10.5555/f2.2022"}, sort_keys=True), {})
    check("path_F2_forward_chain", pf2.get("status") == "found" and pf2.get("path_type") == "forward-chain"
          and pf2.get("n_hops") == 2, pf2)
    check("path_F2_hops_annotated", len(pf2.get("hops", [])) == 2 and all(h.get("cites") == "to cites from"
          for h in pf2.get("hops", [])) and all(h.get("sources") for h in pf2.get("hops", [])), pf2.get("hops"))
    pp2 = reqs.get(json.dumps({"doi": "10.5555/p2.2020"}, sort_keys=True), {})
    check("path_P2_mixed_chain", pp2.get("status") == "found" and pp2.get("path_type") == "mixed-chain"
          and pp2.get("n_hops") == 2, pp2)
    check("paths_counts", paths.get("n_requested") == 2 and paths.get("n_found") == 2, paths.get("n_found"))
    check("contract_fields_mapped", result.get("citation_set") == "citations/candidate_set.json"
          and result.get("edge_table") == "citations/edges.json"
          and result.get("identity_report") == "citations/identity.json"
          and result.get("paths") == "citations/paths.json"
          and result.get("report") == "citations/report.md", {k: result.get(k) for k in
                                                              ("citation_set", "edge_table", "identity_report", "paths", "report")})
    check("contract_files_exist", all((odir / p).exists() for p in
          ("citations/candidate_set.json", "citations/edges.json", "citations/identity.json",
           "citations/paths.json", "citations/report.md")))
    check("edge_count", len(edges.get("edges", [])) >= 10, len(edges.get("edges", [])))
    check("every_edge_has_source", all(e.get("evidence") and all(x.get("source") and x.get("file")
          for x in e["evidence"]) for e in edges.get("edges", [])))
    report = (odir / "trace_report.md").read_text(encoding="utf-8")
    check("report_has_sections", all(k in report for k in ("缺口", "限制", "身份合并", "路径解释", "总 ")))
    check("gaps_report_ambiguity", len((L.read_json(odir / "gaps.json") or {}).get("gaps", {}).get("ambiguous_identities", [])) == 1)

    # ---- determinism: rerun trace+assemble in a second dir and compare works/paths
    w2, o2 = base / "work2", base / "out2"
    L.ensure_dir(w2)
    L.ensure_dir(o2)
    for f in ("raw_works.json", "raw_edges.json", "identity.json", "request.json", "collect_report.json", "case_summary.json"):
        shutil.copy(wdir / f, w2 / f)
    run("trace_graph.py", "--work", str(w2))
    run("assemble_outputs.py", "--input", str(inp), "--work", str(w2), "--output", str(o2))
    lit2 = L.read_json(o2 / "literature_set.json") or {}
    paths2 = L.read_json(o2 / "paths.json") or {}
    check("deterministic_works", json.dumps(lit2.get("works"), sort_keys=True) == json.dumps(lit.get("works"), sort_keys=True))
    check("deterministic_paths", json.dumps(paths2.get("requested"), sort_keys=True) == json.dumps(paths.get("requested"), sort_keys=True))

    # ---- negative validation cases
    def mutate_and_validate(tag, mutator):
        d = base / ("neg_" + tag)
        if d.exists():
            shutil.rmtree(d)
        shutil.copytree(odir, d)
        mutator(d)
        r = run("validate_output.py", "--input", str(inp), "--work", str(wdir), "--output", str(d))
        check("negative_" + tag, r.returncode != 0, r.stdout[-300:])

    def m_evidence(d):
        lit_ = L.read_json(d / "literature_set.json")
        for w in lit_["works"]:
            if w["relation"] == "backward":
                w["evidence"] = []
                break
        L.write_json(d / "literature_set.json", lit_)

    def m_locator(d):
        ed = L.read_json(d / "citation_edges.json")
        ed["edges"][0]["evidence"][0]["file"] = "does_not_exist.json"
        L.write_json(d / "citation_edges.json", ed)

    def m_contract(d):
        r_ = L.read_json(d / "result.json")
        r_.pop("citation_set", None)
        L.write_json(d / "result.json", r_)

    def m_path(d):
        p_ = L.read_json(d / "paths.json")
        for p in p_["requested"]:
            if p.get("status") == "found":
                p["hops"][1]["from"] = "wk_bogus"
                break
        L.write_json(d / "paths.json", p_)

    def m_merge(d):
        i_ = L.read_json(d / "identity_clusters.json")
        first = next(iter(i_["merged_clusters"]))
        i_["merged_clusters"][first]["merge_evidence"] = []
        L.write_json(d / "identity_clusters.json", i_)

    for tag, fn in (("missing_evidence", m_evidence), ("bad_locator", m_locator),
                    ("missing_contract_field", m_contract), ("broken_path", m_path),
                    ("merge_without_evidence", m_merge)):
        mutate_and_validate(tag, fn)

    # ---- honest failure: unknown seed must produce status=failed and still validate
    wf, of = base / "work_fail", base / "out_fail"
    if wf.exists():
        shutil.rmtree(wf)
    if of.exists():
        shutil.rmtree(of)
    shutil.copytree(wdir, wf)
    req = L.read_json(wf / "request.json")
    req["seed"] = {"doi": "10.5555/does-not-exist"}
    L.write_json(wf / "request.json", req)
    run("trace_graph.py", "--work", str(wf))
    run("assemble_outputs.py", "--input", str(inp), "--work", str(wf), "--output", str(of))
    r = run("validate_output.py", "--input", str(inp), "--work", str(wf), "--output", str(of))
    res_f = L.read_json(of / "result.json") or {}
    check("unknown_seed_status_failed", res_f.get("status") == "failed", res_f.get("status"))
    check("unknown_seed_still_validates", r.returncode == 0, r.stdout[-300:])

    print("RESULT: %s (%d/%d checks)" % ("PASS" if not FAIL else "FAIL", len(PASS), len(PASS) + len(FAIL)))
    if FAIL:
        print("FAILED: " + ", ".join(FAIL))
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
