#!/usr/bin/env python3
"""Extract provenance-carrying metadata for every library file.

Sources (highest priority first):
  1. explicit sidecar / global metadata records (CSV/JSON/JSONL/YAML) + admin notes
  2. embedded PDF Info/XMP metadata
  3. first-page text signals (title/DOI/arXiv/year/venue/version)
  4. filename heuristics
Admin notes also provide aliases and version relations (preprint/published/supplement/duplicate/
revised/erratum). Unreadable files keep sidecar-derived metadata and are marked honestly.

Outputs <work>/records.json, <work>/aliases.json, <work>/relations.json, <work>/metadata_log.json.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
from html import unescape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from srclib import jdump, jload, norm_ws, sha256_file

FIELD_ALIASES = {
    "title": ["title", "name", "paper_title", "article_title", "标题"],
    "authors": ["authors", "author", "creator", "creators", "作者"],
    "year": ["year", "pub_year", "publication_year", "published_year", "date", "年份"],
    "venue": ["journal", "venue", "container", "container_title", "publication", "journal_title",
              "source", "期刊", "会议"],
    "doi": ["doi", "DOI", "identifier_doi"],
    "arxiv_id": ["arxiv", "arxiv_id", "arxivid", "arxiv-id"],
    "doc_type": ["type", "doc_type", "document_type", "kind", "category", "item_type", "类型"],
    "version": ["version", "version_type", "status", "版本"],
    "keywords": ["keywords", "tags", "subjects", "关键词", "标签"],
    "abstract": ["abstract", "summary", "摘要"],
    "volume": ["volume", "卷"], "issue": ["issue", "期"], "pages": ["pages", "page", "页码"],
    "isbn": ["isbn"], "pmid": ["pmid"], "url": ["url", "link", "链接"],
    "language": ["language", "lang"], "notes": ["notes", "note", "comment", "备注"],
    "aliases": ["aliases", "alias", "also_known_as", "旧名", "别名"],
    "retracted": ["retracted", "is_retracted"],
    "file": ["file", "filename", "file_name", "path", "name", "id", "file_id", "文件", "文件名"],
}
TYPE_NORM = [
    ("preprint", r"preprint|pre-print|预印本|\barxiv\b|biorxiv|medrxiv|ssrn|posted"),
    ("supplement", r"supplement|supplementary|supporting information|补充材料|附录"),
    ("thesis", r"thesis|dissertation|学位论文|硕士|博士"),
    ("conference", r"conference|proceedings|会议"),
    ("dataset", r"dataset|data set|数据集"),
    ("review", r"review|meta-analysis|systematic review|综述|荟萃"),
    ("erratum", r"erratum|corrigendum|correction|勘误|更正"),
    ("book", r"\bbook\b|chapter|专著|章节"),
    ("journal-article", r"journal[- ]article|research article|original article|期刊论文|期刊文章|article|论文"),
    ("other", r"other|其他"),
]
VERSION_NORM = [
    ("published", r"published|final|version of record|vor|期刊论文|正式版|发表"),
    ("preprint", r"preprint|pre-print|预印本|\barxiv\b|biorxiv|medrxiv|ssrn|posted"),
    ("accepted", r"accepted|postprint|author manuscript|录用"),
    ("supplement", r"supplement|supplementary|supporting information|补充材料|附录"),
    ("revised", r"revised|revision|修订|version\s*2|\bv2\b"),
    ("erratum", r"erratum|corrigendum|correction|勘误|更正"),
    ("retracted", r"retracted|withdrawn|撤稿|撤回"),
    ("thesis", r"thesis|dissertation|学位论文"),
    ("conference", r"conference|proceedings|会议"),
    ("dataset", r"dataset|数据集"),
    ("admin", r"admin|metadata|catalog|notes"),
    ("unknown", r"unknown|未知"),
]
DOI_RX = re.compile(r"10\.\d{4,9}/[-._;()/:A-Za-z0-9<>]+")
ARXIV_RX = re.compile(r"(?:arXiv[:\s]*)?((?:19|20)\d{2}\.\d{4,5}(?:v\d+)?|[a-z\-]+/\d{7})", re.I)
YEAR_RX = re.compile(r"\b(19[5-9]\d|20\d{2})\b")


def norm_type(v):
    s = norm_ws(str(v or "")).lower()
    for name, rx in TYPE_NORM:
        if re.search(rx, s):
            return name
    return s or None


def norm_version(v):
    s = norm_ws(str(v or "")).lower()
    if not s:
        return None
    for name, rx in VERSION_NORM:
        if re.search(rx, s):
            return name
    return s


def clean_doi(v):
    m = DOI_RX.search(str(v or ""))
    return m.group(0).rstrip(".,;:)]}>\"'") if m else None


def norm_authors(v):
    if v is None:
        return None
    if isinstance(v, list):
        out = []
        for x in v:
            if isinstance(x, dict):
                out.append(norm_ws(x.get("name") or ((x.get("given") or "") + " " + (x.get("family") or ""))))
            else:
                out.append(norm_ws(str(x)))
        return [x for x in out if x]
    s = norm_ws(str(v))
    if not s:
        return None
    parts = re.split(r"\s*;\s*|\s*\|\s*|\s+and\s+|\s*&\s*", s) if re.search(r";|\||\band\b|&", s) else [s]
    return [p.strip() for p in parts if p.strip()]


def norm_year(v):
    m = YEAR_RX.search(str(v or ""))
    return int(m.group(1)) if m else None


def norm_keywords(v):
    if v is None:
        return []
    if isinstance(v, list):
        return [norm_ws(str(x)) for x in v if norm_ws(str(x))]
    return [p.strip() for p in re.split(r"[;,|]", str(v)) if p.strip()]


def norm_aliases(v):
    if v is None:
        return []
    if isinstance(v, list):
        return [norm_ws(str(x)) for x in v if norm_ws(str(x))]
    return [p.strip() for p in re.split(r"[;,|]", str(v)) if p.strip()]


def key_norm(s):
    """Loose key for matching file names/stems: lowercase alnum only."""
    s = Path(str(s)).name if any(sep in str(s) for sep in ("/", "\\")) else str(s)
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", s.lower())


def read_text(path: Path):
    try:
        raw = path.read_bytes()
    except Exception as e:  # noqa: BLE001
        return "", f"{type(e).__name__}: {e}"
    for enc in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            return raw.decode(enc), None
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace"), "decoding-fallback"


# ------------------------------------------------------------------ metadata parsers
def row_to_fields(row):
    out = {}
    for k, v in row.items():
        if k is None:
            continue
        key = str(k).strip()
        low = key.lower()
        target = None
        for field, aliases in FIELD_ALIASES.items():
            if low == field.lower() or low in [a.lower() for a in aliases]:
                target = field
                break
        if target and v not in (None, ""):
            out[target] = v
    return out


def parse_csv_meta(path: Path):
    raw, err = read_text(path)
    if err:
        return [], {"path": str(path), "error": err}
    delim = "\t" if path.suffix.lower() == ".tsv" else ","
    rows = list(csv.DictReader(io.StringIO(raw), delimiter=delim))
    records = []
    for i, r in enumerate(rows, start=2):
        f = row_to_fields(r)
        if f:
            f["_row"] = i
            records.append(f)
    return records, {"path": str(path), "format": "csv", "rows": len(rows), "records": len(records)}


def parse_json_meta(path: Path):
    d = jload(path, None)
    if d is None:
        return [], {"path": str(path), "error": "invalid json"}
    items = []
    if isinstance(d, list):
        items = d
    elif isinstance(d, dict):
        for k in ("records", "items", "files", "documents", "metadata", "entries", "library"):
            if isinstance(d.get(k), list):
                items = d[k]
                break
        if not items:
            # mapping id/path -> fields
            cand = []
            for k, v in d.items():
                if isinstance(v, dict) and any(any(a.lower() in [kk.lower() for kk in v] for a in aliases)
                                               for aliases in FIELD_ALIASES.values()):
                    vv = dict(v)
                    vv.setdefault("file", k)
                    cand.append(vv)
            items = cand
    records = []
    for i, it in enumerate(items, start=0):
        if not isinstance(it, dict):
            continue
        f = row_to_fields(it)
        if f:
            f["_row"] = i
            records.append(f)
    return records, {"path": str(path), "format": "json", "records": len(records)}


def parse_yaml_meta(path: Path):
    """Minimal YAML subset: list of mappings with `- file: ...` items, or top-level key: value."""
    raw, err = read_text(path)
    if err:
        return [], {"path": str(path), "error": err}
    items, cur = [], None
    for ln in raw.splitlines():
        s = ln.rstrip()
        if not s.strip() or s.lstrip().startswith("#"):
            continue
        if re.match(r"^\s*-\s+", s):
            if cur:
                items.append(cur)
            cur = {}
            s = re.sub(r"^\s*-\s+", "", s)
        m = re.match(r"^\s*([A-Za-z_\- ]+):\s*(.*)$", s)
        if m and cur is not None:
            cur[m.group(1).strip()] = m.group(2).strip().strip("'\"")
    if cur:
        items.append(cur)
    records = []
    for i, it in enumerate(items, start=0):
        f = row_to_fields(it)
        if f:
            f["_row"] = i
            records.append(f)
    return records, {"path": str(path), "format": "yaml", "records": len(records)}


def collect_metadata_records(root: Path, files, brief):
    """All explicit metadata records with source info."""
    out = []  # (fields, origin)
    meta_paths = []
    for f in files:
        role = f["role"]
        p = root / f["path"]
        if role in {"metadata", "metadata_or_other", "admin_notes"} and p.suffix.lower() in {".csv", ".tsv", ".json", ".jsonl", ".yaml", ".yml"}:
            meta_paths.append((p, role))
    for f in files:
        if f["role"] != "metadata" and f["path"] not in brief.get("meta_files", []):
            continue
        p = root / f["path"]
        if p.suffix.lower() in {".csv", ".tsv", ".json", ".jsonl", ".yaml", ".yml"} and (p, f["role"]) not in meta_paths:
            meta_paths.append((p, f["role"]))
    # per-file sidecars (same stem .json/.yaml/.yml/.csv) even if role is metadata
    by_name = {}
    for p, role in meta_paths:
        if p.suffix.lower() in {".json", ".jsonl"}:
            recs, info = parse_json_meta(p)
        elif p.suffix.lower() in {".csv", ".tsv"}:
            recs, info = parse_csv_meta(p)
        elif p.suffix.lower() in {".yaml", ".yml"}:
            recs, info = parse_yaml_meta(p)
        else:
            recs, info = [], {"path": str(p)}
        for i, r in enumerate(recs):
            r["_origin"] = f"{p.relative_to(root).as_posix()}#row{r.get('_row', i + 1)}"
            r["_origin_file"] = p.relative_to(root).as_posix()
            out.append(r)
        by_name[p.relative_to(root).as_posix()] = info
    return out, by_name


# ------------------------------------------------------------------ PDF embedded metadata
def _pdf_str(raw: bytes):
    s = raw.decode("latin-1", "replace")
    s = re.sub(r"\\([nrtbf()\\])", lambda m: {"n": "\n", "r": "\r", "t": "\t", "b": "\b", "f": "\f",
                                             "(": "(", ")": ")", "\\": "\\"}[m.group(1)], s)
    return norm_ws(unescape(s))


def pdf_embedded(path: Path):
    try:
        raw = path.read_bytes()
    except Exception:  # noqa: BLE001
        return {}
    info = {"encrypted": b"/Encrypt" in raw[-200000:], "pdf_header": raw.startswith(b"%PDF")}
    if not raw.startswith(b"%PDF"):
        return info
    for key in ("Title", "Author", "Subject", "Keywords", "CreationDate", "ModDate", "Producer"):
        m = re.search(rb"/" + key.encode() + rb"\s*\(((?:\\.|[^\\()])*)\)", raw)
        if m:
            info[key] = _pdf_str(m.group(1))
        else:
            mh = re.search(rb"/" + key.encode() + rb"\s*<([0-9A-Fa-f\s]+)>", raw)
            if mh:
                try:
                    b = bytes.fromhex(re.sub(rb"\s+", b"", mh.group(1)).decode())
                    if b.startswith(b"\xfe\xff"):
                        info[key] = b[2:].decode("utf-16-be", "replace")
                    else:
                        info[key] = b.decode("latin-1", "replace")
                except Exception:  # noqa: BLE001
                    pass
    for tag, key in (("dc:title", "xmp_title"), ("dc:description", "xmp_description")):
        m = re.search(rb"<" + tag.encode() + rb">(.*?)</" + tag.encode() + rb">", raw, re.S)
        if m:
            txt = re.sub(rb"<[^>]+>", b" ", m.group(1))
            info[key] = norm_ws(txt.decode("utf-8", "replace"))
    m = re.search(rb"<dc:creator>(.*?)</dc:creator>", raw, re.S)
    if m:
        names = re.findall(rb"<rdf:li[^>]*>(.*?)</rdf:li>", m.group(1), re.S)
        if names:
            info["xmp_creators"] = [norm_ws(n.decode("utf-8", "replace")) for n in names]
    for tag in (b"prism:doi", b"citation_doi"):
        m = re.search(rb"<" + tag + rb"[^>]*>(.*?)</" + tag + rb">", raw, re.S)
        if m:
            info["xmp_doi"] = clean_doi(m.group(1).decode("utf-8", "replace"))
    return info


# ------------------------------------------------------------------ source text signals
def find_source(sources, rel):
    for s in sources:
        if s.get("path") == rel:
            return s
    return None


def text_signals(src):
    if not src or not src.get("pages"):
        return {}
    blocks = [(pg["page"], b["text"]) for pg in src["pages"] for b in pg["blocks"]]
    full = "\n".join(t for _, t in blocks)
    sig = {"chars": len(full.strip()), "n_blocks": len(blocks)}
    head = blocks[:12]
    head_text = "\n".join(t for _, t in head[:6])
    # title: first plausible block
    for pg, t in head:
        tl = t.strip()
        if 10 <= len(tl) <= 300 and not DOI_RX.fullmatch(tl) and not re.search(
                r"^(abstract|summary|keywords?|doi|arxiv|received|accepted|published|©|copyright|www\.|https?://)",
                tl, re.I):
            if re.match(r"^title\s*[:：]\s*", tl, re.I):
                tl = re.sub(r"^title\s*[:：]\s*", "", tl, flags=re.I)
            sig["title"] = norm_ws(tl)
            break
    m = re.search(r"(?:authors?|by)\s*[:：]\s*(.+)", head_text, re.I)
    if m:
        sig["authors"] = norm_authors(m.group(1)[:300])
    m = DOI_RX.search(full)
    if m:
        sig["doi"] = clean_doi(m.group(0))
    m = ARXIV_RX.search(full)
    if m:
        sig["arxiv_id"] = m.group(1)
    # year: prefer explicit publication/copyright lines
    ym = re.search(r"(?:published|publication|©|copyright|date)\s*[:：]?\s*(19|20)\d{2}", full[:4000], re.I) or \
        re.search(r"\b(19[5-9]\d|20\d{2})\b", head_text)
    if ym:
        y = YEAR_RX.search(ym.group(0))
        if y:
            sig["year"] = int(y.group(1))
    venue = None
    for pg, t in head:
        v = re.search(r"(Journal of [A-Z][A-Za-z&:,\- ]{2,60}|Proceedings of [^,.\n]{2,80}|"
                      r"bioRxiv|medRxiv|arXiv|Nature [A-Z][A-Za-z ]{2,30}|Science [A-Z][A-Za-z ]{2,40}|"
                      r"Sleep Medicine Reviews|Journal of Sleep Research)", t)
        if v:
            venue = norm_ws(v.group(1))
            break
    if venue:
        sig["venue"] = venue
    ver = None
    for name, rx in VERSION_NORM:
        if name in {"admin", "unknown"}:
            continue
        if re.search(r"\b" + rx + r"\b", head_text + " " + full[:600], re.I):
            ver = name
            break
    if ver:
        sig["version"] = ver
    for name, rx in TYPE_NORM:
        if name in {"other", "journal-article"}:
            continue
        if re.search(r"\b" + rx + r"\b", head_text + " " + full[:1500], re.I):
            sig["doc_type"] = name
            break
    sig["text"] = full[:20000]
    return sig


# ------------------------------------------------------------------ filename signals
def filename_signals(name: str):
    stem = Path(name).stem
    sig = {}
    m = DOI_RX.search(stem)
    if m:
        sig["doi"] = clean_doi(m.group(0))
    m = re.search(r"(?:^|[_\- ])((?:19|20)\d{2})(?:[_\- .]|$)", stem)
    if m:
        sig["year"] = int(m.group(1))
    # first author + year at start: Author2023..., Author_2023_...
    m = re.match(r"^([A-Z][A-Za-z'\-]+)[_\- ]?((?:19|20)\d{2})(?:[_\- .](.*))?$", stem)
    if m:
        sig["first_author"] = m.group(1)
        if "year" not in sig:
            sig["year"] = int(m.group(2))
        if m.group(3):
            sig["title_hint"] = re.sub(r"[_\-]+", " ", m.group(3)).strip()
    low = stem.lower()
    for name, rx in VERSION_NORM:
        if name in {"admin", "unknown"}:
            continue
        if re.search(r"(^|[_\- ])" + rx + r"($|[_\- ])", low):
            sig["version"] = name
            break
    for name, rx in TYPE_NORM:
        if name in {"other", "journal-article"}:
            continue
        if re.search(r"(^|[_\- ])" + rx + r"($|[_\- ])", low):
            sig["doc_type"] = name
            break
    sig["title_hint"] = sig.get("title_hint") or re.sub(r"[_\-]+", " ", stem).strip()
    return sig


# ------------------------------------------------------------------ admin notes
REL_PATTERNS = [
    ("published_version_of", r"\bpublished(?:\s+version|\s+article)?(?:\s+of)?\b|\bfinal(?:\s+version)?\s+of\b|正式版|发表版|是.{0,30}的正式版"),
    ("preprint_of", r"\bpreprint\s+of\b|\bpre-?print\b.*\bof\b|预印本|是.{0,30}的预印本"),
    ("supplement_to", r"\bsupplement(?:ary)?(?:\s+material)?\s+(?:to|for|of)\b|\bsupplement(?:s|ed)?\b|补充材料|附录|附件"),
    ("duplicate_of", r"\bduplicate(?:\s+download|\s+copy)?\s+of\b|\bexact\s+copy\s+of\b|\bsame\s+as\b|重复|副本|拷贝"),
    ("revised_version_of", r"\brevis(?:ed|ion)\s+(?:version\s+)?of\b|\bnewer\s+version\s+of\b|修订版|修订"),
    ("erratum_for", r"\berratum\s+for\b|\bcorrigendum\s+(?:for|to)\b|\bcorrection\s+(?:for|to)\b|勘误|更正"),
    ("retracted_version_of", r"\bretract(?:ed|ion)\s+(?:of|for)\b|\bwithdrawn\b|撤稿|撤回"),
    ("alias_of", r"\balias\s+(?:of|for)\b|\balso\s+known\s+as\b|别名|又称"),
]


def parse_admin_notes(files, root, records_by_id, alias_map):
    """Parse README/version/alias notes for aliases and version relations."""
    relations, aliases, notes = [], {}, []
    known = []
    for f in files:
        for k in (f["name"], Path(f["name"]).stem, f["path"], key_norm(f["name"]), key_norm(Path(f["name"]).stem)):
            known.append(k.lower())
    known_set = set(known)

    def resolve(token):
        t = token.strip().strip("`'\"()[]<>,.;:，。；：")
        if not t:
            return None
        tl = t.lower()
        for f in files:
            if t in (f["name"], f["path"]) or tl in (f["name"].lower(), f["path"].lower()):
                return f
        for f in files:
            if key_norm(t) and key_norm(t) in {key_norm(f["name"]), key_norm(Path(f["name"]).stem)}:
                return f
        if t in aliases:
            return records_by_id.get(aliases[t])
        return None

    for f in files:
        if f["role"] not in {"admin_notes", "metadata"}:
            continue
        if f["ext"] not in {".md", ".txt", ".yaml", ".yml"}:
            continue
        path = root / f["path"]
        raw, err = read_text(path)
        if err:
            continue
        for ln_no, line in enumerate(raw.splitlines(), start=1):
            s = line.strip()
            if not s or s.startswith(("#", "<!--", "```")):
                continue
            s_clean = re.sub(r"^[-*•]\s+|\d+[.)]\s+", "", s)
            low = s_clean.lower()
            # alias forms: "Alias: old -> new", "old -> new", "old = new", "alias: old (alias of new)"
            m_al = re.match(r"^alias(?:es)?\s*[:：]\s*(.+?)\s*(?:->|=>|→|↔)\s*(.+?)\s*$", s_clean, re.I)
            m_arrow = re.match(r"^(.{2,90}?)\s*(?:->|=>|→|↔)\s*(.{2,90}?)\s*$", s_clean)
            if not m_al and ("alias" in low or "别名" in low):
                m_al = re.match(r"^alias(?:es)?\s*[:：]\s*(.+?)\s*(?:=|is\s+alias\s+of|别名)\s*(.+?)\s*$", s_clean, re.I)
            ma = m_al or m_arrow
            if ma:
                a_tok, b_tok = ma.group(1).strip().strip("`'\" "), ma.group(2).strip().strip("`'\" ")
                a_tok = re.sub(r"(?i)^alias(?:es)?\s*[:：]\s*", "", a_tok)
                fa, fb = resolve(a_tok), resolve(b_tok)
                if fb and not fa:
                    aliases[a_tok] = fb["file_id"]
                    alias_map[a_tok.lower()] = fb["file_id"]
                    relations.append({"type": "alias_of", "alias": a_tok, "source_file": fb["file_id"],
                                      "target_file": fb["file_id"], "raw": s,
                                      "locator": f"{f['path']}#L{ln_no}", "note": "alias token -> file"})
                    continue
                if fa and fb and fa["file_id"] != fb["file_id"]:
                    aliases[a_tok] = fb["file_id"]
                    alias_map[a_tok.lower()] = fb["file_id"]
                    relations.append({"type": "alias_of", "source_file": fa["file_id"], "target_file": fb["file_id"],
                                      "raw": s, "locator": f"{f['path']}#L{ln_no}", "note": "alias"})
                    continue
            # relation: A is <rel> B / B is <rel> of A
            matched = False
            for rel, rx in REL_PATTERNS:
                if not re.search(rx, s_clean, re.I):
                    continue
                # find file tokens mentioned in the line
                toks = []
                for f2 in files:
                    names = [f2["name"], Path(f2["name"]).stem]
                    for nm in names:
                        if nm and len(nm) > 3 and re.search(r"(?<![A-Za-z0-9_\-])" + re.escape(nm) + r"(?![A-Za-z0-9_\-])", s_clean, re.I):
                            toks.append((s_clean.lower().find(nm.lower()), f2))
                            break
                if rel == "alias_of" and not toks:
                    continue
                if len(toks) >= 2:
                    toks.sort(key=lambda x: x[0])
                    first, second = toks[0][1], toks[1][1]
                    # "A is the published version of B" -> A=published, B=preprint
                    if re.search(r"\bis\s+(?:the\s+|a\s+)?(?:published|preprint|supplement|supplementary|duplicate|"
                                 r"revised|erratum|newer|final|journal)", s_clean, re.I) or re.search(r"是|为", s_clean):
                        src, tgt = first, second
                    else:
                        src, tgt = first, second
                    if rel == "preprint_of":
                        # "B is the preprint of A" or "preprint of A is B"
                        if re.search(r"\bof\s+" + re.escape(second["name"]) + r"|\bof\s+" + re.escape(Path(second["name"]).stem), s_clean, re.I):
                            src, tgt = second, first
                    relations.append({"type": rel, "source_file": src["file_id"], "target_file": tgt["file_id"],
                                      "raw": s, "locator": f"{f['path']}#L{ln_no}", "note": "admin relation"})
                    matched = True
                    break
                if len(toks) == 1:
                    # single file with version keyword: e.g. "X is a preprint" / "X is the published version"
                    f1 = toks[0][1]
                    notes.append({"file_id": f1["file_id"], "raw": s, "locator": f"{f['path']}#L{ln_no}",
                                  "relation_hint": rel})
                    matched = True
                    break
            if matched:
                continue
            # alias via "X (alias of Y)" handled by relation; explicit "old name: X" etc.
            m = re.search(r"(?:alias|别名)\s*[:：]\s*([^,;]+)", s_clean, re.I)
            if m:
                alias = m.group(1).strip()
                toks = [f2["file_id"] for f2 in files if f2["name"] in s_clean]
                if alias and toks:
                    aliases[alias] = toks[0]
                    alias_map[alias.lower()] = toks[0]
    return relations, aliases, notes


# ------------------------------------------------------------------ merge fields
def merge_fields(fid, sidecar, embedded, text_sig, fname_sig):
    """Choose each field by priority and keep conflicts/provenance."""
    cand = {}

    def add(field, value, source, priority, evidence=""):
        if value in (None, "", []):
            return
        if field == "title":
            value = norm_ws(str(value))
        elif field == "authors":
            value = norm_authors(value)
            if not value:
                return
        elif field == "year":
            value = norm_year(value)
            if not value:
                return
        elif field == "doi":
            value = clean_doi(value)
            if not value:
                return
        elif field == "doc_type":
            value = norm_type(value)
        elif field == "version":
            value = norm_version(value)
        elif field == "keywords":
            value = norm_keywords(value)
            if not value:
                return
        elif field == "aliases":
            value = norm_aliases(value)
            if not value:
                return
        elif field == "arxiv_id":
            m = ARXIV_RX.search(str(value))
            value = m.group(1) if m else norm_ws(str(value))
        else:
            value = norm_ws(str(value))
        if value in (None, "", []):
            return
        cand.setdefault(field, []).append({"value": value, "source": source, "priority": priority, "evidence": evidence})

    for fld, v in sidecar.items():
        if fld.startswith("_") or fld in {"file", "aliases"}:
            continue
        add(fld, v, sidecar.get("_origin", "metadata record"), 10, str(v)[:200])
    if sidecar.get("aliases"):
        add("aliases", sidecar["aliases"], sidecar.get("_origin", "metadata record"), 10, str(sidecar["aliases"])[:200])
    if embedded:
        if embedded.get("Title"):
            add("title", embedded["Title"], "pdf:Info.Title", 20, embedded["Title"])
        if embedded.get("xmp_title"):
            add("title", embedded["xmp_title"], "pdf:XMP.dc:title", 18, embedded["xmp_title"])
        if embedded.get("Author"):
            add("authors", embedded["Author"], "pdf:Info.Author", 20, embedded["Author"])
        if embedded.get("xmp_creators"):
            add("authors", embedded["xmp_creators"], "pdf:XMP.dc:creator", 18, " | ".join(embedded["xmp_creators"]))
        if embedded.get("Keywords"):
            add("keywords", embedded["Keywords"], "pdf:Info.Keywords", 20, embedded["Keywords"])
        if embedded.get("Subject"):
            add("abstract", embedded["Subject"], "pdf:Info.Subject", 20, embedded["Subject"][:200])
        if embedded.get("xmp_description"):
            add("abstract", embedded["xmp_description"], "pdf:XMP.dc:description", 22, embedded["xmp_description"][:200])
        if embedded.get("xmp_doi"):
            add("doi", embedded["xmp_doi"], "pdf:XMP.prism:doi", 15, embedded["xmp_doi"])
        if embedded.get("CreationDate"):
            add("year", embedded["CreationDate"], "pdf:Info.CreationDate", 30, embedded["CreationDate"])
    if text_sig:
        if text_sig.get("title"):
            add("title", text_sig["title"], "text:first_page", 30, text_sig["title"][:200])
        if text_sig.get("authors"):
            add("authors", text_sig["authors"], "text:first_page", 30, str(text_sig["authors"])[:200])
        if text_sig.get("doi"):
            add("doi", text_sig["doi"], "text:doi_regex", 28, text_sig["doi"])
        if text_sig.get("arxiv_id"):
            add("arxiv_id", text_sig["arxiv_id"], "text:arxiv_regex", 28, text_sig["arxiv_id"])
        if text_sig.get("year"):
            add("year", text_sig["year"], "text:first_page", 35, str(text_sig["year"]))
        if text_sig.get("venue"):
            add("venue", text_sig["venue"], "text:first_page", 35, text_sig["venue"])
        if text_sig.get("version"):
            add("version", text_sig["version"], "text:version_signal", 35, text_sig["version"])
        if text_sig.get("doc_type"):
            add("doc_type", text_sig["doc_type"], "text:type_signal", 35, text_sig["doc_type"])
    if fname_sig:
        if fname_sig.get("doi"):
            add("doi", fname_sig["doi"], "filename:doi", 40, fname_sig["doi"])
        if fname_sig.get("year"):
            add("year", fname_sig["year"], "filename:year", 45, str(fname_sig["year"]))
        if fname_sig.get("version"):
            add("version", fname_sig["version"], "filename:version", 45, fname_sig["version"])
        if fname_sig.get("doc_type"):
            add("doc_type", fname_sig["doc_type"], "filename:type", 45, fname_sig["doc_type"])
        if fname_sig.get("title_hint"):
            add("title", fname_sig["title_hint"], "filename:title_hint", 60, fname_sig["title_hint"])
        if fname_sig.get("first_author"):
            add("authors", [fname_sig["first_author"]], "filename:first_author", 60, fname_sig["first_author"])
    fields, conflicts = {}, []
    for field, items in cand.items():
        items.sort(key=lambda x: x["priority"])
        # dedupe equal values (normalized)
        def nk(v):
            return json.dumps(v, ensure_ascii=False, sort_keys=True).lower() if not isinstance(v, str) else re.sub(r"\W+", "", v.lower())
        best = items[0]
        others = []
        seen = {nk(best["value"])}
        for it in items[1:]:
            k = nk(it["value"])
            if k not in seen:
                others.append({"value": it["value"], "source": it["source"], "evidence": it["evidence"]})
                seen.add(k)
        fields[field] = {"value": best["value"], "source": best["source"], "confidence":
                         "high" if best["priority"] <= 10 else ("medium" if best["priority"] <= 35 else "low"),
                         "evidence": best["evidence"]}
        if others:
            conflicts.append({"field": field, "chosen": best["value"], "chosen_source": best["source"],
                              "other": others[:4],
                              "note": "priority: explicit metadata > embedded PDF > first-page text > filename"})
    return fields, conflicts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    inp, work = Path(a.input), Path(a.work)
    brief = jload(work / "brief.json", {}) or {}
    files = jload(work / "files.json", []) or []
    sources_payload = jload(work / "sources.json", {}) or {}
    sources = sources_payload.get("sources", [])
    root = Path(brief.get("library_dir") or inp)
    # metadata records
    meta_records, meta_info = collect_metadata_records(root, files, brief)
    # build alias/name lookup to attach metadata rows to files
    lookup = {}
    for f in files:
        for k in (f["name"], f["path"], Path(f["name"]).stem):
            if k:
                lookup[k.lower()] = f["file_id"]
        lookup[key_norm(f["name"])] = f["file_id"]
        lookup[key_norm(Path(f["name"]).stem)] = f["file_id"]
    sidecars = {}
    alias_declared = {}
    unmatched_meta = []
    for r in meta_records:
        ref = r.get("file")
        fid = None
        if ref:
            fid = lookup.get(str(ref).lower()) or lookup.get(key_norm(str(ref)))
            if not fid:
                # try partial name match
                rk = key_norm(str(ref))
                for f in files:
                    if rk and (rk in key_norm(f["name"]) or key_norm(f["name"]) in rk):
                        fid = f["file_id"]
                        break
        if not fid:
            unmatched_meta.append({"record": {k: v for k, v in r.items() if not k.startswith("_")},
                                   "origin": r.get("_origin")})
            continue
        cur = sidecars.setdefault(fid, {})
        for k, v in r.items():
            if k.startswith("_") or k == "file":
                continue
            if k not in cur:
                cur[k] = v
                cur["_origin"] = r.get("_origin", cur.get("_origin", "metadata"))
        if r.get("aliases"):
            for al in norm_aliases(r["aliases"]):
                alias_declared.setdefault(al.lower(), fid)
    records_by_id = {f["file_id"]: f for f in files}
    relations, admin_aliases, admin_notes = parse_admin_notes(files, root, records_by_id, alias_declared)
    # alias map -> file ids
    aliases = dict(alias_declared)
    for k, v in admin_aliases.items():
        aliases[k.lower()] = v
    # admin relation overrides for version/doc_type
    rel_version = {}
    for rel in relations:
        t = rel["type"]
        s, d = rel["source_file"], rel["target_file"]
        if t == "published_version_of":
            rel_version.setdefault(s, ("published", rel))
            rel_version.setdefault(d, ("preprint", rel))
        elif t == "preprint_of":
            rel_version.setdefault(s, ("preprint", rel))
            rel_version.setdefault(d, ("published", rel))
        elif t == "supplement_to":
            rel_version.setdefault(s, ("supplement", rel))
        elif t == "revised_version_of":
            rel_version.setdefault(s, ("revised", rel))
        elif t == "erratum_for":
            rel_version.setdefault(s, ("erratum", rel))
        elif t in {"duplicate_of", "alias_of"}:
            rel_version.setdefault(s, ("unknown", rel))
    records = []
    all_conflicts = []
    for f in files:
        rel = f["path"]
        path = root / rel
        src = find_source(sources, rel)
        embedded = pdf_embedded(path) if f["ext"] == ".pdf" else {}
        tsig = text_signals(src)
        fsig = filename_signals(f["name"])
        side = sidecars.get(f["file_id"], {})
        fields, conflicts = merge_fields(f["file_id"], side, embedded, tsig, fsig)
        # admin relation override for version
        if f["file_id"] in rel_version:
            v, rlink = rel_version[f["file_id"]]
            if v != "unknown":
                if "version" in fields and fields["version"]["value"] != v:
                    conflicts.append({"field": "version", "chosen": v, "chosen_source": f"admin:{rlink['locator']}",
                                      "other": [{"value": fields["version"]["value"], "source": fields["version"]["source"]}],
                                      "note": "admin version note overrides extracted version"})
                fields["version"] = {"value": v, "source": f"admin:{rlink['locator']}",
                                     "confidence": "high", "evidence": rlink["raw"][:240]}
        # unreadable/error status
        text_chars = tsig.get("chars", 0)
        status, status_note = "ok", ""
        if f["ext"] == ".pdf":
            if embedded and embedded.get("pdf_header") is False:
                status, status_note = "corrupt", "missing %PDF header"
            elif embedded.get("encrypted"):
                status, status_note = "encrypted", "PDF /Encrypt present"
            elif not src or not src.get("pages") or text_chars < 40:
                status, status_note = "scanned_no_text", "PDF has no extractable text layer; OCR/render needed"
        elif f["ext"] in {".txt", ".md", ".html", ".htm", ".tex"}:
            if f["bytes"] == 0 or (src is None and f["bytes"] < 5):
                status, status_note = "empty", "zero-byte / no content"
            elif src and not src.get("pages"):
                status, status_note = "unreadable", "text extraction returned no blocks"
            elif f["bytes"] > 0 and snippet_replace_ratio(src) > 0.05:
                status, status_note = "encoding_issue", "replacement characters in decoded text"
        if f["role"] in {"metadata", "admin_notes"}:
            status, status_note = "ok", "metadata/admin file"
            fields, conflicts = {}, []
        # recovered metadata
        recovered = []
        if fields and status in {"empty", "encrypted", "scanned_no_text", "corrupt", "unreadable"}:
            for k, fv in fields.items():
                if fv["source"] not in {"filename:title_hint", "filename:first_author", "filename:year"}:
                    recovered.append(k)
        # identify metadata/admin entries themselves
        if f["role"] in {"metadata", "admin_notes"}:
            doc_type, version = f["role"], "admin"
        else:
            doc_type = (fields.get("doc_type") or {}).get("value") or "other"
            version = (fields.get("version") or {}).get("value") or "unknown"
            # infer version from doc_type if version unknown
            if version == "unknown":
                if doc_type == "preprint":
                    version = "preprint"
                elif doc_type in {"supplement"}:
                    version = "supplement"
                elif doc_type in {"thesis", "conference", "dataset"}:
                    version = doc_type
                elif doc_type in {"journal-article", "review"}:
                    version = "published"
        title = (fields.get("title") or {}).get("value")
        if title and (len(title) < 4 or re.fullmatch(r"[a-z0-9_\- ]+", title.lower()) and "_" in title):
            title = None
        if f["role"] in {"metadata", "admin_notes"}:
            title = None
        rec = {
            "file_id": f["file_id"], "original_path": rel, "name": f["name"], "ext": f["ext"],
            "bytes": f["bytes"], "sha256": f["sha256"], "role": f["role"],
            "status": status, "status_note": status_note, "recovered_fields": recovered,
            "doc_type": doc_type, "version": version,
            "title": title, "authors": (fields.get("authors") or {}).get("value"),
            "year": (fields.get("year") or {}).get("value"),
            "venue": (fields.get("venue") or {}).get("value"),
            "doi": (fields.get("doi") or {}).get("value"),
            "arxiv_id": (fields.get("arxiv_id") or {}).get("value"),
            "keywords": (fields.get("keywords") or {}).get("value") or [],
            "abstract": (fields.get("abstract") or {}).get("value"),
            "volume": (fields.get("volume") or {}).get("value"),
            "issue": (fields.get("issue") or {}).get("value"),
            "pages": (fields.get("pages") or {}).get("value"),
            "url": (fields.get("url") or {}).get("value"),
            "language": (fields.get("language") or {}).get("value"),
            "retracted": bool((fields.get("retracted") or {}).get("value")) if fields.get("retracted") else False,
            "fields": fields, "field_conflicts": conflicts,
            "metadata_origins": {"sidecar": bool(side), "embedded_pdf": bool(embedded and any(
                k in embedded for k in ("Title", "Author", "xmp_title", "xmp_doi"))),
                "text": bool(tsig.get("title") or tsig.get("doi")),
                "filename": True if fsig else False},
            "aliases_declared": norm_aliases(side.get("aliases")) if side.get("aliases") else [],
            "text_chars": text_chars,
        }
        all_conflicts.extend([{**c, "file_id": f["file_id"]} for c in conflicts])
        records.append(rec)
    # attach aliases (declared) to records
    for rec in records:
        rec["aliases"] = rec["aliases_declared"][:]
    for al, fid in aliases.items():
        rec = next((r for r in records if r["file_id"] == fid), None)
        if rec and al not in [a.lower() for a in rec["aliases"]]:
            rec["aliases"].append(al)
    out = {
        "n_records": len(records), "records": records,
        "aliases": aliases, "relations": relations, "admin_notes": admin_notes,
        "unmatched_metadata": unmatched_meta,
        "metadata_files": meta_info,
        "field_conflicts": all_conflicts,
        "note": "Field values carry source priority: explicit metadata/admin > embedded PDF > first-page text > filename. "
                "Missing fields stay null; unreadable files are marked with status and recovered fields listed. "
                "Relations/aliases come from admin notes and metadata aliases only (no invented links).",
    }
    jdump(work / "records.json", out)
    jdump(work / "aliases.json", {"aliases": aliases, "relations": relations})
    jdump(work / "relations.json", {"relations": relations})
    jdump(work / "metadata_log.json", {"metadata_files": meta_info, "unmatched": unmatched_meta,
                                       "field_conflicts": all_conflicts})
    print("RECORDS", len(records), "RELATIONS", len(relations), "ALIASES", len(aliases),
          "CONFLICTS", len(all_conflicts))
    for r in records:
        print(f"  {r['file_id']} {r['role']:13} {str(r['doc_type']):16} {str(r['version']):10} "
              f"status={r['status']:15} title={str(r['title'])[:60]!r} doi={r['doi']} rels={sum(1 for x in relations if x['source_file']==r['file_id'] or x['target_file']==r['file_id'])}")
    print("WROTE", work / "records.json")


def snippet_replace_ratio(src):
    txt = "\n".join(b["text"] for pg in src.get("pages", []) for b in pg["blocks"])
    if not txt:
        return 0.0
    return txt.count("\ufffd") / max(1, len(txt))


if __name__ == "__main__":
    main()
