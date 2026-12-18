#!/usr/bin/env python3
"""Discover runtime inputs: case_id, output_contract, task.md, materials, template.

Writes <work>/input_manifest.json and prints a compact summary. The agent reads
task.md and case.json in full; this script only makes the file map and contract
fields visible without dumping long documents.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from skilllib import read_json, read_text, write_json  # noqa: E402

TEXT_EXT = {".txt", ".md", ".markdown", ".rst", ".csv", ".tsv", ".json", ".yaml", ".yml", ".bib", ".ris", ".tex"}
DOC_EXT = {".pdf", ".docx", ".doc", ".html", ".htm", ".xml", ".rtf", ".odt"}
SLIDE_EXT = {".pptx", ".potx", ".ppt", ".odp"}
META_NAMES = {"case.json", "task.md", "readme.md", "config.json", "manifest.json", "resources.yaml"}

# output_contract field -> artifact kind
CONTRACT_HINTS = [
    ("case_id", "case_id"), ("caseid", "case_id"),
    ("deliver", "deck"), ("presentation", "deck"), ("slide", "deck"), ("deck", "deck"),
    ("演示", "deck"), ("幻灯", "deck"), ("output_file", "deck"),
    ("evidence", "evidence_map"), ("mapping", "evidence_map"), ("source_map", "evidence_map"),
    ("证据", "evidence_map"), ("映射", "evidence_map"),
    ("render", "render_record"), ("preview", "render_record"), ("export", "render_record"),
    ("渲染", "render_record"), ("导出", "render_record"),
    ("change", "change_log"), ("changelog", "change_log"), ("version", "change_log"),
    ("修改", "change_log"), ("版本", "change_log"), ("log", "change_log"),
    ("note", "speaker_notes"), ("script", "speaker_notes"), ("讲稿", "speaker_notes"),
    ("qa", "qa_prep"), ("question", "qa_prep"), ("问答", "qa_prep"),
    ("status", "status"), ("summary", "summary"), ("uncertain", "uncertainties"),
]


def find_key(obj, names, default=None):
    if isinstance(obj, dict):
        for n in names:
            for k, v in obj.items():
                if str(k).lower() == n.lower():
                    return v
        for v in obj.values():
            got = find_key(v, names)
            if got is not None:
                return got
    elif isinstance(obj, list):
        for v in obj:
            got = find_key(v, names)
            if got is not None:
                return got
    return default


def normalise_contract(raw):
    out = {}
    if isinstance(raw, dict):
        for k, v in raw.items():
            out[str(k)] = v if isinstance(v, (str, dict, list)) else str(v)
    elif isinstance(raw, list):
        for item in raw:
            if isinstance(item, str):
                out[item] = item
            elif isinstance(item, dict):
                name = item.get("field") or item.get("key") or item.get("name") or item.get("file")
                if name:
                    out[str(name)] = item
    elif isinstance(raw, str):
        for tok in re.split(r"[,\s]+", raw):
            if tok:
                out[tok] = tok
    return out


def contract_kind(field, spec):
    low = field.lower()
    for kw, kind in CONTRACT_HINTS:
        if kw in low:
            return kind
    s = (spec if isinstance(spec, str) else json.dumps(spec, ensure_ascii=False)).lower()
    for kw, kind in CONTRACT_HINTS:
        if kw in s:
            return kind
    return "other"


def scan_files(inp: Path):
    rows = []
    if inp.is_dir():
        for p in sorted(inp.rglob("*")):
            if not p.is_file():
                continue
            rel = str(p.relative_to(inp))
            rows.append({"path": str(p), "rel": rel, "name": p.name, "ext": p.suffix.lower(),
                         "bytes": p.stat().st_size})
    elif inp.is_file():
        rows.append({"path": str(inp), "rel": inp.name, "name": inp.name, "ext": inp.suffix.lower(),
                     "bytes": inp.stat().st_size})
    return rows


def classify(rows):
    roles = {"meta": [], "template_or_deck": [], "papers": [], "text": [], "other": []}
    for r in rows:
        ext, name, rel = r["ext"], r["name"].lower(), r["rel"].lower()
        if name in META_NAMES:
            roles["meta"].append(r["path"])
        elif ext in SLIDE_EXT:
            roles["template_or_deck"].append(r["path"])
        elif ext in (".docx", ".dotx") and ("template" in rel or "模板" in rel or "temp" in rel or "dotx" == ext):
            roles["template_or_deck"].append(r["path"])
        elif ext in DOC_EXT:
            roles["papers"].append(r["path"])
        elif ext in TEXT_EXT:
            if ext == ".json":
                roles["meta"].append(r["path"])
            else:
                roles["text"].append(r["path"])
        else:
            roles["other"].append(r["path"])
    return roles


def task_hints(task_text):
    hints = []
    pats = [
        ("duration", [r"(?i)(\d{1,3})\s*(?:分钟|min(?:ute)?s?)\b", r"(?i)(\d{1,3})\s*(?:分钟|min)"]),
        ("slide_count", [r"(?i)(\d{1,3})\s*(?:页|张|slides?|pages?)", r"(?i)(?:at most|no more than|不超过|最多|恰好|exactly|固定)\s*(\d{1,4})\s*(?:页|张|slides?)"]),
        ("audience", [r"(?i)(评委|评审|组会|答辩|合作者|审稿人|专家|学生|研究生|本科生|基金|听众|audience|committee|reviewer|lab meeting|defen[cs]e)"]),
    ]
    for kind, plist in pats:
        seen = []
        for pat in plist:
            for m in re.finditer(pat, task_text or ""):
                a = max(0, m.start() - 60)
                b = min(len(task_text), m.end() + 60)
                ctx = re.sub(r"\s+", " ", task_text[a:b]).strip()
                if ctx not in seen:
                    seen.append(ctx)
        hints.append({"kind": kind, "contexts": seen[:8]})
    return hints


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    inp = Path(args.input)
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)

    case_path = inp / "case.json" if inp.is_dir() else inp
    case_obj = read_json(case_path, {}) or {}
    task_path = inp / "task.md" if inp.is_dir() else inp.with_name("task.md")
    task_text = read_text(task_path) if task_path.exists() else ""

    case_id = find_key(case_obj, ["case_id", "caseId", "id", "case_name"])
    if not case_id and inp.is_dir():
        case_id = inp.name
    if isinstance(case_id, (dict, list)):
        case_id = json.dumps(case_id, ensure_ascii=False)[:120]
    case_id = str(case_id or "unknown-case")

    contract_raw = find_key(case_obj, ["output_contract", "outputs", "output_files", "required_outputs", "deliverables"])
    contract = normalise_contract(contract_raw)
    mapped = {}
    for field, spec in contract.items():
        mapped[field] = {"kind": contract_kind(field, spec), "spec": spec}

    rows = scan_files(inp)
    roles = classify(rows)

    manifest = {
        "input_dir": str(inp),
        "case_json": str(case_path) if case_path.exists() else None,
        "case_id": case_id,
        "task_md": str(task_path) if task_path.exists() else None,
        "task_chars": len(task_text),
        "task_hints": task_hints(task_text),
        "output_contract_raw": contract_raw if isinstance(contract_raw, (dict, list, str)) else None,
        "output_contract": mapped,
        "case_keys": sorted(case_obj.keys()) if isinstance(case_obj, dict) else [],
        "case_instruction": (find_key(case_obj, ["task_instruction", "instruction", "task", "prompt"]) or "")[:4000]
        if isinstance(find_key(case_obj, ["task_instruction", "instruction", "task", "prompt"]), str) else "",
        "files": rows[:300],
        "roles": roles,
    }
    write_json(work / "input_manifest.json", manifest)

    print("CASE_ID:", case_id)
    print("FILES:", [r["rel"] for r in rows][:80])
    for role in ("template_or_deck", "papers", "text"):
        if roles[role]:
            print(role.upper() + ":", [Path(p).name for p in roles[role]][:30])
    if mapped:
        print("OUTPUT_CONTRACT:")
        for field, info in mapped.items():
            spec_txt = info["spec"] if isinstance(info["spec"], str) else json.dumps(info["spec"], ensure_ascii=False)
            print(f"  - {field} -> kind={info['kind']}  spec={str(spec_txt)[:160]}")
    else:
        print("OUTPUT_CONTRACT: (none found; result.json will still contain case_id + artifacts)")
    print("TASK_HINTS:")
    for h in manifest["task_hints"]:
        if h["contexts"]:
            print(f"  - {h['kind']}: {h['contexts'][:3]}")
    print("CASE_KEYS:", manifest["case_keys"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
