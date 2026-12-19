#!/usr/bin/env python3
"""Extract scientific source materials (papers/PDFs/DOCX/HTML/TXT) into page/block
anchored text; question/task metadata files are excluded from evidence sources.

Outputs:
  <work>/sources.json   sources[] with pages[]/blocks[] + block_index + errors
  <work>/materials.txt  readable dump with [S1:p2:b0007] anchors
  <work>/extract.log    route used per file

Python 3 stdlib only. PDF routes (first available): pdftotext, pypdf,
pdfplumber, fitz, builtin (decompress FlateDecode streams + Tj/TJ operators).
DOCX: stdlib zip+xml (python-docx not required).
Images and unknown binaries are inventoried by hash, never invented as text.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import shutil
import subprocess
import sys
import zipfile
import zlib
from html import unescape
from pathlib import Path

from srclib import file_kind, jdump, sha256_file, walk_files

MAX_BLOCK = 1100
SKIP_DIRS = {"output", "submission"}
EXCLUDE_NAMES = {"task.md", "case.json", "claims-to-verify.json", "claims_to_verify.json",
                 "output_contract.json"}
# note: library admin/metadata files (README*.md, metadata.csv, etc.) are kept as sources so their
# text can be parsed by extract_metadata.py; they are classified as admin/meta, not as papers.
HEADING_RX = re.compile(r"^(?:\d+(?:\.\d+)*\.?\s+)?(abstract|summary|introduction|background|"
                        r"methods?|materials and methods|methodology|results?|findings|discussion|"
                        r"conclusions?|limitations?|references|bibliography|acknowledg\w*|appendix|"
                        r"supplementary|摘要|引言|方法|结果|讨论|结论|参考文献)\b", re.I)


# ---------------------------------------------------------------- text helpers
def clean_text(t: str) -> str:
    t = t.replace("\r\n", "\n").replace("\r", "\n")
    t = t.replace("\x00", "")
    t = unescape(t)
    return t


def split_paragraphs(text: str):
    text = clean_text(text)
    parts = re.split(r"\n\s*\n+", text)
    out = []
    for p in parts:
        p = re.sub(r"[ \t]+", " ", p).strip()
        if p:
            out.append(p)
    return out


def chunk_block(text: str, limit: int = MAX_BLOCK):
    """Split an over-long paragraph on sentence boundaries near `limit`."""
    text = text.strip()
    if len(text) <= limit:
        return [text] if text else []
    spans, start = [], 0
    while start < len(text):
        end = min(len(text), start + limit)
        if end < len(text):
            cut = max(text.rfind(". ", start + limit // 2, end),
                      text.rfind("。", start + limit // 2, end),
                      text.rfind("; ", start + limit // 2, end))
            if cut > start:
                end = cut + 1
        spans.append(text[start:end].strip())
        start = end
    return [s for s in spans if s]


# ---------------------------------------------------------------- PDF routes
def pdf_via_pdftotext(path: Path):
    exe = shutil.which("pdftotext")
    if not exe:
        return None
    try:
        r = subprocess.run([exe, "-layout", str(path), "-"], capture_output=True, timeout=180)
        if r.returncode != 0 or not r.stdout.strip():
            return None
        pages = r.stdout.decode("utf-8", "replace").split("\f")
        if pages and not pages[-1].strip():
            pages = pages[:-1]
        return pages or None
    except Exception:
        return None


def pdf_via_pylib(path: Path):
    for mod in ("pypdf", "PyPDF2"):
        try:
            __import__(mod)
        except Exception:
            continue
        try:
            if mod == "pypdf":
                from pypdf import PdfReader
            else:
                from PyPDF2 import PdfReader
            reader = PdfReader(str(path))
            pages = [(pg.extract_text() or "") for pg in reader.pages]
            if any(p.strip() for p in pages):
                return pages
        except Exception:
            continue
    try:
        import fitz  # type: ignore
        doc = fitz.open(str(path))
        pages = [p.get_text("text") for p in doc]
        if any(p.strip() for p in pages):
            return pages
    except Exception:
        pass
    try:
        import pdfplumber  # type: ignore
        with pdfplumber.open(str(path)) as pdf:
            pages = [(p.extract_text() or "") for p in pdf.pages]
            if any(p.strip() for p in pages):
                return pages
    except Exception:
        pass
    return None


def _decode_pdf_string(s: str) -> str:
    out, i, n = [], 0, len(s)
    esc = {"n": "\n", "r": "\r", "t": "\t", "b": "\b", "f": "\f",
           "(": "(", ")": ")", "\\": "\\"}
    while i < n:
        c = s[i]
        if c == "\\" and i + 1 < n:
            nxt = s[i + 1]
            if nxt in esc:
                out.append(esc[nxt]); i += 2; continue
            if nxt.isdigit():
                j, val = i + 1, ""
                while j < n and j < i + 4 and s[j].isdigit():
                    val += s[j]; j += 1
                try:
                    out.append(chr(int(val, 8)))
                except Exception:
                    pass
                i = j; continue
            i += 2; continue
        out.append(c); i += 1
    return "".join(out)


def pdf_via_builtin(path: Path):
    """Best-effort extraction for simple text PDFs (uncompressed or FlateDecode)."""
    try:
        raw = path.read_bytes()
    except Exception:
        return None
    if not raw.startswith(b"%PDF"):
        return None
    chunks = re.findall(rb"stream\r?\n(.*?)\r?\nendstream", raw, flags=re.S)
    pages_text = []
    for c in chunks:
        for data in (c,):
            try:
                dec = zlib.decompress(data)
            except Exception:
                dec = None
            if dec is None:
                try:
                    dec = zlib.decompressobj().decompress(data)
                except Exception:
                    dec = None
            blob = dec if dec is not None else data
            try:
                s = blob.decode("latin-1")
            except Exception:
                continue
            if "BT" not in s or ("Tj" not in s and "TJ" not in s):
                continue
            pieces = []
            # strings followed by Tj or TJ arrays
            for m in re.finditer(r"\(((?:\\.|[^\\()])*)\)\s*Tj", s):
                pieces.append(_decode_pdf_string(m.group(1)))
            for m in re.finditer(r"\[(.*?)\]\s*TJ", s, flags=re.S):
                arr = m.group(1)
                seg = []
                for sm in re.finditer(r"\(((?:\\.|[^\\()])*)\)|(-?\d+(?:\.\d+)?)", arr):
                    if sm.group(1) is not None:
                        seg.append(_decode_pdf_string(sm.group(1)))
                        if len(seg) > 0 and seg[-1].endswith(" "):
                            seg.append(" ")
                pieces.append("".join(seg))
            for m in re.finditer(r"\(((?:\\.|[^\\()])*)\)\s*'", s):
                pieces.append(_decode_pdf_string(m.group(1)))
            if pieces:
                pages_text.append("\n".join(pieces))
    if not pages_text:
        return None
    # page-object count hint; if streams contain all pages, best-effort join
    text = "\n\n".join(pages_text)
    if len(text.strip()) < 20:
        return None
    return re.split(r"\n\s*\n+", text)


# ---------------------------------------------------------------- other formats
def docx_pages(path: Path):
    try:
        with zipfile.ZipFile(path) as z:
            xml = z.read("word/document.xml").decode("utf-8", "replace")
    except Exception:
        return None
    paras = re.findall(r"<w:p[ >].*?</w:p>", xml, flags=re.S)
    out = []
    for p in paras:
        texts = re.findall(r"<w:t[^>]*>(.*?)</w:t>", p, flags=re.S)
        line = unescape("".join(texts)).strip()
        if line:
            out.append(line)
    return ["\n\n".join(out)] if out else None


def html_to_text(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", raw)
    raw = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</h[1-6]>|</li>|</tr>", "\n\n", raw)
    raw = re.sub(r"<[^>]+>", " ", raw)
    return unescape(raw)


def json_readable(obj, prefix="") -> str:
    """Flatten JSON into readable `path: value` lines for audit reading."""
    lines = []

    def walk(v, p):
        if isinstance(v, dict):
            for k, vv in v.items():
                walk(vv, f"{p}.{k}" if p else k)
        elif isinstance(v, list):
            for i, vv in enumerate(v):
                walk(vv, f"{p}[{i}]")
        else:
            lines.append(f"{p}: {v}")

    walk(obj, prefix)
    return "\n".join(lines)


def source_text(path: Path):
    """Return (pages:list[str], route:str, errors:list[str])."""
    ext = path.suffix.lower()
    errors = []
    try:
        if ext == ".pdf":
            for name, fn in (("pdftotext", pdf_via_pdftotext), ("pypdf", pdf_via_pylib),
                             ("builtin", pdf_via_builtin)):
                pages = fn(path)
                if pages and any(p.strip() for p in pages):
                    return pages, name, errors
            errors.append("PDF text extraction failed (scanned or unsupported encoding); use OCR/render if available")
            return [], "failed", errors
        if ext == ".docx":
            pages = docx_pages(path)
            if pages:
                return pages, "stdlib-zip-xml", errors
            errors.append("DOCX text extraction failed")
            return [], "failed", errors
        if ext in (".html", ".htm"):
            return [html_to_text(path.read_text(encoding="utf-8", errors="replace"))], "html-text", errors
        if ext == ".json":
            obj = json.loads(path.read_text(encoding="utf-8"))
            return [json_readable(obj)], "json-flatten", errors
        if ext == ".jsonl":
            rows = []
            for ln in path.read_text(encoding="utf-8", errors="replace").splitlines():
                if ln.strip():
                    try:
                        rows.append(json_readable(json.loads(ln)))
                    except Exception:
                        rows.append(ln)
            return ["\n\n".join(rows)], "jsonl", errors
        if ext in (".csv", ".tsv"):
            raw = path.read_text(encoding="utf-8", errors="replace")
            delim = "\t" if ext == ".tsv" else ","
            rows = list(csv.reader(io.StringIO(raw), delimiter=delim))
            return ["\n".join(" | ".join(str(c) for c in r) for r in rows)], "csv", errors
        if ext in (".md", ".markdown", ".txt", ".text", ".tex", ".xml", ".yaml", ".yml",
                   ".bib", ".ris", ".rdf"):
            txt = path.read_text(encoding="utf-8", errors="replace")
            if ext in (".xml", ".rdf"):
                txt = html_to_text(txt) if "<" in txt[:2000] else txt
            return [txt], "text", errors
        # office / unknown binary: inventory only
        errors.append(f"unsupported text extraction for {ext or 'no-extension'}; inventory only")
        return [], "skipped", errors
    except Exception as e:  # noqa: BLE001
        errors.append(f"{type(e).__name__}: {e}")
        return [], "failed", errors


# ---------------------------------------------------------------- main
def build_source(path: Path, rel: str, sid: str, block_counter: list, errors_out: list):
    rec = {"source_id": sid, "path": rel, "abs": str(path), "kind": file_kind(path),
           "bytes": path.stat().st_size, "sha256": sha256_file(path),
           "pages": [], "route": None, "errors": []}
    if rec["kind"] in ("image", "other"):
        rec["route"] = "inventory-only"
        rec["note"] = "binary/non-text material: inventoried by hash; read with the runtime's image/OCR tool if needed"
        return rec
    pages, route, errs = source_text(path)
    rec["route"] = route
    rec["errors"] = errs
    errors_out.extend([f"{rel}: {e}" for e in errs])
    if not pages:
        return rec
    cur_section = ""
    for pi, ptext in enumerate(pages, start=1):
        page = {"page": pi, "blocks": []}
        for para in split_paragraphs(ptext):
            for chunk in chunk_block(para):
                block_counter[0] += 1
                bid = f"b{block_counter[0]:04d}"
                t = chunk.strip()
                # track section headings (short lines / heading-prefixed paragraphs)
                if len(t) <= 80 and HEADING_RX.match(t) and (len(t.split()) <= 8 or t.endswith(":")):
                    cur_section = t.rstrip(":")
                elif len(t) <= 80 and re.match(r"^\d+(?:\.\d+)*\.?\s+[A-Z][A-Za-z\- ]{2,50}$", t):
                    cur_section = t.rstrip(":")
                page["blocks"].append({"block_id": bid, "text": t, "section": cur_section})
        if page["blocks"]:
            rec["pages"].append(page)
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--only", default="", help="comma separated relative paths to extract")
    a = ap.parse_args()
    inp, work = Path(a.input), Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    only = {s.strip() for s in a.only.split(",") if s.strip()} or None
    files = [p for p in walk_files(inp) if p.relative_to(inp).parts[0] not in SKIP_DIRS]
    files = [p for p in files if p.relative_to(inp).as_posix() not in EXCLUDE_NAMES]
    if only:
        files = [p for p in files if p.relative_to(inp).as_posix() in only]

    sources, errors, block_counter = [], [], [0]
    block_index = {}
    for i, p in enumerate(files, start=1):
        sid = f"S{i}"
        rec = build_source(p, p.relative_to(inp).as_posix(), sid, block_counter, errors)
        sources.append(rec)
        for pg in rec["pages"]:
            for b in pg["blocks"]:
                block_index[b["block_id"]] = {"source_id": sid, "page": pg["page"],
                                              "block_id": b["block_id"], "text": b["text"]}

    payload = {"input_dir": str(inp), "sources": sources, "block_index": block_index,
               "errors": errors, "n_sources": len(sources), "n_blocks": len(block_index)}
    jdump(work / "sources.json", payload)

    lines = []
    for rec in sources:
        lines.append(f"=== {rec['source_id']} | {rec['path']} | kind={rec['kind']} | route={rec['route']} | "
                     f"pages={len(rec['pages'])} | sha256={rec['sha256'][:16]} ===")
        for e in rec["errors"]:
            lines.append(f"!! {e}")
        for pg in rec["pages"]:
            lines.append(f"--- page {pg['page']} ---")
            for b in pg["blocks"]:
                lines.append(f"[{rec['source_id']}:p{pg['page']}:{b['block_id']}] {b['text']}")
        lines.append("")
    (work / "materials.txt").write_text("\n".join(lines), encoding="utf-8")

    print(f"SOURCES {len(sources)} BLOCKS {len(block_index)}")
    for rec in sources:
        print(f"  {rec['source_id']} {rec['path']} kind={rec['kind']} route={rec['route']} "
              f"pages={len(rec['pages'])} errors={len(rec['errors'])}")
    if errors:
        print("ERRORS", len(errors))
        for e in errors[:10]:
            print("  !", e)
    print("WROTE", work / "sources.json", work / "materials.txt")


if __name__ == "__main__":
    main()
