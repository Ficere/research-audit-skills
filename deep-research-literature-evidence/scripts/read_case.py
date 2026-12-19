#!/usr/bin/env python3
"""Discover a deep-research case: research question, sources, records, criteria, constraints.

Usage:
    python3 scripts/read_case.py --input /input --work /app/work

Writes <work>/case_brief.json and <work>/extracted/records.json.
Tolerant: records can come from case.json["records"], a records/papers/library/manifest
file (json/jsonl/csv), or fall back to one record per source file. Each record is
linked to a source file when a path/name/id field matches; unmatched links are left
empty (never invented).
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
from pathlib import Path

from common import (SKIP_DIRS, load_json, normalize_space, now_iso, read_text_any, rel,
                    save_json, sha256_file, slugify)

SOURCE_EXT = {".html": "html", ".htm": "html", ".json": "json", ".jsonl": "jsonl",
              ".ndjson": "jsonl", ".csv": "csv", ".tsv": "tsv", ".txt": "text",
              ".md": "text", ".markdown": "text", ".xml": "xml", ".bib": "bib",
              ".ris": "ris", ".pdf": "pdf", ".yaml": "yaml", ".yml": "yaml",
              ".docx": "docx"}
CATALOG_NAMES = {"case.json", "task.md", "output-contract.md", "resources.yaml",
                 "readme.md", "env_report.json"}
RECORD_NAME_RE = re.compile(r"(record|paper|librar|manifest|ref(erence)?s?|catalog|"
                            r"bibliograph|citations?)", re.I)


def list_files(root: Path) -> list[Path]:
    out = []
    for p in sorted(root.rglob("*")):
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        if p.is_file():
            out.append(p)
    return out


def contract_keys(case: dict) -> list[str]:
    v = None
    for k in ("output_contract", "outputContract", "contract", "outputs"):
        if isinstance(case, dict) and k in case:
            v = case[k]
            break
    if isinstance(v, dict):
        return [str(k) for k in v.keys()]
    if isinstance(v, list):
        out = []
        for item in v:
            if isinstance(item, str):
                out.append(item)
            elif isinstance(item, dict):
                for k in ("key", "name", "field", "id"):
                    if item.get(k):
                        out.append(str(item[k]))
                        break
        return out
    return []


def contract_hints(case: dict) -> dict:
    v = case.get("output_contract") if isinstance(case, dict) else None
    out = {}
    if isinstance(v, dict):
        for k, spec in v.items():
            if isinstance(spec, str):
                m = re.search(r"[\w./-]+\.(json|md|csv|txt)", spec)
                if m:
                    out[str(k)] = m.group(0)
            elif isinstance(spec, dict):
                for kk in ("path", "file", "filename", "name"):
                    if isinstance(spec.get(kk), str):
                        out[str(k)] = spec[kk]
                        break
    return out


def parse_records_file(p: Path) -> list[dict]:
    ext = p.suffix.lower()
    try:
        if ext == ".csv":
            raw = read_text_any(p)
            rows = list(csv.DictReader(io.StringIO(raw)))
            return [{k: (v or "") for k, v in r.items()} for r in rows]
        if ext == ".tsv":
            rows = list(csv.DictReader(io.StringIO(read_text_any(p)), delimiter="\t"))
            return [{k: (v or "") for k, v in r.items()} for r in rows]
        if ext in (".jsonl", ".ndjson"):
            out = []
            for line in read_text_any(p).splitlines():
                if line.strip():
                    try:
                        v = json.loads(line)
                        if isinstance(v, dict):
                            out.append(v)
                    except json.JSONDecodeError:
                        pass
            return out
        data = load_json(p)
        if isinstance(data, list):
            return [x for x in data if isinstance(x, dict)]
        if isinstance(data, dict):
            for k in ("records", "items", "papers", "references", "entries", "results",
                      "library", "sources", "rows", "articles", "data"):
                v = data.get(k)
                if isinstance(v, list):
                    return [x for x in v if isinstance(x, dict)]
            vals = [v for v in data.values() if isinstance(v, dict)]
            if vals and len(vals) == len(data):
                return vals
    except Exception:  # noqa: BLE001
        return []
    return []


def norm_record(rec: dict, idx: int) -> dict:
    def pick(*keys):
        for k in keys:
            for rk, rv in rec.items():
                if rk.lower() == k or rk.lower().replace("_", "") == k.replace("_", ""):
                    if rv not in (None, ""):
                        return rv if not isinstance(rv, list) else "; ".join(map(str, rv))
        return ""

    rid = str(pick("record_id", "id", "ref_id", "key", "item_id") or f"R{idx:03d}")
    return {
        "record_id": rid,
        "title": str(pick("title", "name", "article_title", "paper_title", "work_title")),
        "authors": str(pick("authors", "author", "creator", "creators", "byline")),
        "year": str(pick("year", "pub_year", "publication_year", "date", "published")),
        "venue": str(pick("venue", "journal", "source", "publication", "container_title")),
        "doi": str(pick("doi", "DOI")),
        "abstract": str(pick("abstract", "summary")),
        "source_hint": str(pick("source_id", "source", "source_file", "source_path", "file",
                                "path", "filename", "local_path", "attachment", "fulltext",
                                "full_text", "pdf", "url")),
        "raw": rec,
    }


def link_source(rec: dict, sources: list[dict]) -> str:
    hint = normalize_space(rec.get("source_hint"))
    if not hint:
        return ""
    if re.fullmatch(r"S\d+", hint):
        return hint if any(s["source_id"] == hint for s in sources) else ""
    name = Path(hint).name.lower()
    for s in sources:
        if Path(s["path"]).name.lower() == name or s["path"].lower() == hint.lower() \
                or Path(s["path"]).stem.lower() == Path(hint).stem.lower():
            return s["source_id"]
    for s in sources:
        if name and name in s["path"].lower():
            return s["source_id"]
    return ""


def as_list(v) -> list[str]:
    if v is None:
        return []
    if isinstance(v, str):
        return [v.strip()] if v.strip() else []
    if isinstance(v, list):
        out = []
        for x in v:
            if isinstance(x, str):
                out.append(x)
            elif isinstance(x, dict):
                txt = x.get("text") or x.get("criterion") or x.get("description") \
                      or x.get("constraint") or x.get("rule") or ""
                cid = x.get("id") or x.get("key") or ""
                out.append((f"{cid}: {txt}" if cid and txt else str(txt or x)).strip())
        return out
    if isinstance(v, dict):
        return [f"{k}: {x}" for k, x in v.items()]
    return [str(v)]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    inp, work = Path(a.input), Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    (work / "extracted").mkdir(parents=True, exist_ok=True)
    case_path = inp / "case.json"
    case = load_json(case_path, default={}) or {}
    if not isinstance(case, dict):
        case = {}
    files = list_files(inp)
    task_md = next((p for p in files if p.name.lower() == "task.md"), None)
    task_text = read_text_any(task_md) if task_md else ""

    # catalog/records detection
    case_records = None
    if isinstance(case.get("records"), list):
        case_records = case["records"]
    elif isinstance(case.get("papers"), list):
        case_records = case["papers"]
    record_files, source_files = [], []
    for p in files:
        if p == case_path or p == task_md or p.name.lower() in CATALOG_NAMES:
            continue
        if p.suffix.lower() in (".json", ".jsonl", ".ndjson", ".csv", ".tsv") and \
                RECORD_NAME_RE.search(p.stem) and case_records is None:
            record_files.append(p)
        else:
            source_files.append(p)
    records_raw: list[dict] = []
    record_source_path = ""
    if case_records is not None:
        records_raw = [x for x in case_records if isinstance(x, dict)]
    elif record_files:
        rf = record_files[0]
        record_source_path = str(rf)
        records_raw = parse_records_file(rf)
        # a records file is metadata, not a research source; keep any other record files as sources
        source_files = [p for p in source_files if p != rf]
    if not records_raw:
        # fallback: one record per source
        source_files = sorted(source_files)
        records_raw = [{"record_id": f"R{i:03d}", "title": p.stem,
                        "source_hint": p.name} for i, p in enumerate(source_files, 1)]

    sources = []
    for i, p in enumerate(sorted(source_files), 1):
        sources.append({
            "source_id": f"S{i}", "path": rel(p, inp), "kind": SOURCE_EXT.get(
                p.suffix.lower(), "other"), "bytes": p.stat().st_size,
            "sha256": sha256_file(p), "name": p.name, "title": p.stem,
        })

    records = []
    for i, r in enumerate(records_raw, 1):
        nr = norm_record(r, i)
        nr["source_id"] = link_source(nr, sources)
        records.append(nr)

    rq = ""
    for k in ("research_question", "question", "objective", "topic", "research_question_text",
              "description"):
        v = case.get(k)
        if isinstance(v, str) and v.strip():
            rq = v.strip()
            break
        if isinstance(v, dict):
            rq = str(v.get("text") or v.get("question") or v.get("description") or "")
            if rq:
                break
    if not rq and task_text:
        rq = normalize_space(task_text[:600])

    criteria = {}
    for key, name in (("inclusion_criteria", "inclusion"), ("exclusion_criteria", "exclusion"),
                      ("inclusion", "inclusion"), ("exclusion", "exclusion")):
        if key in case:
            criteria.setdefault(name, []).extend(as_list(case[key]))
    if isinstance(case.get("criteria"), dict):
        for k, v in case["criteria"].items():
            if re.search(r"includ", k, re.I):
                criteria.setdefault("inclusion", []).extend(as_list(v))
            elif re.search(r"exclud", k, re.I):
                criteria.setdefault("exclusion", []).extend(as_list(v))
    elif case.get("criteria"):
        criteria.setdefault("inclusion", []).extend(as_list(case.get("criteria")))

    constraints = []
    for k in ("constraints", "proposal_constraints", "boundary_constraints", "limits",
              "requirements", "proposal_requirements"):
        if k in case:
            constraints.extend(as_list(case[k]))

    out_contract = case.get("output_contract")
    brief = {
        "generated_at": now_iso(),
        "input_dir": str(inp),
        "case_path": str(case_path),
        "case_id": str(case.get("case_id") or case.get("id") or "deep-research-case"),
        "case_keys": sorted(case.keys()),
        "research_question": rq,
        "scope": case.get("scope") or case.get("time_range") or case.get("date_range") or "",
        "task_md": str(task_md) if task_md else "",
        "task_md_excerpt": task_text[:4000],
        "sources": sources,
        "records": records,
        "record_file": record_source_path,
        "criteria": {"inclusion": criteria.get("inclusion", []),
                     "exclusion": criteria.get("exclusion", [])},
        "constraints": constraints,
        "output_contract": out_contract,
        "output_contract_keys": contract_keys(case),
        "output_contract_hints": contract_hints(case),
        "case_raw": case,
    }
    save_json(work / "case_brief.json", brief)
    save_json(work / "extracted" / "records.json", records)

    print("CASE_ID:", brief["case_id"])
    print("RESEARCH_QUESTION:", rq[:200] or "(empty)")
    print("SOURCES:", len(sources), "| RECORDS:", len(records),
          "| linked:", sum(1 for r in records if r.get("source_id")))
    for s in sources:
        print(f"  SOURCE {s['source_id']}: {s['path']} kind={s['kind']} bytes={s['bytes']}")
    for r in records:
        print(f"  RECORD {r['record_id']}: source={r['source_id'] or '?'} title={r['title'][:60]}")
    print("CRITERIA: inclusion", len(brief["criteria"]["inclusion"]), "exclusion",
          len(brief["criteria"]["exclusion"]), "| CONSTRAINTS:", len(constraints))
    print("OUTPUT_CONTRACT_KEYS:", ", ".join(brief["output_contract_keys"]) or "(none)")
    print("brief:", work / "case_brief.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
