#!/usr/bin/env python3
"""Extract every source under /input into structured records + locatable text.

Usage:
    python3 scripts/extract_sources.py --input /input --work /app/work

Reads <work>/case_brief.json and writes:
  <work>/extracted/records.json       list of raw records with provenance
  <work>/extracted/documents.json     per-source blocks [bNNNN] for text/PDF/HTML
  <work>/extracted/source_inventory.json  full attribution (path, sha, bytes, kind)
  <work>/extracted/extraction_report.json counts + warnings + per-source summary

Record IDs are stable: S{source_index}-{seq:03d}. Raw field names are kept as
found (no renaming, no value rewrite) so field mapping stays auditable.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from common import (html_to_text, load_json, normalize_space, read_text_any, rel,
                    save_json, sha256_file)

FIELD_ALIASES = {
    "title": "title", "titles": "title", "article_title": "title", "题名": "title",
    "作者": "authors", "author": "authors", "authors": "authors", "creator": "authors",
    "year": "year", "pub_year": "year", "publication_year": "year", "年份": "year",
    "date": "date", "published": "date", "pub_date": "date",
    "doi": "doi", "DOI": "doi", "doi_url": "doi",
    "pmid": "pmid", "pmcid": "pmcid",
    "journal": "venue", "venue": "venue", "source": "venue", "container_title": "venue",
    "期刊": "venue",
    "abstract": "abstract", "摘要": "abstract",
    "url": "url", "link": "url", "href": "url",
}


# --------------------------------------------------------------------------- PDF
def builtin_pdf_text(data: bytes) -> list[str]:
    """Very small PDF text extractor for simple text PDFs (FlateDecode streams).

    Good enough for generated/simple PDFs. Complex PDFs should use pdftotext,
    PyMuPDF, pypdf or pdfplumber (probe_env lists what is available).
    """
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
        for tm in re.finditer(r"\((?:\\.|[^\\()])*\)\s*Tj|\[(?:[^\]]*)\]\s*TJ|ET|T\*|Td|TD", s):
            tok = tm.group(0)
            if tok in ("ET", "T*"):
                out.append("\n")
                continue
            if tok.endswith("Td") or tok.endswith("TD"):
                out.append(" ")
                continue
            parts = re.findall(r"\((?:\\.|[^\\()])*\)", tok)
            for p in parts:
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
            subprocess.run(["pdftotext", "-layout", str(path), str(tmp)],
                           check=True, capture_output=True, timeout=120)
            txt = tmp.read_text(encoding="utf-8", errors="replace")
            tmp.unlink(missing_ok=True)
            pages = txt.split("\f")
            return [p for p in pages if p.strip()], "pdftotext"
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
    pages = builtin_pdf_text(path.read_bytes())
    return pages, "builtin"


# ------------------------------------------------------------------- extraction
def html_table_records(html: str) -> tuple[list[dict], list[str]]:
    """Extract records from <table> rows (first row header) and key/value lists."""
    records, notes = [], []
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.S | re.I)
    if rows:
        parsed = []
        for r in rows:
            cells = re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", r, re.S | re.I)
            cells = [normalize_space(html_to_text(c)[0]) for c in cells]
            if any(cells):
                parsed.append(cells)
        if len(parsed) >= 2:
            header = [c or f"col{i+1}" for i, c in enumerate(parsed[0])]
            for row in parsed[1:]:
                rec = {}
                for i, h in enumerate(header):
                    rec[h] = row[i] if i < len(row) else ""
                if any(v for v in rec.values()):
                    records.append(rec)
    if not records:
        # definition-list / key: value fallback
        text, _ = html_to_text(html)
        cur = {}
        for m in re.finditer(r"^\s*([A-Za-z_\u4e00-\u9fff][\w \u4e00-\u9fff.-]{1,40})\s*[:：]\s*(.+)$",
                             text, re.M):
            k, v = normalize_space(m.group(1)), normalize_space(m.group(2))
            if re.search(r"(title|author|year|doi|journal|date|venue|source|url|publication)",
                         k, re.I):
                cur[k] = v
        if cur:
            records.append(cur)
            notes.append("html key/value heuristic")
    return records, notes


def parse_bib(text: str) -> list[dict]:
    records = []
    for m in re.finditer(r"@(\w+)\s*\{\s*([^,]+),(.*?)\n\}", text, re.S):
        body = m.group(3)
        rec = {"_entry_type": m.group(1), "_cite_key": m.group(2).strip()}
        for fm in re.finditer(r"(\w+)\s*=\s*\{((?:[^{}]|\{[^{}]*\})*)\}", body, re.S):
            rec[fm.group(1).lower()] = normalize_space(re.sub(r"[{}]", "", fm.group(2)))
        records.append(rec)
    return records


def parse_ris(text: str) -> list[dict]:
    records, cur = [], {}
    for line in text.splitlines():
        m = re.match(r"^([A-Z][A-Z0-9])\s{0,2}-\s?(.*)$", line)
        if not m:
            continue
        tag, val = m.group(1), m.group(2).strip()
        if tag == "TY":
            cur = {"_type": val}
        elif tag == "ER":
            if cur:
                records.append(cur)
            cur = {}
        else:
            cur.setdefault(tag, []).append(val)
    if cur:
        records.append(cur)
    return records


def text_records(text: str) -> list[dict]:
    """Pick up 'Field: value' lines from a plain-text source (multi-record aware)."""
    recs, cur = [], {}
    for line in text.splitlines():
        m = re.match(r"^\s*([A-Za-z_\u4e00-\u9fff][\w \u4e00-\u9fff.-]{1,40})\s*[:：]\s*(.*)$", line)
        if not m:
            continue
        key = normalize_space(m.group(1))
        if key.lower() not in FIELD_ALIASES and not re.search(
                r"(title|author|year|doi|journal|date|venue|url|abstract|pmid|source)", key, re.I):
            continue
        if key in cur and any(k.lower() in ("title", "doi") for k in cur):
            recs.append(cur)
            cur = {}
        cur[key] = normalize_space(m.group(2))
    if cur:
        recs.append(cur)
    return recs


def flatten_json_records(obj) -> list[dict]:
    if isinstance(obj, list):
        return [x for x in obj if isinstance(x, dict)]
    if isinstance(obj, dict):
        for k in ("records", "items", "results", "data", "entries", "papers", "publications",
                  "rows", "articles", "references"):
            v = obj.get(k)
            if isinstance(v, list):
                return [x for x in v if isinstance(x, dict)]
        # mapping of id -> record
        vals = [v for v in obj.values() if isinstance(v, dict)]
        if vals and len(vals) == len(obj):
            return vals
        return [obj]
    return []


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    inp, work = Path(a.input), Path(a.work)
    out = work / "extracted"
    out.mkdir(parents=True, exist_ok=True)
    brief = load_json(work / "case_brief.json")
    if not brief:
        raise SystemExit("ERROR: run discover_input.py first (case_brief.json missing)")

    records, documents, warnings, per_source = [], [], [], []
    for s in brief["sources"]:
        p = inp / s["path"]
        kind = s["kind"]
        sid = s["source_id"]
        recs: list[dict] = []
        blocks: list[str] = []
        doc_meta = {"source_id": sid, "path": s["path"], "kind": kind,
                    "sha256": sha256_file(p) if p.is_file() else "", "title": p.stem}
        route = "native"
        try:
            if kind == "json":
                data = load_json(p, default=None)
                if data is None:
                    raw = read_text_any(p)
                    data = json.loads(raw)
                recs = flatten_json_records(data)
            elif kind == "jsonl":
                for line in read_text_any(p).splitlines():
                    line = line.strip()
                    if line:
                        try:
                            v = json.loads(line)
                            if isinstance(v, dict):
                                recs.append(v)
                        except json.JSONDecodeError:
                            warnings.append(f"{sid}: bad jsonl line skipped")
            elif kind in ("csv", "tsv"):
                raw = read_text_any(p)
                sample = raw[:4096]
                delim = "\t" if (kind == "tsv" or sample.count("\t") > sample.count(",")) else ","
                rows = list(csv.reader(io.StringIO(raw), delimiter=delim))
                rows = [r for r in rows if any(c.strip() for c in r)]
                if rows:
                    header = [normalize_space(h) or f"col{i+1}" for i, h in enumerate(rows[0])]
                    for r in rows[1:]:
                        rec = {header[i]: (r[i] if i < len(r) else "") for i in range(len(header))}
                        recs.append(rec)
            elif kind == "html":
                html = read_text_any(p)
                recs, notes = html_table_records(html)
                warnings += [f"{sid}: {n}" for n in notes]
                text, links = html_to_text(html)
                doc_meta["links"] = links[:50]
                tm = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
                if tm:
                    doc_meta["title"] = normalize_space(html_to_text(tm.group(1))[0])
                blocks = text.split("\n\n")
            elif kind == "bib":
                recs = parse_bib(read_text_any(p))
            elif kind == "ris":
                recs = parse_ris(read_text_any(p))
            elif kind == "pdf":
                pages, route = extract_pdf(p)
                doc_meta["route"] = route
                for i, pg in enumerate(pages, 1):
                    blocks.append(f"[p.{i}] " + pg)
                recs = text_records("\n".join(pages))
                if not pages:
                    warnings.append(f"{sid}: PDF produced no text (scanned/encrypted?)")
            elif kind == "text":
                txt = read_text_any(p)
                blocks = txt.split("\n\n")
                recs = text_records(txt)
            elif kind == "yaml":
                txt = read_text_any(p)
                blocks = txt.split("\n\n")
            elif kind == "xlsx":
                try:
                    import openpyxl  # type: ignore
                    wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
                    for ws in wb.worksheets:
                        rows = list(ws.iter_rows(values_only=True))
                        rows = [r for r in rows if any(c is not None for c in r)]
                        if not rows:
                            continue
                        header = [str(h) if h is not None else f"col{i+1}" for i, h in enumerate(rows[0])]
                        for r in rows[1:]:
                            recs.append({header[i]: ("" if r[i] is None else str(r[i]))
                                         for i in range(len(header))})
                except Exception as exc:  # noqa: BLE001
                    warnings.append(f"{sid}: xlsx extraction failed ({exc})")
            else:
                warnings.append(f"{sid}: unsupported kind {kind}; treated as opaque attachment")
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"{sid}: extraction error: {exc}")

        # attach provenance + stable ids
        for i, rec in enumerate(recs, 1):
            rid = f"{sid}-{i:03d}"
            records.append({
                "record_id": rid, "source_id": sid, "source_path": s["path"],
                "source_sha256": s["sha256"], "source_locator": f"{s['path']}#record={i}",
                "raw": rec,
            })
        if blocks:
            documents.append({
                "source_id": sid, "path": s["path"], "kind": kind, "title": doc_meta["title"],
                "blocks": [{"block_id": f"b{i:04d}", "text": b} for i, b in enumerate(blocks, 1)],
                "meta": doc_meta,
            })
        per_source.append({
            "source_id": sid, "path": s["path"], "kind": kind, "records": len(recs),
            "document_blocks": len(blocks), "route": route, "sha256": s["sha256"],
            "bytes": s["bytes"], "title": doc_meta.get("title", p.stem),
        })

    inventory = []
    for s in brief["sources"]:
        ps = next((x for x in per_source if x["source_id"] == s["source_id"]), {})
        inventory.append({
            "source_id": s["source_id"], "path": s["path"], "kind": s["kind"],
            "bytes": s["bytes"], "sha256": s["sha256"], "attribution": Path(s["path"]).name,
            "title": ps.get("title", ""), "records_extracted": ps.get("records", 0),
            "text_blocks": ps.get("document_blocks", 0),
        })
    report = {
        "source_count": len(brief["sources"]),
        "record_count": len(records),
        "sources_with_records": sum(1 for x in per_source if x["records"]),
        "warnings": warnings,
        "per_source": per_source,
    }
    save_json(out / "records.json", records)
    save_json(out / "documents.json", documents)
    save_json(out / "source_inventory.json", inventory)
    save_json(out / "extraction_report.json", report)

    print("SOURCES:", len(brief["sources"]), "| RECORDS:", len(records),
          "| DOCUMENTS:", len(documents))
    for ps in per_source:
        print(f"  {ps['source_id']} kind={ps['kind']} records={ps['records']} "
              f"blocks={ps['document_blocks']} route={ps['route']}")
    for w in warnings:
        print("  WARN:", w)
    print("files:", out / "records.json", "+", out / "documents.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
