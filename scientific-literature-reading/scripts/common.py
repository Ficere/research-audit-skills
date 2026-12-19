#!/usr/bin/env python3
"""Shared stdlib-only helpers for this skill: IO, normalisation, block extraction.

Works on Python 3.8+. PDF text tries pdftotext -> PyMuPDF -> pdfplumber -> pypdf
-> PyPDF2 -> built-in stream fallback (no page split). DOCX uses zip+XML.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import unicodedata
import zipfile
import zlib
from pathlib import Path

# --------------------------------------------------------------------------- #
# IO
# --------------------------------------------------------------------------- #

def read_json(path, default=None):
    p = Path(path)
    if not p.exists():
        return default
    try:
        with p.open("r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return default


def write_json(path, obj):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    return p


def read_text(path, errors="replace"):
    p = Path(path)
    raw = p.read_bytes()
    for enc in ("utf-8", "utf-8-sig", "utf-16", "latin-1"):
        try:
            return raw.decode(enc)
        except Exception:
            continue
    return raw.decode("utf-8", errors=errors)


def write_text(path, s):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(s, encoding="utf-8")
    return p


# --------------------------------------------------------------------------- #
# text normalisation / matching
# --------------------------------------------------------------------------- #

_DASHES = "\u2010\u2011\u2012\u2013\u2014\u2015\u2212"
_QUOTES = {
    "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'",
    "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u2032": "'", "\u2033": '"',
    "\u00a0": " ", "\u2009": " ", "\u202f": " ", "\ufeff": "",
    "\u00ad": "",
}


def norm_text(s):
    if s is None:
        return ""
    s = unicodedata.normalize("NFKC", str(s))
    for k, v in _QUOTES.items():
        s = s.replace(k, v)
    for d in _DASHES:
        s = s.replace(d, "-")
    s = re.sub(r"-\s*\n\s*", "", s)
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def norm_key(s):
    s = norm_text(s).lower()
    s = re.sub(r"[^0-9a-z\u4e00-\u9fff%.\-+ ]+", " ", s)
    s = re.sub(r"\s+", " ", s)
    return s.strip()


_CJK = re.compile(r"[\u4e00-\u9fff]")


def tokenize(s):
    """Lower-case word tokens + CJK character bigrams (for lexical search)."""
    s = norm_text(s).lower()
    out = re.findall(r"[a-z0-9][a-z0-9_\-\.]*[a-z0-9]|[a-z0-9]", s)
    cjk = _CJK.findall(s)
    out += [cjk[i] + cjk[i + 1] for i in range(len(cjk) - 1)]
    return out


def quote_in_text(quote, text):
    """Verbatim check on normalised text (drops markdown emphasis/numbering)."""
    q = norm_text(quote)
    t = norm_text(text)
    if not q:
        return False
    if q in t:
        return True
    q2 = re.sub(r"[*_`>#\[\]]", "", q)
    t2 = re.sub(r"[*_`>#\[\]]", "", t)
    return norm_text(q2) in norm_text(t2)


def jaccard(a, b):
    sa, sb = set(tokenize(a)), set(tokenize(b))
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


# --------------------------------------------------------------------------- #
# JSON structure walking
# --------------------------------------------------------------------------- #

def iter_leaves(obj, prefix=""):
    """Yield (jsonpath, leaf_value) for every scalar leaf (lists of scalars as one)."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from iter_leaves(v, f"{prefix}.{k}" if prefix else str(k))
    elif isinstance(obj, list):
        if all(not isinstance(v, (dict, list)) for v in obj):
            yield prefix, obj
        else:
            for i, v in enumerate(obj):
                yield from iter_leaves(v, f"{prefix}[{i}]")
    else:
        yield prefix, obj


def json_tables(obj, prefix=""):
    """Find lists of dicts (records/rows) at any depth. Returns [{path, rows}]."""
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            out += json_tables(v, f"{prefix}.{k}" if prefix else str(k))
    elif isinstance(obj, list):
        if obj and all(isinstance(v, dict) for v in obj):
            out.append({"path": prefix, "rows": obj})
            return out
        for i, v in enumerate(obj):
            out += json_tables(v, f"{prefix}[{i}]")
    return out


def find_key(obj, aliases, default=None):
    """Breadth-first search for the first dict key matching any alias (lowercase)."""
    names = {a.lower() for a in aliases}
    queue = [obj]
    while queue:
        cur = queue.pop(0)
        if isinstance(cur, dict):
            for k, v in cur.items():
                if str(k).lower() in names:
                    return v
            queue.extend(cur.values())
        elif isinstance(cur, list):
            queue.extend(cur)
    return default


def get_ci(d, aliases, default=None):
    """Case-insensitive first key in a dict."""
    if not isinstance(d, dict):
        return default
    low = {str(k).lower(): v for k, v in d.items()}
    for a in aliases:
        if a.lower() in low:
            return low[a.lower()]
    return default


def json_pointer_exists(obj, pointer):
    """Resolve 'a.b[0].c' against obj. Returns (found, value)."""
    cur = obj
    try:
        for tok in re.findall(r"[^.\[\]]+|\[\d+\]", pointer):
            if tok.startswith("["):
                cur = cur[int(tok[1:-1])]
            else:
                if not isinstance(cur, dict) or tok not in cur:
                    return False, None
                cur = cur[tok]
        return True, cur
    except Exception:
        return False, None


# --------------------------------------------------------------------------- #
# PDF / DOCX extraction
# --------------------------------------------------------------------------- #

def _pdf_from_pdftotext(path):
    exe = shutil.which("pdftotext")
    if not exe:
        return None
    try:
        r = subprocess.run([exe, "-layout", "-enc", "UTF-8", str(path), "-"],
                           capture_output=True, timeout=90)
        if r.returncode == 0 and r.stdout.strip():
            pages = r.stdout.decode("utf-8", "replace").split("\f")
            if pages and not pages[-1].strip():
                pages = pages[:-1]
            return [(f"p.{i+1}", p) for i, p in enumerate(pages)]
    except Exception:
        return None
    return None


def _pdf_from_lib(path, modname):
    try:
        if modname == "fitz":
            import fitz  # type: ignore
            doc = fitz.open(str(path))
            return [(f"p.{i+1}", pg.get_text("text")) for i, pg in enumerate(doc)]
        if modname == "pdfplumber":
            import pdfplumber  # type: ignore
            with pdfplumber.open(str(path)) as pdf:
                return [(f"p.{i+1}", (pg.extract_text() or "")) for i, pg in enumerate(pdf.pages)]
        if modname == "pypdf":
            from pypdf import PdfReader  # type: ignore
            return [(f"p.{i+1}", (pg.extract_text() or "")) for i, pg in enumerate(PdfReader(str(path)).pages)]
        if modname == "PyPDF2":
            from PyPDF2 import PdfReader  # type: ignore
            return [(f"p.{i+1}", (pg.extract_text() or "")) for i, pg in enumerate(PdfReader(str(path)).pages)]
    except Exception:
        return None
    return None


def _pdf_unescape(s):
    s = s.replace("\\n", "\n").replace("\\r", " ").replace("\\t", " ").replace("\\(", "(").replace("\\)", ")")
    s = s.replace("\\\\", "\\")
    s = re.sub(r"\\[0-7]{1,3}", lambda m: chr(int(m.group(0)[1:], 8)), s)
    return s


def _pdf_from_streams(path):
    data = Path(path).read_bytes()
    chunks = []
    for m in re.finditer(rb"stream\r?\n(.*?)endstream", data, re.S):
        raw = m.group(1)
        if raw.endswith(b"\r\n"):
            raw = raw[:-2]
        elif raw.endswith(b"\n"):
            raw = raw[:-1]
        try:
            raw = zlib.decompress(raw)
        except Exception:
            pass
        txt = raw.decode("latin-1", "replace")
        if ") Tj" not in txt and "] TJ" not in txt and "Tj" not in txt:
            continue
        buf = []
        for tm in re.finditer(r"\(((?:\\.|[^\\()])*)\)\s*(?:Tj|')|\[((?:[^\[\]\\]|\\.)*)\]\s*TJ|(T\*|Td|TD|ET)", txt, re.S):
            if tm.group(1) is not None:
                buf.append(_pdf_unescape(tm.group(1)))
            elif tm.group(2) is not None:
                for sm in re.finditer(r"\(((?:\\.|[^\\()])*)\)", tm.group(2)):
                    buf.append(_pdf_unescape(sm.group(1)))
                if "] TJ" in tm.group(0):
                    pass
            elif tm.group(3):
                buf.append("\n")
        page = "".join(buf)
        page = re.sub(r"[ \t]+", " ", page)
        page = re.sub(r"\n{3,}", "\n\n", page)
        if page.strip():
            chunks.append(page)
    if not chunks:
        return None
    return [("stream", "\n\n".join(chunks))]


def pdf_pages(path):
    """Return (list[(locator, text)], route)."""
    for fn, name in ((_pdf_from_pdftotext, "pdftotext"),):
        got = fn(path)
        if got:
            return got, name
    for modname in ("fitz", "pdfplumber", "pypdf", "PyPDF2"):
        got = _pdf_from_lib(path, modname)
        if got:
            return got, modname
    got = _pdf_from_streams(path)
    if got:
        return got, "builtin-stream"
    return [], "failed"


def docx_paragraphs(path):
    out = []
    try:
        with zipfile.ZipFile(path) as z:
            xml = z.read("word/document.xml").decode("utf-8", "replace")
    except Exception:
        return out
    for i, pm in enumerate(re.findall(r"<w:p[ >].*?</w:p>", xml, re.S), 1):
        texts = re.findall(r"<w:t[^>]*>(.*?)</w:t>", pm, re.S)
        t = "".join(texts)
        t = t.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"').replace("&apos;", "'")
        if t.strip():
            out.append((f"para {i}", t))
    return out


def html_to_text(s):
    s = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", s)
    s = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</h[1-6]>|</tr>|</li>", "\n", s)
    s = re.sub(r"(?s)<[^>]+>", " ", s)
    import html as _html
    s = _html.unescape(s)
    return re.sub(r"[ \t]+", " ", s)


# --------------------------------------------------------------------------- #
# Documents -> [bNNNN] blocks
# --------------------------------------------------------------------------- #

TEXT_EXTS = {".txt", ".md", ".markdown", ".rst", ".tex", ".csv", ".tsv", ".json", ".jsonl",
             ".yaml", ".yml", ".html", ".htm", ".xml", ".log", ".bib", ".ris"}
DOC_EXTS = {".pdf", ".docx", ".doc", ".odt", ".rtf"}
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".ipynb_checkpoints"}
SKIP_NAMES = {"case.json", "task.md", "config.json", "manifest.json", "public-manifest.json",
              "output-contract.md", "README.md"}


def iter_input_files(input_dir):
    root = Path(input_dir)
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        rel = p.relative_to(root).as_posix()
        if rel in SKIP_NAMES or p.name in SKIP_NAMES:
            continue
        if p.suffix.lower() in TEXT_EXTS or p.suffix.lower() in DOC_EXTS:
            yield p, rel


def _chunk_para(text, limit=1400):
    text = text.strip()
    if len(text) <= limit:
        return [text] if text else []
    parts = []
    cur = ""
    for sent in re.split(r"(?<=[\.\?!。！？；;])\s+|(?<=[\u4e00-\u9fff])\s*", text):
        if not sent:
            continue
        if len(cur) + len(sent) + 1 > limit and cur:
            parts.append(cur.strip())
            cur = sent
        else:
            cur = (cur + " " + sent).strip() if cur else sent
    if cur.strip():
        parts.append(cur.strip())
    return parts


def text_to_items(rel, path):
    """Return (items[(locator, text)], kind, route) for one non-PDF file."""
    ext = path.suffix.lower()
    if ext == ".pdf":
        pages, route = pdf_pages(path)
        if not pages:
            return [], "pdf", route
        items = []
        for loc, ptext in pages:
            for para in re.split(r"\n\s*\n+", ptext):
                for chunk in _chunk_para(para, 1400):
                    items.append((loc, chunk))
        return items, "pdf", route
    if ext in (".docx", ".doc", ".odt"):
        if ext != ".docx":
            return [], ext.lstrip("."), "unsupported"
        paras = docx_paragraphs(path)
        return [(loc, t) for loc, t in paras for t in _chunk_para(t, 1400)], "docx", "zip+xml"
    raw = read_text(path)
    if ext in (".csv", ".tsv"):
        import csv
        delim = "\t" if ext == ".tsv" else ","
        rows = list(csv.reader(raw.splitlines()))[:400]
        if not rows:
            return [], "csv", "csv"
        header = rows[0]
        items = [("header", " | ".join(header))]
        for i, row in enumerate(rows[1:], 1):
            text = "; ".join(f"{header[j] if j < len(header) else 'col'+str(j+1)}={v}" for j, v in enumerate(row) if v.strip())
            if text:
                items.append((f"row {i}", text))
        return items, "csv", "csv"
    if ext == ".html" or ext == ".htm":
        raw = html_to_text(raw)
    if ext == ".json" or ext == ".jsonl":
        try:
            obj = json.loads(raw) if ext == ".json" else [json.loads(l) for l in raw.splitlines() if l.strip()]
            raw = json.dumps(obj, ensure_ascii=False, indent=1)
        except Exception:
            pass
    items = []
    for para in re.split(r"\n\s*\n+", raw):
        for chunk in _chunk_para(para, 1400):
            items.append(("text", chunk))
    # add line-range locators for plain text
    if items and ext in (".txt", ".md", ".markdown", ".rst", ".tex", ".log", ".bib", ".ris", ".yaml", ".yml"):
        lines = raw.splitlines()
        out = []
        cursor = 0
        for loc, chunk in items:
            needle = chunk.split("\n", 1)[0][:40]
            found = None
            for j in range(cursor, len(lines)):
                if needle and needle in lines[j]:
                    found = j
                    break
            if found is not None:
                nlines = max(1, chunk.count("\n") + 1)
                out.append((f"L{found+1}-{found+nlines}", chunk))
                cursor = found
            else:
                out.append((loc if loc != "text" else "text", chunk))
        items = out
    return items, ext.lstrip("."), "text"


def extract_documents(input_dir, work_dir, max_blocks=4000):
    """Extract every readable input document into block-anchored text.

    Writes <work>/blocks.json, <work>/materials.txt, <work>/materials.json.
    Returns summary dict.
    """
    work = Path(work_dir)
    work.mkdir(parents=True, exist_ok=True)
    blocks = []
    files = []
    errors = []
    for path, rel in iter_input_files(input_dir):
        try:
            items, kind, route = text_to_items(rel, path)
        except Exception as exc:  # noqa: BLE001
            errors.append({"file": rel, "error": f"{type(exc).__name__}: {exc}"})
            continue
        if not items:
            if route == "failed":
                errors.append({"file": rel, "error": "unreadable (no text route)"})
            files.append({"file": rel, "kind": kind, "route": route, "blocks": 0, "chars": 0})
            continue
        first = len(blocks) + 1
        chars = 0
        for loc, text in items:
            if len(blocks) >= max_blocks:
                errors.append({"file": rel, "error": f"block cap {max_blocks} reached"})
                break
            if not text.strip():
                continue
            blocks.append({"id": f"b{len(blocks)+1:04d}", "file": rel, "kind": kind, "locator": loc,
                           "text": text.strip()})
            chars += len(text)
        files.append({"file": rel, "kind": kind, "route": route, "blocks": len(blocks) - first + 1,
                      "first_block": f"b{first:04d}", "last_block": f"b{len(blocks):04d}", "chars": chars})
    md = ["# Extracted materials (block-anchored; cite [bNNNN] + file + locator)", ""]
    cur = None
    for b in blocks:
        if b["file"] != cur:
            cur = b["file"]
            md.append(f"\n## FILE {cur}\n")
        md.append(f"[{b['id']}] ({cur} | {b['locator']}) {b['text']}\n")
    write_text(work / "materials.txt", "\n".join(md) + "\n")
    write_json(work / "blocks.json", blocks)
    summary = {"files": files, "errors": errors, "n_blocks": len(blocks),
               "n_files": len([f for f in files if f["blocks"] > 0])}
    write_json(work / "materials.json", summary)
    return summary


def print_materials_summary(summary):
    for f in summary["files"]:
        print(f"FILE: {f['file']} kind={f['kind']} route={f['route']} blocks={f['blocks']} chars={f['chars']}")
    for e in summary["errors"]:
        print(f"ERROR: {e['file']}: {e['error']}")
    print(f"BLOCKS: {summary['n_blocks']} across {summary['n_files']} files")


def block_map(work_dir):
    blocks = read_json(Path(work_dir) / "blocks.json", []) or []
    return {b["id"]: b for b in blocks}


def verify_ref(ref, work_dir, case_obj=None):
    """Verify an evidence ref: 'bNNNN', 'case.json#a.b[0]', or 'file#locator-or-text'.

    Returns (ok, detail).
    """
    ref = str(ref or "").strip()
    if not ref:
        return False, "empty ref"
    blocks = block_map(work_dir)
    if re.fullmatch(r"b\d{4}", ref):
        if ref in blocks:
            return True, f"{blocks[ref]['file']} {blocks[ref]['locator']}"
        return False, f"unknown block {ref}"
    if ref.startswith("case.json#"):
        if case_obj is None:
            return True, "case pointer (case.json not loaded)"
        ok, _ = json_pointer_exists(case_obj, ref.split("#", 1)[1])
        return (True, "case pointer") if ok else (False, f"unresolved case pointer {ref}")
    # block with optional quote: bNNNN#quote
    m = re.match(r"^(b\d{4})#(.+)$", ref)
    if m:
        b = blocks.get(m.group(1))
        if not b:
            return False, f"unknown block {m.group(1)}"
        if quote_in_text(m.group(2), b["text"]):
            return True, f"quote found in {b['file']} {b['locator']}"
        return False, f"quote not found in {m.group(1)}"
    if "#" in ref:
        fname, loc = ref.split("#", 1)
        matches = [b for b in blocks.values() if b["file"] == fname]
        if not matches:
            return False, f"file {fname} not extracted"
        if any(loc == b["locator"] for b in matches):
            return True, "file+locator"
        if any(quote_in_text(loc, b["text"]) for b in matches):
            return True, "file+quote"
        return False, f"locator/quote not found in {fname}"
    return False, f"unrecognised ref {ref}"


def resolve_quotes(blocks, query_tokens, top=5):
    """Simple BM25-ish lexical ranking over blocks. Returns [(score, block)]."""
    import math
    q = set(query_tokens)
    if not q:
        return []
    df = {}
    toks = {}
    for b in blocks:
        t = set(tokenize(b["text"]))
        toks[b["id"]] = t
        for w in t:
            df[w] = df.get(w, 0) + 1
    n = max(1, len(blocks))
    scored = []
    for b in blocks:
        t = toks[b["id"]]
        score = sum(math.log(1 + (n - df.get(w, 0) + 0.5) / (df.get(w, 0) + 0.5)) for w in q & t)
        if score > 0:
            scored.append((score, b))
    scored.sort(key=lambda x: (-x[0], x[1]["id"]))
    return scored[:top]
