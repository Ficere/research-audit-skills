#!/usr/bin/env python3
"""extract_sources.py -- inventory /input files and extract locate-able text.

Every input file (txt/md/json/jsonl/csv/tsv/yaml/html/pdf/docx) is read into
small blocks with stable locators ``<file>#bNNNN``. Records are linked to the
files that actually talk about them (filename / DOI / arXiv id / title /
author+year match), so evidence quotes can be checked against the real source
instead of being invented.

Usage:
    python3 extract_sources.py --input /input --work /app/work

Writes work/source_text.json and work/source_inventory.md.
"""
from __future__ import annotations

import argparse
import html as htmlmod
import json
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import litlib as L  # noqa: E402

MAX_FILE_BYTES = 20_000_000
BIN_SKIP = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff", ".zip", ".gz", ".tar", ".xlsx", ".xls", ".pptx", ".doc", ".exe", ".bin", ".npy", ".npz", ".parquet"}


def _strip_html(s):
    s = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", s)
    s = re.sub(r"(?s)<[^>]+>", "\n", s)
    return htmlmod.unescape(s)


def _pdf_text(path: Path):
    """Try several routes; return (text, route) or (None, reason)."""
    routes = []
    exe = shutil.which("pdftotext")
    if exe:
        try:
            r = subprocess.run([exe, "-layout", str(path), "-"], capture_output=True, timeout=60)
            if r.returncode == 0 and r.stdout.strip():
                return r.stdout.decode("utf-8", "replace"), "pdftotext"
            routes.append("pdftotext:rc=%s" % r.returncode)
        except Exception as exc:
            routes.append("pdftotext:%s" % exc)
    for mod in ("fitz", "pdfplumber", "pypdf", "PyPDF2"):
        try:
            if mod == "fitz":
                import fitz  # type: ignore
                doc = fitz.open(str(path))
                txt = "\n".join(page.get_text() for page in doc)
            elif mod == "pdfplumber":
                import pdfplumber  # type: ignore
                with pdfplumber.open(str(path)) as pdf:
                    txt = "\n".join((p.extract_text() or "") for p in pdf.pages)
            elif mod == "pypdf":
                from pypdf import PdfReader  # type: ignore
                txt = "\n".join((p.extract_text() or "") for p in PdfReader(str(path)).pages)
            else:
                from PyPDF2 import PdfReader  # type: ignore
                txt = "\n".join((p.extract_text() or "") for p in PdfReader(str(path)).pages)
            if txt.strip():
                return txt, mod
            routes.append("%s:empty" % mod)
        except Exception as exc:
            routes.append("%s:%s" % (mod, str(exc)[:60]))
    return None, "; ".join(routes) or "no pdf extractor"


def _docx_text(path: Path):
    try:
        with zipfile.ZipFile(path) as z:
            xml = z.read("word/document.xml").decode("utf-8", "replace")
        xml = re.sub(r"(?s)</w:p>", "\n", xml)
        return _strip_html(xml), "docx-xml"
    except Exception as exc:
        return None, "docx:%s" % exc


def extract_file(path: Path, input_dir: Path):
    """Return (kind, text, route_or_error)."""
    suffix = path.suffix.lower()
    rel = str(path.relative_to(input_dir))
    try:
        if path.stat().st_size > MAX_FILE_BYTES:
            return "oversize", None, "file larger than %d bytes" % MAX_FILE_BYTES
    except Exception:
        pass
    if suffix in BIN_SKIP:
        return "binary", None, "binary file not text-extracted"
    try:
        if suffix == ".pdf":
            txt, route = _pdf_text(path)
            return "pdf", txt, route
        if suffix == ".docx":
            txt, route = _docx_text(path)
            return "docx", txt, route
        if suffix == ".json":
            try:
                obj = L.read_json(path)
                txt = json.dumps(obj, ensure_ascii=False, indent=2)
            except Exception:
                txt = path.read_text(encoding="utf-8", errors="replace")
            return "json", txt, "json"
        if suffix == ".jsonl":
            return "jsonl", path.read_text(encoding="utf-8", errors="replace"), "jsonl"
        if suffix in (".csv", ".tsv"):
            raw = path.read_text(encoding="utf-8-sig", errors="replace")
            if suffix == ".tsv":
                raw = raw.replace("\t", " | ")
            return "table", raw, "csv"
        if suffix in (".txt", ".md", ".rst", ".tex", ".yaml", ".yml", ".xml", ".bib", ".ris"):
            txt = path.read_text(encoding="utf-8", errors="replace")
            if suffix == ".html":
                txt = _strip_html(txt)
            return suffix.lstrip("."), txt, "text"
        if suffix in (".html", ".htm"):
            return "html", _strip_html(path.read_text(encoding="utf-8", errors="replace")), "html"
        # unknown text-ish file: try utf-8
        data = path.read_bytes()
        if b"\x00" in data[:2000]:
            return "binary", None, "binary content"
        return "text", data.decode("utf-8", "replace"), "utf-8"
    except Exception as exc:
        return "error", None, str(exc)[:200]


def chunk_text(text, target=700, max_chars=1600):
    """Split on paragraph boundaries, then on sentence/line boundaries."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    if not paras:
        paras = [text.strip()] if text.strip() else []
    blocks = []
    for p in paras:
        if len(p) <= max_chars:
            blocks.append(p)
            continue
        # split long paragraph into sentences first, then hard split
        buf = ""
        for sent in re.split(r"(?<=[.!?。！？；;])\s+", p):
            if len(buf) + len(sent) + 1 <= target:
                buf = (buf + " " + sent).strip()
            else:
                if buf:
                    blocks.append(buf)
                buf = sent
                while len(buf) > max_chars:
                    blocks.append(buf[:max_chars])
                    buf = buf[max_chars:]
        if buf:
            blocks.append(buf)
    # merge tiny consecutive blocks
    merged = []
    for b in blocks:
        if merged and len(merged[-1]) + len(b) < 120:
            merged[-1] = merged[-1] + "\n" + b
        else:
            merged.append(b)
    return merged


def _title_tokens(title):
    toks = re.findall(r"[A-Za-z]{4,}|[\u4e00-\u9fff]{2,}", L.norm_text(title).lower())
    stop = {"this", "that", "with", "from", "using", "based", "study", "review", "analysis", "approach", "method", "effect", "effects", "evidence", "between", "among", "their", "have", "been", "were", "what", "when", "which", "into", "over", "under", "more", "than", "also", "such"}
    toks = [t for t in toks if t not in stop]
    return toks


def link_records(records, files_blocks, input_dir):
    """Map record_id -> list of block ids in non-case source files."""
    links = {}
    for r in records:
        cand = []
        rec_id = r["record_id"]
        hay_tokens = set()
        for t in (r.get("title", ""), r.get("abstract", "")):
            hay_tokens.update(_title_tokens(t)[:30])
        # 1) explicit fulltext_path / file field
        fp = (r.get("fulltext_path") or "").strip()
        if fp:
            norm_fp = fp.replace("\\", "/")
            for f in files_blocks:
                if f["path"] == norm_fp or f["path"].endswith("/" + norm_fp) or norm_fp.endswith("/" + f["path"]):
                    cand.append((f["path"], "fulltext_path", 1.0))
        for f in files_blocks:
            path_l = f["path"].lower()
            if f["kind"] in ("md", "txt", "json", "jsonl", "csv", "tsv", "html") and path_l in ("case.json", "task.md"):
                continue
            first = " ".join(b["text"] for b in f["blocks"][:3])
            first_norm = L.norm_text(first).lower()
            reasons = []
            score = 0.0
            if r.get("doi") and r["doi"].lower() in first_norm:
                reasons.append("doi"); score = 1.0
            if r.get("ids", {}).get("arxiv") and r["ids"]["arxiv"].lower() in first_norm:
                reasons.append("arxiv"); score = max(score, 0.98)
            if r.get("ids", {}).get("pmid") and r["ids"]["pmid"].lower() in first_norm:
                reasons.append("pmid"); score = max(score, 0.95)
            if rec_id.lower() in path_l or rec_id.lower() in first_norm:
                reasons.append("record_id"); score = max(score, 0.9)
            # title match in filename or text
            nt = L.norm_key(r.get("title", ""))
            if len(nt) >= 12:
                if nt in L.norm_key(f["path"]) or nt in L.norm_key(first):
                    reasons.append("title"); score = max(score, 0.85)
            if not reasons:
                toks = _title_tokens(r.get("title", ""))
                if len(toks) >= 3:
                    name_norm = L.norm_key(f["path"])
                    hit = sum(1 for t in toks[:6] if L.norm_key(t) in name_norm)
                    if hit >= 3:
                        reasons.append("title_tokens_filename"); score = max(score, 0.7)
                    else:
                        hit2 = sum(1 for t in toks[:8] if t in first_norm)
                        if hit2 >= max(4, len(toks[:8]) * 0.7):
                            reasons.append("title_tokens_text"); score = max(score, 0.6)
            if reasons:
                cand.append((f["path"], ",".join(reasons), score))
        # prefer strong links; keep at most 3 files
        cand.sort(key=lambda x: -x[2])
        seen = set()
        rid_links = []
        for path, reason, sc in cand:
            if path in seen:
                continue
            seen.add(path)
            f = next(x for x in files_blocks if x["path"] == path)
            rid_links.append({
                "file": path,
                "reason": reason,
                "score": sc,
                "block_ids": [b["block_id"] for b in f["blocks"]][:200],
            })
            if len(rid_links) >= 3:
                break
        links[rec_id] = rid_links
    return links


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    input_dir = Path(args.input)
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    records = L.read_json(work / "records.json")

    files_blocks = []
    inventory = []
    for p in sorted(input_dir.rglob("*")):
        if not p.is_file():
            continue
        rel = str(p.relative_to(input_dir))
        if rel.startswith(".") or "/." in rel:
            continue
        kind, text, route = extract_file(p, input_dir)
        entry = {"path": rel, "kind": kind, "bytes": p.stat().st_size, "sha256": L.sha256_file(p), "route": route, "blocks": []}
        if text:
            for i, b in enumerate(chunk_text(text)):
                entry["blocks"].append({"block_id": f"{rel}#b{i+1:04d}", "text": b})
        entry["n_blocks"] = len(entry["blocks"])
        files_blocks.append(entry)
        inventory.append({"path": rel, "kind": kind, "bytes": entry["bytes"], "sha256": entry["sha256"], "n_blocks": entry["n_blocks"], "route": route})

    links = link_records(records, files_blocks, input_dir)
    blocks = []
    for f in files_blocks:
        for b in f["blocks"]:
            blocks.append({"block_id": b["block_id"], "file": f["path"], "text": b["text"]})

    out = {
        "schema_version": 1,
        "files": inventory,
        "blocks": blocks,
        "record_links": links,
        "n_blocks": len(blocks),
        "pdf_route": next((f["route"] for f in files_blocks if f["kind"] == "pdf"), ""),
    }
    L.write_json(work / "source_text.json", out)

    lines = ["# Source inventory", "", "| file | kind | bytes | blocks | route | linked records |", "|---|---|---:|---:|---|---|"]
    rid_by_file = {}
    for rid, lst in links.items():
        for l in lst:
            rid_by_file.setdefault(l["file"], []).append(rid)
    for item in inventory:
        lines.append("| `{}` | {} | {} | {} | {} | {} |".format(
            item["path"], item["kind"], item["bytes"], item["n_blocks"], L.truncate(item["route"], 50),
            ", ".join(rid_by_file.get(item["path"], [])[:8]) or "-"))
    L.write_text(work / "source_inventory.md", "\n".join(lines) + "\n")

    print(json.dumps({
        "files": len(inventory),
        "blocks": len(blocks),
        "pdf_route": out["pdf_route"],
        "linked_records": sum(1 for v in links.values() if v),
        "records_without_source": [rid for rid, v in links.items() if not v],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
