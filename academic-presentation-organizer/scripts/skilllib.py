#!/usr/bin/env python3
"""Shared helpers for the evidence-based presentation skill (stdlib only).

Used for text normalisation, block-anchored extraction from PDF/DOCX/PPTX/text,
quote verification and JSON IO. Office building uses python-pptx / Pillow when
available (see probe_env.py); extraction never requires third-party packages.
"""
from __future__ import annotations

import hashlib
import html
import json
import re
import shutil
import subprocess
import unicodedata
import zipfile
import zlib
from datetime import datetime, timezone
from pathlib import Path

# --------------------------------------------------------------------------- #
# text normalisation
# --------------------------------------------------------------------------- #
_DASHES = "\u2010\u2011\u2012\u2013\u2014\u2015\u2212"
_QUOTES = {
    "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'",
    "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u2032": "'", "\u2033": '"',
    "\u00a0": " ", "\u2009": " ", "\u202f": " ", "\ufeff": "",
}


def norm_text(s) -> str:
    """Normalise text for matching (quotes are verified against this form)."""
    if s is None:
        return ""
    s = unicodedata.normalize("NFKC", str(s))
    for k, v in _QUOTES.items():
        s = s.replace(k, v)
    for d in _DASHES:
        s = s.replace(d, "-")
    s = s.replace("\u00ad", "")
    s = re.sub(r"-\s*\n\s*", "", s)
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def norm_key(s) -> str:
    s = norm_text(s).lower()
    s = re.sub(r"[^0-9a-z\u4e00-\u9fff%.\-+ ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def truncate(s, n=220):
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def split_sentences(text):
    """Split into sentences; protects common abbreviations and decimals."""
    text = norm_text(text)
    if not text:
        return []
    saved = {}

    def _save(m):
        key = f"\u0001{len(saved)}\u0001"
        saved[key] = m.group(0)
        return key

    tmp = re.sub(r"\b(?:[A-Za-z]\.){2,}", _save, text)
    tmp = re.sub(r"\b(?:e\.g|i\.e|et al|Fig|Eq|vs|No|Dr|Prof|approx|ca|cf|etc)\.", _save, tmp, flags=re.I)
    tmp = re.sub(r"\b\d+\.\d+", _save, tmp)
    tmp = re.sub(r"(?<=[。！？；])", "\u0002", tmp)
    parts = []
    buf = ""
    for ch in tmp:
        buf += ch
        if ch == "\u0002":
            parts.append(buf)
            buf = ""
    if buf:
        parts.append(buf)
    out = []
    for part in parts:
        out.extend(re.split(r"(?<=[.!?])\s+(?=[\"'(\[A-Z0-9\u4e00-\u9fff])", part))
    res = []
    for s in out:
        for k, v in saved.items():
            s = s.replace(k, v)
        s = re.sub(r"\s+", " ", s).strip()
        if s:
            res.append(s)
    return res


def word_count(s) -> int:
    """CJK chars count 1 each, latin words count 1 each."""
    s = str(s or "")
    cjk = len(re.findall(r"[\u4e00-\u9fff]", s))
    latin = len(re.findall(r"[A-Za-z0-9][A-Za-z0-9'’\-]*", s))
    return cjk + latin


# --------------------------------------------------------------------------- #
# io helpers
# --------------------------------------------------------------------------- #
def read_json(path, default=None):
    p = Path(path)
    if not p.exists():
        return default
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default


def write_json(path, obj):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return p


def read_text(path, errors="replace"):
    p = Path(path)
    raw = p.read_bytes()
    for enc in ("utf-8", "utf-8-sig", "utf-16", "latin-1"):
        try:
            return raw.decode(enc)
        except Exception:
            continue
    return raw.decode("utf-8", errors)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# --------------------------------------------------------------------------- #
# PDF extraction (external tools / python libs / stdlib fallback)
# --------------------------------------------------------------------------- #
def _unescape_pdf_string(raw: bytes) -> bytes:
    out = bytearray()
    i = 0
    n = len(raw)
    while i < n:
        c = raw[i]
        if c == 0x5C and i + 1 < n:
            nxt = raw[i + 1]
            mapping = {ord("n"): 10, ord("r"): 13, ord("t"): 9, ord("b"): 8,
                       ord("f"): 12, ord("("): 40, ord(")"): 41, ord("\\"): 92}
            if nxt in mapping:
                out.append(mapping[nxt]); i += 2; continue
            if 48 <= nxt <= 55:
                j = i + 1
                oct_digits = b""
                while j < n and len(oct_digits) < 3 and 48 <= raw[j] <= 55:
                    oct_digits += bytes([raw[j]]); j += 1
                out.append(int(oct_digits, 8) & 0xFF); i = j; continue
            if nxt in (10, 13):
                i += 2
                if nxt == 13 and i < n and raw[i] == 10:
                    i += 1
                continue
            out.append(nxt); i += 2; continue
        if c == 0x0A and i + 1 < n and raw[i + 1] == 0x0D:
            out.append(10); i += 2; continue
        if c not in (0x0D,):
            out.append(c)
        i += 1
    return bytes(out)


def _read_literal(data: bytes, start: int):
    depth = 0
    i = start
    n = len(data)
    buf = bytearray()
    while i < n:
        c = data[i]
        if c == 0x5C:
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
    mapping = {}
    txt = cmap_bytes.decode("latin-1", "replace")
    for m in re.finditer(r"beginbfchar(.*?)endbfchar", txt, re.S):
        for src, dst in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", m.group(1)):
            try:
                mapping[int(src, 16)] = bytes.fromhex(dst).decode("utf-16-be", "replace")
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
                for idx, hx in enumerate(re.findall(r"<([0-9A-Fa-f]+)>", m2.group(3))):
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
    for m in re.finditer(rb"stream\r?\n", data):
        start = m.end()
        end = data.find(b"endstream", start)
        if end < 0:
            continue
        raw = data[start:end].rstrip(b"\r\n")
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
            if c == 0x28:
                raw, i = _read_literal(body, i)
                pieces.append(_decode_pdf_bytes(raw, cmap))
            elif c == 0x3C and i + 1 < n and body[i + 1] != 0x3C:
                j = body.find(b">", i)
                if j < 0:
                    i += 1
                    continue
                hx = re.sub(rb"[^0-9A-Fa-f]", b"", body[i + 1:j])
                if len(hx) % 2:
                    hx += b"0"
                try:
                    pieces.append(_decode_pdf_bytes(bytes.fromhex(hx.decode("ascii")), cmap))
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
        return ["\n".join(current)], "builtin-pdf-fallback"
    return [], "builtin-pdf-empty"


def extract_pdf_pages(path):
    """Return (pages, route, errors)."""
    errors = []
    path = Path(path)
    if shutil.which("pdftotext"):
        try:
            out = subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True, timeout=180)
            if out.returncode == 0 and out.stdout.strip():
                pages = out.stdout.decode("utf-8", "replace").split("\f")
                return [p for p in pages], "pdftotext", errors
        except Exception as exc:
            errors.append(f"pdftotext: {exc}")
    for mod in ("fitz", "pdfplumber", "pypdf", "PyPDF2", "pdfminer"):
        try:
            if mod == "fitz":
                import fitz  # type: ignore
                doc = fitz.open(str(path))
                pages = [pg.get_text("text") for pg in doc]
                if "".join(pages).strip():
                    return pages, "pymupdf", errors
            elif mod == "pdfplumber":
                import pdfplumber  # type: ignore
                with pdfplumber.open(str(path)) as pdf:
                    pages = [(pg.extract_text() or "") for pg in pdf.pages]
                if "".join(pages).strip():
                    return pages, "pdfplumber", errors
            elif mod in ("pypdf", "PyPDF2"):
                modobj = __import__(mod)
                reader = modobj.PdfReader(str(path))
                pages = [(pg.extract_text() or "") for pg in reader.pages]
                if "".join(pages).strip():
                    return pages, mod, errors
            elif mod == "pdfminer":
                from pdfminer.high_level import extract_pages  # type: ignore
                from pdfminer.layout import LTTextContainer  # type: ignore
                pages = []
                for layout in extract_pages(str(path)):
                    pages.append("".join(el.get_text() for el in layout if isinstance(el, LTTextContainer)))
                if "".join(pages).strip():
                    return pages, "pdfminer", errors
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{mod}: {type(exc).__name__}")
    if shutil.which("mutool"):
        try:
            out = subprocess.run(["mutool", "draw", "-F", "txt", str(path)], capture_output=True, timeout=180)
            if out.returncode == 0 and out.stdout.strip():
                return [out.stdout.decode("utf-8", "replace")], "mutool", errors
        except Exception as exc:
            errors.append(f"mutool: {exc}")
    try:
        pages, name = _pdf_text_fallback(path)
        if pages:
            return pages, name, errors
    except Exception as exc:  # noqa: BLE001
        errors.append(f"builtin: {exc}")
    return [], "failed(" + "; ".join(errors) + ")", errors


# --------------------------------------------------------------------------- #
# DOCX / HTML / text extraction
# --------------------------------------------------------------------------- #
def extract_docx_paragraphs(path):
    """Return list of (text, style_name, is_table) in document order; stdlib only."""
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
                    items.append((txt, style, False))
            elif tag == "tbl":
                rows = []
                for tr in child.findall("w:tr", ns):
                    cells = []
                    for tc in tr.findall("w:tc", ns):
                        ct = " ".join(para_text(p) for p in tc.findall(".//w:p", ns) if para_text(p))
                        cells.append(ct.strip())
                    rows.append(" | ".join(cells))
                if rows:
                    items.append(("\n".join(rows), "Table", True))
            elif tag in ("sdt", "sdtContent", "ins", "smartTag"):
                walk(child)

    walk(body)
    return items


def extract_html_text(path):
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


def extract_pptx_text(path):
    """Return list of (slide_no, text) for all text frames (stdlib zip+xml)."""
    import xml.etree.ElementTree as ET
    out = []
    with zipfile.ZipFile(str(path)) as zf:
        names = sorted([n for n in zf.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)],
                       key=lambda n: int(re.findall(r"(\d+)", n)[-1]))
        for n in names:
            no = int(re.findall(r"(\d+)", n)[-1])
            try:
                root = ET.fromstring(zf.read(n))
            except Exception:
                continue
            texts = []
            for node in root.iter():
                tag = node.tag.split("}")[-1]
                if tag == "t" and node.text:
                    texts.append(node.text)
            if texts:
                out.append((no, "\n".join(texts)))
        # speaker notes
        notes = sorted([n for n in zf.namelist() if re.match(r"ppt/notesSlides/notesSlide\d+\.xml$", n)],
                       key=lambda n: int(re.findall(r"(\d+)", n)[-1]))
        for n in notes:
            no = int(re.findall(r"(\d+)", n)[-1])
            try:
                root = ET.fromstring(zf.read(n))
            except Exception:
                continue
            texts = [node.text for node in root.iter() if node.tag.split("}")[-1] == "t" and node.text]
            if texts:
                out.append((f"notes{no}", "\n".join(texts)))
    return out


# --------------------------------------------------------------------------- #
# block anchoring
# --------------------------------------------------------------------------- #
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


def section_name(line: str):
    m = HEADING_RE.match(line or "")
    if not m:
        return None
    return m.group(1).strip().lower()


def split_paragraphs(text: str):
    """Split a page/plain text into paragraph-looking chunks."""
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    raw = [p.strip() for p in re.split(r"\n\s*\n+", text) if p.strip()]
    chunks = []
    for para in raw:
        if len(para) <= 1200 or "\n" not in para:
            chunks.append(para)
            continue
        # long multi-line chunk: group lines, start a new chunk at headings
        buf = []
        for line in para.split("\n"):
            line = line.strip()
            if not line:
                continue
            if buf and section_name(line):
                chunks.append("\n".join(buf)); buf = []
            buf.append(line)
            if sum(len(x) for x in buf) > 900:
                chunks.append("\n".join(buf)); buf = []
        if buf:
            chunks.append("\n".join(buf))
    return chunks


def make_blocks(pages, source_id, start_page=1, page_label=None):
    """Turn extracted pages into paragraph blocks: [{id, source_id, page, section, text}]."""
    blocks = []
    section = ""
    counter = 0
    for idx, page_text in enumerate(pages or []):
        page_no = start_page + idx
        for chunk in split_paragraphs(page_text):
            lines = [ln.strip() for ln in chunk.split("\n") if ln.strip()]
            if not lines:
                continue
            # heading detection on the whole chunk or first line
            h = section_name(" ".join(lines[:2])) if len(lines) <= 2 else None
            for ln in lines[:2]:
                hh = section_name(ln)
                if hh:
                    h = hh
                    break
            if h and len(chunk) < 120:
                section = h
                # keep headings as blocks too (short)
            counter += 1
            blocks.append({
                "id": f"b{counter:04d}",
                "source_id": source_id,
                "page": page_no,
                "section": section,
                "text": chunk,
            })
    return blocks


def blocks_text(blocks):
    return "\n".join(b["text"] for b in blocks)


def find_quote(blocks, quote, start_block=None, window_blocks=30):
    """Verify a verbatim quote against the block-anchored text.

    Returns dict {ok, block_id, page, section, matched_text} or {ok: False, reason}.
    Tries (1) normalised substring in concatenated blocks, (2) per-block match,
    optionally constrained to start at/after `start_block` within a window.
    """
    q = norm_text(quote)
    if not q:
        return {"ok": False, "reason": "empty quote"}
    idx_by_id = {b["id"]: i for i, b in enumerate(blocks)}
    if start_block and start_block not in idx_by_id:
        return {"ok": False, "reason": f"locator block {start_block} not found"}
    candidates = []
    if start_block:
        i0 = idx_by_id[start_block]
        candidates.append(blocks[i0: i0 + window_blocks])
    else:
        candidates.append(blocks)
    for group in candidates:
        # concatenate with a separator that normalisation turns into a space
        offsets = []
        buf = []
        pos = 0
        for b in group:
            t = norm_text(b["text"])
            buf.append(t)
            offsets.append((pos, pos + len(t), b))
            pos += len(t) + 1
        joined = " ".join(buf)
        j = joined.find(q)
        if j >= 0:
            end = j + len(q)
            first = None
            last = None
            for a, b_, blk in offsets:
                if b_ > j and first is None:
                    first = blk
                if a < end:
                    last = blk
            first = first or group[0]
            return {
                "ok": True,
                "block_id": first["id"],
                "last_block_id": (last or first)["id"],
                "page": first.get("page"),
                "section": first.get("section"),
                "spans_blocks": (first["id"] != (last or first)["id"]),
                "matched_start": j,
            }
        # per-block fallback
        for b in group:
            t = norm_text(b["text"])
            if q in t:
                return {"ok": True, "block_id": b["id"], "last_block_id": b["id"],
                        "page": b.get("page"), "section": b.get("section"), "spans_blocks": False}
    return {"ok": False, "reason": "quote not found verbatim in the source text (normalised)"}
