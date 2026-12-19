#!/usr/bin/env python3
"""Shared helpers for the research-workflow-automation skill (stdlib only)."""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

SPACE_RE = re.compile(r"\s+")


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return default


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2, default=str)
        fh.write("\n")


def write_text(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def append_jsonl(path, records):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        for r in records:
            fh.write(json.dumps(r, ensure_ascii=False, default=str) + "\n")


def read_jsonl(path):
    out = []
    try:
        with open(path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    try:
                        out.append(json.loads(line))
                    except Exception:
                        out.append({"raw": line})
    except OSError:
        pass
    return out


def ensure_dir(path):
    Path(path).mkdir(parents=True, exist_ok=True)
    return Path(path)


def norm_ws(text):
    return SPACE_RE.sub(" ", str(text or "")).strip()


def parse_args(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    opts, pos = {}, []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a.startswith("--"):
            key = a[2:]
            if "=" in key:
                key, val = key.split("=", 1)
                if key in MULTI:
                    opts.setdefault(key, []).append(val)
                else:
                    opts[key] = val
            elif i + 1 < len(argv) and not argv[i + 1].startswith("--"):
                val = argv[i + 1]
                if key in MULTI:
                    opts.setdefault(key, []).append(val)
                else:
                    opts[key] = val
                i += 1
            else:
                opts[key] = True
        else:
            pos.append(a)
        i += 1
    return opts, pos


MULTI = {"filter", "param", "check", "where"}


def opt_list(opts, key):
    v = opts.get(key)
    if v is None:
        return []
    if isinstance(v, list):
        return v
    return [v]


def sqlite_connect(path, readonly=False, timeout=10):
    path = str(path)
    if readonly:
        uri = "file:%s?mode=ro" % Path(path).resolve().as_posix().replace("?", "%3f").replace("#", "%23")
        conn = sqlite3.connect(uri, uri=True, timeout=timeout)
    else:
        conn = sqlite3.connect(path, timeout=timeout)
    conn.row_factory = sqlite3.Row
    return conn


def quote_ident(name):
    return '"' + str(name).replace('"', '""') + '"'


def rows_to_dicts(rows):
    out = []
    for r in rows:
        if isinstance(r, sqlite3.Row):
            out.append({k: r[k] for k in r.keys()})
        elif isinstance(r, dict):
            out.append(r)
        else:
            out.append(r)
    return out


def backoff_sleep(seconds):
    try:
        time.sleep(max(0.0, float(seconds)))
    except Exception:
        pass
