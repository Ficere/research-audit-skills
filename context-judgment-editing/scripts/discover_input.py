#!/usr/bin/env python3
"""Discover the runtime input: case JSON, task.md, Word materials, output contract.

Usage:
  python3 discover_input.py --input /input --work /app/work

Writes <work>/input_manifest.json and prints a short summary. No network.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from auditlib import read_json, sha256_file, write_json

SKIP_DIRS = {"work", "output", "__pycache__", ".git", "node_modules", "skill", "skills"}
DOC_EXT = {".docx", ".doc", ".pdf", ".txt", ".md", ".json", ".csv", ".tsv", ".xlsx", ".xls", ".html", ".htm", ".rtf"}
INSTR_NAMES = {"task.md", "task-instruction.txt", "output-requirements.md", "resources.yaml", "readme.md"}


def walk_files(root: Path, max_depth: int = 4) -> list[Path]:
    out: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        depth = len(Path(dirpath).relative_to(root).parts)
        dirnames[:] = [d for d in sorted(dirnames) if d not in SKIP_DIRS and depth < max_depth]
        for fn in sorted(filenames):
            out.append(Path(dirpath) / fn)
    return out


def pick_case_json(root: Path, files: list[Path]) -> Path | None:
    names = {"case.json", "input.json"}
    cands = [f for f in files if f.name.lower() in names]
    if not cands:
        cands = [f for f in files if "case" in f.name.lower() and f.suffix.lower() == ".json"]
    if not cands:
        cands = [
            f
            for f in files
            if f.suffix.lower() == ".json"
            and f.name.lower() not in {"resources.json", "public-manifest.json", "config.json", "challenge.json"}
        ]

    def score(p: Path) -> tuple:
        data = read_json(p, {}) or {}
        s = 0
        if p.name.lower() == "case.json":
            s += 4
        if isinstance(data, dict) and "case_id" in data:
            s += 3
        if isinstance(data, dict) and "material" in data:
            s += 2
        if isinstance(data, dict) and ("output_contract" in data or "candidate_groups" in data):
            s += 1
        # prefer shallow files
        s -= len(p.parts)
        return (s, -len(str(p)))

    cands.sort(key=score, reverse=True)
    return cands[0] if cands else None


def find_material(case: dict, case_path: Path, root: Path, files: list[Path]) -> dict:
    material = case.get("material") if isinstance(case, dict) else None
    out = {"declared": material, "resolved": None, "candidates": [], "notes": []}
    declared_path = ""
    declared_sha = ""
    declared_name = ""
    if isinstance(material, dict):
        declared_path = str(material.get("path") or "")
        declared_sha = str(material.get("sha256") or "")
        declared_name = str(material.get("filename") or Path(declared_path).name)
    elif isinstance(material, str):
        declared_path = material
        declared_name = Path(material).name

    search_dirs = [case_path.parent, case_path.parent.parent, root]
    if declared_path:
        for base in search_dirs:
            p = (base / declared_path).resolve() if not Path(declared_path).is_absolute() else Path(declared_path)
            if p.exists() and p.is_file():
                out["resolved"] = str(p)
                out["notes"].append(f"resolved declared path {declared_path}")
                break
        if not out["resolved"] and Path(declared_path).is_absolute() and Path(declared_path).exists():
            out["resolved"] = declared_path

    if not out["resolved"] and declared_name:
        for f in files:
            if f.name == declared_name:
                out["resolved"] = str(f)
                out["notes"].append(f"resolved by filename {declared_name}")
                break

    if not out["resolved"] and declared_sha:
        for f in files:
            try:
                if f.stat().st_size < 50 * 1024 * 1024 and sha256_file(f) == declared_sha:
                    out["resolved"] = str(f)
                    out["notes"].append("resolved by sha256")
                    break
            except OSError:
                continue

    docs = [f for f in files if f.suffix.lower() in {".docx", ".doc"}]
    out["candidates"] = [str(f) for f in docs]
    if not out["resolved"] and len(docs) == 1:
        out["resolved"] = str(docs[0])
        out["notes"].append("only one docx/doc found; using it")
    if not out["resolved"] and len(docs) > 1:
        # match case_id in filename
        cid = str(case.get("case_id") or "") if isinstance(case, dict) else ""
        for f in docs:
            if cid and cid in f.name:
                out["resolved"] = str(f)
                out["notes"].append("resolved by case_id in filename")
                break
    if out["resolved"]:
        out["resolved_sha256"] = sha256_file(out["resolved"])
        if declared_sha and out["resolved_sha256"] != declared_sha:
            out["notes"].append(
                "WARNING: resolved material sha256 differs from declared material.sha256; record as uncertainty"
            )
    else:
        out["notes"].append("material not resolved automatically; search candidates / input dir")
    return out


def normalise_contract(case: dict) -> dict:
    """Map output_contract field -> filename (relative path)."""
    raw = None
    if isinstance(case, dict):
        for k in ("output_contract", "output_contracts", "required_outputs", "outputs"):
            if k in case:
                raw = case[k]
                break
    mapping: dict[str, str] = {}
    if isinstance(raw, dict):
        for k, v in raw.items():
            if isinstance(v, str):
                mapping[k] = v
            elif isinstance(v, dict):
                mapping[k] = str(v.get("path") or v.get("file") or v.get("filename") or v.get("name") or "")
            elif isinstance(v, list):
                mapping[k] = ",".join(str(x) for x in v)
    elif isinstance(raw, list):
        for item in raw:
            if isinstance(item, str):
                name = item
                mapping[Path(name).stem] = name
            elif isinstance(item, dict):
                field = str(item.get("field") or item.get("name") or item.get("key") or "")
                path = str(item.get("path") or item.get("file") or item.get("filename") or "")
                if field or path:
                    mapping[field or Path(path).stem] = path or field
    return mapping


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--case-json", default="", help="optional explicit case JSON path")
    args = ap.parse_args(argv)

    root = Path(args.input)
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    if not root.exists():
        write_json(work / "input_manifest.json", {"ok": False, "error": f"input dir not found: {root}"})
        print(f"input dir not found: {root}")
        return 2

    files = walk_files(root)
    case_path = Path(args.case_json) if args.case_json else pick_case_json(root, files)
    case = read_json(case_path, {}) if case_path else {}
    if not isinstance(case, dict):
        case = {"_raw": case}

    cid = str(case.get("case_id") or case.get("id") or "")
    if not cid and case_path:
        cid = case_path.parent.name
    if not cid:
        cid = "CASE"

    task_md = ""
    for cand in ("task.md",):
        for f in files:
            if f.name == cand:
                task_md = str(f)
                break
        if task_md:
            break
    if not task_md:
        for f in files:
            if f.name.lower().startswith("task"):
                task_md = str(f)
                break

    material = find_material(case, case_path or root, root, files)
    contract = normalise_contract(case)
    other_inputs = [
        str(f)
        for f in files
        if f not in {case_path, Path(task_md) if task_md else None}
        and f.suffix.lower() in DOC_EXT
        and f.name.lower() not in INSTR_NAMES
        and str(f) != material.get("resolved")
    ]
    candidate_groups = case.get("candidate_groups") if isinstance(case, dict) else None

    manifest = {
        "ok": True,
        "input_root": str(root),
        "work": str(work),
        "case_json": str(case_path) if case_path else "",
        "case_id": cid,
        "task_md": task_md,
        "material": material,
        "candidate_groups": candidate_groups or [],
        "output_contract": contract,
        "other_inputs": other_inputs[:80],
        "files": [str(f) for f in files[:200]],
    }
    write_json(work / "input_manifest.json", manifest)

    print("== input manifest ==")
    print(f"input_root   : {root}")
    print(f"case_json    : {case_path}  (case_id={cid})")
    print(f"task_md      : {task_md or '(not found)'}")
    print(f"material     : {material.get('resolved') or '(not resolved)'}")
    if material.get("notes"):
        for n in material["notes"]:
            print(f"  note: {n}")
    print(f"candidate_groups: {len(candidate_groups or [])}")
    print(f"output_contract : {json.dumps(contract, ensure_ascii=False)}")
    print(f"other_inputs : {len(other_inputs)}")
    return 0 if case_path else 1


if __name__ == "__main__":
    raise SystemExit(main())
