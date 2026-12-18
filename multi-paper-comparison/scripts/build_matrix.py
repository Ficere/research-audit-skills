#!/usr/bin/env python3
"""Build the common-field comparison matrix from work/extractions.json + corpus.json.

Usage: python3 build_matrix.py --work /app/work

extractions.json shapes (any one):
  {"documents": [{"source_document_id": "D1", "fields": {"metric": {cell}, ...}}]}
  {"documents": [{"source_document_id": "D1", "cells": {...}}]}
  {"extractions": [{"source_document_id": "D1", "field": "metric", {cell fields...}}]}
cell = {value, unit?, status: reported|not_reported|unclear|not_applicable,
        paragraph_id?, quote?, note?}

Every cell is checked against the corpus at build time:
  * source_document_id exists; paragraph_id exists in that document
  * reported/unclear require a verbatim quote from that paragraph (ellipsis-split parts allowed)
  * not_reported/not_applicable require a note/reason and must not carry a value of 0
  * placeholder text (TODO/TBD/待补充) is rejected
Missing (document, field) pairs are emitted with status "missing" and recorded as errors.

Writes matrix.json, matrix.csv, matrix_errors (inside matrix.json). Exit code 0 even when
errors exist so the agent can inspect them; validate_outputs.py blocks on any error.
"""
from __future__ import annotations

import argparse
import csv
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from skillkit import norm_ws, now_iso, read_json, squash, write_json  # noqa: E402

STATUSES = {"reported", "not_reported", "unclear", "not_applicable", "missing"}
PLACEHOLDER = ("todo", "tbd", "fixme", "待补充", "待填", "xxx", "lorem")


def is_placeholder(s: str) -> bool:
    low = (s or "").lower()
    return any(p in low for p in PLACEHOLDER)


def quote_match(quote: str, text: str) -> bool:
    if not isinstance(quote, str) or not norm_ws(quote):
        return False
    q, t = norm_ws(quote), norm_ws(text)
    if q in t:
        return True
    if squash(quote) and squash(quote) in squash(text):
        return True
    parts = [p for p in __import__("re").split(r"\.\.\.|…|\[\s*\.\.\.\s*\]", quote) if squash(p)]
    return bool(parts) and all(squash(p) in squash(text) for p in parts)


def normalize_extractions(data):
    """Return dict (doc_id, field) -> cell dict, plus shape notes."""
    cells = {}
    if isinstance(data, dict):
        docs = data.get("documents") or data.get("matrix") or []
        if isinstance(docs, list):
            for d in docs:
                if not isinstance(d, dict):
                    continue
                did = d.get("source_document_id") or d.get("doc_id") or d.get("document_id") or d.get("id")
                fields = d.get("fields") or d.get("cells") or {}
                if isinstance(fields, list):
                    fields = {f.get("field"): f for f in fields if isinstance(f, dict)}
                if isinstance(fields, dict):
                    for fname, cell in fields.items():
                        c = dict(cell) if isinstance(cell, dict) else {"value": cell}
                        cells[(str(did), str(fname))] = c
        extra = data.get("extractions") or data.get("rows") or []
        if isinstance(extra, list):
            for e in extra:
                if not isinstance(e, dict):
                    continue
                did = e.get("source_document_id") or e.get("doc_id") or e.get("document_id") or e.get("id")
                fname = e.get("field") or e.get("name") or e.get("column")
                if did and fname:
                    c = {k: v for k, v in e.items() if k not in ("source_document_id", "doc_id", "document_id", "id", "field", "name", "column")}
                    cells[(str(did), str(fname))] = c
        # field-keyed nested: {"documents": {"D1": {"metric": {...}}}}
        if isinstance(data.get("documents"), dict):
            for did, fields in data["documents"].items():
                if isinstance(fields, dict):
                    for fname, cell in fields.items():
                        c = dict(cell) if isinstance(cell, dict) else {"value": cell}
                        cells.setdefault((str(did), str(fname)), c)
    elif isinstance(data, list):
        for e in data:
            if not isinstance(e, dict):
                continue
            did = e.get("source_document_id") or e.get("doc_id") or e.get("document_id")
            fname = e.get("field")
            if did and fname:
                cells[(str(did), str(fname))] = {k: v for k, v in e.items() if k not in ("source_document_id", "doc_id", "document_id", "field")}
    return cells


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    work = Path(args.work)
    corpus = read_json(work / "corpus.json", default=None)
    wo = read_json(work / "workorder_summary.json", default=None)
    if not corpus or not wo:
        print("ERROR: corpus.json / workorder_summary.json missing; run corpus_extract.py first")
        return 1
    docs = {d["source_document_id"]: d for d in corpus.get("documents", [])}
    fields = [f["name"] for f in wo.get("fields", [])]
    dimensions = wo.get("dimensions", [])
    raw = read_json(work / "extractions.json", default=None)
    if raw is None:
        print("ERROR: work/extractions.json missing (agent must write it from corpus.txt)")
        raw = {}
    cells_in = normalize_extractions(raw)

    errors = []
    warnings = []
    for (did, fname) in cells_in:
        if did not in docs:
            errors.append(f"cell ({did}, {fname}): source_document_id not in corpus {list(docs)}")
        if fname not in fields:
            errors.append(f"cell ({did}, {fname}): field not in workorder fields {fields}")

    rows = []
    counts = {"reported": 0, "not_reported": 0, "unclear": 0, "not_applicable": 0, "missing": 0}
    for d in corpus.get("documents", []):
        did = d["source_document_id"]
        paras = {p["paragraph_id"]: p["text"] for p in d.get("paragraphs", [])}
        for fname in fields:
            if d.get("status") == "file_not_supplied":
                cell = {"value": None, "unit": None, "status": "not_reported", "paragraph_id": None,
                        "quote": None, "note": "document file not supplied in /input", "anchor": None}
                counts["not_reported"] += 1
                rows.append({"source_document_id": did, "field": fname, **cell})
                continue
            c = cells_in.get((did, fname))
            if c is None:
                errors.append(f"missing cell ({did}, {fname}): every document x field pair needs a status (reported/not_reported/unclear/not_applicable)")
                counts["missing"] += 1
                rows.append({"source_document_id": did, "field": fname, "value": None, "unit": None, "status": "missing",
                             "paragraph_id": None, "quote": None, "note": "", "anchor": None})
                continue
            status = str(c.get("status") or "").strip().lower()
            if status not in STATUSES:
                errors.append(f"cell ({did}, {fname}): status {c.get('status')!r} not in {sorted(STATUSES - {'missing'})}")
                status = "missing"
            value = c.get("value")
            if isinstance(value, str):
                value = value.strip()
                if value == "" and status == "reported":
                    errors.append(f"cell ({did}, {fname}): reported with empty value")
            unit = c.get("unit")
            pid = c.get("paragraph_id") or c.get("paragraph") or c.get("pid")
            quote = c.get("quote") or c.get("evidence") or c.get("basis")
            note = c.get("note") or c.get("reason") or ""
            if isinstance(pid, int):
                pid = f"p{pid:03d}" if f"p{pid:03d}" in paras else str(pid)
            anchor = f"{did}#{pid}" if pid else None
            # text validations
            if status == "reported":
                if value is None or value == "":
                    errors.append(f"cell ({did}, {fname}): reported requires a non-empty value")
                if not pid:
                    errors.append(f"cell ({did}, {fname}): reported requires paragraph_id")
                elif pid not in paras:
                    errors.append(f"cell ({did}, {fname}): paragraph_id {pid!r} not in {did} paragraphs {list(paras)[:8]}")
                else:
                    if not quote:
                        errors.append(f"cell ({did}, {fname}): reported requires a verbatim quote from {did}#{pid}")
                    elif not quote_match(str(quote), paras[pid]):
                        errors.append(f"cell ({did}, {fname}): quote not found in {did}#{pid}: {norm_ws(str(quote))[:90]!r}")
                if isinstance(value, (int, float)) and value is None:
                    errors.append(f"cell ({did}, {fname}): reported numeric value is null")
            elif status == "unclear":
                if not pid or pid not in paras:
                    errors.append(f"cell ({did}, {fname}): unclear requires a valid paragraph_id")
                elif not quote or not quote_match(str(quote), paras[pid]):
                    errors.append(f"cell ({did}, {fname}): unclear requires a verbatim quote from {did}#{pid}")
                if not str(note).strip():
                    warnings.append(f"cell ({did}, {fname}): unclear without note (recommended: explain what is ambiguous)")
            elif status == "not_reported":
                if not str(note).strip():
                    errors.append(f"cell ({did}, {fname}): not_reported requires a note (where it was searched / why absent)")
                if value in (0, "0", 0.0):
                    errors.append(f"cell ({did}, {fname}): unreported value recorded as 0 (use value=null + status not_reported)")
                if pid and pid not in paras:
                    errors.append(f"cell ({did}, {fname}): paragraph_id {pid!r} not in {did}")
                if pid and quote and pid in paras and not quote_match(str(quote), paras[pid]):
                    errors.append(f"cell ({did}, {fname}): quote not found in {did}#{pid}")
            elif status == "not_applicable":
                if not str(note).strip():
                    errors.append(f"cell ({did}, {fname}): not_applicable requires a reason in note")
            if status in counts:
                counts[status] += 1
            for txt in (value, unit, quote, note):
                if isinstance(txt, str) and is_placeholder(txt):
                    errors.append(f"cell ({did}, {fname}): placeholder text in {txt!r}")
            rows.append({
                "source_document_id": did, "field": fname, "value": value, "unit": unit,
                "status": status, "paragraph_id": pid, "quote": quote, "note": note, "anchor": anchor,
            })

    # cell-type coverage per dimension
    reported_docs = sorted({r["source_document_id"] for r in rows if r["status"] == "reported"})
    gate_cells = {}
    for dim in dimensions:
        gate_cells[dim] = {r["source_document_id"]: {"value": r["value"], "unit": r["unit"], "status": r["status"],
                                                     "paragraph_id": r["paragraph_id"], "quote": r["quote"]}
                           for r in rows if r["field"] == dim}
    matrix = {
        "case_id": corpus.get("case_id"),
        "generated_at": now_iso(),
        "document_ids": [d["source_document_id"] for d in corpus.get("documents", [])],
        "fields": fields,
        "dimensions": dimensions,
        "rows": rows,
        "counts": counts,
        "reported_documents": reported_docs,
        "errors": errors,
        "warnings": warnings,
    }
    write_json(work / "matrix.json", matrix)

    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["source_document_id"] + fields)
    for d in corpus.get("documents", []):
        did = d["source_document_id"]
        line = [did]
        for fname in fields:
            r = next((x for x in rows if x["source_document_id"] == did and x["field"] == fname), None)
            if not r:
                line.append("")
            elif r["status"] == "reported":
                line.append(f"{r['value']}" + (f" {r['unit']}" if r.get("unit") else ""))
            else:
                line.append(f"<{r['status']}>")
        w.writerow(line)
    (work / "matrix.csv").write_text(buf.getvalue(), encoding="utf-8")

    print(f"MATRIX: {len(corpus.get('documents', []))} documents x {len(fields)} fields = {len(rows)} cells")
    print(f"COUNTS: {counts} | docs_with_reported_cells: {len(reported_docs)}")
    for e in errors:
        print("ERROR:", e)
    for wn in warnings:
        print("WARN:", wn)
    print(f"RESULT: {'PASS' if not errors else 'FAIL'} ({len(errors)} errors, {len(warnings)} warnings)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
