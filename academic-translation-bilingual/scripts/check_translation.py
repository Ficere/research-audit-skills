#!/usr/bin/env python3
"""Deterministic translation checks: numbers, units, citations, terms, hedges/negation, language.

Usage: python3 check_translation.py --work /app/work

Reads source_segments.json, bilingual.json, glossary.json (+ glossary_input.json),
change_log.json; writes translation_checks.json.

Per segment (source sentence vs its translation):
  * numbers: every numeric token in the source must appear in the translation
    (normalised via scientific notation, thousands separators, 万/亿, thousand/million/billion,
    full-width digits) and vice versa; missing/added numbers are flagged.
  * units: canonical unit tokens (mg/L, %, °C, min, USD, 小时 ...) must be preserved.
  * citations: numeric [1,2]/[1–3] and author-year (Smith et al., 2019)/(Smith 等，2019) markers
    must be preserved on both sides.
  * glossary terms: if a locked source term appears, the locked target term must appear
    (term_exceptions with a reason are honoured).
  * hedges and negation: source hedge/negation present ⇒ translation must carry a hedge/negation
    marker (and vice versa); these are heuristic flags that must be fixed or explicitly
    acknowledged in change_log.acknowledged_flags (with reason + human confirmation).
  * language: translation must be in the expected target language (CJK for zh, Latin for en);
    references/formulas are exempt.
Flags are unacknowledged unless change_log.acknowledged_flags matches them with a reason.
Structural problems (missing translation, language mismatch, altered source_text) are
unacknowledgeable. Writes translation_checks.json and prints a summary.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from skillkit import norm_ws, now_iso, read_json, write_json  # noqa: E402

FULLWIDTH = str.maketrans("０１２３４５６７８９％．，－＋［］（）　", "0123456789%.,-+[]() ")
UNACKABLE = {"missing_translation", "language_mismatch", "source_mismatch"}
SKIP_TERM_KINDS = {"reference", "formula", "table"}
SKIP_LANG_KINDS = {"reference", "formula", "table"}

NUM_MASTER = re.compile(
    r"(?P<sci>\d+(?:\.\d+)?)\s*[×xX]\s*10\s*\^?\s*(?P<exp>[+\-]?\d+)"
    r"|(?P<thou>\d{1,3}(?:,\d{3})+(?:\.\d+)?)"
    r"|(?P<mag>\d+(?:\.\d+)?)\s*(?P<magunit>万|亿|thousand|million|billion)"
    r"|(?P<num>\d+(?:\.\d+)?)"
)
MAG = {"万": 1e4, "亿": 1e8, "thousand": 1e3, "million": 1e6, "billion": 1e9}

UNIT_ALIASES = {
    "h": ("h", "hr", "hrs", "hour", "hours", "小时"), "min": ("min", "mins", "minute", "minutes", "分钟"),
    "s": ("s", "sec", "secs", "second", "seconds", "秒"), "d": ("d", "day", "days", "天"),
    "yr": ("yr", "year", "years"),
    "%": ("%", "percent", "percentage", "百分比", "百分之"), "°C": ("°C", "℃", "degrees Celsius", "摄氏度"),
    "mg/L": ("mg/L", "mg L-1", "mg L−1", "mg·L-1", "mg·L−1", "mg l-1", "毫克/升"),
    "g/L": ("g/L", "g L-1", "g·L-1", "g L−1", "克/升"), "µg/L": ("µg/L", "μg/L", "ug/L", "µg L-1", "μg L-1"),
    "mg/g": ("mg/g", "mg g-1", "mg·g-1", "mg g−1", "mg·g−1", "毫克/克"),
    "µg/mL": ("µg/mL", "μg/mL", "ug/mL", "µg mL-1"), "mg/mL": ("mg/mL", "mg mL-1", "mg·mL-1"),
    "mL": ("mL", "ml", "毫升"), "µL": ("µL", "μL", "uL", "微升"), "L": ("L", "liter", "litre", "liters", "litres", "升"),
    "mM": ("mM", "mmol/L", "mmol L-1", "毫摩尔"), "µM": ("µM", "μM", "uM", "umol/L", "µmol/L", "μmol/L", "微摩尔"),
    "nM": ("nM", "nmol/L", "纳摩尔"), "M": ("M", "mol/L", "mol L-1", "mol·L-1", "mol L−1", "摩尔/升"),
    "mol": ("mol", "mole", "moles", "摩尔"), "mmol": ("mmol", "millimole", "millimoles"),
    "J": ("J", "joule", "joules", "焦耳"), "kJ": ("kJ", "千焦"), "K": ("K", "kelvin", "开尔文"),
    "Pa": ("Pa", "pascal", "帕"), "kPa": ("kPa", "千帕"), "MPa": ("MPa", "兆帕"),
    "W": ("W", "watt", "watts", "瓦"), "kW": ("kW", "千瓦"), "cm": ("cm", "厘米"), "mm": ("mm", "毫米"),
    "nm": ("nm", "纳米"), "µm": ("µm", "μm", "um"), "mL/min": ("mL/min", "mL min-1", "mL·min-1"),
    "rpm": ("rpm", "r min-1", "r·min-1", "转/分"), "Hz": ("Hz", "hertz"), "eV": ("eV", "电子伏"),
    "USD": ("USD", "US$", "dollar", "dollars", "美元"), "CNY": ("CNY", "RMB", "yuan", "人民币"),
}
_ALIAS_LIST = sorted(((a, c) for c, al in UNIT_ALIASES.items() for a in al), key=lambda x: -len(x[0]))
_UNIT_PAT = "|".join(re.escape(a) for a, _ in _ALIAS_LIST)
_UNIT_RE = re.compile(r"(?<![A-Za-zµμ°])(?:" + _UNIT_PAT + r")(?![A-Za-z])", re.I)

BRACKET_CITE_RE = re.compile(r"[\[［]\s*(\d+(?:\s*[-–—,，]\s*\d+)*)\s*[\]］]")
AUTHOR_YEAR_RE = re.compile(
    r"[（(]\s*([A-Z][A-Za-z\-']+(?:\s+[A-Z][A-Za-z\-']+)?)(?:\s*(?:et\s+al\.?|等|&|and|与))?\s*[,，]?\s*"
    r"((?:19|20)\d{2})[a-z]?\s*[)）]")

EN_HEDGE = re.compile(r"\b(?:may|might|could|suggests?|suggested|indicat(?:e|es|ed)|likely|possibly|probably|"
                      r"appear(?:s)?|seem(?:s)?|proposes?|proposed|hypothesi[sz]e|potentially|perhaps|"
                      r"approximately|roughly|tend(?:s)?\s+to)\b", re.I)
ZH_HEDGES = ("可能", "或许", "也许", "提示", "表明", "暗示", "似乎", "看似", "推测", "估计", "大约", "潜在",
             "有望", "倾向于", "大致")
EN_NEG = re.compile(r"\b(?:not|no|never|neither|nor|without|cannot|can't|unable|fails?\s+to|failed\s+to|"
                    r"lacks?|lacking|absent|none)\b", re.I)
ZH_NEGS = ("没有", "未", "无", "非", "并非", "不能", "无法", "未能", "并不", "尚未", "不是", "不再", "缺乏",
           "缺少", "从未", "还没", "尚无", "莫", "勿")


def normalize_text(t: str) -> str:
    return (t or "").translate(FULLWIDTH)


def is_cjk_char(ch: str) -> bool:
    return "\u4e00" <= ch <= "\u9fff"


def numeric_tokens(text: str):
    t = normalize_text(text)
    out = []
    for m in NUM_MASTER.finditer(t):
        try:
            if m.group("sci"):
                val = float(m.group("sci")) * (10.0 ** int(m.group("exp")))
                raw = m.group(0)
            elif m.group("thou"):
                val = float(m.group("thou").replace(",", ""))
                raw = m.group(0)
            elif m.group("mag"):
                val = float(m.group("mag")) * MAG[m.group("magunit")]
                raw = m.group(0)
            else:
                val = float(m.group("num"))
                raw = m.group(0)
        except Exception:
            continue
        out.append({"value": val, "raw": raw.strip(), "key": float(f"{val:.12g}")})
    return out


def match_values(src_vals, tgt_vals, tol=1e-9):
    """One-to-one value matching; returns (missing, added)."""
    used = [False] * len(tgt_vals)
    missing = []
    for s in src_vals:
        found = False
        for j, t in enumerate(tgt_vals):
            if used[j]:
                continue
            denom = max(abs(s), abs(t), 1.0)
            if abs(s - t) <= tol * denom:
                used[j] = True
                found = True
                break
        if not found:
            missing.append(s)
    added = [t for j, t in enumerate(tgt_vals) if not used[j]]
    return missing, added


def units_in(text: str):
    t = normalize_text(text)
    out = []
    for m in _UNIT_RE.finditer(t):
        alias = m.group(0)
        canon = None
        for a, c in _ALIAS_LIST:
            if a.lower() == alias.lower():
                canon = c
                break
        if canon:
            out.append(canon)
    return out


def bracket_cites(text: str):
    out = []
    for m in BRACKET_CITE_RE.finditer(normalize_text(text)):
        for part in re.split(r"[,，]", m.group(1)):
            part = part.strip()
            mm = re.match(r"(\d+)\s*[-–—]\s*(\d+)$", part)
            if mm:
                a, b = int(mm.group(1)), int(mm.group(2))
                if 0 < a <= b and b - a <= 50:
                    out.extend(range(a, b + 1))
                else:
                    out.extend([a, b])
            elif part.isdigit():
                out.append(int(part))
    return out


def author_year(text: str):
    out = []
    for m in AUTHOR_YEAR_RE.finditer(normalize_text(text)):
        out.append((m.group(1).split()[0].lower(), m.group(2)))
    return out


def hedges_in(text: str):
    t = text or ""
    found = []
    for m in EN_HEDGE.finditer(t):
        found.append(m.group(0).lower())
    for w in ZH_HEDGES:
        if w in t:
            found.append(w)
    return sorted(set(found))


def negs_in(text: str):
    t = text or ""
    found = []
    for m in EN_NEG.finditer(t):
        found.append(m.group(0).lower())
    for w in ZH_NEGS:
        if w in t:
            found.append(w)
    return sorted(set(found))


def load_glossary_entries(data):
    items = []
    if isinstance(data, list):
        items = data
    elif isinstance(data, dict):
        for k in ("terms", "glossary", "entries", "termbase"):
            if isinstance(data.get(k), list):
                items = data[k]
                break
    out = []
    for it in items:
        if not isinstance(it, dict):
            continue
        s = it.get("source_term") or it.get("source") or it.get("term") or it.get("src")
        t = it.get("target_term") or it.get("target") or it.get("translation") or it.get("tgt")
        if s and t:
            out.append({"source_term": norm_ws(str(s)), "target_term": norm_ws(str(t)),
                        "note": str(it.get("note") or ""), "source_ref": it.get("source_ref")})
    return out


def effective_glossary(work: Path):
    inp = (read_json(work / "glossary_input.json", default={}) or {}).get("entries", [])
    agent = load_glossary_entries(read_json(work / "glossary.json", default={}) or {})
    conflicts = []
    warnings = []
    eff = {}
    order = []
    for e in inp:
        key = e["source_term"].lower()
        eff[key] = {**e, "locked": True}
        if key not in order:
            order.append(key)
    for e in agent:
        key = e["source_term"].lower()
        if key in eff:
            if eff[key]["target_term"].lower() != e["target_term"].lower():
                conflicts.append({"source_term": eff[key]["source_term"],
                                  "input_target": eff[key]["target_term"], "agent_target": e["target_term"],
                                  "note": e.get("note", "")})
            elif e.get("note") and not eff[key].get("note"):
                eff[key]["note"] = e["note"]
            continue
        eff[key] = {**e, "locked": False}
        if key not in order:
            order.append(key)
    # same target term used for several source terms: ambiguity warning
    by_target = {}
    for k in order:
        by_target.setdefault(eff[k]["target_term"].lower(), []).append(eff[k]["source_term"])
    for tgt, srcs in by_target.items():
        if len(srcs) > 1:
            warnings.append(f"target term {tgt!r} is mapped from multiple source terms: {srcs}")
    return [eff[k] for k in order], conflicts, warnings


def term_present(text: str, term: str) -> bool:
    if not term:
        return False
    if any(is_cjk_char(c) for c in term):
        return term in (text or "")
    return term.lower() in (text or "").lower()


def match_ack(flag, acks):
    for a in acks or []:
        if not isinstance(a, dict):
            continue
        if a.get("flag_id") and a["flag_id"] == flag["id"]:
            return a
        same_seg = a.get("segment_id") in (None, flag["segment_id"])
        same_type = a.get("type") in (None, flag["type"])
        detail = str(a.get("detail") or "")
        detail_ok = (not detail) or detail.lower() in flag["detail"].lower() or flag["detail"].lower() in detail.lower()
        if same_seg and same_type and detail_ok and (a.get("segment_id") is not None or a.get("type") is not None):
            return a
    return None


def run_checks(work: Path) -> dict:
    src_doc = read_json(work / "source_segments.json", default=None)
    if not src_doc:
        return {"ok": False, "error": "source_segments.json missing", "flags": [], "counts": {}}
    bilingual = read_json(work / "bilingual.json", default=None)
    change_log = read_json(work / "change_log.json", default={}) or {}
    glossary, conflicts, warnings = effective_glossary(work)
    target_lang = None
    if isinstance(bilingual, dict):
        target_lang = bilingual.get("target_language")
    target_lang = (target_lang or src_doc.get("target_language_hint") or "zh").lower()[:2]
    if target_lang not in ("zh", "en"):
        target_lang = "zh"

    src_segments = src_doc.get("segments", [])
    src_by_id = {s["segment_id"]: s for s in src_segments}
    translations = {}
    omissions = []
    term_exceptions = set()
    extra_ids = []
    source_mismatch = []
    if isinstance(bilingual, dict):
        for s in bilingual.get("segments", []) or []:
            if not isinstance(s, dict) or not s.get("segment_id"):
                continue
            sid = s["segment_id"]
            if sid not in src_by_id and sid not in ("", None):
                extra_ids.append(sid)
            translations[sid] = s.get("translation") or ""
            st = s.get("source_text")
            if st is not None and sid in src_by_id and norm_ws(st) != norm_ws(src_by_id[sid]["text"]):
                source_mismatch.append(sid)
        for o in bilingual.get("omissions", []) or []:
            if isinstance(o, dict) and o.get("segment_id"):
                omissions.append(o)
        for te in bilingual.get("term_exceptions", []) or []:
            if isinstance(te, dict) and te.get("segment_id") and te.get("source_term"):
                term_exceptions.add((te["segment_id"], str(te["source_term"]).lower()))
    omission_ids = {o["segment_id"] for o in omissions}

    flags = []

    def add_flag(sid, ftype, detail, src_value=None, tgt_value=None):
        flags.append({"id": f"F{len(flags) + 1}", "segment_id": sid, "type": ftype, "detail": detail,
                      "source_value": src_value, "target_value": tgt_value})

    term_usage = {g["source_term"]: {"source_term": g["source_term"], "target_term": g["target_term"],
                                     "locked": g.get("locked", False), "segments": [], "missing_segments": [],
                                     "exceptions": []} for g in glossary}
    per_segment = []
    n_translated = 0
    omitted_list = []
    for seg in src_segments:
        sid = seg["segment_id"]
        src_text = seg["text"]
        kind = seg.get("kind", "paragraph")
        trans = translations.get(sid)
        if trans is None or not str(trans).strip():
            if sid in omission_ids:
                o = next(x for x in omissions if x["segment_id"] == sid)
                reason = str(o.get("reason") or "")
                if len(norm_ws(reason)) < 8:
                    add_flag(sid, "missing_translation", "omission declared without a sufficient reason")
                else:
                    omitted_list.append({"segment_id": sid, "reason": reason})
                continue
            add_flag(sid, "missing_translation", f"segment {sid} has no translation and is not declared in omissions")
            continue
        trans = str(trans)
        n_translated += 1
        seg_flags_before = len(flags)
        # --- source tampering ---
        if sid in source_mismatch:
            add_flag(sid, "source_mismatch", "bilingual.json source_text differs from the extracted source segment")
        # --- language ---
        if kind not in SKIP_LANG_KINDS:
            cjk = sum(1 for ch in trans if is_cjk_char(ch))
            letters = len(re.findall(r"[A-Za-z]", trans))
            if target_lang == "zh":
                if cjk < 2 or cjk * 5 < letters:
                    add_flag(sid, "language_mismatch",
                             f"target language is zh but translation has cjk={cjk}, latin_letters={letters}")
            else:
                if letters < 2 or cjk > max(2, letters // 5):
                    add_flag(sid, "language_mismatch",
                             f"target language is en but translation has cjk={cjk}, latin_letters={letters}")
        # --- numbers ---
        src_nums = numeric_tokens(src_text)
        tgt_nums = numeric_tokens(trans)
        missing, added = match_values([n["value"] for n in src_nums], [n["value"] for n in tgt_nums])
        for m in missing:
            add_flag(sid, "number_missing", f"number {m:g} from source not found in translation",
                     src_value=m, tgt_value=None)
        for a in added:
            add_flag(sid, "number_added", f"number {a:g} in translation is not in source",
                     src_value=None, tgt_value=a)
        # --- units (exact canonical multiset) ---
        src_units = units_in(src_text)
        tgt_units = units_in(trans)
        remaining = list(tgt_units)
        missing_units = []
        for u in src_units:
            if u in remaining:
                remaining.remove(u)
            else:
                missing_units.append(u)
        for u in missing_units:
            add_flag(sid, "unit_missing", f"unit {u!r} from source not found in translation", src_value=u)
        for u in remaining:
            add_flag(sid, "unit_added", f"unit {u!r} in translation is not in source", tgt_value=u)
        # --- citations ---
        src_b = bracket_cites(src_text)
        tgt_b = bracket_cites(trans)
        for c in sorted(set(src_b) - set(tgt_b)):
            add_flag(sid, "citation_missing", f"numeric citation [{c}] from source missing in translation", src_value=c)
        for c in sorted(set(tgt_b) - set(src_b)):
            add_flag(sid, "citation_added", f"numeric citation [{c}] in translation not in source", tgt_value=c)
        src_ay = author_year(src_text)
        tgt_ay = author_year(trans)
        for c in [x for x in src_ay if x not in tgt_ay]:
            add_flag(sid, "citation_missing", f"author-year citation {c[0]} {c[1]} from source missing in translation",
                     src_value=f"{c[0]} {c[1]}")
        for c in [x for x in tgt_ay if x not in src_ay]:
            add_flag(sid, "citation_added", f"author-year citation {c[0]} {c[1]} in translation not in source",
                     tgt_value=f"{c[0]} {c[1]}")
        # --- glossary terms ---
        if kind not in SKIP_TERM_KINDS:
            for g in glossary:
                st, tt = g["source_term"], g["target_term"]
                if not term_present(src_text, st):
                    continue
                entry = term_usage[st]
                entry["segments"].append(sid)
                if not term_present(trans, tt):
                    if (sid, st.lower()) in term_exceptions:
                        entry["exceptions"].append(sid)
                    else:
                        entry["missing_segments"].append(sid)
                        add_flag(sid, "term_missing", f"term {st!r} present in source but target {tt!r} missing",
                                 src_value=st, tgt_value=tt)
        # --- hedge / negation (not for references / formulas / tables) ---
        if kind not in ("reference", "formula", "table"):
            sh, th = hedges_in(src_text), hedges_in(trans)
            if sh and not th:
                add_flag(sid, "hedge_missing", f"source hedge {sh} but translation has no hedge marker", src_value=sh)
            elif th and not sh:
                add_flag(sid, "hedge_added", f"translation hedge {th} but source has no hedge marker", tgt_value=th)
            sn, tn = negs_in(src_text), negs_in(trans)
            if sn and not tn:
                add_flag(sid, "negation_missing", f"source negation {sn} but translation has no negation marker", src_value=sn)
            elif tn and not sn:
                add_flag(sid, "negation_added", f"translation negation {tn} but source has no negation marker", tgt_value=tn)
        per_segment.append({
            "segment_id": sid, "kind": kind, "section": seg.get("section", ""),
            "source_chars": len(src_text), "translation_chars": len(trans),
            "source_numbers": [n["raw"] for n in src_nums], "target_numbers": [n["raw"] for n in tgt_nums],
            "source_units": src_units, "target_units": tgt_units,
            "flag_ids": [f["id"] for f in flags[seg_flags_before:]],
        })

    # structural / source tampering flags for segments absent from bilingual
    for sid in extra_ids:
        add_flag(sid, "unknown_segment", f"bilingual.json segment {sid} is not in the source segment list")

    # acknowledgement
    acks = change_log.get("acknowledged_flags") or []
    unack, acked = [], []
    for f in flags:
        if f["type"] in UNACKABLE:
            unack.append(f)
            continue
        a = match_ack(f, acks)
        if a is None:
            unack.append(f)
        else:
            reason = str(a.get("reason") or "").strip()
            if len(norm_ws(reason)) < 8:
                f = dict(f)
                f["detail"] = f["detail"] + " [acknowledgement rejected: reason too short]"
                unack.append(f)
            else:
                f = dict(f)
                f["acknowledged"] = {"reason": reason, "human_confirmation": a.get("human_confirmation"),
                                     "note": a.get("note", "")}
                acked.append(f)

    by_type = {}
    for f in flags:
        by_type[f["type"]] = by_type.get(f["type"], 0) + 1
    missing_term_flags = [f for f in flags if f["type"] == "term_missing"]
    return {
        "case_id": src_doc.get("case_id"),
        "generated_at": now_iso(),
        "source_language": src_doc.get("language"),
        "target_language": target_lang,
        "ok": not [f for f in unack],
        "counts": {
            "segments_source": len(src_segments), "translated": n_translated, "omitted": len(omitted_list),
            "flags_total": len(flags), "flags_unacknowledged": len(unack), "flags_acknowledged": len(acked),
            "by_type": by_type, "term_missing": len(missing_term_flags),
        },
        "flags": flags,
        "unacknowledged_flags": unack,
        "acknowledged_flags": acked,
        "per_segment": per_segment,
        "omissions": omitted_list,
        "term_usage": list(term_usage.values()),
        "glossary_effective": glossary,
        "glossary_conflicts": conflicts,
        "extra_segment_ids": extra_ids,
        "warnings": warnings,
        "note": "flags are heuristic checks; unacknowledged flags block validation; acknowledged flags need a "
                "reason and should appear with a human confirmation in change_log.json",
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    work = Path(args.work)
    res = run_checks(work)
    write_json(work / "translation_checks.json", res)
    c = res.get("counts", {})
    print(f"TARGET_LANGUAGE: {res.get('target_language')} | SEGMENTS: {c.get('segments_source')} | "
          f"TRANSLATED: {c.get('translated')} | OMITTED: {c.get('omitted')}")
    print(f"FLAGS: total={c.get('flags_total')} unacknowledged={c.get('flags_unacknowledged')} "
          f"acknowledged={c.get('flags_acknowledged')} by_type={c.get('by_type')}")
    for f in res.get("unacknowledged_flags", [])[:40]:
        print(f"  UNACK {f['id']} [{f['segment_id']}] {f['type']}: {f['detail']}")
    if res.get("glossary_conflicts"):
        for cf in res["glossary_conflicts"][:10]:
            print(f"CONFLICT: {cf}")
    for te in res.get("term_usage", []):
        if te["segments"]:
            print(f"  TERM {te['source_term']!r} -> {te['target_term']!r}: used in {len(te['segments'])} segments, "
                  f"missing in {te['missing_segments']}, exceptions {te['exceptions']}")
    print(f"RESULT: {'PASS' if res.get('ok') else 'FAIL'} ({c.get('flags_unacknowledged', 0)} unacknowledged flags)")
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
