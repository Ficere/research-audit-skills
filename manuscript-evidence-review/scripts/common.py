#!/usr/bin/env python3
"""Shared helpers for the analysis-evidence-ledger skill (Python 3 stdlib only)."""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
from pathlib import Path

SKILL_NAME = "analysis-evidence-ledger"
SKILL_VERSION = "1.0.0"

MISSING_TOKENS = {"", "na", "n/a", "nan", "null", "none", "?", ".", "-", "missing"}


def to_float(v):
    """Parse a number; return None for missing/unparseable. Booleans are not numbers."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v) if math.isfinite(float(v)) else None
    s = str(v).strip()
    if s.lower() in MISSING_TOKENS:
        return None
    try:
        x = float(s.replace(",", ""))
        return x if math.isfinite(x) else None
    except ValueError:
        return None


def is_missing(v):
    if v is None:
        return True
    if isinstance(v, float) and math.isnan(v):
        return True
    return isinstance(v, str) and v.strip().lower() in MISSING_TOKENS


def load_json(path, default=None):
    p = Path(path)
    if not p.exists():
        return default
    return json.loads(p.read_text(encoding="utf-8"))


def write_json(path, obj):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=False) + "\n", encoding="utf-8")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def find_case_id(case):
    """Best-effort extraction of the case identifier from case.json."""
    if not isinstance(case, dict):
        return None
    for key in ("case_id", "caseId", "id", "task_id", "instance_id", "name"):
        v = case.get(key)
        if isinstance(v, str) and v.strip():
            return v.strip()
    for nest in ("meta", "metadata", "input"):
        sub = case.get(nest)
        if isinstance(sub, dict):
            cid = find_case_id(sub)
            if cid:
                return cid
    return None


def contract_fields(contract):
    """Flatten an output_contract of unknown shape into a list of top-level field names.

    Supported shapes:
      ["field", ...]                               -> the list
      {"required_fields": [...]}                   -> that list
      {"fields": {"a": "...", "b": "..."}}         -> keys of fields
      {"a": "...", "b": "..."}                     -> top-level keys (minus meta keys)
      {"result": {"fields": [...]}}                -> nested result fields
    Always returns a de-duplicated list in encounter order.
    """
    meta_keys = {"output_file", "filename", "path", "files", "artifacts", "notes", "note",
                 "description", "required_fields", "fields", "result", "version", "schema"}
    out = []

    def add(x):
        if isinstance(x, str) and x.strip() and x.strip() not in out:
            out.append(x.strip())

    def walk(obj, depth=0):
        if depth > 3:
            return
        if isinstance(obj, list):
            for it in obj:
                if isinstance(it, str):
                    add(it)
                elif isinstance(it, dict):
                    for k in ("name", "field", "key", "id"):
                        if isinstance(it.get(k), str):
                            add(it[k])
        elif isinstance(obj, dict):
            for key in ("required_fields", "fields", "output_fields", "result_fields"):
                if key in obj and isinstance(obj[key], (list, dict)):
                    walk(obj[key], depth + 1)
                    return
            if "result" in obj and isinstance(obj["result"], (dict, list)):
                walk(obj["result"], depth + 1)
            for k, v in obj.items():
                if k not in meta_keys and not k.startswith("_"):
                    add(k)
                    if isinstance(v, dict) and depth < 2:
                        # nested contract descriptions may themselves list fields
                        for nk in ("required_fields", "fields"):
                            if nk in v and isinstance(v[nk], (list, dict)):
                                walk(v[nk], depth + 1)

    if isinstance(contract, dict):
        for key in ("required_fields", "fields", "output_fields"):
            if key in contract and isinstance(contract[key], (list, dict)):
                walk(contract[key])
                return out
        if "result" in contract and isinstance(contract["result"], (dict, list)):
            walk(contract["result"])
            if out:
                return out
        walk(contract)
    else:
        walk(contract)
    return out


def contract_raw(contract):
    return json.dumps(contract, ensure_ascii=False, sort_keys=True, indent=2)


def read_case(input_dir):
    """Read the first case json from an input directory. Returns (case, used_path)."""
    input_dir = Path(input_dir)
    candidates = [input_dir / "case.json"] + sorted(input_dir.glob("*.json"))
    for c in candidates:
        if c.exists():
            try:
                obj = json.loads(c.read_text(encoding="utf-8"))
            except Exception:
                continue
            if isinstance(obj, (dict, list)):
                return obj, str(c)
    return {}, None


def ensure_dir(path):
    Path(path).mkdir(parents=True, exist_ok=True)
    return Path(path)


def rel_posix(path, base):
    try:
        return os.path.relpath(str(path), str(base)).replace(os.sep, "/")
    except ValueError:
        return str(path)


# ---------------------------------------------------------------- statistics
def mean(xs):
    return sum(xs) / len(xs) if xs else None


def quantile(sorted_xs, q):
    """Linear-interpolation quantile (same convention as numpy's default)."""
    n = len(sorted_xs)
    if n == 0:
        return None
    if n == 1:
        return sorted_xs[0]
    pos = (n - 1) * q
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return sorted_xs[int(pos)]
    return sorted_xs[lo] + (sorted_xs[hi] - sorted_xs[lo]) * (pos - lo)


def sd(xs):
    """Sample standard deviation (n-1)."""
    n = len(xs)
    if n < 2:
        return None
    m = sum(xs) / n
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))


def summarize_numeric(xs):
    xs = sorted(xs)
    n = len(xs)
    if n == 0:
        return {"n": 0}
    return {
        "n": n,
        "mean": mean(xs),
        "sd": sd(xs),
        "min": xs[0],
        "q1": quantile(xs, 0.25),
        "median": quantile(xs, 0.5),
        "q3": quantile(xs, 0.75),
        "max": xs[-1],
    }


# ------------------------------------------------------- distribution tails
def _betacf(a, b, x):
    """Continued fraction for the incomplete beta function (Numerical Recipes)."""
    MAXIT, EPS, FPMIN = 200, 3e-14, 1e-300
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < FPMIN:
        d = FPMIN
    d = 1.0 / d
    h = d
    for m in range(1, MAXIT + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < FPMIN:
            d = FPMIN
        c = 1.0 + aa / c
        if abs(c) < FPMIN:
            c = FPMIN
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < FPMIN:
            d = FPMIN
        c = 1.0 + aa / c
        if abs(c) < FPMIN:
            c = FPMIN
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < EPS:
            break
    return h


def betainc(a, b, x):
    """Regularized incomplete beta I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    lbeta = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
    front = math.exp(lbeta + a * math.log(x) + b * math.log1p(-x))
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


def t_two_sided_p(t, df):
    """Two-sided p value of a Student t statistic."""
    if df <= 0 or t is None or not math.isfinite(t):
        return None
    x = df / (df + t * t)
    try:
        return max(0.0, min(1.0, betainc(df / 2.0, 0.5, x)))
    except Exception:
        return None


def f_survival_p(f, d1, d2):
    """Upper-tail p value of an F statistic."""
    if f is None or d1 <= 0 or d2 <= 0 or not math.isfinite(f) or f < 0:
        return None
    try:
        return max(0.0, min(1.0, betainc(d2 / 2.0, d1 / 2.0, d2 / (d2 + d1 * f))))
    except Exception:
        return None


def _gamma_series(a, x):
    EPS = 3e-14
    ap = a
    s = 1.0 / a
    d = s
    for _ in range(300):
        ap += 1.0
        d *= x / ap
        s += d
        if abs(d) < abs(s) * EPS:
            break
    return s * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_cf(a, x):
    EPS, FPMIN = 3e-14, 1e-300
    b = x + 1.0 - a
    c = 1.0 / FPMIN
    d = 1.0 / b
    h = d
    for i in range(1, 300):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < FPMIN:
            d = FPMIN
        c = b + an / c
        if abs(c) < FPMIN:
            c = FPMIN
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < EPS:
            break
    return h * math.exp(-x + a * math.log(x) - math.lgamma(a))


def gammaincc(a, x):
    """Regularized upper incomplete gamma Q(a, x)."""
    if x < 0 or a <= 0:
        return None
    if x == 0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gamma_series(a, x)
    return _gamma_cf(a, x)


def chi2_survival_p(chi2, df):
    v = gammaincc(df / 2.0, chi2 / 2.0)
    return None if v is None else max(0.0, min(1.0, v))


# ------------------------------------------------------- text / literature helpers
_WORD = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-]+|[\u4e00-\u9fff]")

STOPWORDS = set("""
a an the and or of in on for to with from by as at is are was were be been being this that these those
we our their its it he she they them his her study studies paper article results result method methods
using used use based show shows shown found find between among into over under about than then also
can could may might will would should not no but if when where which who whom whose what how why
""".split())


def norm_ws(s):
    return re.sub(r"\s+", " ", str(s or "")).strip()


def norm_text_lower(s):
    return norm_ws(s).lower()


def norm_title(s):
    s = norm_text_lower(s)
    s = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", s)
    return norm_ws(s)


def norm_doi(s):
    if not s:
        return ""
    s = str(s).strip().lower()
    s = re.sub(r"^https?://(dx\.)?doi\.org/", "", s)
    s = re.sub(r"^doi:\s*", "", s)
    return s.strip().strip(".")


def norm_pmid(s):
    if s is None:
        return ""
    m = re.search(r"\d+", str(s))
    return m.group(0) if m else ""


def norm_arxiv(s):
    if not s:
        return ""
    s = str(s).strip().lower()
    s = re.sub(r"^https?://arxiv\.org/(abs|pdf)/", "", s)
    s = re.sub(r"^arxiv:\s*", "", s)
    s = re.sub(r"v\d+$", "", s)
    return s.strip()


def tokenize(s, keep_stop=False):
    toks = [m.group(0).lower() for m in _WORD.finditer(str(s or ""))]
    if not keep_stop:
        toks = [t for t in toks if t not in STOPWORDS and len(t) > 1]
    return toks


def jaccard(a_tokens, b_tokens):
    a, b = set(a_tokens), set(b_tokens)
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def quote_in_text(quote, text, min_len=8):
    """Verbatim quote check after whitespace/case normalization. Returns (ok, reason)."""
    q = norm_text_lower(quote)
    if len(q) < min_len:
        return False, f"quote shorter than {min_len} characters"
    t = norm_text_lower(text)
    if q in t:
        return True, "exact_substring_after_whitespace_normalization"
    # allow punctuation-insensitive match (e.g. quotes copied without dashes)
    q2 = re.sub(r"[^a-z0-9\u4e00-\u9fff ]+", " ", q)
    q2 = norm_ws(q2)
    t2 = norm_ws(re.sub(r"[^a-z0-9\u4e00-\u9fff ]+", " ", t))
    if q2 and q2 in t2:
        return True, "punctuation_normalized_substring"
    return False, "quote not found in record text"
