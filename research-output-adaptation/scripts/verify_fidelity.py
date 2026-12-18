#!/usr/bin/env python3
"""Step 6: verify a draft adaptation against the source model + retention plan.

Deterministic checks (no LLM needed):
  length / required sections / deliverable non-empty
  must-keep numbers & units, citations, figure/table refs, conditions
  hedge & association strength kept; causal/absolute overclaims not in source
  abbreviations expanded at first use; terminology policy; unexplained jargon
  must-keep claim coverage; method context not silently dropped
  readability proxy (sentence length) for the target audience

Writes `fidelity_report.json` + `fidelity_report.md` and exits 1 when any ERROR
is present so the drafting loop can iterate.  Warnings are review items.

Usage:
  python3 verify_fidelity.py --draft /app/work/draft.md --brief /app/work/case_brief.json \
      --source /app/work/source_model.json --retention /app/work/retention_plan.json \
      --work /app/work --out /app/work/fidelity_report.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from extract_source import (  # noqa: E402
    NUM_RE, UNIT_RE, split_sentences, ABBREV_PROTECT, SENT_SPLIT, CIT_BRACKET_RE,
    FIG_RE, CN_FIG_RE, HEDGES, CONDITION_PATTERNS, canon_fig,
)

STOPWORDS = set("""a an and or but if then than that this these those of in on at to for from by with without
as is are was were be been being it its it's their there here we our us they them he she his her
not no nor can could may might must should would will do does did done have has had having more most
less least very also such into over under between among within across after before during while about
above below up down out off again further once only own same so too both each few other some any all
which who whom whose what when where why how i you your my me him them""".split())

UNIT_CANON = {
    "percent": "%", "%": "%", "percentage point": "pp", "percentage points": "pp",
    "year": "yr", "years": "yr", "yr": "yr", "week": "wk", "weeks": "wk", "wk": "wk",
    "day": "d", "days": "d", "month": "mo", "months": "mo", "hour": "h", "hours": "h",
    "hr": "h", "hrs": "h", "minute": "min", "minutes": "min", "second": "s", "seconds": "s",
    "participant": "participant", "participants": "participant", "patient": "patient",
    "patients": "patient", "subject": "subject", "subjects": "subject", "adult": "adult",
    "adults": "adult", "child": "child", "children": "child", "person": "person",
    "people": "person", "mouse": "mouse", "mice": "mouse", "rat": "rat", "rats": "rat",
    "cell": "cell", "cells": "cell", "sample": "sample", "samples": "sample",
    "case": "case", "cases": "case", "control": "control", "controls": "control",
    "fold": "fold", "-fold": "fold", "x": "fold", "×": "fold", "times": "fold",
    "mg": "mg", "g": "g", "kg": "kg", "ml": "ml", "l": "l", "dl": "dl", "µg": "ug",
    "μg": "ug", "mcg": "ug", "ng": "ng", "mmhg": "mmhg", "mm": "mm", "cm": "cm",
    "nm": "nm", "km": "km", "m": "m", "°c": "degc", "℃": "degc", "°f": "degf",
    "mm": "mm", "mм": "mm", "min": "min", "s": "s",
}

COND_ALIASES = {
    "in vitro": [r"in vitro", r"lab(?:oratory)? (?:dish|test)", r"细胞实验"],
    "in vivo": [r"in vivo", r"living (?:animal|organism)", r"动物实验"],
    "ex vivo": [r"ex vivo"],
    "in mice": [r"\bmice\b", r"\bmouse\b", r"小鼠"],
    "in rats": [r"\brats?\b", r"大鼠"],
    "in humans": [r"\bhumans?\b", r"\bpeople\b", r"人类"],
    "in patients": [r"\bpatients?\b", r"患者"],
    "healthy volunteers": [r"healthy (?:volunteers?|participants?|adults?|people)", r"健康志愿者"],
    "cell line": [r"cell lines?", r"\bcells?\b", r"细胞系"],
    "animal model": [r"animal models?", r"\bmice\b", r"\brats?\b", r"动物模型"],
    "preclinical": [r"preclinical", r"pre-clinical", r"临床前"],
    "observational": [r"observational", r"观察性"],
    "prospective": [r"prospective", r"followed (?:forward|over time)", r"前瞻性"],
    "retrospective": [r"retrospective", r"回顾性"],
    "single-centre": [r"single[- ]?cent(?:er|re)", r"one (?:hospital|clinic|site|center|centre)", r"单中心"],
    "pilot": [r"pilot", r"初步"],
    "case report": [r"case report", r"病例报告"],
    "methodology": [r"methodolog(?:y|ical)"],
}

OVERCLAIM = [
    ("prove", r"\bprov(?:e|es|ed|en|ing)\b"),
    ("cure", r"\bcur(?:e|es|ed|ing)\b"),
    ("cause", r"\bcaus(?:e|es|ed|ing)\b"),
    ("lead to", r"\blead(?:s|ing)? to\b|\bled to\b"),
    ("result in", r"\bresult(?:s|ed|ing)? in\b"),
    ("drive", r"\bdriv(?:e|es|en|ing|ing)\b|\bdrove\b"),
    ("prevent", r"\bprevent(?:s|ed|ing|ion)?\b"),
    ("eliminate", r"\beliminat(?:e|es|ed|ing|ion)\b"),
    ("guarantee", r"\bguarantee(?:s|d|ing)?\b"),
    ("ensure", r"\bensure(?:s|d|ing)?\b"),
    ("always/never", r"\b(?:always|never)\b"),
    ("conclusively", r"\b(?:conclusively|definitively|definitely|certainly|undoubtedly)\b"),
    ("breakthrough", r"\b(?:breakthrough|unprecedented|revolutionary|miracle|game[- ]changer)\b"),
    ("first ever", r"\bfor the first time\b|\bfirst[- ]ever\b|\b世界首例\b|\b首次\b"),
    ("no doubt", r"\b(?:without|no) doubt\b"),
    ("demonstrate", r"\bdemonstrat(?:e|es|ed|ing)\b"),
    ("confirm", r"\bconfirm(?:s|ed|ing)?\b"),
    ("show conclusively", r"\bshow(?:s|ed|n)? (?:that )?(?:conclusively|clearly)\b"),
]

STRONG_JARGON = [
    "hazard ratio", "odds ratio", "confidence interval", "p-value", "p value", "statistically significant",
    "in vitro", "in vivo", "cohort", "randomized controlled trial", "biomarker", "efficacy",
    "preclinical", "meta-analysis", "heterogeneity", "confounder", "confounding", "relative risk",
    "absolute risk", "standard deviation", "interquartile range", "logistic regression",
    "dose-response", "placebo-controlled", "double-blind", "open-label", "incidence", "prevalence",
    "mortality", "morbidity", "odds", "hazard", "multivariate", "univariate", "regression",
    "hazard ratio", "forest plot", "subgroup analysis", "intention-to-treat", "power calculation",
    "置信区间", "风险比", "优势比", "统计学显著", "随机对照试验", "生物标志物", "队列", "荟萃分析",
]
JARGON_EXPLAIN_RE = re.compile(
    r"[（(:：—–]|即|也就是|是指|所谓|叫做|称为|\bcalled\b|\bknown as\b|\brefers? to\b|\bmeans\b|"
    r"\bfor example\b|\bfor instance\b|\bsuch as\b|\ba measure of\b|\ba test that\b|\ba type of\b|"
    r"\bwhich (?:measures|is|means|compares|estimates|describes)\b|\bin (?:plain|other) words\b", re.I)

LAY_AUDIENCE_RE = re.compile(
    r"\bpublic\b|\blay\b|general (?:audience|reader|public)|non[- ]?specialist|patient|polic|journalist|"
    r"student|school|科普|公众|大众|患者|普通读者|非专业|政策|中学生|小学生", re.I)


def jargon_explained(draft: str, pos: int, end: int) -> bool:
    """A term is explained when a parenthetical/definition is attached locally."""
    after = draft[end:end + 70]
    before = draft[max(0, pos - 60):pos]
    if re.match(r"\s*[（(]", after):
        return True
    if re.search(r"(?:called|known as|termed|defined as|即|称为|所谓|也就是)\s*$", before, re.I):
        return True
    if re.match(r"\s*(?:means|refers to|is a|is an|is the|or[ ,]|即|是指|也就是|——|—|:|：)", after, re.I):
        return True
    if re.match(r"\s*[—–]\s*\S", after):
        return True
    return False


def unit_canon(u: str) -> str:
    if not u:
        return ""
    u = u.strip().lower()
    return UNIT_CANON.get(u, u)


def word_count(text: str):
    latin = len(re.findall(r"[A-Za-z0-9][A-Za-z0-9'’\-]*", text))
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    nonws = len(re.sub(r"\s+", "", text))
    return latin + cjk, nonws


def content_words(text: str):
    low = text.lower()
    latin = re.findall(r"[a-z][a-z\-']{2,}", low)
    cjk = re.findall(r"[\u4e00-\u9fff]{2,}", text)
    out = {w for w in latin if w not in STOPWORDS and len(w) > 2}
    for run in cjk:
        for i in range(len(run) - 1):
            out.add(run[i:i + 2])
    return out


def clean_for_numbers(text: str) -> str:
    t = text
    t = re.sub(r"(?m)^\s{0,3}#{1,6}\s*", "", t)
    t = re.sub(r"(?m)^\s*\d+[.)]\s+", "", t)          # list numbering
    t = CIT_BRACKET_RE.sub(" ", t)                     # [1] citations
    t = re.sub(r"\b10\.\d{4,9}/[-._;()/:A-Za-z0-9]+\b", " ", t)  # DOIs
    t = re.sub(r"https?://\S+", " ", t)
    t = re.sub(r"`[^`]*`", " ", t)
    t = t.replace("−", "-").replace("–", "-").replace("—", " ").replace(",", "")
    return t


def norm_text(s: str) -> str:
    s = s.replace("−", "-").replace("–", "-").replace("—", " ").replace("，", ",")
    s = re.sub(r"(\d),(\d{3})", r"\1\2", s)
    s = re.sub(r"\s+", " ", s)
    return s.lower()


def cond_in_draft(canon: str, draft_low: str) -> bool:
    pats = COND_ALIASES.get(canon) or [re.escape(canon)]
    return any(re.search(p, draft_low, re.I) for p in pats)


def number_tokens(text_clean: str):
    """[(value_str, float, unit_raw, start, end)] on cleaned text."""
    out = []
    for m in NUM_RE.finditer(text_clean):
        val = m.group(1)
        try:
            num = float(val)
        except ValueError:
            continue
        um = UNIT_RE.match(text_clean, m.end())
        unit = um.group(1) if um else ""
        out.append((val, num, unit, m.start(), m.end() + (len(unit) + 1 if unit else 0)))
    return out


def find_draft_sentences(text: str):
    paras = re.split(r"\n\s*\n", text.replace("\r\n", "\n"))
    sents = []
    n = 0
    offset = 0
    for pi, para in enumerate(paras, 1):
        pstrip = para.strip()
        if not pstrip:
            continue
        for st in split_sentences(pstrip):
            st = st.strip()
            if not st:
                continue
            n += 1
            # approximate line number in the original draft
            idx = text.find(st[:60]) if st[:60] else -1
            line = text[:idx].count("\n") + 1 if idx >= 0 else None
            sents.append({"id": f"D{pi:02d}.S{n}", "text": st, "para": pi, "line": line})
    return sents


def has_hedge_category(cat: str, text: str) -> bool:
    pats = HEDGES.get(cat, [])
    for p in pats:
        if p.startswith(r"\b"):
            if re.search(p, text, re.I):
                return True
        elif p in text:
            return True
    return False


def run_verification(draft_path, brief, model, plan, work_dir=None):
    draft_path = Path(draft_path)
    work_dir = Path(work_dir) if work_dir else draft_path.parent
    issues = []
    checks = []

    def add_check(code, name, status, detail=""):
        checks.append({"code": code, "name": name, "status": status, "detail": detail})

    def err(code, msg, **kw):
        issues.append({"code": code, "severity": "error", "message": msg, **kw})

    def warn(code, msg, **kw):
        issues.append({"code": code, "severity": "warning", "message": msg, **kw})

    draft = draft_path.read_text(encoding="utf-8", errors="replace") if draft_path.exists() else ""
    if not draft.strip():
        err("deliverable_empty", f"draft file is missing or empty: {draft_path}")
        add_check("deliverable_empty", "deliverable non-empty", "error", str(draft_path))
        report = build_report(brief, draft_path, draft, checks, issues, {})
        return report

    sentences = find_draft_sentences(draft)
    draft_unit_text = norm_text(draft)
    clean = clean_for_numbers(draft)
    dnums = number_tokens(clean)
    words, chars = word_count(re.sub(r"(?m)^\s{0,3}#{1,6}\s*", "", draft))
    src_words = content_words(" ".join(b["text"] for b in model["blocks"]))
    draft_words = content_words(draft)
    draft_low = draft.lower()

    # 0) deliverable
    add_check("deliverable", "deliverable non-empty", "pass", f"{words} words / {chars} chars")

    # 1) length constraints
    cons = brief.get("constraints", {})
    max_words, min_words = cons.get("max_words"), cons.get("min_words")
    max_chars, min_chars = cons.get("max_chars"), cons.get("min_chars")
    if max_words and words > max_words:
        err("length_exceeded", f"draft has {words} words, over the limit of {max_words}",
            detail={"words": words, "limit": max_words})
    if min_words and words < min_words:
        err("length_below_min", f"draft has {words} words, below the minimum of {min_words}",
            detail={"words": words, "limit": min_words})
    if max_chars and chars > max_chars:
        err("length_exceeded", f"draft has {chars} characters, over the limit of {max_chars}",
            detail={"chars": chars, "limit": max_chars})
    if min_chars and chars < min_chars:
        err("length_below_min", f"draft has {chars} characters, below the minimum of {min_chars}",
            detail={"chars": chars, "limit": min_chars})
    add_check("length", "length within stated limits", "error" if any(i["code"].startswith("length_") for i in issues) else "pass",
              f"words={words} chars={chars} limits={ {k: cons.get(k) for k in ('min_words','max_words','min_chars','max_chars') if cons.get(k)} }")

    # 2) required sections
    missing_sections = []
    for sec in cons.get("required_sections") or []:
        if not sec:
            continue
        if sec.lower() in draft_low:
            continue
        # translation-tolerant: check all ASCII words of the section name
        toks = re.findall(r"[A-Za-z]{3,}", sec)
        if toks and all(t.lower() in draft_low for t in toks):
            continue
        missing_sections.append(sec)
    for sec in missing_sections:
        err("section_missing", f"required section/heading not found in draft: {sec}", detail={"section": sec})
    add_check("sections", "required sections present", "error" if missing_sections else "pass",
              f"required={cons.get('required_sections') or []}")

    # 3) must-keep numbers
    mk = plan.get("must_keep", {})
    dnum_list = dnums
    dvals = {(round(v, 9), unit_canon(u)) for (_, v, u, _, _) in dnums}
    dval_only = {round(v, 9) for (_, v, _, _, _) in dnums}
    missing_numbers, unit_changed = [], []
    for item in mk.get("numbers", []):
        try:
            num = round(float(item["value"]), 9)
        except (KeyError, TypeError, ValueError):
            continue
        src_unit = item.get("unit", "") or ""
        su = unit_canon(src_unit)
        ok = (num, su) in dvals if su else num in dval_only
        if not ok and su:
            # accept value present with no/other unit -> unit changed (warning), not missing
            if num in dval_only:
                unit_changed.append(item)
                continue
        if not ok:
            missing_numbers.append(item)
    for item in missing_numbers:
        err("number_missing", f"must-keep number {item['value']}{(' ' + item['unit']) if item.get('unit') else ''} "
                              f"is not in the draft (source: {', '.join(item.get('locators', [])[:3])})",
            source_locators=item.get("locators", []), detail={"value": item["value"], "unit": item.get("unit", "")})
    for item in unit_changed:
        warn("unit_changed", f"value {item['value']} appears but its unit '{item.get('unit')}' was not found next to it "
                             f"(source: {', '.join(item.get('locators', [])[:2])})",
             source_locators=item.get("locators", []), detail={"value": item["value"], "unit": item.get("unit", "")})
    add_check("numbers", "must-keep numbers/units preserved", "error" if missing_numbers else ("warning" if unit_changed else "pass"),
              f"checked={len(mk.get('numbers', []))} missing={len(missing_numbers)} unit_changed={len(unit_changed)}")

    # 3b) unsupported new data numbers in draft
    source_vals = set()
    for n in model["atoms"]["numbers"]:
        try:
            source_vals.add(round(float(n["num"]), 9))
        except (KeyError, TypeError, ValueError):
            pass
    new_nums = []
    for (val, num, unit, st, en) in dnums:
        if round(num, 9) in source_vals:
            continue
        # ignore bare years and bare small integers without units
        if not unit:
            if 1900 <= num <= 2100 or float(num).is_integer():
                continue
        # ignore numbers inside pure headings/markdown structure
        line = clean[max(0, st - 40):st].rsplit("\n", 1)[-1]
        if line.strip().startswith("#"):
            continue
        ctx = clean[max(0, st - 35): min(len(clean), en + 35)].strip()
        new_nums.append({"value": val, "unit": unit, "context": ctx})
    for n in new_nums:
        err("number_unsupported", f"draft contains a data-like number not in the source: {n['value']} {n['unit']}".strip(),
            detail=n)
    add_check("numbers_new", "no new data numbers", "error" if new_nums else "pass", f"new={len(new_nums)}")

    # 4) citations
    missing_cits = []
    bracket_nums = set()
    for m in CIT_BRACKET_RE.finditer(draft):
        for part in re.split(r",", m.group(1)):
            part = part.strip()
            mm = re.match(r"^(\d+)\s*[-–]\s*(\d+)$", part)
            if mm:
                a, b = int(mm.group(1)), int(mm.group(2))
                if b - a <= 50:
                    bracket_nums.update(range(a, b + 1))
            elif part.isdigit():
                bracket_nums.add(int(part))
    for item in mk.get("citations", []):
        surface = item.get("surface", "")
        ok = False
        if surface.startswith("["):
            # require all numbers of the citation present in draft bracket citations
            parts = set()
            inner = surface.strip("[]")
            for part in inner.split(","):
                part = part.strip()
                mm = re.match(r"^(\d+)\s*[-–]\s*(\d+)$", part)
                if mm:
                    a, b = int(mm.group(1)), int(mm.group(2))
                    if b - a <= 50:
                        parts.update(range(a, b + 1))
                elif part.isdigit():
                    parts.add(int(part))
            ok = bool(parts) and parts.issubset(bracket_nums)
        else:
            key = norm_text(surface).strip()
            ok = key in draft_unit_text or key.replace(" ", "") in draft_unit_text.replace(" ", "")
        if not ok:
            missing_cits.append(item)
    for item in missing_cits:
        err("citation_missing", f"must-keep citation {item.get('surface')} is missing from the draft "
                                f"(source: {', '.join(item.get('locators', [])[:2])})",
            source_locators=item.get("locators", []), detail={"citation": item.get("surface")})
    add_check("citations", "citations preserved", "error" if missing_cits else "pass",
              f"checked={len(mk.get('citations', []))} missing={len(missing_cits)}")

    # 5) figure/table refs
    draft_fig_norm = norm_text(draft)
    draft_fig_norm = re.sub(r"\bfig\.?\s*(?=\d)", "figure ", draft_fig_norm)
    draft_fig_norm = re.sub(r"\btab\.?\s*(?=\d)", "table ", draft_fig_norm)
    draft_fig_norm = draft_fig_norm.replace("图 ", "图").replace("表 ", "表")
    missing_figs = []
    for item in mk.get("figure_refs", []):
        key = norm_text(item.get("canonical") or item.get("surface", ""))
        key = re.sub(r"\bfig\.?\s*(?=\d)", "figure ", key)
        key = re.sub(r"\btab\.?\s*(?=\d)", "table ", key)
        key = key.replace("图 ", "图").replace("表 ", "表")
        if key and key not in draft_fig_norm:
            missing_figs.append(item)
    for item in missing_figs:
        err("figure_ref_missing", f"figure/table reference {item.get('canonical')} is missing "
                                  f"(source: {', '.join(item.get('locators', [])[:2])})",
            source_locators=item.get("locators", []), detail={"ref": item.get("canonical")})
    add_check("figure_refs", "figure/table references preserved", "error" if missing_figs else "pass",
              f"checked={len(mk.get('figure_refs', []))} missing={len(missing_figs)}")

    # 6) conditions
    missing_conds = []
    for item in mk.get("conditions", []):
        canon = item.get("key") or ""
        if not canon:
            continue
        if not cond_in_draft(canon, draft_low):
            missing_conds.append(item)
    for item in missing_conds:
        err("condition_missing", f"condition/scope '{item.get('key')}' from the source is not stated in the draft "
                                 f"(source: {', '.join(item.get('locators', [])[:2])})",
            source_locators=item.get("locators", []), detail={"condition": item.get("key")})
    add_check("conditions", "conditions/scope preserved", "error" if missing_conds else "pass",
              f"checked={len(mk.get('conditions', []))} missing={len(missing_conds)}")

    # 7) hedging / association strength
    hedge_cats = mk.get("hedges", {})
    for cat in ("hedging", "correlational"):
        if hedge_cats.get(cat) and not has_hedge_category(cat, draft):
            err("hedge_lost", f"source {cat} language is absent from the draft; keep the strength of the evidence "
                              f"(e.g. may/suggest/associated with) instead of stating it as fact",
                source_locators=(hedge_cats[cat].get("locators") or [])[:3])
    add_check("hedging", "hedged / correlational language kept", "error" if any(i["code"] == "hedge_lost" for i in issues) else "pass",
              f"source_categories={ {k: len(v.get('surfaces', [])) for k, v in hedge_cats.items()} }")

    # 7b) overclaims not supported by the source
    source_all = "\n".join(b["text"] for b in model["blocks"])
    overclaims = []
    for label, pat in OVERCLAIM:
        src_has = re.search(pat, source_all, re.I) is not None
        if src_has:
            continue
        for m in re.finditer(pat, draft, re.I):
            prefix = draft[max(0, m.start() - 45): m.start()]
            if re.search(r"(?:\bnot\b|\bno\b|\bnever\b|\bcannot\b|\bcan't\b|\bwithout\b|n't\b|\bunlikely\b|不能|无法|并非|并不|没有|不是|不会)", prefix, re.I):
                continue
            ctx = draft[max(0, m.start() - 45): m.end() + 45].replace("\n", " ").strip()
            line = draft[:m.start()].count("\n") + 1
            overclaims.append({"label": label, "surface": m.group(0), "context": ctx, "line": line})
    # dedupe by (label, line)
    seen = set()
    for o in overclaims:
        k = (o["label"], o["line"])
        if k in seen:
            continue
        seen.add(k)
        err("causal_overclaim", f"draft uses strength '{o['surface']}' ({o['label']}) that the source does not support: "
                               f"...{o['context']}...", draft_locator=f"line:{o['line']}", detail=o)
    add_check("overclaim", "no unsupported causal/absolute claims", "error" if overclaims else "pass",
              f"found={len(overclaims)}")

    # 8) abbreviations expanded at first use
    terminology = {}
    term_path = work_dir / "terminology.json"
    if term_path.exists():
        try:
            terminology = json.loads(term_path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            terminology = {}
    allowed_abbr = {str(x) for x in (terminology.get("allowed_abbreviations") or [])}
    abbr_issues = []
    for ab in model.get("abbreviations", []):
        abbr = ab.get("abbr")
        exp = (ab.get("expansion") or "").strip()
        if not abbr or not exp or abbr in allowed_abbr or len(abbr) < 2:
            continue
        m = re.search(r"(?<![A-Za-z])" + re.escape(abbr) + r"(?![A-Za-z])", draft)
        if not m:
            continue
        window = draft[max(0, m.start() - 180): m.end() + 80]
        exp_norm = re.sub(r"\s+", " ", exp.lower()).replace("-", " ")
        win_norm = re.sub(r"\s+", " ", window.lower()).replace("-", " ")
        if exp_norm in win_norm:
            continue
        # allow the expansion to appear before with the abbreviation later
        abbr_issues.append({"abbr": abbr, "expansion": exp, "line": draft[:m.start()].count("\n") + 1,
                            "context": draft[max(0, m.start() - 50): m.end() + 50].replace("\n", " ")})
    for a in abbr_issues:
        err("abbrev_not_expanded", f"abbreviation '{a['abbr']}' is not expanded at first use; write "
                                   f"'{a['expansion']} ({a['abbr']})'", draft_locator=f"line:{a['line']}", detail=a)
    add_check("abbreviations", "abbreviations expanded at first use", "error" if abbr_issues else "pass",
              f"checked={len(model.get('abbreviations', []))} unexpanded={len(abbr_issues)}")

    # 9) terminology policy
    variant_hits = []
    canonical_map = terminology.get("canonical") or {}
    if isinstance(canonical_map, list):
        canonical_map = {x.get("canonical"): x.get("variants", []) for x in canonical_map if x.get("canonical")}
    for canon, variants in canonical_map.items():
        if not isinstance(variants, list):
            continue
        for v in variants:
            if v and v.lower() in draft_low:
                variant_hits.append({"canonical": canon, "variant": v,
                                     "line": draft_low[:draft_low.find(v.lower())].count("\n") + 1})
    for v in variant_hits:
        warn("term_variant_used", f"term variant '{v['variant']}' used; preferred form is '{v['canonical']}'",
             draft_locator=f"line:{v['line']}", detail=v)
    must_terms = terminology.get("must_terms") or []
    missing_terms = [t for t in must_terms if str(t).lower() not in draft_low]
    for t in missing_terms:
        err("term_missing", f"required term '{t}' is missing from the draft", detail={"term": t})
    add_check("terminology", "terminology consistency", "error" if missing_terms else ("warning" if variant_hits else "pass"),
              f"variants={len(variant_hits)} missing_terms={len(missing_terms)}")

    # 10) unexplained jargon for lay audiences
    audience = str(brief.get("audience", "")) + " " + str(terminology.get("audience", ""))
    lay = bool(LAY_AUDIENCE_RE.search(audience)) or (brief.get("constraints", {}).get("jargon_policy") == "explain")
    allowed_jargon = {str(x).lower() for x in (terminology.get("allowed_jargon") or [])}
    jargon_hits = []
    if lay:
        low_draft = draft.lower()
        for jt in STRONG_JARGON:
            if jt in allowed_jargon:
                continue
            start = 0
            while True:
                pos = low_draft.find(jt.lower(), start)
                if pos < 0:
                    break
                start = pos + len(jt)
                if jargon_explained(draft, pos, pos + len(jt)):
                    continue
                line = draft[:pos].count("\n") + 1
                jargon_hits.append({"term": jt, "line": line,
                                    "context": draft[max(0, pos - 50): pos + len(jt) + 50].replace("\n", " ")})
    # dedupe by term+line
    seen_j = set()
    uniq_jargon = []
    for j in jargon_hits:
        k = (j["term"], j["line"])
        if k not in seen_j:
            seen_j.add(k)
            uniq_jargon.append(j)
    for j in uniq_jargon:
        err("jargon_unexplained", f"technical term '{j['term']}' is used without a plain-language explanation for "
                                  f"this audience: ...{j['context']}...", draft_locator=f"line:{j['line']}", detail=j)
    add_check("jargon", "technical terms explained for the audience", "error" if uniq_jargon else "pass",
              f"audience_is_lay={lay} unexplained={len(uniq_jargon)}")

    # 11) must-keep claim coverage
    uncovered, weak = [], []
    src_atoms_by_sent = {}
    for n in model["atoms"]["numbers"]:
        src_atoms_by_sent.setdefault(n["sentence"], []).append("n")
    for c in model["atoms"]["citations"]:
        src_atoms_by_sent.setdefault(c["sentence"], []).append("c")
    for f in model["atoms"]["figure_refs"]:
        src_atoms_by_sent.setdefault(f["sentence"], []).append("g")
    sent_text = {}
    for b in model["blocks"]:
        for s in b["sentences"]:
            sent_text[s["id"]] = s["text"]
    for sid in mk.get("sentence_ids", []):
        text = sent_text.get(sid, "")
        if not text:
            continue
        cw = content_words(text)
        if not cw:
            continue
        cov = len(cw & draft_words) / len(cw)
        has_atoms = bool(src_atoms_by_sent.get(sid))
        if has_atoms:
            if cov < 0.15:
                weak.append({"sentence": sid, "coverage": round(cov, 3), "text": text[:160]})
        else:
            if cov < 0.3:
                uncovered.append({"sentence": sid, "coverage": round(cov, 3), "text": text[:160]})
            elif cov < 0.5:
                weak.append({"sentence": sid, "coverage": round(cov, 3), "text": text[:160]})
    for u in uncovered:
        err("must_keep_claim_missing", f"must-keep claim is not reflected in the draft (coverage {u['coverage']}): "
                                       f"{u['text']}", source_locator=u["sentence"], detail=u)
    for w in weak:
        warn("must_keep_claim_weak", f"must-keep content only weakly covered (coverage {w['coverage']}): {w['text']}",
             source_locator=w["sentence"], detail=w)
    add_check("coverage", "must-keep claims covered", "error" if uncovered else ("warning" if weak else "pass"),
              f"must_keep={len(mk.get('sentence_ids', []))} uncovered={len(uncovered)} weak={len(weak)}")

    # 12) readability proxy
    sent_word_counts = []
    for s in sentences:
        wc, _ = word_count(s["text"])
        sent_word_counts.append(wc)
    avg_sent = round(sum(sent_word_counts) / max(1, len(sent_word_counts)), 1)
    long_ratio = round(sum(1 for w in sent_word_counts if w > 35) / max(1, len(sent_word_counts)), 2)
    limit = 24 if lay else 32
    if sent_word_counts:
        if avg_sent > limit:
            warn("long_sentences", f"average sentence length {avg_sent} words exceeds the {limit}-word target for this audience")
        if long_ratio > 0.25:
            warn("long_sentences", f"{int(long_ratio * 100)}% of sentences exceed 35 words; split them")
    add_check("readability", "sentence length suits the audience", "warning" if any(i["code"] == "long_sentences" for i in issues) else "pass",
              f"avg_sentence_words={avg_sent} long_sentence_ratio={long_ratio} target<={limit}")

    # 13) method context
    method_blocks = [b for b in plan.get("blocks", []) if b.get("section_role") == "methods" and b.get("sentences")]
    absent_methods = []
    for b in method_blocks:
        bw = content_words(b.get("text", ""))
        if not bw:
            continue
        if len(bw & draft_words) / len(bw) < 0.12:
            absent_methods.append(b["id"])
    if absent_methods:
        warn("method_context_missing", f"method blocks {absent_methods} have almost no trace in the draft; make sure the "
                                       f"study design/model is at least stated in one sentence", detail={"blocks": absent_methods})
    add_check("method_context", "study design / methods context retained", "warning" if absent_methods else "pass",
              f"method_blocks={len(method_blocks)} absent={len(absent_methods)}")

    metrics = {
        "words": words, "chars": chars, "paragraphs": len(set(s["para"] for s in sentences)),
        "sentences": len(sentences), "avg_sentence_words": avg_sent, "long_sentence_ratio": long_ratio,
        "must_keep_sentences": len(mk.get("sentence_ids", [])), "must_keep_numbers": len(mk.get("numbers", [])),
        "uncovered_claims": len(uncovered), "weak_claims": len(weak),
        "errors": sum(1 for i in issues if i["severity"] == "error"),
        "warnings": sum(1 for i in issues if i["severity"] == "warning"),
    }
    return build_report(brief, draft_path, draft, checks, issues, metrics)


def build_report(brief, draft_path, draft, checks, issues, metrics):
    errs = sum(1 for i in issues if i["severity"] == "error")
    warns = sum(1 for i in issues if i["severity"] == "warning")
    passed = sum(1 for c in checks if c["status"] == "pass")
    status = "pass" if errs == 0 else "fail"
    report = {
        "case_id": brief.get("case_id", "UNKNOWN"),
        "draft": str(draft_path),
        "status": status,
        "summary": {"errors": errs, "warnings": warns, "checks_passed": passed, "checks_total": len(checks)},
        "metrics": metrics,
        "checks": checks,
        "issues": issues,
        "note": "ERROR issues must be fixed before assembly; WARNING issues need an explicit human-confirmation note "
                "or a fix. The checker is lexical and deterministic; it cannot judge meaning.",
    }
    return report


def write_markdown(report, out_md: Path):
    lines = [f"# Fidelity & audience check — {report['case_id']}", ""]
    s = report["summary"]
    lines.append(f"- status: **{report['status']}**")
    lines.append(f"- errors: {s['errors']} | warnings: {s['warnings']} | checks passed: {s['checks_passed']}/{s['checks_total']}")
    m = report.get("metrics", {})
    if m:
        lines.append(f"- words/chars: {m.get('words')}/{m.get('chars')} | sentences: {m.get('sentences')} | "
                     f"avg sentence length: {m.get('avg_sentence_words')} | must-keep claims: {m.get('must_keep_sentences')}")
    lines.append("")
    lines.append("## Checks")
    lines.append("")
    lines.append("| code | status | detail |")
    lines.append("|---|---|---|")
    for c in report["checks"]:
        lines.append(f"| `{c['code']}` | {c['status']} | {str(c.get('detail', '')).replace('|', '/')} |")
    errs = [i for i in report["issues"] if i["severity"] == "error"]
    warns = [i for i in report["issues"] if i["severity"] == "warning"]
    for title, arr in (("Errors (must fix)", errs), ("Warnings (fix or record in change_log)", warns)):
        lines.append("")
        lines.append(f"## {title} — {len(arr)}")
        lines.append("")
        if not arr:
            lines.append("(none)")
        for i in arr:
            loc = []
            if i.get("source_locator"):
                loc.append(f"source `{i['source_locator']}`")
            if i.get("source_locators"):
                loc.append("source " + ", ".join(f"`{x}`" for x in i["source_locators"][:3]))
            if i.get("draft_locator"):
                loc.append(f"draft `{i['draft_locator']}`")
            lines.append(f"- **{i['code']}**: {i['message']}" + (f" ({'; '.join(loc)})" if loc else ""))
    lines.append("")
    out_md.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--draft", default="/app/work/draft.md")
    ap.add_argument("--brief", default="/app/work/case_brief.json")
    ap.add_argument("--source", default="/app/work/source_model.json")
    ap.add_argument("--retention", default="/app/work/retention_plan.json")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default=None)
    ap.add_argument("--md", default=None)
    args = ap.parse_args()
    brief = json.loads(Path(args.brief).read_text(encoding="utf-8"))
    model = json.loads(Path(args.source).read_text(encoding="utf-8"))
    plan = json.loads(Path(args.retention).read_text(encoding="utf-8"))
    report = run_verification(args.draft, brief, model, plan, args.work)
    out = Path(args.out) if args.out else Path(args.work) / "fidelity_report.json"
    md = Path(args.md) if args.md else Path(args.work) / "fidelity_report.md"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    write_markdown(report, md)
    s = report["summary"]
    print(f"FIDELITY status={report['status']} errors={s['errors']} warnings={s['warnings']} "
          f"checks={s['checks_passed']}/{s['checks_total']}")
    for i in report["issues"]:
        if i["severity"] == "error":
            print(f"  ERROR {i['code']}: {i['message'][:180]}")
    for i in report["issues"]:
        if i["severity"] == "warning":
            print(f"  WARN  {i['code']}: {i['message'][:180]}")
    print(f"WROTE {out} and {md}")
    return 0 if s["errors"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
