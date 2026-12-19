#!/usr/bin/env python3
"""SQLite introspection helpers shared by inspect_db, apply_ops and finalize."""
from __future__ import annotations

import base64
import hashlib
import sqlite3
from pathlib import Path

from common import rows_to_dicts, sha256_file, sqlite_connect

INTERESTING = ("item", "collection", "creator", "author", "alias", "provenance", "tag",
               "note", "attachment", "relation", "identity", "merge", "source", "record",
               "library", "document", "citation", "review")


def json_safe(value):
    if isinstance(value, (bytes, bytearray, memoryview)):
        raw = bytes(value)
        try:
            return raw.decode("utf-8")
        except Exception:
            return {"base64": base64.b64encode(raw).decode("ascii")[:2000], "bytes": len(raw)}
    return value


def row_dict(row):
    if isinstance(row, sqlite3.Row):
        return {k: json_safe(row[k]) for k in row.keys()}
    return json_safe(row)


def table_info(conn, table):
    try:
        rows = conn.execute('PRAGMA table_info("%s")' % table.replace('"', '""')).fetchall()
    except sqlite3.Error:
        return []
    out = []
    for r in rows:
        out.append({"cid": r[0], "name": r[1], "type": r[2], "notnull": r[3],
                    "default": r[4], "pk": r[5]})
    return out


def pk_columns(conn, table):
    info = table_info(conn, table)
    pks = [c["name"] for c in sorted(info, key=lambda c: c["pk"]) if c["pk"]]
    return pks


def foreign_keys(conn, table):
    try:
        rows = conn.execute('PRAGMA foreign_key_list("%s")' % table.replace('"', '""')).fetchall()
    except sqlite3.Error:
        return []
    out = []
    for r in rows:
        out.append({"id": r[0], "seq": r[1], "table": r[2], "from": r[3], "to": r[4],
                    "on_update": r[5], "on_delete": r[6], "match": r[7]})
    return out


def list_tables(conn):
    rows = conn.execute(
        "SELECT name, type, sql FROM sqlite_master WHERE type IN ('table','view') "
        "AND name NOT LIKE 'sqlite_%' ORDER BY type, name").fetchall()
    return [{"name": r[0], "type": r[1], "sql": r[2] or ""} for r in rows]


def snapshot(db_path, sample_limit=5, include_triggers=True):
    """Return a JSON-serialisable snapshot of schema, counts and sample rows."""
    db_path = Path(db_path)
    snap = {"path": str(db_path), "exists": db_path.exists(), "error": None,
            "sha256": None, "size": None, "integrity": None, "tables": [], "views": [],
            "triggers": [], "indexes": [], "schema_fingerprint": None, "candidate_tables": []}
    if not db_path.exists():
        snap["error"] = "database file not found"
        return snap
    snap["sha256"] = sha256_file(db_path)
    snap["size"] = db_path.stat().st_size
    conn = None
    try:
        conn = sqlite_connect(db_path, readonly=True, timeout=5)
        snap["integrity"] = (conn.execute("PRAGMA integrity_check").fetchone() or [None])[0]
        schema_parts = []
        for t in list_tables(conn):
            if t["type"] == "view":
                snap["views"].append(t)
                continue
            name = t["name"]
            info = table_info(conn, name)
            fks = foreign_keys(conn, name)
            try:
                count = conn.execute('SELECT COUNT(*) FROM "%s"' % name.replace('"', '""')).fetchone()[0]
            except sqlite3.Error as exc:
                count = None
                t["count_error"] = str(exc)
            try:
                rows = conn.execute('SELECT * FROM "%s" LIMIT %d' % (
                    name.replace('"', '""'), int(sample_limit))).fetchall()
                sample = [row_dict(r) for r in rows]
            except sqlite3.Error:
                sample = []
            snap["tables"].append({"name": name, "count": count, "columns": info,
                                   "primary_keys": pk_columns(conn, name), "foreign_keys": fks,
                                   "sample": sample, "sql": t["sql"]})
            schema_parts.append("%s|%s" % (name, t["sql"]))
        if include_triggers:
            for r in conn.execute("SELECT name, tbl_name, sql FROM sqlite_master "
                                  "WHERE type='trigger' ORDER BY name").fetchall():
                snap["triggers"].append({"name": r[0], "table": r[1], "sql": r[2] or ""})
                schema_parts.append("trigger|%s|%s" % (r[0], r[2] or ""))
        for r in conn.execute("SELECT name, tbl_name, sql FROM sqlite_master "
                              "WHERE type='index' ORDER BY name").fetchall():
            snap["indexes"].append({"name": r[0], "table": r[1], "sql": r[2] or ""})
        snap["schema_fingerprint"] = hashlib.sha256(
            "\n".join(sorted(schema_parts)).encode("utf-8")).hexdigest()
        snap["candidate_tables"] = [t["name"] for t in snap["tables"]
                                    if any(k in t["name"].lower() for k in INTERESTING)]
    except Exception as exc:
        snap["error"] = "%s: %s" % (type(exc).__name__, exc)
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
    return snap


def backup_db(src, dest):
    """Consistent SQLite backup using the online backup API."""
    src, dest = Path(src), Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    s = sqlite_connect(src, readonly=True, timeout=5)
    try:
        d = sqlite3.connect(str(dest))
        try:
            s.backup(d)
        finally:
            d.close()
    finally:
        s.close()
    return dest


def table_fingerprint(conn, table):
    """Cheap content hash of a table (row count + ordered pk/row values)."""
    h = hashlib.sha256()
    try:
        rows = conn.execute('SELECT * FROM "%s"' % table.replace('"', '""')).fetchall()
        h.update(str(len(rows)).encode())
        for r in rows:
            h.update(repr(r).encode("utf-8", "replace"))
    except sqlite3.Error:
        return None
    return h.hexdigest()
