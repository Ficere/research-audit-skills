#!/usr/bin/env python3
"""Extract the paper/manuscript text from /input into block-anchored JSON.

Supported inputs (auto-detected, no third-party package required):
  PDF   -> pdftotext / PyMuPDF / pdfplumber / pypdf / PyPDF2 / pdfminer,
           then a built-in pure-stdlib fallback (FlateDecode + Tj/TJ + ToUnicode).
  DOCX  -> zipfile + XML (headings, paragraphs, tables).
  TXT/MD/HTML/JSON -> direct read; JSON long-text fields are also scanned.

Outputs (in --work):
  paper.txt          readable full text, each paragraph prefixed with [bNNNN]
  paper.json         {source, parse_status, blocks[], sections[], references[], stats}
Warnings about low-quality extraction / scanned PDFs are printed and stored so
the Skill can stop or degrade honestly instead of inventing a review.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditlib import norm_text, read_json, read_text, write_json, truncate  # noqa: E402

TEXT_EXT = {".txt", ".md", ".markdown", ".rst", ".tex", ".csv", ".tsv", ".json"}
DOC_EXT = {".pdf", ".docx", ".doc", ".html", ".htm", ".xml"}

HEADING_RE = re.compile(
    r"^\s*(?:(?:\d+(?:\.\d+)*|(?:I|II|III|IV|V|VI|VII|VIII|IX|X)\.?)\s*[.)]?\s*)?"
    r"(abstract|summary|introduction|background|related work|literature review|"
    r"materials?(?: and methods?)?|methods?|methodology|experimental (?:section|procedures?|design)|"
    r"participants|subjects|results?|findings|discussion|conclusions?|concluding remarks|"
    r"limitations?|strengths and limitations|references?|bibliography|works cited|"
    r"acknowledge?ments?|funding|financial support|data availability(?: statement)?|"
    r"conflict(?:s)? of interest|competing interests|declarations?|ethics(?: statement| approval)?|"
    r"supplementary (?:material|information|data)|appendix|abbreviations|author contributions?|"
    r"摘要|内容摘要|引言|前言|背景|文献综述|材料与方法|研究方法|方法|实验设计|"
    r"结果|结果与分析|讨论|结论|局限|参考文献|致谢|基金|数据可用性|利益冲突|伦理|附录)"
    r"\s*[:.]?\s*$",
    re.I,
)

HEADING_INLINE_RE = re.compile(
    r"^\s*(?:(?:\d+(?:\.\d+)*)\s*[.)]?\s*)?"
    r"(abstract|introduction|background|methods?|materials and methods|results?|"
    r"discussion|conclusions?|limitations?|references?|acknowledge?ments?|"
    r"data availability|conflict of interest|competing interests|ethics)\s*[:：]\s*",
    re.I,
)

REQUIRED_SECTIONS = {
    "abstract": ["abstract", "summary", "摘要"],
    "introduction": ["introduction", "background", "引言", "前言", "背景"],
    "methods": ["method", "materials and methods", "methodology", "方法", "材料与方法", "研究设计"],
    "results": ["result", "finding", "结果"],
    "discussion": ["discussion", "讨论"],
    "references": ["reference", "bibliography", "works cited", "参考文献"],
}
OPTIONAL_SECTIONS = {
    "limitations": ["limitation", "局限"],
    "data_availability": ["data availability", "数据可用性"],
    "conflict_of_interest": ["conflict", "competing interest", "利益冲突"],
    "funding": ["funding", "financial support", "基金", "资助"],
    "ethics": ["ethics", "ethical", "伦理"],
    "conclusion": ["conclusion", "concluding", "结论"],
}


# --------------------------------------------------------------------------- #
# PDF
# --------------------------------------------------------------------------- #

def _unescape_pdf_string(raw: bytes) -> bytes:
    out = bytearray()
    i = 0
    n = len(raw)
    while i < n:
        c = raw[i]
        if c == 0x5C and i + 1 < n:  # backslash
            nxt = raw[i + 1]
            mapping = {ord("n"): 10, ord("r"): 13, ord("t"): 9, ord("b"): 8,
                       ord("f"): 12, ord("("): 40, ord(")"): 41, ord("\\"): 92}
            if nxt in mapping:
                out.append(mapping[nxt]); i += 2; continue
            if 48 <= nxt <= 55:  # octal
                j = i + 1
                oct_digits = b""
                while j < n and len(oct_digits) < 3 and 48 <= raw[j] <= 55:
                    oct_digits += bytes([raw[j]]); j += 1
                out.append(int(oct_digits, 8) & 0xFF); i = j; continue
            if nxt in (10, 13):  # line continuation
                i += 2
                if nxt == 13 and i < n and raw[i] == 10:
                    i += 1
                continue
            out.append(nxt); i += 2; continue
        if c == 0x0A and i + 1 < n and raw[i + 1] == 0x0D:
            out.append(10); i += 2; continue
        # delimiters that should not appear in extracted text
        if c not in (0x0D,):
            out.append(c)
        i += 1
    return bytes(out)


def _read_literal(data: bytes, start: int):
    """start points at '('. Return (bytes, next_index)."""
    depth = 0
    i = start
    n = len(data)
    buf = bytearray()
    while i < n:
        c = data[i]
        if c == 0x5C:  # backslash: keep escape sequence for later
            buf.append(c)
            if i + 1 < n:
                buf.append(data[i + 1])
            i += 2
            continue
        if c == 0x28:
            depth += 1
            if depth == 1:
                i += 1
                continue
            buf.append(c); i += 1; continue
        if c == 0x29:
            depth -= 1
            if depth == 0:
                return _unescape_pdf_string(bytes(buf)), i + 1
            buf.append(c); i += 1; continue
        buf.append(c); i += 1
    return _unescape_pdf_string(bytes(buf)), n


def _parse_tounicode(cmap_bytes: bytes):
    """Best-effort parse of a ToUnicode CMap -> {code: char}."""
    mapping = {}
    txt = cmap_bytes.decode("latin-1", "replace")
    for m in re.finditer(r"beginbfchar(.*?)endbfchar", txt, re.S):
        for src, dst in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", m.group(1)):
            try:
                code = int(src, 16)
                chars = bytes.fromhex(dst).decode("utf-16-be", "replace")
                mapping[code] = chars
            except Exception:
                pass
    for m in re.finditer(r"beginbfrange(.*?)endbfrange", txt, re.S):
        body = m.group(1)
        for src_a, src_b, dst in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", body):
            try:
                a, b, d = int(src_a, 16), int(src_b, 16), int(dst, 16)
                for k in range(a, min(b, a + 512) + 1):
                    mapping[k] = chr(d + (k - a))
            except Exception:
                pass
        for m2 in re.finditer(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*\[(.*?)\]", body, re.S):
            try:
                a = int(m2.group(1), 16)
                items = re.findall(r"<([0-9A-Fa-f]+)>", m2.group(3))
                for idx, hx in enumerate(items):
                    mapping[a + idx] = bytes.fromhex(hx).decode("utf-16-be", "replace")
            except Exception:
                pass
    return mapping


def _decode_pdf_bytes(raw: bytes, cmap) -> str:
    if not raw:
        return ""
    if cmap and len(raw) % 2 == 0:
        codes = [int.from_bytes(raw[i:i + 2], "big") for i in range(0, len(raw), 2)]
        if codes and all(c in cmap for c in codes):
            return "".join(cmap[c] for c in codes)
    if cmap:
        codes = list(raw)
        if codes and all(c in cmap for c in codes):
            return "".join(cmap[c] for c in codes)
    try:
        return raw.decode("utf-8")
    except Exception:
        return raw.decode("latin-1", "replace")


def _content_streams(data: bytes):
    """Yield decoded content streams (FlateDecode handled)."""
    for m in re.finditer(rb"stream\r?\n", data):
        start = m.end()
        end = data.find(b"endstream", start)
        if end < 0:
            continue
        raw = data[start:end]
        raw = raw.rstrip(b"\r\n")
        head = data[max(0, m.start() - 600):m.start()]
        if b"FlateDecode" in head:
            try:
                raw = zlib.decompress(raw)
            except Exception:
                try:
                    raw = zlib.decompressobj().decompress(raw)
                except Exception:
                    continue
        yield raw


_LINE_OP = re.compile(rb"(?:\bTd\b|\bTD\b|\bT\*\b|\bTm\b|(?<![A-Za-z])'(?![A-Za-z])|\")")


def _pdf_text_fallback(path: Path):
    data = path.read_bytes()
    cmap = {}
    streams = list(_content_streams(data))
    for st in streams:
        if b"begincmap" in st:
            cmap.update(_parse_tounicode(st))
    pages = []
    current = []
    for st in streams:
        if b"begincmap" in st or b"beginbfchar" in st or b"beginbfrange" in st:
            continue
        if b"BT" not in st:
            continue
        body = _LINE_OP.sub(b"\n", st)
        pieces = []
        i = 0
        n = len(body)
        while i < n:
            c = body[i]
            if c == 0x28:  # (
                raw, i = _read_literal(body, i)
                pieces.append(_decode_pdf_bytes(raw, cmap))
            elif c == 0x3C and i + 1 < n and body[i + 1] != 0x3C and body.find(b"<", i + 1, i + 2) == -1:
                j = body.find(b">", i)
                if j < 0:
                    i += 1
                    continue
                hx = re.sub(rb"[^0-9A-Fa-f]", b"", body[i + 1:j])
                if len(hx) % 2:
                    hx += b"0"
                try:
                    raw = bytes.fromhex(hx.decode("ascii"))
                    pieces.append(_decode_pdf_bytes(raw, cmap))
                except Exception:
                    pass
                i = j + 1
            else:
                if c == 0x0A:
                    pieces.append("\n")
                i += 1
        text = "".join(pieces)
        text = re.sub(r"[ \t]+", " ", text)
        text = re.sub(r"\n\s*\n+", "\n", text).strip()
        if text:
            current.append(text)
    if current:
        pages = ["\n".join(current)]
    return pages, "builtin-pdf-fallback"


def extract_pdf_pages(path: Path):
    errors = []
    if shutil.which("pdftotext"):
        try:
            out = subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True, timeout=180)
            if out.returncode == 0 and out.stdout.strip():
                pages = out.stdout.decode("utf-8", "replace").split("\f")
                return [p for p in pages], "pdftotext"
        except Exception as exc:
            errors.append(f"pdftotext: {exc}")
    for mod in ("fitz", "pdfplumber", "pypdf", "PyPDF2", "pdfminer"):
        try:
            if mod == "fitz":
                import fitz  # type: ignore
                doc = fitz.open(str(path))
                pages = [pg.get_text("text") for pg in doc]
                if "".join(pages).strip():
                    return pages, "pymupdf"
            elif mod == "pdfplumber":
                import pdfplumber  # type: ignore
                with pdfplumber.open(str(path)) as pdf:
                    pages = [(pg.extract_text() or "") for pg in pdf.pages]
                if "".join(pages).strip():
                    return pages, "pdfplumber"
            elif mod in ("pypdf", "PyPDF2"):
                modobj = __import__(mod)
                reader = modobj.PdfReader(str(path))
                pages = [(pg.extract_text() or "") for pg in reader.pages]
                if "".join(pages).strip():
                    return pages, mod
            elif mod == "pdfminer":
                from pdfminer.high_level import extract_pages  # type: ignore
                from pdfminer.layout import LTTextContainer  # type: ignore
                pages = []
                for layout in extract_pages(str(path)):
                    pages.append("".join(el.get_text() for el in layout if isinstance(el, LTTextContainer)))
                if "".join(pages).strip():
                    return pages, "pdfminer"
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{mod}: {type(exc).__name__}")
    if shutil.which("mutool"):
        try:
            out = subprocess.run(["mutool", "draw", "-F", "txt", str(path)], capture_output=True, timeout=180)
            if out.returncode == 0 and out.stdout.strip():
                return [out.stdout.decode("utf-8", "replace")], "mutool"
        except Exception as exc:
            errors.append(f"mutool: {exc}")
    try:
        pages, name = _pdf_text_fallback(path)
        return pages, name
    except Exception as exc:  # noqa: BLE001
        errors.append(f"builtin: {exc}")
    return [], "failed(" + "; ".join(errors) + ")"


# --------------------------------------------------------------------------- #
# DOCX / HTML / plain text
# --------------------------------------------------------------------------- #

def extract_docx_paragraphs(path: Path):
    """Return list of (text, style_name) in document order; stdlib only."""
    import zipfile
    import xml.etree.ElementTree as ET

    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    items = []
    with zipfile.ZipFile(str(path)) as zf:
        names = zf.namelist()
        xml_name = "word/document.xml" if "word/document.xml" in names else next(
            (n for n in names if n.endswith("document.xml")), None)
        if not xml_name:
            raise RuntimeError("docx: word/document.xml not found")
        root = ET.fromstring(zf.read(xml_name))
    body = root.find("w:body", ns)
    if body is None:
        return items

    def para_text(p):
        parts = []
        for node in p.iter():
            tag = node.tag.split("}")[-1]
            if tag == "t" and node.text:
                parts.append(node.text)
            elif tag == "tab":
                parts.append("\t")
            elif tag == "br":
                parts.append("\n")
        return "".join(parts).strip()

    def walk(el):
        for child in list(el):
            tag = child.tag.split("}")[-1]
            if tag == "p":
                pPr = child.find("w:pPr", ns)
                style = ""
                if pPr is not None:
                    st = pPr.find("w:pStyle", ns)
                    if st is not None:
                        style = st.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}val", "")
                txt = para_text(child)
                if txt:
                    items.append((txt, style))
            elif tag == "tbl":
                rows = []
                for tr in child.findall("w:tr", ns):
                    cells = []
                    for tc in tr.findall("w:tc", ns):
                        ct = " ".join(para_text(p) for p in tc.findall(".//w:p", ns) if para_text(p))
                        cells.append(ct.strip())
                    rows.append(" | ".join(cells))
                if rows:
                    items.append(("\n".join(rows), "Table"))
            elif tag in ("sdt", "sdtContent", "ins", "smartTag"):
                walk(child)
    walk(body)
    return items


def extract_html_text(path: Path):
    from html.parser import HTMLParser

    class P(HTMLParser):
        def __init__(self):
            super().__init__()
            self.out = []
            self.skip = 0

        def handle_starttag(self, tag, attrs):
            if tag in ("script", "style"):
                self.skip += 1
            if tag in ("p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "section"):
                self.out.append("\n\n")

        def handle_endtag(self, tag):
            if tag in ("script", "style") and self.skip:
                self.skip -= 1
            if tag in ("p", "div", "li", "tr", "h1", "h2", "h3", "h4"):
                self.out.append("\n\n")

        def handle_data(self, data):
            if not self.skip:
                self.out.append(data)

    p = P()
    p.feed(read_text(path))
    txt = html.unescape("".join(p.out))
    txt = re.sub(r"[ \t]+\n", "\n", txt)
    txt = re.sub(r"\n{3,}", "\n\n", txt)
    return txt.strip()


def collect_inline_text(case_obj, exclude_keys=("output_contract", "task", "instructions")):
    """Find long text fields in case.json that look like the manuscript."""
    found = []

    def walk(obj, path):
        if isinstance(obj, dict):
            for k, v in obj.items():
                if str(k).lower() in exclude_keys:
                    continue
                walk(v, path + [str(k)])
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                walk(v, path + [str(i)])
        elif isinstance(obj, str):
            s = obj.strip()
            if len(s) < 600:
                return
            if not re.search(r"[.!?。！？]", s):
                return
            score = 0
            low = " ".join(path).lower()
            for kw in ("paper", "manuscript", "full_text", "fulltext", "article",
                       "document", "text", "content", "abstract", "body"):
                if kw in low:
                    score += 2
            for kw in ("task", "instruction", "contract", "rubric", "prompt", "answer", "note"):
                if kw in low:
                    score -= 3
            wordlike = len(re.findall(r"[A-Za-z\u4e00-\u9fff]{2,}", s))
            if wordlike < 120:
                return
            score += min(3, wordlike // 400)
            found.append((score, ".".join(path), s))

    walk(case_obj, [])
    found.sort(key=lambda t: (-t[0], -len(t[2])))
    return found


# --------------------------------------------------------------------------- #
# block building
# --------------------------------------------------------------------------- #

def detect_heading(line: str):
    s = line.strip()
    if not s or len(s) > 80:
        return None
    m = HEADING_RE.match(s)
    if m:
        # keep the matched heading word itself (do NOT strip leading letters)
        for g in m.groups():
            if g:
                return g
        return s.strip(" .:：")
    return None


def build_blocks_from_lines(lines, page_of_line=None):
    """Group lines into paragraph blocks with section tracking.

    lines: list[str]; page_of_line: optional list[int].
    Returns (blocks, section_events, headings_found).
    """
    blocks = []
    cur = []
    cur_page = 1
    section = "Front matter"
    section_events = []
    headings = 0

    def flush():
        nonlocal cur
        if cur:
            text = " ".join(x.strip() for x in cur).strip()
            text = re.sub(r"\s+", " ", text)
            if text:
                blocks.append({"section": section, "page": cur_page, "text": text})
            cur = []

    for idx, raw in enumerate(lines):
        line = raw.rstrip()
        page = page_of_line[idx] if page_of_line else 1
        if not line.strip():
            flush()
            continue
        # inline heading like "Abstract: ..." -> heading + rest as new paragraph
        mi = HEADING_INLINE_RE.match(line)
        if mi:
            flush()
            heading = mi.group(1)
            section = _canon_section(heading)
            section_events.append({"section": section, "page": page, "raw": heading})
            headings += 1
            rest = line[mi.end():].strip()
            cur_page = page
            if rest:
                cur = [rest]
            continue
        h = detect_heading(line)
        if h:
            flush()
            section = _canon_section(h)
            section_events.append({"section": section, "page": page, "raw": line.strip()})
            headings += 1
            blocks.append({"section": section, "page": page, "text": line.strip(), "heading": True})
            cur_page = page
            continue
        if not cur:
            cur_page = page
        cur.append(line)
    flush()
    return blocks, section_events, headings


def _canon_section(name: str) -> str:
    s = name.strip().lower()
    s = re.sub(r"^\d+(?:\.\d+)*[.)]?\s*", "", s)
    for canon, keys in list(REQUIRED_SECTIONS.items()) + list(OPTIONAL_SECTIONS.items()):
        for k in keys:
            if k in s:
                return canon.capitalize() if canon not in ("data_availability", "conflict_of_interest") else canon
    return name.strip()


# --------------------------------------------------------------------------- #
# references
# --------------------------------------------------------------------------- #

def parse_references(blocks):
    refs = []
    ref_blocks = [b for b in blocks if b.get("section", "").lower().startswith("reference") or
                  b.get("section", "").lower() in ("bibliography", "works cited", "参考文献")]
    text = "\n".join(b["text"] for b in ref_blocks)
    if not text.strip():
        return refs
    # split numbered entries
    chunks = re.split(r"(?=(?:\[\d+\]|^\d+[.)])\s*)", text, flags=re.M)
    if len(chunks) <= 1:
        # author-year style: split before capitalized surname followed by comma
        chunks = re.split(r"(?=(?:^|\s)[A-Z][A-Za-z\-']+,\s*(?:[A-Z]\.\s*)+)", text)
    for ch in chunks:
        ch = re.sub(r"\s+", " ", ch).strip()
        if len(ch) < 25:
            continue
        num = None
        m = re.match(r"^\[(\d+)\]|^(\d+)[.)]\s", ch)
        if m:
            num = int(m.group(1) or m.group(2))
        year = None
        ym = re.search(r"\((19|20)\d{2}[a-z]?\)|\b(19|20)\d{2}[a-z]?\b", ch)
        if ym:
            year = re.search(r"(19|20)\d{2}", ym.group(0)).group(0)
        first_author = None
        am = re.match(r"^\[?\d*[\].]?\s*([A-Z][A-Za-z\-']+)", ch)
        if am:
            first_author = am.group(1)
        # DOI / URL presence
        doi = bool(re.search(r"\b(10\.\d{4,9}/[^\s]+|doi:|https?://)", ch, re.I))
        refs.append({"ref_id": num, "first_author": first_author, "year": year,
                     "has_doi_or_url": doi, "raw": ch[:600]})
    return refs


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #

def make_paper(source: dict, blocks: list, section_events, refs, parse_status, warnings, raw_text=None):
    for i, b in enumerate(blocks, 1):
        b["id"] = f"b{i:04d}"
    sections = [{"name": ev["section"], "page": ev["page"], "raw": ev["raw"]} for ev in section_events]
    text = "\n\n".join(f"[{b['id']}] {b['text']}" for b in blocks)
    pages = source.get("pages", 0)
    words = len(re.findall(r"[A-Za-z\u4e00-\u9fff][A-Za-z\u4e00-\u9fff'\-]*", " ".join(b["text"] for b in blocks)))
    paper = {
        "source": source,
        "parse_status": parse_status,
        "warnings": warnings,
        "blocks": blocks,
        "sections": sections,
        "references": refs,
        "stats": {"blocks": len(blocks), "words": words, "chars": len(text), "pages": pages},
    }
    return paper, text


def extract_from_file(path: Path, work: Path):
    ext = path.suffix.lower()
    warnings = []
    pages = []
    extractor = ""
    blocks = []
    section_events = []
    headings = 0
    if ext == ".pdf":
        pages, extractor = extract_pdf_pages(path)
        if not pages:
            return None, "failed", [f"PDF extraction failed ({extractor})"], None
        lines = []
        page_of_line = []
        for pi, pg in enumerate(pages, 1):
            for ln in pg.splitlines():
                lines.append(ln)
                page_of_line.append(pi)
        blocks, section_events, headings = build_blocks_from_lines(lines, page_of_line)
        page_count = len([p for p in pages if p.strip()])
    elif ext == ".docx":
        try:
            items = extract_docx_paragraphs(path)
        except Exception as exc:  # noqa: BLE001
            return None, "failed", [f"DOCX extraction failed: {exc}"], None
        lines = []
        page_of_line = []
        page_no = 1
        for txt, style in items:
            if style.lower().startswith("heading") or style.lower() == "title":
                txt = re.sub(r"\s+", " ", txt)
            for ln in txt.split("\n"):
                lines.append(ln)
                page_of_line.append(page_no)
            lines.append("")
            page_of_line.append(page_no)
        blocks, section_events, headings = build_blocks_from_lines(lines, page_of_line)
        extractor = "stdlib-docx"
        page_count = 1
    elif ext in (".html", ".htm"):
        txt = extract_html_text(path)
        lines = txt.splitlines()
        blocks, section_events, headings = build_blocks_from_lines(lines)
        extractor = "stdlib-html"
        page_count = 1
    else:
        txt = read_text(path)
        lines = txt.splitlines()
        blocks, section_events, headings = build_blocks_from_lines(lines)
        extractor = "plain-text"
        page_count = 1
    source = {"path": str(path), "kind": ext.lstrip("."), "extractor": extractor,
              "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
              "pages": page_count, "bytes": path.stat().st_size}
    if not blocks:
        return source, "empty", warnings + ["no text blocks extracted"], None
    refs = parse_references(blocks)
    full_text = " ".join(b["text"] for b in blocks)
    words = len(re.findall(r"[A-Za-z\u4e00-\u9fff]{2,}", full_text))
    alpha = sum(ch.isalpha() for ch in full_text)
    quality = "ok"
    if ext == ".pdf" and page_count and words / max(page_count, 1) < 15:
        quality = "empty_or_scanned"
        warnings.append(f"only {words} words over {page_count} pages: likely a scanned/image PDF")
    if words < 60:
        quality = "empty"
        warnings.append("extracted fewer than 60 words")
    if alpha and len(full_text) and alpha / len(full_text) < 0.35:
        quality = "low_quality"
        warnings.append("high ratio of non-letter characters: text layer may be encoded or garbled")
    if headings == 0:
        warnings.append("no section headings detected; sections are a single 'Front matter' block")
    return source, quality, warnings, (blocks, section_events, refs)



def flatten_json(obj, prefix=""):
    """Yield (path, value) for scalar leaves; record list-of-dict tables."""
    leaves = []
    tables = []

    def walk(o, path):
        if isinstance(o, dict):
            for k, v in o.items():
                walk(v, f"{path}.{k}" if path else k)
        elif isinstance(o, list):
            if o and all(isinstance(x, dict) for x in o):
                cols = sorted({k for x in o for k in x})
                tables.append({"path": path, "rows": len(o), "columns": cols})
            for i, v in enumerate(o):
                walk(v, f"{path}[{i}]")
        else:
            leaves.append({"path": path, "value": o})

    walk(obj, prefix)
    return leaves, tables


def main():
    ap = argparse.ArgumentParser(description="Extract all input materials into anchored blocks + JSON fact tables")
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    inp = Path(args.input)

    files = []
    if inp.is_file():
        files = [inp]
    elif inp.is_dir():
        files = [p for p in sorted(inp.rglob("*")) if p.is_file()]
    skip_names = {"task.md", "case.json", "readme.md", "config.json"}

    json_leaves, json_tables, docs = [], [], []
    case_obj = None
    errors = []
    for f in files:
        rel = str(f.relative_to(inp)) if inp.is_dir() else f.name
        ext = f.suffix.lower()
        if f.name.lower() == "case.json" and case_obj is None:
            try:
                case_obj = read_json(f, {}) or {}
            except Exception as exc:  # noqa: BLE001
                errors.append(f"case.json: {exc}")
            continue
        if f.name.lower() in skip_names:
            continue
        if ext == ".json":
            obj = read_json(f, None)
            if obj is None:
                errors.append(f"{rel}: invalid JSON")
                continue
            leaves, tables = flatten_json(obj)
            for lf in leaves:
                lf["file"] = rel
            for t in tables:
                t["file"] = rel
            json_leaves.extend(leaves)
            json_tables.extend(tables)
            continue
        if ext in (".csv", ".tsv"):
            txt = read_text(f)
            rows = [r for r in txt.splitlines() if r.strip()]
            if ext == ".tsv":
                header = rows[0].split("\t") if rows else []
                nrows = len(rows) - 1
                cols = [h.strip() for h in header]
            else:
                import csv as _csv
                rr = list(_csv.reader(rows))
                cols = rr[0] if rr else []
                nrows = len(rr) - 1
            tables = [{"path": rel, "rows": nrows, "columns": cols, "file": rel}]
            json_tables.extend(tables)
            docs.append({"file": rel, "kind": ext, "blocks": [
                {"id": f"t{len(json_tables)}", "section": "table", "page": 1,
                 "text": " | ".join(cols) + " ; " + " ; ".join(rows[1:6])[:1500]}]})
            continue
        if ext in DOC_EXT or ext in TEXT_EXT:
            source, status, warnings, data = extract_from_file(f, work)
            if data is None:
                errors.append(f"{rel}: {status} ({'; '.join(warnings)})")
                continue
            blocks, section_events, refs = data
            docs.append({"file": rel, "kind": ext.lstrip("."), "extractor": source.get("extractor"),
                         "status": status, "warnings": warnings, "pages": source.get("pages"),
                         "sha256": source.get("sha256"),
                         "blocks": [{"section": b["section"], "page": b["page"], "text": b["text"]}
                                    for b in blocks]})
            continue
    if case_obj is not None:
        leaves, tables = flatten_json(case_obj)
        for lf in leaves:
            lf["file"] = "case.json"
        for t in tables:
            t.setdefault("file", "case.json")
        json_leaves.extend(leaves)
        json_tables.extend(tables)
    else:
        # case.json may be absent: look for any json already indexed; still continue
        errors.append("case.json not found")

    # Assign global block ids [bNNNN] across all documents
    gid = 0
    for d in docs:
        for b in d["blocks"]:
            gid += 1
            b["id"] = f"b{gid:04d}"
            b["file"] = d["file"]
    doc_text = []
    for d in docs:
        doc_text.append(f"### FILE: {d['file']}")
        for b in d["blocks"]:
            doc_text.append(f"[{b['id']}] {b['text']}")
        doc_text.append("")

    # case.json tables -> readable listings
    table_lines = []
    if case_obj is not None:
        def list_tables(o, path=""):
            if isinstance(o, dict):
                for k, v in o.items():
                    list_tables(v, f"{path}.{k}" if path else k)
            elif isinstance(o, list) and o and all(isinstance(x, dict) for x in o):
                cols = sorted({k for x in o for k in x})
                table_lines.append(f"## {path} ({len(o)} rows): columns={cols}")
                for i, row in enumerate(o):
                    table_lines.append(f"- [{i}] " + json.dumps(row, ensure_ascii=False)[:1200])
            elif isinstance(o, list):
                for i, v in enumerate(o):
                    list_tables(v, f"{path}[{i}]")
        list_tables(case_obj)

    paper = {
        "case_id": (case_obj or {}).get("case_id") or (case_obj or {}).get("id") or "unknown-case",
        "documents": [{"file": d["file"], "kind": d["kind"], "blocks": len(d["blocks"]),
                       "status": d.get("status"), "warnings": d.get("warnings"),
                       "pages": d.get("pages"), "sha256": d.get("sha256")} for d in docs],
        "blocks": [b for d in docs for b in d["blocks"]],
        "tables": json_tables,
        "json_leaves": json_leaves,
        "case_json_top_keys": sorted(case_obj.keys()) if isinstance(case_obj, dict) else [],
        "errors": errors,
    }
    write_json(work / "materials.json", paper)
    write_json(work / "facts.json", {"leaves": json_leaves, "tables": json_tables})
    (work / "materials.txt").write_text("\n".join(doc_text), encoding="utf-8")
    if case_obj is not None:
        write_json(work / "case.pretty.json", case_obj)
        (work / "case_tables.txt").write_text("\n".join(table_lines), encoding="utf-8")

    print(f"CASE_ID: {paper['case_id']}")
    print(f"FILES: {[str(f.relative_to(inp)) if inp.is_dir() else f.name for f in files]}")
    print(f"CASE_KEYS: {paper['case_json_top_keys']}")
    print(f"DOCUMENTS: {[(d['file'], len(d['blocks']), d.get('status')) for d in docs]}")
    print(f"JSON_TABLES ({len(json_tables)}):")
    for t in json_tables[:40]:
        print(f"  - {t.get('file')}#{t['path']}: rows={t['rows']} columns={t['columns'][:12]}")
    print(f"JSON_LEAVES: {len(json_leaves)}")
    if errors:
        print("ERRORS:", errors)
    print(f"WROTE: {work / 'materials.txt'}, {work / 'case.pretty.json'}, {work / 'case_tables.txt'}, {work / 'materials.json'}, {work / 'facts.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
