#!/usr/bin/env python3
"""read_case.py — inspect the task inputs, locate the manuscript and the edit work order.

Usage:
  python3 read_case.py --input /input --work /app/work

Outputs (under --work):
  case_facts.json   case_id, output_contract keys, workorder, target ids, source metadata
  source_index.json every discovered file (format, sha256, size, extracted chars, no_text_layer)
  target_scan.json  where each workorder target id occurs in the extracted text

This script never writes to /app/output and never fabricates answers. It is read-only on --input.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mslib  # noqa: E402

META_NAMES = {"task.md", "case.json", "example-input.json", "output-contract.md", "public-manifest.json",
              "case_facts.json", "source_index.json", "target_scan.json", "challenge.json", "config.json"}
MANUSCRIPT_HINT = re.compile(r"(manuscript|chapter|draft|source|working|正文|章节|稿件|工作稿|初稿)", re.I)
CAND_EXT = {".md", ".markdown", ".txt", ".docx", ".pdf", ".tex", ".html", ".htm"}


def _iter_files(input_dir: Path):
    for p in sorted(input_dir.rglob("*")):
        if not p.is_file():
            continue
        if any(part.startswith(".") for part in p.relative_to(input_dir).parts):
            continue
        yield p


def _explicit_paths(case: dict) -> list[str]:
    """Collect explicit manuscript/chapter paths from the case and work order, if any."""
    out = []

    def walk(obj, key_hint=""):
        if isinstance(obj, dict):
            for k, v in obj.items():
                kl = k.lower()
                if isinstance(v, str) and any(t in kl for t in ("manuscript", "chapter", "file", "path", "document", "draft")) and (
                    v.endswith(tuple(CAND_EXT)) or "/" in v
                ):
                    out.append(v)
                else:
                    walk(v, kl)
        elif isinstance(obj, list):
            for v in obj:
                walk(v, key_hint)

    walk(case)
    # keep order, dedupe
    seen = []
    for p in out:
        if p not in seen:
            seen.append(p)
    return seen


def discover_manuscripts(input_dir: Path, case: dict) -> tuple[list[Path], str]:
    files = list(_iter_files(input_dir))
    # 1. explicit
    explicit = _explicit_paths(case)
    chosen = []
    for rel in explicit:
        cand = (input_dir / rel)
        if not cand.exists():
            cand = input_dir / ".." / rel
        if cand.exists() and cand.is_file():
            chosen.append(cand.resolve())
    if chosen:
        return chosen, "explicit_path"
    # 2. hinted names
    candidates = []
    for p in files:
        if p.name in META_NAMES or p.suffix.lower() not in CAND_EXT:
            continue
        rel = str(p.relative_to(input_dir))
        if any(part in ("__pycache__", "node_modules", ".git") for part in p.parts):
            continue
        if MANUSCRIPT_HINT.search(p.name) or MANUSCRIPT_HINT.search(rel):
            candidates.append(p)
    if candidates:
        return candidates, "name_hint"
    # 3. fallback: non-meta text documents
    for p in files:
        if p.name in META_NAMES or p.suffix.lower() not in CAND_EXT:
            continue
        if p.stat().st_size < 200:
            continue
        candidates.append(p)
    return candidates, "fallback"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    input_dir = Path(a.input)
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)

    case_path = input_dir / "case.json"
    case = mslib.read_json(case_path, {}) or {}
    if not case:
        for p in _iter_files(input_dir):
            if p.name == "case.json":
                case = mslib.read_json(p, {}) or {}
                case_path = p
                break
    case_id = case.get("case_id") or case.get("id") or "UNKNOWN"
    task_md = input_dir / "task.md"
    task_text = task_md.read_text(encoding="utf-8", errors="replace") if task_md.exists() else ""
    workorder = case.get("organizer_edit_workorder") or case.get("edit_workorder") or case.get("workorder") or {}
    target_ids = []
    for src in (workorder.get("target_ids"), case.get("target_ids"), case.get("targets")):
        if isinstance(src, list):
            target_ids = [str(x) for x in src]
            break
    contract = case.get("output_contract") or {}
    contract_keys = list(contract.keys()) if isinstance(contract, dict) else []

    files_info = []
    extracted = {}
    for p in _iter_files(input_dir):
        if p.suffix.lower() not in (CAND_EXT | {".json", ".csv", ".yaml", ".yml", ".png", ".jpg", ".jpeg", ".svg"}):
            continue
        rel = str(p.relative_to(input_dir))
        info = {"path": rel, "size": p.stat().st_size, "sha256": mslib.sha256_file(p), "format": p.suffix.lower().lstrip(".")}
        if p.suffix.lower() in CAND_EXT:
            doc = mslib.extract_document(p)
            info.update({
                "engine": doc["engine"],
                "extracted_chars": len(doc["text"]),
                "no_text_layer": doc["no_text_layer"],
            })
            if doc["text"].strip():
                extracted[rel] = doc
        files_info.append(info)

    ms_paths, ms_source = discover_manuscripts(input_dir, case)
    ms_rel = []
    for p in ms_paths:
        try:
            ms_rel.append(str(p.relative_to(input_dir.resolve())))
        except ValueError:
            ms_rel.append(str(p))

    target_scan = {}
    for tid in target_ids:
        hits = []
        for rel, doc in extracted.items():
            for m in re.finditer(re.escape(tid), doc["text"]):
                hits.append({"file": rel, "char": m.start()})
        target_scan[tid] = {"occurrences": len(hits), "sample": hits[:3], "present_in_material": bool(hits)}

    facts = {
        "case_id": case_id,
        "case_path": str(case_path),
        "task_md_chars": len(task_text),
        "source": case.get("source") or {},
        "output_contract": contract,
        "output_contract_keys": contract_keys,
        "workorder": workorder,
        "target_ids": target_ids,
        "manuscript_files": ms_rel,
        "manuscript_discovery": ms_source,
        "material_files": [f["path"] for f in files_info],
        "constraints": {
            "no_network": True,
            "only_supplied_material": True,
            "preserve_original_blocks": True,
            "annotate_only_targets": True,
            "mark_uncertainty": True,
        },
    }
    mslib.write_json(work / "case_facts.json", facts)
    mslib.write_json(work / "source_index.json", {"files": files_info})
    mslib.write_json(work / "target_scan.json", target_scan)
    print("READ_CASE " + json.dumps({
        "case_id": case_id,
        "target_ids": target_ids,
        "manuscript_files": ms_rel,
        "manuscript_discovery": ms_source,
        "output_contract_keys": contract_keys,
        "files": len(files_info),
    }, ensure_ascii=False))
    if not ms_rel:
        print("WARN: no manuscript file discovered; check source_index.json and pass --manuscript to revision.py import")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
