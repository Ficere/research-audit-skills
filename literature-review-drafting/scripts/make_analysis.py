#!/usr/bin/env python3
"""make_analysis.py -- build the worklist + analysis.json template for review drafting.

Usage:
    python3 make_analysis.py --work /app/work

Outputs:
    work/worklist.md            record cards, supplied criteria/queries/contract
    work/analysis.template.json empty structured template (no prepared answers)
    work/analysis.json          copy of the template (fill this file)
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import litlib as L  # noqa: E402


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
    contract = L.read_json(work / "contract.json").get("items", []) if (work / "contract.json").exists() else []
    block_text = {b["block_id"]: b["text"] for b in st.get("blocks", [])}
    links = st.get("record_links", {})

    lines = ["# Literature review worklist", ""]
    lines.append("> Research question (from input): " + (model.get("research_question") or "(read /input/task.md)"))
    lines.append("")
    lines.append(f"Records to screen: **{len(records)}** (one screening entry per record; standards are written before screening).")
    lines.append("")
    if queries:
        lines.append("## Supplied query inputs")
        for q in queries:
            lines.append(f"- `{q['query_id']}` ({q.get('database','')}): {L.truncate(q['query'], 300)}")
        lines.append("")
    if criteria:
        lines.append("## Supplied criteria / standards")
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
        ]
        if r.get("container_query"):
            meta.append("query: %s" % L.truncate(r["container_query"], 160))
        lines.append("- " + " | ".join(meta))
        if r.get("flags"):
            lines.append("- **input flags**: " + "; ".join(r["flags"]))
        if r.get("opinions"):
            lines.append("- **supplied opinions/annotations**: " + "; ".join(f"{o.get('reviewer')}:{o.get('label')}" for o in r["opinions"]))
        extra_keys = [k for k in r.get("supplied", {}) if k not in ("opinions", "annotations", "labels", "decisions")]
        if extra_keys:
            lines.append("- **other supplied fields**: " + L.truncate(json.dumps({k: r["supplied"][k] for k in extra_keys}, ensure_ascii=False), 700))
        lines.append("")
        lines.append("**Text available (quote verbatim):**")
        lines.append("")
        ab = L.norm_text(r.get("abstract") or "")
        if ab:
            lines.append("> " + ab[: args.abstract_chars].replace("\n", " "))
        else:
            lines.append("> (no abstract supplied — use maybe + reason code `no_abstract` unless the title is clearly out of scope)")
        lines.append("")
        rl = links.get(r["record_id"], [])
        if rl:
            lines.append("**Linked source files/blocks (more evidence):**")
            for link in rl:
                lines.append(f"- `{link['file']}` ({link['reason']}, {len(link['block_ids'])} blocks)")
                for bid in link["block_ids"][:8]:
                    txt = block_text.get(bid, "")
                    if txt:
                        lines.append(f"  - `{bid}`: {L.truncate(txt, 300)}")
            lines.append("")
    L.write_text(work / "worklist.md", "\n".join(lines) + "\n")

    template = {
        "_readme": [
            "Write criteria BEFORE screening: >=1 include and >=1 exclude clause; reason codes should use clause ids or the standard vocabulary.",
            "screening: one entry per record_id; include requires a verbatim quote; exclude requires reason_codes; no abstract -> maybe + no_abstract.",
            "themes are induced from the included literature (not generic background/methods/challenges/future labels). Every included record must belong to >=1 theme; every theme needs definition, inclusion_rule, boundary_note and member_records.",
            "evidence: one row per included record (more rows allowed for multiple findings); fields must be filled; quote verbatim; evidence_strength in strong/moderate/weak.",
            "claims are complete review sentences; each has >=1 evidence item (included record + verbatim quote) unless type=unknown & strength=insufficient; weak/insufficient text must not use proves/demonstrates/证明/证实.",
            "sections + paragraphs: define section order and paragraph grouping; each claim is assigned to exactly one paragraph; the skill renders draft.md with citation keys from this structure.",
            "conflicts need >=2 sourced sides; a claim with contradicting_evidence needs a conflict referencing its claim_id; gaps >=1 specific and linked to a theme.",
        ],
        "criteria": {
            "clauses": [],
            "conflict_policy": "",
            "application_order": "all records screened against the same clause set; include only when every include clause is met and no hard exclude applies",
            "version": "1.0",
        },
        "screening": [
            {"record_id": r["record_id"], "decision": "", "reason_codes": [], "reason": "", "quote": "", "locator": "", "notes": ""}
            for r in records
        ],
        "themes": [],
        "evidence": [
            {
                "record_id": r["record_id"], "theme_id": "", "design": "", "population": "", "intervention": "",
                "comparator": "", "outcomes": "", "key_finding": "", "limitations": "",
                "evidence_strength": "", "quote": "", "locator": "",
            }
            for r in records
        ],
        "claims": [],
        "sections": [{"section_id": "S1", "heading": "", "theme_id": "", "order": 1}],
        "paragraphs": [{"paragraph_id": "P1", "section_id": "S1", "theme_id": "", "topic": "", "claim_ids": []}],
        "conflicts": [],
        "gaps": [],
        "draft_metadata": {
            "title": "",
            "audience": "",
            "scope_statement": "",
            "abstract_summary": "",
            "limitations": [],
        },
        "limitations": [],
    }
    L.write_json(work / "analysis.template.json", template)
    if not (work / "analysis.json").exists():
        L.write_json(work / "analysis.json", template)
    print(json.dumps({
        "worklist_md": str(work / "worklist.md"),
        "analysis_template": str(work / "analysis.template.json"),
        "analysis_json": str(work / "analysis.json"),
        "n_records": len(records),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
