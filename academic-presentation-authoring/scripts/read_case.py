#!/usr/bin/env python3
"""Discover an academic-presentation case: template, starting deck, materials, constraints.

Usage:
    python3 scripts/read_case.py --input /input --work /app/work

Writes <work>/case_brief.json:
  case_id, audience, duration_min, slide_count, topic, template path, starting_deck path,
  materials/sources (S1..: path/kind/bytes/sha256/title), rules, constraints,
  output_contract keys + filename hints. Tolerant to key-name variations and layouts:
  *.pptx is classified by name (template/master -> template; start/draft/initial/deck ->
  starting deck) and by case.json hints; remaining files are materials.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from common import (SKIP_DIRS, load_json, normalize_space, now_iso, read_text_any, rel,
                    save_json, sha256_file)

MATERIAL_EXT = {".pdf": "pdf", ".txt": "text", ".md": "text", ".markdown": "text",
                ".html": "html", ".htm": "html", ".docx": "docx", ".json": "json",
                ".csv": "csv", ".tsv": "tsv", ".yaml": "yaml", ".yml": "yaml"}
CATALOG_NAMES = {"case.json", "task.md", "output-contract.md", "resources.yaml",
                 "readme.md", "env_report.json"}


def list_files(root: Path) -> list[Path]:
    out = []
    for p in sorted(root.rglob("*")):
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        if p.is_file():
            out.append(p)
    return out


def find_hint(case: dict, keys: tuple, files: list[Path]) -> Path | None:
    for key in keys:
        v = case.get(key)
        cands = []
        if isinstance(v, str):
            cands.append(v)
        elif isinstance(v, dict):
            for kk in ("path", "file", "filename", "name"):
                if isinstance(v.get(kk), str):
                    cands.append(v[kk])
        elif isinstance(v, list):
            cands += [x for x in v if isinstance(x, str)]
        for c in cands:
            name = Path(c).name.lower()
            for p in files:
                if p.name.lower() == name or str(p).lower().endswith(c.lower().lstrip("/")):
                    return p
    return None


def parse_int(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return int(v) if int(v) == v else int(v)
    m = re.search(r"\d+", str(v or ""))
    return int(m.group(0)) if m else None


def contract_keys(case: dict) -> list[str]:
    v = None
    for k in ("output_contract", "outputContract", "contract", "outputs"):
        if k in case:
            v = case[k]
            break
    if isinstance(v, dict):
        return [str(k) for k in v.keys()]
    if isinstance(v, list):
        out = []
        for item in v:
            if isinstance(item, str):
                out.append(item)
            elif isinstance(item, dict):
                for k in ("key", "name", "field", "id"):
                    if item.get(k):
                        out.append(str(item[k]))
                        break
        return out
    return []


def contract_hints(case: dict) -> dict:
    v = case.get("output_contract")
    out = {}
    if isinstance(v, dict):
        for k, spec in v.items():
            if isinstance(spec, str):
                m = re.search(r"[\w./-]+\.(pptx|json|md|csv|txt|pdf|png)", spec)
                if m:
                    out[str(k)] = m.group(0)
            elif isinstance(spec, dict):
                for kk in ("path", "file", "filename", "name"):
                    if isinstance(spec.get(kk), str):
                        out[str(k)] = spec[kk]
                        break
    return out


def as_list(v) -> list[str]:
    if v is None:
        return []
    if isinstance(v, str):
        return [v.strip()] if v.strip() else []
    if isinstance(v, list):
        return [normalize_space(x) if not isinstance(x, dict) else
                normalize_space(x.get("text") or x.get("rule") or json.dumps(x, ensure_ascii=False))
                for x in v if x]
    if isinstance(v, dict):
        return [f"{k}: {normalize_space(x)}" for k, x in v.items()]
    return [str(v)]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    inp, work = Path(a.input), Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    (work / "extracted").mkdir(parents=True, exist_ok=True)
    case_path = inp / "case.json"
    case = load_json(case_path, default={}) or {}
    if not isinstance(case, dict):
        case = {}
    files = list_files(inp)
    task_md = next((p for p in files if p.name.lower() == "task.md"), None)
    task_text = read_text_any(task_md) if task_md else ""

    pptx = [p for p in files if p.suffix.lower() == ".pptx"]
    hint_template = find_hint(case, ("template", "template_file", "template_path",
                                     "master", "master_file", "slide_template"), files)
    hint_start = find_hint(case, ("starting_deck", "start_deck", "initial_deck", "draft_deck",
                                  "starting", "start", "deck", "existing_deck"), files)
    template = hint_template
    starting = hint_start
    for p in pptx:
        low = p.name.lower()
        if p == template or p == starting:
            continue
        if re.search(r"template|master", low) and template is None:
            template = p
        elif re.search(r"start|draft|initial|current|existing", low) and starting is None:
            starting = p
        elif template is None:
            template = p
        elif starting is None:
            starting = p
    # a single "deck.pptx" without any template is treated as the starting deck too
    if template is None and starting is not None:
        template = starting

    sources = []
    for p in files:
        if p == case_path or p == task_md or p == template or p == starting \
                or p.name.lower() in CATALOG_NAMES:
            continue
        if p.suffix.lower() == ".pptx":
            continue
        kind = MATERIAL_EXT.get(p.suffix.lower(), "other")
        sources.append({"source_id": "", "path": rel(p, inp), "kind": kind,
                        "bytes": p.stat().st_size, "sha256": sha256_file(p),
                        "name": p.name, "title": p.stem})
    for i, s in enumerate(sources, 1):
        s["source_id"] = f"S{i}"

    audience = ""
    for k in ("audience", "target_audience", "audience_description", "listeners"):
        if isinstance(case.get(k), str) and case[k].strip():
            audience = case[k].strip()
            break
    duration = None
    for k in ("duration_min", "duration", "time_limit_min", "time_limit", "minutes",
              "talk_minutes", "presentation_time"):
        if k in case:
            duration = parse_int(case[k])
            if duration:
                break
    slide_count = None
    for k in ("slide_count", "slides", "num_slides", "slide_limit", "total_slides"):
        if k in case:
            slide_count = parse_int(case[k])
            if slide_count:
                break
    topic = ""
    for k in ("title", "topic", "presentation_title", "task_title", "subject"):
        if isinstance(case.get(k), str) and case[k].strip():
            topic = case[k].strip()
            break
    rules = []
    for k in ("rules", "presentation_rules", "uncertainty_rules", "source_rules",
              "constraints", "requirements"):
        if k in case:
            rules.extend(as_list(case[k]))
    constraints = []
    for k in ("constraints", "requirements", "must_include"):
        if k in case:
            constraints.extend(as_list(case[k]))
    notes = []
    for k in ("notes", "brief", "instructions", "scenario", "description", "audience_notes"):
        v = case.get(k)
        if isinstance(v, str) and v.strip():
            notes.append(v.strip())
        elif isinstance(v, list):
            notes += [normalize_space(x) for x in v if x]

    brief = {
        "generated_at": now_iso(), "input_dir": str(inp), "case_path": str(case_path),
        "case_id": str(case.get("case_id") or case.get("id") or "presentation-case"),
        "case_keys": sorted(case.keys()), "topic": topic, "audience": audience,
        "duration_min": duration, "slide_count": slide_count,
        "template": str(template) if template else "",
        "template_path": rel(template, inp) if template else "",
        "starting_deck": str(starting) if starting else "",
        "starting_deck_path": rel(starting, inp) if starting else "",
        "sources": sources, "rules": rules, "constraints": constraints, "notes": notes,
        "task_md": str(task_md) if task_md else "",
        "task_md_excerpt": task_text[:4000],
        "output_contract": case.get("output_contract"),
        "output_contract_keys": contract_keys(case),
        "output_contract_hints": contract_hints(case),
        "case_raw": case,
    }
    save_json(work / "case_brief.json", brief)

    print("CASE_ID:", brief["case_id"])
    print("TOPIC:", topic[:160] or "(empty)")
    print("AUDIENCE:", audience[:120] or "(not specified)",
          "| DURATION_MIN:", duration, "| SLIDE_COUNT:", slide_count)
    print("TEMPLATE:", brief["template_path"] or "(none)")
    print("STARTING_DECK:", brief["starting_deck_path"] or "(none)")
    for s in sources:
        print(f"  SOURCE {s['source_id']}: {s['path']} kind={s['kind']} bytes={s['bytes']}")
    print("RULES:", len(rules), "| CONSTRAINTS:", len(constraints))
    print("OUTPUT_CONTRACT_KEYS:", ", ".join(brief["output_contract_keys"]) or "(none)")
    print("brief:", work / "case_brief.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
