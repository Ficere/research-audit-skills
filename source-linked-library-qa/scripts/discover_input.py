#!/usr/bin/env python3
"""Discover the library input: files, case.json questions/tasks, metadata files,
version notes, output_contract and permission flags."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from libqa import DOC_EXT, TEXT_EXT, now_iso, read_json, sha256_file, write_json  # noqa: E402


def contract_fields(raw):
    if isinstance(raw, dict):
        return [str(k) for k in raw.keys()]
    if isinstance(raw, list):
        out = []
        for x in raw:
            if isinstance(x, str):
                out.append(x)
            elif isinstance(x, dict):
                n = x.get("field") or x.get("key") or x.get("name") or x.get("file")
                if n:
                    out.append(str(n))
        return out
    if isinstance(raw, str):
        return [t for t in re.split(r"[,\s]+", raw) if t]
    return []


def find_key(obj, hints):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if any(h in str(k).lower() for h in hints):
                return str(k), v
        for v in obj.values():
            got = find_key(v, hints)
            if got:
                return got
    elif isinstance(obj, list):
        for v in obj:
            got = find_key(v, hints)
            if got:
                return got
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    root, work = Path(a.input), Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    files, errors = [], []
    if root.exists():
        for p in sorted(root.rglob("*")):
            if not p.is_file():
                continue
            rel = str(p.relative_to(root))
            try:
                st = p.stat()
                readable = os.access(p, os.R_OK)
                sha = sha256_file(p) if readable else None
                files.append({"path": rel, "ext": p.suffix.lower(), "bytes": st.st_size,
                              "sha256": sha, "readable": readable})
            except OSError as e:
                errors.append(f"{rel}: {e}")
                files.append({"path": rel, "ext": p.suffix.lower(), "bytes": None,
                              "sha256": None, "readable": False})
    else:
        errors.append(f"input directory missing: {root}")

    case = read_json(root / "case.json", {}) or {}
    case_id = None
    if isinstance(case, dict):
        case_id = case.get("case_id") or case.get("id") or case.get("caseId")
    qkey, questions = None, None
    for k in ("questions", "queries", "search_questions", "qa", "tasks", "search_tasks"):
        if isinstance(case, dict) and isinstance(case.get(k), list):
            qkey, questions = k, case[k]
            break
    if questions is None:
        got = find_key(case, ["questions", "queries", "search_questions", "qa"])
        if got:
            qkey, questions = got
    q_norm = []
    for i, q in enumerate(questions or []):
        if isinstance(q, str):
            q_norm.append({"question_id": f"Q{i+1}", "question": q})
        elif isinstance(q, dict):
            q_norm.append({"question_id": str(q.get("question_id") or q.get("id") or q.get("qid") or f"Q{i+1}"),
                           "question": q.get("question") or q.get("query") or q.get("text") or "",
                           "raw": q})
    contract = None
    if isinstance(case, dict):
        for k in ("output_contract", "outputContract", "deliverables"):
            if k in case:
                contract = case[k]
                break
    if contract is None:
        got = find_key(case, ["output_contract", "outputcontract"])
        contract = got[1] if got else None
    meta_files = [f["path"] for f in files if re.search(
        r"(^|/)(metadata|manifest|catalog|library|index)[^/]*\.(json|csv|ya?ml)$", f["path"], re.I)]
    version_files = [f["path"] for f in files if re.search(
        r"(version|changelog|notes|history)", f["path"], re.I) and f["ext"] in TEXT_EXT]
    tasks_hint = None
    if isinstance(case, dict):
        for k in ("task", "work_order", "workorder", "instructions", "objective"):
            if k in case:
                tasks_hint = str(case[k])[:800]
                break
    manifest = {
        "generated_at": now_iso(), "input_root": str(root), "case_id": case_id,
        "files": files,
        "counts": {"total": len(files),
                   "text": sum(1 for f in files if f["ext"] in TEXT_EXT),
                   "docx_pdf": sum(1 for f in files if f["ext"] in DOC_EXT),
                   "unreadable": sum(1 for f in files if not f["readable"]),
                   "other": sum(1 for f in files if f["ext"] not in TEXT_EXT and f["ext"] not in DOC_EXT)},
        "case_keys": sorted(case.keys()) if isinstance(case, dict) else [],
        "questions_key": qkey, "questions_count": len(q_norm), "questions": q_norm,
        "metadata_files": meta_files, "version_note_files": version_files,
        "output_contract_fields": contract_fields(contract),
        "output_contract_raw": contract,
        "task_hint": tasks_hint,
        "unreadable": [f["path"] for f in files if not f["readable"]],
        "errors": errors,
    }
    write_json(work / "input_manifest.json", manifest)
    print("DISCOVER " + json.dumps({
        "case_id": case_id, "counts": manifest["counts"], "case_keys": manifest["case_keys"],
        "questions_key": qkey, "questions": [q["question"][:100] for q in q_norm][:10],
        "metadata_files": meta_files, "version_notes": version_files,
        "unreadable": manifest["unreadable"],
        "output_contract": manifest["output_contract_fields"], "errors": errors,
    }, ensure_ascii=False))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
