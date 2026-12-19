#!/usr/bin/env python3
"""Extract the literature corpus: record-like tables in case.json (normalised to a
common schema) + block-anchored text for every material document.

Writes <work>/corpus.json, <work>/blocks.json, <work>/materials.txt, <work>/materials.json.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import (extract_documents, get_ci, iter_leaves, json_tables, norm_key, print_materials_summary,
                    read_json, read_text, write_json)  # noqa: E402

FIELD_ALIASES = {
    "record_id": ["id", "record_id", "recordId", "paper_id", "paperId", "key", "source_id", "sourceId", "ref", "label", "uid"],
    "title": ["title", "paper_title", "paperTitle", "name", "title_en", "题目", "标题"],
    "year": ["year", "publication_year", "publicationYear", "pub_year", "pubYear", "published_year", "publishedYear",
             "year_published", "yearPublished", "publication_date", "publicationDate", "published", "date", "年份", "发表年份"],
    "online_year": ["online_year", "onlineYear", "first_online", "firstOnline", "epub_year", "early_access_year", "epub"],
    "print_year": ["print_year", "printYear", "issue_year", "issueYear"],
    "type": ["type", "doc_type", "docType", "publication_type", "publicationType", "item_type", "kind", "venue_type", "source_type", "文献类型"],
    "venue": ["venue", "journal", "conference", "journal_or_venue", "journalOrVenue", "publication_venue",
              "container_title", "containerTitle", "booktitle", "source", "期刊", "会议"],
    "authors": ["authors", "author", "author_list", "authorList", "作者"],
    "doi": ["doi", "DOI", "url", "link", "link_or_doi", "identifier"],
    "topics": ["topics", "keywords", "tags", "subjects", "fields", "concepts", "topic", "keyword", "research_areas",
               "researchAreas", "categories", "主题", "关键词"],
    "citations": ["citations", "cited_by_count", "citedByCount", "citation_count", "citationCount", "times_cited",
                  "timesCited", "n_citations", "nCitations", "被引", "被引次数"],
    "abstract": ["abstract", "summary", "description", "snippet", "摘要"],
    "limitations": ["limitations", "future_work", "futureWork", "open_questions", "openQuestions", "gaps",
                    "limitations_and_future_work", "局限", "不足"],
    "object": ["object", "population", "system", "material", "organism", "sample", "研究对象"],
    "scale": ["scale", "spatial_scale", "spatialScale", "resolution", "尺度"],
    "status": ["status", "retraction_status", "publication_status", "状态"],
    "method": ["method", "methods", "approach", "technique", "方法"],
    "dataset": ["dataset", "data", "corpus", "数据"],
    "source_file": ["source_file", "file", "path", "material", "source_path", "doc"],
    "url": ["url", "link", "href"],
}

YEAR_KEYS = ["year", "online_year", "print_year"]


def parse_year(v):
    if v is None:
        return None
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        y = int(v)
        return y if 1800 <= y <= 2100 else None
    s = str(v)
    m = re.search(r"(19|20)\d{2}", s)
    return int(m.group(0)) if m else None


def norm_type(v):
    if v is None:
        return None
    s = norm_key(v)
    if not s:
        return None
    table = [
        (("preprint", "pre-print", "posted", "biorxiv", "medrxiv", "arxiv", "ssrn", "预印本"), "preprint"),
        (("review", "meta-analysis", "survey", "综述", "荟萃"), "review"),
        (("conference", "proceedings", "workshop", "symposium", "会议"), "conference"),
        (("chapter", "book", "monograph", "专著"), "chapter"),
        (("thesis", "dissertation", "学位"), "thesis"),
        (("report", "technical report", "white paper", "报告"), "report"),
        (("dataset", "data paper", "数据"), "dataset"),
        (("article", "journal", "paper", "research", "original", "期刊", "论文"), "article"),
    ]
    for kws, out in table:
        if any(k in s for k in kws):
            return out
    return s[:40]


def as_list(v):
    if v is None:
        return []
    if isinstance(v, list):
        return [str(x).strip() for x in v if str(x).strip()]
    if isinstance(v, str):
        parts = re.split(r"[;；,，/|]+", v)
        return [p.strip() for p in parts if p.strip()]
    return [str(v)]


def record_score(rows):
    """Heuristic: how likely is this list of dicts a literature record table?"""
    if not rows:
        return 0
    n = len(rows)
    hits_title = sum(1 for r in rows if isinstance(r, dict) and get_ci(r, FIELD_ALIASES["title"]) is not None)
    hits_year = sum(1 for r in rows if isinstance(r, dict) and any(get_ci(r, FIELD_ALIASES[k]) is not None
                                                               for k in ("year", "online_year", "print_year")))
    hits_meta = 0
    for r in rows:
        if not isinstance(r, dict):
            continue
        if any(get_ci(r, FIELD_ALIASES[k]) is not None for k in ("type", "venue", "doi", "topics", "abstract", "citations")):
            hits_meta += 1
    score = (hits_title / n) * 2 + (hits_year / n) * 2 + (hits_meta / n)
    return round(score, 2) if n else 0


def normalize_record(raw, path, idx):
    rid = get_ci(raw, FIELD_ALIASES["record_id"])
    rid = str(rid).strip() if rid not in (None, "") else f"R{idx:02d}"
    title = get_ci(raw, FIELD_ALIASES["title"])
    title = str(title).strip() if title is not None else ""
    years = {}
    for key in YEAR_KEYS:
        y = parse_year(get_ci(raw, FIELD_ALIASES[key]))
        if y:
            years[key] = y
    year = None
    year_field = None
    for key in ("year", "online_year", "print_year"):
        if key in years:
            year, year_field = years[key], key
            break
    rec = {
        "record_id": rid,
        "source_ref": f"case.json#{path}[{idx}]" if path else f"case.json#records[{idx}]",
        "title": title,
        "year": year,
        "year_field": year_field,
        "year_missing": year is None,
        "years": years,
        "type": norm_type(get_ci(raw, FIELD_ALIASES["type"])),
        "type_raw": get_ci(raw, FIELD_ALIASES["type"]),
        "venue": get_ci(raw, FIELD_ALIASES["venue"]),
        "authors": as_list(get_ci(raw, FIELD_ALIASES["authors"])),
        "doi": get_ci(raw, FIELD_ALIASES["doi"]),
        "topics_raw": as_list(get_ci(raw, FIELD_ALIASES["topics"])),
        "citations": None,
        "abstract": get_ci(raw, FIELD_ALIASES["abstract"]),
        "limitations_raw": as_list(get_ci(raw, FIELD_ALIASES["limitations"])),
        "object": get_ci(raw, FIELD_ALIASES["object"]),
        "scale": get_ci(raw, FIELD_ALIASES["scale"]),
        "status": get_ci(raw, FIELD_ALIASES["status"]),
        "method": get_ci(raw, FIELD_ALIASES["method"]),
        "dataset": get_ci(raw, FIELD_ALIASES["dataset"]),
        "source_file": get_ci(raw, FIELD_ALIASES["source_file"]),
        "url": get_ci(raw, FIELD_ALIASES["url"]),
        "extra": {},
    }
    cit = get_ci(raw, FIELD_ALIASES["citations"])
    if cit is not None:
        try:
            rec["citations"] = int(float(str(cit).replace(",", "").strip()))
        except Exception:
            m = re.search(r"\d+", str(cit))
            rec["citations"] = int(m.group(0)) if m else None
    known = set()
    for k in FIELD_ALIASES.values():
        known.update(x.lower() for x in k)
    for k, v in raw.items():
        if str(k).lower() not in known:
            rec["extra"][str(k)] = v
    return rec


def records_from_documents(materials, blocks):
    """Fallback: one record per document file; year/locators parsed from text."""
    by_file = {}
    for b in blocks:
        by_file.setdefault(b["file"], []).append(b)
    recs = []
    for i, m in enumerate(materials, 1):
        f = m["path"]
        fblocks = by_file.get(f, [])
        text = "\n".join(b["text"] for b in fblocks)
        if not text.strip():
            continue
        year = None
        for pat in (r"(?i)(?:published|publication date|year|date)[^\n]{0,30}?\b(19|20)\d{2}\b",
                    r"(?i)\b(?:19|20)\d{2}\b"):
            mm = re.search(pat, text)
            if mm:
                y = re.search(r"(19|20)\d{2}", mm.group(0))
                if y:
                    year = int(y.group(0))
                    break
        first_line = next((l.strip(" #*\t") for l in text.splitlines() if l.strip()), f)
        topics = []
        km = re.search(r"(?i)keywords?\s*[:：]\s*(.+)", text)
        if km:
            topics = as_list(km.group(1))
        recs.append({
            "record_id": f"R{i:02d}", "source_ref": f"file:{f}", "title": first_line[:200],
            "year": year, "year_field": "year" if year else None, "year_missing": year is None,
            "years": {"year": year} if year else {}, "type": None, "type_raw": None, "venue": None,
            "authors": [], "doi": None, "topics_raw": topics, "citations": None, "abstract": text[:600],
            "limitations_raw": [], "object": None, "scale": None, "status": None, "method": None,
            "dataset": None, "source_file": f, "url": None, "extra": {"file": f},
        })
    return recs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    inp, work = Path(a.input), Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    manifest = read_json(work / "input_manifest.json", {}) or {}
    case = read_json(inp / "case.json", {}) or {}
    if not isinstance(case, dict):
        case = {"_raw": case}

    # 1) material documents -> blocks
    summary = extract_documents(inp, work)
    print_materials_summary(summary)
    blocks = read_json(work / "blocks.json", []) or []

    # 2) record tables anywhere in case.json
    tables = json_tables(case)
    scored = [(record_score(t["rows"]), t) for t in tables if t["rows"] and all(isinstance(r, dict) for r in t["rows"])]
    scored.sort(key=lambda x: -x[0])
    records = []
    used_tables = []
    for score, t in scored:
        if score < 2.0:
            continue
        # avoid tables that are clearly not literature (e.g. prices) by requiring a title-like key
        if not any(get_ci(r, FIELD_ALIASES["title"]) is not None for r in t["rows"][:5]):
            continue
        for i, raw in enumerate(t["rows"]):
            records.append(normalize_record(raw, t["path"], i))
        used_tables.append({"path": t["path"], "n_rows": len(t["rows"]), "score": score})
    if not records:
        records = records_from_documents(summary.get("files", []), blocks)
        used_tables.append({"path": "(documents fallback)", "n_rows": len(records), "score": 0})

    # unique ids
    seen = {}
    for rec in records:
        rid = rec["record_id"]
        if rid in seen:
            seen[rid] += 1
            rec["record_id"] = f"{rid}_{seen[rid]}"
        else:
            seen[rid] = 1
            rec["original_id"] = rid

    # 3) protocol / scope containers
    scope_candidates = {}
    for k, v in case.items():
        low = str(k).lower()
        if any(w in low for w in ("protocol", "search", "scope", "retrieval", "screening", "inclusion",
                                  "exclusion", "eligibility", "query", "corpus", "methodology")):
            scope_candidates[str(k)] = v
    for path, val in iter_leaves(case):
        low = path.lower()
        if any(w in low for w in ("search_protocol", "inclusion", "exclusion", "databases", "retrieval_scope")):
            top = path.split(".")[0].split("[")[0]
            if top not in scope_candidates:
                scope_candidates[top] = case.get(top)

    corpus = {
        "case_id": manifest.get("case_id") or case.get("case_id") or "unknown",
        "records": records,
        "record_tables": used_tables,
        "scope_candidates": scope_candidates,
        "documents": summary.get("files", []),
        "extraction_errors": summary.get("errors", []),
        "n_blocks": len(blocks),
    }
    write_json(work / "corpus.json", corpus)

    yrs = [r["year"] for r in records if r["year"]]
    print(f"RECORDS: {len(records)} (tables: {[(t['path'], t['n_rows']) for t in used_tables]})")
    if yrs:
        print(f"YEARS: {min(yrs)}..{max(yrs)}; with year={len(yrs)}/{len(records)}")
    print(f"TYPES: {sorted({str(r['type']) for r in records})}")
    print(f"TOPICS: {sum(1 for r in records if r['topics_raw'])}/{len(records)} records have keywords; "
          f"citations={sum(1 for r in records if r['citations'] is not None)}")
    print(f"RECORD_IDS: {', '.join(r['record_id'] for r in records[:40])}")
    if scope_candidates:
        print(f"SCOPE_KEYS: {', '.join(scope_candidates.keys())}")
    else:
        print("SCOPE_KEYS: (none found in case.json; check text materials / case.json)")
    if summary.get("errors"):
        print(f"EXTRACT_ERRORS: {len(summary['errors'])} (see materials.json)")
    print("NEXT: read case.json + task.md + materials.txt, then write analysis.json (reference/analysis_schema.md)")


if __name__ == "__main__":
    main()
