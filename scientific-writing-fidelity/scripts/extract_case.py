#!/usr/bin/env python3
"""Extract the Word manuscript (paragraphs, numbered targets, yellow highlights,
comments, tables) and the JSON case facts into anchored, reviewable artifacts.

Outputs (in --work):
  doc.json         paragraphs [pNNN], targets E01.. (paragraph, highlighted spans,
                   comments), tables, instructions paragraphs, source hash
  doc.txt          readable manuscript: [pNNN] (E??) text, highlights marked
  case.pretty.json case/input JSON copy
  case_tables.txt  every list-of-dicts table in the JSON, row by row
  facts.json       JSON leaves (path -> value) + tables
  materials.json   index (documents, blocks, tables, file hashes)
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditlib import read_json, read_text, write_json  # noqa: E402

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
W14 = "{http://schemas.microsoft.com/office/word/2010/wordml}"
LABEL_RE = re.compile(r"^\s*[【\[（(]?\s*(E\d{2})\s*[\]】）)]?\s*[:：.、\-–—]?\s*")
ANY_LABEL_RE = re.compile(r"\b(E0[1-9]|E1[0-9])\b")


def _run_props(run):
    rpr = run.find(W + "rPr")
    hl = None
    bold = italic = False
    if rpr is not None:
        h = rpr.find(W + "highlight")
        if h is not None:
            hl = h.get(W + "val")
        shd = rpr.find(W + "shd")
        if shd is not None and shd.get(W + "fill") and shd.get(W + "fill").lower() in ("ffff00", "ffee00", "ffeb3b"):
            hl = hl or "yellow"
        bold = rpr.find(W + "b") is not None
        italic = rpr.find(W + "i") is not None
    return hl, bold, italic


def parse_docx(path: Path):
    """Return dict: paragraphs, tables, comments, hyperlinks."""
    with zipfile.ZipFile(str(path)) as z:
        names = z.namelist()
        doc_xml = z.read("word/document.xml") if "word/document.xml" in names else None
        comments = {}
        if "word/comments.xml" in names:
            try:
                croot = ET.fromstring(z.read("word/comments.xml"))
                for c in croot.findall(W + "comment"):
                    cid = c.get(W + "id")
                    txt = "".join(t.text or "" for t in c.iter(W + "t")).strip()
                    author = c.get(W + "author", "")
                    comments[cid] = {"text": txt, "author": author}
            except Exception:
                pass
    if doc_xml is None:
        raise RuntimeError("word/document.xml not found in docx")
    root = ET.fromstring(doc_xml)
    body = root.find(W + "body")
    paragraphs = []
    tables = []
    comment_refs = []

    def para_info(p):
        runs = []
        comment_ids = []
        for node in p.iter():
            tag = node.tag.split("}")[-1]
            if tag == "t" and node.text:
                runs.append(("text", node.text))
            elif tag == "tab":
                runs.append(("text", "\t"))
            elif tag == "br":
                runs.append(("text", "\n"))
        # Walk direct runs to know highlight membership
        out_runs = []
        for child in list(p):
            tag = child.tag.split("}")[-1]
            if tag == "r":
                hl, bold, italic = _run_props(child)
                txt = []
                for n in child.iter():
                    t = n.tag.split("}")[-1]
                    if t == "t" and n.text:
                        txt.append(n.text)
                    elif t == "tab":
                        txt.append("\t")
                    elif t == "br":
                        txt.append("\n")
                    elif t == "commentReference":
                        cid = n.get(W + "id")
                        if cid is not None and cid not in comment_ids:
                            comment_ids.append(cid)
                out_runs.append({"text": "".join(txt), "highlight": hl, "bold": bold, "italic": italic})
            elif tag == "commentReference":
                cid = child.get(W + "id")
                if cid is not None and cid not in comment_ids:
                    comment_ids.append(cid)
            elif tag in ("hyperlink", "ins", "smartTag", "sdt", "sdtContent", "fldSimple"):
                for r in child.iter(W + "r"):
                    hl, bold, italic = _run_props(r)
                    txt = "".join(t.text or "" for t in r.iter(W + "t"))
                    if r.find(W + "tab") is not None:
                        txt += "\t"
                    for cr in r.iter(W + "commentReference"):
                        cid = cr.get(W + "id")
                        if cid is not None and cid not in comment_ids:
                            comment_ids.append(cid)
                    if txt:
                        out_runs.append({"text": txt, "highlight": hl, "bold": bold, "italic": italic})
        text = "".join(r["text"] for r in out_runs)
        spans = []
        cur, cur_hl = [], None
        for r in out_runs:
            if r["highlight"]:
                if cur_hl and r["highlight"] != cur_hl:
                    spans.append({"text": "".join(cur), "highlight": cur_hl})
                    cur, cur_hl = [], None
                cur_hl = r["highlight"]
                cur.append(r["text"])
            else:
                if cur_hl:
                    spans.append({"text": "".join(cur), "highlight": cur_hl})
                    cur, cur_hl = [], None
        if cur_hl:
            spans.append({"text": "".join(cur), "highlight": cur_hl})
        pPr = p.find(W + "pPr")
        style = ""
        num = None
        if pPr is not None:
            st = pPr.find(W + "pStyle")
            if st is not None:
                style = st.get(W + "val", "")
            numPr = pPr.find(W + "numPr")
            if numPr is not None:
                numId = numPr.find(W + "numId")
                ilvl = numPr.find(W + "ilvl")
                num = {"numId": numId.get(W + "val") if numId is not None else "",
                       "ilvl": ilvl.get(W + "val") if ilvl is not None else "0"}
        return {"text": text, "runs": out_runs, "highlights": spans, "style": style, "num": num,
                "comment_ids": comment_ids}

    def walk(el):
        for child in list(el):
            tag = child.tag.split("}")[-1]
            if tag == "p":
                info = para_info(child)
                paragraphs.append(info)
            elif tag == "tbl":
                rows = []
                for tr in child.findall(W + "tr"):
                    cells = []
                    for tc in tr.findall(W + "tc"):
                        ct = " ".join("".join(t.text or "" for t in p.iter(W + "t")).strip()
                                      for p in tc.findall(W + "p"))
                        cells.append(ct.strip())
                    rows.append(cells)
                tables.append(rows)
            elif tag in ("sdt", "sdtContent"):
                walk(child)

    walk(body)
    # attach comments
    for i, p in enumerate(paragraphs):
        cs = []
        for cid in p.get("comment_ids", []):
            if cid in comments:
                cs.append({"id": cid, **comments[cid]})
        p["comments"] = cs
    return {"paragraphs": paragraphs, "tables": tables, "all_comments": comments}


def classify_targets(paras):
    """Identify E01.. target paragraphs by label; fall back to highlighted ones."""
    targets = []
    used = set()
    for i, p in enumerate(paras):
        text = p["text"]
        m = LABEL_RE.match(text)
        label = m.group(1) if m else None
        if label and label not in used:
            used.add(label)
            targets.append({"target_id": label, "para_index": i, "label_inferred": False})
    if len(targets) < 8:
        # fallback: highlighted paragraphs in document order not already used
        n = 1
        for i, p in enumerate(paras):
            if any(t["para_index"] == i for t in targets):
                continue
            if p["highlights"] and len(p["text"].strip()) > 30:
                while f"E{n:02d}" in used:
                    n += 1
                tid = f"E{n:02d}"
                used.add(tid)
                targets.append({"target_id": tid, "para_index": i, "label_inferred": True})
                n += 1
    targets.sort(key=lambda t: t["target_id"])
    return targets


def flatten_json(obj, prefix=""):
    leaves, tables = [], []

    def walk(o, path):
        if isinstance(o, dict):
            for k, v in o.items():
                walk(v, f"{path}.{k}" if path else k)
        elif isinstance(o, list):
            if o and all(isinstance(x, dict) for x in o):
                cols = sorted({k for x in o for k in x})
                tables.append({"path": path, "rows": len(o), "columns": cols})
            for i, v in enumerate(o):
                walk(v, f"{path}[{i}]")
        else:
            leaves.append({"path": path, "value": o})

    walk(obj, prefix)
    return leaves, tables


def tables_text(case_obj):
    lines = []

    def list_tables(o, path=""):
        if isinstance(o, dict):
            for k, v in o.items():
                list_tables(v, f"{path}.{k}" if path else k)
        elif isinstance(o, list) and o and all(isinstance(x, dict) for x in o):
            cols = sorted({k for x in o for k in x})
            lines.append(f"## {path} ({len(o)} rows): columns={cols}")
            for i, row in enumerate(o):
                lines.append(f"- [{i}] " + json.dumps(row, ensure_ascii=False)[:1500])
        elif isinstance(o, list):
            for i, v in enumerate(o):
                list_tables(v, f"{path}[{i}]")

    list_tables(case_obj)
    return "\n".join(lines)


def try_decode_base64_docx(obj, work):
    """Some inputs embed the docx as base64 in JSON; decode if present."""
    found = []

    def walk(o, path):
        if isinstance(o, dict):
            for k, v in o.items():
                walk(v, f"{path}.{k}" if path else k)
        elif isinstance(o, list):
            for i, v in enumerate(o):
                walk(v, f"{path}[{i}]")
        elif isinstance(o, str):
            low = " ".join(path).lower()
            s = o.strip()
            if len(s) > 2000 and ("docx" in low or "word" in low or "document" in low or s.startswith("UEsDB")):
                b64 = s.split(",", 1)[-1] if s.startswith("data:") else s
                try:
                    raw = base64.b64decode(b64, validate=False)
                    if raw[:2] == b"PK":
                        out = work / f"embedded_{len(found) + 1}.docx"
                        out.write_bytes(raw)
                        found.append({"path": path, "file": str(out)})
                except Exception:
                    pass

    walk(obj, [])
    return found


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--docx", help="explicit docx path")
    args = ap.parse_args()
    inp, work = Path(args.input), Path(args.work)
    work.mkdir(parents=True, exist_ok=True)

    files = []
    if inp.is_file():
        files = [inp]
    elif inp.is_dir():
        files = [p for p in sorted(inp.rglob("*")) if p.is_file()]

    case_docs = []
    other_docs = []
    all_leaves, all_tables = [], []
    json_candidates = []
    for f in files:
        ext = f.suffix.lower()
        rel = str(f.relative_to(inp)) if inp.is_dir() else f.name
        if ext == ".json":
            obj = read_json(f, None)
            if isinstance(obj, dict):
                json_candidates.append((rel, obj))
            continue
        if ext == ".docx":
            case_docs.append(f)
        elif ext in (".pdf", ".doc", ".txt", ".md", ".markdown", ".html", ".htm", ".csv", ".tsv"):
            if f.name.lower() in ("task.md", "readme.md"):
                continue
            other_docs.append(f)
    if args.docx:
        case_docs = [Path(args.docx)]

    # choose the JSON that looks like the case (has case_id / instructions / targets)
    case_obj = {}
    case_json_path = None
    for rel, obj in json_candidates:
        score = sum(1 for k in ("case_id", "id", "instructions", "targets", "output_contract", "word", "docx", "task") if k in obj)
        if isinstance(obj.get("case_id") or obj.get("id"), str):
            score += 2
        if not case_obj or score > 1:
            case_obj, case_json_path = obj, rel
    if case_obj:
        write_json(work / "case.pretty.json", case_obj)
        (work / "case_tables.txt").write_text(tables_text(case_obj), encoding="utf-8")
        leaves, tables = flatten_json(case_obj)
        for t in tables:
            t["file"] = case_json_path
        for lf in leaves:
            lf["file"] = case_json_path
        all_leaves.extend(leaves); all_tables.extend(tables)

    # embedded base64 docx fallback
    if case_obj and not case_docs:
        emb = try_decode_base64_docx(case_obj, work)
        for e in emb:
            p = Path(e["file"])
            if p.exists():
                case_docs.append(p)

    docs = []
    targets = []
    main_doc = None
    for d in case_docs:
        try:
            parsed = parse_docx(d)
        except Exception as exc:  # noqa: BLE001
            print(f"WARN: failed to parse {d}: {exc}")
            continue
        tg = classify_targets(parsed["paragraphs"])
        rec = {"file": d.name, "sha256": hashlib.sha256(d.read_bytes()).hexdigest(),
               "paragraphs": parsed["paragraphs"], "tables": parsed["tables"], "targets": tg}
        docs.append(rec)
        if main_doc is None or len(tg) > len(main_doc["targets"]):
            main_doc = rec

    # plain-text docs as fallback / supplementary context
    text_docs = []
    for f in other_docs:
        try:
            txt = read_text(f)
        except Exception:
            continue
        text_docs.append({"file": str(f.relative_to(inp)) if inp.is_dir() else f.name,
                          "text": txt, "sha256": hashlib.sha256(f.read_bytes()).hexdigest()})

    if main_doc is None:
        # fallback: no docx; try long text fields in case json
        inline = []
        for lf in all_leaves:
            v = lf.get("value")
            if isinstance(v, str) and len(v) > 600:
                inline.append((lf["path"], v))
        if inline:
            path, txt = inline[0]
            paras = [{"text": line.strip(), "highlights": [], "style": "", "num": None, "comments": [], "runs": []}
                     for line in txt.splitlines() if line.strip()]
            tg = classify_targets(paras)
            main_doc = {"file": f"{case_json_path}#{path}", "sha256": hashlib.sha256(txt.encode()).hexdigest(),
                        "paragraphs": paras, "tables": [], "targets": tg}
            docs.append(main_doc)
        else:
            main_doc = {"file": None, "sha256": None, "paragraphs": [], "tables": [], "targets": []}

    # assign paragraph ids
    for rec in docs:
        for i, p in enumerate(rec["paragraphs"], 1):
            p["id"] = f"p{i:03d}"
    targets = []
    for t in main_doc["targets"]:
        p = main_doc["paragraphs"][t["para_index"]]
        targets.append({"target_id": t["target_id"], "paragraph_id": p["id"], "label_inferred": t["label_inferred"],
                        "text": p["text"], "highlights": p["highlights"],
                        "comments": p.get("comments", [])})
    # annotate paragraph targets
    tid_by_para = {t["paragraph_id"]: t["target_id"] for t in targets}
    doc_txt = []
    for rec in docs:
        doc_txt.append(f"### FILE: {rec['file']}  (sha256={(rec.get('sha256') or '')[:16]}…)")
        for p in rec["paragraphs"]:
            mark = f" ({tid_by_para[p['id']]})" if p["id"] in tid_by_para else ""
            hl = ""
            if p.get("highlights"):
                hl = "  <<highlight: " + " | ".join(f"'{h['text']}'" for h in p["highlights"]) + ">>"
            doc_txt.append(f"[{p['id']}]{mark} {p['text']}{hl}")
            for c in p.get("comments") or []:
                doc_txt.append(f"    [comment {c.get('id')}] {c.get('text')}")
        for ti, tbl in enumerate(rec.get("tables") or []):
            doc_txt.append(f"### TABLE {ti + 1}")
            for row in tbl:
                doc_txt.append(" | ".join(row))
        doc_txt.append("")
    for td in text_docs:
        doc_txt.append(f"### TEXT FILE: {td['file']}")
        doc_txt.append(td["text"][:20000])
        doc_txt.append("")

    doc = {
        "case_id": (case_obj or {}).get("case_id") or (case_obj or {}).get("id") or "unknown-case",
        "source": {"file": main_doc.get("file"), "sha256": main_doc.get("sha256")},
        "targets": targets,
        "paragraph_count": len(main_doc.get("paragraphs") or []),
        "target_count": len(targets),
        "instructions_paragraphs": [p["id"] + ": " + p["text"] for p in (main_doc.get("paragraphs") or [])
                                    if p["text"].strip() and p["id"] not in tid_by_para][:40],
        "tables": main_doc.get("tables") or [],
        "paragraphs": main_doc.get("paragraphs") or [],
        "documents": [{"file": d["file"], "sha256": d["sha256"], "paragraphs": len(d["paragraphs"]),
                       "targets": [t["target_id"] for t in d["targets"]]} for d in docs],
        "text_materials": [{"file": t["file"], "chars": len(t["text"])} for t in text_docs],
        "case_json": case_json_path,
    }
    write_json(work / "doc.json", doc)
    (work / "doc.txt").write_text("\n".join(doc_txt), encoding="utf-8")
    write_json(work / "facts.json", {"leaves": all_leaves, "tables": all_tables})
    materials = {
        "case_json": case_json_path,
        "documents": [{"file": d["file"], "sha256": d["sha256"], "paragraphs": len(d["paragraphs"]),
                       "targets": [t["target_id"] for t in d["targets"]]} for d in docs],
        "text_materials": [{"file": t["file"], "sha256": t["sha256"], "chars": len(t["text"])} for t in text_docs],
        "tables": all_tables,
        "doc_txt_chars": sum(len(x) for x in doc_txt),
    }
    write_json(work / "materials.json", materials)

    print(f"CASE_ID: {doc['case_id']}")
    print(f"SOURCE: {doc['source']['file']}  sha256={str(doc['source']['sha256'])[:16]}…")
    print(f"PARAGRAPHS: {doc['paragraph_count']}  TARGETS: {doc['target_count']} -> {[t['target_id'] for t in targets]}")
    for t in targets:
        hl = " | ".join(h["text"][:40] for h in t["highlights"]) or "-"
        print(f"  {t['target_id']} [{t['paragraph_id']}] highlights: {hl[:160]}")
    print(f"CASES_JSON: {case_json_path}  TEXT_MATERIALS: {[t['file'] for t in text_docs]}")
    print(f"DOC_JSON: {work / 'doc.json'}  DOC_TXT: {work / 'doc.txt'}  CASE_TABLES: {work / 'case_tables.txt'}")
    if not targets:
        print("WARNING: no E01.. targets detected. Check doc.txt; the Word may use a different numbering scheme.")
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
