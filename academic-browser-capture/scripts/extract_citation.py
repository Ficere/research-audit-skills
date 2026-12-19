#!/usr/bin/env python3
"""Extract the *current paper* citation record and its reference list from parsed
pages, with field-level provenance, reference/stance exclusion and dedupe.

Inputs:  <work>/pages.json, <work>/sources.json (optional PDF fallback), <input>/case.json
Outputs: <work>/citation.json      primary paper record (field -> value + evidence)
         <work>/citations.json     all article-like records (batch collection)
         <work>/references.json    deduped reference entries with provenance
         <work>/library_ris.txt        library-ready RIS for primary + references
         <work>/citation_extract.log
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys

sys.dont_write_bytecode = True
from pathlib import Path

from srclib import jdump, jload, norm_quote, norm_ws

PRIORITY_NOTE = "publisher meta > schema.org JSON-LD > visible main text; conflicts kept"
DOI_RX = re.compile(r"10\.\d{4,9}/[-._;()/:A-Za-z0-9<>]+")
YEAR_RX = re.compile(r"\b(1[5-9]\d{2}|20\d{2})\b")
ARTICLE_TYPES = re.compile(r"(scholarlyarticle|article|medicalscholarlyarticle|report|review)", re.I)


# ------------------------------------------------------------------ helpers
def norm_title(s: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", (s or "").lower()).strip()


def clean_doi(v: str) -> str:
    v = (v or "").strip()
    m = DOI_RX.search(v)
    if not m:
        return ""
    d = m.group(0).rstrip(".,;:)]}>\"'")
    return d


def doi_checksum_note(doi: str) -> dict:
    """Syntax check + optional mod-11 check for numeric suffixes (Crossref legacy)."""
    out = {"value": doi, "syntax_valid": bool(re.match(r"^10\.\d{4,9}/\S+$", doi or "")),
           "checksum": "not_applicable"}
    m = re.match(r"^10\.\d{4,9}/(\d{7}[\dXx])$", doi or "")
    if m:
        suf = m.group(1).upper()
        total = sum(int(c) * (8 - i) for i, c in enumerate(suf[:7]))
        rem = total % 11
        chk = "X" if rem == 10 else str(rem)
        out["checksum"] = "valid" if chk == suf[7] else f"invalid(expected {chk})"
    return out


def parse_people(names):
    out = []
    for n in names if isinstance(names, list) else [names]:
        if isinstance(n, dict):
            given = n.get("givenName") or n.get("given") or ""
            family = n.get("familyName") or n.get("family") or ""
            full = n.get("name") or " ".join(x for x in (given, family) if x)
            aff = n.get("affiliation")
            if isinstance(aff, list):
                aff = "; ".join(a.get("name", "") if isinstance(a, dict) else str(a) for a in aff)
            if isinstance(aff, dict):
                aff = aff.get("name", "")
            rec = {"family": family, "given": given, "full": norm_ws(full)}
            if aff:
                rec["affiliation"] = norm_ws(str(aff))[:200]
            out.append(rec)
        else:
            full = norm_ws(str(n))
            if not full:
                continue
            if "," in full:
                parts = [p.strip() for p in full.split(",", 1)]
                out.append({"family": parts[0], "given": parts[1], "full": f"{parts[1]} {parts[0]}".strip()})
            else:
                toks = full.split()
                fam = toks[-1] if toks else full
                giv = " ".join(toks[:-1])
                out.append({"family": fam, "given": giv, "full": full})
    # dedupe on full name
    seen, uniq = set(), []
    for a in out:
        k = norm_quote(a.get("full", ""))
        if k and k not in seen:
            seen.add(k)
            uniq.append(a)
    return uniq


def author_full(a: dict) -> str:
    if a.get("given") and a.get("family"):
        return f"{a['family']} {a['given']}"
    return a.get("full") or a.get("family") or ""


def locator_for_block(page_id, block, quote):
    q = norm_ws(quote)
    i = block["text"].find(q)
    if i < 0:
        i = block["text"].lower().find(q.lower())
    if i < 0:
        i = 0
    return {"locator": f"{page_id}:{block['block_id']}@{i}-{i + len(q)}",
            "quote": block["text"][i:i + len(q)] or q[:200],
            "source_type": "html_block", "page_id": page_id,
            "block_id": block["block_id"], "section": block.get("section", ""),
            "dom_path": block.get("dom_path", "")}


class Candidates:
    def __init__(self):
        self.items = []

    def add(self, value, source, confidence, evidence, priority=50):
        if value is None:
            return
        if isinstance(value, str):
            value = norm_ws(value)
            if not value:
                return
        self.items.append({"value": value, "source": source, "confidence": confidence,
                           "evidence": evidence, "priority": priority})

    def choose(self, conflict_other=None):
        if not self.items:
            return None
        items = sorted(self.items, key=lambda x: x["priority"])
        best = items[0]
        alts = []
        best_key = norm_quote(str(best["value"]))
        for it in items[1:]:
            k = norm_quote(str(it["value"]))
            if k and k != best_key and k not in {norm_quote(str(a["value"])) for a in alts}:
                alts.append({"value": it["value"], "source": it["source"],
                             "evidence": it["evidence"], "confidence": it["confidence"]})
        rec = {"value": best["value"], "source": best["source"], "confidence": best["confidence"],
               "evidence": best["evidence"]}
        if alts:
            rec["conflicts"] = alts[:4]
            rec["conflict_note"] = "Sources disagree; chosen value follows field priority (" + PRIORITY_NOTE + ")."
        return rec


def meta_locator(page, key, value):
    for m in page.get("meta", {}).get("raw", []):
        if m["key"] == key and m["value"] == value:
            return {"locator": f"{page['page_id']}:meta[{key}]", "quote": value,
                    "source_type": "meta", "page_id": page["page_id"],
                    "dom_path": m.get("dom_path", f"meta[{key}]")}
    return {"locator": f"{page['page_id']}:meta[{key}]", "quote": value,
            "source_type": "meta", "page_id": page["page_id"], "dom_path": f"meta[{key}]"}


def jsonld_locator(page, item, json_path, quote):
    return {"locator": f"{page['page_id']}:jsonld#{item['index']}{json_path}", "quote": str(quote)[:400],
            "source_type": "jsonld", "page_id": page["page_id"],
            "dom_path": item.get("dom_path", "script[type=application/ld+json]")}


def all_meta(page, key):
    out = []
    for bucket in ("name", "property", "itemprop", "raw"):
        if bucket == "raw":
            for m in page.get("meta", {}).get("raw", []):
                if m["key"] == key:
                    out.append(m["value"])
        else:
            out.extend(page.get("meta", {}).get(bucket, {}).get(key, []))
    seen, uniq = set(), []
    for v in out:
        if v not in seen:
            seen.add(v)
            uniq.append(v)
    return uniq


def article_jsonld(page):
    out = []
    for it in page.get("jsonld", []):
        t = it.get("types")
        ts = " ".join(t) if isinstance(t, list) else str(t or "")
        if ARTICLE_TYPES.search(ts):
            out.append(it)
    return out


def is_article_page(page) -> bool:
    if not page or page.get("parse_error"):
        return False
    if all_meta(page, "citation_title") or article_jsonld(page):
        return True
    if page.get("n_blocks", 0) >= 4 and any(b["tag"] == "h1" for b in page.get("blocks", [])):
        return True
    return False


# ------------------------------------------------------------------ fields
def extract_one(page, references_raw_norm=None):
    pid = page["page_id"]
    blocks = page.get("blocks", [])
    refs_norm = references_raw_norm if references_raw_norm is not None else {
        norm_quote(r["raw"]) for r in page.get("references", [])}
    exclusions = []

    def block_by_id(bid):
        for b in blocks:
            if b["block_id"] == bid:
                return b
        return None

    def add_block_cand(cands, text, source, confidence, priority, bid=None):
        for b in (blocks if bid is None else [block_by_id(bid)]):
            if not b or not b.get("text"):
                continue
            if norm_ws(text) and norm_ws(text) in b["text"]:
                cands.add(text, source, confidence, locator_for_block(pid, b, text), priority)
                return True
        return False

    def is_reference_like(value):
        nq = norm_quote(value)
        return bool(nq) and any(nq == r or nq in r for r in refs_norm)

    # ---------------- title
    title = Candidates()
    for it in article_jsonld(page):
        d = it["data"]
        for key in ("headline", "name", "alternativeHeadline"):
            if isinstance(d.get(key), str):
                v = d[key]
                if is_reference_like(v):
                    exclusions.append({"candidate": v, "source": "jsonld", "reason": "matches a reference-list entry"})
                    continue
                title.add(v, f"jsonld[{it['index']}].{key}", "high",
                          jsonld_locator(page, it, f"$.{key}", v), 10 if key != "alternativeHeadline" else 12)
    for key in ("citation_title", "dc.title", "dcterms.title", "og:title", "twitter:title"):
        for v in all_meta(page, key):
            if is_reference_like(v):
                exclusions.append({"candidate": v, "source": f"meta[{key}]", "reason": "matches a reference-list entry"})
                continue
            title.add(v, f"meta[{key}]", "high" if key in ("citation_title", "dc.title") else "medium",
                      meta_locator(page, key, v), {"citation_title": 20, "dc.title": 22, "dcterms.title": 24}.get(key, 40))
    for b in blocks:
        if b["tag"] == "h1":
            v = b["text"]
            if is_reference_like(v):
                exclusions.append({"candidate": v, "source": "h1", "reason": "matches a reference-list entry"})
                continue
            title.add(v, f"h1@{b['block_id']}", "medium", locator_for_block(pid, b, v), 30)
            break
    if page.get("title_tag"):
        v = re.sub(r"\s+[|\-–—:]\s+[^|\-–—:]{2,40}$", "", page["title_tag"]).strip()
        if v and not is_reference_like(v):
            title.add(v, "title_tag", "low",
                      {"locator": f"{pid}:title", "quote": page["title_tag"][:300],
                       "source_type": "title_tag", "page_id": pid, "dom_path": "title"}, 60)
    title_rec = title.choose()
    title_ok = bool(title_rec and not is_reference_like(title_rec["value"]))

    # ---------------- authors
    authors = Candidates()
    ca = all_meta(page, "citation_author")
    if ca:
        authors.add(parse_people(ca), "meta[citation_author]", "high",
                    meta_locator(page, "citation_author", ca[0]), 10)
    for it in article_jsonld(page):
        auth = it["data"].get("author")
        if auth:
            people = parse_people(auth)
            authors.add(people, f"jsonld[{it['index']}].author", "high",
                        jsonld_locator(page, it, "$.author", json.dumps(auth, ensure_ascii=False)[:300]), 12)
    dc = all_meta(page, "dc.creator") + all_meta(page, "dcterms.creator")
    if dc:
        authors.add(parse_people(dc), "meta[dc.creator]", "medium", meta_locator(page, "dc.creator", dc[0]), 20)
    ma = all_meta(page, "author")
    if ma:
        authors.add(parse_people(ma), "meta[author]", "medium", meta_locator(page, "author", ma[0]), 25)
    if not authors.items:
        for b in blocks:
            cls = (b.get("classes") or "").lower()
            if re.search(r"author|byline|contributor", cls) and len(b["text"]) < 400:
                names = re.split(r",|;|\band\b|&", b["text"])
                people = parse_people([n.strip() for n in names if n.strip()])
                if people:
                    authors.add(people, f"byline@{b['block_id']}", "medium",
                                locator_for_block(pid, b, b["text"][:180]), 35)
                    break
    authors_rec = authors.choose()

    # ---------------- journal / year / volume / issue / pages
    def simple_meta(keys, confidence="high", base=20):
        c = Candidates()
        for prio, key in keys:
            for v in all_meta(page, key):
                c.add(v, f"meta[{key}]", confidence if prio <= base + 4 else "medium",
                      meta_locator(page, key, v), prio)
        for it in article_jsonld(page):
            d = it["data"]
            if "isPartOf" in d and isinstance(d["isPartOf"], dict):
                nm = d["isPartOf"].get("name")
                if isinstance(nm, str):
                    c.add(nm, f"jsonld[{it['index']}].isPartOf.name", "high",
                          jsonld_locator(page, it, "$.isPartOf.name", nm), base + 5)
                for k, path in (("volumeNumber", "$.isPartOf.volumeNumber"),
                                ("issueNumber", "$.isPartOf.issueNumber")):
                    if d["isPartOf"].get(k):
                        c.add(str(d["isPartOf"][k]), f"jsonld[{it['index']}].isPartOf.{k}", "medium",
                              jsonld_locator(page, it, path, d["isPartOf"][k]), base + 15)
            if d.get("volumeNumber"):
                c.add(str(d["volumeNumber"]), f"jsonld[{it['index']}].volumeNumber", "medium",
                      jsonld_locator(page, it, "$.volumeNumber", d["volumeNumber"]), base + 15)
        return c

    journal = Candidates()
    for prio, key in ((10, "citation_journal_title"), (12, "prism.publicationname"),
                      (14, "dc.source"), (16, "citation_conference_title")):
        for v in all_meta(page, key):
            journal.add(v, f"meta[{key}]", "high" if prio <= 12 else "medium",
                        meta_locator(page, key, v), prio)
    for it in article_jsonld(page):
        d = it["data"]
        part = d.get("isPartOf")
        if isinstance(part, dict):
            if isinstance(part.get("name"), str):
                journal.add(part["name"], f"jsonld[{it['index']}].isPartOf.name", "high",
                            jsonld_locator(page, it, "$.isPartOf.name", part["name"]), 15)
            if isinstance(part.get("isPartOf"), dict) and isinstance(part["isPartOf"].get("name"), str):
                journal.add(part["isPartOf"]["name"], f"jsonld[{it['index']}].isPartOf.isPartOf.name", "medium",
                            jsonld_locator(page, it, "$.isPartOf.isPartOf.name", part["isPartOf"]["name"]), 18)
    journal_rec = journal.choose()

    def date_rec(keys, jsonld_keys, priority=10):
        c = Candidates()
        for prio, key in keys:
            for v in all_meta(page, key):
                c.add(v, f"meta[{key}]", "high" if prio <= 14 else "medium", meta_locator(page, key, v), prio)
        for it in article_jsonld(page):
            d = it["data"]
            for k in jsonld_keys:
                if isinstance(d.get(k), str):
                    c.add(d[k], f"jsonld[{it['index']}].{k}", "high",
                          jsonld_locator(page, it, f"$.{k}", d[k]), priority + 6)
        return c.choose()

    date_rec_full = date_rec([(10, "citation_publication_date"), (12, "citation_date"),
                              (14, "prism.publicationdate"), (16, "dc.date"),
                              (18, "dcterms.issued"), (30, "article:published_time")],
                             ["datePublished", "dateCreated"])
    year_val = None
    if date_rec_full:
        m = YEAR_RX.search(str(date_rec_full["value"]))
        if m:
            year_val = int(m.group(1))
    year_rec = None
    if year_val:
        year_rec = {"value": year_val, "source": date_rec_full["source"], "confidence": date_rec_full["confidence"],
                    "evidence": date_rec_full["evidence"], "raw_date": date_rec_full["value"]}

    volume_rec = simple_meta([(10, "citation_volume"), (14, "prism.volumenumber")]).choose()
    issue_rec = simple_meta([(10, "citation_issue"), (14, "prism.issuenumber")]).choose()
    first = (all_meta(page, "citation_firstpage") + all_meta(page, "prism.startingpage") or [None])[0]
    last = (all_meta(page, "citation_lastpage") + all_meta(page, "prism.endingpage") or [None])[0]
    pages_rec = None
    if first:
        v = str(first) + (("-" + str(last)) if last else "")
        pages_rec = {"value": v, "source": "meta[citation_firstpage/citation_lastpage]", "confidence": "high",
                     "evidence": meta_locator(page, "citation_firstpage", str(first))}

    # ---------------- DOI
    doi_c = Candidates()
    for prio, key in ((10, "citation_doi"), (12, "prism.doi"), (14, "dc.identifier"),
                      (16, "dcterms.identifier"), (18, "citation_doi_url")):
        for v in all_meta(page, key):
            d = clean_doi(v)
            if d:
                doi_c.add(d, f"meta[{key}]", "high", meta_locator(page, key, v), prio)
    for it in article_jsonld(page):
        ident = it["data"].get("identifier")
        vals = ident if isinstance(ident, list) else [ident]
        for v in vals:
            if isinstance(v, dict):
                if "doi" in str(v.get("propertyID", "")).lower() or "doi" in str(v.get("@type", "")).lower():
                    d = clean_doi(str(v.get("value", "")))
                    if d:
                        doi_c.add(d, f"jsonld[{it['index']}].identifier", "high",
                                  jsonld_locator(page, it, "$.identifier", json.dumps(v, ensure_ascii=False)), 15)
            elif isinstance(v, str):
                d = clean_doi(v)
                if d:
                    doi_c.add(d, f"jsonld[{it['index']}].identifier", "high",
                              jsonld_locator(page, it, "$.identifier", v), 16)
    for v in all_meta(page, "og:url") + all_meta(page, "citation_public_url"):
        d = clean_doi(v)
        if d:
            doi_c.add(d, "meta[og:url/citation_public_url]", "medium", meta_locator(page, "og:url", v), 25)
    if not doi_c.items:
        for b in blocks:
            m = DOI_RX.search(b["text"])
            if m:
                d = clean_doi(m.group(0))
                doi_c.add(d, f"text@{b['block_id']}", "medium", locator_for_block(pid, b, m.group(0)), 40)
                break
    doi_rec = doi_c.choose()
    if doi_rec:
        doi_rec["checks"] = doi_checksum_note(doi_rec["value"])

    # ---------------- abstract
    abstract = Candidates()
    for prio, key in ((10, "citation_abstract"), (12, "dc.description"), (14, "dcterms.abstract")):
        for v in all_meta(page, key):
            abstract.add(v, f"meta[{key}]", "high" if prio <= 10 else "medium",
                         meta_locator(page, key, v), prio)
    for it in article_jsonld(page):
        v = it["data"].get("abstract")
        if isinstance(v, str):
            abstract.add(v, f"jsonld[{it['index']}].abstract", "medium",
                         jsonld_locator(page, it, "$.abstract", v[:300]), 16)
    if not abstract.items:
        for i, b in enumerate(blocks):
            if re.match(r"^(abstract|summary|摘要)\s*[:.]?\s*$", b["text"], re.I):
                for nb in blocks[i + 1:i + 4]:
                    if nb["tag"] in {"p", "div"} and len(nb["text"]) > 80:
                        abstract.add(nb["text"], f"abstract@{nb['block_id']}", "medium",
                                     locator_for_block(pid, nb, nb["text"][:300]), 30)
                        break
                break
    abstract_rec = abstract.choose()

    # ---------------- keywords
    kw = []
    for key in ("citation_keywords", "keywords", "dc.subject"):
        for v in all_meta(page, key):
            parts = re.split(r"[;,]\s*", v) if ";" in v or ("," in v and len(v) < 300) else [v]
            kw.extend([p.strip() for p in parts if p.strip()])
    for it in article_jsonld(page):
        v = it["data"].get("keywords")
        if isinstance(v, list):
            kw.extend([str(x).strip() for x in v if str(x).strip()])
        elif isinstance(v, str):
            kw.extend([p.strip() for p in re.split(r"[;,]", v) if p.strip()])
    seen, kws = set(), []
    for k in kw:
        if k.lower() not in seen:
            seen.add(k.lower())
            kws.append(k)

    # ---------------- identifiers
    def first_meta(keys):
        for key in keys:
            for v in all_meta(page, key):
                return v
        return None

    issn = first_meta(["citation_issn", "prism.issn", "prism.eissn"])
    pmid = first_meta(["citation_pmid"])
    pmcid = first_meta(["citation_pmcid"])
    arxiv = first_meta(["citation_arxiv_id"])
    if not arxiv:
        for b in blocks[:20]:
            m = re.search(r"arXiv:\s*(\d{4}\.\d{4,5}(?:v\d+)?|[a-z\-]+/\d{7})", b["text"], re.I)
            if m:
                arxiv = m.group(1)
                break
    pdf_url = next((l["href"] for l in page.get("meta", {}).get("links", [])
                    if "citation_pdf_url" in l.get("rel", "") or l.get("type", "") == "application/pdf"), "")
    url = page.get("canonical") or first_meta(["og:url"]) or page.get("path", "")

    rec = {
        "page_id": pid, "label": page.get("label", ""), "source_path": page.get("path", ""),
        "source_sha256": page.get("sha256", ""),
        "title": title_rec, "authors": authors_rec,
        "journal": journal_rec, "year": year_rec,
        "publication_date": date_rec_full,
        "volume": volume_rec, "issue": issue_rec, "pages": pages_rec,
        "doi": doi_rec,
        "abstract": abstract_rec, "keywords": kws,
        "issn": issn, "pmid": pmid, "pmcid": pmcid, "arxiv_id": arxiv,
        "pdf_url": pdf_url, "url": url, "language": page.get("lang", ""),
        "title_checks": {
            "chosen_is_reference_like": is_reference_like(title_rec["value"]) if title_rec else None,
            "excluded_candidates": exclusions,
            "note": "current-paper fields are taken only from meta/JSON-LD/main-zone blocks; "
                    "reference-list and sidebar candidates are excluded and recorded",
        },
        "sources_priority": PRIORITY_NOTE,
    }
    return rec


def parse_reference(raw: str):
    """Best-effort structured parse of one reference string; unknown fields stay null."""
    raw = norm_ws(raw)
    out = {"raw": raw, "doi": None, "year": None, "authors": [], "title": None,
           "journal": None, "volume": None, "issue": None, "pages": None,
           "parse_style": "unknown", "parse_confidence": "low"}
    m = DOI_RX.search(raw)
    if m:
        out["doi"] = clean_doi(m.group(0))
    ym = re.search(r"\((19|20)\d{2}[a-z]?\)|\b(19|20)\d{2}\b", raw)
    if ym:
        y = re.search(r"(19|20)\d{2}", ym.group(0))
        out["year"] = int(y.group(0)) if y else None
    # author-year style: "Authors (2020). Title. Journal, 12(3), 45-67."
    m_ay = re.search(r"\b(?:19|20)\d{2}[a-z]?\)[.\s]+", raw)
    if m_ay:
        out["parse_style"] = "author-year"
        authors_part = raw[:m_ay.start() + 5]
        out["authors"] = [a.strip(" ,;.") for a in re.split(r";|,\s*(?=[A-Z][a-z]+)| and |&", authors_part)
                          if a.strip(" ,;.")][:20]
        rest = raw[m_ay.end():]
        m_title = re.match(r"(.{8,300}?)[.?]\s+(.*)", rest)
        if m_title:
            out["title"] = m_title.group(1).strip(" .")
            rest2 = m_title.group(2)
            out["journal"] = re.split(r",|\d+\s*\(|\.\s|\d{4}", rest2)[0].strip(" .;:") or None
    else:
        # numeric style: "Authors. Title. Journal. 2020;12(3):45-67."
        m_au = re.match(r"(.{5,160}?)\.\s+(.*)", raw)
        if m_au:
            out["parse_style"] = "numeric"
            out["authors"] = [a.strip() for a in re.split(r",|;", m_au.group(1)) if a.strip()][:20]
            rest = m_au.group(2)
            m_t = re.match(r"(.{8,300}?)[.?]\s+(.*)", rest)
            if m_t:
                out["title"] = m_t.group(1).strip(" .")
                rest2 = m_t.group(2)
                out["journal"] = re.split(r"\.\s|\d{4}[;,]|\d+\s*\(", rest2)[0].strip(" .;:") or None
    m_vol = re.search(r"\b(\d{1,4})\s*(?:\((\d{1,4})\))?\s*[,:]\s*([A-Za-z]?\d+\s*[-–]\s*[A-Za-z]?\d+|\d+|e\d+)\b", raw)
    if m_vol:
        out["volume"] = m_vol.group(1)
        out["issue"] = m_vol.group(2)
        out["pages"] = m_vol.group(3).replace("–", "-")
    confidence = "medium" if (out["doi"] and out["year"]) else ("low" if out["year"] else "very_low")
    out["parse_confidence"] = confidence
    out["unparsed_fields"] = [k for k in ("doi", "year", "title", "journal") if not out.get(k)]
    return out


def dedupe_refs(entries):
    seen = {}
    merged = []
    for e in entries:
        doi = (e.get("doi") or "").lower()
        tkey = norm_title(e.get("title") or e.get("raw", "")[:120])
        y = e.get("year")
        key = ("doi:" + doi) if doi else ("title:" + tkey + ":" + str(y))
        if key in seen:
            target = seen[key]
            target.setdefault("duplicate_of", [])
            target["duplicate_sources"].append({"raw": e.get("raw"), "source": e.get("source"),
                                                "locator": e.get("locator")})
            target.setdefault("provenance", [e.get("provenance", {})])
            merged.append({"raw": e.get("raw"), "merged_into": target.get("dedupe_id", key),
                           "match": "doi" if doi else "title+year", "source": e.get("source")})
            continue
        e["dedupe_id"] = key
        e["provenance"] = [e.get("provenance", {})]
        e["duplicate_sources"] = []
        seen[key] = e
        entries_out = e
        merged.append(entries_out)
    return [e for e in merged if "dedupe_id" in e], [m for m in merged if "merged_into" in m]


def collect_references(page):
    refs_norm = {norm_quote(r["raw"]) for r in page.get("references", [])}
    out = []
    for r in page.get("references", []):
        parsed = parse_reference(r["raw"])
        parsed.update({
            "index": r["index"], "source": f"{page['page_id']}:references",
            "locator": f"{page['page_id']}:ref#{r['index']}",
            "dom_path": r.get("dom_path", ""), "container": r.get("container", ""),
            "in_reference_list": True,
            "provenance": {"page_id": page["page_id"], "path": page.get("path", ""),
                           "dom_path": r.get("dom_path", "")},
        })
        out.append(parsed)
    return out, refs_norm


# ------------------------------------------------------------------ fallbacks
def citation_from_pdf_sources(sources):
    """When no HTML article page exists, build a low-confidence record from a PDF."""
    best = None
    for s in sources:
        if s.get("kind") != "document" or not s.get("pages"):
            continue
        text = "\n".join(b["text"] for pg in s["pages"] for b in pg["blocks"])
        if len(text) < 30:
            continue
        score = 0
        if DOI_RX.search(text):
            score += 2
        if re.search(r"\babstract\b|摘要", text, re.I):
            score += 2
        if re.search(r"\b(references|bibliography|参考文献)\b", text, re.I):
            score += 1
        if best is None or score > best[0]:
            best = (score, s)
    if not best:
        return None, []
    s = best[1]
    pages = s["pages"]
    all_blocks = [(pg["page"], b) for pg in pages for b in pg["blocks"]]
    first_blocks = [b for _, b in all_blocks]
    title_c = None
    for b in first_blocks[:8]:
        t = b["text"]
        if 12 <= len(t) <= 350 and not DOI_RX.search(t) and not re.search(
                r"(arxiv|preprint|journal|volume|received|accepted|©|copyright|www\.|https?://)", t, re.I):
            title_c = b
            break
    def find_block(rx):
        for pg, b in all_blocks:
            if rx.search(b["text"]):
                return pg, b
        return None, None
    rec = {
        "page_id": s["source_id"], "label": Path(s["path"]).name, "source_path": s["path"],
        "source_sha256": s.get("sha256", ""),
        "title": {"value": title_c["text"] if title_c else None, "source": "pdf:first_page",
                  "confidence": "low", "evidence": {"locator": f"{s['source_id']}:p1:{title_c['block_id']}@0-{len(title_c['text'])}" if title_c else "",
                                                    "quote": title_c["text"][:300] if title_c else "",
                                                    "source_type": "pdf_block", "page": 1}}
        if title_c else None,
        "authors": None, "journal": None, "year": None, "publication_date": None,
        "volume": None, "issue": None, "pages": None, "doi": None, "abstract": None,
        "keywords": [], "issn": None, "pmid": None, "pmcid": None, "arxiv_id": None,
        "pdf_url": "", "url": s["path"], "language": "",
        "title_checks": {"note": "PDF-only fallback: title/DOI read from first-page text; "
                                 "verify authors/journal from layout/PDf metadata before citing."},
        "sources_priority": "PDF first-page text (low confidence)",
    }
    # DOI/years/journal from first two pages
    full = "\n".join(b["text"] for pg in pages for b in pg["blocks"])
    m = DOI_RX.search(full)
    if m:
        b0 = next((b for pg in pages for b in pg["blocks"] if m.group(0) in b["text"]), None)
        if b0:
            rec["doi"] = {"value": clean_doi(m.group(0)), "source": f"pdf:text@{b0['block_id']}",
                          "confidence": "medium", "evidence": locator_for_block(s["source_id"], b0, m.group(0)),
                          "checks": doi_checksum_note(clean_doi(m.group(0)))}
    ypg, yb = find_block(re.compile(r"(19|20)\d{2}"))
    if yb:
        m = YEAR_RX.search(yb["text"])
        if m:
            ev = locator_for_block(s["source_id"], yb, m.group(0))
            ev["page"] = ypg
            rec["year"] = {"value": int(m.group(1)), "source": "pdf:text", "confidence": "low",
                           "evidence": ev}
    refs, _ = collect_references({"page_id": s["source_id"], "path": s["path"], "references": []})
    return rec, refs


# ------------------------------------------------------------------ RIS / BibTeX
def ris_for(rec):
    lines = ["TY  - JOUR"]
    au = (rec.get("authors") or {}).get("value") if isinstance(rec.get("authors"), dict) else []
    for a in au or []:
        lines.append(f"AU  - {author_full(a)}")
    def v(x):
        if isinstance(x, dict):
            return x.get("value")
        return x
    for tag, key in (("TI", "title"), ("JO", "journal"), ("PY", "year"), ("VL", "volume"),
                     ("IS", "issue"), ("SP", "pages"), ("DO", "doi"), ("UR", "url"),
                     ("AB", "abstract")):
        val = v(rec.get(key))
        if val not in (None, ""):
            lines.append(f"{tag}  - {str(val).replace(chr(10), ' ')[:3000]}")
    lines.append("ER  - ")
    return "\n".join(lines)


def bib_key(rec):
    au = (rec.get("authors") or {}).get("value") if isinstance(rec.get("authors"), dict) else []
    fam = (au[0].get("family") if au else "") or "anon"
    fam = re.sub(r"[^A-Za-z]", "", fam) or "anon"
    y = rec.get("year")
    y = y.get("value") if isinstance(y, dict) else y
    t = rec.get("title")
    t = t.get("value") if isinstance(t, dict) else t
    word = (re.findall(r"[A-Za-z]{4,}", t or "") or ["paper"])[0].lower()
    return f"{fam.lower()}{y or 'nd'}{word}"


def bib_for(rec):
    def esc(s):
        return str(s).replace("{", "\\{").replace("}", "\\}").replace("&", "\\&").replace("%", "\\%")

    def v(x):
        return x.get("value") if isinstance(x, dict) else x
    fields = []
    au = (rec.get("authors") or {}).get("value") if isinstance(rec.get("authors"), dict) else []
    if au:
        fields.append("author = {" + " and ".join(esc(author_full(a)) for a in au) + "}")
    for name, key in (("title", "title"), ("journal", "journal"), ("year", "year"),
                      ("volume", "volume"), ("number", "issue"), ("pages", "pages"),
                      ("doi", "doi"), ("url", "url")):
        val = v(rec.get(key))
        if val not in (None, ""):
            fields.append(f"{name} = {{{esc(val)}}}")
    return "@article{" + bib_key(rec) + ",\n  " + ",\n  ".join(fields) + "\n}\n"


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    inp, work = Path(a.input), Path(a.work)
    pages = jload(work / "pages.json", []) or []
    sources = jload(work / "sources.json", {}) or {}
    sources = sources.get("sources", []) if isinstance(sources, dict) else sources
    brief = jload(inp / "case.json", {}) or {}
    logs = []
    article_pages = [p for p in pages if is_article_page(p)]
    # prefer a page that the case names explicitly (url/path contains file stem)
    hint = json.dumps({k: brief.get(k) for k in ("url", "source", "target", "page", "pages",
                                                 "targets", "files") if k in brief}, ensure_ascii=False)
    if hint and len(article_pages) > 1:
        def hint_score(p):
            meta = (p.get("meta", {}).get("links") or [])
            can = p.get("canonical", "")
            return 2 if (p.get("label") and p["label"] in hint) or (can and can in hint) else 0
        article_pages.sort(key=lambda p: (hint_score(p), p.get("n_blocks", 0)), reverse=True)
    records = []
    all_refs = []
    for p in article_pages:
        refs, refs_norm = collect_references(p)
        rec = extract_one(p, refs_norm)
        rec["reference_count_on_page"] = len(refs)
        records.append(rec)
        all_refs.extend(refs)
        logs.append(f"{p['page_id']} {p.get('label')}: title={rec['title']['value'] if rec['title'] else None!r} "
                    f"doi={(rec['doi'] or {}).get('value')} refs={len(refs)}")
    if not records:
        rec, refs = citation_from_pdf_sources(sources)
        if rec:
            records.append(rec)
            all_refs.extend(refs)
            logs.append(f"PDF fallback: title={(rec.get('title') or {}).get('value')!r}")
    if not records:
        logs.append("no article-like HTML page and no readable PDF found")
    deduped, merged = dedupe_refs(all_refs)
    for i, e in enumerate(deduped, start=1):
        e["ref_id"] = f"R{i:03d}"
    primary = records[0] if records else None
    # remove internal evidence duplicates for output readability but keep provenance
    if primary:
        jdump(work / "citation.json", primary)
    jdump(work / "citations.json", {"items": records, "n": len(records)})
    jdump(work / "references.json", {
        "collected_from": [r.get("page_id") for r in records],
        "n_raw": len(all_refs), "n_deduped": len(deduped), "n_duplicates_merged": len(merged),
        "entries": deduped, "duplicates_merged": merged,
        "note": "Reference entries are parsed from the source's reference list; parsed fields are "
                "best-effort and marked with parse_confidence. Current-paper metadata never comes "
                "from these entries.",
    })
    ris = []
    if primary:
        ris.append(ris_for(primary))
    for e in deduped:
        ris.append(ris_for(e))
    (work / "library_ris.txt").write_text("\n\n".join(ris).strip() + "\n", encoding="utf-8")
    bib = [bib_for(r) for r in records] + [bib_for(e) for e in deduped]
    (work / "library_bib.txt").write_text("\n".join(bib).strip() + "\n", encoding="utf-8")
    (work / "citation_extract.log").write_text("\n".join(logs) + "\n", encoding="utf-8")
    print("CITATIONS", len(records), "REFS raw", len(all_refs), "deduped", len(deduped), "merged", len(merged))
    for line in logs:
        print(" ", line)
    print("WROTE", work / "citation.json", work / "references.json", work / "library_ris.txt")


if __name__ == "__main__":
    main()
