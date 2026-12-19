#!/usr/bin/env python3
"""End-to-end synthetic self-check (standard library only).

Runs the full pipeline on synthetic cases (drafting, revision, structured abstract),
then exercises negative gates (invented number, non-verbatim quote, missing section,
placeholder, unresolved citation, empty change log) and a degraded run with no
deliverable. Prints RESULT: PASS (n/n checks).
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import parse_args, read_json, write_json, write_text  # noqa: E402

CHECKS = []


def check(cond, name, detail=""):
    CHECKS.append((bool(cond), name, detail))
    if not cond:
        print("  FAIL %s %s" % (name, detail))


def run(script, *args, expect_rc=0):
    proc = subprocess.run([sys.executable, str(HERE / script)] + [str(a) for a in args],
                          capture_output=True, text=True)
    if expect_rc is not None and proc.returncode != expect_rc:
        print("  [%s rc=%d] %s" % (script, proc.returncode, proc.stdout[-800:]))
        print("  stderr: " + proc.stderr[-800:])
    return proc


def make_case(root, case, materials, task="Synthetic task"):
    root = Path(root)
    write_json(root / "input" / "case.json", case)
    write_text(root / "input" / "task.md", task)
    for name, content in materials.items():
        write_text(root / "input" / "materials" / name, content)
    return root / "input", root / "work", root / "output"


def stage_agent(work, plan, deliverable, evidence=None, changes=None, uncertainties=None):
    write_json(work / "writing_plan.json", plan)
    write_text(work / "deliverable.md", deliverable)
    if evidence is not None:
        write_json(work / "evidence_map.json", {"items": evidence})
    if changes is not None:
        write_json(work / "change_log.json", {"items": changes})
    if uncertainties is not None:
        write_json(work / "uncertainties.json", {"items": uncertainties})


def block_id_for(work, needle):
    mats = read_json(work / "materials.json", {}) or {}
    for b in mats.get("blocks", []):
        if needle in b["text"]:
            return b["id"], b["file"]
    return None, None


def pipeline(input_dir, work, out):
    run("discover_input.py", "--input", input_dir, "--work", work)
    run("extract_materials.py", "--input", input_dir, "--work", work)
    run("build_ledger.py", "--work", work)
    v = run("verify_writing.py", "--work", work, expect_rc=None)
    a = run("assemble_outputs.py", "--input", input_dir, "--work", work, "--output", out)
    return v, a


DRAFT_DELIVERABLE = """# Background

Sleep extension is a plausible route to improve episodic memory, but the size of the effect under
controlled schedules has been uncertain [1,2]. In a two-arm randomised study, 48 healthy adults
(24 per arm) completed 14 days of either nightly sleep extension to 7.5 h or habitual sleep of
5.2 h. Recall of 60 word pairs was measured at the end of the study. The intervention group
recalled 42.3 word pairs (SD 6.1) versus 31.8 word pairs (SD 5.7) in the control group, a
difference of 10.5 word pairs (95% CI 7.2 to 13.8; p = 0.003). Adherence was high: 91% of
intervention nights reached at least 7 h.

## References

[1] Smith, J., & Lee, W. (2024). Sleep extension and episodic memory: a randomised trial.
Journal of Synthetic Sleep Research, 12, 101-115. https://doi.org/10.5555/selfcheck.2024.001
[2] Chen, M., & Patel, A. (2023). Word-pair recall under controlled sleep schedules.
Synthetic Memory, 8, 44-58. https://doi.org/10.5555/selfcheck.2023.002
"""


def main():
    opts, _ = parse_args()
    base = Path(opts.get("base") or tempfile.mkdtemp(prefix="write-selfcheck-"))
    base.mkdir(parents=True, exist_ok=True)
    example_src = HERE.parent / "examples" / "synthetic_case"
    factsheet = (example_src / "materials" / "factsheet.md").read_text(encoding="utf-8")
    bib = (example_src / "materials" / "references.bib.txt").read_text(encoding="utf-8")
    draft = (example_src / "materials" / "draft.md").read_text(encoding="utf-8")

    # ================= Case A: drafting =================
    case_a = {
        "case_id": "SELF-WRITE-01",
        "task_instruction": "Draft a Background section from the fact sheet with numbered citations.",
        "output_contract": ["case_id", "status", "deliverable", "evidence_map", "change_log",
                            "uncertainties"],
        "source": {"title": "Synthetic example (NOT a real study)"},
    }
    inp, work, out = make_case(base / "caseA", case_a,
                               {"factsheet.md": factsheet, "references.bib": bib})
    run("discover_input.py", "--input", inp, "--work", work)
    man = read_json(work / "input_manifest.json", {})
    check(man.get("case_id") == "SELF-WRITE-01", "A.case_id", str(man.get("case_id")))
    check("evidence_map" in (man.get("output_contract") or []), "A.contract")
    run("extract_materials.py", "--input", inp, "--work", work)
    mats = read_json(work / "materials.json", {})
    check(len(mats.get("blocks", [])) >= 5, "A.blocks", str(len(mats.get("blocks", []))))
    check(any(f["path"].endswith("factsheet.md") for f in mats.get("files", [])), "A.factsheet")

    plan_a = {
        "case_id": "SELF-WRITE-01", "task_type": "draft", "language": "en",
        "genre": "research article Background section", "audience": "memory researchers",
        "deliverable_file": "deliverable.md",
        "constraints": {"min_words": 120, "max_words": 280,
                        "required_sections": ["Background", "References"],
                        "required_format": "markdown", "require_citations": True,
                        "require_change_log": True, "require_uncertainties": False},
        "terminology": [{"preferred": "word pairs", "avoid": ["word-pairs"]}],
    }
    inv_bid, inv_file = block_id_for(work, "Primary outcome: recall of 60 word pairs")
    evidence_a = [{
        "kind": "claim",
        "claim": "Recall of 60 word pairs was measured at the end of the study.",
        "source_file": inv_file, "block_id": inv_bid,
        "quote": "Primary outcome: recall of 60 word pairs after 14 days.",
    }] if inv_bid else []
    changes_a = [
        {"kind": "source_decision",
         "after": "The intervention group recalled 42.3 word pairs (SD 6.1) versus 31.8 word pairs (SD 5.7) in the control group",
         "reason": "Report the primary outcome numbers from the fact sheet without rounding",
         "locator": "materials/factsheet.md#%s" % inv_bid},
        {"kind": "source_decision", "after": "[1] Smith, J., & Lee, W. (2024).",
         "reason": "Formatted reference entry from materials/references.bib", "locator": "materials/references.bib.txt"},
    ]
    uncertainties_a = [{"item": "Synthetic fact sheet is not a real study",
                        "type": "scope_limit",
                        "detail": "All numbers come from the provided synthetic materials; no external verification was performed",
                        "impact": "Use only as an interface example, not as empirical evidence"}]
    stage_agent(work, plan_a, DRAFT_DELIVERABLE, evidence_a, changes_a, uncertainties_a)
    run("build_ledger.py", "--work", work)
    led = read_json(work / "ledger.json", {})
    check(not led.get("untraceable_numbers"), "A.traceable",
          json.dumps(led.get("untraceable_numbers"), ensure_ascii=False)[:300])
    check(len((led.get("deliverable") or {}).get("reference_entries") or []) == 2, "A.reference_entries",
          str((led.get("deliverable") or {}).get("reference_entries"))[:200])
    check(len(led.get("evidence_auto") or []) >= 5, "A.evidence_auto",
          str(len(led.get("evidence_auto") or [])))
    v = run("verify_writing.py", "--work", work, expect_rc=0)
    rep = read_json(work / "verify_report.json", {})
    check(rep.get("result") == "PASS", "A.verify_pass",
          json.dumps(rep.get("errors"), ensure_ascii=False)[:500])
    run("assemble_outputs.py", "--input", inp, "--work", work, "--output", out)
    res = read_json(out / "result.json", {})
    for f in case_a["output_contract"]:
        check(f in res, "A.result_field.%s" % f)
    check(res.get("status") == "ok", "A.status_ok", str(res.get("status")))
    ev = read_json(out / "evidence_map.json", {})
    check(ev.get("count", 0) >= 5, "A.evidence_count", str(ev.get("count")))
    check((out / "deliverable.md").exists() and (out / "uncertainties.json").exists(),
          "A.output_files")
    check(res.get("evidence_map") == "evidence_map.json" and res.get("deliverable") == "deliverable.md",
          "A.field_mapping", json.dumps({k: res.get(k) for k in case_a["output_contract"]})[:250])

    # ---------- negative gates on Case A (each in an isolated copy of the work dir) ----------
    def neg(name, mutate, expect_check):
        nwork = base / ("neg_" + name) / "work"
        nout = base / ("neg_" + name) / "output"
        shutil.copytree(work, nwork)
        mutate(nwork)
        run("build_ledger.py", "--work", nwork, expect_rc=0)
        v2 = run("verify_writing.py", "--work", nwork, expect_rc=1)
        rep2 = read_json(nwork / "verify_report.json", {})
        checks_hit = [e["check"] for e in rep2.get("errors", [])]
        check(rep2.get("result") == "FAIL" and expect_check in checks_hit,
              "A.neg.%s" % name, "errors=%s" % checks_hit[:6])
        check(v2.returncode == 1, "A.neg.%s.rc" % name)

    def mut_number(w):
        p = w / "deliverable.md"
        p.write_text(p.read_text() + "\nA follow-up may reach 73% adherence.\n")

    def mut_quote(w):
        ev_path = w / "evidence_map.json"
        data = read_json(ev_path, {})
        data["items"][0]["quote"] = "This sentence is not in the source block at all."
        write_json(ev_path, data)

    def mut_section(w):
        p = w / "deliverable.md"
        txt = p.read_text().replace("## References", "## Notes")
        p.write_text(txt)

    def mut_placeholder(w):
        p = w / "deliverable.md"
        p.write_text(p.read_text().replace("Adherence was high", "TODO adherence was high"))

    def mut_citation(w):
        p = w / "deliverable.md"
        p.write_text(p.read_text().replace("[1,2]", "[1,9]"))

    def mut_changes(w):
        write_json(w / "change_log.json", {"items": []})

    def mut_term(w):
        p = w / "deliverable.md"
        p.write_text(p.read_text().replace("60 word pairs", "60 word-pairs"))

    neg("invented_number", mut_number, "numbers_traceable")
    neg("nonverbatim_quote", mut_quote, "evidence_items")
    neg("missing_section", mut_section, "required_sections")
    neg("placeholder", mut_placeholder, "no_placeholders")
    neg("unresolved_citation", mut_citation, "numeric_citations_resolve")
    neg("empty_change_log", mut_changes, "change_log")
    neg("terminology", mut_term, "terminology")

    # ================= Case B: revision =================
    draft_b = ("# Background\n\nSleep extension may benefit memory. In our study, 45 healthy adults "
               "completed the protocol, and the intervention group recalled more word pairs than "
               "the control group [Smith et al., 2024]. The effect was large and should be "
               "communicated to clinicians immediately.\n")
    case_b = {"case_id": "SELF-WRITE-02",
              "task_instruction": "Revise the draft against the fact sheet; fix factual errors and overclaiming; keep sources.",
              "output_contract": ["case_id", "status", "deliverable", "evidence_map", "change_log",
                                  "uncertainties"]}
    inp, work_b, out = make_case(base / "caseB", case_b,
                                 {"factsheet.md": factsheet, "references.bib": bib,
                                  "draft.md": draft_b}, task="Revise the draft.")
    run("discover_input.py", "--input", inp, "--work", work_b)
    run("extract_materials.py", "--input", inp, "--work", work_b)
    plan_b = {"case_id": "SELF-WRITE-02", "task_type": "revision", "language": "en",
              "deliverable_file": "deliverable.md",
              "constraints": {"min_words": 30, "max_words": 180,
                              "required_sections": ["Background"], "required_format": "markdown",
                              "require_citations": True, "require_change_log": True}}
    deliv_b = ("# Background\n\nSleep extension may benefit memory. In a two-arm randomised study, "
               "48 healthy adults (24 per arm) completed 14 days of either nightly sleep extension "
               "to 7.5 h or habitual sleep of 5.2 h [Smith et al., 2024]. The intervention group "
               "recalled 42.3 word pairs (SD 6.1) versus 31.8 word pairs (SD 5.7) in the control "
               "group, a difference of 10.5 word pairs (p = 0.003). These findings require "
               "replication before clinical recommendations are made.\n")
    change_b = [
        {"kind": "replace", "before": "45 healthy adults", "after": "48 healthy adults (24 per arm)",
         "reason": "The fact sheet reports 48 participants (24 per arm), not 45",
         "locator": "materials/draft.md"},
        {"kind": "replace",
         "before": "The effect was large and should be communicated to clinicians immediately.",
         "after": "These findings require replication before clinical recommendations are made.",
         "reason": "Remove clinical recommendation not supported by a single short study",
         "locator": "materials/draft.md"},
    ]
    unc_b = [{"item": "Clinical implications", "type": "needs_author_confirmation",
              "detail": "The materials do not support clinical recommendations; authors must decide on framing",
              "impact": "Deliverable limits the conclusion to replication"}]
    stage_agent(work_b, plan_b, deliv_b, [], change_b, unc_b)
    run("build_ledger.py", "--work", work_b)
    v = run("verify_writing.py", "--work", work_b, expect_rc=0)
    rep = read_json(work_b / "verify_report.json", {})
    check(rep.get("result") == "PASS", "B.verify_pass",
          json.dumps(rep.get("errors"), ensure_ascii=False)[:400])
    check(rep.get("summary", {}).get("edit_mode") is True, "B.edit_mode")
    run("assemble_outputs.py", "--input", inp, "--work", work_b, "--output", out)
    res = read_json(out / "result.json", {})
    check(res.get("status") == "ok" and res.get("change_log") == "change_log.json", "B.status")

    # negative: replace before-text not in source
    write_json(work_b / "change_log.json", {"items": [{
        "kind": "replace", "before": "This text is not in the draft", "after": "48 healthy adults",
        "reason": "x", "locator": "materials/draft.md"}]})
    run("verify_writing.py", "--work", work_b, expect_rc=1)
    rep2 = read_json(work_b / "verify_report.json", {})
    check("change_log" in [e["check"] for e in rep2.get("errors", [])], "B.neg.before_not_in_source")

    # ================= Case C: structured abstract =================
    case_c = {"case_id": "SELF-WRITE-03",
              "task_instruction": "Write a structured abstract (Background/Methods/Results/Conclusions) from the fact sheet.",
              "output_contract": ["case_id", "status", "deliverable", "evidence_map", "change_log",
                                  "uncertainties"]}
    inp, work_c, out = make_case(base / "caseC", case_c, {"factsheet.md": factsheet},
                                 task="Structured abstract.")
    run("discover_input.py", "--input", inp, "--work", work_c)
    run("extract_materials.py", "--input", inp, "--work", work_c)
    plan_c = {"case_id": "SELF-WRITE-03", "task_type": "structured", "language": "en",
              "deliverable_file": "deliverable.md",
              "constraints": {"min_words": 25, "max_words": 200,
                              "required_sections": ["Background", "Methods", "Results", "Conclusions"],
                              "required_format": "markdown", "require_citations": False,
                              "require_change_log": True}}
    deliv_c = ("## Background\nSleep extension may benefit memory.\n"
               "## Methods\nIn a two-arm randomised study, 48 healthy adults (24 per arm) completed 14 days.\n"
               "## Results\nIntervention recall was 42.3 word pairs (SD 6.1) versus 31.8 word pairs (SD 5.7); "
               "the difference was 10.5 word pairs (p = 0.003).\n"
               "## Conclusions\nReplication is needed before clinical use.\n")
    changes_c = [{"kind": "source_decision", "after": "48 healthy adults (24 per arm)",
                  "reason": "Design reported from the fact sheet", "locator": "materials/factsheet.md"}]
    stage_agent(work_c, plan_c, deliv_c, [], changes_c, [])
    run("build_ledger.py", "--work", work_c)
    v = run("verify_writing.py", "--work", work_c, expect_rc=0)
    rep = read_json(work_c / "verify_report.json", {})
    check(rep.get("result") == "PASS", "C.verify_pass",
          json.dumps(rep.get("errors"), ensure_ascii=False)[:400])
    run("assemble_outputs.py", "--input", inp, "--work", work_c, "--output", out)
    res = read_json(out / "result.json", {})
    check(res.get("status") == "ok", "C.status")

    # ================= Degraded: no deliverable =================
    case_d = {"case_id": "SELF-WRITE-04", "output_contract": ["case_id", "status", "deliverable",
                                                              "evidence_map", "change_log",
                                                              "uncertainties", "custom_field"]}
    inp, work_d, out = make_case(base / "caseD", case_d, {"factsheet.md": factsheet})
    run("discover_input.py", "--input", inp, "--work", work_d)
    run("extract_materials.py", "--input", inp, "--work", work_d)
    run("build_ledger.py", "--work", work_d)
    run("assemble_outputs.py", "--input", inp, "--work", work_d, "--output", out)
    res = read_json(out / "result.json", {})
    check(res.get("status") == "failed", "D.status_failed", str(res.get("status")))
    check(all(f in res for f in case_d["output_contract"]), "D.all_contract_fields")
    check(res.get("custom_field", "").endswith(".json") and (out / res["custom_field"]).exists(),
          "D.stub_written")
    check(any("deliverable missing" in x for x in res.get("limitations", [])), "D.limitation")

    # ================= robustness: malformed/odd inputs =================
    e_inp = base / "caseE" / "input"
    write_text(e_inp / "task.md", "Only a task file, no case.json and no materials.")
    e_work = base / "caseE" / "work"
    e_out = base / "caseE" / "output"
    run("discover_input.py", "--input", e_inp, "--work", e_work)
    man = read_json(e_work / "input_manifest.json", {})
    check(man.get("case_id") == "UNKNOWN" and man.get("output_contract"), "E.defaults")
    run("extract_materials.py", "--input", e_inp, "--work", e_work)
    run("build_ledger.py", "--work", e_work)
    run("assemble_outputs.py", "--input", e_inp, "--work", e_work, "--output", e_out)
    res = read_json(e_out / "result.json", {})
    check(res.get("status") == "failed" and res.get("case_id") == "UNKNOWN", "E.graceful")
    check(all(f in res for f in ["case_id", "status", "deliverable", "evidence_map",
                                 "change_log", "uncertainties"]), "E.result_fields")

    passed = sum(1 for c in CHECKS if c[0])
    total = len(CHECKS)
    print("RESULT: %s (%d/%d checks)" % ("PASS" if passed == total else "FAIL", passed, total))
    if opts.get("keep"):
        print("BASE=" + str(base))
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
