#!/usr/bin/env python3
"""Build a DRAFT assessment skeleton from retrieval candidates (heuristic hints).

The hints are NOT final judgments: they are based on numeric/direction/negation/scope
signals and are meant for the Agent to review against the full source context.
`--write` also saves <work>/assessments.json as an editable draft (the Agent should
replace/confirm verdicts, reasons, conflicts and limitations before validation).

Heuristics:
  * no candidate or no signal match -> insufficient_evidence
  * quantities present & all present & direction matches -> supported
  * direction/negation explicitly opposite -> contradicted
  * partial quantities, missing scope, causal claim backed only by association ->
    partially_supported (with limitation recorded)
  * close candidates with opposite directions -> conflict note + qualified verdict
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from srclib import jdump, jload, norm_ws


def best_evidence(c, relation="supports"):
    return {"relation": relation, "locator": c["locator"], "quote": c["quote"],
            "source_id": c["source_id"], "page": c.get("page"), "block_id": c.get("block_id"),
            "section": c.get("source_heading", ""), "score": c.get("score"),
            "flags": {k: c.get(k) for k in ("quantity_match", "all_quantities_present",
                                             "direction_in_quote", "negation_in_quote",
                                             "significance_match", "scope_hits",
                                             "causal_markers_in_quote", "term_coverage")}}


def hint_for(atom, cands):
    preserved = atom.get("preserved", {})
    a_type = atom.get("type", "factual")
    a_dir = preserved.get("direction") or "none"
    a_q = preserved.get("quantities") or []
    a_scope = preserved.get("scope") or []
    a_neg = bool(preserved.get("negation"))
    if not cands:
        return ("insufficient_evidence", "low",
                "No source sentence shares enough terms with this atom; the claim is not addressed in the "
                "provided sources. Not contradicted — simply unsupported.", [], [], ["no candidate >= threshold"])
    top = cands[0]
    if top["score"] < 34:
        return ("insufficient_evidence", "low",
                f"Best candidate score {top['score']} is low and only topically overlaps; no sentence states "
                "the claimed relation/quantity. Treat as insufficient, not contradicted.", [], [], [])
    reasons, limitations = [], []
    q = top.get("quote", "")
    import re as _re
    not_assessed = _re.search(r"\bnot\s+(assessed|measured|tested|evaluated|examined|reported|collected)\b|"
                              r"\b(no|without)\s+[^.]{0,40}\b(follow-?up|testing|assessment|measurement|data)\b|"
                              r"未(测|评估|报告|检测)", q, _re.I)
    if not_assessed and not (top.get("quantity_match") or (top.get("term_coverage", 0) > 0.75)):
        return ("insufficient_evidence", "medium",
                f"The source states that this outcome was not measured/assessed ({q[:160]}); therefore the "
                "claim is neither supported nor experimentally disproved — insufficient_evidence.", [], [],
                ["source explicitly says the relevant outcome was not measured"])
    # special-case negation of the claimed effect -> contradicted by affirmative statement
    if a_neg and not top.get("negation_in_quote") and top.get("term_coverage", 0) >= 0.5:
        return ("contradicted", "medium",
                "The claim negates an effect that the best-matching source sentence states affirmatively; "
                f"quote: {q[:180]}", [best_evidence(top, "contradicts")], [], [])
    # special-case null result where the claim asserts an effect direction
    if a_dir != "none" and top.get("direction_in_quote") == "mixed/none" and top.get("negation_in_quote") \
            and top.get("term_coverage", 0) >= 0.45:
        return ("contradicted", "medium",
                "The source reports a null/no-difference result for the claimed comparison, so the claimed "
                f"direction is not supported by this source; quote: {q[:180]}",
                [best_evidence(top, "contradicts")], [], [])
    if top.get("mixed_polarity_in_quote") or (not a_neg and top.get("negation_in_quote")):
        reasons.append("quote contains a negation together with an affirmative comparator; the direction may "
                       "apply to a different outcome/arm — read the full context")
    if a_type == "causal" and not top.get("causal_markers_in_quote"):
        reasons.append("source sentence lacks causal/experimental wording; only association-level evidence")
        limitations.append("causal wording not supported by the retrieved sentence")
    d_in = top.get("direction_in_quote", "none")
    opposite = (a_dir == "increase" and d_in == "decrease") or (a_dir == "decrease" and d_in == "increase")
    q_ok = top.get("all_quantities_present")
    q_match = top.get("quantity_match") or []
    if a_q and q_ok is False:
        reasons.append(f"quantities {a_q} not all present in quote (matched {q_match})")
    scope_ev = []
    if a_scope and not top.get("scope_hits"):
        for c in cands[1:8]:
            import re as _re2
            q2 = c.get("quote", "")
            negated_scope = _re2.search(r"\b(did not|not|never|excluded|without)\b[^.]{0,60}\b(test|include|enroll|"
                                        r"recruit|cover|assess|study|examine)|未(纳入|测试|包括)", q2, _re.I)
            if c.get("scope_hits") and not negated_scope:
                scope_ev.append(best_evidence(c, "context"))
                break
        if not scope_ev:
            reasons.append(f"scope terms {a_scope} not stated in quote")
            limitations.append("scope/population/duration differs or is not stated in the quote")
    # conflicting opposite-direction candidate?
    conflict_ev = []
    for c in cands[1:7]:
        d2 = c.get("direction_in_quote", "none")
        opp2 = (a_dir == "increase" and d2 == "decrease") or (a_dir == "decrease" and d2 == "increase")
        if opp2 and c["score"] >= max(20.0, top["score"] * 0.5) and c.get("all_quantities_present") is not False:
            conflict_ev.append(c)
            break
    if opposite and top.get("term_coverage", 0) >= 0.45:
        return ("contradicted", "medium",
                "The best-matching source sentence states the opposite direction/comparator from the claim "
                f"({top.get('direction_in_quote')} vs claim {a_dir}); quote: {q[:180]}",
                [best_evidence(top, "contradicts")], conflict_ev, reasons + limitations)
    if conflict_ev:
        ev = [best_evidence(top, "supports"), best_evidence(conflict_ev[0], "contradicts")]
        return ("partially_supported", "low",
                "Sources disagree on the direction/outcome; both locations are kept and the verdict is qualified "
                "(conflict noted, not averaged).", ev, conflict_ev,
                reasons + limitations + ["conflicting sources reported"])
    hard_problem = bool(reasons) and (top.get("term_coverage", 0) < 0.55 or
                                      (a_q and q_ok is False) or
                                      (a_type == "causal" and not top.get("causal_markers_in_quote")) or
                                      (a_scope and not top.get("scope_hits")) or
                                      top.get("mixed_polarity_in_quote") or
                                      (not a_neg and top.get("negation_in_quote")))
    if hard_problem:
        return ("partially_supported", "medium",
                "The source supports part of the atom but not all preserved constraints: " + "; ".join(reasons[:4]),
                [best_evidence(top, "supports")] + scope_ev, [], reasons + limitations)
    if a_q and q_ok is True:
        return ("supported", "high",
                "Source sentence contains all claimed quantities " + str(a_q) +
                f" and the matching direction/statement; {a_type} claim matched in section "
                f"{top.get('source_heading') or 'n/a'}.",
                [best_evidence(top, "supports")] + scope_ev, [], limitations)
    if a_dir != "none" and d_in != "mixed/none":
        return ("supported", "medium",
                f"Source sentence matches the claimed direction ({d_in}) and content terms "
                f"(coverage {top.get('term_coverage')}); {a_type} claim matched.",
                [best_evidence(top, "supports")] + scope_ev, [], limitations)
    if top.get("term_coverage", 0) >= 0.65 and not reasons:
        return ("supported", "medium",
                "Source sentence covers the claimed content terms (coverage "
                f"{top.get('term_coverage')}) and has no contradictory signal.",
                [best_evidence(top, "supports")] + scope_ev, [], limitations)
    return ("insufficient_evidence", "low",
            "Candidate is topically related but does not state the claimed relation/quantity/scope; "
            "related topic is not support.", [], [], reasons + limitations)


def claim_verdict(atoms):
    vs = [a["verdict"] for a in atoms]
    if not vs:
        return "insufficient_evidence"
    if all(v == "supported" for v in vs):
        return "supported"
    if any(v == "supported" for v in vs) and any(v in {"contradicted", "insufficient_evidence"} for v in vs):
        return "partially_supported"
    if all(v == "insufficient_evidence" for v in vs):
        return "insufficient_evidence"
    if any(v == "contradicted" for v in vs) and not any(v == "supported" for v in vs):
        return "contradicted" if all(v in {"contradicted", "insufficient_evidence"} for v in vs) else "partially_supported"
    if any(v == "partially_supported" for v in vs):
        return "partially_supported"
    return "insufficient_evidence"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--write", action="store_true", help="also write editable assessments.json draft")
    a = ap.parse_args()
    work = Path(a.work)
    atoms_payload = jload(work / "atoms.json", {}) or {}
    cand_payload = jload(work / "candidates.json", {}) or {}
    by_atom = {x["atom_id"]: x for x in cand_payload.get("atoms", [])}
    claims_in = {c["claim_id"]: c for c in atoms_payload.get("claims", [])}
    out_claims = []
    for cid, claim in claims_in.items():
        atoms_out = []
        for atom in claim.get("atoms", []):
            cands = (by_atom.get(atom["atom_id"]) or {}).get("candidates", [])
            verdict, conf, reason, ev, conflicts, lims = hint_for(atom, cands)
            atoms_out.append({
                "atom_id": atom["atom_id"], "text": atom["text"], "type": atom["type"],
                "preserved": atom.get("preserved", {}),
                "required_evidence": atom.get("required_evidence", []),
                "verdict": verdict, "confidence": conf, "rationale": reason,
                "evidence": ev, "conflicts": [best_evidence(c, "conflicts") for c in conflicts],
                "limitations": lims, "unverified_aspects": [],
                "hint": {"source": "heuristic", "needs_review": True,
                         "top_score": cands[0]["score"] if cands else None,
                         "n_candidates": len(cands),
                         "top_flags": {k: cands[0].get(k) for k in (
                             "quantity_match", "all_quantities_present", "direction_in_quote",
                             "negation_in_quote", "significance_match", "scope_hits",
                             "causal_markers_in_quote", "term_coverage")} if cands else None},
                "candidates": [{"locator": c["locator"], "quote": c["quote"][:500],
                                "score": c["score"]} for c in cands[:5]],
            })
        cv = claim_verdict(atoms_out)
        out_claims.append({
            "claim_id": cid, "claim_text": claim["claim_text"], "verdict": cv,
            "verdict_qualified": (cv + " (draft; review before validation)"),
            "atoms": atoms_out, "conflicts": [],
            "limitations": [x for at in atoms_out for x in at.get("limitations", [])][:8],
            "notes": "DRAFT generated by suggest_verdicts.py from lexical/numeric signals; "
                     "the Agent must review candidates in full context, fix verdicts, rationale, "
                     "both sides of conflicts and scope limitations before validation.",
        })
    draft = {"case_id": (jload(work / "brief.json", {}) or {}).get("case_id"),
             "draft": True, "claims": out_claims,
             "global_notes": {"searched": f"{cand_payload.get('n_sources')} sources, "
                                          f"{cand_payload.get('n_units')} sentences; candidates per atom in candidates.json",
                              "limitations": ["Heuristic hints are not final verdicts; review in context.",
                                              "No external literature was accessed; only provided sources."]}}
    jdump(work / "assessment_skeleton.json", draft)
    if a.write:
        jdump(work / "assessments.json", draft)
    n = sum(len(c["atoms"]) for c in out_claims)
    print(f"DRAFT claims={len(out_claims)} atoms={n} -> assessment_skeleton.json" + (" + assessments.json" if a.write else ""))
    for c in out_claims:
        print(f"  {c['claim_id']} claim={c['verdict']} :: " + ", ".join(f"{a['atom_id']}={a['verdict']}" for a in c["atoms"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
