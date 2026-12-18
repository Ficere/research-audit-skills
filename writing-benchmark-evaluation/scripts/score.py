#!/usr/bin/env python3
"""Compute final ratings, item/submission scores, failure analysis and anchor revisions.

  python3 score.py --work /app/work

Requires work/final_ratings.json (from compare_ratings.py after adjudication).
Deterministic: rerunning on the same inputs yields identical scores.json/failure_analysis.json.
Writes work/scores.json, work/failure_analysis.json, work/anchor_revisions.json.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bmlib as B

CAUSE_PRIORITY = ["prompt_ambiguity", "reference_gap", "anchor_ambiguity", "execution_error", "rater_error", "other"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    work = Path(args.work)
    inputs = B.read_json(work / "inputs.json")
    config = inputs["config"]
    items = (B.read_json(work / "items.json", {}) or {}).get("items", [])
    subs = (B.read_json(work / "submissions.json", {}) or {}).get("submissions", [])
    anchors = B.read_json(work / "anchors.json", {}) or {}
    final_doc = B.read_json(work / "final_ratings.json")
    a_doc = B.read_json(work / "rater_a.json", {}) or {}
    b_doc = B.read_json(work / "rater_b.json", {}) or {}
    adj_doc = B.read_json(work / "adjudication.json", {}) or {}
    if not final_doc:
        B.die("work/final_ratings.json missing; run compare_ratings.py after adjudication")
    finals = final_doc["ratings"]
    if any(f.get("level") is None for f in finals):
        B.die("E_UNRESOLVED: final_ratings.json still has unresolved levels; finish adjudication first")

    # index failure types from both raters (one entry per rating, not deduplicated)
    ft_by_key = {}
    for doc in (a_doc, b_doc):
        for r in doc.get("ratings", []):
            k = (r["submission_id"], r["item_id"], r["dimension"])
            ft_by_key.setdefault(k, []).append(r.get("failure_type", "other"))

    scores = B.compute_scores(finals, subs, items, config)
    scores["case_id"] = inputs.get("case_id")
    scores["generated_at"] = B.now()

    # failure analysis per item
    item_failure = []
    total_counts = {}
    for it in items:
        iid = it["item_id"]
        counts = {}
        sub_failures = []
        for s in subs:
            if s.get("item_id") != iid:
                continue
            sid = s["submission_id"]
            types = []
            for d in config["dimensions"]:
                for t in ft_by_key.get((sid, iid, d), []):
                    if t and t != "none":
                        types.append(t)
                        counts[t] = counts.get(t, 0) + 1
                        total_counts[t] = total_counts.get(t, 0) + 1
            sub_failures.append({"submission_id": sid, "failure_types": sorted(set(types))})
        dom = sorted([k for k, v in counts.items() if v == max(counts.values())],
                     key=lambda x: CAUSE_PRIORITY.index(x) if x in CAUSE_PRIORITY else 99) if counts else []
        item_failure.append({
            "item_id": iid, "type": it.get("type"), "difficulty": it.get("difficulty"),
            "failure_counts": counts,
            "dominant_failure_types": dom[:2],
            "per_submission": sub_failures,
            "suggestions": [{"failure_type": t, "suggestion": B.FAILURE_SUGGESTIONS[t]} for t in dom[:2]],
        })
    fa = {
        "case_id": inputs.get("case_id"), "generated_at": B.now(),
        "failure_type_labels": B.FAILURE_LABELS,
        "total_failure_counts": total_counts,
        "items": item_failure,
        "overall_suggestions": [{"failure_type": t, "count": c, "suggestion": B.FAILURE_SUGGESTIONS[t]}
                                for t, c in sorted(total_counts.items(), key=lambda kv: (-kv[1], kv[0]))],
    }

    # anchor revisions from adjudication
    anchors_by_dim = {d.get("dimension"): d for d in anchors.get("dimensions", [])}
    revs = []
    for i, p in enumerate((adj_doc or {}).get("pairs", []) or []):
        if p.get("cause") != "anchor_ambiguity":
            continue
        ar = p.get("anchor_revision") or {}
        dim = ar.get("dimension") or p.get("dimension")
        lv = ar.get("level")
        d = anchors_by_dim.get(dim, {})
        old_obs = ""
        for x in d.get("levels", []):
            if x.get("level") == lv:
                old_obs = x.get("observable", "")
        revs.append({
            "revision_id": f"AR-{len(revs) + 1:02d}",
            "dimension": dim, "level": lv,
            "issue": ar.get("issue", ""),
            "old_observable": old_obs,
            "revised_observable": ar.get("revised_observable", ""),
            "evidence_pair": {"submission_id": p.get("submission_id"), "item_id": p.get("item_id"),
                              "dimension": p.get("dimension"), "rater_a": p.get("rater_a"),
                              "rater_b": p.get("rater_b"),
                              "final_level": (p.get("resolution") or {}).get("final_level")},
            "status": "proposed_for_next_anchor_version",
        })
    revisions = {
        "case_id": inputs.get("case_id"), "generated_at": B.now(),
        "anchors_version_used": anchors.get("version"),
        "proposed_version": "anchors-v2-proposed",
        "note": "Anchor defects trigger a revised anchor version for the next evaluation round; the anchors "
                "used for the current scores are not rewritten (reproducibility).",
        "revisions": revs,
    }

    # determinism digest (excludes generated_at)
    dig_scores = {k: v for k, v in scores.items() if k != "generated_at"}
    digest = B.sha256_text(json.dumps({"scores": dig_scores, "failure_analysis": {k: v for k, v in fa.items() if k != "generated_at"},
                                       "revisions": {k: v for k, v in revisions.items() if k != "generated_at"}},
                                      sort_keys=True, ensure_ascii=False))
    scores["determinism_digest"] = digest
    B.write_json(work / "scores.json", scores)
    B.write_json(work / "failure_analysis.json", fa)
    B.write_json(work / "anchor_revisions.json", revisions)

    n_items = len(scores["item_scores"])
    print(f"SCORE OK: items={n_items} submissions={len(subs)} digest={digest[:16]} "
          f"anchor_revisions={len(revs)}")
    for it in scores["item_scores"]:
        print(f"  {it['item_id']}: mean={it['mean_score_percent']}% "
              + " ".join(f"{r['submission_id']}={r['score_percent']}%" for r in it["submissions"]))
    print("  failure types: " + (", ".join(f"{k}:{v}" for k, v in total_counts.items()) or "none"))


if __name__ == "__main__":
    main()
