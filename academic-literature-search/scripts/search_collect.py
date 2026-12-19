#!/usr/bin/env python3
"""Step 2/3: collect and normalize search results (stored or live-ingested) into records.jsonl.

Sources:
  * every file classified `stored_results` in case_brief.json (/input)
  * every file under work/results/ (results the agent saved from runtime web/http/browser tools)
  * optionally --fetch: execute the query_plan URLs with urllib (only if the runtime permits
    network); raw responses are saved under work/results/fetch_<db>_<n>.json and recorded honestly
    (failure payloads included, never fabricated results).

Supports Crossref / Europe PMC / PubMed esummary / OpenAlex / Semantic Scholar / arXiv Atom /
generic record lists / web-search-style results ({title, url, snippet, ...}) / CSV / JSONL.

Writes:
  records.jsonl     canonical candidate records with provenance + query/round
  ingest_report.json per-file status, schema, db, counts, queries, failed files, totals
  query_log.json   queries seen (for evidence/history)

Usage:
  python3 search_collect.py --input /input --brief /app/work/case_brief.json --work /app/work
  python3 search_collect.py ... --fetch          # live mode (needs query_plan.json)
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

STOP = set("a an the of and or in on for to with from by at as is are was were be been being this that these those".split())

TYPE_MAP = {"journal-article": "article", "article": "article", "research-article": "article", "journal article": "article",
            "review": "review", "review-article": "review", "systematic-review": "review", "book-chapter": "book_chapter",
            "chapter": "book_chapter", "proceedings-article": "proceedings", "posted-content": "preprint", "preprint": "preprint",
            "dataset": "dataset", "book": "book", "erratum": "erratum", "retraction": "retraction"}


def strip_html(v) -> str:
    if v is None:
        return ""
    if isinstance(v, list):
        v = " ".join(strip_html(x) for x in v if x)
    if isinstance(v, dict):
        v = v.get("value") or v.get("name") or v.get("@value") or ""
    s = str(v)
    s = re.sub(r"(?s)<[^>]+>", " ", s)
    s = html.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


def norm_doi(v) -> str:
    if not v:
        return ""
    s = strip_html(v).lower()
    s = re.sub(r"^https?://(dx\.)?doi\.org/", "", s)
    s = re.sub(r"^doi:\s*", "", s)
    return s.strip().strip(".")


def norm_arxiv(v) -> str:
    if not v:
        return ""
    s = strip_html(v)
    s = re.sub(r"^https?://arxiv\.org/(abs|pdf)/", "", s, flags=re.I)
    s = re.sub(r"^arxiv:\s*", "", s, flags=re.I)
    s = re.sub(r"\.pdf$", "", s, flags=re.I)
    return re.sub(r"v\d+$", "", s).strip()


def parse_year(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        y = int(v)
        return y if 1000 < y < 3000 else None
    m = re.search(r"(1[5-9]\d{2}|20\d{2}|21\d{2})", str(v))
    return int(m.group(1)) if m else None


def get_any(rec, paths, default=None):
    if not isinstance(rec, dict):
        return default
    for p in paths:
        cur = rec
        ok = True
        for part in p.split("."):
            if isinstance(cur, dict):
                if part in cur:
                    cur = cur[part]
                else:
                    hit = next((k for k in cur if isinstance(k, str) and k.lower() == part.lower()), None)
                    if hit is None:
                        ok = False
                        break
                    cur = cur[hit]
            elif isinstance(cur, list) and part.isdigit():
                i = int(part)
                if i < len(cur):
                    cur = cur[i]
                else:
                    ok = False
                    break
            else:
                ok = False
                break
        if ok and cur not in (None, "", [], {}):
            return cur
    return default


def split_name(name: str):
    name = strip_html(name).strip().strip(",")
    if not name:
        return None
    if "," in name:
        fam, giv = [x.strip() for x in name.split(",", 1)]
        return {"family": fam, "given": giv, "name": f"{giv} {fam}".strip()}
    toks = name.split()
    if len(toks) >= 2 and len(toks[-1]) <= 3 and toks[-1].replace(".", "").isupper():
        return {"family": " ".join(toks[:-1]), "given": toks[-1], "name": name}
    if len(toks) >= 2:
        return {"family": toks[-1], "given": " ".join(toks[:-1]), "name": name}
    return {"family": toks[0], "given": "", "name": name}


def parse_authors(rec):
    raw = get_any(rec, ["authors", "author", "authorships", "creators"])
    out = []
    if isinstance(raw, list):
        for a in raw:
            if isinstance(a, str):
                pa = split_name(a)
            elif isinstance(a, dict):
                src = a.get("author") if isinstance(a.get("author"), dict) else a
                family = src.get("family") or src.get("last_name") or src.get("familyName") or ""
                given = src.get("given") or src.get("first_name") or src.get("givenName") or ""
                nm = src.get("name") or src.get("display_name") or src.get("displayName") or ""
                if family or given:
                    pa = {"family": strip_html(family), "given": strip_html(given), "name": strip_html(nm or f"{given} {family}".strip())}
                else:
                    pa = split_name(nm) if nm else None
            else:
                pa = None
            if pa and pa.get("name"):
                out.append(pa)
    elif isinstance(raw, str):
        for part in re.split(r";|\band\b", raw) if ";" in raw or " and " in raw else raw.split(","):
            part = part.strip().rstrip(".")
            if part:
                pa = split_name(part)
                if pa:
                    out.append(pa)
    if not out:
        for key in ("authorString", "authors_string"):
            v = get_any(rec, [key])
            if isinstance(v, str):
                for part in v.split(","):
                    pa = split_name(part.strip().rstrip("."))
                    if pa:
                        out.append(pa)
                if out:
                    break
    seen, uniq = set(), []
    for a in out:
        k = (a.get("family", "").lower(), a.get("given", "").lower(), a.get("name", "").lower())
        if k not in seen:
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
        for k, m in TYPE_MAP.items():
            if k in s:
                return m
    s = str(vals[0]).lower()
    if "preprint" in s:
        return "preprint"
    if "article" in s or "journal" in s:
        return "article"
    return "other"


def invert_abstract(inv):
    if not isinstance(inv, dict):
        return ""
    pos = {}
    for w, ps in inv.items():
        if isinstance(ps, list):
            for p in ps:
                if isinstance(p, int):
                    pos[p] = w
    return " ".join(pos[k] for k in sorted(pos))


def parse_record(rec, db):
    title = strip_html(get_any(rec, ["title", "Title", "display_name", "name"]))
    doi = norm_doi(get_any(rec, ["DOI", "doi", "externalIds.DOI", "ids.doi", "doi_url"]))
    if not doi:
        for aid in (get_any(rec, ["articleids", "articleIds"]) or []):
            if isinstance(aid, dict) and str(aid.get("idtype", "")).lower() == "doi":
                doi = norm_doi(aid.get("value"))
                break
    pmid = ""
    m = re.search(r"\d{4,9}", str(get_any(rec, ["pmid", "PMID", "externalIds.PubMed", "ids.pmid"]) or ""))
    if m:
        pmid = m.group(0)
    else:
        for aid in (get_any(rec, ["articleids", "articleIds"]) or []):
            if isinstance(aid, dict) and str(aid.get("idtype", "")).lower() == "pubmed":
                mm = re.search(r"\d{4,9}", str(aid.get("value", "")))
                if mm:
                    pmid = mm.group(0)
    pmcid = ""
    m = re.search(r"PMC\d+", strip_html(get_any(rec, ["pmcid", "PMCID", "ids.pmcid", "externalIds.PMC"]) or "").upper())
    if m:
        pmcid = m.group(0)
    arxiv_id = norm_arxiv(get_any(rec, ["arxiv", "arXiv", "externalIds.ArXiv", "ids.arxiv"]))
    openalex_id = ""
    m = re.search(r"(W\d{5,})", strip_html(get_any(rec, ["openalex_id", "id", "ids.openalex"]) or ""))
    if db == "openalex" and m:
        openalex_id = m.group(1)
    elif get_any(rec, ["ids.openalex"]):
        mm = re.search(r"(W\d{5,})", str(get_any(rec, ["ids.openalex"])))
        openalex_id = mm.group(1) if mm else ""
    s2_id = strip_html(get_any(rec, ["paperId", "paper_id", "s2_id"]))
    authors = parse_authors(rec)
    venue = strip_html(get_any(rec, ["container-title", "journalTitle", "journal.name", "primary_location.source.display_name",
                                     "venue", "source", "journal", "host_venue.display_name", "publisher"]))
    year = parse_year(get_any(rec, ["publication_year", "pubYear", "year", "issued.date-parts", "published.date-parts",
                                    "published", "issued", "pubdate", "firstPublicationDate", "publication_date", "published_date"]))
    abstract = strip_html(get_any(rec, ["abstract", "abstractText", "snippet", "content", "summary", "description"]))
    if not abstract:
        abstract = strip_html(invert_abstract(get_any(rec, ["abstract_inverted_index"])))
    url = strip_html(get_any(rec, ["url", "URL", "link", "primary_location.landing_page_url", "openAccessPdf.url"]))
    if not url and doi:
        url = f"https://doi.org/{doi}"
    if not doi and url:
        m = re.search(r"10\.\d{4,9}/[^\s?#]+", url)
        if m:
            doi = norm_doi(m.group(0))
    keywords = get_any(rec, ["keywords", "concepts", "mesh"])
    if isinstance(keywords, list):
        keywords = "; ".join(strip_html(k.get("display_name") if isinstance(k, dict) else k) for k in keywords)
    keywords = strip_html(keywords)
    cited = get_any(rec, ["cited_by_count", "citedByCount", "is-referenced-by-count", "citationCount", "cited_by"])
    try:
        cited = int(cited) if cited is not None else None
    except (TypeError, ValueError):
        cited = None
    raw_type = get_any(rec, ["type", "pubType", "pubtype", "publicationTypes", "publication_type"])
    source_id = doi or (f"PMID:{pmid}" if pmid else "") or (f"PMC:{pmcid}" if pmcid else "") or \
        (f"ARXIV:{arxiv_id}" if arxiv_id else "") or openalex_id or s2_id or url or \
        ("title:" + hashlib.sha1((title or "").lower().encode()).hexdigest()[:12])
    out = {"title": title, "doi": doi, "pmid": pmid, "pmcid": pmcid, "arxiv_id": arxiv_id, "openalex_id": openalex_id,
           "s2_id": s2_id, "authors": authors, "author_names": [a["name"] for a in authors],
           "year": year, "venue": venue, "type": parse_type(raw_type), "type_raw": strip_html(raw_type),
           "abstract": abstract, "url": url, "keywords": keywords, "cited_by": cited, "source_id": source_id}
    out["missing"] = [f for f in ("title", "doi", "authors", "year", "venue", "abstract") if not out.get(f)]
    return out


def looks_like_record(d):
    if not isinstance(d, dict) or len(d) < 2:
        return False
    keys = {str(k).lower() for k in d}
    if keys <= {"given", "family", "name", "affiliation", "orcid", "display_name", "author"}:
        return False
    return bool(keys & {"title", "display_name", "name"}) and bool(keys & {"doi", "year", "url", "abstract", "snippet", "authors", "author", "published", "venue", "source"})


class RespError(Exception):
    pass


def check_error(obj):
    if not isinstance(obj, dict):
        return ""
    err = obj.get("error")
    if isinstance(err, dict):
        return json.dumps(err, ensure_ascii=False)[:300]
    if isinstance(err, str) and err.strip() and not obj.get("results") and not obj.get("data"):
        return err[:300]
    status = obj.get("status")
    if isinstance(status, int) and 400 <= status < 600:
        return f"HTTP {status}: {str(obj.get('message', ''))[:200]}"
    msg = obj.get("message")
    if isinstance(msg, str) and any(t in msg.lower() for t in ("rate limit", "too many", "quota", "unauthorized", "forbidden", "timeout", "unavailable", "error")):
        return msg[:300]
    return ""


def extract_records(obj):
    if isinstance(obj, dict):
        err = check_error(obj)
        if err:
            raise RespError(err)
        if isinstance(obj.get("message"), dict) and isinstance(obj["message"].get("items"), list):
            return "crossref", [(f"$.message.items[{i}]", r) for i, r in enumerate(obj["message"]["items"]) if isinstance(r, dict)]
        rl = obj.get("resultList")
        if isinstance(rl, dict) and isinstance(rl.get("result"), list):
            return "europepmc", [(f"$.resultList.result[{i}]", r) for i, r in enumerate(rl["result"]) if isinstance(r, dict)]
        res = obj.get("result")
        if isinstance(res, dict) and "uids" in res:
            out = [(f"$.result['{u}']", res[str(u)]) for u in (res.get("uids") or []) if isinstance(res.get(str(u)), dict)]
            return "pubmed", out
        if isinstance(obj.get("results"), list) and obj["results"] and any(
                isinstance(r, dict) and ("authorships" in r or "publication_year" in r or "primary_location" in r) for r in obj["results"][:20]):
            return "openalex", [(f"$.results[{i}]", r) for i, r in enumerate(obj["results"]) if isinstance(r, dict)]
        if isinstance(obj.get("data"), list) and obj["data"] and any(
                isinstance(r, dict) and ("paperId" in r or "externalIds" in r) for r in obj["data"][:20]):
            return "semantic_scholar", [(f"$.data[{i}]", r) for i, r in enumerate(obj["data"]) if isinstance(r, dict)]
        for key in ("results", "data", "records", "items", "hits", "works", "docs", "entries", "candidates", "organic_results"):
            v = obj.get(key)
            if isinstance(v, list) and v and any(isinstance(r, dict) and looks_like_record(r) for r in v[:20]):
                return "generic", [(f"$.{key}[{i}]", r) for i, r in enumerate(v) if isinstance(r, dict)]
            if isinstance(v, dict) and isinstance(v.get("hits"), list) and v["hits"] and looks_like_record(v["hits"][0] if isinstance(v["hits"][0], dict) else {}):
                return "generic", [(f"$.{key}.hits[{i}]", (r.get("_source") if isinstance(r, dict) and isinstance(r.get("_source"), dict) else r))
                                   for i, r in enumerate(v["hits"])]
        if looks_like_record(obj):
            return "single_record", [("$", obj)]
    if isinstance(obj, list):
        if obj and all(isinstance(x, dict) for x in obj[:20]) and any(looks_like_record(x) for x in obj[:20]):
            return "list", [(f"$[{i}]", r) for i, r in enumerate(obj) if isinstance(r, dict) and looks_like_record(r)]
        if obj and all(isinstance(x, dict) for x in obj[:20]):
            # maybe a list of page responses
            all_recs, schema = [], "unknown"
            for pi, o in enumerate(obj):
                try:
                    sch, recs = extract_records(o)
                except RespError as exc:
                    raise exc
                schema = schema if schema != "unknown" else sch
                all_recs += [(f"$[{pi}]" + p[1:], r) for p, r in recs]
            return schema, all_recs
    return "unknown", []


def parse_arxiv_xml(text: str):
    root = ET.fromstring(text)
    ns = {"a": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
    out = []
    for i, entry in enumerate(root.findall("a:entry", ns)):
        def t(tag):
            el = entry.find(tag, ns)
            return strip_html(el.text) if el is not None and el.text else ""
        rec = {"title": t("a:title"), "abstract": t("a:summary"), "published": t("a:published"),
               "id": t("a:id"), "doi": t("arxiv:doi"), "journal_ref": t("arxiv:journal_ref"),
               "authors": [{"name": a.findtext("a:name", default="", namespaces=ns)} for a in entry.findall("a:author", ns)],
               "type": "preprint"}
        out.append((f"$.feed.entry[{i}]", rec))
    return out


def extract_query(obj):
    if not isinstance(obj, dict):
        return ""
    for p in ("query", "search_query", "searchQuery", "request.query", "request.q", "q", "search"):
        cur = obj
        ok = True
        for part in p.split("."):
            if isinstance(cur, dict) and part in cur:
                cur = cur[part]
            else:
                ok = False
                break
        if ok and isinstance(cur, str) and cur.strip():
            return cur.strip()
    for c in ("request", "meta", "query", "search"):
        v = obj.get(c)
        if isinstance(v, dict):
            for k in ("query", "q", "search", "term", "query_string"):
                if isinstance(v.get(k), str) and v[k].strip():
                    return v[k].strip()
    return ""


def load_query_logs(input_dir: Path, brief):
    by_file, by_db, entries = {}, {}, []
    for f in brief.get("files", []):
        if f.get("kind") != "query_logs":
            continue
        p = input_dir / f["path"]
        if not p.exists():
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
            try:
                data = json.loads(text)
                objs = data if isinstance(data, list) else [data]
            except Exception:  # noqa: BLE001
                objs = [json.loads(l) for l in text.splitlines() if l.strip()]
        except Exception:  # noqa: BLE001
            continue
        for obj in objs:
            if isinstance(obj, dict) and isinstance(obj.get("queries"), list):
                for q in obj["queries"]:
                    if isinstance(q, dict):
                        db = str(q.get("db") or q.get("database") or "")
                        qq = str(q.get("query") or q.get("q") or "")
                        fr = str(q.get("file") or q.get("response_file") or "")
                        entries.append({"db": db, "query": qq, "file": fr, "source_log": f["path"]})
                        if fr:
                            by_file.setdefault(Path(fr).name, []).append(qq)
                        elif db and qq:
                            by_db.setdefault(db, []).append(qq)
                    elif isinstance(q, str):
                        entries.append({"db": "", "query": q, "source_log": f["path"]})
                continue
            if not isinstance(obj, dict):
                continue
            if not any(k in obj for k in ("query", "q", "search", "term", "query_string")):
                for k, v in obj.items():
                    vals = v if isinstance(v, list) else [v]
                    for item in vals:
                        if isinstance(item, str) and item.strip():
                            by_db.setdefault(k, []).append(item.strip())
                            entries.append({"db": k, "query": item.strip(), "source_log": f["path"]})
                        elif isinstance(item, dict) and isinstance(item.get("query"), str):
                            by_db.setdefault(k, []).append(item["query"].strip())
                            entries.append({"db": k, "query": item["query"].strip(), "source_log": f["path"]})
                continue
            db = str(obj.get("db") or obj.get("database") or obj.get("source") or "")
            q = str(obj.get("query") or obj.get("q") or obj.get("search") or obj.get("term") or obj.get("query_string") or "")
            fr = str(obj.get("file") or obj.get("response_file") or obj.get("source_file") or "")
            rnd = obj.get("round")
            entries.append({"db": db, "query": q, "file": fr, "round": rnd, "source_log": f["path"],
                            "executed_at": obj.get("executed_at") or obj.get("time") or obj.get("timestamp") or obj.get("date"),
                            "n_results": obj.get("n_results") or obj.get("records") or obj.get("count")})
            if fr:
                by_file.setdefault(Path(fr).name, []).append(q)
            elif db and q:
                by_db.setdefault(db, []).append(q)
    return {"by_file": by_file, "by_db": by_db, "entries": entries}


def parse_file(p: Path, db_hint: str, qlogs):
    """-> (status, schema, db, [(pointer, record)], error, query)"""
    suffix = p.suffix.lower()
    try:
        if suffix in (".csv", ".tsv"):
            delim = "\t" if suffix == ".tsv" else ","
            with p.open("r", encoding="utf-8", errors="replace", newline="") as fh:
                rows = list(csv.DictReader(fh, delimiter=delim))
            recs = [(f"$.row[{i}]", r) for i, r in enumerate(rows)]
            db = db_hint or "csv"
            return ("ok" if recs else "empty"), "csv", db, recs, "", ""
        text = p.read_text(encoding="utf-8", errors="replace")
        if suffix == ".xml":
            try:
                recs = parse_arxiv_xml(text)
            except Exception as exc:  # noqa: BLE001
                return "parse_error", "xml", db_hint or "unknown", [], f"XML parse failed: {exc}", ""
            return ("ok" if recs else "empty"), "arxiv_atom", db_hint or "arxiv", recs, "", ""
        if suffix in (".jsonl", ".ndjson"):
            objs = []
            for line in text.splitlines():
                if line.strip():
                    try:
                        objs.append(json.loads(line))
                    except Exception:  # noqa: BLE001
                        pass
        else:
            try:
                objs = [json.loads(text)]
            except Exception as exc:  # noqa: BLE001
                return "parse_error", "json", db_hint or "unknown", [], f"JSON parse failed: {exc}", ""
        all_recs, schema, emb = [], "", ""
        if objs and all(isinstance(o, dict) for o in objs) and all(looks_like_record(o) for o in objs[:5]):
            all_recs = [(f"$[{i}]", o) for i, o in enumerate(objs)]
            schema = "jsonl_records"
        else:
            for pi, o in enumerate(objs):
                try:
                    sch, recs = extract_records(o)
                except RespError as exc:
                    return "error", "json", db_hint or "unknown", [], str(exc), ""
                schema = schema or sch
                emb = emb or extract_query(o)
                all_recs += [(f"$[{pi}]" + p2[1:], r) for p2, r in recs]
        if not schema:
            schema = "unknown"
        db = db_hint or {"crossref": "crossref", "europepmc": "europepmc", "pubmed": "pubmed", "openalex": "openalex",
                         "semantic_scholar": "semantic_scholar", "arxiv": "arxiv", "list": "list", "generic": "list",
                         "jsonl_records": "list", "csv": "csv"}.get(schema, "db_" + re.sub(r"[^a-z0-9]+", "_", p.stem.lower()))
        fname = p.name
        file_q = qlogs["by_file"].get(fname, [])
        query = file_q[0] if file_q else (emb or (qlogs["by_db"].get(db, [""])[0] if qlogs["by_db"].get(db) else ""))
        records = []
        for ptr, raw in all_recs:
            try:
                rec = parse_record(raw, db)
            except Exception as exc:  # noqa: BLE001
                rec = {"title": "", "missing": ["title"], "_parse_error": str(exc)}
            rec["db"] = db
            rec["provenance"] = {"file": p.name, "pointer": ptr, "query": query, "round": None,
                                 "retrieved_at": None, "embedded_query": emb}
            records.append(rec)
        return ("ok" if records else "empty"), schema, db, [(ptr, r) for ptr, r in zip([x[0] for x in all_recs], records)], "", query
    except Exception as exc:  # noqa: BLE001
        return "parse_error", suffix.lstrip("."), db_hint or "unknown", [], str(exc), ""


def fetch_live(query_plan, work: Path, max_queries_per_db=1, timeout=25):
    """Execute query URLs with urllib; save raw responses/errors under work/results/."""
    res_dir = work / "results"
    res_dir.mkdir(exist_ok=True)
    results = []
    for d in query_plan.get("databases", []):
        urls = [d.get("url")] if d.get("url") else []
        db = d.get("db", "unknown")
        for n, url in enumerate(urls[:max_queries_per_db], 1):
            out = res_dir / f"fetch_{db}_{n}.json"
            if out.exists():
                results.append({"db": db, "url": url, "status": "already_ingested", "file": str(out)})
                continue
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "academic-search-skill/1.0 (mailto:research@example.org)"})
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    body = resp.read()
                out.write_bytes(body)
                results.append({"db": db, "url": url, "status": "ok", "file": str(out), "bytes": len(body)})
            except Exception as exc:  # noqa: BLE001
                err = {"db": db, "url": url, "error": str(exc)[:500], "status": "fetch_error"}
                out.write_text(json.dumps(err, ensure_ascii=False, indent=2), encoding="utf-8")
                results.append({"db": db, "url": url, "status": "fetch_error", "file": str(out), "error": str(exc)[:200]})
            time.sleep(0.5)
    return results


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--brief", default="/app/work/case_brief.json")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--fetch", action="store_true", help="execute query_plan URLs with urllib (requires network/permission)")
    ap.add_argument("--max-fetch", type=int, default=1, help="max queries per database in --fetch mode")
    args = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(errors="replace")
        except Exception:  # noqa: BLE001
            pass
    inp = Path(args.input)
    work = Path(args.work)
    brief = json.loads(Path(args.brief).read_text(encoding="utf-8"))
    qlogs = load_query_logs(inp, brief)

    fetch_results = []
    if args.fetch:
        plan_path = work / "query_plan.json"
        if plan_path.exists():
            fetch_results = fetch_live(json.loads(plan_path.read_text(encoding="utf-8")), work, args.max_fetch)
        else:
            print("WARN: --fetch requested but work/query_plan.json is missing; run plan_queries.py first")
            fetch_results = [{"status": "no_query_plan"}]

    # gather files: brief stored results + work/results/*
    to_parse = []
    for fmeta in brief.get("files", []):
        if fmeta.get("kind") != "stored_results":
            continue
        p = inp / fmeta["path"]
        if p.exists():
            to_parse.append((p, fmeta.get("db_hint") or "", fmeta["path"]))
    res_dir = work / "results"
    if res_dir.exists():
        for p in sorted(res_dir.glob("*")):
            if p.is_file() and p.suffix.lower() in (".json", ".jsonl", ".ndjson", ".xml", ".csv", ".tsv"):
                db = (re.sub(r"^(fetch_|ingest_)", "", p.stem).split("_")[0] if p.stem.lower().startswith(("fetch_", "ingest_")) else "")
                to_parse.append((p, db, str(p.relative_to(work))))

    report_files, all_records, per_db, counter = [], [], {}, 0
    for p, db_hint, label in to_parse:
        status, schema, db, recs, err, query = parse_file(p, db_hint, qlogs)
        for ptr, rec in recs:
            counter += 1
            rec["rid"] = f"{db}:{counter:05d}"
            rec["provenance"]["file"] = label
            rec["provenance"]["pointer"] = ptr
            all_records.append(rec)
        per_db.setdefault(db, {"files": 0, "records": 0})
        per_db[db]["files"] += 1
        per_db[db]["records"] += len(recs)
        report_files.append({"file": label, "db": db, "schema": schema, "status": status, "records": len(recs),
                             "error": err, "query": query})

    with (work / "records.jsonl").open("w", encoding="utf-8") as fh:
        for r in all_records:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    failed = [r for r in report_files if r["status"] in ("error", "parse_error", "missing_file")]
    ingest = {
        "case_id": brief.get("case_id"),
        "files": report_files,
        "per_db": per_db,
        "available_dbs": sorted([db for db, v in per_db.items() if v["records"] > 0]),
        "failed_files": failed,
        "totals": {"files": len(report_files), "records": len(all_records)},
        "query_log": qlogs["entries"],
        "query_by_db": qlogs["by_db"],
        "live_fetch": fetch_results,
        "mode": "stored_results" if brief.get("has_stored_results") else ("live_fetch" if fetch_results else "no_results_found"),
    }
    (work / "ingest_report.json").write_text(json.dumps(ingest, ensure_ascii=False, indent=2), encoding="utf-8")
    # query evidence log: aggregate queries from entries (including per-file entries) + by_db
    qbd = {}
    for e in qlogs["entries"]:
        if e.get("db") and e.get("query"):
            qbd.setdefault(str(e["db"]), [])
            if e["query"] not in qbd[str(e["db"])]:
                qbd[str(e["db"])].append(e["query"])
    for db, qs in qlogs["by_db"].items():
        for q in qs:
            if q:
                qbd.setdefault(db, [])
                if q not in qbd[db]:
                    qbd[db].append(q)
    ingest["queries_by_db"] = qbd
    (work / "ingest_report.json").write_text(json.dumps(ingest, ensure_ascii=False, indent=2), encoding="utf-8")
    qjson = {
        "case_id": brief.get("case_id"),
        "execution_mode": ingest["mode"],
        "query_log_entries": qlogs["entries"],
        "queries_by_db": qbd,
        "per_db_record_counts": {db: v["records"] for db, v in per_db.items()},
        "live_fetch": fetch_results,
        "note": "Queries come from supplied query logs/embedded request fields or from the live fetch log; records without an attached query keep query=''.",
    }
    (work / "evidence_log.json").write_text(json.dumps(qjson, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"COLLECT records={len(all_records)} files={len(report_files)} failed={len(failed)} mode={ingest['mode']}")
    for r in report_files:
        print(f"  [{r['status']}] {r['file']} db={r['db']} schema={r['schema']} records={r['records']}" + (f" error={r['error'][:120]}" if r["error"] else ""))
    if not all_records:
        print("NO RECORDS: provide stored results under /input or save runtime search output under work/results/ (or use --fetch if permitted), then rerun.")
    print(f"WROTE {work}/records.jsonl, ingest_report.json, evidence_log.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
