#!/usr/bin/env python3
"""End-to-end self-check on a synthetic literature-reading case (self-authored, fictional).

Builds three text materials + one small PDF, extracts blocks, runs the evidence finder,
writes reading_plan.json/answers.json (QA, extraction, unanswerable, translation,
verification, calculation), runs the gate + assembly, then 17 negative mutations.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import read_json, write_json, write_text  # noqa: E402
from verify_answers import run_validation  # noqa: E402

TASK_MD = """# 合成自检案例：水稻冷害与根系微生物组文献阅读（虚构）

请基于所给材料回答下列问题，并为每个关键结论给出页码/段落定位与逐字引文；
材料未报告的内容请明确写「未报告」，不要补猜。

1. Paper A 使用了什么冷害处理与田间设计？报告了怎样的根系微生物组多样性效应（均值±SD、n）？
2. 从 Paper A 提取结构化字段：物种、冷害温度、持续时间、样点数、年份、每组样本量、Shannon 前后值、p 值。
3. 所给材料是否报告了冷害处理的费用？
4. 将 Paper A 的句子 "Seedlings were exposed to chilling stress at 10 °C for 7 d (n = 12 per group)." 翻译为中文。
5. Paper A 与 Paper B 对多样性变化方向的结论是否一致？给出双方证据。
6. 计算 Paper A 中 Shannon 指数处理前后之差（写出公式、输入与结果）。
"""

PAPER_A = """# Paper A (synthetic): Chilling stress and root microbiome of rice seedlings

## Methods

Rice (Oryza sativa cv. Nipponbare) seedlings were exposed to chilling stress at 10 °C for 7 d in a growth chamber; a field trial at two sites was conducted in 2021 and 2022.

Seedlings were exposed to chilling stress at 10 °C for 7 d (n = 12 per group).

## Results

Alpha diversity (Shannon index) decreased from 4.21 ± 0.18 to 3.02 ± 0.21 (n = 12 per group, p = 0.003).

The cost of the cold treatment was not reported.
"""

PAPER_B = """# Paper B (synthetic): Single-site field trial

In a single-site field trial in 2022, root microbiome alpha diversity showed no significant change under chilling (Shannon 3.8 vs 3.7, p = 0.41, n = 10).
"""

TABLE_C = """sample_id,treatment,shannon,n
S01,control,4.21,12
S02,chilling,3.02,12
"""

APPENDIX_TEXT = "Supplementary Note: this appendix reports metadata only. No cost data were reported for the cold treatment."


def write_min_pdf(path: Path, lines):
    """Tiny valid PDF with an uncompressed content stream (ASCII text)."""
    def esc(s):
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    content = "BT /F1 11 Tf 60 760 Td 14 TL\n" + "\n".join(f"({esc(l)}) Tj T*" for l in lines) + "\nET"
    objs = []
    objs.append("<< /Type /Catalog /Pages 2 0 R >>")
    objs.append("<< /Type /Pages /Kids [3 0 R] /Count 1 >>")
    objs.append("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>")
    objs.append(f"<< /Length {len(content)} >>\nstream\n{content}\nendstream")
    objs.append("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    out = "%PDF-1.4\n"
    offsets = []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{o}\nendobj\n"
    xref_at = len(out)
    out += f"xref\n0 {len(objs)+1}\n0000000000 65535 f \n"
    for off in offsets:
        out += f"{off:010d} 00000 n \n"
    out += f"trailer\n<< /Size {len(objs)+1} /Root 1 0 R >>\nstartxref\n{xref_at}\n%%EOF\n"
    path.write_bytes(out.encode("latin-1"))


QUESTIONS = [
    {"id": "Q1", "question": "Paper A 使用了什么冷害处理与田间设计？报告了怎样的根系微生物组多样性效应（均值±SD、n）？", "type": "qa"},
    {"id": "Q2", "question": "从 Paper A 提取结构化字段：物种、冷害温度、持续时间、样点数、年份、每组样本量、Shannon 前后值、p 值。", "type": "extraction"},
    {"id": "Q3", "question": "所给材料是否报告了冷害处理的费用？", "type": "qa"},
    {"id": "Q4", "question": "将 Paper A 的句子 \"Seedlings were exposed to chilling stress at 10 °C for 7 d (n = 12 per group).\" 翻译为中文。", "type": "translation"},
    {"id": "Q5", "question": "Paper A 与 Paper B 对多样性变化方向的结论是否一致？给出双方证据。", "type": "verification"},
    {"id": "Q6", "question": "计算 Paper A 中 Shannon 指数处理前后之差（写出公式、输入与结果）。", "type": "calculation"},
]


def make_input(inp: Path):
    inp.mkdir(parents=True, exist_ok=True)
    case = {"case_id": "SELF-READ-01", "task_instruction": "合成自检案例（虚构）：阅读水稻冷害与根系微生物组材料，回答问题并给出定位与引文。",
            "questions": QUESTIONS, "output_contract": ["case_id", "status", "result", "evidence", "uncertainties", "source_locations"],
            "materials": ["paper_a.txt", "paper_b.txt", "table_c.csv", "appendix.pdf"]}
    write_json(inp / "case.json", case)
    write_text(inp / "task.md", TASK_MD)
    write_text(inp / "paper_a.txt", PAPER_A)
    write_text(inp / "paper_b.txt", PAPER_B)
    write_text(inp / "table_c.csv", TABLE_C)
    write_min_pdf(inp / "appendix.pdf", ["Supplementary Note: this appendix reports metadata only.",
                                         "No cost data were reported for the cold treatment.",
                                         "No additional field trial was conducted."])


def find_block(blocks, sub):
    for b in blocks:
        if sub.lower() in b["text"].lower():
            return b
    raise AssertionError(f"no block contains {sub!r}")


def quote_of(blocks, sub):
    b = find_block(blocks, sub)
    # verbatim quote = the paragraph/sentence from the block text
    q = sub
    idx = b["text"].lower().find(sub.lower())
    if idx >= 0:
        q = b["text"][idx:idx + len(sub)]
    return b["id"], q


def build_docs(blocks):
    b_a1, q_a1 = quote_of(blocks, "exposed to chilling stress at 10 °C for 7 d in a growth chamber")
    b_a1b, q_a1b = quote_of(blocks, "field trial at two sites was conducted in 2021 and 2022")
    b_a2, q_a2 = quote_of(blocks, "decreased from 4.21 ± 0.18 to 3.02 ± 0.21 (n = 12 per group, p = 0.003)")
    b_a3, q_a3 = quote_of(blocks, "The cost of the cold treatment was not reported.")
    b_a4, q_a4 = quote_of(blocks, "Seedlings were exposed to chilling stress at 10 °C for 7 d (n = 12 per group).")
    b_b1, q_b1 = quote_of(blocks, "Shannon 3.8 vs 3.7, p = 0.41, n = 10")
    b_app, q_app = quote_of(blocks, "No cost data were reported for the cold treatment.")
    b_tab, q_tab = quote_of(blocks, "treatment=control")

    plan = {
        "case_id": "SELF-READ-01",
        "task_summary": "阅读 4 份合成材料（2 篇论文、1 个 CSV、1 个 PDF 附录），回答 6 个任务：QA、结构化抽取、不可回答识别、翻译、跨文核验与差值计算。",
        "source_scope": {"files": ["paper_a.txt", "paper_b.txt", "table_c.csv", "appendix.pdf"],
                         "notes": "全部材料均为虚构自检数据；未使用外部知识。"},
        "questions": [
            {"question_id": "Q1", "type": "qa", "text": QUESTIONS[0]["question"], "source_hint": "task.md#1", "required_evidence": "verbatim quote + locator"},
            {"question_id": "Q2", "type": "extraction", "text": QUESTIONS[1]["question"], "source_hint": "task.md#2", "required_evidence": "structured fields + quotes"},
            {"question_id": "Q3", "type": "qa", "text": QUESTIONS[2]["question"], "source_hint": "task.md#3", "required_evidence": "not-reported evidence or searched scope"},
            {"question_id": "Q4", "type": "translation", "text": QUESTIONS[3]["question"], "source_hint": "task.md#4", "required_evidence": "source quote + glossary"},
            {"question_id": "Q5", "type": "verification", "text": QUESTIONS[4]["question"], "source_hint": "task.md#5", "required_evidence": "both sides quoted"},
            {"question_id": "Q6", "type": "calculation", "text": QUESTIONS[5]["question"], "source_hint": "task.md#6", "required_evidence": "formula + inputs from quotes"},
        ],
        "glossary": [{"source_term": "chilling stress", "target_term": "低温胁迫"},
                     {"source_term": "alpha diversity", "target_term": "α多样性"}],
    }
    answers = {
        "case_id": "SELF-READ-01",
        "answers": [
            {"question_id": "Q1", "task_type": "qa", "status": "ok", "confidence": "high",
             "question": QUESTIONS[0]["question"],
             "answer": "Paper A 在生长箱中用 10 °C、7 d 的冷害处理水稻幼苗，并在 2021、2022 年于两个样点开展田间试验；报告 Shannon 指数由 4.21 ± 0.18 降至 3.02 ± 0.21（每组 n = 12，p = 0.003）。",
             "evidence": [{"block_id": b_a1, "file": "paper_a.txt", "locator": b_a1, "quote": q_a1, "note": "冷害处理条件"},
                          {"block_id": b_a1b, "file": "paper_a.txt", "locator": b_a1b, "quote": q_a1b, "note": "田间设计"},
                          {"block_id": b_a2, "file": "paper_a.txt", "locator": b_a2, "quote": q_a2, "note": "多样性效应"}],
             "caveats": ["Shannon 指数为 alpha 多样性指标；未报告 beta 多样性。"]},
            {"question_id": "Q2", "task_type": "extraction", "status": "ok", "confidence": "high",
             "question": QUESTIONS[1]["question"],
             "answer": {"species": "Oryza sativa cv. Nipponbare", "chilling_temp_C": 10, "duration_days": 7,
                        "sites": "two", "years": [2021, 2022], "n_per_group": 12,
                        "shannon_before": 4.21, "shannon_after": 3.02, "p_value": 0.003},
             "evidence": [{"block_id": b_a1, "file": "paper_a.txt", "locator": b_a1, "quote": q_a1, "note": "物种/温度/时长"},
                          {"block_id": b_a1b, "file": "paper_a.txt", "locator": b_a1b, "quote": q_a1b, "note": "样点/年份"},
                          {"block_id": b_a2, "file": "paper_a.txt", "locator": b_a2, "quote": q_a2, "note": "n/Shannon/p"}],
             "caveats": ["sites 在原文中写作 two，未给出具体名称。"]},
            {"question_id": "Q3", "task_type": "qa", "status": "unanswerable", "confidence": "high",
             "question": QUESTIONS[2]["question"],
             "answer": "未报告：所给材料没有给出冷害处理的费用。",
             "why_unanswerable": "Paper A 明确写 The cost of the cold treatment was not reported，PDF 附录也写明 No cost data were reported；其余材料不含费用信息。",
             "searched_scope": {"files": ["paper_a.txt", "paper_b.txt", "table_c.csv", "appendix.pdf"],
                                "queries": ["cost", "price", "budget", "fee", "费用"]},
             "evidence": [{"block_id": b_a3, "file": "paper_a.txt", "locator": b_a3, "quote": q_a3, "note": "原文明确未报告"},
                          {"block_id": b_app, "file": "appendix.pdf", "locator": b_app, "quote": q_app, "note": "附录同样未报告"}],
             "limits": "未获取材料之外的补充信息或作者数据。"},
            {"question_id": "Q4", "task_type": "translation", "status": "ok", "confidence": "high",
             "question": QUESTIONS[3]["question"],
             "answer": "幼苗在 10 °C 下经历 7 天低温胁迫（每组 n = 12）。",
             "evidence": [{"block_id": b_a4, "file": "paper_a.txt", "locator": b_a4, "quote": q_a4, "note": "待译原句"}],
             "caveats": ["n = 12 保留原写法；低温胁迫为 chilling stress 的术语表译名。"]},
            {"question_id": "Q5", "task_type": "verification", "status": "ok", "confidence": "high",
             "question": QUESTIONS[4]["question"],
             "answer": "不一致。Paper A 报告 Shannon 指数显著下降（4.21 ± 0.18 降至 3.02 ± 0.21，p = 0.003，n = 12），Paper B 报告单点田间无显著变化（3.8 vs 3.7，p = 0.41，n = 10）。",
             "evidence": [{"block_id": b_a2, "file": "paper_a.txt", "locator": b_a2, "quote": q_a2, "note": "Paper A 结论"},
                          {"block_id": b_b1, "file": "paper_b.txt", "locator": b_b1, "quote": q_b1, "note": "Paper B 结论"}],
             "caveats": ["两者试验设计不同（多点多年 vs 单点单年），不能据此裁决真实效应。"]},
            {"question_id": "Q6", "task_type": "calculation", "status": "ok", "confidence": "high",
             "question": QUESTIONS[5]["question"],
             "answer": "差值为 1.19（4.21 − 3.02）。",
             "derivation": {"formula": "shannon_before - shannon_after = 4.21 - 3.02 = 1.19",
                            "inputs": ["shannon_before = 4.21", "shannon_after = 3.02"],
                            "result": "1.19"},
             "evidence": [{"block_id": b_a2, "file": "paper_a.txt", "locator": b_a2, "quote": q_a2, "note": "前后值来源"}],
             "caveats": ["仅按报告均值相减，未考虑 SD。"]},
        ],
        "uncertainties": ["Paper A 与 Paper B 的试验设计不同，无法判断差异来源。"],
        "run_notes": {"partial": False},
    }
    by_id = {b["id"]: b for b in blocks}
    for ans in answers["answers"]:
        for e in ans.get("evidence") or []:
            b = by_id.get(e["block_id"])
            if b:
                e["file"] = b["file"]
                e["locator"] = b["locator"]
    return plan, answers


def run_cmd(args, expect=0):
    r = subprocess.run(args, capture_output=True, text=True)
    if r.returncode != expect:
        raise AssertionError(f"cmd failed rc={r.returncode} (expected {expect}): {' '.join(map(str, args))}\nSTDOUT:\n{r.stdout[-2000:]}\nSTDERR:\n{r.stderr[-2000:]}")
    return r


def copy_work(src: Path, dst: Path):
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True)
    for name in ("blocks.json", "materials.txt", "materials.json", "doc_index.json", "input_manifest.json",
                 "questions.json", "case.pretty.json", "case_facts.txt"):
        if (src / name).exists():
            shutil.copy2(src / name, dst / name)
    return dst


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default=None)
    ap.add_argument("--examples-dir", default=None)
    a = ap.parse_args()
    tmp_root = Path(a.work) if a.work else Path(tempfile.mkdtemp(prefix="read-selfcheck-"))
    if tmp_root.exists():
        shutil.rmtree(tmp_root)
    tmp_root.mkdir(parents=True)
    inp, work, out = tmp_root / "input", tmp_root / "work", tmp_root / "output"
    make_input(inp)

    results = []

    def check(name, cond, detail=""):
        results.append({"name": name, "ok": bool(cond), "detail": detail})
        print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail and not cond else ""))

    r = run_cmd([sys.executable, str(HERE / "probe_env.py"), "--work", str(work), "--input", str(inp)])
    env = read_json(work / "env.json")
    check("probe: pdf route detected", bool(env.get("pdf_route")))
    r = run_cmd([sys.executable, str(HERE / "discover_input.py"), "--input", str(inp), "--work", str(work)])
    man = read_json(work / "input_manifest.json")
    check("discover: case_id", man["case_id"] == "SELF-READ-01")
    check("discover: 6 case questions", len(man["questions_from_case"]) == 6, str(len(man["questions_from_case"])))
    check("discover: contract mapped", "result" in man["output_contract"] and
          any(v.get("kind") == "evidence" for v in man["output_contract"].values()), str(man["output_contract"]))
    r = run_cmd([sys.executable, str(HERE / "extract_docs.py"), "--input", str(inp), "--work", str(work)])
    blocks = read_json(work / "blocks.json")
    files = {b["file"] for b in blocks}
    check("extract: all 4 files have blocks", {"paper_a.txt", "paper_b.txt", "table_c.csv", "appendix.pdf"} <= files, str(files))
    check("extract: pdf text extracted", any(b["file"] == "appendix.pdf" and "No cost data" in b["text"] for b in blocks))
    idx = read_json(work / "doc_index.json")
    check("extract: doc index routes", all(f.get("route") for f in idx["files"]), str(idx["files"]))

    # evidence finder
    r = run_cmd([sys.executable, str(HERE / "find_evidence.py"), "--work", str(work), "--query", "Shannon index decreased", "--top", "3"])
    check("find_evidence: ranked hits", "b0" in r.stdout and "paper_a.txt" in r.stdout)
    r = run_cmd([sys.executable, str(HERE / "find_evidence.py"), "--work", str(work), "--grep", r"No cost data"])
    check("find_evidence: grep hits", "appendix.pdf" in r.stdout)
    r = run_cmd([sys.executable, str(HERE / "find_evidence.py"), "--work", str(work), "--list-files"])
    check("find_evidence: list files", "paper_b.txt" in r.stdout)
    r = run_cmd([sys.executable, str(HERE / "find_evidence.py"), "--work", str(work), "--show", blocks[0]["id"]])
    check("find_evidence: show block", blocks[0]["text"][:20] in r.stdout)

    plan, answers = build_docs(blocks)
    write_json(work / "reading_plan.json", plan)
    write_json(work / "answers.json", answers)
    r = run_cmd([sys.executable, str(HERE / "verify_answers.py"), "--work", str(work)])
    val = read_json(work / "validation.json")
    check("verify: PASS", val["ok"], json.dumps(val.get("errors"), ensure_ascii=False)[:600])
    check("verify: counts", val["n_questions"] == 6 and val["n_ok"] == 5 and val["n_unanswerable"] == 1,
          json.dumps({k: val.get(k) for k in ("n_questions", "n_ok", "n_partial", "n_unanswerable")}))
    r = run_cmd([sys.executable, str(HERE / "assemble_outputs.py"), "--input", str(inp), "--work", str(work), "--output", str(out)])
    names = {p.name for p in out.iterdir() if p.is_file()}
    for need in ("reading_report.md", "result.json", "reading_plan.json", "answers.json", "evidence.json",
                 "source_locations.json", "uncertainties.json", "translations.json", "extractions.json"):
        check(f"assemble: {need}", need in names and (out / need).stat().st_size > 0)
    res = read_json(out / "result.json")
    check("result: status ok", res["status"] == "ok", res.get("status"))
    for f in ("case_id", "status", "result", "evidence", "uncertainties", "source_locations"):
        check(f"result: contract field {f}", f in res)
    check("result: contract outputs exist", all((out / f).exists() for f in res.get("outputs", {}).values()))
    rep = (out / "reading_report.md").read_text()
    for sec in ("## 1.", "## 2.", "## 3.", "## 4.", "## 5.", "## 6.", "## 7.", "## 8."):
        check(f"report: section {sec}", sec in rep)
    check("report: unanswerable labelled", "未报告" in rep and "unanswerable" in rep)
    check("report: quotes shown", "The cost of the cold treatment was not reported." in rep)
    tr = read_json(out / "translations.json")
    check("translations: one item", len(tr["translations"]) == 1 and tr["translations"][0]["question_id"] == "Q4")
    ex = read_json(out / "extractions.json")
    check("extractions: one item with fields", len(ex["extractions"]) == 1 and isinstance(ex["extractions"][0]["fields"], dict))
    ev = read_json(out / "evidence.json")
    check("evidence: index entries", ev["n_blocks_used"] >= 4 and len(ev["evidence"]) >= 6, str(ev["n_blocks_used"]))
    loc = read_json(out / "source_locations.json")
    check("source_locations: file+locator present", all(x.get("file") and x.get("locator") for x in loc["source_locations"]))

    def mutate(name, fn, expect_codes, expect_ok=False):
        neg = copy_work(work, tmp_root / ("neg_" + name))
        p2 = json.loads(json.dumps(plan))
        a2 = json.loads(json.dumps(answers))
        fn(p2, a2)
        if p2 is not None:
            write_json(neg / "reading_plan.json", p2)
        if a2 is not None:
            write_json(neg / "answers.json", a2)
        res_ = run_validation(neg)
        codes = {e["code"] for e in res_["errors"]}
        ok = all(c in codes for c in expect_codes) and res_["ok"] == expect_ok
        check(f"negative[{name}] -> {expect_codes}", ok, f"got {sorted(codes)}")
        return res_

    def _q(a2, qid):
        return next(x for x in a2["answers"] if x["question_id"] == qid)

    mutate("quote_not_verbatim", lambda p, a: _q(a, "Q1")["evidence"][0].__setitem__("quote", "exposed to chilling stress at 12 °C for 7 d"), ["E_QUOTE_NOT_FOUND"])
    mutate("no_evidence", lambda p, a: _q(a, "Q1").__setitem__("evidence", []), ["E_NO_EVIDENCE"])
    mutate("ungrounded_number", lambda p, a: _q(a, "Q1").__setitem__("answer", _q(a, "Q1")["answer"] + " 处理温度为 15 °C。"), ["E_UNGROUNDED_NUMBER"])
    mutate("bad_block", lambda p, a: _q(a, "Q5")["evidence"][0].__setitem__("block_id", "b9999"), ["E_BLOCK"])
    mutate("unverifiable_page", lambda p, a: _q(a, "Q2")["evidence"][0].__setitem__("page", 3), ["E_PAGE_UNVERIFIABLE"])
    mutate("unanswerable_no_scope", lambda p, a: _q(a, "Q3").pop("searched_scope", None), ["E_UNANSWERABLE_SCOPE"])
    mutate("plan_missing_question", lambda p, a: (p["questions"].pop(5), a["answers"].pop(5)), ["E_PLAN_COVERAGE"])
    mutate("plan_type_invalid", lambda p, a: p["questions"][0].__setitem__("type", "translate"), ["E_PLAN_QTYPE"])
    mutate("plan_no_summary", lambda p, a: p.pop("task_summary", None), ["E_PLAN_SUMMARY"])
    mutate("translation_number_changed", lambda p, a: _q(a, "Q4").__setitem__("answer", "幼苗在 11 °C 下经历 7 天低温胁迫（每组 n = 12）。"), ["E_TRANSLATION_NUMBER"])
    mutate("glossary_term_missing", lambda p, a: _q(a, "Q4").__setitem__("answer", "幼苗在 10 °C 下经历 7 天冷处理（每组 n = 12）。"), ["E_GLOSSARY_TERM"])
    mutate("missing_answer", lambda p, a: a["answers"].pop(1), ["E_ANSWER_MISSING"])
    mutate("duplicate_answer", lambda p, a: a["answers"].append(json.loads(json.dumps(_q(a, "Q1")))), ["E_ANSWER_DUP"])
    mutate("derivation_ungrounded", lambda p, a: _q(a, "Q6").__setitem__("derivation", {"formula": "4.21 - 9.99 = -5.78", "inputs": ["4.21", "9.99"], "result": "-5.78"}), ["E_DERIVATION"])
    mutate("case_id_mismatch", lambda p, a: a.__setitem__("case_id", "WRONG"), ["E_CASE_ID"])
    mutate("unknown_qid", lambda p, a: a["answers"].append({"question_id": "Q99", "status": "ok", "answer": "x"}), ["E_UNKNOWN_QID"])
    def _partial_no_limits(p, a):
        _q(a, "Q5").__setitem__("status", "partial")
        _q(a, "Q5").pop("caveats", None)
        _q(a, "Q5").pop("limits", None)
    mutate("partial_without_limits", _partial_no_limits, ["E_PARTIAL_LIMITS"])
    mutate("bad_locator", lambda p, a: _q(a, "Q1")["evidence"][0].__setitem__("file", "paper_b.txt"), ["E_LOCATOR_MISMATCH"])

    # missing plan/answers path
    noans = copy_work(work, tmp_root / "noanswers")
    for f in ("reading_plan.json", "answers.json"):
        if (noans / f).exists():
            (noans / f).unlink()
    out2 = tmp_root / "output_noanswers"
    run_cmd([sys.executable, str(HERE / "assemble_outputs.py"), "--input", str(inp), "--work", str(noans), "--output", str(out2)])
    res2 = read_json(out2 / "result.json")
    check("missing answers: status partial", res2["status"] == "partial", res2.get("status"))
    check("missing answers: honest errors", {e["code"] for e in res2["validation"]["errors"]} >= {"E_PLAN_MISSING", "E_ANSWERS_MISSING"})
    check("missing answers: report still written", (out2 / "reading_report.md").exists())

    n_ok = sum(1 for x in results if x["ok"])
    print(f"RESULT: {'PASS' if n_ok == len(results) else 'FAIL'} ({n_ok}/{len(results)} checks)")
    write_json(tmp_root / "selfcheck_results.json", {"ok": n_ok == len(results), "checks": results})

    if a.examples_dir:
        exd = Path(a.examples_dir)
        syn, eo = exd / "synthetic_case", exd / "example_output"
        for d in (syn, eo):
            if d.exists():
                shutil.rmtree(d)
            d.mkdir(parents=True)
        for f in ("case.json", "task.md", "paper_a.txt", "paper_b.txt", "table_c.csv"):
            shutil.copy2(inp / f, syn / f)
        for p in out.iterdir():
            if p.is_file():
                shutil.copy2(p, eo / p.name)
        shutil.copy2(work / "reading_plan.json", eo / "reading_plan.input.example.json")
        shutil.copy2(work / "answers.json", eo / "answers.input.example.json")
        shutil.copy2(work / "validation.json", eo / "validation.output.example.json")
        write_text(exd / "README.md",
                   "# 示例（合成自检案例，非正式案例答案）\n\n"
                   "- `synthetic_case/`：自造的 2 篇虚构论文 + 1 个 CSV（含材料未报告信息、跨文冲突、可翻译句与可计算前后值）；"
                   "自检时还会在临时目录动态生成一个最小 PDF 附录来测试 PDF 解析（PDF 是二进制，不放进提交包）。\n"
                   "- `example_output/`：本 Skill 在该合成案例上的**示例输出**（`case_id=SELF-READ-01`，不是正式案例结果），"
                   "由 `scripts/selfcheck.py` 生成。\n\n复现：`python3 scripts/selfcheck.py --work /tmp/read-selfcheck`\n")
    sys.exit(0 if n_ok == len(results) else 1)


if __name__ == "__main__":
    main()
