#!/usr/bin/env python3
"""End-to-end self-check for the faithful-rewriting skill (synthetic case).

Builds a fictitious .docx with 8 numbered targets (E01-E08) and yellow highlights,
extracts it, writes sample rewrites, validates fidelity (positive + negative),
assembles deliverables, and checks the unified outer fields.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from auditlib import read_json, write_json  # noqa: E402

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"

TARGET_SEGMENTS = {
    "E01": [("E01 ", False), ("随着城市化进程的不断深入", True), ("，城市热岛效应", False),
            ("日益受到广泛关注", True), ("。本研究拟在2026年7月至9月于3个采样点开展观测，评估绿地覆盖率与地表温度之间的关系。", False)],
    "E02": [("E02 ", False), ("值得注意的是", True),
            ("，绿地覆盖率与地表温度呈显著负相关（r = -0.62，p = 0.008，n = 36），这可能提示绿地具有降温作用（Li et al., 2023）。然而，绿地覆盖率与地表温度的关系仍需进一步研究。", False)],
    "E03": [("E03 ", False),
            ("已有研究表明，绿地覆盖率每提高10%，地表温度平均降低0.8°C（温差范围0.3–1.2°C）。该结果在3个采样点中均一致。", False)],
    "E04": [("E04 ", False), ("本研究", False), ("假设", True),
            ("绿地覆盖率与地表温度的关系受树冠密度调节，并", False), ("将于2027年开展双因子实验加以检验", True), ("。", False)],
    "E05": [("E05 ", False), ("我们以2024年7月的36景Landsat影像", False), ("为例", True),
            ("（e.g., scene_01–scene_36），说明如何进行地表温度反演；该方法", False), ("尚未在冬季数据上验证", True), ("。", False)],
    "E06": [("E06 ", False),
            ("Smith等人（2019）报告了类似的相关关系，但该研究仅包含12个样点，且未控制高程；因此，其结论的外推应保持谨慎。", False)],
    "E07": [("E07 ", False), ("综上所述", True), ("，本研究为城市绿地规划", False), ("提供了新的思路", True),
            ("，具有重要的理论与实践意义。未来我们将把树冠密度纳入模型，以检验其调节作用。", False)],
    "E08": [("E08 ", False), ("In conclusion, ", True),
            ("our results demonstrate that green cover causes a 15% reduction in land surface temperature (Wang & Lee, 2021); this finding proves that greening interventions always reduce heat risk.", False)],
}
REPLACEMENTS = {
    "E01": "E01 随着城市化进程的不断深入，城市热岛效应日益受到广泛关注。本研究拟在2026年7月至9月于3个采样点开展观测，评估绿地覆盖率与地表温度之间的关系。",
    "E02": "E02 绿地覆盖率与地表温度呈显著负相关（r = -0.62，p = 0.008，n = 36），提示绿地可能具有降温作用（Li et al., 2023）。该关系的机制仍需验证。",
    "E03": "E03 已有研究表明，绿地覆盖率每提高10%，地表温度平均降低0.8°C（0.3–1.2°C）；3个采样点结果一致。",
    "E04": "E04 本研究假设树冠密度调节绿地覆盖率与地表温度的关系，并拟于2027年开展双因子实验检验。",
    "E05": "E05 我们以2024年7月的36景Landsat影像（例如 scene_01–scene_36）为例，说明地表温度反演流程；该方法尚未在冬季数据上验证。",
    "E06": "E06 Smith等人（2019）报告了类似的相关关系，但该研究仅有12个样点且未控制高程，因此其结论外推应保持谨慎。",
    "E07": "E07 本研究结果可供城市绿地规划参考。未来将把树冠密度纳入模型，检验其调节作用。",
    "E08": "E08 Our results demonstrate that green cover causes a 15% reduction in land surface temperature (Wang & Lee, 2021); this finding proves that greening interventions always reduce heat risk.",
}
EDIT_GOALS = {
    "E01": "E01 已清楚时可原样保留并说明理由，或作等义且有实际改善的轻改。",
    "E02": "E02 删除‘值得注意的是’套话与重复的‘仍需进一步研究’，保留相关系数、p 值、样本量、引文与可能性措辞。",
    "E03": "E03 压缩括号内重复的‘温差范围’，保留 10%、0.8°C、0.3–1.2°C、3 个采样点。",
    "E04": "E04 把‘假设/将于’的待验证状态保留，改写为更紧凑的表述。",
    "E05": "E05 删除 e.g. 套式、保留‘为例’示例状态与‘尚未验证’的状态。",
    "E06": "E06 保留 Smith 等人（2019）的引文归属、12 个样点与‘未控制高程’的否定。",
    "E07": "E07 删除‘综上所述’‘提供了新的思路’‘具有重要的理论与实践意义’等拔高表态，把未来工作说得具体。",
    "E08": "E08 删除 In conclusion 机械开头，保留 demonstrate/causes/proves/always 的原有强度与引文。",
}
AI_ISSUES = {
    "E01": ["按约定保留原句（已清楚）"],
    "E02": ["套话（值得注意的是）", "重复（仍需进一步研究）"],
    "E03": ["重复表述（温差范围）"],
    "E04": ["冗余（假设…将于…加以检验）"],
    "E05": ["套式（e.g.）", "冗余（如何进行）"],
    "E06": ["冗余连接词"],
    "E07": ["套话（综上所述）", "拔高表态（新思路/重要意义）"],
    "E08": ["机械开头（In conclusion）"],
}
PRESERVED = {
    "E01": ["2026年7月至9月、3个采样点、观察目标不变", "研究状态为拟开展"],
    "E02": ["r=-0.62、p=0.008、n=36 与显著负相关", "Li et al., 2023 引文落点", "‘可能提示’的推断强度"],
    "E03": ["10%、0.8°C、0.3–1.2°C、3 个采样点", "‘已有研究表明’的证据来源"],
    "E04": ["‘假设’与‘拟于2027年’的待验证状态", "双因子实验"],
    "E05": ["2024年7月、36景Landsat影像", "‘为例’的示例状态", "‘尚未验证’"],
    "E06": ["Smith等人（2019）归属", "12个样点", "未控制高程的否定", "仅……的限定"],
    "E07": ["未来将纳入树冠密度模型（仍为计划）"],
    "E08": ["15%、(Wang & Lee, 2021)、causes/proves/always 的强度"],
}


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def runs_xml(segments):
    out = []
    for text, hl in segments:
        rpr = '<w:rPr><w:highlight w:val="yellow"/></w:rPr>' if hl else ""
        out.append(f'<w:r>{rpr}<w:t xml:space="preserve">{esc(text)}</w:t></w:r>')
    return "".join(out)


def para_xml(segments, style=None):
    ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    return f"<w:p>{ppr}{runs_xml(segments)}</w:p>"


def write_docx(path: Path):
    body = []
    body.append(para_xml([("城市绿地与地表温度关系研究（合成示例）", False)], style="Title"))
    body.append(para_xml([("本文基于2025年某地3个采样点的数据，讨论城市热岛与绿地覆盖率的关系。以下编号段落为本次编辑范围。", False)]))
    body.append(para_xml([("编辑要求：仅改写编号段落 E01–E08，保留数字、引文、研究状态、条件与论断力度；黄色高亮为需要处理的具体表达；未编号段落不改。", False)]))
    for tid in sorted(TARGET_SEGMENTS):
        body.append(para_xml(TARGET_SEGMENTS[tid]))
    body.append(para_xml([("（致谢与数据可得性说明不在本次编辑范围内。）", False)]))
    tbl = ("<w:tbl><w:tr><w:tc><w:p><w:r><w:t>样点</w:t></w:r></w:p></w:tc>"
           "<w:tc><w:p><w:r><w:t>绿地覆盖率(%)</w:t></w:r></w:p></w:tc></w:tr>"
           "<w:tr><w:tc><w:p><w:r><w:t>S1</w:t></w:r></w:p></w:tc>"
           "<w:tc><w:p><w:r><w:t>42</w:t></w:r></w:p></w:tc></w:tr></w:tbl>")
    doc = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           f'<w:document xmlns:w="{W_NS}"><w:body>' + "".join(body) + tbl + "</w:body></w:document>")
    ct = ('<?xml version="1.0" encoding="UTF-8"?>'
          '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
          '</Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
            '</Relationships>')
    with zipfile.ZipFile(str(path), "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ct)
        z.writestr("_rels/.rels", rels)
        z.writestr("word/document.xml", doc)


def make_rewrites():
    targets = []
    for tid in sorted(TARGET_SEGMENTS):
        orig = "".join(t for t, _ in TARGET_SEGMENTS[tid])
        entry = {
            "target_id": tid, "replacement": REPLACEMENTS[tid],
            "edit_goal": EDIT_GOALS[tid], "ai_issues": AI_ISSUES[tid],
            "preserved_points": PRESERVED[tid], "confidence": "high",
            "uncertainties": [],
        }
        if tid == "E01":
            entry["kept_original"] = True
            entry["keep_reason"] = "该段已清楚交代拟开展的时间、采样点与评估目标，按 E01 约定原样保留并说明理由。"
            entry["replacement"] = orig
        targets.append(entry)
    return {"case_id": "SELF-RW-01", "targets": targets, "uncertainties": ["示例案例为合成文本，非正式案例。"]}


def run(cmd):
    return subprocess.run([sys.executable] + cmd, capture_output=True, text=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    base = Path(args.work) / "_selfcheck"
    if base.exists():
        shutil.rmtree(base)
    base.mkdir(parents=True)
    failures, checks = [], 0

    def check(cond, msg):
        nonlocal checks
        checks += 1
        print(("ok: " if cond else "FAIL: ") + msg)
        if cond is False:
            failures.append(msg)

    case_dir = base / "case"
    case_dir.mkdir()
    write_docx(case_dir / "C01_synthetic.docx")
    write_json(case_dir / "case.json", {
        "case_id": "SELF-RW-01",
        "task": "对编号段落 E01–E08 做保真改写，仅改圈定段落，交付逐段替换稿与保真核对表。",
        "output_contract": {"replacement_text": "replacement_text.md", "rewrites": "rewrites.json",
                            "fidelity_checklist": "fidelity_checklist.json", "report": "rewrite_report.md"},
    })
    (case_dir / "task.md").write_text("科研写作保真改写：按 Word 中 E01-E08 的编辑委托逐段改写。\n", encoding="utf-8")
    work = base / "work"
    p = run([str(HERE / "discover_input.py"), "--input", str(case_dir), "--work", str(work)])
    check(p.returncode == 0, "discover_input runs")
    man = read_json(work / "input_manifest.json", {})
    check(man.get("case_id") == "SELF-RW-01", "case_id discovered")
    p = run([str(HERE / "extract_case.py"), "--input", str(case_dir), "--work", str(work)])
    check(p.returncode == 0, "extract_case runs")
    doc = read_json(work / "doc.json", {})
    tids = [t["target_id"] for t in doc.get("targets", [])]
    check(tids == [f"E{i:02d}" for i in range(1, 9)], f"8 targets E01-E08 detected: {tids}")
    check(all(t.get("highlights") for t in doc.get("targets", [])
              if t["target_id"] in ("E01", "E02", "E04", "E05", "E07", "E08")),
          "yellow highlights captured for targets")
    check(len(doc.get("paragraphs", [])) >= 11, "full manuscript paragraphs extracted")
    check(any("编辑要求" in x and "仅改写" in x for x in doc.get("instructions_paragraphs", [])),
          "edit instructions extracted")
    check(len(doc.get("tables", [])) == 1, "table extracted")

    rewrites = make_rewrites()
    write_json(work / "rewrites.json", rewrites)
    p = run([str(HERE / "validate_rewrites.py"), "--work", str(work)])
    check(p.returncode == 0 and "RESULT: PASS" in p.stdout, "validate_rewrites passes on valid rewrites")
    if p.returncode != 0:
        print(p.stdout[-2000:])
    val = read_json(work / "validation_report.json", {})
    check(val.get("summary", {}).get("targets_rewritten") == 8, "8 targets validated")
    check(val.get("summary", {}).get("chars_after", 0) < val.get("summary", {}).get("chars_before", 0),
          "rewrites shortened overall")
    check(val.get("summary", {}).get("boilerplate_after", 0) < val.get("summary", {}).get("boilerplate_before", 0),
          "boilerplate decreased")
    check(not any("number" in e for e in val.get("errors", [])), "no number errors in valid rewrites")

    out = base / "out"
    p = run([str(HERE / "assemble_outputs.py"), "--input", str(case_dir), "--work", str(work), "--output", str(out)])
    check(p.returncode == 0 and "RESULT: PASS" in p.stdout, "assemble_outputs gate passes")
    res = read_json(out / "result.json", {})
    check(res.get("case_id") == "SELF-RW-01", "result.json case_id")
    check(res.get("status") == "success", "result.json status=success")
    check(all(k in res for k in ("case_id", "result", "evidence", "status", "uncertainties")),
          "unified outer fields present")
    check(len(res.get("result", {}).get("targets", [])) == 8, "result embeds 8 target rewrites")
    check(len(res.get("result", {}).get("checklist", [])) == 8, "result embeds checklist for 8 targets")
    rows = sum(len(t.get("rows", [])) for t in res["result"]["checklist"])
    check(rows == 64, f"checklist rows = 8 targets x 8 categories (got {rows})")
    rep = (out / "replacement_text.md").read_text(encoding="utf-8")
    check(all(t in rep for t in tids), "replacement_text.md contains every target")
    chk = (out / "fidelity_checklist.md").read_text(encoding="utf-8")
    check("E08" in chk and "引文与归属" in chk, "fidelity_checklist.md contains the table")
    check((out / "rewrite_report.md").exists() and "保真核对表" in (out / "rewrite_report.md").read_text(encoding="utf-8"),
          "rewrite_report.md written")
    check(all((out / f).exists() for f in ("replacement_text.md", "rewrites.json", "fidelity_checklist.json", "evidence.json")),
          "contract/report files exist")

    # ---------------- negative validation -------------------------------- #
    def neg_case(name, mutate, expect_substrings):
        rw = json.loads(json.dumps(rewrites))
        mutate(rw)
        w = base / ("w_" + name)
        shutil.copytree(work, w)
        write_json(w / "rewrites.json", rw)
        p = run([str(HERE / "validate_rewrites.py"), "--work", str(w)])
        ok = p.returncode == 1 and "RESULT: FAIL" in p.stdout and all(s in p.stdout for s in expect_substrings)
        check(ok, f"negative case '{name}' rejected ({'; '.join(expect_substrings)})")
        if not ok:
            print("   stdout tail:", p.stdout[-800:])

    def drop_number(rw):
        for t in rw["targets"]:
            if t["target_id"] == "E03":
                t["replacement"] = t["replacement"].replace("0.8°C", "")

    neg_case("drop_number", drop_number, ["number(s) dropped"])

    def inflate(rw):
        for t in rw["targets"]:
            if t["target_id"] == "E04":
                t["replacement"] = "E04 本研究证实树冠密度调节绿地覆盖率与地表温度的关系。"

    neg_case("inflate_claim", inflate, ["strong/absolute claim introduced", "research-status marker lost"])

    def move_citation(rw):
        for t in rw["targets"]:
            if t["target_id"] == "E06":
                t["replacement"] = "E06 Brown（2022）报告了类似的相关关系，但该研究仅有12个样点且未控制高程，因此其结论外推应保持谨慎。"

    neg_case("move_citation", move_citation, ["dropped or moved", "introduced"])

    def fake_completed(rw):
        for t in rw["targets"]:
            if t["target_id"] == "E05":
                t["replacement"] = "E05 我们以2024年7月的36景Landsat影像（例如 scene_01–scene_36）为例，说明地表温度反演流程；该方法已在冬季数据上验证。"

    neg_case("plan_to_completed", fake_completed, ["negation removed", "introduces completed-research wording"])

    def unchanged(rw):
        for t in rw["targets"]:
            if t["target_id"] == "E08":
                t["replacement"] = next(x for x in TARGET_SEGMENTS["E08"])
                t["replacement"] = "E08 " + "".join(x[0] for x in TARGET_SEGMENTS["E08"][1:])
                t.pop("kept_original", None)

    neg_case("unchanged_without_reason", unchanged, ["identical to original"])

    def new_number(rw):
        for t in rw["targets"]:
            if t["target_id"] == "E02":
                t["replacement"] = t["replacement"].replace("p = 0.008", "p = 0.008，置信区间 0.95")

    neg_case("new_number", new_number, ["new number(s) introduced"])

    def missing_target(rw):
        rw["targets"] = [t for t in rw["targets"] if t["target_id"] != "E07"]

    neg_case("missing_target", missing_target, ["missing rewrite for target E07"])

    # negative: no docx -> extract returns 3
    empty_dir = base / "nodoc"
    empty_dir.mkdir()
    write_json(empty_dir / "case.json", {"case_id": "SELF-NODOC"})
    wempty = base / "w_nodoc"
    run([str(HERE / "discover_input.py"), "--input", str(empty_dir), "--work", str(wempty)])
    p = run([str(HERE / "extract_case.py"), "--input", str(empty_dir), "--work", str(wempty)])
    check(p.returncode == 3, "extract_case flags missing Word/targets (exit 3)")

    print(f"RESULT: {'PASS' if not failures else 'FAIL'} ({checks - len(failures)}/{checks} checks)")
    if failures:
        for f in failures:
            print(" -", f)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
