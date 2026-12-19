#!/usr/bin/env python3
"""Step 1: extract the manuscript into block-anchored text + parse review facets.

Usage:
  python3 scripts/extract.py --input /input --work /app/work [--text-dir /app/work/extracted]

Reads the manuscript from case.json (inline string) or a PDF/DOCX/HTML/MD/TXT file in /input.
Writes:
  work/manuscript.json   {case_id, source_file, sha256, title, n_chars, sections[], blocks[], references[]}
  work/manuscript_blocks.txt  "[B0001|section] text" one block per line (for reading)
  work/facets.json       {source, facets:[{facet, description, checklist}], requirements:{...}}
  work/task_requirements.json  raw requirement-like fields from case.json + output_contract
Every block has block_id, section, start/end char offsets into the normalized text, line numbers
and exact text. Findings MUST cite a block_id and a verbatim quote from that block.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (SKILL_NAME, SKILL_VERSION, contract_fields, ensure_dir, find_case_id,  # noqa: E402
                    load_json, norm_ws, read_case, sha256_file, write_json)

KNOWN_SECTIONS = [
    "abstract", "summary", "introduction", "background", "related work", "methods", "materials and methods",
    "methodology", "study design", "results", "results and discussion", "discussion", "conclusion",
    "conclusions", "references", "bibliography", "acknowledgements", "acknowledgments", "funding",
    "data availability", "data and code availability", "competing interests", "conflicts of interest",
    "conflict of interest", "ethics", "ethical approval", "ethics statement", "consent", "limitations",
    "supplementary material", "supplementary information", "author contributions", "keywords",
]
DEFAULT_FACETS = [
    {"facet": "citation_support", "description": "Each citation marker resolves to a reference and the cited source supports the claim.",
     "checklist": ["markers vs reference list", "author/year match", "claim direction/strength matches source"]},
    {"facet": "numeric_consistency", "description": "Numbers (percentages, sample sizes, means, p-values, CIs) agree across abstract, text, tables and figures.",
     "checklist": ["abstract vs methods/results", "text vs table/figure", "derived values recomputable"]},
    {"facet": "statistics_reporting", "description": "Statistical tests, n, effect sizes, uncertainty and p-values are reported correctly and completely.",
     "checklist": ["test named", "test statistic/df", "effect size/CI", "multiplicity/missing data"]},
    {"facet": "methodology", "description": "Design, randomization, blinding, sample size, controls and analysis plan are described adequately.",
     "checklist": ["design and allocation", "blinding", "sample size justification", "controls/confounders"]},
    {"facet": "logical_consistency", "description": "Claims follow from the evidence; limitations, scope and causality are stated honestly.",
     "checklist": ["claim strength vs design", "causal language", "limitations match design", "abstract vs conclusions"]},
    {"facet": "reporting_norms", "description": "Required disclosures and reporting standards are present (data availability, funding, competing interests, ethics/consent).",
     "checklist": ["data availability", "funding", "competing interests", "ethics/consent", "limitations"]},
    {"facet": "data_integrity", "description": "No duplicated text, unsupported figures/tables or internally inconsistent counts that suggest fabrication or sloppiness.",
     "checklist": ["duplicate sentences", "figure/table references vs captions", "counts add up"]},
]
REQ_KEYS_HINT = ("required", "requirement", "must_", "contract", "finding", "evidence", "revision", "severity",
                 "typed", "facet", "checklist")


# ------------------------------------------------------------------ file text extraction
def extract_pdf(path, text_dir):
    stem = path.stem
    existing = text_dir / f"{stem}.txt"
    if existing.exists() and existing.stat().st_size > 0:
        return existing.read_text(encoding="utf-8", errors="replace"), "provided_pre_extracted", None
    if shutil.which("pdftotext"):
        out = text_dir / f"{stem}.txt"
        p = subprocess.run(["pdftotext", "-layout", str(path), str(out)], capture_output=True, text=True)
        if p.returncode == 0 and out.exists() and out.stat().st_size > 0:
            return out.read_text(encoding="utf-8", errors="replace"), "pdftotext", None
    try:
        from pypdf import PdfReader  # type: ignore
        r = PdfReader(str(path))
        text = "\n".join((pg.extract_text() or "") for pg in r.pages)
        if text.strip():
            (text_dir / f"{stem}.txt").write_text(text, encoding="utf-8")
            return text, "pypdf", None
    except Exception as exc:
        last = f"{type(exc).__name__}: {exc}"
    else:
        last = "pypdf returned empty text"
    try:
        import fitz  # type: ignore
        doc = fitz.open(str(path))
        text = "\n".join(pg.get_text() for pg in doc)
        if text.strip():
            (text_dir / f"{stem}.txt").write_text(text, encoding="utf-8")
            return text, "pymupdf", None
    except Exception as exc:
        last = f"{last}; pymupdf: {type(exc).__name__}: {exc}"
    return "", "extraction_failed", last


def docx_text(path):
    with zipfile.ZipFile(path) as z:
        try:
            xml = z.read("word/document.xml").decode("utf-8", errors="replace")
        except KeyError:
            return ""
    xml = re.sub(r"</w:p>", "\n", xml)
    xml = re.sub(r"<w:tab[^>]*/>", "\t", xml)
    xml = re.sub(r"<w:br[^>]*/>", "\n", xml)
    xml = re.sub(r"<[^>]+>", "", xml)
    return html.unescape(xml)


def html_text(path):
    raw = path.read_text(encoding="utf-8", errors="replace")
    raw = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", "", raw)
    raw = re.sub(r"(?i)</(p|div|h[1-6]|li|tr|section|article)>", "\n\n", raw)
    raw = re.sub(r"(?i)<br\s*/?>", "\n", raw)
    raw = re.sub(r"<[^>]+>", "", raw)
    return html.unescape(raw)


def latex_to_text(s):
    s = re.sub(r"(?m)^\s*%.*$", "", s)
    s = re.sub(r"\\(section|subsection|subsubsection)\*?\{([^}]*)\}", r"\n\n\2\n\n", s)
    s = re.sub(r"\\textbf\{([^}]*)\}", r"\1", s)
    s = re.sub(r"\\emph\{([^}]*)\}", r"\1", s)
    s = re.sub(r"\\cite\{([^}]*)\}", r"[\1]", s)
    return s


def normalize_text(text):
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\t", "    ").replace("\u00a0", " ")
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text


# ------------------------------------------------------------------ section / block parsing
def _heading_of(line):
    s = line.strip()
    if not s or len(s) > 90:
        return None
    m = re.match(r"^(#{1,6})\s+(.+?)\s*#*$", s)
    if m:
        return len(m.group(1)), m.group(2).strip()
    low = re.sub(r"^[0-9]+(?:\.[0-9]+)*[.)]?\s+", "", s).strip().rstrip(":").lower()
    if low in KNOWN_SECTIONS:
        return 1, s.rstrip(":")
    if re.match(r"^[A-Z][A-Za-z /&-]{2,40}$", s) and s.upper() == s and len(s.split()) <= 5:
        return 1, s.title()
    return None


def split_sections(text):
    sections = []
    pos = 0
    lines = text.splitlines(keepends=True)
    cur = None
    starts = []
    for ln in lines:
        h = _heading_of(ln.rstrip("\n"))
        if h:
            starts.append((pos, h[0], h[1]))
        pos += len(ln)
    if not starts:
        return [{"section_id": "S1", "title": "(body)", "level": 0, "start": 0, "end": len(text),
                 "is_references": False}], []
    # content before first heading is ignored for section mapping (title)
    for i, (start, level, title) in enumerate(starts):
        end = starts[i + 1][0] if i + 1 < len(starts) else len(text)
        sections.append({"section_id": f"S{i + 1}", "title": title, "level": level, "start": start, "end": end,
                         "is_references": title.strip().lower() in ("references", "bibliography", "reference list")})
    return sections, starts


def section_for(sections, offset):
    for s in sections:
        if s["start"] <= offset < s["end"]:
            return s
    return sections[0] if sections else {"section_id": "S1", "title": "(body)", "is_references": False}


def split_long(paragraph, start, max_len=1000):
    """Split a very long paragraph at sentence boundaries; returns list of (chunk, start_offset)."""
    if len(paragraph) <= max_len:
        return [(paragraph, start)]
    out = []
    cur = 0
    while cur < len(paragraph):
        end = min(len(paragraph), cur + max_len)
        if end < len(paragraph):
            cut = paragraph.rfind(". ", cur, end)
            if cut < cur + max_len * 0.5:
                cut = paragraph.rfind("。", cur, end)
            if cut >= cur + max_len * 0.5:
                end = cut + 1
        chunk = paragraph[cur:end]
        lead = len(chunk) - len(chunk.lstrip())
        out.append((chunk.strip(), start + cur + lead))
        cur = end
    return out


def build_blocks(text, sections, skip_headings=True):
    blocks = []
    spans = []
    s0 = 0
    for m in re.finditer(r"\n[ \t]*\n", text):
        spans.append((s0, m.start()))
        s0 = m.end()
    spans.append((s0, len(text)))
    for s0, s1 in spans:
        raw = text[s0:s1]
        if not raw.strip():
            continue
        lead = len(raw) - len(raw.lstrip())
        para = raw.strip()
        p_start = s0 + lead
        lines = para.splitlines()
        # drop a leading heading line from the paragraph (sections are tracked separately)
        if lines and _heading_of(lines[0]):
            if len(lines) == 1:
                continue
            rest = "\n".join(lines[1:])
            lead2 = len(rest) - len(rest.lstrip())
            p_start = p_start + len(lines[0]) + 1 + lead2
            para = rest.strip()
            if not para:
                continue
        sec = section_for(sections, p_start)
        chunks = split_long(para, p_start) if len(para) > 1000 else [(para, p_start)]
        for chunk, c_start in chunks:
            if not chunk.strip():
                continue
            bid = f"B{len(blocks) + 1:04d}"
            line_start = text.count("\n", 0, c_start) + 1
            line_end = text.count("\n", 0, c_start + len(chunk)) + 1
            blocks.append({
                "block_id": bid, "section": sec["title"], "section_id": sec["section_id"],
                "text": chunk, "start": c_start, "end": c_start + len(chunk),
                "line_start": line_start, "line_end": line_end,
                "n_chars": len(chunk), "n_words": len(chunk.split()),
                "is_reference": bool(sec.get("is_references")),
                "is_abstract": "abstract" in sec["title"].lower() or "summary" in sec["title"].lower(),
                "is_heading": False,
            })
    return blocks


def parse_references(blocks):
    ref_blocks = [b for b in blocks if b.get("is_reference")]
    refs = []
    for b in ref_blocks:
        text = b["text"]
        lines = text.splitlines()
        cur = None
        for ln in lines:
            s = ln.strip()
            if not s:
                continue
            m = re.match(r"^\[(\d+)\]\s*(.+)$", s) or re.match(r"^(\d+)[.)]\s+(.+)$", s)
            if m:
                if cur:
                    refs.append(cur)
                cur = {"ref_id": m.group(1), "text": m.group(2).strip(), "block_id": b["block_id"]}
            elif cur:
                cur["text"] += " " + s
        if cur:
            refs.append(cur)
    if not refs and ref_blocks:
        # fallback: author-year style, one per line
        for b in ref_blocks:
            for ln in b["text"].splitlines():
                s = ln.strip()
                if len(s) > 20 and re.search(r"\((19|20)\d{2}\)|\b(19|20)\d{2}\b", s):
                    refs.append({"ref_id": None, "text": s, "block_id": b["block_id"]})
    return refs


# ------------------------------------------------------------------ facets
def _norm_facet_item(it, idx):
    if isinstance(it, str):
        name = re.sub(r"[^0-9a-zA-Z_]+", "_", it.strip().lower())[:60] or f"facet_{idx}"
        return {"facet": name, "description": it.strip(), "checklist": []}
    if isinstance(it, dict):
        name = it.get("name") or it.get("facet") or it.get("id") or it.get("key") or f"facet_{idx}"
        desc = it.get("description") or it.get("desc") or it.get("requirement") or it.get("text") or ""
        cl = it.get("checklist") or it.get("checks") or it.get("items") or []
        if isinstance(cl, str):
            cl = [cl]
        return {"facet": str(name), "description": norm_ws(desc), "checklist": [str(x) for x in cl]}
    return None


def extract_facets(case):
    if not isinstance(case, dict):
        return [], "default"
    keys = ["review_facets", "facets", "review_checklist", "checklist", "audit_facets",
            "review_requirements", "review_dimensions", "review_aspects", "requirements"]
    for k in keys:
        if k in case and case[k]:
            v = case[k]
            if isinstance(v, dict) and ("facets" in v or "items" in v or "checklist" in v):
                v = v.get("facets") or v.get("items") or v.get("checklist")
            items = []
            if isinstance(v, list):
                items = [_norm_facet_item(x, i + 1) for i, x in enumerate(v)]
            elif isinstance(v, dict):
                for i, (kk, vv) in enumerate(v.items()):
                    if isinstance(vv, dict):
                        item = _norm_facet_item({"name": kk, **vv}, i + 1)
                    else:
                        item = _norm_facet_item({"name": kk, "description": str(vv)}, i + 1)
                    items.append(item)
            items = [x for x in items if x]
            if items:
                return items, f"case.json#{k}"
    return [dict(f, checklist=list(f["checklist"])) for f in DEFAULT_FACETS], "default"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--text-dir", default="")
    a = ap.parse_args()
    inp, work = Path(a.input), ensure_dir(a.work)
    text_dir = ensure_dir(a.text_dir or (work / "extracted"))
    case, case_path = read_case(inp)
    case_id = find_case_id(case)

    # ---- locate manuscript text
    inline = None
    file_hint = None
    if isinstance(case, dict):
        for k in ("manuscript_text", "manuscript", "fulltext", "full_text", "paper_text", "document", "article", "text"):
            v = case.get(k)
            if isinstance(v, str) and len(v.strip()) > 200:
                inline = v
                break
            if isinstance(v, dict):
                for kk in ("text", "content", "body", "fulltext", "full_text"):
                    if isinstance(v.get(kk), str) and len(v[kk].strip()) > 200:
                        inline = v[kk]
                        break
                if inline is None:
                    for kk in ("path", "file", "filename"):
                        if isinstance(v.get(kk), str):
                            file_hint = v[kk]
                            break
            if inline is None and isinstance(v, str) and len(v.strip()) <= 200 and re.search(r"\.(md|txt|pdf|docx|html?|tex)$", v):
                file_hint = v
    src_path = None
    if inline is None:
        if file_hint:
            p = Path(file_hint)
            if not p.is_absolute():
                p = inp / file_hint
            if p.exists():
                src_path = p
        if src_path is None:
            cands = []
            for p in sorted(inp.rglob("*")):
                if not p.is_file():
                    continue
                rel = str(p.relative_to(inp)).lower()
                if p.name.lower() in ("task.md", "readme.md", "data_dictionary.md", "case.json", "config.json"):
                    continue
                if p.suffix.lower() in (".md", ".txt", ".tex", ".pdf", ".docx", ".html", ".htm"):
                    prio = 0 if re.search(r"(manuscript|paper|article|draft|fulltext)", rel) else 1
                    cands.append((prio, -p.stat().st_size, p))
            if cands:
                cands.sort()
                src_path = cands[0][2]
    if inline is not None:
        raw_text, method, src_label, sha = inline, "inline_case_json", "case.json(inline)", None
    elif src_path is not None:
        suffix = src_path.suffix.lower()
        if suffix == ".pdf":
            raw_text, method, err = extract_pdf(src_path, text_dir)
        elif suffix == ".docx":
            try:
                raw_text, method, err = docx_text(src_path), "docx_zipxml", None
            except Exception as exc:
                raw_text, method, err = "", "docx_failed", f"{type(exc).__name__}: {exc}"
        elif suffix in (".html", ".htm"):
            raw_text, method, err = html_text(src_path), "html_strip", None
        elif suffix == ".tex":
            raw_text, method, err = latex_to_text(src_path.read_text(encoding="utf-8", errors="replace")), "tex", None
        else:
            raw_text, method, err = src_path.read_text(encoding="utf-8", errors="replace"), "plain_text", None
        src_label = str(src_path.relative_to(inp)).replace("\\", "/")
        sha = sha256_file(src_path)
    else:
        print("ERROR: no manuscript found. Provide a PDF/DOCX/HTML/MD/TXT in /input or inline text in case.json.",
              file=sys.stderr)
        return 2

    if not raw_text.strip():
        print(f"ERROR: manuscript text extraction failed for {src_label}. If this is a PDF, extract text with "
              f"the harness PDF tool, save it as {text_dir}/{Path(src_label).stem}.txt and re-run extract.py.",
              file=sys.stderr)
        return 2
    text = normalize_text(raw_text)
    sections, _starts = split_sections(text)
    blocks = build_blocks(text, sections)
    refs = parse_references(blocks)
    title = None
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if lines:
        title = re.sub(r"^#{1,6}\s*", "", lines[0])[:300]
    facets, facet_source = extract_facets(case)
    requirements = {}
    if isinstance(case, dict):
        for k, v in case.items():
            if k == "output_contract":
                continue
            if any(h in k.lower() for h in REQ_KEYS_HINT) and k.lower() not in ("review_facets", "facets"):
                requirements[k] = v
        requirements["output_contract"] = case.get("output_contract")
    contract = case.get("output_contract") if isinstance(case, dict) else None
    requirements["contract_fields"] = contract_fields(contract) if contract is not None else []

    manuscript = {
        "skill": {"name": SKILL_NAME, "version": SKILL_VERSION},
        "case_id": case_id, "source_file": src_label, "sha256": sha, "method": method,
        "title": title, "n_chars": len(text), "n_blocks": len(blocks),
        "sections": [{k: s[k] for k in ("section_id", "title", "level", "start", "end", "is_references")} for s in sections],
        "blocks": blocks, "references": refs,
    }
    write_json(work / "manuscript.json", manuscript)
    write_json(work / "references.json", refs)
    write_json(work / "facets.json", {"source": facet_source, "facets": facets, "requirements": requirements})
    write_json(work / "task_requirements.json", requirements)
    with open(work / "manuscript_blocks.txt", "w", encoding="utf-8") as fh:
        for b in blocks:
            fh.write(f"[{b['block_id']}|{b['section']}] {b['text']}\n")
    print(json.dumps({
        "case_id": case_id, "source_file": src_label, "method": method, "sha256": sha,
        "title": title, "n_chars": len(text), "n_blocks": len(blocks), "n_sections": len(sections),
        "sections": [s["title"] for s in sections], "n_references": len(refs),
        "facets_source": facet_source, "facets": [f["facet"] for f in facets],
        "requirements_keys": sorted(k for k in requirements if k != "contract_fields"),
        "first_blocks": [{"block_id": b["block_id"], "section": b["section"], "text": b["text"][:100]}
                         for b in blocks[:4]],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
