#!/usr/bin/env python3
"""Hard gate for the authored equation-reading package.

Usage: python3 validate_outputs.py --work /app/work

Checks (against formulas_raw.json / materials.json / facts.json):
  * equations.json: every formula_id exists in source MathML; authored LaTeX
    preserves leaves + structure (see mathml_to_latex.check_latex_vs_mathml);
    every source formula is covered or explicitly listed in not_covered;
    when the source has NO formula representation, equations must be empty,
    missing_evidence must be non-empty and status must not be "ok".
  * symbols.json: every symbol atom of every covered formula has exactly one row
    with name, unit (or "not_reported") and a provenance-typed definition;
    original_definition needs a resolvable source_ref + verbatim quote.
  * derivations.json: steps with statement + justification; ids resolvable;
    assumptions; explicit boundary_conditions; at least one derivation or an
    explicit derivations_note.
  * numeric_checks.json: re-run deterministically; expression errors block;
    value/unit mismatches must agree with expected_verdict/verified=None and are
    reported as discrepancies (never silently "passed").
  * claims.json (optional): reported metrics/conditions with resolvable
    source_ref + verbatim quote; unknown values must not be recorded as 0.
  * no placeholder text (TODO/TBD/待补充...) in required fields.
Writes <work>/validation.json and <work>/numeric_results.json.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from skillkit import norm_ws, read_json, squash, write_json  # noqa: E402
from mathml_to_latex import check_latex_vs_mathml, parse_xml_bytes, symbol_atoms  # noqa: E402
from verify_numbers import run_checks  # noqa: E402

PLACEHOLDER_RE = re.compile(r"\bTODO\b|\bTBD\b|\bFIXME\b|待补充|待填写|\bXXX\b|lorem ipsum", re.I)
DEF_KINDS = {"original_definition", "context_inference", "common_knowledge", "not_defined_in_source"}
STATUS_OK = {"ok", "partial", "insufficient_evidence", "failed"}
CLAIM_STATUS = {"reported", "derived", "unverifiable", "not_reported"}
NUM_CLASS = {
    "pass": "pass", "pass_value_only": "pass", "value_mismatch": "mismatch",
    "unit_mismatch": "mismatch", "unverifiable": "unverifiable", "error": "error",
}


def norm_sym(s: str) -> str:
    return re.sub(r"[\s_]+", "", str(s or ""))


def bad_text(s, min_len=1) -> bool:
    return not isinstance(s, str) or len(norm_ws(s)) < min_len or bool(PLACEHOLDER_RE.search(s or ""))


class Ctx:
    def __init__(self, work: Path):
        self.work = work
        self.manifest = read_json(work / "input_manifest.json", default={})
        self.formulas_raw = read_json(work / "formulas_raw.json", default={"formulas": []})
        self.materials = read_json(work / "materials.json", default={"documents": []})
        self.facts = read_json(work / "facts.json", default={"leaves": []})
        self.docs = {d["rel"]: d for d in self.materials.get("documents", [])}
        self.by_id = {f["formula_id"]: f for f in self.formulas_raw.get("formulas", [])}
        self.formula_files = {f.get("source_file") for f in self.by_id.values()}
        self.fact_paths = {l["path"]: l["value"] for l in self.facts.get("leaves", [])}
        self.all_blocks = []
        for d in self.materials.get("documents", []):
            for b in d.get("blocks", []):
                self.all_blocks.append((d["rel"], b["id"], b["text"]))
        self.case_json_text = ""
        try:
            import json as _json
            self.case_json_text = _json.dumps(self.manifest.get("case") or {}, ensure_ascii=False)
        except Exception:
            pass
        self.roots = {}
        for fid, f in self.by_id.items():
            self.roots[fid] = parse_xml_bytes(f["mathml"].encode("utf-8"))

    def resolve(self, ref):
        if not isinstance(ref, str) or "#" not in ref:
            return None
        base, frag = ref.split("#", 1)
        base, frag = base.strip(), frag.strip()
        if base == "case.json":
            path = frag if frag.startswith("$") else "$." + frag.lstrip("$.")
            if path in self.fact_paths:
                return {"kind": "case", "text": str(self.fact_paths[path]), "ref": ref}
            # tolerate dotted path without $ prefix / array notation
            alt = "$." + frag.lstrip("$.")
            if alt in self.fact_paths:
                return {"kind": "case", "text": str(self.fact_paths[alt]), "ref": ref}
            return None
        if base in self.docs:
            for b in self.docs[base].get("blocks", []):
                if b["id"] == frag:
                    return {"kind": "block", "text": b["text"], "ref": ref}
            return None
        if base == "materials.txt":
            hits = [(rel, bid, txt) for rel, bid, txt in self.all_blocks if bid == frag]
            if len(hits) == 1:
                return {"kind": "block", "text": hits[0][2], "ref": ref, "resolved_to": f"{hits[0][0]}#{hits[0][1]}"}
            return None
        if base in self.formula_files:
            if frag in self.by_id:
                f = self.by_id[frag]
                return {"kind": "formula", "text": " ".join([f.get("plain", ""), f.get("context", ""), f.get("mathml", "")]),
                        "ref": ref}
            return None
        return None


def quote_ok(quote: str, text: str) -> str:
    """Return 'exact' | 'normalized' | 'soft' | 'miss'."""
    if not isinstance(quote, str) or not norm_ws(quote):
        return "miss"
    q, t = norm_ws(quote), norm_ws(text)
    if q in t:
        return "exact"
    if squash(quote) and squash(quote) in squash(text):
        return "soft"
    # allow ellipsis-split quotes: each fragment must appear
    parts = [p for p in re.split(r"\.\.\.|…|\[\s*\.\.\.\s*\]", quote) if squash(p)]
    if parts and all(squash(p) in squash(text) for p in parts):
        return "fragments"
    return "miss"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    work = Path(args.work)
    ctx = Ctx(work)
    errors, warnings, checks = [], [], []

    def err(msg):
        errors.append(msg)

    def warn(msg):
        warnings.append(msg)

    def ok(name, cond, msg="", level="error"):
        checks.append({"check": name, "ok": bool(cond), "message": msg})
        if not cond:
            (err if level == "error" else warn)(msg)
        return bool(cond)

    case_id = ctx.manifest.get("case_id", "unknown-case")
    source_ids = list(ctx.by_id.keys())
    n_source = len(source_ids)

    eq_path = work / "equations.json"
    eq_doc = read_json(eq_path, default=None)
    ok("equations_file_exists", isinstance(eq_doc, dict), "equations.json missing or not a JSON object")
    eq_doc = eq_doc if isinstance(eq_doc, dict) else {}
    ok("case_id_matches", str(eq_doc.get("case_id", "")) == str(case_id) or not eq_doc.get("case_id"),
       f"equations.json case_id={eq_doc.get('case_id')!r} != manifest case_id={case_id!r}", "warning")
    eq_status = eq_doc.get("status")

    # ---------------- equations ----------------
    equations = eq_doc.get("equations") or []
    if not isinstance(equations, list):
        equations = []
        err("equations.equations must be a list")
    covered = []
    for i, eq in enumerate(equations):
        tag = f"equations[{i}]"
        if not isinstance(eq, dict):
            err(f"{tag} is not an object")
            continue
        fid = eq.get("formula_id")
        tag = f"equation {fid!r}"
        if n_source == 0:
            err(f"{tag}: no formula representation exists in the source materials; do not reconstruct formulas "
                "(report partial/insufficient_evidence instead)")
            continue
        if fid not in ctx.by_id:
            err(f"{tag}: formula_id not found in source formula catalog {source_ids[:8]}")
            continue
        if fid in covered:
            err(f"{tag}: duplicate formula_id in equations")
            continue
        covered.append(fid)
        latex = eq.get("latex") or ""
        ok(f"{fid}.latex_nonempty", bool(norm_ws(latex)) and not bad_text(latex),
           f"{tag}: latex is empty or contains placeholder")
        root = ctx.roots.get(fid)
        if root is None:
            err(f"{tag}: source MathML is unparsable; cannot validate LaTeX")
        else:
            res = check_latex_vs_mathml(latex, root)
            ok(f"{fid}.structure_preserved", res["ok"],
               f"{tag}: LaTeX does not preserve MathML structure: " + "; ".join(res["errors"]))
        expl = eq.get("explanation") or eq.get("meaning") or ""
        ok(f"{fid}.explanation", not bad_text(expl, 20), f"{tag}: explanation missing/too short (<20 chars)")
        sref = eq.get("source_ref")
        if sref and sref != ctx.by_id[fid].get("source_ref"):
            err(f"{tag}: source_ref {sref!r} != source catalog {ctx.by_id[fid].get('source_ref')!r}")
        atoms = symbol_atoms(root) if root is not None else []
        used = eq.get("symbols_used")
        if used is not None:
            if not isinstance(used, list):
                err(f"{tag}: symbols_used must be a list")
            else:
                norm_atoms = {norm_sym(a) for a in atoms}
                bad = [s for s in used if norm_sym(s) not in norm_atoms]
                if bad:
                    warn(f"{tag}: symbols_used {bad} are not symbol atoms of the source MathML (accepted if defined in table)")

    not_covered = eq_doc.get("not_covered") or []
    nc_ids = []
    if not isinstance(not_covered, list):
        err("not_covered must be a list")
        not_covered = []
    for i, nc in enumerate(not_covered):
        if not isinstance(nc, dict):
            err(f"not_covered[{i}] is not an object")
            continue
        fid = nc.get("formula_id")
        if fid not in ctx.by_id:
            err(f"not_covered[{i}]: formula_id {fid!r} not in source catalog")
            continue
        if fid in nc_ids:
            err(f"not_covered[{i}]: duplicate formula_id {fid!r}")
        nc_ids.append(fid)
        ok(f"not_covered.{fid}.reason", not bad_text(nc.get("reason"), 8),
           f"not_covered {fid}: reason missing/too short")
    if n_source > 0:
        missing_cov = [f for f in source_ids if f not in covered and f not in nc_ids]
        ok("coverage_complete", not missing_cov,
           "uncovered source formulas (add to equations or not_covered with reason): " + ", ".join(missing_cov))
        if ctx.formula_files and any(f not in covered and f not in nc_ids for f in source_ids):
            pass
    if n_source == 0:
        if equations:
            err(f"no formula representation in source, but {len(equations)} equations were written")
        ok("missing_evidence_present", bool([m for m in (eq_doc.get("missing_evidence") or []) if not bad_text(m, 8)]),
           "no formula representation in source: missing_evidence must explain what is missing "
           "(formula source, per-item predictions, raw data)")
        if eq_status == "ok":
            err('status must not be "ok" when the source has no formula representation / recomputable data'
                " (use partial or insufficient_evidence)")

    # ---------------- symbol table ----------------
    sym_doc = read_json(work / "symbols.json", default=None)
    ok("symbols_file_exists", isinstance(sym_doc, dict), "symbols.json missing or not a JSON object")
    sym_doc = sym_doc if isinstance(sym_doc, dict) else {}
    rows = sym_doc.get("symbols") or []
    if not isinstance(rows, list):
        rows = []
        err("symbols.symbols must be a list")
    norm_index = {}
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            err(f"symbols[{i}] is not an object")
            continue
        sym = row.get("symbol")
        if bad_text(sym):
            err(f"symbols[{i}]: symbol missing/placeholder")
            continue
        key = norm_sym(sym)
        if key in norm_index:
            err(f"symbol {sym!r}: duplicate row (also {norm_index[key]['symbol']!r})")
        norm_index[key] = row
        tag = f"symbol {sym!r}"
        ok(f"sym.{sym}.name", not bad_text(row.get("name") or row.get("description"), 2),
           f"{tag}: name/description missing")
        unit = row.get("unit")
        ok(f"sym.{sym}.unit", isinstance(unit, str) and bool(norm_ws(unit)),
           f"{tag}: unit missing (write an explicit string, or \"not_reported\" if the source gives none)")
        d = row.get("definition")
        if not isinstance(d, dict):
            err(f"{tag}: definition object missing (kind/source_ref/quote)")
            continue
        kind = d.get("kind")
        ok(f"sym.{sym}.def_kind", kind in DEF_KINDS, f"{tag}: definition.kind {kind!r} not in {sorted(DEF_KINDS)}")
        sref = d.get("source_ref")
        quote = d.get("quote") or ""
        if kind == "original_definition":
            resolved = ctx.resolve(sref)
            ok(f"sym.{sym}.def_ref", resolved is not None, f"{tag}: original_definition source_ref {sref!r} does not resolve")
            ok(f"sym.{sym}.def_quote", bool(norm_ws(quote)), f"{tag}: original_definition requires a verbatim quote")
            if resolved is not None and norm_ws(quote):
                q = quote_ok(quote, resolved.get("text", ""))
                ok(f"sym.{sym}.quote_verbatim", q != "miss",
                   f"{tag}: quote not found in {sref} (normalized match failed)")
                if q == "soft":
                    warn(f"{tag}: quote matches only after punctuation/case squashing")
        elif kind == "context_inference":
            resolved = ctx.resolve(sref)
            ok(f"sym.{sym}.def_ref", resolved is not None, f"{tag}: context_inference source_ref {sref!r} does not resolve")
            ok(f"sym.{sym}.basis", not bad_text(d.get("basis"), 8),
               f"{tag}: context_inference requires basis explaining the inference")
            if resolved is not None and norm_ws(quote) and quote_ok(quote, resolved.get("text", "")) == "miss":
                err(f"{tag}: quote not found in {sref}")
        elif kind == "common_knowledge":
            ok(f"sym.{sym}.basis", not bad_text(d.get("basis"), 8),
               f"{tag}: common_knowledge requires basis and must not be presented as原文定义")
        elif kind == "not_defined_in_source":
            ok(f"sym.{sym}.basis", not bad_text(d.get("basis") or d.get("note"), 8),
               f"{tag}: not_defined_in_source requires a note/basis")
    # coverage of source symbol atoms
    if n_source > 0 and covered:
        needed = {}
        for fid in covered:
            root = ctx.roots.get(fid)
            if root is None:
                continue
            for atom in symbol_atoms(root):
                needed.setdefault(norm_sym(atom), atom)
        ci = {k.lower(): k for k in norm_index}
        missing = []
        for key, atom in needed.items():
            if key in norm_index:
                continue
            if key.lower() in ci:
                warn(f"symbol {atom!r} matched case-insensitively to table row {norm_index[ci[key.lower()]]['symbol']!r}")
                continue
            missing.append(atom)
        ok("symbol_coverage", not missing,
           "symbols used in covered formulas are missing from symbols.json: " + ", ".join(missing))
    extra_rows = [r.get("symbol") for r in rows if isinstance(r, dict) and norm_sym(r.get("symbol")) not in {
        norm_sym(a) for fid in covered if ctx.roots.get(fid) is not None for a in symbol_atoms(ctx.roots[fid])}]
    if extra_rows and n_source > 0:
        warn("symbol table rows not used by any covered formula (allowed for units/constants): " + ", ".join(map(str, extra_rows[:8])))

    # ---------------- derivations ----------------
    der_doc = read_json(work / "derivations.json", default=None)
    ok("derivations_file_exists", isinstance(der_doc, dict), "derivations.json missing or not a JSON object")
    der_doc = der_doc if isinstance(der_doc, dict) else {}
    ders = der_doc.get("derivations") or []
    if not isinstance(ders, list):
        ders = []
        err("derivations.derivations must be a list")
    if n_source > 0 and not ders:
        ok("derivations_note", not bad_text(der_doc.get("derivations_note"), 15),
           "no derivations written: add at least one stepwise derivation or a derivations_note explaining why none exists")
    deriv_ids = set()
    for i, der in enumerate(ders):
        if not isinstance(der, dict):
            err(f"derivations[{i}] is not an object")
            continue
        did = der.get("id") or f"D{i + 1}"
        if did in deriv_ids:
            err(f"derivation id duplicate: {did}")
        deriv_ids.add(did)
        tag = f"derivation {did}"
        ok(f"der.{did}.title", not bad_text(der.get("title"), 4), f"{tag}: title missing")
        r = der.get("result_formula_id")
        if r is not None and r not in ctx.by_id:
            err(f"{tag}: result_formula_id {r!r} not in source catalog")
        src_ids = der.get("source_formula_ids") or []
        if not isinstance(src_ids, list):
            err(f"{tag}: source_formula_ids must be a list")
            src_ids = []
        bad_src = [s for s in src_ids if s not in ctx.by_id]
        if bad_src:
            err(f"{tag}: source_formula_ids not in catalog: {bad_src}")
        if not src_ids and n_source > 0:
            warn(f"{tag}: no source_formula_ids listed")
        assumptions = der.get("assumptions") or []
        assumption_ids = set()
        if not isinstance(assumptions, list):
            assumptions = []
            err(f"{tag}: assumptions must be a list")
        for a in assumptions:
            if not isinstance(a, dict):
                err(f"{tag}: assumption entry is not an object")
                continue
            aid = a.get("id")
            if bad_text(aid, 1):
                err(f"{tag}: assumption id missing")
            elif aid in assumption_ids:
                err(f"{tag}: duplicate assumption id {aid}")
            assumption_ids.add(aid)
            ok(f"der.{did}.assumption.{aid}", not bad_text(a.get("text"), 8),
               f"{tag}: assumption {aid!r} text missing")
            ev = a.get("evidence")
            if isinstance(ev, dict) and ev.get("source_ref"):
                resolved = ctx.resolve(ev.get("source_ref"))
                if resolved is None:
                    err(f"{tag}: assumption {aid} evidence.source_ref {ev.get('source_ref')!r} does not resolve")
                elif norm_ws(ev.get("quote", "")) and quote_ok(ev.get("quote"), resolved.get("text", "")) == "miss":
                    err(f"{tag}: assumption {aid} quote not found in source")
        steps = der.get("steps") or []
        if not isinstance(steps, list) or not steps:
            err(f"{tag}: steps empty; a derivation needs at least one checkable step")
            steps = []
        valid_uses = set(src_ids) | set(assumption_ids) | ({r} if r else set())
        for j, st in enumerate(steps, 1):
            if not isinstance(st, dict):
                err(f"{tag} step {j}: not an object")
                continue
            ok(f"der.{did}.step{j}.statement", not bad_text(st.get("statement"), 8),
               f"{tag} step {j}: statement missing/too short")
            ok(f"der.{did}.step{j}.justification", not bad_text(st.get("justification"), 8),
               f"{tag} step {j}: justification (rule/assumption/boundary) missing/too short")
            uses = st.get("uses") or []
            bad_uses = [u for u in uses if u not in valid_uses and u not in ctx.by_id]
            if bad_uses:
                err(f"{tag} step {j}: uses {bad_uses} unresolved (not a source formula, assumption or result)")
        bc = der.get("boundary_conditions")
        ok(f"der.{did}.boundary_conditions", not bad_text(bc, 3) if isinstance(bc, str) else bool(bc),
           f"{tag}: boundary_conditions missing (write \"none: algebraic identity\" if none apply)")

    # ---------------- numeric checks ----------------
    nc_doc = read_json(work / "numeric_checks.json", default=None)
    checks_list = []
    if nc_doc is not None:
        if isinstance(nc_doc, list):
            checks_list = nc_doc
        elif isinstance(nc_doc, dict):
            checks_list = nc_doc.get("checks") or []
    numeric_doc = run_checks(checks_list if isinstance(checks_list, list) else [])
    write_json(work / "numeric_results.json", numeric_doc)
    if n_source == 0 and checks_list:
        err("no formula representation in source: numeric_checks must be empty (do not substitute into reconstructed formulas)")
    if n_source > 0 and not checks_list:
        ok("numeric_note", not bad_text(eq_doc.get("numeric_note"), 15),
           "no numeric checks written: add one numeric substitution check or a numeric_note explaining why none is computable")
    by_check_id = {}
    if isinstance(nc_doc, dict):
        for c in checks_list:
            if isinstance(c, dict):
                by_check_id[c.get("id") or c.get("check_id")] = c
    for c in checks_list:
        if not isinstance(c, dict):
            err("numeric_checks entry is not an object")
            continue
        fid = c.get("formula_id")
        if fid not in ctx.by_id:
            err(f"numeric check {c.get('id')}: formula_id {fid!r} not in source catalog")
    for r in numeric_doc["checks"]:
        cls = NUM_CLASS.get(r["verdict"], "error")
        tag = f"numeric check {r['id']} (formula {r['formula_id']})"
        ok(f"num.{r['id']}.no_error", cls != "error",
           f"{tag}: " + "; ".join(r["messages"]) if cls == "error" else "")
        src = by_check_id.get(r["id"]) or {}
        exp = src.get("expected_verdict")
        if exp in NUM_CLASS:
            exp_cls = NUM_CLASS[exp]
            mapped = {"pass": "pass", "mismatch": "mismatch", "unverifiable": "unverifiable", "error": "error"}
            ok(f"num.{r['id']}.expected_verdict", exp_cls == cls,
               f"{tag}: expected_verdict={exp!r} but recomputation gives {r['verdict']!r} ({cls})")
        if src.get("verified") is True and cls != "pass":
            err(f"{tag}: marked verified=true but recomputation gives {r['verdict']}")
    discrepancies = [{"id": r["id"], "formula_id": r["formula_id"], "verdict": r["verdict"],
                      "messages": r["messages"], "evaluated": r["evaluated"], "claimed_result": r["claimed_result"],
                      "claimed_unit": r["claimed_unit"]}
                     for r in numeric_doc["checks"] if NUM_CLASS.get(r["verdict"]) == "mismatch"]

    # ---------------- claims (explicit reported metrics/conditions) ----------------
    claims_doc = read_json(work / "claims.json", default=None)
    claims = []
    if isinstance(claims_doc, dict):
        claims = claims_doc.get("claims") or []
    if claims and not isinstance(claims, list):
        claims = []
        err("claims.claims must be a list")
    claim_ids = set()
    for i, cl in enumerate(claims or []):
        if not isinstance(cl, dict):
            err(f"claims[{i}] is not an object")
            continue
        cid = cl.get("id") or f"C{i + 1}"
        if cid in claim_ids:
            err(f"claim id duplicate: {cid}")
        claim_ids.add(cid)
        tag = f"claim {cid}"
        ok(f"claim.{cid}.statement", not bad_text(cl.get("statement"), 8), f"{tag}: statement missing/too short")
        st = cl.get("status")
        ok(f"claim.{cid}.status", st in CLAIM_STATUS, f"{tag}: status {st!r} not in {sorted(CLAIM_STATUS)}")
        sref = cl.get("source_ref")
        if st in ("reported", "derived"):
            resolved = ctx.resolve(sref)
            ok(f"claim.{cid}.ref", resolved is not None, f"{tag}: source_ref {sref!r} does not resolve")
            q = cl.get("quote") or ""
            ok(f"claim.{cid}.quote", bool(norm_ws(q)), f"{tag}: reported/derived claim requires a verbatim quote")
            if resolved is not None and norm_ws(q):
                ok(f"claim.{cid}.quote_verbatim", quote_ok(q, resolved.get("text", "")) != "miss",
                   f"{tag}: quote not found in {sref}")
        elif st == "unverifiable":
            ok(f"claim.{cid}.reason", not bad_text(cl.get("reason"), 8), f"{tag}: unverifiable claim requires a reason")
        elif st == "not_reported":
            ok(f"claim.{cid}.note", not bad_text(cl.get("note") or cl.get("reason"), 8),
               f"{tag}: not_reported claim requires a note")
        val = cl.get("value")
        if val is not None:
            try:
                num = float(val)
            except (TypeError, ValueError):
                num = None
            if num == 0 and st in ("unverifiable", "not_reported"):
                err(f"{tag}: unknown value recorded as 0 (use null/status unverifiable, never fill 0)")
            if num is not None and st in ("reported", "derived") and not isinstance(cl.get("unit"), str):
                warn(f"{tag}: numeric claim without a unit string")

    # ---------------- status consistency ----------------
    if eq_status is not None:
        ok("status_allowed", eq_status in STATUS_OK, f"equations.status {eq_status!r} not in {sorted(STATUS_OK)}")
    if eq_status == "ok" and n_source > 0:
        if covered and n_source > 0:
            remaining = [f for f in source_ids if f not in covered and f not in nc_ids]
            ok("status_ok_requires_full_coverage", not remaining,
               f'status "ok" but {len(remaining)} source formulas are neither covered nor declared: {remaining[:6]}')
    if eq_status in ("ok", "complete") and n_source == 0:
        err("status ok/complete is impossible without formula representation; use partial or insufficient_evidence")

    # final overall verdict
    validation = {
        "case_id": case_id,
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "counts": {
            "source_formulas": n_source,
            "covered_formulas": len(covered),
            "not_covered": len(nc_ids),
            "symbol_rows": len(rows),
            "derivations": len(ders),
            "numeric_checks": numeric_doc["count"],
            "numeric_counts": numeric_doc["counts"],
            "discrepancies": len(discrepancies),
            "claims": len(claims or []),
        },
        "discrepancies": discrepancies,
        "checks": checks,
    }
    write_json(work / "validation.json", validation)
    for w in warnings:
        print("WARN:", w)
    for e in errors:
        print("ERROR:", e)
    print(f"COUNTS: {validation['counts']}")
    print(f"RESULT: {'PASS' if not errors else 'FAIL'} ({len(errors)} errors, {len(warnings)} warnings)")
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
