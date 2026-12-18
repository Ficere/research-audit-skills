#!/usr/bin/env python3
"""Test comparability gates before any quantitative synthesis.

Usage: python3 check_comparability.py --work /app/work

Comparability gates come from the workorder (`comparability_dimensions`, default
task/metric/units/material/pollutant/budget). A pair of papers is comparable iff every gate
dimension is reported in both AND normalises to the same value (workorder `equivalence`/
`aliases` rules are honoured; exact string equality otherwise). Papers with any gate
unreported are NOT pooled; papers whose gates differ are noncomparable with the differing
dimensions listed. Quantitative synthesis is computed ONLY inside comparable groups
(all gates reported + equal); values are never pooled across groups.

Writes comparability.json and synthesis.json.
"""
from __future__ import annotations

import argparse
import math
import re
import sys
from collections import defaultdict
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from skillkit import norm_ws, now_iso, read_json, write_json  # noqa: E402


def norm_value(raw, dim, equivalence):
    if raw is None:
        return None
    s = norm_ws(str(raw)).lower()
    s = re.sub(r"\s+", " ", s)
    for mapping in equivalence.get(str(dim).lower(), []):
        if s in mapping:
            return mapping[s]
    return s


def cell_gate(cell, dim, equivalence):
    if cell is None:
        return {"status": "missing", "raw": None, "norm": None}
    status = cell.get("status")
    if status != "reported":
        return {"status": status or "missing", "raw": None, "norm": None}
    raw = cell.get("value")
    if (raw is None or str(raw).strip() == "") and cell.get("unit"):
        raw = cell.get("unit")
    if raw is None or str(raw).strip() == "":
        return {"status": "reported", "raw": None, "norm": None}
    return {"status": "reported", "raw": raw, "norm": norm_value(raw, dim, equivalence)}


def evaluate_comparability(corpus, matrix, wo):
    docs = [d["source_document_id"] for d in corpus.get("documents", [])]
    dims = wo.get("dimensions") or []
    eq = wo.get("equivalence") or {}
    cells = {(r["source_document_id"], r["field"]): r for r in matrix.get("rows", [])}
    gates = {}
    for did in docs:
        gates[did] = {d: cell_gate(cells.get((did, d)), d, eq) for d in dims}

    pairs = []
    for a, b in combinations(docs, 2):
        diffs, unreported = [], []
        for d in dims:
            ga, gb = gates[a][d], gates[b][d]
            if ga["status"] != "reported" or gb["status"] != "reported":
                unreported.append({"dimension": d, "a_status": ga["status"], "b_status": gb["status"]})
            elif ga["norm"] != gb["norm"]:
                diffs.append({"dimension": d, "a": ga["raw"], "b": gb["raw"]})
        if diffs:
            verdict = "noncomparable"
        elif unreported:
            verdict = "not_comparable_unreported"
        else:
            verdict = "comparable"
        pairs.append({"a": a, "b": b, "verdict": verdict, "differing_dimensions": diffs,
                      "unreported_dimensions": unreported})

    signature_groups = defaultdict(list)
    for did in docs:
        sig = tuple(gates[did][d]["norm"] if gates[did][d]["status"] == "reported"
                    else f"<{gates[did][d]['status']}>" for d in dims)
        signature_groups[sig].append(did)

    comparable_groups, unreported_groups, singletons = [], [], []
    gid = 0
    for sig, members in signature_groups.items():
        sig_map = {dims[i]: (sig[i] if not str(sig[i]).startswith("<") else None) for i in range(len(dims))}
        has_unreported = any(str(x).startswith("<") for x in sig)
        entry = {"documents": members, "signature": sig_map}
        if has_unreported:
            missing = {dims[i]: sig[i] for i in range(len(dims)) if str(sig[i]).startswith("<")}
            entry["unreported_gates"] = missing
            unreported_groups.append(entry)
        elif len(members) >= 2:
            gid += 1
            entry["group_id"] = f"G{gid}"
            comparable_groups.append(entry)
        else:
            # singleton with all gates reported: list which dimensions differ from other docs
            did = members[0]
            other = next((o for o in docs if o != did), None)
            reasons = []
            if other is not None:
                for d in dims:
                    go, gd = gates[other][d], gates[did][d]
                    if go["status"] == "reported" and gd["status"] == "reported" and go["norm"] != gd["norm"]:
                        reasons.append({"dimension": d, "this": gd["raw"], "other": go["raw"], "other_document": other})
            entry["difference_reasons"] = reasons
            singletons.append(entry)

    # per-document table for report
    by_doc = []
    for did in docs:
        row = {"source_document_id": did, "gates": {}}
        for d in dims:
            g = gates[did][d]
            row["gates"][d] = {"status": g["status"], "value": g["raw"] if g["status"] == "reported" else None}
        row["comparable_group"] = next((g.get("group_id") for g in comparable_groups if did in g["documents"]), None)
        row["poolable"] = row["comparable_group"] is not None
        by_doc.append(row)

    counts = {
        "comparable_pairs": sum(1 for p in pairs if p["verdict"] == "comparable"),
        "noncomparable_pairs": sum(1 for p in pairs if p["verdict"] == "noncomparable"),
        "unreported_pairs": sum(1 for p in pairs if p["verdict"] == "not_comparable_unreported"),
        "comparable_groups": len(comparable_groups),
        "unreported_groups": len(unreported_groups),
        "singletons": len(singletons),
    }
    return {
        "case_id": corpus.get("case_id"),
        "generated_at": now_iso(),
        "dimensions": dims,
        "equivalence_rules_used": eq,
        "documents": by_doc,
        "pairs": pairs,
        "comparable_groups": comparable_groups,
        "unreported_groups": unreported_groups,
        "noncomparable_singletons": singletons,
        "rules": "Comparable only when every gate dimension is reported in both papers and normalises to the same "
                 "value; unreported gates ⇒ not pooled; differing gates ⇒ noncomparable with reasons.",
        "counts": counts,
    }


def _num(v):
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        m = re.fullmatch(r"\s*([-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)\s*", v)
        if m:
            return float(m.group(1))
        # accept a leading number with a unit (e.g. "95 %") only if the unit matches
        m = re.match(r"^\s*([-+]?\d+(?:\.\d+)?)\s+([A-Za-z%µμ][A-Za-z0-9%/·^−\-]*)\s*$", v)
        if m:
            return float(m.group(1))
    return None


def synthesize(corpus, matrix, wo, comparability):
    """Pool numeric values ONLY inside comparable groups. Lists, never pools across groups."""
    docs = {d["source_document_id"]: d for d in corpus.get("documents", [])}
    fields = [f["name"] for f in wo.get("fields", [])]
    dims = set(wo.get("dimensions", []))
    cells = {(r["source_document_id"], r["field"]): r for r in matrix.get("rows", [])}
    groups_out = []
    pooled_docs = set()
    for g in comparability.get("comparable_groups", []):
        members = g["documents"]
        pooled_docs.update(members)
        field_summaries = {}
        for fname in fields:
            vals = []
            units = set()
            for did in members:
                c = cells.get((did, fname))
                if not c or c.get("status") != "reported":
                    continue
                n = _num(c.get("value"))
                if n is None:
                    continue
                vals.append({"source_document_id": did, "value": n, "unit": c.get("unit"),
                             "paragraph_id": c.get("paragraph_id"), "anchor": c.get("anchor")})
                units.add(norm_ws(str(c.get("unit") or "")).lower())
            if len(vals) >= 2:
                if len(units) > 1 or (len(units) == 1 and "" in units and fname not in dims):
                    field_summaries[fname] = {
                        "pooled": False, "reason": "unit differs or missing across group members",
                        "units": sorted(units), "values": vals,
                    }
                    continue
                numbers = [v["value"] for v in vals]
                field_summaries[fname] = {
                    "pooled": True, "n": len(numbers), "min": min(numbers), "max": max(numbers),
                    "mean": sum(numbers) / len(numbers),
                    "std_population": math.sqrt(sum((x - sum(numbers) / len(numbers)) ** 2 for x in numbers) / len(numbers)),
                    "unit": vals[0]["unit"], "values": vals,
                }
        # side-by-side text fields (never pooled)
        text_fields = {}
        for fname in fields:
            if fname in dims:
                continue
            if fname in field_summaries:
                continue
            items = []
            for did in members:
                c = cells.get((did, fname))
                if c and c.get("status") == "reported":
                    items.append({"source_document_id": did, "value": c.get("value"), "anchor": c.get("anchor")})
            if items:
                text_fields[fname] = items
        groups_out.append({
            "group_id": g.get("group_id"), "signature": g.get("signature"), "documents": members,
            "numeric_fields": field_summaries, "text_fields_side_by_side": text_fields,
        })
    excluded = []
    for cg in comparability.get("noncomparable_singletons", []):
        excluded.append({"documents": cg["documents"], "reason": "gate values differ from every other document",
                         "difference_reasons": cg.get("difference_reasons", [])})
    for ug in comparability.get("unreported_groups", []):
        excluded.append({"documents": ug["documents"], "reason": "one or more comparability gates are unreported",
                         "unreported_gates": ug.get("unreported_gates", {})})
    doc_pairs_nc = [{"a": p["a"], "b": p["b"], "differing_dimensions": p["differing_dimensions"],
                     "unreported_dimensions": p["unreported_dimensions"]}
                    for p in comparability.get("pairs", []) if p["verdict"] != "comparable"]
    return {
        "case_id": corpus.get("case_id"),
        "generated_at": now_iso(),
        "rule": "Quantitative synthesis is computed ONLY inside comparable groups (all gate dimensions reported and "
                "equal). No cross-group pooling; unreported gates and differing materials/pollutants/datasets/"
                "budgets/metrics/units remain unpooled and are listed under excluded.",
        "groups": groups_out,
        "excluded": excluded,
        "pairwise_noncomparable": doc_pairs_nc,
        "pooled_documents": sorted(pooled_docs),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    work = Path(args.work)
    corpus = read_json(work / "corpus.json", default=None)
    matrix = read_json(work / "matrix.json", default=None)
    wo = read_json(work / "workorder_summary.json", default=None)
    if not corpus or not matrix or not wo:
        print("ERROR: corpus.json / matrix.json / workorder_summary.json missing; run corpus_extract.py and build_matrix.py first")
        return 1
    comp = evaluate_comparability(corpus, matrix, wo)
    synth = synthesize(corpus, matrix, wo, comp)
    write_json(work / "comparability.json", comp)
    write_json(work / "synthesis.json", synth)
    c = comp["counts"]
    print(f"DIMENSIONS: {comp['dimensions']}")
    print(f"PAIRS: {c['comparable_pairs']} comparable | {c['noncomparable_pairs']} noncomparable | "
          f"{c['unreported_pairs']} unreported")
    for g in comp["comparable_groups"]:
        print(f"  COMPARABLE GROUP {g['group_id']}: {g['documents']} signature={g['signature']}")
    for s in comp["noncomparable_singletons"]:
        print(f"  NONCOMPARABLE SINGLETON: {s['documents']} reasons={s['difference_reasons']}")
    for u in comp["unreported_groups"]:
        print(f"  UNREPORTED GATE GROUP: {u['documents']} missing={u['unreported_gates']}")
    for g in synth["groups"]:
        pooled = {k: {"n": v.get("n"), "mean": v.get("mean"), "unit": v.get("unit")}
                  for k, v in g["numeric_fields"].items() if v.get("pooled")}
        print(f"  SYNTHESIS {g['group_id']}: documents={g['documents']} numeric_pooled={pooled}")
    print(f"SYNTHESIS: {len(synth['groups'])} groups, {len(synth['excluded'])} excluded entries, "
          f"pooled_docs={synth['pooled_documents']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
