#!/usr/bin/env python3
"""make_analysis.py -- build the worklist + analysis.json template for an SLR.

Usage:
    python3 make_analysis.py --work /app/work

Outputs:
    work/worklist.md            record cards, supplied criteria/queries/constraints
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

DEFAULT_DOMAINS = [
    {"id": "D1", "name": "Question and eligibility clarity", "question": "Is the study question / population / exposure / outcome defined clearly enough to judge applicability?", "weight": 1.0},
    {"id": "D2", "name": "Design appropriateness", "question": "Is the study design suitable for the stated question (randomised, cohort, case-control, qualitative, simulation, etc.)?", "weight": 1.0},
    {"id": "D3", "name": "Sampling and data provenance", "question": "Is the sample/data source, recruitment, inclusion and completeness described and adequate?", "weight": 1.0},
    {"id": "D4", "name": "Measurement and outcome validity", "question": "Are exposures/interventions and outcomes defined, measured and reported with adequate validity?", "weight": 1.0},
    {"id": "D5", "name": "Analysis and bias control", "question": "Are analysis, confounding, missing data and selective reporting handled and reported transparently?", "weight": 1.0},
    {"id": "D6", "name": "Limitations and reproducibility", "question": "Are limitations acknowledged and are materials/protocol/reporting sufficient to reproduce or verify?", "weight": 1.0},
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--abstract-chars", type=int, default=1600)
    args = ap.parse_args()
    work = Path(args.work)
    records = L.read_json(work / "records.json")
    criteria = L.read_json(work / "criteria.json") if (work / "criteria.json").exists() else {}
    queries = L.read_json(work / "queries.json") if (work / "queries.json").exists() else []
    constraints = L.read_json(work / "constraints.json") if (work / "constraints.json").exists() else {"constraints": [], "scenario": "", "proposal_request": "", "raw": {}}
    model = L.read_json(work / "input_model.json") if (work / "input_model.json").exists() else {}
    st = L.read_json(work / "source_text.json") if (work / "source_text.json").exists() else {"blocks": [], "record_links": {}}
    contract = L.read_json(work / "contract.json").get("items", []) if (work / "contract.json").exists() else []
    block_text = {b["block_id"]: b["text"] for b in st.get("blocks", [])}
    links = st.get("record_links", {})

    lines = ["# SLR worklist", ""]
    lines.append("> Research question (from input): " + (model.get("research_question") or "(read /input/task.md)"))
    lines.append("")
    lines.append(f"Records to screen: **{len(records)}** (two-stage screening: title/abstract then full text; one entry per record).")
    lines.append("")
    if queries:
        lines.append("## Supplied query inputs (preserve, never replace)")
        for q in queries:
            lines.append(f"- `{q['query_id']}` ({q.get('database','')}): {L.truncate(q['query'], 300)}")
        lines.append("")
    if criteria:
        lines.append("## Supplied criteria / standards (highest priority)")
        for k, v in criteria.items():
            lines.append(f"- **{k}**: {L.truncate(json.dumps(v, ensure_ascii=False), 1200)}")
        lines.append("")
    cons = constraints.get("constraints", [])
    if cons or constraints.get("proposal_request"):
        lines.append("## Supplied constraints / bounded proposal request")
        if constraints.get("proposal_request"):
            lines.append("- request: " + L.truncate(constraints["proposal_request"], 800))
        for c in cons:
            lines.append(f"- `{c['constraint_id']}` ({c['source']}): {L.truncate(c['text'], 400)}")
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
            lines.append("> (no abstract supplied — use `maybe` + reason code `no_abstract` unless the title is clearly out of scope)")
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
            "Fill every section. Do NOT delete screening entries; one per record_id.",
            "screening: ta_decision in include/maybe/exclude; exclude -> ft_decision ''; ta include -> ft_decision include/exclude/maybe.",
            "reason codes: use clause ids from criteria.clauses or the standard vocabulary (wrong_population, wrong_intervention, wrong_design, wrong_outcome, wrong_setting, out_of_scope, not_primary, duplicate, no_fulltext, language, date, abstract_only_unverifiable, other).",
            "include records need an appraisal entry (all domains) and >=1 evidence row with a verbatim quote.",
            "claims need >=1 evidence item (included record + verbatim quote) unless type=unknown and strength=insufficient.",
            "If constraints were supplied, proposal.constraints_addressed must cover every constraint_id.",
        ],
        "question_breakdown": {
            "original_question": model.get("research_question", ""),
            "facets": [],
            "subquestions": [{"id": "Q1", "question": model.get("research_question", ""), "notes": ""}],
            "scope_notes": "",
        },
        "criteria": {
            "clauses": [],
            "conflict_policy": "",
            "screen_order": "title/abstract -> full text; duplicates/versions merged before ranking",
        },
        "search": {
            "databases": [],
            "queries": [],
            "limits": {"date_range": "", "language": "", "publication_types": "", "note": ""},
            "concept_coverage": [],
            "rationale": "",
        },
        "appraisal_scale": {
            "name": "adapted generic 6-domain critical-appraisal checklist",
            "note": "If the case supplies a quality/appraisal instrument, use its domains/questions here and set name accordingly; otherwise this adapted checklist is used (not a validated instrument).",
            "domains": DEFAULT_DOMAINS,
            "thresholds": {"high": 0.75, "moderate": 0.5},
            "overall_rule": "weighted domain score: yes=2, partial=1, no=0, unclear=0; overall=weighted_sum/(2*sum(weights)); high>=0.75, moderate>=0.5, else low",
        },
        "screening": [
            {
                "record_id": r["record_id"],
                "ta_decision": "",
                "ta_reason_codes": [],
                "ta_reason": "",
                "ta_quote": "",
                "ta_locator": "",
                "ft_decision": "",
                "ft_reason_codes": [],
                "ft_reason": "",
                "ft_quote": "",
                "ft_locator": "",
                "notes": "",
            }
            for r in records
        ],
        "appraisal": [
            {
                "record_id": r["record_id"],
                "domains": {d["id"]: {"judgement": "", "rationale": "", "quote": "", "locator": ""} for d in DEFAULT_DOMAINS},
                "overall_note": "",
            }
            for r in records
        ],
        "evidence": [
            {
                "record_id": "",
                "design": "",
                "population": "",
                "intervention": "",
                "comparator": "",
                "outcomes": "",
                "key_finding": "",
                "limitations": "",
                "quote": "",
                "locator": "",
            }
        ],
        "claims": [],
        "conflicts": [],
        "gaps": [],
        "proposal": {
            "requested": bool(constraints.get("proposal_request") or constraints.get("scenario")),
            "summary": "",
            "constraints_addressed": [],
            "assumptions": [],
            "alternatives": [],
            "impossible_or_unknown": [],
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
        "n_constraints": len(cons),
        "proposal_requested": bool(constraints.get("proposal_request") or constraints.get("scenario")),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
