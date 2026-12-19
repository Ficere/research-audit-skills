#!/usr/bin/env python3
"""Assemble deep-research deliverables under /app/output.

Usage:
    python3 scripts/assemble_outputs.py --input /input --work /app/work --output /app/output

Runs validate_analysis() first and refuses to assemble on errors. Then writes:
  research_report.md, subquestions.json, search_plan.json, screening_log.json/.csv,
  evidence_matrix.json/.csv, claims.json, synthesis.json, conflicts.json, gaps.json,
  proposal.json, source_inventory.json, validation_report.json, run_notes.json,
  result.json (case_id + every output_contract key as a relative path).
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
from pathlib import Path

from common import load_json, now_iso, normalize_space, save_json, save_text, sha256_file, slugify
from validate_evidence import find_quote, validate_analysis

SKILL_VERSION = "1.0.0"


def artifact_for_key(key: str) -> str:
    k = re.sub(r"[^a-z0-9]+", "", key.lower())
    rules = [
        (("result",), "result.json"),
        (("report", "summary", "readme", "notes"), "research_report.md"),
        (("subquestion", "decompos", "questiontree", "tree"), "subquestions.json"),
        (("searchplan", "search", "query", "queries", "protocol"), "search_plan.json"),
        (("screen", "prisma", "inclusion", "exclusion"), "screening_log.json"),
        (("evidence", "matrix"), "evidence_matrix.json"),
        (("claim",), "claims.json"),
        (("synthesis", "conclusion"), "synthesis.json"),
        (("conflict",), "conflicts.json"),
        (("gap", "blank"), "gaps.json"),
        (("proposal", "recommend", "action"), "proposal.json"),
        (("source", "inventory", "attribution", "bibliograph", "reference"), "source_inventory.json"),
        (("validation", "validat", "qc", "check"), "validation_report.json"),
    ]
    for keys, artifact in rules:
        if any(x in k for x in keys):
            return artifact
    return ""


def build_contract_map(brief: dict, work: Path) -> dict[str, dict]:
    keys = brief.get("output_contract_keys", []) or []
    overrides = load_json(work / "contract_overrides.json", default={}) or {}
    hints = brief.get("output_contract_hints", {}) or {}
    out = {}
    for key in keys:
        artifact = overrides.get(key) or artifact_for_key(key)
        if not artifact:
            artifact = "research_report.md" if "report" in key.lower() else ""
        out[key] = {"artifact": artifact, "filename": hints.get(key, "")}
    return out


def locator_str(loc) -> str:
    if not isinstance(loc, dict):
        return ""
    if str(loc.get("type")).lower() == "page":
        return f"p.{loc.get('value')}"
    return str(loc.get("value", ""))


def synthesis_rows(analysis):
    return analysis.get("synthesis", [])


def build_report(brief, analysis, validation, docs, records) -> str:
    L = []
    rq = analysis.get("research_question") or brief.get("research_question", "")
    L.append("# 深度研究报告：综合证据，也说明边界\n")
    L.append(f"- case_id: `{brief.get('case_id','')}`")
    L.append(f"- 研究问题：{normalize_space(rq)}")
    if brief.get("scope"):
        L.append(f"- 范围：{normalize_space(brief.get('scope'))}")
    L.append(f"- 生成时间：{now_iso()}")
    st = "ok" if validation["ok"] else "partial"
    L.append(f"- 状态：**{st}**（校验 {sum(1 for c in validation['checks'] if c['ok'])}/"
             f"{len(validation['checks'])} 通过）\n")

    # 2. subquestions
    L.append("## 1. 问题拆解（可独立检索的子问题）\n")
    L.append("| 子问题 | 类型 | 依赖 | 文本 |")
    L.append("|---|---|---|---|")
    for q in analysis.get("subquestions", []):
        L.append(f"| {q.get('id')} | {q.get('type','')} | "
                 f"{', '.join(q.get('depends_on', []) or []) or '—'} | "
                 f"{normalize_space(q.get('text'))} |")
    L.append("")

    # 3. search plan & screening
    sp = analysis.get("search_plan", {})
    proto = sp.get("protocol", {})
    L.append("## 2. 检索计划与前瞻性筛选协议\n")
    L.append(f"- 预注册协议：{'是' if proto.get('pre_registered') else '否'}"
             f"（{normalize_space(proto.get('registration_note') or proto.get('note') or '')}）")
    L.append(f"- 筛选阶段：{normalize_space(proto.get('screening_stage'))}"
             f"；日期：{normalize_space(proto.get('date') or '')}")
    inc = (analysis.get("screening", {}).get("criteria") or {}).get("inclusion") \
        or brief.get("criteria", {}).get("inclusion", [])
    exc = (analysis.get("screening", {}).get("criteria") or {}).get("exclusion") \
        or brief.get("criteria", {}).get("exclusion", [])
    L.append("- 纳入标准：" + ("；".join(map(normalize_space, inc)) or "（未给出）"))
    L.append("- 排除标准：" + ("；".join(map(normalize_space, exc)) or "（未给出）"))
    L.append("")
    L.append("| 查询 | 子问题 | 查询式 | 来源范围 | 顺序 | 依赖 | 停止条件 |")
    L.append("|---|---|---|---|---|---|---|")
    for q in sp.get("queries", []):
        L.append(f"| {q.get('id')} | {q.get('subquestion_id')} | "
                 f"{normalize_space(q.get('query'))} | {normalize_space(q.get('scope'))} | "
                 f"{q.get('order','')} | {', '.join(q.get('depends_on', []) or []) or '—'} | "
                 f"{normalize_space(q.get('stop_condition'))} |")
    L.append("")
    decs = analysis.get("screening", {}).get("decisions", [])
    incl = [d for d in decs if d.get("decision") == "include"]
    excl = [d for d in decs if d.get("decision") == "exclude"]
    L.append("### 筛选台账（全部记录）\n")
    L.append(f"识别记录 {len(records)} 条 → 纳入 {len(incl)} 条 / 排除 {len(excl)} 条。")
    L.append("")
    L.append("| 记录 | 来源 | 判定 | 标准 | 理由 |")
    L.append("|---|---|---|---|---|")
    rec_by_id = {r["record_id"]: r for r in records}
    for d in decs:
        rid = d.get("record_id")
        L.append(f"| {rid} {normalize_space(rec_by_id.get(rid, {}).get('title', ''))[:70]} | "
                 f"{rec_by_id.get(rid, {}).get('source_id', '')} | {d.get('decision')} | "
                 f"{d.get('criterion','')} | {normalize_space(d.get('reason'))} |")
    L.append("")

    # 4. evidence matrix
    L.append("## 3. 证据矩阵（逐条可回到原文定位）\n")
    L.append("| 证据 | 子问题/结论 | 来源·定位 | 方向 | 强度 | 原文摘录（verbatim） | 解读 |")
    L.append("|---|---|---|---|---|---|---|")
    for e in analysis.get("evidence", []):
        quote = normalize_space(e.get("quote")).replace("|", "/")
        if len(quote) > 260:
            quote = quote[:257] + "…"
        L.append(f"| {e.get('evidence_id')} | {e.get('subquestion_id')} / {e.get('claim_id')} | "
                 f"{e.get('source_id')} {locator_str(e.get('locator'))} | {e.get('direction')} | "
                 f"{e.get('strength')} | {quote} | {normalize_space(e.get('paraphrase'))} |")
    L.append("")

    # 5. conflicts
    L.append("## 4. 冲突证据与处理\n")
    if analysis.get("conflicts"):
        for x in analysis["conflicts"]:
            L.append(f"### {x.get('conflict_id')}（{x.get('subquestion_id')}）")
            L.append(f"- 双方证据：{', '.join(x.get('evidence_ids', []) or [])}")
            for p in x.get("positions", []) or []:
                L.append(f"  - [{p.get('side')}] {p.get('claim_id','')}: "
                         f"{normalize_space(p.get('summary'))}")
            L.append(f"- 处理方式：**{x.get('resolution')}**")
            L.append(f"- 理由：{normalize_space(x.get('resolution_text'))}")
            if x.get("bounds"):
                L.append(f"- 边界：{normalize_space(x.get('bounds'))}")
            L.append("")
    else:
        L.append("未记录冲突（在纳入文献范围内未发现相反方向的证据）。\n")

    # 6. synthesis
    L.append("## 5. 综合结论（逐子问题）\n")
    claims = {c["claim_id"]: c for c in analysis.get("claims", [])}
    for s in synthesis_rows(analysis):
        L.append(f"### {s.get('subquestion_id')} — {s.get('status')}")
        L.append(normalize_space(s.get("text")))
        for cid in s.get("claim_ids", []) or []:
            c = claims.get(cid, {})
            cites = []
            for e in analysis.get("evidence", []):
                if e.get("evidence_id") in (c.get("evidence_ids") or []):
                    cites.append(f"[{e.get('source_id')} {locator_str(e.get('locator'))}]")
            L.append(f"- **{cid}**（{c.get('status')}，{c.get('claim_type')}）"
                     f"{normalize_space(c.get('text'))} {' '.join(cites)}")
        for gid in s.get("gap_ids", []) or []:
            L.append(f"- 缺口：{gid}")
        L.append("")

    # 7. gaps
    L.append("## 6. 研究空白（区分检索缺口与证据缺口）\n")
    if analysis.get("gaps"):
        L.append("| 缺口 | 子问题 | 类型 | 陈述 | 依据 |")
        L.append("|---|---|---|---|---|")
        for g in analysis["gaps"]:
            L.append(f"| {g.get('gap_id')} | {g.get('subquestion_id')} | {g.get('type')} | "
                     f"{normalize_space(g.get('statement'))} | {normalize_space(g.get('basis'))} |")
    else:
        L.append("未记录研究空白。")
    L.append("")

    # 8. proposal
    p = analysis.get("proposal", {})
    L.append("## 7. 有边界的建议\n")
    L.append(f"**{normalize_space(p.get('title'))}**"
             + (f"（{normalize_space(p.get('audience'))}）" if p.get("audience") else ""))
    L.append("")
    for a in p.get("actions", []) or []:
        L.append(f"- {normalize_space(a)}")
    L.append("")
    if p.get("constraints"):
        L.append("| 约束 | 是否满足 | 如何满足 |")
        L.append("|---|---|---|")
        for c in p["constraints"]:
            L.append(f"| {normalize_space(c.get('constraint'))} | "
                     f"{'是' if c.get('respected') else '否'} | {normalize_space(c.get('how'))} |")
        L.append("")
    L.append(f"- 证据支撑的结论：{', '.join(p.get('evidence_claim_ids', []) or [])}")
    L.append("- 不声称（not claimed）：" + ("；".join(
        map(normalize_space, p.get("not_claimed", []) or [])) or "—"))
    L.append(f"- 不确定性：{normalize_space(p.get('uncertainty'))}\n")

    # 9. limitations
    L.append("## 8. 不确定性与限制\n")
    for x in analysis.get("limitations", []) or []:
        L.append(f"- {normalize_space(x)}")
    for s in analysis.get("sources_not_used", []) or []:
        L.append(f"- 未使用来源 {s.get('source_id')}：{normalize_space(s.get('reason'))}")
    if not analysis.get("limitations"):
        L.append("- 未单独列出限制；请结合上文证据强度与边界理解结论。")
    L.append("")

    # 10. sources
    L.append("## 9. 来源清单\n")
    counts = {}
    for e in analysis.get("evidence", []):
        counts[e.get("source_id")] = counts.get(e.get("source_id"), 0) + 1
    L.append("| 来源 | 类型 | 标题 | sha256(12) | 证据条数 |")
    L.append("|---|---|---|---|---|")
    for d in docs:
        L.append(f"| {d['source_id']} | {d['kind']} | {normalize_space(d.get('title'))[:80]} | "
                 f"{d.get('sha256','')[:12]} | {counts.get(d['source_id'], 0)} |")
    L.append("")

    # 11. rerun
    L.append("## 10. 复跑命令\n")
    L.append("```bash")
    L.append("SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input")
    L.append('python3 "$SKILL/scripts/probe_env.py" --work "$W"')
    L.append('python3 "$SKILL/scripts/read_case.py" --input "$I" --work "$W"')
    L.append('python3 "$SKILL/scripts/extract_sources.py" --input "$I" --work "$W"')
    L.append('python3 "$SKILL/scripts/grep_sources.py" --work "$W" --query "<关键词>"')
    L.append('# Agent 写 $W/analysis.json（拆解/检索计划/筛选/证据/冲突/缺口/建议）')
    L.append('python3 "$SKILL/scripts/validate_evidence.py" --work "$W"')
    L.append('python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"')
    L.append("```")
    return "\n".join(L) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    a = ap.parse_args()
    inp, work, out = Path(a.input), Path(a.work), Path(a.output)
    out.mkdir(parents=True, exist_ok=True)

    res = validate_analysis(work)
    for c in res["checks"]:
        if not c["ok"]:
            print(f"[{'FAIL' if c['severity']=='error' else 'WARN'}] {c['id']}: {c['message']}")
    if not res["ok"]:
        print("VALIDATION FAILED:", len(res["errors"]), "errors; refusing to assemble")
        for e in res["errors"]:
            print(" -", e)
        return 1

    brief = load_json(work / "case_brief.json") or {}
    records = load_json(work / "extracted" / "records.json", default=[]) or []
    docs = load_json(work / "extracted" / "documents.json", default=[]) or []
    analysis = load_json(work / "analysis.json") or {}
    extraction = load_json(work / "extracted" / "extraction_report.json", default={}) or {}

    # quotes matched modes
    modes = {}
    for e in analysis.get("evidence", []):
        mode, err = find_quote(docs, e.get("source_id", ""), e.get("quote"), e.get("locator"))
        modes[e.get("evidence_id")] = mode or "unresolved"

    save_json(out / "subquestions.json", {
        "generated_at": now_iso(), "research_question": analysis.get("research_question")
        or brief.get("research_question", ""),
        "subquestions": analysis.get("subquestions", []),
        "dependency_graph": {q.get("id"): q.get("depends_on", []) for q in
                             analysis.get("subquestions", [])},
    })
    save_json(out / "search_plan.json", {
        "generated_at": now_iso(), "search_plan": analysis.get("search_plan", {}),
        "criteria": analysis.get("screening", {}).get("criteria", {}) or brief.get("criteria", {}),
    })
    decs = analysis.get("screening", {}).get("decisions", [])
    rec_by_id = {r["record_id"]: r for r in records}
    screening_rows = []
    for d in decs:
        r = rec_by_id.get(d.get("record_id"), {})
        screening_rows.append({
            "record_id": d.get("record_id"), "title": r.get("title", ""),
            "authors": r.get("authors", ""), "year": r.get("year", ""),
            "venue": r.get("venue", ""), "doi": r.get("doi", ""),
            "source_id": r.get("source_id", ""), "decision": d.get("decision"),
            "criterion": d.get("criterion"), "reason": d.get("reason"),
            "stage": d.get("stage", "full_text"),
        })
    screening_summary = {
        "identified": len(records), "screened": len(decs),
        "included": sum(1 for d in decs if d.get("decision") == "include"),
        "excluded": sum(1 for d in decs if d.get("decision") == "exclude"),
        "exclusion_reasons": {},
    }
    for d in decs:
        if d.get("decision") == "exclude":
            k = str(d.get("criterion") or "unspecified")
            screening_summary["exclusion_reasons"][k] = \
                screening_summary["exclusion_reasons"].get(k, 0) + 1
    save_json(out / "screening_log.json", {
        "generated_at": now_iso(),
        "protocol": analysis.get("search_plan", {}).get("protocol", {}),
        "criteria": analysis.get("screening", {}).get("criteria", {}) or brief.get("criteria", {}),
        "summary": screening_summary, "decisions": screening_rows,
    })
    buf = io.StringIO()
    w = csv.writer(buf)
    cols = ["record_id", "title", "authors", "year", "venue", "doi", "source_id",
            "decision", "criterion", "reason", "stage"]
    w.writerow(cols)
    for row in screening_rows:
        w.writerow([row.get(c, "") for c in cols])
    save_text(out / "screening_log.csv", buf.getvalue())

    ev_rows = []
    for e in analysis.get("evidence", []):
        r = rec_by_id.get(e.get("record_id"), {})
        ev_rows.append({
            "evidence_id": e.get("evidence_id"), "subquestion_id": e.get("subquestion_id"),
            "claim_id": e.get("claim_id"), "record_id": e.get("record_id"),
            "source_id": e.get("source_id"), "source_title": r.get("title", ""),
            "locator": e.get("locator"), "locator_text": locator_str(e.get("locator")),
            "quote": e.get("quote"), "quote_match": modes.get(e.get("evidence_id")),
            "paraphrase": e.get("paraphrase"), "direction": e.get("direction"),
            "evidence_type": e.get("evidence_type"), "strength": e.get("strength"),
            "applies_to": e.get("applies_to", ""), "limits": e.get("limits", ""),
        })
    save_json(out / "evidence_matrix.json", {
        "generated_at": now_iso(), "rows": ev_rows,
        "summary": {
            "evidence": len(ev_rows),
            "by_direction": {d: sum(1 for x in ev_rows if x["direction"] == d)
                             for d in ("supports", "contradicts", "context")},
            "by_strength": {s: sum(1 for x in ev_rows if x["strength"] == s)
                            for s in ("high", "medium", "low")},
            "exact_quotes": sum(1 for x in ev_rows if x["quote_match"] == "exact"),
            "normalized_quotes": sum(1 for x in ev_rows if x["quote_match"] == "loose"),
        },
    })
    buf = io.StringIO()
    w = csv.writer(buf)
    ecols = ["evidence_id", "subquestion_id", "claim_id", "record_id", "source_id",
             "source_title", "locator_text", "direction", "evidence_type", "strength",
             "quote", "paraphrase", "quote_match"]
    w.writerow(ecols)
    for row in ev_rows:
        w.writerow([row.get(c, "") for c in ecols])
    save_text(out / "evidence_matrix.csv", buf.getvalue())

    claims = analysis.get("claims", [])
    save_json(out / "claims.json", {"generated_at": now_iso(), "claims": claims})
    save_json(out / "synthesis.json", {
        "generated_at": now_iso(),
        "research_question": analysis.get("research_question") or brief.get(
            "research_question", ""),
        "by_subquestion": analysis.get("synthesis", []),
        "claims": claims,
    })
    save_json(out / "conflicts.json", {"generated_at": now_iso(),
                                       "conflicts": analysis.get("conflicts", []),
                                       "policy": "each conflict lists both supporting and "
                                                 "contradicting evidence and a bounded "
                                                 "resolution with reasoning"})
    save_json(out / "gaps.json", {"generated_at": now_iso(),
                                  "gaps": analysis.get("gaps", []),
                                  "policy": "search_gap = queries/sources could not cover; "
                                            "evidence_gap = included evidence is insufficient"})
    save_json(out / "proposal.json", {"generated_at": now_iso(),
                                      "proposal": analysis.get("proposal", {}),
                                      "case_constraints": brief.get("constraints", [])})

    # source inventory with evidence usage
    used = {}
    for e in analysis.get("evidence", []):
        used.setdefault(e.get("source_id"), []).append(e.get("evidence_id"))
    inv = []
    for s in brief.get("sources", []):
        doc = next((d for d in docs if d["source_id"] == s["source_id"]), {})
        inv.append({
            "source_id": s["source_id"], "path": s["path"], "kind": s["kind"],
            "bytes": s["bytes"], "sha256": s["sha256"], "title": doc.get("title", s.get("title")),
            "blocks": len(doc.get("blocks", [])), "pages": doc.get("page_count"),
            "records": [r["record_id"] for r in records
                        if r.get("source_id") == s["source_id"]],
            "evidence_ids": used.get(s["source_id"], []),
        })
    save_json(out / "source_inventory.json", {"generated_at": now_iso(), "sources": inv,
                                              "attribution_rule": "every evidence row carries "
                                              "source_id + record_id + block/page locator + "
                                              "verbatim quote"})

    save_json(out / "validation_report.json", res)
    run_notes = {
        "generated_at": now_iso(), "skill": "deep-research-literature-evidence",
        "skill_version": SKILL_VERSION, "case_id": brief.get("case_id", ""),
        "status": "ok", "extraction": extraction.get("warnings", []),
        "limitations": analysis.get("limitations", []),
        "stats": res.get("stats", {}),
    }
    save_json(out / "run_notes.json", run_notes)

    report = build_report(brief, analysis, res, docs, records)
    save_text(out / "research_report.md", report)

    result = {
        "case_id": brief.get("case_id", ""),
        "status": "ok",
        "research_question": analysis.get("research_question") or brief.get(
            "research_question", ""),
        "summary": {
            "subquestions": len(analysis.get("subquestions", [])),
            "queries": len(analysis.get("search_plan", {}).get("queries", [])),
            "records_screened": len(decs),
            "records_included": screening_summary["included"],
            "records_excluded": screening_summary["excluded"],
            "evidence": len(ev_rows),
            "claims": len(claims),
            "conflicts": len(analysis.get("conflicts", [])),
            "gaps": len(analysis.get("gaps", [])),
            "validation": "pass",
        },
        "sources": [{"source_id": s["source_id"], "path": s["path"], "sha256": s["sha256"]}
                    for s in brief.get("sources", [])],
        "uncertainty": {
            "conflicts": [{"conflict_id": x.get("conflict_id"), "resolution": x.get("resolution"),
                           "bounds": x.get("bounds", "")} for x in analysis.get("conflicts", [])],
            "gaps": [{"gap_id": g.get("gap_id"), "type": g.get("type"),
                      "statement": g.get("statement")} for g in analysis.get("gaps", [])],
            "limitations": analysis.get("limitations", []),
            "not_claimed": analysis.get("proposal", {}).get("not_claimed", []),
        },
        "limitations": analysis.get("limitations", []) or [
            "evidence limited to the sources provided in /input; no external search performed"],
        "run": {"generated_at": now_iso(), "skill_version": SKILL_VERSION,
                "scripts": ["probe_env.py", "read_case.py", "extract_sources.py",
                            "grep_sources.py", "validate_evidence.py", "assemble_outputs.py"]},
    }
    cmap = build_contract_map(brief, work)
    for key, spec in cmap.items():
        artifact = spec["artifact"]
        fname = spec["filename"] or f"{slugify(key)}.json"
        if artifact and (out / artifact).is_file():
            if fname and fname != artifact:
                if not (out / fname).is_file():
                    (out / fname).write_bytes((out / artifact).read_bytes())
                result[key] = fname
            else:
                result[key] = artifact
        else:
            extra = {"key": key, "case_id": brief.get("case_id", ""),
                     "summary": result["summary"],
                     "artifacts": [p.name for p in sorted(out.iterdir()) if p.is_file()]}
            save_json(out / fname, extra)
            result[key] = fname
    save_json(out / "result.json", result)

    missing = []
    for key in brief.get("output_contract_keys", []) or []:
        if key not in result or not (out / str(result[key])).is_file():
            missing.append(f"{key}->{result.get(key)}")
    for f in ("result.json", "research_report.md", "subquestions.json", "search_plan.json",
              "screening_log.json", "evidence_matrix.json", "claims.json", "synthesis.json",
              "conflicts.json", "gaps.json", "proposal.json", "source_inventory.json",
              "validation_report.json", "run_notes.json"):
        if not (out / f).is_file() or (out / f).stat().st_size == 0:
            missing.append(f)
    if missing:
        print("ASSEMBLE FAILED: missing/empty:", missing)
        return 1
    print("ASSEMBLED:", out, "| files:", len(list(out.rglob('*'))),
          "| status:", result["status"])
    print("CONTRACT:", {k: result.get(k) for k in (brief.get("output_contract_keys") or [])})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
