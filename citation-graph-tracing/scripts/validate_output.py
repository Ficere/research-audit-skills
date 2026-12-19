#!/usr/bin/env python3
"""validate_output.py — gate the delivered citation trace before submission.

Fails when a deliverable is internally inconsistent or not independently verifiable:
  * result.json missing case_id / output_contract fields / referenced files
  * a work without evidence, an evidence item whose source file/locator does not exist
  * edges referencing unknown works, self loops, empty evidence, inconsistent counters
  * merged clusters without merge evidence or with fewer than two records
  * paths whose hops are not contiguous or do not start at the seed / end at the target
  * report numbers not matching literature_set.json, or a status that overstates coverage
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import citationlib as L

REQUIRED_FILES = ["result.json", "literature_set.json", "literature_set.csv", "citation_edges.json",
                  "identity_clusters.json", "paths.json", "evidence_log.json", "gaps.json", "trace_report.md"]
LOCATOR_TYPES = {"citation-edge", "seed-record", "bibliographic-coupling", "co-citation", "record"}
RELATIONS = {"seed", "backward", "forward", "both", "related"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    a = ap.parse_args()
    inp, work, out = Path(a.input), Path(a.work), Path(a.output)
    checks = []

    def check(name, ok, detail=""):
        checks.append({"check": name, "ok": bool(ok), "detail": str(detail)[:300]})

    def exists_rel(rel):
        if not rel:
            return False
        try:
            p = (inp / rel)
            return p.exists() and p.is_file()
        except Exception:
            return False

    for f in REQUIRED_FILES:
        check("file_exists:" + f, (out / f).exists(), str(out / f))

    result = L.read_json(out / "result.json") or {}
    lit = L.read_json(out / "literature_set.json") or {}
    edges_doc = L.read_json(out / "citation_edges.json") or {}
    ident = L.read_json(out / "identity_clusters.json") or {}
    paths_doc = L.read_json(out / "paths.json") or {}
    evidence_doc = L.read_json(out / "evidence_log.json") or {}
    gaps_doc = L.read_json(out / "gaps.json") or {}
    case_summary = L.read_json(work / "case_summary.json") or {}
    work_identity = L.read_json(work / "identity.json") or {}
    report = (out / "trace_report.md").read_text(encoding="utf-8", errors="replace") if (out / "trace_report.md").exists() else ""

    check("result.case_id", bool(result.get("case_id")), result.get("case_id"))
    check("result.status_enum", result.get("status") in ("ok", "partial", "failed"), result.get("status"))
    check("lit.case_id_matches_result", lit.get("case_id") == result.get("case_id"),
          "%s vs %s" % (lit.get("case_id"), result.get("case_id")))

    # contract coverage
    contract = case_summary.get("output_contract") or {}
    missing_contract = [k for k in contract if k not in result]
    check("result.output_contract_fields", not missing_contract, "missing=" + ",".join(missing_contract))
    bad_contract = [k for k in contract if k in result and not (out / str(result[k])).exists()]
    check("result.output_contract_files_exist", not bad_contract, "missing files=" + ",".join(bad_contract))
    missing_files = [f for f in result.get("files", []) if not (out / f).exists()]
    check("result.listed_files_exist", not missing_files, "missing=" + ",".join(missing_files[:5]))

    works = lit.get("works") or []
    total = len(works)
    ids = [w.get("work_id") for w in works]
    is_failed = result.get("status") == "failed"
    check("works.unique_ids", len(ids) == len(set(ids)) and all(ids), "n=%d unique=%d" % (len(ids), len(set(ids))))
    check("works.non_empty", total > 0 or (is_failed and total == 0), "total=%d" % total)
    check("works.relations_enum", all(w.get("relation") in RELATIONS for w in works),
          ",".join(sorted({str(w.get("relation")) for w in works if w.get("relation") not in RELATIONS})))
    check("works.have_title_or_primary_id", all(w.get("title") or w.get("primary_id") for w in works))
    seeds = [w for w in works if w.get("relation") == "seed"]
    check("works.exactly_one_seed", len(seeds) == 1 or (is_failed and not seeds), "seeds=%d" % len(seeds))
    counts = lit.get("counts") or {}
    check("works.counts_match", counts.get("total") == total, "counts=%s total=%d" % (counts.get("total"), total))
    by_rel = {}
    for w in works:
        by_rel[w.get("relation")] = by_rel.get(w.get("relation"), 0) + 1
    check("works.by_relation_match", counts.get("by_relation") == by_rel, "%s vs %s" % (counts.get("by_relation"), by_rel))

    # evidence of every non-seed work
    ev_missing = []
    ev_bad_locator = []
    for w in works:
        ev = w.get("evidence") or []
        if w.get("relation") != "seed" and not ev:
            ev_missing.append(w.get("work_id"))
        for e in ev:
            if not e.get("type"):
                ev_bad_locator.append((w.get("work_id"), "no type"))
                continue
            if e.get("type") in LOCATOR_TYPES:
                if not (e.get("file") and e.get("pointer") is not None and e.get("source")):
                    ev_bad_locator.append((w.get("work_id"), e.get("type") + " missing locator"))
                elif not exists_rel(e.get("file")):
                    ev_bad_locator.append((w.get("work_id"), "missing file " + str(e.get("file"))))
    check("works.non_seed_have_evidence", not ev_missing, "missing=" + ",".join(map(str, ev_missing[:5])))
    check("works.evidence_locators_valid", not ev_bad_locator, str(ev_bad_locator[:3]))
    seed_ev = seeds[0].get("evidence") if seeds else []
    check("seed.has_provenance", bool(seed_ev) or (is_failed and not seeds), "seed evidence n=%d" % (len(seed_ev or [])))

    # CSV
    try:
        rows = list(csv.DictReader((out / "literature_set.csv").open(encoding="utf-8")))
        check("csv.row_count_matches", len(rows) == total, "%d vs %d" % (len(rows), total))
    except Exception as ex:  # noqa: BLE001
        check("csv.readable", False, str(ex))

    # edges
    known = set((work_identity.get("clusters") or {}).keys())
    edges = edges_doc.get("edges") or []
    edge_ids = [e.get("edge_id") for e in edges]
    check("edges.unique_ids", len(edge_ids) == len(set(edge_ids)) and all(edge_ids))
    check("edges.no_self_loop", all(e.get("citing") != e.get("cited") for e in edges))
    if known:
        unknown_refs = [e.get("edge_id") for e in edges if e.get("citing") not in known or e.get("cited") not in known]
        check("edges.work_refs_known", not unknown_refs, str(unknown_refs[:5]))
    bad_edges = []
    for e in edges:
        ev = e.get("evidence") or []
        if not ev:
            bad_edges.append((e.get("edge_id"), "no evidence"))
            continue
        for x in ev:
            if not (x.get("source") and x.get("file") and x.get("pointer") is not None):
                bad_edges.append((e.get("edge_id"), "evidence missing source/file/pointer"))
            elif not exists_rel(x.get("file")):
                bad_edges.append((e.get("edge_id"), "missing file " + str(x.get("file"))))
        if e.get("n_evidence") != len(ev):
            bad_edges.append((e.get("edge_id"), "n_evidence mismatch"))
        if e.get("n_sources") != len({x.get("source") for x in ev}):
            bad_edges.append((e.get("edge_id"), "n_sources mismatch"))
    check("edges.evidence_valid", not bad_edges, str(bad_edges[:4]))
    check("edges.n_edges_match", edges_doc.get("n_edges") == len(edges), "%s vs %d" % (edges_doc.get("n_edges"), len(edges)))

    # identity
    merged = ident.get("merged_clusters") or {}
    bad_merged = []
    if isinstance(merged, dict):
        for cid, c in merged.items():
            if len(c.get("raw_ids", [])) < 2:
                bad_merged.append((cid, "raw_ids<2"))
            if not c.get("merge_evidence"):
                bad_merged.append((cid, "no merge evidence"))
    else:
        bad_merged.append(("merged_clusters", "not a dict"))
    check("identity.merged_clusters_have_evidence", not bad_merged, str(bad_merged[:4]))
    bad_amb = [i for i, amb in enumerate(ident.get("ambiguities", [])) if len(amb.get("candidates", [])) < 2]
    check("identity.ambiguities_have_candidates", not bad_amb, str(bad_amb[:4]))

    # paths
    seed_id = seeds[0].get("work_id") if seeds else None
    bad_paths_chk = []
    for p in paths_doc.get("requested", []):
        if p.get("status") != "found":
            if p.get("status") not in ("not_found", "not_connected"):
                bad_paths_chk.append((p.get("target"), "bad status"))
            continue
        hops = p.get("hops") or []
        if not hops:
            bad_paths_chk.append((p.get("target"), "no hops"))
            continue
        if hops[0].get("from") != seed_id:
            bad_paths_chk.append((p.get("target"), "first hop not from seed"))
        if hops[-1].get("to") != p.get("target_work_id"):
            bad_paths_chk.append((p.get("target"), "last hop != target"))
        for i in range(len(hops) - 1):
            if hops[i].get("to") != hops[i + 1].get("from"):
                bad_paths_chk.append((p.get("target"), "discontinuous hop %d" % i))
        if p.get("n_hops") != len(hops):
            bad_paths_chk.append((p.get("target"), "n_hops mismatch"))
        cites = [h.get("cites") for h in hops]
        if any(c not in ("from cites to", "to cites from") for c in cites):
            bad_paths_chk.append((p.get("target"), "bad cites value"))
        if len(hops) > 1:
            expect = "backward-chain" if all(c == "from cites to" for c in cites) else (
                "forward-chain" if all(c == "to cites from" for c in cites) else "mixed-chain")
            if p.get("path_type") != expect:
                bad_paths_chk.append((p.get("target"), "path_type %s != %s" % (p.get("path_type"), expect)))
        for h in hops:
            srcs = h.get("sources") or []
            if not srcs:
                bad_paths_chk.append((p.get("target"), "hop without source"))
            for s in srcs:
                if not exists_rel(s.get("file")):
                    bad_paths_chk.append((p.get("target"), "hop source file missing " + str(s.get("file"))))
    check("paths.valid", not bad_paths_chk, str(bad_paths_chk[:4]))
    n_found = sum(1 for p in paths_doc.get("requested", []) if p.get("status") == "found")
    check("paths.counts_match", paths_doc.get("n_found") == n_found and paths_doc.get("n_requested") == len(paths_doc.get("requested", [])))

    # status honesty
    status = result.get("status")
    if status == "ok":
        check("status.ok_when_edges_and_paths", len(edges) > 0 and n_found == len(paths_doc.get("requested", [])),
              "edges=%d paths_found=%d/%d" % (len(edges), n_found, len(paths_doc.get("requested", []))))
    if status == "failed":
        check("status.failed_has_no_works", total == 0, "total=%d" % total)
    check("summary.non_empty", bool(result.get("summary")))

    # gaps/report
    check("gaps.has_coverage_and_gaps", isinstance(gaps_doc.get("coverage"), dict) and isinstance(gaps_doc.get("gaps"), dict))
    check("gaps.limitations_present", bool((gaps_doc.get("gaps") or {}).get("limitations")))
    check("evidence.inputs_present", isinstance(evidence_doc.get("inputs"), list), "n=%d" % len(evidence_doc.get("inputs") or []))
    seed_ref_str = (lit.get("seed") or {}).get("title") or (lit.get("seed") or {}).get("primary_id") or ""
    check("report.has_seed", bool(seed_ref_str) and seed_ref_str in report or is_failed, "seed ref")
    check("report.has_gaps_section", "缺口" in report or status == "failed")
    check("report.has_limits_section", "限制" in report or status == "failed")
    check("report.total_matches", ("总 %d 篇" % total) in report or status == "failed", "total=%d" % total)

    failed = [c for c in checks if not c["ok"]]
    L.write_json(work / "validation.json", {"ok": not failed, "n_checks": len(checks),
                                            "n_failed": len(failed), "checks": checks})
    for c in failed:
        print("FAIL %s :: %s" % (c["check"], c["detail"]))
    if failed:
        print("VALIDATE FAIL (%d/%d checks failed)" % (len(failed), len(checks)))
        return 1
    print("VALIDATE PASS (%d checks)" % len(checks))
    return 0


if __name__ == "__main__":
    sys.exit(main())
