#!/usr/bin/env python3
"""Read the runtime case for "Generating and Refining Experimental Plans" and extract materials.

Usage:
    python3 scripts/read_case.py --input /input --work /app/work [--case /input/case.json]

Writes <work>/case_brief.json (case_id, output_contract, task_instruction, top-level keys found,
objective/budget/deadline/contract summaries, source list, materials index) and extracts every
input material to <work>/materials/<idx>_<name>.txt (PDF via pdftotext/PyMuPDF/pypdf/
pdfplumber/builtin fallback; DOCX zip+xml; JSON flattened; CSV/TSV/MD/TEX/TXT text).

The hidden case schema can vary; <work>/case_brief.json records which top-level keys were found
(`plan_keys`) and the raw case path so extract_plan.py can adapt. Never fabricates content.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from pdf_text import extract_pdf_text  # noqa: E402

SKIP_NAMES = {"case.json", "task.md", "organizer-workorder.json", "output-contract.md",
              "capability_scope.json", "resources.yaml", "environment.json"}
TEXT_EXT = {".txt", ".md", ".tex", ".csv", ".tsv", ".json", ".jsonl", ".html", ".htm",
            ".xml", ".rtf", ".bib", ".r", ".py", ".yaml", ".yml"}
MAX_TEXT_BYTES = 4_000_000


def jload(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8", errors="replace"))
    except Exception:  # noqa: BLE001
        return None


def flatten_json(obj, prefix="", out=None):
    out = [] if out is None else out

    def walk(o, pre):
        if isinstance(o, dict):
            for k, v in o.items():
                walk(v, f"{pre}.{k}" if pre else str(k))
        elif isinstance(o, list):
            for i, v in enumerate(o):
                walk(v, f"{pre}[{i}]")
        else:
            s = "" if o is None else str(o)
            out.append(f"{pre}: {s}" if pre else s)

    walk(obj, prefix)
    return out


def html_to_text(s: str) -> str:
    s = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", s)
    s = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>|</h[1-6]>", "\n", s)
    s = re.sub(r"<[^>]+>", " ", s)
    import html as _html
    return re.sub(r"[ \t]+", " ", _html.unescape(s))


def docx_text(p: Path) -> str:
    with zipfile.ZipFile(p) as z:
        names = [n for n in z.namelist() if n == "word/document.xml"]
        if not names:
            return ""
        xml = z.read(names[0]).decode("utf-8", "replace")
    import html as _html
    out = []
    for para in re.split(r"</w:p>", xml):
        txt = "".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", para))
        txt = _html.unescape(txt).strip()
        if txt:
            out.append(txt)
    return "\n\n".join(out)


def extract_text(p: Path) -> tuple[str, str]:
    ext = p.suffix.lower()
    try:
        if ext == ".pdf":
            return extract_pdf_text(p)
        if ext == ".docx":
            return docx_text(p), "docx-zip"
        if ext in (".json", ".jsonl"):
            d = jload(p)
            if d is not None:
                return "\n".join(flatten_json(d)), "json-flatten"
            return p.read_text(encoding="utf-8", errors="replace"), "text"
        if ext in (".html", ".htm"):
            return html_to_text(p.read_text(encoding="utf-8", errors="replace")), "html"
        if ext in TEXT_EXT:
            raw = p.read_bytes()[:MAX_TEXT_BYTES]
            for enc in ("utf-8", "utf-8-sig", "gb18030", "latin-1"):
                try:
                    return raw.decode(enc), "text"
                except UnicodeDecodeError:
                    continue
            return raw.decode("utf-8", "replace"), "text"
    except Exception as e:  # noqa: BLE001
        return "", f"error:{type(e).__name__}"
    return "", "unsupported"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--case", default="")
    a = ap.parse_args()
    inp = Path(a.input)
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    cands = [Path(a.case)] if a.case else []
    cands += [inp / "case.json", inp / "task.json", inp / "input" / "case.json"]
    case_path = next((p for p in cands if p.is_file()), None)
    if case_path is None:
        print("ERROR: no case.json found. Tried:", [str(p) for p in cands]); return 2
    case = jload(case_path) or {}
    work.mkdir(parents=True, exist_ok=True)
    (work / "case.json").write_text(json.dumps(case, ensure_ascii=False, indent=1), encoding="utf-8")

    def first_present(*keys, default=""):
        for k in keys:
            if k in case and case[k] not in (None, "", [], {}):
                return case[k]
        return default

    def count_of(*keys):
        for k in keys:
            v = case.get(k)
            if isinstance(v, list):
                return len(v)
            if isinstance(v, dict):
                return len(v)
        return 0

    objective = first_present("objective", "research_objective", "goal", "research_goal", "aim")
    if isinstance(objective, dict):
        objective = objective.get("statement") or objective.get("text") or json.dumps(objective, ensure_ascii=False)
    plan_keys = [k for k in case.keys() if re.search(
        r"plan|version|candidate|variant", k, re.I)]
    contract_keys = [k for k in case.keys() if re.search(
        r"resource|price|contract|budget|deadline|parameter|validation|domain|equipment|catalog|booking|schedule",
        k, re.I)]
    sources = case.get("sources") or case.get("materials") or case.get("documents") or []
    brief = {
        "case_id": str(case.get("case_id") or case.get("id") or "case"),
        "topic_title": case.get("topic_title") or case.get("title") or "",
        "domain": case.get("domain") or "",
        "task_instruction": case.get("task_instruction") or first_present("task", "instruction") or "",
        "objective": objective,
        "output_contract": case.get("output_contract") or {},
        "material_version": case.get("material_version") or case.get("version") or "",
        "plan_keys": plan_keys,
        "contract_keys": contract_keys,
        "counts": {
            "candidate_plans": count_of("candidate_plans", "plans", "candidate_versions", "versions"),
            "parameter_domains": count_of("parameter_domains", "domains", "parameter_limits"),
            "required_validation": count_of("required_validation", "validations", "required_validations",
                                            "validation_rules"),
            "price_contracts": count_of("price_contracts", "prices", "price_catalog", "catalog"),
            "resources": count_of("resource_contracts", "resources", "equipment", "equipment_list"),
        },
        "sources": sources if isinstance(sources, list) else [],
        "budget": first_present("budget", "budget_contract"),
        "deadline": first_present("deadline", "time_window", "window", "timeline"),
        "input_dir": str(inp),
        "case_path": str(case_path),
        "all_files": [],
    }
    # materials
    mat_dir = work / "materials"
    mat_dir.mkdir(parents=True, exist_ok=True)
    index = []
    files = []
    for p in sorted(inp.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(inp)
        if p.name in SKIP_NAMES and len(rel.parts) == 1:
            continue
        if any(part in ("__pycache__", ".git") for part in rel.parts):
            continue
        files.append(p)
    for i, p in enumerate(files):
        rel = p.relative_to(inp)
        safe = re.sub(r"[^A-Za-z0-9_.\-]+", "_", str(rel).replace("/", "__"))[:80]
        txt, backend = extract_text(p)
        out_name = f"{i:02d}_{safe}.txt"
        (mat_dir / out_name).write_text(txt, encoding="utf-8")
        index.append({"index": i, "source_path": str(rel), "kind": p.suffix.lower().lstrip(".") or "text",
                      "bytes": p.stat().st_size, "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                      "text_file": out_name, "chars": len(txt), "backend": backend,
                      "ocr_warning": (backend in ("none", "builtin-fallback")
                                      and p.suffix.lower() == ".pdf" and len(txt) < 200)})
    (work / "materials_index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1),
                                               encoding="utf-8")
    brief["all_files"] = [r["source_path"] for r in index]
    (work / "case_brief.json").write_text(json.dumps(brief, ensure_ascii=False, indent=1),
                                         encoding="utf-8")
    print("CASE", brief["case_id"], "|", brief["topic_title"], "|", brief["domain"])
    print("objective:", str(objective)[:160])
    print("plan keys:", brief["plan_keys"], "| contract keys:", brief["contract_keys"])
    print("counts:", brief["counts"])
    print("output_contract keys:", ", ".join(brief["output_contract"].keys()) or "(none)")
    print("materials:")
    for r in index:
        print(f"  [{r['index']:02d}] {r['source_path']}  {r['bytes']}B -> {r['chars']} chars ({r['backend']})"
              + ("  OCR/EXTRACT-WARNING" if r["ocr_warning"] else ""))
    print("wrote", work / "case_brief.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
