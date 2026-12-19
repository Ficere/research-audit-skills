#!/usr/bin/env python3
"""Step 1: ingest the case into questions / queries / raw records / supplied opinions.

Usage:
  python3 scripts/ingest.py --input /input --work /app/work [--text-dir /app/work/extracted]

Reads case.json (and any other JSON/CSV exports next to it) with heuristic extraction:
  * research questions   -> work/questions.json
  * executed queries     -> work/queries.json
  * records / hits       -> work/records_raw.json  (with per-record provenance)
  * supplied opinions    -> work/opinions.json      (fixture-labelled opinions kept unresolved)
  * criteria/facets      -> work/criteria_from_case.json (if present in case.json)
  * full-text PDF/TXT    -> work/fulltext/<file>.txt when extraction succeeds, otherwise
                            an honest extraction_failed record
Nothing is invented: fields absent from the input stay absent. Re-run safe (idempotent).
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (SKILL_NAME, SKILL_VERSION, ensure_dir, find_case_id,  # noqa: E402
                    load_json, norm_arxiv, norm_doi, norm_pmid, norm_ws, read_case,
                    sha256_file, write_json)

RECORD_HINT_KEYS = {"title", "paper_title", "title_en", "abstract", "summary", "doi", "pmid",
                    "arxiv", "arxiv_id", "journal", "venue", "authors", "author", "year",
                    "publication_year", "fulltext", "full_text", "snippet"}
TITLE_KEYS = ["title", "paper_title", "title_en", "name"]
ABSTRACT_KEYS = ["abstract", "summary", "snippet", "description"]
AUTHOR_KEYS = ["authors", "author", "author_names", "creators"]
YEAR_KEYS = ["year", "publication_year", "pub_year", "published", "publication_date", "date"]
VENUE_KEYS = ["venue", "journal", "container_title", "source_title", "publication", "booktitle", "conference"]
DOI_KEYS = ["doi"]
PMID_KEYS = ["pmid", "pubmed_id"]
ARXIV_KEYS = ["arxiv", "arxiv_id", "eprint"]
URL_KEYS = ["url", "link", "href", "landing_page"]
TYPE_KEYS = ["type", "publication_type", "doc_type", "entry_type"]
LANG_KEYS = ["language", "lang"]
FULLTEXT_KEYS = ["fulltext", "full_text", "text", "body", "content"]
RANK_KEYS = ["rank", "position", "order", "hit_rank"]
SCORE_KEYS = ["score", "relevance", "relevance_score", "weight"]
PAPER_ID_KEYS = ["record_id", "id", "paper_id", "work_id", "doc_id", "key", "uid"]
CONTAINER_LIST_KEYS = ["results", "hits", "records", "items", "candidates", "papers", "exports",
                       "documents", "entries", "data"]
QUESTION_KEYS = ["research_question", "research_questions", "questions", "question",
                 "research_questions_fixed", "fixed_questions", "topic_question", "research_topic"]
QUERY_KEYS = ["queries", "query_inputs", "query_plan", "searches", "search_queries",
              "executed_queries", "query_log", "search_log"]
OPINION_KEYS = ["opinions", "conflicting_opinions", "conflict_opinions", "expert_opinions",
                "supplied_opinions", "reviewer_opinions", "conflicting_assessments"]
CRITERIA_KEYS = ["criteria", "inclusion_criteria", "eligibility", "review_criteria", "facets",
                 "term_groups", "pico", "screening_criteria"]
SKIP_FILES = {"case.json", "config.json", "task.md", "readme.md", "data_dictionary.md",
              "package.json", "input_manifest.json", "criteria_from_case.json"}
TEXT_EXTS = {".txt", ".md"}


def _get(d, keys):
    for k in keys:
        if k in d and d[k] not in (None, ""):
            return d[k]
        for kk in d:
            if kk.lower() == k.lower() and d[kk] not in (None, ""):
                return d[kk]
    return None


def _str(v):
    if v is None:
        return ""
    if isinstance(v, str):
        return v.strip()
    if isinstance(v, (list, tuple)):
        return "; ".join(_str(x) for x in v if _str(x))
    if isinstance(v, dict):
        return "; ".join(f"{k}: {_str(x)}" for k, x in v.items())
    return str(v).strip()


def _year(v):
    if v is None:
        return None
    m = re.search(r"(19|20)\d{2}", str(v))
    return int(m.group(0)) if m else None


def is_record_like(d):
    if not isinstance(d, dict):
        return False
    low = {k.lower() for k in d}
    has_title = any(k in low for k in TITLE_KEYS)
    has_other = any(k in low for k in ("abstract", "summary", "doi", "pmid", "arxiv", "arxiv_id",
                                       "journal", "venue", "authors", "author", "year",
                                       "publication_year", "fulltext", "full_text", "snippet"))
    return has_title and has_other


def normalize_record(d, ctx, rid):
    f = {}
    title = _str(_get(d, TITLE_KEYS))
    if title:
        f["title"] = norm_ws(title)
    abstract = _str(_get(d, ABSTRACT_KEYS))
    if abstract:
        f["abstract"] = norm_ws(abstract)
    authors = _get(d, AUTHOR_KEYS)
    if authors:
        f["authors"] = _str(authors)
    year = _year(_get(d, YEAR_KEYS))
    if year:
        f["year"] = year
    venue = _str(_get(d, VENUE_KEYS))
    if venue:
        f["venue"] = venue
    doi = norm_doi(_get(d, DOI_KEYS))
    if doi:
        f["doi"] = doi
    pmid = norm_pmid(_get(d, PMID_KEYS))
    if pmid:
        f["pmid"] = pmid
    arxiv = norm_arxiv(_get(d, ARXIV_KEYS))
    if arxiv:
        f["arxiv"] = arxiv
    url = _str(_get(d, URL_KEYS))
    if url:
        f["url"] = url
    typ = _str(_get(d, TYPE_KEYS))
    if typ:
        f["type"] = typ
    lang = _str(_get(d, LANG_KEYS))
    if lang:
        f["language"] = lang
    fulltext = _str(_get(d, FULLTEXT_KEYS))
    if fulltext:
        f["fulltext"] = fulltext
    return {
        "record_id": rid,
        "provenance": {
            "file": ctx.get("file"), "json_path": ctx.get("path"),
            "database": ctx.get("database"), "query": ctx.get("query"),
            "rank": ctx.get("rank") if ctx.get("rank") is not None else _get(d, RANK_KEYS),
            "hit_score": _get(d, SCORE_KEYS),
        },
        "fields": f,
        "raw_keys": sorted(d.keys()),
    }


class Ingest:
    def __init__(self, input_dir, work_dir):
        self.inp = Path(input_dir)
        self.work = ensure_dir(work_dir)
        self.records = []
        self.questions = []
        self.queries = []
        self.opinions = []
        self.criteria = {}
        self.derived_queries = {}
        self.notes = []
        self.paths_seen = set()

    # ---------------------------------------------------------------- questions
    def add_question(self, key, obj):
        if isinstance(obj, str):
            text = norm_ws(obj)
            if text:
                self.questions.append({"question_id": f"Q{len(self.questions) + 1}", "text": text,
                                       "source": key})
        elif isinstance(obj, dict):
            text = _str(_get(obj, ["text", "question", "research_question", "description", "title", "prompt"]))
            if not text:
                # dict of id -> text / dict
                for k, v in obj.items():
                    if isinstance(v, (str, dict)):
                        self.add_question(f"{key}.{k}", v)
                return
            q = {"question_id": _str(_get(obj, ["question_id", "id", "qid"])) or f"Q{len(self.questions) + 1}",
                 "text": text, "source": key}
            for k in ("facets", "pico", "criteria", "scope", "notes", "subquestions"):
                v = _get(obj, [k])
                if v not in (None, ""):
                    q[k] = v
            self.questions.append(q)
        elif isinstance(obj, list):
            for it in obj:
                self.add_question(key, it)

    # ---------------------------------------------------------------- queries
    def add_query(self, key, obj):
        if isinstance(obj, str):
            self.queries.append({"query_id": f"S{len(self.queries) + 1}", "query": norm_ws(obj),
                                 "database": None, "source": key})
        elif isinstance(obj, dict):
            qstr = _str(_get(obj, ["query", "query_string", "search", "terms", "text", "string"]))
            if not qstr:
                for k, v in obj.items():
                    if isinstance(v, (str, dict, list)):
                        self.add_query(f"{key}.{k}", v)
                return
            self.queries.append({
                "query_id": _str(_get(obj, ["query_id", "id", "sid"])) or f"S{len(self.queries) + 1}",
                "query": norm_ws(qstr),
                "database": _str(_get(obj, ["database", "source", "db", "platform", "api"])) or None,
                "filters": _get(obj, ["filters", "filter", "constraints"]),
                "date_run": _get(obj, ["date_run", "date", "run_date", "executed_at"]),
                "n_results_reported": _get(obj, ["n_results", "hits", "count", "total_results", "num_results"]),
                "notes": _str(_get(obj, ["notes", "note", "comment"])),
                "source": key,
            })
        elif isinstance(obj, list):
            for it in obj:
                self.add_query(key, it)

    # ---------------------------------------------------------------- opinions
    def add_opinions(self, key, obj):
        if isinstance(obj, list):
            for it in obj:
                self.add_opinions(key, it)
        elif isinstance(obj, dict):
            items = None
            for k in ("opinions", "items", "entries", "assessments"):
                if isinstance(obj.get(k), list):
                    items = obj[k]
                    break
            if items is not None:
                for it in items:
                    self.add_opinions(key, it)
                return
            claim = _str(_get(obj, ["opinion", "claim", "stance", "assessment", "judgement", "judgment",
                                    "text", "verdict", "label", "value"]))
            target = _get(obj, ["target", "paper_id", "record_id", "doi", "title", "target_id", "paper"])
            if claim or target:
                blob = json.dumps(obj, ensure_ascii=False).lower()
                fixture = bool(_get(obj, ["is_fixture", "fixture", "synthetic", "is_synthetic"])) or bool(
                    re.search(r"\b(fixture|synthetic|not (the )?ground truth|not expected answer|placeholder)\b", blob))
                self.opinions.append({
                    "opinion_id": _str(_get(obj, ["opinion_id", "id"])) or f"O{len(self.opinions) + 1}",
                    "target": _str(target) if not isinstance(target, dict) else _str(
                        _get(target, ["record_id", "id", "doi", "title", "paper_id"])),
                    "target_ref": target if isinstance(target, dict) else None,
                    "claim": claim,
                    "source": _str(_get(obj, ["source", "expert", "reviewer", "from", "origin", "provider"])) or None,
                    "confidence": _get(obj, ["confidence", "score"]),
                    "input_fixture": fixture,
                    "raw": obj,
                })
        elif isinstance(obj, str):
            self.opinions.append({"opinion_id": f"O{len(self.opinions) + 1}", "target": None,
                                  "claim": norm_ws(obj), "source": None,
                                  "input_fixture": bool(re.search(r"fixture|synthetic", obj, re.I)),
                                  "raw": obj})

    # ---------------------------------------------------------------- walk exports
    def walk(self, obj, ctx, depth=0):
        if depth > 8:
            return
        if isinstance(obj, dict):
            low = {k.lower(): k for k in obj}
            # record container
            for ck in CONTAINER_LIST_KEYS:
                if ck in low and isinstance(obj.get(low[ck]), list):
                    sub_ctx = dict(ctx)
                    for meta_key, meta_target in (("database", "database"), ("source", "database"),
                                                  ("db", "database"), ("query", "query"),
                                                  ("query_string", "query"), ("date_run", "date"),
                                                  ("filters", "filters")):
                        v = obj.get(meta_key)
                        if isinstance(v, (str, int, float)) and v != "":
                            sub_ctx[meta_target] = v
                    for i, item in enumerate(obj[low[ck]]):
                        self._consume_item(item, sub_ctx, depth + 1, rank=i + 1 if is_record_like(item) else None,
                                           path=f"{ctx.get('path', '$')}.{low[ck]}[{i}]")
                    return
            if is_record_like(obj):
                self.records.append(self._new_record(obj, ctx))
                return
            for k, v in obj.items():
                if isinstance(v, (dict, list)):
                    self.walk(v, dict(ctx, path=f"{ctx.get('path', '$')}.{k}"), depth + 1)
        elif isinstance(obj, list):
            for i, item in enumerate(obj):
                if is_record_like(item):
                    self.records.append(self._new_record(item, dict(ctx, rank=ctx.get("rank") or i + 1),
                                                         path=f"{ctx.get('path', '$')}[{i}]"))
                elif isinstance(item, (dict, list)):
                    self.walk(item, dict(ctx, path=f"{ctx.get('path', '$')}[{i}]"), depth + 1)

    def _consume_item(self, item, ctx, depth, rank, path):
        if is_record_like(item):
            self.records.append(self._new_record(item, dict(ctx, rank=ctx.get("rank") or rank), path=path))
        elif isinstance(item, dict):
            # container object inside another container
            self.walk(item, dict(ctx, path=path), depth)
        elif isinstance(item, list):
            self.walk(item, dict(ctx, path=path), depth)

    def _new_record(self, d, ctx, path=None):
        rid = f"R{len(self.records) + 1:03d}"
        rec = normalize_record(d, dict(ctx, path=path or ctx.get("path")), rid)
        # derive a query record from container context when no explicit queries exist
        if ctx.get("query"):
            key = (str(ctx.get("database")), str(ctx.get("query")))
            self.derived_queries[key] = self.derived_queries.get(key, 0) + 1
        return rec

    # ---------------------------------------------------------------- criteria
    def add_criteria(self, key, obj, depth=0):
        if depth > 3:
            return
        if isinstance(obj, dict):
            for k, v in obj.items():
                if k.lower() in CRITERIA_KEYS:
                    self.criteria[k] = v
                else:
                    self.add_criteria(f"{key}.{k}", v, depth + 1)
        elif isinstance(obj, list):
            for it in obj:
                if isinstance(it, dict):
                    self.add_criteria(key, it, depth + 1)

    # ---------------------------------------------------------------- explicit keys
    def explicit(self, obj, path="$", depth=0):
        if depth > 4:
            return
        if isinstance(obj, dict):
            for k, v in obj.items():
                lowk = k.lower()
                if lowk in {q.lower() for q in QUESTION_KEYS}:
                    self.add_question(f"{path}.{k}", v)
                elif lowk in {q.lower() for q in QUERY_KEYS}:
                    self.add_query(f"{path}.{k}", v)
                elif lowk in {q.lower() for q in OPINION_KEYS}:
                    self.add_opinions(f"{path}.{k}", v)
                elif isinstance(v, (dict, list)):
                    self.explicit(v, f"{path}.{k}", depth + 1)
        elif isinstance(obj, list):
            for i, it in enumerate(obj):
                if isinstance(it, (dict, list)):
                    self.explicit(it, f"{path}[{i}]", depth + 1)


def read_csv_rows(path):
    with open(path, encoding="utf-8-sig", errors="replace", newline="") as fh:
        return list(csv.DictReader(fh))


def extract_pdf(path, text_dir):
    """Try pdftotext -> pypdf -> existing sibling/extracted text. Returns (text, method)."""
    stem = path.stem
    existing = text_dir / f"{stem}.txt"
    if existing.exists() and existing.stat().st_size > 0:
        return existing.read_text(encoding="utf-8", errors="replace"), "provided_pre_extracted"
    if shutil.which("pdftotext"):
        out = text_dir / f"{stem}.txt"
        p = subprocess.run(["pdftotext", "-layout", str(path), str(out)], capture_output=True, text=True)
        if p.returncode == 0 and out.exists() and out.stat().st_size > 0:
            return out.read_text(encoding="utf-8", errors="replace"), "pdftotext"
    try:
        from pypdf import PdfReader  # type: ignore
        r = PdfReader(str(path))
        text = "\n".join((pg.extract_text() or "") for pg in r.pages)
        if text.strip():
            (text_dir / f"{stem}.txt").write_text(text, encoding="utf-8")
            return text, "pypdf"
    except Exception:
        pass
    try:
        import fitz  # type: ignore
        doc = fitz.open(str(path))
        text = "\n".join(pg.get_text() for pg in doc)
        if text.strip():
            (text_dir / f"{stem}.txt").write_text(text, encoding="utf-8")
            return text, "pymupdf"
    except Exception:
        pass
    return "", "extraction_failed"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--text-dir", default="")
    a = ap.parse_args()
    work = ensure_dir(a.work)
    text_dir = ensure_dir(a.text_dir or (work / "fulltext"))
    ing = Ingest(a.input, work)
    inp = Path(a.input)

    case, case_path = read_case(inp)
    case_file = Path(case_path).name if case_path else "case.json"
    if isinstance(case, (dict, list)):
        ing.explicit(case, "$")
        ing.add_criteria("$", case)
        ing.walk(case, {"file": case_file, "path": "$", "database": None, "query": None, "rank": None})
    # other JSON data files (exports)
    for p in sorted(inp.rglob("*.json")):
        if p.name.lower() in SKIP_FILES or (case_path and str(p) == case_path):
            continue
        try:
            obj = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            ing.notes.append(f"could not parse JSON file {p.name}")
            continue
        rel = str(p.relative_to(inp)).replace("\\", "/")
        ing.explicit(obj, rel)
        if isinstance(obj, dict):
            if is_record_like(obj):
                ing.records.append(ing._new_record(obj, {"file": rel, "path": "$", "database": None,
                                                         "query": None, "rank": None}))
            else:
                ing.walk(obj, {"file": rel, "path": "$", "database": None, "query": None, "rank": None})
    # CSV exports
    for p in sorted(inp.rglob("*.csv")):
        try:
            rows = read_csv_rows(p)
        except Exception:
            ing.notes.append(f"could not parse CSV file {p.name}")
            continue
        rel = str(p.relative_to(inp)).replace("\\", "/")
        if rows and is_record_like({k.lower(): k for k in rows[0]} | {k.lower(): v for k, v in rows[0].items()}):
            for i, row in enumerate(rows):
                ing.records.append(ing._new_record(row, {"file": rel, "path": f"rows[{i}]", "database": None,
                                                         "query": None, "rank": i + 1}))
    # full-text materials
    fulltext_files = []
    for p in sorted(inp.rglob("*")):
        if not p.is_file() or p.name.lower() in SKIP_FILES or p.name.lower() == "task.md":
            continue
        rel = str(p.relative_to(inp)).replace("\\", "/")
        if p.suffix.lower() == ".pdf":
            text, method = extract_pdf(p, text_dir)
            fulltext_files.append({"path": rel, "sha256": sha256_file(p), "method": method,
                                   "chars": len(text), "record_id": None})
            if not text.strip():
                ing.notes.append(f"PDF text extraction failed for {rel}: use the harness PDF tool and save "
                                 f"text as {text_dir}/{p.stem}.txt, then re-run ingest.py")
                ing.records.append({
                    "record_id": f"R{len(ing.records) + 1:03d}",
                    "provenance": {"file": rel, "json_path": None, "database": "provided_paper",
                                   "query": None, "rank": None, "extraction": method},
                    "fields": {"title": p.stem.replace("_", " "), "fulltext_extraction": "failed"},
                    "raw_keys": [],
                })
                fulltext_files[-1]["record_id"] = ing.records[-1]["record_id"]
                continue
        elif p.suffix.lower() in TEXT_EXTS:
            if "paper" not in rel.lower() and "article" not in rel.lower() and "fulltext" not in rel.lower() \
                    and "full_text" not in rel.lower() and p.stat().st_size < 1500:
                continue
            text = p.read_text(encoding="utf-8", errors="replace")
            method = "txt"
        else:
            continue
        # parse title/doi/year/abstract heuristically from the full text
        lines = [ln.strip("# \t") for ln in text.splitlines() if ln.strip()]
        title = lines[0][:300] if lines else p.stem
        doi = None
        m = re.search(r"10\.\d{4,9}/[^\s,;\"'<>]+", text)
        if m:
            doi = norm_doi(m.group(0).rstrip(".)]"))
        year = None
        m = re.search(r"\b(19[5-9]\d|20[0-2]\d)\b", text[:1500])
        if m:
            year = int(m.group(0))
        fields = {"title": norm_ws(title), "fulltext": text}
        if doi:
            fields["doi"] = doi
        if year:
            fields["year"] = year
        rid = f"R{len(ing.records) + 1:03d}"
        ing.records.append({
            "record_id": rid,
            "provenance": {"file": rel, "json_path": None, "database": "provided_paper",
                           "query": None, "rank": None, "extraction": method},
            "fields": fields, "raw_keys": [],
        })
        fulltext_files.append({"path": rel, "sha256": sha256_file(p), "method": method,
                               "chars": len(text), "record_id": rid})

    # merge explicit + derived queries (preserve actual queries, mark derived ones)
    seen = set()
    all_queries = []
    for q in ing.queries:
        k = (str(q.get("database")), q.get("query"))
        if k in seen:
            continue
        seen.add(k)
        all_queries.append(q)
    for (db, qstr), n in ing.derived_queries.items():
        k = (db, qstr)
        if k not in seen:
            seen.add(k)
            all_queries.append({"query_id": f"S{len(all_queries) + 1}", "query": norm_ws(qstr),
                                "database": db, "derived_from_records": True, "n_results_observed": n,
                                "source": "derived_from_export_container"})
        else:
            for q in all_queries:
                if (str(q.get("database")), q.get("query")) == k:
                    q.setdefault("n_results_observed", n)

    write_json(work / "questions.json", ing.questions)
    write_json(work / "queries.json", all_queries)
    write_json(work / "records_raw.json", ing.records)
    write_json(work / "opinions.json", ing.opinions)
    if ing.criteria:
        write_json(work / "criteria_from_case.json", ing.criteria)
    report = {
        "skill": {"name": SKILL_NAME, "version": SKILL_VERSION},
        "case_id": find_case_id(case),
        "input_dir": str(inp),
        "n_questions": len(ing.questions),
        "n_queries": len(all_queries),
        "n_records_raw": len(ing.records),
        "n_opinions": len(ing.opinions),
        "n_opinions_flagged_fixture": sum(1 for o in ing.opinions if o.get("input_fixture")),
        "n_records_with_abstract": sum(1 for r in ing.records if r["fields"].get("abstract")),
        "n_records_with_fulltext": sum(1 for r in ing.records if r["fields"].get("fulltext")),
        "databases_seen": sorted({str(r["provenance"].get("database")) for r in ing.records}),
        "fulltext_files": fulltext_files,
        "criteria_found": sorted(ing.criteria),
        "notes": ing.notes,
        "records_missing": {k: sum(1 for r in ing.records if not r["fields"].get(k))
                            for k in ("title", "authors", "year", "venue", "doi", "abstract", "fulltext")},
    }
    write_json(work / "ingest_report.json", report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
