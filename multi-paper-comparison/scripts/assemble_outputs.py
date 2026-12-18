#!/usr/bin/env python3
"""Assemble final deliverables under /app/output (text only) + contract-mapped result.json.

Usage: python3 assemble_outputs.py --input /input --work /app/work --output /app/output

Generated: comparison_matrix.json/.csv/.md, comparability.json, synthesis.json,
evidence_cards.json, answers.md, report.md, run_notes.json, result.json + one file per
output_contract field. Never emits binary files. Exit 0 only if validation.json is clean.
"""
from __future__ import annotations

import argparse
import csv
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from skillkit import discover_input, map_contract, norm_ws, now_iso, read_json, slug, write_json  # noqa: E402

CONTRACT_RULES = [
    ("comparab", "comparability.json"), ("gate", "comparability.json"), ("pairwise", "comparability.json"),
    ("comparison", "comparison_matrix.json"), ("matrix", "comparison_matrix.json"),
    ("table", "comparison_matrix.json"), ("extraction", "comparison_matrix.json"),
    ("field", "comparison_matrix.json"), ("row", "comparison_matrix.json"),
    ("synthes", "synthesis.json"), ("pool", "synthesis.json"), ("stat", "synthesis.json"),
    ("evidence", "evidence_cards.json"), ("card", "evidence_cards.json"), ("source", "evidence_cards.json"),
    ("citation", "evidence_cards.json"), ("trace", "evidence_cards.json"), ("map", "evidence_cards.json"),
    ("answer", "answers.md"), ("question", "answers.md"), ("finding", "answers.md"), ("claim", "answers.md"),
    ("conflict", "answers.md"), ("report", "report.md"), ("summary", "report.md"),
    ("deliverable", "report.md"), ("documentation", "report.md"), ("readme", "report.md"),
    ("change", "run_notes.json"), ("log", "run_notes.json"), ("run", "run_notes.json"), ("status", "run_notes.json"),
    ("result", "result.json"), ("case_id", "result.json"),
]


def esc(x):
    return str(x if x is not None else "").replace("|", "\\|").replace("\n", " ")


def md_table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    out += ["| " + " | ".join(esc(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    args = ap.parse_args()
    work, outdir = Path(args.work), Path(args.output)
    outdir.mkdir(parents=True, exist_ok=True)
    manifest = discover_input(args.input)
    case_id = manifest["case_id"]
    contract = manifest["output_contract"]
    ts = now_iso()

    wo = read_json(work / "workorder_summary.json", default={}) or {}
    corpus = read_json(work / "corpus.json", default={}) or {}
    matrix = read_json(work / "matrix.json", default={}) or {}
    comp = read_json(work / "comparability.json", default={}) or {}
    synth = read_json(work / "synthesis.json", default={}) or {}
    validation = read_json(work / "validation.json", default={"ok": False, "errors": ["validation.json missing"]})
    overview = read_json(work / "overview.json", default={}) or {}
    answers_doc = read_json(work / "answers.json", default={}) or {}
    answers = answers_doc.get("answers") or []

    docs = corpus.get("documents", [])
    fields_meta = wo.get("fields", [])
    fields = [f["name"] for f in fields_meta]
    dims = wo.get("dimensions", [])
    rows = matrix.get("rows", [])
    counts = matrix.get("counts", {})
    reported_docs = matrix.get("reported_documents", [])

    # ---- status ----
    if not docs or not any(d.get("paragraphs") for d in docs):
        status = "failed"
        reason = "no readable documents"
    elif overview.get("status") in ("partial", "insufficient_evidence"):
        status = overview["status"]
        reason = "declared in overview.json (limitations/incomplete coverage)"
    elif validation.get("ok") and len(reported_docs) >= 2:
        status = "ok"
        reason = ("common-field matrix validated; comparability gates recomputed; synthesis restricted to "
                  "comparable groups")
    else:
        status = "partial"
        reason = "validation errors or fewer than 2 documents with reported cells"
    if overview.get("status") == "ok" and not (validation.get("ok") and len(reported_docs) >= 2):
        status = "partial"

    # ---- comparison_matrix outputs ----
    matrix_out = {
        "case_id": case_id, "generated_at": ts, "status": status,
        "document_ids": matrix.get("document_ids", [d["source_document_id"] for d in docs]),
        "fields": fields_meta, "dimensions": dims,
        "interpretation": "One cell per (source_document_id, field). status: reported | not_reported | unclear | "
                          "not_applicable. Every reported/unclear cell carries paragraph_id + verbatim quote; "
                          "missing/unreported values are never 0.",
        "rows": rows,
        "counts": counts,
        "reported_documents": reported_docs,
    }
    write_json(outdir / "comparison_matrix.json", matrix_out)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["source_document_id"] + fields)
    for d in docs:
        did = d["source_document_id"]
        line = [did]
        for f in fields:
            r = next((x for x in rows if x["source_document_id"] == did and x["field"] == f), None)
            if not r:
                line.append("")
            elif r.get("status") == "reported":
                line.append(f"{r.get('value')}" + (f" {r.get('unit')}" if r.get("unit") else ""))
            else:
                line.append(f"<{r.get('status')}>")
        w.writerow(line)
    (outdir / "comparison_matrix.csv").write_text(buf.getvalue(), encoding="utf-8")

    md = ["# 共同字段比较矩阵（Common-field comparison matrix）", ""]
    md.append(f"- case_id: `{case_id}`")
    md.append(f"- documents: {len(docs)} | fields: {len(fields)} | cells: {len(rows)}")
    md.append(f"- status counts: {counts}")
    md.append("")
    md.append("单元格格式：`值 单位`；`<not_reported>`/`<unclear>`/`<not_applicable>` 为状态；每个 reported 单元格的来源见 "
              "`comparison_matrix.json` 的 `paragraph_id` 与 `quote`。")
    md.append("")
    md.append(md_table(["field"] + [d["source_document_id"] for d in docs],
                       [[f] + [next((f"{r.get('value')}" + (f" {r.get('unit')}" if r.get("unit") else "")
                                     if r.get("status") == "reported" else f"<{r.get('status')}>")
                                    for r in rows if r["source_document_id"] == d["source_document_id"] and r["field"] == f)
                              for d in docs] for f in fields]))
    md.append("")
    md.append("## 字段定义")
    md.append("")
    for f in fields_meta:
        md.append(f"- **{f['name']}**: {f.get('description') or '（workorder 未给定义）'}")
    md.append("")
    (outdir / "comparison_matrix.md").write_text("\n".join(md), encoding="utf-8")

    # ---- comparability & synthesis ----
    write_json(outdir / "comparability.json", comp)
    write_json(outdir / "synthesis.json", synth)

    # ---- evidence cards ----
    cards = []
    for d in docs:
        did = d["source_document_id"]
        doc_cards = []
        for r in rows:
            if r["source_document_id"] != did or r.get("status") not in ("reported", "unclear"):
                continue
            doc_cards.append({
                "source_document_id": did, "field": r["field"], "status": r["status"],
                "value": r.get("value"), "unit": r.get("unit"),
                "paragraph_id": r.get("paragraph_id"), "anchor": r.get("anchor"), "quote": r.get("quote"),
            })
        cards.append({"source_document_id": did, "file": d.get("file"), "title": d.get("title"),
                      "paragraph_count": len(d.get("paragraphs", [])), "cards": doc_cards})
    write_json(outdir / "evidence_cards.json", {
        "case_id": case_id, "generated_at": ts, "status": status,
        "note": "each card is (source_document_id, field, paragraph_id, verbatim quote); cards are the unit of "
                "verification for the matrix",
        "documents": cards,
        "answers": answers,
    })

    # ---- answers.md ----
    al = ["# 问题回答与证据（Answers with evidence）", ""]
    if answers:
        for i, a in enumerate(answers, 1):
            aid = a.get("id") or a.get("question") or f"A{i}"
            al.append(f"## {aid}")
            al.append("")
            if a.get("question"):
                al.append(f"- 问题：{a.get('question')}")
            al.append(f"- 回答：{a.get('answer') or a.get('text') or ''}")
            for ev in (a.get("evidence") or []):
                if isinstance(ev, dict):
                    ref = f"{ev.get('source_document_id') or ev.get('doc_id')}#{ev.get('paragraph_id') or ev.get('pid')}"
                    q = ev.get("quote") or ""
                    al.append(f"- 证据：`{ref}`" + (f" — “{q}”" if q else ""))
                else:
                    al.append(f"- 证据：`{ev}`")
            if a.get("note"):
                al.append(f"- 说明：{a['note']}")
            al.append("")
    else:
        al.append(wo.get("_answers_note") or "_未单独写 answers.json；比较结论见 report.md 的可比性与整合部分。_")
    (outdir / "answers.md").write_text("\n".join(al), encoding="utf-8")

    # ---- report.md ----
    R = []
    R.append("# 多文档比较与整合报告")
    R.append("")
    R.append(f"- **case_id**: `{case_id}`")
    R.append(f"- **status**: `{status}` — {reason}")
    R.append(f"- **generated_at**: {ts}")
    R.append(f"- **documents**: {len(docs)} | **fields**: {len(fields)} | **cells**: {len(rows)} | "
             f"**documents with reported cells**: {len(reported_docs)}")
    R.append(f"- **comparability dimensions**: {dims}")
    R.append("")
    if overview.get("summary"):
        R.append("## 摘要")
        R.append("")
        R.append(str(overview["summary"]))
        R.append("")
    R.append("## 语料清单")
    R.append("")
    R.append(md_table(["source_document_id", "file", "title", "paragraphs", "status"], [
        [d["source_document_id"], d.get("file"), d.get("title", ""), len(d.get("paragraphs", [])), d.get("status")] for d in docs]))
    R.append("")
    R.append("## 共同字段矩阵")
    R.append("")
    R.append(md_table(["field"] + [d["source_document_id"] for d in docs],
                      [[f] + [next((f"{r.get('value')}" + (f" {r.get('unit')}" if r.get("unit") else "")
                                    if r.get("status") == "reported" else f"<{r.get('status')}>")
                                   for r in rows if r["source_document_id"] == d["source_document_id"] and r["field"] == f)
                             for d in docs] for f in fields]))
    R.append("")
    R.append("每个 reported 单元格的段落定位与逐字引文见 `comparison_matrix.json`（`anchor`/`quote`）"
             "与 `evidence_cards.json`。")
    R.append("")
    R.append("## 可比性判定（先判定，后整合）")
    R.append("")
    R.append("| source_document_id | " + " | ".join(dims) + " | poolable | group |")
    R.append("|" + "|".join(["---"] * (len(dims) + 3)) + "|")
    for d in comp.get("documents", []):
        g = d.get("gates", {})
        R.append("| " + " | ".join([d["source_document_id"]] +
                                     [f"{g.get(x, {}).get('value')}" if g.get(x, {}).get("status") == "reported"
                                      else f"<{g.get(x, {}).get('status', 'missing')}>" for x in dims] +
                                     ["yes" if d.get("poolable") else "no", str(d.get("comparable_group") or "-")]) + " |")
    R.append("")
    R.append("两两判定：")
    R.append("")
    if comp.get("pairs"):
        R.append(md_table(["pair", "verdict", "differing dimensions", "unreported dimensions"],
                          [[f"{p['a']} vs {p['b']}", p["verdict"],
                            "; ".join(f"{x['dimension']}: {x.get('a')} ≠ {x.get('b')}" for x in p.get("differing_dimensions", [])),
                            ", ".join(x["dimension"] for x in p.get("unreported_dimensions", []))]
                           for p in comp["pairs"]]))
    else:
        R.append("_无法计算两两判定。_")
    R.append("")
    R.append("## 可比组与定量整合")
    R.append("")
    if synth.get("groups"):
        for g in synth["groups"]:
            R.append(f"### {g.get('group_id')}：{', '.join(g.get('documents', []))}")
            R.append("")
            R.append(f"- 相同门控：{g.get('signature')}")
            if g.get("numeric_fields"):
                for fname, st in g["numeric_fields"].items():
                    if st.get("pooled"):
                        R.append(f"- 数值字段 `{fname}`：n={st['n']}，min={st['min']}，max={st['max']}，"
                                 f"mean={st['mean']:.6g}，SD(pop)={st['std_population']:.6g} {st.get('unit') or ''}")
                        for v in st["values"]:
                            R.append(f"  - {v['source_document_id']}: {v['value']} {v.get('unit') or ''} ({v.get('anchor')})")
                    else:
                        R.append(f"- 数值字段 `{fname}` 不合并：{st.get('reason')}；values={[ (v['source_document_id'], v['value'], v.get('unit')) for v in st.get('values', [])]}")
            for fname, items in (g.get("text_fields_side_by_side") or {}).items():
                R.append(f"- `{fname}`（并列，不合并）：" + "；".join(f"{i['source_document_id']}: {i.get('value')}" for i in items))
            R.append("")
    else:
        R.append("_没有满足全部门控的可比组，因此不做任何定量合并。_")
        R.append("")
    R.append("## 不可比与未报告（保留，不合并）")
    R.append("")
    if synth.get("excluded"):
        for ex in synth["excluded"]:
            R.append(f"- 文档 {ex['documents']}：{ex['reason']}；"
                     + (f"差异={ex.get('difference_reasons')}" if ex.get("difference_reasons") else "")
                     + (f"；未报告门控={ex.get('unreported_gates')}" if ex.get("unreported_gates") else ""))
    else:
        R.append("_无排除项。_")
    R.append("")
    R.append("两两不可比原因：")
    R.append("")
    for p in synth.get("pairwise_noncomparable", []):
        R.append(f"- {p['a']} vs {p['b']}：差异={p.get('differing_dimensions')}；未报告={p.get('unreported_dimensions')}")
    R.append("")
    if answers:
        R.append("## 问题回答")
        R.append("")
        for a in answers:
            aid = a.get("id") or a.get("question") or "?"
            R.append(f"- **{aid}**：{a.get('answer') or a.get('text') or ''}")
            for ev in (a.get("evidence") or []):
                if isinstance(ev, dict):
                    R.append(f"  - 证据 `{ev.get('source_document_id') or ev.get('doc_id')}#{ev.get('paragraph_id') or ev.get('pid')}`"
                             + (f" — “{ev.get('quote')}”" if ev.get("quote") else ""))
                else:
                    R.append(f"  - 证据 `{ev}`")
        R.append("")
    R.append("## 缺口、未报告与限制")
    R.append("")
    for d in corpus.get("documents", []):
        if d.get("status") != "ok":
            R.append(f"- 文档 {d['source_document_id']}（{d.get('file')}）状态：{d.get('status')}")
    for lim in (overview.get("limitations") or []):
        R.append(f"- 限制：{lim}")
    for miss in (wo.get("_missing") or []):
        R.append(f"- 缺失：{miss}")
    if counts.get("missing"):
        R.append(f"- 未填单元格：{counts['missing']}（见 matrix errors）")
    for wmsg in (validation.get("warnings") or []):
        R.append(f"- 校验警告：{wmsg}")
    R.append("")
    R.append("## 可复核路径")
    R.append("")
    R.append("- 每个单元格：`comparison_matrix.json` → `rows[].anchor` = `source_document_id#paragraph_id`，"
             "`quote` 为该段逐字片段；`corpus.txt` 中 `[source_document_id#paragraph_id]` 可定位原文。")
    R.append("- 可比性：`comparability.json` 的 `documents`/`pairs`/`comparable_groups`；规则：所有门控都已报告且"
             "归一化后相同才可比；未报告门控不合并；不同门控不合并。")
    R.append("- 整合：`synthesis.json` 只含可比组内的统计；`excluded` 列出被排除文档及原因。")
    R.append("- 重跑：`python3 scripts/build_matrix.py --work $W` → `check_comparability.py` → `validate_outputs.py` → `assemble_outputs.py`。")
    R.append("")
    (outdir / "report.md").write_text("\n".join(R), encoding="utf-8")

    # ---- run notes ----
    write_json(outdir / "run_notes.json", {
        "case_id": case_id, "generated_at": ts, "status": status, "status_reason": reason,
        "validation_ok": bool(validation.get("ok")), "validation_errors": validation.get("errors", []),
        "validation_warnings": validation.get("warnings", []),
        "counts": validation.get("counts", {}),
        "files": ["comparison_matrix.json", "comparison_matrix.csv", "comparison_matrix.md", "comparability.json",
                  "synthesis.json", "evidence_cards.json", "answers.md", "report.md", "run_notes.json", "result.json"],
        "run": {"budget": "64 model requests / 900 s / 16384 tokens per response",
                "transport": "official DeepSeek Harness; skill installed at /skills/weekly-skill"},
    })

    # ---- contract mapping ----
    cmap = map_contract(contract, CONTRACT_RULES, {})
    available = {"comparison_matrix.json", "comparison_matrix.csv", "comparison_matrix.md", "comparability.json",
                 "synthesis.json", "evidence_cards.json", "answers.md", "report.md", "run_notes.json", "result.json"}
    for field, fname in list(cmap.items()):
        if fname not in available:
            content = "\n".join([
                f"# {field}", "",
                f"- case_id: `{case_id}`", f"- status: `{status}` — {reason}", f"- generated_at: {ts}", "",
                "Substantive deliverables:", "- comparison_matrix.json / .csv / .md — common-field matrix with quotes",
                "- comparability.json — gate values, pairwise verdicts, comparable groups",
                "- synthesis.json — pooled statistics only inside comparable groups; excluded list",
                "- evidence_cards.json / answers.md / report.md — evidence cards, answers, narrative report", "",
                f"- documents: {len(docs)}, fields: {len(fields)}, cells: {len(rows)}, reported docs: {reported_docs}",
                ""])
            (outdir / fname).write_text(content, encoding="utf-8")
            available.add(fname)

    result = {
        "case_id": case_id, "status": status, "status_reason": reason, "generated_at": ts,
        "summary": overview.get("summary") or (
            f"{len(docs)} documents x {len(fields)} fields matrix; comparability gates {dims}; "
            f"{len(comp.get('comparable_groups', []))} comparable group(s); pooled docs "
            f"{synth.get('pooled_documents', [])}"),
        "output_contract": {k: cmap[k] for k in cmap},
        "outputs": {k: cmap[k] for k in cmap},
        "files": sorted(available),
        "documents": [{"source_document_id": d["source_document_id"], "file": d.get("file"), "title": d.get("title", ""),
                       "paragraphs": len(d.get("paragraphs", [])), "status": d.get("status")} for d in docs],
        "fields": fields,
        "dimensions": dims,
        "matrix_counts": {"documents": len(docs), "fields": len(fields), "cells": len(rows),
                          "cell_status": counts, "reported_documents": reported_docs},
        "comparability_summary": {"comparable_groups": comp.get("comparable_groups", []),
                                  "counts": comp.get("counts", {})},
        "synthesis_summary": {"groups": len(synth.get("groups", [])),
                              "pooled_documents": synth.get("pooled_documents", []),
                              "excluded": synth.get("excluded", [])},
        "answers": answers,
        "limitations": overview.get("limitations") or [],
        "missing_documents": corpus.get("missing_documents", []),
        "sources": [d.get("file") for d in docs],
        "validation": {"ok": bool(validation.get("ok")), "errors": validation.get("errors", []),
                       "warnings": validation.get("warnings", [])},
        "run_notes": "run_notes.json",
    }
    for field, fname in cmap.items():
        fl = field.lower()
        if fl == "case_id":
            result["case_id"] = case_id
            result[field] = case_id
        elif fl in ("status", "summary", "generated_at"):
            result.setdefault(field, result.get(fl, ""))
        else:
            result[field] = fname
    write_json(outdir / "result.json", result)

    # ---- gate ----
    gate_errors = []
    if not validation.get("ok"):
        gate_errors.extend(validation.get("errors", []) or ["validation did not pass"])
    for field, fname in cmap.items():
        p = outdir / fname
        if not p.exists() or p.stat().st_size == 0:
            gate_errors.append(f"contract output missing/empty: {field} -> {fname}")
    bad_ext = [p.name for p in outdir.iterdir() if p.is_file() and p.suffix.lower() in
               (".png", ".jpg", ".jpeg", ".pdf", ".docx", ".xlsx", ".pptx", ".gif", ".zip", ".pyc")]
    if bad_ext:
        gate_errors.append("binary files in outputs: " + ", ".join(bad_ext))
    print(f"STATUS: {status} ({reason})")
    print("FILES:", ", ".join(sorted(p.name for p in outdir.iterdir() if p.is_file())))
    print(f"CONTRACT: {cmap or '(none; defaults written)'}")
    if gate_errors:
        for e in gate_errors[:20]:
            print("GATE_ERROR:", e)
        print(f"RESULT: FAIL ({len(gate_errors)} gate errors)")
        return 1
    print("RESULT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
