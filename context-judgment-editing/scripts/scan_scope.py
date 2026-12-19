#!/usr/bin/env python3
"""Scan the document for author edit scope / lock requirements.

The scan only *surfaces* statements (with paragraph locators). Interpretation is
done by the Skill agent: which candidates are in scope, which text is locked,
and which sections may not be edited. Never silently assumes a scope.

Usage: python3 scan_scope.py --work /app/work
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from auditlib import read_json, write_json

SCOPE_KEYWORDS = [
    "作者编辑范围", "编辑范围", "作者要求", "作者说明", "修改范围", "处理范围", "授权范围",
    "锁定", "不得改", "不得修改", "不得删改", "不得改动", "不要改", "不可改", "禁止修改",
    "保持原文", "原样保留", "原文保留", "不得改写", "不改写", "不得增删", "只处理", "仅限",
    "只允许", "仅限于", "范围：", "范围:", "不参与修改", "无需修改", "不作修改", "保留原样",
    "仅修改", "只需", "只对", "不得调整", "不予修改", "保持不动", "一字不改", "逐字",
]
LOCK_MARKERS = ["【锁定】", "[锁定]", "（锁定）", "(锁定)", "锁定段落", "锁定：", "锁定:", "LOCKED", "locked"]


def scan(doc: dict) -> dict:
    blocks = doc.get("blocks", [])
    statements = []
    lock_paras = []
    for i, b in enumerate(blocks):
        text = b.get("text", "") or ""
        hit_words = [k for k in SCOPE_KEYWORDS if k in text]
        if hit_words:
            statements.append(
                {
                    "paragraph_index": b["index"],
                    "text": text,
                    "keywords": hit_words,
                    "in_table": bool(b.get("in_table")),
                    "heading": bool(b.get("heading")),
                }
            )
        if any(m in text for m in LOCK_MARKERS):
            lock_paras.append({"paragraph_index": b["index"], "text": text})

    # adjacent context for each statement (previous / next block) helps the agent
    for s in statements:
        idx = s["paragraph_index"]
        s["prev_block"] = blocks[idx - 1]["text"] if idx > 0 else ""
        s["next_block"] = blocks[idx + 1]["text"] if idx + 1 < len(blocks) else ""

    # possible explicit numeric paragraph locks, e.g. "第3段锁定" / "锁定第2-4段"
    numeric_locks = []
    for s in statements:
        text = s["text"]
        if "锁定" not in text and "不得" not in text:
            continue
        for m in re.finditer(r"第\s*([0-9一二三四五六七八九十]+)\s*(?:[—\-~至到]\s*([0-9一二三四五六七八九十]+)\s*)?段", text):
            numeric_locks.append(
                {
                    "statement_index": s["paragraph_index"],
                    "range": m.group(0),
                    "text": text,
                }
            )

    return {
        "statement_count": len(statements),
        "statements": statements,
        "lock_marker_paragraphs": lock_paras,
        "numeric_paragraph_locks": numeric_locks,
        "note": (
            "Statements are raw evidence. The agent must read them and apply the "
            "author scope / locks to every candidate; when ambiguous, mark uncertainty "
            "and keep the manuscript text unchanged."
        ),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args(argv)
    work = Path(args.work)
    doc = read_json(work / "document.json")
    if not doc:
        print("document.json missing: run read_docx.py first")
        return 2
    scope = scan(doc)
    write_json(work / "scope.json", scope)
    print(f"scope statements: {scope['statement_count']}  lock markers: {len(scope['lock_marker_paragraphs'])}")
    for s in scope["statements"][:12]:
        print(f"  [¶{s['paragraph_index']}] {s['text'][:110]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
