#!/usr/bin/env python3
"""Validate the presentation plan BEFORE building the deck.

Hard gates (errors, exit 1):
  - goal / audience / constraints present (duration_min, slide_count from task/case)
  - slide count honours the fixed constraint; ids unique & ordered
  - every content slide has title, one-sentence claim, <=6 short bullets
  - every content slide has >=1 evidence item; source_id/block exist; quote is
    verbatim in that block-anchored source; supports in {strong,moderate,weak,contradicts}
  - evidence strength recorded on each evidenced slide
  - speaker notes present, long enough, not a copy of the bullets
  - total planned time within -15%..+10% of duration_min
  - narrative mainline exists and covers question -> method -> result -> conclusion
  - >=3 Q&A items (question + answer); cited quotes verified
  - numbers shown on slides must occur in the source texts
  - must_include / required_sections from constraints are covered
  - source parse problems are recorded in uncertainties/source_gaps
Warnings: bullets too long, notes short, visual reference not located, etc.

Writes <work>/plan_validation.json.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from skilllib import find_quote, norm_key, norm_text, read_json, truncate, word_count, write_json  # noqa: E402

KINDS = {"title", "section", "background", "question", "method", "result", "discussion",
         "conclusion", "limitations", "qa", "agenda", "references", "other"}
STRENGTHS = {"strong", "moderate", "weak"}
SUPPORTS = {"strong", "moderate", "weak", "contradicts", "background"}
NO_EVIDENCE_KINDS = {"title", "section", "qa", "agenda", "references"}
STOP = set("the of and to in a is are was were be been being for on with as by at from that this these those it its "
           "we our they their than then which who whom whose not no but or an can could may might should would will "
           "have has had do does did into between among within without using used use shown show shows results result "
           "study studies data figure table fig et al".split())


def tokens(s):
    return [t for t in re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]", norm_key(s)) if t not in STOP]


def suggest_blocks(blocks, quote, source_id, k=3):
    qt = set(tokens(quote))
    if not qt:
        return []
    scored = []
    for b in blocks:
        if source_id and b["source_id"] != source_id:
            continue
        bt = set(tokens(b["text"]))
        score = len(qt & bt) / (len(qt) + 1e-9)
        if score > 0.1:
            scored.append((score, b))
    scored.sort(key=lambda x: -x[0])
    return [(b["id"], b.get("page"), truncate(b["text"], 100)) for _, b in scored[:k]]


def num_tokens(s):
    """Numeric facts that must be source-grounded (decimals, percents, units, 2+ digit ints)."""
    out = []
    for m in re.finditer(r"(?<![\w.])(\d+(?:\.\d+)?(?:\s*[%％])?|\d+(?:\.\d+)?\s*(?:pp|ms|min|h|°C|K|mg|kg|mL|μL|nm|mm|cm|km|Hz|kHz|MHz|GHz|eV|mV|mA|dB|fold|倍|例|人|天|周|月|年))",
                         str(s or "")):
        raw = m.group(1).strip()
        if re.fullmatch(r"\d+", raw) and len(raw) < 2:
            continue
        out.append(raw)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--plan", default="")
    args = ap.parse_args()
    work = Path(args.work)
    plan_path = Path(args.plan) if args.plan else work / "plan.json"
    plan = read_json(plan_path, {}) or {}
    manifest = read_json(work / "input_manifest.json", {}) or {}
    sources = read_json(work / "sources.json", []) or []
    blocks = read_json(work / "blocks.json", []) or []
    env = read_json(work / "env_report.json", {}) or {}

    errors, warnings = [], []
    stats = {"slides": 0, "evidenced_slides": 0, "evidence_items": 0, "qa_items": 0, "planned_seconds": 0}

    def err(code, msg):
        errors.append({"code": code, "message": msg})

    def warn(code, msg):
        warnings.append({"code": code, "message": msg})

    if not plan:
        err("plan_missing", f"{plan_path} missing or unreadable JSON. Write plan.json following templates/plan.template.json.")
        write_json(work / "plan_validation.json", {"ok": False, "errors": errors, "warnings": warnings, "stats": stats})
        print("ERROR plan_missing:", plan_path)
        return 1

    case_id = str(plan.get("case_id") or "")
    if not case_id:
        err("case_id", "plan.case_id is required")
    elif manifest.get("case_id") and case_id != manifest["case_id"]:
        err("case_id_mismatch", f"plan.case_id={case_id!r} != input case_id={manifest['case_id']!r}")

    if not str(plan.get("title") or "").strip():
        err("title", "plan.title is required")
    goal = plan.get("goal") or {}
    if not str(goal.get("objective") or "").strip():
        err("goal", "plan.goal.objective is required (what the talk must achieve for this audience)")
    if not goal.get("success_criteria"):
        warn("goal_criteria", "goal.success_criteria empty: add checkable criteria (e.g. judges accept novelty, collaborators see risk)")
    aud = plan.get("audience") or {}
    if not str(aud.get("who") or "").strip():
        err("audience", "plan.audience.who is required")
    if not aud.get("concerns") and not aud.get("prior_knowledge") and not aud.get("objections"):
        warn("audience_detail", "audience has no prior_knowledge/concerns/objections: adapt background depth and Q&A")

    c = plan.get("constraints") or {}
    dur = c.get("duration_min")
    if not isinstance(dur, (int, float)) or dur <= 0 or dur > 240:
        err("constraints_duration", "plan.constraints.duration_min must be a positive number (read it from task.md/case.json)")
        dur = 0
    sc = c.get("slide_count") or {}
    if not isinstance(sc, dict) or not any(k in sc for k in ("target", "min", "max")):
        err("constraints_slide_count", "plan.constraints.slide_count needs target and/or min/max (from task.md/case.json)")
        sc = {}
    slides = plan.get("slides") or []
    stats["slides"] = len(slides)
    n = len(slides)
    if sc:
        mn, mx, tg = sc.get("min"), sc.get("max"), sc.get("target")
        if tg is not None and n != tg and not c.get("allow_variance"):
            err("slide_count", f"deck has {n} slides but constraints.slide_count.target={tg} (fixed count required; set allow_variance only if task allows)")
        if mn is not None and n < mn:
            err("slide_count", f"deck has {n} slides < min {mn}")
        if mx is not None and n > mx:
            err("slide_count", f"deck has {n} slides > max {mx}")
    if n == 0:
        err("slides_empty", "plan.slides is empty")
    if n > 40:
        err("slides_too_many", f"{n} slides: not a talk; fixed slide count should be far smaller")

    ids = []
    all_titles = []
    for i, s in enumerate(slides or []):
        sid = str(s.get("id") or f"#{i+1}")
        ids.append(sid)
        ctx = f"slide {sid}"
        kind = str(s.get("kind") or "other").lower()
        if kind not in KINDS:
            err("slide_kind", f"{ctx}: kind={kind!r} not in {sorted(KINDS)}")
        title = str(s.get("title") or "").strip()
        if not title:
            err("slide_title", f"{ctx}: title is required")
        elif re.search(r"\b(tbd|todo|lorem ipsum|placeholder)\b|待补|占位", title, re.I):
            err("slide_placeholder", f"{ctx}: title looks like a placeholder: {title!r}")
        all_titles.append(title)
        claim = str(s.get("claim") or "").strip()
        if kind not in NO_EVIDENCE_KINDS and not claim:
            err("slide_claim", f"{ctx}: one-sentence claim is required (the single takeaway of this page)")
        if claim:
            wc = word_count(claim)
            if wc > 40:
                err("claim_too_long", f"{ctx}: claim has {wc} words; compress to one speakable sentence (<= ~28 words)")
            elif wc > 30:
                warn("claim_long", f"{ctx}: claim has {wc} words; consider <=28")
            if not re.search(r"[.。!?！？;；:：]$", claim) and word_count(claim) > 8:
                warn("claim_punct", f"{ctx}: claim has no terminal punctuation")
        bullets = s.get("bullets") or []
        if not isinstance(bullets, list):
            err("slide_bullets", f"{ctx}: bullets must be a list of strings")
            bullets = []
        if len(bullets) > 6:
            err("bullets_too_many", f"{ctx}: {len(bullets)} bullets > 6; one page one idea")
        for b in bullets:
            if word_count(b) > 35:
                warn("bullet_long", f"{ctx}: bullet {word_count(b)} words (should be a short phrase): {truncate(b, 60)}")
        body_wc = word_count(claim) + sum(word_count(b) for b in bullets)
        if body_wc > 110:
            warn("body_dense", f"{ctx}: {body_wc} words of on-slide text: move detail to speaker notes")

        evidence = s.get("evidence") or []
        if not isinstance(evidence, list):
            err("slide_evidence", f"{ctx}: evidence must be a list")
            evidence = []
        if kind not in NO_EVIDENCE_KINDS and not evidence:
            err("slide_no_evidence", f"{ctx}: kind={kind} requires >=1 evidence item with a verbatim quote from the source")
        if evidence:
            stats["evidenced_slides"] += 1
        strength = str(s.get("strength") or "").lower()
        if evidence and strength not in STRENGTHS and kind not in NO_EVIDENCE_KINDS:
            err("slide_strength", f"{ctx}: evidence strength (strong|moderate|weak) is required and must match the evidence")
        for ei, ev in enumerate(evidence):
            ectx = f"{ctx} evidence[{ei}]"
            src_id = str(ev.get("source_id") or "")
            blk = str(ev.get("block") or "")
            quote = str(ev.get("quote") or "")
            sup = str(ev.get("supports") or "").lower()
            if not src_id:
                err("evidence_source", f"{ectx}: source_id required (e.g. S01)")
            if not quote:
                err("evidence_quote", f"{ectx}: quote required (verbatim sentence(s) from the source supporting the claim)")
                continue
            if sup not in SUPPORTS:
                err("evidence_supports", f"{ectx}: supports={sup!r} not in {sorted(SUPPORTS)}")
            src_blocks = [b for b in blocks if not src_id or b["source_id"] == src_id]
            if src_id and not any(b["source_id"] == src_id for b in blocks):
                err("evidence_source_unknown", f"{ectx}: source_id {src_id} not in sources.json (have {sorted(set(b['source_id'] for b in blocks))})")
                continue
            res = find_quote(src_blocks, quote, start_block=blk or None)
            if not res.get("ok"):
                sug = suggest_blocks(src_blocks, quote, src_id)
                hint = "; ".join(f"{x[0]} p.{x[1]} {x[2]}" for x in sug) if sug else "no close block"
                err("evidence_quote_not_found", f"{ectx}: quote not verbatim in {src_id or 'any source'} "
                    f"(block={blk or '-'}) -> {res.get('reason')}. Copy an exact sentence from the source. Similar blocks: {hint}")
            else:
                if blk and res.get("block_id") and not res.get("spans_blocks") and res["block_id"] != blk:
                    warn("evidence_block_loose", f"{ectx}: quote found at {res['block_id']} but block={blk} was given")
                ev.setdefault("locator", f"{src_id} p.{res.get('page')} {('§' + res['section']) if res.get('section') else ''} [{res.get('block_id')}]")
            stats["evidence_items"] += 1

        vis = s.get("visual") or {}
        if vis:
            vkind = str(vis.get("kind") or "none").lower()
            if vkind in ("figure", "table", "diagram"):
                ref = str(vis.get("ref") or "")
                if not ref and not vis.get("asset"):
                    err("visual_ref", f"{ctx}: visual.kind={vkind} needs ref (e.g. 'Figure 2') or asset path")
                vblk = str(vis.get("block") or "")
                if vblk and not any(b["id"] == vblk for b in blocks):
                    err("visual_block", f"{ctx}: visual.block={vblk} not in blocks.json")
                if ref and not vblk and not vis.get("asset") and not vis.get("note"):
                    warn("visual_unlocated", f"{ctx}: visual ref {ref!r} has no block/asset/note; locate it or state the asset is missing")

        notes = str(s.get("notes") or "").strip()
        if not notes:
            err("slide_notes", f"{ctx}: speaker notes are required")
        else:
            if len(notes) < 20:
                warn("notes_short", f"{ctx}: notes are only {len(notes)} chars")
            nt = set(tokens(notes))
            bt = set(tokens((claim or "") + " " + " ".join(bullets)))
            if bt:
                overlap = len(nt & bt) / max(1, len(bt))
                if overlap > 0.9:
                    err("notes_copy", f"{ctx}: notes repeat the slide text (token overlap {overlap:.0%}); write what you SAY, not the bullets")
            if kind not in ("title", "qa", "references") and claim and norm_key(claim)[:24] not in norm_key(notes):
                warn("notes_claim", f"{ctx}: notes do not mention the slide claim; the spoken script should land the same takeaway")

        ts = s.get("time_sec")
        if isinstance(ts, (int, float)):
            if ts <= 0:
                err("time_sec", f"{ctx}: time_sec must be > 0")
            else:
                stats["planned_seconds"] += ts
        elif kind not in ("title",):
            warn("time_missing", f"{ctx}: time_sec missing; timing cannot be checked")

        qa = s.get("qa") or []
        for qi, q in enumerate(qa):
            if not str(q.get("question") or "").strip() or not str(q.get("answer") or "").strip():
                err("slide_qa", f"{ctx} qa[{qi}]: question and answer required")
            stats["qa_items"] += 1

    # duplicate ids
    if len(ids) != len(set(ids)):
        err("slide_ids", f"duplicate slide ids: {ids}")
    # narrative
    nar = plan.get("narrative") or {}
    mainline = nar.get("mainline") or []
    if not mainline:
        err("narrative_mainline", "plan.narrative.mainline must list the slide ids of the key story (problem->method->result->conclusion)")
    else:
        unknown = [m for m in mainline if m not in ids]
        if unknown:
            err("narrative_mainline", f"mainline ids not in slides: {unknown}")
        pos = [ids.index(m) for m in mainline if m in ids]
        if pos != sorted(pos):
            warn("narrative_order", "narrative.mainline is not in slide order")
    kinds_present = {str(s.get("kind") or "").lower() for s in slides}
    for need, alts in (("method", {"method"}), ("result", {"result"}), ("conclusion", {"conclusion", "discussion"})):
        if not (kinds_present & alts):
            err("narrative_gap", f"no slide of kind {need} in the deck: the mainline (question->method->result->conclusion) is incomplete")

    # Q&A
    qa_prep = plan.get("qa_prep") or []
    for qi, q in enumerate(qa_prep):
        if not str(q.get("question") or "").strip() or not str(q.get("answer") or "").strip():
            err("qa_prep", f"qa_prep[{qi}]: question and answer required")
        stats["qa_items"] += 1
        for ei, ev in enumerate(q.get("evidence") or []):
            quote = str(ev.get("quote") or "")
            if quote and not find_quote(blocks, quote, start_block=str(ev.get("block") or "") or None).get("ok"):
                err("qa_quote", f"qa_prep[{qi}] evidence[{ei}]: quote not verbatim in sources: {truncate(quote, 80)}")
    if stats["qa_items"] < 3:
        err("qa_coverage", f"only {stats['qa_items']} Q&A items (slide qa + qa_prep); prepare >=3 anticipated questions on mechanism, data, controls and limitations")

    # timing
    if dur and stats["planned_seconds"]:
        target = dur * 60
        lo, hi = target * 0.85, target * 1.10
        if not (lo <= stats["planned_seconds"] <= hi):
            err("timing", f"planned time {stats['planned_seconds']}s vs duration {int(target)}s: outside 85%-110% window; adjust slide count/notes/time_sec")
    # numbers on slides grounded in sources
    all_src_text = " ".join(norm_text(b["text"]) for b in blocks)
    for s in slides:
        sid = str(s.get("id") or "")
        shown = " ".join([str(s.get("claim") or "")] + [str(x) for x in (s.get("bullets") or [])])
        for nt in num_tokens(shown):
            num = re.sub(r"[^\d.%]", "", nt)
            if num and num not in all_src_text:
                err("number_ungrounded", f"slide {sid}: number {nt!r} does not occur in any source text; use a source number or move it to a clearly marked assumption")

    # must_include / required_sections
    deck_text = norm_key(" ".join(all_titles + [str(s.get("claim") or "") for s in slides] +
                                 [" ".join(str(x) for x in (s.get("bullets") or [])) for s in slides] +
                                 [str(s.get("notes") or "") for s in slides]))
    for item in c.get("must_include") or []:
        if norm_key(item) not in deck_text:
            err("must_include", f"constraints.must_include item not covered in the deck: {item!r}")
    for sec in c.get("required_sections") or []:
        if norm_key(sec) not in deck_text and str(sec).lower() not in kinds_present:
            err("required_section", f"required section not covered: {sec!r}")

    # source parse problems must be recorded
    bad = [s for s in sources if s.get("parse_status") in ("failed", "low_quality")]
    if bad and not (plan.get("uncertainties") or plan.get("source_gaps") or plan.get("limitations")):
        err("uncertainty_missing", f"source parse issues for {[s['name'] for s in bad]}: record them in plan.uncertainties/source_gaps/limitations")
    if not (plan.get("limitations") or []):
        err("limitations_missing", "plan.limitations must list at least one limitation of the study/evidence (never present only strengths)")

    ok = not errors
    write_json(work / "plan_validation.json", {"ok": ok, "errors": errors, "warnings": warnings, "stats": stats,
                                               "checked_at": __import__("datetime").datetime.utcnow().isoformat() + "Z"})
    print(f"RESULT: {'PASS' if ok else 'FAIL'} ({stats['slides']} slides, {stats['evidence_items']} evidence items, "
          f"{stats['qa_items']} Q&A, {stats['planned_seconds']}s planned)")
    if warnings:
        print(f"WARNINGS ({len(warnings)}):")
        for w in warnings[:20]:
            print(f"  - [{w['code']}] {w['message']}")
    if errors:
        print(f"ERRORS ({len(errors)}):")
        for e in errors[:40]:
            print(f"  - [{e['code']}] {e['message']}")
        print("Fix plan.json and re-run check_plan.py. Do NOT bypass by editing the validator.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
