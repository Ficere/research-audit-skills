#!/usr/bin/env python3
"""Locate a section / figure / table / formula / text fingerprint on captured
pages or PDFs, returning reproducible anchors.

A locator looks like:  P1:b0007@120-168   (HTML page P1, block b0007, char range)
                       S2:p3:b0011@0-410  (PDF source S2, page 3, block b0011)
and is always emitted together with the exact quote, the section, DOM path (HTML)
and a context fingerprint so it can be re-verified after reopening.

Usage:
  python3 locate_target.py --work /app/work --target "Figure 2" --kind figure
  python3 locate_target.py --work /app/work --target "we observed a 2.3-fold increase"
  python3 locate_target.py --work /app/work --from-brief        # all targets in case.json
Writes/merges <work>/locators.json. Read-only with respect to inputs.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys

sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from srclib import jdump, jload, norm_quote, norm_ws

FIG_RX = re.compile(r"^(?:supplementary\s+)?(fig(?:ure)?\.?|scheme|chart)\s*([A-Za-z]?\d+[A-Za-z]?)\b", re.I)
TAB_RX = re.compile(r"^(?:supplementary\s+)?(tab(?:le)?\.?)\s*([A-Za-z]?\d+[A-Za-z]?)\b", re.I)
SEC_RX = re.compile(r"^(?:section\s+|§\s*)?(\d+(?:\.\d+)*)?\s*([A-Z][A-Za-z\- ]{2,60})$")
EQ_RX = re.compile(r"^(?:equation|eq\.?)\s*\(?(\d+[A-Za-z]?)\)?$", re.I)
PAGE_RX = re.compile(r"^(?:page|p\.?)\s*(\d+)$", re.I)


def fingerprint(text):
    t = norm_ws(text)
    return {"prefix": t[:80], "tokens": len(t.split()), "sha1": hashlib.sha1(t.encode("utf-8")).hexdigest()[:16],
            "chars": len(t)}


def units_from(work: Path):
    units = []
    pages = jload(work / "pages.json", []) or []
    for p in pages:
        if p.get("parse_error"):
            continue
        pid = p["page_id"]
        for b in p.get("blocks", []):
            units.append({
                "source_type": "html_block", "source_id": pid, "page": 1,
                "page_id": pid, "block_id": b["block_id"], "text": b["text"],
                "section": b.get("section", ""), "dom_path": b.get("dom_path", ""),
                "tag": b.get("tag", ""), "zone": "main", "label": p.get("label", ""),
                "container": "main",
            })
        for r in p.get("references", []):
            units.append({
                "source_type": "reference_entry", "source_id": pid, "page": 1, "page_id": pid,
                "block_id": f"ref#{r['index']}", "text": r["raw"], "section": "References",
                "dom_path": r.get("dom_path", ""), "tag": "li", "zone": "references",
                "label": p.get("label", ""), "container": r.get("container", ""),
            })
    sources = jload(work / "sources.json", {}) or {}
    sources = sources.get("sources", []) if isinstance(sources, dict) else sources
    for s in sources:
        if s.get("kind") != "document":
            continue  # HTML pages are handled above; JSON/CSV/task text are not locator space
        if not s.get("pages"):
            continue
        for pg in s.get("pages", []):
            for b in pg["blocks"]:
                units.append({
                    "source_type": "pdf_block", "source_id": s["source_id"], "page": pg["page"],
                    "page_id": s["source_id"], "block_id": b["block_id"], "text": b["text"],
                    "section": "", "dom_path": "", "tag": "p", "zone": "document",
                    "label": Path(s["path"]).name, "container": "pdf",
                })
    return units


def mk_unit_locator(u, start, end):
    anchor = f"{u['source_id']}:p{u['page']}:{u['block_id']}@{start}-{end}" if u["source_type"] == "pdf_block" \
        else f"{u['source_id']}:{u['block_id']}@{start}-{end}"
    return anchor


def score_unit(u, q, kind):
    text = u["text"]
    tq = norm_quote(q)
    if not tq:
        return 0.0, None
    ntext = norm_quote(text)
    score = 0.0
    span = None
    if kind in {"figure", "table"}:
        m = (FIG_RX if kind == "figure" else TAB_RX).match(text)
        if m:
            num = re.search(r"([A-Za-z]?\d+[A-Za-z]?)", q)
            if num and m.group(2).upper() == num.group(1).upper():
                score = 96
                span = (0, min(len(text), 200))
            else:
                score = 0.0
        if score == 0:
            score = 0.0
    elif kind == "section":
        if u["tag"] in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            if norm_quote(text) == tq or tq in norm_quote(text):
                score = 95
                span = (0, len(text))
            else:
                toks = set(re.findall(r"\w+", tq.lower()))
                ttoks = set(re.findall(r"\w+", text.lower()))
                if toks and len(toks & ttoks) / len(toks) >= 0.6:
                    score = 55
                    span = (0, len(text))
        elif u["source_type"] == "pdf_block":
            if re.match(r"^\s*(\d+(\.\d+)*\s+)?" + re.escape(q.strip()) + r"\b", text, re.I):
                score = 85
                span = (0, min(len(text), 120))
        elif tq in ntext and len(text) < 200:
            score = 50
            span = (0, len(text))
    elif kind == "formula":
        m = EQ_RX.match(q.strip())
        num = m.group(1) if m else (re.search(r"\d+", q).group(0) if re.search(r"\d+", q) else "")
        if num and re.search(r"(\(\s*" + re.escape(num) + r"\s*\)|\beq\.?\s*" + re.escape(num) + r"\b)", text, re.I):
            i = text.find("(" + num)
            score = 80
            span = (max(0, i - 80), min(len(text), i + 120)) if i >= 0 else (0, min(len(text), 200))
    elif kind == "page":
        return 0.0, None
    else:  # text / auto free-text
        if len(tq) >= 12 and tq in ntext:
            score = 88 if u["zone"] == "main" else 60
            idx = norm_ws(text).lower().find(norm_ws(q).lower())
            if idx >= 0:
                span = (idx, min(len(text), idx + len(norm_ws(q))))
            else:
                span = (0, min(len(text), 200))
        elif len(tq) >= 4 and tq in ntext:
            score = 62 if u["zone"] == "main" else 45
            span = (0, min(len(text), 200))
        else:
            qt = set(re.findall(r"\w+", tq.lower()))
            tt = set(re.findall(r"\w+", ntext.lower()))
            if qt and tt and len(qt) >= 3:
                cov = len(qt & tt) / len(qt)
                if cov >= 0.8:
                    score = 40 * cov
                    span = (0, min(len(text), 200))
    if u["zone"] == "main":
        score += 4
    elif u["zone"] in {"references", "sidebar"}:
        score -= 8
    return score, span


def make_candidate(u, score, span):
    start, end = span if span else (0, min(len(u["text"]), 200))
    start = max(0, min(start, len(u["text"])))
    end = max(start, min(end, len(u["text"])))
    quote = u["text"][start:end][:400]
    locator = mk_unit_locator(u, start, end)
    return {
        "score": round(score, 1), "source_type": u["source_type"], "source_id": u["source_id"],
        "page": u["page"], "block_id": u["block_id"], "anchor": locator,
        "quote": quote, "section": u.get("section", ""), "dom_path": u.get("dom_path", ""),
        "zone": u.get("zone"), "context_fingerprint": fingerprint(u["text"]),
        "block_chars": len(u["text"]), "label": u.get("label", ""),
        "reopen_check": {"anchor": locator, "quote": quote,
                         "fingerprint": fingerprint(u["text"])[:0] if False else {
                             "prefix": norm_ws(u["text"])[:80],
                             "sha1": hashlib.sha1(norm_ws(u["text"]).encode("utf-8")).hexdigest()[:16]}},
    }


def classify_kind(q, requested):
    if requested and requested != "auto":
        return requested
    qs = q.strip()
    if FIG_RX.match(qs):
        return "figure"
    if TAB_RX.match(qs):
        return "table"
    if EQ_RX.match(qs) or re.search(r"\b(equation|formula)\b", qs, re.I):
        return "formula"
    if PAGE_RX.match(qs):
        return "page"
    if SEC_RX.match(qs) or re.match(r"^(abstract|introduction|methods?|materials and methods|results?|"
                                    r"discussion|conclusions?|references|acknowledg\w*|appendix|"
                                    r"supplementary)\b", qs, re.I) and len(qs) < 60 and " " not in qs.strip():
        return "section"
    return "text"


def locate(query, kind, units, page_filter=""):
    kind = classify_kind(query, kind)
    if kind == "page":
        m = PAGE_RX.match(query.strip())
        pnum = int(m.group(1)) if m else 1
        cands = []
        for u in units:
            if u["page"] == pnum and u["block_id"].startswith("b"):
                score, span = 70.0, (0, min(len(u["text"]), 300))
                cands.append(make_candidate(u, score, span))
                break
        return {"target": query, "kind": kind, "status": "matched" if cands else "not_found",
                "page": pnum, "best": cands[0] if cands else None, "candidates": cands,
                "note": "page anchor points at the first block of the requested page; read the page "
                        "in full with the PDF text tool before quoting." if cands else "page not found"}
    scored = []
    for u in units:
        if page_filter and page_filter not in (u.get("label", ""), u.get("source_id", ""), u.get("page_id", "")):
            continue
        try:
            s, span = score_unit(u, query, kind)
        except Exception:  # noqa: BLE001
            s, span = 0.0, None
        if s > 8:
            scored.append((s, span, u))
    scored.sort(key=lambda x: x[0], reverse=True)
    # collapse duplicates of the same text (e.g. HTML page + PDF of the same paper):
    # keep the highest-scored source per normalized quote; HTML wins ties.
    best_by_text = {}
    for s, span, u in scored:
        key = norm_quote(u["text"][:300])
        pref = 1 if u["source_type"] == "html_block" else 0
        cur = best_by_text.get(key)
        if cur is None or (s, pref) > (cur[0], 1 if cur[2]["source_type"] == "html_block" else 0):
            best_by_text[key] = (s, span, u)
    dedup = sorted(best_by_text.values(), key=lambda x: x[0], reverse=True)
    cands = [make_candidate(u, s, span) for s, span, u in dedup[:6]]
    if not cands or cands[0]["score"] < 30:
        # maybe the query is a heading/abstract phrase; list headings to help the Agent
        hints = []
        for u in units[:400]:
            if u["tag"] in {"h1", "h2", "h3", "h4"} and u.get("zone") == "main":
                hints.append(u["text"][:80])
        return {"target": query, "kind": kind, "status": "not_found", "best": None, "candidates": cands,
                "available_headings": sorted(set(hints))[:40],
                "note": "not found in main text / reference entries / PDF blocks. Do not fabricate a "
                        "location; report target_not_found and offer headings/sections that do exist."}
    status = "matched"
    if len(cands) > 1 and cands[1]["score"] >= cands[0]["score"] - 5:
        status = "ambiguous"
    return {
        "target": query, "kind": kind, "status": status, "best": cands[0], "candidates": cands,
        "note": ("multiple near-equal candidates; confirm with the task context or report the "
                 "top-2 for review" if status == "ambiguous" else
                 "located; quote is an exact substring of the anchored block"),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--target", default="")
    ap.add_argument("--kind", default="auto",
                    choices=["auto", "section", "figure", "table", "formula", "text", "page"])
    ap.add_argument("--page-filter", default="")
    ap.add_argument("--from-brief", action="store_true")
    ap.add_argument("--reset", action="store_true")
    a = ap.parse_args()
    work = Path(a.work)
    units = units_from(work)
    queries = []
    if a.from_brief:
        brief = jload(work / "brief.json", {}) or {}
        for t in brief.get("hints", {}).get("locate_targets", []):
            queries.append((t.get("target", ""), t.get("kind", "auto"), t.get("page", "")))
    if a.target:
        queries.append((a.target, a.kind, a.page_filter))
    if not queries:
        print("NO_TARGET: pass --target or --from-brief")
        sys.exit(2)
    if not units:
        print("NO_UNITS: run extract_docs.py and page_parser.py first")
        sys.exit(3)
    store = {"queries": []} if a.reset else (jload(work / "locators.json", {}) or {"queries": []})
    existing = {(q.get("target"), q.get("kind")): q for q in store.get("queries", [])}
    for q, k, pf in queries:
        res = locate(q, k, units, pf)
        existing[(res["target"], res["kind"])] = res
        print(f"TARGET {q!r} kind={res['kind']} -> {res['status']}")
        if res.get("best"):
            b = res["best"]
            print(f"  anchor={b['anchor']} score={b['score']} section={b['section']!r}")
            print(f"  quote={b['quote'][:160]!r}")
        else:
            print("  ", res.get("note", "")[:200])
    store["queries"] = list(existing.values())
    store["n_targets"] = len(store["queries"])
    store["counts"] = {s: sum(1 for q in store["queries"] if q.get("status") == s)
                       for s in ("matched", "ambiguous", "not_found")}
    store["units_searched"] = len(units)
    store["note"] = ("Anchors are reproducible: block ids, char ranges, DOM paths and context fingerprints. "
                     "Re-run after reopening the same HTML/PDF to verify them (verify_evidence.py --locators).")
    jdump(work / "locators.json", store)
    print("WROTE", work / "locators.json", json.dumps(store["counts"]))


if __name__ == "__main__":
    main()
