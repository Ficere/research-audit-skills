#!/usr/bin/env python3
"""Step 1: extract all input materials into block-anchored text.

Usage: python3 extract_docs.py --input /input --work /app/work

Writes:
  work/materials.txt      -- every document split into [bNNNN] blocks (verbatim text)
  work/materials.json     -- block index (id, file, kind, chars)
  work/case.tables.txt    -- every list-of-dicts in case.json rendered row by row
  work/case.leaves.txt    -- every JSON leaf in case.json as path = value
  work/probe.json         -- available extraction routes

Text formats (txt/md/csv/tsv/json/yaml/tex/xml/html) are read directly.
PDF: pdftotext -> PyMuPDF (fitz) -> pdfplumber -> pypdf -> built-in uncompressed fallback.
DOCX: zip + word/document.xml. Other binary formats: reported in errors (use the runtime's
document tools, then save extracted text to work/ and note the route in run_notes.json).
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import zipfile
from pathlib import Path

from clib import load_json, now_iso, save_json, save_text, _s

TEXT_EXT = {".txt", ".md", ".markdown", ".rst", ".csv", ".tsv", ".json", ".jsonl", ".yaml", ".yml", ".tex", ".xml", ".html", ".htm", ".py", ".r"}
SKIP_NAMES = {"case.json"}


def blockify(text, file, kind, blocks, max_chars=6000):
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        return
    # split into paragraph-ish chunks, grouping to <= max_chars
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    if not paras:
        paras = [text]
    for para in paras:
        if len(para) > max_chars:
            for i in range(0, len(para), max_chars):
                blocks.append({"id": f"b{len(blocks) + 1:04d}", "file": file, "kind": kind, "text": para[i:i + max_chars]})
        else:
            blocks.append({"id": f"b{len(blocks) + 1:04d}", "file": file, "kind": kind, "text": para})


def pdf_text(path, probe):
    for exe in ("pdftotext",):
        if shutil.which(exe):
            try:
                out = subprocess.run([exe, "-layout", str(path), "-"], capture_output=True, text=True, timeout=120)
                if out.returncode == 0 and out.stdout.strip():
                    probe["pdf_route"] = "pdftotext"
                    return out.stdout
            except Exception as exc:  # noqa: BLE001
                probe.setdefault("pdf_errors", []).append(f"pdftotext: {exc}")
    try:
        import fitz  # type: ignore
        doc = fitz.open(str(path))
        txt = "\n\n".join(page.get_text() for page in doc)
        probe["pdf_route"] = "pymupdf"
        return txt
    except Exception as exc:  # noqa: BLE001
        probe.setdefault("pdf_errors", []).append(f"pymupdf: {exc}")
    try:
        import pdfplumber  # type: ignore
        with pdfplumber.open(str(path)) as pdf:
            txt = "\n\n".join((p.extract_text() or "") for p in pdf.pages)
        probe["pdf_route"] = "pdfplumber"
        return txt
    except Exception as exc:  # noqa: BLE001
        probe.setdefault("pdf_errors", []).append(f"pdfplumber: {exc}")
    try:
        from pypdf import PdfReader  # type: ignore
        reader = PdfReader(str(path))
        txt = "\n\n".join((p.extract_text() or "") for p in reader.pages)
        probe["pdf_route"] = "pypdf"
        return txt
    except Exception as exc:  # noqa: BLE001
        probe.setdefault("pdf_errors", []).append(f"pypdf: {exc}")
    # built-in fallback: uncompressed text streams only
    try:
        raw = path.read_bytes()
        chunks = []
        for m in re.finditer(rb"\((?:\\.|[^\\()])*\)", raw):
            s = m.group(0)[1:-1].decode("latin-1", errors="ignore")
            if len(s) > 3:
                chunks.append(s)
        if chunks:
            probe["pdf_route"] = "builtin_uncompressed_fallback"
            return " ".join(chunks)
    except Exception as exc:  # noqa: BLE001
        probe.setdefault("pdf_errors", []).append(f"builtin: {exc}")
    probe["pdf_route"] = "none"
    return ""


def docx_text(path):
    try:
        with zipfile.ZipFile(path) as z:
            xml = z.read("word/document.xml").decode("utf-8", errors="replace")
        paras = re.findall(r"<w:p[ >].*?</w:p>", xml, flags=re.S)
        out = []
        for p in paras:
            texts = re.findall(r"<w:t[^>]*>(.*?)</w:t>", p, flags=re.S)
            line = "".join(texts)
            line = (line.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"'))
            if line.strip():
                out.append(line)
        return "\n\n".join(out)
    except Exception:  # noqa: BLE001
        return ""


def html_text(text):
    text = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", text)
    text = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>|</tr>", "\n", text)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"[ \t]+", " ", text)


def build_case_views(case):
    tables, leaves = [], []

    def walk(obj, path):
        if isinstance(obj, dict):
            for k, v in obj.items():
                walk(v, f"{path}.{k}" if path else str(k))
        elif isinstance(obj, list):
            if obj and all(isinstance(x, dict) for x in obj):
                cols = []
                for x in obj:
                    for k in x:
                        if k not in cols:
                            cols.append(k)
                tables.append((path, cols, obj))
            for i, v in enumerate(obj):
                walk(v, f"{path}[{i}]")
        else:
            val = _s(obj)
            if len(val) > 1200:
                val = val[:1200] + " …[truncated]"
            leaves.append((path, val))

    walk(case, "case.json")
    tlines = []
    for path, cols, rows in tables:
        tlines.append(f"### {path}  ({len(rows)} rows)")
        tlines.append("\t".join(cols))
        for r in rows:
            tlines.append("\t".join(_s(r.get(c)).replace("\n", " ").replace("\t", " ")[:300] for c in cols))
        tlines.append("")
    llines = [f"{p} = {v}" for p, v in leaves]
    return "\n".join(tlines), "\n".join(llines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    inp, work = Path(args.input), Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    probe = {"generated_at": now_iso(), "pdf_route": "not_needed", "pdf_errors": [], "files": [], "errors": []}
    blocks = []

    case_path = None
    for p in sorted(inp.rglob("*")):
        if p.is_file() and p.name.lower() == "case.json" and case_path is None:
            case_path = p
    if case_path:
        case = load_json(case_path)
        tables_txt, leaves_txt = build_case_views(case)
        save_text(work / "case.tables.txt", tables_txt + "\n")
        save_text(work / "case.leaves.txt", leaves_txt + "\n")
        probe["case_tables_chars"] = len(tables_txt)
        probe["case_leaves_chars"] = len(leaves_txt)

    for p in sorted(inp.rglob("*")):
        if not p.is_file() or ".git" in p.parts:
            continue
        rel = str(p.relative_to(inp))
        ext = p.suffix.lower()
        if p.name.lower() in SKIP_NAMES:
            continue
        if ext in TEXT_EXT:
            try:
                text = p.read_text(encoding="utf-8", errors="replace")
            except Exception as exc:  # noqa: BLE001
                probe["errors"].append(f"{rel}: {exc}")
                continue
            if ext in (".html", ".htm", ".xml"):
                text = html_text(text)
            blockify(text, rel, "text", blocks)
            probe["files"].append({"path": rel, "kind": "text", "chars": len(text)})
        elif ext == ".pdf":
            text = pdf_text(p, probe)
            if text.strip():
                blockify(text, rel, "pdf", blocks)
                probe["files"].append({"path": rel, "kind": "pdf", "chars": len(text)})
            else:
                probe["errors"].append(f"{rel}: PDF text extraction returned empty (route={probe.get('pdf_route')}); use runtime PDF tools and save text manually")
        elif ext == ".docx":
            text = docx_text(p)
            if text.strip():
                blockify(text, rel, "docx", blocks)
                probe["files"].append({"path": rel, "kind": "docx", "chars": len(text)})
            else:
                probe["errors"].append(f"{rel}: DOCX text extraction failed; use runtime document tools")
        else:
            probe["files"].append({"path": rel, "kind": "binary_or_other", "chars": 0})
            if ext in (".xlsx", ".xls", ".pptx", ".odt", ".ods"):
                probe["errors"].append(f"{rel}: binary office format not parsed here; convert via runtime tools to CSV/text and re-run or save text to work/")

    mlines = []
    for b in blocks:
        mlines.append(f"[{b['id']}] {b['file']} ({b['kind']})")
        mlines.append(b["text"])
        mlines.append("")
    save_text(work / "materials.txt", "\n".join(mlines) + "\n")
    save_json(work / "materials.json", {"generated_at": now_iso(), "block_count": len(blocks),
                                        "blocks": [{"id": b["id"], "file": b["file"], "kind": b["kind"], "chars": len(b["text"])} for b in blocks],
                                        "files": probe["files"], "errors": probe["errors"]})
    save_json(work / "probe.json", probe)

    print(f"PROBE: pdf_route={probe.get('pdf_route')} files={len(probe['files'])}")
    print(f"MATERIAL_BLOCKS: {len(blocks)}")
    for f in probe["files"]:
        print(f"  - {f['path']}: {f['kind']} ({f['chars']} chars)")
    for e in probe["errors"]:
        print(f"WARN: {e}")
    print(f"WROTE: {work}/materials.txt materials.json case.tables.txt case.leaves.txt probe.json")


if __name__ == "__main__":
    main()
