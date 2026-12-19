#!/usr/bin/env python3
"""Step 4: build conflicts / omissions / evidence log / report and gate result.json.

Usage:
  python3 scripts/finalize.py --input /input --work /app/work --output /app/output [--allow-missing]

Reads work/{records_raw.json, records_deduped.json, dedup_report.json, queries.json,
questions.json, opinions.json, screening.json, ranking.json, criteria.json?} and writes to
<output>: conflicts.json, omissions.json, evidence_log.json, report.md, result.json,
validation.json. Every contract field is auto-filled from real artifacts when possible; the
agent only needs work/result_fields.json for fields that are not derivable (or to override).
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (SKILL_NAME, SKILL_VERSION, contract_fields, ensure_dir, find_case_id,  # noqa: E402
                    load_json, norm_doi, norm_title, read_case, rel_posix, sha256_file, tokenize,
                    write_json)

AUTO = {
    "research_questions": "questions", "questions": "questions", "research_question": "questions",
    "question": "questions",
    "search_plan": "search_plan", "query_plan": "search_plan", "search_strategy": "search_plan",
    "queries": "queries", "executed_queries": "queries", "search_queries": "queries",
    "query_log": "queries",
    "criteria": "criteria", "screening_criteria": "criteria", "inclusion_criteria": "criteria",
    "records": "records", "records_deduped": "records", "candidates": "records",
    "records_raw": "records_raw", "dedup_report": "dedup_report", "deduplication": "dedup_report",
    "screening": "screening", "screening_results": "screening", "screening_decisions": "screening",
    "screening_table": "screening",
    "ranking": "ranking", "ranked": "ranking", "ranked_candidates": "ranking",
    "ranking_results": "ranking",
    "conflicts": "conflicts", "conflict_register": "conflicts", "conflicting_opinions": "conflicts",
    "omissions": "omissions", "gaps": "omissions", "limitations": "omissions",
    "report": "report_path", "report_path": "report_path", "report_md": "report_path",
    "evidence_log": "evidence_log", "evidence": "evidence_log", "provenance": "evidence_log",
    "status": "status",
}
SCOPE_LIMITS = [
    "Finite supplied snapshot only: no live database query, no global recall claim, no fabricated human review.",
    "Screening decisions are based on the supplied text (title/abstract/full-text where provided); they are not a systematic-review quality appraisal.",
    "Conflicting supplied opinions and duplicate-export fixtures are recorded as unresolved input fixtures, never treated as ground truth.",
]


def compact_cluster(c):
    can = c.get("canonical", {})
    return {
        "cluster_id": c["cluster_id"], "title": can.get("title"), "authors": can.get("authors"),
        "year": can.get("year"), "venue": can.get("venue"), "doi": can.get("doi"),
        "pmid": can.get("pmid"), "arxiv": can.get("arxiv"), "url": can.get("url"),
        "databases": c.get("databases"), "n_members": c.get("n_members"),
        "members": c.get("members"), "queries": c.get("queries"),
        "has_abstract": bool(can.get("abstract")), "has_fulltext": bool(can.get("fulltext")),
        "needs_human_arbitration": c.get("needs_human_arbitration"),
        "arbitration_reasons": c.get("arbitration_reasons"),
        "field_conflicts": c.get("field_conflicts"),
        "provenance": c.get("provenance"),
    }


def resolve_target(op, clusters, mapping):
    """Resolve an opinion target (record id / cluster id / DOI / title) to a cluster id."""
    if op is None:
        return None
    ref = op.get("target_ref") if isinstance(op.get("target_ref"), dict) else {}
    candidates = [op.get("target"), ref.get("record_id"), ref.get("id"), ref.get("paper_id"),
                  ref.get("doi"), ref.get("title")]
    for v in candidates:
        if not v:
            continue
        s = str(v).strip()
        if s in mapping:
            return mapping[s]
        if s in {c["cluster_id"] for c in clusters}:
            return s
        d = norm_doi(s)
        if d:
            for c in clusters:
                if norm_doi(c.get("canonical", {}).get("doi")) == d:
                    return c["cluster_id"]
        t = norm_title(s)
        if t:
            for c in clusters:
                if norm_title(c.get("canonical", {}).get("title", "")) == t:
                    return c["cluster_id"]
    return None


def build_conflicts(clusters, mapping, dedup_report, opinions):
    conflicts = []
    k = 0
    for c in clusters:
        if c.get("field_conflicts"):
            k += 1
            conflicts.append({
                "conflict_id": f"K{k:03d}", "type": "field_conflict", "cluster_id": c["cluster_id"],
                "title": c.get("canonical", {}).get("title"),
                "details": c["field_conflicts"],
                "status": "unresolved", "needs_human_arbitration": True,
                "handling": "All conflicting values and their sources are kept; no value was chosen as truth.",
            })
        if any(r == "same_title_different_first_author" for r in c.get("arbitration_reasons", [])):
            k += 1
            conflicts.append({
                "conflict_id": f"K{k:03d}", "type": "title_collision_not_merged",
                "cluster_id": c["cluster_id"], "title": c.get("canonical", {}).get("title"),
                "details": c.get("title_collisions", []),
                "title_collisions": c.get("title_collisions", []),
                "status": "unresolved", "needs_human_arbitration": True,
                "handling": "Same normalized title with different first authors was NOT merged.",
            })
    # supplied opinions grouped by target cluster
    grouped = {}
    unmatched = []
    for op in opinions:
        cid = resolve_target(op, clusters, mapping)
        if cid is None:
            unmatched.append(op)
        else:
            grouped.setdefault(cid, []).append(op)
    for cid, ops in sorted(grouped.items()):
        k += 1
        claims = {str(o.get("claim", "")).strip().lower() for o in ops if o.get("claim")}
        fixture = any(o.get("input_fixture") for o in ops)
        conflicts.append({
            "conflict_id": f"K{k:03d}",
            "type": "conflicting_supplied_opinions" if len(ops) > 1 or len(claims) > 1 else "supplied_opinion",
            "cluster_id": cid,
            "title": next((c.get("canonical", {}).get("title") for c in clusters if c["cluster_id"] == cid), None),
            "opinions": [{"opinion_id": o.get("opinion_id"), "claim": o.get("claim"),
                          "source": o.get("source"), "confidence": o.get("confidence"),
                          "input_fixture": bool(o.get("input_fixture"))} for o in ops],
            "n_opinions": len(ops),
            "n_distinct_claims": len(claims),
            "input_fixture": fixture,
            "label": "input_fixture_not_ground_truth" if fixture else "supplied_opinion_not_ground_truth",
            "status": "unresolved",
            "needs_human_arbitration": True,
            "handling": "Supplied opinions are recorded, not resolved and not used as screening truth; human review required.",
        })
    for op in unmatched:
        k += 1
        conflicts.append({
            "conflict_id": f"K{k:03d}", "type": "supplied_opinion_unresolved_target",
            "cluster_id": None, "target": op.get("target"), "opinions": [op],
            "input_fixture": bool(op.get("input_fixture")),
            "label": "input_fixture_not_ground_truth" if op.get("input_fixture") else "supplied_opinion_not_ground_truth",
            "status": "unresolved", "needs_human_arbitration": True,
            "handling": "Opinion target could not be matched to a record; kept for human review.",
        })
    if dedup_report.get("title_collisions_not_merged"):
        covered = {norm_title(x.get("title")) for x in conflicts if x["type"] == "title_collision_not_merged"}
        for coll in dedup_report["title_collisions_not_merged"]:
            if norm_title(coll.get("title")) not in covered:
                k += 1
                conflicts.append({"conflict_id": f"K{k:03d}", "type": "title_collision_not_merged",
                                  "cluster_id": None, "title": coll.get("title"), "details": coll,
                                  "status": "unresolved", "needs_human_arbitration": True})
    return conflicts


def build_omissions(queries, records_raw, clusters, screening, ranking, conflicts, criteria, questions):
    zero_hit = []
    q_dbs = set()
    for q in queries:
        db = q.get("database")
        if db:
            q_dbs.add(str(db))
        n_obs = q.get("n_results_observed")
        n_rep = q.get("n_results_reported")
        if (n_obs == 0) or (n_rep == 0):
            zero_hit.append({"query_id": q.get("query_id"), "query": q.get("query"), "database": db,
                             "n_results_observed": n_obs, "n_results_reported": n_rep,
                             "next_action": "broaden synonyms / remove restrictive filters / try another database"})
    rec_dbs = {str(r["provenance"].get("database")) for r in records_raw if r["provenance"].get("database")}
    dbs_without_records = sorted(q_dbs - rec_dbs)
    missing = {k: sum(1 for r in records_raw if not r["fields"].get(k))
               for k in ("title", "authors", "year", "venue", "doi", "abstract", "fulltext")}
    decisions = {d["cluster_id"]: d for d in screening.get("decisions", [])}
    title_only = sorted(cid for cid, d in decisions.items()
                        if d["decision"] in ("include", "maybe")
                        and not next((c.get("canonical", {}).get("fulltext") for c in clusters
                                      if c["cluster_id"] == cid), None))
    insufficient = [{"cluster_id": d["cluster_id"], "reason_codes": d.get("reason_codes")}
                    for d in screening.get("decisions", [])
                    if d["decision"] == "exclude" and any(r in ("insufficient_metadata", "no_access",
                                                                "opinion_or_nonresearch") for r in d.get("reason_codes", []))]
    facets = screening.get("facets", {}) or {}
    included = ranking.get("included", []) or []
    covered_facets = {f for it in included for f in it.get("facets_matched", [])}
    low_cov = [f for f in facets if f not in covered_facets]
    q_text = " ".join(q.get("text", "") for q in questions)
    core_terms = [t for t, _ in sorted({t: q_text.lower().count(t) for t in tokenize(q_text)}.items(),
                                       key=lambda kv: (-kv[1], kv[0]))[:4]]
    next_queries = []
    for f in low_cov:
        terms = facets[f].get("terms", [])[:4]
        if not terms and not core_terms:
            continue
        query = " AND ".join([f'"{t}"' for t in core_terms] + ([f'({ " OR ".join(chr(34)+t+chr(34) for t in terms) })'] if terms else []))
        next_queries.append({"facet": f, "proposed_query": query, "status": "proposed_not_executed",
                             "rationale": f"No included record matched facet '{f}'."})
    unresolved_conflicts = [c["conflict_id"] for c in conflicts if c.get("status") == "unresolved"]
    return {
        "scope_limits": SCOPE_LIMITS + ([
            "Databases with queries but no supplied records: " + ", ".join(dbs_without_records)
        ] if dbs_without_records else []),
        "zero_hit_queries": zero_hit,
        "databases_queried": sorted(q_dbs),
        "databases_with_records": sorted(rec_dbs),
        "databases_without_records": dbs_without_records,
        "metadata_gaps": {"counts_missing_raw_records": missing,
                          "note": "counts are per raw export record before dedupe"},
        "included_without_fulltext": title_only,
        "excluded_for_metadata_or_access_or_opinion": insufficient,
        "clusters_needing_human_arbitration": sorted(c["cluster_id"] for c in clusters
                                                     if c.get("needs_human_arbitration")),
        "unresolved_conflicts": unresolved_conflicts,
        "facets_without_included_records": low_cov,
        "next_round_queries": next_queries,
        "not_claimed": ["live database access", "global recall", "fabricated human review",
                        "resolution of conflicting opinions"],
    }


def render_report(case_id, questions, queries, criteria, ingest, dedup, clusters, screening, ranking,
                  conflicts, omissions):
    lines = []
    lines.append(f"# Literature search report — {case_id or 'case'}")
    lines.append("")
    lines.append("> Scope: finite supplied snapshot only; no live database, no global recall claim, "
                 "no fabricated human review. Conflicting opinions / duplicate-export fixtures are "
                 "recorded as unresolved input fixtures.")
    lines.append("")
    lines.append("## 1. Research question and criteria")
    if not questions:
        lines.append("- No research question was found in the input; see task.md.")
    for q in questions:
        lines.append(f"- **{q.get('question_id')}**: {q.get('text')}")
    if criteria:
        lines.append("- Criteria source: `" + str(screening.get("criteria_source")) + "`")
        for f, spec in (screening.get("facets") or {}).items():
            lines.append(f"  - facet **{f}**: terms = {', '.join(spec.get('terms', [])[:12]) or '(none)'}")
    lines.append("")
    lines.append("## 2. Search strategy (actual executed queries preserved)")
    lines.append("")
    lines.append("| query_id | database | query | observed hits | reported hits |")
    lines.append("|---|---|---|---:|---:|")
    for q in queries:
        qtext = str(q.get("query", "")).replace("|", "\\|")
        lines.append(f"| {q.get('query_id')} | {q.get('database') or ''} | `{qtext}` | "
                     f"{q.get('n_results_observed', '')} | {q.get('n_results_reported', '')} |")
    if not queries:
        lines.append("| – | – | (no executed queries were supplied in the case files) | | |")
    proposed = omissions.get("next_round_queries") or []
    if proposed:
        lines.append("")
        lines.append("Proposed next-round queries (**not executed**):")
        for p in proposed:
            lines.append(f"- facet `{p['facet']}`: `{p['proposed_query']}` ({p['status']})")
    lines.append("")
    lines.append("## 3. Record flow")
    lines.append("")
    lines.append(f"- Raw export records: **{dedup.get('n_records_raw')}** (from "
                 f"{ingest.get('n_queries')} queries / databases {ingest.get('databases_seen')})")
    lines.append(f"- Unique records after dedupe: **{dedup.get('n_unique_clusters')}** "
                 f"(merged {dedup.get('n_merged_records')} duplicate exports)")
    cov = screening.get("coverage", {})
    lines.append(f"- Screened: **{cov.get('n_screened')}/{cov.get('n_clusters')}** -> include {cov.get('n_include')}, "
                 f"maybe {cov.get('n_maybe')}, exclude {cov.get('n_exclude')}")
    lines.append(f"- Validation: {'PASS' if screening.get('validation', {}).get('ok') else 'FAIL'} "
                 f"({len(screening.get('validation', {}).get('errors', []))} errors, "
                 f"{len(screening.get('validation', {}).get('warnings', []))} warnings)")
    lines.append("")
    lines.append("## 4. Ranked included records")
    lines.append("")
    if ranking.get("included"):
        lines.append("| rank | cluster | year | title | facets matched | evidence strength | score | evidence (verbatim) |")
        lines.append("|---:|---|---:|---|---|---|---:|---|")
        for it in ranking["included"]:
            ev = it.get("evidence", [{}])
            quote = (ev[0].get("quote") if ev else "") or ""
            quote = quote.replace("|", "\\|")
            lines.append(f"| {it['rank']} | {it['cluster_id']} | {it.get('year') or ''} | "
                         f"{str(it.get('title') or '').replace('|', '\\|')} | {', '.join(it.get('facets_matched', []))} | "
                         f"{it.get('evidence_strength')} | {it.get('score')} | \"{quote[:180]}\" "
                         f"({(ev[0].get('locator') if ev else '')}) |")
        lines.append("")
        lines.append("Score formula: " + ranking.get("formula", ""))
    else:
        lines.append("- No records were included.")
    if ranking.get("maybe"):
        lines.append("")
        lines.append("Maybe (kept for human review): " + ", ".join(
            f"{it['cluster_id']} (score {it['score']})" for it in ranking["maybe"]))
    lines.append("")
    lines.append("## 5. Excluded records and reasons")
    lines.append("")
    for d in screening.get("decisions", []):
        if d["decision"] == "exclude":
            title = next((c.get("canonical", {}).get("title") for c in clusters if c["cluster_id"] == d["cluster_id"]), "")
            lines.append(f"- {d['cluster_id']}: {title} — reasons: {', '.join(d.get('reason_codes', []))}")
    if not any(d["decision"] == "exclude" for d in screening.get("decisions", [])):
        lines.append("- (none)")
    lines.append("")
    lines.append("## 6. Conflicts and items awaiting human arbitration")
    lines.append("")
    if conflicts:
        for k in conflicts:
            lines.append(f"- **{k['conflict_id']}** [{k['type']}] cluster={k.get('cluster_id')} "
                         f"status={k['status']}" + (f" label={k.get('label')}" if k.get("label") else ""))
            if k.get("type") in ("conflicting_supplied_opinions", "supplied_opinion"):
                for o in k.get("opinions", []):
                    lines.append(f"  - {o.get('opinion_id')} ({o.get('source')}): {o.get('claim')} "
                                 f"[fixture={o.get('input_fixture')}]")
            elif k.get("type") == "field_conflict":
                for fc in k.get("details", []):
                    vals = "; ".join(f"{v['value']} <- {', '.join(v['record_ids'])}" for v in fc.get("values", []))
                    lines.append(f"  - field `{fc['field']}`: {vals}")
            else:
                lines.append(f"  - details: {json.dumps(k.get('details'), ensure_ascii=False)[:300]}")
    else:
        lines.append("- (none)")
    lines.append("")
    lines.append("## 7. Omissions, gaps and scope limits")
    lines.append("")
    for s in omissions.get("scope_limits", []):
        lines.append(f"- {s}")
    for z in omissions.get("zero_hit_queries", []):
        lines.append(f"- Zero-hit query {z.get('query_id')} on {z.get('database')}: `{z.get('query')}`")
    if omissions.get("databases_without_records"):
        lines.append("- Queried databases with no supplied records: " + ", ".join(omissions["databases_without_records"]))
    mg = omissions.get("metadata_gaps", {}).get("counts_missing_raw_records", {})
    lines.append("- Raw records missing fields: " + ", ".join(f"{k}={v}" for k, v in mg.items()))
    if omissions.get("included_without_fulltext"):
        lines.append("- Included/maybe records screened on title/abstract only (no full text supplied): "
                     + ", ".join(omissions["included_without_fulltext"]))
    if omissions.get("facets_without_included_records"):
        lines.append("- Facets with no included record: " + ", ".join(omissions["facets_without_included_records"]))
    lines.append("")
    lines.append("## 8. Reproducibility")
    lines.append("- Pipeline: `ingest.py` -> `dedupe.py` -> `screen.py` -> `finalize.py`; inputs sha256 in "
                 "`outputs`/`input_manifest.json`; query log in `queries.json`; decisions + quotes in "
                 "`screening.json`; dedupe provenance in `dedup_report.json`; conflict register in `conflicts.json`.")
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    ap.add_argument("--allow-missing", action="store_true")
    a = ap.parse_args()
    inp, work, out = Path(a.input), Path(a.work), ensure_dir(a.output)
    work.mkdir(parents=True, exist_ok=True)

    case, _ = read_case(inp)
    case_id = find_case_id(case)
    contract = case.get("output_contract") if isinstance(case, dict) else None
    if contract is None and isinstance(case, dict):
        for k in ("contract", "outputContract", "outputs", "required_output"):
            if k in case:
                contract = case[k]
                break
    fields = [f for f in (contract_fields(contract) if contract is not None else []) if f != "case_id"]

    ingest = load_json(work / "ingest_report.json", {}) or {}
    raw = load_json(work / "records_raw.json", []) or []
    clusters = load_json(work / "records_deduped.json", []) or []
    dedup = load_json(work / "dedup_report.json", {}) or {}
    queries = load_json(work / "queries.json", []) or []
    questions = load_json(work / "questions.json", []) or []
    opinions = load_json(work / "opinions.json", []) or []
    screening = load_json(work / "screening.json", {}) or {}
    ranking = load_json(work / "ranking.json", {}) or {}
    criteria = load_json(work / "criteria.json", None) or load_json(work / "criteria_from_case.json", None)
    if not case_id:
        case_id = ingest.get("case_id")

    mapping = dedup.get("record_to_cluster", {}) or {}
    conflicts = build_conflicts(clusters, mapping, dedup, opinions)
    omissions = build_omissions(queries, raw, clusters, screening, ranking, conflicts, criteria, questions)

    # artifacts to output
    for name in ("questions.json", "queries.json", "records_raw.json", "records_deduped.json",
                 "dedup_report.json", "criteria.json", "criteria_from_case.json", "opinions.json",
                 "screening.json", "ranking.json", "screening_signals.json", "ingest_report.json",
                 "screening_sheet.csv", "screening_decisions.json"):
        src = work / name
        if src.exists():
            shutil.copyfile(src, out / name)
    write_json(out / "conflicts.json", {"case_id": case_id, "n_conflicts": len(conflicts),
                                        "n_unresolved": sum(1 for c in conflicts if c["status"] == "unresolved"),
                                        "n_input_fixture_conflicts": sum(1 for c in conflicts if c.get("input_fixture")),
                                        "note": "Nothing is resolved automatically; every conflict is kept for human review.",
                                        "conflicts": conflicts})
    write_json(out / "omissions.json", {"case_id": case_id, **omissions})
    evidence_entries = [
        {"stage": "ingest", "inputs": [f["path"] for f in (load_json(out / "input_manifest.json", {}) or {}).get("files", [])],
         "n_questions": len(questions), "n_queries": len(queries), "n_records_raw": len(raw),
         "n_opinions": len(opinions), "notes": ingest.get("notes", [])},
        {"stage": "dedupe", "n_records_raw": dedup.get("n_records_raw"),
         "n_unique_clusters": dedup.get("n_unique_clusters"), "rules": dedup.get("rules", []),
         "record_to_cluster": mapping, "title_collisions": dedup.get("title_collisions_not_merged", [])},
        {"stage": "screening", "criteria_source": screening.get("criteria_source"),
         "coverage": screening.get("coverage"), "validation": screening.get("validation"),
         "decisions": [{"cluster_id": d["cluster_id"], "decision": d["decision"],
                        "reason_codes": d.get("reason_codes"), "facets_matched": d.get("facets_matched"),
                        "evidence": [{"quote": e.get("quote"), "locator": e.get("locator"),
                                      "verified": e.get("verified")} for e in d.get("evidence", [])],
                        "confidence": d.get("confidence")} for d in screening.get("decisions", [])]},
        {"stage": "ranking", "weights": ranking.get("weights"), "formula": ranking.get("formula"),
         "included": [{"rank": it["rank"], "cluster_id": it["cluster_id"], "score": it["score"]}
                      for it in ranking.get("included", [])]},
        {"stage": "conflicts", "n_conflicts": len(conflicts),
         "unresolved": [c["conflict_id"] for c in conflicts if c["status"] == "unresolved"]},
    ]
    write_json(out / "evidence_log.json", {"case_id": case_id, "entries": evidence_entries})

    report_text = render_report(case_id, questions, queries, criteria, ingest, dedup, clusters,
                                screening, ranking, conflicts, omissions)
    agent_report = work / "report.md"
    if agent_report.exists():
        shutil.copyfile(agent_report, out / "report.md")
        report_source = "agent_written_work_report"
    else:
        (out / "report.md").write_text(report_text, encoding="utf-8")
        report_source = "auto_generated_from_artifacts"

    # optional criteria.json in work -> criteria value
    screening_ok = bool(screening.get("validation", {}).get("ok"))
    stats = {
        "questions": questions, "queries": queries,
        "search_plan": {
            "research_questions": [{"question_id": q.get("question_id"), "text": q.get("text")} for q in questions],
            "criteria": criteria, "criteria_source": screening.get("criteria_source"),
            "executed_queries": queries,
            "proposed_queries_not_executed": omissions.get("next_round_queries", []),
            "databases_queried": omissions.get("databases_queried", []),
            "scope": "finite supplied snapshot; no live database; no global recall claim",
        },
        "criteria": criteria if criteria is not None else {"criteria_source": screening.get("criteria_source"),
                                                          "facets": screening.get("facets")},
        "records": {"n_raw": len(raw), "n_unique": len(clusters), "clusters": [compact_cluster(c) for c in clusters]},
        "records_raw": raw,
        "dedup_report": dedup,
        "screening": screening,
        "ranking": ranking,
        "conflicts": {"n_conflicts": len(conflicts),
                      "conflicts": conflicts},
        "omissions": omissions,
        "report_path": "report.md",
        "evidence_log": {"file": "evidence_log.json", "n_entries": len(evidence_entries),
                         "stages": [e["stage"] for e in evidence_entries]},
        "status": "complete" if screening_ok else "partial",
    }
    auto_provenance = {"report.md": report_source}

    fields_path = work / "result_fields.json"
    agent_fields = load_json(fields_path, {}) or {}
    if not isinstance(agent_fields, dict):
        agent_fields = {}
    errors, warnings = [], []
    result = {"case_id": case_id, "status": agent_fields.get("status") if agent_fields.get("status") in
              ("complete", "partial", "failed") else stats["status"]}
    if not screening_ok and result["status"] == "complete":
        warnings.append("screening validation failed; status downgraded to partial")
        result["status"] = "partial"
    missing = []
    for f in fields:
        if f in agent_fields:
            result[f] = agent_fields[f]
        else:
            key = AUTO.get(f.lower())
            if key and key in stats:
                result[f] = stats[key]
                auto_provenance[f] = key
            else:
                missing.append(f)
    for k, v in agent_fields.items():
        if k not in result and k not in ("status", "case_id"):
            result[k] = v
    # always include core evidence blocks
    for k in ("research_questions", "search_plan", "screening_summary", "ranking_summary",
              "conflicts_summary", "omissions_summary", "report", "evidence_log"):
        if k not in result:
            if k == "research_questions":
                result[k] = questions
            elif k == "search_plan":
                result[k] = stats["search_plan"]
            elif k == "screening_summary":
                result[k] = {"coverage": screening.get("coverage"),
                             "validation": screening.get("validation")}
            elif k == "ranking_summary":
                result[k] = {"n_included": len(ranking.get("included", [])),
                             "included": [{"rank": it["rank"], "cluster_id": it["cluster_id"],
                                           "title": it.get("title"), "score": it["score"],
                                           "facets_matched": it.get("facets_matched"),
                                           "evidence_strength": it.get("evidence_strength")}
                                          for it in ranking.get("included", [])],
                             "n_maybe": len(ranking.get("maybe", []))}
            elif k == "conflicts_summary":
                result[k] = {"n_conflicts": len(conflicts),
                             "n_unresolved": sum(1 for c in conflicts if c["status"] == "unresolved"),
                             "n_input_fixture": sum(1 for c in conflicts if c.get("input_fixture")),
                             "conflict_ids": [c["conflict_id"] for c in conflicts]}
            elif k == "omissions_summary":
                result[k] = {k2: omissions[k2] for k2 in ("scope_limits", "zero_hit_queries",
                                                         "databases_without_records",
                                                         "facets_without_included_records",
                                                         "unresolved_conflicts", "not_claimed")}
            elif k == "report":
                result[k] = "report.md"
            elif k == "evidence_log":
                result[k] = {"file": "evidence_log.json", "n_entries": len(evidence_entries)}
    srcs = [{"path": f.get("path"), "sha256": f.get("sha256"), "bytes": f.get("bytes")}
            for f in (load_json(out / "input_manifest.json", {}) or {}).get("files", [])]
    result.setdefault("sources", srcs)
    result.setdefault("uncertainty", SCOPE_LIMITS + [f"metadata gaps: {omissions['metadata_gaps']['counts_missing_raw_records']}"])
    result.setdefault("change_records", [
        {"stage": "dedupe", "merged_records": dedup.get("n_merged_records"),
         "rules": dedup.get("rules", [])},
        {"stage": "screening", "decisions": screening.get("coverage")},
    ])
    result["skill"] = {"name": SKILL_NAME, "version": SKILL_VERSION}
    result["auto_filled_fields"] = sorted(k for k in auto_provenance if k in result)
    result["missing_contract_fields"] = missing
    if warnings:
        result["warnings"] = warnings
    if missing or warnings:
        result["status_note"] = "; ".join(warnings + ([f"missing fields: {missing}"] if missing else []))
    result["scope_statement"] = ("Finite supplied snapshot; no live database; no global recall; "
                                 "no fabricated human review; conflicts unresolved.")

    # gate
    raw_ids = {r["record_id"] for r in raw}
    mapped_ids = set(mapping.keys())
    checks = [
        {"check": "case_id_present", "ok": bool(case_id), "detail": case_id or "missing"},
        {"check": "all_contract_fields_present", "ok": not missing,
         "detail": {"required": fields, "missing": missing}},
        {"check": "screening_decisions_valid", "ok": screening_ok,
         "detail": {"n_errors": len(screening.get("validation", {}).get("errors", [])),
                    "errors": screening.get("validation", {}).get("errors", [])[:5]}},
        {"check": "all_raw_records_accounted", "ok": raw_ids <= mapped_ids and bool(raw_ids),
         "detail": {"n_raw": len(raw_ids), "n_mapped": len(mapped_ids),
                    "unmapped": sorted(raw_ids - mapped_ids)[:10]}},
        {"check": "all_records_screened",
         "ok": screening.get("coverage", {}).get("all_records_screened") is True,
         "detail": screening.get("coverage")},
        {"check": "conflicts_unresolved",
         "ok": all(c.get("status") == "unresolved" for c in conflicts),
         "detail": [c["conflict_id"] for c in conflicts if c.get("status") != "unresolved"]},
        {"check": "report_exists", "ok": (out / "report.md").exists() and (out / "report.md").stat().st_size > 200,
         "detail": report_source},
        {"check": "scope_statement_present", "ok": bool(result.get("scope_statement")), "detail": "finite snapshot note"},
        {"check": "no_orphan_opinions_ignored", "ok": all(
            any(o.get("opinion_id") in {x.get("opinion_id") for x in c.get("opinions", [])}
                for c in conflicts) for o in opinions), "detail": "every supplied opinion appears in conflicts.json"},
    ]
    gate_ok = all(c["ok"] for c in checks) or (a.allow_missing and all(
        c["ok"] for c in checks if c["check"] != "all_contract_fields_present"))
    try:
        text = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
    except ValueError as exc:
        errors.append(f"non-finite or non-serializable value: {exc}")
        gate_ok = False
        text = json.dumps(result, ensure_ascii=False, indent=2, default=str)
    (out / "result.json").write_text(text + "\n", encoding="utf-8")
    validation = {"case_id": case_id, "gate": "PASS" if gate_ok else "FAIL", "checks": checks,
                  "errors": errors, "warnings": warnings,
                  "result_sha256": sha256_file(out / "result.json"),
                  "required_contract_fields": fields,
                  "auto_filled_fields": sorted(k for k in auto_provenance if k in result)}
    write_json(out / "validation.json", validation)
    print(json.dumps({"gate": validation["gate"], "case_id": case_id, "status": result["status"],
                      "contract_fields": fields, "missing": missing, "warnings": warnings,
                      "failed_checks": [c["check"] for c in checks if not c["ok"]],
                      "n_conflicts": len(conflicts),
                      "n_included": len(ranking.get("included", []))}, ensure_ascii=False, indent=2))
    if not gate_ok:
        print("FINALIZE FAIL: fix the failed checks, then re-run finalize.py", file=sys.stderr)
    return 0 if gate_ok else 1


if __name__ == "__main__":
    sys.exit(main())
