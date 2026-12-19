#!/usr/bin/env python3
"""Gate the deliverable against source-fidelity, citation, evidence, change-log rules.

Reads work/materials.json, ledger.json, evidence_auto.json, writing_plan.json,
evidence_map.json, change_log.json, uncertainties.json and the deliverable.
Writes work/verify_report.json. Prints RESULT: PASS/FAIL (n errors, m warnings).

Hard gates (errors):
  deliverable exists and is substantive; no placeholders; numeric traceability;
  citations resolve; required sections / must_include / must_avoid; evidence items
  point to real blocks with verbatim quotes and claims present in the deliverable;
  numeric coverage of evidence; change_log valid and non-empty; uncertainties when
  materials are missing/unreadable; terminology avoid-list; length limits.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (ensure_dir, norm_change_item, norm_evidence_item, norm_uncertainty_item,  # noqa: E402
                    norm_ws, parse_args, read_json, write_json)
from build_ledger import count_words, extract_numbers, mask_text  # noqa: E402

PLACEHOLDER_RE = re.compile(
    r"\b(?:TODO|TBD|FIXME|XXX|Lorem ipsum|CITATION NEEDED|PLACEHOLDER)\b|"
    r"\[(?:insert|placeholder|todo|待补|待填|待定)[^\]]*\]", re.I)
EDIT_TASKS = {"revision", "polish", "format", "citation", "bilingual", "edit"}
VALID_CHANGE_KINDS = {"replace", "insert", "delete", "generated", "source_decision", "omission",
                      "term", "format", "citation", "translation"}
VALID_UNCERTAINTY_TYPES = {"missing_material", "conflict", "needs_author_confirmation",
                           "unverifiable", "scope_limit", "format_assumption", "other"}


def load_list(path, keys=("items", "evidence_map", "changes", "uncertainties", "entries")):
    data = read_json(path, None)
    if data is None:
        return None
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for k in keys:
            if isinstance(data.get(k), list):
                return data[k]
    return []


def main():
    opts, _ = parse_args()
    work = ensure_dir(opts.get("work", "/app/work"))
    materials = read_json(work / "materials.json", {}) or {}
    ledger = read_json(work / "ledger.json", {}) or {}
    plan = read_json(work / "writing_plan.json", {}) or {}
    manifest = read_json(work / "input_manifest.json", {}) or {}
    blocks = materials.get("blocks", [])
    block_map = {b["id"]: b for b in blocks}
    constraints = plan.get("constraints") or {}
    task_type = (plan.get("task_type") or "").lower()
    errors, warnings, checks = [], [], []

    def check(cid, status, detail):
        checks.append({"id": cid, "status": status, "detail": detail})
        if status == "fail":
            errors.append({"check": cid, "detail": detail})
        elif status == "warn":
            warnings.append({"check": cid, "detail": detail})

    def fail(cid, detail):
        check(cid, "fail", detail)

    def ok(cid, detail):
        check(cid, "pass", detail)

    def warn(cid, detail):
        check(cid, "warn", detail)

    # ---------------- deliverable
    dpath = work / "deliverable.md"
    if opts.get("deliverable"):
        dpath = Path(opts["deliverable"])
        if not dpath.is_absolute():
            dpath = work / dpath
    dtext = dpath.read_text(encoding="utf-8", errors="replace") if dpath.exists() else ""
    dnorm = norm_ws(dtext)
    if not dtext.strip():
        fail("deliverable_exists", "deliverable missing or empty: %s" % dpath)
    else:
        ok("deliverable_exists", "%s (%d chars, %d words)" % (dpath, len(dtext), count_words(dtext)))

    # detect edit mode: a draft-like source exists or task type is edit-like
    draft_files = [f["path"] for f in materials.get("files", [])
                   if re.search(r"draft|manuscript|original|source_text|input_text|to_edit|"
                                r"原稿|初稿|修改稿", f["path"], re.I)]
    edit_mode = task_type in EDIT_TASKS and bool(draft_files)

    # ---------------- length
    words = count_words(dtext) if dtext else 0
    mn = constraints.get("min_words")
    mx = constraints.get("max_words")
    if isinstance(mn, (int, float)) and words < mn:
        fail("word_count", "deliverable has %d words < min_words %s" % (words, mn))
    elif isinstance(mx, (int, float)) and words > mx:
        fail("word_count", "deliverable has %d words > max_words %s" % (words, mx))
    else:
        ok("word_count", "%d words (min=%s, max=%s)" % (words, mn, mx))

    # ---------------- required sections / include / avoid
    req_sections = constraints.get("required_sections") or []
    if isinstance(req_sections, str):
        req_sections = [req_sections]
    missing = [s for s in req_sections if norm_ws(s).lower() not in dnorm.lower()]
    if missing:
        fail("required_sections", "missing required sections: %s" % ", ".join(missing))
    else:
        ok("required_sections", "all %d required sections present" % len(req_sections))

    for key, negate in (("must_include", False), ("must_avoid", True)):
        items = constraints.get(key) or []
        if isinstance(items, str):
            items = [items]
        bad = []
        for s in items:
            present = norm_ws(s).lower() in dnorm.lower()
            if negate and present:
                bad.append(s)
            if not negate and not present:
                bad.append(s)
        if bad:
            fail(key, "%s violated: %s" % (key, "; ".join(bad[:5])))
        else:
            ok(key, "%s: %d items honoured" % (key, len(items)))

    # ---------------- placeholders
    if dtext:
        m = PLACEHOLDER_RE.search(dtext)
        if m:
            fail("no_placeholders", "placeholder/unfinished marker found: %r" % m.group(0))
        else:
            ok("no_placeholders", "no placeholder markers")

    # ---------------- numbers (from ledger)
    untraceable = ledger.get("untraceable_numbers") or []
    if untraceable:
        detail = "; ".join("%s (context: %s)" % (u.get("number"), (u.get("context") or "")[:80])
                           for u in untraceable[:8])
        fail("numbers_traceable", "%d deliverable number(s) not found in sources/derivations: %s" % (
            len(untraceable), detail))
    else:
        ok("numbers_traceable", "all deliverable numbers traceable (or declared derivation)")
    um = ledger.get("unit_mismatches") or []
    if um:
        warn("number_units", "; ".join("%s: source units %s" % (u.get("number"), u.get("source_units"))
                                       for u in um[:6]))

    # ---------------- citations
    deliv_cit = (ledger.get("deliverable") or {}).get("citations") or {}
    deliv_refs = (ledger.get("deliverable") or {}).get("reference_entries") or []
    references = ledger.get("references") or []
    n_num = len(deliv_cit.get("numeric") or [])
    n_ay = len(deliv_cit.get("author_year") or [])
    n_doi = len(deliv_cit.get("dois") or [])
    require_cit = constraints.get("require_citations")
    if require_cit is None:
        require_cit = bool(references or deliv_refs or deliv_cit.get("dois"))
    total_cit = n_num + n_ay + n_doi
    if require_cit and total_cit == 0 and words > 40:
        fail("citations_present", "no citation markers/DOIs found in deliverable (require_citations=true)")
    else:
        ok("citations_present", "citation markers: numeric=%d author-year=%d doi=%d" % (n_num, n_ay, n_doi))

    # numeric citations must resolve to a reference entry
    if n_num:
        ref_numbers = {e.get("number") for e in deliv_refs if isinstance(e.get("number"), int)}
        max_ref = max(ref_numbers) if ref_numbers else len(references)
        bad = [n for n in (deliv_cit.get("numeric") or []) if n < 1 or (ref_numbers and n not in ref_numbers)
               or (not ref_numbers and n > max_ref)]
        if bad:
            fail("numeric_citations_resolve",
                 "citation markers without a matching reference entry: %s (entries=%d, refs=%d)" % (
                     bad[:10], len(ref_numbers), len(references)))
        else:
            ok("numeric_citations_resolve", "%d numbered citation markers resolve" % n_num)

    # DOI / arXiv / author-year resolution from evidence_auto + references
    ev_auto = read_json(work / "evidence_auto.json", []) or []
    resolved = {e.get("identifier") for e in ev_auto
                if e.get("kind") == "citation" and e.get("matched") in ("doi", "arxiv", "reference-entry")}
    for kind, key in (("doi", "dois"), ("arxiv", "arxiv")):
        unresolved = [x for x in (deliv_cit.get(key) or []) if x not in resolved and
                      not any(x.lower() in (r.get("doi", "") or "").lower() or
                              x in str(r.get("title", "")) + " " + str(r.get("author", "")) for r in references)]
        if unresolved:
            fail("%s_citations_resolve" % kind, "unresolved %s identifiers: %s" % (kind, unresolved[:6]))
        elif deliv_cit.get(key):
            ok("%s_citations_resolve" % kind, "%d %s identifiers resolve" % (len(deliv_cit[key]), kind))

    ay_unresolved = []
    ev_ay = {e.get("identifier"): e for e in ev_auto if e.get("kind") == "citation" and
             e.get("matched") == "reference-entry"}
    for ay in (deliv_cit.get("author_year") or []):
        if ay in ev_ay:
            continue
        surname, year = (ay.rsplit(" ", 1) + [""])[:2] if " " in ay else ("", "")
        hit = any(surname.lower() in (r.get("first_author") or r.get("author") or "").lower()
                  and (not r.get("year") or str(r.get("year")) == year) for r in references)
        if not hit:
            ay_unresolved.append(ay)
    if ay_unresolved:
        (fail if require_cit else warn)("author_year_resolve",
                                        "author-year citations not matched to reference entries: %s" %
                                        ay_unresolved[:8])
    else:
        ok("author_year_resolve", "author-year citations matched or none present")

    # reference entries should be grounded in a source (warning only)
    if deliv_refs:
        ungrounded = [e["text"][:60] for e in deliv_refs if e["text"] and not
                      any(norm_ws(e["text"][:70]).lower() in norm_ws(b["text"]).lower() for b in blocks)]
        if ungrounded and not any(r.get("type") == "listed" for r in references):
            warn("reference_entries_grounded",
                 "%d reference entries not found verbatim in materials (check formatting): %s" % (
                     len(ungrounded), ungrounded[:3]))
        else:
            ok("reference_entries_grounded", "%d reference entries checked" % len(deliv_refs))

    # ---------------- evidence map
    agent_ev = load_list(work / "evidence_map.json") or []
    if not isinstance(agent_ev, list):
        agent_ev = []
    agent_ev = [norm_evidence_item(x) for x in agent_ev]
    combined_ev = list(agent_ev) + list(ev_auto)
    bad_ev = []
    for i, item in enumerate(agent_ev):
        if not isinstance(item, dict):
            bad_ev.append("item %d is not an object" % i)
            continue
        kind = item.get("kind", "claim")
        if kind in ("assumption", "declared_new") or item.get("strength") == "assumption":
            if not (item.get("claim") or item.get("statement")):
                bad_ev.append("item %d assumption without claim" % i)
            continue
        bid = item.get("block_id")
        quote = item.get("quote") or ""
        claim = item.get("claim") or item.get("statement") or ""
        if not claim:
            bad_ev.append("item %d missing claim" % i)
        elif dtext and norm_ws(claim).lower() not in dnorm.lower():
            parts = [p.strip() for p in re.split(r"\.{3}|…|\[\.\.\.\]", claim) if p.strip()]
            if not (parts and all(norm_ws(p).lower() in dnorm.lower() for p in parts)):
                bad_ev.append("item %d claim not found in deliverable: %r" % (i, claim[:60]))
        if not bid:
            bad_ev.append("item %d missing block_id" % i)
            continue
        blk = block_map.get(bid)
        if not blk:
            bad_ev.append("item %d unknown block_id %s" % (i, bid))
            continue
        sf = item.get("source_file")
        if sf and sf != blk["file"]:
            bad_ev.append("item %d source_file %s != block file %s" % (i, sf, blk["file"]))
        if not quote.strip():
            bad_ev.append("item %d missing verbatim quote" % i)
        elif norm_ws(quote).lower() not in norm_ws(blk["text"]).lower():
            bad_ev.append("item %d quote not verbatim in %s: %r" % (i, bid, quote[:60]))
    if bad_ev:
        fail("evidence_items", "%d evidence problem(s): %s" % (len(bad_ev), "; ".join(bad_ev[:6])))
    else:
        ok("evidence_items", "%d agent items + %d auto items valid" % (len(agent_ev), len(ev_auto)))

    if dtext and not combined_ev:
        fail("evidence_nonempty", "evidence_map is empty (no agent items and no auto evidence)")
    else:
        ok("evidence_nonempty", "%d evidence items" % len(combined_ev))

    # coverage: each deliverable number appears in an evidence item or derivation
    uncovered = []
    deriv = {str(d.get("number")) for d in (plan.get("derivations") or []) if isinstance(d, dict)}
    allowed_new = {str(x) for x in (constraints.get("allow_new_numbers") or [])}
    ev_text = norm_ws(" ".join(str(e.get("claim", "")) + " " + str(e.get("quote", "")) +
                                " " + str(e.get("number", "")) for e in combined_ev if isinstance(e, dict)))
    if dtext:
        for n in extract_numbers(dtext):
            if n["value"] in deriv or n["raw"] in allowed_new or n["value"] in allowed_new:
                continue
            if re.search(r"(?<![\d.])%s(?![\d])" % re.escape(n["raw"]), ev_text):
                continue
            # also accept the canonical value
            if n["value"] != n["raw"] and re.search(r"(?<![\d.])%s(?![\d.])" % re.escape(n["value"]), ev_text):
                continue
            uncovered.append(n["raw"])
    uncovered = sorted(set(uncovered))
    if uncovered:
        warn("evidence_number_coverage",
             "%d number(s) in deliverable not present in any evidence quote/claim: %s" % (
                 len(uncovered), uncovered[:10]))
    else:
        ok("evidence_number_coverage", "all deliverable numbers covered by evidence/derivations")

    # ---------------- change log
    changes = load_list(work / "change_log.json", ("changes", "items", "change_log", "change_records", "entries"))
    if isinstance(changes, list):
        changes = [norm_change_item(x) for x in changes]
    require_cl = constraints.get("require_change_log")
    if require_cl is None:
        require_cl = True
    if changes is None:
        changes = []
    bad_cl = []
    if require_cl and not changes:
        bad_cl.append("change_log is empty")
    for i, c in enumerate(changes):
        if not isinstance(c, dict):
            bad_cl.append("item %d not an object" % i)
            continue
        kind = (c.get("kind") or "").lower()
        reason = c.get("reason") or c.get("why") or ""
        after = c.get("after") or ""
        before = c.get("before") or ""
        if not reason.strip():
            bad_cl.append("item %d missing reason" % i)
        if kind not in VALID_CHANGE_KINDS:
            bad_cl.append("item %d invalid kind %r" % (i, kind))
        if kind in ("replace", "insert") and not after.strip():
            bad_cl.append("item %d %s without after text" % (i, kind))
        if kind == "replace" and not before.strip():
            bad_cl.append("item %d replace without before text" % i)
        if edit_mode and kind in ("replace", "delete") and before.strip():
            if not any(norm_ws(before).lower() in norm_ws(b["text"]).lower() for b in blocks):
                bad_cl.append("item %d before text not found verbatim in sources: %r" % (i, before[:60]))
        loc = c.get("locator") or ""
        if loc and "#" in loc:
            bid = loc.split("#", 1)[1].split("|")[0].strip()
            if re.match(r"^b\d{4}$", bid) and bid not in block_map:
                bad_cl.append("item %d locator block %s not found" % (i, bid))
        if edit_mode and kind in ("insert", "replace") and after.strip():
            if norm_ws(after).lower() not in dnorm.lower():
                bad_cl.append("item %d after text not present in deliverable: %r" % (i, after[:60]))
    if bad_cl:
        fail("change_log", "%d change_log problem(s): %s" % (len(bad_cl), "; ".join(bad_cl[:6])))
    else:
        ok("change_log", "%d change entries valid" % len(changes))

    # ---------------- uncertainties
    uncertainties = load_list(work / "uncertainties.json", ("uncertainties", "items", "open_questions", "entries"))
    if uncertainties is None:
        uncertainties = []
    if isinstance(uncertainties, list):
        uncertainties = [norm_uncertainty_item(x) for x in uncertainties]
    mat_errors = materials.get("errors") or []
    require_unc = constraints.get("require_uncertainties")
    if require_unc is None:
        require_unc = bool(mat_errors) or bool(untraceable)
    bad_unc = []
    if require_unc and not uncertainties:
        bad_unc.append("uncertainties required but list is empty")
    for i, u in enumerate(uncertainties):
        if not isinstance(u, dict):
            bad_unc.append("item %d not an object" % i)
            continue
        if not (u.get("item") or u.get("uncertainty") or u.get("detail")):
            bad_unc.append("item %d missing item/detail" % i)
        utype = u.get("type")
        if utype and utype not in VALID_UNCERTAINTY_TYPES:
            bad_unc.append("item %d unknown type %r" % (i, utype))
    if bad_unc:
        fail("uncertainties", "%d uncertainty problem(s): %s" % (len(bad_unc), "; ".join(bad_unc[:6])))
    else:
        ok("uncertainties", "%d uncertainty entries" % len(uncertainties))
    if not mat_errors and not uncertainties:
        warn("uncertainties_honesty",
             "uncertainties list is empty; state author-confirmation/missing items explicitly or [] if none")

    # ---------------- terminology
    terms = plan.get("terminology") or []
    bad_terms = []
    for t in terms:
        if not isinstance(t, dict):
            continue
        avoid = t.get("avoid") or []
        if isinstance(avoid, str):
            avoid = [avoid]
        for v in avoid:
            if v and norm_ws(v).lower() in dnorm.lower():
                bad_terms.append("%s (avoid: %s)" % (t.get("preferred", ""), v))
    if bad_terms:
        fail("terminology", "avoided term variants used: %s" % "; ".join(bad_terms[:5]))
    else:
        ok("terminology", "%d terminology preferences checked" % len(terms))

    # ---------------- format / language
    fmt = (constraints.get("required_format") or "").lower()
    if fmt == "markdown" and dtext and not re.search(r"(?m)^#{1,6}\s+\S|\n[-*]\s+\S|\n\d+[.)]\s+\S", dtext):
        warn("format", "markdown format requested but no headings/lists detected")
    elif fmt:
        ok("format", "required_format=%s" % fmt)
    lang = (plan.get("language") or "").lower()
    if dtext and lang.startswith("zh") and not re.search(r"[\u4e00-\u9fff]", dtext):
        warn("language", "language=zh but deliverable has no CJK characters")
    if dtext and lang.startswith("en"):
        cjk = len(re.findall(r"[\u4e00-\u9fff]", dtext))
        if cjk > max(10, len(dtext) * 0.05):
            warn("language", "language=en but %d CJK chars present" % cjk)

    # ---------------- material errors
    if mat_errors:
        fresh = [e for e in mat_errors if not any(e[:20] in json.dumps(u, ensure_ascii=False)
                                                 for u in uncertainties)]
        if fresh:
            warn("material_errors", "%d extraction/material error(s) not reflected in uncertainties: %s" %
                 (len(fresh), fresh[:3]))

    # ---------------- summary
    n_fail = sum(1 for c in checks if c["status"] == "fail")
    n_warn = sum(1 for c in checks if c["status"] == "warn")
    result = "PASS" if n_fail == 0 else "FAIL"
    report = {
        "result": result, "errors": errors, "warnings": warnings, "checks": checks,
        "summary": {"errors": n_fail, "warnings": n_warn, "checks": len(checks),
                    "words": words, "evidence_items": len(combined_ev),
                    "change_entries": len(changes), "uncertainty_entries": len(uncertainties),
                    "edit_mode": edit_mode, "task_type": task_type},
        "deliverable_path": str(dpath),
    }
    write_json(work / "verify_report.json", report)
    print("RESULT: %s (%d errors, %d warnings, %d checks)" % (result, n_fail, n_warn, len(checks)))
    for e in errors[:15]:
        print("  ERROR [%s] %s" % (e["check"], e["detail"]))
    for w in warnings[:10]:
        print("  WARN  [%s] %s" % (w["check"], w["detail"]))
    return 0 if result == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
