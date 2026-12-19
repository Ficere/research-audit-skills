#!/usr/bin/env python3
"""Shared helpers for the research-data-collection-and-migration skill.

Standard library only. Every script in this package imports from here so that
paths, JSON I/O and normalisation behave identically across steps.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from html.parser import HTMLParser

SKIP_DIRS = {"__pycache__", ".git", "node_modules", ".venv", "venv", ".idea", ".DS_Store"}


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_json(path, default=None):
    p = Path(path)
    if not p.is_file():
        return default
    try:
        return json.loads(p.read_text(encoding="utf-8", errors="replace"))
    except Exception:  # noqa: BLE001
        return default


def save_json(path, obj) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")


def save_text(path, text: str) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def read_text_any(path) -> str:
    raw = Path(path).read_bytes()
    for enc in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def normalize_space(value) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def strip_accents(value: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", value) if not unicodedata.combining(c))


def norm_key(value) -> str:
    """Lower-case, accent-stripped, alphanumeric-only key for fuzzy comparison."""
    s = strip_accents(normalize_space(value)).lower()
    return re.sub(r"[^a-z0-9]+", "", s)


def slugify(value: str, maxlen: int = 60) -> str:
    s = strip_accents(normalize_space(value)).lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return (s or "item")[:maxlen]


class _TextParser(HTMLParser):
    """Collect visible text, headings and link hrefs while skipping script/style."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.hrefs: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript", "head"):
            self._skip += 1
        if tag in ("p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "td", "th", "dt", "dd"):
            self.parts.append("\n")
        if tag == "a":
            for k, v in attrs:
                if k == "href" and v:
                    self.hrefs.append(v)

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript", "head") and self._skip:
            self._skip -= 1
        if tag in ("p", "div", "li", "tr", "h1", "h2", "h3", "h4", "td", "th", "dt", "dd"):
            self.parts.append("\n")

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def html_to_text(html: str) -> tuple[str, list[str]]:
    p = _TextParser()
    try:
        p.feed(html)
    except Exception:  # noqa: BLE001
        pass
    text = "".join(p.parts)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip(), sorted(set(p.hrefs))


def rel(path, base) -> str:
    try:
        return str(Path(path).resolve().relative_to(Path(base).resolve()))
    except ValueError:
        return str(path)


def log(msg: str) -> None:
    print(msg, file=sys.stderr)


def die(msg: str, code: int = 1):
    print("ERROR: " + msg, file=sys.stderr)
    raise SystemExit(code)


def find_workspace_script(name: str) -> Path:
    return Path(__file__).resolve().parent / name


def env_flag(name: str, default: str = "") -> str:
    return os.environ.get(name, default)
