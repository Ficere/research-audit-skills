#!/usr/bin/env python3
"""Step 3: build the all-record screening sheet, validate every decision, rank included records.

Usage:
  python3 scripts/screen.py --work /app/work            # first pass: writes screening_sheet.csv + signals
  # agent writes work/criteria.json and work/screening_decisions.json (see reference/screening_rules.md)
  python3 scripts/screen.py --work /app/work            # second pass: validates + ranks

Every unique cluster after dedupe MUST have exactly one decision:
  decision: include | maybe | exclude
  include/maybe: evidence = [{"quote": "<verbatim from title/abstract/fulltext>", "locator": "title|abstract|fulltext"}]
                 (quotes are verified verbatim against the cluster text), facets_matched = [facet, ...]
  exclude: reason_codes = [code, ...] from the allowed list (see reference/screening_rules.md)
Writes work/screening_sheet.csv, work/screening_signals.json, work/screening.json, work/ranking.json.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (SKILL_NAME, SKILL_VERSION, jaccard, load_json, norm_text_lower,  # noqa: E402
                    quote_in_text, tokenize, write_json)

ALLOWED_REASONS = ["out_of_scope", "wrong_population", "wrong_intervention_or_method",
                   "wrong_outcome", "wrong_study_design", "opinion_or_nonresearch",
                   "insufficient_metadata", "no_access", "duplicate_version", "off_topic", "other"]
DEFAULT_WEIGHTS = {"facet_coverage": 0.40, "evidence_strength": 0.25,
                   "metadata_completeness": 0.15, "design_match": 0.10, "recency": 0.10}
STRENGTH = {"strong": 1.0, "medium": 0.6, "weak": 0.3}


def load_facets(work, questions):
    """Return (facets: {name: {"description","terms"}}, source, year_min, preferred_designs)."""
    crit = load_json(work / "criteria.json", None)
    source = "work/criteria.json"
    if crit is None:
        crit = load_json(work / "criteria_from_case.json", None)
        source = "work/criteria_from_case.json"
    facets = {}
    year_min = None
    preferred = []
    if isinstance(crit, dict):
        raw_facets = crit.get("facets") or crit.get("pico")
        if isinstance(raw_facets, dict):
            for name, val in raw_facets.items():
                if isinstance(val, dict):
                    terms = val.get("terms") or val.get("keywords") or val.get("synonyms") or []
                    desc = val.get("description") or val.get("definition") or ""
                elif isinstance(val, list):
                    terms, desc = val, ""
                else:
                    terms, desc = tokenize(str(val))[:8], str(val)
                if isinstance(terms, str):
                    terms = [t.strip() for t in terms.split(",") if t.strip()]
                facets[str(name)] = {"description": str(desc), "terms": [str(t).lower() for t in terms]}
        elif isinstance(raw_facets, list):
            for it in raw_facets:
                if isinstance(it, dict) and (it.get("name") or it.get("facet")):
                    name = str(it.get("name") or it.get("facet"))
                    terms = it.get("terms") or it.get("keywords") or []
                    if isinstance(terms, str):
                        terms = [t.strip() for t in terms.split(",") if t.strip()]
                    facets[name] = {"description": str(it.get("description", "")),
                                    "terms": [str(t).lower() for t in terms]}
        # term_groups synonyms may add terms to facets of the same name
        tg = crit.get("term_groups")
        if isinstance(tg, dict):
            for name, terms in tg.items():
                if name in facets and isinstance(terms, list):
                    facets[name]["terms"] = sorted(set(facets[name]["terms"]) | {str(t).lower() for t in terms})
                elif name not in facets and isinstance(terms, list):
                    facets[name] = {"description": "", "terms": [str(t).lower() for t in terms]}
        year_min = crit.get("year_min") or crit.get("min_year")
        preferred = crit.get("preferred_designs") or crit.get("preferred_study_designs") or []
    elif isinstance(crit, list):
        for it in crit:
            if isinstance(it, dict) and it.get("name"):
                facets[str(it["name"])] = {"description": str(it.get("description", "")),
                                           "terms": [str(t).lower() for t in (it.get("terms") or [])]}
    if not facets:
        # weak fallback: most frequent question tokens as a single topic facet
        text = " ".join(q.get("text", "") for q in questions)
        counts = {}
        for t in tokenize(text):
            counts[t] = counts.get(t, 0) + 1
        top = [t for t, _ in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:10]]
        facets = {"topic": {"description": "auto-derived from the research question (WEAK: write work/criteria.json)",
                            "terms": top}}
        source = "auto_derived_weak"
    if not isinstance(preferred, list):
        preferred = []
    return facets, source, year_min, [str(d).lower() for d in preferred]


def signal_hits(text, facets):
    """Lexical term-hit signals per facet (assistance only, never the decision)."""
    low = norm_text_lower(text)
    toks = set(tokenize(low, keep_stop=True))
    out = {}
    for name, spec in facets.items():
        hit_terms = []
        for term in spec.get("terms", []):
            t = term.lower().strip()
            if not t:
                continue
            if " " in t:
                if t in low:
                    hit_terms.append(term)
            elif t in toks or (len(t) >= 4 and t in low):
                hit_terms.append(term)
        out[name] = {"n_hits": len(hit_terms), "matched_terms": sorted(set(hit_terms))[:12]}
    return out


def metadata_completeness(c):
    need = ["title", "authors", "year", "venue", "doi", "abstract"]
    present = sum(1 for k in need if c.get(k) not in (None, ""))
    return present / len(need)


def recency_score(year, year_min):
    if not year:
        return 0.25
    if not year_min:
        return 0.5 if int(year) >= 2010 else 0.25
    year, ymin = int(year), int(year_min)
    if year >= ymin:
        return 1.0
    return max(0.0, 1.0 - (ymin - year) / 10.0)


def derived_strength(decision):
    locs = {str(e.get("locator", "")).lower() for e in (decision.get("evidence") or []) if isinstance(e, dict)}
    if "fulltext" in locs:
        return "strong"
    if "abstract" in locs:
        return "medium"
    return "weak"


def write_sheet(path, clusters, facets):
    cols = ["cluster_id", "decision_placeholder", "title", "year", "authors_short", "venue", "doi",
            "databases", "n_members", "has_fulltext", "needs_human_arbitration", "abstract_snippet"]
    for f in facets:
        cols.append(f"signal_{f}")
    cols += ["decision", "reason_codes", "facets_matched", "evidence_quotes", "confidence", "notes"]
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for c in clusters:
            can = c.get("canonical", {})
            sig = signal_hits(c.get("evidence_text", ""), facets)
            row = {
                "cluster_id": c["cluster_id"],
                "decision_placeholder": "TODO",
                "title": can.get("title", ""),
                "year": can.get("year", ""),
                "authors_short": (can.get("authors", "") or "")[:80],
                "venue": can.get("venue", ""),
                "doi": can.get("doi", ""),
                "databases": ";".join(c.get("databases", [])),
                "n_members": c.get("n_members"),
                "has_fulltext": c.get("has_fulltext"),
                "needs_human_arbitration": c.get("needs_human_arbitration"),
                "abstract_snippet": (can.get("abstract") or "")[:600],
            }
            for f in facets:
                row[f"signal_{f}"] = sig[f]["n_hits"]
            row.update({"decision": "", "reason_codes": "", "facets_matched": "",
                        "evidence_quotes": "", "confidence": "", "notes": ""})
            w.writerow(row)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    work = Path(a.work)
    clusters = load_json(work / "records_deduped.json", [])
    questions = load_json(work / "questions.json", [])
    if not clusters:
        print("ERROR: work/records_deduped.json missing/empty; run ingest.py and dedupe.py first.", file=sys.stderr)
        return 2
    facets, criteria_source, year_min, preferred = load_facets(work, questions)
    crit = load_json(work / "criteria.json", {}) or {}
    weights = {**DEFAULT_WEIGHTS, **(crit.get("weights") or {})}

    signals = {}
    for c in clusters:
        signals[c["cluster_id"]] = signal_hits(c.get("evidence_text", ""), facets)
    write_json(work / "screening_signals.json",
               {"criteria_source": criteria_source, "facets": facets,
                "note": "signals are lexical term-hit counts; they are assistance only and never determine decisions",
                "signals": signals})
    write_sheet(work / "screening_sheet.csv", clusters, facets)

    decisions = load_json(work / "screening_decisions.json", None)
    if decisions is None:
        print(json.dumps({"stage": "sheet_ready", "n_clusters": len(clusters),
                          "criteria_source": criteria_source, "facets": list(facets),
                          "next": "write work/criteria.json (facets/terms/weights) if missing, then "
                                  "work/screening_decisions.json for EVERY cluster, then re-run screen.py"},
                         ensure_ascii=False, indent=2))
        return 3
    if isinstance(decisions, dict) and "decisions" in decisions:
        decisions = decisions["decisions"]
    if isinstance(decisions, list):
        decisions = {str(d.get("cluster_id")): d for d in decisions if isinstance(d, dict)}
    if not isinstance(decisions, dict):
        print("ERROR: screening_decisions.json must be {cluster_id: decision} or {decisions: [...]}", file=sys.stderr)
        return 2

    errors, warnings = [], []
    cids = [c["cluster_id"] for c in clusters]
    missing = [cid for cid in cids if cid not in decisions]
    unknown = [cid for cid in decisions if cid not in set(cids)]
    if missing:
        errors.append({"error": "missing_screening_decisions", "cluster_ids": missing})
    if unknown:
        errors.append({"error": "unknown_cluster_ids", "cluster_ids": unknown})

    by_id = {c["cluster_id"]: c for c in clusters}
    validated = []
    for cid in cids:
        c = by_id[cid]
        d = decisions.get(cid)
        if not isinstance(d, dict):
            continue
        dec = str(d.get("decision", "")).strip().lower()
        item = {"cluster_id": cid, "decision": dec,
                "reason_codes": d.get("reason_codes") or [],
                "facets_matched": d.get("facets_matched") or [],
                "evidence": d.get("evidence") or [],
                "confidence": d.get("confidence"),
                "notes": d.get("notes", ""),
                "design": str(d.get("design", "")).lower() or None,
                "evidence_strength_agent": str(d.get("evidence_strength", "")).lower() or None}
        if dec not in ("include", "maybe", "exclude"):
            errors.append({"error": "invalid_decision", "cluster_id": cid, "value": dec})
        if dec in ("include", "maybe"):
            ev = item["evidence"]
            if not ev:
                errors.append({"error": "include_without_evidence", "cluster_id": cid})
            verified = []
            for e in ev:
                if not isinstance(e, dict):
                    errors.append({"error": "evidence_not_an_object", "cluster_id": cid})
                    continue
                q = str(e.get("quote", ""))
                loc = str(e.get("locator", "abstract")).lower()
                ok, why = quote_in_text(q, c.get("evidence_text", ""), min_len=12)
                in_title = quote_in_text(q, c.get("canonical", {}).get("title", ""), min_len=12)[0]
                in_abstract = quote_in_text(q, c.get("canonical", {}).get("abstract", ""), min_len=12)[0]
                in_fulltext = quote_in_text(q, c.get("canonical", {}).get("fulltext", ""), min_len=12)[0]
                if not ok:
                    errors.append({"error": "quote_not_found_in_record", "cluster_id": cid,
                                   "quote": q[:120], "detail": why})
                actual_loc = "fulltext" if in_fulltext else ("abstract" if in_abstract else ("title" if in_title else None))
                if ok and actual_loc and loc.split(":")[0] != actual_loc and loc not in ("evidence_text", "record"):
                    warnings.append({"warning": "locator_mismatch", "cluster_id": cid,
                                     "declared": loc, "actual": actual_loc})
                verified.append({"quote": q, "locator": actual_loc or loc, "verified": ok,
                                 "check": why})
            item["evidence"] = verified
            if not item["facets_matched"]:
                errors.append({"error": "include_without_facets_matched", "cluster_id": cid})
            bad_facets = [f for f in item["facets_matched"] if f not in facets]
            if bad_facets:
                errors.append({"error": "unknown_facets_matched", "cluster_id": cid, "facets": bad_facets})
            declared = item["evidence_strength_agent"]
            derived = derived_strength({"evidence": verified}) if verified else "weak"
            item["evidence_strength"] = declared if declared in STRENGTH else derived
            if declared and declared in STRENGTH and STRENGTH[declared] > STRENGTH[derived]:
                warnings.append({"warning": "declared_strength_exceeds_evidence", "cluster_id": cid,
                                 "declared": declared, "derived": derived})
                item["evidence_strength"] = derived
        else:
            if dec == "exclude":
                if not item["reason_codes"]:
                    errors.append({"error": "exclude_without_reason_code", "cluster_id": cid})
                bad = [r for r in item["reason_codes"] if r not in ALLOWED_REASONS]
                if bad:
                    errors.append({"error": "unknown_reason_code", "cluster_id": cid, "codes": bad})
                if "duplicate_version" in item["reason_codes"]:
                    warnings.append({"warning": "duplicate_version_after_dedupe", "cluster_id": cid})
            item["evidence_strength"] = "n/a"
        validated.append(item)

    # ranking of included records (and separately maybe)
    def components(cid, item):
        c = by_id[cid]
        can = c.get("canonical", {})
        n_facets = max(1, len(facets))
        cov = len([f for f in item.get("facets_matched", []) if f in facets]) / n_facets
        strength = STRENGTH.get(item.get("evidence_strength", "weak"), 0.3)
        meta = metadata_completeness(can)
        design = item.get("design")
        if preferred:
            design_score = 1.0 if (design and design in preferred) else (0.3 if design else 0.5)
        else:
            design_score = 0.5
        rec = recency_score(can.get("year"), year_min)
        comp = {"facet_coverage": cov, "evidence_strength": strength,
                "metadata_completeness": meta, "design_match": design_score, "recency": rec}
        score = sum(weights.get(k, 0) * v for k, v in comp.items())
        return score, comp

    def rank_list(decision_value):
        items = []
        for it in validated:
            if it["decision"] != decision_value:
                continue
            score, comp = components(it["cluster_id"], it)
            c = by_id[it["cluster_id"]]
            can = c.get("canonical", {})
            items.append({
                "cluster_id": it["cluster_id"], "title": can.get("title"), "year": can.get("year"),
                "doi": can.get("doi"), "venue": can.get("venue"), "databases": c.get("databases", []),
                "facets_matched": it["facets_matched"], "evidence_strength": it["evidence_strength"],
                "evidence": [{"quote": e["quote"], "locator": e.get("locator")} for e in it.get("evidence", [])],
                "score": round(score, 6), "components": {k: round(v, 6) for k, v in comp.items()},
                "needs_human_arbitration": c.get("needs_human_arbitration", False),
                "confidence": it.get("confidence"),
            })
        items.sort(key=lambda x: (-x["score"], -len(x["evidence"]), -(x["year"] or 0), x["cluster_id"]))
        for i, it in enumerate(items, start=1):
            it["rank"] = i
        return items

    included = rank_list("include")
    maybe = rank_list("maybe")
    excluded = [{"cluster_id": it["cluster_id"], "title": by_id[it["cluster_id"]].get("canonical", {}).get("title"),
                 "reason_codes": it["reason_codes"], "notes": it.get("notes", "")}
                for it in validated if it["decision"] == "exclude"]
    screened_ids = {it["cluster_id"] for it in validated}
    coverage = {"n_clusters": len(cids), "n_screened": len(screened_ids),
                "n_include": len(included), "n_maybe": len(maybe), "n_exclude": len(excluded),
                "all_records_screened": sorted(screened_ids) == sorted(cids)}
    screening = {
        "skill": {"name": SKILL_NAME, "version": SKILL_VERSION},
        "criteria_source": criteria_source, "facets": facets, "weights": weights,
        "decisions": validated, "coverage": coverage,
        "validation": {"ok": not errors, "errors": errors, "warnings": warnings},
        "allowed_reason_codes": ALLOWED_REASONS,
    }
    ranking = {
        "formula": "score = facet_coverage*w1 + evidence_strength*w2 + metadata_completeness*w3 + "
                   "+ design_match*w4 + recency*w5 (weights from criteria.json or defaults)",
        "weights": weights, "year_min": year_min, "preferred_designs": preferred,
        "included": included, "maybe": maybe,
        "note": "Ranking is transparent and reproducible; it ranks included records only. "
                "Conflicts flagged needs_human_arbitration are not resolved here.",
    }
    write_json(work / "screening.json", screening)
    write_json(work / "ranking.json", ranking)
    summary = {"coverage": coverage, "validation_ok": not errors,
               "n_errors": len(errors), "n_warnings": len(warnings),
               "example_errors": errors[:5], "n_included": len(included), "n_maybe": len(maybe),
               "n_exclude": len(excluded)}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if errors:
        print("SCREEN FAIL: fix work/screening_decisions.json and re-run screen.py", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
