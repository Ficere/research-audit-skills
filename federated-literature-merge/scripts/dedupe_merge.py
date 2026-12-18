#!/usr/bin/env python3
"""Step 3: cluster duplicate papers across databases, merge fields, report coverage and gaps.

Reads `records.jsonl` + `parse_report.json` (+ `case_brief.json`) and writes:

  merged_records.json    one merged record per unique work, with:
                         identifiers union, chosen fields, field_sources, provenance,
                         merge_reasons, conflicts, merge_type, state_status
  dedup_report.json      counts, clusters by size, merges by identifier vs fuzzy,
                         conflicts, review pairs, per-db contribution
  arbitration_queue.json borderline pairs NOT auto-merged (human decision needed)
  coverage_report.json   per-db / per-field coverage, overlap matrix, single-db-only
                         works, failed or missing sources, limitations
  coverage_report.md
  conflicts.json         every field conflict (value, source, resolution)
  provenance.json        per-record member provenance + field-level source trace
  query_log.json         queries seen in stored responses / query logs + per-db counts
  dedup_report.md

Dedup rules (explainable, deterministic):
  * exact identifier match (DOI / PMID / PMCID / arXiv / OpenAlex / S2) -> auto merge
  * otherwise title similarity + author overlap + year within +/-1:
      sim>=0.92 and (author overlap>=1 or authors missing) and |year diff|<=1 -> merge
      sim>=0.96 and |year diff|<=1 -> merge
      sim>=0.90 and author overlap>=2 and year equal -> merge
  * borderline (sim 0.82-0.92 with supporting author/year) -> arbitration queue,
    NOT merged automatically
Merge rules: identifiers unioned; title/authors/journal/year/volume/issue/pages/type/url
take the highest-priority source that has the field (publisher/crossref > pubmed> europepmc >
openalex > semantic_scholar > arxiv > other); abstract takes the longest clean one;
disagreements are recorded as conflicts with values and resolution.

Usage:
  python3 dedupe_merge.py --brief /app/work/case_brief.json --work /app/work
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from normalize import norm_title, norm_db, strip_html, get_any, clean_doi, parse_year  # noqa: E402

DB_PRIORITY = {"publisher": 11, "crossref": 10, "pubmed": 9, "europepmc": 9, "pubmed_central": 8,
               "openalex": 8, "semantic_scholar": 7, "arxiv": 6, "doaj": 6, "scopus": 7, "wos": 7,
               "cnki": 6, "dblp": 6, "existing_state": 3}
ID_FIELDS = [("doi", "doi"), ("pmid", "pmid"), ("pmcid", "pmcid"), ("arxiv", "arxiv"),
             ("openalex_id", "openalex"), ("s2_id", "s2")]
STOP = set("a an the of and or in on for to with from by at as is are was were be been being this that these those "
           "using via based study studies analysis effect effects role impact new novel".split())
FIELD_LIST = ["title", "authors", "journal", "year", "date", "volume", "issue", "pages", "type", "abstract",
              "url", "publisher", "license", "doi", "pmid", "pmcid", "arxiv", "openalex_id", "s2_id", "cited_by"]


def norm_author_key(s: str) -> str:
    s = strip_html(s).lower()
    s = re.sub(r"[^a-z\u4e00-\u9fff\- ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def surnames(rec):
    out = []
    for a in rec.get("authors") or []:
        fam = a.get("family") or ""
        if not fam:
            nm = a.get("name") or ""
            toks = nm.split()
            fam = toks[-1] if toks else ""
        k = norm_author_key(fam)
        if k and k not in out:
            out.append(k)
    return out


def title_sim(a: str, b: str) -> float:
    na, nb = norm_title(a), norm_title(b)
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


def author_overlap(sa, sb) -> int:
    return len(set(sa) & set(sb))


def year_of(rec):
    y = rec.get("year")
    if isinstance(y, int):
        return y
    try:
        return int(str(y)[:4])
    except (TypeError, ValueError):
        return None


class UnionFind:
    def __init__(self, n):
        self.p = list(range(n))
        self.rank = [0] * n

    def find(self, x):
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return False
        if self.rank[ra] < self.rank[rb]:
            ra, rb = rb, ra
        self.p[rb] = ra
        if self.rank[ra] == self.rank[rb]:
            self.rank[ra] += 1
        return True


def candidate_pairs(records):
    pairs = set()
    inv = defaultdict(list)
    for i, r in enumerate(records):
        toks = {t for t in norm_title(r.get("title", "")).split() if len(t) >= 4 and t not in STOP}
        for t in toks:
            inv[t].append(i)
    for t, ids in inv.items():
        if 2 <= len(ids) <= 80:
            ids = ids[:80]
            for x in range(len(ids)):
                for y in range(x + 1, len(ids)):
                    pairs.add((ids[x], ids[y]))
        if len(pairs) > 250000:
            break
    # same first author + year block (catches heavy title rewrites/translations)
    blocks = defaultdict(list)
    for i, r in enumerate(records):
        sur = surnames(r)
        y = year_of(r)
        if sur and y:
            blocks[(sur[0], y)].append(i)
    for ids in blocks.values():
        if 2 <= len(ids) <= 40:
            for x in range(len(ids)):
                for y in range(x + 1, len(ids)):
                    pairs.add((ids[x], ids[y]))
    return sorted(pairs)


def cluster_records(records, thresholds=None):
    """Returns clusters (list of index lists), edges, review_pairs."""
    th = {"auto_title": 0.92, "auto_title_strong": 0.96, "review_title": 0.82}
    if thresholds:
        th.update(thresholds)
    n = len(records)
    uf = UnionFind(n)
    edges = []

    def add_edge(a, b, kind, field, value, detail=""):
        edges.append({"a": a, "b": b, "kind": kind, "field": field, "value": value, "detail": detail})

    # 1) exact identifiers
    for field, label in ID_FIELDS:
        groups = defaultdict(list)
        for i, r in enumerate(records):
            v = (r.get(field) or "").strip().lower()
            if v:
                groups[v].append(i)
        for v, ids in groups.items():
            if len(ids) < 2:
                continue
            base = ids[0]
            for other in ids[1:]:
                if uf.union(base, other):
                    add_edge(base, other, "identifier", field, v, f"{label} match")

    # 2) fuzzy candidates
    review = []
    seen_pairs = set()
    for a, b in candidate_pairs(records):
        if uf.find(a) == uf.find(b):
            continue
        ra, rb = records[a], records[b]
        ta, tb = ra.get("title", ""), rb.get("title", "")
        if not norm_title(ta) or not norm_title(tb):
            continue
        # cheap prefilter
        sa, sb = set(norm_title(ta).split()), set(norm_title(tb).split())
        if len(sa & sb) == 0 and author_overlap(surnames(ra), surnames(rb)) == 0:
            continue
        sim = title_sim(ta, tb)
        if sim < th["review_title"]:
            continue
        sa_sur, sb_sur = surnames(ra), surnames(rb)
        aov = author_overlap(sa_sur, sb_sur)
        both_authors = bool(sa_sur) and bool(sb_sur)
        ya, yb = year_of(ra), year_of(rb)
        y_diff = abs(ya - yb) if (ya is not None and yb is not None) else None
        auto = False
        reason = ""
        if sim >= th["auto_title_strong"] and (y_diff is None or y_diff <= 1):
            auto, reason = True, f"title_sim={sim}>={th['auto_title_strong']} and year_diff={y_diff}"
        elif sim >= th["auto_title"] and (aov >= 1 or not both_authors) and (y_diff is None or y_diff <= 1):
            auto, reason = True, f"title_sim={sim}>={th['auto_title']}, author_overlap={aov}, year_diff={y_diff}"
        elif sim >= 0.90 and aov >= 2 and y_diff == 0:
            auto, reason = True, f"title_sim={sim}, author_overlap={aov}>=2, same year"
        if auto:
            if uf.union(a, b):
                add_edge(a, b, "fuzzy", "title", f"{sim:.3f}", reason)
            continue
        # borderline -> human arbitration
        if sim >= th["review_title"] and (y_diff is None or y_diff <= 1):
            key = (min(a, b), max(a, b))
            if key not in seen_pairs:
                seen_pairs.add(key)
                review.append({
                    "record_a": ra.get("record_uid"), "record_b": rb.get("record_uid"),
                    "db_a": ra.get("db"), "db_b": rb.get("db"),
                    "title_a": ta, "title_b": tb, "title_sim": sim,
                    "authors_a": sa_sur[:6], "authors_b": sb_sur[:6], "author_overlap": aov,
                    "year_a": ya, "year_b": yb,
                    "identifier_conflict": bool(ra.get("doi") and rb.get("doi") and ra["doi"].lower() != rb["doi"].lower()),
                    "reason": "title similarity below auto-merge threshold or missing author/year support",
                    "suggested_action": "human review: merge if same work (online-first/print, subtitle variant) else keep separate",
                })

    groups = defaultdict(list)
    for i in range(n):
        groups[uf.find(i)].append(i)
    clusters = sorted(groups.values(), key=lambda g: min(g))
    # drop review pairs now merged through another path
    final_review = []
    root_of = {}
    for gi, g in enumerate(clusters):
        for i in g:
            root_of[i] = gi
    idx_by_uid = {r.get("record_uid"): i for i, r in enumerate(records)}
    for rp in review:
        ia, ib = idx_by_uid.get(rp["record_a"]), idx_by_uid.get(rp["record_b"])
        if ia is None or ib is None or root_of[ia] == root_of[ib]:
            continue
        final_review.append(rp)
    return clusters, edges, final_review


def pick_member(members, field):
    for m in members:
        v = m.get(field)
        if v not in (None, "", [], {}):
            return m
    return None


def merge_cluster(members, edges, cluster_members):
    """members: records sorted by priority; cluster_members: set of record_uid."""
    merged = {"sources": sorted(set(m.get("db", "unknown") for m in members))}
    conflicts = []
    field_sources = {}

    def choose_simple(field, normalize=None, conflict=True):
        nonempty = [m for m in members if m.get(field) not in (None, "", [], {})]
        if not nonempty:
            return None
        chosen = nonempty[0]
        merged[field] = chosen[field]
        field_sources[field] = {"db": chosen.get("db"), "record_uid": chosen.get("record_uid"),
                                "file": chosen.get("provenance", {}).get("file"),
                                "pointer": chosen.get("provenance", {}).get("pointer")}
        # conflict detection
        if len(nonempty) > 1 and conflict:
            norm = normalize or (lambda x: str(x).strip().lower())
            seen = {}
            for m in nonempty:
                k = norm(m.get(field))
                if k is None:
                    continue
                if k not in seen:
                    seen[k] = {"db": m.get("db"), "record_uid": m.get("record_uid"), "value": m.get(field)}
            if len(seen) > 1:
                conflicts.append({
                    "field": field, "values": list(seen.values()),
                    "resolution": f"kept value from {chosen.get('db')} (priority {DB_PRIORITY.get(chosen.get('db'), 0)})",
                    "severity": "warning",
                })
        return chosen

    def norm_simple(x):
        return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", strip_html(x).lower())).strip()

    # identifiers union + conflicts when different non-empty values exist
    for field in ["doi", "pmid", "pmcid", "arxiv", "openalex_id", "s2_id"]:
        vals = {}
        for m in members:
            v = m.get(field)
            if v:
                vals.setdefault(str(v).lower(), {"db": m.get("db"), "record_uid": m.get("record_uid"), "value": v})
        if not vals:
            merged[field] = ""
            continue
        # priority of first member providing it
        chosen_member = next((m for m in members if m.get(field)), None)
        chosen_val = str(chosen_member.get(field))
        merged[field] = chosen_val
        field_sources[field] = {"db": chosen_member.get("db"), "record_uid": chosen_member.get("record_uid"),
                                "file": chosen_member.get("provenance", {}).get("file"),
                                "pointer": chosen_member.get("provenance", {}).get("pointer")}
        merged[field + "_all"] = sorted(set(vals.keys()))
        if len(vals) > 1:
            conflicts.append({"field": field, "values": list(vals.values()),
                              "resolution": f"kept {chosen_val} from {chosen_member.get('db')}; all values kept in {field}_all",
                              "severity": "warning"})

    # title
    tm = choose_simple("title", conflict=False)
    merged["title"] = tm.get("title") if tm else ""
    title_variants = {}
    for m in members:
        nt = norm_title(m.get("title", ""))
        if nt and nt not in title_variants:
            title_variants[nt] = {"db": m.get("db"), "title": m.get("title")}
    merged["title_variants"] = list(title_variants.values())

    # authors
    am = pick_member(members, "authors")
    if am:
        merged["authors"] = am.get("authors")
        merged["author_names"] = am.get("author_names") or [a.get("name", "") for a in am.get("authors", [])]
        field_sources["authors"] = {"db": am.get("db"), "record_uid": am.get("record_uid"),
                                    "file": am.get("provenance", {}).get("file"),
                                    "pointer": am.get("provenance", {}).get("pointer")}
        with_authors = [m for m in members if m.get("authors")]
        if len(with_authors) > 1:
            base = set(surnames(with_authors[0]))
            for m in with_authors[1:]:
                other = set(surnames(m))
                if base and other and not (base & other):
                    conflicts.append({"field": "authors",
                                      "values": [{"db": x.get("db"), "record_uid": x.get("record_uid"),
                                                  "value": (x.get("author_names") or [])[:8]} for x in with_authors],
                                      "resolution": f"kept author list from {am.get('db')}; author names disagree across sources",
                                      "severity": "warning"})
                    break
    else:
        merged["authors"] = []
        merged["author_names"] = []

    # generic fields
    choose_simple("journal", norm_simple)
    choose_simple("volume", lambda x: str(x).strip())
    choose_simple("issue", lambda x: str(x).strip())
    choose_simple("pages", lambda x: re.sub(r"\s+", "", str(x)).lower())
    choose_simple("url", lambda x: str(x).strip().lower())
    choose_simple("publisher", norm_simple)
    choose_simple("license", norm_simple)

    # year
    years = [(m.get("year"), m) for m in members if year_of(m) is not None]
    if years:
        ym = years[0][1]
        merged["year"] = year_of(ym)
        field_sources["year"] = {"db": ym.get("db"), "record_uid": ym.get("record_uid"),
                                 "file": ym.get("provenance", {}).get("file"),
                                 "pointer": ym.get("provenance", {}).get("pointer")}
        yvals = {}
        for y, m in years:
            yvals.setdefault(year_of(m), {"db": m.get("db"), "record_uid": m.get("record_uid"), "value": year_of(m)})
        merged["year_by_source"] = {f"{m.get('db')}:{m.get('record_uid')}": year_of(m) for _, m in years}
        if len(yvals) > 1 and (max(yvals) - min(yvals) > 1):
            conflicts.append({"field": "year", "values": list(yvals.values()),
                              "resolution": f"kept {merged['year']} from {ym.get('db')}; all values in year_by_source",
                              "severity": "warning"})
    else:
        merged["year"] = None

    # date
    choose_simple("date", lambda x: str(x).strip())
    if "date" not in merged:
        merged["date"] = ""

    # type
    types = [(m.get("type"), m) for m in members if m.get("type") and m.get("type") != "unknown"]
    if types:
        tm2 = types[0][1]
        merged["type"] = tm2.get("type")
        field_sources["type"] = {"db": tm2.get("db"), "record_uid": tm2.get("record_uid"),
                                 "file": tm2.get("provenance", {}).get("file"),
                                 "pointer": tm2.get("provenance", {}).get("pointer")}
        tvals = {}
        for t, m in types:
            tvals.setdefault(t, {"db": m.get("db"), "record_uid": m.get("record_uid"), "value": t})
        if len(tvals) > 1:
            conflicts.append({"field": "type", "values": list(tvals.values()),
                              "resolution": f"kept {merged['type']} from {tm2.get('db')}", "severity": "info"})
    else:
        merged["type"] = "unknown"

    # abstract: longest clean >= 80 chars, tie -> priority
    abstracts = [(len(m.get("abstract") or ""), m) for m in members if (m.get("abstract") or "").strip()]
    if abstracts:
        abstracts.sort(key=lambda x: (-x[0], DB_PRIORITY.get(x[1].get("db"), 0) * -1))
        best = abstracts[0][1]
        merged["abstract"] = best.get("abstract")
        field_sources["abstract"] = {"db": best.get("db"), "record_uid": best.get("record_uid"),
                                     "file": best.get("provenance", {}).get("file"),
                                     "pointer": best.get("provenance", {}).get("pointer"),
                                     "rule": "longest clean abstract; tie -> source priority"}
    else:
        merged["abstract"] = ""

    # cited_by: keep per-source numbers (not comparable across databases)
    merged["cited_by"] = {f"{m.get('db')}:{m.get('record_uid')}": m.get("cited_by") for m in members if m.get("cited_by") is not None}

    # provenance + merge reasons
    merged["provenance"] = [{
        "db": m.get("db"), "origin": m.get("origin", "new"), "record_uid": m.get("record_uid"),
        "source_id": m.get("source_id"), "file": m.get("provenance", {}).get("file"),
        "pointer": m.get("provenance", {}).get("pointer"),
        "query": m.get("provenance", {}).get("query") or "",
        "retrieved_at": m.get("provenance", {}).get("retrieved_at"),
        "embedded_queries": m.get("provenance", {}).get("embedded_queries") or [],
    } for m in members]
    merged["field_sources"] = field_sources
    merged["conflicts"] = conflicts
    uid_to_record = {m.get("record_uid"): m for m in members}
    reasons = []
    for e in edges:
        reasons.append({"between": [records_by_uid_key(e["a"]), records_by_uid_key(e["b"])],
                        "kind": e["kind"], "field": e["field"], "value": e["value"], "detail": e["detail"]})
    merged["merge_reasons"] = reasons
    merged["n_records"] = len(members)
    merged["n_dbs"] = len(set(m.get("db") for m in members))
    merged["merge_type"] = "single" if len(members) == 1 else (
        "identifier" if any(e["kind"] == "identifier" for e in edges) else "fuzzy")
    origins = set(m.get("origin", "new") for m in members)
    merged["state_status"] = "existing_only" if origins == {"existing_state"} else ("updated" if "existing_state" in origins else "new")
    merged["already_in_state"] = "existing_state" in origins
    merged["missing"] = [f for f in FIELD_LIST if merged.get(f) in (None, "", [], {})]
    merged["member_uids"] = [m.get("record_uid") for m in members]
    return merged


# module-level maps used by merge_cluster (filled in main / merge_all)
records_by_uid = {}
records_by_uid_key = lambda i: i  # noqa: E731


def merge_all(records, clusters, edges, review_pairs):
    global records_by_uid, records_by_uid_key
    records_by_uid = {i: r.get("record_uid") for i, r in enumerate(records)}
    records_by_uid_key = lambda i: records_by_uid.get(i, str(i))  # noqa: E731
    uid_index = {r.get("record_uid"): i for i, r in enumerate(records)}
    # assign edges to clusters
    cluster_of = {}
    for gi, g in enumerate(clusters):
        for i in g:
            cluster_of[i] = gi
    edges_by_cluster = defaultdict(list)
    for e in edges:
        gi = cluster_of.get(e["a"])
        if gi is not None and gi == cluster_of.get(e["b"]):
            edges_by_cluster[gi].append(e)
    merged_list = []
    for gi, g in enumerate(clusters):
        members = [records[i] for i in g]
        members.sort(key=lambda m: (-DB_PRIORITY.get(m.get("db"), 0), m.get("db") or "", m.get("record_uid") or ""))
        merged = merge_cluster(members, edges_by_cluster.get(gi, []), set(g))
        merged["_sort_key"] = (norm_title(merged.get("title", "")), merged.get("year") or 0,
                               (merged.get("authors") or [{}])[0].get("family", "") if merged.get("authors") else "",
                               merged.get("doi", ""))
        merged_list.append(merged)
    merged_list.sort(key=lambda m: m["_sort_key"])
    for i, m in enumerate(merged_list, 1):
        m["cluster_id"] = f"M{i:03d}"
        del m["_sort_key"]
    return merged_list


def load_references(input_dir: Path, brief):
    refs = []
    for f in brief.get("files", []):
        if f.get("kind") != "references":
            continue
        p = input_dir / f["path"]
        if not p.exists():
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
            if p.suffix.lower() in (".jsonl", ".ndjson"):
                objs = [json.loads(l) for l in text.splitlines() if l.strip()]
            else:
                data = json.loads(text)
                objs = data if isinstance(data, list) else [data]
        except Exception:  # noqa: BLE001
            continue
        candidates = []

        def collect(o):
            if isinstance(o, list):
                for x in o:
                    if isinstance(x, dict) and any(k in x for k in ("title", "doi", "DOI", "paperId", "name")):
                        candidates.append(x)
            elif isinstance(o, dict):
                for key in ("references", "refs", "items", "records", "nodes", "works", "results", "data", "entries"):
                    if key in o:
                        collect(o[key])
                if any(k in o for k in ("title", "doi", "DOI")) and not any(k in o for k in ("references", "nodes", "edges")):
                    candidates.append(o)

        for o in objs:
            collect(o)
        seen = set()
        for c in candidates:
            title = strip_html(get_any(c, ["title", "display_name", "name"]))
            doi = clean_doi(get_any(c, ["doi", "DOI", "externalIds.DOI", "ids.doi"]))
            year = parse_year(get_any(c, ["year", "publication_year", "issued", "published", "date", "pubYear"]))
            key = (doi, norm_title(title))
            if not title and not doi:
                continue
            if key in seen:
                continue
            seen.add(key)
            refs.append({"title": title, "doi": doi, "year": year, "source_file": f["path"]})
    return refs


def reference_coverage(refs, merged):
    missed = []
    matched = 0
    for r in refs:
        hit = None
        if r.get("doi"):
            for m in merged:
                if (m.get("doi") or "").lower() == r["doi"].lower() or r["doi"].lower() in (m.get("doi_all") or []):
                    hit = (m, 1.0, "doi")
                    break
        if not hit and r.get("title"):
            best = (None, 0.0)
            for m in merged:
                if not m.get("title"):
                    continue
                sim = title_sim(r["title"], m["title"])
                if sim > best[1]:
                    best = (m, sim)
                for tv in m.get("title_variants") or []:
                    sim2 = title_sim(r["title"], tv.get("title", ""))
                    if sim2 > best[1]:
                        best = (m, sim2)
            if best[0] is not None and best[1] >= 0.85:
                hit = (best[0], best[1], "title")
        if hit:
            matched += 1
        else:
            best_m, best_sim = None, 0.0
            if r.get("title"):
                for m in merged:
                    if m.get("title"):
                        sim = title_sim(r["title"], m["title"])
                        if sim > best_sim:
                            best_m, best_sim = m, sim
            missed.append({"title": r.get("title"), "doi": r.get("doi"), "year": r.get("year"),
                           "best_candidate": best_m.get("cluster_id") if best_m else None,
                           "best_title": best_m.get("title") if best_m else None,
                           "best_similarity": round(best_sim, 3)})
    return {"n_references": len(refs), "matched": matched,
            "coverage_pct": round(100.0 * matched / max(1, len(refs)), 1) if refs else None,
            "method": "DOI exact match or title similarity >= 0.85 against merged records",
            "missed": missed}


def compute_coverage(merged, parse_report, brief):
    per_db = {}
    dbs = sorted(set(db for m in merged for db in m["sources"]))
    for db in dbs:
        recs = [m for m in merged if db in m["sources"]]
        per_db[db] = {
            "records": sum(1 for r in recs for p in r["provenance"] if p.get("db") == db),
            "clusters": len(recs),
            "single_db_only_clusters": sum(1 for m in recs if m["n_dbs"] == 1),
            "fields": {f: sum(1 for r in recs if r.get(f) not in (None, "", [], {}))
                       for f in ["title", "authors", "journal", "year", "volume", "issue", "pages", "type", "abstract", "url", "doi", "pmid", "pmcid", "license"]},
        }
    matrix = {}
    for a in dbs:
        matrix[a] = {}
        for b in dbs:
            if a == b:
                matrix[a][b] = per_db[a]["clusters"]
            else:
                matrix[a][b] = sum(1 for m in merged if a in m["sources"] and b in m["sources"])
    field_cov = {}
    for f in ["title", "authors", "journal", "year", "volume", "issue", "pages", "type", "abstract", "url",
              "doi", "pmid", "pmcid", "arxiv", "openalex_id", "s2_id", "license", "publisher"]:
        have = sum(1 for m in merged if m.get(f) not in (None, "", [], {}))
        sources = defaultdict(int)
        for m in merged:
            fs = (m.get("field_sources") or {}).get(f)
            if fs and fs.get("db"):
                sources[fs.get("db")] += 1
        field_cov[f] = {"clusters_with_field": have, "pct": round(100.0 * have / max(1, len(merged)), 1),
                        "field_source_dbs": dict(sources)}
    single = [{"cluster_id": m["cluster_id"], "db": m["sources"][0], "title": m.get("title"),
               "year": m.get("year"), "doi": m.get("doi")} for m in merged if m["n_dbs"] == 1]
    failed = []
    for f in parse_report.get("files", []):
        if f.get("status") in ("error", "parse_error", "missing_file", "empty"):
            failed.append({"file": f.get("file"), "db": f.get("db"), "status": f.get("status"),
                           "records": f.get("records", 0), "error": f.get("error", "")})
    available = set(parse_report.get("available_dbs") or [])
    expected = set()
    for d in brief.get("databases") or []:
        expected.add(norm_db(d, d))
    missing_dbs = sorted(expected - available)
    for f in parse_report.get("files", []):
        if f.get("status") in ("error", "parse_error", "missing_file") and f.get("db") and f["db"] not in available:
            if f["db"] not in missing_dbs:
                missing_dbs.append(f["db"])
    n_existing = sum(1 for m in merged if m.get("state_status") == "existing_only")
    n_updated = sum(1 for m in merged if m.get("state_status") == "updated")
    n_new = sum(1 for m in merged if m.get("state_status") == "new")
    coverage = {
        "case_id": brief.get("case_id"),
        "database_scope": sorted(expected) if expected else dbs,
        "available_dbs": sorted(available),
        "missing_dbs": missing_dbs,
        "failed_sources": failed,
        "totals": {"input_records": parse_report.get("totals", {}).get("records", 0),
                   "unique_records": len(merged), "new_unique": n_new, "updated_existing": n_updated,
                   "existing_only": n_existing, "single_db_clusters": len(single)},
        "per_db": per_db,
        "overlap_matrix": matrix,
        "field_coverage": field_cov,
        "missing_fields": {f: len(merged) - v["clusters_with_field"] for f, v in field_cov.items()},
        "single_db_clusters": single,
        "limitations": [
            "Coverage is computed only over the supplied responses/import files; there is no live remote search and no claim of complete global coverage.",
            "A missing field means none of the supplied sources provided it; it does not mean the work lacks it.",
            "Citation counts are per-source snapshots and not comparable across databases (kept in cited_by per record).",
            "Database failure/limit responses are reported under failed_sources/missing_dbs instead of being silently dropped.",
        ],
    }
    return coverage


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--brief", default="/app/work/case_brief.json")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--records", default=None)
    ap.add_argument("--parse-report", default=None)
    ap.add_argument("--input", default="/input")
    ap.add_argument("--auto-merge-review", action="store_true",
                    help="also merge borderline review pairs (NOT recommended; breaks explainability)")
    args = ap.parse_args()
    work = Path(args.work)
    records_path = Path(args.records) if args.records else work / "records.jsonl"
    report_path = Path(args.parse_report) if args.parse_report else work / "parse_report.json"
    brief = json.loads(Path(args.brief).read_text(encoding="utf-8"))
    parse_report = json.loads(report_path.read_text(encoding="utf-8"))
    records = []
    with records_path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                records.append(json.loads(line))

    clusters, edges, review_pairs = cluster_records(records)
    if args.auto_merge_review:
        # explicitly refresh ids after merging review pairs
        records_by_uid = {i: r.get("record_uid") for i, r in enumerate(records)}
        idx = {r.get("record_uid"): i for i, r in enumerate(records)}
        uf = UnionFind(len(records))
        for g in clusters:
            for x in g[1:]:
                uf.union(g[0], x)
        for rp in review_pairs:
            ia, ib = idx.get(rp["record_a"]), idx.get(rp["record_b"])
            if ia is not None and ib is not None and uf.union(ia, ib):
                edges.append({"a": ia, "b": ib, "kind": "manual_merged", "field": "title",
                              "value": f"{rp['title_sim']:.3f}", "detail": "--auto-merge-review"})
        groups = defaultdict(list)
        for i in range(len(records)):
            groups[uf.find(i)].append(i)
        clusters = sorted(groups.values(), key=lambda g: min(g))
        # drop review pairs now merged
        merged_uids = {}
        for gi, g in enumerate(clusters):
            for i in g:
                merged_uids[records[i].get("record_uid")] = gi
        review_pairs = [rp for rp in review_pairs if merged_uids.get(rp["record_a"]) != merged_uids.get(rp["record_b"])]

    merged = merge_all(records, clusters, edges, review_pairs)

    # dedup report
    sizes = defaultdict(int)
    for m in merged:
        sizes[m["n_records"]] += 1
    dup_removed = len(records) - len(merged)
    id_merges = sum(1 for m in merged if m["merge_type"] == "identifier")
    fuzzy_merges = sum(1 for m in merged if m["merge_type"] == "fuzzy")
    all_conflicts = []
    for m in merged:
        for c in m.get("conflicts", []):
            cc = dict(c)
            cc["cluster_id"] = m["cluster_id"]
            cc["title"] = m.get("title")
            all_conflicts.append(cc)
    dedup_report = {
        "case_id": brief.get("case_id"),
        "input_records": len(records),
        "unique_works": len(merged),
        "duplicate_records_removed": dup_removed,
        "duplicate_rate": round(dup_removed / max(1, len(records)), 3),
        "clusters_by_size": {str(k): v for k, v in sorted(sizes.items())},
        "multi_source_clusters": sum(1 for m in merged if m["n_dbs"] > 1),
        "merges_by_identifier": id_merges,
        "merges_by_fuzzy": fuzzy_merges,
        "conflict_count": len(all_conflicts),
        "conflict_counts_by_field": dict(sorted({f: sum(1 for c in all_conflicts if c["field"] == f)
                                                 for f in set(c["field"] for c in all_conflicts)}.items())),
        "review_pairs": len(review_pairs),
        "per_db": parse_report.get("per_db", {}),
        "state": {"new": sum(1 for m in merged if m["state_status"] == "new"),
                  "updated": sum(1 for m in merged if m["state_status"] == "updated"),
                  "existing_only": sum(1 for m in merged if m["state_status"] == "existing_only")},
        "thresholds": {"auto_title": 0.92, "auto_title_strong": 0.96, "review_title": 0.82,
                       "auto_requires": "title_sim>=0.92 and (author overlap>=1 or authors missing) and |year diff|<=1",
                       "borderline": "title_sim 0.82-0.92 with supporting author/year -> arbitration queue (not merged)"},
        "rules": {
            "identifiers": ["doi", "pmid", "pmcid", "arxiv", "openalex_id", "s2_id"],
            "field_priority": "publisher/crossref > pubmed/europepmc > openalex > semantic_scholar > arxiv > other > existing_state",
            "title": "highest-priority source with a title; variants kept in title_variants",
            "authors": "highest-priority structured author list; disagreements logged as conflicts",
            "abstract": "longest clean abstract (ties -> source priority)",
            "year": "highest-priority publication year; values from all sources kept in year_by_source",
            "citation_counts": "kept per source in cited_by (never summed across databases)",
        },
    }
    coverage = compute_coverage(merged, parse_report, brief)
    refs = load_references(Path(args.input), brief)
    coverage["reference_coverage"] = reference_coverage(refs, merged)
    provenance = {
        "case_id": brief.get("case_id"),
        "note": "Every merged record is traceable: cluster_id -> member db/record/file/pointer/query -> field_sources.",
        "records": [{"cluster_id": m["cluster_id"], "title": m.get("title"), "sources": m["sources"],
                     "merge_type": m["merge_type"], "merge_reasons": m.get("merge_reasons", []),
                     "provenance": m.get("provenance", []), "field_sources": m.get("field_sources", {})}
                    for m in merged],
    }
    queries_by_db = defaultdict(set)
    for m in merged:
        for p in m.get("provenance", []):
            q = p.get("query")
            if q:
                queries_by_db[p.get("db") or "unknown"].add(q)
    for db, qs in (parse_report.get("query_by_db") or {}).items():
        for q in qs:
            if q:
                queries_by_db[db].add(q)
    query_log = {
        "case_id": brief.get("case_id"),
        "execution_mode": "stored_responses" if parse_report.get("files") else "live_or_none",
        "query_log_entries": parse_report.get("query_log", []),
        "queries_by_db": {db: sorted(qs) for db, qs in queries_by_db.items()},
        "per_db_record_counts": {db: v.get("records", 0) for db, v in (parse_report.get("per_db") or {}).items()},
        "note": "Queries are attached from stored query logs / embedded request fields; records with no attached query keep query='' rather than inventing one.",
    }

    outdir = work
    (outdir / "merged_records.json").write_text(json.dumps({
        "case_id": brief.get("case_id"), "n_unique": len(merged),
        "schema": {"identifiers": ["doi", "pmid", "pmcid", "arxiv", "openalex_id", "s2_id"],
                   "fields": FIELD_LIST + ["field_sources", "provenance", "merge_reasons", "conflicts"]},
        "records": merged}, ensure_ascii=False, indent=2), encoding="utf-8")
    (outdir / "dedup_report.json").write_text(json.dumps(dedup_report, ensure_ascii=False, indent=2), encoding="utf-8")
    (outdir / "arbitration_queue.json").write_text(json.dumps({
        "case_id": brief.get("case_id"),
        "note": "Borderline duplicate pairs that were NOT auto-merged. Resolve with a human: merge -> set merge=true in arbitration_decisions.json and re-run with --apply-decisions; or keep separate.",
        "pairs": review_pairs}, ensure_ascii=False, indent=2), encoding="utf-8")
    (outdir / "coverage_report.json").write_text(json.dumps(coverage, ensure_ascii=False, indent=2), encoding="utf-8")
    (outdir / "conflicts.json").write_text(json.dumps({
        "case_id": brief.get("case_id"), "n_conflicts": len(all_conflicts), "conflicts": all_conflicts},
        ensure_ascii=False, indent=2), encoding="utf-8")
    (outdir / "provenance.json").write_text(json.dumps(provenance, ensure_ascii=False, indent=2), encoding="utf-8")
    (outdir / "query_log.json").write_text(json.dumps(query_log, ensure_ascii=False, indent=2), encoding="utf-8")

    # markdown summaries
    md = [f"# Dedup & merge report — {brief.get('case_id')}", "",
          f"- input records: **{len(records)}** -> unique works: **{len(merged)}** (duplicates removed: {dup_removed}, "
          f"rate {dedup_report['duplicate_rate']})",
          f"- clusters by size: {dedup_report['clusters_by_size']}",
          f"- merged by identifier: {id_merges}; by fuzzy title/author/year: {fuzzy_merges}; "
          f"multi-source clusters: {dedup_report['multi_source_clusters']}",
          f"- conflicts: {len(all_conflicts)}; borderline pairs for human review: {len(review_pairs)}", "",
          "## Field rules", "", f"- priority: {dedup_report['rules']['field_priority']}",
          f"- {dedup_report['rules']['title']}", f"- {dedup_report['rules']['authors']}", "",
          "## Multi-source clusters", "",
          "| cluster | sources | title | year | DOI | merge type |", "|---|---|---|---|---|---|"]
    for m in merged:
        if m["n_dbs"] > 1:
            md.append(f"| {m['cluster_id']} | {', '.join(m['sources'])} | {str(m.get('title'))[:90].replace('|', '/')} | "
                      f"{m.get('year')} | {m.get('doi') or '-'} | {m['merge_type']} |")
    md += ["", f"## Conflicts ({len(all_conflicts)})", ""]
    if not all_conflicts:
        md.append("(none)")
    for c in all_conflicts[:60]:
        vals = "; ".join(f"{v['db']}={v['value']}" for v in c["values"])
        md.append(f"- {c['cluster_id']} `{c['field']}`: {vals} -> {c['resolution']}")
    md += ["", f"## Arbitration queue ({len(review_pairs)})", ""]
    if not review_pairs:
        md.append("(none)")
    for rp in review_pairs[:60]:
        md.append(f"- {rp['record_a']} (~{rp['title_a'][:70]}) vs {rp['record_b']} (~{rp['title_b'][:70]}): "
                  f"sim={rp['title_sim']}, author_overlap={rp['author_overlap']}, years={rp['year_a']}/{rp['year_b']}")
    md.append("")
    (outdir / "dedup_report.md").write_text("\n".join(md), encoding="utf-8")

    cmd = [f"# Coverage report — {brief.get('case_id')}", "",
           f"- database scope: {coverage['database_scope']}",
           f"- available (records parsed): {coverage['available_dbs']}",
           f"- missing / failed: {coverage['missing_dbs']}", "",
           "| db | records | clusters | single-db only | title | abstract | doi |", "|---|---|---|---|---|---|---|"]
    for db, v in coverage["per_db"].items():
        cmd.append(f"| {db} | {v['records']} | {v['clusters']} | {v['single_db_only_clusters']} | {v['fields']['title']} | "
                   f"{v['fields']['abstract']} | {v['fields']['doi']} |")
    cmd += ["", "## Overlap matrix (shared unique works)", "", "| | " + " | ".join(coverage["overlap_matrix"].keys()) + " |",
            "|---|" + "---|" * len(coverage["overlap_matrix"])]
    for a, row in coverage["overlap_matrix"].items():
        cmd.append(f"| {a} | " + " | ".join(str(row[b]) for b in coverage["overlap_matrix"].keys()) + " |")
    cmd += ["", "## Field coverage after merge", "", "| field | clusters with field | % | provided by |", "|---|---|---|---|"]
    for f, v in coverage["field_coverage"].items():
        cmd.append(f"| {f} | {v['clusters_with_field']} | {v['pct']}% | {v['field_source_dbs']} |")
    cmd += ["", f"## Single-database-only works ({len(coverage['single_db_clusters'])})", ""]
    if not coverage["single_db_clusters"]:
        cmd.append("(none)")
    for s in coverage["single_db_clusters"][:80]:
        cmd.append(f"- {s['cluster_id']} [{s['db']}] {str(s['title'])[:100]} ({s['year']}) doi={s['doi'] or '-'}")
    cmd += ["", f"## Failed / empty sources ({len(coverage['failed_sources'])})", ""]
    if not coverage["failed_sources"]:
        cmd.append("(none)")
    for f in coverage["failed_sources"]:
        cmd.append(f"- {f['file']} [{f['db']}] status={f['status']} error={str(f['error'])[:160]}")
    rc = coverage.get("reference_coverage") or {}
    cmd += ["", "## Retained reference graph coverage", "",
            f"- references supplied: {rc.get('n_references', 0)}; matched: {rc.get('matched', 0)} "
            f"({rc.get('coverage_pct')}%); method: {rc.get('method', 'n/a')}"]
    if rc.get("missed"):
        cmd += ["", "| missed reference | year | best candidate | similarity |", "|---|---|---|---|"]
        for m in rc["missed"][:50]:
            cmd.append(f"| {str(m.get('title'))[:100].replace('|', '/')} | {m.get('year')} | "
                       f"{m.get('best_candidate') or '-'}: {str(m.get('best_title'))[:80].replace('|', '/')} | {m.get('best_similarity')} |")
    cmd += ["", "## Limitations", ""] + ["- " + x for x in coverage["limitations"]] + [""]
    (outdir / "coverage_report.md").write_text("\n".join(cmd), encoding="utf-8")

    print(f"DEDUPE input={len(records)} unique={len(merged)} duplicates_removed={dup_removed} "
          f"multi_source={dedup_report['multi_source_clusters']} id_merges={id_merges} fuzzy_merges={fuzzy_merges}")
    print(f"CONFLICTS {len(all_conflicts)} | REVIEW_PAIRS {len(review_pairs)} | "
          f"AVAILABLE_DBS {coverage['available_dbs']} | MISSING_DBS {coverage['missing_dbs']}")
    print(f"WROTE {outdir}/merged_records.json (+ dedup/coverage/conflicts/provenance/query_log)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
