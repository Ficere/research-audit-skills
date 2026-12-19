#!/usr/bin/env python3
"""assemble_outputs.py -- build /app/output for the systematic review skill.

Usage:
    python3 assemble_outputs.py --input /input --work /app/work --output /app/output

Runs build_slr.build() as a hard gate, writes the canonical artifacts
(protocol, search strategy, two-stage screening, PRISMA counts, quality
appraisal, evidence matrix, claims, synthesis, conflicts, gaps, bounded
proposal, uncertainty, report, result.json) and maps every output_contract
field of the case to a real file under /app/output.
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
import build_slr as B  # noqa: E402

SKILL_NAME = "systematic-literature-review"

CANON = {
    "protocol": {"json": "protocol.json"},
    "search_strategy": {"json": "search_strategy.json"},
    "screening": {"json": "screening.json", "csv": "screening.csv"},
    "prisma": {"json": "prisma.json", "csv": "prisma.csv"},
    "quality_appraisal": {"json": "quality_appraisal.json", "csv": "quality_appraisal.csv"},
    "evidence_matrix": {"json": "evidence_matrix.json", "csv": "evidence_matrix.csv"},
    "claims": {"json": "claims.json", "csv": "claims.csv"},
    "synthesis": {"json": "synthesis.json", "md": "synthesis.md"},
    "conflicts": {"json": "conflicts.json"},
    "gaps": {"json": "gaps.json"},
    "bounded_proposal": {"json": "bounded_proposal.json"},
    "uncertainty": {"json": "uncertainty.json"},
    "audit_report": {"md": "audit_report.md"},
    "report": {"md": "report.md"},
}

CONTRACT_MAP = [
    (("protocol", "registration", "registered"), "protocol"),
    (("search", "query", "database"), "search_strategy"),
    (("prisma", "flow", "count", "attrition"), "prisma"),
    (("screening", "screen", "decision", "adjudicat", "sift", "selection", "include_exclude"), "screening"),
    (("quality", "appraisal", "critical", "risk_of_bias", "risk of bias"), "quality_appraisal"),
    (("evidence_matrix", "matrix", "extraction", "evidence_table", "evidence"), "evidence_matrix"),
    (("claim",), "claims"),
    (("synthesis", "synthes", "findings", "conclusion", "summary_report"), "synthesis"),
    (("conflict", "disagree", "oppos"), "conflicts"),
    (("gap", "future", "unanswered"), "gaps"),
    (("proposal", "recommend", "constraint", "scenario", "decision"), "bounded_proposal"),
    (("uncertain", "limitation", "caveat"), "uncertainty"),
    (("report", "audit", "readme", "writeup"), "audit_report"),
]


def md(v, n=300):
    return L.truncate(str(v if v is not None else ""), n).replace("|", "/").replace("\n", " ")


def build_synthesis_md(res):
    syn = res["synthesis"]
    qb = res["analysis"].get("question_breakdown") or {}
    lines = ["# 综合结论（证据回链版）", ""]
    lines.append(f"> 研究问题：{syn.get('research_question','')}")
    lines.append("")
    lines.append("> 本综合只覆盖输入快照中的纳入证据；每条论断后标注证据记录、逐字引文与定位；证据强度与措辞一致；")
    lines.append("> 冲突并列呈现，不抹平；空白落到具体证据缺口。未执行在线检索，不声称全局完备。")
    lines.append("")
    counts = res["prisma"]
    lines.append(f"纳入记录 **{counts['records_included']}** 条（{counts['works_included']} 篇独立工作）；maybe {counts['records_maybe']} 条；质量分布：{syn.get('appraisal_summary',{}).get('levels',{})}。")
    lines.append("")
    for q in syn.get("subquestions", []):
        qid = q.get("id", "")
        lines.append(f"## {qid}. {q.get('question','')}")
        lines.append("")
        qclaims = [c for c in syn["claims"] if c.get("subquestion") == qid]
        if not qclaims:
            lines.append("（该子问题没有形成可回链的论断；见“研究空白”。）")
            lines.append("")
        for c in qclaims:
            cite = "; ".join(f"[{e['record_id']}]" for e in c["evidence"]) or "（无直接证据）"
            lines.append(f"### {c['claim_id']}（强度：{c['strength']}；类型：{c['type']}；立场：{c['stance']}）")
            lines.append("")
            lines.append(f"{c['claim']} {cite}")
            lines.append("")
            for e in c["evidence"]:
                lines.append(f"- 证据 `[{e['record_id']}]`（{e.get('locator','')}；evidence {', '.join(e.get('evidence_ids',[]))}）：\"{md(e['quote'], 260)}\"")
            if c.get("contradicting_evidence"):
                for e in c["contradicting_evidence"]:
                    lines.append(f"- **反证** `[{e['record_id']}]`（{e.get('locator','')}）：\"{md(e['quote'], 260)}\"")
            lines.append("")
    lines.append("## 冲突证据（并列呈现）")
    lines.append("")
    if not syn["conflicts"]:
        lines.append("- 纳入证据中未识别到直接冲突。")
    for x in syn["conflicts"]:
        lines.append(f"### {x['conflict_id']} — {x['description']}")
        lines.append("")
        for sd in x["sides"]:
            lines.append(f"- `[{sd['record_id']}]` {sd['position']}：\"{md(sd['quote'], 260)}\"（{sd.get('locator','')}）")
        lines.append(f"- 状态：{'未解决，需人工/进一步数据' if x['unresolved'] else '已解释'}")
        if x.get("explanation"):
            lines.append(f"- 说明：{x['explanation']}")
        if x.get("data_needed"):
            lines.append(f"- 需要的数据/证据：{x['data_needed']}")
        lines.append("")
    lines.append("## 研究空白（落到证据缺口）")
    lines.append("")
    if not syn["gaps"]:
        lines.append("- 未记录到空白（请检查是否确实已覆盖）。")
    for g in syn["gaps"]:
        lines.append(f"- **{g['gap_id']}**（{g['subquestion']}；{g['kind']}）：{g['gap']} → 填补需要：{g['what_would_fill']}")
    lines.append("")
    prop = syn.get("bounded_proposal") or {}
    if prop.get("summary") or prop.get("requested"):
        lines.append("## 有界建议 / 约束场景")
        lines.append("")
        if prop.get("proposal_request"):
            lines.append(f"- 请求：{prop['proposal_request']}")
        if prop.get("scenario"):
            lines.append(f"- 场景：{prop['scenario']}")
        if prop.get("summary"):
            lines.append(f"- 建议（限定在纳入证据与给定约束内）：{prop['summary']}")
        if prop.get("constraints_addressed"):
            lines.append("")
            lines.append("| 约束 | 内容 | 满足状态 | 依据/说明 |")
            lines.append("|---|---|---|---|")
            for c in prop["constraints_addressed"]:
                lines.append(f"| `{c['constraint_id']}` | {md(c.get('constraint_text'), 120)} | {c['status']} | {md(c['rationale'], 200)} |")
        if prop.get("assumptions"):
            lines.append("- 假设：" + "；".join(md(a, 160) for a in prop["assumptions"]))
        if prop.get("alternatives"):
            lines.append("- 备选：" + "；".join(md(a, 160) for a in prop["alternatives"]))
        if prop.get("impossible_or_unknown"):
            lines.append("- 受约束无法达成/未知：" + "；".join(md(a, 160) for a in prop["impossible_or_unknown"]))
        lines.append("")
    lines.append("## 不确定性与限制")
    lines.append("")
    for x in syn.get("limitations", []):
        lines.append(f"- {x}")
    unc = syn.get("uncertainty") or {}
    if unc.get("records_maybe"):
        lines.append("- 仍为 maybe（未纳入结论）的记录：" + ", ".join(f"`{r}`" for r in unc["records_maybe"]))
    if unc.get("unresolved_conflicts"):
        lines.append("- 未解决冲突：" + ", ".join(unc["unresolved_conflicts"]))
    if unc.get("missing_metadata"):
        lines.append("- 元数据缺失：" + "; ".join(f"{x['record_id']}({','.join(x['missing'])})" for x in unc["missing_metadata"]))
    lines.append("- " + unc.get("scope", "finite supplied snapshot only"))
    lines.append("")
    lines.append("## 如何复核")
    lines.append("")
    lines.append("- 每条论断的 `evidence` 都给出 record_id + 逐字 quote + locator（`文件#bNNNN` 或 title/abstract）；可在 `evidence_matrix.json` 找到同一研究的字段与质量等级。")
    lines.append("- 筛选两轮（题录/全文）与排除理由见 `screening.json`；PRISMA 计数见 `prisma.json`；质量评价维度判断见 `quality_appraisal.json`。")
    lines.append("- 复跑：同一 `analysis.json` + 输入快照 → 同样的计数、评价与综合（构建确定性；协议版本 1.0）。")
    lines.append("")
    return "\n".join(lines) + "\n"


def build_report_md(res, synthesis_md):
    model = res["model"]
    qb = res["analysis"].get("question_breakdown") or {}
    crit = res["analysis"].get("criteria") or {}
    proto = res["protocol"]
    ss = res["search_strategy"]
    pr = res["prisma"]
    qa = res["quality_appraisal"]
    em = res["evidence_matrix"]
    scr = res["screening"]
    lines = ["# 系统性文献综述报告：综合证据，也说明边界", ""]
    lines.append(f"- case_id: `{pr.get('case_id','')}`")
    lines.append(f"- 协议版本: `{proto['protocol_version']}`（{proto['created_utc']}）")
    lines.append(f"- 研究问题: {qb.get('original_question','')}")
    lines.append(f"- 范围: 有限输入快照（{pr['records_identified']} 条记录 / {pr['merge_groups']} 篇工作）；未执行在线检索、未声称全局召回、未编造人工双筛。")
    lines.append("")
    lines.append("## 1. 问题拆解与检索式")
    lines.append("")
    lines.append("### 1.1 概念要素")
    lines.append("")
    lines.append("| facet | 名称 | 检索词/同义词 | 被检索式覆盖 |")
    lines.append("|---|---|---|---|")
    cov = {c.get("facet_id"): c for c in ss.get("concept_coverage", []) if isinstance(c, dict)}
    for f in qb.get("facets", []):
        c = cov.get(f.get("id"), {})
        lines.append(f"| `{f.get('id')}` | {md(f.get('name'), 80)} | {md(', '.join(f.get('terms', [])), 180)} | {c.get('covered', 'n/a')} |")
    lines.append("")
    lines.append("### 1.2 子问题")
    lines.append("")
    for q in qb.get("subquestions", []):
        lines.append(f"- **{q.get('id')}**: {q.get('question')}")
    lines.append("")
    lines.append("### 1.3 检索式（原文；输入给的标 source=input，提案标 source=proposed）")
    lines.append("")
    if ss.get("protocol_queries"):
        lines.append("| id | database | source | query | purpose |")
        lines.append("|---|---|---|---|---|")
        for q in ss["protocol_queries"]:
            lines.append(f"| {md(q.get('query_id'), 30)} | {md(q.get('database'), 40)} | {q.get('source')} | `{md(q.get('query'), 300)}` | {md(q.get('purpose'), 140)} |")
    else:
        lines.append("（未提供/未提出检索式）")
    lines.append("")
    lines.append("- 数据库/字段计划：" + (md(json.dumps(ss.get('databases', []), ensure_ascii=False), 600) or "（未列）"))
    lines.append("- 限制：" + md(json.dumps(ss.get('limits', {}), ensure_ascii=False), 400))
    lines.append("- 检索覆盖检查：" + (md(json.dumps(ss.get('gaps', []), ensure_ascii=False), 400) or "所有概念要素均被至少一个检索词覆盖"))
    lines.append("")
    lines.append("## 2. 纳排标准（先于筛选写定）")
    lines.append("")
    lines.append("| id | 类型 | 条款 | 判定方式 | 优先级 | 硬约束 |")
    lines.append("|---|---|---|---|---:|---|")
    for c in crit.get("clauses", []):
        lines.append(f"| {c.get('id')} | {c.get('type')} | {md(c.get('rule'), 220)} | {md(c.get('operationalisation'), 180)} | {c.get('priority','')} | {c.get('hard','')} |")
    lines.append("")
    if crit.get("conflict_policy"):
        lines.append("- 条款冲突处理：" + crit["conflict_policy"])
    lines.append("")
    lines.append("## 3. 筛选记录与 PRISMA 计数")
    lines.append("")
    lines.append("| 阶段 | 数量 |")
    lines.append("|---|---:|")
    lines.append(f"| 识别记录 | {pr['records_identified']} |")
    lines.append(f"| 重复/版本合并（记录数） | {pr['records_duplicate_or_version_merged']} |")
    lines.append(f"| 题录筛选 | {pr['records_screened_title_abstract']} |")
    lines.append(f"| 题录排除 | {pr['records_excluded_title_abstract']} |")
    lines.append(f"| 进入全文 | {pr['records_advanced_to_fulltext']} |")
    lines.append(f"| 全文评估 | {pr['records_assessed_fulltext']} |")
    lines.append(f"| 全文排除 | {pr['records_excluded_fulltext']} |")
    lines.append(f"| 最终纳入记录 | {pr['records_included']} |")
    lines.append(f"| 纳入独立工作 | {pr['works_included']} |")
    lines.append(f"| 仍待定（maybe） | {pr['records_maybe']} |")
    lines.append("")
    if pr.get("title_abstract_exclusion_reasons"):
        lines.append("- 题录排除理由分布：" + "; ".join(f"{k}={v}" for k, v in pr["title_abstract_exclusion_reasons"].items()))
    if pr.get("fulltext_exclusion_reasons"):
        lines.append("- 全文排除理由分布：" + "; ".join(f"{k}={v}" for k, v in pr["fulltext_exclusion_reasons"].items()))
    if pr.get("ambiguities"):
        lines.append("- 未合并的可疑记录：" + "; ".join(f"{a['type']}:{','.join(a['record_ids'])}" for a in pr["ambiguities"]))
    lines.append("")
    lines.append("### 逐条筛选记录")
    lines.append("")
    lines.append("| record | TA | TA codes | FT | FT codes | final | quote / locator | title |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for row in scr["records"]:
        ev = row.get("ft_evidence") or row.get("ta_evidence") or {}
        quote = md(ev.get("quote", ""), 90) if ev else "—"
        loc = ev.get("locator", "") if ev else ""
        lines.append(f"| `{row['record_id']}` | {row['ta_decision']} | {', '.join(row['ta_reason_codes']) or '—'} | {row['ft_decision'] or '—'} | {', '.join(row['ft_reason_codes']) or '—'} | **{row['final_decision']}** | {quote} ({loc}) | {md(row['title'], 90)} |")
    lines.append("")
    lines.append("逐条理由全文（ta_reason/ft_reason）与定位见 `screening.json`；CSV 见 `screening.csv`。")
    lines.append("")
    lines.append("## 4. 纳入研究的质量评价")
    lines.append("")
    lines.append(f"工具：{qa['instrument'].get('name','')} — {qa['instrument'].get('note','')}")
    lines.append(f"规则：{qa['instrument'].get('overall_rule','')}")
    lines.append("")
    lines.append("| study | " + " | ".join(d["id"] for d in qa["instrument"]["domains"]) + " | score | level |")
    lines.append("|---|" + "---|" * len(qa["instrument"]["domains"]) + "---|---|")
    for s in qa["studies"]:
        cells = [s["domains"][d["id"]]["judgement"] for d in qa["instrument"]["domains"]]
        lines.append(f"| `{s['record_id']}` | " + " | ".join(cells) + f" | {s['total_score']}/{s['max_score']} ({s['score_ratio']}) | **{s['level']}** |")
    lines.append("")
    lines.append(f"质量分布：{qa['summary']['levels']}。质量等级已带入证据矩阵与论断支持说明。")
    lines.append("")
    lines.append("## 5. 证据矩阵（关键字段）")
    lines.append("")
    lines.append("| evidence | record | design | population | intervention/comparator | outcomes | key finding | appraisal | quote (locator) |")
    lines.append("|---|---|---|---|---|---|---|---|---|")
    for r in em["rows"]:
        lines.append(f"| {r['evidence_id']} | `{r['record_id']}` | {md(r['design'], 70)} | {md(r['population'], 80)} | {md(r['intervention'], 70)} / {md(r['comparator'], 50)} | {md(r['outcomes'], 80)} | {md(r['key_finding'], 120)} | {r['appraisal_level']} | \"{md(r['quote'], 90)}\" ({r.get('locator','')}) |")
    lines.append("")
    lines.append("全部字段（含 limitations、逐字引文匹配模式）见 `evidence_matrix.json/csv`。")
    lines.append("")
    lines.append("## 6. 综合结论（与 synthesis.md 一致）")
    lines.append("")
    # append synthesis body without its top heading
    syn_body = synthesis_md.split("\n", 1)[1] if "\n" in synthesis_md else synthesis_md
    lines.append(syn_body.strip())
    lines.append("")
    lines.append("## 7. 输入、版本与复跑")
    lines.append("")
    if res["queries_in"]:
        lines.append("- 输入查询（原样保留）：" + "; ".join(f"`{q['query_id']}`: {md(q['query'], 160)}" for q in res["queries_in"]))
    cons = res["constraints"].get("constraints", [])
    if cons:
        lines.append("- 输入约束：" + "; ".join(f"`{c['constraint_id']}` {md(c['text'], 120)}" for c in cons))
    lines.append("- 协议版本 1.0（无修订）；流程：问题拆解 → 检索式 → 两轮纳排 → 质量评价 → 证据矩阵 → 回链综合 → 冲突/空白/有界建议。")
    lines.append("- 复跑命令：`python3 scripts/build_slr.py --work /app/work && python3 scripts/assemble_outputs.py --input /input --work /app/work --output /app/output`。")
    lines.append("- 判断留痕：`work/analysis.json` 保存全部结构化判断（筛选理由、评价维度、证据字段、论断与引文），可逐条复核或改后重跑。")
    lines.append("")
    lines.append("## 8. 局限与诚实声明")
    lines.append("")
    for x in res["synthesis"].get("limitations", []):
        lines.append(f"- {x}")
    lines.append("- 只覆盖输入快照；未执行在线数据库检索，不声称检索完备/未遗漏；无人工双筛/双人评价，`maybe` 与未解决冲突需要人复核。")
    lines.append("- 质量评价是适配的清单式评价，不替代领域专家或正式量表；其等级影响措辞强度，不直接证明效应量。")
    lines.append("- 有界建议只基于纳入证据与给定约束；不把推断写成事实，不补造实验数据。")
    lines.append("")
    return "\n".join(lines) + "\n"


def materialize(out_dir, canonical, target_rel):
    target = out_dir / target_rel
    target.parent.mkdir(parents=True, exist_ok=True)
    src_map = CANON.get(canonical, {})
    tsuf = target.suffix.lower().lstrip(".")
    src_name = None
    if tsuf in src_map:
        src_name = src_map[tsuf]
    else:
        # prefer json for other suffixes, md for report-only canonicals
        if "json" in src_map:
            src_name = src_map["json"]
        elif "md" in src_map:
            src_name = src_map["md"]
        elif "csv" in src_map:
            src_name = src_map["csv"]
    if not src_name:
        return
    src = out_dir / src_name
    if src.exists() and src.resolve() == target.resolve():
        return
    if tsuf == "json" and src.suffix.lower() != ".json":
        L.write_json(target, {"field": canonical, "markdown": src.read_text(encoding="utf-8")})
    elif tsuf in ("md", "txt") and src.suffix.lower() != ".md":
        L.write_text(target, f"# {canonical}\n\n```json\n{src.read_text(encoding='utf-8')}\n```\n")
    elif tsuf == "csv" and src.suffix.lower() != ".csv":
        data = L.read_json(src) if src.suffix.lower() == ".json" else {}
        rows = data if isinstance(data, list) else ([data] if isinstance(data, dict) else [])
        if rows and isinstance(rows[0], dict):
            keys = []
            for r in rows:
                for k in r.keys():
                    if k not in keys:
                        keys.append(k)
            L.write_csv(target, rows, fieldnames=keys)
        else:
            L.write_csv(target, [{"value": json.dumps(data, ensure_ascii=False)}])
    else:
        if src.resolve() != target.resolve():
            shutil.copyfile(src, target)


def write_canonical(out_dir, res, synthesis_md, report_md):
    out_dir.mkdir(parents=True, exist_ok=True)
    for name in ("protocol", "search_strategy", "screening", "prisma", "quality_appraisal", "evidence_matrix", "claims", "synthesis", "conflicts", "gaps", "bounded_proposal", "uncertainty"):
        L.write_json(out_dir / f"{name}.json", res[name])
    L.write_text(out_dir / "synthesis.md", synthesis_md)
    L.write_text(out_dir / "audit_report.md", report_md)
    L.write_text(out_dir / "report.md", report_md)

    # screening.csv
    rows = []
    for row in res["screening"]["records"]:
        ev = row.get("ft_evidence") or row.get("ta_evidence") or {}
        rows.append({
            "record_id": row["record_id"], "title": row["title"], "year": row["year"], "type": row["publication_type"],
            "doi": row["doi"], "container": row["container"], "ta_decision": row["ta_decision"],
            "ta_reason_codes": row["ta_reason_codes"], "ta_reason": row["ta_reason"], "ta_quote": (row.get("ta_evidence") or {}).get("quote", ""),
            "ta_locator": (row.get("ta_evidence") or {}).get("locator", ""), "ft_decision": row["ft_decision"],
            "ft_reason_codes": row["ft_reason_codes"], "ft_reason": row["ft_reason"],
            "ft_quote": (row.get("ft_evidence") or {}).get("quote", ""), "ft_locator": (row.get("ft_evidence") or {}).get("locator", ""),
            "final_decision": row["final_decision"], "merge_group": row.get("merge_group", ""), "is_canonical": row.get("is_canonical", ""),
            "flags": row.get("flags", []), "missing_metadata": row.get("missing_metadata", []), "source_location": row.get("source_location", ""),
        })
    L.write_csv(out_dir / "screening.csv", rows)

    # prisma.csv
    pr = res["prisma"]
    prows = [
        {"stage": "records_identified", "count": pr["records_identified"]},
        {"stage": "records_duplicate_or_version_merged", "count": pr["records_duplicate_or_version_merged"]},
        {"stage": "records_screened_title_abstract", "count": pr["records_screened_title_abstract"]},
        {"stage": "records_excluded_title_abstract", "count": pr["records_excluded_title_abstract"]},
        {"stage": "records_advanced_to_fulltext", "count": pr["records_advanced_to_fulltext"]},
        {"stage": "records_assessed_fulltext", "count": pr["records_assessed_fulltext"]},
        {"stage": "records_excluded_fulltext", "count": pr["records_excluded_fulltext"]},
        {"stage": "records_included", "count": pr["records_included"]},
        {"stage": "works_included", "count": pr["works_included"]},
        {"stage": "records_maybe", "count": pr["records_maybe"]},
    ]
    L.write_csv(out_dir / "prisma.csv", prows)

    # quality_appraisal.csv
    qa = res["quality_appraisal"]
    dom_ids = [d["id"] for d in qa["instrument"]["domains"]]
    qrows = []
    for s in qa["studies"]:
        row = {"record_id": s["record_id"], "title": s["title"], "year": s["year"]}
        for d in dom_ids:
            row[f"{d}_judgement"] = s["domains"][d]["judgement"]
            row[f"{d}_rationale"] = s["domains"][d]["rationale"]
            row[f"{d}_quote"] = s["domains"][d]["quote"]
            row[f"{d}_locator"] = s["domains"][d]["locator"]
        row.update({"total_score": s["total_score"], "max_score": s["max_score"], "score_ratio": s["score_ratio"], "level": s["level"], "overall_note": s["overall_note"]})
        qrows.append(row)
    L.write_csv(out_dir / "quality_appraisal.csv", qrows)

    # evidence_matrix.csv
    erows = []
    for r in res["evidence_matrix"]["rows"]:
        erows.append({
            "evidence_id": r["evidence_id"], "record_id": r["record_id"], "title": r["title"], "year": r["year"],
            "type": r["publication_type"], "doi": r["doi"], "design": r["design"], "population": r["population"],
            "intervention": r["intervention"], "comparator": r["comparator"], "outcomes": r["outcomes"],
            "key_finding": r["key_finding"], "limitations": r["limitations"], "quote": r["quote"],
            "locator": r["locator"], "quote_found": r["quote_found"], "appraisal_level": r["appraisal_level"],
            "merge_group": r["merge_group"],
        })
    L.write_csv(out_dir / "evidence_matrix.csv", erows)

    # claims.csv
    crows = []
    for c in res["claims"]["claims"]:
        crows.append({
            "claim_id": c["claim_id"], "subquestion": c["subquestion"], "type": c["type"], "strength": c["strength"],
            "stance": c["stance"], "claim": c["claim"],
            "evidence_record_ids": sorted({e["record_id"] for e in c["evidence"]}),
            "evidence_ids": c["evidence_ids"],
            "contradicting_record_ids": sorted({e["record_id"] for e in c["contradicting_evidence"]}),
            "appraisal_levels": c.get("appraisal_levels", {}),
        })
    L.write_csv(out_dir / "claims.csv", crows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    args = ap.parse_args()
    work = Path(args.work)
    out_dir = Path(args.output)
    work.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    res = B.build(work)
    L.write_json(work / "validation_report.json", {"ok": res["ok"], "errors": res["errors"], "warnings": res["warnings"]})
    if not res["ok"]:
        print("VALIDATION FAILED — fix work/analysis.json first:", file=sys.stderr)
        for e in res["errors"]:
            print(" - " + e, file=sys.stderr)
        sys.exit(2)

    synthesis_md = build_synthesis_md(res)
    report_md = build_report_md(res, synthesis_md)
    write_canonical(out_dir, res, synthesis_md, report_md)

    contract = L.read_json(work / "contract.json").get("items", []) if (work / "contract.json").exists() else []
    model = res["model"]
    pr = res["prisma"]
    qa = res["quality_appraisal"]

    result = {}
    mapped = []
    for c in contract:
        field = c["field"]
        canonical = L.guess_target(field, c.get("description", ""), CONTRACT_MAP)
        if canonical and canonical in CANON:
            default_ext = ".md" if canonical in ("synthesis", "audit_report", "report") else ".json"
            target_rel = L.safe_relpath(c.get("target", ""), (CANON[canonical].get("json") or CANON[canonical].get("md") or CANON[canonical].get("csv")))
            materialize(out_dir, canonical, target_rel)
            result[field] = target_rel
            mapped.append({"field": field, "target": target_rel, "canonical": canonical})
        else:
            target_rel = L.safe_relpath(c.get("target", "") or (L.safe_slug(field, 40) + ".json"), L.safe_slug(field, 40) + ".json")
            payload = {
                "field": field, "description": c.get("description", ""), "case_id": pr.get("case_id", ""),
                "status": "produced_from_canonical_outputs",
                "canonical_outputs": {k: (v.get("json") or v.get("md") or v.get("csv")) for k, v in CANON.items()},
                "note": "This contract field did not match a known canonical name; the complete result is in the listed canonical outputs and result.json.",
            }
            if target_rel.lower().endswith(".json"):
                L.write_json(out_dir / target_rel, payload)
            else:
                L.write_text(out_dir / target_rel, json.dumps(payload, ensure_ascii=False, indent=2))
            result[field] = target_rel
            mapped.append({"field": field, "target": target_rel, "canonical": "(pointer)"})

    meta = {
        "case_id": pr.get("case_id", ""),
        "skill": {"name": SKILL_NAME, "version": L.SKILL_VERSION},
        "status": "ok" if pr.get("records_included", 0) > 0 else "partial",
        "summary": "Screened {n} records in two stages: {inc} included ({works} works), {maybe} maybe, {ex_ta} excluded at title/abstract, {ex_ft} excluded at full text; appraised {ninc} studies ({levels}); {nc} grounded claims, {nx} conflicts, {ng} gaps, {ncons} constraints addressed.".format(
            n=pr["records_identified"], inc=pr["records_included"], works=pr["works_included"], maybe=pr["records_maybe"],
            ex_ta=pr["records_excluded_title_abstract"], ex_ft=pr["records_excluded_fulltext"], ninc=len(qa["studies"]),
            levels=qa["summary"]["levels"], nc=len(res["synthesis"]["claims"]), nx=res["conflicts"]["count"], ng=res["gaps"]["count"],
            ncons=len(res["bounded_proposal"]["constraints_addressed"])),
        "research_question": res["synthesis"].get("research_question", ""),
        "counts": pr,
        "included_records": [row["record_id"] for row in res["screening"]["records"] if row["final_decision"] == "include"],
        "maybe_records": [row["record_id"] for row in res["screening"]["records"] if row["final_decision"] == "maybe"],
        "claim_ids": [c["claim_id"] for c in res["synthesis"]["claims"]],
        "conflict_ids": [c["conflict_id"] for c in res["conflicts"]["items"]],
        "gap_ids": [g["gap_id"] for g in res["gaps"]["items"]],
        "outputs": {f"{k}_{ext}": v[ext] for k, v in CANON.items() for ext in v},
        "output_contract_fields": mapped,
        "uncertainty": res["uncertainty"],
        "sources": {
            "case_file": model.get("case_file", ""),
            "input_files": [{"path": f["path"], "sha256": f.get("sha256", ""), "blocks": f.get("n_blocks", 0)} for f in (L.read_json(work / "source_text.json").get("files", []) if (work / "source_text.json").exists() else [])],
            "record_count": pr["records_identified"],
        },
        "run": {
            "skill_version": L.SKILL_VERSION, "protocol_version": "1.0", "timestamp_utc": L.iso_now(),
            "python": platform.python_version(), "platform": platform.platform(),
            "scripts": ["discover_input.py", "extract_sources.py", "make_analysis.py", "build_slr.py", "assemble_outputs.py"],
            "analysis_file": "work/analysis.json", "validation_ok": True, "warnings": res["warnings"],
        },
    }
    for k, v in meta.items():
        if k == "case_id":
            result["case_id"] = v
        elif k not in result:
            result[k] = v
    result.setdefault("case_id", pr.get("case_id", ""))
    result.setdefault("status", meta["status"])
    if "status" in [c["field"] for c in contract]:
        result["status_note"] = "contract field 'status' points to a file; see status_summary"
        result["status_summary"] = meta["status"]

    L.write_json(out_dir / "result.json", result)
    L.write_json(work / "run_notes.json", {"status": meta["status"], "run": meta["run"], "validation": {"ok": True, "warnings": res["warnings"]}, "canonical_outputs": meta["outputs"], "contract_fields": mapped})

    print(json.dumps({
        "ok": True, "output_dir": str(out_dir), "files": sorted(p.name for p in out_dir.iterdir() if p.is_file()),
        "contract_fields": mapped, "status": meta["status"],
        "counts": {k: pr[k] for k in ("records_identified", "records_excluded_title_abstract", "records_excluded_fulltext", "records_included", "works_included", "records_maybe")},
        "claims": len(res["synthesis"]["claims"]), "conflicts": res["conflicts"]["count"], "gaps": res["gaps"]["count"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
