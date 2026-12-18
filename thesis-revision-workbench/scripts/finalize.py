#!/usr/bin/env python3
"""finalize.py — validate the revision workspace and assemble reviewable deliverables.

Usage:
  python3 finalize.py --work /app/work --input /input --out /app/output [--strict] [--pdf]

Writes (text-only unless --pdf with a local converter):
  original_manuscript.md, revised_manuscript.md, change_log.json, evidence_map.json,
  preserved_facts.json, version_diff.json, export_preview.html, deliverable_manifest.json,
  result.json (case_id + every output_contract field).

Exit codes: 0 deliverables written (status may be partial); 2 --strict and status != ok.
"""
from __future__ import annotations

import argparse
import difflib
import html
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mslib  # noqa: E402
import revision  # noqa: E402

SCHEMA = "thesis-revision-workbench/v1"


def accepted_by_block(changes):
    out = {}
    for c in changes:
        if c.get("status") == "accepted":
            out.setdefault(c["target_block_id"], []).append({
                "change_id": c["id"],
                "text": c["annotation"],
                "rationale": c.get("rationale") or "",
                "evidence": c.get("evidence", []),
            })
    return out


def render_diff(s1, s2):
    b1 = {b["id"]: b for b in s1["blocks"]}
    b2 = {b["id"]: b for b in s2["blocks"]}
    modified, added, removed = [], [], []
    for bid in sorted(set(b1) | set(b2), key=lambda x: (b1.get(x, b2.get(x, {})).get("order", 0), x)):
        if bid not in b1:
            added.append({"block_id": bid})
        elif bid not in b2:
            removed.append({"block_id": bid})
        elif b1[bid]["text"] != b2[bid]["text"]:
            modified.append({"block_id": bid, "before_sha256": b1[bid]["text_sha256"], "after_sha256": b2[bid]["text_sha256"]})
    c1 = {c["id"]: c for c in s1["changes"]}
    c2 = {c["id"]: c for c in s2["changes"]}
    status_delta = []
    for cid, c in c2.items():
        if cid in c1 and c1[cid]["status"] != c["status"]:
            status_delta.append({"change_id": cid, "from": c1[cid]["status"], "to": c["status"], "target": c.get("target_id")})
    ann_added = [c["id"] for c in s2["changes"] if c["status"] == "accepted" and (c["id"] not in c1 or c1[c["id"]]["status"] != "accepted")]
    ann_removed = [c["id"] for c in s1["changes"] if c["status"] == "accepted" and (c["id"] not in c2 or c2[c["id"]]["status"] != "accepted")]
    md1 = mslib.blocks_to_markdown(s1["blocks"], accepted_by_block(s1["changes"])).splitlines()
    md2 = mslib.blocks_to_markdown(s2["blocks"], accepted_by_block(s2["changes"])).splitlines()
    udiff = list(difflib.unified_diff(md1, md2, fromfile=s1["version"], tofile=s2["version"], lineterm="", n=2))
    return {
        "from": s1["version"],
        "to": s2["version"],
        "blocks_modified": modified,
        "blocks_added": added,
        "blocks_removed": removed,
        "change_status_delta": status_delta,
        "annotations_added": sorted(ann_added),
        "annotations_removed": sorted(ann_removed),
        "manuscript_changed": md1 != md2,
        "unified_diff": udiff,
    }


def html_preview(case_id, state, snap, status, contract, uncertainties, out_dir):
    by_block = accepted_by_block(snap["changes"])
    parts = []
    for b in snap["blocks"]:
        kind = b["kind"]
        txt = html.escape(b["text"]).replace("\n", "<br/>")
        if kind == "heading":
            lvl = min(6, max(1, int(b.get("level") or 1)))
            parts.append(f'<h{lvl} id="{html.escape(b["id"])}" data-block="{html.escape(b["id"])}">{txt}</h{lvl}>')
        elif kind == "code":
            parts.append(f'<pre data-block="{html.escape(b["id"])}"><code>{html.escape(b["text"])}</code></pre>')
        elif kind == "formula":
            parts.append(f'<pre class="formula" data-block="{html.escape(b["id"])}">{html.escape(b["text"])}</pre>')
        elif kind == "table":
            parts.append(f'<pre class="table" data-block="{html.escape(b["id"])}">{html.escape(b["text"])}</pre>')
        elif kind == "list":
            parts.append(f'<div class="list" data-block="{html.escape(b["id"])}">{txt}</div>')
        else:
            parts.append(f'<p data-block="{html.escape(b["id"])}">{txt}</p>')
        for ann in by_block.get(b["id"], []):
            ev = "".join(
                f'<li><code>{html.escape(e["block_id"])}</code> — “{html.escape(e["quote"])}”</li>' for e in ann.get("evidence", [])
            )
            parts.append(
                f'<aside class="editorial" data-change="{html.escape(ann["change_id"])}">'
                f'<div class="badge">Editorial annotation · {html.escape(ann["change_id"])} · not part of the original source</div>'
                f'<div class="ann-text">{html.escape(ann["text"]).replace(chr(10), "<br/>")}</div>'
                f'<div class="ann-meta">Target <code>{html.escape(b["id"])}</code>'
                f'{(" · Rationale: " + html.escape(ann["rationale"])) if ann.get("rationale") else ""}</div>'
                f'<ul class="evidence">{ev}</ul></aside>'
            )
    uncertainty_items = "".join(f"<li>{html.escape(str(u))}</li>" for u in uncertainties) or "<li>None recorded.</li>"
    toc = "".join(
        f'<li><a href="#{html.escape(b["id"])}">{html.escape(b["text"])}</a></li>'
        for b in snap["blocks"] if b["kind"] == "heading"
    )
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"/>
<title>{html.escape(str(case_id))} — revised manuscript preview</title>
<style>
:root{{--ink:#1b1f24;--muted:#5b6570;--line:#d8dee5;--accent:#0b5fff;--ann:#fff8e1;--ann-line:#e0a800;}}
*{{box-sizing:border-box}} body{{margin:0;font:16px/1.65 Georgia,"Noto Serif CJK SC","Songti SC",serif;color:var(--ink);background:#f6f7f9}}
header{{background:#fff;border-bottom:1px solid var(--line);padding:26px 8vw 18px}} header h1{{margin:0 0 6px;font-size:23px}}
.meta{{color:var(--muted);font-size:13px}} .layout{{display:grid;grid-template-columns:230px minmax(0,1fr);gap:32px;max-width:1180px;margin:0 auto;padding:28px 24px 60px}}
nav{{position:sticky;top:16px;align-self:start;font:13px/1.5 system-ui,sans-serif;background:#fff;border:1px solid var(--line);border-radius:8px;padding:14px 16px;max-height:82vh;overflow:auto}}
nav h2{{font-size:12px;text-transform:uppercase;letter-spacing:.08em;color:var(--muted);margin:0 0 8px}} nav ul{{margin:0;padding-left:16px}} nav li{{margin:3px 0}}
main{{background:#fff;border:1px solid var(--line);border-radius:8px;padding:40px 54px;min-width:0}}
main h1,main h2,main h3{{font-family:system-ui,"Noto Sans CJK SC",sans-serif;line-height:1.3}} main pre{{white-space:pre-wrap;font:13px/1.5 ui-monospace,Menlo,monospace;background:#f4f6f8;padding:10px;border-radius:6px}}
p{{margin:0 0 1em}} .editorial{{margin:6px 0 20px;background:var(--ann);border-left:4px solid var(--ann-line);padding:12px 16px;border-radius:0 6px 6px 0}}
.badge{{font:600 12px/1.4 system-ui,sans-serif;color:#7a5b00;text-transform:uppercase;letter-spacing:.04em;margin-bottom:6px}}
.ann-meta{{font:12px/1.5 system-ui,sans-serif;color:var(--muted);margin-top:6px}} .evidence{{font:12px/1.5 system-ui,sans-serif;color:#4a4f55;margin:6px 0 0;padding-left:18px}}
.status-ok{{color:#176c2d}} .status-partial{{color:#9a5b00}} .notes{{font:13px/1.5 system-ui,sans-serif;background:#eef4ff;border:1px solid #c9dcff;border-radius:8px;padding:12px 16px;margin-top:18px}}
@media print{{body{{background:#fff}} nav{{display:none}} .layout{{display:block;padding:0}} main{{border:0;padding:0}}}}
</style></head><body>
<header><h1>{html.escape(str(case_id))} · Revised manuscript preview</h1>
<div class="meta">Version {html.escape(snap["version"])} · Status <strong class="status-{html.escape(status)}">{html.escape(status)}</strong> · editorial annotations are marked blocks and are <em>not</em> part of the original source · editable Markdown in <code>revised_manuscript.md</code></div></header>
<div class="layout"><nav><h2>Contents</h2><ul>{toc or "<li>(no headings)</li>"}</ul></nav>
<main>{''.join(parts)}
<section class="notes"><strong>Uncertainties / manual confirmations</strong><ul>{uncertainty_items}</ul></section></main></div>
</body></html>
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--input", default="/input")
    ap.add_argument("--out", default="/app/output")
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--pdf", action="store_true", help="also try an HTML->PDF export when a converter is installed")
    a = ap.parse_args()
    work = Path(a.work)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    state, snap = revision.load_state(work), None
    state = revision.load_state(work)
    snap = revision.load_snapshot(work, state["current_version"])
    v_first = state["versions"][0]["id"]
    s0 = revision.load_snapshot(work, v_first)
    facts = mslib.read_json(work / "case_facts.json", {}) or {}
    case = mslib.read_json(Path(a.input) / "case.json", {}) or {}
    case_id = state.get("case_id") or facts.get("case_id") or case.get("case_id") or "UNKNOWN"
    tags = [(b["id"], b["text_sha256"]) for b in snap["blocks"]]
    if not snap["blocks"]:
        print(json.dumps({"ok": False, "error": {"code": "E_EMPTY_WORKSPACE"}}))
        return 2
    # 1) original text must be byte-identical to the first snapshot (annotations never edit source text)
    s0_text = {b["id"]: b["text_sha256"] for b in s0["blocks"]}
    cur_text = {b["id"]: b["text_sha256"] for b in snap["blocks"]}
    mutated = [bid for bid, sha in cur_text.items() if s0_text.get(bid) != sha]
    if mutated:
        print(json.dumps({"ok": False, "error": {"code": "E_BLOCK_MUTATED", "detail": mutated[:20]}}))
        return 2
    # 2) accepted annotations must carry quotes that still verify against the source blocks
    bmap = {b["id"]: b for b in snap["blocks"]}
    bad_quotes = []
    for c in snap["changes"]:
        if c["status"] == "accepted":
            for ev in c.get("evidence", []):
                if ev.get("block_id") not in bmap or not mslib.quote_in_text(ev.get("quote", ""), bmap[ev["block_id"]]["text"]):
                    bad_quotes.append({"change_id": c["id"], "block_id": ev.get("block_id")})
    if bad_quotes:
        print(json.dumps({"ok": False, "error": {"code": "E_EVIDENCE_DRIFT", "detail": bad_quotes}}))
        return 2
    # 3) coverage
    target_ids = state.get("target_ids") or []
    target_map = state.get("target_map") or {}
    accepted = [c for c in snap["changes"] if c["status"] == "accepted"]
    accepted_targets = {}
    for c in accepted:
        accepted_targets.setdefault(c["target_id"], []).append(c["id"])
    unresolved_targets = [t for t in target_ids if t not in target_map]
    uncovered = [t for t in target_ids if t not in accepted_targets]
    uncertainties = []
    unc_file = mslib.read_json(work / "uncertainties.json", None)
    if isinstance(unc_file, list):
        uncertainties.extend(unc_file)
    elif isinstance(unc_file, dict):
        uncertainties.extend(unc_file.get("uncertainties", []) or [])
    if unresolved_targets:
        uncertainties.append({"type": "unresolved_targets", "detail": unresolved_targets,
                              "note": "Target ids were not found as paragraph ids or unique occurrences; supply --target-map on import."})
    if uncovered and target_ids:
        uncertainties.append({"type": "target_without_accepted_annotation", "detail": uncovered,
                              "note": "Either still proposed/rejected or not yet annotated."})
    status = "ok" if (not unresolved_targets and not uncovered and accepted) else "partial"
    if not target_ids and not accepted:
        status = "partial"
        uncertainties.append({"type": "no_accepted_annotation", "detail": "No accepted annotation in the current version."})

    original_md = mslib.blocks_to_markdown(s0["blocks"])
    revised_md = mslib.blocks_to_markdown(snap["blocks"], accepted_by_block(snap["changes"]))
    mslib.write_text(out / "original_manuscript.md", original_md)
    mslib.write_text(out / "revised_manuscript.md", revised_md)

    # preserved facts
    target_details = []
    for tid in target_ids:
        bid = target_map.get(tid)
        b = bmap.get(bid)
        target_details.append({
            "target_id": tid,
            "block_id": bid,
            "resolved": bool(b),
            "original_text": b["text"] if b else None,
            "text_sha256": b["text_sha256"] if b else None,
            "accepted_annotations": accepted_targets.get(tid, []),
            "numbers": mslib.numbers_with_units(b["text"]) if b else [],
            "citations": mslib.citation_tokens(b["text"]) if b else [],
            "cross_refs": mslib.xref_tokens(b["text"]) if b else [],
        })
        if b:
            assert b["text"] in revised_md or mslib.norm_ws(b["text"]) in mslib.norm_ws(revised_md)
    preserved = {
        "case_id": case_id,
        "workorder_id": state.get("workorder_id"),
        "policy": "Every original block is retained with its original text; annotations are appended as clearly marked editorial blocks and never rewrite source text.",
        "original_blocks": len(s0["blocks"]),
        "current_blocks": len(snap["blocks"]),
        "blocks_mutated": len(mutated),
        "original_manuscript_sha256": mslib.sha256_text(original_md),
        "revised_manuscript_sha256": mslib.sha256_text(revised_md),
        "targets": target_details,
        "block_hashes": [{"block_id": b["id"], "sha256": b["text_sha256"], "kind": b["kind"]} for b in snap["blocks"]],
    }
    mslib.write_json(out / "preserved_facts.json", preserved)

    # evidence map
    ev_entries = []
    for c in snap["changes"]:
        if c["status"] != "accepted":
            continue
        ev_entries.append({
            "claim_id": c["id"],
            "target_id": c["target_id"],
            "target_block_id": c["target_block_id"],
            "claim_kind": "editorial_annotation",
            "not_original_source": True,
            "annotation": c["annotation"],
            "rationale": c.get("rationale") or "",
            "evidence": c.get("evidence", []),
            "source": "supplied manuscript only",
        })
    evidence = {
        "case_id": case_id,
        "version": snap["version"],
        "policy": "Each accepted editorial annotation is a new, labelled claim; its factual basis is one or more exact quotations from supplied blocks. No external or fabricated facts are added.",
        "entries": ev_entries,
        "all_quotes_verified": not bad_quotes,
        "rejected_or_proposed_withheld": [
            {"change_id": c["id"], "status": c["status"], "target": c["target_id"], "annotation": c["annotation"]}
            for c in snap["changes"] if c["status"] != "accepted"
        ],
    }
    mslib.write_json(out / "evidence_map.json", evidence)

    # change log
    fault_receipts = mslib.read_json(work / "revision" / "fault_receipts.json", None)
    import_receipt = mslib.read_json(work / "revision" / "import_receipt.json", None)
    audit = mslib.read_json(work / "audit.json", None)
    change_log = {
        "case_id": case_id,
        "workorder_id": state.get("workorder_id"),
        "versions": state.get("versions", []),
        "current_version": snap["version"],
        "changes": [
            {
                "id": c["id"], "type": c["type"], "target_id": c["target_id"], "target_block_id": c["target_block_id"],
                "status": c["status"], "annotation": c["annotation"], "rationale": c.get("rationale") or "",
                "evidence": [{k: ev.get(k) for k in ("block_id", "quote", "verified", "quote_sha256")} for ev in c.get("evidence", [])],
                "created_at": c.get("created_at"), "created_by": c.get("created_by"),
                "decided_at": c.get("decided_at"), "decided_by": c.get("decided_by"),
                "decision_reason": c.get("decision_reason"), "history": c.get("history", []),
            }
            for c in snap["changes"]
        ],
        "accepted": [c["id"] for c in snap["changes"] if c["status"] == "accepted"],
        "rejected": [c["id"] for c in snap["changes"] if c["status"] == "rejected"],
        "proposed": [c["id"] for c in snap["changes"] if c["status"] == "proposed"],
        "manual_confirmations": uncertainties,
        "receipts": {
            "import": {"version": import_receipt.get("version"), "files": import_receipt.get("manuscript_files"),
                       "target_resolution": import_receipt.get("target_resolution")} if import_receipt else None,
            "fault_injection": {"records": len(fault_receipts.get("receipts", [])),
                                "all_unchanged": all(r.get("all_unchanged") for r in fault_receipts.get("receipts", []))} if fault_receipts else None,
            "audit": {"findings": len(audit.get("findings", []))} if audit else None,
        },
    }
    mslib.write_json(out / "change_log.json", change_log)

    # version diff
    diff = render_diff(s0, snap)
    mslib.write_json(out / "version_diff.json", diff)

    # uncertainties file + preview
    mslib.write_json(out / "uncertainties.json", {"case_id": case_id, "status": status, "uncertainties": uncertainties})
    preview = html_preview(case_id, state, snap, status, facts.get("output_contract") or case.get("output_contract") or {}, uncertainties, out)
    mslib.write_text(out / "export_preview.html", preview)
    pdf_note = None
    if a.pdf:
        converter = None
        for name in ("weasyprint", "pandoc"):
            exe = shutil.which(name)
            if exe:
                converter = (name, exe)
                break
        if converter and converter[0] == "weasyprint":
            r = subprocess.run([converter[1], str(out / "export_preview.html"), str(out / "export_preview.pdf")], capture_output=True)
            pdf_note = "export_preview.pdf written" if r.returncode == 0 else "weasyprint failed; HTML preview retained"
        elif converter and converter[0] == "pandoc":
            r = subprocess.run([converter[1], str(out / "export_preview.html"), "-o", str(out / "export_preview.pdf")], capture_output=True)
            pdf_note = "export_preview.pdf written" if r.returncode == 0 else "pandoc failed; HTML preview retained"
        else:
            pdf_note = "no HTML->PDF converter installed; export_preview.html is the rendered preview"
        if pdf_note:
            uncertainties.append({"type": "pdf_export_note", "detail": pdf_note})

    # manifest + result.json
    manifest = {}
    for p in sorted(out.iterdir()):
        if p.is_file() and p.name not in ("deliverable_manifest.json", "result.json"):
            manifest[p.name] = {"bytes": p.stat().st_size, "sha256": mslib.sha256_file(p)}
    mslib.write_json(out / "deliverable_manifest.json", {"case_id": case_id, "files": manifest})

    deliverable_value = {
        "path": "revised_manuscript.md",
        "format": "markdown (editable)",
        "original": "original_manuscript.md",
        "preview": "export_preview.html",
        "accepted_annotations": len(accepted),
        "blocks": len(snap["blocks"]),
        "editorial_changes_marked_not_original": True,
    }
    preserved_value = {
        "file": "preserved_facts.json",
        "original_blocks": len(s0["blocks"]),
        "blocks_mutated": 0,
        "targets": [{"target_id": t["target_id"], "block_id": t["block_id"], "resolved": t["resolved"],
                     "numbers": t["numbers"], "citations": t["citations"], "cross_refs": t["cross_refs"]} for t in target_details],
        "summary": "All original paragraphs, tables, formulas, headings and citations are retained verbatim; annotations are separate labelled editorial blocks.",
    }
    evidence_value = {
        "file": "evidence_map.json",
        "entries": len(ev_entries),
        "all_quotes_verified": True,
        "summary": [{"claim_id": e["claim_id"], "target": e["target_id"], "evidence_blocks": [x["block_id"] for x in e["evidence"]]} for e in ev_entries],
    }
    change_value = {
        "file": "change_log.json",
        "changes_total": len(snap["changes"]),
        "accepted": change_log["accepted"],
        "rejected": change_log["rejected"],
        "proposed": change_log["proposed"],
        "versions_total": len(state.get("versions", [])),
        "current_version": snap["version"],
    }
    contract = facts.get("output_contract") or case.get("output_contract") or {}
    result = {
        "case_id": case_id,
        "status": status,
        "version": snap["version"],
        "summary": {
            "targets": target_ids,
            "targets_covered": sorted(accepted_targets),
            "accepted_annotations": len(accepted),
            "proposed": len([c for c in snap["changes"] if c["status"] == "proposed"]),
            "rejected": len([c for c in snap["changes"] if c["status"] == "rejected"]),
            "blocks": len(snap["blocks"]),
            "original_blocks_mutated": 0,
            "all_evidence_verified": True,
            "preview": "export_preview.html",
            "pdf_export": pdf_note,
        },
        "uncertainties": uncertainties,
        "files": sorted(manifest),
    }
    alias = {
        "case_id": case_id,
        "deliverable": deliverable_value,
        "preserved_facts": preserved_value,
        "evidence_map": evidence_value,
        "change_log": change_value,
        "status": status,
        "uncertainties": uncertainties,
    }
    extra = mslib.read_json(work / "contract_extra.json", {}) or {}
    if not isinstance(contract, dict) or not contract:
        contract = {k: k for k in ("case_id", "deliverable", "preserved_facts", "evidence_map", "change_log")}
    for key in contract:
        if key == "case_id":
            result["case_id"] = case_id
        elif key in alias:
            result[key] = alias[key]
        elif key in extra:
            result[key] = extra[key]
        else:
            lower = key.lower()
            if any(w in lower for w in ("deliverable", "manuscript", "result", "artifact", "output", "draft", "chapter")):
                result[key] = deliverable_value
            elif "evidence" in lower or "source" in lower or "citation" in lower:
                result[key] = evidence_value
            elif "change" in lower or "version" in lower or "diff" in lower:
                result[key] = change_value
            elif "preserv" in lower or "fact" in lower:
                result[key] = preserved_value
            elif "uncertain" in lower or "limit" in lower or "manual" in lower:
                result[key] = uncertainties
            else:
                result[key] = {"status": "not_provided_by_workflow", "note": "see deliverable_manifest.json", "available_files": sorted(manifest)}
    mslib.write_json(out / "result.json", result)
    # bytes check on text outputs
    print("FINALIZE " + json.dumps({"ok": True, "status": status, "out": str(out), "files": len(manifest) + 2,
                                    "accepted": len(accepted), "uncovered": uncovered, "unresolved": unresolved_targets,
                                    "pdf": pdf_note}, ensure_ascii=False))
    if a.strict and status != "ok":
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
