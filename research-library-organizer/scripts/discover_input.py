#!/usr/bin/env python3
"""Discover the library, metadata/admin files, rules, queries and output contract.

Reads /input (never the network), detects case.json rules/templates/queries and task.md
hints (classification scheme, naming template, category vocabulary, explicit queries).
Writes <work>/brief.json and <work>/files.json (initial inventory).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from srclib import jdump, jload, sha256_file, walk_files

META_NAMES = ("metadata", "meta", "catalog", "catalogue", "records", "items", "library", "aliases",
              "alias", "manifest", "inventory", "index", "notes", "version_notes", "versions",
              "admin", "readme", "changelog", "change_log", "corrections", "errata")
DOC_EXT = {".pdf", ".docx", ".epub", ".txt", ".md", ".html", ".htm", ".tex", ".rtf", ".odt"}
META_EXT = {".json", ".jsonl", ".csv", ".tsv", ".yaml", ".yml", ".bib", ".ris"}
RULE_KEYS = {
    "naming_template": ["naming_template", "name_template", "rename_template", "filename_template",
                        "name_pattern", "template", "naming", "rename_pattern"],
    "organize_by": ["organize_by", "classification", "directory_scheme", "folder_scheme", "group_by",
                    "scheme", "sort_by", "organize"],
    "taxonomy": ["taxonomy", "categories", "category_keywords", "collections", "folders", "classes"],
    "dedupe_policy": ["dedupe_policy", "duplicate_policy", "dedupe", "duplicates"],
    "version_policy": ["version_policy", "versions", "version_rules"],
    "archive_dir": ["archive_dir", "archive", "archive_folder"],
    "queries": ["queries", "searches", "search_queries", "questions", "asks", "requests"],
    "metadata_file": ["metadata_file", "metadata", "catalog", "records_file", "metadata_path"],
    "notes_file": ["notes_file", "notes", "version_notes", "admin_notes", "aliases_file", "aliases"],
    "library_dir": ["library_dir", "library_root", "library", "source_dir", "root"],
    "execute": ["execute", "apply", "dry_run", "move_files", "actually_apply"],
}
TYPE_ALIASES = {
    "journal-article": ["journal article", "journal-article", "article", "research article", "期刊论文",
                        "期刊文章", "论文", "原创研究"],
    "preprint": ["preprint", "pre-print", "预印本", "arxiv", "biorxiv", "medrxiv", "ssrn"],
    "supplement": ["supplement", "supplementary", "supplemental", "supporting information", "补充材料",
                   "附录", "附件"],
    "thesis": ["thesis", "dissertation", "学位论文", "硕士论文", "博士论文"],
    "conference": ["conference", "proceedings", "会议论文", "会议"],
    "dataset": ["dataset", "data set", "数据集", "补充数据"],
    "review": ["review", "meta-analysis", "systematic review", "综述", "荟萃分析", "系统评价"],
    "book": ["book", "chapter", "专著", "书籍", "章节"],
    "erratum": ["erratum", "corrigendum", "correction", "勘误", "更正"],
    "other": ["other", "其他"],
}
CN_TEMPLATE = [("作者", "first_author"), ("年份", "year"), ("标题", "short_title"), ("期刊", "venue"),
               ("类型", "type"), ("版本", "version"), ("DOI", "doi"), ("作者姓", "first_author"),
               ("第一作者", "first_author"), ("摘要", "abstract"), ("标签", "tags")]


def pick(d, keys, default=None):
    for k in keys:
        if isinstance(d, dict) and d.get(k) not in (None, "", [], {}):
            return d[k]
    return default


def parse_template(text):
    if not text or not isinstance(text, str):
        return None
    t = text.strip()
    # full-width / Chinese placeholders
    for cn, en in CN_TEMPLATE:
        t = t.replace("{" + cn + "}", "{" + en + "}")
        t = t.replace("<" + cn + ">", "{" + en + "}")
    # bare Chinese template "作者-年份-标题"
    if not re.search(r"[{}<>]", t) and re.search(r"作者|年份|标题|期刊|DOI|类型|版本", t):
        for cn, en in CN_TEMPLATE:
            t = t.replace(cn, "{" + en + "}")
    t = t.replace("{author}", "{first_author}").replace("{first-author}", "{first_author}")
    t = t.replace("{short-title}", "{short_title}").replace("{shortTitle}", "{short_title}")
    t = t.replace("{AcademicYear}", "{year}")
    t = t.replace(" ", "-")
    if "{" not in t:
        low = t.lower().strip("-_ .")
        if low in {"doi", "doi-only", "doi_only"}:
            return "{doi}"
        if low in {"title", "title-only"}:
            return "{short_title}"
        if low in {"author-year", "author_year", "authoryear", "author-year-title", "作者-年份-标题"}:
            return "{first_author}-{year}-{short_title}"
        # a literal template with no placeholders: use as prefix? keep as-is
        return t
    # ensure placeholders are known; unknown braces left as literal text is fine but strip spaces
    t = re.sub(r"\s+", "-", t)
    return t


def load_case(inp: Path):
    case = jload(inp / "case.json", None)
    if isinstance(case, dict):
        return case
    for p in sorted(inp.glob("*.json")):
        d = jload(p, None)
        if isinstance(d, dict) and ("case_id" in d or "output_contract" in d or "task_instruction" in d):
            return d
    return {}


def extract_rules(case, task):
    rules = {
        "naming_template": None, "organize_by": None, "taxonomy": [], "dedupe_policy": None,
        "version_policy": None, "archive_dir": "_archive", "execute": True,
        "sources": {},
    }
    raw = {
        "naming_template": pick(case, RULE_KEYS["naming_template"]),
        "organize_by": pick(case, RULE_KEYS["organize_by"]),
        "taxonomy": pick(case, RULE_KEYS["taxonomy"]) or [],
        "dedupe_policy": pick(case, RULE_KEYS["dedupe_policy"]),
        "version_policy": pick(case, RULE_KEYS["version_policy"]),
        "archive_dir": pick(case, RULE_KEYS["archive_dir"]),
        "execute": pick(case, RULE_KEYS["execute"]),
    }
    for k, v in raw.items():
        if v not in (None, "", []):
            rules[k] = v
            rules["sources"][k] = "case.json"
    # task.md hints
    if not rules["naming_template"]:
        m = re.search(r"(?:template|pattern|naming|命名(?:模板|规则)?|模板)[^\n]*?[`:：]\s*`?([^\n`]{1,120})`?", task, re.I)
        if m:
            cand = parse_template(m.group(1).strip())
            if cand:
                rules["naming_template"] = cand
                rules["sources"]["naming_template"] = "task.md"
    if not rules["naming_template"]:
        m = re.search(r"`(\{[A-Za-z_\-{}]+\}(?:[-_][A-Za-z_{}\-]+)*)`", task)
        if m:
            rules["naming_template"] = parse_template(m.group(1))
            rules["sources"]["naming_template"] = "task.md (code span)"
    if not rules["organize_by"]:
        t = task.lower()
        for key, pats in (("type", ["by type", "by document type", "按类型", "按文献类型", "按文档类型"]),
                          ("year", ["by year", "按年份", "按年"]),
                          ("topic", ["by topic", "by theme", "by subject", "按主题", "按话题"]),
                          ("journal", ["by journal", "按期刊"]),
                          ("project", ["by project", "按项目"])):
            if any(p in t for p in pats):
                rules["organize_by"] = key
                rules["sources"]["organize_by"] = "task.md"
                break
    if not rules["taxonomy"]:
        for label, aliases in TYPE_ALIASES.items():
            for a in aliases:
                if re.search(r"(?<![A-Za-z])" + re.escape(a) + r"(?![A-Za-z])", task, re.I):
                    if label not in rules["taxonomy"]:
                        rules["taxonomy"].append(label)
                    break
        if rules["taxonomy"]:
            rules["sources"]["taxonomy"] = "task.md (document-type vocabulary)"
    # queries from task.md sections
    queries = pick(case, RULE_KEYS["queries"]) or []
    if isinstance(queries, str):
        queries = [queries]
    if not queries:
        qlines, grab = [], False
        for ln in task.splitlines():
            s = ln.strip()
            if re.match(r"^(#{2,4}\s*)?(queries|questions|search(es)?|searches to run|查询|检索|问题)\b", s, re.I):
                grab = True
                continue
            if grab:
                if s.startswith("#"):
                    grab = False
                    continue
                if s and (re.match(r"^(\d+[.)]|[-*•])\s+", s) or s.endswith("?") or s.endswith("？")):
                    queries.append(re.sub(r"^(?:\d+[.)]|[-*•])\s+", "", s))
        if queries:
            rules["sources"]["queries"] = "task.md"
    rules["queries"] = [q if isinstance(q, str) else str(q.get("query") or q.get("question") or q.get("text") or q)
                        for q in queries] if isinstance(queries, list) else [str(queries)]
    # explicit metadata/notes files
    for k in ("metadata_file", "notes_file", "library_dir"):
        v = pick(case, RULE_KEYS[k])
        if v:
            rules[k] = v
            rules["sources"][k] = "case.json"
    if not rules["naming_template"]:
        rules["naming_template"] = "{first_author}-{year}-{short_title}"
        rules["sources"]["naming_template"] = "default"
    if not rules["organize_by"]:
        rules["organize_by"] = "type"
        rules["sources"]["organize_by"] = "default"
    if not rules["taxonomy"]:
        rules["taxonomy"] = list(TYPE_ALIASES.keys())
        rules["sources"]["taxonomy"] = "default document-type vocabulary"
    if rules["execute"] in (False, "false", "dry_run", "dry-run"):
        rules["execute"] = False
    return rules


def role_of(rel: str, path: Path, rules, meta_files):
    name = path.name.lower()
    stem = path.stem.lower()
    if rel == "task.md" or rel == "case.json":
        return "task_or_case"
    if rules.get("metadata_file") and (rel == rules["metadata_file"] or name == str(rules["metadata_file"]).lower()):
        return "metadata"
    if rules.get("notes_file") and (rel == rules["notes_file"] or name == str(rules["notes_file"]).lower()):
        return "admin_notes"
    if rel in meta_files:
        return "metadata"
    if name.startswith("readme") or "version" in name and name.endswith((".md", ".txt")):
        return "admin_notes"
    if any(k in stem for k in ("metadata", "catalog", "inventory", "manifest", "aliases", "alias", "version_notes",
                               "admin", "notes", "records", "changelog", "errata")):
        return "admin_notes" if path.suffix.lower() in {".md", ".txt"} else "metadata"
    if path.suffix.lower() in DOC_EXT:
        return "document"
    if path.suffix.lower() in META_EXT:
        return "metadata_or_other"
    return "other"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    inp, work = Path(a.input), Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    case = load_case(inp)
    task = ""
    for name in ("task.md", "TASK.md"):
        if (inp / name).is_file():
            task = (inp / name).read_text(encoding="utf-8", errors="replace")
            break
    rules = extract_rules(case, task)
    # case.json may list library files/subdirectories
    lib_dir = rules.get("library_dir")
    root = inp / lib_dir if isinstance(lib_dir, str) and (inp / lib_dir).is_dir() else inp
    all_files = []
    meta_files = set()
    # detect global metadata files (json/csv listing records) by content
    for p in walk_files(root):
        rel = p.relative_to(root).as_posix()
        if rel in {"task.md", "case.json", "config.json"} or rel.startswith(("output/", "submission/")):
            continue
        all_files.append(p)
    for p in all_files:
        if p.suffix.lower() in {".json", ".jsonl"}:
            try:
                d = jload(p, None)
            except Exception:
                d = None
            if isinstance(d, list) and d and isinstance(d[0], dict) and any(
                    k in d[0] for k in ("file", "filename", "path", "title", "doi")):
                meta_files.add(p.relative_to(root).as_posix())
            elif isinstance(d, dict) and any(isinstance(v, list) and v and isinstance(v[0], dict) for v in d.values()):
                meta_files.add(p.relative_to(root).as_posix())
        elif p.suffix.lower() in {".csv", ".tsv"}:
            try:
                head = p.read_text(encoding="utf-8", errors="replace").splitlines()[0].lower()
            except Exception:
                head = ""
            if any(k in head for k in ("file", "filename", "title", "doi", "author")):
                meta_files.add(p.relative_to(root).as_posix())
    files = []
    for i, p in enumerate(sorted(all_files), start=1):
        rel = p.relative_to(root).as_posix()
        role = role_of(rel, p, rules, meta_files)
        if role == "task_or_case":
            continue
        rec = {"file_id": f"F{i:02d}", "path": rel, "name": p.name, "ext": p.suffix.lower(),
               "bytes": p.stat().st_size, "sha256": sha256_file(p), "role": role,
               "admin_hint": any(k in p.stem.lower() for k in ("version", "alias", "readme", "admin", "metadata",
                                                               "catalog", "inventory", "manifest"))}
        files.append(rec)
    contract = case.get("output_contract") if isinstance(case.get("output_contract"), dict) else {}
    case_id = str(case.get("case_id") or case.get("id") or "")
    if not case_id:
        import hashlib
        case_id = "CASE-" + hashlib.sha256(task.encode("utf-8")).hexdigest()[:8] if task else "UNKNOWN-CASE"
    brief = {
        "input_dir": str(inp), "library_dir": str(root), "case_id": case_id,
        "task_instruction": case.get("task_instruction") or case.get("instruction") or "",
        "task_md_excerpt": task[:6000], "task_md_chars": len(task),
        "output_contract": contract, "output_contract_keys": list(contract.keys()),
        "case_keys": sorted(case.keys()) if isinstance(case, dict) else [],
        "rules": rules, "files": files,
        "n_files": len(files),
        "n_documents": sum(1 for f in files if f["role"] == "document"),
        "meta_files": sorted(meta_files),
        "case_raw": {k: v for k, v in case.items() if k in {
            "target_dir", "output_dir", "library", "library_dir", "metadata_file", "notes_file",
            "queries", "questions", "naming_template", "organize_by", "taxonomy", "rules"} and not isinstance(v, (dict, list))} if isinstance(case, dict) else {},
    }
    jdump(work / "brief.json", brief)
    jdump(work / "files.json", files)
    print("CASE_ID", case_id)
    print("LIBRARY", root, "FILES", len(files), "DOCUMENTS", brief["n_documents"])
    for f in files:
        print(f"  {f['file_id']} {f['role']:14} {f['ext']:6} {f['bytes']:>8} {f['path']}")
    print("RULES", json.dumps({k: v for k, v in rules.items() if k != "sources"}, ensure_ascii=False)[:1200])
    print("CONTRACT_KEYS", ", ".join(brief["output_contract_keys"]) or "(none)")
    print("WROTE", work / "brief.json", work / "files.json")


if __name__ == "__main__":
    main()
