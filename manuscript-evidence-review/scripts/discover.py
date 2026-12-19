#!/usr/bin/env python3
"""Step 0: inventory the case input, extract case_id / output_contract / task statement (manuscript review variant).

Usage:
  python3 scripts/discover.py --input /input --output /app/output [--work /app/work]

Writes <output>/input_manifest.json and prints a compact JSON summary:
  {case_id, case_json, contract_fields, contract, task_md, files:[{path,bytes,sha256,kind}]}
Never modifies the input. Read-only.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (SKILL_NAME, SKILL_VERSION, contract_fields, ensure_dir,  # noqa: E402
                    find_case_id, read_case, sha256_file, write_json)

KIND_BY_EXT = {
    ".csv": "table", ".tsv": "table", ".tab": "table", ".json": "json", ".jsonl": "jsonl",
    ".md": "document", ".txt": "document", ".rst": "document", ".html": "document",
    ".sqlite": "sqlite", ".db": "sqlite", ".sqlite3": "sqlite", ".sql": "sql",
    ".py": "code", ".yaml": "config", ".yml": "config", ".toml": "config",
    ".pdf": "pdf", ".docx": "office", ".xlsx": "office", ".xls": "office",
    ".xml": "xml", ".parquet": "parquet", ".npy": "array", ".npz": "array",
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--output", default="/app/output")
    ap.add_argument("--work", default="")
    a = ap.parse_args()

    inp = Path(a.input)
    out = ensure_dir(a.output)
    files = []
    for p in sorted(inp.rglob("*")):
        if not p.is_file() or any(part.startswith(".") for part in p.relative_to(inp).parts):
            continue
        files.append({
            "path": str(p.relative_to(inp)).replace("\\", "/"),
            "bytes": p.stat().st_size,
            "sha256": sha256_file(p),
            "kind": KIND_BY_EXT.get(p.suffix.lower(), "other"),
        })

    case, case_path = read_case(inp)
    case_id = find_case_id(case)
    contract = case.get("output_contract") if isinstance(case, dict) else None
    if contract is None and isinstance(case, dict):
        for k in ("contract", "outputContract", "outputs", "required_output"):
            if k in case:
                contract = case[k]
                break
    fields = contract_fields(contract) if contract is not None else []

    task_md = ""
    for name in ("task.md", "task.txt", "README.md"):
        p = inp / name
        if p.exists():
            task_md = p.read_text(encoding="utf-8", errors="replace")
            break

    # Heuristic hints from the task statement (read-only; never replaces reading it).
    hints = {
        "mentions_sql": bool(re.search(r"\b(SQL|sqlite|query|查询)\b", task_md)),
        "mentions_clean": bool(re.search(r"(清洗|clean|缺失|missing|去重|duplicate)", task_md, re.I)),
        "mentions_stats": bool(re.search(r"(统计|检验|回归|相关|regression|correlation|t-test|ANOVA)", task_md, re.I)),
        "mentions_plot": bool(re.search(r"(可视|图|figure|plot|chart|SVG)", task_md, re.I)),
        "output_contract_present": contract is not None,
    }

    manifest = {
        "skill": {"name": SKILL_NAME, "version": SKILL_VERSION},
        "case_id": case_id,
        "case_json": case_path,
        "input_dir": str(inp),
        "files": files,
        "output_contract_raw": contract,
        "contract_fields": fields,
        "task_md_chars": len(task_md),
        "hints": hints,
        "note": "output_contract is authoritative: every listed field must appear in result.json.",
    }
    write_json(out / "input_manifest.json", manifest)
    # A readable dump of case.json so the agent can inspect nested descriptions.
    if case:
        write_json(out / "case_input.json", case)
    print(json.dumps({
        "case_id": case_id,
        "case_json": case_path,
        "contract_fields": fields,
        "contract": contract,
        "files": files,
        "task_md_chars": len(task_md),
        "hints": hints,
    }, ensure_ascii=False, indent=2))
    if not case:
        print("WARN: no case.json found under input; result.json must still carry case_id from task.md",
              file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
