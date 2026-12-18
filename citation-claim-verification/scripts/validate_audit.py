#!/usr/bin/env python3
"""Hard gate for audit.json (citation/claim verification).

Checks every finding's locator/quote against extracted sources, enforces
category coverage (six facets), status/verdict/severity consistency, and
refuses fabricated or dangling evidence.

Exit 0 = PASS, 1 = FAIL (errors listed).
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

from srclib import jload, quote_in_text

CATEGORIES = [
    "factual_verification",
    "citation_support",
    "method_design",
    "statistical_reporting",
    "argument_chain",
    "academic_norms",
]
STATUSES = {"issue", "no_issue", "needs_review"}
VERDICTS = {"supported", "partially_supported", "not_supported", "contradicted",
            "unverifiable", "no_defect_found"}
SEVERITIES = {"critical", "major", "minor", "info", "none"}
CONFIDENCE = {"high", "medium", "low"}
COVERAGE_STATUS = {"covered", "no_issue_found", "not_applicable"}
LOCATOR_RE = re.compile(r"^S\d+(:p\d+)?(:b\d{4,})$")


def parse_locator(loc: str):
    """`S1:p2:b0007` or `S1:b0007` -> (source_id, page|None, block_id)."""
    if not isinstance(loc, str) or not LOCATOR_RE.match(loc.strip()):
        return None
    parts = loc.strip().split(":")
    sid = parts[0]
    bid = parts[-1]
    page = None
    for p in parts[1:-1]:
        if p.startswith("p") and p[1:].isdigit():
            page = int(p[1:])
    return sid, page, bid


def resolve_locator(block_index, loc: str):
    """Return (record|None, error|None)."""
    parsed = parse_locator(loc)
    if not parsed:
        return None, f"locator format must be S<n>:p<page>:b<id> or S<n>:b<id>, got {loc!r}"
    sid, page, bid = parsed
    rec = block_index.get(bid)
    if not rec:
        return None, f"locator {loc!r}: block {bid} not in sources.json"
    if rec["source_id"] != sid:
        return None, f"locator {loc!r}: block {bid} belongs to {rec['source_id']}, not {sid}"
    if page is not None and rec["page"] != page:
        return None, f"locator {loc!r}: block {bid} is on page {rec['page']}, not {page}"
    return rec, None


def validate_audit(audit, sources, case_json=None):
    errors, warnings = [], []
    block_index = (sources or {}).get("block_index", {})
    source_ids = {s["source_id"] for s in (sources or {}).get("sources", [])}

    if not isinstance(audit, dict):
        return ["audit.json must be a JSON object"], warnings
    if case_json and case_json.get("case_id") and audit.get("case_id") \
            and str(audit["case_id"]) != str(case_json["case_id"]):
        errors.append(f"case_id mismatch: audit={audit['case_id']!r} case.json={case_json['case_id']!r}")
    if not audit.get("case_id"):
        warnings.append("case_id missing in audit.json (build copies it from case.json when available)")

    targets = audit.get("review_targets")
    if not isinstance(targets, list) or not targets:
        errors.append("review_targets must be a non-empty list (what was reviewed, with source_id)")
    else:
        roles = set()
        for i, t in enumerate(targets):
            if not isinstance(t, dict):
                errors.append(f"review_targets[{i}] must be an object")
                continue
            sid = t.get("source_id")
            if sid not in source_ids:
                errors.append(f"review_targets[{i}].source_id {sid!r} not in sources")
            if not (t.get("title") or t.get("name")):
                warnings.append(f"review_targets[{i}] has no title/name")
            roles.add(t.get("role", "under_review"))
        if "under_review" not in roles and "main" not in roles and "target" not in roles:
            warnings.append("no review_targets entry has role=under_review/main/target")

    scope = audit.get("review_scope") or {}
    if not isinstance(scope, dict):
        errors.append("review_scope must be an object")
        scope = {}
    sections = scope.get("sections")
    if not isinstance(sections, list) or len(sections) < 2:
        errors.append("review_scope.sections must list at least 2 sections with checked flags")
    else:
        checked = {str(s.get("section", "")).lower() for s in sections
                   if isinstance(s, dict) and s.get("checked")}
        key_sections = {"methods", "results", "discussion", "abstract", "introduction",
                        "方法", "结果", "讨论", "摘要", "引言"}
        if not (checked & key_sections):
            errors.append("review_scope.sections: none of methods/results/discussion/abstract checked")
    if not isinstance(scope.get("limits"), list) or not scope.get("limits"):
        errors.append("review_scope.limits must be a non-empty list (what could not be checked and why)")
    if not isinstance(audit.get("uncertainties"), list):
        errors.append("uncertainties must be a list (may be empty)")

    cov = audit.get("category_coverage")
    if not isinstance(cov, dict):
        errors.append("category_coverage must be an object keyed by the six categories")
        cov = {}
    for cat in CATEGORIES:
        c = cov.get(cat)
        if not isinstance(c, dict):
            errors.append(f"category_coverage.{cat} missing")
            continue
        st = c.get("status")
        if st not in COVERAGE_STATUS:
            errors.append(f"category_coverage.{cat}.status must be one of {sorted(COVERAGE_STATUS)}, got {st!r}")
        note = (c.get("note") or "").strip()
        if st in ("no_issue_found", "not_applicable") and len(note) < 10:
            errors.append(f"category_coverage.{cat}: note required (>=10 chars) when status={st}")
        if c.get("status") == "not_applicable" and not note:
            errors.append(f"category_coverage.{cat}: not_applicable needs a reason")

    findings = audit.get("findings")
    if not isinstance(findings, list) or not findings:
        errors.append("findings must be a non-empty list")
        findings = []
    if len(findings) < 3:
        warnings.append("fewer than 3 findings; likely incomplete coverage")

    seen_ids = set()
    by_cat = {c: 0 for c in CATEGORIES}
    external_only = 0
    for i, f in enumerate(findings):
        tag = f.get("finding_id") or f"findings[{i}]"
        if not isinstance(f, dict):
            errors.append(f"{tag}: must be an object")
            continue
        fid = f.get("finding_id")
        if not fid:
            errors.append(f"findings[{i}]: finding_id required")
        elif fid in seen_ids:
            errors.append(f"{tag}: duplicate finding_id")
        else:
            seen_ids.add(fid)
        cat = f.get("category")
        if cat not in CATEGORIES:
            errors.append(f"{tag}: category must be one of {CATEGORIES}, got {cat!r}")
        else:
            by_cat[cat] += 1
        status = f.get("status")
        verdict = f.get("verdict")
        severity = f.get("severity")
        if status not in STATUSES:
            errors.append(f"{tag}: status must be one of {sorted(STATUSES)}, got {status!r}")
        if verdict not in VERDICTS:
            errors.append(f"{tag}: verdict must be one of {sorted(VERDICTS)}, got {verdict!r}")
        if severity not in SEVERITIES:
            errors.append(f"{tag}: severity must be one of {sorted(SEVERITIES)}, got {severity!r}")
        allowed = {"issue": {"partially_supported", "not_supported", "contradicted"},
                   "no_issue": {"supported", "no_defect_found"},
                   "needs_review": {"unverifiable"}}.get(status, set())
        if allowed and verdict not in allowed:
            errors.append(f"{tag}: status={status} requires verdict in {sorted(allowed)}, got {verdict}")
        if status == "issue" and severity not in ("critical", "major", "minor"):
            errors.append(f"{tag}: issue severity must be critical/major/minor, got {severity}")
        if status in ("no_issue", "needs_review") and severity != "none":
            errors.append(f"{tag}: status={status} requires severity=none, got {severity}")
        if not isinstance(f.get("claim"), str) or len(f["claim"].strip()) < 8:
            errors.append(f"{tag}: claim must be a non-empty sentence (>=8 chars)")
        if not isinstance(f.get("why"), str) or len(f["why"].strip()) < 20:
            errors.append(f"{tag}: why must explain the judgement (>=20 chars)")
        if f.get("confidence") not in CONFIDENCE:
            errors.append(f"{tag}: confidence must be one of {sorted(CONFIDENCE)}")
        if status in ("issue", "needs_review"):
            if not isinstance(f.get("suggestion"), str) or len(f["suggestion"].strip()) < 10:
                errors.append(f"{tag}: {status} finding needs an actionable suggestion (>=10 chars)")
            else:
                if re.fullmatch(r"(完善|改进|优化|进一步).{0,12}。?", f["suggestion"].strip()):
                    errors.append(f"{tag}: suggestion is generic; name the specific change (rewrite/support/remove/recode)")

        # claim location: always required except needs_review without a locatable claim
        cl = f.get("claim_location")
        if status == "needs_review" and (not cl or not (cl.get("quote") or cl.get("locator"))):
            warnings.append(f"{tag}: needs_review without a claim_location; record the closest locator if possible")
        else:
            if not isinstance(cl, dict):
                errors.append(f"{tag}: claim_location object required")
            else:
                loc = cl.get("locator") or (
                    f"{cl.get('source_id')}:p{cl.get('page')}:{cl.get('block_id')}"
                    if cl.get("source_id") and cl.get("block_id") else None)
                if not loc:
                    errors.append(f"{tag}: claim_location needs locator or source_id+page+block_id")
                else:
                    rec, err = resolve_locator(block_index, loc)
                    if err:
                        errors.append(f"{tag}: claim_location {err}")
                    elif cl.get("page") is not None and rec["page"] != cl.get("page"):
                        errors.append(f"{tag}: claim_location page {cl.get('page')} != {rec['page']}")
                    if not isinstance(cl.get("quote"), str) or len(cl["quote"].strip()) < 8:
                        errors.append(f"{tag}: claim_location.quote must quote the original text (>=8 chars)")
                    elif rec and not quote_in_text(cl["quote"], rec["text"]):
                        errors.append(f"{tag}: claim_location.quote is not verbatim in {loc}")

        # evidence
        evs = f.get("evidence")
        if not isinstance(evs, list):
            errors.append(f"{tag}: evidence must be a list")
            evs = []
        if status == "issue" and not evs:
            errors.append(f"{tag}: issue finding needs at least one evidence item")
        local_ev = 0
        for j, ev in enumerate(evs):
            etag = f"{tag}.evidence[{j}]"
            if not isinstance(ev, dict):
                errors.append(f"{etag}: must be an object")
                continue
            ext = ev.get("external_source")
            if ext and not ev.get("locator") and not ev.get("block_id"):
                if not isinstance(ext, dict) or not str(ext.get("url", "")).startswith("http"):
                    errors.append(f"{etag}: external_source needs a http(s) url")
                else:
                    warnings.append(f"{etag}: external evidence cannot be verified offline; status should stay honest")
                continue
            loc = ev.get("locator") or (
                f"{ev.get('source_id')}:p{ev.get('page')}:{ev.get('block_id')}"
                if ev.get("source_id") and ev.get("block_id") else None)
            if not loc:
                errors.append(f"{etag}: evidence needs locator/source_id+block_id or external_source")
                continue
            rec, err = resolve_locator(block_index, loc)
            if err:
                errors.append(f"{etag}: {err}")
                continue
            q = ev.get("quote")
            if not isinstance(q, str) or len(q.strip()) < 8:
                errors.append(f"{etag}: quote must quote the supporting original text (>=8 chars)")
            elif not quote_in_text(q, rec["text"]):
                errors.append(f"{etag}: quote is not verbatim in {loc}")
            else:
                local_ev += 1
            if not (ev.get("note") or ev.get("why")):
                warnings.append(f"{etag}: add note explaining how this evidence decides the verdict")
        if status == "issue" and local_ev == 0:
            external_only += 1
            errors.append(f"{tag}: issue finding has no locally verifiable evidence "
                          "(external-only evidence must be status=needs_review)")

        if cat == "citation_support" and not (f.get("cited_work") or "").strip():
            errors.append(f"{tag}: citation_support finding needs cited_work (which work is cited and its identified source)")
        if cat == "citation_support" and status == "issue" and not (f.get("support_gap") or "").strip():
            errors.append(f"{tag}: citation_support issue needs support_gap (what the cited work does/doesn't show)")
        if cat == "statistical_reporting" and status == "issue":
            q = f.get("quantities")
            if not isinstance(q, list) or not q or not all(isinstance(x, dict) and x.get("label") for x in q):
                errors.append(f"{tag}: statistical_reporting issue needs quantities[] with label + reported values")

    for cat in CATEGORIES:
        c = cov.get(cat) if isinstance(cov, dict) else None
        if isinstance(c, dict) and c.get("status") == "covered" and by_cat[cat] == 0:
            errors.append(f"category_coverage.{cat}=covered but no finding has that category")
        if isinstance(c, dict) and c.get("status") == "no_issue_found" and by_cat[cat] != 0:
            errors.append(f"category_coverage.{cat}=no_issue_found but findings exist for it "
                          "(use status=covered or reclassify)")

    if external_only:
        warnings.append(f"{external_only} issue finding(s) rely only on external evidence")
    return errors, warnings


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--audit", default="/app/work/audit.json")
    ap.add_argument("--sources", default="/app/work/sources.json")
    ap.add_argument("--case", default="/input/case.json")
    a = ap.parse_args()
    audit = jload(Path(a.audit))
    if audit is None:
        raise SystemExit(f"cannot read {a.audit}")
    sources = jload(Path(a.sources)) or {}
    case = jload(Path(a.case)) if Path(a.case).exists() else None
    errors, warnings = validate_audit(audit, sources, case)
    for w in warnings:
        print("WARN", w)
    if errors:
        for e in errors:
            print("ERROR", e)
        print(f"RESULT: FAIL ({len(errors)} errors, {len(warnings)} warnings)")
        raise SystemExit(1)
    print(f"RESULT: PASS (0 errors, {len(warnings)} warnings)")


if __name__ == "__main__":
    main()
