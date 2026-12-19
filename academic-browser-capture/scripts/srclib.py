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
