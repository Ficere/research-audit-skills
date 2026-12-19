#!/usr/bin/env python3
"""Build the difference-attribution ledger.

Explicit attributions authored in repro_plan.json are kept. For comparisons
that failed / could not be judged and have no attribution yet, the script
proposes evidence-linked candidates (always labelled plausible/unsupported,
never 'supported' without an explicit plan entry) or an honest 'unresolved'.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from reprolib import now_iso, read_json, write_json  # noqa: E402

CATEGORIES = [
    "parameter_discrepancy", "environment_difference", "data_or_split_difference",
    "implementation_difference", "randomness_or_seed", "numerical_precision",
    "paper_description_insufficient", "source_unavailable",
    "tolerance_not_predeclared", "run_failure", "unresolved",
]
CONF = {"supported", "plausible", "unsupported"}
NEEDS_ATTRIBUTION = {"fail", "no_predeclared_tolerance", "not_measured",
                     "tolerance_not_predeclared", "unresolved"}


def refs_of_param(p):
    refs = []
    for k in ("evidence_ref", "evidence_refs", "paper_locator", "code_locator"):
        v = p.get(k)
        if isinstance(v, str) and "#" in v:
            refs.append(v)
        elif isinstance(v, list):
            refs.extend([x for x in v if isinstance(x, str) and "#" in x])
    return refs


def eq(a, b):
    try:
        return abs(float(a) - float(b)) <= 1e-12
    except (TypeError, ValueError):
        return str(a).strip() == str(b).strip()


def suggest(comp, plan):
    """Return a list of candidate attribution dicts for one comparison."""
    out = []
    cid = comp.get("comparison_id")
    cand = comp.get("candidate_id")
    # 1. parameter conflicts (paper vs code default / effective)
    for p in plan.get("parameters") or []:
        if not isinstance(p, dict):
            continue
        pv, cd = p.get("paper_value"), p.get("code_default")
        eff = p.get("effective_value")
        conflict = bool(p.get("conflict")) or (pv is not None and cd is not None and not eq(pv, cd))
        if conflict or (eff is not None and pv is not None and not eq(eff, pv)):
            refs = refs_of_param(p)
            if not refs and comp.get("paper_locator"):
                refs = [comp["paper_locator"]]
            out.append({
                "comparison_id": cid, "candidate_id": cand, "category": "parameter_discrepancy",
                "claim": f"parameter '{p.get('name')}' differs: paper={pv} code_default={cd} effective={eff}; verify the run used the paper value.",
                "evidence_refs": refs, "confidence": "plausible",
                "next_check": "Re-run with the paper-declared parameter and inspect the parsed CLI/config value actually used.",
                "auto": True,
            })
    # 2. environment mismatches
    env = plan.get("environment") or {}
    for mm in env.get("mismatches") or []:
        if not isinstance(mm, dict):
            continue
        out.append({
            "comparison_id": cid, "candidate_id": cand, "category": "environment_difference",
            "claim": f"environment field '{mm.get('field')}' differs: declared={mm.get('declared')} observed={mm.get('observed')}.",
            "evidence_refs": [r for r in [mm.get("evidence_ref")] if isinstance(r, str) and "#" in r],
            "confidence": "plausible", "next_check": mm.get("next_check") or "Re-run under the declared environment and compare.",
            "auto": True,
        })
    # 3. seed mismatch
    plan_seed = (plan.get("paper") or {}).get("seed") or plan.get("seed")
    for r in (plan.get("runs") or []):
        if not isinstance(r, dict):
            continue
        if cand and r.get("candidate_id") != cand:
            continue
        if plan_seed is not None and r.get("seed") is not None and not eq(r.get("seed"), plan_seed):
            out.append({
                "comparison_id": cid, "candidate_id": cand, "category": "randomness_or_seed",
                "claim": f"run seed {r.get('seed')} != paper/plan seed {plan_seed}.",
                "evidence_refs": [x for x in [plan.get("seed_locator")] if isinstance(x, str) and "#" in x],
                "confidence": "plausible", "next_check": "Repeat with the declared seed and multiple seeds to separate stochastic spread.",
                "auto": True,
            })
    # 4. sources missing
    for s in plan.get("sources") or []:
        if isinstance(s, dict) and str(s.get("status", "")).lower() in ("missing", "unavailable", "not_declared"):
            out.append({
                "comparison_id": cid, "candidate_id": cand, "category": "source_unavailable",
                "claim": f"source '{s.get('name')}' is {s.get('status')}: {s.get('notes') or ''}".strip(),
                "evidence_refs": [r for r in [s.get("evidence_ref")] if isinstance(r, str) and "#" in r],
                "confidence": "plausible", "next_check": "Register as missing; do not claim it was reproduced.",
                "auto": True,
            })
    # 5. implementation difference for synthesized / non-original candidates
    for c in plan.get("candidates") or []:
        if not isinstance(c, dict):
            continue
        if cand and c.get("candidate_id") not in (None, cand):
            continue
        note = str(c.get("notes", "")) + " " + str(c.get("source", ""))
        if c.get("is_original_author_code") is False or any(
                kw in note.lower() for kw in ("synthes", "organizer", "not original", "reimplement", "toy")):
            out.append({
                "comparison_id": cid, "candidate_id": cand, "category": "implementation_difference",
                "claim": f"candidate '{c.get('candidate_id')}' is a re-implementation / organizer-synthesized method, not the original author code.",
                "evidence_refs": [r for r in [c.get("evidence_ref")] if isinstance(r, str) and "#" in r],
                "confidence": "plausible", "next_check": "Compare against the original repository/commit or flag as method-boundary limitation.",
                "auto": True,
            })
    # 6. tolerance gap
    if comp.get("status") in ("no_predeclared_tolerance", "tolerance_not_predeclared"):
        out.append({
            "comparison_id": cid, "candidate_id": cand, "category": "tolerance_not_predeclared",
            "claim": "no pre-declared tolerance (or tolerance source) is available for this metric; pass/fail cannot be asserted.",
            "evidence_refs": [x for x in [comp.get("paper_locator")] if isinstance(x, str) and x],
            "confidence": "supported" if comp.get("paper_locator") else "plausible",
            "next_check": "Ask the source/task for an explicit tolerance before judging reproducibility.",
            "auto": True,
        })
    if comp.get("status") == "not_measured":
        out.append({
            "comparison_id": cid, "candidate_id": cand, "category": "run_failure",
            "claim": "the metric was not observed in any completed run for this candidate.",
            "evidence_refs": [],
            "confidence": "plausible", "next_check": "Check run_log stderr/exit code; fix environment or entrypoint and re-run.",
            "auto": True,
        })
    # 7. fall back to honest unresolved
    out.append({
        "comparison_id": cid, "candidate_id": cand, "category": "unresolved",
        "claim": "observed deviation is not attributed by available evidence in this package.",
        "evidence_refs": [x for x in [comp.get("paper_locator")] if isinstance(x, str) and x],
        "confidence": "unsupported",
        "next_check": "Record a targeted check (parameter dump, environment diff, seed rerun) before attributing.",
        "auto": True,
    })
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    work = Path(a.work)
    plan = read_json(work / "repro_plan.json", {}) or {}
    comps = (read_json(work / "comparisons.json", {}) or {}).get("comparisons", [])
    explicit = [x for x in (plan.get("attributions") or []) if isinstance(x, dict)]
    have = {x.get("comparison_id") for x in explicit if x.get("comparison_id")}
    out, n = [], 0
    for x in explicit:
        n += 1
        rec = dict(x)
        rec.setdefault("attribution_id", f"att_{n:03d}")
        rec.setdefault("confidence", "plausible")
        rec["auto"] = False
        out.append(rec)
    for comp in comps:
        if comp.get("status") not in NEEDS_ATTRIBUTION:
            continue
        if comp.get("comparison_id") in have:
            continue
        # skip unresolved when category tolerance_not_predeclared already covers it
        got = suggest(comp, plan)
        if not got:
            continue
        # prefer specific categories over bare unresolved when specific evidence exists
        specific = [g for g in got if g["category"] != "unresolved"]
        chosen = specific if specific else got
        for g in chosen:
            if g["category"] == "run_failure" and comp.get("status") != "not_measured":
                continue
            n += 1
            g = dict(g)
            g["attribution_id"] = f"att_{n:03d}"
            g["confidence"] = g.get("confidence", "plausible")
            out.append(g)
    for x in out:
        if x.get("category") not in CATEGORIES:
            x["category"] = "unresolved"
        if x.get("confidence") not in CONF:
            x["confidence"] = "plausible"
    # coverage map
    by_comp = {}
    for x in out:
        by_comp.setdefault(x.get("comparison_id"), []).append(x.get("category"))
    result = {"generated_at": now_iso(), "attributions": out,
              "by_comparison": by_comp,
              "summary": {
                  "total": len(out),
                  "supported": sum(1 for x in out if x["confidence"] == "supported"),
                  "plausible": sum(1 for x in out if x["confidence"] == "plausible"),
                  "unsupported": sum(1 for x in out if x["confidence"] == "unsupported"),
                  "categories": sorted({x["category"] for x in out}),
              }}
    write_json(work / "attributions.json", result)
    print("ATTRIBUTE " + json.dumps({"total": len(out), "summary": result["summary"],
                                     "by_comparison": {k: len(v) for k, v in by_comp.items()}},
                                    ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
