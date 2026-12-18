#!/usr/bin/env python3
"""End-to-end selfcheck on a SYNTHETIC case (not a hidden/formal case).

Generates a fake paper (md + tiny PDF), a template pptx, a starting deck, a
figure PNG and a case.json with output_contract, then runs:
  discover -> analyze_template -> extract_materials -> plan -> check_plan ->
  build_deck -> render_deck -> assemble_outputs
and asserts the artifacts. Also runs negative tests on check_plan (non-verbatim
quote, ungrounded number, wrong slide count, notes copying bullets, missing Q&A,
missing limitations, missing must_include, bad timing, unknown source) and the
starting-deck adaptation path.

Usage: python3 selfcheck.py --work /tmp/pres-selfcheck
Requires python-pptx + Pillow (build/preview). Exit 0 only if all checks pass.
"""
from __future__ import annotations

import argparse
import copy
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from skilllib import find_quote, read_json, write_json  # noqa: E402

PY = sys.executable
CHECKS = {"pass": 0, "fail": []}


def check(cond, msg):
    if cond:
        CHECKS["pass"] += 1
        print(f"  PASS {msg}")
    else:
        CHECKS["fail"].append(msg)
        print(f"  FAIL {msg}")


def run(script, *args, expect=None, cwd=None):
    cmd = [PY, str(HERE / script), *[str(a) for a in args]]
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd)
    out = (r.stdout or "") + (r.stderr or "")
    if expect is not None and r.returncode != expect:
        print(f"UNEXPECTED EXIT {r.returncode} (expected {expect}) for {script} {' '.join(map(str, args))}")
        print(out[-4000:])
    return r, out


# --------------------------------------------------------------------------- #
# synthetic inputs
# --------------------------------------------------------------------------- #
PAPER = """Fed-batch cell-free protein synthesis at bench scale

Abstract
Cell-free protein synthesis (CFPS) enables rapid prototyping of protein constructs. In this study we tested a fed-batch glucose strategy in a bench-scale reactor. Fed-batch CFPS increased final GFP yield by 42% compared with the batch control (1.8-fold increase in volumetric productivity) across three independent runs. The improvement was consistent across two protein constructs but did not reach significance for a membrane protein target.

Introduction
CFPS is widely used for rapid expression screening. However, the supply of energy and precursors limits yields in batch formats. Fed-batch operation may extend the reaction window, but reports in small-scale formats are sparse.

Methods
Reactions were performed in 10 mL stirred reactors at 30 °C. GFP constructs were used as the primary reporter. Fed-batch glucose was added at 2 g/L every 30 min for 4 h. All experiments included three independent biological replicates and a batch control.

Results
Fed-batch CFPS increased final GFP yield by 42% compared with the batch control across three independent runs. Volumetric productivity increased 1.8-fold (Figure 1). The effect was robust for the soluble construct and the second cytosolic construct.

Discussion
The yield gain is consistent with a longer energy supply window during fed-batch operation. Our data support a productivity benefit at bench scale but do not establish a mechanism.

Limitations
The study used only two soluble constructs and a single reactor scale. The membrane protein target showed no significant improvement. We did not measure nucleotide depletion directly.
"""

SUPP_PDF_LINES = [
    "Supplementary methods note",
    "",
    "Pulse duration was fixed at 4 h for all fed-batch runs.",
    "",
    "Batch controls received the same total glucose as a single bolus.",
]


def make_pdf(path: Path, pages):
    """Minimal uncompressed text PDF (Helvetica) readable by the stdlib fallback."""
    objs = []

    def esc(s):
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    page_ids = []
    content_ids = []
    n_pages = len(pages)
    first_page = 4
    for i in range(n_pages):
        page_ids.append(first_page + i * 2)
        content_ids.append(first_page + i * 2 + 1)
    objs.append((1, "<< /Type /Catalog /Pages 2 0 R >>"))
    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objs.append((2, f"<< /Type /Pages /Kids [{kids}] /Count {n_pages} >>"))
    objs.append((3, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"))
    for i, lines in enumerate(pages):
        pid, cid = page_ids[i], content_ids[i]
        objs.append((pid, f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                          f"/Resources << /Font << /F1 3 0 R >> >> /Contents {cid} 0 R >>"))
        parts = ["BT", "/F1 11 Tf", "50 750 Td"]
        for ln in lines:
            ascii_ln = "".join(ch if ord(ch) < 128 else "?" for ch in ln)
            parts.append(f"({esc(ascii_ln)}) Tj")
            parts.append("T*")
        parts.append("ET")
        stream = "\n".join(parts).encode("latin-1")
        objs.append((cid, None, stream))
    out = bytearray(b"%PDF-1.4\n")
    offsets = {}
    for num in range(1, max(o[0] for o in objs) + 1):
        o = next(x for x in objs if x[0] == num)
        offsets[num] = len(out)
        if o[1] is None:
            data = o[2]
            out += f"{num} 0 obj\n<< /Length {len(data)} >>\nstream\n".encode("latin-1") + data + b"\nendstream\nendobj\n"
        else:
            out += f"{num} 0 obj\n{o[1]}\nendobj\n".encode("latin-1")
    xref = len(out)
    out += f"xref\n0 {len(offsets) + 1}\n0000000000 65535 f \n".encode("latin-1")
    for num in range(1, len(offsets) + 1):
        out += f"{offsets[num]:010d} 00000 n \n".encode("latin-1")
    out += f"trailer\n<< /Size {len(offsets) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode("latin-1")
    path.write_bytes(out)


def make_inputs(case_dir: Path):
    case_dir.mkdir(parents=True, exist_ok=True)
    (case_dir / "paper.md").write_text(PAPER, encoding="utf-8")
    make_pdf(case_dir / "supplement.pdf", [SUPP_PDF_LINES[:2], SUPP_PDF_LINES[2:]])
    try:
        from PIL import Image, ImageDraw, ImageFont  # type: ignore
        from pptx import Presentation  # type: ignore
        from pptx.util import Inches, Pt  # type: ignore
    except Exception as exc:  # noqa: BLE001
        print("SELFCHECK cannot run: missing dependency:", repr(exc))
        print("Need python-pptx and Pillow (use the runtime interpreter).")
        sys.exit(2)
    # figure asset
    img = Image.new("RGB", (960, 540), (250, 250, 247))
    dr = ImageDraw.Draw(img)
    dr.rectangle([120, 360, 300, 470], fill=(70, 130, 180))
    dr.rectangle([420, 250, 600, 470], fill=(70, 130, 180))
    dr.text((30, 20), "Synthetic figure: GFP yield, batch vs fed-batch", fill=(30, 30, 30))
    fig = case_dir / "fig1.png"
    img.save(fig)

    # template: 16:9, default layouts, one example slide that must be removed
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    s = prs.slides.add_slide(prs.slide_layouts[0])
    s.shapes.title.text = "TEMPLATE EXAMPLE SLIDE (should be removed)"
    s.placeholders[1].text = "Replace me with real content"
    prs.save(case_dir / "template.pptx")

    # starting deck: 2 slides with old text + a picture
    prs2 = Presentation()
    prs2.slide_width, prs2.slide_height = Inches(13.333), Inches(7.5)
    s1 = prs2.slides.add_slide(prs2.slide_layouts[0])
    s1.shapes.title.text = "OLD TITLE 1"
    s1.placeholders[1].text = "OLD SUBTITLE"
    s2 = prs2.slides.add_slide(prs2.slide_layouts[1])
    s2.shapes.title.text = "OLD TITLE 2"
    s2.placeholders[1].text = "OLD BULLET TEXT THAT MUST BE REMOVED"
    tb = s2.shapes.add_textbox(Inches(0.5), Inches(5.5), Inches(4), Inches(0.5))
    tb.text_frame.text = "STALE TEXTBOX"
    s2.shapes.add_picture(str(fig), Inches(8.5), Inches(1.5), width=Inches(4))
    prs2.save(case_dir / "starting_deck.pptx")

    case = {
        "case_id": "SYNTH-PRES-01",
        "task_instruction": "Synthetic selfcheck case (NOT a formal case). Organize the paper into a 5-minute, 7-slide "
                            "lab-meeting deck for collaborators using template.pptx; adapt starting_deck.pptx when asked.",
        "output_contract": {
            "case_id": "原样保留",
            "deliverable": "可编辑演示文件",
            "evidence_map": "页级证据映射",
            "render_record": "渲染与版本记录",
            "change_log": "修改记录",
        },
        "source": {"title": "Fed-batch cell-free protein synthesis at bench scale", "doi": None},
        "constraints": {"duration_min": 5, "slide_count": {"target": 7}, "audience": "lab meeting collaborators"},
    }
    write_json(case_dir / "case.json", case)
    (case_dir / "task.md").write_text(
        "# Synthetic lab-meeting presentation task (selfcheck)\n\n"
        "- Audience: lab-meeting collaborators (know CFPS basics; care about progress and risks).\n"
        "- Duration: 5 minutes.\n- Fixed slide count: exactly 7 slides.\n"
        "- Template: template.pptx (use its master/layouts).\n"
        "- A starting_deck.pptx is provided for the adaptation variant.\n"
        "- Every content slide must cite the source verbatim; limitations must be on a slide.\n",
        encoding="utf-8")
    return fig


def build_plan(case_dir, work, fig):
    blocks = read_json(work / "blocks.json", []) or []
    sources = read_json(work / "sources.json", []) or []

    def ev(quote, supports, note, source_id=None, block=None):
        sid = source_id or next((b["source_id"] for b in blocks if b["text"].startswith(quote[:30])), sources[0]["source_id"])
        sblocks = [b for b in blocks if b["source_id"] == sid]
        res = find_quote(sblocks, quote, start_block=block or None)
        assert res.get("ok"), f"selfcheck quote not found: {quote[:60]}"
        return {"source_id": sid, "block": block or res["block_id"], "quote": quote, "supports": supports, "note": note}

    pdf_src = next((s["source_id"] for s in sources if s["name"].endswith(".pdf")), sources[0]["source_id"])
    q_intro = "However, the supply of energy and precursors limits yields in batch formats."
    q_method = "Fed-batch glucose was added at 2 g/L every 30 min for 4 h."
    q_pdf = "Pulse duration was fixed at 4 h for all fed-batch runs."
    q_res = "Fed-batch CFPS increased final GFP yield by 42% compared with the batch control across three independent runs."
    q_rob = "The effect was robust for the soluble construct and the second cytosolic construct."
    q_disc = "Our data support a productivity benefit at bench scale but do not establish a mechanism."
    q_lim = "The study used only two soluble constructs and a single reactor scale."
    q_fig = "Volumetric productivity increased 1.8-fold (Figure 1)."
    fig_block = find_quote(blocks, q_fig).get("block_id")

    plan = {
        "schema": "presentation-plan/v1",
        "case_id": "SYNTH-PRES-01",
        "title": "Fed-batch cell-free protein synthesis at bench scale",
        "goal": {
            "objective": "Make collaborators understand that fed-batch CFPS gives a reproducible bench-scale yield gain, while mechanism and scale-up remain open.",
            "success_criteria": [
                "Collaborators can state the 42% yield gain and that it comes from three independent runs",
                "Collaborators can name the two boundaries: membrane target not significant, single reactor scale",
            ],
            "desired_takeaway": "A simple feeding change buys 42% yield at bench scale; the mechanism and scale-up are still open.",
        },
        "audience": {
            "who": "Lab-meeting collaborators (synthetic)",
            "prior_knowledge": "Know CFPS basics; want progress and risks rather than textbook background.",
            "concerns": ["Is the gain reproducible?", "Does it hold for our membrane targets?", "What should we do next?"],
            "objections": ["Could the gain be a batch-control artifact?", "Is one reactor size enough?"],
        },
        "constraints": {
            "duration_min": 5, "slide_count": {"target": 7, "min": 7, "max": 7}, "language": "en",
            "template": "template.pptx", "starting_deck": "starting_deck.pptx", "base_deck": "template",
            "required_sections": ["method", "result", "limitations"], "must_include": ["42%"],
            "deliverable_name": "deck.pptx", "qa_required": True,
        },
        "narrative": {
            "arc": ["Problem", "Approach", "Key result", "Boundary", "Takeaway"],
            "mainline": ["S01", "S02", "S03", "S04", "S06", "S07"],
            "tradeoffs": ["Merged the two results slides into one key-result slide (S04) and kept robustness on S05",
                          "Moved detailed CFPS background to speaker notes to fit 5 minutes"],
        },
        "slides": [
            {"id": "S01", "kind": "title", "layout": "Title Slide", "source_slide": 1,
             "title": "Fed-batch cell-free protein synthesis at bench scale",
             "subtitle": "Lab meeting · 5 min · synthetic selfcheck",
             "claim": "", "bullets": [], "evidence": [], "visual": {"kind": "none"},
             "notes": "Open with the question: can a simple feeding change extend the CFPS reaction window at bench scale? "
                      "Tell the group the takeaway up front: 42% more GFP, with clear boundaries.",
             "time_sec": 20, "qa": []},
            {"id": "S02", "kind": "background", "layout": "Title and Content", "source_slide": 2,
             "title": "Why fed-batch CFPS is worth testing",
             "claim": "Batch CFPS is limited by energy supply, so extending the reaction window is a testable hypothesis.",
             "bullets": ["CFPS enables rapid construct screening", "Batch formats run out of energy and precursors",
                         "Fed-batch may extend the reaction window"],
             "evidence": [ev(q_intro, "moderate", "States the energy/precursor bottleneck that motivates fed-batch.")],
             "visual": {"kind": "none"},
             "notes": "This is the motivation the group already shares, so I keep it to one slide. The key sentence from the "
                      "introduction is that energy and precursors limit batch formats; that is the gap we tested.",
             "time_sec": 40, "strength": "moderate",
             "qa": [{"question": "Why not just increase batch glucose?", "answer": "Fed-batch spreads the same glucose over time; we did not test a single-bolus optimization here.", "backup": "S03"}]},
            {"id": "S03", "kind": "method", "layout": "Title and Content",
             "title": "A 10 mL reactor with glucose pulses",
             "claim": "A 10 mL stirred reactor with glucose pulses every 30 min isolates the fed-batch effect against a batch control.",
             "bullets": ["10 mL stirred reactors at 30 °C", "Glucose 2 g/L every 30 min for 4 h",
                         "Batch control; three independent runs"],
             "evidence": [ev(q_method, "background", "Protocol parameters for the feeding schedule."),
                          ev(q_pdf, "background", "Supplementary note confirming the same pulse duration for all runs.", source_id=pdf_src)],
             "visual": {"kind": "none"},
             "notes": "For the group: each run is a 10 mL stirred reactor at 30 °C, glucose added at 2 g/L every 30 minutes "
                      "for four hours, with a batch control and three independent runs. The supplement confirms the pulse "
                      "duration was fixed across all fed-batch runs.",
             "time_sec": 55, "strength": "moderate", "qa": []},
            {"id": "S04", "kind": "result", "layout": "Title and Content",
             "title": "Fed-batch raises GFP yield by 42%",
             "claim": "Fed-batch CFPS raised final GFP yield by 42% across three independent runs.",
             "bullets": ["42% higher final GFP yield vs batch", "1.8-fold higher volumetric productivity",
                         "Consistent across three independent runs"],
             "evidence": [ev(q_res, "strong", "Headline result with control and independent runs.")],
             "visual": {"kind": "figure", "ref": "Figure 1",
                        "caption": "Volumetric productivity increased 1.8-fold under fed-batch operation",
                        "block": fig_block, "asset": str(fig)},
             "notes": "Here is the main result: 42% higher final GFP yield than the batch control, seen in three "
                      "independent runs, and volumetric productivity is 1.8-fold higher as shown in Figure 1. "
                      "This is the strongest evidence in the paper.",
             "time_sec": 60, "strength": "strong",
             "qa": [{"question": "Is the 42% within run-to-run variation?", "answer": "The paper reports the 42% gain across three independent runs; it does not report confidence intervals in the main text.", "backup": "S05"}]},
            {"id": "S05", "kind": "result", "layout": "Title and Content",
             "title": "Robust for soluble constructs",
             "claim": "The productivity gain held for two soluble constructs, so it is not a single-construct artifact.",
             "bullets": ["Robust for the soluble construct", "Also seen for the second cytosolic construct",
                         "Membrane protein target: not significant"],
             "evidence": [ev(q_rob, "moderate", "Robustness across two soluble constructs.")],
             "visual": {"kind": "none"},
             "notes": "The effect is not limited to one reporter: both soluble constructs improved. But be careful, the "
                      "membrane protein target did not reach significance, so we cannot generalize yet.",
             "time_sec": 45, "strength": "moderate", "qa": []},
            {"id": "S06", "kind": "limitations", "layout": "Title and Content",
             "title": "Boundary: what this evidence does not show",
             "claim": "Bench-scale evidence supports a productivity benefit but not a mechanism.",
             "bullets": ["Two soluble constructs only", "Single reactor scale",
                         "Membrane target showed no significant improvement", "Nucleotide depletion not measured"],
             "evidence": [ev(q_disc, "weak", "Authors explicitly stop short of a mechanism."),
                          ev(q_lim, "moderate", "Scope limitation: two constructs, one scale.")],
             "visual": {"kind": "none"},
             "notes": "This slide is the boundary. The authors themselves say the data support a productivity benefit at "
                      "bench scale but not a mechanism, and the study covers only two soluble constructs at one scale. "
                      "Treat the mechanism and scale-up as open questions.",
             "time_sec": 45, "strength": "weak", "qa": []},
            {"id": "S07", "kind": "conclusion", "layout": "Title and Content",
             "title": "What we take away",
             "claim": "Fed-batch glucose is a practical yield lever; mechanism and scale-up remain open.",
             "bullets": ["Use fed-batch feeding for soluble constructs", "Plan the membrane target as a separate test",
                         "Next: measure nucleotide depletion and scale up"],
             "evidence": [ev(q_disc, "moderate", "Supports the productivity benefit while bounding the claim.")],
             "visual": {"kind": "none"},
             "notes": "So the takeaway is practical: fed-batch glucose gives a 42% yield gain for soluble constructs, and we "
                      "should test it in our own target. Mechanism and scale-up are the next experiments, not claims from "
                      "this paper. Thanks, questions welcome.",
             "time_sec": 35, "strength": "moderate",
             "qa": [{"question": "What would make you trust the mechanism claim?", "answer": "Direct measurement of nucleotide depletion plus a dose-response of feeding, which this paper did not measure.", "backup": "S06"}]},
        ],
        "qa_prep": [
            {"question": "Could the gain come from the batch control being poorly optimized?",
             "answer": "The paper compares against a batch control with the same constructs and three independent runs, but it does not optimize the batch arm; this is a fair limitation to raise.",
             "refer_to": "S03", "backup": "S05",
             "evidence": [ev("All experiments included three independent biological replicates and a batch control.", "moderate", "Control design.")]}
        ],
        "limitations": ["Only two soluble constructs and a single bench-scale reactor were tested; the membrane target was not significant; nucleotide depletion was not measured."],
        "uncertainties": ["The paper's main text gives no confidence intervals for the 42% gain."],
        "source_gaps": ["Figure 1 is a synthetic placeholder image in this selfcheck (not from a real paper)."],
        "change_log": [
            {"slide": "S01", "action": "Opened with takeaway + boundary instead of abstract", "reason": "lab meeting cares about progress and risks"},
            {"slide": "S05", "action": "Kept robustness slide but listed the negative membrane result", "reason": "avoid overgeneralizing"},
            {"slide": "S02", "action": "Moved CFPS background into notes", "reason": "5-minute budget"},
        ],
    }
    return plan


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/tmp/pres-selfcheck")
    args = ap.parse_args()
    base = Path(args.work)
    if base.exists():
        shutil.rmtree(base)
    base.mkdir(parents=True)
    case = base / "case"
    work = base / "work"
    out = base / "out"
    work.mkdir()
    fig = make_inputs(case)

    print("== extraction ==")
    r, o = run("probe_env.py", "--work", work, expect=0)
    env = read_json(work / "env_report.json", {})
    check(env.get("python_modules", {}).get("pptx") not in (False, None), "python-pptx detected")
    check(env.get("python_modules", {}).get("PIL") not in (False, None), "Pillow detected")
    r, o = run("discover_input.py", "--input", case, "--work", work, expect=0)
    manifest = read_json(work / "input_manifest.json", {})
    check(manifest.get("case_id") == "SYNTH-PRES-01", "case_id discovered")
    check("deliverable" in manifest.get("output_contract", {}), "output_contract fields discovered")
    check(any(p.endswith("template.pptx") for p in manifest.get("roles", {}).get("template_or_deck", [])),
          "template/starting deck role discovered")
    r, o = run("analyze_template.py", "--work", work, "--role", "template", case / "template.pptx", expect=0)
    spec = read_json(work / "template_spec.json", {})
    check(spec.get("route") == "python-pptx", "template analyzed with python-pptx")
    check(any("Title and Content" == l["name"] for l in spec.get("layouts", [])), "template layouts listed")
    r, o = run("analyze_template.py", "--work", work, "--role", "starting_deck", case / "starting_deck.pptx", expect=0)
    sspec = read_json(work / "starting_deck_spec.json", {})
    check(sspec.get("slide_count") == 2 and sspec.get("existing_slides"), "starting deck analyzed (2 slides)")
    r, o = run("extract_materials.py", "--input", case, "--work", work, expect=0)
    sources = read_json(work / "sources.json", [])
    blocks = read_json(work / "blocks.json", [])
    check(len(sources) >= 2, f"two sources extracted ({[s['name'] for s in sources]})")
    check(any(s["name"].endswith(".pdf") and s["parse_status"] == "ok" for s in sources), "PDF source extracted")
    check(any("42%" in b["text"] for b in blocks), "paper text block-anchored")

    print("== plan + validation ==")
    plan = build_plan(case, work, fig)
    write_json(work / "plan.json", plan)
    r, o = run("check_plan.py", "--work", work, expect=0)
    pv = read_json(work / "plan_validation.json", {})
    check(pv.get("ok") is True, "positive plan passes validation")
    check(pv.get("stats", {}).get("slides") == 7, "7 slides")
    check(pv.get("stats", {}).get("evidence_items") >= 8, "evidence items counted")
    check(pv.get("stats", {}).get("qa_items") >= 3, "Q&A items >= 3")

    def expect_fail(mutate, code, label):
        bad = copy.deepcopy(plan)
        mutate(bad)
        p = work / "plan_bad.json"
        write_json(p, bad)
        r2, o2 = run("check_plan.py", "--work", work, "--plan", p, expect=1)
        pv2 = read_json(work / "plan_validation.json", {})
        codes = [e["code"] for e in pv2.get("errors", [])]
        check(r2.returncode == 1 and code in codes, f"negative: {label} -> {code}")

    expect_fail(lambda p: p["slides"][1]["evidence"][0].update({"quote": "A sentence that is not in the paper at all."}),
                "evidence_quote_not_found", "non-verbatim quote")
    expect_fail(lambda p: p["slides"][3].update(
        {"claim": "Fed-batch CFPS raised final GFP yield by 99% across three independent runs."}),
        "number_ungrounded", "ungrounded number on slide")
    expect_fail(lambda p: p["slides"].pop(), "slide_count", "wrong slide count")
    expect_fail(lambda p: p["slides"][2].update({"notes": p["slides"][2]["claim"] + " " + " ".join(p["slides"][2]["bullets"])}),
                "notes_copy", "notes repeat the bullets")
    expect_fail(lambda p: p.update({"qa_prep": [], "slides": [{**s, "qa": []} for s in p["slides"]]}),
                "qa_coverage", "missing Q&A")
    expect_fail(lambda p: p.update({"limitations": []}), "limitations_missing", "missing limitations")
    expect_fail(lambda p: p["constraints"].update({"must_include": ["not-in-this-deck"]}),
                "must_include", "must_include not covered")
    expect_fail(lambda p: p["slides"][0].update({"time_sec": 500}), "timing", "timing off budget")
    expect_fail(lambda p: p["slides"][1]["evidence"][0].update({"source_id": "S99"}),
                "evidence_source_unknown", "unknown source id")
    # restore valid validation state
    r, o = run("check_plan.py", "--work", work, expect=0)

    print("== build + render (template) ==")
    r, o = run("build_deck.py", "--work", work, expect=0)
    build = read_json(work / "build_report.json", {})
    check(build.get("ok") and build.get("base_deck") == "template", "deck built from template")
    check(build.get("slide_count") == 7, "7 slides built")
    check(work.joinpath("deck.pptx").exists() and work.joinpath("deck.pptx").stat().st_size > 20000, "deck.pptx exists")
    layouts_used = {s["layout"] for s in build.get("slides", [])}
    check("Title Slide" in layouts_used and "Title and Content" in layouts_used, f"template layouts used: {sorted(layouts_used)}")
    r, o = run("render_deck.py", "--work", work, expect=0)
    rr = read_json(work / "render_report.json", {})
    check(rr.get("ok") is True, f"render ok via {rr.get('route')}")
    check(len(rr.get("images", [])) >= 7, "7 preview images")
    r, o = run("assemble_outputs.py", "--input", case, "--work", work, "--output", out, expect=0)
    res = read_json(out / "result.json", {})
    check(res.get("status") in ("ok", "partial"), f"result status={res.get('status')}")
    check(res.get("case_id") == "SYNTH-PRES-01", "result has case_id")
    for k in ("deliverable", "evidence_map", "render_record", "change_log"):
        check(k in res and res[k], f"result has contract field {k}")
    check((out / "deck.pptx").exists() and (out / "preview").is_dir(), "output deck + preview dir copied")
    tm = (out / "evidence_map.json").exists() and read_json(out / "evidence_map.json", {}).get("coverage", {}).get("slides") == 7
    check(bool(tm), "evidence_map has 7 slides")
    for fn in ("render_record.json", "change_log.json", "speaker_notes.md", "qa_prep.md", "deck_outline.md",
               "uncertainties.json"):
        check((out / fn).exists(), f"artifact {fn}")
    # deck-level checks with python-pptx
    try:
        from pptx import Presentation  # type: ignore
        prs = Presentation(str(out / "deck.pptx"))
        check(len(prs.slides) == 7, "output pptx has 7 slides")
        notes_ok = all(s.has_notes_slide and s.notes_slide.notes_text_frame.text.strip() for s in prs.slides)
        check(notes_ok, "every slide has speaker notes")
        footers = sum(1 for s in prs.slides for sh in s.shapes if sh.name == "EvidenceFooter")
        check(footers >= 5, f"evidence footers present ({footers})")
        slide4_text = "\n".join(sh.text_frame.text for sh in prs.slides[3].shapes if sh.has_text_frame)
        check("42%" in slide4_text, "result slide shows 42%")
    except Exception as exc:  # noqa: BLE001
        check(False, f"pptx inspection failed: {type(exc).__name__}: {exc}")

    print("== starting-deck adaptation ==")
    work2 = base / "work_starting"
    shutil.copytree(work, work2)
    plan2 = copy.deepcopy(plan)
    plan2["constraints"]["base_deck"] = "starting_deck"
    plan2["slides"][0]["source_slide"] = 1
    plan2["slides"][1]["source_slide"] = 2
    for s in plan2["slides"][2:]:
        s.pop("source_slide", None)
    write_json(work2 / "plan.json", plan2)
    r, o = run("check_plan.py", "--work", work2, expect=0)
    r, o = run("build_deck.py", "--work", work2, expect=0)
    b2 = read_json(work2 / "build_report.json", {})
    check(b2.get("base_deck") == "starting_deck", "starting-deck mode used")
    check(b2["slides"][0].get("reused_source_slide") == 1 and b2["slides"][1].get("reused_source_slide") == 2,
          "starting slides 1-2 reused")
    check(b2["slides"][1].get("replaced_old_text_shapes", 0) >= 1, "stale non-placeholder text removed")
    check(b2.get("slide_count") == 7, "adapted deck still 7 slides")
    from pptx import Presentation  # type: ignore
    p2 = Presentation(str(work2 / "deck.pptx"))
    check(len(p2.slides) == 7, "adapted pptx opens with 7 slides")
    check(any(str(sh.shape_type).startswith("PICTURE") for sh in p2.slides[1].shapes), "starting slide picture preserved")
    check("OLD TITLE" not in "\n".join(sh.text_frame.text for sh in p2.slides[0].shapes if sh.has_text_frame),
          "old title text replaced")

    print("== assemble refuses invalid plan ==")
    out_bad = base / "out_bad"
    work_bad = base / "work_bad"
    shutil.copytree(work, work_bad)
    bad = copy.deepcopy(plan)
    bad["slides"][1]["evidence"][0]["quote"] = "not in source"
    write_json(work_bad / "plan.json", bad)
    run("check_plan.py", "--work", work_bad, expect=1)
    r, o = run("assemble_outputs.py", "--input", case, "--work", work_bad, "--output", out_bad, expect=1)
    rb = read_json(out_bad / "result.json", {})
    check(rb.get("status") == "failed", "assemble refuses invalid plan (status=failed)")

    print()
    if CHECKS["fail"]:
        print(f"RESULT: FAIL ({CHECKS['pass']} passed, {len(CHECKS['fail'])} failed)")
        for f in CHECKS["fail"]:
            print("  -", f)
        return 1
    print(f"RESULT: PASS ({CHECKS['pass']} checks)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
