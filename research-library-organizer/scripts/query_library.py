#!/usr/bin/env python3
"""Answer library searches/questions against the final manifest/index.

Supports: DOI lookup, duplicate questions, which file is the published/preprint version,
supplements, quarantine/unreadable/missing metadata, alias resolution, type/tag/author/year
searches and general keyword search. Deterministic, no network.

Usage: query_library.py --work W --output O [--query "..."]* ; writes <output>/search_results.json
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from srclib import jdump, jload, normalize_numbers

DOI_RX = re.compile(r"10\.\d{4,9}/[-._;()/:A-Za-z0-9<>]+")
YEAR_RX = re.compile(r"\b(19[5-9]\d|20\d{2})\b")
STOP = set("""the a an of in on at to for from by with and or is are was were be been this that which what who
where when how do does did can could should would will may might list all files file show find me please any
about for of question questions which one version versions""".split())


def toks(s):
    return [w for w in re.findall(r"[A-Za-z][A-Za-z\-']{1,}|[\u4e00-\u9fff]{2,}|\d{4}|10\.\d{4,9}/\S+", normalize_numbers(s or "").lower())
            if w not in STOP]


def score_record(qt, r):
    fields = {
        "title": (r.get("title") or ""), "authors": " ".join(r.get("authors") or []),
        "venue": r.get("venue") or "", "tags": " ".join(r.get("tags") or []),
        "keywords": " ".join(r.get("keywords") or []), "doi": r.get("doi") or "",
        "arxiv": r.get("arxiv_id") or "", "year": str(r.get("year") or ""),
        "type": r.get("doc_type") or "", "version": r.get("version") or "",
        "path": r.get("final_path") or "",
    }
    weights = {"title": 4.0, "authors": 3.0, "tags": 2.5, "keywords": 2.5, "venue": 2.0, "doi": 6.0,
               "arxiv": 6.0, "year": 2.0, "type": 1.5, "version": 1.0, "path": 1.5}
    score, matched = 0.0, []
    for f, text in fields.items():
        low = normalize_numbers(text.lower())
        ftoks = set(toks(text))
        for t in qt:
            if t in ftoks or (len(t) > 3 and t in low):
                score += weights[f]
                matched.append(f)
    return score, sorted(set(matched))


def brief_match(r):
    parts = [r.get("file_id", ""), r.get("final_path", ""), r.get("title") or "", r.get("doi") or "",
             " ".join(r.get("authors") or []), " ".join(r.get("aliases") or [])]
    return " ".join(parts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    ap.add_argument("--query", action="append", default=[])
    a = ap.parse_args()
    work, out = Path(a.work), Path(a.output)
    out.mkdir(parents=True, exist_ok=True)
    brief = jload(work / "brief.json", {}) or {}
    plan = jload(work / "plan.json", {}) or {}
    index = jload(work / "index.json", {}) or {}
    manifest = (jload(work / "manifest.json", {}) or {}).get("records", [])
    queries = list(a.query)
    if not queries:
        queries = list((brief.get("rules") or {}).get("queries") or [])
    records = index.get("records", [])
    aliases = index.get("aliases", {}) or {}
    relations = index.get("relations", []) or []
    fams = plan.get("version_families", []) or []
    by_id = {r["file_id"]: r for r in records}

    def slim(r, score=None):
        d = {k: r.get(k) for k in ("file_id", "final_path", "original_path", "title", "authors", "year",
                                   "venue", "doi", "doc_type", "version", "status", "tags", "sha256",
                                   "role_final", "duplicate_of", "family_id", "aliases")}
        if score is not None:
            d["score"] = round(score, 2)
        return d

    def family_for_query(q, qt):
        best, best_sc = None, 0
        for fam in fams:
            text = " ".join([fam.get("title") or "", fam.get("doi") or "",
                             " ".join(m.get("original_path", "") for m in fam.get("members", [])),
                             " ".join(m.get("file_id", "") for m in fam.get("members", []))]).lower()
            sc = sum(1 for t in qt if t in text)
            if sc > best_sc:
                best, best_sc = fam, sc
        return best if best_sc >= 1 else None

    results = []
    for q in queries:
        q = str(q)
        ql = q.lower()
        qt = toks(q)
        ans = None
        matches, intent, evidence = [], "", []
        dm = DOI_RX.search(q)
        if dm:
            doi = dm.group(0).rstrip(".,;:)]}")
            intent = "doi_lookup"
            matches = [slim(r) for r in records if (r.get("doi") or "").lower() == doi.lower()]
            if matches:
                ans = f"Found {len(matches)} file(s) with DOI {doi}: " + "; ".join(f"{m['file_id']} -> {m['final_path']} ({m['version']})" for m in matches)
                fams_hit = {m.get("family_id") for m in matches if m.get("family_id")}
                for fam in fams:
                    if fam["family_id"] in fams_hit:
                        evidence.append({"type": "version_family", "family_id": fam["family_id"],
                                         "canonical": fam["canonical_file_id"], "members": fam["members"]})
            else:
                ans = f"No file in the library has DOI {doi} (searched {len(records)} records)."
        elif re.search(r"duplicate|重复|dedup|copy|副本", ql):
            intent = "duplicates"
            dups = [r for r in records if r.get("duplicate_of") or r.get("role_final") == "archived_duplicate"]
            matches = [slim(r) for r in dups]
            groups = plan.get("duplicate_groups", [])
            ans = (f"{len(dups)} duplicate file(s) archived; {len(groups)} duplicate group(s): "
                   + "; ".join(f"{g['canonical_file_id']} <- {', '.join(g['duplicates'])} (sha256 match)" for g in groups)
                   if dups else "No exact duplicates found in the library.")
            evidence = [{"type": "duplicate_group", **g} for g in groups]
        elif re.search(r"published|journal version|正式版|发表版|final version|which.*version|which.*file.*(published|最终)", ql) or (
                re.search(r"\bversion\b", ql) and re.search(r"preprint|published|which|哪个", ql)):
            intent = "version_query"
            fam = family_for_query(q, qt)
            if fam:
                canon = by_id.get(fam["canonical_file_id"])
                matches = [slim(by_id[m["file_id"]]) for m in fam["members"] if m["file_id"] in by_id]
                others = [m for m in fam["members"] if m["file_id"] != fam["canonical_file_id"]]
                ans = (f"Canonical ({by_id.get(fam['canonical_file_id'], {}).get('version')}) is {fam['canonical_file_id']} "
                       f"-> {canon['final_path'] if canon else '?'}; other versions: "
                       + (", ".join(f"{m['file_id']} ({m['version']})" for m in others) or "none")
                       + ("; supplements: " + ", ".join(fam.get("supplements", [])) if fam.get("supplements") else ""))
                evidence = [{"type": "version_family", "family_id": fam["family_id"], "canonical": fam["canonical_file_id"],
                             "members": fam["members"], "relations": fam.get("relations", [])}]
            else:
                ans = "Could not identify which work the version question refers to; list a title/author/DOI/file id."
        elif re.search(r"supplement|supplementary|补充材料|附录|supporting", ql):
            intent = "supplements"
            supps = [r for r in records if r.get("role_final") == "supplement" or r.get("doc_type") == "supplement"]
            if re.search(r"for|of|to|哪|parent|belong|对应", ql):
                fam = family_for_query(q, qt)
                if fam:
                    ids = set(fam.get("supplements", []))
                    supps = [r for r in supps if r["file_id"] in ids]
            matches = [slim(r) for r in supps]
            rels = [rel for rel in relations if rel["type"] == "supplement_to"]
            ans = (f"{len(supps)} supplement file(s): " + "; ".join(f"{m['file_id']} -> {m['final_path']}" for m in matches)
                   if supps else "No supplement files found for that query.")
            evidence = [{"type": "relation", **rel} for rel in rels[:10]]
        elif re.search(r"quarantine|unreadable|scanned|encrypted|corrupt|无法读取|扫描|恢复|recover|missing metadata|缺.*元数据|missing field", ql):
            intent = "recovery_status"
            bad = [r for r in records if r.get("status") not in {"ok", None} or r.get("role_final") == "quarantined"]
            matches = [slim(r) for r in bad]
            ans = (f"{len(bad)} file(s) quarantined/unreadable: " + "; ".join(
                f"{m['file_id']} ({m['status']}, path={m['final_path']})" for m in bad)
                if bad else "All files have readable text/metadata; nothing is quarantined.")
            evidence = [{"type": "recovery", "records": [{"file_id": m["file_id"], "status": m["status"]} for m in matches]}]
        elif re.search(r"alias|别名|old name|旧名|原名", ql):
            intent = "alias_lookup"
            hit = None
            for al, fid in aliases.items():
                if al.lower() in ql or (len(al) > 3 and al.lower().replace("_", " ") in ql.replace("_", " ")):
                    hit = (al, fid)
                    break
            if hit:
                r = by_id.get(hit[1])
                matches = [slim(r)] if r else []
                ans = f"Alias '{hit[0]}' resolves to {hit[1]} -> {r['final_path'] if r else '?'}"
                evidence = [{"type": "alias", "alias": hit[0], "file_id": hit[1]}]
            else:
                ans = "No alias matched; known aliases: " + ", ".join(sorted(aliases)[:20])
        elif re.search(r"\ball files\b|\blist\b|清单|多少|how many|show.*library|all documents", ql) and not qt:
            intent = "list"
            matches = [slim(r) for r in records]
            ans = f"{len(records)} files in the library: " + "; ".join(f"{m['file_id']}->{m['final_path']}" for m in matches[:20])
        else:
            intent = "search"
            scored = []
            for r in records:
                sc, matched = score_record(qt, r)
                if sc > 0:
                    scored.append((sc, matched, r))
            scored.sort(key=lambda x: (-x[0], x[2]["file_id"]))
            matches = [slim(r, sc) for sc, _, r in scored[:6]]
            if matches:
                ans = f"{len(matches)} matching file(s): " + "; ".join(
                    f"{m['file_id']} ({m['title'] or 'no title'}, {m['year']}, {m['version']})" for m in matches)
                evidence = [{"type": "lexical_match", "query_terms": qt,
                             "matches": [{"file_id": m["file_id"], "score": m["score"]} for m in matches]}]
            else:
                ans = "No library file matches the query terms; no metadata was invented. Try listing all files or a DOI/author/title."
        results.append({"query": q, "intent": intent, "answer": ans,
                        "matches": matches, "evidence": evidence})
    payload = {"n_queries": len(results), "queries": results,
               "index": {"n_records": len(records), "n_aliases": len(aliases), "n_relations": len(relations)},
               "note": "Answers are computed from the final manifest/index only; no network or invented metadata."}
    jdump(work / "search_results.json", payload)
    jdump(out / "search_results.json", payload)
    print(f"QUERIES {len(results)}")
    for r in results:
        print(f"  [{r['intent']}] {r['query'][:80]} -> {r['answer'][:160]}")
    print("WROTE", out / "search_results.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
