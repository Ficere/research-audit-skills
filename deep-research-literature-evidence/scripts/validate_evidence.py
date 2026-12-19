#!/usr/bin/env python3
"""Hard gate for the deep-research analysis before assembling deliverables.

Usage:
    python3 scripts/validate_evidence.py --work /app/work

Reads case_brief.json, extracted/records.json, extracted/documents.json and the
agent-authored analysis.json in <work>. Checks D01-D15 (see reference/schema.md):
  D01 analysis structure / required keys
  D02 subquestions (ids, types, dependencies, no cycles)
  D03 prospective search plan (pre-registered protocol, criteria, queries cover
      every subquestion, order, scope, stop condition, query dependencies)
  D04 screening completeness (every record exactly once, criterion + reason)
  D05 exact-source evidence: source exists, quote verbatim in the located block/page
  D06 evidence linkage (claim/subquestion/included record/source consistency)
  D07 claims (evidence links, support directions, key numbers appear in quotes)
  D08 conflicts (both sides, resolution stance + reasoning/bounds)
  D09 synthesis covers every subquestion
  D10 gaps (type evidence_gap/search_gap, specific statement + grounding basis)
  D11 proposal bounded by every case constraint + linked claims + not_claimed
  D12 every included record is used by at least one evidence item
  D13 every source is accounted for (used, excluded records, or sources_not_used)
  D14 honesty: no evidence-source id mismatches, no fabricated records/claims
  D15 output_contract keys noted (informational)

Importable: validate_analysis(work) -> dict(errors, warnings, checks, ok, stats).
"""
from __future__ import annotations

import argparse
import html
import json
import re
from pathlib import Path

from common import load_json, normalize_space, save_json

VALID_SQ_TYPES = {"effect", "mechanism", "method", "comparison", "scope", "time",
                  "feasibility", "prevalence", "other"}
VALID_DIRECTIONS = {"supports", "contradicts", "context"}
VALID_STRENGTH = {"high", "medium", "low"}
VALID_CLAIM_STATUS = {"supported", "partially_supported", "contested", "unsupported"}
VALID_CLAIM_TYPES = {"fact", "inference", "uncertain"}
VALID_SYNTH_STATUS = {"answered", "partially_answered", "no_evidence"}
VALID_GAP_TYPES = {"evidence_gap", "search_gap"}
VALID_RESOLUTION = {"reconciled_by_scope", "supports_majority", "contradicts_majority",
                    "unresolved_bounded"}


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
    """Return (mode, error). mode in exact/loose."""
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


def _norm(s) -> str:
    # keep unicode word characters (Chinese constraints); drop spaces/punctuation/case
    return re.sub(r"[\W_]+", "", norm_ws(s).lower())


def _criterion_matches(entry: str, criteria: list[str]) -> bool:
    if not criteria:
        return True
    e = _norm(entry)
    for c in criteria:
        nc = _norm(c)
        if not nc:
            continue
        if e and (e in nc or nc in e or e[:8] == nc[:8]):
            return True
    return False


def validate_analysis(work: Path) -> dict:
    work = Path(work)
    errors: list[str] = []
    warnings: list[str] = []
    checks: list[dict] = []

    def check(cid: str, ok: bool, msg: str, severity: str = "error"):
        checks.append({"id": cid, "ok": bool(ok), "message": msg, "severity": severity})
        if not ok:
            (errors if severity == "error" else warnings).append(f"{cid}: {msg}")

    brief = load_json(work / "case_brief.json") or {}
    records = load_json(work / "extracted" / "records.json", default=[]) or []
    docs = load_json(work / "extracted" / "documents.json", default=[]) or []
    analysis = load_json(work / "analysis.json")
    rec_by_id = {r["record_id"]: r for r in records}
    doc_ids = {d["source_id"] for d in docs}

    required = ["subquestions", "search_plan", "screening", "evidence", "claims",
                "synthesis", "conflicts", "gaps", "proposal"]
    missing_keys = [k for k in required if not isinstance(analysis, dict) or k not in analysis]
    check("D01", isinstance(analysis, dict) and not missing_keys,
          f"analysis.json present with required keys (missing={missing_keys})")
    if not isinstance(analysis, dict):
        return {"errors": errors, "warnings": warnings, "checks": checks, "ok": False,
                "stats": {}}

    sqs = analysis.get("subquestions") or []
    queries = (analysis.get("search_plan") or {}).get("queries") or []
    protocol = (analysis.get("search_plan") or {}).get("protocol") or {}
    screening = analysis.get("screening") or {}
    decisions = screening.get("decisions") or []
    evidence = analysis.get("evidence") or []
    claims = analysis.get("claims") or []
    synthesis = analysis.get("synthesis") or []
    conflicts = analysis.get("conflicts") or []
    gaps = analysis.get("gaps") or []
    proposal = analysis.get("proposal") or {}

    sq_ids = [str(q.get("id")) for q in sqs]
    q_ids = [str(q.get("id")) for q in queries]
    ev_ids = [str(e.get("evidence_id")) for e in evidence]
    cl_ids = [str(c.get("claim_id")) for c in claims]
    gap_ids = [str(g.get("gap_id")) for g in gaps]
    conf_ids = [str(c.get("conflict_id")) for c in conflicts]

    # D02 subquestions --------------------------------------------------------
    d02 = []
    if not sqs:
        d02.append("no subquestions")
    if len(set(sq_ids)) != len(sq_ids) or "" in sq_ids:
        d02.append("subquestion ids empty or duplicated")
    for q in sqs:
        if not normalize_space(q.get("text")) or len(normalize_space(q.get("text"))) < 8:
            d02.append(f"{q.get('id')}: text missing/too short")
        if q.get("type") not in VALID_SQ_TYPES:
            d02.append(f"{q.get('id')}: invalid type {q.get('type')!r}")
    for q in sqs:
        for dep in q.get("depends_on", []) or []:
            if dep not in sq_ids:
                d02.append(f"{q.get('id')}: unknown dependency {dep}")
            if dep == q.get("id"):
                d02.append(f"{q.get('id')}: self dependency")
    # cycle detection
    seen, stack = set(), set()

    def visit(n, adj):
        if n in stack:
            return True
        if n in seen:
            return False
        seen.add(n)
        stack.add(n)
        for m in adj.get(n, []):
            if visit(m, adj):
                return True
        stack.discard(n)
        return False

    adj = {str(q.get("id")): [d for d in (q.get("depends_on") or [])] for q in sqs}
    if any(visit(n, adj) for n in adj):
        d02.append("dependency cycle in subquestions")
    check("D02", not d02, f"subquestions: {len(sqs)} valid with acyclic dependencies"
          + (f"; issues={d02[:6]}" if d02 else ""))

    # D03 search plan ---------------------------------------------------------
    d03 = []
    if not queries:
        d03.append("no search queries")
    if protocol.get("pre_registered") is not True:
        d03.append("protocol.pre_registered must be true (prospective protocol)")
    if not normalize_space(protocol.get("screening_stage")):
        d03.append("protocol.screening_stage missing")
    inc = (screening.get("criteria") or {}).get("inclusion") or []
    exc = (screening.get("criteria") or {}).get("exclusion") or []
    if not inc and not (brief.get("criteria", {}) or {}).get("inclusion"):
        d03.append("no inclusion criteria (analysis.screening.criteria or case.json)")
    if not exc and not (brief.get("criteria", {}) or {}).get("exclusion"):
        d03.append("no exclusion criteria")
    if len(set(q_ids)) != len(q_ids) or "" in q_ids:
        d03.append("query ids empty or duplicated")
    q_adj = {}
    for q in queries:
        qid = q.get("id")
        if not normalize_space(q.get("query")):
            d03.append(f"{qid}: query text empty")
        if not normalize_space(q.get("scope")) and not normalize_space(q.get("sources")) \
                and not normalize_space(q.get("database")):
            d03.append(f"{qid}: scope/database empty")
        if not normalize_space(q.get("stop_condition")) and not normalize_space(
                q.get("stopping_rule")):
            d03.append(f"{qid}: stop_condition empty")
        if q.get("subquestion_id") not in sq_ids:
            d03.append(f"{qid}: unknown subquestion {q.get('subquestion_id')}")
        q_adj[qid] = list(q.get("depends_on") or [])
        for dep in q_adj[qid]:
            if dep not in q_ids:
                d03.append(f"{qid}: unknown query dependency {dep}")
    covered = {q.get("subquestion_id") for q in queries}
    uncovered = [q for q in sq_ids if q not in covered]
    if uncovered:
        d03.append(f"subquestions without a query: {uncovered}")
    seen.clear()
    stack.clear()
    if any(visit(n, q_adj) for n in q_adj):
        d03.append("dependency cycle in queries")
    check("D03", not d03, f"search plan: {len(queries)} queries cover {len(sqs)} subquestions"
          + (f"; issues={d03[:8]}" if d03 else ""))

    # D04 screening -----------------------------------------------------------
    d04 = []
    crit_in = inc or (brief.get("criteria", {}) or {}).get("inclusion", [])
    crit_ex = exc or (brief.get("criteria", {}) or {}).get("exclusion", [])
    dec_ids = [str(x.get("record_id")) for x in decisions]
    missing_dec = sorted(set(rec_by_id) - set(dec_ids))
    extra_dec = sorted(set(dec_ids) - set(rec_by_id))
    dup_dec = sorted({x for x in dec_ids if dec_ids.count(x) > 1})
    if missing_dec:
        d04.append(f"records without screening decision: {missing_dec}")
    if extra_dec:
        d04.append(f"screening references unknown records: {extra_dec}")
    if dup_dec:
        d04.append(f"duplicate screening decisions: {dup_dec}")
    included = set()
    for x in decisions:
        rid, dec = x.get("record_id"), x.get("decision")
        if dec not in ("include", "exclude"):
            d04.append(f"{rid}: decision must be include/exclude")
        if not normalize_space(x.get("reason")):
            d04.append(f"{rid}: reason missing")
        if not x.get("criterion"):
            d04.append(f"{rid}: criterion missing")
        elif dec == "exclude" and crit_ex and not _criterion_matches(x.get("criterion"), crit_ex):
            d04.append(f"{rid}: exclude criterion {x.get('criterion')!r} not in exclusion criteria")
        elif dec == "include" and crit_in and not _criterion_matches(x.get("criterion"), crit_in):
            d04.append(f"{rid}: include criterion {x.get('criterion')!r} not in inclusion criteria")
        if dec == "include":
            included.add(rid)
    if not included:
        d04.append("no record included")
    check("D04", not d04,
          f"screening: {len(decisions)} decisions for {len(records)} records, "
          f"{len(included)} included, {sum(1 for x in decisions if x.get('decision') == 'exclude')} excluded"
          + (f"; issues={d04[:8]}" if d04 else ""))

    # D05 quotes --------------------------------------------------------------
    d05, modes = [], {}
    for e in evidence:
        eid = e.get("evidence_id")
        sid = e.get("source_id")
        if not sid and e.get("record_id"):
            sid = (rec_by_id.get(e.get("record_id")) or {}).get("source_id", "")
        if sid not in doc_ids:
            d05.append(f"{eid}: unknown/empty source_id {sid!r}")
            continue
        mode, err = find_quote(docs, sid, e.get("quote"), e.get("locator"))
        if err:
            d05.append(f"{eid}: {err}")
        else:
            modes[eid] = mode
    check("D05", not d05,
          f"exact-source evidence: {len(evidence)} quotes located "
          f"(exact={sum(1 for m in modes.values() if m == 'exact')}, "
          f"normalized={sum(1 for m in modes.values() if m == 'loose')})"
          + (f"; issues={d05[:8]}" if d05 else ""))

    # D06 evidence linkage ----------------------------------------------------
    d06 = []
    if len(set(ev_ids)) != len(ev_ids) or "" in ev_ids:
        d06.append("evidence ids empty or duplicated")
    for e in evidence:
        eid = e.get("evidence_id")
        if e.get("claim_id") not in cl_ids:
            d06.append(f"{eid}: unknown claim_id {e.get('claim_id')}")
        if e.get("subquestion_id") not in sq_ids:
            d06.append(f"{eid}: unknown subquestion_id {e.get('subquestion_id')}")
        rid = e.get("record_id")
        if rid not in rec_by_id:
            d06.append(f"{eid}: unknown record_id {rid}")
        elif rid not in included:
            d06.append(f"{eid}: record {rid} was not screened as include")
        if rid and rid in rec_by_id and e.get("source_id"):
            rs = rec_by_id[rid].get("source_id")
            if rs and rs != e.get("source_id"):
                d06.append(f"{eid}: source {e.get('source_id')} != record source {rs}")
        if e.get("direction") not in VALID_DIRECTIONS:
            d06.append(f"{eid}: invalid direction {e.get('direction')!r}")
        if e.get("strength") not in VALID_STRENGTH:
            d06.append(f"{eid}: invalid strength {e.get('strength')!r}")
        if not normalize_space(e.get("paraphrase")):
            d06.append(f"{eid}: paraphrase missing")
    check("D06", not d06, f"evidence linkage valid for {len(evidence)} items"
          + (f"; issues={d06[:8]}" if d06 else ""))

    # D07 claims --------------------------------------------------------------
    d07 = []
    if len(set(cl_ids)) != len(cl_ids) or "" in cl_ids:
        d07.append("claim ids empty or duplicated")
    ev_by_id = {e.get("evidence_id"): e for e in evidence}
    for c in claims:
        cid = c.get("claim_id")
        if c.get("subquestion_id") not in sq_ids:
            d07.append(f"{cid}: unknown subquestion_id")
        if c.get("status") not in VALID_CLAIM_STATUS:
            d07.append(f"{cid}: invalid status {c.get('status')!r}")
        if c.get("claim_type") not in VALID_CLAIM_TYPES:
            d07.append(f"{cid}: claim_type must be fact/inference/uncertain")
        if not normalize_space(c.get("text")):
            d07.append(f"{cid}: text missing")
        eids = c.get("evidence_ids") or []
        if not eids:
            d07.append(f"{cid}: no evidence_ids")
        dirs = set()
        for eid in eids:
            e = ev_by_id.get(eid)
            if e is None:
                d07.append(f"{cid}: unknown evidence {eid}")
                continue
            if e.get("claim_id") != cid:
                d07.append(f"{cid}: evidence {eid} points to claim {e.get('claim_id')}")
            dirs.add(e.get("direction"))
        if c.get("status") in ("supported", "partially_supported") and "supports" not in dirs:
            d07.append(f"{cid}: status {c.get('status')} needs >=1 supporting evidence")
        if c.get("status") == "contested" and not (
                ("supports" in dirs and "contradicts" in dirs) or c.get("conflict_ids")):
            d07.append(f"{cid}: contested needs supporting+contradicting evidence or conflict_ids")
        for num in c.get("key_numbers", []) or []:
            n = norm_loose(num)
            quotes = " ".join(norm_loose(ev_by_id[e].get("quote")) for e in eids
                              if e in ev_by_id)
            if n and n not in quotes:
                d07.append(f"{cid}: key number {num!r} not found in linked quotes")
        for x in c.get("conflict_ids", []) or []:
            if x not in conf_ids:
                d07.append(f"{cid}: unknown conflict_id {x}")
    check("D07", not d07, f"claims: {len(claims)} with valid evidence links and numbers"
          + (f"; issues={d07[:8]}" if d07 else ""))

    # D08 conflicts -----------------------------------------------------------
    d08 = []
    if len(set(conf_ids)) != len(conf_ids) or "" in conf_ids:
        d08.append("conflict ids empty or duplicated")
    for x in conflicts:
        xid = x.get("conflict_id")
        if x.get("subquestion_id") not in sq_ids:
            d08.append(f"{xid}: unknown subquestion_id")
        eids = x.get("evidence_ids") or []
        valid_eids = set()
        for eid in eids:
            if eid not in ev_by_id:
                d08.append(f"{xid}: unknown evidence {eid}")
            else:
                valid_eids.add(eid)
        if len(valid_eids) < 2:
            d08.append(f"{xid}: needs >=2 distinct evidence items")
        # opposing positions are expressed through claim sides (supports vs contradicts)
        cids_conf = x.get("claim_ids") or []
        if len({c for c in cids_conf if c in cl_ids}) < 2:
            d08.append(f"{xid}: needs >=2 distinct claims on opposing sides")
        if not x.get("positions") or len(x.get("positions") or []) < 2:
            d08.append(f"{xid}: positions needs both sides")
        else:
            psides = {p.get("side") for p in x.get("positions", [])}
            if not ({"supports", "contradicts"} <= psides):
                d08.append(f"{xid}: positions must include supports and contradicts")
            for pos in x.get("positions", []):
                if pos.get("claim_id") and pos.get("claim_id") not in cl_ids:
                    d08.append(f"{xid}: position references unknown claim {pos.get('claim_id')}")
                if not normalize_space(pos.get("summary")):
                    d08.append(f"{xid}: position summary missing")
        if x.get("resolution") not in VALID_RESOLUTION:
            d08.append(f"{xid}: resolution must be one of {sorted(VALID_RESOLUTION)}")
        rt = normalize_space(x.get("resolution_text"))
        if len(rt) < 20:
            d08.append(f"{xid}: resolution_text missing/too short (need reasoning)")
        if x.get("resolution") == "unresolved_bounded" and len(normalize_space(
                x.get("bounds"))) < 10:
            d08.append(f"{xid}: unresolved_bounded requires explicit bounds")
        for cid in x.get("claim_ids", []) or []:
            if cid not in cl_ids:
                d08.append(f"{xid}: unknown claim_id {cid}")
    check("D08", not d08, f"conflicts: {len(conflicts)} with both sides + bounded resolution"
          + (f"; issues={d08[:8]}" if d08 else ""))

    # D09 synthesis -----------------------------------------------------------
    d09 = []
    syn_ids = [str(s.get("subquestion_id")) for s in synthesis]
    if sorted(syn_ids) != sorted(sq_ids):
        d09.append(f"synthesis must cover every subquestion exactly once "
                   f"(missing={sorted(set(sq_ids) - set(syn_ids))}, "
                   f"extra={sorted(set(syn_ids) - set(sq_ids))})")
    for s in synthesis:
        if s.get("status") not in VALID_SYNTH_STATUS:
            d09.append(f"{s.get('subquestion_id')}: invalid synthesis status")
        if not normalize_space(s.get("text")):
            d09.append(f"{s.get('subquestion_id')}: synthesis text missing")
        cids = s.get("claim_ids") or []
        if s.get("status") in ("answered", "partially_answered"):
            if not cids:
                d09.append(f"{s.get('subquestion_id')}: {s.get('status')} needs claim_ids")
            for c in cids:
                if c not in cl_ids:
                    d09.append(f"{s.get('subquestion_id')}: unknown claim {c}")
        if s.get("status") == "no_evidence":
            if not s.get("gap_ids"):
                d09.append(f"{s.get('subquestion_id')}: no_evidence needs gap_ids")
            for gid in s.get("gap_ids", []) or []:
                if gid not in gap_ids:
                    d09.append(f"{s.get('subquestion_id')}: unknown gap {gid}")
    check("D09", not d09, f"synthesis covers {len(sqs)} subquestions"
          + (f"; issues={d09[:8]}" if d09 else ""))

    # D10 gaps ----------------------------------------------------------------
    d10 = []
    generic = re.compile(r"(more research is needed|needs? further (study|research|investigation)|"
                         r"需要更多研究|尚需进一步(研究|探索)|有待进一步研究|尚存争议)", re.I)
    all_ids = set(sq_ids) | set(ev_ids) | set(q_ids) | set(rec_by_id) | set(doc_ids) \
              | set(gap_ids) | {"screening", "search_plan"}
    if len(set(gap_ids)) != len(gap_ids) or "" in gap_ids:
        d10.append("gap ids empty or duplicated")
    for g in gaps:
        gid = g.get("gap_id")
        if g.get("subquestion_id") not in sq_ids:
            d10.append(f"{gid}: unknown subquestion_id")
        if g.get("type") not in VALID_GAP_TYPES:
            d10.append(f"{gid}: type must be evidence_gap/search_gap")
        st = normalize_space(g.get("statement"))
        basis = normalize_space(g.get("basis"))
        if len(st) < 15:
            d10.append(f"{gid}: statement missing/too short")
        if len(basis) < 15:
            d10.append(f"{gid}: basis missing/too short (ground the gap)")
        if generic.search(st) and not re.search(r"(R\d|S\d|E\d|Q\d|SQ\d|G\d|20\d\d|"
                                                r"screening|query|search|仅|只有|手动|检索)",
                                                basis):
            d10.append(f"{gid}: generic gap statement without grounded basis")
        refs = [tok for tok in re.findall(r"[A-Za-z]+\d+", basis) if tok in all_ids]
        if g.get("type") == "evidence_gap" and not (g.get("linked_evidence_ids")
                                                   or g.get("linked_record_ids") or refs):
            d10.append(f"{gid}: evidence_gap needs linked evidence/record ids")
        if g.get("type") == "search_gap" and not (g.get("linked_query_ids")
                                                 or g.get("linked_record_ids") or refs):
            d10.append(f"{gid}: search_gap needs linked query/record ids")
        for eid in g.get("linked_evidence_ids", []) or []:
            if eid not in ev_ids:
                d10.append(f"{gid}: unknown linked evidence {eid}")
        for qid in g.get("linked_query_ids", []) or []:
            if qid not in q_ids:
                d10.append(f"{gid}: unknown linked query {qid}")
    check("D10", not d10, f"gaps: {len(gaps)} grounded evidence/search gaps"
          + (f"; issues={d10[:8]}" if d10 else ""))

    # D11 proposal ------------------------------------------------------------
    d11 = []
    actions = proposal.get("actions") or []
    if not actions or any(not normalize_space(a) for a in actions):
        d11.append("proposal.actions must be a non-empty list of concrete actions")
    pcids = proposal.get("evidence_claim_ids") or []
    if not pcids:
        d11.append("proposal.evidence_claim_ids missing")
    for c in pcids:
        if c not in cl_ids:
            d11.append(f"proposal references unknown claim {c}")
    if proposal.get("bounded") is not True:
        d11.append("proposal.bounded must be true")
    if not normalize_space(proposal.get("uncertainty")):
        d11.append("proposal.uncertainty missing")
    if not (proposal.get("not_claimed") or []):
        d11.append("proposal.not_claimed missing (state what is not claimed)")
    case_constraints = brief.get("constraints") or []
    pcons = proposal.get("constraints") or []
    for cc in case_constraints:
        ccn = _norm(cc)
        match = None
        for pc in pcons:
            pcn = _norm(pc.get("constraint", ""))
            if pcn and (pcn in ccn or ccn in pcn or pcn[:16] == ccn[:16]):
                match = pc
                break
        if match is None:
            d11.append(f"case constraint not addressed in proposal.constraints: {cc[:70]}")
        elif match.get("respected") is not True:
            d11.append(f"proposal marks constraint not respected (should not be proposed): "
                       f"{cc[:70]}")
        elif len(normalize_space(match.get("how"))) < 10:
            d11.append(f"constraint respected without explanation: {cc[:70]}")
    check("D11", not d11, f"proposal: bounded, {len(actions)} actions, "
          f"{len(pcids)} linked claims, {len(case_constraints)} constraints addressed"
          + (f"; issues={d11[:8]}" if d11 else ""))

    # D12 included records used ----------------------------------------------
    used_records = {e.get("record_id") for e in evidence}
    unused = sorted(included - used_records)
    check("D12", not unused, f"every included record has evidence (unused={unused})")

    # D13 sources accounted ---------------------------------------------------
    d13 = []
    sources_used = {e.get("source_id") for e in evidence}
    included_sources = {rec_by_id[r].get("source_id") for r in included if r in rec_by_id}
    not_used = {x.get("source_id"): x for x in (analysis.get("sources_not_used") or [])
                if isinstance(x, dict)}
    for s in brief.get("sources", []):
        sid = s["source_id"]
        if sid in sources_used or sid in not_used:
            if sid in not_used and not normalize_space(not_used[sid].get("reason")):
                d13.append(f"{sid}: sources_not_used needs a reason")
            continue
        if sid in included_sources:
            d13.append(f"{sid}: source of an included record but not used in evidence")
        elif not any(r.get("source_id") == sid for r in records):
            d13.append(f"{sid}: no record and not listed in sources_not_used")
        # sources with only excluded records are accounted by screening
    for e in evidence:
        if e.get("source_id") and e.get("source_id") not in doc_ids:
            d13.append(f"{e.get('evidence_id')}: unknown source {e.get('source_id')}")
    check("D13", not d13, f"sources accounted: {len(brief.get('sources', []))} sources"
          + (f"; issues={d13[:8]}" if d13 else ""))

    # D14 honesty -------------------------------------------------------------
    d14 = []
    if not normalize_space(analysis.get("research_question")) and not brief.get(
            "research_question"):
        d14.append("research_question missing in analysis.json/case.json")
    if analysis.get("research_question") and brief.get("research_question") and \
            _norm(analysis["research_question"]) != _norm(brief["research_question"]):
        d14.append("analysis.research_question differs from case.json research question")
    if analysis.get("limitations") is not None and not isinstance(
            analysis.get("limitations"), list):
        d14.append("limitations must be a list")
    check("D14", not d14, "honesty: research question matches case, limitations well-formed"
          + (f"; issues={d14[:5]}" if d14 else ""))

    # D15 contract keys -------------------------------------------------------
    keys = brief.get("output_contract_keys", [])
    check("D15", True, f"output_contract keys: {keys or '(none; assemble defaults)'}")

    stats = {
        "subquestions": len(sqs), "queries": len(queries), "records": len(records),
        "included": len(included), "excluded": len(decisions) - len(included),
        "evidence": len(evidence), "claims": len(claims), "conflicts": len(conflicts),
        "gaps": len(gaps), "quote_modes": modes,
        "sources": len(brief.get("sources", [])),
    }
    report = {"generated_at": __import__("common").now_iso(), "ok": not errors,
              "errors": errors, "warnings": warnings, "checks": checks, "stats": stats}
    save_json(work / "validation_report.json", report)
    return {"errors": errors, "warnings": warnings, "checks": checks, "ok": not errors,
            "stats": stats}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    res = validate_analysis(Path(a.work))
    for c in res["checks"]:
        mark = "PASS" if c["ok"] else ("FAIL" if c["severity"] == "error" else "WARN")
        print(f"[{mark}] {c['id']}: {c['message']}")
    print("RESULT:", "PASS" if res["ok"] else "FAIL",
          f"({sum(1 for c in res['checks'] if c['ok'])}/{len(res['checks'])} checks, "
          f"{len(res['warnings'])} warnings)")
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
