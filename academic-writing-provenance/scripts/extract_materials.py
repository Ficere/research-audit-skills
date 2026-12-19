#!/usr/bin/env python3
"""Extract every readable material into block-anchored text and an index.

Supported with the Python standard library only:
  - text formats: md/txt/tex/rst/csv/tsv/json/jsonl/yaml/bib/ris/html/xml/rtf/org
  - DOCX (zip + XML paragraphs/tables), XLSX (zip + XML shared strings/sheets)
  - PDF: pdftotext / PyMuPDF / pdfplumber / pypdf when installed, else a minimal
    built-in text-extractor (works for simple text PDFs; quality is reported).

Writes:
  work/materials.txt   human/agent-readable block-anchored corpus
  work/materials.json  block index (id, file, locator, text) + file list + errors
  work/case.json       raw case.json copy
  work/case_text.txt   all string leaves of case.json with JSON-path locators
"""
from __future__ import annotations

import html
import io
import json
import re
import shutil
import subprocess
import sys
import zipfile
import zlib
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ensure_dir, parse_args, read_json, sha256_file, write_json, write_text  # noqa: E402

MAX_BLOCK = 1400
TEXT_EXTS = {".md", ".markdown", ".txt", ".tex", ".rst", ".csv", ".tsv", ".json", ".jsonl",
             ".yaml", ".yml", ".bib", ".ris", ".html", ".htm", ".xml", ".rtf", ".org"}
ERRORS = []


# ---------------------------------------------------------------- PDF
def _pdf_builtin(data):
    """Very small PDF text extractor using only zlib/re. Handles simple text PDFs."""
    out_pages = []
    # split by page objects (rough); decode FlateDecode streams
    streams = re.findall(rb"stream\r?\n(.*?)\r?\nendstream", data, re.S)
    texts = []
    for raw in streams:
        try:
            dec = zlib.decompress(raw)
        except Exception:
            dec = raw
        chunks = []
        for m in re.finditer(rb"\((?:\\.|[^\\()])*\)\s*Tj|\[(.*?)\]\s*TJ", dec, re.S):
            seg = m.group(0)
            parts = re.findall(rb"\((?:\\.|[^\\()])*\)", seg)
            for p in parts:
                s = p[1:-1]
                s = re.sub(rb"\\([()\\])", rb"\1", s)
                s = s.replace(b"\\n", b" ").replace(b"\\r", b" ").replace(b"\\t", b" ")
                chunks.append(s.decode("latin-1", "ignore"))
        if chunks:
            texts.append("".join(chunks))
    if texts:
        out_pages = texts
    return out_pages


def extract_pdf(path):
    """Return list of page texts and the route used."""
    # 1) pdftotext
    if shutil.which("pdftotext"):
        try:
            proc = subprocess.run(["pdftotext", "-layout", str(path), "-"],
                                  capture_output=True, timeout=120)
            if proc.returncode == 0 and proc.stdout.strip():
                pages = proc.stdout.decode("utf-8", "replace").split("\f")
                return [p for p in pages], "pdftotext"
        except Exception as exc:
            ERRORS.append("%s: pdftotext failed: %s" % (path.name, exc))
    # 2) PyMuPDF
    try:
        import fitz  # type: ignore
        doc = fitz.open(str(path))
        return [page.get_text("text") for page in doc], "pymupdf"
    except Exception:
        pass
    # 3) pdfplumber
    try:
        import pdfplumber  # type: ignore
        with pdfplumber.open(str(path)) as pdf:
            return [(p.extract_text() or "") for p in pdf.pages], "pdfplumber"
    except Exception:
        pass
    # 4) pypdf / PyPDF2
    for modname in ("pypdf", "PyPDF2"):
        try:
            mod = __import__(modname)
            reader = mod.PdfReader(str(path))
            return [(pg.extract_text() or "") for pg in reader.pages], modname
        except Exception:
            continue
    # 5) builtin
    try:
        data = Path(path).read_bytes()
        pages = _pdf_builtin(data)
        return pages, "builtin-minimal-pdf"
    except Exception as exc:
        ERRORS.append("%s: PDF extraction failed: %s" % (path.name, exc))
        return [], "failed"


# ---------------------------------------------------------------- DOCX/XLSX
def _docx_text(path):
    paras = []
    with zipfile.ZipFile(path) as zf:
        names = zf.namelist()
        target = "word/document.xml"
        if target not in names:
            return [], "docx-no-document-xml"
        root = ET.fromstring(zf.read(target))
        ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        body = root.find(ns + "body")
        if body is None:
            return [], "docx-no-body"

        def para_text(node):
            return "".join(t.text or "" for t in node.iter(ns + "t"))

        for child in list(body):
            tag = child.tag.split("}")[-1]
            if tag == "p":
                txt = para_text(child)
                if txt.strip():
                    paras.append(txt)
            elif tag == "tbl":
                for row in child.iter(ns + "tr"):
                    cells = [para_text(c) for c in row.iter(ns + "tc")]
                    if any(c.strip() for c in cells):
                        paras.append(" | ".join(c.strip() for c in cells))
    return paras, "zip+xml"


def _xlsx_text(path):
    rows_out = []
    with zipfile.ZipFile(path) as zf:
        shared = []
        if "xl/sharedStrings.xml" in zf.namelist():
            root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
            for si in root.findall(ns + "si"):
                shared.append("".join(t.text or "" for t in si.iter(ns + "t")))
        sheets = sorted(n for n in zf.namelist()
                        if n.startswith("xl/worksheets/sheet") and n.endswith(".xml"))
        ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
        for si, name in enumerate(sheets, 1):
            root = ET.fromstring(zf.read(name))
            rows_out.append("--- sheet %d (%s) ---" % (si, name))
            for row in root.iter(ns + "row"):
                vals = []
                for c in row.findall(ns + "c"):
                    t = c.get("t")
                    v = c.find(ns + "v")
                    is_el = c.find(ns + "is")
                    val = ""
                    if t == "s" and v is not None:
                        try:
                            val = shared[int(v.text)]
                        except Exception:
                            val = v.text or ""
                    elif t == "inlineStr" and is_el is not None:
                        val = "".join(x.text or "" for x in is_el.iter(ns + "t"))
                    elif v is not None:
                        val = v.text or ""
                    vals.append(val)
                if any(str(x).strip() for x in vals):
                    rows_out.append(" | ".join(str(x) for x in vals))
    return rows_out, "zip+xml"


# ---------------------------------------------------------------- HTML / JSON
class _HTMLText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self.skip += 1
        if tag in ("p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6",
                   "table", "section", "article"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript") and self.skip:
            self.skip -= 1
        if tag in ("p", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6",
                   "table", "section", "article"):
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def _html_text(raw):
    parser = _HTMLText()
    try:
        parser.feed(raw)
    except Exception:
        return raw
    return "".join(parser.parts)


def _json_text(raw):
    try:
        obj = json.loads(raw)
        return json.dumps(obj, ensure_ascii=False, indent=2)
    except Exception:
        return raw


# ---------------------------------------------------------------- blocks
def split_blocks(text, max_chars=MAX_BLOCK):
    """Split text into paragraph-ish chunks while preserving order."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    paras = re.split(r"\n\s*\n", text)
    blocks = []
    for para in paras:
        para = para.strip("\n")
        if not para.strip():
            continue
        if len(para) <= max_chars:
            blocks.append(para)
            continue
        pieces = []
        for line in para.split("\n"):
            if len(line) <= max_chars:
                pieces.append(line)
                continue
            for sent in re.split(r"(?<=[.!?。！？；;])\s+", line):
                while len(sent) > max_chars:
                    cut = sent.rfind(" ", 0, max_chars)
                    if cut < max_chars // 2:
                        cut = max_chars
                    pieces.append(sent[:cut])
                    sent = sent[cut:].lstrip()
                if sent:
                    pieces.append(sent)
        buf = ""
        for piece in pieces:
            candidate = piece if not buf else buf + "\n" + piece
            if len(candidate) <= max_chars:
                buf = candidate
            else:
                if buf:
                    blocks.append(buf)
                buf = piece
        if buf:
            blocks.append(buf)
    return blocks


def flatten_case_strings(obj, prefix="$"):
    """Yield (json_path, string) for all string leaves of case.json."""
    if isinstance(obj, str):
        if obj.strip():
            yield prefix, obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield from flatten_case_strings(v, "%s.%s" % (prefix, k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from flatten_case_strings(v, "%s[%d]" % (prefix, i))


def main():
    opts, _ = parse_args()
    input_dir = Path(opts.get("input", "/input"))
    work = ensure_dir(opts.get("work", "/app/work"))
    manifest = read_json(work / "input_manifest.json", {}) or {}
    case = read_json(input_dir / "case.json", {}) or {}

    blocks = []
    files = []
    counter = 0

    def add_block(file_label, locator, text):
        nonlocal counter
        counter += 1
        bid = "b%04d" % counter
        blocks.append({"id": bid, "file": file_label, "locator": locator,
                       "text": text, "chars": len(text)})
        return bid

    # case.json string leaves
    if isinstance(case, dict) and case:
        for jpath, s in flatten_case_strings(case):
            for chunk in split_blocks(s):
                add_block("case.json", jpath, chunk)

    files_manifest = manifest.get("materials") or []
    if not files_manifest and input_dir.exists():
        # fall back to scanning if discover_input was not run
        files_manifest = []
        for p in sorted(input_dir.rglob("*")):
            if p.is_file() and p.name not in ("case.json", "task.md"):
                files_manifest.append({"path": p.relative_to(input_dir).as_posix(),
                                       "abs_path": str(p), "name": p.name,
                                       "ext": p.suffix.lower()})

    for item in files_manifest:
        p = Path(item.get("abs_path") or (input_dir / item["path"]))
        rel = item.get("path", p.name)
        if not p.exists():
            ERRORS.append("%s: missing" % rel)
            continue
        ext = p.suffix.lower()
        route = "text"
        page_texts = None
        try:
            if ext == ".pdf":
                page_texts, route = extract_pdf(p)
                count = 0
                for pno, ptext in enumerate(page_texts, 1):
                    for chunk in split_blocks(ptext):
                        add_block(rel, "p.%d" % pno, chunk)
                        count += 1
                files.append({"path": rel, "kind": "pdf", "route": route,
                              "pages": len(page_texts), "blocks": count,
                              "sha256": sha256_file(p), "size": p.stat().st_size})
                if count == 0:
                    ERRORS.append("%s: no text extracted (route=%s)" % (rel, route))
                continue
            if ext == ".docx":
                paras, route = _docx_text(p)
                text = "\n\n".join(paras)
            elif ext == ".xlsx":
                rows, route = _xlsx_text(p)
                text = "\n".join(rows)
            elif ext in (".html", ".htm"):
                text = _html_text(p.read_text(encoding="utf-8", errors="replace"))
            elif ext == ".json":
                text = _json_text(p.read_text(encoding="utf-8", errors="replace"))
            elif ext == ".rtf":
                raw = p.read_text(encoding="utf-8", errors="replace")
                raw = re.sub(r"\\par[d]?\s*", "\n\n", raw)
                raw = re.sub(r"\\[a-zA-Z]+-?\d* ?", "", raw)
                text = html.unescape(raw.replace("{", "").replace("}", ""))
            elif ext in (".doc", ".xls", ".pptx", ".odt", ".epub"):
                ERRORS.append("%s: legacy/unsupported binary format; use harness converter if available" % rel)
                files.append({"path": rel, "kind": "document", "route": "unsupported",
                              "blocks": 0, "sha256": sha256_file(p), "size": p.stat().st_size})
                continue
            else:
                text = p.read_text(encoding="utf-8", errors="replace")
            count = 0
            for chunk in split_blocks(text):
                add_block(rel, "block", chunk)
                count += 1
            files.append({"path": rel, "kind": "text", "route": route, "blocks": count,
                          "sha256": sha256_file(p), "size": p.stat().st_size})
        except Exception as exc:
            ERRORS.append("%s: extraction failed: %s" % (rel, exc))
            files.append({"path": rel, "kind": "unknown", "route": "failed", "blocks": 0,
                          "sha256": "", "size": p.stat().st_size if p.exists() else -1})

    # task.md blocks (helpful for evidence on constraints; file label "task.md")
    task_path = input_dir / "task.md"
    if task_path.exists():
        try:
            text = task_path.read_text(encoding="utf-8", errors="replace")
            count = 0
            for chunk in split_blocks(text):
                add_block("task.md", "block", chunk)
                count += 1
            files.append({"path": "task.md", "kind": "task", "route": "text",
                          "blocks": count, "sha256": sha256_file(task_path),
                          "size": task_path.stat().st_size})
        except Exception as exc:
            ERRORS.append("task.md: %s" % exc)

    write_json(work / "materials.json", {
        "files": files, "blocks": blocks, "block_count": len(blocks),
        "errors": ERRORS, "max_block_chars": MAX_BLOCK,
    })
    lines = []
    for b in blocks:
        lines.append("=== [%s] %s | %s ===" % (b["id"], b["file"], b["locator"]))
        lines.append(b["text"])
        lines.append("")
    write_text(work / "materials.txt", "\n".join(lines))
    write_json(work / "case.json", case)

    ctext = []
    for jpath, s in flatten_case_strings(case):
        ctext.append("# %s\n%s" % (jpath, s))
    write_text(work / "case_text.txt", "\n\n".join(ctext))

    print("FILES=%d BLOCKS=%d" % (len(files), len(blocks)))
    for f in files:
        print("  %s | %s | route=%s | blocks=%s" % (
            f["path"], f.get("kind"), f.get("route"), f.get("blocks")))
    if ERRORS:
        print("ERRORS=%d" % len(ERRORS))
        for e in ERRORS:
            print("  ! " + e)
    return 0


if __name__ == "__main__":
    sys.exit(main())
