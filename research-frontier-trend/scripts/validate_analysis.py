#!/usr/bin/env python3
"""Gate analysis.json against corpus.json + deterministic stats.

Exit code 0 only when RESULT: PASS. Every numeric claim is recomputed; every gap claim
needs scope + existing-work exclusion evidence; every representative needs non-citation
criteria; every evidence ref must resolve to a block or case.json pointer.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import norm_text, read_json, read_text, verify_ref, write_json  # noqa: E402
from trend_stats import ALLOWED_CLAIM_KINDS, build_stats, build_view, check_claims, load_inputs  # noqa: E402

CRITERIA = {"first_topic", "method_originality", "dataset_or_benchmark", "review_of_stage", "long_tail",
            "high_citation", "boundary_shift", "other_non_citation"}
NON_CITATION = CRITERIA - {"high_citation"}
GAP_TYPES = {"unanswered_question", "method_limitation", "conflict_unresolved", "evidence_absence"}
EXHAUST = {"bounded", "exhaustive", "unknown"}
CONF = {"low", "medium", "high"}
GLOBAL_OVERCLAIM = re.compile(
    r"完全空白|完全未被?研究|无人研究|从未被?研究|尚无任何研究|全球首次|世界首次|国际首次|"
    r"no one has (?:ever )?(?:studied|examined|investigated)|completely unstudied|world[- ]first", re.I)
SOFT_OVERCLAIM = re.compile(
    r"尚无研究|没有研究|尚未研究|未曾研究|研究空白|无人涉足|未探索|未开垦|空白领域|"
    r"no studies|has not been studied|have not been studied|not been studied|unexplored|first to (?:study|report|introduce)|首次(?:研究|提出|报道)", re.I)
SCOPE_WORDS = re.compile(r"检索|范围|所给|提供|材料|文献集|语料|bounded|scope|supplied|provided|corpus|retrieval|search", re.I)


def _err(errors, code, msg, where=""):
    errors.append({"code": code, "msg": msg, "where": where})


def run_validation(work):
    work = Path(work)
    errors, warnings = [], []
    corpus, analysis, manifest, blocks = load_inputs(work)
    if not corpus.get("records"):
        _err(errors, "E_CORPUS", "corpus.json missing or empty; run extract_corpus.py first")
        return {"ok": False, "errors": errors, "warnings": warnings}
    view = build_view(corpus, analysis or {})
    stats = build_stats(corpus, analysis or {}, view)
    if analysis is None:
        _err(errors, "E_ANALYSIS_MISSING", "analysis.json not found; write it per reference/analysis_schema.md")
        return {"ok": False, "errors": errors, "warnings": warnings, "stats": stats}
    if not isinstance(analysis, dict):
        _err(errors, "E_STRUCTURE", "analysis.json must be an object")
        return {"ok": False, "errors": errors, "warnings": warnings, "stats": stats}

    case_obj = read_json(manifest.get("case_path"), None) if manifest.get("case_path") else None
    rec_ids = {r["record_id"] for r in (corpus.get("records") or [])}
    included_ids = {r["record_id"] for r in view["records"]}

    def ref_ok(ref, where, code="E_REF"):
        ok, detail = verify_ref(ref, work, case_obj)
        if not ok:
            _err(errors, code, f"unresolved evidence ref {ref!r}: {detail}", where)
        return ok

    # --- case id
    cid = analysis.get("case_id")
    if manifest.get("case_id") and str(cid) != str(manifest.get("case_id")):
        _err(errors, "E_CASE_ID", f"analysis.case_id={cid!r} != manifest case_id={manifest.get('case_id')!r}", "case_id")
    if not cid:
        _err(errors, "E_CASE_ID", "analysis.case_id missing", "case_id")

    # --- research question / scope
    rq = str(analysis.get("research_question") or "").strip()
    if len(norm_text(rq)) < 10:
        _err(errors, "E_RQ", "research_question missing or too short (>=10 chars, specific and answerable)", "research_question")
    scope = analysis.get("scope")
    if not isinstance(scope, dict):
        _err(errors, "E_SCOPE", "scope object missing (sources/date_range/inclusion_rules/exclusion_rules)", "scope")
    else:
        for k in ("sources", "date_range"):
            if not str(scope.get(k) or "").strip():
                _err(errors, "E_SCOPE", f"scope.{k} missing", f"scope.{k}")
        for k in ("inclusion_rules", "exclusion_rules"):
            v = scope.get(k)
            if not (isinstance(v, list) and len(v) >= 1 and all(str(x).strip() for x in v)):
                _err(errors, "E_SCOPE", f"scope.{k} must be a non-empty list of rules", f"scope.{k}")
        if not str(scope.get("search_note") or "").strip():
            warnings.append({"code": "W_SCOPE_NOTE", "msg": "scope.search_note empty: explain how sources were obtained", "where": "scope"})

    # --- time basis
    tb = analysis.get("time_basis")
    observed_fields = set()
    for r in (corpus.get("records") or []):
        observed_fields.update((r.get("years") or {}).keys())
    if not isinstance(tb, dict):
        _err(errors, "E_TIME_BASIS", "time_basis object missing (primary_field/rationale/caveats)", "time_basis")
    else:
        pf = tb.get("primary_field") or "year"
        if observed_fields and pf not in observed_fields and pf != "year":
            _err(errors, "E_TIME_BASIS", f"primary_field={pf!r} not observed in records (observed: {sorted(observed_fields)})", "time_basis.primary_field")
        if not str(tb.get("rationale") or "").strip():
            _err(errors, "E_TIME_BASIS", "time_basis.rationale missing", "time_basis.rationale")
        cav = tb.get("caveats")
        if not (isinstance(cav, list) and len(cav) >= 1 and all(str(x).strip() for x in cav)):
            _err(errors, "E_TIME_BASIS", "time_basis.caveats must be a non-empty list (data口径 impact)", "time_basis.caveats")
    # mention alt year fields if they change counts
    for d in stats.get("year_field_discrepancies") or []:
        if (d.get("moved_records") or d.get("years_with_different_counts")):
            blob = norm_text(json.dumps(tb or {}, ensure_ascii=False) + " " + json.dumps(scope or {}, ensure_ascii=False))
            if d["field"] not in blob:
                warnings.append({"code": "W_YEAR_FIELD_DISCREPANCY",
                                 "msg": f"alternate year field '{d['field']}' moves {len(d['moved_records'])} records; mention it in time_basis",
                                 "where": "time_basis"})

    # --- term map duplicate / conflict
    raw_map = analysis.get("term_map") or {}
    if not isinstance(raw_map, dict):
        _err(errors, "E_STRUCTURE", "term_map must be an object canonical -> [variants]", "term_map")
        raw_map = {}
    seen_variant = {}
    for canon, variants in raw_map.items():
        vs = variants if isinstance(variants, list) else [variants]
        for v in [canon] + [str(x) for x in vs]:
            k = re.sub(r"\s+", " ", norm_text(v).lower())
            if k in seen_variant and seen_variant[k] != canon:
                _err(errors, "E_TERM_MAP_DUP", f"term {v!r} mapped to both {seen_variant[k]!r} and {canon!r}", "term_map")
            seen_variant[k] = canon
    for t in (analysis.get("ignore_terms") or []):
        k = re.sub(r"\s+", " ", norm_text(t).lower())
        if k in seen_variant:
            _err(errors, "E_TERM_CONFLICT", f"term {t!r} is both in term_map and ignore_terms", "ignore_terms")
    if not raw_map:
        warnings.append({"code": "W_NO_TERM_MAP", "msg": "term_map empty: synonyms/drift are not normalised", "where": "term_map"})

    # --- excluded records
    for item in analysis.get("excluded_records") or []:
        rid = item.get("record_id") if isinstance(item, dict) else str(item)
        reason = (item.get("reason") if isinstance(item, dict) else "") or ""
        if rid not in rec_ids:
            _err(errors, "E_EXCLUDED_RECORD", f"excluded_records references unknown record {rid!r}", "excluded_records")
        elif len(str(reason).strip()) < 5:
            _err(errors, "E_EXCLUDED_REASON", f"excluded record {rid!r} needs a reason (>=5 chars)", "excluded_records")

    # --- annotations
    anns = analysis.get("record_annotations") or {}
    if not isinstance(anns, dict):
        _err(errors, "E_STRUCTURE", "record_annotations must be an object record_id -> {...}", "record_annotations")
        anns = {}
    for rid, ann in anns.items():
        if rid not in rec_ids:
            _err(errors, "E_ANNOTATION_RECORD", f"record_annotations references unknown record {rid!r}", f"record_annotations.{rid}")
            continue
        if not isinstance(ann, dict):
            _err(errors, "E_STRUCTURE", f"annotation for {rid} must be an object", f"record_annotations.{rid}")
            continue
        ev = ann.get("evidence")
        if isinstance(ev, dict):
            for k, ref in ev.items():
                ref_ok(ref, f"record_annotations.{rid}.evidence.{k}", "E_ANNOTATION_EVIDENCE")
        elif ev:
            ref_ok(ev, f"record_annotations.{rid}.evidence", "E_ANNOTATION_EVIDENCE")

    # --- periods
    periods = [p for p in (analysis.get("periods") or []) if isinstance(p, dict)]
    years = sorted({r["year"] for r in view["records"] if r.get("year")})
    if not periods:
        _err(errors, "E_PERIODS", "periods[] missing: at least one period with start/end/label/rationale is required", "periods")
    else:
        clean = []
        for i, p in enumerate(periods):
            try:
                s, e = int(p.get("start")), int(p.get("end"))
            except Exception:
                _err(errors, "E_PERIOD_BOUNDS", f"period {p.get('id')} start/end must be integers", f"periods[{i}]")
                continue
            if s > e:
                _err(errors, "E_PERIOD_BOUNDS", f"period {p.get('id')} start> end", f"periods[{i}]")
            if len(str(p.get("label") or "").strip()) < 2:
                _err(errors, "E_PERIOD_LABEL", f"period {p.get('id')} needs a label", f"periods[{i}]")
            if len(str(p.get("rationale") or "").strip()) < 5:
                _err(errors, "E_PERIOD_RATIONALE", f"period {p.get('id')} needs a rationale (why these boundaries)", f"periods[{i}]")
            clean.append((i, p, s, e))
        for j in range(1, len(clean)):
            _, pa, sa, ea = clean[j - 1]
            _, pb, sb, eb = clean[j]
            if sb <= ea:
                _err(errors, "E_PERIOD_OVERLAP", f"periods {pa.get('id')} and {pb.get('id')} overlap", "periods")
            elif sb != ea + 1:
                _err(errors, "E_PERIOD_GAP", f"periods {pa.get('id')} (end {ea}) and {pb.get('id')} (start {sb}) leave a year gap", "periods")
        if clean and years:
            if clean[0][2] > years[0] or clean[-1][3] < years[-1]:
                _err(errors, "E_PERIODS_COVERAGE",
                     f"periods do not cover the record span {years[0]}..{years[-1]} (periods {clean[0][2]}..{clean[-1][3]})", "periods")
            for _, p, s, e in clean:
                if not any(s <= y <= e for y in years):
                    _err(errors, "E_PERIOD_NO_RECORDS", f"period {p.get('id')} ({s}-{e}) contains no dated record", "periods")
        if len(years) >= 4 and stats["coverage"]["n_dated"] >= 6 and len(periods) < 2:
            _err(errors, "E_PERIODS_MIN", f"{len(years)} distinct years and {stats['coverage']['n_dated']} records need >=2 periods", "periods")
        if len(periods) > 6:
            warnings.append({"code": "W_PERIODS_MANY", "msg": "more than 6 periods with a small corpus: boundaries may not be supportable", "where": "periods"})

    # --- representative works
    stages = analysis.get("representative_stages") or []
    if not isinstance(stages, list) or not stages:
        _err(errors, "E_REP_MISSING", "representative_stages[] missing", "representative_stages")
        stages = []
    period_ids = [str(p.get("id")) for p in periods if isinstance(p, dict)]
    stage_ids = [str(s.get("stage_id")) for s in stages if isinstance(s, dict)]
    for pid in period_ids:
        if pid not in stage_ids:
            _err(errors, "E_REP_STAGE_MISSING", f"no representative stage for period {pid}", "representative_stages")
    cand_by_stage = {st["stage_id"]: st for st in stats.get("representative_stages") or []}
    all_criteria = set()
    any_long_tail = False
    for i, st in enumerate(stages):
        if not isinstance(st, dict):
            _err(errors, "E_STRUCTURE", f"representative_stages[{i}] must be an object", "representative_stages")
            continue
        sid = str(st.get("stage_id"))
        cand = cand_by_stage.get(sid)
        if cand is None:
            _err(errors, "E_REP_STAGE_UNKNOWN", f"stage_id {sid!r} not in periods", "representative_stages")
        if len(str(st.get("coverage_note") or "").strip()) < 8:
            _err(errors, "E_REP_COVERAGE_NOTE", f"stage {sid}: coverage_note required (which parts of the stage are covered / not covered)", "representative_stages")
        reps = st.get("representatives") or []
        if not isinstance(reps, list) or not reps:
            _err(errors, "E_REP_EMPTY", f"stage {sid}: at least one representative is required", "representative_stages")
            continue
        cand_ids = {c["record_id"] for c in (cand["candidates"] if cand else [])}
        for j, rep in enumerate(reps):
            if not isinstance(rep, dict):
                _err(errors, "E_STRUCTURE", f"stage {sid} representative[{j}] must be an object", "representative_stages")
                continue
            rid = str(rep.get("record_id") or "")
            if rid not in rec_ids:
                _err(errors, "E_REP_RECORD_UNKNOWN", f"stage {sid}: unknown record {rid!r}", "representative_stages")
                continue
            if cand is not None and cand_ids and rid not in cand_ids:
                _err(errors, "E_REP_OUT_OF_STAGE", f"stage {sid}: record {rid} is not inside {cand['start']}-{cand['end']}", "representative_stages")
            reasons = rep.get("reasons") or rep.get("reason") or []
            if isinstance(reasons, str):
                reasons = [reasons]
            if not reasons or any(len(str(x).strip()) < 12 for x in reasons):
                _err(errors, "E_REP_REASON", f"stage {sid}: record {rid} needs a concrete reason (>=12 chars, what it contributed)", "representative_stages")
            crit = rep.get("criteria") or []
            if not isinstance(crit, list):
                crit = [crit]
            bad = [c for c in crit if c not in CRITERIA]
            if bad:
                _err(errors, "E_REP_CRITERIA", f"stage {sid}: unknown criteria {bad} (allowed: {sorted(CRITERIA)})", "representative_stages")
            if len(set(crit)) < 2:
                _err(errors, "E_REP_CRITERIA", f"stage {sid}: record {rid} needs >=2 selection criteria", "representative_stages")
            if not (set(crit) & NON_CITATION):
                _err(errors, "E_REP_ONLY_CITATION", f"stage {sid}: record {rid} selected on citation only; add a non-citation criterion", "representative_stages")
            all_criteria.update(crit)
            if set(crit) & {"long_tail", "method_originality", "first_topic", "boundary_shift"}:
                any_long_tail = True
            # citation rank: a rep that is top-cited only is questionable
            if cand:
                cinfo = next((c for c in cand["candidates"] if c["record_id"] == rid), None)
                if cinfo and cand.get("citations_available") and cinfo["is_top_cited"] and set(crit) <= {"high_citation"}:
                    _err(errors, "E_REP_CITATION_ONLY", f"stage {sid}: record {rid} chosen as top-cited only", "representative_stages")
    if stages and not any_long_tail:
        _err(errors, "E_REP_LONG_TAIL", "no representative anywhere uses a long-tail/first/method/boundary criterion: citation-only selection", "representative_stages")
    if stages and not any(set(s.get("criteria") or []) - {"high_citation"}
                          for st in stages if isinstance(st, dict)
                          for s in (st.get("representatives") or []) if isinstance(s, dict)):
        warnings.append({"code": "W_REP_LONG_TAIL", "msg": "no non-citation criteria recorded", "where": "representative_stages"})

    # --- gaps
    gaps = analysis.get("gaps") or []
    if not isinstance(gaps, list) or len(gaps) < 1:
        _err(errors, "E_GAPS", "gaps[] missing: at least one bounded gap claim with exclusion evidence", "gaps")
        gaps = []
    for i, g in enumerate(gaps):
        if not isinstance(g, dict):
            _err(errors, "E_STRUCTURE", f"gaps[{i}] must be an object", "gaps")
            continue
        gid = str(g.get("gap_id") or f"gaps[{i}]")
        if g.get("type") not in GAP_TYPES:
            _err(errors, "E_GAP_TYPE", f"{gid}: type must be one of {sorted(GAP_TYPES)}", "gaps")
        stmt = str(g.get("statement") or "").strip()
        if len(stmt) < 15:
            _err(errors, "E_GAP_STATEMENT", f"{gid}: statement missing/too short", "gaps")
        gs = g.get("scope")
        if not isinstance(gs, dict):
            _err(errors, "E_GAP_SCOPE", f"{gid}: scope object (sources/date_range/query_or_selection) missing", "gaps")
        else:
            for k in ("sources", "date_range", "query_or_selection"):
                if not str(gs.get(k) or "").strip():
                    _err(errors, "E_GAP_SCOPE", f"{gid}: gap.scope.{k} missing", "gaps")
        checked = g.get("existing_work_checked") or []
        if not isinstance(checked, list) or not checked:
            _err(errors, "E_GAP_EXISTING", f"{gid}: existing_work_checked[] required (which works were checked and what they cover)", "gaps")
            checked = []
        for j, cw in enumerate(checked):
            if not isinstance(cw, dict):
                _err(errors, "E_GAP_EXISTING", f"{gid}: existing_work_checked[{j}] must be an object", "gaps")
                continue
            rid = str(cw.get("record_id") or "")
            if rid not in rec_ids:
                _err(errors, "E_GAP_RECORD_UNKNOWN", f"{gid}: existing work {rid!r} not in corpus", "gaps")
            if not str(cw.get("covered") or cw.get("covered_what") or "").strip():
                _err(errors, "E_GAP_EXISTING", f"{gid}: existing_work_checked[{j}] needs 'covered' (what it covers)", "gaps")
        if len(str(g.get("why_not_covered") or "").strip()) < 12:
            _err(errors, "E_GAP_WHY", f"{gid}: why_not_covered missing/too short (the exclusion argument)", "gaps")
        ex = g.get("search_exhaustiveness")
        if ex not in EXHAUST:
            _err(errors, "E_GAP_EXHAUST", f"{gid}: search_exhaustiveness must be one of {sorted(EXHAUST)}", "gaps")
        if g.get("confidence") not in CONF:
            _err(errors, "E_GAP_CONFIDENCE", f"{gid}: confidence must be one of {sorted(CONF)}", "gaps")
        bn = str(g.get("boundary_note") or "").strip()
        if len(bn) < 8:
            _err(errors, "E_GAP_BOUNDARY", f"{gid}: boundary_note missing (state that this is relative to the searched scope)", "gaps")
        elif not SCOPE_WORDS.search(bn):
            warnings.append({"code": "W_GAP_BOUNDARY", "msg": f"{gid}: boundary_note should state the searched scope", "where": "gaps"})
        if GLOBAL_OVERCLAIM.search(stmt) or GLOBAL_OVERCLAIM.search(bn):
            _err(errors, "E_GAP_OVERCLAIM", f"{gid}: global absence claim ('无人研究/完全空白') is never supportable from one corpus", "gaps")
        if ex != "exhaustive" and SOFT_OVERCLAIM.search(stmt):
            _err(errors, "E_GAP_OVERCLAIM", f"{gid}: statement claims absence but search_exhaustiveness={ex}; say 'within the supplied corpus' or set exhaustive with evidence", "gaps")
        refs = g.get("evidence_refs") or []
        if not isinstance(refs, list) or not refs:
            _err(errors, "E_GAP_REFS", f"{gid}: evidence_refs[] required (block or case.json pointers)", "gaps")
        else:
            for ref in refs:
                ref_ok(ref, f"gaps[{gid}].evidence_refs", "E_GAP_REFS")

    # --- conflicts
    for i, c in enumerate(analysis.get("conflicts") or []):
        if not isinstance(c, dict):
            _err(errors, "E_STRUCTURE", f"conflicts[{i}] must be an object", "conflicts")
            continue
        cid2 = c.get("topic") or f"conflicts[{i}]"
        for k in ("claim_a", "claim_b", "resolution"):
            if len(str(c.get(k) or "").strip()) < 6:
                _err(errors, "E_CONFLICT", f"{cid2}: {k} missing/too short", "conflicts")
        rids = c.get("records") or []
        if not rids:
            _err(errors, "E_CONFLICT", f"{cid2}: records[] required (which records disagree)", "conflicts")
        for rid in rids:
            if rid not in rec_ids:
                _err(errors, "E_CONFLICT", f"{cid2}: unknown record {rid!r}", "conflicts")
        refs = c.get("evidence_refs") or []
        if not refs:
            _err(errors, "E_CONFLICT_REFS", f"{cid2}: evidence_refs[] required", "conflicts")
        for ref in refs:
            ref_ok(ref, f"conflicts[{i}].evidence_refs", "E_CONFLICT_REFS")

    # --- claims
    claims = analysis.get("claims") or []
    if not isinstance(claims, list) or len(claims) < 3:
        _err(errors, "E_CLAIMS_MIN", "claims[] needs >=3 numeric claims (e.g. year_count, growth_delta, topic_count, topic_first_year)", "claims")
        claims = []
    kinds = set()
    for i, cl in enumerate(claims):
        if not isinstance(cl, dict):
            _err(errors, "E_STRUCTURE", f"claims[{i}] must be an object", "claims")
            continue
        cid3 = cl.get("claim_id") or f"claims[{i}]"
        kind = cl.get("kind")
        if kind not in ALLOWED_CLAIM_KINDS:
            _err(errors, "E_CLAIM_KIND", f"{cid3}: kind {kind!r} not supported (allowed: {ALLOWED_CLAIM_KINDS})", "claims")
            continue
        kinds.add(kind)
        if not str(cl.get("text") or "").strip():
            _err(errors, "E_CLAIM_TEXT", f"{cid3}: text missing", "claims")
        refs = cl.get("evidence_refs") or []
        if not refs:
            _err(errors, "E_CLAIM_REFS", f"{cid3}: evidence_refs[] required", "claims")
        else:
            for ref in refs:
                ref_ok(ref, f"claims[{cid3}].evidence_refs", "E_CLAIM_REFS")
    if claims:
        if not (kinds & {"year_count", "growth_delta", "coverage_years", "period_count", "total_records"}):
            _err(errors, "E_CLAIMS_COVERAGE", "claims need at least one time-trend kind (year_count/growth_delta/coverage_years/period_count/total_records)", "claims")
        if not (kinds & {"topic_count", "topic_first_year", "topic_last_year", "topic_period_count", "topic_share"}):
            _err(errors, "E_CLAIMS_COVERAGE", "claims need at least one topic-evolution kind (topic_count/topic_first_year/topic_last_year/topic_period_count/topic_share)", "claims")
    checks = check_claims(stats, analysis)
    for chk in checks:
        if not chk["match"]:
            _err(errors, "E_CLAIM_VALUE",
                 f"{chk['claim_id']}: declared value {chk['declared']!r} != recomputed {chk['computed']!r} "
                 f"(kind={chk['kind']}, params={chk['params']})", "claims")

    # --- facts / inference / unknown separation
    fi = analysis.get("facts_vs_inference")
    if not isinstance(fi, dict):
        _err(errors, "E_FACTS_INFERENCE", "facts_vs_inference object missing (facts/inferences/unknowns lists)", "facts_vs_inference")
    else:
        for k in ("facts", "inferences", "unknowns"):
            v = fi.get(k)
            if not (isinstance(v, list) and len(v) >= 1 and all(str(x).strip() for x in v)):
                _err(errors, "E_FACTS_INFERENCE", f"facts_vs_inference.{k} must be a non-empty list", "facts_vs_inference")

    # --- limitations / run notes
    lim = analysis.get("limitations")
    if not (isinstance(lim, list) and lim):
        _err(errors, "E_LIMITATIONS", "limitations[] required (at least one honest boundary)", "limitations")
    rn = analysis.get("run_notes")
    if isinstance(rn, dict) and rn.get("partial"):
        warnings.append({"code": "W_PARTIAL", "msg": f"run_notes.partial=true: {rn.get('reason') or 'state what is unfinished'}", "where": "run_notes"})

    # --- warnings from stats
    for n in stats.get("notes") or []:
        warnings.append({"code": "W_STATS_NOTE", "msg": n, "where": "stats"})
    result = {"ok": not errors, "errors": errors, "warnings": warnings,
              "n_claims": len(claims), "n_claims_matched": sum(1 for c in checks if c["match"]),
              "n_gaps": len(gaps), "n_stages": len(stages),
              "stats_digest": {"year_counts": stats.get("year_counts"),
                               "periods": [(p["id"], p["count"]) for p in stats.get("periods") or []],
                               "topics": {t: {"total": v["total"], "status": v["status"]}
                                          for t, v in (stats.get("topics") or {}).items()}}}
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    work = Path(a.work)
    res = run_validation(work)
    write_json(work / "validation.json", res)
    if res.get("ok"):
        print(f"RESULT: PASS (0 errors, {len(res.get('warnings') or [])} warnings; "
              f"claims {res.get('n_claims_matched')}/{res.get('n_claims')}; gaps {res.get('n_gaps')}; stages {res.get('n_stages')})")
    else:
        print(f"RESULT: FAIL ({len(res.get('errors') or [])} errors, {len(res.get('warnings') or [])} warnings)")
        for e in res.get("errors") or []:
            print(f"ERROR {e['code']} [{e.get('where')}] {e['msg']}")
    for w in res.get("warnings") or []:
        print(f"WARN {w['code']} [{w.get('where')}] {w['msg']}")
    sys.exit(0 if res.get("ok") else 1)


if __name__ == "__main__":
    main()
