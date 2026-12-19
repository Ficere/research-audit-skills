#!/usr/bin/env python3
"""make_request.py — draft work/request.json from the case (seed, targets, depth, terms).

The draft is a starting point only: read task.md, then edit work/request.json (seed, directions,
depth, targets, query_terms) before running trace_graph.py. An existing request.json is never
overwritten unless --force is given.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import citationlib as L

REQ_KEYS = ("trace_request", "traceRequest", "tracing_request", "request")


def pick_seed(case, summary):
    spec = summary.get("seed_spec")
    if spec:
        return spec
    if isinstance(case, dict):
        for k in ("seed", "seed_paper", "seed_work", "start_work", "anchor"):
            if isinstance(case.get(k), (dict, str)):
                return case[k]
        for rk in REQ_KEYS:
            r = case.get(rk)
            if isinstance(r, dict) and r.get("seed"):
                return r["seed"]
    hints = summary.get("seed_hints") or []
    if hints:
        h = hints[0]
        out = {}
        for kind in ("doi", "pmid", "pmcid", "arxiv", "openalex", "s2", "corpusid"):
            if h.get(kind):
                out[kind] = h[kind]
        if h.get("title"):
            out["title"] = h["title"]
        if h.get("year"):
            out["year"] = h["year"]
        if h.get("first_author"):
            out["first_author"] = h["first_author"]
        if out:
            return out
    return None


def pick_targets(case, summary):
    if isinstance(case, dict):
        for rk in REQ_KEYS:
            r = case.get(rk)
            if isinstance(r, dict) and r.get("targets"):
                return r["targets"]
        for k in ("targets", "target_works", "trace_targets", "paths"):
            v = case.get(k)
            if isinstance(v, list):
                return v
    out = []
    for h in (summary.get("target_hints") or [])[:8]:
        t = {}
        for kind in ("doi", "pmid", "pmcid", "arxiv", "openalex", "s2", "corpusid"):
            if h.get(kind):
                t[kind] = h[kind]
        if h.get("title"):
            t["title"] = h["title"]
        if t:
            out.append(t)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    w = Path(a.work)
    req_path = w / "request.json"
    if req_path.exists() and not a.force:
        print("REQUEST exists (%s); edit it directly or pass --force to regenerate" % req_path)
        return 0
    case = L.read_json(Path(a.input) / "case.json") or {}
    summary = L.read_json(w / "case_summary.json") or {}
    base = {}
    if isinstance(case, dict):
        for rk in REQ_KEYS:
            if isinstance(case.get(rk), dict):
                base = dict(case[rk])
                break
    seed = pick_seed(case, summary) or base.get("seed")
    targets = pick_targets(case, summary) or base.get("targets") or []
    depth = base.get("depth") or {"backward": 2, "forward": 1}
    if isinstance(case, dict):
        d = case.get("depth") or case.get("max_depth")
        if isinstance(d, int):
            depth = {"backward": d, "forward": d}
        elif isinstance(d, dict):
            depth = {"backward": int(d.get("backward", 2)), "forward": int(d.get("forward", 1))}
    question = base.get("question") or summary.get("question") or ""
    terms = base.get("query_terms") or []
    if not terms:
        seed_title = ""
        if isinstance(seed, dict):
            seed_title = seed.get("title", "")
        elif summary.get("seed_hints"):
            seed_title = summary["seed_hints"][0].get("title", "")
        toks = L.tokenize(str(question) + " " + seed_title)
        seen, uniq = set(), []
        for t in toks:
            if t not in seen:
                seen.add(t)
                uniq.append(t)
        terms = uniq[:16]
    req = {
        "case_id": summary.get("case_id") or (case.get("case_id") if isinstance(case, dict) else "") or "unknown",
        "question": question,
        "seed": seed,
        "directions": base.get("directions") or ["backward", "forward"],
        "depth": depth,
        "max_nodes": int(base.get("max_nodes", 80)),
        "max_branch": int(base.get("max_branch", 12)),
        "targets": targets,
        "query_terms": terms,
        "max_related": int(base.get("max_related", 25)),
    }
    L.write_json(req_path, req)
    print("REQUEST written %s seed=%s targets=%d depth=%s terms=%s" % (
        req_path, json.dumps(seed, ensure_ascii=False)[:120] if seed else "-",
        len(targets), json.dumps(depth, ensure_ascii=False), ",".join(terms[:8])))
    if not seed:
        print("REQUEST_WARN no seed detected — edit work/request.json and set seed before tracing")
    return 0


if __name__ == "__main__":
    sys.exit(main())
