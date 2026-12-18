#!/usr/bin/env python3
"""Parse /input/comparison-workorder.json (and case.json) into a normalized summary.

The workorder schema is not fixed. We look for lists/dicts under conventional keys and
keep the raw workorder in the summary so the Agent can read it. Defaults cover the
common-field schema named in the task statement:
  fields (columns), comparability dimensions, document entries, targets/questions,
  equivalence / alias rules for normalising values before comparison.
"""
from __future__ import annotations

import json
from pathlib import Path

DEFAULT_FIELDS = ["task", "dataset", "material", "pollutant", "metric", "units", "budget",
                  "method", "conclusion", "limitation"]
DEFAULT_DIMENSIONS = ["task", "metric", "units", "material", "pollutant", "budget"]
FIELD_KEYS = ("fields", "common_fields", "matrix_fields", "columns", "field_definitions", "variables")
DIM_KEYS = ("comparability_dimensions", "comparability", "gates", "criteria", "compare_dimensions", "dimensions")
DOC_KEYS = ("documents", "corpus", "papers", "sources", "articles", "docs")
TARGET_KEYS = ("targets", "target_values", "questions", "research_questions", "claims", "expected", "tasks")
EQUIV_KEYS = ("equivalence", "aliases", "normalization", "normalize", "equivalences", "synonyms")


def load_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return default


def _find(obj, keys, depth=0):
    """Find first value under any of keys (breadth-first, limited depth)."""
    if depth > 4:
        return None
    if isinstance(obj, dict):
        for k in keys:
            for kk, vv in obj.items():
                if str(kk).lower() == k.lower() and isinstance(vv, (list, dict)):
                    return vv
        for vv in obj.values():
            got = _find(vv, keys, depth + 1)
            if got is not None:
                return got
    elif isinstance(obj, list):
        for vv in obj:
            got = _find(vv, keys, depth + 1)
            if got is not None:
                return got
    return None


def normalize_fields(raw):
    out = []
    if isinstance(raw, dict):
        for k, v in raw.items():
            out.append({"name": str(k), "description": v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)})
    elif isinstance(raw, list):
        for it in raw:
            if isinstance(it, str):
                out.append({"name": it, "description": ""})
            elif isinstance(it, dict):
                name = it.get("name") or it.get("field") or it.get("key") or it.get("column") or it.get("id")
                if name:
                    out.append({"name": str(name), "description": str(it.get("description") or it.get("definition") or "")})
    names = []
    for f in out:
        if f["name"] not in names:
            names.append(f["name"])
    # ensure gate dimensions are also fields (cells can be sourced for them)
    return out


def normalize_dimensions(raw):
    out = []
    if isinstance(raw, dict):
        for k in raw.keys():
            out.append(str(k))
    elif isinstance(raw, list):
        for it in raw:
            if isinstance(it, str):
                out.append(it)
            elif isinstance(it, dict):
                name = it.get("name") or it.get("dimension") or it.get("key") or it.get("field")
                if name:
                    out.append(str(name))
    return out


def normalize_docs(raw):
    out = []
    if isinstance(raw, dict):
        for k, v in raw.items():
            if isinstance(v, dict):
                out.append({"source_document_id": str(v.get("source_document_id") or v.get("document_id") or k),
                            "file": v.get("file") or v.get("path") or v.get("filename") or v.get("source"),
                            "title": v.get("title") or ""})
            elif isinstance(v, str):
                out.append({"source_document_id": k, "file": v, "title": ""})
    elif isinstance(raw, list):
        for i, it in enumerate(raw):
            if isinstance(it, str):
                out.append({"source_document_id": Path(it).stem, "file": it, "title": ""})
            elif isinstance(it, dict):
                did = (it.get("source_document_id") or it.get("document_id") or it.get("doc_id") or
                       it.get("id") or it.get("name") or it.get("label"))
                fil = (it.get("file") or it.get("path") or it.get("filename") or it.get("local_path") or
                       it.get("source") or it.get("source_path") or it.get("uri"))
                if isinstance(fil, dict):
                    fil = fil.get("path") or fil.get("file") or fil.get("filename")
                out.append({"source_document_id": str(did) if did else f"doc{i + 1}",
                            "file": str(fil) if fil else None,
                            "title": str(it.get("title") or it.get("name") or "")})
    return out


def normalize_equivalence(raw):
    """Return {dimension_lower: [{alias: canonical}]} from lists/maps."""
    out = {}
    if not isinstance(raw, dict):
        return out
    for dim, spec in raw.items():
        groups = []
        if isinstance(spec, dict):
            # alias -> canonical
            groups.append({str(k).lower(): str(v).lower() for k, v in spec.items()})
        elif isinstance(spec, list):
            for g in spec:
                if isinstance(g, list):
                    groups.append({str(x).lower(): str(g[0]).lower() for x in g})
                elif isinstance(g, dict):
                    groups.append({str(k).lower(): str(v).lower() for k, v in g.items()})
        out[str(dim).lower()] = groups
    return out


def collect_workorder(input_dir) -> dict:
    input_dir = Path(input_dir)
    candidates = []
    for p in sorted(input_dir.rglob("*.json")):
        low = p.name.lower()
        if "workorder" in low or "comparison" in low or low == "case.json":
            candidates.append(p)
    # prefer explicit workorder files first
    candidates.sort(key=lambda p: (0 if ("workorder" in p.name.lower() or "comparison" in p.name.lower()) else 1, str(p)))
    summary = {
        "paths": [],
        "raw_by_path": {},
        "fields": [],
        "dimensions": [],
        "documents": [],
        "targets": None,
        "equivalence": {},
        "defaulted_fields": False,
        "defaulted_dimensions": False,
    }
    raw_fields = raw_dims = raw_docs = raw_targets = raw_equiv = None
    for p in candidates:
        data = load_json(p, default=None)
        if data is None:
            continue
        summary["paths"].append(str(p))
        summary["raw_by_path"][str(p)] = data
        if raw_fields is None:
            raw_fields = _find(data, FIELD_KEYS)
        if raw_dims is None:
            raw_dims = _find(data, DIM_KEYS)
        if raw_docs is None:
            raw_docs = _find(data, DOC_KEYS)
        if raw_targets is None:
            raw_targets = _find(data, TARGET_KEYS)
        if raw_equiv is None:
            raw_equiv = _find(data, EQUIV_KEYS)
    summary["fields"] = normalize_fields(raw_fields)
    if not summary["fields"]:
        summary["fields"] = [{"name": n, "description": ""} for n in DEFAULT_FIELDS]
        summary["defaulted_fields"] = True
    summary["dimensions"] = normalize_dimensions(raw_dims)
    if not summary["dimensions"]:
        summary["dimensions"] = list(DEFAULT_DIMENSIONS)
        summary["defaulted_dimensions"] = True
    # dimensions must be addressable as fields
    field_names = [f["name"] for f in summary["fields"]]
    for d in summary["dimensions"]:
        if d not in field_names:
            summary["fields"].append({"name": d, "description": "comparability gate (added from dimensions)"})
            field_names.append(d)
    summary["documents"] = normalize_docs(raw_docs)
    summary["targets"] = raw_targets
    summary["equivalence"] = normalize_equivalence(raw_equiv)
    return summary
