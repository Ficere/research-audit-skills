#!/usr/bin/env python3
"""Build a source-linked chunk index from the library inventory.

Each chunk: chunk_id, doc_id, logical_id, file, version, version_status,
locator (file#bNNNN or file#pN), text. Unreadable/extraction-failed documents
are listed in skipped with reasons (never silently dropped).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from libqa import chunk_text, extract_text, now_iso, read_json, write_json  # noqa: E402

MAX_CHARS = 1500


def chunks_for(doc, text):
    out = []
    rel = doc["path"]
    ext = doc["ext"]
    if ext == ".pdf":
        pages = text.split("\f")
        for i, pg in enumerate(pages, 1):
            pg = pg.strip()
            if not pg:
                continue
            for k, blk in enumerate(chunk_text(pg, MAX_CHARS), 1):
                out.append({"file": rel, "page": i, "block": f"p{i}" if k == 1 else f"p{i}-{k}",
                            "locator": f"{rel}#p{i}" if k == 1 else f"{rel}#p{i}-{k}",
                            "text": blk})
        return out
    blocks = chunk_text(text, MAX_CHARS)
    for i, blk in enumerate(blocks, 1):
        out.append({"file": rel, "page": None, "block": f"b{i:04d}",
                    "locator": f"{rel}#b{i:04d}", "text": blk})
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    root, work = Path(a.input), Path(a.work)
    inv = read_json(work / "library_inventory.json", {}) or {}
    docs = inv.get("docs", [])
    chunks, skipped, indexed_docs = [], [], []
    n = 0
    for d in docs:
        if d["kind"] not in ("document", "version_notes"):
            continue
        rel = d["path"]
        if not d.get("readable"):
            skipped.append({"path": rel, "doc_id": d["doc_id"], "reason": d.get("access_reason") or "unreadable"})
            continue
        if d.get("extraction", {}).get("error"):
            skipped.append({"path": rel, "doc_id": d["doc_id"], "reason": d["extraction"]["error"]})
            continue
        text, route, err = extract_text(root / rel)
        if text is None or err:
            skipped.append({"path": rel, "doc_id": d["doc_id"], "reason": err or "empty extraction"})
            continue
        if not text.strip():
            skipped.append({"path": rel, "doc_id": d["doc_id"], "reason": "empty text"})
            continue
        for c in chunks_for(d, text):
            n += 1
            chunks.append({
                "chunk_id": f"C{n:04d}", "doc_id": d["doc_id"], "logical_id": d["logical_id"],
                "file": rel, "title": d["title"], "kind": d["kind"],
                "version": d["version"], "version_status": d["version_status"],
                "aliases": d.get("aliases", []), "duplicate_of": d.get("duplicate_of"),
                "page": c["page"], "block": c["block"], "locator": c["locator"],
                "text": c["text"], "chars": len(c["text"]),
            })
        indexed_docs.append({"doc_id": d["doc_id"], "file": rel, "title": d["title"],
                             "version": d["version"], "version_status": d["version_status"],
                             "extraction_route": route, "chunks": sum(1 for x in chunks if x["doc_id"] == d["doc_id"])})
    index = {
        "generated_at": now_iso(), "case_id": inv.get("case_id"),
        "chunks": chunks, "docs_indexed": indexed_docs, "skipped": skipped,
        "stats": {"chunks": len(chunks), "docs_indexed": len(indexed_docs),
                  "docs_skipped": len(skipped),
                  "version_status_counts": {s: sum(1 for c in chunks if c["version_status"] == s)
                                            for s in sorted({c["version_status"] for c in chunks})}},
    }
    write_json(work / "index.json", index)
    print("INDEX " + json.dumps({"stats": index["stats"],
                                 "skipped": skipped,
                                 "docs": [(x["file"], x["version"], x["version_status"], x["chunks"])
                                          for x in indexed_docs]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
