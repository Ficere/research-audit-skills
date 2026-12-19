#!/usr/bin/env python3
"""Extract every input document into [bNNNN] blocks (file + page/paragraph/line locator)
and dump case.json into readable facts/tables. Writes materials.txt, blocks.json,
materials.json, doc_index.json, case.pretty.json, case_facts.txt.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import (extract_documents, iter_leaves, json_tables, print_materials_summary, read_json,
                    write_json, write_text)  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    inp, work = Path(a.input), Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    manifest = read_json(work / "input_manifest.json", {}) or {}
    summary = extract_documents(inp, work)
    print_materials_summary(summary)
    blocks = read_json(work / "blocks.json", []) or []

    # doc index
    by_file = {}
    for b in blocks:
        e = by_file.setdefault(b["file"], {"file": b["file"], "kind": b["kind"], "blocks": [],
                                           "locators": [], "chars": 0})
        e["blocks"].append(b["id"])
        if b["locator"] not in e["locators"]:
            e["locators"].append(b["locator"])
        e["chars"] += len(b["text"])
    for f in summary.get("files", []):
        e = by_file.setdefault(f["file"], {"file": f["file"], "kind": f["kind"], "blocks": [],
                                           "locators": [], "chars": 0})
        e["route"] = f["route"]
    doc_index = {"files": sorted(by_file.values(), key=lambda x: x["file"]),
                 "errors": summary.get("errors", []), "n_blocks": len(blocks)}
    write_json(work / "doc_index.json", doc_index)

    # case.json -> pretty + facts + tables
    case = read_json(inp / "case.json", {}) or {}
    write_json(work / "case.pretty.json", case)
    lines = []
    for path, val in iter_leaves(case):
        sval = json.dumps(val, ensure_ascii=False) if not isinstance(val, str) else val
        lines.append(f"{path} = {sval[:600]}")
    tables = json_tables(case)
    tlines = []
    for t in tables:
        rows = t["rows"]
        keys = sorted({k for r in rows[:20] for k in r.keys()})
        if not rows:
            continue
        tlines.append(f"TABLE {t['path']} rows={len(rows)} columns={keys}")
        for r in rows[:5]:
            tlines.append("  " + json.dumps(r, ensure_ascii=False)[:500])
        if len(rows) > 5:
            tlines.append(f"  ... ({len(rows)-5} more rows in case.json)")
        lines.append(f"[TABLE] {t['path']} rows={len(rows)} columns={keys}")
    write_text(work / "case_facts.txt", "# case.json leaves\n\n" + "\n".join(lines) + "\n\n# tables\n\n" + "\n".join(tlines) + "\n")

    print(f"CASE_FACTS: {len(lines)} lines -> case_facts.txt; TABLES: {len(tables)}")
    for t in tables[:20]:
        print(f"  TABLE {t['path']} rows={len(t['rows'])}")
    for e in summary.get("errors", []):
        print(f"EXTRACT_ERROR: {e['file']}: {e['error']}")
    qs = read_json(work / "questions.json", []) or []
    if qs:
        print(f"QUESTIONS: {len(qs)} declared in case.json (see questions.json)")
    else:
        print("QUESTIONS: none declared in case.json; read task.md to enumerate the requested reading tasks")
    print("NEXT: read task.md + case_facts.txt + materials.txt, then write reading_plan.json and answers.json")
    print("HINT: python3 scripts/find_evidence.py --work $W --query \"<terms>\" --top 5")


if __name__ == "__main__":
    main()
