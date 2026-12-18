#!/usr/bin/env python3
"""Extract every /input file into block-anchored text and extract MathML formula nodes.

Outputs (in --work):
  materials.json     per-file extraction status + blocks [{id, text}]
  materials.txt      readable full text with [rel#bNNNN] anchors
  formulas_raw.json  MathML formula nodes: formula_id, source_file, source_ref,
                     mathml (raw), display, section, context, plain
  no_mathml_files.json  documents with no MathML formula representation
  case.pretty.json / facts.json  case.json readable copy + JSON leaf listing

Every formula keeps its source file + XML id so later validation can resolve it.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from skillkit import (blockify, discover_input, extract_any, norm_ws, now_iso, read_json,
                      read_text, write_json)  # noqa: E402
from mathml_to_latex import local, parse_xml_bytes  # noqa: E402

FORMULA_CONTAINERS = {"formula", "disp-formula", "inline-formula", "equation", "eq", "math", "formula-group"}


def walk_json(obj, prefix="$", out=None, tables=None):
    if out is None:
        out = []
    if tables is None:
        tables = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            walk_json(v, f"{prefix}.{k}", out, tables)
    elif isinstance(obj, list):
        if obj and all(isinstance(x, dict) for x in obj):
            keys = sorted({k for x in obj for k in x.keys()})
            tables.append({"path": prefix, "rows": len(obj), "keys": keys})
        for i, v in enumerate(obj):
            walk_json(v, f"{prefix}[{i}]", out, tables)
    else:
        txt = str(obj)
        out.append({"path": prefix, "value": txt if len(txt) <= 500 else txt[:500] + "…"})
    return out


def extract_formulas_from_xml(rel: str, path: Path, used_ids: set, counter: list):
    data = path.read_bytes()
    root = parse_xml_bytes(data)
    if root is None:
        return [], {"status": "unparsable", "math": 0}
    parents = {}
    for p in root.iter():
        for c in list(p):
            parents[c] = p

    def nearest_container(el):
        cur = el
        while cur is not None:
            tag = local(cur.tag)
            if tag in FORMULA_CONTAINERS and cur.attrib.get("id"):
                return cur
            cur = parents.get(cur)
        return None

    def section_title(el):
        cur = el
        while cur is not None:
            if local(cur.tag) in ("sec", "section", "article"):
                for k in list(cur):
                    if local(k.tag) in ("title", "article-title"):
                        return norm_ws("".join(k.itertext()))[:200]
            cur = parents.get(cur)
        return ""

    def label_of(el):
        cur = el
        depth = 0
        while cur is not None and depth < 4:
            for k in list(cur):
                if local(k.tag) in ("label", "xref"):
                    t = norm_ws("".join(k.itertext()))
                    if t and len(t) < 80:
                        return t
            cur = parents.get(cur)
            depth += 1
        return ""

    found = []
    math_nodes = [el for el in root.iter() if local(el.tag) == "math"]
    for el in math_nodes:
        raw = ET.tostring(el, encoding="unicode")
        fid = None
        for cur in [el, parents.get(el), parents.get(parents.get(el)) if parents.get(el) is not None else None]:
            if cur is not None and cur.attrib.get("id"):
                fid = cur.attrib.get("id").strip()
                break
        if not fid:
            cont = nearest_container(el)
            if cont is not None:
                fid = cont.attrib.get("id").strip()
        if not fid:
            counter[0] += 1
            fid = f"{path.stem}-m{counter[0]:03d}"
        base = fid
        k = 2
        while fid in used_ids:
            fid = f"{base}-{k}"
            k += 1
        used_ids.add(fid)
        parent = parents.get(el)
        disp = el.attrib.get("display") or ""
        ptag = local(parent.tag) if parent is not None else ""
        display = True if disp == "block" or ptag in ("disp-formula", "formula") else False
        plain = norm_ws("".join(el.itertext()))
        container = nearest_container(el)
        container_text = norm_ws("".join(container.itertext()))[:400] if container is not None else ""
        ctx = []
        sec = section_title(el)
        if sec:
            ctx.append(f"section: {sec}")
        lab = label_of(el)
        if lab:
            ctx.append(f"label: {lab}")
        if container_text:
            ctx.append("container: " + container_text)
        found.append({
            "formula_id": fid,
            "xml_id": el.attrib.get("id", ""),
            "source_file": rel,
            "source_ref": f"{rel}#{fid}",
            "display": display,
            "mathml": raw,
            "plain": plain,
            "section": sec,
            "label": lab,
            "context": " | ".join(ctx),
        })
    return found, {"status": "ok", "math": len(found)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    input_dir = Path(args.input)
    manifest = discover_input(input_dir)

    docs = []
    formulas = []
    used_ids: set = set()
    counter = [0]
    mathml_files = []
    no_math_files = []
    text_lines = []
    for f in manifest["files"]:
        rel = f["rel"]
        if rel in ("case.json", "task.md") or rel.endswith(("environment/resources.yaml",)):
            continue
        path = Path(f["path"])
        if f["kind"] in ("json", "table"):
            # JSON/CSV/TSV may be data contracts: include readable text + keep structured
            res = extract_any(path)
            status = res["status"]
            text = res["text"]
        else:
            res = extract_any(path)
            status = res["status"]
            text = res["text"]
        blocks = blockify(text) if text else []
        docs.append({
            "rel": rel,
            "kind": f["kind"],
            "bytes": f["bytes"],
            "method": res["method"],
            "status": status,
            "chars": len(text),
            "blocks": blocks,
        })
        if text.strip():
            text_lines.append(f"\n===== FILE: {rel} ({f['kind']}, method={res['method']}, status={status}) =====")
            if f["kind"] in ("json", "table"):
                text_lines.append(text[:20000])
            else:
                for b in blocks:
                    text_lines.append(f"[{rel}#{b['id']}] {b['text']}")
        if f["kind"] == "xml":
            found, st = extract_formulas_from_xml(rel, path, used_ids, counter)
            if found:
                mathml_files.append({"rel": rel, "math": len(found), "status": st["status"]})
                formulas.extend(found)
            else:
                no_math_files.append({"rel": rel, "status": st["status"], "math": 0})
    (work / "materials.txt").write_text("\n".join(text_lines), encoding="utf-8")
    write_json(work / "materials.json", {"generated_at": now_iso(), "documents": docs, "formula_count": len(formulas)})
    write_json(work / "formulas_raw.json", {
        "generated_at": now_iso(),
        "count": len(formulas),
        "mathml_sources": mathml_files,
        "formulas": formulas,
        "no_mathml_files": no_math_files,
    })
    write_json(work / "no_mathml_files.json", {"files": no_math_files})

    case = manifest.get("case")
    if isinstance(case, (dict, list)):
        write_json(work / "case.pretty.json", case)
        leaves = walk_json(case)
        write_json(work / "facts.json", {"leaves": leaves})
    else:
        write_json(work / "case.pretty.json", {})
        write_json(work / "facts.json", {"leaves": []})

    print(f"CASE_ID: {manifest['case_id']}")
    print(f"MATERIALS: {len(docs)} files | " + ", ".join(f"{d['rel']}({d['kind']},{d['chars']}ch,{d['status']})" for d in docs))
    print(f"FORMULAS_FOUND: {len(formulas)}")
    print("FORMULA_SOURCES: " + (", ".join(f"{m['rel']}({m['math']})" for m in mathml_files) or "(none)"))
    print("NO_MATHML_FILES: " + (", ".join(m["rel"] for m in no_math_files) or "(none)"))
    for doc in docs:
        if doc["kind"] in ("pdf", "docx") and doc["status"] not in ("ok",):
            print(f"WARN: {doc['rel']} extraction status={doc['status']} method={doc['method']}")
    if not formulas:
        print("NOTE: no MathML formula nodes found. Do NOT invent formulas: report partial/insufficient_evidence "
              "and verify only explicitly reported metrics/conditions.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
