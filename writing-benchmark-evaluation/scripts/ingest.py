#!/usr/bin/env python3
"""Discover the benchmark/evaluation case in /input and normalise it.

Writes work/inputs.json + work/source_blocks.json + work/inputs_report.json:
  - source materials -> citable blocks SRC:<file>#S####
  - provided writing tasks / benchmark items (if any)
  - provided candidate submissions / drafts (if any)
  - provided rubric/anchors (if any)
  - resolved config (item_count, score_scale, dimensions, weights, repeat_runs)

Usage: python3 ingest.py --input /input --work /app/work
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bmlib as B

TASK_KEYS = {"tasks", "items", "writing_tasks", "benchmark_items", "itemset", "prompts", "test_items"}
SUBMISSION_KEYS = {"submissions", "responses", "candidate_answers", "drafts", "candidate_outputs",
                   "candidate_responses", "candidate_drafts", "model_outputs", "samples"}
RUBRIC_KEYS = {"rubric", "anchors", "criteria", "score_anchors", "scoring_rubric", "anchor_set"}
CONFIG_KEYS = ("config", "settings", "evaluation_spec", "spec", "benchmark_brief", "brief")


def get_str(d, keys):
    for k in keys:
        v = d.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


def flatten_text(v):
    if isinstance(v, str):
        return v
    if isinstance(v, list):
        return "\n\n".join(x for x in (flatten_text(i) for i in v) if x)
    if isinstance(v, dict):
        parts = []
        for k in ("text", "content", "body", "answer", "response", "output", "markdown", "draft"):
            if isinstance(v.get(k), str):
                parts.append(v[k])
        if parts:
            return "\n\n".join(parts)
        return "\n\n".join(x for x in (flatten_text(i) for i in v.values() if isinstance(i, (str, list, dict))) if x)
    return ""


def extract_text_from_file(path):
    ext = path.suffix.lower()
    if ext in (".md", ".txt", ".rst", ".tex", ".html", ".htm", ".json", ".jsonl", ".csv", ".xml", ".bib"):
        t = B.read_text(path)
        return B.html_to_text(t) if ext in (".html", ".htm") else t
    if ext == ".pdf":
        return B.extract_pdf_text(path)
    if ext == ".docx":
        return B.extract_docx_text(path)
    return None


def normalize_item(item, iid, origin_file):
    it = {
        "item_id": iid,
        "title": get_str(item, ["title", "name", "short_title"]) or "",
        "prompt": get_str(item, ["prompt", "instruction", "task", "task_instruction", "description", "question", "text"]) or "",
        "type": get_str(item, ["type", "kind", "category", "task_type", "genre"]) or "unspecified",
        "difficulty": get_str(item, ["difficulty", "level"]) or "unspecified",
        "audience": get_str(item, ["audience"]) or "",
        "format": get_str(item, ["format", "output_format"]) or "",
        "requirements": item.get("requirements") or item.get("must_include") or [],
        "input_refs": item.get("input_refs") or item.get("materials") or [],
        "origin_file": origin_file,
        "raw": item,
    }
    return it


def normalize_submission(item, sid, origin_file, default_item=None):
    v = dict(item)
    text = ""
    for k in ("text", "content", "answer", "response", "output", "draft", "body", "markdown"):
        if isinstance(item.get(k), str) and item[k].strip():
            text = item[k]
            break
    if not text:
        text = flatten_text(item)
    return {
        "submission_id": sid,
        "item_id": str(item.get("item_id") or item.get("task_id") or item.get("item") or default_item or "") or None,
        "model_or_author": get_str(item, ["model_or_author", "model", "author", "system", "agent", "candidate"]) or "unspecified",
        "text": text.strip(),
        "source": "provided",
        "origin_file": origin_file,
        "raw": item,
    }


def parse_scale(v):
    if v is None:
        return None
    if isinstance(v, dict):
        if "min" in v and "max" in v:
            try:
                return {"min": int(v["min"]), "max": int(v["max"])}
            except Exception:
                pass
        if "max_level" in v:
            return {"min": 0, "max": int(v["max_level"])}
        if "levels" in v:
            lv = v["levels"]
            if isinstance(lv, list):
                return {"min": 0, "max": max(0, len(lv) - 1)}
            return parse_scale(lv)
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return {"min": 0, "max": int(v)}
    if isinstance(v, (list, tuple)) and len(v) == 2 and all(isinstance(x, (int, float)) for x in v):
        return {"min": int(v[0]), "max": int(v[1])}
    if isinstance(v, str):
        m = re.match(r"^\s*(\d+)\s*[-–~]\s*(\d+)\s*$", v)
        if m:
            return {"min": int(m.group(1)), "max": int(m.group(2))}
        m = re.match(r"^\s*(\d+)\s*$", v)
        if m:
            return {"min": 0, "max": int(m.group(1))}
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    input_dir, work = Path(args.input), Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    if not input_dir.exists():
        B.die(f"input directory not found: {input_dir}")
    files = B.list_files(input_dir)
    file_meta = [{"path": B.rel(p, input_dir), "size": p.stat().st_size, "sha256": B.sha256_bytes(p.read_bytes())}
                 for p in files]
    docs = {}
    for p in files:
        r = B.rel(p, input_dir)
        if p.name in ("task.md", "config.json", "challenge.json"):
            continue
        ext = p.suffix.lower()
        if ext == ".json":
            try:
                docs[r] = {"path": p, "kind": "json", "obj": json.loads(B.read_text(p))}
            except Exception as e:
                docs[r] = {"path": p, "kind": "text", "text": B.read_text(p), "error": str(e)}
        elif ext in (".jsonl", ".ndjson"):
            items = []
            for line in B.read_text(p).splitlines():
                if line.strip():
                    try:
                        items.append(json.loads(line))
                    except Exception:
                        pass
            docs[r] = {"path": p, "kind": "json", "obj": items}
        else:
            t = extract_text_from_file(p)
            if t:
                docs[r] = {"path": p, "kind": "text", "text": t}

    case = {}
    case_file = None
    for r, d in docs.items():
        if r == "case.json" and d["kind"] == "json" and isinstance(d["obj"], dict):
            case = d["obj"]; case_file = r; break
    if not case:
        for r, d in docs.items():
            if d["kind"] == "json" and isinstance(d["obj"], dict) and ("case_id" in d["obj"] or "output_contract" in d["obj"]):
                case = d["obj"]; case_file = r; break
    task_md = B.read_text(input_dir / "task.md") if (input_dir / "task.md").exists() else ""

    provided_items, provided_subs, provided_rubric = [], [], None
    materials = []
    for r, d in docs.items():
        if d["kind"] == "json":
            obj = d["obj"]
            lists = obj if isinstance(obj, list) else []
            containers = [("", obj)] if isinstance(obj, dict) else []
            if isinstance(obj, list):
                containers = [("", obj)]
            # nested one level
            if isinstance(obj, dict):
                for k, v in obj.items():
                    if isinstance(v, dict):
                        containers.append((k + ".", v))
            for prefix, cont in containers:
                if isinstance(cont, list):
                    for i, it in enumerate(cont):
                        if isinstance(it, dict) and any(k in it for k in ("prompt", "instruction", "task", "task_instruction")):
                            provided_items.append(normalize_item(it, str(it.get("item_id") or it.get("id") or it.get("task_id") or f"T{len(provided_items) + 1}"), r))
                    continue
                for key, val in cont.items():
                    kl = key.lower()
                    if kl in TASK_KEYS and isinstance(val, list):
                        for i, it in enumerate(val):
                            if isinstance(it, dict):
                                provided_items.append(normalize_item(it, str(it.get("item_id") or it.get("id") or it.get("task_id") or it.get("name") or f"T{len(provided_items) + 1}"), r))
                    elif kl in SUBMISSION_KEYS and isinstance(val, list):
                        for i, it in enumerate(val):
                            if isinstance(it, dict):
                                provided_subs.append(normalize_submission(it, str(it.get("submission_id") or it.get("id") or it.get("name") or f"S{len(provided_subs) + 1}"), r))
                            elif isinstance(it, str):
                                provided_subs.append({"submission_id": f"S{len(provided_subs) + 1}", "item_id": None,
                                                      "model_or_author": "unspecified", "text": it.strip(), "source": "provided",
                                                      "origin_file": r, "raw": it})
                    elif kl in RUBRIC_KEYS and provided_rubric is None and isinstance(val, (dict, list)):
                        provided_rubric = val
        elif d["kind"] == "text":
            rl = r.lower()
            if any(k in rl for k in ("submission", "response", "candidate", "draft", "answer")):
                provided_subs.append({"submission_id": Path(r).stem, "item_id": None,
                                      "model_or_author": Path(r).stem, "text": d["text"].strip(),
                                      "source": "provided", "origin_file": r, "raw": None})
            else:
                materials.append((r, d["text"]))
    # JSON docs that are not tasks/submissions/rubric may still be source material (e.g. paper metadata)
    for r, d in docs.items():
        if d["kind"] == "json" and r != case_file:
            obj = d["obj"]
            if isinstance(obj, dict) and any(k.lower() in TASK_KEYS | SUBMISSION_KEYS | RUBRIC_KEYS for k in obj):
                continue
            txt = json.dumps(obj, ensure_ascii=False, indent=1) if not isinstance(obj, str) else obj
            if len(txt) >= 300 and not any(r == m[0] for m in materials):
                materials.append((r, txt))

    # de-duplicate items/subs by id
    def uniq(lst, key):
        seen, out = set(), []
        for x in lst:
            if x[key] in seen:
                continue
            seen.add(x[key]); out.append(x)
        return out
    provided_items = uniq(provided_items, "item_id")
    provided_subs = uniq(provided_subs, "submission_id")

    # source blocks
    all_blocks, mat_meta = [], []
    for r, text in materials:
        if not text or len(text.strip()) < 40:
            continue
        bl = B.source_blocks_from_text(text, r, len(all_blocks) + 1)
        if not bl:
            continue
        all_blocks.extend(bl)
        mat_meta.append({"path": r, "sha256": B.sha256_text(text), "blocks": len(bl), "chars": len(text)})

    # config resolution
    brief = {"case_id": case.get("case_id") or case.get("id"), "task_instruction": case.get("task_instruction", ""),
             "title": case.get("title") or case.get("topic_title") or "", "task_md": task_md[:4000]}
    cfg_src = {}
    for k in CONFIG_KEYS:
        if isinstance(case.get(k), dict):
            cfg_src.update(case[k])
    if isinstance(case.get("rubric"), dict):
        cfg_src.setdefault("dimensions", case["rubric"].get("dimensions") or case["rubric"].get("criteria"))
    if isinstance(provided_rubric, dict):
        cfg_src.setdefault("dimensions", provided_rubric.get("dimensions") or provided_rubric.get("criteria"))
    dims, weights = None, None
    dsrc = cfg_src.get("dimensions") or case.get("dimensions") or case.get("criteria")
    if isinstance(dsrc, dict):
        dims = [str(k) for k in dsrc.keys()]
        weights = {str(k): float(v) if isinstance(v, (int, float)) else 1.0 for k, v in dsrc.items()}
    elif isinstance(dsrc, list):
        dims = []
        weights = {}
        for x in dsrc:
            if isinstance(x, str):
                dims.append(x); weights[x] = 1.0
            elif isinstance(x, dict):
                nm = x.get("dimension") or x.get("name") or x.get("id") or x.get("criterion")
                if nm:
                    dims.append(str(nm))
                    weights[str(nm)] = float(x.get("weight", 1.0)) if isinstance(x.get("weight"), (int, float)) else 1.0
    if not dims:
        dims = list(B.DEFAULT_DIMENSIONS)
    if not weights:
        weights = {d: 1.0 for d in dims}
    for d in dims:
        weights.setdefault(d, 1.0)
    item_count = None
    for k in ("item_count", "num_items", "n_items", "task_count", "number_of_tasks", "num_tasks"):
        if case.get(k) is not None or cfg_src.get(k) is not None:
            try:
                item_count = int(case.get(k) if case.get(k) is not None else cfg_src.get(k)); break
            except Exception:
                pass
    if item_count is None:
        m = re.search(r"(?:出|设计|构造|编写|共)\s*(\d{1,2})\s*(?:道)?\s*(?:题|items?|tasks?)", task_md, re.I)
        if m:
            item_count = int(m.group(1))
    scale_raw = None
    for k in ("score_scale", "scale", "levels", "level_scale"):
        if cfg_src.get(k) is not None:
            scale_raw = cfg_src[k]; break
        if case.get(k) is not None:
            scale_raw = case[k]; break
    scale = parse_scale(scale_raw) or {"min": 0, "max": 3}
    if cfg_src.get("max_level") is not None and not parse_scale(scale_raw):
        scale = {"min": 0, "max": int(cfg_src["max_level"])}
    repeat_runs = 2
    for k in ("repeat_runs", "repeats", "n_repeats"):
        if cfg_src.get(k) is not None or case.get(k) is not None:
            try:
                repeat_runs = int(cfg_src.get(k) if cfg_src.get(k) is not None else case.get(k)); break
            except Exception:
                pass
    config = {"item_count": item_count, "score_scale": scale, "dimensions": dims, "weights": weights,
              "repeat_runs": repeat_runs,
              "directions": case.get("focus_directions") or case.get("directions") or cfg_src.get("directions") or [],
              "budget": case.get("budget") or cfg_src.get("budget") or {}}

    inputs = {
        "schema": "writing-benchmark-inputs/v1",
        "case_id": case.get("case_id") or case.get("id") or "unknown-case",
        "generated_at": B.now(),
        "input_dir": str(input_dir),
        "task_instruction": case.get("task_instruction", ""),
        "output_contract": case.get("output_contract", {}) or {},
        "brief": brief,
        "config": config,
        "provided_items": provided_items,
        "provided_submissions": provided_subs,
        "provided_rubric": provided_rubric,
        "materials": mat_meta,
        "source_blocks_count": len(all_blocks),
        "input_files": file_meta,
    }
    B.write_json(work / "inputs.json", inputs)
    B.write_json(work / "source_blocks.json", all_blocks)
    report = {
        "case_file": case_file,
        "provided_items": [it["item_id"] for it in provided_items],
        "provided_submissions": [s["submission_id"] for s in provided_subs],
        "provided_rubric": bool(provided_rubric),
        "materials": [m["path"] for m in mat_meta],
        "source_blocks": len(all_blocks),
        "config": config,
        "notes": [],
    }
    if not provided_items:
        report["notes"].append("No provided writing tasks detected: author the item set in work/items.json from the brief + materials.")
    if not provided_subs:
        report["notes"].append("No provided submissions detected: create calibration submissions in work/submissions.json (labelled source=calibration) to exercise anchors and agreement.")
    B.write_json(work / "inputs_report.json", report)
    print(f"INGEST OK: case={inputs['case_id']} provided_items={len(provided_items)} "
          f"provided_submissions={len(provided_subs)} materials={len(mat_meta)} source_blocks={len(all_blocks)}")
    print(f"  config: item_count={config['item_count']} scale={config['score_scale']} dimensions={','.join(dims)}")
    print("  materials: " + ", ".join(m["path"] for m in mat_meta))
    for n in report["notes"]:
        print("  NOTE:", n)


if __name__ == "__main__":
    main()
