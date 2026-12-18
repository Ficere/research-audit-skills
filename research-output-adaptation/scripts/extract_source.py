#!/usr/bin/env python3
"""Step 2: turn every source file under /input into a block-anchored source model.

Outputs `source_model.json`:
  files[]  -> path, sha256, chars, blocks
  blocks[] -> id (B01...), file, line, section, kind, text, sentences[{id, text}]
  atoms    -> numbers[] {id, value, num, unit, surface, locator, sentence}
              citations[], figure_refs[]
  hedges   -> {category: [{surface, locator, sentence}]}
  abbreviations[] {abbr, expansion, locator}
  stats

Locators are stable (`src:<file>:<block>.<sentence>`) and reused by the fidelity
checker, evidence map and change log.  Only stdlib is required; PDFs are read via
pdftotext / PyMuPDF / pypdf when present, otherwise flagged as not extractable.

Usage:
  python3 extract_source.py --brief /app/work/case_brief.json --input /input --out /app/work/source_model.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

TEXT_EXT = {".md", ".markdown", ".txt", ".rst", ".tex", ".csv", ".tsv", ".json", ".jsonl", ".yaml", ".yml", ".html", ".htm", ".xml"}

ABBREV_PROTECT = ["e.g.", "i.e.", "vs.", "etc.", "Fig.", "Figs.", "Eq.", "Ref.", "et al.", "Dr.", "Mr.", "Ms.", "No.", "approx.", "ca.", "cf.", "al."]

SENT_SPLIT = re.compile(r"(?<=[.!?])\s+|(?<=[。！？])\s*")

UNITS = [
    "percentage points", "percentage point", "percent", "mmHg", "cmH2O", "mIU/L", "IU/mL", "IU/L",
    "ng/mL", "pg/mL", "mg/dL", "mmol/L", "μmol/L", "µmol/L", "nmol/L", "μmol", "µmol", "nmol",
    "pmol", "mmol", "kcal", "kJ", "kDa", "Da", "Md", "Mb", "kb", "bp", "GB", "MB", "ms",
    "min", "hrs", "hr", "mM", "µM", "μM", "nM", "pM", "µg", "μg", "mcg", "ng", "mg", "kg",
    "mL", "ml", "dL", "cm", "mm", "µm", "μm", "nm", "km", "°C", "℃", "°F", "%", "fold",
    "×", "patients", "participants", "subjects", "individuals", "adults", "children", "mice",
    "rats", "cells", "samples", "people", "cases", "controls", "years", "year", "weeks",
    "week", "days", "day", "months", "month", "hours", "hour", "minutes", "minute",
    "seconds", "second", "times", "h", "g", "s", "m", "L", "x",
]
_UNIT_ALT = "|".join(re.escape(u) for u in sorted(UNITS, key=len, reverse=True))
UNIT_RE = re.compile(r"\s*(" + _UNIT_ALT + r")(?![A-Za-z])", re.I)
NUM_RE = re.compile(r"(?<![\w.])([+\-−]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:[eE][+-]?\d+)?)")

CIT_BRACKET_RE = re.compile(r"\[(\d+(?:\s*[-,–]\s*\d+)*)\]")
CIT_AUTHOR_RE = re.compile(r"\(?([A-Z][A-Za-zÀ-ÖØ-öø-ÿ'\-]+(?:\s+et\s+al\.?)?),?\s+(?:(?:19|20)\d{2})[a-z]?\)?")
FIG_RE = re.compile(r"(?i)\b(?:Supplementary\s+)?(?:Figure|Fig\.?|Table|Extended\s+Data\s+(?:Fig\.?|Table))\s*S?\d+[A-Za-z]?")
CN_FIG_RE = re.compile(r"[图表]\s*S?\d+[A-Za-z]?")
DOI_RE = re.compile(r"\b10\.\d{4,9}/[-._;()/:A-Za-z0-9]+\b")

HEDGES = {
    "hedging": [r"\bmay\b", r"\bmight\b", r"\bcould\b", r"\bsuggest(?:s|ed|ing)?\b", r"\bindicat(?:e|es|ed|ing)\b",
                r"\blikely\b", r"\bpossibly\b", r"\bpotentially\b", r"\bappear(?:s|ed)?\b", r"\bseems?\b",
                r"\bpreliminary\b", r"\bearly\b", r"\binitial(?:ly)?\b", r"\bperhaps\b", r"\bprobably\b",
                r"可能", r"或许", r"提示", r"初步", r"有望", r"似乎"],
    "correlational": [r"\bassociated with\b", r"\bassociation\b", r"\bcorrelat(?:ed|ion|es?)\b", r"\blinked to\b",
                      r"\brelationship\b", r"\bco-occur(?:s|red|rence)?\b", r"相关", r"关联"],
    "causal": [r"\bcaus(?:e|es|ed|ing)\b", r"\blead(?:s)? to\b", r"\bled to\b", r"\bresult(?:s|ed)? in\b",
               r"\bdriv(?:e|es|en|ing)\b", r"\bprevent(?:s|ed|ing)?\b", r"\bcur(?:e|es|ed|ing)\b",
               r"\beliminat(?:e|es|ed|ing)\b", r"\bguarantee(?:s|d)?\b", r"\bprov(?:e|es|ed|en|ing)\b",
               r"\bconfirm(?:s|ed)?\b", r"\bensure(?:s|d)?\b", r"\bimproves?\b", r"\breduces?\b",
               r"\bincreases?\b", r"\benhances?\b", r"导致", r"引起", r"证明", r"能够改善", r"降低", r"提高"],
    "certainty": [r"\bdemonstrat(?:e|es|ed|ing)\b", r"\bshow(?:s|ed|ing)?\b", r"\bsignificant(?:ly)?\b",
                  r"\bstrong(?:ly)?\b", r"\bclear(?:ly)?\b", r"\brace\b", r"显著", r"明显"],
    "conditions": [],
}
CONDITION_PATTERNS = [
    (r"\bin vitro\b", "in vitro"), (r"\bin vivo\b", "in vivo"), (r"\bex vivo\b", "ex vivo"),
    (r"\bin mice\b", "in mice"), (r"\bin rats\b", "in rats"), (r"\bin humans?\b", "in humans"),
    (r"\bin patients?\b", "in patients"), (r"\bhealthy volunteers?\b", "healthy volunteers"),
    (r"\bcell lines?\b", "cell line"), (r"\banimal models?\b", "animal model"),
    (r"\bpreclinical\b", "preclinical"), (r"\bobservational\b", "observational"),
    (r"\bprospective\b", "prospective"), (r"\bretrospective\b", "retrospective"),
    (r"\bsingle[- ]cent(?:er|re)\b", "single-centre"), (r"\bpilot\b", "pilot"),
    (r"\bcase report\b", "case report"), (r"\bmethodolog(?:y|ical)\b", "methodology"),
    (r"体外", "in vitro"), (r"体内", "in vivo"), (r"小鼠", "in mice"), (r"大鼠", "in rats"),
    (r"患者", "in patients"), (r"健康志愿者", "healthy volunteers"), (r"回顾性", "retrospective"),
    (r"前瞻性", "prospective"), (r"观察性", "observational"), (r"单中心", "single-centre"),
]

ABBR_FWD_RE = re.compile(r"([A-Za-z][A-Za-z0-9\-]*(?:\s+[A-Za-z][A-Za-z0-9\-]*){0,5})\s*[\(（]([A-Z][A-Za-z0-9\-]{1,7})[\)）]")
ABBR_REV_RE = re.compile(r"\b([A-Z]{2,6})\s*[\(（]([^()（）]{2,60})[\)）]")
ABBR_STANDALONE_RE = re.compile(r"\b([A-Z]{2,6})\b")
ABBR_STOP = {"DNA", "RNA", "USA", "UK", "EU", "WHO", "AND", "THE", "OR", "OF", "IN", "ON", "FOR"}


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def read_pdf(p: Path) -> str:
    exe = shutil.which("pdftotext")
    if exe:
        try:
            r = subprocess.run([exe, "-layout", str(p), "-"], capture_output=True, text=True, timeout=90)
            if r.returncode == 0 and r.stdout.strip():
                return r.stdout
        except Exception:  # noqa: BLE001
            pass
    try:
        import fitz  # type: ignore
        doc = fitz.open(str(p))
        return "\n".join(page.get_text() for page in doc)
    except Exception:  # noqa: BLE001
        pass
    try:
        from pypdf import PdfReader  # type: ignore
        return "\n".join((pg.extract_text() or "") for pg in PdfReader(str(p)).pages)
    except Exception:  # noqa: BLE001
        pass
    try:
        from pdfminer.high_level import extract_text  # type: ignore
        return extract_text(str(p))
    except Exception:  # noqa: BLE001
        pass
    return ""


def read_text(p: Path) -> str:
    ext = p.suffix.lower()
    if ext == ".pdf":
        return read_pdf(p)
    if ext == ".docx":
        try:
            with zipfile.ZipFile(p) as z:
                xml = z.read("word/document.xml").decode("utf-8", "replace")
            xml = re.sub(r"</w:p>", "\n\n", xml)
            return re.sub(r"<[^>]+>", "", xml)
        except Exception:  # noqa: BLE001
            return ""
    raw = p.read_text(encoding="utf-8", errors="replace")
    if ext in (".html", ".htm", ".xml"):
        raw = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", raw)
        raw = re.sub(r"(?s)<[^>]+>", " ", raw)
    if ext in (".json", ".jsonl"):
        return flatten_json_text(raw)
    return raw


def flatten_json_text(raw: str) -> str:
    """Keep string leaves of JSON material as readable lines."""
    try:
        data = json.loads(raw)
    except Exception:  # noqa: BLE001
        return raw
    lines = []

    def walk(o, key=""):
        if isinstance(o, dict):
            for k, v in o.items():
                walk(v, str(k))
        elif isinstance(o, list):
            for v in o:
                walk(v, key)
        elif isinstance(o, str) and len(o.strip()) > 0:
            prefix = f"[{key}] " if key and len(key) < 40 else ""
            lines.append(prefix + o.strip().replace("\r", " "))

    walk(data)
    return "\n\n".join(lines)


def split_blocks(text: str):
    """Return [(section, kind, block_text, start_line)] preserving reading order."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    blocks = []
    section = ""
    buf = []
    buf_line = 1
    buf_kind = "paragraph"

    def flush():
        nonlocal buf, buf_kind
        t = "\n".join(buf).strip()
        if t:
            blocks.append((section, buf_kind, t, buf_line))
        buf = []
        buf_kind = "paragraph"

    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if not stripped:
            flush()
            i += 1
            continue
        m = re.match(r"^(#{1,6})\s+(.*)$", stripped)
        if m:
            flush()
            section = m.group(2).strip()
            blocks.append((section, "heading", section, i + 1))
            i += 1
            continue
        # table block: consecutive lines starting with |
        if stripped.startswith("|"):
            flush()
            tbl = []
            tbl_line = i + 1
            while i < len(lines) and lines[i].strip().startswith("|"):
                tbl.append(lines[i].strip())
                i += 1
            blocks.append((section, "table", "\n".join(tbl), tbl_line))
            continue
        # caption
        if re.match(r"^(?:Figure|Fig\.?|Table|Supplementary\s+(?:Figure|Table)|图|表)\s*S?\d+", stripped):
            flush()
            blocks.append((section, "caption", stripped, i + 1))
            i += 1
            continue
        if not buf:
            buf_line = i + 1
        buf.append(line)
        i += 1
    flush()
    return blocks


def split_sentences(text: str):
    protected = text
    marks = {}
    for k, ab in enumerate(ABBREV_PROTECT):
        token = f"\u0000{k}\u0000"
        protected = protected.replace(ab, token)
        marks[token] = ab
    parts = [p.strip() for p in SENT_SPLIT.split(protected) if p and p.strip()]
    out = []
    for p in parts:
        for token, ab in marks.items():
            p = p.replace(token, ab)
        out.append(p)
    return out or [text.strip()]


def units_after(text: str, end: int):
    m = UNIT_RE.match(text, end)
    if not m:
        return ""
    return m.group(1)


def extract_numbers(text: str, file: str, block_id: str, sent_id: str):
    out = []
    for m in NUM_RE.finditer(text):
        val = m.group(1).replace(",", "").replace("−", "-")
        try:
            num = float(val)
        except ValueError:
            continue
        unit = units_after(text, m.end())
        surf = text[m.start(): m.end() + (len(unit) + 1 if unit else 0)].strip()
        ctx_a = max(0, m.start() - 40)
        ctx_b = min(len(text), m.end() + 45)
        out.append({
            "value": val, "num": num, "unit": unit, "surface": surf,
            "locator": f"src:{file}:{sent_id}", "sentence": sent_id, "file": file,
            "context": text[ctx_a:ctx_b].replace("\n", " "),
        })
    return out


def canon_fig(s: str) -> str:
    s = re.sub(r"(?i)\bfig\.?\s*(?=\d)", "Figure ", s)
    s = re.sub(r"(?i)\btab\.?\s*(?=\d)", "Table ", s)
    s = re.sub(r"\s+", " ", s).strip()
    s = s.replace("图 ", "图").replace("表 ", "表")
    return s


def find_patterns(text: str, patterns):
    hits = []
    for pat in patterns:
        if pat.startswith(r"\b") or pat.startswith(r"\B"):
            for m in re.finditer(pat, text, re.I):
                hits.append(m.group(0))
        else:
            # CJK: plain substring
            for m in re.finditer(re.escape(pat), text):
                hits.append(m.group(0))
    return hits


def extract_case(input_dir: Path, brief: dict):
    files_meta = brief.get("source_files") or []
    files_out, blocks, all_numbers, all_cits, all_figs, hedges, abbrs = [], [], [], [], [], [], []
    seen_abbr = {}
    block_no = 0
    sentence_no = 0
    for fm in files_meta:
        if fm.get("kind") not in ("text", "pdf", "other", "support", "office"):
            continue
        p = input_dir / fm["path"]
        if not p.exists():
            continue
        text = read_text(p)
        if not text.strip():
            files_out.append({"path": fm["path"], "sha256": fm["sha256"], "chars": 0, "blocks": 0,
                              "extractable": False, "note": "no text extracted (pdf/office may need a tool)"})
            continue
        bcount = 0
        for section, kind, btext, line in split_blocks(text):
            block_no += 1
            bid = f"B{block_no:02d}"
            bcount += 1
            sents = []
            for stext in split_sentences(btext):
                if not stext.strip():
                    continue
                sentence_no += 1
                sid = f"{bid}.S{sentence_no}"
                sents.append({"id": sid, "text": stext.strip()})
                for n in extract_numbers(stext, fm["path"], bid, sid):
                    all_numbers.append(n)
                for m in CIT_BRACKET_RE.finditer(stext):
                    all_cits.append({"surface": m.group(0), "raw": m.group(0), "locator": f"src:{fm['path']}:{sid}", "sentence": sid})
                for m in CIT_AUTHOR_RE.finditer(stext):
                    all_cits.append({"surface": m.group(0), "raw": m.group(0), "locator": f"src:{fm['path']}:{sid}", "sentence": sid})
                for m in DOI_RE.finditer(stext):
                    all_cits.append({"surface": m.group(0), "raw": m.group(0), "locator": f"src:{fm['path']}:{sid}", "sentence": sid})
                for m in list(FIG_RE.finditer(stext)) + list(CN_FIG_RE.finditer(stext)):
                    all_figs.append({"surface": m.group(0), "canonical": canon_fig(m.group(0)),
                                     "locator": f"src:{fm['path']}:{sid}", "sentence": sid})
                for cat, pats in HEDGES.items():
                    if cat == "conditions":
                        continue
                    for h in find_patterns(stext, pats):
                        hedges.append({"category": cat, "surface": h, "locator": f"src:{fm['path']}:{sid}", "sentence": sid})
                for pat, canon in CONDITION_PATTERNS:
                    for m in re.finditer(pat, stext, re.I):
                        hedges.append({"category": "conditions", "surface": m.group(0), "canonical": canon,
                                       "locator": f"src:{fm['path']}:{sid}", "sentence": sid})
                for m in ABBR_FWD_RE.finditer(stext):
                    exp, ab = m.group(1).strip(), m.group(2)
                    if len(exp.split()) <= 7 and not exp.lower().endswith("et al") and ab not in ABBR_STOP:
                        abbrs.append({"abbr": ab, "expansion": exp, "locator": f"src:{fm['path']}:{sid}"})
                for m in ABBR_REV_RE.finditer(stext):
                    ab, exp = m.group(1), m.group(2).strip()
                    if ab not in ABBR_STOP and 1 <= len(exp.split()) <= 7:
                        abbrs.append({"abbr": ab, "expansion": exp, "locator": f"src:{fm['path']}:{sid}"})
                for m in ABBR_STANDALONE_RE.finditer(stext):
                    ab = m.group(1)
                    if ab not in ABBR_STOP:
                        seen_abbr.setdefault(ab, {"abbr": ab, "expansion": "", "locator": f"src:{fm['path']}:{sid}"})
            blocks.append({"id": bid, "file": fm["path"], "line": line, "section": section, "kind": kind,
                           "text": btext, "sentences": sents})
        files_out.append({"path": fm["path"], "sha256": fm["sha256"], "chars": len(text), "blocks": bcount,
                          "extractable": True})
    # merge abbreviations (prefer one with expansion)
    merged = {}
    for a in abbrs:
        key = a["abbr"]
        if key not in merged or (not merged[key].get("expansion") and a.get("expansion")):
            merged[key] = a
    for key, val in seen_abbr.items():
        if key not in merged:
            merged[key] = val
    # dedup number ids
    for i, n in enumerate(all_numbers, 1):
        n["id"] = f"N{i:03d}"
    for i, c in enumerate(all_cits, 1):
        c["id"] = f"C{i:03d}"
    for i, f in enumerate(all_figs, 1):
        f["id"] = f"G{i:03d}"
    return {
        "files": files_out,
        "blocks": blocks,
        "atoms": {"numbers": all_numbers, "citations": all_cits, "figure_refs": all_figs},
        "hedges": hedges,
        "abbreviations": sorted(merged.values(), key=lambda x: -len(x["abbr"])),
        "stats": {
            "files": len(files_out), "blocks": len(blocks), "sentences": sentence_no,
            "numbers": len(all_numbers), "citations": len(all_cits), "figure_refs": len(all_figs),
            "hedges": len(hedges), "abbreviations": len(merged),
        },
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--brief", default="/app/work/case_brief.json")
    ap.add_argument("--input", default="/input")
    ap.add_argument("--out", default="/app/work/source_model.json")
    ap.add_argument("--extra-text", action="append", default=[], help="additional text files to include (path[,role])")
    args = ap.parse_args()
    brief = json.loads(Path(args.brief).read_text(encoding="utf-8"))
    inp = Path(args.input)
    model = extract_case(inp, brief)
    # optional extra text files authored by the agent (e.g. pdf converted to text)
    for extra in args.extra_text:
        p = Path(extra)
        if not p.exists():
            continue
        text = read_text(p)
        if not text.strip():
            continue
        fm = {"path": str(p), "sha256": sha256_file(p), "kind": "text"}
        sub = extract_case(inp, {"source_files": [dict(fm, path=str(p))]})
        # make relative locator
        for b in sub["blocks"]:
            b["file"] = p.name
        for lst in sub["atoms"].values():
            for a in lst:
                a["file"] = p.name
                a["locator"] = a["locator"].replace(str(p), p.name)
        for h in sub["hedges"]:
            h["locator"] = h["locator"].replace(str(p), p.name)
        for a in sub["abbreviations"]:
            a["locator"] = a["locator"].replace(str(p), p.name)
        model["files"].extend(sub["files"])
        model["blocks"].extend(sub["blocks"])
        for k in ("numbers", "citations", "figure_refs"):
            model["atoms"][k].extend(sub["atoms"][k])
        model["hedges"].extend(sub["hedges"])
        model["abbreviations"].extend(sub["abbreviations"])
    # renumber atom ids after extras
    for k, prefix in (("numbers", "N"), ("citations", "C"), ("figure_refs", "G")):
        for i, a in enumerate(model["atoms"][k], 1):
            a["id"] = f"{prefix}{i:03d}"
    model["case_id"] = brief.get("case_id", "UNKNOWN")
    model["stats"] = {
        "files": len(model["files"]), "blocks": len(model["blocks"]),
        "sentences": sum(len(b["sentences"]) for b in model["blocks"]),
        "numbers": len(model["atoms"]["numbers"]), "citations": len(model["atoms"]["citations"]),
        "figure_refs": len(model["atoms"]["figure_refs"]),
        "hedges": len(model["hedges"]), "abbreviations": len(model["abbreviations"]),
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(model, ensure_ascii=False, indent=2), encoding="utf-8")
    st = model["stats"]
    print(f"SOURCE files={st['files']} blocks={st['blocks']} sentences={st['sentences']} "
          f"numbers={st['numbers']} citations={st['citations']} figure_refs={st['figure_refs']} "
          f"hedges={st['hedges']} abbreviations={st['abbreviations']}")
    for b in model["blocks"]:
        if b["kind"] == "heading":
            print(f"  {b['id']} [{b['section']}]")
    print(f"WROTE {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
