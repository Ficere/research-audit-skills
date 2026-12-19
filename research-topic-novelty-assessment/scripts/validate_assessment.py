#!/usr/bin/env python3
"""Hard gate for the novelty/feasibility assessment.

Checks: every record screened with a reason+locator; comparison matrix covers
included records with all fields; novelty claims are typed, scoped and never
assert 'first/首创' beyond the provided evidence; feasibility conditions are
consistent with prerequisite status and every stated constraint is addressed;
conflicts/gaps/six coverage classes and uncertainties are present; every
evidence locator resolves.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from assesslib import read_json, resolve_ref  # noqa: E402

DECISIONS = {"include", "exclude", "maybe", "unclear"}
COMPARABILITY = {"comparable", "partially_comparable", "not_comparable"}
NOVELTY_TYPES = {"method", "data", "application_transfer", "conclusion_correction",
                 "problem_definition", "other"}
NOVELTY_STATUS = {"covered", "partially_covered", "not_covered_in_scope", "unclear"}
P_FEAS = {"feasible", "conditionally_feasible", "infeasible", "undetermined"}
P_CAT = {"data", "compute", "experiment", "time", "personnel", "other"}
P_STATUS = {"supported", "assumed", "missing", "blocked"}
COVERAGE = ["question_definition", "search_coverage", "evidence_backlink",
            "conflict_evidence", "synthesis", "research_gap"]
COV_STATUS = {"covered", "partial", "missing"}
RESOLUTIONS = {"kept_as_conflict", "source_preferred", "insufficient"}
ABS_NOVELTY = re.compile(
    r"(\bfirst\s+to\b|\bfirst[- ]ever\b|\bno\s+prior\s+work\b|\bno\s+previous\s+work\b|"
    r"\bno\s+existing\s+work\b|\bnever\s+been\b|\bglobally\s+novel\b|\bworld'?s\s+first\b|"
    r"\bunprecedented\b|首创|全球首次|尚无人研究|无人研究|填补空白|国际领先)", re.I)
SCOPE_QUAL = re.compile(
    r"(within\s+the\s+(provided|supplied|available|searched)\s+(records|sources|corpus|set)|"
    r"in\s+the\s+(provided|supplied|available)\s+(records|sources|corpus)|"
    r"based\s+only\s+on\s+the\s+(provided|supplied)\s+|"
    r"在(给定|所给|本包|本轮检索|上述)(的)?(记录|材料|文献|范围)|限于(所给|给定)记录)", re.I)
EVID_KEYS = ("evidence_ref", "locator", "source_locator", "paper_locator")


def nonempty(v):
    if v is None:
        return False
    if isinstance(v, str):
        return bool(v.strip())
    if isinstance(v, (list, dict)):
        return len(v) > 0
    return True


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--plan", default=None)
    a = ap.parse_args()
    root, work = Path(a.input), Path(a.work)
    plan = read_json(a.plan or (work / "assessment.json"), {}) or {}
    facts = read_json(work / "facts.json", {}) or {}
    recs_doc = read_json(work / "records.json", {}) or {}
    records = recs_doc.get("records", [])
    record_ids = {str(r["record_id"]) for r in records}
    errors, warnings = [], []

    def E(m):
        errors.append(m)

    def W(m):
        warnings.append(m)

    def check_ref(ref, where, required=True):
        if not isinstance(ref, str) or "#" not in ref:
            if required:
                E(f"{where}: missing/invalid evidence locator ({ref!r})")
            return False
        kind, val = resolve_ref(ref, [root, work], facts)
        if kind is None or val is None:
            E(f"{where}: locator does not resolve: {ref}")
            return False
        return True

    if not plan.get("case_id"):
        E("assessment.case_id missing")
    rq = plan.get("research_question") or {}
    if not nonempty(rq.get("original")):
        E("research_question.original missing")
    if rq.get("source_locator"):
        check_ref(rq["source_locator"], "research_question.source_locator")
    else:
        E("research_question.source_locator missing")

    # 1. question decomposition
    qd = plan.get("question_decomposition") or {}
    for k in ("object", "variables", "comparator", "expected_outcome",
              "falsification_condition", "scope", "testable_statement"):
        if not nonempty(qd.get(k)):
            E(f"question_decomposition.{k} missing")

    # 2. screening
    scr = plan.get("screening") or {}
    if scr.get("protocol_source"):
        check_ref(scr["protocol_source"], "screening.protocol_source")
    crit = scr.get("criteria") or {}
    if not (nonempty(crit.get("include")) and nonempty(crit.get("exclude"))):
        proto = recs_doc.get("protocol") or {}
        praw = proto.get("raw") or {}
        inc = crit.get("include") or proto.get("include") or praw.get("include") or praw.get("inclusion")
        exc = crit.get("exclude") or proto.get("exclude") or praw.get("exclude") or praw.get("exclusion")
        if not (nonempty(inc) and nonempty(exc)):
            W("screening.criteria include/exclude not both populated in assessment or protocol")
    decisions = scr.get("decisions") or []
    seen = {}
    for i, d in enumerate(decisions):
        rid = str(d.get("record_id"))
        if rid not in record_ids:
            E(f"screening.decisions[{i}]: unknown record_id {rid}")
        seen[rid] = d
        if d.get("decision") not in DECISIONS:
            E(f"screening.decisions[{i}] ({rid}): decision must be one of {sorted(DECISIONS)}")
        if not nonempty(d.get("reasons")):
            E(f"screening.decisions[{i}] ({rid}): reasons empty")
        check_ref(d.get("locator"), f"screening.decisions[{i}] ({rid}).locator")
    missing_screen = sorted(record_ids - set(seen))
    if missing_screen:
        E(f"screening: records without a decision: {missing_screen}")
    for rid in sorted(set(seen) - record_ids):
        E(f"screening: decision for unknown record {rid}")

    # 3. comparison matrix
    cm = plan.get("comparison_matrix") or []
    cm_ids = set()
    for i, row in enumerate(cm):
        rid = str(row.get("record_id"))
        cm_ids.add(rid)
        if rid not in record_ids:
            E(f"comparison_matrix[{i}]: unknown record_id {rid}")
        for k in ("task", "method", "data", "evaluation", "conclusion"):
            if not nonempty(row.get(k)):
                E(f"comparison_matrix[{i}] ({rid}): field '{k}' missing (use 'not_reported' if truly absent)")
        if row.get("comparability") not in COMPARABILITY:
            E(f"comparison_matrix[{i}] ({rid}): comparability must be one of {sorted(COMPARABILITY)}")
        if row.get("comparability") in ("partially_comparable", "not_comparable") and not nonempty(row.get("why_not")):
            E(f"comparison_matrix[{i}] ({rid}): comparability={row.get('comparability')} requires why_not")
        check_ref(row.get("locator"), f"comparison_matrix[{i}] ({rid}).locator")
    included = {str(d.get("record_id")) for d in decisions if d.get("decision") == "include"}
    uncovered = sorted(included - cm_ids)
    if uncovered:
        E(f"comparison_matrix: included records not compared: {uncovered}")
    for rid in sorted(record_ids - cm_ids):
        if seen.get(rid, {}).get("decision") == "include":
            continue
        W(f"comparison_matrix: record {rid} not in matrix (decision={seen.get(rid, {}).get('decision')})")

    # 4. nearest works
    nw = plan.get("nearest_works") or []
    if not nw:
        E("nearest_works empty: identify the truly nearest works")
    for i, x in enumerate(nw):
        rid = str(x.get("record_id"))
        if rid not in record_ids:
            E(f"nearest_works[{i}]: unknown record_id {rid}")
        if x.get("relation") not in ("closest", "adjacent", "background"):
            E(f"nearest_works[{i}] ({rid}): relation must be closest|adjacent|background")
        if not nonempty(x.get("overlap")) or not nonempty(x.get("difference")):
            E(f"nearest_works[{i}] ({rid}): overlap and difference must be stated")
        if x.get("locator"):
            check_ref(x["locator"], f"nearest_works[{i}].locator")

    # 5. novelty claims
    nc = plan.get("novelty_claims") or []
    if not nc:
        E("novelty_claims empty: assess each novelty statement")
    for i, c in enumerate(nc):
        cid = c.get("claim_id") or f"claim[{i}]"
        if not nonempty(c.get("statement")):
            E(f"novelty_claims {cid}: statement missing")
        if c.get("type") not in NOVELTY_TYPES:
            E(f"novelty_claims {cid}: type must be one of {sorted(NOVELTY_TYPES)}")
        st = c.get("status")
        if st not in NOVELTY_STATUS:
            E(f"novelty_claims {cid}: status must be one of {sorted(NOVELTY_STATUS)}")
        if not nonempty(c.get("rationale")):
            E(f"novelty_claims {cid}: rationale missing")
        check_ref(c.get("locator"), f"novelty_claims {cid}.locator")
        if st in ("covered", "partially_covered"):
            cb = c.get("covered_by") or []
            if not cb:
                E(f"novelty_claims {cid}: status {st} requires covered_by record ids")
            for rid in cb:
                if str(rid) not in record_ids:
                    E(f"novelty_claims {cid}: covered_by unknown record {rid}")
        if st == "not_covered_in_scope":
            text = f"{c.get('statement','')} {c.get('rationale','')}"
            if not SCOPE_QUAL.search(text):
                E(f"novelty_claims {cid}: not_covered_in_scope must state the scope (e.g. 'within the provided records')")
            sc = (plan.get("coverage") or {}).get("search_coverage") or {}
            if sc.get("status") not in ("covered", "partial") or not nonempty(sc.get("evidence")):
                E(f"novelty_claims {cid}: a novelty gap claim needs search_coverage status+evidence")
        stmt = str(c.get("statement", ""))
        if ABS_NOVELTY.search(stmt) and not SCOPE_QUAL.search(stmt):
            E(f"novelty_claims {cid}: absolute novelty wording in statement without an explicit scope qualifier")

    # 6. feasibility
    fe = plan.get("feasibility") or {}
    v = fe.get("verdict")
    if v not in P_FEAS:
        E(f"feasibility.verdict must be one of {sorted(P_FEAS)}")
    prereq = fe.get("prerequisites") or []
    if len(prereq) < 3:
        E("feasibility.prerequisites: at least 3 prerequisites (data/compute/time/personnel etc.) required")
    cats = set()
    any_assumed = any_missing = any_blocked = False
    for i, p in enumerate(prereq):
        nm = p.get("name") or f"prereq[{i}]"
        if not nonempty(p.get("name")):
            E(f"feasibility.prerequisites[{i}]: name missing")
        if p.get("category") not in P_CAT:
            E(f"feasibility.prerequisites[{i}] ({nm}): category must be one of {sorted(P_CAT)}")
        else:
            cats.add(p["category"])
        st = p.get("status")
        if st not in P_STATUS:
            E(f"feasibility.prerequisites[{i}] ({nm}): status must be one of {sorted(P_STATUS)}")
        if st == "supported":
            if not p.get("evidence_ref"):
                E(f"feasibility.prerequisites[{i}] ({nm}): supported requires evidence_ref")
            else:
                check_ref(p["evidence_ref"], f"feasibility.prerequisites[{i}].evidence_ref")
        if st == "assumed" and not nonempty(p.get("note")):
            E(f"feasibility.prerequisites[{i}] ({nm}): assumed requires a note")
        any_assumed |= st == "assumed"
        any_missing |= st == "missing"
        any_blocked |= st == "blocked"
    if len(cats) < 3:
        E(f"feasibility.prerequisites: cover at least 3 categories, got {sorted(cats)}")
    conds, blocks = fe.get("conditions") or [], fe.get("blockers") or []
    if v == "feasible" and (any_assumed or any_missing or any_blocked):
        E("feasibility.verdict feasible contradicts assumed/missing/blocked prerequisites")
    if v == "conditionally_feasible" and not nonempty(conds):
        E("feasibility.verdict conditionally_feasible requires non-empty conditions")
    if v == "infeasible" and not nonempty(blocks):
        E("feasibility.verdict infeasible requires non-empty blockers")
    if v == "undetermined" and not nonempty(plan.get("uncertainties")):
        E("feasibility.verdict undetermined requires uncertainties")
    for i, c in enumerate(conds):
        if not isinstance(c, str) or not c.strip():
            E(f"feasibility.conditions[{i}] must be a non-empty string")
    for i, b in enumerate(blocks):
        if not isinstance(b, str) or not b.strip():
            E(f"feasibility.blockers[{i}] must be a non-empty string")

    # every stated constraint from the case must be addressed somewhere
    constraints = recs_doc.get("constraints") or []
    addressed = " ".join(
        [str(p.get("name", "")) + " " + str(p.get("note", "")) for p in prereq]
        + [str(x) for x in (conds or [])] + [str(x) for x in (blocks or [])]).lower()
    for i, c in enumerate(constraints):
        label = None
        if isinstance(c, dict):
            for k in ("name", "label", "title", "item", "constraint", "id", "category"):
                if c.get(k):
                    label = str(c[k])
                    break
        elif isinstance(c, str):
            label = c
        if not label:
            continue
        toks = [t for t in re.findall(r"[A-Za-z][A-Za-z0-9_\-]{2,}", label.lower()) if t not in
                ("the", "and", "for", "with", "from", "constraint", "case", "this")]
        if label.lower() in addressed or any(t in addressed for t in toks[:3]):
            continue
        E(f"feasibility: case constraint '{label[:60]}' is not addressed in prerequisites/conditions/blockers")

    # 7. conflicts
    conflict_hint = recs_doc.get("conflicts_hint")
    cf = plan.get("conflicts") or []
    if conflict_hint and not cf:
        E("conflicts: input declares competing/opposing evidence but assessment.conflicts is empty")
    for i, c in enumerate(cf):
        cid = c.get("id") or f"conflict[{i}]"
        if not nonempty(c.get("conflict")):
            E(f"conflicts {cid}: conflict statement missing")
        if c.get("resolution") not in RESOLUTIONS:
            E(f"conflicts {cid}: resolution must be one of {sorted(RESOLUTIONS)}")
        if not nonempty(c.get("rationale")):
            E(f"conflicts {cid}: rationale missing")
        for rid in c.get("claim_or_record_ids") or []:
            if str(rid) in record_ids or "#" in str(rid):
                continue
            W(f"conflicts {cid}: reference {rid} is not a known record id")
        for ref in c.get("locators") or []:
            check_ref(ref, f"conflicts {cid}.locators")
        if not (c.get("locators") or []):
            E(f"conflicts {cid}: locators missing")

    # 8. gaps
    gaps = plan.get("gaps") or []
    if not gaps:
        E("gaps empty: research gap / missing evidence must be stated")
    for i, g in enumerate(gaps):
        if not nonempty(g.get("gap")):
            E(f"gaps[{i}]: gap missing")
        ev = g.get("evidence")
        if isinstance(ev, str) and "#" in ev:
            check_ref(ev, f"gaps[{i}].evidence")
        elif isinstance(ev, list):
            for ref in ev:
                if isinstance(ref, str) and "#" in ref:
                    check_ref(ref, f"gaps[{i}].evidence")
        elif not nonempty(ev):
            E(f"gaps[{i}]: evidence missing")

    # 9. coverage (six classes)
    cov = plan.get("coverage") or {}
    for k in COVERAGE:
        c = cov.get(k)
        if not isinstance(c, dict):
            E(f"coverage.{k} missing")
            continue
        if c.get("status") not in COV_STATUS:
            E(f"coverage.{k}.status must be one of {sorted(COV_STATUS)}")
        ev = c.get("evidence") or []
        if c.get("status") in ("covered", "partial") and not nonempty(ev):
            E(f"coverage.{k}: status {c.get('status')} requires evidence")
        for ref in ev if isinstance(ev, list) else [ev]:
            if isinstance(ref, str) and "#" in ref:
                check_ref(ref, f"coverage.{k}.evidence")

    # 10. uncertainty / limitations
    for k in ("uncertainties", "limitations"):
        if not nonempty(plan.get(k)):
            E(f"assessment.{k} must be a non-empty list")

    result = {"result": "PASS" if not errors else "FAIL", "errors": errors, "warnings": warnings,
              "counts": {"records": len(records), "screened": len(seen), "compared": len(cm),
                         "novelty_claims": len(nc), "prerequisites": len(prereq),
                         "conflicts": len(cf), "gaps": len(gaps)}}
    print("VALIDATE " + json.dumps(result, ensure_ascii=False, indent=1))
    print("RESULT: " + result["result"])
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
