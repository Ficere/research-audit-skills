#!/usr/bin/env python3
"""Step 5: audit coverage, query effectiveness, metadata gaps and seed recall; propose next round.

Reads query_plan.json, ranked.json, candidates.json, ingest_report.json, evidence_log.json,
case_brief.json (+ seed/known-paper files under /input) and writes:

  coverage_audit.json / .md   concept coverage, gaps, per-source coverage, query effectiveness,
                              metadata gaps, seed recall, PRISMA-like counts, next-round suggestions
  seed_coverage.json          seed -> matched candidate / missed (with best candidate)
  next_round_queries.json     concrete follow-up queries for the gaps
  next_round_terms.json       extra terms for plan_queries.py round 3

Usage:
  python3 audit.py --input /input --brief /app/work/case_brief.json --work /app/work
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rank import title_sim, norm_text, year_of  # noqa: E402
from search_collect import get_any, strip_html, norm_doi, parse_year  # noqa: E402


def load_seeds(input_dir: Path, brief):
    seeds = []
    for f in brief.get("files", []):
        if f.get("kind") != "seeds":
            continue
        p = input_dir / f["path"]
        if not p.exists():
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
            if p.suffix.lower() in (".jsonl", ".ndjson"):
                objs = [json.loads(l) for l in text.splitlines() if l.strip()]
            elif p.suffix.lower() == ".csv":
                import csv
                with p.open(encoding="utf-8", errors="replace", newline="") as fh:
                    objs = list(csv.DictReader(fh))
            else:
                data = json.loads(text)
                objs = data if isinstance(data, list) else [data]
        except Exception:  # noqa: BLE001
            continue
        candidates = []

        def collect(o):
            if isinstance(o, list):
                for x in o:
                    if isinstance(x, dict):
                        collect(x)
            elif isinstance(o, dict):
                hit = False
                for key in ("seeds", "known", "known_papers", "key_papers", "papers", "references", "references_list", "records", "items", "results", "data", "nodes"):
                    if key in o and isinstance(o[key], (list, dict)):
                        collect(o[key])
                        hit = True
                if not hit and any(isinstance(o.get(k), str) for k in ("title", "Title", "doi", "DOI")):
                    candidates.append(o)
                elif any(isinstance(o.get(k), str) for k in ("title", "Title", "doi", "DOI")) and any(k in o for k in ("year", "authors")):
                    candidates.append(o)

        for o in objs:
            collect(o)
        seen = set()
        for c in candidates:
            title = strip_html(get_any(c, ["title", "Title", "display_name", "name"]))
            doi = norm_doi(get_any(c, ["doi", "DOI"]))
            year = parse_year(get_any(c, ["year", "Year", "publication_year", "published", "date"]))
            key = (doi, norm_text(title))
            if (not title and not doi) or key in seen:
                continue
            seen.add(key)
            seeds.append({"title": title, "doi": doi, "year": year, "source_file": f["path"]})
    return seeds


def seed_match(seed, records):
    """Find best matching record: DOI exact, else title_sim."""
    if seed.get("doi"):
        for r in records:
            if (r.get("doi") or "").lower() == seed["doi"].lower() or seed["doi"].lower() in (r.get("doi_all") or []):
                return r, 1.0, "doi"
    best, best_sim = None, 0.0
    for r in records:
        if not r.get("title"):
            continue
        sim = title_sim(seed.get("title", ""), r.get("title", ""))
        for tv in r.get("title_variants") or []:
            sim = max(sim, title_sim(seed.get("title", ""), tv.get("title", "")))
        if sim > best_sim:
            best, best_sim = r, sim
    if best is not None and best_sim >= 0.85:
        return best, best_sim, "title"
    return None, round(best_sim, 3), "none"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--brief", default="/app/work/case_brief.json")
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    inp = Path(args.input)
    work = Path(args.work)
    brief = json.loads(Path(args.brief).read_text(encoding="utf-8"))
    plan = json.loads((work / "query_plan.json").read_text(encoding="utf-8")) if (work / "query_plan.json").exists() else {}
    ranked = json.loads((work / "ranked.json").read_text(encoding="utf-8"))
    candidates_doc = json.loads((work / "candidates.json").read_text(encoding="utf-8"))
    ingest = json.loads((work / "ingest_report.json").read_text(encoding="utf-8")) if (work / "ingest_report.json").exists() else {}
    evidence = json.loads((work / "evidence_log.json").read_text(encoding="utf-8")) if (work / "evidence_log.json").exists() else {}

    records = ranked.get("records", [])
    included = [r for r in records if r.get("relevance", {}).get("decision") == "include"]
    maybe = [r for r in records if r.get("relevance", {}).get("decision") == "maybe"]
    excluded = [r for r in records if r.get("relevance", {}).get("decision") == "exclude"]
    concepts = brief.get("concepts") or plan.get("concepts") or []
    labels = [c.get("label") for c in concepts]

    # concept coverage
    concept_cov = {}
    for lab in labels:
        all_hits = [r for r in records if any(h.get("concept") == lab and h.get("score", 0) > 0
                                              for h in r.get("relevance", {}).get("matched_concepts", []))]
        inc_hits = [r for r in included if any(h.get("concept") == lab and h.get("score", 0) > 0
                                               for h in r.get("relevance", {}).get("matched_concepts", []))]
        concept_cov[lab] = {
            "records_any": len(all_hits), "included_hits": len(inc_hits),
            "included_pct": round(100.0 * len(inc_hits) / max(1, len(included)), 1),
            "example_included": [{"rank": r.get("rank"), "title": r.get("title")} for r in inc_hits[:3]],
        }
    gaps = []
    for lab, v in concept_cov.items():
        if v["included_hits"] == 0 or v["included_pct"] < 30:
            gaps.append({"concept": lab, "reason": "no included candidate matches this concept" if v["included_hits"] == 0
                         else f"only {v['included_pct']}% of included candidates match this concept",
                         "n_any_records": v["records_any"], "n_included": v["included_hits"]})

    # query effectiveness
    q_stats = defaultdict(lambda: {"records": 0, "unique": set(), "included": set(), "maybe": set(), "dbs": set()})
    for r in records:
        qs = []
        if (r.get("provenance") or {}).get("query"):
            qs.append(r["provenance"]["query"])
        for q in r.get("queries") or []:
            if q not in qs:
                qs.append(q)
        for p in r.get("provenance_all") or []:
            if isinstance(p, dict) and p.get("query") and p["query"] not in qs:
                qs.append(p["query"])
        for q in qs:
            st = q_stats[q]
            st["records"] += 1
            st["unique"].add(r.get("rid"))
            dec = r.get("relevance", {}).get("decision")
            if dec == "include":
                st["included"].add(r.get("rid"))
            elif dec == "maybe":
                st["maybe"].add(r.get("rid"))
            st["dbs"].add(r.get("db"))
    queries = []
    for q, st in q_stats.items():
        n_unique = len(st["unique"])
        queries.append({"query": q, "dbs": sorted(st["dbs"]), "records": st["records"], "unique": n_unique,
                        "included": len(st["included"]), "maybe": len(st["maybe"]),
                        "precision_proxy": round(len(st["included"]) / max(1, n_unique), 3)})
    queries.sort(key=lambda x: (-x["included"], -x["unique"], x["query"]))
    # planned/executed coverage of queries
    planned = plan.get("queries") or []
    executed = set(q_stats.keys())
    unexecuted = [p for p in planned if p.get("round") == 1 and p.get("query") not in executed and not any(
        q and (p.get("query") in q or q in p.get("query")) for q in executed)]

    # source coverage
    src_stats = {}
    for db in sorted(set(d for r in records for d in (r.get("db_sources") or [r.get("db")]))):
        rs = [r for r in records if db in (r.get("db_sources") or [r.get("db")])]
        inc = [r for r in rs if r.get("relevance", {}).get("decision") == "include"]
        src_stats[db] = {"unique": len(rs), "included": len(inc),
                         "include_rate": round(len(inc) / max(1, len(rs)), 3),
                         "single_db_only": sum(1 for r in rs if len(r.get("db_sources") or [r.get("db")]) == 1),
                         "records_parsed": (ingest.get("per_db") or {}).get(db, {}).get("records")}

    # metadata gaps on included
    meta_gaps = {}
    for f in ["doi", "authors", "year", "venue", "abstract", "url"]:
        missing = [r for r in included if r.get(f) in (None, "", [], {})]
        meta_gaps[f] = {"missing": len(missing), "pct_present": round(100.0 * (len(included) - len(missing)) / max(1, len(included)), 1)}

    # year distribution
    years = Counter(year_of(r) or 0 for r in included)

    # seed recall
    seeds = load_seeds(inp, brief)
    seed_rows = []
    matched_included = matched_maybe = 0
    for s in seeds:
        r_inc, sim, how = seed_match(s, included)
        r_any, sim_any, how_any = seed_match(s, maybe)
        if r_inc:
            matched_included += 1
            seed_rows.append({"seed": s, "status": "included", "matched": {"rid": r_inc.get("rid"), "title": r_inc.get("title"),
                              "doi": r_inc.get("doi"), "year": year_of(r_inc), "rank": r_inc.get("rank")}, "similarity": sim, "by": how})
        elif r_any:
            matched_maybe += 1
            seed_rows.append({"seed": s, "status": "maybe", "matched": {"rid": r_any.get("rid"), "title": r_any.get("title"),
                              "doi": r_any.get("doi"), "year": year_of(r_any), "rank": r_any.get("rank")}, "similarity": sim_any, "by": how_any})
        else:
            # best candidate overall for reporting
            best, best_sim = None, 0.0
            for r in records:
                sm = title_sim(s.get("title", ""), r.get("title", ""))
                if sm > best_sim:
                    best, best_sim = r, sm
            seed_rows.append({"seed": s, "status": "missed",
                              "best_candidate": {"rid": best.get("rid"), "title": best.get("title"),
                                                 "rank": best.get("rank")} if best else None,
                              "similarity": round(best_sim, 3)})
    seed_cov = {
        "case_id": brief.get("case_id"),
        "n_seeds": len(seeds), "matched_included": matched_included, "matched_maybe": matched_maybe,
        "missed": len(seeds) - matched_included - matched_maybe,
        "seed_recall": round(matched_included / max(1, len(seeds)), 3) if seeds else None,
        "rows": seed_rows,
        "note": "Seed/known-paper files are used only to audit recall; they are not added to the candidate list unless retrieved.",
    }
    (work / "seed_coverage.json").write_text(json.dumps(seed_cov, ensure_ascii=False, indent=2), encoding="utf-8")

    # next-round suggestions
    suggestions = []
    next_terms = []
    for g in gaps:
        c = next((x for x in concepts if x.get("label") == g["concept"]), {"label": g["concept"], "terms": [g["concept"]]})
        core = " AND ".join(f'"{t}"' for t in [c["terms"][0]] + [x["terms"][0] for x in concepts if x.get("label") != g["concept"]][:3])
        suggestions.append({"reason": g["reason"], "gap_concept": g["concept"],
                            "query": core, "suggested_terms": c.get("terms", [])[:8]})
        next_terms += [str(t) for t in c.get("terms", [])[:8]]
    for row in seed_rows:
        if row["status"] == "missed" and row.get("seed", {}).get("title"):
            suggestions.append({"reason": "seed/known paper not retrieved", "seed_title": row["seed"]["title"],
                                "query": f'"{row["seed"]["title"]}"'})
            next_terms.append(row["seed"]["title"])
    if len(included) < 3:
        suggestions.append({"reason": "too few included candidates (<3): relax one concept / add synonyms",
                            "query": " OR ".join(f'"{t}"' for t in [t for c in concepts for t in c.get("terms", [])][:8])})
        for c in concepts:
            next_terms += [str(t) for t in c.get("terms", [])[1:6]]
    # gap in recency?
    cons = brief.get("constraints", {})
    if (cons.get("year_from") or cons.get("year_to")) and years:
        yf, yt = cons.get("year_from") or 0, cons.get("year_to") or 3000
        inwin = sum(v for y, v in years.items() if y and yf <= y <= yt)
        if inwin == 0:
            suggestions.append({"reason": "no included candidates inside the requested year window",
                                "query": " AND ".join(f'"{c["terms"][0]}"' for c in concepts[:3]) + f' {yf}-{yt}'})
    next_terms = list(dict.fromkeys([t for t in next_terms if t]))[:30]
    (work / "next_round_terms.json").write_text(json.dumps({"terms": next_terms,
                                                            "source": "audit.py gaps/seeds"}, ensure_ascii=False, indent=2), encoding="utf-8")
    (work / "next_round_queries.json").write_text(json.dumps({"case_id": brief.get("case_id"), "suggestions": suggestions},
                                                             ensure_ascii=False, indent=2), encoding="utf-8")

    counts = ranked.get("counts", {})
    audit = {
        "case_id": brief.get("case_id"),
        "research_question": brief.get("research_question"),
        "counts": {"identified_records": counts.get("input_records", len(records)),
                   "unique_records": counts.get("unique", len(records)),
                   "screened": len(records), "included": len(included), "maybe": len(maybe),
                   "excluded": len(excluded), "candidates_returned": counts.get("candidates_returned", len(candidates_doc.get("candidates", [])))},
        "prisma_like": {"identification": counts.get("input_records", len(records)),
                        "after_dedup": counts.get("unique", len(records)),
                        "screened": len(records), "included": len(included), "maybe": len(maybe),
                        "excluded": len(excluded)},
        "concept_coverage": concept_cov,
        "gaps": gaps,
        "query_effectiveness": queries,
        "planned_but_not_executed_round1": unexecuted[:20],
        "source_coverage": src_stats,
        "metadata_gaps_included": meta_gaps,
        "year_distribution_included": {str(k): v for k, v in sorted(years.items())},
        "seed_coverage": {k: seed_cov[k] for k in ("n_seeds", "matched_included", "matched_maybe", "missed", "seed_recall")},
        "next_round_suggestions": suggestions,
        "failed_files": ingest.get("failed_files", []),
        "limitations": [
            "Coverage is measured only against the candidates actually retrieved/ingested; it is not a global recall estimate.",
            "Precision proxy = included/unique per query, not a human relevance judgement.",
            "Seed recall is computed only if known/seed papers were supplied in /input; otherwise it is null.",
            "Scores use lexical concept matching; semantic equivalents outside the term list are missed unless added to concepts/overrides.",
            "No live remote coverage claim; stored results or runtime-authorized retrieval only.",
        ],
    }
    (work / "coverage_audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")

    md = [f"# Coverage audit — {brief.get('case_id')}", "",
          f"**Question**: {brief.get('research_question')}", "",
          f"- identified records: {audit['counts']['identified_records']} -> unique: {audit['counts']['unique_records']} "
          f"-> included: {audit['counts']['included']} / maybe: {audit['counts']['maybe']} / excluded: {audit['counts']['excluded']} "
          f"(returned: {audit['counts']['candidates_returned']})", "",
          "## Concept coverage", "", "| concept | records hit | included hits | % of included |", "|---|---|---|---|"]
    for lab, v in concept_cov.items():
        md.append(f"| {lab} | {v['records_any']} | {v['included_hits']} | {v['included_pct']}% |")
    md += ["", f"## Gaps ({len(gaps)})", ""]
    if not gaps:
        md.append("(none at the 30% threshold)")
    for g in gaps:
        md.append(f"- **{g['concept']}**: {g['reason']} (any records: {g['n_any_records']}, included: {g['n_included']})")
    md += ["", "## Query effectiveness", "", "| query | dbs | records | unique | included | precision proxy |", "|---|---|---|---|---|---|"]
    for q in queries[:30]:
        md.append(f"| {str(q['query'])[:120].replace('|', '/')} | {', '.join(q['dbs'])} | {q['records']} | {q['unique']} | {q['included']} | {q['precision_proxy']} |")
    if not queries:
        md.append("| (no query attached to records) | | | | | |")
    md += ["", "## Source coverage", "", "| database | unique | included | include rate | single-db only |", "|---|---|---|---|---|"]
    for db, v in src_stats.items():
        md.append(f"| {db} | {v['unique']} | {v['included']} | {v['include_rate']} | {v['single_db_only']} |")
    md += ["", "## Metadata gaps (included candidates)", "", "| field | present % | missing |", "|---|---|---|"]
    for f, v in meta_gaps.items():
        md.append(f"| {f} | {v['pct_present']}% | {v['missing']} |")
    md += ["", "## Year distribution (included)", "", ", ".join(f"{y}: {n}" for y, n in sorted(years.items())) or "(none)"]
    md += ["", f"## Seed / known-paper recall: {seed_cov['matched_included']}/{seed_cov['n_seeds']} included"
           f" (+{seed_cov['matched_maybe']} maybe, {seed_cov['missed']} missed; recall={seed_cov['seed_recall']})", ""]
    if seed_rows:
        md += ["| seed | status | matched / best candidate | similarity |", "|---|---|---|---|"]
        for row in seed_rows:
            m = row.get("matched") or row.get("best_candidate") or {}
            md.append(f"| {str(row['seed'].get('title'))[:100].replace('|', '/')} | {row['status']} | "
                      f"{m.get('rank', '-')}: {str(m.get('title'))[:80].replace('|', '/')} | {row.get('similarity')} |")
    md += ["", f"## Next-round suggestions ({len(suggestions)})", ""]
    if not suggestions:
        md.append("(none)")
    for s in suggestions:
        md.append(f"- {s['reason']} → `{str(s.get('query'))[:160]}`" + (f" (terms: {', '.join(s.get('suggested_terms', [])[:6])})" if s.get("suggested_terms") else ""))
    if audit["planned_but_not_executed_round1"]:
        md += ["", "## Planned round-1 queries without an attached stored query (may be unexecuted)", ""]
        for p in audit["planned_but_not_executed_round1"]:
            md.append(f"- [{p.get('db')}] {str(p.get('query'))[:160]}")
    if audit["failed_files"]:
        md += ["", "## Failed / unusable result files", ""]
        for f in audit["failed_files"]:
            md.append(f"- {f.get('file')} [{f.get('db')}]: {f.get('status')} {str(f.get('error'))[:200]}")
    md += ["", "## Limitations", ""] + ["- " + x for x in audit["limitations"]] + [""]
    (work / "coverage_audit.md").write_text("\n".join(md), encoding="utf-8")

    print(f"AUDIT unique={counts.get('unique')} included={len(included)} gaps={len(gaps)} seeds={len(seeds)} "
          f"seed_included={matched_included} seed_missed={seed_cov['missed']} suggestions={len(suggestions)}")
    for g in gaps:
        print(f"  GAP {g['concept']}: {g['reason']}")
    print(f"WROTE {work}/coverage_audit.json, coverage_audit.md, seed_coverage.json, next_round_queries.json, next_round_terms.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
