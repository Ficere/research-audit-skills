#!/usr/bin/env python3
"""Compare observed run metrics against values reported in the paper/source,
using only pre-declared tolerances. No tolerance -> no pass/fail verdict."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from reprolib import as_float, now_iso, read_json, write_json  # noqa: E402


def parse_tolerance(raw):
    """Return normalized tolerance dict or None."""
    if raw is None:
        return None
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return {"type": "abs", "value": float(raw)}
    if isinstance(raw, str):
        s = raw.strip()
        m = re.search(r"(\d+(?:\.\d+)?)\s*%", s)
        if m:
            return {"type": "rel", "value": float(m.group(1)) / 100.0, "raw": raw}
        m = re.search(r"(rel|relative|abs|absolute)?\s*(?:±|\+/-|\+-)?\s*(\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)", s, re.I)
        if m:
            kind = (m.group(1) or "abs").lower()
            return {"type": "rel" if kind.startswith("rel") else "abs", "value": float(m.group(2)), "raw": raw}
        return None
    if isinstance(raw, dict):
        out = {"raw": raw}
        if raw.get("type") in ("abs", "absolute"):
            out.update(type="abs", value=as_float(raw.get("value", raw.get("abs", raw.get("atol")))))
        elif raw.get("type") in ("rel", "relative"):
            out.update(type="rel", value=as_float(raw.get("value", raw.get("rel", raw.get("rtol")))))
        else:
            a = as_float(raw.get("abs", raw.get("atol")))
            r = as_float(raw.get("rel", raw.get("rtol")))
            if raw.get("percent") is not None:
                r = as_float(raw.get("percent"))
                r = r / 100.0 if r is not None else None
            if a is not None and r is not None:
                out.update(type="both", value=a, rel=r)
            elif a is not None:
                out.update(type="abs", value=a)
            elif r is not None:
                out.update(type="rel", value=r)
            else:
                return None
        if out.get("value") is None and out.get("rel") is None:
            return None
        return out
    return None


def tol_thresholds(tol):
    if not tol:
        return None, None
    t, v = tol.get("type"), tol.get("value")
    if t == "abs":
        return abs(v), None
    if t == "rel":
        return None, abs(v)
    if t == "both":
        return abs(tol.get("value")), abs(tol.get("rel"))
    return None, None


def lookup_metric(metrics: dict, name: str):
    if not isinstance(metrics, dict):
        return None
    if name in metrics:
        return metrics[name]
    low = {str(k).lower(): v for k, v in metrics.items()}
    if name.lower() in low:
        return low[name.lower()]
    tail = name.split(".")[-1].lower()
    for k, v in low.items():
        if k.split(".")[-1] == tail:
            return v
    norm = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    for k, v in low.items():
        if re.sub(r"[^a-z0-9]+", "_", k).strip("_") == norm:
            return v
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--plan", default=None)
    a = ap.parse_args()
    work = Path(a.work)
    plan = read_json(a.plan or (work / "repro_plan.json"), {}) or {}
    run_log = read_json(work / "run_log.json", {}) or {}
    metrics = plan.get("metrics") or []
    runs = run_log.get("runs", [])
    ok_runs = [r for r in runs if r.get("status") == "ok"]

    comparisons = []
    n = 0
    for m in metrics:
        if not isinstance(m, dict):
            continue
        name = str(m.get("name") or m.get("metric") or m.get("metric_id") or "")
        if not name:
            continue
        cid = m.get("candidate_id")
        rid = m.get("run_id")
        targets = []
        if rid:
            targets = [r for r in runs if r.get("run_id") == rid]
        elif cid:
            targets = [r for r in runs if r.get("candidate_id") == cid]
        else:
            targets = ok_runs or runs
        if not targets:
            targets = [None]
        for r in targets:
            n += 1
            paper_value = as_float(m.get("paper_value", m.get("paper", m.get("reported"))))
            paper_locator = m.get("paper_locator") or m.get("locator")
            unit = m.get("unit")
            tol = parse_tolerance(m.get("tolerance"))
            tol_source = m.get("tolerance_source")
            predeclared = m.get("predeclared", bool(tol and tol_source))
            obs = lookup_metric(r.get("observed_metrics", {}), name) if r else None
            obs = as_float(obs)
            rec = {
                "comparison_id": m.get("comparison_id") or f"cmp_{n:03d}",
                "metric": name, "unit": unit,
                "candidate_id": (r or {}).get("candidate_id") if r else cid,
                "run_id": (r or {}).get("run_id") if r else rid,
                "paper_value": paper_value, "paper_locator": paper_locator,
                "observed": obs,
                "delta": None, "rel_delta": None,
                "tolerance": tol, "tolerance_type": (tol or {}).get("type"),
                "tolerance_source": tol_source, "predeclared": bool(predeclared),
                "within_tolerance": None, "status": "unresolved",
                "note": m.get("note"),
            }
            if paper_value is None:
                rec["status"] = "not_reported_in_source"
            elif obs is None:
                rec["status"] = "not_measured"
                if r is not None and r.get("status") != "ok":
                    rec["note"] = f"run status={r.get('status')}"
            elif tol is None:
                rec["status"] = "no_predeclared_tolerance"
                rec["delta"] = round(obs - paper_value, 12)
                rec["rel_delta"] = round((obs - paper_value) / paper_value, 12) if paper_value else None
            else:
                delta = obs - paper_value
                rel = delta / paper_value if paper_value != 0 else None
                abs_t, rel_t = tol_thresholds(tol)
                checks = []
                if abs_t is not None:
                    checks.append(abs(delta) <= abs_t + 1e-15)
                if rel_t is not None:
                    checks.append(rel is not None and abs(rel) <= rel_t + 1e-15)
                ok = all(checks) if checks else None
                rec.update(delta=round(delta, 12), rel_delta=round(rel, 12) if rel is not None else None,
                           abs_threshold=abs_t, rel_threshold=rel_t,
                           within_tolerance=bool(ok) if ok is not None else None)
                if not predeclared:
                    rec["status"] = "tolerance_not_predeclared"
                elif ok is None:
                    rec["status"] = "unresolved"
                else:
                    rec["status"] = "pass" if ok else "fail"
                if not predeclared and ok is not None:
                    rec["note"] = "tolerance present but not declared before the run; not used for verdict"
            comparisons.append(rec)

    comp = {"generated_at": now_iso(), "comparisons": comparisons,
            "summary": {s: sum(1 for c in comparisons if c["status"] == s) for s in
                        sorted({c["status"] for c in comparisons})} if comparisons else {}}
    comp["run_ids"] = [r.get("run_id") for r in runs]
    write_json(work / "comparisons.json", comp)
    print("COMPARE " + json.dumps({"comparisons": len(comparisons), "summary": comp["summary"],
                                   "verdicts": [{"metric": c["metric"], "candidate": c["candidate_id"],
                                                 "observed": c["observed"], "paper": c["paper_value"],
                                                 "status": c["status"]} for c in comparisons[:20]]},
                                  ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
