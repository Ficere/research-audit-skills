#!/usr/bin/env python3
"""assemble_outputs.py -- render draft.md + report + all review-drafting outputs.

Usage:
    python3 assemble_outputs.py --input /input --work /app/work --output /app/output

Runs build_lr.build() as a hard gate, then writes:
    criteria.json, screening.json/csv, themes.json/csv, evidence_table.json/csv,
    claims.json/csv, paragraph_map.json, conflicts.json, gaps.json, uncertainty.json,
    draft.md, audit_report.md, report.md, result.json
and maps every output_contract field of the case to a real file.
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
import build_lr as B  # noqa: E402

SKILL_NAME = "literature-review-drafting"

CANON = {
    "criteria": {"json": "criteria.json"},
    "screening": {"json": "screening.json", "csv": "screening.csv"},
    "themes": {"json": "themes.json", "csv": "themes.csv"},
    "evidence_table": {"json": "evidence_table.json", "csv": "evidence_table.csv"},
    "claims": {"json": "claims.json", "csv": "claims.csv"},
    "paragraph_map": {"json": "paragraph_map.json"},
    "conflicts": {"json": "conflicts.json"},
    "gaps": {"json": "gaps.json"},
    "uncertainty": {"json": "uncertainty.json"},
    "draft": {"md": "draft.md"},
    "audit_report": {"md": "audit_report.md"},
    "report": {"md": "report.md"},
}

CONTRACT_MAP = [
    (("criteria", "standard", "protocol", "eligibility", "inclusion"), "criteria"),
    (("screening", "screen", "selection", "filter", "decision"), "screening"),
    (("theme", "topic", "synthesis_theme"), "themes"),
    (("evidence", "extraction", "matrix", "table"), "evidence_table"),
    (("paragraph", "mapping", "claim_evidence", "trace"), "paragraph_map"),
    (("claim", "claims"), "claims"),
    (("draft", "manuscript", "review_text", "review_draft", "article", "paper"), "draft"),
    (("conflict", "disagree", "oppos"), "conflicts"),
    (("gap", "future", "unanswered"), "gaps"),
    (("uncertain", "limitation", "caveat"), "uncertainty"),
    (("report", "audit", "readme", "writeup"), "audit_report"),
]


def md(v, n=300):
    return L.truncate(str(v if v is not None else ""), n).replace("|", "/").replace("\n", " ")


def _conflict_refs(res):
    refs = {}
    for x in res["conflicts"]["items"]:
        if x.get("claim_id"):
            refs.setdefault(x["claim_id"], []).append(x["conflict_id"])
    return refs


def render_draft(res):
    dm = res.get("draft_metadata") or {}
    counts = res["screening"]["counts"]
    themes_by_id = {t["theme_id"]: t for t in res["themes"]["themes"]}
    conf_refs = _conflict_refs(res)
    claim_by_id = {c["claim_id"]: c for c in res["claims"]["claims"]}
    lines = [f"# {dm.get('title','')}", ""]
    lines.append(f"> 综述草稿 · 基于给定文献集的有限快照（{counts['records_screened']} 条记录；纳入 {counts['include']} 条 / {counts['works_included']} 篇独立工作；{counts['maybe']} 条待定未纳入正文）。")
    lines.append("> 引用键 `[record_id]` 可回链到 `evidence_table.json` 的逐字引文与定位；每条论断的强度/类型/立场与段落对应见 `paragraph_map.json`。")
    lines.append("")
    if dm.get("scope_statement"):
        lines.append(dm["scope_statement"])
        lines.append("")
    lines.append(f"## 引言与范围")
    lines.append("")
    theme_list = "；".join(f"**{t['name']}**（{', '.join(t['member_records'][:6])}{'…' if len(t['member_records']) > 6 else ''}）" for t in res["themes"]["themes"])
    lines.append(f"本综述在既定纳排标准下纳入 {counts['works_included']} 篇独立工作，按文献实际分布归纳为 {len(res['themes']['themes'])} 个主题：{theme_list}。以下各节只陈述纳入证据能够支撑的内容；证据强度不足或存在分歧之处在句中及文末标明。")
    lines.append("")

    for sec in res["paragraph_map"]["sections"]:
        lines.append(f"## {sec['heading']}")
        lines.append("")
        for p in sec["paragraphs"]:
            parts = []
            for c in p["claims"]:
                cites = "".join(f"[{rid}]" for rid in sorted({e["record_id"] for e in c["evidence"]}))
                tags = []
                if c["strength"] in ("weak", "insufficient"):
                    tags.append(f"证据强度：{c['strength']}")
                if c["stance"] in ("mixed", "contradicts"):
                    tags.append(f"立场：{c['stance']}")
                if c["claim_id"] in conf_refs:
                    tags.append("冲突：" + ",".join(conf_refs[c["claim_id"]]))
                tag = f"（{'；'.join(tags)}）" if tags else ""
                sent = f"{c['claim']} {cites}{tag}".strip()
                if c.get("contradicting_evidence"):
                    contra = "；".join(f"[{e['record_id']}]" for e in c["contradicting_evidence"])
                    sent += f"（反证：{contra}）"
                parts.append(sent)
            lines.append(" ".join(parts))
            lines.append("")

    lines.append("## 争议与不一致（Conflicts）")
    lines.append("")
    if not res["conflicts"]["items"]:
        lines.append("纳入证据中未识别到直接冲突。")
        lines.append("")
    for x in res["conflicts"]["items"]:
        lines.append(f"### {x['conflict_id']} — {x['description']}")
        lines.append("")
        for sd in x["sides"]:
            lines.append(f"- `[{sd['record_id']}]` **{sd['position']}**：“{md(sd['quote'], 260)}”（{sd.get('locator','')}）")
        lines.append(f"- 状态：{'未解决，需进一步数据/人工复核' if x['unresolved'] else '已解释'}")
        if x.get("explanation"):
            lines.append(f"- 说明：{x['explanation']}")
        if x.get("data_needed"):
            lines.append(f"- 需要的数据/证据：{x['data_needed']}")
        lines.append("")

    lines.append("## 研究空白（Gaps）")
    lines.append("")
    if not res["gaps"]["items"]:
        lines.append("未记录到空白。")
    for g in res["gaps"]["items"]:
        tname = themes_by_id.get(g["theme_id"], {}).get("name", g["theme_id"])
        lines.append(f"- **{g['gap_id']} / {tname}**（{g['kind']}）：{g['gap']} → 填补需要：{g['what_would_fill']}")
    lines.append("")

    lines.append("## 局限（Limitations）")
    lines.append("")
    for x in res["limitations"]:
        lines.append(f"- {x}")
    for x in (dm.get("limitations") or []):
        lines.append(f"- {x}")
    lines.append("")

    lines.append("## 附：论断—证据对照")
    lines.append("")
    lines.append("| claim | paragraph | strength | type | stance | citations | evidence_ids |")
    lines.append("|---|---|---|---|---|---|---|")
    for c in res["claims"]["claims"]:
        lines.append(f"| {c['claim_id']} | {c['paragraph_id']} | {c['strength']} | {c['type']} | {c['stance']} | {', '.join(sorted({e['record_id'] for e in c['evidence']})) or '—'} | {', '.join(c['evidence_ids']) or '—'} |")
    lines.append("")
    return "\n".join(lines) + "\n"


def build_report_md(res, draft_md):
    dm = res.get("draft_metadata") or {}
    counts = res["screening"]["counts"]
    crit = res["analysis"].get("criteria") or {}
    lines = ["# 文献综述生成报告：从筛选、主题、证据表到可回链草稿", ""]
    lines.append(f"- case_id: `{res['screening'].get('case_id','')}`")
    lines.append(f"- 研究问题: {res['screening'].get('research_question','')}")
    lines.append(f"- 草稿标题: {dm.get('title','')}")
    lines.append(f"- 范围: 给定文献集有限快照（{counts['records_screened']} 条记录）；未在线检索、未全局召回、未人工双筛。")
    lines.append("")
    lines.append("## 1. 筛选标准（先于写作写明）与筛选结果")
    lines.append("")
    lines.append(f"- 应用顺序：{crit.get('application_order','')}")
    lines.append(f"- 冲突处理：{crit.get('conflict_policy','')}")
    lines.append("")
    lines.append("| id | 类型 | 条款 | 判定方式 | 优先级 | 硬约束 |")
    lines.append("|---|---|---|---|---:|---|")
    for c in crit.get("clauses", []):
        lines.append(f"| {c.get('id')} | {c.get('type')} | {md(c.get('rule'), 220)} | {md(c.get('operationalisation'), 180)} | {c.get('priority','')} | {c.get('hard','')} |")
    lines.append("")
    lines.append(f"筛选计数：include **{counts['include']}** 条记录（{counts['works_included']} 篇独立工作）· maybe **{counts['maybe']}** · exclude **{counts['exclude']}**；合并重复/版本记录 {counts['duplicates_or_versions_merged']} 条。")
    lines.append("")
    lines.append("| record | decision | reason codes | quote (locator) | reason | themes | title |")
    lines.append("|---|---|---|---|---|---|---|")
    for row in res["screening"]["records"]:
        ev = row.get("evidence") or {}
        lines.append(f"| `{row['record_id']}` | **{row['decision']}** | {', '.join(row['reason_codes']) or '—'} | {md(ev.get('quote',''), 90) if ev else '—'} ({ev.get('locator','') if ev else ''}) | {md(row['reason'], 130)} | {', '.join(row.get('themes', [])) or '—'} | {md(row['title'], 80)} |")
    lines.append("")
    if counts.get("exclude_reason_counts"):
        lines.append("- 排除理由分布：" + "; ".join(f"{k}={v}" for k, v in counts["exclude_reason_counts"].items()))
    if res["screening"].get("ambiguities"):
        lines.append("- 未合并的可疑重复：" + "; ".join(f"{a['type']}:{','.join(a['record_ids'])}" for a in res["screening"]["ambiguities"]))
    lines.append("")
    lines.append("## 2. 主题归纳（从文献中长出来，不是通用框架）")
    lines.append("")
    lines.append("| theme | 名称 | 定义 | 纳入规则 | 边界 | 成员 | 子主题 | 重叠声明 |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for t in res["themes"]["themes"]:
        lines.append(f"| {t['theme_id']} | **{md(t['name'], 80)}** | {md(t['definition'], 160)} | {md(t['inclusion_rule'], 140)} | {md(t['boundary_note'], 120)} | {', '.join(t['member_records'])} | {md(', '.join(map(str,t.get('subthemes',[]))),80)} | {', '.join(t.get('overlaps_with',[])) or '—'} |")
    lines.append("")
    lines.append(f"覆盖：{len(res['themes']['coverage']['covered_works'])}/{len(res['themes']['coverage']['included_work_ids'])} 篇纳入工作已归入主题；未覆盖：{res['themes']['coverage']['uncovered'] or '无'}。")
    lines.append("")
    lines.append("## 3. 证据表（可定位、可回链）")
    lines.append("")
    lines.append("| evidence | record | theme | design | population | intervention/comparator | outcomes | key finding | strength | quote (locator) |")
    lines.append("|---|---|---|---|---|---|---|---|---|---|")
    for e in res["evidence_table"]["rows"]:
        lines.append(f"| {e['evidence_id']} | `{e['record_id']}` | {e['theme_id']} | {md(e['design'], 60)} | {md(e['population'], 70)} | {md(e['intervention'], 60)} / {md(e['comparator'], 40)} | {md(e['outcomes'], 70)} | {md(e['key_finding'], 110)} | {e['evidence_strength']} | \"{md(e['quote'], 90)}\" ({e.get('locator','')}) |")
    lines.append("")
    lines.append("完整字段（含 limitations、引文匹配模式）见 `evidence_table.json/csv`。")
    lines.append("")
    lines.append("## 4. 段落—论断—证据对应")
    lines.append("")
    for sec in res["paragraph_map"]["sections"]:
        lines.append(f"### {sec['section_id']} {sec['heading']}（{sec['theme_id']}）")
        for p in sec["paragraphs"]:
            lines.append(f"- 段落 **{p['paragraph_id']}**（{p['topic']}）：claims {', '.join(p['claim_ids'])}；证据 " + "; ".join(f"{c['claim_id']}→{','.join(c['citations'])}" for c in p["claims"]))
    lines.append("")
    lines.append("## 5. 综述草稿（与 draft.md 一致）")
    lines.append("")
    body = draft_md.split("\n", 1)[1] if "\n" in draft_md else draft_md
    lines.append(body.strip())
    lines.append("")
    lines.append("## 6. 输入、版本与复跑")
    lines.append("")
    if res["queries_in"]:
        lines.append("- 输入查询（原样保留）：" + "; ".join(f"`{q['query_id']}`: {md(q['query'], 160)}" for q in res["queries_in"]))
    lines.append("- 流程：写定 standard → 逐条筛选 → 主题归纳 → 证据表 → 论断（带引文/强度/类型/立场）→ 段落映射 → 渲染草稿。")
    lines.append("- 复跑：`python3 scripts/build_lr.py --work /app/work && python3 scripts/assemble_outputs.py --input /input --work /app/work --output /app/output`；同一 `analysis.json` + 快照 → 相同草稿与计数（渲染确定性）。")
    lines.append("- 判断留痕：`work/analysis.json` 保存全部筛选理由、主题定义、证据字段、论断与段落安排，可逐条复核或改后重跑。")
    lines.append("")
    lines.append("## 7. 诚实声明")
    lines.append("")
    lines.append("- 只覆盖给定文献快照；未执行在线检索/全局召回/人工双筛；`maybe` 记录未进入正文结论。")
    lines.append("- 草稿由结构化论断渲染，引用键可回链到逐字证据；论断强度与措辞由门禁校验；冲突并列呈现，空白落到证据缺口。")
    lines.append("- 不输出平台分数或未发生的对照；不补造文献、数据或效应量。")
    lines.append("")
    return "\n".join(lines) + "\n"


def materialize(out_dir, canonical, target_rel):
    target = out_dir / target_rel
    target.parent.mkdir(parents=True, exist_ok=True)
    src_map = CANON.get(canonical, {})
    tsuf = target.suffix.lower().lstrip(".")
    if tsuf in src_map:
        src_name = src_map[tsuf]
    elif "json" in src_map:
        src_name = src_map["json"]
    elif "md" in src_map:
        src_name = src_map["md"]
    elif "csv" in src_map:
        src_name = src_map["csv"]
    else:
        return
    src = out_dir / src_name
    if not src.exists() or src.resolve() == target.resolve():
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
        shutil.copyfile(src, target)


def write_canonical(out_dir, res, draft_md, report_md):
    out_dir.mkdir(parents=True, exist_ok=True)
    for name in ("criteria", "screening", "themes", "evidence_table", "claims", "paragraph_map", "conflicts", "gaps", "uncertainty"):
        L.write_json(out_dir / f"{name}.json", res[name])
    L.write_text(out_dir / "draft.md", draft_md)
    L.write_text(out_dir / "audit_report.md", report_md)
    L.write_text(out_dir / "report.md", report_md)

    srows = []
    for row in res["screening"]["records"]:
        ev = row.get("evidence") or {}
        srows.append({
            "record_id": row["record_id"], "title": row["title"], "year": row["year"], "type": row["publication_type"],
            "doi": row["doi"], "container": row["container"], "decision": row["decision"],
            "reason_codes": row["reason_codes"], "reason": row["reason"], "quote": ev.get("quote", ""),
            "locator": ev.get("locator", ""), "themes": row.get("themes", []), "merge_group": row.get("merge_group", ""),
            "is_canonical": row.get("is_canonical", ""), "in_included_work": row.get("in_included_work", ""),
            "flags": row.get("flags", []), "missing_metadata": row.get("missing_metadata", []), "source_location": row.get("source_location", ""),
        })
    L.write_csv(out_dir / "screening.csv", srows)

    trows = []
    for t in res["themes"]["themes"]:
        trows.append({
            "theme_id": t["theme_id"], "name": t["name"], "definition": t["definition"], "inclusion_rule": t["inclusion_rule"],
            "boundary_note": t["boundary_note"], "member_records": t["member_records"], "subthemes": t.get("subthemes", []),
            "overlaps_with": t.get("overlaps_with", []), "n_records": t.get("n_records", 0),
            "n_evidence_rows": t.get("n_evidence_rows", 0), "evidence_strength_counts": t.get("evidence_strength_counts", {}),
        })
    L.write_csv(out_dir / "themes.csv", trows)

    erows = []
    for e in res["evidence_table"]["rows"]:
        erows.append({
            "evidence_id": e["evidence_id"], "record_id": e["record_id"], "theme_id": e["theme_id"], "title": e["title"],
            "year": e["year"], "type": e["publication_type"], "doi": e["doi"], "design": e["design"],
            "population": e["population"], "intervention": e["intervention"], "comparator": e["comparator"],
            "outcomes": e["outcomes"], "key_finding": e["key_finding"], "limitations": e["limitations"],
            "evidence_strength": e["evidence_strength"], "quote": e["quote"], "locator": e["locator"],
            "quote_found": e["quote_found"],
        })
    L.write_csv(out_dir / "evidence_table.csv", erows)

    crows = []
    for c in res["claims"]["claims"]:
        crows.append({
            "claim_id": c["claim_id"], "paragraph_id": c["paragraph_id"], "theme_id": c["theme_id"], "type": c["type"],
            "strength": c["strength"], "stance": c["stance"], "claim": c["claim"],
            "evidence_record_ids": sorted({e["record_id"] for e in c["evidence"]}), "evidence_ids": c["evidence_ids"],
            "contradicting_record_ids": sorted({e["record_id"] for e in c["contradicting_evidence"]}),
            "evidence_strength_summary": c.get("evidence_strength_summary", {}),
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

    draft_md = render_draft(res)
    report_md = build_report_md(res, draft_md)
    write_canonical(out_dir, res, draft_md, report_md)
    L.write_text(work / "draft.md", draft_md)

    contract = L.read_json(work / "contract.json").get("items", []) if (work / "contract.json").exists() else []
    model = res["model"]
    counts = res["screening"]["counts"]

    result = {}
    mapped = []
    for c in contract:
        field = c["field"]
        canonical = L.guess_target(field, c.get("description", ""), CONTRACT_MAP)
        if canonical and canonical in CANON:
            target_rel = L.safe_relpath(c.get("target", ""), (CANON[canonical].get("json") or CANON[canonical].get("md") or CANON[canonical].get("csv")))
            materialize(out_dir, canonical, target_rel)
            result[field] = target_rel
            mapped.append({"field": field, "target": target_rel, "canonical": canonical})
        else:
            target_rel = L.safe_relpath(c.get("target", "") or (L.safe_slug(field, 40) + ".json"), L.safe_slug(field, 40) + ".json")
            payload = {
                "field": field, "description": c.get("description", ""), "case_id": counts.get("case_id", "") or res["screening"].get("case_id", ""),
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
        "case_id": res["screening"].get("case_id", ""),
        "skill": {"name": SKILL_NAME, "version": L.SKILL_VERSION},
        "status": "ok" if counts["include"] > 0 else "partial",
        "summary": "Screened {n} records: {inc} included ({works} works), {maybe} maybe, {ex} excluded; induced {nt} themes; {ne} evidence rows; {nc} grounded claims in {np} paragraphs; {nx} conflicts; {ng} gaps; rendered draft.md.".format(
            n=counts["records_screened"], inc=counts["include"], works=counts["works_included"], maybe=counts["maybe"], ex=counts["exclude"],
            nt=len(res["themes"]["themes"]), ne=len(res["evidence_table"]["rows"]), nc=len(res["claims"]["claims"]),
            np=sum(len(s["paragraphs"]) for s in res["paragraph_map"]["sections"]), nx=res["conflicts"]["count"], ng=res["gaps"]["count"]),
        "research_question": res["screening"].get("research_question", ""),
        "draft_title": res["draft_metadata"].get("title", ""),
        "counts": counts,
        "included_work_ids": res["work_ids"],
        "theme_ids": [t["theme_id"] for t in res["themes"]["themes"]],
        "claim_ids": [c["claim_id"] for c in res["claims"]["claims"]],
        "conflict_ids": [c["conflict_id"] for c in res["conflicts"]["items"]],
        "gap_ids": [g["gap_id"] for g in res["gaps"]["items"]],
        "outputs": {f"{k}_{ext}": v[ext] for k, v in CANON.items() for ext in v},
        "output_contract_fields": mapped,
        "uncertainty": res["uncertainty"],
        "sources": {
            "case_file": model.get("case_file", ""),
            "input_files": [{"path": f["path"], "sha256": f.get("sha256", ""), "blocks": f.get("n_blocks", 0)} for f in (L.read_json(work / "source_text.json").get("files", []) if (work / "source_text.json").exists() else [])],
            "record_count": counts["records_screened"],
        },
        "run": {
            "skill_version": L.SKILL_VERSION, "timestamp_utc": L.iso_now(),
            "python": platform.python_version(), "platform": platform.platform(),
            "scripts": ["discover_input.py", "extract_sources.py", "make_analysis.py", "build_lr.py", "assemble_outputs.py"],
            "analysis_file": "work/analysis.json", "validation_ok": True, "warnings": res["warnings"],
        },
    }
    for k, v in meta.items():
        if k == "case_id":
            result["case_id"] = v
        elif k not in result:
            result[k] = v
    result.setdefault("case_id", res["screening"].get("case_id", ""))
    result.setdefault("status", meta["status"])
    if "status" in [c["field"] for c in contract]:
        result["status_note"] = "contract field 'status' points to a file; see status_summary"
        result["status_summary"] = meta["status"]

    L.write_json(out_dir / "result.json", result)
    L.write_json(work / "run_notes.json", {"status": meta["status"], "run": meta["run"], "validation": {"ok": True, "warnings": res["warnings"]}, "canonical_outputs": meta["outputs"], "contract_fields": mapped})

    print(json.dumps({
        "ok": True, "output_dir": str(out_dir), "files": sorted(p.name for p in out_dir.iterdir() if p.is_file()),
        "contract_fields": mapped, "status": meta["status"], "counts": counts,
        "themes": len(res["themes"]["themes"]), "claims": len(res["claims"]["claims"]),
        "conflicts": res["conflicts"]["count"], "gaps": res["gaps"]["count"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
