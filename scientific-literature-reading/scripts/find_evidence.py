#!/usr/bin/env python3
"""Locate evidence blocks for answering a reading question.

  python3 find_evidence.py --work W --query "cold tolerance field trial" --top 5
  python3 find_evidence.py --work W --grep "p\\s*[<=>]\\s*0\\.0" --file paper_a
  python3 find_evidence.py --work W --page 3 --top 8
  python3 find_evidence.py --work W --show b0007
  python3 find_evidence.py --work W --list-files

Always cite the returned [bNNNN] id + file + locator and copy the quote verbatim.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import read_json, resolve_quotes, tokenize  # noqa: E402


def snippet(text, q, width=220):
    if not q:
        return text[:width] + ("..." if len(text) > width else "")
    low = text.lower()
    idx = low.find(q.lower())
    if idx < 0:
        return text[:width] + ("..." if len(text) > width else "")
    s = max(0, idx - width // 3)
    e = min(len(text), idx + len(q) + width)
    return ("..." if s > 0 else "") + text[s:e] + ("..." if e < len(text) else "")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--query", action="append", default=[])
    ap.add_argument("--file", default=None)
    ap.add_argument("--page", type=int, default=None)
    ap.add_argument("--grep", default=None)
    ap.add_argument("--show", default=None)
    ap.add_argument("--list-files", action="store_true")
    ap.add_argument("--top", type=int, default=5)
    a = ap.parse_args()
    work = Path(a.work)
    blocks = read_json(work / "blocks.json", []) or []
    if not blocks:
        print("ERROR: blocks.json missing/empty; run extract_docs.py first")
        sys.exit(1)

    if a.show:
        for b in blocks:
            if b["id"] == a.show:
                print(f"[{b['id']}] file={b['file']} locator={b['locator']} kind={b.get('kind')} chars={len(b['text'])}")
                print(b["text"])
                return
        print(f"ERROR: block {a.show} not found")
        sys.exit(1)

    if a.list_files:
        seen = {}
        for b in blocks:
            seen.setdefault(b["file"], {"blocks": 0, "locators": set(), "kind": b.get("kind")})
            seen[b["file"]]["blocks"] += 1
            seen[b["file"]]["locators"].add(b["locator"])
        for f, info in sorted(seen.items()):
            locs = sorted(info["locators"])
            print(f"{f}: kind={info['kind']} blocks={info['blocks']} locators={locs[:8]}{'...' if len(locs) > 8 else ''}")
        return

    cands = blocks
    if a.file:
        cands = [b for b in cands if a.file.lower() in b["file"].lower()]
    if a.page is not None:
        cands = [b for b in cands if b["locator"] in (f"p.{a.page}", f"page {a.page}", f"page.{a.page}") or
                 b["locator"].startswith(f"p.{a.page}")]

    if a.grep:
        try:
            rx = re.compile(a.grep, re.I | re.S)
        except re.error as exc:
            print(f"ERROR: bad regex: {exc}")
            sys.exit(1)
        hits = [b for b in cands if rx.search(b["text"])]
        print(f"GREP {a.grep!r}: {len(hits)} matching blocks")
        for b in hits[:a.top]:
            m = rx.search(b["text"])
            ctx = b["text"][max(0, m.start() - 160):m.end() + 200] if m else b["text"][:260]
            print(f"[{b['id']}] {b['file']} | {b['locator']}\n    {ctx}")
        return

    q = " ".join(a.query).strip()
    if q:
        qlow = q.lower()
        literal = [b for b in cands if qlow in b["text"].lower()]
        if literal:
            print(f"LITERAL {q!r}: {len(literal)} blocks")
            for b in literal[:a.top]:
                print(f"[{b['id']}] {b['file']} | {b['locator']}\n    {snippet(b['text'], q)}")
            return
        toks = tokenize(q)
        ranked = resolve_quotes(cands, toks, top=a.top)
        print(f"RANKED tokens={sorted(set(toks))[:20]}: {len(ranked)} blocks")
        for score, b in ranked:
            print(f"[{b['id']}] {b['file']} | {b['locator']} score={score:.2f}\n    {snippet(b['text'], qlow)}")
        if not ranked:
            print("(no lexical hits; try fewer/different terms or --grep)")
        return

    print(f"BLOCKS: {len(cands)} (use --query/--grep/--page/--show/--list-files)")
    for b in cands[:a.top]:
        print(f"[{b['id']}] {b['file']} | {b['locator']} | {b['text'][:160]}")


if __name__ == "__main__":
    main()
