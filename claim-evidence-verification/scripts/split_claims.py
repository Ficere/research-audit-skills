#!/usr/bin/env python3
"""Decompose each claim into independently verifiable atomic sub-claims and extract
the constraints that must be preserved: comparator, direction, negation, significance,
quantities, scope/population/duration, conditions, causal vs associative wording.

Deterministic, stdlib only. Output <work>/atoms.json:
  claims[] -> {claim_id, claim_text, atoms[{atom_id, text, type, interrogative,
  comparator, direction, negation, significance[], quantities[], scope[],
  conditions[], required_evidence[], search_terms[], preserved{...}}]}
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from srclib import jdump, jload, norm_ws

COMPARATOR_RX = re.compile(
    r"\b(higher|lower|greater|smaller|fewer|more|less|longer|shorter|faster|slower|better|worse|"
    r"increase[ds]?|decrease[ds]?|reduc(?:ed|es|ing|tion)|improv(?:ed|es|ement)|declin(?:ed|es|ing)|"
    r"rose|risen|rise|fell|fall|elevat(?:ed|es)|elevation|outperform\w*|superior|inferior|"
    r"compared (?:with|to)|versus|vs\.?|difference|associated with|correlat\w+|predict\w*|"
    r"高于|低于|多于|少于|增加|降低|减少|改善|优于|差于|相比|差异)\b", re.I)
UP_WORDS = r"(higher|greater|more|increase[ds]?|longer|better|improv\w*|rose|risen|rise|elevat\w*|superior|outperform\w*|高于|多于|增加|改善|优于)"
DOWN_WORDS = r"(lower|smaller|fewer|less|decrease[ds]?|reduc\w*|shorter|declin\w*|fell|fall|worse|slower|inferior|低于|少于|减少|降低|差于)"
NEGATION_RX = re.compile(
    r"\b(not|no|never|none|neither|nor|without|fail(?:ed|s)? to|didn'?t|doesn'?t|isn'?t|wasn'?t|"
    r"weren'?t|aren'?t|cannot|can'?t|unable to|absence of|lack(?:ed|s)? of|no evidence)\b|"
    r"(不|未|没有|无|并非|并未|尚未)", re.I)
CAUSAL_RX = re.compile(
    r"\b(because|due to|led to|leads? to|result(?:ed|s)? in|result(?:ed|s)? from|caus(?:ed|es|ing)|"
    r"effect of|effects of|attributable to|driven by|induc(?:ed|es)|trigger(?:ed|s)?|"
    r"mediat(?:ed|es)|导致|因为|由于|引起|造成|所致|使得)\b", re.I)
ASSOC_RX = re.compile(
    r"\b(associated with|association|correlat(?:ed|es|ion)|related to|relationship|linked to|"
    r"predict(?:ed|s|ive)?|与.{0,12}相关|相关性|关联)\b", re.I)
SIG_RX = re.compile(
    r"(?:\bp\s*[<>=≤≥]\s*0?\.\d+|\bp\s*-?\s*value\s*[<>=]?\s*0?\.\d+|95%\s*CI|"
    r"CI\s*[\[(]|\bstatistically significant\b|\bsignificant(?:ly)?\b|置信区间|显著)", re.I)
SCOPE_RX = re.compile(
    r"\b(?:in|among|of|for|on|across)\s+(?:[A-Za-z0-9\-]+\s+){0,5}"
    r"(adults?|children|adolescents?|infants?|older adults?|elderly|patients?|participants?|"
    r"women|men|males?|females?|students?|mice|rats|animals?|humans?|cells?|cohorts?)\b", re.I)
DURATION_RX = re.compile(
    r"\b(?:for|over|after|during|at|across)\s+\d+(?:\.\d+)?\s*"
    r"(?:hours?|h\b|days?|weeks?|wk\b|months?|mo\b|years?|yr\b|minutes?|min\b)", re.I)
SAMPLE_RX = re.compile(
    r"(?:\bn\s*=\s*\d+|\b\d{2,7}\s+(?:adults?|children|patients?|participants?|women|men|mice|"
    r"rats|animals|subjects|cases)\b|样本量?\s*[=为]?\s*\d+)", re.I)
COND_RX = re.compile(
    r"(?:\b(?:in|among|for|at|after|before|during|with|without|under|when|if|given|among those)\b"
    r"[^,.;]{3,80}|\b(?:compared (?:with|to)|versus|vs\.?)\b[^,.;]{2,60}|"
    r"在[^，。；]{2,40}(?:中|条件下|情况下|期间|后|前))", re.I)
QUANT_RX = re.compile(
    r"(?:\bp\s*[<>=≤≥]\s*0?\.\d+|(?:\d+(?:\.\d+)?)\s*(?:%|percent|percentage points?|pp|"
    r"minutes?|min\b|hours?|h\b|days?|weeks?|months?|years?|mg|g\b|kg|ml|mmHg|mmol|"
    r"°C|fold|times|x\b)?)", re.I)
CONTRAST_SPLIT_RX = re.compile(r"\s*;\s*|\s+(?:but|whereas|while|however|yet|whilst|although)\s+", re.I)
CN_SPLIT_RX = re.compile(r"[；;]|，\s*(?:但是|但|而|然而|同时|并且|且|却)")
SENT_SPLIT_RX = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])|(?<=[。！？])")
STOP = set("""a an the of in on at to for from by with without and or but not no is are was were be been being
this that these those it its their they them we our you your he she his her as than then so such into over
under between among across after before during while whereas however also only both each more most less least
had has have does do did can could may might will would should must about above below up down out off
the a an which who whom whose what when where why how there here all any some many much few several such
very just even still already yet again further then once""".split())

QUESTION_START = re.compile(r"^(does|do|did|is|are|was|were|has|have|had|can|could|will|would|should|"
                            r"may|might|is it true that|is there|是否|能否|有没有)", re.I)


def direction(text: str):
    t = text.lower()
    up = re.search(UP_WORDS, t, re.I)
    dn = re.search(DOWN_WORDS, t, re.I)
    if up and not dn:
        return "increase", up.group(0)
    if dn and not up:
        return "decrease", dn.group(0)
    if up and dn:
        return "mixed", f"{up.group(0)}/{dn.group(0)}"
    return "none", ""


def atom_type(text: str):
    if CAUSAL_RX.search(text):
        return "causal"
    if ASSOC_RX.search(text):
        return "association"
    if COMPARATOR_RX.search(text) or re.search(r"\d+(?:\.\d+)?\s*%", text):
        return "comparison"
    if QUANT_RX.search(text):
        return "numeric"
    if SCOPE_RX.search(text) or DURATION_RX.search(text):
        return "scope"
    return "factual"


def unique(seq):
    seen, out = set(), []
    for x in seq:
        k = norm_ws(x).lower()
        if k and k not in seen:
            seen.add(k)
            out.append(norm_ws(x))
    return out


def extract_atom(text: str, claim_id: str, idx: int):
    text = norm_ws(text)
    ttype = atom_type(text)
    up, upw = direction(text)
    neg = bool(NEGATION_RX.search(text))
    significance = unique(m.group(0) for m in SIG_RX.finditer(text))
    # quantities: numbers with units, p-values, CI ranges; drop pure years from quantity list
    quantities = []
    for m in QUANT_RX.finditer(text):
        s = norm_ws(m.group(0))
        if not s or not re.search(r"\d", s):
            continue
        if re.fullmatch(r"(?:19|20)\d{2}", s):
            continue
        quantities.append(s)
    quantities = unique(quantities)
    scope = unique([m.group(0) for m in SCOPE_RX.finditer(text)] +
                   [m.group(0) for m in SAMPLE_RX.finditer(text)] +
                   [m.group(0) for m in DURATION_RX.finditer(text)])
    conditions = unique([m.group(0) for m in COND_RX.finditer(text) if len(m.group(0)) > 4])
    # comparator phrase
    comp = COMPARATOR_RX.search(text)
    comparator = comp.group(0) if comp else ""
    interrogative = bool(QUESTION_START.match(text)) and text.endswith("?")
    required = []
    if quantities or significance:
        required.append("source reports the same quantities/statistics or an explicit null result")
    if anti_risk := (COMPARATOR_RX.search(text) or ASSOC_RX.search(text)):
        required.append("source reports the comparator and direction (both arms if between-group)")
    if ttype == "causal":
        required.append("source explicitly supports a causal/experimental claim, not only association")
    if ttype == "association":
        required.append("source reports the association, not causality")
    if scope:
        required.append("source covers the same population/duration/sample scope")
    if neg:
        required.append("source supports the negation (null result), not the affirmative")
    if not required:
        required.append("source states the same fact, with the same entity/time/quantity")
    words = re.findall(r"[A-Za-z][A-Za-z\-]{2,}|[\u4e00-\u9fff]{2,}|\d+(?:\.\d+)?%?", text)
    terms = [w for w in words if w.lower() not in STOP]
    return {
        "atom_id": f"{claim_id}.A{idx}",
        "claim_id": claim_id,
        "text": text,
        "type": ttype,
        "interrogative": interrogative,
        "comparator": comparator,
        "direction": up if up != "none" else "none",
        "direction_word": upw,
        "negation": neg,
        "significance": significance,
        "quantities": quantities,
        "scope": scope,
        "conditions": conditions,
        "required_evidence": required,
        "search_terms": unique(terms),
        "preserved": {
            "comparator": comparator or None,
            "direction": up if up != "none" else None,
            "negation": neg,
            "significance": significance,
            "quantities": quantities,
            "scope": scope,
            "conditions": conditions,
            "causal_vs_associative": ("causal" if ttype == "causal" else
                                      "association" if ttype == "association" else None),
            "interrogative": interrogative,
        },
        "minimal_sufficiency_rule": "choose the smallest contiguous quote (sentence(s) in one block) that "
                                    "contains the quantity/comparator/scope needed for this atom; keep both "
                                    "arms for comparison and both sources for conflict",
    }


def split_sentences(text):
    parts = [norm_ws(p) for p in SENT_SPLIT_RX.split(text) if norm_ws(p)]
    return parts or [norm_ws(text)]


def split_atoms(text):
    units = []
    for sent in split_sentences(text):
        pieces = [norm_ws(p) for p in CONTRAST_SPLIT_RX.split(sent) if norm_ws(p)]
        expanded = []
        for p in pieces:
            # conditional 'and' split: both sides need separate verifiable content
            chunks = [p]
            for _ in range(3):
                changed = False
                for i, ch in enumerate(chunks):
                    for m in re.finditer(r"\s+and\s+", ch, re.I):
                        left, right = ch[:m.start()].strip(), ch[m.end():].strip()
                        if (len(left) > 12 and len(right) > 12 and
                                (COMPARATOR_RX.search(left) or QUANT_RX.search(left)) and
                                re.match(r"(?:increas|decreas|reduc|improv|declin|elevat|show|was|were|"
                                         r"is|are|had|has|remain|rose|fell|led|caus|affect|result|"
                                         r"also|it\s)", right, re.I)):
                            chunks[i:i + 1] = [left, right]
                            changed = True
                            break
                    if changed:
                        break
                if not changed:
                    break
            expanded.extend(chunks)
        # Chinese comma splits
        final = []
        for e in expanded:
            final.extend([norm_ws(x) for x in CN_SPLIT_RX.split(e) if norm_ws(x)])
        units.extend([u for u in final if len(u) >= 2])
    # merge tiny fragments into the preceding unit
    merged = []
    for u in units:
        if len(u) < 8 and merged:
            merged[-1] = merged[-1] + " " + u
        else:
            merged.append(u)
    return merged or [norm_ws(text)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    work = Path(a.work)
    payload = jload(work / "claims.json", {}) or {}
    claims = payload.get("claims", [])
    out = []
    n_atoms = 0
    for c in claims:
        cid, text = c["claim_id"], c["claim_text"]
        pre = c.get("pre_split") or []
        if pre:
            texts = [norm_ws(x["text"]) for x in pre if x.get("text")]
        else:
            texts = split_atoms(text)
        lead = re.match(r"^((?:In|Among|During|After|For|Across|At|Within)\b[^,;]{2,90}),\s*", text)
        lead_ctx = (lead.group(1) + ",") if lead else ""
        atoms = []
        for i, t in enumerate(texts, start=1):
            if lead_ctx and i > 1 and not t.lower().startswith(lead_ctx.lower()[:12]):
                t = lead_ctx + " " + t
            at = extract_atom(t, cid, i)
            if lead_ctx and at["type"] != "causal":
                if not any(lead_ctx[:20] in c for c in at["conditions"]):
                    at["conditions"] = unique(at["conditions"] + [lead_ctx])
                    at["preserved"]["conditions"] = at["conditions"]
            if pre and isinstance(pre[i - 1].get("meta"), dict):
                at["upstream_meta"] = pre[i - 1]["meta"]
            atoms.append(at)
        n_atoms += len(atoms)
        out.append({"claim_id": cid, "claim_text": text,
                    "constraints": c.get("constraints", {}), "atoms": atoms,
                    "decomposition_method": "upstream pre_split" if pre else "sentence + contrast/; + conditional-and split"})
    jdump(work / "atoms.json", {"claims": out, "n_claims": len(out), "n_atoms": n_atoms})
    print(f"CLAIMS {len(out)} ATOMS {n_atoms}")
    for c in out:
        for at in c["atoms"]:
            print(f"  {at['atom_id']} [{at['type']}] dir={at['direction']} neg={at['negation']} "
                  f"q={at['quantities'][:4]} scope={at['scope'][:2]} :: {at['text'][:120]}")
    print("WROTE", work / "atoms.json")


if __name__ == "__main__":
    main()
