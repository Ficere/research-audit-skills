#!/usr/bin/env python3
"""Stdlib-only shared utilities (I/O, text extraction, input discovery, contract mapping).

Used by every script in this Skill. No third-party dependency is required; if a
PDF/DOCX helper library or CLI exists it is used opportunistically, otherwise a
pure-stdlib fallback runs and the degradation is recorded honestly.
"""
from __future__ import annotations

import html
import json
import re
import shutil
import subprocess
import sys
import zipfile
import zlib
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

TEXT_EXT = {".txt", ".md", ".markdown", ".rst", ".tex", ".csv", ".tsv", ".json", ".jsonl", ".yaml", ".yml"}
DOC_EXT = {".pdf", ".docx", ".doc", ".html", ".htm", ".xml"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp"}
BLOCK_TAGS = {
    "p", "title", "sec", "abstract", "chapter", "section", "div", "li", "tr",
    "article", "para", "caption", "label", "note", "list-item", "ref", "text",
}
META_NAMES = {"case.json", "task.md", "config.json", "manifest.json"}


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha16(data) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8", "replace")
    return sha256(data).hexdigest()[:16]


def read_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return default


def write_json(path, obj) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    tmp.replace(path)


def read_text(path, errors="replace") -> str:
    raw = Path(path).read_bytes()
    for enc in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode(errors=errors)


def norm_ws(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def squash(s: str) -> str:
    """Lowercase, strip all whitespace/punctuation for tolerant comparisons."""
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", (s or "").lower())


def clip(s: str, n: int = 160) -> str:
    s = norm_ws(s)
    return s if len(s) <= n else s[: n - 1] + "…"


def slug(s: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]+", "-", s).strip("-").lower() or "field"


# --------------------------------------------------------------------------
# text extraction
# --------------------------------------------------------------------------
def _unescape_pdf_string(s: str) -> str:
    out = []
    i = 0
    while i < len(s):
        c = s[i]
        if c == "\\" and i + 1 < len(s):
            nxt = s[i + 1]
            mapping = {"n": "\n", "r": "\r", "t": "\t", "b": "\b", "f": "\f", "(": "(", ")": ")", "\\": "\\"}
            if nxt in mapping:
                out.append(mapping[nxt])
                i += 2
                continue
            if nxt in "01234567":
                j = i + 1
                oct_digits = ""
                while j < len(s) and len(oct_digits) < 3 and s[j] in "01234567":
                    oct_digits += s[j]
                    j += 1
                try:
                    out.append(chr(int(oct_digits, 8)))
                except ValueError:
                    pass
                i = j
                continue
            if nxt in "\r\n":
                i += 2
                continue
            out.append(nxt)
            i += 2
            continue
        out.append(c)
        i += 1
    return "".join(out)


def _pdf_strings(stream: bytes) -> str:
    """Extract literal and hex strings from Tj/TJ/'/" text operators."""
    text = stream.decode("latin-1", "replace")
    chunks = []
    # literal strings
    for m in re.finditer(r"\((?:\\.|[^\\()])*\)", text):
        raw = m.group(0)[1:-1]
        chunks.append(_unescape_pdf_string(raw))
    # hex strings
    for m in re.finditer(r"<([0-9A-Fa-f\s]{4,})>", text):
        hexstr = re.sub(r"\s+", "", m.group(1))
        if len(hexstr) % 2 == 1:
            hexstr += "0"
        try:
            b = bytes.fromhex(hexstr)
            if b[:2] in (b"\xfe\xff",):
                chunks.append(b[2:].decode("utf-16-be", "replace"))
            else:
                chunks.append(b.decode("latin-1", "replace"))
        except Exception:
            pass
    return "".join(chunks)


def pdf_text_builtin(data: bytes) -> str:
    pieces = []
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", data, re.S):
        raw = m.group(1)
        payload = raw
        try:
            payload = zlib.decompress(raw)
        except Exception:
            try:
                payload = zlib.decompressobj().decompress(raw)
            except Exception:
                payload = raw
        if b"BT" in payload or b"Tj" in payload or b"TJ" in payload:
            pieces.append(_pdf_strings(payload))
    txt = "\n".join(pieces)
    txt = re.sub(r"\n{3,}", "\n\n", txt)
    return txt


def extract_pdf(path) -> dict:
    data = Path(path).read_bytes()
    # 1) pdftotext
    if shutil.which("pdftotext"):
        try:
            res = subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True, timeout=60)
            if res.returncode == 0 and res.stdout.strip():
                return {"text": res.stdout.decode("utf-8", "replace"), "method": "pdftotext", "status": "ok"}
        except Exception:
            pass
    # 2) python libs
    try:
        import fitz  # type: ignore
        doc = fitz.open(str(path))
        t = "\n\n".join(p.get_text() for p in doc)
        if t.strip():
            return {"text": t, "method": "pymupdf", "status": "ok"}
    except Exception:
        pass
    try:
        import pdfplumber  # type: ignore
        with pdfplumber.open(str(path)) as pdf:
            t = "\n\n".join((p.extract_text() or "") for p in pdf.pages)
        if t.strip():
            return {"text": t, "method": "pdfplumber", "status": "ok"}
    except Exception:
        pass
    try:
        from pypdf import PdfReader  # type: ignore
        r = PdfReader(str(path))
        t = "\n\n".join((p.extract_text() or "") for p in r.pages)
        if t.strip():
            return {"text": t, "method": "pypdf", "status": "ok"}
    except Exception:
        pass
    # 3) builtin fallback
    try:
        t = pdf_text_builtin(data)
        if t.strip():
            return {"text": t, "method": "builtin-pdf-fallback", "status": "ok_low_confidence"}
    except Exception:
        pass
    return {"text": "", "method": "none", "status": "failed"}


def extract_docx(path) -> dict:
    try:
        with zipfile.ZipFile(path) as zf:
            names = zf.namelist()
            xml_name = next((n for n in names if n.endswith("word/document.xml")), None)
            if not xml_name:
                return {"text": "", "method": "zip-xml", "status": "failed"}
            xml = zf.read(xml_name).decode("utf-8", "replace")
    except Exception as exc:
        return {"text": "", "method": "zip-xml", "status": f"failed: {exc}"}
    xml = re.sub(r"<w:tab[^>]*/>", "\t", xml)
    xml = re.sub(r"</w:p>", "\n", xml)
    xml = re.sub(r"<w:br[^>]*/>", "\n", xml)
    paras = re.findall(r"<w:p[ >].*?</w:p>", xml, re.S)
    out = []
    for p in paras:
        txt = "".join(re.findall(r"<w:t[^>]*>(.*?)</w:t>", p, re.S))
        out.append(html.unescape(txt))
    text = "\n".join(out) if any(out) else html.unescape(re.sub(r"<[^>]+>", "", xml))
    return {"text": text, "method": "zip-xml", "status": "ok" if text.strip() else "empty"}


def html_to_text(s: str) -> str:
    s = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", "", s)
    s = re.sub(r"(?i)<br\s*/?>", "\n", s)
    s = re.sub(r"(?i)</(p|div|li|tr|h[1-6]|section|article|title|abstract)>", "\n", s)
    s = re.sub(r"<[^>]+>", "", s)
    return html.unescape(s)


def xml_flatten_text(data: bytes) -> str:
    """Readable flattening of XML/HTML preserving text and block boundaries."""
    txt = data.decode("utf-8", "replace")
    # MathML annotation / TeX annotations should be readable too
    try:
        import xml.etree.ElementTree as ET
        root = ET.fromstring(data)
        out = []

        def tag_name(t):
            return t.split("}")[-1].lower()

        def walk(el, depth=0):
            name = tag_name(el.tag)
            if name in ("annotation", "annotation-xml"):
                # keep embedded TeX only if it's a fallback annotation
                t = (el.text or "").strip()
                if t:
                    out.append(" [annotation: " + t + "] ")
                return
            if name in ("math",):
                out.append("\n[math]\n")
            if name in ("title", "sec", "abstract", "p", "caption", "label", "article-title"):
                out.append("\n")
            if el.text and el.text.strip():
                out.append(el.text)
            for child in list(el):
                walk(child, depth + 1)
                if child.tail and child.tail.strip():
                    out.append(child.tail)
            if name in ("p", "sec", "title", "abstract", "div", "math", "table-wrap", "tr"):
                out.append("\n")

        walk(root)
        text = "".join(out)
        text = re.sub(r"[ \t]+\n", "\n", text)
        text = re.sub(r"\n{3,}", "\n\n", text)
        if text.strip():
            return text
    except Exception:
        pass
    # HTML/XML fallback
    if re.search(r"<html|<!doctype html|<body", txt, re.I):
        return html_to_text(txt)
    txt = re.sub(r"(?i)</(p|div|sec|title|abstract|article-title|tr|caption|label)>", "\n", txt)
    txt = re.sub(r"<[^>]+>", "", txt)
    txt = html.unescape(txt)
    return re.sub(r"\n{3,}", "\n\n", txt)


def extract_any(path) -> dict:
    path = Path(path)
    ext = path.suffix.lower()
    if ext == ".pdf":
        r = extract_pdf(path)
    elif ext in (".docx", ".doc"):
        r = extract_docx(path)
    elif ext in (".xml", ".html", ".htm"):
        try:
            data = path.read_bytes()
            r = {"text": xml_flatten_text(data), "method": "xml-flatten", "status": "ok" if data.strip() else "empty"}
        except Exception as exc:
            r = {"text": "", "method": "xml-flatten", "status": f"failed: {exc}"}
    elif ext in IMAGE_EXT:
        r = {"text": "", "method": "image", "status": "not_text"}
    else:
        try:
            t = read_text(path)
            r = {"text": t, "method": "text-read", "status": "ok" if t.strip() else "empty"}
        except Exception as exc:
            r = {"text": "", "method": "text-read", "status": f"failed: {exc}"}
    return r


def blockify(text: str, prefix: str = "b", min_chars: int = 1):
    """Split text into paragraph blocks with stable ids (b0001...)."""
    blocks = []
    cur = []
    n = 0
    for para in re.split(r"\n\s*\n+", text or ""):
        p = para.strip()
        if not p:
            continue
        n += 1
        blocks.append({"id": f"{prefix}{n:04d}", "text": p, "chars": len(p)})
        cur.append(p)
    return blocks


# --------------------------------------------------------------------------
# input discovery
# --------------------------------------------------------------------------
def discover_input(input_dir) -> dict:
    input_dir = Path(input_dir)
    files = []
    for p in sorted(input_dir.rglob("*")):
        if not p.is_file():
            continue
        if any(part in {".git", "__pycache__", "node_modules"} for part in p.parts):
            continue
        rel = str(p.relative_to(input_dir))
        ext = p.suffix.lower()
        if ext == ".pdf":
            kind = "pdf"
        elif ext in (".docx", ".doc"):
            kind = "docx"
        elif ext in (".xml",):
            kind = "xml"
        elif ext in (".html", ".htm"):
            kind = "html"
        elif ext in IMAGE_EXT:
            kind = "image"
        elif ext in (".json",):
            kind = "json"
        elif ext in (".csv", ".tsv"):
            kind = "table"
        elif ext in TEXT_EXT:
            kind = "text"
        else:
            kind = "other"
        files.append({"rel": rel, "path": str(p), "kind": kind, "bytes": p.stat().st_size})
    case_path = input_dir / "case.json"
    case = read_json(case_path, default=None)
    task_path = input_dir / "task.md"
    task_md = read_text(task_path) if task_path.exists() else ""
    case_id = None
    contract = {}
    if isinstance(case, dict):
        case_id = case.get("case_id") or case.get("id")
        contract = case.get("output_contract") or {}
    if not case_id:
        m = re.search(r"case[_ -]?id\W{1,4}([A-Za-z0-9._-]+)", task_md)
        case_id = m.group(1) if m else "unknown-case"
    return {
        "input_dir": str(input_dir),
        "case_id": case_id,
        "case_path": str(case_path) if case_path.exists() else None,
        "case": case,
        "task_md": task_md,
        "output_contract": contract if isinstance(contract, dict) else {"raw": contract},
        "files": files,
    }


def probe_env(input_dir="/input", work="/app/work") -> dict:
    report = {
        "generated_at": now_iso(),
        "python": sys.version.split()[0],
        "python_exe": sys.executable,
        "tools": {},
        "python_modules": {},
        "resources_yaml": None,
    }
    for tool in ("pdftotext", "pdftoppm", "tesseract", "mutool", "libreoffice", "pandoc", "unzip", "xmllint", "latex"):
        report["tools"][tool] = shutil.which(tool) or ""
    for mod in ("fitz", "pdfplumber", "pypdf", "PyPDF2", "pdfminer", "docx", "PIL", "numpy", "lxml", "sympy"):
        try:
            __import__(mod)
            report["python_modules"][mod] = True
        except Exception:
            report["python_modules"][mod] = False
    if report["tools"]["pdftotext"]:
        report["pdf_route"] = "pdftotext"
    elif any(report["python_modules"].get(m) for m in ("fitz", "pdfplumber", "pypdf", "PyPDF2", "pdfminer")):
        report["pdf_route"] = "python-pdf-lib"
    else:
        report["pdf_route"] = "builtin-pdf-fallback"
    report["docx_route"] = "stdlib-zip-xml"
    candidates = [
        Path(input_dir) / "environment" / "resources.yaml",
        Path(input_dir).parent / "environment" / "resources.yaml",
        Path("/app/environment/resources.yaml"),
        Path("/environment/resources.yaml"),
        Path.cwd() / "environment" / "resources.yaml",
    ]
    for c in candidates:
        if c.exists():
            try:
                report["resources_yaml"] = {"path": str(c), "content": read_text(c)[:20000]}
            except Exception:
                report["resources_yaml"] = {"path": str(c), "content": ""}
            break
    return report


def map_contract(contract: dict, rules: list, defaults: dict) -> dict:
    """Map output_contract fields to generated files.

    rules: ordered list of (substring, target_filename); defaults: filename->content kind.
    Returns {field: filename}. Unknown fields map to a per-field JSON file.
    """
    out = {}
    for field, spec in (contract or {}).items():
        f = str(field)
        text = f + " " + (spec if isinstance(spec, str) else json.dumps(spec, ensure_ascii=False))
        target = None
        for needle, fname in rules:
            if needle in f.lower():
                target = fname
                break
        if target is None:
            target = f"{slug(f)}.json"
        out[f] = target
    return out
