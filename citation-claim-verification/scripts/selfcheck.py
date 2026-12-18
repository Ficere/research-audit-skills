#!/usr/bin/env python3
"""End-to-end self-check on a SYNTHETIC case (all content invented).

Runs the full pipeline (probe -> discover -> extract -> audit -> validate ->
build), asserts invariants, then runs negative mutation tests against the
validator to prove it rejects fabricated evidence and missing coverage.

Usage: python3 selfcheck.py --work /path/to/work [--publish-example]
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from extract_sources import docx_pages, pdf_via_builtin  # noqa: E402
from srclib import jload, norm_quote  # noqa: E402
from validate_audit import validate_audit  # noqa: E402

EXAMPLES = HERE.parent / "examples" / "synthetic_case"
CHECKS = []


def check(name, cond, detail=""):
    CHECKS.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + (f" :: {detail}" if detail and not cond else ""))


def run(cmd, cwd=None, expect=0):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable] + cmd, cwd=cwd, env=env, capture_output=True, text=True)
    if expect is not None and r.returncode != expect:
        print("STDOUT", r.stdout[-2000:])
        print("STDERR", r.stderr[-2000:])
        raise RuntimeError(f"command failed: {cmd} rc={r.returncode}")
    return r


def find_block(sources, phrase, occurrence=0):
    """Locate the n-th block containing `phrase`; return claim_location dict."""
    q = norm_quote(phrase)
    hits = []
    for rec in sources["sources"]:
        for pg in rec.get("pages", []):
            for b in pg.get("blocks", []):
                if q in norm_quote(b["text"]):
                    hits.append({"source_id": rec["source_id"], "page": pg["page"],
                                 "block_id": b["block_id"], "quote": phrase})
    if len(hits) <= occurrence:
        raise RuntimeError(f"phrase not found (occurrence {occurrence}): {phrase!r}")
    return hits[occurrence]


def ev(sources, phrase, note, occurrence=0):
    d = find_block(sources, phrase, occurrence)
    d["note"] = note
    return d


def make_audit(sources, material_sid):
    a = make_audit_raw(sources)
    return json.loads(json.dumps(a, ensure_ascii=False).replace("__MATERIAL_SID__", material_sid))


def make_audit_raw(sources):
    return {
        "case_id": "SYN-C01",
        "review_targets": [{
            "source_id": "__MATERIAL_SID__",
            "title": "Sleep duration and attention in undergraduate students: a cross-sectional survey",
            "role": "under_review",
            "version": "synthetic manuscript (fictional)",
            "doi": "not assigned (synthetic)",
            "notes": "all authors, numbers and DOIs are invented for demo",
        }],
        "review_scope": {
            "method": "逐段阅读手稿，抽取可核验主张；对照方法与结果段落、参考文献条目逐条判定；"
                      "用 locate.py 校验引文；六类检查项逐类留痕。",
            "sections": [
                {"section": "abstract", "checked": True, "note": "因果表述与数值"},
                {"section": "introduction", "checked": True, "note": "引用归因"},
                {"section": "methods", "checked": True, "note": "设计、样本、测量、混杂"},
                {"section": "results", "checked": True, "note": "样本量、效应量、p 值"},
                {"section": "discussion", "checked": True, "note": "因果推断与政策建议"},
                {"section": "references", "checked": True, "note": "条目一致性与可解析性"},
                {"section": "data_availability", "checked": True, "note": "数据/伦理/声明"},
            ],
            "limits": [
                "输入只是合成手稿文本，未随包提供 Table 1/2 与原始数据，表格中的均值/标准差无法核验",
                "离线未联网，Lee (2019) 撤稿状态与 Smith (2018) 原文数值无法核实（见 F09）",
                "只做引用与事实/方法/统计/论证/规范审查，不做语言润色或重新分析",
            ],
        },
        "category_coverage": {
            "factual_verification": {"status": "covered", "note": "摘要/结果均值与比例不一致，另有外部版本待复核"},
            "citation_support": {"status": "covered", "note": "因果表述超出引文支持；一条引用条目核对无问题"},
            "method_design": {"status": "covered", "note": "单条目自报睡眠、混杂未采集、无对照"},
            "statistical_reporting": {"status": "covered", "note": "样本量 120/108、18%/22%、p 值报告不全"},
            "argument_chain": {"status": "covered", "note": "横断面关联被写成因果并推出强制政策"},
            "academic_norms": {"status": "covered", "note": "伦理审批/知情同意未报告，数据共享不具体"},
        },
        "findings": [
            {
                "finding_id": "F01",
                "title": "摘要因果表述超出横断面设计与所引研究",
                "category": "citation_support",
                "status": "issue",
                "severity": "major",
                "verdict": "partially_supported",
                "confidence": "high",
                "claim": "Our results show that sleep deprivation causes attention deficits in university students.",
                "claim_location": find_block(sources, "Our results show that sleep deprivation causes attention deficits in university students."),
                "cited_work": "Smith et al. (2018), Sleep restriction and vigilance in healthy adults, doi:10.9999/jsr.2018.0001",
                "support_gap": "手稿为单次横断面自报睡眠调查；所引 Smith (2018) 在文中仅被转述为限制睡眠后警觉性下降 20%，"
                               "没有提供可推出因果的随机对照或机制证据。",
                "evidence": [
                    ev(sources, "We conducted a cross-sectional survey at one university in spring 2025.",
                       "设计为横断面，只能支持关联"),
                    ev(sources, "Because the design was cross-sectional, we cannot exclude reverse causation",
                       "作者自认无法排除反向因果，和摘要的 causes 直接冲突"),
                ],
                "why": "摘要从横断面关联直接跳到 causes；引用只支持限制睡眠与警觉性下降的关联，不能支持因果方向；"
                       "讨论部分也承认无法排除反向因果。",
                "suggestion": "把摘要改为 'was associated with lower attention scores' 并写明横断面设计；"
                              "引用 Smith (2018) 时补充其设计与样本，删除因果措辞。",
            },
            {
                "finding_id": "F02",
                "title": "样本量 120 与 108 不一致且排除流程未说明",
                "category": "statistical_reporting",
                "status": "issue",
                "severity": "major",
                "verdict": "contradicted",
                "confidence": "high",
                "claim": "Methods 称 120 人全部完成问卷与任务，Results 称排除 12 人后 108 人分析。",
                "claim_location": find_block(sources, "Invitations were sent to 120 enrolled undergraduates; all 120 completed the online sleep questionnaire and the attention task."),
                "evidence": [
                    ev(sources, "After excluding 12 participants with incomplete task data, 108 participants remained for analysis.",
                       "结果分析样本为 108，与方法的 120 冲突"),
                ],
                "quantities": [
                    {"label": "分析样本量（人）", "reported": "120（方法：全部完成）",
                     "elsewhere": "108（结果：排除 12 人后）", "note": "未报告排除标准与流程图"},
                ],
                "why": "方法说 120 人全部完成问卷和任务，结果又说排除 12 人后剩 108 人，两处对已完成样本量的报告互相矛盾，"
                       "且没有说明 12 人的排除标准、时点或缺失机制。",
                "suggestion": "在 Methods 写明 12 人被排除的具体原因与流程（如 CONSORT/STROBE 流程图），"
                              "全文统一报告样本量并说明分析集定义。",
            },
            {
                "finding_id": "F03",
                "title": "平均睡眠时长：摘要 6.2 h 与结果 5.9 h 不一致",
                "category": "factual_verification",
                "status": "issue",
                "severity": "minor",
                "verdict": "contradicted",
                "confidence": "high",
                "claim": "摘要报告平均自报睡眠 6.2 小时/晚，结果报告分析样本 5.9 小时/晚。",
                "claim_location": find_block(sources, "The mean self-reported sleep duration was 6.2 hours per night."),
                "evidence": [
                    ev(sources, "The mean self-reported sleep duration in the analyzed sample was 5.9 hours per night.",
                       "结果段给出的是 5.9 小时"),
                ],
                "quantities": [
                    {"label": "平均睡眠时长（小时/晚）", "reported": "6.2（摘要）", "elsewhere": "5.9（结果，分析样本 n=108）",
                     "note": "摘要数值来自全部 120 人还是分析样本未说明"},
                ],
                "why": "摘要与结果对同一指标给出不同数字（6.2 vs 5.9），且未说明各自对应哪个样本；"
                       "如果摘要用 120 人、结果用 108 人，也需要明确标注。",
                "suggestion": "确认 5.9 是分析样本均值；统一摘要与结果数值，并在摘要注明 n=108 及排除情况。",
            },
            {
                "finding_id": "F04",
                "title": "混杂因素未采集，仅有单条目自报睡眠，缺少对照",
                "category": "method_design",
                "status": "issue",
                "severity": "major",
                "verdict": "partially_supported",
                "confidence": "medium",
                "claim": "Methods 只用一条自报问题测量睡眠，并明确未采集咖啡因、饮酒、年级和测试时段。",
                "claim_location": find_block(sources, "Sleep duration was assessed with one self-report item:"),
                "evidence": [
                    ev(sources, "No information about caffeine intake, alcohol use, study year, or time of day of testing was collected.",
                       "关键混杂因素均未采集"),
                    ev(sources, "we did not adjust for caffeine use or time of testing",
                       "讨论承认未调整这些混杂"),
                ],
                "why": "单条目自报睡眠容易受回忆与报告偏差影响；咖啡因、饮酒和测试时段都影响警觉性却没有采集或调整；"
                       "横断面设计也没有可比对照组，关联难以归因于睡眠时长。",
                "suggestion": "增加客观睡眠测量（如体动记录/睡眠日记）与测试时段固定；补采咖啡因、饮酒、年级等协变量并做调整；"
                              "至少报告未调整与调整后的效应。",
            },
            {
                "finding_id": "F05",
                "title": "讨论由关联推断因果并据此建议强制睡眠政策",
                "category": "argument_chain",
                "status": "issue",
                "severity": "major",
                "verdict": "not_supported",
                "confidence": "high",
                "claim": "讨论把横断面关联称作因果解释，并据此提出'学生必须睡够 6 小时'的政策要求。",
                "claim_location": find_block(sources, "This causal interpretation is supported by the strong association observed in our sample."),
                "evidence": [
                    ev(sources, "Because the design was cross-sectional, we cannot exclude reverse causation",
                       "作者在同一段承认无法排除反向因果"),
                    ev(sources, "students should be required to sleep at least 6 hours per night",
                       "政策建议建立在未经检验的因果假设上"),
                ],
                "why": "用'强关联'支持'因果解释'是循环论证：关联本身不能区分因果方向；据此直接提出强制性政策要求，"
                       "缺少剂量-反应、时序或干预证据，属于结论跳跃和过度外推。",
                "suggestion": "将因果解释改为假设性表述；明确列出需要纵向/干预设计验证；把政策建议降级为'值得进一步检验的方向'，"
                              "避免在摘要和讨论中使用 causes/required。",
            },
            {
                "finding_id": "F06",
                "title": "伦理审批与知情同意未报告，数据共享安排不具体",
                "category": "academic_norms",
                "status": "issue",
                "severity": "minor",
                "verdict": "partially_supported",
                "confidence": "medium",
                "claim": "手稿只写数据可向通讯作者索取，未报告伦理审批、知情同意、数据许可或代码可用性。",
                "claim_location": find_block(sources, "The data that support the findings of this study are available from the corresponding author upon reasonable request."),
                "evidence": [
                    ev(sources, "Invitations were sent to 120 enrolled undergraduates; all 120 completed the online sleep questionnaire and the attention task.",
                       "涉及学生人群与个人数据，却未见伦理审批/知情同意声明"),
                ],
                "why": "涉及人类受试者与个人睡眠/注意力数据的研究需要伦理审批号和知情同意说明；'合理请求'式数据声明"
                       "既未说明去标识化与许可，也未给出代码可用性，无法支撑可复现性。",
                "suggestion": "补充 IRB/伦理审批号与知情同意方式；说明数据去标识化与共享许可（或受限原因），"
                              "提供分析代码/仓库链接或明确不可共享的理由。",
            },
            {
                "finding_id": "F07",
                "title": "引用条目与参考文献列表一致，可解析",
                "category": "citation_support",
                "status": "no_issue",
                "severity": "none",
                "verdict": "no_defect_found",
                "confidence": "medium",
                "claim": "正文 Lee (2019) 引用可对应到参考文献列表中的条目（作者、年份、标题、期刊、DOI 齐全）。",
                "claim_location": find_block(sources, "Lee (2019) found that daytime napping improved attention scores by 15%."),
                "cited_work": "Lee (2019), Daytime napping and attention in college students, Journal of Behavioral Sleep, doi:10.9999/jbs.2019.0042",
                "evidence": [
                    ev(sources, "Lee K. (2019). Daytime napping and attention in college students. Journal of Behavioral Sleep, 12(2), 88-95.",
                       "参考文献条目存在且作者/年份/主题一致"),
                ],
                "why": "仅就'引用可解析到参考文献条目'这一项检查：正文作者年份与文献表条目一致，条目含标题、期刊与 DOI，"
                       "属于引用存在性合格；数值 15% 是否与原论文一致不在本条判断范围内，见 F09 待复核。",
                "suggestion": "无需修改；若投稿，建议在正文同时核对 Lee (2019) 原文的样本与效应量。",
            },
            {
                "finding_id": "F08",
                "title": "摘要 18% 与结果 22% 不一致，p 值缺少效应量与区间",
                "category": "statistical_reporting",
                "status": "issue",
                "severity": "minor",
                "verdict": "contradicted",
                "confidence": "high",
                "claim": "摘要报告短睡组注意力得分低 18%（Table 1），结果报告低 22%（Table 2），p 均为 0.04 且无效应量/置信区间。",
                "claim_location": find_block(sources, "Participants reporting less than 6 hours of sleep had 18% lower attention scores than those reporting 6 hours or more (p = 0.04, Table 1)."),
                "evidence": [
                    ev(sources, "Short sleepers (<6 hours) scored 22% lower on the attention task than adequate sleepers (p = 0.04; Table 2).",
                       "结果段为 22% 且指向 Table 2"),
                    ev(sources, "No effect size or confidence interval was reported.",
                       "作者明确未报告效应量与区间"),
                ],
                "quantities": [
                    {"label": "短睡组注意力得分差", "reported": "18%（摘要，Table 1）", "elsewhere": "22%（结果，Table 2）",
                     "note": "同一比较出现两个数值；两表未随包提供"},
                    {"label": "统计报告", "reported": "p = 0.04", "elsewhere": "无 t 值/自由度/效应量/CI",
                     "note": "无法判断差异的实际大小与不确定性"},
                ],
                "why": "同一比较在摘要与结果中给出 18% 与 22% 两个数字，表格编号也互相矛盾（Table 1 vs Table 2）；"
                       "只报 p 值而不报检验统计量、效应量与置信区间，读者无法判断差异的稳健性与实际意义。",
                "suggestion": "统一为同一数值并统一表格编号；补报 t 值/自由度、Cohen's d（或均值差）及 95% 置信区间；"
                              "在摘要注明比较的样本量。",
            },
            {
                "finding_id": "F09",
                "title": "外部版本与撤稿状态无法离线核实（Smith 2018 数值，Lee 2019 状态）",
                "category": "factual_verification",
                "status": "needs_review",
                "severity": "none",
                "verdict": "unverifiable",
                "confidence": "low",
                "claim": "引言转述 Smith (2018) 的 20% 警觉性下降，并引用 Lee (2019) 的 15% 改善；两条外部来源未随包提供全文。",
                "claim_location": find_block(sources, "Smith et al. (2018) reported a 20% reduction in vigilance after a single night of restricted sleep."),
                "evidence": [],
                "why": "包内只有参考文献列表，没有两篇被引论文的原文、版本或撤稿记录；离线环境无法访问数据库，"
                       "不能确认 20%/15% 数值与原文一致，也不能确认是否存在更正或撤稿。",
                "suggestion": "在有网络权限时用 Crossref/PubMed/出版社页面核对 DOI、版本与撤稿状态并保存快照；"
                              "若无法访问，保持'待复核'并在稿件中避免把转述数值当已核实事实。",
            },
        ],
        "uncertainties": [
            "Table 1/2 未随包提供，无法核对组均值、标准差与 18%/22% 的表格来源",
            "Lee (2019) 是否被撤稿或更正、Smith (2018) 的 20% 是否与原文一致，均无法离线核实",
            "单条目自报睡眠的回忆偏差方向无法从材料判断",
        ],
        "contract_fields": {},
        "status": "answered",
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="work")
    ap.add_argument("--publish-example", action="store_true")
    a = ap.parse_args()
    root = Path(__file__).resolve().parent.parent
    work_root = Path(a.work).resolve()
    sc = work_root / "selfcheck"
    if sc.exists():
        shutil.rmtree(sc)
    inp, wk, out = sc / "input", sc / "work", sc / "out"
    inp.mkdir(parents=True)
    for name in ("case.json", "task.md", "material.md"):
        shutil.copy2(EXAMPLES / name, inp / name)

    # 1. probe
    r = run([str(HERE / "probe_env.py"), "--work", str(wk)])
    check("probe_env writes environment.json", (wk / "environment.json").exists())
    # 2. discover
    r = run([str(HERE / "discover_input.py"), "--input", str(inp), "--work", str(wk)])
    check("discover prints CASE_ID SYN-C01", "CASE_ID SYN-C01" in r.stdout)
    inv = jload(wk / "inventory.json")
    check("contract fields discovered",
          set(inv.get("contract_fields", [])) >= {"case_id", "status", "result", "claims", "uncertainties"})
    check("status enum parsed", inv.get("contract_status_enum") == ["answered", "partial", "insufficient_evidence", "input_error"])
    # 3. extract
    r = run([str(HERE / "extract_sources.py"), "--input", str(inp), "--work", str(wk)])
    src = jload(wk / "sources.json")
    check("sources extracted", src and src["n_blocks"] >= 20, f"n_blocks={src.get('n_blocks') if src else None}")
    mat = [s for s in src["sources"] if s["path"] == "material.md"]
    check("material.md extracted with blocks", mat and len(mat[0]["pages"]) >= 1 and len(mat[0]["pages"][0]["blocks"]) >= 10)
    check("no extraction errors", not src["errors"], str(src["errors"]))

    # 4. audit
    audit = make_audit(src, mat[0]["source_id"])
    (wk / "audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
    r = run([str(HERE / "locate.py"), "--sources", str(wk / "sources.json"), "--search", "causes attention deficits"])
    check("locate.py finds a verbatim sentence", "S" in r.stdout and "b0" in r.stdout)

    # 5. validate positive
    case = jload(inp / "case.json")
    errors, warnings = validate_audit(audit, src, case)
    check("validator accepts synthetic audit", not errors, "; ".join(errors[:3]))
    r = run([str(HERE / "validate_audit.py"), "--audit", str(wk / "audit.json"),
             "--sources", str(wk / "sources.json"), "--case", str(inp / "case.json")])
    check("validate_audit.py exit 0", "RESULT: PASS" in r.stdout)

    # 6. build
    r = run([str(HERE / "build_audit.py"), "--work", str(wk), "--out", str(out), "--input", str(inp)])
    check("build prints STATUS answered", "STATUS answered" in r.stdout, r.stdout)
    for name in ("audit_report.md", "findings.json", "claims.json", "evidence.json", "run_notes.md", "result.json"):
        check(f"artifact {name} exists", (out / name).exists())
    res = jload(out / "result.json")
    check("result.json has case_id", res.get("case_id") == "SYN-C01")
    check("result.json status is answered", res.get("status") == "answered")
    check("result.json has all contract fields",
          {"case_id", "status", "result", "claims", "uncertainties"} <= set(res.keys()))
    check("result.json claims length == findings", len(res["claims"]) == 9, f"{len(res.get('claims', []))}")
    check("report mentions all six categories",
          all(k in (out / "audit_report.md").read_text(encoding="utf-8")
              for k in ("事实核验", "引用支持", "方法设计", "统计报告", "论证链", "学术规范")))
    check("report renders 9 findings in sections", "F09" in (out / "audit_report.md").read_text(encoding="utf-8"))
    check("findings.json counts reconcile",
          jload(out / "findings.json")["counts"]["issue"] == 7 and
          jload(out / "findings.json")["counts"]["needs_review"] == 1)
    check("no binary in selfcheck output dir",
          all(p.suffix.lower() in {".md", ".json", ".txt"} for p in out.iterdir() if p.is_file()))

    # 7. negative mutations
    def expect_fail(name, mutate):
        m = copy.deepcopy(audit)
        mutate(m)
        errs, _ = validate_audit(m, src, case)
        check("rejects: " + name, bool(errs), "accepted invalid audit")

    expect_fail("quote not verbatim", lambda m: m["findings"][0]["claim_location"].update({"quote": "This sentence does not exist in the paper."}))
    expect_fail("dangling block locator", lambda m: m["findings"][0]["claim_location"].update({"block_id": "b9999"}))
    expect_fail("wrong source id", lambda m: m["findings"][0]["claim_location"].update({"source_id": "S9"}))
    expect_fail("issue severity none", lambda m: m["findings"][0].update({"severity": "none"}))
    expect_fail("issue verdict supported", lambda m: m["findings"][0].update({"verdict": "supported"}))
    expect_fail("missing category", lambda m: m["category_coverage"].pop("argument_chain"))
    expect_fail("covered without finding", lambda m: m["findings"].__setitem__(slice(None), [f for f in m["findings"] if f["finding_id"] != "F05"]))
    expect_fail("citation_support missing support_gap", lambda m: m["findings"][0].pop("support_gap"))
    expect_fail("statistical issue missing quantities", lambda m: [f.pop("quantities", None) for f in m["findings"] if f["finding_id"] == "F02"])
    expect_fail("needs_review verdict supported", lambda m: m["findings"][8].update({"verdict": "supported"}))
    expect_fail("empty limits", lambda m: m["review_scope"].update({"limits": []}))
    expect_fail("case_id mismatch", lambda m: m.update({"case_id": "OTHER"}))
    expect_fail("generic suggestion", lambda m: m["findings"][0].update({"suggestion": "完善方案。"}))
    expect_fail("external-only issue evidence", lambda m: m["findings"][0].update(
        {"evidence": [{"external_source": {"kind": "publisher", "url": "https://example.org/x", "accessed": "2026-01-01"}}]}))
    expect_fail("duplicate finding id", lambda m: m["findings"][1].update({"finding_id": "F01"}))
    expect_fail("issue without evidence", lambda m: m["findings"][0].update({"evidence": []}))

    # 8. PDF and DOCX extraction fallbacks (stdlib only)
    pdf = sc / "mini.pdf"
    text = b"BT /F1 12 Tf 72 720 Td (Hello citation audit) Tj ET"
    pdf.write_bytes(b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n"
                    b"4 0 obj << /Length " + str(len(text)).encode() + b" >>\nstream\n" + text +
                    b"\nendstream\nendobj\ntrailer << /Root 1 0 R >>\n%%EOF\n")
    pages = pdf_via_builtin(pdf)
    check("builtin PDF extraction reads simple text", bool(pages) and "Hello citation audit" in " ".join(pages))
    docx = sc / "mini.docx"
    with zipfile.ZipFile(docx, "w") as z:
        z.writestr("word/document.xml",
                   '<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                   '<w:body><w:p><w:r><w:t>Claim: 42 percent.</w:t></w:r></w:p>'
                   '<w:p><w:r><w:t>Result: 37 percent.</w:t></w:r></w:p></w:body></w:document>')
    dp = docx_pages(docx)
    check("stdlib DOCX extraction", bool(dp) and "42 percent" in dp[0] and "37 percent" in dp[0])

    # 9. missing audit -> build refuses
    (wk / "audit.json").unlink()
    r = run([str(HERE / "build_audit.py"), "--work", str(wk), "--out", str(sc / "out_missing"),
             "--input", str(inp)], expect=None)
    check("build refuses when audit.json missing", r.returncode != 0 and not (sc / "out_missing" / "result.json").exists())
    (wk / "audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")

    # 10. publish example outputs (text only)
    if a.publish_example:
        dest = root / "examples" / "example_output"
        if dest.exists():
            shutil.rmtree(dest)
        dest.mkdir(parents=True)
        for p in sorted(out.iterdir()):
            if p.is_file() and p.suffix.lower() in {".md", ".json", ".txt"}:
                shutil.copy2(p, dest / p.name)
        shutil.copy2(wk / "audit.json", dest / "audit.input.example.json")
        print("PUBLISHED", dest)

    # cleanup __pycache__
    for p in (root / "scripts").rglob("__pycache__"):
        shutil.rmtree(p, ignore_errors=True)

    failed = [c for c in CHECKS if not c[1]]
    print(f"\nRESULT: {'PASS' if not failed else 'FAIL'} ({len(CHECKS) - len(failed)}/{len(CHECKS)} checks)")
    if failed:
        for name, _, detail in failed:
            print("  FAILED:", name, detail)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
