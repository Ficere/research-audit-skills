#!/usr/bin/env python3
"""Hard gates for per-candidate judgments.

Checks (errors block assembly):
  * case_id present and consistent with the extracted candidates
  * every candidate id covered exactly once, no extra / out-of-scope ids
  * verdict is strictly one of 应修改 / 应保留 (keep/revise accepted and normalised)
  * observed_features / context_function / handling non-empty
  * evidence quote is verbatim (normalised) in the candidate's own context
    (candidate paragraph, adjacent paragraphs, section heading or anchored comment)
  * evidence carries a locator (paragraph/sentence reference)
  * revise items state what must be preserved (protected_content or handling wording)
  * keep items do not instruct deletion
  * explicit lock-marker paragraphs cannot be revised

Usage: python3 validate_judgments.py --work /app/work [--file work/judgments.json]
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from auditlib import clip, norm_quotes, quote_in_source, read_json, write_json

REVISE = {"应修改", "修改", "需修改", "revise", "edit", "change", "modify"}
KEEP = {"应保留", "保留", "保留原文", "不改", "无需修改", "不修改", "keep", "retain", "no_change"}
PRESERVE_WORDS = ["保留", "不变", "其余不动", "其余不改", "其余保持", "不删除", "不削弱", "维持", "保留原文", "原意不变"]
LOCATOR_RE = re.compile(r"¶|段|句|§|章节|行|小节|paragraph|sentence|sec\.", re.I)


def as_list(v):
    if v is None:
        return []
    if isinstance(v, list):
        return v
    return [v]


def clean_text(v) -> str:
    if v is None:
        return ""
    if isinstance(v, (list, tuple)):
        return "；".join(str(x) for x in v if str(x).strip())
    if isinstance(v, dict):
        return json.dumps(v, ensure_ascii=False)
    return str(v).strip()


def norm_verdict(v) -> str:
    s = clean_text(v).strip().lower() if isinstance(v, str) else clean_text(v).strip()
    raw = clean_text(v).strip()
    if raw in REVISE or s in REVISE:
        return "应修改"
    if raw in KEEP or s in KEEP:
        return "应保留"
    return ""


def normalise_judgments(data) -> tuple[str, list[dict], dict]:
    meta = {}
    if isinstance(data, list):
        return "", data, meta
    if not isinstance(data, dict):
        return "", [], meta
    for k in ("case_id", "caseId", "案例编号"):
        if data.get(k):
            meta["case_id"] = str(data[k])
            break
    items = None
    for k in ("judgments", "judgements", "items", "candidates", "results", "results_list"):
        if isinstance(data.get(k), list):
            items = data[k]
            break
    if items is None and isinstance(data.get("result"), dict):
        for k in ("judgments", "judgements", "items", "candidates", "results"):
            if isinstance(data["result"].get(k), list):
                items = data["result"][k]
                break
    if items is None:
        items = []
    out = []
    for it in items:
        if not isinstance(it, dict):
            continue
        cid = str(it.get("id") or it.get("candidate_id") or it.get("candidateId") or it.get("编号") or "").strip()
        ev_raw = it.get("evidence")
        ev_items = []
        if isinstance(ev_raw, dict):
            ev_items = [ev_raw]
        elif isinstance(ev_raw, list):
            ev_items = ev_raw
        elif isinstance(ev_raw, str) and ev_raw.strip():
            ev_items = [{"quote": ev_raw}]
        # top-level quote/rationale/locator also accepted
        if not ev_items and (it.get("quote") or it.get("rationale") or it.get("locator")):
            ev_items = [
                {
                    "quote": it.get("quote", ""),
                    "locator": it.get("locator", ""),
                    "rationale": it.get("rationale", "") or it.get("why", "") or it.get("basis", ""),
                }
            ]
        ev = []
        for e in ev_items:
            if isinstance(e, str):
                ev.append({"quote": e, "locator": "", "rationale": ""})
            elif isinstance(e, dict):
                ev.append(
                    {
                        "quote": clean_text(e.get("quote") or e.get("原文") or e.get("text") or e.get("source_text") or ""),
                        "locator": clean_text(e.get("locator") or e.get("位置") or e.get("ref") or e.get("paragraph") or ""),
                        "rationale": clean_text(e.get("rationale") or e.get("why") or e.get("basis") or e.get("依据") or ""),
                    }
                )
        out.append(
            {
                "id": cid,
                "raw": it,
                "observed_features": as_list(it.get("observed_features") or it.get("features") or it.get("feature") or it.get("形式特征") or it.get("观察到的表达特征")),
                "verdict_raw": it.get("verdict") or it.get("judgment") or it.get("decision") or it.get("判断") or it.get("conclusion") or "",
                "context_function": clean_text(it.get("context_function") or it.get("function") or it.get("语境功能") or it.get("contextual_function") or ""),
                "evidence": ev,
                "handling": clean_text(it.get("handling") or it.get("handling_direction") or it.get("direction") or it.get("处理方向") or it.get("suggestion") or ""),
                "protected_content": as_list(it.get("protected_content") or it.get("protected") or it.get("must_preserve") or it.get("不可丢失信息")),
                "uncertainty": clean_text(it.get("uncertainty") or it.get("uncertain") or it.get("不确定性") or ""),
                "scope_note": clean_text(it.get("scope_note") or it.get("编辑边界") or ""),
            }
        )
    for k in ("scope_notes", "limitations", "uncertainties", "notes"):
        if data.get(k) is not None:
            meta[k] = data[k]
    return meta.get("case_id", ""), out, meta


def candidate_context_texts(cand: dict, blocks: list[dict], comments: list[dict]) -> dict:
    pi = cand.get("paragraph_index")
    ctx = []
    if pi is not None:
        for j in range(max(0, pi - 1), min(len(blocks), pi + 2)):
            ctx.append(blocks[j].get("text", ""))
        if cand.get("section_heading"):
            ctx.append(cand["section_heading"])
    ctx.append(cand.get("paragraph_text", ""))
    for c in cand.get("comments", []):
        ctx.append(c.get("text", ""))
    if cand.get("quote"):
        ctx.append(cand["quote"])
    wide = []
    if pi is not None:
        for j in range(max(0, pi - 8), min(len(blocks), pi + 9)):
            wide.append(blocks[j].get("text", ""))
    wide.extend(ctx)
    return {"near": [t for t in ctx if t], "wide": [t for t in wide if t]}


def validate(judgments_data, cand_data, doc, scope) -> dict:
    errors: list[str] = []
    warnings: list[str] = []
    case_id, items, meta = normalise_judgments(judgments_data)
    cands = cand_data.get("candidates", [])
    cand_ids = [c["id"] for c in cands]
    by_id = {c["id"]: c for c in cands}
    expected_case = cand_data.get("case_id", "")
    if not case_id:
        errors.append("case_id missing in judgments.json")
    elif expected_case and case_id != expected_case:
        errors.append(f"case_id mismatch: judgments={case_id} candidates={expected_case}")

    ids = [it["id"] for it in items]
    if len(ids) != len(set(ids)):
        dup = sorted({x for x in ids if ids.count(x) > 1})
        errors.append(f"duplicate candidate ids: {dup}")
    missing = [c for c in cand_ids if c not in set(ids)]
    extra = [x for x in ids if x not in set(cand_ids)]
    for m in missing:
        errors.append(f"missing candidate: {m}")
    for x in extra:
        errors.append(f"out-of-scope/unknown candidate id: {x} (candidates must not be extended beyond the given list)")

    # grouped candidate member ids must not appear as separate judgments
    for c in cands:
        g = c.get("group")
        if g:
            for m in g.get("members", []):
                member_id = m.strip().strip("，,。；;")
                if member_id in set(ids) and member_id != c["id"]:
                    errors.append(f"group {c['id']}: emitted member '{member_id}' as its own candidate")

    verdict_counts = {"应修改": 0, "应保留": 0}
    blocks = doc.get("blocks", [])
    for it in items:
        cid = it["id"]
        if cid not in by_id:
            continue
        cand = by_id[cid]
        # verdict
        v = norm_verdict(it["verdict_raw"])
        if not v:
            errors.append(f"{cid}: verdict must be exactly one of 应修改/应保留 (got {it['verdict_raw']!r})")
        else:
            verdict_counts[v] += 1
        # observed features
        feats = [clean_text(x) for x in it["observed_features"] if clean_text(x)]
        if not feats:
            errors.append(f"{cid}: observed_features is empty (must describe the observed expression form)")
        # context function
        if len(it["context_function"]) < 4:
            errors.append(f"{cid}: context_function missing or too short")
        # handling
        if len(it["handling"]) < 4:
            errors.append(f"{cid}: handling direction missing or too short")
        if v == "应修改":
            prot = [clean_text(x) for x in it["protected_content"] if clean_text(x)]
            if not prot and not any(w in it["handling"] for w in PRESERVE_WORDS):
                errors.append(
                    f"{cid}: revise judgment must state what must be preserved "
                    "(protected_content or wording such as 保留/不变 in handling)"
                )
            if re.search(r"^(全部删除|整段删除|改写全文|重写整段)", it["handling"]):
                errors.append(f"{cid}: handling must stay within the candidate, not rewrite/delete the whole passage")
        elif v == "应保留":
            if re.match(r"^(删除|删去|移除|去掉|弱化)", it["handling"]):
                errors.append(f"{cid}: keep judgment must not instruct deletion")
        # evidence
        ev = it["evidence"]
        if not ev:
            errors.append(f"{cid}: evidence missing (need at least one verbatim quote with locator)")
        ctx = candidate_context_texts(cand, blocks, doc.get("comments", []))
        for k, e in enumerate(ev):
            q = e.get("quote", "")
            if not q:
                errors.append(f"{cid}: evidence[{k}] quote empty")
                continue
            near = any(quote_in_source(q, t) for t in ctx["near"])
            wide = any(quote_in_source(q, t) for t in ctx["wide"])
            if not near and not wide:
                errors.append(
                    f"{cid}: evidence[{k}] quote is not in the candidate's paragraph / adjacent paragraphs / "
                    f"comment: «{clip(q, 40)}»"
                )
            elif not near:
                warnings.append(f"{cid}: evidence[{k}] quote only found within ±8 blocks, not immediate context")
            if not e.get("locator"):
                errors.append(f"{cid}: evidence[{k}] locator missing (e.g. ¶12 / 第2句)")
            elif not LOCATOR_RE.search(e["locator"]):
                warnings.append(f"{cid}: evidence[{k}] locator does not look like a paragraph/sentence reference: {e['locator']}")
            if not e.get("rationale"):
                warnings.append(f"{cid}: evidence[{k}] rationale empty")
        # explicit lock marker
        if cand.get("lock_marker") and v == "应修改":
            errors.append(f"{cid}: paragraph carries an explicit lock marker ({clip(cand['lock_marker'], 30)}); it cannot be revised")
        # nearby scope statements mentioning lock + revise -> warning
        if v == "应修改":
            for st in cand.get("nearby_scope_statements", []):
                if any(w in st.get("text", "") for w in ("锁定", "不得修改", "不得改", "禁止修改")):
                    warnings.append(
                        f"{cid}: nearby scope statement mentions lock/不得修改 (¶{st['paragraph_index']}); "
                        "confirm the candidate is in author scope"
                    )
        # a keep decision on a clearly out-of-scope item should say so
    # candidates without located anchors
    for c in cands:
        if c.get("anchor_status") != "located":
            warnings.append(f"{c['id']}: anchor was not located automatically; confirm the quote against document.txt")

    return {
        "ok": not errors,
        "case_id": case_id or expected_case,
        "counts": {
            "candidates": len(cands),
            "judgments": len(items),
            "missing": len(missing),
            "extra": len(extra),
            "verdicts": verdict_counts,
        },
        "errors": errors,
        "warnings": warnings,
        "covered_ids": sorted(set(ids) & set(cand_ids)),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--file", default="", help="judgments JSON path (default <work>/judgments.json)")
    args = ap.parse_args(argv)
    work = Path(args.work)
    cand_data = read_json(work / "candidates.json")
    doc = read_json(work / "document.json")
    scope = read_json(work / "scope.json", {}) or {}
    if not cand_data or not doc:
        print("missing candidates.json / document.json: run the extraction scripts first")
        return 2
    jf = Path(args.file) if args.file else work / "judgments.json"
    data = read_json(jf)
    if data is None:
        print(f"judgments file not found: {jf}")
        return 2
    res = validate(data, cand_data, doc, scope)
    write_json(work / "validation.json", res)
    print(f"validate: {'PASS' if res['ok'] else 'FAIL'}  judgments={res['counts']['judgments']}/{res['counts']['candidates']}  "
          f"verdicts={res['counts']['verdicts']}")
    for e in res["errors"]:
        print("  ERROR:", e)
    for w in res["warnings"]:
        print("  warn :", w)
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
