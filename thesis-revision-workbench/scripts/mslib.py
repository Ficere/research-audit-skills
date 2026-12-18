#!/usr/bin/env python3
"""mslib.py — shared stdlib-only helpers for the thesis / long-document revision workbench.

No third-party dependencies. PDF text extraction uses an external text tool when present
(pdftotext / mutool / python fitz / pypdf); DOCX is read with zipfile + ElementTree.
"""
from __future__ import annotations

import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

TEXT_EXT = {".md", ".markdown", ".txt", ".tex", ".rst", ".html", ".htm", ".json", ".csv"}
DOC_EXT = {".docx", ".pdf"}
ID_LINE_RE = re.compile(
    r"^\s*(?:<!--\s*id\s*:\s*([A-Za-z0-9_.:-]+)\s*-->|<a\s+id=[\"']([^\"']+)[\"']\s*>\s*</a>|\{#([A-Za-z0-9_.:-]+)\})\s*"
)
ID_PREFIX_RE = re.compile(r"^\s*\[([A-Za-z][A-Za-z0-9]*(?:[-_][A-Za-z0-9]+)+)\]\s+")
ID_SUFFIX_RE = re.compile(r"\s*\{#([A-Za-z0-9_.:-]+)\}\s*$")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*$")
FENCE_RE = re.compile(r"^\s*(```|~~~)")
TABLE_LINE_RE = re.compile(r"^\s*\|.*\|\s*$")
LIST_RE = re.compile(r"^\s*(?:[-*+]\s+|\d+[.)]\s+)")
MATH_FENCE_RE = re.compile(r"^\s*\$\$\s*$")
TARGET_ID_RE = re.compile(r"\b[A-Za-z]{1,6}\d{0,4}[-_][A-Za-z0-9]+-\d+\b")


# ----------------------------------------------------------------------------- basics
def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def sha16(value: str) -> str:
    return value[:16]


def norm_ws(text: str) -> str:
    """Collapse whitespace for comparison; keeps case and punctuation."""
    return re.sub(r"\s+", " ", (text or "").replace("\u00a0", " ")).strip()


def norm_quote(text: str) -> str:
    """Normalize unicode compatibility forms + whitespace for exact-quote verification."""
    t = unicodedata.normalize("NFC", text or "")
    t = t.replace("\u00a0", " ").replace("\u00ad", "")
    return norm_ws(t)


def quote_in_text(quote: str, text: str) -> bool:
    return bool(norm_quote(quote)) and norm_quote(quote) in norm_quote(text)


def now_iso() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def read_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def write_json(path, obj) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def write_text(path, text: str) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def word_count(text: str) -> int:
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    latin = len(re.findall(r"[A-Za-z0-9]+(?:['’\-][A-Za-z0-9]+)*", text))
    return cjk + latin


# ----------------------------------------------------------------------------- extraction
def _html_to_text(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", raw)
    raw = re.sub(r"(?i)<h([1-6])[^>]*>", lambda m: "\n" + "#" * int(m.group(1)) + " ", raw)
    raw = re.sub(r"(?i)</h[1-6]>", "\n", raw)
    raw = re.sub(r"(?i)<(br|/p|/div|/li|/tr)[^>]*>", "\n", raw)
    raw = re.sub(r"(?i)</t[dh]>", " | ", raw)
    raw = re.sub(r"<[^>]+>", " ", raw)
    return html.unescape(raw)


def _docx_to_text(path) -> str:
    out = []
    with zipfile.ZipFile(path) as zf:
        names = [n for n in zf.namelist() if n == "word/document.xml"]
        if not names:
            return ""
        root = ET.fromstring(zf.read(names[0]))
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    body = root.find(f"{ns}body")
    if body is None:
        return ""

    def para_text(p):
        bits = []
        for t in p.iter(f"{ns}t"):
            bits.append(t.text or "")
        for br in p.iter(f"{ns}br"):
            bits.append(" ")
        return "".join(bits).strip()

    def para_style(p):
        ps = p.find(f"{ns}pPr/{ns}pStyle")
        return ps.get(f"{ns}val", "") if ps is not None else ""

    def walk(el):
        for child in el:
            tag = child.tag
            if tag == f"{ns}p":
                text = para_text(child)
                if not text:
                    continue
                style = para_style(child).lower()
                m = re.search(r"heading\s*([1-6])", style)
                level = int(m.group(1)) if m else (1 if style in ("title", "subtitle") else 0)
                out.append(("#" * level + " " if level else "") + text)
            elif tag == f"{ns}tbl":
                rows = []
                for tr in child.findall(f"{ns}tr"):
                    cells = []
                    for tc in tr.findall(f"{ns}tc"):
                        cells.append(" ".join(para_text(p) for p in tc.iter(f"{ns}p")).strip())
                    rows.append("| " + " | ".join(cells) + " |")
                if rows:
                    out.append("\n".join(rows))
            elif tag in (f"{ns}tr", f"{ns}tc"):
                walk(child)
    walk(body)
    return "\n\n".join(out)


def _run(cmd, timeout=120):
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=timeout)
        if r.returncode == 0:
            return r.stdout.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError):
        pass
    return ""


def pdf_to_text(path) -> dict:
    """Extract text page by page. Returns {"pages": [text,...], "engine": str, "no_text_layer": bool}."""
    path = str(path)
    pages = []
    engine = ""
    exe = shutil.which("pdftotext")
    if exe:
        raw = _run([exe, "-layout", "-enc", "UTF-8", path, "-"], timeout=180)
        if raw:
            pages = raw.split("\f")
            if pages and not pages[-1].strip():
                pages.pop()
            engine = "pdftotext"
    if not pages:
        try:  # PyMuPDF
            import fitz  # type: ignore

            doc = fitz.open(path)
            pages = [p.get_text("text") for p in doc]
            engine = "pymupdf"
        except Exception:
            pass
    if not pages:
        try:  # pypdf
            from pypdf import PdfReader  # type: ignore

            reader = PdfReader(path)
            pages = [(p.extract_text() or "") for p in reader.pages]
            engine = "pypdf"
        except Exception:
            pass
    if not pages:
        try:  # pdfplumber
            import pdfplumber  # type: ignore

            with pdfplumber.open(path) as pdf:
                pages = [(p.extract_text() or "") for p in pdf.pages]
            engine = "pdfplumber"
        except Exception:
            pass
    text_len = sum(len(norm_ws(p)) for p in pages)
    return {"pages": pages, "engine": engine or "none", "no_text_layer": text_len < 20}


def extract_document(path) -> dict:
    """Return {"format", "text", "pages", "engine", "no_text_layer"} for one file."""
    path = Path(path)
    ext = path.suffix.lower()
    if ext == ".docx":
        text = _docx_to_text(path)
        return {"format": "docx", "text": text, "pages": [], "engine": "zip+xml", "no_text_layer": not text.strip()}
    if ext == ".pdf":
        info = pdf_to_text(path)
        text = "\n\n".join(info["pages"])
        return {"format": "pdf", "text": text, "pages": info["pages"], "engine": info["engine"], "no_text_layer": info["no_text_layer"]}
    raw = ""
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        pass
    if ext in (".html", ".htm"):
        raw = _html_to_text(raw)
    return {"format": ext.lstrip(".") or "txt", "text": raw, "pages": [raw], "engine": "builtin", "no_text_layer": not raw.strip()}


# ----------------------------------------------------------------------------- manuscript model
def _clean_marker_lines(lines):
    """Strip leading/trailing id markers from lines; returns (id, text)."""
    block_id = None
    out = []
    for ln in lines:
        m = ID_LINE_RE.match(ln)
        if m:
            block_id = block_id or next(g for g in m.groups() if g)
            ln = ln[m.end():]
        m2 = ID_SUFFIX_RE.search(ln)
        if m2:
            block_id = block_id or m2.group(1)
            ln = ln[:m2.start()]
        m3 = ID_PREFIX_RE.match(ln)
        if m3:
            block_id = block_id or m3.group(1)
            ln = ln[m3.end():]
        if ln.strip() or out:
            out.append(ln)
    return block_id, "\n".join(out).strip()


def parse_blocks(text: str, source_file: str = "", id_prefix: str = "") -> list[dict]:
    """Parse markdown-ish manuscript into ordered blocks.

    Explicit paragraph ids (<!-- id: X -->, [X-...] prefix, {#X} suffix, <a id="X">)
    are honored and stripped from the block text. Headings/tables/code/formula/list are
    kept as distinct blocks; everything else is a paragraph.
    """
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    blocks = []
    sec_idx = 0
    section = ""
    section_path = []
    order = 0

    def add(kind, body, bid=None, level=0):
        nonlocal order
        order += 1
        body = body or ""
        if not body.strip():
            return
        blocks.append(
            {
                "id": bid or "",
                "kind": kind,
                "level": level,
                "order": order,
                "section": section,
                "section_path": list(section_path),
                "source_file": source_file,
                "text": body,
                "text_sha256": sha256_text(body),
                "char_count": len(body),
                "word_count": word_count(body),
            }
        )

    i = 0
    n = len(lines)
    para = []
    list_lines = []
    table_lines = []

    def flush_para():
        nonlocal para
        if para:
            bid, body = _clean_marker_lines(para)
            add("paragraph", body, bid)
            para = []

    def flush_list():
        nonlocal list_lines
        if list_lines:
            bid, body = _clean_marker_lines(list_lines)
            add("list", body, bid)
            list_lines = []

    def flush_table():
        nonlocal table_lines
        if table_lines:
            bid, body = _clean_marker_lines(table_lines)
            add("table", body, bid)
            table_lines = []

    while i < n:
        ln = lines[i]
        # fenced code
        if FENCE_RE.match(ln):
            flush_para(); flush_list(); flush_table()
            fence = FENCE_RE.match(ln).group(1)
            acc = [ln]
            i += 1
            while i < n:
                acc.append(lines[i])
                if lines[i].strip().startswith(fence):
                    i += 1
                    break
                i += 1
            bid, body = _clean_marker_lines(acc)
            add("code", body, bid)
            continue
        # math block
        if MATH_FENCE_RE.match(ln):
            flush_para(); flush_list(); flush_table()
            acc = [ln]
            i += 1
            while i < n:
                acc.append(lines[i])
                if MATH_FENCE_RE.match(lines[i]):
                    i += 1
                    break
                i += 1
            bid, body = _clean_marker_lines(acc)
            add("formula", body, bid)
            continue
        # table
        if TABLE_LINE_RE.match(ln):
            flush_para(); flush_list()
            table_lines.append(ln)
            i += 1
            continue
        if table_lines:
            flush_table()
        # heading
        hm = HEADING_RE.match(ln)
        if hm and not ln.lstrip().startswith("#!"):
            flush_para(); flush_list()
            level = len(hm.group(1))
            raw = hm.group(2)
            bid, body = _clean_marker_lines([raw])
            if body.strip():
                sec_idx += 1
                section = body
                section_path = section_path[: max(0, level - 1)] + [body]
                add("heading", body, bid, level=level)
            i += 1
            continue
        # blank
        if not ln.strip():
            flush_para(); flush_list()
            i += 1
            continue
        # list line
        if LIST_RE.match(ln):
            flush_para()
            list_lines.append(ln)
            i += 1
            continue
        if list_lines:
            flush_list()
        para.append(ln)
        i += 1
    flush_para(); flush_list(); flush_table()

    # ids: keep explicit, generate stable ids for the rest
    seen = set()
    for b in blocks:
        bid = b["id"]
        if not bid:
            bid = f"{id_prefix}B{b['order']:04d}"
            b["id"] = bid
        base = bid
        k = 2
        while bid in seen:
            bid = f"{base}-{k}"
            k += 1
        b["id"] = bid
        seen.add(bid)
    return blocks


def parse_manuscript_text(text: str, source_file: str = "") -> list[dict]:
    return parse_blocks(text, source_file=source_file)


def block_map(blocks):
    return {b["id"]: b for b in blocks}


def blocks_to_markdown(blocks, annotations_by_block=None, annotation_fmt="blockquote"):
    """Render blocks back to markdown, optionally attaching accepted editorial annotations."""
    annotations_by_block = annotations_by_block or {}
    out = []
    for b in blocks:
        kind = b["kind"]
        if kind == "heading":
            out.append("#" * int(b.get("level") or 1) + " " + b["text"])
        elif kind in ("code", "formula"):
            out.append(b["text"])
        elif kind == "list":
            out.append(b["text"])
        elif kind == "table":
            out.append(b["text"])
        else:
            out.append(b["text"])
        for ann in annotations_by_block.get(b["id"], []):
            if annotation_fmt == "blockquote":
                lines = ["> **[Editorial annotation · " + ann["change_id"] + " · not part of the original source]**"]
                for para in ann["text"].split("\n"):
                    lines.append("> " + para if para else ">")
                lines.append(">")
                lines.append("> Target: `" + b["id"] + "` · Status: accepted · Type: editorial annotation")
                for ev in ann.get("evidence", []):
                    quote = re.sub(r"\s+", " ", ev.get("quote", "")).strip()
                    lines.append(f"> Evidence: `{ev.get('block_id')}` — \"{quote}\"")
                out.append("\n".join(lines))
        out.append("")
    parts = [p.strip("\n") for p in out if p and p.strip("\n")]
    return "\n\n".join(parts) + "\n"


def find_quotes(text: str, patterns: list[str]) -> list[str]:
    return [m.group(0) for p in patterns for m in re.finditer(p, text)]


CITATION_PATTERNS = [
    r"\[[0-9]{1,3}(?:\s*[,\-–]\s*[0-9]{1,3})*\]",
    r"\((?:[A-Z][A-Za-z'’\-]+(?:\s+et\s+al\.)?(?:\s*&\s*[A-Z][A-Za-z'’\-]+)?,\s*[12][0-9]{3}[a-z]?)\)",
    r"@[A-Za-z][A-Za-z0-9_:.\-]+",
]
XREF_PATTERNS = [
    r"\b(?:Figure|Fig\.|Table|Section|Supplementary\s+Table|Eq\.|Equation)\s+[A-Z]?\d+[A-Za-z]?",
    r"(?:图|表|式)\s*\d+[A-Za-z]?",
]
ACRONYM_RE = re.compile(r"\b[A-Z][A-Z0-9]{1,7}\b")
TERM_PAIRS = [
    ("modelling", "modeling"), ("behaviour", "behavior"), ("colour", "color"),
    ("analyse", "analyze"), ("fibre", "fiber"), ("labelled", "labeled"),
    ("centre", "center"), ("organisation", "organization"), ("characterise", "characterize"),
    ("normalise", "normalize"), ("optimise", "optimize"),
]


def citation_tokens(text: str) -> list[str]:
    return find_quotes(text, CITATION_PATTERNS)


def xref_tokens(text: str) -> list[str]:
    return find_quotes(text, XREF_PATTERNS)


def numbers_with_units(text: str) -> list[str]:
    # number + optional unit / percent / temperature
    pat = r"(?<![\w.])[-+]?\d+(?:[.,]\d+)?(?:\s*(?:%|°C|℃|K|MPa|GPa|Pa|mm|cm|m|nm|µm|μm|mL|ml|L|mg|g|kg|min|s|h|days?|weeks?|months?|years?|rpm|Hz|kHz|MHz|eV|V|mV|A|mA|W|J|kJ|mol|mM|µM|μM))?(?![\w])"
    return find_quotes(text, [pat])


def term_variants(blocks) -> list[dict]:
    """Heuristic terminology inconsistency scan: spelling pairs, acronym definitions, hyphen/space variants."""
    findings = []
    full = "\n".join(b["text"] for b in blocks)
    low = full.lower()
    for a, b in TERM_PAIRS:
        if re.search(r"\b" + re.escape(a) + r"\b", low) and re.search(r"\b" + re.escape(b) + r"\b", low):
            usage = []
            for blk in blocks:
                t = blk["text"].lower()
                if re.search(r"\b" + re.escape(a) + r"\b", t) or re.search(r"\b" + re.escape(b) + r"\b", t):
                    usage.append(blk["id"])
            findings.append(
                {"type": "spelling_variant", "severity": "medium", "terms": [a, b],
                 "blocks": usage, "detail": f"Both '{a}' and '{b}' appear; choose one canonical spelling (do not silently 'fix' quoted source text)."}
            )
    # hyphen/space variants for capitalised multiword compounds
    terms = {}
    for blk in blocks:
        for m in re.finditer(r"\b([A-Z][a-z]+(?:[- ][A-Z][a-z]+){1,3})\b", blk["text"]):
            raw = m.group(1)
            key = re.sub(r"[- ]", "", raw).lower()
            terms.setdefault(key, {}).setdefault(raw, set()).add(blk["id"])
    for key, forms in terms.items():
        if len(forms) > 1:
            variants = sorted(forms)
            if any(re.search(r"[- ]", v) for v in variants) and len({re.sub(r"[- ]", " ", v).lower() for v in variants}) == 1:
                findings.append(
                    {"type": "compound_variant", "severity": "low", "terms": variants,
                     "blocks": sorted({b for s in forms.values() for b in s}),
                     "detail": "Same compound appears with different hyphenation/spacing."}
                )
    # acronyms: defined once? (heuristic)
    defs = {}
    for blk in blocks:
        for m in re.finditer(r"\(([A-Z][A-Z0-9]{1,9})\)", blk["text"]):
            defs.setdefault(m.group(1), set()).add(blk["id"])
    for acr, blks in defs.items():
        if len(blks) > 2:
            findings.append(
                {"type": "repeated_definition", "severity": "low", "terms": [acr],
                 "blocks": sorted(blks), "detail": f"Acronym '{acr}' is parenthetically (re)introduced in {len(blks)} blocks; check whether the definition is duplicated."}
            )
    return findings


def near_duplicate_blocks(blocks, threshold=0.7) -> list[dict]:
    def shingles(t):
        w = re.findall(r"[\w\u4e00-\u9fff]+", t.lower())
        return {tuple(w[i:i + 3]) for i in range(max(0, len(w) - 2))} or ({(x,) for x in w} if w else set())

    items = [(b, shingles(b["text"])) for b in blocks if b["kind"] == "paragraph" and len(b["text"]) > 80]
    out = []
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            a, sa = items[i]; b, sb = items[j]
            if not sa or not sb:
                continue
            jac = len(sa & sb) / len(sa | sb)
            if jac >= threshold:
                out.append({"type": "near_duplicate", "severity": "medium", "blocks": [a["id"], b["id"]],
                            "detail": f"Paragraphs share {jac:.0%} of 3-gram shingles; possible duplicate/overlapping argument."})
    return out


def extract_detailed(block, patterns):
    out = []
    for m in re.finditer(patterns, block["text"]):
        out.append({"match": m.group(0), "start": m.start(), "end": m.end()})
    return out
