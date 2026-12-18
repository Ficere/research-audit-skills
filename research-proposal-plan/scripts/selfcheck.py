#!/usr/bin/env python3
"""selfcheck.py - end-to-end check on the bundled SYNTHETIC proposal example.

Usage: python3 scripts/selfcheck.py [--work /tmp/proposal_selfcheck] [--export-examples]

Checks: read_case -> extract_proposal -> validate_proposal -> render_proposal
(md + docx + preview PNG + PDF + evidence_map) -> finalize (result-field contract
case_id/deliverable/preserved_facts/evidence_map/change_log), determinism of the
markdown, and 14 negative gates (budget/duration/alignment/risks/evidence).
Exit 0 = PASS.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PKG = HERE.parent
sys.path.insert(0, str(HERE))
import core  # noqa: E402


def run(script, *args):
    cmd = [sys.executable, str(HERE / script)] + [str(a) for a in args]
    r = subprocess.run(cmd, capture_output=True, text=True)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def prepare(name, work, proposal_src="proposal.json"):
    base = Path(work) / name
    inp, wdir, out = base / "input", base / "work", base / "output"
    if base.exists():
        shutil.rmtree(base)
    for d in (inp, wdir, out):
        core.ensure_dir(d)
    synth = PKG / "examples" / "synthetic_case"
    for f in ("guidelines.md", "prelim_data.md", "references.md", "task.md", "case.json"):
        shutil.copyfile(synth / f, inp / f)
    shutil.copyfile(synth / proposal_src, wdir / "proposal.json")
    return base, inp, wdir, out


def check_main(work, checks):
    base, inp, wdir, out = prepare("main", work)
    rc, log = run("read_case.py", "--input", inp, "--work", wdir)
    checks.append(("read_case", rc == 0 and (wdir / "case_digest.json").exists()))
    digest = core.read_json(wdir / "case_digest.json", {}) or {}
    checks.append(("result_fields_parsed", sorted(
        digest.get("output_contract_result_fields") or []) == sorted(
        ["case_id", "change_log", "deliverable", "evidence_map", "preserved_facts"])))
    rc, log = run("extract_proposal.py", "--input", inp, "--work", wdir,
                  "--write-skeleton")
    ext = core.read_json(wdir / "extracted_proposal.json", {}) or {}
    cons = ext.get("constraints") or {}
    cand = ext.get("candidates") or {}
    checks.append(("extract_constraints", rc == 0 and cons.get("duration_months") == 24
                   and float(cons.get("budget_total") or 0) == 600000
                   and cons.get("ethics_required") is True
                   and len(cand.get("citations") or []) >= 2
                   and (wdir / "proposal.draft.json").exists()))
    if rc != 0:
        print("--- extract failed ---")
        print(log[-1200:])
    rc, log = run("validate_proposal.py", "--canonical", wdir / "proposal.json",
                  "--input", inp, "--work", wdir)
    checks.append(("validate_pass", rc == 0))
    if rc != 0:
        print("--- validate failed ---")
        print(log[-2000:])
    rc, log = run("render_proposal.py", "--proposal", wdir / "proposal.json",
                  "--out-dir", out, "--report", wdir / "render_report.json")
    checks.append(("render", rc == 0 and all((out / f).exists() for f in
                                             ("proposal.md", "proposal.docx",
                                              "preview.png", "proposal.pdf",
                                              "evidence_map.json"))))
    if rc != 0:
        print("--- render failed ---")
        print(log[-1500:])
    rc, log = run("finalize.py", "--input", inp, "--work", wdir, "--output", out)
    if rc != 0:
        (base / "finalize.log").write_text(log, encoding="utf-8")
        print("--- finalize failed ---")
        print(log[-2500:])
    checks.append(("finalize_pass", rc == 0))
    res = core.read_json(out / "result.json", {}) or {}
    checks.append(("result_fields", res.get("case_id") == "SYN-PROPOSAL-01"
                   and res.get("status") == "completed"
                   and res.get("deliverable") == "proposal.md"
                   and isinstance(res.get("preserved_facts"), list)
                   and len(res.get("preserved_facts") or []) >= 4
                   and isinstance(res.get("evidence_map"), dict)
                   and len((res.get("evidence_map") or {}).get("claims") or []) == 8
                   and isinstance(res.get("change_log"), list)
                   and len(res.get("change_log") or []) >= 3))
    md = res.get("checks", {}).get("md", {})
    checks.append(("md_sections", md.get("has_title") is True
                   and all((md.get("sections") or {}).values())))
    dx = res.get("checks", {}).get("docx", {})
    checks.append(("docx_valid", dx.get("is_zip") is True
                   and dx.get("has_document_xml") is True
                   and dx.get("paragraphs", 0) > 15 and dx.get("tables", 0) >= 3))
    pv = res.get("checks", {}).get("preview", {})
    checks.append(("preview_ok", pv.get("is_png") is True and pv.get("not_blank") is True))
    pd = res.get("checks", {}).get("pdf", {})
    checks.append(("pdf_ok", pd.get("is_pdf") is True and (pd.get("pages") or 0) >= 1))
    checks.append(("content_checks", res.get("validation_ok") is True
                   and res.get("proposal", {}).get("counts", {}).get("research_questions") == 2
                   and res.get("proposal", {}).get("counts", {}).get("objectives") == 3))
    checks.append(("files", all((out / f).exists() for f in
                                ("proposal.md", "proposal.docx", "preview.png",
                                 "proposal.pdf", "evidence_map.json", "changes.md",
                                 "change_log.json", "result.json"))))

    # determinism of the markdown/evidence map
    tmp = base / "repeat"
    core.ensure_dir(tmp)
    run("render_proposal.py", "--proposal", wdir / "proposal.json",
        "--out-dir", tmp, "--report", tmp / "render_report.json")
    checks.append(("deterministic_md", sha(out / "proposal.md") == sha(tmp / "proposal.md")))
    checks.append(("deterministic_evidence_map",
                   sha(out / "evidence_map.json") == sha(tmp / "evidence_map.json")))
    return base, inp, wdir, out, res


def check_negative(work, mutator, label, checks):
    base, inp, wdir, out = prepare("neg_" + label, work)
    canon = core.read_json(wdir / "proposal.json")
    mutator(canon)
    core.write_json(wdir / "proposal.json", canon)
    rc, log = run("validate_proposal.py", "--canonical", wdir / "proposal.json",
                  "--input", inp, "--work", wdir)
    checks.append(("negative:" + label, rc != 0))
    if rc == 0:
        print("--- negative gate NOT caught:", label, "---")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/tmp/proposal_selfcheck")
    ap.add_argument("--export-examples", action="store_true")
    args = ap.parse_args()
    work = Path(args.work)
    core.ensure_dir(work)
    checks = []
    base, inp, wdir, out, res = check_main(work, checks)

    def budget_over(c):
        c["budget"].append({"item": "额外测序", "category": "检测", "amount": 100000,
                            "basis": "超出预算上限"})

    def milestone_late(c):
        c["milestones"][-1]["month"] = 30

    def rq_unmapped(c):
        c["research_questions"].append({"id": "RQ3", "question": "X 是否可作为治疗靶点？",
                                        "falsifiable": "若抑制 X 无效则否定。"})

    def rq_not_falsifiable(c):
        c["research_questions"][0].pop("falsifiable", None)

    def objective_missing_metric(c):
        c["objectives"][0].pop("metric", None)

    def risk_missing_trigger(c):
        c["risks"][0].pop("trigger", None)

    def risk_missing_ethics(c):
        c["risks"] = [r for r in c["risks"] if r["category"] != "ethics"]

    def outcome_unmapped(c):
        c["expected_outcomes"][-1]["maps_to"] = []

    def citation_unknown(c):
        c["claims"][0]["evidence"][1]["ref"] = "C9"

    def quote_mismatch(c):
        c["claims"][1]["evidence"][0]["quote"] = "3 年生存率 80% vs 90%"

    def missing_element(c):
        c["risks"] = []

    def invalid_evidence_type(c):
        c["claims"][0]["evidence"].append({"type": "hearsay", "ref": "C1"})

    def budget_no_total(c):
        c["constraints"].pop("budget_total", None)

    def no_duration(c):
        c["constraints"].pop("duration_months", None)

    def wp_cycle(c):
        c["technical_route"]["work_packages"][0]["depends_on"] = ["WP3"]

    def objective_timepoint_beyond(c):
        c["objectives"][0]["timepoint_month"] = 36

    for fn, lab in ((budget_over, "budget_over_limit"),
                    (milestone_late, "milestone_beyond_duration"),
                    (rq_unmapped, "research_question_without_objective"),
                    (rq_not_falsifiable, "question_not_falsifiable"),
                    (objective_missing_metric, "objective_missing_metric"),
                    (risk_missing_trigger, "risk_missing_trigger"),
                    (risk_missing_ethics, "risk_missing_ethics_category"),
                    (outcome_unmapped, "outcome_not_mapped"),
                    (citation_unknown, "citation_not_in_list"),
                    (quote_mismatch, "source_quote_mismatch"),
                    (missing_element, "missing_seven_elements"),
                    (invalid_evidence_type, "invalid_evidence_type"),
                    (budget_no_total, "budget_total_missing"),
                    (no_duration, "duration_missing"),
                    (wp_cycle, "work_package_cycle"),
                    (objective_timepoint_beyond, "objective_timepoint_beyond_duration")):
        check_negative(work, fn, lab, checks)

    if args.export_examples:
        exp = PKG / "examples" / "example_output"
        if exp.exists():
            shutil.rmtree(exp)
        core.ensure_dir(exp)
        skip_bin = ("preview.png", "preview_p2.png", "preview_p3.png", "preview_p4.png",
                    "proposal.pdf")
        for f in sorted(out.glob("*")):
            if f.is_file() and f.name not in skip_bin:
                shutil.copyfile(f, exp / f.name)
        shutil.copyfile(wdir / "proposal.json", exp / "proposal.json")
        shutil.copyfile(wdir / "validation_report.json", exp / "validation_report.json")

    failed = [n for n, ok in checks if not ok]
    summary = {
        "markdown_bytes": (res.get("checks", {}).get("md") or {}).get("bytes"),
        "docx_tables": (res.get("checks", {}).get("docx") or {}).get("tables"),
        "docx_paragraphs": (res.get("checks", {}).get("docx") or {}).get("paragraphs"),
        "preview_size": (res.get("checks", {}).get("preview") or {}).get("size"),
        "pdf_pages": (res.get("checks", {}).get("pdf") or {}).get("pages"),
        "md_sha256": sha(out / "proposal.md"),
        "docx_bytes": (res.get("checks", {}).get("docx") or {}).get("bytes"),
        "budget_planned": res.get("proposal", {}).get("budget_total_planned"),
        "risk_categories": res.get("proposal", {}).get("risk_categories"),
    }
    core.write_json(work / "selfcheck_report.json",
                    {"checks": [{"name": n, "ok": bool(ok)} for n, ok in checks],
                     "failed": failed, "summary": summary})
    print("== selfcheck ==")
    for n, ok in checks:
        print("%-42s %s" % (n, "PASS" if ok else "FAIL"))
    print("summary:", json.dumps(summary, ensure_ascii=False))
    print("wrote", work / "selfcheck_report.json")
    if args.export_examples:
        print("exported example outputs to", PKG / "examples" / "example_output")
    print("RESULT:", "PASS" if not failed else "FAIL")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
