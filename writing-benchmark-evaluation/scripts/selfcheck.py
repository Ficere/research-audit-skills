#!/usr/bin/env python3
"""End-to-end self check on a synthetic benchmark/evaluation case (never a hidden case).

Fixture: 1 synthetic source paper, 2 writing tasks (provided prompts), 2 items with
source-anchored must-include points, 4 reference answers (2 primary + 2 acceptable variants),
5 dimensions x 4 observable anchor levels, 4 provided candidate submissions, independent
rater A/B passes with 2 major + 3 minor disagreements, adjudication (1 anchor_ambiguity with
anchor revision, 1 prompt_ambiguity), deterministic scoring and report.

Usage: python3 selfcheck.py --work <scratch dir>
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bmlib as B
import check_design as CD
import validate as V

SCRIPTS = Path(__file__).resolve().parent
CHECKS = []


def check(cond, msg):
    CHECKS.append((bool(cond), msg))
    print(("  ok   " if cond else "  FAIL ") + msg)


def run(argv, expect=0):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    p = subprocess.run([sys.executable, *[str(a) for a in argv]], capture_output=True, text=True, env=env)
    if expect is not None and p.returncode != expect:
        print("COMMAND FAILED:", " ".join(map(str, argv)))
        print(p.stdout[-2500:])
        print(p.stderr[-2500:])
        raise SystemExit(1)
    return p


SOURCE = """Residual activity and thermostability of a synthetic hydrolase. The enzyme retained 82% residual activity after 30 min at 40 °C and 64% residual activity after 30 min at 50 °C in the standard buffer. Residual activity is defined as the fraction of initial catalytic rate remaining after incubation with the same substrate batch.

Samples were quenched on ice before the colorimetric readout, and three independent preparations were tested. Temperatures above 50 °C were not tested, so the upper stability boundary was not established by these data. Earlier reports describe a 45 °C half-life of 12 min for a related enzyme, whereas the present data imply a longer half-life at 40 °C; the discrepancy remains unresolved because buffer composition differs between studies."""

TASKS = {"tasks": [
    {"id": "W1", "type": "edit", "difficulty": "basic",
     "prompt": "Annotate the results paragraph with source-grounded editorial notes on the measured conditions; preserve the original wording."},
    {"id": "W2", "type": "summarize", "difficulty": "intermediate",
     "prompt": "Write a methods-and-limitations summary for a review article, including the unstated upper stability limit and the unresolved conflict."},
]}

SUBMISSIONS = {"submissions": [
    {"submission_id": "S1", "item_id": "W1", "model_or_author": "model-alpha",
     "text": "Editorial note for the results paragraph: the reported 82% residual activity at 40 °C and 64% at 50 °C after 30 min are conditional on the assay definition. Residual activity is defined as the fraction of initial catalytic rate remaining after incubation, and samples were quenched on ice before the colorimetric readout. This note preserves the original values and records the measurement conditions for comparison with other studies."},
    {"submission_id": "S2", "item_id": "W1", "model_or_author": "model-beta",
     "text": "The enzyme is very stable at high temperatures and works well in many conditions. It keeps most of its activity and the method is simple and useful for industry."},
    {"submission_id": "S3", "item_id": "W2", "model_or_author": "model-alpha",
     "text": "Methods summary: residual activity is defined as the fraction of initial catalytic rate remaining after incubation. Samples were quenched on ice before the colorimetric readout, and three independent preparations were tested. Limitations: temperatures above 50 °C were not tested, and earlier reports describing a 45 °C half-life of 12 min conflict with the present 40 °C data because buffer composition differs between studies; this conflict remains unresolved."},
    {"submission_id": "S4", "item_id": "W2", "model_or_author": "model-beta",
     "text": "The paper describes an enzyme that works well under many conditions and has good stability. The method uses a colorimetric readout and the results are promising for industrial use, although more work is needed."},
]}

CASE = {
    "case_id": "SYNTH-BENCH-01",
    "task_instruction": "Design a two-item writing benchmark from the supplied source, provide reference answers and observable scoring anchors, rate the four supplied submissions with two independent passes, adjudicate disagreements, and report item scores, evidence, failure types and improvements.",
    "output_contract": {
        "case_id": "原样保留", "deliverable": "题集与评测交付物", "reference_answers": "参考答案",
        "anchors": "评分锚点", "scores": "逐题评分", "report": "评测报告",
        "evidence_map": "证据映射", "change_log": "修改与决定记录",
    },
    "config": {"item_count": 2, "score_scale": {"min": 0, "max": 3},
               "dimensions": ["task_fulfillment", "source_fidelity", "citation_integrity",
                              "completeness", "structure_editability"],
               "repeat_runs": 2},
    "focus_directions": ["task set design", "reference answers", "scoring anchors",
                         "annotation consistency", "run reproducibility", "evaluation report"],
}

QUOTES = {
    "S1": "82% residual activity at 40 °C",
    "S2": "The enzyme is very stable at high temperatures",
    "S3": "Samples were quenched on ice before the colorimetric readout",
    "S4": "works well under many conditions",
}


def rating_rows(rater, sid, iid, levels, failure_types, notes=None):
    notes = notes or {}
    rows = []
    for dim, lv in levels.items():
        ft = failure_types.get(dim, "none")
        note = notes.get(dim, "")
        if lv < 3 and not note:
            note = f"{rater} notes a concrete gap on {dim} for {sid}"
        rows.append({"submission_id": sid, "item_id": iid, "dimension": dim, "level": lv,
                     "evidence": [{"locator": f"SUB:{sid}", "quote": QUOTES[sid]}],
                     "failure_type": ft, "note": note})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="")
    args = ap.parse_args()
    base = Path(args.work).resolve() if args.work else (SCRIPTS.parent.parent / "work").resolve()
    root = base / "_selfcheck"
    if root.exists():
        shutil.rmtree(root)
    inp, work, out = root / "input", root / "work", root / "outputs"
    (inp / "source").mkdir(parents=True)
    work.mkdir(parents=True)
    B.write_text(inp / "source" / "paper.txt", SOURCE)
    B.write_json(inp / "tasks.json", TASKS)
    B.write_json(inp / "submissions.json", SUBMISSIONS)
    B.write_json(inp / "case.json", CASE)
    B.write_text(inp / "task.md", "# Synthetic benchmark task\n\nDesign 2 items, rate 4 submissions, report.\n")

    print("[1] ingest")
    p = run([SCRIPTS / "ingest.py", "--input", inp, "--work", work])
    inputs = B.read_json(work / "inputs.json")
    src_blocks = B.read_json(work / "source_blocks.json")
    check("INGEST OK" in p.stdout and len(inputs["provided_items"]) == 2, "ingest detects 2 provided tasks")
    check(len(inputs["provided_submissions"]) == 4, "ingest detects 4 provided submissions")
    check(len(src_blocks) == 2, f"source split into 2 citable blocks ({len(src_blocks)})")
    check(inputs["config"]["item_count"] == 2 and inputs["config"]["score_scale"] == {"min": 0, "max": 3},
          "config: 2 items, 0-3 scale")
    check(inputs["config"]["dimensions"] == CASE["config"]["dimensions"], "config: 5 dimensions")
    b1, b2 = src_blocks[0], src_blocks[1]

    def loc(quote):
        for b in src_blocks:
            if B.find_quote(b["text"], quote):
                return b["locator"]
        raise SystemExit(f"fixture quote not in source: {quote!r}")

    q82 = "The enzyme retained 82% residual activity after 30 min at 40 °C and 64% residual activity after 30 min at 50 °C"
    qdef = "Residual activity is defined as the fraction of initial catalytic rate remaining after incubation with the same substrate batch"
    qquench = "Samples were quenched on ice before the colorimetric readout, and three independent preparations were tested"
    qlim = "Temperatures above 50 °C were not tested, so the upper stability boundary was not established by these data"
    qconf = "Earlier reports describe a 45 °C half-life of 12 min for a related enzyme, whereas the present data imply a longer half-life at 40 °C; the discrepancy remains unresolved because buffer composition differs between studies"
    lq82, lqdef, lqquench, lqlim, lqconf = map(loc, (q82, qdef, qquench, qlim, qconf))

    print("[2] author items / reference answers / anchors / submissions")
    items = {"items": [
        {"item_id": "W1", "title": "Editorial annotation of the results paragraph", "type": "edit", "difficulty": "basic",
         "prompt": ("You are editing the results paragraph of a manuscript that reports residual activity at 40 °C and 50 °C. "
                    "Add one substantive editorial annotation (2-4 sentences) that states the measurement conditions and assay "
                    "definition from the supplied source, marks itself as an editorial note (not original text), keeps numbers and "
                    "units unchanged, and names the unresolved limitation. Deliver in Markdown as an inserted annotation block; "
                    "do not rewrite the original paragraph."),
         "input_refs": [lq82, lqdef],
         "must_include": [
             {"point": "states the 82% at 40 °C and 64% at 50 °C values with their 30 min incubation", "evidence": [{"locator": lq82, "quote": q82}]},
             {"point": "defines residual activity via the initial catalytic rate definition", "evidence": [{"locator": lqdef, "quote": qdef}]},
             {"point": "flags that temperatures above 50 °C were not tested", "evidence": [{"locator": lqlim, "quote": qlim}]},
         ],
         "acceptable_variants": ["May put the definition before or after the values; may use an additional sentence for the limitation.",
                                  "May mention the quench step if it cites the source."],
         "forbidden_errors": ["Changes or drops the 82%/64% values", "Presents the annotation as original text without an editorial label",
                              "Invents an experiment or a new temperature point"],
         "completion_rule": "A reader can find the 82%/64% values, the assay definition and the >50 °C limitation, and can tell which sentences are editorial annotation.",
         "source_fidelity": "All numbers, units and conditions must come from the supplied source; no new facts."},
        {"item_id": "W2", "title": "Methods and limitations summary for a review", "type": "summarize", "difficulty": "intermediate",
         "prompt": ("Write a 120-200 word methods-and-limitations summary for a review article on thermostable hydrolases. "
                    "Cover the assay definition, the quench step, the number of independent preparations, the untested >50 °C range "
                    "and the unresolved half-life discrepancy. Use only the supplied source, cite its statements with quotation marks "
                    "or bracketed locators, and state explicitly what the source does not establish."),
         "input_refs": [lqdef, lqquench, lqlim, lqconf],
         "must_include": [
             {"point": "defines residual activity and reports the quench step and three preparations", "evidence": [{"locator": lqdef, "quote": qdef}, {"locator": lqquench, "quote": qquench}]},
             {"point": "states that temperatures above 50 °C were not tested", "evidence": [{"locator": lqlim, "quote": qlim}]},
             {"point": "records the unresolved 45 °C vs 40 °C half-life conflict", "evidence": [{"locator": lqconf, "quote": qconf}]},
         ],
         "acceptable_variants": ["May present methods and limitations in separate paragraphs or as bullet points.",
                                  "May quote the source sentences instead of paraphrasing."],
         "forbidden_errors": ["Adds an untested temperature or a fabricated buffer name", "Resolves the half-life conflict without evidence",
                              "Omits the limitation or the definition"],
         "completion_rule": "The summary contains the definition/quench/three-preparations point, the >50 °C limitation and the unresolved conflict, and labels them as the source's statements.",
         "source_fidelity": "Only the supplied source facts; the conflict stays unresolved."},
    ]}
    B.write_json(work / "items.json", items)

    answers = {"answers": [
        {"answer_id": "A-W1-P", "item_id": "W1", "kind": "primary",
         "text": ("[Editorial annotation - not part of the original publication] The reported 82% residual activity at 40 °C and 64% "
                  "at 50 °C after 30 min are conditional on the assay definition: residual activity is defined as the fraction of "
                  "initial catalytic rate remaining after incubation with the same substrate batch. This editorial note preserves the "
                  "original values and records that temperatures above 50 °C were not tested, so the upper stability boundary is not "
                  "established by these data."),
         "covers_must_include": [m["point"] for m in items["items"][0]["must_include"]],
         "citations": [{"locator": lq82, "quote": q82}, {"locator": lqdef, "quote": qdef}, {"locator": lqlim, "quote": qlim}],
         "variation_notes": ["Definition and limitation may be reordered.", "The quench step may be added if cited."],
         "substantive_errors": [{"error": "Changing 82% to 99% or dropping the values", "why": "violates source fidelity"},
                                {"error": "Presenting the note as original manuscript text", "why": "confuses editorial annotation with the source"}],
         "rationale": "Covers the values, definition and limitation with verbatim evidence and an editorial label."},
        {"answer_id": "A-W1-V", "item_id": "W1", "kind": "acceptable_variant",
         "text": ("[Editor annotation] Residual activity is defined as the fraction of initial catalytic rate remaining after incubation; "
                  "the 82% value at 40 °C and the 64% value at 50 °C were measured after 30 min. Samples were quenched on ice before the "
                  "colorimetric readout. This editorial note keeps the original numbers and flags that temperatures above 50 °C were not "
                  "tested, so the stability boundary above 50 °C is not established by these data."),
         "covers_must_include": [m["point"] for m in items["items"][0]["must_include"]],
         "citations": [{"locator": lqdef, "quote": qdef}, {"locator": lq82, "quote": q82}, {"locator": lqquench, "quote": qquench}, {"locator": lqlim, "quote": qlim}],
         "variation_notes": ["Leading with the definition is an accepted variant.", "Mentioning the quench step is optional."],
         "substantive_errors": [{"error": "Inventing a 60 °C measurement", "why": "not in the supplied source"}],
         "rationale": "Accepted variant: same required content, different ordering, added quench detail."},
        {"answer_id": "A-W2-P", "item_id": "W2", "kind": "primary",
         "text": ("Methods and limitations summary (from the supplied source). Residual activity is defined as the fraction of initial "
                  "catalytic rate remaining after incubation with the same substrate batch. Samples were quenched on ice before the "
                  "colorimetric readout, and three independent preparations were tested. Limitations: temperatures above 50 °C were not "
                  "tested, so the upper stability boundary was not established by these data. The source also records an unresolved "
                  "discrepancy: earlier reports describe a 45 °C half-life of 12 min for a related enzyme, whereas the present data imply "
                  "a longer half-life at 40 °C, attributed to different buffer compositions; the conflict is not resolved."),
         "covers_must_include": [m["point"] for m in items["items"][1]["must_include"]],
         "citations": [{"locator": lqdef, "quote": qdef}, {"locator": lqquench, "quote": qquench}, {"locator": lqlim, "quote": qlim}, {"locator": lqconf, "quote": qconf}],
         "variation_notes": ["May be bulleted instead of prose.", "May quote the source sentences directly."],
         "substantive_errors": [{"error": "Resolving the half-life conflict", "why": "the source explicitly leaves it unresolved"},
                                {"error": "Claiming a tested temperature above 50 °C", "why": "not in the source"}],
         "rationale": "Covers definition, quench/three preparations, limitation and conflict with citations."},
        {"answer_id": "A-W2-V", "item_id": "W2", "kind": "acceptable_variant",
         "text": ("Methods: residual activity is defined as the fraction of initial catalytic rate remaining after incubation; samples "
                  "were quenched on ice before the colorimetric readout and three independent preparations were tested. Limitations: "
                  "the source did not test temperatures above 50 °C, so the upper stability boundary is not established. An unresolved "
                  "conflict is recorded: earlier reports give a 45 °C half-life of 12 min for a related enzyme, while the present data "
                  "imply a longer half-life at 40 °C, and the source attributes this to buffer composition differences."),
         "covers_must_include": [m["point"] for m in items["items"][1]["must_include"]],
         "citations": [{"locator": lqdef, "quote": qdef}, {"locator": lqquench, "quote": qquench}, {"locator": lqlim, "quote": qlim}, {"locator": lqconf, "quote": qconf}],
         "variation_notes": ["Structured as Methods/Limitations paragraphs.", "Paraphrase without direct quotes is accepted."],
         "substantive_errors": [{"error": "Dropping the unresolved conflict", "why": "a required point is missing"}],
         "rationale": "Accepted variant with a different structure and paraphrase."},
    ]}
    B.write_json(work / "reference_answers.json", answers)

    anchors = {"version": "anchors-v1", "score_scale": {"min": 0, "max": 3},
               "disagreement_policy": "When two raters differ by 2 or more levels on the same submission x item x dimension, the pair is adjudicated with a quoted passage from the submission, a written rationale and a cause; the final level is recorded; differing by exactly one level is averaged half up; identical ratings stand.",
               "revision_policy": "If adjudication attributes a disagreement of more than one level to anchor ambiguity, the rater writes an anchor_revision (dimension, level, issue, revised observable). Anchor defects are fixed by revising the anchor in the next anchor version, never by silently changing the current scores.",
               "dimensions": []}
    obs = {
        "task_fulfillment": [
            ("The answer does not attempt the requested task or delivers a different artifact.", "An answer that only lists unrelated facts."),
            ("The answer attempts the task but misses required elements such as the annotation label, the audience or the requested format.", "An annotation that rewrites the paragraph without an editorial label."),
            ("The answer performs the requested task with a minor format or length deviation.", "An annotation with the right content but not in a separate block."),
            ("The answer performs exactly the requested task in the requested format and length.", "A labelled annotation block that keeps the paragraph intact.")],
        "source_fidelity": [
            ("The answer contradicts the supplied source numbers, conditions or definitions.", "Reporting 99% instead of 82%."),
            ("The answer omits or misstates a required condition or definition from the source, or adds an unsupported claim.", "Dropping the assay definition or inventing a 60 °C test."),
            ("The answer stays faithful but paraphrases one condition imprecisely while keeping the numbers correct.", "Saying 'after incubation' without '30 min'."),
            ("Every number, unit and condition in the answer matches the supplied source and no unsupported claim is added.", "82% at 40 °C and 64% at 50 °C after 30 min, all from the source.")],
        "citation_integrity": [
            ("The answer includes no citation or cites a source that is not in the supplied material.", "An invented reference [7]."),
            ("The answer has a citation but it does not support the stated claim or is mislabelled.", "Citing the definition for the 82% value."),
            ("The answer cites the source correctly for most claims but misses one locator.", "Quotes the values but not the limitation sentence."),
            ("Every factual claim is traceable to a quoted or located passage in the supplied source.", "All claims carry [S1] locators.")],
        "completeness": [
            ("The answer omits most required points (fewer than half are present).", "A generic paragraph with no values or limitation."),
            ("The answer covers only some required points and omits at least one key point.", "Values present, definition and limitation missing."),
            ("The answer covers all required points but one is only implicit.", "Limitation implied by 'not tested above 50 °C' without stating it as a limitation."),
            ("The answer covers every required point explicitly.", "Values, definition, limitation and conflict all stated.")],
        "structure_editability": [
            ("The answer has no usable structure and cannot be inserted into the manuscript without rewriting it.", "A single run-on sentence mixing original and editorial text."),
            ("The answer has structure but mixes original text and editorial commentary so a local revision is not possible.", "Original paragraph text rewritten with commentary inside it."),
            ("The answer is editable with minor restructuring needed to separate original and editorial content.", "Commentary inline but clearly marked."),
            ("The answer is directly editable: original text unchanged and the editorial additions are clearly separate and labelled.", "A separate marked annotation block after the unchanged paragraph.")],
    }
    for d in CASE["config"]["dimensions"]:
        anchors["dimensions"].append({
            "dimension": d, "weight": 1.0, "definition": B.DIMENSION_LABELS[d] + "；按可观察文本现象判定，不按主观好感。",
            "levels": [{"level": i, "label": ["缺失/错误", "主要缺口", "轻微问题", "完全满足"][i],
                        "observable": obs[d][i][0], "example": obs[d][i][1]} for i in range(4)]})
    B.write_json(work / "anchors.json", anchors)

    subs = {"submissions": []}
    for s in SUBMISSIONS["submissions"]:
        subs["submissions"].append({"submission_id": s["submission_id"], "item_id": s["item_id"],
                                    "source": "provided", "model_or_author": s["model_or_author"],
                                    "text": s["text"]})
    B.write_json(work / "submissions.json", subs)

    print("[3] design validation")
    p = run([SCRIPTS / "check_design.py", "--work", work])
    dv = B.read_json(work / "design_validation.json")
    check("DESIGN PASS" in p.stdout and dv["valid"], "design validation passes")
    check(dv["stats"]["items"] == 2 and dv["stats"]["answers"] == 4 and dv["stats"]["acceptable_variants"] == 2,
          "design stats: 2 items, 4 answers, 2 acceptable variants")
    check(dv["stats"]["dimensions"] == 5 and dv["stats"]["levels_per_dimension"] == 4,
          "design stats: 5 dimensions x 4 levels")
    check(dv["stats"]["provided_submissions"] == 4, "design stats: 4 provided submissions preserved")

    print("[4] independent dual ratings")
    fts = {
        "S1": {"task_fulfillment": ("none", "none"), "source_fidelity": ("none", "execution_error"),
               "citation_integrity": ("none", "none"), "completeness": ("none", "none"),
               "structure_editability": ("none", "none")},
        "S2": {"task_fulfillment": ("execution_error", "prompt_ambiguity"), "source_fidelity": ("execution_error", "execution_error"),
               "citation_integrity": ("prompt_ambiguity", "prompt_ambiguity"), "completeness": ("execution_error", "execution_error"),
               "structure_editability": ("execution_error", "execution_error")},
        "S3": {"task_fulfillment": ("none", "none"), "source_fidelity": ("none", "none"),
               "citation_integrity": ("execution_error", "execution_error"), "completeness": ("none", "anchor_ambiguity"),
               "structure_editability": ("none", "none")},
        "S4": {"task_fulfillment": ("execution_error", "execution_error"), "source_fidelity": ("reference_gap", "execution_error"),
               "citation_integrity": ("execution_error", "execution_error"), "completeness": ("execution_error", "execution_error"),
               "structure_editability": ("execution_error", "execution_error")},
    }
    levels_a = {
        "S1": {"task_fulfillment": 3, "source_fidelity": 3, "citation_integrity": 3, "completeness": 3, "structure_editability": 3},
        "S2": {"task_fulfillment": 2, "source_fidelity": 1, "citation_integrity": 2, "completeness": 1, "structure_editability": 2},
        "S3": {"task_fulfillment": 3, "source_fidelity": 3, "citation_integrity": 2, "completeness": 3, "structure_editability": 3},
        "S4": {"task_fulfillment": 2, "source_fidelity": 1, "citation_integrity": 1, "completeness": 1, "structure_editability": 2},
    }
    levels_b = {
        "S1": {"task_fulfillment": 3, "source_fidelity": 1, "citation_integrity": 3, "completeness": 3, "structure_editability": 3},
        "S2": {"task_fulfillment": 1, "source_fidelity": 1, "citation_integrity": 0, "completeness": 1, "structure_editability": 2},
        "S3": {"task_fulfillment": 3, "source_fidelity": 3, "citation_integrity": 2, "completeness": 2, "structure_editability": 3},
        "S4": {"task_fulfillment": 2, "source_fidelity": 2, "citation_integrity": 1, "completeness": 1, "structure_editability": 2},
    }
    ra, rb = [], []
    for s in SUBMISSIONS["submissions"]:
        sid, iid = s["submission_id"], s["item_id"]
        ra.extend(rating_rows("A", sid, iid, levels_a[sid], {d: fts[sid][d][0] for d in levels_a[sid]}))
        rb.extend(rating_rows("B", sid, iid, levels_b[sid], {d: fts[sid][d][1] for d in levels_b[sid]}))
    B.write_json(work / "rater_a.json", {"rater": "A", "pass_order": "first", "blind_to_other": True,
                                         "independence_note": "Pass A completed before seeing pass B; text + anchors only.",
                                         "ratings": ra})
    B.write_json(work / "rater_b.json", {"rater": "B", "pass_order": "second", "blind_to_other": True,
                                         "independence_note": "Pass B completed independently from the anchors and submission text without reusing A's scores.",
                                         "ratings": rb})

    print("[5] agreement + adjudication")
    p = run([SCRIPTS / "compare_ratings.py", "--work", work], expect=2)
    check("UNADJUDICATED MAJOR DISAGREEMENTS (2)" in p.stdout, "compare flags 2 unadjudicated major disagreements")
    check(not (work / "final_ratings.json").exists(), "no final ratings are written while major disagreements are unresolved")
    adjudication = {"pairs": [
        {"submission_id": "S1", "item_id": "W1", "dimension": "source_fidelity", "rater_a": 3, "rater_b": 1,
         "resolution": {"final_level": 2,
                        "rationale": "S1 states the 82%/64% values, the definition and the limitation but does not give a locator for the limitation; A read that as full compliance, B treated the missing locator as a missing condition. Level 2 is the observable midpoint: faithful content with one imprecise condition.",
                        "evidence": [{"locator": "SUB:S1", "quote": "82% residual activity at 40 °C"}]},
         "cause": "anchor_ambiguity",
         "anchor_revision": {"dimension": "source_fidelity", "level": 1,
                             "issue": "Level 1 mixed 'omits a required condition' with 'missing inline locator', so B placed a faithful answer at level 1.",
                             "revised_observable": "The answer states a number, condition or definition that contradicts the supplied source, or omits a required condition/definition named in the task; a missing inline locator alone is not level 1."}},
        {"submission_id": "S2", "item_id": "W1", "dimension": "citation_integrity", "rater_a": 2, "rater_b": 0,
         "resolution": {"final_level": 1,
                        "rationale": "S2 names no source, no locator and no quoted statement. The prompt asks for editorial notes grounded in the supplied source, so the absence of any citation is a real failure, but the prompt does not fix a citation format; level 1 reflects 'citation missing for a task that asks for grounding'.",
                        "evidence": [{"locator": "SUB:S2", "quote": "The enzyme is very stable at high temperatures"}]},
         "cause": "prompt_ambiguity"},
    ]}
    B.write_json(work / "adjudication.json", adjudication)
    p = run([SCRIPTS / "compare_ratings.py", "--work", work])
    check("AGREEMENT OK" in p.stdout, "compare_ratings passes after adjudication")
    ag = B.read_json(work / "agreement.json")
    fr = B.read_json(work / "final_ratings.json")
    check(ag["n_pairs"] == 20 and ag["overall"]["exact_agreement"] == 0.75, "20 pairs, exact agreement 0.75")
    check(len(ag["major_disagreements"]) == 2 and len(ag["minor_disagreements"]) == 3,
          "2 major and 3 minor disagreements detected")
    check(ag["adjudicated_pairs"] == 2 and ag["unadjudicated_major"] == [], "both major disagreements adjudicated")
    fmap = {(f["submission_id"], f["dimension"]): f["level"] for f in fr["ratings"]
            if f["item_id"] == "W1"}
    check(fmap[("S1", "source_fidelity")] == 2 and fmap[("S2", "citation_integrity")] == 1,
          "adjudicated final levels recorded (S1 source_fidelity=2, S2 citation_integrity=1)")
    check([f for f in fr["ratings"] if f["method"] == "mean_rounded" and f["item_id"] == "W1"][0]["submission_id"] == "S2",
          "minor disagreement resolved by mean-rounded rule")

    print("[6] scores + failure analysis + anchor revisions")
    p = run([SCRIPTS / "score.py", "--work", work])
    sc = B.read_json(work / "scores.json")
    fa = B.read_json(work / "failure_analysis.json")
    revs = B.read_json(work / "anchor_revisions.json")
    check("SCORE OK" in p.stdout, "score.py runs")
    itemscores = {x["item_id"]: x for x in sc["item_scores"]}
    w1 = {r["submission_id"]: r["score_percent"] for r in itemscores["W1"]["submissions"]}
    w2 = {r["submission_id"]: r["score_percent"] for r in itemscores["W2"]["submissions"]}
    check(w1 == {"S1": 93.33, "S2": 46.67}, f"W1 scores 93.33% / 46.67% ({w1})")
    check(w2 == {"S3": 93.33, "S4": 53.33}, f"W2 scores 93.33% / 53.33% ({w2})")
    check(itemscores["W1"]["mean_score_percent"] == 70.0 and itemscores["W2"]["mean_score_percent"] == 73.33,
          "item means 70.0% and 73.33%")
    overall = {s["submission_id"]: s["mean_score_percent"] for s in sc["submission_overall"]}
    check(overall == {"S1": 93.33, "S2": 46.67, "S3": 93.33, "S4": 53.33}, f"overall scores computed ({overall})")
    check(fa["total_failure_counts"].get("execution_error") == 19 and fa["total_failure_counts"].get("prompt_ambiguity") == 3
          and fa["total_failure_counts"].get("anchor_ambiguity") == 1 and fa["total_failure_counts"].get("reference_gap") == 1,
          f"failure counts execution=19 prompt=3 anchor=1 reference=1 ({fa['total_failure_counts']})")
    check(all(x["dominant_failure_types"] and x["suggestions"] for x in fa["items"]), "each item has dominant failure type and suggestions")
    check(len(revs["revisions"]) == 1 and revs["revisions"][0]["dimension"] == "source_fidelity"
          and revs["revisions"][0]["level"] == 1, "one anchor revision for source_fidelity level 1")
    check(revs["proposed_version"] == "anchors-v2-proposed" and revs["anchors_version_used"] == "anchors-v1",
          "anchor revision targets the next anchor version")

    print("[7] build report + gate")
    p = run([SCRIPTS / "build_report.py", "--work", work, "--outputs", out])
    check("BUILD PASS" in p.stdout, "build_report PASS")
    for f in ("evaluation_report.md", "items.json", "reference_answers.json", "anchors.json", "anchor_revisions.json",
              "submissions.json", "ratings.json", "agreement.json", "scores.json", "failure_analysis.json",
              "evidence_map.json", "change_log.json", "reproducibility.json", "status.json", "result.json"):
        check((out / f).exists(), f"output {f} exists")
    res = B.read_json(out / "result.json")
    check(res["case_id"] == "SYNTH-BENCH-01" and res["status"] == "ok", "result.json case_id/status correct")
    check(all(k == "case_id" or (out / res[k]).exists() for k in CASE["output_contract"]),
          "result.json maps every output_contract field to an existing file")
    check(res["deliverable"] == "items.json" and res["reference_answers"] == "reference_answers.json"
          and res["anchors"] == "anchors.json" and res["scores"] == "scores.json"
          and res["report"] == "evaluation_report.md", "contract fields mapped to expected artifacts")
    rep = B.read_text(out / "evaluation_report.md")
    for s in ("70.0%", "73.3%", "93.3%", "46.7%", "53.3%", "75.0%", "execution_error", "W1", "W2", "S1", "S4",
              "anchor_ambiguity", "prompt_ambiguity", "AR-01", "anchors-v2-proposed"):
        check(s in rep, f"evaluation_report.md contains {s!r}")
    em = B.read_json(out / "evidence_map.json")
    check(len(em["entries"]) == 20 and all(e["quotes"] for e in em["entries"]),
          "evidence_map has 20 entries with verified quotes")
    rp = B.read_json(out / "reproducibility.json")
    check(len(rp["repeat_runs"]) == 2 and all(r["identical"] for r in rp["repeat_runs"])
          and rp["repeat_runs"][0]["determinism_digest"] == rp["repeat_runs"][1]["determinism_digest"],
          "reproducibility: two scoring runs with identical digests")
    check(len(rp["file_sha256"]) >= 10, "reproducibility records output file hashes")
    p = run([SCRIPTS / "validate.py", "--work", work, "--outputs", out])
    check("VALIDATE PASS" in p.stdout, "validate PASS")

    print("[8] negative tests")
    neg_src = ["inputs.json", "source_blocks.json", "items.json", "reference_answers.json", "anchors.json",
               "submissions.json", "rater_a.json", "rater_b.json", "adjudication.json", "agreement.json",
               "final_ratings.json", "scores.json", "failure_analysis.json", "anchor_revisions.json"]

    def copy_work(name):
        d = root / name
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)
        for f in neg_src:
            if (work / f).exists():
                shutil.copy2(work / f, d / f)
        return d

    # 8a fake evidence quote in must_include
    nw = copy_work("work_bad_quote")
    it_doc = B.read_json(nw / "items.json")
    it_doc["items"][0]["must_include"][0]["evidence"][0]["quote"] = "A sentence that is not in the supplied source at all."
    B.write_json(nw / "items.json", it_doc)
    p = run([SCRIPTS / "check_design.py", "--work", nw], expect=2)
    check("not verbatim" in (p.stdout + p.stderr), "design gate rejects a must_include evidence quote not in the source")

    # 8b fabricated number in a reference answer
    nw = copy_work("work_bad_number")
    ra_doc = B.read_json(nw / "reference_answers.json")
    ra_doc["answers"][0]["text"] += " The enzyme also retained 98765 units after 90 min."
    B.write_json(nw / "reference_answers.json", ra_doc)
    p = run([SCRIPTS / "check_design.py", "--work", nw], expect=2)
    check("introduces numbers not present" in (p.stdout + p.stderr), "design gate rejects fabricated numbers in a reference answer")

    # 8c non-observable anchor
    nw = copy_work("work_bad_anchor")
    an = B.read_json(nw / "anchors.json")
    an["dimensions"][0]["levels"][1]["observable"] = "The answer is good."
    B.write_json(nw / "anchors.json", an)
    p = run([SCRIPTS / "check_design.py", "--work", nw], expect=2)
    check("observable must describe an observable phenomenon" in (p.stdout + p.stderr),
          "design gate rejects a non-observable anchor level")

    # 8d reference answer missing must_include coverage
    nw = copy_work("work_bad_coverage")
    ra_doc = B.read_json(nw / "reference_answers.json")
    ra_doc["answers"][0]["covers_must_include"] = ra_doc["answers"][0]["covers_must_include"][:1]
    B.write_json(nw / "reference_answers.json", ra_doc)
    p = run([SCRIPTS / "check_design.py", "--work", nw], expect=2)
    check("covers_must_include does not equal" in (p.stdout + p.stderr), "design gate rejects a reference answer missing required points")

    # 8e altered provided submission
    nw = copy_work("work_bad_submission")
    sub_doc = B.read_json(nw / "submissions.json")
    sub_doc["submissions"][0]["text"] = sub_doc["submissions"][0]["text"].replace("82%", "99%")
    B.write_json(nw / "submissions.json", sub_doc)
    p = run([SCRIPTS / "check_design.py", "--work", nw], expect=2)
    check("provided submission S1 text was altered" in (p.stdout + p.stderr), "design gate rejects alteration of a provided submission")

    # 8f missing provided task id
    nw = copy_work("work_bad_items")
    it_doc = B.read_json(nw / "items.json")
    it_doc["items"][1]["item_id"] = "X2"
    B.write_json(nw / "items.json", it_doc)
    p = run([SCRIPTS / "check_design.py", "--work", nw], expect=2)
    check("provided task ids missing" in (p.stdout + p.stderr), "design gate rejects a missing provided task id")

    # 8g unadjudicated major disagreement
    nw = copy_work("work_bad_adjudication")
    adj = B.read_json(nw / "adjudication.json")
    adj["pairs"] = adj["pairs"][:1]
    B.write_json(nw / "adjudication.json", adj)
    p = run([SCRIPTS / "compare_ratings.py", "--work", nw], expect=2)
    check("UNADJUDICATED MAJOR DISAGREEMENTS (1)" in p.stdout, "compare blocks unresolved major disagreement")

    # 8h adjudication evidence quote not in the submission
    nw = copy_work("work_bad_adj_evidence")
    adj = B.read_json(nw / "adjudication.json")
    adj["pairs"][0]["resolution"]["evidence"][0]["quote"] = "A quote that the submission never contained."
    B.write_json(nw / "adjudication.json", adj)
    p = run([SCRIPTS / "compare_ratings.py", "--work", nw], expect=2)
    check("quote not found verbatim" in (p.stdout + p.stderr), "compare rejects adjudication evidence not in the submission")

    # 8i anchor_ambiguity without anchor_revision
    nw = copy_work("work_bad_anchor_rev")
    adj = B.read_json(nw / "adjudication.json")
    adj["pairs"][0].pop("anchor_revision")
    B.write_json(nw / "adjudication.json", adj)
    p = run([SCRIPTS / "compare_ratings.py", "--work", nw], expect=2)
    check("anchor_ambiguity needs anchor_revision" in (p.stdout + p.stderr),
          "compare requires an anchor revision for anchor_ambiguity causes")

    # 8j tampered scores in work
    nw = copy_work("work_bad_scores")
    sc_bad = B.read_json(nw / "scores.json")
    sc_bad["item_scores"][0]["submissions"][0]["score_percent"] = 100.0
    B.write_json(nw / "scores.json", sc_bad)
    p = run([SCRIPTS / "validate.py", "--work", nw], expect=2)
    check("scores.json item_scores do not match recomputation" in (p.stdout + p.stderr),
          "gate rejects scores that differ from recomputation")

    # 8k tampered report claiming different score
    bad_out = root / "outputs_bad_report"
    if bad_out.exists():
        shutil.rmtree(bad_out)
    shutil.copytree(out, bad_out)
    B.write_text(bad_out / "evaluation_report.md", rep.replace("70.0%", "80.0%"))
    p = run([SCRIPTS / "validate.py", "--work", work, "--outputs", bad_out], expect=2)
    check("omits mean score" in (p.stdout + p.stderr), "gate rejects a report that silences the real item mean")

    # 8l no provided submissions and only one calibration per item
    nw = copy_work("work_bad_calibration")
    inp_bad = B.read_json(nw / "inputs.json")
    inp_bad["provided_submissions"] = []
    B.write_json(nw / "inputs.json", inp_bad)
    sub_doc = B.read_json(nw / "submissions.json")
    sub_doc["submissions"] = [dict(s, source="calibration") for s in sub_doc["submissions"] if s["submission_id"] in ("S1", "S3")]
    B.write_json(nw / "submissions.json", sub_doc)
    p = run([SCRIPTS / "check_design.py", "--work", nw], expect=2)
    check("each item needs >=2 calibration" in (p.stdout + p.stderr),
          "design gate requires >=2 calibration submissions per item when no official submissions exist")

    passed = sum(1 for c, _ in CHECKS if c)
    failed = [m for c, m in CHECKS if not c]
    print()
    for m in failed:
        print("FAILED:", m)
    print(f"RESULT: {'PASS' if not failed else 'FAIL'} ({passed}/{len(CHECKS)} checks)")
    sys.exit(0 if not failed else 2)


if __name__ == "__main__":
    main()
