#!/usr/bin/env python3
"""End-to-end self-check on a synthetic (self-authored) case.

Tests: discovery, TXT/DOCX/PDF(plain + Flate)/inline-JSON extraction, signal
scanning, findings validation (positive + negative), output assembly and gate.
No hidden case data is used; all content is fictional.

Usage: python3 scripts/selfcheck.py --work /app/work
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import zipfile
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from auditlib import read_json, write_json  # noqa: E402

SYNTH_PAPER = """Abstract

Chronic sleep restriction is common among working adults and has been linked to metabolic risk. In this cross-sectional survey of 412 adults, short sleepers had higher fasting glucose (mean 6.8 mmol/L) than long sleepers (5.9 mmol/L). We found that short sleep causes impaired glucose tolerance, and 63% of short sleepers reported daytime dysfunction. We conclude that sleep deprivation causes metabolic dysfunction.

Introduction

Sleep loss is highly prevalent in modern society. Several studies have reported associations between short sleep duration and cardiometabolic outcomes [1-3]. However, evidence on the direction of this relationship remains limited. In this study, we aimed to investigate whether sleep duration predicts incident diabetes over five years.

Methods

We conducted a cross-sectional survey of 412 adults aged 18 to 65 years at a single centre. Sleep duration was self-reported with a validated questionnaire. Fasting glucose was measured once in the morning. Associations between sleep duration and fasting glucose were tested with linear regression adjusted for age and sex. Participants were not randomised to any exposure.

Results

Of the 412 participants, 201 reported short sleep of less than 6 hours. Short sleepers had higher fasting glucose than long sleepers (6.8 vs 5.9 mmol/L; p = 0.03). The association remained after adjustment for age and sex (p = 0.04). Among short sleepers, 58% reported daytime sleepiness. Sleep duration was significantly associated with fasting glucose in the fully adjusted model (p = 0.11). In a sensitivity analysis excluding participants with diabetes, the estimate was similar.

Discussion

Our findings demonstrate that short sleep causes impaired glucose tolerance. Because sleep is modifiable, interventions to extend sleep will prevent diabetes. This is consistent with previous reports [7], which found similar associations. The strengths of this study include a large sample and objective measures of sleep. We did not examine incident diabetes, which is a limitation.

Conclusion

Sleep restriction leads to metabolic dysfunction and should be treated as a public health priority.

References

[1] Smith J, Brown K. Sleep duration and glucose metabolism. J Sleep Res. 2018;27:1-10.
[2] Lee H, Kim S. Short sleep and cardiometabolic risk. Sleep Med Rev. 2019;45:12-24.
[3] Garcia M, Lopez R. Self-reported sleep in population surveys. Am J Epidemiol. 2020;189:200-210.
[4] Wang Y, Chen X. Daytime sleepiness in shift workers. Sleep. 2017;40:1-8.
[5] Patel N, Rao S. Fasting glucose measurement variability. Clin Chem. 2016;62:88-97.
[6] Davis P, Evans T. Cross-sectional design in metabolic epidemiology. Int J Epidemiol. 2015;44:55-66.
"""

DEFECT_SENTENCES = {
    "causal": "Our findings demonstrate that short sleep causes impaired glucose tolerance.",
    "abstract_num": "We found that short sleep causes impaired glucose tolerance, and 63% of short sleepers reported daytime dysfunction.",
    "promise": "In this study, we aimed to investigate whether sleep duration predicts incident diabetes over five years.",
    "citation": "This is consistent with previous reports [7], which found similar associations.",
    "stats_p": "Short sleepers had higher fasting glucose than long sleepers (6.8 vs 5.9 mmol/L; p = 0.03).",
    "stats_sig": "Sleep duration was significantly associated with fasting glucose in the fully adjusted model (p = 0.11).",
    "method": "The strengths of this study include a large sample and objective measures of sleep.",
    "norm": "We did not examine incident diabetes, which is a limitation.",
}


# --------------------------------------------------------------------------- #
# synthetic PDF writer (Helvetica, optional FlateDecode)
# --------------------------------------------------------------------------- #

def _pdf_escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def write_simple_pdf(path: Path, text: str, compress: bool = False):
    lines = []
    for para in text.splitlines():
        para = para.strip()
        if not para:
            lines.append("")
            continue
        words = para.split(" ")
        cur = ""
        for w in words:
            if len(cur) + len(w) + 1 > 92:
                lines.append(cur)
                cur = w
            else:
                cur = (cur + " " + w).strip()
        if cur:
            lines.append(cur)
    content_ops = ["BT", "/F1 10 Tf", "14 TL", "50 760 Td"]
    for ln in lines:
        content_ops.append(f"({_pdf_escape(ln)}) Tj T*")
    content_ops.append("ET")
    content = "\n".join(content_ops).encode("latin-1")
    if compress:
        content = zlib.compress(content)
        filt = "/Filter /FlateDecode "
    else:
        filt = ""
    objs = []
    objs.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objs.append(b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>")
    objs.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>")
    objs.append(f"<< {filt}/Length {len(content)} >>\nstream\n".encode("latin-1") + content + b"\nendstream")
    objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for i, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n".encode()
    out += b"0000000000 65535 f \n"
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    path.write_bytes(bytes(out))


def write_docx(path: Path, text: str):
    ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    paras = []
    for line in text.splitlines():
        s = line.strip()
        if not s:
            continue
        style = ""
        low = s.lower()
        if low in ("abstract", "introduction", "methods", "results", "discussion", "references", "conclusion"):
            style = '<w:pPr><w:pStyle w:val="Heading1"/></w:pPr>'
        paras.append(f"<w:p>{style}<w:r><w:t xml:space=\"preserve\">{_xml_escape(s)}</w:t></w:r></w:p>")
    doc = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           f'<w:document xmlns:w="{ns}"><w:body>' + "".join(paras) + "</w:body></w:document>")
    ct = ('<?xml version="1.0" encoding="UTF-8"?>'
          '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
          '</Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
            '</Relationships>')
    with zipfile.ZipFile(str(path), "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ct)
        z.writestr("_rels/.rels", rels)
        z.writestr("word/document.xml", doc)


def _xml_escape(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# --------------------------------------------------------------------------- #

def run(cmd, cwd=None):
    proc = subprocess.run([sys.executable] + cmd, cwd=str(cwd) if cwd else None,
                          capture_output=True, text=True)
    return proc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    base = Path(args.work) / "_selfcheck"
    if base.exists():
        shutil.rmtree(base)
    base.mkdir(parents=True)
    failures = []
    checks = 0

    def check(cond, msg):
        nonlocal checks
        checks += 1
        if not cond:
            failures.append(msg)
            print("FAIL:", msg)
        else:
            print("ok:", msg)

    # ---------------- case A: txt ------------------------------------------ #
    caseA = base / "caseA"
    caseA.mkdir()
    (caseA / "paper.txt").write_text(SYNTH_PAPER, encoding="utf-8")
    contract = {"review_report": "review_report.md", "findings": "findings.json",
                "evidence": "evidence.json", "checklist": "checklist.json"}
    write_json(caseA / "case.json", {"case_id": "SELF-01", "material": "paper.txt",
                                     "output_contract": contract})
    (caseA / "task.md").write_text("Audit the manuscript and write review findings.\n", encoding="utf-8")
    wA = base / "workA"
    p = run([str(HERE / "discover_input.py"), "--input", str(caseA), "--work", str(wA)])
    check(p.returncode == 0, "discover_input runs on txt case")
    man = read_json(wA / "input_manifest.json", {})
    check(man.get("case_id") == "SELF-01", "case_id discovered")
    check(man.get("output_contract", {}).get("findings", {}).get("filename") == "findings.json",
          "output_contract mapped")
    p = run([str(HERE / "extract_paper.py"), "--input", str(caseA), "--work", str(wA)])
    check(p.returncode == 0 and "PARSE_STATUS: ok" in p.stdout, "txt extraction ok")
    paper = read_json(wA / "paper.json", {})
    check(len(paper.get("blocks", [])) >= 8, "txt blocks extracted")
    check(len(paper.get("references", [])) == 6, "6 references parsed from txt")
    secs = " ".join(paper.get("section_names") or []).lower()
    check(all(k in secs for k in ("abstract", "introduction", "methods", "results", "discussion", "references")),
          "txt sections detected")
    p = run([str(HERE / "scan_signals.py"), "--work", str(wA)])
    check(p.returncode == 0, "scan_signals runs")
    cands = read_json(wA / "candidates.json", [])
    cand_checks = {c["check"] for c in cands}
    check("causal_from_design" in cand_checks, "candidate: causal language vs cross-sectional design")
    check("promise_delivery" in cand_checks, "candidate: intro promise not delivered")
    check("citation_reference_list" in cand_checks, "candidate: [7] missing from references")
    check("abstract_number" in cand_checks, "candidate: abstract number 63 missing in body")
    check("stats_wording" in cand_checks, "candidate: 'significant' with p = 0.11")

    # ---------------- findings (simulated agent output) -------------------- #
    sents = read_json(wA / "sentences.json", [])
    by_text = {}
    for s in sents:
        by_text[s["text"]] = s

    def loc_for(sub):
        for s in sents:
            if sub in s["text"]:
                return {"block_id": s["block_id"], "section": s["section"], "page": s["page"],
                        "sentence_index": s["index"], "sentence_id": s["sid"]}
        raise AssertionError(f"sentence not found: {sub}")

    def quote_for(sub):
        for s in sents:
            if sub in s["text"]:
                return s["text"]
        raise AssertionError(f"quote not found: {sub}")

    findings = [
        {"id": "F1", "category": "argument", "type": "error", "severity": "critical",
         "title": "Causal conclusion from a cross-sectional survey",
         "quote": quote_for("Our findings demonstrate that short sleep causes impaired glucose tolerance."),
         "locator": loc_for("Our findings demonstrate"),
         "why": "Methods report a cross-sectional survey with no randomisation or intervention, yet Discussion states that short sleep causes impaired glucose tolerance.",
         "evidence": {"kind": "design", "detail": "Methods: cross-sectional survey of 412 adults; not randomised."},
         "severity_basis": {"affects_main_conclusion": True, "fixable_without_new_experiment": True,
                            "affects_reproducibility": False,
                            "text": "The main causal conclusion is not supported by the design."},
         "suggestion": "Replace 'causes' with 'is associated with' and state explicitly in the Discussion that the cross-sectional design cannot establish causality.",
         "confidence": "high", "status": "open"},
        {"id": "F2", "category": "consistency", "type": "insufficient_evidence", "severity": "major",
         "title": "Abstract reports 63% not present in the Results",
         "quote": quote_for("63% of short sleepers reported daytime dysfunction"),
         "locator": loc_for("63% of short sleepers"),
         "why": "The Abstract reports 63%, while Results state that 58% of short sleepers reported daytime sleepiness; the value 63% appears nowhere else in the text.",
         "evidence": {"kind": "text", "detail": "Results: 'Among short sleepers, 58% reported daytime sleepiness.'"},
         "severity_basis": {"affects_main_conclusion": False, "fixable_without_new_experiment": True,
                            "affects_reproducibility": True, "text": "Abstract-body numeric inconsistency."},
         "suggestion": "Change the Abstract value 63% to 58% to match the Results, or report the source of 63% in the Results and a table.",
         "confidence": "high", "status": "open"},
        {"id": "F3", "category": "consistency", "type": "insufficient_evidence", "severity": "major",
         "title": "Promised incident-diabetes analysis is not delivered",
         "quote": quote_for("we aimed to investigate whether sleep duration predicts incident diabetes over five years"),
         "locator": loc_for("incident diabetes over five years"),
         "why": "The Introduction promises a five-year incident diabetes analysis, but Methods and Results contain only a cross-sectional fasting-glucose analysis and no incident-diabetes outcome.",
         "evidence": {"kind": "missing", "detail": "No incident diabetes, follow-up, or five-year outcome appears in Methods or Results."},
         "severity_basis": {"affects_main_conclusion": True, "fixable_without_new_experiment": True,
                            "affects_reproducibility": False, "text": "Stated aim differs from delivered analysis."},
         "suggestion": "Either add the five-year incident diabetes analysis to Methods and Results, or rewrite the aim to the cross-sectional association actually tested and remove 'predicts incident diabetes over five years'.",
         "confidence": "high", "status": "open"},
        {"id": "F4", "category": "citation", "type": "error", "severity": "major",
         "title": "Citation [7] has no reference entry",
         "quote": quote_for("previous reports [7]"),
         "locator": loc_for("previous reports [7]"),
         "why": "The reference list contains entries [1]-[6]; there is no entry [7], so the claim cannot be traced to a source.",
         "evidence": {"kind": "text", "detail": "References section ends at [6]."},
         "severity_basis": {"affects_main_conclusion": False, "fixable_without_new_experiment": True,
                            "affects_reproducibility": True, "text": "Unsupported citation."},
         "suggestion": "Add the missing reference entry for [7] or renumber the citation to an existing entry that supports the statement about previous reports.",
         "confidence": "high", "status": "open"},
        {"id": "F5", "category": "statistics", "type": "insufficient_evidence", "severity": "major",
         "title": "p-value reported without test name, statistic, or n",
         "quote": quote_for("6.8 vs 5.9 mmol/L; p = 0.03"),
         "locator": loc_for("6.8 vs 5.9 mmol/L; p = 0.03"),
         "why": "The comparison gives a p-value but no test name, test statistic, degrees of freedom, group sizes, or confidence interval; the analysis cannot be reproduced from the text.",
         "evidence": {"kind": "missing", "detail": "No t/F statistic or 95% CI reported in Results."},
         "severity_basis": {"affects_main_conclusion": False, "fixable_without_new_experiment": True,
                            "affects_reproducibility": True, "text": "Reproducibility gap."},
         "suggestion": "Report the test used, the test statistic with df, group sizes for short and long sleepers, and 95% CI for the difference alongside p = 0.03.",
         "confidence": "high", "status": "open"},
        {"id": "F6", "category": "statistics", "type": "error", "severity": "major",
         "title": "'Significantly associated' with p = 0.11",
         "quote": quote_for("significantly associated with fasting glucose in the fully adjusted model (p = 0.11)"),
         "locator": loc_for("significantly associated with fasting glucose"),
         "why": "The Results label the association 'significant' but report p = 0.11, which exceeds the 0.05 threshold; the wording contradicts the reported p-value.",
         "evidence": {"kind": "text", "detail": "Same sentence: p = 0.11."},
         "severity_basis": {"affects_main_conclusion": False, "fixable_without_new_experiment": True,
                            "affects_reproducibility": False, "text": "Wording contradicts its own statistic."},
         "suggestion": "Change 'was significantly associated' to 'was not significantly associated' and report the p = 0.11 and 95% CI for that fully adjusted model.",
         "confidence": "high", "status": "open"},
        {"id": "F7", "category": "method", "type": "error", "severity": "major",
         "title": "Discussion claims objective sleep measures but Methods used self-report",
         "quote": quote_for("objective measures of sleep"),
         "locator": loc_for("objective measures of sleep"),
         "why": "Methods state that sleep duration was self-reported with a questionnaire, while the Discussion lists objective measures of sleep as a strength.",
         "evidence": {"kind": "text", "detail": "Methods: 'Sleep duration was self-reported with a validated questionnaire.'"},
         "severity_basis": {"affects_main_conclusion": False, "fixable_without_new_experiment": True,
                            "affects_reproducibility": True, "text": "Methods and Discussion contradict each other."},
         "suggestion": "Remove 'objective measures of sleep' from the strengths sentence or replace it with a statement that sleep was self-reported and note this as a measurement limitation.",
         "confidence": "high", "status": "open"},
        {"id": "F8", "category": "norms", "type": "norm", "severity": "minor",
         "title": "No limitations section and no data availability statement",
         "quote": quote_for("We did not examine incident diabetes, which is a limitation."),
         "locator": loc_for("We did not examine incident diabetes"),
         "why": "Limitations are mentioned only in one sentence in the Discussion; the manuscript has no Limitations heading, no data availability statement, and no conflict-of-interest statement.",
         "evidence": {"kind": "missing", "detail": "No 'Limitations', 'Data Availability', or 'Conflict of Interest' section detected."},
         "severity_basis": {"affects_main_conclusion": False, "fixable_without_new_experiment": True,
                            "affects_reproducibility": False, "text": "Reporting-norm gap."},
         "suggestion": "Add a Limitations subsection that lists the cross-sectional design, self-reported sleep, and single-centre sampling, plus data availability and conflict-of-interest statements.",
         "confidence": "high", "status": "open"},
    ]
    write_json(wA / "findings.json", {"findings": findings})
    write_json(wA / "checklist.json", {"checks": [
        {"category": c, "status": "issues_found" if any(f["category"] == c for f in findings) else "checked_no_issue",
         "method": "full-text reading + signal scan"} for c in
        ["fact", "citation", "method", "statistics", "argument", "norms", "consistency"]]})
    p = run([str(HERE / "validate_findings.py"), "--work", str(wA)])
    check(p.returncode == 0 and "RESULT: PASS" in p.stdout, "validate_findings passes on valid findings")
    oA = base / "outA"
    p = run([str(HERE / "assemble_outputs.py"), "--input", str(caseA), "--work", str(wA), "--output", str(oA)])
    check(p.returncode == 0 and "RESULT: PASS" in p.stdout, "assemble_outputs gate passes")
    res = read_json(oA / "result.json", {})
    check(res.get("case_id") == "SELF-01", "result.json has case_id")
    check(all(k in res for k in contract), "result.json carries every output_contract field")
    check((oA / "review_report.md").exists() and "63%" in (oA / "review_report.md").read_text(encoding="utf-8"),
          "review_report.md contains the findings")
    check(len(res.get("finding_items", [])) == 8, "result.json embeds 8 findings")
    check(all((oA / f).exists() for f in ("review_report.md", "findings.json", "evidence.json", "checklist.json")),
          "all contract files exist")

    # ---------------- negative validation ----------------------------------- #
    wNeg = base / "workNeg"
    shutil.copytree(wA, wNeg)
    bad = read_json(wNeg / "findings.validated.json", {})
    bad["findings"][0]["quote"] = "This sentence was never written in the manuscript at all."
    bad["findings"][1]["suggestion"] = "加强逻辑"
    bad["findings"][2]["category"] = "argument"
    bad["findings"][2]["locator"]["block_id"] = "b9999"
    write_json(wNeg / "findings.json", {"findings": bad["findings"]})
    p = run([str(HERE / "validate_findings.py"), "--work", str(wNeg)])
    check(p.returncode == 1 and "RESULT: FAIL" in p.stdout, "validate_findings rejects fake quote/bad locator/generic suggestion")
    check("quote is not verbatim" in p.stdout, "fake quote detected")
    check("too generic" in p.stdout, "generic suggestion detected")
    check("does not exist" in p.stdout, "bad block locator detected")

    # ---------------- formats ------------------------------------------------ #
    caseB = base / "caseB"  # docx
    caseB.mkdir()
    write_docx(caseB / "manuscript.docx", SYNTH_PAPER)
    write_json(caseB / "case.json", {"case_id": "SELF-DOCX", "output_contract": contract})
    wB = base / "workB"
    p = run([str(HERE / "extract_paper.py"), "--input", str(caseB), "--work", str(wB)])
    paB = read_json(wB / "paper.json", {})
    check(p.returncode == 0 and paB.get("parse_status") == "ok" and "cross-sectional" in (wB / "paper.txt").read_text(),
          "docx extraction ok")
    check(any("Abstract" in s for s in paB.get("section_names", [])), "docx headings detected")

    caseC = base / "caseC"  # plain PDF
    caseC.mkdir()
    write_simple_pdf(caseC / "paper.pdf", SYNTH_PAPER, compress=False)
    write_json(caseC / "case.json", {"case_id": "SELF-PDF", "output_contract": contract})
    wC = base / "workC"
    p = run([str(HERE / "extract_paper.py"), "--input", str(caseC), "--work", str(wC)])
    paC = read_json(wC / "paper.json", {})
    check(p.returncode == 0 and paC.get("parse_status") == "ok", "plain PDF extraction ok")
    check("cross-sectional survey of 412 adults" in (wC / "paper.txt").read_text(), "plain PDF text correct")

    caseD = base / "caseD"  # Flate PDF
    caseD.mkdir()
    write_simple_pdf(caseD / "paper.pdf", SYNTH_PAPER, compress=True)
    write_json(caseD / "case.json", {"case_id": "SELF-PDFZ", "output_contract": contract})
    wD = base / "workD"
    p = run([str(HERE / "extract_paper.py"), "--input", str(caseD), "--work", str(wD)])
    paD = read_json(wD / "paper.json", {})
    check(p.returncode == 0 and paD.get("parse_status") == "ok", "FlateDecode PDF extraction ok")
    check("cross-sectional" in (wD / "paper.txt").read_text(), "Flate PDF text correct")

    caseE = base / "caseE"  # inline text in case.json
    caseE.mkdir()
    write_json(caseE / "case.json", {"case_id": "SELF-INLINE", "manuscript": SYNTH_PAPER,
                                     "output_contract": contract})
    wE = base / "workE"
    p = run([str(HERE / "extract_paper.py"), "--input", str(caseE), "--work", str(wE)])
    paE = read_json(wE / "paper.json", {})
    check(p.returncode == 0 and paE.get("parse_status") == "ok", "inline case.json text extraction ok")
    check(paE.get("source", {}).get("kind") == "inline-json", "inline source recorded")

    caseF = base / "caseF"  # PDF with no text
    caseF.mkdir()
    write_simple_pdf(caseF / "paper.pdf", "", compress=False)
    write_json(caseF / "case.json", {"case_id": "SELF-EMPTY", "output_contract": contract})
    wF = base / "workF"
    p = run([str(HERE / "extract_paper.py"), "--input", str(caseF), "--work", str(wF)])
    paF = read_json(wF / "paper.json", {})
    check(p.returncode in (2, 3) and paF.get("parse_status") in ("failed", "empty", "empty_or_scanned"),
          "empty PDF is flagged, not silently reviewed")

    # ---------------- missing manuscript -> failed package ----------------- #
    caseG = base / "caseG"
    caseG.mkdir()
    write_json(caseG / "case.json", {"case_id": "SELF-MISSING", "output_contract": contract})
    wG = base / "workG"
    run([str(HERE / "discover_input.py"), "--input", str(caseG), "--work", str(wG)])
    run([str(HERE / "extract_paper.py"), "--input", str(caseG), "--work", str(wG)])
    oG = base / "outG"
    p = run([str(HERE / "assemble_outputs.py"), "--input", str(caseG), "--work", str(wG), "--output", str(oG)])
    resG = read_json(oG / "result.json", {})
    check(resG.get("status") == "failed", "missing manuscript yields status=failed")
    check(resG.get("case_id") == "SELF-MISSING" and (oG / "review_report.md").exists(),
          "failed run still writes an honest package (result.json + report)")
    check("未检查项" in (oG / "review_report.md").read_text(encoding="utf-8"),
          "failed run report lists unchecked items instead of claiming a review")

    print(f"RESULT: {'PASS' if not failures else 'FAIL'} ({checks - len(failures)}/{checks} checks)")
    if failures:
        for f in failures:
            print(" -", f)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
