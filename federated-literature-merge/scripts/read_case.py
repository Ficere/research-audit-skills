#!/usr/bin/env python3
"""Step 0/1: discover the federated-search case: contract, topic, databases, stored responses.

Files under /input are classified so later scripts know what is what:
  response    stored database responses (json/jsonl/xml/csv) - the primary evidence
  existing    organizer-local incremental import state / existing records
  query_log   recorded queries / request logs
  references  retained reference graph / seed list
  brief       case.json / task.md / other docs

Writes `case_brief.json`:
  case_id, output_contract, contract_keys, task_instruction, research_question,
  databases[], constraints{max_records, max_queries, year_from, year_to, language, ...},
  files[{path, kind, bytes, sha256, suffix}], hints, assumptions.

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

DATA_EXT = {".json", ".jsonl", ".jsonl.gz", ".ndjson", ".xml", ".csv", ".tsv"}
DOC_EXT = {".md", ".txt", ".rst", ".html", ".htm"}

DB_NAMES = {
    "crossref": [r"cross[ -]?ref"],
    "europepmc": [r"europe[\s_-]*pmc|\bepmc\b"],
    "pubmed": [r"pub[\s_-]*med|\bpmids?\b"],
    "openalex": [r"open[\s_-]*alex"],
    "semantic_scholar": [r"semantic[\s_-]*scholar|\bs2\b"],
    "arxiv": [r"arxiv"],
    "doaj": [r"\bdoaj\b"],
    "scopus": [r"scopus"],
    "wos": [r"web\s*of\s*science|\bwos\b"],
    "cnki": [r"\bcnki\b"],
    "dblp": [r"\bdblp\b"],
    "pubmed_central": [r"pubmed[\s_-]*central|\bpmc\b"],
    "publisher": [r"publisher|crossref-publisher|springer|elsevier|wiley|nature|science|tandfonline|sage|mdpi|frontiers|\bplos\b|iop|acs|rsc"],
}

KEYWORDS_FOR_KIND = {
    "existing": r"existing|import|state|inventory|previous|already|baseline|prior|current_records|dedup_state",
    "query_log": r"quer|search_log|request_log|request|search_history|queries",
    "references": r"reference_graph|references|citation_graph|seed|retained|graph",
}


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


def peek_json_kind(p: Path, kind: str) -> str:
    """Refine ambiguous name-based kinds by looking at JSON shape (best effort)."""
    if kind not in ("query_log", "references") or p.suffix.lower() not in (".json", ".jsonl"):
        return kind
    try:
        if p.stat().st_size > 8_000_000:
            return kind
        text = p.read_text(encoding="utf-8", errors="replace")
        objs = []
        if p.suffix.lower() == ".jsonl":
            for line in text.splitlines():
                if line.strip():
                    objs.append(json.loads(line))
        else:
            data = json.loads(text)
            objs = data if isinstance(data, list) else [data]
    except Exception:  # noqa: BLE001
        return kind
    wrapper = False
    record_like = 0
    query_like = 0
    for o in objs[:5]:
        if isinstance(o, dict):
            if "message" in o and isinstance(o.get("message"), dict) and "items" in o["message"]:
                wrapper = True
            if "resultList" in o or ("results" in o and isinstance(o.get("results"), list)) or \
                    ("data" in o and isinstance(o.get("data"), list)) or ("result" in o and isinstance(o.get("result"), dict) and "uids" in o["result"]):
                wrapper = True
            if any(k in o for k in ("query", "q", "search", "term", "query_string", "queries")):
                query_like += 1
            if any(isinstance(o.get(k), str) for k in ("title", "doi", "DOI")) or "items" in o:
                record_like += 1
    if kind == "query_log":
        if wrapper and not query_like:
            return "response"
        if query_like or any(isinstance(o, str) for o in objs[:5]):
            return "query_log"
        return "query_log"
    # references: keep as references (used for recall checks) unless clearly a DB response wrapper
    if wrapper and not any(k in str(objs[0])[:2000] for k in ("nodes", "edges", "references")):
        return "response"
    return kind


def classify_file(p: Path, rel: str) -> str:
    low = rel.lower()
    suffix = "".join(p.suffixes[-2:]) if low.endswith(".jsonl.gz") else p.suffix.lower()
    if low in ("case.json", "task.md"):
        return "brief"
    # explicit directory naming wins
    if re.search(r"(^|/)(existing|state|import|incremental)(/|_)", low) or re.search(KEYWORDS_FOR_KIND["existing"], p.stem.lower()):
        if suffix in DATA_EXT:
            return "existing"
    if re.search(KEYWORDS_FOR_KIND["query_log"], p.stem.lower()) and suffix in DATA_EXT | DOC_EXT:
        return "query_log"
    if re.search(KEYWORDS_FOR_KIND["references"], p.stem.lower()) and suffix in DATA_EXT:
        return "references"
    if suffix in DATA_EXT:
        kind = "response"
        return peek_json_kind(p, kind)
    if suffix in DOC_EXT:
        return "text"
    return "other"


def detect_db_from_text(text: str) -> str:
    low = text.lower()
    for db, pats in DB_NAMES.items():
        for pat in pats:
            if re.search(pat, low):
                return db
    return ""


def discover(input_dir: Path):
    files = []
    for p in sorted(input_dir.rglob("*")):
        if not p.is_file():
            continue
        rel = str(p.relative_to(input_dir))
        if rel.startswith("."):
            continue
        kind = classify_file(p, rel)
        kind = peek_json_kind(p, kind) if kind in ("existing", "references") else kind
        db = detect_db_from_text(rel) if kind in ("response", "existing") else ""
        files.append({
            "path": rel, "abs_path": str(p.resolve()), "kind": kind, "db_hint": db,
            "suffix": p.suffix.lower(), "bytes": p.stat().st_size, "sha256": sha256_file(p),
        })
    return files


def first_json(input_dir: Path):
    for name in ("case.json",):
        p = input_dir / name
        if p.exists():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                pass
    for p in sorted(input_dir.glob("*.json")):
        if p.name.lower() == "case.json":
            continue
    return {}


def collect_hints(case: dict, task_text: str):
    hints = {"databases": [], "question": [], "constraints": [], "queries": [], "import_state": []}
    for path, val in walk_leaves(case):
        if not isinstance(val, (str, int, float, bool)) or val is None:
            continue
        sval = str(val)
        low = path.lower()
        if any(k in low for k in ("database", "databases", "sources", "source_list", "db", "repositories")):
            if len(sval) <= 200 and not low.endswith("source_id"):
                hints["databases"].append({"from": path, "value": sval})
        if any(k in low for k in ("question", "research_question", "topic", "query", "objective", "title", "task")):
            if len(sval) <= 500 and len(sval) > 3:
                hints["question"].append({"from": path, "value": sval})
        if any(k in low for k in ("max_record", "limit", "max_query", "quota", "budget", "year", "language", "page_size", "rows")):
            if isinstance(val, (int, float)) or re.fullmatch(r"\d{4}", sval.strip()):
                hints["constraints"].append({"from": path, "key": path.split(".")[-1].lower(), "value": val})
        if "import" in low or "existing" in low or "state" in low:
            hints["import_state"].append({"from": path, "value": sval[:300]})
    # free-text DB mentions in task.md / task_instruction
    text = task_text + "\n" + str(case.get("task_instruction", ""))
    for db, pats in DB_NAMES.items():
        for pat in pats:
            if re.search(pat, text, re.I):
                hints["databases"].append({"from": "text", "value": db})
                break
    # year ranges
    for m in re.finditer(r"(?:19|20)\d{2}\s*[-–~至到]\s*(?:19|20)\d{2}", text):
        a, b = re.split(r"\s*[-–~至到]\s*", m.group(0))
        hints["constraints"].append({"from": "text", "key": "year_from", "value": int(a)})
        hints["constraints"].append({"from": "text", "key": "year_to", "value": int(b)})
    for pat, key in ((r"(?:at most|no more than|max(?:imum)?|limit(?:ed)? to|不超过|最多)\s*(\d+)\s*(?:records?|results?|papers?|条|篇)", "max_records"),
                     (r"(?:at most|no more than|max(?:imum)?|不超过|最多)\s*(\d+)\s*(?:queries|requests?|calls?|次查询|次请求)", "max_queries")):
        for m in re.finditer(pat, text, re.I):
            hints["constraints"].append({"from": "text", "key": key, "value": int(m.group(1))})
    return hints


def uniq_names(items):
    out = []
    for x in items:
        v = x.get("value")
        if v and v not in out:
            out.append(v)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    inp = Path(args.input)
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    case = first_json(inp)
    task_text = ""
    tp = inp / "task.md"
    if tp.exists():
        task_text = tp.read_text(encoding="utf-8", errors="replace")
    if not task_text:
        for p in inp.rglob("task*.md"):
            task_text += "\n" + p.read_text(encoding="utf-8", errors="replace")

    files = discover(inp)
    hints = collect_hints(case, task_text)
    constraints = {"max_records": None, "max_queries": None, "year_from": None, "year_to": None,
                   "language": None, "page_size": None}
    for h in hints["constraints"]:
        key = str(h.get("key", "")).lower()
        val = h.get("value")
        if key in ("max_record", "max_records", "limit", "max_results", "page_size", "rows"):
            k = "page_size" if key in ("page_size", "rows") else "max_records"
            if constraints[k] is None:
                try:
                    constraints[k] = int(val)
                except (TypeError, ValueError):
                    pass
        elif key in ("max_query", "max_queries", "quota", "budget"):
            if constraints["max_queries"] is None:
                try:
                    constraints["max_queries"] = int(val)
                except (TypeError, ValueError):
                    pass
        elif key in ("year_from", "year_to"):
            constraints[key] = int(val)
        elif "lang" in key:
            constraints["language"] = str(val)

    dbs = []
    for v in uniq_names(hints["databases"]):
        # normalize display value to known db or keep raw
        mapped = ""
        for db, pats in DB_NAMES.items():
            if any(re.search(p, v, re.I) for p in pats):
                mapped = db
                break
        val = mapped
        if val and val not in dbs:
            dbs.append(val)
    # databases implied by response files
    for f in files:
        if f["kind"] in ("response", "existing") and f["db_hint"] and f["db_hint"] not in dbs:
            dbs.append(f["db_hint"])

    question = ""
    for h in hints["question"]:
        if h["from"].endswith(("research_question", "question", "topic", "title")) and len(str(h["value"])) > 5:
            question = str(h["value"])
            break
    if not question:
        for h in hints["question"]:
            if h["from"].endswith("task_instruction") and len(str(h["value"])) > 5:
                question = str(h["value"])[:300]
                break
    if not question:
        question = case.get("task_instruction") or (task_text[:300] if task_text else "")

    contract = case.get("output_contract")
    if not isinstance(contract, dict):
        contract = {}
    contract_keys = list(contract.keys())
    if "case_id" not in contract_keys:
        contract_keys = ["case_id"] + contract_keys

    response_files = [f for f in files if f["kind"] == "response"]
    existing_files = [f for f in files if f["kind"] == "existing"]
    query_files = [f for f in files if f["kind"] == "query_log"]
    ref_files = [f for f in files if f["kind"] == "references"]

    assumptions = []
    if not dbs:
        assumptions.append("database list not stated; infer from response file names/wrappers")
    if not response_files:
        assumptions.append("no stored response files found; live retrieval via available tools/network is required and must be recorded honestly")
    if constraints["max_records"] is None:
        assumptions.append("max_records not stated; keep all parsed records and report counts")
    if not existing_files:
        assumptions.append("no organizer-local import state provided; all merged records are reported as new")

    brief = {
        "case_id": case.get("case_id") or case.get("id") or "UNKNOWN",
        "output_contract": contract,
        "contract_keys": contract_keys,
        "contract_descriptions": {k: (v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)) for k, v in contract.items()},
        "task_instruction": case.get("task_instruction") or case.get("task") or "",
        "task_md_chars": len(task_text),
        "research_question": question,
        "databases": dbs,
        "constraints": constraints,
        "hints": hints,
        "assumptions": assumptions,
        "files": [{"path": f["path"], "kind": f["kind"], "db_hint": f["db_hint"], "suffix": f["suffix"],
                   "bytes": f["bytes"], "sha256": f["sha256"]} for f in files],
        "response_files": [f["path"] for f in response_files],
        "existing_files": [f["path"] for f in existing_files],
        "query_files": [f["path"] for f in query_files],
        "reference_files": [f["path"] for f in ref_files],
        "has_case_json": bool(case),
    }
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
            print(f"WARN: bad overrides: {exc}", file=sys.stderr)

    out = Path(args.out) if args.out else work / "case_brief.json"
    out.write_text(json.dumps(brief, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"CASE {brief['case_id']} | question: {str(brief['research_question'])[:140]}")
    print(f"DATABASES {brief['databases']}")
    print(f"FILES response={len(response_files)} existing={len(existing_files)} query={len(query_files)} "
          f"refs={len(ref_files)} other={len(files) - len(response_files) - len(existing_files) - len(query_files) - len(ref_files)}")
    for f in files:
        print(f"  [{f['kind']}] {f['path']} ({f['bytes']} B)")
    print("CONTRACT " + (", ".join(contract_keys) if contract_keys else "(none declared)"))
    print(f"WROTE {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
