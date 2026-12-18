#!/usr/bin/env python3
"""Shared helpers for the academic-writing benchmark & evaluation skill (stdlib only)."""
from __future__ import annotations

import difflib
import hashlib
import json
import re
import unicodedata
from pathlib import Path

DEFAULT_DIMENSIONS = ["task_fulfillment", "source_fidelity", "citation_integrity",
                      "completeness", "structure_editability"]
DIMENSION_LABELS = {
    "task_fulfillment": "任务完成（体裁/受众/格式/字数/指令）",
    "source_fidelity": "事实保真（数字/术语/条件与来源一致，不编造）",
    "citation_integrity": "引用完整（引用/编号/来源锚点对得上）",
    "completeness": "内容完整（必需要点/小节齐全）",
    "structure_editability": "结构与可编辑/可复核（返修只需局部改动）",
}
FAILURE_TYPES = ["none", "prompt_ambiguity", "reference_gap", "anchor_ambiguity",
                 "execution_error", "rater_error", "other"]
FAILURE_LABELS = {
    "none": "无失败",
    "prompt_ambiguity": "题面缺陷（输入/指令/格式/要点不清，评分员无法判定）",
    "reference_gap": "参考答案缺陷（缺少可接受变体/未区分实质错误）",
    "anchor_ambiguity": "评分锚点缺陷（现象不可观察/分档重叠，评分员落点不稳）",
    "execution_error": "执行/写作失败（候选稿确实不满足要求）",
    "rater_error": "评分员错误（看漏/误用锚点）",
    "other": "其他（需说明）",
}
FAILURE_SUGGESTIONS = {
    "prompt_ambiguity": "改题面：补齐输入材料与引用要求、明确体裁/受众/字数/必需要点与完成判定，使两名评分员不商量也能判出同一通过与否。",
    "reference_gap": "补参考答案：加入可接受写法变体并写明不可接受的实质错误，避免把唯一范文当唯一正解。",
    "anchor_ambiguity": "改锚点：把该档写成可观察现象（文本里能看到的事实/引用/小节/局部返修），并更新 anchor_revisions。",
    "execution_error": "候选稿问题：按题面反馈并给出对应锚点与必需要点，保留为失败样本/训练信号。",
    "rater_error": "评分员校准：按锚点复核证据引用，记录分歧原因，不通过改分数掩盖。",
    "other": "人工复核：补充说明后归入题面/参考答案/锚点/执行四类之一。",
}
SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv"}


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_text(t: str) -> str:
    return sha256_bytes(t.encode("utf-8", "replace"))


def read_text(p) -> str:
    b = Path(p).read_bytes()
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return b.decode("utf-8", "replace")


def read_json(p, default=None):
    p = Path(p)
    if not p.exists():
        return default
    return json.loads(p.read_text(encoding="utf-8"))


def write_json(p, obj):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_text(p, t):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(t, encoding="utf-8")


def now():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def rel(p, base):
    try:
        return str(Path(p).resolve().relative_to(Path(base).resolve()))
    except ValueError:
        return str(p)


def die(msg, code=2):
    import sys
    print(f"ERROR: {msg}", file=sys.stderr)
    sys.exit(code)


def list_files(d):
    out = []
    root = Path(d)
    for p in sorted(root.rglob("*")):
        if p.is_file() and not any(part in SKIP_DIRS for part in p.parts):
            out.append(p)
    return out


def norm_ws(s):
    return re.sub(r"\s+", " ", s or "").strip()


def find_quote(haystack, quote):
    if not haystack or not quote:
        return None
    i = haystack.find(quote)
    if i >= 0:
        return (i, i + len(quote))
    h, q = norm_ws(haystack), norm_ws(quote)
    if not q:
        return None
    j = h.find(q)
    return (j, j + len(q)) if j >= 0 else None


def numbers_in(s):
    return set(re.findall(r"(?<![A-Za-z_])[-+]?\d+(?:\.\d+)?", s or ""))


def strip_accents(s):
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def norm_title(s):
    s = strip_accents(s or "").lower()
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


# ------------------------------------------------------------------ source blocks
def paragraphs(text):
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    parts = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    out = []
    for p in parts:
        if len(p) > 2500 and "\n" in p:
            lines = [ln.strip() for ln in p.split("\n") if ln.strip()]
            cur = []
            for ln in lines:
                cur.append(ln)
                if sum(len(x) for x in cur) > 700:
                    out.append(" ".join(cur)); cur = []
            if cur:
                out.append(" ".join(cur))
        else:
            out.append(re.sub(r"\s*\n\s*", " ", p))
    return out


def source_blocks_from_text(text, relpath, start=1):
    blocks = []
    for i, p in enumerate(paragraphs(text)):
        blocks.append({"source_id": f"S{start + i:04d}", "locator": f"SRC:{relpath}#S{start + i:04d}",
                       "file": relpath, "text": p, "sha256": sha256_text(p)})
    return blocks


def html_to_text(s):
    s = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", s)
    s = re.sub(r"(?i)</(p|div|h[1-6]|li|tr|section|article|blockquote|table|figcaption)>", "\n\n", s)
    s = re.sub(r"(?i)<br\s*/?>", "\n", s)
    s = re.sub(r"<[^>]+>", " ", s)
    from html import unescape
    s = unescape(s)
    s = re.sub(r"[ \t]+", " ", s)
    return re.sub(r"\n\s*\n+", "\n\n", s).strip()


# ------------------------------------------------------------------ submissions
def submission_blocks(text):
    blocks = []
    for i, p in enumerate(paragraphs(text)):
        blocks.append({"block_id": f"P{i + 1:03d}", "locator": f"P{i + 1:03d}", "text": p})
    if not blocks and text.strip():
        blocks = [{"block_id": "P001", "locator": "P001", "text": text.strip()}]
    return blocks


def submission_index(submissions):
    idx = {}
    for s in submissions:
        idx[s["submission_id"]] = s
    return idx


def resolve_sub_evidence(sub, locator, quote):
    """Return (ok, message). locator = SUB:<sid> or SUB:<sid>#P###."""
    if not isinstance(locator, str) or not locator.startswith("SUB:"):
        return False, "evidence locator must start with SUB:<submission_id>"
    rest = locator[4:]
    block_id = None
    if "#" in rest:
        sid, block_id = rest.split("#", 1)
    else:
        sid = rest
    if sid != sub["submission_id"]:
        return False, f"evidence locator submission {sid!r} != rated submission {sub['submission_id']!r}"
    if not isinstance(quote, str) or len(quote.strip()) < 8:
        return False, "evidence quote must be an exact quotation of >=8 characters"
    if block_id:
        bl = next((b for b in submission_blocks(sub["text"]) if b["block_id"] == block_id), None)
        if not bl:
            return False, f"evidence block {block_id} not found in submission {sid}"
        if not find_quote(bl["text"], quote):
            return False, f"quote not found verbatim in SUB:{sid}#{block_id}"
        return True, "ok"
    if not find_quote(sub["text"], quote):
        return False, f"quote not found verbatim in submission {sid}"
    return True, "ok"


def submission_locator_for_quote(sub, quote):
    for b in submission_blocks(sub["text"]):
        if find_quote(b["text"], quote):
            return f"SUB:{sub['submission_id']}#{b['block_id']}"
    return f"SUB:{sub['submission_id']}"


# ------------------------------------------------------------------ agreement / scoring
def rating_key(r):
    return (r["submission_id"], r["item_id"], r["dimension"])


def index_ratings(ratings):
    out = {}
    for r in ratings:
        k = rating_key(r)
        if k in out:
            raise ValueError(f"duplicate rating key {k}")
        out[k] = r
    return out


def agreement_stats(ratings_a, ratings_b, min_level, max_level):
    ia, ib = index_ratings(ratings_a), index_ratings(ratings_b)
    if set(ia) != set(ib):
        missing_b = sorted(set(ia) - set(ib))
        missing_a = sorted(set(ib) - set(ia))
        raise ValueError(f"rater A/B key sets differ; only in A: {missing_b[:5]}, only in B: {missing_a[:5]}")
    dims = {}
    all_pairs = []
    k = max_level - min_level
    for key in sorted(ia):
        a = int(ia[key]["level"]); b = int(ib[key]["level"])
        dim = key[2]
        dims.setdefault(dim, []).append((a, b))
        all_pairs.append((key, a, b))

    def stats(pairs):
        n = len(pairs)
        if n == 0:
            return {"n": 0}
        diffs = [abs(a - b) for a, b in pairs]
        exact = sum(1 for d in diffs if d == 0) / n
        adjacent = sum(1 for d in diffs if d <= 1) / n
        O = [[0] * (k + 1) for _ in range(k + 1)]
        for a, b in pairs:
            O[a - min_level][b - min_level] += 1
        w = lambda i, j: ((i - j) ** 2) / (k ** 2) if k > 0 else 0.0
        po = sum(w(i, j) * O[i][j] for i in range(k + 1) for j in range(k + 1)) / n
        ma = [sum(O[i]) for i in range(k + 1)]
        mb = [sum(O[j][i] for j in range(k + 1)) for i in range(k + 1)]
        pe = sum(w(i, j) * ma[i] * mb[j] for i in range(k + 1) for j in range(k + 1)) / (n * n)
        kappa = round(1 - po / pe, 4) if pe > 0 else None
        return {"n": n, "exact_agreement": round(exact, 4), "adjacent_agreement": round(adjacent, 4),
                "mean_abs_diff": round(sum(diffs) / n, 4), "max_abs_diff": max(diffs),
                "quadratic_weighted_kappa": kappa,
                "kappa_note": "" if kappa is not None else "undefined (no variance / expected disagreement zero)"}

    out = {"n_pairs": len(all_pairs), "scale": {"min": min_level, "max": max_level},
           "dimensions": {d: stats(v) for d, v in dims.items()},
           "overall": stats([(a, b) for _, a, b in all_pairs])}
    majors, minors, agree = [], [], 0
    for key, a, b in all_pairs:
        rec = {"submission_id": key[0], "item_id": key[1], "dimension": key[2], "rater_a": a, "rater_b": b,
               "diff": abs(a - b)}
        if abs(a - b) >= 2:
            majors.append(rec)
        elif abs(a - b) == 1:
            minors.append(rec)
        else:
            agree += 1
    out["major_disagreements"] = majors
    out["minor_disagreements"] = minors
    out["exact_count"] = agree
    return out


def final_levels(ratings_a, ratings_b, adjudication, min_level, max_level):
    """Return (final_ratings, adjudication_report, missing_major)."""
    ia, ib = index_ratings(ratings_a), index_ratings(ratings_b)
    adj = {}
    for p in (adjudication or {}).get("pairs", []) or []:
        key = (p.get("submission_id"), p.get("item_id"), p.get("dimension"))
        adj[key] = p
    missing, finals, resolved = [], [], []
    for key in sorted(ia):
        a, b = int(ia[key]["level"]), int(ib[key]["level"])
        if key in adj:
            p = adj[key]
            fl = int(p.get("resolution", {}).get("final_level"))
            if not (min_level <= fl <= max_level):
                raise ValueError(f"adjudicated final_level {fl} out of scale for {key}")
            finals.append({"submission_id": key[0], "item_id": key[1], "dimension": key[2],
                           "level": fl, "rater_a": a, "rater_b": b, "method": "adjudicated",
                           "rationale": p.get("resolution", {}).get("rationale", ""),
                           "evidence": p.get("resolution", {}).get("evidence", []),
                           "cause": p.get("cause", "other")})
            resolved.append({"submission_id": key[0], "item_id": key[1], "dimension": key[2],
                             "rater_a": a, "rater_b": b, "final_level": fl,
                             "cause": p.get("cause", "other"),
                             "rationale": p.get("resolution", {}).get("rationale", "")})
        elif abs(a - b) >= 2:
            missing.append({"submission_id": key[0], "item_id": key[1], "dimension": key[2],
                            "rater_a": a, "rater_b": b, "diff": abs(a - b)})
            finals.append({"submission_id": key[0], "item_id": key[1], "dimension": key[2],
                           "level": None, "rater_a": a, "rater_b": b, "method": "unresolved"})
        else:
            # minor disagreement: mean rounded half up; exact agreement keeps the value
            level = (a + b + 1) // 2
            finals.append({"submission_id": key[0], "item_id": key[1], "dimension": key[2],
                           "level": level, "rater_a": a, "rater_b": b,
                           "method": "mean_rounded" if a != b else "exact_agreement"})
    return finals, resolved, missing


def compute_scores(finals, submissions, items, config):
    """Deterministic item/submission scores in percent of the maximum."""
    min_l = config["score_scale"]["min"]
    max_l = config["score_scale"]["max"]
    dims = config["dimensions"]
    weights = config.get("weights") or {d: 1.0 for d in dims}
    wsum = sum(float(weights.get(d, 1.0)) for d in dims)
    max_sum = (max_l - min_l) * wsum
    by_key = {(f["submission_id"], f["item_id"], f["dimension"]): f for f in finals}
    sub_ids = [s["submission_id"] for s in submissions]
    item_ids = [it["item_id"] for it in items]
    item_scores = []
    for it in items:
        item_id = it["item_id"]
        rows = []
        for s in submissions:
            if s.get("item_id") != item_id:
                continue
            sid = s["submission_id"]
            levels, raw = {}, 0.0
            for d in dims:
                f = by_key.get((sid, item_id, d))
                lv = (f or {}).get("level")
                levels[d] = lv
                if lv is not None:
                    raw += float(weights.get(d, 1.0)) * (lv - min_l)
            pct = round(raw / max_sum * 100, 2) if max_sum else 0.0
            rows.append({"submission_id": sid, "levels": levels, "raw_sum": round(raw, 3),
                         "max_sum": round(max_sum, 3), "score_percent": pct,
                         "complete": all(v is not None for v in levels.values())})
        vals = [r["score_percent"] for r in rows if r["complete"]]
        item_scores.append({"item_id": item_id, "type": it.get("type"), "difficulty": it.get("difficulty"),
                            "submissions": rows,
                            "mean_score_percent": round(sum(vals) / len(vals), 2) if vals else None,
                            "min_score_percent": min(vals) if vals else None,
                            "max_score_percent": max(vals) if vals else None})
    overall = []
    for s in submissions:
        vals = [row["score_percent"] for it in item_scores for row in it["submissions"]
                if row["submission_id"] == s["submission_id"] and row["complete"]]
        overall.append({"submission_id": s["submission_id"],
                        "source": s.get("source", "provided"),
                        "mean_score_percent": round(sum(vals) / len(vals), 2) if vals else None,
                        "n_items": len(vals)})
    per_dim = {}
    for d in dims:
        vals = [float(f["level"]) for f in finals if f["dimension"] == d and f["level"] is not None]
        per_dim[d] = {"mean_level": round(sum(vals) / len(vals), 3) if vals else None,
                      "n": len(vals), "label": DIMENSION_LABELS.get(d, d)}
    return {"item_scores": item_scores, "submission_overall": overall, "per_dimension": per_dim,
            "scale": config["score_scale"], "dimensions": dims, "weights": weights,
            "formula": "score_percent = sum_d weight_d * (level_d - min) / (sum_d weight_d * (max - min)) * 100"}


# ------------------------------------------------------------------ PDF/DOCX fallback
def _pdf_unescape(s):
    s = re.sub(r"\\([nrtbf()\\])", lambda m: {"n": "\n", "r": "\r", "t": "\t", "b": "", "f": "",
                                                   "(": "(", ")": ")", "\\": "\\"}.get(m.group(1), m.group(1)), s)
    s = re.sub(r"\\([0-7]{1,3})", lambda m: chr(int(m.group(1), 8)), s)
    return s


def extract_pdf_text(path):
    """Small stdlib fallback: inflate FlateDecode streams and pull Tj/TJ literals."""
    import zlib
    try:
        raw = Path(path).read_bytes()
    except OSError:
        return None
    chunks = []
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", raw, re.S):
        data = m.group(1)
        try:
            data = zlib.decompress(data)
        except Exception:
            pass
        text = data.decode("latin-1", "ignore")
        for tm in re.finditer(r"\((?:\\.|[^\\()])*\)\s*Tj|\[(.*?)\]\s*TJ", text, re.S):
            if tm.group(1) is not None:
                parts = re.findall(r"\((?:\\.|[^\\()])*\)", tm.group(1))
                chunks.append("".join(_pdf_unescape(x[1:-1]) for x in parts))
            else:
                lit = re.match(r"\((.*)\)\s*Tj", tm.group(0), re.S)
                if lit:
                    chunks.append(_pdf_unescape(lit.group(1)))
            chunks.append("\n")
    out = "".join(chunks)
    out = re.sub(r"[ \t]+", " ", out)
    out = re.sub(r"\n{3,}", "\n\n", out)
    return out.strip() if len(out.strip()) >= 40 else None


def extract_docx_text(path):
    """Read word/document.xml with stdlib zipfile; headings -> markdown, tables -> pipes."""
    import zipfile
    import xml.etree.ElementTree as ET
    try:
        with zipfile.ZipFile(path) as z:
            xml = z.read("word/document.xml").decode("utf-8", "ignore")
        root = ET.fromstring(xml)
    except Exception:
        return None
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    out = []

    def para_text(el):
        return "".join(t.text or "" for t in el.iter(ns + "t")).strip()

    body = root.find(ns + "body")
    if body is None:
        return None
    for el in list(body):
        if el.tag == ns + "p":
            style = ""
            pPr = el.find(ns + "pPr")
            if pPr is not None:
                ps = pPr.find(ns + "pStyle")
                if ps is not None:
                    style = ps.get(ns + "val", "")
            txt = para_text(el)
            if not txt:
                continue
            m = re.match(r"Heading\s*(\d)", style or "", re.I) or re.match(r"heading\s*(\d)", style or "")
            if m:
                out.append("#" * int(m.group(1)) + " " + txt)
            elif style.lower() == "title":
                out.append("# " + txt)
            else:
                out.append(txt)
        elif el.tag == ns + "tbl":
            rows = []
            for tr in el.findall(ns + "tr"):
                cells = [para_text(tc).replace("|", "\\|") for tc in tr.findall(ns + "tc")]
                rows.append("| " + " | ".join(cells) + " |")
            if rows:
                out.append("\n".join(rows))
    return "\n\n".join(out).strip()
