#!/usr/bin/env python3
"""Discover /input: case id, output contract, task instruction and material files.

Writes work/input_manifest.json and work/case.json (raw copy) and prints a summary
that the agent can act on. Tolerates missing or unusual inputs.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ensure_dir, parse_args, read_json, sha256_file, write_json, write_text  # noqa: E402

DEFAULT_CONTRACT = ["case_id", "status", "deliverable", "evidence_map", "change_log", "uncertainties"]
TEXT_EXTS = {".md", ".markdown", ".txt", ".tex", ".rst", ".csv", ".tsv", ".json", ".jsonl",
             ".yaml", ".yml", ".bib", ".ris", ".html", ".htm", ".xml", ".rtf", ".org"}
BIN_EXTS = {".pdf", ".docx", ".doc", ".xlsx", ".xls", ".pptx", ".odt", ".epub"}
IGNORE_NAMES = {"case.json", "task.md", "README.md", "resources.yaml"}


def collect_materials(input_dir):
    items = []
    for p in sorted(input_dir.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(input_dir).as_posix()
        if p.name in IGNORE_NAMES and "/" not in rel:
            continue
        # skip hidden metadata directories
        if any(part.startswith(".") for part in p.relative_to(input_dir).parts):
            continue
        ext = p.suffix.lower()
        kind = "text" if ext in TEXT_EXTS else ("document" if ext in BIN_EXTS else "other")
        try:
            size = p.stat().st_size
            digest = sha256_file(p)
        except OSError:
            size, digest = -1, ""
        items.append({"path": rel, "abs_path": str(p), "name": p.name, "ext": ext,
                      "kind": kind, "size": size, "sha256": digest})
    return items


def normalize_contract(raw):
    if isinstance(raw, list):
        names = [str(x).strip() for x in raw if str(x).strip()]
    elif isinstance(raw, dict):
        if isinstance(raw.get("fields"), list):
            names = [str(x).strip() for x in raw["fields"] if str(x).strip()]
        else:
            names = [str(k).strip() for k in raw.keys()]
    elif isinstance(raw, str):
        names = [x.strip() for x in re.split(r"[,\n;]+", raw) if x.strip()]
    else:
        names = []
    out = []
    for n in names:
        if n and n not in out:
            out.append(n)
    return out


def main():
    opts, _ = parse_args()
    input_dir = Path(opts.get("input", "/input"))
    work = ensure_dir(opts.get("work", "/app/work"))
    case_path = input_dir / "case.json"
    task_path = input_dir / "task.md"
    case = read_json(case_path, {}) or {}
    if not isinstance(case, dict):
        case = {"_raw_case": case}
    task_md = ""
    if task_path.exists():
        try:
            task_md = task_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            task_md = ""
    case_id = ""
    for key in ("case_id", "caseId", "id", "case", "task_id"):
        v = case.get(key)
        if isinstance(v, (str, int)) and str(v).strip():
            case_id = str(v).strip()
            break
    contract = normalize_contract(case.get("output_contract"))
    contract_from_default = False
    if not contract:
        contract = list(DEFAULT_CONTRACT)
        contract_from_default = True

    materials = collect_materials(input_dir) if input_dir.exists() else []
    instruction_keys = ["task_instruction", "instruction", "task", "prompt", "request",
                        "objective", "goal", "description"]
    instructions = {}
    for k in instruction_keys:
        if isinstance(case.get(k), str) and case[k].strip():
            instructions[k] = case[k].strip()
    if not instructions and task_md:
        instructions["task_md"] = task_md.strip()

    manifest = {
        "case_id": case_id or "UNKNOWN",
        "case_id_found": bool(case_id),
        "output_contract": contract,
        "output_contract_from_default": contract_from_default,
        "materials": materials,
        "instructions": instructions,
        "task_md_path": str(task_path) if task_path.exists() else None,
        "case_json_path": str(case_path) if case_path.exists() else None,
        "case_keys": sorted(case.keys()),
        "input_dir": str(input_dir),
        "summary": {},
    }
    # Compact summary of the case.json so the agent sees what is available without dumping everything.
    summary = {}
    for k, v in case.items():
        if isinstance(v, str):
            summary[k] = {"type": "str", "chars": len(v), "preview": v[:240]}
        elif isinstance(v, list):
            summary[k] = {"type": "list", "len": len(v),
                          "preview": v[:2] if len(json.dumps(v[:2], ensure_ascii=False)) < 400
                          else "[...]"}
        elif isinstance(v, dict):
            summary[k] = {"type": "dict", "keys": list(v.keys())[:30]}
        else:
            summary[k] = {"type": type(v).__name__, "value": v}
    manifest["summary"] = summary
    write_json(work / "input_manifest.json", manifest)
    write_json(work / "case.json", case)
    if task_md:
        write_text(work / "task.md", task_md)

    print("CASE_ID=%s" % manifest["case_id"])
    print("OUTPUT_CONTRACT=" + ",".join(contract))
    if contract_from_default:
        print("WARN output_contract not found in case.json; using default fields")
    print("CASE_KEYS=" + ",".join(manifest["case_keys"]))
    print("MATERIALS=%d" % len(materials))
    for m in materials:
        print("  %s (%s, %d bytes)" % (m["path"], m["kind"], m["size"]))
    print("TASK_MD=%s" % ("yes" if task_md else "no"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
