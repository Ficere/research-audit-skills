#!/usr/bin/env python3
"""screen_rank.py -- validate per-record judgments, score, merge versions, rank.

The agent writes work/judgments.jsonl (one object per record). This script
* deterministically scores every record from the agent's structured judgments,
* merges duplicate exports / preprint-published versions / same-study reports,
* escalates conflicting supplied annotations to human review,
* ranks with an explicit, reproducible tie-breaker,
* and records omissions / uncertainty.

Usage:
    python3 screen_rank.py --work /app/work

Exit code 0 = valid; 2 = validation errors (see work/validation_report.json).
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import litlib as L  # noqa: E402

DECISIONS = ("include", "maybe", "exclude")
TIERS = ("core", "method", "background", "none")
DECISION_ORDER = {"include": 0, "maybe": 1, "exclude": 2}
TIER_ORDER = {"core": 0, "method": 1, "background": 2, "none": 3}

REASON_CODES = {
    "off_topic", "wrong_population", "wrong_object", "wrong_method", "wrong_study_design",
    "wrong_outcome", "out_of_time_range", "wrong_language", "not_peer_reviewed",
    "duplicate_version", "no_abstract_unverifiable", "not_primary_study", "other",
    "direct_evidence", "method_reference", "background", "key_paper",
    "no_keyword_title_match", "abstract_missing", "metadata_incomplete",
    "conflicting_annotations", "ambiguous_scope", "borderline_population",
    "borderline_method", "synthetic_fixture", "duplicate_suspected",
}

PREPRINT_TYPES = {"preprint", "posted-content", "working-paper", "manuscript", "arxiv", "preprint-article"}
PUBLISHED_TYPES = {"journal-article", "article", "journal", "review", "conference-paper", "proceedings-article", "book-chapter", "published", "peer-reviewed"}

FIELDS_NUM = {
    "directness": (0, 3, True),
    "object_match": (0, 2, True),
    "method_fit": (0, 2, True),
    "evidence_strength": (0, 2, True),
    "recency_fit": (0, 1, True),
    "confidence": (0.0, 1.0, True),
}


def score_of(j):
    def f(k):
        v = j.get(k)
        if v is None:
            return 0.0
        return float(v)
    return round(
        14.0 * f("directness")
        + 10.0 * f("object_match")
        + 8.0 * f("method_fit")
        + 6.0 * f("evidence_strength")
        + 5.0 * f("recency_fit")
        + 5.0 * f("confidence"),
        2,
    )


def _build_searchable(records, source_text):
    block_text = {b["block_id"]: b["text"] for b in source_text.get("blocks", [])}
    links = source_text.get("record_links", {})
    searchable = {}
    locators = {}
    for r in records:
        rid = r["record_id"]
        parts = [r.get("text", "")]
        loc = {}
        for link in links.get(rid, []):
            for bid in link.get("block_ids", []):
                txt = block_text.get(bid, "")
                if txt:
                    parts.append(txt)
                    loc.setdefault(bid, txt)
        searchable[rid] = "\n".join(parts)
        locators[rid] = loc
    return searchable, locators


def _norm_label(s):
    s = L.norm_text(s).lower()
    mapping = {
        "include": "include", "included": "include", "keep": "include", "retain": "include", "relevant": "include", "yes": "include", "true": "include", "1": "include", "核心": "include", "保留": "include", "纳入": "include", "direct": "include",
        "exclude": "exclude", "excluded": "exclude", "reject": "exclude", "irrelevant": "exclude", "no": "exclude", "false": "exclude", "0": "exclude", "排除": "exclude", "不相关": "exclude",
        "maybe": "maybe", "uncertain": "maybe", "unsure": "maybe", "borderline": "maybe", "待定": "maybe", "待确认": "maybe", "review": "maybe", "manual": "maybe",
    }
    return mapping.get(s, s)


def detect_conflicting_opinions(r):
    ops = r.get("opinions") or []
    labels = [(_norm_label(o.get("label", "")), o) for o in ops]
    labels = [(lab, o) for lab, o in labels if lab in ("include", "maybe", "exclude")]
    if len(labels) >= 2 and len({lab for lab, _ in labels}) > 1:
        return True, ops
    return False, ops


def _similar_title(a, b):
    na, nb = L.norm_key(a), L.norm_key(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    sa = {na[i:i + 4] for i in range(max(0, len(na) - 3))}
    sb = {nb[i:i + 4] for i in range(max(0, len(nb) - 3))}
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def compute_merge_groups(records, judgments):
    parent = {r["record_id"]: r["record_id"] for r in records}
    reason = {}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b, why):
        ra, rb = find(a), find(b)
        if ra == rb:
            return
        parent[rb] = ra
        reason.setdefault(ra, []).append(why)

    by = defaultdict(list)
    for r in records:
        rid = r["record_id"]
        if r.get("doi"):
            by["doi:" + r["doi"].lower()].append(rid)
        for k in ("arxiv", "pmid", "pmcid"):
            v = (r.get("ids") or {}).get(k)
            if v:
                by[f"{k}:{v.lower()}"].append(rid)
        nt = L.norm_title(r.get("title", ""))
        if len(nt) >= 10:
            by["title:" + nt].append(rid)
    ambiguities = []
    for key, ids in by.items():
        ids = sorted(set(ids))
        if len(ids) < 2:
            continue
        if key.startswith("title:"):
            # merge same title only when author or year is compatible
            for i in range(len(ids)):
                for j in range(i + 1, len(ids)):
                    a = next(r for r in records if r["record_id"] == ids[i])
                    b = next(r for r in records if r["record_id"] == ids[j])
                    fa, fb = L.norm_key(a.get("first_author", "")), L.norm_key(b.get("first_author", ""))
                    ya, yb = a.get("year"), b.get("year")
                    same_auth = fa and fb and (fa == fb or fa in fb or fb in fa)
                    same_year = ya and yb and abs(int(ya) - int(yb)) <= 1
                    if same_auth or same_year or not fa or not fb:
                        union(ids[i], ids[j], "same normalised title + compatible author/year")
                    else:
                        ambiguities.append({
                            "type": "same_title_different_author",
                            "record_ids": [ids[i], ids[j]],
                            "detail": f"identical title but first authors differ ({a.get('first_author')} vs {b.get('first_author')}); not merged, needs human check",
                        })
        else:
            for other in ids[1:]:
                union(ids[0], other, key.split(":")[0] + " match")

    # agent hints: version_of / duplicate_of
    jm = {j["record_id"]: j for j in judgments}
    for rid, j in jm.items():
        if rid not in parent:
            continue
        for hint_key in ("duplicate_of", "version_of"):
            target = (j.get(hint_key) or "").strip()
            if not target or target == rid:
                continue
            if target not in parent:
                ambiguities.append({"type": "hint_unknown_target", "record_ids": [rid, target], "detail": f"{hint_key} points to unknown record id"})
                continue
            a = next(r for r in records if r["record_id"] == rid)
            b = next(r for r in records if r["record_id"] == target)
            sim = _similar_title(a.get("title", ""), b.get("title", ""))
            shared_id = bool(set((a.get("ids") or {}).items()) & set((b.get("ids") or {}).items()))
            if sim >= 0.55 or shared_id:
                union(rid, target, "agent hint: " + hint_key)
            else:
                ambiguities.append({
                    "type": "hint_rejected_low_similarity",
                    "record_ids": [rid, target],
                    "detail": f"{hint_key} hint rejected: title similarity {sim:.2f} and no shared identifier; not merged",
                })

    groups = defaultdict(list)
    for rid in parent:
        groups[find(rid)].append(rid)

    def completeness(r):
        return sum(1 for k in ("title", "abstract", "authors", "year", "venue", "doi", "url") if r.get(k))

    def publish_rank(r):
        t = (r.get("publication_type") or "").lower()
        if t in PUBLISHED_TYPES:
            return 2
        if t in PREPRINT_TYPES:
            return 1
        return 1

    merged = []
    for gi, (root, ids) in enumerate(sorted(groups.items(), key=lambda kv: min(kv[1])), 1):
        members = [next(r for r in records if r["record_id"] == rid) for rid in ids]
        members.sort(key=lambda r: (
            -publish_rank(r),
            -completeness(r),
            10**9 if r.get("source_rank") is None else r["source_rank"],
            r["record_id"],
        ))
        canonical = members[0]
        if len(members) > 1:
            roles = []
            for m in members[1:]:
                same_title = L.norm_key(m.get("title", "")) == L.norm_key(canonical.get("title", ""))
                same_type = (m.get("publication_type") or "") == (canonical.get("publication_type") or "")
                if same_title and (same_type or (not m.get("publication_type") and not canonical.get("publication_type"))):
                    role = "duplicate_export"
                elif (m.get("publication_type") in PREPRINT_TYPES) or (canonical.get("publication_type") in PREPRINT_TYPES):
                    role = "preprint_version"
                else:
                    role = "alternate_version"
                roles.append((m, role))
            merged.append({
                "group_id": f"G{gi:03d}",
                "canonical_record_id": canonical["record_id"],
                "member_record_ids": [m["record_id"] for m in members],
                "canonical": {"title": canonical.get("title"), "year": canonical.get("year"), "publication_type": canonical.get("publication_type"), "doi": canonical.get("doi")},
                "members": [{"record_id": canonical["record_id"], "role": "primary", "title": canonical.get("title"), "type": canonical.get("publication_type"), "year": canonical.get("year")}]
                + [{"record_id": m["record_id"], "role": role, "title": m.get("title"), "type": m.get("publication_type"), "year": m.get("year")} for m, role in roles],
                "merge_basis": "metadata identifiers + title/author/year rule" + ("; agent hint" if any("agent" in x for x in reason.get(root, [])) else ""),
            })
        else:
            merged.append({
                "group_id": f"G{gi:03d}",
                "canonical_record_id": canonical["record_id"],
                "member_record_ids": [canonical["record_id"]],
                "canonical": {"title": canonical.get("title"), "year": canonical.get("year"), "publication_type": canonical.get("publication_type"), "doi": canonical.get("doi")},
                "members": [{"record_id": canonical["record_id"], "role": "primary", "title": canonical.get("title"), "type": canonical.get("publication_type"), "year": canonical.get("year")}],
                "merge_basis": "singleton",
            })
    return merged, ambiguities


def _validate(records, judgments, searchable, locators, criteria):
    errors = []
    warnings = []
    rmap = {r["record_id"]: r for r in records}
    jm = {}
    for i, j in enumerate(judgments, 1):
        rid = j.get("record_id", "")
        if not rid:
            errors.append(f"judgments line {i}: missing record_id")
            continue
        if rid not in rmap:
            errors.append(f"judgments line {i}: unknown record_id '{rid}'")
            continue
        if rid in jm:
            errors.append(f"judgments line {i}: duplicate judgment for '{rid}'")
            continue
        jm[rid] = j
    missing = [r["record_id"] for r in records if r["record_id"] not in jm]
    if missing:
        errors.append(f"missing judgments for {len(missing)} record(s): {', '.join(missing[:20])}")

    allowed_labels = []
    for k, v in (criteria or {}).items():
        if isinstance(v, dict):
            for kk in ("labels", "label_vocabulary", "allowed_labels", "categories", "decisions"):
                if isinstance(v.get(kk), list):
                    allowed_labels = [str(x) for x in v[kk]]
        if isinstance(v, list) and any(x in k.lower() for x in ("label", "decision", "taxonomy")):
            allowed_labels = [str(x) for x in v]

    normalized = {}
    for rid, j in jm.items():
        r = rmap[rid]
        dec = L.as_text(j.get("decision")).strip().lower()
        if dec not in DECISIONS:
            errors.append(f"{rid}: decision must be one of {DECISIONS}, got '{dec}'")
            continue
        tier = L.as_text(j.get("tier")).strip().lower() or "none"
        if tier not in TIERS:
            errors.append(f"{rid}: tier must be one of {TIERS}, got '{tier}'")
            continue
        if dec == "include" and tier == "none":
            errors.append(f"{rid}: include requires tier core/method/background")
        if dec in ("maybe", "exclude") and tier not in ("none",):
            errors.append(f"{rid}: {dec} records must use tier 'none'")
        if dec != "include":
            tier = "none"

        for f, (lo, hi, req) in FIELDS_NUM.items():
            v = j.get(f)
            if v is None:
                if dec in ("include", "maybe"):
                    errors.append(f"{rid}: '{f}' is required for {dec} records")
                else:
                    j[f] = 0
                continue
            try:
                fv = float(v)
            except Exception:
                errors.append(f"{rid}: '{f}' must be numeric, got {v!r}")
                continue
            if fv < lo or fv > hi:
                errors.append(f"{rid}: '{f}'={fv} outside [{lo},{hi}]")
            if f == "confidence" and not (0 <= fv <= 1):
                errors.append(f"{rid}: confidence outside [0,1]")

        reason = L.as_text(j.get("reason")).strip()
        if len(reason) < 8:
            errors.append(f"{rid}: reason must be a concrete sentence (>=8 chars)")
        if reason.upper().startswith("DRAFT"):
            errors.append(f"{rid}: reason is still the unreviewed draft placeholder")

        label = L.as_text(j.get("label")).strip()
        if allowed_labels and label and label not in allowed_labels:
            errors.append(f"{rid}: label '{label}' not in supplied vocabulary {allowed_labels}")
        if not label:
            j["label"] = {"core": "include/core", "method": "include/method", "background": "include/background", "none": dec}.get(tier, dec)

        codes = j.get("reason_codes") or []
        if not isinstance(codes, list):
            errors.append(f"{rid}: reason_codes must be a list")
            codes = []
        bad_codes = [c for c in codes if c not in REASON_CODES]
        if bad_codes:
            errors.append(f"{rid}: unknown reason_codes {bad_codes}; allowed: {sorted(REASON_CODES)}")

        # evidence quotes
        quotes = j.get("evidence_quotes") or []
        if isinstance(quotes, str):
            quotes = [quotes]
        ev = []
        text = searchable.get(rid, "")
        loc = locators.get(rid, {})
        for q in quotes:
            if isinstance(q, dict):
                qt = L.as_text(q.get("quote", ""))
                locator = L.as_text(q.get("locator", ""))
            else:
                qt = L.as_text(q)
                locator = ""
            if not qt.strip():
                continue
            found = L.quote_in_text(qt, text)
            # try to pin an actual block locator
            matched_loc = locator
            if found["found"] and not matched_loc:
                for bid, btxt in loc.items():
                    if L.quote_in_text(qt, btxt)["found"]:
                        matched_loc = bid
                        break
                if not matched_loc:
                    matched_loc = "title/abstract"
            if locator and locator.startswith("block:") and locator[6:] in loc:
                pass
            ev.append({"quote": qt, "found": found["found"], "match_mode": found["mode"], "locator": matched_loc})
            if not found["found"]:
                errors.append(f"{rid}: evidence quote not found verbatim in record/source text: '{L.truncate(qt, 80)}'")
        if dec == "include" and not ev:
            errors.append(f"{rid}: include requires at least one verbatim evidence quote")
        if dec == "maybe" and not ev and "abstract_missing" not in codes and not L.as_text(j.get("notes")).strip() and not r.get("abstract"):
            errors.append(f"{rid}: maybe with no abstract must carry reason_codes ['abstract_missing'] or an explicit note")
        j["_evidence"] = ev

        # hints refer to existing records
        for hk in ("version_of", "duplicate_of"):
            target = L.as_text(j.get(hk)).strip()
            if target and target not in rmap:
                errors.append(f"{rid}: {hk} points to unknown record '{target}'")
            if target == rid:
                errors.append(f"{rid}: {hk} cannot point to itself")

        # conflicting supplied opinions -> escalate
        conflict, ops = detect_conflicting_opinions(r)
        if conflict:
            if dec != "maybe" and not L.as_text(j.get("override_reason")).strip():
                errors.append(f"{rid}: supplied opinions conflict ({[o.get('label') for o in ops]}); use decision 'maybe' + needs_human_review, or give override_reason with evidence")
            if not j.get("needs_human_review") and not L.as_text(j.get("override_reason")).strip():
                errors.append(f"{rid}: conflicting opinions must set needs_human_review=true (or provide override_reason)")
        if j.get("needs_human_review") and dec == "include" and not L.as_text(j.get("override_reason")).strip():
            warnings.append(f"{rid}: included with needs_human_review=true and no override_reason")

        if r.get("flags") and not any("fixture" in f or "synthetic" in f for f in r["flags"]):
            warnings.append(f"{rid}: input flags present: {r['flags']}")

        j["_score"] = score_of(j)
        normalized[rid] = j

    return normalized, errors, warnings


def build(work, k_override=None):
    work = Path(work)
    records = L.read_json(work / "records.json")
    judgments = L.read_jsonl(work / "judgments.jsonl")
    criteria = L.read_json(work / "criteria.json") if (work / "criteria.json").exists() else {}
    model = L.read_json(work / "input_model.json") if (work / "input_model.json").exists() else {}
    source_text = L.read_json(work / "source_text.json") if (work / "source_text.json").exists() else {"blocks": [], "record_links": {}}
    searchable, locators = _build_searchable(records, source_text)
    jm, errors, warnings = _validate(records, judgments, searchable, locators, criteria)
    if errors:
        return {"ok": False, "stage": "validation", "errors": errors, "warnings": warnings}

    rmap = {r["record_id"]: r for r in records}
    groups, ambiguities = compute_merge_groups(records, [jm[r["record_id"]] for r in records if r["record_id"] in jm])

    # group decisions / scores
    group_of = {}
    for g in groups:
        for rid in g["member_record_ids"]:
            group_of[rid] = g["group_id"]
    gdec = {}
    for g in groups:
        members = [jm[rid] for rid in g["member_record_ids"] if rid in jm]
        best = min(members, key=lambda j: (DECISION_ORDER[j["decision"]], -j["_score"], TIER_ORDER[j["tier"]], -float(j.get("confidence") or 0)))
        gdec[g["group_id"]] = {
            "decision": best["decision"],
            "tier": best["tier"],
            "score": max((float(m["_score"]) for m in members if m["decision"] == best["decision"]), default=float(best["_score"])),
            "confidence": max((float(m.get("confidence") or 0) for m in members if m["decision"] == best["decision"]), default=0.0),
            "evidence_strength": max((float(m.get("evidence_strength") or 0) for m in members if m["decision"] == best["decision"]), default=0.0),
        }

    ranked_groups = sorted(groups, key=lambda g: (
        DECISION_ORDER[gdec[g["group_id"]]["decision"]],
        -gdec[g["group_id"]]["score"],
        TIER_ORDER[gdec[g["group_id"]]["tier"]],
        -gdec[g["group_id"]]["confidence"],
        -(int(rmap[g["canonical_record_id"]].get("year") or 0)),
        (10**9 if rmap[g["canonical_record_id"]].get("source_rank") is None else rmap[g["canonical_record_id"]]["source_rank"]),
        g["canonical_record_id"],
    ))
    for i, g in enumerate(ranked_groups, 1):
        g["rank_all"] = i
        g["group_decision"] = gdec[g["group_id"]]["decision"]
        g["group_tier"] = gdec[g["group_id"]]["tier"]
        g["group_score"] = round(gdec[g["group_id"]]["score"], 2)
        g["group_confidence"] = gdec[g["group_id"]]["confidence"]

    inc_groups = [g for g in ranked_groups if g["group_decision"] == "include"]
    for i, g in enumerate(inc_groups, 1):
        g["rank_included"] = i

    # k
    k = k_override
    if not k:
        raw_k = _find_k(model)
        k = int(raw_k) if raw_k else min(10, len(inc_groups))
    k = max(0, min(int(k), len(inc_groups)))
    top_k = [{"rank": g["rank_included"], "canonical_record_id": g["canonical_record_id"], "group_id": g["group_id"], "score": g["group_score"], "tier": g["group_tier"], "member_record_ids": g["member_record_ids"]} for g in ranked_groups[:0]] + [
        {"rank": g["rank_included"], "canonical_record_id": g["canonical_record_id"], "group_id": g["group_id"], "score": g["group_score"], "tier": g["group_tier"], "member_record_ids": g["member_record_ids"]} for g in inc_groups[:k]
    ]

    # conflicts
    conflicts = []
    for r in records:
        conflict, ops = detect_conflicting_opinions(r)
        j = jm.get(r["record_id"], {})
        if conflict or j.get("needs_human_review"):
            conflicts.append({
                "record_id": r["record_id"],
                "title": r.get("title", ""),
                "container": r.get("container_id", ""),
                "flags": r.get("flags", []),
                "supplied_opinions": [{"reviewer": o.get("reviewer"), "label": o.get("label"), "note": o.get("note")} for o in ops],
                "conflict_detected": conflict,
                "agent_decision": j.get("decision", ""),
                "agent_reason": j.get("reason", ""),
                "needs_human_review": bool(j.get("needs_human_review")),
                "override_reason": j.get("override_reason", ""),
                "queue": "human_review" if (conflict and j.get("decision") != "exclude") or j.get("needs_human_review") else "resolved_by_agent",
            })

    # screening rows
    screening_records = []
    for r in records:
        j = jm[r["record_id"]]
        g = next(x for x in groups if r["record_id"] in x["member_record_ids"])
        screening_records.append({
            "record_id": r["record_id"],
            "title": r.get("title", ""),
            "year": r.get("year"),
            "publication_type": r.get("publication_type", ""),
            "doi": r.get("doi", ""),
            "container": r.get("container_id", ""),
            "container_query": r.get("container_query", ""),
            "decision": j["decision"],
            "tier": j["tier"],
            "label": j.get("label", ""),
            "score": j["_score"],
            "confidence": j.get("confidence", 0),
            "components": {k: j.get(k) for k in FIELDS_NUM},
            "reason": j.get("reason", ""),
            "criteria_hits": j.get("criteria_hits", []),
            "reason_codes": j.get("reason_codes", []),
            "evidence_quotes": j.get("_evidence", []),
            "needs_human_review": bool(j.get("needs_human_review")),
            "flags": r.get("flags", []),
            "merge_group": g["group_id"],
            "canonical_record_id": g["canonical_record_id"],
            "is_canonical": r["record_id"] == g["canonical_record_id"],
            "missing_metadata": j.get("missing_metadata", []),
            "source_location": r.get("source_location", ""),
        })

    # omissions / uncertainty
    missing_meta = []
    for r in records:
        miss = [k for k, v in (("title", r.get("title")), ("abstract", r.get("abstract")), ("year", r.get("year")), ("authors", r.get("authors")), ("venue", r.get("venue")), ("doi", r.get("doi"))) if not v]
        if miss:
            missing_meta.append({"record_id": r["record_id"], "missing": miss})
    excluded_by_code = defaultdict(list)
    for row in screening_records:
        if row["decision"] == "exclude":
            codes = row["reason_codes"] or ["other"]
            for c in codes:
                excluded_by_code[c].append(row["record_id"])

    # lexical diagnostics: title-keyword overlap with question (reporting only)
    q = model.get("research_question", "") or ""
    q_tokens = {t.lower() for t in __import__("re").findall(r"[A-Za-z]{4,}|[\u4e00-\u9fff]{2,}", q)}
    lexical = []
    for row in screening_records:
        r = rmap[row["record_id"]]
        tt = {t.lower() for t in __import__("re").findall(r"[A-Za-z]{4,}|[\u4e00-\u9fff]{2,}", r.get("title", ""))}
        overlap = len(tt & q_tokens)
        lexical.append({"record_id": row["record_id"], "title_keyword_overlap": overlap, "decision": row["decision"], "tier": row["tier"]})
    keyword_traps = [x for x in lexical if x["title_keyword_overlap"] >= 2 and x["decision"] == "exclude"]
    non_lexical_includes = [x for x in lexical if x["title_keyword_overlap"] <= 1 and x["decision"] == "include"]

    omissions = {
        "scope_note": "Finite supplied snapshot only: every supplied record was screened; no live database queries, global recall, or fabricated human review is claimed.",
        "missing_metadata": missing_meta,
        "no_abstract": [r["record_id"] for r in records if not r.get("abstract")],
        "uncertain_maybe": [row["record_id"] for row in screening_records if row["decision"] == "maybe"],
        "exclude_reason_counts": {c: len(v) for c, v in sorted(excluded_by_code.items())},
        "exclude_reason_records": {c: v for c, v in sorted(excluded_by_code.items())},
        "unresolved_version_links": ambiguities,
        "keyword_traps_excluded": keyword_traps,
        "included_without_title_keyword_overlap": non_lexical_includes,
        "not_retrieved": "No records outside the supplied snapshot were retrieved; absence from this list is not evidence of absence in the literature.",
        "fixtures": [r["record_id"] for r in records if r.get("flags")],
    }

    merge_report = {
        "n_input_records": len(records),
        "n_groups": len(groups),
        "n_merged_groups": sum(1 for g in groups if len(g["member_record_ids"]) > 1),
        "rules": [
            "strong identifier match (DOI / arXiv / PMID / PMCID) -> same work",
            "same normalised title AND compatible first author or year -> same work",
            "same title but different first authors without shared identifier -> NOT merged; ambiguity queue",
            "agent hint (version_of / duplicate_of) honoured only with title similarity >= 0.55 or shared identifier",
            "canonical = peer-reviewed published version > preprint > more complete metadata > better source rank > record_id",
        ],
        "groups": groups,
        "ambiguities": ambiguities,
    }

    counts = Counter(row["decision"] for row in screening_records)
    counts_by_tier = Counter(row["tier"] for row in screening_records)
    screening = {
        "schema_version": 1,
        "case_id": model.get("case_id", ""),
        "research_question": q,
        "scope": {
            "n_input_records": len(records),
            "containers": sorted({r.get("container_id", "") for r in records}),
            "finite_snapshot": True,
            "live_database_queried": False,
        },
        "taxonomy": {
            "decision": list(DECISIONS),
            "tier": list(TIERS),
            "tier_priority": ["core", "method", "background"],
            "reason_codes": sorted(REASON_CODES),
            "label_vocabulary_supplied": sorted({str(x) for x in _supplied_labels(criteria)}),
        },
        "scoring": {
            "formula": "score = 14*directness(0-3) + 10*object_match(0-2) + 8*method_fit(0-2) + 6*evidence_strength(0-2) + 5*recency_fit(0-1) + 5*confidence(0-1)",
            "range": [0, 100],
            "tie_breaker": "decision(include<maybe<exclude) -> score desc -> tier(core<method<background<none) -> confidence desc -> year desc -> source_rank asc -> record_id asc",
            "k": k,
            "k_basis": "override" if k_override else ("case input" if _find_k(model) else "default min(10, n_included)"),
        },
        "counts": {
            "total_records": len(records),
            "by_decision": {d: counts.get(d, 0) for d in DECISIONS},
            "by_tier": {t: counts_by_tier.get(t, 0) for t in TIERS},
            "merged_groups": merge_report["n_merged_groups"],
            "needs_human_review": len([c for c in conflicts if c["needs_human_review"]]),
        },
        "records": screening_records,
        "ranking_groups": ranked_groups,
        "top_k": top_k,
    }

    evidence_log = {
        "schema_version": 1,
        "case_id": model.get("case_id", ""),
        "note": "One row per input record: structured judgment, verbatim evidence quotes with locators, criteria hits, reason codes, confidence, flags.",
        "formula": screening["scoring"]["formula"],
        "rows": [
            {
                "record_id": row["record_id"],
                "decision": row["decision"],
                "tier": row["tier"],
                "label": row["label"],
                "score": row["score"],
                "confidence": row["confidence"],
                "components": row["components"],
                "reason": row["reason"],
                "criteria_hits": row["criteria_hits"],
                "reason_codes": row["reason_codes"],
                "evidence": row["evidence_quotes"],
                "flags": row["flags"],
                "needs_human_review": row["needs_human_review"],
                "merge_group": row["merge_group"],
            }
            for row in screening_records
        ],
    }

    ranking = {
        "schema_version": 1,
        "case_id": model.get("case_id", ""),
        "k": k,
        "tie_breaker": screening["scoring"]["tie_breaker"],
        "ranked_ids": [g["canonical_record_id"] for g in inc_groups],
        "top_k": top_k,
        "groups": ranked_groups,
    }

    conflicts_doc = {
        "schema_version": 1,
        "case_id": model.get("case_id", ""),
        "policy": "Conflicting supplied annotations/opinions and explicit agent review flags are escalated, never silently averaged. decision may stay 'maybe' pending human review; an 'include'/'exclude' override requires override_reason.",
        "count": len(conflicts),
        "items": conflicts,
    }

    return {
        "ok": True,
        "errors": [],
        "warnings": warnings,
        "screening": screening,
        "ranking": ranking,
        "merge_report": merge_report,
        "conflicts": conflicts_doc,
        "omissions": {"schema_version": 1, "case_id": model.get("case_id", ""), **omissions},
        "evidence_log": evidence_log,
        "normalized_judgments": [jm[r["record_id"]] for r in records],
    }


def _supplied_labels(criteria):
    out = []
    for k, v in (criteria or {}).items():
        if isinstance(v, list) and any(x in k.lower() for x in ("label", "decision", "taxonomy")):
            out.extend(v)
        if isinstance(v, dict):
            for kk in ("labels", "label_vocabulary", "allowed_labels", "categories", "decisions"):
                if isinstance(v.get(kk), list):
                    out.extend(v[kk])
    return out


def _find_k(model):
    """Look for a k override anywhere in the case's stored top-level context."""
    if not isinstance(model, dict):
        return None
    for k in ("k", "top_k", "topk", "cutoff", "show_first", "max_results"):
        if k in model and model[k] not in (None, ""):
            try:
                return int(model[k])
            except Exception:
                pass
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--k", type=int, default=None)
    args = ap.parse_args()
    work = Path(args.work)
    res = build(work, args.k)
    L.write_json(work / "validation_report.json", {"ok": res["ok"], "errors": res["errors"], "warnings": res["warnings"]})
    if not res["ok"]:
        print("VALIDATION FAILED", file=sys.stderr)
        for e in res["errors"]:
            print(" - " + e, file=sys.stderr)
        sys.exit(2)
    L.write_json(work / "screening.json", res["screening"])
    L.write_json(work / "ranking.json", res["ranking"])
    L.write_json(work / "merge_report.json", res["merge_report"])
    L.write_json(work / "conflicts.json", res["conflicts"])
    L.write_json(work / "omissions.json", res["omissions"])
    L.write_json(work / "evidence_log.json", res["evidence_log"])
    print(json.dumps({"ok": True, "counts": res["screening"]["counts"], "k": res["ranking"]["k"], "warnings": res["warnings"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
