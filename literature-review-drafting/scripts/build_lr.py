#!/usr/bin/env python3
"""build_lr.py -- validate analysis.json and build literature-review artifacts.

Usage:
    python3 build_lr.py --work /app/work

Validates:
  * eligibility criteria written before screening (>=1 include, >=1 exclude)
  * every record screened, reason codes grounded, include quotes verbatim
  * themes induced from included works (non-generic names, definitions,
    inclusion rules, boundary notes, overlap declarations, full coverage)
  * evidence table rows for every included work (fields + verbatim quote)
  * claims grounded in included evidence; wording <= strength; contradictions
    backed by conflict items with >=2 sourced sides; gaps specific
  * sections/paragraphs/claims form a complete, unambiguous draft plan
Then builds all artifacts for assemble_outputs.py.
Exit 0 = valid; 2 = validation errors (work/validation_report.json).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import litlib as L  # noqa: E402

REASON_CODES = {
    "wrong_population", "wrong_intervention", "wrong_design", "wrong_outcome", "wrong_setting",
    "out_of_scope", "not_primary", "duplicate", "no_fulltext", "language", "date",
    "abstract_only_unverifiable", "no_abstract", "other", "in_scope", "included",
    "method_reference", "background", "conflict", "superseded_version", "not_retrieved",
    "no_outcome", "wrong_comparator", "off_topic",
}
CLAIM_TYPES = {"fact", "inference", "unknown"}
STRENGTHS = {"strong", "moderate", "weak", "insufficient"}
STANCES = {"supports", "contradicts", "mixed", "neutral"}
GAP_KINDS = {"no_studies", "indirect_only", "method_limited", "population_missing", "inconsistent", "measurement_gap", "other"}
EVIDENCE_STRENGTHS = {"strong", "moderate", "weak"}
STRONG_WORDS = re.compile(r"(?i)(\bproves?\b|\bdemonstrates?\b|\bconfirms?\b|\bestablishes?\b|\bcauses?\b|证明|证实|确证|毫无疑问)")
HEDGE_WORDS = re.compile(r"(?i)(可能|提示|似乎|或许|推断|suggest|may\b|might\b|likely|appears?\b|indicates?\b|potential)")
GENERIC_THEME_NAMES = {
    "background", "introduction", "methods", "methodology", "method", "results", "result", "discussion",
    "conclusion", "conclusions", "challenges", "future directions", "future work", "future", "limitations",
    "overview", "literature review", "review", "summary", "背景", "引言", "方法", "结果", "讨论", "结论",
    "挑战", "展望", "未来", "局限", "概述", "综述", "总结",
}
PREPRINT_TYPES = {"preprint", "posted-content", "working-paper", "manuscript", "arxiv", "preprint-article"}
PUBLISHED_TYPES = {"journal-article", "article", "journal", "review", "conference-paper", "proceedings-article", "book-chapter", "published", "peer-reviewed"}


def _build_searchable(records, source_text):
    block_text = {b["block_id"]: b["text"] for b in source_text.get("blocks", [])}
    links = source_text.get("record_links", {})
    searchable, locators = {}, {}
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


def check_quote(rid, quote, searchable, locators, errors, label, quote_label, require=True):
    qt = L.as_text(quote).strip()
    if not qt:
        if require:
            errors.append(f"{label}: {quote_label} is required and empty")
        return None
    found = L.quote_in_text(qt, searchable.get(rid, ""))
    if not found["found"]:
        errors.append(f"{label}: {quote_label} not found verbatim in record/source text: '{L.truncate(qt, 80)}'")
        return {"quote": qt, "found": False, "match_mode": "none", "locator": ""}
    locator = ""
    for bid, btxt in locators.get(rid, {}).items():
        if L.quote_in_text(qt, btxt)["found"]:
            locator = bid
            break
    return {"quote": qt, "found": True, "match_mode": found["mode"], "locator": locator or "title/abstract"}


def _valid_locator(locator, locators, rid):
    s = L.as_text(locator).strip()
    if not s:
        return True
    if s in ("title/abstract", "title", "abstract", "fulltext", "record"):
        return True
    return s in locators.get(rid, {})


def compute_groups(records):
    parent = {r["record_id"]: r["record_id"] for r in records}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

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
            for i in range(len(ids)):
                for j in range(i + 1, len(ids)):
                    a = next(r for r in records if r["record_id"] == ids[i])
                    b = next(r for r in records if r["record_id"] == ids[j])
                    fa, fb = L.norm_key(a.get("first_author", "")), L.norm_key(b.get("first_author", ""))
                    ya, yb = a.get("year"), b.get("year")
                    same_auth = fa and fb and (fa == fb or fa in fb or fb in fa)
                    same_year = ya and yb and abs(int(ya) - int(yb)) <= 1
                    if same_auth or same_year or not fa or not fb:
                        union(ids[i], ids[j])
                    else:
                        ambiguities.append({"type": "same_title_different_author", "record_ids": [ids[i], ids[j]], "detail": "identical title, different first authors; not merged"})
        else:
            for other in ids[1:]:
                union(ids[0], other)

    def completeness(r):
        return sum(1 for k in ("title", "abstract", "authors", "year", "venue", "doi", "url") if r.get(k))

    def pub_rank(r):
        t = (r.get("publication_type") or "").lower()
        return 2 if t in PUBLISHED_TYPES else (1 if t in PREPRINT_TYPES else 1)

    groups = defaultdict(list)
    for rid in parent:
        groups[find(rid)].append(rid)
    out = []
    for gi, (root, ids) in enumerate(sorted(groups.items(), key=lambda kv: min(kv[1])), 1):
        members = [next(r for r in records if r["record_id"] == rid) for rid in ids]
        members.sort(key=lambda r: (-pub_rank(r), -completeness(r), 10**9 if r.get("source_rank") is None else r["source_rank"], r["record_id"]))
        canonical = members[0]
        roles = [{"record_id": canonical["record_id"], "role": "primary", "title": canonical.get("title"), "type": canonical.get("publication_type"), "year": canonical.get("year")}]
        for m in members[1:]:
            same_title = L.norm_key(m.get("title", "")) == L.norm_key(canonical.get("title", ""))
            if same_title and (m.get("publication_type") or "") == (canonical.get("publication_type") or ""):
                role = "duplicate_export"
            elif (m.get("publication_type") in PREPRINT_TYPES) or (canonical.get("publication_type") in PREPRINT_TYPES):
                role = "preprint_version"
            else:
                role = "alternate_version"
            roles.append({"record_id": m["record_id"], "role": role, "title": m.get("title"), "type": m.get("publication_type"), "year": m.get("year")})
        out.append({
            "group_id": f"G{gi:03d}", "canonical_record_id": canonical["record_id"],
            "member_record_ids": [m["record_id"] for m in members], "members": roles,
            "merge_basis": "identifiers + title/author/year rule" if len(members) > 1 else "singleton",
        })
    return out, ambiguities


def build(work):
    work = Path(work)
    records = L.read_json(work / "records.json")
    analysis = L.read_json(work / "analysis.json") if (work / "analysis.json").exists() else {}
    criteria_in = L.read_json(work / "criteria.json") if (work / "criteria.json").exists() else {}
    queries_in = L.read_json(work / "queries.json") if (work / "queries.json").exists() else []
    model = L.read_json(work / "input_model.json") if (work / "input_model.json").exists() else {}
    contract = L.read_json(work / "contract.json").get("items", []) if (work / "contract.json").exists() else []
    source_text = L.read_json(work / "source_text.json") if (work / "source_text.json").exists() else {"blocks": [], "record_links": {}}
    errors, warnings = [], []
    searchable, locators = _build_searchable(records, source_text)
    rmap = {r["record_id"]: r for r in records}
    case_id = model.get("case_id", "")

    if not analysis or not isinstance(analysis, dict):
        return {"ok": False, "errors": ["analysis.json is missing or not a JSON object"], "warnings": warnings}

    # ---------------- criteria ----------------
    crit = analysis.get("criteria") or {}
    clauses = crit.get("clauses") or []
    clause_ids = []
    if not isinstance(clauses, list) or len(clauses) < 2:
        errors.append("criteria.clauses must contain at least 2 clauses (>=1 include and >=1 exclude)")
    else:
        for i, c in enumerate(clauses):
            if not isinstance(c, dict):
                errors.append(f"criteria.clauses[{i}] must be an object")
                continue
            cid = L.as_text(c.get("id")).strip() or f"C{i+1}"
            c["id"] = cid
            clause_ids.append(cid)
            typ = L.as_text(c.get("type")).strip().lower()
            c["type"] = typ
            if typ not in ("include", "exclude"):
                errors.append(f"clause {cid}: type must be include/exclude")
            if len(L.as_text(c.get("rule")).strip()) < 6:
                errors.append(f"clause {cid}: rule must be a concrete, decidable sentence")
            if "priority" not in c:
                c["priority"] = i + 1
            if "hard" not in c:
                c["hard"] = typ == "exclude"
        if not any(c.get("type") == "include" for c in clauses if isinstance(c, dict)):
            errors.append("criteria.clauses must include at least one include clause")
        if not any(c.get("type") == "exclude" for c in clauses if isinstance(c, dict)):
            errors.append("criteria.clauses must include at least one exclude clause (formalise 'not meeting include' as E1 if the input has none)")
        if len(set(clause_ids)) != len(clause_ids):
            errors.append("criteria.clauses ids must be unique")
    if not L.as_text(crit.get("conflict_policy")).strip():
        warnings.append("criteria.conflict_policy is empty (recommended: clause priority + conflict handling)")
    if not L.as_text(crit.get("application_order")).strip():
        warnings.append("criteria.application_order is empty (recommended: how the same standards were applied to every record)")

    # ---------------- screening ----------------
    scr = analysis.get("screening") or []
    s_by_id = {}
    if not isinstance(scr, list):
        errors.append("screening must be a list")
        scr = []
    for i, s in enumerate(scr):
        if not isinstance(s, dict):
            errors.append(f"screening[{i}] must be an object")
            continue
        rid = L.as_text(s.get("record_id")).strip()
        if rid not in rmap:
            errors.append(f"screening[{i}]: unknown record_id '{rid}'")
            continue
        if rid in s_by_id:
            errors.append(f"screening[{i}]: duplicate screening entry for '{rid}'")
            continue
        s_by_id[rid] = s
    missing = [r["record_id"] for r in records if r["record_id"] not in s_by_id]
    if missing:
        errors.append(f"missing screening entries for {len(missing)} record(s): {', '.join(missing[:20])}")

    allowed_codes = REASON_CODES | set(clause_ids)
    screening_rows = []
    for r in records:
        rid = r["record_id"]
        s = s_by_id.get(rid)
        if not s:
            continue
        dec = L.as_text(s.get("decision")).strip().lower()
        if dec not in ("include", "maybe", "exclude"):
            errors.append(f"{rid}: decision must be include/maybe/exclude, got '{dec}'")
            dec = dec or "exclude"
        codes = s.get("reason_codes") or []
        if isinstance(codes, str):
            codes = [codes]
            s["reason_codes"] = codes
        bad = [c for c in codes if c not in allowed_codes]
        if bad:
            errors.append(f"{rid}: unknown reason_codes {bad}; allowed = clause ids {clause_ids} + {sorted(REASON_CODES)}")
        reason = L.as_text(s.get("reason")).strip()
        if len(reason) < 8:
            errors.append(f"{rid}: reason must explain the decision (>=8 chars)")
        if dec == "exclude" and not codes:
            errors.append(f"{rid}: exclude requires at least one reason code/clause id")
        ev = None
        if s.get("quote"):
            ev = check_quote(rid, s.get("quote"), searchable, locators, errors, rid, "quote")
            if ev and s.get("locator") and not _valid_locator(s.get("locator"), locators, rid):
                errors.append(f"{rid}: locator '{s.get('locator')}' is not a known block id/title/abstract")
        else:
            if dec == "include":
                errors.append(f"{rid}: include requires a verbatim quote from the record (no quote -> use maybe + no_abstract/no_fulltext)")
            elif r.get("abstract"):
                warnings.append(f"{rid}: screening quote is empty (recommended: quote the decisive sentence)")
            elif dec == "maybe" and "no_abstract" not in codes:
                errors.append(f"{rid}: no abstract and no quote -> add reason code 'no_abstract'")
        screening_rows.append({
            "record_id": rid, "title": r.get("title", ""), "year": r.get("year"), "venue": r.get("venue", ""),
            "publication_type": r.get("publication_type", ""), "doi": r.get("doi", ""), "container": r.get("container_id", ""),
            "decision": dec, "reason_codes": codes, "reason": reason, "evidence": ev,
            "source_location": r.get("source_location", ""), "flags": r.get("flags", []),
            "missing_metadata": [k for k, v in (("title", r.get("title")), ("abstract", r.get("abstract")), ("year", r.get("year")), ("authors", r.get("authors")), ("venue", r.get("venue")), ("doi", r.get("doi"))) if not v],
        })

    include_all = [row["record_id"] for row in screening_rows if row["decision"] == "include"]
    groups, ambiguities = compute_groups(records)
    group_of = {}
    for g in groups:
        for rid in g["member_record_ids"]:
            group_of[rid] = g["group_id"]
    included_groups = sorted({group_of[rid] for rid in include_all})
    work_ids = []
    for g in groups:
        if g["group_id"] in included_groups:
            cands = [rid for rid in g["member_record_ids"] if rid in include_all]
            if cands:
                rep = g["canonical_record_id"] if g["canonical_record_id"] in cands else cands[0]
                work_ids.append(rep)
    work_ids = sorted(work_ids)
    work_set = set(work_ids)
    include_set = set(include_all)

    # ---------------- themes ----------------
    themes = analysis.get("themes") or []
    if not isinstance(themes, list):
        errors.append("themes must be a list")
        themes = []
    themes_out = []
    theme_ids = []
    if len(work_ids) >= 2 and len(themes) < 2:
        errors.append(f"themes must contain at least 2 induced themes for {len(work_ids)} included works (not one catch-all bucket)")
    if len(work_ids) >= 1 and not themes:
        errors.append("themes is empty: induce at least one theme from the included literature")
    theme_members = {}
    for i, t in enumerate(themes):
        if not isinstance(t, dict):
            errors.append(f"themes[{i}] must be an object")
            continue
        tid = L.as_text(t.get("theme_id")).strip() or f"T{i+1}"
        t["theme_id"] = tid
        if tid in theme_ids:
            errors.append(f"themes[{i}]: duplicate theme_id '{tid}'")
        theme_ids.append(tid)
        name = L.as_text(t.get("name")).strip()
        if len(name) < 4:
            errors.append(f"theme {tid}: name must be a concise theme label (>=4 chars)")
        if L.norm_text(name).lower() in GENERIC_THEME_NAMES:
            errors.append(f"theme {tid}: name '{name}' is a generic framework label (background/methods/challenges/future...); induce a domain-specific theme from the included literature")
        if len(L.as_text(t.get("definition")).strip()) < 10:
            errors.append(f"theme {tid}: definition must state what the theme covers (>=10 chars)")
        if len(L.as_text(t.get("inclusion_rule")).strip()) < 8:
            errors.append(f"theme {tid}: inclusion_rule must state which studies/claims belong (>=8 chars)")
        if len(L.as_text(t.get("boundary_note")).strip()) < 6:
            errors.append(f"theme {tid}: boundary_note must state what is excluded/adjacent (>=6 chars)")
        mem = t.get("member_records") or []
        if not isinstance(mem, list) or not mem:
            errors.append(f"theme {tid}: member_records must be a non-empty list")
            mem = []
        for rid in mem:
            if rid not in include_set:
                errors.append(f"theme {tid}: member '{rid}' is not a final included record")
        mem = [rid for rid in mem if rid in include_set]
        t["member_records"] = mem
        theme_members[tid] = set(mem)
        subs = t.get("subthemes") or []
        if not isinstance(subs, list):
            errors.append(f"theme {tid}: subthemes must be a list")
        overlaps = t.get("overlaps_with") or []
        if not isinstance(overlaps, list):
            errors.append(f"theme {tid}: overlaps_with must be a list")
        for o in overlaps:
            if o not in theme_ids and o not in [L.as_text(x.get("theme_id")) for x in themes if isinstance(x, dict)]:
                errors.append(f"theme {tid}: overlaps_with unknown theme '{o}'")
        themes_out.append({
            "theme_id": tid, "name": name, "definition": L.as_text(t.get("definition")),
            "inclusion_rule": L.as_text(t.get("inclusion_rule")), "boundary_note": L.as_text(t.get("boundary_note")),
            "member_records": mem, "subthemes": subs, "overlaps_with": overlaps,
            "is_generic_framework_label": False,
        })
    if len(theme_ids) != len(set(theme_ids)):
        errors.append("theme ids must be unique")
    names_norm = [L.norm_text(x.get("name", "")).lower() for x in themes_out]
    if len(names_norm) != len(set(names_norm)):
        errors.append("theme names must be distinct (duplicate theme labels found)")
    for rid in work_ids:
        if not any(rid in s for s in theme_members.values()):
            errors.append(f"included work '{rid}' is not assigned to any theme")
    # overlap declaration
    tids = list(theme_members.keys())
    for i in range(len(tids)):
        for j in range(i + 1, len(tids)):
            shared = theme_members[tids[i]] & theme_members[tids[j]]
            if shared:
                oi = next((x for x in themes_out if x["theme_id"] == tids[i]), None)
                oj = next((x for x in themes_out if x["theme_id"] == tids[j]), None)
                if not ((oi and tids[j] in oi.get("overlaps_with", [])) or (oj and tids[i] in oj.get("overlaps_with", []))):
                    errors.append(f"themes {tids[i]} and {tids[j]} share records {sorted(shared)}; declare overlaps_with on at least one side or adjust membership")

    # ---------------- evidence table ----------------
    ev_rows = analysis.get("evidence") or []
    if not isinstance(ev_rows, list):
        errors.append("evidence must be a list")
        ev_rows = []
    ev_by_record = defaultdict(list)
    evidence_out = []
    for i, e in enumerate(ev_rows):
        if not isinstance(e, dict):
            errors.append(f"evidence[{i}] must be an object")
            continue
        rid = L.as_text(e.get("record_id")).strip()
        if not rid:
            if not any(L.as_text(e.get(k)).strip() for k in ("design", "population", "intervention", "outcomes", "key_finding", "quote", "theme_id")):
                continue
            errors.append(f"evidence[{i}]: record_id required")
            continue
        if rid not in rmap:
            errors.append(f"evidence[{i}]: unknown record_id '{rid}'")
            continue
        if rid not in work_set:
            if rid in include_set:
                # duplicate of an included work: allowed to be blank placeholder; if filled, error
                if any(L.as_text(e.get(k)).strip() for k in ("design", "population", "intervention", "outcomes", "key_finding", "quote", "theme_id")):
                    errors.append(f"evidence[{i}]: record '{rid}' is a duplicate/version of an included work; put evidence rows on the representative record")
            else:
                errors.append(f"evidence[{i}]: record '{rid}' is not in the final included set")
            continue
        for k in ("design", "population", "intervention", "comparator", "outcomes", "key_finding"):
            if not L.as_text(e.get(k)).strip():
                errors.append(f"evidence[{i}] ({rid}): '{k}' is required (write 'not reported'/'not applicable' rather than dropping the field)")
        strength = L.as_text(e.get("evidence_strength")).strip().lower()
        if strength not in EVIDENCE_STRENGTHS:
            errors.append(f"evidence[{i}] ({rid}): evidence_strength must be in {sorted(EVIDENCE_STRENGTHS)}, got '{strength}'")
        tid = L.as_text(e.get("theme_id")).strip()
        if tid not in theme_members:
            errors.append(f"evidence[{i}] ({rid}): theme_id '{tid}' must be one of {theme_ids}")
        elif rid not in theme_members[tid]:
            errors.append(f"evidence[{i}] ({rid}): theme '{tid}' does not list this record in member_records")
        ev = check_quote(rid, e.get("quote"), searchable, locators, errors, rid, "evidence.quote")
        if ev and e.get("locator") and not _valid_locator(e.get("locator"), locators, rid):
            errors.append(f"evidence[{i}] ({rid}): locator '{e.get('locator')}' is not a known block/title/abstract")
        if ev is None:
            continue
        eid = L.as_text(e.get("evidence_id")).strip() or f"E{len(evidence_out)+1}"
        row = {
            "evidence_id": eid, "record_id": rid, "theme_id": tid, "title": rmap[rid].get("title", ""),
            "year": rmap[rid].get("year"), "publication_type": rmap[rid].get("publication_type", ""), "doi": rmap[rid].get("doi", ""),
            "design": L.as_text(e.get("design")), "population": L.as_text(e.get("population")),
            "intervention": L.as_text(e.get("intervention")), "comparator": L.as_text(e.get("comparator")),
            "outcomes": L.as_text(e.get("outcomes")), "key_finding": L.as_text(e.get("key_finding")),
            "limitations": L.as_text(e.get("limitations")), "evidence_strength": strength,
            "quote": ev["quote"], "quote_found": ev["found"], "match_mode": ev["match_mode"],
            "locator": ev["locator"] or L.as_text(e.get("locator")),
        }
        evidence_out.append(row)
        ev_by_record[rid].append(row)
    for rid in work_ids:
        if rid not in ev_by_record:
            errors.append(f"{rid}: included work is missing at least one evidence table row")

    # ---------------- sections / paragraphs ----------------
    sections = analysis.get("sections") or []
    if not isinstance(sections, list) or not sections:
        errors.append("sections must be a non-empty list of {section_id, heading, theme_id, order}")
        sections = []
    sec_ids = []
    sec_out = []
    for i, s in enumerate(sections):
        if not isinstance(s, dict):
            errors.append(f"sections[{i}] must be an object")
            continue
        sid = L.as_text(s.get("section_id")).strip() or f"S{i+1}"
        s["section_id"] = sid
        if sid in sec_ids:
            errors.append(f"sections[{i}]: duplicate section_id '{sid}'")
        sec_ids.append(sid)
        heading = L.as_text(s.get("heading")).strip()
        if len(heading) < 3:
            errors.append(f"section {sid}: heading required (>=3 chars)")
        tid = L.as_text(s.get("theme_id")).strip()
        if tid not in theme_members:
            errors.append(f"section {sid}: theme_id '{tid}' not a defined theme")
        try:
            order = int(s.get("order", i + 1))
        except Exception:
            order = i + 1
        sec_out.append({"section_id": sid, "heading": heading, "theme_id": tid, "order": order})

    paragraphs = analysis.get("paragraphs") or []
    if not isinstance(paragraphs, list) or not paragraphs:
        errors.append("paragraphs must be a non-empty list of {paragraph_id, section_id, theme_id, topic, claim_ids}")
        paragraphs = []
    para_ids = []
    para_out = []
    para_claims = {}
    for i, p in enumerate(paragraphs):
        if not isinstance(p, dict):
            errors.append(f"paragraphs[{i}] must be an object")
            continue
        pid = L.as_text(p.get("paragraph_id")).strip() or f"P{i+1}"
        p["paragraph_id"] = pid
        if pid in para_ids:
            errors.append(f"paragraphs[{i}]: duplicate paragraph_id '{pid}'")
        para_ids.append(pid)
        sid = L.as_text(p.get("section_id")).strip()
        if sid not in sec_ids:
            errors.append(f"paragraph {pid}: section_id '{sid}' not defined in sections")
        tid = L.as_text(p.get("theme_id")).strip()
        if tid not in theme_members:
            errors.append(f"paragraph {pid}: theme_id '{tid}' not a defined theme")
        sec_theme = next((s["theme_id"] for s in sec_out if s["section_id"] == sid), None)
        if sec_theme is not None and tid != sec_theme and tid in theme_members:
            errors.append(f"paragraph {pid}: theme_id '{tid}' differs from its section's theme '{sec_theme}'")
        if len(L.as_text(p.get("topic")).strip()) < 4:
            errors.append(f"paragraph {pid}: topic must describe the paragraph focus (>=4 chars)")
        cids = p.get("claim_ids") or []
        if not isinstance(cids, list) or not cids:
            errors.append(f"paragraph {pid}: claim_ids must be a non-empty list")
            cids = []
        para_out.append({"paragraph_id": pid, "section_id": sid, "theme_id": tid, "topic": L.as_text(p.get("topic")), "claim_ids": cids})
        para_claims[pid] = cids
    for sid in sec_ids:
        if not any(p["section_id"] == sid for p in para_out):
            errors.append(f"section {sid}: has no paragraph")

    # ---------------- claims ----------------
    claims = analysis.get("claims") or []
    if not isinstance(claims, list):
        errors.append("claims must be a list")
        claims = []
    if work_ids and not claims:
        errors.append("claims is empty: the draft needs grounded claims")
    claim_ids = []
    claims_out = []
    claim_conflict_needed = set()
    claim_by_id = {}
    for i, c in enumerate(claims):
        if not isinstance(c, dict):
            errors.append(f"claims[{i}] must be an object")
            continue
        cid = L.as_text(c.get("claim_id")).strip() or f"C{i+1}"
        c["claim_id"] = cid
        if cid in claim_ids:
            errors.append(f"claims[{i}]: duplicate claim_id '{cid}'")
        claim_ids.append(cid)
        text = L.as_text(c.get("claim")).strip()
        if len(text) < 10:
            errors.append(f"claim {cid}: claim text must be a substantive sentence (>=10 chars)")
        tid = L.as_text(c.get("theme_id")).strip()
        if tid not in theme_members:
            errors.append(f"claim {cid}: theme_id '{tid}' not a defined theme")
        pid = L.as_text(c.get("paragraph_id")).strip()
        if pid not in para_ids:
            errors.append(f"claim {cid}: paragraph_id '{pid}' not defined in paragraphs")
        else:
            if cid not in para_claims.get(pid, []):
                errors.append(f"claim {cid}: not listed in paragraph {pid}.claim_ids")
            p = next((x for x in para_out if x["paragraph_id"] == pid), None)
            if p and tid != p["theme_id"] and tid in theme_members:
                errors.append(f"claim {cid}: theme_id '{tid}' differs from paragraph {pid} theme '{p['theme_id']}'")
        typ = L.as_text(c.get("type")).strip().lower() or "fact"
        if typ not in CLAIM_TYPES:
            errors.append(f"claim {cid}: type must be in {sorted(CLAIM_TYPES)}")
        strength = L.as_text(c.get("strength")).strip().lower() or "moderate"
        if strength not in STRENGTHS:
            errors.append(f"claim {cid}: strength must be in {sorted(STRENGTHS)}")
        stance = L.as_text(c.get("stance")).strip().lower() or "supports"
        if stance not in STANCES:
            errors.append(f"claim {cid}: stance must be in {sorted(STANCES)}")
        ev_list = c.get("evidence") or []
        if not isinstance(ev_list, list):
            errors.append(f"claim {cid}: evidence must be a list")
            ev_list = []
        resolved = []
        for j, item in enumerate(ev_list):
            if not isinstance(item, dict):
                errors.append(f"claim {cid} evidence[{j}]: must be an object {{record_id,quote,locator}}")
                continue
            rid = L.as_text(item.get("record_id")).strip()
            if rid not in rmap:
                errors.append(f"claim {cid} evidence[{j}]: unknown record_id '{rid}'")
                continue
            if rid not in include_set:
                errors.append(f"claim {cid} evidence[{j}]: record '{rid}' is not in the final included set")
                continue
            ev = check_quote(rid, item.get("quote"), searchable, locators, errors, f"claim {cid} evidence[{j}]", "quote")
            if ev is None:
                continue
            if item.get("locator") and not _valid_locator(item.get("locator"), locators, rid):
                errors.append(f"claim {cid} evidence[{j}]: locator not a known block/title/abstract")
            resolved.append({"record_id": rid, "quote": ev["quote"], "found": ev["found"], "match_mode": ev["match_mode"], "locator": ev["locator"] or L.as_text(item.get("locator")), "evidence_ids": [r["evidence_id"] for r in ev_by_record.get(rid, [])]})
        contra = c.get("contradicting_evidence") or []
        contra_resolved = []
        if isinstance(contra, list):
            for j, item in enumerate(contra):
                if not isinstance(item, dict):
                    continue
                rid = L.as_text(item.get("record_id")).strip()
                if rid not in rmap or rid not in include_set:
                    errors.append(f"claim {cid} contradicting_evidence[{j}]: must reference an included record_id, got '{rid}'")
                    continue
                ev = check_quote(rid, item.get("quote"), searchable, locators, errors, f"claim {cid} contradicting_evidence[{j}]", "quote")
                if ev:
                    contra_resolved.append({"record_id": rid, "quote": ev["quote"], "found": ev["found"], "match_mode": ev["match_mode"], "locator": ev["locator"]})
        if not resolved and not (typ == "unknown" and strength == "insufficient"):
            errors.append(f"claim {cid}: needs >=1 grounded evidence item (included record + verbatim quote) unless type=unknown & strength=insufficient")
        if typ == "unknown" and strength != "insufficient":
            warnings.append(f"claim {cid}: type=unknown usually pairs with strength=insufficient")
        if strength in ("weak", "insufficient") and STRONG_WORDS.search(text):
            errors.append(f"claim {cid}: wording is stronger than evidence strength '{strength}' (avoid proves/demonstrates/证明/证实); soften to suggests/may/提示/可能")
        if strength == "moderate" and STRONG_WORDS.search(text):
            warnings.append(f"claim {cid}: strong wording with moderate strength; consider 'suggests/indicates'")
        if typ == "inference" and strength == "strong" and not HEDGE_WORDS.search(text):
            warnings.append(f"claim {cid}: type=inference with strong wording; add a hedge or direct-test evidence")
        if contra_resolved:
            claim_conflict_needed.add(cid)
        out = {
            "claim_id": cid, "claim": text, "theme_id": tid, "paragraph_id": pid, "type": typ, "strength": strength,
            "stance": stance, "evidence": resolved, "contradicting_evidence": contra_resolved,
            "evidence_ids": sorted({eid for r in resolved for eid in r["evidence_ids"]}),
            "claim_conflict_required": bool(contra_resolved),
        }
        claims_out.append(out)
        claim_by_id[cid] = out
    for pid, cids in para_claims.items():
        for cid in cids:
            if cid not in claim_ids:
                errors.append(f"paragraph {pid}: claim_ids references unknown claim '{cid}'")
    # each claim exactly one paragraph
    seen_in_paras = Counter(cid for cids in para_claims.values() for cid in cids)
    for cid, n in seen_in_paras.items():
        if n > 1:
            errors.append(f"claim {cid}: listed in {n} paragraphs (must be exactly one)")

    # ---------------- conflicts ----------------
    conflicts = analysis.get("conflicts") or []
    if not isinstance(conflicts, list):
        errors.append("conflicts must be a list")
        conflicts = []
    conflict_ids = []
    conflicts_out = []
    for i, x in enumerate(conflicts):
        if not isinstance(x, dict):
            errors.append(f"conflicts[{i}] must be an object")
            continue
        xid = L.as_text(x.get("conflict_id")).strip() or f"X{i+1}"
        x["conflict_id"] = xid
        if xid in conflict_ids:
            errors.append(f"conflicts[{i}]: duplicate conflict_id '{xid}'")
        conflict_ids.append(xid)
        cid_ref = L.as_text(x.get("claim_id")).strip()
        if cid_ref and cid_ref not in claim_ids:
            errors.append(f"conflict {xid}: claim_id '{cid_ref}' not found in claims")
        if len(L.as_text(x.get("description")).strip()) < 10:
            errors.append(f"conflict {xid}: description must be concrete (>=10 chars)")
        sides = x.get("sides") or []
        if not isinstance(sides, list) or len(sides) < 2:
            errors.append(f"conflict {xid}: needs >=2 sides")
            sides = []
        sides_out = []
        for j, sd in enumerate(sides):
            if not isinstance(sd, dict):
                errors.append(f"conflict {xid} sides[{j}] must be an object")
                continue
            rid = L.as_text(sd.get("record_id")).strip()
            if rid not in include_set:
                errors.append(f"conflict {xid} sides[{j}]: record_id '{rid}' must be an included record")
                continue
            if len(L.as_text(sd.get("position")).strip()) < 3:
                errors.append(f"conflict {xid} sides[{j}]: position required")
            ev = check_quote(rid, sd.get("quote"), searchable, locators, errors, f"conflict {xid} sides[{j}]", "quote")
            if ev is None:
                continue
            sides_out.append({"record_id": rid, "position": L.as_text(sd.get("position")), "quote": ev["quote"], "found": ev["found"], "locator": ev["locator"] or L.as_text(sd.get("locator"))})
        unresolved = bool(x.get("unresolved", True))
        if not unresolved and len(L.as_text(x.get("explanation")).strip()) < 8:
            errors.append(f"conflict {xid}: marked resolved but has no explanation")
        if unresolved and not (L.as_text(x.get("explanation")).strip() or L.as_text(x.get("data_needed")).strip()):
            errors.append(f"conflict {xid}: unresolved conflict must state explanation/data_needed")
        conflicts_out.append({
            "conflict_id": xid, "claim_id": cid_ref, "description": L.as_text(x.get("description")),
            "sides": sides_out, "unresolved": unresolved, "explanation": L.as_text(x.get("explanation")),
            "data_needed": L.as_text(x.get("data_needed")),
        })
    conflict_claim_refs = {c["claim_id"] for c in conflicts_out if c.get("claim_id")}
    for cid in sorted(claim_conflict_needed):
        if cid not in conflict_claim_refs:
            errors.append(f"claim {cid}: has contradicting_evidence but no conflict item references claim_id '{cid}'")

    # ---------------- gaps ----------------
    gaps = analysis.get("gaps") or []
    if not isinstance(gaps, list):
        errors.append("gaps must be a list")
        gaps = []
    gaps_out = []
    gap_ids = []
    for i, g in enumerate(gaps):
        if not isinstance(g, dict):
            errors.append(f"gaps[{i}] must be an object")
            continue
        gid = L.as_text(g.get("gap_id")).strip() or f"P{i+1}"
        g["gap_id"] = gid
        if gid in gap_ids:
            errors.append(f"gaps[{i}]: duplicate gap_id '{gid}'")
        gap_ids.append(gid)
        tid = L.as_text(g.get("theme_id")).strip()
        if tid not in theme_members:
            errors.append(f"gap {gid}: theme_id '{tid}' not a defined theme")
        if len(L.as_text(g.get("gap")).strip()) < 10:
            errors.append(f"gap {gid}: gap must be specific (>=10 chars); no boilerplate")
        kind = L.as_text(g.get("kind")).strip().lower() or "other"
        if kind not in GAP_KINDS:
            errors.append(f"gap {gid}: kind must be in {sorted(GAP_KINDS)}")
        if len(L.as_text(g.get("what_would_fill")).strip()) < 6:
            errors.append(f"gap {gid}: what_would_fill must state the missing evidence/study")
        gaps_out.append({
            "gap_id": gid, "theme_id": tid, "gap": L.as_text(g.get("gap")), "kind": kind,
            "what_would_fill": L.as_text(g.get("what_would_fill")), "evidence_ids": g.get("evidence_ids") or [],
        })
    if work_ids and not gaps_out:
        errors.append("gaps is empty: with >=1 included work, state at least one evidence gap")

    # ---------------- draft metadata / limitations ----------------
    dm = analysis.get("draft_metadata") or {}
    if not isinstance(dm, dict):
        errors.append("draft_metadata must be an object")
        dm = {}
    if len(L.as_text(dm.get("title")).strip()) < 4:
        errors.append("draft_metadata.title required")
    if len(L.as_text(dm.get("scope_statement")).strip()) < 10:
        errors.append("draft_metadata.scope_statement must state the scope/limits of the review (>=10 chars)")
    dm.setdefault("audience", "")
    dm.setdefault("abstract_summary", "")
    dm_lim = dm.get("limitations") or []
    if not isinstance(dm_lim, list):
        errors.append("draft_metadata.limitations must be a list")
        dm_lim = []
    limitations = analysis.get("limitations") or []
    if not isinstance(limitations, list) or not any(len(L.as_text(x).strip()) >= 8 for x in limitations):
        errors.append("limitations must contain at least one concrete limitation (>=8 chars)")

    if errors:
        return {"ok": False, "stage": "validation", "errors": errors, "warnings": warnings}

    # ================= build outputs =================
    scr_counts = Counter(row["decision"] for row in screening_rows)
    excluded_reasons = Counter()
    for row in screening_rows:
        if row["decision"] == "exclude":
            for c in (row["reason_codes"] or ["other"]):
                excluded_reasons[c] += 1
    for row in screening_rows:
        row["merge_group"] = group_of.get(row["record_id"], "")
        row["is_canonical"] = next((g["canonical_record_id"] == row["record_id"] for g in groups if row["record_id"] in g["member_record_ids"]), False)
        row["in_included_work"] = row["record_id"] in work_set
        row["themes"] = sorted(tid for tid, mem in theme_members.items() if row["record_id"] in mem)

    screening_doc = {
        "schema_version": 1, "case_id": case_id, "research_question": model.get("research_question", ""),
        "standards": crit,
        "schema": {"decision": ["include", "maybe", "exclude"], "reason_codes": sorted(REASON_CODES), "clause_ids": clause_ids},
        "counts": {
            "records_screened": len(records), "include": scr_counts.get("include", 0), "maybe": scr_counts.get("maybe", 0),
            "exclude": scr_counts.get("exclude", 0), "works_included": len(work_ids), "included_work_ids": work_ids,
            "duplicates_or_versions_merged": len(records) - len(groups), "merge_groups": len(groups),
            "exclude_reason_counts": dict(sorted(excluded_reasons.items())),
        },
        "records": screening_rows,
        "merge_groups": [g for g in groups if len(g["member_record_ids"]) > 1],
        "ambiguities": ambiguities,
    }

    # theme stats
    for t in themes_out:
        mem = t["member_records"]
        evs = [e for e in evidence_out if e["record_id"] in mem]
        strengths = Counter(e["evidence_strength"] for e in evs)
        t["n_records"] = len(mem)
        t["n_evidence_rows"] = len(evs)
        t["evidence_strength_counts"] = dict(strengths)
    themes_doc = {
        "schema_version": 1, "case_id": case_id,
        "note": "Themes were induced from the included works' methods/objects/findings (not a generic background/methods/challenges/future framework). Overlaps are declared.",
        "induction_basis": "membership from screening decisions + evidence table fields; each theme has a definition, inclusion rule, boundary note and overlap declaration",
        "themes": themes_out,
        "coverage": {"included_work_ids": work_ids, "covered_works": sorted({rid for t in themes_out for rid in t["member_records"] if rid in work_set}), "uncovered": [rid for rid in work_ids if rid not in {x for t in themes_out for x in t["member_records"]}]},
    }

    evidence_doc = {
        "schema_version": 1, "case_id": case_id,
        "note": "One row per finding for an included work; verbatim quotes with locators; evidence_strength from study design/reporting.",
        "rows": evidence_out,
    }

    claims_out2 = []
    for c in claims_out:
        d = dict(c)
        d["evidence_strength_summary"] = dict(Counter(next((e["evidence_strength"] for e in evidence_out if e["evidence_id"] == eid), "unrated") for eid in c["evidence_ids"]))
        claims_out2.append(d)

    # paragraph map
    sections_sorted = sorted(sec_out, key=lambda s: (s["order"], s["section_id"]))
    para_map_sections = []
    for s in sections_sorted:
        ps = []
        for p in [x for x in para_out if x["section_id"] == s["section_id"]]:
            pclaims = [claim_by_id[cid] for cid in p["claim_ids"] if cid in claim_by_id]
            ps.append({
                "paragraph_id": p["paragraph_id"], "topic": p["topic"], "theme_id": p["theme_id"],
                "claim_ids": p["claim_ids"],
                "claims": [{"claim_id": c["claim_id"], "claim": c["claim"], "type": c["type"], "strength": c["strength"], "stance": c["stance"], "citations": sorted({e["record_id"] for e in c["evidence"]}), "evidence_ids": c["evidence_ids"], "evidence": c["evidence"], "contradicting_evidence": c["contradicting_evidence"]} for c in pclaims],
            })
        para_map_sections.append({"section_id": s["section_id"], "heading": s["heading"], "theme_id": s["theme_id"], "order": s["order"], "paragraphs": ps})
    paragraph_map = {
        "schema_version": 1, "case_id": case_id,
        "note": "Paragraph -> claims -> evidence mapping used to render draft.md; every sentence in draft.md points back to a claim and its verbatim evidence.",
        "sections": para_map_sections,
    }

    synthesis_like = {"claims": claims_out2, "conflicts": conflicts_out, "gaps": gaps_out,
                      "uncertainty": {
                          "records_maybe": [r["record_id"] for r in screening_rows if r["decision"] == "maybe"],
                          "unresolved_conflicts": [c["conflict_id"] for c in conflicts_out if c["unresolved"]],
                          "gaps": [g["gap_id"] for g in gaps_out],
                          "missing_metadata": [{"record_id": r["record_id"], "missing": r["missing_metadata"]} for r in screening_rows if r["missing_metadata"]],
                          "scope": "Finite supplied literature set only; no live search, no global recall, no human review, no fabricated evidence.",
                      },
                      "limitations": limitations}

    uncertainty = synthesis_like["uncertainty"]

    return {
        "ok": True, "errors": [], "warnings": warnings,
        "criteria": {"schema_version": 1, "case_id": case_id, "version": L.as_text(crit.get("version")) or "1.0", "criteria": crit,
                     "supplied_criteria_input": criteria_in, "supplied_queries": queries_in,
                     "note": "Standards were written before screening and applied uniformly to every record; reason codes reference clause ids or the documented vocabulary."},
        "screening": screening_doc, "themes": themes_doc, "evidence_table": evidence_doc, "claims": {"schema_version": 1, "case_id": case_id, "claims": claims_out2},
        "paragraph_map": paragraph_map, "conflicts": {"schema_version": 1, "case_id": case_id, "count": len(conflicts_out), "items": conflicts_out},
        "gaps": {"schema_version": 1, "case_id": case_id, "count": len(gaps_out), "items": gaps_out},
        "uncertainty": uncertainty, "draft_metadata": dm, "limitations": limitations,
        "work_ids": work_ids, "groups": groups, "model": model, "analysis": analysis, "records": records, "queries_in": queries_in,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    work = Path(args.work)
    res = build(work)
    L.write_json(work / "validation_report.json", {"ok": res["ok"], "errors": res["errors"], "warnings": res["warnings"]})
    if not res["ok"]:
        print("VALIDATION FAILED", file=sys.stderr)
        for e in res["errors"]:
            print(" - " + e, file=sys.stderr)
        sys.exit(2)
    for name in ("criteria", "screening", "themes", "evidence_table", "claims", "paragraph_map", "conflicts", "gaps", "uncertainty"):
        L.write_json(work / f"{name}.json", res[name])
    print(json.dumps({"ok": True, "counts": res["screening"]["counts"], "themes": len(res["themes"]["themes"]), "claims": len(res["claims"]["claims"]), "conflicts": res["conflicts"]["count"], "gaps": res["gaps"]["count"], "warnings": res["warnings"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
