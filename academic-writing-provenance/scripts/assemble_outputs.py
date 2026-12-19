#!/usr/bin/env python3
"""Assemble /app/output from work/ artifacts. Always writes result.json with every
output_contract field, even when the deliverable or verification is missing.

Files written to output:
  deliverable.md, evidence_map.json, change_log.json, uncertainties.json,
  sources.json, references.json, verification.json, result.json (+ contract-named copies)
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (ensure_dir, norm_change_item, norm_evidence_item, norm_uncertainty_item,  # noqa: E402
                    norm_ws, parse_args, read_json, sha256_file, write_json)

SKILL_NAME = "academic-writing-provenance"
SKILL_VERSION = "1.0.0"
KNOWN_FIELD_FILES = {
    "deliverable": "deliverable.md",
    "evidence_map": "evidence_map.json",
    "fact_sources": "evidence_map.json",
    "source_map": "evidence_map.json",
    "change_log": "change_log.json",
    "changes": "change_log.json",
    "uncertainties": "uncertainties.json",
    "sources": "sources.json",
    "source_files": "sources.json",
    "references": "references.json",
    "verification": "verification.json",
    "verify_report": "verification.json",
    "references": "references.json",
    "reference_list": "references.json",
    "bib": "references.json",
}
WRITING_HINT = re.compile(r"deliver|manuscript|draft|text|article|writing|rewrite|revised|"
                          r"translation|abstract|summary|output|document|final", re.I)


def load_items(path, keys):
    data = read_json(path, None)
    if data is None:
        return []
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for k in keys:
            if isinstance(data.get(k), list):
                return data[k]
    return []


def merge_evidence(agent_ev, auto_ev):
    merged, seen = [], {}
    for item in list(agent_ev) + list(auto_ev):
        if not isinstance(item, dict):
            continue
        kind = item.get("kind", "")
        if kind == "number" and (item.get("value") is not None or item.get("number")):
            key = ("number", str(item.get("value", item.get("number"))))
        elif kind in ("citation",) and item.get("identifier"):
            key = ("citation", str(item["identifier"]))
        elif kind == "reference_entry":
            key = ("refentry", str(item.get("reference_number")), str(item.get("claim", ""))[:60])
        else:
            key = ("item", str(item.get("block_id", "")), str(item.get("claim", ""))[:80],
                   str(item.get("quote", ""))[:80])
        if key in seen:
            # agent item wins; copy missing auto provenance fields if agent lacks them
            if item.get("matched") and not seen[key].get("matched"):
                seen[key]["matched"] = item["matched"]
            if item.get("quote") and not seen[key].get("quote"):
                seen[key]["quote"] = item["quote"]
            if item.get("block_id") and not seen[key].get("block_id"):
                seen[key]["block_id"] = item["block_id"]
                seen[key]["source_file"] = item.get("source_file", "")
            continue
        seen[key] = dict(item)
        merged.append(seen[key])
    return merged


def safe_name(name):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", str(name)).strip("._") or "field"


def main():
    opts, _ = parse_args()
    input_dir = Path(opts.get("input", "/input"))
    work = ensure_dir(opts.get("work", "/app/work"))
    out = ensure_dir(opts.get("output", "/app/output"))
    manifest = read_json(work / "input_manifest.json", {}) or {}
    case = read_json(work / "case.json", {}) or read_json(input_dir / "case.json", {}) or {}
    if not isinstance(case, dict):
        case = {}
    plan = read_json(work / "writing_plan.json", {}) or {}
    ledger = read_json(work / "ledger.json", {}) or {}
    verify = read_json(work / "verify_report.json", None)
    materials = read_json(work / "materials.json", {}) or {}
    auto_ev = read_json(work / "evidence_auto.json", []) or []
    references = read_json(work / "references.json", {}) or {}

    case_id = manifest.get("case_id") or case.get("case_id") or "UNKNOWN"
    contract = manifest.get("output_contract") or []
    if not contract:
        for key in ("output_contract",):
            raw = case.get(key)
            if isinstance(raw, list):
                contract = [str(x) for x in raw]
            elif isinstance(raw, dict):
                contract = [str(k) for k in raw.keys()]
        if not contract:
            contract = ["case_id", "status", "deliverable", "evidence_map", "change_log",
                        "uncertainties"]
    limitations = []

    # ---------------- deliverable
    dpath = work / "deliverable.md"
    if opts.get("deliverable"):
        p = Path(opts["deliverable"])
        dpath = p if p.is_absolute() else work / p
    if not dpath.exists() and (work / "deliverable.txt").exists():
        dpath = work / "deliverable.txt"
    dtext = dpath.read_text(encoding="utf-8", errors="replace") if dpath.exists() else ""
    deliv_name = "deliverable.md"
    if dtext.strip():
        (out / deliv_name).write_text(dtext, encoding="utf-8")
        raw_custom = str(plan.get("deliverable_output_name") or "").strip()
        custom = safe_name(raw_custom) if raw_custom else ""
        if custom and custom != deliv_name:
            (out / custom).write_text(dtext, encoding="utf-8")
    else:
        limitations.append("deliverable missing: no manuscript/rewrite text was produced")

    # ---------------- evidence map
    agent_ev = load_items(work / "evidence_map.json", ("items", "evidence_map", "claims", "entries"))
    agent_ev = [norm_evidence_item(x) for x in agent_ev]
    evidence = merge_evidence(agent_ev, auto_ev)
    write_json(out / "evidence_map.json", {
        "case_id": case_id, "count": len(evidence),
        "auto_count": sum(1 for e in evidence if e.get("matched") in
                          ("exact-value", "derived", "doi", "arxiv", "source-text", "declared-new")),
        "agent_count": len(agent_ev),
        "items": evidence,
        "schema": "evidence item = {claim, source_file, block_id, quote, kind, [number], [identifier]}",
    })

    # ---------------- change log
    changes = load_items(work / "change_log.json", ("changes", "items", "change_log",
                                                     "change_records", "entries"))
    changes = [norm_change_item(x) for x in changes]
    if not changes:
        limitations.append("change_log empty: no edit/decision record supplied")
    write_json(out / "change_log.json", {
        "case_id": case_id, "count": len(changes),
        "items": changes,
        "note": "before/after are verbatim; locator points to source block or deliverable section",
    })

    # ---------------- uncertainties
    uncertainties = load_items(work / "uncertainties.json",
                               ("uncertainties", "items", "open_questions", "entries"))
    uncertainties = [norm_uncertainty_item(x) for x in uncertainties]
    mat_errors = materials.get("errors") or []
    if mat_errors and not any(any(e[:20] in json.dumps(u, ensure_ascii=False) for u in uncertainties)
                              for e in mat_errors):
        for e in mat_errors[:10]:
            uncertainties.append({"item": e, "type": "missing_material",
                                  "detail": "material extraction problem; content not available to the skill",
                                  "impact": "affected facts are not used or are marked unverifiable"})
    write_json(out / "uncertainties.json", {
        "case_id": case_id, "count": len(uncertainties), "items": uncertainties,
        "note": "missing material, conflicts and items needing author confirmation are listed explicitly",
    })

    # ---------------- sources / references / verification
    files = []
    for f in materials.get("files", []):
        files.append({"path": f.get("path"), "kind": f.get("kind"), "route": f.get("route"),
                      "blocks": f.get("blocks"), "sha256": f.get("sha256"), "size": f.get("size")})
    write_json(out / "sources.json", {
        "case_id": case_id, "count": len(files), "files": files,
        "materials_errors": mat_errors,
        "note": "sha256/size describe the input files actually read; extracted blocks are in work/materials.json",
    })
    write_json(out / "references.json", {
        "case_id": case_id,
        "references": references.get("references", []),
        "deliverable_reference_entries": references.get("deliverable_reference_entries", ledger.get(
            "deliverable", {}).get("reference_entries", [])),
    })
    if verify is None:
        write_json(out / "verification.json", {
            "case_id": case_id, "result": "not_run",
            "note": "verify_writing.py was not run; constraints were not gated",
        })
        limitations.append("verification not run; constraints were not gated")
        vres, nerr, nwarn = "not_run", None, None
    else:
        write_json(out / "verification.json", verify)
        vres = verify.get("result", "unknown")
        nerr = len(verify.get("errors", []))
        nwarn = len(verify.get("warnings", []))

    # ---------------- status
    if not dtext.strip():
        status = "failed"
    elif vres == "PASS":
        status = "ok"
    else:
        status = "partial"
    if mat_errors and status == "ok":
        # extraction problems do not silently degrade a passing deliverable
        limitations.append("material extraction errors: %s" % "; ".join(mat_errors[:3]))

    # ---------------- contract mapping
    contract_values = read_json(work / "contract_values.json", {}) or {}
    if not isinstance(contract_values, dict):
        contract_values = {}
    field_map = {"case_id": case_id, "status": status}
    created_files = [deliv_name] if dtext.strip() else []
    agent_files = []
    for cf in contract:
        if cf in field_map:
            continue
        if cf in contract_values:
            field_map[cf] = contract_values[cf]
            continue
        if cf in KNOWN_FIELD_FILES:
            field_map[cf] = KNOWN_FIELD_FILES[cf]
            continue
        # file supplied by the agent for this contract field
        hit = None
        for ext in (".md", ".json", ".txt", ".csv", ".bib", ".tex"):
            cand = work / (safe_name(cf) + ext)
            if cand.exists():
                target = out / cand.name
                shutil.copyfile(str(cand), str(target))
                hit = cand.name
                break
        if hit:
            field_map[cf] = hit
            agent_files.append(hit)
            continue
        if WRITING_HINT.search(cf) and dtext.strip():
            field_map[cf] = deliv_name
            continue
        low = cf.lower()
        if any(k in low for k in ("evidence", "source", "fact", "citation", "reference", "proof")):
            field_map[cf] = "evidence_map.json"
            continue
        if any(k in low for k in ("change", "edit", "diff", "revision", "track")):
            field_map[cf] = "change_log.json"
            continue
        if any(k in low for k in ("uncertain", "limit", "gap", "risk", "open_question")):
            field_map[cf] = "uncertainties.json"
            continue
        if any(k in low for k in ("verif", "check", "gate")):
            field_map[cf] = "verification.json"
            continue
        stub = safe_name(cf) + ".json"
        write_json(out / stub, {"field": cf, "status": "not_produced",
                                "reason": "no artifact was generated for this contract field"})
        field_map[cf] = stub
        limitations.append("contract field %r has no dedicated artifact (stub written)" % cf)

    # ---------------- result.json
    output_files = sorted(p.name for p in out.iterdir() if p.is_file())
    result = {
        "case_id": case_id,
        "status": status,
        "output_contract": contract,
    }
    for cf in contract:
        result[cf] = field_map.get(cf)
    # always include canonical fields too (some graders read them regardless of contract order)
    for k, v in field_map.items():
        result.setdefault(k, v)
    result.update({
        "summary": ("%s | words=%s | evidence=%d | changes=%d | uncertainties=%d | verify=%s" % (
            status, (ledger.get("deliverable") or {}).get("words", ""), len(evidence),
            len(changes), len(uncertainties), vres)),
        "verification": {"result": vres, "errors": nerr, "warnings": nwarn,
                         "file": "verification.json" if verify is not None else None},
        "artifacts": {
            "deliverable": deliv_name if dtext.strip() else None,
            "evidence_map": "evidence_map.json",
            "change_log": "change_log.json",
            "uncertainties": "uncertainties.json",
            "sources": "sources.json",
            "references": "references.json",
        },
        "files": output_files,
        "limitations": limitations,
        "run": {
            "skill": SKILL_NAME, "version": SKILL_VERSION,
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "python": sys.version.split()[0],
            "stdlib_only": True,
            "agent_contract_files": agent_files,
        },
    })
    write_json(out / "result.json", result)

    print("RESULT: %s status=%s contract=%s files=%d evidence=%d changes=%d uncertainties=%d" % (
        "PASS" if status == "ok" else ("PARTIAL" if status == "partial" else "FAIL"),
        status, ",".join(contract), len(output_files), len(evidence), len(changes),
        len(uncertainties)))
    if limitations:
        for l in limitations:
            print("  LIMIT " + l)
    return 0


if __name__ == "__main__":
    sys.exit(main())
