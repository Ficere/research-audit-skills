#!/usr/bin/env python3
"""Read a .docx with the Python standard library only.

Extracts, in document order:
  * paragraphs (body + table cells) with style/heading flags
  * runs with highlight / shading / bold / italic / colour
  * yellow (or any) highlight spans
  * native Word comments and the text they anchor
  * headers / footers / core properties

No python-docx, no external binaries. Works offline.

Usage:
  python3 read_docx.py --docx /input/materials/C01_固定案例.docx \
      --out work/document.json --text-out work/document.txt
"""
from __future__ import annotations

import argparse
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from auditlib import sha256_file, write_json

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "cp": "http://schemas.openxmlformats.org/package/2006/metadata/core-properties",
    "dc": "http://purl.org/dc/elements/1.1/",
}
YELLOW_FILLS = {"FFFF00", "FFF000", "FFFF99", "FFD966", "FFEB9C", "FFE599", "FFC000"}
YELLOW_HL = {"yellow", "darkYellow"}


def local(tag: str) -> str:
    return tag.split("}", 1)[1] if "}" in tag else tag


def attr(elem, name: str, default: str = "") -> str:
    return elem.get(W + name, default) if elem is not None else default


def read_xml(zf: zipfile.ZipFile, name: str):
    try:
        return ET.fromstring(zf.read(name))
    except (KeyError, ET.ParseError):
        return None


def parse_styles(zf: zipfile.ZipFile) -> dict:
    root = read_xml(zf, "word/styles.xml")
    styles: dict[str, dict] = {}
    if root is None:
        return styles
    for st in root.findall("w:style", NS):
        sid = attr(st, "styleId")
        if not sid:
            continue
        name_el = st.find("w:name", NS)
        name = attr(name_el, "val") if name_el is not None else ""
        styles[sid] = {"name": name, "type": attr(st, "type")}
    return styles


def run_text(run) -> tuple[str, dict]:
    """Extract visible text and formatting from a w:r element."""
    fmt = {
        "highlight": "",
        "shading": "",
        "color": "",
        "bold": False,
        "italic": False,
        "underline": False,
        "strike": False,
        "comment_refs": [],
    }
    rpr = run.find("w:rPr", NS)
    if rpr is not None:
        hl = rpr.find("w:highlight", NS)
        if hl is not None:
            fmt["highlight"] = attr(hl, "val")
        shd = rpr.find("w:shd", NS)
        if shd is not None:
            fmt["shading"] = attr(shd, "fill")
        col = rpr.find("w:color", NS)
        if col is not None:
            fmt["color"] = attr(col, "val")
        fmt["bold"] = rpr.find("w:b", NS) is not None and attr(rpr.find("w:b", NS), "val") not in ("0", "false")
        fmt["italic"] = rpr.find("w:i", NS) is not None
        fmt["underline"] = rpr.find("w:u", NS) is not None
        fmt["strike"] = rpr.find("w:strike", NS) is not None
    parts: list[str] = []
    for el in run.iter():
        tag = local(el.tag)
        if tag == "t":
            parts.append(el.text or "")
        elif tag == "tab":
            parts.append("\t")
        elif tag in ("br", "cr"):
            parts.append("\n")
        elif tag == "noBreakHyphen":
            parts.append("-")
        elif tag == "commentReference":
            cid = el.get(W + "id")
            if cid is not None:
                fmt["comment_refs"].append(cid)
        # w:delText and w:instrText are intentionally ignored
    return "".join(parts), fmt


def walk_paragraph_children(elem, active: set, runs: list, events: list):
    """Yield run dicts / comment range events in document order."""
    for child in list(elem):
        tag = local(child.tag)
        if tag == "commentRangeStart":
            cid = child.get(W + "id")
            if cid is not None:
                active.add(cid)
                events.append(("start", cid))
        elif tag == "commentRangeEnd":
            cid = child.get(W + "id")
            if cid is not None:
                active.discard(cid)
                events.append(("end", cid))
        elif tag == "del":
            # tracked deletions are not part of the current manuscript
            continue
        elif tag == "r":
            text, fmt = run_text(child)
            fmt["text"] = text
            fmt["comment_ids"] = sorted(active | set(fmt["comment_refs"]))
            runs.append(fmt)
        elif tag in ("pPr", "sectPr", "bookmarkStart", "bookmarkEnd", "proofErr"):
            continue
        else:
            walk_paragraph_children(child, active, runs, events)


def parse_paragraph(p_el, styles: dict, paragraph_index: int, table_ctx=None) -> dict:
    runs: list[dict] = []
    events: list = []
    active: set = set()
    walk_paragraph_children(p_el, active, runs, events)

    text = ""
    run_spans = []
    for r in runs:
        start = len(text)
        text += r["text"]
        run_spans.append({"start": start, "end": len(text), **r})

    # highlighted spans (merge adjacent highlighted runs)
    spans: list[dict] = []
    cur = None
    for rs in run_spans:
        marked = bool(rs["highlight"] and rs["highlight"] != "none") or (
            rs["shading"] and rs["shading"].upper().strip("#") in YELLOW_FILLS
        )
        yellow = (rs["highlight"] in YELLOW_HL) or (
            rs["shading"] and rs["shading"].upper().strip("#") in YELLOW_FILLS
        )
        if marked and rs["text"].strip() == "" and cur is None:
            continue
        if marked:
            if cur is None:
                cur = {
                    "start": rs["start"],
                    "end": rs["end"],
                    "text": rs["text"],
                    "colors": [],
                    "yellow": False,
                    "comment_ids": set(),
                }
            cur["end"] = rs["end"]
            cur["text"] += rs["text"]
            if rs["highlight"]:
                cur["colors"].append(rs["highlight"])
            if rs["shading"]:
                cur["colors"].append("shd:" + rs["shading"])
            cur["yellow"] = cur["yellow"] or bool(yellow)
            cur["comment_ids"].update(rs.get("comment_ids") or [])
        else:
            if cur is not None:
                spans.append(cur)
                cur = None
    if cur is not None:
        spans.append(cur)
    for s in spans:
        s["comment_ids"] = sorted(s["comment_ids"])

    # comment spans
    comment_spans: list[dict] = []
    by_cid: dict[str, dict] = {}
    for rs in run_spans:
        for cid in rs.get("comment_ids") or []:
            if cid not in by_cid:
                by_cid[cid] = {"comment_id": cid, "start": rs["start"], "end": rs["end"], "text": rs["text"]}
            else:
                by_cid[cid]["end"] = rs["end"]
                by_cid[cid]["text"] += rs["text"]
    comment_spans = sorted(by_cid.values(), key=lambda x: x["start"])

    style_id = ""
    outline = ""
    ppr = p_el.find("w:pPr", NS)
    if ppr is not None:
        ps = ppr.find("w:pStyle", NS)
        if ps is not None:
            style_id = attr(ps, "val")
        ol = ppr.find("w:outlineLvl", NS)
        if ol is not None:
            outline = attr(ol, "val")
    style_name = (styles.get(style_id) or {}).get("name", "")
    heading = bool(
        re.search(r"(heading|title|标题)", style_id + " " + style_name, re.I)
        or (outline not in ("", None) and str(outline).isdigit() and int(outline) < 9)
    )
    block = {
        "index": paragraph_index,
        "kind": "paragraph",
        "text": text,
        "style_id": style_id,
        "style_name": style_name,
        "heading": heading,
        "runs": [
            {
                "start": rs["start"],
                "end": rs["end"],
                "text": rs["text"],
                "highlight": rs["highlight"],
                "shading": rs["shading"],
                "color": rs["color"],
                "bold": rs["bold"],
                "italic": rs["italic"],
                "comment_ids": rs["comment_ids"],
            }
            for rs in run_spans
        ],
        "highlight_spans": spans,
        "comment_spans": comment_spans,
    }
    if table_ctx:
        block["in_table"] = True
        block["table_index"] = table_ctx.get("table_index")
        block["row"] = table_ctx.get("row")
        block["cell"] = table_ctx.get("cell")
    return block


def process_container(container, blocks: list, styles: dict, table_ctx=None, depth=0):
    for child in list(container):
        tag = local(child.tag)
        if tag == "p":
            blocks.append(parse_paragraph(child, styles, len(blocks), table_ctx))
        elif tag == "tbl":
            t_idx = table_ctx.get("table_index") if table_ctx else None
            # count prior tables at this level
            if t_idx is None:
                t_idx = 0
                for b in blocks:
                    if b.get("in_table") and b.get("table_index") is not None:
                        t_idx = max(t_idx, b["table_index"] + 1)
            for r_i, tr in enumerate(child.findall("w:tr", NS)):
                for c_i, tc in enumerate(tr.findall("w:tc", NS)):
                    process_container(
                        tc,
                        blocks,
                        styles,
                        {"table_index": t_idx, "row": r_i, "cell": c_i},
                        depth + 1,
                    )
        elif tag in ("sdt", "sdtContent", "customXml", "smartTag"):
            process_container(child, blocks, styles, table_ctx, depth + 1)
        elif tag in ("sectPr", "bookmarkStart", "bookmarkEnd"):
            continue


def parse_comments(zf: zipfile.ZipFile) -> list[dict]:
    root = read_xml(zf, "word/comments.xml")
    out = []
    if root is None:
        return out
    for c in root.findall("w:comment", NS):
        parts = []
        for el in c.iter():
            if local(el.tag) == "t":
                parts.append(el.text or "")
            elif local(el.tag) in ("br", "cr"):
                parts.append("\n")
        out.append(
            {
                "id": c.get(W + "id", ""),
                "author": c.get(W + "author", ""),
                "date": c.get(W + "date", ""),
                "initials": c.get(W + "initials", ""),
                "text": "".join(parts).strip(),
            }
        )
    return out


def parse_extra_parts(zf: zipfile.ZipFile, prefix: str) -> list[str]:
    names = sorted(n for n in zf.namelist() if n.startswith(prefix) and n.endswith(".xml"))
    texts = []
    for name in names:
        root = read_xml(zf, name)
        if root is None:
            continue
        para_texts = []
        for p in root.iter(W + "p"):
            t = "".join(el.text or "" for el in p.iter(W + "t")).strip()
            if t:
                para_texts.append(t)
        if para_texts:
            texts.append({"part": name, "paragraphs": para_texts})
    return texts


def parse_core(zf: zipfile.ZipFile) -> dict:
    root = read_xml(zf, "docProps/core.xml")
    if root is None:
        return {}
    out = {}
    for key, tag in (("title", "title"), ("creator", "creator"), ("modified", "modified"), ("created", "created")):
        for prefix in ("dc", "cp"):
            el = root.find(f"{prefix}:{tag}", NS)
            if el is not None and el.text:
                out[key] = el.text
                break
    return out


def parse_docx(path: str | Path) -> dict:
    path = Path(path)
    with zipfile.ZipFile(path) as zf:
        styles = parse_styles(zf)
        root = read_xml(zf, "word/document.xml")
        if root is None:
            raise ValueError(f"not a docx or missing word/document.xml: {path}")
        body = root.find("w:body", NS)
        blocks: list[dict] = []
        if body is not None:
            process_container(body, blocks, styles)
        comments = parse_comments(zf)
        headers = parse_extra_parts(zf, "word/header")
        footers = parse_extra_parts(zf, "word/footer")
        core = parse_core(zf)
    return {
        "source": str(path),
        "filename": path.name,
        "sha256": sha256_file(path),
        "bytes": path.stat().st_size,
        "block_count": len(blocks),
        "blocks": blocks,
        "comments": comments,
        "headers": headers,
        "footers": footers,
        "core": core,
    }


def render_text(doc: dict) -> str:
    lines = [
        f"# DOCX: {doc['filename']}",
        f"# sha256: {doc['sha256']}",
        f"# blocks: {doc['block_count']}  comments: {len(doc['comments'])}",
        "",
    ]
    for b in doc["blocks"]:
        tag = f"[¶{b['index']}]"
        hints = []
        if b.get("heading"):
            hints.append("HEADING")
        if b.get("in_table"):
            hints.append(f"TABLE{b['table_index']}:R{b['row']}C{b['cell']}")
        if b.get("highlight_spans"):
            hints.append("HIGHLIGHT")
        if b.get("comment_spans"):
            hints.append("COMMENT")
        suffix = ("  <" + " ".join(hints) + ">") if hints else ""
        lines.append(f"{tag}{suffix} {b['text']}")
        for s in b.get("highlight_spans", []):
            lines.append(f"    [highlight:{','.join(s['colors'])}] «{s['text']}»")
        for s in b.get("comment_spans", []):
            lines.append(f"    [comment:{s['comment_id']}] «{s['text']}»")
    if doc.get("comments"):
        lines.append("")
        lines.append("# COMMENTS")
        for c in doc["comments"]:
            lines.append(f"- [{c['id']}] {c['author']} ({c['date']}): {c['text']}")
    for part in doc.get("headers", []) + doc.get("footers", []):
        lines.append("")
        lines.append(f"# {part['part']}")
        lines.extend("  " + p for p in part["paragraphs"])
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Read .docx with the standard library")
    ap.add_argument("--docx", required=True)
    ap.add_argument("--out", required=True, help="output document.json")
    ap.add_argument("--text-out", default="", help="optional readable text dump")
    args = ap.parse_args(argv)
    doc = parse_docx(args.docx)
    write_json(args.out, doc)
    if args.text_out:
        Path(args.text_out).write_text(render_text(doc), encoding="utf-8")
    print(
        f"docx ok: {doc['filename']} blocks={doc['block_count']} "
        f"comments={len(doc['comments'])} highlights={sum(len(b['highlight_spans']) for b in doc['blocks'])}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
