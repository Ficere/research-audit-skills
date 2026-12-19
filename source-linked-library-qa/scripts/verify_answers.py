#!/usr/bin/env python3
"""Hard gate for source-linked answers.

Checks: every case question answered; claims carry verbatim quotes that occur
in the cited indexed chunk; citations resolve to indexed chunks; version rules
(current questions cannot rest on superseded/draft/archived evidence; historical
questions may cite them with historical_context); conflicts registered when
versions are mixed; missing/unreadable/insufficient answers carry looked_for +
missing and correspond to executed searches / inventory issues; every evidence
locator resolves.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from libqa import HISTORY_STRONG, asks_current_question, match_words, norm_ws, read_json, resolve_ref  # noqa: E402

STATUS = {"answered", "partial", "insufficient_evidence", "not_in_library", "unreadable"}
SUPPORT = {"direct", "inferred", "uncertain"}
HISTORY_WORDS = ("previous", "old", "superseded", "earlier", "history", "historically", "former",
                 "what did", "之前", "以前", "旧", "历史", "原", "曾", "上一版")
CURRENT_WORDS = ("current", "latest", "now", "effective", "authoritative", "approved", "现行", "最新", "当前", "现在", "生效")
CURRENT_STATUS = {"current", "current_inferred"}
ISSUE_STATUS = {"superseded", "superseded_inferred", "draft", "archived"}


def asks_current(question: str) -> bool:
    return asks_current_question(question)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    root, work = Path(a.input), Path(a.work)
    ans_doc = read_json(work / "answers.json", {}) or {}
    facts = read_json(work / "facts.json", {}) or {}
    manifest = read_json(work / "input_manifest.json", {}) or {}
    index = read_json(work / "index.json", {}) or {}
    inv = read_json(work / "library_inventory.json", {}) or {}
    search = read_json(work / "search_results.json", {}) or {}
    case = read_json(root / "case.json", {}) or {}
    chunks_by_loc = {c["locator"]: c for c in index.get("chunks", [])}
    questions = manifest.get("questions", [])
    qids = [str(q.get("question_id")) for q in questions]
    search_by_q = {str(q.get("question_id")): q for q in search.get("queries", [])}
    errors, warnings = [], []

    def E(m):
        errors.append(m)

    def W(m):
        warnings.append(m)

    if not ans_doc.get("case_id"):
        E("answers.case_id missing")
    answers = ans_doc.get("answers") or []
    if not answers:
        E("answers empty")
    seen = set()
    current_docs = {}
    for c in index.get("chunks", []):
        if c["version_status"] in CURRENT_STATUS and not c.get("duplicate_of"):
            current_docs.setdefault(c["logical_id"], []).append(c["locator"])
    unreadable = [d for d in inv.get("docs", []) if not d.get("readable")]
    extraction_failed = [s for s in index.get("skipped", [])]
    history_docs = []

    for i, ans in enumerate(answers):
        qid = str(ans.get("question_id"))
        seen.add(qid)
        where = f"answer[{i}]({qid})"
        if qid not in qids:
            E(f"{where}: question_id not in case questions {qids}")
        st = ans.get("status")
        if st not in STATUS:
            E(f"{where}: status must be one of {sorted(STATUS)}")
        if not norm_ws(ans.get("answer")):
            E(f"{where}: answer text empty")
        qtext = ans.get("question") or next((q.get("question", "") for q in questions if str(q.get("question_id")) == qid), "")
        q_current = asks_current(qtext)
        if ans.get("asks_current") is not None:
            q_current = bool(ans["asks_current"])
        sr = search_by_q.get(qid)
        if sr and sr.get("asks_current") and not match_words(qtext.lower(), HISTORY_STRONG):
            q_current = True
        claims = ans.get("claims") or []
        n_direct = 0
        mixed_versions = {}
        if st in ("answered", "partial"):
            if not claims:
                E(f"{where}: status {st} requires claims")
            for j, c in enumerate(claims):
                cw = f"{where}.claims[{j}]"
                if not norm_ws(c.get("text")):
                    E(f"{cw}: text empty")
                if c.get("support") not in SUPPORT:
                    E(f"{cw}: support must be one of {sorted(SUPPORT)}")
                cits = c.get("citations") or []
                if not cits:
                    E(f"{cw}: claim without citation")
                for k, cit in enumerate(cits):
                    w2 = f"{cw}.citations[{k}]"
                    loc = cit.get("locator")
                    if not loc:
                        E(f"{w2}: locator missing")
                        continue
                    ch = chunks_by_loc.get(loc)
                    if ch is None:
                        E(f"{w2}: locator not found in index: {loc}")
                        if any(d["path"] == cit.get("file") for d in unreadable):
                            E(f"{w2}: cites unreadable/restricted document {cit.get('file')}")
                        continue
                    if cit.get("file") and cit["file"] != ch["file"]:
                        E(f"{w2}: file {cit['file']} does not match chunk file {ch['file']}")
                    if cit.get("doc_id") and str(cit["doc_id"]) != str(ch["doc_id"]):
                        E(f"{w2}: doc_id {cit['doc_id']} does not match chunk doc_id {ch['doc_id']}")
                    quote = norm_ws(cit.get("quote"))
                    if len(quote) < 15:
                        E(f"{w2}: quote too short to be verifiable (<15 chars)")
                    elif quote not in norm_ws(ch["text"]):
                        E(f"{w2}: quote is not a verbatim substring of chunk {loc}")
                    if ch.get("duplicate_of"):
                        W(f"{w2}: cites duplicate copy {ch['file']} of {ch['duplicate_of']}")
                    hist_ctx = bool(cit.get("historical_context"))
                    st_chunk = str(ch.get("version_status"))
                    if st_chunk in ISSUE_STATUS and not hist_ctx and not q_current:
                        # historical questions may cite old versions, but the citation should say so
                        W(f"{w2}: cites {st_chunk} version {ch['file']} for a non-current question (mark historical_context)")
                    if q_current and not hist_ctx:
                        if st_chunk in ISSUE_STATUS:
                            E(f"{w2}: current-version question cites {st_chunk} document {ch['file']} as current evidence")
                        elif st_chunk not in CURRENT_STATUS:
                            cur = current_docs.get(ch["logical_id"])
                            if cur:
                                E(f"{w2}: cites {st_chunk} doc {ch['file']} while current version exists ({cur[:2]})")
                    if hist_ctx:
                        history_docs.append((qid, ch["file"]))
                    # track mixed versions per logical group for conflict notes
                    mixed_versions.setdefault(ch["logical_id"], set()).add((ch["version"], st_chunk))
                if c.get("support") == "direct":
                    n_direct += 1
            if n_direct == 0:
                E(f"{where}: answered/partial requires at least one direct claim")
        if st == "partial" and not (ans.get("missing") or []):
            E(f"{where}: partial requires missing[]")
        if st in ("insufficient_evidence", "not_in_library", "unreadable"):
            if not (ans.get("missing") or []):
                E(f"{where}: {st} requires missing[] explaining what is absent")
            lf = ans.get("looked_for") or []
            if not lf:
                E(f"{where}: {st} requires looked_for[] (queries tried)")
            if sr is None:
                E(f"{where}: no executed search in search_results.json for this question; run search_library.py")
            elif sr.get("no_hit") and st == "not_in_library":
                pass
        if st == "unreadable":
            if not unreadable and not extraction_failed:
                E(f"{where}: status unreadable but inventory has no unreadable/extraction-failed files")
            blob = " ".join([str(x) for x in (ans.get("missing") or [])] + [str(ans.get("notes", ""))]).lower()
            names = [d["path"].lower() for d in unreadable] + [s["path"].lower() for s in extraction_failed]
            if names and not any((n in blob) or (n.split("/")[-1] in blob) for n in names):
                E(f"{where}: unreadable answer must name the unreadable/restricted file it relies on")
        # mixed versions -> conflict notes
        for lid, vs in mixed_versions.items():
            if len(vs) > 1 and not norm_ws(ans.get("conflict_notes")):
                E(f"{where}: cites multiple versions of {lid} ({sorted(vs)}) without conflict_notes explaining which governs")
        vb = ans.get("version_basis")
        if isinstance(vb, dict):
            for did in vb.get("used_doc_ids") or []:
                if str(did) not in {str(d.get("doc_id")) for d in inv.get("docs", [])}:
                    E(f"{where}.version_basis: unknown doc_id {did}")
            if vb.get("locator"):
                kind, val = resolve_ref(vb["locator"], [root, work], facts)
                if kind is None or val is None:
                    E(f"{where}.version_basis.locator does not resolve: {vb['locator']}")

    missing_q = [q for q in qids if q not in seen]
    if missing_q:
        E(f"questions without an answer: {missing_q}")

    # conflict registration
    conflict_hint = None
    if isinstance(case, dict):
        for k in ("conflicts", "conflicting", "opposing", "version_conflicts"):
            if case.get(k):
                conflict_hint = k
                break
    conflicts = ans_doc.get("conflicts") or []
    if conflict_hint and not conflicts:
        E(f"case.json declares '{conflict_hint}' but answers.conflicts is empty")
    for ci, cf in enumerate(conflicts):
        if not norm_ws(cf.get("description")):
            E(f"conflicts[{ci}]: description missing")
        if not (cf.get("citations") or cf.get("locators")):
            E(f"conflicts[{ci}]: needs citations/locators")
        if cf.get("resolution") and cf["resolution"] not in ("kept_as_conflict", "source_preferred", "insufficient"):
            E(f"conflicts[{ci}]: resolution must be kept_as_conflict|source_preferred|insufficient")
        for ref in (cf.get("locators") or []):
            if ref not in chunks_by_loc:
                kind, val = resolve_ref(ref, [root, work], facts)
                if kind is None or val is None:
                    E(f"conflicts[{ci}]: locator does not resolve: {ref}")

    if not (ans_doc.get("limitations") or []):
        E("answers.limitations must be non-empty")
    if not (ans_doc.get("uncertainties") or []):
        W("answers.uncertainties empty; state evidence gaps/conflicts")

    result = {"result": "PASS" if not errors else "FAIL", "errors": errors, "warnings": warnings,
              "counts": {"questions": len(qids), "answered": len(seen),
                         "citations": sum(len(c.get("citations") or []) for a_ in answers for c in (a_.get("claims") or [])),
                         "historical_citations": len(history_docs),
                         "indexed_chunks": len(chunks_by_loc),
                         "unreadable": len(unreadable)}}
    print("VERIFY " + json.dumps(result, ensure_ascii=False, indent=1))
    print("RESULT: " + result["result"])
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
