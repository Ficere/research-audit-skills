#!/usr/bin/env python3
"""Extract all source materials into block-anchored text for quote-verifiable plans.

Supported: PDF (pdftotext / PyMuPDF / pdfplumber / pypdf / pdfminer / stdlib
fallback), DOCX/DOC, HTML, PPTX (slide text + notes), TXT/MD/CSV/JSON.

Outputs in --work:
  sources.json    source metadata: id, file, title, pages, route, sections, warnings
  blocks.json     [{id: bNNNN, source_id, page, section, text}]
  materials.txt   readable text, one block per paragraph: "[b0001] (S01 p.2 §Results) ..."
  inventory.json  headings, figure/table mentions, numeric sentences, source map
  case.pretty.json  readable copy of case.json

Block ids are stable within one run and are the locators you must cite in
plan.json (`evidence[].block`, `evidence[].quote`). Quotes are checked verbatim
against the normalised block text by check_plan.py.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from skilllib import (  # noqa: E402
    extract_docx_paragraphs, extract_html_text, extract_pdf_pages, extract_pptx_text,
    make_blocks, norm_text, read_json, read_text, sha256_file, split_paragraphs,
    truncate, write_json,
)

SKIP_NAMES = {"case.json", "task.md", "config.json", "manifest.json", "resources.yaml",
              "output-contract.md", "example-input.json", "readme.md", "public-manifest.json"}
TEXT_EXT = {".txt", ".md", ".markdown", ".rst", ".csv", ".tsv", ".tex", ".bib", ".ris", ".yaml", ".yml", ".json"}
SKIP_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tif", ".tiff", ".svg", ".zip", ".tar", ".gz",
            ".xlsx", ".xls", ".pptx", ".potx", ".ppt", ".odp", ".mp4", ".wav", ".mp3", ".pyc"}

FIG_RE = re.compile(
    r"(?i)\b(?:fig(?:ure)?\.?\s*\d+[a-z]?(?:\.\d+)?|table\s*\d+[a-z]?|scheme\s*\d+[a-z]?)\b|"
    r"(?:图\s*\d+(?:\.\d+)?|表\s*\d+(?:\.\d+)?|附图\s*\d+)"
)
NUM_SENT_RE = re.compile(r"(?<!\w)[-+]?\d+(?:\.\d+)?\s*(?:%|％|pp|ms|s|min|h|°C|K|mg|kg|mL|μL|µm|nm|mm|cm|km|Hz|kHz|MHz|GHz|eV|mV|V|mA|dB|fold|倍|例|人|个|天)?")


def document_title(pages, fallback):
    for pg in pages[:1]:
        for line in (pg or "").splitlines():
            line = line.strip()
            if 8 <= len(line) <= 200:
                return line
    return fallback


def extract_file(path: Path, source_id: str):
    ext = path.suffix.lower()
    warnings = []
    if ext == ".pdf":
        pages, route, errors = extract_pdf_pages(path)
        if not pages:
            return [], {"parse_route": route, "parse_status": "failed", "warnings": errors or ["no text extracted"]}
        text_len = sum(len(p) for p in pages)
        status = "ok"
        if text_len < 200 * max(1, len(pages)) and len(pages) > 1:
            status = "low_quality"
            warnings.append("very little text per page: possibly a scanned PDF")
        blocks = make_blocks(pages, source_id)
        return blocks, {"parse_route": route, "parse_status": status, "page_count": len(pages),
                        "warnings": warnings, "title": document_title(pages, path.stem)}
    if ext in (".docx", ".doc"):
        items = extract_docx_paragraphs(path)
        # group paragraphs into pseudo-pages of ~40 items
        chunks = ["\n\n".join(t for t, _, _ in items[i:i + 40]) for i in range(0, len(items), 40)]
        blocks = make_blocks(chunks, source_id)
        # restore heading sections from style names
        return blocks, {"parse_route": "stdlib-zip-xml", "parse_status": "ok", "page_count": len(chunks),
                        "warnings": warnings, "title": path.stem}
    if ext in (".pptx", ".potx", ".ppt"):
        items = extract_pptx_text(path)
        chunks = [t for _, t in items]
        blocks = make_blocks(chunks, source_id, page_label="slide")
        return blocks, {"parse_route": "stdlib-zip-xml", "parse_status": "ok", "page_count": len(items),
                        "warnings": warnings, "title": path.stem}
    if ext in (".html", ".htm", ".xml"):
        txt = extract_html_text(path)
        blocks = make_blocks([txt], source_id)
        return blocks, {"parse_route": "html-parser", "parse_status": "ok", "page_count": 1,
                        "warnings": warnings, "title": path.stem}
    if ext in TEXT_EXT:
        txt = read_text(path)
        if ext == ".json":
            try:
                obj = json.loads(txt)
                txt = json.dumps(obj, ensure_ascii=False, indent=2)
            except Exception:
                pass
        pages = [txt]
        blocks = make_blocks(pages, source_id)
        return blocks, {"parse_route": "text", "parse_status": "ok", "page_count": 1,
                        "warnings": warnings, "title": path.stem}
    return [], {"parse_route": "unsupported", "parse_status": "failed", "warnings": ["unsupported extension"]}


def inventory(sources, blocks):
    by_src = {}
    for b in blocks:
        by_src.setdefault(b["source_id"], []).append(b)
    inv = {"sources": [], "figure_table_mentions": [], "numeric_blocks": [], "headings": []}
    for s in sources:
        bs = by_src.get(s["source_id"], [])
        secs = []
        for b in bs:
            if b.get("section") and b["section"] not in secs:
                secs.append(b["section"])
        inv["sources"].append({
            "source_id": s["source_id"], "file": s["file"], "title": s.get("title"),
            "page_count": s.get("page_count"), "blocks": len(bs),
            "chars": sum(len(b["text"]) for b in bs), "sections": secs,
            "parse_status": s.get("parse_status"),
        })
        for b in bs:
            t = norm_text(b["text"])
            for m in FIG_RE.finditer(t):
                inv["figure_table_mentions"].append({
                    "label": re.sub(r"\s+", " ", m.group(0)),
                    "block": b["id"], "source_id": b["source_id"], "page": b.get("page"),
                    "text": truncate(t, 180),
                })
            nums = NUM_SENT_RE.findall(t)
            if nums:
                inv["numeric_blocks"].append({
                    "block": b["id"], "source_id": b["source_id"], "page": b.get("page"),
                    "numbers": list(dict.fromkeys(nums))[:12], "text": truncate(t, 200),
                })
            if b.get("section") and b["text"].strip().lower().rstrip(".:：") == b["section"]:
                inv["headings"].append({
                    "block": b["id"], "source_id": b["source_id"],
                    "page": b.get("page"), "heading": t,
                })
    # de-duplicate mentions by (label, block)
    seen = set()
    dedup = []
    for m in inv["figure_table_mentions"]:
        k = (m["label"].lower(), m["block"])
        if k not in seen:
            seen.add(k)
            dedup.append(m)
    inv["figure_table_mentions"] = dedup[:200]
    inv["numeric_blocks"] = inv["numeric_blocks"][:150]
    return inv


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--include-meta", action="store_true", help="also treat case.json/task.md as sources")
    args = ap.parse_args()
    inp = Path(args.input)
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)

    files = []
    if inp.is_dir():
        files = sorted(p for p in inp.rglob("*") if p.is_file())
    elif inp.is_file():
        files = [inp]

    case_obj = read_json(inp / "case.json", {}) if inp.is_dir() else {}
    if case_obj:
        write_json(work / "case.pretty.json", case_obj)

    sources, blocks = [], []
    sid = 0
    for p in files:
        low = p.name.lower()
        ext = p.suffix.lower()
        if not args.include_meta and (low in SKIP_NAMES or ext == ".pptx" and False):
            continue
        if ext in (".pptx", ".potx", ".ppt"):
            # slide decks are template/starting-deck candidates, not source papers;
            # analyze_template.py extracts them. Only include if explicitly asked.
            continue
        if ext in SKIP_EXT:
            continue
        if low.startswith(".") or low in ("public-manifest.json",):
            continue
        sid += 1
        source_id = f"S{sid:02d}"
        blks, meta = extract_file(p, source_id)
        src = {"source_id": source_id, "file": str(p), "name": p.name, "bytes": p.stat().st_size,
               "sha256": sha256_file(p)[:16], **meta}
        if not blks:
            src["parse_status"] = meta.get("parse_status", "failed")
        sources.append(src)
        blocks.extend(blks)

    write_json(work / "sources.json", sources)
    write_json(work / "blocks.json", blocks)
    # readable materials
    lines = []
    for b in blocks:
        loc = f"{b['source_id']}" + (f" p.{b['page']}" if b.get("page") else "") + \
              (f" §{b['section']}" if b.get("section") else "")
        lines.append(f"[{b['id']}] ({loc})\n{b['text']}\n")
    (work / "materials.txt").write_text("\n".join(lines), encoding="utf-8")
    inv = inventory(sources, blocks)
    write_json(work / "inventory.json", inv)

    print("SOURCES:")
    for s in sources:
        print(f"  {s['source_id']} {s['name']} | route={s.get('parse_route')} status={s.get('parse_status')} "
              f"pages={s.get('page_count')} blocks={sum(1 for b in blocks if b['source_id'] == s['source_id'])}")
    print("BLOCKS:", len(blocks), "| MATERIALS:", work / "materials.txt")
    print("FIG/TABLE MENTIONS:", len(inv["figure_table_mentions"]), "| NUMERIC BLOCKS:", len(inv["numeric_blocks"]))
    if not blocks:
        print("WARNING: no source text extracted. Check PDF extractors (probe_env.py) or read files directly; "
              "do not invent content.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
