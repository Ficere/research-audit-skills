#!/usr/bin/env python3
"""Shared helpers for the academic-writing-with-provenance skill.

Python 3 standard library only. No network access. No case-specific data.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from pathlib import Path

SPACE_RE = re.compile(r"\s+")
PUNCT_RE = re.compile(r"[\u2018\u2019\u201c\u201d\u2013\u2014\u00a0]")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()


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
        json.dump(data, fh, ensure_ascii=False, indent=2, sort_keys=False)
        fh.write("\n")


def write_text(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def norm_ws(text):
    """Normalize whitespace and common typographic punctuation for quote matching."""
    text = (text or "").replace("\u00ad", "")
    text = PUNCT_RE.sub(lambda m: {"\u2018": "'", "\u2019": "'", "\u201c": '"',
                                   "\u201d": '"', "\u2013": "-", "\u2014": "-",
                                   "\u00a0": " "}[m.group(0)], text)
    return SPACE_RE.sub(" ", text).strip()


def norm_key(text):
    """Loose key for metadata comparison (lowercase, strip punctuation)."""
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def ensure_dir(path):
    Path(path).mkdir(parents=True, exist_ok=True)
    return Path(path)


def die(message, code=2):
    sys.stderr.write("ERROR: %s\n" % message)
    sys.exit(code)


def parse_args(argv=None):
    """Tiny deterministic argument parser: --key value / --key=value / --flag.

    Avoids argparse's auto-abbreviation and allows repeated options.
    Returns (options, positionals). Unknown options are kept as strings.
    """
    argv = list(sys.argv[1:] if argv is None else argv)
    opts, pos = {}, []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a.startswith("--"):
            key = a[2:]
            if "=" in key:
                key, val = key.split("=", 1)
                opts[key] = val
            elif i + 1 < len(argv) and not argv[i + 1].startswith("--"):
                opts[key] = argv[i + 1]
                i += 1
            else:
                opts[key] = True
        else:
            pos.append(a)
        i += 1
    return opts, pos
