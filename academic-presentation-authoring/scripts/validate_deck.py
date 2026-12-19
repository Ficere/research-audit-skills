#!/usr/bin/env python3
"""Hard gate for the academic-presentation skill (deck plan + built deck).

Usage:
    python3 scripts/validate_deck.py --work /app/work [--output /app/output]

Plan checks (P01-P09):
  P01 plan schema, ids, roles, titles, notes
  P02 slide count matches case.json (slide_count) and plan.slide_count
  P03 speaking-time estimate within duration_min (if given)
  P04 bullets readable (count/len), content slides non-empty
  P05 every content slide has >=1 evidence: source exists, locator resolves,
      quote verbatim in the located block/page
  P06 key_numbers appear in linked quotes
  P07 uncertainty rules: every content slide has uncertainty, plan.limitations
      non-empty, a limitations slide exists, unused sources declared
  P08 sources accounted (used in evidence or sources_not_used with reason)
  P09 layouts resolve to template layouts (template mode)
Output checks (P10-P11, when --output):
  P10 built deck exists, opens, slide count/titles/notes/footers/layouts match plan
  P11 render manifest: rendered pdf/pages/pngs match, or honest structural fallback

Importable: validate_plan(work), validate_output(work, output).
"""
from __future__ import annotations

import argparse
import html
import json
import re
import zipfile
from pathlib import Path

from common import load_json, normalize_space, save_json

VALID_ROLES = {"title", "agenda", "section", "content", "limitations", "closing", "references",
               "question"}
CONTENT_ROLES = {"content", "agenda", "limitations", "section"}
LIMIT_ROLES = {"limitations"}
LIMIT_TITLE_RE = re.compile(r"(limitation|uncertaint|boundar|caveat|局限|不确定性|边界|限制)", re.I)


def norm_ws(s) -> str:
    s = html.unescape(str(s or ""))
    s = s.replace("\u00a0", " ").replace("\u2019", "'").replace("\u2018", "'")
    s = s.replace("\u201c", '"').replace("\u201d", '"')
    s = s.replace("\u2013", "-").replace("\u2014", "-").replace("\u2212", "-")
    return re.sub(r"\s+", " ", s).strip()


def norm_loose(s) -> str:
    s = norm_ws(s).lower()
    s = re.sub(r"[^\w]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def find_quote(docs, source_id, quote, locator):
    d = next((x for x in docs if x["source_id"] == source_id), None)
    if d is None:
        return None, f"source {source_id} not found"
    if not isinstance(locator, dict) or not locator.get("type"):
        return None, "locator missing (need {type: page|block, value: ...})"
    ltype = str(locator.get("type")).lower()
    lval = locator.get("value")
    if ltype == "page":
        m = re.search(r"\d+", str(lval))
        if not m:
            return None, f"bad page locator {lval!r}"
        pno = int(m.group(0))
        blocks = [b for b in d["blocks"] if b.get("page") == pno]
    elif ltype == "block":
        blocks = [b for b in d["blocks"] if b.get("block_id") == str(lval)]
    else:
        return None, f"unsupported locator type {ltype!r} (use page|block)"
    if not blocks:
        return None, f"locator {ltype}={lval} resolves to no block"
    q_ws = norm_ws(quote)
    if any(q_ws in norm_ws(b["text"]) for b in blocks):
        return "exact", None
    q_l = norm_loose(quote)
    if q_l and any(q_l in norm_loose(b["text"]) for b in blocks):
        return "loose", None
    return None, f"quote not found verbatim in {ltype}={lval} of {source_id}"


def time_estimate(notes: str) -> float:
    s = str(notes or "")
    cjk = len(re.findall(r"[\u4e00-\u9fff]", s))
    words = len(re.findall(r"[A-Za-z][A-Za-z0-9'-]*", s))
    return round(cjk / 220.0 + words / 130.0, 2)


def layout_names(brief: dict) -> dict:
    """Read layout names from the template/starting deck (needs python-pptx)."""
    try:
        from pptx import Presentation
    except Exception:  # noqa: BLE001
        return {}
    path = brief.get("template") or brief.get("starting_deck")
    if not path or not Path(path).is_file():
        return {}
    try:
        prs = Presentation(path)
        out = {}
        for mi, master in enumerate(prs.slide_masters, 1):
            for li, lay in enumerate(master.slide_layouts, 1):
                out[lay.name] = {"master": mi, "layout_index": li,
                                 "placeholders": [{"idx": ph.placeholder_format.idx,
                                                   "type": str(ph.placeholder_format.type),
                                                   "name": ph.name}
                                                  for ph in lay.placeholders]}
        return out
    except Exception:  # noqa: BLE001
        return {}


def match_layout(requested: str, names: dict) -> str:
    if not requested:
        return ""
    if requested in names:
        return requested
    r = requested.lower().strip()
    for n in names:
        if n.lower() == r:
            return n
    for n in names:
        if r in n.lower() or n.lower() in r:
            return n
    rt = set(re.findall(r"[a-z]+", r))
    best, bs = "", 0.0
    for n in names:
        nt = set(re.findall(r"[a-z]+", n.lower()))
        if not nt:
            continue
        score = len(rt & nt) / len(rt | nt)
        if score > bs:
            best, bs = n, score
    return best if bs >= 0.5 else ""


def validate_plan(work: Path) -> dict:
    work = Path(work)
    errors: list[str] = []
    warnings: list[str] = []
    checks: list[dict] = []

    def check(cid: str, ok: bool, msg: str, severity: str = "error"):
        checks.append({"id": cid, "ok": bool(ok), "message": msg, "severity": severity})
        if not ok:
            (errors if severity == "error" else warnings).append(f"{cid}: {msg}")

    brief = load_json(work / "case_brief.json") or {}
    docs = load_json(work / "extracted" / "documents.json", default=[]) or []
    plan = load_json(work / "deck_plan.json")
    src_ids = {s["source_id"] for s in brief.get("sources", [])}

    # P01 structure --------------------------------------------------------
    p01 = []
    if not isinstance(plan, dict):
        p01.append("deck_plan.json missing")
        check("P01", False, "deck_plan.json present")
        return {"errors": errors, "warnings": warnings, "checks": checks, "ok": False,
                "stats": {}}
    for k in ("title", "slides", "limitations"):
        if k not in plan:
            p01.append(f"missing key {k}")
    if plan.get("case_id") and plan.get("case_id") != brief.get("case_id"):
        p01.append("case_id differs from case.json")
    if plan.get("mode", "new") not in ("new", "adapt"):
        p01.append("mode must be new|adapt")
    slides = plan.get("slides") or []
    if not slides:
        p01.append("no slides")
    seen_no = set()
    for i, s in enumerate(slides, 1):
        no = s.get("slide_no", i)
        if no in seen_no:
            p01.append(f"duplicate slide_no {no}")
        seen_no.add(no)
        if s.get("role") not in VALID_ROLES:
            p01.append(f"slide {no}: invalid role {s.get('role')!r}")
        if not normalize_space(s.get("title")):
            p01.append(f"slide {no}: title empty")
        if len(normalize_space(s.get("notes"))) < 5:
            p01.append(f"slide {no}: speaker notes missing/too short")
    roles = {s.get("role") for s in slides}
    if "title" not in roles:
        p01.append("no title slide (role=title)")
    has_content = any(s.get("role") in ("content", "agenda") for s in slides)
    if not has_content:
        p01.append("no content slide")
    if not plan.get("limitations"):
        p01.append("plan.limitations empty (state uncertainty/limits)")
    check("P01", not p01, f"plan structure: {len(slides)} slides, roles={sorted(roles)}"
          + (f"; issues={p01[:8]}" if p01 else ""))
    if not isinstance(plan, dict) or not slides:
        return {"errors": errors, "warnings": warnings, "checks": checks, "ok": False,
                "stats": {}}

    # P02 slide count ------------------------------------------------------
    p02 = []
    req = brief.get("slide_count")
    if req and len(slides) != req:
        p02.append(f"case.json requires {req} slides, plan has {len(slides)}")
    if plan.get("slide_count") and int(plan.get("slide_count")) != len(slides):
        p02.append(f"plan.slide_count={plan.get('slide_count')} != {len(slides)} slides")
    check("P02", not p02, f"slide count {len(slides)} (required={req})"
          + (f"; issues={p02}" if p02 else ""))

    # P03 duration ---------------------------------------------------------
    est = [time_estimate(s.get("notes", "")) for s in slides]
    total = round(sum(est), 2)
    dur = brief.get("duration_min")
    if dur:
        ok = total <= dur * 1.05 and total >= dur * 0.5
        check("P03", ok, f"speaking time estimate {total} min for {dur} min target "
                         f"(per slide: {est})")
        if plan.get("duration_min") and int(plan.get("duration_min")) != int(dur):
            check("P03b", False, f"plan.duration_min={plan.get('duration_min')} != case {dur}")
        else:
            check("P03b", True, "plan duration matches case")
    else:
        check("P03", True, f"speaking time estimate {total} min (no duration in case)")
        check("P03b", True, "no duration constraint")

    # P04 bullets ----------------------------------------------------------
    p04 = []
    for i, s in enumerate(slides, 1):
        role = s.get("role")
        bullets = list(s.get("bullets") or []) + list(s.get("left_bullets") or []) \
            + list(s.get("right_bullets") or [])
        if role in CONTENT_ROLES and not bullets and not s.get("subtitle"):
            p04.append(f"slide {s.get('slide_no', i)}: no bullets")
        if len(bullets) > 8:
            p04.append(f"slide {s.get('slide_no', i)}: {len(bullets)} bullets (>8)")
        elif len(bullets) > 6:
            warnings.append(f"slide {s.get('slide_no', i)}: {len(bullets)} bullets (>6, dense)")
        for b in bullets:
            if not normalize_space(b):
                p04.append(f"slide {s.get('slide_no', i)}: empty bullet")
            elif len(normalize_space(b)) > 300:
                p04.append(f"slide {s.get('slide_no', i)}: bullet too long (>300 chars)")
    check("P04", not p04, "bullets readable (<=8 per slide, <=300 chars)"
          + (f"; issues={p04[:6]}" if p04 else ""))

    # P05 evidence ---------------------------------------------------------
    p05, modes = [], {}
    content_slides = [s for s in slides if s.get("role") in CONTENT_ROLES]
    for s in content_slides:
        no = s.get("slide_no")
        evs = s.get("evidence") or []
        if not evs:
            p05.append(f"slide {no}: no evidence")
        for j, e in enumerate(evs, 1):
            eid = f"slide{no}.e{j}"
            sid = e.get("source_id")
            if sid not in src_ids:
                p05.append(f"{eid}: unknown source_id {sid!r}")
                continue
            if not normalize_space(e.get("supports") or e.get("paraphrase")):
                p05.append(f"{eid}: supports/paraphrase missing")
            mode, err = find_quote(docs, sid, e.get("quote"), e.get("locator"))
            if err:
                p05.append(f"{eid}: {err}")
            else:
                modes[eid] = mode
    check("P05", not p05, f"evidence on {len(content_slides)} content slides: "
          f"{len(modes)} quotes located (exact={sum(1 for m in modes.values() if m == 'exact')}, "
          f"normalized={sum(1 for m in modes.values() if m == 'loose')})"
          + (f"; issues={p05[:8]}" if p05 else ""))

    # P06 key numbers ------------------------------------------------------
    p06 = []
    for s in slides:
        nums = s.get("key_numbers") or []
        if not nums:
            continue
        quotes = " ".join(norm_loose(e.get("quote")) for e in s.get("evidence", []) or [])
        for n in nums:
            if norm_loose(n) not in quotes:
                p06.append(f"slide {s.get('slide_no')}: key number {n!r} not in linked quotes")
    check("P06", not p06, "key numbers appear in linked quotes"
          + (f"; issues={p06[:6]}" if p06 else ""))

    # P07 uncertainty rules -------------------------------------------------
    p07 = []
    if not plan.get("limitations"):
        p07.append("plan.limitations empty")
    limit_slide = any(s.get("role") in LIMIT_ROLES or LIMIT_TITLE_RE.search(
        str(s.get("title", ""))) for s in slides)
    if not limit_slide:
        p07.append("no limitations/uncertainty slide (role=limitations or title mentioning it)")
    for s in content_slides:
        u = normalize_space(s.get("uncertainty"))
        if not u:
            p07.append(f"slide {s.get('slide_no')}: uncertainty missing")
        elif len(u) < 4:
            p07.append(f"slide {s.get('slide_no')}: uncertainty too short")
    check("P07", not p07, "uncertainty rules: limitations list + limitations slide + "
          "per-content uncertainty" + (f"; issues={p07[:8]}" if p07 else ""))

    # P08 sources accounted -------------------------------------------------
    p08 = []
    used = {e.get("source_id") for s in slides for e in (s.get("evidence") or [])}
    not_used = {x.get("source_id"): x for x in (plan.get("sources_not_used") or [])
                if isinstance(x, dict)}
    for sid in sorted(src_ids):
        if sid in used:
            continue
        if sid in not_used:
            if len(normalize_space(not_used[sid].get("reason"))) < 5:
                p08.append(f"{sid}: sources_not_used needs a reason")
            continue
        p08.append(f"{sid}: material not cited and not in sources_not_used")
    check("P08", not p08, f"sources accounted: {len(used)} cited / {len(src_ids)} materials"
          + (f"; issues={p08[:8]}" if p08 else ""))

    # P09 layouts -----------------------------------------------------------
    names = layout_names(brief)
    p09 = []
    for s in slides:
        lay = s.get("layout", "")
        if not lay:
            if plan.get("mode", "new") == "new":
                p09.append(f"slide {s.get('slide_no')}: layout empty in new mode")
            continue
        if str(lay).startswith("starting:"):
            continue
        if names and match_layout(str(lay), names) not in names:
            p09.append(f"slide {s.get('slide_no')}: layout {lay!r} not in template")
    check("P09", not p09, f"layouts resolve against {len(names)} template layouts"
          + (f"; issues={p09[:6]}" if p09 else ""))

    stats = {"slides": len(slides), "content_slides": len(content_slides),
             "evidence_rows": sum(len(s.get("evidence") or []) for s in slides),
             "quote_modes": modes, "time_estimate_min": total,
             "time_per_slide": est, "roles": sorted(roles),
             "sources_used": sorted(str(x) for x in used if x)}
    return {"errors": errors, "warnings": warnings, "checks": checks, "ok": not errors,
            "stats": stats}


def deck_filename(work: Path) -> str:
    brief = load_json(work / "case_brief.json") or {}
    overrides = load_json(work / "contract_overrides.json", default={}) or {}
    hints = brief.get("output_contract_hints", {}) or {}
    for key in brief.get("output_contract_keys", []) or []:
        fname = overrides.get(key, "")
        if fname.lower().endswith(".pptx"):
            return fname
        hint = hints.get(key, "")
        if hint.lower().endswith(".pptx"):
            return hint
    return "presentation.pptx"


def validate_output(work: Path, output: Path) -> dict:
    work, output = Path(work), Path(output)
    errors: list[str] = []
    warnings: list[str] = []
    checks: list[dict] = []

    def check(cid: str, ok: bool, msg: str, severity: str = "error"):
        checks.append({"id": cid, "ok": bool(ok), "message": msg, "severity": severity})
        if not ok:
            (errors if severity == "error" else warnings).append(f"{cid}: {msg}")

    brief = load_json(work / "case_brief.json") or {}
    plan = load_json(work / "deck_plan.json") or {}
    build = load_json(work / "build_state.json", default={}) or {}
    slides = plan.get("slides", [])
    deck = output / build.get("deck_filename", deck_filename(work))

    # P10 deck ---------------------------------------------------------------
    p10 = []
    if not deck.is_file():
        p10.append(f"deck missing: {deck.name}")
    else:
        if not zipfile.is_zipfile(deck):
            p10.append("deck is not a valid pptx zip")
        try:
            from pptx import Presentation
            prs = Presentation(str(deck))
            dslides = list(prs.slides)
            if len(dslides) != len(slides):
                p10.append(f"deck has {len(dslides)} slides, plan has {len(slides)}")
            layout_by_master = {lay.name for m in prs.slide_masters for lay in m.slide_layouts}
            for i, s in enumerate(slides):
                if i >= len(dslides):
                    break
                ds = dslides[i]
                if ds.slide_layout.name not in layout_by_master:
                    p10.append(f"slide {i+1}: layout {ds.slide_layout.name!r} not in masters")
                texts = []
                notes_txt = ""
                has_footer = False
                for shp in ds.shapes:
                    if shp.has_text_frame:
                        texts.append(shp.text_frame.text)
                    if shp.name == "SourceFooter":
                        has_footer = True
                title = normalize_space(s.get("title"))
                joined = " ".join(normalize_space(t) for t in texts)
                if title and normalize_space(title) not in joined:
                    p10.append(f"slide {i+1}: title {title!r} not found in deck text")
                if ds.has_notes_slide:
                    notes_txt = normalize_space(ds.notes_slide.notes_text_frame.text)
                if len(notes_txt) < 5:
                    p10.append(f"slide {i+1}: notes empty in deck")
                elif normalize_space(s.get("notes"))[:60] not in notes_txt:
                    p10.append(f"slide {i+1}: deck notes differ from plan")
                if (s.get("evidence") or s.get("uncertainty")) and not has_footer:
                    p10.append(f"slide {i+1}: SourceFooter missing")
        except ImportError:
            warnings.append("P10: python-pptx not available for deck inspection")
            # fallback: count slide XML parts in zip
            try:
                with zipfile.ZipFile(deck) as z:
                    n = len([x for x in z.namelist()
                             if re.match(r"ppt/slides/slide\d+\.xml$", x)])
                if n != len(slides):
                    p10.append(f"deck has {n} slide parts, plan has {len(slides)}")
            except Exception as exc:  # noqa: BLE001
                p10.append(f"cannot inspect deck: {exc}")
        except Exception as exc:  # noqa: BLE001
            p10.append(f"deck inspection error: {exc}")
    check("P10", not p10, f"built deck {deck.name} matches plan (slides/titles/notes/footers)"
          + (f"; issues={p10[:8]}" if p10 else ""))

    # P11 render manifest ----------------------------------------------------
    rm = load_json(work / "render_manifest.json", default={}) or {}
    p11 = []
    status = rm.get("status", "")
    if not rm:
        p11.append("render_manifest.json missing")
    else:
        if status == "rendered":
            pdf = Path(rm.get("pdf", "")) if rm.get("pdf") else None
            if not pdf or not pdf.is_file() or pdf.stat().st_size == 0:
                p11.append("rendered but PDF missing/empty")
            pages = rm.get("pages")
            if pages is not None and pages != len(slides):
                p11.append(f"PDF pages {pages} != slides {len(slides)}")
            if rm.get("pngs") and len(rm.get("pngs")) != len(slides):
                p11.append(f"PNGs {len(rm.get('pngs'))} != slides {len(slides)}")
        elif status in ("partial", "unavailable"):
            warnings.append(f"P11: renderer status={status} ({rm.get('notes', '')[:120]}); "
                            "structural preview used")
            html_preview = rm.get("structural_preview", "")
            if not html_preview or not Path(html_preview).is_file():
                p11.append("no structural preview html for fallback")
        else:
            p11.append(f"unknown render status {status!r}")
    check("P11", not p11, f"render manifest: status={status or 'missing'}"
          + (f"; issues={p11[:6]}" if p11 else ""),
          severity="error" if p11 else "error")

    stats = {"deck": str(deck), "render_status": status,
             "renderer": rm.get("renderer", "")}
    return {"errors": errors, "warnings": warnings, "checks": checks, "ok": not errors,
            "stats": stats}


def validate_workspace(work: Path, output: Path | None = None) -> dict:
    res = validate_plan(work)
    checks = list(res["checks"])
    errors = list(res["errors"])
    warnings = list(res["warnings"])
    if output is not None:
        out_res = validate_output(work, output)
        checks += out_res["checks"]
        errors += out_res["errors"]
        warnings += out_res["warnings"]
        for k, v in out_res.get("stats", {}).items():
            res.setdefault("stats", {})[k] = v
    final = {"errors": errors, "warnings": warnings, "checks": checks, "ok": not errors,
             "stats": res.get("stats", {})}
    save_json(Path(work) / "validation_report.json", final)
    return final


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="")
    a = ap.parse_args()
    res = validate_workspace(Path(a.work), Path(a.output) if a.output else None)
    for c in res["checks"]:
        mark = "PASS" if c["ok"] else ("FAIL" if c["severity"] == "error" else "WARN")
        print(f"[{mark}] {c['id']}: {c['message']}")
    print("RESULT:", "PASS" if res["ok"] else "FAIL",
          f"({sum(1 for c in res['checks'] if c['ok'])}/{len(res['checks'])} checks, "
          f"{len(res['warnings'])} warnings)")
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
