#!/usr/bin/env python3
"""Extract every source into locatable text blocks for exact-source evidence.

Usage:
    python3 scripts/extract_sources.py --input /input --work /app/work

Reads <work>/case_brief.json + extracted/records.json and writes:
  <work>/extracted/documents.json        per-source blocks (block_id, page, text)
  <work>/extracted/source_inventory.json attribution + extraction stats
  <work>/extracted/extraction_report.json warnings / routes / counts

Locators used by evidence: {"type": "block", "value": "b0003"} or
{"type": "page", "value": 2} (PDF). Quotes are checked verbatim against block text.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

from common import (html_to_text, load_json, normalize_space, read_text_any, save_json,
                    sha256_file)


# --------------------------------------------------------------------------- PDF
def builtin_pdf_text(data: bytes) -> list[str]:
    import zlib
    chunks = []
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", data, re.S):
        raw = m.group(1)
        try:
            raw = zlib.decompress(raw)
        except Exception:  # noqa: BLE001
            pass
        if b"Tj" not in raw and b"TJ" not in raw:
            continue
        chunks.append(raw)
    pages = []
    for raw in chunks:
        s = raw.decode("latin-1", errors="replace")
        out = []
        for tm in re.finditer(r"\((?:\\.|[^\\()])*\)\s*Tj|\[(?:[^\]]*)\]\s*TJ|ET|T\*", s):
            tok = tm.group(0)
            if tok in ("ET", "T*"):
                out.append("\n")
                continue
            for p in re.findall(r"\((?:\\.|[^\\()])*\)", tok):
                inner = p[1:-1]
                inner = re.sub(r"\\([nrtbf()\\])", lambda mm: {
                    "n": "\n", "r": "\r", "t": "\t", "b": "", "f": "",
                    "(": "(", ")": ")", "\\": "\\"}[mm.group(1)], inner)
                out.append(inner)
        text = "".join(out)
        if text.strip():
            pages.append(text)
    return pages


def extract_pdf(path: Path) -> tuple[list[str], str]:
    if shutil.which("pdftotext"):
        try:
            with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as tf:
                tmp = Path(tf.name)
            subprocess.run(["pdftotext", "-layout", str(path), str(tmp)], check=True,
                           capture_output=True, timeout=120)
            txt = tmp.read_text(encoding="utf-8", errors="replace")
            tmp.unlink(missing_ok=True)
            return [p for p in txt.split("\f") if p.strip()], "pdftotext"
        except Exception:  # noqa: BLE001
            pass
    for mod in ("fitz", "pypdf", "PyPDF2", "pdfplumber"):
        try:
            if mod == "fitz":
                import fitz  # type: ignore
                doc = fitz.open(str(path))
                return [p.get_text() for p in doc], "fitz"
            if mod in ("pypdf", "PyPDF2"):
                m = __import__(mod)
                reader = m.PdfReader(str(path))
                return [(pg.extract_text() or "") for pg in reader.pages], mod
            if mod == "pdfplumber":
                import pdfplumber  # type: ignore
                with pdfplumber.open(str(path)) as pdf:
                    return [(pg.extract_text() or "") for pg in pdf.pages], mod
        except Exception:  # noqa: BLE001
            continue
    return builtin_pdf_text(path.read_bytes()), "builtin"


def split_paragraphs(text: str) -> list[str]:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    parts = re.split(r"\n\s*\n", text)
    out = []
    for p in parts:
        p = p.strip()
        if p:
            out.append(p)
    if not out and text.strip():
        out = [text.strip()]
    return out


def docx_text(path: Path) -> str:
    try:
        with zipfile.ZipFile(path) as z:
            xml = z.read("word/document.xml").decode("utf-8", errors="replace")
        xml = re.sub(r"</w:p>", "\n\n", xml)
        xml = re.sub(r"<w:tab[^>]*/>", "\t", xml)
        xml = re.sub(r"<[^>]+>", "", xml)
        import html
        return html.unescape(xml)
    except Exception:  # noqa: BLE001
        return ""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    inp, work = Path(a.input), Path(a.work)
    brief = load_json(work / "case_brief.json")
    if not brief:
        raise SystemExit("ERROR: run read_case.py first")
    out = work / "extracted"
    out.mkdir(parents=True, exist_ok=True)

    docs, warnings, per_source = [], [], []
    for s in brief["sources"]:
        p = inp / s["path"]
        kind, route = s["kind"], "native"
        blocks: list[dict] = []
        meta: dict = {}
        title = s.get("title") or p.stem
        try:
            if kind == "pdf":
                pages, route = extract_pdf(p)
                for pi, page in enumerate(pages, 1):
                    for para in split_paragraphs(page):
                        blocks.append({"block_id": "", "page": pi, "text": para})
                meta["pages"] = len(pages)
                if not pages:
                    warnings.append(f"{s['source_id']}: PDF produced no text (scanned/encrypted)")
            elif kind == "html":
                html = read_text_any(p)
                tm = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
                if tm:
                    title = normalize_space(html_to_text(tm.group(1))[0])
                text, links = html_to_text(html)
                for para in split_paragraphs(text):
                    blocks.append({"block_id": "", "page": None, "text": para})
                meta["links"] = links[:50]
            elif kind == "text":
                text = read_text_any(p)
                heading = next((ln.strip("# ").strip() for ln in text.splitlines()
                                if ln.strip()), "")
                if heading:
                    title = heading[:160]
                for para in split_paragraphs(text):
                    blocks.append({"block_id": "", "page": None, "text": para})
            elif kind in ("json", "jsonl", "yaml"):
                text = read_text_any(p)
                for para in split_paragraphs(text):
                    blocks.append({"block_id": "", "page": None, "text": para})
            elif kind in ("csv", "tsv", "xml", "bib", "ris"):
                text = read_text_any(p)
                for para in split_paragraphs(text):
                    blocks.append({"block_id": "", "page": None, "text": para})
            elif kind == "docx":
                text = docx_text(p)
                for para in split_paragraphs(text):
                    blocks.append({"block_id": "", "page": None, "text": para})
            else:
                warnings.append(f"{s['source_id']}: unsupported kind {kind}; no text blocks")
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"{s['source_id']}: extraction error: {exc}")

        for i, b in enumerate(blocks, 1):
            b["block_id"] = f"b{i:04d}"
        meta["route"] = route
        docs.append({
            "source_id": s["source_id"], "path": s["path"], "kind": kind,
            "title": title, "sha256": s["sha256"], "bytes": s["bytes"],
            "page_count": meta.get("pages"), "blocks": blocks, "meta": meta,
            "chars": sum(len(b["text"]) for b in blocks),
        })
        per_source.append({"source_id": s["source_id"], "path": s["path"], "kind": kind,
                           "blocks": len(blocks), "chars": sum(len(b["text"]) for b in blocks),
                           "route": route, "title": title, "links": meta.get("links", [])})

    inv = []
    for s, ps in zip(brief["sources"], per_source):
        inv.append({"source_id": s["source_id"], "path": s["path"], "kind": s["kind"],
                    "bytes": s["bytes"], "sha256": s["sha256"], "title": ps["title"],
                    "blocks": ps["blocks"], "chars": ps["chars"], "route": ps["route"],
                    "records": [r["record_id"] for r in brief.get("records", [])
                                if r.get("source_id") == s["source_id"]]})
    save_json(out / "documents.json", docs)
    save_json(out / "source_inventory.json", inv)
    save_json(out / "extraction_report.json", {
        "source_count": len(docs), "record_count": len(brief.get("records", [])),
        "total_blocks": sum(len(d["blocks"]) for d in docs),
        "sources_with_text": sum(1 for d in docs if d["blocks"]),
        "warnings": warnings, "per_source": per_source,
    })
    print("SOURCES:", len(docs), "| BLOCKS:", sum(len(d["blocks"]) for d in docs),
          "| RECORDS:", len(brief.get("records", [])))
    for ps in per_source:
        print(f"  {ps['source_id']} kind={ps['kind']} blocks={ps['blocks']} chars={ps['chars']} "
              f"route={ps['route']}")
    for w in warnings:
        print("  WARN:", w)
    print("documents:", out / "documents.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
