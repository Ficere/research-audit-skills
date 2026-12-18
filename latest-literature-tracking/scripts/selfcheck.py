#!/usr/bin/env python3
"""End-to-end self-check for latest-literature-tracking on a SYNTHETIC case.

Runs probe -> discover -> ingest -> track -> validate_tracking -> build_outputs,
then checks idempotency, window gap, digest cap/deferral, window boundaries,
normalization rules and a battery of negative mutations on run.json.

Usage: python3 selfcheck.py --work /path/to/work [--publish-example]
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from ingest import read_csv_records  # noqa: E402
from normlib import (jload, normalize_arxiv, normalize_doi, normalize_pmid, normalize_title,
                     parse_dt, record_type, title_key)  # noqa: E402
from track import cluster_records, run_tracking  # noqa: E402
from validate_tracking import validate_run  # noqa: E402

EXAMPLES = HERE.parent / "examples" / "synthetic_case"
CHECKS = []


def check(name, cond, detail=""):
    CHECKS.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + (f" :: {detail}" if detail and not cond else ""))


def run(cmd, expect=0):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable] + cmd, env=env, capture_output=True, text=True)
    if expect is not None and r.returncode != expect:
        print("STDOUT", r.stdout[-2500:])
        print("STDERR", r.stderr[-2500:])
        raise RuntimeError(f"command failed: {cmd} rc={r.returncode}")
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="work")
    ap.add_argument("--publish-example", action="store_true")
    a = ap.parse_args()
    root = Path(__file__).resolve().parent.parent
    work_root = Path(a.work).resolve()
    sc = work_root / "selfcheck"
    if sc.exists():
        shutil.rmtree(sc)
    inp, wk, out = sc / "input", sc / "work", sc / "out"
    inp.mkdir(parents=True)
    for name in ("case.json", "task.md"):
        shutil.copy2(EXAMPLES / name, inp / name)

    # 1. probe / discover
    run([str(HERE / "probe_env.py"), "--work", str(wk)])
    check("probe writes environment.json", (wk / "environment.json").exists())
    r = run([str(HERE / "discover_input.py"), "--input", str(inp), "--work", str(wk)])
    check("discover prints CASE_ID SYN-L01", "CASE_ID SYN-L01" in r.stdout)
    inv = jload(wk / "inventory.json")
    check("contract fields discovered", set(inv["contract_fields"]) >= {"case_id", "status", "result", "claims", "uncertainties"})
    check("status enum parsed", inv["contract_status_enum"] == ["answered", "partial", "insufficient_evidence", "input_error"])

    # 2. ingest
    r = run([str(HERE / "ingest.py"), "--input", str(inp), "--work", str(wk)])
    check("ingest detects 9 current records", "CURRENT_RECORDS 9" in r.stdout, r.stdout)
    check("ingest detects 2 previous records", "PREVIOUS_RECORDS 2" in r.stdout)
    sub = jload(wk / "subscription.json")
    rec = jload(wk / "records.json")
    st = jload(wk / "state.json")
    check("subscription window parsed", sub["window"] == {"start": "2026-11-01T00:00:00Z", "end": "2026-11-08T00:00:00Z"})
    check("subscription sources parsed", sub["sources"] == ["crossref", "arxiv", "pubmed"])
    check("previous_window parsed", st["last_window"]["end"] == "2026-11-01T00:00:00Z")
    check("sources_status collected", len(rec["sources_status"]) == 3)
    check("no previous alerted keys", st["alerted_event_keys"] == [])

    # 3. normalization unit checks
    check("DOI URL normalized", normalize_doi("https://doi.org/10.5555/ABC.2026.001") == "10.5555/abc.2026.001")
    check("arXiv version stripped", normalize_arxiv("arXiv:2411.99999v2") == "2411.99999")
    check("PMID normalized", normalize_pmid("pmid: 12345678") == "12345678")
    check("title variants share key",
          title_key("Graph Neural Networks: For Materials Discovery!") == title_key("Graph neural networks for materials discovery."))
    check("record_type retraction", record_type({"title": "Retraction: X", "type": "retraction"}) == "retraction")
    check("record_type correction", record_type({"title": "Correction: X", "type": "correction"}) == "correction")
    check("record_type preprint", record_type({"title": "T", "arxiv_id": "2411.00001"}) == "preprint")
    check("record_type published", record_type({"title": "T", "doi": "10.1/x", "type": "article"}) == "published")
    clusters = cluster_records(rec["records"], "UTC", "UTC")
    check("9 records cluster into 5 works", len(clusters) == 5, f"got {len(clusters)}")

    # 4. track
    r = run([str(HERE / "track.py"), "--work", str(wk), "--now", "2026-11-08T00:00:00Z"])
    run_doc = jload(wk / "run.json")
    c = run_doc["counts"]
    check("window_key stable prefix", run_doc["window_key"].startswith("w_"))
    check("continuity contiguous", run_doc["continuity"]["status"] == "contiguous")
    check("counts: 9 records, 5 works", c["records_in"] == 9 and c["works_in"] == 5, str(c))
    check("counts: 1 new discovery", c["new_discovery"] == 1, str(c))
    check("counts: 1 version update", c["version_update"] == 1)
    check("counts: 1 retraction, 1 correction", c["retraction"] == 1 and c["correction"] == 1)
    check("counts: 1 backfill, 1 duplicate, 1 out_of_window",
          c["backfill_old"] == 1 and c["duplicate_existing"] == 1 and c["out_of_window"] == 1, str(c))
    check("counts: 7 events, 3 alert items, 0 deferred", c["events"] == 7 and c["alert_items"] == 3 and c["deferred"] == 0, str(c))
    new_events = run_doc["new_items"]
    check("new item is DOI gnn.2026.001", len(new_events) == 1 and new_events[0]["doi"] == "10.5555/gnn.2026.001" and
          new_events[0]["work_key"] == "doi:10.5555/gnn.2026.001", str([e["work_key"] for e in new_events]))
    check("new item merged 3 primary evidence records", len(new_events[0]["evidence"]) == 3, str(len(new_events[0]["evidence"])))
    ver = [e for e in run_doc["events"] if e["type"] == "version_update"]
    check("preprint -> published version update", len(ver) == 1 and ver[0]["work_key"] == "arxiv:2410.12345" and
          ver[0].get("subtype") == "preprint_to_published")
    dig = run_doc["digest"]
    item_by_wk = {it["work_key"]: it for it in dig["items"]}
    check("digest has 3 items", len(dig["items"]) == 3)
    check("digest merges new discovery + correction for gnn work",
          "new_discovery" in item_by_wk.get("doi:10.5555/gnn.2026.001", {}).get("types", []) and
          "correction" in item_by_wk.get("doi:10.5555/gnn.2026.001", {}).get("types", []))
    check("digest includes retraction for old work", "retraction" in item_by_wk.get("doi:10.5555/old.2020.001", {}).get("types", []))
    check("backfill not in digest", all(it["work_key"] != "doi:10.5555/old.2019.300" for it in dig["items"]))
    check("out-of-window work excluded from snapshot", "arxiv:2601.00006" not in run_doc["state_next"]["snapshot"])
    check("old work snapshot status retracted", run_doc["state_next"]["snapshot"].get("doi:10.5555/old.2020.001", {}).get("status") == "retracted")
    check("snapshot has 4 works", len(run_doc["state_next"]["snapshot"]) == 4, str(sorted(run_doc["state_next"]["snapshot"])))
    check("source coverage incomplete (pubmed rate limited)", run_doc["source_coverage"]["incomplete"] is True and
          run_doc["source_coverage"]["missing"] == [])
    check("suppressed counts duplicates/backfill/out", dig["suppressed_counts"].get("duplicates") == 1 and
          dig["suppressed_counts"].get("backfill") == 1 and dig["suppressed_counts"].get("out_of_window") == 1)
    check("alerted keys = 4", len(run_doc["state_next"]["alerted_event_keys"]) == 4)

    # 5. validate
    r = run([str(HERE / "validate_tracking.py"), "--work", str(wk)])
    check("validate_tracking PASS", "RESULT: PASS" in r.stdout, r.stdout[-500:])
    errors, warnings = validate_run(sub, rec, st, run_doc)
    check("validate_run returns no errors", not errors, "; ".join(errors[:3]))

    # 6. build outputs
    r = run([str(HERE / "build_outputs.py"), "--work", str(wk), "--out", str(out), "--input", str(inp)])
    check("build prints STATUS partial (honest: source rate-limited)", "STATUS partial" in r.stdout, r.stdout[:300])
    for name in ("tracking_report.md", "new_items.json", "events.json", "digest.json", "evidence.json",
                 "state.json", "replay.json", "run_notes.md", "result.json"):
        check(f"artifact {name} exists", (out / name).exists())
    res = jload(out / "result.json")
    check("result.json has case_id", res.get("case_id") == "SYN-L01")
    check("result.json has contract fields", {"case_id", "status", "result", "claims", "uncertainties"} <= set(res))
    check("result.json claims == events", len(res["claims"]) == 7)
    check("result.json candidates == 1 new item", len(res["candidates"]) == 1)
    check("result.json uncertainties mention rate limit", any("coverage" in u or "source" in u for u in res["uncertainties"]))
    rep = (out / "tracking_report.md").read_text(encoding="utf-8")
    check("report names the new work and versions", "Graph neural networks for materials discovery" in rep and
          "preprint_to_published" in rep and "Retraction" in rep)
    check("report has replay steps", "回放" in rep and "event_key" in rep)
    check("outputs all text", all(p.suffix.lower() in {".md", ".json", ".txt"} for p in out.iterdir() if p.is_file()))

    # 7. idempotency: rerun with state_next
    now = parse_dt("2026-11-08T00:00:00Z")
    rerun = run_tracking(sub, rec, run_doc["state_next"], now)
    check("rerun emits 0 alert items", len(rerun["digest"]["items"]) == 0, str([it["types"] for it in rerun["digest"]["items"]]))
    check("rerun does not alert known events", all(not e["alert"] for e in rerun["events"] if e["work_key"] in run_doc["state_next"]["snapshot"]))
    check("rerun snapshot unchanged except last_window", set(rerun["state_next"]["snapshot"]) == set(run_doc["state_next"]["snapshot"]))

    # 8. continuity gap & overlap
    sub_gap = copy.deepcopy(sub)
    sub_gap["window"]["start"] = "2026-11-02T00:00:00Z"
    gap_run = run_tracking(sub_gap, rec, st, now)
    check("gap detected", gap_run["continuity"]["status"] == "gap" and any("window gap" in w for w in gap_run["warnings"]))
    sub_over = copy.deepcopy(sub)
    sub_over["window"]["start"] = "2026-10-31T00:00:00Z"
    over_run = run_tracking(sub_over, rec, st, now)
    check("overlap detected", over_run["continuity"]["status"] == "overlap")
    first_run = run_tracking(sub, rec, {}, now)
    check("first run continuity", first_run["continuity"]["status"] == "first_run")

    # 9. digest cap + deferral + carried pending
    sub_cap = copy.deepcopy(sub)
    sub_cap["alert_policy"]["max_items_per_digest"] = 2
    cap_run = run_tracking(sub_cap, rec, st, now)
    check("cap: 2 items, 1 deferred", len(cap_run["digest"]["items"]) == 2 and len(cap_run["digest"]["deferred"]) == 1,
          f"items={len(cap_run['digest']['items'])} deferred={len(cap_run['digest']['deferred'])}")
    check("cap: deferred event is in pending", len(cap_run["state_next"]["pending_alerts"]) == 1 and
          len(cap_run["pending_after"]) == 1)
    cap_rerun = run_tracking(sub_cap, rec, cap_run["state_next"], now)
    check("cap: pending carried into next run", len(cap_rerun["digest"]["items"]) == 1 and
          any(e.get("alert_reason") == "carried_from_pending" for e in cap_rerun["events"]))
    cap_rerun2 = run_tracking(sub_cap, rec, cap_rerun["state_next"], now)
    check("cap: pending cleared after delivery", len(cap_rerun2["digest"]["items"]) == 0)
    errors, _ = validate_run(sub_cap, rec, st, cap_run)
    check("cap run validates", not errors, "; ".join(errors[:3]))

    # 10. window boundary [start, end)
    boundary_sub = copy.deepcopy(sub)
    boundary_rec = {"records": [
        {"source": "crossref", "source_id": "b-start", "title": "Boundary start paper", "doi": "10.5555/b.start",
         "published": "2026-11-01", "indexed_at": "2026-11-01T00:00:00Z", "type": "article"},
        {"source": "crossref", "source_id": "b-end", "title": "Boundary end paper", "doi": "10.5555/b.end",
         "published": "2026-11-08", "indexed_at": "2026-11-08T00:00:00Z", "type": "article"},
    ], "sources_status": []}
    b = run_tracking(boundary_sub, boundary_rec, {}, now)
    types = sorted(e["type"] for e in b["events"])
    check("window is [start, end): start included, end excluded", types == ["new_discovery", "out_of_window"], str(types))

    # 11. CSV ingest helper
    csvp = sc / "mini.csv"
    csvp.write_text("title,doi,published,indexed_at,source\nT1,10.5555/t1,2026-11-02,2026-11-03,crossref\n", encoding="utf-8")
    rows = read_csv_records(csvp)
    check("CSV record ingestion", len(rows) == 1 and rows[0]["doi"] == "10.5555/t1")

    # 12. negative mutations on run.json
    def expect_fail(name, mutate, needle=None):
        m = copy.deepcopy(run_doc)
        mutate(m)
        errs, _ = validate_run(sub, rec, st, m)
        ok = bool(errs) and (needle is None or any(needle in e for e in errs))
        check("rejects: " + name, ok, "; ".join(errs[:4]))

    expect_fail("counts tampered", lambda m: m["counts"].update({"new_discovery": 2}), "counts")
    expect_fail("digest missing an item", lambda m: m["digest"]["items"].pop(), "differs from recomputation")
    expect_fail("digest includes alert=false event", lambda m: m["events"][[e["type"] for e in m["events"]].index("duplicate_existing")].update({"alert": True}) if False else m["digest"]["items"][0]["event_keys"].__setitem__(0, [e for e in m["events"] if e["type"] == "duplicate_existing"][0]["event_key"]), "alert=false")
    expect_fail("digest includes policy-suppressed backfill", lambda m: (
        [e for e in m["events"] if e["type"] == "backfill_old"][0].update({"alert": True}),
        m["digest"]["items"][0]["event_keys"].append([e for e in m["events"] if e["type"] == "backfill_old"][0]["event_key"])), "policy-suppressed")
    expect_fail("duplicate event in two digest items", lambda m: m["digest"]["items"][1]["event_keys"].append(m["digest"]["items"][0]["event_keys"][0]), "more than one digest item")
    expect_fail("digest over cap", lambda m: m["digest"].update({"items": m["digest"]["items"] * 5}), "max_items_per_digest")
    expect_fail("alerted key removed", lambda m: m["state_next"]["alerted_event_keys"].remove(m["digest"]["items"][0]["event_keys"][0]), "missing from state_next")
    expect_fail("continuity wrong", lambda m: m["continuity"].update({"status": "gap"}), "continuity recorded")
    expect_fail("snapshot entry without aliases", lambda m: m["state_next"]["snapshot"][next(iter(m["state_next"]["snapshot"]))].update({"aliases": []}), "no aliases")
    expect_fail("evidence cites unknown record", lambda m: m["events"][0]["evidence"][0].update({"source_id": "nope-999"}), "not in input")
    expect_fail("duplicate work in new_items", lambda m: m["new_items"].append(copy.deepcopy(m["new_items"][0])), "duplicate work in new_items")
    expect_fail("new item missing from snapshot", lambda m: m["state_next"]["snapshot"].pop(m["new_items"][0]["work_key"]), "missing from state_next.snapshot")
    expect_fail("duplicate event_key", lambda m: m["events"].append(copy.deepcopy(m["events"][0])), "duplicate event_key")
    expect_fail("digest references unknown event", lambda m: m["digest"]["items"][0]["event_keys"].__setitem__(0, "bogus|event"), "unknown event")
    expect_fail("event without evidence", lambda m: m["events"][1].update({"evidence": []}), "no evidence")

    # 13. build refuses a tampered run
    good_run = (wk / "run.json").read_text(encoding="utf-8")
    tampered = copy.deepcopy(run_doc)
    tampered["counts"]["new_discovery"] = 99
    (wk / "run.json").write_text(json.dumps(tampered, ensure_ascii=False, indent=2), encoding="utf-8")
    r = run([str(HERE / "build_outputs.py"), "--work", str(wk), "--out", str(sc / "out_tampered"),
             "--input", str(inp)], expect=None)
    check("build refuses tampered run", r.returncode != 0 and not (sc / "out_tampered" / "result.json").exists())
    (wk / "run.json").write_text(good_run, encoding="utf-8")

    # 14. publish example (text only)
    if a.publish_example:
        dest = root / "examples" / "example_output"
        if dest.exists():
            shutil.rmtree(dest)
        dest.mkdir(parents=True)
        for p in sorted(out.iterdir()):
            if p.is_file() and p.suffix.lower() in {".md", ".json", ".txt"}:
                shutil.copy2(p, dest / p.name)
        for name in ("subscription.json", "records.json", "state.json"):
            shutil.copy2(wk / name, dest / (name.replace(".json", ".input.example.json")))
        shutil.copy2(wk / "run.json", dest / "run.input.example.json")
        print("PUBLISHED", dest)

    for p in (root / "scripts").rglob("__pycache__"):
        shutil.rmtree(p, ignore_errors=True)

    failed = [c for c in CHECKS if not c[1]]
    print(f"\nRESULT: {'PASS' if not failed else 'FAIL'} ({len(CHECKS) - len(failed)}/{len(CHECKS)} checks)")
    if failed:
        for name, _, detail in failed:
            print("  FAILED:", name, detail)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
