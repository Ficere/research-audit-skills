#!/usr/bin/env python3
"""Assemble the final reproduction deliverables under <output> from validated
work artifacts and map them to case.json output_contract fields."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from reprolib import (now_iso, read_json, sha256_file, write_json, write_text)  # noqa: E402

HINTS = [
    ("report", "reproduction_report.md"), ("结论", "reproduction_report.md"),
    ("comparison", "comparisons.json"), ("对比", "comparisons.json"),
    ("attribution", "attributions.json"), ("归因", "attributions.json"),
    ("provenance", "provenance.json"), ("来源", "provenance.json"),
    ("run_log", "run_log.json"), ("runlog", "run_log.json"), ("运行日志", "run_log.json"),
    ("parameter", "parameter_table.json"), ("参数", "parameter_table.json"),
    ("environment", "environment_snapshot.json"), ("环境", "environment_snapshot.json"),
    ("checklist", "checklist.json"), ("清单", "checklist.json"),
    ("result", "result.json"),
]


def contract_target(field: str, spec):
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
    out = ["| " + " | ".join(headers) + " |",
           "|" + "|".join(["---"] * len(headers)) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(x if x is not None else "—").replace("|", "\\|").replace("\n", " ")
                                      for x in r) + " |")
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    a = ap.parse_args()
    root, work, out = Path(a.input), Path(a.work), Path(a.output)
    out.mkdir(parents=True, exist_ok=True)
    plan = read_json(work / "repro_plan.json", {}) or {}
    manifest = read_json(work / "input_manifest.json", {}) or {}
    env = read_json(work / "env_snapshot.json", {}) or {}
    run_log = read_json(work / "run_log.json", {}) or {}
    comp = read_json(work / "comparisons.json", {}) or {}
    att = read_json(work / "attributions.json", {}) or {}
    materials = read_json(work / "materials.json", {}) or {}
    code_map = read_json(work / "code_map.json", {}) or {}
    comparisons = comp.get("comparisons", [])
    attributions = att.get("attributions", [])
    runs = run_log.get("runs", [])
    case_id = plan.get("case_id") or manifest.get("case_id") or "unknown-case"
    verdicts = plan.get("verdicts") or {}
    missing = plan.get("missing") or []
    limitations = plan.get("limitations") or []
    sources = plan.get("sources") or []
    params = plan.get("parameters") or []
    candidates = plan.get("candidates") or []

    n_ok_runs = sum(1 for r in runs if r.get("status") == "ok")
    n_pass = sum(1 for c in comparisons if c.get("status") == "pass")
    n_fail = sum(1 for c in comparisons if c.get("status") == "fail")
    n_unjudged = sum(1 for c in comparisons if c.get("status") in
                     ("unresolved", "not_measured", "no_predeclared_tolerance", "tolerance_not_predeclared"))
    if n_ok_runs == 0 or not comparisons:
        status = "failed"
    elif n_fail or n_unjudged or any(r.get("status") != "ok" for r in runs) or missing:
        status = "partial"
    else:
        status = "ok"

    # ---- parameter / environment / provenance / checklist ----
    write_json(out / "parameter_table.json", {
        "case_id": case_id, "generated_at": now_iso(),
        "parameters": [
            {"name": p.get("name"), "paper_value": p.get("paper_value"),
             "code_default": p.get("code_default"), "effective_value": p.get("effective_value"),
             "origin": p.get("origin"), "conflict": bool(p.get("conflict")),
             "evidence_ref": p.get("evidence_ref") or p.get("paper_locator"),
             "code_locator": p.get("code_locator"), "note": p.get("note")}
            for p in params if isinstance(p, dict)],
    })
    write_json(out / "environment_snapshot.json", {
        "case_id": case_id, "generated_at": now_iso(),
        "observed": env, "declared": (plan.get("environment") or {}).get("declared"),
        "mismatches": (plan.get("environment") or {}).get("mismatches") or [],
    })
    input_files = [{"path": f.get("path"), "bytes": f.get("bytes"), "sha256": f.get("sha256")}
                   for f in manifest.get("files", [])]
    write_json(out / "provenance.json", {
        "case_id": case_id, "generated_at": now_iso(),
        "input_root": str(root), "input_files": input_files,
        "sources": sources, "candidates": candidates,
        "parameters": params,
        "code_map": code_map,
        "materials": {"blocks": materials.get("counts", {}).get("blocks"),
                      "sources": materials.get("block_sources", [])},
        "env_snapshot_sha256": sha256_file(work / "env_snapshot.json") if (work / "env_snapshot.json").exists() else None,
    })
    checklist = {
        "case_id": case_id, "generated_at": now_iso(),
        "items": [
            {"id": "materials_located", "label": "材料与来源定位（含缺失登记）",
             "status": "pass" if sources and not any(str(s.get("status", "")).lower() in ("missing", "unavailable") for s in sources if isinstance(s, dict)) else ("warn" if sources else "fail"),
             "evidence": [s.get("evidence_ref") for s in sources if isinstance(s, dict) and s.get("evidence_ref")][:5]},
            {"id": "environment_recorded", "label": "环境快照与声明对照",
             "status": "pass" if env else "fail",
             "evidence": [f"python {env.get('python', {}).get('version')}"]},
            {"id": "parameters_recovered", "label": "参数复原（论文/代码默认/生效值）",
             "status": "pass" if params else "warn",
             "evidence": [p.get("evidence_ref") for p in params if isinstance(p, dict) and p.get("evidence_ref")][:5]},
            {"id": "methods_run", "label": "候选方法实际运行并留日志",
             "status": "pass" if n_ok_runs else "fail",
             "evidence": [r.get("run_id") for r in runs]},
            {"id": "tolerance_predeclared", "label": "事前容差（先声明后判定）",
             "status": "pass" if all(c.get("predeclared") for c in comparisons if c.get("status") in ("pass", "fail")) and any(c.get("status") in ("pass", "fail") for c in comparisons) else ("warn" if comparisons else "fail"),
             "evidence": sorted({c.get("tolerance_source") for c in comparisons if c.get("tolerance_source")})[:5]},
            {"id": "results_compared", "label": "结果比较（论文值 vs 实测）",
             "status": "pass" if comparisons and n_unjudged == 0 else ("warn" if comparisons else "fail"),
             "evidence": [f"{c.get('metric')}:{c.get('status')}" for c in comparisons][:8]},
            {"id": "differences_attributed", "label": "差异归因（证据链接）",
             "status": "pass" if all(c.get("comparison_id") in att.get("by_comparison", {}) for c in comparisons if c.get("status") in ("fail", "no_predeclared_tolerance", "tolerance_not_predeclared")) else "warn",
             "evidence": sorted({x.get("category") for x in attributions})},
            {"id": "conclusion_graded", "label": "分级复现结论（可复现/部分/不可/无法判断）",
             "status": "pass" if verdicts else "fail",
             "evidence": [f"{k}:{v.get('status')}" for k, v in verdicts.items()]},
            {"id": "missing_registered", "label": "缺失/不可判断项显式登记",
             "status": "pass" if missing or not any(str(s.get("status", "")).lower() in ("missing", "unavailable") for s in sources if isinstance(s, dict)) else "fail",
             "evidence": missing[:8]},
            {"id": "evidence_linked", "label": "结论可回到材料定位/运行记录",
             "status": "pass" if any(c.get("paper_locator") for c in comparisons) else "warn",
             "evidence": [c.get("paper_locator") for c in comparisons if c.get("paper_locator")][:6]},
        ],
    }
    write_json(out / "checklist.json", checklist)
    write_json(out / "run_log.json", {
        "case_id": case_id, "generated_at": now_iso(),
        "runs": runs, "errors": run_log.get("errors", []),
        "summary": {"runs": len(runs), "ok": n_ok_runs, "failed": len(runs) - n_ok_runs},
    })
    write_json(out / "comparisons.json", {"case_id": case_id, "generated_at": now_iso(),
                                          "comparisons": comparisons,
                                          "summary": comp.get("summary", {})})
    write_json(out / "attributions.json", {"case_id": case_id, "generated_at": now_iso(),
                                            "attributions": attributions,
                                            "by_comparison": att.get("by_comparison", {}),
                                            "summary": att.get("summary", {})})

    # ---- markdown report ----
    lines = [f"# 复现与差异归因报告 — {case_id}", "",
             f"- 生成时间：{now_iso()}",
             f"- 总体状态：**{status}**（`ok`=全部可比且通过；`partial`=有失败/未判定/缺失；`failed`=无有效运行）",
             f"- 运行次数：{len(runs)}（成功 {n_ok_runs}）",
             f"- 指标比较：{len(comparisons)}（通过 {n_pass} / 未通过 {n_fail} / 未判定 {n_unjudged}）", ""]
    if plan.get("objective"):
        lines += ["## 0. 复现目标", "", str(plan["objective"]), ""]
    lines += ["## 1. 复现结论（分级）", ""]
    vrows = []
    for cid in sorted(verdicts):
        v = verdicts[cid] if isinstance(verdicts[cid], dict) else {}
        vrows.append([cid, v.get("status"), "; ".join(str(x) for x in (v.get("reasons") or []))])
    lines += [md_table(["候选方法", "结论", "依据"], vrows) if vrows else "（未给出结论）", ""]

    lines += ["## 2. 材料与来源定位", ""]
    srows = [[s.get("id"), s.get("name"), s.get("kind"), s.get("location") or s.get("version"),
              s.get("status"), s.get("evidence_ref")] for s in sources if isinstance(s, dict)]
    lines += [md_table(["ID", "材料", "类型", "版本/位置", "状态", "证据定位"], srows) if srows else "（未登记来源）", ""]

    lines += ["## 3. 环境记录", ""]
    py = env.get("python", {})
    lines += [f"- 运行时：Python {py.get('version')} / {env.get('platform', {}).get('system')} "
              f"{env.get('platform', {}).get('release')} / CPU {env.get('cpu_count')}",
              f"- 关键包：{json.dumps({k: v for k, v in (env.get('packages') or {}).items() if v}, ensure_ascii=False)}",
              f"- 固定环境变量：{json.dumps(env.get('env') or {}, ensure_ascii=False)}"]
    decl = (plan.get("environment") or {}).get("declared")
    if decl:
        lines.append(f"- 论文/任务声明环境：`{json.dumps(decl, ensure_ascii=False)}`")
    mism = (plan.get("environment") or {}).get("mismatches") or []
    if mism:
        lines.append("")
        lines.append(md_table(["字段", "声明", "实测", "证据"],
                              [[m.get("field"), m.get("declared"), m.get("observed"), m.get("evidence_ref")] for m in mism]))
    lines.append("")

    lines += ["## 4. 参数复原（论文 vs 代码默认 vs 生效值）", ""]
    prows = [[p.get("name"), p.get("paper_value"), p.get("code_default"), p.get("effective_value"),
              p.get("origin"), "是" if p.get("conflict") else "否", p.get("evidence_ref")]
             for p in params if isinstance(p, dict)]
    lines += [md_table(["参数", "论文值", "代码默认", "生效值", "来源类型", "冲突", "证据"], prows) if prows else "（未登记参数）", ""]
    lines += ["来源类型：`paper_explicit`=论文明确给出；`code_inferred`=从代码推断；`agent_assumed`=自行设定（需在限制中说明）；`unresolved`=无法判定。", ""]

    lines += ["## 5. 候选方法与运行记录", ""]
    rrows = []
    for r in runs:
        obs = ", ".join(f"{k}={v:g}" if isinstance(v, (int, float)) else f"{k}={v}"
                        for k, v in sorted((r.get("observed_metrics") or {}).items()))[:180]
        cmd = r.get("command")
        cmd = " ".join(cmd) if isinstance(cmd, list) else str(cmd)
        rrows.append([r.get("run_id"), r.get("candidate_id"), r.get("status"), r.get("exit_code"),
                      r.get("duration_s"), r.get("seed"), cmd[:110], obs or "—"])
    lines += [md_table(["run", "候选", "状态", "退出码", "耗时(s)", "seed", "命令", "观测指标"], rrows) if rrows else "（无运行）", ""]

    lines += ["## 6. 容差比较（事前声明）", ""]
    crows = []
    for c in comparisons:
        tol = c.get("tolerance")
        tols = "—"
        if tol:
            tols = f"{tol.get('type')}={tol.get('value')}" if tol.get("type") != "both" else f"abs={tol.get('value')},rel={tol.get('rel')}"
        crows.append([c.get("metric"), c.get("candidate_id"), c.get("paper_value"), c.get("observed"),
                      c.get("delta"), tols, c.get("tolerance_source"), c.get("status")])
    lines += [md_table(["指标", "候选", "论文值", "实测", "差值", "容差", "容差来源", "判定"], crows) if crows else "（无比较）", ""]

    lines += ["## 7. 差异归因", ""]
    arows = [[x.get("attribution_id"), x.get("comparison_id"), x.get("category"), x.get("confidence"),
              x.get("claim"), "; ".join(x.get("evidence_refs") or []), x.get("next_check")]
             for x in attributions]
    lines += [md_table(["ID", "比较", "类别", "置信", "说明", "证据", "下一步核验"], arows) if arows else "（无归因记录）", ""]
    lines += ["类别：`parameter_discrepancy` / `environment_difference` / `data_or_split_difference` / "
              "`implementation_difference` / `randomness_or_seed` / `numerical_precision` / "
              "`paper_description_insufficient` / `source_unavailable` / `tolerance_not_predeclared` / "
              "`run_failure` / `unresolved`。`supported` 必须有可解析证据；仅有疑似证据时写 `plausible`；"
              "无法归因时保留 `unresolved` 并在限制中说明。", ""]

    lines += ["## 8. 缺失、未解决与限制", ""]
    lines += ["- 缺失材料：" + ("；".join(str(x) for x in missing) if missing else "无登记")]
    lim = list(limitations)
    lim += ["本次只在当前运行环境执行了题包提供的材料/候选方法；隐藏案例、原始作者环境与外部仓库未在本地验证。",
            "合成/组织方提供的试验不等同于原作者代码、物理实验或全量基准复现；结论仅限本包材料。"]
    for x in lim:
        lines.append(f"- {x}")
    lines.append("")

    lines += ["## 9. 可复核清单", ""]
    lrows = [[i.get("id"), i.get("label"), i.get("status"), "; ".join(str(e) for e in (i.get("evidence") or [])[:4])]
             for i in checklist["items"]]
    lines += [md_table(["检查项", "说明", "状态", "证据"], lrows), ""]
    lines += ["## 10. 复跑与复算", "",
              "```bash",
              "python3 /skills/weekly-skill/scripts/probe_env.py --work /app/work --input /input",
              "python3 /skills/weekly-skill/scripts/discover_input.py --input /input --work /app/work",
              "python3 /skills/weekly-skill/scripts/extract_materials.py --input /input --work /app/work",
              "python3 /skills/weekly-skill/scripts/run_candidates.py --input /input --work /app/work",
              "python3 /skills/weekly-skill/scripts/compare_metrics.py --work /app/work",
              "python3 /skills/weekly-skill/scripts/attribute_diffs.py --work /app/work",
              "python3 /skills/weekly-skill/scripts/validate_report.py --input /input --work /app/work",
              "python3 /skills/weekly-skill/scripts/assemble_outputs.py --input /input --work /app/work --output /app/output",
              "```", "",
              "每个指标都可按 `paper_locator` 回到原文，按 `run_id` 回到 `run_log.json` 的命令/退出码/stdout/产物哈希，"
              "按 `tolerance_source` 回到事前容差声明。", ""]
    report = "\n".join(lines)
    write_text(out / "reproduction_report.md", report)

    # ---- result.json with output_contract mapping ----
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
            (out / target).write_text((work / target).read_text(encoding="utf-8"), encoding="utf-8")
            contract_values[field] = target
        else:
            contract_values[field] = None
    result = {
        "case_id": case_id,
        "status": status,
        "generated_at": now_iso(),
        "summary": {
            "runs": len(runs), "runs_ok": n_ok_runs,
            "comparisons": len(comparisons), "pass": n_pass, "fail": n_fail, "unjudged": n_unjudged,
            "verdicts": {k: (v.get("status") if isinstance(v, dict) else v) for k, v in verdicts.items()},
            "attributions": len(attributions),
            "missing": missing,
        },
        "verdicts": verdicts,
        "comparisons_summary": comp.get("summary", {}),
        "attributions_summary": att.get("summary", {}),
        "contract_fields": contract_values,
        "outputs": {p.name: {"bytes": p.stat().st_size, "sha256": sha256_file(p)}
                    for p in sorted(out.iterdir()) if p.is_file()},
        "sources": sources,
        "runs": [{"run_id": r.get("run_id"), "candidate_id": r.get("candidate_id"),
                  "status": r.get("status"), "exit_code": r.get("exit_code"),
                  "duration_s": r.get("duration_s"), "command": r.get("command"),
                  "stdout_file": r.get("stdout_file"), "stderr_file": r.get("stderr_file"),
                  "observed_metrics": r.get("observed_metrics")} for r in runs],
        "missing": missing,
        "limitations": lim,
        "checklist_summary": {i["id"]: i["status"] for i in checklist["items"]},
    }
    # result.json must list contract fields as relative paths; if a contract asks for result itself, map after
    if "result" in field_map and contract_values.get("result") is None:
        contract_values["result"] = "result.json"
    result["contract_fields"] = contract_values
    write_json(out / "result.json", result)

    # copy any remaining contract targets that equal canonical files
    for field, target in field_map.items():
        if target != "result.json" and target not in available and (out / target).exists():
            pass
    print("ASSEMBLE " + json.dumps({
        "case_id": case_id, "status": status, "output_dir": str(out),
        "files": sorted(p.name for p in out.iterdir() if p.is_file()),
        "contract_fields": contract_values,
        "comparison_summary": comp.get("summary", {}),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
