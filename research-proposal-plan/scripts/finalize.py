#!/usr/bin/env python3
"""finalize.py - write the source/change record + result.json and gate delivery.

Usage:
  python3 scripts/finalize.py --input /input --work /app/work --output /app/output \
      [--proposal /app/work/proposal.json] [--spec /app/work/changes_spec.json]

Checks: proposal.md sections, proposal.docx (real Word file with tables),
preview.png (rendered, non-blank), proposal.pdf (%PDF, pages), evidence_map.json,
validation_report.ok, and contract fields. Supports file-path contracts and
result-field contracts (deliverable / preserved_facts / evidence_map / change_log
/ case_id / status / sources / exceptions ...). Exit 0 = PASS.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import core  # noqa: E402

SECTIONS = [
    ("background", "## 1. 研究背景"),
    ("questions", "## 2. 研究问题"),
    ("objectives", "## 3. 研究目标"),
    ("technical_route", "## 4. 技术路线"),
    ("stage_plan", "## 5. 阶段计划"),
    ("budget", "## 6. 预算"),
    ("risks", "## 7. 风险"),
    ("outcomes", "## 8. 预期成果"),
    ("evidence", "## 9. 证据与引用"),
    ("uncertainties", "## 10. 不确定性"),
    ("change_log", "## 11. 修改记录"),
]


def esc(s):
    return str(s).replace("|", "\\|").replace("\n", " ")


def check_md(path):
    res = {"exists": Path(path).exists(), "bytes": 0, "sections": {}, "ok": False}
    if not res["exists"]:
        return res
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    res["bytes"] = len(text.encode("utf-8"))
    res["chars"] = len(text)
    for name, marker in SECTIONS:
        res["sections"][name] = marker in text
    res["has_title"] = text.lstrip().startswith("# ")
    res["table_rows"] = sum(1 for ln in text.splitlines() if ln.strip().startswith("|"))
    res["ok"] = res["has_title"] and all(res["sections"].values())
    return res


def check_docx(path):
    res = {"exists": Path(path).exists(), "bytes": 0, "is_zip": False,
           "has_document_xml": False, "paragraphs": 0, "tables": 0, "text_chars": 0}
    if not res["exists"]:
        return res
    res["bytes"] = Path(path).stat().st_size
    try:
        with zipfile.ZipFile(str(path)) as z:
            res["is_zip"] = True
            names = z.namelist()
            res["has_document_xml"] = "word/document.xml" in names
            if res["has_document_xml"]:
                xml = z.read("word/document.xml").decode("utf-8", "replace")
                res["tables"] = xml.count("<w:tbl>")
                res["paragraphs"] = xml.count("<w:p>") + xml.count("<w:p ")
                res["text_chars"] = len(re.sub(r"<[^>]+>", "", xml))
                try:
                    root = ET.fromstring(xml)
                    res["xml_parses"] = True
                    res["root"] = root.tag.split("}")[-1]
                except Exception:
                    res["xml_parses"] = False
    except Exception as exc:
        res["error"] = str(exc)[:120]
    res["ok"] = bool(res["is_zip"] and res["has_document_xml"] and res["paragraphs"] > 15
                     and res["tables"] >= 3 and res.get("xml_parses", False))
    return res


def check_png(path):
    res = {"exists": Path(path).exists(), "is_png": False, "not_blank": False,
           "bytes": 0}
    if not res["exists"]:
        return res
    res["bytes"] = Path(path).stat().st_size
    try:
        from PIL import Image, ImageStat
        img = Image.open(path)
        res["is_png"] = img.format == "PNG"
        res["size"] = list(img.size)
        small = img.convert("RGB").resize((64, 64))
        colors = small.getcolors(maxcolors=64 * 64) or []
        stat = ImageStat.Stat(small.convert("L"))
        res["distinct_colors_64x64"] = len(colors)
        res["luma_std"] = round(stat.stddev[0], 2)
        res["not_blank"] = len(colors) > 3 and stat.stddev[0] > 2.0
    except Exception as exc:
        res["error"] = str(exc)[:120]
    return res


def check_pdf(path):
    res = {"exists": Path(path).exists(), "is_pdf": False, "bytes": 0}
    if not res["exists"]:
        return res
    res["bytes"] = Path(path).stat().st_size
    with open(path, "rb") as fh:
        head = fh.read(8)
        res["is_pdf"] = head.startswith(b"%PDF-")
        fh.seek(0)
        data = fh.read()
        res["pages"] = max(len(re.findall(rb"/Type\s*/Page[^s]", data)),
                           len(re.findall(rb"/Type\s*/Pages", data)))
    return res


def render_record(case, prop, validation, render, spec, checks, errors):
    spec = spec or {}
    out = []
    out.append("# 来源与修改记录 — %s" % (case.get("case_id") or prop.get("case_id") or ""))
    out.append("")
    out.append("**文稿**：%s ｜ **版本**：%s ｜ **周期/预算**：%s 个月 / %s %s" % (
        prop.get("title", ""), prop.get("version", "v1"),
        (prop.get("constraints") or {}).get("duration_months"),
        (prop.get("constraints") or {}).get("budget_total"),
        (prop.get("constraints") or {}).get("currency", "")))
    out.append("")
    out.append("## 1. 摘要")
    out.append("")
    out.append(spec.get("summary") or
               "按输入材料抽取周期/预算/伦理等约束与真实引用，生成七要素齐全的开题报告与研究计划"
               "书（Markdown + Word），所有关键论断带证据映射（引用 / 源数据摘录 / 显式假设），"
               "并校验目标-问题-路线-里程碑-风险-成果的一致性与周期/预算可行性。")
    out.append("")
    if spec.get("actions"):
        out.append("### 人工/Agent 修改与确认")
        for a in spec["actions"]:
            out.append("- %s" % a)
        out.append("")

    cons = prop.get("constraints") or {}
    out.append("## 2. 约束与可行性")
    out.append("")
    out.append("- 周期：%s 个月（来源：%s）" % (cons.get("duration_months"),
                                        ", ".join(cons.get("sources") or []) or "材料/case"))
    out.append("- 预算：%s %s（来源：同上）" % (cons.get("budget_total"),
                                         cons.get("currency", "")))
    tot = sum(float(b.get("amount") or 0) for b in (prop.get("budget") or []))
    out.append("- 预算合计：%s；上限：%s；%s" % (
        tot, cons.get("budget_total"),
        "未超支" if float(cons.get("budget_total") or 0) >= tot else "!! 超支"))
    out.append("- 伦理/合规要求：%s；截止：%s" % (
        "需要" if cons.get("ethics_required") else "未提及", cons.get("deadline", "未说明")))
    if cons.get("personnel"):
        out.append("- 人员条件：%s" % "；".join(str(x) for x in cons.get("personnel")))
    if cons.get("data"):
        out.append("- 数据条件：%s" % "；".join(str(x) for x in cons.get("data")))
    out.append("")

    out.append("## 3. 七要素覆盖")
    out.append("")
    out.append("| 要素 | 内容数 |")
    out.append("|---|---|")
    out.append("| 研究背景与问题缺口 | known=%d, unknown=%d |" % (
        len((prop.get("background") or {}).get("known") or []),
        len((prop.get("background") or {}).get("unknown") or [])))
    out.append("| 研究问题 | %d |" % len(prop.get("research_questions") or []))
    out.append("| 研究目标 | %d |" % len(prop.get("objectives") or []))
    out.append("| 技术路线（工作包） | %d |" % len(
        (prop.get("technical_route") or {}).get("work_packages") or []))
    out.append("| 阶段计划（里程碑） | %d |" % len(prop.get("milestones") or []))
    out.append("| 风险与备选方案 | %d |" % len(prop.get("risks") or []))
    out.append("| 预期成果 | %d |" % len(prop.get("expected_outcomes") or []))
    out.append("")

    out.append("## 4. 论断与证据映射（%d 条论断 / %d 条引用）" % (
        len(prop.get("claims") or []), len(prop.get("citations") or [])))
    out.append("")
    out.append("| 论断 | 内容 | 证据 | 置信度 |")
    out.append("|---|---|---|---|")
    for k in prop.get("claims") or []:
        ev = []
        for e in k.get("evidence") or []:
            ev.append("%s:%s%s" % (e.get("type", ""), e.get("ref") or e.get("source", ""),
                                   ("（" + str(e.get("quote", ""))[:40] + "）")
                                   if e.get("quote") else ""))
        out.append("| %s | %s | %s | %s |" % (
            esc(k.get("id", "")), esc(k.get("text", "")), esc("；".join(ev)),
            esc(k.get("confidence", "-"))))
    out.append("")
    out.append("### 引用列表")
    out.append("")
    for c in prop.get("citations") or []:
        out.append("- [%s] %s%s%s" % (
            c.get("id", ""), c.get("ref", ""),
            (" · " + c["source"]) if c.get("source") else "",
            "" if c.get("verified") is not False else "（未核验）"))
    out.append("")

    out.append("## 5. 交付与导出检查")
    out.append("")
    out.append("- proposal.md：%s bytes；章节齐全=%s；表格行=%s" % (
        checks["md"].get("bytes"), all(checks["md"].get("sections", {}).values()),
        checks["md"].get("table_rows")))
    out.append("- proposal.docx：%s bytes；段落=%s；表格=%s；XML 合法=%s" % (
        checks["docx"].get("bytes"), checks["docx"].get("paragraphs"),
        checks["docx"].get("tables"), checks["docx"].get("xml_parses")))
    out.append("- preview.png：%s；%s" % (checks["preview"].get("size"),
                                        "非空白" if checks["preview"].get("not_blank") else "空白/异常"))
    out.append("- proposal.pdf：%s bytes；%s 页；后端=%s" % (
        checks["pdf"].get("bytes"), checks["pdf"].get("pages"),
        (render or {}).get("pdf", {}).get("backend")))
    out.append("- evidence_map.json：%d 条论断映射" % (
        (render or {}).get("evidence_claims") or 0))
    out.append("")

    out.append("## 6. 校验结果")
    out.append("")
    vc = validation or {}
    out.append("- 内容模型校验：%s（问题 %s / 目标 %s / 工作包 %s / 里程碑 %s / 风险 %s / "
               "成果 %s / 预算项 %s / 论断 %s / 引用 %s；源数据摘录核对 %s 条）" % (
                   "PASS" if vc.get("ok") else "FAIL", vc.get("question_count"),
                   vc.get("objective_count"), vc.get("work_package_count"),
                   vc.get("milestone_count"), vc.get("risk_count"),
                   vc.get("outcome_count"), vc.get("budget_item_count"),
                   vc.get("claim_count"), vc.get("citation_count"),
                   vc.get("source_quotes_checked")))
    for w in (vc.get("warnings") or [])[:12]:
        out.append("  - 警告：%s" % w)
    for e in (vc.get("errors") or [])[:12]:
        out.append("  - 错误：%s" % e)
    for e in errors:
        out.append("  - 门禁失败：%s" % e)
    out.append("")

    out.append("## 7. 不确定性与需人工确认")
    out.append("")
    for u in prop.get("uncertainties") or []:
        out.append("- %s" % u)
    if not (prop.get("uncertainties") or []):
        out.append("- 材料范围内未发现未决问题。")
    if spec.get("limitations"):
        out.append("- 限制：%s" % spec["limitations"])
    out.append("")

    out.append("## 8. 修改记录")
    out.append("")
    cl = prop.get("change_log") or []
    if cl:
        for c in cl:
            if isinstance(c, dict):
                out.append("- %s：%s%s" % (
                    c.get("action", ""), c.get("reason", ""),
                    ("（人工确认：%s）" % c["manual_confirmation"])
                    if c.get("manual_confirmation") else ""))
            else:
                out.append("- %s" % c)
    else:
        out.append("- v1：依据输入材料生成初稿并校验。")
    out.append("")
    out.append("## 9. 文件清单")
    out.append("")
    out.append("- 路径与 sha256 见 `result.json` 的 `files`。")
    out.append("")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    ap.add_argument("--proposal", default="")
    ap.add_argument("--spec", default="")
    ap.add_argument("--case", default="")
    args = ap.parse_args()

    work = Path(args.work)
    outdir = core.ensure_dir(args.output)
    input_dir = Path(args.input)
    case = core.read_json(Path(args.case) if args.case else input_dir / "case.json", {}) or {}
    prop = core.read_json(args.proposal or (work / "proposal.json"), {}) or {}
    validation = core.read_json(work / "validation_report.json", {}) or {}
    render = core.read_json(work / "render_report.json", {}) or {}
    spec = core.read_json(args.spec or (work / "changes_spec.json"), {}) or {}
    if case.get("case_id") is None:
        case["case_id"] = prop.get("case_id")
    case["_input_dir"] = str(input_dir)

    file_contract, result_fields = core.parse_contract(case)
    if not file_contract:
        file_contract = {
            "deliverable": {"value": "proposal.md", "required": True},
            "editable_document": {"value": "proposal.docx", "required": True},
            "preview": {"value": "preview.png", "required": True},
            "pdf": {"value": "proposal.pdf", "required": True},
        }
    core.write_json(work / "contract.json",
                    {"files": file_contract, "result_fields": result_fields})

    default_map = {
        "md": outdir / "proposal.md",
        "docx": outdir / "proposal.docx",
        "png": outdir / "preview.png",
        "pdf": outdir / "proposal.pdf",
    }
    required = {}
    for field, spec_item in file_contract.items():
        val = spec_item.get("value")
        if not val:
            continue
        kind = core.contract_kind(field, val)
        target = Path(val)
        if not target.is_absolute():
            target = outdir / target
        src = default_map.get(kind)
        if src and src.exists() and src.resolve() != target.resolve():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, target)
        required[field] = {"value": val, "abs": str(target), "kind": kind,
                           "required": bool(spec_item.get("required", True))}

    checks = {
        "md": check_md(default_map["md"]),
        "docx": check_docx(default_map["docx"]),
        "preview": check_png(default_map["png"]),
        "pdf": check_pdf(default_map["pdf"]),
    }
    errors = []
    for field, r in required.items():
        if not r["required"]:
            continue
        if Path(r["value"]).name.lower() == "result.json" or field in ("result", "result_json"):
            continue
        p = Path(r["abs"])
        if not p.exists() or p.stat().st_size == 0:
            errors.append("required artifact missing/empty: %s -> %s" % (field, r["value"]))
    md = checks["md"]
    if not md.get("exists"):
        errors.append("proposal.md missing")
    elif not md.get("ok"):
        missing = [k for k, v in (md.get("sections") or {}).items() if not v]
        errors.append("proposal.md missing sections/title: %s" % ", ".join(missing or ["title"]))
    dx = checks["docx"]
    if not dx.get("ok"):
        errors.append("proposal.docx invalid/incomplete (zip=%s xml=%s paragraphs=%s tables=%s)"
                      % (dx.get("is_zip"), dx.get("has_document_xml"),
                         dx.get("paragraphs"), dx.get("tables")))
    pv = checks["preview"]
    if not pv.get("exists") or not pv.get("not_blank"):
        errors.append("preview.png missing/blank")
    elif pv.get("size") and pv["size"][1] < 600:
        errors.append("preview.png too small: %s" % (pv.get("size"),))
    pd = checks["pdf"]
    if not pd.get("is_pdf"):
        errors.append("proposal.pdf missing or invalid")
    elif not pd.get("pages"):
        errors.append("proposal.pdf has no pages")
    if validation and validation.get("ok") is False:
        errors.append("validation_report is not ok: %s"
                      % "; ".join((validation.get("errors") or [])[:4]))
    if not validation:
        errors.append("validation_report.json missing (run validate_proposal.py)")

    # ---- change log + evidence map + preserved facts
    ev = core.read_json(outdir / "evidence_map.json", {}) or {}
    change_log = []
    for c in prop.get("change_log") or []:
        if isinstance(c, dict):
            change_log.append(c)
        else:
            change_log.append({"action": str(c), "reason": ""})
    auto_log = [
        {"action": "extract_constraints", "reason": "duration/budget/ethics parsed from "
         "case.json + materials with source refs"},
        {"action": "draft_and_validate_structure",
         "reason": "seven elements, objective-question-outcome alignment, budget/stage "
                   "feasibility and evidence gates checked by validate_proposal.py"},
        {"action": "render", "reason": "proposal.md + proposal.docx + preview.png + "
         "proposal.pdf generated by render_proposal.py"},
        {"action": "finalize", "reason": "delivery gate checks; see result.json.checks"},
    ]
    if not change_log:
        change_log = auto_log
    else:
        change_log.extend(auto_log)

    preserved = []
    for k in prop.get("claims") or []:
        types = [e.get("type") for e in (k.get("evidence") or [])]
        if any(t in ("citation", "source_data") for t in types):
            preserved.append({
                "claim_id": k.get("id"), "text": k.get("text", ""),
                "evidence": [{"type": e.get("type"),
                              "ref": e.get("ref") or e.get("source", ""),
                              "quote": e.get("quote", "")}
                             for e in (k.get("evidence") or [])],
                "confidence": k.get("confidence"),
            })

    # ---- record file
    record_md = outdir / "changes.md"
    record_md.write_text(render_record(case, prop, validation, render, spec, checks, errors),
                         encoding="utf-8")
    for field, r in required.items():
        if r["kind"] == "md" and Path(r["abs"]).name != "proposal.md":
            target = Path(r["abs"])
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(record_md, target)

    core.write_json(outdir / "change_log.json", {"change_log": change_log})

    sources = []
    for c in prop.get("citations") or []:
        if c.get("source") and c["source"] not in sources:
            sources.append(c["source"])
    for k in prop.get("claims") or []:
        for e in k.get("evidence") or []:
            r = e.get("ref") or e.get("source")
            if r and e.get("type") == "source_data" and r not in sources:
                sources.append(r)
    if (prop.get("constraints") or {}).get("sources"):
        for s in prop["constraints"]["sources"]:
            if s not in sources:
                sources.append(s)

    status = "completed" if not errors else "partial"
    exceptions = [str(u) for u in (prop.get("uncertainties") or [])]
    if spec.get("limitations"):
        exceptions.append(str(spec["limitations"]))
    exceptions.extend("gate: " + e for e in errors)

    result = {
        "case_id": case.get("case_id"),
        "status": status,
        "output_root": str(outdir),
        "absolute_paths": {f: r["abs"] for f, r in required.items()},
        "checks": checks,
        "validation_ok": validation.get("ok"),
        "sources": sources,
        "uncertainties": prop.get("uncertainties") or [],
        "exceptions": exceptions,
        "documents": {
            "markdown": "proposal.md",
            "docx": "proposal.docx" if dx.get("ok") else "",
            "preview": "preview.png",
            "pdf": "proposal.pdf" if pd.get("is_pdf") else "",
            "pages": render.get("preview_pages"),
            "pdf_backend": (render.get("pdf") or {}).get("backend"),
            "sections": (md.get("sections") or {}),
        },
        "proposal": {
            "title": prop.get("title"),
            "version": prop.get("version", "v1"),
            "constraints": prop.get("constraints") or {},
            "budget_total_planned": validation.get("budget", {}).get("total"),
            "counts": {
                "research_questions": validation.get("question_count"),
                "objectives": validation.get("objective_count"),
                "work_packages": validation.get("work_package_count"),
                "milestones": validation.get("milestone_count"),
                "risks": validation.get("risk_count"),
                "expected_outcomes": validation.get("outcome_count"),
                "claims": validation.get("claim_count"),
                "citations": validation.get("citation_count"),
            },
            "risk_categories": validation.get("risk_categories"),
        },
        "files": {},
        "limitations": spec.get("limitations") or "",
    }
    for f, r in required.items():
        result[f] = r["value"]
    for p in sorted(outdir.rglob("*")):
        if p.is_file() and p.name != "result.json":
            result["files"][p.relative_to(outdir).as_posix()] = {
                "bytes": p.stat().st_size, "sha256": core.sha256_file(p)}
    result["files"]["result.json"] = {"bytes": 0, "sha256": "self"}

    ctx = {
        "case_id": case.get("case_id"),
        "status": status,
        "deliverable": "proposal.md",
        "editable_document": "proposal.docx",
        "preserved_facts": preserved,
        "evidence_map": ev,
        "change_log": change_log,
        "exceptions": exceptions,
        "sources": sources,
        "files": {k: v for k, v in result["files"].items() if k != "result.json"},
        "absolute_paths": result["absolute_paths"],
        "direct": {},
    }
    for v in required.values():
        if v["kind"] == "md" and not v["value"].lower().endswith("changes.md"):
            ctx["deliverable"] = v["value"]
    if ctx["deliverable"].lower().endswith((".md",)) and ctx["deliverable"] != "proposal.md":
        pass
    unmapped = []
    for name in result_fields:
        val = core.result_field_value(name, ctx)
        if val is None:
            unmapped.append(name)
        result[name] = val
    # convenience top-level fields (also fill when the contract doesn't list them)
    result.setdefault("deliverable", "proposal.md")
    result["editable_document"] = "proposal.docx"
    result["preserved_facts"] = preserved
    result["evidence_map"] = ev
    result["change_log"] = change_log
    result["exceptions"] = exceptions
    result["unmapped_result_fields"] = unmapped
    core.write_json(outdir / "result.json", result)
    result["files"]["result.json"] = {"bytes": (outdir / "result.json").stat().st_size,
                                      "sha256": core.sha256_file(outdir / "result.json")}
    core.write_json(outdir / "result.json", result)

    print("== delivery gate ==")
    for field, r in required.items():
        p = Path(r["abs"])
        print("  %-16s %-18s exists=%s bytes=%s" % (
            field, r["value"], p.exists(), p.stat().st_size if p.exists() else 0))
    if result_fields:
        print("  result fields:", ", ".join(result_fields))
        if unmapped:
            print("  unmapped       :", ", ".join(unmapped))
    print("  md    :", {k: md.get(k) for k in ("bytes", "has_title", "table_rows", "ok")})
    print("  docx  :", {k: dx.get(k) for k in ("is_zip", "paragraphs", "tables", "ok")})
    print("  png   :", {k: pv.get(k) for k in ("is_png", "size", "not_blank")})
    print("  pdf   :", {k: pd.get(k) for k in ("is_pdf", "pages", "bytes")})
    print("wrote", outdir / "changes.md", "|", outdir / "result.json")
    if errors:
        for e in errors:
            print("FAIL:", e)
        print("RESULT: FAIL")
        return 1
    print("RESULT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
