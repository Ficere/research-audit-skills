#!/usr/bin/env python3
"""validate_output.py — gate the research-question search deliverables.

Fails when a deliverable is inconsistent or not independently verifiable: missing contract fields,
records not screened, include/maybe without subquestion or matched terms or provenance, exclude
without reason, duplicate clusters without merge evidence, coverage counts disagreeing with the
screening table, stopping/conflict records malformed, conflicts without valid sides/locators,
report numbers disagreeing with the data, or a status that overstates coverage.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import searchlib as L

REQUIRED_FILES = ["result.json", "research_question.json", "term_expansion.json", "query_plan.json",
                  "records.json", "screening.json", "screening.csv", "evidence.json", "coverage.json",
                  "stopping.json", "conflicts.json", "search_report.md"]
DECISIONS = {"include", "maybe", "exclude"}
STOP_DECISIONS = {"stop_evidence_sufficient", "continue_next_round", "continue_next_round_with_conflict",
                  "escalate_conflict_review", "escalate_conflict_and_budget", "escalate_budget_exhausted"}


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
            return (inp / rel).is_file()
        except Exception:
            return False

    for f in REQUIRED_FILES:
        check("file_exists:" + f, (out / f).exists(), str(out / f))

    result = L.read_json(out / "result.json") or {}
    rq = L.read_json(out / "research_question.json") or {}
    terms = L.read_json(out / "term_expansion.json") or {}
    qp = L.read_json(out / "query_plan.json") or {}
    records_doc = L.read_json(out / "records.json") or {}
    screening = L.read_json(out / "screening.json") or {}
    evidence = L.read_json(out / "evidence.json") or {}
    coverage = L.read_json(out / "coverage.json") or {}
    stopping = L.read_json(out / "stopping.json") or {}
    conflicts = L.read_json(out / "conflicts.json") or {}
    case_summary = L.read_json(work / "case_summary.json") or {}
    report = (out / "search_report.md").read_text(encoding="utf-8", errors="replace") if (out / "search_report.md").exists() else ""

    status = result.get("status")
    is_failed = status == "failed"
    records = screening.get("records") or []
    rec_by_id = {r["record_id"]: r for r in records}
    total = len(records)
    subs = rq.get("subquestions") or []
    sub_ids = [s.get("subquestion_id") for s in subs]

    check("result.case_id", bool(result.get("case_id")), result.get("case_id"))
    check("result.status_enum", status in ("ok", "partial", "failed"), status)
    check("case_id_consistent", rq.get("case_id") == result.get("case_id") and
          screening.get("case_id") == result.get("case_id"), "%s/%s/%s" % (
              rq.get("case_id"), screening.get("case_id"), result.get("case_id")))
    contract = case_summary.get("output_contract") or {}
    missing_contract = [k for k in contract if k not in result]
    check("result.output_contract_fields", not missing_contract, "missing=" + ",".join(missing_contract))
    bad_contract = [k for k in contract if k in result and not (out / str(result[k])).exists()]
    check("result.output_contract_files_exist", not bad_contract, "missing=" + ",".join(bad_contract))
    missing_files = [f for f in result.get("files", []) if not (out / f).exists()]
    check("result.listed_files_exist", not missing_files, "missing=" + ",".join(missing_files[:5]))

    # question breakdown
    check("question.questions_present", bool(rq.get("questions")) or is_failed, "n=%d" % len(rq.get("questions") or []))
    check("question.subquestions_present", bool(subs) or is_failed, "n=%d" % len(subs))
    check("question.subquestion_ids_unique", len(sub_ids) == len(set(sub_ids)) and all(sub_ids),
          "n=%d unique=%d" % (len(sub_ids), len(set(sub_ids))))
    check("question.subquestions_have_facet_priority", all(s.get("facet") and s.get("priority") in ("must", "should")
                                                          for s in subs))
    check("question.concepts_present", bool(terms.get("concepts")) or is_failed)

    # term expansion
    concepts = terms.get("concepts") or []
    bad_terms = []
    for c in concepts:
        vs = c.get("variants") or []
        if not vs or not any(v.get("term", "").lower() == (c.get("name") or "").lower() for v in vs):
            bad_terms.append((c.get("concept_id"), "canonical missing"))
        for v in vs:
            if str(v.get("source", "")).startswith("rule:") and v.get("verified") is not False:
                bad_terms.append((c.get("concept_id"), "rule variant not marked unverified: " + str(v.get("term"))))
    check("terms.variants_valid", not bad_terms, str(bad_terms[:3]))
    check("terms.rule_variants_have_verified_flag", all("verified" in v for c in concepts for v in c.get("variants", [])))

    # query plan
    queries = qp.get("queries") or []
    qids = [q.get("query_id") for q in queries]
    check("query.unique_ids", len(qids) == len(set(qids)) and all(qids), "n=%d unique=%d" % (len(qids), len(set(qids))))
    check("query.have_required_fields", all(q.get("database") and q.get("query_string") for q in queries),
          "n=%d" % len(queries))
    bad_sub = [q.get("query_id") for q in queries if q.get("subquestion_id") and q.get("subquestion_id") not in sub_ids]
    check("query.subquestion_refs_valid", not bad_sub, str(bad_sub[:5]))
    case_qids = {q.get("query_id") for q in (case_summary.get("case_queries") or []) if q.get("query_id")}
    plan_qids = {q.get("query_id") for q in queries}
    check("query.provided_inputs_present", case_qids <= plan_qids or is_failed,
          "missing=" + ",".join(sorted(case_qids - plan_qids)))
    check("query.rounds_present", bool(qp.get("rounds")) or is_failed)
    check("query.performance_present", isinstance(qp.get("performance"), dict))

    # records & screening
    recs_doc = records_doc.get("records") or []
    check("records.count_matches_screening", len(recs_doc) == total, "%d vs %d" % (len(recs_doc), total))
    counts = screening.get("counts") or {}
    by_dec = {"include": 0, "maybe": 0, "exclude": 0}
    for r in records:
        if r.get("decision") in by_dec:
            by_dec[r["decision"]] += 1
    check("screening.counts_match", counts.get("total_records") == total and counts.get("include") == by_dec["include"]
          and counts.get("maybe") == by_dec["maybe"] and counts.get("exclude") == by_dec["exclude"],
          "%s vs %s" % (counts, by_dec))
    check("screening.unique_record_ids", len(rec_by_id) == total, "unique=%d total=%d" % (len(rec_by_id), total))
    check("screening.decisions_enum", all(r.get("decision") in DECISIONS for r in records))
    bad_prov = []
    for r in records:
        if not r.get("provenance"):
            bad_prov.append((r.get("record_id"), "no provenance"))
        for p in r.get("provenance") or []:
            if not (p.get("file") and p.get("pointer") is not None):
                bad_prov.append((r.get("record_id"), "provenance missing file/pointer"))
            elif not exists_rel(p.get("file")):
                bad_prov.append((r.get("record_id"), "missing file " + str(p.get("file"))))
    check("records.provenance_valid", not bad_prov, str(bad_prov[:4]))
    bad_inc = []
    for r in records:
        if r.get("decision") in ("include", "maybe"):
            if subs and not (r.get("subquestions") or []):
                bad_inc.append((r.get("record_id"), "no subquestion assigned"))
            if not (r.get("matched_terms") or r.get("concept_hits")):
                bad_inc.append((r.get("record_id"), "no matched terms"))
            if not r.get("reasons"):
                bad_inc.append((r.get("record_id"), "no reasons"))
            if r.get("decision") == "include" and (r.get("score") or 0) <= 0:
                bad_inc.append((r.get("record_id"), "non-positive score"))
    check("screening.include_maybe_have_evidence", not bad_inc, str(bad_inc[:4]))
    bad_exc = [r.get("record_id") for r in records if r.get("decision") == "exclude" and not r.get("decision_code")]
    check("screening.exclude_have_reason_code", not bad_exc, str(bad_exc[:5]))
    check("screening.every_record_has_reasons", all(r.get("reasons") for r in records))

    # CSV
    try:
        with (out / "screening.csv").open(encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        check("csv.row_count_matches", len(rows) == total, "%d vs %d" % (len(rows), total))
        check("csv.has_decision_column", (bool(rows) and "decision" in rows[0]) or (is_failed and not rows))
    except Exception as ex:  # noqa: BLE001
        check("csv.readable", False, str(ex))

    # duplicates
    dups = screening.get("duplicates") or []
    bad_dups = []
    for d in dups:
        if (d.get("n_raw") or 0) < 2 or not d.get("merge_evidence"):
            bad_dups.append((d.get("record_id"), "n_raw<2 or no merge evidence"))
        for h in d.get("hits") or []:
            if not exists_rel(h.get("file")):
                bad_dups.append((d.get("record_id"), "hit file missing"))
    check("duplicates.have_merge_evidence", not bad_dups, str(bad_dups[:4]))

    # coverage
    cov_subs = coverage.get("subquestions") or []
    check("coverage.subquestions_match", [c.get("subquestion_id") for c in cov_subs] == sub_ids or is_failed,
          "%d vs %d" % (len(cov_subs), len(sub_ids)))
    bad_cov = []
    for c in cov_subs:
        sid = c.get("subquestion_id")
        assigned = [r for r in records if sid in (r.get("subquestions") or [])]
        n_inc = sum(1 for r in assigned if r.get("decision") == "include")
        n_may = sum(1 for r in assigned if r.get("decision") == "maybe")
        if c.get("included") != n_inc or c.get("maybe") != n_may:
            bad_cov.append((sid, "counts %s/%s vs %d/%d" % (c.get("included"), c.get("maybe"), n_inc, n_may)))
        if c.get("status") not in ("covered", "partially_covered", "gap"):
            bad_cov.append((sid, "bad status"))
    check("coverage.counts_match_screening", not bad_cov, str(bad_cov[:3]))
    totals = coverage.get("totals") or {}
    check("coverage.totals_match", totals.get("included_records") == by_dec["include"] and
          totals.get("maybe_records") == by_dec["maybe"] and totals.get("records_screened") == total,
          str(totals))
    must = [c for c in cov_subs if c.get("priority") == "must"]
    if status == "ok":
        check("status.ok_requires_included_and_must_covered",
              by_dec["include"] > 0 and all(c.get("satisfied") for c in must) and total > 0,
              "include=%d must=%s" % (by_dec["include"], [(c.get("subquestion_id"), c.get("satisfied")) for c in must]))
    if is_failed:
        check("status.failed_requires_no_records_or_no_subs", total == 0 or not subs, "total=%d subs=%d" % (total, len(subs)))

    # stopping
    g = stopping.get("global") or {}
    check("stopping.global_decision", isinstance(g.get("decision"), str) and bool(g.get("decision")), g.get("decision"))
    stop_subs = stopping.get("subquestions") or []
    check("stopping.subquestions_cover_all", {s.get("subquestion_id") for s in stop_subs} == set(sub_ids) or is_failed,
          "%d vs %d" % (len(stop_subs), len(sub_ids)))
    bad_stop = [s.get("subquestion_id") for s in stop_subs if s.get("decision") not in STOP_DECISIONS]
    check("stopping.subquestion_decisions_enum", not bad_stop, str(bad_stop))
    check("stopping.has_round_iterations", bool(stopping.get("iterations")) or is_failed)
    check("stopping.has_criteria", bool(stopping.get("criteria")))

    # conflicts
    cf_list = conflicts.get("conflicts") or []
    bad_cf = []
    for c in cf_list:
        sides = c.get("sides") or {}
        if not (isinstance(sides, dict) and sides.get("a") and sides.get("b")):
            bad_cf.append((c.get("conflict_id"), "missing side"))
            continue
        for key in ("a", "b"):
            side = sides[key]
            rid = side.get("record_id")
            if rid not in rec_by_id:
                bad_cf.append((c.get("conflict_id"), "side record not in screening"))
            loc = side.get("locator") or {}
            if not (loc.get("file") and loc.get("pointer") is not None and exists_rel(loc.get("file"))):
                bad_cf.append((c.get("conflict_id"), "side locator invalid"))
        if c.get("status") != "unresolved":
            bad_cf.append((c.get("conflict_id"), "conflict not marked unresolved"))
        if "none" not in str(c.get("auto_resolution", "")).lower():
            bad_cf.append((c.get("conflict_id"), "auto_resolution does not say none"))
        for sid in c.get("subquestion_ids") or []:
            if sid not in sub_ids:
                bad_cf.append((c.get("conflict_id"), "unknown subquestion " + str(sid)))
    check("conflicts.sides_valid", not bad_cf, str(bad_cf[:4]))
    check("conflicts.n_conflicts_matches", conflicts.get("n_conflicts") == len(cf_list),
          "%s vs %d" % (conflicts.get("n_conflicts"), len(cf_list)))

    # evidence
    ev_subs = evidence.get("subquestions") or []
    check("evidence.subquestions_match", [e.get("subquestion_id") for e in ev_subs] == sub_ids or is_failed)
    bad_ev = []
    for e in ev_subs:
        for item in (e.get("included") or []) + (e.get("maybe") or []):
            r = rec_by_id.get(item.get("record_id"))
            if not r:
                bad_ev.append((e.get("subquestion_id"), "unknown record"))
                continue
            if r.get("decision") != item.get("decision"):
                bad_ev.append((e.get("subquestion_id"), "decision mismatch"))
            loc = item.get("locator") or {}
            if not (loc.get("file") and loc.get("pointer") is not None and exists_rel(loc.get("file"))):
                bad_ev.append((e.get("subquestion_id"), "invalid locator"))
    check("evidence.items_valid", not bad_ev, str(bad_ev[:4]))

    # report
    check("report.total_matches", ("总 %d 条记录" % total) in report or is_failed, "total=%d" % total)
    check("report.has_gaps_section", ("缺口" in report) or is_failed)
    check("report.has_limits_section", ("限制" in report) or is_failed)
    check("report.has_conflicts_section", ("冲突" in report) or is_failed)
    check("report.has_stopping_section", ("停止" in report) or is_failed)
    check("summary.non_empty", bool(result.get("summary")))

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
