#!/usr/bin/env python3
"""Evidence / answer gate for the research-file-semantic-search skill.

Checks (errors block delivery, warnings are reported):
  E1 every case question has a search result; ids unique
  E2 every hit maps to a real document block; sha256/page/section/block_id agree
  E3 every quote is verbatim in its block and quote_start/quote_end are consistent
  E4 hard filters are respected by every hit; relaxed candidates never count as answers
  E5 duplicate copies / old versions are not labelled independent; independent hits are canonical
  E6 answer_plan claims cite existing hit_ids of the same question; numbers in claims are backed by
     the cited quotes or the question/filters; answered/not_found status is consistent
  E7 internal consistency: independent source count = distinct works of independent hits
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from skilllib import (contains_quote, find_quote_span, norm_key, norm_text, read_json, read_jsonl, tokens)  # noqa: E402
from search import apply_filters, doc_view  # noqa: E402


def load_answer_plan(work):
    plan = read_json(Path(work) / "answer_plan.json", None)
    if plan is None:
        return {}, False
    items = []
    if isinstance(plan, list):
        items = plan
    elif isinstance(plan, dict):
        for k in ("answers", "questions", "answers_by_question", "results", "answer_plan"):
            if isinstance(plan.get(k), list):
                items = plan[k]
                break
            if isinstance(plan.get(k), dict):
                items = [dict(v, id=kk) if isinstance(v, dict) else {"id": kk, "answer": v} for kk, v in plan[k].items()]
                break
        if not items and all(isinstance(v, dict) for v in plan.values()):
            items = [dict(v, id=kk) for kk, v in plan.items()]
    by_id = {}
    for it in items:
        if isinstance(it, dict):
            qid = str(it.get("id") or it.get("question_id") or it.get("qid") or "")
            if qid:
                by_id[qid] = it
    return by_id, True


def numbers_in(text):
    return set(re.findall(r"(?<!\w)\d+(?:\.\d+)?%?", str(text or "")))


def verify(work, verbose=True):
    work = Path(work)
    errors, warnings, checks = [], [], []

    def err(code, msg):
        errors.append({"code": code, "message": msg})

    def warn(code, msg):
        warnings.append({"code": code, "message": msg})

    docs_obj = read_json(work / "library" / "documents.json", {}) or {}
    docs = {d["doc_id"]: d for d in docs_obj.get("documents") or []}
    blocks = read_jsonl(work / "library" / "blocks.jsonl")
    bmap = {b["block_id"]: b for b in blocks}
    versions = read_json(work / "library" / "versions.json", {}) or {}
    membership = versions.get("doc_membership") or {}
    works = {w["work_id"]: w for w in versions.get("works") or []}
    sr = read_json(work / "search_results.json", {}) or {}
    results = {r["id"]: r for r in sr.get("questions") or []}
    qobj = read_json(work / "questions.json", {}) or {}
    case_qs = qobj.get("questions") or []
    manifest = read_json(work / "input_manifest.json", {}) or {}
    plan, plan_present = load_answer_plan(work)

    views = {}
    for did, d in docs.items():
        m = membership.get(did) or {}
        w = works.get(m.get("work_id")) or {}
        views[did] = doc_view(d, m, w)

    # E1
    if case_qs:
        for q in case_qs:
            if q["id"] not in results:
                err("E1_missing_question", "question %s has no search result" % q["id"])
    if not results:
        warn("E1_no_results", "search_results.json has no questions (run search.py)")
    seen = set()
    for rid in results:
        if rid in seen:
            err("E1_duplicate_id", "duplicate question id %s" % rid)
        seen.add(rid)
    checks.append("E1 questions/results: %d case questions, %d results" % (len(case_qs), len(results)))

    n_hits = 0
    for rid, r in results.items():
        hits = r.get("hits") or []
        hit_ids = {h.get("hit_id") for h in hits}
        filters = r.get("filters") or {}
        # E4: re-apply filters
        passed, audit = apply_filters(list(views.values()), filters)
        passed_ids = {v["doc_id"] for v in passed}
        if r.get("filter_audit"):
            fa = r["filter_audit"]
            if fa.get("total_docs") != len(views):
                warn("E4_audit_total", "%s filter_audit.total_docs=%s but library has %d docs" % (rid, fa.get("total_docs"), len(views)))
            if fa.get("passed") != len(passed):
                err("E4_audit_passed", "%s filter_audit.passed=%s but recomputation gives %d" % (rid, fa.get("passed"), len(passed)))
        # E2/E3/E4/E5 per hit
        for h in hits:
            n_hits += 1
            hid = h.get("hit_id") or "?"
            did = h.get("doc_id")
            if did not in docs:
                err("E2_unknown_doc", "%s: doc %s not in library" % (hid, did))
                continue
            d = docs[did]
            b = bmap.get(h.get("block_id"))
            if not b:
                err("E2_unknown_block", "%s: block %s not found" % (hid, h.get("block_id")))
                continue
            if b.get("doc_id") != did:
                err("E2_block_doc_mismatch", "%s: block %s belongs to %s not %s" % (hid, b["block_id"], b.get("doc_id"), did))
            if h.get("sha256") != d.get("sha256"):
                err("E3_sha_mismatch", "%s: hit sha256 != document sha256" % hid)
            if h.get("section") != b.get("section"):
                err("E2_section_mismatch", "%s: hit section=%r block section=%r" % (hid, h.get("section"), b.get("section")))
            if h.get("page") != b.get("page"):
                err("E2_page_mismatch", "%s: hit page=%r block page=%r" % (hid, h.get("page"), b.get("page")))
            quote = h.get("quote") or ""
            if not quote.strip():
                err("E3_empty_quote", "%s: empty quote" % hid)
            elif not contains_quote(b.get("text") or "", quote):
                err("E3_quote_not_verbatim", "%s: quote not found verbatim in block %s" % (hid, b["block_id"]))
            else:
                span = find_quote_span(b.get("text") or "", quote)
                if span and (h.get("quote_start"), h.get("quote_end")) != span:
                    # accept contained span if quote is normalized-equal to the stored span
                    qs, qe = h.get("quote_start"), h.get("quote_end")
                    if not (isinstance(qs, int) and isinstance(qe, int) and norm_text((b.get("text") or "")[qs:qe]) == norm_text(quote)):
                        err("E3_quote_offsets", "%s: quote_start/end do not delimit the quote (expected %s)" % (hid, span))
            if did not in passed_ids:
                err("E4_filter_violation", "%s: hit %s (%s) violates hard filters %s" % (rid, hid, h.get("path"), json.dumps(filters, ensure_ascii=False)))
            mem = membership.get(did) or {}
            if h.get("work_id") != mem.get("work_id"):
                err("E5_work_mismatch", "%s: hit work_id %r != membership %r" % (hid, h.get("work_id"), mem.get("work_id")))
            if bool(h.get("independent")) != bool(mem.get("independent")):
                err("E5_independence_mismatch", "%s: hit independent=%r but membership says %r" % (hid, h.get("independent"), mem.get("independent")))
            if h.get("independent") and did != mem.get("canonical_doc_id"):
                err("E5_independent_not_canonical", "%s: hit marked independent but doc is not canonical" % hid)
            if h.get("evidence_group") != (mem.get("work_id") or did):
                err("E5_evidence_group", "%s: evidence_group should be %s" % (hid, mem.get("work_id") or did))
            for other in h.get("also_in") or []:
                if other.get("doc_id") == mem.get("canonical_doc_id") and did != mem.get("canonical_doc_id"):
                    err("E5_canonical_in_also_in", "%s: canonical doc listed in also_in but hit is from another version" % hid)
        # E6 status consistency
        st = r.get("status")
        if not hits and st in ("answered",):
            err("E6_status_without_hits", "%s: status=answered with no hits" % rid)
        if hits and st in ("not_found", "needs_review"):
            err("E6_hits_with_notfound", "%s: status=%s but %d hits exist" % (rid, st, len(hits)))
        if not hits and st in ("not_found", "needs_review"):
            if st == "not_found" and not (r.get("filter_blockers") or r.get("reason")):
                warn("E6_notfound_no_reason", "%s: not_found without filter_blockers/reason" % rid)
        # relaxation preview must not be used as answer
        rp = r.get("relaxation_preview")
        if rp is not None:
            if rp.get("used_as_answer") is not False:
                err("E4_relaxation_marked_answer", "%s: relaxation_preview.used_as_answer must be false" % rid)
            qkeys = {(h.get("doc_id"), norm_key(h.get("quote") or "")) for h in hits}
            for c in rp.get("candidates") or []:
                # only a problem if the relaxed candidate violates the hard filters yet is cited as an answer
                if c.get("doc_id") not in passed_ids and (c.get("doc_id"), norm_key(c.get("quote") or "")) in qkeys:
                    err("E4_relaxation_in_answers", "%s: a filter-violating relaxation candidate appears in answer hits" % rid)
        # E7 independent count
        indep_works = sorted({h.get("work_id") for h in hits if h.get("independent")})
        ie = r.get("independent_evidence") or {}
        if ie.get("count") != len(indep_works) or sorted(ie.get("distinct_works") or []) != indep_works:
            err("E7_independent_count", "%s: independent_evidence %r != recomputed works %r" % (rid, ie, indep_works))
        # E6 agent answer plan
        pa = plan.get(rid)
        if pa:
            claims = pa.get("claims") or []
            if isinstance(claims, str):
                claims = [{"text": claims}]
            if not isinstance(claims, list):
                err("E6_claims_shape", "%s: claims must be a list" % rid)
                claims = []
            qnums = numbers_in(r.get("question") or "") | numbers_in(json.dumps(filters, ensure_ascii=False))
            for ci, c in enumerate(claims, start=1):
                if not isinstance(c, dict):
                    err("E6_claim_shape", "%s claim %d: must be an object with text+hit_ids" % (rid, ci))
                    continue
                ctext = str(c.get("text") or c.get("claim") or "").strip()
                cids = c.get("hit_ids") or c.get("citations") or c.get("evidence_hit_ids") or []
                if isinstance(cids, str):
                    cids = [cids]
                if not ctext:
                    err("E6_claim_empty", "%s claim %d: empty text" % (rid, ci))
                if not cids:
                    err("E6_claim_no_hit", "%s claim %d: missing hit_ids" % (rid, ci))
                for cid in cids:
                    if cid not in hit_ids:
                        err("E6_claim_bad_hit", "%s claim %d: hit_id %s not among this question's hits" % (rid, ci, cid))
                cited = [h for h in hits if h.get("hit_id") in set(cids)]
                if cited:
                    support_text = " ".join((h.get("quote") or "") + " " + (h.get("section") or "") + " " + (h.get("title") or "")
                                            for h in cited)
                    nums = numbers_in(ctext)
                    missing = [n for n in nums if n not in set(re.findall(r"(?<!\w)\d+(?:\.\d+)?%?", support_text)) and n not in qnums]
                    if missing:
                        err("E6_claim_unsupported_number", "%s claim %d: numbers %s not found in cited quotes or question/filters" % (rid, ci, missing))
                    overlap = set(tokens(ctext)) & set(tokens(support_text))
                    if not overlap:
                        warn("E6_claim_low_overlap", "%s claim %d: no lexical overlap with cited quotes (check cross-lingual fidelity)" % (rid, ci))
            pstatus = pa.get("status")
            if pstatus and pstatus not in ("answered", "partial", "not_found", "needs_review"):
                err("E6_plan_status", "%s: unknown plan status %r" % (rid, pstatus))
            if pstatus in ("answered", "partial") and not hits:
                err("E6_plan_answered_no_hits", "%s: plan says %s but search found no hits" % (rid, pstatus))
        elif plan_present:
            warn("E6_plan_missing_question", "%s: answer_plan has no entry; compose will emit evidence-only answer" % rid)
    # answer_plan ids not in results
    for pid in plan:
        if pid not in results:
            err("E6_plan_unknown_id", "answer_plan id %s is not a question in search_results.json" % pid)
    checks.append("hits checked: %d" % n_hits)
    out = {"errors": errors, "warnings": warnings, "checks": checks, "hits": n_hits,
           "questions": len(results), "answer_plan_present": plan_present}
    if verbose:
        for e in errors:
            print("ERROR [%s] %s" % (e["code"], e["message"]))
        for w in warnings:
            print("WARN  [%s] %s" % (w["code"], w["message"]))
        print("CHECKS:", "; ".join(checks))
        print("VERIFY:", "PASS" if not errors else "FAIL", "(%d errors, %d warnings)" % (len(errors), len(warnings)))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    res = verify(args.work)
    return 0 if not res["errors"] else 1


if __name__ == "__main__":
    sys.exit(main())
