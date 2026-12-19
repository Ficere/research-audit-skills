#!/usr/bin/env python3
"""Step 3: review gate — check the agent-authored review.json against the math.

Usage: python3 validate_review.py --work /app/work

review.json must contain: matrix.plans[plan][9 fields], selection (recommended plan,
status, rationale, why_not_others, binding constraints, tie-breaker, sensitivity statement),
numbers_cited (grounded values), evidence_quotes (verbatim, source-located), risks,
confirmations, unknowns, limitations.

Hard errors: missing matrix cells, recommendation contradicting calculations without an
explicit override, wrong numbers, fabricated quotes, unresolvable source_ref, high risk of
the recommended plan lacking fallback, missing confirmations when conditions exist.
Writes work/validation.json.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from clib import get_path, load_json, now_iso, quote_in_source, save_json, _s

MATRIX_FIELDS = ["objective", "hypothesis", "variables", "controls", "steps_readout", "parameters", "resources_time_cost", "risks_exceptions", "evidence"]
NUM_FIELDS = {
    "cost.total": ("cost", "total"), "cost.material_lead_days": ("cost", "material_lead_days"),
    "timeline.total_days": ("timeline", "total_days"), "timeline.limit_days": ("timeline", "limit_days"),
    "timeline.steps_days": ("timeline", "steps_days"), "timeline.equipment_wait_days": ("timeline", "equipment_wait_days"),
    "timeline.ethics_lead_days": ("timeline", "ethics_lead_days"),
    "score": ("score",), "rank": ("rank",), "risk.risk_score": ("risk", "risk_score"),
}


def cell_text(v):
    if isinstance(v, dict):
        parts = [v.get("status"), v.get("value"), v.get("summary"), v.get("note")]
        return " ".join(_s(p) for p in parts if p not in (None, "")).strip()
    if isinstance(v, list):
        return " ; ".join(_s(x) for x in v)
    return _s(v).strip()


def resolve_ref(ref, case, materials_txt, input_dir):
    """Return (ok, text) for a source_ref."""
    ref = _s(ref).strip()
    if not ref:
        return False, ""
    m = re.search(r"b(\d{4})", ref)
    if m and "case.json#" not in ref:
        if f"[b{m.group(1)}]" in materials_txt:
            return True, materials_txt
        return False, ""
    if ref.startswith("case.json#") or ref.startswith("#"):
        path = ref.split("#", 1)[1] if "#" in ref else ref
        found, val = get_path(case, path)
        if not found:
            return False, ""
        return True, _s(val) if not isinstance(val, (dict, list)) else json.dumps(val, ensure_ascii=False)
    # file anchor: try case.json path first, then material text
    if "b" in ref and re.search(r"b\d{4}", ref) and f"[{re.search(r'b\d{4}', ref).group(0)}]" in materials_txt:
        return True, materials_txt
    found, val = get_path(case, ref)
    if found:
        return True, _s(val) if not isinstance(val, (dict, list)) else json.dumps(val, ensure_ascii=False)
    if ref in materials_txt or quote_in_source(ref, materials_txt)[0]:
        return True, materials_txt
    return False, ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    work = Path(args.work)
    calc = load_json(work / "calculations.json")
    review = load_json(work / "review.json")
    analysis = load_json(work / "analysis.json")
    case = load_json(work / "case.pretty.json", {})
    materials_txt = ""
    mp = work / "materials.txt"
    if mp.exists():
        materials_txt = mp.read_text(encoding="utf-8", errors="replace")
    if not calc or not review:
        raise SystemExit("ERROR: calculations.json/review.json missing; run calc_compare.py and write review.json first")
    errors, warnings = [], []
    case_id = calc.get("case_id") or analysis.get("case_id")
    if _s(review.get("case_id")) != _s(case_id):
        warnings.append(f"case_id in review.json ({review.get('case_id')!r}) does not match calculations ({case_id!r})")
    plans = {p["plan_id"]: p for p in calc.get("plans", [])}
    plan_ids = list(plans.keys())
    sel_calc = calc.get("selection", {})

    # ---- matrix
    matrix = review.get("matrix") or {}
    mp_plans = matrix.get("plans") if isinstance(matrix, dict) else None
    if not isinstance(mp_plans, dict):
        errors.append("review.matrix.plans missing")
        mp_plans = {}
    for pid in plan_ids:
        row = mp_plans.get(pid)
        if not isinstance(row, dict):
            errors.append(f"matrix missing plan {pid}")
            continue
        for f in MATRIX_FIELDS:
            t = cell_text(row.get(f))
            if not t:
                errors.append(f"matrix[{pid}].{f} is empty (all 9 comparison fields required: {', '.join(MATRIX_FIELDS)})")
        for extra in row:
            if extra not in MATRIX_FIELDS + ["status", "note", "source_ref"]:
                pass
    for pid in mp_plans:
        if pid not in plans:
            errors.append(f"matrix has unknown plan {pid}")
    for f in MATRIX_FIELDS:
        if not any(isinstance(mp_plans.get(pid), dict) and cell_text(mp_plans[pid].get(f)) for pid in plan_ids):
            errors.append(f"matrix field '{f}' is empty for every plan")

    # ---- selection
    sel = review.get("selection") or {}
    rec_calc = sel_calc.get("recommended_plan")
    rec_rev = _s(sel.get("recommended_plan") or "").strip()
    status_calc = sel_calc.get("status")
    status_rev = _s(sel.get("status") or "").strip()
    override_reason = _s(sel.get("override_reason")).strip()
    if status_rev != status_calc:
        errors.append(f"selection.status='{status_rev}' contradicts calculations.status='{status_calc}'")
    if rec_rev != _s(rec_calc):
        if override_reason:
            if rec_rev not in plans:
                errors.append(f"selection override recommends unknown plan {rec_rev}")
            elif plans[rec_rev]["verdict"] == "infeasible":
                errors.append(f"selection override recommends infeasible plan {rec_rev}: {plans[rec_rev]['blockers']}")
            elif not rec_rev:
                errors.append("selection override has no plan")
            else:
                warnings.append(f"selection overrides calculations recommendation {rec_calc!r} -> {rec_rev!r} with reason (accepted; evidence checked below)")
        else:
            errors.append(f"selection.recommended_plan='{rec_rev}' contradicts calculations='{rec_calc}' (write override_reason + evidence to override)")
    if status_calc == "selected":
        if not _s(sel.get("rationale")).strip() or len(_s(sel.get("rationale"))) < 30:
            errors.append("selection.rationale missing/too short")
    else:
        if not _s(sel.get("rationale")).strip() or len(_s(sel.get("rationale"))) < 20:
            errors.append("when no feasible plan exists, selection.rationale must explain the binding constraints and remediation")
    wno = sel.get("why_not_others") or {}
    if not isinstance(wno, dict):
        wno = {}
    for pid in plan_ids:
        if pid == rec_rev:
            continue
        txt = _s(wno.get(pid) if not isinstance(wno.get(pid), dict) else " ".join(_s(v) for v in wno[pid].values()))
        if len(txt.strip()) < 10:
            errors.append(f"selection.why_not_others[{pid}] missing or too short")
        elif plans[pid]["verdict"] == "infeasible":
            keys = []
            for b in plans[pid]["blockers"]:
                keys.append(b.split(":", 1)[0])
                keys += re.findall(r"[A-Za-z_][A-Za-z0-9_]{2,}", b)
            if not any(k.lower() in txt.lower() for k in keys):
                warnings.append(f"why_not_others[{pid}] does not mention its blockers {plans[pid]['blockers']}")
    bc_rev = sel.get("binding_constraints") or []
    bc_calc = sel_calc.get("binding_constraints") or []
    if bc_rev != bc_calc:
        warnings.append(f"selection.binding_constraints {bc_rev} differ from calculations {bc_calc}")
    if sel_calc.get("near_tie") and not _s(sel.get("tie_breaker_used")).strip():
        errors.append("near_tie=true: selection.tie_breaker_used must state the deterministic tie-breaker")
    sens_changes = (calc.get("sensitivity") or {}).get("changes_on_other_weights") or []
    if sens_changes and not _s(sel.get("sensitivity_statement")).strip():
        errors.append("sensitivity_statement missing although the recommendation changes under alternative weights: " + ", ".join(sens_changes))
    elif sens_changes:
        st = _s(sel.get("sensitivity_statement"))
        ids = [m["id"] for m in calc.get("metrics", [])]
        if not (any(i in st for i in ids) or any(s in st for s in sens_changes) or "weight" in st.lower() or "权重" in st):
            warnings.append("sensitivity_statement does not mention any metric/weight scenario that changes the ranking")

    # ---- numbers cited
    nums = review.get("numbers_cited") or []
    cited_fields = set()
    if status_calc == "selected" and rec_calc in plans:
        for n in nums:
            if _s(n.get("plan_id")) == _s(rec_calc):
                cited_fields.add(_s(n.get("field")))
        for req in ("cost.total", "timeline.total_days", "score"):
            if req not in cited_fields:
                errors.append(f"numbers_cited must include {req} for the recommended plan {rec_calc}")
    for n in nums:
        pid = _s(n.get("plan_id"))
        field = _s(n.get("field"))
        if pid not in plans:
            errors.append(f"numbers_cited references unknown plan {pid}")
            continue
        if field not in NUM_FIELDS:
            errors.append(f"numbers_cited[{pid}].{field}: field not supported (use {', '.join(NUM_FIELDS)})")
            continue
        cur = plans[pid]
        for key in NUM_FIELDS[field]:
            cur = cur.get(key) if isinstance(cur, dict) else None
        val = n.get("value")
        if cur is None:
            warnings.append(f"numbers_cited[{pid}].{field}: calculated value is null; cited value {val!r} cannot be verified")
            continue
        try:
            ok = abs(float(val) - float(cur)) < 1e-6
        except Exception:  # noqa: BLE001
            ok = False
        if not ok:
            errors.append(f"numbers_cited[{pid}].{field}={val!r} does not match recomputed {cur!r}")

    # ---- evidence quotes
    quotes = review.get("evidence_quotes") or []
    if not isinstance(quotes, list):
        quotes = []
    seen_plans = set()
    for q in quotes:
        if not isinstance(q, dict):
            continue
        pid = _s(q.get("plan_id"))
        ref = _s(q.get("source_ref"))
        quote = _s(q.get("quote"))
        if pid not in plans:
            errors.append(f"evidence_quotes has unknown plan_id {pid}")
            continue
        seen_plans.add(pid)
        ok_ref, text = resolve_ref(ref, case, materials_txt, work)
        if not ok_ref:
            errors.append(f"evidence_quotes[{pid}]: source_ref '{ref}' cannot be resolved")
            continue
        okq, mode = quote_in_source(quote, text)
        if not okq:
            errors.append(f"evidence_quotes[{pid}]: quote not verbatim in {ref}: {quote[:80]!r}")
    for pid in plan_ids:
        if pid not in seen_plans:
            errors.append(f"evidence_quotes missing for plan {pid} (at least one verbatim source quote per plan)")
    # selection override evidence
    if override_reason and rec_rev != _s(rec_calc):
        ev = sel.get("evidence") or []
        if not ev:
            errors.append("override_reason given but selection.evidence is empty")
        for e in ev if isinstance(ev, list) else [ev]:
            ok_ref, text = resolve_ref(_s(e.get("source_ref")), case, materials_txt, work)
            if not ok_ref or not quote_in_source(_s(e.get("quote")), text)[0]:
                errors.append(f"selection override evidence invalid: {e}")

    # ---- risks
    rv_risks = review.get("risks") or []
    risk_index = {( _s(r.get("plan_id")), _s(r.get("id"))) : r for r in rv_risks if isinstance(r, dict)}
    if status_calc == "selected" and rec_calc in plans:
        for r in plans[rec_calc]["risk"]["items"]:
            key = (rec_calc, r["id"])
            if r["impact"] == "high":
                if key not in risk_index:
                    errors.append(f"recommended plan {rec_calc} high risk {r['id']} missing from review.risks")
                else:
                    rr = risk_index[key]
                    for f in ("trigger", "mitigation", "fallback", "escalation"):
                        if not _s(rr.get(f)).strip():
                            errors.append(f"review.risks[{rec_calc}/{r['id']}].{f} empty (high risk needs trigger/mitigation/fallback/escalation)")
            elif r["impact"] == "medium" and key in risk_index:
                if not _s(risk_index[key].get("mitigation")).strip() and not _s(risk_index[key].get("fallback")).strip():
                    errors.append(f"review.risks[{rec_calc}/{r['id']}] medium risk needs mitigation or fallback")
    for r in rv_risks:
        if not isinstance(r, dict):
            continue
        if _s(r.get("plan_id")) not in plans:
            errors.append(f"review.risks references unknown plan {r.get('plan_id')}")
        if not _s(r.get("trigger")).strip() or not _s(r.get("mitigation")).strip():
            errors.append(f"review.risks[{r.get('id')}] needs trigger and mitigation")

    # ---- confirmations
    confs = review.get("confirmations") or []
    need_conf = False
    if status_calc == "selected" and rec_calc in plans and plans[rec_calc]["conditions"]:
        need_conf = True
    for p in plans.values():
        if p["ethics"].get("result") in ("pending", "not_started", "submitted", "in_review", "unknown", "not_specified"):
            need_conf = True
        if any(e["required"] and e["status"] in ("external", "purchase", "outsourced", "procurement", "not_specified", "unknown", "available") and e["wait_days"] > 0 for e in p["equipment"]):
            need_conf = True
    if need_conf and not confs:
        errors.append("confirmations empty but the comparison has conditions/pending ethics/equipment waits: add concrete confirmation items")
    for c in confs:
        if not isinstance(c, dict):
            continue
        for f in ("item", "why", "who"):
            if not _s(c.get(f)).strip():
                errors.append(f"confirmations entry missing {f}: {c}")
        if c.get("source_ref"):
            ok_ref, _ = resolve_ref(_s(c.get("source_ref")), case, materials_txt, work)
            if not ok_ref:
                errors.append(f"confirmations source_ref cannot be resolved: {c.get('source_ref')}")
        else:
            warnings.append("confirmation item has no source_ref: " + _s(c.get("item"))[:60])

    # ---- unknowns/limitations
    if not review.get("limitations"):
        errors.append("review.limitations missing (state honest limits, e.g. not an actual lab booking/quote)")
    if not review.get("unknowns"):
        warnings.append("review.unknowns is empty: confirm that no input value is missing or unverifiable")

    out = {
        "generated_at": now_iso(),
        "case_id": case_id,
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "checked": {"plans": len(plan_ids), "matrix_fields": MATRIX_FIELDS, "numbers_cited": len(nums), "evidence_quotes": len(quotes),
                    "risks": len(rv_risks), "confirmations": len(confs)},
        "recommended_plan_calc": rec_calc, "recommended_plan_review": rec_rev,
    }
    save_json(work / "validation.json", out)
    print(f"VALIDATE REVIEW: plans={len(plan_ids)} numbers={len(nums)} quotes={len(quotes)} risks={len(rv_risks)} confirmations={len(confs)}")
    for w in warnings:
        print(f"WARN: {w}")
    for e in errors:
        print(f"ERROR: {e}")
    print(f"RESULT: {'PASS' if out['ok'] else 'FAIL'} -> {work / 'validation.json'}")
    if not out["ok"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
