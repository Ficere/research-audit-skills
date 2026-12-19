#!/usr/bin/env python3
"""read_case.py — read /input/case.json + task.md; write work/case_summary.json.

Reports case_id, questions, output_contract, concepts, provided queries, databases, time range,
and an input file inventory (sha256, keys/columns). Nothing is executed or fabricated here.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import searchlib as L

CASE_ID_KEYS = ("case_id", "caseId", "id", "task_id", "taskId")
QUESTION_KEYS = ("research_question", "researchQuestion", "question", "questions", "research_questions",
                 "researchQuestions", "questions_list", "objective", "topic")
CONTRACT_KEYS = ("output_contract", "outputContract", "contract", "required_outputs", "deliverables", "outputs")
QUERY_KEYS = ("queries", "query_inputs", "search_queries", "query_log", "search_log", "searches")
CONCEPT_KEYS = ("concepts", "entities", "keywords", "terms", "key_terms")
SUBQ_KEYS = ("subquestions", "sub_questions", "aspects", "dimensions", "facets", "decomposition")
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv"}


def find_contract(case) -> dict:
    if not isinstance(case, dict):
        return {}
    for k in CONTRACT_KEYS:
        v = case.get(k)
        if isinstance(v, dict):
            return {str(a): (b if isinstance(b, str) else json.dumps(b, ensure_ascii=False))
                    for a, b in v.items() if isinstance(a, str)}
    for v in case.values():
        if isinstance(v, dict):
            for k in CONTRACT_KEYS:
                vv = v.get(k)
                if isinstance(vv, dict):
                    return {str(a): (b if isinstance(b, str) else "") for a, b in vv.items() if isinstance(a, str)}
    return {}


def find_case_id(case) -> str:
    if isinstance(case, dict):
        for k in CASE_ID_KEYS:
            v = case.get(k)
            if isinstance(v, str) and v.strip():
                return v.strip()
        for v in case.values():
            if isinstance(v, dict):
                for k in CASE_ID_KEYS:
                    vv = v.get(k)
                    if isinstance(vv, str) and vv.strip():
                        return vv.strip()
    return ""


def find_questions(case) -> list:
    out = []
    if not isinstance(case, dict):
        return out
    for k in QUESTION_KEYS:
        v = case.get(k)
        if isinstance(v, str) and v.strip():
            out.append(v.strip())
        elif isinstance(v, list):
            for x in v:
                if isinstance(x, str) and x.strip():
                    out.append(x.strip())
                elif isinstance(x, dict):
                    q = x.get("question") or x.get("text") or x.get("research_question")
                    if isinstance(q, str) and q.strip():
                        out.append(q.strip())
    for v in case.values():
        if isinstance(v, dict):
            for k in QUESTION_KEYS:
                vv = v.get(k)
                if isinstance(vv, str) and vv.strip():
                    out.append(vv.strip())
                elif isinstance(vv, list):
                    out.extend(x.strip() for x in vv if isinstance(x, str) and x.strip())
    seen, uniq = set(), []
    for q in out:
        if q not in seen:
            seen.add(q)
            uniq.append(q)
    return uniq


def find_concepts(case) -> list:
    out = []
    if not isinstance(case, dict):
        return out
    for k in CONCEPT_KEYS:
        v = case.get(k)
        if isinstance(v, (list, dict)):
            out.append(v)
    return out


def find_queries(case) -> list:
    if not isinstance(case, dict):
        return []
    for k in QUERY_KEYS:
        v = case.get(k)
        if isinstance(v, list):
            return v
        if isinstance(v, dict):
            items = v.get("queries") or v.get("items") or v.get("records")
            if isinstance(items, list):
                return items
    return []


def find_subquestions(case) -> list:
    if not isinstance(case, dict):
        return []
    for k in SUBQ_KEYS:
        v = case.get(k)
        if isinstance(v, list) and v:
            return v
    return []


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    inp, work = Path(a.input), Path(a.work)
    L.ensure_dir(work)
    case = L.read_json(inp / "case.json") or {}
    task_md = ""
    for name in ("task.md", "TASK.md", "README.md"):
        p = inp / name
        if p.is_file():
            task_md = p.read_text(encoding="utf-8", errors="replace")
            break
    files = []
    for p in sorted(inp.rglob("*")):
        if not p.is_file() or any(part in SKIP_DIRS for part in p.parts):
            continue
        rel = str(p.relative_to(inp))
        item = {"file": rel, "bytes": p.stat().st_size, "ext": p.suffix.lower()}
        if p.stat().st_size <= 5 * 1024 * 1024:
            item["sha256"] = L.sha256_file(p)
        if p.suffix.lower() == ".json":
            data = L.read_json(p)
            if isinstance(data, dict):
                item["top_keys"] = list(data.keys())[:25]
            elif isinstance(data, list):
                item["top_keys"] = ["list[%d]" % len(data)]
        elif p.suffix.lower() in (".csv", ".tsv"):
            try:
                first = p.read_text(encoding="utf-8", errors="replace").splitlines()[0]
                item["columns"] = first.split("\t" if p.suffix.lower() == ".tsv" else ",")[:30]
            except Exception:
                pass
        files.append(item)
    questions = find_questions(case)
    summary = {
        "case_id": find_case_id(case) or "unknown",
        "questions": questions,
        "output_contract": find_contract(case),
        "case_concepts": find_concepts(case),
        "case_queries_count": len(find_queries(case)),
        "case_queries": [
            {"query_id": q.get("query_id") or q.get("id") if isinstance(q, dict) else "",
             "query": (q.get("query") or q.get("query_string") or q.get("text") or "") if isinstance(q, dict) else str(q),
             "database": (q.get("database") or q.get("source") or q.get("db") or "") if isinstance(q, dict) else "",
             "n_results": len(q.get("results") or q.get("records") or q.get("hits") or []) if isinstance(q, dict) else 0}
            for q in find_queries(case)][:50],
        "case_subquestions": find_subquestions(case),
        "case_databases": case.get("databases") or case.get("sources") if isinstance(case, dict) else [],
        "case_time_range": {k: case.get(k) for k in ("time_range", "year_from", "year_to", "from_year",
                                                     "to_year", "date_from", "date_to") if isinstance(case, dict) and k in case},
        "top_level_keys": list(case.keys())[:40] if isinstance(case, dict) else [],
        "files": files, "task_md_chars": len(task_md), "task_md_head": task_md[:3000],
    }
    L.write_json(work / "case_summary.json", summary)
    print("READ_CASE case_id=%s questions=%d contract_keys=%s files=%d case_queries=%d concepts=%d" % (
        summary["case_id"], len(questions), ",".join(summary["output_contract"].keys()) or "-",
        len(files), summary["case_queries_count"], len(summary["case_concepts"])))
    for q in questions[:5]:
        print("  question=%s" % q[:200])
    for f in files:
        print("  file=%s bytes=%d %s" % (f["file"], f["bytes"],
                                         ("keys=" + ",".join(f.get("top_keys", [])[:8])) if f.get("top_keys") else ""))
    for q in summary["case_queries"][:10]:
        print("  case_query=%s db=%s n_results=%d :: %s" % (q["query_id"], q["database"], q["n_results"], q["query"][:140]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
