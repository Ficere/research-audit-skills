#!/usr/bin/env python3
"""assemble_outputs.py — assemble the final search deliverables in /app/output.

Always writes: research_question.json, term_expansion.json, query_plan.json, records.json,
screening.json, screening.csv, evidence.json, coverage.json, stopping.json, conflicts.json,
search_report.md, result.json. Every output_contract field is mapped to a file and stored
in result.json (value = relative path).
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import searchlib as L

CSV_COLS = ["record_id", "primary_id", "title", "year", "venue", "study_type", "decision",
            "decision_code", "score", "concept_coverage", "title_coverage", "subquestions",
            "evidence_role", "stance", "sample_size", "fixture", "retracted", "matched_terms",
            "n_hits", "best_rank", "flags"]


def safe_rel(target: str) -> str:
    t = (target or "").replace("\\", "/").lstrip("/")
    parts = [p for p in t.split("/") if p not in ("", ".", "..")]
    return "/".join(parts) if parts else "artifact.json"


def map_contract(key: str, target: str) -> str:
    k = (key + " " + Path(target or "").name).lower()
    ext = Path(target or "").suffix.lower()
    if any(w in k for w in ("conflict", "disagree", "opinion", "controvers")):
        return "conflicts"
    if any(w in k for w in ("stopping", "stop_", "stop", "iterat", "marginal")):
        return "stopping"
    if any(w in k for w in ("coverage", "gap", "saturat")):
        return "coverage"
    if any(w in k for w in ("term", "expansion", "synonym", "vocab", "glossary")):
        return "term_expansion"
    if any(w in k for w in ("query", "search_plan", "strategy", "plan")):
        return "query_plan"
    if any(w in k for w in ("question", "decomp", "breakdown", "subquestion", "aspect")):
        return "research_question"
    if any(w in k for w in ("screen", "decision", "candidate", "screening")):
        return "screening_csv" if ext == ".csv" else "screening"
    if any(w in k for w in ("record", "literature", "works", "corpus", "retriev")):
        return "records"
    if ext == ".csv":
        return "screening_csv"
    if ext == ".md" or any(w in k for w in ("report", "summary", "说明")):
        return "report"
    if any(w in k for w in ("evidence", "support")):
        return "evidence"
    return "evidence"


def screening_csv(records) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(CSV_COLS)
    for r in records:
        w.writerow([
            r.get("record_id", ""), r.get("primary_id", ""), r.get("title", ""), r.get("year") or "",
            r.get("venue", ""), r.get("study_type", ""), r.get("decision", ""), r.get("decision_code", ""),
            r.get("score", ""), r.get("concept_coverage", ""), r.get("title_coverage", ""),
            ";".join(r.get("subquestions") or []), r.get("evidence_role", ""), r.get("stance", ""),
            r.get("sample_size") if r.get("sample_size") is not None else "", str(bool(r.get("fixture"))).lower(),
            str(bool(r.get("retracted"))).lower(), ";".join(r.get("matched_terms", [])[:8]),
            r.get("n_hits", ""), r.get("best_rank") or "", ";".join(r.get("flags") or []),
        ])
    return buf.getvalue()


def render_report(case_id, breakdown, terms_doc, plan, records, screening, evidence, coverage,
                  stopping, conflicts, result) -> str:
    out = []
    qs = breakdown.get("questions") or []
    subs = breakdown.get("subquestions") or []
    constraints = breakdown.get("constraints") or {}
    counts = screening.get("counts") or {}
    totals = coverage.get("totals") or {}
    out.append("# 科研问题驱动检索报告")
    out.append("")
    out.append("- case_id: `%s`" % case_id)
    out.append("- 状态: **%s**" % result["status"])
    out.append("- 研究问题: %s" % (" ｜ ".join(qs) if qs else "(未找到问题，需在 question_breakdown.json 中补充)"))
    out.append("- 约束: 年份窗口 %s–%s；必须设计 %s；证据要求: %s" % (
        constraints.get("year_from") or "-", constraints.get("year_to") or "-",
        ", ".join(L.as_list(constraints.get("required_designs"))) or "-",
        str(constraints.get("evidence_requirement") or "每 must 子问题 ≥2 篇独立记录")[:100]))
    out.append("- 范围: 仅 /input 保留快照（%d 个数据文件，%d 条去重记录）；不联网、不声称全局召回" % (
        len(plan.get("databases") or []), counts.get("total_records", len(records))))
    out.append("- 结果: 总 %d 条记录被逐条筛选（include %d / maybe %d / exclude %d）；子问题 %d 个（covered %d / partial %d / gap %d）；未解决冲突 %d 个" % (
        counts.get("total_records", len(records)), counts.get("include", 0), counts.get("maybe", 0),
        counts.get("exclude", 0), len(subs), totals.get("covered", 0), totals.get("partially_covered", 0),
        totals.get("gap", 0), conflicts.get("n_conflicts", 0)))
    out.append("")

    out.append("## 1. 问题拆解")
    out.append("")
    out.append("| 子问题 | facet | 优先级 | 证据要求 | 拆解方式 |")
    out.append("|---|---|---|---|---|")
    for s in subs:
        out.append("| %s: %s | %s | %s | %s | %s |" % (
            s["subquestion_id"], s["text"].replace("|", "\\|")[:150], s.get("facet", ""),
            s.get("priority", ""), str(s.get("evidence_requirement", "")).replace("|", "\\|")[:80],
            s.get("source", "")))
    out.append("")
    out.append("概念: " + "；".join("%s=%s" % (c["concept_id"], c["name"]) for c in
                                 (terms_doc.get("concepts") or [])) + "。")
    if breakdown.get("assumptions"):
        out.append("")
        out.append("假设与待确认: " + "；".join(breakdown["assumptions"]))
    out.append("")

    out.append("## 2. 术语扩展与查询计划")
    out.append("")
    out.append("| 概念 | 变体数 | 变体（来源） |")
    out.append("|---|---|---|")
    for c in terms_doc.get("concepts", []):
        vs = "; ".join("%s[%s]" % (v["term"], v["source"]) for v in c["variants"][:8])
        out.append("| %s %s | %d | %s |" % (c["concept_id"], c["name"], c["n_variants"], vs))
    out.append("")
    out.append("查询计划（实际提供的查询输入不重写；planned 查询为可执行的布尔模板）:")
    out.append("")
    out.append("| round | 目标 | 查询数(provided/planned) |")
    out.append("|---|---|---|")
    for r in plan.get("rounds", []):
        out.append("| %s | %s | %d (%d/%d) |" % (r["round"], r.get("objective", ""),
                                                len(r.get("query_ids", [])), r.get("provided", 0),
                                                r.get("planned", 0)))
    out.append("")
    out.append("| query_id | 来源 | 数据库 | 子问题 | 查询式 | 命中(unique/incl+may) | precision |")
    out.append("|---|---|---|---|---|---|---|")
    for q in (plan.get("queries") or [])[:60]:
        hit = q.get("unique_records", 0)
        out.append("| %s | %s | %s | %s | %s | %d/%d | %s |" % (
            q["query_id"], "provided" if q.get("provided") else "planned", q.get("database", ""),
            q.get("subquestion_id", ""), str(q.get("query_string", "")).replace("|", "\\|")[:120],
            hit, q.get("include", 0) + q.get("maybe", 0), q.get("precision", 0)))
    dead = [q["query_id"] for q in plan.get("queries", []) if q.get("produced_no_records")]
    out.append("")
    out.append("无命中的查询: %s；未映射到子问题的 provided 查询: %s" % (
        ", ".join(dead) or "无", ", ".join(q["query_id"] for q in plan.get("queries", [])
                                           if q.get("mapping_basis") == "unmapped") or "无"))
    out.append("")

    out.append("## 3. 全记录筛选结果")
    out.append("")
    out.append("每条去重记录都被筛过一遍（含重复导出合并说明）；include/maybe 都带匹配概念、子问题与来源定位。")
    out.append("")
    out.append("### 3.1 纳入（include）")
    out.append("")
    out.append("| 记录 | 年份 | 类型 | 角色 | 子问题 | 分数 | 匹配概念 | 立场 | 关键句/声称 |")
    out.append("|---|---|---|---|---|---|---|---|---|")
    for r in records:
        if r["decision"] != "include":
            continue
        out.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            (r.get("title") or "").replace("|", "\\|")[:90], r.get("year") or "-",
            r.get("study_type") or r.get("study_type_class") or "-", r.get("evidence_role", ""),
            ",".join(r.get("subquestions") or []) or "-", r.get("score", ""),
            ", ".join((r.get("concept_hits") or {}).keys()) or "-", r.get("stance", "unknown"),
            (r.get("claim") or r.get("stance_text") or r.get("evidence_span") or "").replace("|", "\\|")[:160]))
    out.append("")
    out.append("### 3.2 可能相关（maybe，需全文/元数据确认）")
    out.append("")
    for r in records:
        if r["decision"] == "maybe":
            out.append("- %s（%s；%s）— %s" % (
                (r.get("title") or "").replace("|", "\\|")[:110], r.get("year") or "-",
                r.get("decision_code"), "; ".join(x.get("code") for x in r.get("reasons", [])[:4])))
    if not any(r["decision"] == "maybe" for r in records):
        out.append("（无）")
    out.append("")
    out.append("### 3.3 排除（exclude）及理由")
    out.append("")
    by_code = {}
    for r in records:
        if r["decision"] == "exclude":
            by_code.setdefault(r.get("decision_code") or "unknown", []).append(r)
    for code, rs in sorted(by_code.items()):
        out.append("- `%s`（%d 条）: %s" % (code, len(rs), "; ".join(
            (r.get("title") or r.get("record_id"))[:70] for r in rs[:6])))
    if not by_code:
        out.append("（无）")
    out.append("")
    dups = screening.get("duplicates") or []
    out.append("### 3.4 重复导出合并")
    out.append("")
    if dups:
        for d in dups[:20]:
            out.append("- %s（%d 份导出合并；命中: %s）" % (
                (d.get("title") or "").replace("|", "\\|")[:90], d.get("n_raw", 0),
                "; ".join("%s@%s#%s" % (h.get("query_id") or "-", h.get("file"), h.get("pointer"))
                          for h in d.get("hits", [])[:6])))
    else:
        out.append("（无重复导出）")
    out.append("")
    out.append("### 3.5 输入夹具（input fixture）")
    out.append("")
    fixtures = [r for r in records if r.get("fixture")]
    if fixtures:
        for r in fixtures:
            out.append("- %s — 标注: %s（作为输入夹具保留，不作为金标准）" % (
                (r.get("title") or r.get("record_id"))[:100], "; ".join(r.get("fixture_notes") or ["fixture"])))
    else:
        out.append("（无）")
    out.append("")

    out.append("## 4. 子问题证据覆盖")
    out.append("")
    out.append("| 子问题 | 状态 | include | maybe | 直接证据 | 反证 | 满足? | 缺口 | 下一轮查询 |")
    out.append("|---|---|---|---|---|---|---|---|---|")
    for c in coverage.get("subquestions", []):
        out.append("| %s | %s | %d | %d | %d | %d | %s | %s | %s |" % (
            c["subquestion_id"], c["status"], c["included"], c["maybe"], c["direct_evidence"],
            c["counter_evidence"], "yes" if c["satisfied"] else "no",
            "; ".join(c["gaps"]).replace("|", "\\|")[:150] or "-",
            "; ".join(c["next_queries"]).replace("|", "\\|")[:150] or "-"))
    out.append("")
    out.append("缺口汇总: %s" % (json.dumps([g["subquestion_id"] for g in coverage.get("gaps", [])], ensure_ascii=False)))
    out.append("")

    out.append("## 5. 冲突与不确定性")
    out.append("")
    if conflicts.get("conflicts"):
        for c in conflicts["conflicts"]:
            a, b = c["sides"]["a"], c["sides"]["b"]
            out.append("### %s（%s%s）" % (c["conflict_id"], c["type"], "，input fixture" if c.get("fixture") else ""))
            out.append("")
            out.append("- 子问题: %s" % ", ".join(c.get("subquestion_ids") or []) or "-")
            out.append("- A: %s（%s, %s, stance=%s, N=%s）— %s" % (
                (a.get("title") or "").replace("|", "\\|")[:100], a.get("year") or "-",
                a.get("study_type_class"), a.get("stance"), a.get("sample_size") or "-",
                (a.get("claim") or "")[:140]))
            out.append("- B: %s（%s, %s, stance=%s, N=%s）— %s" % (
                (b.get("title") or "").replace("|", "\\|")[:100], b.get("year") or "-",
                b.get("study_type_class"), b.get("stance"), b.get("sample_size") or "-",
                (b.get("claim") or "")[:140]))
            out.append("- 定位: A=%s#%s ； B=%s#%s" % (
                a["locator"].get("file"), a["locator"].get("pointer"),
                b["locator"].get("file"), b["locator"].get("pointer")))
            out.append("- 处理: **未自动裁决**；需要人工复核/更多证据（%s）" % "；".join(c.get("what_would_resolve", [])[:3]))
            out.append("")
    else:
        out.append("未检测到显式对立的立场；这不等于证据一致。")
    out.append("")

    out.append("## 6. 停止判断与人工接管")
    out.append("")
    out.append("- 全局决策: **%s**；需要人工复核: %s" % (
        stopping.get("global", {}).get("decision"), stopping.get("global", {}).get("human_review_required")))
    out.append("- 依据: " + "；".join(stopping.get("global", {}).get("reasons", [])))
    out.append("- 预算: max_queries=%s，provided=%s，remaining=%s" % (
        stopping.get("budget", {}).get("max_queries"), stopping.get("budget", {}).get("provided_queries"),
        stopping.get("budget", {}).get("remaining")))
    out.append("")
    out.append("| 轮次 | 查询数 | 命中记录 | 新记录 | 新纳入 | 边际收益 |")
    out.append("|---|---|---|---|---|---|")
    for it in stopping.get("iterations", []):
        out.append("| %s | %s | %s | %s | %s | %s |" % (
            it["round"], it["queries"], it.get("records_hit", "-"), it["new_unique_records"],
            it["new_included_records"], it["marginal_yield"]))
    out.append("")
    out.append("| 子问题 | 状态 | 决策 | 理由 |")
    out.append("|---|---|---|---|")
    for s in stopping.get("subquestions", []):
        out.append("| %s | %s | %s | %s |" % (s["subquestion_id"], s["status"], s["decision"], s["rationale"]))
    out.append("")

    out.append("## 7. 限制与可复现")
    out.append("")
    out.append("- 仅评估 /input 中保留的快照与题目自带的查询输入；不执行实时数据库检索，不声称全局召回或最新性。")
    out.append("- 子问题拆解/概念提取在缺少 case 提示时按确定性规则生成，需人工核对；术语扩展的规则生成变体标记 verified=false，可能存在歧义缩写。")
    out.append("- 筛选基于标题/摘要/声称文本与规则分数，是筛查代理而非人工全文判断；maybe 需全文确认。")
    out.append("- 冲突检测只基于显式 stance/claim 字段与规则分类；未检测到冲突不代表证据一致。input fixture 仅作为输入夹具保留，不作金标准。")
    out.append("- 提取的样本量/研究类型来自显式字段或摘要正则（extraction 字段标注来源）；不补造数字。")
    out.append("- 复现: `python3 scripts/run_all.py --input /input --work /app/work --output /app/output`；输入文件 sha256 与查询上下文见 `evidence.json`/`query_plan.json`/`records.json`。")
    out.append("")
    return "\n".join(out) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    a = ap.parse_args()
    w, out = Path(a.work), Path(a.output)
    L.ensure_dir(out)
    case_summary = L.read_json(w / "case_summary.json") or {}
    breakdown = L.read_json(w / "question_breakdown.json") or {}
    terms_doc = L.read_json(w / "term_expansion.json") or {}
    plan_draft = L.read_json(w / "query_plan_draft.json") or {}
    records_doc = L.read_json(w / "records.json") or {}
    screening = L.read_json(w / "screening.json") or {}
    coverage = L.read_json(w / "coverage.json") or {}
    stopping = L.read_json(w / "stopping.json") or {}
    conflicts = L.read_json(w / "conflicts.json") or {}
    perf = L.read_json(w / "query_performance.json") or {}
    records = screening.get("records") or []
    case_id = breakdown.get("case_id") or case_summary.get("case_id") or "unknown"
    counts = screening.get("counts") or {}
    totals = coverage.get("totals") or {}
    subs = breakdown.get("subquestions") or []

    # merge query plan + performance
    perf_by_q = {p["query_id"]: p for p in perf.get("queries", [])}
    plan_queries = []
    for q in plan_draft.get("queries") or []:
        qq = dict(q)
        p = perf_by_q.get(q["query_id"])
        if p:
            for k in ("raw_hits", "unique_records", "include", "maybe", "exclude", "precision",
                      "produced_no_records"):
                qq[k] = p[k]
        plan_queries.append(qq)
    query_plan = dict(plan_draft)
    query_plan.update({
        "schema": "research-query-plan/1.0", "queries": plan_queries,
        "performance": {"by_database": perf.get("by_database", {}), "by_round": perf.get("by_round", []),
                        "totals": perf.get("totals", {}), "notes": perf.get("notes", [])},
    })

    # evidence per subquestion
    ev_subs = []
    for c in coverage.get("subquestions", []):
        sid = c["subquestion_id"]
        recs = [r for r in records if sid in (r.get("subquestions") or [])]
        inc = [r for r in recs if r["decision"] == "include"]
        may = [r for r in recs if r["decision"] == "maybe"]

        def item(r):
            prov = (r.get("provenance") or [])[:3]
            return {
                "record_id": r["record_id"], "primary_id": r.get("primary_id", ""),
                "title": r.get("title", ""), "year": r.get("year"),
                "study_type": r.get("study_type") or r.get("study_type_class", ""),
                "evidence_role": r.get("evidence_role", ""), "decision": r["decision"],
                "stance": r.get("stance", "unknown"),
                "claim": (r.get("claim") or r.get("stance_text") or "")[:300],
                "matched_terms": r.get("matched_terms", [])[:10],
                "score": r.get("score"), "fixture": bool(r.get("fixture")),
                "retracted": bool(r.get("retracted")),
                "query_ids": r.get("query_ids", []), "databases": r.get("databases", []),
                "locator": {"file": prov[0].get("file", ""), "pointer": prov[0].get("pointer", ""),
                            "query_id": prov[0].get("query_id", ""), "database": prov[0].get("database", "")}
                if prov else {},
            }

        ev_subs.append({
            "subquestion_id": sid, "question": c.get("question", ""), "facet": c.get("facet", ""),
            "priority": c.get("priority", "should"), "status": c.get("status"),
            "satisfied": c.get("satisfied"), "included": [item(r) for r in inc],
            "maybe": [item(r) for r in may], "gaps": c.get("gaps", []),
            "next_queries": c.get("next_queries", []),
            "concept_coverage": {"covered": c.get("concepts_covered", []), "missing": c.get("missing_concepts", [])},
        })
    # known-paper coverage
    known_cov = []
    known = plan_draft.get("known_papers") or []
    rec_by_id = {r["record_id"]: r for r in records}
    for kn in known:
        match = None
        for r in records:
            if kn.get("doi") and L.norm_doi(kn["doi"]) in (r.get("ids") or {}).get("doi", []):
                match = r
                break
            if kn.get("title") and L.title_core(kn["title"]) == L.title_core(r.get("title") or ""):
                match = r
                break
        known_cov.append({
            "title": kn.get("title", ""), "doi": kn.get("doi", ""),
            "status": (match["decision"] if match else "not_retrieved"),
            "record_id": match["record_id"] if match else None,
            "evidence_role": match.get("evidence_role") if match else None,
            "note": "case-provided known paper; status is the screening decision" if match else
                    "not found in the retained snapshot — a coverage gap, not evidence of absence",
        })
    by_role = {}
    for r in records:
        by_role.setdefault(r.get("evidence_role", "unknown"), []).append(r["record_id"])
    evidence = {
        "schema": "research-evidence/1.0", "case_id": case_id,
        "subquestions": ev_subs,
        "known_papers": known_cov,
        "records_by_role": by_role,
        "totals": {"included": counts.get("include", 0), "maybe": counts.get("maybe", 0),
                   "exclude": counts.get("exclude", 0)},
    }

    # status
    must = [c for c in coverage.get("subquestions", []) if c.get("priority") == "must"]
    if not records or not subs:
        status = "failed"
    elif counts.get("include", 0) == 0 or any((not c.get("satisfied")) for c in must):
        status = "partial"
    elif stopping.get("global", {}).get("decision") in ("escalate_gap_or_budget",):
        status = "partial"
    else:
        status = "ok"

    # records output
    records_out = {"schema": "research-records/1.0", "case_id": case_id,
                   "counts": records_doc.get("counts", {}), "records": records}
    screening_out = {"schema": "research-screening/1.0", "case_id": case_id,
                     "counts": counts, "by_subquestion": screening.get("by_subquestion", {}),
                     "rules": screening.get("rules", {}), "duplicates": screening.get("duplicates", []),
                     "records": records}
    result_stub = {"status": status}
    report = render_report(case_id, breakdown, terms_doc, query_plan, records, screening_out, evidence,
                           coverage, stopping, conflicts, result_stub)
    files_written = []

    def put(rel, content):
        p = out / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, str):
            p.write_text(content, encoding="utf-8")
        else:
            L.write_json(p, content)
        files_written.append(rel)

    put("research_question.json", breakdown)
    put("term_expansion.json", terms_doc)
    put("query_plan.json", query_plan)
    put("records.json", records_out)
    put("screening.json", screening_out)
    put("screening.csv", screening_csv(records))
    put("evidence.json", evidence)
    put("coverage.json", coverage)
    put("stopping.json", stopping)
    put("conflicts.json", conflicts)
    put("search_report.md", report)

    arts = {
        "research_question": lambda: breakdown, "term_expansion": lambda: terms_doc,
        "query_plan": lambda: query_plan, "records": lambda: records_out,
        "screening": lambda: screening_out, "screening_csv": lambda: screening_csv(records),
        "evidence": lambda: evidence, "coverage": lambda: coverage, "stopping": lambda: stopping,
        "conflicts": lambda: conflicts, "report": lambda: report,
    }
    contract = case_summary.get("output_contract") or {}
    contract_map = {}
    for key, target in contract.items():
        rel = safe_rel(target if target else (key if "." in key else key + ".json"))
        art = map_contract(key, rel)
        put(rel, arts[art]())
        contract_map[key] = rel

    summary_text = ("Question decomposed into %d subquestion(s); %d unique records screened "
                    "(%d include / %d maybe / %d exclude) from %d provided query input(s); "
                    "%d/%d subquestions covered; %d unresolved conflict(s); stopping=%s." % (
                        len(subs), len(records), counts.get("include", 0), counts.get("maybe", 0),
                        counts.get("exclude", 0), plan_draft.get("budget", {}).get("provided_queries", 0),
                        totals.get("covered", 0), len(subs), conflicts.get("n_conflicts", 0),
                        stopping.get("global", {}).get("decision", "unknown")))
    result = {
        "case_id": case_id, "status": status, "summary": summary_text,
        "counts": {"records": len(records), "include": counts.get("include", 0),
                   "maybe": counts.get("maybe", 0), "exclude": counts.get("exclude", 0),
                   "subquestions": len(subs), "covered": totals.get("covered", 0),
                   "conflicts": conflicts.get("n_conflicts", 0)},
        "stopping": stopping.get("global", {}),
        "contract": contract_map, "files": sorted(set(files_written + ["result.json"])),
        "limitations": [
            "Only the retained /input snapshot and provided query inputs were evaluated; no live database search.",
            "Subquestion decomposition and concept extraction are deterministic heuristics unless provided by the case; review them.",
            "Rule-generated term variants are marked verified=false; ambiguous abbreviations may add noise.",
            "Screening is an abstract-level screening proxy; maybe records need full-text confirmation.",
            "Conflict detection depends on explicit stance/claim fields; absence of detected conflict is not consistency.",
        ],
        "run": {"skill": "research-question-search", "generated_at": L.now_iso(),
                "workflow": ["probe_env.py", "read_case.py", "decompose_question.py", "collect_results.py",
                             "screen_records.py", "assess_results.py", "assemble_outputs.py", "validate_output.py"]},
    }
    for k, v in contract_map.items():
        result[k] = v
    L.write_json(out / "result.json", result)
    print("ASSEMBLE status=%s records=%d include=%d maybe=%d exclude=%d subs=%d covered=%d conflicts=%d files=%d contract=%s" % (
        status, len(records), counts.get("include", 0), counts.get("maybe", 0),
        counts.get("exclude", 0), len(subs), totals.get("covered", 0),
        conflicts.get("n_conflicts", 0), len(result["files"]), ",".join(contract_map.keys()) or "-"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
