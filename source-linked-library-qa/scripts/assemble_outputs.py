#!/usr/bin/env python3
"""Assemble the source-linked QA deliverables: report + JSON files mapped to
output_contract."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from libqa import now_iso, read_json, sha256_file, write_json, write_text  # noqa: E402

HINTS = [
    ("report", "qa_report.md"), ("答案报告", "qa_report.md"),
    ("answer", "answers.json"), ("问答", "answers.json"),
    ("citation", "citations.json"), ("引用", "citations.json"),
    ("inventory", "inventory.json"), ("清单", "inventory.json"), ("目录", "inventory.json"),
    ("version", "version_graph.json"), ("版本", "version_graph.json"),
    ("duplicate", "duplicate_report.json"), ("重复", "duplicate_report.json"),
    ("search", "search_log.json"), ("检索", "search_log.json"),
    ("ops", "library_ops.json"), ("operation", "library_ops.json"), ("操作", "library_ops.json"),
    ("evidence", "evidence_map.json"), ("证据", "evidence_map.json"),
    ("result", "result.json"),
]


def contract_target(field, spec):
    if isinstance(spec, str):
        m = re.search(r"([A-Za-z0-9_\-]+\.(?:md|json|txt|csv|jsonl))", spec)
        if m:
            return m.group(1)
    if isinstance(spec, dict):
        for k in ("file", "path", "filename", "name"):
            if isinstance(spec.get(k), str) and re.search(r"\.(md|json|txt|csv|jsonl)$", spec[k]):
                return Path(spec[k]).name
    lf = field.lower()
    for kw, fn in HINTS:
        if kw in lf:
            return fn
    if re.search(r"\.(md|json|txt|csv|jsonl)$", field):
        return Path(field).name
    return field + ".json"


def md_table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for r in rows:
        out.append("| " + " | ".join("" if x is None else str(x).replace("|", "\\|").replace("\n", " ")
                                      for x in r) + " |")
    return "\n".join(out)


def j(v):
    if isinstance(v, (list, dict)):
        return json.dumps(v, ensure_ascii=False)
    return "" if v is None else str(v)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    a = ap.parse_args()
    root, work, out = Path(a.input), Path(a.work), Path(a.output)
    out.mkdir(parents=True, exist_ok=True)
    ans_doc = read_json(work / "answers.json", {}) or {}
    manifest = read_json(work / "input_manifest.json", {}) or {}
    inv = read_json(work / "library_inventory.json", {}) or {}
    vg = read_json(work / "version_graph.json", {}) or {}
    dup = read_json(work / "duplicate_report.json", {}) or {}
    ops = read_json(work / "library_ops.json", {}) or {}
    index = read_json(work / "index.json", {}) or {}
    search = read_json(work / "search_results.json", {}) or {}
    env = read_json(work / "env_snapshot.json", {}) or {}
    chunks_by_loc = {c["locator"]: c for c in index.get("chunks", [])}
    case_id = ans_doc.get("case_id") or manifest.get("case_id") or "unknown-case"
    answers = ans_doc.get("answers") or []
    qids = [str(q.get("question_id")) for q in manifest.get("questions", [])]
    by_status = {}
    for x in answers:
        by_status[x.get("status")] = by_status.get(x.get("status"), 0) + 1
    issues = inv.get("issues", [])
    if not answers:
        status = "failed"
    elif all(x.get("status") == "answered" for x in answers) and not any(
            i.get("issue") in ("unreadable_or_restricted", "extraction_error") for i in issues):
        status = "ok"
    else:
        status = "partial"

    # ---- citations flat list ----
    citations, evidence_map = [], []
    cnum = 0
    for ans in answers:
        qid = ans.get("question_id")
        q_claims = []
        for c in ans.get("claims") or []:
            cit_out = []
            for cit in c.get("citations") or []:
                cnum += 1
                ch = chunks_by_loc.get(cit.get("locator"), {})
                rec = {
                    "citation_id": f"CIT{cnum:03d}", "question_id": qid, "claim_id": c.get("claim_id"),
                    "doc_id": cit.get("doc_id") or ch.get("doc_id"),
                    "file": cit.get("file") or ch.get("file"), "version": cit.get("version") or ch.get("version"),
                    "version_status": ch.get("version_status"),
                    "locator": cit.get("locator"), "quote": cit.get("quote"),
                    "historical_context": bool(cit.get("historical_context")),
                    "verified_in_index": bool(ch), "chunk_id": ch.get("chunk_id"),
                }
                citations.append(rec)
                cit_out.append(rec)
            q_claims.append({"claim_id": c.get("claim_id"), "text": c.get("text"),
                             "support": c.get("support"), "citations": cit_out})
        evidence_map.append({"question_id": qid, "question": ans.get("question"),
                             "status": ans.get("status"), "claims": q_claims,
                             "missing": ans.get("missing") or [], "looked_for": ans.get("looked_for") or [],
                             "version_basis": ans.get("version_basis"), "conflict_notes": ans.get("conflict_notes")})
    write_json(out / "citations.json", {"case_id": case_id, "generated_at": now_iso(),
                                        "citations": citations, "total": len(citations)})
    write_json(out / "evidence_map.json", {"case_id": case_id, "generated_at": now_iso(),
                                            "questions": evidence_map})
    write_json(out / "answers.json", {"case_id": case_id, "generated_at": now_iso(),
                                       "answers": answers, "conflicts": ans_doc.get("conflicts") or [],
                                       "uncertainties": ans_doc.get("uncertainties") or [],
                                       "limitations": ans_doc.get("limitations") or []})
    write_json(out / "inventory.json", {
        "case_id": case_id, "generated_at": now_iso(),
        "documents": [{k: d.get(k) for k in ("doc_id", "path", "kind", "title", "logical_id", "version",
                                              "version_status", "status_source", "readable", "access_reason",
                                              "aliases", "supersedes", "superseded_by", "sha256",
                                              "bytes", "extraction", "duplicate_of")} for d in inv.get("docs", [])],
        "issues": issues, "alias_map": inv.get("alias_map"),
        "summary": inv.get("summary"),
    })
    write_json(out / "version_graph.json", vg)
    write_json(out / "duplicate_report.json", dup)
    write_json(out / "search_log.json", {"case_id": case_id, "generated_at": now_iso(),
                                          "queries": search.get("queries", []),
                                          "summary": search.get("summary")})
    write_json(out / "library_ops.json", ops)

    # ---- report ----
    L = [f"# 科研知识库问答报告（带来源引用与回链） — {case_id}", "",
         f"- 生成时间：{now_iso()}",
         f"- 状态：**{status}**（`ok`=所有问题 answered 且无不可读/提取失败；`partial`=有问题待定/不可读/缺失；`failed`=无回答）",
         f"- 问题数：{len(qids)}；回答状态：{json.dumps(by_status, ensure_ascii=False)}",
         f"- 引用总数：{len(citations)}；索引块：{len(chunks_by_loc)}；不可读/受限文件：{sum(1 for d in inv.get('docs', []) if not d.get('readable'))}", ""]
    L += ["## 1. 资料库清单与版本关系", "",
          md_table(["doc", "文件", "标题", "版本", "状态", "可读", "sha256(16)", "别名/重复"],
                   [[d.get("doc_id"), d.get("path"), d.get("title"), d.get("version"),
                     d.get("version_status"), "是" if d.get("readable") else "否",
                     (d.get("sha256") or "")[:16],
                     j(d.get("aliases") or []) + (" dup→" + str(d.get("duplicate_of")) if d.get("duplicate_of") else "")]
                    for d in inv.get("docs", [])]), ""]
    L += ["### 版本图（每个 logical group 的版本与当前候选）", "",
          md_table(["logical_id", "版本", "当前候选", "确认当前?"],
                   [[n.get("logical_id"), j([(v.get("path"), v.get("version"), v.get("version_status")) for v in n.get("versions", [])]),
                     j(n.get("current_candidates")), "是" if n.get("current_confirmed") else "否（推断/待核实）"]
                    for n in vg.get("nodes", [])]), ""]
    if vg.get("alias_map"):
        L += ["### 别名解析", "", md_table(["别名", "目标文件", "doc_ids", "目标状态"],
                                           [[k, j(v.get("targets")), j(v.get("doc_ids")), j(v.get("resolved_status"))]
                                            for k, v in vg["alias_map"].items()]), ""]
    if inv.get("version_notes"):
        L += ["### 行政版本备注（原文行定位）", "",
              md_table(["文件", "行", "内容"], [[n.get("file"), n.get("line"), n.get("text")]
                                               for n in inv["version_notes"][:40]]), ""]
    L += ["### 权限/不可读/提取问题", ""]
    if issues:
        L += [md_table(["文件", "问题", "原因"], [[i.get("path"), i.get("issue"), i.get("reason")] for i in issues]), ""]
    else:
        L += ["- 无不可读或提取失败文件。", ""]

    L += ["## 2. 检索记录", "",
          md_table(["问题", "查询", "当前版限定", "命中数", "Top-3 locator(version_status)"],
                   [[q.get("question_id"), q.get("query"), q.get("filters", {}).get("current_only"),
                     q.get("n_hits"), j([(h.get("locator"), h.get("version_status")) for h in q.get("hits", [])[:3]])]
                    for q in search.get("queries", [])]), ""]

    L += ["## 3. 逐题回答（每个论断带引用与原文）", ""]
    for ans in answers:
        L += [f"### {ans.get('question_id')} — {ans.get('question') or ''}", "",
              f"- 状态：**{ans.get('status')}**",
              f"- 回答：{ans.get('answer')}", ""]
        for c in ans.get("claims") or []:
            L.append(f"- 论断 `{c.get('claim_id')}`（{c.get('support')}）：{c.get('text')}")
            for cit in c.get("citations") or []:
                ch = chunks_by_loc.get(cit.get("locator"), {})
                L.append(f"  - 引用 `{cit.get('file')}` v`{cit.get('version')}` "
                         f"[{ch.get('version_status')}] `{cit.get('locator')}`"
                         f"{'（历史语境）' if cit.get('historical_context') else ''}：> {cit.get('quote')}")
        if ans.get("version_basis"):
            L.append(f"- 版本依据：{j(ans.get('version_basis'))}")
        if ans.get("conflict_notes"):
            L.append(f"- 版本冲突说明：{ans.get('conflict_notes')}")
        if ans.get("missing"):
            L.append(f"- 缺失/无法判断：{j(ans.get('missing'))}")
        if ans.get("looked_for"):
            L.append(f"- 已查/尝试：{j(ans.get('looked_for'))}")
        L.append("")

    L += ["## 4. 冲突与不确定性", ""]
    cf = ans_doc.get("conflicts") or []
    if cf:
        L += [md_table(["问题", "冲突", "处置", "引用/定位"],
                       [[c.get("question_id"), c.get("description"), c.get("resolution") or "—",
                         j(c.get("citations") or c.get("locators"))] for c in cf]), ""]
    else:
        L += ["- 未登记冲突。", ""]
    L += [f"- 不确定性：{x}" for x in ans_doc.get("uncertainties") or []]
    L += [f"- 限制：{x}" for x in ans_doc.get("limitations") or []]
    L += ["- 回答只使用 `/input` 资料库中可读、已索引的文件；不可读/受限文件不会被当作证据，只在缺失项中说明。",
          "- 版本判断以元数据与行政版本备注为准；仅文件名推断的版本状态在清单中标注，不作为唯一依据。", ""]

    L += ["## 5. 恢复与索引操作记录", ""]
    opsum = ops.get("summary") or {}
    L += [f"- 操作总数：{opsum.get('operations')}；按类型：{j(opsum.get('by_op'))}；按结果：{j(opsum.get('by_result'))}",
          f"- 恢复目录布局：`{j(ops.get('recovered_layout'))}`",
          f"- 别名文件：`{ops.get('recovered_root')}/aliases.json`", ""]
    L += [md_table(["op", "对象", "说明", "结果", "证据"],
                   [[o.get("op"), o.get("target"), o.get("detail"), o.get("result"), o.get("evidence")]
                    for o in ops.get("operations", [])[:80]]), ""]
    L += ["## 6. 复跑", "", "```bash",
          "python3 /skills/weekly-skill/scripts/probe_env.py --work /app/work --input /input",
          "python3 /skills/weekly-skill/scripts/discover_input.py --work /app/work --input /input",
          "python3 /skills/weekly-skill/scripts/inventory_library.py --work /app/work --input /input",
          "python3 /skills/weekly-skill/scripts/recover_library.py --work /app/work --input /input",
          "python3 /skills/weekly-skill/scripts/build_index.py --work /app/work --input /input",
          "python3 /skills/weekly-skill/scripts/search_library.py --work /app/work --input /input",
          "# 读 search_results.json / index.json → 写 work/answers.json",
          "python3 /skills/weekly-skill/scripts/verify_answers.py --work /app/work --input /input",
          "python3 /skills/weekly-skill/scripts/assemble_outputs.py --work /app/work --input /input --output /app/output",
          "```", "",
          "每条引用可按 `locator`（`文件#块号`/`文件#p页`）回到 `index.json` 中的原始块，按 `doc_id` 回到 "
          "`inventory.json` 与 `version_graph.json`，按问题回到 `search_log.json` 的检索记录。", ""]
    write_text(out / "qa_report.md", "\n".join(L))

    # ---- contract mapping + result ----
    contract_raw = manifest.get("output_contract_raw") or {}
    contract_fields = manifest.get("output_contract_fields") or []
    field_map = {}
    if isinstance(contract_raw, dict):
        for k, v in contract_raw.items():
            field_map[str(k)] = contract_target(str(k), v)
    elif isinstance(contract_raw, list):
        for item in contract_raw:
            if isinstance(item, str):
                field_map[item] = contract_target(item, item)
            elif isinstance(item, dict) and item.get("name"):
                field_map[str(item["name"])] = contract_target(str(item["name"]), item)
    elif isinstance(contract_raw, str):
        for tok in re.split(r"[,\s]+", contract_raw):
            if tok:
                field_map[tok] = contract_target(tok, tok)
    for f in contract_fields:
        field_map.setdefault(f, contract_target(f, None))
    available = {p.name for p in out.iterdir() if p.is_file()}
    contract_values = {}
    for field, target in field_map.items():
        if target in available:
            contract_values[field] = target
        elif (work / target).exists():
            write_text(out / target, (work / target).read_text(encoding="utf-8"))
            contract_values[field] = target
        else:
            contract_values[field] = None
    if "result" in field_map and contract_values.get("result") is None:
        contract_values["result"] = "result.json"
    result = {
        "case_id": case_id, "status": status, "generated_at": now_iso(),
        "summary": {
            "questions": len(qids), "answered": len(answers),
            "by_status": by_status, "citations": len(citations),
            "documents": len(inv.get("docs", [])),
            "logical_groups": len(vg.get("nodes", [])),
            "duplicate_groups": len(dup.get("duplicate_groups", [])),
            "aliases": len(vg.get("alias_map") or {}),
            "unreadable": [i.get("path") for i in issues if i.get("issue") == "unreadable_or_restricted"],
            "extraction_errors": [i.get("path") for i in issues if i.get("issue") == "extraction_error"],
            "conflicts": len(ans_doc.get("conflicts") or []),
            "index_chunks": len(index.get("chunks", [])),
        },
        "contract_fields": contract_values,
        "outputs": {p.name: {"bytes": p.stat().st_size, "sha256": sha256_file(p)}
                    for p in sorted(out.iterdir()) if p.is_file()},
        "answers": [{"question_id": x.get("question_id"), "status": x.get("status"),
                     "answer": x.get("answer"), "missing": x.get("missing") or []} for x in answers],
        "issues": issues,
        "limitations": ans_doc.get("limitations") or [],
        "uncertainties": ans_doc.get("uncertainties") or [],
        "environment": {k: env.get(k) for k in ("python", "extractors", "captured_at")},
    }
    write_json(out / "result.json", result)
    print("ASSEMBLE " + json.dumps({"case_id": case_id, "status": status,
                                    "files": sorted(p.name for p in out.iterdir() if p.is_file()),
                                    "contract_fields": contract_values, "summary": result["summary"]},
                                   ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
