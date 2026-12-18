#!/usr/bin/env python3
"""Extract every corpus document into paragraphs with exact source_document_id + paragraph_id.

Usage: python3 corpus_extract.py --input /input --work /app/work

Outputs:
  workorder_summary.json  normalized fields, comparability dimensions, document entries, targets
  corpus.json             documents[]: source_document_id, file, title, status, id_origin,
                          paragraphs[]: paragraph_id, text, chars, anchor
  corpus.txt              readable text, each paragraph prefixed [source_document_id#paragraph_id]

ID rules (important for exact citation):
  * XML: paragraph id comes from the element's `id` attribute when present
    (p/para/title/caption/table-wrap/fig/list-item/disp-formula/abstract ...); otherwise p001...
  * Structured JSON (documents/papers with paragraphs[]): preserves paragraph_id/id, doc id from
    source_document_id/document_id/doc_id/id; otherwise falls back to the workorder entry.
  * Plain text / PDF / DOCX: paragraphs assigned p001... in reading order.
  * source_document_id comes from comparison-workorder JSON document entries matched by
    file/path/filename; unmatched files use their filename stem.
"""
from __future__ import annotations

import argparse
import html
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from skillkit import discover_input, extract_any, norm_ws, now_iso, read_json, write_json  # noqa: E402
from workorder import collect_workorder  # noqa: E402

BLOCK_TAGS = {"p", "para", "title", "article-title", "caption", "list-item", "li", "table-wrap", "fig",
              "disp-formula", "boxed-text", "disp-quote", "abstract", "statement", "verse-group",
              "section-title", "table", "tr"}
CONTAINER_BLOCK = {"p", "para", "list-item", "li"}
SKIP_NAMES = {"case.json", "task.md", "config.json", "manifest.json", "public-manifest.json"}
META_RE = re.compile(r"(workorder|comparison[-_]?input|manifest|resources\.yaml|config\.json)", re.I)
ENC_ENTITIES = {
    "&InvisibleTimes;": "&#x2062;", "&ApplyFunction;": "&#x2061;", "&DifferentialD;": "&#x2146;",
    "&PartialD;": "&#x2202;", "&NegativeThinSpace;": "&#x200B;", "&ThinSpace;": "&#x2009;",
}


def parse_xml_tolerant(data: bytes):
    import xml.etree.ElementTree as ET
    text = data.decode("utf-8", "replace")
    for k, v in ENC_ENTITIES.items():
        text = text.replace(k, v)
    try:
        return ET.fromstring(text.encode("utf-8"))
    except ET.ParseError:
        text = re.sub(r"&([A-Za-z][A-Za-z0-9]+);", lambda m: html.unescape(m.group(0)) if html.unescape(m.group(0)) != m.group(0) else m.group(1), text)
        try:
            return ET.fromstring(text.encode("utf-8"))
        except ET.ParseError:
            return None


def local(tag):
    return tag.split("}")[-1]


def extract_xml_paragraphs(data: bytes):
    root = parse_xml_tolerant(data)
    if root is None:
        return None
    blocks = []

    def walk(el):
        tag = local(el.tag)
        if tag in BLOCK_TAGS:
            has_child_block = any(local(c.tag) in CONTAINER_BLOCK for c in el.iter() if c is not el)
            if not has_child_block:
                text = norm_ws("".join(el.itertext()))
                if text:
                    pid = el.attrib.get("id") or el.attrib.get("{http://www.w3.org/XML/1998/namespace}id") or ""
                    blocks.append((pid, text, tag))
                    return
        for c in list(el):
            walk(c)

    walk(root)
    title = ""
    for el in root.iter():
        if local(el.tag) in ("article-title", "title"):
            t = norm_ws("".join(el.itertext()))
            if t:
                title = t
                break
    return title, blocks


def make_paras(blocks, existing=()):
    """blocks: list of (explicit_id, text, tag) or (explicit_id, text)."""
    used = set(existing)
    out = []
    n = 0
    for b in blocks:
        pid = (b[0] or "").strip()
        text = b[1]
        tag = b[2] if len(b) > 2 else ""
        if not pid or pid in used:
            n += 1
            while f"p{n:03d}" in used:
                n += 1
            pid = f"p{n:03d}"
        used.add(pid)
        out.append({"paragraph_id": pid, "text": text, "chars": len(text), "tag": tag})
    return out


def structured_json_docs(obj):
    """Detect documents with explicit paragraphs in a JSON corpus."""
    lists = []
    if isinstance(obj, list):
        lists.append(obj)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, list) and str(k).lower() in ("documents", "papers", "corpus", "docs", "articles",
                                                          "sources", "records", "studies"):
                lists.append(v)
    docs = []
    for lst in lists:
        for item in lst:
            if not isinstance(item, dict):
                continue
            paras = item.get("paragraphs") or item.get("sections") or item.get("blocks")
            if isinstance(paras, list) and (not paras or isinstance(paras[0], dict)):
                docs.append(item)
    return docs


def doc_from_structured(item, fallback_id, title_override=""):
    did = (item.get("source_document_id") or item.get("document_id") or item.get("doc_id") or
           item.get("id") or fallback_id)
    title = item.get("title") or title_override or ""
    paras = item.get("paragraphs") or item.get("sections") or item.get("blocks") or []
    blocks = []
    for p in paras:
        if isinstance(p, dict):
            pid = p.get("paragraph_id") or p.get("para_id") or p.get("id") or p.get("pid") or ""
            text = norm_ws(p.get("text") or p.get("content") or p.get("paragraph") or "")
            blocks.append((str(pid), text, str(p.get("role") or p.get("section") or "")))
        elif isinstance(p, str):
            blocks.append(("", norm_ws(p), ""))
    if not blocks:
        text = item.get("text") or item.get("content") or item.get("body") or item.get("abstract") or ""
        if text:
            pieces = [x.strip() for x in re.split(r"\n\s*\n+", str(text)) if x.strip()]
            blocks = [("", norm_ws(x), "") for x in pieces]
    return str(did), title, make_paras([(a, b, c) for a, b, c in blocks if b])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    input_dir = Path(args.input)
    manifest = discover_input(input_dir)
    wo = collect_workorder(input_dir)
    write_json(work / "workorder_summary.json", wo)

    files = []
    for f in manifest["files"]:
        rel = f["rel"]
        base = Path(rel).name
        if base in SKIP_NAMES or META_RE.search(base):
            continue
        if rel.startswith("environment/") or base.endswith((".yaml", ".yml", ".png", ".jpg", ".jpeg", ".gif", ".webp")):
            continue
        files.append(f)

    def match_file(ref):
        if not ref:
            return None
        norm = str(ref).lstrip("./")
        base = Path(norm).name.lower()
        for f in files:
            if f["rel"] == norm or Path(f["rel"]).name.lower() == base or f["rel"].endswith(norm):
                return f
        return None

    assigned = {}
    titles = {}
    order = []
    missing_docs = []
    for entry in wo.get("documents", []):
        did = entry["source_document_id"]
        f = match_file(entry.get("file"))
        if f is not None:
            assigned[f["rel"]] = did
            titles[did] = entry.get("title") or ""
            order.append(f["rel"])
        else:
            missing_docs.append(entry)

    documents = []
    used_ids = set()
    for f in files:
        rel = f["rel"]
        path = Path(f["path"])
        if f["kind"] == "json":
            data = read_json(path, default=None)
            sdocs = structured_json_docs(data) if data is not None else []
            if sdocs:
                for i, item in enumerate(sdocs):
                    fallback = assigned.get(rel) if i == 0 and rel in assigned else Path(rel).stem + (f"-{i + 1}" if i else "")
                    did, title, paras = doc_from_structured(item, fallback, titles.get(assigned.get(rel, ""), ""))
                    base_id, k = did, 2
                    while did in used_ids:
                        did = f"{base_id}-{k}"
                        k += 1
                    used_ids.add(did)
                    documents.append({"source_document_id": did, "file": rel, "title": title, "status": "ok",
                                      "id_origin": {"document": "structured_json", "paragraphs": "source_or_assigned"},
                                      "paragraphs": [dict(p, anchor=f"{did}#{p['paragraph_id']}") for p in paras]})
                continue
        if f["kind"] == "xml":
            res = extract_xml_paragraphs(path.read_bytes())
            if res is not None:
                title, blocks = res
                did = assigned.get(rel) or Path(rel).stem
                base_id, k = did, 2
                while did in used_ids:
                    did = f"{base_id}-{k}"
                    k += 1
                used_ids.add(did)
                paras = make_paras(blocks)
                documents.append({"source_document_id": did, "file": rel, "title": title or titles.get(did, ""),
                                  "status": "ok" if paras else "empty",
                                  "id_origin": {"document": "workorder" if rel in assigned else "file_stem",
                                                "paragraphs": "element_id_or_assigned"},
                                  "paragraphs": [dict(p, anchor=f"{did}#{p['paragraph_id']}") for p in paras]})
                continue
        res = extract_any(path)
        text = res.get("text", "")
        paras = make_paras([("", norm_ws(p), "") for p in re.split(r"\n\s*\n+", text) if p.strip()])
        did = assigned.get(rel) or Path(rel).stem
        base_id, k = did, 2
        while did in used_ids:
            did = f"{base_id}-{k}"
            k += 1
        used_ids.add(did)
        documents.append({"source_document_id": did, "file": rel, "title": titles.get(did, ""),
                          "status": "ok" if paras else res.get("status", "empty"),
                          "id_origin": {"document": "workorder" if rel in assigned else "file_stem",
                                        "paragraphs": "assigned"},
                          "extraction": {"method": res.get("method"), "chars": len(text)},
                          "paragraphs": [dict(p, anchor=f"{did}#{p['paragraph_id']}") for p in paras]})

    for entry in missing_docs:
        did = entry["source_document_id"]
        base_id, k = did, 2
        while did in used_ids:
            did = f"{base_id}-{k}"
            k += 1
        used_ids.add(did)
        documents.append({"source_document_id": did, "file": entry.get("file"), "title": entry.get("title", ""),
                          "status": "file_not_supplied", "id_origin": {"document": "workorder", "paragraphs": "none"},
                          "paragraphs": [], "note": "document listed in workorder but no matching input file was found"})

    n_paras = sum(len(d["paragraphs"]) for d in documents)
    corpus = {"generated_at": now_iso(), "case_id": manifest["case_id"], "documents": documents,
              "documents_count": len(documents), "paragraph_count": n_paras,
              "workorder_paths": wo.get("paths", []), "missing_documents": missing_docs}
    write_json(work / "corpus.json", corpus)
    lines = []
    for d in documents:
        lines.append(f"\n########## DOCUMENT {d['source_document_id']} ({d['file']}) — {d.get('title', '')} [{d['status']}]")
        for p in d["paragraphs"]:
            lines.append(f"[{d['source_document_id']}#{p['paragraph_id']}] {p['text']}")
    (work / "corpus.txt").write_text("\n".join(lines), encoding="utf-8")

    print(f"CASE_ID: {manifest['case_id']}")
    print(f"WORKORDER: {', '.join(wo.get('paths', [])) or '(none found)'}")
    print(f"FIELDS: {[f['name'] for f in wo['fields']]}" + (" (defaulted)" if wo.get("defaulted_fields") else ""))
    print(f"DIMENSIONS: {wo['dimensions']}" + (" (defaulted)" if wo.get("defaulted_dimensions") else ""))
    print(f"DOCUMENTS: {len(documents)} | PARAGRAPHS: {n_paras}")
    for d in documents:
        print(f"  {d['source_document_id']}: file={d['file']} paras={len(d['paragraphs'])} status={d['status']} "
              f"first_pid={d['paragraphs'][0]['paragraph_id'] if d['paragraphs'] else '-'}")
    if missing_docs:
        print("MISSING_DOCUMENTS:", [m.get("source_document_id") for m in missing_docs])
    if len(documents) < 2:
        print("WARN: fewer than 2 documents found — multi-document comparison requires at least 2 papers.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
