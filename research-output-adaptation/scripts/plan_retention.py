#!/usr/bin/env python3
"""Step 4: decide what the adaptation MUST keep, may compress, or may drop.

Reads `source_model.json` (+ optional `case_brief.json`) and writes
`retention_plan.json`: one decision per source sentence with a reason.

Rules (deterministic, no case hard-coding):
  * conclusions, limitations and result-bearing sentences -> keep (must preserve)
  * results are sentences carrying data atoms (numbers/units, citations, figure refs)
  * method sentences carrying sample/design information (n, age, duration, design
    terms, model system) -> keep; other method detail -> compress
  * background/introduction -> compress
  * boilerplate (acknowledgements, funding, conflicts, author contributions, data
    availability, reference list) -> drop

Every decision can be overridden by `retention_overrides.json` in the work dir:
  {"keep": ["B03.S5"], "compress": [...], "drop": [...],
   "extra_must_keep_terms": ["..."]}

Usage:
  python3 plan_retention.py --source /app/work/source_model.json --brief /app/work/case_brief.json \
      --overrides /app/work/retention_overrides.json --out /app/work/retention_plan.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SECTION_RULES = [
    ("abstract", r"abstract|summary|摘要|概要"),
    ("intro", r"introduction|background|引言|背景|研究背景"),
    ("methods", r"method|material|participant|study design|experimental design|protocol|方法|材料|对象"),
    ("results", r"result|finding|结果"),
    ("discussion", r"discussion|讨论"),
    ("limits", r"limitation|limitations|局限|不足|研究局限"),
    ("conclusion", r"conclusion|conclusions|significance|interpretation|结论|意义|总结"),
    ("refs", r"reference|bibliography|参考文献"),
    ("boiler", r"acknowledg|funding|conflict|competing interest|author contribution|data availability|"
               r"ethic|consent|supplementary|致谢|基金|资助|利益冲突|作者贡献|数据可用"),
]

RESULT_MARKERS = re.compile(
    r"increase|decrease|reduc|higher|lower|greater|less|improve|associat|correlat|compar|significant|"
    r"p\s*[<=>]|CI\b|odds|hazard|risk|effect|differ|declin|rise|rose|fell|fall|showed|show that|"
    r"升高|降低|增加|下降|显著|相关|关联|差异|改善|优于|劣于|相比", re.I)
CONCLUSION_MARKERS = re.compile(
    r"conclud|suggest|indicat|imply|in summary|overall|we (?:show|found|propose|believe)|"
    r"these (?:results|findings|data)|结论|提示|表明|说明|总之|综上", re.I)
LIMITATION_MARKERS = re.compile(
    r"limitation|limited|caveat|cannot|not (?:enough|able|significant)|small sample|single[- ]cent|"
    r"lack|further (?:study|research|work)|future|caution|generaliz|generaliz|external validity|"
    r"局限|不足|尚需|有待|仅|不能|无法|小样本|单中心|未来", re.I)
METHOD_MARKERS = re.compile(
    r"we (?:recruited|measured|assessed|collected|administered|randomized|randomised|analy[sz]ed|"
    r"conducted|included|used|performed)|participants were|samples were|data were|using|according to|"
    r"protocol|assay|questionnaire|follow[- ]up| recruited |纳入|采用|收集|检测|随访|随机", re.I)
SAMPLE_MARKERS = re.compile(
    r"\bn\s*=\s*\d|participants?|patients?|subjects?|adults?|children|mice|rats|cells?|samples?|recruit|"
    r"randomi[sz]ed|aged?\s|years? old|follow[- ]up|duration|weeks?|months?|"
    r"受试者|参与者|患者|动物|样本|例|名|年龄|随访|周期", re.I)
BOILER_MARKERS = re.compile(
    r"acknowledg|funding|funded by|conflict of interest|competing interests?|author contributions?|"
    r"data availability|ethics approval|informed consent|we thank|correspondence|supplementary|"
    r"致谢|基金|资助|利益冲突|作者贡献|数据可用|伦理审批|知情同意", re.I)
DESIGN_MARKERS = re.compile(
    r"single[- ]cent(?:er|re)|prospective|retrospective|observational|randomi[sz]ed|\bin vitro\b|"
    r"\bin vivo\b|in mice|in rats|in patients|healthy volunteers|cell line|animal model|pilot|"
    r"单中心|前瞻性|回顾性|观察性|随机|体外|体内|小鼠|患者|细胞系", re.I)


def classify_section(section: str) -> str:
    s = (section or "").strip().lower()
    for name, pat in SECTION_RULES:
        if re.search(pat, s, re.I):
            return name
    return "body"


def atom_kinds(sentence_id: str, atoms):
    n = [a for a in atoms["numbers"] if a["sentence"] == sentence_id]
    c = [a for a in atoms["citations"] if a["sentence"] == sentence_id]
    f = [a for a in atoms["figure_refs"] if a["sentence"] == sentence_id]
    return n, c, f


def decide_sentence(sid: str, text: str, section: str, atoms, hedge_by_sentence):
    nums, cits, figs = atom_kinds(sid, atoms)
    has_data = bool(nums or cits or figs)
    conds = [h for h in hedge_by_sentence.get(sid, []) if h["category"] == "conditions"]
    t = text.strip()

    if section in ("refs", "boiler"):
        return "drop", "boilerplate section (reference list / acknowledgements / funding)"
    if BOILER_MARKERS.search(t) and section not in ("limits", "conclusion") and not has_data:
        return "drop", "boilerplate sentence"
    if not t or len(t) < 2:
        return "drop", "empty/too short"

    if section == "limits":
        if has_data or LIMITATION_MARKERS.search(t) or len(t) > 40:
            return "keep", "limitation/condition limits the strength of the conclusions"
        return "compress", "short limitation lead-in"
    if section == "conclusion":
        if len(t) > 12:
            return "keep", "conclusion sentence"
        return "compress", "short conclusion lead-in"
    if section in ("results", "abstract", "discussion"):
        if has_data or RESULT_MARKERS.search(t) or CONCLUSION_MARKERS.search(t):
            return "keep", "result/conclusion with data, comparative claim or hedge"
        if section in ("abstract", "discussion") and LIMITATION_MARKERS.search(t) and len(t) > 30:
            return "keep", "caveat/limitation in abstract or discussion"
        if section == "abstract" and CONCLUSION_MARKERS.search(t) and len(t) > 30:
            return "keep", "abstract conclusion"
        return "compress", "result lead-in without data"
    if section == "methods":
        if SAMPLE_MARKERS.search(t) and (nums or DESIGN_MARKERS.search(t) or conds):
            return "keep", "sample/design info needed to judge the evidence"
        if DESIGN_MARKERS.search(t) and nums:
            return "keep", "design/model condition with data"
        if DESIGN_MARKERS.search(t) and len(t) > 12:
            return "keep", "design/model condition needed to judge the evidence"
        return "compress", "method detail (compressible)"
    if section == "intro":
        return "compress", "background (compressible)"
    # body / unknown section: classify sentence-level
    if LIMITATION_MARKERS.search(t) and (has_data or len(t) > 40):
        return "keep", "limitation/condition marker in body"
    if has_data and (RESULT_MARKERS.search(t) or nums):
        return "keep", "data-bearing sentence"
    if CONCLUSION_MARKERS.search(t) and len(t) > 30:
        return "keep", "conclusion/claim sentence"
    if METHOD_MARKERS.search(t) and not has_data:
        return "compress", "method detail (compressible)"
    if has_data:
        return "keep", "contains data atoms"
    return "compress", "background/elaboration (compressible)"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default="/app/work/source_model.json")
    ap.add_argument("--brief", default="/app/work/case_brief.json")
    ap.add_argument("--overrides", default="/app/work/retention_overrides.json")
    ap.add_argument("--out", default="/app/work/retention_plan.json")
    args = ap.parse_args()
    model = json.loads(Path(args.source).read_text(encoding="utf-8"))
    brief = json.loads(Path(args.brief).read_text(encoding="utf-8")) if Path(args.brief).exists() else {}

    atoms = model["atoms"]
    hedge_by_sentence = {}
    for h in model.get("hedges", []):
        hedge_by_sentence.setdefault(h["sentence"], []).append(h)

    decisions = {}
    blocks_out = []
    for b in model["blocks"]:
        sec = classify_section(b.get("section", ""))
        if b["kind"] == "heading":
            blocks_out.append({"id": b["id"], "section": b.get("section", ""), "kind": "heading",
                               "section_role": sec, "text": b["text"], "decision": "skip",
                               "sentences": []})
            continue
        if b["kind"] == "table":
            # tables are evidence carriers: keep (referenced by captions/figure refs)
            sents = []
            for s in b["sentences"]:
                decisions[s["id"]] = ("keep", "table data (evidence carrier)")
                sents.append({"id": s["id"], "text": s["text"], "role": "table", "decision": "keep",
                              "reason": "table data (evidence carrier)"})
            blocks_out.append({"id": b["id"], "section": b.get("section", ""), "kind": "table",
                               "section_role": sec, "text": b["text"], "decision": "keep", "sentences": sents})
            continue
        sents = []
        for s in b["sentences"]:
            role = "evidence"
            if sec in ("methods",):
                role = "method"
            elif sec in ("intro",):
                role = "background"
            elif sec in ("results", "abstract"):
                role = "result"
            elif sec in ("limits",):
                role = "limitation"
            elif sec in ("conclusion",):
                role = "conclusion"
            elif sec in ("refs", "boiler"):
                role = "boilerplate"
            dec, reason = decide_sentence(s["id"], s["text"], sec, atoms, hedge_by_sentence)
            decisions[s["id"]] = (dec, reason)
            sents.append({"id": s["id"], "text": s["text"], "role": role, "decision": dec, "reason": reason})
        # block-level decision summary
        ds = [x["decision"] for x in sents]
        if ds and all(d == "keep" for d in ds):
            bdec = "keep"
        elif ds and all(d == "drop" for d in ds):
            bdec = "drop"
        elif "keep" in ds:
            bdec = "mixed"
        elif ds:
            bdec = "compress"
        else:
            bdec = "compress"
        blocks_out.append({"id": b["id"], "section": b.get("section", ""), "kind": b["kind"],
                           "section_role": sec, "text": b["text"], "decision": bdec, "sentences": sents})

    # overrides
    applied = []
    ov_path = Path(args.overrides)
    if ov_path.exists():
        try:
            ov = json.loads(ov_path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            print(f"WARN: bad overrides JSON: {exc}", file=sys.stderr)
            ov = {}
        for s in (b for blk in blocks_out for b in blk["sentences"]):
            if s["id"] in (ov.get("keep") or []):
                s["decision"], s["reason"] = "keep", "override: keep"
                applied.append(f"{s['id']}:keep")
            elif s["id"] in (ov.get("compress") or []):
                s["decision"], s["reason"] = "compress", "override: compress"
                applied.append(f"{s['id']}:compress")
            elif s["id"] in (ov.get("drop") or []):
                s["decision"], s["reason"] = "drop", "override: drop"
                applied.append(f"{s['id']}:drop")
        for blk in blocks_out:
            ds = [x["decision"] for x in blk["sentences"]]
            if ds and all(d == "keep" for d in ds):
                blk["decision"] = "keep"
            elif ds and all(d == "drop" for d in ds):
                blk["decision"] = "drop"
            elif "keep" in ds:
                blk["decision"] = "mixed"
            elif ds:
                blk["decision"] = "compress"

    keep_ids = [s["id"] for blk in blocks_out for s in blk["sentences"] if s["decision"] == "keep"]
    comp_ids = [s["id"] for blk in blocks_out for s in blk["sentences"] if s["decision"] == "compress"]
    drop_ids = [s["id"] for blk in blocks_out for s in blk["sentences"] if s["decision"] == "drop"]
    keep_set = set(keep_ids)

    def dedup_numbers():
        seen = {}
        for a in atoms["numbers"]:
            if a["sentence"] not in keep_set:
                continue
            key = (a["value"], (a["unit"] or "").lower())
            if key not in seen:
                seen[key] = {"key": f"{a['value']}|{(a['unit'] or '').lower()}", "value": a["value"],
                             "unit": a["unit"], "locators": [], "contexts": []}
            seen[key]["locators"].append(a["locator"])
            seen[key]["contexts"].append(a.get("context", ""))
        return list(seen.values())

    def dedup_citations():
        seen = {}
        for c in atoms["citations"]:
            if c["sentence"] not in keep_set:
                continue
            key = re.sub(r"\s+", "", c["surface"])
            if key not in seen:
                seen[key] = {"key": key, "surface": c["surface"], "locators": []}
            seen[key]["locators"].append(c["locator"])
        return list(seen.values())

    def dedup_figs():
        seen = {}
        for f in atoms["figure_refs"]:
            if f["sentence"] not in keep_set:
                continue
            key = f["canonical"]
            if key not in seen:
                seen[key] = {"key": key, "surface": f["surface"], "canonical": f["canonical"], "locators": []}
            seen[key]["locators"].append(f["locator"])
        return list(seen.values())

    conds = {}
    hedges_by_cat = {}
    for h in model.get("hedges", []):
        if h["sentence"] not in keep_set:
            continue
        if h["category"] == "conditions":
            ck = h.get("canonical") or h["surface"].lower()
            conds.setdefault(ck, {"key": ck, "surfaces": [], "locators": []})
            conds[ck]["surfaces"].append(h["surface"])
            conds[ck]["locators"].append(h["locator"])
        else:
            hedges_by_cat.setdefault(h["category"], {"surfaces": [], "locators": []})
            hedges_by_cat[h["category"]]["surfaces"].append(h["surface"])
            hedges_by_cat[h["category"]]["locators"].append(h["locator"])

    must_keep = {
        "sentence_ids": keep_ids,
        "numbers": dedup_numbers(),
        "citations": dedup_citations(),
        "figure_refs": dedup_figs(),
        "conditions": list(conds.values()),
        "hedges": hedges_by_cat,
    }
    # explicit extra terms requested by the agent (e.g. key qualifiers not caught above)
    if ov_path.exists():
        try:
            for term in ov.get("extra_must_keep_terms", []):
                must_keep.setdefault("extra_terms", []).append({"term": term, "locator": "agent-provided"})
        except Exception:  # noqa: BLE001
            pass

    plan = {
        "case_id": model.get("case_id", brief.get("case_id", "UNKNOWN")),
        "rules_version": "retention-v1",
        "blocks": blocks_out,
        "must_keep": must_keep,
        "compress_sentence_ids": comp_ids,
        "drop_sentence_ids": drop_ids,
        "overrides_applied": applied,
        "summary": {
            "keep": len(keep_ids), "compress": len(comp_ids), "drop": len(drop_ids),
            "must_keep_numbers": len(must_keep["numbers"]),
            "must_keep_citations": len(must_keep["citations"]),
            "must_keep_figure_refs": len(must_keep["figure_refs"]),
            "must_keep_conditions": len(must_keep["conditions"]),
        },
        "note": "Heuristic auto-plan. Review the KEEP list before drafting; fix mistakes in retention_overrides.json, not in the draft.",
    }
    out = Path(args.out)
    out.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    s = plan["summary"]
    print(f"RETENTION keep={s['keep']} compress={s['compress']} drop={s['drop']} | "
          f"must-keep: {s['must_keep_numbers']} numbers, {s['must_keep_citations']} citations, "
          f"{s['must_keep_figure_refs']} figure refs, {s['must_keep_conditions']} conditions")
    print("KEEP sentences:")
    for blk in blocks_out:
        for x in blk["sentences"]:
            if x["decision"] == "keep":
                t = x["text"]
                print(f"  {x['id']} [{x['role']}] {t[:110]}{'...' if len(t) > 110 else ''}")
    print(f"WROTE {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
