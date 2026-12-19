#!/usr/bin/env python3
"""read_case.py — read /input/case.json + task.md and write work/case_summary.json.

Reports: case_id, output_contract, input inventory (kind/sha256/keys), question text,
seed hints and target hints. Never treats the top-level case dict itself as a bibliographic work.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import citationlib as L

CASE_ID_KEYS = ("case_id", "caseId", "id", "task_id", "taskId", "name")
QUESTION_KEYS = ("question", "research_question", "researchQuestion", "objective", "topic", "query", "prompt")
CONTRACT_KEYS = ("output_contract", "outputContract", "contract", "required_outputs", "deliverables", "outputs")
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


def find_question(case) -> str:
    if not isinstance(case, dict):
        return ""
    for k in QUESTION_KEYS:
        v = case.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    for v in case.values():
        if isinstance(v, dict):
            for k in QUESTION_KEYS:
                vv = v.get(k)
                if isinstance(vv, str) and vv.strip():
                    return vv.strip()
    return ""


def hint_from_work(o: dict, path: str) -> dict:
    ids = L.extract_ids(o)
    item = {"path": path or "/", "ids": ids, "title": L.extract_title(o), "year": L.extract_year(o),
            "first_author": L.first_author_surname(o)}
    for kind in ("doi", "pmid", "pmcid", "arxiv", "openalex", "s2", "corpusid"):
        if ids.get(kind):
            item[kind] = ids[kind]
    return item


def find_hints(case, seed_words, target_words, limit=12):
    hints = []

    def walk(o, path):
        if isinstance(o, dict):
            low = path.lower()
            if (any(w in low for w in seed_words) or any(w in low for w in target_words)) and (
                    L.looks_like_work(o) or any(k in o for k in ("doi", "DOI", "title", "arxiv", "pmid", "openalex"))):
                if path not in ("", "/"):
                    hints.append(hint_from_work(o, path))
            for k, v in o.items():
                walk(v, path + "/" + str(k))
        elif isinstance(o, list):
            for i, x in enumerate(o):
                walk(x, path + "/" + str(i))

    walk(case, "")
    seeds = [h for h in hints if any(w in h["path"].lower() for w in seed_words)]
    targets = [h for h in hints if any(w in h["path"].lower() for w in target_words)]
    return seeds[:limit], targets[:limit]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    inp = Path(a.input)
    work = Path(a.work)
    L.ensure_dir(work)
    case = L.read_json(inp / "case.json") or {}
    task_md = ""
    for name in ("task.md", "TASK.md", "README.md"):
        p = inp / name
        if p.exists() and p.is_file():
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
    seed_spec = None
    if isinstance(case, dict):
        for k in ("seed", "seed_paper", "seed_work", "seed_doi", "seed_id", "start_work", "anchor"):
            v = case.get(k)
            if isinstance(v, (str, dict)):
                seed_spec = v
                break
    seed_hints, target_hints = find_hints(
        case, ("seed", "start", "root", "anchor", "focus"), ("target", "path", "connect", "link_to", "to_work"))
    question = find_question(case)
    if not question:
        for line in task_md.splitlines():
            if any(w in line.lower() for w in ("research question", "question", "问题")):
                if 8 <= len(line.strip()) <= 300:
                    question = line.strip()
                    break
    summary = {
        "case_id": find_case_id(case) or "unknown",
        "question": question,
        "output_contract": find_contract(case),
        "seed_spec": seed_spec,
        "seed_hints": seed_hints,
        "target_hints": target_hints,
        "top_level_keys": list(case.keys())[:40] if isinstance(case, dict) else [],
        "files": files,
        "task_md_chars": len(task_md),
        "task_md_head": task_md[:3000],
    }
    L.write_json(work / "case_summary.json", summary)
    print("READ_CASE case_id=%s contract_keys=%s files=%d seed_hints=%d target_hints=%d task_md_chars=%d" % (
        summary["case_id"], ",".join(summary["output_contract"].keys()) or "-", len(files),
        len(seed_hints), len(target_hints), len(task_md)))
    for f in files:
        print("  file=%s bytes=%d %s" % (f["file"], f["bytes"],
                                         ("keys=" + ",".join(f.get("top_keys", [])[:8])) if f.get("top_keys") else ""))
    if seed_spec:
        print("  seed_spec=%s" % json.dumps(seed_spec, ensure_ascii=False)[:200])
    for h in seed_hints[:5]:
        print("  seed_hint=%s" % json.dumps(h, ensure_ascii=False)[:200])
    return 0


if __name__ == "__main__":
    sys.exit(main())
