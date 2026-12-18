#!/usr/bin/env python3
"""Collect candidate symbols from MathML formulas and locate definition contexts in the text.

Usage: python3 symbol_extract.py --work /app/work

Outputs <work>/symbol_candidates.json:
  symbols[]: symbol, occurrences, formulas[], context_blocks[] (source_ref + snippet),
             unit_hints[], has_definition_cue
This is a *retrieval aid*: the agent still decides, per symbol, whether the paper
defines it (original_definition), allows a contextual inference, or only common
knowledge (must be flagged, never silently mixed in).
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from skillkit import norm_ws, read_json, write_json  # noqa: E402
from mathml_to_latex import FUNCS, local, parse_xml_bytes, symbol_atoms  # noqa: E402

CUE_RE = re.compile(
    r"(where|denotes?|represents?|is the|are the|is defined|are defined|defined as|stands for|"
    r"with\s+[A-Za-z]|已知|其中|表示|代表|为|称为|定义)",
    re.I,
)
UNIT_RE = re.compile(
    r"((?:µ|μ|u)?(?:mol|M|g|kg|mg|µg|μg|ng|L|mL|µL|μL|s|ms|min|h|d|K|°C|Pa|kPa|MPa|J|kJ|W|kW|eV|V|mV|A|mA|"
    r"Hz|kHz|MHz|GHz|N|m|cm|mm|nm|µm|μm|mm2|cm2|m2|m3|L2|mol/L|mol·L−1|mM|µM|μM|nM|pM|%|ppm|ppb|M−1|"
    r"S|cm−1|cm-1|g/mol|g·mol−1|L/mol|J/mol|J·mol−1|K−1|J·mol−1·K−1|daN|Da|kDa|°|rad|sr|rpm|g/L|mg/L|"
    r"mg·L−1|μg/mL|µg/mL|mL/min|L/min|mL·min−1|min−1|s−1|h−1|d−1|mol·L−1·s−1))(?![A-Za-z])"
)


def symbol_tokens(math_el):
    return symbol_atoms(math_el)


def symbol_variants(sym: str):
    """Text spellings that a MathML symbol may take in the article prose."""
    vs = [sym]
    m = re.match(r"^(.+?)_(.+)$", sym)
    if m:
        b, sub = m.groups()
        vs += [b + sub, b + " " + sub, b + "_{" + sub + "}", b + "\mathrm{" + sub + "}"]
    if "^" in sym:
        vs.append(sym.replace("^", ""))
    seen, out = set(), []
    for v in vs:
        if v not in seen:
            seen.add(v)
            out.append(v)
    return out


def windows(text: str, symbol: str, width: int = 170):
    res = []
    seen = set()
    for var in symbol_variants(symbol):
        pat = re.compile(r"(?<![A-Za-z0-9])" + re.escape(var) + r"(?![A-Za-z0-9])")
        for m in pat.finditer(text):
            i = m.start()
            snippet = norm_ws(text[max(0, i - width): i + len(var) + width])
            if snippet not in seen:
                seen.add(snippet)
                res.append(snippet)
                if len(res) >= 4:
                    return res
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    work = Path(args.work)
    raw = read_json(work / "formulas_raw.json", default={"formulas": []})
    mats = read_json(work / "materials.json", default={"documents": []})
    blocks = []
    for doc in mats.get("documents", []):
        for b in doc.get("blocks", []):
            blocks.append({"ref": f"{doc['rel']}#{b['id']}", "rel": doc["rel"], "text": b["text"]})

    syms: dict = {}
    for f in raw.get("formulas", []):
        root = parse_xml_bytes(f["mathml"].encode("utf-8"))
        if root is None:
            continue
        for s in symbol_tokens(root):
            entry = syms.setdefault(s, {"symbol": s, "occurrences": 0, "formulas": [], "context_blocks": [],
                                        "unit_hints": [], "has_definition_cue": False})
            entry["occurrences"] += 1
            if f["formula_id"] not in entry["formulas"]:
                entry["formulas"].append(f["formula_id"])

    for s, entry in syms.items():
        hits = []
        for b in blocks:
            if not any(v in b["text"] for v in symbol_variants(s)):
                continue
            ws = windows(b["text"], s)
            if not ws:
                continue
            cues = bool(CUE_RE.search(b["text"]))
            hits.append({"source_ref": b["ref"], "quote": ws[0], "has_cue": cues,
                         "units": sorted(set(UNIT_RE.findall(b["text"])))[:8]})
            if len(hits) >= 5:
                break
        hits.sort(key=lambda h: (not h["has_cue"],))
        entry["context_blocks"] = hits[:4]
        entry["has_definition_cue"] = any(h["has_cue"] for h in hits)
        units = set()
        for h in hits[:4]:
            units.update(h["units"])
        entry["unit_hints"] = sorted(units)

    out = {
        "count": len(syms),
        "symbols": list(syms.values()),
        "note": "context_blocks are verbatim snippets anchored to file#block; verify each definition before use.",
    }
    write_json(work / "symbol_candidates.json", out)
    print(f"SYMBOLS: {len(syms)}")
    for entry in out["symbols"]:
        flag = "cue" if entry["has_definition_cue"] else "no-cue"
        print(f"  {entry['symbol']!r} x{entry['occurrences']} formulas={entry['formulas']} [{flag}] "
              f"units={entry['unit_hints'][:4]} ctx={[h['source_ref'] for h in entry['context_blocks']]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
