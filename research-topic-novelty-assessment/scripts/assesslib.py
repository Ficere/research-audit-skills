#!/usr/bin/env python3
"""Shared helpers for the research-topic / novelty assessment skill."""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

TEXT_EXT = {".md", ".markdown", ".txt", ".rst", ".tex", ".csv", ".tsv", ".json",
            ".jsonl", ".yaml", ".yml", ".py", ".toml", ".ini", ".cfg", ".html",
            ".htm", ".xml", ".bib"}
DOC_EXT = {".pdf", ".docx", ".doc"}


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def read_text(path, default=""):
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


def write_json(path, obj):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")


def write_text(path, text):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(text, encoding="utf-8")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def flatten(obj, prefix=""):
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


def lookup_json(facts, frag):
    if frag in facts:
        return facts[frag]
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


def resolve_ref(ref, roots, facts=None):
    """Resolve 'file#bNNNN' | 'file#L12' | 'case.json#path'. Returns (kind, value)."""
    if not isinstance(ref, str) or "#" not in ref:
        return None, None
    fname, frag = ref.split("#", 1)
    fname, frag = fname.strip(), frag.strip()
    if facts is not None and fname in ("case.json", "case"):
        v = lookup_json(facts, frag)
        return ("json", v) if v is not None else (None, None)
    if frag.startswith("b") and frag[1:].isdigit():
        for root in roots:
            mats = read_json(Path(root) / "materials.json", None)
            if isinstance(mats, dict):
                for b in mats.get("blocks", []):
                    if b.get("id") == frag and b.get("source") == fname:
                        return "block", b.get("text", "")
    for root in roots:
        p = Path(root) / fname
        if p.exists():
            txt = read_text(p)
            if frag.startswith("b") and frag[1:].isdigit():
                m = re.search(rf"\[{re.escape(frag)}\]\s*(.*?)(?=\n\[b\d+\]|\Z)", txt, re.S)
                if m:
                    return "block", m.group(1).strip()
            if frag.startswith("L"):
                nums = re.findall(r"\d+", frag)
                if nums:
                    start = int(nums[0])
                    end = int(nums[1]) if len(nums) > 1 else start
                    lines = txt.splitlines()
                    return "line", "\n".join(lines[max(0, start - 1):end])
            return "line", (frag if frag in txt else None)
    return None, None


def norm_ws(s):
    return re.sub(r"\s+", " ", s or "").strip()


def slug(s, maxlen=60):
    s = re.sub(r"[^A-Za-z0-9_.\-]+", "_", str(s).strip())
    return (s or "item")[:maxlen]
