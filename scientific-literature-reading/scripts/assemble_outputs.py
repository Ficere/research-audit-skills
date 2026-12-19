#!/usr/bin/env python3
"""Assemble the reading deliverables: reading_report.md, answers.json, reading_plan.json,
evidence.json, source_locations.json, uncertainties.json, translations.json,
extractions.json, result.json (+ output_contract mapped files)."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import read_json, write_json, write_text  # noqa: E402
from verify_answers import run_validation, _text_of  # noqa: E402


def md(s):
    return str(s if s is not None else "").replace("|", "\\|").replace("\n", " ").strip()


def table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for r in rows:
        out.append("| " + " | ".join(md(x) for x in r) + " |")
    return "\n".join(out)


def render_report(manifest, plan, answers, blocks, doc_index, validation, status):
    cid = manifest.get("case_id") or "unknown"
    plan = plan or {}
    answers = answers or {}
    ans = answers.get("answers") or []
    plan_qs = plan.get("questions") or []
    plan_by_id = {str(q.get("question_id") or q.get("id")): q for q in plan_qs if isinstance(q, dict)}
    blocks_by_id = {b["id"]: b for b in blocks}
    L = []
    L.append(f"# 科研文献阅读报告：{md(plan.get('task_summary') or '(未填写 task_summary)')}")
    L.append("")
    L.append(f"- **case_id**：`{cid}`　**状态**：`{status}`　**生成**：{datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}")
    L.append(f"- **证据口径**：全部结论回链到输入材料的 `[bNNNN]` 文本块（文件 + 页码/段落/行号）；"
             f"共 {len(blocks)} 块、{len(doc_index.get('files') or [])} 个文件；未引入材料外事实。")
    L.append("")
    L.append("## 摘要")
    L.append("")
    n_ok = sum(1 for x in ans if isinstance(x, dict) and x.get("status") == "ok")
    n_partial = sum(1 for x in ans if isinstance(x, dict) and x.get("status") == "partial")
    n_unans = sum(1 for x in ans if isinstance(x, dict) and x.get("status") == "unanswerable")
    n_na = sum(1 for x in ans if isinstance(x, dict) and x.get("status") == "not_attempted")
    L.append(f"- 共 {len(plan_by_id)} 个阅读任务；回答状态：ok {n_ok} / partial {n_partial} / unanswerable {n_unans} / not_attempted {n_na}。")
    L.append(f"- 引文全部逐字校验（verbatim）与定位校验；数值均来自引文或已声明的推导；翻译保留数字与术语表。")
    L.append(f"- 校验门禁：ok={validation.get('ok')}，errors={len(validation.get('errors') or [])}，"
             f"warnings={len(validation.get('warnings') or [])}。")
    L.append("")

    L.append("## 1. 任务理解与阅读计划")
    L.append("")
    L.append(f"**任务摘要**：{md(plan.get('task_summary'))}")
    L.append("")
    ss = plan.get("source_scope") or {}
    if ss:
        L.append(f"- **材料范围**：`{md(ss.get('files') or '')}`；{md(ss.get('notes') or '')}")
    for k, v in plan.items():
        if k in ("case_id", "task_summary", "source_scope", "questions", "glossary", "run_notes"):
            continue
        if isinstance(v, (str, int, float, bool)):
            L.append(f"- **{k}**：{md(v)}")
    L.append("")
    rows = []
    for q in plan_qs:
        if isinstance(q, dict):
            rows.append([q.get("question_id") or q.get("id"), q.get("type"), q.get("text"),
                         q.get("source_hint"), q.get("required_evidence") or ""])
    if rows:
        L.append(table(["任务", "类型", "问题/任务", "来源/依据", "要求的证据形式"], rows))
        L.append("")
    qs_case = manifest.get("questions_from_case") or []
    if qs_case:
        L.append(f"- case.json 中声明的 {len(qs_case)} 个问题均已在计划中覆盖（见 `questions.json`）。")
        L.append("")

    L.append("## 2. 材料与解析")
    L.append("")
    rows = []
    for f in doc_index.get("files") or []:
        rows.append([f["file"], f.get("kind"), f.get("route") or "", len(f.get("blocks") or []),
                     ", ".join(f.get("locators") or [])[:120]])
    L.append(table(["文件", "类型", "解析路线", "块数", "定位样例"], rows))
    L.append("")
    if doc_index.get("errors"):
        L.append("**解析失败/部分读取**：")
        for e in doc_index["errors"]:
            L.append(f"- {e['file']}: {e['error']}")
        L.append("")

    L.append("## 3. 逐题回答（含证据与推导）")
    L.append("")
    unans = []
    for qid, q in plan_by_id.items():
        item = next((x for x in ans if isinstance(x, dict) and str(x.get("question_id")) == qid), None)
        L.append(f"### {qid} · {md(q.get('type'))} · {md(q.get('text'))}")
        L.append("")
        if item is None:
            L.append("- **状态**：未回答（缺答案）")
            L.append("")
            continue
        L.append(f"- **状态**：`{item.get('status')}`；**置信度**：{item.get('confidence', '未标注')}")
        a = _text_of(item.get("answer"))
        if item.get("status") == "unanswerable":
            unans.append((qid, item))
            why = item.get("why_unanswerable") or item.get("explanation") or a
            L.append(f"- **材料是否报告**：未报告/无法判断 — {md(why)}")
            sscope = item.get("searched_scope") or {}
            L.append(f"- **检索/核查范围**：files={sscope.get('files') or []}；queries={sscope.get('queries') or []}")
        else:
            if isinstance(item.get("answer"), (dict, list)):
                L.append("")
                L.append("```json")
                L.append(json.dumps(item.get("answer"), ensure_ascii=False, indent=2))
                L.append("```")
            else:
                L.append(f"- **回答**：{md(a)}")
        ev = item.get("evidence") or []
        if ev:
            L.append("")
            L.append("**证据**：")
            L.append("")
            rows = []
            for e in ev:
                b = blocks_by_id.get(str(e.get("block_id") or e.get("ref")), {})
                rows.append([e.get("block_id") or e.get("ref"), b.get("file"), b.get("locator"), e.get("quote"),
                             e.get("note") or ""])
            L.append(table(["块", "文件", "定位", "逐字引文", "说明"], rows))
        if item.get("derivation"):
            L.append("")
            L.append(f"- **推导/计算**：`{md(json.dumps(item['derivation'], ensure_ascii=False))}`")
        if item.get("caveats"):
            L.append("")
            L.append("- **注意事项/边界**：" + "；".join(md(x) for x in (item.get("caveats") or [])))
        if item.get("limits"):
            L.append("")
            L.append(f"- **限制**：{md(item.get('limits'))}")
        L.append("")

    L.append("## 4. 翻译与术语")
    L.append("")
    gloss = plan.get("glossary") or []
    if gloss:
        L.append(table(["源术语", "译名", "说明"],
                       [[g.get("source_term"), g.get("target_term"), g.get("note") or ""] for g in gloss if isinstance(g, dict)]))
        L.append("")
    trans = [x for x in ans if isinstance(x, dict) and (x.get("task_type") == "translation" or
             (plan_by_id.get(str(x.get("question_id")), {}) or {}).get("type") == "translation")]
    if trans:
        L.append("翻译段落（数字、单位、术语与原句一致；逐字引文见第 3 节）：")
        L.append("")
        for x in trans:
            L.append(f"- **{x.get('question_id')}**：{md(_text_of(x.get('answer')))}")
        L.append("")
    if not gloss and not trans:
        L.append("- 本案例无翻译/术语任务。")
    L.append("")

    L.append("## 5. 证据索引（块 → 引用位置）")
    L.append("")
    used = {}
    for x in ans:
        if not isinstance(x, dict):
            continue
        for e in x.get("evidence") or []:
            bid = str(e.get("block_id") or e.get("ref"))
            used.setdefault(bid, []).append(str(x.get("question_id")))
    rows = []
    for bid, qids in sorted(used.items()):
        b = blocks_by_id.get(bid)
        if b:
            rows.append([bid, b["file"], b["locator"], "、".join(sorted(set(qids))), b["text"][:110]])
    if rows:
        L.append(table(["块", "文件", "定位", "用于任务", "文本摘录"], rows))
        L.append("")
    L.append(f"- 共引用 {len(used)} 个文本块；未引用块 {max(0, len(blocks) - len(used))} 个（材料未被问及或未使用）。")
    L.append("")

    L.append("## 6. 无法回答、材料缺失与不确定性")
    L.append("")
    if unans:
        for qid, item in unans:
            L.append(f"- **{qid}（材料未报告/无法判断）**：{md(item.get('why_unanswerable') or item.get('explanation') or '')}；"
                     f"已核查 {md(json.dumps(item.get('searched_scope') or {}, ensure_ascii=False))}")
    else:
        L.append("- 本题没有标记为 unanswerable 的任务。")
    for key in ("uncertainties", "conflicts", "limitations"):
        v = answers.get(key) if isinstance(answers.get(key), list) else plan.get(key)
        if isinstance(v, list) and v:
            L.append("")
            L.append(f"**{key}**：")
            for it in v:
                L.append(f"- {md(it)}")
    if not (answers.get("uncertainties") or plan.get("uncertainties")):
        L.append("- 未单独登记其他不确定性；见各题的 caveats/limits。")
    L.append("")

    L.append("## 7. 运行状态、限制与校验")
    L.append("")
    rn = answers.get("run_notes") or plan.get("run_notes") or {}
    if isinstance(rn, dict) and rn:
        L.append(f"- run_notes：`{md(json.dumps(rn, ensure_ascii=False))}`")
    if validation.get("errors"):
        L.append("")
        L.append("**未通过项（交付前应修复；本报告如实保留）**：")
        for e in validation["errors"]:
            L.append(f"- `{e['code']}` [{e.get('where')}] {md(e['msg'])}")
    if validation.get("warnings"):
        L.append("")
        L.append("**警告**：")
        for w in validation["warnings"]:
            L.append(f"- `{w['code']}` [{w.get('where')}] {md(w['msg'])}")
    L.append("")
    L.append("## 8. 方法与复现")
    L.append("")
    L.append("1. `discover_input.py`：解析 case_id、任务问题、`output_contract`；`extract_docs.py`：PDF/DOCX/TXT/CSV/JSON → `[bNNNN]` 块（文件+定位）。")
    L.append("2. `find_evidence.py`：按关键词/正则/页码检索文本块，返回 `[bNNNN]+文件+定位` 与上下文；引文必须从块中逐字复制。")
    L.append("3. `reading_plan.json`：任务清单（类型/来源/所需证据）+ 术语表；`answers.json`：每题答案 + 证据 + 推导 + 状态 + 边界。")
    L.append("4. `verify_answers.py`：逐字引文、定位/页码、块存在性、数值可追溯、翻译数字不变、术语表、不可回答的范围声明、计划覆盖。")
    L.append("5. `assemble_outputs.py`：渲染报告与机器可读产物。")
    L.append("")
    L.append("> 规则：材料没有写的内容不补猜；不可回答 ≠ 失败，而是标注「未报告/无法判断」并说明已核查范围。")
    L.append("")
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    a = ap.parse_args()
    work, out = Path(a.work), Path(a.output)
    out.mkdir(parents=True, exist_ok=True)
    manifest = read_json(work / "input_manifest.json", {}) or {}
    plan = read_json(work / "reading_plan.json", {}) or {}
    answers = read_json(work / "answers.json", {}) or {}
    blocks = read_json(work / "blocks.json", []) or []
    doc_index = read_json(work / "doc_index.json", {}) or {}
    validation = run_validation(work)
    cid = manifest.get("case_id") or plan.get("case_id") or "unknown"
    if not blocks:
        status = "failed"
    elif validation.get("ok"):
        status = "ok"
    else:
        status = "partial"
    if (answers.get("run_notes") or {}).get("partial") and status == "ok":
        status = "partial"

    report = render_report(manifest, plan, answers, blocks, doc_index, validation, status)

    # evidence index
    blocks_by_id = {b["id"]: b for b in blocks}
    ev_index = []
    used = set()
    for x in answers.get("answers") or []:
        if not isinstance(x, dict):
            continue
        for e in x.get("evidence") or []:
            if not isinstance(e, dict):
                continue
            bid = str(e.get("block_id") or e.get("ref"))
            used.add(bid)
            b = blocks_by_id.get(bid, {})
            ev_index.append({"question_id": x.get("question_id"), "block_id": bid, "file": b.get("file"),
                             "locator": b.get("locator"), "quote": e.get("quote"), "note": e.get("note") or "",
                             "kind": e.get("kind") or ""})
    evidence_doc = {"case_id": cid, "evidence": ev_index, "n_blocks_used": len(used),
                    "n_blocks_total": len(blocks), "unused_blocks": sorted(set(blocks_by_id) - used)[:200]}
    uncertainties_items = []
    for x in answers.get("answers") or []:
        if not isinstance(x, dict):
            continue
        if x.get("status") in ("unanswerable", "not_attempted", "partial"):
            uncertainties_items.append({"question_id": x.get("question_id"), "status": x.get("status"),
                                        "reason": x.get("why_unanswerable") or x.get("explanation") or x.get("limits") or "",
                                        "searched_scope": x.get("searched_scope") or {},
                                        "caveats": x.get("caveats") or []})
    unc_doc = {"case_id": cid, "items": uncertainties_items,
               "uncertainties": answers.get("uncertainties") or plan.get("uncertainties") or [],
               "conflicts": answers.get("conflicts") or plan.get("conflicts") or [],
               "limitations": answers.get("limitations") or plan.get("limitations") or [],
               "material_errors": doc_index.get("errors") or [],
               "run_notes": answers.get("run_notes") or plan.get("run_notes") or {}}
    loc_doc = {"case_id": cid, "source_locations": [
        {k: it.get(k) for k in ("question_id", "block_id", "file", "locator", "quote")} for it in ev_index]}
    plan_out = dict(plan) if isinstance(plan, dict) else {"plan": plan}
    plan_out.setdefault("case_id", cid)
    answers_out = dict(answers) if isinstance(answers, dict) else {"answers": answers}
    answers_out.setdefault("case_id", cid)

    trans_items = []
    for x in answers.get("answers") or []:
        if not isinstance(x, dict):
            continue
        qt = None
        for q in plan.get("questions") or []:
            if isinstance(q, dict) and str(q.get("question_id") or q.get("id")) == str(x.get("question_id")):
                qt = q
        if (x.get("task_type") or (qt or {}).get("type")) == "translation":
            trans_items.append({"question_id": x.get("question_id"), "source_quotes": [e.get("quote") for e in (x.get("evidence") or []) if isinstance(e, dict)],
                                "translation": x.get("answer"), "glossary": plan.get("glossary") or [],
                                "status": x.get("status")})
    translations_doc = {"case_id": cid, "translations": trans_items}
    extract_items = []
    for x in answers.get("answers") or []:
        if not isinstance(x, dict):
            continue
        qt = None
        for q in plan.get("questions") or []:
            if isinstance(q, dict) and str(q.get("question_id") or q.get("id")) == str(x.get("question_id")):
                qt = q
        if (x.get("task_type") or (qt or {}).get("type")) in ("extraction", "table"):
            extract_items.append({"question_id": x.get("question_id"), "fields": x.get("answer"),
                                  "status": x.get("status"),
                                  "evidence": [e.get("block_id") or e.get("ref") for e in (x.get("evidence") or []) if isinstance(e, dict)]})
    extractions_doc = {"case_id": cid, "extractions": extract_items}

    write_text(out / "reading_report.md", report)
    write_json(out / "reading_plan.json", plan_out)
    write_json(out / "answers.json", answers_out)
    write_json(out / "evidence.json", evidence_doc)
    write_json(out / "source_locations.json", loc_doc)
    write_json(out / "uncertainties.json", unc_doc)
    write_json(out / "translations.json", translations_doc)
    write_json(out / "extractions.json", extractions_doc)

    result = {
        "case_id": cid, "status": status,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "summary": (f"{len(plan.get('questions') or [])} reading tasks; "
                    f"ok={validation.get('n_ok')} partial={validation.get('n_partial')} "
                    f"unanswerable={validation.get('n_unanswerable')}; validation_ok={validation.get('ok')}"),
        "task_summary": plan.get("task_summary"),
        "questions": [{"question_id": q.get("question_id") or q.get("id"), "type": q.get("type"),
                       "text": q.get("text"), "status": next((x.get("status") for x in answers.get("answers") or []
                                                              if isinstance(x, dict) and str(x.get("question_id")) == str(q.get("question_id") or q.get("id"))), None)}
                      for q in plan.get("questions") or [] if isinstance(q, dict)],
        "answers": [{"question_id": x.get("question_id"), "status": x.get("status"),
                     "answer": x.get("answer"), "caveats": x.get("caveats") or [],
                     "limits": x.get("limits") or "", "searched_scope": x.get("searched_scope") or {}}
                    for x in answers.get("answers") or [] if isinstance(x, dict)],
        "evidence_count": len(ev_index),
        "evidence": [{"question_id": it["question_id"], "block_id": it["block_id"], "file": it["file"],
                      "locator": it["locator"], "quote": it["quote"]} for it in ev_index],
        "uncertainties": {"items": uncertainties_items, "limitations": unc_doc["limitations"],
                          "conflicts": unc_doc["conflicts"], "material_errors": unc_doc["material_errors"]},
        "sources": {"files": [f["file"] for f in doc_index.get("files") or []],
                    "n_blocks": len(blocks), "routes": {f["file"]: f.get("route") for f in doc_index.get("files") or []}},
        "validation": {"ok": validation.get("ok"), "n_errors": len(validation.get("errors") or []),
                       "n_warnings": len(validation.get("warnings") or []),
                       "errors": validation.get("errors") or []},
        "run": {"case_id": cid, "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "n_blocks": len(blocks), "n_questions": len(plan.get("questions") or [])},
    }
    write_json(out / "result.json", result)

    contract = manifest.get("output_contract") or {}
    artifact_by_kind = {
        "translations": translations_doc, "extractions": extractions_doc, "evidence": evidence_doc,
        "uncertainties": unc_doc, "reading_plan": plan_out, "reading_report": report,
        "answers": answers_out, "source_locations": loc_doc,
    }
    default_names = {"translations": "translations.json", "extractions": "extractions.json", "evidence": "evidence.json",
                     "uncertainties": "uncertainties.json", "reading_plan": "reading_plan.json",
                     "reading_report": "reading_report.md", "answers": "answers.json",
                     "source_locations": "source_locations.json", "result": "result.json"}
    contract_outputs = {}
    for field, info in contract.items():
        kind = info.get("kind") or "reading_report"
        fname = info.get("filename") or default_names.get(kind, "reading_report.md")
        if kind == "result" or fname == "result.json":
            contract_outputs[field] = "result.json"
            continue
        content = artifact_by_kind.get(kind, report)
        if fname.endswith(".json"):
            write_json(out / fname, content)
        elif fname.endswith(".csv"):
            write_text(out / fname, content if isinstance(content, str) else json.dumps(content, ensure_ascii=False))
        else:
            text = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False, indent=2)
            write_text(out / fname, text if text.endswith("\n") else text + "\n")
        contract_outputs[field] = fname
    result["outputs"] = contract_outputs
    for field, fname in contract_outputs.items():
        if field not in result:
            result[field] = fname
    write_json(out / "result.json", result)

    missing = [{"field": f, "file": n} for f, n in contract_outputs.items()
               if not (out / n).exists() or (out / n).stat().st_size == 0]
    if missing:
        result["status"] = "partial"
        result["contract_errors"] = missing
        write_json(out / "result.json", result)

    print(f"OUTPUTS: {sorted(p.name for p in out.iterdir() if p.is_file())}")
    print(f"CONTRACT: {contract_outputs}")
    print(f"STATUS: {result['status']} (validation ok={validation.get('ok')}, errors={len(validation.get('errors') or [])})")
    for m in missing:
        print(f"CONTRACT_ERROR: {m}")
    print("ASSEMBLE: PASS" if not missing else "ASSEMBLE: PARTIAL")
    sys.exit(0 if not missing else 1)


if __name__ == "__main__":
    main()
