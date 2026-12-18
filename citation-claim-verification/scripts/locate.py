#!/usr/bin/env python3
"""Find verbatim text in extracted sources and resolve evidence locators.

Usage:
  python3 locate.py --sources $W/sources.json --search "exact phrase"
  python3 locate.py --sources $W/sources.json --block S1:p2:b0007
  python3 locate.py --sources $W/sources.json --locator S1:p2:b0007 --quote "cited words"
  python3 locate.py --sources $W/sources.json --grep "regex"

Prints locators `S<source>:p<page>:b<block>` + a short excerpt so the agent can
copy them into audit.json without hand-counting.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from srclib import jload, norm_quote, norm_ws, quote_in_text


def parse_locator(loc: str):
    parts = loc.split(":")
    if len(parts) < 2:
        return None
    sid = parts[0]
    bid = parts[-1]
    page = None
    for p in parts[1:-1]:
        if p.startswith("p") and p[1:].isdigit():
            page = int(p[1:])
    return sid, page, bid


def excerpt(text: str, start: int, end: int, pad: int = 90):
    a = max(0, start - pad)
    b = min(len(text), end + pad)
    return ("..." if a else "") + text[a:b] + ("..." if b < len(text) else "")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sources", default="/app/work/sources.json")
    ap.add_argument("--search", default="")
    ap.add_argument("--grep", default="")
    ap.add_argument("--block", default="")
    ap.add_argument("--locator", default="")
    ap.add_argument("--quote", default="")
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--context", type=int, default=2)
    a = ap.parse_args()
    src = jload(Path(a.sources))
    if not src:
        raise SystemExit(f"cannot read {a.sources}; run extract_sources.py first")
    index = src.get("block_index", {})

    if a.block:
        rec = index.get(a.block.split(":")[-1])
        if not rec:
            raise SystemExit(f"block not found: {a.block}")
        print(f"[{rec['source_id']}:p{rec['page']}:{rec['block_id']}] {rec['text']}")
        return

    if a.locator:
        parsed = parse_locator(a.locator)
        if not parsed:
            raise SystemExit(f"bad locator: {a.locator}")
        sid, page, bid = parsed
        rec = index.get(bid)
        if not rec:
            raise SystemExit(f"locator not found: {a.locator}")
        ok_id = rec["source_id"] == sid and (page is None or rec["page"] == page)
        print(f"[{rec['source_id']}:p{rec['page']}:{rec['block_id']}] source_page_match={ok_id}")
        print(rec["text"])
        if a.quote:
            print("quote_in_block=", quote_in_text(a.quote, rec["text"]))
            if not quote_in_text(a.quote, rec["text"]):
                raise SystemExit(2)
        return

    if a.search:
        q = norm_quote(a.search)
        hits = 0
        for rec in src.get("sources", []):
            for pg in rec.get("pages", []):
                for b in pg.get("blocks", []):
                    ntext = norm_quote(b["text"])
                    if q and q in ntext:
                        hits += 1
                        print(f"[{rec['source_id']}:p{pg['page']}:{b['block_id']}] {b['text'][:400]}")
                        if hits >= a.limit:
                            print(f"... limit {a.limit} reached")
                            return
        if not hits:
            print("NO_MATCH; try shorter words, --grep, or check quote spelling")
        return

    if a.grep:
        rx = re.compile(a.grep, flags=re.I)
        hits = 0
        for rec in src.get("sources", []):
            for pg in rec.get("pages", []):
                for b in pg.get("blocks", []):
                    m = rx.search(b["text"])
                    if m:
                        hits += 1
                        print(f"[{rec['source_id']}:p{pg['page']}:{b['block_id']}] {excerpt(b['text'], m.start(), m.end())}")
                        if hits >= a.limit:
                            print(f"... limit {a.limit} reached")
                            return
        if not hits:
            print("NO_MATCH")
        return

    # default: list sources/pages/blocks
    for rec in src.get("sources", []):
        print(f"{rec['source_id']} {rec['path']} pages={len(rec.get('pages', []))} "
              f"route={rec.get('route')} errors={len(rec.get('errors', []))}")
    print("blocks", len(index))


if __name__ == "__main__":
    main()
