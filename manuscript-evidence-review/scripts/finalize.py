#!/usr/bin/env python3
"""Step 4: assemble evidence map + revision plan + review report + result.json, and gate it.

Usage:
  python3 scripts/finalize.py --input /input --work /app/work --output /app/output [--allow-missing]

Reads work/{review.json, manuscript.json, auto_checks.json, facets.json} (from extract/checks/validate)
and writes to <output>: evidence.json, revisions.json, facet_status.json, review_report.md,
result.json, validation.json. Contract fields are auto-filled from real artifacts; use
work/result_fields.json only for fields that cannot be derived (or to override).
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (SKILL_NAME, SKILL_VERSION, contract_fields, ensure_dir, find_case_id,  # noqa: E402
                    load_json, norm_ws, read_case, sha256_file, write_json)

AUTO = {
    "review_report": "report_path", "report": "report_path", "report_path": "report_path",
    "review_md": "report_path", "review_report_path": "report_path",
    "findings": "findings", "issues": "findings", "review_findings": "findings",
    "finding_items": "findings", "typed_findings": "findings",
    "evidence": "evidence", "evidence_map": "evidence", "evidence_records": "evidence",
    "locations": "evidence",
    "revisions": "revisions", "revision_plan": "revisions", "suggested_revisions": "revisions",
    "revision_suggestions": "revisions",
    "coverage": "coverage", "facet_coverage": "coverage", "checklist": "coverage",
    "facet_status": "coverage", "status_by_facet": "coverage",
    "needs_review": "needs_review", "pending_review": "needs_review", "review_queue": "needs_review",
    "unchecked": "unchecked_facets", "unchecked_facets": "unchecked_facets",
    "not_checked": "unchecked_facets", "not_checked_items": "unchecked_facets",
    "result_status": "result_status", "overall_status": "result_status", "review_status": "result_status",
    "summary": "summary", "counts": "summary", "statistics": "summary",
    "limitations": "limitations", "uncertainty": "limitations", "scope_limits": "limitations",
    "manuscript": "manuscript_meta", "source": "manuscript_meta", "source_manuscript": "manuscript_meta",
    "auto_checks": "auto_checks_summary", "signals": "auto_checks_summary",
    "pre_review_checks": "auto_checks_summary",
}
SEV_ORDER = {"critical": 0, "major": 1, "minor": 2, "info": 3}


def render_report(case_id, review, man, auto):
    cov = review.get("coverage", {})
    findings = review.get("findings", [])
    summ = review.get("summary", {})
    lines = []
    lines.append(f"# Manuscript evidence review — {case_id or 'case'}")
    lines.append("")
    lines.append("> Review scope: only the supplied manuscript text was audited. No external database, "
                 "raw data, figure files or reference full texts were retrieved; items that cannot be "
                 "resolved from the text are marked `needs_review` (not guessed).")
    lines.append("")
    lines.append("## 1. Manuscript and status")
    lines.append(f"- Source: `{review.get('manuscript', {}).get('source_file')}` "
                 f"(sha256 `{str(review.get('manuscript', {}).get('sha256'))[:16]}`, "
                 f"{review.get('manuscript', {}).get('n_chars')} chars, {review.get('manuscript', {}).get('n_blocks')} blocks)")
    lines.append(f"- Title: {review.get('manuscript', {}).get('title')}")
    lines.append(f"- Review status: **{review.get('result_status')}**")
    lines.append(f"- Findings: {summ.get('n_findings')} (severity {summ.get('by_severity')}); "
                 f"needs_review: {summ.get('n_needs_review')}; unchecked facets: {summ.get('n_unchecked_facets')}")
    lines.append(f"- Facets: {len(review.get('facets', []))} (source: {review.get('facets_source')})")
    lines.append("")
    lines.append("## 2. Facet coverage")
    lines.append("")
    lines.append("| facet | status | findings | notes |")
    lines.append("|---|---|---|---|")
    for f in review.get("facets", []):
        name = f["facet"]
        c = cov.get(name, {})
        lines.append(f"| {name} | {c.get('status')} | {', '.join(c.get('findings', [])) or '—'} | "
                     f"{str(c.get('notes', '')).replace('|', '\\|')[:200]} |")
    lines.append("")
    lines.append("## 3. Findings (block-anchored, verbatim evidence)")
    lines.append("")
    if not findings:
        lines.append("- No issues found within the checked facets.")
    for f in sorted(findings, key=lambda x: (SEV_ORDER.get(x["severity"], 9), x["finding_id"])):
        loc = f["location"]
        lines.append(f"### {f['finding_id']} — [{f['severity']}] {f['type']} · facet `{f['facet']}`")
        lines.append("")
        lines.append(f"- **Location**: `{loc['block_id']}` (section: {loc.get('section')}; chars "
                     f"{loc.get('char_start')}–{loc.get('char_end')})")
        lines.append(f"- **Quote**: \"{norm_ws(f['location']['quote'])}\"")
        lines.append(f"- **Issue**: {f['issue']}")
        lines.append(f"- **Evidence**: {f['evidence']}")
        if f.get("suggested_revision"):
            lines.append(f"- **Suggested revision**: {f['suggested_revision']}")
        if f.get("question"):
            lines.append(f"- **Human review question**: {f['question']}")
        if f.get("confidence") is not None:
            lines.append(f"- **Confidence**: {f['confidence']}")
        lines.append("")
    lines.append("## 4. Needs human review")
    lines.append("")
    nr = [f for f in findings if f["type"] == "needs_review"]
    if nr:
        for f in nr:
            lines.append(f"- **{f['finding_id']}** at `{f['location']['block_id']}`: {f.get('question')} "
                         f"(quote: \"{norm_ws(f['location']['quote'])[:160]}\")")
    else:
        lines.append("- (none)")
    lines.append("")
    lines.append("## 5. Not checked / limitations")
    lines.append("")
    unchecked = review.get("unchecked_facets", [])
    if unchecked:
        lines.append("- Facets not checked (status partial): " + ", ".join(unchecked))
    else:
        lines.append("- All defined facets were checked.")
    lines.append("- External verification was out of scope: cited sources were checked only against the "
                 "manuscript's own reference list and text; raw data, figures, supplements and reviewer "
                 "reports were not available.")
    lines.append("- Heuristic pre-review signals were used only as prompts; each finding above was verified "
                 "against the block-anchored text and is backed by a verbatim quote.")
    lines.append("")
    lines.append("## 6. Pre-review signals (not findings)")
    lines.append("")
    ac = auto.get("counts_by_kind", {})
    lines.append("- Signal counts: " + (", ".join(f"{k}={v}" for k, v in sorted(ac.items())) or "none"))
    lines.append("- Signals are deterministic text checks; a signal without a corresponding finding above was "
                 "either verified as a false alarm or judged outside the case requirements.")
    lines.append("")
    lines.append("## 7. Reproducibility")
    lines.append("- Pipeline: `extract.py` -> `checks.py` -> validate (`findings.json` + `coverage.json`) -> "
                 "`finalize.py`; manuscript sha256, block ids and char offsets are recorded in `evidence.json`.")
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    ap.add_argument("--allow-missing", action="store_true")
    a = ap.parse_args()
    inp, work, out = Path(a.input), Path(a.work), ensure_dir(a.output)
    work.mkdir(parents=True, exist_ok=True)

    case, _ = read_case(inp)
    case_id = find_case_id(case)
    contract = case.get("output_contract") if isinstance(case, dict) else None
    if contract is None and isinstance(case, dict):
        for k in ("contract", "outputContract", "outputs", "required_output"):
            if k in case:
                contract = case[k]
                break
    fields = [f for f in (contract_fields(contract) if contract is not None else []) if f != "case_id"]

    review = load_json(work / "review.json", None)
    man = load_json(work / "manuscript.json", {}) or {}
    auto = load_json(work / "auto_checks.json", {}) or {}
    facets_doc = load_json(work / "facets.json", {}) or {}
    validation_src = (review or {}).get("validation", {}) if review else {}
    val_ok = bool(validation_src.get("ok"))
    errors, warnings = [], []

    if not review:
        review = {"findings": [], "coverage": {}, "facets": facets_doc.get("facets", []),
                  "summary": {}, "result_status": "partial", "needs_review": [], "unchecked_facets": [],
                  "manuscript": {}}
        errors.append("work/review.json missing: run validate.py before finalize.py")
    if not case_id:
        case_id = man.get("case_id") or review.get("case_id")

    findings = review.get("findings", [])
    evidence = [{
        "finding_id": f["finding_id"], "facet": f["facet"], "type": f["type"], "severity": f["severity"],
        "block_id": f["location"]["block_id"], "section": f["location"].get("section"),
        "quote": f["location"]["quote"], "char_start": f["location"].get("char_start"),
        "char_end": f["location"].get("char_end"),
        "block_range": [f["location"].get("block_start"), f["location"].get("block_end")],
        "issue": f["issue"], "evidence": f["evidence"],
        "suggested_revision": f.get("suggested_revision"), "question": f.get("question"),
        "verified": bool(f.get("verified")),
    } for f in findings]
    revisions = [{
        "finding_id": f["finding_id"], "severity": f["severity"], "type": f["type"], "facet": f["facet"],
        "block_id": f["location"]["block_id"], "char_start": f["location"].get("char_start"),
        "char_end": f["location"].get("char_end"),
        "revision": f.get("suggested_revision") or (f"Human review required: {f.get('question')}" if f.get("question") else ""),
        "requires_human_review": f["type"] == "needs_review",
    } for f in sorted(findings, key=lambda x: (SEV_ORDER.get(x["severity"], 9), x["finding_id"]))]
    needs_review = [{"finding_id": f["finding_id"], "facet": f["facet"], "block_id": f["location"]["block_id"],
                     "quote": f["location"]["quote"], "question": f.get("question"), "issue": f["issue"]}
                    for f in findings if f["type"] == "needs_review"]
    facet_status = {k: {"status": v.get("status"), "checked": v.get("checked"), "notes": v.get("notes"),
                        "findings": v.get("findings", [])} for k, v in (review.get("coverage") or {}).items()}
    unchecked = review.get("unchecked_facets", [])
    result_status = review.get("result_status", "partial")
    summary = review.get("summary", {})
    limitations = [
        "Only the supplied manuscript text was reviewed; no external databases, raw data, figures, supplements or reference full texts were retrieved.",
        "Cited sources were checked only against the manuscript's own reference list and in-text statements; citation support for external claims was not independently verified online.",
        "Heuristic pre-review signals are prompts, not findings; findings require verified verbatim quotes and are limited to the supplied text.",
        "needs_review items are unresolved and require human/author confirmation; they are not asserted as errors.",
        "The number/percentage checks flag inconsistencies within the supplied text; they cannot verify underlying experimental data.",
    ]
    if unchecked:
        limitations.append("Facets not checked: " + ", ".join(unchecked))
    auto_summary = {"n_signals": auto.get("n_signals"), "counts_by_kind": auto.get("counts_by_kind", {}),
                    "numbers": auto.get("numbers", {}),
                    "signal_ids": [s.get("signal_id") for s in auto.get("signals", [])],
                    "note": "signals are deterministic prompts only; only verified findings appear in findings.json"}
    stats = {
        "report_path": "review_report.md",
        "findings": findings,
        "evidence": evidence,
        "revisions": revisions,
        "coverage": facet_status,
        "needs_review": needs_review,
        "unchecked_facets": unchecked,
        "result_status": result_status,
        "summary": summary,
        "limitations": limitations,
        "manuscript_meta": {**review.get("manuscript", {}), "n_sections": len(man.get("sections", [])),
                            "n_references": len(man.get("references", [])),
                            "text_method": man.get("method")},
        "auto_checks_summary": auto_summary,
    }
    auto_provenance = set()

    fields_path = work / "result_fields.json"
    agent_fields = load_json(fields_path, {}) or {}
    if not isinstance(agent_fields, dict):
        agent_fields = {}
    run_status = "complete" if (val_ok and review.get("findings") is not None) else "partial"
    if errors:
        run_status = "partial"

    result = {"case_id": case_id}
    # If the contract itself defines "status", honor the review-status semantics for it.
    contract_has_status = any(f.lower() == "status" for f in fields)
    result["status"] = result_status if contract_has_status else run_status
    result["result_status"] = result_status
    result["run_status"] = run_status
    missing = []
    for f in fields:
        if f in agent_fields:
            result[f] = agent_fields[f]
        elif f.lower() == "status":
            result[f] = result_status
            auto_provenance.add(f)
        else:
            key = AUTO.get(f.lower())
            if key and key in stats:
                result[f] = stats[key]
                auto_provenance.add(f)
            else:
                missing.append(f)
    for k, v in agent_fields.items():
        if k not in result and k not in ("case_id",):
            result[k] = v
    # always include the evidence blocks (unless already provided)
    for k in ("findings", "evidence", "revisions", "coverage", "needs_review", "unchecked_facets",
              "result_status", "summary", "limitations", "review_report", "manuscript"):
        if k not in result:
            result[k] = "review_report.md" if k == "review_report" else stats.get(
                {"manuscript": "manuscript_meta"}.get(k, k))
    srcs = [{"path": f.get("path"), "sha256": f.get("sha256"), "bytes": f.get("bytes")}
            for f in (load_json(out / "input_manifest.json", {}) or {}).get("files", [])]
    result.setdefault("sources", srcs)
    result.setdefault("uncertainty", limitations)
    result.setdefault("change_records", [
        {"stage": "extract", "source": man.get("source_file"), "sha256": man.get("sha256"),
         "method": man.get("method"), "n_blocks": man.get("n_blocks")},
        {"stage": "validate", "n_findings": len(findings), "result_status": result_status,
         "warnings": len(validation_src.get("warnings", []))},
    ])
    result["skill"] = {"name": SKILL_NAME, "version": SKILL_VERSION}
    result["auto_filled_fields"] = sorted(auto_provenance)
    result["missing_contract_fields"] = missing
    if warnings:
        result["warnings"] = warnings
    if missing or warnings or not val_ok:
        result["status_note"] = "; ".join(warnings + ([f"missing fields: {missing}"] if missing else []) +
                                          ([] if val_ok else ["review validation reported errors"]))

    # report: prefer agent-written report, else render
    agent_report = work / "review_report.md"
    if agent_report.exists() and agent_report.stat().st_size > 200:
        shutil.copyfile(agent_report, out / "review_report.md")
        report_source = "agent_written_work_report"
    else:
        (out / "review_report.md").write_text(render_report(case_id, review, man, auto), encoding="utf-8")
        report_source = "auto_generated_from_artifacts"
    write_json(out / "evidence.json", {"case_id": case_id,
                                       "manuscript": stats["manuscript_meta"],
                                       "n_evidence": len(evidence),
                                       "all_verified": all(e["verified"] for e in evidence) if evidence else True,
                                       "evidence": evidence})
    write_json(out / "revisions.json", {"case_id": case_id, "n_revisions": len(revisions),
                                        "revisions": revisions})
    write_json(out / "facet_status.json", {"case_id": case_id, "result_status": result_status,
                                           "facets": facet_status, "unchecked": unchecked,
                                           "needs_review": [x["finding_id"] for x in needs_review]})
    for name in ("review.json", "auto_checks.json", "manuscript.json", "facets.json", "findings.json",
                 "coverage.json", "references.json"):
        src = work / name
        if src.exists():
            shutil.copyfile(src, out / name)

    # recompute status consistency
    non_nr = [f for f in findings if f["type"] != "needs_review"]
    if unchecked:
        expected = "partial"
    elif non_nr:
        expected = "issues_found"
    elif any(f["type"] == "needs_review" for f in findings):
        expected = "needs_review"
    else:
        expected = "pass"
    checks = [
        {"check": "case_id_present", "ok": bool(case_id), "detail": case_id or "missing"},
        {"check": "all_contract_fields_present", "ok": not missing,
         "detail": {"required": fields, "missing": missing}},
        {"check": "review_hard_gates_pass", "ok": val_ok,
         "detail": {"n_errors": len(validation_src.get("errors", [])),
                    "errors": validation_src.get("errors", [])[:5]}},
        {"check": "every_finding_verified", "ok": all(f.get("verified") for f in findings),
         "detail": {"n_findings": len(findings),
                    "unverified": [f["finding_id"] for f in findings if not f.get("verified")]}},
        {"check": "status_consistent", "ok": result_status == expected,
         "detail": {"declared": result_status, "expected": expected}},
        {"check": "needs_review_have_questions",
         "ok": all(f.get("question") for f in findings if f["type"] == "needs_review"),
         "detail": [f["finding_id"] for f in findings if f["type"] == "needs_review" and not f.get("question")]},
        {"check": "report_exists",
         "ok": (out / "review_report.md").exists() and (out / "review_report.md").stat().st_size > 200,
         "detail": report_source},
        {"check": "coverage_matches_findings",
         "ok": all(k in (review.get("coverage") or {}) for k in [f["facet"] for f in findings]),
         "detail": "all finding facets present in coverage"},
        {"check": "all_parts_present",
         "ok": all((out / n).exists() for n in ("evidence.json", "revisions.json", "facet_status.json",
                                                "review.json", "auto_checks.json")),
         "detail": "evidence/revisions/facet_status/review/auto_checks"},
    ]
    gate_ok = all(c["ok"] for c in checks) or (a.allow_missing and all(
        c["ok"] for c in checks if c["check"] != "all_contract_fields_present"))
    try:
        text = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
    except ValueError as exc:
        errors.append(f"non-finite or non-serializable value: {exc}")
        gate_ok = False
        text = json.dumps(result, ensure_ascii=False, indent=2, default=str)
    (out / "result.json").write_text(text + "\n", encoding="utf-8")
    validation = {"case_id": case_id, "gate": "PASS" if gate_ok else "FAIL", "checks": checks,
                  "errors": errors, "warnings": warnings,
                  "result_sha256": sha256_file(out / "result.json"),
                  "required_contract_fields": fields,
                  "auto_filled_fields": sorted(auto_provenance)}
    write_json(out / "validation.json", validation)
    print(json.dumps({"gate": validation["gate"], "case_id": case_id, "status": result.get("status"),
                      "result_status": result_status, "contract_fields": fields, "missing": missing,
                      "failed_checks": [c["check"] for c in checks if not c["ok"]],
                      "n_findings": len(findings), "n_needs_review": len(needs_review),
                      "unchecked": unchecked}, ensure_ascii=False, indent=2))
    if not gate_ok:
        print("FINALIZE FAIL: fix the failed checks, then re-run finalize.py", file=sys.stderr)
    return 0 if gate_ok else 1


if __name__ == "__main__":
    sys.exit(main())
