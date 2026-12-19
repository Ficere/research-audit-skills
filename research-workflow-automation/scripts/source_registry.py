#!/usr/bin/env python3
"""Register every material source file with hashes and extracted attribution hints.

Scans /input (excluding case.json/task.md/SQLite targets), hashes each file, extracts
text when possible (PDF: pdftotext/PyMuPDF/pdfplumber/pypdf/builtin; DOCX/XLSX: zip+XML;
text formats directly), and records DOI/arXiv/title/author/year hints with the method.
Writes work/source_registry.json. The agent may correct/extend the entries (keeping
sha256) before finalize; finalize embeds this registry in evidence_map.json.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ensure_dir, norm_ws, parse_args, read_json, sha256_file, write_json  # noqa: E402

DOI_RE = re.compile(r"10\.\d{4,9}/[^\s\]\)>\"',;]+")
ARXIV_RE = re.compile(r"arXiv:\s*(\d{4}\.\d{4,5})", re.I)
YEAR_RE = re.compile(r"\b(19[5-9]\d|20[0-4]\d)\b")
TEXT_EXTS = {".md", ".txt", ".tex", ".rst", ".csv", ".tsv", ".json", ".jsonl", ".yaml", ".yml",
             ".bib", ".ris", ".html", ".htm", ".xml"}


def pdf_text(path):
    if shutil.which("pdftotext"):
        try:
            proc = subprocess.run(["pdftotext", "-layout", str(path), "-"],
                                  capture_output=True, timeout=90)
            if proc.returncode == 0 and proc.stdout.strip():
                return proc.stdout.decode("utf-8", "replace"), "pdftotext"
        except Exception:
            pass
    try:
        import fitz  # type: ignore
        doc = fitz.open(str(path))
        return "\n".join(p.get_text("text") for p in doc), "pymupdf"
    except Exception:
        pass
    try:
        import pdfplumber  # type: ignore
        with pdfplumber.open(str(path)) as pdf:
            return "\n".join((p.extract_text() or "") for p in pdf.pages), "pdfplumber"
    except Exception:
        pass
    for modname in ("pypdf", "PyPDF2"):
        try:
            mod = __import__(modname)
            return "\n".join((p.extract_text() or "") for p in mod.PdfReader(str(path)).pages), modname
        except Exception:
            continue
    try:
        import zlib
        data = path.read_bytes()
        texts = []
        for raw in re.findall(rb"stream\r?\n(.*?)\r?\nendstream", data, re.S):
            try:
                dec = zlib.decompress(raw)
            except Exception:
                dec = raw
            chunks = []
            for m in re.finditer(rb"\((?:\\.|[^\\()])*\)\s*Tj|\[(.*?)\]\s*TJ", dec, re.S):
                for p in re.findall(rb"\((?:\\.|[^\\()])*\)", m.group(0)):
                    s = p[1:-1]
                    s = re.sub(rb"\\([()\\])", rb"\1", s)
                    chunks.append(s.decode("latin-1", "ignore"))
            if chunks:
                texts.append("".join(chunks))
        return "\n".join(texts), "builtin-minimal-pdf"
    except Exception:
        return "", "failed"


def docx_text(path):
    try:
        with zipfile.ZipFile(path) as zf:
            root = ET.fromstring(zf.read("word/document.xml"))
            ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
            return "\n".join("".join(t.text or "" for t in p.iter(ns + "t"))
                             for p in root.iter(ns + "p")), "zip+xml"
    except Exception:
        return "", "failed"


def xlsx_text(path):
    try:
        with zipfile.ZipFile(path) as zf:
            ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
            shared = []
            if "xl/sharedStrings.xml" in zf.namelist():
                root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
                for si in root.findall(ns + "si"):
                    shared.append("".join(t.text or "" for t in si.iter(ns + "t")))
            out = []
            for name in sorted(n for n in zf.namelist()
                               if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")):
                root = ET.fromstring(zf.read(name))
                for row in root.iter(ns + "row"):
                    vals = []
                    for c in row.findall(ns + "c"):
                        v = c.find(ns + "v")
                        if v is None:
                            vals.append("")
                        elif c.get("t") == "s":
                            try:
                                vals.append(shared[int(v.text)])
                            except Exception:
                                vals.append(v.text or "")
                        else:
                            vals.append(v.text or "")
                    if any(x.strip() for x in vals):
                        out.append(" | ".join(vals))
            return "\n".join(out), "zip+xml"
    except Exception:
        return "", "failed"


def extract_file(path):
    ext = path.suffix.lower()
    if ext == ".pdf":
        return pdf_text(path)
    if ext == ".docx":
        return docx_text(path)
    if ext == ".xlsx":
        return xlsx_text(path)
    if ext in TEXT_EXTS:
        raw = path.read_text(encoding="utf-8", errors="replace")
        if ext in (".json", ".jsonl"):
            try:
                raw = json.dumps(json.loads(raw), ensure_ascii=False, indent=2)
            except Exception:
                pass
        return raw, "text"
    return "", "unsupported"


def guess_metadata(text):
    """Heuristic attribution from the first part of a document (or structured fields)."""
    meta = {"title": "", "authors": [], "year": "", "doi": "", "arxiv": "",
            "method": "heuristic"}
    if not text.strip():
        return meta
    # structured JSON
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            for k in ("title", "Title"):
                if isinstance(obj.get(k), str):
                    meta["title"] = obj[k]
            for k in ("authors", "author", "Authors"):
                if isinstance(obj.get(k), list):
                    meta["authors"] = [str(x) for x in obj[k]]
                elif isinstance(obj.get(k), str):
                    meta["authors"] = [a.strip() for a in re.split(r";|,| and ", obj[k]) if a.strip()]
            for k in ("year", "Year", "date", "published"):
                if obj.get(k):
                    ym = YEAR_RE.search(str(obj[k]))
                    if ym:
                        meta["year"] = ym.group(1)
                        break
            for k in ("doi", "DOI"):
                if obj.get(k):
                    meta["doi"] = str(obj[k])
                    break
            if meta["title"] or meta["authors"] or meta["doi"]:
                meta["method"] = "json-fields"
    except Exception:
        pass
    head = text[:12000]
    m = DOI_RE.search(head)
    if m:
        meta["doi"] = m.group(0).rstrip(".,;")
    m = ARXIV_RE.search(head)
    if m:
        meta["arxiv"] = m.group(1)
    # lines
    lines = [norm_ws(l) for l in text[:6000].splitlines()]
    lines = [l for l in lines if l]
    if not meta["title"] and lines:
        cand = lines[0]
        if len(cand) > 300:
            cand = cand[:300]
        if not re.match(r"^(abstract|introduction|article|research|original|doi|arxiv|http)", cand, re.I):
            meta["title"] = cand
    # explicit author lines
    joined = "\n".join(lines[:80])
    am = re.search(r"(?im)^(?:authors?|by)\s*[:\-]?\s*(.{3,300})$", joined)
    if am and not meta["authors"]:
        raw = am.group(1)
        parts = re.split(r";|\band\b|,|\u00b7|\|", raw)
        meta["authors"] = [p.strip(" .") for p in parts if 2 <= len(p.strip(" .")) <= 80][:12]
    if not meta["authors"] and len(lines) >= 3:
        # PDF style: title line then author line(s) before abstract/affiliation markers
        for l in lines[1:6]:
            if re.match(r"^(abstract|summary|keywords?|1\.?\s+introduction|introduction)", l, re.I):
                break
            if re.search(r"@|university|institute|department|college|school|laborator", l, re.I):
                continue
            if 2 <= len(l) <= 220 and not re.search(r"doi|arxiv|http", l, re.I):
                parts = re.split(r",|\band\b|;", l)
                cands = [p.strip(" *0123456789") for p in parts if 2 <= len(p.strip(" *0123456789")) <= 70]
                if cands and len(cands) <= 15:
                    meta["authors"] = cands
                    break
    if not meta["year"]:
        ym = re.findall(r"(?:©|\(c\)|copyright\s*|published[^0-9]{0,20}|(?:19|20)\d{2}\s*[,;]?\s*(?:;|\n|$))", head, re.I)
        years = YEAR_RE.findall(head)
        if years:
            meta["year"] = years[0]
    if meta["doi"]:
        meta["doi"] = meta["doi"].strip()
    meta["authors"] = [norm_ws(a) for a in meta["authors"] if norm_ws(a)]
    return meta


def make_attribution(meta, filename):
    authors = meta.get("authors") or []
    author_str = "; ".join(authors[:6]) + (" et al." if len(authors) > 6 else "")
    parts = []
    if author_str:
        parts.append(author_str)
    if meta.get("year"):
        parts.append("(%s)" % meta["year"])
    if meta.get("title"):
        parts.append(meta["title"])
    if meta.get("doi"):
        parts.append("doi:" + meta["doi"])
    if not parts:
        parts.append("unattributed file: " + filename)
    return " ".join(parts)


def main():
    opts, _ = parse_args()
    input_dir = Path(opts.get("input", "/input"))
    work = ensure_dir(opts.get("work", "/app/work"))
    manifest = read_json(work / "input_manifest.json", {}) or {}
    materials = manifest.get("materials") or []
    db_paths = {d.get("abs_path") for d in manifest.get("db_candidates") or []}
    entries = []
    for m in materials:
        p = Path(m.get("abs_path") or (input_dir / m["path"]))
        if not p.exists() or str(p) in db_paths:
            continue
        text, route = extract_file(p)
        meta = guess_metadata(text) if text else {"title": "", "authors": [], "year": "",
                                                   "doi": "", "arxiv": ""}
        entries.append({
            "path": m["path"], "name": p.name, "ext": p.suffix.lower(),
            "size": p.stat().st_size, "sha256": sha256_file(p),
            "extraction_route": route, "text_chars": len(text),
            "text_head": norm_ws(text[:500]),
            "metadata": meta,
            "attribution": make_attribution(meta, p.name),
            "metadata_is_heuristic": True,
        })
    registry = {"case_id": manifest.get("case_id", "UNKNOWN"), "count": len(entries),
                "entries": entries,
                "note": "Heuristic attribution from file text; correct entries as needed but keep sha256. "
                        "Full text stays in the source files."}
    write_json(work / "source_registry.json", registry)
    print("SOURCES=%d" % len(entries))
    for e in entries:
        print("  %s | sha256=%s | doi=%s | route=%s | %s" % (
            e["path"], e["sha256"][:12], (e["metadata"].get("doi") or "-"),
            e["extraction_route"], e["attribution"][:110]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
