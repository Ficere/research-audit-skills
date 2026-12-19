#!/usr/bin/env python3
"""Discover case inputs, output contract, target pages and requested operations.

Reads /input/case.json, /input/task.md and the input tree (never the network).
Writes <work>/brief.json and prints a concise briefing.
"""
from __future__ import annotations

import argparse
import json
import re
import sys

sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from srclib import jdump, jload, sha256_file, walk_files


def find_case(inp: Path):
    case = jload(inp / "case.json", None)
    if isinstance(case, dict):
        return case
    for p in sorted(inp.glob("*.json")):
        d = jload(p, None)
        if isinstance(d, dict) and ("case_id" in d or "output_contract" in d or "task_instruction" in d):
            return d
    return {}


def flatten_targets(case: dict):
    """Pull locate targets from explicit request keys only (never from the output
    contract / task_instruction descriptions, which are not targets)."""
    targets = []
    keys = ("targets", "locate", "locators", "queries", "anchors", "locations", "target",
            "locate_target")
    containers = [case]
    for extra in ("task", "request", "workflow", "plan", "input"):
        if isinstance(case.get(extra), dict):
            containers.append(case[extra])

    def add_item(x, kind_hint="auto"):
        if isinstance(x, str):
            if x.strip():
                targets.append({"target": x.strip(), "kind": kind_hint, "path": "targets"})
            return
        if not isinstance(x, dict):
            return
        t = x.get("target") or x.get("query") or x.get("text") or x.get("label") or x.get("find")
        if not t:
            return
        kind = x.get("kind") or kind_hint
        if kind == "auto":
            kind = ("figure" if ("figure" in x or "fig" in x) else
                    "table" if "table" in x else
                    "section" if "section" in x else
                    "formula" if "formula" in x else "auto")
        targets.append({"target": str(t), "kind": kind, "path": "targets",
                        "page": x.get("page") or x.get("source") or x.get("url") or "",
                        "requested_kind": x.get("kind") or ""})

    for c in containers:
        for k in keys:
            v = c.get(k)
            if isinstance(v, list):
                for x in v:
                    add_item(x)
            elif isinstance(v, (str, dict)):
                add_item(v)
    seen, out = set(), []
    for t in targets:
        if (t["target"], t["kind"]) not in seen:
            seen.add((t["target"], t["kind"]))
            out.append(t)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    inp, work = Path(a.input), Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    case = find_case(inp)
    task = ""
    for name in ("task.md", "TASK.md"):
        if (inp / name).is_file():
            task = (inp / name).read_text(encoding="utf-8", errors="replace")
            break
    files = []
    for p in walk_files(inp):
        rel = p.relative_to(inp).as_posix()
        if rel in {"task.md"} or rel.startswith(("output/", "submission/")):
            continue
        rec = {"path": rel, "bytes": p.stat().st_size, "sha256": sha256_file(p)[:16]}
        if p.suffix.lower() in {".html", ".htm"}:
            rec["role"] = "page_snapshot"
        elif p.suffix.lower() == ".pdf":
            rec["role"] = "pdf"
        elif p.suffix.lower() in {".json", ".jsonl", ".csv", ".tsv", ".txt", ".md", ".yaml", ".yml", ".bib", ".ris"}:
            rec["role"] = "text_or_data"
        else:
            rec["role"] = "other"
        files.append(rec)
    contract = case.get("output_contract") if isinstance(case.get("output_contract"), dict) else {}
    case_id = str(case.get("case_id") or case.get("id") or "")
    if not case_id:
        # honest fallback; still record so results stay attributable
        case_id = "CASE-" + sha256_file(inp / "task.md")[:8] if (inp / "task.md").is_file() else "UNKNOWN-CASE"
        case_id_source = "derived-from-task.md-sha256"
    else:
        case_id_source = "case.json"
    targets = flatten_targets(case)
    if not targets:
        # parse explicit locate requests out of task.md (lines that mention locating)
        for line in task.splitlines():
            m = re.search(r"(?:定位|找到|跳到|locate|go to|find)\s*[:：]?\s*[「\"']?([^」\"'\n]{2,60})", line, re.I)
            if m:
                targets.append({"target": m.group(1).strip("。.; "), "kind": "auto", "path": "task.md"})
        seen, uniq = set(), []
        for t in targets:
            if t["target"] not in seen:
                seen.add(t["target"])
                uniq.append(t)
        targets = uniq
    permissions = case.get("permissions") or case.get("required_permissions") or {}
    workflow = case.get("workflow") or case.get("steps") or []
    hints = {
        "mode": case.get("mode") or case.get("workflow_type") or "",
        "urls": [x for x in [case.get("url"), case.get("source_url"), case.get("page_url")] if isinstance(x, str)],
        "requires_extension": bool(case.get("requires_extension") or case.get("mv3") or
                                   re.search(r"manifest v3|mv3|browser extension|插件", json.dumps(case) + task, re.I)),
        "locate_targets": targets,
        "permissions_requested": permissions,
        "workflow_steps": workflow if isinstance(workflow, list) else [workflow] if workflow else [],
    }
    brief = {
        "input_dir": str(inp), "case_id": case_id, "case_id_source": case_id_source,
        "task_instruction": case.get("task_instruction") or case.get("instruction") or "",
        "task_md_chars": len(task),
        "output_contract": contract,
        "output_contract_keys": list(contract.keys()),
        "case_keys": sorted(case.keys()) if isinstance(case, dict) else [],
        "files": files,
        "hints": hints,
        "task_md_excerpt": task[:4000],
    }
    jdump(work / "brief.json", brief)
    print("CASE_ID", case_id, f"({case_id_source})")
    print("FILES", len(files), "HTML", sum(1 for f in files if f["role"] == "page_snapshot"),
          "PDF", sum(1 for f in files if f["role"] == "pdf"))
    print("CASE_KEYS", ", ".join(brief["case_keys"]))
    print("CONTRACT_KEYS", ", ".join(brief["output_contract_keys"]) or "(none)")
    print("TARGETS", json.dumps(targets, ensure_ascii=False)[:1200])
    print("HINTS", json.dumps(hints, ensure_ascii=False)[:1200])
    print("WROTE", work / "brief.json")


if __name__ == "__main__":
    main()
