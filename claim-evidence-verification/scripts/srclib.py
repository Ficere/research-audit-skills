#!/usr/bin/env python3
"""Shared helpers for citation-claim-verification (Python 3 stdlib only)."""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from pathlib import Path

TEXT_EXT = {".md", ".markdown", ".txt", ".text", ".json", ".jsonl", ".csv", ".tsv",
            ".html", ".htm", ".xml", ".yaml", ".yml", ".tex", ".bib", ".ris", ".rdf"}
DOC_EXT = {".pdf", ".docx", ".doc", ".odt", ".rtf", ".epub"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".tif", ".tiff", ".bmp", ".svg"}
OFFICE_EXT = {".xlsx", ".xls", ".pptx", ".ppt", ".docx"}


def jdump(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def jload(path: Path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return default


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def norm_ws(s: str) -> str:
    """Collapse whitespace, normalize unicode compatibility forms, keep case."""
    s = unicodedata.normalize("NFKC", s or "")
    s = s.replace("\u00ad", "")
    s = re.sub(r"-\s*\n\s*", "-", s)
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def norm_quote(s: str) -> str:
    """Quote comparison: NFKC, fold dash/quote variants, drop all whitespace, lowercase."""
    s = unicodedata.normalize("NFKC", s or "")
    for a, b in (("\u2018", "'"), ("\u2019", "'"), ("\u201c", '"'), ("\u201d", '"'),
                 ("\u2013", "-"), ("\u2014", "-"), ("\u2212", "-"), ("\u00a0", " ")):
        s = s.replace(a, b)
    return re.sub(r"\s+", "", s).lower()


def quote_in_text(quote: str, text: str) -> bool:
    """True when quote appears verbatim (whitespace/case/punctuation-variant tolerant)."""
    q = norm_quote(quote)
    if len(q) < 2:
        return False
    return q in norm_quote(text)


def is_text_file(path: Path) -> bool:
    return path.suffix.lower() in TEXT_EXT


def file_kind(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in DOC_EXT:
        return "document"
    if ext in IMAGE_EXT:
        return "image"
    if ext in TEXT_EXT:
        return "text"
    if ext in OFFICE_EXT:
        return "office"
    return "other"


def safe_rel(path: Path, root: Path) -> str:
    try:
        return str(path.resolve().relative_to(root.resolve()))
    except Exception:
        return str(path)


def walk_files(root: Path, max_depth: int = 6):
    root = Path(root)
    out = []
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(root)
        if len(rel.parts) > max_depth + 1:
            continue
        if any(part.startswith(".") for part in rel.parts):
            continue
        if "__pycache__" in rel.parts:
            continue
        out.append(p)
    return out


_ONES = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
         "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
         "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
         "nineteen": 19}
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
         "eighty": 80, "ninety": 90}


def normalize_numbers(text: str) -> str:
    """Replace small English number words (0-99, incl. hyphenated tens) with digits so
    'sixty-four' matches '64'; leaves other words/decimals untouched."""
    if not text:
        return ""
    def repl(m):
        w = m.group(0).lower()
        parts = re.split(r"[-\s]+", w)
        if len(parts) == 1 and parts[0] in _ONES:
            return str(_ONES[parts[0]])
        if len(parts) == 2 and parts[0] in _TENS and parts[1] in _ONES and _ONES[parts[1]] < 10:
            return str(_TENS[parts[0]] + _ONES[parts[1]])
        if len(parts) == 1 and parts[0] in _TENS:
            return str(_TENS[parts[0]])
        return m.group(0)
    pat = r"\b(?:" + "|".join(sorted(list(_ONES) + list(_TENS), key=len, reverse=True)) + r")"
    pat += r"(?:[-\s](?:" + "|".join(sorted(list(_ONES), key=len, reverse=True)) + r"))?\b"
    return re.sub(pat, repl, text, flags=re.I)


def scope_in_text(scope: str, text: str) -> bool:
    """Lenient scope matching: exact normalized substring, or >=60% of significant scope
    tokens present in the text (numbers normalized: sixty-four == 64)."""
    ns = normalize_numbers(norm_quote(scope))
    nt = normalize_numbers(norm_quote(text))
    if ns and ns in nt:
        return True
    toks = [w for w in re.findall(r"[a-z0-9]+", normalize_numbers((scope or "").lower()))
            if len(w) > 2 and w not in {"the", "and", "for", "with", "from", "that", "this"}]
    if not toks:
        return False
    hits = sum(1 for t in toks if t in normalize_numbers((text or "").lower()))
    return hits / len(toks) >= 0.6
