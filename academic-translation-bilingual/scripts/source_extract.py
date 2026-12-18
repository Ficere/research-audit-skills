#!/usr/bin/env python3
"""Extract the source manuscript into sentence-level segments with stable ids.

Usage: python3 source_extract.py --input /input --work /app/work

Outputs:
  source_segments.json  {case_id, source_files, language, target_language_hint,
                         documents[], segments[{segment_id, para_id, section, kind, text,
                         source_ref, chars, order}], counts}
  source.txt            readable segments prefixed [sNNN]

Segment ids s001... are the unit of translation and alignment. Kinds:
  title | heading | paragraph (sentence-split) | reference | formula | table
References are kept whole (not sentence-split) and should be preserved verbatim;
formulas/tables are detected to be kept in place.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from skillkit import discover_input, extract_any, norm_ws, now_iso, read_json, read_text, write_json  # noqa: E402

HEADING_RE = re.compile(
    r"^(?:#{1,4}\s*)?(?:\d+(?:\.\d+)*\.?\s*)?(Abstract|Summary|Introduction|Background|Methods?|"
    r"Materials and Methods|Results?|Discussion|Conclusions?|Limitations?|References?|Bibliography|"
    r"Acknowledg(?:e)?ments?|Funding|Data Availability(?: Statement)?|Conflict(?:s)? of Interest|"
    r"Appendix|Supplementary Material|Notes?|摘要|引言|前言|背景|方法|材料与方法|结果|讨论|结论|局限|参考文献|致谢|附录)\s*[:：]?\s*$",
    re.I,
)
HEADING_ZH_RE = re.compile(r"^(?:[一二三四五六七八九十]+[、.]\s*)?(摘要|引言|前言|背景|方法|材料与方法|结果|讨论|结论|局限|参考文献|致谢|附录)\s*[:：]?\s*$")
REFERENCE_HEADING_RE = re.compile(r"^(?:#{1,4}\s*)?(?:\d+\.?\s*)?(References?|Bibliography|参考文献)\s*[:：]?\s*$", re.I)
FORMULA_LINE_RE = re.compile(r"^\s*(?:\$\$?.*\$\$?|\\\[.*\\\]|\\begin\{(?:equation|align|eqnarray)\*?\}.*)\\?")
TABLE_LINE_RE = re.compile(r"^\s*\|.*\|\s*$")
ABBR = ["et al.", "e.g.", "i.e.", "Fig.", "Figs.", "Eq.", "Eqs.", "vs.", "Dr.", "Mr.", "Ms.", "No.", "Vol.",
        "pp.", "cf.", "approx.", "ca.", "resp.", "Ref.", "Refs.", "al."]
ZH_NUM = "零一二三四五六七八九十百千"


def is_cjk(s: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", s or ""))


def detect_language(text: str) -> str:
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    latin = len(re.findall(r"[A-Za-z]", text))
    if cjk and cjk * 4 >= latin:
        return "zh"
    return "en"


def split_en_sentences(text: str):
    t = text
    for a in sorted(ABBR, key=len, reverse=True):
        t = t.replace(a, a.replace(".", "\u0001"))
    parts = re.split(r'(?<=[.!?])\s+(?=["“(\[]?[A-Z])', t)
    out = []
    for p in parts:
        p = p.replace("\u0001", ".")
        p = p.strip()
        if p:
            out.append(p)
    return out


def split_zh_sentences(text: str):
    parts = re.split(r"(?<=[。！？])", text)
    return [p.strip() for p in parts if p.strip()]


def target_language_hint(task_md: str, case: dict, source_lang: str) -> str:
    blob = (task_md or "") + " " + str(case or "")
    if re.search(r"(译为|翻译成|译成|译为中文|中文|汉语|Chinese|中英|双语|bilingual|ZH)", blob, re.I) and not re.search(
            r"(译为英文|译成英文|英文|English|EN\b)", blob, re.I):
        return "zh"
    if re.search(r"(译为|翻译成|译成)(英文|英语)|translate[^.]{0,40}into English|into English|英文摘要", blob, re.I):
        return "en"
    if re.search(r"(中文|汉语|Chinese|中英|双语|bilingual)", blob, re.I):
        return "zh"
    return "en" if source_lang == "zh" else "zh"


def classify_block(block: str, index: int, in_refs: bool):
    b = block.strip()
    first_line = b.splitlines()[0] if b.splitlines() else b
    if in_refs or re.match(r"^\s*\[\d+\]\s+", b) or re.match(r"^\s*\d+\.\s+[A-Z][A-Za-z\-]+,\s", b):
        return "reference"
    if REFERENCE_HEADING_RE.match(first_line):
        return "heading"
    if HEADING_RE.match(first_line) or HEADING_ZH_RE.match(first_line):
        return "heading"
    if first_line.startswith("#"):
        return "heading"
    if FORMULA_LINE_RE.match(b):
        return "formula"
    if TABLE_LINE_RE.match(b) or ("\t" in first_line and len(first_line.split("\t")) >= 3):
        return "table"
    if index == 0 and len(b) <= 220 and not re.search(r"[.!?。！？]\s*$", b):
        return "title"
    return "paragraph"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    manifest = discover_input(args.input)
    input_dir = Path(args.input)
    case = read_json(input_dir / "case.json", default={}) or {}

    doc_files = []
    for f in manifest["files"]:
        rel = f["rel"]
        base = Path(rel).name
        if base in ("case.json", "task.md", "config.json", "manifest.json", "public-manifest.json"):
            continue
        if rel.startswith("environment/") or base.endswith((".yaml", ".yml", ".png", ".jpg", ".jpeg", ".gif", ".webp")):
            continue
        if re.search(r"(workorder|glossary|terms?\.(csv|tsv|json)$)", base, re.I):
            continue
        if f["kind"] in ("pdf", "docx", "xml", "html", "text", "json", "table"):
            doc_files.append(f)
    # prefer the primary manuscript: largest text doc first (others kept in order)
    extracted = []
    for f in doc_files:
        res = extract_any(Path(f["path"]))
        text = res.get("text", "")
        if not text.strip() and f["kind"] == "json":
            data = read_json(f["path"], default=None)
            if data is not None:
                import json as _json
                text = _json.dumps(data, ensure_ascii=False, indent=2)
        extracted.append({"rel": f["rel"], "kind": f["kind"], "text": text, "method": res.get("method"),
                          "status": res.get("status"), "bytes": f["bytes"]})
    if not extracted:
        print("ERROR: no source manuscript file found in /input")
        print("RESULT: FAIL")
        return 1
    # primary = first non-empty document (workorder order not given for translation tasks)
    primary = next((e for e in extracted if e["text"].strip()), extracted[0])
    source_lang = detect_language(primary["text"])
    task_md = read_text(input_dir / "task.md") if (input_dir / "task.md").exists() else ""
    hint = (case.get("target_language") or case.get("target_locale") or "").strip().lower() if isinstance(case, dict) else ""
    if hint.startswith("zh"):
        target_hint = "zh"
    elif hint.startswith("en"):
        target_hint = "en"
    else:
        target_hint = target_language_hint(task_md, case, source_lang)

    segments = []
    para_counter = [0]
    seg_counter = [0]

    def add_segment(text, kind, section, rel, para_id=None):
        seg_counter[0] += 1
        sid = f"s{seg_counter[0]:03d}"
        segments.append({
            "segment_id": sid, "para_id": para_id or f"p{para_counter[0]:03d}", "section": section,
            "kind": kind, "text": text, "chars": len(text), "source_file": rel,
            "source_ref": f"{rel}#{sid}", "order": seg_counter[0],
        })
        return sid

    for doc in extracted:
        if not doc["text"].strip():
            continue
        rel = doc["rel"]
        blocks = [b.strip() for b in re.split(r"\n\s*\n+", doc["text"]) if b.strip()]
        section = ""
        in_refs = False
        for i, block in enumerate(blocks):
            kind = classify_block(block, i, in_refs)
            first_line = block.splitlines()[0].strip() if block.splitlines() else block
            if kind == "heading":
                section = norm_ws(re.sub(r"^#{1,4}\s*", "", first_line))
                in_refs = bool(REFERENCE_HEADING_RE.match(first_line))
                para_counter[0] += 1
                add_segment(norm_ws(block), "heading", section, rel)
                continue
            if in_refs:
                kind = "reference"
            if kind == "reference":
                para_counter[0] += 1
                add_segment(norm_ws(block), "reference", section or "References", rel)
                continue
            if kind == "title":
                para_counter[0] += 1
                add_segment(norm_ws(block), "title", section, rel)
                continue
            if kind == "formula":
                para_counter[0] += 1
                add_segment(norm_ws(block), "formula", section, rel)
                continue
            if kind == "table":
                para_counter[0] += 1
                add_segment(norm_ws(block), "table", section, rel)
                continue
            # paragraph: sentence split
            flat = norm_ws(block)
            sents = split_zh_sentences(flat) if detect_language(flat) == "zh" else split_en_sentences(flat)
            if not sents:
                continue
            para_counter[0] += 1
            pid = f"p{para_counter[0]:03d}"
            for sent in sents:
                add_segment(sent, "paragraph", section, rel, para_id=pid)

    out = {
        "case_id": manifest["case_id"],
        "generated_at": now_iso(),
        "source_files": [{"rel": d["rel"], "kind": d["kind"], "status": d["status"], "method": d["method"],
                          "chars": len(d["text"])} for d in extracted],
        "language": source_lang,
        "target_language_hint": target_hint,
        "segments": segments,
        "counts": {"documents": len(extracted), "segments": len(segments),
                   "paragraphs": para_counter[0],
                   "kinds": {k: sum(1 for s in segments if s["kind"] == k) for k in
                             ("title", "heading", "paragraph", "reference", "formula", "table")}},
    }
    write_json(work / "source_segments.json", out)
    lines = []
    for s in segments:
        lines.append(f"[{s['segment_id']}] ({s['kind']}; {s['section'] or '-'}) {s['text']}")
    (work / "source.txt").write_text("\n".join(lines), encoding="utf-8")
    print(f"CASE_ID: {manifest['case_id']}")
    print(f"SOURCE_LANGUAGE: {source_lang} | TARGET_LANGUAGE_HINT: {target_hint}")
    print(f"DOCUMENTS: {len(extracted)} | " + ", ".join(f"{d['rel']}({d['kind']},{d['status']},{len(d['text'])}ch)" for d in extracted))
    print(f"SEGMENTS: {len(segments)} | kinds={out['counts']['kinds']} | paragraphs={para_counter[0]}")
    for s in segments[:12]:
        print(f"  {s['segment_id']} [{s['kind']}] {s['text'][:90]}")
    if len(segments) > 12:
        print(f"  ... ({len(segments) - 12} more in {work / 'source.txt'})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
