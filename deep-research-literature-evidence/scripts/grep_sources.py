#!/usr/bin/env python3
"""Search extracted source blocks for candidate quotes with exact locators.

Usage:
    python3 scripts/grep_sources.py --work /app/work --query "retention spaced"
    python3 scripts/grep_sources.py --work /app/work --query "retention|spacing" --regex
    python3 scripts/grep_sources.py --work /app/work --record R1 --source S2

Prints up to --limit candidate sentences/passages: source_id, record link, locator
(block id / page), the matched sentence and its paragraph. Use the printed text
verbatim (same characters) in analysis.json quotes to pass verbatim validation.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from common import load_json, normalize_space


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--query", default="")
    ap.add_argument("--regex", action="store_true")
    ap.add_argument("--source", default="")
    ap.add_argument("--record", default="")
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    work = Path(a.work)
    brief = load_json(work / "case_brief.json", {}) or {}
    docs = load_json(work / "extracted" / "documents.json", []) or []
    records = load_json(work / "extracted" / "records.json", []) or []
    src_by_rec = {r["record_id"]: r.get("source_id", "") for r in records}
    allow_sources = set()
    if a.record:
        allow_sources.add(src_by_rec.get(a.record, ""))
    if a.source:
        allow_sources.add(a.source)
    allow_sources.discard("")

    terms = []
    if a.query:
        if a.regex:
            terms = [a.query]
        else:
            terms = [t for t in re.split(r"\s+", a.query) if t]
    results = []
    for d in docs:
        if allow_sources and d["source_id"] not in allow_sources:
            continue
        for b in d["blocks"]:
            text = b["text"]
            if terms:
                if a.regex:
                    if not re.search(terms[0], text, re.I):
                        continue
                else:
                    if not all(re.search(re.escape(t), text, re.I) for t in terms):
                        continue
            # candidate sentences / lines
            for sent in re.split(r"(?<=[.!?。！？])\s+|\n+", text):
                sent = sent.strip()
                if not sent:
                    continue
                if terms and not a.regex and not all(re.search(re.escape(t), sent, re.I)
                                                    for t in terms):
                    continue
                results.append({
                    "source_id": d["source_id"], "title": d["title"],
                    "block_id": b["block_id"], "page": b.get("page"),
                    "locator": ({"type": "page", "value": b["page"]} if b.get("page")
                                else {"type": "block", "value": b["block_id"]}),
                    "sentence": sent,
                    "record_ids": [r["record_id"] for r in records
                                   if r.get("source_id") == d["source_id"]],
                    "paragraph_chars": len(text),
                })
                if len(results) >= a.limit:
                    break
            if len(results) >= a.limit:
                break
        if len(results) >= a.limit:
            break

    for i, r in enumerate(results, 1):
        loc = (f"page {r['page']}" if r["page"] else r["block_id"])
        print(f"[{i}] {r['source_id']} ({r['title']}) @ {loc} records={','.join(r['record_ids'])}")
        print("    " + normalize_space(r["sentence"])[:500])
    if not results:
        print("NO MATCH. Check spelling/language; try --regex or fewer terms; "
              "read extracted/documents.json for exact wording.")
    if a.out:
        Path(a.out).write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n",
                               encoding="utf-8")
        print("candidates written:", a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
