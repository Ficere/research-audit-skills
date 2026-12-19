#!/usr/bin/env python3
"""Step 2: deterministic pre-review checks on the block-anchored manuscript.

Usage:
  python3 scripts/checks.py --work /app/work

Writes work/auto_checks.json with heuristic SIGNALS (never findings):
  abstract numbers / n not found in the body, p-value without a named test or test statistic,
  numeric citation markers without reference entries, author-year + marker mismatch,
  figure/table references without captions, missing disclosure statements,
  allocation/blinding not reported, duplicate long sentences.
Every signal carries the block ids and matched text so the reviewer can verify it verbatim.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (SKILL_NAME, SKILL_VERSION, load_json, norm_text_lower, norm_ws,  # noqa: E402
                    write_json)

TEST_KEYWORDS = re.compile(r"\b(t[- ]test|t statistic|chi[- ]?square|χ2|chi2|anova|regression|wilcoxon|"
                           r"mann[- ]whitney|kruskal|logistic|linear mixed|correlation|permutation test|"
                           r"fisher|z[- ]test|cox)\b", re.I)
TEST_STAT = re.compile(r"\b(t|F|z|r|χ2|chi2|H|U)\s*=\s*-?\d", re.I)
RANDOM_BLIND = re.compile(r"\b(randomi[sz](?:ed|ation)?|blind(?:ed|ing)?|allocation conceal|concealment)\b", re.I)
ASSIGN = re.compile(r"\b(assigned|allocated|randomly|control group|treated group|control|treatment)\b", re.I)
DISCLOSURES = [
    ("data_availability", r"data (?:are |is )?availab|data sharing|data availability|available (?:at|from|upon request)"),
    ("funding", r"\bfunding\b|\bfunded by\b|\bgrant (?:no|number|#)|\bno funding\b"),
    ("competing_interests", r"competing interests|conflicts? of interest|declare no competing|no conflict"),
    ("ethics_consent", r"\bethic(?:s|al)\b|ethical approval|informed consent|\bIRB\b|review board"),
    ("limitations", r"\blimitation"),
]
CAPTION_RE = re.compile(r"(?m)^\s*(Figure|Fig\.?|Table)\s+(\d+)\s*[.:]")
REF_RE = re.compile(r"\b(Figure|Fig\.?|Table)\s+(\d+)\b")
NUM_CITE_RE = re.compile(r"\[(\d+(?:\s*[,;–\-]\s*\d+)*)\]")
AY_CITE_RE = re.compile(r"\b([A-Z][A-Za-z'\-]+)(?:\s+et\s+al\.?)?\s*\((\d{4})\)")
PCT_RE = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*%")
N_RE = re.compile(r"\b[nN]\s*=\s*(\d+)")
PVAL_RE = re.compile(r"\bp\s*(?:[<=>]|≤|≥)\s*(\d*\.?\d+(?:[eE][-+]?\d+)?)")
CI_RE = re.compile(r"95\s*%\s*CI[^\d\-]{0,12}(-?\d+(?:\.\d+)?)\s*(?:to|,|–|—|-|~)\s*(-?\d+(?:\.\d+)?)", re.I)


def matches(pattern, blocks, flags=0):
    out = []
    for b in blocks:
        for m in pattern.finditer(b["text"]):
            s = max(0, m.start() - 50)
            e = min(len(b["text"]), m.end() + 50)
            out.append({"block_id": b["block_id"], "section": b.get("section"),
                        "raw": m.group(0), "span": [m.start(), m.end()],
                        "context": norm_ws(b["text"][s:e])})
    return out


def expand_cite(group):
    ids = []
    for part in re.split(r"[,;]", group):
        part = part.strip()
        m = re.match(r"^(\d+)\s*[–\-]\s*(\d+)$", part)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if 0 < b - a <= 50:
                ids.extend(str(x) for x in range(a, b + 1))
        elif part.isdigit():
            ids.append(part)
    return ids


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    work = Path(a.work)
    man = load_json(work / "manuscript.json", None)
    if not man:
        print("ERROR: work/manuscript.json missing; run extract.py first.", file=sys.stderr)
        return 2
    blocks = man.get("blocks", [])
    refs = load_json(work / "references.json", man.get("references", [])) or []
    abstract_blocks = [b for b in blocks if b.get("is_abstract")]
    body_blocks = [b for b in blocks if not b.get("is_abstract") and not b.get("is_reference")]
    nonref_blocks = [b for b in blocks if not b.get("is_reference")]
    ref_blocks = [b for b in blocks if b.get("is_reference")]
    full_text = "\n".join(b["text"] for b in blocks)
    body_text = "\n".join(b["text"] for b in body_blocks)
    signals = []

    def add(kind, severity_hint, blocks_, detail, quote, finding_type, value=None):
        signals.append({
            "signal_id": f"S{len(signals) + 1:03d}", "kind": kind, "severity_hint": severity_hint,
            "blocks": sorted(set(blocks_)), "quote": quote, "value": value, "detail": detail,
            "suggested_finding_type": finding_type,
            "note": "auto signal only: verify the text and the case requirements before creating a finding",
        })

    # 1. abstract percentages not found in the body
    body_pcts = {m.group(1) for m in PCT_RE.finditer(body_text)}
    for m in matches(PCT_RE, abstract_blocks):
        val = m["raw"].strip().rstrip("%").strip()
        if val not in body_pcts:
            add("abstract_number_not_in_body", "major", [m["block_id"]],
                f"Abstract value {m['raw']} does not appear anywhere in the body (body percentages: "
                f"{sorted(body_pcts) or 'none'}); check whether the abstract reports a different calculation.",
                m["context"], "statistics_issue", val)
    # 2. abstract n not found in body
    body_ns = {m.group(1) for m in N_RE.finditer(body_text)}
    for m in matches(N_RE, abstract_blocks):
        val = m["raw"]
        num = re.search(r"= \d+", val)
        num = num.group(0).split("=")[-1].strip() if num else None
        if num and num not in body_ns:
            add("abstract_sample_size_not_in_body", "major", [m["block_id"]],
                f"Abstract sample size '{m['raw']}' does not appear in the body (body n values: "
                f"{sorted(body_ns) or 'none'}).", m["context"], "statistics_issue", num)
    # 3. p-values without a named test / test statistic
    pvals = matches(PVAL_RE, nonref_blocks)
    has_test = bool(TEST_KEYWORDS.search(full_text))
    has_test_stat = bool(TEST_STAT.search(full_text))
    if pvals and not has_test:
        add("p_value_without_test", "major", [p["block_id"] for p in pvals][:8],
            "p-values are reported but no statistical test is named anywhere in the manuscript.",
            pvals[0]["raw"], "statistics_issue", pvals[0]["raw"])
    if pvals and not has_test_stat:
        add("p_value_without_test_statistic", "minor", [p["block_id"] for p in pvals][:8],
            "p-values are reported but no test statistic/df (e.g. t =, F =, χ2 =) is reported.",
            pvals[0]["raw"], "statistics_issue", pvals[0]["raw"])
    if pvals and not CI_RE.search(full_text):
        add("p_value_without_uncertainty", "minor", [p["block_id"] for p in pvals][:8],
            "p-values are reported without a confidence interval or effect-size measure.",
            pvals[0]["raw"], "statistics_issue", pvals[0]["raw"])
    # 4. claims of significance without uncertainty
    sig = matches(re.compile(r"\bsignificant(?:ly)?\b", re.I), nonref_blocks)
    if sig and not pvals and not CI_RE.search(full_text):
        add("significance_without_uncertainty", "minor", [s["block_id"] for s in sig][:6],
            "'significant' is used without p-values or confidence intervals.", sig[0]["context"],
            "statistics_issue")
    # 5. numeric citations vs references
    ref_ids = {str(r.get("ref_id")) for r in refs if r.get("ref_id")}
    markers = {}
    for b in nonref_blocks:
        for m in NUM_CITE_RE.finditer(b["text"]):
            for cid in expand_cite(m.group(1)):
                markers.setdefault(cid, []).append({"block_id": b["block_id"], "raw": m.group(0)})
    for cid, locs in sorted(markers.items(), key=lambda kv: kv[0]):
        if ref_ids and cid not in ref_ids:
            add("citation_marker_without_reference", "major",
                sorted({x["block_id"] for x in locs}),
                f"Citation marker [{cid}] is used but no reference entry [{cid}] exists.",
                f"[{cid}]", "citation_mismatch", cid)
    if ref_ids:
        ay_years = {m.group(2) for b in nonref_blocks for m in AY_CITE_RE.finditer(b["text"])}
        for r in refs:
            rid = str(r.get("ref_id"))
            if not rid or rid in markers:
                continue
            if not any(y in (r.get("text") or "") for y in ay_years):
                add("reference_never_cited", "minor", [r.get("block_id")] if r.get("block_id") else [],
                    f"Reference [{rid}] is never cited by number or author-year in the text: {(r.get('text') or '')[:120]}",
                    (r.get("text") or "")[:120], "citation_mismatch", rid)
    # author-year + numeric marker mismatch
    ref_by_id = {str(r.get("ref_id")): r for r in refs if r.get("ref_id")}
    for b in nonref_blocks:
        for m in NUM_CITE_RE.finditer(b["text"]):
            before = b["text"][max(0, m.start() - 120):m.start()]
            ay = None
            for am in AY_CITE_RE.finditer(before):
                ay = am
            if not ay:
                continue
            name, year = ay.group(1), ay.group(2)
            for cid in expand_cite(m.group(1)):
                ref = ref_by_id.get(cid)
                if not ref:
                    continue
                rt = norm_text_lower(ref.get("text", ""))
                if name.lower() not in rt or year not in rt:
                    add("citation_marker_author_year_mismatch", "major", [b["block_id"]],
                        f"Text cites {name} ({year}) together with marker [{cid}], but reference [{cid}] is: "
                        f"{(ref.get('text') or '')[:160]}", norm_ws(b["text"][max(0, ay.start() - 20):m.end() + 20]),
                        "citation_mismatch", f"[{cid}]")
    # 6. figure/table references vs captions
    cap = set()
    for m in CAPTION_RE.finditer(full_text):
        cap.add((re.sub(r"^Fig\.?$", "Figure", m.group(1).title()), m.group(2)))
    mentioned = set()
    for b in nonref_blocks:
        for m in REF_RE.finditer(b["text"]):
            kind = re.sub(r"^Fig\.?$", "Figure", m.group(1).title())
            mentioned.add((kind, m.group(2)))
    for kind, num in sorted(mentioned - cap):
        blocks_ = sorted({b["block_id"] for b in nonref_blocks
                          if re.search(rf"\b({kind}|Fig\.?)\s+{num}\b", b["text"])})
        add("figure_or_table_ref_without_caption", "minor", blocks_,
            f"{kind} {num} is referenced but no caption line '{kind} {num}.' was found.", f"{kind} {num}",
            "norm_issue")
    for kind, num in sorted(cap - mentioned):
        add("caption_never_referenced", "info", [],
            f"Caption '{kind} {num}.' exists but the text never cites it.", f"{kind} {num}", "norm_issue")
    # 7. missing disclosure statements
    for label, pat in DISCLOSURES:
        if not re.search(pat, full_text, re.I):
            add("missing_disclosure", "minor", [],
                f"No '{label}' statement/heading was found in the manuscript text.", label,
                "norm_issue", label)
    # 8. allocation/blinding not reported
    if ASSIGN.search(body_text) and not RANDOM_BLIND.search(full_text):
        add("allocation_blinding_not_reported", "major", [],
            "The text describes groups/assignment but never mentions randomization, allocation concealment or blinding.",
            "randomization/blinding keywords absent", "method_gap")
    # 9. duplicate long sentences
    sent = {}
    for b in nonref_blocks:
        for s in re.split(r"(?<=[.!?。])\s+", b["text"]):
            k = norm_text_lower(s)
            if len(k) >= 60:
                sent.setdefault(k, []).append(b["block_id"])
    for k, bids in sent.items():
        if len(bids) > 1:
            add("duplicate_sentence", "minor", sorted(set(bids)),
                f"The same sentence appears {len(bids)} times: \"{k[:140]}\"", k[:140], "data_integrity")
    # 10. summary of numbers for the reviewer
    numbers = {
        "percentages": {v: sum(1 for m in PCT_RE.finditer(full_text) if m.group(1) == v)
                        for v in sorted({m.group(1) for m in PCT_RE.finditer(full_text)})},
        "sample_sizes": sorted({m.group(1) for m in N_RE.finditer(full_text)}),
        "p_values": [p["raw"] for p in pvals],
        "confidence_intervals": [m.group(0) for m in CI_RE.finditer(full_text)],
        "citation_markers": sorted(markers, key=lambda x: int(x)),
        "reference_ids": sorted(ref_ids, key=lambda x: int(x) if x.isdigit() else 0),
        "figure_table_mentions": sorted(f"{k} {n}" for k, n in mentioned),
        "figure_table_captions": sorted(f"{k} {n}" for k, n in cap),
    }
    counts = {}
    for s in signals:
        counts[s["kind"]] = counts.get(s["kind"], 0) + 1
    out = {
        "skill": {"name": SKILL_NAME, "version": SKILL_VERSION},
        "manuscript_sha256": man.get("sha256"), "n_blocks": len(blocks),
        "n_signals": len(signals), "counts_by_kind": counts,
        "numbers": numbers,
        "signals": signals,
        "note": "Signals are deterministic heuristic prompts for the reviewer, NOT findings. "
                "Every finding still needs a block-anchored verbatim quote, a facet, a type, a severity, "
                "evidence and an executable revision (see reference/review_rules.md).",
    }
    write_json(work / "auto_checks.json", out)
    print(json.dumps({"n_signals": len(signals), "counts_by_kind": counts, "numbers": numbers,
                      "signals": [{"id": s["signal_id"], "kind": s["kind"], "blocks": s["blocks"],
                                   "quote": s["quote"][:120]} for s in signals]},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
