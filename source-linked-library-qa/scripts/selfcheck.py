#!/usr/bin/env python3
"""End-to-end self-check on the shipped synthetic library (not an organizer case)."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
sys.path.insert(0, str(HERE))
from libqa import read_json, write_json  # noqa: E402

PY = sys.executable
CHECKS = []


def check(name, cond, extra=""):
    CHECKS.append((name, bool(cond), extra))
    if not cond:
        print(f"FAIL: {name} {extra}")


def run(cmd, cwd, expect=0):
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    p = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, env=env)
    if expect is not None:
        check(f"{Path(cmd[1]).name} rc=={expect}", p.returncode == expect,
              f"rc={p.returncode} out={p.stdout[-400:]} err={p.stderr[-300:]}")
    return p


def find_chunk(chunks, needle, file_hint=None, status_pref=None, use_current=False):
    cands = [c for c in chunks if needle in c["text"] and (file_hint is None or file_hint in c["file"])]
    if use_current:
        cands = [c for c in cands if c["version_status"] in ("current", "current_inferred")]
    if status_pref:
        cands = [c for c in cands if c["version_status"] == status_pref] or cands
    return cands[0] if cands else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="")
    a = ap.parse_args()
    work = Path(a.work).resolve() if a.work else Path("/tmp/libqa-selfcheck")
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    inp = work / "input"
    shutil.copytree(SKILL / "examples" / "synthetic_case", inp)
    out = work / "out"
    W, I = str(work), str(inp)
    S = HERE

    # 0. discover + inventory + recovery + index + search
    run([PY, str(S / "probe_env.py"), "--work", W, "--input", I], work)
    run([PY, str(S / "discover_input.py"), "--work", W, "--input", I], work)
    man = read_json(work / "input_manifest.json", {})
    check("case id", man.get("case_id") == "SYN-LIBQA-01")
    check("5 questions", man.get("questions_count") == 5)
    check("metadata + notes discovered",
          "metadata/library_metadata.json" in man.get("metadata_files", []) and
          "notes/admin_version_notes.md" in man.get("version_note_files", []))
    run([PY, str(S / "inventory_library.py"), "--work", W, "--input", I], work)
    inv = read_json(work / "library_inventory.json", {})
    vg = read_json(work / "version_graph.json", {})
    byp = {d["path"]: d for d in inv["docs"]}
    check("11 files inventoried", len(inv["docs"]) == 11, str(len(inv["docs"])))
    check("7 documents + 1 version notes + 1 metadata + 2 control",
          [inv["summary"]["documents"], inv["summary"]["version_note_docs"], inv["summary"]["metadata_docs"], inv["summary"]["control"]] == [7, 1, 1, 2],
          str(inv["summary"]))
    check("v1 superseded", byp["library/screening_protocol_v1.md"]["version_status"] == "superseded")
    check("v2 current", byp["library/screening_protocol_v2.md"]["version_status"] == "current")
    check("v3 draft", byp["library/screening_protocol_v3_draft.md"]["version_status"] == "draft")
    check("embargo restricted/unreadable", byp["library/embargo_summary.md"]["readable"] is False)
    check("1 duplicate group, canonical v2",
          len(inv["duplicate_groups"]) == 1 and inv["duplicate_groups"][0]["canonical"] == "library/screening_protocol_v2.md" and
          byp["library/old_copy_protocol_v2.md"].get("duplicate_of") == "library/screening_protocol_v2.md",
          json.dumps(inv["duplicate_groups"]))
    sg = next(n for n in vg["nodes"] if n["logical_id"] == "screening_protocol")
    check("current candidate is v2 only", sg["current_candidates"] == ["library/screening_protocol_v2.md"], str(sg["current_candidates"]))
    check("alias SOP-1 -> v2 doc", sg["current_confirmed"] and vg["alias_map"].get("SOP-1", {}).get("doc_ids") == ["D02"], str(vg["alias_map"]))
    check("supersedes edge v2->v1",
          any(e["from"] == "library/screening_protocol_v2.md" and e["to"] == "library/screening_protocol_v1.md" for e in vg["edges"]),
          json.dumps(vg["edges"]))
    run([PY, str(S / "recover_library.py"), "--work", W, "--input", I], work)
    ops = read_json(work / "library_ops.json", {})
    check("recovery ops include classify/dedupe/alias/skip",
          all(ops["summary"]["by_op"].get(k, 0) > 0 for k in ("copy_mirror", "classify", "dedupe", "alias_resolve", "skip_unreadable")),
          json.dumps(ops["summary"]["by_op"]))
    check("recovered current v2 exists", (work / "recovered/current/screening_protocol/screening_protocol_v2.md").exists())
    check("recovered duplicate bucket exists", (work / "recovered/duplicates/screening_protocol/old_copy_protocol_v2.md").exists())
    check("restricted not copied to current", not (work / "recovered/current/embargo_summary").exists())
    run([PY, str(S / "build_index.py"), "--work", W, "--input", I], work)
    idx = read_json(work / "index.json", {})
    chunks = idx["chunks"]
    check("30 chunks indexed", len(chunks) == 30, str(len(chunks)))
    check("7 docs indexed, 1 skipped (embargo)",
          idx["stats"]["docs_indexed"] == 7 and idx["stats"]["docs_skipped"] == 1 and
          idx["skipped"][0]["path"] == "library/embargo_summary.md", str(idx["stats"]))
    check("no embargo chunks indexed", not any(c["file"].endswith("embargo_summary.md") for c in chunks))
    check("v2 chunks tagged current, v1 superseded, v3 draft",
          any(c["file"].endswith("screening_protocol_v2.md") and c["version_status"] == "current" for c in chunks) and
          any(c["file"].endswith("screening_protocol_v1.md") and c["version_status"] == "superseded" for c in chunks) and
          any(c["file"].endswith("screening_protocol_v3_draft.md") and c["version_status"] == "draft" for c in chunks))
    run([PY, str(S / "search_library.py"), "--work", W, "--input", I], work)
    sr = read_json(work / "search_results.json", {})
    qby = {q["question_id"]: q for q in sr["queries"]}
    check("Q1/Q5 current_only=true, Q2 false",
          qby["Q1"]["filters"]["current_only"] and qby["Q5"]["filters"]["current_only"] and not qby["Q2"]["filters"]["current_only"],
          json.dumps({k: v["filters"] for k, v in qby.items()}))
    check("Q1 top hits current versions", all(h["version_status"] in ("current", "current_inferred") for h in qby["Q1"]["hits"][:3]))

    # 1. author answers from the indexed chunks
    c_v2_thr = find_chunk(chunks, "recall@20 >= 0.70", "screening_protocol_v2.md", use_current=True)
    c_v2_appr = find_chunk(chunks, "sign-off from the evidence", "screening_protocol_v2.md", use_current=True)
    c_v2_status = find_chunk(chunks, "current authoritative standard operating procedure", "screening_protocol_v2.md", use_current=True)
    c_v1_thr = find_chunk(chunks, "recall@20 >= 0.60", "screening_protocol_v1.md", status_pref="superseded")
    c_v1_appr = find_chunk(chunks, "sign-off from the literature review", "screening_protocol_v1.md", status_pref="superseded")
    c_notes = find_chunk(chunks, "screening_protocol_v2.md is the current authoritative SOP", "admin_version_notes.md")
    c_notes2 = find_chunk(chunks, "screening_protocol_v3_draft.md is a draft and is not approved", "admin_version_notes.md", use_current=True)
    c_v3 = find_chunk(chunks, "recall@20 >= 0.80", "screening_protocol_v3_draft.md", status_pref="draft")
    c_v3_status = find_chunk(chunks, "Status: draft, not approved for use", "screening_protocol_v3_draft.md", status_pref="draft")
    for nm, c in [("v2 threshold", c_v2_thr), ("v1 threshold", c_v1_thr), ("notes", c_notes)]:
        check(f"chunk found: {nm}", c is not None)

    def cit(c, quote, historical=False):
        return {"doc_id": c["doc_id"], "file": c["file"], "version": c["version"],
                "locator": c["locator"], "quote": quote, "historical_context": historical}

    answers = {
        "case_id": "SYN-LIBQA-01",
        "answers": [
            {"question_id": "Q1",
             "question": "What is the current screening threshold for recall@20, and who approves it?",
             "status": "answered",
             "answer": "The current (v2) screening protocol requires recall@20 >= 0.70 on the held-out calibration set; threshold approval requires sign-off from the evidence synthesis committee.",
             "claims": [
                 {"claim_id": "A1", "text": "The current screening protocol requires recall@20 >= 0.70 on the held-out calibration set.",
                  "support": "direct", "citations": [cit(c_v2_thr, c_v2_thr["text"])]},
                 {"claim_id": "A2", "text": "Threshold approval requires sign-off from the evidence synthesis committee.",
                  "support": "direct", "citations": [cit(c_v2_appr, c_v2_appr["text"])]},
             ],
             "version_basis": {"used_doc_ids": ["D02"],
                               "why_current": "metadata marks v2 status=current; admin version notes call v2 the current authoritative SOP",
                               "locator": c_notes["locator"]},
             "missing": [], "notes": "Alias SOP resolves to v2 (metadata); SOP-1 also maps to v2 in the admin notes."},
            {"question_id": "Q2",
             "question": "What was the screening threshold in version 1 of the screening protocol, and who approved it then?",
             "status": "answered",
             "answer": "Version 1 (superseded) required recall@20 >= 0.60 on the held-out calibration set, with approval by the literature review lead.",
             "claims": [
                 {"claim_id": "A3", "text": "Version 1 required recall@20 >= 0.60 on the held-out calibration set.",
                  "support": "direct", "citations": [cit(c_v1_thr, c_v1_thr["text"], historical=True)]},
                 {"claim_id": "A4", "text": "Version 1 threshold approval required sign-off from the literature review lead.",
                  "support": "direct", "citations": [cit(c_v1_appr, c_v1_appr["text"], historical=True)]},
             ],
             "version_basis": {"used_doc_ids": ["D01"],
                               "why_current": "historical question: v1 is superseded by v2 (metadata superseded_by and admin notes)",
                               "locator": c_notes["locator"]},
             "missing": [], "notes": "Answer is historical; v1 must not be used for current screening."},
            {"question_id": "Q3",
             "question": "Who is the data steward for the label schema, and what is the retention period for raw screening labels?",
             "status": "not_in_library",
             "answer": "The provided library does not state who the data steward for the label schema is, nor a retention period for raw screening labels.",
             "claims": [],
             "missing": ["No document names a data steward for the label schema (label_schema.csv only defines fields: include, exclude, stage).",
                         "No retention period for raw screening labels appears in the provided library."],
             "looked_for": ["data steward label schema", "retention period raw screening labels", "raw label retention"],
             "notes": "The term 'data steward' appears only in the superseded v1 escalation sentence; it is not a label-schema steward or retention rule."},
            {"question_id": "Q4",
             "question": "What does the embargoed summary say about the number of abstracts?",
             "status": "unreadable",
             "answer": "library/embargo_summary.md is declared restricted/embargoed, so its content cannot be read or cited; the number of abstracts cannot be reported from the provided library.",
             "claims": [],
             "missing": ["library/embargo_summary.md is declared restricted (embargoed) in metadata and admin version notes; it was not indexed and its content may not be cited."],
             "looked_for": ["embargoed summary number of abstracts", "embargo abstracts count"],
             "notes": "Access flag recovered in inventory and recorded in library_ops.json as skip_unreadable."},
            {"question_id": "Q5",
             "question": "Which version of the screening protocol is current, and what does the administrative note say about the v3 draft?",
             "status": "answered",
             "answer": "Version 2 is the current authoritative screening SOP; the v3 draft is not approved for use and its numbers are provisional; its 0.80 threshold conflicts with the current 0.70 threshold and is retained only as draft context.",
             "claims": [
                 {"claim_id": "A5", "text": "Version 2 is the current authoritative screening SOP.",
                  "support": "direct", "citations": [cit(c_v2_status, c_v2_status["text"]), cit(c_notes, c_notes["text"])]},
                 {"claim_id": "A6", "text": "The v3 draft is not approved for use and its numbers are provisional.",
                  "support": "direct", "citations": [cit(c_notes2, c_notes2["text"]), cit(c_v3_status, c_v3_status["text"], historical=True)]},
             ],
             "version_basis": {"used_doc_ids": ["D02"], "why_current": "metadata status=current; admin version notes authoritative",
                               "locator": c_notes["locator"]},
             "conflict_notes": "v3 draft (0.80, provisional) is not approved; v2 (0.70) governs current use. v3 is cited only as draft/historical context and kept in the version graph.",
             "missing": []},
        ],
        "conflicts": [
            {"question_id": "Q5",
             "description": "The v3 draft threshold (recall@20 >= 0.80, provisional) conflicts with the current v2 threshold (recall@20 >= 0.70); metadata marks v3 as draft and the admin notes say it is not approved for use.",
             "resolution": "source_preferred",
             "locators": [c_v2_thr["locator"], c_v3["locator"], c_notes2["locator"]]}
        ],
        "uncertainties": [
            "No document states a data steward for the label schema or a retention period for raw screening labels.",
            "library/embargo_summary.md is restricted; its content (including the number of abstracts) was not read.",
            "Version status relies on metadata and admin notes; filenames alone are not treated as authoritative.",
        ],
        "limitations": [
            "Only the provided synthetic library was indexed; restricted content was excluded from the index.",
            "Synthetic self-check case; not an organizer case and not a benchmark answer.",
        ],
    }
    write_json(work / "answers.json", answers)
    p = run([PY, str(S / "verify_answers.py"), "--work", W, "--input", I], work, expect=0)
    check("verify PASS", "RESULT: PASS" in p.stdout, p.stdout[-600:])
    run([PY, str(S / "assemble_outputs.py"), "--work", W, "--input", I, "--output", str(out)], work)
    res = read_json(out / "result.json", {})
    check("status partial (not_in_library + unreadable)", res.get("status") == "partial", str(res.get("status")))
    check("by_status 3 answered / 1 not_in_library / 1 unreadable",
          res["summary"]["by_status"] == {"answered": 3, "not_in_library": 1, "unreadable": 1}, str(res["summary"]["by_status"]))
    check("8 citations with verified locators",
          read_json(out / "citations.json", {}).get("total") == 8 and
          all(x["verified_in_index"] for x in read_json(out / "citations.json", {})["citations"]),
          str(read_json(out / "citations.json", {}).get("total")))
    check("contract fields mapped", all(res.get("contract_fields", {}).get(k) for k in
          ["qa_report", "answers", "citations", "inventory", "version_graph", "search_log", "library_ops", "result"]),
          str(res.get("contract_fields")))
    check("inventory output lists 11 docs + 1 issue",
          len(read_json(out / "inventory.json", {}).get("documents", [])) == 11 and
          any(i["issue"] == "unreadable_or_restricted" for i in read_json(out / "inventory.json", {}).get("issues", [])))
    check("report sections", all(s in (out / "qa_report.md").read_text() for s in
          ["资料库清单与版本关系", "检索记录", "逐题回答", "冲突与不确定性", "恢复与索引操作记录"]))
    check("report does not cite embargo content", "5,000 abstracts" not in (out / "qa_report.md").read_text())

    def neg(tag, mutate, needle):
        nw = work / f"neg_{tag}"
        if nw.exists():
            shutil.rmtree(nw)
        shutil.copytree(work, nw, ignore=shutil.ignore_patterns("neg_*", "out", "input", "recovered"))
        mutate(nw)
        p = run([PY, str(S / "verify_answers.py"), "--work", str(nw), "--input", I], work, expect=1)
        check(f"negative[{tag}] rejected with '{needle}'", needle in p.stdout, p.stdout[-400:])

    def mut_ans(fn):
        def _m(nw):
            d = read_json(nw / "answers.json", {})
            fn(d)
            write_json(nw / "answers.json", d)
        return _m

    neg("missing_answer", mut_ans(lambda d: d["answers"].pop(2)), "questions without an answer")
    neg("fake_quote", mut_ans(lambda d: d["answers"][0]["claims"][0]["citations"][0].update(
        {"quote": "Stage-2 screening must achieve recall@20 >= 0.95 on the held-out calibration set."})),
        "not a verbatim substring")
    neg("superseded_as_current", mut_ans(lambda d: d["answers"][0]["claims"][0]["citations"].__setitem__(
        0, {"doc_id": "D01", "file": "library/screening_protocol_v1.md", "version": "v1",
            "locator": c_v1_thr["locator"], "quote": c_v1_thr["text"]})),
        "current-version question cites superseded")
    neg("no_looked_for", mut_ans(lambda d: d["answers"][2].update({"looked_for": []})),
        "requires looked_for")
    neg("no_missing", mut_ans(lambda d: d["answers"][2].update({"missing": []})),
        "requires missing")
    neg("unreadable_unnamed", mut_ans(lambda d: d["answers"][3].update({"missing": ["The content is unavailable."]})),
        "must name the unreadable")
    neg("mixed_versions_no_note", mut_ans(lambda d: d["answers"][4].pop("conflict_notes", None)),
        "without conflict_notes")
    neg("no_conflicts", mut_ans(lambda d: d.update({"conflicts": []})),
        "conflicts' but answers.conflicts is empty")
    neg("bad_locator", mut_ans(lambda d: d["answers"][0]["claims"][0]["citations"][0].update(
        {"locator": "library/nope.md#b0001"})), "locator not found in index")
    neg("short_quote", mut_ans(lambda d: d["answers"][0]["claims"][1]["citations"][0].update(
        {"quote": "sign-off"})), "quote too short")
    neg("claim_without_citation", mut_ans(lambda d: d["answers"][0]["claims"][0].update({"citations": []})),
        "claim without citation")
    neg("bad_version_basis", mut_ans(lambda d: d["answers"][0]["version_basis"].update(
        {"locator": "library/nope.md#L1"})), "does not resolve")

    n_ok = sum(1 for _, ok, _ in CHECKS if ok)
    for name, ok, extra in CHECKS:
        if ok:
            print(f"ok   {name}")
    print(f"RESULT: {'PASS' if n_ok == len(CHECKS) else 'FAIL'} ({n_ok}/{len(CHECKS)} checks)")
    return 0 if n_ok == len(CHECKS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
