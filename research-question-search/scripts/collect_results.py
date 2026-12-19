#!/usr/bin/env python3
"""collect_results.py — collect stored query responses into canonical, deduplicated records.

Scans JSON/JSONL/CSV/TSV under /input (and case.json query inputs). Each record keeps every
provenance hit (file, pointer, database, query_id, query, rank). Duplicate exports (same paper in
multiple queries/databases, preprint + journal version) are merged with merge evidence; records
labelled as input fixtures are kept and marked, never treated as ground truth.

Outputs: work/records.json, work/records_report.json
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import searchlib as L

SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv"}
SKIP_POINTERS = {"/output_contract", "/outputContract", "/contract", "/rubric", "/scoring", "/meta",
                 "/evaluation", "/instructions", "/budget", "/task", "/files", "/resources", "/config"}
QUERY_KEYS = ("query", "query_string", "queryString", "query_text", "search_query", "q")
RESULT_KEYS = ("results", "records", "hits", "items", "papers", "works", "documents", "data")
DB_KEYS = ("database", "db", "source", "engine", "repository", "platform")
CLAIM_KEYS = ("claim", "key_finding", "finding", "findings", "conclusion", "conclusions", "opinion",
              "stance", "finding_direction", "direction", "result")
ID_ORDER = ("doi", "pmid", "arxiv", "openalex", "pmcid", "s2", "corpusid")
NORM = {"doi": L.norm_doi, "pmid": L.norm_pmid, "pmcid": L.norm_pmcid, "arxiv": L.norm_arxiv,
        "openalex": L.norm_openalex, "s2": L.norm_s2, "corpusid": L.norm_corpusid}


def db_name(s: str) -> str:
    t = (s or "").lower()
    for key, name in (("europepmc", "europepmc"), ("europe_pmc", "europepmc"), ("crossref", "crossref"),
                      ("openalex", "openalex"), ("pubmed", "pubmed"), ("semantic", "semanticscholar"),
                      ("arxiv", "arxiv"), ("scopus", "scopus"), ("web", "web")):
        if key in t:
            return name
    return re.sub(r"[^a-z0-9_]+", "_", (s or "unspecified").strip().lower()) or "unspecified"


def is_record(d: dict) -> bool:
    if not isinstance(d, dict) or not d:
        return False
    title = L.extract_title(d)
    ids = L.extract_ids(d)
    authors = L.extract_authors(d)
    year = L.extract_year(d)
    venue = L.extract_venue(d)
    abstract = L.extract_abstract(d)
    claim = any(isinstance(d.get(k), (str, list)) for k in CLAIM_KEYS)
    fixture = L.extract_fixture(d)
    if title and (ids or authors or year or venue or abstract or claim or fixture):
        return True
    if ids and (title or authors or year or abstract or claim):
        return True
    if title and any(k in d for k in ("doi", "DOI", "arxiv", "pmid", "abstract", "study_type", "stance")):
        return True
    return False


def is_annotation(d: dict) -> bool:
    if not isinstance(d, dict) or is_record(d):
        return False
    ids = L.extract_ids(d)
    title = L.extract_title(d)
    has_claim = any(isinstance(d.get(k), str) for k in CLAIM_KEYS)
    return bool(has_claim and (ids or title))


class Collector:
    def __init__(self, input_dir):
        self.input_dir = Path(input_dir)
        self.raw: dict = {}
        self.queries: dict = {}
        self.annotations: list = []
        self.files: list = []
        self.errors: list = []
        self.ptr_cache: dict = {}

    def rel(self, p) -> str:
        try:
            return str(Path(p).resolve().relative_to(self.input_dir.resolve()))
        except Exception:
            return str(p)

    def rid_for(self, relfile: str, ptr: str) -> str:
        key = relfile + "#" + ptr
        if key not in self.ptr_cache:
            self.ptr_cache[key] = "r_" + L.sha256_text(key)[:10]
        return self.ptr_cache[key]

    def _query_results(self, obj: dict):
        q = None
        for k in QUERY_KEYS:
            if isinstance(obj.get(k), str) and obj[k].strip():
                q = obj[k].strip()
                break
        if not q:
            return None
        for rk in RESULT_KEYS:
            v = obj.get(rk)
            if isinstance(v, list):
                return rk, v
            if isinstance(v, dict) and isinstance(v.get("data"), list):
                return rk, v["data"]
        return None

    def _database(self, obj: dict, file: str) -> str:
        for k in DB_KEYS:
            v = obj.get(k)
            if isinstance(v, str) and v.strip() and k != "source":
                return db_name(v)
        for k in ("database", "db", "engine", "source", "repository"):
            v = obj.get(k)
            if isinstance(v, str) and v.strip():
                return db_name(v)
        return db_name(Path(file).stem)

    def _register_query(self, obj: dict, file: str, ptr: str, results_key, results) -> dict:
        qid = ""
        for k in ("query_id", "queryId", "qid", "id", "name"):
            if isinstance(obj.get(k), (str, int)) and str(obj.get(k)).strip():
                qid = str(obj.get(k))
                break
        if not qid:
            qid = "q_" + L.sha256_text(file + "#" + ptr)[:8]
        database = self._database(obj, file)
        key = (file, ptr)
        if key not in self.queries:
            self.queries[key] = {
                "query_id": qid, "query": next(obj[k] for k in QUERY_KEYS if isinstance(obj.get(k), str)
                                               and obj[k].strip()),
                "database": database, "file": file, "pointer": ptr,
                "n_results_reported": len(results), "results_key": results_key,
                "round": obj.get("round") if isinstance(obj.get("round"), (int, str)) else None,
                "purpose": obj.get("purpose") or obj.get("intent") or "",
            }
        return self.queries[key]

    def add_record(self, raw_id: str, rec: dict, file: str, ptr: str, ctx: dict) -> None:
        w = self.raw.get(raw_id)
        if w is None:
            w = {"raw_id": raw_id, "ids": {}, "title": "", "authors": [], "year": None, "venue": "",
                 "type": "", "study_type": "", "abstract": "", "keywords": [], "claims": [],
                 "stances": [], "fields": {}, "retracted": False, "fixture": False,
                 "fixture_notes": [], "sources": []}
            self.raw[raw_id] = w
        ids = L.extract_ids(rec)
        for k, v in ids.items():
            if v and k not in w["ids"]:
                w["ids"][k] = v
        if not w["title"]:
            t = L.extract_title(rec)
            if t:
                w["title"] = " ".join(t.split())
        if not w["authors"]:
            a = L.extract_authors(rec)
            if a:
                w["authors"] = a
        if not w["year"]:
            y = L.extract_year(rec)
            if y:
                w["year"] = y
        if not w["venue"]:
            v = L.extract_venue(rec)
            if v:
                w["venue"] = v
        if not w["type"]:
            w["type"] = L.extract_type(rec)
        if not w["study_type"]:
            st = L.extract_study_type(rec)
            if st:
                w["study_type"] = st
        ab = L.extract_abstract(rec)
        if ab and len(ab) > len(w["abstract"]):
            w["abstract"] = ab
        for kw in L.extract_keywords(rec):
            if kw not in w["keywords"]:
                w["keywords"].append(kw)
        claim = L.extract_claim(rec)
        if claim:
            w["claims"].append({"text": claim, "source": ctx.get("query_id", "") or file,
                                "file": file, "pointer": ptr})
        sc, stext, ssrc = L.extract_stance(rec)
        explicit = any(isinstance(rec.get(k), str) and rec.get(k).strip() for k in
                       ("stance", "finding_direction", "direction", "opinion", "conclusion", "result"))
        if explicit:
            w["stances"].append({"class": sc, "text": stext, "field": ssrc, "explicit": True,
                                 "file": file, "pointer": ptr})
        elif claim and not any(x.get("explicit") for x in w["stances"]):
            w["stances"].append({"class": sc, "text": stext, "field": ssrc, "explicit": False,
                                 "file": file, "pointer": ptr})
        for fk in ("population", "intervention", "exposure", "outcome", "primary_outcome", "comparison",
                   "sample_size", "n", "year_from", "year_to", "keywords", "mesh_terms", "registration"):
            if fk in rec and fk not in w["fields"]:
                v = rec.get(fk)
                if isinstance(v, (str, int, float, list)):
                    w["fields"][fk] = v
        if L.is_retracted(rec):
            w["retracted"] = True
        if L.extract_fixture(rec):
            w["fixture"] = True
            note = L.fixture_note(rec)
            if note and note not in w["fixture_notes"]:
                w["fixture_notes"].append(note)
        item = {"file": file, "pointer": ptr, "database": ctx.get("database", ""),
                "query_id": ctx.get("query_id", ""), "query": ctx.get("query", ""),
                "rank": ctx.get("rank")}
        if not any(s["file"] == item["file"] and s["pointer"] == item["pointer"] and
                   s["query_id"] == item["query_id"] for s in w["sources"]):
            w["sources"].append(item)

    def walk(self, obj, file: str, ptr: str, ctx: dict) -> None:
        if isinstance(obj, dict):
            if ptr not in SKIP_POINTERS:
                qr = self._query_results(obj)
                if qr is not None and not is_record(obj):
                    rk, results = qr
                    qinfo = self._register_query(obj, file, ptr, rk, results)
                    ctx2 = dict(ctx)
                    ctx2.update({"query_id": qinfo["query_id"], "query": qinfo["query"],
                                 "database": qinfo["database"]})
                    rptr = ptr + "/" + L.pointer_escape(rk)
                    for i, r in enumerate(results):
                        ctxr = dict(ctx2)
                        ctxr["rank"] = i + 1
                        self.walk(r, file, rptr + "/" + str(i), ctxr)
                    for k, v in obj.items():
                        if k == rk:
                            continue
                        self.walk(v, file, ptr + "/" + L.pointer_escape(k), ctx2)
                    return
                if is_record(obj):
                    rid = self.rid_for(file, ptr)
                    self.add_record(rid, obj, file, ptr, ctx)
                elif is_annotation(obj):
                    ids = L.extract_ids(obj)
                    self.annotations.append({
                        "ids": ids, "title": L.extract_title(obj), "file": file, "pointer": ptr,
                        "claim": L.extract_claim(obj), "stance": L.extract_stance(obj)[0],
                        "stance_text": L.extract_stance(obj)[1], "query_id": ctx.get("query_id", ""),
                        "database": ctx.get("database", ""),
                    })
            for k, v in obj.items():
                self.walk(v, file, ptr + "/" + L.pointer_escape(k), ctx)
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                self.walk(v, file, ptr + "/" + str(i), ctx)

    def scan(self) -> None:
        if not self.input_dir.exists():
            self.errors.append({"error": "input dir missing"})
            return
        for p in sorted(self.input_dir.rglob("*")):
            if not p.is_file() or any(part in SKIP_DIRS for part in p.parts):
                continue
            ext = p.suffix.lower()
            if ext not in (".json", ".jsonl", ".ndjson", ".csv", ".tsv"):
                continue
            if p.stat().st_size > 30 * 1024 * 1024:
                continue
            rel = self.rel(p)
            bw, bq = len(self.raw), len(self.queries)
            rec = {"file": rel, "kind": ext.lstrip("."), "sha256": L.sha256_file(p),
                   "bytes": p.stat().st_size}
            try:
                if ext == ".json":
                    data = json.loads(p.read_text(encoding="utf-8", errors="replace"))
                    self.walk(data, rel, "", {"database": db_name(p.stem)})
                elif ext in (".jsonl", ".ndjson"):
                    for n, line in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines()):
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            obj = json.loads(line)
                        except Exception:
                            continue
                        self.walk(obj, rel, "line:" + str(n), {"database": db_name(p.stem)})
                else:
                    with open(p, "r", newline="", encoding="utf-8-sig", errors="replace") as f:
                        reader = csv.DictReader(f, delimiter=("\t" if ext == ".tsv" else ","))
                        rec["columns"] = list(reader.fieldnames or [])[:30]
                        for n, row in enumerate(reader):
                            self.walk(dict(row), rel, "row:" + str(n), {"database": db_name(p.stem)})
            except Exception as ex:  # noqa: BLE001
                rec["error"] = str(ex)[:200]
                self.errors.append({"file": rel, "error": str(ex)[:200]})
            rec["records_added"] = len(self.raw) - bw
            rec["queries_added"] = len(self.queries) - bq
            self.files.append(rec)

    # ------------------------------------------------------------ dedup / merge
    def merge(self) -> dict:
        uf = {k: k for k in self.raw}

        def find(x):
            while uf[x] != x:
                uf[x] = uf[uf[x]]
                x = uf[x]
            return x

        def union(a, b):
            ra, rb = find(a), find(b)
            if ra == rb:
                return False
            uf[max(ra, rb)] = min(ra, rb)
            return True

        events = []
        keymap = {}
        for rid, w in self.raw.items():
            for kind, val in w["ids"].items():
                key = kind + ":" + val
                if key in keymap and keymap[key] != rid:
                    if union(rid, keymap[key]):
                        events.append({"a": rid, "b": keymap[key], "reason": "shared strong identifier " + key})
                else:
                    keymap[key] = rid
        groups = {}
        for rid, w in self.raw.items():
            tk = L.title_core(w["title"])
            if tk:
                groups.setdefault(tk, []).append(rid)
        ambiguities = []
        for tk, rids in groups.items():
            if len(rids) < 2:
                continue
            by_sn = {}
            unknown = []
            for r in rids:
                sn = L.first_author_surname(self.raw[r])
                (by_sn.setdefault(sn, []) if sn else unknown).append(r)
            for sn, srids in by_sn.items():
                srids = sorted(srids, key=lambda r: (-(self.raw[r].get("year") or 0), r))
                for i in range(len(srids)):
                    for j in range(i + 1, len(srids)):
                        a, b = srids[i], srids[j]
                        ya, yb = self.raw[a].get("year"), self.raw[b].get("year")
                        if ya and yb and abs(int(ya) - int(yb)) > 2:
                            continue
                        if union(a, b):
                            events.append({"a": a, "b": b, "reason": "same title core + first author '%s' + "
                                            "compatible years (%s/%s)" % (sn, ya, yb)})
            if len(by_sn) == 1 and unknown:
                anchor = next(iter(by_sn.values()))[0]
                for r in unknown:
                    if union(r, anchor):
                        events.append({"a": r, "b": anchor, "reason": "title-only duplicate export (no author/year)"})
            elif len(by_sn) == 0 and len(unknown) > 1:
                for i in range(1, len(unknown)):
                    if union(unknown[0], unknown[i]):
                        events.append({"a": unknown[0], "b": unknown[i], "reason": "same title without author fields"})
            elif len(by_sn) > 1:
                ambiguities.append({
                    "title": self.raw[rids[0]]["title"], "title_core_key": tk,
                    "reason": "same title, different first author", "action": "kept separate",
                    "candidates": [{"raw_ids": sorted(v), "authors": self.raw[v[0]].get("authors", [])[:2],
                                    "year": self.raw[v[0]].get("year")} for v in by_sn.values()],
                })
        members = {}
        for rid in self.raw:
            members.setdefault(find(rid), []).append(rid)
        records = {}
        rid_map = {}
        duplicates = []
        for root, rids in sorted(members.items()):
            rids = sorted(rids)
            rec_id = "rec_" + L.sha256_text(",".join(rids))[:10]
            for r in rids:
                rid_map[r] = rec_id
            recs = [self.raw[r] for r in rids]
            rep = max(recs, key=lambda w: (
                100 if w["title"] and (w["abstract"] or w["year"]) else 0,
                1 if w["title"] else 0, len(w["abstract"]) > 0, len(w["authors"]) > 0,
                0 if (w.get("type") or "").lower() in ("preprint", "posted-content") or "arxiv" in (w.get("venue") or "").lower() else 1,
                1 if w["year"] else 0, len(w["ids"]), len(w["sources"]), -len(w["raw_id"])))
            ids = {}
            for r in [rep["raw_id"]] + [x for x in rids if x != rep["raw_id"]]:
                for k, v in self.raw[r]["ids"].items():
                    if v and v not in ids.setdefault(k, []):
                        ids[k].append(v)
            ids = {k: sorted(v) for k, v in ids.items()}
            primary = ""
            for k in ID_ORDER:
                if ids.get(k):
                    primary = k + ":" + ids[k][0]
                    break
            if not primary:
                primary = "title:" + L.sha256_text(L.title_core(rep.get("title", "")))[:10]
            years = sorted({int(w["year"]) for w in recs if w.get("year")})
            stances = []
            for w in recs:
                for st in w["stances"]:
                    stances.append(st)
            # prefer explicit stance, else title+abstract stance
            explicit = [s for s in stances if s.get("explicit")]
            chosen_stance = (explicit[0] if explicit else (stances[0] if stances else None))
            if not chosen_stance:
                sc, stext, ssrc = L.extract_stance({"title": rep["title"], "abstract": rep["abstract"]})
                if sc != "unknown":
                    chosen_stance = {"class": sc, "text": stext, "field": ssrc, "explicit": False}
            sample_size, sample_src = None, "none"
            for r in [rep["raw_id"]] + [x for x in rids if x != rep["raw_id"]]:
                ss, ssrc = L.extract_sample_size(self.raw[r])
                if ss:
                    sample_size, sample_src = ss, ssrc
                    break
            fields = {}
            for r in [rep["raw_id"]] + [x for x in rids if x != rep["raw_id"]]:
                for k, v in self.raw[r]["fields"].items():
                    fields.setdefault(k, v)
            study_type = next((self.raw[r]["study_type"] for r in [rep["raw_id"]] + rids if self.raw[r].get("study_type")), "")
            claims = []
            for w in recs:
                for c in w["claims"]:
                    if c["text"] not in [x["text"] for x in claims]:
                        claims.append(c)
            provenance = []
            for w in recs:
                for s in w["sources"]:
                    if not any(p["file"] == s["file"] and p["pointer"] == s["pointer"] and
                               p["query_id"] == s["query_id"] for p in provenance):
                        provenance.append(s)
            merge_ev = [{"raw_ids": sorted([e["a"], e["b"]]), "reason": e["reason"]}
                        for e in events if e["a"] in rids and e["b"] in rids]
            flags = []
            if len(rids) > 1:
                flags.append("duplicate_exports")
            if any(w["retracted"] for w in recs):
                flags.append("retracted")
            if any(w["fixture"] for w in recs):
                flags.append("input_fixture")
            if not rep.get("abstract"):
                flags.append("missing_abstract")
            if not rep.get("year"):
                flags.append("missing_year")
            if not ids.get("doi"):
                flags.append("missing_doi")
            records[rec_id] = {
                "record_id": rec_id, "primary_id": primary, "ids": ids, "title": rep["title"],
                "authors": rep["authors"][:12], "year": rep["year"], "year_min": years[0] if years else None,
                "year_max": years[-1] if years else None, "venue": rep["venue"], "type": rep["type"],
                "study_type": study_type, "study_type_class": L.study_type_class(study_type),
                "study_rank": L.STUDY_RANK.get(L.study_type_class(study_type), 0),
                "abstract": max((w["abstract"] for w in recs), key=len) if recs else "",
                "keywords": sorted({k for w in recs for k in w["keywords"]})[:20],
                "claims": claims, "claim": claims[0]["text"] if claims else "",
                "stance": chosen_stance["class"] if chosen_stance else "unknown",
                "stance_text": chosen_stance.get("text", "")[:400] if chosen_stance else "",
                "stance_source": chosen_stance.get("field", "") if chosen_stance else "",
                "stance_explicit": bool(chosen_stance.get("explicit")) if chosen_stance else False,
                "sample_size": sample_size, "sample_size_source": sample_src,
                "fields": {k: fields[k] for k in list(fields)[:12]},
                "population": str(fields.get("population") or ""), "outcome": str(fields.get("outcome") or ""),
                "retracted": any(w["retracted"] for w in recs),
                "fixture": any(w["fixture"] for w in recs),
                "fixture_notes": sorted({n for w in recs for n in w["fixture_notes"]}),
                "raw_ids": rids, "merge_evidence": merge_ev, "flags": flags,
                "provenance": provenance,
                "query_ids": sorted({p["query_id"] for p in provenance if p.get("query_id")}),
                "databases": sorted({p["database"] for p in provenance if p.get("database")}),
                "best_rank": min([p["rank"] for p in provenance if isinstance(p.get("rank"), int)] or [0]) or None,
                "n_hits": len(provenance),
            }
            if len(rids) > 1:
                duplicates.append({"record_id": rec_id, "primary_id": primary, "title": rep["title"],
                                   "n_raw": len(rids), "raw_ids": rids, "merge_evidence": merge_ev,
                                   "hits": [{"file": p["file"], "pointer": p["pointer"],
                                             "query_id": p["query_id"], "database": p["database"],
                                             "rank": p["rank"]} for p in provenance]})
        # attach annotations to records
        idx = {}
        for rid, r in records.items():
            for kind, vals in r["ids"].items():
                for v in vals:
                    idx[kind + ":" + v] = rid
            tk = L.title_core(r["title"])
            if tk:
                idx["title:" + tk] = rid
        unmatched = []
        for ann in self.annotations:
            target = None
            for kind, v in ann["ids"].items():
                target = idx.get(kind + ":" + v)
                if target:
                    break
            if not target and ann.get("title"):
                target = idx.get("title:" + L.title_core(ann["title"]))
            if target:
                records[target].setdefault("annotations", []).append(ann)
                if ann.get("stance") and records[target]["stance"] == "unknown":
                    records[target]["stance"] = ann["stance"]
                    records[target]["stance_text"] = ann.get("stance_text", "")[:400]
            else:
                unmatched.append(ann)
        counts = {
            "raw_records": len(self.raw), "unique_records": len(records),
            "duplicate_clusters": len(duplicates), "duplicate_hits": sum(d["n_raw"] for d in duplicates),
            "queries": len(self.queries), "annotations": len(self.annotations),
            "unmatched_annotations": len(unmatched),
            "fixture_records": sum(1 for r in records.values() if r["fixture"]),
            "retracted_records": sum(1 for r in records.values() if r["retracted"]),
            "files_scanned": len(self.files),
        }
        return {"records": records, "queries": list(self.queries.values()), "duplicates": duplicates,
                "ambiguities": ambiguities, "annotations": self.annotations,
                "unmatched_annotations": unmatched, "counts": counts, "files": self.files,
                "errors": self.errors}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    c = Collector(a.input)
    c.scan()
    merged = c.merge()
    w = Path(a.work)
    L.write_json(w / "records.json", merged)
    L.write_json(w / "records_report.json", {
        "counts": merged["counts"], "files": merged["files"], "queries": merged["queries"],
        "duplicates": merged["duplicates"][:50], "ambiguities": merged["ambiguities"],
        "unmatched_annotations": merged["unmatched_annotations"], "errors": merged["errors"],
    })
    cts = merged["counts"]
    print("COLLECT raw_records=%d unique_records=%d duplicate_clusters=%d queries=%d fixtures=%d "
          "retracted=%d annotations=%d unmatched_annotations=%d files=%d" % (
              cts["raw_records"], cts["unique_records"], cts["duplicate_clusters"], cts["queries"],
              cts["fixture_records"], cts["retracted_records"], cts["annotations"],
              cts["unmatched_annotations"], cts["files_scanned"]))
    if merged["errors"]:
        for e in merged["errors"]:
            print("COLLECT_ERROR %s: %s" % (e.get("file", ""), e.get("error", "")))
    if cts["unique_records"] == 0:
        print("COLLECT_WARN no records recognised; inspect /input schema or case query inputs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
