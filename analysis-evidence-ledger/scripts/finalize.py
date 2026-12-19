#!/usr/bin/env python3
"""Step 4: assemble result.json from the case contract and gate the deliverables.

Usage:
  python3 scripts/finalize.py --input /input --work /app/work --output /app/output [--allow-missing]

Inputs it reads:
  <input>/case.json           -> case_id + output_contract (authoritative required fields)
  <work>/result_fields.json   -> {contract_field: value, ...} written by the agent from real results
  <work>/uncertainty.json     -> optional list of uncertainty / limitation strings (or null)
  <work>/change_records.json  -> optional list of change records (default derived from analysis_log.json)
  <output>/stats.json         -> produced by analyze.py (status + errors)
  <output>/input_manifest.json-> produced by discover.py (sources with sha256)

Writes <output>/result.json (case_id + every output_contract field + artifacts/sources/status/
uncertainty/change_records) and <output>/validation.json. Exits 1 when the gate fails.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (SKILL_NAME, SKILL_VERSION, contract_fields, ensure_dir, find_case_id,  # noqa: E402
                    load_json, read_case, rel_posix, sha256_file, write_json)

STATUS_VALUES = {"complete", "partial", "failed"}


def sha_tree(out_dir, exclude=("result.json", "validation.json")):
    items = []
    for p in sorted(out_dir.rglob("*")):
        if not p.is_file() or p.name in exclude:
            continue
        if any(part in ("__pycache__", ".git") for part in p.parts):
            continue
        items.append({"path": rel_posix(p, out_dir), "bytes": p.stat().st_size,
                      "sha256": sha256_file(p)})
    return items


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    ap.add_argument("--allow-missing", action="store_true")
    a = ap.parse_args()
    inp, work, out = Path(a.input), Path(a.work), ensure_dir(a.output)
    work.mkdir(parents=True, exist_ok=True)

    case, case_path = read_case(inp)
    case_id = find_case_id(case)
    contract = case.get("output_contract") if isinstance(case, dict) else None
    if contract is None and isinstance(case, dict):
        for k in ("contract", "outputContract", "outputs", "required_output"):
            if k in case:
                contract = case[k]
                break
    fields = contract_fields(contract) if contract is not None else []
    fields = [f for f in fields if f not in ("case_id",)]

    fields_path = work / "result_fields.json"
    agent_fields = load_json(fields_path, None)
    errors, warnings = [], []
    if agent_fields is None:
        agent_fields = {}
        warnings.append(f"{fields_path} not found; all contract fields are missing")
    if not isinstance(agent_fields, dict):
        errors.append("result_fields.json must be a JSON object mapping contract field -> value")
        agent_fields = {}

    stats = load_json(out / "stats.json", {}) or {}
    manifest = load_json(out / "input_manifest.json", {}) or {}
    if not case_id:
        case_id = stats.get("case_id") or manifest.get("case_id")
    if not case_id:
        errors.append("case_id missing: neither case.json nor stats.json provides one")

    # ---- status: honest by construction
    explicit_status = agent_fields.get("status")
    stats_status = stats.get("status")
    stats_errors = stats.get("errors") or []
    if explicit_status in STATUS_VALUES:
        status = explicit_status
    elif stats_status in STATUS_VALUES:
        status = stats_status
    elif not stats and not agent_fields:
        status = "failed"
    else:
        status = "complete"
    if stats_status == "partial" and status == "complete":
        warnings.append("analyze.py reported partial status (step errors); status downgraded to partial")
        status = "partial"
    if status == "complete" and stats_errors:
        warnings.append(f"stats.json contains {len(stats_errors)} error(s); status downgraded to partial")
        status = "partial"
    if status not in STATUS_VALUES:
        errors.append(f"status must be one of {sorted(STATUS_VALUES)}, got {status!r}")
        status = "complete"

    # ---- assemble: contract fields keep their order
    result = {"case_id": case_id, "status": status}
    missing = []
    for f in fields:
        if f in agent_fields:
            result[f] = agent_fields[f]
        elif f == "skill":
            result[f] = {"name": SKILL_NAME, "version": SKILL_VERSION}
        else:
            missing.append(f)
    # agent-provided extras are preserved (never dropped silently)
    for k, v in agent_fields.items():
        if k not in result and k not in ("status", "case_id"):
            result[k] = v

    # ---- common evidence blocks, only when the contract did not already provide them
    if "artifacts" not in result:
        result["artifacts"] = sha_tree(out)
    if "sources" not in result:
        sources = load_json(work / "sources.json", None)
        if sources is None:
            sources = [{"path": f.get("path"), "sha256": f.get("sha256"), "bytes": f.get("bytes"),
                        "kind": f.get("kind")} for f in (manifest.get("files") or [])]
        result["sources"] = sources
    if "uncertainty" not in result:
        unc = load_json(work / "uncertainty.json", None)
        if unc is None:
            unc = []
        if isinstance(unc, str):
            unc = [unc]
        result["uncertainty"] = unc
    if "change_records" not in result:
        changes = load_json(work / "change_records.json", None)
        if changes is None:
            changes = []
            for st in (load_json(out / "analysis_log.json", {}) or {}).get("steps", []):
                if st.get("type") == "clean":
                    for r in st.get("rules", []):
                        changes.append({"step": st.get("id"), "op": r.get("op"),
                                        "params": {k: v for k, v in r.items() if k not in ("op",)},
                                        "rows_before": st.get("rows_before"),
                                        "rows_after": st.get("rows_after")})
        result["change_records"] = changes
    result["skill"] = {"name": SKILL_NAME, "version": SKILL_VERSION}
    result["missing_contract_fields"] = missing
    if warnings:
        result["warnings"] = warnings
    if "status_note" not in result and (warnings or missing):
        result["status_note"] = "; ".join(warnings + ([f"missing fields: {missing}"] if missing else []))

    # ---- gate
    checks = []
    checks.append({"check": "case_id_present", "ok": bool(case_id),
                   "detail": case_id or "missing"})
    checks.append({"check": "contract_present", "ok": contract is not None,
                   "detail": "output_contract found in case.json" if contract is not None
                   else "case.json has no output_contract; using agent-provided fields only"})
    checks.append({"check": "all_contract_fields_present", "ok": not missing,
                   "detail": {"required": fields, "missing": missing}})
    checks.append({"check": "status_valid", "ok": status in STATUS_VALUES, "detail": status})
    bad_artifacts = [x["path"] for x in result.get("artifacts", []) if not (out / x["path"]).exists()]
    checks.append({"check": "artifacts_exist", "ok": not bad_artifacts, "detail": bad_artifacts})
    checks.append({"check": "stats_complete", "ok": not stats_errors, "blocking": False,
                   "detail": stats_errors if stats_errors else "no analysis errors"})
    checks.append({"check": "fields_file_present", "ok": fields_path.exists(), "blocking": False,
                   "detail": str(fields_path)})
    gate_ok = all(c["ok"] for c in checks if c.get("blocking", True)) or (
        a.allow_missing and all(c["ok"] for c in checks
                                if c.get("blocking", True) and c["check"] != "all_contract_fields_present"))

    # JSON-safety: reject NaN/Infinity (invalid JSON) before writing
    try:
        text = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
    except ValueError as exc:
        errors.append(f"result contains non-finite numbers or non-serializable values: {exc}")
        gate_ok = False
        text = json.dumps(result, ensure_ascii=False, indent=2, default=str) + "\n"
    out.mkdir(parents=True, exist_ok=True)
    (out / "result.json").write_text(text + ("\n" if not text.endswith("\n") else ""), encoding="utf-8")

    validation = {
        "case_id": case_id, "gate": "PASS" if gate_ok else "FAIL",
        "checks": checks, "errors": errors, "warnings": warnings,
        "result_sha256": sha256_file(out / "result.json"),
        "required_contract_fields": fields,
        "n_artifacts": len(result.get("artifacts", [])),
    }
    write_json(out / "validation.json", validation)
    print(json.dumps({"gate": validation["gate"], "case_id": case_id, "status": status,
                      "contract_fields": fields, "missing": missing, "warnings": warnings,
                      "errors": errors,
                      "failed_checks": [c["check"] for c in checks if not c["ok"]]},
                     ensure_ascii=False, indent=2))
    if not gate_ok:
        print("FINALIZE FAIL: fix the failed checks (write work/result_fields.json for missing "
              "contract fields, then re-run).", file=sys.stderr)
    return 0 if gate_ok else 1


if __name__ == "__main__":
    sys.exit(main())
