#!/usr/bin/env python3
"""End-to-end self-check on the synthetic deep-research case (never a formal case).

Usage:
    python3 scripts/selfcheck.py --work work

Exercises: discovery (4 sources, 5 records, PDF generated at runtime) -> extraction ->
grep with locators -> validate_evidence (D01-D15) -> assemble -> negative cases.
Prints `RESULT: PASS (n/n checks)` on success.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
EXAMPLES = SKILL / "examples" / "synthetic_case"

from common import load_json, save_json  # noqa: E402
from validate_evidence import validate_analysis  # noqa: E402

CHECKS: list[tuple[str, bool, str]] = []


def check(cid: str, cond: bool, msg: str):
    CHECKS.append((cid, bool(cond), msg))
    print(("  PASS " if cond else "  FAIL ") + f"{cid}: {msg}")


def run(script: str, *args, expect=0, timeout: int = 120):
    env = dict(**__import__("os").environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    cmd = [sys.executable, str(HERE / script), *[str(a) for a in args]]
    res = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=timeout)
    expected = (expect,) if isinstance(expect, int) else tuple(expect)
    if res.returncode not in expected:
        print(f"  [cmd failed rc={res.returncode}] {' '.join(cmd)}")
        print(res.stdout[-2000:])
        print(res.stderr[-2000:])
    return res


def make_simple_pdf(text: str) -> bytes:
    """Build a one-page text PDF with an uncompressed content stream."""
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


def prepare_input(root: Path) -> Path:
    inp = root / "input"
    if inp.exists():
        shutil.rmtree(inp)
    inp.mkdir(parents=True)
    (inp / "sources").mkdir()
    for name in ("case.json", "task.md", "records.json"):
        shutil.copy2(EXAMPLES / name, inp / name)
    for p in sorted((EXAMPLES / "sources").iterdir()):
        if p.name == "source_d_protocol.txt":
            # the PDF is generated at runtime: no binaries in the skill package
            (inp / "sources" / "source_d_protocol.pdf").write_bytes(
                make_simple_pdf(p.read_text(encoding="utf-8")))
        else:
            shutil.copy2(p, inp / "sources" / p.name)
    return inp


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="work")
    a = ap.parse_args()
    root = Path(a.work).resolve() / "selfcheck_dr"
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    inp = prepare_input(root)
    work = root / "work"
    out = root / "output"
    work.mkdir()

    print("[1] discovery + extraction")
    r = run("probe_env.py", "--work", work)
    check("S01", r.returncode == 0, "probe_env writes env_report")
    r = run("read_case.py", "--input", inp, "--work", work)
    brief = load_json(work / "case_brief.json", {})
    check("S02", r.returncode == 0 and len(brief.get("sources", [])) == 4
          and len(brief.get("records", [])) == 5,
          f"read_case: 4 sources, 5 records (got {len(brief.get('sources', []))}, "
          f"{len(brief.get('records', []))})")
    linked = {x["record_id"]: x.get("source_id") for x in brief.get("records", [])}
    check("S03", linked.get("R1") == "S1" and linked.get("R4") == "S4"
          and linked.get("R5") == "S1",
          f"read_case: records linked to source files (R4->{linked.get('R4')})")
    check("S04", len(brief.get("criteria", {}).get("inclusion", [])) >= 3
          and len(brief.get("constraints", [])) == 3,
          "read_case: criteria + 3 proposal constraints parsed")

    r = run("extract_sources.py", "--input", inp, "--work", work)
    docs = load_json(work / "extracted" / "documents.json", [])
    by_src = {d["source_id"]: d for d in docs}
    check("S05", r.returncode == 0 and len(docs) == 4
          and all(d["blocks"] for d in docs), "extract: 4 sources with text blocks")
    s4 = by_src.get("S4", {})
    check("S06", s4.get("kind") == "pdf" and s4.get("page_count") == 1
          and len(s4.get("blocks", [])) >= 2,
          f"extract: PDF parsed via {s4.get('meta', {}).get('route')} with "
          f"{len(s4.get('blocks', []))} blocks")
    s1 = by_src.get("S1", {})
    check("S07", any("Spaced retrieval practice improved 30-day retention" in b["text"]
                     for b in s1.get("blocks", [])),
          "extract: S1 quote-bearing block present")

    print("[2] source search helper")
    r = run("grep_sources.py", "--work", work, "--query", "18 percentage points",
            "--out", work / "candidates.json")
    cands = load_json(work / "candidates.json", [])
    check("S08", r.returncode == 0 and cands and cands[0]["source_id"] == "S1"
          and "Spaced retrieval practice improved" in cands[0]["sentence"],
          "grep: finds candidate quote with locator")
    check("S09", cands and cands[0]["locator"].get("type") == "block",
          "grep: returns block locator for HTML/text sources")
    r = run("grep_sources.py", "--work", work, "--query", "no significant difference")
    check("S10", r.returncode == 0 and "S4" in r.stdout and "page 1" in r.stdout,
          "grep: PDF candidate uses page locator")

    print("[3] validate + assemble")
    shutil.copy2(EXAMPLES / "analysis.synthetic.json", work / "analysis.json")
    r = run("validate_evidence.py", "--work", work)
    vr = load_json(work / "validation_report.json", {})
    check("S11", r.returncode == 0 and vr.get("ok") and vr["stats"]["evidence"] == 5
          and vr["stats"]["included"] == 4 and vr["stats"]["excluded"] == 1,
          f"validate: PASS on synthetic analysis (stats={vr.get('stats', {}).get('included')} "
          f"included / {vr.get('stats', {}).get('excluded')} excluded)")
    check("S12", all(c["ok"] for c in vr.get("checks", [])), "validate: all D01-D15 checks pass")
    check("S13", all(m == "exact" for m in (vr.get("stats", {}).get("quote_modes") or {}).values()),
          "validate: all 5 quotes match verbatim (whitespace-normalized)")

    r = run("assemble_outputs.py", "--input", inp, "--work", work, "--output", out)
    result = load_json(out / "result.json", {})
    expected = ["result.json", "research_report.md", "subquestions.json", "search_plan.json",
                "screening_log.json", "screening_log.csv", "evidence_matrix.json",
                "evidence_matrix.csv", "claims.json", "synthesis.json", "conflicts.json",
                "gaps.json", "proposal.json", "source_inventory.json",
                "validation_report.json", "run_notes.json"]
    check("S14", r.returncode == 0 and all((out / f).is_file() for f in expected),
          "assemble: all deliverable files written")
    keys = brief.get("output_contract_keys", [])
    check("S15", result.get("case_id") == "SYN-DR-001"
          and all(k in result and (out / str(result[k])).is_file() for k in keys),
          f"assemble: result.json has case_id + {len(keys)} contract keys -> files")
    em = load_json(out / "evidence_matrix.json", {})
    check("S16", len(em.get("rows", [])) == 5
          and em["summary"]["exact_quotes"] == 5
          and em["summary"]["by_direction"]["supports"] == 5,
          "evidence_matrix: 5 rows, all exact quotes, directions summarized")
    sl = load_json(out / "screening_log.json", {})
    check("S17", sl["summary"] == {"identified": 5, "screened": 5, "included": 4,
                                   "excluded": 1, "exclusion_reasons": {"EC1": 1}},
          f"screening_log: PRISMA-like counts (got {sl.get('summary')})")
    rep = (out / "research_report.md").read_text(encoding="utf-8")
    check("S18", "Q1" in rep and "X1" in rep and "[S1 b0002]" in rep
          and "G1" in rep and "reconciled_by_scope" in rep,
          "report: includes subquestions, conflict, citation and gap")
    check("S19", "research must use existing course cohorts" in rep
          or "existing course cohorts only" in rep,
          "report: proposal constraints listed")
    check("S20", "S4" in rep and "p.1" in rep, "report: PDF page citation present")

    print("[4] negative validation cases")
    base = root / "base"
    shutil.copytree(work, base)

    def neg(name, mutate, expect_code):
        d = root / f"neg_{name}"
        if d.exists():
            shutil.rmtree(d)
        shutil.copytree(base, d)
        a = load_json(d / "analysis.json")
        mutate(d, a)
        save_json(d / "analysis.json", a)
        res = validate_analysis(d)
        failed = [c["id"] for c in res["checks"] if not c["ok"] and c["severity"] == "error"]
        check(f"N-{name}", (not res["ok"]) and expect_code in failed,
              f"negative {name}: rejected by {expect_code} (failed={failed[:6]})")

    def m_quote(d, a):
        a["evidence"][0]["quote"] = a["evidence"][0]["quote"].replace("18", "81")

    def m_source(d, a):
        a["evidence"][0]["source_id"] = "S9"

    def m_screening(d, a):
        a["screening"]["decisions"] = [x for x in a["screening"]["decisions"]
                                       if x["record_id"] != "R5"]

    def m_unused(d, a):
        recs = load_json(d / "extracted" / "records.json")
        recs.append({"record_id": "R6", "title": "Extra included record", "authors": "",
                     "year": "", "venue": "", "doi": "", "abstract": "", "raw": {},
                     "source_id": "S1", "source_hint": ""})
        save_json(d / "extracted" / "records.json", recs)
        a["screening"]["decisions"].append(
            {"record_id": "R6", "decision": "include", "criterion": "IC1",
             "reason": "extra record included but never cited", "stage": "full_text"})

    def m_conflict(d, a):
        a["conflicts"][0]["positions"] = a["conflicts"][0]["positions"][:1]

    def m_claim(d, a):
        a["claims"][0]["evidence_ids"] = []

    def m_proposal(d, a):
        a["proposal"]["constraints"][0]["respected"] = False

    def m_gap(d, a):
        a["gaps"][0]["type"] = "unsupported_claim"

    def m_rq(d, a):
        a["research_question"] = "A different question that was not in case.json"

    neg("quote", m_quote, "D05")
    neg("source", m_source, "D05")
    neg("screening", m_screening, "D04")
    neg("unused", m_unused, "D12")
    neg("conflict", m_conflict, "D08")
    neg("claim", m_claim, "D07")
    neg("proposal", m_proposal, "D11")
    neg("gap", m_gap, "D10")
    neg("rq", m_rq, "D14")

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
