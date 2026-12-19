#!/usr/bin/env python3
"""Shared helpers: file reading, text extraction, chunking, tokenization, BM25."""
from __future__ import annotations

import hashlib
import html
import json
import math
import re
import subprocess
import zipfile
from datetime import datetime, timezone
from pathlib import Path

TEXT_EXT = {".md", ".markdown", ".txt", ".rst", ".tex", ".csv", ".tsv", ".json",
            ".jsonl", ".yaml", ".yml", ".html", ".htm", ".xml", ".log", ".bib", ".ini", ".cfg"}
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
    try:
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
    except OSError:
        return None
    return h.hexdigest()


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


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
    return None


def resolve_ref(ref, roots, facts=None):
    """Resolve 'file#bNNNN' (block in index), 'file#pN' (page), 'case.json#path'."""
    if not isinstance(ref, str) or "#" not in ref:
        return None, None
    fname, frag = ref.split("#", 1)
    fname, frag = fname.strip(), frag.strip()
    if facts is not None and fname in ("case.json", "case"):
        v = lookup_json(facts, frag)
        return ("json", v) if v is not None else (None, None)
    if frag.startswith("b") and frag[1:].isdigit():
        for root in roots:
            idx = read_json(Path(root) / "index.json", None)
            if isinstance(idx, dict):
                for c in idx.get("chunks", []):
                    if c.get("locator") == ref:
                        return "block", c.get("text", "")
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
                    s = int(nums[0]); e = int(nums[1]) if len(nums) > 1 else s
                    return "line", "\n".join(txt.splitlines()[max(0, s - 1):e])
            return "line", (frag if frag in txt else None)
    return None, None


def norm_ws(s):
    return re.sub(r"\s+", " ", s or "").strip()


CURRENT_WORDS = ("current", "latest", "now", "effective", "authoritative", "approved",
                 "现行", "最新", "当前", "现在", "生效")
HISTORY_WORDS = ("previous", "old", "superseded", "earlier", "history", "historically", "former",
                 "what did", "v1", "v2", "v3", "之前", "以前", "旧", "历史", "原", "曾", "上一版")


def has_word(low: str, w: str) -> bool:
    if re.search(r"[a-z0-9]", w):
        return re.search(r"(?<![a-z0-9])" + re.escape(w) + r"(?![a-z0-9])", low) is not None
    return w in low


def match_words(low: str, words) -> list[str]:
    return [w for w in words if has_word(low, w)]


HISTORY_STRONG = ("previous", "old", "superseded", "earlier", "history", "historically", "former",
                  "what did", "之前", "以前", "旧", "历史", "原", "曾", "上一版")


def asks_current_question(text: str) -> bool:
    low = (text or "").lower()
    if match_words(low, HISTORY_STRONG):
        return False
    # "version 1" / "v2" mention only implies historical when no strong current word is present
    if re.search(r"\b(version\s+[123]|v[123])\b", low) and not match_words(
            low, ("current", "latest", "now", "现行", "最新", "当前", "现在")):
        return False
    return bool(match_words(low, CURRENT_WORDS))


def extract_text(path: Path):
    """Return (text, extraction_route, error)."""
    ext = path.suffix.lower()
    if ext in TEXT_EXT:
        try:
            raw = path.read_text(encoding="utf-8", errors="replace")
        except OSError as e:
            return None, "text", f"read error: {e}"
        if ext in (".html", ".htm"):
            raw = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", raw)
            raw = re.sub(r"(?s)<[^>]+>", " ", raw)
            raw = html.unescape(raw)
        elif ext == ".csv" or ext == ".tsv":
            raw = raw  # keep table lines verbatim for row-level search
        elif ext == ".json" or ext == ".jsonl":
            try:
                obj = json.loads(raw)
                raw = json.dumps(obj, ensure_ascii=False, indent=2)
            except json.JSONDecodeError:
                pass
        return raw, "text", None
    if ext == ".docx":
        try:
            with zipfile.ZipFile(path) as z:
                xml = z.read("word/document.xml").decode("utf-8", "replace")
            xml = xml.replace("</w:p>", "\n").replace("<w:tab/>", "\t")
            txt = re.sub(r"(?s)<[^>]+>", "", xml)
            txt = html.unescape(txt)
            return txt, "docx_zip_xml", None
        except Exception as e:
            return None, "docx_zip_xml", f"docx extraction failed: {e}"
    if ext == ".pdf":
        try:
            r = subprocess.run(["pdftotext", "-layout", str(path), "-"],
                               capture_output=True, text=True, timeout=60)
            if r.returncode == 0 and r.stdout.strip():
                return r.stdout, "pdftotext", None
        except Exception:
            pass
        for mod in ("pypdf", "PyPDF2"):
            try:
                m = __import__(mod)
                reader = m.PdfReader(str(path))
                pages = [(pg.extract_text() or "") for pg in reader.pages]
                txt = "\n\f\n".join(pages)
                if txt.strip():
                    return txt, mod, None
            except Exception:
                pass
        return None, "pdf", "no PDF extractor available (pdftotext/pypdf missing) or scanned PDF"
    return None, "unsupported", f"unsupported extension {ext}"


def tokenize(text: str) -> list[str]:
    text = (text or "").lower()
    toks = re.findall(r"[a-z0-9]+(?:[_\-\.][a-z0-9]+)*", text)
    out = []
    for t in toks:
        out.append(t)
        if len(t) > 4 and t.endswith("s") and not t.endswith("ss"):
            out.append(t[:-1])
    # CJK bigrams (approximate unigram/bigram search)
    cjk = re.findall(r"[\u4e00-\u9fff]", text)
    out.extend(cjk)
    for a, b in zip(cjk, cjk[1:]):
        out.append(a + b)
    return out


def chunk_text(text: str, max_chars: int = 1500):
    """Split into paragraph blocks; split overly long paragraphs by sentence."""
    blocks = []
    for para in re.split(r"\n\s*\n", text.replace("\r\n", "\n")):
        para = para.strip("\n")
        if not para.strip():
            continue
        if len(para) <= max_chars:
            blocks.append(para.strip())
            continue
        cur = ""
        for sent in re.split(r"(?<=[.!?。！？])\s+|\n", para):
            if not sent.strip():
                continue
            if len(cur) + len(sent) + 1 > max_chars and cur:
                blocks.append(cur.strip())
                cur = sent
            else:
                cur = (cur + " " + sent).strip()
        if cur.strip():
            blocks.append(cur.strip())
    return blocks


class BM25:
    def __init__(self, docs_tokens: list[list[str]], k1=1.5, b=0.75):
        self.k1, self.b = k1, b
        self.docs = docs_tokens
        self.N = len(docs_tokens)
        self.avgdl = (sum(len(d) for d in docs_tokens) / self.N) if self.N else 0.0
        self.df = {}
        self.tf = []
        for d in docs_tokens:
            tf = {}
            for t in d:
                tf[t] = tf.get(t, 0) + 1
            self.tf.append(tf)
            for t in tf:
                self.df[t] = self.df.get(t, 0) + 1
        self.idf = {t: math.log(1 + (self.N - n + 0.5) / (n + 0.5)) for t, n in self.df.items()}

    def score(self, query_tokens: list[str], i: int) -> float:
        s = 0.0
        d = self.docs[i]
        dl = len(d) or 1
        for t in set(query_tokens):
            f = self.tf[i].get(t, 0)
            if not f:
                continue
            s += self.idf.get(t, 0.0) * (f * (self.k1 + 1)) / (
                f + self.k1 * (1 - self.b + self.b * dl / (self.avgdl or 1)))
        return s
