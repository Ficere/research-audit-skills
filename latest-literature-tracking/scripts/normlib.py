#!/usr/bin/env python3
"""Normalization and time utilities for literature tracking (stdlib only)."""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from datetime import date, datetime, timezone
from pathlib import Path

try:
    from zoneinfo import ZoneInfo  # type: ignore
except Exception:  # noqa: BLE001
    ZoneInfo = None


def jdump(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def jload(path: Path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return default


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_text(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def norm_ws(s) -> str:
    s = unicodedata.normalize("NFKC", str(s or "")).replace("\u00ad", "")
    s = re.sub(r"-\s*\n\s*", "-", s)
    return re.sub(r"\s+", " ", s).strip()


# ------------------------------------------------------------------ identifiers
DOI_RE = re.compile(r"10\.\d{4,9}/[^\s\"'<>]+", re.I)
ARXIV_NEW = re.compile(r"(\d{4}\.\d{4,5})(v\d+)?")
ARXIV_OLD = re.compile(r"([a-z\-]+(?:\.[A-Z]{2})?/\d{7})(v\d+)?", re.I)


def normalize_doi(value) -> str:
    s = str(value or "").strip()
    if not s:
        return ""
    s = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:\s*)", "", s, flags=re.I)
    s = s.strip().rstrip(".,;)")
    m = DOI_RE.search(s)
    if not m:
        return ""
    return m.group(0).lower()


def normalize_arxiv(value) -> str:
    s = str(value or "").strip()
    if not s:
        return ""
    s = re.sub(r"^(https?://arxiv\.org/(abs|pdf)/|arxiv:\s*)", "", s, flags=re.I)
    s = s.replace(".pdf", "")
    m = ARXIV_NEW.search(s)
    if m:
        return m.group(1)
    m = ARXIV_OLD.search(s)
    if m:
        return m.group(1).lower()
    return ""


def normalize_pmid(value) -> str:
    s = str(value or "").strip()
    s = re.sub(r"^(pmid:\s*|https?://pubmed\.ncbi\.nlm\.nih\.gov/)", "", s, flags=re.I)
    s = s.strip("/ ")
    return s if s.isdigit() else ""


_STOP = {"a", "an", "the", "of", "and", "or", "for", "in", "on", "to", "with", "by"}


def normalize_title(title) -> str:
    s = unicodedata.normalize("NFKC", str(title or "")).lower()
    s = s.replace("&", " and ")
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"[^\w\s]", " ", s)
    toks = [t for t in s.split() if t not in _STOP]
    return " ".join(toks)


def title_key(title) -> str:
    t = normalize_title(title)
    if not t:
        return ""
    return "title:" + hashlib.sha1(t.encode("utf-8")).hexdigest()[:12]


def first_author_family(authors):
    if not authors:
        return ""
    a = authors[0]
    if isinstance(a, dict):
        return str(a.get("family") or a.get("last") or a.get("name") or a.get("literal") or "").strip().lower()
    s = str(a)
    return s.split(",")[0].strip().lower() if "," in s else s.split()[-1].strip().lower() if s.split() else ""


def extract_year(value) -> str:
    m = re.search(r"(19|20)\d{2}", str(value or ""))
    return m.group(0) if m else ""


def record_ids(rec) -> dict:
    """Collect normalized identifiers from common field names."""
    doi = (rec.get("doi") or rec.get("DOI") or rec.get("doi_url") or "")
    if not doi and isinstance(rec.get("ids"), dict):
        doi = rec["ids"].get("doi", "")
    arxiv = (rec.get("arxiv_id") or rec.get("arxiv") or rec.get("arXiv") or
             rec.get("eprint") or rec.get("arxiv_url") or "")
    if not arxiv and isinstance(rec.get("ids"), dict):
        arxiv = rec["ids"].get("arxiv", "")
    pmid = (rec.get("pmid") or rec.get("PubMed ID") or rec.get("pubmed_id") or "")
    if not pmid and isinstance(rec.get("ids"), dict):
        pmid = rec["ids"].get("pmid", "")
    url = str(rec.get("url") or rec.get("link") or rec.get("source_url") or "")
    if not doi:
        m = DOI_RE.search(url)
        if m:
            doi = m.group(0)
    if not arxiv and "arxiv.org" in url.lower():
        arxiv = url
    return {"doi": normalize_doi(doi), "arxiv": normalize_arxiv(arxiv), "pmid": normalize_pmid(pmid)}


def record_title(rec) -> str:
    return str(rec.get("title") or rec.get("name") or rec.get("headline") or "").strip()


def record_authors(rec):
    a = rec.get("authors") or rec.get("author") or rec.get("creator") or []
    if isinstance(a, str):
        a = [x.strip() for x in a.split(";") if x.strip()] or [a]
    return a if isinstance(a, list) else []


def record_source(rec) -> str:
    return str(rec.get("source") or rec.get("database") or rec.get("provider") or
               rec.get("origin") or rec.get("source_name") or "unknown").strip().lower()


def record_source_id(rec) -> str:
    sid = rec.get("source_id") or rec.get("id") or rec.get("record_id") or rec.get("entry_id") or re.sub(r"\W+", "", str(rec.get("url") or ""))[:40]
    return str(sid or "")


def record_type(rec) -> str:
    t = str(rec.get("type") or rec.get("content_type") or rec.get("kind") or rec.get("relation") or "").strip().lower()
    title = record_title(rec).lower()
    if "retract" in t or title.startswith("retraction") or rec.get("retracted") is True and t in ("retraction", "retraction_notice"):
        return "retraction"
    if "correct" in t or "erratum" in t or title.startswith("correction") or title.startswith("erratum"):
        return "correction"
    if "preprint" in t or "posted" in t:
        return "preprint"
    if rec.get("version") and str(rec.get("version")).lower().startswith(("v", "preprint")):
        return "preprint"
    if "article" in t or "journal" in t or "published" in t or t == "paper":
        return "published"
    if rec.get("journal") or rec.get("venue"):
        return "published"
    if record_ids(rec).get("arxiv") and not record_ids(rec).get("doi"):
        return "preprint"
    return t or "unknown"


# ------------------------------------------------------------------ time
def _tz(name, default_tz):
    name = name or default_tz or "UTC"
    if ZoneInfo is None:
        return timezone.utc
    try:
        return ZoneInfo(name)
    except Exception:
        try:
            return ZoneInfo(default_tz) if default_tz else timezone.utc
        except Exception:
            return timezone.utc


def parse_dt(value, tz_name=None, default_tz="UTC"):
    """Parse ISO date/datetime (Z, offset, or naive in tz_name) -> aware UTC datetime or None."""
    if value is None:
        return None
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, date):
        dt = datetime(value.year, value.month, value.day)
    else:
        s = str(value).strip()
        if not s:
            return None
        s = s.replace("Z", "+00:00").replace("z", "+00:00")
        s = re.sub(r"\s+(UTC|GMT)$", "+00:00", s, flags=re.I)
        try:
            dt = datetime.fromisoformat(s)
        except Exception:
            m = re.search(r"(19|20)\d{2}[-/](\d{1,2})[-/](\d{1,2})", s)
            if not m:
                return None
            try:
                y, mo, d = (int(x) for x in m.groups())
                dt = datetime(y, mo, d)
            except Exception:
                return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=_tz(tz_name, default_tz))
    return dt.astimezone(timezone.utc)


def iso(dt) -> str:
    if dt is None:
        return ""
    if isinstance(dt, str):
        return dt
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def record_times(rec, tz_name=None, default_tz="UTC") -> dict:
    """Extract likely timestamps: indexed (when the source indexed it), published, updated."""
    def first(*names):
        for n in names:
            if rec.get(n) not in (None, ""):
                return rec.get(n)
        return None

    indexed = first("indexed_at", "indexed", "date_indexed", "first_indexed", "added_at", "created_at", "ingest_time")
    published = first("published", "published_at", "publication_date", "issued", "pub_date", "date", "year")
    updated = first("updated", "updated_at", "source_updated_at", "modified", "revision_date", "last_updated")
    online = first("online", "online_date", "epub", "posted")
    return {
        "indexed": parse_dt(indexed, tz_name, default_tz),
        "published": parse_dt(published, tz_name, default_tz),
        "updated": parse_dt(updated, tz_name, default_tz),
        "online": parse_dt(online, tz_name, default_tz),
    }


def event_time(rec, tz_name=None, default_tz="UTC"):
    """Best timestamp for 'when did this source tell us about it'."""
    t = record_times(rec, tz_name, default_tz)
    return t["indexed"] or t["updated"] or t["online"] or t["published"]
