#!/usr/bin/env python3
"""Ingest /input into normalized subscription.json / records.json / state.json.

Auto-detects, in case.json and any JSON/CSV material:
- subscription/tracking config (topic, query, sources, timezone, window, watermark,
  alert policy) -> <work>/subscription.json
- current records (new window candidates)      -> <work>/records.json
- previous snapshot/baseline records + alert ledger + previous window -> <work>/state.json
- source/fetch status entries                   -> records.json.sources_status

The agent should READ the printed report and, if field names differ, inspect or
hand-edit the normalized files (schemas in reference/tracking_schema.md). Never
invent records: if nothing is detected, the script says so and exits 2.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path

from normlib import jdump, jload, parse_dt, sha256_file

DATE_KEYS = ("published", "published_at", "publication_date", "issued", "pub_date", "date",
             "indexed_at", "indexed", "updated", "updated_at", "online", "epub", "year",
             "created_at", "added_at", "first_indexed")
ID_KEYS = ("doi", "DOI", "arxiv_id", "arxiv", "arXiv", "pmid", "url", "id", "source_id",
           "record_id", "entry_id", "title", "titles")
PREV_HINTS = ("previous", "prev", "prior", "baseline", "last", "old", "existing", "state", "snapshot", "seed")
CUR_HINTS = ("record", "current", "new", "candidate", "item", "result", "paper", "work", "entr",
             "hit", "fetch", "window", "search", "retriev", "query", "doc", "article", "delta")


def looks_like_record(d) -> bool:
    if not isinstance(d, dict):
        return False
    has_id = any(k in d for k in ID_KEYS)
    if not has_id:
        ids = d.get("ids")
        has_id = isinstance(ids, dict) and bool(ids)
    has_date = any(k in d for k in DATE_KEYS)
    has_title = isinstance(d.get("title") or d.get("name"), str)
    has_type = any(k in d for k in ("type", "journal", "venue", "authors", "author", "abstract"))
    return bool(has_id and (has_date or has_title or has_type))


def list_of_records(v) -> bool:
    if not isinstance(v, list) or not v:
        return False
    dicts = [x for x in v if isinstance(x, dict)]
    if len(dicts) < max(1, int(0.6 * len(v))):
        return False
    good = sum(1 for x in dicts if looks_like_record(x))
    return good >= max(1, int(0.6 * len(dicts)))


def collect_record_lists(obj, path, out):
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{path}.{k}" if path else k
            if list_of_records(v):
                out.append((p, v))
            elif isinstance(v, dict) and v and all(isinstance(x, dict) for x in v.values()) \
                    and sum(1 for x in v.values() if looks_like_record(x)) >= max(1, int(0.6 * len(v))):
                out.append((p, list(v.values())))
            else:
                collect_record_lists(v, p, out)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            collect_record_lists(v, f"{path}[{i}]", out)


def collect_status_lists(obj, path, out):
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{path}.{k}" if path else k
            if isinstance(v, list) and v and all(isinstance(x, dict) for x in v) and len(v) <= 50:
                keys = {kk.lower() for x in v for kk in x}
                if any("status" in kk or "error" in kk or "rate" in kk or "covered" in kk for kk in keys) and \
                        any(kk in keys for kk in ("source", "name", "provider", "database", "id")):
                    out.append((p, v))
                else:
                    collect_status_lists(v, p, out)
            else:
                collect_status_lists(v, p, out)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            collect_status_lists(v, f"{path}[{i}]", out)


def find_key(obj, keys, path=""):
    """Return (path, value) for the first matching key (recursively)."""
    if isinstance(obj, dict):
        for k in keys:
            if k in obj and obj[k] not in (None, ""):
                return (f"{path}.{k}" if path else k), obj[k]
        for k, v in obj.items():
            r = find_key(v, keys, f"{path}.{k}" if path else k)
            if r:
                return r
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            r = find_key(v, keys, f"{path}[{i}]")
            if r:
                return r
    return None


def parse_window(w):
    if not w:
        return {}
    if isinstance(w, str):
        m = re.split(r"\s*(?:/|to|~|→|—|--)\s*", w)
        if len(m) >= 2:
            return {"start": m[0].strip(), "end": m[1].strip()}
        return {"start": w.strip(), "end": w.strip()}
    if isinstance(w, dict):
        out = {}
        for key, names in (("start", ("start", "from", "begin", "after", "start_date", "since", "window_start")),
                           ("end", ("end", "to", "until", "before", "end_date", "window_end"))):
            for n in names:
                if w.get(n) not in (None, ""):
                    out[key] = w[n]
                    break
        return out
    return {}


def normalize_sources(v):
    out = []
    if isinstance(v, dict):
        v = [v] if any(k in v for k in ("name", "id", "source")) else list(v.keys())
    if isinstance(v, str):
        v = [x.strip() for x in re.split(r"[,;]", v) if x.strip()]
    for x in v or []:
        if isinstance(x, dict):
            out.append(str(x.get("name") or x.get("id") or x.get("source") or "").strip().lower())
        else:
            out.append(str(x).strip().lower())
    return [x for x in out if x]


def read_csv_records(path: Path):
    try:
        rows = list(csv.DictReader(path.read_text(encoding="utf-8", errors="replace").splitlines()))
    except Exception:
        return []
    if not rows:
        return []
    cols = {c.lower() for c in rows[0] if c}
    if not ({"title"} & cols) or not ({"doi", "arxiv", "arxiv_id", "id", "url", "pmid"} & cols):
        return []
    out = []
    for r in rows:
        rec = {}
        for k, v in r.items():
            if k is None:
                continue
            kl = k.strip().lower()
            if v in (None, ""):
                continue
            if kl in ("authors", "author"):
                rec["authors"] = [a.strip() for a in re.split(r"[;|]", v) if a.strip()]
            else:
                rec[kl] = v
        out.append(rec)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    inp, work = Path(a.input), Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    case = jload(inp / "case.json") or {}
    warnings = []
    provenance = {}

    # ---------------- subscription
    sub = {}
    for k in ("subscription", "tracking_config", "tracking", "query_profile", "profile"):
        r = find_key(case, [k])
        if r and isinstance(r[1], dict):
            sub = r[1]
            provenance["subscription"] = r[0]
            break
    q = find_key(case, ["query", "query_expression", "search_query", "query_string"])
    topic_r = find_key(case, ["topic", "topic_title", "subject", "research_question", "title"])
    topic = (sub.get("topic") or sub.get("topic_title") or (topic_r[1] if topic_r else case.get("topic_title") or case.get("title") or ""))
    query = sub.get("query") or sub.get("query_expression") or (q[1] if q else "")
    window_r = find_key(case, ["window", "time_window", "tracking_window", "window_range"])
    window = parse_window(sub.get("window") or sub.get("time_window") or (window_r[1] if window_r else None))
    if not window:
        ws = find_key(case, ["window_start", "start_date"])
        we = find_key(case, ["window_end", "end_date"])
        if ws or we:
            window = {"start": ws[1] if ws else "", "end": we[1] if we else ""}
    tz_r = find_key(case, ["timezone", "time_zone", "tz"])
    timezone_name = sub.get("timezone") or sub.get("time_zone") or (tz_r[1] if tz_r else "UTC")
    src_r = find_key(case, ["sources", "databases", "providers"])
    sources = normalize_sources(sub.get("sources") or (src_r[1] if src_r else []))
    policy = {}
    for k in ("alert_policy", "notification_policy", "notify_policy", "policy", "reminder_policy"):
        r = find_key(case, [k])
        if r and isinstance(r[1], dict):
            policy = r[1]
            break
    policy = dict(policy or {})
    policy.setdefault("max_items_per_digest", 20)
    policy.setdefault("suppress_duplicates", True)
    policy.setdefault("include_version_updates", True)
    policy.setdefault("include_retractions", True)
    policy.setdefault("include_corrections", True)
    policy.setdefault("include_backfill", False)
    policy.setdefault("cooldown_hours", 0)
    queries = sub.get("queries")
    if not queries:
        qr = find_key(case, ["queries"])
        if qr and isinstance(qr[1], list):
            queries = qr[1]
    if not queries and query:
        queries = [query]
    sub_id = (sub.get("id") or sub.get("subscription_id") or case.get("case_id") or "sub")
    subscription = {
        "case_id": case.get("case_id"),
        "subscription_id": sub_id,
        "subscriber": sub.get("subscriber") or sub.get("user") or "",
        "topic": topic,
        "query": query,
        "queries": queries or [],
        "sources": sources,
        "timezone": timezone_name,
        "window": {"start": window.get("start"), "end": window.get("end")},
        "watermark": sub.get("watermark") or (find_key(case, ["watermark"])[1] if find_key(case, ["watermark"]) else None),
        "alert_policy": policy,
        "schedule": sub.get("schedule") or sub.get("cadence") or "",
        "notes": sub.get("notes") or "",
        "provenance": provenance,
    }

    # ---------------- records / previous
    rec_lists, status_lists = [], []
    json_files = []
    for p in sorted(inp.rglob("*")):
        if not p.is_file() or "__pycache__" in p.parts:
            continue
        if p.name == "case.json":
            collect_record_lists(case, "", rec_lists)
            collect_status_lists(case, "", status_lists)
            json_files.append({"path": "case.json", "kind": "case"})
        elif p.suffix.lower() == ".json":
            rel = p.relative_to(inp).as_posix()
            obj = jload(p)
            if obj is not None:
                before = len(rec_lists)
                collect_record_lists(obj, "", rec_lists)
                collect_status_lists(obj, "", status_lists)
                if len(rec_lists) > before:
                    for i in range(before, len(rec_lists)):
                        rec_lists[i] = (rel + ":" + rec_lists[i][0], rec_lists[i][1])
                    json_files.append({"path": rel, "kind": "json"})
        elif p.suffix.lower() in (".csv", ".tsv"):
            rel = p.relative_to(inp).as_posix()
            rows = read_csv_records(p)
            if rows:
                rec_lists.append((rel, rows))
                json_files.append({"path": rel, "kind": "csv"})

    previous, current = [], []
    for path, rows in rec_lists:
        low = path.lower()
        has_prev = any(h in low for h in PREV_HINTS)
        has_cur = any(h in low for h in CUR_HINTS)
        if has_prev and has_cur:
            # e.g. "current_snapshot": current wins if explicit current/new; else previous
            if any(h in low for h in ("current", "new", "latest")):
                current.append((path, rows))
            else:
                previous.append((path, rows))
        elif has_prev:
            previous.append((path, rows))
        elif has_cur:
            current.append((path, rows))
        else:
            current.append((path, rows))
    # de-duplicate same record list object found via two paths (snapshot copy)
    def uniq(lists):
        seen, out = set(), []
        for path, rows in lists:
            sig = json.dumps(rows, sort_keys=True, ensure_ascii=False)
            if sig in seen:
                continue
            seen.add(sig)
            out.append((path, rows))
        return out
    previous, current = uniq(previous), uniq(current)
    if previous and current and any(p == c for p, _ in previous for c, _ in current):
        previous = [(p, r) for p, r in previous if p not in {c for c, _ in current}]

    def flatten(lists):
        rows, prov = [], []
        for path, rs in lists:
            for r in rs:
                rr = dict(r)
                rr.setdefault("_ingest_path", path)
                rows.append(rr)
            prov.append({"path": path, "count": len(rs)})
        return rows, prov

    cur_records, cur_prov = flatten(current)
    prev_records, prev_prov = flatten(previous)
    provenance["current"] = cur_prov
    provenance["previous"] = prev_prov

    sources_status = []
    for path, rows in status_lists:
        for r in rows:
            rr = dict(r)
            rr.setdefault("_ingest_path", path)
            sources_status.append(rr)
    provenance["sources_status"] = [{"path": p, "count": len(r)} for p, r in status_lists]

    if not cur_records:
        warnings.append("no current record list detected; inspect inventory.json or write records.json by hand")
    if not sub.get("window") and not window:
        warnings.append("no window detected; tracker will use all dated records and warn")

    # ---------------- previous alert ledger / previous window
    alerted_keys, prev_alerts, prev_window = [], [], {}
    for key in ("alerted_event_keys", "sent_event_keys", "notified_keys"):
        r = find_key(case, [key])
        if r and isinstance(r[1], list):
            alerted_keys += [str(x) for x in r[1]]
    for key in ("previous_alerts", "sent_alerts", "alerts", "digest_history", "previous_digests"):
        r = find_key(case, [key])
        if r and isinstance(r[1], list):
            prev_alerts = r[1]
            for x in r[1]:
                if isinstance(x, dict):
                    if x.get("event_key"):
                        alerted_keys.append(str(x["event_key"]))
                    for it in x.get("items", []) if isinstance(x.get("items"), list) else []:
                        if isinstance(it, dict):
                            for ek in it.get("event_keys", []):
                                alerted_keys.append(str(ek))
                            if it.get("event_key"):
                                alerted_keys.append(str(it["event_key"]))
            break
    pw_r = find_key(case, ["previous_window", "last_window", "window_previous"])
    if pw_r:
        prev_window = parse_window(pw_r[1])
    if not prev_window:
        pws = find_key(case, ["previous_window_start", "last_window_start"])
        pwe = find_key(case, ["previous_window_end", "last_window_end"])
        if pws or pwe:
            prev_window = {"start": pws[1] if pws else "", "end": pwe[1] if pwe else ""}
    pending = []
    pr = find_key(case, ["pending_alerts", "deferred_alerts"])
    if pr and isinstance(pr[1], list):
        pending = pr[1]

    state = {
        "subscription_id": sub_id,
        "last_window": {"start": prev_window.get("start"), "end": prev_window.get("end")} if prev_window else None,
        "watermark": subscription.get("watermark") or (prev_window.get("end") if prev_window else None),
        "snapshot": {},
        "previous_records": prev_records,
        "alerts": prev_alerts,
        "alerted_event_keys": sorted(set(alerted_keys)),
        "pending_alerts": pending,
        "last_run": None,
    }
    records_doc = {"records": cur_records, "sources_status": sources_status,
                   "provenance": {"current": cur_prov, "previous": prev_prov, "files": json_files}}

    jdump(work / "subscription.json", subscription)
    jdump(work / "records.json", records_doc)
    jdump(work / "state.json", state)
    report = {
        "case_id": case.get("case_id"),
        "subscription": {k: v for k, v in subscription.items() if k != "provenance"},
        "records": len(cur_records),
        "previous_records": len(prev_records),
        "sources_status": len(sources_status),
        "previous_window": prev_window,
        "alerted_event_keys": len(alerted_keys),
        "provenance": provenance,
        "warnings": warnings,
    }
    jdump(work / "ingest_report.json", report)

    print("CASE_ID", case.get("case_id"))
    print("SUBSCRIPTION", json.dumps({k: subscription[k] for k in ("subscription_id", "topic", "sources", "timezone", "window", "watermark")}, ensure_ascii=False))
    print("POLICY", json.dumps(policy, ensure_ascii=False))
    print("CURRENT_RECORDS", len(cur_records), "from", ", ".join(f"{p}({n})" for p, n in cur_prov) or "(none)")
    print("PREVIOUS_RECORDS", len(prev_records), "from", ", ".join(f"{p}({n})" for p, n in prev_prov) or "(none)")
    print("PREVIOUS_WINDOW", json.dumps(prev_window, ensure_ascii=False))
    print("SOURCES_STATUS", len(sources_status))
    print("ALERTED_KEYS", len(alerted_keys))
    print("WARNINGS", len(warnings))
    for w in warnings:
        print("  !", w)
    print("WROTE", work / "subscription.json", work / "records.json", work / "state.json")
    if not cur_records:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
