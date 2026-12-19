#!/usr/bin/env python3
"""Step 6: assemble the contracted academic-search deliverables under /app/output.

Reads work artifacts (case_brief.json, query_plan.json, query_expansion.json, ranked.json,
candidates.json, screening_decisions.json, dedupe_report.json, coverage_audit.json,
seed_coverage.json, evidence_log.json, ingest_report.json, next_round_queries.json) and writes:

  candidates.json / .csv     ranked candidate literature (with relevance rationale + provenance)
  ranked.json                every unique candidate with full score breakdown
  screening_decisions.json   include / maybe / exclude per unique candidate
  evidence_log.json          queries + per-query stats + record provenance (source trace)
  query_plan.json / query_expansion.json / search_strategy.md   multi-round query plan
  coverage_audit.json / .md  concept coverage, gaps, query/source/metadata coverage, seed recall
  seed_coverage.json         known/seed paper recall (if seeds were provided)
  dedupe_report.json         duplicate clusters & thresholds
  next_round_queries.json    gap-filling follow-up queries
  search_report.md           one-page review report
  limitations.md             gaps, assumptions, non-claims
  contract_fields/<key>.json / result.json   case_id + every output_contract field + status

Usage:
  python3 assemble.py --input /input --work /app/work --output /app/output
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path


def safe_name(k: str) -> str:
    return (re.sub(r"[^A-Za-z0-9_.\-]+", "_", k).strip("_") or "field")[:60]


def read_json(p: Path, default=None):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return default


def map_contract_key(key: str, status: str):
    k = key.lower()
    if k == "case_id":
        return "case_id", "verbatim case_id"
    rules = [
        (["candidates", "candidate", "papers", "literature", "result_list", "results", "检索结果", "候选", "文献"], "candidates.json", "ranked candidates"),
        (["ranked", "ranking", "scores", "score", "排序"], "ranked.json", "all unique candidates with scores"),
        (["screening", "screen", "decisions", "included", "excluded", "筛选"], "screening_decisions.json", "include/maybe/exclude decisions"),
        (["evidence", "query_log", "search_log", "log", "provenance", "trace", "证据", "检索记录", "来源"], "evidence_log.json", "query + per-query stats + record provenance"),
        (["query_plan", "strategy", "query", "queries", "plan", "检索策略", "查询"], "query_plan.json", "multi-round query plan"),
        (["seed", "known", "gold", "known_paper", "关键文献"], "seed_coverage.json", "seed/known-paper recall"),
        (["coverage", "audit", "gap", "missing", "recall", "覆盖", "遗漏"], "coverage_audit.json", "concept/query/source coverage and gaps"),
        (["dedup", "dedupe", "duplicate", "去重"], "dedupe_report.json", "duplicate clusters and thresholds"),
        (["next_round", "follow_up", "iteration", "next", "下一轮", "补充"], "next_round_queries.json", "gap-filling follow-up queries"),
        (["report", "summary", "说明", "报告"], "search_report.md", "one-page search report"),
        (["limitation", "uncertain", "unknown", "局限", "不确定"], "limitations.md", "gaps and non-claims"),
        (["status", "状态"], status, "run status"),
    ]
    for toks, target, why in rules:
        if any(t in k for t in toks):
            return target, why
    return f"contract_fields/{safe_name(key)}.json", "unmapped contract field: dedicated summary artifact"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    args = ap.parse_args()
    work = Path(args.work)
    outdir = Path(args.output)
    outdir.mkdir(parents=True, exist_ok=True)

    brief = read_json(work / "case_brief.json", {})
    ingest = read_json(work / "ingest_report.json", {})
    evidence = read_json(work / "evidence_log.json", {})
    plan = read_json(work / "query_plan.json", {})
    expansion = read_json(work / "query_expansion.json", {})
    ranked = read_json(work / "ranked.json", {"records": []})
    cand_doc = read_json(work / "candidates.json", {"candidates": [], "maybe": []})
    screening = read_json(work / "screening_decisions.json", {})
    dedupe = read_json(work / "dedupe_report.json", {})
    audit = read_json(work / "coverage_audit.json", {})
    seed_cov = read_json(work / "seed_coverage.json", {})
    next_round = read_json(work / "next_round_queries.json", {"suggestions": []})
    case = read_json(Path(args.input) / "case.json", {})

    counts = audit.get("counts") or ranked.get("counts") or {}
    candidates = cand_doc.get("candidates", [])
    maybe = cand_doc.get("maybe", [])
    failed = ingest.get("failed_files", [])
    gaps = audit.get("gaps", [])
    suggestions = next_round.get("suggestions", [])
    degraded = bool(failed)
    if not ranked.get("records"):
        status = "partial"
    elif not candidates:
        status = "partial"
    elif degraded:
        status = "partial"
    else:
        status = "ok"
    needs_more = bool(gaps or [s for s in suggestions if s.get("reason", "").startswith("seed")]) or bool(seed_cov.get("missed"))

    # copies of work artifacts
    for name in ("candidates.json", "ranked.json", "screening_decisions.json", "evidence_log.json",
                 "query_plan.json", "query_expansion.json", "coverage_audit.json", "coverage_audit.md",
                 "seed_coverage.json", "dedupe_report.json", "next_round_queries.json"):
        src = work / name
        if src.exists():
            (outdir / name).write_text(src.read_text(encoding="utf-8"), encoding="utf-8")

    # candidates csv
    cols = ["candidate_rank", "rank", "score", "decision", "title", "first_author", "year", "venue", "doi", "pmid",
            "arxiv_id", "openalex_id", "type", "cited_by", "url", "n_queries", "db_sources", "concept_cov", "title_cov", "reason"]
    with (outdir / "candidates.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for c in candidates:
            rel = c.get("relevance", {})
            w.writerow({
                "candidate_rank": c.get("candidate_rank"), "rank": c.get("rank"), "score": rel.get("score"),
                "decision": rel.get("decision"), "title": c.get("title"),
                "first_author": (c.get("author_names") or [""])[0], "year": c.get("year"), "venue": c.get("venue"),
                "doi": c.get("doi"), "pmid": c.get("pmid"), "arxiv_id": c.get("arxiv_id"), "openalex_id": c.get("openalex_id"),
                "type": c.get("type"), "cited_by": c.get("cited_by"), "url": c.get("url"),
                "n_queries": c.get("n_queries"), "db_sources": "; ".join(c.get("db_sources") or []),
                "concept_cov": rel.get("concept_cov"), "title_cov": rel.get("title_cov"), "reason": rel.get("reason"),
            })

    # search_strategy.md
    sp = [f"# Search strategy — {brief.get('case_id')}", "", f"**Question**: {brief.get('research_question')}", "",
          f"- execution mode: {plan.get('execution_mode')}", f"- {plan.get('execution_note', '')}", "",
          "## Concepts and expanded terms", ""]
    for c in expansion.get("concepts") or plan.get("concepts") or []:
        sp.append(f"- **{c.get('label')}**: {', '.join(c.get('terms') or [])}")
    sp += ["", "## Rounds", ""]
    for r in plan.get("rounds", []):
        sp += [f"### Round {r.get('round')}: {r.get('goal')}", "", f"`{str(r.get('formula'))[:600]}`", ""]
    sp += ["## Per-database queries (planned)", "", "| db | round | purpose | query | endpoint |", "|---|---|---|---|---|"]
    for q in plan.get("queries", []):
        sp.append(f"| {q.get('db')} | {q.get('round')} | {str(q.get('purpose'))[:60]} | `{str(q.get('query'))[:200].replace('|', '/')}` | {q.get('endpoint')} |")
    sp += ["", "## Stop rules", ""] + [f"- {x}" for x in plan.get("stop_rules", [])]
    sp += ["", "## Actual queries seen in evidence_log.json", ""]
    qlog = evidence.get("query_log_entries") or []
    if not qlog:
        sp.append("(no query attached to the stored results; see evidence_log.json for per-record provenance)")
    for e in qlog[:60]:
        sp.append(f"- [{e.get('db') or '?'}] {e.get('query')}" + (f" → {e.get('file')}" if e.get("file") else ""))
    sp.append("")
    (outdir / "search_strategy.md").write_text("\n".join(sp), encoding="utf-8")

    # search_report.md
    q_eff = audit.get("query_effectiveness") or []
    sr = [f"# Literature search report — {brief.get('case_id')}", "",
          f"**Research question**: {brief.get('research_question')}", "",
          f"**Status**: {status}" + (" (degraded: some result files failed; see limitations.md)" if degraded else "") +
          f" | included candidates: **{len(candidates)}** | maybe: {len(maybe)} | unique screened: {counts.get('unique_records', counts.get('unique', 0))}", "",
          "## Scope & constraints", "",
          f"- year window: {brief.get('constraints', {}).get('year_from')}–{brief.get('constraints', {}).get('year_to')}; "
          f"max results: {brief.get('constraints', {}).get('max_results')}; language: {brief.get('constraints', {}).get('language')}",
          f"- databases/sources seen: {', '.join(audit.get('source_coverage', {}).keys()) or '(none recorded)'}", "",
          "## Strategy", "",
          f"- concepts: " + "; ".join(f"**{c.get('label')}** ({len(c.get('terms') or [])} terms)" for c in (plan.get("concepts") or [])),
          f"- planned queries: {len(plan.get('queries', []))}; rounds: {len(plan.get('rounds', []))}; "
          f"execution mode: {plan.get('execution_mode')}",
          f"- queries with attached results: {len(q_eff)}", "",
          "## PRISMA-like flow", "",
          "| stage | count |", "|---|---|",
          f"| records identified | {counts.get('identified_records', 0)} |",
          f"| unique after dedup | {counts.get('unique_records', 0)} |",
          f"| screened | {counts.get('screened', 0)} |",
          f"| included | {counts.get('included', 0)} |",
          f"| maybe (not returned as candidates) | {counts.get('maybe', 0)} |",
          f"| excluded | {counts.get('excluded', 0)} |", "",
          "## Top candidates", "",
          "| # | score | year | title | venue | DOI | matched concepts |", "|---|---|---|---|---|---|---|"]
    for c in candidates[:30]:
        rel = c.get("relevance", {})
        matched = ", ".join(h.get("concept", "") for h in rel.get("matched_concepts", []))
        sr.append(f"| {c.get('candidate_rank')} | {rel.get('score')} | {c.get('year') or '-'} | "
                  f"{str(c.get('title'))[:110].replace('|', '/')} | {str(c.get('venue') or '-')[:40].replace('|', '/')} | "
                  f"{c.get('doi') or '-'} | {matched} |")
    if len(candidates) > 30:
        sr.append(f"| ... | | | {len(candidates) - 30} more in candidates.json | | | |")
    sr += ["", "## Why each top candidate was included", ""]
    for c in candidates[:10]:
        sr.append(f"- **{c.get('candidate_rank')}. {c.get('title')}** — {c.get('relevance', {}).get('reason')}")
    sr += ["", "## Coverage & gaps", "",
           "| concept | included hits | % of included |", "|---|---|---|"]
    for lab, v in (audit.get("concept_coverage") or {}).items():
        sr.append(f"| {lab} | {v.get('included_hits')} | {v.get('included_pct')}% |")
    sr += ["", f"- gaps: {len(gaps)}" + (": " + "; ".join(f"{g['concept']} ({g['reason']})" for g in gaps) if gaps else ""),
           f"- metadata gaps: " + ", ".join(f"{k} {v['pct_present']}%" for k, v in (audit.get("metadata_gaps_included") or {}).items()),
           f"- seed/known-paper recall: {seed_cov.get('matched_included', 0)}/{seed_cov.get('n_seeds', 0)} included"
           f" (maybe {seed_cov.get('matched_maybe', 0)}, missed {seed_cov.get('missed', 0)}; recall={seed_cov.get('seed_recall')})",
           f"- failed result files: {len(failed)}" + (" — " + ", ".join(f.get("file", "?") for f in failed) if failed else ""), "",
           "## Query effectiveness", "", "| query | unique | included | precision proxy |", "|---|---|---|---|"]
    for q in q_eff[:15]:
        sr.append(f"| {str(q.get('query'))[:120].replace('|', '/')} | {q.get('unique')} | {q.get('included')} | {q.get('precision_proxy')} |")
    if not q_eff:
        sr.append("| (no query attached) | | | |")
    sr += ["", f"## Next-round suggestions ({len(suggestions)})", ""]
    for s in suggestions[:15]:
        sr.append(f"- {s.get('reason')} → `{str(s.get('query'))[:200]}`")
    if not suggestions:
        sr.append("(none)")
    sr += ["", "## How to verify", "",
           "1. `candidates.json` / `ranked.json`: each candidate has `relevance.matched_concepts`, `missing_concepts`, `score`, `reason` and `provenance_all` (source/query/pointer).",
           "2. `evidence_log.json`: every query with per-query unique/included counts, and the stored result files it came from.",
           "3. `coverage_audit.json`: concept coverage, query effectiveness, source coverage, metadata gaps, seed recall, gaps, next-round suggestions.",
           "4. `screening_decisions.json`: include/maybe/exclude for every unique candidate; `dedupe_report.json`: duplicate clusters and thresholds.",
           "5. Re-run `search_collect.py` (without --fetch) + `rank.py` + `audit.py` + `assemble.py` on the same inputs to get byte-identical outputs.", "",
           "## Limits", ""]
    sr += ["- " + x for x in (audit.get("limitations") or [])]
    sr += ["- " + x for x in (brief.get("assumptions") or [])]
    sr += ["- This report covers only the records retrieved from the supplied/saved result files; no fabricated papers, no live-coverage claim.", ""]
    (outdir / "search_report.md").write_text("\n".join(sr), encoding="utf-8")

    # limitations.md
    lim = [f"# Gaps & limitations — {brief.get('case_id')}", "", "## Failed / unusable result files", ""]
    lim += [f"- {f.get('file')} [{f.get('db')}]: {f.get('status')} {str(f.get('error'))[:250]}" for f in failed] or ["- (none)"]
    lim += ["", "## Concept gaps", ""]
    lim += [f"- **{g['concept']}**: {g['reason']}" for g in gaps] or ["- (none at the 30% threshold)"]
    lim += ["", "## Metadata gaps (included)", ""]
    lim += [f"- {k}: {v['pct_present']}% present ({v['missing']} missing)" for k, v in (audit.get("metadata_gaps_included") or {}).items()]
    lim += ["", "## Seed / known-paper misses", ""]
    missed_rows = [r for r in seed_cov.get("rows", []) if r.get("status") == "missed"]
    lim += [f"- {r.get('seed', {}).get('title')} (best candidate: {(r.get('best_candidate') or {}).get('title')}, sim {r.get('similarity')})" for r in missed_rows] or ["- (none)"]
    lim += ["", "## Assumptions", ""] + ["- " + a for a in (brief.get("assumptions") or ["(none)"])]
    lim += ["", "## Non-claims", ""]
    lim += [f"- {x}" for x in (audit.get("limitations") or [])]
    lim += ["", "## Planned queries not seen in the evidence log (may be unexecuted)", ""]
    unexec = audit.get("planned_but_not_executed_round1") or []
    lim += [f"- [{p.get('db')}] {p.get('query')}" for p in unexec] or ["- (none)"]
    lim.append("")
    (outdir / "limitations.md").write_text("\n".join(lim), encoding="utf-8")

    # contract fields + result.json
    contract = brief.get("output_contract") or case.get("output_contract") or {}
    contract_keys = brief.get("contract_keys") or (["case_id"] + list(contract.keys()))
    if "case_id" not in contract_keys:
        contract_keys = ["case_id"] + contract_keys
    artifacts = {"candidates": "candidates.json", "candidates_csv": "candidates.csv", "ranked": "ranked.json",
                 "screening_decisions": "screening_decisions.json", "evidence_log": "evidence_log.json",
                 "query_plan": "query_plan.json", "query_expansion": "query_expansion.json",
                 "coverage_audit": "coverage_audit.json", "seed_coverage": "seed_coverage.json",
                 "dedupe_report": "dedupe_report.json", "next_round_queries": "next_round_queries.json",
                 "search_report": "search_report.md", "search_strategy": "search_strategy.md", "limitations": "limitations.md"}
    field_dir = outdir / "contract_fields"
    field_dir.mkdir(exist_ok=True)
    contract_values, mapping_log = {}, {}
    for key in contract_keys:
        primary, why = map_contract_key(key, status)
        mapping_log[key] = {"primary": primary, "rule": why}
        if key != "case_id":
            contract_values[key] = primary
        cf = {"field": key, "description": contract.get(key, ""), "value": primary, "rule": why, "status": status,
              "summary": {"case_id": brief.get("case_id"), "included": len(candidates), "maybe": len(maybe),
                          "unique": counts.get("unique_records", counts.get("unique")),
                          "gaps": len(gaps), "seed_recall": seed_cov.get("seed_recall"),
                          "failed_files": [f.get("file") for f in failed], "needs_more_search": needs_more},
              "artifacts": artifacts}
        (field_dir / (safe_name(key) + ".json")).write_text(json.dumps(cf, ensure_ascii=False, indent=2), encoding="utf-8")

    result = {"case_id": brief.get("case_id", "UNKNOWN"), "status": status}
    for key in contract_keys:
        if key == "case_id":
            result["case_id"] = brief.get("case_id", "UNKNOWN")
        else:
            result[key] = contract_values[key]
    result.update({
        "artifacts": artifacts,
        "output_contract_fields": {k: contract.get(k, "") for k in contract_keys if k != "case_id"},
        "contract_field_artifacts": {k: f"contract_fields/{safe_name(k)}.json" for k in contract_keys if k != "case_id"},
        "mapping_log": mapping_log,
        "degraded": degraded,
        "needs_more_search": needs_more,
        "summary": {"identified": counts.get("identified_records"), "unique": counts.get("unique_records"),
                    "included": len(candidates), "maybe": len(maybe), "excluded": counts.get("excluded"),
                    "gaps": [g["concept"] for g in gaps], "seed_recall": seed_cov.get("seed_recall"),
                    "queries_with_results": len(q_eff), "failed_files": [f.get("file") for f in failed]},
        "next_round_suggestions": suggestions,
        "limitations": (audit.get("limitations") or []) + (brief.get("assumptions") or []),
        "unresolved": ([{"issue": "failed_result_file", "message": f"{f.get('file')} {f.get('status')}: {str(f.get('error'))[:200]}"} for f in failed]
                       + [{"issue": "concept_gap", "message": f"{g['concept']}: {g['reason']}"} for g in gaps]
                       + ([{"issue": "seed_missed", "message": f"{seed_cov.get('missed')} known/seed papers not retrieved"}]
                          if seed_cov.get("missed") else [])),
        "sources": [{"file": f["path"], "kind": f["kind"], "sha256": f["sha256"]} for f in brief.get("files", [])],
        "checks": {"liveness": "no live-network claim; stored/saved results only unless search_collect --fetch was used and logged"},
    })
    (outdir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    ok = bool(ranked.get("records")) and bool(candidates) and all(k in result for k in contract_keys)
    print(f"ASSEMBLE included={len(candidates)} maybe={len(maybe)} unique={counts.get('unique_records')} status={status} "
          f"gaps={len(gaps)} seed_recall={seed_cov.get('seed_recall')} contract_keys={len(contract_keys)}")
    for k in contract_keys:
        if k != "case_id":
            print(f"  contract[{k}] -> {result.get(k)}")
    print(f"WROTE {outdir}/result.json")
    if not ok:
        print("RESULT: FAIL — no included candidates or missing contract fields; see coverage_audit.md / limitations.md")
        return 1
    print("RESULT: PASS" + (" (partial: see limitations.md)" if status == "partial" else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
