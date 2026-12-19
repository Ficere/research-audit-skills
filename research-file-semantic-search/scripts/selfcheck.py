#!/usr/bin/env python3
"""End-to-end self-check on a synthetic multi-format library (self-authored, fictional).

Covers: discovery, extraction (MD/CSV/JSON/TXT/PDF/DOCX/XLSX/PPTX), permission/mode handling,
exact duplicate + alias + version chain, lexical+concept search with hard filters, OCR sidecar
recovery, answer-plan claims, evidence verification (positive + negative), final assembly + gate.

Usage: python3 scripts/selfcheck.py [--work /tmp/selfcheck-139745c7]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import textwrap
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
WORK_DEFAULT = "/tmp/selfcheck-139745c7"
CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append((name, bool(ok), detail))
    print(("PASS  " if ok else "FAIL  ") + name + ((" :: " + str(detail)) if detail else ""))
    return bool(ok)


def run(args, ok_codes=(0,), expect_fail=False):
    p = subprocess.run([sys.executable] + args, capture_output=True, text=True)
    if expect_fail:
        return p
    if p.returncode not in ok_codes:
        print("CMD FAILED:", " ".join(args))
        print(p.stdout[-3000:])
        print(p.stderr[-3000:])
        raise SystemExit("command failed")
    return p


def pdf_escape(s):
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def make_pdf(path, pages, annots=None, title="", author=""):
    annots = annots or []
    objects = []

    def add(body):
        objects.append(body)
        return len(objects)

    catalog_id = add(b"")
    pages_id = add(b"")
    font_id = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    info_id = add(("<< /Title (%s) /Author (%s) >>" % (pdf_escape(title), pdf_escape(author))).encode("latin-1"))
    page_ids, annot_ids = [], []
    for i, lines in enumerate(pages):
        ops = ["BT /F1 12 Tf 72 720 Td"]
        if lines:
            for j, ln in enumerate(lines):
                if j > 0:
                    ops.append("0 -18 Td")
                ops.append("(%s) Tj" % pdf_escape(ln))
        ops.append("ET")
        stream = "\n".join(ops).encode("latin-1")
        content_id = add(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
        pid = add(b"")
        page_ids.append(pid)
        for a in annots:
            if a.get("page", 1) != i + 1:
                continue
            r = a["rect"]
            q = a.get("quad", [r[0], r[3], r[2], r[3], r[0], r[1], r[2], r[1]])
            body = ("<< /Type /Annot /Subtype /%s /Rect [%s] /QuadPoints [%s] /C [%s] /T (%s) /Contents (%s) /M (D:20260101000000Z) >>" % (
                a.get("subtype", "Highlight"), " ".join(map(str, r)), " ".join(map(str, q)),
                " ".join(map(str, a.get("color", [1, 1, 0]))), pdf_escape(a.get("author", "Reader")),
                pdf_escape(a.get("contents", ""))))
            annot_ids.append(add(body.encode("latin-1")))
    objects[catalog_id - 1] = ("<< /Type /Catalog /Pages %d 0 R >>" % pages_id).encode()
    kids = " ".join("%d 0 R" % p for p in page_ids)
    objects[pages_id - 1] = ("<< /Type /Pages /Kids [%s] /Count %d >>" % (kids, len(page_ids))).encode()
    ai = 0
    for i in range(len(pages)):
        pid = page_ids[i]
        page_annots = []
        for a in annots:
            if a.get("page", 1) == i + 1:
                page_annots.append(annot_ids[ai]); ai += 1
        ann = (" /Annots [%s]" % " ".join("%d 0 R" % x for x in page_annots)) if page_annots else ""
        objects[pid - 1] = ("<< /Type /Page /Parent %d 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 %d 0 R >> >> /Contents %d 0 R%s >>" % (
            pages_id, font_id, pid - 1, ann)).encode()
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for n, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += ("%d 0 obj\n" % n).encode() + body + b"\nendobj\n"
    xref = len(out)
    out += ("xref\n0 %d\n" % (len(objects) + 1)).encode()
    out += b"0000000000 65535 f \n"
    for off in offsets[1:]:
        out += ("%010d 00000 n \n" % off).encode()
    out += ("trailer\n<< /Size %d /Root %d 0 R /Info %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1, catalog_id, info_id, xref)).encode()
    Path(path).write_bytes(out)


def make_docx(path, title, paragraphs, table):
    W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    body = []
    for i, p in enumerate(paragraphs):
        style = '<w:pPr><w:pStyle w:val="Heading1"/></w:pPr>' if p.startswith("#") else ""
        txt = p.lstrip("#").strip()
        body.append("<w:p>%s<w:r><w:t>%s</w:t></w:r></w:p>" % (style, txt))
    if table:
        rows = []
        for row in table:
            cells = "".join("<w:tc><w:p><w:r><w:t>%s</w:t></w:r></w:p></w:tc>" % c for c in row)
            rows.append("<w:tr>%s</w:tr>" % cells)
        body.append("<w:tbl>%s</w:tbl>" % "".join(rows))
    doc = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
           '<w:document %s><w:body>%s</w:body></w:document>' % (W, "".join(body)))
    core = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>%s</dc:title><dc:creator>B. Writer</dc:creator>'
            '</cp:coreProperties>' % title)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("word/document.xml", doc)
        zf.writestr("docProps/core.xml", core)


def make_xlsx(path, sheet_name, rows):
    S = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    R = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    wb = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<workbook %s %s><sheets>'
          '<sheet name="%s" sheetId="1" r:id="rId1"/></sheets></workbook>' % (S, R, sheet_name))
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="worksheet" Target="worksheets/sheet1.xml"/></Relationships>')
    sr = []
    for r in rows:
        cells = []
        for j, v in enumerate(r):
            col = chr(65 + j)
            if isinstance(v, str):
                cells.append('<c r="%s%d" t="inlineStr"><is><t>%s</t></is></c>' % (col, sr.count("row") + 1, v))
            else:
                cells.append('<c r="%s%d"><v>%s</v></c>' % (col, sr.count("row") + 1, v))
        sr.append('<row r="%d">%s</row>' % (sr.count("row") + 1, "".join(cells)))
    sheet = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<worksheet %s><sheetData>%s</sheetData></worksheet>'
             % (S, "".join(sr)))
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("xl/workbook.xml", wb)
        zf.writestr("xl/_rels/workbook.xml.rels", rels)
        zf.writestr("xl/worksheets/sheet1.xml", sheet)


def make_pptx(path, slides):
    P = 'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"'
    A = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for i, (title, bullets) in enumerate(slides, start=1):
            body = []
            for b in bullets:
                body.append('<a:p><a:r><a:t>%s</a:t></a:r></a:p>' % b)
            xml = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<p:sld %s %s><p:cSld><p:spTree>'
                   '<p:sp><p:nvSpPr><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr><p:txBody><a:p><a:r><a:t>%s</a:t></a:r></a:p></p:txBody></p:sp>'
                   '<p:sp><p:nvSpPr><p:nvPr/></p:nvSpPr><p:txBody>%s</p:txBody></p:sp>'
                   '</p:spTree></p:cSld></p:sld>' % (P, A, title, "".join(body)))
            zf.writestr("ppt/slides/slide%d.xml" % i, xml)


def find_hit(results, qid, needle):
    for r in results.get("questions", []):
        if r["id"] != qid:
            continue
        for h in r.get("hits", []):
            if needle.lower() in (h.get("quote") or "").lower():
                return h
    return None


def write_case(inp):
    lib = inp / "library"
    lib.mkdir(parents=True, exist_ok=True)
    (lib / "projectA_2023_batch2_v2_buffer_recipe.md").write_text(textwrap.dedent("""\
        ---
        title: Buffer Recipe Notes
        project: PRJ-A
        year: 2023
        batch: B2
        version: "2"
        doc_type: notes
        ---
        # Buffer Recipe

        ## Materials

        Tris base 10 mM and NaCl 150 mM were dissolved in deionized water.

        ## Procedure

        Adjust pH to 7.5 with HCl and store at 4 C.

        ## Notes

        The recipe supersedes the 2022 version.
        """), encoding="utf-8")
    (lib / "projectA_2022_batch1_v1_buffer_recipe.md").write_text(textwrap.dedent("""\
        ---
        title: Buffer Recipe Notes
        project: PRJ-A
        year: 2022
        batch: B1
        version: "1"
        doc_type: notes
        ---
        # Buffer Recipe (old)

        ## Materials

        HEPES 20 mM and KCl 100 mM were used in the earlier buffer recipe.

        ## Procedure

        Adjust pH to 7.0 with NaOH.
        """), encoding="utf-8")
    shutil.copy(lib / "projectA_2023_batch2_v2_buffer_recipe.md", lib / "buffer_recipe_copy.md")
    (lib / "sample_manifest.csv").write_text("sample_id,buffer,ph,project,batch\nS1,Tris 10 mM,7.5,PRJ-A,B2\nS2,HEPES 20 mM,7.2,PRJ-A,B2\n", encoding="utf-8")
    (lib / "cell_culture_log.json").write_text(json.dumps({
        "title": "Cell culture log", "project": "PRJ-B", "year": 2022,
        "runs": [{"run": 1, "medium": "DMEM", "note": "cells grew well"},
                 {"run": 2, "medium": "RPMI", "note": "no contamination"}]}, ensure_ascii=False, indent=1), encoding="utf-8")
    (lib / "restricted_protocol.md").write_text(textwrap.dedent("""\
        # Restricted Protocol

        The restricted protocol uses a 30 minute incubation at 37 C with compound X.
        """), encoding="utf-8")
    (lib / "experiment_notes.txt").write_text(textwrap.dedent("""\
        Experiment notes

        Methods
        Samples were centrifuged at 1200 g for 10 minutes.

        Results
        The recovery rate was 92 percent in the pilot run.
        """), encoding="utf-8")
    make_docx(lib / "treatment_protocol.docx", "Treatment Protocol", [
        "# Treatment Protocol",
        "Cells were treated with 5 mM metformin for 24 h at 37 C.",
        "Control cells received vehicle only."], [["Reagent", "Concentration"], ["Metformin", "5 mM"]])
    make_xlsx(lib / "plate_reader_results.xlsx", "Readout",
              [["sample", "plate", "signal"], ["A1", "P1", 12.5], ["A2", "P2", 18.2]])
    make_pptx(lib / "conference_slides.pptx", [("Plate Reader Validation", ["Signal increased with concentration in all plates."])])
    make_pdf(lib / "projectA_2023_manuscript_v1.pdf",
             [["Buffer recipe for the assay is 10 mM Tris pH 7.5.", "The sample was stored at 4 C overnight."],
              ["Another protocol uses 20 mM HEPES."]], title="Assay Manuscript", author="A. Author")
    make_pdf(lib / "projectA_2023_scan_appendix.pdf", [[]], title="Scanned Appendix")
    make_pdf(lib / "mode_denied_protocol.pdf", [["This file should not be readable."]], title="Denied")
    os.chmod(lib / "mode_denied_protocol.pdf", 0)
    case = {
        "case_id": "SELF-139745c7",
        "output_contract": {"answers": "answers.json", "report": "search_report.md",
                            "library_index": "library_index.json", "evidence": "evidence.json",
                            "issues": "issues.json", "operations_log": "operations_log.json"},
        "documents": [
            {"path": "library/projectA_2023_manuscript_v1.pdf", "project": "PRJ-A", "year": 2023, "batch": "B2",
             "version": "1", "doc_type": "manuscript", "authors": ["A. Author"]},
            {"path": "library/projectA_2022_batch1_v1_buffer_recipe.md", "project": "PRJ-A", "year": 2022,
             "batch": "B1", "version": "1", "doc_type": "notes"},
            {"path": "library/projectA_2023_batch2_v2_buffer_recipe.md", "project": "PRJ-A", "year": 2023,
             "batch": "B2", "version": "2", "doc_type": "notes"},
            {"path": "library/buffer_recipe_copy.md", "project": "PRJ-A", "year": 2023, "batch": "B2",
             "version": "2", "doc_type": "notes"},
            {"path": "library/sample_manifest.csv", "project": "PRJ-A", "year": 2023, "batch": "B2", "doc_type": "dataset"},
            {"path": "library/cell_culture_log.json", "project": "PRJ-B", "year": 2022, "doc_type": "log"},
            {"path": "library/restricted_protocol.md", "project": "PRJ-A", "year": 2023, "doc_type": "protocol",
             "permission": "restricted"},
            {"path": "library/treatment_protocol.docx", "project": "PRJ-A", "year": 2023, "batch": "B2",
             "doc_type": "protocol", "authors": ["B. Writer"], "version": "1"},
            {"path": "library/plate_reader_results.xlsx", "project": "PRJ-A", "year": 2023, "batch": "B2",
             "doc_type": "dataset", "version": "1"},
            {"path": "library/conference_slides.pptx", "project": "PRJ-B", "year": 2023, "doc_type": "slides",
             "version": "1"},
            {"path": "library/projectA_2023_scan_appendix.pdf", "project": "PRJ-A", "year": 2023,
             "doc_type": "appendix", "version": "1"},
            {"path": "library/mode_denied_protocol.pdf", "project": "PRJ-A", "year": 2023, "doc_type": "protocol"},
        ],
        "questions": [
            {"id": "Q1", "question": "Which buffer recipe was used for the assay and where is the pH adjustment described?",
             "filters": {"project": "PRJ-A"}},
            {"id": "Q2", "question": "What medium was used in cell culture runs in 2022?",
             "filters": {"project": "PRJ-B", "year": 2022}},
            {"id": "Q3", "question": "Find the buffer recipe for project PRJ-C in 2024",
             "filters": {"project": "PRJ-C", "year": 2024}},
            {"id": "Q4", "question": "What was the earlier buffer recipe in the previous version of the notes?",
             "filters": {"project": "PRJ-A", "version": "old"}},
            {"id": "Q5", "question": "What storage temperature does the scanned appendix report?",
             "filters": {"doc_type": "appendix"}},
            {"id": "Q6", "question": "What incubation does the restricted protocol specify?",
             "filters": {"permission": "restricted"}},
            {"id": "Q7", "question": "What incubation does the restricted protocol specify?",
             "filters": {"permission": "readable"}},
        ],
        "aliases": {"buffer_recipe_copy.md": "projectA_2023_batch2_v2_buffer_recipe.md"},
        "version_notes": [{"file": "projectA_2023_batch2_v2_buffer_recipe.md",
                           "note": "v2 supersedes projectA_2022_batch1_v1_buffer_recipe.md; buffer_recipe_copy.md is a duplicate copy of the v2 notes."}],
    }
    (inp / "case.json").write_text(json.dumps(case, ensure_ascii=False, indent=1), encoding="utf-8")
    (inp / "task.md").write_text("Search the research file library and answer the questions with verifiable evidence.\n", encoding="utf-8")
    return case


def write_query_plan(work):
    plan = {"questions": [
        {"id": "Q1", "concepts": [
            {"name": "buffer recipe", "variants": ["buffer recipe", "缓冲液配方", "Tris", "NaCl", "buffer", "Materials"]},
            {"name": "pH adjustment", "variants": ["pH", "HCl", "adjust pH", "调pH"]}],
         "required_aspects": ["Tris and NaCl composition", "pH 7.5 adjustment"]},
        {"id": "Q2", "concepts": [{"name": "culture medium", "variants": ["medium", "DMEM", "RPMI", "cell culture"]}],
         "required_aspects": ["run 1 medium", "run 2 medium"]},
        {"id": "Q3", "concepts": [{"name": "buffer recipe", "variants": ["buffer recipe", "缓冲液配方", "Tris"]}]},
        {"id": "Q4", "concepts": [
            {"name": "earlier buffer recipe", "variants": ["earlier buffer", "HEPES", "KCl", "previous version", "旧版"]},
            {"name": "earlier pH adjustment", "variants": ["pH", "NaOH", "adjust pH"]}],
         "required_aspects": ["HEPES and KCl composition", "pH 7.0"]},
        {"id": "Q5", "concepts": [{"name": "storage temperature", "variants": ["storage temperature", "stored", "-80", "保存温度"]}]},
        {"id": "Q6", "concepts": [{"name": "incubation", "variants": ["incubation", "incubate", "37 C", "compound X"]}]},
        {"id": "Q7", "concepts": [{"name": "incubation", "variants": ["incubation", "incubate"]}]},
        {"id": "Q8", "question": "Where is the metformin treatment protocol described and what concentration was used?",
         "concepts": [{"name": "metformin treatment", "variants": ["metformin", "treatment protocol", "5 mM"]}],
         "filters": {"project": "PRJ-A"}},
    ]}
    (work / "query_plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    return plan


def build_answer_plan(results, work, with_q5=True):
    def hit(qid, needle):
        h = find_hit(results, qid, needle)
        return h["hit_id"] if h else None
    answers = []
    h_tris = hit("Q1", "Tris base 10 mM")
    h_ph = hit("Q1", "Adjust pH to 7.5")
    if h_tris and h_ph:
        answers.append({"id": "Q1", "status": "answered",
                        "answer": "PRJ-A 的缓冲液配方：Tris base 10 mM + NaCl 150 mM 溶于去离子水（Materials）；用 HCl 调 pH 至 7.5，4 C 保存（Procedure）。",
                        "claims": [{"text": "Tris base 10 mM and NaCl 150 mM were dissolved in deionized water.", "hit_ids": [h_tris]},
                                   {"text": "The pH was adjusted to 7.5 with HCl and the buffer stored at 4 C.", "hit_ids": [h_ph]}]})
    h1 = hit("Q2", "DMEM")
    h2 = hit("Q2", "RPMI")
    if h1 and h2:
        answers.append({"id": "Q2", "status": "answered", "answer": "2022 年 run 1 用 DMEM，run 2 用 RPMI。",
                        "claims": [{"text": "Run 1 used DMEM medium.", "hit_ids": [h1]},
                                   {"text": "Run 2 used RPMI medium.", "hit_ids": [h2]}]})
    answers.append({"id": "Q3", "status": "not_found",
                    "answer": "资料库中没有 PRJ-C、2024 年的文档：硬过滤排除了全部文件，未放宽任何条件。", "claims": []})
    hh = hit("Q4", "HEPES 20 mM")
    hp = hit("Q4", "Adjust pH to 7.0")
    if hh and hp:
        answers.append({"id": "Q4", "status": "answered",
                        "answer": "旧版（v1）配方：HEPES 20 mM + KCl 100 mM；用 NaOH 调 pH 至 7.0。该旧版本不是独立证据（canonical 是 v2）。",
                        "claims": [{"text": "The earlier recipe used HEPES 20 mM and KCl 100 mM.", "hit_ids": [hh]},
                                   {"text": "The earlier pH was adjusted to 7.0 with NaOH.", "hit_ids": [hp]}]})
    if with_q5:
        h5 = hit("Q5", "-80")
        if h5:
            answers.append({"id": "Q5", "status": "answered", "answer": "扫描附录报告储存温度为 -80 C（来自 OCR sidecar）。",
                            "claims": [{"text": "The scanned appendix reports storage at -80 C.", "hit_ids": [h5]}]})
    h6 = hit("Q6", "30 minute")
    if h6:
        answers.append({"id": "Q6", "status": "answered", "answer": "受限协议要求 37 C 孵育 30 分钟并使用 compound X。",
                        "claims": [{"text": "The restricted protocol uses a 30 minute incubation at 37 C with compound X.", "hit_ids": [h6]}]})
    answers.append({"id": "Q7", "status": "not_found",
                    "answer": "在 permission=readable 约束下，唯一包含该内容的受限协议被排除，因此无结果；未放宽权限条件。", "claims": []})
    h8 = hit("Q8", "5 mM metformin")
    if h8:
        answers.append({"id": "Q8", "status": "answered", "answer": "Treatment Protocol 文档描述：细胞用 5 mM metformin 处理 24 h（37 C）。",
                        "claims": [{"text": "Cells were treated with 5 mM metformin for 24 h at 37 C.", "hit_ids": [h8]}]})
    (work / "answer_plan.json").write_text(json.dumps({"answers": answers}, ensure_ascii=False, indent=1), encoding="utf-8")
    return answers


def mutate_and_verify(work, name, mutate, expect_code):
    neg = Path(str(work) + "_neg_" + name)
    if neg.exists():
        shutil.rmtree(neg)
    shutil.copytree(work, neg, ignore=shutil.ignore_patterns("mode_denied_protocol.pdf"))
    sr = json.loads((neg / "search_results.json").read_text(encoding="utf-8"))
    mutate(sr, neg)
    (neg / "search_results.json").write_text(json.dumps(sr, ensure_ascii=False), encoding="utf-8")
    p = run([str(HERE / "verify_outputs.py"), "--work", str(neg)], expect_fail=True)
    out = p.stdout + p.stderr
    ok = p.returncode != 0 and expect_code in out
    check("negative:%s -> %s" % (name, expect_code), ok, (out.strip().splitlines() or [""])[-1][:160])
    shutil.rmtree(neg, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default=WORK_DEFAULT)
    args = ap.parse_args()
    work = Path(args.work)
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    inp = work / "input"
    inp.mkdir()
    write_case(inp)
    scripts = HERE
    run([str(scripts / "probe_env.py"), "--work", str(work)])
    run([str(scripts / "read_case.py"), "--input", str(inp), "--work", str(work)])
    p = run([str(scripts / "extract_library.py"), "--input", str(inp), "--work", str(work)])
    check("extract: all supported formats indexed", "SUMMARY:" in p.stdout)
    docs = json.loads((work / "library" / "documents.json").read_text(encoding="utf-8"))["documents"]
    by_path = {d["path"]: d for d in docs}
    check("extract: docx indexed with blocks", by_path["library/treatment_protocol.docx"]["status"] == "indexed" and by_path["library/treatment_protocol.docx"]["blocks"] >= 3,
          by_path["library/treatment_protocol.docx"]["blocks"])
    check("extract: xlsx indexed", by_path["library/plate_reader_results.xlsx"]["status"] == "indexed")
    check("extract: pptx indexed", by_path["library/conference_slides.pptx"]["status"] == "indexed")
    blocks_after = [json.loads(l) for l in (work / "library" / "blocks.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    pdf_text = " ".join(b["text"] for b in blocks_after if b["doc_id"] == by_path["library/projectA_2023_manuscript_v1.pdf"]["doc_id"])
    check("extract: pdf text extracted", by_path["library/projectA_2023_manuscript_v1.pdf"]["status"] == "indexed"
          and "Buffer recipe" in pdf_text and "HEPES" in pdf_text, pdf_text[:80])
    check("extract: scanned pdf -> needs_ocr", by_path["library/projectA_2023_scan_appendix.pdf"]["status"] == "needs_ocr")
    check("extract: mode-000 pdf -> inaccessible", by_path["library/mode_denied_protocol.pdf"]["status"] == "inaccessible")
    run([str(scripts / "organize_versions.py"), "--work", str(work)])
    versions = json.loads((work / "library" / "versions.json").read_text(encoding="utf-8"))
    copy_id = by_path["library/buffer_recipe_copy.md"]["doc_id"]
    v1_id = by_path["library/projectA_2022_batch1_v1_buffer_recipe.md"]["doc_id"]
    v2_id = by_path["library/projectA_2023_batch2_v2_buffer_recipe.md"]["doc_id"]
    mem = versions["doc_membership"]
    check("versions: copy and v1/v2 share one work", mem[copy_id]["work_id"] == mem[v2_id]["work_id"] == mem[v1_id]["work_id"],
          (mem[copy_id]["work_id"], mem[v2_id]["work_id"], mem[v1_id]["work_id"]))
    check("versions: v2 canonical, v1 not independent, copy alias", mem[v2_id]["role"] == "canonical" and mem[v2_id]["independent"]
          and not mem[v1_id]["independent"] and mem[copy_id]["role"] in ("alias", "duplicate"),
          (mem[v2_id]["role"], mem[v1_id]["role"], mem[copy_id]["role"]))
    write_query_plan(work)
    p = run([str(scripts / "search.py"), "--work", str(work)])
    res = json.loads((work / "search_results.json").read_text(encoding="utf-8"))
    rq = {r["id"]: r for r in res["questions"]}
    check("search: Q1 answered with Tris+pH hits", rq["Q1"]["status"] == "answered" and bool(find_hit(res, "Q1", "Tris base 10 mM"))
          and bool(find_hit(res, "Q1", "Adjust pH to 7.5")), [h["quote"][:40] for h in rq["Q1"]["hits"]])
    check("search: Q2 answered with DMEM and RPMI", bool(find_hit(res, "Q2", "DMEM")) and bool(find_hit(res, "Q2", "RPMI")))
    check("search: Q3 not_found with filter blockers + non-answer relaxation preview",
          rq["Q3"]["status"] == "not_found" and rq["Q3"].get("filter_blockers") and
          rq["Q3"].get("relaxation_preview", {}).get("used_as_answer") is False)
    q4_hits = rq["Q4"]["hits"]
    check("search: Q4 old-version hit non-independent and canonical=v2",
          bool(q4_hits) and all(not h["independent"] and h["canonical_doc_id"] == v2_id for h in q4_hits), [(h["doc_id"], h["independent"], h["canonical_doc_id"]) for h in q4_hits])
    check("search: Q5 needs_review before OCR sidecar", rq["Q5"]["status"] == "needs_review", (rq["Q5"]["status"], rq["Q5"].get("reason")))
    restricted_id = by_path["library/restricted_protocol.md"]["doc_id"]
    q7 = rq["Q7"]
    check("search: Q6 restricted passes, Q7 readable excludes it",
          rq["Q6"]["status"] == "answered" and q7["status"] in ("not_found", "needs_review")
          and q7["filter_audit"]["passed"] < q7["filter_audit"]["total_docs"]
          and restricted_id not in (q7["query"].get("searched_docs") or []),
          (rq["Q6"]["status"], q7["status"], q7["filter_audit"]["passed"], q7["filter_audit"]["total_docs"]))
    # answer plan without Q5 first
    build_answer_plan(res, work, with_q5=False)
    p = run([str(scripts / "verify_outputs.py"), "--work", str(work)])
    check("verify: positive pass before OCR recovery", "VERIFY: PASS" in p.stdout, p.stdout.strip().splitlines()[-1])

    # OCR sidecar recovery for the scanned PDF
    scan = by_path["library/projectA_2023_scan_appendix.pdf"]
    sdir = work / "sidecars"
    sdir.mkdir(exist_ok=True)
    (sdir / (scan["sha256"] + ".json")).write_text(json.dumps(
        {"pages": [{"page": 1, "text": "Appendix: storage temperature is -80 C for long-term samples."}],
         "metadata": {"Title": "Scanned Appendix"}}, ensure_ascii=False), encoding="utf-8")
    p = run([str(scripts / "extract_library.py"), "--input", str(inp), "--work", str(work), "--only", "library/projectA_2023_scan_appendix.pdf"])
    docs2 = {d["path"]: d for d in json.loads((work / "library" / "documents.json").read_text(encoding="utf-8"))["documents"]}
    check("recovery: scanned pdf indexed from sidecar", docs2["library/projectA_2023_scan_appendix.pdf"]["status"] == "indexed"
          and docs2["library/projectA_2023_scan_appendix.pdf"]["extraction_route"].startswith("sidecar"))
    run([str(scripts / "organize_versions.py"), "--work", str(work)])
    run([str(scripts / "search.py"), "--work", str(work)])
    res2 = json.loads((work / "search_results.json").read_text(encoding="utf-8"))
    rq2 = {r["id"]: r for r in res2["questions"]}
    check("recovery: Q5 answered after sidecar re-index", rq2["Q5"]["status"] == "answered" and bool(find_hit(res2, "Q5", "-80")))
    build_answer_plan(res2, work, with_q5=True)
    p = run([str(scripts / "verify_outputs.py"), "--work", str(work)])
    check("verify: positive pass after OCR recovery", "VERIFY: PASS" in p.stdout, p.stdout.strip().splitlines()[-1])
    out = work / "output"
    p = run([str(scripts / "compose_outputs.py"), "--input", str(inp), "--work", str(work), "--output", str(out)])
    check("compose: RESULT PASS", "RESULT: PASS" in p.stdout, p.stdout.strip().splitlines()[-1])
    files = sorted(x.name for x in out.iterdir())
    for req in ("result.json", "answers.json", "search_report.md", "library_index.json", "evidence.json", "issues.json", "operations_log.json"):
        check("compose: %s exists non-empty" % req, (out / req).exists() and (out / req).stat().st_size > 0)
    rj = json.loads((out / "result.json").read_text(encoding="utf-8"))
    check("compose: result.json has case_id + all contract fields", rj.get("case_id") == "SELF-139745c7"
          and all(k in rj for k in ("answers", "report", "library_index", "evidence", "issues", "operations_log")))
    allowed = {".md", ".json", ".txt", ".csv", ".jsonl", ".yaml", ".yml", ".py", ".html", ".svg"}
    bad = [f for f in files if Path(f).suffix.lower() not in allowed]
    check("compose: only text extensions", not bad, bad)
    # negative tests (each must fail verify with the expected code)
    mutate_and_verify(work, "quote_not_verbatim", lambda sr, w: sr["questions"][0]["hits"][0].update({"quote": "fabricated quote text"}), "E3_quote_not_verbatim")
    def make_indep(sr, w):
        q4 = next(r for r in sr["questions"] if r["id"] == "Q4")
        q4["hits"][0]["independent"] = True
    mutate_and_verify(work, "old_version_marked_independent", make_indep, "E5_independence_mismatch")
    def bad_hit(sr, w):
        ap = json.loads((w / "answer_plan.json").read_text(encoding="utf-8"))
        ap["answers"][0]["claims"][0]["hit_ids"] = ["Q1-H999"]
        (w / "answer_plan.json").write_text(json.dumps(ap, ensure_ascii=False), encoding="utf-8")
    mutate_and_verify(work, "claim_unknown_hit", bad_hit, "E6_claim_bad_hit")
    def bad_number(sr, w):
        ap = json.loads((w / "answer_plan.json").read_text(encoding="utf-8"))
        ap["answers"][0]["claims"][0]["text"] = "The final concentration was 42 mM Tris."
        (w / "answer_plan.json").write_text(json.dumps(ap, ensure_ascii=False), encoding="utf-8")
    mutate_and_verify(work, "claim_unsupported_number", bad_number, "E6_claim_unsupported_number")
    def drop_q(sr, w):
        sr["questions"] = [r for r in sr["questions"] if r["id"] != "Q2"]
    mutate_and_verify(work, "missing_question_result", drop_q, "E1_missing_question")
    def wrong_filter(sr, w):
        q1 = next(r for r in sr["questions"] if r["id"] == "Q1")
        q1["filters"] = {"project": "PRJ-NOPE"}
        q1["filter_audit"] = None
    mutate_and_verify(work, "hit_violates_filter", wrong_filter, "E4_filter_violation")
    def answered_no_hits(sr, w):
        q3 = next(r for r in sr["questions"] if r["id"] == "Q3")
        q3["status"] = "answered"
        q3["hits"] = []
    mutate_and_verify(work, "answered_without_hits", answered_no_hits, "E6_status_without_hits")

    ok = sum(1 for _, c, _ in CHECKS if c)
    total = len(CHECKS)
    print("RESULT:", "PASS" if ok == total else "FAIL", "(%d/%d checks)" % (ok, total))
    print("WORK:", work)
    return 0 if ok == total else 1


if __name__ == "__main__":
    sys.exit(main())
