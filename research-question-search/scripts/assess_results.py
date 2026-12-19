#!/usr/bin/env python3
"""assess_results.py — coverage per subquestion, query performance, stopping decisions and conflicts.

Outputs:
  work/coverage.json          per-subquestion coverage, gaps, next-query suggestions
  work/query_performance.json per-query hits / unique contribution / precision + per-round stats
  work/stopping.json          per-round marginal yield, per-subquestion and global stop decisions
  work/conflicts.json         explicit opposing stances and case-provided fixture conflicts (unresolved)

Nothing is auto-resolved: conflicting sides are both retained and escalated for human review.
"""
from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import searchlib as L


def locator(rec):
    prov = (rec.get("provenance") or [])[:1]
    if prov:
        p = prov[0]
        return {"file": p.get("file", ""), "pointer": p.get("pointer", ""),
                "database": p.get("database", ""), "query_id": p.get("query_id", ""),
                "rank": p.get("rank")}
    return {"file": "", "pointer": "", "database": "", "query_id": "", "rank": None}


def evidence_strength(rec):
    return (rec.get("study_rank") or 0, rec.get("sample_size") or 0, rec.get("year") or 0)


def side_of(rec, stance_override=None):
    return {
        "record_id": rec.get("record_id"), "primary_id": rec.get("primary_id"),
        "title": rec.get("title"), "year": rec.get("year"),
        "study_type": rec.get("study_type") or rec.get("study_type_class") or "",
        "study_type_class": rec.get("study_type_class") or "unknown",
        "sample_size": rec.get("sample_size"),
        "stance": stance_override or rec.get("stance") or "unknown",
        "claim": (rec.get("claim") or rec.get("stance_text") or "")[:300],
        "fixture": bool(rec.get("fixture")),
        "locator": locator(rec),
    }


RESOLUTION_HINTS = [
    "pre-registered replication with a harmonized outcome definition",
    "head-to-head comparison on the same datasets/population and evaluation metric",
    "full-text/methods check for sample size, confounding and analysis choices",
    "subgroup analysis testing whether the disagreement is explained by population, dose or design",
    "systematic review / meta-analysis quantifying heterogeneity",
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    w = Path(a.work)
    case = L.read_json(Path(a.input) / "case.json") or {}
    breakdown = L.read_json(w / "question_breakdown.json") or {}
    terms_doc = L.read_json(w / "term_expansion.json") or {}
    plan = L.read_json(w / "query_plan_draft.json") or {}
    screening = L.read_json(w / "screening.json") or {}
    records = screening.get("records") or []
    by_id = {r["record_id"]: r for r in records}
    subs = breakdown.get("subquestions") or []
    constraints = breakdown.get("constraints") or {}
    req_designs = {L.study_type_class(str(d)) for d in L.as_list(constraints.get("required_designs"))}
    concept_ids = [c["concept_id"] for c in (terms_doc.get("concepts") or [])]
    concept_names = {c["concept_id"]: c["name"] for c in (terms_doc.get("concepts") or [])}

    # ---------------- query performance
    queries = plan.get("queries") or []
    perf = []
    by_query = {}
    for q in queries:
        qid = q["query_id"]
        hit_records = [r for r in records if qid in (r.get("query_ids") or [])]
        dup_hits = sum(1 for r in records for p in (r.get("provenance") or []) if p.get("query_id") == qid)
        inc = sum(1 for r in hit_records if r["decision"] == "include")
        may = sum(1 for r in hit_records if r["decision"] == "maybe")
        exc = sum(1 for r in hit_records if r["decision"] == "exclude")
        entry = {
            "query_id": qid, "provided": q.get("provided", False), "round": q.get("round", 1),
            "database": q.get("database", ""), "subquestion_id": q.get("subquestion_id", ""),
            "query_string": q.get("query_string", ""), "purpose": q.get("purpose", ""),
            "status": q.get("status", "planned"),
            "raw_hits": dup_hits, "unique_records": len(hit_records),
            "include": inc, "maybe": may, "exclude": exc,
            "precision": round((inc + may) / len(hit_records), 3) if hit_records else 0.0,
            "produced_no_records": len(hit_records) == 0,
        }
        perf.append(entry)
        by_query[qid] = entry
    db_stats = defaultdict(lambda: {"queries": 0, "unique_records": 0, "included_hits": 0})
    for e in perf:
        d = db_stats[e["database"] or "unspecified"]
        d["queries"] += 1
        d["unique_records"] += e["unique_records"]
        d["included_hits"] += e["include"]
    # per-round sequential marginal yield
    query_round = {q["query_id"]: int(q.get("round") or 1) for q in queries}
    rounds_present = sorted({int(q.get("round") or 1) for q in queries})
    seen = set()
    round_stats = []
    for r in rounds_present:
        qids = [q["query_id"] for q in queries if int(q.get("round") or 1) == r]
        hit = [rec for rec in records if any(p.get("query_id") in qids for p in (rec.get("provenance") or []))]
        hit_ids = {rec["record_id"] for rec in hit}
        new = hit_ids - seen
        new_inc = [rec for rec in hit if rec["record_id"] in new and rec["decision"] == "include"]
        marginal = round(len(new) / max(1, len(hit_ids)), 3) if hit_ids else 0.0
        round_stats.append({
            "round": r, "query_ids": qids,
            "provided": sum(1 for q in queries if q["query_id"] in qids and q.get("provided")),
            "planned": sum(1 for q in queries if q["query_id"] in qids and not q.get("provided")),
            "records_hit": len(hit_ids), "new_unique_records": len(new),
            "new_included_records": len(new_inc), "marginal_yield_new_of_hit": marginal,
            "executed": bool(hit_ids) or any(q.get("provided") for q in queries if q["query_id"] in qids),
        })
        seen |= hit_ids
    total_unique = len(records)
    query_perf_doc = {
        "schema": "research-query-performance/1.0", "case_id": breakdown.get("case_id") or "",
        "queries": perf,
        "by_database": {k: dict(v) for k, v in sorted(db_stats.items())},
        "by_round": round_stats,
        "totals": {"queries": len(queries), "provided": sum(1 for q in queries if q.get("provided")),
                   "planned": sum(1 for q in queries if not q.get("provided")),
                   "queries_without_records": sum(1 for e in perf if e["produced_no_records"]),
                   "unique_records": total_unique,
                   "records_with_provenance": sum(1 for r in records if r.get("provenance"))},
        "notes": ["precision = (include+maybe)/unique_records hit by the query; it is a screening proxy, not ground truth",
                  "marginal_yield_new_of_hit = new unique records in a round / all records hit in that round"],
    }

    # ---------------- coverage
    cov_subs = []
    for s in subs:
        sid = s["subquestion_id"]
        assigned = [r for r in records if sid in (r.get("subquestions") or [])]
        inc = [r for r in assigned if r["decision"] == "include"]
        may = [r for r in assigned if r["decision"] == "maybe"]
        direct = [r for r in inc if r.get("evidence_role") == "direct_evidence"]
        counter = [r for r in assigned if r.get("evidence_role") == "counter_evidence"]
        reviews = [r for r in inc if r.get("evidence_role") == "review_or_background"]
        methods = [r for r in inc if r.get("evidence_role") == "method_or_data_evidence"]
        min_records = int(s.get("min_records") or (2 if s.get("priority") == "must" else 1))
        concepts_covered = sorted({cid for r in inc + may for cid in (r.get("concept_hits") or {})})
        missing_concepts = [cid for cid in concept_ids if cid not in concepts_covered]
        design_hit = sorted({r.get("study_type_class") for r in inc if r.get("study_type_class")})
        design_gap = bool(req_designs) and not (set(design_hit) & req_designs)
        satisfied = len(inc) >= min_records and not design_gap
        if satisfied:
            status = "covered"
        elif len(inc) + len(may) >= min_records or len(inc) >= 1:
            status = "partially_covered"
        else:
            status = "gap"
        gaps = []
        if len(inc) < min_records:
            gaps.append("only %d included record(s); requirement is %d" % (len(inc), min_records))
        if status == "gap":
            gaps.append("no included record assigned to this subquestion")
        if missing_concepts:
            gaps.append("concepts not covered by assigned records: " + ", ".join(
                "%s(%s)" % (c, concept_names.get(c, c)) for c in missing_concepts))
        if design_gap:
            gaps.append("required study design(s) not covered: " + ", ".join(sorted(req_designs)))
        if s.get("facet") == "counter" and not counter:
            gaps.append("no counter-evidence / negative result assigned")
        if not inc and may:
            gaps.append("records exist only at 'maybe' confidence; full text or methods check needed")
        next_queries = []
        if missing_concepts:
            for cid in missing_concepts[:3]:
                names = [v["term"] for v in next((c.get("variants") for c in terms_doc.get("concepts", [])
                                                  if c["concept_id"] == cid), [])][:3]
                next_queries.append("add/expand synonyms for %s: (%s)" % (concept_names.get(cid, cid), " OR ".join(names)))
        if status != "covered":
            ft = s.get("facet_terms") or []
            next_queries.append("run facet-specific query for %s with (%s)" % (
                sid, " OR ".join((ft or s.get("facet_terms") or ["limitation"])[:4])))
        if not counter:
            next_queries.append("search negative results / null findings: %s AND (no effect OR negative OR limitation)" % sid)
        if design_gap:
            next_queries.append("search for a %s study on this subquestion" % " / ".join(sorted(req_designs)))
        cov_subs.append({
            "subquestion_id": sid, "question": s.get("text", ""), "facet": s.get("facet", "core"),
            "priority": s.get("priority", "should"), "status": status,
            "min_records": min_records, "assigned": len(assigned),
            "included": len(inc), "maybe": len(may), "direct_evidence": len(direct),
            "counter_evidence": len(counter), "reviews": len(reviews), "method_evidence": len(methods),
            "records": [{"record_id": r["record_id"], "decision": r["decision"],
                         "evidence_role": r.get("evidence_role"), "title": r.get("title"),
                         "year": r.get("year")} for r in assigned],
            "concepts_covered": concepts_covered, "missing_concepts": missing_concepts,
            "designs_covered": design_hit, "design_gap": design_gap,
            "satisfied": satisfied, "gaps": gaps, "next_queries": next_queries[:5],
        })
    must = [c for c in cov_subs if c["priority"] == "must"]
    coverage = {
        "schema": "research-coverage/1.0", "case_id": breakdown.get("case_id") or "",
        "constraints": constraints, "subquestions": cov_subs,
        "totals": {
            "subquestions": len(subs), "must": len(must),
            "covered": sum(1 for c in cov_subs if c["status"] == "covered"),
            "partially_covered": sum(1 for c in cov_subs if c["status"] == "partially_covered"),
            "gap": sum(1 for c in cov_subs if c["status"] == "gap"),
            "must_gaps": [c["subquestion_id"] for c in must if c["status"] == "gap"],
            "must_uncovered": [c["subquestion_id"] for c in must if not c["satisfied"]],
            "records_screened": len(records),
            "included_records": sum(1 for r in records if r["decision"] == "include"),
            "maybe_records": sum(1 for r in records if r["decision"] == "maybe"),
        },
        "gaps": [{"subquestion_id": c["subquestion_id"], "gaps": c["gaps"], "next_queries": c["next_queries"]}
                 for c in cov_subs if c["gaps"]],
    }

    # ---------------- conflicts
    conflicts = []
    seen_pairs = set()

    def add_conflict(sub_ids, a, b, ctype, source, fixture, why, extra=None):
        key = (tuple(sorted(sub_ids)), a.get("record_id"), b.get("record_id"))
        if key in seen_pairs:
            return
        seen_pairs.add(key)
        cid = "cf_" + L.sha256_text("|".join(map(str, [sub_ids, a.get("record_id"), b.get("record_id")])))[:10]
        entry = {
            "conflict_id": cid, "subquestion_ids": list(sub_ids), "type": ctype, "source": source,
            "fixture": bool(fixture or a.get("fixture") or b.get("fixture")),
            "why_conflict": why, "sides": {"a": a, "b": b},
            "status": "unresolved", "auto_resolution": "none (both sides retained; human review required)",
            "what_would_resolve": RESOLUTION_HINTS,
        }
        if extra:
            entry.update(extra)
        conflicts.append(entry)

    for s in subs:
        sid = s["subquestion_id"]
        assigned = [r for r in records if sid in (r.get("subquestions") or []) and r["decision"] in ("include", "maybe")]
        pos = [r for r in assigned if r.get("stance") == "positive"]
        opp = [r for r in assigned if r.get("stance") in ("negative", "null")]
        if pos and opp:
            a = max(pos, key=evidence_strength)
            b = max(opp, key=evidence_strength)
            add_conflict([sid], side_of(a), side_of(b), "directional", "detected from explicit stance/claim fields",
                         a.get("fixture") or b.get("fixture"),
                         "positive finding vs negative/null finding on the same subquestion; stances were "
                         "classified from explicit stance fields or claim/title text",
                         {"detection": {"positive_record": a["record_id"], "opposing_record": b["record_id"],
                                        "rule": "stance_class in {positive} vs {negative,null}"}})
    # case-provided conflicts/opinions (may be labelled input fixtures)
    raw_conflicts = []
    for k in ("conflicts", "opinions", "disagreements", "fixture_conflicts", "conflicting_opinions"):
        if isinstance(case.get(k), list):
            raw_conflicts.extend(case[k])

    def find_record(spec):
        if isinstance(spec, int):
            return records[spec] if 0 <= spec < len(records) else None
        if isinstance(spec, str):
            spec = {"id": spec}
        if not isinstance(spec, dict):
            return None
        rid = spec.get("record_id") or spec.get("record") or spec.get("id")
        if rid in by_id:
            return by_id[rid]
        for r in records:
            for kind, vals in (r.get("ids") or {}).items():
                for v in vals:
                    for key in (kind, kind + "_id"):
                        if spec.get(key) and str(spec[key]).lower() == str(v).lower():
                            return r
            if spec.get("doi") and L.norm_doi(spec["doi"]) in (r.get("ids") or {}).get("doi", []):
                return r
            if spec.get("title") and L.title_core(spec["title"]) == L.title_core(r.get("title") or ""):
                return r
        return None

    for raw in raw_conflicts:
        if not isinstance(raw, dict):
            continue
        sides = raw.get("sides") or raw.get("opinions") or raw.get("records") or []
        mapped = []
        for sp in sides:
            rec = find_record(sp)
            if rec:
                stance = sp.get("stance") if isinstance(sp, dict) else None
                mapped.append(side_of(rec, stance))
        if len(mapped) < 2:
            continue
        sid_decl = raw.get("subquestion_id") or raw.get("subquestion")
        sub_ids = [str(sid_decl)] if sid_decl else []
        if not sub_ids:
            topics = " ".join(str(raw.get(k) or "") for k in ("topic", "question", "description")) + " " + \
                     " ".join(str(m.get("title") or "") for m in mapped)
            best, bs = None, 0.0
            for s in subs:
                sc = sum(1.0 for cid in s.get("concepts", []) if any(
                    L.contains_term(topics, v["term"]) for c in terms_doc.get("concepts", [])
                    if c["concept_id"] == cid for v in c.get("variants", [])))
                sc += 0.5 * sum(1 for ft in s.get("facet_terms", []) if L.contains_term(topics, ft))
                if sc > bs:
                    best, bs = s["subquestion_id"], sc
            sub_ids = [best] if best else []
        fixture = bool(raw.get("fixture") or raw.get("is_fixture") or raw.get("synthetic") or
                       raw.get("label") and "fixture" in str(raw.get("label")).lower())
        add_conflict(sub_ids, mapped[0], mapped[1], str(raw.get("type") or "case_provided"),
                     "case-provided input" + (" fixture" if fixture else ""), fixture,
                     str(raw.get("why_conflict") or raw.get("description") or raw.get("topic") or
                         "case-provided conflicting opinions; treated as input, not as ground truth"),
                     {"note": raw.get("note") or raw.get("label") or ""})
    conflicts = conflicts[:20]
    conflict_doc = {
        "schema": "research-conflicts/1.0", "case_id": breakdown.get("case_id") or "",
        "n_conflicts": len(conflicts), "conflicts": conflicts,
        "policy": "conflicting sides are both retained; no automatic winner is chosen; each conflict is escalated "
                  "to human review with what evidence would resolve it. `fixture=true` means the side came from a "
                  "labelled input fixture and is not ground truth.",
        "note": "an empty list means no explicit opposing stances were detected in the retained snapshot; it is not evidence of consistency",
    }

    # ---------------- stopping
    budget_max = int((plan.get("budget") or {}).get("max_queries") or 24)
    provided_count = sum(1 for q in queries if q.get("provided"))
    remaining = max(0, budget_max - provided_count)
    conflict_subs = defaultdict(int)
    for c in conflicts:
        for sid in c.get("subquestion_ids") or []:
            conflict_subs[sid] += 1
    stop_subs = []
    for c in cov_subs:
        sid = c["subquestion_id"]
        planned_next = [q for q in queries if q.get("subquestion_id") == sid and not q.get("provided")
                        and int(q.get("round") or 1) > max(rounds_present or [1])]
        if conflict_subs.get(sid):
            if c["status"] == "covered":
                decision = "escalate_conflict_review"
            elif remaining > 0:
                decision = "continue_next_round_with_conflict"
            else:
                decision = "escalate_conflict_and_budget"
        elif c["status"] == "covered":
            decision = "stop_evidence_sufficient"
        elif remaining > 0:
            decision = "continue_next_round"
        else:
            decision = "escalate_budget_exhausted"
        stop_subs.append({
            "subquestion_id": sid, "status": c["status"], "decision": decision,
            "conflicts": conflict_subs.get(sid, 0),
            "planned_queries_remaining": len(planned_next),
            "rationale": ("evidence requirement met and no unresolved must-gap" if decision.startswith("stop")
                          else "unresolved conflict requires human review" if "conflict" in decision
                          else "coverage below requirement and query budget remains" if decision.startswith("continue")
                          else "coverage below requirement and query budget exhausted"),
        })
    any_gap = any(c["status"] == "gap" for c in cov_subs)
    any_partial = any(c["status"] == "partially_covered" for c in cov_subs)
    any_continue = any(s["decision"].startswith("continue") for s in stop_subs)
    if any_continue:
        global_decision = "continue_with_next_round"
    elif conflicts and not (any_gap or any_partial):
        global_decision = "stop_with_human_review"
    elif any_gap or any_partial:
        global_decision = "escalate_gap_or_budget"
    else:
        global_decision = "stop_evidence_sufficient"
    stopping = {
        "schema": "research-stopping/1.0", "case_id": breakdown.get("case_id") or "",
        "criteria": {
            "coverage": "a subquestion is satisfied when included records >= min_records and no required design gap",
            "marginal_yield": "continue next round only if a must/should subquestion is uncovered and query budget remains; stop when marginal_yield (new unique records / records hit) falls below 0.2 after coverage is met",
            "conflict": "any unresolved conflict for a covered subquestion stops automatic search for it and escalates to human review",
            "budget": "queries already provided/executed count against max_queries; gaps with exhausted budget are escalated, not hidden",
        },
        "budget": {"max_queries": budget_max, "provided_queries": provided_count, "remaining": remaining,
                   "rounds": rounds_present},
        "rounds": round_stats, "subquestions": stop_subs,
        "global": {"decision": global_decision,
                   "human_review_required": bool(conflicts) or any("escalate" in s["decision"] for s in stop_subs),
                   "reasons": [
                       "covered=%d/%d" % (sum(1 for c in cov_subs if c["status"] == "covered"), len(cov_subs)),
                       "unresolved_conflicts=%d" % len(conflicts),
                       "remaining_query_budget=%d" % remaining,
                       "gap_or_partial_subquestions=%d" % sum(1 for c in cov_subs if c["status"] != "covered"),
                   ]},
        "iterations": [{"round": r["round"], "queries": r["provided"] + r["planned"],
                        "new_unique_records": r["new_unique_records"],
                        "new_included_records": r["new_included_records"],
                        "marginal_yield": r["marginal_yield_new_of_hit"]} for r in round_stats],
    }

    L.write_json(w / "coverage.json", coverage)
    L.write_json(w / "query_performance.json", query_perf_doc)
    L.write_json(w / "conflicts.json", conflict_doc)
    L.write_json(w / "stopping.json", stopping)
    print("ASSESS covered=%d/%d partial=%d gap=%d conflicts=%d global=%s" % (
        coverage["totals"]["covered"], len(cov_subs), coverage["totals"]["partially_covered"],
        coverage["totals"]["gap"], len(conflicts), global_decision))
    print("QUERY_PERF queries=%d with_records=%d unique_records=%d" % (
        len(perf), sum(1 for e in perf if not e["produced_no_records"]), total_unique))
    return 0


if __name__ == "__main__":
    sys.exit(main())
