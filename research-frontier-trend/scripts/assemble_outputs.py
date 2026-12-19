#!/usr/bin/env python3
"""Assemble the final deliverables: trend_report.md, year_counts.json,
topic_evolution.json, representative_works.json, gaps.json, claims.json,
uncertainties.json, evidence_matrix.csv, result.json (+ contract-mapped copies).

Runs the validator first; status=ok only when the gate passes.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import read_json, read_text, write_json, write_text  # noqa: E402
from trend_stats import build_stats, build_view, check_claims, load_inputs  # noqa: E402
from validate_analysis import run_validation  # noqa: E402


def md_escape(s):
    return str(s if s is not None else "").replace("|", "\\|").replace("\n", " ").strip()


def table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for r in rows:
        out.append("| " + " | ".join(md_escape(x) for x in r) + " |")
    return "\n".join(out)


def render_report(manifest, corpus, analysis, stats, validation, checks, status="partial"):
    a = analysis or {}
    cid = manifest.get("case_id") or corpus.get("case_id") or "unknown"
    cov = stats.get("coverage") or {}
    growth = stats.get("growth") or {}
    L = []
    L.append(f"# 研究前沿与趋势分析：{md_escape(a.get('research_question') or '(未填写 research_question)')}")
    L.append("")
    L.append(f"- **case_id**：`{cid}`　**状态**：`{status}`　"
             f"**生成**：{datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}")
    L.append(f"- **证据口径**：仅使用本次输入提供的材料（{len(corpus.get('records') or [])} 条记录；"
             f"{len(corpus.get('documents') or [])} 个文档，{corpus.get('n_blocks', 0)} 个文本块）。"
             "所有年份计数/主题计数/阶段计数由 `stats.json` 复算；本节不引入外部文献。")
    L.append("")

    # summary
    yc = stats.get("year_counts") or {}
    yc_txt = "、".join(f"{y}:{n}" for y, n in list(yc.items())[:12])
    L.append("## 摘要（结论先行）")
    L.append("")
    L.append(f"- 时间趋势：纳入 {cov.get('n_records_included')} 条记录，其中有年份 {cov.get('n_dated')} 条，"
             f"跨度 {cov.get('years_span')}，年度计数 `{yc_txt}`；"
             f"首末年份差 {growth.get('delta_first_to_last', 'n/a')}（仅描述，未做显著性/因果检验）。")
    tp = stats.get("topics") or {}
    top_topics = "、".join(f"{t}:{v['total']}（{v['status']}）" for t, v in list(tp.items())[:5])
    L.append(f"- 主题演化：归并后 {cov.get('topic_count')} 个主题；规模前五：{top_topics}。"
             f"状态规则见 §4（描述性分类，非显著性检验）。")
    reps = sum(len(s.get("representatives") or []) for s in (a.get("representative_stages") or []) if isinstance(s, dict))
    L.append(f"- 分阶段代表作：{len(stats.get('periods') or [])} 个阶段、{reps} 条代表作，"
             f"每条至少 2 个入选口径且含非被引口径（长尾/首创/方法/边界）。")
    gaps = a.get("gaps") or []
    L.append(f"- 研究空白：{len(gaps)} 条候选空白，均附检索范围、已检查工作与排除理由；"
             f"检索穷尽性：{'、'.join(sorted({str(g.get('search_exhaustiveness')) for g in gaps if isinstance(g, dict)}))}。")
    L.append(f"- 结论边界：数值论断 {len(checks)} 条全部复算（{sum(1 for c in checks if c['match'])}/{len(checks)} 一致）；"
             f"不把“未检索到”写成“全球空白”。")
    L.append("")

    # 1 question/scope
    L.append("## 1. 研究问题、检索范围与纳排规则")
    L.append("")
    L.append(f"**研究问题**：{md_escape(a.get('research_question'))}")
    L.append("")
    scope = a.get("scope") or {}
    L.append(table(["项", "内容"], [
        ["检索来源", scope.get("sources")],
        ["时间范围", scope.get("date_range")],
        ["检索说明", scope.get("search_note")],
        ["纳入规则", "；".join(str(x) for x in (scope.get("inclusion_rules") or []))],
        ["排除规则", "；".join(str(x) for x in (scope.get("exclusion_rules") or []))],
    ]))
    L.append("")
    excl = a.get("excluded_records") or []
    if excl:
        L.append("**排除记录**：")
        L.append("")
        L.append(table(["record_id", "排除理由"], [[(e.get("record_id") if isinstance(e, dict) else e),
                                                (e.get("reason") if isinstance(e, dict) else "")] for e in excl]))
        L.append("")
    scp = corpus.get("scope_candidates") or {}
    if scp:
        L.append("输入中与检索范围相关的字段（来自 case.json，供核对，不代表本报告的全部检索）：`" +
                 "`、`".join(list(scp.keys())[:12]) + "`")
        L.append("")
    L.append("**材料事实 / 合理推断 / 无法确定**（来自 `analysis.facts_vs_inference`）：")
    L.append("")
    fi = a.get("facts_vs_inference") or {}
    for key, label in (("facts", "材料事实"), ("inferences", "合理推断"), ("unknowns", "无法确定")):
        items = fi.get(key) or []
        if items:
            L.append(f"- {label}：" + "；".join(md_escape(x.get("text") if isinstance(x, dict) else x) for x in items))
    L.append("")

    # 2 time basis & coverage
    L.append("## 2. 时间口径与数据覆盖")
    L.append("")
    tb = a.get("time_basis") or {}
    L.append(f"- 主口径字段：`{stats.get('primary_year_field')}`；理由：{md_escape(tb.get('rationale'))}")
    L.append(f"- 口径警告：" + "；".join(md_escape(x) for x in (tb.get("caveats") or [])))
    if stats.get("alt_year_fields"):
        L.append(f"- 可用替代口径：`{stats.get('alt_year_fields')}`；其计数差异见下表（口径会改变年度分布时必须在结论中说明）。")
    L.append("")
    if yc:
        L.append("**年度计数（按类型）**：")
        rows = []
        for y, n in yc.items():
            parts = []
            for t, ty in (stats.get("by_type") or {}).items():
                if str(y) in ty:
                    parts.append(f"{t}:{ty[str(y)]}")
            rows.append([y, n, " ".join(parts)])
        L.append(table(["年份", "记录数", "按类型"], rows))
        L.append("")
    disc = stats.get("year_field_discrepancies") or []
    if disc:
        L.append("**替代年份口径差异**：")
        L.append("")
        rows = []
        for d in disc:
            rows.append([d["field"], len(d.get("moved_records") or []),
                         "；".join(f"{r['record_id']}: {r['primary']}->{r['alt']}" for r in (d.get("moved_records") or [])[:8]) or "无位移",
                         json.dumps(d.get("years_with_different_counts") or {}, ensure_ascii=False)])
        L.append(table(["替代字段", "位移记录数", "位移明细", "计数不同的年份"], rows))
        L.append("")
    L.append(f"- 覆盖缺口：缺失年份 {cov.get('missing_years_in_span') or []}；无年份记录 {cov.get('records_without_year') or []}；"
             f"无主题记录 {cov.get('records_without_topics') or []}；无被引数据记录 {len(cov.get('records_without_citations') or [])} 条。")
    for n in stats.get("notes") or []:
        L.append(f"- 说明：{md_escape(n)}")
    L.append("")

    # 3 trend
    L.append("## 3. 时间趋势（可复算）")
    L.append("")
    L.append(table(["指标", "值"], [
        ["起止年份", growth.get("span")],
        ["有年份记录数", growth.get("n_dated")],
        ["观测年数", growth.get("years_observed")],
        ["年均记录数", growth.get("mean_per_year")],
        ["首末年份计数", f"{growth.get('first_year_count', 'n/a')} -> {growth.get('last_year_count', 'n/a')}"],
        ["首末差", growth.get("delta_first_to_last", "n/a")],
        ["CAGR（首末年，仅当首末>0）", growth.get("cagr", "n/a")],
    ]))
    L.append("")
    if growth.get("changepoint_candidates"):
        L.append("**拐点候选（仅描述性，不是统计显著/因果拐点）**：")
        L.append("")
        L.append(table(["切分年", "前期年均", "后期年均", "差"],
                       [[c["split_after"], c["pre_mean"], c["post_mean"], c["diff"]]
                        for c in growth["changepoint_candidates"]]))
        L.append(f"\n> {growth.get('changepoint_note')}")
        L.append("")
    per = stats.get("periods") or []
    if per:
        L.append("**阶段聚合**：")
        L.append("")
        L.append(table(["阶段", "范围", "记录数", "较上阶段变化", "主要主题（前3）", "划分依据"],
                       [[p["id"] + " " + p["label"], f"{p['start']}-{p['end']}", p["count"],
                         ("n/a" if "delta_vs_prev" not in p else f"{p['delta_vs_prev']:+d}"),
                         "、".join(f"{k}:{v}" for k, v in list(p["topic_counts"].items())[:3]),
                         p.get("rationale")] for p in per]))
        L.append("")
    trend_claims = [c for c in checks if c["kind"] in ("year_count", "growth_delta", "coverage_years",
                                                       "period_count", "total_records", "type_count",
                                                       "citation_median", "stage_count")]
    if trend_claims:
        L.append("**时间趋势论断（逐条复算）**：")
        L.append("")
        L.append(table(["claim", "类型", "参数", "声明值", "复算值", "一致"],
                       [[c["claim_id"], c["kind"], json.dumps(c["params"], ensure_ascii=False), c["declared"],
                         c["computed"], "是" if c["match"] else "否"] for c in trend_claims]))
        L.append("")
    L.append("> 边界：以上是所给文献集内的**描述性**统计。样本量与发表口径可能改变结论；没有做显著性检验或因果归因。")
    L.append("")

    # 4 topic evolution
    L.append("## 4. 主题演化（术语归并 + 分阶段出现/衰退）")
    L.append("")
    tm = stats.get("term_map") or {}
    if tm:
        L.append("**术语归并表**（canonical ← variants；归并只基于语义等价，不把换词当新主题）：")
        L.append("")
        L.append(table(["canonical", "归并的变体"], [[k, "、".join(str(x) for x in v)] for k, v in tm.items()]))
        L.append("")
    rows = []
    pids = [p["id"] for p in per]
    for t, v in (stats.get("topics") or {}).items():
        rows.append([t, v["total"], v["first_year"], v["last_year"],
                     " ".join(f"{pid}:{v['counts_per_period'].get(pid, 0)}" for pid in pids) or "n/a",
                     v["status"], v["status_reason"]])
    if rows:
        L.append(table(["主题", "总数", "首年", "末年"] + ["分阶段计数"] + ["状态", "判据"], rows))
        L.append("")
    if stats.get("merge_candidates"):
        L.append("**可能的术语合并（候选，需语义证据后才可归并）**：")
        L.append("")
        L.append(table(["主题A", "主题B", "共现次数", "Jaccard", "记录"],
                       [[m["a"], m["b"], m["cooccurrence"], m["jaccard"], "、".join(m["records"])]
                        for m in stats["merge_candidates"]]))
        L.append("")
    else:
        L.append("- 未发现达到阈值的共现合并候选（共现≥2 且 Jaccard≥0.5）。")
    if stats.get("unmapped_terms"):
        L.append(f"- 未归并的原始主题标签（{len(stats['unmapped_terms'])} 个，已按原样保留；若为同义请补 term_map）："
                 + "、".join(stats["unmapped_terms"][:40]))
    if stats.get("open_questions"):
        L.append("")
        L.append("**材料中明示的开放问题/局限（用于空白候选，不直接等于空白）**：")
        L.append("")
        L.append(table(["记录", "开放问题", "证据"],
                       [[o["record_id"], o["text"], o.get("evidence_ref") or ""] for o in stats["open_questions"][:20]]))
    if stats.get("gap_matrix", {}).get("empty_cells"):
        gm = stats["gap_matrix"]
        L.append("")
        L.append(f"**主题×对象/尺度计数矩阵**（空单元 {len(gm['empty_cells'])} 个；空单元=所给文献集中无同时带这两个标签的记录，不是全球空白）：")
        L.append("")
        L.append(table(["主题", "对象/尺度", "计数"],
                       [[c["topic"], c.get("object") or c.get("scale"), c["count"]]
                        for c in gm["cells"][:60]]))
    topic_claims = [c for c in checks if c["kind"] in ("topic_count", "topic_first_year", "topic_last_year",
                                                       "topic_period_count", "topic_share")]
    if topic_claims:
        L.append("")
        L.append("**主题演化论断（逐条复算）**：")
        L.append("")
        L.append(table(["claim", "类型", "参数", "声明值", "复算值", "一致"],
                       [[c["claim_id"], c["kind"], json.dumps(c["params"], ensure_ascii=False), c["declared"],
                         c["computed"], "是" if c["match"] else "否"] for c in topic_claims]))
    L.append("")

    # 5 representative works
    L.append("## 5. 分阶段代表作（多口径入选，不以总被引排序替代）")
    L.append("")
    stages = a.get("representative_stages") or []
    cand_map = {s["stage_id"]: s for s in (stats.get("representative_stages") or [])}
    for st in stages:
        if not isinstance(st, dict):
            continue
        sid = str(st.get("stage_id"))
        cand = cand_map.get(sid) or {}
        cinfo = {c["record_id"]: c for c in (cand.get("candidates") or [])}
        L.append(f"### 阶段 {sid}：{md_escape(st.get('label') or '')}")
        co = {p["id"]: p for p in per}.get(sid)
        if co:
            L.append(f"- 覆盖范围：{co['start']}-{co['end']}，本阶段 {co['count']} 条记录；{md_escape(st.get('coverage_note'))}")
        rows = []
        for rep in st.get("representatives") or []:
            rid = rep.get("record_id")
            c = cinfo.get(rid, {})
            reasons = rep.get("reasons") or rep.get("reason") or []
            if isinstance(reasons, str):
                reasons = [reasons]
            rows.append([rid, c.get("title") or "", c.get("year"), c.get("type"), c.get("citations"),
                         c.get("citation_rank_in_stage"), "、".join(rep.get("criteria") or []),
                         "；".join(str(x) for x in reasons)])
        L.append(table(["记录", "标题", "年份", "类型", "被引", "阶段内被引序", "入选口径", "入选理由"], rows))
        L.append("")
    L.append("> 口径：入选理由同时记录“为什么是它”（首创/方法/数据/边界/长尾）与阶段覆盖说明；"
             "被引数仅作事实展示，不作为唯一排序依据。")
    L.append("")

    # 6 gaps
    L.append("## 6. 研究空白与排除证据")
    L.append("")
    if not gaps:
        L.append("- （未填写 gaps）")
    for g in gaps:
        if not isinstance(g, dict):
            continue
        gs = g.get("scope") or {}
        L.append(f"### {md_escape(g.get('gap_id') or '')} [{md_escape(g.get('type'))}] {md_escape(g.get('statement'))}")
        L.append("")
        L.append(table(["项", "内容"], [
            ["检索范围 sources", gs.get("sources")],
            ["时间范围 date_range", gs.get("date_range")],
            ["检索式/筛选依据 query_or_selection", gs.get("query_or_selection")],
            ["检索穷尽性", g.get("search_exhaustiveness")],
            ["置信度", g.get("confidence")],
            ["边界说明", g.get("boundary_note")],
            ["证据", "、".join(str(x) for x in (g.get("evidence_refs") or []))],
        ]))
        L.append("")
        cw = g.get("existing_work_checked") or []
        if cw:
            L.append(table(["已检查工作", "它覆盖了什么"],
                           [[(x.get("record_id") if isinstance(x, dict) else x),
                             (x.get("covered") or x.get("covered_what") if isinstance(x, dict) else "")] for x in cw]))
            L.append("")
        L.append(f"**为什么这些工作没有回答该问题**：{md_escape(g.get('why_not_covered'))}")
        L.append("")
    L.append("> 规则：空白主张限于“给定检索范围/所给文献集内尚未被覆盖”；没有排除证据或检索穷尽性未知时，"
             "只能写成候选空白，不能写成全球空白。")
    L.append("")

    # 7 conflicts
    L.append("## 7. 冲突证据")
    L.append("")
    cons = a.get("conflicts") or []
    if cons:
        L.append(table(["主题", "主张A", "主张B", "记录", "处置/状态", "证据"],
                       [[c.get("topic"), c.get("claim_a"), c.get("claim_b"), "、".join(c.get("records") or []),
                         c.get("resolution"), "、".join(c.get("evidence_refs") or [])] for c in cons if isinstance(c, dict)]))
    else:
        L.append("- 未登记冲突（若材料中存在互相矛盾的结论，应写入 conflicts 并保留双方证据）。")
    L.append("")

    # 8 uncertainties
    L.append("## 8. 结论边界与不确定性")
    L.append("")
    for x in a.get("limitations") or []:
        L.append(f"- {md_escape(x)}")
    for n in stats.get("notes") or []:
        L.append(f"- （数据）{md_escape(n)}")
    if stats.get("unmapped_terms"):
        L.append(f"- （主题）{len(stats['unmapped_terms'])} 个原始标签未归并，可能造成主题计数偏差。")
    L.append(f"- （空白）{len(gaps)} 条空白主张的穷尽性分别为："
             + "；".join(f"{g.get('gap_id')}={g.get('search_exhaustiveness')}" for g in gaps if isinstance(g, dict)))
    L.append("")

    # 9 method
    L.append("## 9. 方法、复算与校验")
    L.append("")
    L.append("1. `extract_corpus.py`：把 case.json 中类文献记录表归一化为 `corpus.json`；把输入文档切成 `[bNNNN]` 块（含文件+定位）。")
    L.append("2. `trend_stats.py`：按主年份口径统计年度/类型/阶段；按 `term_map` 归并主题后统计首末年、分阶段计数与状态；"
             "生成代表作候选（含阶段内被引序、首现主题）；由标注生成主题×对象/尺度矩阵；逐条复算 claims。")
    L.append("3. `validate_analysis.py`：门禁（范围/口径/期间覆盖/代表作多口径/空白排除证据/引文可解析/数值复算）。")
    L.append("4. `assemble_outputs.py`：由上述 JSON 渲染报告与交付物。")
    L.append("")
    L.append("**复算公式**：年度计数=按 primary_field 分组计数；阶段计数=年份落在 [start,end] 的记录数；"
             "首末年=该主题记录的最早/最晚年份；增长差=末年计数−首年计数；CAGR=(末/首)^(1/(末−首))−1；"
             "主题状态规则：" + stats.get("status_rule", ""))
    L.append("")
    L.append(f"**校验结果**：ok={validation.get('ok')}；errors={len(validation.get('errors') or [])}；"
             f"warnings={len(validation.get('warnings') or [])}；claims={sum(1 for c in checks if c['match'])}/{len(checks)}。")
    if validation.get("errors"):
        L.append("")
        L.append("未通过项（交付前应修复；本报告如实保留）：")
        L.append("")
        for e in validation["errors"]:
            L.append(f"- `{e['code']}` [{e.get('where')}] {md_escape(e['msg'])}")
    if validation.get("warnings"):
        L.append("")
        L.append("警告：")
        for w in validation["warnings"]:
            L.append(f"- `{w['code']}` [{w.get('where')}] {md_escape(w['msg'])}")
    L.append("")

    # 10 sources
    L.append("## 10. 来源清单")
    L.append("")
    L.append("**文档**（`materials.txt` 按 `[bNNNN]` 定位）：")
    L.append("")
    L.append(table(["文件", "类型", "解析路线", "块数", "块范围"],
                   [[d["file"], d["kind"], d["route"], d["blocks"],
                     f"{d.get('first_block', '-')}–{d.get('last_block', '-')}"] for d in corpus.get("documents") or []]))
    L.append("")
    L.append("**记录来源**（`source_ref` 可在 case.json 中解析）：")
    L.append("")
    L.append(table(["记录", "年份", "类型", "source_ref", "主题"],
                   [[r["record_id"], r.get("year"), r.get("type") or r.get("type_raw"), r.get("source_ref"),
                     "、".join(r.get("topics") or r.get("topics_raw") or [])]
                    for r in (corpus.get("records") or [])]))
    L.append("")
    if corpus.get("extraction_errors"):
        L.append("**解析失败/部分读取**：")
        for e in corpus["extraction_errors"]:
            L.append(f"- {e['file']}: {e['error']}")
        L.append("")
    return "\n".join(L) + "\n"


def build_evidence_csv(corpus, analysis):
    a = analysis or {}
    used_stage, used_claim, used_gap = {}, {}, {}
    for st in a.get("representative_stages") or []:
        if isinstance(st, dict):
            for rep in st.get("representatives") or []:
                if isinstance(rep, dict) and rep.get("record_id"):
                    used_stage.setdefault(rep["record_id"], []).append(str(st.get("stage_id")))
    for cl in a.get("claims") or []:
        if isinstance(cl, dict):
            for ref in cl.get("evidence_refs") or []:
                if isinstance(ref, str) and ref.startswith("case.json#"):  # weak: record refs not items
                    pass
            if cl.get("value") is not None:
                for ref in cl.get("evidence_refs") or []:
                    used_claim.setdefault("(claim) " + str(cl.get("claim_id")), []).append(str(ref))
    for g in a.get("gaps") or []:
        if isinstance(g, dict):
            for cw in g.get("existing_work_checked") or []:
                if isinstance(cw, dict) and cw.get("record_id"):
                    used_gap.setdefault(cw["record_id"], []).append(str(g.get("gap_id")))
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["record_id", "title", "year", "type", "venue", "citations", "topics", "used_in_stages",
                "used_in_gaps", "source_ref", "doi"])
    for r in corpus.get("records") or []:
        w.writerow([r.get("record_id"), r.get("title"), r.get("year"), r.get("type") or r.get("type_raw") or "",
                    r.get("venue") or "", r.get("citations") if r.get("citations") is not None else "",
                    "; ".join(r.get("topics_raw") or []), "; ".join(used_stage.get(r.get("record_id"), [])),
                    "; ".join(used_gap.get(r.get("record_id"), [])), r.get("source_ref") or "", r.get("doi") or ""])
    return buf.getvalue()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    a = ap.parse_args()
    work, out = Path(a.work), Path(a.output)
    out.mkdir(parents=True, exist_ok=True)
    manifest = read_json(work / "input_manifest.json", {}) or {}
    corpus, analysis, manifest2, blocks = load_inputs(work)
    manifest = manifest or manifest2
    if not manifest:
        manifest = {"case_id": corpus.get("case_id") or "unknown", "output_contract": {"result": {"kind": "result", "filename": "result.json"}}}
    if corpus.get("records"):
        view = build_view(corpus, analysis or {})
        stats = build_stats(corpus, analysis or {}, view)
    else:
        stats = {"case_id": corpus.get("case_id") or manifest.get("case_id"), "coverage": {}, "year_counts": {},
                 "periods": [], "topics": {}, "growth": {}, "notes": ["corpus.json missing or empty"]}
    validation = run_validation(work)
    if not validation.get("ok") and not (work / "validation.json").exists():
        write_json(work / "validation.json", validation)
    checks = check_claims(stats, analysis or {}) if analysis else []

    cid = manifest.get("case_id") or corpus.get("case_id") or "unknown"
    if not corpus.get("records"):
        status = "failed"
    elif validation.get("ok"):
        status = "ok"
    else:
        status = "partial"
    if analysis and (analysis.get("run_notes") or {}).get("partial"):
        status = "partial" if status == "ok" else status

    report_md = render_report(manifest, corpus, analysis, stats, validation, checks, status=status)

    year_counts_doc = {
        "case_id": cid, "primary_year_field": stats.get("primary_year_field"),
        "alt_year_fields": stats.get("alt_year_fields") or [],
        "year_counts": stats.get("year_counts") or {},
        "by_type": stats.get("by_type") or {},
        "growth": stats.get("growth") or {},
        "periods": [{k: p.get(k) for k in ("id", "label", "start", "end", "count", "delta_vs_prev",
                                           "ratio_vs_prev", "rationale", "record_ids")}
                    for p in stats.get("periods") or []],
        "year_field_discrepancies": stats.get("year_field_discrepancies") or [],
        "coverage": stats.get("coverage") or {},
        "notes": stats.get("notes") or [],
    }
    topic_evolution_doc = {
        "case_id": cid, "term_map": stats.get("term_map") or {},
        "status_rule": stats.get("status_rule"),
        "topics": stats.get("topics") or {},
        "cooccurrence": stats.get("cooccurrence") or [],
        "merge_candidates": stats.get("merge_candidates") or [],
        "unmapped_terms": stats.get("unmapped_terms") or [],
        "open_questions": stats.get("open_questions") or [],
        "gap_matrix": stats.get("gap_matrix") or {},
    }
    cand_map = {s["stage_id"]: s for s in (stats.get("representative_stages") or [])}
    rep_doc = {"case_id": cid, "criteria_vocabulary": ["first_topic", "method_originality", "dataset_or_benchmark",
                                                        "review_of_stage", "long_tail", "high_citation", "boundary_shift",
                                                        "other_non_citation"],
               "stages": []}
    for st in (analysis or {}).get("representative_stages") or []:
        if not isinstance(st, dict):
            continue
        cand = cand_map.get(str(st.get("stage_id"))) or {}
        cinfo = {c["record_id"]: c for c in (cand.get("candidates") or [])}
        reps = []
        for rep in st.get("representatives") or []:
            if isinstance(rep, dict):
                rid = rep.get("record_id")
                c = cinfo.get(rid, {})
                reps.append({"record_id": rid, "title": c.get("title"), "year": c.get("year"), "type": c.get("type"),
                             "citations": c.get("citations"), "citation_rank_in_stage": c.get("citation_rank_in_stage"),
                             "criteria": rep.get("criteria"), "reasons": rep.get("reasons") or rep.get("reason")})
        rep_doc["stages"].append({"stage_id": st.get("stage_id"), "label": st.get("label"),
                                  "start": cand.get("start"), "end": cand.get("end"),
                                  "n_records": cand.get("n_records"), "representatives": reps,
                                  "coverage_note": st.get("coverage_note")})
    gaps_doc = {"case_id": cid, "scope": (analysis or {}).get("scope"),
                "gaps": (analysis or {}).get("gaps") or [],
                "rule": "gap claims are bounded to the searched scope; exclusion evidence is mandatory"}
    claims_doc = {"case_id": cid, "claims": [], "all_matched": all(c["match"] for c in checks) if checks else False}
    for cl, chk in zip((analysis or {}).get("claims") or [], checks):
        item = dict(cl) if isinstance(cl, dict) else {}
        item["computed"] = chk["computed"]
        item["match"] = chk["match"]
        claims_doc["claims"].append(item)
    uncertainties_doc = {
        "case_id": cid,
        "limitations": (analysis or {}).get("limitations") or [],
        "facts_vs_inference": (analysis or {}).get("facts_vs_inference") or {},
        "data_notes": stats.get("notes") or [],
        "missing_years_in_span": (stats.get("coverage") or {}).get("missing_years_in_span") or [],
        "records_without_year": (stats.get("coverage") or {}).get("records_without_year") or [],
        "records_without_citations": (stats.get("coverage") or {}).get("records_without_citations") or [],
        "unmapped_terms": stats.get("unmapped_terms") or [],
        "year_field_discrepancies": stats.get("year_field_discrepancies") or [],
        "conflicts": (analysis or {}).get("conflicts") or [],
        "gap_exhaustiveness": {g.get("gap_id"): g.get("search_exhaustiveness")
                               for g in (analysis or {}).get("gaps") or [] if isinstance(g, dict)},
    }
    evidence_csv = build_evidence_csv(corpus, analysis)

    out_files = {
        "year_counts.json": year_counts_doc,
        "topic_evolution.json": topic_evolution_doc,
        "representative_works.json": rep_doc,
        "gaps.json": gaps_doc,
        "claims.json": claims_doc,
        "uncertainties.json": uncertainties_doc,
    }
    for fname, obj in out_files.items():
        write_json(out / fname, obj)
    write_text(out / "evidence_matrix.csv", evidence_csv)
    write_text(out / "trend_report.md", report_md)

    result = {
        "case_id": cid,
        "status": status,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "summary": (f"{stats.get('coverage', {}).get('n_records_included', 0)} included records, "
                    f"span {stats.get('coverage', {}).get('years_span')}, "
                    f"{stats.get('coverage', {}).get('topic_count', 0)} topics, "
                    f"{len(stats.get('periods') or [])} periods, "
                    f"{(analysis or {}).get('gaps') and len((analysis or {}).get('gaps') or [])} gap claims; "
                    f"validation_ok={validation.get('ok')}"),
        "research_question": (analysis or {}).get("research_question"),
        "scope": (analysis or {}).get("scope"),
        "time_basis": (analysis or {}).get("time_basis"),
        "periods": [{k: p.get(k) for k in ("id", "label", "start", "end", "count", "record_ids")}
                    for p in stats.get("periods") or []],
        "year_counts": stats.get("year_counts") or {},
        "topics": {t: {"total": v.get("total"), "first_year": v.get("first_year"), "last_year": v.get("last_year"),
                       "status": v.get("status")} for t, v in (stats.get("topics") or {}).items()},
        "key_claims": [{"claim_id": c["claim_id"], "text": (cl.get("text") if isinstance(cl, dict) else None),
                        "kind": c["kind"], "value": c["declared"], "computed": c["computed"], "match": c["match"]}
                       for c, cl in zip(checks, (analysis or {}).get("claims") or [])],
        "gaps": [{"gap_id": g.get("gap_id"), "type": g.get("type"), "statement": g.get("statement"),
                  "search_exhaustiveness": g.get("search_exhaustiveness")}
                 for g in (analysis or {}).get("gaps") or [] if isinstance(g, dict)],
        "representative_works": [{"stage_id": s.get("stage_id"),
                                  "records": [r.get("record_id") for r in (s.get("representatives") or []) if isinstance(r, dict)]}
                                 for s in (analysis or {}).get("representative_stages") or [] if isinstance(s, dict)],
        "uncertainties": {"limitations": (analysis or {}).get("limitations") or [],
                          "conflicts_unresolved": sum(1 for c in (analysis or {}).get("conflicts") or []
                                                      if isinstance(c, dict) and "unresolved" in str(c.get("resolution", "")).lower())},
        "validation": {"ok": validation.get("ok"), "n_errors": len(validation.get("errors") or []),
                       "n_warnings": len(validation.get("warnings") or []),
                       "errors": validation.get("errors") or []},
        "sources": {"documents": corpus.get("documents") or [], "records": len(corpus.get("records") or []),
                    "n_blocks": corpus.get("n_blocks", 0),
                    "extraction_errors": corpus.get("extraction_errors") or []},
        "run": {"case_id": cid, "n_records": len(corpus.get("records") or []),
                "n_blocks": corpus.get("n_blocks", 0), "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")},
    }
    write_json(out / "result.json", result)

    # contract mapping
    contract = manifest.get("output_contract") or {}
    artifact_by_kind = {
        "year_counts": year_counts_doc, "topic_evolution": topic_evolution_doc,
        "representative_works": rep_doc, "gaps": gaps_doc, "evidence_matrix": evidence_csv,
        "trend_report": report_md, "uncertainties": uncertainties_doc,
    }
    contract_outputs = {}
    for field, info in contract.items():
        kind = info.get("kind") or "trend_report"
        fname = info.get("filename") or {"year_counts": "year_counts.json", "topic_evolution": "topic_evolution.json",
                                         "representative_works": "representative_works.json", "gaps": "gaps.json",
                                         "evidence_matrix": "evidence_matrix.csv", "trend_report": "trend_report.md",
                                         "uncertainties": "uncertainties.json", "result": "result.json"}.get(kind, "trend_report.md")
        if kind == "result" or fname == "result.json":
            contract_outputs[field] = "result.json"
            continue
        content = artifact_by_kind.get(kind, report_md)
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

    missing = []
    for field, fname in contract_outputs.items():
        p = out / fname
        if not p.exists() or p.stat().st_size == 0:
            missing.append({"field": field, "file": fname})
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
