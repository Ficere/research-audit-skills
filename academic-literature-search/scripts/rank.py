#!/usr/bin/env python3
"""Step 4: deduplicate candidates, score relevance against the concept plan, screen & rank.

Reads `records.jsonl` + `case_brief.json` (+ optional `ranking_config.json`) and writes:
  ranked.json              every unique candidate with a transparent relevance breakdown
  candidates.json          included candidates sorted by score (with rationale + provenance)
  screening_decisions.json every unique candidate: include / maybe / exclude + reason
  dedupe_report.json       duplicate clusters, removed count, borderline pairs, sources merged

Scoring (0-100; weights in ranking_config.json):
  0.58 * concept_cov     mean over concepts of best match (title phrase 1.0, title tokens 0.8,
                         abstract phrase 0.6, abstract tokens 0.4)
  0.18 * title_cov       fraction of concepts hit in the title
  0.06 * type_bonus      article/review 1.0, proceedings/book_chapter 0.8, preprint 0.6, unknown 0.5
  0.06 * metadata        title/authors/year/venue/identifier completeness
  0.06 * recency         in requested year window 1.0, outside 0.2, unknown 0.5 (neutral if no window)
  0.06 * corroboration   (distinct queries - 1)/2 capped at 1
Decision: include if score>=include_threshold and concept_cov>=0.5; maybe if score>=maybe_threshold
or concept_cov>=0.34; else exclude.  Thresholds/weights can be overridden in work/ranking_config.json.

Usage:
  python3 rank.py --brief /app/work/case_brief.json --work /app/work
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

DEFAULT_CONFIG = {
    "weights": {"concept": 0.58, "title": 0.18, "type": 0.06, "meta": 0.06, "recency": 0.06, "corr": 0.06},
    "include_threshold": 55.0, "maybe_threshold": 35.0, "include_min_concept_cov": 0.5,
    "maybe_min_concept_cov": 0.34,
    "dedupe": {"auto_title": 0.92, "auto_title_strong": 0.96, "review_title": 0.82},
}
TYPE_BONUS = {"article": 1.0, "review": 1.0, "proceedings": 0.8, "book_chapter": 0.8, "book": 0.8,
              "preprint": 0.6, "unknown": 0.5, "other": 0.4, "erratum": 0.3, "retraction": 0.3}
ID_FIELDS = ["doi", "pmid", "pmcid", "arxiv_id", "openalex_id", "s2_id"]


def norm_text(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s or "").lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def title_sim(a: str, b: str) -> float:
    na, nb = norm_text(a), norm_text(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    seq = difflib.SequenceMatcher(None, na, nb).ratio()
    ta, tb = set(na.split()), set(nb.split())
    if not ta or not tb:
        return round(seq, 4)
    jac = len(ta & tb) / len(ta | tb)
    cont = len(ta & tb) / min(len(ta), len(tb))
    return round(0.55 * seq + 0.25 * jac + 0.20 * cont, 4)


def surnames(rec):
    out = []
    for a in rec.get("authors") or []:
        fam = a.get("family") or (a.get("name") or "").split()[-1:] or ""
        if isinstance(fam, list):
            fam = fam[0] if fam else ""
        k = norm_text(fam)
        if k and k not in out:
            out.append(k)
    return out


def year_of(rec):
    y = rec.get("year")
    if isinstance(y, int):
        return y
    try:
        return int(str(y)[:4])
    except (TypeError, ValueError):
        return None


class UF:
    def __init__(self, n):
        self.p = list(range(n))

    def find(self, x):
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return False
        self.p[rb] = ra
        return True


def cluster_records(records, cfg):
    n = len(records)
    uf = UF(n)
    edges = []
    # identifiers
    for field in ID_FIELDS:
        groups = defaultdict(list)
        for i, r in enumerate(records):
            v = (r.get(field) or "").strip().lower()
            if v:
                groups[v].append(i)
        for v, ids in groups.items():
            for other in ids[1:]:
                if uf.union(ids[0], other):
                    edges.append({"kind": "identifier", "field": field, "value": v, "a": ids[0], "b": other})
    # candidate pairs by shared title tokens + (first author, year)
    inv = defaultdict(list)
    for i, r in enumerate(records):
        for t in {t for t in norm_text(r.get("title", "")).split() if len(t) >= 4}:
            inv[t].append(i)
    blocks = defaultdict(list)
    for i, r in enumerate(records):
        sur, y = surnames(r), year_of(r)
        if sur and y:
            blocks[(sur[0], y)].append(i)
    pairs = set()
    for ids in list(inv.values()) + list(blocks.values()):
        if 2 <= len(ids) <= 80:
            for x in range(len(ids)):
                for y in range(x + 1, len(ids)):
                    pairs.add((ids[x], ids[y]))
    review = []
    for a, b in sorted(pairs):
        if uf.find(a) == uf.find(b):
            continue
        ra, rb = records[a], records[b]
        sim = title_sim(ra.get("title", ""), rb.get("title", ""))
        if sim < cfg["dedupe"]["review_title"]:
            continue
        sa, sb = surnames(ra), surnames(rb)
        aov = len(set(sa) & set(sb))
        both = bool(sa) and bool(sb)
        ya, yb = year_of(ra), year_of(rb)
        yd = abs(ya - yb) if ya is not None and yb is not None else None
        auto = False
        reason = ""
        if sim >= cfg["dedupe"]["auto_title_strong"] and (yd is None or yd <= 1):
            auto, reason = True, f"title_sim={sim}>={cfg['dedupe']['auto_title_strong']}"
        elif sim >= cfg["dedupe"]["auto_title"] and (aov >= 1 or not both) and (yd is None or yd <= 1):
            auto, reason = True, f"title_sim={sim}, author_overlap={aov}, year_diff={yd}"
        elif sim >= 0.90 and aov >= 2 and yd == 0:
            auto, reason = True, f"title_sim={sim}, author_overlap={aov}"
        if auto:
            if uf.union(a, b):
                edges.append({"kind": "fuzzy", "field": "title", "value": f"{sim:.3f}", "a": a, "b": b, "detail": reason})
        elif yd is None or yd <= 1:
            review.append({"record_a": ra.get("rid"), "record_b": rb.get("rid"),
                           "title_a": ra.get("title"), "title_b": rb.get("title"), "title_sim": sim,
                           "author_overlap": aov, "year_a": ya, "year_b": yb,
                           "suggested_action": "human review: merge if same work else keep separate"})
    groups = defaultdict(list)
    for i in range(n):
        groups[uf.find(i)].append(i)
    clusters = sorted(groups.values(), key=lambda g: min(g))
    idx = {r.get("rid"): i for i, r in enumerate(records)}
    root = {}
    for gi, g in enumerate(clusters):
        for i in g:
            root[i] = gi
    review = [p for p in review if p["record_a"] in idx and p["record_b"] in idx and root[idx[p["record_a"]]] != root[idx[p["record_b"]]]]
    return clusters, edges, review


def completeness(rec):
    fields = ["title", "authors", "year", "venue", "abstract", "keywords", "cited_by"]
    c = sum(1 for f in fields if rec.get(f) not in (None, "", [], {}))
    c += 1 if any(rec.get(f) for f in ID_FIELDS) else 0
    c += 1 if rec.get("url") else 0
    return c


def merge_cluster(members, edges):
    members = sorted(members, key=lambda r: (-completeness(r), r.get("db") or "", r.get("rid") or ""))
    best = dict(members[0])
    # union identifiers
    for f in ID_FIELDS:
        vals = [m.get(f) for m in members if m.get(f)]
        if vals:
            best[f] = vals[0]
            if len(set(vals)) > 1:
                best[f + "_all"] = sorted(set(vals))
    titles = []
    for m in members:
        nt = norm_text(m.get("title", ""))
        if nt and nt not in [x[0] for x in titles]:
            titles.append((nt, m.get("title"), m.get("db")))
    best["title_variants"] = [{"title": t, "db": d} for _, t, d in titles]
    queries = []
    for m in members:
        q = (m.get("provenance") or {}).get("query") or ""
        if q and q not in queries:
            queries.append(q)
    best["queries"] = queries
    best["n_queries"] = len(queries)
    best["db_sources"] = sorted(set(m.get("db") or "unknown" for m in members))
    best["member_rids"] = [m.get("rid") for m in members]
    best["provenance_all"] = [m.get("provenance") for m in members]
    best["dedupe_edges"] = [{"kind": e["kind"], "field": e["field"], "value": e["value"]} for e in edges]
    return best


def concept_hits(rec, concepts):
    title = norm_text(rec.get("title", ""))
    body = norm_text((rec.get("abstract") or "") + " " + (rec.get("keywords") or ""))
    out = []
    for c in concepts:
        best_t, best_b, hits, where = 0.0, 0.0, [], ""
        for term in c.get("terms") or []:
            nt = norm_text(term)
            if not nt:
                continue
            toks = nt.split()
            if nt in title:
                s = 1.0
                w = "title_phrase"
            elif toks and all(t in title.split() for t in toks):
                s = 0.8
                w = "title_tokens"
            elif nt in body:
                s = 0.6
                w = "abstract_phrase"
            elif toks and all(t in body.split() for t in toks):
                s = 0.4
                w = "abstract_tokens"
            else:
                continue
            hits.append(term)
            if s >= 0.8 and s > best_t:
                best_t = s
            if s > best_b:
                best_b = s
            if s >= 0.5 and not where:
                where = w
        score = max(best_t, best_b)
        out.append({"concept": c.get("label"), "score": round(score, 3),
                    "title_hit": best_t >= 0.8, "where": where, "terms": hits[:6]})
    return out


def score_record(rec, concepts, constraints, cfg):
    hits = concept_hits(rec, concepts)
    n = max(1, len(concepts))
    concept_cov = sum(h["score"] for h in hits) / n
    title_cov = sum(1 for h in hits if h["title_hit"]) / n
    type_bonus = TYPE_BONUS.get(rec.get("type") or "unknown", 0.5)
    meta_fields = ["title", "authors", "year", "venue"]
    meta = sum(1 for f in meta_fields if rec.get(f) not in (None, "", [], {}))
    meta += 1 if any(rec.get(f) for f in ID_FIELDS) else 0
    meta += 1 if rec.get("url") else 0
    metadata = meta / 6.0
    y = year_of(rec)
    yf, yt = constraints.get("year_from"), constraints.get("year_to")
    if yf or yt:
        if y is None:
            recency = 0.5
        else:
            ok = (not yf or y >= int(yf)) and (not yt or y <= int(yt))
            recency = 1.0 if ok else 0.2
    else:
        recency = 0.5
    corr = min(1.0, max(0, (rec.get("n_queries") or 1) - 1) / 2.0)
    w = cfg["weights"]
    score = 100.0 * (w["concept"] * concept_cov + w["title"] * title_cov + w["type"] * type_bonus +
                     w["meta"] * metadata + w["recency"] * recency + w["corr"] * corr)
    score = round(score, 2)
    if score >= cfg["include_threshold"] and concept_cov >= cfg["include_min_concept_cov"]:
        decision = "include"
    elif score >= cfg["maybe_threshold"] or concept_cov >= cfg["maybe_min_concept_cov"]:
        decision = "maybe"
    else:
        decision = "exclude"
    matched = [h for h in hits if h["score"] > 0]
    missing = [h["concept"] for h in hits if h["score"] == 0]
    where = ", ".join(f"{h['concept']} ({h['where'] or 'body'})" for h in matched)
    reason = (f"matches {len(matched)}/{n} concepts" + (f": {where}" if where else "") +
              (f"; missing: {', '.join(missing)}" if missing else "") +
              f"; score={score} [concept={concept_cov:.2f}, title={title_cov:.2f}, type={type_bonus}, meta={metadata:.2f}, recency={recency}, corroboration={corr:.2f}]")
    return {"score": score, "decision": decision, "concept_cov": round(concept_cov, 3),
            "title_cov": round(title_cov, 3), "type_bonus": type_bonus, "metadata": round(metadata, 3),
            "recency": recency, "corroboration": round(corr, 3),
            "matched_concepts": matched, "missing_concepts": missing, "reason": reason}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--brief", default="/app/work/case_brief.json")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--config", default=None)
    ap.add_argument("--records", default=None)
    args = ap.parse_args()
    work = Path(args.work)
    brief = json.loads(Path(args.brief).read_text(encoding="utf-8"))
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    cfg_path = Path(args.config) if args.config else work / "ranking_config.json"
    if cfg_path.exists():
        try:
            user = json.loads(cfg_path.read_text(encoding="utf-8"))
            for k, v in user.items():
                if k == "weights" and isinstance(v, dict):
                    cfg["weights"].update(v)
                elif k == "dedupe" and isinstance(v, dict):
                    cfg["dedupe"].update(v)
                else:
                    cfg[k] = v
        except Exception as exc:  # noqa: BLE001
            print(f"WARN bad ranking_config.json: {exc}", file=sys.stderr)
    records = []
    rp = Path(args.records) if args.records else work / "records.jsonl"
    with rp.open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                records.append(json.loads(line))
    if not records:
        print("NO RECORDS: search_collect.py found no candidates. Populate /input stored results or work/results/ first.")
        return 1
    expansion_path = work / "query_expansion.json"
    expanded = []
    if expansion_path.exists():
        try:
            expanded = json.loads(expansion_path.read_text(encoding="utf-8")).get("concepts") or []
        except Exception:  # noqa: BLE001
            expanded = []
    concepts = expanded or brief.get("concepts") or []
    constraints = brief.get("constraints") or {}
    clusters, edges, review = cluster_records(records, cfg)
    cluster_of = {}
    for gi, g in enumerate(clusters):
        for i in g:
            cluster_of[i] = gi
    edges_by = defaultdict(list)
    for e in edges:
        gi = cluster_of.get(e["a"])
        if gi is not None and gi == cluster_of.get(e["b"]):
            edges_by[gi].append(e)
    merged = []
    for gi, g in enumerate(clusters):
        members = [records[i] for i in g]
        m = merge_cluster(members, edges_by.get(gi, []))
        m["relevance"] = score_record(m, concepts, constraints, cfg)
        merged.append(m)
    merged.sort(key=lambda m: (-m["relevance"]["score"], -(m.get("n_queries") or 1),
                               -(year_of(m) or 0), norm_text(m.get("title", "")), m.get("rid", "")))
    for i, m in enumerate(merged, 1):
        m["rank"] = i
    included = [m for m in merged if m["relevance"]["decision"] == "include"]
    maybe = [m for m in merged if m["relevance"]["decision"] == "maybe"]
    excluded = [m for m in merged if m["relevance"]["decision"] == "exclude"]
    max_results = constraints.get("max_results")
    candidates = included[:int(max_results)] if max_results else included
    for i, m in enumerate(candidates, 1):
        m["candidate_rank"] = i

    (work / "ranked.json").write_text(json.dumps({
        "case_id": brief.get("case_id"), "research_question": brief.get("research_question"),
        "config": cfg, "concepts": concepts,
        "counts": {"input_records": len(records), "unique": len(merged), "include": len(included),
                   "maybe": len(maybe), "exclude": len(excluded), "candidates_returned": len(candidates),
                   "max_results": max_results},
        "records": merged}, ensure_ascii=False, indent=2), encoding="utf-8")
    (work / "candidates.json").write_text(json.dumps({
        "case_id": brief.get("case_id"), "research_question": brief.get("research_question"),
        "n_candidates": len(candidates), "n_included_total": len(included),
        "candidates": candidates,
        "maybe": maybe,
        "note": "Candidates are unique works sorted by transparent relevance; 'maybe' are below the include threshold and listed separately."},
        ensure_ascii=False, indent=2), encoding="utf-8")
    (work / "screening_decisions.json").write_text(json.dumps({
        "case_id": brief.get("case_id"),
        "counts": {"include": len(included), "maybe": len(maybe), "exclude": len(excluded)},
        "decisions": [{"rank": m["rank"], "rid": m.get("rid"), "title": m.get("title"), "year": year_of(m),
                       "doi": m.get("doi"), "decision": m["relevance"]["decision"], "score": m["relevance"]["score"],
                       "concept_cov": m["relevance"]["concept_cov"], "reason": m["relevance"]["reason"]}
                      for m in merged]}, ensure_ascii=False, indent=2), encoding="utf-8")
    sizes = defaultdict(int)
    for g in clusters:
        sizes[len(g)] += 1
    (work / "dedupe_report.json").write_text(json.dumps({
        "case_id": brief.get("case_id"), "input_records": len(records), "unique_works": len(merged),
        "duplicates_removed": len(records) - len(merged),
        "duplicate_rate": round((len(records) - len(merged)) / max(1, len(records)), 3),
        "clusters_by_size": {str(k): v for k, v in sorted(sizes.items())},
        "multi_query_clusters": sum(1 for m in merged if (m.get("n_queries") or 1) > 1),
        "merges_by_identifier": sum(1 for m in merged if any(e["kind"] == "identifier" for e in m.get("dedupe_edges", []))),
        "merges_by_fuzzy": sum(1 for m in merged if any(e["kind"] == "fuzzy" for e in m.get("dedupe_edges", []))),
        "review_pairs": review, "thresholds": cfg["dedupe"],
        "rules": {"identifiers": ID_FIELDS,
                  "fuzzy": "title_sim>=0.92 + (author overlap>=1 or authors missing) + |year diff|<=1; title_sim>=0.96; title_sim>=0.90 + author overlap>=2 + same year",
                  "review": "title_sim 0.82-0.92 -> listed in review_pairs, not merged",
                  "representative": "most complete metadata record; identifiers unioned; all member provenance kept"}},
        ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"RANK input={len(records)} unique={len(merged)} include={len(included)} maybe={len(maybe)} exclude={len(excluded)} "
          f"returned={len(candidates)} review_pairs={len(review)}")
    print("TOP:")
    for m in candidates[:8]:
        print(f"  {m.get('candidate_rank')}. [{m['relevance']['score']}] {str(m.get('title'))[:100]} ({year_of(m)}) "
              f"- {m['relevance']['reason'][:120]}")
    print(f"WROTE {work}/ranked.json, candidates.json, screening_decisions.json, dedupe_report.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
