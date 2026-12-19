#!/usr/bin/env python3
"""Build the candidate list with context cards from document.json + case JSON.

Sources (merged by candidate id):
  * case JSON `candidate_groups` (multiple highlighted ordinals -> one candidate)
  * case JSON candidate lists (candidates / candidate_list / script_candidates ...)
  * Word comments that mention a candidate id
  * candidate-list tables / list lines inside the Word document
  * yellow highlight spans (aligned by comment id, anchor text, or document order)
  * optional work/manual_candidates.json (agent-written override when needed)

Usage: python3 extract_candidates.py --work /app/work [--yellow-only]
Writes work/candidates.json and work/candidates.md.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from auditlib import (
    candidate_id_pattern,
    clip,
    find_span,
    norm,
    norm_quotes,
    natural_id_key,
    read_json,
    sentence_at,
    write_json,
)
from feature_hints import hints

ID_RE = candidate_id_pattern()
LIST_KEYS = [
    "candidates", "candidate_list", "script_candidates", "script_candidate_list",
    "flagged_candidates", "candidate_items", "items",
]


def extract_ids(text: str) -> list[str]:
    out = []
    for m in ID_RE.finditer(text or ""):
        cid = f"{m.group(1)}-{m.group(2)}"
        if cid not in out:
            out.append(cid)
    return out


def strip_ws_span(block_text: str, start: int, end: int) -> tuple[int, int]:
    if start < 0 or end < 0:
        return start, end
    while start < end and block_text[start].isspace():
        start += 1
    while end > start and block_text[end - 1].isspace():
        end -= 1
    return start, end


def locate(blocks: list[dict], needle: str, exclude=(), prefer_non_table=True) -> tuple[int, int, int]:
    """Find needle in blocks; returns (block_index, start, end) or (-1,-1,-1)."""
    if not needle:
        return -1, -1, -1
    order = list(range(len(blocks)))
    if prefer_non_table:
        order = [i for i in order if not blocks[i].get("in_table")] + [
            i for i in order if blocks[i].get("in_table")
        ]
    for i in order:
        if i in exclude:
            continue
        text = blocks[i].get("text", "")
        sp = find_span(text, needle)
        if sp["start"] >= 0:
            return i, sp["start"], sp["end"]
    return -1, -1, -1


def table_rows(blocks: list[dict]) -> list[dict]:
    """Reconstruct table rows from blocks (in_table blocks keep row/cell)."""
    rows: dict[tuple, dict] = {}
    for b in blocks:
        if not b.get("in_table"):
            continue
        key = (b.get("table_index"), b.get("row"))
        row = rows.setdefault(key, {"table_index": key[0], "row": key[1], "cells": {}})
        row["cells"][b.get("cell")] = (b.get("text") or "").strip()
    out = []
    for key in sorted(rows, key=lambda k: (k[0] if k[0] is not None else -1, k[1] if k[1] is not None else -1)):
        r = rows[key]
        r["cells_list"] = [r["cells"][k] for k in sorted(r["cells"])]
        r["text"] = " | ".join(r["cells_list"])
        out.append(r)
    return out


def guess_anchor_from_cells(cells: list[str], cid: str) -> str:
    others = [c for c in cells if c and not (ID_RE.fullmatch(c.strip()) or c.strip().startswith(cid))]
    if not others:
        return ""
    # Prefer a cell that contains a quoted fragment
    for c in others:
        m = re.search(r"[“\"「『]([^”\"」』]{2,80})[”\"」』]", c)
        if m:
            return m.group(1).strip()
    cand = others[0].strip()
    # strip leading "锚点：" etc.
    cand = re.sub(r"^(?:候选|锚点|原文|表达|触发(?:特征)?|形式特征|表达式)\s*[:：]\s*", "", cand)
    if len(cand) <= 120:
        return cand
    return ""


def parse_list_line(text: str) -> tuple[str, str, str]:
    """Parse a paragraph that looks like a candidate list entry: id, anchor hint, raw."""
    ids = extract_ids(text)
    if not ids:
        return "", "", ""
    cid = ids[0]
    m = ID_RE.search(text)
    before = text[: m.start()].strip()
    after = text[m.end():].strip()
    anchor = ""
    q = re.search(r"[“\"「『]([^”\"」』]{2,120})[”\"」』]", after)
    if q:
        anchor = q.group(1).strip()
    else:
        seg = re.split(r"[|｜；;。]", after, maxsplit=1)[0]
        seg = re.sub(r"^[\s:：\-—、.．)）\]】]+", "", seg).strip()
        # stop at a feature separator like "（" or "—"
        seg2 = re.split(r"\s*[（(]\s*(?:触发|特征|说明|类型|建议|形式)", seg, maxsplit=1)[0].strip()
        seg2 = re.split(r"\s+[—–-]{1,2}\s+", seg2, maxsplit=1)[0].strip()
        if 1 <= len(seg2) <= 100:
            anchor = seg2
    raw = text
    return cid, anchor, raw


def build_instances(blocks: list[dict], yellow_only: bool) -> list[dict]:
    spans = []
    for b in blocks:
        for s in b.get("highlight_spans", []):
            if yellow_only and not s.get("yellow"):
                continue
            st, en = strip_ws_span(b["text"], s["start"], s["end"])
            if en <= st:
                continue
            spans.append(
                {
                    "kind": "highlight",
                    "paragraph_index": b["index"],
                    "start": st,
                    "end": en,
                    "text": b["text"][st:en],
                    "colors": s.get("colors", []),
                    "comment_ids": s.get("comment_ids", []),
                    "raw_text": s.get("text", ""),
                }
            )
    # comment-anchored spans that do not overlap any highlight
    for b in blocks:
        for c in b.get("comment_spans", []):
            st, en = strip_ws_span(b["text"], c["start"], c["end"])
            if en <= st:
                continue
            overlap = any(
                s["paragraph_index"] == b["index"] and not (en <= s["start"] or st >= s["end"]) for s in spans
            )
            if overlap:
                for s in spans:
                    if s["paragraph_index"] == b["index"] and not (en <= s["start"] or st >= s["end"]):
                        if c["comment_id"] not in s["comment_ids"]:
                            s["comment_ids"].append(c["comment_id"])
                continue
            spans.append(
                {
                    "kind": "comment",
                    "paragraph_index": b["index"],
                    "start": st,
                    "end": en,
                    "text": b["text"][st:en],
                    "colors": [],
                    "comment_ids": [c["comment_id"]],
                    "raw_text": c.get("text", ""),
                }
            )
    spans.sort(key=lambda s: (s["paragraph_index"], s["start"]))
    return spans


def add_or_merge(defs: dict, cid: str, **kw):
    if not cid:
        return
    d = defs.setdefault(cid, {"id": cid, "sources": [], "anchor_hints": [], "features": [], "comments": []})
    for k, v in kw.items():
        if k == "source":
            if v and v not in d["sources"]:
                d["sources"].append(v)
        elif k == "anchor_hint":
            if v and v not in d["anchor_hints"]:
                d["anchor_hints"].append(v)
        elif k == "feature":
            if isinstance(v, list):
                for item in v:
                    if item and item not in d["features"]:
                        d["features"].append(item)
            elif v and v not in d["features"]:
                d["features"].append(v)
        elif k == "comment":
            if v and v not in d["comments"]:
                d["comments"].append(v)
        elif k == "raw" or k == "definition_raw":
            if v:
                d.setdefault("definition_raw", v)
        else:
            d[k] = v


def normalize_features(feats) -> list[str]:
    if not feats:
        return []
    if isinstance(feats, str):
        return [feats]
    if isinstance(feats, list):
        out = []
        for f in feats:
            if isinstance(f, str):
                out.append(f)
            elif isinstance(f, dict):
                for k in ("label", "name", "code", "description", "text", "特征"):
                    if f.get(k):
                        out.append(str(f[k]))
                        break
        return out
    return []


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--yellow-only", action="store_true", help="only yellow highlight spans count as candidate anchors")
    args = ap.parse_args(argv)

    work = Path(args.work)
    manifest = read_json(work / "input_manifest.json", {}) or {}
    doc = read_json(work / "document.json")
    if not doc:
        print("document.json missing: run read_docx.py first")
        return 2
    case = read_json(manifest.get("case_json", ""), {}) if manifest.get("case_json") else {}
    case = case if isinstance(case, dict) else {}
    blocks = doc.get("blocks", [])
    case_id = manifest.get("case_id") or case.get("case_id") or "CASE"
    warnings: list[str] = []

    # ---------------------------------------------------------- definitions
    defs: dict[str, dict] = {}

    # 1) case-level candidate lists
    for key in LIST_KEYS:
        raw_list = case.get(key)
        if isinstance(raw_list, dict):
            raw_list = raw_list.get("items") or raw_list.get("candidates") or []
        if not isinstance(raw_list, list):
            continue
        for item in raw_list:
            if isinstance(item, str):
                cid, anchor, raw = parse_list_line(item)
                if cid:
                    add_or_merge(defs, cid, source=f"case.{key}", anchor_hint=anchor, raw=raw)
                continue
            if not isinstance(item, dict):
                continue
            cid = str(
                item.get("id") or item.get("candidate_id") or item.get("number") or item.get("cid") or item.get("编号") or ""
            ).strip()
            if not cid:
                continue
            anchor = ""
            for k in ("anchor", "quote", "expression", "span", "text", "原文", "锚点", "候选表达"):
                if item.get(k):
                    anchor = str(item[k])
                    break
            feats = None
            for k in ("features", "feature", "trigger", "triggers", "形式特征", "触发特征", "observed_features"):
                if item.get(k):
                    feats = item[k]
                    break
            add_or_merge(
                defs,
                cid,
                source=f"case.{key}",
                anchor_hint=anchor,
                feature=normalize_features(feats),
                raw=json.dumps(item, ensure_ascii=False)[:400],
            )

    # 2) comments that mention candidate ids
    for c in doc.get("comments", []):
        ids = extract_ids(c.get("text", ""))
        for cid in ids:
            add_or_merge(
                defs,
                cid,
                source="comment",
                comment={"id": c.get("id"), "author": c.get("author"), "text": c.get("text", "")},
                raw=c.get("text", "")[:300],
            )

    # 3) candidate-list tables
    for row in table_rows(blocks):
        cells = row["cells_list"]
        if not cells:
            continue
        first = cells[0].strip()
        ids_here = extract_ids(first) if ID_RE.search(first) and len(ID_RE.findall(first)) == 1 else []
        if not ids_here and len(cells) > 1:
            # id may be in a later cell
            for idx, cell in enumerate(cells):
                if ID_RE.fullmatch(cell.strip()):
                    ids_here = extract_ids(cell)
                    break
        if not ids_here:
            continue
        cid = ids_here[0]
        anchor_guess = guess_anchor_from_cells(cells, cid)
        features_cell = cells[2] if len(cells) > 2 else ""
        add_or_merge(
            defs,
            cid,
            source="doc_table",
            anchor_hint=anchor_guess,
            feature=normalize_features(features_cell) if features_cell else [],
            raw=" | ".join(cells)[:400],
        )

    # 4) list-like paragraphs / inline markers
    for b in blocks:
        if b.get("in_table"):
            continue
        text = b.get("text", "")
        if not text:
            continue
        ids = extract_ids(text)
        if not ids:
            continue
        stripped = text.strip()
        plain = re.sub(r"^[\s\-*•·\d]*[.、)）]?\s*", "", stripped)
        looks_list = bool(
            re.match(r"^(?:候选|编号)?\s*" + ID_RE.pattern + r"[\s:：|\-—、.．]", plain)
            or re.match(r"^[【\[]\s*" + ID_RE.pattern + r"\s*[】\]]", plain)
            or stripped.startswith("【") or stripped.startswith("[")
        )
        if looks_list and len(ids) <= 3 and len(stripped) < 400:
            for cid in ids:
                cid_, anchor, raw = parse_list_line(stripped)
                add_or_merge(
                    defs,
                    cid,
                    source="doc_list",
                    anchor_hint=anchor if cid == cid_ else "",
                    raw=raw[:300],
                )
        elif len(ids) > 3 and all(re.match(r"^[【\[]", s.strip()) for s in re.findall(r"[【\[][^】\]]+[】\]]", stripped)):
            for cid in ids:
                add_or_merge(defs, cid, source="doc_marker", raw=stripped[:300])

    # 5) candidate_groups from case JSON (authoritative ids; anchors computed below)
    groups = case.get("candidate_groups") or []
    group_info: dict[str, dict] = {}
    group_instances: list[dict] = []
    for g in groups:
        if not isinstance(g, dict):
            continue
        gid = str(g.get("id") or g.get("candidate_id") or "").strip()
        member_list = g.get("members") or []
        if not gid or not member_list:
            continue
        anchor_para = str(g.get("paragraph_anchor") or "")
        target_block = -1
        if anchor_para:
            bi, _, _ = locate(blocks, anchor_para, prefer_non_table=False)
            target_block = bi
        if target_block < 0:
            # pick the paragraph containing the most members
            best, bestn = -1, 0
            for b in blocks:
                n = sum(1 for m in member_list if find_span(b.get("text", ""), m)["start"] >= 0)
                if n > bestn:
                    best, bestn = b["index"], n
            target_block = best
        if target_block < 0:
            warnings.append(f"group {gid}: no paragraph found for anchor/members")
            continue
        btext = blocks[target_block].get("text", "")
        spans = []
        missing = []
        for m in member_list:
            sp = find_span(btext, m)
            if sp["start"] >= 0:
                spans.append((sp["start"], sp["end"]))
            else:
                missing.append(m)
        if missing:
            warnings.append(f"group {gid}: members not found in ¶{target_block}: {missing}")
        if spans:
            st = min(s[0] for s in spans)
            en = max(s[1] for s in spans)
            inst = {
                "kind": "group",
                "paragraph_index": target_block,
                "start": st,
                "end": en,
                "text": btext[st:en],
                "colors": [],
                "comment_ids": [],
                "candidate_id": gid,
            }
            group_instances.append(inst)
            group_info[gid] = {
                "members": member_list,
                "scope": g.get("scope", ""),
                "label_on": g.get("label_on", "first_member"),
                "reference_boundary": g.get("reference_boundary", ""),
                "paragraph_anchor": anchor_para,
            }
            add_or_merge(
                defs,
                gid,
                source="case.candidate_groups",
                anchor_hint=member_list[0],
                raw=json.dumps(g, ensure_ascii=False)[:400],
            )

    # ---------------------------------------------------------- instances
    all_instances = build_instances(blocks, yellow_only=args.yellow_only)
    # Filter out instances fully inside a group span (group is one candidate)
    def in_group(inst) -> str:
        for gi in group_instances:
            if inst["paragraph_index"] == gi["paragraph_index"] and inst["start"] >= gi["start"] and inst["end"] <= gi["end"]:
                return gi["candidate_id"]
        return ""

    instances = []
    for inst in all_instances:
        gid = in_group(inst)
        if gid:
            for gi in group_instances:
                if gi["candidate_id"] == gid:
                    for cid_ in inst.get("comment_ids", []):
                        if cid_ not in gi["comment_ids"]:
                            gi["comment_ids"].append(cid_)
            continue
        instances.append(inst)
    # remove group instances' comment-only duplicates where the group already covers them
    instances = [i for i in instances if not any(
        gi["paragraph_index"] == i["paragraph_index"] and i["start"] >= gi["start"] and i["end"] <= gi["end"]
        for gi in group_instances
    )]

    # ---------------------------------------------------------- assignment
    defs_list = sorted(defs.values(), key=lambda d: natural_id_key(d["id"]))
    # ids mentioned by comments anchored to instances
    inst_comment_to_ids: dict[str, list[str]] = {}
    for c in doc.get("comments", []):
        inst_comment_to_ids[str(c.get("id"))] = extract_ids(c.get("text", ""))

    assigned: dict[str, dict] = {}  # cid -> {instance}
    used_instances: set[int] = set()

    # candidate groups are pre-assigned; group spans were already removed from instances
    for gi in group_instances:
        assigned[gi["candidate_id"]] = gi

    # 1) assign by comment id: entity id, or a candidate id mentioned in the anchored comment
    for d in defs_list:
        if d["id"] in assigned:
            continue
        for idx, inst in enumerate(instances):
            if idx in used_instances:
                continue
            if d["id"] in inst.get("comment_ids", []) or any(
                d["id"] in inst_comment_to_ids.get(str(cid_), []) for cid_ in inst.get("comment_ids", [])
            ):
                assigned[d["id"]] = inst
                used_instances.add(idx)
                d["id_source"] = "comment_anchor"
                break

    # 2) assign by anchor hint text matching an instance
    for d in defs_list:
        if d["id"] in assigned:
            continue
        hints_ = [h for h in d.get("anchor_hints", []) if h]
        for hint in hints_:
            nh = norm_quotes(hint)
            match_idx = -1
            for idx, inst in enumerate(instances):
                if idx in used_instances:
                    continue
                ni = norm_quotes(inst["text"])
                if ni and (ni == nh or nh in ni or ni in nh):
                    match_idx = idx
                    break
            if match_idx >= 0:
                assigned[d["id"]] = instances[match_idx]
                used_instances.add(match_idx)
                d["id_source"] = "anchor_text"
                break

    # 3) locate remaining definitions' anchor in the body (no highlight needed)
    for d in defs_list:
        if d["id"] in assigned:
            continue
        for hint in d.get("anchor_hints", []):
            if not hint:
                continue
            bi, st, en = locate(blocks, hint)
            if bi >= 0:
                d_text = blocks[bi]["text"]
                st, en = strip_ws_span(d_text, st, en)
                assigned[d["id"]] = {
                    "kind": "body_text",
                    "paragraph_index": blocks[bi]["index"],
                    "start": st,
                    "end": en,
                    "text": d_text[st:en],
                    "colors": [],
                    "comment_ids": [],
                }
                d["id_source"] = "anchor_in_body"
                break

    # 4) align remaining instances and definitions by document order
    remaining_defs = [d for d in defs_list if d["id"] not in assigned]
    remaining_inst = [instances[i] for i in range(len(instances)) if i not in used_instances]
    remaining_inst.sort(key=lambda s: (s["paragraph_index"], s["start"]))
    if remaining_defs and remaining_inst and len(remaining_defs) == len(remaining_inst):
        for d, inst in zip(remaining_defs, remaining_inst):
            assigned[d["id"]] = inst
            d["id_source"] = "order_alignment"
        remaining_defs = []
        remaining_inst = []
        warnings.append("aligned remaining candidate-list entries to remaining highlights by document order")
    elif remaining_defs or remaining_inst:
        # prefer matching defs with empty anchors to remaining instances one-to-one in order
        free_defs = [d for d in remaining_defs if not any(d.get("anchor_hints", []))]
        if free_defs and remaining_inst and len(free_defs) == len(remaining_inst):
            for d, inst in zip(free_defs, remaining_inst):
                assigned[d["id"]] = inst
                d["id_source"] = "order_alignment"
            remaining_defs = [d for d in remaining_defs if d["id"] not in assigned]
            remaining_inst = []
            warnings.append("aligned anchor-less candidate-list entries to highlights by document order")

    # 5) if there are no definitions at all, highlights become candidates in order
    if not defs_list and instances:
        for k, inst in enumerate(sorted(instances, key=lambda s: (s["paragraph_index"], s["start"])), start=1):
            cid = f"{case_id}-{k}"
            defs[cid] = {
                "id": cid,
                "sources": ["highlight_fallback"],
                "anchor_hints": [],
                "features": [],
                "comments": [],
                "id_source": "document_order",
            }
            assigned[cid] = inst
        defs_list = sorted(defs.values(), key=lambda d: natural_id_key(d["id"]))
        remaining_inst = []
        warnings.append("no candidate list found; assigned ids by highlight document order")

    unassigned_highlights = [
        {
            "paragraph_index": s["paragraph_index"],
            "text": s["text"],
            "kind": s["kind"],
            "colors": s.get("colors", []),
            "comment_ids": s.get("comment_ids", []),
        }
        for s in remaining_inst
    ]
    if remaining_inst:
        warnings.append(f"{len(remaining_inst)} marked span(s) did not map to candidate ids; review unassigned_highlights")
    if remaining_defs:
        warnings.append(
            "candidate ids without a located anchor: " + ", ".join(d["id"] for d in remaining_defs)
        )

    # ---------------------------------------------------------- build records
    comment_by_id = {str(c.get("id")): c for c in doc.get("comments", [])}
    candidates = []
    for d in defs_list:
        inst = assigned.get(d["id"])
        rec = {
            "id": d["id"],
            "quote": "",
            "paragraph_index": None,
            "paragraph_text": "",
            "sentence": "",
            "prev_sentence": "",
            "next_sentence": "",
            "prev_paragraph": "",
            "next_paragraph": "",
            "section_heading": "",
            "comments": [],
            "definitions": d.get("definition_raw", ""),
            "listed_features": d.get("features", []),
            "feature_hints": [],
            "highlight_colors": [],
            "sources": d.get("sources", []),
            "id_source": d.get("id_source", "unresolved"),
            "anchor_status": "unresolved",
        }
        if d["id"] in group_info:
            rec["group"] = group_info[d["id"]]
        if inst:
            bi = inst["paragraph_index"]
            b = blocks[bi]
            btext = b.get("text", "")
            st, en = strip_ws_span(btext, inst["start"], inst["end"])
            rec["quote"] = btext[st:en]
            rec["paragraph_index"] = bi
            rec["paragraph_text"] = btext
            rec["anchor_status"] = "located"
            rec["paragraph_in_table"] = bool(b.get("in_table"))
            rec["highlight_colors"] = inst.get("colors", [])
            rec["anchor_kind"] = inst.get("kind", "")
            rec["anchor_start"] = st
            rec["anchor_end"] = en
            si = sentence_at(btext, rec["quote"])
            rec["sentence"] = si.get("sentence", "")
            rec["prev_sentence"] = si.get("prev_sentence", "")
            rec["next_sentence"] = si.get("next_sentence", "")
            rec["sentence_index"] = si.get("index", -1)
            if bi > 0:
                rec["prev_paragraph"] = clip(blocks[bi - 1].get("text", ""), 400)
            if bi + 1 < len(blocks):
                rec["next_paragraph"] = clip(blocks[bi + 1].get("text", ""), 400)
            for j in range(bi - 1, -1, -1):
                if blocks[j].get("heading") and blocks[j].get("text", "").strip():
                    rec["section_heading"] = blocks[j]["text"].strip()
                    break
            # comments: anchor comments + paragraph comments + comment definitions
            cids = []
            for cid_ in inst.get("comment_ids", []):
                if cid_ not in cids:
                    cids.append(cid_)
            for s in b.get("comment_spans", []):
                if s["comment_id"] not in cids:
                    cids.append(s["comment_id"])
            for cid_ in cids:
                c = comment_by_id.get(str(cid_))
                if c:
                    rec["comments"].append({"id": c.get("id"), "author": c.get("author"), "text": c.get("text", "")})
            for c in d.get("comments", []):
                if not any(x.get("id") == c.get("id") for x in rec["comments"]):
                    rec["comments"].append(c)
            rec["feature_hints"] = hints(rec["quote"])
            rec["sentence_hints"] = hints(rec["sentence"])
        else:
            if d.get("comments"):
                rec["comments"] = d["comments"]
        candidates.append(rec)

    # manual override
    manual = read_json(work / "manual_candidates.json")
    if isinstance(manual, list) and manual:
        by_id = {c["id"]: c for c in candidates}
        for m in manual:
            if not isinstance(m, dict) or not m.get("id"):
                continue
            cid = str(m["id"])
            quote = str(m.get("quote") or m.get("anchor") or "")
            para_idx = m.get("paragraph_index")
            bi, st, en = -1, -1, -1
            if para_idx is not None and 0 <= int(para_idx) < len(blocks):
                btext = blocks[int(para_idx)].get("text", "")
                sp = find_span(btext, quote)
                if sp["start"] >= 0:
                    bi, st, en = int(para_idx), sp["start"], sp["end"]
            if bi < 0:
                bi, st, en = locate(blocks, quote)
            if bi < 0:
                warnings.append(f"manual candidate {cid}: quote not located: {quote[:60]}")
                continue
            btext = blocks[bi]["text"]
            st, en = strip_ws_span(btext, st, en)
            rec = by_id.get(cid) or {
                "id": cid,
                "sources": ["manual"],
                "listed_features": [],
                "feature_hints": [],
                "highlight_colors": [],
                "comments": [],
                "definitions": "",
                "id_source": "manual",
            }
            rec.update(
                {
                    "quote": btext[st:en],
                    "paragraph_index": bi,
                    "paragraph_text": btext,
                    "anchor_status": "located",
                    "sentence": sentence_at(btext, btext[st:en]).get("sentence", ""),
                    "prev_sentence": sentence_at(btext, btext[st:en]).get("prev_sentence", ""),
                    "next_sentence": sentence_at(btext, btext[st:en]).get("next_sentence", ""),
                    "prev_paragraph": clip(blocks[bi - 1].get("text", ""), 400) if bi > 0 else "",
                    "next_paragraph": clip(blocks[bi + 1].get("text", ""), 400) if bi + 1 < len(blocks) else "",
                    "feature_hints": hints(btext[st:en]),
                }
            )
            if m.get("members"):
                rec["group"] = {"members": m["members"], "scope": m.get("scope", ""), "label_on": m.get("label_on", "first_member")}
            if not rec.get("section_heading"):
                for j in range(bi - 1, -1, -1):
                    if blocks[j].get("heading") and blocks[j].get("text", "").strip():
                        rec["section_heading"] = blocks[j]["text"].strip()
                        break
            by_id[cid] = rec
            if not any(c["id"] == cid for c in candidates):
                candidates.append(rec)
        candidates = sorted(by_id.values(), key=lambda c: natural_id_key(c["id"]))

    # unresolved candidates: keep, but clearly flag (agent must inspect document)
    for c in candidates:
        if c["anchor_status"] != "located":
            warnings.append(
                f"candidate {c['id']}: anchor not located automatically; inspect document.txt and add "
                f"work/manual_candidates.json if needed (definition: {clip(c.get('definitions',''),80)})"
            )

    # ---------------------------------------------------------- scope attach
    scope = read_json(work / "scope.json", {}) or {}
    for c in candidates:
        pi = c.get("paragraph_index")
        hits = []
        if pi is not None:
            for st in scope.get("statements", []):
                if st["paragraph_index"] == pi:
                    hits.append(st)
                elif abs(st["paragraph_index"] - pi) <= 1:
                    hits.append(st)
            for lp in scope.get("lock_marker_paragraphs", []):
                if lp["paragraph_index"] == pi:
                    c["lock_marker"] = lp["text"]
        c["nearby_scope_statements"] = [
            {"paragraph_index": st["paragraph_index"], "text": clip(st["text"], 200)} for st in hits
        ]

    out = {
        "case_id": case_id,
        "document": {"filename": doc.get("filename"), "sha256": doc.get("sha256"), "block_count": doc.get("block_count")},
        "candidate_count": len(candidates),
        "candidates": candidates,
        "unassigned_highlights": unassigned_highlights,
        "warnings": warnings,
        "scope": {
            "statement_count": scope.get("statement_count", 0),
            "statements": scope.get("statements", []),
            "lock_marker_paragraphs": scope.get("lock_marker_paragraphs", []),
            "numeric_paragraph_locks": scope.get("numeric_paragraph_locks", []),
        },
        "candidate_groups": [group_info[k] | {"id": k} for k in group_info],
    }
    write_json(work / "candidates.json", out)
    write_json(work / "candidates.json", out)  # idempotent

    # ---------------------------------------------------------- markdown cards
    lines = [
        f"# Candidate context cards — {case_id}",
        f"- document: {doc.get('filename')} (sha256 {str(doc.get('sha256'))[:16]}…)",
        f"- candidates: {len(candidates)}  warnings: {len(warnings)}",
        "",
    ]
    if scope.get("statements"):
        lines.append("## Author scope / lock statements (raw evidence; interpret before judging)")
        for st in scope["statements"]:
            lines.append(f"- [¶{st['paragraph_index']}] {st['text']}")
        lines.append("")
    if group_info:
        lines.append("## Candidate groups (one id = all listed ordinals in one paragraph)")
        for gid, gi in group_info.items():
            lines.append(
                f"- {gid}: members={gi['members']}; label_on={gi['label_on']}; "
                f"scope={gi['scope']}; boundary={gi['reference_boundary']}"
            )
        lines.append("")
    if warnings:
        lines.append("## Warnings / review points")
        for w in warnings:
            lines.append(f"- {w}")
        lines.append("")
    for c in candidates:
        lines.append(f"## {c['id']}")
        lines.append(f"- anchor: «{c['quote']}»  (¶{c['paragraph_index']}, {c.get('anchor_kind','')}, source={','.join(c.get('sources',[]))})")
        if c.get("group"):
            lines.append(f"- group: {json.dumps(c['group'], ensure_ascii=False)}")
        lines.append(f"- section: {c.get('section_heading','')}")
        lines.append(f"- paragraph: {clip(c.get('paragraph_text',''), 600)}")
        lines.append(f"- sentence: {clip(c.get('sentence',''), 300)}")
        lines.append(f"- prev sentence: {clip(c.get('prev_sentence',''), 200)}")
        lines.append(f"- next sentence: {clip(c.get('next_sentence',''), 200)}")
        lines.append(f"- prev paragraph: {clip(c.get('prev_paragraph',''), 200)}")
        lines.append(f"- next paragraph: {clip(c.get('next_paragraph',''), 200)}")
        if c.get("comments"):
            for cm in c["comments"]:
                lines.append(f"- comment[{cm.get('id')}] {cm.get('author','')}: {clip(cm.get('text',''), 300)}")
        if c.get("highlight_colors"):
            lines.append(f"- highlight: {', '.join(c['highlight_colors'])}")
        if c.get("feature_hints"):
            lines.append(
                "- surface hints (form only, NOT a verdict): "
                + "; ".join(f"{h['code']}={h['label']}" for h in c["feature_hints"])
            )
        if c.get("listed_features"):
            lines.append(f"- script-listed features: {c['listed_features']}")
        if c.get("lock_marker"):
            lines.append(f"- lock marker: {clip(c['lock_marker'], 160)}")
        if c.get("nearby_scope_statements"):
            lines.append("- nearby scope statements: " + " || ".join(
                f"¶{s['paragraph_index']}:{clip(s['text'],120)}" for s in c["nearby_scope_statements"]
            ))
        lines.append("")
    (work / "candidates.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"candidates: {len(candidates)}")
    for c in candidates:
        print(
            f"  {c['id']:8s} ¶{str(c['paragraph_index']):>4s} «{clip(c['quote'], 34)}» "
            f"sources={','.join(c.get('sources', []))} id_source={c['id_source']}"
        )
    if warnings:
        print("warnings:")
        for w in warnings:
            print("  -", w)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
