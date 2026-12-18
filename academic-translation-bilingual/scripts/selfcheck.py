#!/usr/bin/env python3
"""End-to-end self-check on a synthetic EN->ZH academic translation + negative tests.

Usage: python3 selfcheck.py --work /app/work [--examples-dir /skills/weekly-skill/examples]

Synthetic source (NOT a hidden/formal case): a 21-segment English paper (title, 6 headings,
11 sentences, 3 references) on visible-light TiO2 photocatalysis of rhodamine B, with numbers,
units, numeric/author-year citations, hedges, negation, an input glossary CSV and an
output_contract shaped like the public example (deliverable/preserved_facts/evidence_map/change_log).
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
from skillkit import read_json, write_json  # noqa: E402

CASE = {
    "case_id": "SELF-TR-01",
    "task_instruction": "Translate the English manuscript into Chinese and produce a bilingual aligned version "
                        "with source mapping.",
    "target_language": "zh",
    "output_contract": {
        "case_id": "原样保留",
        "deliverable": "可编辑的目标文稿",
        "preserved_facts": "数字、术语、引用与来源的保留记录",
        "evidence_map": "关键论断到来源定位的映射",
        "change_log": "修改动作、原因、人工确认项和未解决问题",
    },
    "source": {"title": "Synthetic visible-light photocatalysis paper", "doi": None},
}

TASK_MD = """# Synthetic translation task (self-check case)

Translate the English manuscript into Simplified Chinese. Deliver an editable Chinese manuscript,
a bilingual aligned version, and records of preserved numbers/terms/citations with key claims mapped
to source segments.
"""

GLOSSARY_CSV = """source,target,note
Visible light,可见光,photocatalysis context
TiO2,TiO2,keep chemical formula
Rhodamine B,罗丹明 B,dye name
"""

MANUSCRIPT = """Rapid removal of rhodamine B by TiO2 under visible light

Abstract

We report that TiO2 removes 92.5% of rhodamine B within 30 min at 25 °C. The maximum adsorption capacity was 45.2 mg/g (n = 3 replicates). These results suggest that the process may be reused, but it is not effective at pH 2 [1,2]. Previous work (Smith et al., 2019) showed similar behavior.

1. Introduction

Rhodamine B is a common model dye [3]. However, the removal efficiency may depend on the catalyst, and no study has reported the effect at low concentration (0.50 mg/L) in detail.

2. Methods

Samples were prepared with 0.50 mg/L rhodamine B and 0.25 g/L TiO2. The budget was 500 USD.

3. Results

The removal efficiency was 92.5% after 30 min (Table 1). We observed no significant loss of activity after 5 cycles.

4. Limitations

The reusability test was not performed at 5 °C and the long-term stability remains unclear.

References

[1] Smith, J. et al. (2019). Visible-light photocatalysis. J. Catal. 12, 100-110.

[2] Lee, K. (2020). TiO2 surfaces. Surf. Sci. 45, 55-60.

[3] Wang, L. (2018). Dye degradation. Water Res. 30, 1-9.
"""

TRANS = {
    "Rapid removal of rhodamine B by TiO2 under visible light": "可见光下 TiO2 快速去除罗丹明 B",
    "Abstract": "摘要",
    "We report that TiO2 removes 92.5% of rhodamine B within 30 min at 25 °C.":
        "我们报道 TiO2 在 25 °C 下于 30 min 内去除了 92.5% 的罗丹明 B。",
    "The maximum adsorption capacity was 45.2 mg/g (n = 3 replicates).":
        "最大吸附容量为 45.2 mg/g（n = 3 次重复）。",
    "These results suggest that the process may be reused, but it is not effective at pH 2 [1,2].":
        "这些结果提示该过程或许可以重复使用，但在 pH 2 时并不有效 [1,2]。",
    "Previous work (Smith et al., 2019) showed similar behavior.":
        "先前的工作（Smith 等，2019）显示了类似的行为。",
    "1. Introduction": "1. 引言",
    "Rhodamine B is a common model dye [3].": "罗丹明 B 是一种常用的模型染料 [3]。",
    "However, the removal efficiency may depend on the catalyst, and no study has reported the effect at low "
    "concentration (0.50 mg/L) in detail.":
        "然而，去除率可能取决于催化剂，且尚无研究详细报道低浓度（0.50 mg/L）下的效应。",
    "2. Methods": "2. 方法",
    "Samples were prepared with 0.50 mg/L rhodamine B and 0.25 g/L TiO2.":
        "样品用 0.50 mg/L 罗丹明 B 和 0.25 g/L TiO2 配制。",
    "The budget was 500 USD.": "预算为 500 USD。",
    "3. Results": "3. 结果",
    "The removal efficiency was 92.5% after 30 min (Table 1).":
        "去除率在 30 min 后为 92.5%（表 1）。",
    "We observed no significant loss of activity after 5 cycles.":
        "我们在 5 次循环后未观察到活性显著损失。",
    "4. Limitations": "4. 局限",
    "The reusability test was not performed at 5 °C and the long-term stability remains unclear.":
        "可重复使用性测试未在 5 °C 下进行，长期稳定性仍不明确。",
    "References": "参考文献",
}

GLOSSARY = [
    {"source_term": "rhodamine B", "target_term": "罗丹明 B", "note": "dye name (input glossary)"},
    {"source_term": "TiO2", "target_term": "TiO2", "note": "keep chemical formula (input glossary)"},
    {"source_term": "visible light", "target_term": "可见光", "note": "photocatalysis context (input glossary)"},
    {"source_term": "adsorption capacity", "target_term": "吸附容量", "note": "mg/g metric"},
    {"source_term": "removal efficiency", "target_term": "去除率", "note": "percent metric"},
    {"source_term": "catalyst", "target_term": "催化剂", "note": ""},
    {"source_term": "reusability", "target_term": "可重复使用性", "note": "reuse after cycles"},
    {"source_term": "dye", "target_term": "染料", "note": ""},
]


def run(script, *args, expect=0):
    cmd = [sys.executable, str(SCRIPTS / script), *args]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if expect is not None and res.returncode != expect:
        print(f"--- unexpected exit {res.returncode} for {script}:")
        print(res.stdout[-2500:])
        print(res.stderr[-2500:])
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--examples-dir", default=None)
    args = ap.parse_args()
    root = Path(args.work) / "_selfcheck_tr"
    if root.exists():
        shutil.rmtree(root)
    inp = root / "input"
    work = root / "work"
    out = root / "output"
    inp.mkdir(parents=True)
    work.mkdir(parents=True)
    out.mkdir(parents=True)
    checks = []

    def check(name, cond, detail=""):
        checks.append((name, bool(cond)))
        print(("PASS " if cond else "FAIL ") + name + ("" if cond else f" :: {detail}"))
        return bool(cond)

    write_json(inp / "case.json", CASE)
    (inp / "task.md").write_text(TASK_MD, encoding="utf-8")
    (inp / "glossary.csv").write_text(GLOSSARY_CSV, encoding="utf-8")
    (inp / "manuscript.txt").write_text(MANUSCRIPT, encoding="utf-8")

    r = run("discover_input.py", "--input", str(inp), "--work", str(work))
    check("discover exit 0", r.returncode == 0)
    r = run("source_extract.py", "--input", str(inp), "--work", str(work))
    check("source_extract finds 21 segments", "SEGMENTS: 21" in r.stdout, r.stdout[-800:])
    src_doc = read_json(work / "source_segments.json")
    check("language en -> target hint zh", src_doc["language"] == "en" and src_doc["target_language_hint"] == "zh",
          str((src_doc["language"], src_doc["target_language_hint"])))
    segs = src_doc["segments"]
    seg_by_marker = {}

    def find_seg(marker, kind=None):
        for s in segs:
            if marker in s["text"] and (kind is None or s["kind"] == kind):
                return s["segment_id"]
        raise AssertionError(f"segment marker not found: {marker!r}")

    for marker in ["removes 92.5%", "45.2 mg/g (n = 3", "not effective at pH 2", "Smith et al., 2019",
                   "common model dye", "no study has reported", "0.25 g/L TiO2", "The budget was 500 USD",
                   "We observed no significant loss", "reusability test was not performed", "removal efficiency was 92.5%"]:
        seg_by_marker[marker] = find_seg(marker)
    check("reference segments kept whole", sum(1 for s in segs if s["kind"] == "reference") == 3)
    para_etal = [s["text"] for s in segs if s["kind"] == "paragraph" and "et al." in s["text"]]
    check("et al. abbreviation not split", len(para_etal) == 1 and "et al., 2019)" in para_etal[0], str(para_etal))

    r = run("glossary_extract.py", "--input", str(inp), "--work", str(work))
    check("input glossary parsed (3 entries)", "GLOSSARY_INPUT: 3 entries" in r.stdout, r.stdout[-600:])
    cands = read_json(work / "term_candidates.json")
    cand_terms = {c["term"].lower() for c in cands["candidates"]}
    check("term candidates include key terms", "rhodamine b" in cand_terms and "tio2" in cand_terms and
          any("efficiency" in t for t in cand_terms), str(sorted(cand_terms)[:20]))

    # ---- bilingual.json ----
    bilingual_segments = []
    for s in segs:
        if s["kind"] == "reference":
            tr = s["text"]  # references preserved verbatim
        elif s["text"] in TRANS:
            tr = TRANS[s["text"]]
        else:
            raise AssertionError(f"no synthetic translation for segment {s['segment_id']}: {s['text']!r}")
        bilingual_segments.append({"segment_id": s["segment_id"], "source_text": s["text"], "translation": tr})
    write_json(work / "glossary.json", {"terms": GLOSSARY})
    write_json(work / "bilingual.json", {
        "case_id": "SELF-TR-01", "source_language": "en", "target_language": "zh",
        "segments": bilingual_segments, "omissions": [], "term_exceptions": [],
    })

    r = run("check_translation.py", "--work", str(work))
    tc = read_json(work / "translation_checks.json")
    check("check_translation no flags on good translation", tc["counts"]["flags_total"] == 0,
          json.dumps(tc.get("unacknowledged_flags", []), ensure_ascii=False)[:1200])
    check("21 segments translated", tc["counts"]["translated"] == 21, str(tc["counts"]))
    check("8 effective terms", len(tc["glossary_effective"]) == 8, str(len(tc["glossary_effective"])))
    check("no glossary conflicts", tc["glossary_conflicts"] == [])

    g_rh = seg_by_marker["removes 92.5%"]
    g_ac = seg_by_marker["45.2 mg/g (n = 3"]
    g_cite = seg_by_marker["not effective at pH 2"]
    g_ay = seg_by_marker["Smith et al., 2019"]
    g_dye = seg_by_marker["common model dye"]
    g_eff = seg_by_marker["removal efficiency was 92.5%"]
    g_neg = seg_by_marker["We observed no significant loss"]
    g_budget = seg_by_marker["The budget was 500 USD"]
    g_reuse = seg_by_marker["reusability test was not performed"]

    write_json(work / "claims.json", {"claims": [
        {"id": "C1", "claim": "TiO2 removes 92.5% of rhodamine B within 30 min at 25 °C.",
         "segment_id": g_rh, "source_quote": "removes 92.5% of rhodamine B within 30 min at 25 °C",
         "translation_quote": "在 25 °C 下于 30 min 内去除了 92.5% 的罗丹明 B"},
        {"id": "C2", "claim": "The maximum adsorption capacity was 45.2 mg/g.", "segment_id": g_ac,
         "source_quote": "The maximum adsorption capacity was 45.2 mg/g",
         "translation_quote": "最大吸附容量为 45.2 mg/g"},
        {"id": "C3", "claim": "The process is not effective at pH 2.", "segment_id": g_cite,
         "source_quote": "it is not effective at pH 2 [1,2]", "translation_quote": "在 pH 2 时并不有效 [1,2]"},
        {"id": "C4", "claim": "The reusability test was not performed at 5 °C.", "segment_id": g_reuse,
         "source_quote": "The reusability test was not performed at 5 °C",
         "translation_quote": "可重复使用性测试未在 5 °C 下进行"},
    ]})
    write_json(work / "change_log.json", {
        "modifications": [{"segment_id": g_neg, "description": "将 'no significant loss' 译为 '未观察到活性显著损失'",
                           "reason": "保留否定范围与不确定性，避免误读为“无损失”"}],
        "term_decisions": [{"source_term": "TiO2", "decision": "保留化学式 TiO2，不译成中文名称",
                            "reason": "输入术语表要求与学科写作惯例"}],
        "acknowledged_flags": [], "human_confirmations": [], "unresolved": [],
    })
    write_json(work / "overview.json", {
        "status": "ok",
        "summary": "21 个源段落已译为中文并逐段对齐；输入术语表 3 条与 8 条锁定术语在译文中一致；数字、单位、引用与"
                   "模糊限制语/否定核验无未确认标记；参考文献原样保留。",
        "limitations": ["合成自检案例，非隐藏/正式案例。", "未做学科专家逐句审校。"]
    })

    r = run("validate_outputs.py", "--work", str(work))
    check("validate PASS on good package", "RESULT: PASS" in r.stdout, r.stdout[-1800:] + r.stderr[-600:])
    val = read_json(work / "validation.json")
    check("validation counts 21 segments / 8 terms / 4 claims",
          val["counts"]["translated_segments"] == 21 and val["counts"]["glossary_terms"] == 8 and
          val["counts"]["claims"] == 4, str(val["counts"]))

    r = run("assemble_outputs.py", "--input", str(inp), "--work", str(work), "--output", str(out))
    check("assemble PASS", "RESULT: PASS" in r.stdout, r.stdout[-1500:] + r.stderr[-500:])
    result = read_json(out / "result.json")
    check("result status ok", result.get("status") == "ok", str(result.get("status")))
    check("result has case_id + contract fields", result.get("case_id") == "SELF-TR-01" and
          all(k in result["output_contract"] for k in CASE["output_contract"]),
          json.dumps(result.get("output_contract"), ensure_ascii=False))
    for k, fname in result["output_contract"].items():
        check(f"contract file exists: {k} -> {fname}", (out / fname).exists() and (out / fname).stat().st_size > 0)
    check("contract maps deliverable->translation.md etc.",
          result["deliverable"] == "translation.md" and result["preserved_facts"] == "preserved_facts.json" and
          result["evidence_map"] == "evidence_map.json" and result["change_log"] == "change_log.json",
          json.dumps({k: result.get(k) for k in ("deliverable", "preserved_facts", "evidence_map", "change_log")}))
    target = (out / "translation.md").read_text(encoding="utf-8")
    check("deliverable is Chinese and keeps numbers/terms/citations",
          "可见光下 TiO2 快速去除罗丹明 B" in target and "92.5%" in target and "45.2 mg/g" in target and
          "[1,2]" in target and "去除率" in target and "并不有效" in target, target[:400])
    check("deliverable keeps references verbatim", "[1] Smith, J. et al. (2019). Visible-light photocatalysis." in target)
    bilingual_md = (out / "bilingual.md").read_text(encoding="utf-8")
    check("bilingual.md aligns s001..s021", all(f"### s{i:03d}" in bilingual_md for i in range(1, 22)))
    facts = read_json(out / "preserved_facts.json")
    check("preserved_facts has per-segment numbers/units", len(facts["numbers"]["matched_per_segment"]) == 21 and
          any("mg/g" in p["source"] for p in facts["units"]["per_segment"]))
    em = read_json(out / "evidence_map.json")
    check("evidence_map maps 4 claims to segments with source_anchor", len(em["claims"]) == 4 and
          all(c.get("source_anchor") for c in em["claims"]))
    log = read_json(out / "change_log.json")
    check("change_log has modification + term decision", len(log["modifications"]) == 1 and len(log["term_decisions"]) == 1)
    bad_ext = {".png", ".jpg", ".jpeg", ".pdf", ".docx", ".xlsx", ".pptx", ".gif", ".zip", ".pyc"}
    check("no binary in output", not [p.name for p in out.iterdir() if p.suffix.lower() in bad_ext])
    rep = (out / "report.md").read_text(encoding="utf-8")
    check("report includes term table and verification", "去除率" in rep and "数字" in rep and "未产生任何核验标记" in rep)

    # ---------------- negative tests ----------------
    def neg(name, mutate, expect_substr, script="validate_outputs.py"):
        wd = root / "neg" / name
        if wd.exists():
            shutil.rmtree(wd)
        shutil.copytree(work, wd)
        mutate(wd)
        rr = run(script, "--work", str(wd), expect=None)
        ok = rr.returncode != 0 and any(s in rr.stdout for s in expect_substr)
        check(f"negative[{name}] rejected", ok, rr.stdout[-1500:])
        return rr.stdout

    def set_tr(wd, sid, new_tr):
        b = read_json(wd / "bilingual.json")
        for s in b["segments"]:
            if s["segment_id"] == sid:
                s["translation"] = new_tr
        write_json(wd / "bilingual.json", b)

    def m_number(wd):
        b = read_json(wd / "bilingual.json")
        for s in b["segments"]:
            if s["segment_id"] == g_rh:
                s["translation"] = s["translation"].replace("92.5%", "95.2%")
        write_json(wd / "bilingual.json", b)

    neg("number_changed", m_number, ["number_missing"])

    def m_neg(wd):
        set_tr(wd, g_neg, "我们在 5 次循环后观察到活性显著损失。")

    out_neg = neg("negation_dropped", m_neg, ["negation_missing"])
    check("negative[negation_dropped] reports source negation", "no" in out_neg.lower())

    def m_hedge(wd):
        set_tr(wd, g_budget, "预算大约为 500 USD。")

    neg("hedge_added", m_hedge, ["hedge_added"])

    def m_term(wd):
        set_tr(wd, g_eff, "清除效率在 30 min 后为 92.5%（表 1）。")

    neg("term_variant_untracked", m_term, ["term_missing"])

    def m_exc(wd):
        b = read_json(wd / "bilingual.json")
        b["term_exceptions"] = [{"segment_id": g_eff, "source_term": "removal efficiency",
                                 "reason": "作者自定译法 '清除效率'；在术语决策中记录，待作者确认"}]
        write_json(wd / "bilingual.json", b)
        ex = read_json(wd / "glossary.json")
        ex["terms"].append({"source_term": "removal efficiency (author variant)", "target_term": "清除效率",
                            "note": "author-preferred variant, exception recorded"})
        write_json(wd / "glossary.json", ex)
        set_tr(wd, g_eff, "清除效率在 30 min 后为 92.5%（表 1）。")
        lg = read_json(wd / "change_log.json")
        lg["term_decisions"].append({"source_term": "removal efficiency", "decision": "作者自定 '清除效率' 并记入例外",
                                     "reason": "与术语表 '去除率' 不同，仅在该段使用，待作者确认"})
        lg["human_confirmations"] = [{"item": "确认 '清除效率' 是否保留或改回 '去除率'"}]
        write_json(wd / "change_log.json", lg)
        ov = read_json(wd / "overview.json")
        ov["status"] = "partial"
        ov["limitations"].append("一段使用作者自定术语 '清除效率'（已记录例外，待确认）")
        write_json(wd / "overview.json", ov)

    wd_exc = root / "neg" / "term_exception_good"
    if wd_exc.exists():
        shutil.rmtree(wd_exc)
    shutil.copytree(work, wd_exc)
    m_exc(wd_exc)
    rr = run("validate_outputs.py", "--work", str(wd_exc), expect=None)
    check("positive[term_exception_with_reason] accepted", rr.returncode == 0 and "RESULT: PASS" in rr.stdout,
          rr.stdout[-1200:])

    def m_exc_noreason(wd):
        b = read_json(wd / "bilingual.json")
        b["term_exceptions"] = [{"segment_id": g_eff, "source_term": "removal efficiency", "reason": ""}]
        write_json(wd / "bilingual.json", b)
        set_tr(wd, g_eff, "清除效率在 30 min 后为 92.5%（表 1）。")

    neg("term_exception_without_reason", m_exc_noreason, ["reason missing/too short", "term_missing"])

    def m_cite(wd):
        b = read_json(wd / "bilingual.json")
        for s in b["segments"]:
            if s["segment_id"] == g_cite:
                s["translation"] = s["translation"].replace(" [1,2]", "")
        write_json(wd / "bilingual.json", b)

    neg("citation_dropped", m_cite, ["citation_missing"])

    def m_lang(wd):
        src_text = next(s["source_text"] for s in bilingual_segments if s["segment_id"] == g_rh)
        set_tr(wd, g_rh, src_text)

    neg("language_mismatch", m_lang, ["language_mismatch"])

    def m_missing(wd):
        b = read_json(wd / "bilingual.json")
        b["segments"] = [s for s in b["segments"] if s["segment_id"] != g_dye]
        write_json(wd / "bilingual.json", b)

    neg("missing_translation", m_missing, ["missing_translation"])

    def m_tamper(wd):
        b = read_json(wd / "bilingual.json")
        for s in b["segments"]:
            if s["segment_id"] == g_rh:
                s["source_text"] = s["source_text"].replace("92.5%", "99.9%")
        write_json(wd / "bilingual.json", b)

    neg("source_text_tampered", m_tamper, ["source_text differs"])

    def m_claim(wd):
        c = read_json(wd / "claims.json")
        c["claims"][0]["source_quote"] = "removes 99.9% of rhodamine B"
        write_json(wd / "claims.json", c)

    neg("claim_quote_fabricated", m_claim, ["source_quote not verbatim"])

    def m_claim_trans(wd):
        c = read_json(wd / "claims.json")
        c["claims"][0]["translation_quote"] = "去除了 99.9% 的罗丹明 B"
        write_json(wd / "claims.json", c)

    neg("claim_translation_quote_fabricated", m_claim_trans, ["translation_quote not verbatim"])

    def m_gloss_conflict(wd):
        g = read_json(wd / "glossary.json")
        g["terms"].append({"source_term": "Rhodamine B", "target_term": "RhB", "note": "my variant"})
        write_json(wd / "glossary.json", g)

    out_conf = neg("glossary_conflict_with_input", m_gloss_conflict, ["glossary conflicts with input glossary"])
    check("negative[glossary_conflict] names the term", "rhodamine" in out_conf.lower() or "Rhodamine" in out_conf)

    def m_thin(wd):
        write_json(wd / "glossary.json", {"terms": []})
        write_json(wd / "glossary_input.json", {"entries": []})

    neg("glossary_too_thin", m_thin, ["needs at least 3"])

    def m_log_key(wd):
        lg = read_json(wd / "change_log.json")
        lg.pop("unresolved", None)
        write_json(wd / "change_log.json", lg)

    neg("change_log_missing_key", m_log_key, ["missing key 'unresolved'"])

    def m_unresolved_ok(wd):
        lg = read_json(wd / "change_log.json")
        lg["unresolved"].append({"item": "[1,2] 引用是否保留编号格式", "reason": "待作者确认期刊要求"})
        write_json(wd / "change_log.json", lg)

    neg("unresolved_but_status_ok", m_unresolved_ok, ['status "ok" but change_log.unresolved'])

    def m_ack_no_human(wd):
        set_tr(wd, g_budget, "预算大约为 500 USD。")
        lg = read_json(wd / "change_log.json")
        lg["acknowledged_flags"].append({"type": "hedge_added", "segment_id": g_budget, "detail": "大约",
                                         "reason": "中文表达习惯的强调，不改变数值；需人工确认是否保留"})
        write_json(wd / "change_log.json", lg)

    neg("acknowledged_without_human_confirmation", m_ack_no_human, ["human_confirmations is empty"])

    wd_ack = root / "neg" / "ack_with_human_good"
    if wd_ack.exists():
        shutil.rmtree(wd_ack)
    shutil.copytree(work, wd_ack)
    m_ack_no_human(wd_ack)
    lg = read_json(wd_ack / "change_log.json")
    lg["human_confirmations"] = [{"item": "确认预算句中的 '大约' 是否保留（源文无 hedge）"}]
    write_json(wd_ack / "change_log.json", lg)
    rr = run("validate_outputs.py", "--work", str(wd_ack), expect=None)
    check("positive[acknowledged_flag_with_reason_and_human_confirmation] accepted",
          rr.returncode == 0 and "RESULT: PASS" in rr.stdout, rr.stdout[-1200:])

    def m_ack_short(wd):
        m_ack_no_human(wd)
        lg = read_json(wd / "change_log.json")
        lg["human_confirmations"] = [{"item": "确认 '大约'"}]
        lg["acknowledged_flags"][-1]["reason"] = "short"
        write_json(wd / "change_log.json", lg)

    neg("acknowledgement_reason_too_short", m_ack_short, ["reason", "hedge_added"])

    def m_missing_claims(wd):
        (wd / "claims.json").unlink()

    neg("claims_missing", m_missing_claims, ["claims.json missing"])

    def m_overview_missing(wd):
        (wd / "overview.json").unlink()

    neg("overview_missing", m_overview_missing, ["overview.json missing"])

    # ---------------- examples ----------------
    if args.examples_dir:
        exd = Path(args.examples_dir)
        sc = exd / "synthetic_case"
        eo = exd / "example_output"
        for pth in (sc, eo):
            if pth.exists():
                shutil.rmtree(pth)
        sc.mkdir(parents=True)
        for src in (inp / "case.json", inp / "task.md", inp / "glossary.csv", inp / "manuscript.txt"):
            shutil.copyfile(src, sc / src.name)
        eo.mkdir(parents=True)
        for pth in sorted(out.iterdir()):
            if pth.is_file():
                shutil.copyfile(pth, eo / pth.name)
        (exd / "README.md").write_text(
            "# Examples (SYNTHETIC, not formal cases)\n\n"
            "`synthetic_case/` is a self-made 21-segment English paper with an input glossary CSV;\n"
            "`example_output/` is the result of running the scripts on it (case_id `SELF-TR-01`). Illustrative\n"
            "only — NOT hidden test cases and NOT formal answers. Reproduce with\n"
            "`python3 scripts/selfcheck.py --work /tmp/tr-selfcheck`.\n", encoding="utf-8")

    passed = sum(1 for _, c in checks if c)
    print(f"\nRESULT: {'PASS' if passed == len(checks) else 'FAIL'} ({passed}/{len(checks)} checks)")
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
