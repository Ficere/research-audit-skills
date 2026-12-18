#!/usr/bin/env python3
"""Quality gate for the writing-benchmark & evaluation workflow.

  python3 validate.py --work /app/work [--outputs /app/output]

Recomputes agreement, final levels, item/submission scores and failure counts from the
items, submissions, anchors, rater A/B files and adjudication.  Rejects: design defects
(unanchored must-include points, non-observable anchors, uncovered must-include points,
fabricated numbers in reference answers, altered provided submissions), unadjudicated major
disagreements, score/report numbers that disagree with recomputation, missing anchor
revisions for anchor-ambiguity causes, missing evidence quotes, and missing output_contract
fields.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bmlib as B
import check_design as CD
import compare_ratings as CR


def _agreement_recompute(work, inputs, config):
    a_doc = B.read_json(work / "rater_a.json")
    b_doc = B.read_json(work / "rater_b.json")
    return B.agreement_stats(a_doc["ratings"], b_doc["ratings"],
                             config["score_scale"]["min"], config["score_scale"]["max"])


def validate_work(work: Path):
    errs, warns = [], []
    inputs = B.read_json(work / "inputs.json")
    if not inputs:
        return ["work/inputs.json missing; run ingest.py first"], warns, {}
    config = inputs["config"]
    scale = config["score_scale"]
    d_errs, d_warns, d_stats = CD.validate_design(work)
    errs += d_errs
    warns += d_warns
    items = (B.read_json(work / "items.json", {}) or {}).get("items", [])
    subs = (B.read_json(work / "submissions.json", {}) or {}).get("submissions", [])
    anchors = B.read_json(work / "anchors.json", {}) or {}
    a_doc, a_errs = CR.validate_ratings(work, inputs, config, "rater_a.json")
    b_doc, b_errs = CR.validate_ratings(work, inputs, config, "rater_b.json")
    errs += a_errs + b_errs
    if a_doc is None or b_doc is None:
        return errs, warns, {"design": d_stats}
    try:
        stats = _agreement_recompute(work, inputs, config)
    except ValueError as e:
        errs.append(f"ratings cannot be compared: {e}")
        return errs, warns, {"design": d_stats}
    agreement = B.read_json(work / "agreement.json")
    if not agreement:
        errs.append("work/agreement.json missing; run compare_ratings.py")
    else:
        for k in ("n_pairs", "exact_agreement", "adjacent_agreement", "mean_abs_diff", "quadratic_weighted_kappa"):
            if agreement.get("overall", {}).get(k) != stats["overall"].get(k):
                errs.append(f"agreement.overall.{k} does not match recomputation")
        for d, s in stats["dimensions"].items():
            if agreement.get("dimensions", {}).get(d) != s:
                errs.append(f"agreement.dimensions.{d} does not match recomputation")
        if {tuple(m.values()) for m in []} or \
           {(m["submission_id"], m["item_id"], m["dimension"], m["rater_a"], m["rater_b"]) for m in agreement.get("major_disagreements", [])} != \
           {(m["submission_id"], m["item_id"], m["dimension"], m["rater_a"], m["rater_b"]) for m in stats["major_disagreements"]}:
            errs.append("agreement.major_disagreements does not match recomputation")
        adj_doc = B.read_json(work / "adjudication.json", {}) or {}
        pairs = adj_doc.get("pairs", []) if isinstance(adj_doc, dict) else (adj_doc or [])
        if agreement.get("adjudicated_pairs") != len(pairs):
            errs.append("agreement.adjudicated_pairs != number of adjudication pairs")
        if agreement.get("unadjudicated_major"):
            errs.append(f"unadjudicated major disagreements remain: {len(agreement['unadjudicated_major'])}")
    finals_doc = B.read_json(work / "final_ratings.json")
    if not finals_doc:
        errs.append("work/final_ratings.json missing; run compare_ratings.py after adjudication")
        return errs, warns, {"design": d_stats}
    adj_doc = B.read_json(work / "adjudication.json", {}) or {}
    pairs = adj_doc.get("pairs", []) if isinstance(adj_doc, dict) else (adj_doc or [])
    exp_finals, exp_resolved, missing = B.final_levels(a_doc["ratings"], b_doc["ratings"], {"pairs": pairs},
                                                       scale["min"], scale["max"])
    if missing:
        errs.append(f"{len(missing)} major disagreements still lack adjudication")
    got = {(f["submission_id"], f["item_id"], f["dimension"]): f.get("level") for f in finals_doc.get("ratings", [])}
    exp = {(f["submission_id"], f["item_id"], f["dimension"]): f["level"] for f in exp_finals}
    if got != exp:
        errs.append("final_ratings.json levels do not match recomputation from rater A/B + adjudication")
    if any(v is None for v in got.values()):
        errs.append("final_ratings.json contains unresolved levels")

    scores = B.read_json(work / "scores.json")
    if not scores:
        errs.append("work/scores.json missing; run score.py")
    else:
        exp_scores = B.compute_scores(exp_finals, subs, items, config)
        if scores.get("item_scores") != exp_scores["item_scores"]:
            errs.append("scores.json item_scores do not match recomputation")
        if scores.get("submission_overall") != exp_scores["submission_overall"]:
            errs.append("scores.json submission_overall do not match recomputation")
        if scores.get("per_dimension") != exp_scores["per_dimension"]:
            errs.append("scores.json per_dimension do not match recomputation")
        if scores.get("case_id") != inputs.get("case_id"):
            errs.append("scores.json case_id mismatch")

    fa = B.read_json(work / "failure_analysis.json")
    if not fa:
        errs.append("work/failure_analysis.json missing; run score.py")
    else:
        # recompute total failure counts from raters
        ft_counts = {}
        for doc in (a_doc, b_doc):
            for r in doc.get("ratings", []):
                t = r.get("failure_type")
                if t and t != "none":
                    ft_counts[t] = ft_counts.get(t, 0) + 1
        if fa.get("total_failure_counts") != ft_counts:
            errs.append("failure_analysis.total_failure_counts do not match rater failure_types")
        for itf in fa.get("items", []):
            if itf.get("dominant_failure_types") and not itf.get("suggestions"):
                errs.append(f"failure_analysis item {itf.get('item_id')}: dominant failure types need suggestions")

    rev_doc = B.read_json(work / "anchor_revisions.json")
    if not rev_doc:
        errs.append("work/anchor_revisions.json missing; run score.py")
    else:
        need = [p for p in pairs if p.get("cause") == "anchor_ambiguity"]
        if len(rev_doc.get("revisions", [])) != len(need):
            errs.append(f"anchor_revisions has {len(rev_doc.get('revisions', []))} entries but {len(need)} "
                        f"anchor_ambiguity adjudications need a revision")
        anchor_by_dim = {d.get("dimension"): d for d in anchors.get("dimensions", [])}
        for i, rv in enumerate(rev_doc.get("revisions", [])):
            d = anchor_by_dim.get(rv.get("dimension"))
            if not d:
                errs.append(f"anchor revision {i}: unknown dimension {rv.get('dimension')!r}")
                continue
            lv = next((x for x in d.get("levels", []) if x.get("level") == rv.get("level")), None)
            if not lv:
                errs.append(f"anchor revision {i}: level {rv.get('level')!r} not in anchors")
            elif lv.get("observable") != rv.get("old_observable"):
                errs.append(f"anchor revision {i}: old_observable does not match the anchors used")
            if len(str(rv.get("revised_observable", "")).strip()) < 30:
                errs.append(f"anchor revision {i}: revised_observable too short")

    stats = {
        "case_id": inputs.get("case_id"),
        "items": len(items), "submissions": len(subs),
        "calibration_submissions": sum(1 for s in subs if s.get("source") == "calibration"),
        "provided_submissions": sum(1 for s in subs if s.get("source") == "provided"),
        "rater_pairs": stats["n_pairs"],
        "exact_agreement": stats["overall"]["exact_agreement"],
        "adjacent_agreement": stats["overall"]["adjacent_agreement"],
        "kappa": stats["overall"]["quadratic_weighted_kappa"],
        "major_disagreements": len(stats["major_disagreements"]),
        "minor_disagreements": len(stats["minor_disagreements"]),
        "adjudicated_pairs": len(pairs),
        "anchor_revisions": len((rev_doc or {}).get("revisions", [])),
        "design": d_stats,
    }
    return errs, warns, stats


def validate_outputs(work: Path, out: Path):
    errs, warns = [], []
    inputs = B.read_json(work / "inputs.json")
    config = inputs["config"]
    required = ["evaluation_report.md", "items.json", "reference_answers.json", "anchors.json",
                "anchor_revisions.json", "submissions.json", "ratings.json", "agreement.json",
                "scores.json", "failure_analysis.json", "evidence_map.json", "change_log.json",
                "reproducibility.json", "status.json", "result.json"]
    for f in required:
        if not (out / f).exists():
            errs.append(f"required output missing: {f}")
    if errs:
        return errs, warns
    for f in ("items.json", "reference_answers.json", "anchors.json", "anchor_revisions.json",
              "submissions.json", "agreement.json", "scores.json", "failure_analysis.json"):
        if (work / f).exists() and (out / f).exists():
            if B.sha256_bytes((work / f).read_bytes()) != B.sha256_bytes((out / f).read_bytes()):
                errs.append(f"output {f} differs from the validated work/{f} (edited after export?)")
    scores = B.read_json(out / "scores.json", {})
    fa = B.read_json(out / "failure_analysis.json", {})
    agree = B.read_json(out / "agreement.json", {})
    rep = B.read_text(out / "evaluation_report.md")
    for it in scores.get("item_scores", []):
        iid = it["item_id"]
        if iid not in rep:
            errs.append(f"evaluation_report.md omits item {iid}")
        if it.get("mean_score_percent") is not None and f"{it['mean_score_percent']:.1f}%" not in rep:
            errs.append(f"evaluation_report.md omits mean score {it['mean_score_percent']:.1f}% for {iid}")
        for row in it.get("submissions", []):
            if row.get("complete") and f"{row['score_percent']:.1f}%" not in rep:
                errs.append(f"evaluation_report.md omits {row['score_percent']:.1f}% for {iid}/{row['submission_id']}")
    for itf in fa.get("items", []):
        for t in itf.get("dominant_failure_types", []):
            if t not in rep:
                errs.append(f"evaluation_report.md omits failure type {t} for item {itf.get('item_id')}")
    if f"{agree.get('overall', {}).get('exact_agreement', 0):.1%}" not in rep:
        errs.append("evaluation_report.md does not state the overall exact agreement")
    for s in scores.get("submission_overall", []):
        if s.get("mean_score_percent") is not None and f"{s['mean_score_percent']:.1f}%" not in rep:
            errs.append(f"evaluation_report.md omits overall score {s['mean_score_percent']:.1f}% for {s['submission_id']}")
    # ratings.json
    ratings = B.read_json(out / "ratings.json", {})
    final = (B.read_json(work / "final_ratings.json", {}) or {}).get("ratings", [])
    if len(ratings.get("final", [])) != len(final):
        errs.append("ratings.json final count does not match final_ratings.json")
    # evidence map
    em = B.read_json(out / "evidence_map.json", {})
    n_pairs = agree.get("n_pairs", 0)
    if len(em.get("entries", [])) != n_pairs:
        errs.append(f"evidence_map entries ({len(em.get('entries', []))}) != rater pairs ({n_pairs})")
    for e in em.get("entries", [])[:400]:
        if not e.get("quotes"):
            errs.append(f"evidence_map entry {e.get('submission_id')}/{e.get('item_id')}/{e.get('dimension')} has no verified quotes")
            break
    # reproducibility
    rp = B.read_json(out / "reproducibility.json", {})
    if not rp.get("repeat_runs") or len(rp["repeat_runs"]) < 2 or not all(r.get("identical") for r in rp["repeat_runs"]):
        errs.append("reproducibility.json needs >=2 repeat runs of the deterministic scoring with identical digests")
    if not rp.get("commands"):
        errs.append("reproducibility.json needs the commands used")
    for f, h in (rp.get("file_sha256") or {}).items():
        p = out / f
        if not p.exists():
            errs.append(f"reproducibility.json lists missing file {f}")
        elif B.sha256_bytes(p.read_bytes()) != h:
            errs.append(f"reproducibility.json hash mismatch for {f}")
    # change log / status
    cl = B.read_json(out / "change_log.json", {})
    if cl.get("items") != len(scores.get("item_scores", [])):
        errs.append("change_log.items count mismatch")
    st = B.read_json(out / "status.json", {})
    if st.get("status") not in ("ok", "partial", "failed"):
        errs.append("status.json status invalid")
    # result.json
    res = B.read_json(out / "result.json", {})
    if not isinstance(res, dict):
        errs.append("result.json missing/invalid")
        return errs, warns
    if res.get("case_id") != inputs.get("case_id"):
        errs.append("result.json case_id mismatch")
    if res.get("status") not in ("ok", "partial", "failed"):
        errs.append("result.json status invalid")
    for key in (inputs.get("output_contract") or {}):
        if key == "case_id":
            continue
        val = res.get(key)
        if val in (None, ""):
            errs.append(f"result.json missing output_contract field {key!r}")
        elif isinstance(val, str) and not (out / val).exists():
            errs.append(f"result.json field {key!r} -> missing file {val!r}")
    return errs, warns


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--outputs", default=None)
    args = ap.parse_args()
    errs, warns, stats = validate_work(Path(args.work))
    if args.outputs:
        oerrs, owarns = validate_outputs(Path(args.work), Path(args.outputs))
        errs += oerrs
        warns += owarns
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    for w in warns:
        print("WARN:", w)
    for e in errs:
        print("ERROR:", e)
    print("VALIDATE " + ("PASS" if not errs else f"FAIL ({len(errs)} errors)"))
    sys.exit(0 if not errs else 2)


if __name__ == "__main__":
    main()
