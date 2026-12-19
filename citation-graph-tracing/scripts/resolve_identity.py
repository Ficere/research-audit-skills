#!/usr/bin/env python3
"""resolve_identity.py — merge preprint / conference / journal / supplement versions into works.

Rules (see reference/tracing_policy.md §2):
  R1 same strong identifier (DOI / PMID / PMCID / arXiv / OpenAlex / S2 / CorpusId) -> same work
  R2 same title core + same first-author surname + compatible year (<=1, or <=2 if a preprint
     or evidence-less stub is involved) -> same work (version variants), reason recorded
  R3 same title but different first authors -> NEVER merged; reported as ambiguity
  R4 a title-only stub (e.g. a plain-string reference) joins a title group only when the group
     has a single author surname; ambiguous title groups never absorb stubs
  R5 transitive merges are allowed but every direct merge reason is kept in merge_evidence
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import citationlib as L

ID_ORDER = ("doi", "pmid", "arxiv", "openalex", "pmcid", "s2", "corpusid")


class UF:
    def __init__(self, items):
        self.p = {x: x for x in items}

    def find(self, x):
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return False
        if ra < rb:
            self.p[rb] = ra
        else:
            self.p[ra] = rb
        return True


def year_compat(a: dict, b: dict) -> bool:
    ya, yb = a.get("year"), b.get("year")
    if ya is None or yb is None:
        return True
    d = abs(int(ya) - int(yb))
    if d <= 1:
        return True
    if d <= 2 and ("preprint" in (a.get("type_class") or "") or "preprint" in (b.get("type_class") or "")
                   or a.get("is_stub") or b.get("is_stub")):
        return True
    return False


def richness(w: dict) -> tuple:
    return (
        0 if w.get("is_stub") else 100,
        1 if w.get("title") else 0,
        1 if w.get("authors") else 0,
        1 if w.get("year") else 0,
        1 if w.get("venue") else 0,
        1 if w.get("abstract") else 0,
        len(w.get("ids") or {}),
        len(w.get("sources") or []),
        -len(w.get("raw_id", "")),
    )


def resolve(works: dict) -> dict:
    uf = UF(list(works.keys()))
    events = []
    # R1: strong identifiers
    keymap = {}
    for rid, w in works.items():
        for kind, val in (w.get("ids") or {}).items():
            key = kind + ":" + val
            if key in keymap and keymap[key] != rid:
                if uf.union(rid, keymap[key]):
                    events.append({"a": rid, "b": keymap[key], "reason": "shared strong identifier " + key})
            else:
                keymap[key] = rid

    # R2-R4: title-core grouping
    groups = defaultdict(list)
    for rid, w in works.items():
        tk = L.title_core(w.get("title") or "")
        if tk:
            groups[tk].append(rid)

    ambiguous_raw = {}
    ambiguity_groups = []
    for tk, rids in groups.items():
        if len(rids) < 2:
            continue
        by_surname = defaultdict(list)
        unknown = []
        for rid in rids:
            sn = L.first_author_surname(works[rid])
            if sn:
                by_surname[sn].append(rid)
            else:
                unknown.append(rid)
        title_display = next((works[r]["title"] for r in rids if works[r].get("title")), tk)
        # merge within each surname subgroup (year compatible, transitively through compatible anchor)
        for sn, srids in by_surname.items():
            srids_sorted = sorted(srids, key=lambda r: (-(works[r].get("year") or 0), r))
            for i in range(len(srids_sorted)):
                for j in range(i + 1, len(srids_sorted)):
                    a, b = srids_sorted[i], srids_sorted[j]
                    if year_compat(works[a], works[b]):
                        if uf.union(a, b):
                            events.append({
                                "a": a, "b": b,
                                "reason": "same title core + first author '%s' + compatible years (%s/%s)" % (
                                    sn, works[a].get("year"), works[b].get("year")),
                            })
        if len(by_surname) == 1:
            # unknown-author items can join the single surname group when year-compatible
            anchor = next(iter(by_surname.values()))[0]
            for rid in unknown:
                if year_compat(works[rid], works[anchor]):
                    if uf.union(rid, anchor):
                        events.append({"a": rid, "b": anchor,
                                       "reason": "title-only match to a single-author title group (stub without author/year)"})
        elif len(by_surname) == 0:
            for i in range(len(unknown)):
                for j in range(i + 1, len(unknown)):
                    a, b = unknown[i], unknown[j]
                    if year_compat(works[a], works[b]):
                        if uf.union(a, b):
                            events.append({"a": a, "b": b, "reason": "same title core without author fields"})
        else:
            # R3/R4: multiple distinct first authors -> ambiguous, never merge across surnames
            cands = []
            for sn, srids in sorted(by_surname.items()):
                resp = max((works[r] for r in srids), key=richness)
                cands.append({
                    "surname": sn,
                    "raw_ids": sorted(srids),
                    "authors": resp.get("authors", [])[:3],
                    "year": resp.get("year"),
                    "ids": resp.get("ids", {}),
                })
                ambiguous_raw[sn] = True
            amb = {
                "title": title_display, "title_core_key": tk, "reason": "same title, different first author",
                "action": "kept separate (no strong shared identifier)",
                "candidates": [{k: v for k, v in c.items() if k != "surname"} for c in cands],
            }
            if unknown:
                amb["unattributed_stubs"] = sorted(unknown)
                amb["action"] += "; author-less stubs were not absorbed"
                for rid in unknown:
                    ambiguous_raw[rid] = True
            ambiguity_groups.append(amb)

    # same surname + same title but year gap >2 -> ambiguity too
    for tk, rids in groups.items():
        for i in range(len(rids)):
            for j in range(i + 1, len(rids)):
                a, b = rids[i], rids[j]
                sa, sb = L.first_author_surname(works[a]), L.first_author_surname(works[b])
                if sa and sa == sb and uf.find(a) != uf.find(b):
                    ya, yb = works[a].get("year"), works[b].get("year")
                    if ya and yb and abs(int(ya) - int(yb)) > 2:
                        ambiguous_raw[a] = True
                        ambiguous_raw[b] = True
                        ambiguity_groups.append({
                            "title": works[a].get("title") or tk, "title_core_key": tk,
                            "reason": "same title and first author but year gap > 2",
                            "action": "kept separate", "candidates": [
                                {"raw_ids": [a], "authors": works[a].get("authors", [])[:3], "year": ya, "ids": works[a].get("ids", {})},
                                {"raw_ids": [b], "authors": works[b].get("authors", [])[:3], "year": yb, "ids": works[b].get("ids", {})},
                            ],
                        })

    # build clusters
    members = defaultdict(list)
    for rid in works:
        members[uf.find(rid)].append(rid)
    raw_to_cluster = {}
    clusters = {}
    for root, rids in sorted(members.items()):
        rids = sorted(rids)
        cid = "wk_" + L.sha256_text(",".join(rids))[:10]
        for r in rids:
            raw_to_cluster[r] = cid
        recs = [works[r] for r in rids]
        rep = max(recs, key=richness)
        # identifiers, representative first
        ids = defaultdict(list)
        for r in [rep["raw_id"]] + [x for x in rids if x != rep["raw_id"]]:
            for kind, val in (works[r].get("ids") or {}).items():
                if val and val not in ids[kind]:
                    ids[kind].append(val)
        ids = {k: sorted(v) for k, v in ids.items()}
        primary_id = ""
        for kind in ID_ORDER:
            if ids.get(kind):
                primary_id = kind + ":" + ids[kind][0]
                break
        title = rep.get("title") or next((r.get("title") for r in recs if r.get("title")), "")
        authors = rep.get("authors") or next((r.get("authors") for r in recs if r.get("authors")), [])
        years = sorted({int(r["year"]) for r in recs if r.get("year")})
        year = rep.get("year") if rep.get("year") else (years[0] if years else None)
        venue = rep.get("venue") or next((r.get("venue") for r in recs if r.get("venue")), "")
        type_ = rep.get("type") or next((r.get("type") for r in recs if r.get("type")), "")
        type_class = rep.get("type_class") or next((r.get("type_class") for r in recs if r.get("type_class")), "")
        abstract = max((r.get("abstract") or "" for r in recs), key=len) if recs else ""
        sources = []
        seen_src = set()
        for r in recs:
            for s in r.get("sources", []):
                k = (s["file"], s["pointer"], s.get("query", ""))
                if k not in seen_src:
                    seen_src.add(k)
                    sources.append(s)
        versions = []
        for r in rids:
            w = works[r]
            versions.append({
                "raw_id": r, "type": w.get("type", ""), "type_class": w.get("type_class", ""),
                "venue": w.get("venue", ""), "year": w.get("year"), "ids": w.get("ids", {}),
                "is_stub": bool(w.get("is_stub")),
            })
        merge_ev = []
        for e in events:
            if e["a"] in rids and e["b"] in rids:
                merge_ev.append({"raw_ids": sorted([e["a"], e["b"]]), "reason": e["reason"]})
        flags = []
        if any(r.get("retracted") for r in recs):
            flags.append("retracted")
        if any(r.get("corrections") for r in recs):
            flags.append("corrected")
        if any(ambiguous_raw.get(r) for r in rids):
            flags.append("ambiguous_identity")
        if not ids.get("doi"):
            flags.append("missing_doi")
        if all(r.get("is_stub") for r in recs):
            flags.append("stub_only")
        if len(rids) > 1:
            flags.append("version_variants")
        clusters[cid] = {
            "work_id": cid, "raw_ids": rids, "ids": ids, "primary_id": primary_id,
            "title": title, "authors": authors[:20], "year": year, "year_min": years[0] if years else None,
            "year_max": years[-1] if years else None, "venue": venue, "type": type_,
            "type_class": type_class, "abstract": abstract, "retracted": any(r.get("retracted") for r in recs),
            "corrections": sorted({c for r in recs for c in r.get("corrections", [])}),
            "versions": versions, "sources": sources, "merge_evidence": merge_ev, "flags": flags,
            "is_stub": all(r.get("is_stub") for r in recs),
            "n_sources": len({s["source"] for s in sources}),
        }
    # ambiguity candidate clusters
    for amb in ambiguity_groups:
        for c in amb.get("candidates", []):
            c["work_ids"] = sorted({raw_to_cluster[r] for r in c.get("raw_ids", []) if r in raw_to_cluster})
        for rid in amb.get("unattributed_stubs", []):
            if rid in raw_to_cluster:
                cid = raw_to_cluster[rid]
                if "ambiguous_identity" not in clusters[cid]["flags"]:
                    clusters[cid]["flags"].append("ambiguous_identity")
    out = {
        "n_raw": len(works), "n_clusters": len(clusters),
        "n_merged_clusters": sum(1 for c in clusters.values() if len(c["raw_ids"]) > 1),
        "raw_to_cluster": raw_to_cluster, "clusters": clusters,
        "ambiguities": ambiguity_groups, "merge_log": events,
    }
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    w = Path(a.work)
    raw = L.read_json(w / "raw_works.json")
    if not raw or "works" not in raw:
        print("IDENTITY_ERROR raw_works.json missing — run collect_sources.py first", file=sys.stderr)
        return 2
    out = resolve(raw["works"])
    L.write_json(w / "identity.json", out)
    print("IDENTITY raw=%d clusters=%d merged=%d ambiguities=%d" % (
        out["n_raw"], out["n_clusters"], out["n_merged_clusters"], len(out["ambiguities"])))
    if out["n_clusters"] == 0:
        print("IDENTITY_WARN no works recognised; inspect input schema or add field aliases", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
