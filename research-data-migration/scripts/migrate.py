#!/usr/bin/env python3
"""Transactional, idempotent migration of curated records into the SQLite target.

Usage:
    python3 scripts/migrate.py --work /app/work [--batch-size 50] [--dry-run]
    python3 scripts/migrate.py --work /app/work --resume
    python3 scripts/migrate.py --work /app/work --restore latest
    python3 scripts/migrate.py --work /app/work --simulate-failure-at 2

Guarantees:
  * a backup of the target DB is taken before the first write (path recorded in
    work/restore_points.json) and can be restored with --restore;
  * each batch runs in its own transaction (BEGIN IMMEDIATE ... COMMIT);
    a failure rolls the whole batch back and records the failure event; a
    checkpoint per committed batch lets --resume continue without redoing work;
  * inserts/updates are idempotent (rerun = all noop);
  * target-side conflicts are never silently overwritten: they are logged in
    migration_conflicts and kept unless curation sets apply=true or overwrite;
  * aliases are inserted with INSERT OR IGNORE into the alias table
    (existing alias table detected, otherwise record_aliases is created).

Reads: case_brief.json, extracted/records.json, curation.json
Writes: migration_state.json, migration_log.json, migration_conflicts.json,
        migration_plan.json, restore_points.json, transaction_events.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from common import load_json, now_iso, sha256_file, save_json

AUX_LOG = """CREATE TABLE IF NOT EXISTS migration_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, canonical_id TEXT, action TEXT,
  field TEXT, old_value TEXT, new_value TEXT, source TEXT, detail TEXT)"""
AUX_CHECKPOINT = """CREATE TABLE IF NOT EXISTS migration_checkpoint (
  batch_id TEXT PRIMARY KEY, last_record TEXT, ts TEXT, status TEXT, n_ops INTEGER)"""
AUX_CONFLICTS = """CREATE TABLE IF NOT EXISTS migration_conflicts (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, canonical_id TEXT, field TEXT,
  existing_value TEXT, incoming_value TEXT, resolved_value TEXT, resolution TEXT,
  rule TEXT, evidence TEXT)"""
AUX_ALIASES = """CREATE TABLE IF NOT EXISTS record_aliases (
  alias TEXT NOT NULL, canonical_id TEXT NOT NULL, kind TEXT, source TEXT,
  PRIMARY KEY (alias, canonical_id))"""


def q(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


class Migrator:
    def __init__(self, work: Path, batch_size: int, dry_run: bool, resume: bool,
                 simulate_failure_at: int):
        self.work = work
        self.batch_size = max(1, batch_size)
        self.dry_run = dry_run
        self.resume = resume
        self.fail_at = simulate_failure_at
        self.brief = load_json(work / "case_brief.json")
        self.extracted = load_json(work / "extracted" / "records.json", default=[])
        self.curation = load_json(work / "curation.json")
        if not self.brief or not self.curation:
            raise SystemExit("ERROR: case_brief.json / curation.json missing; run discovery, "
                             "extraction and draft_curation first, then save work/curation.json")
        tgt = self.curation.get("target", {})
        self.db_path = Path(tgt.get("db") or (self.brief.get("targets") or [{}])[0].get("path", ""))
        self.table = tgt.get("table", "")
        self.id_col = tgt.get("id_column", "id")
        if not self.db_path or not self.table:
            raise SystemExit("ERROR: curation.target.db / .table missing")
        self.run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        self.run_ts = now_iso()
        # log + transaction events are append-only history across runs; conflicts are per run
        self.log: list[dict] = load_json(work / "migration_log.json", default=[]) or []
        self.events: list[dict] = load_json(work / "transaction_events.json", default=[]) or []
        self.conflicts: list[dict] = []
        self.counts = {k: 0 for k in ("inserted", "updated", "filled", "noop", "conflict_kept",
                                      "conflict_resolved", "failed", "aliases_added",
                                      "checkpoint_skipped")}
        self.errors: list[str] = []
        self.state: dict = {}
        self.con: sqlite3.Connection | None = None

    # ------------------------------------------------------------------ log
    def add_event(self, canonical_id: str, action: str, field: str = "", old=None, new=None,
                  source: str = "", detail: str = "", persist: bool = True):
        self.log.append({
            "seq": len(self.log) + 1, "ts": self.run_ts, "canonical_id": canonical_id,
            "action": action, "field": field,
            "old_value": None if old is None else str(old),
            "new_value": None if new is None else str(new),
            "source": source, "detail": detail,
        })
        if persist:
            save_json(self.work / "migration_log.json", self.log)

    def add_conflict(self, canonical_id: str, field: str, existing, incoming, resolved,
                     resolution: str, rule: str, evidence: str):
        self.conflicts.append({
            "ts": self.run_ts, "canonical_id": canonical_id, "field": field,
            "existing_value": None if existing is None else str(existing),
            "incoming_value": None if incoming is None else str(incoming),
            "resolved_value": None if resolved is None else str(resolved),
            "resolution": resolution, "rule": rule, "evidence": evidence,
        })

    # ------------------------------------------------------------- db helpers
    def table_cols(self, con: sqlite3.Connection, table: str) -> list[dict]:
        return [dict(zip(("cid", "name", "type", "notnull", "dflt_value", "pk"),
                         r)) for r in con.execute(f"PRAGMA table_info({q(table)})")]

    def aux_setup(self, con: sqlite3.Connection):
        for ddl in (AUX_LOG, AUX_CHECKPOINT, AUX_CONFLICTS):
            con.execute(ddl)

    def alias_target(self, con: sqlite3.Connection) -> tuple[str, str, str]:
        tgt = self.curation.get("target", {})
        name = tgt.get("alias_table") or ""
        if not name:
            row = con.execute("SELECT name FROM sqlite_master WHERE type='table' "
                              "AND lower(name) LIKE '%alias%'").fetchone()
            name = row[0] if row else ""
        if not name:
            con.execute(AUX_ALIASES)
            return "record_aliases", "alias", "canonical_id"
        cols = [c["name"] for c in self.table_cols(con, name)]
        low = {c.lower(): c for c in cols}
        alias_col = next((c for c in cols if "alias" in c.lower()), low.get("alias", cols[0]))
        canon_col = next((c for c in cols if c.lower() in
                          ("canonical_id", "canonical", "target_id", "record_id", "to_id", "id")),
                         cols[1] if len(cols) > 1 else cols[0])
        return name, alias_col, canon_col

    def alias_source_col(self, con: sqlite3.Connection, table: str, cols: list[str]) -> str:
        return next((c for c in cols if c.lower() in ("source", "source_id", "origin")), "")

    # ---------------------------------------------------------------- planning
    def resolve_auto(self, rec_ids: list[str]) -> dict:
        """Auto-fill values keyed by target column (from curation.auto_fill + default rules)."""
        out: dict = {}
        sources = []
        for rid in rec_ids:
            if "-" in rid:
                sources.append(rid.rsplit("-", 1)[0])
        source_ids = ";".join(dict.fromkeys(sources))
        for af in self.curation.get("auto_fill", []):
            col, rule = af.get("target_field"), af.get("rule", "")
            if not col:
                continue
            if rule == "run_timestamp":
                out[col] = self.run_ts
            elif rule.startswith("constant:"):
                out[col] = rule.split(":", 1)[1]
            elif rule == "source_ids":
                out[col] = source_ids
        return out

    def build_ops(self, con: sqlite3.Connection):
        cols = self.table_cols(con, self.table)
        colnames = [c["name"] for c in cols]
        required = [c["name"] for c in cols if c["notnull"] and c["dflt_value"] is None
                    and not c["pk"]]
        known_targets = set(colnames)
        ops = []
        for rec in self.curation.get("records", []):
            cid = str(rec.get("canonical_id"))
            fields = {k: v for k, v in (rec.get("fields") or {}).items() if k in known_targets}
            auto = {k: v for k, v in self.resolve_auto(rec.get("record_ids", [])).items()
                    if k in known_targets}
            # conflicts metadata per field
            fmeta = {}
            for fc in rec.get("field_conflicts", []):
                fmeta.setdefault(fc.get("field", ""), []).append(fc)
            ops.append({"canonical_id": cid, "record_ids": rec.get("record_ids", []),
                        "fields": fields, "auto": auto, "fmeta": fmeta,
                        "overwrite": bool(rec.get("overwrite")), "rec": rec})
        # coverage of required columns (after curation)
        provided = set()
        for op in ops:
            provided |= set(op["fields"]) | set(op["auto"])
        # allow required columns filled by sqlite defaults only when dflt_value is not None
        missing_required = [c for c in required if c not in provided and c != self.id_col]
        if missing_required:
            self.errors.append("target required columns not covered by mapping/auto_fill: "
                               + ", ".join(missing_required))
        return ops, colnames, missing_required

    # -------------------------------------------------------------- execution
    def execute_batch(self, con: sqlite3.Connection, ops: list[dict], start_index: int):
        """Run ops inside the caller's open transaction. Returns list of state changes."""
        changes = []
        for offset, op in enumerate(ops):
            if self.fail_at and (start_index + offset + 1) == self.fail_at:
                raise RuntimeError(f"simulated failure at operation {start_index + offset + 1}")
            cid = op["canonical_id"]
            fields = dict(op["fields"])
            # desired values: curated fields resolved + target conflict rules
            cur_row = con.execute(f"SELECT * FROM {q(self.table)} WHERE {q(self.id_col)}=?",
                                  (cid,))
            row = cur_row.fetchone()
            existing = dict(zip([d[0] for d in cur_row.description], row)) if row else None
            if existing is None:
                vals = dict(fields)
                vals.update(op["auto"])
                cols = [self.id_col] + [c for c in vals if c != self.id_col]
                params = [cid] + [vals.get(c) for c in cols[1:]]
                sql = (f"INSERT INTO {q(self.table)} (" + ", ".join(q(c) for c in cols)
                       + ") VALUES (" + ", ".join("?" for _ in cols) + ")")
                con.execute(sql, params)
                self.counts["inserted"] += 1
                self.add_event(cid, "insert", "", None, json.dumps(vals, ensure_ascii=False),
                               ",".join(op["record_ids"]), "new record inserted", persist=False)
                changes.append({"canonical_id": cid, "action": "insert"})
                continue

            # existing row: compute changes
            updates: dict = {}
            for field, desired in fields.items():
                cur = existing.get(field)
                cur_s = "" if cur is None else str(cur)
                des_s = "" if desired is None else str(desired)
                if cur_s == des_s:
                    continue
                if cur_s == "":
                    updates[field] = desired
                    self.counts["filled"] += 1
                    self.add_event(cid, "fill", field, cur, desired, ",".join(op["record_ids"]),
                                   "empty target field filled", persist=False)
                    continue
                # conflict: check curation decisions
                metas = op["fmeta"].get(field, [])
                allowed = any(
                    (m.get("scope") == "target" and m.get("apply") is True
                     and (m.get("resolved") is not None and str(m.get("resolved")) == des_s))
                    for m in metas)
                if allowed or op["overwrite"]:
                    updates[field] = desired
                    self.counts["conflict_resolved"] += 1
                    rule = "curation_apply" if allowed else "record_overwrite"
                    self.add_conflict(cid, field, cur, desired, desired, "source_wins", rule,
                                      "curated field_conflicts apply=true" if allowed else "overwrite=true")
                    self.add_event(cid, "conflict_resolved", field, cur, desired,
                                   ",".join(op["record_ids"]), rule, persist=False)
                else:
                    self.counts["conflict_kept"] += 1
                    self.add_conflict(cid, field, cur, desired, cur, "kept_target", "default_preserve_target",
                                      "no apply=true in curation for this field")
                    self.add_event(cid, "conflict_kept", field, cur, desired,
                                   ",".join(op["record_ids"]), "target value preserved", persist=False)
            # auto-fill only empty columns; updated_at refreshed on update
            for col, val in op["auto"].items():
                cur = existing.get(col)
                if cur in (None, ""):
                    updates[col] = val
            if updates:
                set_sql = ", ".join(f"{q(c)}=?" for c in updates)
                con.execute(f"UPDATE {q(self.table)} SET {set_sql} WHERE {q(self.id_col)}=?",
                            list(updates.values()) + [cid])
                self.counts["updated"] += 1
                self.add_event(cid, "update", ",".join(updates), None,
                               json.dumps(updates, ensure_ascii=False), ",".join(op["record_ids"]),
                               "fields updated", persist=False)
                changes.append({"canonical_id": cid, "action": "update",
                                "fields": sorted(updates)})
            else:
                self.counts["noop"] += 1
                self.add_event(cid, "noop", "", None, None, ",".join(op["record_ids"]),
                               "already up to date", persist=False)
                changes.append({"canonical_id": cid, "action": "noop"})
        return changes

    def apply_aliases(self, con: sqlite3.Connection):
        atable, acol, ccol = self.alias_target(con)
        cols = [c["name"] for c in self.table_cols(con, atable)]
        src_col = next((c for c in cols if c.lower() in ("source", "source_id", "origin")), "")
        kind_col = next((c for c in cols if c.lower() in ("kind", "type", "alias_type")), "")
        added = 0
        for al in self.curation.get("aliases", []):
            cols_ins = [acol, ccol]
            params = [al.get("alias"), al.get("canonical_id")]
            if src_col:
                cols_ins.append(src_col)
                params.append("skill")
            if kind_col:
                cols_ins.append(kind_col)
                params.append(al.get("kind", ""))
            try:
                cur = con.execute(
                    f"INSERT OR IGNORE INTO {q(atable)} (" + ", ".join(q(c) for c in cols_ins)
                    + ") VALUES (" + ", ".join("?" for _ in cols_ins) + ")", params)
                if cur.rowcount > 0:
                    added += 1
            except sqlite3.Error as exc:
                self.errors.append(f"alias insert failed for {al.get('alias')}: {exc}")
        self.counts["aliases_added"] += added
        self.add_event("", "aliases", "", None, None, "curation.json",
                       f"{added} aliases added into {atable}", persist=False)

    # -------------------------------------------------------------------- main
    def run(self) -> int:
        db_existed = self.db_path.is_file()
        rows_before = 0
        sha_before = sha256_file(self.db_path) if db_existed else ""
        if db_existed:
            con0 = sqlite3.connect(self.db_path)
            try:
                rows_before = con0.execute(f"SELECT COUNT(*) FROM {q(self.table)}").fetchone()[0]
            except sqlite3.Error:
                rows_before = 0
            con0.close()

        # backup + restore points (not in dry-run)
        backup_path = ""
        if not self.dry_run and db_existed:
            bdir = self.work / "backup"
            bdir.mkdir(parents=True, exist_ok=True)
            backup_path = str(bdir / f"{self.db_path.stem}.before-{self.run_id}.sqlite")
            shutil.copy2(self.db_path, backup_path)
            points = load_json(self.work / "restore_points.json", default=[]) or []
            points.append({"backup": backup_path, "db": str(self.db_path),
                           "created_at": self.run_ts, "run_id": self.run_id,
                           "sha256": sha256_file(Path(backup_path)), "rows_before": rows_before})
            save_json(self.work / "restore_points.json", points)

        self.con = sqlite3.connect(self.db_path, isolation_level=None)
        con = self.con
        if not db_existed:
            # create the target table from curated fields (plain TEXT columns)
            recs = self.curation.get("records", [])
            cols = sorted({k for r in recs for k in (r.get("fields") or {})})
            ddl_cols = [f"{q(self.id_col)} TEXT PRIMARY KEY"] + [f"{q(c)} TEXT" for c in cols
                                                                  if c != self.id_col]
            con.execute(f"CREATE TABLE IF NOT EXISTS {q(self.table)} (" + ", ".join(ddl_cols) + ")")
            self.errors.append("target DB did not exist; created minimal table from curation fields")
        self.aux_setup(con)
        ops, colnames, missing_required = self.build_ops(con)

        plan = {
            "generated_at": self.run_ts, "db": str(self.db_path), "table": self.table,
            "id_column": self.id_col, "batch_size": self.batch_size,
            "operations": len(ops),
            "planned": [{"canonical_id": o["canonical_id"], "record_ids": o["record_ids"]}
                        for o in ops],
            "missing_required_columns": missing_required,
        }
        save_json(self.work / "migration_plan.json", plan)
        if missing_required:
            print("ERROR: target requires columns not covered:", ", ".join(missing_required))
            save_json(self.work / "migration_state.json", {
                "run_id": self.run_id, "status": "failed", "errors": self.errors,
                "missing_required_columns": missing_required})
            return 1
        if self.dry_run:
            print("DRY-RUN: planned", len(ops), "operations; db unchanged")
            save_json(self.work / "migration_state.json", {
                "run_id": self.run_id, "status": "dry_run", "dry_run": True,
                "operations": len(ops), "db": str(self.db_path), "table": self.table})
            return 0

        # source registration events
        for s in self.brief.get("sources", []):
            self.add_event("", "source_collected", "", None, None, s.get("path", ""),
                           f"sha256={s.get('sha256','')}; bytes={s.get('bytes')}", persist=False)

        total = len(ops)
        failed_batch = None
        start = 0
        while start < total:
            batch = ops[start:start + self.batch_size]
            bkey = hashlib.sha1((",".join(o["canonical_id"] for o in batch) + f"|{start}").encode()).hexdigest()[:12]
            if self.resume:
                r = con.execute("SELECT status FROM migration_checkpoint WHERE batch_id=?",
                                (bkey,)).fetchone()
                if r and r[0] in ("committed", "done"):
                    self.counts["checkpoint_skipped"] += 1
                    self.add_event("", "batch_skipped", "", None, None, "checkpoint",
                                   f"batch {bkey} already committed", persist=False)
                    start += self.batch_size
                    continue
            try:
                con.execute("BEGIN IMMEDIATE")
                self.execute_batch(con, batch, start)
                self.apply_aliases(con)
                con.execute("INSERT OR REPLACE INTO migration_checkpoint "
                            "(batch_id, last_record, ts, status, n_ops) VALUES (?,?,?,?,?)",
                            (bkey, batch[-1]["canonical_id"], self.run_ts, "committed", len(batch)))
                self.events.append({"ts": self.run_ts, "event": "batch_committed", "batch": bkey,
                                    "start": start, "n_ops": len(batch),
                                    "last_record": batch[-1]["canonical_id"]})
                con.execute("COMMIT")
                save_json(self.work / "migration_log.json", self.log)
            except Exception as exc:  # noqa: BLE001
                try:
                    con.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                failed_batch = {"batch": bkey, "start": start, "n_ops": len(batch),
                                "error": str(exc), "ts": self.run_ts}
                self.events.append({"ts": self.run_ts, "event": "batch_rolled_back", **failed_batch})
                self.counts["failed"] += 1
                self.errors.append(f"batch {bkey} rolled back: {exc}")
                save_json(self.work / "migration_log.json", self.log)
                break
            start += self.batch_size

        # write conflicts table + files
        for c in self.conflicts:
            con.execute("INSERT INTO migration_conflicts (ts, canonical_id, field, existing_value, "
                        "incoming_value, resolved_value, resolution, rule, evidence) "
                        "VALUES (?,?,?,?,?,?,?,?,?)",
                        (c["ts"], c["canonical_id"], c["field"], c["existing_value"],
                         c["incoming_value"], c["resolved_value"], c["resolution"], c["rule"],
                         c["evidence"]))
        save_json(self.work / "migration_conflicts.json", self.conflicts)
        save_json(self.work / "transaction_events.json", self.events)

        rows_after = con.execute(f"SELECT COUNT(*) FROM {q(self.table)}").fetchone()[0]
        if failed_batch is None:
            # full success: clear checkpoints so a later re-run verifies idempotency
            con.execute("DELETE FROM migration_checkpoint")
        db_sha_after = sha256_file(self.db_path)
        status = "completed" if failed_batch is None else "partial"
        state = {
            "run_id": self.run_id, "db": str(self.db_path), "table": self.table,
            "id_column": self.id_col, "started_at": self.run_ts, "finished_at": now_iso(),
            "status": status, "dry_run": False, "backup": backup_path,
            "db_sha256_before": sha_before, "db_sha256_after": db_sha_after,
            "rows_before": rows_before, "rows_after": rows_after,
            "operations": total, "counts": self.counts, "failed_batch": failed_batch,
            "unresolved_conflicts": [c for c in self.conflicts if c["resolution"] == "kept_target"],
            "resolved_conflicts": [c for c in self.conflicts if c["resolution"] != "kept_target"],
            "errors": self.errors,
            "events": self.events,
            "resume_command": f"python3 scripts/migrate.py --work {self.work} --resume",
            "restore_command": f"python3 scripts/migrate.py --work {self.work} --restore latest",
        }
        save_json(self.work / "migration_state.json", state)
        print("RUN:", self.run_id, "| status:", status)
        print("ROWS:", rows_before, "->", rows_after, "| counts:", json.dumps(self.counts))
        if self.conflicts:
            print("CONFLICTS:", len(self.conflicts), "| kept target:",
                  sum(1 for c in self.conflicts if c["resolution"] == "kept_target"),
                  "| resolved:", sum(1 for c in self.conflicts if c["resolution"] != "kept_target"))
        if backup_path:
            print("BACKUP:", backup_path)
        if failed_batch:
            print("FAILED BATCH rolled back:", failed_batch["error"])
            print("Resume with --resume (already-committed batches are skipped)")
            return 2
        return 0

    def restore(self, which: str) -> int:
        points = load_json(self.work / "restore_points.json", default=[]) or []
        if not points:
            print("ERROR: no restore points found")
            return 1
        if which == "latest":
            pt = points[-1]
        else:
            pt = next((p for p in points if p["backup"] == which or p["run_id"] == which), None)
            if pt is None:
                print("ERROR: restore point not found:", which)
                return 1
        src = Path(pt["backup"])
        if not src.is_file():
            print("ERROR: backup file missing:", src)
            return 1
        shutil.copy2(src, self.db_path)
        ok = sha256_file(self.db_path) == pt["sha256"]
        rec = {"ts": now_iso(), "restored": str(src), "to": str(self.db_path),
               "sha256": sha256_file(self.db_path), "verified": ok,
               "run_id": pt.get("run_id", "")}
        events = load_json(self.work / "restore_events.json", default=[]) or []
        events.append(rec)
        save_json(self.work / "restore_events.json", events)
        print("RESTORED:", src, "->", self.db_path, "| verified:", ok)
        return 0 if ok else 2


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--batch-size", type=int, default=50)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--restore", default="")
    ap.add_argument("--simulate-failure-at", type=int, default=0,
                    help="self-test only: force a failure at operation N to test rollback/resume")
    a = ap.parse_args()
    m = Migrator(Path(a.work), a.batch_size, a.dry_run, a.resume, a.simulate_failure_at)
    if a.restore:
        return m.restore(a.restore)
    return m.run()


if __name__ == "__main__":
    raise SystemExit(main())
