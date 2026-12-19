#!/usr/bin/env python3
"""Shared text / JSON helpers (Python 3 standard library only)."""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from pathlib import Path

CJK = "\u4e00-\u9fff"
PUNCT = "。！？!?；;…"


def read_text(path: str | Path) -> str:
    p = Path(path)
    raw = p.read_bytes()
    for enc in ("utf-8", "utf-8-sig", "utf-16", "gb18030", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def write_json(path: str | Path, data) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def read_json(path: str | Path, default=None):
    p = Path(path)
    if not p.exists():
        return default
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def norm(s: str) -> str:
    """Normalise for quote matching: NFKC, drop whitespace and zero-width chars."""
    if s is None:
        return ""
    s = unicodedata.normalize("NFKC", str(s))
    s = s.replace("\u200b", "").replace("\ufeff", "").replace("\u00a0", " ")
    s = re.sub(r"\s+", "", s)
    return s


def norm_quotes(s: str) -> str:
    """Normalise CJK/ASCII quotation marks and dashes for quote matching."""
    s = norm(s)
    table = {
        "“": '"', "”": '"', "‘": "'", "’": "'", "「": '"', "」": '"',
        "『": '"', "』": '"', "—": "-", "–": "-", "－": "-", "〜": "~",
    }
    for a, b in table.items():
        s = s.replace(a, b)
    return s


def clip(s: str, n: int = 120, ellipsis: str = "…") -> str:
    s = (s or "").strip()
    return s if len(s) <= n else s[: n - 1] + ellipsis


def split_sentences(text: str) -> list[str]:
    """Split Chinese/English text into sentences, keeping terminal punctuation."""
    text = text or ""
    out: list[str] = []
    buf = ""
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        buf += ch
        if ch in "。！？!?":
            # absorb closing quotes/brackets
            while i + 1 < n and text[i + 1] in "”’」』）)】]":
                i += 1
                buf += text[i]
            out.append(buf)
            buf = ""
        elif ch == "\n":
            if buf.strip():
                out.append(buf)
            buf = ""
        elif ch == "；" and len(buf) > 30:
            # semicolon separates clauses; keep as sentence boundary only when long
            out.append(buf)
            buf = ""
        i += 1
    if buf.strip():
        out.append(buf)
    return [s.strip() for s in out if s.strip()]


def sentence_at(text: str, needle: str, max_len: int = 400) -> dict:
    """Return the sentence containing needle plus neighbours inside a paragraph."""
    sents = split_sentences(text or "")
    target = norm_quotes(needle)
    idx = -1
    if target:
        for k, s in enumerate(sents):
            if target and target in norm_quotes(s):
                idx = k
                break
    if idx < 0:
        # locate by character offset
        pos = (text or "").find(needle) if needle else -1
        if pos < 0:
            return {"sentence": "", "prev_sentence": "", "next_sentence": "", "index": -1}
        acc = 0
        for k, s in enumerate(sents):
            if acc + len(s) >= pos or s in text[pos : pos + len(s)]:
                idx = k
                break
            acc += len(s)
        if idx < 0:
            idx = max(0, min(len(sents) - 1, len(sents) - 1))
    sentence = sents[idx] if sents else ""
    return {
        "sentence": clip(sentence, max_len),
        "prev_sentence": clip(sents[idx - 1], max_len) if idx > 0 else "",
        "next_sentence": clip(sents[idx + 1], max_len) if idx + 1 < len(sents) else "",
        "index": idx,
        "sentence_count": len(sents),
    }


def find_span(text: str, needle: str) -> dict:
    """Find needle in text; first exact, then normalised. Returns char span or -1."""
    if not needle or not text:
        return {"start": -1, "end": -1, "exact": False}
    pos = text.find(needle)
    if pos >= 0:
        return {"start": pos, "end": pos + len(needle), "exact": True}
    nt = norm_quotes(text)
    nn = norm_quotes(needle)
    if not nn:
        return {"start": -1, "end": -1, "exact": False}
    qpos = nt.find(nn)
    if qpos < 0:
        return {"start": -1, "end": -1, "exact": False}
    # Map normalised offset back to original offset.
    acc = 0
    start = end = -1
    for i, ch in enumerate(text):
        piece = norm_quotes(ch)
        if not piece:
            continue
        if acc == qpos:
            start = i
        acc += len(piece)
        if acc == qpos + len(nn):
            end = i + 1
            break
    return {"start": start, "end": end, "exact": False}


def quote_in_source(quote: str, source_text: str) -> bool:
    """True when quote (normalised) is a verbatim substring of source text."""
    q = norm_quotes(quote)
    if not q:
        return False
    return q in norm_quotes(source_text)


def natural_id_key(cid: str):
    m = re.match(r"^([A-Za-z]+)(\d*)[-_]?(\d+)$", str(cid))
    if not m:
        return (str(cid), 0)
    return (m.group(1) + m.group(2), int(m.group(3)))


def candidate_id_pattern() -> re.Pattern:
    return re.compile(r"(?<![A-Za-z0-9])((?:[CPSX]|[A-Z]{1,3})\d{0,3})[-–_]([0-9]{1,3})(?![0-9])")
