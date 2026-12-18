#!/usr/bin/env python3
"""Reproducibility & integrity gate for a tracking run.

It RECOMPUTES the run from subscription.json + records.json + state.json with the
same engine and compares the deterministic projections with run.json, then checks
structural invariants (alert keys, pending/cap, state snapshot, evidence
provenance) and the idempotency property (rerun on state_next adds no alerts).

Exit 0 = PASS, 1 = FAIL.
"""
from __future__ import annotations

import argparse
from pathlib import Path

from normlib import jload, parse_dt
from track import run_tracking


def proj(run):
    events = run.get("events", [])
    digest = run.get("digest", {})
    return {
        "window_key": run.get("window_key"),
        "window": run.get("window"),
        "continuity": (run.get("continuity") or {}).get("status"),
        "counts": run.get("counts"),
        "events": sorted((e.get("event_key"), e.get("type"), bool(e.get("alert")),
                          e.get("alert_reason"), e.get("work_key")) for e in events),
        "digest_id": digest.get("digest_id"),
        "digest_items": [(it.get("work_key"), tuple(it.get("types", [])), tuple(it.get("event_keys", [])))
                         for it in digest.get("items", [])],
        "digest_deferred": sorted(d.get("event_key") for d in digest.get("deferred", [])),
        "new_items": sorted(e.get("event_key") for e in run.get("new_items", [])),
        "updates": sorted(e.get("event_key") for e in run.get("updates", [])),
        "retractions": sorted(e.get("event_key") for e in run.get("retractions", [])),
        "corrections": sorted(e.get("event_key") for e in run.get("corrections", [])),
        "suppressed": {k: sorted(v) for k, v in (run.get("suppressed") or {}).items()},
        "alerted_keys": sorted(run.get("state_next", {}).get("alerted_event_keys", [])),
        "snapshot_keys": sorted(run.get("state_next", {}).get("snapshot", {}).keys()),
        "pending": sorted(p.get("event_key") for p in run.get("pending_after", [])),
        "warnings": run.get("warnings"),
        "source_incomplete": (run.get("source_coverage") or {}).get("incomplete"),
    }


def diff_proj(a, b, path=""):
    out = []
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a:
                out.append(f"{path}.{k}: missing in run.json")
            elif k not in b:
                out.append(f"{path}.{k}: extra in run.json")
            else:
                out += diff_proj(a[k], b[k], f"{path}.{k}" if path else k)
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            out.append(f"{path}: length run={len(a)} recomputed={len(b)}")
        for i, (x, y) in enumerate(zip(a, b)):
            if x != y:
                if len(out) < 12:
                    out.append(f"{path}[{i}]: run={x!r} recomputed={y!r}")
    elif a != b:
        out.append(f"{path}: run={a!r} recomputed={b!r}")
    return out


def validate_run(subscription, records_doc, state, run):
    errors, warnings = [], []
    if not isinstance(run, dict):
        return ["run.json must be an object"], warnings
    now = parse_dt(run.get("generated_at"), "UTC") or parse_dt("2026-01-01T00:00:00Z")
    subscription = dict(subscription or {})
    subscription.setdefault("case_id", subscription.get("subscription_id"))
    recomputed = run_tracking(subscription, records_doc or {}, state or {}, now)
    diffs = diff_proj(proj(recomputed), proj(run))
    for d in diffs[:30]:
        errors.append("run.json differs from recomputation: " + d)

    events = run.get("events") or []
    ev_by_key = {}
    for e in events:
        k = e.get("event_key")
        if not k:
            errors.append("event without event_key")
            continue
        if k in ev_by_key:
            errors.append(f"duplicate event_key {k}")
        ev_by_key[k] = e
    # evidence provenance against input records
    prov = {(str(r.get("source") or r.get("database") or r.get("provider") or r.get("origin") or "unknown").lower(),
             str(r.get("source_id") or r.get("id") or r.get("record_id") or r.get("entry_id") or ""))
            for r in (records_doc or {}).get("records", [])}
    for e in events:
        if not e.get("evidence"):
            errors.append(f"event {e.get('event_key')} has no evidence records")
        for evd in e.get("evidence", []):
            pair = (str(evd.get("source", "")).lower(), str(evd.get("source_id", "")))
            if prov and pair not in prov:
                errors.append(f"event {e.get('event_key')} cites record not in input: {pair}")
    # digest structural checks
    digest = run.get("digest") or {}
    policy = (subscription or {}).get("alert_policy") or {}
    cap = int(policy.get("max_items_per_digest", 20) or 20)
    items = digest.get("items") or []
    if len(items) > cap:
        errors.append(f"digest has {len(items)} items > max_items_per_digest {cap}")
    seen_ek = set()
    for it in items:
        for ek in it.get("event_keys", []):
            if ek in seen_ek:
                errors.append(f"event {ek} appears in more than one digest item")
            seen_ek.add(ek)
        for e in it.get("events", []):
            if not e.get("type"):
                errors.append(f"digest item {it.get('item_id')} has event without type")
    for ek in seen_ek:
        e = ev_by_key.get(ek)
        if not e:
            errors.append(f"digest references unknown event {ek}")
        elif not e.get("alert"):
            errors.append(f"digest includes event {ek} with alert=false ({e.get('alert_reason')})")
    include = {
        "new_discovery": True,
        "version_update": bool(policy.get("include_version_updates", True)),
        "retraction": bool(policy.get("include_retractions", True)),
        "correction": bool(policy.get("include_corrections", True)),
        "backfill_old": bool(policy.get("include_backfill", False)),
    }
    for ek in seen_ek:
        e = ev_by_key.get(ek)
        if e and not include.get(e.get("type"), False):
            errors.append(f"digest includes policy-suppressed type {e.get('type')} ({ek})")
    alerted = set(run.get("state_next", {}).get("alerted_event_keys", []))
    for ek in seen_ek:
        if ek not in alerted:
            errors.append(f"digest event {ek} missing from state_next.alerted_event_keys")
    # new items
    new_items = run.get("new_items") or []
    wk_seen = set()
    for e in new_items:
        if e.get("type") != "new_discovery":
            errors.append("new_items contains non-new_discovery event")
        if e.get("work_key") in wk_seen:
            errors.append(f"duplicate work in new_items: {e.get('work_key')}")
        wk_seen.add(e.get("work_key"))
        if not e.get("evidence"):
            errors.append(f"new item {e.get('work_key')} has no evidence")
        if e.get("work_key") not in (run.get("state_next", {}).get("snapshot") or {}):
            errors.append(f"new item {e.get('work_key')} missing from state_next.snapshot")
    # state snapshot integrity
    snap = run.get("state_next", {}).get("snapshot") or {}
    for k, e in snap.items():
        if e.get("work_key") != k:
            errors.append(f"snapshot key {k} != entry.work_key {e.get('work_key')}")
        if not isinstance(e.get("aliases"), list) or not e.get("aliases"):
            errors.append(f"snapshot entry {k} has no aliases (cannot dedup next window)")
    # continuity check independent of engine
    win = (subscription or {}).get("window") or {}
    prev_win = (state or {}).get("last_window") or {}
    p_end = parse_dt(prev_win.get("end"), subscription.get("timezone"))
    c_start = parse_dt(win.get("start"), subscription.get("timezone"))
    if p_end and c_start:
        want = "contiguous" if abs((c_start - p_end).total_seconds()) < 1 else ("gap" if c_start > p_end else "overlap")
        got = (run.get("continuity") or {}).get("status")
        if got != want:
            errors.append(f"continuity recorded {got!r} but windows imply {want!r}")
    # idempotency: rerun on state_next with same records must not re-alert known events
    rerun = run_tracking(subscription, records_doc or {}, run.get("state_next") or {}, now)
    pending_keys = {p.get("event_key") for p in (run.get("state_next") or {}).get("pending_alerts", [])}
    for it in rerun["digest"]["items"]:
        for ek in it["event_keys"]:
            if ek not in pending_keys:
                errors.append(f"idempotency violated: rerun re-alerts event {ek}")
    if not pending_keys and rerun["digest"]["items"]:
        errors.append("idempotency violated: rerun produced digest items without pending alerts")
    # expected idempotent digest = pending items
    if pending_keys:
        exp_alerts = len(pending_keys)
        if len(rerun["digest"]["items"]) > exp_alerts:
            warnings.append("rerun emitted more items than pending events")
    if run.get("window_key") and run["window_key"] != recomputed.get("window_key"):
        errors.append("window_key mismatch")
    return errors, warnings


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--subscription", default="")
    ap.add_argument("--records", default="")
    ap.add_argument("--state", default="")
    ap.add_argument("--run", default="")
    a = ap.parse_args()
    work = Path(a.work)
    sub = jload(Path(a.subscription) if a.subscription else work / "subscription.json")
    rec = jload(Path(a.records) if a.records else work / "records.json")
    st = jload(Path(a.state) if a.state else work / "state.json")
    run = jload(Path(a.run) if a.run else work / "run.json")
    if sub is None or rec is None or run is None:
        raise SystemExit("missing subscription.json / records.json / run.json")
    errors, warnings = validate_run(sub, rec, st or {}, run)
    for w in warnings:
        print("WARN", w)
    if errors:
        for e in errors[:40]:
            print("ERROR", e)
        print(f"RESULT: FAIL ({len(errors)} errors, {len(warnings)} warnings)")
        raise SystemExit(1)
    print(f"RESULT: PASS (0 errors, {len(warnings)} warnings)")
    print("EVENTS", len(run.get("events", [])), "ALERT_ITEMS", len((run.get("digest") or {}).get("items", [])),
          "NEW", len(run.get("new_items", [])))


if __name__ == "__main__":
    main()
