#!/usr/bin/env python3
"""collect_sources.py — scan /input for stored bibliographic snapshots and build the raw layer.

Recognised inputs (any mix, any schema that uses conventional field names):
  * work records: title / DOI / arXiv / PMID / OpenAlex / authors / year / venue / type
  * reference lists inside a work (references, reference_list, referenced_works, ...)
  * citing lists inside a work (cited_by, citations, citing_works, ...)
  * explicit citation-edge records (citing/cited, source_id/target_id, citing_doi/cited_doi, ...)
  * CSV/TSV/JSONL/JSON exports, with optional query wrappers (query + results/records list)

Undirected link fields (related / similar / links / neighbors) are recorded but never used as
directed citation edges. Outputs: work/raw_works.json, work/raw_edges.json, work/collect_report.json
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import citationlib as L

REF_FIELDS = {
    "references", "reference", "cited_reference", "reference_list", "referenced_works",
    "referencedworks", "referencelist", "outgoing_references", "reference_ids", "out_references",
    "outreferences",
}
REF_SINGLE = {"reference", "cited_reference"}
CITED_BY_FIELDS = {
    "cited_by", "citedby", "cited_by_records", "cited_by_works", "cited_by_ids",
    "citing_works", "citingworks", "incoming_citations", "citations", "is_referenced_by",
    "isreferencedby", "citing_papers",
}
UNKNOWN_LINK_FIELDS = {
    "related", "related_works", "related_papers", "similar", "similar_works", "links",
    "linked_works", "neighbors", "neighbours", "connections", "recommendations", "related_dois",
}
STRICT_SRC = {
    "citing", "citing_id", "citing_doi", "citing_title", "citing_work", "citing_paper",
    "source_work", "from_work", "from_id", "source_id", "from", "citing_key", "source_key",
}
STRICT_TGT = {
    "cited", "cited_id", "cited_doi", "cited_title", "cited_work", "cited_paper", "target_work",
    "to_work", "to_id", "target_id", "to", "reference_id", "referenced_work", "cited_key",
    "target_key",
}
UNKNOWN_DIRECTION_HINTS = {"unknown", "undirected", "related", "none", "n/a", "na"}
SKIP_WORK_POINTERS = {
    "/output_contract", "/outputContract", "/contract", "/rubric", "/scoring", "/meta",
    "/evaluation", "/instructions", "/budget", "/task", "/files", "/resources", "/config",
    "/schema", "/data_dictionary",
}
QUERY_KEYS = ("query", "query_text", "query_string", "search_query", "queryString", "q")
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv"}


def source_name(s: str) -> str:
    t = (s or "").lower()
    if "europepmc" in t or "europe_pmc" in t or "europe pmc" in t or "epmc" in t or "europe-pmc" in t:
        return "EuropePMC"
    if "crossref" in t:
        return "Crossref"
    if "openalex" in t:
        return "OpenAlex"
    if "pubmed" in t:
        return "PubMed"
    if "semantic" in t or t == "s2" or "s2_" in t:
        return "SemanticScholar"
    if "arxiv" in t:
        return "arXiv"
    if "publisher" in t:
        return "Publisher"
    return (s or "unknown").strip() or "unknown"


class Collector:
    def __init__(self, input_dir):
        self.input_dir = Path(input_dir)
        self.works: dict = {}
        self.edges: dict = {}
        self.unknown: list = []
        self.report = {"files": [], "queries": [], "errors": []}
        self.ptr_cache: dict = {}

    # ------------------------------------------------------------ ids
    def rel(self, p) -> str:
        try:
            return str(Path(p).resolve().relative_to(self.input_dir.resolve()))
        except Exception:
            return str(p)

    def wid_for(self, relfile: str, ptr: str) -> str:
        key = relfile + "#" + ptr
        if key not in self.ptr_cache:
            self.ptr_cache[key] = "r_" + L.sha256_text(key)[:10]
        return self.ptr_cache[key]

    def _blank(self, raw_id: str) -> dict:
        return {
            "raw_id": raw_id, "ids": {}, "title": "", "authors": [], "year": None, "venue": "",
            "type": "", "type_class": "", "abstract": "", "retracted": False, "corrections": [],
            "is_stub": True, "sources": [],
        }

    def stub(self, kind: str, value: str, file: str, ptr: str, ctx: dict) -> str:
        key = kind + ":" + value
        sid = "s_" + L.sha256_text(key)[:10]
        w = self.works.get(sid)
        if w is None:
            w = self._blank(sid)
            if kind == "title":
                w["title"] = value.strip()
            else:
                w["ids"][kind] = value
            w["is_stub"] = True
            self.works[sid] = w
            self._add_source(w, file, ptr, ctx)
        return sid

    # ------------------------------------------------------------ work accumulation
    def _add_source(self, w: dict, file: str, ptr: str, ctx: dict) -> None:
        src = ctx.get("source") or source_name(Path(file).stem)
        item = {"file": file, "pointer": ptr, "source": src, "query": ctx.get("query", ""),
                "query_id": ctx.get("query_id", "")}
        for s in w["sources"]:
            if s["file"] == file and s["pointer"] == ptr and s["query"] == item["query"]:
                return
        w["sources"].append(item)

    def add_work(self, raw_id: str, rec: dict, file: str, ptr: str, ctx: dict) -> None:
        w = self.works.get(raw_id)
        if w is None:
            w = self._blank(raw_id)
            self.works[raw_id] = w
        ids = L.extract_ids(rec)
        for k, v in ids.items():
            if v and k not in w["ids"]:
                w["ids"][k] = v
        title = L.extract_title(rec)
        if title and not w["title"]:
            w["title"] = " ".join(title.split())
        authors = L.extract_authors(rec)
        if authors and not w["authors"]:
            w["authors"] = authors
        year = L.extract_year(rec)
        if year and not w["year"]:
            w["year"] = year
        venue = L.extract_venue(rec)
        if venue and not w["venue"]:
            w["venue"] = venue
        typ = L.extract_type(rec)
        if typ and not w["type"]:
            w["type"] = typ
            w["type_class"] = L.type_class(typ)
        abstract = L.extract_abstract(rec)
        if abstract and not w["abstract"]:
            w["abstract"] = abstract
        if L.is_retracted(rec):
            w["retracted"] = True
        for c in L.extract_corrections(rec):
            if c not in w["corrections"]:
                w["corrections"].append(c)
        w["is_stub"] = not (
            (w["title"] and (w["authors"] or w["year"] or w["venue"])) or w["abstract"]
            or (w["title"] and w["type"])
        )
        self._add_source(w, file, ptr, ctx)

    # ------------------------------------------------------------ references / edges
    def entry_ref(self, item, child_ptr: str, ctx: dict, file: str):
        if isinstance(item, str):
            parsed = L.parse_ref_string(item)
            if not parsed:
                return None
            return self.stub(parsed[0], parsed[1], file, child_ptr, ctx)
        if isinstance(item, dict):
            inner, suf = L.unwrap_work(item)
            if inner is not None:
                ptr2 = child_ptr + suf
                wid = self.wid_for(file, ptr2)
                self.add_work(wid, inner, file, ptr2, ctx)
                return wid
            if L.looks_like_work(item):
                wid = self.wid_for(file, child_ptr)
                self.add_work(wid, item, file, child_ptr, ctx)
                return wid
            ids = L.extract_ids(item)
            if ids:
                kind = next(k for k in ("doi", "pmid", "pmcid", "arxiv", "openalex", "s2", "corpusid") if k in ids)
                return self.stub(kind, ids[kind], file, child_ptr, ctx)
            title = L.extract_title(item)
            if title:
                return self.stub("title", title, file, child_ptr, ctx)
            return None
        return None

    def add_edge(self, citing: str, cited: str, file: str, ptr: str, ctx: dict, hint: str = "") -> None:
        if not citing or not cited or citing == cited:
            return
        e = self.edges.get((citing, cited))
        if e is None:
            e = {"citing": citing, "cited": cited, "relation": "cites", "evidence": []}
            self.edges[(citing, cited)] = e
        ev = {
            "source": ctx.get("source") or source_name(Path(file).stem), "file": file,
            "pointer": ptr, "query": ctx.get("query", ""), "query_id": ctx.get("query_id", ""),
            "semantics": "citing->cited",
        }
        if hint:
            ev["direction_hint"] = hint
        if ev not in e["evidence"]:
            e["evidence"].append(ev)

    @staticmethod
    def _as_list(v, single: bool = False):
        if single:
            return [v] if v is not None else None
        if isinstance(v, list):
            return v
        if isinstance(v, dict):
            for k in ("data", "results", "items", "records", "works", "nodes", "entries", "references"):
                x = v.get(k)
                if isinstance(x, list):
                    return x
        return None

    def process_rels(self, raw_id: str, rec: dict, file: str, ptr: str, ctx: dict) -> None:
        for k, v in rec.items():
            lk = k.lower()
            base = ptr + "/" + L.pointer_escape(k)
            if lk in REF_FIELDS:
                if isinstance(v, str):
                    items = [v]
                else:
                    items = self._as_list(v)
                if items is None:
                    continue
                for i, it in enumerate(items):
                    cptr = base if isinstance(v, str) else base + "/" + str(i)
                    tgt = self.entry_ref(it, cptr, ctx, file)
                    if tgt:
                        self.add_edge(raw_id, tgt, file, cptr, ctx)
            elif lk in CITED_BY_FIELDS:
                items = self._as_list(v)
                if items is None:
                    continue
                for i, it in enumerate(items):
                    cptr = base + "/" + str(i)
                    src = self.entry_ref(it, cptr, ctx, file)
                    if src:
                        self.add_edge(src, raw_id, file, cptr, ctx)
            elif lk in UNKNOWN_LINK_FIELDS:
                items = self._as_list(v)
                if items is None:
                    continue
                for i, it in enumerate(items):
                    cptr = base + "/" + str(i)
                    other = self.entry_ref(it, cptr, ctx, file)
                    if other and other != raw_id:
                        self.unknown.append({
                            "kind": "undirected-link", "field": k, "work": raw_id, "other": other,
                            "file": file, "pointer": cptr, "source": ctx.get("source", ""),
                            "note": "field carries no citation direction; excluded from directed traversal",
                        })

    def _endpoint_ok(self, v) -> bool:
        if isinstance(v, str):
            return len(v.strip()) >= 3
        if isinstance(v, dict):
            return bool(L.looks_like_work(v) or L.extract_title(v) or L.extract_ids(v))
        return False

    def _endpoint_workish(self, v) -> bool:
        if isinstance(v, dict):
            return bool(L.looks_like_work(v) or L.extract_title(v) or L.extract_ids(v))
        if isinstance(v, str):
            return bool(L.detect_id_from_string(v)) or len(v.strip()) >= 12
        return False

    def is_edge_dict(self, obj: dict) -> bool:
        if not isinstance(obj, dict) or L.looks_like_work(obj):
            return False
        low = {k.lower(): k for k in obj}
        sk = next((low[k] for k in STRICT_SRC if k in low), None)
        tk = next((low[k] for k in STRICT_TGT if k in low), None)
        if sk and tk:
            return self._endpoint_ok(obj[sk]) and self._endpoint_ok(obj[tk])
        if "source" in low and "target" in low:
            return self._endpoint_workish(obj[low["source"]]) and self._endpoint_workish(obj[low["target"]])
        return False

    def add_edge_dict(self, obj: dict, file: str, ptr: str, ctx: dict) -> None:
        low = {k.lower(): k for k in obj}
        sk = next((low[k] for k in STRICT_SRC if k in low), None) or low.get("source")
        tk = next((low[k] for k in STRICT_TGT if k in low), None) or low.get("target")
        if not sk or not tk:
            return
        sptr = ptr + "/" + L.pointer_escape(sk)
        tptr = ptr + "/" + L.pointer_escape(tk)
        src = self.entry_ref(obj[sk], sptr, ctx, file)
        tgt = self.entry_ref(obj[tk], tptr, ctx, file)
        if not src or not tgt or src == tgt:
            return
        hint = ""
        for hk in ("direction", "direction_hint", "citation_direction", "dir", "edge_direction"):
            if isinstance(obj.get(hk), str) and obj[hk].strip():
                hint = obj[hk].strip().lower()
                break
        if hint in UNKNOWN_DIRECTION_HINTS:
            self.unknown.append({
                "kind": "undirected-edge-field", "field": sk + "->" + tk, "work": src, "other": tgt,
                "file": file, "pointer": ptr, "source": ctx.get("source", ""),
                "note": "edge record declares no citation direction; excluded from directed traversal",
            })
            return
        if hint in ("cited_by", "cited-by", "reverse", "incoming", "is_cited_by"):
            src, tgt = tgt, src
        self.add_edge(src, tgt, file, ptr, ctx, hint=hint)

    def _ctx_for(self, obj: dict, ctx: dict, file: str, ptr: str) -> dict:
        q = None
        for qk in QUERY_KEYS:
            if isinstance(obj.get(qk), str) and obj[qk].strip():
                q = obj[qk].strip()
                break
        out = ctx
        if q:
            qid = ""
            for k in ("query_id", "queryId", "qid", "id", "name"):
                if isinstance(obj.get(k), (str, int)) and str(obj.get(k)).strip():
                    qid = str(obj.get(k))
                    break
            out = dict(ctx)
            out["query"] = q
            out["query_id"] = qid
            self.report["queries"].append({"file": file, "pointer": ptr, "query": q,
                                           "query_id": qid, "source": ctx.get("source", "")})
        for k in ("source", "database", "source_name", "repository", "db"):
            v = obj.get(k)
            if isinstance(v, str) and any(x in v.lower() for x in (
                    "crossref", "europepmc", "europe pmc", "openalex", "pubmed", "semantic", "arxiv")):
                out = dict(out)
                out["source"] = source_name(v)
                break
        return out

    def walk(self, obj, file: str, ptr: str, ctx: dict) -> None:
        if isinstance(obj, dict):
            ctx2 = self._ctx_for(obj, ctx, file, ptr)
            if ptr not in SKIP_WORK_POINTERS and L.looks_like_work(obj):
                raw_id = self.wid_for(file, ptr)
                self.add_work(raw_id, obj, file, ptr, ctx)
                self.process_rels(raw_id, obj, file, ptr, ctx)
            if self.is_edge_dict(obj):
                self.add_edge_dict(obj, file, ptr, ctx)
            for k, v in obj.items():
                self.walk(v, file, ptr + "/" + L.pointer_escape(k), ctx2)
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                self.walk(v, file, ptr + "/" + str(i), ctx)

    # ------------------------------------------------------------ scan
    def scan(self) -> None:
        if not self.input_dir.exists():
            self.report["errors"].append({"error": "input dir missing", "path": str(self.input_dir)})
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
            base_ctx = {"source": source_name(p.stem)}
            bw, be = len(self.works), len(self.edges)
            rec = {"file": rel, "kind": ext.lstrip("."), "sha256": L.sha256_file(p),
                   "bytes": p.stat().st_size}
            try:
                if ext == ".json":
                    data = json.loads(p.read_text(encoding="utf-8", errors="replace"))
                    self.walk(data, rel, "", base_ctx)
                    rec["top"] = list(data.keys())[:20] if isinstance(data, dict) else ["list", len(data)]
                elif ext in (".jsonl", ".ndjson"):
                    for n, line in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines()):
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            obj = json.loads(line)
                        except Exception:
                            continue
                        self.walk(obj, rel, "line:" + str(n), base_ctx)
                else:
                    with open(p, "r", newline="", encoding="utf-8-sig", errors="replace") as f:
                        reader = csv.DictReader(f, delimiter=("\t" if ext == ".tsv" else ","))
                        rec["columns"] = list(reader.fieldnames or [])[:30]
                        for n, row in enumerate(reader):
                            self.walk(dict(row), rel, "row:" + str(n), base_ctx)
            except Exception as ex:  # noqa: BLE001
                rec["error"] = str(ex)[:200]
                self.report["errors"].append({"file": rel, "error": str(ex)[:200]})
            rec["works_added"] = len(self.works) - bw
            rec["edges_added"] = len(self.edges) - be
            self.report["files"].append(rec)

    def save(self, work_dir) -> dict:
        w = Path(work_dir)
        L.ensure_dir(w)
        L.write_json(w / "raw_works.json", {"works": self.works})
        L.write_json(w / "raw_edges.json", {"edges": list(self.edges.values()),
                                            "unknown_direction_links": self.unknown})
        summary = {
            "counts": {"raw_works": len(self.works), "raw_edges": len(self.edges),
                       "stub_works": sum(1 for x in self.works.values() if x["is_stub"]),
                       "unknown_direction_links": len(self.unknown),
                       "files_scanned": len(self.report["files"]),
                       "queries": len(self.report["queries"])},
            "sources": sorted({s["source"] for x in self.works.values() for s in x["sources"]}),
            "files": self.report["files"], "queries": self.report["queries"],
            "unknown_direction_links": self.unknown[:50], "errors": self.report["errors"],
        }
        L.write_json(w / "collect_report.json", summary)
        return summary


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    c = Collector(a.input)
    c.scan()
    summary = c.save(a.work)
    print("COLLECT works=%d edges=%d stub_works=%d unknown_direction=%d files=%d queries=%d" % (
        summary["counts"]["raw_works"], summary["counts"]["raw_edges"],
        summary["counts"]["stub_works"], summary["counts"]["unknown_direction_links"],
        summary["counts"]["files_scanned"], summary["counts"]["queries"]))
    if summary["errors"]:
        for e in summary["errors"]:
            print("COLLECT_ERROR %s: %s" % (e.get("file", e.get("path", "")), e.get("error", "")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
