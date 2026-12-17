#!/usr/bin/env python3
"""Deterministic *seed* scan of the manuscript.

This script does NOT decide the final review. It produces sentence anchors and
candidate leads (with quotes and block locators) so the agent can verify each
lead against the full text and add its own semantic findings.

Outputs (in --work):
  sentences.json   every sentence with {sid, block_id, section, page, index, text}
  signals.json     claims seed, promises, citations, numbers, stats, design hints
  candidates.json  candidate findings with category/type/severity_hint/verify
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditlib import norm_text, read_json, split_sentences, truncate, write_json  # noqa: E402

STOP = set("""a an the and or but if then than that this these those there their they them we our us
is are was were be been being have has had do does did can could may might must should would will
with without within into from for by of to in on at as about between among during after before under
over across study studies result results show shows found find finding findings we our this these
using used use based data analysis analyses paper article work here also more most such not no nor
which who whom whose what when where why how whether whether while whereas although though because
therefore thus however moreover furthermore additionally""".split())

DESIGN_RE = re.compile(
    r"\b(observational|cross[- ]sectional|cross[- ]section|retrospective|prospective cohort|cohort stud(?:y|ies)|"
    r"survey|questionnaire|correlational|ecological stud(?:y|ies)|case[- ]control|secondary analysis|"
    r"registry|claims data|existing data|convenience sample|single[- ]cent(?:re|er)|pilot stud(?:y|ies)|"
    r"quasi[- ]experimental|non[- ]?randomi[sz]ed|not randomi[sz]ed|association stud(?:y|ies)|"
    r"retrospective chart|chart review|consecutive sample|self[- ]reported)\b", re.I)
CAUSAL_RE = re.compile(
    r"\b(caus(?:e|es|ed|ing)|leads? to|led to|results? in|resulted in|drives?|drove|induces?|induced|"
    r"triggers?|triggered|attributable to|due to|because of|promotes?|promoted|produces?|produced|"
    r"accounts? for|responsible for|gives? rise to|gives? rise)\b|导致|引起|造成|促使|使得|驱动|引发|归因于|决定了", re.I)
HEDGE_RE = re.compile(
    r"\b(may|might|can|could|suggest(?:s|ed|ing)?|likely|possibly|potentially|appears? to|"
    r"associated with|correlat(?:e|ed|es|ion)|is consistent with|we cannot|do(?:es)? not (?:establish|imply|allow)|"
    r"causal(?:ity)? (?:cannot|can not)|not (?:sufficient|able) to|hypothesi[sz]e)\b|可能|提示|相关|表明可能|尚不能", re.I)
ABSOLUTE_RE = re.compile(
    r"\b(proves?|proven|conclusively|definitively|unequivocally|establishes?|demonstrates? that|"
    r"confirms? that|unprecedented|for the first time|always|never|none of|all of the (?:patients|participants|subjects|samples))\b|"
    r"首次|证明|证实|绝对|总是|从不|所有患者均", re.I)
PROMISE_RE = re.compile(
    r"\b(we aim(?:ed)? to|this (?:study|paper|work|article) aims? to|we (?:investigate|investigated|examine|examined|"
    r"test|tested|assess|assessed|evaluate|evaluated|explore|explored|hypothesi[sz]e[ds]?|set out to|sought to)|"
    r"here we|objective of this (?:study|paper|work)|to determine whether|we asked whether)\b|"
    r"本研究(?:旨在|目的|探讨|分析|考察)|本文(?:旨在|研究|探讨)|我们(?:假设|检验|考察)", re.I)
CLAIM_MARK_RE = re.compile(
    r"\b(we (?:show|demonstrate|find|found|report|conclude|propose|argue|reveal)|our (?:results?|data|findings?)|"
    r"these (?:results?|findings?|data)|this suggests?|suggest(?:s|ing)? that|indicat(?:e|es|ing) that|"
    r"demonstrat(?:e|es) that|reveal(?:s)? that|provides? evidence|is associated with|correlat(?:es|ed) with|"
    r"taken together|evidence (?:suggests?|indicates?))\b|"
    r"表明|显示|证明|揭示|说明|证实|我们发现|本研究表明|结果表明|提示|相关", re.I)
STATS_P_RE = re.compile(r"\bp\s*[<>=]\s*0?\.\d+|\bp\s*=\s*\.\d+", re.I)
TEST_EVIDENCE_RE = re.compile(
    r"\b(n\s*=|N\s*=|95%\s*CI|t\s*\(|F\s*\(|χ2|χ²|chi[- ]square|z\s*=|r\s*=|OR\s*=|HR\s*=|RR\s*=|β\s*=|beta\s*=|"
    r"t-test|t test|ANOVA|Wilcoxon|Mann[- ]Whitney|Kruskal|regression|mixed[- ]effects?|logistic|"
    r"Cox|Kaplan|Fisher|Spearman|Pearson|bootstrap|permutation)\b", re.I)
CITATION_NUM_RE = re.compile(r"\[(\d+(?:\s*[-–,]\s*\d+)*)\]")
CITATION_AY_RE = re.compile(
    r"\(([A-Z][A-Za-z\-']+(?:\s+(?:et al\.?|and\s+[A-Z][A-Za-z\-']+|&\s*[A-Z][A-Za-z\-']+))?"
    r",?\s*(?:19|20)\d{2}[a-z]?(?:;\s*[^)]{0,80})?)\)")
CITATION_NARR_RE = re.compile(
    r"\b([A-Z][A-Za-z\-']+)\s+(?:et al\.?|and\s+[A-Z][A-Za-z\-']+)\s*\(((?:19|20)\d{2}[a-z]?)\)")
NUMBER_RE = re.compile(
    r"(?<![\w.])(\d+(?:\.\d+)?)\s*(%|percent|percentage points?|pp\b|mg|g|kg|µg|μg|ml|mL|L\b|μM|µM|mM|nM|"
    r"h\b|hr|hours?|days?|weeks?|months?|years?|minutes?|min\b|°C|K\b|mm|cm|km|Hz|kHz|MHz|"
    r"fold|x\b|×|bp\b|kb\b|Mb\b|cells?|patients?|participants?|subjects?)", re.I)
ABBREV_DEF_RE = re.compile(r"\(([A-Z][A-Za-z0-9\-]{1,9})\)")
COMMON_ABBR = set("""DNA RNA PCR RT MRI CT PET EEG ECG BMI SD SE SEM CI OR HR RR ANOVA USA UK EU WHO UN
HIV AIDS COVID COVID-19 SARS SARS-CoV-2 mRNA siRNA CRISPR ELISA NMR MS HPLC LC MS/MS GCaMP GFP RFP YFP
ATP ADP NAD NADH GTP GDP DNA/RNA SPSS R SAS Stata SPSS AI ML NLP SVM RF CNN RNN LSTM LLM LLMs GPU CPU
IQR ROC AUC PR PPV NPV FDA IRB CONSORT STROBE PRISMA CI95 Fig Figs Eq Table Tables No Suppl""".split())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    work = Path(args.work)
    paper = read_json(work / "paper.json", {}) or {}
    blocks = paper.get("blocks") or []
    if not blocks:
        print("NO PAPER BLOCKS: run extract_paper.py first; status=", paper.get("parse_status"))
        return 2

    sentences = []
    for bi, b in enumerate(blocks):
        for si, s in enumerate(split_sentences(b["text"]), 1):
            sentences.append({
                "sid": f"{b['id']}#s{si}", "block_id": b["id"], "section": b.get("section", ""),
                "page": b.get("page", 1), "index": si, "text": s,
            })
    write_json(work / "sentences.json", sentences)
    by_block = {}
    for b in blocks:
        by_block[b["id"]] = b

    def loc(sent):
        return {"block_id": sent["block_id"], "section": sent["section"],
                "page": sent["page"], "sentence_index": sent["index"],
                "sentence_id": sent["sid"]}

    def resolve_sent(block_id, index):
        if isinstance(index, str):
            index = index.lstrip("s")
        try:
            index = int(index)
        except Exception:
            return None
        for s in sentences:
            if s["block_id"] == block_id and s["index"] == index:
                return s
        return None

    def section_kind(sec):
        s = sec.lower()
        if "abstract" in s or "summary" in s or "摘要" in s:
            return "abstract"
        if "introduction" in s or "background" in s or "引言" in s or "背景" in s:
            return "intro"
        if "method" in s or "material" in s or "方法" in s:
            return "methods"
        if "result" in s or "finding" in s or "结果" in s:
            return "results"
        if "discussion" in s or "讨论" in s:
            return "discussion"
        if "conclusion" in s or "结论" in s:
            return "conclusion"
        if "reference" in s or "bibliography" in s or "参考文献" in s:
            return "references"
        if "limitation" in s or "局限" in s:
            return "limitations"
        if "appendix" in s or "supplement" in s or "附录" in s:
            return "appendix"
        return "other"

    candidates = []
    cid = 0

    def add_candidate(check, category, ctype, severity, sent, why, verify, quote=None):
        nonlocal cid
        cid += 1
        candidates.append({
            "candidate_id": f"C{cid:02d}", "check": check, "category": category,
            "type": ctype, "severity_hint": severity,
            "quote": quote if quote is not None else sent["text"],
            "locator": loc(sent) if sent else None,
            "why": why, "verify": verify,
        })

    # design indicators (methods blocks) --------------------------------------
    design_hits = []
    for s in sentences:
        if section_kind(s["section"]) in ("methods", "other", "intro"):
            m = DESIGN_RE.search(s["text"])
            if m:
                design_hits.append({"sid": s["sid"], "term": m.group(0), "section": s["section"],
                                    "text": truncate(s["text"], 300)})
    design_terms = sorted({h["term"].lower() for h in design_hits})

    # promises ---------------------------------------------------------------
    NEGATED = re.compile(r"\b(did not|do not|does not|didn't|not examine|not investigate|not assess|"
                         r"not analy[sz]e|not measure|not test|future (?:work|studies|research)|"
                         r"beyond the scope|left for future)\b", re.I)
    results_text = " ".join(s["text"] for s in sentences
                            if section_kind(s["section"]) in ("results", "discussion", "conclusion")
                            and not NEGATED.search(s["text"]))
    results_low = results_text.lower()
    STOP.update({"aimed", "aim", "aims", "investigate", "investigated", "examine", "examined", "test",
                 "tested", "assess", "assessed", "evaluate", "evaluated", "explore", "explored",
                 "determine", "determined", "whether", "understand", "clarify", "study", "paper", "work"})
    promises = []
    for s in sentences:
        if section_kind(s["section"]) not in ("abstract", "intro"):
            continue
        if PROMISE_RE.search(s["text"]):
            toks = [w.lower() for w in re.findall(r"[A-Za-z][A-Za-z\-]{3,}", s["text"])]
            words = [w for w in toks if w not in STOP]
            salient = [w for w in dict.fromkeys(words) if w not in STOP]
            present = [w for w in salient if w in results_low]
            ratio = len(present) / max(len(salient), 1)
            bigrams = [f"{a} {b}" for a, b in zip(words, words[1:]) if a != b]
            bigrams = list(dict.fromkeys(bigrams))
            present_bg = [b for b in bigrams if b in results_low]
            bg_ratio = len(present_bg) / max(len(bigrams), 1)
            promises.append({"sid": s["sid"], "text": s["text"], "salient": salient,
                             "present_in_results": present, "coverage": round(ratio, 2),
                             "bigrams": bigrams[:12], "present_bigrams": present_bg[:12],
                             "bigram_coverage": round(bg_ratio, 2)})
    # emit candidate only for promises with low coverage
    promise_by_sid = {p["sid"]: p for p in promises}
    for p in promises:
        low_cov = p["coverage"] < 0.45 or (len(p["bigrams"]) >= 3 and p["bigram_coverage"] < 0.34)
        if len(p["salient"]) >= 4 and low_cov:
            s = resolve_sent(*p["sid"].split("#"))
            if s:
                add_candidate("promise_delivery", "consistency", "insufficient_evidence", "major", s,
                              f"Introduction/Abstract promises an analysis or question (salient terms {p['salient'][:6]}); "
                              f"Results+Discussion match only {p['coverage']:.0%} of those terms ({p['present_in_results']}) "
                              f"and {p['bigram_coverage']:.0%} of key phrases ({p['present_bigrams']}). "
                              "The promised analysis may be missing from the results.",
                              "Search Results/Discussion/Tables for this analysis; if truly absent, report as an "
                              "unfulfilled promise and lower the introduction claim; if present under synonyms, discard.")

    # causal language from non-causal design --------------------------------
    for s in sentences:
        sk = section_kind(s["section"])
        if sk not in ("abstract", "discussion", "conclusion", "results", "intro", "other"):
            continue
        cm = CAUSAL_RE.search(s["text"])
        if not cm:
            continue
        if HEDGE_RE.search(s["text"]):
            continue
        if design_terms:
            add_candidate("causal_from_design", "argument", "error", "major", s,
                          f"Causal wording '{cm.group(0)}' appears while the Methods describe a non-causal design "
                          f"({', '.join(design_terms[:4])}); no randomisation/intervention is apparent. "
                          "This reads as a causal conclusion from an association design.",
                          "Confirm the design in Methods (intervention/RCT vs observational). If observational, "
                          "confirm no causal identification strategy (instrumental variable, difference-in-differences, "
                          "randomisation). If none: report 'causal claim beyond design' and suggest replacing the causal "
                          "verb with an association statement plus explicit limitation.")

    # absolute / strong claims ------------------------------------------------
    for s in sentences:
        sk = section_kind(s["section"])
        if sk not in ("abstract", "discussion", "conclusion", "results"):
            continue
        m = ABSOLUTE_RE.search(s["text"])
        if not m:
            continue
        if HEDGE_RE.search(s["text"]) and not re.search(r"\b(proves?|conclusively|definitively|unequivocally)\b", s["text"], re.I):
            continue
        if re.search(r"\b(not|no|never)\b[^.]{0,25}\b(prove|establish|confirm|demonstrate)", s["text"], re.I):
            continue
        add_candidate("strong_claim", "argument", "error", "major", s,
                      f"Unqualified strong wording '{m.group(0)}' with no hedge. Check whether the evidence is a "
                      "single study/intervention with limited sample or an association design.",
                      "Check whether the quoted sentence is about this study's own evidence vs a cited prior claim. "
                      "If own evidence is limited (n small, single centre, observational, no replication), report an "
                      "overclaim and propose a softened sentence.")

    # citations ---------------------------------------------------------------
    refs = paper.get("references") or []
    ref_nums = sorted({r["ref_id"] for r in refs if r.get("ref_id") is not None})
    ref_text_norm = " ".join(r["raw"] for r in refs).lower()
    numeric_calls = {}
    ay_calls = {}
    for s in sentences:
        if section_kind(s["section"]) in ("references",):
            continue
        for m in CITATION_NUM_RE.finditer(s["text"]):
            nums = []
            for part in re.split(r",", m.group(1)):
                part = part.strip()
                rm = re.match(r"(\d+)\s*[-–]\s*(\d+)", part)
                if rm:
                    a, b = int(rm.group(1)), int(rm.group(2))
                    nums.extend(range(a, min(b, a + 60) + 1))
                elif part.isdigit():
                    nums.append(int(part))
            for n in nums:
                numeric_calls.setdefault(n, []).append(s)
        for m in CITATION_AY_RE.finditer(s["text"]):
            inner = m.group(1)
            ay_calls.setdefault(inner, []).append(s)
        for m in CITATION_NARR_RE.finditer(s["text"]):
            ay_calls.setdefault(f"{m.group(1)} {m.group(2)}", []).append(s)

    num_refs_total = len(refs)
    for n, sents in sorted(numeric_calls.items()):
        if not refs:
            add_candidate("citation_reference_list", "citation", "unverifiable", "major", sents[0],
                          f"Text cites reference [{n}] but the reference list could not be parsed "
                          f"({num_refs_total} entries). Citation support cannot be verified.",
                          "Check whether the paper has a references section; if missing, report as a norm issue; "
                          "if present but unparsed, extract the reference entry manually.")
        elif n not in ref_nums and num_refs_total:
            add_candidate("citation_reference_list", "citation", "error", "major", sents[0],
                          f"In-text citation [{n}] has no matching entry in the reference list "
                          f"(entries parsed: {ref_nums[:5]}… max={max(ref_nums) if ref_nums else 0}).",
                          "Check the reference list manually. If no entry exists, report broken citation; if the "
                          "list uses different numbering, discard.")
    for inner, sents in ay_calls.items():
        key = inner.lower()
        surname = re.match(r"([A-Z][A-Za-z\-']+)", inner)
        year = re.search(r"(19|20)\d{2}", inner)
        if not (surname and year):
            continue
        sn = surname.group(1).lower()
        yr = year.group(0)
        if ref_text_norm and not (sn in ref_text_norm and yr in ref_text_norm):
            add_candidate("citation_reference_list", "citation", "error", "major", sents[0],
                          f"In-text citation '{inner}' not found in the parsed reference list "
                          f"(surname '{surname.group(1)}', year {yr}).",
                          "Check whether the reference entry exists under a different spelling/year. If missing, "
                          "report an unsupported citation; if the list could not be parsed, mark needs_review.")

    # statistics --------------------------------------------------------------
    n_values = []
    for s in sentences:
        if section_kind(s["section"]) in ("references",):
            continue
        for m in re.finditer(r"\b[Nn]\s*=\s*(\d{1,6})", s["text"]):
            n_values.append({"n": int(m.group(1)), "sid": s["sid"], "section": s["section"],
                             "text": truncate(s["text"], 200)})
    distinct_n = sorted({v["n"] for v in n_values})
    if len(distinct_n) >= 2:
        # drop common harmless pairs (e.g., 2 groups)
        first_sent = None
        for v in n_values:
            first_sent = resolve_sent(*v["sid"].split("#"))
            break
        if first_sent:
            add_candidate("n_consistency", "consistency", "insufficient_evidence", "minor", first_sent,
                          f"Sample sizes reported with 'n =' differ across the manuscript: {distinct_n[:8]}. "
                          "Could be subgroup counts or an inconsistency.",
                          "Check each occurrence's context (total sample vs subgroup vs analysed subset). Report only "
                          "if the same population is described with conflicting totals.")
    p_without_stats = 0
    for s in sentences:
        if section_kind(s["section"]) in ("references", "methods"):
            continue
        if STATS_P_RE.search(s["text"]) and not TEST_EVIDENCE_RE.search(s["text"]):
            p_without_stats += 1
            if p_without_stats <= 8:
                add_candidate("stats_reporting", "statistics", "insufficient_evidence", "major", s,
                              "A p-value is reported but the sentence lacks the test name, statistic, degrees of "
                              "freedom, sample size or CI needed to reproduce it.",
                              "Look at the surrounding paragraph/table for test name and n. If absent there too, "
                              "report incomplete statistical reporting (not that the p-value is wrong).")
        if re.search(r"\b(trend|trends|trending)\s+(?:towards?|toward)?\s*significan|marginally significant|"
                     r"approached significance|near[- ]significan|borderline significan", s["text"], re.I):
            add_candidate("stats_wording", "statistics", "error", "major", s,
                          "Non-significant result described as a 'trend toward significance' / 'marginally significant'.",
                          "Confirm the p-value/test. If p >= alpha, report the wording as over-interpreting a "
                          "non-significant result and suggest reporting p and calling it not significant.")
        for m in STATS_P_RE.finditer(s["text"]):
            try:
                pv = float(re.search(r"0?\.\d+", m.group(0)).group(0))
            except Exception:
                continue
            if pv >= 0.05 and re.search(r"\bsignificant(?:ly)?\b", s["text"], re.I) and not re.search(r"not\s+significant|non[- ]significant", s["text"], re.I):
                add_candidate("stats_wording", "statistics", "error", "major", s,
                              f"Text calls the result 'significant' but reports p = {pv:g} (>= 0.05).",
                              "Verify the p-value and the wording. If p >= 0.05, report the contradiction and propose "
                              "corrected wording.")
                break

    # abstract numbers traceability -------------------------------------------
    body_non_abstract = " ".join(s["text"] for s in sentences if section_kind(s["section"]) not in ("abstract", "references"))
    body_norm = body_non_abstract.lower()
    seen_missing = set()
    for s in sentences:
        if section_kind(s["section"]) != "abstract":
            continue
        for m in NUMBER_RE.finditer(s["text"]):
            num = m.group(1)
            unit = m.group(2) or ""
            if re.fullmatch(r"(19|20)\d{2}", num):
                continue
            token = f"{num}{unit}"
            if num in seen_missing:
                continue
            # search body as number (word bounded)
            found = re.search(r"(?<![\d.])" + re.escape(num) + r"(?![\d])", body_norm) is not None
            if not found:
                seen_missing.add(num)
                add_candidate("abstract_number", "consistency", "insufficient_evidence", "major", s,
                              f"Number '{num}{(' ' + unit).strip() if unit else ''}' appears in the Abstract but the "
                              "same value does not occur anywhere in the main text.",
                              "Check tables/figures/supplement for this value. If it is reported nowhere in the body, "
                              "report abstract-body inconsistency; if it comes from a table not extracted, discard.")

    # stats / claim seed ------------------------------------------------------
    claims_seed = []
    for s in sentences:
        sk = section_kind(s["section"])
        if sk in ("references", "methods"):
            continue
        if CLAIM_MARK_RE.search(s["text"]):
            strength = "hedged" if HEDGE_RE.search(s["text"]) else (
                "absolute" if ABSOLUTE_RE.search(s["text"]) else "assertive")
            design = "causal" if CAUSAL_RE.search(s["text"]) else "associative"
            claims_seed.append({"sid": s["sid"], "section": s["section"], "text": s["text"],
                                "strength": strength, "relation": design, "has_number": bool(re.search(r"\d", s["text"]))})

    # abbreviations -----------------------------------------------------------
    abbr_first = {}
    for s in sentences:
        if section_kind(s["section"]) in ("references",):
            continue
        for tok in re.findall(r"\b[A-Z]{2,6}\b", s["text"]):
            if tok in COMMON_ABBR or tok.isdigit():
                continue
            abbr_first.setdefault(tok, s)
    defined = set()
    for s in sentences:
        for tok in ABBREV_DEF_RE.findall(s["text"]):
            defined.add(tok)
    abbr_undefined = []
    full_text_so_far = ""
    # per-token check: definition must occur at/before first use in the same or earlier sentence
    sent_index = {s["sid"]: i for i, s in enumerate(sentences)}
    for tok, s in abbr_first.items():
        first_i = sent_index[s["sid"]]
        ok = False
        for j in range(0, first_i + 1):
            t = sentences[j]["text"]
            if tok in ABBREV_DEF_RE.findall(t) or re.search(r"\(" + re.escape(tok) + r"\)", t):
                ok = True
                break
        if not ok:
            abbr_undefined.append({"token": tok, "sid": s["sid"], "section": s["section"]})
    for item in abbr_undefined[:4]:
        s = resolve_sent(*item["sid"].split("#"))
        if s:
            add_candidate("abbreviation", "norms", "norm", "minor", s,
                          f"Abbreviation '{item['token']}' is used without a visible definition at/near first use.",
                          "Check the text (or figure/table legend) for a definition. If truly undefined, report as a "
                          "minor norm issue; skip common field abbreviations.")

    # missing sections --------------------------------------------------------
    missing = paper.get("missing_required_sections") or []
    all_text_low = " ".join(b["text"] for b in blocks).lower()
    sec_names_low = " | ".join(paper.get("section_names") or []).lower()
    optional_missing = []
    for canon, keys in [("limitations", ["limitation", "局限"]),
                        ("data_availability", ["data availability", "数据可用性"]),
                        ("conflict_of_interest", ["conflict", "competing interest", "利益冲突"]),
                        ("funding", ["funding", "financial support", "基金", "资助"])]:
        if not any(k in sec_names_low for k in keys):
            optional_missing.append(canon)
    human_animal = bool(re.search(r"\b(patients|participants|human subjects|healthy volunteers|mice|rats|animals?)\b|患者|受试者|志愿者|小鼠|大鼠", all_text_low))
    if human_animal and not any(k in sec_names_low for k in ["ethics", "ethic", "伦理"]):
        optional_missing.append("ethics")

    # sentence count summary
    section_counts = {}
    for s in sentences:
        section_counts[s["section"]] = section_counts.get(s["section"], 0) + 1

    signals = {
        "sentence_count": len(sentences),
        "section_sentence_counts": section_counts,
        "design_terms": design_terms,
        "design_hits": design_hits[:20],
        "promises": promises,
        "claims_seed": claims_seed,
        "citations": {
            "numeric": {str(k): [s["sid"] for s in v] for k, v in sorted(numeric_calls.items())},
            "author_year": {k: [s["sid"] for s in v] for k, v in sorted(ay_calls.items())},
            "reference_count": len(refs),
            "reference_numbers": ref_nums[:100],
        },
        "n_values": n_values[:30],
        "missing_required_sections": missing,
        "missing_optional_sections": optional_missing,
        "abbreviations_undefined": abbr_undefined[:10],
    }
    write_json(work / "signals.json", signals)
    write_json(work / "candidates.json", candidates)

    print(f"SENTENCES: {len(sentences)}")
    print("SECTION_SENTENCE_COUNTS:", section_counts)
    print(f"PROMISES: {len(promises)}  (low-coverage: {sum(1 for p in promises if p['coverage'] < 0.35)})")
    print(f"DESIGN_TERMS: {design_terms[:8]}")
    print(f"CLAIMS_SEED: {len(claims_seed)}")
    print(f"CITATIONS: numeric={len(numeric_calls)} author_year={len(ay_calls)} refs_parsed={len(refs)}")
    print(f"N_VALUES: {distinct_n[:8]}")
    print(f"MISSING_REQUIRED_SECTIONS: {missing}")
    print(f"MISSING_OPTIONAL_SECTIONS: {optional_missing}")
    print(f"ABBREVIATIONS_UNDEFINED: {[a['token'] for a in abbr_undefined[:6]]}")
    print(f"CANDIDATES: {len(candidates)} -> {work / 'candidates.json'}")
    for c in candidates[:12]:
        print(f"  [{c['candidate_id']}] {c['check']}/{c['category']}/{c['severity_hint']}: {truncate(c['quote'], 110)}")
    print("NOTE: candidates are LEADS only. Verify each against the full text and add semantic findings of your own.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
