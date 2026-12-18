#!/usr/bin/env python3
"""Validate the benchmark design authored by the Agent:
work/items.json, work/reference_answers.json, work/anchors.json, work/submissions.json.

  python3 check_design.py --work /app/work

Checks observability of anchors, source-grounded must-include points (verbatim quotes),
coverage of must-include points by reference answers, acceptable-variant / substantive-error
lists, no fabricated numbers in reference answers, provided submissions preserved verbatim,
and calibration-submission requirements when no official submissions were supplied.
Writes work/design_validation.json and exits 2 on errors.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bmlib as B

OBS_CUES = ("text", "answer", "section", "paragraph", "sentence", "citation", "quote", "number",
            "table", "figure", "reference", "contains", "lists", "states", "states ", "shows",
            "mentions", "includes", "has ", "no ", "every", "each", "all ", "within", "the ",
            "文本", "段落", "小节", "引用", "数字", "表", "图", "句", "包含", "列出", "没有", "每个", "全部", "在")
LIST_REF_RE = re.compile(r"(?m)(?:^\s*\d{1,2}[.)、]\s)|(?:Section|Figure|Table|Fig\.|Eq\.|§|Step)\s*\d{1,2}")


def stray_numbers(text, allowed_text):
    cleaned = LIST_REF_RE.sub(" ", text or "")
    nums = B.numbers_in(cleaned)
    allowed = B.numbers_in(allowed_text or "")
    return sorted(n for n in nums if n not in allowed)


def load_json(work, name, key=None):
    obj = B.read_json(work / name)
    if obj is None:
        return None
    if key and isinstance(obj, dict):
        return obj.get(key, [])
    return obj


def validate_design(work: Path):
    inputs = B.read_json(work / "inputs.json")
    if not inputs:
        return ["work/inputs.json missing; run ingest.py first"], [], {}
    src_blocks = B.read_json(work / "source_blocks.json", []) or []
    src_idx = {b["locator"]: b for b in src_blocks}
    src_all_text = "\n".join(b["text"] for b in src_blocks)
    config = inputs["config"]
    items_doc = B.read_json(work / "items.json")
    ref_doc = B.read_json(work / "reference_answers.json")
    anchors_doc = B.read_json(work / "anchors.json")
    subs_doc = B.read_json(work / "submissions.json")
    errs, warns = [], []
    items = (items_doc or {}).get("items", []) if isinstance(items_doc, dict) else (items_doc or [])
    answers = (ref_doc or {}).get("answers", []) if isinstance(ref_doc, dict) else (ref_doc or [])
    dims_anchor = (anchors_doc or {}).get("dimensions", []) if isinstance(anchors_doc, dict) else []
    subs = (subs_doc or {}).get("submissions", []) if isinstance(subs_doc, dict) else (subs_doc or [])
    if not items_doc:
        errs.append("work/items.json missing: author the benchmark item set (see reference/design_schema.md)")
    if not ref_doc:
        errs.append("work/reference_answers.json missing")
    if not anchors_doc:
        errs.append("work/anchors.json missing")
    if not subs_doc:
        errs.append("work/submissions.json missing")
    if errs:
        return errs, warns, {"items": 0, "answers": 0, "dimensions": 0, "submissions": 0}

    # ---------------- items
    required = config.get("item_count")
    provided_ids = [it["item_id"] for it in inputs.get("provided_items", [])]
    if required is not None and len(items) < int(required):
        errs.append(f"items: {len(items)} items authored but the brief requires {required}")
    if provided_ids:
        miss = [i for i in provided_ids if i not in {it.get("item_id") for it in items}]
        if miss:
            errs.append(f"items: provided task ids missing from work/items.json: {miss}")
        if len(items) < len(provided_ids):
            errs.append("items: fewer items than provided tasks")
    if not provided_ids and required is None and len(items) < 2:
        errs.append(f"items: at least 2 items are required when no item count is given (got {len(items)})")
    item_by_id = {}
    for it in items:
        iid = it.get("item_id")
        if not iid or iid in item_by_id:
            errs.append(f"items: missing or duplicate item_id {iid!r}")
            continue
        item_by_id[iid] = it
        for f, minlen in (("prompt", 60), ("type", 2), ("difficulty", 2), ("completion_rule", 20)):
            v = it.get(f)
            if not isinstance(v, str) or len(v.strip()) < minlen:
                errs.append(f"item {iid}: '{f}' missing or too short (>={minlen} chars)")
        if not str(it.get("source_fidelity", "")).strip():
            errs.append(f"item {iid}: source_fidelity rule is required (how facts/numbers/citations must stay faithful)")
        mi = it.get("must_include")
        if not isinstance(mi, list) or len(mi) < 2:
            errs.append(f"item {iid}: must_include needs >=2 required points")
            mi = []
        for j, m in enumerate(mi):
            if not isinstance(m, dict) or len(str(m.get("point", "")).strip()) < 8:
                errs.append(f"item {iid}: must_include[{j}] needs a concrete point")
                continue
            ev = m.get("evidence")
            if not isinstance(ev, list) or not ev:
                errs.append(f"item {iid}: must_include[{j}] needs source evidence (locator+quote)")
                continue
            for k, e in enumerate(ev):
                b = src_idx.get(e.get("locator"))
                if not b:
                    errs.append(f"item {iid}: must_include[{j}].evidence[{k}] unknown locator {e.get('locator')!r}")
                    continue
                q = e.get("quote")
                if not isinstance(q, str) or len(q.strip()) < 8 or not B.find_quote(b["text"], q):
                    errs.append(f"item {iid}: must_include[{j}].evidence[{k}] quote not verbatim in {e.get('locator')}")
        av = it.get("acceptable_variants")
        if not isinstance(av, list) or not av or any(not isinstance(x, str) or len(x.strip()) < 10 for x in av):
            errs.append(f"item {iid}: acceptable_variants needs >=1 concrete variant (>=10 chars each)")
        fe = it.get("forbidden_errors")
        if not isinstance(fe, list) or not fe or any(not isinstance(x, str) or len(x.strip()) < 6 for x in fe):
            errs.append(f"item {iid}: forbidden_errors needs >=1 concrete substantive error")
        refs = it.get("input_refs")
        if not isinstance(refs, list) or not refs:
            errs.append(f"item {iid}: input_refs must list the material locators (SRC:...) the item depends on")
        else:
            for r in refs:
                if r not in src_idx:
                    errs.append(f"item {iid}: input_refs locator {r!r} not found")
        if src_blocks and it.get("prompt") and not any(r in it.get("prompt", "") for r in refs or []):
            warns.append(f"item {iid}: prompt does not mention any input locator; make sure it names the supplied material/section")
    if src_blocks and not src_idx:
        errs.append("no source blocks available")

    # ---------------- reference answers
    answers_by_item = {}
    for a in answers:
        aid, iid = a.get("answer_id"), a.get("item_id")
        if not aid or not iid:
            errs.append("reference_answers: answer_id and item_id are required")
            continue
        if iid not in item_by_id:
            errs.append(f"reference answer {aid}: unknown item_id {iid}")
            continue
        answers_by_item.setdefault(iid, []).append(a)
        kind = a.get("kind")
        if kind not in ("primary", "acceptable_variant"):
            errs.append(f"reference answer {aid}: kind must be primary|acceptable_variant")
        text = a.get("text")
        if not isinstance(text, str) or len(text.strip()) < 100:
            errs.append(f"reference answer {aid}: text must be a complete answer (>=100 chars)")
            text = ""
        cites = a.get("citations")
        if not isinstance(cites, list) or not cites:
            errs.append(f"reference answer {aid}: citations must include >=1 {locator, quote} grounded in the material")
        else:
            for j, c in enumerate(cites):
                b = src_idx.get(c.get("locator"))
                if not b:
                    errs.append(f"reference answer {aid}: citation[{j}] unknown locator {c.get('locator')!r}")
                    continue
                if not isinstance(c.get("quote"), str) or not B.find_quote(b["text"], c["quote"]):
                    errs.append(f"reference answer {aid}: citation[{j}] quote not verbatim in {c.get('locator')}")
        vn = a.get("variation_notes")
        if not isinstance(vn, list) or not vn or any(len(str(x).strip()) < 8 for x in vn):
            errs.append(f"reference answer {aid}: variation_notes must say what may vary without penalty")
        se = a.get("substantive_errors")
        if not isinstance(se, list) or not se:
            errs.append(f"reference answer {aid}: substantive_errors must separate unacceptable errors from style")
        else:
            for j, e in enumerate(se):
                if not isinstance(e, dict) or len(str(e.get("error", "")).strip()) < 6 or len(str(e.get("why", "")).strip()) < 8:
                    errs.append(f"reference answer {aid}: substantive_errors[{j}] needs error + why")
        covered = set(a.get("covers_must_include") or [])
        pts = {m.get("point") for m in item_by_id[iid].get("must_include", []) if isinstance(m, dict)}
        if covered != pts:
            errs.append(f"reference answer {aid}: covers_must_include does not equal the item's must_include points "
                        f"(missing={sorted(pts - covered)[:3]}, extra={sorted(covered - pts)[:3]})")
        if text:
            stray = stray_numbers(text, src_all_text)
            if stray:
                errs.append(f"reference answer {aid}: introduces numbers not present in the supplied material: {stray}")
    for iid in item_by_id:
        group = answers_by_item.get(iid, [])
        if not any(a.get("kind") == "primary" for a in group):
            errs.append(f"item {iid}: needs >=1 primary reference answer")
    if len(item_by_id) and len(answers) and not any(a.get("kind") == "acceptable_variant" for a in answers):
        warns.append("no acceptable_variant answer anywhere: add at least one variant for an item to show legit variation is accepted")

    # ---------------- anchors
    scale = config["score_scale"]
    dims = config["dimensions"]
    if anchors_doc.get("version") in (None, ""):
        errs.append("anchors: version is required (e.g. anchors-v1)")
    if isinstance(anchors_doc.get("score_scale"), dict):
        if (anchors_doc["score_scale"].get("min"), anchors_doc["score_scale"].get("max")) != (scale["min"], scale["max"]):
            errs.append(f"anchors: score_scale {anchors_doc['score_scale']} != config {scale}")
    else:
        errs.append("anchors: score_scale {min,max} is required and must match the config")
    seen_dims = {}
    for d in dims_anchor:
        dn = d.get("dimension")
        if not dn:
            errs.append("anchors: dimension entry missing 'dimension'")
            continue
        seen_dims[dn] = d
        if len(str(d.get("definition", "")).strip()) < 20:
            errs.append(f"anchors: dimension {dn} needs a definition (>=20 chars)")
        levels = d.get("levels")
        if not isinstance(levels, list):
            errs.append(f"anchors: dimension {dn} levels must be a list covering {scale['min']}..{scale['max']}")
            continue
        lv = {}
        for x in levels:
            if not isinstance(x, dict):
                errs.append(f"anchors: dimension {dn} has a non-object level")
                continue
            try:
                n = int(x.get("level"))
            except Exception:
                errs.append(f"anchors: dimension {dn} level {x.get('level')!r} is not an integer")
                continue
            lv[n] = x
            obs = str(x.get("observable", "")).strip()
            if len(obs) < 25:
                errs.append(f"anchors: {dn} level {n} observable must describe an observable phenomenon (>=25 chars)")
            elif not any(c in obs.lower() for c in OBS_CUES):
                errs.append(f"anchors: {dn} level {n} observable is not written as an observable text phenomenon: {obs[:60]!r}")
            if len(str(x.get("example", "")).strip()) < 10:
                errs.append(f"anchors: {dn} level {n} needs an example (>=10 chars)")
        want = set(range(scale["min"], scale["max"] + 1))
        if set(lv) != want:
            errs.append(f"anchors: {dn} levels {sorted(lv)} != required {sorted(want)}")
        w = d.get("weight")
        if w is not None and (not isinstance(w, (int, float)) or w <= 0):
            errs.append(f"anchors: {dn} weight must be positive")
    missing_dims = [d for d in dims if d not in seen_dims]
    if missing_dims:
        errs.append(f"anchors: missing dimensions {missing_dims} (config dimensions: {dims})")
    extra_dims = [d for d in seen_dims if d not in dims]
    if extra_dims:
        errs.append(f"anchors: extra dimensions not in config: {extra_dims}")
    dp = str(anchors_doc.get("disagreement_policy", ""))
    if len(dp) < 30 or not any(x in dp.lower() for x in ("2", "two", "一档", "major", ">= 2", ">=2", "超过一档")):
        errs.append("anchors: disagreement_policy must state how disagreements of more than one level are adjudicated")
    rp = str(anchors_doc.get("revision_policy", ""))
    if len(rp) < 30 or not any(x in rp.lower() for x in ("anchor", "锚点")) or \
       not any(x in rp.lower() for x in ("version", "next", "下一版", "修订锚点", "revise the anchor", "rubric")):
        errs.append("anchors: revision_policy must say that anchor defects trigger a revised anchor version (not a score change)")

    # ---------------- submissions
    provided = inputs.get("provided_submissions", [])
    sub_by_id = {}
    for s in subs:
        sid = s.get("submission_id")
        if not sid or sid in sub_by_id:
            errs.append(f"submissions: missing or duplicate submission_id {sid!r}")
            continue
        sub_by_id[sid] = s
        if len(str(s.get("text", "")).strip()) < 40:
            errs.append(f"submission {sid}: text is empty or too short (<40 chars)")
        if s.get("item_id") not in item_by_id:
            errs.append(f"submission {sid}: item_id {s.get('item_id')!r} is not an authored item")
        if s.get("source") not in ("provided", "calibration"):
            errs.append(f"submission {sid}: source must be provided|calibration")
    for ps in provided:
        sid = ps["submission_id"]
        if sid not in sub_by_id:
            errs.append(f"submissions: provided submission {sid} is missing from work/submissions.json (must be preserved)")
            continue
        if B.norm_ws(sub_by_id[sid].get("text", "")) != B.norm_ws(ps.get("text", "")):
            errs.append(f"submissions: provided submission {sid} text was altered")
        if sub_by_id[sid].get("source") != "provided":
            errs.append(f"submissions: provided submission {sid} must keep source=provided")
        if ps.get("item_id") and sub_by_id[sid].get("item_id") != ps["item_id"]:
            errs.append(f"submissions: provided submission {sid} item_id changed")
    if not provided:
        for iid in item_by_id:
            group = [s for s in subs if s.get("item_id") == iid]
            if len(group) < 2:
                errs.append(f"submissions: no official submissions were supplied, so each item needs >=2 calibration "
                            f"submissions to exercise the anchors (item {iid} has {len(group)})")
            elif not any(s.get("source") == "calibration" for s in group):
                errs.append(f"submissions: item {iid} calibration submissions must be labelled source=calibration")
    stats = {"items": len(item_by_id), "answers": len(answers),
             "acceptable_variants": sum(1 for a in answers if a.get("kind") == "acceptable_variant"),
             "dimensions": len(seen_dims), "levels_per_dimension": len(range(scale["min"], scale["max"] + 1)),
             "submissions": len(sub_by_id),
             "provided_submissions": len(provided),
             "calibration_submissions": sum(1 for s in subs if s.get("source") == "calibration"),
             "source_blocks": len(src_blocks)}
    return errs, warns, stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    errs, warns, stats = validate_design(Path(args.work))
    B.write_json(Path(args.work) / "design_validation.json",
                 {"valid": not errs, "errors": errs, "warnings": warns, "stats": stats, "generated_at": B.now()})
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    for w in warns:
        print("WARN:", w)
    for e in errs:
        print("ERROR:", e)
    print("DESIGN " + ("PASS" if not errs else f"FAIL ({len(errs)} errors)"))
    sys.exit(0 if not errs else 2)


if __name__ == "__main__":
    main()
