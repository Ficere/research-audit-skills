#!/usr/bin/env python3
"""Inspect the initial SQLite target (read-only), save a consistent backup and a state snapshot.

Writes work/state_before.json and work/backups/state_before.sqlite. Prints the schema summary.
Never modifies the target database.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ensure_dir, parse_args, read_json, sha256_file, write_json  # noqa: E402
from dbutil import backup_db, snapshot  # noqa: E402


def main():
    opts, _ = parse_args()
    work = ensure_dir(opts.get("work", "/app/work"))
    manifest = read_json(work / "input_manifest.json", {}) or {}
    db = opts.get("db")
    if not db and (work / "db_path.txt").exists():
        try:
            db = (work / "db_path.txt").read_text(encoding="utf-8").strip() or None
        except OSError:
            db = None
    if not db:
        input_dir = Path(manifest.get("input_dir") or "/input")
        for h in manifest.get("db_hints") or []:
            val = str(h.get("value") or "").strip()
            if not val.lower().endswith((".sqlite", ".sqlite3", ".db")):
                continue
            cand = Path(val)
            if not cand.is_absolute():
                cand = input_dir / val
            if cand.exists() and cand.is_file():
                db = str(cand.resolve())
                break
    if not db:
        cands = manifest.get("db_candidates") or []
        if cands:
            db = cands[0].get("abs_path") or cands[0].get("path")
    if not db:
        # fallback: search input/work dirs for a SQLite file by magic header
        import os
        input_dir = Path(manifest.get("input_dir") or "/input")
        skip_parts = {"backups", "output", "node_modules", ".git", "raw", ".venv", "__pycache__"}
        magic = b"SQLite format 3\x00"
        for base_dir in (input_dir, input_dir.parent, Path("/input"), Path("/app/work")):
            if not base_dir or not Path(base_dir).exists():
                continue
            for cand in sorted(Path(base_dir).rglob("*")):
                if not cand.is_file() or any(p in skip_parts for p in cand.parts):
                    continue
                if cand.name.startswith(("state_before", "before_ops")):
                    continue
                try:
                    with open(cand, "rb") as fh:
                        if fh.read(16) == magic:
                            db = str(cand.resolve())
                            break
                except OSError:
                    continue
            if db:
                break
    if db:
        write_text_quiet = None
        try:
            (work / "db_path.txt").write_text(str(db) + "\n", encoding="utf-8")
        except OSError:
            pass
    if not db:
        print("ERROR: no SQLite database supplied (use --db or put it under /input)")
        write_json(work / "state_before.json", {
            "path": None, "exists": False, "error": "no database candidate found",
            "tables": [], "views": [], "triggers": [], "indexes": [], "candidate_tables": []})
        return 0
    snap = snapshot(db)
    state = {"path": db, "exists": snap.get("exists"), "error": snap.get("error"),
             "sha256": snap.get("sha256"), "size": snap.get("size"),
             "integrity": snap.get("integrity"), "tables": snap.get("tables", []),
             "views": snap.get("views", []), "triggers": snap.get("triggers", []),
             "indexes": snap.get("indexes", []),
             "schema_fingerprint": snap.get("schema_fingerprint"),
             "candidate_tables": snap.get("candidate_tables", [])}
    if snap.get("exists") and snap.get("error") is None:
        dest = work / "backups" / "state_before.sqlite"
        try:
            backup_db(db, dest)
            state["backup"] = {"path": str(dest), "sha256": sha256_file(dest),
                               "size": dest.stat().st_size}
        except Exception as exc:
            state["backup"] = {"error": "%s: %s" % (type(exc).__name__, exc)}
    write_json(work / "state_before.json", state)
    print("DB=%s exists=%s sha256=%s integrity=%s" % (
        state["path"], state["exists"], (state["sha256"] or "")[:16], state["integrity"]))
    if state["error"]:
        print("ERROR " + state["error"])
    print("TABLES=%d VIEWS=%d TRIGGERS=%d" % (
        len(state["tables"]), len(state["views"]), len(state["triggers"])))
    for t in state["tables"]:
        cols = ",".join(c["name"] for c in t["columns"][:12])
        fks = ";".join("%s->%s.%s" % (f["from"], f["table"], f["to"]) for f in t["foreign_keys"][:4])
        print("  %s: rows=%s cols=[%s]%s" % (
            t["name"], t["count"], cols, (" fks=[" + fks + "]") if fks else ""))
    if state["candidate_tables"]:
        print("CANDIDATE_TABLES=" + ",".join(state["candidate_tables"]))
    if state.get("backup", {}).get("path"):
        print("BACKUP=" + state["backup"]["path"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
