#!/usr/bin/env python3
"""End-to-end self-check on the synthetic presentation case (never a formal case).

Usage (needs python-pptx; e.g. the bundled runtime python):
    python3 scripts/selfcheck.py --work work

Exercises: discovery (template + starting deck generated at runtime, paper PDF generated
from text), extraction, template inspection, plan validation, adapt-mode build (reuse 3
existing slides + create 2), render (LibreOffice or honest structural fallback), output
validation, assembly, and negative plan/output cases.
Prints `RESULT: PASS (n/n checks)` on success.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
EXAMPLES = SKILL / "examples" / "synthetic_case"

from common import load_json, save_json  # noqa: E402
from validate_deck import validate_output, validate_plan  # noqa: E402

try:
    from pptx import Presentation
except ImportError:
    print("ERROR: selfcheck.py needs python-pptx (run with the bundled runtime python)")
    raise SystemExit(2)

CHECKS: list[tuple[str, bool, str]] = []


def check(cid: str, cond: bool, msg: str):
    CHECKS.append((cid, bool(cond), msg))
    print(("  PASS " if cond else "  FAIL ") + f"{cid}: {msg}")


def run(script: str, *args, expect=0, timeout: int = 180):
    env = dict(**__import__("os").environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    cmd = [sys.executable, str(HERE / script), *[str(a) for a in args]]
    res = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=timeout)
    expected = (expect,) if isinstance(expect, int) else tuple(expect)
    if res.returncode not in expected:
        print(f"  [cmd failed rc={res.returncode}] {' '.join(cmd)}")
        print(res.stdout[-2500:])
        print(res.stderr[-2500:])
    return res


def make_simple_pdf(text: str) -> bytes:
    def esc(s: str) -> str:
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    lines = text.splitlines()
    content = "BT /F1 11 Tf 72 760 Td\n"
    for line in lines:
        if line.strip():
            content += f"({esc(line)}) Tj T*\n"
        else:
            content += "T*\n"
    content += "ET"
    objs = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        "/Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(content.encode('latin-1'))} >>\nstream\n{content}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = "%PDF-1.4\n"
    offsets = []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out.encode("latin-1")))
        out += f"{i} 0 obj\n{o}\nendobj\n"
    xref = len(out.encode("latin-1"))
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n"
    for off in offsets:
        out += f"{off:010d} 00000 n \n"
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
    return out.encode("latin-1")


def make_decks(template_path: Path, starting_path: Path):
    prs = Presentation()
    prs.save(str(template_path))
    prs2 = Presentation(str(template_path))
    layouts = {lay.name: lay for lay in prs2.slide_layouts}
    s1 = prs2.slides.add_slide(layouts["Title Slide"])
    s1.shapes.title.text = "Old title"
    s1.placeholders[1].text = "Old subtitle"
    s2 = prs2.slides.add_slide(layouts["Title and Content"])
    s2.shapes.title.text = "Old section"
    s2.placeholders[1].text = "Old bullet 1\nOld bullet 2"
    s3 = prs2.slides.add_slide(layouts["Two Content"])
    s3.shapes.title.text = "Old comparison"
    s3.placeholders[1].text = "Old left"
    s3.placeholders[2].text = "Old right"
    s3.notes_slide.notes_text_frame.text = "Old notes that should be replaced."
    prs2.save(str(starting_path))


def prepare_input(root: Path) -> Path:
    inp = root / "input"
    if inp.exists():
        shutil.rmtree(inp)
    (inp / "materials").mkdir(parents=True)
    shutil.copy2(EXAMPLES / "case.json", inp / "case.json")
    shutil.copy2(EXAMPLES / "task.md", inp / "task.md")
    paper = (EXAMPLES / "materials" / "paper.txt").read_text(encoding="utf-8")
    (inp / "materials" / "paper.pdf").write_bytes(make_simple_pdf(paper))
    make_decks(inp / "template.pptx", inp / "starting_deck.pptx")
    return inp


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="work")
    a = ap.parse_args()
    root = Path(a.work).resolve() / "selfcheck_ppt"
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    inp = prepare_input(root)
    work = root / "work"
    out = root / "output"
    work.mkdir()

    print("[1] discovery + extraction + template inspection")
    r = run("probe_env.py", "--work", work)
    env = load_json(work / "env_report.json", {})
    check("S01", r.returncode == 0 and env.get("modules", {}).get("pptx") is True,
          "probe_env: python-pptx available")
    r = run("read_case.py", "--input", inp, "--work", work)
    brief = load_json(work / "case_brief.json", {})
    check("S02", r.returncode == 0 and brief.get("case_id") == "SYN-PPT-001"
          and brief.get("duration_min") == 8 and brief.get("slide_count") == 5,
          f"read_case: case_id/duration(8)/slide_count(5) parsed")
    check("S03", brief.get("template_path") == "template.pptx"
          and brief.get("starting_deck_path") == "starting_deck.pptx"
          and len(brief.get("sources", [])) == 1,
          "read_case: template + starting deck + 1 material source")
    check("S04", "course coordinators" in brief.get("audience", "")
          and len(brief.get("rules", [])) >= 3 and len(brief.get("constraints", [])) == 3,
          "read_case: audience + rules + constraints parsed")

    r = run("extract_sources.py", "--input", inp, "--work", work)
    docs = load_json(work / "extracted" / "documents.json", [])
    s1 = docs[0] if docs else {}
    check("S05", r.returncode == 0 and len(docs) == 1 and s1.get("kind") == "pdf"
          and s1.get("page_count") == 1 and len(s1.get("blocks", [])) >= 4,
          f"extract: paper PDF -> 1 page, {len(s1.get('blocks', []))} blocks")
    check("S06", any("18 percentage points" in b["text"] for b in s1.get("blocks", []))
          and all(b.get("page") == 1 for b in s1.get("blocks", [])),
          "extract: quote block present with page=1")

    r = run("inspect_template.py", "--work", work,
            "--json", work / "template_inspect.json")
    insp = load_json(work / "template_inspect.json", {})
    tpl_layouts = [l["name"] for m in insp.get("template", {}).get("masters", [])
                   for l in m.get("layouts", [])]
    start_slides = insp.get("starting_deck", {}).get("slides", [])
    check("S07", r.returncode == 0 and "Title Slide" in tpl_layouts
          and "Two Content" in tpl_layouts,
          f"inspect_template: layouts listed ({len(tpl_layouts)})")
    check("S08", len(start_slides) == 3 and start_slides[0]["title"] == "Old title"
          and start_slides[2]["layout"] == "Two Content",
          "inspect_template: starting deck 3 slides with layouts/titles")

    print("[2] plan validation + adapt-mode build")
    shutil.copy2(EXAMPLES / "deck_plan.synthetic.json", work / "deck_plan.json")
    r = run("validate_deck.py", "--work", work)
    vr = load_json(work / "validation_report.json", {})
    check("S09", r.returncode == 0 and vr.get("ok")
          and vr.get("stats", {}).get("evidence_rows") == 6
          and vr.get("stats", {}).get("slides") == 5,
          f"plan validation: PASS (evidence rows={vr.get('stats', {}).get('evidence_rows')}, "
          f"time={vr.get('stats', {}).get('time_estimate_min')} min)")
    check("S10", all(c["ok"] for c in vr.get("checks", [])), "plan validation: P01-P09 all pass")

    r = run("build_deck.py", "--work", work, "--output", out)
    build = load_json(work / "build_state.json", {})
    deck = out / build.get("deck_filename", "deck_final.pptx")
    cl = load_json(work / "change_log.json", {})
    check("S11", r.returncode == 0 and deck.is_file() and zipfile.is_zipfile(deck),
          f"build_deck: deck written ({deck.name}, {deck.stat().st_size if deck.is_file() else 0} B)")
    check("S12", build.get("mode") == "adapt"
          and len(cl.get("reused_slides", [])) == 3
          and len(cl.get("created_slides", [])) == 2
          and not cl.get("deleted_starting_slides"),
          f"build_deck: adapt mode reused 3 existing slides, created 2 "
          f"(reused={len(cl.get('reused_slides', []))}, created={len(cl.get('created_slides', []))})")
    prs = Presentation(str(deck))
    titles = []
    notes_ok = True
    footer_ok = True
    layouts_used = []
    for i, s in enumerate(prs.slides, 1):
        layouts_used.append(s.slide_layout.name)
        texts = [shp.text_frame.text for shp in s.shapes if shp.has_text_frame]
        titles.append(texts[0] if texts else "")
        if not (s.has_notes_slide and len(s.notes_slide.notes_text_frame.text.strip()) > 20):
            notes_ok = False
        if i >= 2 and not any(shp.name == "SourceFooter" for shp in s.shapes):
            footer_ok = False
    check("S13", len(prs.slides) == 5
          and layouts_used == ["Title Slide", "Title and Content", "Two Content",
                               "Title and Content", "Title and Content"],
          f"deck: 5 slides using template layouts {layouts_used}")
    check("S14", titles[0].startswith("Spaced Retrieval Practice")
          and titles[1] == "Research question and design"
          and titles[3] == "Limitations and uncertainty",
          "deck: slide titles updated from plan (old text replaced)")
    check("S15", notes_ok, "deck: every slide has speaker notes")
    check("S16", footer_ok, "deck: source/uncertainty footer on content slides")
    slide2_text = "\n".join(shp.text_frame.text for shp in prs.slides[1].shapes
                            if shp.has_text_frame)
    check("S17", "Does spaced retrieval improve 30-day retention" in slide2_text
          and "来源: S1 p.1" in slide2_text and "不确定:" in slide2_text,
          "deck: bullets, citation footer and uncertainty text present")

    print("[3] render + output validation + assembly")
    r = run("render_preview.py", "--work", work, "--output", out)
    rm = load_json(work / "render_manifest.json", {})
    status = rm.get("status")
    check("S18", r.returncode == 0 and status in ("rendered", "partial", "unavailable")
          and rm.get("slide_count") == 5,
          f"render_preview: status={status}, mode={rm.get('preview_mode')}, "
          f"pages={rm.get('pages')}")
    if status == "rendered":
        check("S19", Path(rm.get("pdf", "")).is_file() and rm.get("pages") == 5,
              "render: real PDF with 5 pages")
    else:
        check("S19", Path(rm.get("structural_preview", "")).is_file()
              and "slide" in Path(rm.get("structural_preview", "")).read_text(encoding="utf-8"),
              "render: honest structural HTML fallback exists (no renderer)")

    r = run("validate_deck.py", "--work", work, "--output", out)
    vr2 = load_json(work / "validation_report.json", {})
    check("S20", r.returncode == 0 and vr2.get("ok")
          and all(c["ok"] for c in vr2.get("checks", [])),
          f"output validation: PASS ({sum(1 for c in vr2.get('checks', []) if c['ok'])}/"
          f"{len(vr2.get('checks', []))} checks, {len(vr2.get('warnings', []))} warnings)")

    r = run("assemble_outputs.py", "--input", inp, "--work", work, "--output", out)
    result = load_json(out / "result.json", {})
    expected = ["result.json", "presentation_report.md", "slide_evidence_map.json",
                "slide_evidence_map.csv", "source_map.json", "template_report.json",
                "render_manifest.json", "notes.md", "speaker_notes.md", "deck_plan.json",
                "change_log.json", "validation_report.json", "run_notes.json",
                "deck_final.pptx", "preview/deck_preview.html"]
    check("S21", r.returncode == 0 and all((out / f).is_file() for f in expected),
          "assemble: all deliverables written (deck + maps + report + notes + preview)")
    keys = brief.get("output_contract_keys", [])
    check("S22", result.get("case_id") == "SYN-PPT-001"
          and all(k in result and (out / str(result[k])).is_file() for k in keys),
          f"assemble: result.json has case_id + {len(keys)} contract keys -> files")
    check("S23", result.get("deck") == "deck_final.pptx"
          and result.get("slide_count") == 5
          and result["summary"]["evidence_rows"] == 6
          and result["summary"]["exact_quotes"] == 6,
          f"assemble: summary reports 5 slides / 6 exact evidence rows "
          f"(got {result.get('summary')})")
    check("S24", result["summary"]["render_status"] == status
          and result["status"] == ("ok" if status == "rendered" else "partial"),
          f"assemble: status={result.get('status')} honest about render ({status})")
    sem = load_json(out / "slide_evidence_map.json", {})
    slide3 = next((s for s in sem.get("slides", []) if s["slide_no"] == 3), {})
    check("S25", len(slide3.get("evidence", [])) == 2
          and all(e["quote_match"] == "exact" for e in slide3["evidence"]),
          "evidence map: two-content slide has 2 exact quotes")
    tr = load_json(out / "template_report.json", {})
    tr_layouts = [l["name"] for m in tr.get("masters", []) for l in m.get("layouts", [])]
    check("S26", "Two Content" in tr_layouts and len(tr_layouts) >= 5
          and len(tr.get("used_layouts", [])) == 5,
          "template_report: masters/layouts + used layouts recorded")
    rep = (out / "presentation_report.md").read_text(encoding="utf-8")
    notes_md = (out / "notes.md").read_text(encoding="utf-8")
    check("S27", "S1 p.1" in rep and "Limitations and uncertainty" in rep
          and "30 days" in rep and "Slide 5" in notes_md,
          "report + notes: page-level evidence and limitations included")
    check("S28", (out / "source_map.json").is_file()
          and load_json(out / "source_map.json", {})["sources"][0]["slides_used"] == [2, 3, 4, 5],
          "source_map: one source used on slides 2-5")

    print("[4] negative plan/output cases")
    base = root / "base"
    shutil.copytree(work, base)

    def neg_plan(name, mutate, expect_code):
        d = root / f"neg_{name}"
        if d.exists():
            shutil.rmtree(d)
        shutil.copytree(base, d)
        plan = load_json(d / "deck_plan.json")
        mutate(d, plan)
        save_json(d / "deck_plan.json", plan)
        res = validate_plan(d)
        failed = [c["id"] for c in res["checks"] if not c["ok"] and c["severity"] == "error"]
        check(f"N-{name}", (not res["ok"]) and expect_code in failed,
              f"negative {name}: rejected by {expect_code} (failed={failed[:6]})")

    def m_count(d, p):
        p["slides"] = p["slides"][:-1]

    def m_quote(d, p):
        p["slides"][1]["evidence"][0]["quote"] = p["slides"][1]["evidence"][0]["quote"].replace(
            "18", "81")

    def m_notes(d, p):
        p["slides"][1]["notes"] = ""

    def m_unc(d, p):
        p["slides"][1]["uncertainty"] = ""

    def m_num(d, p):
        p["slides"][1]["key_numbers"].append("999")

    def m_layout(d, p):
        p["slides"][1]["layout"] = "Nonexistent Layout"

    def m_source(d, p):
        brief = load_json(d / "case_brief.json")
        brief["sources"].append({"source_id": "S2", "path": "materials/extra.txt",
                                 "kind": "text", "bytes": 1, "sha256": "x" * 64,
                                 "name": "extra.txt", "title": "extra"})
        save_json(d / "case_brief.json", brief)

    def m_no_limit(d, p):
        p["slides"][3]["role"] = "content"
        p["slides"][3]["title"] = "More results"

    def m_no_evidence(d, p):
        p["slides"][1]["evidence"] = []

    neg_plan("count", m_count, "P02")
    neg_plan("quote", m_quote, "P05")
    neg_plan("notes", m_notes, "P01")
    neg_plan("uncertainty", m_unc, "P07")
    neg_plan("number", m_num, "P06")
    neg_plan("layout", m_layout, "P09")
    neg_plan("source", m_source, "P08")
    neg_plan("nolimit", m_no_limit, "P07")
    neg_plan("noevidence", m_no_evidence, "P05")

    d = root / "neg_deck_missing"
    if d.exists():
        shutil.rmtree(d)
    shutil.copytree(base, d)
    neg_out = root / "neg_deck_missing_output"
    if neg_out.exists():
        shutil.rmtree(neg_out)
    shutil.copytree(out, neg_out)
    bs = load_json(d / "build_state.json")
    bs["deck_filename"] = "missing_final.pptx"
    save_json(d / "build_state.json", bs)
    res = validate_output(d, neg_out)
    failed = [c["id"] for c in res["checks"] if not c["ok"] and c["severity"] == "error"]
    check("N-deck", (not res["ok"]) and "P10" in failed,
          f"negative deck: rejected by P10 (failed={failed[:4]})")

    passed = sum(1 for _, ok, _ in CHECKS if ok)
    total = len(CHECKS)
    print()
    if passed == total:
        print(f"RESULT: PASS ({passed}/{total} checks)")
        return 0
    print(f"RESULT: FAIL ({passed}/{total} checks)")
    for cid, ok, msg in CHECKS:
        if not ok:
            print(f"  - {cid}: {msg}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
