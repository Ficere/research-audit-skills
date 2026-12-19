#!/usr/bin/env python3
"""Retrieve minimal evidence candidates for every atomic sub-claim.

Sentence-level retrieval with IDF weighting of claim terms plus numeric/unit/statistic,
comparator-direction, scope and negation signals. Returns the best single sentences and
contiguous two-sentence windows with exact locators (source:page:block@start-end) and
verdict-relevant flags (not a verdict). Deterministic, stdlib only.

Output <work>/candidates.json.
"""
from __future__ import annotations

import argparse
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from srclib import jdump, jload, norm_quote, norm_ws, normalize_numbers, scope_in_text

SENT_BOUND = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])|(?<=[。！？])")
UP = re.compile(r"\b(higher|greater|more|increase[ds]?|longer|better|improv\w*|rose|risen|rise|elevat\w*|"
                r"superior|outperform\w*|高于|多于|增加|改善|优于)\b", re.I)
DOWN = re.compile(r"\b(lower|smaller|fewer|less|decrease[ds]?|reduc\w*|shorter|declin\w*|fell|fall|worse|"
                  r"slower|inferior|低于|少于|减少|降低|差于)\b", re.I)
NEG = re.compile(r"\b(not|no|never|none|neither|nor|without|fail(?:ed|s)? to|didn'?t|doesn'?t|isn'?t|"
                 r"wasn'?t|weren'?t|aren'?t|cannot|can'?t|unable to|no evidence|no significant)\b|"
                 r"(不|未|没有|无|并非|并未)", re.I)
SIG = re.compile(r"(p\s*[<>=≤≥]\s*0?\.\d+|p\s*-?\s*value|95%\s*CI|CI\s*[\[(]|significant|置信区间|显著)", re.I)
CAUSAL = re.compile(r"\b(because|due to|led to|caus\w*|result(?:ed|s)? (?:in|from)|effect of|attributable|"
                    r"driven by|mediat\w*|导致|因为|引起|造成)\b", re.I)
NUM_RX = re.compile(r"\d+(?:\.\d+)?")


def sentences(text):
    text = norm_ws(text)
    out, start = [], 0
    for m in SENT_BOUND.finditer(text):
        seg = text[start:m.start()].strip()
        if seg:
            out.append((seg, start, m.start()))
        start = m.end()
    tail = text[start:].strip()
    if tail:
        out.append((tail, start, len(text)))
    return out or [(text, 0, len(text))]


def toks(s):
    return set(w.lower() for w in re.findall(r"[A-Za-z][A-Za-z\-]{2,}|[\u4e00-\u9fff]{2,}|\d+(?:\.\d+)?%?", s))


def content_terms(atom):
    return [t for t in atom.get("search_terms", []) if len(t) >= 2]


def numbers_in(s):
    return {m.group(0) for m in NUM_RX.finditer(s)}


def sig_tokens(s):
    return [m.group(0) for m in SIG.finditer(s)]


def build_units(sources):
    units = []
    for s in sources:
        if not s.get("pages"):
            continue
        for pg in s.get("pages", []):
            for b in pg.get("blocks", []):
                text = b["text"]
                for sent, a, z in sentences(text):
                    units.append({
                        "source_id": s["source_id"], "source_path": s.get("path", ""),
                        "page": pg["page"], "block_id": b["block_id"],
                        "section": b.get("section", ""), "text": sent,
                        "start": a, "end": z, "block_text": text,
                        "block_chars": len(text),
                    })
    return units


def windows(units):
    """Contiguous 2-sentence windows within the same block for multi-sentence evidence."""
    out = []
    by_block = {}
    for u in units:
        by_block.setdefault((u["source_id"], u["page"], u["block_id"]), []).append(u)
    for key, us in by_block.items():
        us.sort(key=lambda x: x["start"])
        for i in range(len(us) - 1):
            a, b = us[i], us[i + 1]
            text = norm_ws(a["text"] + " " + b["text"])
            start = a["start"]
            end = min(b["end"], start + len(text))
            out.append({**a, "text": text, "start": start, "end": end, "pair": True})
    return out


def score(atom, cand, idf, terms):
    text = cand["text"]
    low = text.lower()
    qt = toks(text)
    covered = [t for t in terms if t.lower() in qt]
    wsum = sum(idf.get(t.lower(), 1.0) for t in terms) or 1.0
    cov = sum(idf.get(t.lower(), 1.0) for t in covered) / wsum
    sc = cov * 55.0
    atom_nums = set()
    for q in atom.get("quantities", []):
        mm = NUM_RX.search(q)
        if mm:
            atom_nums.add(mm.group(0))
    qnums = numbers_in(normalize_numbers(text))
    num_match = [n for n in atom_nums if n in qnums]
    sc += 12.0 * len(num_match)
    if atom_nums:
        sc += 10.0 if all(n in qnums for n in atom_nums) else 0.0
        cand["all_quantities_present"] = all(n in qnums for n in atom_nums)
    else:
        cand["all_quantities_present"] = None
    # significance
    a_sig = atom.get("significance") or []
    if a_sig:
        src_sig = sig_tokens(text)
        same = any(re.sub(r"\s+", "", s).lower() in re.sub(r"\s+", "", text).lower() for s in a_sig)
        sc += 8.0 if same else (3.0 if src_sig else 0.0)
        cand["significance_match"] = bool(same) if src_sig else None
    else:
        cand["significance_match"] = None
    # direction
    has_up = bool(UP.search(text))
    has_down = bool(DOWN.search(text))
    atom_dir = atom.get("direction") or "none"
    if atom_dir == "increase":
        sc += 6.0 if has_up else (-4.0 if has_down else 0.0)
        cand["direction_in_quote"] = "increase" if has_up and not has_down else ("decrease" if has_down and not has_up else "mixed/none")
    elif atom_dir == "decrease":
        sc += 6.0 if has_down else (-4.0 if has_up else 0.0)
        cand["direction_in_quote"] = "decrease" if has_down and not has_up else ("increase" if has_up and not has_down else "mixed/none")
    else:
        cand["direction_in_quote"] = ("increase" if has_up and not has_down else
                                      "decrease" if has_down and not has_up else
                                      "mixed/none" if has_up and has_down else "none")
    # negation
    src_neg = bool(NEG.search(text))
    cand["negation_in_quote"] = src_neg
    if atom.get("negation"):
        sc += 4.0 if src_neg else 0.0
    # scope terms
    scope_hits = [s for s in atom.get("scope", []) if scope_in_text(s, text)]
    sc += 3.0 * len(scope_hits)
    cand["scope_hits"] = scope_hits
    cand["matched_terms"] = covered[:30]
    cand["term_coverage"] = round(cov, 3)
    cand["quantity_match"] = num_match
    cand["causal_markers_in_quote"] = bool(CAUSAL.search(text))
    cand["score"] = round(sc, 2)
    if cand.get("pair") and not atom.get("negation") and NEG.search(text) and (has_up or has_down):
        cand["score"] = round(cand["score"] - 8.0, 2)
    cand["mixed_polarity_in_quote"] = bool(NEG.search(text) and (has_up or has_down) and not atom.get("negation"))
    # penalty for heading-like / extremely short lines
    if len(text) < 40:
        cand["score"] = round(cand["score"] - 8.0, 2)
    return cand


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--top", type=int, default=8)
    a = ap.parse_args()
    work = Path(a.work)
    atoms_payload = jload(work / "atoms.json", {}) or {}
    sources_payload = jload(work / "sources.json", {}) or {}
    sources = sources_payload.get("sources", [])
    units = build_units(sources)
    win = windows(units)
    all_cands = units + win
    # document frequency over sentences for IDF
    df = {}
    for u in units:
        for t in toks(u["text"]):
            df[t] = df.get(t, 0) + 1
    N = max(1, len(units))
    atoms_out = []
    for claim in atoms_payload.get("claims", []):
        for atom in claim.get("atoms", []):
            terms = [t for t in content_terms(atom)]
            idf = {t.lower(): math.log(1.0 + N / (1.0 + df.get(t.lower(), 0))) for t in terms}
            scored = []
            for u in all_cands:
                c = score(atom, dict(u), idf, terms)
                if c["score"] > 12:
                    scored.append(c)
            scored.sort(key=lambda x: (x["score"], x.get("term_coverage", 0)), reverse=True)
            # dedupe by normalized quote, prefer single sentence if scores tie
            seen, top = set(), []
            for c in scored:
                k = norm_quote(c["text"][:400])
                if k in seen:
                    continue
                seen.add(k)
                c2 = {kk: vv for kk, vv in c.items() if kk != "block_text"}
                c2["locator"] = f"{c['source_id']}:p{c['page']}:{c['block_id']}@{c['start']}-{c['end']}"
                c2["quote"] = c["text"]
                c2["source_heading"] = c.get("section", "")
                c2["source_file"] = c.get("source_path", "")
                top.append(c2)
                if len(top) >= a.top:
                    break
            atoms_out.append({
                "atom_id": atom["atom_id"], "claim_id": atom["claim_id"],
                "text": atom["text"], "type": atom["type"],
                "preserved": atom.get("preserved", {}),
                "search": {"terms": terms[:40], "n_units": len(units), "n_windows": len(win),
                           "n_sources": len({u['source_id'] for u in units})},
                "candidates": top,
                "note": "Candidate scores reflect lexical/numeric overlap only, NOT entailment. "
                        "Read the quote in context and judge support/partial/contradicted/insufficient; "
                        "do not treat topical overlap as support.",
            })
    out = {"n_atoms": len(atoms_out), "n_sources": len(sources), "n_units": len(units),
           "atoms": atoms_out,
           "note": "Each candidate has locator, quote, page, section, matched_terms and signal flags "
                   "(quantity_match, all_quantities_present, direction_in_quote, negation_in_quote, "
                   "significance_match, scope_hits, causal_markers_in_quote). The Agent decides verdicts."}
    jdump(work / "candidates.json", out)
    print(f"ATOMS {len(atoms_out)} SOURCES {len(sources)} SENTENCES {len(units)} WINDOWS {len(win)}")
    for at in atoms_out:
        best = at["candidates"][0] if at["candidates"] else None
        print(f"  {at['atom_id']} -> {len(at['candidates'])} cands"
              + (f"; best {best['score']} {best['locator']} :: {best['quote'][:100]!r}" if best else "; NONE"))
    print("WROTE", work / "candidates.json")


if __name__ == "__main__":
    main()
