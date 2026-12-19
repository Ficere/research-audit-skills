#!/usr/bin/env python3
"""build_slr.py -- validate analysis.json and build systematic-review artifacts.

Usage:
    python3 build_slr.py --work /app/work

Reads work/records.json, work/analysis.json, work/criteria.json,
work/queries.json, work/constraints.json, work/contract.json,
work/source_text.json and validates:
  * every record has a two-stage screening entry
  * eligibility clauses, question facets/subquestions, search queries exist
  * include records have full-text decision + appraisal (all domains) + evidence
  * every quote is verbatim in the record/source text
  * claims are grounded in included evidence; conflicts have >=2 sourced sides
  * gaps refer to valid subquestions; supplied constraints are all addressed
Then builds the JSON artifacts used by assemble_outputs.py.
Exit code 0 = valid; 2 = validation errors (work/validation_report.json).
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
    "abstract_only_unverifiable", "no_abstract", "other", "in_scope", "included_via_ft",
    "conflict", "superseded_version", "not_retrieved", "no_outcome", "wrong_comparator",
}
JUDGEMENTS = {"yes", "partial", "no", "unclear"}
JUDGE_VALUE = {"yes": 2, "partial": 1, "no": 0, "unclear": 0}
CLAIM_TYPES = {"fact", "inference", "unknown"}
STRENGTHS = {"strong", "moderate", "weak", "insufficient"}
STANCES = {"supports", "contradicts", "mixed", "neutral"}
GAP_KINDS = {"no_studies", "indirect_only", "method_limited", "population_missing", "inconsistent", "measurement_gap", "other"}
CONSTRAINT_STATUS = {"satisfied", "partial", "not_feasible", "unknown"}
STRONG_WORDS = re.compile(r"(?i)(\bproves?\b|\bdemonstrates?\b|\bconfirms?\b|\bestablishes?\b|\bcauses?\b|证明|证实|确证|毫无疑问)")
HEDGE_WORDS = re.compile(r"(?i)(可能|提示|似乎|或许|推断|suggest|may\b|might\b|likely|appears?\b|indicates?\b|potential)")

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
    """Validate one quote and return evidence record."""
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
            "group_id": f"G{gi:03d}",
            "canonical_record_id": canonical["record_id"],
            "member_record_ids": [m["record_id"] for m in members],
            "members": roles,
            "merge_basis": "identifiers + title/author/year rule" if len(members) > 1 else "singleton",
        })
    return out, ambiguities


def build(work):
    work = Path(work)
    records = L.read_json(work / "records.json")
    analysis = L.read_json(work / "analysis.json") if (work / "analysis.json").exists() else {}
    criteria_in = L.read_json(work / "criteria.json") if (work / "criteria.json").exists() else {}
    queries_in = L.read_json(work / "queries.json") if (work / "queries.json").exists() else []
    constraints = L.read_json(work / "constraints.json") if (work / "constraints.json").exists() else {"constraints": [], "scenario": "", "proposal_request": "", "raw": {}}
    model = L.read_json(work / "input_model.json") if (work / "input_model.json").exists() else {}
    contract = L.read_json(work / "contract.json").get("items", []) if (work / "contract.json").exists() else []
    source_text = L.read_json(work / "source_text.json") if (work / "source_text.json").exists() else {"blocks": [], "record_links": {}}
    errors, warnings = [], []
    searchable, locators = _build_searchable(records, source_text)
    rmap = {r["record_id"]: r for r in records}
    case_id = model.get("case_id", "")

    if not analysis or not isinstance(analysis, dict):
        errors.append("analysis.json is missing or not a JSON object")
        return {"ok": False, "errors": errors, "warnings": warnings}

    # ---------------- question breakdown ----------------
    qb = analysis.get("question_breakdown") or {}
    facets = qb.get("facets") or []
    facet_ids = []
    if not isinstance(facets, list) or not facets:
        errors.append("question_breakdown.facets must be a non-empty list of {id,name,terms}")
    else:
        for i, f in enumerate(facets):
            if not isinstance(f, dict):
                errors.append(f"question_breakdown.facets[{i}] must be an object")
                continue
            fid = L.as_text(f.get("id")).strip() or f"F{i+1}"
            f["id"] = fid
            facet_ids.append(fid)
            if not L.as_text(f.get("name")).strip():
                errors.append(f"facet {fid}: name is required")
            terms = f.get("terms")
            if isinstance(terms, str):
                terms = [t.strip() for t in re.split(r"[,;，；]", terms) if t.strip()]
                f["terms"] = terms
            if not terms:
                errors.append(f"facet {fid}: terms must be a non-empty list")
        if len(set(facet_ids)) != len(facet_ids):
            errors.append("question_breakdown.facets ids must be unique")
    qb["original_question"] = L.as_text(qb.get("original_question")) or model.get("research_question", "")
    subq = qb.get("subquestions") or []
    qids = []
    if not isinstance(subq, list) or not subq:
        errors.append("question_breakdown.subquestions must be a non-empty list of {id,question}")
    else:
        for i, q in enumerate(subq):
            if not isinstance(q, dict):
                errors.append(f"question_breakdown.subquestions[{i}] must be an object")
                continue
            qid = L.as_text(q.get("id")).strip() or f"Q{i+1}"
            q["id"] = qid
            qids.append(qid)
            if len(L.as_text(q.get("question")).strip()) < 8:
                errors.append(f"subquestion {qid}: question must be a concrete sentence")
        if len(set(qids)) != len(qids):
            errors.append("question_breakdown.subquestions ids must be unique")
    if not subq and qb.get("original_question"):
        bkp = {"id": "Q1", "question": qb["original_question"]}
        qb["subquestions"] = [bkp]
        qids = ["Q1"]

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
        warnings.append("criteria.conflict_policy is empty (recommended: state clause priority + how conflicting clauses are resolved)")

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
        ta = L.as_text(s.get("ta_decision")).strip().lower()
        ft = L.as_text(s.get("ft_decision")).strip().lower()
        if ta not in ("include", "maybe", "exclude"):
            errors.append(f"{rid}: ta_decision must be include/maybe/exclude, got '{ta}'")
            ta = ta or "exclude"
        if ft not in ("", "include", "maybe", "exclude"):
            errors.append(f"{rid}: ft_decision must be '', include, maybe or exclude, got '{ft}'")
            ft = ft or ""
        if ta == "exclude" and ft:
            errors.append(f"{rid}: excluded at title/abstract cannot have a full-text decision")
        if ta == "include" and ft not in ("include", "maybe", "exclude"):
            errors.append(f"{rid}: title/abstract include requires a full-text decision (include/maybe/exclude)")
        final = ft if ft else ta
        for field in ("ta_reason_codes", "ft_reason_codes"):
            codes = s.get(field) or []
            if isinstance(codes, str):
                codes = [codes]
                s[field] = codes
            bad = [c for c in codes if c not in allowed_codes]
            if bad:
                errors.append(f"{rid}: {field} unknown codes {bad}; allowed = clause ids {clause_ids} + {sorted(REASON_CODES)}")
        if ta == "exclude":
            if len(L.as_text(s.get("ta_reason")).strip()) < 8:
                errors.append(f"{rid}: ta_reason must explain the exclusion (>=8 chars)")
            if not (s.get("ta_reason_codes") or []):
                errors.append(f"{rid}: ta_reason_codes must contain at least one reason code/clause id")
        elif ta in ("include", "maybe"):
            if len(L.as_text(s.get("ta_reason")).strip()) < 8:
                errors.append(f"{rid}: ta_reason must explain the title/abstract decision")
        if ft:
            if len(L.as_text(s.get("ft_reason")).strip()) < 8:
                errors.append(f"{rid}: ft_reason must explain the full-text decision")
            if ft == "exclude" and not (s.get("ft_reason_codes") or []):
                errors.append(f"{rid}: full-text exclusion requires ft_reason_codes")
        ta_has_text = bool(r.get("abstract") or r.get("title"))
        ta_ev = None
        if s.get("ta_quote"):
            ta_ev = check_quote(rid, s.get("ta_quote"), searchable, locators, errors, rid, "ta_quote")
            if ta_ev and s.get("ta_locator") and not _valid_locator(s.get("ta_locator"), locators, rid):
                errors.append(f"{rid}: ta_locator '{s.get('ta_locator')}' is not a known block id/title/abstract")
        elif ta in ("include", "maybe", "exclude"):
            if r.get("abstract"):
                errors.append(f"{rid}: ta_quote is required (record has an abstract; quote the sentence that drove the title/abstract decision)")
            elif ta == "exclude":
                pass
            else:
                if "no_abstract" not in (s.get("ta_reason_codes") or []):
                    errors.append(f"{rid}: no abstract and no ta_quote -> add reason code 'no_abstract'")
        ft_ev = None
        if ft:
            if ft == "include" and not s.get("ft_quote"):
                errors.append(f"{rid}: full-text include requires ft_quote (verbatim evidence from the full text/source)")
            if s.get("ft_quote"):
                ft_ev = check_quote(rid, s.get("ft_quote"), searchable, locators, errors, rid, "ft_quote")
                if ft_ev and s.get("ft_locator") and not _valid_locator(s.get("ft_locator"), locators, rid):
                    errors.append(f"{rid}: ft_locator '{s.get('ft_locator')}' is not a known block id/title/abstract")
        screening_rows.append({
            "record_id": rid, "title": r.get("title", ""), "year": r.get("year"), "venue": r.get("venue", ""),
            "publication_type": r.get("publication_type", ""), "doi": r.get("doi", ""), "container": r.get("container_id", ""),
            "ta_decision": ta, "ta_reason_codes": s.get("ta_reason_codes") or [], "ta_reason": s.get("ta_reason", ""),
            "ta_evidence": ta_ev, "ft_decision": ft, "ft_reason_codes": s.get("ft_reason_codes") or [],
            "ft_reason": s.get("ft_reason", ""), "ft_evidence": ft_ev, "final_decision": final,
            "source_location": r.get("source_location", ""), "flags": r.get("flags", []),
            "missing_metadata": [k for k, v in (("title", r.get("title")), ("abstract", r.get("abstract")), ("year", r.get("year")), ("authors", r.get("authors")), ("venue", r.get("venue")), ("doi", r.get("doi"))) if not v],
        })

    # ---------------- search ----------------
    search = analysis.get("search") or {}
    dbs = search.get("databases") or []
    if not isinstance(dbs, list):
        errors.append("search.databases must be a list")
        dbs = []
    agent_queries = search.get("queries") or []
    if not isinstance(agent_queries, list):
        errors.append("search.queries must be a list")
        agent_queries = []
    protocol_queries = []
    for q in queries_in:
        protocol_queries.append({
            "query_id": q.get("query_id") or "supplied", "database": q.get("database") or "", "query": q.get("query", ""),
            "purpose": "supplied by case (preserved verbatim)", "date_range": q.get("date_range"), "language": q.get("language"),
            "filters": q.get("filters"), "source": "input",
        })
    supplied_texts = {L.norm_text(q.get("query", "")).lower() for q in queries_in}
    for i, q in enumerate(agent_queries):
        if not isinstance(q, dict):
            errors.append(f"search.queries[{i}] must be an object")
            continue
        qt = L.as_text(q.get("query")).strip()
        if len(qt) < 2:
            errors.append(f"search.queries[{i}]: query text is empty")
        db = L.as_text(q.get("database")).strip()
        if not db:
            errors.append(f"search.queries[{i}]: database is required")
        qsrc = L.as_text(q.get("source")).strip().lower() or "proposed"
        if qsrc not in ("input", "proposed", "recommended"):
            errors.append(f"search.queries[{i}]: source must be input/proposed/recommended, got '{qsrc}'")
        if L.norm_text(qt).lower() in supplied_texts:
            qsrc = "input"
        protocol_queries.append({
            "query_id": L.as_text(q.get("query_id")) or f"Q{i+1}", "database": db, "query": qt,
            "purpose": L.as_text(q.get("purpose")), "date_range": q.get("date_range"), "language": q.get("language"),
            "filters": q.get("filters"), "source": qsrc,
        })
    if not protocol_queries:
        errors.append("search has no queries: preserve supplied query inputs and/or propose >=1 executable query per database")
    limits = search.get("limits") if isinstance(search.get("limits"), dict) else {}
    if not isinstance(search.get("limits"), dict):
        errors.append("search.limits must be an object (date_range/language/publication_types/note)")
    if not dbs:
        warnings.append("search.databases is empty: name the databases/fields or explain why the case supplies stored results only")
    for q in protocol_queries:
        if q["source"] != "input" and not q.get("purpose"):
            warnings.append(f"query {q['query_id']} is proposed but has no purpose/rationale")
    # concept coverage
    all_query_text = " ".join(q["query"] for q in protocol_queries).lower()
    coverage = []
    for f in facets:
        if not isinstance(f, dict):
            continue
        terms = [L.as_text(t) for t in (f.get("terms") or [])]
        hit = [t for t in terms if t and t.lower() in all_query_text]
        coverage.append({"facet_id": f.get("id", ""), "facet": f.get("name", ""), "terms": terms, "terms_hit_in_queries": hit, "covered": bool(hit)})
        if terms and not hit:
            warnings.append(f"facet {f.get('id','')}: no term appears in any query text (consider adding synonyms/controlled terms)")
    if isinstance(search.get("concept_coverage"), list) and search.get("concept_coverage"):
        coverage = search["concept_coverage"]

    # ---------------- appraisal scale / appraisal ----------------
    scale = analysis.get("appraisal_scale") or {}
    domains = scale.get("domains") or []
    dom_ids = []
    if not isinstance(domains, list) or not domains:
        errors.append("appraisal_scale.domains must be a non-empty list")
    else:
        for i, d in enumerate(domains):
            if not isinstance(d, dict):
                errors.append(f"appraisal_scale.domains[{i}] must be an object")
                continue
            did = L.as_text(d.get("id")).strip() or f"D{i+1}"
            d["id"] = did
            dom_ids.append(did)
            if not L.as_text(d.get("name")).strip():
                errors.append(f"appraisal domain {did}: name required")
            try:
                w = float(d.get("weight", 1.0))
                if w <= 0:
                    raise ValueError
                d["weight"] = w
            except Exception:
                errors.append(f"appraisal domain {did}: weight must be a positive number")
                d["weight"] = 1.0
        if len(set(dom_ids)) != len(dom_ids):
            errors.append("appraisal_scale.domains ids must be unique")
    thresholds = scale.get("thresholds") if isinstance(scale.get("thresholds"), dict) else {"high": 0.75, "moderate": 0.5}
    try:
        th_high = float(thresholds.get("high", 0.75))
        th_mod = float(thresholds.get("moderate", 0.5))
    except Exception:
        th_high, th_mod = 0.75, 0.5

    appr = analysis.get("appraisal") or []
    if not isinstance(appr, list):
        errors.append("appraisal must be a list")
        appr = []
    appr_by_id = {}
    for i, a in enumerate(appr):
        if not isinstance(a, dict):
            errors.append(f"appraisal[{i}] must be an object")
            continue
        rid = L.as_text(a.get("record_id")).strip()
        if rid not in rmap:
            errors.append(f"appraisal[{i}]: unknown record_id '{rid}'")
            continue
        if rid in appr_by_id:
            errors.append(f"appraisal[{i}]: duplicate appraisal entry for '{rid}'")
            continue
        appr_by_id[rid] = a

    include_ids = [row["record_id"] for row in screening_rows if row["final_decision"] == "include"]
    groups_pre, ambiguities_pre = compute_groups(records)
    group_of_pre = {}
    for g in groups_pre:
        for rid in g["member_record_ids"]:
            group_of_pre[rid] = g["group_id"]
    included_groups_pre = sorted({group_of_pre[rid] for rid in include_ids})
    study_ids = []
    for g in groups_pre:
        if g["group_id"] in included_groups_pre:
            cands = [rid for rid in g["member_record_ids"] if rid in include_ids]
            if cands:
                rep = g["canonical_record_id"] if g["canonical_record_id"] in cands else cands[0]
                study_ids.append(rep)
    study_ids = sorted(study_ids)
    for rid in study_ids:
        if rid not in appr_by_id:
            errors.append(f"{rid}: included study is missing an appraisal entry")
            continue
        a = appr_by_id[rid]
        doms = a.get("domains") or {}
        if not isinstance(doms, dict):
            errors.append(f"{rid}: appraisal.domains must be an object keyed by domain id")
            continue
        for d in domains:
            if not isinstance(d, dict):
                continue
            did = d.get("id", "")
            dd = doms.get(did)
            if not isinstance(dd, dict):
                errors.append(f"{rid}: appraisal missing domain {did}")
                continue
            j = L.as_text(dd.get("judgement")).strip().lower()
            if j not in JUDGEMENTS:
                errors.append(f"{rid}: domain {did} judgement must be in {sorted(JUDGEMENTS)}, got '{j}'")
            if len(L.as_text(dd.get("rationale")).strip()) < 4:
                errors.append(f"{rid}: domain {did} rationale required")
            if dd.get("quote"):
                ev = check_quote(rid, dd.get("quote"), searchable, locators, errors, rid, f"domain {did} quote")
                if ev and dd.get("locator") and not _valid_locator(dd.get("locator"), locators, rid):
                    errors.append(f"{rid}: domain {did} locator not a known block/title/abstract")
            elif j in ("yes", "partial"):
                errors.append(f"{rid}: domain {did} judgement '{j}' requires a supporting quote")
        for extra in doms:
            if extra not in dom_ids:
                warnings.append(f"{rid}: appraisal has domain '{extra}' not in appraisal_scale (ignored)")

    # ---------------- evidence matrix ----------------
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
            # allow completely blank placeholder rows
            if not any(L.as_text(e.get(k)).strip() for k in ("design", "population", "intervention", "outcomes", "key_finding", "quote")):
                continue
            errors.append(f"evidence[{i}]: record_id required")
            continue
        if rid not in rmap:
            errors.append(f"evidence[{i}]: unknown record_id '{rid}'")
            continue
        if rid not in study_ids:
            errors.append(f"evidence[{i}]: record '{rid}' is not a representative included study (use the canonical record of the merged group)")
            continue
        for k in ("design", "population", "intervention", "comparator", "outcomes", "key_finding"):
            if not L.as_text(e.get(k)).strip():
                errors.append(f"evidence[{i}] ({rid}): '{k}' is required (write 'not reported'/'not applicable' rather than dropping the field)")
        ev = check_quote(rid, e.get("quote"), searchable, locators, errors, rid, "evidence.quote")
        if ev and e.get("locator") and not _valid_locator(e.get("locator"), locators, rid):
            errors.append(f"evidence[{i}] ({rid}): locator '{e.get('locator')}' is not a known block/title/abstract")
        if ev is None:
            continue
        eid = L.as_text(e.get("evidence_id")).strip() or f"E{len(evidence_out)+1}"
        row = {
            "evidence_id": eid, "record_id": rid, "title": rmap[rid].get("title", ""), "year": rmap[rid].get("year"),
            "publication_type": rmap[rid].get("publication_type", ""), "doi": rmap[rid].get("doi", ""),
            "design": L.as_text(e.get("design")), "population": L.as_text(e.get("population")),
            "intervention": L.as_text(e.get("intervention")), "comparator": L.as_text(e.get("comparator")),
            "outcomes": L.as_text(e.get("outcomes")), "key_finding": L.as_text(e.get("key_finding")),
            "limitations": L.as_text(e.get("limitations")), "quote": ev["quote"], "quote_found": ev["found"],
            "match_mode": ev["match_mode"], "locator": ev["locator"] or L.as_text(e.get("locator")),
        }
        evidence_out.append(row)
        ev_by_record[rid].append(row)
    for rid in study_ids:
        if rid not in ev_by_record:
            errors.append(f"{rid}: included study is missing at least one evidence matrix row")

    # ---------------- claims ----------------
    claims = analysis.get("claims") or []
    if not isinstance(claims, list):
        errors.append("claims must be a list")
        claims = []
    claim_ids = []
    claims_out = []
    claim_conflict_needed = set()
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
        sub = L.as_text(c.get("subquestion")).strip()
        if qids and sub not in qids:
            errors.append(f"claim {cid}: subquestion '{sub}' not in {qids}")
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
            if rid not in include_ids:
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
                if rid not in rmap or rid not in include_ids:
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
            warnings.append(f"claim {cid}: type=inference with strong wording; add a hedge or evidence of a direct test")
        if contra_resolved:
            claim_conflict_needed.add(cid)
        claims_out.append({
            "claim_id": cid, "claim": text, "subquestion": sub, "type": typ, "strength": strength, "stance": stance,
            "evidence": resolved, "contradicting_evidence": contra_resolved,
            "evidence_ids": sorted({eid for r in resolved for eid in r["evidence_ids"]}),
            "claim_conflict_required": bool(contra_resolved),
        })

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
            if rid not in include_ids:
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
            errors.append(f"conflict {xid}: marked resolved but has no explanation of why the discrepancy is resolved")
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
        sub = L.as_text(g.get("subquestion")).strip()
        if qids and sub not in qids:
            errors.append(f"gap {gid}: subquestion '{sub}' not in {qids}")
        if len(L.as_text(g.get("gap")).strip()) < 10:
            errors.append(f"gap {gid}: gap must be specific (>=10 chars); no boilerplate")
        kind = L.as_text(g.get("kind")).strip().lower() or "other"
        if kind not in GAP_KINDS:
            errors.append(f"gap {gid}: kind must be in {sorted(GAP_KINDS)}")
        if len(L.as_text(g.get("what_would_fill")).strip()) < 6:
            errors.append(f"gap {gid}: what_would_fill must state the missing evidence/study")
        gaps_out.append({
            "gap_id": gid, "subquestion": sub, "gap": L.as_text(g.get("gap")), "kind": kind,
            "what_would_fill": L.as_text(g.get("what_would_fill")),
            "evidence_ids": g.get("evidence_ids") or [],
        })
    if study_ids and not gaps_out:
        errors.append("gaps is empty: with >=1 included study, state at least one evidence gap (or an explicit 'no gap in supplied evidence' gap item)")

    # ---------------- proposal / constraints ----------------
    cons = constraints.get("constraints") or []
    proposal_req = bool(constraints.get("proposal_request") or constraints.get("scenario"))
    prop = analysis.get("proposal") or {}
    prop_out = {"requested": proposal_req or bool(prop.get("requested")), "scenario": constraints.get("scenario", ""), "proposal_request": constraints.get("proposal_request", "")}
    addressed = prop.get("constraints_addressed") or []
    addr_by = {}
    if isinstance(addressed, list):
        for i, a in enumerate(addressed):
            if not isinstance(a, dict):
                errors.append(f"proposal.constraints_addressed[{i}] must be an object")
                continue
            cid = L.as_text(a.get("constraint_id")).strip()
            addr_by[cid] = a
    if cons or proposal_req:
        if not prop_out["requested"]:
            errors.append("case supplies constraints/proposal request: set proposal.requested=true and fill proposal")
        if len(L.as_text(prop.get("summary")).strip()) < 10:
            errors.append("proposal.summary is required when constraints/proposal request are supplied")
        for c in cons:
            cid = c.get("constraint_id", "")
            a = addr_by.get(cid)
            if not a:
                if proposal_req and not cons:
                    break
                errors.append(f"proposal.constraints_addressed missing constraint {cid}: {L.truncate(c.get('text',''), 100)}")
                continue
            st = L.as_text(a.get("status")).strip().lower()
            if st not in CONSTRAINT_STATUS:
                errors.append(f"constraint {cid}: status must be in {sorted(CONSTRAINT_STATUS)}, got '{st}'")
            if len(L.as_text(a.get("rationale")).strip()) < 4:
                errors.append(f"constraint {cid}: rationale required")
    prop_out.update({
        "summary": L.as_text(prop.get("summary")),
        "constraints_addressed": [
            {"constraint_id": cid, "constraint_text": next((c.get("text", "") for c in cons if c.get("constraint_id") == cid), ""), "status": L.as_text(a.get("status")), "rationale": L.as_text(a.get("rationale"))}
            for cid, a in addr_by.items()
        ],
        "assumptions": prop.get("assumptions") or [],
        "alternatives": prop.get("alternatives") or [],
        "impossible_or_unknown": prop.get("impossible_or_unknown") or [],
    })

    limitations = analysis.get("limitations") or []
    if not isinstance(limitations, list) or not any(len(L.as_text(x).strip()) >= 8 for x in limitations):
        errors.append("limitations must contain at least one concrete limitation (>=8 chars)")

    if errors:
        return {"ok": False, "stage": "validation", "errors": errors, "warnings": warnings}

    # ================= build outputs =================
    groups, ambiguities = groups_pre, ambiguities_pre
    group_of = dict(group_of_pre)
    # attach group / appraisal level
    appr_out_studies = []
    for rid in study_ids:
        a = appr_by_id[rid]
        doms_out = {}
        total = 0.0
        max_total = 0.0
        for d in domains:
            did = d["id"]
            dd = a["domains"].get(did, {})
            j = L.as_text(dd.get("judgement")).lower()
            w = float(d.get("weight", 1.0))
            total += w * JUDGE_VALUE.get(j, 0)
            max_total += 2 * w
            q = L.as_text(dd.get("quote"))
            ev = None
            if q:
                ev = check_quote(rid, q, searchable, locators, [], rid, "quote", require=False)
            doms_out[did] = {
                "name": d.get("name", ""), "question": d.get("question", ""), "judgement": j, "rationale": L.as_text(dd.get("rationale")),
                "quote": q, "quote_found": bool(ev and ev["found"]), "locator": (ev["locator"] if ev else "") or L.as_text(dd.get("locator")),
            }
        ratio = (total / max_total) if max_total else 0.0
        level = "high" if ratio >= th_high else ("moderate" if ratio >= th_mod else "low")
        appr_out_studies.append({
            "record_id": rid, "title": rmap[rid].get("title", ""), "year": rmap[rid].get("year"),
            "domains": doms_out, "total_score": round(total, 2), "max_score": round(max_total, 2),
            "score_ratio": round(ratio, 3), "level": level, "overall_note": L.as_text(a.get("overall_note")),
        })
    appr_level = {s["record_id"]: s["level"] for s in appr_out_studies}

    for row in screening_rows:
        row["merge_group"] = group_of.get(row["record_id"], "")
        row["is_canonical"] = next((g["canonical_record_id"] == row["record_id"] for g in groups if row["record_id"] in g["member_record_ids"]), False)

    # PRISMA-ish counts
    ta_counts = Counter(row["ta_decision"] for row in screening_rows)
    ft_counts = Counter(row["ft_decision"] for row in screening_rows if row["ft_decision"])
    final_counts = Counter(row["final_decision"] for row in screening_rows)
    ta_excl = Counter()
    for row in screening_rows:
        if row["ta_decision"] == "exclude":
            for c in (row["ta_reason_codes"] or ["other"]):
                ta_excl[c] += 1
    ft_excl = Counter()
    for row in screening_rows:
        if row["ft_decision"] == "exclude":
            for c in (row["ft_reason_codes"] or ["other"]):
                ft_excl[c] += 1
    included_groups = sorted({group_of[rid] for rid in include_ids})
    assessed_ft = sum(1 for row in screening_rows if row["ta_decision"] in ("include", "maybe") or row["ft_decision"])
    prisma = {
        "schema_version": 1, "case_id": case_id,
        "note": "PRISMA-style flow over the supplied finite snapshot only; no live database search was executed by this skill and no human double-screening is claimed.",
        "records_identified": len(records),
        "records_duplicate_or_version_merged": len(records) - len(groups),
        "records_screened_title_abstract": len(records),
        "records_excluded_title_abstract": ta_counts.get("exclude", 0),
        "records_advanced_to_fulltext": ta_counts.get("include", 0) + ta_counts.get("maybe", 0),
        "records_assessed_fulltext": assessed_ft,
        "records_excluded_fulltext": ft_counts.get("exclude", 0),
        "records_included": final_counts.get("include", 0),
        "records_maybe": final_counts.get("maybe", 0),
        "works_included": len(included_groups),
        "included_groups": included_groups,
        "title_abstract_exclusion_reasons": dict(sorted(ta_excl.items())),
        "fulltext_exclusion_reasons": dict(sorted(ft_excl.items())),
        "fulltext_decisions": dict(sorted(ft_counts.items())),
        "final_decisions": dict(sorted(final_counts.items())),
        "merge_groups": len(groups),
        "merged_groups": [g for g in groups if len(g["member_record_ids"]) > 1],
        "ambiguities": ambiguities,
    }

    protocol = {
        "schema_version": 1, "case_id": case_id,
        "protocol_version": "1.0",
        "created_utc": L.iso_now(),
        "amendment_log": [],
        "scope": {
            "question": qb.get("original_question", ""),
            "question_breakdown": qb,
            "obs_notes": qb.get("scope_notes", ""),
            "finite_snapshot": True,
            "live_search_executed": False,
            "human_dual_screening": False,
        },
        "eligibility_criteria": crit,
        "search_plan": {
            "databases": dbs, "limits": limits, "queries": protocol_queries,
            "concept_coverage": coverage, "rationale": L.as_text(search.get("rationale")),
        },
        "appraisal_plan": {
            "name": scale.get("name", ""), "note": scale.get("note", ""), "domains": domains,
            "thresholds": {"high": th_high, "moderate": th_mod}, "overall_rule": scale.get("overall_rule", ""),
        },
        "quality_evaluation_impact": "Appraisal level (high/moderate/low) is attached to every evidence row and claim-support note; low-quality studies are not used as sole support for a 'strong' claim.",
        "constraints": cons,
        "proposal_request": constraints.get("proposal_request", ""),
        "scenario": constraints.get("scenario", ""),
    }

    search_strategy = {
        "schema_version": 1, "case_id": case_id,
        "execution": {
            "live_search_executed": False,
            "execution_status": "prospective protocol over supplied finite snapshot",
            "candidate_sources": sorted({r.get("container_id", "") for r in records}),
            "container_queries": screenshot_queries(records),
            "note": "Supplied query inputs were preserved verbatim; any query marked source=proposed is a protocol proposal, not an executed database query. No hit counts beyond the supplied records are claimed.",
        },
        "supplied_queries": queries_in,
        "protocol_queries": protocol_queries,
        "databases": dbs,
        "limits": limits,
        "concept_coverage": coverage,
        "gaps": [c for c in coverage if isinstance(c, dict) and not c.get("covered")],
        "rationale": L.as_text(search.get("rationale")),
    }

    screening_doc = {
        "schema_version": 1, "case_id": case_id, "research_question": model.get("research_question", ""),
        "schema": {"ta_decision": ["include", "maybe", "exclude"], "ft_decision": ["", "include", "maybe", "exclude"], "reason_codes": sorted(REASON_CODES), "clause_ids": clause_ids},
        "policy": {
            "two_stage": "title/abstract -> full text; full-text decision overrides when present",
            "screening_order": crit.get("screen_order", ""),
            "conflict_policy": crit.get("conflict_policy", ""),
            "duplicate_rule": "DOI/arXiv/PMID or title+author/year match merged into one work for counting; all records still screened",
        },
        "counts": prisma,
        "records": screening_rows,
    }

    quality_appraisal = {
        "schema_version": 1, "case_id": case_id,
        "instrument": {"name": scale.get("name", ""), "note": scale.get("note", "") or "Adapted generic checklist; not a validated instrument unless the case supplies one.", "domains": domains, "thresholds": {"high": th_high, "moderate": th_mod}, "overall_rule": scale.get("overall_rule", ""), "judgement_values": JUDGE_VALUE},
        "studies": appr_out_studies,
        "summary": {
            "n_studies": len(appr_out_studies),
            "levels": dict(Counter(s["level"] for s in appr_out_studies)),
            "domain_judgements": {d["id"]: dict(Counter(s["domains"][d["id"]]["judgement"] for s in appr_out_studies)) for d in domains},
            "note": "Low/moderate appraisal studies carry their level into the evidence matrix; claims relying mainly on them should be worded with matching strength.",
        },
    }

    evidence_matrix = {
        "schema_version": 1, "case_id": case_id,
        "note": "One row per extracted finding for an included study; quotes are verbatim, locators are block ids or title/abstract.",
        "rows": [
            dict(row, appraisal_level=appr_level.get(row["record_id"], ""), merge_group=group_of.get(row["record_id"], ""))
            for row in evidence_out
        ],
    }

    claims_out2 = [dict(c, appraisal_levels={rid: appr_level.get(rid, "") for rid in sorted({e["record_id"] for e in c["evidence"]})}) for c in claims_out]

    synthesis = {
        "schema_version": 1, "case_id": case_id, "research_question": qb.get("original_question", ""),
        "subquestions": qb.get("subquestions", []),
        "claims": claims_out2,
        "conflicts": conflicts_out,
        "gaps": gaps_out,
        "bounded_proposal": prop_out,
        "appraisal_summary": quality_appraisal["summary"],
        "limitations": limitations,
        "uncertainty": {
            "records_maybe": [row["record_id"] for row in screening_rows if row["final_decision"] == "maybe"],
            "unresolved_conflicts": [c["conflict_id"] for c in conflicts_out if c["unresolved"]],
            "gaps": [g["gap_id"] for g in gaps_out],
            "missing_metadata": [{"record_id": row["record_id"], "missing": row["missing_metadata"]} for row in screening_rows if row["missing_metadata"]],
            "scope": "Finite supplied snapshot only; no live database, no global recall, no human review, no fabricated evidence.",
        },
    }

    return {
        "ok": True, "errors": [], "warnings": warnings,
        "protocol": protocol, "search_strategy": search_strategy, "screening": screening_doc,
        "prisma": prisma, "quality_appraisal": quality_appraisal, "evidence_matrix": evidence_matrix,
        "claims": {"schema_version": 1, "case_id": case_id, "claims": claims_out2},
        "synthesis": synthesis, "conflicts": {"schema_version": 1, "case_id": case_id, "count": len(conflicts_out), "items": conflicts_out},
        "gaps": {"schema_version": 1, "case_id": case_id, "count": len(gaps_out), "items": gaps_out},
        "bounded_proposal": {"schema_version": 1, "case_id": case_id, **prop_out},
        "uncertainty": synthesis["uncertainty"],
        "criteria_in": criteria_in, "queries_in": queries_in, "constraints": constraints,
        "model": model, "records": records, "analysis": analysis,
        "groups": groups, "qids": qids, "facets": facets,
    }


def screenshot_queries(records):
    """Unique (container, query) pairs from the supplied record containers."""
    out = []
    seen = set()
    for r in records:
        key = (r.get("container_id", ""), r.get("container_query", ""))
        if key in seen:
            continue
        seen.add(key)
        out.append({"container": key[0], "query": key[1]})
    return out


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
    for name in ("protocol", "search_strategy", "screening", "prisma", "quality_appraisal", "evidence_matrix", "claims", "synthesis", "conflicts", "gaps", "bounded_proposal", "uncertainty"):
        L.write_json(work / f"{name}.json", res[name])
    print(json.dumps({"ok": True, "prisma": {k: res["prisma"][k] for k in ("records_identified", "records_excluded_title_abstract", "records_excluded_fulltext", "records_included", "works_included")}, "claims": len(res["synthesis"]["claims"]), "conflicts": res["conflicts"]["count"], "gaps": res["gaps"]["count"], "warnings": res["warnings"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
