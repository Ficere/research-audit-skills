#!/usr/bin/env python3
"""Collect input glossary entries and term candidates from the source manuscript.

Usage: python3 glossary_extract.py --input /input --work /app/work

Outputs:
  glossary_input.json   authoritative terms supplied in /input (JSON/CSV/TSV): source_term, target_term, note
  term_candidates.json  ranked candidate terms from the source text with counts and segment anchors
                        (abbreviations, capitalized phrases, repeated n-grams, hyphenated compounds,
                         Chinese repeated n-grams) — retrieval aid, the agent decides the final glossary.

The agent then writes work/glossary.json: [{"source_term","target_term","note","source_ref"}] (one
locked target per source term; input glossary entries are locked and must be preserved verbatim).
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from skillkit import discover_input, extract_any, norm_ws, now_iso, read_json, read_text, write_json  # noqa: E402

STOP = {
    "the", "a", "an", "and", "or", "but", "of", "in", "on", "at", "to", "for", "from", "by", "with", "as",
    "is", "are", "was", "were", "be", "been", "being", "this", "that", "these", "those", "we", "our", "it",
    "its", "their", "they", "he", "she", "they", "has", "have", "had", "not", "no", "can", "could", "may",
    "might", "will", "would", "should", "which", "who", "whom", "whose", "what", "when", "where", "why",
    "how", "than", "then", "so", "such", "also", "more", "most", "less", "least", "very", "into", "over",
    "under", "between", "among", "within", "without", "about", "after", "before", "during", "through",
    "however", "therefore", "thus", "hence", "moreover", "furthermore", "although", "though", "while",
    "both", "each", "all", "any", "some", "other", "another", "same", "different", "new", "used", "using",
    "use", "based", "show", "shows", "shown", "study", "studies", "result", "results", "method", "methods",
    "data", "figure", "fig", "table", "eq", "equation", "section", "paper", "work", "here", "there",
}
ZH_STOP = {"研究", "结果", "方法", "我们", "本文", "进行", "以及", "通过", "表明", "分析", "数据", "实验", "显著",
           "差异", "影响", "可以", "一个", "其中", "由于", "因此", "但是", "然而", "并且", "或者", "对于", "关于",
           "不同", "相同", "进一步", "同时", "主要", "具有", "没有", "不是", "这种", "这些", "一种", "为了",
           "采用", "利用", "发现", "显示", "讨论", "结论", "引言", "摘要", "参考", "文献", "致谢", "附录"}


def parse_glossary_file(path: Path):
    out = []
    ext = path.suffix.lower()
    try:
        if ext == ".json":
            data = read_json(path, default=None)
            items = None
            if isinstance(data, list):
                items = data
            elif isinstance(data, dict):
                for k in ("glossary", "terms", "termbase", "terminology", "entries", "items"):
                    if isinstance(data.get(k), list):
                        items = data[k]
                        break
                if items is None and all(isinstance(v, str) for v in data.values()):
                    items = [{"source_term": k, "target_term": v} for k, v in data.items()]
            for it in items or []:
                if isinstance(it, dict):
                    s = it.get("source_term") or it.get("source") or it.get("en") or it.get("english") or it.get("term") or it.get("src")
                    t = it.get("target_term") or it.get("target") or it.get("zh") or it.get("chinese") or it.get("translation") or it.get("tgt")
                    if s and t:
                        out.append({"source_term": norm_ws(str(s)), "target_term": norm_ws(str(t)),
                                    "note": str(it.get("note") or it.get("notes") or ""), "source_file": str(path.name)})
        elif ext in (".csv", ".tsv"):
            txt = read_text(path)
            delim = "\t" if ext == ".tsv" else ","
            rows = list(csv.reader(io.StringIO(txt), delimiter=delim))
            if not rows:
                return out
            header = [h.strip().lower() for h in rows[0]]
            si = ti = ni = None
            for i, h in enumerate(header):
                if h in ("source", "source_term", "en", "english", "term", "src") and si is None:
                    si = i
                elif h in ("target", "target_term", "zh", "chinese", "translation", "tgt") and ti is None:
                    ti = i
                elif h in ("note", "notes", "remark", "comment") and ni is None:
                    ni = i
            start = 1
            if si is None or ti is None:
                si, ti, start = 0, 1, 0
            for r in rows[start:]:
                if len(r) <= max(si, ti):
                    continue
                if r[si].strip() and r[ti].strip():
                    out.append({"source_term": norm_ws(r[si]), "target_term": norm_ws(r[ti]),
                                "note": r[ni].strip() if ni is not None and len(r) > ni else "",
                                "source_file": str(path.name)})
    except Exception:
        pass
    return out


def candidate_terms(segments):
    counts = Counter()
    segs = {}
    for s in segments:
        if s["kind"] in ("reference", "formula"):
            continue
        text = s["text"]
        sid = s["segment_id"]
        found = set()
        # abbreviations
        for m in re.findall(r"\b[A-Z][A-Z0-9]{1,6}s?\b", text):
            if m not in ("THE", "AND", "FOR", "NOT", "BUT", "ARE", "WAS"):
                found.add(m)
        # capitalized phrases (1-4 words)
        for m in re.finditer(r"\b([A-Z][A-Za-z]+(?:[-\s][A-Z][A-Za-z]+){0,3})\b", text):
            phrase = m.group(1).strip()
            if phrase and phrase.split()[0].lower() not in STOP:
                found.add(phrase)
        # hyphenated compounds
        for m in re.findall(r"\b[A-Za-z]+-[A-Za-z]+(?:-[A-Za-z]+)?\b", text):
            if m.lower() not in STOP:
                found.add(m)
        # chemical formulas / symbol+number tokens (TiO2, CO2, H2O, Fe3O4)
        for m in re.findall(r"\b(?:[A-Z][a-z]?)+\d+[A-Za-z]?\b", text):
            found.add(m)
        # English n-grams 2-4
        words = re.findall(r"[A-Za-z][A-Za-z\-]*", text)
        low = [w.lower() for w in words]
        for n in (2, 3, 4):
            for i in range(len(low) - n + 1):
                gram = low[i:i + n]
                if gram[0] in STOP or gram[-1] in STOP or any(w in STOP for w in gram):
                    continue
                if all(len(w) <= 2 for w in gram):
                    continue
                found.add(" ".join(words[i:i + n]))
        # Chinese n-grams 2-6
        for run in re.findall(r"[\u4e00-\u9fff]{2,}", text):
            for n in range(2, 7):
                for i in range(len(run) - n + 1):
                    g = run[i:i + n]
                    if g in ZH_STOP or any(g == z for z in ZH_STOP):
                        continue
                    if len(g) >= 3 and any(z in g for z in ("的", "了", "和", "与", "在", "是", "为", "对", "中", "上", "下")):
                        continue
                    # require at least 2 chars
                    found.add(g)
        for term in found:
            counts[term] += 1
            segs.setdefault(term, [])
            if sid not in segs[term] and len(segs[term]) < 6:
                segs[term].append(sid)
    ranked = []
    for term, c in counts.items():
        t = term.strip()
        if not t:
            continue
        is_cjk = bool(re.search(r"[\u4e00-\u9fff]", t))
        if not is_cjk and len(t) < 2:
            continue
        if is_cjk and len(t) < 2:
            continue
        score = c * (len(t.split()) if not is_cjk else 1) + (1.5 if re.search(r"[A-Z]", t) else 0)
        ranked.append((score, c, t))
    ranked.sort(key=lambda x: (-x[0], -x[1], x[2]))
    out = []
    for score, c, t in ranked[:90]:
        if c < 2 and not re.search(r"[A-Z]{2,}|\d", t):
            continue
        out.append({"term": t, "count": c, "segments": segs.get(t, []), "score": round(score, 2)})
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    work = Path(args.work)
    manifest = discover_input(args.input)
    input_dir = Path(args.input)
    entries = []
    seen = set()
    for f in manifest["files"]:
        rel = f["rel"]
        base = Path(rel).name.lower()
        if rel.startswith("environment/"):
            continue
        if re.search(r"(glossar|terminolog|terms?\.(csv|tsv|json)$|lexicon)", base):
            for e in parse_glossary_file(Path(f["path"])):
                key = (e["source_term"].lower(), e["target_term"].lower())
                if key in seen:
                    continue
                seen.add(key)
                entries.append(e)
    write_json(work / "glossary_input.json", {"generated_at": now_iso(), "entries": entries, "count": len(entries)})

    seg_doc = read_json(work / "source_segments.json", default=None)
    if not seg_doc:
        print("ERROR: source_segments.json missing; run source_extract.py first")
        return 1
    cands = candidate_terms(seg_doc.get("segments", []))
    write_json(work / "term_candidates.json", {"generated_at": now_iso(), "count": len(cands),
                                               "note": "candidate terms with counts/segment anchors; "
                                                       "curate work/glossary.json from these + input glossary",
                                               "candidates": cands})
    print(f"GLOSSARY_INPUT: {len(entries)} entries" + (f" from {', '.join(sorted({e['source_file'] for e in entries}))}" if entries else ""))
    for e in entries[:20]:
        print(f"  {e['source_term']} -> {e['target_term']} ({e['source_file']})")
    print(f"TERM_CANDIDATES: {len(cands)}")
    for c in cands[:25]:
        print(f"  x{c['count']} {c['term']!r} segs={c['segments'][:3]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
