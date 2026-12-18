#!/usr/bin/env python3
"""Independent dual-rating comparison, agreement statistics and adjudication gate.

  python3 compare_ratings.py --work /app/work

Validates rater_a.json and rater_b.json (same keys, levels in scale, evidence quotes
verbatim in the submission, failure_type consistent with the level), computes exact /
adjacent agreement and quadratic weighted kappa per dimension, lists major disagreements
(|a-b| >= 2).  Every major disagreement must be adjudicated in work/adjudication.json with
a final level, rationale, evidence and cause; anchor_ambiguity causes must propose an
anchor revision.  When complete, writes work/agreement.json and work/final_ratings.json.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bmlib as B

CAUSES = ["prompt_ambiguity", "reference_gap", "anchor_ambiguity", "execution_error", "rater_error", "other"]


def validate_ratings(work, inputs, config, name):
    doc = B.read_json(work / name)
    errs = []
    if not doc or not isinstance(doc.get("ratings"), list):
        return None, [f"work/{name} missing or has no ratings list"]
    subs = {s["submission_id"]: s for s in (B.read_json(work / "submissions.json", {}) or {}).get("submissions", [])}
    items = {it["item_id"] for it in (B.read_json(work / "items.json", {}) or {}).get("items", [])}
    dims = config["dimensions"]
    min_l, max_l = config["score_scale"]["min"], config["score_scale"]["max"]
    for i, r in enumerate(doc["ratings"]):
        sid, iid, dim = r.get("submission_id"), r.get("item_id"), r.get("dimension")
        key = f"{sid}/{iid}/{dim}"
        if sid not in subs:
            errs.append(f"{name}: rating[{i}] unknown submission {sid!r}")
            continue
        if iid not in items:
            errs.append(f"{name}: rating[{i}] unknown item {iid!r}")
            continue
        if dim not in dims:
            errs.append(f"{name}: rating[{i}] dimension {dim!r} not in config dimensions")
            continue
        lv = r.get("level")
        if not isinstance(lv, int) or isinstance(lv, bool) or not (min_l <= lv <= max_l):
            errs.append(f"{name}: rating[{i}] ({key}) level {lv!r} outside {min_l}..{max_l}")
            continue
        ev = r.get("evidence")
        if not isinstance(ev, list) or not ev:
            errs.append(f"{name}: rating[{i}] ({key}) needs evidence [{locator, quote}] from the submission")
        else:
            for j, e in enumerate(ev):
                if not isinstance(e, dict):
                    errs.append(f"{name}: rating[{i}] evidence[{j}] must be an object")
                    continue
                ok, msg = B.resolve_sub_evidence(subs[sid], e.get("locator"), e.get("quote"))
                if not ok:
                    errs.append(f"{name}: rating[{i}] ({key}) evidence[{j}]: {msg}")
        ft = r.get("failure_type")
        if ft not in B.FAILURE_TYPES:
            errs.append(f"{name}: rating[{i}] ({key}) failure_type {ft!r} invalid")
        elif lv < max_l and ft == "none":
            errs.append(f"{name}: rating[{i}] ({key}) level {lv} < {max_l} must assign a failure_type "
                        f"(prompt_ambiguity/reference_gap/anchor_ambiguity/execution_error/rater_error/other)")
        elif lv == max_l and ft != "none":
            errs.append(f"{name}: rating[{i}] ({key}) full level {lv} must use failure_type='none'")
        if ft in ("prompt_ambiguity", "reference_gap", "anchor_ambiguity", "rater_error", "other") and \
                len(str(r.get("note", "")).strip()) < 8:
            errs.append(f"{name}: rating[{i}] ({key}) failure_type {ft} needs a note (>=8 chars)")
    if doc.get("blind_to_other") is not True:
        errs.append(f"{name}: blind_to_other must be true (the two passes must be independent)")
    # expected coverage
    expected = set()
    for sid, s in subs.items():
        for d in dims:
            expected.add((sid, s.get("item_id"), d))
    got = {(r.get("submission_id"), r.get("item_id"), r.get("dimension")) for r in doc["ratings"]}
    if got != expected:
        miss = sorted(expected - got)[:8]
        extra = sorted(got - expected)[:8]
        errs.append(f"{name}: ratings do not exactly cover every submission x item x dimension "
                    f"(missing={miss}, extra={extra})")
    return doc, errs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--require-adjudication", action="store_true", default=True)
    args = ap.parse_args()
    work = Path(args.work)
    inputs = B.read_json(work / "inputs.json")
    config = inputs["config"] if inputs else None
    if not config:
        B.die("work/inputs.json missing; run ingest.py first")
    a_doc, a_errs = validate_ratings(work, inputs, config, "rater_a.json")
    b_doc, b_errs = validate_ratings(work, inputs, config, "rater_b.json")
    errs = a_errs + b_errs
    if errs:
        for e in errs:
            print("ERROR:", e)
        B.die(f"E_RATINGS_INVALID: {len(errs)} rating validation errors")
    scale = config["score_scale"]
    try:
        stats = B.agreement_stats(a_doc["ratings"], b_doc["ratings"], scale["min"], scale["max"])
    except ValueError as e:
        B.die(f"E_RATINGS_MISMATCH: {e}")
    stats["case_id"] = inputs.get("case_id")
    stats["generated_at"] = B.now()
    stats["rater_a_pass"] = a_doc.get("pass_order", "first")
    stats["rater_b_pass"] = b_doc.get("pass_order", "second")
    stats["independence_note"] = a_doc.get("independence_note") or b_doc.get("independence_note") or ""

    # adjudication
    adj_doc = B.read_json(work / "adjudication.json", {}) or {}
    pairs = adj_doc.get("pairs", []) if isinstance(adj_doc, dict) else (adj_doc or [])
    major = {(m["submission_id"], m["item_id"], m["dimension"]): m for m in stats["major_disagreements"]}
    minor = {(m["submission_id"], m["item_id"], m["dimension"]): m for m in stats["minor_disagreements"]}
    subs = {s["submission_id"]: s for s in (B.read_json(work / "submissions.json", {}) or {}).get("submissions", [])}
    anchors = B.read_json(work / "anchors.json", {}) or {}
    anchor_dims = {d.get("dimension"): d for d in anchors.get("dimensions", [])}
    adj_errs = []
    adj_keys = set()
    for i, p in enumerate(pairs):
        key = (p.get("submission_id"), p.get("item_id"), p.get("dimension"))
        if key not in major and key not in minor:
            adj_errs.append(f"adjudication[{i}]: {key} is not an A/B disagreement (major or minor)")
            continue
        if key in adj_keys:
            adj_errs.append(f"adjudication[{i}]: duplicate pair {key}")
            continue
        adj_keys.add(key)
        res = p.get("resolution") or {}
        fl = res.get("final_level")
        if not isinstance(fl, int) or not (scale["min"] <= fl <= scale["max"]):
            adj_errs.append(f"adjudication[{i}] {key}: resolution.final_level {fl!r} outside scale")
        if len(str(res.get("rationale", "")).strip()) < 25:
            adj_errs.append(f"adjudication[{i}] {key}: resolution.rationale must explain the decision (>=25 chars)")
        ev = res.get("evidence")
        if not isinstance(ev, list) or not ev:
            adj_errs.append(f"adjudication[{i}] {key}: resolution.evidence needs a quote from the submission")
        else:
            for j, e in enumerate(ev):
                if isinstance(e, dict):
                    ok, msg = B.resolve_sub_evidence(subs.get(key[0], {"submission_id": key[0], "text": ""}),
                                                     e.get("locator"), e.get("quote"))
                    if not ok:
                        adj_errs.append(f"adjudication[{i}] {key}: evidence[{j}]: {msg}")
                else:
                    adj_errs.append(f"adjudication[{i}] {key}: evidence[{j}] must be an object")
        cause = p.get("cause")
        if cause not in CAUSES:
            adj_errs.append(f"adjudication[{i}] {key}: cause must be one of {CAUSES}")
        if cause == "anchor_ambiguity":
            ar = p.get("anchor_revision")
            if not isinstance(ar, dict):
                adj_errs.append(f"adjudication[{i}] {key}: anchor_ambiguity needs anchor_revision "
                                f"{{dimension, level, issue, revised_observable}}")
            else:
                ad = ar.get("dimension") or key[2]
                if ad not in anchor_dims:
                    adj_errs.append(f"adjudication[{i}] {key}: anchor_revision.dimension {ad!r} unknown")
                lv = ar.get("level")
                if not isinstance(lv, int) or not (scale["min"] <= lv <= scale["max"]):
                    adj_errs.append(f"adjudication[{i}] {key}: anchor_revision.level {lv!r} outside scale")
                if len(str(ar.get("issue", "")).strip()) < 20:
                    adj_errs.append(f"adjudication[{i}] {key}: anchor_revision.issue must state the anchor defect (>=20 chars)")
                if len(str(ar.get("revised_observable", "")).strip()) < 30:
                    adj_errs.append(f"adjudication[{i}] {key}: anchor_revision.revised_observable must be an "
                                    f"observable phenomenon (>=30 chars)")
    if adj_errs:
        for e in adj_errs:
            print("ERROR:", e)
        B.die(f"E_ADJUDICATION_INVALID: {len(adj_errs)} adjudication errors")

    missing_major = [m for k, m in major.items() if k not in adj_keys]
    stats["adjudicated_pairs"] = len(adj_keys)
    stats["adjudicated_major"] = sum(1 for k in adj_keys if k in major)
    stats["adjudicated_minor"] = sum(1 for k in adj_keys if k in minor and k not in major)
    stats["unadjudicated_major"] = missing_major
    B.write_json(work / "agreement.json", stats)

    if missing_major:
        print(f"AGREEMENT computed: n_pairs={stats['n_pairs']} exact={stats['overall']['exact_agreement']} "
              f"major={len(major)} minor={len(minor)}")
        print(f"UNADJUDICATED MAJOR DISAGREEMENTS ({len(missing_major)}):")
        for m in missing_major:
            print(f"  - {m['submission_id']}/{m['item_id']}/{m['dimension']}: A={m['rater_a']} B={m['rater_b']} diff={m['diff']}")
        print("Write work/adjudication.json with resolution for each pair (see reference/design_schema.md) and rerun.")
        sys.exit(2)

    finals, resolved, _ = B.final_levels(a_doc["ratings"], b_doc["ratings"], {"pairs": pairs},
                                         scale["min"], scale["max"])
    B.write_json(work / "final_ratings.json", {
        "case_id": inputs.get("case_id"), "generated_at": B.now(),
        "scale": scale, "dimensions": config["dimensions"],
        "ratings": finals, "adjudicated": resolved,
        "method_note": "final level = adjudicated final_level for adjudicated pairs; otherwise mean of A/B "
                       "rounded half up (exact agreement keeps the value).",
    })
    print(f"AGREEMENT OK: n_pairs={stats['n_pairs']} exact={stats['overall']['exact_agreement']:.2%} "
          f"adjacent={stats['overall']['adjacent_agreement']:.2%} "
          f"kappa={stats['overall']['quadratic_weighted_kappa']} major={len(major)} minor={len(minor)} "
          f"adjudicated={len(adj_keys)}")
    for d, s in stats["dimensions"].items():
        print(f"  {d}: exact={s['exact_agreement']:.2%} adjacent={s['adjacent_agreement']:.2%} "
              f"mean|d|={s['mean_abs_diff']} kappa={s['quadratic_weighted_kappa']}")


if __name__ == "__main__":
    main()
