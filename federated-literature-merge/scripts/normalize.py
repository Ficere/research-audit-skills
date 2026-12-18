#!/usr/bin/env python3
"""Step 2: parse every stored response / import-state file into one canonical record schema.

Reads `case_brief.json`, loads all files of kind `response` and `existing` (plus query
logs for provenance), auto-detects the database response shape (Crossref, Europe PMC,
PubMed esummary, OpenAlex, Semantic Scholar, arXiv Atom, or a generic list of records)
and writes:

  records.jsonl      one canonical record per line (with provenance pointer + query)
  parse_report.json  per-file status (ok/empty/error/parse_error/skipped), schema,
                     record counts, per-db totals, query log entries, failed sources

Canonical record fields: record_uid, db, origin, title, doi, pmid, pmcid, arxiv,
openalex_id, s2_id, authors[{family,given,name}], author_names, journal, year, date,
volume, issue, pages, type, abstract, url, publisher, license, cited_by, source_id,
provenance{file,pointer,query,retrieved_at,row}, missing[].

Nothing is dropped silently: an empty/failed/unsupported file is recorded with a status
and reason so coverage can report the gap.

Usage:
  python3 normalize.py --input /input --brief /app/work/case_brief.json --work /app/work
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path

DB_NAME_ALIASES = {
    "crossref": "crossref", "cross_ref": "crossref", "cross-ref": "crossref",
    "europepmc": "europepmc", "europe_pmc": "europepmc", "europe pmc": "europepmc", "epmc": "europepmc",
    "pubmed": "pubmed", "pm": "pubmed", "pubmedcentral": "pubmed_central",
    "openalex": "openalex", "open_alex": "openalex", "oa": "openalex",
    "semantic_scholar": "semantic_scholar", "semanticscholar": "semantic_scholar", "s2": "semantic_scholar",
    "arxiv": "arxiv", "doaj": "doaj", "scopus": "scopus", "wos": "wos", "web_of_science": "wos",
    "cnki": "cnki", "dblp": "dblp", "publisher": "publisher", "existing": "existing_state",
}

SCHEMA_DB = {"crossref": "crossref", "europepmc": "europepmc", "pubmed": "pubmed", "openalex": "openalex",
             "semantic_scholar": "semantic_scholar", "arxiv": "arxiv"}

TYPE_MAP = {
    "journal-article": "article", "article": "article", "research-article": "article", "journal article": "article",
    "journal_article": "article", "original article": "article", "paper": "article", "review": "review",
    "review-article": "review", "systematic-review": "review", "review article": "review", "book-chapter": "book_chapter",
    "chapter": "book_chapter", "proceedings-article": "proceedings", "proceedings": "proceedings",
    "conference-paper": "proceedings", "posted-content": "preprint", "preprint": "preprint",
    "dataset": "dataset", "book": "book", "erratum": "erratum", "retraction": "retraction",
    "retracted article": "retraction", "letter": "letter", "editorial": "editorial", "comment": "comment",
}

FIELDS = ["title", "doi", "pmid", "pmcid", "arxiv", "openalex_id", "s2_id", "authors", "journal", "year",
          "date", "volume", "issue", "pages", "type", "abstract", "url", "publisher", "license", "cited_by"]


def norm_db(name: str, fallback: str = "") -> str:
    raw = (name or "").strip().lower()
    if not raw:
        return fallback
    if raw in DB_NAME_ALIASES:
        return DB_NAME_ALIASES[raw]
    for k, v in DB_NAME_ALIASES.items():
        if k and k in raw:
            return v
    # keep an explicit unknown db label (do not silently invent a known one)
    return re.sub(r"[^a-z0-9_]+", "_", raw)[:40] or fallback


def strip_html(v) -> str:
    if v is None:
        return ""
    if isinstance(v, list):
        v = " ".join(strip_html(x) for x in v if x)
    if isinstance(v, dict):
        v = v.get("value") or v.get("@value") or v.get("name") or ""
    s = str(v)
    s = re.sub(r"(?s)<[^>]+>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def norm_title(s: str) -> str:
    s = strip_html(s).lower()
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.replace("&", " and ")
    s = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def clean_doi(v) -> str:
    if v is None:
        return ""
    s = strip_html(v).strip().lower()
    s = re.sub(r"^https?://(dx\.)?doi\.org/", "", s)
    s = re.sub(r"^doi:\s*", "", s)
    return s.strip().strip(".").strip()


def clean_pmid(v) -> str:
    if v is None:
        return ""
    m = re.search(r"\d{4,9}", str(v))
    return m.group(0) if m else ""


def clean_pmcid(v) -> str:
    if v is None:
        return ""
    s = strip_html(v).upper()
    m = re.search(r"PMC\d+", s)
    return m.group(0) if m else ""


def clean_arxiv(v) -> str:
    if v is None:
        return ""
    s = strip_html(v).strip()
    s = re.sub(r"^https?://arxiv\.org/(abs|pdf)/", "", s, flags=re.I)
    s = re.sub(r"^arxiv:\s*", "", s, flags=re.I)
    s = re.sub(r"\.pdf$", "", s, flags=re.I)
    s = re.sub(r"v\d+$", "", s)
    return s.strip()


def clean_openalex(v) -> str:
    if v is None:
        return ""
    s = strip_html(v).strip()
    m = re.search(r"(W\d{5,})", s)
    return m.group(1) if m else (s if s.startswith("W") else "")


def clean_s2(v) -> str:
    return strip_html(v).strip() if v else ""


def clean_pages(v) -> str:
    s = strip_html(v).strip()
    s = re.sub(r"\s*[–—−-]{1,2}\s*", "-", s)
    return s


def parse_year(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        y = int(v)
        return y if 1000 < y < 3000 else None
    s = str(v)
    m = re.search(r"(1[5-9]\d{2}|20\d{2}|21\d{2})", s)
    return int(m.group(1)) if m else None


def first(v):
    if isinstance(v, list):
        return v[0] if v else None
    return v


def get_any(rec, paths, default=None):
    """Fetch the first non-empty value among candidate keys / dotted paths."""
    if not isinstance(rec, dict):
        return default
    for p in paths:
        cur = rec
        ok = True
        for part in p.split("."):
            if isinstance(cur, dict):
                # case-insensitive key lookup
                if part in cur:
                    cur = cur[part]
                else:
                    hit = None
                    for k in cur:
                        if isinstance(k, str) and k.lower() == part.lower():
                            hit = k
                            break
                    if hit is None:
                        ok = False
                        break
                    cur = cur[hit]
            elif isinstance(cur, list) and part.isdigit():
                idx = int(part)
                if idx < len(cur):
                    cur = cur[idx]
                else:
                    ok = False
                    break
            else:
                ok = False
                break
        if ok and cur not in (None, "", [], {}):
            return cur
    return default


def split_author_name(name: str):
    name = strip_html(name).strip().strip(",")
    if not name:
        return None
    if "," in name:
        fam, giv = [x.strip() for x in name.split(",", 1)]
        return {"family": fam, "given": giv, "name": (f"{giv} {fam}".strip() if giv else fam)}
    toks = name.split()
    if len(toks) >= 2 and len(toks[-1]) <= 3 and toks[-1].replace(".", "").isupper():
        family = " ".join(toks[:-1])
        given = toks[-1]
    elif len(toks) >= 2:
        family = toks[-1]
        given = " ".join(toks[:-1])
    else:
        family, given = toks[0], ""
    return {"family": family, "given": given, "name": name}


def parse_authors(rec):
    raw_author = get_any(rec, ["authors", "author", "authorships", "creators", "contributors"])
    out = []
    if isinstance(raw_author, list):
        for a in raw_author:
            if isinstance(a, str):
                pa = split_author_name(a)
            elif isinstance(a, dict):
                inner = a.get("author") if isinstance(a.get("author"), dict) else None
                src = inner or a
                family = src.get("family") or src.get("last_name") or src.get("lastName") or src.get("familyName") or ""
                given = src.get("given") or src.get("first_name") or src.get("firstName") or src.get("givenName") or ""
                nm = src.get("name") or src.get("display_name") or src.get("displayName") or ""
                if not nm and (family or given):
                    nm = f"{given} {family}".strip()
                if family or given:
                    pa = {"family": strip_html(family), "given": strip_html(given), "name": strip_html(nm or f"{given} {family}".strip())}
                else:
                    pa = split_author_name(nm) if nm else None
            else:
                pa = None
            if pa:
                if "orcid" in a if isinstance(a, dict) else False:
                    pa["orcid"] = strip_html(get_any(a, ["orcid", "ORCID"]) or "")
                out.append(pa)
    elif isinstance(raw_author, str):
        # "Smith A, Lee B, Wang C." or "Smith A; Lee B"
        parts = re.split(r";|\band\b", raw_author) if ";" in raw_author or " and " in raw_author else raw_author.split(",")
        for part in parts:
            part = part.strip().rstrip(".")
            if part:
                pa = split_author_name(part)
                if pa:
                    out.append(pa)
    # PubMed articleids style / no authors field but authorString
    if not out:
        for key in ("authorString", "author_list", "authors_string"):
            v = get_any(rec, [key])
            if isinstance(v, str) and v.strip():
                for part in v.split(","):
                    part = part.strip().rstrip(".")
                    if part:
                        pa = split_author_name(part)
                        if pa:
                            out.append(pa)
                if out:
                    break
    # dedupe by name, keep order
    seen = set()
    uniq = []
    for a in out:
        k = (a.get("family", "").lower(), a.get("given", "").lower(), a.get("name", "").lower())
        if k in seen or not a.get("name"):
            continue
        seen.add(k)
        uniq.append(a)
    return uniq


def parse_type(raw):
    if not raw:
        return "unknown"
    vals = raw if isinstance(raw, list) else [raw]
    if any("review" in str(v).lower() for v in vals):
        return "review"
    for v in vals:
        s = str(v).strip().lower().replace("_", "-")
        if s in TYPE_MAP:
            return TYPE_MAP[s]
        for k, mapped in TYPE_MAP.items():
            if k in s:
                return mapped
    s = str(first(vals)).lower()
    if "review" in s:
        return "review"
    if "preprint" in s:
        return "preprint"
    if "article" in s or "journal" in s:
        return "article"
    return "other"


def invert_abstract(inv):
    if not isinstance(inv, dict):
        return ""
    pos = {}
    for word, positions in inv.items():
        if isinstance(positions, list):
            for p in positions:
                if isinstance(p, int):
                    pos[p] = word
    if not pos:
        return ""
    return " ".join(pos[k] for k in sorted(pos))


def parse_record(rec, db):
    """Normalize one raw record into the canonical schema."""
    title = strip_html(get_any(rec, ["title", "display_name", "Title", "article_title", "ArticleTitle"]))
    # Crossref/others may use title as list; strip_html handles lists
    doi = clean_doi(get_any(rec, ["DOI", "doi", "externalIds.DOI", "ids.doi", "doi_url", "DOI_URL", "elocationid"]))
    if not doi:
        for aid in (get_any(rec, ["articleids", "articleIds"]) or []):
            if isinstance(aid, dict) and str(aid.get("idtype", "")).lower() == "doi":
                doi = clean_doi(aid.get("value"))
                break
    pmid = clean_pmid(get_any(rec, ["pmid", "PMID", "externalIds.PubMed", "ids.pmid"]))
    if not pmid:
        for aid in (get_any(rec, ["articleids", "articleIds"]) or []):
            if isinstance(aid, dict) and str(aid.get("idtype", "")).lower() == "pubmed":
                pmid = clean_pmid(aid.get("value"))
                break
    pmcid = clean_pmcid(get_any(rec, ["pmcid", "PMCID", "ids.pmcid", "externalIds.PMC"]))
    if not pmcid:
        for aid in (get_any(rec, ["articleids", "articleIds"]) or []):
            if isinstance(aid, dict) and str(aid.get("idtype", "")).lower() == "pmc":
                pmcid = clean_pmcid(aid.get("value"))
                break
    arxiv = clean_arxiv(get_any(rec, ["arxiv", "arXiv", "externalIds.ArXiv", "ids.arxiv"]))
    openalex_id = clean_openalex(get_any(rec, ["openalex_id", "ids.openalex", "id"])) if db == "openalex" or get_any(rec, ["ids.openalex"]) else \
        clean_openalex(get_any(rec, ["openalex_id", "ids.openalex"]))
    s2_id = clean_s2(get_any(rec, ["paperId", "paper_id", "s2_id"]))
    authors = parse_authors(rec)
    journal = strip_html(get_any(rec, [
        "container-title", "container_title", "journalTitle", "journal.name", "journal.title",
        "primary_location.source.display_name", "venue", "source", "journal", "book_title", "publisher",
    ]))
    year = parse_year(get_any(rec, [
        "issued.date-parts", "published.date-parts", "published-print.date-parts", "published-online.date-parts",
        "pubYear", "publication_year", "year", "pubdate", "firstPublicationDate", "publication_date",
        "published", "issued", "sortpubdate", "publicationDate",
    ]))
    date = strip_html(get_any(rec, [
        "firstPublicationDate", "published.date-parts", "issued.date-parts", "publication_date",
        "published", "issued", "pubdate", "publicationDate", "date",
    ]))
    volume = strip_html(get_any(rec, ["volume", "journalVolume", "biblio.volume", "journal.volume"]))
    issue = strip_html(get_any(rec, ["issue", "journalIssue", "biblio.issue", "journal.issue"]))
    pages = clean_pages(get_any(rec, ["page", "pageInfo", "pages", "biblio.first_page", "journal.pages", "elocationid"]))
    if pages and get_any(rec, ["biblio.first_page"]) and get_any(rec, ["biblio.last_page"]):
        fp, lp = strip_html(get_any(rec, ["biblio.first_page"])), strip_html(get_any(rec, ["biblio.last_page"]))
        if fp and lp and fp != lp:
            pages = f"{fp}-{lp}"
    raw_type = get_any(rec, ["type", "pubType", "pubTypeList", "publicationTypes", "publication_type", "document_type", "article_type"])
    abstract = strip_html(get_any(rec, ["abstract", "abstractText", "Abstract", "abstract_plain"]))
    if not abstract:
        abstract = strip_html(invert_abstract(get_any(rec, ["abstract_inverted_index", "abstractInvertedIndex"])))
    url = strip_html(get_any(rec, ["URL", "url", "doi_url", "primary_location.landing_page_url", "fullTextUrlList.fullTextUrl.0.url", "openAccessPdf.url"]))
    if not url and doi:
        url = f"https://doi.org/{doi}"
    publisher = strip_html(get_any(rec, ["publisher", "primary_location.source.host_organization_name"]))
    license_v = strip_html(get_any(rec, ["license.0.URL", "license.0.url", "license", "license_type", "open_access.oa_status"]))
    cited = get_any(rec, ["is-referenced-by-count", "citedByCount", "cited_by_count", "citationCount", "cited_by"])
    try:
        cited = int(cited) if cited is not None else None
    except (TypeError, ValueError):
        cited = None
    source_id = doi or (f"PMID:{pmid}" if pmid else "") or (f"PMC:{pmcid}" if pmcid else "") or \
        (f"ARXIV:{arxiv}" if arxiv else "") or openalex_id or s2_id or ("title:" + hashlib.sha1(norm_title(title).encode()).hexdigest()[:12])
    out = {
        "title": title, "doi": doi, "pmid": pmid, "pmcid": pmcid, "arxiv": arxiv,
        "openalex_id": openalex_id, "s2_id": s2_id, "authors": authors,
        "author_names": [a["name"] for a in authors],
        "journal": journal, "year": year, "date": date, "volume": volume, "issue": issue,
        "pages": pages, "type": parse_type(raw_type), "type_raw": strip_html(raw_type),
        "abstract": abstract, "url": url, "publisher": publisher, "license": license_v,
        "cited_by": cited, "source_id": source_id,
    }
    out["missing"] = [f for f in FIELDS if not out.get(f) and out.get(f) != 0]
    return out


def looks_like_record(d) -> bool:
    if not isinstance(d, dict) or len(d) < 2:
        return False
    keys = {str(k).lower() for k in d}
    if keys <= {"given", "family", "name", "affiliation", "orcid", "display_name", "author", "sequence"}:
        return False
    if keys <= {"url", "content_type", "content", "description", "type", "version"}:
        return False
    title_keys = {"title", "display_name", "article_title", "name"}
    id_keys = {"doi", "pmid", "pmcid", "paperid", "id", "arxiv", "externalids", "ids", "source_id"}
    return bool(keys & title_keys) or bool(keys & id_keys)


class ResponseError(Exception):
    pass


def check_error(obj):
    """Detect an error/limit payload; returns message or ''."""
    if not isinstance(obj, dict):
        return ""
    err = obj.get("error")
    if isinstance(err, dict):
        return json.dumps(err, ensure_ascii=False)[:400]
    if isinstance(err, str) and err.strip() and not obj.get("items") and not obj.get("results"):
        return err[:400]
    status = obj.get("status")
    if isinstance(status, int) and 400 <= status < 600:
        return f"HTTP {status}: {str(obj.get('message', ''))[:200]}"
    msg = obj.get("message")
    if isinstance(msg, str):
        low = msg.lower()
        if any(t in low for t in ("rate limit", "too many requests", "quota", "unauthorized", "forbidden", "not found",
                                  "timeout", "service unavailable", "internal server error", "error")):
            return msg[:400]
    return ""


def find_generic_records(obj, prefix="$", depth=0):
    """Find the largest list of record-like dicts, with JSON-path pointers."""
    if depth > 5:
        return []
    if isinstance(obj, list):
        if obj and all(isinstance(x, dict) for x in obj[:20]) and sum(1 for x in obj[:20] if looks_like_record(x)) >= max(1, min(3, len(obj[:20]))):
            return [(f"{prefix}[{i}]", x) for i, x in enumerate(obj) if isinstance(x, dict) and looks_like_record(x)]
        best = []
        for i, x in enumerate(obj[:50]):
            found = find_generic_records(x, f"{prefix}[{i}]", depth + 1)
            if len(found) > len(best):
                best = found
        return best
    if isinstance(obj, dict):
        # preferred known containers first
        for key in ("items", "records", "results", "data", "docs", "hits", "works", "entries", "publications", "result", "rows"):
            v = obj.get(key)
            if isinstance(v, list) and v:
                if sum(1 for x in v[:20] if isinstance(x, dict) and looks_like_record(x)) >= max(1, min(3, len(v[:20]))):
                    return [(f"{prefix}.{key}[{i}]", x) for i, x in enumerate(v) if isinstance(x, dict) and looks_like_record(x)]
            elif isinstance(v, dict):
                found = find_generic_records(v, f"{prefix}.{key}", depth + 1)
                if found:
                    return found
        if looks_like_record(obj):
            return [(prefix, obj)]
        best = []
        for k, v in obj.items():
            if k in ("author", "authors", "authorships", "editor", "editors"):
                continue
            found = find_generic_records(v, f"{prefix}.{k}", depth + 1)
            if len(found) > len(best):
                best = found
        return best
    return []


def extract_records(obj):
    """Return (schema, [(pointer, record)]) for a JSON response object."""
    if isinstance(obj, dict):
        err = check_error(obj)
        if err:
            raise ResponseError(err)
        # Crossref
        if isinstance(obj.get("message"), dict) and isinstance(obj["message"].get("items"), list):
            return "crossref", [(f"$.message.items[{i}]", r) for i, r in enumerate(obj["message"]["items"]) if isinstance(r, dict)]
        # Europe PMC
        rl = obj.get("resultList")
        if isinstance(rl, dict) and isinstance(rl.get("result"), list):
            return "europepmc", [(f"$.resultList.result[{i}]", r) for i, r in enumerate(rl["result"]) if isinstance(r, dict)]
        # PubMed esummary
        res = obj.get("result")
        if isinstance(res, dict) and "uids" in res:
            out = []
            for uid in (res.get("uids") or []):
                rec = res.get(str(uid))
                if isinstance(rec, dict):
                    out.append((f"$.result['{uid}']", rec))
            return "pubmed", out
        # OpenAlex
        if isinstance(obj.get("results"), list) and obj["results"] and any(
                isinstance(r, dict) and ("authorships" in r or "publication_year" in r or "primary_location" in r or "abstract_inverted_index" in r)
                for r in obj["results"][:20]):
            return "openalex", [(f"$.results[{i}]", r) for i, r in enumerate(obj["results"]) if isinstance(r, dict)]
        # Semantic Scholar
        if isinstance(obj.get("data"), list) and obj["data"] and any(
                isinstance(r, dict) and ("paperId" in r or "externalIds" in r or "citationCount" in r) for r in obj["data"][:20]):
            return "semantic_scholar", [(f"$.data[{i}]", r) for i, r in enumerate(obj["data"]) if isinstance(r, dict)]
        # generic wrapper with container key
        for key in ("existing_records", "existing", "imported_records", "imported", "works", "records", "items", "hits", "docs", "publications", "entries"):
            v = obj.get(key)
            if isinstance(v, list) and (not v or any(isinstance(x, dict) and looks_like_record(x) for x in v[:20])):
                return "generic", [(f"$.{key}[{i}]", r) for i, r in enumerate(v) if isinstance(r, dict)]
        if isinstance(obj.get("results"), list):
            return "generic", [(f"$.results[{i}]", r) for i, r in enumerate(obj["results"]) if isinstance(r, dict) and looks_like_record(r)]
        if isinstance(obj.get("data"), list):
            return "generic", [(f"$.data[{i}]", r) for i, r in enumerate(obj["data"]) if isinstance(r, dict) and looks_like_record(r)]
        if isinstance(obj.get("records"), list):
            return "generic", [(f"$.records[{i}]", r) for i, r in enumerate(obj["records"]) if isinstance(r, dict)]
        if isinstance(obj.get("items"), list):
            return "generic", [(f"$.items[{i}]", r) for i, r in enumerate(obj["items"]) if isinstance(r, dict)]
        if looks_like_record(obj):
            return "single_record", [("$", obj)]
    if isinstance(obj, list):
        if obj and all(isinstance(x, dict) for x in obj[:20]) and any(looks_like_record(x) for x in obj[:20]):
            return "list", [(f"$[{i}]", r) for i, r in enumerate(obj) if isinstance(r, dict) and looks_like_record(r)]
        return "list_of_responses", []
    return "unknown", []


def parse_arxiv_xml(text: str):
    root = ET.fromstring(text)
    ns = {"a": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
    out = []
    for i, entry in enumerate(root.findall("a:entry", ns)):
        def t(tag):
            el = entry.find(tag, ns)
            return strip_html(el.text) if el is not None and el.text else ""
        rec = {
            "title": t("a:title"), "abstract": t("a:summary"), "published": t("a:published"),
            "id": t("a:id"), "doi": t("arxiv:doi"), "journal_ref": t("arxiv:journal_ref"),
            "authors": [{"name": (a.findtext("a:name", default="", namespaces=ns))}
                        for a in entry.findall("a:author", ns)],
            "type": "preprint",
        }
        out.append((f"$.feed.entry[{i}]", rec))
    return out


def load_jsonl(text: str):
    objs = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            objs.append(json.loads(line))
        except Exception:  # noqa: BLE001
            continue
    return objs


def extract_queries(obj):
    """Query string(s) embedded in a response wrapper."""
    out = []
    if not isinstance(obj, dict):
        return out
    for p in ("query", "search_query", "searchQuery", "request.query", "request_query", "request.q", "q", "search"):
        cur = obj
        ok = True
        for part in p.split("."):
            if isinstance(cur, dict) and part in cur:
                cur = cur[part]
            else:
                ok = False
                break
        if ok and isinstance(cur, str) and cur.strip():
            out.append(cur.strip())
    for container in ("request", "meta", "query", "search"):
        c = obj.get(container)
        if isinstance(c, dict):
            for k in ("query", "q", "search", "term", "query_string", "searchQuery"):
                if isinstance(c.get(k), str) and c[k].strip():
                    out.append(c[k].strip())
    return out


def load_query_logs(input_dir: Path, brief) -> dict:
    """Parse query-log files into {by_file: {basename: [queries]}, by_db: {db: [queries]}, entries: []}."""
    by_file, by_db, entries = {}, {}, []
    for f in brief.get("files", []):
        if f["kind"] != "query_log":
            continue
        p = input_dir / f["path"]
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            continue
        objs = []
        try:
            data = json.loads(text)
            objs = data if isinstance(data, list) else [data]
        except Exception:  # noqa: BLE001
            objs = load_jsonl(text)
        for obj in objs:
            if isinstance(obj, dict) and isinstance(obj.get("queries"), list):
                for q in obj["queries"]:
                    objs.append(q)
                continue
            if not isinstance(obj, dict):
                continue
            # mapping db -> [queries] or db -> "query"
            if not any(k in obj for k in ("query", "q", "search", "term", "query_string", "sql", "url", "endpoint")):
                for k, v in obj.items():
                    db = norm_db(k, k)
                    vals = v if isinstance(v, list) else [v]
                    for item in vals:
                        if isinstance(item, str) and item.strip():
                            by_db.setdefault(db, []).append(item.strip())
                            entries.append({"db": db, "query": item.strip(), "source_log": f["path"]})
                        elif isinstance(item, dict) and isinstance(item.get("query"), str):
                            by_db.setdefault(db, []).append(item["query"].strip())
                            entries.append({"db": db, "query": item["query"].strip(), "source_log": f["path"]})
                continue
            db = norm_db(str(obj.get("db") or obj.get("database") or obj.get("source") or obj.get("database_name") or ""), "")
            q = obj.get("query") or obj.get("q") or obj.get("search") or obj.get("term") or obj.get("query_string") or obj.get("sql") or ""
            q = q.strip() if isinstance(q, str) else ""
            file_ref = obj.get("file") or obj.get("response_file") or obj.get("source_file") or obj.get("path") or ""
            entry = {"db": db, "query": q, "source_log": f["path"], "file": file_ref,
                     "executed_at": obj.get("executed_at") or obj.get("time") or obj.get("timestamp") or obj.get("date"),
                     "n_results": obj.get("n_results") or obj.get("records") or obj.get("count") or obj.get("total") or obj.get("hitCount")}
            entries.append(entry)
            if file_ref:
                by_file.setdefault(Path(str(file_ref)).name, []).append(q)
            elif db and q:
                by_db.setdefault(db, []).append(q)
    return {"by_file": by_file, "by_db": by_db, "entries": entries}


def parse_file(p: Path, kind: str, db_hint: str, qlogs):
    """Returns (status, schema, db, records[], error)."""
    suffix = p.suffix.lower()
    name = p.name
    is_existing = (kind == "existing")
    fallback_db = "existing_state" if is_existing else norm_db(db_hint, "")
    try:
        if suffix == ".csv" or suffix == ".tsv":
            delim = "\t" if suffix == ".tsv" else ","
            with p.open("r", encoding="utf-8", errors="replace", newline="") as fh:
                rows = list(csv.DictReader(fh, delimiter=delim))
            recs = [(f"$.row[{i}]", r) for i, r in enumerate(rows)]
            db = fallback_db or norm_db("", "csv_" + p.stem)
            return ("ok" if recs else "empty"), "csv", db, recs, ""
        text = p.read_text(encoding="utf-8", errors="replace")
        if suffix == ".xml":
            try:
                recs = parse_arxiv_xml(text)
            except Exception as exc:  # noqa: BLE001
                return "parse_error", "xml", fallback_db or "unknown", [], f"XML parse failed: {exc}"
            db = fallback_db or "arxiv"
            return ("ok" if recs else "empty"), "arxiv_atom", db, recs, ""
        if suffix in (".jsonl", ".ndjson"):
            objs = load_jsonl(text)
        else:
            try:
                objs = [json.loads(text)]
            except Exception as exc:  # noqa: BLE001
                return "parse_error", "json", fallback_db or "unknown", [], f"JSON parse failed: {exc}"
        # JSONL pages vs records
        all_recs, schema, db_guess, emb_queries = [], "", "", []
        if suffix in (".jsonl", ".ndjson") and objs and all(isinstance(o, dict) for o in objs):
            wrapper_like = any(any(k in o for k in ("message", "resultList", "results", "data", "result", "records", "items")) for o in objs)
            if not wrapper_like and all(looks_like_record(o) for o in objs[:5]):
                all_recs = [(f"$[{i}]", o) for i, o in enumerate(objs)]
                schema, db_guess = "jsonl_records", ""
            else:
                for pi, o in enumerate(objs):
                    try:
                        sch, recs = extract_records(o)
                    except ResponseError as exc:
                        return "error", "jsonl", fallback_db or "unknown", [], str(exc)
                    schema = schema or sch
                    emb_queries += extract_queries(o)
                    all_recs += [(f"$[{pi}]" + ptr[1:], r) for ptr, r in recs]
        else:
            first_obj = objs[0] if objs else None
            if isinstance(first_obj, list):
                # list of page responses or records
                for pi, o in enumerate(first_obj):
                    try:
                        sch, recs = extract_records(o) if not looks_like_record(o) else ("list", [(f"$[{pi}]", o)])
                    except ResponseError as exc:
                        return "error", "json", fallback_db or "unknown", [], str(exc)
                    schema = schema or sch
                    all_recs += [(f"$[{pi}]" + ptr[1:], r) for ptr, r in recs]
            else:
                try:
                    schema, all_recs = extract_records(first_obj)
                except ResponseError as exc:
                    return "error", "json", fallback_db or "unknown", [], str(exc)
                emb_queries += extract_queries(first_obj)
                if schema == "list_of_responses":
                    for pi, o in enumerate(first_obj):
                        try:
                            sch, recs = extract_records(o)
                        except ResponseError as exc:
                            return "error", "json", fallback_db or "unknown", [], str(exc)
                        all_recs += [(f"$[{pi}]" + ptr[1:], r) for ptr, r in recs]
        if not schema:
            schema = "unknown"
        db = fallback_db or SCHEMA_DB.get(schema, "") or norm_db("", "db_" + re.sub(r"[^a-z0-9]+", "_", p.stem.lower()))
        # attach queries: per-file log > embedded > per-db log
        fname = p.name
        file_queries = list(qlogs["by_file"].get(fname, [])) or emb_queries
        db_queries = qlogs["by_db"].get(db, [])
        records = []
        for idx, (ptr, raw) in enumerate(all_recs):
            try:
                rec = parse_record(raw, db if not is_existing else "existing_state")
            except Exception as exc:  # noqa: BLE001
                rec = {"title": "", "missing": FIELDS, "_parse_error": str(exc)}
            query = file_queries[0] if file_queries else (db_queries[0] if db_queries else "")
            rec.update({
                "db": fallback_db or db,
                "origin": "existing_state" if is_existing else "new",
                "provenance": {"file": "", "pointer": ptr, "query": query,
                               "retrieved_at": None, "row": idx, "embedded_queries": file_queries[:5],
                               "db_queries": db_queries[:5]},
                "schema": schema,
            })
            records.append(rec)
        return ("ok" if records else "empty"), schema, (fallback_db or db), [(ptr, r) for ptr, r in zip([x[0] for x in all_recs], records)], ""
    except Exception as exc:  # noqa: BLE001
        return "parse_error", suffix.lstrip("."), fallback_db or "unknown", [], str(exc)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--brief", default="/app/work/case_brief.json")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default=None)
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(errors="replace")
        except Exception:  # noqa: BLE001
            pass
    args = ap.parse_args()
    inp = Path(args.input)
    work = Path(args.work)
    brief = json.loads(Path(args.brief).read_text(encoding="utf-8"))
    qlogs = load_query_logs(inp, brief)

    report_files = []
    all_records = []
    per_db = {}
    counter = 0
    for fmeta in brief.get("files", []):
        if fmeta["kind"] not in ("response", "existing"):
            continue
        p = inp / fmeta["path"]
        if not p.exists():
            report_files.append({"file": fmeta["path"], "kind": fmeta["kind"], "status": "missing_file",
                                 "records": 0, "db": fmeta.get("db_hint") or "", "schema": "", "error": "file not found"})
            continue
        status, schema, db, recs, err = parse_file(p, fmeta["kind"], fmeta.get("db_hint") or "", qlogs)
        for ptr, rec in recs:
            counter += 1
            rec["record_uid"] = f"{db}:{counter:05d}"
            rec["provenance"]["file"] = fmeta["path"]
            rec["provenance"]["pointer"] = ptr
            # dedupe per-db record? keep both: raw record order is preserved
            all_records.append(rec)
        per_db.setdefault(db, {"files": 0, "records": 0})
        per_db[db]["files"] += 1
        per_db[db]["records"] += len(recs)
        report_files.append({"file": fmeta["path"], "kind": fmeta["kind"], "status": status, "schema": schema,
                             "db": db, "records": len(recs), "error": err,
                             "query": (qlogs["by_file"].get(p.name) or [""])[0] if qlogs["by_file"].get(p.name) else ""})

    # attach per-file log entries that matched
    out_records = work / "records.jsonl"
    with out_records.open("w", encoding="utf-8") as fh:
        for r in all_records:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    failing = [r for r in report_files if r["status"] in ("error", "parse_error", "missing_file")]
    available_dbs = sorted([db for db, v in per_db.items() if v["records"] > 0])
    report = {
        "case_id": brief.get("case_id"),
        "files": report_files,
        "per_db": per_db,
        "available_dbs": available_dbs,
        "failed_files": failing,
        "totals": {"files": len(report_files), "records": len(all_records),
                   "new_records": sum(1 for r in all_records if r.get("origin") == "new"),
                   "existing_state_records": sum(1 for r in all_records if r.get("origin") == "existing_state")},
        "query_log": qlogs["entries"],
        "query_by_db": qlogs["by_db"],
    }
    out = Path(args.out) if args.out else work / "parse_report.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"NORMALIZE records={len(all_records)} (new={report['totals']['new_records']}, existing={report['totals']['existing_state_records']})")
    for r in report_files:
        print(f"  [{r['status']}] {r['file']} db={r['db']} schema={r['schema']} records={r['records']}" + (f" error={r['error'][:120]}" if r["error"] else ""))
    print(f"AVAILABLE DBS {available_dbs} | failed_files={len(failing)}")
    print(f"WROTE {out_records} and {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
