#!/usr/bin/env python3
"""Assemble /app/output for the research-database analysis skill.

Writes: result.json, analysis_results.json, summary_statistics.csv, cleaned_data.csv,
quality_report.json, query_results.json, query_log.jsonl, sql_queries.sql,
charts_manifest.json, charts/*.svg, data_dictionary.json, field_dictionary.{json,md},
schema.md, evidence.json, code_manifest.json, reproduce.sh, checklist.json, report.md
plus one file per `output_contract` field.

Usage: python3 assemble_outputs.py --work /app/work --output /app/output
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditlib import read_json, write_json  # noqa: E402

KIND_FILE = {
    "analysis_results": "analysis_results.json",
    "cleaned_data": "cleaned_data.csv",
    "summary_statistics": "summary_statistics.csv",
    "quality_report": "quality_report.json",
    "query_results": "query_results.json",
    "query_log": "query_log.jsonl",
    "charts": "charts_manifest.json",
    "code": "reproduce.sh",
    "dictionary": "data_dictionary.json",
    "evidence": "evidence.json",
    "checklist": "checklist.json",
    "report": "report.md",
    "result": "result.json",
}
RESERVED = {"case_id", "result", "evidence", "status", "status_code", "status_zh", "status_reason",
            "uncertainties", "output_contract_map", "output_files", "source_document", "generated_by"}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fmt(x, nd=4):
    if x is None:
        return "—"
    if isinstance(x, float):
        if abs(x - round(x)) < 1e-9:
            return str(int(round(x)))
        return f"{x:.{nd}f}".rstrip("0").rstrip(".")
    return str(x)


def esc(v):
    return str(v if v is not None else "").replace("|", "\\|").replace("\n", " ")


def build_report(manifest, schema, fields, queries, stats, answers, validation):
    L = []
    case_id = manifest.get("case_id") or schema.get("case_id")
    L.append(f"# 科研数据库查询与分析报告 — {case_id}")
    L.append("")
    L.append(f"**状态**：{'ok' if validation.get('ok') else 'partial'} ｜ 主表：`{stats.get('table')}` ｜ 目标变量：`{stats.get('target') or '（未指定）'}`")
    L.append("")
    L.append("## 1. 结论摘要")
    L.append("")
    if answers.get("answers"):
        for a in answers["answers"]:
            L.append(f"- **{a.get('question_id', '')}** {a.get('question', '')}")
            L.append(f"  - 结论：{a.get('answer', '')}")
            if a.get("value") is not None:
                L.append(f"  - 数值：{fmt(a.get('value'))}")
            ev = a.get("evidence") or []
            L.append("  - 依据：" + "；".join(f"{e.get('type','')}:{e.get('ref','')}" for e in ev if isinstance(e, dict)))
            if a.get("uncertainty"):
                L.append(f"  - 不确定性：{a['uncertainty']}")
    else:
        L.append("- （未发现/未填写 `work/answers.json`；以下给出自动计算的描述统计、分组统计、相关与检验结果。若案例含问题，请补充 answers。）")
        qs = [q for q in (answers.get("questions") or stats.get("notes") or [])]
        if qs:
            for q in qs[:10]:
                if isinstance(q, dict):
                    L.append(f"- 待回答：{q.get('id','')} {q.get('question','')}")
    L.append("")
    L.append("## 2. 数据源与快照")
    L.append("")
    for s in schema.get("table_sources") or []:
        L.append(f"- 快照表 `{s['snapshot_table']}` ← `{s['source_file']}` 表 `{s['source_table']}`（{s['source_kind']}, rows={s['rows']}, sha256=`{str(s['sha256'])[:16]}…`）")
    if not schema.get("table_sources"):
        L.append("- （未找到数据库/CSV 源）")
    L.append(f"- 快照文件：`{schema.get('snapshot')}`（工作目录副本；原始文件不改写）")
    L.append("")
    L.append("## 3. 字段解释与数据字典")
    L.append("")
    cov = schema.get("dictionary_coverage") or {}
    L.append(f"- 字典覆盖：{cov.get('documented_columns')}/{cov.get('total_columns')} 列有文档说明；其余为“由数据推断”，未编造含义。")
    L.append("")
    L.append("| 表 | 字段 | 类型 | 单位 | 缺失 | 不同值 | 范围 | 说明 | 来源 |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    for f in fields.get("columns", []):
        rng = f"{fmt(f['min'])} ~ {fmt(f['max'])}" if f.get("min") is not None or f.get("max") is not None else "—"
        L.append("| " + " | ".join(esc(x) for x in (
            f["table"], f["column"], f["inferred_type"], f.get("unit", "") or "—",
            f"{f['missing']} ({f['missing_pct']}%)", f["distinct"], rng,
            f.get("description") or "（未在字典中说明；按数据推断）", f.get("dictionary_source") or "—",
        )) + " |")
    L.append("")
    joins = schema.get("join_candidates") or []
    if joins:
        L.append("### 连接候选与基数（避免行数膨胀）")
        L.append("")
        L.append("| 左 | 右 | 依据 | 重叠值 | 覆盖(L/R) | 基数 | fan-out | 提示 |")
        L.append("|---|---|---|---|---|---|---|---|")
        for j in joins[:20]:
            L.append("| " + " | ".join(esc(x) for x in (
                f"{j['left_table']}.{j['left_column']}", f"{j['right_table']}.{j['right_column']}",
                j.get("name_reason", ""), j.get("overlap_values", "?"),
                f"{j.get('coverage_left','?')}/{j.get('coverage_right','?')}", j.get("cardinality", "?"),
                "yes" if j.get("fanout_risk") else "no", j.get("safe_join_hint", ""),
            )) + " |")
        L.append("")
    L.append("## 4. 数据质量")
    L.append("")
    q = stats.get("quality", {})
    L.append(f"- 原始行数 {stats.get('n_raw')} → 清洗后 {stats.get('n_cleaned')}；行数对账：`{q.get('row_count_reconciliation', {}).get('identity', '')}`"
             f"（balanced={q.get('row_count_reconciliation', {}).get('balanced')}）")
    L.append(f"- 完全重复行组：{q.get('duplicates', {}).get('full_row_duplicate_groups')}；作为重复移除：{q.get('duplicates', {}).get('rows_removed_as_duplicates')}")
    if q.get("key_duplicates"):
        L.append("- 键重复：" + "; ".join(f"{k}: {v.get('duplicate_values')} 个重复值" for k, v in q["key_duplicates"].items()))
    L.append("")
    L.append("### 缺失值（原始数据）")
    L.append("")
    L.append("| 字段 | 缺失数 | 缺失比例 |")
    L.append("|---|---|---|")
    for c, m in (q.get("missing_raw") or {}).items():
        if m["count"]:
            L.append(f"| {c} | {m['count']} | {m['pct']}% |")
    if not any(m["count"] for m in (q.get("missing_raw") or {}).values()):
        L.append("| （无缺失） | 0 | 0% |")
    L.append("")
    L.append("### 异常值（IQR 1.5 / |z|>3）")
    L.append("")
    L.append("| 字段 | IQR 下界 | IQR 上界 | IQR 异常数 | z>3 数 | n |")
    L.append("|---|---|---|---|---|---|")
    for c, o in (q.get("outliers") or {}).items():
        L.append(f"| {c} | {fmt(o.get('low'))} | {fmt(o.get('high'))} | {o.get('n_iqr')} | {o.get('n_z3')} | {o.get('n')} |")
    if q.get("cast_failures"):
        L.append("")
        L.append(f"- 数值列转换失败（已计为缺失）：{q['cast_failures']}")
    L.append("")
    L.append("## 5. 清洗规则（每一步留痕）")
    L.append("")
    for r in stats.get("cleaning_rules", []):
        L.append(f"- `{r['rule']}` applied={r['applied']}：{r.get('detail', '')}" + (f"；影响 {r.get('rows_removed')} 行" if r.get("rows_removed") else "") + (f"；{r.get('columns')}" if r.get("columns") else ""))
    L.append("")
    L.append("## 6. 描述统计（清洗后）")
    L.append("")
    L.append("| 字段 | n | 缺失 | 均值 | 标准差 | 中位数 | Q1 | Q3 | 最小 | 最大 | 偏度 | 峰度 |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for s in stats.get("summary_stats", []):
        L.append("| " + " | ".join(esc(x) for x in (
            s["column"], s["n"], s.get("n_missing", 0), fmt(s.get("mean")), fmt(s.get("sd")),
            fmt(s.get("median")), fmt(s.get("q1")), fmt(s.get("q3")), fmt(s.get("min")), fmt(s.get("max")),
            fmt(s.get("skew")), fmt(s.get("kurtosis")),
        )) + " |")
    L.append("")
    cat = stats.get("categorical_summary") or {}
    if cat:
        L.append("### 类别分布")
        L.append("")
        for c, info in cat.items():
            top = "；".join(f"{v}: {n}" for v, n in info.get("top_values", [])[:6])
            L.append(f"- `{c}`（{info.get('distinct')} 类）：{top}")
        L.append("")
    L.append("## 7. 分组统计")
    L.append("")
    gs = stats.get("group_stats") or []
    if gs:
        L.append("| 分组字段 | 组 | n | 指标 | 均值 | 标准差 | 中位数 | 最小 | 最大 |")
        L.append("|---|---|---|---|---|---|---|---|---|")
        for g in gs:
            for c, mm in (g.get("metrics") or {}).items():
                L.append("| " + " | ".join(esc(x) for x in (
                    g["group_by"], g["group"], g["n"], c, fmt(mm.get("mean")), fmt(mm.get("sd")),
                    fmt(mm.get("median")), fmt(mm.get("min")), fmt(mm.get("max")),
                )) + " |")
    else:
        L.append("- （未指定分组列或无可分组类别）")
    L.append("")
    L.append("## 8. 相关性与统计检验")
    L.append("")
    corr = stats.get("correlations") or {}
    L.append("- 最强相关对（Pearson，成对完整）：")
    for p in (corr.get("top_pairs") or [])[:8]:
        L.append(f"  - {p['a']} ~ {p['b']}: r={p['r']:.4f} (n={p['n']})")
    tests = stats.get("tests") or {}
    reg = tests.get("regression")
    if reg:
        if reg.get("error"):
            L.append(f"- 回归：未完成 — {reg['error']}")
        else:
            L.append(f"- 回归（{reg['method']}）：target={reg['target']}，n={reg['n']}，R²={fmt(reg.get('r2'))}，adj-R²={fmt(reg.get('adj_r2'))}")
            for k, v in (reg.get("coefficients") or {}).items():
                L.append(f"  - {k}: β={fmt(v.get('coef'))} (SE={fmt(v.get('se'))})")
            L.append(f"  - intercept: {fmt(reg.get('intercept'))}")
            L.append("  - 注意：系数是关联性的；需结合假设检查与设计判断，不作因果宣称。")
    if tests.get("group_comparison"):
        L.append("- 单因素 ANOVA（group_by 对数值变量）：")
        for t in tests["group_comparison"][:10]:
            L.append(f"  - {t['target']} ~ {t['group_by']}: F({t['df1']},{t['df2']})={fmt(t['F'])}，p={fmt(t['p'], 6)}，n={t['n']}，组数={t['groups']}"
                     + (f"，SD 比={fmt(t['sd_ratio_max_min'])}" if t.get("sd_ratio_max_min") is not None else ""))
    if tests.get("categorical_association"):
        L.append("- 卡方独立性检验（类别变量两两）：")
        for t in tests["categorical_association"][:10]:
            L.append(f"  - {t['a']} × {t['b']}: χ²({t['dof']})={fmt(t['chi2'])}，p={fmt(t['p'], 6)}，n={t['n']}")
    if tests.get("assumptions"):
        L.append("- 统计假设检查：")
        for a in tests["assumptions"]:
            L.append(f"  - {a['check']}：值={fmt(a['value'])}，ok={a['ok']} — {a['note']}")
    L.append("")
    L.append("## 9. 图表")
    L.append("")
    L.append("| 图 | 类型 | 文件 | 变量 | 选择理由 | 点数 |")
    L.append("|---|---|---|---|---|---|")
    for c in stats.get("charts_manifest", []):
        L.append("| " + " | ".join(esc(x) for x in (
            c["id"], c["type"], c["file"], ", ".join(c.get("columns") or []),
            c.get("rationale", ""), c.get("n_points"),
        )) + " |")
    L.append("")
    L.append("## 10. 查询与代码执行")
    L.append("")
    qsum = queries.get("summary") or {}
    L.append(f"- 查询：共 {qsum.get('total', 0)}，成功 {qsum.get('ok', 0)}，失败 {qsum.get('error', 0)}，被拒（写操作）{qsum.get('rejected', 0)}")
    for r in queries.get("queries", [])[:20]:
        line = f"  - {r['id']}: {r['status']}，rows={r['row_count']}，{r.get('elapsed_ms')}ms — {r.get('purpose', '')}"
        if r.get("error"):
            line += f"；error={r['error']}" + (f"；建议：{r.get('suggestion')}" if r.get("suggestion") else "")
        if r.get("fanout_warning"):
            line += f"；⚠ {r['fanout_warning']}"
        L.append(line)
    L.append("- 全部 SQL 见 `sql_queries.sql`；执行日志见 `query_log.jsonl`；只读连接（mode=ro + PRAGMA query_only）执行。")
    L.append("- 代码与步骤见 `code_manifest.json` 与 `reproduce.sh`。")
    L.append("")
    L.append("## 11. 证据与复现")
    L.append("")
    L.append(f"- case：`{case_id}`；快照：`{schema.get('snapshot')}`；脚本哈希见 `code_manifest.json`。")
    for s in schema.get("table_sources") or []:
        L.append(f"- `{s['snapshot_table']}` sha256=`{s['sha256']}`")
    L.append("")
    L.append("## 12. 缺失、异常与限制")
    L.append("")
    for u in (answers.get("uncertainties") or []) + (stats.get("notes") or []):
        L.append(f"- {u}")
    if validation.get("warnings"):
        for w in validation["warnings"]:
            L.append(f"- warning: {w}")
    if not (answers.get("uncertainties") or []) and not stats.get("notes") and not validation.get("warnings"):
        L.append("- 未记录额外缺失/异常。")
    L.append("")
    L.append("> 结果来自输入快照的可执行查询与可复算统计；缺失/异常/失败查询均保留记录，不静默修改或掩盖。")
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    ap.add_argument("--allow-invalid", action="store_true")
    args = ap.parse_args(argv)
    work = Path(args.work)
    output = Path(args.output)
    manifest = read_json(work / "input_manifest.json", {}) or {}
    schema = read_json(work / "schema.json", {}) or {}
    fields = read_json(work / "field_dictionary.json", {}) or {}
    queries = read_json(work / "query_results.json", {}) or {"queries": [], "summary": {}}
    stats = read_json(work / "stats_results.json", {}) or {}
    validation = read_json(work / "validation.json")
    plan_path = work / "analysis_plan.json" if (work / "analysis_plan.json").exists() else work / "analysis_plan.draft.json"
    plan = read_json(plan_path, {}) or {}
    answers = read_json(work / "answers.json", {}) or {}
    if answers is None:
        answers = {}
    answers.setdefault("case_id", manifest.get("case_id"))
    answers.setdefault("answers", [])
    if validation is None:
        print("missing validation.json; run validate_outputs.py first")
        return 2
    if not validation.get("ok") and not args.allow_invalid:
        print("validation failed; fix the issues and re-run validate_outputs.py")
        for e in validation.get("errors", []):
            print("  ERROR:", e)
        return 1
    if not schema or not stats:
        print("missing schema.json/stats_results.json; run the pipeline first")
        return 2
    output.mkdir(parents=True, exist_ok=True)
    case_id = manifest.get("case_id") or schema.get("case_id") or "unknown-case"

    # ---------------- analysis_results.json
    analysis_results = {
        "case_id": case_id,
        "table": stats.get("table"),
        "target": stats.get("target"),
        "features": stats.get("features"),
        "group_by": stats.get("group_by"),
        "n_raw": stats.get("n_raw"),
        "n_cleaned": stats.get("n_cleaned"),
        "questions": manifest.get("questions") or [],
        "answers": answers.get("answers", []),
        "summary_stats": stats.get("summary_stats", []),
        "categorical_summary": stats.get("categorical_summary", {}),
        "group_stats": stats.get("group_stats", []),
        "correlations": stats.get("correlations", {}),
        "tests": stats.get("tests", {}),
        "quality_summary": {
            "row_count_reconciliation": stats.get("quality", {}).get("row_count_reconciliation"),
            "missing_columns_with_gaps": {k: v for k, v in (stats.get("quality", {}).get("missing_raw") or {}).items() if v.get("count")},
            "duplicate_groups": stats.get("quality", {}).get("duplicates"),
            "outliers_flagged": {k: {"n_iqr": v.get("n_iqr"), "n_z3": v.get("n_z3")} for k, v in (stats.get("quality", {}).get("outliers") or {}).items()},
        },
        "cleaning_rules": stats.get("cleaning_rules", []),
        "charts_manifest": stats.get("charts_manifest", []),
        "query_summary": queries.get("summary", {}),
        "field_dictionary_coverage": schema.get("dictionary_coverage"),
        "notes": stats.get("notes", []),
    }
    write_json(output / "analysis_results.json", analysis_results)

    # ---------------- quality report
    quality_report = {
        "case_id": case_id,
        "table": stats.get("table"),
        "n_raw": stats.get("n_raw"),
        "n_cleaned": stats.get("n_cleaned"),
        "cleaning_rules": stats.get("cleaning_rules", []),
        "quality": stats.get("quality", {}),
        "assumption_checks": (stats.get("tests") or {}).get("assumptions", []),
        "notes": stats.get("notes", []),
        "query_issues": [
            {"id": r["id"], "status": r["status"], "error": r.get("error"), "suggestion": r.get("suggestion"),
             "fanout_warning": r.get("fanout_warning")}
            for r in queries.get("queries", []) if r.get("status") != "ok" or r.get("fanout_warning")
        ],
    }
    write_json(output / "quality_report.json", quality_report)

    # ---------------- copy data files
    for src, dst in [("cleaned_data.csv", "cleaned_data.csv"), ("summary_statistics.csv", "summary_statistics.csv"),
                     ("query_results.json", "query_results.json"), ("query_log.jsonl", "query_log.jsonl"),
                     ("all_queries.sql", "sql_queries.sql"), ("charts_manifest.json", "charts_manifest.json"),
                     ("data_dictionary.json", "data_dictionary.json"), ("field_dictionary.json", "field_dictionary.json"),
                     ("field_dictionary.md", "field_dictionary.md"), ("schema.md", "schema.md")]:
        p = work / src
        if p.exists():
            (output / dst).write_bytes(p.read_bytes())
    if (work / "charts").exists():
        if (output / "charts").exists():
            shutil.rmtree(output / "charts")
        shutil.copytree(work / "charts", output / "charts")
    else:
        (output / "charts").mkdir(exist_ok=True)
    write_json(output / "answers.json", {"case_id": case_id, "answers": answers.get("answers", []),
                                        "uncertainties": answers.get("uncertainties", [])})

    # ---------------- evidence
    evidence = []
    for a in answers.get("answers", []):
        for e in a.get("evidence") or []:
            if isinstance(e, dict):
                evidence.append({"question_id": a.get("question_id"), "type": e.get("type"), "ref": e.get("ref"),
                                 "quote": e.get("quote", ""), "note": e.get("note", "")})
    for r in queries.get("queries", []):
        evidence.append({"type": "query", "ref": r["id"], "status": r["status"], "sql": r["sql"],
                         "row_count": r["row_count"], "error": r.get("error")})
    for c in stats.get("charts_manifest", []):
        evidence.append({"type": "chart", "ref": c["id"], "file": c["file"], "rationale": c.get("rationale")})
    for s in schema.get("table_sources") or []:
        evidence.append({"type": "snapshot", "ref": s["snapshot_table"], "source_file": s["source_file"],
                         "source_table": s["source_table"], "sha256": s["sha256"], "rows": s["rows"]})
    write_json(output / "evidence.json", {"case_id": case_id, "evidence": evidence})

    # ---------------- code manifest + reproduce.sh
    script_dir = Path(__file__).resolve().parent
    scripts = []
    for name, purpose in [
        ("discover_input.py", "discover case/task/db/csv and output_contract"),
        ("inspect_db.py", "build snapshot.sqlite, profile schema/joins/dictionary"),
        ("plan_analysis.py", "draft analysis plan (table/target/cleaning/charts)"),
        ("run_queries.py", "execute task SQL read-only and log"),
        ("clean_and_stats.py", "apply cleaning plan, compute stats/tests, draw SVG charts"),
        ("assemble_outputs.py", "assemble deliverables and contract files"),
        ("validate_outputs.py", "hard gates for outputs"),
    ]:
        p = script_dir / name
        scripts.append({"name": name, "purpose": purpose, "sha256": sha256_file(p) if p.exists() else None})
    write_json(output / "code_manifest.json", {"case_id": case_id, "python": sys.version.split()[0],
                                              "allowlist": "Python 3 standard library only", "scripts": scripts})
    reproduce = [
        "#!/usr/bin/env bash",
        "# Reproduce this analysis from the input snapshot (run inside the task container).",
        "set -euo pipefail",
        "SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input",
        'python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"',
        'python3 "$SKILL/scripts/inspect_db.py" --work "$W"',
        'python3 "$SKILL/scripts/plan_analysis.py" --work "$W"',
        'python3 "$SKILL/scripts/run_queries.py" --work "$W"',
        'python3 "$SKILL/scripts/clean_and_stats.py" --work "$W"',
        'python3 "$SKILL/scripts/validate_outputs.py" --work "$W"',
        'python3 "$SKILL/scripts/assemble_outputs.py" --work "$W" --output "$O"',
    ]
    (output / "reproduce.sh").write_text("\n".join(reproduce) + "\n", encoding="utf-8")

    # ---------------- checklist
    q = stats.get("quality", {})
    items = [
        {"item": "data sources loaded into a versioned snapshot", "status": "ok" if schema.get("table_sources") else "gap", "evidence": [s["source_file"] for s in schema.get("table_sources") or []]},
        {"item": "data dictionary / field explanations produced", "status": "ok" if fields.get("columns") else "gap", "evidence": schema.get("dictionary_coverage")},
        {"item": "missing values reported", "status": "ok", "evidence": sum(1 for v in (q.get("missing_raw") or {}).values() if v.get("count"))},
        {"item": "duplicates checked", "status": "ok", "evidence": q.get("duplicates")},
        {"item": "outliers checked (IQR/z)", "status": "ok", "evidence": {k: v.get("n_iqr") for k, v in (q.get("outliers") or {}).items()}},
        {"item": "row-count reconciliation balanced", "status": "ok" if (q.get("row_count_reconciliation") or {}).get("balanced") else "gap", "evidence": (q.get("row_count_reconciliation") or {}).get("identity")},
        {"item": "cleaning actions logged", "status": "ok", "evidence": [(r["rule"], r["applied"]) for r in stats.get("cleaning_rules", [])]},
        {"item": "statistical assumption checks", "status": "ok" if (stats.get("tests") or {}).get("assumptions") else "gap", "evidence": len((stats.get("tests") or {}).get("assumptions") or [])},
        {"item": "charts selected with rationale", "status": "ok" if stats.get("charts_manifest") else "gap", "evidence": [(c["id"], c["type"]) for c in stats.get("charts_manifest", [])]},
        {"item": "SQL queries executed read-only and logged", "status": "ok" if queries.get("queries") is not None else "gap", "evidence": queries.get("summary")},
        {"item": "answers cite evidence", "status": "ok" if (not (manifest.get("questions")) or answers.get("answers")) else "gap", "evidence": [(a.get("question_id"), len(a.get("evidence") or [])) for a in answers.get("answers", [])]},
        {"item": "validation gates passed", "status": "ok" if validation.get("ok") else "gap", "evidence": validation.get("errors", [])[:3]},
    ]
    write_json(output / "checklist.json", {"case_id": case_id, "items": items})
    write_json(output / "validation_results.json", {"case_id": case_id, "gate": validation})

    # ---------------- report
    report = build_report(manifest, schema, fields, queries, stats, answers, validation)
    (output / "report.md").write_text(report, encoding="utf-8")

    # ---------------- result.json
    status = "ok" if validation.get("ok") else "partial"
    uncertainties = list(answers.get("uncertainties") or []) + list(stats.get("notes") or []) + list(validation.get("warnings") or [])
    if not answers.get("answers") and manifest.get("questions"):
        uncertainties.append("case.json/questions are present but work/answers.json has no answers")
    result_body = {
        "case_id": case_id,
        "task": "Research database querying and analysis: answer questions, keep the computation evidence",
        "table": stats.get("table"),
        "target": stats.get("target"),
        "answers": answers.get("answers", []),
        "questions": manifest.get("questions") or [],
        "summary": {
            "n_raw": stats.get("n_raw"), "n_cleaned": stats.get("n_cleaned"),
            "numeric_columns": len(stats.get("summary_stats", [])),
            "categorical_columns": len(stats.get("categorical_summary", {})),
            "regression": (stats.get("tests") or {}).get("regression"),
            "group_comparison_count": len((stats.get("tests") or {}).get("group_comparison") or []),
            "categorical_association_count": len((stats.get("tests") or {}).get("categorical_association") or []),
            "charts": [{"id": c["id"], "type": c["type"], "file": c["file"], "rationale": c.get("rationale")} for c in stats.get("charts_manifest", [])],
            "queries": queries.get("summary", {}),
            "dictionary_coverage": schema.get("dictionary_coverage"),
            "row_count_reconciliation": (stats.get("quality") or {}).get("row_count_reconciliation"),
        },
        "quality": stats.get("quality", {}),
        "cleaning_rules": stats.get("cleaning_rules", []),
        "tests": stats.get("tests", {}),
        "charts": stats.get("charts_manifest", []),
        "queries": [
            {"id": r["id"], "status": r["status"], "rows": r["row_count"], "error": r.get("error"),
             "fanout_warning": r.get("fanout_warning"), "purpose": r.get("purpose")}
            for r in queries.get("queries", [])
        ],
        "field_dictionary_coverage": schema.get("dictionary_coverage"),
        "snapshot_sources": [{"table": s["snapshot_table"], "file": s["source_file"], "rows": s["rows"], "sha256": s["sha256"]} for s in schema.get("table_sources") or []],
        "missing_info": uncertainties,
        "limitations": answers.get("limitations", []) + stats.get("notes", []),
        "validation": {"ok": validation.get("ok"), "errors": validation.get("errors", [])},
    }
    result = {
        "case_id": case_id,
        "result": result_body,
        "evidence": evidence,
        "status": status,
        "status_code": status,
        "status_zh": "成功" if status == "ok" else "部分完成",
        "status_reason": "all gates passed" if validation.get("ok") else "validation issues: " + "; ".join(validation.get("errors", [])[:3]),
        "uncertainties": list(dict.fromkeys(str(u) for u in uncertainties if str(u).strip())),
        "output_contract_map": {},
        "output_files": [],
        "source_document": {"case_json": manifest.get("case_json"), "task_md": manifest.get("task_md")},
        "generated_by": "research-database-query-analysis skill (stdlib pipeline)",
    }
    standard = ["result.json", "analysis_results.json", "cleaned_data.csv", "summary_statistics.csv",
                "quality_report.json", "query_results.json", "query_log.jsonl", "sql_queries.sql",
                "charts_manifest.json", "data_dictionary.json", "field_dictionary.json",
                "field_dictionary.md", "schema.md", "answers.json", "evidence.json",
                "code_manifest.json", "reproduce.sh", "checklist.json", "report.md", "validation_results.json"]
    written = {}
    for field, info in (manifest.get("output_contract") or {}).items():
        kind = info.get("kind") if isinstance(info, dict) else "report"
        fname = info.get("filename") if isinstance(info, dict) else str(info)
        if not fname:
            continue
        safe = str(fname).strip("/").replace("..", "_")
        src = KIND_FILE.get(kind, "report.md")
        target = output / safe
        if safe != src:
            target.parent.mkdir(parents=True, exist_ok=True)
            sp = output / src
            if sp.exists():
                target.write_bytes(sp.read_bytes())
            else:
                target.write_text(f"# {field}\n\n(mapped from {src}, which was not produced)\n", encoding="utf-8")
        written[field] = {"file": safe, "kind": kind}
        if field not in RESERVED:
            result[field] = safe
    result["output_contract_map"] = written
    result["output_files"] = sorted(set(standard) | {v["file"] for v in written.values()})
    write_json(output / "result.json", result)
    print(f"assembled: case_id={case_id} status={status} -> {output}")
    print("contract:", json.dumps(written, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
