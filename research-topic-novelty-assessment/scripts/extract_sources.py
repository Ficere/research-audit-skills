#!/usr/bin/env python3
"""Extract block-anchored materials and normalize the case's research question,
proposal, records/sources, screening protocol, constraints and conflict hints."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from assesslib import (TEXT_EXT, DOC_EXT, flatten, now_iso, read_json, read_text,  # noqa: E402
                       sha256_file, write_json, write_text)


def doc_blocks(text, source, start_id):
    lines = text.splitlines()
    blocks, cur, cur_start = [], [], 1
    for i, line in enumerate(lines, 1):
        if line.strip():
            if not cur:
                cur_start = i
            cur.append(line)
        else:
            if cur:
                blocks.append((cur_start, i - 1, "\n".join(cur)))
                cur = []
    if cur:
        blocks.append((cur_start, len(lines), "\n".join(cur)))
    out = []
    for s, e, body in blocks:
        out.append({"id": f"b{start_id + len(out):04d}", "source": source,
                    "line_start": s, "line_end": e, "text": body, "chars": len(body)})
    return out


def find_tables(obj, prefix=""):
    out = []
    if isinstance(obj, list) and obj and all(isinstance(x, dict) for x in obj):
        out.append({"path": prefix, "rows": len(obj),
                    "columns": sorted({k for x in obj for k in x.keys()}),
                    "preview": obj[:3]})
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.extend(find_tables(v, f"{prefix}.{k}" if prefix else str(k)))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            out.extend(find_tables(v, f"{prefix}[{i}]"))
    return out


def find_key(obj, hints, prefix=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if any(h in str(k).lower() for h in hints):
                return (f"{prefix}.{k}" if prefix else str(k)), v
        for k, v in obj.items():
            got = find_key(v, hints, f"{prefix}.{k}" if prefix else str(k))
            if got:
                return got
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            got = find_key(v, hints, f"{prefix}[{i}]")
            if got:
                return got
    return None


def norm_items(v):
    if v is None:
        return []
    if isinstance(v, list):
        return [x if isinstance(x, dict) else {"text": str(x)} for x in v]
    if isinstance(v, dict):
        # if dict of lists/dicts, flatten into text entries
        return [v]
    if isinstance(v, str):
        return [{"text": v}]
    return [{"text": str(v)}]


def norm_records(raw, base_path):
    out = []
    for i, r in enumerate(raw):
        if not isinstance(r, dict):
            r = {"text": str(r)}
        rid = r.get("record_id") or r.get("recordId") or r.get("id") or r.get("rid") or f"R{i+1:02d}"
        sid = (r.get("source_id") or r.get("sourceId") or r.get("paper_id") or r.get("doc_id")
               or r.get("document_id") or rid)
        out.append({
            "record_id": str(rid), "source_id": str(sid),
            "title": r.get("title") or r.get("name") or r.get("paper_title") or "",
            "year": r.get("year") or r.get("publication_year"),
            "venue": r.get("venue") or r.get("journal") or r.get("conference"),
            "authors": r.get("authors") or r.get("author"),
            "locator": r.get("locator") or r.get("source_locator") or r.get("evidence_ref")
                       or f"case.json#{base_path}[{i}]",
            "raw": r,
        })
    return out


def title_hits(records, blocks):
    """For each record, suggest source blocks with overlapping title tokens."""
    stop = {"with", "from", "that", "this", "using", "based", "study", "analysis",
            "method", "methods", "approach", "results", "toward", "towards", "under"}
    for r in records:
        toks = {t.lower() for t in re.findall(r"[A-Za-z][A-Za-z0-9\-]{3,}", str(r.get("title", "")))}
        toks -= stop
        if not toks:
            continue
        scored = []
        for b in blocks:
            words = {t.lower() for t in re.findall(r"[A-Za-z][A-Za-z0-9\-]{3,}", b["text"])}
            score = len(toks & words)
            if score:
                scored.append((score, b["source"], b["id"]))
        scored.sort(reverse=True)
        r["candidate_locators"] = [f"{s}#{bid}" for _, s, bid in scored[:3]]
        if not r.get("candidate_locators"):
            r["candidate_locators"] = []


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    root, work = Path(a.input), Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    manifest = read_json(work / "input_manifest.json", {}) or {}
    files = manifest.get("files", [])
    if not files:
        files = [{"path": str(p.relative_to(root))} for p in sorted(root.rglob("*")) if p.is_file()]

    case = read_json(root / "case.json", {}) or {}
    facts = flatten(case) if isinstance(case, (dict, list)) else {}
    tables = find_tables(case) if isinstance(case, (dict, list)) else []

    # ---- block-anchor all text materials ----
    blocks, errors, mtxt = [], [], []
    next_id = 1
    for f in files:
        rel = f["path"]
        p = root / rel
        ext = p.suffix.lower()
        if ext in DOC_EXT:
            errors.append({"path": rel, "error": "binary document: extract text with runtime PDF/DOCX tool first"})
            continue
        if ext not in TEXT_EXT:
            continue
        if rel == "case.json":
            pretty = json.dumps(case, ensure_ascii=False, indent=2)
            bs = doc_blocks(pretty, rel, next_id)
            blocks.extend(bs)
            next_id += len(bs)
            mtxt.append(f"\n===== {rel} (json, pretty) =====\n")
            for b in bs:
                mtxt.append(f"[{b['id']}] {rel}:L{b['line_start']}-L{b['line_end']}\n{b['text']}\n")
            continue
        txt = read_text(p)
        if not txt.strip():
            errors.append({"path": rel, "error": "empty or unreadable"})
            continue
        bs = doc_blocks(txt, rel, next_id)
        blocks.extend(bs)
        next_id += len(bs)
        mtxt.append(f"\n===== {rel} =====\n")
        for b in bs:
            mtxt.append(f"[{b['id']}] {rel}:L{b['line_start']}-L{b['line_end']}\n{b['text']}\n")
    write_text(work / "materials.txt", "".join(mtxt))
    write_json(work / "materials.json", {"generated_at": now_iso(), "blocks": blocks,
                                         "errors": errors,
                                         "counts": {"blocks": len(blocks), "files": len(files)},
                                         "block_sources": sorted({b["source"] for b in blocks})})
    write_json(work / "facts.json", facts)
    write_json(work / "tables.json", tables)

    # ---- normalize case components ----
    question = None
    got = find_key(case, ["research_question", "researchquestion", "question", "topic", "problem_statement"])
    if got:
        question = {"path": got[0], "value": got[1]}
    proposal = []
    for hint in ("proposal", "idea", "hypothesis", "contribution", "novelty_claim", "novelty_claims", "claim"):
        g = find_key(case, [hint])
        if g:
            for it in norm_items(g[1]):
                it = dict(it)
                it.setdefault("_path", g[0])
                proposal.append(it)
            if proposal:
                break
    raw_records, rec_base = None, None
    if isinstance(case, dict):
        for k in ("records", "literature_records", "literature", "corpus", "papers",
                  "documents", "evidence_records", "evidence", "items"):
            if isinstance(case.get(k), list):
                raw_records, rec_base = case[k], k
                break
    if raw_records is None:
        g = find_key(case, ["records", "literature", "corpus", "papers"])
        if g and isinstance(g[1], list):
            raw_records, rec_base = g[1], g[0]
    raw_records = raw_records or []
    records = norm_records(raw_records, rec_base or "records")
    title_hits(records, blocks)

    raw_sources, src_base = None, None
    if isinstance(case, dict):
        for k in ("sources", "source_files", "corpus_sources", "documents"):
            if isinstance(case.get(k), list) and not (k == "documents" and raw_records and case.get(k) is not raw_records):
                raw_sources, src_base = case[k], k
                break
    raw_sources = raw_sources or []
    if raw_sources and raw_records and raw_sources is raw_records:
        raw_sources = []
    sources = []
    for i, s in enumerate(raw_sources):
        if not isinstance(s, dict):
            s = {"name": str(s)}
        sources.append({
            "source_id": str(s.get("source_id") or s.get("id") or s.get("doc_id") or f"S{i+1:02d}"),
            "title": s.get("title") or s.get("name") or "",
            "type": s.get("type") or s.get("kind"),
            "path": s.get("path") or s.get("file") or s.get("location"),
            "status": s.get("status") or "present",
            "locator": (s.get("locator") or (f"case.json#{src_base}[{i}]" if src_base else f"case.json#sources[{i}]")),
            "raw": s,
        })

    protocol = None
    for hint in ("screening_protocol", "screening", "search_protocol", "protocol", "eligibility"):
        g = find_key(case, [hint])
        if g:
            protocol = {"path": g[0], "raw": g[1]}
            break
    if protocol is None:
        inc = find_key(case, ["inclusion_criteria", "include_criteria", "inclusion"])
        exc = find_key(case, ["exclusion_criteria", "exclude_criteria", "exclusion"])
        if inc or exc:
            protocol = {"path": (inc or exc)[0], "raw": {}, "include": (inc or {}).get(1),
                        "exclude": (exc or {}).get(1)}

    constraints = []
    for hint in ("constraints", "feasibility", "resources", "budget", "prerequisites", "conditions"):
        g = find_key(case, [hint])
        if g and g[1] is not None:
            constraints = norm_items(g[1])
            for c in constraints:
                c["_path"] = g[0]
            constraints_path = g[0]
            break
    else:
        constraints_path = None

    conflicts_hint = None
    g = find_key(case, ["conflicts", "opposing", "contradict", "counter_evidence", "conflicting"])
    if g:
        conflicts_hint = {"path": g[0], "raw": g[1]}

    write_json(work / "records.json", {
        "generated_at": now_iso(), "records": records, "sources": sources,
        "protocol": protocol, "constraints": constraints, "constraints_path": constraints_path,
        "conflicts_hint": conflicts_hint, "question": question, "proposal": proposal,
    })
    hints = {
        "question": question, "proposal": proposal, "protocol": protocol,
        "constraints": constraints, "constraints_path": constraints_path,
        "conflicts_hint": conflicts_hint,
        "record_ids": [r["record_id"] for r in records],
        "source_ids": [s["source_id"] for s in sources],
    }
    write_json(work / "hints.json", hints)

    print("EXTRACT " + json.dumps({
        "blocks": len(blocks), "records": len(records), "record_ids": [r["record_id"] for r in records][:20],
        "sources": len(sources), "protocol": bool(protocol), "constraints": len(constraints),
        "question": bool(question), "proposal_items": len(proposal),
        "conflicts_hint": bool(conflicts_hint),
        "record_field_keys": sorted({k for r in records for k in r["raw"].keys()})[:30],
        "errors": errors,
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
