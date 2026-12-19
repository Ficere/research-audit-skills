#!/usr/bin/env python3
"""discover_input.py -- normalize /input into a canonical record model.

Usage:
    python3 discover_input.py --input /input --work /app/work

Writes:
    work/input_model.json   case id, research question, record arrays, sidecars
    work/records.json       canonical records (every candidate survives, no ranking yet)
    work/queries.json       actual query inputs supplied by the case
    work/criteria.json      eligibility / annotation / label definitions supplied
    work/contract.json      output_contract fields and target file names
    work/schema_report.md   human-readable summary of what was found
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
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--case", default="")
    args = ap.parse_args()

    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    disc = L.discover_case(args.input, args.case or None)
    records = disc["records"]

    # persist records without the bulky raw payload (raw stays in memory only)
    slim = []
    for r in records:
        c = {k: v for k, v in r.items() if k != "raw"}
        slim.append(c)

    L.write_json(work / "input_model.json", disc["model"])
    L.write_json(work / "records.json", slim)
    L.write_json(work / "queries.json", disc["queries"])
    L.write_json(work / "criteria.json", disc["criteria"])
    L.write_json(work / "contract.json", {"items": disc["contract"]})
    L.write_json(work / "constraints.json", disc.get("constraints", {"constraints": [], "scenario": "", "proposal_request": "", "raw": {}}))

    # human readable schema report
    lines = []
    lines.append("# Input schema report")
    lines.append("")
    lines.append(f"- case file: `{disc['case_path']}`")
    lines.append(f"- case id: `{disc['model']['case_id']}`")
    lines.append(f"- records found: **{len(slim)}**")
    lines.append(f"- record arrays: {', '.join(a['path'] for a in disc['model']['record_arrays']) or '(none)'}")
    lines.append(f"- queries found: {len(disc['queries'])}")
    lines.append(f"- criteria/guideline keys found: {len(disc['criteria'])}")
    lines.append(f"- output contract fields: {len(disc['contract'])}")
    lines.append(f"- supplied constraints: {len(disc.get('constraints', {}).get('constraints', []))}")
    if disc.get("constraints", {}).get("proposal_request"):
        lines.append(f"- proposal/scenario request: {L.truncate(disc['constraints']['proposal_request'], 400)}")
    lines.append("")
    if disc["model"]["research_question"]:
        lines.append("## Research question (as supplied)")
        lines.append("")
        lines.append("> " + L.truncate(disc["model"]["research_question"], 2000))
        lines.append("")
    lines.append("## Top-level keys")
    lines.append("")
    lines.append(", ".join(f"`{k}`" for k in disc["model"]["keys_top"]) or "(none)")
    lines.append("")
    lines.append("## Records")
    lines.append("")
    lines.append("| # | record_id | container | year | type | title | abstract chars | provided labels | flags |")
    lines.append("|---:|---|---|---:|---|---|---:|---|---|")
    for i, r in enumerate(slim, 1):
        labels = "; ".join(o.get("label", "") for o in r.get("opinions", [])) or ""
        lines.append(
            "| {} | `{}` | {} | {} | {} | {} | {} | {} | {} |".format(
                i,
                r["record_id"],
                L.truncate(r.get("container_id", ""), 30),
                r.get("year") or "",
                r.get("publication_type") or "",
                L.truncate(r.get("title", ""), 90).replace("|", "/"),
                len(r.get("abstract", "")),
                labels.replace("|", "/"),
                "; ".join(r.get("flags", []))[:80],
            )
        )
    lines.append("")
    lines.append("## Queries (actual inputs, not invented)")
    lines.append("")
    if disc["queries"]:
        for q in disc["queries"]:
            lines.append(f"- `{q['query_id']}` — {L.truncate(q['query'], 200)}")
    else:
        lines.append("(no query strings supplied in case.json; use the research question text as the scope statement only)")
    lines.append("")
    lines.append("## Contract")
    lines.append("")
    if disc["contract"]:
        for c in disc["contract"]:
            lines.append(f"- `{c['field']}` → `{c['target'] or '(auto)'}` — {L.truncate(c.get('description', ''), 160)}")
    else:
        lines.append("(no output_contract key found; the skill's canonical outputs will be listed in result.json)")
    lines.append("")
    L.write_text(work / "schema_report.md", "\n".join(lines))

    print(json.dumps({
        "case_file": disc["case_path"],
        "case_id": disc["model"]["case_id"],
        "n_records": len(slim),
        "n_queries": len(disc["queries"]),
        "n_criteria": len(disc["criteria"]),
        "n_contract": len(disc["contract"]),
        "n_constraints": len(disc.get("constraints", {}).get("constraints", [])),
        "records_json": str(work / "records.json"),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
