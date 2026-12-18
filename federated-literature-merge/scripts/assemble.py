#!/usr/bin/env python3
"""Step 4: assemble the contracted federated-search deliverables under /app/output.

Reads work artifacts (case_brief.json, parse_report.json, merged_records.json,
dedup_report.json, coverage_report.json, arbitration_queue.json, conflicts.json,
provenance.json, query_log.json, query_plan.json) and writes:

  merged_records.json / .csv      the de-duplicated, merged result set
  provenance.json / .md           cluster -> member records -> field sources trace
  dedup_report.json / .md         duplicate clusters, rules, conflicts, review pairs
  arbitration_queue.json          borderline pairs not auto-merged
  coverage_report.json / .md      per-db / per-field coverage, overlap, single-db works, gaps
  conflicts.json                  field conflicts and resolutions
  query_log.json / query_plan.json / search_plan.md   query orchestration record
  db_config.json                  database scope + per-db status (NOT credentials)
  field_mapping.json              canonical field <- source field mapping per database
  search_report.md                one-page review report
  limitations.md                  gaps, failures, assumptions, non-claims
  contract_fields/<key>.json      summary per output_contract field
  result.json                     case_id + every output_contract field + status

Never writes credentials/API keys. Status is ok/partial; failed sources and review pairs
stay visible (status=partial when a source failed or a required database is missing).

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

OWN = {"case_brief.json", "case_brief.overrides.json", "retention_overrides.json", "env_report.json"}
FIELDS_CSV = ["cluster_id", "title", "doi", "pmid", "pmcid", "arxiv", "openalex_id", "s2_id", "author_names",
              "journal", "year", "date", "volume", "issue", "pages", "type", "url", "publisher", "license",
              "n_sources", "sources", "n_records", "merge_type", "state_status", "cluster_confidence"]
FIELD_MAPPING = [
    ("doi", {"crossref": "DOI", "europepmc": "doi", "pubmed": "articleids[idtype=doi].value", "openalex": "doi / ids.doi", "semantic_scholar": "externalIds.DOI", "arxiv": "arxiv:doi"}),
    ("pmid", {"europepmc": "pmid", "pubmed": "uid / articleids[idtype=pubmed]", "openalex": "ids.pmid", "semantic_scholar": "externalIds.PubMed"}),
    ("pmcid", {"europepmc": "pmcid", "openalex": "ids.pmcid", "semantic_scholar": "externalIds.PMC"}),
    ("title", {"crossref": "title[]", "europepmc": "title", "pubmed": "title", "openalex": "title / display_name", "semantic_scholar": "title", "arxiv": "title"}),
    ("authors", {"crossref": "author[].given/family", "europepmc": "authorString / authorList", "pubmed": "authors[].name", "openalex": "authorships[].author.display_name", "semantic_scholar": "authors[].name", "arxiv": "author/name"}),
    ("journal", {"crossref": "container-title[]", "europepmc": "journalTitle", "pubmed": "source", "openalex": "primary_location.source.display_name", "semantic_scholar": "journal.name / venue", "arxiv": "arxiv:journal_ref"}),
    ("year", {"crossref": "issued / published(.date-parts)", "europepmc": "pubYear / firstPublicationDate", "pubmed": "pubdate / sortpubdate", "openalex": "publication_year", "semantic_scholar": "year", "arxiv": "published"}),
    ("volume_issue_pages", {"crossref": "volume / issue / page", "europepmc": "journalVolume / journalIssue / pageInfo", "pubmed": "volume / issue / pages", "openalex": "biblio.volume / issue / first_page+last_page", "semantic_scholar": "journal.volume / journal.pages"}),
    ("type", {"crossref": "type", "europepmc": "pubType", "pubmed": "pubtype", "openalex": "type", "semantic_scholar": "publicationTypes", "arxiv": "constant:preprint"}),
    ("abstract", {"crossref": "abstract (JATS)", "europepmc": "abstractText", "pubmed": "abstractText / efetch", "openalex": "abstract_inverted_index", "semantic_scholar": "abstract", "arxiv": "summary"}),
    ("cited_by", {"crossref": "is-referenced-by-count", "europepmc": "citedByCount", "openalex": "cited_by_count", "semantic_scholar": "citationCount"}),
    ("url", {"crossref": "URL", "europepmc": "fullTextUrlList", "openalex": "primary_location.landing_page_url", "semantic_scholar": "url"}),
]


def safe_name(k: str) -> str:
    return (re.sub(r"[^A-Za-z0-9_.\-]+", "_", k).strip("_") or "field")[:60]


def map_contract_key(key: str, status: str, degraded: bool):
    k = key.lower()
    if k == "case_id":
        return "case_id", "verbatim case_id"
    rules = [
        (["merged", "record", "result_set", "results", "corpus", "deduplicat", "unique", "文献", "结果集", "合并"], "merged_records.json", "merged unique records"),
        (["provenance", "trace", "source_trace", "traceability", "evidence", "来源", "回溯", "溯源"], "provenance.json", "cluster -> member -> field-source trace"),
        (["coverage", "gap", "missing", "覆盖", "遗漏"], "coverage_report.json", "per-db/field coverage and gaps"),
        (["dedup", "dedupe", "duplicate", "去重"], "dedup_report.json", "duplicate cluster report and rules"),
        (["arbitration", "manual_review", "review_queue", "borderline", "仲裁"], "arbitration_queue.json", "borderline pairs awaiting human decision"),
        (["conflict", "冲突"], "conflicts.json", "field conflicts and resolutions"),
        (["query_log", "queries", "search_log", "query", "查询"], "query_log.json", "query log / per-db queries"),
        (["query_plan", "search_plan", "plan"], "query_plan.json", "per-database query plan"),
        (["db_config", "database_config", "databases", "library_config", "库配置"], "db_config.json", "database scope and per-db status"),
        (["field_mapping", "mapping", "schema", "字段映射", "标准化"], "field_mapping.json", "field mapping per database"),
        (["limitation", "uncertain", "unknown", "limitations", "局限", "不确定"], "limitations.md", "gaps and non-claims"),
        (["report", "summary", "说明", "报告"], "search_report.md", "one-page search/merge report"),
        (["status", "状态"], status, "run status"),
    ]
    for toks, target, why in rules:
        if any(t in k for t in toks):
            return target, why
    return f"contract_fields/{safe_name(key)}.json", "unmapped contract field: dedicated summary artifact"


def read_json(p: Path, default=None):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return default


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
    parse_report = read_json(work / "parse_report.json", {})
    merged_doc = read_json(work / "merged_records.json", {"records": []})
    merged = merged_doc.get("records", [])
    dedup = read_json(work / "dedup_report.json", {})
    coverage = read_json(work / "coverage_report.json", {})
    arbitration = read_json(work / "arbitration_queue.json", {"pairs": []})
    conflicts = read_json(work / "conflicts.json", {"conflicts": []})
    provenance = read_json(work / "provenance.json", {"records": []})
    query_log = read_json(work / "query_log.json", {})
    query_plan = read_json(work / "query_plan.json", {})
    case = read_json(Path(args.input) / "case.json", {})

    failed = coverage.get("failed_sources") or parse_report.get("failed_files") or []
    missing_dbs = coverage.get("missing_dbs") or []
    degraded = bool(failed) or bool(missing_dbs)
    review_pairs = arbitration.get("pairs", [])
    if not merged:
        status = "partial"
    else:
        status = "partial" if degraded else "ok"
    needs_review = bool(review_pairs)

    # ---- copies of work artifacts ----
    (outdir / "merged_records.json").write_text(json.dumps(
        {"case_id": brief.get("case_id"), "n_unique": len(merged),
         "schema": merged_doc.get("schema", {}), "records": merged}, ensure_ascii=False, indent=2), encoding="utf-8")
    (outdir / "dedup_report.json").write_text(json.dumps(dedup, ensure_ascii=False, indent=2), encoding="utf-8")
    (outdir / "coverage_report.json").write_text(json.dumps(coverage, ensure_ascii=False, indent=2), encoding="utf-8")
    (outdir / "arbitration_queue.json").write_text(json.dumps(arbitration, ensure_ascii=False, indent=2), encoding="utf-8")
    (outdir / "conflicts.json").write_text(json.dumps(conflicts, ensure_ascii=False, indent=2), encoding="utf-8")
    (outdir / "provenance.json").write_text(json.dumps(provenance, ensure_ascii=False, indent=2), encoding="utf-8")
    (outdir / "query_log.json").write_text(json.dumps(query_log, ensure_ascii=False, indent=2), encoding="utf-8")
    if query_plan:
        (outdir / "query_plan.json").write_text(json.dumps(query_plan, ensure_ascii=False, indent=2), encoding="utf-8")

    # ---- merged CSV ----
    with (outdir / "merged_records.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS_CSV, extrasaction="ignore")
        w.writeheader()
        for m in merged:
            row = dict(m)
            row["author_names"] = "; ".join(m.get("author_names") or [])
            row["sources"] = "; ".join(m.get("sources") or [])
            row["cluster_confidence"] = m.get("merge_type")
            w.writerow({k: row.get(k, "") for k in FIELDS_CSV})

    # ---- provenance.md ----
    pm = [f"# Provenance — {brief.get('case_id')}", "",
          "Every merged record lists its member records (database, file, JSON pointer, query) and which source",
          "supplied each chosen field. Field values never change without a field_sources entry.", "",
          "| cluster | title | sources | merge type | members (db / file / pointer) |", "|---|---|---|---|---|"]
    for m in provenance.get("records", []):
        members = "; ".join(f"{p.get('db')} / {p.get('file')} / {p.get('pointer')}" for p in m.get("provenance", []))
        pm.append(f"| {m.get('cluster_id')} | {str(m.get('title'))[:80].replace('|', '/')} | {', '.join(m.get('sources', []))} | "
                  f"{m.get('merge_type')} | {members[:240].replace('|', '/')} |")
    pm += ["", "## Field-level sources (first 40 multi-source records)", ""]
    for m in provenance.get("records", [])[:40]:
        fs = m.get("field_sources") or {}
        bits = ", ".join(f"{f}<-{v.get('db')}" for f, v in fs.items())
        pm.append(f"- **{m.get('cluster_id')}**: {bits}")
    pm += ["", "## Merge reasons", ""]
    for m in provenance.get("records", []):
        if m.get("merge_reasons"):
            for r in m["merge_reasons"]:
                pm.append(f"- {m.get('cluster_id')} {' vs '.join(str(x) for x in r.get('between', []))}: "
                          f"{r.get('kind')} {r.get('field')}={str(r.get('value'))[:60]} ({r.get('detail')})")
    pm.append("")
    (outdir / "provenance.md").write_text("\n".join(pm), encoding="utf-8")

    # ---- db_config.json and field_mapping.json ----
    dbs = brief.get("databases") or coverage.get("database_scope") or []
    db_cfg = {"case_id": brief.get("case_id"), "databases_in_scope": dbs,
              "per_db_status": {}, "credentials": "NOT stored in this package; use runtime-provided authorized access only",
              "execution_mode": query_log.get("execution_mode", "unknown")}
    for db in dbs:
        norm = str(db).lower()
        p = (parse_report.get("per_db") or {}).get(norm) or (parse_report.get("per_db") or {}).get(db) or {}
        db_cfg["per_db_status"][norm] = {
            "files": p.get("files", 0), "records_parsed": p.get("records", 0),
            "available": norm in (coverage.get("available_dbs") or []),
            "query_budget": ((query_plan.get("constraints") or {}).get("per_db_query_budget")),
            "max_results": ((query_plan.get("constraints") or {}).get("per_db_max_results")),
        }
    (outdir / "db_config.json").write_text(json.dumps(db_cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    fm = {"case_id": brief.get("case_id"),
          "canonical_fields": ["record_uid", "db", "title", "doi", "pmid", "pmcid", "arxiv", "openalex_id", "s2_id",
                               "authors[{family,given,name}]", "journal", "year", "date", "volume", "issue", "pages",
                               "type (article|review|preprint|book_chapter|proceedings|dataset|other|unknown)",
                               "abstract", "url", "publisher", "license", "cited_by", "source_id",
                               "provenance{file,pointer,query,retrieved_at}", "missing[]"],
          "mapping": [{"canonical": c, "sources": s} for c, s in FIELD_MAPPING],
          "rules": {"missing_vs_unknown": "empty string/null = not provided by that source (kept in missing[]); 'unknown' is used only for unmappable type",
                    "author_normalization": "family/given/name; author strings split into family+given; deduplicated by normalized name",
                    "type_normalization": "source type strings mapped to a small canonical vocabulary",
                    "identifier_normalization": "DOI lowercase without resolver prefix; PMID digits; PMCID PMC+digits; arXiv without version; OpenAlex W-id; S2 paperId"},
          }
    (outdir / "field_mapping.json").write_text(json.dumps(fm, ensure_ascii=False, indent=2), encoding="utf-8")

    # ---- markdown copies ----
    for name in ("dedup_report.md", "coverage_report.md"):
        src = work / name
        if src.exists():
            (outdir / name).write_text(src.read_text(encoding="utf-8"), encoding="utf-8")

    # ---- search_report.md ----
    rc = coverage.get("reference_coverage") or {}
    sr = [f"# Search & merge report — {brief.get('case_id')}", "",
          f"**Research question**: {brief.get('research_question')}", "",
          f"**Status**: {status}" + (" (degraded: some sources missing/failed; see limitations)" if degraded else "") +
          f" | unique works: {len(merged)} | input records: {parse_report.get('totals', {}).get('records', 0)}", "",
          "## Sources", "",
          "| database | files | records parsed | available |", "|---|---|---|---|"]
    for db, v in (parse_report.get("per_db") or {}).items():
        sr.append(f"| {db} | {v.get('files', 0)} | {v.get('records', 0)} | "
                  f"{'yes' if db in (coverage.get('available_dbs') or []) else 'no'} |")
    sr += ["", f"Failed/empty sources: {len(failed)}; missing databases: {missing_dbs}", "",
           "## De-duplication & merge", "",
           f"- unique works: **{len(merged)}** from {dedup.get('input_records', 0)} records "
           f"(duplicates removed {dedup.get('duplicate_records_removed', 0)}; rate {dedup.get('duplicate_rate')})",
           f"- clusters by size: {dedup.get('clusters_by_size')}; identifier merges {dedup.get('merges_by_identifier')}, "
           f"fuzzy merges {dedup.get('merges_by_fuzzy')}, multi-source clusters {dedup.get('multi_source_clusters')}",
           f"- field conflicts: {dedup.get('conflict_count', 0)} (resolutions in conflicts.json); "
           f"borderline pairs awaiting human review: {len(review_pairs)}",
           f"- state: {dedup.get('state')}", "",
           "### Merged works", "",
           "| cluster | year | title | sources | DOI | type |", "|---|---|---|---|---|---|"]
    for m in merged[:60]:
        sr.append(f"| {m.get('cluster_id')} | {m.get('year') or '-'} | {str(m.get('title'))[:100].replace('|', '/')} | "
                  f"{', '.join(m.get('sources') or [])} | {m.get('doi') or '-'} | {m.get('type')} |")
    if len(merged) > 60:
        sr.append(f"| ... | | {len(merged) - 60} more works in merged_records.json | | | |")
    fc = coverage.get("field_coverage") or {}
    sr += ["", "## Coverage", "",
           f"- overlap matrix and per-field coverage: see coverage_report.md; field coverage (merged): "
           + ", ".join(f"{f}={v.get('pct')}%" for f, v in list(fc.items())[:10]),
           f"- single-database-only works: {len(coverage.get('single_db_clusters', []))} (listed in coverage_report.md)",
           f"- retained reference graph: {rc.get('n_references', 0)} references, matched {rc.get('matched', 0)} "
           f"({rc.get('coverage_pct')}%)" + (f"; {len(rc.get('missed', []))} missed and listed" if rc.get('missed') else ""), "",
           "## Query record", "",
           f"- execution mode: {query_log.get('execution_mode')}",
           f"- queries by database: {json.dumps(query_log.get('queries_by_db', {}), ensure_ascii=False)[:600]}",
           "- per-db planned syntax: query_plan.json / search_plan.md" if query_plan else "- no query plan generated", "",
           "## How to verify", "",
           "1. `merged_records.json` -> `provenance.json`: each cluster lists member file + JSON pointer + query, and field_sources for chosen values.",
           "2. `dedup_report.json` -> rules/thresholds; borderline pairs are in `arbitration_queue.json` (never silently merged).",
           "3. `coverage_report.json`: per-db counts, overlap matrix, field coverage, single-db-only works, failed sources, reference coverage.",
           "4. `conflicts.json`: every field disagreement, its source values and the resolution rule applied.",
           "5. Re-run `normalize.py` + `dedupe_merge.py` + `assemble.py` on the same /input to obtain byte-identical outputs.", "",
           "## Limits", ""]
    sr += ["- " + x for x in (coverage.get("limitations") or [])]
    sr += ["- " + x for x in (brief.get("assumptions") or [])]
    sr += ["- No credentials are stored in this package; any live retrieval must use runtime-authorized access.",
           "- This report was produced from the supplied /input files only; it makes no live-network or global-completeness claim."]
    sr.append("")
    (outdir / "search_report.md").write_text("\n".join(sr), encoding="utf-8")

    # ---- search_plan.md ----
    if query_plan:
        sp = [f"# Query plan — {query_plan.get('case_id')}", "",
              f"- This file is generated **before/independently of execution**; `execution_mode`: {query_plan.get('execution_mode')}",
              f"- {query_plan.get('execution_note', '')}", "",
              "## Concepts", ""]
        for g in query_plan.get("concepts", []):
            sp.append(f"- **{g.get('label')}**: {', '.join(g.get('terms', []))}")
        sp += ["", "## Per-database queries", ""]
        for d in query_plan.get("databases", []):
            sp += [f"### {d.get('db')}", "", f"- endpoint: {d.get('endpoint')}", f"- syntax: `{d.get('syntax')}`",
                   f"- budget: {d.get('query_budget')} queries, max {d.get('max_results')} results",
                   f"- URL (round 1): `{d.get('url')}`", f"- notes: {d.get('notes')}", "", "| round | purpose | query |", "|---|---|---|"]
            for v in d.get("query_variants", []):
                sp.append(f"| {v.get('round')} | {v.get('purpose')} | `{str(v.get('query'))[:240]}` |")
            sp.append("")
        sp += ["## Rounds & stop rules", ""]
        for r in query_plan.get("rounds", []):
            sp.append(f"- round {r.get('round')}: {r.get('goal')} (stop: {r.get('stop_rule')})")
        sp.append("")
        (outdir / "search_plan.md").write_text("\n".join(sp), encoding="utf-8")

    # ---- limitations.md ----
    lim = [f"# Gaps & limitations — {brief.get('case_id')}", "", "## Failed / missing sources", ""]
    lim += [f"- {f.get('file')} [{f.get('db')}] status={f.get('status')} error={str(f.get('error'))[:300]}" for f in failed] or ["- (none)"]
    if missing_dbs:
        lim += ["", "## Databases in scope without usable responses", ""] + [f"- {d}" for d in missing_dbs]
    lim += ["", "## Assumptions", ""] + ["- " + a for a in (brief.get("assumptions") or ["(none)"])]
    lim += ["", "## Non-claims / scope", ""] + ["- " + x for x in (coverage.get("limitations") or [])]
    if review_pairs:
        lim += ["", f"## Pending human decisions", "", f"- {len(review_pairs)} borderline duplicate pairs are listed in arbitration_queue.json and were NOT merged."]
    lim.append("")
    (outdir / "limitations.md").write_text("\n".join(lim), encoding="utf-8")

    # ---- contract artifacts + result.json ----
    contract_keys = brief.get("contract_keys") or (["case_id"] + list((case.get("output_contract") or {}).keys()))
    contract = brief.get("output_contract") or case.get("output_contract") or {}
    if "case_id" not in contract_keys:
        contract_keys = ["case_id"] + contract_keys
    field_dir = outdir / "contract_fields"
    field_dir.mkdir(exist_ok=True)
    artifacts = {
        "merged_records": "merged_records.json", "merged_records_csv": "merged_records.csv",
        "provenance": "provenance.json", "dedup_report": "dedup_report.json", "coverage_report": "coverage_report.json",
        "arbitration_queue": "arbitration_queue.json", "conflicts": "conflicts.json", "query_log": "query_log.json",
        "db_config": "db_config.json", "field_mapping": "field_mapping.json", "search_report": "search_report.md",
        "limitations": "limitations.md",
    }
    if query_plan:
        artifacts["query_plan"] = "query_plan.json"
        artifacts["search_plan"] = "search_plan.md"
    contract_values, mapping_log = {}, {}
    for key in contract_keys:
        primary, why = map_contract_key(key, status, degraded)
        mapping_log[key] = {"primary": primary, "rule": why}
        if key != "case_id":
            contract_values[key] = primary
        cf = {"field": key, "description": contract.get(key, ""), "value": primary, "rule": why,
              "status": status, "degraded": degraded, "needs_review": needs_review,
              "summary": {"case_id": brief.get("case_id"), "unique_works": len(merged),
                          "input_records": parse_report.get("totals", {}).get("records", 0),
                          "sources": coverage.get("available_dbs", []), "missing_dbs": missing_dbs,
                          "failed_sources": [f.get("file") for f in failed], "review_pairs": len(review_pairs),
                          "conflicts": len(conflicts.get("conflicts", []))},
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
        "needs_review": needs_review,
        "summary": {"unique_works": len(merged), "input_records": parse_report.get("totals", {}).get("records", 0),
                    "duplicates_removed": dedup.get("duplicate_records_removed", 0),
                    "multi_source_clusters": dedup.get("multi_source_clusters", 0),
                    "available_dbs": coverage.get("available_dbs", []), "missing_dbs": missing_dbs,
                    "failed_sources": [f.get("file") for f in failed],
                    "conflicts": len(conflicts.get("conflicts", [])), "review_pairs": len(review_pairs),
                    "reference_coverage": (coverage.get("reference_coverage") or {}).get("coverage_pct")},
        "limitations": coverage.get("limitations", []) + brief.get("assumptions", []),
        "unresolved": ([{"issue": "source_failure", "message": f"{f.get('file')} [{f.get('db')}] {f.get('status')}: {str(f.get('error'))[:200]}"} for f in failed]
                       + ([{"issue": "missing_database", "message": d} for d in missing_dbs])
                       + ([{"issue": "borderline_duplicates", "message": f"{len(review_pairs)} pairs await human arbitration (arbitration_queue.json)"}] if review_pairs else [])),
        "sources": [{"file": f["path"], "kind": f["kind"], "sha256": f["sha256"]} for f in brief.get("files", [])],
    })
    (outdir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    ok = bool(merged) and all(k in result for k in contract_keys)
    print(f"ASSEMBLE unique_works={len(merged)} status={status} degraded={degraded} needs_review={needs_review} "
          f"contract_keys={len(contract_keys)}")
    for k in contract_keys:
        if k != "case_id":
            print(f"  contract[{k}] -> {result.get(k)}")
    print(f"WROTE {outdir}/result.json")
    if not ok:
        print("RESULT: FAIL — no merged records or missing contract fields; see parse_report.json / limitations.md")
        return 1
    print("RESULT: PASS" + (" (with gaps: see limitations.md / coverage_report.md)" if degraded else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
