#!/usr/bin/env python3
"""litlib.py -- shared helpers for the literature screening & ranking skill.

Python 3 standard library only (no third-party imports). All functions are
deterministic and work on plain JSON-compatible objects so the same helpers
can be reused by the other skill scripts.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

SKILL_VERSION = "1.0.0"

# ---------------------------------------------------------------------------
# basic IO
# ---------------------------------------------------------------------------


def iso_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def read_json(path):
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        return json.load(fh)


def read_jsonl(path):
    rows = []
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            rows.append(json.loads(line))
    return rows


def write_json(path, obj, indent=2):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=indent, sort_keys=False)
        fh.write("\n")


def write_jsonl(path, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False, sort_keys=False) + "\n")


def read_csv_rows(path):
    with open(path, "r", encoding="utf-8-sig", errors="replace", newline="") as fh:
        return list(csv.DictReader(fh))


def write_csv(path, rows, fieldnames=None):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = list(rows)
    if fieldnames is None:
        fieldnames = []
        for r in rows:
            for k in r.keys():
                if k not in fieldnames:
                    fieldnames.append(k)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: _csv_cell(r.get(k, "")) for k in fieldnames})


def _csv_cell(v):
    if isinstance(v, (list, dict)):
        return json.dumps(v, ensure_ascii=False)
    if v is None:
        return ""
    return v


def write_text(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


# ---------------------------------------------------------------------------
# text normalisation / quote matching
# ---------------------------------------------------------------------------


def norm_text(s) -> str:
    """Case-folded, NFKC text with collapsed whitespace (display/search)."""
    s = unicodedata.normalize("NFKC", str(s or ""))
    s = s.replace("\u00ad", "")
    return re.sub(r"\s+", " ", s).strip()


def norm_key(s) -> str:
    """Aggressive key: NFKC, casefold, alphanumerics + CJK only."""
    s = unicodedata.normalize("NFKC", str(s or "")).casefold()
    out = []
    for ch in s:
        if ch.isalnum() or ("\u4e00" <= ch <= "\u9fff"):
            out.append(ch)
    return "".join(out)


def norm_quote(s) -> str:
    return norm_key(s)


def quote_in_text(quote, text) -> dict:
    """Check whether quote is verbatim in text (whitespace/punctuation tolerant).

    Returns {"found": bool, "mode": "raw"|"normalized"|"none"}.
    A quote shorter than 4 normalised chars is rejected as non-specific.
    """
    q = norm_text(quote)
    if not q:
        return {"found": False, "mode": "none"}
    if q in norm_text(text):
        return {"found": True, "mode": "raw"}
    if len(norm_quote(quote)) >= 4 and norm_quote(quote) in norm_quote(text):
        return {"found": True, "mode": "normalized"}
    return {"found": False, "mode": "none"}


def truncate(s, n=600):
    s = norm_text(s)
    if len(s) <= n:
        return s
    return s[: n - 1].rstrip() + "…"


def safe_slug(s, maxlen=48) -> str:
    s = unicodedata.normalize("NFKC", str(s or "")).strip().lower()
    s = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "_", s)
    s = re.sub(r"_+", "_", s).strip("_")
    return (s or "item")[:maxlen]


# ---------------------------------------------------------------------------
# generic dict / key discovery
# ---------------------------------------------------------------------------

TITLE_KEYS = ("title", "paper_title", "article_title", "display_title", "题名", "标题", "name")
ABSTRACT_KEYS = ("abstract", "abstract_text", "summary", "snippet", "tldr", "摘要", "abstracts", "excerpt")
ID_KEYS = ("record_id", "recordid", "paper_id", "paperid", "id", "key", "uid", "doc_id", "item_id", "ref_id", "pub_id")
DOI_KEYS = ("doi", "doi_url")
YEAR_KEYS = ("year", "pub_year", "publication_year", "published_year", "date", "published", "published_date", "publication_date", "issued", "pubdate")
AUTHOR_KEYS = ("authors", "author", "author_list", "authorships", "作者")
VENUE_KEYS = ("venue", "journal", "container_title", "publication", "conference", "booktitle", "publisher", "source_name", "journal_title", "host_venue")
TYPE_KEYS = ("type", "publication_type", "pub_type", "doc_type", "item_type", "genre", "entry_type", "kind")
URL_KEYS = ("url", "link", "landing_page_url", "pdf_url", "open_access_url", "source_url")
TEXT_KEYS = ("fulltext", "full_text", "text", "content", "body", "全文")
RECORD_LIST_KEYS = ("results", "records", "items", "papers", "candidates", "hits", "matches", "articles", "studies", "entries", "documents")
RECORD_SKIP_KEYS = {"output_contract", "outputcontract", "outputs_contract", "deliverables", "required_outputs", "result_contract"}
META_RECORD_SKIP_KEYS = {"criteria", "eligibility_criteria", "inclusion_criteria", "exclusion_criteria", "rubric", "appraisal_scale", "annotation_guideline", "annotation", "guideline", "codebook", "quality_criteria"}

QUERY_KEYS = ("query", "query_string", "search", "search_query", "search_string", "检索式", "检索词")
SEARCH_ID_KEYS = ("search_id", "query_id", "sid", "round_id", "stage")
CONTAINER_KEYS = ("searches", "queries", "query_plans", "search_rounds", "export_batches", "batches", "databases", "sources")


def lower_map(d):
    return {str(k).lower(): v for k, v in d.items()}


def get_any(d, keys, default=None):
    if not isinstance(d, dict):
        return default
    lm = lower_map(d)
    for k in keys:
        if k in lm and lm[k] not in (None, "", [], {}):
            return lm[k]
    return default


def named_key(d, keys):
    """Return (original_key, value) for the first matching key, else (None, None)."""
    if not isinstance(d, dict):
        return None, None
    lm = lower_map(d)
    for k in keys:
        if k in lm and lm[k] not in (None, "", [], {}):
            return k, lm[k]
    return None, None


def as_text(v) -> str:
    if v is None:
        return ""
    if isinstance(v, str):
        return v
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, list):
        return " ; ".join(as_text(x) for x in v if x not in (None, ""))
    if isinstance(v, dict):
        for k in ("text", "value", "name", "title", "literal", "value_text"):
            if k in v:
                return as_text(v[k])
        return json.dumps(v, ensure_ascii=False)
    return str(v)


def _year(v):
    s = as_text(v)
    m = re.search(r"(19|20)\d{2}", s)
    return int(m.group(0)) if m else None


def _authors(v):
    if v is None:
        return []
    if isinstance(v, str):
        parts = re.split(r"\s*(?:;|,| and |、|\u3001)\s*", v.strip())
        return [p for p in parts if p]
    if isinstance(v, dict):
        if "name" in v:
            return [as_text(v["name"])]
        return [as_text(x) for x in v.values()]
    if isinstance(v, list):
        out = []
        for a in v:
            if isinstance(a, dict):
                if "name" in a:
                    out.append(as_text(a["name"]))
                elif "display_name" in a:
                    out.append(as_text(a["display_name"]))
                elif "author" in a and isinstance(a["author"], dict):
                    out.append(as_text(a["author"].get("display_name") or a["author"].get("name")))
                else:
                    out.append(as_text(a))
            else:
                out.append(as_text(a))
        return [x for x in out if x]
    return [as_text(v)]


def _norm_doi(v):
    s = as_text(v).strip().lower()
    s = re.sub(r"^https?://(dx\.)?doi\.org/", "", s)
    s = re.sub(r"^doi:\s*", "", s)
    return s.strip().strip(".")

def _norm_arxiv(v):
    s = as_text(v).strip()
    s = re.sub(r"(?i)^arxiv:\s*", "", s)
    s = re.sub(r"^https?://arxiv\.org/(abs|pdf)/", "", s)
    s = re.sub(r"\.pdf$", "", s)
    s = re.sub(r"v\d+$", "", s)
    return s.strip().lower()


ID_FIELD_HINTS = {
    "doi": ("doi",),
    "arxiv": ("arxiv", "arxiv_id", "arxivid"),
    "pmid": ("pmid", "pubmed_id", "pubmedid"),
    "pmcid": ("pmcid", "pmc_id"),
    "openalex": ("openalex", "openalex_id", "openalexid"),
    "semantic_scholar": ("semantic_scholar", "s2_id", "corpusid", "semantic_scholar_id"),
    "crossref": ("crossref", "crossref_id"),
    "europepmc": ("europepmc", "europe_pmc_id", "pmcid"),
}


def extract_ids(raw: dict) -> dict:
    lm = lower_map(raw)
    ids = {}
    doi = get_any(raw, DOI_KEYS)
    if doi:
        ids["doi"] = _norm_doi(doi)
    for canon, hints in ID_FIELD_HINTS.items():
        if canon in ids:
            continue
        for h in hints:
            if h in lm and lm[h]:
                if canon == "arxiv":
                    ids[canon] = _norm_arxiv(lm[h])
                else:
                    ids[canon] = as_text(lm[h]).strip().lower()
                break
    return ids


def looks_like_record(d) -> bool:
    if not isinstance(d, dict):
        return False
    lm = lower_map(d)
    if any(k in lm and isinstance(lm[k], list) and lm[k] for k in ("results", "records", "items", "papers", "hits")):
        # a container dict, not a record
        if not any(k in lm for k in ("title", "abstract") + DOI_KEYS):
            return False
    if "rule" in lm and str(lm.get("type", "")).lower() in ("include", "exclude", "inclusion", "exclusion"):
        return False
    if "operationalisation" in lm and "abstract" not in lm and "doi" not in lm:
        return False
    has_title = any(k in lm and lm[k] for k in TITLE_KEYS)
    has_abs = any(k in lm and lm[k] for k in ABSTRACT_KEYS)
    has_doi = any(k in lm and lm[k] for k in DOI_KEYS + ("arxiv_id", "pmid"))
    return bool(has_title or has_abs or has_doi)


def _path_str(path):
    out = ""
    for p in path:
        if isinstance(p, int):
            out += f"[{p}]"
        else:
            out += ("." if out else "") + str(p)
    return out or "$"


def _contains_record_list(d):
    if not isinstance(d, dict):
        return False
    lm = lower_map(d)
    return any(k in lm and isinstance(lm[k], list) and lm[k] for k in RECORD_LIST_KEYS)


def _is_record_list(v):
    return isinstance(v, list) and bool(v) and sum(1 for x in v if isinstance(x, dict) and looks_like_record(x)) >= max(1, len(v) // 2)


def collect_record_arrays(obj, path=()):
    """Yield (path, list_of_record_dicts) for every record-shaped array.

    Handles arrays directly, dicts mapping id -> record, and nested
    container objects such as searches[].results.
    """
    if isinstance(obj, list):
        items = [x for x in obj if isinstance(x, dict)]
        if items and sum(1 for x in items if looks_like_record(x)) >= max(1, len(items) // 2):
            yield path, obj
            return
        for i, x in enumerate(obj):
            if isinstance(x, (list, dict)):
                yield from collect_record_arrays(x, path + (i,))
        return
    if isinstance(obj, dict):
        # mapping id -> record
        vals = list(obj.values())
        dict_records = [v for v in vals if isinstance(v, dict)]
        if (
            len(dict_records) >= 2
            and len(dict_records) == len(vals)
            and all(looks_like_record(v) for v in dict_records)
            and not looks_like_record(obj)
        ):
            yield path, [dict(v, __mapping_key=str(k)) for k, v in obj.items() if isinstance(v, dict)]
            return
        for k, v in obj.items():
            if str(k).lower() in RECORD_SKIP_KEYS or str(k).lower() in META_RECORD_SKIP_KEYS:
                continue
            if isinstance(v, (list, dict)):
                yield from collect_record_arrays(v, path + (k,))


def _container_info(case, path, records):
    """Describe where a record array lives (search / query / database / batch)."""
    parent = case
    for p in path[:-1]:
        try:
            parent = parent[p]
        except Exception:
            parent = None
            break
    info = {"id": "", "label": "", "query": "", "path": _path_str(path)}
    if isinstance(parent, dict):
        if looks_like_record(parent) and not _contains_record_list(parent):
            ptitle = as_text(get_any(parent, TITLE_KEYS))
            pid = as_text(get_any(parent, ID_KEYS))
            info["id"] = (pid or "record") + ">" + str(path[-1])
            info["label"] = truncate(ptitle, 80) or info["id"]
            return info
        q = as_text(get_any(parent, QUERY_KEYS))
        if q:
            info["query"] = q
        sid = as_text(get_any(parent, SEARCH_ID_KEYS))
        if sid:
            info["id"] = sid
        label = as_text(get_any(parent, ("name", "label", "title", "description", "database", "source")))
        if label:
            info["label"] = truncate(label, 120)
    if not info["id"]:
        # last path segment numeric -> use sibling keys
        parts = [_path_str((p,)) for p in path if isinstance(p, str)]
        info["id"] = parts[-1] if parts else "records"
    if not info["label"]:
        info["label"] = info["id"]
    return info


def _collect_flag_values(obj, path=()):
    """Collect truthy values under keys that look like fixture/synthetic flags."""
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            kl = str(k).lower()
            if any(t in kl for t in ("fixture", "synthetic", "mock", "placeholder", "conflict", "disagree")):
                if isinstance(v, (bool, int, str, list, dict)) and v not in (False, None, "", [], {}):
                    out.append({"path": _path_str(path + (k,)), "value": v})
            if isinstance(v, (dict, list)):
                out.extend(_collect_flag_values(v, path + (k,)))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            if isinstance(v, (dict, list)):
                out.extend(_collect_flag_values(v, path + (i,)))
    return out


def _opinions_from(raw: dict):
    """Extract supplied reviewer opinions / annotations, if any."""
    out = []
    if not isinstance(raw, dict):
        return out
    for k, v in raw.items():
        kl = str(k).lower()
        if not any(t in kl for t in ("opinion", "annotation", "judg", "vote", "reviewer", "screening_decision", "decisions", "labels")):
            continue
        items = v if isinstance(v, list) else [v]
        for it in items:
            if isinstance(it, dict):
                who = as_text(get_any(it, ("reviewer", "reviewer_id", "author", "who", "source", "agent", "name", "by")))
                lab = get_any(it, ("label", "decision", "relevant", "relevance", "include", "include_exclude", "verdict", "screening", "recommendation", "stance", "tier"))
                if isinstance(lab, bool):
                    lab = "include" if lab else "exclude"
                out.append({
                    "field": str(k),
                    "reviewer": who or "unspecified",
                    "label": as_text(lab),
                    "note": as_text(get_any(it, ("note", "reason", "rationale", "comment", "text", "confidence"))),
                    "raw": it,
                })
            else:
                out.append({"field": str(k), "reviewer": "unspecified", "label": as_text(it), "note": "", "raw": it})
    return out


def normalize_record(raw, idx, container, case_level_flags=None):
    lm = lower_map(raw)
    title = as_text(get_any(raw, TITLE_KEYS))
    abstract = as_text(get_any(raw, ABSTRACT_KEYS))
    if not abstract:
        # some exports nest the abstract in an inverted-index / list form
        abstract = as_text(lm.get("abstract_inverted_index"))
    authors = _authors(get_any(raw, AUTHOR_KEYS))
    year = _year(get_any(raw, YEAR_KEYS))
    ids = extract_ids(raw)
    rid = as_text(get_any(raw, ID_KEYS))
    if not rid:
        base = ids.get("doi") or ids.get("arxiv") or norm_title(title)[:40] or f"rec{idx}"
        rid = "R-" + re.sub(r"[^A-Za-z0-9]+", "-", base)[:40].strip("-")
    rec = {
        "record_id": rid,
        "title": title,
        "abstract": abstract,
        "authors": authors,
        "first_author": authors[0] if authors else "",
        "year": year,
        "venue": as_text(get_any(raw, VENUE_KEYS)),
        "publication_type": as_text(get_any(raw, TYPE_KEYS)).lower(),
        "doi": ids.get("doi", ""),
        "ids": ids,
        "url": as_text(get_any(raw, URL_KEYS)),
        "source": as_text(get_any(raw, ("source", "database", "db", "provider", "origin"))),
        "source_rank": _int_or_none(get_any(raw, ("rank", "position", "order", "result_rank", "score_rank", "retrieved_rank"))),
        "source_score": _float_or_none(get_any(raw, ("score", "relevance_score", "retrieval_score", "search_score"))),
        "supplied_query": as_text(get_any(raw, QUERY_KEYS)),
        "fulltext_path": as_text(get_any(raw, ("fulltext_path", "full_text_path", "file", "path", "local_path", "pdf_path", "filename"))),
        "container_id": container.get("id", ""),
        "container_label": container.get("label", ""),
        "container_query": container.get("query", ""),
        "source_location": _path_str(container.get("_path", ())),
        "text": "",
        "supplied": {},
        "opinions": [],
        "flags": [],
        "raw": raw,
    }
    standard = set(k.lower() for k in TITLE_KEYS + ABSTRACT_KEYS + ID_KEYS + DOI_KEYS + YEAR_KEYS + AUTHOR_KEYS + VENUE_KEYS + TYPE_KEYS + URL_KEYS + TEXT_KEYS + QUERY_KEYS + ("rank", "position", "order", "result_rank", "score_rank", "retrieved_rank", "score", "relevance_score", "retrieval_score", "search_score", "source", "database", "db", "provider", "origin", "fulltext_path", "full_text_path", "file", "path", "local_path", "pdf_path", "filename"))
    for k, v in raw.items():
        if str(k).lower() not in standard and v not in (None, "", [], {}):
            rec["supplied"][str(k)] = v
    rec["opinions"] = _opinions_from(raw)
    flags = []
    for f in _collect_flag_values(raw):
        if isinstance(f["value"], bool) or str(f["value"]).strip().lower() in ("true", "yes", "1"):
            flags.append(f["path"])
        elif "fixture" in f["path"].lower() or "synthetic" in f["path"].lower():
            flags.append(f["path"])
    for f in case_level_flags or []:
        if str(raw.get("record_id", "")) and str(raw.get("record_id")) in str(f.get("value", "")):
            flags.append(f["path"])
    rec["flags"] = sorted(set(flags))
    rec["text"] = norm_text(title + "\n" + abstract + "\n" + as_text(get_any(raw, TEXT_KEYS)))
    return rec


def norm_title(s) -> str:
    return norm_key(s)


def _int_or_none(v):
    try:
        if v is None or v == "":
            return None
        return int(float(v))
    except Exception:
        return None


def _float_or_none(v):
    try:
        if v is None or v == "":
            return None
        return float(v)
    except Exception:
        return None


# ---------------------------------------------------------------------------
# input discovery
# ---------------------------------------------------------------------------

SIDECAR_SUFFIXES = (".json", ".jsonl", ".csv", ".tsv")


def find_case_file(input_dir) -> Path:
    input_dir = Path(input_dir)
    for name in ("case.json", "input.json", "case.jsonl"):
        p = input_dir / name
        if p.exists():
            return p
    cands = sorted([p for p in input_dir.glob("*.json") if p.is_file()])
    for p in cands:
        try:
            obj = read_json(p)
        except Exception:
            continue
        if isinstance(obj, dict) and any(k in lower_map(obj) for k in ("research_question", "question", "candidates", "records", "searches", "queries", "output_contract", "case_id")):
            return p
    return cands[0] if cands else input_dir / "case.json"


def _load_sidecar(path):
    suffix = path.suffix.lower()
    try:
        if suffix == ".json":
            return read_json(path)
        if suffix == ".jsonl":
            return read_jsonl(path)
        if suffix in (".csv", ".tsv"):
            delim = "\t" if suffix == ".tsv" else ","
            with open(path, "r", encoding="utf-8-sig", errors="replace", newline="") as fh:
                return list(csv.DictReader(fh, delimiter=delim))
    except Exception:
        return None
    return None


def discover_case(input_dir, case_path=None):
    """Parse case.json and any record sidecars into a normalized model."""
    input_dir = Path(input_dir)
    case_path = Path(case_path) if case_path else find_case_file(input_dir)
    case = {}
    if case_path.exists():
        try:
            loaded = read_json(case_path) if case_path.suffix != ".jsonl" else read_jsonl(case_path)
            case = loaded if isinstance(loaded, dict) else {"records": loaded}
        except Exception as exc:
            case = {"__parse_error__": str(exc)}
    flags = _collect_flag_values(case)
    case_flag_values = [f for f in flags if "fixture" in f["path"].lower() or "synthetic" in f["path"].lower()]

    records = []
    arrays = []
    for path, arr in collect_record_arrays(case):
        arrays.append((path, len(arr)))
        container = _container_info(case, path, arr)
        container["_path"] = path
        for raw in arr:
            if not isinstance(raw, dict):
                continue
            records.append(normalize_record(raw, len(records), container, case_flag_values))

    # sidecars: JSON/JSONL/CSV files in input dir (not case.json itself)
    sidecars = []
    referenced = set(re.findall(r"[A-Za-z0-9_./-]+\.(?:json|jsonl|csv|tsv)", json.dumps(case, ensure_ascii=False))) if case else set()
    for p in sorted(input_dir.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in SIDECAR_SUFFIXES:
            continue
        if case_path and p.resolve() == case_path.resolve():
            continue
        if p.name in ("environment/resources.yaml",):
            continue
        if any(t in p.name.lower() for t in ("contract", "deliverable", "output_yml", "output_manifest")):
            continue
        rel = str(p.relative_to(input_dir))
        if rel in referenced and not any(k in p.name.lower() for k in ("record", "candidate", "paper", "search", "result", "catalog")):
            # referenced as material, still allow if it has record shape
            pass
        data = _load_sidecar(p)
        if data is None:
            continue
        sidecars.append({"path": rel, "sha256": sha256_file(p)})
        found = False
        for path, arr in collect_record_arrays(data):
            found = True
            arrays.append(("$" + rel + "." + _path_str(path), len(arr)))
            container = {"id": p.stem, "label": p.stem, "query": "", "path": _path_str(path), "_path": path}
            for raw in arr:
                if isinstance(raw, dict):
                    records.append(normalize_record(raw, len(records), container, case_flag_values))
        if isinstance(data, list) and data and all(isinstance(x, dict) for x in data) and not found:
            # flat list of records that did not pass the half-record heuristic
            if any(looks_like_record(x) for x in data):
                arrays.append(("$" + rel, len(data)))
                container = {"id": p.stem, "label": p.stem, "query": "", "path": "$", "_path": ()}
                for raw in data:
                    records.append(normalize_record(raw, len(records), container, case_flag_values))

    # de-duplicate exact same record captured twice from the same container/location
    seen = {}
    unique = []
    for r in records:
        key = (r["record_id"], r["source_location"], norm_title(r["title"]))
        if key in seen:
            continue
        seen[key] = True
        unique.append(r)
    records = unique

    # unique record ids (suffix on collision)
    id_count = {}
    for r in records:
        rid = r["record_id"]
        id_count[rid] = id_count.get(rid, 0) + 1
        if id_count[rid] > 1:
            r["record_id"] = f"{rid}-{id_count[rid]}"
    for i, r in enumerate(records):
        if not r["record_id"]:
            r["record_id"] = f"R{i+1:03d}"

    model = {
        "case_file": str(case_path),
        "case_id": _find_case_id(case) or (case_path.stem if case_path else "case"),
        "research_question": _find_question(case),
        "record_arrays": [{"path": _path_str(p), "count": n} for p, n in arrays],
        "n_records": len(records),
        "sidecars": sidecars,
        "keys_top": list(case.keys()) if isinstance(case, dict) else [],
        "k": _find_case_k(case),
    }
    return {
        "case": case,
        "case_path": str(case_path),
        "records": records,
        "model": model,
        "queries": find_queries(case, input_dir),
        "criteria": find_criteria(case, input_dir),
        "contract": find_contract(case),
        "constraints": find_constraints(case, input_dir),
        "flags": flags,
    }


def _find_case_id(case):
    if not isinstance(case, dict):
        return ""
    v = get_any(case, ("case_id", "caseid", "id", "name", "case", "scenario_id"))
    if isinstance(v, dict):
        v = get_any(v, ("id", "name", "case_id"))
    s = as_text(v)
    if len(s) > 80:
        s = s[:80]
    return s or ""


def _find_case_k(case):
    """Find an explicit top-k / k setting in the supplied case (any depth)."""
    found = []

    def walk(obj, depth=0):
        if depth > 4:
            return
        if isinstance(obj, dict):
            for k, v in obj.items():
                kl = str(k).lower()
                if kl in ("top_k", "topk", "k", "cutoff", "show_first", "max_results", "top_n") and isinstance(v, (int, float, str)):
                    try:
                        n = int(float(v))
                        if 0 < n <= 1000:
                            found.append(n)
                    except Exception:
                        pass
                elif isinstance(v, dict):
                    walk(v, depth + 1)
        elif isinstance(obj, list):
            for v in obj[:5]:
                if isinstance(v, dict):
                    walk(v, depth + 1)

    walk(case)
    return found[0] if found else None


def _find_question(case):
    if not isinstance(case, dict):
        return ""
    v = get_any(case, ("research_question", "researchquestion", "question", "objective", "aim", "topic", "review_question", "query_question", "problem"))
    if isinstance(v, dict):
        v = as_text(v)
    s = as_text(v)
    if not s:
        for k in ("task", "scope", "description", "summary"):
            if k in case and isinstance(case[k], str) and len(case[k]) < 1500:
                return case[k]
    return s


def find_queries(case, input_dir):
    """Collect actual query inputs supplied by the case (never invented)."""
    out = []

    def walk(obj, path=()):
        if isinstance(obj, dict):
            q = as_text(get_any(obj, QUERY_KEYS))
            if q and len(q) < 1200:
                qid = as_text(get_any(obj, ("search_id", "query_id", "qid", "id", "name")))
                db = as_text(get_any(obj, ("database", "db", "source", "provider")))
                out.append({
                    "query_id": qid or _path_str(path),
                    "query": q,
                    "database": db,
                    "path": _path_str(path),
                    "fields": get_any(obj, ("fields", "search_fields", "field")),
                    "date_range": get_any(obj, ("date_range", "time_range", "date_filter", "years")),
                    "language": get_any(obj, ("language", "languages", "lang")),
                    "filters": get_any(obj, ("filters", "filter")),
                })
            for k, v in obj.items():
                if str(k).lower() in ("raw",) or str(k).lower() in RECORD_SKIP_KEYS:
                    continue
                if str(k).lower() in RECORD_LIST_KEYS and _is_record_list(v):
                    continue
                if isinstance(v, (dict, list)):
                    walk(v, path + (k,))
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                if isinstance(v, (dict, list)):
                    walk(v, path + (i,))
    walk(case)
    # de-dup by query text
    seen = set()
    uniq = []
    for q in out:
        k = norm_text(q["query"]).lower()
        if k in seen:
            continue
        seen.add(k)
        uniq.append(q)
    return uniq


def find_constraints(case, input_dir):
    """Collect scenarios, constraints and bounded-proposal asks supplied by the case."""
    out = {"constraints": [], "scenario": "", "proposal_request": "", "raw": {}}
    keys_c = ("constraint", "budget", "deadline", "resource_limit", "feasib", "bound")
    keys_req = ("proposal_request", "bounded_proposal", "decision_request", "recommendation_request", "scenario")
    skip_keys = ("output_contract", "outputcontract", "contract", "deliverables", "required_outputs")

    def add_constraint(cid, text, source):
        text = as_text(text)
        if not text or len(text) < 3:
            return
        if any(c["text"] == text for c in out["constraints"]):
            return
        out["constraints"].append({"constraint_id": cid, "text": text, "source": source})

    def walk(obj, path=()):
        if isinstance(obj, dict):
            for k, v in obj.items():
                kl = str(k).lower()
                if kl in skip_keys or kl in RECORD_SKIP_KEYS:
                    continue
                if kl in RECORD_LIST_KEYS and _is_record_list(v):
                    continue
                if any(x in kl for x in keys_req) and not isinstance(v, (dict, list)) and len(as_text(v)) < 4000:
                    if not out["proposal_request"]:
                        out["proposal_request"] = as_text(v)
                    if "scenario" in kl and not out["scenario"]:
                        out["scenario"] = as_text(v)
                    out["raw"][_path_str(path + (k,))] = v
                if any(x in kl for x in keys_c) and "proposal_request" not in kl:
                    if isinstance(v, str) and 3 <= len(v) < 4000:
                        add_constraint("C%d" % (len(out["constraints"]) + 1), v, _path_str(path + (k,)))
                        if "scenario" in kl and not out["scenario"]:
                            out["scenario"] = v
                    elif isinstance(v, list):
                        for item in v:
                            if isinstance(item, (str, int, float)):
                                add_constraint("C%d" % (len(out["constraints"]) + 1), item, _path_str(path + (k,)))
                            elif isinstance(item, dict):
                                cid = as_text(get_any(item, ("id", "constraint_id", "name", "key"))) or ("C%d" % (len(out["constraints"]) + 1))
                                txt = as_text(get_any(item, ("text", "constraint", "description", "rule", "statement", "value", "limit", "budget"))) or as_text(item)
                                add_constraint(cid if cid.startswith("C") else cid, txt, _path_str(path + (k,)))
                                out["raw"][_path_str(path + (k,))] = v
                    elif isinstance(v, dict):
                        cid = as_text(get_any(v, ("id", "constraint_id", "name", "key"))) or ("C%d" % (len(out["constraints"]) + 1))
                        txt = as_text(get_any(v, ("text", "constraint", "description", "rule", "statement", "value", "limit", "budget"))) or json.dumps(v, ensure_ascii=False)
                        add_constraint(cid, txt, _path_str(path + (k,)))
                        out["raw"][_path_str(path + (k,))] = v
                if isinstance(v, (dict, list)):
                    walk(v, path + (k,))
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                if isinstance(v, (dict, list)):
                    walk(v, path + (i,))

    walk(case)
    # guidelines mentioning constraints
    for p in sorted(Path(input_dir).rglob("*")):
        if p.is_file() and p.suffix.lower() in (".md", ".txt") and p.name != "task.md":
            if any(h in p.name.lower() for h in ("constraint", "scenario", "proposal", "brief")):
                try:
                    out["raw"]["file:" + p.name] = truncate(p.read_text(encoding="utf-8", errors="replace"), 4000)
                except Exception:
                    pass
    return out


def find_criteria(case, input_dir):
    """Collect any eligibility / annotation / label definition supplied."""
    keys_hint = ("criteria", "inclusion", "exclusion", "eligibility", "rubric", "annotation", "guideline", "label", "taxonomy", "scope", "pico", "protocol", "screening_rule", "priority", "conflict_rule")
    out = {}

    def walk(obj, path=()):
        if isinstance(obj, dict):
            for k, v in obj.items():
                kl = str(k).lower()
                if kl in RECORD_SKIP_KEYS:
                    continue
                if kl in RECORD_LIST_KEYS and _is_record_list(v):
                    continue
                if any(h in kl for h in keys_hint):
                    if not isinstance(v, (dict, list)) or len(json.dumps(v, ensure_ascii=False)) < 20000:
                        out[_path_str(path + (k,))] = v
                if isinstance(v, (dict, list)):
                    walk(v, path + (k,))
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                if isinstance(v, (dict, list)):
                    walk(v, path + (i,))
    walk(case)
    # guidelines in input sidecar markdown/txt
    for p in sorted(Path(input_dir).rglob("*")):
        if p.is_file() and p.suffix.lower() in (".md", ".txt", ".yaml", ".yml") and p.name not in ("task.md",):
            if any(h in p.name.lower() for h in ("criteria", "guideline", "rubric", "protocol", "annotation", "label", "codebook")):
                try:
                    out[f"file:{p.name}"] = truncate(p.read_text(encoding="utf-8", errors="replace"), 4000)
                except Exception:
                    pass
    return out


def find_contract(case):
    if not isinstance(case, dict):
        return []
    raw = None
    lm = lower_map(case)
    for k in ("output_contract", "outputcontract", "outputs_contract", "required_outputs", "deliverables", "output_spec", "result_contract"):
        if k in lm:
            raw = lm[k]
            break
    if raw is None:
        # nested under meta / output / spec
        for k in ("meta", "output", "spec", "contract", "evaluation", "task"):
            v = lm.get(k)
            if isinstance(v, dict):
                sub = lower_map(v)
                for kk in ("output_contract", "outputcontract", "required_outputs", "deliverables"):
                    if kk in sub:
                        raw = sub[kk]
                        break
            if raw is not None:
                break
    return parse_contract(raw)


def parse_contract(raw):
    items = []
    if raw is None:
        return items
    if isinstance(raw, dict):
        for k, v in raw.items():
            target = ""
            desc = ""
            if isinstance(v, str):
                target = v
            elif isinstance(v, dict):
                target = as_text(get_any(v, ("filename", "file", "path", "name", "target", "output", "artifact")))
                desc = as_text(get_any(v, ("description", "desc", "purpose", "requirement", "criteria", "check", "required")))
            elif isinstance(v, list):
                target = as_text(v[0]) if v and isinstance(v[0], str) else ""
                desc = as_text(v)
            items.append({"field": str(k), "target": target, "description": desc})
    elif isinstance(raw, list):
        for i, v in enumerate(raw):
            if isinstance(v, str):
                items.append({"field": v, "target": "", "description": ""})
            elif isinstance(v, dict):
                field = as_text(get_any(v, ("field", "name", "key", "id", "output", "deliverable", "title")))
                target = as_text(get_any(v, ("filename", "file", "path", "target", "artifact")))
                desc = as_text(get_any(v, ("description", "desc", "purpose", "requirement", "criteria", "content", "must_include")))
                items.append({"field": field or f"output_{i+1}", "target": target, "description": desc})
    return items


# ---------------------------------------------------------------------------
# output contract mapping / safe file resolution
# ---------------------------------------------------------------------------

def safe_relpath(target, default_name):
    """Return a safe relative path inside the output directory."""
    s = as_text(target).strip().replace("\\", "/")
    if not s:
        return default_name
    s = s.lstrip("/")
    parts = []
    for p in s.split("/"):
        if p in ("", ".", ".."):
            continue
        parts.append(re.sub(r"[^A-Za-z0-9._\-\u4e00-\u9fff]+", "_", p))
    if not parts:
        return default_name
    s = "/".join(parts)
    if "." not in Path(s).name:
        s += ".json"
    return s


def guess_target(field, description, mapping, default_ext=".json"):
    """Map a contract field to one of our canonical outputs.

    mapping: list of (tokens_tuple, canonical_name) in priority order.
    Returns canonical name or "".
    """
    fl = str(field).lower()
    for tokens, canonical in mapping:
        if any(t in fl for t in tokens):
            return canonical
    text = (str(field) + " " + str(description)).lower()
    for tokens, canonical in mapping:
        if any(t in text for t in tokens):
            return canonical
    return ""


def pickle_safe(obj):
    """Deep copy JSON-compatible object."""
    return json.loads(json.dumps(obj, ensure_ascii=False))


def die(msg, code=2):
    print("ERROR: " + msg, file=sys.stderr)
    sys.exit(code)


def log(msg):
    print(msg, flush=True)
