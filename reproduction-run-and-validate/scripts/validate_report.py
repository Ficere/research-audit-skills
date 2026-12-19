#!/usr/bin/env python3
"""Gate the reproduction plan/report before assembly.

Checks: evidence locators resolve; pass/fail only with pre-declared tolerance;
observed metrics only from recorded ok runs; every fail has an explicit,
evidence-linked attribution or an explicit unresolved acknowledgement; verdict
is consistent with comparisons; missing materials are registered.
Exit 0 = PASS, 1 = FAIL.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from reprolib import read_json, resolve_ref  # noqa: E402
from attribute_diffs import CATEGORIES  # noqa: E402

VERDICTS = {"reproducible", "partially_reproducible", "not_reproducible", "cannot_determine"}
CONF = {"supported", "plausible", "unsupported"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    root, work = Path(a.input), Path(a.work)
    plan = read_json(work / "repro_plan.json", {}) or {}
    run_log = read_json(work / "run_log.json", {}) or {}
    comps = (read_json(work / "comparisons.json", {}) or {}).get("comparisons", [])
    atts = (read_json(work / "attributions.json", {}) or {}).get("attributions", [])
    facts = read_json(work / "facts.json", {}) or {}
    errors, warnings = [], []

    def E(msg):
        errors.append(msg)

    def W(msg):
        warnings.append(msg)

    if not plan.get("case_id"):
        E("plan.case_id is missing")
    if not plan.get("metrics"):
        E("plan.metrics is empty: no paper-reported metric to validate")
    if not run_log.get("runs"):
        E("run_log.json has no runs; reproduction requires actual execution records")
    if not comps:
        E("comparisons.json is empty (run compare_metrics.py after runs)")

    runs_by_id = {r.get("run_id"): r for r in run_log.get("runs", [])}
    runs_by_cand = {}
    for r in run_log.get("runs", []):
        runs_by_cand.setdefault(r.get("candidate_id"), []).append(r)

    # 1. evidence locators + comparison integrity
    for c in comps:
        cid = c.get("comparison_id")
        if c.get("paper_value") is not None and not c.get("paper_locator"):
            E(f"{cid}: paper_value without paper_locator")
        if c.get("paper_locator"):
            kind, val = resolve_ref(c["paper_locator"], [root, work], facts)
            if kind is None or val is None:
                E(f"{cid}: paper_locator does not resolve/quote: {c['paper_locator']}")
        if c.get("status") in ("pass", "fail"):
            if not c.get("predeclared"):
                E(f"{cid}: pass/fail without pre-declared tolerance")
            if not c.get("tolerance_source"):
                E(f"{cid}: pass/fail without tolerance_source")
            else:
                kind, val = resolve_ref(c["tolerance_source"], [root, work], facts)
                if kind is None or val is None:
                    E(f"{cid}: tolerance_source does not resolve: {c['tolerance_source']}")
        if c.get("observed") is not None:
            r = runs_by_id.get(c.get("run_id"))
            if r is None:
                E(f"{cid}: observed value has no matching run_id in run_log")
            elif r.get("status") != "ok":
                E(f"{cid}: observed value taken from non-ok run {r.get('run_id')} ({r.get('status')})")
        if c.get("status") == "not_measured":
            W(f"{cid}: metric not observed for candidate {c.get('candidate_id')}")

    # 2. attributions
    plan_atts = [x for x in atts if not x.get("auto")]
    plan_att_by_comp = {}
    resolved_plan_ids = {x.get("attribution_id") for x in plan_atts}
    raw_plan_atts = plan.get("attributions") or []
    if len(plan_atts) != len(raw_plan_atts):
        E("attributions.json is stale: explicit plan attributions count differs; re-run attribute_diffs.py")
    for x in atts:
        aid, cid = x.get("attribution_id"), x.get("comparison_id")
        if x.get("category") not in CATEGORIES:
            E(f"{aid}: unknown attribution category {x.get('category')}")
        if not str(x.get("claim") or "").strip():
            E(f"{aid}: empty claim")
        if x.get("confidence") not in CONF:
            E(f"{aid}: confidence must be one of {sorted(CONF)}")
        refs = x.get("evidence_refs") or []
        if x.get("category") != "unresolved" and not refs:
            E(f"{aid}: non-unresolved attribution needs evidence_refs")
        for ref in refs:
            kind, val = resolve_ref(ref, [root, work], facts)
            if kind is None or val is None:
                E(f"{aid}: evidence ref does not resolve/quote: {ref}")
        if x.get("confidence") == "supported" and not refs:
            E(f"{aid}: supported attribution without evidence")
        if x.get("category") == "unresolved" and x.get("confidence") == "supported":
            E(f"{aid}: unresolved attribution cannot be 'supported'")
        if not x.get("auto"):
            plan_att_by_comp.setdefault(cid, []).append(x)
    if len(plan_atts) == len(raw_plan_atts):
        for i, (x, p) in enumerate(zip(plan_atts, raw_plan_atts)):
            if x.get("comparison_id") != p.get("comparison_id") or x.get("category") != p.get("category"):
                E(f"attribution order/content mismatch between plan and attributions.json at index {i}; re-run attribute_diffs.py")

    # 3. every fail / unjudged comparison handled explicitly
    metrics_by_key = {}
    for m in plan.get("metrics") or []:
        if isinstance(m, dict):
            metrics_by_key[(str(m.get("name") or m.get("metric")), m.get("candidate_id"))] = m
    for c in comps:
        if c.get("status") not in ("fail", "no_predeclared_tolerance", "tolerance_not_predeclared"):
            continue
        cid = c.get("comparison_id")
        explicit = [x for x in plan_att_by_comp.get(cid, []) if x.get("category") != "unresolved"]
        m = metrics_by_key.get((c.get("metric"), c.get("candidate_id"))) or metrics_by_key.get((c.get("metric"), None)) or {}
        ack = bool(m.get("unresolved_acknowledged")) or cid in (plan.get("acknowledged_unresolved") or [])
        if c.get("status") == "fail" and not explicit and not ack:
            E(f"{cid} ({c.get('metric')}/{c.get('candidate_id')}): fail without explicit attribution or unresolved_acknowledged")
        if c.get("status") in ("no_predeclared_tolerance", "tolerance_not_predeclared") and not explicit and not ack:
            E(f"{cid}: no pre-declared tolerance and no explicit note/attribution")

    # 4. verdicts consistent with comparisons
    verdicts = plan.get("verdicts") or {}
    candidate_ids = set()
    for c in plan.get("candidates") or []:
        if isinstance(c, dict) and c.get("candidate_id"):
            candidate_ids.add(c["candidate_id"])
    candidate_ids.update(runs_by_cand.keys())
    for cid in sorted(c for c in candidate_ids if c):
        v = verdicts.get(cid)
        if not isinstance(v, dict):
            E(f"verdict missing for candidate {cid}")
            continue
        st = v.get("status")
        if st not in VERDICTS:
            E(f"candidate {cid}: verdict status '{st}' not in {sorted(VERDICTS)}")
            continue
        if not v.get("reasons"):
            E(f"candidate {cid}: verdict needs non-empty reasons")
        cc = [c for c in comps if c.get("candidate_id") == cid]
        n_pass = sum(1 for c in cc if c.get("status") == "pass")
        n_fail = sum(1 for c in cc if c.get("status") == "fail")
        failed_runs = [r for r in runs_by_cand.get(cid, []) if r.get("status") != "ok"]
        if n_fail and st == "reproducible":
            E(f"candidate {cid}: verdict reproducible but {n_fail} comparison(s) failed")
        if not n_fail and n_pass and st == "not_reproducible":
            E(f"candidate {cid}: verdict not_reproducible but no comparison failed")
        if st == "reproducible" and n_pass == 0:
            E(f"candidate {cid}: verdict reproducible without any passing comparison")
        if failed_runs and st == "reproducible":
            E(f"candidate {cid}: verdict reproducible but a run failed ({failed_runs[0].get('run_id')})")

    # 5. missing materials registered
    missing = plan.get("missing") or []
    missing_text = " ".join(str(x) for x in missing).lower()
    for s in plan.get("sources") or []:
        if isinstance(s, dict) and str(s.get("status", "")).lower() in ("missing", "unavailable"):
            nm = str(s.get("name") or s.get("id") or "").lower()
            if nm and nm not in missing_text:
                E(f"source '{s.get('name') or s.get('id')}' is missing but not listed in plan.missing")

    # 6. report fields present
    for key in ("limitations", "status"):
        if key not in plan:
            W(f"plan.{key} not set; assembler will fill a conservative value")
    if not (work / "env_snapshot.json").exists():
        W("env_snapshot.json missing; environment record incomplete")
    if not (plan.get("parameters")):
        W("plan.parameters empty; parameter recovery not documented")

    result = {"result": "PASS" if not errors else "FAIL", "errors": errors,
              "warnings": warnings, "counts": {"comparisons": len(comps), "attributions": len(atts),
                                                "runs": len(run_log.get('runs', []))}}
    print("VALIDATE " + json.dumps(result, ensure_ascii=False, indent=1))
    print("RESULT: " + result["result"])
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
