#!/usr/bin/env python3
"""Run BM25 retrieval for every question in the case (or given queries).

Searches all indexed chunks by default, tagging superseded/restricted status so
the Agent can decide. Questions that explicitly ask for the current version get
a current-only filter automatically unless a search_plan.json overrides it.
Writes <work>/search_results.json.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from libqa import BM25, asks_current_question, match_words, now_iso, read_json, tokenize, write_json  # noqa: E402

CURRENT_STATUS = {"current", "current_inferred", "unknown"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--query", action="append", default=[])
    ap.add_argument("--top-k", type=int, default=8)
    ap.add_argument("--current-only", action="store_true", default=False)
    a = ap.parse_args()
    root, work = Path(a.input), Path(a.work)
    manifest = read_json(work / "input_manifest.json", {}) or {}
    index = read_json(work / "index.json", {}) or {}
    plan = read_json(work / "search_plan.json", {}) or {}
    chunks = index.get("chunks", [])

    queries = []
    for q in manifest.get("questions", []):
        queries.append({"question_id": q.get("question_id"), "query": q.get("question", ""),
                        "asks_current": None, "current_only": None})
    for i, q in enumerate(a.query):
        queries.append({"question_id": f"ADHOC{i+1}", "query": q, "asks_current": None, "current_only": None})
    plan_by_q = {str(q.get("question_id")): q for q in (plan.get("queries") or []) if isinstance(q, dict)}

    bm25 = BM25([tokenize(c["text"] + " " + c.get("title", "")) for c in chunks]) if chunks else None
    results = []
    for q in queries:
        pq = plan_by_q.get(str(q["question_id"]), {})
        text = pq.get("query") or q["query"]
        low = text.lower()
        asks_current = asks_current_question(text)
        cur_only = pq.get("current_only")
        if cur_only is None:
            cur_only = a.current_only or asks_current
        if q.get("asks_current") is not None and pq.get("current_only") is None:
            cur_only = bool(q["asks_current"]) if cur_only is None else cur_only
        k = int(pq.get("top_k") or a.top_k)
        qtok = tokenize(text)
        scored = []
        for i, c in enumerate(chunks):
            if cur_only and c.get("version_status") not in CURRENT_STATUS:
                continue
            sc = bm25.score(qtok, i) if bm25 else 0.0
            if sc > 0:
                scored.append((sc, c))
        scored.sort(key=lambda t: (-t[0], t[1]["chunk_id"]))
        hits = []
        for sc, c in scored[:k]:
            hits.append({"chunk_id": c["chunk_id"], "doc_id": c["doc_id"], "file": c["file"],
                         "title": c.get("title"), "version": c["version"],
                         "version_status": c["version_status"], "locator": c["locator"],
                         "score": round(sc, 5), "text_preview": c["text"][:400],
                         "is_superseded": str(c["version_status"]).startswith("superseded"),
                         "is_duplicate": bool(c.get("duplicate_of"))})
        results.append({"question_id": q["question_id"], "query": text,
                        "asks_current": asks_current, "filters": {"current_only": bool(cur_only)},
                        "terms": sorted(set(qtok))[:30], "n_hits": len(hits), "hits": hits,
                        "no_hit": len(hits) == 0})
    out = {"generated_at": now_iso(), "case_id": manifest.get("case_id"),
           "queries": results,
           "summary": {"queries": len(results), "no_hit": sum(1 for r in results if r["no_hit"])}}
    write_json(work / "search_results.json", out)
    print("SEARCH " + json.dumps({
        "summary": out["summary"],
        "top": [{"q": r["question_id"], "current_only": r["filters"]["current_only"],
                 "hits": [(h["locator"], h["version_status"], h["score"]) for h in r["hits"][:3]]}
                for r in results],
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
