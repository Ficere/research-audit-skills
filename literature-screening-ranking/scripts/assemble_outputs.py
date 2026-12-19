#!/usr/bin/env python3
"""assemble_outputs.py -- build /app/output (canonical files + result.json).

Usage:
    python3 assemble_outputs.py --input /input --work /app/work --output /app/output

Calls screen_rank.build() as a hard gate (exit 2 on validation errors), then
writes the canonical outputs, maps every output_contract field of the case to
a real file, and writes result.json with case_id + all contract fields.
"""
from __future__ import annotations

import argparse
import json
import platform
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import litlib as L  # noqa: E402
import screen_rank as SR  # noqa: E402

SKILL_NAME = "literature-screening-ranking"

CONTRACT_MAP = [
    (("screening", "screen", "decision", "adjudicat", "include_exclude", "judgment", "judgement", "filter"), "screening"),
    (("ranking", "ranked", "rank", "priorit", "order", "shortlist", "top_k", "topk", "reading_list"), "ranking"),
    (("merge", "duplicate", "dedup", "de-dup", "version"), "merge_report"),
    (("conflict", "disagree", "opinion", "escalat", "human_review", "manual_review"), "conflicts"),
    (("omission", "missed", "missing", "gap", "recall"), "omissions"),
    (("evidence", "rationale", "justif", "reason", "trace", "audit_log"), "evidence_log"),
    (("report", "summary", "method", "readme", "audit_report"), "audit_report"),
]
CSV_OF = {
    "screening": "screening.csv",
    "ranking": "ranking.csv",
    "evidence_log": "evidence_log.csv",
    "merge_report": "merge_report.csv",
}
JSON_OF = {
    "screening": "screening.json",
    "ranking": "ranking.json",
    "evidence_log": "evidence_log.json",
    "merge_report": "merge_report.json",
    "conflicts": "conflicts.json",
    "omissions": "omissions.json",
    "audit_report": "audit_report.md",
}


def md_escape(v):
    return L.truncate(str(v if v is not None else ""), 300).replace("|", "/").replace("\n", " ")


def build_audit_report(res, model, criteria, queries):
    s = res["screening"]
    rk = res["ranking"]
    mr = res["merge_report"]
    cf = res["conflicts"]
    om = res["omissions"]
    counts = s["counts"]
    lines = []
    lines.append("# 文献筛选与智能排序报告")
    lines.append("")
    lines.append(f"- case_id: `{s.get('case_id','')}`")
    lines.append(f"- 研究问题: {s.get('research_question') or '(见 task.md)'}")
    lines.append(f"- 输入记录数: **{counts['total_records']}**（有限快照；未查询在线数据库，不声称全局召回，也未编造人工筛选）")
    lines.append(f"- 决策分布: include **{counts['by_decision']['include']}** · maybe **{counts['by_decision']['maybe']}** · exclude **{counts['by_decision']['exclude']}**")
    lines.append(f"- 层级分布: core {counts['by_tier']['core']} · method {counts['by_tier']['method']} · background {counts['by_tier']['background']} · none {counts['by_tier']['none']}")
    lines.append(f"- 合并组: {mr['n_merged_groups']} 组发生合并（{mr['n_input_records']} 条 → {mr['n_groups']} 组）")
    lines.append(f"- 人工复核队列: **{counts['needs_human_review']}** 条")
    lines.append("")
    lines.append("## 1. 排序结果（用户真正会先看的 top-k）")
    lines.append("")
    lines.append(f"k = **{rk['k']}**（{s['scoring']['k_basis']}）。排序键（稳定、可复核）：`{rk['tie_breaker']}`")
    lines.append("")
    lines.append("| top-k rank | canonical record | group | tier | score | members | title |")
    lines.append("|---:|---|---|---|---:|---|---|")
    rmap = {}
    for row in s["records"]:
        rmap[row["record_id"]] = row
    for t in rk["top_k"]:
        row = rmap.get(t["canonical_record_id"], {})
        lines.append(f"| {t['rank']} | `{t['canonical_record_id']}` | {t['group_id']} | {t['tier']} | {t['score']} | {', '.join(t['member_record_ids'])} | {md_escape(row.get('title',''))} |")
    lines.append("")
    if rk["ranked_ids"]:
        lines.append("完整 include 顺序（按 canonical id）：" + " > ".join(f"`{x}`" for x in rk["ranked_ids"]))
    else:
        lines.append("没有 include 记录；所有记录都保留在筛选表中并写明排除/待定理由。")
    lines.append("")
    lines.append("## 2. 方法（为何可复核）")
    lines.append("")
    lines.append("- **两阶段判断**：先按研究问题/对象/方法/证据/时间范围逐条判定 `include/maybe/exclude` 与 `core/method/background` 层级；再在同一套分数上排序。")
    lines.append("- **相关性判断不靠标题关键词**：判据来自摘要/来源文本中的对象、设计、证据；标题有词但对象/方法不匹配 → 排除（见 §7 keyword traps）；标题没词但摘要直接对题 → 纳入并前移。")
    lines.append("- **分数公式**（由结构化判断确定性计算，不手填总分）：`" + s["scoring"]["formula"] + "`，范围 0–100。")
    lines.append("- **平局处理**：" + s["scoring"]["tie_breaker"] + "。")
    lines.append("- **版本/重复合并**：" + "；".join(mr["rules"]) + "。合并后一个 group 只占一个排位，canonical 优先正式发表版本。")
    lines.append("- **冲突处理**：输入的互相矛盾标注/意见不取平均、不擅自裁定；默认升级人工复核（`maybe` + `needs_human_review`）；要覆盖必须写 `override_reason` 并给出证据。")
    lines.append("- **每条理由可核验**：`evidence_log.json` 中每条 include 至少一句逐字引文 + 定位（`文件#bNNNN` 或 title/abstract），并记录命中的纳排条款与 reason codes。")
    lines.append("")
    lines.append("## 3. 逐条筛选依据")
    lines.append("")
    lines.append("| record | decision | tier | score | conf | reason codes | evidence quote (locator) | title |")
    lines.append("|---|---|---|---:|---:|---|---|---|")
    for row in s["records"]:
        ev = row["evidence_quotes"][0] if row["evidence_quotes"] else None
        evt = f"“{md_escape(ev['quote'])[:90]}” ({ev['locator'] or 'n/a'})" if ev else "—"
        lines.append(f"| `{row['record_id']}` | {row['decision']} | {row['tier']} | {row['score']} | {row['confidence']} | {', '.join(row['reason_codes']) or '—'} | {evt} | {md_escape(row['title'])} |")
    lines.append("")
    lines.append("逐条理由原文（`reason`）与全部引文见 `evidence_log.json` / `screening.json`。")
    lines.append("")
    lines.append("## 4. 版本合并与重复导出")
    lines.append("")
    for g in mr["groups"]:
        if len(g["member_record_ids"]) > 1:
            lines.append(f"- **{g['group_id']}** canonical `{g['canonical_record_id']}` ← members " + ", ".join(f"`{m['record_id']}`({m['role']})" for m in g["members"]) + f"；依据：{g['merge_basis']}")
    if not mr["n_merged_groups"]:
        lines.append("- 未发现满足合并规则的重复/版本组。")
    if mr["ambiguities"]:
        lines.append("- 未合并但可疑（列入人工复核/遗漏说明）：")
        for a in mr["ambiguities"]:
            lines.append(f"  - {a['type']}: {', '.join(a['record_ids'])} — {a['detail']}")
    lines.append("")
    lines.append("## 5. 冲突与人工复核队列")
    lines.append("")
    if cf["items"]:
        for c in cf["items"]:
            lines.append(f"- `{c['record_id']}` (container `{c['container']}`, flags {c['flags'] or '-'}) — conflict={c['conflict_detected']}, decision={c['agent_decision']}, needs_human_review={c['needs_human_review']}, queue={c['queue']}；输入意见：{[(o['reviewer'], o['label']) for o in c['supplied_opinions']]}")
    else:
        lines.append("- 输入没有互相冲突的标注/意见，也没有额外升级人工复核的记录。")
    lines.append("")
    lines.append("## 6. 缺失、不确定与遗漏说明")
    lines.append("")
    lines.append("- " + om["scope_note"])
    if om["missing_metadata"]:
        lines.append("- 元数据缺失：" + "; ".join(f"`{x['record_id']}`({','.join(x['missing'])})" for x in om["missing_metadata"]))
    if om["uncertain_maybe"]:
        lines.append("- 待定（信息不足或冲突，留人工）：" + ", ".join(f"`{x}`" for x in om["uncertain_maybe"]))
    if om["exclude_reason_counts"]:
        lines.append("- 排除理由分布：" + "; ".join(f"{k}={v}" for k, v in om["exclude_reason_counts"].items()))
    lines.append("- 未检索范围：" + om["not_retrieved"])
    if om["fixtures"]:
        lines.append("- 输入标记的合成 fixture（不是标准答案，只用于测试规则）：" + ", ".join(f"`{x}`" for x in om["fixtures"]))
    lines.append("")
    lines.append("## 7. 标题关键词偏差检查（仅用于报告，不参与打分）")
    lines.append("")
    lines.append(f"- 标题与问题词面重叠≥2 但被排除（keyword traps）: {', '.join('`'+x['record_id']+'`' for x in om['keyword_traps_excluded']) or '无'}")
    lines.append(f"- 标题词面重叠≤1 但被纳入: {', '.join('`'+x['record_id']+'`' for x in om['included_without_title_keyword_overlap']) or '无'}")
    lines.append("")
    lines.append("## 8. 输入、范围与复核")
    lines.append("")
    if criteria:
        lines.append("- 输入提供了 criteria/annotation 相关字段（已保存到 `criteria_input`）：" + ", ".join(f"`{k}`" for k in criteria.keys()))
    if queries:
        lines.append("- 输入实际查询（未改写、未补造）：")
        for q in queries:
            lines.append(f"  - `{q['query_id']}`: {L.truncate(q['query'], 300)}")
    lines.append("- 复跑：`python3 scripts/screen_rank.py --work /app/work && python3 scripts/assemble_outputs.py --input /input --work /app/work --output /app/output`；同一 judgments + 输入 → 同一排序（分数确定、平局键固定）。")
    lines.append("- 局限：只筛选输入快照；未做在线检索/全文获取/人工双筛；`maybe` 与 `needs_human_review` 需要人确认；判断依据是输入摘要与来源文本，摘要缺失时标 `maybe` 而非武断排除。")
    lines.append("")
    return "\n".join(lines) + "\n"


def write_canonical(out_dir, res, model, criteria, queries, input_files):
    out_dir.mkdir(parents=True, exist_ok=True)
    s = res["screening"]
    rk = res["ranking"]
    mr = res["merge_report"]
    # JSON canonical
    L.write_json(out_dir / "screening.json", s)
    L.write_json(out_dir / "ranking.json", rk)
    L.write_json(out_dir / "evidence_log.json", res["evidence_log"])
    L.write_json(out_dir / "merge_report.json", mr)
    L.write_json(out_dir / "conflicts.json", res["conflicts"])
    L.write_json(out_dir / "omissions.json", res["omissions"])

    # screening.csv
    rows = []
    for row in s["records"]:
        ev = row["evidence_quotes"][0] if row["evidence_quotes"] else {}
        rows.append({
            "record_id": row["record_id"], "title": row["title"], "year": row["year"], "type": row["publication_type"],
            "container": row["container"], "decision": row["decision"], "tier": row["tier"], "label": row["label"],
            "score": row["score"], "confidence": row["confidence"], "directness": row["components"].get("directness"),
            "object_match": row["components"].get("object_match"), "method_fit": row["components"].get("method_fit"),
            "evidence_strength": row["components"].get("evidence_strength"), "recency_fit": row["components"].get("recency_fit"),
            "reason_codes": row["reason_codes"], "criteria_hits": row["criteria_hits"],
            "evidence_quote": ev.get("quote", ""), "evidence_locator": ev.get("locator", ""),
            "needs_human_review": row["needs_human_review"], "flags": row["flags"],
            "merge_group": row["merge_group"], "canonical_record_id": row["canonical_record_id"],
            "is_canonical": row["is_canonical"], "reason": row["reason"], "source_location": row["source_location"],
        })
    L.write_csv(out_dir / "screening.csv", rows)

    # ranking.csv
    rrows = []
    for g in rk["groups"]:
        rrows.append({
            "rank_all": g["rank_all"], "rank_included": g.get("rank_included", ""), "group_id": g["group_id"],
            "canonical_record_id": g["canonical_record_id"], "group_decision": g["group_decision"],
            "group_tier": g["group_tier"], "group_score": g["group_score"], "group_confidence": g["group_confidence"],
            "member_record_ids": g["member_record_ids"], "merge_basis": g["merge_basis"],
            "title": g["canonical"].get("title", ""), "year": g["canonical"].get("year"),
            "doi": g["canonical"].get("doi", ""),
        })
    L.write_csv(out_dir / "ranking.csv", rrows)

    # evidence_log.csv
    erows = []
    for r in res["evidence_log"]["rows"]:
        evs = r.get("evidence") or []
        erows.append({
            "record_id": r["record_id"], "decision": r["decision"], "tier": r["tier"], "score": r["score"],
            "confidence": r["confidence"], "directness": r["components"].get("directness"),
            "object_match": r["components"].get("object_match"), "method_fit": r["components"].get("method_fit"),
            "evidence_strength": r["components"].get("evidence_strength"), "recency_fit": r["components"].get("recency_fit"),
            "criteria_hits": r["criteria_hits"], "reason_codes": r["reason_codes"],
            "quote_1": evs[0]["quote"] if evs else "", "locator_1": evs[0]["locator"] if evs else "",
            "quote_2": evs[1]["quote"] if len(evs) > 1 else "", "locator_2": evs[1]["locator"] if len(evs) > 1 else "",
            "conflict_flag": r["needs_human_review"], "reason": r["reason"],
        })
    L.write_csv(out_dir / "evidence_log.csv", erows)

    # merge_report.csv
    mrows = []
    for g in mr["groups"]:
        for m in g["members"]:
            mrows.append({
                "group_id": g["group_id"], "canonical_record_id": g["canonical_record_id"], "member_record_id": m["record_id"],
                "role": m["role"], "title": m.get("title", ""), "type": m.get("type", ""), "year": m.get("year"),
                "merge_basis": g["merge_basis"],
            })
    L.write_csv(out_dir / "merge_report.csv", mrows)

    report = build_audit_report(res, model, criteria, queries)
    L.write_text(out_dir / "audit_report.md", report)
    L.write_text(out_dir / "report.md", report)
    return report


def materialize(target_rel, canonical_name, canonical_dir, out_dir):
    """Copy/convert one canonical output to the contract's target path."""
    src = canonical_dir / JSON_OF.get(canonical_name, "audit_report.md")
    target = out_dir / target_rel
    target.parent.mkdir(parents=True, exist_ok=True)
    tsuf = target.suffix.lower()
    if src.exists() and src.resolve() == target.resolve():
        return
    if canonical_name in CSV_OF and tsuf == ".csv" and (canonical_dir / CSV_OF[canonical_name]).exists():
        csrc = canonical_dir / CSV_OF[canonical_name]
        if csrc.resolve() != target.resolve():
            shutil.copyfile(csrc, target)
        return
    if canonical_name in CSV_OF and tsuf in (".json",):
        # write JSON version (from canonical json)
        shutil.copyfile(canonical_dir / canonical_name.replace("merge_report", "merge_report") + ".json" if src.suffix.lower() != ".json" else src, target)
        return
    if tsuf == ".json":
        if src.suffix.lower() == ".json":
            shutil.copyfile(src, target)
        else:
            L.write_json(target, {"field": canonical_name, "markdown": src.read_text(encoding="utf-8")})
    elif tsuf in (".md", ".txt"):
        if src.suffix.lower() == ".md":
            shutil.copyfile(src, target)
        else:
            text = src.read_text(encoding="utf-8")
            L.write_text(target, f"# {canonical_name}\n\n```json\n{text}\n```\n")
    elif tsuf == ".csv":
        cand = canonical_dir / CSV_OF.get(canonical_name, "")
        if cand.exists():
            shutil.copyfile(cand, target)
        else:
            # flatten JSON list/dict into CSV
            import csv
            data = L.read_json(src) if src.suffix.lower() == ".json" else {"text": src.read_text(encoding="utf-8")}
            rows = data if isinstance(data, list) else [data]
            if rows and isinstance(rows[0], dict):
                keys = []
                for r in rows:
                    for k in r.keys():
                        if k not in keys:
                            keys.append(k)
                L.write_csv(target, rows, fieldnames=keys)
            else:
                L.write_csv(target, [{"value": json.dumps(rows, ensure_ascii=False)}])
    else:
        shutil.copyfile(src, target)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    ap.add_argument("--k", type=int, default=None)
    args = ap.parse_args()
    work = Path(args.work)
    out_dir = Path(args.output)
    work.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    res = SR.build(work, args.k)
    L.write_json(work / "validation_report.json", {"ok": res["ok"], "errors": res["errors"], "warnings": res["warnings"]})
    if not res["ok"]:
        print("VALIDATION FAILED — fix work/judgments.jsonl first:", file=sys.stderr)
        for e in res["errors"]:
            print(" - " + e, file=sys.stderr)
        sys.exit(2)

    model = L.read_json(work / "input_model.json") if (work / "input_model.json").exists() else {}
    criteria = L.read_json(work / "criteria.json") if (work / "criteria.json").exists() else {}
    queries = L.read_json(work / "queries.json") if (work / "queries.json").exists() else []
    contract = L.read_json(work / "contract.json").get("items", []) if (work / "contract.json").exists() else []

    write_canonical(out_dir, res, model, criteria, queries, None)

    # map contract fields
    result = {}
    mapped = []
    for c in contract:
        field = c["field"]
        canonical = L.guess_target(field, c.get("description", ""), CONTRACT_MAP)
        if not canonical:
            canonical = ""
        if canonical:
            if c.get("target"):
                target_rel = L.safe_relpath(c["target"], JSON_OF.get(canonical, "report.md"))
            else:
                target_rel = JSON_OF.get(canonical, "audit_report.md")
            # choose csv if target asks for csv
            if target_rel.lower().endswith(".csv") and canonical in CSV_OF:
                materialize(target_rel, canonical, out_dir, out_dir)
            else:
                materialize(target_rel, canonical, out_dir, out_dir)
            result[field] = target_rel
            mapped.append({"field": field, "target": target_rel, "canonical": canonical})
        else:
            # unknown contract field: bundle a pointer document (honest, non-empty)
            target_rel = L.safe_relpath(c.get("target", "") or (L.safe_slug(field, 40) + ".json"), L.safe_slug(field, 40) + ".json")
            payload = {
                "field": field,
                "description": c.get("description", ""),
                "case_id": res["screening"].get("case_id", ""),
                "status": "produced_from_canonical_outputs",
                "canonical_outputs": {
                    "screening": "screening.json", "ranking": "ranking.json", "evidence_log": "evidence_log.json",
                    "merge_report": "merge_report.json", "conflicts": "conflicts.json", "omissions": "omissions.json",
                    "report": "report.md",
                },
                "note": "This contract field did not match a known canonical name; the complete result is in the listed canonical outputs and result.json.",
            }
            if target_rel.lower().endswith(".json"):
                L.write_json(out_dir / target_rel, payload)
            else:
                L.write_text(out_dir / target_rel, json.dumps(payload, ensure_ascii=False, indent=2))
            result[field] = target_rel
            mapped.append({"field": field, "target": target_rel, "canonical": "(pointer)"})

    s = res["screening"]
    rk = res["ranking"]
    meta = {
        "case_id": s.get("case_id", ""),
        "skill": {"name": SKILL_NAME, "version": L.SKILL_VERSION},
        "status": "ok" if s["counts"]["by_decision"]["include"] > 0 else "partial",
        "summary": "Screened all {n} input records: {inc} include ({core} core), {may} maybe, {ex}; ranked {ng} groups with k={k}; {mg} merged groups; {cf} conflict/review items.".format(
            n=s["counts"]["total_records"], inc=s["counts"]["by_decision"]["include"], core=s["counts"]["by_tier"]["core"],
            may=s["counts"]["by_decision"]["maybe"], ex=s["counts"]["by_decision"]["exclude"],
            ng=len(rk["groups"]), k=rk["k"], mg=res["merge_report"]["n_merged_groups"], cf=res["conflicts"]["count"]),
        "research_question": s.get("research_question", ""),
        "counts": s["counts"],
        "k": rk["k"],
        "ranked_ids": rk["ranked_ids"],
        "top_k": rk["top_k"],
        "outputs": {
            "screening_json": "screening.json", "screening_csv": "screening.csv",
            "ranking_json": "ranking.json", "ranking_csv": "ranking.csv",
            "evidence_log_json": "evidence_log.json", "merge_report_json": "merge_report.json",
            "conflicts_json": "conflicts.json", "omissions_json": "omissions.json",
            "audit_report_md": "audit_report.md", "report_md": "report.md",
        },
        "output_contract_fields": mapped,
        "uncertainty": {
            "maybe_records": [r["record_id"] for r in s["records"] if r["decision"] == "maybe"],
            "needs_human_review": [c["record_id"] for c in res["conflicts"]["items"] if c["needs_human_review"]],
            "missing_metadata_records": [x["record_id"] for x in res["omissions"]["missing_metadata"]],
            "unresolved_version_links": res["omissions"]["unresolved_version_links"],
            "scope": "finite supplied snapshot; no live database; no global recall; no fabricated human review",
        },
        "sources": {
            "case_file": model.get("case_file", ""),
            "input_files": [{"path": f["path"], "sha256": f["sha256"], "blocks": f.get("n_blocks", 0)} for f in L.read_json(work / "source_text.json").get("files", [])] if (work / "source_text.json").exists() else [],
            "record_count": s["counts"]["total_records"],
        },
        "run": {
            "skill_version": L.SKILL_VERSION,
            "timestamp_utc": L.iso_now(),
            "python": platform.python_version(),
            "platform": platform.platform(),
            "scripts": ["discover_input.py", "extract_sources.py", "make_worklist.py", "screen_rank.py", "assemble_outputs.py"],
            "judgments_file": "work/judgments.jsonl",
            "validation_ok": True,
            "warnings": res["warnings"],
        },
    }
    for k, v in meta.items():
        if k == "case_id":
            result["case_id"] = v
        elif k not in result:
            result[k] = v
    # ensure case_id & status always exist
    result.setdefault("case_id", s.get("case_id", ""))
    result.setdefault("status", meta["status"])
    if "status" in [c["field"] for c in contract]:
        result["status_note"] = "contract field 'status' points to a file; see status_summary"
        result["status_summary"] = meta["status"]

    L.write_json(out_dir / "result.json", result)
    L.write_json(work / "run_notes.json", {"status": meta["status"], "run": meta["run"], "validation": {"ok": True, "warnings": res["warnings"]}, "canonical_outputs": meta["outputs"], "contract_fields": mapped})

    print(json.dumps({"ok": True, "output_dir": str(out_dir), "files": sorted(p.name for p in out_dir.iterdir() if p.is_file()), "contract_fields": mapped, "status": meta["status"], "counts": s["counts"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
