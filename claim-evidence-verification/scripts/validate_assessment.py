#!/usr/bin/env python3
"""Hard gates for claim verification assessments before assembly.

Checks:
  * every claim and atom has exactly one assessment; verdicts in the 4-level enum;
  * every non-insufficient verdict has evidence with a resolvable locator and a
    quote that appears verbatim in the anchored block and addresses the atom;
  * supported verdicts respect quantities / direction / negation / scope / causal wording;
  * contradicted verdicts need an explicit refuting signal (unsupported extrapolation
    is NOT experimentally disproved);
  * conflicts list both locations and the claim verdict is qualified (not plain supported);
  * comparator, negation, significance, quantities, scope, conditions are preserved;
  * claim-level verdict is consistent with atom verdicts.

Writes <work>/validation.json; exits 1 on violations.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from srclib import jdump, jload, norm_quote, norm_ws, quote_in_text, normalize_numbers, scope_in_text

VERDICTS = {"supported", "partially_supported", "contradicted", "insufficient_evidence"}
UP = re.compile(r"\b(higher|greater|more|increase[ds]?|longer|better|improv\w*|rose|risen|rise|elevat\w*|"
                r"superior|outperform\w*|高于|多于|增加|改善|优于)\b", re.I)
DOWN = re.compile(r"\b(lower|smaller|fewer|less|decrease[ds]?|reduc\w*|shorter|declin\w*|fell|fall|worse|"
                  r"slower|inferior|低于|少于|减少|降低|差于)\b", re.I)
NEG = re.compile(r"\b(not|no|never|none|neither|nor|without|fail(?:ed|s)? to|didn'?t|doesn'?t|isn'?t|"
                 r"wasn'?t|weren'?t|aren'?t|cannot|can'?t|unable to|no evidence|no significant)\b|"
                 r"(不|未|没有|无|并非|并未)", re.I)
CAUSAL = re.compile(r"\b(because|due to|led to|caus\w*|result(?:ed|s)? (?:in|from)|effect of|attributable|"
                    r"driven by|mediat\w*|导致|因为|引起|造成)\b", re.I)
NUM_RX = re.compile(r"\d+(?:\.\d+)?")
ANCHOR_RX = re.compile(r"^([A-Za-z]+\d+):p(\d+):(b\d+)@(\d+)-(\d+)$")
PRESERVE_KEYS = ["comparator", "direction", "negation", "significance", "quantities", "scope",
                 "conditions", "causal_vs_associative", "interrogative"]


def direction_of(text):
    up, dn = bool(UP.search(text)), bool(DOWN.search(text))
    if up and not dn:
        return "increase"
    if dn and not up:
        return "decrease"
    if up and dn:
        return "mixed"
    return "none"


def tokens(s):
    return set(w.lower() for w in re.findall(r"[A-Za-z][A-Za-z\-]{2,}|[\u4e00-\u9fff]{2,}|\d+(?:\.\d+)?%?", s))


def derive_claim_verdict(atoms):
    vs = [a["verdict"] for a in atoms]
    if not vs:
        return "insufficient_evidence"
    if all(v == "supported" for v in vs):
        return "supported"
    if any(v == "supported" for v in vs):
        return "partially_supported"
    if any(v == "partially_supported" for v in vs):
        return "partially_supported"
    if any(v == "contradicted" for v in vs):
        return "contradicted"
    return "insufficient_evidence"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    work = Path(a.work)
    atoms_payload = jload(work / "atoms.json", {}) or {}
    assessments = jload(work / "assessments.json", None)
    sources_payload = jload(work / "sources.json", {}) or {}
    sources = sources_payload.get("sources", [])
    passed, violations, warnings = [], [], []

    def ok(name):
        passed.append(name)

    def bad(name, detail):
        violations.append({"check": name, "detail": str(detail)[:400]})

    if not atoms_payload.get("claims"):
        bad("input", "no claims found (run discover_input.py / split_claims.py first)")
    if not assessments:
        bad("assessment", "assessments.json missing or empty")
    blocks = {}
    for s in sources:
        for pg in s.get("pages", []):
            for b in pg["blocks"]:
                blocks[(s["source_id"], b["block_id"])] = {"text": b["text"], "page": pg["page"],
                                                           "section": b.get("section", "")}
    if not blocks:
        bad("sources", "no source blocks extracted; evidence cannot be verified")
    if not isinstance(assessments, dict):
        assessments = {"claims": [], "global_notes": {}}
    a_by_claim = {c.get("claim_id"): c for c in assessments.get("claims", []) if isinstance(c, dict)}
    seen_atoms = {}
    n_ev_checked = 0
    total_atoms = 0
    for claim in atoms_payload.get("claims", []):
        cid = claim["claim_id"]
        ac = a_by_claim.get(cid)
        if not ac:
            bad(f"claim:{cid}", "claim missing from assessments.json")
            continue
        atom_map = {x.get("atom_id"): x for x in ac.get("atoms", []) if isinstance(x, dict)}
        for atom in claim.get("atoms", []):
            total_atoms += 1
            aid = atom["atom_id"]
            aa = atom_map.get(aid)
            if not aa:
                bad(f"atom:{aid}", "atom assessment missing")
                continue
            if aid in seen_atoms:
                bad(f"atom:{aid}", "atom assessed more than once")
            seen_atoms[aid] = True
            verdict = aa.get("verdict")
            if verdict not in VERDICTS:
                bad(f"atom:{aid}:verdict", f"invalid verdict {verdict!r}")
                continue
            rationale = norm_ws(aa.get("rationale", ""))
            if len(rationale) < 25:
                bad(f"atom:{aid}:rationale", "rationale missing or too short (<25 chars)")
            # preserved constraints
            ap = atom.get("preserved", {})
            aap = aa.get("preserved", {}) or {}
            for k in PRESERVE_KEYS:
                if ap.get(k) not in (None, "", [], False) and aap.get(k) != ap.get(k):
                    bad(f"atom:{aid}:preserved", f"constraint {k} not preserved (expected {ap.get(k)!r}, got {aap.get(k)!r})")
            evs = aa.get("evidence", []) or []
            if verdict != "insufficient_evidence" and not evs:
                bad(f"atom:{aid}:evidence", f"{verdict} requires at least one evidence item")
            if verdict == "partially_supported" and not (aa.get("limitations") or aa.get("unverified_aspects")
                                                         or rationale):
                bad(f"atom:{aid}:partial", "partially_supported must state what is missing/limited")
            if verdict == "insufficient_evidence":
                if not (aa.get("limitations") or aa.get("unverified_aspects") or rationale):
                    bad(f"atom:{aid}:insufficient", "insufficient_evidence must state what was searched/missing")
            # evidence items
            ev_texts = []
            for j, ev in enumerate(evs):
                n_ev_checked += 1
                loc = ev.get("locator", "")
                quote = ev.get("quote", "")
                m = ANCHOR_RX.match(loc or "")
                if not m:
                    bad(f"atom:{aid}:evidence[{j}]", f"locator {loc!r} does not match Source:pP:bNNNN@s-e")
                    continue
                sid, page, bid = m.group(1), int(m.group(2)), m.group(3)
                blk = blocks.get((sid, bid))
                if not blk:
                    bad(f"atom:{aid}:evidence[{j}]", f"locator {loc} points to missing source/block")
                    continue
                if blk["page"] != page:
                    bad(f"atom:{aid}:evidence[{j}]", f"page {page} does not match block page {blk['page']}")
                if not quote or not quote_in_text(quote, blk["text"]):
                    bad(f"atom:{aid}:evidence[{j}]", f"quote not found verbatim in {sid}:{bid}")
                    continue
                if len(norm_quote(quote)) < 12:
                    bad(f"atom:{aid}:evidence[{j}]", "quote too short to be sufficient evidence (<12 chars)")
                # relevance
                atoks = tokens(atom["text"])
                qtoks = tokens(quote)
                overlap = len(atoks & qtoks) / max(1, len(atoks))
                numbers_ok = any(n in quote for n in NUM_RX.findall(atom["text"]))
                if overlap < 0.12 and not numbers_ok:
                    bad(f"atom:{aid}:evidence[{j}]", f"quote has almost no content overlap with the atom (overlap={overlap:.2f})")
                rel = ev.get("relation", "supports")
                if rel not in {"supports", "contradicts", "limits", "context", "conflicts"}:
                    bad(f"atom:{aid}:evidence[{j}]", f"invalid relation {rel!r}")
                ev_texts.append((rel, quote, loc, ev))
            # verdict-specific checks on supporting/contradicting evidence
            sup_text = " ".join(q for rel, q, _, _ in ev_texts if rel in {"supports", "context"})
            con_text = " ".join(q for rel, q, _, _ in ev_texts if rel == "contradicts")
            if verdict == "supported":
                if not sup_text:
                    bad(f"atom:{aid}:supported", "supported verdict needs at least one supporting evidence item")
                    continue
                a_q = atom.get("quantities") or []
                nums = [NUM_RX.search(q).group(0) for q in a_q if NUM_RX.search(q)]
                sup_norm = normalize_numbers(sup_text)
                missing = [n for n in nums if n not in sup_norm]
                if missing:
                    bad(f"atom:{aid}:supported", f"supported but claimed quantities {missing} not in supporting quote; downgrade to partially_supported")
                a_dir = (atom.get("preserved") or {}).get("direction")
                if a_dir in {"increase", "decrease"}:
                    din = direction_of(sup_text)
                    if din in {"increase", "decrease"} and din != a_dir:
                        bad(f"atom:{aid}:supported", f"supporting quote states opposite direction ({din} vs {a_dir})")
                    if din == "none" and (atom.get("type") in {"comparison"}):
                        bad(f"atom:{aid}:supported", "comparison atom has no direction statement in supporting quote")
                if (atom.get("preserved") or {}).get("negation") and not NEG.search(sup_text):
                    bad(f"atom:{aid}:supported", "negative atom supported by an affirmative quote")
                if atom.get("type") == "causal" and not CAUSAL.search(sup_text):
                    bad(f"atom:{aid}:supported", "causal atom supported only by association-level wording; downgrade")
                scope = (atom.get("preserved") or {}).get("scope") or []
                if scope:
                    affirmative_sup = [q for rel, q, _, ev in ev_texts
                                       if not re.search(r"\b(did not|not|never|excluded|without)\b[^.]{0,60}"
                                                        r"\b(test|include|enroll|recruit|cover|assess|study|examine)|"
                                                        r"未(纳入|测试|包括)", q, re.I)]
                    hits = [s for s in scope if any(scope_in_text(s, q) for q in affirmative_sup)]
                    if not hits and not aa.get("scope_note"):
                        bad(f"atom:{aid}:supported", f"scope {scope} not evidenced in supporting quote; downgrade or add scope_note")
            if verdict == "contradicted":
                if not con_text and not ev_texts:
                    bad(f"atom:{aid}:contradicted", "contradicted verdict needs refuting evidence")
                    continue
                basis = con_text or sup_text
                d_claim = (atom.get("preserved") or {}).get("direction")
                d_src = direction_of(basis)
                neg_claim = bool((atom.get("preserved") or {}).get("negation"))
                neg_src = bool(NEG.search(basis))
                basis_norm = normalize_numbers(basis)
                numbers_shared = any(n in basis_norm for n in NUM_RX.findall(normalize_numbers(atom["text"])))
                ov = overlap_tokens(atom["text"], basis)
                null_result = bool(re.search(r"\b(no significant|did not differ|no difference|did not change|"
                                             r"no effect|not associated|no association|无显著|无差异|没有差异)\b",
                                             basis, re.I))
                explicit = ((d_claim in {"increase", "decrease"} and d_src in {"increase", "decrease"}
                             and d_src != d_claim)
                            or (neg_claim and not neg_src and (numbers_shared or (d_claim != "none" and d_src == d_claim) or ov >= 0.4))
                            or ((not neg_claim) and neg_src and (numbers_shared or (d_claim != "none" and d_src == d_claim)
                                                                 or (null_result and ov >= 0.4) or ov >= 0.6))
                            or (aa.get("contradiction_basis") and quote_in_text(aa["contradiction_basis"], basis)))
                if not explicit:
                    bad(f"atom:{aid}:contradicted", "contradicted verdict lacks an explicit refuting signal; "
                                                    "absence of support/extrapolation is insufficient_evidence, not contradicted")
            # if evidence has both supports and contradicts, require conflicts list
            rels = {rel for rel, _, _, _ in ev_texts}
            if "supports" in rels and "contradicts" in rels and not aa.get("conflicts"):
                bad(f"atom:{aid}:conflicts", "supporting and contradicting evidence both present; list both in conflicts")
            for ci, cf in enumerate(aa.get("conflicts", []) or []):
                loc = cf.get("locator", "")
                q = cf.get("quote", "")
                m = ANCHOR_RX.match(loc or "")
                if not m:
                    bad(f"atom:{aid}:conflicts[{ci}]", f"conflict locator {loc!r} invalid")
                    continue
                blk = blocks.get((m.group(1), m.group(3)))
                if not blk or not q or not quote_in_text(q, blk["text"]):
                    bad(f"atom:{aid}:conflicts[{ci}]", "conflict quote not found at its locator")
        # claim-level verdict consistency
        v = ac.get("verdict")
        if v not in VERDICTS:
            bad(f"claim:{cid}:verdict", f"invalid claim verdict {v!r}")
        else:
            derived = derive_claim_verdict([x for x in ac.get("atoms", []) if x.get("verdict") in VERDICTS])
            if derived != v:
                bad(f"claim:{cid}:consistency", f"claim verdict {v!r} inconsistent with atom verdicts (derived {derived!r})")
        # conflicts must be qualified
        has_conflict = any(aa.get("conflicts") for aa in ac.get("atoms", [])) or bool(ac.get("conflicts"))
        if has_conflict:
            if v == "supported":
                bad(f"claim:{cid}:qualified", "conflicting sources present but claim verdict is plain supported")
            if not norm_ws(ac.get("verdict_qualified", "")):
                bad(f"claim:{cid}:qualified", "conflicting sources require verdict_qualified")
        missing_claims = set(a_by_claim) - {c["claim_id"] for c in atoms_payload.get("claims", [])}
        if missing_claims:
            warnings.append(f"assessments contain unknown claims: {sorted(missing_claims)}")
    global_notes = assessments.get("global_notes", {}) or {}
    if not norm_ws(global_notes.get("searched", "")):
        warnings.append("global_notes.searched is empty")
    status = "PASS" if not violations else "FAIL"
    out = {"status": status, "n_passed": len(passed), "n_violations": len(violations),
           "violations": violations, "warnings": warnings[:50], "passed": passed[:200],
           "n_atoms": total_atoms, "n_evidence_checked": n_ev_checked,
           "note": "Gate checks structure, coverage, verbatim evidence, locators, verdict consistency, "
                   "preserved constraints and conflict qualification; semantic adequacy of each judgment "
                   "still requires reading the quoted context."}
    jdump(work / "validation.json", out)
    print("VALIDATION", status, f"passed={len(passed)} violations={len(violations)} atoms={total_atoms} evidence={n_ev_checked}")
    for v_ in violations[:15]:
        print("  VIOLATION", v_["check"], "::", v_["detail"][:240])
    for w in warnings[:8]:
        print("  warn", w[:200])
    print("WROTE", work / "validation.json")
    sys.exit(0 if not violations else 1)


def overlap_tokens(a, b):
    ta, tb = tokens(a), tokens(b)
    return len(ta & tb) / max(1, len(ta))


if __name__ == "__main__":
    main()
