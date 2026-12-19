#!/usr/bin/env python3
"""Shared helpers for the reproduction-validation skill (Python 3 stdlib only)."""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
from datetime import datetime, timezone
from pathlib import Path

TEXT_EXT = {".md", ".markdown", ".txt", ".rst", ".tex", ".csv", ".tsv", ".json",
            ".jsonl", ".yaml", ".yml", ".py", ".m", ".jl", ".r", ".toml", ".ini",
            ".cfg", ".log", ".html", ".htm", ".xml", ".bib"}
CODE_EXT = {".py", ".m", ".jl", ".r"}
DATA_EXT = {".csv", ".tsv", ".json", ".jsonl", ".npz", ".npy", ".parquet", ".xlsx"}
DOC_EXT = {".pdf", ".docx", ".doc"}


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def read_text(path, default="") -> str:
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return default


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return default


def write_json(path, obj) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2, sort_keys=False)
        f.write("\n")


def write_text(path, text: str) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(text, encoding="utf-8")


def sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha16(path) -> str:
    return sha256_file(path)[:16]


def sha_str(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8", "replace")).hexdigest()[:16]


def slug(s: str, maxlen: int = 60) -> str:
    s = re.sub(r"[^A-Za-z0-9_.\-]+", "_", s.strip())
    return (s or "item")[:maxlen]


def as_float(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        m = re.search(r"[-+]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][-+]?\d+)?", v.replace(",", ""))
        if m:
            try:
                return float(m.group(0))
            except ValueError:
                return None
    return None


def close_enough(a: float, b: float) -> bool:
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12)


def resolve_ref(ref: str, roots: list[Path], facts: dict | None = None):
    """Resolve a reference like 'case.json#a.b[0].c' or 'paper.md#b0007'.

    Returns (kind, value) where kind is 'json'|'block'|'line'|None.
    """
    if not isinstance(ref, str) or "#" not in ref:
        return None, None
    fname, frag = ref.split("#", 1)
    fname = fname.strip()
    frag = frag.strip()
    if facts is not None and fname in ("case.json", "case"):
        return "json", lookup_json(facts, frag)
    if frag.startswith("b") and frag[1:].isdigit():
        for root in roots:
            mats = read_json(root / "materials.json", None)
            if isinstance(mats, dict):
                for b in mats.get("blocks", []):
                    if b.get("id") == frag and b.get("source") == fname:
                        return "block", b.get("text", "")
    for root in roots:
        p = root / fname
        if p.exists():
            txt = read_text(p)
            if frag.startswith("b") and frag[1:].isdigit():
                # block anchor
                m = re.search(rf"\[{re.escape(frag)}\]\s*(.*?)(?=\n\[b\d+\]|\Z)", txt, re.S)
                return ("block", m.group(1).strip()) if m else ("block", None)
            if frag.startswith("L"):
                nums = re.findall(r"\d+", frag)
                if nums:
                    start = int(nums[0])
                    end = int(nums[1]) if len(nums) > 1 else start
                    lines = txt.splitlines()
                    return "line", "\n".join(lines[max(0, start - 1):end])
            # literal substring fallback
            return "line", (frag if frag in txt else None)
    return None, None


def lookup_json(facts: dict, frag: str):
    """Lookup dotted path in a facts leaf map or nested object."""
    if frag in facts:
        return facts[frag]
    # prefix match on a flat leaf map: return nested dict of remaining leaves
    pref = frag.rstrip(".") + "."
    sub = {k[len(pref):]: v for k, v in facts.items() if isinstance(k, str) and k.startswith(pref)}
    if sub:
        return sub
    cur = facts
    for tok in re.split(r"\.", frag):
        m = re.match(r"([^\[]+)(?:\[(\d+)\])?", tok)
        if not m:
            return None
        key, idx = m.group(1), m.group(2)
        if isinstance(cur, dict) and key in cur:
            cur = cur[key]
        else:
            return None
        if idx is not None:
            if isinstance(cur, list) and int(idx) < len(cur):
                cur = cur[int(idx)]
            else:
                return None
    return cur


def flatten(obj, prefix="") -> dict:
    out = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.update(flatten(v, f"{prefix}.{k}" if prefix else str(k)))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            out.update(flatten(v, f"{prefix}[{i}]"))
    else:
        out[prefix] = obj
    return out


def norm_ws(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()
