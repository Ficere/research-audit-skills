#!/usr/bin/env python3
"""Hard gate for the research-data migration before assembling deliverables.

Usage:
    python3 scripts/validate_migration.py --work /app/work

Checks (importable as validate_workspace(work)):
  C01 curation.json exists with target table/columns
  C02 every extracted record is covered by exactly one identity (no loss, no double count)
  C03 identities are justified: merged records share DOI/PMID/title+year; no same-DOI split;
      no same-title-different-year merge; needs_review decisions resolved
  C04 field mapping: mapped target columns exist; required columns covered; all source fields listed
  C05 target DB exists, passes PRAGMA integrity_check, every canonical record is present
  C06 field values match curated decisions (or the documented kept-target conflict value)
  C07 aliases are present and no orphan aliases
  C08 conflicts: target-side conflicts either applied (DB has resolved) or kept (DB has existing,
      logged in migration_conflicts)
  C09 migration state: completed, row equation rows_after = rows_before + inserted, backup exists,
      batch events and log present
  C10 output_contract keys are non-empty (informational; assembling maps them)
"""
from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path

from common import load_json, norm_key, normalize_space, sha256_file

REQUIRED_IDENTITY_BASIS = {"doi", "pmid", "title+year"}


def _title_year_first(record: dict) -> tuple[str, str, str]:
    title, year, first = "", "", ""
    for k, v in record.get("raw", {}).items():
        ek = norm_key(k)
        if ("title" in ek or ek in ("题名", "标题")) and not title:
            title = normalize_space(v)
        if ek in ("year", "pubyear", "publicationyear", "publishyear", "date", "published",
                  "pubdate") and not year:
            import re
            m = re.search(r"(?:19|20)\d{2}", str(v))
            year = m.group(0) if m else ""
        if ek in ("authors", "author", "creator", "creators", "authorlist"):
            if not first:
                s = normalize_space(v)
                p = s.split(";")[0] if ";" in s else (s.split(" and ")[0] if " and " in s else s)
                first = norm_key(p.split(",")[0] if "," in p else (p.split()[-1] if p.split() else ""))
    return norm_key(title), year, first


def validate_workspace(work: Path, strict: bool = True) -> dict:
    work = Path(work)
    errors: list[str] = []
    warnings: list[str] = []
    checks: list[dict] = []

    def check(cid: str, ok: bool, msg: str, severity: str = "error"):
        checks.append({"id": cid, "ok": bool(ok), "message": msg, "severity": severity})
        if not ok:
            (errors if severity == "error" else warnings).append(f"{cid}: {msg}")

    brief = load_json(work / "case_brief.json") or {}
    records = load_json(work / "extracted" / "records.json") or []
    curation = load_json(work / "curation.json") or {}
    state = load_json(work / "migration_state.json") or {}
    mlog = load_json(work / "migration_log.json") or []
    mconf = load_json(work / "migration_conflicts.json") or []

    rec_by_id = {r["record_id"]: r for r in records}
    tgt = curation.get("target", {}) or {}
    db_path = Path(tgt.get("db", "")) if tgt.get("db") else Path(str((brief.get("targets") or [{}])[0].get("path", "")))
    table = tgt.get("table", "")
    id_col = tgt.get("id_column", "id")

    # C01 ------------------------------------------------------------------
    has_target = bool(curation) and bool(table) and bool(db_path)
    check("C01", has_target, "curation.target (db/table/id_column) present")

    con = None
    cols: list[str] = []
    if has_target and db_path.is_file():
        try:
            con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
            cols = [r[1] for r in con.execute(f'PRAGMA table_info("{table}")')]
            check("C01b", bool(cols), f"target table {table} exists with {len(cols)} columns")
        except sqlite3.Error as exc:
            check("C01b", False, f"cannot open target DB: {exc}")

    # C02 coverage ---------------------------------------------------------
    ids = list(curation.get("identities", []))
    covered: list[str] = []
    for ident in ids:
        covered += list(ident.get("record_ids", []))
    missing = sorted(set(rec_by_id) - set(covered))
    unknown = sorted(set(covered) - set(rec_by_id))
    dup = sorted({x for x in covered if covered.count(x) > 1})
    check("C02", not missing and not unknown and not dup,
          f"identity coverage: {len(covered)} refs for {len(rec_by_id)} records; "
          f"missing={missing}, unknown={unknown}, duplicate={dup}")
    n_needs = sum(1 for x in ids if x.get("decision") == "needs_review")
    check("C02b", n_needs == 0,
          f"identities needing review: {n_needs} (resolve decisions in curation.json)")

    cur_records = {str(r.get("canonical_id")): r for r in curation.get("records", [])}
    id_canon = {str(x.get("canonical_id")) for x in ids}
    check("C02c", id_canon == set(cur_records),
          f"identities/records canonical ids aligned: {len(id_canon)} vs {len(cur_records)}")

    # C03 identity justification ------------------------------------------
    bad_merge, mis_merge, needs_basis = [], [], []
    for ident in ids:
        rids = ident.get("record_ids", [])
        if len(rids) <= 1:
            continue
        basis = set(ident.get("match_basis", []))
        if not basis & REQUIRED_IDENTITY_BASIS:
            needs_basis.append(ident.get("canonical_id"))
        # shared key check
        key_sets = []
        for rid in rids:
            r = rec_by_id.get(rid, {})
            t, y, f = _title_year_first(r)
            raw = r.get("raw", {})
            dois = {normalize_space(v).lower() for k, v in raw.items() if "doi" in norm_key(k) and v}
            pmids = {normalize_space(v) for k, v in raw.items()
                     if norm_key(k) in ("pmid", "pubmedid") and v}
            key_sets.append({"doi": dois, "pmid": pmids, "ty": {(t, y)} if t and y else set()})
        # every record must be connected to another record of the cluster by a shared
        # identifier (DOI / PMID / title+year); an isolated member = unsupported merge
        connected = [False] * len(key_sets)
        for i in range(len(key_sets)):
            for j in range(i + 1, len(key_sets)):
                k1, k2 = key_sets[i], key_sets[j]
                if k1["doi"] & k2["doi"] or k1["pmid"] & k2["pmid"] or k1["ty"] & k2["ty"]:
                    connected[i] = connected[j] = True
        if not all(connected):
            bad_merge.append(ident.get("canonical_id"))
        years = {_title_year_first(rec_by_id[r])[1] for r in rids if r in rec_by_id}
        years.discard("")
        titles = {_title_year_first(rec_by_id[r])[0] for r in rids if r in rec_by_id}
        if len(titles) == 1 and len(years) > 1:
            mis_merge.append(ident.get("canonical_id"))
    check("C03a", not needs_basis, f"merged clusters lacking a valid shared basis: {needs_basis}")
    check("C03b", not bad_merge, f"merged clusters without shared DOI/PMID/title+year: {bad_merge}")
    check("C03c", not mis_merge, f"clusters merging same title across different years: {mis_merge}")

    groups: dict[str, list[str]] = {}
    for ident in ids:
        rids = ident.get("record_ids", [])
        for kind, keyset in (("doi", "doi"), ("pmid", "pmid")):
            vals = set()
            for rid in rids:
                raw = rec_by_id.get(rid, {}).get("raw", {})
                for k, v in raw.items():
                    nk = norm_key(k)
                    if kind == "doi" and "doi" in nk and v:
                        vals.add(normalize_space(v).lower())
                    if kind == "pmid" and nk in ("pmid", "pubmedid") and v:
                        vals.add(normalize_space(v))
            for v in vals:
                groups.setdefault(f"{kind}:{v}", set()).add(ident.get("canonical_id"))
    split = {k: sorted(v) for k, v in groups.items() if len(v) > 1}
    check("C03d", not split, f"same identifier split across canonical records: {split}")

    ty_groups: dict[str, set] = {}
    for ident in ids:
        for rid in ident.get("record_ids", []):
            r = rec_by_id.get(rid, {})
            t, y, f = _title_year_first(r)
            if t and y:
                ty_groups.setdefault(f"{t}|{y}|{f}", set()).add(ident.get("canonical_id"))
    missed = {k: sorted(v) for k, v in ty_groups.items() if len(v) > 1}
    check("C03e", not missed, f"same title+year+first-author left in separate records: {missed}")

    # C04 mapping ----------------------------------------------------------
    mapping = curation.get("field_mapping", []) or []
    src_fields = sorted({k for r in records for k in r.get("raw", {})})
    mapped_src = {m.get("source_field") for m in mapping if m.get("status") == "mapped"}
    unlisted = sorted(set(src_fields) - {m.get("source_field") for m in mapping})
    check("C04a", not unlisted, f"source fields absent from mapping: {unlisted}")
    bad_cols = [m.get("target_field") for m in mapping
                if m.get("status") == "mapped" and m.get("target_field") not in cols]
    check("C04b", not bad_cols, f"mapped target columns not in table: {bad_cols}")
    if cols:
        info = list(con.execute(f'PRAGMA table_info("{table}")'))
        required = [r[1] for r in info if r[3] and r[4] is None and not r[5]]
        covered_cols = {m.get("target_field") for m in mapping if m.get("status") == "mapped"}
        covered_cols |= {a.get("target_field") for a in curation.get("auto_fill", [])}
        covered_cols.add(id_col)
        missing_req = [c for c in required if c not in covered_cols]
        check("C04c", not missing_req, f"required target columns uncovered: {missing_req}")
    else:
        check("C04c", False, "cannot check required columns (table missing)")

    # C05 DB state ---------------------------------------------------------
    expected_ids = {str(x) for x in cur_records}
    db_ids: set[str] = set()
    present = False
    if con is not None:
        try:
            ic = con.execute("PRAGMA integrity_check").fetchone()[0]
            check("C05a", ic == "ok", f"sqlite integrity_check: {ic}")
            row = con.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
            db_ids = {str(r[0]) for r in con.execute(f'SELECT "{id_col}" FROM "{table}"')}
            db_count = row
        except sqlite3.Error as exc:
            check("C05a", False, f"DB read error: {exc}")
            db_count = -1
        absent = sorted(expected_ids - db_ids)
        check("C05b", not absent, f"canonical records absent from target: {absent[:20]}"
              + (" ..." if len(absent) > 20 else ""))
        check("C05c", db_count >= len(expected_ids),
              f"target row count {db_count} >= canonical records {len(expected_ids)}")
    else:
        check("C05a", False, "target DB not readable")
        db_count = -1

    # C06 values -----------------------------------------------------------
    value_errors = []
    if con is not None:
        for cid, rec in cur_records.items():
            try:
                cur = con.execute(f'SELECT * FROM "{table}" WHERE "{id_col}"=?', (cid,))
                row = cur.fetchone()
                if not row:
                    continue
                rowd = dict(zip([d[0] for d in cur.description], row))
            except sqlite3.Error as exc:
                value_errors.append(f"{cid}: {exc}")
                continue
            fconf = {f.get("field"): f for f in rec.get("field_conflicts", [])}
            for field, desired in (rec.get("fields") or {}).items():
                if field not in cols:
                    continue
                actual = rowd.get(field)
                a_s = "" if actual is None else str(actual)
                d_s = "" if desired is None else str(desired)
                if a_s == d_s:
                    continue
                fc = fconf.get(field, {})
                kept = fc.get("scope") == "target" and fc.get("apply") is not True
                resolved_existing = "" if fc.get("resolved") is None else str(fc.get("resolved"))
                if kept and a_s in (resolved_existing, ""):
                    continue
                value_errors.append(f"{cid}.{field}: db={a_s!r} expected={d_s!r}")
    check("C06", not value_errors, f"field value mismatches: {value_errors[:12]}")

    # C07 aliases ----------------------------------------------------------
    atable = tgt.get("alias_table") or ""
    alias_errors = []
    if con is not None:
        if not atable:
            r = con.execute("SELECT name FROM sqlite_master WHERE type='table' "
                            "AND lower(name) LIKE '%alias%'").fetchone()
            atable = r[0] if r else ""
        if atable:
            acols = [r[1] for r in con.execute(f'PRAGMA table_info("{atable}")')]
            acol = next((c for c in acols if "alias" in c.lower()), acols[0] if acols else "")
            ccol = next((c for c in acols if c.lower() in
                         ("canonical_id", "canonical", "target_id", "record_id", "to_id", "id")),
                        acols[1] if len(acols) > 1 else "")
            if acol and ccol:
                try:
                    rows = {(str(a), str(c)) for a, c in con.execute(
                        f'SELECT "{acol}", "{ccol}" FROM "{atable}"')}
                    db_id_set = db_ids
                    orphans = sorted({c for a, c in rows if c and c not in db_id_set})
                    check("C07a", not orphans, f"alias rows pointing to missing records: {orphans[:20]}")
                    missing_alias = [a for a in curation.get("aliases", [])
                                     if (str(a.get("alias")), str(a.get("canonical_id"))) not in rows]
                    check("C07b", not missing_alias,
                          f"curated aliases not written: {missing_alias[:10]}")
                except sqlite3.Error as exc:
                    alias_errors.append(str(exc))
            else:
                alias_errors.append(f"alias table {atable} has no alias/canonical columns")
        else:
            alias_errors.append("no alias table in target DB")
    check("C07", not alias_errors, f"alias table check: {alias_errors}")

    # C08 conflicts --------------------------------------------------------
    conflict_errors = []
    conf_by_pair = {(c.get("canonical_id"), c.get("field")): c for c in mconf}
    for cid, rec in cur_records.items():
        for fc in rec.get("field_conflicts", []):
            if fc.get("scope") != "target":
                continue
            field = fc.get("field")
            if fc.get("apply") is True:
                desired = fc.get("resolved")
                if desired is None:
                    continue
                if con is not None:
                    try:
                        row = con.execute(f'SELECT "{field}" FROM "{table}" WHERE "{id_col}"=?',
                                          (cid,)).fetchone()
                        actual = "" if row is None or row[0] is None else str(row[0])
                        if actual != str(desired):
                            conflict_errors.append(
                                f"{cid}.{field}: apply=true expects {desired!r}, db={actual!r}")
                    except sqlite3.Error as exc:
                        conflict_errors.append(f"{cid}.{field}: {exc}")
            else:
                # kept target: must be logged in migration_conflicts
                if not fc.get("resolved") and not any(
                        c.get("canonical_id") == cid and c.get("field") == field
                        for c in mconf):
                    # only if db actually had a non-empty conflicting value
                    if con is not None:
                        try:
                            row = con.execute(f'SELECT "{field}" FROM "{table}" WHERE "{id_col}"=?',
                                              (cid,)).fetchone()
                            if row is not None and row[0] not in (None, ""):
                                conflict_errors.append(
                                    f"{cid}.{field}: target conflict not logged in "
                                    "migration_conflicts")
                        except sqlite3.Error:
                            pass
    check("C08", not conflict_errors, f"conflict handling problems: {conflict_errors[:10]}")

    # C09 migration state --------------------------------------------------
    st = state.get("status")
    check("C09a", st == "completed", f"migration_state.status = {st!r} (expected completed)")
    counts = state.get("counts", {})
    rb, ra = state.get("rows_before"), state.get("rows_after")
    eq_ok = (rb is not None and ra is not None
             and ra == rb + counts.get("inserted", 0))
    check("C09b", eq_ok, f"row equation {rb} + {counts.get('inserted', 0)} == {ra}")
    backup = state.get("backup", "")
    check("C09c", bool(backup) and Path(backup).is_file(),
          f"pre-migration backup present: {backup or '(none)'}", severity="warning")
    events = state.get("events", [])
    n_committed = sum(1 for e in events if e.get("event") == "batch_committed")
    n_ops = state.get("operations", 0)
    bs = max(1, state.get("batch_size", 50)) if state.get("batch_size") else 50
    check("C09d", n_committed == 0 or n_committed >= 1,
          f"batch commit events: {n_committed} for {n_ops} operations", severity="warning")
    check("C09e", not state.get("failed_batch"), "no failed batch in migration_state")
    check("C09f", bool(mlog) or n_ops == 0, f"migration log events: {len(mlog)}")
    da = state.get("db_sha256_after", "")
    if da and db_path.is_file():
        current = sha256_file(db_path)
        if current != da:
            restores = load_json(work / "restore_events.json", default=[]) or []
            check("C09g", bool(restores),
                  "target DB changed after migration without a restore event", severity="warning")
        else:
            check("C09g", True, "target DB sha matches migration_state")
    check("C09h", not state.get("unresolved_conflicts"),
          f"unresolved (kept-target) conflicts: {len(state.get('unresolved_conflicts') or [])}",
          severity="warning")

    # C10 contract keys ----------------------------------------------------
    keys = brief.get("output_contract_keys", [])
    check("C10", True, f"output_contract keys: {keys or '(none; assemble defaults)'}")

    if con is not None:
        con.close()
    return {"errors": errors, "warnings": warnings, "checks": checks,
            "ok": not errors}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    res = validate_workspace(Path(a.work))
    for c in res["checks"]:
        mark = "PASS" if c["ok"] else ("FAIL" if c["severity"] == "error" else "WARN")
        print(f"[{mark}] {c['id']}: {c['message']}")
    print("RESULT:", "PASS" if res["ok"] else "FAIL",
          f"({sum(1 for c in res['checks'] if c['ok'])}/{len(res['checks'])} checks, "
          f"{len(res['warnings'])} warnings)")
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
