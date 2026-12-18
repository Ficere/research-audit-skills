#!/usr/bin/env python3
"""Windowed literature tracking engine (deterministic, stdlib only).

Inputs (written by ingest.py or by the agent, see reference/tracking_schema.md):
  <work>/subscription.json  window, timezone, sources, alert policy
  <work>/records.json       current records[] + sources_status[]
  <work>/state.json         previous snapshot/records, alerted_event_keys, pending_alerts, last_window

Outputs:
  <work>/run.json           full events, new_items, updates, retractions, corrections,
                            suppressed, digest (alerts), state_next, counts, continuity,
                            source_coverage, replay, warnings
  <work>/digest.json        just the alert digest (for notifications)
  <work>/events.json        all events
  <work>/new_items.json     new discoveries
  <work>/state_next.json    state after this run (for next window / replay)

Exit codes: 0 ok; 2 no usable records/window (still writes run.json with status hints).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from normlib import (event_time, extract_year, first_author_family, iso, jdump, jload,
                     normalize_arxiv, normalize_doi, normalize_pmid, normalize_title,
                     parse_dt, record_authors, record_ids, record_source, record_source_id,
                     record_title, record_type, record_times, sha256_text, title_key)


# ------------------------------------------------------------------ fingerprints / aliases
def record_fingerprint(rec) -> str:
    ids = record_ids(rec)
    payload = [record_source(rec), record_source_id(rec), ids.get("doi", ""), ids.get("arxiv", ""),
               normalize_title(record_title(rec))[:120], record_type(rec),
               str(rec.get("version") or ""), str(rec.get("published") or rec.get("date") or "")]
    return hashlib.sha1(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]


def _notice_target_aliases(rec):
    aliases = set()
    title_aliases = set()
    for k in ("retracts", "retracts_doi", "target_doi", "corrects", "corrects_doi", "related_doi",
              "target", "retracts_title", "corrects_title", "target_id"):
        v = rec.get(k)
        if isinstance(v, dict):
            v = v.get("doi") or v.get("id") or v.get("title")
        if not v:
            continue
        v = str(v)
        d = normalize_doi(v)
        a = normalize_arxiv(v)
        if d:
            aliases.add("doi:" + d)
        if a:
            aliases.add("arxiv:" + a)
        tt = normalize_title(re.sub(r"^(retraction(?:\s+to|\s+of|\s+notice)?|correction(?:\s+to)?|erratum)[:\s-]*", "",
                                   v, flags=re.I))
        if len(tt.split()) >= 4:
            title_aliases.add(title_key(tt))
    title = record_title(rec)
    m = re.match(r"^(?:retraction(?:\s+to|\s+of|\s+notice(?:\s+for)?)?|correction(?:\s+to)?|erratum)[:\s-]+(.+)$",
                 title, flags=re.I)
    if m:
        tt = normalize_title(m.group(1))
        if len(tt.split()) >= 4:
            title_aliases.add(title_key(m.group(1)))
    # Title aliases are only used when no strong target identifier is available:
    # a notice with a target DOI must attach to that DOI's work, not to any work
    # that happens to share a title.
    if aliases:
        return aliases
    return title_aliases


def record_aliases(rec):
    ids = record_ids(rec)
    t = record_type(rec)
    aliases = set()
    if t in ("retraction", "correction"):
        aliases |= _notice_target_aliases(rec)
        if not aliases:
            tk = title_key(record_title(rec))
            if tk:
                aliases.add(tk)
        return aliases
    if ids.get("doi"):
        aliases.add("doi:" + ids["doi"])
    if ids.get("arxiv"):
        aliases.add("arxiv:" + ids["arxiv"])
    if ids.get("pmid"):
        aliases.add("pmid:" + ids["pmid"])
    tk = title_key(record_title(rec))
    if tk:
        aliases.add(tk)
    if not aliases:
        aliases.add(f"rec:{record_source(rec)}:{record_source_id(rec) or record_fingerprint(rec)}")
    return aliases


def jaccard(a, b):
    sa, sb = set(a.split()), set(b.split())
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


# ------------------------------------------------------------------ clustering
class UF:
    def __init__(self, n):
        self.p = list(range(n))

    def find(self, x):
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[max(ra, rb)] = min(ra, rb)


def strong_ids(rec):
    """(type, value) identifier pairs; excluding title keys."""
    ids = record_ids(rec)
    out = set()
    if ids.get("doi"):
        out.add(("doi", ids["doi"]))
    if ids.get("arxiv"):
        out.add(("arxiv", ids["arxiv"]))
    if ids.get("pmid"):
        out.add(("pmid", ids["pmid"]))
    return out


def titles_match(a, b):
    if not a or not b:
        return False
    if title_key(a) == title_key(b):
        return True
    return jaccard(normalize_title(a), normalize_title(b)) >= 0.9


def title_merge_allowed(strong_a, strong_b, title_a, title_b, fam_a="", fam_b="", yr_a="", yr_b=""):
    """Allow title-based merging only when strong identifiers do not conflict."""
    if not titles_match(title_a, title_b):
        return False
    if strong_a and strong_b:
        types_a = {t for t, _ in strong_a}
        types_b = {t for t, _ in strong_b}
        if types_a & types_b:
            # e.g. two different DOIs or two different arXiv ids: distinct works
            return False
    if fam_a and fam_b and fam_a != fam_b:
        return False
    if yr_a and yr_b:
        try:
            if abs(int(yr_a) - int(yr_b)) > 1:
                return False
        except Exception:
            pass
    return True


def cluster_records(records, tz_name, default_tz):
    n = len(records)
    uf = UF(n)
    alias_owner = {}
    alias_sets = []
    title_aliases = []
    for i, r in enumerate(records):
        als = record_aliases(r)
        alias_sets.append(als)
        title_aliases.append({a for a in als if a.startswith("title:")})
        for a in sorted(als):
            if a.startswith("title:"):
                continue  # title keys are handled with the conflict rule below
            if a in alias_owner:
                uf.union(i, alias_owner[a])
            else:
                alias_owner[a] = i
    # title-based merging: group by exact title key, then apply conflict rule
    strong = [strong_ids(r) for r in records]
    titles = [normalize_title(record_title(r)) for r in records]
    fams = [first_author_family(record_authors(r)) for r in records]
    years = []
    for r in records:
        t = record_times(r, tz_name, default_tz)
        years.append(extract_year(iso(t["published"] or t["online"])) or extract_year(record_title(r)))
    groups = {}
    for i, keys in enumerate(title_aliases):
        for k in keys:
            groups.setdefault(k, []).append(i)
    for k, idxs in groups.items():
        idxs = sorted(set(idxs))
        for a in range(len(idxs)):
            for b in range(a + 1, len(idxs)):
                i, j = idxs[a], idxs[b]
                if record_type(records[i]) in ("retraction", "correction") or \
                        record_type(records[j]) in ("retraction", "correction"):
                    # notices attach through their target DOI/title aliases (already
                    # resolved above for DOI); for title-only targets allow merge
                    if titles_match(record_title(records[i]), record_title(records[j])) or \
                            (title_aliases[i] & title_aliases[j]):
                        uf.union(i, j)
                    continue
                # raw title text for comparison: for notices we use derived title key only
                ti, tj = record_title(records[i]), record_title(records[j])
                if title_merge_allowed(strong[i], strong[j], ti, tj, fams[i], fams[j], years[i], years[j]):
                    uf.union(i, j)
    # fuzzy title bridge for records without exact shared title key
    for i in range(n):
        for j in range(i + 1, n):
            if record_type(records[i]) in ("retraction", "correction") or \
                    record_type(records[j]) in ("retraction", "correction"):
                continue
            if uf.find(i) == uf.find(j):
                continue
            if not titles[i] or not titles[j] or len(titles[i].split()) < 4 or len(titles[j].split()) < 4:
                continue
            if not title_merge_allowed(strong[i], strong[j], record_title(records[i]), record_title(records[j]),
                                       fams[i], fams[j], years[i], years[j]):
                continue
            uf.union(i, j)
    groups2 = {}
    for i in range(n):
        groups2.setdefault(uf.find(i), []).append(i)
    clusters = []
    for root in sorted(groups2):
        idxs = sorted(groups2[root])
        als = set()
        for i in idxs:
            als |= alias_sets[i]
        clusters.append({"indices": idxs, "aliases": als,
                         "title_tokens": normalize_title(record_title(records[idxs[0]])) if idxs else "",
                         "strong": set().union(*[strong[i] for i in idxs]) if idxs else set()})
    return clusters


def build_work(cluster, records, tz_name, default_tz):
    idxs = cluster["indices"]
    recs = [records[i] for i in idxs]
    aliases = set(cluster["aliases"])

    def rtype(r):
        return record_type(r)

    primaries = [r for r in recs if rtype(r) not in ("retraction", "correction")]
    notices = [r for r in recs if rtype(r) in ("retraction", "correction")]
    pub_recs = [r for r in primaries if rtype(r) == "published"]
    pre_recs = [r for r in primaries if rtype(r) == "preprint"]
    id_pool = [record_ids(r) for r in (pub_recs or primaries or recs)]

    def first_id(key):
        for i in id_pool:
            if i.get(key):
                return i[key]
        for r in recs:
            i = record_ids(r)
            if i.get(key):
                return i[key]
        return ""

    doi, arxiv, pmid = first_id("doi"), first_id("arxiv"), first_id("pmid")
    times = [record_times(r, tz_name, default_tz) for r in primaries]
    pub_dates = [t["published"] or t["online"] for t in times if (t["published"] or t["online"])]
    first_pub = min(pub_dates) if pub_dates else None
    indexed_dates = [t["indexed"] or t["updated"] for t in times if (t["indexed"] or t["updated"])]
    last_indexed = max(indexed_dates) if indexed_dates else None

    title = ""
    for r in pub_recs + pre_recs + primaries:
        t = record_title(r)
        if t:
            title = t
            if rtype(r) == "published":
                break
    journal = ""
    for r in pub_recs + primaries:
        j = r.get("journal") or r.get("venue") or r.get("container_title")
        if j:
            journal = str(j)
            break
    published_state = "published" if (pub_recs and (doi or journal)) else ("preprint" if (pre_recs or arxiv) else "unknown")
    if not pub_recs and doi and primaries:
        published_state = "published"
    retraction_notices = [r for r in notices if rtype(r) == "retraction"]
    correction_notices = [r for r in notices if rtype(r) == "correction"]
    status = "retracted" if retraction_notices else ("corrected" if correction_notices else "active")
    fps = sorted({record_fingerprint(r) for r in recs})
    primary_fps = sorted({record_fingerprint(r) for r in primaries})
    notice_fps = sorted({record_fingerprint(r) for r in notices})
    return {
        "work_key": None,
        "_strong": set().union(*[strong_ids(r) for r in primaries]) if primaries else set(),
        "aliases": sorted(aliases),
        "records": recs,
        "primary_records": primaries,
        "notices": notices,
        "title": title,
        "doi": doi,
        "arxiv": arxiv,
        "pmid": pmid,
        "journal": journal,
        "first_pub": first_pub,
        "last_indexed": last_indexed,
        "published_state": published_state,
        "status": status,
        "retraction_notices": retraction_notices,
        "correction_notices": correction_notices,
        "record_fingerprints": fps,
        "primary_fingerprints": primary_fps,
        "notice_fingerprints": notice_fps,
        "source_ids": sorted({f"{record_source(r)}:{record_source_id(r)}" for r in recs}),
    }


def canonical_key(work):
    if work.get("doi"):
        return "doi:" + work["doi"]
    if work.get("arxiv"):
        return "arxiv:" + work["arxiv"]
    if work.get("pmid"):
        return "pmid:" + work["pmid"]
    for a in work.get("aliases", []):
        if a.startswith("title:"):
            return a
    for a in work.get("aliases", []):
        return a
    return "rec:" + (work.get("record_fingerprints") or ["unknown"])[0]


def entry_strong(entry):
    out = set()
    if entry.get("doi"):
        out.add(("doi", str(entry["doi"])))
    if entry.get("arxiv"):
        out.add(("arxiv", str(entry["arxiv"])))
    if entry.get("pmid"):
        out.add(("pmid", str(entry["pmid"])))
    return out


def entry_matches_work(entry, work):
    """Cross-run identity: shared strong id, or title match without conflicting ids."""
    es = entry_strong(entry)
    ws = work.get("_strong") or set()
    if es and ws and (es & ws):
        return True
    if es and ws:
        if {t for t, _ in es} & {t for t, _ in ws}:
            return False
    # title comparison
    etitle = entry.get("title", "")
    wtitle = work.get("title", "")
    if not etitle or not wtitle:
        # fall back to non-title alias overlap (e.g. record: keys)
        non_title_e = {a for a in entry.get("aliases", []) if not a.startswith("title:")}
        non_title_w = {a for a in work.get("aliases", []) if not a.startswith("title:")}
        return bool(non_title_e & non_title_w)
    if title_key(etitle) and title_key(etitle) == title_key(wtitle):
        return True
    return titles_match(etitle, wtitle)


def snapshot_entry_from_work(work, window_key, first_seen=None, last_seen=None):
    pub = iso(work["first_pub"]) if work.get("first_pub") else ""
    return {
        "work_key": work["work_key"],
        "aliases": sorted(work.get("aliases", [])),
        "title": work.get("title", ""),
        "doi": work.get("doi", ""),
        "arxiv": work.get("arxiv", ""),
        "pmid": work.get("pmid", ""),
        "journal": work.get("journal", ""),
        "published": pub,
        "published_state": work.get("published_state", "unknown"),
        "status": work.get("status", "active"),
        "record_fingerprints": work.get("record_fingerprints", []),
        "source_ids": work.get("source_ids", []),
        "first_seen": first_seen or pub or iso(work.get("last_indexed")) or "",
        "last_seen": last_seen or iso(work.get("last_indexed") or work.get("first_pub")) or "",
        "last_window": window_key,
        "missing_in_current": False,
    }


# ------------------------------------------------------------------ events
def make_event(etype, work, event_key, window_key, records, alert=True, reason="",
               subtype="", extra=None):
    ev = {
        "event_id": "",  # filled later
        "event_key": event_key,
        "window_key": window_key,
        "work_key": work["work_key"],
        "type": etype,
        "subtype": subtype,
        "title": work.get("title", ""),
        "doi": work.get("doi", ""),
        "arxiv": work.get("arxiv", ""),
        "pmid": work.get("pmid", ""),
        "journal": work.get("journal", ""),
        "published": iso(work["first_pub"]) if work.get("first_pub") else "",
        "published_state": work.get("published_state", ""),
        "status": work.get("status", ""),
        "aliases": work.get("aliases", []),
        "alert": alert,
        "alert_reason": reason,
        "evidence": [record_evidence(r) for r in records],
    }
    if extra:
        ev.update(extra)
    return ev


def record_evidence(r):
    ids = record_ids(r)
    et = event_time(r)
    return {"source": record_source(r), "source_id": record_source_id(r),
            "title": record_title(r), "doi": ids.get("doi", ""), "arxiv": ids.get("arxiv", ""),
            "type": record_type(r), "event_time": iso(et) if et else "",
            "published": str(r.get("published") or r.get("date") or ""),
            "indexed_at": str(r.get("indexed_at") or r.get("indexed") or ""),
            "provenance": r.get("_ingest_path", "")}


def fps_of(records):
    return sorted({record_fingerprint(r) for r in records})


def run_tracking(subscription, records_doc, state, now=None):
    tz_name = subscription.get("timezone") or "UTC"
    default_tz = "UTC"
    win = subscription.get("window") or {}
    start = parse_dt(win.get("start"), tz_name, default_tz)
    end = parse_dt(win.get("end"), tz_name, default_tz)
    window_key = "w_" + sha256_text(f"{subscription.get('subscription_id', 'sub')}|{iso(start)}|{iso(end)}")[:12]
    policy = subscription.get("alert_policy") or {}
    max_items = int(policy.get("max_items_per_digest", 20) or 20)
    cooldown_h = float(policy.get("cooldown_hours", 0) or 0)
    include = {
        "new_discovery": True,
        "version_update": bool(policy.get("include_version_updates", True)),
        "retraction": bool(policy.get("include_retractions", True)),
        "correction": bool(policy.get("include_corrections", True)),
        "backfill_old": bool(policy.get("include_backfill", False)),
    }
    warnings = []
    if start is None or end is None:
        warnings.append("subscription window is missing or unparseable; records will be treated as in-scope but backfill/out-of-window checks are skipped")
    elif end <= start:
        warnings.append("window end <= start; check the window definition")
    records = records_doc.get("records") or []
    sources_status = records_doc.get("sources_status") or []

    # -------- current clusters/works
    cur_clusters = cluster_records(records, tz_name, default_tz)
    cur_works = [build_work(c, records, tz_name, default_tz) for c in cur_clusters]

    # -------- previous snapshot (from state.snapshot + state.previous_records)
    prev_snapshot = {}
    for k, v in (state.get("snapshot") or {}).items():
        if isinstance(v, dict):
            e = dict(v)
            e.setdefault("work_key", k)
            e.setdefault("aliases", [])
            e.setdefault("record_fingerprints", [])
            prev_snapshot[k] = e
    prev_raw = state.get("previous_records") or []
    if prev_raw:
        pc = cluster_records(prev_raw, tz_name, default_tz)
        for c in pc:
            w = build_work(c, prev_raw, tz_name, default_tz)
            # match existing snapshot by alias overlap
            matched = []
            for k, e in prev_snapshot.items():
                if entry_matches_work(e, w):
                    matched.append(k)
            if matched:
                k0 = sorted(matched)[0]
                e = prev_snapshot[k0]
                e["aliases"] = sorted(set(e.get("aliases", [])) | set(w["aliases"]))
                e["record_fingerprints"] = sorted(set(e.get("record_fingerprints", [])) | set(w["record_fingerprints"]))
                continue
            w["work_key"] = canonical_key(w)
            if w["work_key"] in prev_snapshot:
                continue
            prev_snapshot[w["work_key"]] = snapshot_entry_from_work(w, "previous", last_seen=iso(w.get("last_indexed")))
            # also register title alias -> key for matching
    # alias -> prev key
    alias_to_prev = {}
    for k, e in prev_snapshot.items():
        for a in e.get("aliases", []):
            alias_to_prev.setdefault(a, k)

    # -------- match current works to previous
    used_prev = set()
    for w in cur_works:
        matched = sorted(k for k, e in prev_snapshot.items() if entry_matches_work(e, w))
        # register newly matched aliases for later works
        if matched:
            k0 = matched[0]
            w["work_key"] = k0
            used_prev.add(k0)
            # merge extra matched previous entries into k0
            for k in matched[1:]:
                e2 = prev_snapshot.pop(k, None)
                if e2:
                    prev_snapshot[k0]["aliases"] = sorted(set(prev_snapshot[k0]["aliases"]) | set(e2.get("aliases", [])))
                    prev_snapshot[k0]["record_fingerprints"] = sorted(
                        set(prev_snapshot[k0].get("record_fingerprints", [])) | set(e2.get("record_fingerprints", [])))
                    for a in e2.get("aliases", []):
                        alias_to_prev[a] = k0
        else:
            w["work_key"] = canonical_key(w)
        # merge aliases into prev entry after matching
    # handle duplicate work_key collisions (rare): suffix
    seen_keys = {}
    for w in cur_works:
        k = w["work_key"]
        if k in seen_keys:
            w["work_key"] = k + "~" + (w.get("doi") or w.get("arxiv") or "x")[-4:]
        seen_keys[w["work_key"]] = True

    events = []
    new_items, updates, retractions, corrections = [], [], [], []
    suppressed = {"duplicates": [], "backfill": [], "out_of_window": [], "unchanged": [],
                  "undated": [], "unlinked_notice": [], "already_alerted": [], "cooldown": [], "deferred": []}

    def emit(ev):
        events.append(ev)
        et = ev["type"]
        if et == "new_discovery":
            new_items.append(ev)
        elif et in ("version_update", "metadata_update"):
            updates.append(ev)
        elif et == "retraction":
            retractions.append(ev)
        elif et == "correction":
            corrections.append(ev)

    def in_window(dt):
        if start is None or end is None:
            return dt is not None
        return dt is not None and start <= dt < end

    for w in cur_works:
        prev = prev_snapshot.get(w["work_key"])
        prev_fps = set(prev.get("record_fingerprints", [])) if prev else set()
        primaries = w["primary_records"]
        notices = w["notices"]
        new_primary = [r for r in primaries if record_fingerprint(r) not in prev_fps]
        new_retraction = [r for r in w["retraction_notices"] if record_fingerprint(r) not in prev_fps]
        new_correction = [r for r in w["correction_notices"] if record_fingerprint(r) not in prev_fps]
        inwin_primary = [r for r in primaries if in_window(event_time(r))]
        evs_before = len(events)

        if prev is None:
            # new work
            dates = [d for d in [w["first_pub"]] if d]
            times = [event_time(r) for r in primaries if event_time(r)]
            if not dates and not times and not notices:
                ev = make_event("undated", w, f"{window_key}|{w['work_key']}|undated", window_key, primaries,
                                alert=False, reason="no_dates")
                emit(ev)
                suppressed["undated"].append(ev["event_key"])
                continue
            first_pub = w["first_pub"]
            latest_event = max(times) if times else None
            if start is not None and latest_event is not None and latest_event < start:
                # the source already exposed it before this window: not in scope
                ev = make_event("out_of_window", w, f"{window_key}|{w['work_key']}|out", window_key, primaries,
                                alert=False, reason="indexed_before_window")
                emit(ev)
                suppressed["out_of_window"].append(ev["event_key"])
            elif start is not None and first_pub is not None and first_pub >= end:
                ev = make_event("out_of_window", w, f"{window_key}|{w['work_key']}|out", window_key, primaries,
                                alert=False, reason="published_after_window")
                emit(ev)
                suppressed["out_of_window"].append(ev["event_key"])
            elif start is not None and first_pub is not None and first_pub < start:
                # first seen now (indexed in window) but published before window: delayed indexing
                ev = make_event("backfill_old", w, f"{window_key}|{w['work_key']}|backfill", window_key, primaries,
                                alert=False, reason="published_before_window")
                ev["published_age_days"] = (start - first_pub).days
                emit(ev)
                suppressed["backfill"].append(ev["event_key"])
            elif (start is not None and times and not any(in_window(t) for t in times) and not inwin_primary
                  and first_pub is None):
                ev = make_event("out_of_window", w, f"{window_key}|{w['work_key']}|out", window_key, primaries,
                                alert=False, reason="event_time_outside_window")
                emit(ev)
                suppressed["out_of_window"].append(ev["event_key"])
            elif not primaries:
                # only an unlinked notice (unknown target)
                ev = make_event("unlinked_notice", w, f"{window_key}|{w['work_key']}|unlinked", window_key, notices,
                                alert=False, reason="notice_target_not_in_input")
                emit(ev)
                suppressed["unlinked_notice"].append(ev["event_key"])
                continue
            else:
                extra = {}
                if first_pub is None:
                    extra["date_missing"] = True
                    warnings.append(f"new work {w['work_key']} has no publication date; classified new_discovery from indexing time")
                ev = make_event("new_discovery", w, f"{window_key}|{w['work_key']}|new", window_key, primaries,
                                alert=True, reason="new_work", extra=extra or None)
                emit(ev)
        else:
            # existing work: diff
            changed = False
            if new_primary:
                prev_published = prev.get("published_state") in ("published",) or bool(prev.get("doi"))
                cur_published = any(record_type(r) == "published" for r in new_primary) or (
                    w.get("doi") and w.get("published_state") == "published")
                if cur_published and not prev_published:
                    vers = [r for r in new_primary if record_type(r) == "published"] or new_primary
                    ev = make_event("version_update", w, f"{window_key}|{w['work_key']}|version|{'/'.join(fps_of(vers))}",
                                    window_key, vers, alert=True, reason="preprint_to_published", subtype="preprint_to_published")
                    ev["previous_published_state"] = prev.get("published_state", "unknown")
                    emit(ev)
                    changed = True
                else:
                    # same-identity re-indexed copy vs genuinely new version
                    def identity(r):
                        i = record_ids(r)
                        return (i.get("doi") or i.get("arxiv") or i.get("pmid") or normalize_title(record_title(r)))
                    # previous identity values from snapshot metadata
                    prev_id_values = {prev.get("doi"), prev.get("arxiv"), prev.get("pmid")}
                    new_versions = [r for r in new_primary if r.get("version") and str(r.get("version")) not in ("published", "preprint")]
                    substantive = [r for r in new_primary if identity(r) and identity(r) not in prev_id_values
                                   and not (record_title(r) and normalize_title(record_title(r)) == normalize_title(prev.get("title", "")))]
                    if new_versions:
                        ev = make_event("version_update", w, f"{window_key}|{w['work_key']}|version|{'/'.join(fps_of(new_versions))}",
                                        window_key, new_versions, alert=True, reason="new_version", subtype="new_version")
                        emit(ev)
                        changed = True
                    elif substantive:
                        ev = make_event("metadata_update", w, f"{window_key}|{w['work_key']}|meta|{'/'.join(fps_of(substantive))}",
                                        window_key, substantive, alert=False, reason="metadata_changed")
                        emit(ev)
                        changed = True
                    else:
                        ev = make_event("duplicate_existing", w, f"{window_key}|{w['work_key']}|dup|{'/'.join(fps_of(new_primary))}",
                                        window_key, new_primary, alert=False, reason="same_identity_already_seen")
                        emit(ev)
                        suppressed["duplicates"].append(ev["event_key"])
                        changed = True
            if new_retraction:
                ev = make_event("retraction", w, f"{window_key}|{w['work_key']}|retraction|{'/'.join(fps_of(new_retraction))}",
                                window_key, new_retraction, alert=True, reason="new_retraction_notice")
                emit(ev)
                changed = True
            if new_correction:
                ev = make_event("correction", w, f"{window_key}|{w['work_key']}|correction|{'/'.join(fps_of(new_correction))}",
                                window_key, new_correction, alert=True, reason="new_correction_notice")
                emit(ev)
                changed = True
            if not changed:
                if inwin_primary:
                    ev = make_event("duplicate_existing", w, f"{window_key}|{w['work_key']}|dup|{'/'.join(fps_of(inwin_primary))}",
                                    window_key, inwin_primary, alert=False, reason="already_in_snapshot")
                    emit(ev)
                    suppressed["duplicates"].append(ev["event_key"])
                else:
                    ev = make_event("unchanged", w, f"{window_key}|{w['work_key']}|unchanged", window_key, primaries,
                                    alert=False, reason="no_changes")
                    emit(ev)
                    suppressed["unchanged"].append(ev["event_key"])
        # notices on new work also produce separate events so alerts include type
        if prev is None and primaries:
            if new_retraction:
                ev = make_event("retraction", w, f"{window_key}|{w['work_key']}|retraction|{'/'.join(fps_of(new_retraction))}",
                                window_key, new_retraction, alert=True, reason="new_retraction_notice")
                emit(ev)
            if new_correction:
                ev = make_event("correction", w, f"{window_key}|{w['work_key']}|correction|{'/'.join(fps_of(new_correction))}",
                                window_key, new_correction, alert=True, reason="new_correction_notice")
                emit(ev)

    # events with alert flags: apply policy + idempotency + cooldown + deferral
    alerted_keys = set(str(k) for k in state.get("alerted_event_keys", []))
    for ev in events:
        if not ev.get("alert"):
            continue
        et = ev["type"]
        if not include.get(et, False):
            ev["alert"] = False
            ev["alert_reason"] = "type_suppressed_by_policy"
            if et == "backfill_old":
                suppressed["backfill"].append(ev["event_key"])
            continue
        if ev["event_key"] in alerted_keys:
            ev["alert"] = False
            ev["alert_reason"] = "already_alerted"
            suppressed["already_alerted"].append(ev["event_key"])

    # pending events from previous run
    pending = [e for e in (state.get("pending_alerts") or []) if isinstance(e, dict) and e.get("event_key")]
    known = {e["event_key"] for e in events}
    for pe in pending:
        if pe["event_key"] in alerted_keys:
            continue
        if pe["event_key"] in known:
            for e in events:
                if e["event_key"] == pe["event_key"]:
                    e["alert"] = True
                    e["alert_reason"] = "carried_from_pending"
                    e["pending"] = True
                    break
        else:
            pe = dict(pe)
            pe["alert"] = True
            pe["alert_reason"] = "carried_from_pending"
            pe["pending"] = True
            pe["carried"] = True
            events.append(pe)

    # cooldown for non-retraction
    if cooldown_h > 0:
        ledger = state.get("alerts") or []
        last_by_work = {}
        for entry in ledger:
            if not isinstance(entry, dict):
                continue
            sent = parse_dt(entry.get("sent_at"), tz_name, default_tz)
            if sent is None:
                continue
            for it in entry.get("items", []) if isinstance(entry.get("items"), list) else []:
                if isinstance(it, dict) and it.get("work_key"):
                    last_by_work[it["work_key"]] = max(last_by_work.get(it["work_key"], sent), sent)
        ref = end or (now or datetime.now(timezone.utc))
        for ev in events:
            if not ev.get("alert") or ev["type"] in ("retraction",):
                continue
            last = last_by_work.get(ev["work_key"])
            if last and 0 <= (ref - last).total_seconds() < cooldown_h * 3600:
                ev["alert"] = False
                ev["alert_reason"] = "cooldown"
                suppressed["cooldown"].append(ev["event_key"])

    # group alertable events by work_key
    candidates = [e for e in events if e.get("alert")]
    prio = {"retraction": 0, "correction": 1, "version_update": 2, "new_discovery": 3, "backfill_old": 4}
    candidates.sort(key=lambda e: (prio.get(e["type"], 9), e["work_key"], e["event_key"]))
    grouped = {}
    order = []
    for e in candidates:
        if e["work_key"] not in grouped:
            grouped[e["work_key"]] = []
            order.append(e["work_key"])
        grouped[e["work_key"]].append(e)
    digest_items, deferred = [], []
    for i, wk in enumerate(order):
        evs = grouped[wk]
        if i >= max_items:
            for e in evs:
                e["alert"] = False
                e["alert_reason"] = "deferred_cap"
                deferred.append(e)
            continue
        first = evs[0]
        types = []
        for e in evs:
            if e["type"] not in types:
                types.append(e["type"])
        item = {
            "item_id": f"A{len(digest_items) + 1:03d}",
            "work_key": wk,
            "title": first.get("title", ""),
            "doi": first.get("doi", ""),
            "arxiv": first.get("arxiv", ""),
            "published": first.get("published", ""),
            "types": types,
            "event_keys": [e["event_key"] for e in evs],
            "event_ids": [e["event_id"] for e in evs],
            "events": [{"type": e["type"], "subtype": e.get("subtype", ""),
                        "event_key": e["event_key"], "event_id": e["event_id"],
                        "evidence": e.get("evidence", [])[:3]} for e in evs],
            "summary": "; ".join(
                {"new_discovery": "new to the tracker in this window",
                 "version_update": f"version update ({e.get('subtype') or 'new version'})",
                 "retraction": "retraction notice",
                 "correction": "correction/erratum notice",
                 "backfill_old": "delayed indexing of older literature"}.get(e["type"], e["type"]) for e in evs),
        }
        digest_items.append(item)
    for e in deferred:
        suppressed["deferred"].append(e["event_key"])

    digest_id = "D_" + sha256_text(window_key + "|" + "|".join(
        ek for it in digest_items for ek in it["event_keys"]))[:12]
    digest = {
        "digest_id": digest_id,
        "subscription_id": subscription.get("subscription_id"),
        "window_key": window_key,
        "window": {"start": iso(start) if start else None, "end": iso(end) if end else None,
                   "timezone": tz_name},
        "generated_at": iso(now or datetime.now(timezone.utc)),
        "policy": {"max_items_per_digest": max_items,
                   "include": include, "cooldown_hours": cooldown_h},
        "items": digest_items,
        "deferred": [{"event_key": e["event_key"], "work_key": e["work_key"], "type": e["type"]} for e in deferred],
        "suppressed_counts": {k: len(v) for k, v in suppressed.items() if k != "deferred"},
        "counts": {"items": len(digest_items), "deferred": len(deferred),
                   "candidates": len(candidates)},
    }

    # assign event ids in deterministic order
    events.sort(key=lambda e: (e.get("type", ""), e.get("work_key", ""), e.get("event_key", "")))
    for i, e in enumerate(events, start=1):
        e["event_id"] = f"E{i:04d}"
    # refresh digest item event_ids after reassignment
    id_by_key = {e["event_key"]: e["event_id"] for e in events}
    for it in digest_items:
        it["event_ids"] = [id_by_key.get(k, "") for k in it["event_keys"]]
        for sub in it["events"]:
            sub["event_id"] = id_by_key.get(sub.get("event_key", ""), sub.get("event_id", ""))

    # -------- counts
    def cnt(et):
        return sum(1 for e in events if e.get("type") == et)

    counts = {
        "records_in": len(records),
        "works_in": len(cur_works),
        "events": len(events),
        "new_discovery": cnt("new_discovery"),
        "version_update": cnt("version_update"),
        "metadata_update": cnt("metadata_update"),
        "retraction": cnt("retraction"),
        "correction": cnt("correction"),
        "backfill_old": cnt("backfill_old"),
        "duplicate_existing": cnt("duplicate_existing"),
        "out_of_window": cnt("out_of_window"),
        "unchanged": cnt("unchanged"),
        "undated": cnt("undated"),
        "unlinked_notice": cnt("unlinked_notice"),
        "alert_items": len(digest_items),
        "deferred": len(deferred),
        "suppressed_total": sum(len(v) for k, v in suppressed.items() if k != "deferred"),
    }

    # -------- continuity
    prev_win = state.get("last_window") or {}
    prev_end = parse_dt(prev_win.get("end"), tz_name, default_tz)
    prev_start = parse_dt(prev_win.get("start"), tz_name, default_tz)
    if start is None:
        continuity = {"status": "unknown", "previous_end": iso(prev_end) if prev_end else None,
                      "start": None, "note": "no current window"}
    elif prev_end is None:
        continuity = {"status": "first_run", "previous_end": None, "start": iso(start),
                      "note": "no previous window recorded; cannot verify contiguity"}
        if state.get("snapshot") or state.get("previous_records"):
            warnings.append("previous snapshot exists but no previous window end was recorded; continuity unverified")
    elif abs((start - prev_end).total_seconds()) < 1:
        continuity = {"status": "contiguous", "previous_end": iso(prev_end), "start": iso(start), "gap_seconds": 0}
    elif start > prev_end:
        continuity = {"status": "gap", "previous_end": iso(prev_end), "start": iso(start),
                      "gap_seconds": int((start - prev_end).total_seconds()),
                      "note": "gap between previous window end and current start; consider backfill sweep"}
        warnings.append(f"window gap of {(start - prev_end).days} days between previous end and current start")
    else:
        continuity = {"status": "overlap", "previous_end": iso(prev_end), "start": iso(start),
                      "overlap_seconds": int((prev_end - start).total_seconds()),
                      "note": "current window starts before previous end; overlap may cause duplicates (dedup applied)"}
        warnings.append("window overlaps previous window; duplicate suppression applied")

    # -------- source coverage
    configured = [str(s).lower() for s in subscription.get("sources", [])]
    observed = sorted({record_source(r) for r in records if record_source(r) and record_source(r) != "unknown"})
    missing = [s for s in configured if s not in observed]
    bad_status = []
    for st in sources_status:
        if not isinstance(st, dict):
            continue
        status = str(st.get("status") or st.get("result") or "").lower()
        ok = st.get("ok")
        covered = st.get("window_covered", st.get("covered"))
        err = st.get("error") or st.get("message") or ""
        if status in ("rate_limited", "error", "failed", "timeout", "partial", "unavailable") or \
                ok is False or covered is False or err:
            bad_status.append(st)
    source_coverage = {"configured": configured, "observed": observed, "missing": missing,
                       "status_events": sources_status, "incomplete": bool(missing or bad_status),
                       "bad_status_count": len(bad_status)}
    if bad_status:
        warnings.append(f"{len(bad_status)} source fetch/status problem(s) reported; coverage may be incomplete")
    if missing:
        warnings.append("configured sources with no records in this window: " + ", ".join(missing))

    # -------- state_next
    next_snapshot = {}
    for k, e in prev_snapshot.items():
        next_snapshot[k] = dict(e)
    # works whose only classification is out_of_window are not recorded as seen
    skip_snapshot = set()
    for k in {w["work_key"] for w in cur_works}:
        evs_k = [e for e in events if e.get("work_key") == k]
        if evs_k and all(e.get("type") == "out_of_window" for e in evs_k):
            skip_snapshot.add(k)
    for w in cur_works:
        k = w["work_key"]
        if k in skip_snapshot:
            continue
        old = prev_snapshot.get(k) or {}
        fp = sorted(set(old.get("record_fingerprints", [])) | set(w["record_fingerprints"]))
        first_seen = old.get("first_seen") or iso(w.get("first_pub")) or iso(w.get("last_indexed")) or iso(start) or ""
        last_seen = iso(max([d for d in [w.get("last_indexed"), w.get("first_pub")] if d] or [end])) if (w.get("last_indexed") or w.get("first_pub") or end) else ""
        entry = snapshot_entry_from_work(w, window_key, first_seen=first_seen, last_seen=last_seen)
        entry["record_fingerprints"] = fp
        entry["aliases"] = sorted(set(old.get("aliases", [])) | set(w["aliases"]))
        entry["first_seen"] = first_seen
        entry["last_seen"] = last_seen
        entry["missing_in_current"] = False
        next_snapshot[k] = entry
    cur_keys = {w["work_key"] for w in cur_works}
    carried = []
    for k, e in next_snapshot.items():
        if k not in cur_keys:
            e = dict(e)
            e["missing_in_current"] = True
            next_snapshot[k] = e
            carried.append(k)
    if carried:
        warnings.append(f"{len(carried)} previous work(s) not present in this window's records; kept in snapshot (possible source lag)")

    new_alerted = set(alerted_keys)
    for it in digest_items:
        for ek in it["event_keys"]:
            new_alerted.add(ek)
    pending_after = [dict(e) for e in events
                     if e.get("alert_reason") == "deferred_cap"
                     or (e.get("pending") and not e.get("alert"))]

    state_next = {
        "subscription_id": subscription.get("subscription_id"),
        "last_window": {"start": iso(start) if start else None, "end": iso(end) if end else None},
        "watermark": iso(end) if end else (subscription.get("watermark") or ""),
        "snapshot": next_snapshot,
        "previous_records": [],
        "alerts": list(state.get("alerts") or []) + ([{
            "window_key": window_key, "digest_id": digest_id, "sent_at": iso(now or datetime.now(timezone.utc)),
            "item_count": len(digest_items), "event_keys": [ek for it in digest_items for ek in it["event_keys"]],
            "items": [{"work_key": it["work_key"], "types": it["types"], "event_keys": it["event_keys"]}
                      for it in digest_items],
        }] if digest_items else []),
        "alerted_event_keys": sorted(new_alerted),
        "pending_alerts": pending_after,
        "last_run": {"window_key": window_key, "digest_id": digest_id, "generated_at": iso(now or datetime.now(timezone.utc)),
                     "counts": counts},
    }

    # -------- replay record
    replay = {
        "window_key": window_key,
        "digest_id": digest_id,
        "steps": [
            "normalize identifiers (DOI lower/strip URL; arXiv base id without version; title key: NFKC lowercase, punctuation removed, stopwords dropped)",
            "cluster current records via shared aliases (DOI/arXiv/PMID/title) + fuzzy title bridge",
            "match clusters to previous snapshot aliases; unmatched clusters are new works",
            "classify: new work -> new_discovery if first publication >= window.start else backfill_old; existing -> diff records vs snapshot fingerprints",
            "retraction/correction notices attach to target work via retracts/corrects DOI or 'Retraction:/Correction:' title prefix",
            "alert candidates filtered by policy; event keys already in alerted_event_keys are suppressed; cap items per digest; remainder pending",
        ],
        "inputs": {"records": len(records), "previous_snapshot": len(prev_snapshot),
                   "window": {"start": iso(start) if start else None, "end": iso(end) if end else None}},
        "outputs": {"events": len(events), "alert_items": len(digest_items), "deferred": len(deferred),
                    "alerted_event_keys_added": [ek for ek in sorted(new_alerted) if ek not in alerted_keys]},
        "verify": "rerun track.py with state_next.json on the same records: alert_items should be 0 (all already alerted) unless deferred/pending items remained",
        "alerted_event_keys_hash": sha256_text(json.dumps(sorted(new_alerted))),
    }

    run = {
        "case_id": subscription.get("case_id") or subscription.get("subscription_id"),
        "subscription_id": subscription.get("subscription_id"),
        "generated_at": iso(now or datetime.now(timezone.utc)),
        "window": {"start": iso(start) if start else None, "end": iso(end) if end else None, "timezone": tz_name},
        "window_key": window_key,
        "continuity": continuity,
        "counts": counts,
        "events": events,
        "new_items": new_items,
        "updates": updates,
        "retractions": retractions,
        "corrections": corrections,
        "suppressed": suppressed,
        "digest": digest,
        "pending_after": [{"event_key": e.get("event_key"), "work_key": e.get("work_key"), "type": e.get("type")}
                          for e in pending_after],
        "source_coverage": source_coverage,
        "state_next": state_next,
        "replay": replay,
        "warnings": warnings,
    }
    return run


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--now", default="")
    ap.add_argument("--subscription", default="")
    ap.add_argument("--records", default="")
    ap.add_argument("--state", default="")
    a = ap.parse_args()
    work = Path(a.work)
    sub_p = Path(a.subscription) if a.subscription else work / "subscription.json"
    rec_p = Path(a.records) if a.records else work / "records.json"
    st_p = Path(a.state) if a.state else work / "state.json"
    subscription = jload(sub_p)
    records_doc = jload(rec_p)
    state = jload(st_p) or {}
    if subscription is None or records_doc is None:
        raise SystemExit("missing subscription.json or records.json; run ingest.py first or write them (see reference/tracking_schema.md)")
    now = parse_dt(a.now, "UTC") if a.now else datetime.now(timezone.utc)
    subscription.setdefault("case_id", subscription.get("subscription_id"))
    run = run_tracking(subscription, records_doc, state, now)
    jdump(work / "run.json", run)
    jdump(work / "digest.json", run["digest"])
    jdump(work / "events.json", {"case_id": run["case_id"], "window_key": run["window_key"],
                                 "events": run["events"], "counts": run["counts"]})
    jdump(work / "new_items.json", {"case_id": run["case_id"], "window_key": run["window_key"],
                                    "window": run["window"], "new_items": run["new_items"]})
    jdump(work / "state_next.json", run["state_next"])
    c = run["counts"]
    print("CASE_ID", run["case_id"])
    print("WINDOW", json.dumps(run["window"], ensure_ascii=False), "key", run["window_key"])
    print("CONTINUITY", run["continuity"]["status"])
    print("COUNTS", json.dumps(c, ensure_ascii=False))
    print("DIGEST", run["digest"]["digest_id"], "items", len(run["digest"]["items"]),
          "deferred", len(run["digest"]["deferred"]))
    for it in run["digest"]["items"]:
        print("  ALERT", it["item_id"], "+".join(it["types"]), "|", it["title"][:80])
    print("SUPPRESSED", json.dumps(run["digest"]["suppressed_counts"], ensure_ascii=False))
    if run["warnings"]:
        print("WARNINGS", len(run["warnings"]))
        for w in run["warnings"][:10]:
            print("  !", w)
    print("WROTE", work / "run.json", work / "digest.json", work / "events.json",
          work / "new_items.json", work / "state_next.json")


if __name__ == "__main__":
    main()
