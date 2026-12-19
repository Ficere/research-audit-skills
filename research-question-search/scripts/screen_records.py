#!/usr/bin/env python3
"""screen_records.py — screen EVERY deduplicated record against the question, with reasons.

For each record: concept coverage (using the expanded term table), title coverage, time-window
check, study-type check, known-paper check, stance/fixture/retraction flags -> include / maybe /
exclude + reason codes + matched terms + subquestion mapping + evidence role + extracted fields.
No record is silently dropped; `screening.json.records` has one row per unique record.

Output: work/screening.json
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import searchlib as L

INCLUDE_SCORE = 2.2
MAYBE_SCORE = 1.0


def variant_hit(text: str, term: str) -> bool:
    if L.contains_term(text, term):
        return True
    t = term.strip().lower()
    if t and re.fullmatch(r"[a-z0-9 \-]+", t) and not t.endswith("s"):
        return L.contains_term(text, term + "s")
    return False


def facet_hits(text: str, terms) -> list:
    out = []
    for ft in terms:
        if variant_hit(text, ft) and ft not in out:
            out.append(ft)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    w = Path(a.work)
    records_doc = L.read_json(w / "records.json") or {}
    breakdown = L.read_json(w / "question_breakdown.json") or {}
    terms_doc = L.read_json(w / "term_expansion.json") or {}
    plan = L.read_json(w / "query_plan_draft.json") or {}
    records = records_doc.get("records") or {}
    subs = breakdown.get("subquestions") or []
    constraints = breakdown.get("constraints") or {}
    yf, yt = constraints.get("year_from"), constraints.get("year_to")
    yf = int(yf) if isinstance(yf, (int, float)) or (isinstance(yf, str) and yf.isdigit()) else None
    yt = int(yt) if isinstance(yt, (int, float)) or (isinstance(yt, str) and yt.isdigit()) else None
    req_designs = set()
    for d in L.as_list(constraints.get("required_designs")) if hasattr(L, "as_list") else []:
        req_designs.add(L.study_type_class(str(d)))
    concepts = terms_doc.get("concepts") or []
    if not concepts:
        concepts = [{"concept_id": c["concept_id"], "name": c["name"],
                     "variants": [{"term": c["name"], "source": "case", "verified": False}]}
                    for c in breakdown.get("concepts", [])]
    concept_variants = {}
    for c in concepts:
        terms = [v["term"] for v in c.get("variants", [])]
        if not terms and c.get("name"):
            terms = [c["name"]]
        concept_variants[c["concept_id"]] = terms
    n_concepts = max(1, len(concept_variants))

    known = plan.get("known_papers") or []
    known_keys = set()
    for kn in known:
        if kn.get("doi"):
            known_keys.add("doi:" + L.norm_doi(kn["doi"]))
        if kn.get("title"):
            known_keys.add("title:" + L.title_core(kn["title"]))

    def record_is_known(rec):
        for kind, vals in (rec.get("ids") or {}).items():
            for v in vals:
                if kind + ":" + v in known_keys:
                    return True
        return ("title:" + L.title_core(rec.get("title") or "")) in known_keys

    out_records = []
    counts = {"include": 0, "maybe": 0, "exclude": 0}
    by_sub = {s["subquestion_id"]: {"include": 0, "maybe": 0, "exclude": 0} for s in subs}
    by_role = {}
    decision_log = []

    for rec_id, rec in sorted(records.items()):
        title = rec.get("title") or ""
        abstract = rec.get("abstract") or ""
        claim = rec.get("claim") or ""
        kw = " ".join(rec.get("keywords") or [])
        fields = rec.get("fields") or {}
        extra = " ".join(str(fields.get(k, "")) for k in ("population", "outcome", "intervention", "exposure", "comparison"))
        text_full = " ".join(x for x in (title, abstract, claim, kw, extra) if x)
        concept_hits = {}
        for cid, terms in concept_variants.items():
            hits = [t for t in terms if variant_hit(text_full, t)]
            if hits:
                concept_hits[cid] = hits
        concept_cov = len(concept_hits) / float(n_concepts)
        title_cov = sum(1 for cid, terms in concept_variants.items()
                        if any(variant_hit(title, t) for t in terms)) / float(n_concepts)
        matched_terms = sorted({t for hits in concept_hits.values() for t in hits})
        year = rec.get("year")
        wrong_time = bool(year and ((yf and year < yf) or (yt and year > yt)))
        in_time = bool(year and not wrong_time) if (yf or yt) else bool(year)
        stc = rec.get("study_type_class") or "unknown"
        design_ok = bool(req_designs and stc in req_designs)
        known_paper = record_is_known(rec)
        stance = rec.get("stance") or "unknown"
        score = 3.0 * concept_cov + 2.0 * title_cov
        score += 0.5 if abstract else -0.25
        score += 0.25 if in_time else 0.0
        score += 0.75 if design_ok else 0.0
        score += 0.25 if claim else 0.0
        score += 1.5 if known_paper else 0.0
        score += 0.25 if stance in ("positive", "negative", "null") else 0.0
        reasons = []
        if concept_hits:
            reasons.append({"code": "matched_concepts",
                            "detail": "matched %d/%d concepts: %s" % (
                                len(concept_hits), n_concepts,
                                ", ".join(c + "(" + "/".join(h[:3]) + ")" for c, h in concept_hits.items()))})
        if wrong_time:
            reasons.append({"code": "wrong_timeframe",
                            "detail": "year %s outside requested window %s-%s" % (year, yf or "-", yt or "-")})
        if rec.get("retracted"):
            reasons.append({"code": "retracted_record", "detail": "record is marked retracted"})
        if rec.get("fixture"):
            reasons.append({"code": "input_fixture",
                            "detail": "; ".join(rec.get("fixture_notes") or ["labelled input fixture"])})
        if len(rec.get("raw_ids") or []) > 1:
            reasons.append({"code": "duplicate_exports",
                            "detail": "merged %d duplicate export rows (queries: %s)" % (
                                len(rec["raw_ids"]), ", ".join(rec.get("query_ids") or []))})
        if rec.get("retracted"):
            decision = "exclude"
            why = "retracted_record"
        elif wrong_time and concept_cov < 0.9:
            decision = "exclude"
            why = "wrong_timeframe"
        elif concept_cov < 0.25:
            decision = "exclude"
            why = "off_topic"
        elif concept_cov >= 0.5 and score >= INCLUDE_SCORE:
            if not abstract and concept_cov < 0.75:
                decision, why = "maybe", "insufficient_metadata"
            else:
                decision, why = "include", "relevance_threshold_met"
        elif concept_cov >= 0.25 and score >= MAYBE_SCORE:
            decision, why = "maybe", "partial_concept_coverage"
        else:
            decision, why = "exclude", "low_relevance"
        if known_paper and decision == "exclude" and concept_cov >= 0.25:
            decision, why = "maybe", "known_paper_needs_review"
            reasons.append({"code": "known_paper",
                            "detail": "matches a case-provided known paper but scored below include threshold"})
        reasons.append({"code": why, "detail": "decision=%s score=%.2f concept_cov=%.2f title_cov=%.2f" % (
            decision, score, concept_cov, title_cov)})

        # subquestion mapping
        sub_scores = []
        for s in subs:
            facet = s.get("facet", "core")
            fhits = facet_hits(text_full, s.get("facet_terms") or [])
            ss = 2.0 * concept_cov + 0.75 * len(fhits)
            if in_time:
                ss += 0.25
            if design_ok:
                ss += 0.5
            if facet == "counter" and stance in ("negative", "null"):
                ss += 1.0
            if facet == "core" and concept_cov >= 0.5:
                ss += 0.5
            if facet == "methods" and any(variant_hit(text_full, t) for t in
                                          ("dataset", "benchmark", "method", "measure", "evaluation")):
                ss += 0.5
            mech_hit = any(variant_hit(text_full, t) for t in
                           ("mechanism", "pathway", "transfer", "representation", "mediate"))
            if facet == "mechanism" and mech_hit:
                ss += 0.75
            if facet == "core":
                signal = concept_cov >= 0.5
            elif facet == "mechanism":
                signal = bool(fhits) or mech_hit
            elif facet == "methods":
                signal = bool(fhits) or any(variant_hit(text_full, t) for t in
                                            ("dataset", "benchmark", "method", "measure", "evaluation", "metric"))
            elif facet == "counter":
                signal = bool(fhits) or stance in ("negative", "null")
            else:
                signal = bool(fhits)
            sub_scores.append({"subquestion_id": s["subquestion_id"], "score": round(ss, 3),
                               "facet": facet, "facet_hits": fhits, "signal": bool(signal)})
        sub_scores.sort(key=lambda x: (-x["score"], x["subquestion_id"]))
        qualified = [x for x in sub_scores if x["signal"] and
                     x["score"] >= (2.2 if x["facet"] == "core" else 1.0)]
        assigned = []
        core_q = next((x for x in qualified if x["facet"] == "core"), None)
        if core_q:
            assigned.append(core_q)
        for x in qualified:
            if len(assigned) >= 3:
                break
            if x not in assigned:
                assigned.append(x)
        if decision in ("include", "maybe") and not assigned:
            core_best = next((x for x in sub_scores if x["facet"] == "core"), None)
            if core_best and concept_cov >= 0.5:
                assigned = [core_best]
            elif sub_scores:
                assigned = [sub_scores[0]]
        if decision == "exclude":
            assigned = []
        sub_ids = [x["subquestion_id"] for x in assigned]

        # evidence role
        if decision == "exclude":
            role = "excluded"
        elif stance in ("negative", "null") and any(s["facet"] == "counter" for s in subs
                                                   if s["subquestion_id"] in sub_ids):
            role = "counter_evidence"
        elif stc in ("review", "systematic_review", "meta_analysis", "survey"):
            role = "review_or_background"
        elif any(s.get("facet") == "methods" for s in subs if s["subquestion_id"] in sub_ids):
            role = "method_or_data_evidence"
        elif decision == "include" and concept_cov >= 0.75 and rec.get("study_rank", 0) >= 3:
            role = "direct_evidence"
        else:
            role = "possibly_relevant"
        span = L.best_span(abstract or title, matched_terms or [title])
        extracted = {
            "study_type": rec.get("study_type") or "", "study_type_class": stc,
            "sample_size": rec.get("sample_size"), "sample_size_source": rec.get("sample_size_source"),
            "year": year, "stance": stance, "stance_text": rec.get("stance_text", ""),
            "claim": claim[:400], "outcome": rec.get("outcome", ""), "population": rec.get("population", ""),
            "extraction": "explicit_fields+regex" if rec.get("sample_size") else "fields_or_abstract",
        }
        out = dict(rec)
        out.update({
            "concept_hits": concept_hits, "concept_coverage": round(concept_cov, 3),
            "title_coverage": round(title_cov, 3), "matched_terms": matched_terms,
            "score": round(score, 3), "decision": decision, "decision_code": why,
            "reasons": reasons, "subquestions": sub_ids, "subquestion_scores": sub_scores,
            "evidence_role": role, "evidence_span": span,
            "extracted": extracted,
            "flags": sorted(set(rec.get("flags", []) + (["wrong_timeframe"] if wrong_time else []))),
        })
        out_records.append(out)
        counts[decision] += 1
        by_role[role] = by_role.get(role, 0) + 1
        for sid in sub_ids:
            if sid in by_sub:
                by_sub[sid][decision] += 1
        decision_log.append({"record_id": rec_id, "primary_id": rec.get("primary_id", ""),
                             "decision": decision, "code": why, "score": round(score, 3)})

    screening = {
        "schema": "research-screening/1.0", "case_id": breakdown.get("case_id") or "",
        "counts": {"total_records": len(out_records), **counts, "by_role": by_role},
        "by_subquestion": by_sub,
        "rules": {
            "include": "concept_coverage>=0.5 AND score>=%.1f (and not retracted/wrong timeframe)" % INCLUDE_SCORE,
            "maybe": "concept_coverage>=0.25 AND score>=%.1f, or include with thin metadata" % MAYBE_SCORE,
            "exclude": "retracted, wrong timeframe (concept coverage<0.9), off_topic (concept coverage<0.25), or low relevance",
            "score": "3*concept_coverage + 2*title_coverage + 0.5 abstract - 0.25 no-abstract + 0.25 in-time "
                     "+ 0.75 design-match + 0.25 claim + 1.5 known-paper + 0.25 explicit stance",
            "all_records_screened": True,
        },
        "records": out_records,
        "duplicates": records_doc.get("duplicates") or [],
    }
    L.write_json(w / "screening.json", screening)
    print("SCREEN total=%d include=%d maybe=%d exclude=%d fixture=%d retracted=%d roles=%s" % (
        len(out_records), counts["include"], counts["maybe"], counts["exclude"],
        sum(1 for r in out_records if r.get("fixture")), sum(1 for r in out_records if r.get("retracted")),
        ",".join("%s=%d" % kv for kv in sorted(by_role.items()))))
    print("SCREEN by_subquestion=%s" % ", ".join("%s:%d/%d/%d" % (
        sid, v["include"], v["maybe"], v["exclude"]) for sid, v in by_sub.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
