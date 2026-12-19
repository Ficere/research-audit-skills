#!/usr/bin/env python3
"""Extract all readable materials into block-anchored text, index code defaults,
and flatten case.json. Writes materials.txt/json, code_map.json, facts.json,
tables.json, and hints.json under <work>."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from reprolib import (CODE_EXT, DATA_EXT, DOC_EXT, TEXT_EXT, flatten, now_iso,  # noqa: E402
                      read_json, read_text, sha256_file, write_json, write_text)


def doc_blocks(text: str, source: str, start_id: int):
    """Split into paragraph-ish blocks, preserving line locators."""
    lines = text.splitlines()
    blocks, cur, cur_start = [], [], 1
    for i, line in enumerate(lines, 1):
        if line.strip():
            if not cur:
                cur_start = i
            cur.append(line)
        else:
            if cur:
                blocks.append((cur_start, i - 1, "\n".join(cur)))
                cur = []
    if cur:
        blocks.append((cur_start, len(lines), "\n".join(cur)))
    out = []
    for s, e, body in blocks:
        bid = start_id + len(out)
        out.append({"id": f"b{bid:04d}", "source": source, "line_start": s,
                    "line_end": e, "text": body, "chars": len(body)})
    return out


def code_info(path: Path):
    txt = read_text(path)
    lines = txt.splitlines()
    info = {
        "path": str(path), "sha256": sha256_file(path), "lines": len(lines),
        "char_count": len(txt),
        "docstring": None, "functions": [], "classes": [],
        "argparse_defaults": {}, "constants": {}, "env_reads": [],
        "imports": [], "has_main": bool(re.search(r"__name__\s*==\s*['\"]__main__['\"]", txt)),
        "reads_files": sorted(set(re.findall(r"['\"]([^'\"]+\.(?:csv|json|txt|tsv|md|npz|npy|parquet))['\"]", txt))),
        "writes_files": sorted(set(re.findall(r"(?:open|to_csv|to_json|write_text|savefig)\(\s*['\"]([^'\"]+)['\"]", txt))),
    }
    m = re.match(r"\s*(?:'''|\"\"\")(.*?)(?:'''|\"\"\")", txt, re.S)
    if m:
        info["docstring"] = m.group(1).strip()[:500]
    for i, line in enumerate(lines, 1):
        m = re.match(r"\s*def\s+(\w+)\s*\(([^)]*)\)", line)
        if m:
            info["functions"].append({"name": m.group(1), "args": m.group(2).strip(), "line": i})
        m = re.match(r"\s*class\s+(\w+)", line)
        if m:
            info["classes"].append({"name": m.group(1), "line": i})
        m = re.match(r"\s*([A-Z][A-Z0-9_]{2,})\s*=\s*([^\n#]+)", line)
        if m:
            info["constants"][m.group(1)] = m.group(2).strip()[:200]
        for am in re.finditer(r"add_argument\(\s*['\"]--?([\w\-]+)['\"]([^)]*)\)", line):
            arg, rest = am.group(1), am.group(2)
            d = re.search(r"default\s*=\s*([^,)]+)", rest)
            tp = re.search(r"type\s*=\s*([\w.]+)", rest)
            info["argparse_defaults"][arg] = {
                "default": d.group(1).strip() if d else None,
                "type": tp.group(1) if tp else None,
                "raw": rest.strip()[:240], "line": i,
            }
        if "os.environ" in line or "os.getenv" in line:
            info["env_reads"].append({"line": i, "text": line.strip()[:200]})
        m = re.match(r"\s*(?:from\s+([\w.]+)\s+import|import\s+([\w.]+))", line)
        if m:
            info["imports"].append((m.group(1) or m.group(2)).split(".")[0])
    info["imports"] = sorted(set(info["imports"]))
    return info


def find_tables(obj, prefix=""):
    out = []
    if isinstance(obj, list) and obj and all(isinstance(x, dict) for x in obj):
        keys = sorted({k for x in obj for k in x.keys()})
        out.append({"path": prefix, "rows": len(obj), "columns": keys,
                    "preview": obj[:3]})
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.extend(find_tables(v, f"{prefix}.{k}" if prefix else str(k)))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            out.extend(find_tables(v, f"{prefix}[{i}]"))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    root, work = Path(a.input), Path(a.work)
    work.mkdir(parents=True, exist_ok=True)

    manifest = read_json(work / "input_manifest.json", {}) or {}
    files = manifest.get("files", [])
    if not files and root.exists():
        files = [{"path": str(p.relative_to(root)), "kind": "text" if p.suffix.lower() in TEXT_EXT else "other"}
                 for p in sorted(root.rglob("*")) if p.is_file()]

    materials_text, blocks, errors = [], [], []
    next_id = 1
    code_map = {}
    facts, tables = {}, []
    for f in files:
        rel = f["path"]
        p = root / rel
        ext = p.suffix.lower()
        if ext == ".pdf" or ext in (".docx", ".doc"):
            errors.append({"path": rel, "error": "binary document: extract with harness PDF/DOCX tool first, then add extracted .md/.txt to input or run extract_doc fallback"})
            continue
        if ext not in TEXT_EXT and ext not in CODE_EXT:
            continue
        txt = read_text(p)
        if not txt.strip():
            errors.append({"path": rel, "error": "empty or unreadable"})
            continue
        if rel == "case.json":
            obj = read_json(p, None)
            if isinstance(obj, (dict, list)):
                facts = flatten(obj)
                tables = find_tables(obj)
                pretty = json.dumps(obj, ensure_ascii=False, indent=2)
                bs = doc_blocks(pretty, rel, next_id)
                blocks.extend(bs)
                next_id += len(bs)
                materials_text.append(f"\n===== {rel} (json, pretty) =====\n")
                for b in bs:
                    materials_text.append(f"[{b['id']}] {rel}:L{b['line_start']}-L{b['line_end']}\n{b['text']}\n")
                continue
        if ext in CODE_EXT:
            info = code_info(p)
            info["path"] = rel
            code_map[rel] = info
        bs = doc_blocks(txt, rel, next_id)
        blocks.extend(bs)
        next_id += len(bs)
        materials_text.append(f"\n===== {rel} ({ext or 'text'}) =====\n")
        for b in bs:
            materials_text.append(f"[{b['id']}] {rel}:L{b['line_start']}-L{b['line_end']}\n{b['text']}\n")

    write_text(work / "materials.txt", "".join(materials_text))
    write_json(work / "materials.json", {
        "generated_at": now_iso(), "blocks": blocks, "errors": errors,
        "counts": {"files": len(files), "blocks": len(blocks), "code_files": len(code_map)},
        "block_sources": sorted({b["source"] for b in blocks}),
    })
    write_json(work / "code_map.json", code_map)
    write_json(work / "facts.json", facts)
    write_json(work / "tables.json", tables)

    # Heuristic hints: tolerance / metric / parameter mentions with block locators
    hints = {"tolerance_mentions": [], "metric_mentions": [], "parameter_mentions": [], "notes": []}
    pat_tol = re.compile(r"(tolerance|tolerances|atol|rtol|abs|rel|容差|±|\+/-|\+-)\s*[:=]?\s*[^\n]{0,80}", re.I)
    for b in blocks:
        for m in pat_tol.finditer(b["text"]):
            if re.search(r"\d", m.group(0)):
                hints["tolerance_mentions"].append({
                    "ref": f"{b['source']}#{b['id']}", "text": m.group(0).strip()[:220]})
        if re.search(r"(?:loss|accuracy|error|rmse|mae|mse|score|auc|f1|precision|recall|r2|energy|metric)", b["text"], re.I):
            hints["metric_mentions"].append({"ref": f"{b['source']}#{b['id']}", "text": b["text"][:120]})
    for rel, ci in code_map.items():
        for name, spec in ci.get("argparse_defaults", {}).items():
            hints["parameter_mentions"].append({
                "ref": f"{rel}#L{spec['line']}", "name": name, "default": spec["default"],
                "type": spec["type"]})
        for name, val in ci.get("constants", {}).items():
            hints["parameter_mentions"].append({
                "ref": f"{rel}#L1", "name": name, "default": val, "type": "constant"})
    hints["tolerance_mentions"] = hints["tolerance_mentions"][:80]
    hints["metric_mentions"] = hints["metric_mentions"][:80]
    write_json(work / "hints.json", hints)

    print("EXTRACT " + json.dumps({
        "files_scanned": len(files), "blocks": len(blocks),
        "code_files": {k: {"functions": len(v["functions"]),
                            "argparse_defaults": list(v["argparse_defaults"].keys()),
                            "constants": list(v["constants"].keys())[:8]} for k, v in code_map.items()},
        "case_facts": len(facts), "json_tables": [(t["path"], t["rows"]) for t in tables[:10]],
        "tolerance_mentions": len(hints["tolerance_mentions"]),
        "errors": errors,
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
