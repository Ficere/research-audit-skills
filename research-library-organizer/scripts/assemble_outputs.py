#!/usr/bin/env python3
"""Assemble library-organization deliverables under <output>.

Writes result.json (case_id, status, all output_contract fields), manifest.json/csv,
duplicates.json, versions.json, relations.json, aliases.json, search_results.json,
recovery.json, index.json, journal.json (copied by apply), library_report.md, run_notes.json,
validation.json. The actual organized working copy remains at <output>/library.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from srclib import jdump, jload

DELIVERABLES = {
    "result.json": "机器可读主结果：case_id、status、分类/命名/去重/版本/查询/恢复/回滚要点与契约字段",
    "manifest.json": "最终清单：每个输入文件的原始路径、最终路径、sha256、分类、标签、元数据、版本关系、判定理由",
    "manifest.csv": "同一清单的 CSV 版本（便于表格/diff 复核）",
    "duplicates.json": "sha256 完全重复组、保留项与归档项",
    "versions.json": "同一工作的版本族：canonical 与归档版本、补充材料/勘误、管理笔记关系",
    "relations.json": "管理笔记/元数据声明的别名与版本关系（含原文 locator）",
    "aliases.json": "别名 → 文件 id 映射",
    "journal.json": "操作日志：每次移动的 original_path/final_path/sha256 与理由（可回滚）",
    "index.json": "可检索索引（最终路径 + 元数据 + 标签 + 版本族）",
    "search_results.json": "每个查询的意图、答案与匹配文件",
    "recovery.json": "不可读/加密/扫描/损坏文件的隔离、恢复字段与人工跟进项",
    "library_report.md": "人类可读报告：规则、映射表、重复/版本、查询、恢复、限制与回滚方法",
    "run_notes.json": "运行状态、警告、限制、环境",
    "validation.json": "硬门禁结果（覆盖/哈希/唯一/来源/可回滚/查询有效）",
}

CONTRACT_HINTS = [
    (("manifest", "files", "documents", "library", "classification", "tags", "naming", "metadata", "records",
      "catalog", "organized"), "manifest.json"),
    (("duplicate", "dedup", "重复"), "duplicates.json"),
    (("version", "preprint", "published", "版本"), "versions.json"),
    (("relation", "alias", "关系"), "relations.json"),
    (("journal", "rollback", "operation", "log", "move", "audit"), "journal.json"),
    (("search", "query", "queries", "question", "answer"), "search_results.json"),
    (("recover", "quarantine", "unreadable", "missing", "error", "failure"), "recovery.json"),
    (("index", "retriev"), "index.json"),
    (("report", "summary"), "library_report.md"),
    (("result", "output", "main", "deliverable", "file", "artifact"), "result.json"),
]


def choose_status(actual, contract):
    desc = str(contract.get("status", "")) if isinstance(contract, dict) else ""
    allowed = [t.strip() for t in desc.replace("|", " ").replace(",", " ").split()
               if t.strip() in {"answered", "ok", "success", "partial", "insufficient_evidence",
                                "input_error", "failed", "error"}]
    if actual == "ok":
        return next((c for c in ("answered", "ok", "success") if c in allowed), "ok")
    if actual == "partial":
        return "partial" if (not allowed or "partial" in allowed) else allowed[0]
    return next((c for c in ("insufficient_evidence", "input_error", "failed", "error") if c in allowed),
                "failed" if (not allowed or "failed" in allowed) else allowed[0])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    a = ap.parse_args()
    work, out = Path(a.work), Path(a.output)
    out.mkdir(parents=True, exist_ok=True)
    brief = jload(work / "brief.json", {}) or {}
    env = jload(work / "environment.json", {}) or {}
    plan = jload(work / "plan.json", {}) or {}
    apply_result = jload(work / "apply_result.json", {}) or {}
    manifest = (jload(work / "manifest.json", {}) or {}).get("records", [])
    records_payload = jload(work / "records.json", {}) or {}
    rec_by_id = {r["file_id"]: r for r in records_payload.get("records", [])}
    validation = jload(work / "validation.json", {}) or {"status": "NOT_RUN", "violations": [], "warnings": []}
    search = jload(work / "search_results.json", {}) or {"queries": []}
    index = jload(work / "index.json", {}) or {}
    aliases = plan.get("aliases", {})
    relations = plan.get("relations", [])
    dup_groups = plan.get("duplicate_groups", [])
    families = plan.get("version_families", [])
    journal_path = out / "library" / "_journal.json"
    if not journal_path.is_file():
        journal_path = work.parent / "library" / "_journal.json"
    journal = jload(journal_path, {}) if journal_path.is_file() else {}
    # recovery entries
    recovery = []
    for r in manifest:
        rec = rec_by_id.get(r["file_id"], {})
        if r.get("status") != "ok" or r.get("role_final") == "quarantined" or r.get("recovered_fields"):
            recovery.append({
                "file_id": r["file_id"], "original_path": r["original_path"], "final_path": r["final_path"],
                "status": r.get("status"), "status_note": rec.get("status_note", ""),
                "role_final": r.get("role_final"), "recovered_fields": r.get("recovered_fields", []),
                "action": ("quarantined; metadata recovered from explicit sources; manual OCR/re-export "
                           "recommended before returning to the main library" if r.get("role_final") == "quarantined"
                           else "metadata recovered from explicit sources"),
                "manual_follow_up": ("run OCR/render on the original file and re-run the pipeline" if r.get("status") in
                                     {"scanned_no_text", "unreadable"} else
                                     "decrypt/re-export the file or replace it" if r.get("status") == "encrypted" else
                                     "verify recovered metadata against the original" if r.get("recovered_fields") else ""),
            })
    # repairs actually performed
    repairs = []
    for r in manifest:
        if r["action"] == "move":
            repairs.append({"file_id": r["file_id"], "type": "rename/move", "from": r["original_path"],
                            "to": r["final_path"], "reason": r.get("reason")})
        if r.get("role_final") == "archived_duplicate":
            repairs.append({"file_id": r["file_id"], "type": "duplicate_archived", "from": r["original_path"],
                            "to": r["final_path"], "canonical": r.get("duplicate_of")})
        if r.get("role_final") == "archived_version":
            repairs.append({"file_id": r["file_id"], "type": "version_archived", "from": r["original_path"],
                            "to": r["final_path"], "family": r.get("family_id")})
        if r.get("naming_degraded"):
            repairs.append({"file_id": r["file_id"], "type": "name_degraded",
                            "missing_placeholders": r["naming_degraded"], "final_path": r["final_path"]})
        if r.get("inherited_from_parent"):
            repairs.append({"file_id": r["file_id"], "type": "metadata_inherited",
                            "from": r["inherited_from_parent"], "final_path": r["final_path"]})
    # status
    n_input = len([f for f in brief.get("files", [])])
    has_conflict = bool(rec_by_id and any(rec.get("field_conflicts") for rec in rec_by_id.values()))
    has_unmatched = bool((records_payload.get("unmatched_metadata") or []))
    if n_input == 0:
        actual = "failed"
    elif validation.get("status") == "PASS" and apply_result.get("n_hash_mismatch", 0) == 0 and \
            apply_result.get("n_final_exists", 0) == len(manifest):
        actual = "partial" if (apply_result.get("n_quarantined", 0) > 0 or has_conflict or has_unmatched) else "ok"
    else:
        actual = "partial"
    contract = brief.get("output_contract", {}) if isinstance(brief.get("output_contract"), dict) else {}
    status = choose_status(actual, contract)
    summary = {
        "n_files": len(manifest), "n_documents": apply_result.get("n_records", 0) - apply_result.get("n_admin", 0),
        "n_admin": apply_result.get("n_admin", 0),
        "n_archived_duplicates": apply_result.get("n_archived_duplicates", 0),
        "n_archived_versions": apply_result.get("n_archived_versions", 0),
        "n_supplements": sum(1 for r in manifest if r.get("role_final") == "supplement"),
        "n_quarantined": apply_result.get("n_quarantined", 0),
        "n_queries": search.get("n_queries", 0),
        "n_relations": len(relations), "n_aliases": len(aliases), "n_field_conflicts": len(records_payload.get("field_conflicts", [])),
        "library_dir": apply_result.get("library_dir"), "apply_mode": apply_result.get("mode"),
        "validation": validation.get("status"),
    }
    # write deliverables
    jdump(out / "manifest.json", {"n": len(manifest), "records": manifest,
                                  "rules": plan.get("rules", {}),
                                  "note": "Every record maps original_path -> final_path with sha256; final files "
                                          "live under library/; archives/quarantine are never deletions."})
    if (work / "manifest.csv").is_file():
        shutil.copyfile(work / "manifest.csv", out / "manifest.csv")
    jdump(out / "duplicates.json", {"n_groups": len(dup_groups), "groups": dup_groups,
                                    "archived": [{"file_id": r["file_id"], "original_path": r["original_path"],
                                                  "final_path": r["final_path"], "duplicate_of": r.get("duplicate_of"),
                                                  "sha256": r["sha256"]} for r in manifest
                                                 if r.get("role_final") == "archived_duplicate"],
                                    "policy": "same sha256 => exact duplicate; canonical kept; others archived under "
                                              "_archive/duplicates/<canonical_file_id>/; never deleted."})
    jdump(out / "versions.json", {"n_families": len(families), "families": families,
                                  "policy": "canonical priority published > accepted > revised > conference > "
                                            "preprint > thesis; other versions archived under _archive/versions/<family>; "
                                            "supplements/errata stay in their categories with a relation to the parent.",
                                  "quarantine": [{"file_id": r["file_id"], "status": r["status"],
                                                  "recovered_fields": r.get("recovered_fields", [])}
                                                 for r in manifest if r.get("role_final") == "quarantined"]})
    jdump(out / "relations.json", {"n": len(relations), "relations": relations})
    jdump(out / "aliases.json", {"n": len(aliases), "aliases": aliases})
    jdump(out / "index.json", index)
    jdump(out / "search_results.json", search)
    jdump(out / "recovery.json", {"n": len(recovery), "items": recovery, "repairs": repairs,
                                  "unmatched_metadata": records_payload.get("unmatched_metadata", []),
                                  "field_conflicts": records_payload.get("field_conflicts", []),
                                  "note": "Only explicit sidecar/admin metadata is used to recover unreadable files; "
                                          "no OCR result is invented. Quarantined files are kept, not deleted."})
    if journal:
        jdump(out / "journal.json", {"n_operations": journal.get("n_operations", len(journal.get("operations", []))),
                                     "operations": journal.get("operations", []),
                                     "rollback": journal.get("rollback", ""),
                                     "plan_hash": journal.get("plan_hash", "")})
    else:
        jdump(out / "journal.json", {"n_operations": 0, "operations": [],
                                     "note": "no journal available"})
    jdump(out / "validation.json", validation)
    files = sorted(p.name for p in out.iterdir() if p.is_file()) + (["library/"] if (out / "library").is_dir() else [])

    # report
    L = []
    L.append(f"# Library report — {brief.get('case_id')}")
    L.append("")
    L.append(f"- 生成时间（UTC）：{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}")
    L.append(f"- 状态：`{status}`；门禁：`{validation.get('status')}`（passed {validation.get('n_passed')}, "
             f"violations {len(validation.get('violations', []))}）")
    L.append(f"- 工作副本：`library/`（原 `/input` 只读；`apply_mode={apply_result.get('mode')}`）")
    L.append(f"- 命名模板：`{(plan.get('rules') or {}).get('naming_template')}`；"
             f"组织方式：`{(plan.get('rules') or {}).get('organize_by')}`；"
             f"分类词表：{', '.join((plan.get('rules') or {}).get('taxonomy') or [])}")
    L.append("")
    L.append("## 1. 计数")
    L.append("")
    L.append("| 项 | 数量 |")
    L.append("|---|---:|")
    for k in ("n_files", "n_documents", "n_admin", "n_archived_duplicates", "n_archived_versions",
              "n_supplements", "n_quarantined", "n_relations", "n_aliases", "n_queries", "n_field_conflicts"):
        L.append(f"| {k} | {summary.get(k)} |")
    L.append("")
    L.append("## 2. 分类 / 命名 / 归档映射")
    L.append("")
    L.append("| file_id | 类型 | 版本 | 角色 | 标签 | 原路径 → 最终路径 | 理由 |")
    L.append("|---|---|---|---|---|---|---|")
    for r in manifest:
        L.append(f"| {r['file_id']} | {r.get('doc_type') or '-'} | {r.get('version') or '-'} | "
                 f"{r.get('role_final')} | {', '.join(r.get('tags') or [])} | `{r['original_path']}` → "
                 f"`{r['final_path']}` | {str(r.get('reason') or '')[:100].replace('|', '/')} |")
    L.append("")
    L.append("## 3. 重复与版本")
    L.append("")
    if dup_groups:
        for g in dup_groups:
            L.append(f"- 重复组（sha256）：保留 `{g['canonical_file_id']}`；归档 `{', '.join(g['duplicates'])}`；来源 {g['evidence']}")
    else:
        L.append("- 无 sha256 完全重复。")
    if families:
        for f in families:
            L.append(f"- 版本族 {f['family_id']}：{f.get('title') or f.get('doi') or '?'}；canonical=`{f['canonical_file_id']}`；"
                     f"成员：" + "; ".join(f"{m['file_id']}({m['version']})" for m in f["members"])
                     + (f"；补充材料：{f.get('supplements')}" if f.get("supplements") else ""))
    else:
        L.append("- 无版本族。")
    L.append("")
    L.append("## 4. 查询与答案")
    L.append("")
    for q in search.get("queries", []):
        L.append(f"- **{q.get('query')}**（{q.get('intent')}）→ {q.get('answer')}")
    if not search.get("queries"):
        L.append("本次没有查询。")
    L.append("")
    L.append("## 5. 恢复 / 隔离 / 无法读取")
    L.append("")
    if recovery:
        for x in recovery:
            L.append(f"- {x['file_id']} `{x['final_path']}` status={x['status']}：{x['action']}；"
                     f"已恢复字段：{', '.join(x['recovered_fields']) or '无'}；人工跟进：{x['manual_follow_up'] or '无'}")
    else:
        L.append("没有不可读/隔离文件。")
    L.append("")
    L.append("## 6. 回滚")
    L.append("")
    L.append("- 每次移动都记在 `library/_journal.json` 与 `journal.json`（original_path、final_path、sha256、理由）。")
    L.append("- 回滚命令：`python3 scripts/rollback.py --library /app/output/library --output /app/output`")
    L.append("- 回滚按逆序把 final_path 移回 original_path 并校验 sha256；不删除文件；冲突目标保留并报告。")
    L.append("")
    L.append("## 7. 限制与需人工确认")
    L.append("")
    lims = [
        "分类/命名基于元数据与规则；无法读文本的扫描/加密 PDF 只按显式 sidecar/管理笔记归类并隔离，不做 OCR 伪造。",
        "字段冲突按优先级（显式元数据/管理笔记 > PDF 内嵌 > 首页文本 > 文件名）取值并保留全部冲突来源；"
        + ("本次有字段冲突，见 recovery.json。" if has_conflict else "本次未见字段冲突。"),
        "PDF 文本/内嵌元数据提取依赖运行时工具（pdftotext/pypdf/fitz/pdfplumber 或内置回退）；无文本层时标 scanned_no_text。",
        "版本判定依据管理笔记/DOI/标题+作者+年份与文本/文件名信号；同一工作的边界情况需人工复核。",
        "本 Skill 只在 /app/output 的工作副本上移动，不修改 /input；查询基于最终 manifest，不联网。",
        "未做加载/不加载 Skill 的对照分数（由平台产生）。",
    ]
    for l in lims:
        L.append(f"- {l}")
    L.append("")
    (out / "library_report.md").write_text("\n".join(L), encoding="utf-8")
    files = sorted(p.name for p in out.iterdir() if p.is_file()) + (["library/"] if (out / "library").is_dir() else [])

    run_notes = {"case_id": brief.get("case_id"), "status": status, "actual_status": actual,
                 "validation": {"status": validation.get("status"), "violations": validation.get("violations", [])[:20],
                                "warnings": validation.get("warnings", [])[:20]},
                 "limitations": lims, "unmatched_metadata": len(records_payload.get("unmatched_metadata", [])),
                 "field_conflicts": len(records_payload.get("field_conflicts", [])),
                 "environment": {"python": env.get("python")},
                 "rules": plan.get("rules", {}), "files": files}
    jdump(out / "run_notes.json", run_notes)

    result = {
        "case_id": brief.get("case_id"), "status": status, "status_actual": actual,
        "summary": summary,
        "rules": plan.get("rules", {}),
        "manifest": {"file": "manifest.json", "records": manifest},
        "records": manifest,
        "duplicates": {"file": "duplicates.json", "n_groups": len(dup_groups), "groups": dup_groups},
        "versions": {"file": "versions.json", "n_families": len(families), "families": families},
        "relations": relations, "aliases": aliases,
        "journal": {"file": "journal.json", "n_operations": journal.get("n_operations", len(journal.get("operations", []))),
                    "rollback": "python3 scripts/rollback.py --library <library> --output <output>"},
        "searches": {"file": "search_results.json", "n_queries": search.get("n_queries", 0),
                     "queries": search.get("queries", [])},
        "recovery": {"file": "recovery.json", "n": len(recovery), "items": recovery[:40]},
        "index": {"file": "index.json", "n_records": len(index.get("records", []))},
        "library": {"root": "library/", "input_read_only": True, "apply_mode": apply_result.get("mode"),
                    "n_final_exists": apply_result.get("n_final_exists"),
                    "n_hash_mismatch": apply_result.get("n_hash_mismatch")},
        "validation": validation,
        "files": files,
        "deliverables": DELIVERABLES,
        "output_contract": contract,
        "run": {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "python": env.get("python"),
                "rules": plan.get("rules", {}), "files": files},
    }
    field_map = {}
    for key in contract:
        k = key.lower()
        if key == "case_id":
            result.setdefault("case_id", brief.get("case_id"))
            field_map[key] = "result.json#case_id"
            continue
        if key == "status":
            field_map[key] = "result.json#status"
            continue
        if key in {"manifest", "records", "duplicates", "versions", "relations", "aliases", "journal",
                   "searches", "recovery", "index", "summary", "rules", "library"}:
            field_map[key] = f"result.json#{key}"
            continue
        target = None
        for words, fname in CONTRACT_HINTS:
            if any(w in k for w in words):
                target = fname
                break
        target = target or "result.json"
        if target == "manifest.json":
            result[key] = {"file": "manifest.json", "records": manifest}
        elif target == "duplicates.json":
            result[key] = {"file": "duplicates.json", "groups": dup_groups}
        elif target == "versions.json":
            result[key] = {"file": "versions.json", "families": families}
        elif target == "relations.json":
            result[key] = relations
        elif target == "journal.json":
            result[key] = {"file": "journal.json", "n_operations": journal.get("n_operations", 0)}
        elif target == "search_results.json":
            result[key] = search.get("queries", [])
        elif target == "recovery.json":
            result[key] = recovery
        elif target == "index.json":
            result[key] = "index.json"
        elif target == "library_report.md":
            result[key] = "library_report.md"
        else:
            result[key] = {"files": files, "summary": summary}
        field_map[key] = target
    result["contract_field_map"] = field_map
    jdump(out / "result.json", result)
    print("ASSEMBLED", out, "status", status, "files", len(manifest), "recovery", len(recovery),
          "queries", search.get("n_queries", 0))
    print("  summary:", json.dumps(summary, ensure_ascii=False)[:600])
    return 0


if __name__ == "__main__":
    sys.exit(main())
