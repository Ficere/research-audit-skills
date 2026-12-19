#!/usr/bin/env python3
"""Discover /input: case id, output contract, SQLite targets, service URLs and materials."""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ensure_dir, parse_args, read_json, sha256_file, write_json, write_text  # noqa: E402

DEFAULT_CONTRACT = ["case_id", "status", "workflow_result", "operation_trace",
                    "failure_recovery", "evidence_map", "uncertainties"]
URL_RE = re.compile(r"https?://[^\s\"'<>\)\]\}]+")
SQLITE_MAGIC = b"SQLite format 3\x00"
TEXT_EXTS = {".md", ".txt", ".json", ".jsonl", ".csv", ".tsv", ".bib", ".ris", ".yaml", ".yml",
             ".html", ".htm", ".xml", ".tex"}
DOC_EXTS = {".pdf", ".docx", ".doc", ".xlsx", ".xls", ".pptx"}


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


def walk_strings(obj, prefix="$"):
    if isinstance(obj, str):
        yield prefix, obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield from walk_strings(v, "%s.%s" % (prefix, k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from walk_strings(v, "%s[%d]" % (prefix, i))


def is_sqlite(path):
    try:
        with open(path, "rb") as fh:
            return fh.read(16) == SQLITE_MAGIC
    except OSError:
        return False


def main():
    opts, _ = parse_args()
    input_dir = Path(opts.get("input", "/input"))
    work = ensure_dir(opts.get("work", "/app/work"))
    case = read_json(input_dir / "case.json", {}) or {}
    if not isinstance(case, dict):
        case = {"_raw_case": case}
    task_md = ""
    if (input_dir / "task.md").exists():
        task_md = (input_dir / "task.md").read_text(encoding="utf-8", errors="replace")
    case_id = ""
    for key in ("case_id", "caseId", "id", "case", "task_id"):
        v = case.get(key)
        if isinstance(v, (str, int)) and str(v).strip():
            case_id = str(v).strip()
            break
    contract = normalize_contract(case.get("output_contract"))
    defaulted = False
    if not contract:
        contract = list(DEFAULT_CONTRACT)
        defaulted = True

    materials, dbs = [], []
    if input_dir.exists():
        for p in sorted(input_dir.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(input_dir).as_posix()
            if any(part.startswith(".") for part in p.relative_to(input_dir).parts):
                continue
            ext = p.suffix.lower()
            item = {"path": rel, "abs_path": str(p), "name": p.name, "ext": ext,
                    "size": p.stat().st_size, "sha256": sha256_file(p)}
            if rel in ("case.json", "task.md"):
                continue
            if is_sqlite(p) or ext in (".sqlite", ".sqlite3", ".db"):
                item["kind"] = "sqlite"
                dbs.append(item)
            elif ext in DOC_EXTS:
                item["kind"] = "document"
                materials.append(item)
            elif ext in TEXT_EXTS:
                item["kind"] = "text"
                materials.append(item)
            else:
                item["kind"] = "other"
                materials.append(item)

    # URLs in case.json and task.md
    urls = []
    for src, text in (("case.json", "\n".join(v for _, v in walk_strings(case))), ("task.md", task_md)):
        for m in URL_RE.finditer(text):
            u = m.group(0).rstrip(".,;")
            if u not in urls:
                urls.append(u)
    # DB hints from case.json keys
    db_hints = []
    for jpath, s in walk_strings(case):
        low = jpath.lower()
        if ("db" in low or "database" in low or "sqlite" in low or "library" in low or
                "target" in low and "state" in low):
            db_hints.append({"field": jpath, "value": s[:500]})
            cand = Path(s)
            if not cand.is_absolute():
                cand = input_dir / s
            if cand.exists() and cand.is_file() and is_sqlite(cand):
                if not any(d["abs_path"] == str(cand) for d in dbs):
                    dbs.append({"path": s, "abs_path": str(cand.resolve()), "name": cand.name,
                                "ext": cand.suffix.lower(), "size": cand.stat().st_size,
                                "sha256": sha256_file(cand), "kind": "sqlite"})
    # task.md path mentions (heuristic)
    for m in re.finditer(r"(?:/[\w./-]+|[\w.-]+)\.(?:sqlite3?|db)\b", task_md):
        cand = m.group(0)
        cp = Path(cand) if cand.startswith("/") else input_dir / cand
        if cp.exists() and cp.is_file() and is_sqlite(cp):
            if not any(d["abs_path"] == str(cp.resolve()) for d in dbs):
                dbs.append({"path": str(cp), "abs_path": str(cp.resolve()), "name": cp.name,
                            "ext": cp.suffix.lower(), "size": cp.stat().st_size,
                            "sha256": sha256_file(cp), "kind": "sqlite"})

    instructions = {}
    for k, v in case.items():
        if isinstance(v, str) and v.strip() and k in ("task_instruction", "instruction", "task",
                                                      "prompt", "request", "objective", "goal",
                                                      "description", "requirements"):
            instructions[k] = v.strip()
    manifest = {
        "case_id": case_id or "UNKNOWN",
        "case_id_found": bool(case_id),
        "output_contract": contract,
        "output_contract_from_default": defaulted,
        "db_candidates": dbs,
        "db_hints": db_hints,
        "urls": urls,
        "materials": materials,
        "instructions": instructions,
        "case_keys": sorted(case.keys()),
        "task_md_path": str(input_dir / "task.md") if task_md else None,
        "input_dir": str(input_dir),
    }
    write_json(work / "input_manifest.json", manifest)
    write_json(work / "case.json", case)
    if task_md:
        write_text(work / "task.md", task_md)

    print("CASE_ID=%s" % manifest["case_id"])
    print("OUTPUT_CONTRACT=" + ",".join(contract))
    if defaulted:
        print("WARN output_contract not found in case.json; using defaults")
    print("DB_CANDIDATES=%d" % len(dbs))
    for d in dbs:
        print("  db %s | %d bytes | sha256=%s" % (d["path"], d["size"], d["sha256"][:16]))
    print("URLS=%d" % len(urls))
    for u in urls:
        print("  url " + u)
    print("MATERIALS=%d" % len({m["path"]: m for m in materials}))
    for m in materials:
        if m["path"] not in ("case.json", "task.md"):
            print("  %s (%s, %d bytes)" % (m["path"], m["kind"], m["size"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
