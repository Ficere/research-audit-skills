#!/usr/bin/env python3
"""Hard gate for the academic translation / bilingual writing package.

Usage: python3 validate_outputs.py --work /app/work

Re-runs check_translation.run_checks and blocks on:
  * missing/empty translations not declared in omissions; unknown segment ids; source_text tampering
  * any unacknowledged flag (number/unit/citation/term/hedge/negation/language); structural
    flags (missing translation, language mismatch, source tampering) can never be acknowledged
  * glossary.json malformed, conflicting with the input glossary, or too thin (<3 terms)
  * term_exceptions without a reason; acknowledged flags without a reason
  * claims.json missing/empty, claims with non-verbatim source_quote or bad segment ids
  * change_log.json missing required lists; acknowledged flags without human_confirmations;
    unresolved items/omissions while overview.status == "ok"
  * overview.json missing or malformed
Writes <work>/translation_checks.json (fresh) and <work>/validation.json.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_translation import load_glossary_entries, run_checks  # noqa: E402
from skillkit import norm_ws, read_json, squash, write_json  # noqa: E402

STATUSES = {"ok", "partial", "insufficient_evidence"}
REQ_LOG_KEYS = ("modifications", "term_decisions", "acknowledged_flags", "human_confirmations", "unresolved")


def verbatim(quote: str, text: str) -> bool:
    if not isinstance(quote, str) or not norm_ws(quote):
        return False
    return (norm_ws(quote) in norm_ws(text)) or (bool(squash(quote)) and squash(quote) in squash(text))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    work = Path(args.work)
    errors, warnings = [], []

    def err(m):
        errors.append(m)

    def warn(m):
        warnings.append(m)

    src_doc = read_json(work / "source_segments.json", default=None)
    if not src_doc or not src_doc.get("segments"):
        print("ERROR: source_segments.json missing or has no segments; run source_extract.py")
        print("RESULT: FAIL")
        return 1
    src = {s["segment_id"]: s for s in src_doc["segments"]}

    bilingual = read_json(work / "bilingual.json", default=None)
    if not isinstance(bilingual, dict):
        err("bilingual.json missing or not a JSON object (agent must write it from source.txt)")
        bilingual = {}
    if bilingual.get("case_id") and str(bilingual.get("case_id")) != str(src_doc.get("case_id")):
        err(f"bilingual.json case_id {bilingual.get('case_id')!r} != source case_id {src_doc.get('case_id')!r}")
    target_lang = (bilingual.get("target_language") or src_doc.get("target_language_hint") or "").lower()[:2]
    if target_lang not in ("zh", "en"):
        err(f"bilingual.json target_language {bilingual.get('target_language')!r} must be 'zh' or 'en'")
    hint = src_doc.get("target_language_hint")
    if hint and target_lang and hint != target_lang:
        warn(f"target_language {target_lang!r} differs from task/case hint {hint!r}; confirm the task asks for this direction")
    segs = bilingual.get("segments")
    if not isinstance(segs, list):
        err("bilingual.json segments must be a list")
        segs = []
    if not isinstance(bilingual.get("omissions", []), list):
        err("bilingual.json omissions must be a list")
    seen_ids = set()
    translations = {}
    for s in segs:
        if not isinstance(s, dict):
            err("bilingual.json segment entry is not an object")
            continue
        sid = s.get("segment_id")
        if sid in seen_ids:
            err(f"bilingual.json duplicate segment_id {sid!r}")
        seen_ids.add(sid)
        if sid not in src:
            err(f"bilingual.json unknown segment_id {sid!r}")
            continue
        if "translation" not in s or not isinstance(s.get("translation"), str):
            err(f"bilingual.json segment {sid}: translation must be a string")
            continue
        translations[sid] = s["translation"]
        st = s.get("source_text")
        if st is not None and norm_ws(st) != norm_ws(src[sid]["text"]):
            err(f"bilingual.json segment {sid}: source_text differs from the extracted source segment (do not alter source)")
    # term exceptions must carry a reason
    for te in bilingual.get("term_exceptions", []) or []:
        if not isinstance(te, dict) or not te.get("segment_id") or not te.get("source_term"):
            err(f"term_exceptions entry malformed: {te!r}")
        elif len(norm_ws(str(te.get("reason") or ""))) < 8:
            err(f"term_exception ({te.get('segment_id')}, {te.get('source_term')}): reason missing/too short")
        elif te.get("segment_id") not in src:
            err(f"term_exception references unknown segment {te.get('segment_id')!r}")

    # ---- fresh deterministic checks ----
    fresh = run_checks(work)
    write_json(work / "translation_checks.json", fresh)
    for f in fresh.get("unacknowledged_flags", []):
        err(f"flag {f['id']} [{f['segment_id']}] {f['type']}: {f['detail']}"
            + ("" if f["type"] not in ("missing_translation", "language_mismatch", "source_mismatch")
               else " (cannot be acknowledged — fix the translation/input)"))
    for f in fresh.get("acknowledged_flags", []):
        warn(f"acknowledged flag {f['id']} [{f['segment_id']}] {f['type']}: {f['detail']}")
    if fresh.get("glossary_conflicts"):
        for cf in fresh["glossary_conflicts"]:
            err(f"glossary conflicts with input glossary for {cf['source_term']!r}: input {cf['input_target']!r} "
                f"vs agent {cf['agent_target']!r}")
    for w in fresh.get("warnings", []):
        warn(w)
    for o in fresh.get("omissions", []):
        warn(f"omitted segment {o['segment_id']}: {o['reason']}")

    # ---- glossary quality ----
    agent_terms = load_glossary_entries(read_json(work / "glossary.json", default={}) or {})
    eff_terms = fresh.get("glossary_effective", [])
    if len(eff_terms) < 3:
        err(f"glossary has only {len(eff_terms)} term(s); a term-consistency check needs at least 3 locked terms "
            "(from /input glossary files and/or work/glossary.json)")
    for g in eff_terms:
        if not g.get("source_term") or not g.get("target_term"):
            err(f"glossary entry malformed: {g!r}")
    used_any = [g for g in eff_terms if any(te["source_term"] == g["source_term"] and te["segments"]
                                            for te in fresh.get("term_usage", []))]
    if eff_terms and not used_any:
        err("none of the glossary terms occurs in the source segments; build the glossary from the actual source text")
    unused = [g["source_term"] for g in eff_terms if g not in used_any]
    if unused and len(unused) <= len(eff_terms):
        warn(f"glossary terms not found in source: {unused[:8]}")
    for g in eff_terms:
        if g["source_term"] not in [a.get("source_term") for a in agent_terms] and not g.get("locked"):
            pass

    # ---- claims.json ----
    claims_doc = read_json(work / "claims.json", default=None)
    claims = []
    if claims_doc is None:
        err("claims.json missing (write >=1 key claim with segment_id + verbatim source_quote for the evidence map)")
    else:
        if isinstance(claims_doc, dict):
            claims = claims_doc.get("claims") or []
        elif isinstance(claims_doc, list):
            claims = claims_doc
        else:
            err("claims.json must be an object with a claims[] list")
        if not isinstance(claims, list) or not claims:
            err("claims.json must contain at least 1 key claim (evidence map)")
            claims = []
    cids = set()
    for c in claims:
        if not isinstance(c, dict):
            err("claim entry is not an object")
            continue
        cid = c.get("id") or "?"
        if cid in cids:
            err(f"claim id duplicate: {cid}")
        cids.add(cid)
        if len(norm_ws(str(c.get("claim") or ""))) < 8:
            err(f"claim {cid}: claim text missing/too short")
        sid = c.get("segment_id")
        if sid not in src:
            err(f"claim {cid}: segment_id {sid!r} not in source segments")
            continue
        q = c.get("source_quote") or ""
        if not verbatim(q, src[sid]["text"]):
            err(f"claim {cid}: source_quote not verbatim in {sid}")
        tq = c.get("translation_quote")
        if tq is not None:
            tr = translations.get(sid, "")
            if not verbatim(tq, tr):
                err(f"claim {cid}: translation_quote not verbatim in the translation of {sid}")

    # ---- change_log.json ----
    change_log = read_json(work / "change_log.json", default=None)
    if not isinstance(change_log, dict):
        err("change_log.json missing or not a JSON object")
        change_log = {}
    for k in REQ_LOG_KEYS:
        if k not in change_log:
            err(f"change_log.json missing key {k!r} (use an empty list when there is nothing to record)")
        elif not isinstance(change_log[k], list):
            err(f"change_log.json {k!r} must be a list")
    for m in change_log.get("modifications", []) or []:
        if not isinstance(m, dict) or len(norm_ws(str(m.get("description") or m.get("change") or ""))) < 4 \
                or len(norm_ws(str(m.get("reason") or ""))) < 4:
            err(f"change_log modification needs description + reason: {m!r}")
    for td in change_log.get("term_decisions", []) or []:
        if not isinstance(td, dict) or not (td.get("source_term") or td.get("term")) \
                or len(norm_ws(str(td.get("decision") or td.get("reason") or ""))) < 4:
            err(f"change_log term_decision needs source_term/term + decision/reason: {td!r}")
    acks = change_log.get("acknowledged_flags", []) or []
    for a in acks:
        if not isinstance(a, dict):
            err("change_log acknowledged_flags entry is not an object")
            continue
        if not (a.get("flag_id") or (a.get("type") and a.get("segment_id")) or (a.get("type") and a.get("detail"))):
            err(f"acknowledged_flags entry needs flag_id or type+segment_id/detail: {a!r}")
        if len(norm_ws(str(a.get("reason") or ""))) < 8:
            err(f"acknowledged flag needs a reason (>=8 chars): {a!r}")
    hcs = change_log.get("human_confirmations", []) or []
    if fresh.get("acknowledged_flags") and not hcs:
        err("flags were acknowledged but change_log.human_confirmations is empty; add the human confirmation item(s)")
    for hc in hcs:
        if isinstance(hc, dict):
            if len(norm_ws(str(hc.get("item") or hc.get("question") or ""))) < 4:
                err(f"human_confirmations entry needs item/question: {hc!r}")
        elif not isinstance(hc, str) or len(norm_ws(hc)) < 4:
            err(f"human_confirmations entry too short: {hc!r}")
    for u in change_log.get("unresolved", []) or []:
        if isinstance(u, dict):
            if len(norm_ws(str(u.get("item") or u.get("question") or ""))) < 4 or \
                    len(norm_ws(str(u.get("reason") or ""))) < 4:
                err(f"unresolved item needs item + reason: {u!r}")
        elif not isinstance(u, str) or len(norm_ws(u)) < 8:
            err(f"unresolved item too short: {u!r}")

    # ---- overview.json ----
    overview = read_json(work / "overview.json", default=None)
    ov_status = None
    if not isinstance(overview, dict):
        err("overview.json missing (write status/summary/limitations)")
        overview = {}
    else:
        ov_status = overview.get("status")
        if ov_status not in STATUSES:
            err(f"overview.status {ov_status!r} not in {sorted(STATUSES)}")
        if len(norm_ws(str(overview.get("summary") or ""))) < 10:
            err("overview.summary missing/too short")
        if not isinstance(overview.get("limitations", []), list):
            err("overview.limitations must be a list")
    if ov_status == "ok":
        if fresh.get("unacknowledged_flags"):
            err('overview.status "ok" but there are unacknowledged flags')
        if fresh.get("omissions"):
            err('overview.status "ok" but some segments are omitted (use partial)')
        if change_log.get("unresolved"):
            err('overview.status "ok" but change_log.unresolved is non-empty (use partial or resolve)')
        if fresh.get("counts", {}).get("translated", 0) < len(src):
            err('overview.status "ok" but not every source segment has a translation')

    validation = {
        "case_id": src_doc.get("case_id"),
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "counts": {
            "source_segments": len(src),
            "translated_segments": fresh.get("counts", {}).get("translated", 0),
            "omitted_segments": len(fresh.get("omissions", [])),
            "flags_total": fresh.get("counts", {}).get("flags_total", 0),
            "flags_unacknowledged": fresh.get("counts", {}).get("flags_unacknowledged", 0),
            "flags_acknowledged": fresh.get("counts", {}).get("flags_acknowledged", 0),
            "glossary_terms": len(eff_terms),
            "claims": len(claims),
            "change_log_modifications": len(change_log.get("modifications", []) or []),
            "human_confirmations": len(change_log.get("human_confirmations", []) or []),
            "unresolved": len(change_log.get("unresolved", []) or []),
        },
    }
    write_json(work / "validation.json", validation)
    for w in warnings:
        print("WARN:", w)
    for e in errors:
        print("ERROR:", e)
    print(f"COUNTS: {validation['counts']}")
    print(f"RESULT: {'PASS' if not errors else 'FAIL'} ({len(errors)} errors, {len(warnings)} warnings)")
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
