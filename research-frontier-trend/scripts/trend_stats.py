#!/usr/bin/env python3
"""Deterministic trend statistics from corpus.json + analysis.json.

Computes year counts (and alternate-year-field counts), growth, period aggregates,
topic evolution (term_map normalisation, first/last year, per-period counts, status),
topic co-occurrence, representative-work candidates per stage, gap matrix from
object/scale annotations, and recomputes every numeric claim in analysis.claims.

Writes <work>/stats.json. No causal claims, no invented numbers.
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import norm_key, read_json, write_json  # noqa: E402

STATUS_RULE = (
    "total<3 => sparse; with >=2 periods: first=0,last>0 => emerging; last=0,first>0 => declining; "
    "last>first => growing; last<0.6*first and total>=5 => declining; else stable. "
    "One period: compare halves of the year span with the same rule. Descriptive only, not significance."
)

ALLOWED_CLAIM_KINDS = [
    "year_count", "total_records", "topic_count", "topic_first_year", "topic_last_year",
    "topic_period_count", "growth_delta", "type_count", "coverage_years", "period_count",
    "stage_count", "citation_median", "topic_share",
]


def load_inputs(work):
    work = Path(work)
    corpus = read_json(work / "corpus.json", {}) or {}
    analysis = read_json(work / "analysis.json", None)
    manifest = read_json(work / "input_manifest.json", {}) or {}
    blocks = read_json(work / "blocks.json", []) or []
    return corpus, analysis, manifest, blocks


def build_view(corpus, analysis):
    analysis = analysis or {}
    records = corpus.get("records") or []
    excluded = {}
    for item in analysis.get("excluded_records") or []:
        if isinstance(item, dict) and item.get("record_id"):
            excluded[str(item["record_id"])] = str(item.get("reason") or "")
        elif isinstance(item, str):
            excluded[item] = ""

    # term normalisation map
    raw_map = analysis.get("term_map") or {}
    variant_to_canon = {}
    canon_variants = {}
    for canon, variants in raw_map.items():
        vs = variants if isinstance(variants, list) else [variants]
        allv = [canon] + [str(v) for v in vs]
        clean = []
        for v in allv:
            k = norm_key(v)
            if not k:
                continue
            if k in variant_to_canon and variant_to_canon[k] != canon:
                # conflict: first canonical wins; validator reports duplicate
                continue
            variant_to_canon[k] = str(canon)
            clean.append(str(v))
        canon_variants[str(canon)] = clean
    ignore = {norm_key(t) for t in (analysis.get("ignore_terms") or [])}

    annotations = analysis.get("record_annotations") or {}
    if not isinstance(annotations, dict):
        annotations = {}
    tb = analysis.get("time_basis") or {}
    primary = tb.get("primary_field") or "year"
    alt_fields = tb.get("alternate_fields") or []

    view_records = []
    unmapped = set()
    for r in records:
        rid = r.get("record_id")
        if rid in excluded:
            continue
        ann = annotations.get(rid) or {}
        if not isinstance(ann, dict):
            ann = {}
        raw_topics = list(r.get("topics_raw") or [])
        topics = []
        for t in raw_topics:
            k = norm_key(t)
            if k in ignore or not k:
                continue
            if k in variant_to_canon:
                topics.append(variant_to_canon[k])
            else:
                unmapped.add(str(t).strip())
                topics.append(str(t).strip())
        for t in (ann.get("topics") or []):
            k = norm_key(t)
            if not k or k in ignore:
                continue
            if k in variant_to_canon:
                topics.append(variant_to_canon[k])
            else:
                unmapped.add(str(t).strip())
                topics.append(str(t).strip())
        # de-dup preserve order
        seen = set()
        topics = [t for t in topics if not (t in seen or seen.add(t))]
        yrs = dict(r.get("years") or {})
        y = yrs.get(primary) if primary in yrs else None
        if y is None and primary == "year":
            y = r.get("year")
        if y is None:
            y = r.get("year")
        rec = {
            "record_id": rid,
            "title": r.get("title") or "",
            "year": y,
            "years": yrs,
            "type": ann.get("type") or r.get("type") or "unspecified",
            "venue": r.get("venue"),
            "citations": r.get("citations"),
            "topics": topics,
            "raw_topics": raw_topics,
            "object": ann.get("object") if ann.get("object") is not None else r.get("object"),
            "scale": ann.get("scale") if ann.get("scale") is not None else r.get("scale"),
            "open_question": ann.get("open_question"),
            "limitation_text": ann.get("limitation_text"),
            "limitations_raw": r.get("limitations_raw") or [],
            "source_ref": r.get("source_ref"),
            "doi": r.get("doi"),
            "source_file": r.get("source_file"),
            "annotation_evidence": {k: v for k, v in (ann.get("evidence") or {}).items()}
            if isinstance(ann.get("evidence"), dict) else {},
        }
        view_records.append(rec)
    return {
        "records": view_records,
        "excluded": excluded,
        "variant_to_canon": variant_to_canon,
        "canon_variants": canon_variants,
        "unmapped_terms": sorted(unmapped),
        "primary": primary,
        "alt_fields": alt_fields,
        "ignore_terms": sorted(ignore),
        "annotations": annotations,
        "periods": [p for p in (analysis.get("periods") or []) if isinstance(p, dict)],
    }


def _counts_by_year(records, year_getter):
    counts = {}
    for r in records:
        y = year_getter(r)
        if y:
            counts[str(y)] = counts.get(str(y), 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: int(kv[0])))


def classify_topic(recs, periods, first, last):
    total = len(recs)
    if total < 3:
        return "sparse", f"total={total}<3"
    if len(periods) >= 2 and periods[0].get("start") is not None and periods[-1].get("end") is not None:
        per = []
        for p in periods:
            try:
                s, e = int(p.get("start")), int(p.get("end"))
            except Exception:
                per.append(0)
                continue
            per.append(sum(1 for r in recs if r.get("year") and s <= r["year"] <= e))
        if per[0] == 0 and per[-1] > 0:
            return "emerging", f"first period 0 -> last period {per[-1]}"
        if per[-1] == 0 and per[0] > 0:
            return "declining", f"first period {per[0]} -> last period 0"
        if per[-1] > per[0]:
            return "growing", f"first period {per[0]} -> last period {per[-1]}"
        if per[-1] < 0.6 * per[0] and total >= 5:
            return "declining", f"first period {per[0]} -> last period {per[-1]}"
        return "stable", f"first period {per[0]} -> last period {per[-1]}"
    # single period: split by year midpoint
    mid = (first + last) / 2.0
    a = sum(1 for r in recs if r.get("year") and r["year"] <= mid)
    b = total - a
    if a == 0 and b > 0:
        return "emerging", f"halves {a}->{b}"
    if b == 0 and a > 0:
        return "declining", f"halves {a}->{b}"
    if b > a:
        return "growing", f"halves {a}->{b}"
    if b < 0.6 * a and total >= 5:
        return "declining", f"halves {a}->{b}"
    return "stable", f"halves {a}->{b}"


def build_stats(corpus, analysis, view=None):
    analysis = analysis or {}
    view = view or build_view(corpus, analysis)
    recs = view["records"]
    periods = view["periods"]
    primary = view["primary"]

    dated = [r for r in recs if r.get("year")]
    years = sorted({r["year"] for r in dated})
    ycounts = _counts_by_year(dated, lambda r: r.get("year"))
    first = years[0] if years else None
    last = years[-1] if years else None

    by_type = {}
    for r in dated:
        t = r["type"]
        by_type.setdefault(t, {})
        by_type[t][str(r["year"])] = by_type[t].get(str(r["year"]), 0) + 1
    by_type = {t: dict(sorted(v.items(), key=lambda kv: int(kv[0]))) for t, v in sorted(by_type.items())}

    # growth summary
    n_dated = len(dated)
    growth = {"n_dated": n_dated, "span": [first, last] if years else None, "years_observed": len(years),
              "mean_per_year": round(n_dated / len(years), 2) if years else None,
              "counts": ycounts}
    if years and len(years) >= 2:
        first_c, last_c = ycounts[str(first)], ycounts[str(last)]
        growth["first_year_count"] = first_c
        growth["last_year_count"] = last_c
        growth["delta_first_to_last"] = last_c - first_c
        if first_c > 0 and last_c > 0:
            growth["cagr"] = round((last_c / first_c) ** (1.0 / (last - first)) - 1.0, 4)
        # descriptive changepoint candidates: split at k (both sides >=2 years, >=4 dated records)
        cands = []
        if n_dated >= 6:
            for k in range(first + 1, last):
                pre_years = [y for y in range(first, k + 1)]
                post_years = [y for y in range(k + 1, last + 1)]
                if len(pre_years) < 2 or len(post_years) < 2:
                    continue
                mpre = sum(ycounts.get(str(y), 0) for y in pre_years) / len(pre_years)
                mpost = sum(ycounts.get(str(y), 0) for y in post_years) / len(post_years)
                cands.append({"split_after": k, "pre_mean": round(mpre, 2), "post_mean": round(mpost, 2),
                              "diff": round(mpost - mpre, 2)})
            cands.sort(key=lambda c: (-abs(c["diff"]), c["split_after"]))
            growth["changepoint_candidates"] = cands[:3]
            growth["changepoint_note"] = ("descriptive split-year candidates on tiny counts; never evidence of a "
                                          "causal or statistically significant turning point without a test")
        growth["change_notes"] = []
        if n_dated < 12:
            growth["change_notes"].append(f"only {n_dated} dated records: yearly counts are discrete; report descriptive deltas only")

    # periods
    period_stats = []
    for p in periods:
        pid = p.get("id") or f"P{len(period_stats)+1}"
        try:
            s, e = int(p.get("start")), int(p.get("end"))
        except Exception:
            s = e = None
        pre = [r for r in dated if s is not None and e is not None and s <= r["year"] <= e]
        topics_here = {}
        for r in pre:
            for t in r["topics"]:
                topics_here[t] = topics_here.get(t, 0) + 1
        period_stats.append({
            "id": pid, "label": p.get("label") or pid, "start": s, "end": e,
            "count": len(pre), "record_ids": [r["record_id"] for r in pre],
            "by_type": {t: sum(1 for r in pre if r["type"] == t) for t in sorted({r["type"] for r in pre})},
            "topic_counts": dict(sorted(topics_here.items(), key=lambda kv: (-kv[1], kv[0]))),
            "rationale": p.get("rationale") or "",
        })
    for i in range(1, len(period_stats)):
        prev, cur = period_stats[i - 1], period_stats[i]
        cur["delta_vs_prev"] = cur["count"] - prev["count"]
        cur["ratio_vs_prev"] = round(cur["count"] / prev["count"], 2) if prev["count"] else None

    # topics
    topics = {}
    canon_terms = sorted({t for r in recs for t in r["topics"]} |
                         set(view["canon_variants"].keys()))
    for t in canon_terms:
        trecs = [r for r in dated if t in r["topics"]]
        if not trecs:
            # still record if declared in term_map but no record uses it
            topics[t] = {"total": 0, "records": [], "variants": view["canon_variants"].get(t, [t]),
                         "first_year": None, "last_year": None, "counts_by_year": {},
                         "counts_per_period": {p["id"]: 0 for p in period_stats},
                         "status": "absent", "status_reason": "declared in term_map but no record uses it"}
            continue
        tyears = sorted({r["year"] for r in trecs})
        cby = _counts_by_year(trecs, lambda r: r.get("year"))
        per = {}
        for ps in period_stats:
            per[ps["id"]] = sum(1 for r in trecs if ps["start"] is not None and ps["start"] <= r["year"] <= ps["end"])
        status, reason = classify_topic(trecs, period_stats, tyears[0], tyears[-1])
        topics[t] = {
            "total": len(trecs), "records": [r["record_id"] for r in trecs],
            "variants": view["canon_variants"].get(t, [t]),
            "first_year": tyears[0], "last_year": tyears[-1],
            "counts_by_year": cby, "counts_per_period": per,
            "status": status, "status_reason": reason,
            "first_appearance_period": next((ps["id"] for ps in period_stats if per[ps["id"]] > 0), None),
        }
    topics = dict(sorted(topics.items(), key=lambda kv: (-kv[1]["total"], kv[0])))

    # co-occurrence and merge candidates
    cooc = {}
    for r in recs:
        ts = sorted(set(r["topics"]))
        for i in range(len(ts)):
            for j in range(i + 1, len(ts)):
                key = (ts[i], ts[j])
                cooc.setdefault(key, []).append(r["record_id"])
    cooccurrence = [{"a": a, "b": b, "count": len(ids), "records": ids} for (a, b), ids in cooc.items()]
    cooccurrence.sort(key=lambda x: (-x["count"], x["a"], x["b"]))
    merge_candidates = []
    for c in cooccurrence:
        ta = topics.get(c["a"], {}).get("total", 0)
        tb = topics.get(c["b"], {}).get("total", 0)
        union = ta + tb - c["count"]
        if c["count"] >= 2 and union > 0:
            jac = round(c["count"] / union, 2)
            if jac >= 0.5:
                merge_candidates.append({"a": c["a"], "b": c["b"], "cooccurrence": c["count"],
                                         "jaccard": jac, "records": c["records"],
                                         "note": "candidate only: merge terms only with semantic evidence"})

    # representative candidates per stage
    rep_stages = []
    stages = periods if periods else ([{"id": "ALL", "label": "全部年份", "start": first, "end": last}] if years else [])
    topic_first = {t: v.get("first_year") for t, v in topics.items() if v.get("first_year")}

    def first_topics(r):
        return [t for t in r["topics"] if topic_first.get(t) == r["year"]]

    for st in stages:
        try:
            s, e = int(st.get("start")), int(st.get("end"))
        except Exception:
            s, e = first, last
        srecs = [r for r in dated if s is not None and s <= r["year"] <= e]
        ranked = sorted(srecs, key=lambda r: (-(r["citations"] if r["citations"] is not None else -1),
                                              r["year"] if r["year"] else 0, r["record_id"]))
        cands = []
        for rank, r in enumerate(ranked, 1):
            cands.append({
                "record_id": r["record_id"], "title": r["title"], "year": r["year"], "type": r["type"],
                "venue": r["venue"], "citations": r["citations"], "citation_rank_in_stage": rank,
                "is_top_cited": rank == 1,
                "first_year_topics": first_topics(r), "topics": r["topics"],
                "annotation_evidence": r.get("annotation_evidence"),
            })
        rep_stages.append({
            "stage_id": st.get("id") or f"P{len(rep_stages)+1}",
            "label": st.get("label") or st.get("id") or "",
            "start": s, "end": e, "n_records": len(srecs),
            "candidates": cands,
            "citations_available": any(c["citations"] is not None for c in cands),
        })

    # gap matrix from object/scale annotations
    objs = sorted({str(r["object"]) for r in recs if r.get("object")})
    scales = sorted({str(r["scale"]) for r in recs if r.get("scale")})
    topic_names = [t for t, v in topics.items() if v.get("total", 0) > 0]
    gap_matrix = {"dimensions": [], "cells": [], "empty_cells": []}
    if objs or scales:
        for r in recs:
            if r.get("object"):
                gap_matrix["dimensions"] = sorted(set(gap_matrix["dimensions"] + ["object"]))
            if r.get("scale"):
                gap_matrix["dimensions"] = sorted(set(gap_matrix["dimensions"] + ["scale"]))
        for t in topic_names:
            for o in (objs or [""]):
                if o == "":
                    continue
                ids = [r["record_id"] for r in recs if t in r["topics"] and str(r.get("object")) == o]
                cell = {"topic": t, "object": o, "count": len(ids), "records": ids}
                gap_matrix["cells"].append(cell)
                if not ids:
                    gap_matrix["empty_cells"].append(cell)
        for t in topic_names:
            for sc in scales:
                ids = [r["record_id"] for r in recs if t in r["topics"] and str(r.get("scale")) == sc]
                cell = {"topic": t, "scale": sc, "count": len(ids), "records": ids}
                gap_matrix["cells"].append(cell)
                if not ids:
                    gap_matrix["empty_cells"].append(cell)
        gap_matrix["note"] = ("empty cells mean 'no record in the supplied corpus carries both labels'; "
                              "they are NOT evidence of global absence without scope + exclusion evidence")
    else:
        gap_matrix["note"] = "no object/scale labels found on records or annotations; matrix omitted"

    open_questions = []
    for r in recs:
        if r.get("open_question"):
            oq = r["open_question"]
            if isinstance(oq, dict):
                open_questions.append({"record_id": r["record_id"],
                                       "text": oq.get("text") or oq.get("question") or "",
                                       "evidence_ref": oq.get("evidence_ref") or oq.get("ref")})
            else:
                open_questions.append({"record_id": r["record_id"], "text": str(oq), "evidence_ref": None})

    # year-field discrepancies
    discrepancies = []
    alt_fields = list(view["alt_fields"])
    for r in dated:
        for yf in (r.get("years") or {}):
            if yf != primary and yf not in alt_fields:
                alt_fields.append(yf)
    alt_fields = [a for a in alt_fields if a != primary]
    for af in alt_fields:
        counts_alt = _counts_by_year([r for r in recs if (r.get("years") or {}).get(af)],
                                     lambda r, af=af: r["years"].get(af))
        moved = []
        for r in dated:
            ay = (r.get("years") or {}).get(af)
            if ay and r.get("year") and ay != r["year"]:
                moved.append({"record_id": r["record_id"], "primary": r["year"], "alt": ay})
        diff = {}
        for y in sorted(set(list(ycounts.keys()) + list(counts_alt.keys())), key=int):
            if ycounts.get(y, 0) != counts_alt.get(y, 0):
                diff[y] = {"primary": ycounts.get(y, 0), "alt": counts_alt.get(y, 0)}
        discrepancies.append({"field": af, "counts_by_year": counts_alt, "moved_records": moved,
                              "years_with_different_counts": diff})

    # coverage / missingness
    missing_years = []
    if years:
        missing_years = [y for y in range(first, last + 1) if str(y) not in ycounts]
    coverage = {
        "n_records_total": len(corpus.get("records") or []),
        "n_records_excluded": len(view["excluded"]),
        "n_records_included": len(recs),
        "n_dated": n_dated,
        "records_without_year": [r["record_id"] for r in recs if not r.get("year")],
        "years_span": [first, last] if years else None,
        "years_observed": len(years),
        "missing_years_in_span": missing_years,
        "records_without_topics": [r["record_id"] for r in recs if not r["topics"]],
        "records_without_citations": [r["record_id"] for r in recs if r["citations"] is None],
        "type_counts": {t: sum(1 for r in recs if r["type"] == t) for t in sorted({r["type"] for r in recs})},
        "topic_count": len([t for t, v in topics.items() if v.get("total", 0) > 0]),
    }
    notes = []
    if len(dated) < 20:
        notes.append(f"N={len(dated)} dated records: yearly counts are small integers; no significance test is run")
    if len(years) < 3:
        notes.append("fewer than 3 distinct years: trend statements limited to description of the supplied records")
    if missing_years:
        notes.append(f"years with zero records inside the span: {missing_years}")
    for d in discrepancies:
        if d["moved_records"] or d["years_with_different_counts"]:
            notes.append(f"year basis '{d['field']}' moves {len(d['moved_records'])} records vs '{primary}'")
    if view["unmapped_terms"]:
        notes.append(f"{len(view['unmapped_terms'])} raw topic labels are not in term_map; review synonyms")
    if coverage["records_without_citations"]:
        notes.append(f"{len(coverage['records_without_citations'])} records lack a citation count; citation rank is partial")

    stats = {
        "case_id": corpus.get("case_id"),
        "primary_year_field": primary,
        "alt_year_fields": alt_fields,
        "year_counts": ycounts,
        "by_type": by_type,
        "growth": growth,
        "periods": period_stats,
        "topics": topics,
        "cooccurrence": cooccurrence,
        "merge_candidates": merge_candidates,
        "topic_first_years": topic_first,
        "unmapped_terms": view["unmapped_terms"],
        "term_map": view["canon_variants"],
        "ignore_terms": view["ignore_terms"],
        "status_rule": STATUS_RULE,
        "representative_stages": rep_stages,
        "gap_matrix": gap_matrix,
        "open_questions": open_questions,
        "year_field_discrepancies": discrepancies,
        "coverage": coverage,
        "excluded_records": view["excluded"],
        "notes": notes,
        "record_index": {r["record_id"]: r for r in recs},
    }
    return stats


def compute_claim(stats, claim):
    kind = claim.get("kind")
    params = claim.get("params") or {}
    try:
        if kind == "year_count":
            return stats["year_counts"].get(str(params.get("year")), 0)
        if kind == "total_records":
            return stats["coverage"]["n_records_included"]
        if kind == "topic_count":
            return stats["topics"].get(params.get("topic"), {}).get("total")
        if kind == "topic_first_year":
            return stats["topics"].get(params.get("topic"), {}).get("first_year")
        if kind == "topic_last_year":
            return stats["topics"].get(params.get("topic"), {}).get("last_year")
        if kind == "topic_period_count":
            return stats["topics"].get(params.get("topic"), {}).get("counts_per_period", {}).get(params.get("period_id"))
        if kind == "growth_delta":
            c = stats["year_counts"]
            return c.get(str(params.get("end_year")), 0) - c.get(str(params.get("start_year")), 0)
        if kind == "type_count":
            return sum(1 for r in stats["record_index"].values() if r["type"] == params.get("type"))
        if kind == "coverage_years":
            return stats["coverage"]["years_observed"]
        if kind == "period_count":
            pr = next((p for p in stats["periods"] if p["id"] == params.get("period_id")), None)
            return pr["count"] if pr else None
        if kind == "stage_count":
            return len(stats["periods"])
        if kind == "citation_median":
            vals = [r["citations"] for r in stats["record_index"].values() if r["citations"] is not None]
            return statistics.median(vals) if vals else None
        if kind == "topic_share":
            t = stats["topics"].get(params.get("topic"), {})
            n = stats["coverage"]["n_records_included"]
            if not n:
                return None
            return round(100.0 * t.get("total", 0) / n, 1)
    except Exception:
        return None
    return None


def check_claims(stats, analysis):
    checks = []
    for claim in (analysis or {}).get("claims") or []:
        cid = claim.get("claim_id") or claim.get("id") or ""
        computed = compute_claim(stats, claim)
        declared = claim.get("value")
        ok = (computed == declared) or (
            isinstance(computed, float) and isinstance(declared, (int, float)) and abs(computed - declared) < 0.051)
        checks.append({"claim_id": cid, "kind": claim.get("kind"),
                       "params": claim.get("params"), "declared": declared, "computed": computed,
                       "match": bool(ok),
                       "formula": f"compute_claim({claim.get('kind')}) on stats.json"})
    return checks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    work = Path(a.work)
    corpus, analysis, manifest, blocks = load_inputs(work)
    if not corpus.get("records"):
        print("WARN: corpus.json missing or has no records; run extract_corpus.py first")
        write_json(work / "stats.json", {"case_id": corpus.get("case_id"), "records": []})
        return
    view = build_view(corpus, analysis or {})
    stats = build_stats(corpus, analysis or {}, view)
    checks = check_claims(stats, analysis or {}) if analysis else []
    stats["claims_check"] = checks
    write_json(work / "stats.json", stats)

    print(f"RECORDS: included={stats['coverage']['n_records_included']} dated={stats['coverage']['n_dated']} "
          f"span={stats['coverage']['years_span']} missing_year={len(stats['coverage']['records_without_year'])}")
    print(f"YEAR_COUNTS: {json.dumps(stats['year_counts'], ensure_ascii=False)}")
    print(f"PERIODS: {[(p['id'], p['start'], p['end'], p['count']) for p in stats['periods']]}")
    print(f"TOPICS: {[(t, v['total'], v['status'], v['first_year'], v['last_year']) for t, v in stats['topics'].items()][:15]}")
    if stats["merge_candidates"]:
        print(f"MERGE_CANDIDATES: {[(m['a'], m['b'], m['jaccard']) for m in stats['merge_candidates']][:10]}")
    for d in stats["year_field_discrepancies"]:
        print(f"ALT_YEAR_FIELD: {d['field']} moves={len(d['moved_records'])} diff_years={d['years_with_different_counts']}")
    print(f"NOTES: {len(stats['notes'])}; claims checked={len(checks)}; mismatches={[c['claim_id'] for c in checks if not c['match']]}")
    if analysis is None:
        print("ANALYSIS: missing -> write analysis.json then rerun")


if __name__ == "__main__":
    main()
