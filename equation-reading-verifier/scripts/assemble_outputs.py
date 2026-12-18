#!/usr/bin/env python3
"""Assemble final deliverables under /app/output (text only) + contract-mapped result.json.

Usage: python3 assemble_outputs.py --input /input --work /app/work --output /app/output

Generated files:
  equations.json / equations.md / symbol_table.json / symbol_table.csv /
  derivations.md / verification.json / evidence.json / run_notes.json / result.json
plus one file per output_contract field (mapped by keyword or per-field index file).
No binary file is ever emitted. Exit code 0 only when validation.json has no errors.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from skillkit import (discover_input, map_contract, norm_ws, now_iso, read_json, slug,
                      write_json)  # noqa: E402
from mathml_to_latex import parse_xml_bytes, symbol_atoms  # noqa: E402

CONTRACT_RULES = [
    ("equation", "equations.json"), ("latex", "equations.json"), ("formula", "equations.json"),
    ("symbol", "symbol_table.json"), ("variable", "symbol_table.json"), ("glossary", "symbol_table.json"),
    ("derivation", "derivations.md"), ("reasoning", "derivations.md"),
    ("verif", "verification.json"), ("numeric", "verification.json"), ("check", "verification.json"),
    ("calc", "verification.json"), ("comput", "verification.json"), ("recomput", "verification.json"),
    ("evidence", "evidence.json"), ("source", "evidence.json"), ("trace", "evidence.json"), ("map", "evidence.json"),
    ("report", "equations.md"), ("summary", "equations.md"), ("answer", "equations.md"),
    ("deliverable", "equations.json"), ("documentation", "equations.md"), ("readme", "equations.md"),
    ("change", "run_notes.json"), ("log", "run_notes.json"), ("run", "run_notes.json"),
    ("status", "run_notes.json"), ("claim", "verification.json"), ("metric", "verification.json"),
    ("result", "result.json"), ("case_id", "result.json"),
]


def md_table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for r in rows:
        out.append("| " + " | ".join("" if c is None else str(c).replace("|", "\\|").replace("\n", " ") for c in r) + " |")
    return "\n".join(out)


def esc(s):
    return str(s if s is not None else "").replace("|", "\\|").replace("\n", " ")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    args = ap.parse_args()
    work = Path(args.work)
    outdir = Path(args.output)
    outdir.mkdir(parents=True, exist_ok=True)
    manifest = discover_input(args.input)
    case_id = manifest["case_id"]
    contract = manifest["output_contract"]
    generated_at = now_iso()

    formulas_raw = read_json(work / "formulas_raw.json", default={"formulas": []})
    materials = read_json(work / "materials.json", default={"documents": []})
    eq_doc = read_json(work / "equations.json", default={}) or {}
    sym_doc = read_json(work / "symbols.json", default={}) or {}
    der_doc = read_json(work / "derivations.json", default={}) or {}
    num = read_json(work / "numeric_results.json", default={"count": 0, "counts": {}, "checks": []})
    validation = read_json(work / "validation.json", default={"ok": False, "errors": ["validation.json missing"], "warnings": []})
    claims_doc = read_json(work / "claims.json", default={}) or {}

    by_id = {f["formula_id"]: f for f in formulas_raw.get("formulas", [])}
    n_source = len(by_id)
    equations = eq_doc.get("equations") or []
    not_covered = eq_doc.get("not_covered") or []
    symbols = sym_doc.get("symbols") or []
    derivations = der_doc.get("derivations") or []
    claims = claims_doc.get("claims") or []
    discrepancies = validation.get("discrepancies") or []

    docs_ok = any(d.get("status") == "ok" and d.get("chars", 0) > 0 for d in materials.get("documents", []))
    agent_status = eq_doc.get("status")
    covered_ids = [e.get("formula_id") for e in equations if isinstance(e, dict)]
    coverage_complete = n_source > 0 and all(
        f in covered_ids or any(nc.get("formula_id") == f for nc in not_covered) for f in by_id)

    if not docs_ok:
        status = "failed"
        reason = "no readable source documents"
    elif n_source == 0:
        status = "partial" if claims else "insufficient_evidence"
        reason = ("no formula representation / recomputable raw data in source; "
                  + ("verified explicitly reported metrics/conditions only" if claims else "cannot reconstruct formulas or substitute values"))
    elif agent_status in ("partial", "insufficient_evidence"):
        status = agent_status
        reason = "declared by analysis (incomplete coverage or limitations)"
    elif agent_status in ("ok", "complete") and coverage_complete and validation.get("ok"):
        status = "ok"
        reason = "all source formulas covered; LaTeX structure, symbol provenance, derivations and numeric checks validated"
    else:
        status = "partial"
        reason = "validation errors or incomplete coverage" if not validation.get("ok") else "coverage incomplete"
    if n_source == 0 and agent_status == "ok":
        status = "partial" if claims else "insufficient_evidence"

    # ---- enriched equation list ----
    eq_out = []
    for e in equations:
        if not isinstance(e, dict):
            continue
        fid = e.get("formula_id")
        src = by_id.get(fid, {})
        root = parse_xml_bytes(src["mathml"].encode("utf-8")) if src.get("mathml") else None
        atoms = symbol_atoms(root) if root is not None else []
        eq_out.append({
            "formula_id": fid,
            "source_ref": src.get("source_ref"),
            "source_file": src.get("source_file"),
            "label": src.get("label"),
            "section": src.get("section"),
            "latex": e.get("latex"),
            "explanation": e.get("explanation") or e.get("meaning") or "",
            "role": e.get("role", ""),
            "notes": e.get("notes", ""),
            "symbols": atoms,
            "plain": src.get("plain", ""),
            "context": src.get("context", ""),
            "mathml": src.get("mathml", ""),
            "structure": src.get("expected_stats", {}),
            "latex_stats": src.get("stats", {}),
        })
    equations_output = {
        "case_id": case_id,
        "generated_at": generated_at,
        "status": status,
        "status_reason": reason,
        "source_formula_count": n_source,
        "covered_count": len(covered_ids),
        "not_covered": not_covered,
        "equations": eq_out,
        "missing_evidence": eq_doc.get("missing_evidence") or [],
        "limitations": eq_doc.get("limitations") or [],
        "symbols_note": "symbol rows live in symbol_table.json (provenance-typed definitions)",
    }
    write_json(outdir / "equations.json", equations_output)

    # ---- symbol table ----
    sym_out = []
    for r in symbols:
        if not isinstance(r, dict):
            continue
        d = r.get("definition") or {}
        sym_out.append({
            "symbol": r.get("symbol"),
            "name": r.get("name") or r.get("description") or "",
            "unit": r.get("unit"),
            "range": r.get("range", ""),
            "definition_kind": d.get("kind"),
            "definition_source_ref": d.get("source_ref"),
            "definition_quote": d.get("quote"),
            "definition_basis": d.get("basis") or d.get("note") or "",
            "notes": r.get("notes", ""),
        })
    write_json(outdir / "symbol_table.json", {
        "case_id": case_id, "generated_at": generated_at, "status": status,
        "count": len(sym_out), "symbols": sym_out,
    })
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["symbol", "name", "unit", "range", "definition_kind", "definition_source_ref", "definition_quote",
                "definition_basis", "notes"])
    for r in sym_out:
        w.writerow([r[k] for k in ("symbol", "name", "unit", "range", "definition_kind", "definition_source_ref",
                                   "definition_quote", "definition_basis", "notes")])
    (outdir / "symbol_table.csv").write_text(buf.getvalue(), encoding="utf-8")

    # ---- verification.json ----
    verification = {
        "case_id": case_id,
        "generated_at": generated_at,
        "status": status,
        "numeric_checks": num.get("checks", []),
        "numeric_counts": num.get("counts", {}),
        "discrepancies": discrepancies,
        "claims": claims,
        "note": "numeric values were recomputed deterministically from expression/latex + variables; "
                "mismatches are reported as discrepancies, never forced to pass",
    }
    write_json(outdir / "verification.json", verification)

    # ---- evidence.json ----
    evidence_items = []
    for e, x in zip(equations, eq_out):
        if x["source_ref"]:
            evidence_items.append({"claim": f"formula {x['formula_id']} LaTeX/explanation", "source_ref": x["source_ref"],
                                   "quote": (x["plain"] or "")[:300], "basis": "MathML formula node"})
    for r in sym_out:
        evidence_items.append({"claim": f"definition of {r['symbol']} ({r['definition_kind']})",
                               "source_ref": r["definition_source_ref"],
                               "quote": (r["definition_quote"] or "")[:400],
                               "basis": r["definition_basis"] or r["definition_kind"]})
    for der in derivations:
        for a in (der.get("assumptions") or []):
            ev = a.get("evidence") or {}
            if ev.get("source_ref"):
                evidence_items.append({"claim": f"assumption {a.get('id')} of derivation {der.get('id')}",
                                       "source_ref": ev.get("source_ref"), "quote": ev.get("quote", ""),
                                       "basis": a.get("text", "")})
    for cl in claims:
        evidence_items.append({"claim": f"claim {cl.get('id')}: {norm_ws(cl.get('statement', ''))[:160]}",
                               "source_ref": cl.get("source_ref"), "quote": cl.get("quote", ""),
                               "basis": cl.get("status", "")})
    evidence_output = {
        "case_id": case_id, "generated_at": generated_at, "status": status,
        "sources": [{"file": d.get("rel"), "kind": d.get("kind"), "status": d.get("status"),
                     "method": d.get("method"), "chars": d.get("chars")} for d in materials.get("documents", [])],
        "formula_sources": formulas_raw.get("mathml_sources", []),
        "no_mathml_files": formulas_raw.get("no_mathml_files", []),
        "evidence": evidence_items,
        "missing_evidence": eq_doc.get("missing_evidence") or [],
        "limitations": eq_doc.get("limitations") or [],
    }
    write_json(outdir / "evidence.json", evidence_output)

    # ---- markdown report ----
    L = []
    L.append("# 公式解析、推导与数值核验报告")
    L.append("")
    L.append(f"- **case_id**: `{case_id}`")
    L.append(f"- **status**: `{status}` — {reason}")
    L.append(f"- **generated_at**: {generated_at}")
    L.append(f"- **source formulas**: {n_source} (covered {len(covered_ids)}, not covered {len(not_covered)})")
    L.append(f"- **symbol rows**: {len(sym_out)} | **derivations**: {len(derivations)} | "
             f"**numeric checks**: {num.get('count', 0)} | **discrepancies**: {len(discrepancies)}")
    L.append("")
    if eq_doc.get("summary"):
        L.append("## 摘要")
        L.append("")
        L.append(str(eq_doc["summary"]))
        L.append("")
    L.append("## 覆盖情况")
    L.append("")
    rows = []
    for fid in by_id:
        if fid in covered_ids:
            rows.append([fid, by_id[fid].get("source_ref"), "covered", ""])
        else:
            nc = next((n for n in not_covered if n.get("formula_id") == fid), None)
            rows.append([fid, by_id[fid].get("source_ref"), "not_covered" if nc else "MISSING",
                         (nc or {}).get("reason", "")])
    L.append(md_table(["formula_id", "source_ref", "status", "reason"], rows) if rows
             else "_no MathML formula nodes were found in the source materials_")
    L.append("")
    L.append("## 公式解析")
    L.append("")
    for x in eq_out:
        L.append(f"### {x['formula_id']}（{x['source_ref']}）")
        L.append("")
        L.append("```latex")
        L.append(x["latex"] or "")
        L.append("```")
        L.append("")
        L.append(f"- 说明：{x['explanation']}")
        if x.get("role"):
            L.append(f"- 角色：{x['role']}")
        if x.get("notes"):
            L.append(f"- 注意：{x['notes']}")
        L.append(f"- 结构校验：源 MathML 结构 {x['structure']}；LaTeX 结构 {x['latex_stats']}；"
                 f"变量原子 {x['symbols']}")
        if x.get("context"):
            L.append(f"- 上下文：{x['context']}")
        L.append("")
    if not eq_out:
        L.append("_没有从源材料还原公式（见「缺失与限制」）。_")
        L.append("")
    L.append("## 符号表")
    L.append("")
    if sym_out:
        L.append(md_table(["symbol", "name", "unit", "定义类型", "来源", "原文/依据"],
                          [[r["symbol"], r["name"], r["unit"], r["definition_kind"], r["definition_source_ref"] or "",
                            (r["definition_quote"] or r["definition_basis"] or "")[:160]] for r in sym_out]))
    else:
        L.append("_无符号表。_")
    L.append("")
    L.append("## 推导")
    L.append("")
    if derivations:
        for der in derivations:
            L.append(f"### {der.get('id', '')} {der.get('title', '')}")
            L.append("")
            if der.get("result_formula_id"):
                L.append(f"- 结果公式：{der['result_formula_id']}；来源公式：{der.get('source_formula_ids', [])}")
            L.append(f"- 边界/适用条件：{der.get('boundary_conditions', '')}")
            L.append("")
            L.append(md_table(["#", "步骤", "依据（规则/假设/边界）"],
                              [[st.get("n", j + 1), st.get("statement", ""), st.get("justification", "")]
                               for j, st in enumerate(der.get("steps") or []) if isinstance(st, dict)]))
            L.append("")
            if der.get("assumptions"):
                L.append("假设：")
                for a in der["assumptions"]:
                    ev = a.get("evidence") or {}
                    ref = f"（{ev.get('source_ref')}：{(ev.get('quote') or '')[:120]}）" if ev.get("source_ref") else ""
                    L.append(f"- **{a.get('id')}**: {a.get('text', '')} {ref}")
                L.append("")
            if der.get("notes"):
                L.append(f"备注：{der['notes']}")
                L.append("")
    else:
        L.append(der_doc.get("derivations_note") or "_无推导。_")
        L.append("")
    L.append("## 数值核验")
    L.append("")
    if num.get("checks"):
        L.append(md_table(["id", "formula", "表达式", "计算值", "声明值", "单位检查", "判定"],
                          [[c.get("id"), c.get("formula_id"), c.get("expression_used"), c.get("evaluated"),
                            c.get("claimed_result"), c.get("unit_check", {}).get("status"), c.get("verdict")]
                           for c in num["checks"]]))
        L.append("")
        for c in num["checks"]:
            if c.get("messages"):
                L.append(f"- {c['id']}: " + "；".join(c["messages"]))
        L.append("")
    else:
        L.append(eq_doc.get("numeric_note") or "_无数值核验（未给出可计算数值或材料无可复算数据）。_")
        L.append("")
    if discrepancies:
        L.append("### 发现的不一致")
        L.append("")
        for d in discrepancies:
            L.append(f"- {d['id']} (formula {d['formula_id']}): {d['verdict']} — " + "；".join(d.get("messages") or []))
        L.append("")
    L.append("## 明确报告的结果与条件（claims）")
    L.append("")
    if claims:
        L.append(md_table(["id", "陈述", "值", "单位", "状态", "来源", "原文"],
                          [[c.get("id"), c.get("statement"), c.get("value", ""), c.get("unit", ""), c.get("status"),
                            c.get("source_ref", ""), (c.get("quote") or c.get("reason") or c.get("note") or "")[:160]]
                           for c in claims]))
    else:
        L.append("_未单独记录 claims。_")
    L.append("")
    L.append("## 缺失、未覆盖与限制")
    L.append("")
    for k, title in (("missing_evidence", "缺失证据"), ("limitations", "限制")):
        items = eq_doc.get(k) or []
        for it in items:
            L.append(f"- {title}：{it}")
    for nc in not_covered:
        L.append(f"- 未覆盖公式 {nc.get('formula_id')}：{nc.get('reason')}")
    if (validation.get("warnings") or []):
        for wmsg in validation["warnings"]:
            L.append(f"- 校验警告：{wmsg}")
    L.append("")
    L.append("## 来源")
    L.append("")
    for s in evidence_output["sources"]:
        L.append(f"- `{s['file']}` ({s['kind']}, {s['status']}, {s['method']}, {s['chars']} chars)")
    for f in formulas_raw.get("formulas", []):
        L.append(f"- `{f['source_ref']}` ({'display' if f.get('display') else 'inline'} formula)")
    L.append("")
    report_md = "\n".join(L)
    (outdir / "equations.md").write_text(report_md, encoding="utf-8")

    # derivations.md (standalone)
    di = []
    di.append("# 推导说明（步骤、假设与边界条件）")
    di.append("")
    di.append(f"- case_id: `{case_id}` | status: `{status}`")
    di.append("")
    if derivations:
        for der in derivations:
            di.append(f"## {der.get('id', '')} {der.get('title', '')}")
            di.append("")
            di.append(f"- 结果公式：{der.get('result_formula_id')}；来源公式：{der.get('source_formula_ids', [])}")
            di.append(f"- 边界/适用条件：{der.get('boundary_conditions', '')}")
            di.append("")
            for j, st in enumerate(der.get("steps") or []):
                if isinstance(st, dict):
                    di.append(f"{j + 1}. **{st.get('statement', '')}** — 依据：{st.get('justification', '')} "
                              f"(uses: {st.get('uses', [])})")
            di.append("")
            if der.get("assumptions"):
                di.append("假设：")
                for a in der["assumptions"]:
                    di.append(f"- **{a.get('id')}**: {a.get('text', '')}")
                di.append("")
    else:
        di.append(der_doc.get("derivations_note") or "无推导。")
    (outdir / "derivations.md").write_text("\n".join(di), encoding="utf-8")

    # ---- run_notes ----
    run_notes = {
        "case_id": case_id, "generated_at": generated_at, "status": status, "status_reason": reason,
        "validation_ok": bool(validation.get("ok")), "validation_errors": validation.get("errors", []),
        "validation_warnings": validation.get("warnings", []),
        "counts": validation.get("counts", {}),
        "files": ["equations.json", "equations.md", "symbol_table.json", "symbol_table.csv",
                  "derivations.md", "verification.json", "evidence.json", "run_notes.json", "result.json"],
        "run": {"budget": "64 model requests / 900 s / 16384 tokens per response",
                "transport": "official DeepSeek Harness; skill installed at /skills/weekly-skill"},
    }
    write_json(outdir / "run_notes.json", run_notes)

    # ---- contract mapping ----
    cmap = map_contract(contract, CONTRACT_RULES, {})
    files_available = {"equations.json", "equations.md", "symbol_table.json", "symbol_table.csv",
                       "derivations.md", "verification.json", "evidence.json", "run_notes.json", "result.json"}
    for field, fname in list(cmap.items()):
        if fname not in files_available:
            # per-field index file so every contract field resolves to a real text file
            content = "\n".join([
                f"# {field}",
                "",
                f"- case_id: `{case_id}`",
                f"- status: `{status}` — {reason}",
                f"- generated_at: {generated_at}",
                "",
                "This field is mapped to the package index; the substantive deliverables are:",
                "- equations.json / equations.md — parsed formulas (LaTeX), explanations, coverage",
                "- symbol_table.json / symbol_table.csv — variable definitions with provenance",
                "- derivations.md — stepwise derivation with assumptions and boundary conditions",
                "- verification.json — numeric substitution checks, unit checks, discrepancies, claims",
                "- evidence.json — source locations and quotes",
                "",
                f"- source formulas: {n_source}, covered: {len(covered_ids)}, symbols: {len(sym_out)}, "
                f"derivations: {len(derivations)}, numeric checks: {num.get('count', 0)}",
                "",
            ])
            (outdir / fname).write_text(content, encoding="utf-8")
            files_available.add(fname)

    result = {
        "case_id": case_id,
        "status": status,
        "status_reason": reason,
        "generated_at": generated_at,
        "summary": eq_doc.get("summary") or (
            f"{n_source} source formulas; {len(covered_ids)} covered; {len(sym_out)} symbols; "
            f"{len(derivations)} derivations; {num.get('count', 0)} numeric checks; {len(discrepancies)} discrepancies"),
        "output_contract": {k: cmap[k] for k in cmap},
        "outputs": {k: cmap[k] for k in cmap},
        "files": sorted(files_available),
        "source_formula_count": n_source,
        "covered_formula_ids": covered_ids,
        "not_covered": not_covered,
        "formula_ids": covered_ids,
        "symbols_count": len(sym_out),
        "derivations_count": len(derivations),
        "numeric": {"count": num.get("count", 0), "counts": num.get("counts", {}), "discrepancies": discrepancies},
        "claims": claims,
        "missing_evidence": eq_doc.get("missing_evidence") or [],
        "limitations": eq_doc.get("limitations") or [],
        "sources": [s["file"] for s in evidence_output["sources"]],
        "validation": {"ok": bool(validation.get("ok")), "errors": validation.get("errors", []),
                       "warnings": validation.get("warnings", [])},
        "run_notes": "run_notes.json",
    }
    for field, fname in cmap.items():
        fl = field.lower()
        if fl == "case_id":
            result["case_id"] = case_id
            result[field] = case_id
        elif fl in ("status", "summary", "generated_at"):
            result.setdefault(field, result.get(fl, ""))
        else:
            result[field] = fname
    write_json(outdir / "result.json", result)

    # ---- gate ----
    gate_errors = []
    if not validation.get("ok"):
        gate_errors.extend(validation.get("errors", []) or ["validation did not pass"])
    for field, fname in cmap.items():
        p = outdir / fname
        if not p.exists() or p.stat().st_size == 0:
            gate_errors.append(f"contract output missing/empty: {field} -> {fname}")
    rp = outdir / "result.json"
    if not rp.exists() or rp.stat().st_size == 0:
        gate_errors.append("result.json not written")
    bad_ext = [p.name for p in outdir.iterdir() if p.is_file() and p.suffix.lower() in
               (".png", ".jpg", ".jpeg", ".pdf", ".docx", ".xlsx", ".pptx", ".gif", ".zip", ".pyc")]
    if bad_ext:
        gate_errors.append("binary files in outputs: " + ", ".join(bad_ext))
    print(f"STATUS: {status} ({reason})")
    print("FILES:", ", ".join(sorted(p.name for p in outdir.iterdir() if p.is_file())))
    print(f"CONTRACT: {cmap or '(none; defaults written)'}")
    if gate_errors:
        for e in gate_errors[:20]:
            print("GATE_ERROR:", e)
        print(f"RESULT: FAIL ({len(gate_errors)} gate errors)")
        return 1
    print("RESULT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
