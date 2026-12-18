#!/usr/bin/env python3
"""Assemble the benchmark/evaluation deliverables under /app/output.

  python3 build_report.py --work /app/work --outputs /app/output

Runs the design gate, deterministic scoring twice (reproducibility digest), then writes:
evaluation_report.md, items.json, reference_answers.json, anchors.json, anchor_revisions.json,
submissions.json, ratings.json, agreement.json, scores.json, failure_analysis.json,
evidence_map.json, change_log.json, reproducibility.json, status.json, result.json.
result.json contains case_id + every output_contract field (relative paths).
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bmlib as B
import check_design as CD
import validate as V

SCRIPTS = Path(__file__).resolve().parent


def esc(s):
    return str(s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def contract_map(inputs):
    contract = inputs.get("output_contract") or {}
    mapping = {}
    for key in contract:
        k = key.lower()
        if key == "case_id":
            mapping[key] = inputs.get("case_id")
        elif any(w in k for w in ("deliver", "benchmark", "itemset", "items", "taskset", "task_set", "题集", "题面")):
            mapping[key] = "items.json"
        elif any(w in k for w in ("reference", "answer", "参考答案")):
            mapping[key] = "reference_answers.json"
        elif any(w in k for w in ("anchor", "rubric", "锚点")):
            mapping[key] = "anchors.json"
        elif any(w in k for w in ("score", "rating", "评分", "得分")):
            mapping[key] = "scores.json"
        elif any(w in k for w in ("report", "评测报告", "报告")):
            mapping[key] = "evaluation_report.md"
        elif any(w in k for w in ("evidence", "证据")):
            mapping[key] = "evidence_map.json"
        elif any(w in k for w in ("change", "log", "修改", "记录")):
            mapping[key] = "change_log.json"
        elif any(w in k for w in ("reproduc", "复现")):
            mapping[key] = "reproducibility.json"
        elif any(w in k for w in ("agreement", "consistency", "一致性")):
            mapping[key] = "agreement.json"
        elif any(w in k for w in ("fail", "失败")):
            mapping[key] = "failure_analysis.json"
        elif any(w in k for w in ("status", "状态")):
            mapping[key] = "status.json"
        else:
            mapping[key] = f"contract_extra/{key}.json"
    return mapping


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--outputs", default="/app/output")
    args = ap.parse_args()
    work, out = Path(args.work), Path(args.outputs)
    out.mkdir(parents=True, exist_ok=True)

    errs, warns, dstats = CD.validate_design(work)
    if errs:
        print("BUILD FAILED (design validation):")
        for e in errs:
            print("  -", e)
        sys.exit(2)
    inputs = B.read_json(work / "inputs.json")
    config = inputs["config"]
    if not (work / "final_ratings.json").exists():
        print("BUILD FAILED: work/final_ratings.json missing. Run compare_ratings.py, write "
              "work/adjudication.json for every major disagreement, rerun compare_ratings.py, then score.py.")
        sys.exit(2)

    # deterministic scoring, twice
    digests = []
    for run in (1, 2):
        p = subprocess.run([sys.executable, str(SCRIPTS / "score.py"), "--work", str(work)],
                           capture_output=True, text=True)
        if p.returncode != 0:
            print("SCORE FAILED:", (p.stderr or p.stdout or "").strip()[-1500:])
            sys.exit(2)
        s = B.read_json(work / "scores.json")
        digests.append(s.get("determinism_digest"))
    if digests[0] != digests[1]:
        print("BUILD FAILED: scoring is not deterministic (digests differ)")
        sys.exit(2)
    ts = B.now()
    items_doc = B.read_json(work / "items.json")
    ref_doc = B.read_json(work / "reference_answers.json")
    anchors = B.read_json(work / "anchors.json")
    revs = B.read_json(work / "anchor_revisions.json")
    subs_doc = B.read_json(work / "submissions.json")
    a_doc = B.read_json(work / "rater_a.json")
    b_doc = B.read_json(work / "rater_b.json")
    final_doc = B.read_json(work / "final_ratings.json")
    agreement = B.read_json(work / "agreement.json")
    scores = B.read_json(work / "scores.json")
    fa = B.read_json(work / "failure_analysis.json")
    adj_doc = B.read_json(work / "adjudication.json", {}) or {}
    items = items_doc["items"]
    subs = subs_doc["submissions"]
    item_by_id = {it["item_id"]: it for it in items}
    sub_by_id = {s["submission_id"]: s for s in subs}
    answers = ref_doc["answers"]
    scale = config["score_scale"]
    dims = config["dimensions"]
    anchors_by_dim = {d["dimension"]: d for d in anchors["dimensions"]}

    # copy design/result artifacts verbatim
    for f in ("items.json", "reference_answers.json", "anchors.json", "anchor_revisions.json",
              "submissions.json", "agreement.json", "scores.json", "failure_analysis.json"):
        shutil.copy2(work / f, out / f)
    B.write_json(out / "ratings.json", {
        "case_id": inputs.get("case_id"), "generated_at": ts,
        "scale": scale, "dimensions": dims,
        "rater_a": a_doc.get("ratings", []), "rater_b": b_doc.get("ratings", []),
        "final": final_doc.get("ratings", []), "adjudicated": final_doc.get("adjudicated", []),
        "method_note": final_doc.get("method_note"),
    })

    # evidence map
    entries = []
    evidences = {}
    for doc in (a_doc, b_doc):
        tag = doc.get("rater", "?")
        for r in doc.get("ratings", []):
            k = (r["submission_id"], r["item_id"], r["dimension"])
            evidences.setdefault(k, []).extend(
                [{"rater": tag, "locator": e.get("locator"), "quote": e.get("quote"), "verified": True}
                 for e in r.get("evidence", [])])
    ft_by_key = {}
    for doc in (a_doc, b_doc):
        for r in doc.get("ratings", []):
            k = (r["submission_id"], r["item_id"], r["dimension"])
            ft_by_key.setdefault(k, set()).add(r.get("failure_type", "other"))
    for f in final_doc["ratings"]:
        k = (f["submission_id"], f["item_id"], f["dimension"])
        ad = anchors_by_dim.get(f["dimension"], {})
        lv = next((x for x in ad.get("levels", []) if x.get("level") == f["level"]), {})
        entries.append({
            "submission_id": f["submission_id"], "item_id": f["item_id"], "dimension": f["dimension"],
            "final_level": f["level"], "rater_a_level": f["rater_a"], "rater_b_level": f["rater_b"],
            "final_method": f.get("method"),
            "anchor_observable": lv.get("observable", ""),
            "failure_types": sorted(ft_by_key.get(k, set())),
            "quotes": evidences.get(k, []),
            "note": f.get("rationale", ""),
        })
    B.write_json(out / "evidence_map.json", {
        "case_id": inputs.get("case_id"), "generated_at": ts,
        "note": "Every final rating is linked to the anchor observable, both raters' quotes (verified verbatim "
                "in the submission) and the adjudication rationale where applicable.",
        "entries": entries,
    })

    # change log
    adjudicated = final_doc.get("adjudicated", [])
    B.write_json(out / "change_log.json", {
        "case_id": inputs.get("case_id"), "generated_at": ts,
        "items": len(items),
        "summary": {
            "items": len(items), "reference_answers": len(answers),
            "acceptable_variants": sum(1 for a in answers if a.get("kind") == "acceptable_variant"),
            "anchors_version": anchors.get("version"),
            "dimensions": len(dims), "levels": list(range(scale["min"], scale["max"] + 1)),
            "submissions": len(subs),
            "provided_submissions": sum(1 for s in subs if s.get("source") == "provided"),
            "calibration_submissions": sum(1 for s in subs if s.get("source") == "calibration"),
            "rater_pairs": agreement.get("n_pairs"),
            "major_disagreements": len(agreement.get("major_disagreements", [])),
            "minor_disagreements": len(agreement.get("minor_disagreements", [])),
            "adjudicated_pairs": len(adjudicated),
            "anchor_revisions": len(revs.get("revisions", [])) if revs else 0,
        },
        "changes": [
            {"change": "item set authored/validated", "detail": f"{len(items)} items with source-anchored must_include, "
                                                                 f"acceptable variants, forbidden errors and completion rules"},
            {"change": "reference answers", "detail": f"{len(answers)} answers; primary + acceptable variants; "
                                                      f"substantive errors separated from style variations"},
            {"change": "scoring anchors", "detail": f"{anchors.get('version')} with {len(dims)} dimensions x "
                                                    f"{len(range(scale['min'], scale['max'] + 1))} observable levels"},
            {"change": "dual blind rating", "detail": f"{agreement.get('n_pairs')} pairs rated independently; "
                                                      f"exact agreement {agreement.get('overall', {}).get('exact_agreement')}"},
            {"change": "adjudication", "detail": [{"pair": f"{p['submission_id']}/{p['item_id']}/{p['dimension']}",
                                                   "rater_a": p["rater_a"], "rater_b": p["rater_b"],
                                                   "final_level": p["final_level"], "cause": p["cause"]}
                                                  for p in adjudicated]},
            {"change": "anchor revisions proposed", "detail": [r["revision_id"] + " " + r["dimension"] + " L" + str(r["level"])
                                                               for r in (revs or {}).get("revisions", [])]},
            {"change": "failure-driven improvements", "detail": fa.get("overall_suggestions", [])},
        ],
        "version": "evaluation-v1",
    })

    # evaluation report
    L = []
    L.append(f"# 学术写作 Benchmark 与评测报告 — {inputs.get('case_id')}")
    L.append("")
    L.append(f"- 生成时间：{ts}")
    L.append(f"- 案例：`{inputs.get('case_id')}`；材料文件：{', '.join(m['path'] for m in inputs.get('materials', [])) or '(none)'}")
    L.append(f"- 题量：{len(items)}；提交：{len(subs)}（官方 {sum(1 for s in subs if s.get('source') == 'provided')}，"
             f"校准 {sum(1 for s in subs if s.get('source') == 'calibration')}）；"
             f"维度：{len(dims)}；评分刻度：{scale['min']}–{scale['max']}；锚点版本：{anchors.get('version')}")
    L.append("- **诚实说明**：若没有官方提交，本报告使用技能自造的校准提交（明确标注 `source=calibration`）"
             "来检验锚点可用性与评分一致性，不代表官方案例结果；双评为同一 Agent 的两次独立盲评（不是独立真人评分员），"
             "见 §9 限制。")
    L.append("")
    L.append("## 1. 任务与范围")
    L.append("")
    brief = inputs.get("brief", {})
    L.append(str(brief.get("task_instruction") or "(未提供 task_instruction)").strip()[:1200])
    L.append("")
    if inputs.get("task_instruction"):
        L.append("题面指令摘录：" + str(inputs.get("task_instruction"))[:600])
        L.append("")
    L.append("### 1.1 六个方向的覆盖（题集—参考答案—锚点—一致性—复现—报告）")
    L.append("")
    L.append("| 方向 | 本案例的落点 | 产物 |")
    L.append("|---|---|---|")
    L.append(f"| 任务集设计 | {len(items)} 道可判定题：输入材料 + 指令/格式/字数/必需要点 + 可接受变体 + 不可接受错误 + 完成判定 | `items.json` |")
    L.append(f"| 参考答案 | {len(answers)} 份答案（primary + acceptable_variant），区分风格变体与实质错误，带逐字来源引用 | `reference_answers.json` |")
    L.append(f"| 评分锚点 | {len(dims)} 个维度 × {len(range(scale['min'], scale['max'] + 1))} 档可观察现象 + 示例 + 分歧/修订政策 | `anchors.json` |")
    L.append(f"| 标注一致性 | 双评盲评 {agreement.get('n_pairs')} 对；精确一致 {agreement.get('overall', {}).get('exact_agreement', 0):.1%}、"
             f"相邻一致 {agreement.get('overall', {}).get('adjacent_agreement', 0):.1%}、加权 kappa "
             f"{agreement.get('overall', {}).get('quadratic_weighted_kappa')}；{len(agreement.get('major_disagreements', []))} 处分歧 >1 档"
             f"已裁定 {len(adjudicated)} 对；锚点修订 {len((revs or {}).get('revisions', []))} 条 | `agreement.json`、`ratings.json` |")
    L.append("| 运行复现 | 固定输入哈希、命令、环境、两次确定性打分的摘要一致 | `reproducibility.json` |")
    L.append("| 评测报告 | 逐题得分、证据引用、失败类型与改进建议；失败归因到题面/参考答案/锚点/执行 | 本报告 |")
    L.append("")
    L.append("## 2. 题集（题面）")
    L.append("")
    for it in items:
        L.append(f"### {it['item_id']} — {it.get('title') or it.get('type')}（{it.get('type')} · {it.get('difficulty')}）")
        L.append("")
        L.append("**题面**：")
        L.append("")
        L.append("> " + str(it["prompt"]).replace("\n", "\n> "))
        L.append("")
        L.append(f"- 输入材料定位：{', '.join(it.get('input_refs', []))}")
        L.append(f"- 完成判定（可观察）：{it.get('completion_rule')}")
        L.append(f"- 来源保真规则：{it.get('source_fidelity')}")
        L.append("- 必需要点：")
        for m in it.get("must_include", []):
            ev = "; ".join(f"`{e.get('locator')}` \"{str(e.get('quote'))[:80]}\"" for e in m.get("evidence", []))
            L.append(f"  - {m.get('point')} — 证据：{ev}")
        L.append("- 可接受变体：" + "；".join(it.get("acceptable_variants", [])))
        L.append("- 不可接受错误：" + "；".join(it.get("forbidden_errors", [])))
        L.append("")
    L.append("## 3. 参考答案（好答案与不可接受的差异）")
    L.append("")
    by_item = {}
    for a in answers:
        by_item.setdefault(a["item_id"], []).append(a)
    for it in items:
        L.append(f"### {it['item_id']}")
        L.append("")
        for a in by_item.get(it["item_id"], []):
            L.append(f"- **{a['answer_id']}**（{a.get('kind')}，{len(str(a.get('text', '')))} 字符）：覆盖必需要点 "
                     f"{len(a.get('covers_must_include', []))}/{len(it.get('must_include', []))}；"
                     f"引用 {len(a.get('citations', []))} 条；变体说明 {len(a.get('variation_notes', []))} 条；"
                     f"实质错误 {len(a.get('substantive_errors', []))} 条")
            for vn in a.get("variation_notes", []):
                L.append(f"  - 可接受差异：{vn}")
            for se in a.get("substantive_errors", []):
                L.append(f"  - 不可接受：{se.get('error')}（{se.get('why')}）")
        L.append("")
        L.append("（完整参考答案文本与逐字引用见 `reference_answers.json`。）")
        L.append("")
    L.append("## 4. 评分锚点")
    L.append("")
    L.append(f"- 刻度：{scale['min']}–{scale['max']}；维度与权重：" +
             "，".join(f"{d}={config['weights'].get(d, 1.0)}" for d in dims))
    L.append(f"- 分歧政策：{anchors.get('disagreement_policy')}")
    L.append(f"- 修订政策：{anchors.get('revision_policy')}")
    L.append("")
    L.append("| 维度 | 档 | 可观察现象 | 示例 |")
    L.append("|---|---:|---|---|")
    for d in anchors["dimensions"]:
        for lv in d["levels"]:
            L.append(f"| {d['dimension']} | {lv['level']} | {str(lv.get('observable', ''))[:160]} | {str(lv.get('example', ''))[:80]} |")
    L.append("")
    L.append("## 5. 双评一致性、分歧裁定与锚点修订")
    L.append("")
    L.append("| 维度 | 对数 | 精确一致 | 相邻一致（≤1 档） | 平均绝对差 | 二次加权 kappa |")
    L.append("|---|---:|---:|---:|---:|---:|")
    for d, s in agreement.get("dimensions", {}).items():
        L.append(f"| {d} | {s['n']} | {s['exact_agreement']:.1%} | {s['adjacent_agreement']:.1%} | "
                 f"{s['mean_abs_diff']} | {s['quadratic_weighted_kappa']} |")
    o = agreement.get("overall", {})
    L.append(f"| **总体** | **{o.get('n', 0)}** | **{o.get('exact_agreement', 0):.1%}** | "
             f"**{o.get('adjacent_agreement', 0):.1%}** | **{o.get('mean_abs_diff')}** | "
             f"**{o.get('quadratic_weighted_kappa')}** |")
    L.append("")
    L.append(f"- 主要分歧（|A−B|≥2 档）：{len(agreement.get('major_disagreements', []))} 处；"
             f"轻微分歧（正好 1 档）：{len(agreement.get('minor_disagreements', []))} 处；"
             f"已裁定：{len(adjudicated)} 对。")
    L.append(f"- 双评独立性说明：{agreement.get('independence_note') or '两次独立盲评；先完成 A 再独立完成 B；不相互参考分数。'}")
    L.append("")
    if adjudicated:
        L.append("### 5.1 裁定记录")
        L.append("")
        L.append("| 提交/题/维度 | A | B | 最终 | 原因 | 裁定理由 |")
        L.append("|---|---:|---:|---:|---|---|")
        for p in adjudicated:
            L.append(f"| {p['submission_id']}/{p['item_id']}/{p['dimension']} | {p['rater_a']} | {p['rater_b']} | "
                     f"{p['final_level']} | {p['cause']}（{B.FAILURE_LABELS.get(p['cause'], p['cause'])}） | "
                     f"{str(p.get('rationale', ''))[:140]} |")
        L.append("")
    rlist = (revs or {}).get("revisions", [])
    L.append("### 5.2 锚点修订（由评分分歧反推锚点缺陷，不改本次分数）")
    L.append("")
    if rlist:
        L.append("| 修订 | 维度/档 | 旧现象 | 新现象（下一版锚点） | 状态 |")
        L.append("|---|---|---|---|---|")
        for r in rlist:
            L.append(f"| {r['revision_id']} | {r['dimension']} L{r['level']} | {str(r.get('old_observable', ''))[:90]} | "
                     f"{str(r.get('revised_observable', ''))[:120]} | {r.get('status')} |")
        L.append("")
        L.append(f"锚点版本：本次评分使用 `{revs.get('anchors_version_used')}`；修订将进入 `{revs.get('proposed_version')}`，"
                 "不回溯修改本次评分（保持复现性）。")
        L.append("")
    else:
        L.append("本次未发现需要修订的锚点（或无 `anchor_ambiguity` 裁定的分歧）。")
        L.append("")
    L.append("## 6. 逐题评分（得分、证据、失败类型、改进建议）")
    L.append("")
    sc_by_item = {x["item_id"]: x for x in scores.get("item_scores", [])}
    fa_by_item = {x["item_id"]: x for x in fa.get("items", [])}
    for it in items:
        iid = it["item_id"]
        sc = sc_by_item.get(iid, {})
        fi = fa_by_item.get(iid, {})
        L.append(f"### {iid} — 均分 {sc.get('mean_score_percent'):.1f}%（min {sc.get('min_score_percent'):.1f}% / max {sc.get('max_score_percent'):.1f}%）")
        L.append("")
        L.append("| 提交 | 来源 | " + " | ".join(dims) + " | 得分 | 失败类型 |")
        L.append("|---|---|" + "---|" * len(dims) + "---|---|")
        for row in sc.get("submissions", []):
            s = sub_by_id.get(row["submission_id"], {})
            ft = vi = None
            for pf in fi.get("per_submission", []):
                if pf["submission_id"] == row["submission_id"]:
                    ft = ", ".join(pf["failure_types"]) or "none"
            lv = " | ".join(str(row["levels"].get(d)) for d in dims)
            L.append(f"| {row['submission_id']} | {s.get('source', '')} | {lv} | {row['score_percent']:.1f}% | {ft} |")
        L.append("")
        if fi.get("dominant_failure_types"):
            L.append("- 主导失败类型：" + "、".join(f"`{t}`（{B.FAILURE_LABELS.get(t, t)}）" for t in fi["dominant_failure_types"]))
            for sg in fi.get("suggestions", []):
                L.append(f"  - 改进建议（{sg['failure_type']}）：{sg['suggestion']}")
        else:
            L.append("- 主导失败类型：无（所有维度均达最高档或失败类型未归类）")
        L.append("")
        L.append("评分证据（每条最终评分对应的提交引文与锚点现象）：")
        L.append("")
        for e in entries:
            if e["item_id"] != iid:
                continue
            qs = "; ".join(f"{q['rater']}: `{q['locator']}` \"{str(q['quote'])[:70]}\"" for q in e["quotes"][:3])
            L.append(f"- {e['submission_id']} / {e['dimension']} = {e['final_level']}（A={e['rater_a_level']}, B={e['rater_b_level']}, "
                     f"{e['final_method']}）— 锚点：{str(e['anchor_observable'])[:90]}；引文：{qs}")
        L.append("")
    L.append("## 7. 总体得分")
    L.append("")
    L.append("| 提交 | 来源 | 平均得分 | 提交数 |")
    L.append("|---|---|---:|---:|")
    for s in scores.get("submission_overall", []):
        L.append(f"| {s['submission_id']} | {s.get('source', '')} | {s.get('mean_score_percent')}% | {s.get('n_items')} |")
    L.append("")
    L.append("公式：" + scores.get("formula", ""))
    L.append("")
    L.append("## 8. 失败类型与改进建议（差距出在题面、答案、锚点还是执行）")
    L.append("")
    if fa.get("overall_suggestions"):
        L.append("| 失败类型 | 次数 | 含义 | 改进建议 |")
        L.append("|---|---:|---|---|")
        for x in fa["overall_suggestions"]:
            L.append(f"| {x['failure_type']} | {x['count']} | {B.FAILURE_LABELS.get(x['failure_type'], '')} | {x['suggestion']} |")
        L.append("")
    else:
        L.append("无失败类型记录（所有评分均为最高档）。")
        L.append("")
    L.append("## 9. 复现记录与限制")
    L.append("")
    rp = B.read_json(work / "reproducibility_plan.json", {}) or {}
    L.append(f"- 输入文件（sha256）：{len(inputs.get('input_files', []))} 个；"
             f"题集/答案/锚点/提交/评分文件哈希见 `reproducibility.json`。")
    L.append(f"- 确定性打分重复运行：两次摘要 {digests[0][:16]} 一致。")
    L.append(f"- 环境：Python {sys.version.split()[0]}，仅标准库，无网络；命令："
             + "；".join(f"`{c}`" for c in (rp.get("commands") or [
                 "python3 scripts/ingest.py --input /input --work /app/work",
                 "python3 scripts/check_design.py --work /app/work",
                 "python3 scripts/compare_ratings.py --work /app/work",
                 "python3 scripts/score.py --work /app/work",
                 "python3 scripts/build_report.py --work /app/work --outputs /app/output"])))
    L.append("")
    L.append("限制：")
    L.append("- 双评是同一 Agent 的两次独立盲评，不是独立真人评分员；一致性统计用于检验锚点可操作性与分歧定位，不等同于人工标注一致性。")
    if any(s.get("source") == "calibration" for s in subs):
        L.append("- 无官方提交时使用自造校准提交（`source=calibration`）检验锚点与评分流程；它们不是正式案例输出，也不代表真实模型排名。")
    L.append("- 锚点修订只提出下一版（`anchors-v2-proposed`），不回溯修改本次评分；本次评分锚点版本固定。")
    L.append("- 参考答案与评分由 Agent 依据输入材料生成；材料缺失/冲突已在题面与参考答案中标注，未补造材料外事实。")
    L.append("")
    B.write_text(out / "evaluation_report.md", "\n".join(L) + "\n")

    # reproducibility
    plan = B.read_json(work / "reproducibility_plan.json", {}) or {}
    tracked = ["items.json", "reference_answers.json", "anchors.json", "anchor_revisions.json",
               "submissions.json", "ratings.json", "agreement.json", "scores.json",
               "failure_analysis.json", "evidence_map.json", "change_log.json", "evaluation_report.md"]
    file_sha = {f: B.sha256_bytes((out / f).read_bytes()) for f in tracked}
    reproducibility = {
        "case_id": inputs.get("case_id"), "generated_at": ts,
        "input_files": inputs.get("input_files", []),
        "file_sha256": file_sha,
        "digest": {
            "items": B.sha256_bytes((out / "items.json").read_bytes()),
            "reference_answers": B.sha256_bytes((out / "reference_answers.json").read_bytes()),
            "anchors": B.sha256_bytes((out / "anchors.json").read_bytes()),
            "rater_a": B.sha256_bytes(B.read_text(work / "rater_a.json").encode()),
            "rater_b": B.sha256_bytes(B.read_text(work / "rater_b.json").encode()),
            "adjudication": B.sha256_bytes(B.read_text(work / "adjudication.json").encode()) if (work / "adjudication.json").exists() else None,
        },
        "commands": plan.get("commands") or [
            "python3 scripts/ingest.py --input /input --work /app/work",
            "python3 scripts/check_design.py --work /app/work",
            "python3 scripts/compare_ratings.py --work /app/work",
            "python3 scripts/score.py --work /app/work",
            "python3 scripts/build_report.py --work /app/work --outputs /app/output",
        ],
        "environment": {
            "python": sys.version.split()[0],
            "stdlib_only": True,
            "network": False,
            "model_or_rater": plan.get("model_or_rater") or "same-agent dual blind pass (rater A then rater B)",
            "tool_permissions": plan.get("tool_permissions") or "filesystem read/write under /app only; no network",
            "budget": plan.get("budget") or inputs["config"].get("budget") or {},
        },
        "scale": scale, "dimensions": dims,
        "repeat_runs": [
            {"run": 1, "determinism_digest": digests[0], "identical": digests[0] == digests[1],
             "note": "score.py run 1 (deterministic recomputation)"},
            {"run": 2, "determinism_digest": digests[1], "identical": digests[1] == digests[0],
             "note": "score.py run 2; identical digest means same input -> same scores"},
        ],
        "determinism_claim": "Re-running score.py on the same items/submissions/anchors/ratings/adjudication "
                             "yields byte-identical scores.json and failure_analysis.json content (digest match).",
        "limitations": [
            "Dual rating is two independent blind passes by the same Agent, not independent human raters.",
            "Calibration submissions (if any) are synthetic and not official case outputs.",
            "Anchor revisions are proposed for the next version and do not change the current scores.",
        ],
    }
    B.write_json(out / "reproducibility.json", reproducibility)

    # status
    status = {
        "case_id": inputs.get("case_id"), "generated_at": ts, "status": "ok",
        "items": len(items), "submissions": len(subs),
        "provided_submissions": sum(1 for s in subs if s.get("source") == "provided"),
        "calibration_submissions": sum(1 for s in subs if s.get("source") == "calibration"),
        "rater_pairs": agreement.get("n_pairs"),
        "exact_agreement": agreement.get("overall", {}).get("exact_agreement"),
        "major_disagreements": len(agreement.get("major_disagreements", [])),
        "adjudicated_pairs": len(adjudicated),
        "anchor_revisions": len(rlist),
        "anchors_version": anchors.get("version"),
        "completed": [
            "item set with source-anchored must_include points, acceptable variants, forbidden errors, completion rules",
            "reference answers (primary + acceptable variants) with verbatim citations and substantive-error lists",
            "observable anchors for every dimension and level, with disagreement and revision policies",
            "independent dual-pass ratings with verbatim evidence, agreement statistics and adjudication",
            "deterministic item/submission scores, failure analysis and anchor revisions",
            "evaluation report, evidence map and reproducibility record",
        ],
        "not_completed": [
            "no independent human raters (same-agent dual blind pass)",
            "anchor revisions are proposed for the next anchor version, not applied to current scores",
        ],
        "limitations": reproducibility["limitations"],
    }
    B.write_json(out / "status.json", status)

    # result.json
    cmap = contract_map(inputs)
    result = {
        "case_id": inputs.get("case_id"), "status": "ok", "generated_at": ts,
        "summary": {
            "items": len(items), "reference_answers": len(answers),
            "dimensions": len(dims), "scale": scale,
            "submissions": len(subs), "rater_pairs": agreement.get("n_pairs"),
            "exact_agreement": agreement.get("overall", {}).get("exact_agreement"),
            "major_disagreements": len(agreement.get("major_disagreements", [])),
            "adjudicated_pairs": len(adjudicated),
            "anchor_revisions": len(rlist),
            "overall_scores": {s["submission_id"]: s.get("mean_score_percent")
                               for s in scores.get("submission_overall", [])},
            "item_scores": {x["item_id"]: x.get("mean_score_percent") for x in scores.get("item_scores", [])},
            "failure_counts": fa.get("total_failure_counts", {}),
            "same_agent_dual_pass": True,
        },
        "output_contract_fields": cmap,
        **{k: v for k, v in cmap.items() if k != "case_id"},
        "deliverables": {
            "evaluation_report": "evaluation_report.md", "items": "items.json",
            "reference_answers": "reference_answers.json", "anchors": "anchors.json",
            "anchor_revisions": "anchor_revisions.json", "submissions": "submissions.json",
            "ratings": "ratings.json", "agreement": "agreement.json", "scores": "scores.json",
            "failure_analysis": "failure_analysis.json", "evidence_map": "evidence_map.json",
            "change_log": "change_log.json", "reproducibility": "reproducibility.json",
            "status": "status.json",
        },
        "sources": {"input_files": inputs.get("input_files", []), "materials": inputs.get("materials", [])},
        "uncertainty": [{"pair": f"{p['submission_id']}/{p['item_id']}/{p['dimension']}",
                         "cause": p["cause"], "rater_a": p["rater_a"], "rater_b": p["rater_b"],
                         "final_level": p["final_level"]} for p in adjudicated],
        "limitations": reproducibility["limitations"],
        "run": {"skill": "academic-writing-benchmark-evaluation", "python": sys.version.split()[0],
                "work_dir": str(work), "outputs_dir": str(out), "template_used": "none"},
    }
    for key, val in cmap.items():
        if isinstance(val, str) and val.startswith("contract_extra/"):
            p = out / val
            p.parent.mkdir(parents=True, exist_ok=True)
            B.write_json(p, {"field": key, "case_id": inputs.get("case_id"),
                             "note": "No dedicated artifact for this output_contract field; see deliverables index.",
                             "deliverables": result["deliverables"], "status": "ok"})
    B.write_json(out / "result.json", result)

    oerrs, owarns = V.validate_outputs(work, out)
    for w in warns + owarns:
        print("WARN:", w)
    if oerrs:
        print("BUILD FAILED (output validation):")
        for e in oerrs:
            print("  -", e)
        sys.exit(2)
    print(f"BUILD PASS: case={inputs.get('case_id')} items={len(items)} submissions={len(subs)} "
          f"pairs={agreement.get('n_pairs')} exact={agreement.get('overall', {}).get('exact_agreement')} "
          f"anchor_revisions={len(rlist)} outputs={out}")
    print("  contract fields: " + ", ".join(f"{k}={v}" for k, v in cmap.items()))


if __name__ == "__main__":
    main()
