#!/usr/bin/env python3
"""Assemble the research-topic / novelty assessment deliverables."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from assesslib import now_iso, read_json, sha256_file, write_json, write_text  # noqa: E402

HINTS = [
    ("report", "novelty_assessment_report.md"), ("评估报告", "novelty_assessment_report.md"),
    ("question", "question_definition.json"), ("问题", "question_definition.json"),
    ("screen", "screening.json"), ("筛选", "screening.json"),
    ("comparison", "comparison_matrix.json"), ("矩阵", "comparison_matrix.json"),
    ("novelty", "novelty_claims.json"), ("创新", "novelty_claims.json"),
    ("feasib", "feasibility.json"), ("可行", "feasibility.json"),
    ("conflict", "conflicts.json"), ("冲突", "conflicts.json"),
    ("coverage", "coverage.json"), ("覆盖", "coverage.json"),
    ("gap", "gaps.json"), ("空白", "gaps.json"),
    ("evidence", "evidence_matrix.json"), ("证据", "evidence_matrix.json"),
    ("result", "result.json"),
]
COVERAGE = ["question_definition", "search_coverage", "evidence_backlink",
            "conflict_evidence", "synthesis", "research_gap"]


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
    plan = read_json(work / "assessment.json", {}) or {}
    manifest = read_json(work / "input_manifest.json", {}) or {}
    recs = read_json(work / "records.json", {}) or {}
    env = read_json(work / "env_snapshot.json", {}) or {}
    facts = read_json(work / "facts.json", {}) or {}
    records = recs.get("records", [])
    case_id = plan.get("case_id") or manifest.get("case_id") or "unknown-case"
    qd = plan.get("question_decomposition") or {}
    scr = plan.get("screening") or {}
    cm = plan.get("comparison_matrix") or []
    nw = plan.get("nearest_works") or []
    nc = plan.get("novelty_claims") or []
    fe = plan.get("feasibility") or {}
    cf = plan.get("conflicts") or []
    gaps = plan.get("gaps") or []
    cov = plan.get("coverage") or {}
    uncertainties = plan.get("uncertainties") or []
    limitations = plan.get("limitations") or []

    coverage_ok = all((cov.get(k) or {}).get("status") == "covered" for k in COVERAGE)
    unclear_claims = sum(1 for c in nc if c.get("status") == "unclear")
    fv = fe.get("verdict")
    if not plan or not records:
        status = "failed"
    elif coverage_ok and fv in ("feasible", "conditionally_feasible", "infeasible") and unclear_claims == 0:
        status = "ok"
    else:
        status = "partial"

    # ---- JSON deliverables ----
    write_json(out / "question_definition.json", {
        "case_id": case_id, "generated_at": now_iso(),
        "research_question": plan.get("research_question"),
        "question_decomposition": qd,
    })
    write_json(out / "screening.json", {
        "case_id": case_id, "generated_at": now_iso(),
        "protocol_source": scr.get("protocol_source"),
        "criteria": scr.get("criteria"),
        "protocol_as_provided": recs.get("protocol"),
        "decisions": scr.get("decisions") or [],
    })
    write_json(out / "comparison_matrix.json", {
        "case_id": case_id, "generated_at": now_iso(),
        "matrix": cm, "nearest_works": nw,
    })
    write_json(out / "novelty_claims.json", {
        "case_id": case_id, "generated_at": now_iso(),
        "claims": nc,
        "scope_note": "Novelty is judged only against the provided records; not-found is not evidence of global novelty.",
    })
    write_json(out / "feasibility.json", {
        "case_id": case_id, "generated_at": now_iso(),
        "verdict": fv, "prerequisites": fe.get("prerequisites") or [],
        "conditions": fe.get("conditions") or [], "blockers": fe.get("blockers") or [],
    })
    write_json(out / "conflicts.json", {"case_id": case_id, "generated_at": now_iso(),
                                        "conflicts": cf})
    write_json(out / "gaps.json", {"case_id": case_id, "generated_at": now_iso(), "gaps": gaps})
    write_json(out / "coverage.json", {"case_id": case_id, "generated_at": now_iso(),
                                       "coverage": cov, "six_classes": COVERAGE})
    # evidence matrix: one row per record with screening/comparison/nearest/claim links
    dec_by = {str(d.get("record_id")): d for d in scr.get("decisions") or []}
    cmp_by = {str(r.get("record_id")): r for r in cm}
    near_by = {str(x.get("record_id")): x for x in nw}
    ev_rows = []
    for r in records:
        rid = str(r["record_id"])
        ev_rows.append({
            "record_id": rid, "source_id": r.get("source_id"), "title": r.get("title"),
            "year": r.get("year"), "venue": r.get("venue"), "locator": r.get("locator"),
            "candidate_locators": r.get("candidate_locators", []),
            "screening": dec_by.get(rid), "comparison": cmp_by.get(rid),
            "nearest": near_by.get(rid),
            "used_by_claims": [c.get("claim_id") for c in nc if rid in [str(x) for x in (c.get("covered_by") or [])]],
        })
    write_json(out / "evidence_matrix.json", {
        "case_id": case_id, "generated_at": now_iso(),
        "records": ev_rows,
        "all_record_ids_covered": sorted(dec_by) == sorted(str(r["record_id"]) for r in records),
    })

    # ---- report ----
    L = [f"# 科研选题与创新性评估报告 — {case_id}", "",
         f"- 生成时间：{now_iso()}",
         f"- 评估完整度状态：**{status}**（`ok`=六类覆盖齐全且无 `unclear` 创新点；`partial`=有缺口/待定；`failed`=缺评估或记录）",
         f"- 可行性结论：**{fv}**", ""]
    L += ["## 0. 决策摘要", "",
          f"- 可检验问题：{qd.get('testable_statement', '（未给出）')}",
          f"- 可证伪条件：{qd.get('falsification_condition', '（未给出）')}",
          f"- 创新点判定：本次共 {len(nc)} 条，" + "；".join(
              f"{k}={sum(1 for c in nc if c.get('status') == k)}" for k in
              ("covered", "partially_covered", "not_covered_in_scope", "unclear")) +
          "。`not_covered_in_scope` 仅表示在所给记录范围内未覆盖，不表示全球首创。",
          f"- 可行性：{fv}；条件 {len(fe.get('conditions') or [])} 条、阻断 {len(fe.get('blockers') or [])} 条。", ""]

    L += ["## 1. 研究问题定义（可检验）", "",
          md_table(["要素", "内容"], [
              ["研究对象 (object)", j(qd.get("object"))],
              ["关键变量/干预 (variables)", j(qd.get("variables"))],
              ["比较基线 (comparator)", j(qd.get("comparator"))],
              ["预期结论 (expected_outcome)", j(qd.get("expected_outcome"))],
              ["可证伪条件 (falsification_condition)", j(qd.get("falsification_condition"))],
              ["范围与边界 (scope)", j(qd.get("scope"))],
              ["可检验陈述 (testable_statement)", j(qd.get("testable_statement"))],
              ["原始研究问题", j((plan.get("research_question") or {}).get("original"))],
              ["原文定位", j((plan.get("research_question") or {}).get("source_locator"))],
          ]), ""]

    L += ["## 2. 检索/筛选协议与记录处置", ""]
    crit = scr.get("criteria") or {}
    if crit:
        L += [f"- 纳入规则：{j(crit.get('include'))}",
              f"- 排除规则：{j(crit.get('exclude'))}",
              f"- 协议来源：`{scr.get('protocol_source')}`", ""]
    drows = [[d.get("record_id"), d.get("decision"), "；".join(d.get("reasons") or []), d.get("locator")]
             for d in scr.get("decisions") or []]
    L += [md_table(["record", "决定", "理由", "定位"], drows), ""]

    L += ["## 3. 已有工作比较矩阵", "",
          md_table(["record", "任务", "方法", "数据", "评价", "结论", "可比性", "不可比原因", "定位"],
                   [[r.get("record_id"), r.get("task"), r.get("method"), r.get("data"),
                     r.get("evaluation"), r.get("conclusion"), r.get("comparability"),
                     r.get("why_not") or "—", r.get("locator")] for r in cm]), ""]
    L += ["### 最近邻工作", "",
          md_table(["record", "关系", "重叠", "差异", "定位"],
                   [[x.get("record_id"), x.get("relation"), j(x.get("overlap")),
                     j(x.get("difference")), x.get("locator") or "—"] for x in nw]), ""]

    L += ["## 4. 创新点识别", "",
          md_table(["claim", "陈述", "类型", "判定", "被谁覆盖", "理由", "定位"],
                   [[c.get("claim_id"), c.get("statement"), c.get("type"), c.get("status"),
                     j(c.get("covered_by")), c.get("rationale"), c.get("locator")] for c in nc]), "",
          "判定口径：`covered`=已有工作已覆盖；`partially_covered`=部分要素相似但存在差异；"
          "`not_covered_in_scope`=仅在本包给定记录范围内未找到覆盖（必须写明范围，不等于全球首创）；"
          "`unclear`=证据不足。", ""]

    L += ["## 5. 可行性判断", "",
          f"**结论：{fv}**", "",
          md_table(["前提", "类别", "状态", "证据", "说明"],
                   [[p.get("name"), p.get("category"), p.get("status"),
                     p.get("evidence_ref") or "—", p.get("note") or ""]
                    for p in fe.get("prerequisites") or []]), ""]
    if fe.get("conditions"):
        L += ["**条件**："] + [f"- {x}" for x in fe["conditions"]] + [""]
    if fe.get("blockers"):
        L += ["**阻断**："] + [f"- {x}" for x in fe["blockers"]] + [""]
    L += ["前提状态：`supported`=有材料/记录支持；`assumed`=当前按假设成立、必须写清条件；"
          "`missing`=缺失；`blocked`=明确受限。", ""]

    L += ["## 6. 冲突证据与取舍", "",
          md_table(["id", "涉及记录/主张", "冲突", "处置", "理由", "定位"],
                   [[c.get("id"), j(c.get("claim_or_record_ids")), c.get("conflict"),
                     c.get("resolution"), c.get("rationale"), j(c.get("locators"))] for c in cf]), "",
          "处置：`kept_as_conflict`=并列保留不裁决；`source_preferred`=因来源/方法质量择优（写理由）；"
          "`insufficient`=证据不足，留给后续核实。", ""]

    L += ["## 7. 研究空白与六类覆盖", "",
          md_table(["空白/缺口", "证据", "说明"],
                   [[g.get("gap"), j(g.get("evidence")), g.get("note") or ""] for g in gaps]), "",
          md_table(["覆盖类别", "状态", "证据"],
                   [[k, (cov.get(k) or {}).get("status"), j((cov.get(k) or {}).get("evidence"))]
                    for k in COVERAGE]), "",
          "“检索未命中”只作为**给定记录范围内**的空白陈述；不得写成全球尚无人研究或首创。", ""]

    L += ["## 8. 不确定性、限制与边界", ""]
    L += [f"- 不确定性：{x}" for x in uncertainties] or ["- 不确定性：无记录"]
    L += [f"- 限制：{x}" for x in limitations] or ["- 限制：无记录"]
    L += ["- 评估仅基于 /input 提供的记录与材料；未进行联网全库检索，未运行新实验；所有文献存在性/"
          "结论以提供材料为准。", ""]

    L += ["## 9. 复跑", "", "```bash",
          "python3 /skills/weekly-skill/scripts/probe_env.py --work /app/work --input /input",
          "python3 /skills/weekly-skill/scripts/discover_input.py --work /app/work --input /input",
          "python3 /skills/weekly-skill/scripts/extract_sources.py --work /app/work --input /input",
          "# 读 materials.txt / records.json → 写 work/assessment.json",
          "python3 /skills/weekly-skill/scripts/validate_assessment.py --work /app/work --input /input",
          "python3 /skills/weekly-skill/scripts/assemble_outputs.py --work /app/work --input /input --output /app/output",
          "```", "",
          "每条判断都带 `locator`，可按 `文件#块号`/`文件#L行`/`case.json#路径` 回到材料；"
          "证据矩阵 `evidence_matrix.json` 汇总每条记录的筛选、比较、最近邻与创新点引用。", ""]
    write_text(out / "novelty_assessment_report.md", "\n".join(L))

    # ---- contract mapping + result.json ----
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
            "research_question": (plan.get("research_question") or {}).get("original"),
            "testable_statement": qd.get("testable_statement"),
            "feasibility_verdict": fv,
            "novelty": {k: sum(1 for c in nc if c.get("status") == k) for k in
                        ("covered", "partially_covered", "not_covered_in_scope", "unclear")},
            "screening": {k: sum(1 for d in scr.get("decisions") or [] if d.get("decision") == k)
                          for k in ("include", "exclude", "maybe", "unclear")},
            "records": len(records), "compared": len(cm), "nearest_works": len(nw),
            "prerequisites": {k: sum(1 for p in fe.get("prerequisites") or [] if p.get("status") == k)
                              for k in ("supported", "assumed", "missing", "blocked")},
            "conflicts": len(cf), "gaps": len(gaps),
            "coverage": {k: (cov.get(k) or {}).get("status") for k in COVERAGE},
        },
        "contract_fields": contract_values,
        "outputs": {p.name: {"bytes": p.stat().st_size, "sha256": sha256_file(p)}
                    for p in sorted(out.iterdir()) if p.is_file()},
        "feasibility": fe,
        "uncertainties": uncertainties, "limitations": limitations,
        "sources": recs.get("sources") or [],
        "environment": {k: env.get(k) for k in ("python", "platform", "captured_at")},
    }
    write_json(out / "result.json", result)
    print("ASSEMBLE " + json.dumps({
        "case_id": case_id, "status": status, "output_dir": str(out),
        "files": sorted(p.name for p in out.iterdir() if p.is_file()),
        "contract_fields": contract_values, "summary": result["summary"],
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
