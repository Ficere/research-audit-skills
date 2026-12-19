#!/usr/bin/env python3
"""Step 2: cluster duplicate exports / versions into unique records, keeping every source.

Usage:
  python3 scripts/dedupe.py --work /app/work

Rules (explainable, no opaque fuzzy hashing):
  1. Strong identifiers merge: DOI (normalized lowercase), PMID, arXiv id.
  2. Same normalized title + same year -> merge.
  3. Same normalized title + same first-author surname + |year diff| <= 1 -> merge (year conflict logged).
  4. Same normalized title but different first author (both present) -> NOT merged;
     both clusters get `needs_human_arbitration` with reason `same_title_different_first_author`.
  5. Any merge whose DOI/PMID/arXiv/year/venue values disagree -> field_conflicts recorded and
     `needs_human_arbitration=true`; nothing is silently dropped.
Writes work/records_deduped.json and work/dedup_report.json.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (SKILL_NAME, SKILL_VERSION, load_json, norm_doi, norm_title,  # noqa: E402
                    norm_ws, write_json)

IDENTITY_FIELDS = ("title", "year", "doi", "pmid", "arxiv", "authors", "venue")
MERGE_FIELDS = ("title", "abstract", "authors", "year", "venue", "doi", "pmid", "arxiv",
                "url", "type", "language", "fulltext")


def first_author_surname(authors):
    if not authors:
        return ""
    s = str(authors).replace(";", ",")
    first = s.split(",")[0].strip()
    # "Lastname Firstname" or "Firstname Lastname": pick the longest alphabetic token as a heuristic,
    # but prefer explicit "Surname, Given" form.
    if "," in str(authors):
        return first.lower()
    toks = [t for t in first.split() if t.strip(".").isalpha()]
    return toks[-1].lower() if toks else ""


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
        if ra != rb:
            self.p[max(ra, rb)] = min(ra, rb)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    work = Path(a.work)
    records = load_json(work / "records_raw.json", [])
    if not records:
        print("ERROR: work/records_raw.json is missing or empty; run ingest.py first.", file=sys.stderr)
        return 2
    n = len(records)
    fields = [r.get("fields", {}) for r in records]
    uf = UF(n)
    merge_reasons = defaultdict(set)

    # 1) strong identifiers
    for key in ("doi", "pmid", "arxiv"):
        groups = defaultdict(list)
        for i, f in enumerate(fields):
            v = (f.get(key) or "").strip().lower()
            if v:
                groups[v].append(i)
        for v, idxs in groups.items():
            for j in idxs[1:]:
                uf.union(idxs[0], j)
                merge_reasons[(idxs[0], j)].add(f"shared_{key}:{v}")

    # 2/3) title-based
    title_groups = defaultdict(list)
    for i, f in enumerate(fields):
        t = norm_title(f.get("title", ""))
        if t:
            title_groups[t].append(i)
    title_collisions = []
    for t, idxs in title_groups.items():
        if len(idxs) < 2:
            continue
        # split by year first
        by_year = defaultdict(list)
        for i in idxs:
            by_year[fields[i].get("year")].append(i)
        years = [y for y in by_year if y is not None]
        for y, yidxs in by_year.items():
            for j in yidxs[1:]:
                uf.union(yidxs[0], j)
                merge_reasons[(yidxs[0], j)].add(f"same_title+same_year:{t[:60]}")
        if len(years) >= 2:
            # cross-year: merge only with matching first author and |diff|<=1
            yrs_sorted = sorted(years)
            for k in range(len(yrs_sorted) - 1):
                y1, y2 = yrs_sorted[k], yrs_sorted[k + 1]
                if y2 - y1 > 1:
                    continue
                for i in by_year[y1]:
                    for j in by_year[y2]:
                        a1, a2 = first_author_surname(fields[i].get("authors")), first_author_surname(fields[j].get("authors"))
                        if a1 and a2 and a1 == a2:
                            uf.union(i, j)
                            merge_reasons[(i, j)].add(f"same_title+same_first_author+year_diff<=1:{y1}->{y2}")
                        elif a1 and a2 and a1 != a2:
                            title_collisions.append({"title": t, "record_ids": [records[i]["record_id"], records[j]["record_id"]],
                                                     "first_authors": [a1, a2], "years": [y1, y2],
                                                     "reason": "same_title_different_first_author"})

    # build clusters
    clusters = defaultdict(list)
    for i in range(n):
        clusters[uf.find(i)].append(i)
    ordered = sorted(clusters.values(), key=lambda idxs: min(idxs))
    out_clusters = []
    collision_keys = {(c["title"], tuple(c["record_ids"])) for c in title_collisions}
    for ci, idxs in enumerate(ordered, start=1):
        cid = f"C{ci:03d}"
        member_fields = [fields[i] for i in idxs]
        # canonical field selection: most frequent normalized value, tie -> earliest record;
        # fulltext prefers the longest text (provided_paper).
        canonical = {}
        conflicts = []
        for fld in MERGE_FIELDS:
            vals = []
            for i in idxs:
                v = fields[i].get(fld)
                if v in (None, ""):
                    continue
                vals.append((i, v))
            if not vals:
                continue
            if fld in ("abstract", "fulltext"):
                best_i, best_v = max(vals, key=lambda iv: (len(str(iv[1])), -iv[0]))
                canonical[fld] = best_v
                if fld == "fulltext":
                    canonical["fulltext_source"] = records[best_i]["provenance"].get("file")
                continue
            if fld == "year":
                keyed = [(i, int(v) if str(v).isdigit() else v) for i, v in vals]
            else:
                keyed = [(i, norm_ws(str(v)).lower() if fld in ("doi", "title") else norm_ws(str(v))) for i, v in vals]
            groups = defaultdict(list)
            for i, v in keyed:
                groups[str(v)].append(i)
            best = sorted(groups.items(), key=lambda kv: (-len(kv[1]), min(kv[1])))[0][0]
            # recover display value (original casing) from first member of best group
            best_val = None
            for i, v in vals:
                k = norm_ws(str(v)).lower() if fld in ("doi", "title") else norm_ws(str(v))
                if fld == "year":
                    k = str(int(v) if str(v).isdigit() else v)
                if k == best:
                    best_val = v
                    break
            canonical[fld] = best_val
            if len(groups) > 1:
                conflicts.append({
                    "field": fld,
                    "values": [{"value": k, "record_ids": [records[i]["record_id"] for i in gi],
                                "sources": sorted({str(records[i]["provenance"].get("file")) for i in gi})}
                               for k, gi in groups.items()],
                })
        reasons = []
        for k in conflicts:
            if k["field"] in IDENTITY_FIELDS:
                reasons.append(f"field_conflict:{k['field']}")
        out_clusters.append({
            "cluster_id": cid,
            "canonical": canonical,
            "members": [records[i]["record_id"] for i in idxs],
            "provenance": [
                {"record_id": records[i]["record_id"], **{k: records[i]["provenance"].get(k)
                                                           for k in ("file", "json_path", "database",
                                                                     "query", "rank", "extraction")}}
                for i in idxs
            ],
            "databases": sorted({str(records[i]["provenance"].get("database")) for i in idxs}),
            "queries": sorted({str(records[i]["provenance"].get("query")) for i in idxs
                               if records[i]["provenance"].get("query")}),
            "field_conflicts": conflicts,
            "needs_human_arbitration": bool(reasons),
            "arbitration_reasons": sorted(set(reasons)),
            "evidence_text": norm_ws(" ".join(str(x) for x in [
                canonical.get("title", ""), canonical.get("abstract", ""),
                canonical.get("fulltext", "")[:200000]])),
            "has_fulltext": bool(canonical.get("fulltext")),
            "n_members": len(idxs),
            "merge_reasons": sorted({r for (i, j), rs in merge_reasons.items()
                                     for r in rs if i in idxs and j in idxs}),
        })

    # attach title collisions that were not merged to the involved clusters
    for c in title_collisions:
        rids = set(c["record_ids"])
        for cl in out_clusters:
            if rids & set(cl["members"]):
                if c["reason"] not in cl["arbitration_reasons"]:
                    cl["arbitration_reasons"].append(c["reason"])
                cl["needs_human_arbitration"] = True
                if c not in cl.setdefault("title_collisions", []):
                    cl["title_collisions"].append(c)

    mapping = {}
    for cl in out_clusters:
        for m in cl["members"]:
            mapping[m] = cl["cluster_id"]

    report = {
        "skill": {"name": SKILL_NAME, "version": SKILL_VERSION},
        "n_records_raw": n,
        "n_unique_clusters": len(out_clusters),
        "n_merged_records": n - len(out_clusters),
        "n_clusters_with_field_conflicts": sum(1 for c in out_clusters if c["field_conflicts"]),
        "n_clusters_needing_arbitration": sum(1 for c in out_clusters if c["needs_human_arbitration"]),
        "title_collisions_not_merged": title_collisions,
        "record_to_cluster": mapping,
        "rules": [
            "merge on shared DOI/PMID/arXiv identifier",
            "merge on normalized title + same year",
            "merge on normalized title + same first author + |year diff| <= 1",
            "same title + different first author is kept separate and flagged for human arbitration",
            "conflicting fields inside a cluster are recorded, never silently resolved",
        ],
        "clusters": [{"cluster_id": c["cluster_id"], "title": c["canonical"].get("title"),
                      "year": c["canonical"].get("year"), "doi": c["canonical"].get("doi"),
                      "members": c["members"], "needs_human_arbitration": c["needs_human_arbitration"],
                      "arbitration_reasons": c["arbitration_reasons"]} for c in out_clusters],
    }
    write_json(work / "records_deduped.json", out_clusters)
    write_json(work / "dedup_report.json", report)
    print(json.dumps({k: report[k] for k in ("n_records_raw", "n_unique_clusters", "n_merged_records",
                                             "n_clusters_with_field_conflicts",
                                             "n_clusters_needing_arbitration")}, ensure_ascii=False, indent=2))
    print(json.dumps({"clusters": [{"cluster_id": c["cluster_id"], "title": (c["title"] or "")[:80],
                                    "year": c["year"], "members": c["members"]}
                                   for c in report["clusters"]]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
