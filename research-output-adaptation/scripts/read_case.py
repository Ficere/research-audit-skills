#!/usr/bin/env python3
"""Step 0/1: discover the case contract, source files and audience/genre constraints.

Reads /input/case.json + /input/task.md (and any other files) and writes a compact
`case_brief.json`:

  case_id, output_contract, task_instruction, audience, genre, language,
  constraints {max_words, min_words, max_chars, min_chars, required_sections, ...},
  source_files [{path, kind, text_extractable, bytes, sha256}],
  hints (raw key -> value matches), assumptions.

This is a discovery aid, not a replacement for reading the actual case files.
The agent MUST read case.json and task.md itself and may correct the brief via
`case_brief.overrides.json` (same schema, merged on top).

Usage:
  python3 read_case.py --input /input --work /app/work
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

TEXT_EXT = {".md", ".markdown", ".txt", ".rst", ".tex", ".csv", ".tsv", ".json", ".jsonl", ".yaml", ".yml", ".html", ".htm", ".xml", ".srt"}
PDF_EXT = {".pdf"}
DOC_EXT = {".docx", ".doc", ".odt", ".rtf"}
META_NAMES = {"case.json", "task.md"}

AUDIENCE_RE = [
    r"(?:target[ _-]?)?(?:audience|reader|readers?|for)\s*[：:=]\s*([^\n;。]{2,60})",
    r"(?:目标读者|目标受众|读者对象|受众)[：:]\s*([^\n;。]{2,60})",
    r"面向\s*([^\n;，。]{2,30})",
]
GENRE_RE = [
    r"(?:genre|format|output[_ ]?type|register|文体|体裁|产出类型)[：:=]\s*([^\n;。]{2,40})",
]
LANG_RE = [
    r"(?:language|语言)[：:=]\s*([A-Za-z\u4e00-\u9fff]{2,20})",
]
LIMIT_RE = [
    (r"(?:at most|no more than|maximum(?: of)?|max\.?|under|within|≤|<=|不超过|最多|限)\s*(\d[\d,]*)\s*(words?|characters?|chars?|字|词)", "max"),
    (r"(\d[\d,]*)\s*(?:words?|characters?|chars?|字|词)\s*(?:or less|以内|内|max)", "max"),
    (r"(?:at least|minimum(?: of)?|min\.?|不少于|至少)\s*(\d[\d,]*)\s*(words?|characters?|chars?|字|词)", "min"),
    (r"(\d[\d,]*)\s*[-–~至到]\s*(\d[\d,]*)\s*(?:words?|字|词)", "range"),
]

BOILERPLATE_NAME_RE = re.compile(r"(glossary|terminolog|style|format|template|vocab|terms)", re.I)


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def walk_leaves(obj, path=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from walk_leaves(v, f"{path}.{k}" if path else str(k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from walk_leaves(v, f"{path}[{i}]")
    elif isinstance(obj, (str, int, float, bool)) or obj is None:
        yield path, obj


def classify_file(p: Path) -> str:
    ext = p.suffix.lower()
    if ext in PDF_EXT:
        return "pdf"
    if ext in TEXT_EXT:
        if p.name.lower() == "task.md":
            return "task"
        if p.name.lower() == "case.json":
            return "case"
        if BOILERPLATE_NAME_RE.search(p.name) or BOILERPLATE_NAME_RE.search(str(p.parent)):
            return "support"
        return "text"
    if ext in DOC_EXT:
        return "office"
    return "other"


def discover(input_dir: Path):
    files = []
    for p in sorted(input_dir.rglob("*")):
        if not p.is_file():
            continue
        rel = str(p.relative_to(input_dir))
        if rel.startswith("."):
            continue
        kind = classify_file(p)
        files.append({
            "path": rel,
            "abs_path": str(p.resolve()),
            "kind": kind,
            "suffix": p.suffix.lower(),
            "text_extractable": p.suffix.lower() in TEXT_EXT or p.suffix.lower() in PDF_EXT,
            "bytes": p.stat().st_size,
            "sha256": sha256_file(p),
        })
    return files


def as_text(v) -> str:
    if isinstance(v, str):
        return v
    if isinstance(v, (int, float, bool)):
        return str(v)
    return ""


def collect_hints(case: dict, task_text: str):
    hints = {"audience": [], "genre": [], "language": [], "constraints": [], "sections": []}
    # 1) structured keys from case.json
    for path, val in walk_leaves(case):
        if not isinstance(val, (str, int, float, bool)) or val is None:
            continue
        sval = str(val)
        low = path.lower()
        if any(k in low for k in ("audience", "reader", "target_reader", "for_whom")):
            if len(sval) <= 200:
                hints["audience"].append({"from": path, "value": sval})
        if any(k in low for k in ("genre", "register", "output_type", "text_type", "document_type")):
            if len(sval) <= 200:
                hints["genre"].append({"from": path, "value": sval})
        if "lang" in low and len(sval) <= 60:
            hints["language"].append({"from": path, "value": sval})
        if any(k in low for k in ("max_word", "min_word", "word_limit", "max_char", "min_char", "char_limit", "length", "token_limit")):
            if isinstance(val, (int, float)) or re.fullmatch(r"\d[\d,]*", sval.strip()):
                hints["constraints"].append({"from": path, "key": path.split(".")[-1].lower(), "value": val})
        if any(k in low for k in ("required_section", "sections", "structure")):
            if isinstance(val, str) and len(sval) <= 300:
                hints["sections"].append({"from": path, "value": sval})
            elif isinstance(val, list) and all(isinstance(x, str) for x in val) and len(val) <= 12:
                hints["sections"].append({"from": path, "value": val})
    # 2) free-text regexes over task.md + task_instruction
    text = task_text + "\n" + str(case.get("task_instruction", ""))
    for pat in AUDIENCE_RE:
        for m in re.finditer(pat, text, re.I):
            hints["audience"].append({"from": "text", "value": m.group(1).strip()})
    for pat in GENRE_RE:
        for m in re.finditer(pat, text, re.I):
            hints["genre"].append({"from": "text", "value": m.group(1).strip()})
    for pat in LANG_RE:
        for m in re.finditer(pat, text, re.I):
            hints["language"].append({"from": "text", "value": m.group(1).strip()})
    for pat, kind in LIMIT_RE:
        for m in re.finditer(pat, text, re.I):
            try:
                if kind == "range":
                    hints["constraints"].append({"from": "text", "key": "min", "value": int(m.group(1).replace(",", "")), "unit": m.group(3) or "words"})
                    hints["constraints"].append({"from": "text", "key": "max", "value": int(m.group(2).replace(",", "")), "unit": m.group(3) or "words"})
                else:
                    unit = m.group(2) if (m.lastindex or 0) >= 2 else "words"
                    hints["constraints"].append({"from": "text", "key": kind, "value": int(m.group(1).replace(",", "")), "unit": unit})
            except (ValueError, IndexError):
                continue
    return hints


def parse_constraints(hints):
    c = {
        "max_words": None, "min_words": None, "max_chars": None, "min_chars": None,
        "required_sections": [], "jargon_policy": None, "language": None,
    }
    for h in hints.get("constraints", []):
        key = str(h.get("key", "")).lower()
        val = h.get("value")
        unit = str(h.get("unit", "") or "").lower()
        try:
            ival = int(val)
        except (TypeError, ValueError):
            continue
        if not key:
            key = h.get("from", "").split(".")[-1].lower()
            if key in ("length", "token_limit"):
                key = "max_words"
        is_char = ("char" in key) or unit in ("characters", "character", "chars", "char", "字")
        is_min = "min" in key or "min" in unit
        if is_char:
            if is_min:
                c["min_chars"] = c["min_chars"] or ival
            else:
                c["max_chars"] = c["max_chars"] or ival
        else:
            if is_min:
                c["min_words"] = c["min_words"] or ival
            else:
                c["max_words"] = c["max_words"] or ival
    for h in hints.get("sections", []):
        v = h.get("value")
        if isinstance(v, list):
            c["required_sections"].extend([str(x) for x in v])
        elif isinstance(v, str):
            parts = [x.strip(" -•\t") for x in re.split(r"[,，;；/、|]+|\bthen\b", v) if x.strip(" -•\t")]
            c["required_sections"].extend(parts)
    # de-dup, keep order
    seen = set()
    c["required_sections"] = [s for s in c["required_sections"] if not (s in seen or seen.add(s))]
    langs = hints.get("language") or []
    if langs:
        c["language"] = str(langs[0].get("value"))
    return c


def first_value(hints, key, default=None):
    arr = hints.get(key) or []
    return str(arr[0].get("value")) if arr else default


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    inp = Path(args.input)
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)

    case_path = inp / "case.json"
    task_path = inp / "task.md"
    case = {}
    if case_path.exists():
        try:
            case = json.loads(case_path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            print(f"WARN: case.json not valid JSON: {exc}", file=sys.stderr)
            case = {}
    task_text = task_path.read_text(encoding="utf-8", errors="replace") if task_path.exists() else ""
    if not task_text:
        for p in inp.rglob("task*.md"):
            task_text += "\n" + p.read_text(encoding="utf-8", errors="replace")

    files = discover(inp)
    hints = collect_hints(case, task_text)
    constraints = parse_constraints(hints)

    assumptions = []
    audience = first_value(hints, "audience")
    if not audience or len(audience) > 120:
        audience = "unspecified (infer from task.md; prefer a general but scientifically literate reader)"
        assumptions.append("audience not stated explicitly")
    genre = first_value(hints, "genre")
    if not genre or len(genre) > 80:
        genre = "unspecified (infer from task.md; if the source is a paper, default to a faithful research brief)"
        assumptions.append("genre not stated explicitly")
    language = constraints.get("language") or "match the language of the source/task"
    for k in ("max_words", "min_words", "max_chars", "min_chars"):
        if constraints.get(k) is None:
            assumptions.append(f"{k} not stated; do not invent a limit, report actual length")

    contract = case.get("output_contract")
    if not isinstance(contract, dict):
        contract = {}
    contract_keys = list(contract.keys())

    brief = {
        "case_id": case.get("case_id") or case.get("id") or "UNKNOWN",
        "output_contract": contract,
        "contract_keys": contract_keys,
        "contract_descriptions": {k: (v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)) for k, v in contract.items()},
        "task_instruction": case.get("task_instruction") or case.get("task") or "",
        "task_md_chars": len(task_text),
        "audience": audience,
        "genre": genre,
        "language": language,
        "constraints": constraints,
        "hints": hints,
        "assumptions": assumptions,
        "source_files": [f for f in files if f["kind"] not in ("case", "task")],
        "all_input_files": [{"path": f["path"], "kind": f["kind"], "bytes": f["bytes"]} for f in files],
        "has_case_json": bool(case),
        "has_task_md": bool(task_text),
    }

    # optional manual overrides (agent-authored), merged shallowly with dict-merge for constraints
    ov_path = work / "case_brief.overrides.json"
    if ov_path.exists():
        try:
            ov = json.loads(ov_path.read_text(encoding="utf-8"))
            for k, v in ov.items():
                if k == "constraints" and isinstance(v, dict):
                    brief["constraints"].update(v)
                else:
                    brief[k] = v
            brief["overrides_applied"] = str(ov_path)
        except Exception as exc:  # noqa: BLE001
            print(f"WARN: bad overrides file: {exc}", file=sys.stderr)

    out = Path(args.out) if args.out else work / "case_brief.json"
    out.write_text(json.dumps(brief, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"CASE {brief['case_id']} | genre: {brief['genre']} | audience: {brief['audience']}")
    print(f"LANG {brief['language']} | constraints: {json.dumps({k: v for k, v in brief['constraints'].items() if v not in (None, [], '')}, ensure_ascii=False)}")
    print("CONTRACT " + (", ".join(contract_keys) if contract_keys else "(none declared — write result.json with case_id + artifacts + status)"))
    print(f"INPUT FILES {len(files)}: " + ", ".join(f"{f['path']}[{f['kind']}]" for f in files[:20]))
    print(f"WROTE {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
