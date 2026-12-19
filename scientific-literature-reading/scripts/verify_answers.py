#!/usr/bin/env python3
"""Gate reading_plan.json + answers.json against the extracted materials.

Every answer must point to real [bNNNN] blocks with verbatim quotes; numeric claims must be
grounded in quotes / declared derivations / the question; unanswerable items must state the
searched scope; translations must preserve numbers and the glossary.

Exit 0 only on RESULT: PASS.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import block_map, norm_text, quote_in_text, read_json, write_json  # noqa: E402

TASK_TYPES = {"qa", "extraction", "translation", "verification", "summary", "table", "calculation"}
STATUSES = {"ok", "partial", "unanswerable", "not_attempted"}
CONF = {"high", "medium", "low"}
NUM_RE = re.compile(r"(?<![A-Za-z0-9_.])\d+(?:[.,]\d+)*%?")


def numbers_in(text):
    if text is None:
        return set()
    if not isinstance(text, str):
        text = json.dumps(text, ensure_ascii=False)
    t = re.sub(r"\bb\d{4}\b", " ", text)
    t = re.sub(r"(\d)\s+%", r"\1%", t)
    out = set()
    for m in NUM_RE.finditer(t):
        tok = m.group(0).rstrip(".,").replace(",", "")
        if tok:
            out.add(tok)
    return out


def _num_close(a, b):
    """same value, or same after rounding a/b to 1-2 decimals, or percent/proportion pair"""
    a = a.rstrip("%")
    b = b.rstrip("%")
    try:
        fa, fb = float(a), float(b)
    except Exception:
        return a == b
    if abs(fa - fb) < 1e-9:
        return True
    for nd in (0, 1, 2):
        if abs(round(fa, nd) - round(fb, nd)) < 1e-9:
            return True
    for x, y in ((fa * 100, fb), (fb * 100, fa), (fa / 100, fb), (fb / 100, fa)):
        if abs(x - y) < 1e-6:
            return True
    return False


def grounded(num, allowed):
    return any(_num_close(num, a) for a in allowed)


def _text_of(v):
    if v is None:
        return ""
    if isinstance(v, str):
        return v
    return json.dumps(v, ensure_ascii=False)


def _err(errors, code, msg, where=""):
    errors.append({"code": code, "msg": msg, "where": where})


def run_validation(work):
    work = Path(work)
    errors, warnings = [], []
    manifest = read_json(work / "input_manifest.json", {}) or {}
    blocks = block_map(work)
    if not blocks:
        _err(errors, "E_NO_MATERIALS", "blocks.json missing/empty; run extract_docs.py first")
        return {"ok": False, "errors": errors, "warnings": warnings}
    plan = read_json(work / "reading_plan.json", None)
    answers_doc = read_json(work / "answers.json", None)
    if plan is None:
        _err(errors, "E_PLAN_MISSING", "reading_plan.json not found; write plan first (reference/reading_plan_schema.md)")
    if answers_doc is None:
        _err(errors, "E_ANSWERS_MISSING", "answers.json not found; write answers per schema")
    if plan is None or answers_doc is None:
        return {"ok": False, "errors": errors, "warnings": warnings}
    if not isinstance(plan, dict) or not isinstance(answers_doc, dict):
        _err(errors, "E_STRUCTURE", "reading_plan.json and answers.json must be objects")
        return {"ok": False, "errors": errors, "warnings": warnings}

    cid = manifest.get("case_id")
    for name, doc in (("reading_plan.json", plan), ("answers.json", answers_doc)):
        if cid and str(doc.get("case_id")) != str(cid):
            _err(errors, "E_CASE_ID", f"{name}: case_id={doc.get('case_id')!r} != manifest {cid!r}", name)

    # plan
    if len(norm_text(plan.get("task_summary") or "")) < 10:
        _err(errors, "E_PLAN_SUMMARY", "reading_plan.task_summary missing/too short", "reading_plan")
    pq = plan.get("questions") or []
    if not isinstance(pq, list) or not pq:
        _err(errors, "E_PLAN_QUESTIONS", "reading_plan.questions[] missing", "reading_plan")
        pq = []
    plan_by_id = {}
    for i, q in enumerate(pq):
        if not isinstance(q, dict):
            _err(errors, "E_STRUCTURE", f"reading_plan.questions[{i}] must be an object", "reading_plan")
            continue
        qid = str(q.get("question_id") or q.get("id") or "")
        if not qid:
            _err(errors, "E_PLAN_QID", f"reading_plan.questions[{i}] needs question_id", "reading_plan")
            continue
        if qid in plan_by_id:
            _err(errors, "E_PLAN_DUP", f"duplicate question_id {qid}", "reading_plan")
        if len(norm_text(q.get("text") or "")) < 5:
            _err(errors, "E_PLAN_QTEXT", f"{qid}: question text missing/too short", "reading_plan")
        if q.get("type") not in TASK_TYPES:
            _err(errors, "E_PLAN_QTYPE", f"{qid}: type must be one of {sorted(TASK_TYPES)}", "reading_plan")
        if not str(q.get("source_hint") or "").strip():
            warnings.append({"code": "W_PLAN_HINT", "msg": f"{qid}: source_hint empty (where in task.md/case.json this task comes from)", "where": "reading_plan"})
        plan_by_id[qid] = q
    # auto questions from case.json must be covered by the plan
    auto_qs = read_json(work / "questions.json", []) or []
    for aq in auto_qs:
        aq_text = norm_text(aq.get("text") or "").lower()
        aq_id = str(aq.get("question_id") or "")
        matched = any(
            (qid == aq_id) or (aq_text and aq_text in norm_text(q.get("text") or "").lower()) or
            (aq_text and norm_text(q.get("text") or "").lower() in aq_text) or
            _tok_jaccard(aq_text, norm_text(q.get("text") or "").lower()) >= 0.5
            for qid, q in plan_by_id.items())
        if not matched:
            _err(errors, "E_PLAN_COVERAGE", f"case.json question {aq_id} not covered by reading_plan: {aq_text[:80]}", "reading_plan")

    # glossary
    glossary = plan.get("glossary") or []
    if not isinstance(glossary, list):
        _err(errors, "E_GLOSSARY", "reading_plan.glossary must be a list", "reading_plan")
        glossary = []
    for g in glossary:
        if not isinstance(g, dict) or not str(g.get("source_term") or "").strip() or not str(g.get("target_term") or "").strip():
            _err(errors, "E_GLOSSARY", "glossary entries need source_term and target_term", "reading_plan")

    # answers
    ans = answers_doc.get("answers") or []
    if not isinstance(ans, list) or not ans:
        _err(errors, "E_ANSWERS_EMPTY", "answers.json.answers[] missing", "answers.json")
        ans = []
    answered = {}
    n_ok = 0
    for i, item in enumerate(ans):
        if not isinstance(item, dict):
            _err(errors, "E_STRUCTURE", f"answers[{i}] must be an object", "answers.json")
            continue
        qid = str(item.get("question_id") or "")
        where = f"answers[{qid or i}]"
        if qid not in plan_by_id:
            _err(errors, "E_UNKNOWN_QID", f"{where}: question_id not in reading_plan", where)
            continue
        if qid in answered:
            _err(errors, "E_ANSWER_DUP", f"{where}: duplicate answer for {qid}", where)
        answered[qid] = item
        plan_q = plan_by_id[qid]
        status = item.get("status")
        if status not in STATUSES:
            _err(errors, "E_STATUS", f"{where}: status must be one of {sorted(STATUSES)}", where)
        ttype = item.get("task_type") or plan_q.get("type")
        if ttype not in TASK_TYPES:
            _err(errors, "E_TASKTYPE", f"{where}: task_type {ttype!r} invalid", where)
        if ttype != plan_q.get("type"):
            warnings.append({"code": "W_TYPE_DIFF", "msg": f"{where}: task_type {ttype} != plan type {plan_q.get('type')}", "where": where})
        answer_text = _text_of(item.get("answer"))
        if str(item.get("confidence") or "") not in ("", *CONF):
            _err(errors, "E_CONFIDENCE", f"{where}: confidence must be high/medium/low", where)

        evidence = item.get("evidence") or []
        if not isinstance(evidence, list):
            _err(errors, "E_EVIDENCE", f"{where}: evidence must be a list", where)
            evidence = []
        ev_nums = set()
        quotes_text = []
        for j, ev in enumerate(evidence):
            if not isinstance(ev, dict):
                _err(errors, "E_EVIDENCE", f"{where}: evidence[{j}] must be an object", where)
                continue
            bid = str(ev.get("block_id") or ev.get("ref") or "")
            if bid not in blocks:
                _err(errors, "E_BLOCK", f"{where}: evidence[{j}] block {bid!r} not found", where)
                continue
            b = blocks[bid]
            quote = str(ev.get("quote") or "")
            if len(norm_text(quote)) < 5:
                _err(errors, "E_QUOTE_EMPTY", f"{where}: evidence[{j}] quote missing/too short (>=5 chars, verbatim)", where)
            elif not quote_in_text(quote, b["text"]):
                _err(errors, "E_QUOTE_NOT_FOUND", f"{where}: quote not found verbatim in [{bid}] {b['file']} {b['locator']}", where)
            if not str(ev.get("file") or "").strip() and not str(ev.get("locator") or "").strip():
                warnings.append({"code": "W_EV_LOCATOR", "msg": f"{where}: evidence[{j}] has no file/locator fields (block {bid} implies {b['file']} | {b['locator']})", "where": where})
            if ev.get("file") and str(ev["file"]) not in b["file"] and b["file"] not in str(ev["file"]):
                _err(errors, "E_LOCATOR_MISMATCH", f"{where}: evidence[{j}] file {ev['file']!r} != block file {b['file']!r}", where)
            if ev.get("locator"):
                loc = str(ev["locator"])
                if loc != b["locator"] and loc not in b["text"] and b["locator"] not in loc:
                    _err(errors, "E_LOCATOR_MISMATCH", f"{where}: evidence[{j}] locator {loc!r} != block locator {b['locator']!r}", where)
            if ev.get("page") is not None:
                ploc = b["locator"]
                if re.fullmatch(r"p\.\d+", ploc):
                    if str(ev["page"]) != ploc.split(".")[1]:
                        _err(errors, "E_PAGE_MISMATCH", f"{where}: evidence[{j}] page {ev['page']} != block page {ploc}", where)
                else:
                    _err(errors, "E_PAGE_UNVERIFIABLE", f"{where}: block {bid} has locator {ploc!r} (no page); do not claim a page", where)
            quotes_text.append(b["text"] if not quote else quote)
            ev_nums |= numbers_in(quote)

        if status in ("ok", "partial"):
            if not evidence:
                _err(errors, "E_NO_EVIDENCE", f"{where}: status={status} requires >=1 evidence item with block_id+verbatim quote", where)
            if not norm_text(answer_text):
                _err(errors, "E_ANSWER_EMPTY", f"{where}: answer is empty", where)
            if status == "partial" and not (item.get("limits") or item.get("caveats")):
                _err(errors, "E_PARTIAL_LIMITS", f"{where}: status=partial needs limits/caveats saying what is missing", where)
            if status == "ok":
                n_ok += 1
            # numeric grounding
            allowed = set(ev_nums) | numbers_in(plan_q.get("text") or "") | numbers_in(item.get("question") or "")
            deriv = item.get("derivation")
            if deriv:
                allowed |= numbers_in(json.dumps(deriv, ensure_ascii=False))
            for num in numbers_in(answer_text):
                if not grounded(num, allowed):
                    _err(errors, "E_UNGROUNDED_NUMBER",
                         f"{where}: number {num!r} in answer is not in any evidence quote / question / derivation; "
                         "add the verbatim quote or a derivation {formula,inputs,result}", where)
            # derivation structure
            if deriv and isinstance(deriv, dict):
                if not str(deriv.get("formula") or "").strip():
                    _err(errors, "E_DERIVATION", f"{where}: derivation needs formula", where)
                for inp in deriv.get("inputs") or []:
                    n = numbers_in(_text_of(inp))
                    if n and not all(grounded(x, ev_nums | numbers_in(plan_q.get("text") or "")) for x in n):
                        _err(errors, "E_DERIVATION", f"{where}: derivation input {inp!r} not grounded in evidence quotes", where)
            elif deriv:
                warnings.append({"code": "W_DERIVATION", "msg": f"{where}: derivation should be an object {formula,inputs,result}", "where": where})
            # translation checks
            if ttype == "translation":
                src_nums = ev_nums | numbers_in(plan_q.get("text") or "")
                for num in numbers_in(answer_text):
                    if num not in src_nums:
                        _err(errors, "E_TRANSLATION_NUMBER", f"{where}: translation number {num!r} not found verbatim in source quotes/other (do not alter numbers/units)", where)
                src_text = " ".join(quotes_text)
                for g in glossary:
                    st, tt = str(g.get("source_term") or ""), str(g.get("target_term") or "")
                    if st and tt and st.lower() in src_text.lower() and tt.lower() not in answer_text.lower():
                        _err(errors, "E_GLOSSARY_TERM", f"{where}: glossary target term {tt!r} for {st!r} missing from translation", where)
        elif status == "unanswerable":
            ss = item.get("searched_scope")
            if not isinstance(ss, dict) or not ((ss.get("files") or []) or (ss.get("queries") or [])):
                _err(errors, "E_UNANSWERABLE_SCOPE", f"{where}: unanswerable needs searched_scope {{files:[...], queries:[...]}}", where)
            why = str(item.get("why_unanswerable") or item.get("explanation") or answer_text)
            if len(norm_text(why)) < 10:
                _err(errors, "E_UNANSWERABLE_WHY", f"{where}: unanswerable needs why_unanswerable (what was looked for and why the material does not report it)", where)
            if not (item.get("limits") or item.get("caveats")):
                warnings.append({"code": "W_UNANSWERABLE_LIMITS", "msg": f"{where}: add limits/caveats for what remains unchecked", "where": where})
        elif status == "not_attempted":
            if not (item.get("limits") or item.get("caveats") or item.get("why_unanswerable")):
                _err(errors, "E_NOT_ATTEMPTED", f"{where}: not_attempted needs limits/caveats stating why", where)
        # caveats text
        if not isinstance(item.get("caveats", []), list):
            warnings.append({"code": "W_CAVEATS", "msg": f"{where}: caveats should be a list", "where": where})

    # plan coverage
    for qid in plan_by_id:
        if qid not in answered:
            _err(errors, "E_ANSWER_MISSING", f"plan question {qid} has no answer", "answers.json")
    if not n_ok:
        _err(errors, "E_NO_OK", "no answer has status=ok (at least one fully answered question is required)", "answers.json")
    rn = answers_doc.get("run_notes")
    if isinstance(rn, dict) and rn.get("partial"):
        warnings.append({"code": "W_PARTIAL", "msg": f"run_notes.partial=true: {rn.get('reason') or 'state what is unfinished'}", "where": "answers.json"})

    n_unans = sum(1 for x in ans if isinstance(x, dict) and x.get("status") == "unanswerable")
    n_partial = sum(1 for x in ans if isinstance(x, dict) and x.get("status") == "partial")
    result = {"ok": not errors, "errors": errors, "warnings": warnings, "n_questions": len(plan_by_id),
              "n_answers": len([x for x in ans if isinstance(x, dict)]), "n_ok": n_ok, "n_partial": n_partial,
              "n_unanswerable": n_unans, "n_blocks": len(blocks)}
    return result


def _tok_jaccard(a, b):
    sa = set(norm_text(a).lower().split())
    sb = set(norm_text(b).lower().split())
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    work = Path(a.work)
    res = run_validation(work)
    write_json(work / "validation.json", res)
    if res.get("ok"):
        print(f"RESULT: PASS (0 errors, {len(res.get('warnings') or [])} warnings; questions={res.get('n_questions')}; "
              f"ok={res.get('n_ok')} partial={res.get('n_partial')} unanswerable={res.get('n_unanswerable')})")
    else:
        print(f"RESULT: FAIL ({len(res.get('errors') or [])} errors, {len(res.get('warnings') or [])} warnings)")
        for e in res.get("errors") or []:
            print(f"ERROR {e['code']} [{e.get('where')}] {e['msg']}")
    for w in res.get("warnings") or []:
        print(f"WARN {w['code']} [{w.get('where')}] {w['msg']}")
    sys.exit(0 if res.get("ok") else 1)


if __name__ == "__main__":
    main()
