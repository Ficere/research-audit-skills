#!/usr/bin/env python3
"""Assemble final outputs from validated judgments.

Writes (under --output, default /app/output):
  result.json          outer fields case_id/result/evidence/status/uncertainties
  judgments.json       normalised per-candidate judgments
  evidence.json        flat evidence register with locators
  candidate_table.md   one row per candidate
  judgment_report.md   full human-readable report
plus one file per `output_contract` field (mapped by field name / requested filename).

Usage: python3 assemble_output.py --work /app/work --output /app/output
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from auditlib import clip, read_json, write_json
from validate_judgments import normalise_judgments, norm_verdict, PRESERVE_WORDS

SAFE_RE = re.compile(r"[^A-Za-z0-9._\-/]+")


def table_escape(s: str) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ").strip()


def load_valid(case_id, items, meta, cand_data, validation):
    cands = cand_data.get("candidates", [])
    out = []
    for c in cands:
        it = next((x for x in items if x["id"] == c["id"]), None)
        if it is None:
            continue
        v = norm_verdict(it["verdict_raw"]) or "未判定"
        feats = [str(x).strip() for x in it["observed_features"] if str(x).strip()]
        out.append(
            {
                "id": c["id"],
                "verdict": v,
                "verdict_en": "revise" if v == "应修改" else ("keep" if v == "应保留" else "unresolved"),
                "observed_features": feats,
                "context_function": it["context_function"],
                "evidence": it["evidence"],
                "handling": it["handling"],
                "protected_content": [str(x) for x in it["protected_content"] if str(x).strip()],
                "uncertainty": it["uncertainty"],
                "scope_note": it["scope_note"],
                "anchor": c.get("quote", ""),
                "paragraph_index": c.get("paragraph_index"),
                "paragraph_text": c.get("paragraph_text", ""),
                "sentence": c.get("sentence", ""),
                "section_heading": c.get("section_heading", ""),
                "comments": c.get("comments", []),
                "feature_hints": c.get("feature_hints", []),
                "group": c.get("group"),
                "anchor_status": c.get("anchor_status"),
            }
        )
    return out


def contract_targets(case: dict, work: Path) -> dict[str, str]:
    manifest = read_json(work / "input_manifest.json", {}) or {}
    contract = manifest.get("output_contract") or {}
    out = {}
    for k, v in contract.items():
        v = str(v or "").strip()
        if v:
            out[k] = v
    return out


def write_text(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def assemble(case_id: str, judged, cand_data, validation, meta, output: Path, case_path: str = "", manifest=None):
    doc_meta = cand_data.get("document", {})
    scope = cand_data.get("scope", {})
    warnings = cand_data.get("warnings", []) + validation.get("warnings", [])
    errors = validation.get("errors", [])
    verdict_counts = {"应修改": 0, "应保留": 0, "未判定": 0}
    for j in judged:
        verdict_counts[j["verdict"]] = verdict_counts.get(j["verdict"], 0) + 1

    all_judged = len(judged) == len(cand_data.get("candidates", [])) and len(judged) > 0
    if all_judged and not errors:
        status = "成功"
        status_code = "ok"
        status_reason = f"all {len(judged)} candidates judged, evidence located, validation passed"
    elif judged and not errors:
        status = "部分完成"
        status_code = "partial"
        status_reason = f"{len(judged)}/{len(cand_data.get('candidates', []))} candidates judged"
    elif judged:
        status = "部分完成"
        status_code = "partial"
        status_reason = f"validation has {len(errors)} issue(s): " + "; ".join(errors[:3])
    else:
        status = "失败"
        status_code = "failed"
        status_reason = "no judgments assembled"

    uncertainties = []
    for w in warnings:
        if w not in uncertainties:
            uncertainties.append(w)
    for j in judged:
        if j.get("uncertainty"):
            uncertainties.append(f"{j['id']}: {j['uncertainty']}")
    for k in ("uncertainties", "limitations", "notes"):
        if meta.get(k):
            for x in (meta[k] if isinstance(meta[k], list) else [meta[k]]):
                s = str(x)
                if s and s not in uncertainties:
                    uncertainties.append(s)
    if errors:
        for e in errors:
            u = f"validation_error: {e}"
            if u not in uncertainties:
                uncertainties.append(u)
    if not scope.get("statements"):
        uncertainties.append("no explicit author-scope/lock statement was detected; scope was applied conservatively")

    evidence = []
    for j in judged:
        for e in j["evidence"]:
            evidence.append(
                {
                    "candidate_id": j["id"],
                    "quote": e.get("quote", ""),
                    "locator": e.get("locator", ""),
                    "rationale": e.get("rationale", ""),
                    "paragraph_index": j.get("paragraph_index"),
                    "source": doc_meta.get("filename", ""),
                }
            )

    result_obj = {
        "case_id": case_id,
        "task": "科研写作语境判别：AI 特征是否构成编辑问题",
        "document": doc_meta,
        "candidate_count": len(cand_data.get("candidates", [])),
        "judged_count": len(judged),
        "verdict_summary": verdict_counts,
        "judgments": judged,
        "scale_policy": "仅二选一：应修改 / 应保留；不改写原文，不扩大候选范围",
        "scope_statements": scope.get("statements", []),
        "candidate_groups": cand_data.get("candidate_groups", []),
        "validation": {"ok": validation.get("ok"), "errors": errors},
        "limitations": uncertainties[:60],
    }
    result = {
        "case_id": case_id,
        "result": result_obj,
        "evidence": evidence,
        "status": status,
        "status_code": status_code,
        "status_reason": status_reason,
        "uncertainties": uncertainties,
        "source_document": doc_meta,
        "generated_by": "context-judgment-editing skill (stdlib pipeline)",
    }

    output.mkdir(parents=True, exist_ok=True)
    write_json(output / "result.json", result)
    write_json(
        output / "judgments.json",
        {
            "case_id": case_id,
            "source": doc_meta,
            "judgments": [
                {
                    "id": j["id"],
                    "verdict": j["verdict"],
                    "verdict_en": j["verdict_en"],
                    "observed_features": j["observed_features"],
                    "context_function": j["context_function"],
                    "evidence": j["evidence"],
                    "handling": j["handling"],
                    "protected_content": j["protected_content"],
                    "anchor": j["anchor"],
                    "paragraph_index": j["paragraph_index"],
                    "uncertainty": j["uncertainty"],
                }
                for j in judged
            ],
            "status": status,
            "status_code": status_code,
            "uncertainties": uncertainties,
        },
    )
    write_json(
        output / "evidence.json",
        {"case_id": case_id, "source_document": doc_meta, "evidence": evidence},
    )

    # ---------------- candidate table
    rows = [
        "# 候选判断表 — " + case_id,
        "",
        f"- 原稿：{doc_meta.get('filename','')}（sha256 {str(doc_meta.get('sha256',''))[:16]}…）",
        f"- 候选数：{len(cand_data.get('candidates', []))}；已判定：{len(judged)}",
        f"- 状态：{status}",
        "",
        "| 候选编号 | 锚点 | 观察特征 | 判断 | 语境功能 | 可回查依据 | 处理方向 |",
        "|---|---|---|---|---|---|---|",
    ]
    for j in judged:
        ev = j["evidence"][0] if j["evidence"] else {}
        ev_txt = (ev.get("quote", "") + "  [" + ev.get("locator", "") + "]").strip()
        rows.append(
            "| "
            + " | ".join(
                table_escape(x)
                for x in (
                    j["id"],
                    clip(j["anchor"], 40),
                    "；".join(j["observed_features"]),
                    j["verdict"],
                    j["context_function"],
                    ev_txt,
                    j["handling"],
                )
            )
            + " |"
        )
    rows.append("")
    rows.append("> 判断为二选一（应修改 / 应保留）；不改写原文、不扩大候选范围。依据均可在原稿中回查。")
    write_text(output / "candidate_table.md", "\n".join(rows) + "\n")

    # ---------------- full report
    rep = [
        f"# 语境判别报告 — {case_id}",
        "",
        f"**状态**：{status}（{status_code}）— {status_reason}",
        "",
        f"- 原稿：`{doc_meta.get('filename','')}`",
        f"- SHA-256：`{doc_meta.get('sha256','')}`",
        f"- 候选：{len(cand_data.get('candidates', []))}；应修改 {verdict_counts.get('应修改',0)}；应保留 {verdict_counts.get('应保留',0)}",
        "",
        "## 作者范围与锁定要求（原稿证据，按原文理解）",
        "",
    ]
    for st in scope.get("statements", []):
        rep.append(f"- ¶{st['paragraph_index']}：{st['text']}")
    if not scope.get("statements"):
        rep.append("- 未检测到显式的作者范围/锁定语句；按原稿与批注保守处理，并在 uncertainties 记录。")
    rep += ["", "## 逐候选判断", ""]
    for j in judged:
        rep.append(f"### {j['id']} — {j['verdict']}")
        rep.append("")
        rep.append(f"- **候选锚点**（¶{j.get('paragraph_index')}）：「{j['anchor']}」")
        if j.get("group"):
            rep.append(f"- **候选组**：{json.dumps(j['group'], ensure_ascii=False)}")
        if j.get("sentence"):
            rep.append(f"- **所在句**：{j['sentence']}")
        rep.append(f"- **观察到的表达特征**：{'；'.join(j['observed_features']) or '（未填）'}")
        rep.append(f"- **语境功能**：{j['context_function']}")
        for e in j["evidence"]:
            rep.append(f"- **可回查依据**：«{e.get('quote','')}» [{e.get('locator','')}] — {e.get('rationale','')}")
        rep.append(f"- **处理方向**：{j['handling']}")
        if j["protected_content"]:
            rep.append(f"- **不可丢失信息**：{'；'.join(j['protected_content'])}")
        if j["uncertainty"]:
            rep.append(f"- **不确定性**：{j['uncertainty']}")
        if j["scope_note"]:
            rep.append(f"- **编辑边界**：{j['scope_note']}")
        rep.append("")
    rep += ["## 不确定性与限制", ""]
    for u in uncertainties:
        rep.append(f"- {u}")
    if not uncertainties:
        rep.append("- 无")
    rep.append("")
    rep.append("> 本报告只做语境化编辑判断：不改写原文，不把脚本命中的形式特征自动当作编辑问题。")
    write_text(output / "judgment_report.md", "\n".join(rep) + "\n")

    return result, status, status_code


def materialise_contract(fields: dict, output: Path, result: dict, case_id: str, judged):
    written = {}
    result_obj = result["result"]
    for field, target in fields.items():
        name = target if Path(target).suffix else target + ".json"
        name = SAFE_RE.sub("_", name).strip("/").replace("..", "_")
        path = output / name
        if not name:
            continue
        base = Path(name).name
        if (output / base).exists() and base in {
            "result.json", "judgments.json", "evidence.json", "candidate_table.md", "judgment_report.md",
        }:
            if path != output / base:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes((output / base).read_bytes())
            written[field] = name
            continue
        # field-specific content
        if Path(name).suffix.lower() == ".md":
            path.write_text((output / "judgment_report.md").read_text(encoding="utf-8"), encoding="utf-8")
            written[field] = name
            continue
        if field in result_obj:
            write_json(path, {"case_id": case_id, "field": field, "value": result_obj[field]})
        elif field in ("judgments", "judgements", "verdicts", "items"):
            write_json(path, {"case_id": case_id, "judgments": result_obj["judgments"]})
        elif field in ("evidence", "sources", "traceability"):
            write_json(path, {"case_id": case_id, "evidence": result["evidence"]})
        elif field in ("report", "report_md", "markdown"):
            path.write_text((output / "judgment_report.md").read_text(encoding="utf-8"), encoding="utf-8")
        else:
            write_json(
                path,
                {
                    "case_id": case_id,
                    "field": field,
                    "status": result["status"],
                    "verdict_summary": result_obj["verdict_summary"],
                    "judgments": result_obj["judgments"],
                    "note": "mapped from output_contract; see result.json for full context",
                },
            )
        written[field] = name
    return written


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    ap.add_argument("--allow-invalid", action="store_true")
    args = ap.parse_args(argv)
    work = Path(args.work)
    output = Path(args.output)
    cand_data = read_json(work / "candidates.json")
    doc = read_json(work / "document.json")
    validation = read_json(work / "validation.json")
    if not cand_data or not doc:
        print("missing candidates.json / document.json; run extraction first")
        return 2
    if validation is None:
        print("missing validation.json; run validate_judgments.py first")
        return 2
    if not validation.get("ok") and not args.allow_invalid:
        print("validation failed; fix judgments.json and re-run validate_judgments.py")
        for e in validation.get("errors", []):
            print("  ERROR:", e)
        return 1
    data = read_json(work / "judgments.json")
    if data is None:
        print("judgments.json missing")
        return 2
    case_id, items, meta = normalise_judgments(data)
    case_id = case_id or cand_data.get("case_id", "CASE")
    judged = load_valid(case_id, items, meta, cand_data, validation)
    manifest = read_json(work / "input_manifest.json", {}) or {}
    case = read_json(manifest.get("case_json", ""), {}) if manifest.get("case_json") else {}
    result, status, status_code = assemble(case_id, judged, cand_data, validation, meta, output, case_path=manifest.get("case_json", ""), manifest=manifest | {"_work": str(work)})
    fields = contract_targets(case if isinstance(case, dict) else {}, work)
    written = materialise_contract(fields, output, result, case_id, judged)
    result["output_files"] = sorted(
        set(["result.json", "judgments.json", "evidence.json", "candidate_table.md", "judgment_report.md"])
        | set(written.values())
    )
    result["output_contract_map"] = written
    write_json(output / "result.json", result)
    print(f"assembled: case_id={case_id} status={status} judgments={len(judged)} -> {output}")
    if written:
        print("output_contract files:", json.dumps(written, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
