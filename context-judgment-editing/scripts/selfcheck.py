#!/usr/bin/env python3
"""End-to-end self-check on a synthetic case (not a hidden / official case).

  python3 scripts/selfcheck.py --work /tmp/ctx-selfcheck

Builds a synthetic .docx (headings, yellow highlight spans, native comments,
candidate-list table, grouped ordinals, lock marker), runs the full pipeline,
validates the produced output contract and exercises negative paths.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

from auditlib import read_json, sha256_file, write_json  # noqa: E402
from validate_judgments import validate, normalise_judgments  # noqa: E402


# ---------------------------------------------------------------- docx builder
def rpr(highlight: str = "", bold: bool = False) -> str:
    bits = ""
    if bold:
        bits += "<w:b/>"
    if highlight:
        bits += f'<w:highlight w:val="{highlight}"/>'
    return f"<w:rPr>{bits}</w:rPr>" if bits else ""


def run(text: str, highlight: str = "", bold: bool = False) -> str:
    return f'<w:r>{rpr(highlight, bold)}<w:t xml:space="preserve">{escape(text)}</w:t></w:r>'


def hl_comment(text: str, cid: str) -> str:
    return (
        f'<w:commentRangeStart w:id="{cid}"/>'
        + run(text, highlight="yellow")
        + f'<w:commentRangeEnd w:id="{cid}"/>'
        + f'<w:r><w:rPr><w:rStyle w:val="CommentReference"/></w:rPr><w:commentReference w:id="{cid}"/></w:r>'
    )


def para(inner: str, style: str = "") -> str:
    ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    return f"<w:p>{ppr}{inner}</w:p>"


def cell(text: str) -> str:
    return f"<w:tc>{para(run(text))}</w:tc>"


def table(rows: list[list[str]]) -> str:
    trs = []
    for ri, row in enumerate(rows):
        tcs = "".join(cell(c) for c in row)
        trs.append(f"<w:tr>{tcs}</w:tr>")
    return "<w:tbl>" + "".join(trs) + "</w:tbl>"


def build_synth_docx(path: Path):
    W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    body = []
    body.append(para(run("睡眠限制与代谢风险：叙述性综述（合成示例，非真实案例）", bold=True), "Heading1"))
    body.append(
        para(
            run(
                "作者编辑范围：仅对黄色高亮且列入候选清单的表达逐项判断；不改写原文，不扩大候选范围；"
                "第 7 段为锁定段落（【锁定】），不得修改。"
            )
        )
    )
    body.append(para(run("背景：睡眠不足在轮班人群中普遍存在，其与糖代谢风险的关联受到关注。")))
    body.append(
        para(
            run("在合并分析中，")
            + hl_comment("值得注意的是", "101")
            + run("，夜间工作人群的空腹血糖")
            + hl_comment("显著高于", "102")
            + run("日间工作人群。")
        )
    )
    body.append(
        para(
            run("机制上，")
            + run("其一，", highlight="yellow")
            + run("交感神经活动增强；")
            + run("其二，", highlight="yellow")
            + run("皮质醇节律紊乱；")
            + run("其三，", highlight="yellow")
            + run("胰岛素敏感性下降。上述通路可能共同作用。")
        )
    )
    body.append(
        para(run("结果提示，上述关联") + hl_comment("仅适用于", "104") + run("轮班工作者，尚不能推广至一般人群。"))
    )
    body.append(
        para(
            hl_comment("综上所述", "103")
            + run("，睡眠限制可能通过多条通路影响糖代谢，但现有证据仍以观察性研究为主。")
        )
    )
    body.append(
        para(
            run("【锁定】本段为作者原稿锁定内容，不得改动：本研究的结果为进一步机制研究")
            + hl_comment("提供了重要依据", "105")
            + run("。")
        )
    )
    body.append(
        table(
            [
                ["编号", "候选表达", "触发特征"],
                ["C99-1", "值得注意的是", "强调提示语"],
                ["C99-2", "显著高于", "比较/程度排序"],
                ["C99-3", "综上所述", "总结收束语"],
                ["C99-4", "仅适用于", "条件/适用范围"],
                ["C99-5", "提供了重要依据", "价值/评价性表述"],
                ["C99-6", "其一，其二，其三", "段内序数枚举"],
            ]
        )
    )
    body.append("<w:sectPr/>")
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:document xmlns:w="{W}" xmlns:r="{R}"><w:body>'
        + "".join(body)
        + "</w:body></w:document>"
    )

    def comment(cid: str, text: str) -> str:
        return (
            f'<w:comment w:id="{cid}" w:author="合成作者" w:date="2026-12-01T00:00:00Z" w:initials="SYN">'
            f"<w:p><w:r><w:t>{escape(text)}</w:t></w:r></w:p></w:comment>"
        )

    comments = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:comments xmlns:w="{W}">'
        + comment("101", "C99-1 形式特征：强调提示语；请判断是否构成编辑问题。")
        + comment("102", "C99-2 形式特征：比较/程度排序；请结合上下文判断。")
        + comment("103", "C99-3 形式特征：总结收束语；请判断是否只是重述。")
        + comment("104", "C99-4 形式特征：条件/适用范围；请保护边界限定。")
        + comment("105", "C99-5 形式特征：价值/评价性表述；本段锁定，不得修改。")
        + "</w:comments>"
    )
    styles = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:styles xmlns:w="{W}">'
        '<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/></w:style>'
        '<w:style w:type="character" w:styleId="CommentReference"><w:name w:val="annotation reference"/></w:style>'
        "</w:styles>"
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
        '<Override PartName="/word/comments.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.comments+xml"/>'
        "</Types>"
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        "</Relationships>"
    )
    doc_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments" Target="comments.xml"/>'
        "</Relationships>"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("word/document.xml", document)
        zf.writestr("word/styles.xml", styles)
        zf.writestr("word/comments.xml", comments)
        zf.writestr("word/_rels/document.xml.rels", doc_rels)


def build_plain_docx(path: Path, paragraphs: list[tuple[str, list[str]]]):
    """Fallback docx: no comments, no table, only highlighted spans."""
    W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    body = []
    for text, marks in paragraphs:
        inner = ""
        remaining = text
        for m in marks:
            i = remaining.find(m)
            inner += run(remaining[:i]) + run(m, highlight="yellow")
            remaining = remaining[i + len(m):]
        inner += run(remaining)
        body.append(para(inner))
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:document xmlns:w="{W}" xmlns:r="{R}"><w:body>' + "".join(body) + "<w:sectPr/></w:body></w:document>"
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        "</Types>"
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        "</Relationships>"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("word/document.xml", document)


def run_script(name: str, *args: str, expect_ok: bool = True) -> subprocess.CompletedProcess:
    cmd = [sys.executable, str(SCRIPT_DIR / name), *args]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if expect_ok and p.returncode != 0:
        raise RuntimeError(f"{name} failed ({p.returncode}):\n{p.stdout}\n{p.stderr}")
    return p


def expected_judgments(case_id: str) -> list[dict]:
    return [
        {
            "id": "C99-1",
            "observed_features": ["强调提示语（值得注意的是）"],
            "verdict": "应修改",
            "context_function": "句首强调/提示语，仅引出后文已陈述的观察结果，不承担定义、条件或证据限定",
            "evidence": [
                {
                    "quote": "在合并分析中，值得注意的是，夜间工作人群的空腹血糖显著高于日间工作人群。",
                    "locator": "¶3 第1句",
                    "rationale": "删除提示语后命题、比较方向与统计结果完整保留",
                }
            ],
            "handling": "仅删除强调语“值得注意的是”，保留其后的观察对象、比较关系与统计结果；不改写原句",
            "protected_content": ["观察人群（夜间工作人群）", "比较关系（显著高于）", "统计结果"],
        },
        {
            "id": "C99-2",
            "observed_features": ["比较/程度排序（显著高于）"],
            "verdict": "应保留",
            "context_function": "报告组间统计比较结果，承担结果呈现与方向判断",
            "evidence": [
                {
                    "quote": "在合并分析中，值得注意的是，夜间工作人群的空腹血糖显著高于日间工作人群。",
                    "locator": "¶3 第1句",
                    "rationale": "比较词给出方向与显著性，删去会丢失结果信息",
                }
            ],
            "handling": "保留原文，不改；该比较关系属于结果证据，不是无信息包装",
            "protected_content": ["比较方向与显著性"],
        },
        {
            "id": "C99-3",
            "observed_features": ["总结收束语（综上所述）"],
            "verdict": "应修改",
            "context_function": "段落收束套语，仅重述已给结论；结论与证据限定在后续分句",
            "evidence": [
                {
                    "quote": "综上所述，睡眠限制可能通过多条通路影响糖代谢，但现有证据仍以观察性研究为主。",
                    "locator": "¶6 第1句",
                    "rationale": "删除套语后结论、可能性限定与证据边界完整",
                }
            ],
            "handling": "仅删除“综上所述”，保留结论、可能性限定（可能）与证据边界（以观察性研究为主）；不改写",
            "protected_content": ["可能性限定", "观察性研究的证据边界"],
        },
        {
            "id": "C99-4",
            "observed_features": ["条件/适用范围（仅适用于）"],
            "verdict": "应保留",
            "context_function": "适用边界限定，限定结论仅适用于轮班工作者",
            "evidence": [
                {
                    "quote": "结果提示，上述关联仅适用于轮班工作者，尚不能推广至一般人群。",
                    "locator": "¶5 第1句",
                    "rationale": "范围限定是结论边界的一部分",
                }
            ],
            "handling": "保留原文；适用边界承担结论限定，不得删除",
            "protected_content": ["适用人群边界", "不能外推的限定"],
        },
        {
            "id": "C99-5",
            "observed_features": ["价值/评价性表述（提供了重要依据）"],
            "verdict": "应保留",
            "context_function": "位于作者锁定段落，属作者原始表述，编辑范围外",
            "evidence": [
                {
                    "quote": "本研究的结果为进一步机制研究提供了重要依据。",
                    "locator": "¶7 第1句",
                    "rationale": "该段有【锁定】标记，作者范围限定不得修改",
                }
            ],
            "handling": "保留原文，不改；锁定段落不在编辑范围内",
            "protected_content": ["锁定段落原文"],
        },
        {
            "id": "C99-6",
            "observed_features": ["段内序数枚举（其一/其二/其三）"],
            "verdict": "应保留",
            "context_function": "同一自然段内列举三条机制通路，序数是机制顺序与内容组织的一部分",
            "evidence": [
                {
                    "quote": "机制上，其一，交感神经活动增强；其二，皮质醇节律紊乱；其三，胰岛素敏感性下降。",
                    "locator": "¶4 第1句",
                    "rationale": "序数对应三条并列机制，删去会丢失列举结构；段内枚举不等于段首序数模板",
                }
            ],
            "handling": "保留原文；三项机制及序数结构均需保留",
            "protected_content": ["三条机制及其顺序"],
            "group": {"members": ["其一，", "其二，", "其三，"]},
        },
    ]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/tmp/ctx-selfcheck")
    args = ap.parse_args(argv)
    root = Path(args.work)
    if root.exists():
        shutil.rmtree(root)
    work = root / "synth"
    input_dir = work / "input"
    materials = input_dir / "materials"
    materials.mkdir(parents=True, exist_ok=True)
    passed = 0
    failed = 0

    def check(cond: bool, name: str, detail: str = ""):
        nonlocal passed, failed
        if cond:
            passed += 1
            print(f"  PASS {name}")
        else:
            failed += 1
            print(f"  FAIL {name} {detail}")

    # ---------------- synthetic case
    docx = materials / "C99_合成示例.docx"
    build_synth_docx(docx)
    case = {
        "case_id": "C99",
        "difficulty": "基础（合成示例）",
        "material": {"filename": docx.name, "path": "materials/" + docx.name, "sha256": sha256_file(docx), "format": "docx"},
        "instruction": "读取 Word 正文、表格及原生批注，与共用任务及输出要求一并执行。",
        "candidate_groups": [
            {
                "id": "C99-6",
                "scope": "同一自然段内所有列出的序数，作为一个候选，输出一次",
                "paragraph_anchor": "其一，",
                "members": ["其一，", "其二，", "其三，"],
                "label_on": "first_member",
                "reference_boundary": "段内枚举是表层触发，不自动等同连续正文段首的 S10a 事件。",
            }
        ],
        "output_contract": {
            "judgments": "judgments.json",
            "candidate_table": "candidate_table.md",
            "analysis_report": "analysis_report.md",
        },
    }
    write_json(input_dir / "case.json", case)
    (input_dir / "task.md").write_text(
        "# 科研写作语境判别（合成自检任务）\n\n对 Word 中黄色高亮候选逐项判断应修改或应保留。\n", encoding="utf-8"
    )

    # ---------------- pipeline
    run_script("discover_input.py", "--input", str(input_dir), "--work", str(work))
    manifest = read_json(work / "input_manifest.json")
    check(manifest.get("case_id") == "C99", "discover: case_id")
    check(Path(manifest.get("material", {}).get("resolved", "")).name == docx.name, "discover: material resolved")

    run_script("read_docx.py", "--docx", str(docx), "--out", str(work / "document.json"), "--text-out", str(work / "document.txt"))
    doc = read_json(work / "document.json")
    check(doc["block_count"] >= 14, "docx: blocks parsed", str(doc["block_count"]))
    check(len(doc["comments"]) == 5, "docx: native comments parsed", str(len(doc["comments"])))
    check(sum(len(b["highlight_spans"]) for b in doc["blocks"]) == 8, "docx: highlight spans parsed")

    run_script("scan_scope.py", "--work", str(work))
    scope = read_json(work / "scope.json")
    check(scope["statement_count"] >= 1, "scope: statement detected")
    check(len(scope["lock_marker_paragraphs"]) >= 1, "scope: lock marker detected")

    run_script("extract_candidates.py", "--work", str(work))
    cands = read_json(work / "candidates.json")
    ids = [c["id"] for c in cands["candidates"]]
    check(ids == ["C99-1", "C99-2", "C99-3", "C99-4", "C99-5", "C99-6"], "extract: 6 candidates in order", str(ids))
    by_id = {c["id"]: c for c in cands["candidates"]}
    check(by_id["C99-1"]["quote"] == "值得注意的是", "extract: C99-1 anchor text", by_id["C99-1"]["quote"])
    check(by_id["C99-2"]["quote"] == "显著高于", "extract: C99-2 anchor text")
    check(by_id["C99-6"]["quote"].startswith("其一，") and "其三，" in by_id["C99-6"]["quote"], "extract: group span covers all members")
    check(by_id["C99-6"].get("group", {}).get("members") == ["其一，", "其二，", "其三，"], "extract: group members recorded")
    check(len(cands["unassigned_highlights"]) == 0, "extract: no unassigned highlights")
    check(by_id["C99-5"].get("lock_marker") is not None, "extract: lock marker attached to candidate")
    check(any("值得注意的是" in c.get("sentence", "") for c in [by_id["C99-1"]]), "extract: sentence context")
    check(by_id["C99-1"]["comments"] and "C99-1" in by_id["C99-1"]["comments"][0]["text"], "extract: comment attached")

    # ---------------- positive validation / assembly
    judgments = {"case_id": "C99", "judgments": expected_judgments("C99"), "limitations": ["合成自检样例，非正式案例"]}
    write_json(work / "judgments.json", judgments)
    run_script("validate_judgments.py", "--work", str(work))
    val = read_json(work / "validation.json")
    check(val["ok"] is True, "validate: positive case passes", json.dumps(val["errors"], ensure_ascii=False))
    check(val["counts"]["verdicts"]["应修改"] == 2 and val["counts"]["verdicts"]["应保留"] == 4, "validate: verdict split")

    out = work / "output"
    run_script("assemble_output.py", "--work", str(work), "--output", str(out))
    result = read_json(out / "result.json")
    check(result["case_id"] == "C99", "assemble: case_id")
    check(result["status"] == "成功", "assemble: status 成功", result["status"])
    check(len(result["result"]["judgments"]) == 6, "assemble: 6 judgments")
    check(len(result["evidence"]) >= 6, "assemble: evidence register")
    check((out / "candidate_table.md").exists() and "C99-6" in (out / "candidate_table.md").read_text(encoding="utf-8"), "assemble: candidate table")
    check((out / "analysis_report.md").exists(), "assemble: output_contract md mapped")
    check(result["output_contract_map"].get("candidate_table") == "candidate_table.md", "assemble: contract map")
    check(all(ev.get("quote") for ev in result["evidence"]), "assemble: every evidence has quote")
    check("应保留" in result["result"]["judgments"][4]["verdict"], "assemble: lock candidate kept")
    md = (out / "judgment_report.md").read_text(encoding="utf-8")
    check("C99-6" in md and "作者范围" in md, "assemble: report content")
    binary_ext = {".png", ".pdf", ".docx", ".pptx", ".xlsx", ".jpg", ".jpeg", ".gif", ".zip"}
    check(not any(p.suffix.lower() in binary_ext for p in out.rglob("*")), "assemble: outputs are text only")

    # ---------------- negative paths (validator)
    doc_data = read_json(work / "document.json")
    scope_data = read_json(work / "scope.json")
    base = expected_judgments("C99")

    def neg(name: str, mutate, needle: str):
        items = json.loads(json.dumps(base))
        mutate(items)
        res = validate({"case_id": "C99", "judgments": items}, cands, doc_data, scope_data)
        ok = (not res["ok"]) and any(needle in e for e in res["errors"])
        check(ok, f"negative: {name}", json.dumps(res["errors"], ensure_ascii=False)[:200])

    def drop_one(items):
        items.pop(0)

    def extra_one(items):
        items.append(dict(items[0], id="C99-99"))

    def bad_verdict(items):
        items[0]["verdict"] = "可能"

    def fake_quote(items):
        items[0]["evidence"][0]["quote"] = "这句话根本不存在于原稿"

    def no_preserve(items):
        items[0].pop("protected_content")
        items[0]["handling"] = "删除该处让句子更干净"

    def keep_delete(items):
        items[1]["handling"] = "删除该比较词，使句子更简洁"

    def dup_id(items):
        items.append(json.loads(json.dumps(items[0])))

    def missing_locator(items):
        items[0]["evidence"][0]["locator"] = ""

    def revise_locked(items):
        items[4]["verdict"] = "应修改"
        items[4]["handling"] = "删除该评价性表述，保留事实"
        items[4]["protected_content"] = ["事实"]

    def group_member(items):
        items.append(dict(items[0], id="其一，"))

    def empty_features(items):
        items[0]["observed_features"] = []

    def evidence_far(items):
        items[0]["evidence"][0]["quote"] = "其一，其二，其三"

    neg("missing candidate", drop_one, "missing candidate")
    neg("extra candidate id", extra_one, "out-of-scope")
    neg("non-binary verdict", bad_verdict, "verdict must be exactly")
    neg("fabricated quote", fake_quote, "not in the candidate")
    neg("revise without preserve", no_preserve, "must state what must be preserved")
    neg("keep with delete handling", keep_delete, "must not instruct deletion")
    neg("duplicate id", dup_id, "duplicate candidate ids")
    neg("missing locator", missing_locator, "locator missing")
    neg("revise locked paragraph", revise_locked, "lock marker")
    neg("group member emitted", group_member, "out-of-scope")
    neg("empty observed features", empty_features, "observed_features is empty")
    neg("evidence outside context", evidence_far, "not in the candidate")

    # ---------------- extraction fallback (no list / comments / groups)
    fb = root / "fallback"
    fb_in = fb / "input"
    fb_mat = fb_in / "materials"
    fb_mat.mkdir(parents=True, exist_ok=True)
    fb_docx = fb_mat / "F01.docx"
    build_plain_docx(
        fb_docx,
        [
            ("第一句含有值得注意的是这一提示语。", ["值得注意的是"]),
            ("第二句报告显著高于对照的结果。", ["显著高于"]),
        ],
    )
    write_json(
        fb_in / "case.json",
        {"case_id": "F01", "material": {"filename": "F01.docx", "path": "materials/F01.docx", "sha256": sha256_file(fb_docx)}},
    )
    (fb_in / "task.md").write_text("# fallback\n", encoding="utf-8")
    run_script("discover_input.py", "--input", str(fb_in), "--work", str(fb))
    run_script("read_docx.py", "--docx", str(fb_docx), "--out", str(fb / "document.json"))
    run_script("scan_scope.py", "--work", str(fb))
    run_script("extract_candidates.py", "--work", str(fb))
    fbc = read_json(fb / "candidates.json")
    check([c["id"] for c in fbc["candidates"]] == ["F01-1", "F01-2"], "fallback: highlight-order ids", str([c["id"] for c in fbc["candidates"]]))
    check(fbc["candidates"][0]["quote"] == "值得注意的是", "fallback: quote extracted")
    check(any("no candidate list found" in w for w in fbc["warnings"]), "fallback: warning recorded")

    # ---------------- manifest sanity
    print(f"\nRESULT: {'PASS' if failed == 0 else 'FAIL'} ({passed}/{passed + failed} checks)")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
