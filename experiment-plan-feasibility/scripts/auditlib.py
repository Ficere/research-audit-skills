#!/usr/bin/env python3
"""Shared helpers for the paper-logic-audit skill (stdlib only).

Functions here are intentionally dependency-free so the skill runs on any
Python 3.8+ interpreter the harness provides.
"""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

# --------------------------------------------------------------------------- #
# text normalisation
# --------------------------------------------------------------------------- #

_DASHES = "\u2010\u2011\u2012\u2013\u2014\u2015\u2212"
_QUOTES = {
    "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'",
    "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u2032": "'", "\u2033": '"',
    "\u00a0": " ", "\u2009": " ", "\u202f": " ", "\ufeff": "",
}


def norm_text(s: str) -> str:
    """Normalise text for *matching* (quotes are still verified against this)."""
    if s is None:
        return ""
    s = unicodedata.normalize("NFKC", str(s))
    for k, v in _QUOTES.items():
        s = s.replace(k, v)
    for d in _DASHES:
        s = s.replace(d, "-")
    s = s.replace("\u00ad", "")  # soft hyphen
    s = re.sub(r"-\s*\n\s*", "", s)  # de-hyphenate line breaks
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def norm_key(s: str) -> str:
    """Aggressive normalisation for substring checks: lower-case, no punct."""
    s = norm_text(s).lower()
    s = re.sub(r"[^0-9a-z\u4e00-\u9fff%.\-+ ]+", " ", s)
    s = re.sub(r"\s+", " ", s)
    return s.strip()


# --------------------------------------------------------------------------- #
# io helpers
# --------------------------------------------------------------------------- #

def read_json(path, default=None):
    p = Path(path)
    if not p.exists():
        return default
    try:
        with p.open("r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return default


def write_json(path, obj):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    return p


def read_text(path, errors="replace"):
    p = Path(path)
    raw = p.read_bytes()
    for enc in ("utf-8", "utf-8-sig", "utf-16", "latin-1"):
        try:
            return raw.decode(enc)
        except Exception:
            continue
    return raw.decode("utf-8", errors)


# --------------------------------------------------------------------------- #
# sentence splitting with light abbreviation protection
# --------------------------------------------------------------------------- #

_ABBREV = {
    "al", "e.g", "i.e", "eg", "ie", "fig", "figs", "eq", "eqs", "vs", "cf",
    "no", "nos", "vol", "pp", "dr", "mr", "mrs", "ms", "prof", "approx",
    "ca", "etc", "inc", "ltd", "co", "st", "suppl", "ref", "refs", "tab",
    "min", "max", "sec", "sect", "resp", "ed", "eds", "et", "u.s", "u.k",
}

_SENT_END = re.compile(r"(?<=[.!?。！？；;])\s+")
_CJK_END = re.compile(r"(?<=[。！？；])")


def split_sentences(text: str):
    """Return a list of sentences. CJK sentence enders never need whitespace."""
    text = norm_text(text)
    if not text:
        return []
    # Protect common abbreviations and decimal numbers.
    saved = {}

    def _save(m):
        key = f"\u0001{len(saved)}\u0001"
        saved[key] = m.group(0)
        return key

    tmp = re.sub(r"\b(?:[A-Za-z]\.){2,}", _save, text)          # e.g. U.S.A.
    tmp = re.sub(r"\b(?:e\.g|i\.e|et al|Fig|Eq|vs|No|Dr|Prof|approx|ca|cf|etc)\.", _save, tmp, flags=re.I)
    tmp = re.sub(r"\b\d+\.\d+", _save, tmp)                       # decimals
    tmp = re.sub(r"(?<=[。！？；])", "\u0002", tmp)
    parts = []
    buf = ""
    for ch in tmp:
        buf += ch
        if ch == "\u0002":
            parts.append(buf)
            buf = ""
        elif ch in ".!?":
            # only split when followed by whitespace / end, handled below
            pass
    if buf:
        parts.append(buf)
    # split ASCII sentence enders followed by whitespace + uppercase/digit/quote
    out = []
    for part in parts:
        out.extend(re.split(r"(?<=[.!?])\s+(?=[\"'(\[A-Z0-9\u4e00-\u9fff])", part))
    res = []
    for s in out:
        for k, v in saved.items():
            s = s.replace(k, v)
        s = re.sub(r"\s+", " ", s).strip()
        if s:
            res.append(s)
    return res


def first_person_claim(s: str) -> bool:
    return bool(re.search(r"\b(we|our|this (?:study|paper|work|article|analysis)|here)\b", s, re.I))


def truncate(s: str, n: int = 220) -> str:
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[: n - 1] + "…"
