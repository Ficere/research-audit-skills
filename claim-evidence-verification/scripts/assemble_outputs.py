#!/usr/bin/env python3
"""Assemble claim-verification deliverables under <output>.

Writes result.json (case_id, status, all output_contract fields), evidence_cards.json,
conflicts.json, uncertainties.json, evidence.json, search_log.json, verification_report.md,
run_notes.json and copies claims.json / atoms.json / assessments.json.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from srclib import jdump, jload, norm_ws

DELIVERABLES = {
    "result.json": "机器可读主结果：case_id、status、每条论断/子判断的判定、证据卡索引、冲突、限制、契约字段",
    "evidence_cards.json": "证据卡片：论断→子判断→四级判定→理由→最小充分证据（逐字引文+定位器）→冲突→限制",
    "claims.json": "规范化后的待核验论断（来自 claims-to-verify.json；是问题，不是事实）",
    "atoms.json": "论断拆解：子判断、类型（事实/比较/因果/关联/范围）、比较方向、否定、显著性、数量、范围、条件",
    "assessments.json": "最终判定（Agent 审阅候选后写入，含理由/证据/冲突/限制）",
    "evidence.json": "所有证据项的扁平清单（locator、quote、source、section、relation）",
    "conflicts.json": "来源冲突：支持方与反对方的位置与原话，附限定性判定说明",
    "search_log.json": "检索日志：每个子判断的检索词、候选数量、最佳候选、来源覆盖",
    "uncertainties.json": "证据不足/部分支持/未覆盖项与限制",
    "verification_report.md": "人类可读的核验报告：总览表、每张证据卡、冲突与限制",
    "run_notes.json": "运行状态、校验结果、限制、未做事项",
    "validation.json": "硬门禁结果（逐字引文/定位器/判定一致性/约束保留/冲突两侧）",
}

CONTRACT_HINTS = [
    (("claim", "verdict", "assessment", "finding", "conclusion", "answer"), "assessments.json"),
    (("evidence", "card", "quote", "source", "citation", "provenance"), "evidence_cards.json"),
    (("conflict", "contradict", "disagree"), "conflicts.json"),
    (("uncertain", "limitation", "insufficient", "gap", "missing"), "uncertainties.json"),
    (("search", "log", "query", "retriev"), "search_log.json"),
    (("report", "summary", "card", "breakdown"), "verification_report.md"),
    (("result", "output", "main", "deliverable", "file", "artifact"), "result.json"),
]


def choose_status(actual, contract):
    desc = str(contract.get("status", "")) if isinstance(contract, dict) else ""
    allowed = [t.strip() for t in desc.replace("|", " ").replace(",", " ").split()
               if t.strip() in {"answered", "ok", "success", "partial", "insufficient_evidence",
                                "input_error", "failed", "error"}]
    if actual == "ok":
        return next((c for c in ("answered", "ok", "success") if c in allowed), "ok")
    if actual == "partial":
        return "partial" if (not allowed or "partial" in allowed) else allowed[0]
    return next((c for c in ("insufficient_evidence", "input_error", "failed", "error") if c in allowed),
                "failed" if (not allowed or "failed" in allowed) else allowed[0])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    a = ap.parse_args()
    work, out = Path(a.work), Path(a.output)
    out.mkdir(parents=True, exist_ok=True)
    brief = jload(work / "brief.json", {}) or {}
    env = jload(work / "environment.json", {}) or {}
    claims_payload = jload(work / "claims.json", {}) or {"claims": []}
    atoms_payload = jload(work / "atoms.json", {}) or {"claims": []}
    cand_payload = jload(work / "candidates.json", {}) or {"atoms": []}
    assessments = jload(work / "assessments.json", {}) or {"claims": []}
    validation = jload(work / "validation.json", {}) or {"status": "NOT_RUN", "violations": [], "warnings": []}
    sources_payload = jload(work / "sources.json", {}) or {}
    sources = sources_payload.get("sources", [])
    cand_by_atom = {x["atom_id"]: x for x in cand_payload.get("atoms", [])}
    assess_by_claim = {c.get("claim_id"): c for c in assessments.get("claims", []) if isinstance(c, dict)}

    cards, evidence_items, conflicts, uncertainties = [], [], [], []
    claim_summary = []
    verdict_counts = {k: 0 for k in ("supported", "partially_supported", "contradicted",
                                     "insufficient_evidence")}
    for claim in atoms_payload.get("claims", []):
        cid = claim["claim_id"]
        ac = assess_by_claim.get(cid)
        if not ac:
            uncertainties.append({"claim_id": cid, "kind": "not_assessed",
                                  "detail": "no assessment for this claim; reported as insufficient_evidence"})
            continue
        for atom in claim.get("atoms", []):
            aa = next((x for x in ac.get("atoms", []) if x.get("atom_id") == atom["atom_id"]), None)
            if not aa:
                continue
            v = aa.get("verdict", "insufficient_evidence")
            verdict_counts[v] = verdict_counts.get(v, 0) + 1
            card = {
                "card_id": f"EC-{atom['atom_id']}", "claim_id": cid, "atom_id": atom["atom_id"],
                "claim_text": claim["claim_text"], "atom_text": atom["text"], "atom_type": atom["type"],
                "preserved": atom.get("preserved", {}), "verdict": v,
                "confidence": aa.get("confidence", ""), "rationale": aa.get("rationale", ""),
                "evidence": [{k: ev.get(k) for k in ("relation", "locator", "quote", "source_id", "page",
                                                      "block_id", "section", "score")}
                             for ev in aa.get("evidence", [])],
                "conflicts": [{k: cf.get(k) for k in ("locator", "quote", "source_id", "page", "section")}
                              for cf in aa.get("conflicts", [])],
                "limitations": aa.get("limitations", []),
                "unverified_aspects": aa.get("unverified_aspects", []),
                "searched": {"n_candidates": len((cand_by_atom.get(atom["atom_id"]) or {}).get("candidates", [])),
                             "terms": (cand_by_atom.get(atom["atom_id"]) or {}).get("search", {}).get("terms", [])[:20]},
            }
            if aa.get("conflicts"):
                card["qualified_verdict"] = True
            cards.append(card)
            for ev in aa.get("evidence", []):
                evidence_items.append({"card_id": card["card_id"], "claim_id": cid, "atom_id": atom["atom_id"],
                                       "verdict": v, **{k: ev.get(k) for k in (
                                           "relation", "locator", "quote", "source_id", "page", "section")}})
            if aa.get("conflicts"):
                for cf in aa.get("conflicts", []):
                    conflicts.append({"claim_id": cid, "atom_id": atom["atom_id"],
                                      "support": [{"locator": e.get("locator"), "quote": e.get("quote"),
                                                   "relation": e.get("relation")} for e in aa.get("evidence", [])],
                                      "opposite": {"locator": cf.get("locator"), "quote": cf.get("quote")},
                                      "claim_verdict": ac.get("verdict"),
                                      "atom_verdict": v,
                                      "qualified_verdict": ac.get("verdict_qualified", ""),
                                      "note": "both locations kept; verdict qualified, not averaged"})
            if v in {"insufficient_evidence", "partially_supported", "contradicted"}:
                uncertainties.append({
                    "claim_id": cid, "atom_id": atom["atom_id"], "verdict": v,
                    "detail": aa.get("rationale", "")[:400],
                    "limitations": aa.get("limitations", []),
                    "unverified_aspects": aa.get("unverified_aspects", []),
                })
        claim_summary.append({
            "claim_id": cid, "claim_text": claim["claim_text"], "verdict": ac.get("verdict"),
            "verdict_qualified": ac.get("verdict_qualified", ""),
            "atoms": [{"atom_id": x.get("atom_id"), "verdict": x.get("verdict"),
                       "text": next((at["text"] for at in claim["atoms"] if at["atom_id"] == x.get("atom_id")), "")}
                      for x in ac.get("atoms", [])],
            "n_conflicts": sum(1 for x in ac.get("atoms", []) if x.get("conflicts")),
            "limitations": ac.get("limitations", []),
        })

    # search log
    search_log = {"n_sources": len(sources), "n_sentences": cand_payload.get("n_units"),
                  "sources": [{"source_id": s["source_id"], "path": s.get("path"),
                               "sha256": s.get("sha256", "")[:16], "route": s.get("route"),
                               "pages": len(s.get("pages", [])),
                               "errors": s.get("errors", [])} for s in sources],
                  "atoms": [{"atom_id": x["atom_id"], "search": x.get("search"),
                             "top": [{"locator": c["locator"], "score": c["score"],
                                      "quote": c["quote"][:300]} for c in x.get("candidates", [])[:5]]}
                            for x in cand_payload.get("atoms", [])],
                  "note": "Retrieval is lexical/numeric; every verdict must cite a quote verified by "
                          "validate_assessment.py. Sources are only the provided materials."}

    # status
    n_atoms = sum(len(c.get("atoms", [])) for c in atoms_payload.get("claims", []))
    if not claims_payload.get("claims"):
        actual = "failed"
    elif not sources or not blocks_available(sources):
        actual = "failed"
    elif validation.get("status") == "PASS" and len(cards) == n_atoms:
        actual = "ok"
    else:
        actual = "partial"
    contract = brief.get("output_contract", {}) if isinstance(brief.get("output_contract"), dict) else {}
    status = choose_status(actual, {"status": contract.get("status", "")})
    summary = {"n_claims": len(claim_summary), "n_atoms": n_atoms, "n_cards": len(cards),
               "verdict_counts": verdict_counts, "n_conflicts": len(conflicts),
               "n_uncertainties": len(uncertainties), "n_sources": len(sources),
               "validation": validation.get("status"),
               "claims": [{"claim_id": c["claim_id"], "verdict": c["verdict"],
                           "verdict_qualified": c.get("verdict_qualified", "")} for c in claim_summary]}
    global_notes = assessments.get("global_notes", {}) or {}
    limitations = list(global_notes.get("limitations", []))
    limitations += ["Verdicts are based only on the provided source materials; no external literature, "
                    "retraction or supplementary-data lookup was performed.",
                    "Unsupported extrapolation is reported as insufficient_evidence/partially_supported, "
                    "never as experimentally disproved.",
                    "Minimal-sufficient evidence is a single sentence or contiguous two-sentence window in "
                    "one block; full context must be read for interpretation."]
    # files
    files = []
    for name in ("claims.json", "atoms.json", "assessments.json"):
        src = work / name
        if src.is_file():
            shutil.copyfile(src, out / name)
            files.append(name)
    jdump(out / "evidence_cards.json", {"n_cards": len(cards), "cards": cards})
    jdump(out / "evidence.json", {"n": len(evidence_items), "items": evidence_items})
    jdump(out / "conflicts.json", {"n": len(conflicts), "conflicts": conflicts,
                                   "note": "Conflicting sources keep both locations and quotes; the "
                                           "verdict is qualified (not averaged into support)."})
    jdump(out / "uncertainties.json", {"n": len(uncertainties), "items": uncertainties})
    jdump(out / "search_log.json", search_log)
    jdump(out / "validation.json", validation)
    files += ["evidence_cards.json", "evidence.json", "conflicts.json", "uncertainties.json",
              "search_log.json", "validation.json"]

    # report
    L = []
    L.append(f"# Verification report — {brief.get('case_id')}")
    L.append("")
    L.append(f"- 生成时间（UTC）：{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}")
    L.append(f"- 状态：`{status}`；校验：`{validation.get('status')}`（passed {validation.get('n_passed')}, "
             f"violations {len(validation.get('violations', []))}）")
    L.append(f"- 输入：{len(claims_payload.get('claims', []))} 条待核验论断（问题，不是事实）→ {n_atoms} 个可独立核验的子判断；"
             f"{len(sources)} 个来源（{cand_payload.get('n_units')} 句候选）")
    L.append(f"- 判定分布：supported {verdict_counts.get('supported', 0)} / partially_supported "
             f"{verdict_counts.get('partially_supported', 0)} / contradicted {verdict_counts.get('contradicted', 0)} / "
             f"insufficient_evidence {verdict_counts.get('insufficient_evidence', 0)}；冲突 {len(conflicts)}")
    L.append("")
    L.append("## 1. 总览")
    L.append("")
    L.append("| 论断 | 子判断 | 判定 | 限定性判定 |")
    L.append("|---|---|---|---|")
    for c in claim_summary:
        atoms_txt = "; ".join(f"{a['atom_id']} = {a['verdict']}" for a in c["atoms"])
        L.append(f"| {c['claim_id']}: {c['claim_text'][:90].replace('|', '/')} | {atoms_txt} | "
                 f"{c['verdict']} | {str(c.get('verdict_qualified') or '').replace('|', '/')[:80]} |")
    L.append("")
    L.append("## 2. 证据卡片（论断 → 子判断 → 证据 → 判定 → 理由）")
    L.append("")
    for card in cards:
        L.append(f"### {card['card_id']} · {card['verdict']} · confidence={card['confidence']}")
        L.append("")
        L.append(f"- **原论断**：{card['claim_text']}")
        L.append(f"- **子判断 [{card['atom_type']}]**：{card['atom_text']}")
        p = card["preserved"]
        cons = []
        if p.get("comparator"):
            cons.append(f"comparator={p['comparator']}")
        if p.get("direction"):
            cons.append(f"direction={p['direction']}")
        if p.get("negation"):
            cons.append("negation=true")
        if p.get("significance"):
            cons.append("significance=" + ", ".join(p["significance"]))
        if p.get("quantities"):
            cons.append("quantities=" + ", ".join(p["quantities"][:6]))
        if p.get("scope"):
            cons.append("scope=" + "; ".join(p["scope"]))
        if p.get("conditions"):
            cons.append("conditions=" + "; ".join(p["conditions"][:3]))
        if cons:
            L.append("- **保留约束**：" + "；".join(cons))
        L.append(f"- **判定理由**：{card['rationale']}")
        for ev in card["evidence"]:
            L.append(f"  - [{ev.get('relation')}] `{ev.get('locator')}` (section: {ev.get('section') or '—'})"
                     f"：{str(ev.get('quote', ''))[:300]!r}")
        for cf in card["conflicts"]:
            L.append(f"  - （冲突源）`{cf.get('locator')}`：{str(cf.get('quote', ''))[:260]!r}")
        if card["limitations"]:
            L.append("- **限制/未覆盖**：" + "；".join(card["limitations"]))
        if card["unverified_aspects"]:
            L.append("- **无法由原文确定**：" + "；".join(card["unverified_aspects"]))
        L.append("")
    L.append("## 3. 来源冲突")
    L.append("")
    if conflicts:
        for cf in conflicts:
            L.append(f"- {cf['claim_id']}/{cf['atom_id']}：支持方 "
                     + "; ".join(f"`{e.get('locator')}`" for e in cf["support"] if e.get("relation") == "supports")
                     + f" vs 反对方 `{cf['opposite'].get('locator')}`；判定 {cf.get('claim_verdict')}"
                       f"（{cf.get('qualified_verdict')}）")
    else:
        L.append("未发现需要并列的冲突来源（或没有足够证据判定冲突）。")
    L.append("")
    L.append("## 4. 证据不足 / 部分支持 / 限制")
    L.append("")
    for u in uncertainties[:40]:
        L.append(f"- {u.get('claim_id')}/{u.get('atom_id', '')} [{u.get('verdict', u.get('kind'))}]：{u.get('detail', '')[:240]}")
    if not uncertainties:
        L.append("无。")
    L.append("")
    L.append("## 5. 方法与诚实边界")
    L.append("")
    L.append("- 拆得开：`split_claims.py` 按句号/分号/转折与条件并列拆子判断，提取比较方向、否定、显著性、数量、范围、条件；组织方若提供 pre-split 则优先。")
    L.append("- 找得到：`retrieve_evidence.py` 句级/两句窗口检索，候选带 `locator`（`S源:p页:b块@起-止`）与逐字引文；`validate_assessment.py` 逐字复核。")
    L.append("- 判得准：四级判定（supported/partially_supported/contradicted/insufficient_evidence）；主题相关不等于支持；反证需明确相反信号；冲突并列双方位置并给限定性判定。")
    L.append("- 说得清：范围/样本/条件/因果 vs 关联/无法由原文确定写入每张卡与 uncertainties。")
    for l in limitations:
        L.append(f"- 限制：{l}")
    L.append("")
    (out / "verification_report.md").write_text("\n".join(L), encoding="utf-8")
    files.append("verification_report.md")

    run_notes = {"case_id": brief.get("case_id"), "status": status, "actual_status": actual,
                 "validation": {"status": validation.get("status"),
                                "violations": validation.get("violations", [])[:20],
                                "warnings": validation.get("warnings", [])[:20]},
                 "limitations": limitations,
                 "not_done": ["no external literature/retraction lookup", "no experimental reanalysis",
                              "no comparison score against a base agent (platform-provided)"],
                 "environment": {"python": env.get("python")},
                 "claims_source": brief.get("claims_source"),
                 "files": sorted(set(files + ["result.json"]))}
    jdump(out / "run_notes.json", run_notes)
    files.append("run_notes.json")

    result = {
        "case_id": brief.get("case_id"), "status": status, "status_actual": actual,
        "summary": summary,
        "claims": claim_summary,
        "evidence_cards": "evidence_cards.json",
        "cards": cards,
        "atoms": atoms_payload.get("claims", []),
        "conflicts": conflicts,
        "uncertainties": uncertainties,
        "limitations": limitations,
        "evidence": {"file": "evidence.json", "n": len(evidence_items)},
        "sources": search_log["sources"],
        "search_log": {"file": "search_log.json", "n_sources": len(sources),
                       "n_sentences": cand_payload.get("n_units")},
        "validation": validation,
        "global_notes": global_notes,
        "files": sorted(set(files + ["result.json"])),
        "deliverables": DELIVERABLES,
        "output_contract": contract,
        "run": {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "python": env.get("python"), "claims_source": brief.get("claims_source"),
                "decomposition": "sentence/contrast/conditional-and split + preserved constraints",
                "retrieval": "sentence + 2-sentence windows, IDF terms + quantity/direction/negation/scope signals",
                "budget": "platform-recorded; scripts do not call the network"},
    }
    field_map = {}
    for key in contract:
        k = key.lower()
        if key == "case_id":
            result.setdefault("case_id", brief.get("case_id"))
            field_map[key] = "result.json#case_id"
            continue
        if key == "status":
            field_map[key] = "result.json#status"
            continue
        if key in {"claims", "evidence_cards", "conflicts", "uncertainties", "limitations", "summary"}:
            field_map[key] = f"result.json#{key}"
            continue
        target = None
        for words, fname in CONTRACT_HINTS:
            if any(w in k for w in words):
                target = fname
                break
        target = target or "result.json"
        if target == "assessments.json":
            result[key] = {"file": "assessments.json", "claims": claim_summary}
        elif target == "evidence_cards.json":
            result[key] = {"file": "evidence_cards.json", "n_cards": len(cards), "cards": cards}
        elif target == "conflicts.json":
            result[key] = conflicts
        elif target == "uncertainties.json":
            result[key] = uncertainties
        elif target == "search_log.json":
            result[key] = "search_log.json"
        elif target == "verification_report.md":
            result[key] = "verification_report.md"
        else:
            result[key] = {"files": sorted(set(files + ["result.json"])), "summary": summary}
        field_map[key] = target
    result["contract_field_map"] = field_map
    jdump(out / "result.json", result)
    print("ASSEMBLED", out, "status", status, "cards", len(cards), "verdicts", verdict_counts,
          "conflicts", len(conflicts), "uncertainties", len(uncertainties))
    return 0


def blocks_available(sources):
    return any(s.get("pages") for s in sources)


if __name__ == "__main__":
    sys.exit(main())
