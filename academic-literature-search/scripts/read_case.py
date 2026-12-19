#!/usr/bin/env python3
"""Step 0/1: discover the academic literature search case.

Reads /input/case.json + task.md and classifies every material file:
  stored_results : search results already saved for you (json/jsonl/xml/csv)
  seeds          : known/seed/key reference papers to check recall against
  query_logs     : previously recorded queries
  lexicon        : synonym / abbreviation / concept files
  text           : other docs
Writes `case_brief.json` with case_id, output_contract, research question, concepts/synonyms,
constraints, databases seen, file inventory and assumptions.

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

DATA_EXT = {".json", ".jsonl", ".ndjson", ".xml", ".csv", ".tsv"}
DOC_EXT = {".md", ".txt", ".rst", ".html", ".htm", ".yaml", ".yml"}

DB_PATTERNS = {
    "openalex": r"open[\s_-]*alex",
    "europepmc": r"europe[\s_-]*pmc|\bepmc\b",
    "pubmed": r"pub[\s_-]*med|\bpmids?\b",
    "crossref": r"cross[\s_-]*ref",
    "semantic_scholar": r"semantic[\s_-]*scholar|\bs2\b",
    "arxiv": r"arxiv",
    "google_scholar": r"google[\s_-]*scholar|\bscholar\b",
    "web": r"web[\s_-]*search|\bweb\b|bing|duckduckgo|serp",
    "cnki": r"\bcnki\b|知网",
    "wanfang": r"wanfang|万方",
    "dblp": r"\bdblp\b",
    "doaj": r"\bdoaj\b",
    "pubmed_central": r"pubmed[\s_-]*central|\bpmc\b",
}
SEED_NAME_RE = re.compile(r"seed|known|key_paper|keypaper|gold|reference|must_find|expected", re.I)
QUERY_NAME_RE = re.compile(r"quer|search_log|request_log|plan", re.I)
LEXICON_NAME_RE = re.compile(r"synonym|lexicon|concept|glossary|term|expansion|vocab|thesaurus", re.I)
STOP = set("""a an the of and or in on for to with from by at as is are was were be been being this that these those
what which how does do did can could may might should would will not no than then there their its it we our us
study studies research paper papers review systematic effect effects impact role influence association between among
evidence analysis evaluation assessment find search literature""".split())

# question verbs/meta words that split or get removed when deriving concepts from a question
Q_SPLIT = re.compile(
    r"\b(?:of|on|in|for|to|between|among|with|and|or|does|do|did|is|are|was|were|the|a|an|whether|how|what|which|"
    r"can|could|may|might|will|would|should|that|this|by|from|as|at|into|about|vs|versus|compared|effect|effects|"
    r"impact|influence|role|association|relationship|reduce|reduces|reduction|lower|lowers|decrease|decreases|"
    r"increase|increases|improve|improves|improvement|affect|affects|determine|determines|evaluate|assess|compare|"
    r"using|use|study|studies|evidence|review|systematic|meta-analysis|analysis|there|also|more|most|less|least)\b", re.I)


def derive_concepts(question: str):
    """Derive 2-4 word concept phrases from a research question (deterministic, no NLP model).

    Split the question at prepositions/conjunctions/question verbs -> per segment keep content tokens;
    segments of <=3 tokens become one concept phrase (plus its hyphen/plural variants in plan_queries);
    longer segments are split into adjacent bigrams. Single-word question verbs are removed.
    """
    concepts = []
    for part in Q_SPLIT.split(str(question or "")):
        toks = [t for t in re.findall(r"[A-Za-z0-9][A-Za-z0-9\-]+", part.lower())
                if len(t) >= 3 and t not in STOP]
        if not toks:
            continue
        if len(toks) <= 3:
            phrase = " ".join(toks)
            concepts.append({"label": phrase, "terms": [phrase]})
        else:
            for i in range(0, len(toks) - 1, 2):
                phrase = " ".join(toks[i:i + 2])
                concepts.append({"label": phrase, "terms": [phrase]})
            if len(toks) % 2 == 1:
                concepts.append({"label": toks[-1], "terms": [toks[-1]]})
    out, seen = [], set()
    for c in concepts:
        if c["label"] not in seen:
            seen.add(c["label"])
            out.append(c)
    return out[:8]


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


def detect_db(text: str) -> str:
    low = text.lower()
    for db, pat in DB_PATTERNS.items():
        if re.search(pat, low):
            return db
    return ""


def peek_json(p: Path):
    try:
        if p.stat().st_size > 12_000_000:
            return None
        text = p.read_text(encoding="utf-8", errors="replace")
        if p.suffix.lower() == ".jsonl":
            out = []
            for line in text.splitlines()[:50]:
                if line.strip():
                    try:
                        out.append(json.loads(line))
                    except Exception:  # noqa: BLE001
                        pass
            return out
        return json.loads(text)
    except Exception:  # noqa: BLE001
        return None


def looks_like_record_list(objs) -> bool:
    if not isinstance(objs, list) or not objs:
        return False
    cnt = 0
    for o in objs[:20]:
        if isinstance(o, dict) and any(isinstance(o.get(k), str) for k in ("title", "Title", "display_name", "name")) and \
                any(k in o for k in ("doi", "DOI", "year", "url", "abstract", "snippet", "authors")):
            cnt += 1
    return cnt >= min(2, len(objs[:20]))


def classify_file(p: Path, rel: str):
    low = rel.lower()
    suffix = p.suffix.lower()
    if low in ("case.json", "task.md"):
        return "brief", ""
    db = detect_db(rel)
    if SEED_NAME_RE.search(p.stem) and suffix in DATA_EXT:
        return "seeds", db
    if LEXICON_NAME_RE.search(p.stem) and suffix in DATA_EXT | DOC_EXT:
        return "lexicon", db
    if QUERY_NAME_RE.search(p.stem) and suffix in DATA_EXT:
        return "query_logs", db
    if suffix in DATA_EXT:
        obj = peek_json(p) if suffix in (".json", ".jsonl") else None
        if obj is not None:
            if isinstance(obj, list) and looks_like_record_list(obj):
                return "stored_results", db
            if isinstance(obj, dict):
                for k in ("results", "data", "records", "items", "hits", "works", "docs", "entries", "candidates"):
                    v = obj.get(k)
                    if isinstance(v, list) and looks_like_record_list(v):
                        return "stored_results", db
                    if isinstance(v, dict) and isinstance(v.get("hits"), list) and looks_like_record_list(v["hits"]):
                        return "stored_results", db
                if looks_like_record_list([obj]):
                    return "stored_results", db
        return "stored_results", db
    if suffix in DOC_EXT:
        return "text", db
    return "other", db


def discover(input_dir: Path):
    files = []
    for p in sorted(input_dir.rglob("*")):
        if not p.is_file():
            continue
        rel = str(p.relative_to(input_dir))
        if rel.startswith("."):
            continue
        kind, db = classify_file(p, rel)
        files.append({"path": rel, "kind": kind, "db_hint": db, "suffix": p.suffix.lower(),
                      "bytes": p.stat().st_size, "sha256": sha256_file(p)})
    return files


def collect_case_hints(case: dict):
    hints = {"question": [], "constraints": [], "concepts": [], "synonyms": {}, "seeds": [], "keywords": []}
    for path, val in walk_leaves(case):
        if not isinstance(val, (str, int, float, bool)) or val is None:
            continue
        sval = str(val)
        low = path.lower()
        if any(k in low for k in ("research_question", "question", "topic", "objective", "query", "title")) and len(sval) > 4:
            if "output_contract" not in low:
                hints["question"].append({"from": path, "value": sval})
        if any(k in low for k in ("max_result", "max_record", "limit", "year", "language", "min_year", "recency", "top_k", "k_")):
            if isinstance(val, (int, float)) or re.fullmatch(r"\d{4}", sval.strip()):
                hints["constraints"].append({"from": path, "key": path.split(".")[-1].lower(), "value": val})
        if any(k in low for k in ("synonym", "expansion", "abbreviation")):
            if len(sval) <= 120 and "output_contract" not in low:
                hints["synonyms"].setdefault(path.split(".")[-1], []).append(sval)
        if any(k in low for k in ("keyword", "concept", "term")):
            if len(sval) <= 80 and "output_contract" not in low:
                hints["keywords"].append(sval)
        if any(k in low for k in ("seed", "known_paper", "key_paper", "reference", "must_find")):
            if len(sval) > 8 and "output_contract" not in low:
                hints["seeds"].append(sval)
    return hints


def parse_constraints(hints, task_text):
    c = {"max_results": None, "year_from": None, "year_to": None, "language": None, "prefer_recent": False}
    for h in hints["constraints"]:
        key = str(h.get("key", "")).lower()
        val = h.get("value")
        try:
            ival = int(val)
        except (TypeError, ValueError):
            continue
        if key in ("max_results", "max_result", "limit", "top_k", "k", "topk"):
            c["max_results"] = c["max_results"] or ival
        elif key in ("year_from", "min_year", "from_year", "start_year"):
            c["year_from"] = c["year_from"] or ival
        elif key in ("year_to", "max_year", "to_year", "end_year"):
            c["year_to"] = c["year_to"] or ival
        elif key in ("recency",):
            c["prefer_recent"] = bool(ival)
    for m in re.finditer(r"(?:19|20)\d{2}\s*[-–~至到]\s*(?:19|20)\d{2}", task_text):
        a, b = re.split(r"\s*[-–~至到]\s*", m.group(0))
        c["year_from"] = c["year_from"] or int(a)
        c["year_to"] = c["year_to"] or int(b)
    for m in re.finditer(r"(?:at most|no more than|top|limit(?:ed)? to|不超过|最多|前)\s*(\d+)\s*(?:results?|papers?|articles?|records?|篇|条)", task_text, re.I):
        c["max_results"] = c["max_results"] or int(m.group(1))
    m = re.search(r"(?:language|语言)\s*[：:=]?\s*([A-Za-z\u4e00-\u9fff]{2,12})", task_text, re.I)
    if m:
        c["language"] = c["language"] or m.group(1)
    return c


def load_lexicon(input_dir: Path, case: dict, files):
    lex = {"concepts": [], "synonyms": {}, "abbreviations": {}}
    for key in ("concepts", "synonyms", "expansions", "abbreviations", "terms", "lexicon"):
        v = case.get(key)
        if isinstance(v, list):
            if key == "concepts":
                lex["concepts"].extend(v)
            elif key == "synonyms":
                for x in v:
                    if isinstance(x, dict) and x.get("term"):
                        lex["synonyms"].setdefault(str(x["term"]).lower(), []).extend([str(s) for s in (x.get("synonyms") or [])])
            else:
                lex["synonyms"].setdefault(key, []).extend([str(x) for x in v if isinstance(x, str)])
        elif isinstance(v, dict):
            if key == "concepts":
                for k, vals in v.items():
                    lex["concepts"].append({"label": k, "terms": vals if isinstance(vals, list) else [str(vals)]})
            elif key == "synonyms":
                for k, vals in v.items():
                    lex["synonyms"].setdefault(str(k).lower(), []).extend(vals if isinstance(vals, list) else [str(vals)])
            else:
                lex["synonyms"].setdefault(key, []).extend([str(x) for x in v.keys()])
    for f in files:
        if f["kind"] != "lexicon":
            continue
        p = input_dir / f["path"]
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            continue
        if p.suffix.lower() in (".json", ".jsonl"):
            try:
                data = json.loads(text)
            except Exception:  # noqa: BLE001
                continue
            if isinstance(data, dict):
                if isinstance(data.get("concepts"), list):
                    lex["concepts"].extend(data["concepts"])
                for k, v in data.items():
                    if k in ("concepts",):
                        continue
                    if isinstance(v, list):
                        lex["synonyms"].setdefault(str(k).lower(), []).extend([str(x) for x in v if isinstance(x, str)])
                    elif isinstance(v, str):
                        lex["synonyms"].setdefault(str(k).lower(), []).append(v)
        else:
            for line in text.splitlines():
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                parts = re.split(r"\s*[:=\t]\s*|\s*,\s*", line)
                if len(parts) >= 2:
                    lex["synonyms"].setdefault(parts[0].lower(), []).extend([x for x in parts[1:] if x])
    return lex


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(errors="replace")
        except Exception:  # noqa: BLE001
            pass
    inp = Path(args.input)
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    case = {}
    if (inp / "case.json").exists():
        try:
            case = json.loads((inp / "case.json").read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            print(f"WARN bad case.json: {exc}", file=sys.stderr)
    task_text = ""
    if (inp / "task.md").exists():
        task_text = (inp / "task.md").read_text(encoding="utf-8", errors="replace")
    files = discover(inp)
    hints = collect_case_hints(case)
    constraints = parse_constraints(hints, task_text)
    lex = load_lexicon(inp, case, files)

    question = ""
    for h in hints["question"]:
        if any(h["from"].endswith(k) for k in ("research_question", "question", "topic", "objective")) and len(str(h["value"])) > 5:
            question = str(h["value"])
            break
    if not question:
        question = case.get("task_instruction") or task_text[:400]
    if not question:
        for h in hints["question"]:
            if 5 < len(str(h["value"])) <= 500:
                question = str(h["value"])
                break

    concepts = lex.get("concepts") or []
    if not concepts:
        # derive concept phrases from the question; merge lexicon synonyms per phrase
        derived = derive_concepts(question)
        if not derived and question:
            derived = [{"label": question[:60], "terms": [question[:60]]}]
        for c in derived:
            terms = list(c["terms"])
            for t in list(terms):
                terms += lex["synonyms"].get(t.lower(), [])
            c["terms"] = list(dict.fromkeys([t for t in terms if t]))
        concepts = derived
    if not case.get("concepts") and hints["keywords"]:
        # merge explicit keywords into first concept group as additional terms if not already present
        extra = [k for k in hints["keywords"] if k not in STOP and len(k) > 2]
        if concepts:
            concepts[0]["terms"] = list(dict.fromkeys(concepts[0]["terms"] + extra[:8]))

    dbs = []
    for f in files:
        if f["kind"] == "stored_results" and f["db_hint"] and f["db_hint"] not in dbs:
            dbs.append(f["db_hint"])
    for db in ("openalex", "europepmc", "pubmed", "crossref", "semantic_scholar", "arxiv"):
        if re.search(DB_PATTERNS[db], task_text, re.I) or re.search(DB_PATTERNS[db], json.dumps(case, ensure_ascii=False), re.I):
            if db not in dbs:
                dbs.append(db)

    contract = case.get("output_contract") if isinstance(case.get("output_contract"), dict) else {}
    contract_keys = ["case_id"] + [k for k in contract.keys() if k != "case_id"]
    stored = [f for f in files if f["kind"] == "stored_results"]
    seeds = [f for f in files if f["kind"] == "seeds"]
    qlogs = [f for f in files if f["kind"] == "query_logs"]
    assumptions = []
    if not stored:
        assumptions.append("no stored search-result files found; live retrieval via runtime web/http/browser tools is required and every query/response must be recorded")
    if not seeds:
        assumptions.append("no known/seed paper list provided; recall is reported only as observed coverage, not against an external gold set")
    if constraints["max_results"] is None:
        assumptions.append("max_results not stated; include all candidates above threshold and report counts")
    if constraints["year_from"] is None and constraints["year_to"] is None:
        assumptions.append("no year window stated; no recency filter applied")

    brief = {
        "case_id": case.get("case_id") or case.get("id") or "UNKNOWN",
        "output_contract": contract,
        "contract_keys": contract_keys,
        "contract_descriptions": {k: (v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)) for k, v in contract.items()},
        "task_instruction": case.get("task_instruction") or case.get("task") or "",
        "research_question": question,
        "concepts": concepts,
        "synonyms": lex.get("synonyms", {}),
        "abbreviations": lex.get("abbreviations", {}),
        "constraints": constraints,
        "databases": dbs,
        "files": files,
        "stored_result_files": [f["path"] for f in stored],
        "seed_files": [f["path"] for f in seeds],
        "query_files": [f["path"] for f in qlogs],
        "assumptions": assumptions,
        "has_stored_results": bool(stored),
    }
    ov = work / "case_brief.overrides.json"
    if ov.exists():
        try:
            data = json.loads(ov.read_text(encoding="utf-8"))
            for k, v in data.items():
                if k == "constraints" and isinstance(v, dict):
                    brief["constraints"].update(v)
                else:
                    brief[k] = v
            brief["overrides_applied"] = str(ov)
        except Exception as exc:  # noqa: BLE001
            print(f"WARN bad overrides: {exc}", file=sys.stderr)

    out = Path(args.out) if args.out else work / "case_brief.json"
    out.write_text(json.dumps(brief, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"CASE {brief['case_id']} | question: {str(question)[:150]}")
    print(f"CONCEPTS {[(c.get('label'), c.get('terms')) for c in concepts]}")
    print(f"CONSTRAINTS {json.dumps({k: v for k, v in constraints.items() if v not in (None, False)}, ensure_ascii=False)}")
    print(f"FILES stored_results={len(stored)} seeds={len(seeds)} query_logs={len(qlogs)} other={len(files) - len(stored) - len(seeds) - len(qlogs)} | dbs={dbs}")
    for f in files:
        print(f"  [{f['kind']}] {f['path']} ({f['bytes']} B){' db=' + f['db_hint'] if f['db_hint'] else ''}")
    print(f"WROTE {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
