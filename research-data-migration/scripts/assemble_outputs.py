#!/usr/bin/env python3
"""Assemble the migration deliverables under /app/output.

Usage:
    python3 scripts/assemble_outputs.py --input /input --work /app/work --output /app/output

Runs the validation gate first (validate_migration.validate_workspace) and
refuses to assemble when there are errors. Then writes:
  source_inventory.json, field_mapping.json, dedupe_report.json, alias_map.json,
  migration_log.json/.csv, change_log.json, conflicts.json, integrity_report.json,
  recovery_log.json, migration_report.md, run_notes.json, result.json
  + copies of every source under sources/ (full retained source files)
  + every output_contract key mapped to a relative file path in result.json.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import shutil
import sqlite3
from pathlib import Path

from common import (load_json, now_iso, normalize_space, read_text_any, rel, save_json,
                    save_text, sha256_file, slugify)
from validate_migration import validate_workspace

SKILL_VERSION = "1.0.0"


def artifact_for_key(key: str) -> str:
    k = re.sub(r"[^a-z0-9]+", "", key.lower())
    rules = [
        (("result",), "result.json"),
        (("fieldmapping", "mapping", "map"), "field_mapping.json"),
        (("dedupe", "dedup", "identity", "identitymap", "merge", "duplicate"), "dedupe_report.json"),
        (("alias",), "alias_map.json"),
        (("changelog", "change"), "change_log.json"),
        (("integrity", "validation", "validate", "verify", "diff", "check", "qc"), "integrity_report.json"),
        (("conflict",), "conflicts.json"),
        (("recover", "restore", "backup", "rollback", "transaction", "recovery"), "recovery_log.json"),
        (("source", "inventory", "attribution", "lineage", "provenance", "collection"), "source_inventory.json"),
        (("log", "operation", "audit", "trace"), "migration_log.json"),
        (("report", "summary", "readme", "notes"), "migration_report.md"),
    ]
    for keys, artifact in rules:
        if any(x in k for x in keys):
            return artifact
    return ""


def contract_name_hints(brief: dict) -> dict[str, str]:
    raw = brief.get("case_raw") or {}
    v = raw.get("output_contract") if isinstance(raw, dict) else None
    out: dict[str, str] = {}
    if isinstance(v, dict):
        for k, spec in v.items():
            name = ""
            if isinstance(spec, str):
                m = re.search(r"[\w./-]+\.(json|md|csv|txt)", spec)
                name = m.group(0) if m else ""
            elif isinstance(spec, dict):
                for kk in ("path", "file", "filename", "name"):
                    if isinstance(spec.get(kk), str):
                        name = spec[kk]
                        break
            if name:
                out[str(k)] = name
    return out


def build_contract_map(brief: dict, work: Path) -> dict[str, dict]:
    keys = brief.get("output_contract_keys", []) or []
    overrides = load_json(work / "contract_overrides.json", default={}) or {}
    hints = contract_name_hints(brief)
    res = {}
    for key in keys:
        artifact = overrides.get(key) or artifact_for_key(key)
        filename = hints.get(key, "")
        if not artifact:
            artifact = "migration_report.md" if "report" in key.lower() else ""
        res[key] = {"artifact": artifact, "filename": filename}
    return res


def copy_sources(input_dir: Path, work: Path, output_dir: Path, brief: dict, inventory: list) -> list:
    out_sources = output_dir / "sources"
    out_sources.mkdir(parents=True, exist_ok=True)
    copied = []
    for inv in inventory:
        src = input_dir / inv["path"]
        if not src.is_file():
            copied.append({"source_id": inv["source_id"], "path": inv["path"],
                           "copied": False, "error": "source missing"})
            continue
        dst = out_sources / f"{inv['source_id']}_{src.name}"
        shutil.copy2(src, dst)
        ok_sha = sha256_file(dst) == inv["sha256"]
        copied.append({"source_id": inv["source_id"], "input_path": inv["path"],
                       "output_path": str(Path("sources") / dst.name),
                       "sha256": inv["sha256"], "bytes": dst.stat().st_size,
                       "copied": True, "sha_matches": ok_sha,
                       "attribution": inv.get("attribution", src.name)})
    save_json(output_dir / "source_files.json", {"copied": copied})
    return copied


def build_integrity(work: Path, curation: dict, brief: dict, state: dict, extracted: list,
                    copied: list) -> dict:
    db_path = Path(curation.get("target", {}).get("db", ""))
    table = curation.get("target", {}).get("table", "records")
    id_col = curation.get("target", {}).get("id_column", "id")
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    db_ids = {str(r[0]) for r in con.execute(f'SELECT "{id_col}" FROM "{table}"')}
    db_rows = {str(r[0]): dict(zip([d[0] for d in con.execute(
        f'SELECT * FROM "{table}" LIMIT 0').description], r)) for r in con.execute(
            f'SELECT * FROM "{table}"')}
    alias_table = curation.get("target", {}).get("alias_table") or ""
    if not alias_table:
        r = con.execute("SELECT name FROM sqlite_master WHERE type='table' "
                        "AND lower(name) LIKE '%alias%'").fetchone()
        alias_table = r[0] if r else ""
    aliases = []
    if alias_table:
        acols = [r[1] for r in con.execute(f'PRAGMA table_info("{alias_table}")')]
        acol = next((c for c in acols if "alias" in c.lower()), acols[0] if acols else "")
        ccol = next((c for c in acols if c.lower() in
                     ("canonical_id", "canonical", "target_id", "record_id", "to_id", "id")),
                    acols[1] if len(acols) > 1 else "")
        if acol and ccol:
            aliases = [{"alias": str(a), "canonical_id": str(c)} for a, c in con.execute(
                f'SELECT "{acol}", "{ccol}" FROM "{alias_table}"')]
    con.close()

    expected_ids = {str(r.get("canonical_id")) for r in curation.get("records", [])}
    missing = sorted(expected_ids - db_ids)
    orphans = sorted({a["canonical_id"] for a in aliases if a["canonical_id"] not in db_ids})
    # duplicate DOI check in target
    dup_dois = []
    if "doi" in {k.lower() for k in (list(db_rows.values())[0].keys() if db_rows else [])}:
        seen = {}
        for rid, row in db_rows.items():
            doi = next((v for k, v in row.items() if k.lower() == "doi"), None)
            if doi:
                seen.setdefault(str(doi).lower(), []).append(rid)
        dup_dois = {k: v for k, v in seen.items() if len(v) > 1}
    extraction = load_json(work / "extracted" / "extraction_report.json", default={}) or {}
    counts = state.get("counts", {})
    src_ok = all(c.get("sha_matches") for c in copied if c.get("copied"))
    checks = [
        {"id": "I01", "name": "row_equation",
         "ok": state.get("rows_after") == (state.get("rows_before") or 0) + counts.get("inserted", 0),
         "detail": f"before={state.get('rows_before')} + inserted={counts.get('inserted', 0)} "
                   f"== after={state.get('rows_after')}"},
        {"id": "I02", "name": "all_canonical_records_present", "ok": not missing,
         "detail": f"missing={missing}"},
        {"id": "I03", "name": "no_orphan_aliases", "ok": not orphans, "detail": f"orphans={orphans}"},
        {"id": "I04", "name": "no_duplicate_doi_in_target", "ok": not dup_dois,
         "detail": f"duplicate_dois={dup_dois}"},
        {"id": "I05", "name": "source_copies_sha_match", "ok": src_ok,
         "detail": f"{sum(1 for c in copied if c.get('copied'))} sources copied"},
        {"id": "I06", "name": "all_sources_extracted",
         "ok": extraction.get("sources_with_records", 0) == extraction.get("source_count", 0)
         and extraction.get("source_count", 0) > 0,
         "detail": f"{extraction.get('sources_with_records', 0)}/"
                   f"{extraction.get('source_count', 0)} sources yielded records"},
    ]
    defects = []
    if missing:
        defects.append({"type": "missing_records", "items": missing})
    if orphans:
        defects.append({"type": "orphan_aliases", "items": orphans})
    if not src_ok:
        defects.append({"type": "source_copy_sha_mismatch", "items": [
            c["source_id"] for c in copied if c.get("copied") and not c.get("sha_matches")]})
    expected_diff = []
    for c in curation.get("records", []):
        for field, val in (c.get("fields") or {}).items():
            expected_diff.append({"canonical_id": c.get("canonical_id"), "field": field,
                                  "value": val})
    report = {
        "generated_at": now_iso(),
        "db": str(db_path), "table": table,
        "pre": {"rows": state.get("rows_before"), "db_sha256": state.get("db_sha256_before")},
        "post": {"rows": len(db_rows), "db_sha256": state.get("db_sha256_after")},
        "operations": {
            "inserted": counts.get("inserted", 0), "updated": counts.get("updated", 0),
            "filled_fields": counts.get("filled", 0), "noop": counts.get("noop", 0),
            "conflict_kept": counts.get("conflict_kept", 0),
            "conflict_resolved": counts.get("conflict_resolved", 0),
            "aliases_added": counts.get("aliases_added", 0),
        },
        "record_counts": {"extracted_source_records": len(extracted),
                          "canonical_records": len(expected_ids),
                          "target_rows_after": len(db_rows),
                          "unique_dois": len({str(v).lower() for r in db_rows.values()
                                              for k, v in r.items()
                                              if k.lower() == "doi" and v})},
        "aliases": {"rows": len(aliases), "orphans": orphans},
        "field_coverage": {
            "source_fields": len(curation.get("field_mapping", [])),
            "mapped": sum(1 for m in curation.get("field_mapping", [])
                          if m.get("status") == "mapped"),
            "unmappable": sum(1 for m in curation.get("field_mapping", [])
                              if m.get("status") != "mapped"),
        },
        "checks": checks,
        "expected_differences": {
            "new_records": counts.get("inserted", 0),
            "updated_records": counts.get("updated", 0),
            "filled_fields": counts.get("filled", 0),
            "resolved_conflicts": counts.get("conflict_resolved", 0),
            "note": "inserts/fills/resolved conflicts are expected; order-sensitive comparisons "
                    "of full tables should sort by the id column",
        },
        "defects": defects,
        "status": "pass" if all(c["ok"] for c in checks) and not defects else "fail",
        "expected_fields_sample": expected_diff[:50],
    }
    return report


def build_report(brief, curation, state, mapping, dedupe, integrity, conflicts,
                 recovery, source_inventory, copied) -> str:
    L: list[str] = []
    L.append("# 科研资料收集与迁移报告\n")
    L.append(f"- case_id: `{brief.get('case_id','')}`")
    L.append(f"- 生成时间: {now_iso()}")
    st = state.get("status", "unknown")
    L.append(f"- 迁移状态: **{st}**（dry_run={state.get('dry_run', False)}）")
    L.append(f"- 目标: `{curation.get('target',{}).get('db','')}` / 表 "
             f"`{curation.get('target',{}).get('table','')}`\n")

    L.append("## 1. 来源与归属\n")
    L.append("| 来源 | 类型 | 字节 | sha256(12) | 记录数 | 输出副本 |")
    L.append("|---|---|---:|---|---:|---|")
    for s in source_inventory:
        cp = next((c for c in copied if c["source_id"] == s["source_id"]), {})
        L.append(f"| {s['source_id']} {s['path']} | {s['kind']} | {s['bytes']} | "
                 f"{s['sha256'][:12]} | {s.get('records_extracted', 0)} | "
                 f"{cp.get('output_path','')} |")
    L.append("")

    L.append("## 2. 字段映射\n")
    L.append("| 来源字段 | 目标字段 | 变换 | 状态 | 置信度 |")
    L.append("|---|---|---|---|---|")
    for m in mapping:
        L.append(f"| {m.get('source_field','')} | {m.get('target_field','') or '—'} | "
                 f"{m.get('transform','') or '—'} | {m.get('status','')} | "
                 f"{m.get('confidence','')} |")
    L.append("")
    if curation.get("auto_fill"):
        L.append("自动补齐（目标列无来源字段时）：")
        for a in curation["auto_fill"]:
            L.append(f"- `{a.get('target_field')}` ← {a.get('rule')}（{a.get('reason','')}）")
        L.append("")

    L.append("## 3. 身份与去重\n")
    L.append("| cluster | canonical_id | 源记录 | 依据 | 置信度 | 判定 | 理由 |")
    L.append("|---|---|---|---|---|---|---|")
    for x in dedupe.get("identities", []):
        L.append(f"| {x.get('cluster_id')} | {x.get('canonical_id')} | "
                 f"{', '.join(x.get('record_ids', []))} | {'+'.join(x.get('match_basis', []))} | "
                 f"{x.get('merge_confidence','')} | {x.get('decision','')} | {x.get('reason','')} |")
    L.append("")
    if dedupe.get("same_name_different_work"):
        L.append("同名不同文献（保留为独立记录）：")
        for x in dedupe["same_name_different_work"]:
            L.append(f"- {', '.join(x.get('record_ids', []))}：{x.get('reason','')}")
        L.append("")
    if dedupe.get("suspected_duplicates"):
        L.append("疑似重复（未自动合并，待人工复核）：")
        for x in dedupe["suspected_duplicates"]:
            L.append(f"- {x.get('canonical_id')} ← {x.get('record_id')} "
                     f"(sim={x.get('similarity')}, {x.get('title')}, {x.get('year')})")
        L.append("")

    L.append("## 4. 迁移执行（事务 / 幂等 / 备份 / 恢复）\n")
    c = state.get("counts", {})
    L.append(f"- 批次：batch_size={state.get('batch_size', 50)}；操作数 {state.get('operations', 0)}；"
             f"提交批次 {sum(1 for e in state.get('events', []) if e.get('event') == 'batch_committed')}")
    L.append(f"- 计数：insert={c.get('inserted',0)} update={c.get('updated',0)} "
             f"fill={c.get('filled',0)} noop={c.get('noop',0)} "
             f"conflict_kept={c.get('conflict_kept',0)} "
             f"conflict_resolved={c.get('conflict_resolved',0)} "
             f"aliases_added={c.get('aliases_added',0)}")
    L.append(f"- 行数：{state.get('rows_before')} → {state.get('rows_after')}")
    L.append(f"- 迁移前备份：`{state.get('backup','') if state.get('backup') else '(无)'}`")
    if state.get("backup"):
        L.append(f"- 恢复命令：`{state.get('restore_command','')}`")
    if state.get("resume_command"):
        L.append(f"- 续跑命令：`{state.get('resume_command','')}`")
    events = state.get("events", [])
    if events:
        L.append("- 事务事件：")
        for e in events[:40]:
            L.append(f"  - {e.get('event')} batch={e.get('batch','')} n={e.get('n_ops','')} "
                     f"last={e.get('last_record','')}" + (f" error={e.get('error','')}"
                                                           if e.get("error") else ""))
    L.append("")

    L.append("## 5. 完整性校验（迁移前后）\n")
    L.append("| 检查 | 结果 | 说明 |")
    L.append("|---|---|---|")
    for ch in integrity.get("checks", []):
        L.append(f"| {ch['id']} {ch['name']} | {'PASS' if ch['ok'] else 'FAIL'} | "
                 f"{str(ch['detail']).replace('|', '/')} |")
    L.append("")
    L.append(f"- 提取源记录 {integrity['record_counts']['extracted_source_records']} → "
             f"规范记录 {integrity['record_counts']['canonical_records']} → "
             f"目标表行 {integrity['record_counts']['target_rows_after']}；"
             f"唯一 DOI {integrity['record_counts']['unique_dois']}")
    L.append(f"- 字段覆盖：映射 {integrity['field_coverage']['mapped']} / "
             f"{integrity['field_coverage']['source_fields']} 个源字段，"
             f"不可映射 {integrity['field_coverage']['unmappable']}")
    L.append(f"- 预期差异：新增 {integrity['expected_differences']['new_records']} 条、"
             f"更新 {integrity['expected_differences']['updated_records']} 条、"
             f"回填字段 {integrity['expected_differences']['filled_fields']} 个、"
             f"解决冲突 {integrity['expected_differences']['resolved_conflicts']} 个")
    L.append(f"- 缺陷：{integrity.get('defects') or '无'}")
    L.append("")

    L.append("## 6. 冲突记录\n")
    if conflicts.get("migration_conflicts") or conflicts.get("curation_conflicts"):
        L.append("| canonical_id | 字段 | 目标值 | 来源值 | 处理 | 规则 |")
        L.append("|---|---|---|---|---|---|")
        for x in conflicts.get("migration_conflicts", []):
            L.append(f"| {x.get('canonical_id')} | {x.get('field')} | "
                     f"{x.get('existing_value')} | {x.get('incoming_value')} | "
                     f"{x.get('resolution')} | {x.get('rule')} |")
    else:
        L.append("无冲突。")
    L.append("")

    L.append("## 7. 运行命令（可复跑）\n")
    L.append("```bash")
    L.append("SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input")
    L.append('python3 "$SKILL/scripts/probe_env.py" --work "$W"')
    L.append('python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"')
    L.append('python3 "$SKILL/scripts/extract_sources.py" --input "$I" --work "$W"')
    L.append('python3 "$SKILL/scripts/draft_curation.py" --work "$W"')
    L.append('# 审阅 work/curation.draft.json → 保存 work/curation.json')
    L.append('python3 "$SKILL/scripts/migrate.py" --work "$W"')
    L.append('python3 "$SKILL/scripts/validate_migration.py" --work "$W"')
    L.append('python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"')
    L.append("```")
    L.append("")

    L.append("## 8. 限制与不确定\n")
    for x in (brief.get("limitations") or []):
        L.append(f"- {x}")
    L.append("- 脚本只依据 /input 的真实文件与初始 SQLite 目标；没有联网补充元数据。")
    L.append("- 源记录抽取对非结构化文本使用 '字段: 值' 启发式，抽取不足时见 "
             "`extracted/extraction_report.json` 的 warnings，需人工补录或按 "
             "reference/source_formats.md 扩展解析。")
    if state.get("unresolved_conflicts"):
        L.append(f"- 保留目标值的冲突 {len(state['unresolved_conflicts'])} 个（见 conflicts.json），"
                 "需业务方/作者确认后改 curation 的 apply/resolved 再重跑。")
    L.append(f"- 技能版本 {SKILL_VERSION}；生成于 {now_iso()}。")
    return "\n".join(L) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    a = ap.parse_args()
    inp, work, out = Path(a.input), Path(a.work), Path(a.output)
    out.mkdir(parents=True, exist_ok=True)

    res = validate_workspace(work)
    for c in res["checks"]:
        if not c["ok"]:
            print(f"[{'FAIL' if c['severity']=='error' else 'WARN'}] {c['id']}: {c['message']}")
    if not res["ok"]:
        print("VALIDATION FAILED:", len(res["errors"]), "errors; refusing to assemble")
        for e in res["errors"]:
            print(" -", e)
        return 1

    brief = load_json(work / "case_brief.json") or {}
    extraction = load_json(work / "extracted" / "extraction_report.json", default={}) or {}
    records = load_json(work / "extracted" / "records.json", default=[]) or []
    inventory = load_json(work / "extracted" / "source_inventory.json", default=[]) or []
    curation = load_json(work / "curation.json") or {}
    state = load_json(work / "migration_state.json") or {}
    mlog = load_json(work / "migration_log.json", default=[]) or []
    mconf = load_json(work / "migration_conflicts.json", default=[]) or []
    restore_events = load_json(work / "restore_events.json", default=[]) or []
    restore_points = load_json(work / "restore_points.json", default=[]) or []
    trans_events = load_json(work / "transaction_events.json", default=[]) or []
    env = load_json(work / "env_report.json", default={}) or {}

    # 1. retained sources
    copied = copy_sources(inp, work, out, brief, inventory)

    # 2. inventory
    inventory_out = []
    for s in inventory:
        cp = next((c for c in copied if c["source_id"] == s["source_id"]), {})
        inventory_out.append({**s, "output_copy": cp.get("output_path", ""),
                              "copy_sha_matches": cp.get("sha_matches", False),
                              "extraction": next((p for p in extraction.get("per_source", [])
                                                  if p["source_id"] == s["source_id"]), {})})
    save_json(out / "source_inventory.json", {
        "generated_at": now_iso(), "case_id": brief.get("case_id", ""),
        "sources": inventory_out, "attribution_rule":
            "each record keeps source_id + source_path + source_sha256; output copies under sources/",
    })

    # 3. field mapping
    mapping = curation.get("field_mapping", []) or []
    save_json(out / "field_mapping.json", {
        "generated_at": now_iso(),
        "target": curation.get("target", {}),
        "mapping": mapping,
        "auto_fill": curation.get("auto_fill", []),
        "summary": {
            "source_fields": len(mapping),
            "mapped": sum(1 for m in mapping if m.get("status") == "mapped"),
            "unmappable": sum(1 for m in mapping if m.get("status") != "mapped"),
        },
    })

    # 4. dedupe
    suspected = []
    for ident in curation.get("identities", []):
        for sd in ident.get("suspected_duplicates", []) or []:
            suspected.append({"canonical_id": ident.get("canonical_id"), **sd})
    dedupe = {
        "generated_at": now_iso(),
        "method": {
            "identity_keys": ["doi", "pmid", "normalized title + year + first author"],
            "merge_policy": "merge only on shared DOI/PMID or title+year (and first author "
                            "when known); same title different year/author stays separate; "
                            "high-similarity titles are flagged as suspected, not merged",
            "conflict_policy": "target values are preserved by default; overwrite only after "
                               "reviewed apply=true / overwrite=true",
        },
        "identities": curation.get("identities", []),
        "same_name_different_work": curation.get("same_name_different_work", []),
        "suspected_duplicates": suspected,
        "summary": {
            "clusters": len(curation.get("identities", [])),
            "merged": sum(1 for x in curation.get("identities", []) if x.get("decision") == "merge"),
            "needs_review": sum(1 for x in curation.get("identities", [])
                                if x.get("decision") == "needs_review"),
            "suspected": len(suspected),
            "same_name_different_work": len(curation.get("same_name_different_work", [])),
        },
    }
    save_json(out / "dedupe_report.json", dedupe)

    # 5. alias map
    save_json(out / "alias_map.json", {
        "generated_at": now_iso(),
        "aliases": curation.get("aliases", []),
        "by_canonical": {},
    })

    # 6. logs
    save_json(out / "migration_log.json", mlog)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["seq", "ts", "canonical_id", "action", "field", "old_value", "new_value",
                "source", "detail"])
    for e in mlog:
        w.writerow([e.get(k, "") for k in ("seq", "ts", "canonical_id", "action", "field",
                                            "old_value", "new_value", "source", "detail")])
    save_text(out / "migration_log.csv", buf.getvalue())
    # per-record change log
    per = {}
    for e in mlog:
        cid = e.get("canonical_id") or ""
        per.setdefault(cid, []).append(e)
    save_json(out / "change_log.json", {"generated_at": now_iso(), "by_canonical": per})

    # 7. conflicts
    conflicts = {
        "generated_at": now_iso(),
        "curation_conflicts": [fc for r in curation.get("records", [])
                               for fc in r.get("field_conflicts", [])],
        "migration_conflicts": mconf,
        "unresolved": state.get("unresolved_conflicts", []),
        "resolved": state.get("resolved_conflicts", []),
        "policy": "source conflicts resolved by curation rule (frequency/completeness); "
                  "target conflicts kept by default and listed in migration_conflicts",
    }
    save_json(out / "conflicts.json", conflicts)

    # 8. integrity
    integrity = build_integrity(work, curation, brief, state, records, copied)
    save_json(out / "integrity_report.json", integrity)

    # 9. recovery log
    recovery = {
        "generated_at": now_iso(),
        "backup": state.get("backup", ""),
        "restore_points": restore_points,
        "restore_events": restore_events,
        "transaction_events": trans_events,
        "checkpoint_table": "migration_checkpoint",
        "resume_command": state.get("resume_command", ""),
        "restore_command": state.get("restore_command", ""),
        "idempotency": "rerun migrate.py: unchanged fields are noop; aliases INSERT OR IGNORE; "
                       "rows never duplicated because canonical_id is the primary key",
        "policies": {
            "transaction": "one transaction per batch (BEGIN IMMEDIATE ... COMMIT); failure rolls "
                           "back the whole batch",
            "checkpoint": "committed batches recorded in migration_checkpoint; --resume skips them",
            "restore": "pre-migration backup under work/backup and restore_points.json; "
                       "--restore latest copies it back and verifies sha256",
        },
    }
    save_json(out / "recovery_log.json", recovery)

    # 10. report
    report = build_report(brief, curation, state, mapping, dedupe, integrity, conflicts,
                          recovery, inventory_out, copied)
    save_text(out / "migration_report.md", report)

    # 11. run notes
    run_notes = {
        "generated_at": now_iso(),
        "skill": "research-data-collection-migration",
        "skill_version": SKILL_VERSION,
        "python": env.get("python", ""),
        "case_id": brief.get("case_id", ""),
        "status": "ok" if integrity["status"] == "pass" else "partial",
        "extraction_warnings": extraction.get("warnings", []),
        "limitations": [
            "records extracted from unstructured text rely on 'field: value' heuristics; see "
            "extraction_report.json",
            "timestamp/status/source auto-fill columns are listed in field_mapping.json",
            "no network enrichment; only /input files and the provided SQLite target are used",
        ],
        "unresolved_conflicts": len(state.get("unresolved_conflicts", []) or []),
    }
    save_json(out / "run_notes.json", run_notes)

    # 12. result.json
    result = {
        "case_id": brief.get("case_id", ""),
        "status": run_notes["status"],
        "summary": {
            "sources": len(inventory_out),
            "extracted_records": len(records),
            "canonical_records": len(curation.get("records", [])),
            "merged_clusters": dedupe["summary"]["merged"],
            "inserted": state.get("counts", {}).get("inserted", 0),
            "updated": state.get("counts", {}).get("updated", 0),
            "conflicts_total": len(mconf),
            "conflicts_unresolved": len(state.get("unresolved_conflicts", []) or []),
            "integrity": integrity["status"],
        },
        "target": curation.get("target", {}),
        "sources": [{"source_id": s["source_id"], "path": s["path"],
                     "copy": s.get("output_copy", ""), "sha256": s["sha256"]}
                    for s in inventory_out],
        "operations": curation.get("required_operations", []),
        "uncertainty": {
            "unresolved_conflicts": state.get("unresolved_conflicts", []),
            "extraction_warnings": extraction.get("warnings", []),
        },
        "limitations": run_notes["limitations"],
        "run": {"generated_at": now_iso(), "skill_version": SKILL_VERSION,
                "scripts": ["probe_env.py", "discover_input.py", "extract_sources.py",
                            "draft_curation.py", "migrate.py", "validate_migration.py",
                            "assemble_outputs.py"]},
    }
    # map contract keys -> files
    cmap = build_contract_map(brief, work)
    for key, spec in cmap.items():
        artifact = spec["artifact"]
        fname = spec["filename"] or f"{slugify(key)}.json"
        # canonical artifact exists?
        if artifact and (out / artifact).is_file():
            if fname and fname != artifact:
                # place a copy under the contract-requested name
                if not (out / fname).is_file() or fname != artifact:
                    shutil.copy2(out / artifact, out / fname)
                result[key] = fname
            else:
                result[key] = artifact
        else:
            # unknown key: write a bounded summary file for it
            extra = {"key": key, "case_id": brief.get("case_id", ""),
                     "summary": result["summary"], "artifacts": {
                         p.name: p.name for p in sorted(out.iterdir()) if p.is_file()}}
            save_json(out / fname, extra)
            result[key] = fname
    save_json(out / "result.json", result)

    # final checks
    missing = []
    for key in brief.get("output_contract_keys", []) or []:
        if key not in result or not (out / str(result[key])).is_file():
            missing.append(f"{key}->{result.get(key)}")
    for f in ("result.json", "migration_report.md", "source_inventory.json",
              "field_mapping.json", "dedupe_report.json", "migration_log.json",
              "integrity_report.json", "conflicts.json", "recovery_log.json"):
        if not (out / f).is_file() or (out / f).stat().st_size == 0:
            missing.append(f)
    if missing:
        print("ASSEMBLE FAILED: missing/empty:", missing)
        return 1
    print("ASSEMBLED:", out, "| files:", len(list(out.rglob('*'))),
          "| status:", result["status"], "| integrity:", integrity["status"])
    print("CONTRACT:", {k: result.get(k) for k in (brief.get("output_contract_keys") or [])})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
