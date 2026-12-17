#!/usr/bin/env python3
"""Validate per-target rewrites for fidelity + AI-style improvement.

Usage: validate_rewrites.py --work /app/work

Hard errors (fidelity):
  * missing/duplicate/unknown target, empty replacement;
  * replacement identical to original without kept_original+keep_reason;
  * numbers dropped or new numbers introduced;
  * citations dropped/moved or new citations introduced;
  * hedging removed or strong/absolute claims introduced; causal verbs introduced;
  * research status changed (plan/hypothesis/example -> completed finding);
  * negation dropped; unit/Greek symbol dropped; locked text dropped;
  * target label lost; another target's label introduced;
  * generic/missing fields (edit_goal); agent checklist fields missing.

Warnings: acronym missing, expansion/contraction, scope qualifier removal,
claim weakened, no observable AI-style improvement, length anomalies.

Outputs: rewrites.validated.json, validation_report.json, checklist.generated.json
"""
from __future__ import annotations

import argparse
import copy
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditlib import norm_text, read_json, write_json  # noqa: E402

# --------------------------------------------------------------------------- #
# patterns
# --------------------------------------------------------------------------- #
BOILERPLATE = [
    r"值得注意(?:的是)?", r"众所周知", r"综上所述", r"总而言之", r"不难发现", r"显而易见",
    r"具有(?:重要|重大|深远)的?[^。；;]{0,6}(?:意义|价值)", r"具有重要(?:的)?(?:理论|实践|科学)意义",
    r"发挥(?:着)?(?:重要|关键|不可替代)的?作用", r"起到了?(?:重要|关键)作用",
    r"随着[^。；;]{0,16}(?:的)?(?:发展|深入|推进|普及)", r"在当今[^。；;]{0,14}",
    r"为[^。；;]{0,15}提供了?(?:新的?)?(?:思路|参考|依据|指导|方向|启示)",
    r"不仅[^。；;]{0,30}(?:而且|并且|也)", r"一方面[^。；;]{0,40}另一方面",
    r"有效地?(?:提升|提高|改善|促进)", r"全方位(?:地)?", r"多维度(?:地)?", r"深度融合",
    r"it is worth noting", r"it should be noted", r"in conclusion", r"in summary", r"to sum up",
    r"plays? a (?:crucial|vital|key|important|significant) role", r"delve into",
    r"not only[^.]{0,80}but also", r"furthermore", r"moreover", r"in addition",
    r"a comprehensive (?:review|analysis|understanding)", r"sheds? light on",
    r"paves? the way for", r"holds? (?:great|significant|important) (?:significance|potential|promise)",
    r"with the (?:rapid )?(?:development|advancement) of", r"in today'?s", r"increasingly important",
    r"underscores? the importance", r"offers? a (?:novel|new) perspective", r"it is (?:important|essential) to note",
]
BOILER_RE = [re.compile(p, re.I) for p in BOILERPLATE]
HEDGE_RE = re.compile(
    r"\b(may|might|could|suggest(?:s|ed|ing)?|likely|possibly|potentially|appears? to|seems? to|"
    r"is consistent with|associated with|correlat(?:e|ed|es|ion|ions)|tends? to|propose[sd]?|"
    r"hypothesi[sz]e[ds]?|we cannot|does not (?:establish|prove|imply)|do not (?:establish|prove|imply)|"
    r"not necessarily|preliminary|explor(?:e|ed|atory)|might not|cannot rule out|limited)\b|"
    r"可能|或许|也许|提示|倾向于|相关|有待|初步|尚需|尚不|未必|不能排除|表明可能|提示可能|似乎|看来|有望", re.I)
STRONG_RE = re.compile(
    r"\b(proves?|proven|conclusively|definitively|unequivocally|demonstrates? that|confirms? that|"
    r"establishes? that|always|never|undoubtedly|certainly|clearly shows?|results show that|"
    r"we show that|we find that|we found that|demonstrates?|confirms?|significant(?:ly)?)\b|"
    r"证明|证实|必然|总是|从不|毫无疑问|清楚地表明|结果表明|我们发现|确定了|显著", re.I)
CAUSAL_RE = re.compile(
    r"\b(caus(?:e|es|ed|ing)|leads? to|led to|results? in|resulted in|drives?|drove|induces?|induced|"
    r"triggers?|triggered|attributable to|due to|because of|promotes?|promoted|responsible for|accounts? for)\b|"
    r"导致|引起|造成|促使|使得|驱动|引发|归因于|决定了", re.I)
NEG_RE = re.compile(
    r"\b(not|no|never|without|neither|nor|none|cannot|can't|doesn't|isn't|aren't|wasn't|weren't|"
    r"don't|didn't|unable|unlikely|unclear|unsupported|fail(?:s|ed)? to|lack(?:s|ed)?)\b|"
    r"不|未|无|非|没有|不能|不会|无法|尚未|缺乏", re.I)
SCOPE_RE = re.compile(
    r"\b(only|at least|at most|within|in this (?:study|sample|cohort)|among|amongst|up to|limited to|"
    r"in the context of|under (?:the )?condition|across|per|for (?:each|every))\b|"
    r"仅|只|至少|至多|范围内|条件下|在本文|本研究中|对于|针对|每个|每年|以内", re.I)
STATUS_CLASSES = {
    "PLANNED": re.compile(
        r"\b(plan(?:s|ned)? to|will be?|would be?|intend(?:s|ed)? to|aims? to|propose[sd]? to|"
        r"prospective|future work|is expected to|are expected to|to be (?:tested|validated|confirmed|determined)|"
        r"pending|yet to|remain(?:s)? to be)\b|拟|计划|将|预计|有待|尚待|待验证|待确认|后续", re.I),
    "HYPOTHESIS": re.compile(r"\b(hypothesi[sz]e[sd]?|hypothesis|assum(?:e|es|ed|ption)|suppose[sd]?)\b|假设|假定", re.I),
    "EXAMPLE": re.compile(
        r"\b(for example|for instance|illustrat(?:e|ive|ion)|toy example|constructed example|"
        r"hypothetical|schematic|as an example)\b|e\.g\.|例如|比如|示例|构造例|举例|以[^，。]{0,12}为例", re.I),
    "ONGOING": re.compile(r"\b(ongoing|in progress|currently (?:underway|being)|is being)\b|正在进行|进行中", re.I),
    "COMPLETED": re.compile(
        r"\b(we (?:found|show|showed|demonstrated|observed|report|conclude)|"
        r"results? (?:show|showed|indicate|indicated|demonstrate|demonstrated|reveal|revealed)|"
        r"was (?:found|observed|demonstrated|shown)|were (?:found|observed|demonstrated|shown)|"
        r"this (?:study|paper|work) (?:shows|demonstrates|finds))\b|"
        r"已[^。；;]{0,12}(?:验证|证明|完成|发现)|已(?:完成|验证|证明)|发现|结果表明|本文(?:发现|表明)|证实|(?:验证|证明|完成)了", re.I),
}
LABEL_STRIP_RE = re.compile(r"^\s*[【\[（(]?\s*(E\d{2})\s*[\]】）)]?\s*[:：.、\-–—]?\s*")
ANY_LABEL_RE = re.compile(r"\bE(?:0[1-9]|1[0-9])\b")
NUM_RE = re.compile(r"(?<![A-Za-z0-9_.])(\d+(?:\.\d+)?)(?![A-Za-z0-9_.])")
UNIT_RE = re.compile(
    r"(?<![A-Za-z])(%|‰|°C|℃|mmol/L|mol/L|µM|μM|mM|nM|mg|kg|µg|μg|mL|ml|µL|μL|"
    r"km|cm|mm|µm|μm|nm|Hz|kHz|MHz|GHz|ms|min|days?|weeks?|months?|years?|"
    r"bp|kb|Mb|GB|MB|kDa|Da|Pa|kPa|MPa|mW|kW|mA|°|%)(?![A-Za-z])")
GREEK_RE = re.compile(r"[α-ωΑ-Ω×÷±≤≥≈≠~∞∑∏√]")
ACRONYM_RE = re.compile(r"\b[A-Z]{2,6}\b")
CIT_AY_RE = re.compile(
    r"\(?([A-Z][A-Za-z\-']+)(?:\s+(?:et al\.?|and\s+[A-Z][A-Za-z\-']+|&\s*[A-Z][A-Za-z\-']+))?"
    r",?\s*((?:19|20)\d{2}[a-z]?)\)?")
CIT_NUMBER_RE = re.compile(r"\[(\d+(?:\s*[-–,]\s*\d+)*)\]")
NARR_RE = re.compile(r"\b([A-Z][A-Za-z\-']+)\s+(?:et al\.?|and\s+[A-Z][A-Za-z\-']+)\s*\(((?:19|20)\d{2}[a-z]?)\)")
CIT_CN_RE = re.compile(r"([\u4e00-\u9fff]{2,4}|[A-Z][A-Za-z\-']+)\s*等人?\s*[（(]\s*((?:19|20)\d{2}[a-z]?)\s*[）)]")
CIT_CN_PAREN_RE = re.compile(r"[（(]\s*([\u4e00-\u9fff]{2,4}|[A-Z][A-Za-z\-']+)\s*[,，]\s*((?:19|20)\d{2}[a-z]?)\s*[）)]")
SIGNED_NUM_RE = re.compile(r"(?<![A-Za-z0-9_.\-])([-−])(\d+(?:\.\d+)?)")


def strip_label(text, tid=None):
    t = norm_text(text)
    m = LABEL_STRIP_RE.match(t)
    if m:
        return t[m.end():].strip()
    return t


def our(label, text):
    """1 if label present in text else 0."""
    return bool(re.search(label, norm_text(text)))


def numbers(text):
    t = strip_label(text)
    t = re.sub(r"\[(\d+(?:\s*[-–,]\s*\d+)*)\]", " ", t)  # citation numbers handled separately
    return [m.group(1).lstrip("0") or "0" for m in NUM_RE.finditer(t)]


def citation_pairs(text):
    t = norm_text(text)
    pairs = set()
    for m in CIT_AY_RE.finditer(t):
        pairs.add((m.group(1).lower(), m.group(2).lower()))
    for m in NARR_RE.finditer(t):
        pairs.add((m.group(1).lower(), m.group(2).lower()))
    for pat in (CIT_CN_RE, CIT_CN_PAREN_RE):
        for m in pat.finditer(t):
            pairs.add((m.group(1).lower(), m.group(2).lower()))
    return pairs


def citation_numbers(text):
    nums = set()
    for m in CIT_NUMBER_RE.finditer(norm_text(text)):
        for part in re.split(r",", m.group(1)):
            part = part.strip()
            rm = re.match(r"(\d+)\s*[-–]\s*(\d+)", part)
            if rm:
                nums.update(str(x) for x in range(int(rm.group(1)), min(int(rm.group(2)), int(rm.group(1)) + 30) + 1))
            elif part.isdigit():
                nums.add(str(int(part)))
    return nums


def status_classes(text):
    out = {}
    for k, pat in STATUS_CLASSES.items():
        out[k] = sorted({m.group(0).strip().lower() for m in pat.finditer(norm_text(text))})
    return out


def style_metrics(text):
    t = strip_label(text)
    m = {}
    m["chars"] = len(t)
    sents = [s.strip() for s in re.split(r"(?<=[.!?。！？])\s*", t) if s.strip()]
    m["sentences"] = len(sents)
    m["avg_sentence_chars"] = round(sum(len(s) for s in sents) / max(len(sents), 1), 1)
    m["boilerplate_hits"] = sum(len(p.findall(t)) for p in BOILER_RE)
    m["connector_starts"] = len(re.findall(r"(?:^|[.!?。！？]\s*)(?:Moreover|Furthermore|Additionally|In addition|However|此外|同时|其次|最后)", t))
    # repeated 5-grams (words) across sentences
    words = re.findall(r"[A-Za-z\u4e00-\u9fff]{2,}", t.lower())
    grams = [" ".join(words[i:i + 5]) for i in range(max(0, len(words) - 4))]
    seen, dup = set(), 0
    for g in grams:
        if g in seen:
            dup += 1
        seen.add(g)
    m["repeated_5grams"] = dup
    m["nominalization"] = len(re.findall(r"\b(?:the|a) (?:exploration|implementation|investigation|analysis|"
                                        r"utilization|application|improvement|enhancement|development|"
                                        r"understanding|assessment|evaluation) of\b", t, re.I))
    m["long_words"] = sum(1 for w in re.findall(r"[A-Za-z\u4e00-\u9fff]{2,}", t) if len(w) > 12)
    return m


def locked_strings_from_case(case_obj):
    """Find strings the case instructs to keep verbatim."""
    found = []

    def walk(o, path):
        if isinstance(o, dict):
            for k, v in o.items():
                key = str(k).lower()
                if any(tok in key for tok in ("locked", "lock_text", "must_keep", "fixed_text", "keep_verbatim",
                                               "locked_text", "锁定", "保留原文", "keep_phrases")):
                    if isinstance(v, str) and len(v.strip()) > 4:
                        found.append(v.strip())
                    elif isinstance(v, list):
                        for x in v:
                            if isinstance(x, str) and len(x.strip()) > 4:
                                found.append(x.strip())
                            elif isinstance(x, dict):
                                for kk in ("text", "phrase", "value", "quote"):
                                    if isinstance(x.get(kk), str) and len(x[kk].strip()) > 4:
                                        found.append(x[kk].strip())
                walk(v, f"{path}.{k}" if path else k)
        elif isinstance(o, list):
            for i, v in enumerate(o):
                walk(v, f"{path}[{i}]")

    walk(case_obj, [])
    return list(dict.fromkeys(found))


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--rewrites", default=None)
    args = ap.parse_args()
    work = Path(args.work)
    doc = read_json(work / "doc.json", {}) or {}
    case_obj = read_json(work / "case.pretty.json", {}) or {}
    manifest = read_json(work / "input_manifest.json", {}) or {}
    rpath = Path(args.rewrites) if args.rewrites else work / "rewrites.json"
    raw = read_json(rpath, None)
    errors, warnings = [], []
    if raw is None:
        print(f"ERROR: rewrites file missing/invalid: {rpath}")
        print("Write work/rewrites.json first (see templates/rewrites.template.json).")
        return 2
    if isinstance(raw, list):
        raw = {"targets": raw}
    case_id = manifest.get("case_id") or doc.get("case_id") or "unknown-case"
    if str(raw.get("case_id") or "") != str(case_id):
        if raw.get("case_id"):
            errors.append(f"case_id mismatch: rewrites={raw.get('case_id')} manifest={case_id}")
        else:
            warnings.append("rewrites.json has no case_id; filled from input")
    doc_targets = {t["target_id"]: t for t in (doc.get("targets") or [])}
    if not doc_targets:
        errors.append("doc.json has no targets: run extract_case.py first and check the Word numbering")
    rw_targets = raw.get("targets") or []
    if not isinstance(rw_targets, list):
        errors.append("targets must be a list")
        rw_targets = []
    rw_by_id = {}
    for i, t in enumerate(rw_targets, 1):
        if not isinstance(t, dict):
            errors.append(f"targets[{i}] is not an object")
            continue
        tid = str(t.get("target_id") or t.get("id") or "").strip().upper()
        if not tid:
            errors.append(f"targets[{i}]: target_id missing")
            continue
        if tid in rw_by_id:
            errors.append(f"{tid}: duplicate target entry")
            continue
        rw_by_id[tid] = t
    for tid in doc_targets:
        if tid not in rw_by_id:
            errors.append(f"missing rewrite for target {tid}")
    for tid in rw_by_id:
        if tid not in doc_targets:
            errors.append(f"unknown target {tid} (not in document targets {sorted(doc_targets)})")

    locked_all = locked_strings_from_case(case_obj)
    out_targets = []
    all_goal_missing = 0
    for tid in sorted(doc_targets):
        dt = doc_targets[tid]
        t = copy.deepcopy(rw_by_id.get(tid) or {})
        original = dt["text"]
        orig_stripped = strip_label(original, tid)
        rep = str(t.get("replacement") or "").strip()
        t["target_id"] = tid
        t["paragraph_id"] = dt.get("paragraph_id")
        t["original"] = original
        t["replacement"] = rep
        if not rep:
            errors.append(f"{tid}: replacement is empty")
            out_targets.append(t)
            continue
        # label
        rep_stripped = strip_label(rep, tid)
        has_label_orig = bool(LABEL_STRIP_RE.match(norm_text(original))) and (
            LABEL_STRIP_RE.match(norm_text(original)).group(1) == tid)
        has_label_rep = bool(LABEL_STRIP_RE.match(norm_text(rep)))
        label_ok = True
        if has_label_orig:
            if not has_label_rep or LABEL_STRIP_RE.match(norm_text(rep)).group(1) != tid:
                errors.append(f"{tid}: replacement must start with the target label '{tid}'")
                label_ok = False
        other_labels = [x for x in ANY_LABEL_RE.findall(rep_stripped) if x != tid]
        if other_labels:
            errors.append(f"{tid}: replacement contains other target label(s) {other_labels}; do not merge passages")
        # identical / kept original
        same = norm_text(rep_stripped) == norm_text(orig_stripped)
        kept = bool(t.get("kept_original"))
        reason = str(t.get("keep_reason") or "").strip()
        if same:
            if not (kept and reason):
                errors.append(f"{tid}: replacement is identical to original; either rewrite it or set kept_original=true with keep_reason")
            t["changed"] = False
        else:
            t["changed"] = True
            if kept and not reason:
                warnings.append(f"{tid}: kept_original=true but replacement differs; add keep_reason or set kept_original=false")
        t["kept_original"] = kept
        # numbers
        on, rn = numbers(orig_stripped), numbers(rep_stripped)
        os_, rs = set(on), set(rn)
        dropped = sorted(os_ - rs)
        added = sorted(rs - os_)
        if dropped:
            errors.append(f"{tid}: number(s) dropped: {dropped} (original numbers {on}); do not remove data while removing AI phrasing")
        if added:
            errors.append(f"{tid}: new number(s) introduced: {added} (original numbers {on})")
        # signed numbers (negative values must stay negative)
        osign = {m.group(2) for m in SIGNED_NUM_RE.finditer(norm_text(orig_stripped))}
        rsign = {m.group(2) for m in SIGNED_NUM_RE.finditer(norm_text(rep_stripped))}
        if osign - rsign:
            errors.append(f"{tid}: negative sign lost for value(s): {sorted(osign - rsign)}")
        # citations
        op, rp = citation_pairs(orig_stripped), citation_pairs(rep_stripped)
        dropped_c = sorted(op - rp)
        added_c = sorted(rp - op)
        if dropped_c:
            errors.append(f"{tid}: citation/attribution pair(s) dropped or moved: {dropped_c}")
        if added_c:
            errors.append(f"{tid}: citation/attribution pair(s) introduced: {added_c}")
        onum, rnum = citation_numbers(orig_stripped), citation_numbers(rep_stripped)
        if onum - rnum:
            errors.append(f"{tid}: numeric citation(s) dropped: {sorted(onum - rnum)}")
        if rnum - onum:
            errors.append(f"{tid}: numeric citation(s) introduced: {sorted(rnum - onum)}")
        # hedging / strong / causal / negation
        oh = [m.group(0) for m in HEDGE_RE.finditer(norm_text(orig_stripped))]
        rh = [m.group(0) for m in HEDGE_RE.finditer(norm_text(rep_stripped))]
        ostrong = [m.group(0) for m in STRONG_RE.finditer(norm_text(orig_stripped))]
        rstrong = [m.group(0) for m in STRONG_RE.finditer(norm_text(rep_stripped))]
        ocausal = [m.group(0) for m in CAUSAL_RE.finditer(norm_text(orig_stripped))]
        rcausal = [m.group(0) for m in CAUSAL_RE.finditer(norm_text(rep_stripped))]
        if oh and not rh:
            errors.append(f"{tid}: hedging/uncertainty removed ({sorted(set(oh))[:5]}); claim strength must be preserved")
        if not oh and rh:
            errors.append(f"{tid}: new hedging introduced ({sorted(set(rh))[:5]}); do not weaken the original claim")
        if ostrong and not rstrong:
            errors.append(f"{tid}: original strong wording ({sorted(set(ostrong))[:4]}) removed; preserve claim strength")
        new_strong = sorted({x.lower() for x in rstrong} - {x.lower() for x in ostrong})
        if new_strong and not ostrong:
            errors.append(f"{tid}: strong/absolute claim introduced: {new_strong}")
        if ocausal and not rcausal:
            errors.append(f"{tid}: original causal wording ({sorted(set(ocausal))[:4]}) removed; preserve the causal claim as stated")
        new_causal = sorted({x.lower() for x in rcausal} - {x.lower() for x in ocausal})
        if new_causal and not ocausal:
            errors.append(f"{tid}: causal language introduced: {new_causal}")
        oneg = [m.group(0) for m in NEG_RE.finditer(norm_text(orig_stripped))]
        rneg = [m.group(0) for m in NEG_RE.finditer(norm_text(rep_stripped))]
        if oneg and not rneg:
            errors.append(f"{tid}: negation removed (original negation {sorted(set(oneg))[:4]}); this can flip the claim")
        elif len(rneg) > len(oneg) + 1:
            warnings.append(f"{tid}: negation added ({len(oneg)} -> {len(rneg)}); verify the scope is unchanged")
        # status classes
        ocls, rcls = status_classes(orig_stripped), status_classes(rep_stripped)
        for cls in ("PLANNED", "HYPOTHESIS", "EXAMPLE", "ONGOING"):
            if ocls[cls] and not rcls[cls]:
                errors.append(f"{tid}: research-status marker lost ({cls}: {ocls[cls][:3]}); do not turn plans/hypotheses/examples into findings")
        if ocls["COMPLETED"] and not rcls["COMPLETED"]:
            warnings.append(f"{tid}: completed-research marker removed ({ocls['COMPLETED'][:3]}); verify the research status is unchanged")
        if rcls["COMPLETED"] and not ocls["COMPLETED"]:
            errors.append(f"{tid}: introduces completed-research wording ({rcls['COMPLETED'][:3]}) not present in the original")
        for cls in ("PLANNED", "HYPOTHESIS", "EXAMPLE", "ONGOING"):
            if rcls[cls] and not ocls[cls]:
                warnings.append(f"{tid}: introduces new {cls} status wording ({rcls[cls][:3]}); verify")
        # units, greek, acronyms
        ou, ru = set(UNIT_RE.findall(orig_stripped)), set(UNIT_RE.findall(rep_stripped))
        if ou - ru:
            errors.append(f"{tid}: unit/symbol dropped: {sorted(ou - ru)}")
        og, rg = set(GREEK_RE.findall(orig_stripped)), set(GREEK_RE.findall(rep_stripped))
        if og - rg:
            errors.append(f"{tid}: Greek/math symbol dropped: {sorted(og - rg)}")
        oa, ra = set(ACRONYM_RE.findall(orig_stripped)), set(ACRONYM_RE.findall(rep_stripped))
        oa.discard(tid); ra.discard(tid)
        if oa - ra:
            warnings.append(f"{tid}: acronym(s) not present in rewrite: {sorted(oa - ra)} (check term preservation)")
        # locked strings
        locked_hits = []
        for s in locked_all:
            sn = norm_text(s)
            if not sn:
                continue
            if sn in norm_text(orig_stripped) and sn not in norm_text(rep_stripped):
                errors.append(f"{tid}: locked text missing from rewrite: '{s[:80]}'")
            elif sn in norm_text(orig_stripped):
                locked_hits.append(s[:80])
        # scope qualifiers
        oscope = [m.group(0) for m in SCOPE_RE.finditer(orig_stripped)]
        rscope = [m.group(0) for m in SCOPE_RE.finditer(rep_stripped)]
        if oscope and not rscope:
            warnings.append(f"{tid}: scope/condition qualifier(s) not evident in rewrite ({sorted(set(oscope))[:4]}); verify the scope is preserved")
        # edit_goal / ai_issues
        goal = str(t.get("edit_goal") or "").strip()
        if not goal:
            all_goal_missing += 1
            warnings.append(f"{tid}: edit_goal missing; state the edit instruction/objective from the Word")
        issues = t.get("ai_issues")
        if t["changed"] and not (isinstance(issues, list) and issues):
            warnings.append(f"{tid}: ai_issues empty; state which AI-style features were addressed")
        if t["changed"]:
            if not isinstance(t.get("preserved_points"), list) or not t.get("preserved_points"):
                warnings.append(f"{tid}: preserved_points empty; list the protected claims/conditions/citations")
        if not str(t.get("confidence") or "").strip():
            t["confidence"] = "medium"
        # length / effect
        ratio = round(len(rep_stripped) / max(len(orig_stripped), 1), 3)
        if ratio > 1.2:
            warnings.append(f"{tid}: rewrite expanded to {ratio:.0%} of original length; removing AI phrasing should not add bulk")
        if ratio < 0.35:
            warnings.append(f"{tid}: rewrite is only {ratio:.0%} of original length; check nothing essential was removed")
        sm_o, sm_r = style_metrics(original), style_metrics(rep)
        t["style_before"], t["style_after"] = sm_o, sm_r
        t["style_delta"] = {k: round(sm_r[k] - sm_o[k], 2) if isinstance(sm_r.get(k), (int, float)) else None
                            for k in sm_o}
        t["length_ratio"] = ratio
        t["label_ok"] = label_ok
        # auto fidelity checklist rows
        rows = []

        def row(cat, verdict, orig_ev, rep_ev, note):
            rows.append({"category": cat, "verdict": verdict, "original_evidence": orig_ev,
                         "rewrite_evidence": rep_ev, "note": note})

        numbers_ok = not dropped and not added
        row("事实与数据（数字/单位）", "preserved" if numbers_ok and not (ou - ru) else "needs_review",
            f"numbers={on}; units={sorted(ou)}", f"numbers={rn}; units={sorted(ru)}",
            "" if numbers_ok else f"dropped={dropped}, added={added}, units_dropped={sorted(ou - ru)}")
        status_ok = all((not ocls[c]) or rcls[c] for c in ("PLANNED", "HYPOTHESIS", "EXAMPLE", "ONGOING")) and \
            not (rcls["COMPLETED"] and not ocls["COMPLETED"])
        row("研究状态（计划/假设/示例/已完成）",
            "preserved" if status_ok else "needs_review",
            f"status={ {k: v[:2] for k, v in ocls.items() if v} }",
            f"status={ {k: v[:2] for k, v in rcls.items() if v} }",
            "" if status_ok else "status changed; restore the original research status")
        if op or onum:
            cit_ok = not dropped_c and not added_c and not (onum - rnum) and not (rnum - onum)
            row("引文与归属", "preserved" if cit_ok else "needs_review",
                f"pairs={sorted(op)}; numeric={sorted(onum)}",
                f"pairs={sorted(rp)}; numeric={sorted(rnum)}",
                "" if cit_ok else "citation placement/attribution changed")
        else:
            row("引文与归属", "not_applicable", "no citations in this passage", "—", "")
        strength_ok = not (oh and not rh) and not (not oh and rh) and not (new_strong and not ostrong) and \
            not (ocausal and not rcausal) and not (new_causal and not ocausal) and not (ostrong and not rstrong)
        row("证据关系与论断强度", "preserved" if strength_ok else "needs_review",
            f"hedges={sorted(set(oh))[:4]}; strong={sorted(set(ostrong))[:3]}; causal={sorted(set(ocausal))[:3]}",
            f"hedges={sorted(set(rh))[:4]}; strong={sorted(set(rstrong))[:3]}; causal={sorted(set(rcausal))[:3]}",
            "" if strength_ok else "claim strength changed; keep the original hedges/strong/causal wording")
        neg_ok = not (oneg and not rneg)
        row("否定、条件与范围", "preserved" if neg_ok else "needs_review",
            f"negation={sorted(set(oneg))[:4]}; scope={sorted(set(oscope))[:4]}",
            f"negation={sorted(set(rneg))[:4]}; scope={sorted(set(rscope))[:4]}",
            "" if neg_ok else "negation dropped; restore it")
        term_ok = not (ou - ru) and not (og - rg) and not any("locked text missing" in e for e in errors if e.startswith(tid + ":"))
        row("术语、单位与锁定文本", "preserved" if term_ok else "needs_review",
            f"acronyms={sorted(oa)}; units={sorted(ou)}; locked={locked_hits}",
            f"acronyms={sorted(ra)}; units={sorted(ru)}",
            "" if term_ok else "check terminology/units/locked text")
        row("编辑范围（仅该编号段）", "preserved" if label_ok and not other_labels else "needs_review",
            f"target={tid}; paragraph={dt.get('paragraph_id')}",
            "replacement keeps only this target" if label_ok and not other_labels else "label/scope issue",
            "")
        better = (sm_r["boilerplate_hits"] < sm_o["boilerplate_hits"]) or \
                 (sm_r["repeated_5grams"] < sm_o["repeated_5grams"]) or \
                 (sm_r["nominalization"] < sm_o["nominalization"]) or \
                 (sm_r["chars"] < sm_o["chars"] * 0.9 and not same)
        if same:
            eff_verdict = "not_applicable"
            eff_note = "original kept" + (f": {reason}" if reason else "")
        else:
            eff_verdict = "preserved" if (better or t["changed"]) else "needs_review"
            eff_note = f"chars {sm_o['chars']}->{sm_r['chars']}; boilerplate {sm_o['boilerplate_hits']}->{sm_r['boilerplate_hits']}; " \
                       f"repeated 5-grams {sm_o['repeated_5grams']}->{sm_r['repeated_5grams']}; " \
                       f"nominalization {sm_o['nominalization']}->{sm_r['nominalization']}"
            if not better:
                warnings.append(f"{tid}: no measurable AI-style improvement (boilerplate/repetition/nominalization/length unchanged)")
        row("去 AI 味改写效果", eff_verdict,
            f"chars={sm_o['chars']}, boilerplate={sm_o['boilerplate_hits']}, repeat5={sm_o['repeated_5grams']}, nominal={sm_o['nominalization']}",
            f"chars={sm_r['chars']}, boilerplate={sm_r['boilerplate_hits']}, repeat5={sm_r['repeated_5grams']}, nominal={sm_r['nominalization']}",
            eff_note)
        t["checklist_rows"] = rows
        out_targets.append(t)

    # aggregated summary
    changed = sum(1 for t in out_targets if t.get("changed"))
    kept = sum(1 for t in out_targets if t.get("kept_original") and not t.get("changed"))
    summary = {
        "case_id": case_id,
        "targets_expected": len(doc_targets),
        "targets_rewritten": len(out_targets),
        "changed": changed,
        "kept_original": kept,
        "boilerplate_before": sum((t.get("style_before") or {}).get("boilerplate_hits", 0) for t in out_targets),
        "boilerplate_after": sum((t.get("style_after") or {}).get("boilerplate_hits", 0) for t in out_targets),
        "chars_before": sum((t.get("style_before") or {}).get("chars", 0) for t in out_targets),
        "chars_after": sum((t.get("style_after") or {}).get("chars", 0) for t in out_targets),
        "errors": len(errors),
        "warnings": len(warnings),
    }
    validation = {"case_id": case_id, "summary": summary, "errors": errors, "warnings": warnings}
    write_json(work / "rewrites.validated.json", {"case_id": case_id, "targets": out_targets,
                                                  "uncertainties": raw.get("uncertainties") or [],
                                                  "validation": validation})
    write_json(work / "validation_report.json", validation)
    checklist = {"case_id": case_id, "generated_from": "validate_rewrites.py",
                 "targets": [{"target_id": t["target_id"], "paragraph_id": t.get("paragraph_id"),
                              "kept_original": bool(t.get("kept_original")), "rows": t.get("checklist_rows") or []}
                             for t in out_targets]}
    write_json(work / "checklist.generated.json", checklist)

    print(f"TARGETS: {len(out_targets)}/{len(doc_targets)}  changed={changed} kept={kept}")
    print(f"STYLE: boilerplate {summary['boilerplate_before']} -> {summary['boilerplate_after']}; "
          f"chars {summary['chars_before']} -> {summary['chars_after']}")
    print(f"ERRORS={len(errors)} WARNINGS={len(warnings)}")
    for e in errors:
        print("ERROR:", e)
    for w in warnings:
        print("WARNING:", w)
    if errors:
        print("RESULT: FAIL")
        return 1
    print("RESULT: PASS")
    print("NEXT: run assemble_outputs.py --input /input --work /app/work --output /app/output")
    return 0


if __name__ == "__main__":
    sys.exit(main())
