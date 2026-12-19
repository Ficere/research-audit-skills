#!/usr/bin/env python3
"""make_worklist.py -- build the per-record worklist the agent must adjudicate.

Usage:
    python3 make_worklist.py --work /app/work

Reads work/records.json, work/criteria.json, work/queries.json,
work/source_text.json and writes:
    work/worklist.md                 record cards with all supplied evidence
    work/judgments.template.jsonl    one JSON object per record (fill the blanks)

The template is deliberately *empty* of decisions: the agent must read each
card and write the judgment. Nothing here is a prepared answer.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import litlib as L  # noqa: E402


def blank_judgment(r):
    return {
        "record_id": r["record_id"],
        "decision": "",
        "tier": "",
        "label": "",
        "directness": None,
        "object_match": None,
        "method_fit": None,
        "evidence_strength": None,
        "recency_fit": None,
        "confidence": None,
        "reason": "",
        "evidence_quotes": [],
        "criteria_hits": [],
        "reason_codes": [],
        "version_of": "",
        "duplicate_of": "",
        "needs_human_review": False,
        "override_reason": "",
        "missing_metadata": [],
        "notes": "",
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--abstract-chars", type=int, default=1600)
    args = ap.parse_args()
    work = Path(args.work)
    records = L.read_json(work / "records.json")
    criteria = L.read_json(work / "criteria.json") if (work / "criteria.json").exists() else {}
    queries = L.read_json(work / "queries.json") if (work / "queries.json").exists() else []
    model = L.read_json(work / "input_model.json") if (work / "input_model.json").exists() else {}
    st = L.read_json(work / "source_text.json") if (work / "source_text.json").exists() else {"blocks": [], "record_links": {}}
    block_text = {b["block_id"]: b["text"] for b in st.get("blocks", [])}
    links = st.get("record_links", {})
    contract = L.read_json(work / "contract.json").get("items", []) if (work / "contract.json").exists() else []

    lines = []
    lines.append("# Screening worklist")
    lines.append("")
    lines.append("> Research question (from input): " + (model.get("research_question") or "(not supplied — read /input/task.md)"))
    lines.append("")
    lines.append(f"Records to adjudicate: **{len(records)}** (every record must receive a judgment).")
    lines.append("")
    if queries:
        lines.append("## Supplied query inputs")
        for q in queries:
            lines.append(f"- `{q['query_id']}` ({q.get('database','')}): {L.truncate(q['query'], 300)}")
        lines.append("")
    if criteria:
        lines.append("## Supplied criteria / annotation standard (read before judging)")
        for k, v in criteria.items():
            lines.append(f"- **{k}**: {L.truncate(json.dumps(v, ensure_ascii=False), 1200)}")
        lines.append("")
    if contract:
        lines.append("## Output contract fields")
        for c in contract:
            lines.append(f"- `{c['field']}` → `{c['target'] or '(auto)'}` — {L.truncate(c.get('description',''), 200)}")
        lines.append("")
    lines.append("## Record cards")
    lines.append("")

    for i, r in enumerate(records, 1):
        lines.append(f"### [{i}/{len(records)}] `{r['record_id']}` — {L.truncate(r.get('title','(no title)'), 200)}")
        lines.append("")
        meta = [
            "container: `%s`" % (r.get("container_id") or ""),
            "year: %s" % (r.get("year") or "MISSING"),
            "type: %s" % (r.get("publication_type") or "unspecified"),
            "venue: %s" % (L.truncate(r.get("venue") or "MISSING", 80)),
            "authors: %s" % (L.truncate("; ".join(r.get("authors", [])[:6]) or "MISSING", 140)),
            "doi: %s" % (r.get("doi") or "MISSING"),
            "source: %s" % (r.get("source") or ""),
            "source_rank: %s" % (r.get("source_rank") if r.get("source_rank") is not None else ""),
        ]
        if r.get("container_query"):
            meta.append("query: %s" % L.truncate(r["container_query"], 160))
        lines.append("- " + " | ".join(meta))
        if r.get("flags"):
            lines.append("- **input flags**: " + "; ".join(r["flags"]))
        if r.get("opinions"):
            lines.append("- **supplied opinions/annotations** (do NOT treat as ground truth):")
            for o in r["opinions"]:
                lines.append(f"  - {o.get('reviewer','?')}: `{o.get('label','')}` {('— ' + L.truncate(o.get('note',''), 200)) if o.get('note') else ''}")
        extra_keys = [k for k in r.get("supplied", {}) if k not in ("opinions", "annotations", "labels", "decisions")]
        if extra_keys:
            extra = {k: r["supplied"][k] for k in extra_keys}
            lines.append("- **other supplied fields**: " + L.truncate(json.dumps(extra, ensure_ascii=False), 600))
        lines.append("")
        lines.append("**Text available for judging (quote verbatim from here):**")
        lines.append("")
        ab = L.norm_text(r.get("abstract") or "")
        if ab:
            lines.append("> " + ab[: args.abstract_chars].replace("\n", " "))
        else:
            lines.append("> (no abstract supplied — judge from title/metadata only and use `maybe` unless clearly out of scope)")
        lines.append("")
        rl = links.get(r["record_id"], [])
        if rl:
            lines.append("**Linked source files/blocks (additional evidence; first blocks shown):**")
            for link in rl:
                lines.append(f"- `{link['file']}` (matched by {link['reason']}, {len(link['block_ids'])} blocks)")
                for bid in link["block_ids"][:6]:
                    txt = block_text.get(bid, "")
                    if txt:
                        lines.append(f"  - `{bid}`: {L.truncate(txt, 260)}")
            lines.append("")

    L.write_text(work / "worklist.md", "\n".join(lines) + "\n")

    # template judgments
    L.write_jsonl(work / "judgments.template.jsonl", [blank_judgment(r) for r in records])
    if not (work / "judgments.jsonl").exists():
        L.write_jsonl(work / "judgments.jsonl", [blank_judgment(r) for r in records])

    print(json.dumps({
        "worklist_md": str(work / "worklist.md"),
        "judgments_template": str(work / "judgments.template.jsonl"),
        "judgments_jsonl": str(work / "judgments.jsonl"),
        "n_records": len(records),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
