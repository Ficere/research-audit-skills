#!/usr/bin/env python3
"""extract_proposal.py - extract call constraints, citations and fact candidates.

Usage:
  python3 scripts/extract_proposal.py --input /input --work /app/work [--write-skeleton]

Writes <work>/extracted_proposal.json and (with --write-skeleton) a skeleton
<work>/proposal.draft.json whose `constraints` are filled from the call text /
case.json.  The skeleton is intentionally empty elsewhere: the agent must write
the science, and every number/citation must keep its source ref.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import core  # noqa: E402

DURATION_PATTERNS = [
    (r"(?:周期|期限|执行期|研究周期|duration|period|length)[^\d]{0,12}(\d+(?:\.\d+)?)\s*(个月|months?|月)", 1.0),
    (r"(?:周期|期限|执行期|研究周期|duration|period|length)[^\d]{0,12}(\d+(?:\.\d+)?)\s*(年|years?)", 12.0),
    (r"(\d+(?:\.\d+)?)\s*(个月|months?)\s*(?:内|的)?(?:周期|完成|执行)", 1.0),
    (r"(\d+(?:\.\d+)?)\s*(年|years?)\s*(?:内|周期|完成|执行)", 12.0),
]
BUDGET_PATTERNS = [
    (r"(?:总经费|经费|预算|资助|额度|budget|funding|total)[^\d]{0,16}(\d[\d,\.]*)\s*(万元|万|元|CNY|RMB|USD|\$)", "auto"),
    (r"(\d[\d,\.]*)\s*(万元|万|元|CNY|RMB|USD)\s*(?:的)?(?:总?经费|总?预算|资助|budget)", "auto"),
]
CIT_RE = re.compile(r"(?:\b(?:doi|DOI)\s*[:：]?\s*10\.\d{4,9}/\S+|arXiv\s*[:：]?\s*\d{4}\.\d{4,5}|"
                    r"https?://\S+|\b[A-Z][A-Za-z\-]+\s+et\s+al\.?,?\s*(?:19|20)\d{2}|"
                    r"（?(?:19|20)\d{2}）?\s*[.．,，]\s*[^。\n]{5,80})")
DATE_RE = re.compile(r"(20\d{2}[-/年]\d{1,2}(?:[-/月]\d{1,2}日?)?|"
                     r"(?:截止|deadline|截止日期)[^\d]{0,8}\d{4}[-/年]\d{1,2}[-/月]?\d{0,2}日?)")
ETHICS_RE = re.compile(r"伦理|知情同意|IRB|ethics|ethic", re.I)
PERSONNEL_RE = re.compile(r"(?:博士|硕士|研究生|博士后|研究员|助理|工程师|PI|PhD|postdoc|"
                          r"technician|research assistant)", re.I)
DATA_RE = re.compile(r"(?:数据集|数据|样本|队列|测序|组学|公开数据|数据库|dataset|cohort|"
                     r"sample|sequencing|omics)", re.I)


def to_number(s):
    return float(str(s).replace(",", ""))


def budget_to_base(num, unit):
    n = to_number(num)
    if unit in ("万元", "万"):
        return n * 10000.0, "CNY"
    if unit == "元":
        return n, "CNY"
    if unit in ("CNY", "RMB"):
        return n, "CNY"
    return n, "USD"


def scan(idx):
    found = {"duration": [], "budget": [], "personnel": [], "data": [], "ethics": [],
             "deadline": [], "citations": [], "facts": []}
    for doc in idx:
        for ln_no, raw in enumerate(doc["lines"], 1):
            line = raw.strip()
            if not line:
                continue
            ref = "%s#L%d" % (doc["path"], ln_no)
            for pat, mul in DURATION_PATTERNS:
                for m in re.finditer(pat, line, re.I):
                    months = float(m.group(1)) * mul
                    found["duration"].append({"months": months, "text": m.group(0),
                                              "source": ref, "evidence": line[:200]})
            for pat, _ in BUDGET_PATTERNS:
                for m in re.finditer(pat, line, re.I):
                    total, cur = budget_to_base(m.group(1), m.group(2))
                    found["budget"].append({"budget_total": total, "currency": cur,
                                            "text": m.group(0), "source": ref,
                                            "evidence": line[:200]})
            if ETHICS_RE.search(line):
                found["ethics"].append({"source": ref, "evidence": line[:200]})
            if PERSONNEL_RE.search(line):
                found["personnel"].append({"text": line[:160], "source": ref})
            if DATA_RE.search(line):
                found["data"].append({"text": line[:160], "source": ref})
            for m in DATE_RE.finditer(line):
                found["deadline"].append({"text": m.group(0), "source": ref})
            for m in CIT_RE.finditer(line):
                s = m.group(0).strip()
                if len(s) >= 8:
                    found["citations"].append({"text": s[:240], "source": ref,
                                               "evidence": line[:200]})
            # fact candidates: lines with numbers
            if re.search(r"\d", line) and len(line) <= 260:
                found["facts"].append({"text": line[:220], "source": ref})
    return found


def dedupe(rows, key):
    seen, out = set(), []
    for r in rows:
        k = key(r)
        if k in seen:
            continue
        seen.add(k)
        out.append(r)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--write-skeleton", action="store_true")
    args = ap.parse_args()
    work = core.ensure_dir(args.work)
    input_dir = Path(args.input)
    case = core.read_json(input_dir / "case.json", {}) or {}

    idx = []
    for row in core.material_files(input_dir):
        if row["kind"] not in ("text", "pdf", "office", "svg"):
            continue
        text, how = core.load_text(input_dir / row["path"])
        if not text:
            continue
        idx.append({"path": row["path"], "lines": text.splitlines(), "extractor": how,
                    "sha256": row["sha256"]})
    found = scan(idx)
    for k in ("duration", "budget"):
        found[k] = dedupe(found[k], lambda r: (round(r.get("months", r.get("budget_total", 0)), 2)))
    found["citations"] = dedupe(found["citations"], lambda r: r["text"])
    found["personnel"] = dedupe(found["personnel"], lambda r: r["text"])
    found["data"] = dedupe(found["data"], lambda r: r["text"])
    found["facts"] = dedupe(found["facts"], lambda r: r["text"])[:80]

    # constraints: prefer explicit fields in case.json, then call text
    cons = {}
    case_cons = case.get("constraints") or {}
    for k in ("duration_months", "budget_total", "currency", "personnel", "data",
              "deadline", "ethics_required"):
        if k in case_cons:
            cons[k] = case_cons[k]
    if "duration_months" not in cons and found["duration"]:
        d = sorted(found["duration"], key=lambda r: r["months"])[0]
        cons["duration_months"] = d["months"]
        cons.setdefault("sources", []).append(d["source"])
    if "budget_total" not in cons and found["budget"]:
        b = sorted(found["budget"], key=lambda r: -r["budget_total"])[0]
        cons["budget_total"] = b["budget_total"]
        cons["currency"] = b.get("currency", "")
        cons.setdefault("sources", []).append(b["source"])
    if "ethics_required" not in cons and found["ethics"]:
        cons["ethics_required"] = True
        cons.setdefault("sources", []).append(found["ethics"][0]["source"])
    if "personnel" not in cons and found["personnel"]:
        cons["personnel"] = [p["text"] for p in found["personnel"][:6]]
    if "data" not in cons and found["data"]:
        cons["data"] = [d["text"] for d in found["data"][:6]]
    if "deadline" not in cons and found["deadline"]:
        cons["deadline"] = found["deadline"][0]["text"]
    cons.setdefault("sources", [])
    cons["sources"] = sorted(set(cons["sources"]))

    unresolved = []
    if "duration_months" not in cons:
        unresolved.append({"what": "duration not stated in materials/case",
                           "hint": "ask the user or state the assumed cycle in "
                                   "constraints + uncertainties; never silently guess"})
    if "budget_total" not in cons:
        unresolved.append({"what": "budget_total not stated",
                           "hint": "cost plan cannot be checked without it; record the gap"})
    if not found["citations"]:
        unresolved.append({"what": "no citation candidates found",
                           "hint": "extract references manually; do not invent citations"})

    extracted = {
        "input_files": [{"path": d["path"], "sha256": d["sha256"],
                         "extractor": d["extractor"], "lines": len(d["lines"])} for d in idx],
        "constraints": cons,
        "candidates": found,
        "unresolved": unresolved,
        "note": "Candidates only. Confirm duration/budget/ethics from the call text; "
                "every citation must be real and traceable.",
    }
    core.write_json(work / "extracted_proposal.json", extracted)

    if args.write_skeleton:
        title = "Untitled proposal"
        for d in idx:
            for ln in d["lines"][:8]:
                if ln.strip().startswith("#"):
                    title = ln.strip().lstrip("#").strip()
                    break
            if title != "Untitled proposal":
                break
        skel = {
            "case_id": case.get("case_id") or "REPLACE",
            "title": title,
            "language": "zh",
            "version": "v1",
            "constraints": cons,
            "background": {"gap": "", "known": [], "unknown": [],
                           "claims": [], "source_refs": []},
            "research_questions": [],
            "objectives": [],
            "technical_route": {"work_packages": []},
            "milestones": [],
            "risks": [],
            "expected_outcomes": [],
            "budget": [],
            "citations": [{"id": "C%d" % (i + 1), "ref": c["text"],
                           "source": c["source"], "verified": False}
                          for i, c in enumerate(found["citations"][:12])],
            "claims": [],
            "change_log": [],
            "uncertainties": [u["what"] for u in unresolved],
            "provenance": [{"what": "draft", "how": "extract_proposal.py"}],
        }
        core.write_json(work / "proposal.draft.json", skel)
        print("wrote", work / "proposal.draft.json")

    print("== extracted proposal inputs ==")
    print("files=%d | duration=%s | budget_total=%s %s | ethics_required=%s"
          % (len(idx), cons.get("duration_months"), cons.get("budget_total"),
             cons.get("currency", ""), cons.get("ethics_required")))
    print("candidates: citations=%d facts=%d personnel=%d data=%d deadlines=%d"
          % (len(found["citations"]), len(found["facts"]), len(found["personnel"]),
             len(found["data"]), len(found["deadline"])))
    if unresolved:
        print("unresolved:", json.dumps(unresolved, ensure_ascii=False))
    print("wrote", work / "extracted_proposal.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
