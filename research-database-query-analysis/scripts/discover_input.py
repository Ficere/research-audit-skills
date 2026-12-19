#!/usr/bin/env python3
"""Discover runtime inputs for the research-database analysis skill.

Finds case.json, task.md, database files (*.sqlite/*.db/.sqlite3), CSV/TSV/XLSX
and documentation; maps `output_contract` fields to output kinds/files.

Usage: python3 discover_input.py --input /input --work /app/work
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditlib import read_json, read_text, write_json  # noqa: E402

DB_EXT = {".sqlite", ".sqlite3", ".db", ".duckdb", ".mdb"}
DATA_EXT = {".csv", ".tsv", ".xlsx", ".xls", ".parquet", ".json", ".jsonl"}
DOC_EXT = {".md", ".txt", ".pdf", ".docx", ".doc", ".rst", ".tex", ".html", ".htm", ".yaml", ".yml"}
SKIP_NAMES = {"case.json", "task.md", "readme.md", "config.json", "manifest.json", "resources.yaml"}

CONTRACT_HINTS = [
    ("analy", "analysis_results"), ("answer", "analysis_results"), ("result_table", "analysis_results"),
    ("clean", "cleaned_data"), ("tidy", "cleaned_data"), ("process", "cleaned_data"),
    ("summary", "summary_statistics"), ("stat", "summary_statistics"), ("descriptive", "summary_statistics"),
    ("quality", "quality_report"), ("profile", "quality_report"), ("audit", "quality_report"), ("qa", "quality_report"),
    ("query", "query_results"), ("sql", "query_results"), ("log", "query_log"),
    ("chart", "charts"), ("figure", "charts"), ("plot", "charts"), ("visual", "charts"),
    ("code", "code"), ("script", "code"), ("repro", "code"), ("notebook", "code"),
    ("dictionary", "dictionary"), ("codebook", "dictionary"), ("schema", "dictionary"), ("field", "dictionary"),
    ("evidence", "evidence"), ("source", "evidence"),
    ("checklist", "checklist"), ("report", "report"), ("summary_md", "report"), ("narrative", "report"),
    ("result", "result"),
]


def find_key(obj, names, default=None):
    if isinstance(obj, dict):
        for n in names:
            for k, v in obj.items():
                if str(k).lower() == n.lower():
                    return v
        for v in obj.values():
            got = find_key(v, names)
            if got is not None:
                return got
    elif isinstance(obj, list):
        for v in obj:
            got = find_key(v, names)
            if got is not None:
                return got
    return default


def normalise_contract(raw):
    out = {}
    if isinstance(raw, dict):
        for k, v in raw.items():
            out[str(k)] = v if isinstance(v, (str, dict, list)) else str(v)
    elif isinstance(raw, list):
        for item in raw:
            if isinstance(item, str):
                out[item] = item
            elif isinstance(item, dict):
                name = item.get("field") or item.get("key") or item.get("name") or item.get("file")
                if name:
                    out[str(name)] = item
    elif isinstance(raw, str):
        for tok in re.split(r"[,\s]+", raw):
            if tok:
                out[tok] = tok
    return out


def contract_target(field, spec):
    s = f"{field} {json.dumps(spec, ensure_ascii=False) if not isinstance(spec, str) else spec}".lower()
    m = re.search(r"([A-Za-z0-9_\-]+\.(?:md|json|txt|csv|svg|png|py|sql|jsonl|html))", s)
    hint = None
    low = field.lower()
    for kw, kind in CONTRACT_HINTS:
        if kw in low:
            hint = kind
            break
    if hint is None:
        for kw, kind in CONTRACT_HINTS:
            if kw in s:
                hint = kind
                break
    if m:
        fname = m.group(1)
        ext = fname.rsplit(".", 1)[-1].lower()
        if hint is None:
            hint = "report" if ext in ("md", "txt", "html") else "query_results" if ext == "sql" else "analysis_results"
        return hint, fname
    defaults = {
        "analysis_results": "analysis_results.json",
        "cleaned_data": "cleaned_data.csv",
        "summary_statistics": "summary_statistics.csv",
        "quality_report": "quality_report.json",
        "query_results": "query_results.json",
        "query_log": "query_log.jsonl",
        "charts": "charts_manifest.json",
        "code": "reproduce.sh",
        "dictionary": "data_dictionary.json",
        "evidence": "evidence.json",
        "checklist": "checklist.json",
        "report": "report.md",
        "result": "result.json",
    }
    return hint or "report", defaults.get(hint or "report", f"output_{len(field)}.md")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args(argv)
    inp = Path(args.input)
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)

    case_path = inp / "case.json" if inp.is_dir() else inp
    case_obj = read_json(case_path, {}) or {}
    task_path = inp / "task.md" if inp.is_dir() else inp.with_name("task.md")
    task_text = read_text(task_path) if task_path.exists() else ""

    case_id = find_key(case_obj, ["case_id", "caseId", "case_name", "id"])
    if not case_id and inp.is_dir():
        case_id = inp.name
    if isinstance(case_id, (dict, list)):
        case_id = json.dumps(case_id, ensure_ascii=False)[:100]
    case_id = str(case_id or "unknown-case")

    contract_raw = find_key(case_obj, ["output_contract", "required_outputs", "outputs", "deliverables", "output_files"], None)
    contract = normalise_contract(contract_raw)
    mapped = {}
    for field, spec in contract.items():
        kind, fname = contract_target(field, spec)
        mapped[field] = {"kind": kind, "filename": fname, "spec": spec}

    db_files, data_files, doc_files, all_files = [], [], [], []
    if inp.is_dir():
        for p in sorted(inp.rglob("*")):
            if not p.is_file():
                continue
            rel = str(p.relative_to(inp))
            all_files.append(rel)
            low = p.name.lower()
            ext = p.suffix.lower()
            if low in SKIP_NAMES:
                continue
            if ext in DB_EXT:
                db_files.append(str(p))
            elif ext in DATA_EXT:
                data_files.append(str(p))
            elif ext in DOC_EXT:
                doc_files.append(str(p))

    # questions/tasks from case.json or task.md
    questions = find_key(case_obj, ["questions", "tasks", "subquestions", "analysis_tasks", "queries", "question_list"], None)
    if isinstance(questions, dict):
        questions = [{"id": k, **v} if isinstance(v, dict) else {"id": k, "question": str(v)} for k, v in questions.items()]
    elif isinstance(questions, list):
        norm = []
        for i, q in enumerate(questions):
            if isinstance(q, str):
                norm.append({"id": f"Q{i+1}", "question": q})
            elif isinstance(q, dict):
                qq = dict(q)
                qq.setdefault("id", q.get("task_id") or q.get("query_id") or f"Q{i+1}")
                qq.setdefault("question", q.get("text") or q.get("task") or q.get("prompt") or q.get("description") or "")
                norm.append(qq)
        questions = norm
    else:
        questions = []

    manifest = {
        "input_dir": str(inp),
        "case_json": str(case_path) if case_path.exists() else None,
        "case_id": case_id,
        "task_md": str(task_path) if task_path.exists() else None,
        "task_chars": len(task_text),
        "output_contract_raw": contract_raw if isinstance(contract_raw, (dict, list, str)) else None,
        "output_contract": mapped,
        "db_files": db_files,
        "data_files": data_files,
        "doc_files": doc_files,
        "all_files": all_files[:300],
        "questions": questions,
        "case_keys": sorted(case_obj.keys()) if isinstance(case_obj, dict) else [],
        "target_hints": {
            "target": find_key(case_obj, ["target", "label", "response", "dependent_variable", "target_column", "outcome"]),
            "table": find_key(case_obj, ["table", "dataset", "main_table", "table_name"]),
            "group_by": find_key(case_obj, ["group_by", "groups", "group_column", "stratify_by"]),
            "features": find_key(case_obj, ["features", "predictors", "independent_variables", "covariates"]),
        },
    }
    write_json(work / "input_manifest.json", manifest)

    print("CASE_ID:", case_id)
    print("DB_FILES:", db_files)
    print("DATA_FILES:", data_files)
    print("DOC_FILES:", doc_files[:20])
    print("QUESTIONS:", len(questions), [q.get("id") for q in questions][:12])
    if mapped:
        print("OUTPUT_CONTRACT:")
        for field, info in mapped.items():
            spec_txt = json.dumps(info["spec"], ensure_ascii=False) if not isinstance(info["spec"], str) else info["spec"]
            print(f"  - {field} -> {info['filename']}  [{info['kind']}]  spec={spec_txt[:180]}")
    else:
        print("OUTPUT_CONTRACT: none (standard output files will be produced)")
    print("CASE_KEYS:", manifest["case_keys"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
