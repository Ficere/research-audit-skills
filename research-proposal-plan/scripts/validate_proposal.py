#!/usr/bin/env python3
"""validate_proposal.py - gate an opening-report / study-plan content model.

Usage:
  python3 scripts/validate_proposal.py --canonical /app/work/proposal.json \
      --input /input --work /app/work [--no-provenance]

Checks the seven required elements and their alignment:
  background (gap) -> research questions (1-3, falsifiable) -> objectives
  (metric/threshold/sample/control/timepoint, mapped to a question) ->
  technical route (work packages with inputs/outputs/dependencies, covering
  every question) -> stage plan (milestones inside the duration, every package
  has a milestone) -> budget (sum <= budget_total, items inside the duration) ->
  risks (data/method/schedule/ethics-or-compliance, each with trigger, impact,
  fallback, decision point inside the duration) -> expected outcomes (mapped to
  objectives with verification and month <= duration).
Also checks evidence: every claim resolves to a verified citation, a source
quote that really appears in the cited lines, or an explicit assumption /
judgment (never an unlabelled assertion). Exit 0 = PASS.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import core  # noqa: E402

RISK_CATEGORIES = {"data", "method", "schedule", "ethics", "compliance", "other"}
EVIDENCE_TYPES = {"citation", "source_data", "assumption", "judgment"}
ELEMENTS = [
    ("background", "研究背景与问题缺口"),
    ("research_questions", "研究问题"),
    ("objectives", "研究目标与考核指标"),
    ("technical_route", "技术路线"),
    ("milestones", "阶段计划与里程碑"),
    ("risks", "风险与备选方案"),
    ("expected_outcomes", "预期成果"),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--canonical", default="/app/work/proposal.json")
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--no-provenance", action="store_true")
    args = ap.parse_args()

    work = core.ensure_dir(args.work)
    canon = core.read_json(args.canonical, None)
    errors, warnings = [], []
    report = {"canonical": str(args.canonical), "errors": errors, "warnings": warnings}
    if not isinstance(canon, dict):
        errors.append("proposal.json missing or not a JSON object")
        core.write_json(work / "validation_report.json", report)
        print("RESULT: FAIL")
        for e in errors:
            print("ERROR:", e)
        return 1

    # ------------------------------------------------------------- structure
    if not canon.get("case_id"):
        errors.append("case_id missing")
    if not str(canon.get("title", "")).strip():
        errors.append("title missing")

    cons = canon.get("constraints") or {}
    if not isinstance(cons, dict):
        errors.append("constraints must be an object")
        cons = {}
    duration = cons.get("duration_months")
    if not isinstance(duration, (int, float)) or duration <= 0:
        errors.append("constraints.duration_months missing or not a positive number "
                      "(extract it from the call/funding text; do not guess)")
        duration = None
    budget_total = cons.get("budget_total")
    if budget_total is not None and (not isinstance(budget_total, (int, float))
                                     or budget_total < 0):
        errors.append("constraints.budget_total must be a non-negative number")
        budget_total = None

    bg = canon.get("background")
    if not isinstance(bg, dict):
        errors.append("background must be an object {gap, known[], unknown[], ...}")
        bg = {}
    if not str(bg.get("gap", "")).strip():
        errors.append("background.gap missing (state the known-unknown-to-test gap)")
    known = bg.get("known") or []
    if not isinstance(known, list) or not known:
        errors.append("background.known must be a non-empty list of established facts")
    unknown = bg.get("unknown") or []
    if not isinstance(unknown, list):
        errors.append("background.unknown must be a list")
        unknown = []

    rqs = canon.get("research_questions")
    if not isinstance(rqs, list) or not rqs:
        errors.append("research_questions must be a non-empty list (1-3 questions)")
        rqs = []
    if len(rqs) > 3:
        errors.append("research_questions has %d entries; too many for an actionable plan "
                      "(keep 1-3 focused, falsifiable questions)" % len(rqs))
    rq_ids = {}
    for i, r in enumerate(rqs):
        rid = r.get("id") or ("RQ%d" % (i + 1))
        r.setdefault("id", rid)
        if rid in rq_ids:
            errors.append("duplicate research question id %r" % rid)
        rq_ids[rid] = r
        if not str(r.get("question", "")).strip():
            errors.append("research question %s has no question text" % rid)
        if not str(r.get("falsifiable", "")).strip():
            errors.append("research question %s is not falsifiable: add `falsifiable` "
                          "(what observation would reject it)" % rid)

    objs = canon.get("objectives")
    if not isinstance(objs, list) or not objs:
        errors.append("objectives must be a non-empty list")
        objs = []
    obj_ids = {}
    for i, o in enumerate(objs):
        oid = o.get("id") or ("O%d" % (i + 1))
        o.setdefault("id", oid)
        if oid in obj_ids:
            errors.append("duplicate objective id %r" % oid)
        obj_ids[oid] = o
        if not str(o.get("objective", "")).strip():
            errors.append("objective %s has no statement" % oid)
        if o.get("maps_to") not in rq_ids:
            errors.append("objective %s maps_to %r which is not a research question"
                          % (oid, o.get("maps_to")))
        for field in ("metric", "threshold", "sample", "control", "timepoint"):
            if not str(o.get(field, "")).strip():
                errors.append("objective %s missing `%s` (verifiable goal needs metric, "
                              "threshold, sample, control and timepoint)" % (oid, field))
        tp = o.get("timepoint_month", o.get("month"))
        if isinstance(tp, (int, float)) and duration and tp > duration:
            errors.append("objective %s timepoint_month %s exceeds duration %s"
                          % (oid, tp, duration))
    for rid in rq_ids:
        if not any(o.get("maps_to") == rid for o in objs):
            errors.append("research question %s has no objective mapped to it" % rid)

    route = canon.get("technical_route")
    if not isinstance(route, dict):
        errors.append("technical_route must be an object {work_packages: [...]}")
        route = {}
    wps = route.get("work_packages")
    if not isinstance(wps, list) or not wps:
        errors.append("technical_route.work_packages must be a non-empty list")
        wps = []
    wp_ids = {}
    for i, w in enumerate(wps):
        wid = w.get("id") or ("WP%d" % (i + 1))
        w.setdefault("id", wid)
        if wid in wp_ids:
            errors.append("duplicate work package id %r" % wid)
        wp_ids[wid] = w
        if not str(w.get("name", "")).strip():
            errors.append("work package %s has no name" % wid)
        if not isinstance(w.get("inputs"), list) or not w.get("inputs"):
            errors.append("work package %s has no inputs" % wid)
        if not isinstance(w.get("outputs"), list) or not w.get("outputs"):
            errors.append("work package %s has no outputs (must hand something to the next "
                          "step)" % wid)
        deps = w.get("depends_on") or []
        if not isinstance(deps, list):
            errors.append("work package %s depends_on must be a list" % wid)
            deps = []
        for d in deps:
            if d not in [x.get("id") for x in wps]:
                errors.append("work package %s depends_on unknown %r" % (wid, d))
        if wid in deps:
            errors.append("work package %s depends on itself" % wid)
        covers = w.get("covers") or []
        for c in covers:
            if c not in rq_ids:
                errors.append("work package %s covers unknown question %r" % (wid, c))
    for rid in rq_ids:
        if not any(rid in (w.get("covers") or []) for w in wps):
            errors.append("research question %s is not covered by any work package" % rid)
    # acyclic dependencies
    state = {}

    def dfs(wid, stack):
        state[wid] = 1
        for d in wp_ids.get(wid, {}).get("depends_on") or []:
            if state.get(d, 0) == 1:
                errors.append("work-package dependency cycle: %s -> %s"
                              % (" -> ".join(stack + [wid]), d))
            elif state.get(d, 0) == 0:
                dfs(d, stack + [wid])
        state[wid] = 2
    for wid in list(wp_ids):
        if state.get(wid, 0) == 0:
            dfs(wid, [])

    ms = canon.get("milestones")
    if not isinstance(ms, list) or not ms:
        errors.append("milestones must be a non-empty list (stage plan)")
        ms = []
    last_month = -1.0
    ms_wp = set()
    for i, m in enumerate(ms):
        mid = m.get("id") or ("M%d" % (i + 1))
        m.setdefault("id", mid)
        mon = m.get("month")
        if not isinstance(mon, (int, float)) or mon <= 0:
            errors.append("milestone %s month missing or not a positive number" % mid)
        else:
            if duration and mon > duration:
                errors.append("milestone %s at month %s exceeds the plan duration %s"
                              % (mid, mon, duration))
            if mon < last_month:
                warnings.append("milestone %s month %s is earlier than the previous "
                                "milestone (%s); check ordering" % (mid, mon, last_month))
            last_month = max(last_month, mon)
        if m.get("wp") and m["wp"] not in wp_ids:
            errors.append("milestone %s references unknown work package %r" % (mid, m.get("wp")))
        if m.get("wp"):
            ms_wp.add(m["wp"])
        if not str(m.get("deliverable", "")).strip():
            errors.append("milestone %s has no deliverable" % mid)
        if not str(m.get("acceptance", "")).strip():
            errors.append("milestone %s has no acceptance criterion" % mid)
    for wid in wp_ids:
        if wid not in ms_wp:
            errors.append("work package %s has no milestone (stage plan must schedule "
                          "every package)" % wid)
    if duration and ms:
        months = [m.get("month") for m in ms if isinstance(m.get("month"), (int, float))]
        if months and max(months) < duration * 0.8:
            warnings.append("last milestone is at month %s, well before the %s-month "
                            "duration; use the remaining time or justify it"
                            % (max(months), duration))

    # ---- budget
    budget = canon.get("budget")
    if budget is None:
        budget = []
    if not isinstance(budget, list):
        errors.append("budget must be a list of {item, category, amount, ...}")
        budget = []
    total = 0.0
    for i, b in enumerate(budget):
        amt = b.get("amount")
        if not isinstance(amt, (int, float)) or amt < 0:
            errors.append("budget item #%d (%s) amount missing or not a non-negative "
                          "number" % (i + 1, b.get("item", "?")))
            continue
        total += amt
        if not str(b.get("item", "")).strip():
            errors.append("budget item #%d has no item name" % (i + 1))
        if not str(b.get("category", "")).strip():
            warnings.append("budget item %s has no category" % b.get("item", i + 1))
        if not str(b.get("basis", "")).strip():
            warnings.append("budget item %s has no basis/quantity explanation"
                            % b.get("item", i + 1))
        if isinstance(b.get("months"), (int, float)) and duration and b["months"] > duration:
            errors.append("budget item %s spans %s months > duration %s"
                          % (b.get("item"), b["months"], duration))
    if budget_total is not None:
        if total > budget_total + 1e-6:
            errors.append("budget total %.2f exceeds budget_total %.2f"
                          % (total, budget_total))
        if budget_total > 0 and total < 0.3 * budget_total:
            warnings.append("budget total %.2f is under 30%% of budget_total %.2f; "
                            "check whether the plan is under-resourced or the budget "
                            "sheet is incomplete" % (total, budget_total))
    elif budget:
        errors.append("budget items exist but constraints.budget_total is missing; "
                      "state the call's budget to verify feasibility")
    report["budget"] = {"total": round(total, 2), "budget_total": budget_total,
                        "currency": cons.get("currency", "")}

    # ---- risks
    risks = canon.get("risks")
    if not isinstance(risks, list) or not risks:
        errors.append("risks must be a non-empty list")
        risks = []
    cats = set()
    for i, r in enumerate(risks):
        rid = r.get("id") or ("R%d" % (i + 1))
        r.setdefault("id", rid)
        cat = r.get("category")
        if cat not in RISK_CATEGORIES:
            errors.append("risk %s has unknown category %r (allowed: %s)"
                          % (rid, cat, sorted(RISK_CATEGORIES)))
        else:
            cats.add(cat)
        for field in ("risk", "trigger", "impact", "fallback", "decision_point"):
            if not str(r.get(field, "")).strip():
                errors.append("risk %s missing `%s` (need risk, trigger signal, impact, "
                              "fallback plan and decision point)" % (rid, field))
        dm = r.get("decision_month")
        if dm is not None:
            if not isinstance(dm, (int, float)) or dm <= 0:
                errors.append("risk %s decision_month must be a positive number" % rid)
            elif duration and dm > duration:
                errors.append("risk %s decision_month %s exceeds duration %s"
                              % (rid, dm, duration))
    required_cats = {"data", "method", "schedule"}
    if cons.get("ethics_required") or "ethics" in (cons.get("required_risk_categories") or []):
        required_cats.add("ethics")
    else:
        required_cats.add("compliance" if "ethics" not in cats else "ethics")
    for c in sorted(required_cats):
        if c not in cats:
            errors.append("risk register does not cover category %r (risks should cover "
                          "data, method, schedule and ethics/compliance)" % c)

    # ---- outcomes
    outs = canon.get("expected_outcomes")
    if not isinstance(outs, list) or not outs:
        errors.append("expected_outcomes must be a non-empty list")
        outs = []
    covered_obj = set()
    for i, d in enumerate(outs):
        did = d.get("id") or ("D%d" % (i + 1))
        d.setdefault("id", did)
        if not str(d.get("outcome", "")).strip():
            errors.append("expected outcome %s is empty" % did)
        maps = d.get("maps_to") or []
        if isinstance(maps, str):
            maps = [maps]
        if not maps:
            errors.append("expected outcome %s maps_to no objective" % did)
        for oid in maps:
            if oid not in obj_ids:
                errors.append("expected outcome %s maps_to unknown objective %r" % (did, oid))
            else:
                covered_obj.add(oid)
        if not str(d.get("verification", "")).strip():
            errors.append("expected outcome %s has no verification method" % did)
        mon = d.get("month")
        if isinstance(mon, (int, float)):
            if duration and mon > duration:
                errors.append("expected outcome %s month %s exceeds duration %s"
                              % (did, mon, duration))
    for oid in obj_ids:
        if oid not in covered_obj:
            errors.append("objective %s has no expected outcome mapped to it" % oid)

    # ------------------------------------------------------------- evidence
    cits = canon.get("citations") or []
    cit_map = {}
    for i, c in enumerate(cits):
        cid = c.get("id")
        if not cid:
            errors.append("citation #%d has no id" % (i + 1))
            continue
        if cid in cit_map:
            errors.append("duplicate citation id %r" % cid)
        cit_map[cid] = c
        if not str(c.get("ref", "")).strip():
            errors.append("citation %s has no ref (author/year/venue/DOI)" % cid)
        if c.get("verified") is False:
            warnings.append("citation %s is marked verified=false; record it in "
                            "uncertainties and do not rely on it for a key claim" % cid)

    claims = canon.get("claims")
    if not isinstance(claims, list) or not claims:
        errors.append("claims must be a non-empty list (key statements with evidence)")
        claims = []
    claim_ids = {}
    cache = {}
    checked_sources = 0
    for i, k in enumerate(claims):
        kid = k.get("id") or ("K%d" % (i + 1))
        k.setdefault("id", kid)
        claim_ids[kid] = k
        if not str(k.get("text", "")).strip():
            errors.append("claim %s has no text" % kid)
        ev = k.get("evidence")
        if not isinstance(ev, list) or not ev:
            errors.append("claim %s has no evidence (citation, source_data quote, or "
                          "explicit assumption/judgment)" % kid)
            continue
        for j, e in enumerate(ev):
            et = e.get("type")
            if et not in EVIDENCE_TYPES:
                errors.append("claim %s evidence #%d has unknown type %r (allowed: %s)"
                              % (kid, j + 1, et, sorted(EVIDENCE_TYPES)))
                continue
            ref = e.get("ref") or e.get("source") or ""
            if et == "citation":
                if ref not in cit_map:
                    errors.append("claim %s cites %r which is not in citations"
                                  % (kid, ref))
                elif cit_map[ref].get("verified") is False:
                    warnings.append("claim %s relies on unverified citation %s" % (kid, ref))
            elif et == "source_data":
                if not ref:
                    errors.append("claim %s source_data evidence has no ref (file#Lx)" % kid)
                    continue
                if args.no_provenance:
                    continue
                text, a, b, path = core.load_cited_text(args.input, ref, cache)
                if path is None:
                    errors.append("claim %s source_data ref %r cannot be resolved"
                                  % (kid, ref))
                    continue
                quote = e.get("quote") or ""
                if not quote:
                    warnings.append("claim %s source_data evidence has no quote; add the "
                                    "exact source excerpt" % kid)
                else:
                    checked_sources += 1
                    if not core.quote_found(quote, text):
                        errors.append("claim %s quote not found at %s :: %s"
                                      % (kid, ref, str(quote)[:100]))
            else:  # assumption / judgment
                if not (e.get("why") or e.get("reason")):
                    warnings.append("claim %s %s evidence has no explanation (`why`); "
                                    "say why it is an assumption/judgment" % (kid, et))

    # references from sections to claims
    def check_claim_refs(where, ids):
        for cid in ids or []:
            if cid not in claim_ids:
                errors.append("%s references unknown claim %r" % (where, cid))
    check_claim_refs("background", bg.get("claims"))
    for r in rqs:
        check_claim_refs("research question %s" % r.get("id"), r.get("claims"))
    for o in objs:
        check_claim_refs("objective %s" % o.get("id"), o.get("claims"))
    used = set()
    for r in rqs:
        used.update(r.get("claims") or [])
    for o in objs:
        used.update(o.get("claims") or [])
    used.update(bg.get("claims") or [])
    for k in claim_ids:
        if k not in used:
            warnings.append("claim %s is not referenced by background/question/objective; "
                            "either cite it or drop it" % k)

    # --------------------------------------------------------------- report
    for name, label in ELEMENTS:
        present = False
        if name == "background":
            present = bool(str(bg.get("gap", "")).strip() and known)
        elif name == "technical_route":
            present = bool(wps)
        elif name == "milestones":
            present = bool(ms)
        else:
            v = canon.get(name)
            present = bool(v)
        report.setdefault("elements", {})[name] = {"label": label, "present": present}
        if not present:
            errors.append("required element missing/empty: %s (%s)" % (name, label))

    report.update({
        "question_count": len(rqs), "objective_count": len(objs),
        "work_package_count": len(wps), "milestone_count": len(ms),
        "risk_count": len(risks), "risk_categories": sorted(cats),
        "outcome_count": len(outs), "budget_item_count": len(budget),
        "citation_count": len(cit_map), "claim_count": len(claims),
        "source_quotes_checked": checked_sources,
        "duration_months": duration, "budget_total": budget_total,
        "constraints": cons, "ok": not errors,
    })
    core.write_json(work / "validation_report.json", report)

    print("== validate proposal ==")
    print("questions=%d objectives=%d WPs=%d milestones=%d risks=%d outcomes=%d "
          "budget_items=%d claims=%d citations=%d"
          % (len(rqs), len(objs), len(wps), len(ms), len(risks), len(outs),
             len(budget), len(claims), len(cit_map)))
    print("duration=%s budget_total=%s budget_sum=%s risk_categories=%s"
          % (duration, budget_total, report["budget"]["total"], sorted(cats)))
    for w in warnings:
        print("WARN:", w)
    for e in errors:
        print("ERROR:", e)
    print("RESULT:", "PASS" if not errors else "FAIL")
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
