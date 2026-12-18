#!/usr/bin/env python3
"""Hard gate for the multi-document comparison package.

Usage: python3 validate_outputs.py --work /app/work

Checks:
  * corpus.json has documents with paragraph ids; matrix.json has every document x field cell
    with a legal status; build_matrix errors are fatal.
  * every reported/unclear cell: source_document_id + paragraph_id exist; quote verbatim in
    that paragraph; reported cells have a value; not_reported cells have a note and no 0.
  * multi-document requirement: at least 2 documents with reported cells (a single-paper
    summary does not satisfy the task); documents listed in the workorder but not supplied
    are recorded as limitations, not fabricated.
  * comparability.json and synthesis.json equal a fresh deterministic recomputation:
    pairs/groups match; any pooled group contains only documents whose task/metric/units/
    material/pollutant/budget (and all other gate dimensions) are reported and equal; no
    cross-group pooling; numeric summaries equal recomputed stats.
  * answers.json (optional): each answer has text and resolvable evidence
    (source_document_id#paragraph_id or {source_document_id, paragraph_id}); quotes verbatim;
    no placeholder text.
Writes <work>/validation.json.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_matrix import is_placeholder, quote_match  # noqa: E402
from check_comparability import evaluate_comparability, synthesize  # noqa: E402
from skillkit import norm_ws, read_json, squash, write_json  # noqa: E402

STATUSES = {"reported", "not_reported", "unclear", "not_applicable", "missing"}


def strip_ts(doc):
    if isinstance(doc, dict):
        return {k: strip_ts(v) for k, v in doc.items() if k != "generated_at"}
    if isinstance(doc, list):
        return [strip_ts(x) for x in doc]
    return doc


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    work = Path(args.work)
    errors, warnings = [], []

    def err(m):
        errors.append(m)

    def warn(m):
        warnings.append(m)

    corpus = read_json(work / "corpus.json", default=None)
    wo = read_json(work / "workorder_summary.json", default=None)
    matrix = read_json(work / "matrix.json", default=None)
    if not corpus or not wo:
        print("ERROR: corpus.json / workorder_summary.json missing; run corpus_extract.py")
        print("RESULT: FAIL")
        return 1
    if not matrix:
        print("ERROR: matrix.json missing; run build_matrix.py")
        print("RESULT: FAIL")
        return 1

    docs = {d["source_document_id"]: d for d in corpus.get("documents", [])}
    fields = [f["name"] for f in wo.get("fields", [])]
    dims = wo.get("dimensions", [])
    paras_by_doc = {did: {p["paragraph_id"]: p["text"] for p in d.get("paragraphs", [])} for did, d in docs.items()}

    # ---- matrix structure ----
    if len(docs) < 2:
        warn(f"corpus has {len(docs)} document(s); multi-document comparison needs at least 2 supplied documents")
    for e in matrix.get("errors", []) or []:
        err("matrix: " + e)
    rows = matrix.get("rows", [])
    have = {(r["source_document_id"], r["field"]) for r in rows}
    for did in docs:
        for f in fields:
            if (did, f) not in have:
                err(f"matrix missing cell ({did}, {f})")
    if set(matrix.get("document_ids", [])) != set(docs):
        err(f"matrix document_ids {matrix.get('document_ids')} != corpus documents {list(docs)}")
    for f in dims:
        if f not in fields:
            err(f"comparability dimension {f!r} is not a matrix field")

    reported_docs = set()
    counts = {"reported": 0, "not_reported": 0, "unclear": 0, "not_applicable": 0, "missing": 0}
    for i, r in enumerate(rows):
        did, f = r.get("source_document_id"), r.get("field")
        tag = f"cell ({did}, {f})"
        if did not in docs:
            err(f"{tag}: unknown source_document_id")
            continue
        st = r.get("status")
        if st not in STATUSES:
            err(f"{tag}: status {st!r} illegal")
            continue
        if st in counts:
            counts[st] += 1
        pid = r.get("paragraph_id")
        quote = r.get("quote")
        if st == "reported":
            reported_docs.add(did)
            if r.get("value") in (None, ""):
                err(f"{tag}: reported with empty value")
            if not pid or pid not in paras_by_doc.get(did, {}):
                err(f"{tag}: reported with paragraph_id {pid!r} not found in {did}")
            elif not quote or not quote_match(str(quote), paras_by_doc[did][pid]):
                err(f"{tag}: quote not verbatim in {did}#{pid}")
        elif st == "unclear":
            if not pid or pid not in paras_by_doc.get(did, {}):
                err(f"{tag}: unclear needs a valid paragraph_id")
            elif not quote or not quote_match(str(quote), paras_by_doc[did][pid]):
                err(f"{tag}: unclear quote not verbatim in {did}#{pid}")
        elif st == "not_reported":
            if not str(r.get("note") or "").strip():
                err(f"{tag}: not_reported requires note")
            if r.get("value") in (0, "0", 0.0):
                err(f"{tag}: unreported value recorded as 0")
            if pid and pid not in paras_by_doc.get(did, {}):
                err(f"{tag}: paragraph_id {pid!r} not in {did}")
            if pid and quote and pid in paras_by_doc.get(did, {}) and not quote_match(str(quote), paras_by_doc[did][pid]):
                err(f"{tag}: quote not verbatim in {did}#{pid}")
        elif st == "not_applicable":
            if not str(r.get("note") or "").strip():
                err(f"{tag}: not_applicable requires a reason in note")
        for txt in (r.get("value"), r.get("unit"), r.get("quote"), r.get("note")):
            if isinstance(txt, str) and is_placeholder(txt):
                err(f"{tag}: placeholder text {txt!r}")

    if len(reported_docs) < 2:
        err(f"single-paper summary: only {len(reported_docs)} document(s) have reported cells "
            f"({sorted(reported_docs)}); multi-document comparison needs >=2")
    for d in corpus.get("documents", []):
        if d.get("status") == "file_not_supplied":
            warn(f"document {d['source_document_id']} listed in workorder but no file supplied (recorded as not_reported)")

    # ---- methodology self-check of matrix counts ----
    if matrix.get("counts") != {k: counts[k] for k in matrix.get("counts", {})}:
        warn("matrix.json counts differ from recomputed counts (rerun build_matrix.py)")

    # ---- comparability + synthesis recomputation ----
    fresh_comp = None
    fresh_synth = None
    if len(reported_docs) >= 2 or len(docs) >= 2:
        fresh_comp = evaluate_comparability(corpus, matrix, wo)
        fresh_synth = synthesize(corpus, matrix, wo, fresh_comp)
        comp_path, synth_path = work / "comparability.json", work / "synthesis.json"
        comp = read_json(comp_path, default=None)
        synth = read_json(synth_path, default=None)
        if comp is None:
            err("comparability.json missing (run check_comparability.py)")
        else:
            if strip_ts(comp) != strip_ts(fresh_comp):
                err("comparability.json differs from a fresh deterministic recomputation; rerun check_comparability.py "
                    "instead of editing it")
            # explicit pooling safety check independent of file equality
            comparables = {frozenset(g["documents"]) for g in fresh_comp.get("comparable_groups", [])}
            for p in comp.get("pairs", []):
                if p.get("verdict") == "comparable" and frozenset([p.get("a"), p.get("b")]) not in comparables:
                    err(f"pair {p.get('a')}/{p.get('b')} marked comparable but gates differ or are unreported")
        if synth is None:
            err("synthesis.json missing (run check_comparability.py)")
        else:
            if strip_ts(synth) != strip_ts(fresh_synth):
                err("synthesis.json differs from a fresh deterministic recomputation; rerun check_comparability.py")
            comparable_docs = {d for g in fresh_synth.get("groups", []) for d in g.get("documents", [])}
            for g in synth.get("groups", []):
                for did in g.get("documents", []):
                    if did not in comparable_docs:
                        err(f"synthesis pools noncomparable/unreported document {did}")
                for fname, stat in (g.get("numeric_fields") or {}).items():
                    if stat.get("pooled"):
                        sig = g.get("signature") or {}
                        for dim in dims:
                            if dim not in sig or sig.get(dim) is None:
                                err(f"pooled group {g.get('group_id')} lacks reported gate {dim}")
            for pool_doc in synth.get("pooled_documents", []):
                if pool_doc not in comparable_docs:
                    err(f"pooled_documents contains noncomparable document {pool_doc}")
    else:
        err("cannot perform comparability testing without at least 2 corpus documents")

    # ---- answers.json (optional) ----
    answers_doc = read_json(work / "answers.json", default=None)
    answers = []
    if isinstance(answers_doc, dict):
        answers = answers_doc.get("answers") or []
    if answers_doc is not None and not isinstance(answers_doc, dict):
        err("answers.json must be an object with an answers[] list")
    no_targets = not wo.get("targets")
    if wo.get("targets") and not answers:
        warn("workorder has questions/targets but answers.json has no answers; add sourced answers for them")
    target_ids = set()
    for a in answers if isinstance(answers, list) else []:
        if not isinstance(a, dict):
            err("answers entry is not an object")
            continue
        aid = a.get("id") or a.get("question") or "?"
        target_ids.add(str(aid))
        ans = a.get("answer") or a.get("text")
        if not isinstance(ans, str) or len(norm_ws(ans)) < 8 or is_placeholder(ans):
            err(f"answer {aid}: empty/too short/placeholder answer")
        ev = a.get("evidence") or []
        if not isinstance(ev, list) or not ev:
            err(f"answer {aid}: evidence list required (source_document_id#paragraph_id)")
            continue
        for evi in ev:
            if isinstance(evi, dict):
                did = evi.get("source_document_id") or evi.get("doc_id")
                pid = evi.get("paragraph_id") or evi.get("pid")
                quote = evi.get("quote")
            elif isinstance(evi, str) and "#" in evi:
                did, pid = evi.split("#", 1)
                quote = None
            else:
                err(f"answer {aid}: evidence {evi!r} is not source_document_id#paragraph_id")
                continue
            if did not in paras_by_doc or pid not in paras_by_doc[did]:
                err(f"answer {aid}: evidence {did}#{pid} not found in corpus")
            elif quote and not quote_match(str(quote), paras_by_doc[did][pid]):
                err(f"answer {aid}: evidence quote not verbatim in {did}#{pid}")
        if a.get("cross_document") is True:
            ev_docs = set()
            for evi in ev:
                if isinstance(evi, dict):
                    ev_docs.add(evi.get("source_document_id") or evi.get("doc_id"))
                elif isinstance(evi, str) and "#" in evi:
                    ev_docs.add(evi.split("#", 1)[0])
            if len(ev_docs) < 2:
                err(f"answer {aid}: marked cross_document but evidence covers only {sorted(ev_docs)}")
    if isinstance(wo.get("targets"), list) and wo["targets"] and answers:
        want = set()
        for t in wo["targets"]:
            if isinstance(t, str):
                want.add(t)
            elif isinstance(t, dict):
                for k in ("id", "question", "name", "target", "q"):
                    if t.get(k):
                        want.add(str(t[k]))
                        break
        missing = [t for t in want if t and not any(t == tid or t in tid or tid in t for tid in target_ids)]
        if missing:
            warn(f"answers do not cover workorder target ids/questions: {missing[:6]}")

    # ---- status/summary from overview.json ----
    overview = read_json(work / "overview.json", default={}) or {}
    ov_status = overview.get("status")
    n_docs = len(docs)
    if ov_status == "ok":
        if len(reported_docs) < 2 and n_docs >= 2:
            err('overview status "ok" but fewer than 2 documents have reported cells')
        if counts.get("missing", 0) > 0:
            err('overview status "ok" but some cells are missing')
    if overview.get("limitations") is not None and not isinstance(overview.get("limitations"), list):
        err("overview.limitations must be a list")

    validation = {
        "case_id": corpus.get("case_id"),
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "counts": {
            "documents": len(docs),
            "documents_with_reported_cells": len(reported_docs),
            "fields": len(fields),
            "dimensions": len(dims),
            "cells": len(rows),
            "cell_status": counts,
            "comparable_groups": len(fresh_comp.get("comparable_groups", [])) if fresh_comp else 0,
            "pooled_documents": len(fresh_synth.get("pooled_documents", [])) if fresh_synth else 0,
            "answers": len(answers) if isinstance(answers, list) else 0,
            "missing_documents": len(corpus.get("missing_documents", [])),
        },
        "reported_documents": sorted(reported_docs),
    }
    write_json(work / "validation.json", validation)
    for w in warnings:
        print("WARN:", w)
    for e in errors:
        print("ERROR:", e)
    print(f"COUNTS: {validation['counts']}")
    print(f"RESULT: {'PASS' if not errors else 'FAIL'} ({len(errors)} errors, {len(warnings)} warnings)")
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
