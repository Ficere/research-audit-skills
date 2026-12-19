#!/usr/bin/env python3
"""citationlib.py — shared helpers for citation-graph tracing (Python 3 stdlib only).

Covers identifier/title/author/year normalization, work/edge detection heuristics and
small IO helpers. Every output provenance locator is "file#json-pointer" relative to /input.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

STOPWORDS = frozenset(
    """a an the of and or for in on to with by from at as is are was were be been being that this
these those using use used via based towards toward into over under among between study studies
paper papers research results result method methods approach approaches new novel analysis review
survey their its it we our can may also not than then more most such other its""".split()
)

TITLE_KEYS = (
    "title", "paper_title", "article_title", "article-title", "display_name", "work_title",
    "study_title", "chapter-title", "book-title", "primary_title", "dc.title",
)
YEAR_KEYS = (
    "year", "publication_year", "pub_year", "published_year", "publication-date",
    "publication_date", "published_date", "published", "issued", "date", "created",
    "cover_date", "print_date", "pubyear",
)
VENUE_KEYS = (
    "venue", "journal", "journal_title", "container_title", "container-title",
    "publication_venue", "source_name", "booktitle", "proceedings_title", "publisher",
    "journaltitle", "journal-title", "container",
)
AUTHOR_KEYS = ("authors", "author", "creators", "author_list", "authorships", "contributors", "byline", "authorstring", "author_names", "authornames")
WRAPPER_KEYS = (
    "citedpaper", "cited_paper", "citingpaper", "citing_paper", "work", "paper", "record",
    "item", "entry", "node", "cited", "citing", "result", "doc", "document",
)

DOI_RE = re.compile(r"10\.\d{4,9}/[^\s\"'<>\]\[()]+", re.I)
ARXIV_RE = re.compile(r"(?:arxiv[:\s/]*)?(\d{4}\.\d{4,5})(?:v\d+)?", re.I)
ARXIV_OLD_RE = re.compile(r"([a-z\-]+(?:\.[a-z]{2})?/\d{7})(?:v\d+)?", re.I)
HEX40_RE = re.compile(r"^[0-9a-f]{40}$")
PUNCT_RE = re.compile(r"[^0-9a-z\u4e00-\u9fff]+")


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def ensure_dir(p) -> None:
    Path(p).mkdir(parents=True, exist_ok=True)


def read_json(p, default=None):
    try:
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def write_json(p, obj) -> None:
    p = Path(p)
    if p.parent:
        p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")


def write_text(p, text: str) -> None:
    p = Path(p)
    if p.parent:
        p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)


def sha256_file(p) -> str:
    h = hashlib.sha256()
    try:
        with open(p, "rb") as f:
            for b in iter(lambda: f.read(65536), b""):
                h.update(b)
    except Exception:
        return ""
    return h.hexdigest()


def sha256_text(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8", "replace")).hexdigest()


# ---------------------------------------------------------------- identifiers

def norm_doi(v) -> str:
    if not isinstance(v, str):
        return ""
    s = v.strip()
    s = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:\s*)", "", s, flags=re.I).strip()
    s = s.rstrip(".,;)]}>'\"")
    m = DOI_RE.search(s)
    if m and len(s) <= len(m.group(0)) + 16:
        return m.group(0).lower().rstrip(".,;)]}>'\"")
    return s.lower() if s.startswith("10.") and "/" in s else ""


def norm_pmid(v) -> str:
    if v is None:
        return ""
    s = str(v).strip()
    m = re.search(r"(\d{5,9})", s)
    return m.group(1) if m and ("pmid" in s.lower() or s.isdigit()) else ""


def norm_pmcid(v) -> str:
    s = str(v or "").strip().upper()
    m = re.search(r"PMC\d+", s)
    return m.group(0) if m else ""


def norm_arxiv(v) -> str:
    s = str(v or "").strip().lower()
    s = re.sub(r"^(https?://arxiv\.org/(abs|pdf)/|arxiv:\s*|arxiv\s+)", "", s)
    s = re.sub(r"\.pdf$", "", s)
    s = re.sub(r"v\d+$", "", s)
    m = ARXIV_RE.match(s)
    if m:
        return m.group(1)
    m = ARXIV_OLD_RE.match(s)
    return m.group(1) if m else ""


def norm_openalex(v) -> str:
    s = str(v or "").strip()
    m = re.search(r"(W\d{6,})", s)
    return m.group(1) if m else ""


def norm_s2(v) -> str:
    s = str(v or "").strip().lower()
    return s if HEX40_RE.match(s) else ""


def norm_corpusid(v) -> str:
    m = re.search(r"(\d+)", str(v or ""))
    return m.group(1) if m else ""


def detect_id_from_string(s):
    """Return (kind, normalized) for a reference string / identifier, else None."""
    if not isinstance(s, str):
        return None
    t = s.strip()
    if not t:
        return None
    low = t.lower()
    m = DOI_RE.search(t)
    if m and (low.startswith("10.") or "doi.org" in low or low.startswith("doi:")):
        return ("doi", norm_doi(m.group(0)))
    if "openalex.org/w" in low or re.match(r"^W\d{6,}$", t):
        v = norm_openalex(t)
        if v:
            return ("openalex", v)
    if "arxiv" in low:
        v = norm_arxiv(t)
        if v:
            return ("arxiv", v)
    if "pubmed" in low or re.match(r"^(pmid|pubmed)[:\s]*\d+$", t, re.I):
        v = norm_pmid(t)
        if v:
            return ("pmid", v)
    if re.match(r"^(pmcid|pmc)[:\s]*PMC?\d+$", t, re.I) or "pmc.ncbi.nlm.nih.gov" in low:
        v = norm_pmcid(t)
        if v:
            return ("pmcid", v)
    if HEX40_RE.match(low):
        return ("s2", low)
    if re.match(r"^corpusid:\s*\d+$", t, re.I):
        return ("corpusid", norm_corpusid(t))
    if low.startswith("10.") and "/" in t:
        v = norm_doi(t)
        if v:
            return ("doi", v)
    return None


def parse_ref_string(s):
    """Reference entry given as a string -> (kind, value) or None."""
    if not isinstance(s, str):
        return None
    t = s.strip()
    if len(t) < 4:
        return None
    hit = detect_id_from_string(t)
    if hit:
        return hit
    if len(t) >= 8 and len(t.split()) >= 2:
        return ("title", t)
    return None


def _dispatch_id(out: dict, key: str, value) -> None:
    if not isinstance(value, str) or not value.strip():
        return
    lk = re.sub(r"[^a-z]", "", key.lower())
    kind = None
    if lk in ("doi", "doiurl", "dcidentifier", "doiid", "doiurls"):
        kind, n = "doi", norm_doi(value)
    elif lk in ("pmid", "pubmedid", "pubmed", "pubmedurl"):
        kind, n = "pmid", norm_pmid(value)
    elif lk in ("pmcid", "pmc", "pmcurl"):
        kind, n = "pmcid", norm_pmcid(value)
    elif lk in ("arxiv", "arxivid", "eprint", "arxivurl", "arxivid", "arxividentifier"):
        kind, n = "arxiv", norm_arxiv(value)
    elif lk in ("openalex", "openalexid", "openalexurl"):
        kind, n = "openalex", norm_openalex(value)
    elif lk in ("corpusid", "corpus"):
        kind, n = "corpusid", norm_corpusid(value)
    elif lk in ("s2", "s2id", "semanticscholar", "semanticscholarid", "paperid"):
        kind, n = "s2", norm_s2(value)
    else:
        return
    if kind and n and kind not in out:
        out[kind] = n


def extract_ids(d: dict) -> dict:
    """Best-effort identifier extraction from heterogeneous work records."""
    out: dict = {}
    if not isinstance(d, dict):
        return out
    for k, v in d.items():
        lk = re.sub(r"[^a-z]", "", k.lower())
        if lk in ("doi", "doiurl", "doiid", "pmid", "pubmedid", "pmcid", "arxiv", "arxivid",
                  "eprint", "openalex", "openalexid", "corpusid", "s2", "s2id", "paperid",
                  "semanticscholarid"):
            _dispatch_id(out, k, v)
    for k in ("ids", "externalIds", "external_ids", "externalids", "identifiers", "identifier",
              "id", "ids_list"):
        if k not in d:
            continue
        v = d[k]
        if isinstance(v, dict):
            for k2, v2 in v.items():
                _dispatch_id(out, str(k2), v2)
        elif isinstance(v, list):
            for it in v:
                if isinstance(it, dict):
                    t = it.get("type") or it.get("scheme") or it.get("source") or ""
                    val = it.get("value") or it.get("id") or it.get("identifier") or ""
                    _dispatch_id(out, str(t), val)
                    if not t and isinstance(val, str):
                        hit = detect_id_from_string(val)
                        if hit and hit[0] not in out:
                            out[hit[0]] = hit[1]
                elif isinstance(it, str):
                    hit = detect_id_from_string(it)
                    if hit and hit[0] not in out:
                        out[hit[0]] = hit[1]
        elif isinstance(v, str):
            hit = detect_id_from_string(v)
            if hit and hit[0] not in out:
                out[hit[0]] = hit[1]
    return out


# ---------------------------------------------------------------- metadata fields

def _first_str(v):
    if isinstance(v, str):
        return v.strip()
    if isinstance(v, list):
        for x in v:
            if isinstance(x, str) and x.strip():
                return x.strip()
    return ""


def extract_title(d: dict) -> str:
    if not isinstance(d, dict):
        return ""
    for k, v in d.items():
        if k.lower() in TITLE_KEYS:
            s = _first_str(v)
            if s:
                return s
    return ""


def extract_year(d: dict):
    if not isinstance(d, dict):
        return None
    for k, v in d.items():
        if k.lower() in YEAR_KEYS or k.lower() == "issued":
            y = _year_from(v)
            if y:
                return y
    return None


def _year_from(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, int) and 1500 < v < 2100:
        return v
    if isinstance(v, float) and 1500 < v < 2100:
        return int(v)
    if isinstance(v, str):
        m = re.search(r"(19|20)\d{2}", v)
        return int(m.group(0)) if m else None
    if isinstance(v, dict):
        if isinstance(v.get("date-parts"), list) and v["date-parts"]:
            dp = v["date-parts"][0]
            if isinstance(dp, list) and dp:
                return _year_from(dp[0])
        for k in ("year", "value", "date", "published"):
            if k in v:
                y = _year_from(v[k])
                if y:
                    return y
    if isinstance(v, list):
        for x in v:
            y = _year_from(x)
            if y:
                return y
    return None


def extract_venue(d: dict) -> str:
    if not isinstance(d, dict):
        return ""
    for k, v in d.items():
        lk = k.lower()
        if lk in ("primary_location", "host_venue", "journal") and isinstance(v, dict):
            src = v.get("source") if isinstance(v.get("source"), dict) else None
            for cand in (src or {}, v):
                for kk in ("display_name", "name", "title"):
                    if isinstance(cand.get(kk), str) and cand[kk].strip():
                        return cand[kk].strip()
        if lk in VENUE_KEYS:
            s = _first_str(v)
            if s:
                return s
            if isinstance(v, dict):
                for kk in ("display_name", "name", "title"):
                    if isinstance(v.get(kk), str) and v[kk].strip():
                        return v[kk].strip()
    return ""


def author_display(it) -> str:
    if isinstance(it, str):
        return it.strip()
    if isinstance(it, dict):
        if isinstance(it.get("author"), dict):
            return author_display(it["author"])
        fam = it.get("family") or it.get("lastName") or it.get("last_name") or it.get("familyName")
        giv = it.get("given") or it.get("firstName") or it.get("first_name") or it.get("givenName")
        if fam:
            return (f"{giv} {fam}".strip() if giv else str(fam))
        for k in ("display_name", "name", "full_name", "fullName", "literal", "text"):
            if isinstance(it.get(k), str) and it[k].strip():
                return it[k].strip()
    return ""


def extract_authors(d: dict) -> list:
    if not isinstance(d, dict):
        return []
    for k, v in d.items():
        if k.lower() not in AUTHOR_KEYS:
            continue
        if isinstance(v, str):
            parts = re.split(r"\s*;\s*|\s+and\s+", v)
            out = [p.strip() for p in parts if p.strip()]
            if out:
                return out
        if isinstance(v, list):
            out = []
            for it in v:
                nm = author_display(it)
                if nm:
                    out.append(nm)
            if out:
                return out
    return []


def surname(name: str) -> str:
    n = (name or "").strip()
    if not n:
        return ""
    if "," in n:
        return n.split(",", 1)[0].strip().lower()
    parts = n.split()
    return parts[-1].lower() if parts else ""


def first_author_surname(rec: dict) -> str:
    authors = rec.get("authors") or extract_authors(rec)
    return surname(authors[0]) if authors else ""


def extract_type(d: dict) -> str:
    for k in ("type", "work_type", "publication_type", "genre", "document_type", "publication-type", "pubtype", "pub_type"):
        v = d.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
        if isinstance(v, list) and v and isinstance(v[0], str):
            return v[0].strip()
    return ""


def type_class(t: str) -> str:
    t = (t or "").lower()
    if "preprint" in t or "posted" in t or t in ("arxiv", "e-print", "eprint"):
        return "preprint"
    if "conference" in t or "proceeding" in t:
        return "conference"
    if "journal" in t or t in ("article", "review", "journal-article", "research-article"):
        return "journal"
    if "book" in t or "chapter" in t:
        return "book"
    if "dataset" in t:
        return "dataset"
    if "report" in t:
        return "report"
    if "retract" in t:
        return "retraction"
    return "unknown"


def is_retracted(d: dict) -> bool:
    if not isinstance(d, dict):
        return False
    for k in ("is_retracted", "retracted", "is-retracted", "isRetracted", "retraction"):
        if k in d:
            v = d[k]
            if v is True or (isinstance(v, str) and v.strip().lower() in ("true", "yes", "1", "retracted")):
                return True
            if isinstance(v, dict) and (v.get("value") is True or v.get("status") == "retracted"):
                return True
    return "retract" in extract_type(d).lower()


def extract_corrections(d: dict) -> list:
    out = []
    if not isinstance(d, dict):
        return out
    for k in ("correction", "corrections", "erratum", "errata", "update_to", "updated_by",
              "is_corrected", "related_corrections"):
        v = d.get(k)
        if v:
            if isinstance(v, list):
                out.extend(str(x) for x in v if x)
            elif isinstance(v, str):
                out.append(v)
            elif v is True:
                out.append("corrected")
    return out[:10]


def extract_abstract(d: dict) -> str:
    if not isinstance(d, dict):
        return ""
    for k in ("abstract", "abstract_text", "abstractText", "summary", "description"):
        v = d.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
        if isinstance(v, list):
            s = " ".join(x for x in v if isinstance(x, str))
            if s.strip():
                return s.strip()
    return ""


def looks_like_work(d) -> bool:
    """Heuristic: is this dict a bibliographic work record (or reference entry)?"""
    if not isinstance(d, dict) or not d:
        return False
    title = extract_title(d)
    ids = extract_ids(d)
    authors = extract_authors(d)
    year = extract_year(d)
    venue = extract_venue(d)
    abstract = extract_abstract(d)
    typed = any(isinstance(d.get(k), str) for k in ("type", "work_type", "publication_type", "genre"))
    has_refs = any(isinstance(v, (list, dict)) and k.lower() in (
        "references", "reference_list", "referenced_works", "referencedworks", "referencelist",
        "outgoing_references", "reference_ids", "cited_by", "citedby", "citations") for k, v in d.items())
    if title and (ids or authors or year or venue or abstract or typed or has_refs):
        return True
    if ids and (authors or year or venue or title):
        return True
    if title and authors:
        return True
    return False


def unwrap_work(d):
    """If d is a wrapper like {"citedPaper": {...}}, return (inner, '/suffix')."""
    if not isinstance(d, dict):
        return None, ""
    for k, v in d.items():
        if k.lower() in WRAPPER_KEYS and isinstance(v, dict) and (
                looks_like_work(v) or extract_title(v) or extract_ids(v)):
            inner, suf = unwrap_work(v)
            return (inner if inner else v), ("/" + k + suf)
    return None, ""


# ---------------------------------------------------------------- text scoring

def norm_title(t: str) -> str:
    t = (t or "").lower()
    t = re.sub(r"<[^>]+>", " ", t)
    t = re.sub(r"&[a-z]+;", " ", t)
    t = PUNCT_RE.sub(" ", t)
    return " ".join(t.split())


def title_core(t: str) -> str:
    raw = (t or "").strip().lower()
    raw = re.sub(r"<[^>]+>", " ", raw)
    raw = re.split(r"\s*(?::|\u2014|\u2013|\s-\s)\s*", raw, maxsplit=1)[0]
    return norm_title(raw)


def tokenize(s: str) -> list:
    toks = re.findall(r"[a-z0-9][a-z0-9\-]+|[\u4e00-\u9fff]+", (s or "").lower())
    out = []
    for w in toks:
        w = w.strip("-")
        if len(w) >= 3 and w not in STOPWORDS:
            out.append(w)
    return out


def relevance(terms, text: str) -> float:
    terms = {t for t in (terms or []) if t}
    if not terms:
        return 0.0
    toks = set(tokenize(text))
    if not toks:
        return 0.0
    return len(terms & toks) / float(len(terms))


def title_similarity(a: str, b: str) -> float:
    import difflib
    na, nb = norm_title(a), norm_title(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    return difflib.SequenceMatcher(None, na, nb).ratio()


def pointer_escape(key: str) -> str:
    return str(key).replace("~", "~0").replace("/", "~1")


# ====================================================================== search-specific helpers

STOPWORDS_SEARCH = STOPWORDS | frozenset(
    """what which how why when where does do did is are was were compared compare comparison
    between among versus vs effect effects impact impacts association relationship relate related
    evidence current recent existing literature review overview explain explains mechanism mechanisms
    improve improves improved improvement gain gains whether using use used based""".split()
)

STANCE_NULL = (
    "no significant", "not significant", "no improvement", "did not improve", "does not improve",
    "no effect", "no association", "not associated", "no difference", "no benefit", "not effective",
    "no consistent improvement", "null result", "no consistent effect", "showed no", "fails to improve",
)
STANCE_NEG = (
    "contradict", "negative result", "does not work", "failed to improve", "no better", "worse",
    "harmful", "ineffective", "no gain", "fails to generalize", "negative effect", "decreases accuracy",
)
STANCE_POS = (
    "improve", "improves", "improved", "improvement", "effective", "benefit", "beneficial",
    "positive", "outperform", "outperforms", "superior", "enhance", "enhances", "enhanced",
    "significant improvement", "supports", "better than", "increase", "increases", "increased",
    "gain", "gains", "better performance",
)

STUDY_RANK = {
    "randomized": 5, "rct": 5, "meta_analysis": 5, "systematic_review": 4, "cohort": 4,
    "case_control": 3, "benchmark": 3, "experiment": 3, "empirical": 3, "analysis": 3,
    "cross_sectional": 2, "review": 2, "survey": 2, "opinion": 1, "comment": 1, "editorial": 1,
    "preprint": 2, "other": 1, "unknown": 0,
}


def contains_term(text: str, term: str) -> bool:
    """Case-insensitive phrase match; ASCII terms respect word boundaries."""
    if not text or not term:
        return False
    t = text.lower()
    q = term.strip().lower()
    if not q:
        return False
    if re.fullmatch(r"[a-z0-9 \-_.()/]+", q):
        pat = r"(?<![a-z0-9])" + re.escape(q).replace(r"\ ", r"[\s\-]+") + r"(?![a-z0-9])"
        return re.search(pat, t) is not None
    return q in t


def matched_terms(text: str, terms) -> list:
    out = []
    for t in terms:
        if contains_term(text, t) and t not in out:
            out.append(t)
    return out


def stance_class(text) -> str:
    """Classify an explicit finding/opinion string into positive / negative / null / unknown."""
    if not text:
        return "unknown"
    if isinstance(text, (list, tuple)):
        text = " ".join(str(x) for x in text)
    t = str(text).strip().lower()
    label = t.strip(" .;:!?")
    if label in ("positive", "supports", "support", "yes", "confirm", "confirms", "positive finding", "clear benefit"):
        return "positive"
    if label in ("negative", "contradicts", "contradict", "opposes", "refute", "refutes", "negative finding", "harm"):
        return "negative"
    if label in ("null", "no effect", "neutral", "no association", "none", "not significant", "no significant difference"):
        return "null"
    if label in ("mixed", "inconsistent", "conflicting", "controversial", "uncertain"):
        return "mixed"
    if any(p in t for p in ("mixed", "inconsistent", "conflicting evidence", "conflicting results", "controvers")):
        return "mixed"
    if any(p in t for p in STANCE_NULL):
        return "null"
    if any(p in t for p in STANCE_NEG):
        return "negative"
    if any(p in t for p in STANCE_POS):
        return "positive"
    return "unknown"


def study_type_class(t: str) -> str:
    t = (t or "").lower().replace("-", "_").replace(" ", "_")
    if "random" in t or "rct" in t or "trial" in t:
        return "randomized"
    if "meta" in t and "analysis" in t:
        return "meta_analysis"
    if "systematic" in t and "review" in t:
        return "systematic_review"
    if "cohort" in t:
        return "cohort"
    if "case_control" in t or "case control" in t:
        return "case_control"
    if "cross_sectional" in t or "cross sectional" in t:
        return "cross_sectional"
    if "benchmark" in t:
        return "benchmark"
    if "experiment" in t or "empirical" in t or "in_vitro" in t or "in vivo" in t:
        return "experiment"
    if "review" in t:
        return "review"
    if "survey" in t:
        return "survey"
    if "opinion" in t or "comment" in t or "editorial" in t or "perspective" in t:
        return "opinion"
    if "preprint" in t:
        return "preprint"
    if "analysis" in t:
        return "analysis"
    return "unknown"


def extract_study_type(rec: dict) -> str:
    for k in ("study_type", "study_design", "design", "publication_type", "pubtype", "type",
              "genre", "article_type", "paper_type"):
        v = rec.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
        if isinstance(v, list) and v and isinstance(v[0], str):
            return v[0].strip()
    return ""


def extract_sample_size(rec: dict):
    for k in ("sample_size", "sample", "n", "n_samples", "n_participants", "n_molecules",
              "n_papers", "participants", "cohort_size"):
        v = rec.get(k)
        if isinstance(v, (int, float)) and v > 0:
            return int(v), "field:" + k
        if isinstance(v, str):
            m = re.search(r"(\d[\d,]*)", v)
            if m:
                try:
                    return int(m.group(1).replace(",", "")), "field:" + k
                except ValueError:
                    pass
    text = extract_abstract(rec) or ""
    pats = [r"\bN\s*=\s*([\d,]{2,})", r"\bn\s*=\s*([\d,]{2,})",
            r"([\d,]{2,})\s+(?:participants|patients|subjects|molecules|compounds|samples|papers|studies)",
            r"sample of\s+([\d,]{2,})"]
    for p in pats:
        m = re.search(p, text, re.I)
        if m:
            try:
                return int(m.group(1).replace(",", "")), "abstract-regex"
            except ValueError:
                pass
    return None, "none"


def extract_stance(rec: dict):
    fields = ("finding_direction", "stance", "direction", "opinion", "key_finding", "finding",
              "conclusion", "conclusions", "result", "results", "claim")
    found = []
    src = ""
    for k in fields:
        v = rec.get(k)
        if isinstance(v, str) and v.strip():
            found.append(v.strip())
            src = src or k
        elif isinstance(v, list):
            vals = [x for x in v if isinstance(x, str) and x.strip()]
            if vals:
                found.append(" ".join(vals))
                src = src or k
        elif isinstance(v, dict):
            vals = [x for x in v.values() if isinstance(x, str)]
            if vals:
                found.append(" ".join(vals))
                src = src or k
    if not found:
        # fall back to title + first sentence of abstract
        t = extract_title(rec)
        ab = extract_abstract(rec)
        if ab:
            found = [t + " " + split_sentences(ab)[0]]
            src = "title+abstract"
        elif t:
            found = [t]
            src = "title"
    text = " ".join(found)
    return stance_class(text), text[:400], src


def extract_claim(rec: dict) -> str:
    for k in ("claim", "key_finding", "finding", "findings", "conclusion", "conclusions", "opinion",
              "result", "results", "summary"):
        v = rec.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()[:600]
        if isinstance(v, list):
            vals = [x for x in v if isinstance(x, str) and x.strip()]
            if vals:
                return "; ".join(vals)[:600]
        if isinstance(v, dict):
            vals = [x for x in v.values() if isinstance(x, str) and x.strip()]
            if vals:
                return "; ".join(vals)[:600]
    ab = extract_abstract(rec)
    return split_sentences(ab)[0][:400] if ab else ""


def extract_keywords(rec: dict) -> list:
    out = []
    for k in ("keywords", "keyword", "tags", "concepts", "mesh_terms", "meshTerms", "subjects"):
        v = rec.get(k)
        if isinstance(v, str):
            out.extend([x.strip() for x in re.split(r"[;,]", v) if x.strip()])
        elif isinstance(v, list):
            for x in v:
                if isinstance(x, str) and x.strip():
                    out.append(x.strip())
                elif isinstance(x, dict):
                    for kk in ("term", "name", "display_name", "label"):
                        if isinstance(x.get(kk), str):
                            out.append(x[kk])
    return out[:20]


def extract_labelled(rec: dict, keys) -> str:
    for k in keys:
        v = rec.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
        if isinstance(v, list):
            vals = [x for x in v if isinstance(x, str) and x.strip()]
            if vals:
                return "; ".join(vals)
    return ""


def extract_fixture(rec: dict) -> bool:
    for k in ("fixture", "is_fixture", "synthetic", "is_synthetic", "synthetic_fixture",
              "input_fixture", "data_origin", "origin", "label", "labels", "note", "notes", "tags"):
        v = rec.get(k)
        if v is True:
            return True
        if isinstance(v, str) and any(w in v.lower() for w in ("fixture", "synthetic", "not expected answer", "not a ground truth", "fabricated example")):
            return True
        if isinstance(v, list):
            if any(isinstance(x, str) and any(w in x.lower() for w in ("fixture", "synthetic")) for x in v):
                return True
    return False


def extract_rank(rec: dict):
    for k in ("rank", "position", "hit_rank", "result_index", "order"):
        v = rec.get(k)
        if isinstance(v, (int, float)):
            return int(v)
        if isinstance(v, str) and v.isdigit():
            return int(v)
    return None


def split_sentences(text: str) -> list:
    if not text:
        return []
    parts = re.split(r"(?<=[.!?。！？])\s+", text.strip())
    return [p.strip() for p in parts if p.strip()]


def best_span(text: str, terms) -> str:
    """Return the sentence of text containing the most term hits (verbatim; no new text)."""
    if not text or not terms:
        return ""
    sents = split_sentences(text) or [text]
    best, best_n = "", 0
    for s in sents:
        n = sum(1 for t in terms if contains_term(s, t))
        if n > best_n:
            best, best_n = s, n
    return best[:500]


def record_text(rec: dict, fields=None) -> str:
    parts = [extract_title(rec), extract_abstract(rec), " ".join(extract_keywords(rec))]
    for k in fields or ("claim", "key_finding", "finding", "conclusion", "opinion", "population",
                        "outcome", "intervention", "exposure", "study_type"):
        v = rec.get(k)
        if isinstance(v, str):
            parts.append(v)
        elif isinstance(v, list):
            parts.extend(x for x in v if isinstance(x, str))
    return " ".join(p for p in parts if p)


def fixture_note(rec: dict) -> str:
    for k in ("note", "notes", "label", "labels", "data_origin", "origin"):
        v = rec.get(k)
        if isinstance(v, str) and any(w in v.lower() for w in ("fixture", "synthetic", "not expected")):
            return v[:200]
        if isinstance(v, list):
            for x in v:
                if isinstance(x, str) and any(w in x.lower() for w in ("fixture", "synthetic", "not expected")):
                    return x[:200]
    return "labelled input fixture" if extract_fixture(rec) else ""


def as_list(v) -> list:
    if v is None:
        return []
    if isinstance(v, list):
        return v
    return [v]
