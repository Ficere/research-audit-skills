#!/usr/bin/env python3
"""Step 7: align the draft to the source and assemble the contracted deliverables.

Reads work artifacts (case_brief.json, source_model.json, retention_plan.json,
fidelity_report.json, draft.md, optional terminology.json / decisions.json) and
writes to the output dir:

  deliverable.md            the editable adapted manuscript
  preserved_facts.json/.md  must-keep numbers, citations, figure refs, conditions
  evidence_map.json         draft sentence/paragraph -> source locator/quote
  change_log.md/.json       per-sentence keep/compress/drop + reason + confirmations
  audience_brief.md         audience, genre, limits, assumptions
  limitations.md            assumptions, warnings, unresolved items
  terminology.json          locked terms / abbreviations (if not supplied)
  contract_fields/<key>.json  one summary per output_contract field
  result.json               case_id + every output_contract field + artifacts/status

The contract field values are relative artifact paths (case_id stays verbatim).
Gate: exits 1 when the fidelity report has ERRORs; writes status=partial and
lists them under `unresolved` instead of hiding them.

Usage:
  python3 assemble.py --input /input --work /app/work --output /app/output [--draft /app/work/draft.md]
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_fidelity import (  # noqa: E402
    run_verification, write_markdown, find_draft_sentences, content_words,
    number_tokens, clean_for_numbers, norm_text, cond_in_draft, word_count,
)
from extract_source import CIT_BRACKET_RE  # noqa: E402

DRAFT_CANDIDATES = ["draft.md", "deliverable.md", "adapted.md", "adaptation.md", "rewrite.md",
                    "output.md", "final.md", "draft.txt"]
OWN_ARTIFACTS = {"case_brief.json", "source_model.json", "retention_plan.json", "fidelity_report.json",
                 "fidelity_report.md", "case_brief.overrides.json", "retention_overrides.json",
                 "terminology.json", "decisions.json", "notes.json"}


def safe_name(k: str) -> str:
    s = re.sub(r"[^A-Za-z0-9_.\-]+", "_", k).strip("_") or "field"
    return s[:60]


def find_draft(work: Path, explicit=None):
    if explicit:
        return Path(explicit)
    for name in DRAFT_CANDIDATES:
        p = work / name
        if p.exists() and p.stat().st_size > 0:
            return p
    cands = [p for p in work.glob("*") if p.is_file() and p.suffix in (".md", ".txt")
             and p.name not in OWN_ARTIFACTS]
    if cands:
        return max(cands, key=lambda p: p.stat().st_mtime)
    return work / "draft.md"


def best_matches(draft_sents, src_sentences, keep_ids):
    """For each draft sentence return best source sentence matches with score."""
    src_words = {sid: content_words(t) for sid, t in src_sentences.items()}
    out = []
    for ds in draft_sents:
        dw = content_words(ds["text"])
        if not dw:
            out.append({"draft": ds, "matches": [], "score": 0.0})
            continue
        scored = []
        for sid, sw in src_words.items():
            if not sw:
                continue
            inter = dw & sw
            if not inter:
                continue
            score = len(inter) / max(1, len(dw))
            # boost must-keep sentences slightly
            if sid in keep_ids:
                score *= 1.08
            scored.append((score, len(inter), sid))
        scored.sort(key=lambda x: (-x[0], -x[1], x[2]))
        matches = [{"source_sentence": sid, "score": round(sc, 3), "shared_terms": sorted(dw & src_words[sid])[:12]}
                   for sc, _, sid in scored[:2] if sc >= 0.12]
        out.append({"draft": ds, "matches": matches, "score": matches[0]["score"] if matches else 0.0})
    return out


def file_sha256(p: Path) -> str:
    import hashlib
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    ap.add_argument("--draft", default=None)
    ap.add_argument("--deliverable-name", default="deliverable.md")
    args = ap.parse_args()
    work = Path(args.work)
    outdir = Path(args.output)
    outdir.mkdir(parents=True, exist_ok=True)

    brief = json.loads((work / "case_brief.json").read_text(encoding="utf-8"))
    model = json.loads((work / "source_model.json").read_text(encoding="utf-8"))
    plan = json.loads((work / "retention_plan.json").read_text(encoding="utf-8"))
    draft_path = find_draft(work, args.draft)
    draft = draft_path.read_text(encoding="utf-8", errors="replace") if draft_path.exists() else ""

    report = run_verification(draft_path, brief, model, plan, work)
    (work / "fidelity_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    write_markdown(report, work / "fidelity_report.md")

    # extra agent-authored notes (optional)
    decisions = {}
    for name in ("decisions.json", "confirmations.json"):
        p = work / name
        if p.exists():
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                for k in ("human_confirmations", "unresolved", "limitations", "notes"):
                    if isinstance(d.get(k), list):
                        decisions.setdefault(k, []).extend(d[k])
            except Exception:  # noqa: BLE001
                pass

    # ---- deliverable ----
    dc_name = args.deliverable_name
    contract = brief.get("output_contract") or {}
    contract_keys = list(contract_keys_ordered(contract, brief))
    dname = deliverable_name_for(brief, contract_keys, dc_name)
    (outdir / dname).write_text(draft.rstrip() + "\n", encoding="utf-8")

    # ---- alignment ----
    draft_sents = find_draft_sentences(draft)
    src_sentences = {}
    src_blocks = {}
    for b in model["blocks"]:
        for s in b["sentences"]:
            src_sentences[s["id"]] = s["text"]
            src_blocks[s["id"]] = b["id"]
    keep_ids = set(plan.get("must_keep", {}).get("sentence_ids", []))
    aligned = best_matches(draft_sents, src_sentences, keep_ids)

    evidence_items = []
    reverse = {}
    for a in aligned:
        ds = a["draft"]
        matches = a["matches"]
        item = {
            "draft_locator": ds["id"], "line": ds.get("line"), "draft_text": ds["text"],
            "source_locators": [m["source_sentence"] for m in matches],
            "source_quotes": [src_sentences[m["source_sentence"]][:400] for m in matches],
            "match": matches,
        }
        if not matches:
            item["status"] = "no_source_match"
        else:
            item["status"] = "matched" if a["score"] >= 0.35 else "weak_match"
        evidence_items.append(item)
        for m in matches:
            reverse.setdefault(m["source_sentence"], []).append({"draft_locator": ds["id"], "score": m["score"]})

    evidence_map = {
        "case_id": brief.get("case_id", "UNKNOWN"),
        "method": "content-word overlap between draft sentences and source sentences (lexical, deterministic); "
                  "weak matches need manual review",
        "items": evidence_items,
        "must_keep_claims": [
            {"source_locator": sid, "source_text": src_sentences.get(sid, "")[:500],
             "draft_locators": reverse.get(sid, []),
             "status": "covered" if reverse.get(sid) else "not_located"}
            for sid in plan.get("must_keep", {}).get("sentence_ids", [])
        ],
    }
    (outdir / "evidence_map.json").write_text(json.dumps(evidence_map, ensure_ascii=False, indent=2), encoding="utf-8")

    # ---- preserved facts ----
    clean = clean_for_numbers(draft)
    dnums = number_tokens(clean)
    draft_lines = draft.split("\n")
    mk = plan.get("must_keep", {})

    def line_of_fragment(frag: str):
        low = draft.lower()
        pos = low.find(frag.lower())
        if pos < 0:
            return None
        return draft[:pos].count("\n") + 1

    preserved = {"case_id": brief.get("case_id"), "numbers": [], "citations": [], "figure_refs": [],
                 "conditions": [], "hedges": [], "summary": {}}
    for item in mk.get("numbers", []):
        try:
            num = round(float(item["value"]), 9)
        except (KeyError, TypeError, ValueError):
            continue
        su = (item.get("unit") or "").lower()
        unit_c = su
        found = None
        for (val, v, u, st, en) in dnums:
            if round(v, 9) != num:
                continue
            uc = (u or "").lower()
            if not su:
                found = (val, u, st, en)
                break
            if uc == su or (unit_compatible(uc, su)):
                found = (val, u, st, en)
                break
        if found is None:
            # fall back to value-only occurrence
            for (val, v, u, st, en) in dnums:
                if round(v, 9) == num:
                    found = (val, u, st, en)
                    break
        rec = {"value": item["value"], "unit": item.get("unit", ""), "source_locators": item.get("locators", []),
               "status": "preserved" if found else "missing", "draft_contexts": []}
        if found:
            val, u, st, en = found
            line = clean[:st].count("\n") + 1
            rec["draft_locator"] = f"line:{line}"
            rec["draft_context"] = clean[max(0, st - 45): min(len(clean), en + 45)].replace("\n", " ").strip()
        preserved["numbers"].append(rec)
    for item in mk.get("citations", []):
        surface = item.get("surface", "")
        if surface.startswith("["):
            ok = surface.replace(" ", "") in draft.replace(" ", "") or surface in draft
            if not ok:
                # allow individual numbers
                inner = surface.strip("[]")
                parts = inner.replace("–", "-").split("-")
                if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
                    ok = all(f"[{n}]" in draft for n in range(int(parts[0]), int(parts[1]) + 1))
        else:
            ok = norm_text(surface) in norm_text(draft)
        preserved["citations"].append({"surface": surface, "source_locators": item.get("locators", []),
                                       "status": "preserved" if ok else "missing",
                                       "draft_locator": (f"line:{line_of_fragment(surface)}" if ok and line_of_fragment(surface) else None)})
    for item in mk.get("figure_refs", []):
        canon = item.get("canonical") or item.get("surface", "")
        keys = {norm_text(canon), norm_text(canon).replace("figure ", "fig. "), norm_text(canon).replace("figure ", "fig ")}
        low = norm_text(draft)
        ok = any(k and k in low for k in keys)
        preserved["figure_refs"].append({"ref": canon, "source_locators": item.get("locators", []),
                                         "status": "preserved" if ok else "missing"})
    draft_low = draft.lower()
    for item in mk.get("conditions", []):
        ok = cond_in_draft(item.get("key", ""), draft_low)
        preserved["conditions"].append({"condition": item.get("key"), "source_locators": item.get("locators", []),
                                        "status": "preserved" if ok else "missing"})
    for cat, val in (mk.get("hedges") or {}).items():
        from verify_fidelity import has_hedge_category
        preserved["hedges"].append({"category": cat, "surfaces": sorted(set(val.get("surfaces", []))),
                                    "status": "preserved" if has_hedge_category(cat, draft) else "check"})
    total = sum(len(preserved[k]) for k in ("numbers", "citations", "figure_refs", "conditions"))
    kept = sum(1 for k in ("numbers", "citations", "figure_refs", "conditions") for r in preserved[k] if r["status"] == "preserved")
    preserved["summary"] = {
        "total": total, "preserved": kept, "missing": total - kept,
        "new_data_numbers": sum(1 for i in report.get("issues", []) if i["code"] == "number_unsupported"),
        "note": "Every must-keep atom is checked against the draft; numbers in the draft that are absent from the source are flagged.",
    }
    (outdir / "preserved_facts.json").write_text(json.dumps(preserved, ensure_ascii=False, indent=2), encoding="utf-8")
    preserved_md = ["# Preserved facts — " + str(brief.get("case_id")), "",
                    f"Preserved {kept}/{total} must-keep atoms (numbers/citations/figure refs/conditions).", ""]
    for section, arr in (("Numbers", preserved["numbers"]), ("Citations", preserved["citations"]),
                         ("Figure / table references", preserved["figure_refs"]), ("Conditions & scope", preserved["conditions"])):
        preserved_md += [f"## {section}", "", "| item | status | draft locator | source |", "|---|---|---|---|"]
        if not arr:
            preserved_md.append("| (none) | - | - | - |")
        for r in arr:
            if "value" in r:
                it = str(r["value"]) + (" " + r["unit"] if r.get("unit") else "")
            elif "ref" in r:
                it = r["ref"]
            elif "condition" in r:
                it = r["condition"]
            else:
                it = r.get("surface", "")
            src = ", ".join(r.get("source_locators", [])[:2]).replace("|", "/")
            preserved_md.append(f"| {str(it).replace('|', '/')} | {r['status']} | {r.get('draft_locator') or ''} | {src} |")
        preserved_md.append("")
    (outdir / "preserved_facts.md").write_text("\n".join(preserved_md), encoding="utf-8")

    # ---- change log ----
    cl = {"case_id": brief.get("case_id"), "source_edits": [], "draft_paragraphs": [],
          "human_confirmations": [], "unresolved": [], "limitations": []}
    for b in plan.get("blocks", []):
        for s in b.get("sentences", []):
            rec = {"source_sentence": s["id"], "source_text": s["text"], "decision": s["decision"],
                   "reason": s.get("reason", ""), "role": s.get("role", ""),
                   "draft_locators": [x["draft_locator"] for x in reverse.get(s["id"], [])]}
            cl["source_edits"].append(rec)
    for a in aligned:
        cl["draft_paragraphs"].append({"draft_locator": a["draft"]["id"], "line": a["draft"].get("line"),
                                       "matched_source": a["matches"][0]["source_sentence"] if a["matches"] else None,
                                       "match_score": a["score"]})
    warn_confirm = []
    for i in report.get("issues", []):
        if i["severity"] == "warning":
            warn_confirm.append({"issue": i["code"], "message": i["message"], "question":
                                 "Is this acceptable for the target audience, or should the draft be revised?"})
    for a in brief.get("assumptions", []):
        cl["human_confirmations"].append({"issue": "assumption", "message": a,
                                          "question": "Confirm this assumption or supply the missing constraint."})
    cl["human_confirmations"] += warn_confirm
    cl["human_confirmations"] += decisions.get("human_confirmations", [])
    cl["unresolved"] += decisions.get("unresolved", [])
    for i in report.get("issues", []):
        if i["severity"] == "error":
            cl["unresolved"].append({"issue": i["code"], "message": i["message"]})
    cl["limitations"] = list(brief.get("assumptions", [])) + list(decisions.get("limitations", []))
    cl["limitations"].append("Adaptation and checks are generated from the supplied source files only; no external facts were added.")
    cl["limitations"].append("Lexical checks cannot judge meaning; every warning should be reviewed by a human before publication.")
    (outdir / "change_log.json").write_text(json.dumps(cl, ensure_ascii=False, indent=2), encoding="utf-8")

    md = [f"# Change log — {brief.get('case_id')}", "",
          "## What changed, sentence by sentence", "",
          "| source | decision | role | reason | draft locators |", "|---|---|---|---|---|"]
    for r in cl["source_edits"]:
        md.append(f"| {r['source_sentence']} | {r['decision']} | {r['role']} | {str(r['reason']).replace('|', '/')} | "
                  f"{', '.join(r['draft_locators']) or '-'} |")
    md += ["", "## Draft paragraphs and their source anchors", "",
           "| draft | line | best source | score |", "|---|---|---|---|"]
    for r in cl["draft_paragraphs"]:
        md.append(f"| {r['draft_locator']} | {r.get('line')} | {r['matched_source'] or '-'} | {r['match_score']} |")
    md += ["", f"## Human confirmations / open questions — {len(cl['human_confirmations'])}", ""]
    if not cl["human_confirmations"]:
        md.append("(none)")
    for c in cl["human_confirmations"]:
        md.append(f"- **{c.get('issue')}**: {c.get('message')}  \n  → {c.get('question')}")
    md += ["", f"## Unresolved / not done — {len(cl['unresolved'])}", ""]
    if not cl["unresolved"]:
        md.append("(none)")
    for c in cl["unresolved"]:
        md.append(f"- **{c.get('issue')}**: {c.get('message')}")
    na = [r for r in cl["source_edits"] if r["decision"] == "drop"]
    md += ["", f"## Dropped / compressed (source → reason)", ""]
    if not na:
        md.append("(none)")
    for r in na:
        md.append(f"- {r['source_sentence']} [{r['decision']}]: {r['reason']} — {r['source_text'][:160]}")
    md.append("")
    (outdir / "change_log.md").write_text("\n".join(md), encoding="utf-8")

    # ---- audience brief ----
    cons = brief.get("constraints", {})
    ab = [f"# Audience & task brief — {brief.get('case_id')}", "",
          f"- **Audience**: {brief.get('audience')}",
          f"- **Genre / format**: {brief.get('genre')}",
          f"- **Language**: {brief.get('language')}", ""]
    limits = {k: cons.get(k) for k in ("min_words", "max_words", "min_chars", "max_chars") if cons.get(k)}
    ab.append(f"- **Length limits**: {json.dumps(limits) if limits else 'none stated'}")
    ab.append(f"- **Required sections**: {cons.get('required_sections') or 'none stated'}")
    ab.append("")
    ab.append("## Assumptions")
    ab += ["- " + a for a in (brief.get("assumptions") or ["(none)"])]
    ab.append("")
    ab.append("## Hint sources (raw discoveries; verify against case.json / task.md)")
    for h in (brief.get("hints") or {}).get("audience", [])[:5]:
        ab.append(f"- audience ← {h.get('from')}: {h.get('value')}")
    for h in (brief.get("hints") or {}).get("genre", [])[:5]:
        ab.append(f"- genre ← {h.get('from')}: {h.get('value')}")
    ab.append("")
    (outdir / "audience_brief.md").write_text("\n".join(ab), encoding="utf-8")

    # ---- limitations ----
    lim = [f"# Limitations & open items — {brief.get('case_id')}", "", "## Assumptions"]
    lim += ["- " + a for a in (cl["limitations"] or ["(none)"])]
    lim += ["", "## Warnings to review"]
    w = [i for i in report.get("issues", []) if i["severity"] == "warning"]
    lim += [f"- {i['code']}: {i['message']}" for i in w] or ["(none)"]
    lim += ["", "## Unresolved"]
    lim += [f"- {u.get('issue')}: {u.get('message')}" for u in cl["unresolved"]] or ["(none)"]
    lim += ["", "## Not verified locally", "- This deliverable was not run against the hidden evaluation cases; "
            "no external sources were consulted beyond /input."]
    (outdir / "limitations.md").write_text("\n".join(lim), encoding="utf-8")

    # ---- terminology ----
    term_path = work / "terminology.json"
    if term_path.exists():
        try:
            term = json.loads(term_path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            term = {}
    else:
        term = {}
    if not term:
        term = {
            "abbreviations": [{"abbr": a["abbr"], "expansion": a.get("expansion", "")}
                              for a in model.get("abbreviations", []) if a.get("expansion")],
            "canonical": {}, "allowed_jargon": [], "allowed_abbreviations": [],
            "note": "Auto-built from source definitions; lock deliberate substitutions in terminology.json.",
        }
    (outdir / "terminology.json").write_text(json.dumps(term, ensure_ascii=False, indent=2), encoding="utf-8")

    # ---- result.json ----
    artifacts = {
        "deliverable": dname,
        "preserved_facts": "preserved_facts.json",
        "preserved_facts_md": "preserved_facts.md",
        "evidence_map": "evidence_map.json",
        "change_log": "change_log.md",
        "change_log_json": "change_log.json",
        "audience_brief": "audience_brief.md",
        "limitations": "limitations.md",
        "terminology": "terminology.json",
        "fidelity_report": "fidelity_report.json",
    }
    status = "ok" if report["summary"]["errors"] == 0 else "partial"
    unresolved = cl["unresolved"]
    if not unresolved and status == "partial":
        unresolved = [{"issue": "fidelity", "message": "fidelity check failed"}]
    # contract fields
    field_dir = outdir / "contract_fields"
    field_dir.mkdir(exist_ok=True)
    contract_values = {}
    mapping_log = {}
    for key in contract_keys:
        primary, why = map_contract_key(key, status, artifacts)
        mapping_log[key] = {"primary": primary, "rule": why}
        contract_values[key] = primary
        cf = {
            "field": key,
            "description": (brief.get("contract_descriptions") or {}).get(key, ""),
            "value": primary,
            "rule": why,
            "status": status,
            "summary": {"case_id": brief.get("case_id"), "words": report["metrics"].get("words"),
                        "preserved": preserved["summary"], "fidelity_errors": report["summary"]["errors"],
                        "fidelity_warnings": report["summary"]["warnings"]},
            "artifacts": artifacts,
        }
        (field_dir / (safe_name(key) + ".json")).write_text(json.dumps(cf, ensure_ascii=False, indent=2), encoding="utf-8")

    result = {"case_id": brief.get("case_id", "UNKNOWN"), "status": status}
    # keep the contract's own key order; case_id first
    for key in contract_keys:
        if key == "case_id":
            result["case_id"] = brief.get("case_id", "UNKNOWN")
        else:
            result[key] = contract_values[key]
    if "case_id" not in contract_keys:
        result["case_id"] = brief.get("case_id", "UNKNOWN")
    result.update({
        "artifacts": artifacts,
        "output_contract_fields": {k: (brief.get("contract_descriptions") or {}).get(k, "") for k in contract_keys},
        "contract_field_artifacts": {k: f"contract_fields/{safe_name(k)}.json" for k in contract_keys},
        "mapping_log": mapping_log,
        "summary": {"words": report["metrics"].get("words"), "chars": report["metrics"].get("chars"),
                    "must_keep_claims": report["metrics"].get("must_keep_sentences"),
                    "preserved_atoms": preserved["summary"],
                    "fidelity_errors": report["summary"]["errors"],
                    "fidelity_warnings": report["summary"]["warnings"],
                    "human_confirmations": len(cl["human_confirmations"])},
        "preserved_summary": preserved["summary"],
        "limitations": cl["limitations"],
        "unresolved": unresolved,
        "sources": [{"file": f["path"], "sha256": f["sha256"]} for f in model.get("files", [])],
        "checks": {"fidelity_report": "fidelity_report.json", "fidelity_status": report["status"]},
    })
    (outdir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    # gate
    ok = status == "ok" and all(k in result for k in contract_keys) and (outdir / dname).stat().st_size > 0
    print(f"ASSEMBLE artifacts={len(artifacts)} contract_keys={len(contract_keys)} status={status} "
          f"preserved={kept}/{total} warnings={report['summary']['warnings']}")
    for k in contract_keys:
        print(f"  contract[{k}] -> {result.get(k)}")
    print(f"WROTE {outdir}/result.json")
    if not ok:
        print("RESULT: FAIL — fix errors in work/fidelity_report.json and re-run assemble")
        for u in unresolved:
            print(f"  unresolved: {u.get('issue')}: {str(u.get('message'))[:160]}")
        return 1
    print("RESULT: PASS")
    return 0


def unit_compatible(draft_unit: str, src_unit: str) -> bool:
    from verify_fidelity import unit_canon
    a, b = unit_canon(draft_unit), unit_canon(src_unit)
    if a == b:
        return True
    # common equivalences
    pairs = {("mg", "milligram"), ("kg", "kilogram"), ("ml", "milliliter"), ("cm", "centimeter"),
             ("m", "meter"), ("g", "gram"), ("l", "liter")}
    return (a, b) in pairs or (b, a) in pairs


def contract_keys_ordered(contract: dict, brief: dict):
    keys = list(contract.keys())
    if "case_id" not in keys:
        keys = ["case_id"] + keys
    return keys


def deliverable_name_for(brief: dict, keys, default: str) -> str:
    for k in keys:
        low = k.lower()
        if any(t in low for t in ("deliverable", "manuscript", "draft", "adapted", "article", "rewrite", "manuscript")):
            return default
    return default


def map_contract_key(key: str, status: str, artifacts: dict):
    k = key.lower()
    if k == "case_id":
        return "case_id", "verbatim case_id"
    rules = [
        (["deliverable", "manuscript", "draft", "article", "adapt", "rewrite", "output_text", "manuscript", "稿件", "改写稿", "目标文稿", "正文"], "deliverable.md", "primary editable manuscript"),
        (["preserved_fact", "preserved", "fact", "fidelity", "retention", "保留", "事实"], "preserved_facts.json", "must-keep facts & preservation status"),
        (["evidence_map", "evidence", "source_map", "provenance", "citation_map", "trace", "证据", "来源"], "evidence_map.json", "claim -> source locators/quotes"),
        (["change_log", "change", "diff", "revision", "modification", "修改", "改动", "差异"], "change_log.md", "per-sentence decisions, reasons, confirmations"),
        (["terminolog", "term", "glossary", "术语"], "terminology.json", "locked terms and abbreviations"),
        (["audience", "reader", "profile", "target", "受众", "读者"], "audience_brief.md", "audience/genre/constraint brief"),
        (["limitation", "uncertain", "unknown", "gap", "open_question", "confirm", "局限", "不确定", "待确认"], "limitations.md", "assumptions, warnings, open items"),
        (["status", "状态"], status, "run status"),
    ]
    for toks, target, why in rules:
        if any(t in k for t in toks):
            return target, why
    return f"contract_fields/{safe_name(key)}.json", "unmapped contract field: dedicated summary artifact"


if __name__ == "__main__":
    sys.exit(main())
