#!/usr/bin/env python3
"""Build the fact / citation ledger for a deliverable against the source corpus.

Deterministic, standard library only. Reads work/materials.json, work/case.json,
work/writing_plan.json (optional), the deliverable (work/deliverable.md by default)
and writes:

  work/ledger.json        numbers/citations in sources vs deliverable + untraceable items
  work/evidence_auto.json auto evidence entries (deliverable claim -> source block + quote)
  work/references.json    parsed reference entries (BibTeX / RIS / numbered lists)

This does not invent facts: every auto evidence entry quotes an actual block.
"""
from __future__ import annotations

import json
import re
import sys
import unicodedata
from decimal import Decimal, InvalidOperation
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ensure_dir, norm_ws, parse_args, read_json, write_json  # noqa: E402

NUM_RE = re.compile(
    r"(?<![\w.,/])((?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)"
    r"(?:\s?(%|‰|°C|°F|mg|g|kg|µg|μg|ng|pg|mL|ml|µL|μL|L|dL|cm|mm|km|m|ms|s|min|h|hr|hours?|"
    r"days?|weeks?|months?|years?|Pa|kPa|MPa|GPa|Hz|kHz|MHz|GHz|nM|µM|μM|mM|M|mol|mmol|"
    r"µmol|μmol|U|IU|bp|kb|Mb|Da|kDa|fold|x|×|points?|participants?|patients?|samples?|"
    r"cases?|studies|trials?))?(?![\w])",
    re.UNICODE)
DOI_RE = re.compile(r"10\.\d{4,9}/[^\s\]\)>\"',;]+")
ARXIV_RE = re.compile(r"arXiv:\s*(\d{4}\.\d{4,5})(v\d+)?", re.I)
BRACKET_CITE_RE = re.compile(r"\[(\d+(?:\s*[,;\-–]\s*\d+)*)\]")
AUTHOR_YEAR_RE = re.compile(
    r"\(?\b([A-Z][A-Za-z\u00C0-\u024F\-']+)(?:\s+et\s+al\.?)?,?\s+(?:\(([12]\d{3}[a-z]?)\)|([12]\d{3}[a-z]?))\)?")
SECTION_LABEL_RE = re.compile(
    r"\b(?:Table|Tables|Figure|Fig\.|Figs\.|Section|Sec\.|Eq\.|Equation|Supplementary|"
    r"Extended\s+Data|Box|Appendix|Algorithm|Scheme|Ref\.|Reference)\s+\d+(?:\.\d+)?[A-Za-z]?",
    re.I)
HEADING_NUM_RE = re.compile(r"(?m)^\s{0,3}#{1,6}\s+\d+(?:\.\d+)*\s*[.)]?\s*")
LIST_NUM_RE = re.compile(r"(?m)^\s*(?:\d{1,3}[.)]|[-*+]\s*\[?\d{1,3}\]?)\s+")
URL_RE = re.compile(r"https?://[^\s\]\)>\"']+")
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
CAGE_REF_RE = re.compile(r"\(((?:[A-Z][A-Za-z\u00C0-\u024F\-']+)(?:\s+(?:and|&)\s+[A-Z][A-Za-z\u00C0-\u024F\-']+)?"
                         r"(?:\s+et\s+al\.?)?),\s*(\d{4}[a-z]?)\)")
MARKUP_REF_RE = re.compile(r"\[@([^\]]+)\]")
BIB_ENTRY_RE = re.compile(r"@(\w+)\s*\{\s*([^,\s]+)\s*,", re.I)
BIB_FIELD_RE = re.compile(r"(\w+)\s*=\s*[{\"](.*?)[}\"]\s*,?\s*(?=\n|\Z|@|\})", re.S | re.I)


def canon_num(raw):
    s = (raw or "").strip().replace("\u2212", "-").replace("\u2013", "-").replace(",", "")
    try:
        d = Decimal(s)
    except InvalidOperation:
        return s
    # normalize -0 and trailing zeros
    if d == 0:
        return "0"
    s2 = format(d.normalize(), "f")
    return s2


def canon_unit(u):
    if not u:
        return ""
    u = u.lower().replace("µ", "u").replace("μ", "u").replace("×", "x")
    table = {"hour": "h", "hours": "h", "hr": "h", "day": "d", "days": "d",
             "week": "w", "weeks": "w", "month": "month", "months": "month",
             "year": "yr", "years": "yr", "participant": "pt", "participants": "pt",
             "patient": "patient", "patients": "patient", "sample": "sample",
             "samples": "sample", "case": "case", "cases": "case", "study": "study",
             "studies": "study", "trial": "trial", "trials": "trial",
             "point": "pt", "points": "pt", "fold": "fold", "x": "x"}
    return table.get(u, u)


def mask_text(text):
    """Replace structures whose digits are not empirical facts with spaces (same length)."""
    def blank(m):
        return " " * len(m.group(0))
    out = text
    for pat in (DOI_RE, URL_RE, EMAIL_RE, SECTION_LABEL_RE, HEADING_NUM_RE,
                LIST_NUM_RE, BRACKET_CITE_RE):
        out = pat.sub(blank, out)
    return out


def extract_numbers(text):
    """Return list of dict(raw, value, unit, start, end)."""
    masked = mask_text(text)
    out = []
    for m in NUM_RE.finditer(masked):
        raw = m.group(1)
        unit = m.group(2) or ""
        out.append({"raw": raw, "value": canon_num(raw), "unit": canon_unit(unit),
                    "unit_raw": unit, "start": m.start(1), "end": m.end(2) if unit else m.end(1)})
    return out


def extract_citations(text):
    dois, arxivs, numeric, author_year, markup = set(), set(), set(), set(), set()
    for m in DOI_RE.finditer(text):
        dois.add(m.group(0).rstrip(".,;)"))
    for m in ARXIV_RE.finditer(text):
        arxivs.add(m.group(1))
    for m in BRACKET_CITE_RE.finditer(text):
        inside = m.group(1).replace(" ", "")
        for part in re.split(r"[,;]", inside):
            if not part:
                continue
            if "-" in part or "\u2013" in part:
                a, b = re.split(r"[-\u2013]", part)[:2]
                try:
                    lo, hi = int(a), int(b)
                    if 0 <= hi - lo <= 200:
                        numeric.update(range(lo, hi + 1))
                    else:
                        numeric.update([lo, hi])
                except ValueError:
                    pass
            else:
                try:
                    numeric.add(int(part))
                except ValueError:
                    pass
    for m in CAGE_REF_RE.finditer(text):
        author_year.add((m.group(1), m.group(2)))
    for m in AUTHOR_YEAR_RE.finditer(text):
        if m.group(1) in ("Figure", "Table", "Section", "Eq", "In", "The", "This", "We",
                          "From", "Since", "Between", "During", "After", "Before", "By",
                          "For", "And", "But", "However", "Although", "Using", "Compared",
                          "Results", "Methods", "Data", "Study", "Trial", "Model", "Models"):
            continue
        year = m.group(2) or m.group(3)
        if year:
            author_year.add((m.group(1), year))
    for m in MARKUP_REF_RE.finditer(text):
        markup.add(m.group(1).strip())
    return {"dois": sorted(dois), "arxiv": sorted(arxivs), "numeric": sorted(numeric),
            "author_year": sorted(["%s %s" % (a, y) for a, y in author_year]),
            "markup": sorted(markup)}


def parse_bib(text):
    entries = []
    for m in BIB_ENTRY_RE.finditer(text):
        key = m.group(2)
        start = m.end()
        depth, i = 1, start
        while i < len(text) and depth > 0:
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
            i += 1
        body = text[start:i]
        fields = {}
        for fm in BIB_FIELD_RE.finditer(body):
            fields[fm.group(1).lower()] = re.sub(r"\s+", " ", fm.group(2)).strip()
        first_author = ""
        if fields.get("author"):
            first_author = fields["author"].split(" and ")[0].strip()
        entries.append({"key": key, "type": m.group(1).lower(),
                        "title": fields.get("title", ""), "author": fields.get("author", ""),
                        "first_author": first_author, "year": fields.get("year", ""),
                        "doi": fields.get("doi", ""),
                        "journal": fields.get("journal", fields.get("booktitle", ""))})
    return entries


def parse_reference_section(text):
    """Parse numbered or author-year reference entries from markdown text."""
    entries = []
    lines = text.splitlines()
    start = None
    for i, line in enumerate(lines):
        if re.match(r"^\s{0,3}#{0,6}\s*(References|Bibliography|Reference list|参考文献)\s*$",
                    line, re.I):
            start = i + 1
            break
    if start is None:
        for i, line in enumerate(lines):
            if re.match(r"^\s*(References|Bibliography|参考文献)\s*$", line, re.I):
                start = i + 1
                break
    if start is None:
        return entries
    cur = None
    for line in lines[start:]:
        if re.match(r"^\s{0,3}#{1,6}\s+\S", line):
            break
        m = re.match(r"^\s*(?:\[(\d+)\]|(\d+)[.)])\s+(.*\S)\s*$", line)
        if m:
            if cur:
                entries.append(cur)
            cur = {"number": int(m.group(1) or m.group(2)), "text": m.group(3)}
        elif cur is not None and line.strip():
            cur["text"] += " " + line.strip()
        elif cur is not None and not line.strip():
            entries.append(cur)
            cur = None
    if cur:
        entries.append(cur)
    # unnumbered entries starting with "-" / "*" in reference section
    if not entries:
        for line in lines[start:]:
            m = re.match(r"^\s*[-*]\s+(.*\S)\s*$", line)
            if m:
                entries.append({"number": len(entries) + 1, "text": m.group(1)})
    if not entries:
        # unnumbered author-year reference list, one entry per non-empty line
        for line in lines[start:]:
            raw = line.strip()
            if not raw or re.match(r"^#{1,6}\s+\S", raw):
                continue
            m = re.match(r"^([A-Z][A-Za-z\u00C0-\u024F\-']+)[,.\s].*?\(?(1[89]\d{2}|20\d{2}[a-z]?)\)?", raw)
            if m and len(raw) >= 15:
                entries.append({"number": len(entries) + 1, "text": raw,
                                "first_author": m.group(1), "year": m.group(2)})
    return entries


def bookend(text, start, end, width=110):
    """Return a verbatim quote around [start,end] bounded by sentence-ish limits."""
    lo = max(0, start - width)
    hi = min(len(text), end + width)
    while lo > 0 and text[lo - 1] not in ".!?。！？\n":
        lo -= 1
    while hi < len(text) and text[hi - 1] not in ".!?。！？\n":
        hi += 1
    quote = text[lo:hi].strip()
    return quote[:400]


def sentences(text):
    parts = re.split(r"(?<=[.!?。！？])\s+|\n+", text.strip())
    return [p.strip() for p in parts if p.strip()]


def count_words(text):
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    ascii_words = len(re.findall(r"[A-Za-z0-9][A-Za-z0-9'’\-]*", text))
    return cjk + ascii_words


def main():
    opts, _ = parse_args()
    work = ensure_dir(opts.get("work", "/app/work"))
    materials = read_json(work / "materials.json", {}) or {}
    manifest = read_json(work / "input_manifest.json", {}) or {}
    plan = read_json(work / "writing_plan.json", {}) or {}
    blocks = materials.get("blocks", [])
    block_map = {b["id"]: b for b in blocks}
    case_id = manifest.get("case_id", "UNKNOWN")

    deliverable_path = Path(opts.get("deliverable") or plan.get("deliverable_file") or
                            (work / "deliverable.md"))
    if not deliverable_path.is_absolute():
        deliverable_path = work / deliverable_path
    dtext = deliverable_path.read_text(encoding="utf-8", errors="replace") \
        if deliverable_path.exists() else ""
    dnorm = norm_ws(dtext)

    # ---------------- sources
    src_numbers = []
    for b in blocks:
        for n in extract_numbers(b["text"]):
            src_numbers.append({"value": n["value"], "unit": n["unit"], "raw": n["raw"],
                                "block_id": b["id"], "file": b["file"]})
    src_cit = {"dois": {}, "arxiv": {}, "numeric": [], "author_year": []}
    for b in blocks:
        cit = extract_citations(b["text"])
        for d in cit["dois"]:
            src_cit["dois"].setdefault(d, b["id"])
        for a in cit["arxiv"]:
            src_cit["arxiv"].setdefault(a, b["id"])
        src_cit["numeric"].extend(cit["numeric"])

    # references from materials (bib / numbered lists in md/txt/json)
    references = []
    for b in blocks:
        if b["file"].lower().endswith(".bib") or "@article" in b["text"].lower() or \
           "@book" in b["text"].lower() or "@inproceedings" in b["text"].lower():
            references.extend(parse_bib(b["text"]))
    # dedupe bib by key
    seen = set()
    uniq_refs = []
    for r in references:
        k = r.get("key") or json.dumps(r, sort_keys=True)
        if k in seen:
            continue
        seen.add(k)
        uniq_refs.append(r)
    references = uniq_refs
    # JSON references lists (title/doi/author/year)
    for b in blocks:
        pass  # bib parsing covers BibTeX; JSON is handled by the agent when formatting
    # numbered reference entries inside source text
    for b in blocks:
        if b["file"].lower().endswith((".md", ".txt")):
            entries = parse_reference_section(b["text"])
            for e in entries:
                if not any(norm_ws(e["text"]) in norm_ws(r.get("title", "")) for r in references):
                    references.append({"key": "ref%d" % (len(references) + 1), "type": "listed",
                                       "title": e["text"],
                                       "author": e.get("first_author", ""),
                                       "first_author": e.get("first_author", ""),
                                       "year": e.get("year", ""), "doi": "", "journal": "",
                                       "number": e.get("number")})

    # ---------------- deliverable
    deliv_numbers = []
    if dtext:
        for n in extract_numbers(dtext):
            deliv_numbers.append({"value": n["value"], "unit": n["unit"], "raw": n["raw"],
                                  "start": n["start"], "end": n["end"]})
    deliv_cit = extract_citations(dtext) if dtext else {
        "dois": [], "arxiv": [], "numeric": [], "author_year": [], "markup": []}
    deliv_refs = parse_reference_section(dtext) if dtext else []

    # derivations (allowed computed numbers)
    derivations = []
    for d in (plan.get("derivations") or []):
        if isinstance(d, dict) and d.get("number") is not None:
            derivations.append(d)
    extra_deriv = read_json(work / "derivations.json", []) or []
    if isinstance(extra_deriv, dict):
        extra_deriv = extra_deriv.get("derivations", [])
    derivations.extend(extra_deriv)
    derived_values = set()
    for d in derivations:
        try:
            derived_values.add(canon_num(str(d.get("number"))))
        except Exception:
            pass
    allowed_new = set(canon_num(str(x)) for x in
                      ((plan.get("constraints") or {}).get("allow_new_numbers") or []))

    src_values = {}
    for n in src_numbers:
        src_values.setdefault(n["value"], []).append(n)

    # untraceable deliverable numbers
    untraceable = []
    seen_un = set()
    for n in deliv_numbers:
        v = n["value"]
        if v in src_values or v in derived_values or v in allowed_new:
            continue
        if (v, n["unit"]) in seen_un:
            continue
        seen_un.add((v, n["unit"]))
        snip = bookend(dtext, n["start"], n["end"], width=60)
        untraceable.append({"number": n["raw"], "value": v, "unit": n["unit"], "context": snip})

    # unit mismatches: value exists but never with this unit
    unit_mismatch = []
    for n in deliv_numbers:
        v = n["value"]
        if v in src_values and n["unit"]:
            units = {s["unit"] for s in src_values[v] if s["unit"]}
            if units and n["unit"] not in units:
                unit_mismatch.append({"number": n["raw"], "value": v, "unit": n["unit"],
                                      "source_units": sorted(units),
                                      "context": bookend(dtext, n["start"], n["end"], width=50)})

    # ---------------- auto evidence
    evidence_auto = []
    seen_ev = set()
    deliv_sentences = sentences(dtext)
    # map value -> sentence containing it
    def sentence_for(pos):
        lo = dtext.rfind("\n", 0, pos)
        # sentence boundaries
        start = max(dtext.rfind(". ", 0, pos), dtext.rfind("。", 0, pos), lo)
        start = start + 2 if start >= 0 and dtext[start:start + 2] == ". " else max(start + 1, 0)
        end_candidates = [x for x in (dtext.find(". ", pos), dtext.find("。", pos),
                                      dtext.find("\n", pos)) if x != -1]
        end = min(end_candidates) + 1 if end_candidates else len(dtext)
        return dtext[start:end].strip()

    for n in deliv_numbers:
        key = ("num", n["value"])
        if key in seen_ev:
            continue
        occurrences = src_values.get(n["value"])
        if occurrences:
            s = occurrences[0]
            blk = block_map.get(s["block_id"], {})
            # find number position in source block for a tight quote
            quotes = [x for x in extract_numbers(blk.get("text", "")) if x["value"] == n["value"]]
            if quotes:
                q = bookend(blk.get("text", ""), quotes[0]["start"], quotes[0]["end"], width=120)
            else:
                q = blk.get("text", "")[:400]
            ev = {"kind": "number", "claim": sentence_for(n["start"]), "number": n["raw"],
                  "value": n["value"], "source_file": s["file"], "block_id": s["block_id"],
                  "quote": q, "matched": "exact-value", "derivation": None}
            evidence_auto.append(ev)
            seen_ev.add(key)
        elif n["value"] in derived_values:
            d = next((x for x in derivations if canon_num(str(x.get("number"))) == n["value"]), {})
            evidence_auto.append({"kind": "number", "claim": sentence_for(n["start"]),
                                  "number": n["raw"], "value": n["value"],
                                  "source_file": d.get("source_file", ""),
                                  "block_id": d.get("block_id", ""),
                                  "quote": d.get("quote", ""), "matched": "derived",
                                  "derivation": {"formula": d.get("formula", ""),
                                                 "inputs": d.get("inputs", [])}})
            seen_ev.add(key)
        elif n["value"] in allowed_new:
            evidence_auto.append({"kind": "number", "claim": sentence_for(n["start"]),
                                  "number": n["raw"], "value": n["value"], "source_file": "",
                                  "block_id": "", "quote": "", "matched": "declared-new",
                                  "derivation": None})
            seen_ev.add(key)

    # citations auto evidence
    for d in deliv_cit["dois"]:
        if d in src_cit["dois"]:
            bid = src_cit["dois"][d]
            blk = block_map.get(bid, {})
            pos = max(blk.get("text", "").find(d), 0)
            evidence_auto.append({"kind": "citation", "claim": sentence_for(dtext.find(d)),
                                  "identifier": d, "source_file": blk.get("file", ""),
                                  "block_id": bid, "quote": bookend(blk.get("text", ""), pos,
                                                                     pos + len(d), 100),
                                  "matched": "doi"})
        else:
            cited_any = any(d.lower() in (r.get("doi", "") or "").lower() for r in references)
            if cited_any:
                evidence_auto.append({"kind": "citation", "claim": sentence_for(dtext.find(d)),
                                      "identifier": d, "source_file": "", "block_id": "",
                                      "quote": "", "matched": "reference-entry"})
    for a in deliv_cit["arxiv"]:
        if a in src_cit["arxiv"]:
            bid = src_cit["arxiv"][a]
            blk = block_map.get(bid, {})
            pos = max(blk.get("text", "").find(a), 0)
            evidence_auto.append({"kind": "citation", "claim": sentence_for(dtext.find(a)),
                                  "identifier": a, "source_file": blk.get("file", ""),
                                  "block_id": bid, "quote": bookend(blk.get("text", ""), pos,
                                                                     pos + len(a), 100),
                                  "matched": "arxiv"})
    for ay in deliv_cit["author_year"]:
        surname, year = ay.rsplit(" ", 1)
        match_ref = None
        for r in references:
            fa = (r.get("first_author") or r.get("author") or "")
            ry = str(r.get("year") or "")
            if surname.lower() in fa.lower() and (not ry or ry == year):
                match_ref = r
                break
        pos = dtext.find(ay.split(" ")[0])
        ev = {"kind": "citation", "claim": sentence_for(max(pos, 0)), "identifier": ay,
              "source_file": "", "block_id": "", "quote": "", "matched": "reference-entry" if match_ref else "unresolved"}
        if match_ref:
            ev["reference_key"] = match_ref.get("key", "")
        evidence_auto.append(ev)

    # reference section numbers -> auto evidence from reference entries in materials
    if deliv_refs:
        for e in deliv_refs:
            citation_like = {"kind": "reference_entry", "claim": e["text"][:160],
                             "reference_number": e.get("number"), "source_file": "",
                             "block_id": "", "quote": "", "matched": "deliverable-reference"}
            # try to find title/author in a source block
            probe = e["text"][:60]
            for b in blocks:
                if probe and norm_ws(probe).lower() in norm_ws(b["text"]).lower():
                    citation_like.update({"source_file": b["file"], "block_id": b["id"],
                                          "quote": bookend(b["text"], 0, 0, 150), "matched": "source-text"})
                    break
            evidence_auto.append(citation_like)

    ledger = {
        "case_id": case_id,
        "deliverable": {
            "path": str(deliverable_path), "exists": deliverable_path.exists(),
            "chars": len(dtext), "words": count_words(dtext) if dtext else 0,
            "sentences": len(deliv_sentences), "numbers": deliv_numbers,
            "citations": deliv_cit, "reference_entries": deliv_refs,
        },
        "sources": {
            "block_count": len(blocks),
            "number_count": len(src_numbers),
            "distinct_values": len(src_values),
            "doi_count": len(src_cit["dois"]),
            "arxiv_count": len(src_cit["arxiv"]),
            "reference_count": len(references),
            "errors": materials.get("errors", []),
        },
        "references": references,
        "derivations": derivations,
        "untraceable_numbers": untraceable,
        "unit_mismatches": unit_mismatch,
        "evidence_auto": evidence_auto,
        "sentences": deliv_sentences[:2000],
    }
    write_json(work / "ledger.json", ledger)
    write_json(work / "evidence_auto.json", evidence_auto)
    write_json(work / "references.json", {"references": references,
                                          "deliverable_reference_entries": deliv_refs})
    print("LEDGER deliverable=%s exists=%s words=%s" % (
        deliverable_path, deliverable_path.exists(), ledger["deliverable"]["words"]))
    print("SOURCE blocks=%d numbers=%d distinct=%d refs=%d dois=%d" % (
        len(blocks), len(src_numbers), len(src_values), len(references), len(src_cit["dois"])))
    print("DELIVERABLE numbers=%d refs=%d citations=%d untraceable=%d unit_mismatch=%d" % (
        len(deliv_numbers), len(deliv_refs), len(deliv_cit["numeric"]) + len(deliv_cit["author_year"]),
        len(untraceable), len(unit_mismatch)))
    for u in untraceable[:10]:
        print("  UNTRACEABLE %s | %s" % (u["number"], u["context"][:120]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
