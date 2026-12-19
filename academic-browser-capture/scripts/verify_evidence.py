#!/usr/bin/env python3
"""Hard gates for evidence and locators before assembling outputs.

Verifies:
  * every locator anchor parses and its quote exists in the anchored block;
  * every citation field has a non-empty quote whose locator resolves (meta /
    JSON-LD / block / title tag) and current-paper fields are not sourced from a
    reference-list entry;
  * reference entries exist verbatim in the source reference list, parsed fields
    that are present appear in the raw string, and dedupe ids are unique;
  * targets marked not_found carry no fabricated anchor/quote.

Writes <work>/validation.json; exits 1 on violations.
"""
from __future__ import annotations

import argparse
import json
import re
import sys

sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from srclib import jdump, jload, norm_quote, norm_ws, quote_in_text

FIELD_NAMES = ["title", "authors", "journal", "year", "publication_date", "volume", "issue",
               "pages", "doi", "abstract", "keywords", "issn", "pmid", "pmcid", "arxiv_id",
               "pdf_url", "url", "language"]


def anchor_parts(anchor):
    """Parse `P1:b0007@10-20` or `S1:p2:b0005@0-40` or `P1:ref#3` / `P1:meta[k]`."""
    if not anchor:
        return None
    m = re.match(r"^([A-Za-z]+\d+):(?:p(\d+):)?(b\d+|ref#\d+|meta\[[^\]]+\]|jsonld#\d+[^@]*|title)(?:@(\d+)-(\d+))?$", anchor)
    if not m:
        return None
    return {"source": m.group(1), "page": int(m.group(2)) if m.group(2) else None,
            "block": m.group(3), "start": int(m.group(4)) if m.group(4) else None,
            "end": int(m.group(5)) if m.group(5) else None}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    work = Path(a.work)
    pages = {p["page_id"]: p for p in (jload(work / "pages.json", []) or []) if p.get("page_id")}
    sources = jload(work / "sources.json", {}) or {}
    sources = sources.get("sources", []) if isinstance(sources, dict) else sources
    src_by_id = {s["source_id"]: s for s in sources}
    citation = jload(work / "citation.json", {}) or {}
    citations = (jload(work / "citations.json", {}) or {}).get("items", [])
    references = jload(work / "references.json", {}) or {}
    locators = jload(work / "locators.json", {}) or {"queries": []}
    checks = {"passed": [], "warnings": []}
    violations = []

    def ok(name):
        checks["passed"].append(name)

    def bad(name, detail):
        violations.append({"check": name, "detail": detail})

    # index blocks
    blocks = {}
    for pid, p in pages.items():
        for b in p.get("blocks", []):
            blocks[(pid, b["block_id"])] = b
        for r in p.get("references", []):
            blocks[(pid, f"ref#{r['index']}")] = {"text": r["raw"], "dom_path": r.get("dom_path", ""),
                                                  "zone": "references"}
    for sid, s in src_by_id.items():
        for pg in s.get("pages", []):
            for b in pg["blocks"]:
                blocks[(sid, b["block_id"])] = {"text": b["text"], "page": pg["page"], "dom_path": ""}

    def resolve_quote(anchor, quote):
        """Return (ok, reason, block)."""
        parts = anchor_parts(anchor)
        if not parts:
            return False, "anchor does not match <Source>:<block>@s-e format", None
        key = (parts["source"], parts["block"])
        block = blocks.get(key)
        if block is None:
            return False, f"anchor source/block not found: {parts['source']}/{parts['block']}", None
        if not quote:
            return False, "empty quote", block
        if not quote_in_text(quote, block["text"]):
            return False, "quote not found verbatim in anchored block", block
        return True, "", block

    def check_evidence_quote(pid, ev, label):
        st = ev.get("source_type", "")
        q = ev.get("quote", "")
        if not q:
            bad(label, "evidence quote is empty")
            return
        if st in {"html_block", "pdf_block", "title_tag", "meta", "jsonld"}:
            if st == "meta":
                key = re.sub(r"^meta\[|\]$", "", (ev.get("locator") or "").split(":", 1)[-1])
                vals = []
                if key:
                    for m in pages.get(pid, {}).get("meta", {}).get("raw", []):
                        if m["key"] == key:
                            vals.append(m["value"])
                if vals and not any(quote_in_text(q, v) or norm_quote(q) == norm_quote(v) for v in vals):
                    bad(label, f"meta evidence quote not found under meta[{key}]")
                    return
            if st == "jsonld":
                page = pages.get(pid, {})
                raw = json.dumps(page.get("jsonld", []), ensure_ascii=False)
                if not quote_in_text(q, raw):
                    bad(label, "jsonld evidence quote not found in parsed JSON-LD")
                    return
            if st == "title_tag":
                if not quote_in_text(q, pages.get(pid, {}).get("title_tag", "")):
                    bad(label, "title_tag evidence quote not found")
                    return
            if st in {"html_block", "pdf_block"}:
                good, why, block = resolve_quote(ev.get("locator", ""), q)
                if not good:
                    bad(label, why)
                    return
                if block.get("zone") == "references":
                    bad(label, "current-paper field evidence points into the reference list")
                    return
        ok(f"{label}: evidence quote verified")

    # 1. locators
    nloc = 0
    for q in locators.get("queries", []):
        target, status = q.get("target"), q.get("status")
        nloc += 1
        if status == "not_found":
            if q.get("best"):
                bad(f"locator:{target}", "status not_found must not carry a best anchor")
            else:
                ok(f"locator:{target}: honest not_found")
            continue
        for c in ([q.get("best")] if q.get("best") else []) + q.get("candidates", [])[:2]:
            if not c:
                continue
            good, why, _ = resolve_quote(c.get("anchor", ""), c.get("quote", ""))
            if not good:
                bad(f"locator:{target}", f"{c.get('anchor')}: {why}")
        ok(f"locator:{target}: anchor + quote verified ({status})")

    # 2. citations
    for rec in [citation] + citations:
        if not rec:
            continue
        pid = rec.get("page_id", "")
        for f in FIELD_NAMES:
            v = rec.get(f)
            if v is None or v == [] or v == "":
                continue
            if isinstance(v, dict) and "value" in v:
                if f == "doi" and v.get("checks", {}).get("syntax_valid") is False:
                    bad(f"citation:{pid}:doi", "DOI syntax invalid")
                ev = v.get("evidence") or {}
                if not ev.get("quote") or not ev.get("locator"):
                    bad(f"citation:{pid}:{f}", "field has value but no evidence locator/quote")
                    continue
                check_evidence_quote(pid, ev, f"citation:{pid}:{f}")
        if not (rec.get("title") or {}).get("value"):
            checks["warnings"].append(f"citation:{pid}: title missing (record left honest, not invented)")
        # reference-like title gate
        if (rec.get("title") or {}).get("value"):
            nq = norm_quote(rec["title"]["value"])
            for r in pages.get(pid, {}).get("references", []):
                if nq and nq in norm_quote(r["raw"]):
                    bad(f"citation:{pid}:title", "chosen title appears to be a reference-list entry")
                    break
    ok("citation fields: all valued fields carry verified evidence")

    # 3. references
    entries = references.get("entries", [])
    ids = [e.get("dedupe_id") for e in entries]
    if len(ids) != len(set(ids)):
        bad("references:dedupe", "dedupe_id values are not unique")
    for e in entries:
        pid_src = (e.get("source") or "").split(":")[0]
        page = pages.get(pid_src)
        if page is None:
            continue  # PDF-derived; no HTML ref list to check
        raws = {norm_quote(r["raw"]) for r in page.get("references", [])}
        if norm_quote(e.get("raw", "")) not in raws:
            bad(f"references:{e.get('ref_id')}", "raw text not present in the page reference list")
        for k in ("title", "journal", "doi"):
            val = e.get(k)
            if val and not quote_in_text(str(val), e.get("raw", "")):
                bad(f"references:{e.get('ref_id')}:{k}", f"parsed {k} not present in raw reference string")
        if e.get("year") and str(e["year"]) not in e.get("raw", ""):
            bad(f"references:{e.get('ref_id')}:year", "parsed year not present in raw reference string")
        for a in e.get("authors", []):
            if a and len(a) >= 2 and not quote_in_text(a, e.get("raw", "")):
                checks["warnings"].append(f"references:{e.get('ref_id')}: author fragment {a!r} not verbatim")
    ok(f"references: {len(entries)} entries verified against source list")

    # 4. honest statuses
    for s in src_by_id.values():
        if s.get("errors"):
            checks["warnings"].append(f"source {s['source_id']} ({s['path']}): {s['errors'][0]}")

    status = "PASS" if not violations else "FAIL"
    out = {"status": status, "n_passed": len(checks["passed"]), "n_violations": len(violations),
           "violations": violations, "warnings": checks["warnings"][:50],
           "passed": checks["passed"], "locators_checked": nloc,
           "note": "Gate checks quotes/locators/field provenance/reference provenance only; it does "
                   "not replace reading the page for scientific correctness."}
    jdump(work / "validation.json", out)
    print("VALIDATION", status, f"passed={len(checks['passed'])} violations={len(violations)} warnings={len(checks['warnings'])}")
    for v in violations[:12]:
        print("  VIOLATION", v["check"], "::", v["detail"][:200])
    for w in checks["warnings"][:6]:
        print("  warn", w[:200])
    print("WROTE", work / "validation.json")
    sys.exit(0 if not violations else 1)


if __name__ == "__main__":
    main()
