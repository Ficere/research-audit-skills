#!/usr/bin/env python3
"""audit.py — deterministic cross-chapter consistency scan and target evidence pack.

Usage:
  python3 audit.py --work /app/work [--out /app/work/audit_report.md] [--json /app/work/audit.json]
                   [--terms glossary.json]

Heuristics are advisory: they surface candidate inconsistencies and exact block locators
so the Agent can read the targets and write source-grounded editorial annotations. They never
modify the manuscript and never "fix" text silently.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mslib  # noqa: E402
import revision  # noqa: E402


def load_current(work):
    state = revision.load_state(work)
    snap = revision.load_snapshot(work, state["current_version"])
    return state, snap


def target_context(state, snap):
    bmap = {b["id"]: b for b in snap["blocks"]}
    out = []
    for tid in state.get("target_ids") or []:
        bid = (state.get("target_map") or {}).get(tid)
        b = bmap.get(bid)
        if not b:
            out.append({"target_id": tid, "resolved": False, "block_id": bid})
            continue
        # related blocks: same section, shared citations/xrefs, or high lexical overlap
        words = set(w.lower() for w in re.findall(r"[A-Za-z\u4e00-\u9fff]{3,}", b["text"]))
        related = []
        for other in snap["blocks"]:
            if other["id"] == b["id"]:
                continue
            ow = set(w.lower() for w in re.findall(r"[A-Za-z\u4e00-\u9fff]{3,}", other["text"]))
            if not words or not ow:
                continue
            overlap = len(words & ow)
            if other.get("section") == b.get("section") and overlap >= 2:
                related.append((overlap, other["id"], "same_section"))
            elif overlap >= 8:
                related.append((overlap, other["id"], "lexical_overlap"))
        related.sort(reverse=True)
        idx = snap["blocks"].index(b)
        out.append({
            "target_id": tid,
            "resolved": True,
            "block_id": b["id"],
            "order": b["order"],
            "kind": b["kind"],
            "section": b.get("section", ""),
            "section_path": b.get("section_path", []),
            "source_file": b.get("source_file", ""),
            "text": b["text"],
            "text_sha256": b["text_sha256"],
            "neighbors": [snap["blocks"][j]["id"] for j in (idx - 1, idx + 1) if 0 <= j < len(snap["blocks"])],
            "related_blocks": [{"block_id": x[1], "overlap": x[0], "why": x[2]} for x in related[:8]],
            "citations": mslib.citation_tokens(b["text"]),
            "cross_refs": mslib.xref_tokens(b["text"]),
            "numbers": mslib.numbers_with_units(b["text"]),
        })
    return out


def consistency_scan(blocks, glossary=None):
    findings = []
    findings.extend(mslib.term_variants(blocks))
    findings.extend(mslib.near_duplicate_blocks(blocks))

    # optional explicit glossary: {canonical: [variants...]}
    if glossary:
        for canonical, variants in glossary.items():
            variants = variants if isinstance(variants, list) else [variants]
            for v in variants:
                if v == canonical:
                    continue
                hits = [b["id"] for b in blocks if re.search(re.escape(v), b["text"])]
                if hits:
                    findings.append({"type": "glossary_variant", "severity": "high", "terms": [canonical, v],
                                     "blocks": hits, "detail": f"Variant '{v}' should be checked against canonical '{canonical}' (do not silently rewrite source quotes)."})

    # cross-reference inventory
    xr = {}
    for b in blocks:
        for tok in mslib.xref_tokens(b["text"]):
            key = re.sub(r"\s+", " ", tok.strip())
            xr.setdefault(key, []).append(b["id"])
    # caption-like lines: "Figure 3." / "Table 2:" at block start
    captions = {}
    for b in blocks:
        m = re.match(r"\s*(?:Figure|Fig\.|Table|Supplementary\s+Table)\s+([A-Z]?\d+[A-Za-z]?)\b[.:]", b["text"], re.I)
        if m:
            prefix = "Table" if "table" in b["text"][:20].lower() else "Figure"
            captions.setdefault(f"{prefix} {m.group(1)}", b["id"])
    all_xrefs = []
    for b in blocks:
        for tok in mslib.xref_tokens(b["text"]):
            all_xrefs.append({"token": tok, "block_id": b["id"]})
    findings.append({"type": "crossref_inventory", "severity": "info", "blocks": sorted({x["block_id"] for x in all_xrefs}),
                     "detail": f"{len(all_xrefs)} cross-reference tokens across {len({x['block_id'] for x in all_xrefs})} blocks; captions found: {dict(list(captions.items())[:20])}",
                     "xrefs": all_xrefs[:200], "captions": captions})

    # citation inventory + reference-section resolution
    cit = {}
    for b in blocks:
        for tok in mslib.citation_tokens(b["text"]):
            cit.setdefault(tok, []).append(b["id"])
    numbered = sorted({int(m.group(1)) for tok in cit for m in [re.match(r"\[(\d+)\]", tok)] if m})
    findings.append({"type": "citation_inventory", "severity": "info", "blocks": sorted({x for v in cit.values() for x in v}),
                     "detail": f"{len(cit)} distinct citation tokens; numbered citation range: {numbered[:1]}..{numbered[-1:] if numbered else []}",
                     "citations": {k: v for k, v in list(cit.items())[:200]}})
    if numbered:
        missing = [n for n in range(1, max(numbered) + 1) if n not in set(numbered)]
        if missing:
            findings.append({"type": "citation_number_gap", "severity": "medium", "blocks": [],
                             "detail": f"Cited numbers skip {missing[:20]} (check reference list and renumbering)."})

    # duplicate headings
    heads = [b for b in blocks if b["kind"] == "heading"]
    seen = {}
    for h in heads:
        key = h["text"].strip().lower()
        seen.setdefault(key, []).append(h["id"])
    for k, v in seen.items():
        if len(v) > 1:
            findings.append({"type": "duplicate_heading", "severity": "low", "blocks": v,
                             "detail": f"Heading '{k}' appears {len(v)} times; check section merge/renumbering."})

    # numeric claims with the same keyword but different values (candidate conflict)
    num_map = {}
    for b in blocks:
        for m in re.finditer(r"([A-Za-z\u4e00-\u9fff][A-Za-z0-9\u4e00-\u9fff \-]{2,40}?)\s*(?:of|=|was|is|为|达到|约)?\s*([-+]?\d+(?:\.\d+)?)\s*(%|°C|℃|MPa|GPa|mm|nm|µm|μm|mg|g|min|h)?", b["text"]):
            key = (re.sub(r"\s+", " ", m.group(1).strip().lower()), m.group(3) or "")
            val = m.group(2)
            if len(key[0]) >= 4:
                num_map.setdefault(key, {}).setdefault(val, set()).add(b["id"])
    conflicts = []
    for (term, unit), vals in num_map.items():
        if len(vals) > 1:
            conflicts.append({"term": term + (" " + unit if unit else ""), "values": {k: sorted(v) for k, v in vals.items()}})
    findings.append({"type": "numeric_conflict_candidates", "severity": "info", "blocks": [],
                     "detail": f"{len(conflicts)} term/value groups have >1 numeric value; verify context before flagging as a real conflict.",
                     "candidates": conflicts[:30]})
    return findings


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default="")
    ap.add_argument("--json", dest="json_out", default="")
    ap.add_argument("--terms", default="", help="optional glossary JSON {canonical: [variants]}")
    a = ap.parse_args()
    work = Path(a.work)
    state, snap = load_current(work)
    glossary = mslib.read_json(a.terms) if a.terms else None
    blocks = snap["blocks"]
    tctx = target_context(state, snap)
    findings = consistency_scan(blocks, glossary if isinstance(glossary, dict) else None)
    doc_words = sum(b["word_count"] for b in blocks)
    audit = {
        "case_id": state.get("case_id"),
        "version": state["current_version"],
        "blocks": len(blocks),
        "headings": sum(1 for b in blocks if b["kind"] == "heading"),
        "words": doc_words,
        "targets": tctx,
        "findings": findings,
        "unresolved_targets": [t["target_id"] for t in tctx if not t.get("resolved")],
        "limit": "Heuristics only. A finding is a candidate, not a verdict; confirm against the actual target chapters before annotating.",
    }
    json_path = Path(a.json_out) if a.json_out else work / "audit.json"
    mslib.write_json(json_path, audit)
    lines = [f"# Consistency audit — {state.get('case_id')} ({state['current_version']})", ""]
    lines.append(f"- blocks: {len(blocks)} · headings: {audit['headings']} · words: {doc_words}")
    lines.append(f"- unresolved targets: {audit['unresolved_targets'] or 'none'}")
    lines.append("")
    lines.append("## Work-order targets (read these before drafting annotations)")
    for t in tctx:
        if not t.get("resolved"):
            lines.append(f"- **{t['target_id']}**: unresolved (block {t.get('block_id')})")
            continue
        lines.append(f"- **{t['target_id']}** → `{t['block_id']}` · section: {t['section']} · source: {t['source_file']}")
        lines.append(f"  - text: {t['text']}")
        lines.append(f"  - neighbors: {', '.join(t['neighbors'])}; related: {', '.join(x['block_id'] for x in t['related_blocks']) or 'none'}")
        lines.append(f"  - citations: {t['citations'] or 'none'}; cross-refs: {t['cross_refs'] or 'none'}; numbers: {t['numbers'] or 'none'}")
    lines.append("")
    lines.append("## Findings (advisory)")
    for f in findings:
        if f["type"] in ("crossref_inventory", "citation_inventory", "numeric_conflict_candidates"):
            lines.append(f"- `{f['type']}` ({f['severity']}): {f['detail']}")
        else:
            lines.append(f"- `{f['type']}` ({f['severity']}) blocks={f.get('blocks')}: {f['detail']}")
    lines.append("")
    lines.append("> Heuristic scan only: confirm scientific conditions, terminology and citations in the actual chapters; record unresolved conflicts as uncertainty instead of silently editing the source.")
    out_path = Path(a.out) if a.out else work / "audit_report.md"
    mslib.write_text(out_path, "\n".join(lines) + "\n")
    print("AUDIT " + json.dumps({"ok": True, "blocks": len(blocks), "findings": len(findings),
                                 "targets": len([t for t in tctx if t.get("resolved")]),
                                 "unresolved": audit["unresolved_targets"], "json": str(json_path), "report": str(out_path)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
