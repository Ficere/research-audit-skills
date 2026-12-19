#!/usr/bin/env python3
"""Cross-file semantic-ish search with hard filters, section/page locators and evidence back-links.

Reads  : <work>/library/documents.json, blocks.jsonl, versions.json, questions.json, case_notes.json,
         optional <work>/query_plan.json  (agent-written concepts / synonyms / filters / candidate blocks)
Writes : <work>/search_results.json  (+ appends <work>/operations.jsonl)

The query plan format (all keys optional except question ids/text):
{
  "questions": [
    {"id": "Q1", "question": "...",
     "concepts": [{"name": "buffer recipe", "variants": ["buffer recipe", "缓冲液配方", "recipe", "composition"]}],
     "filters": {"project": "PRJ-A", "year": 2023, "file_type": "pdf", "version": "latest"},
     "required_aspects": ["buffer components", "pH"],
     "must_include_all": ["Tris"],
     "candidate_blocks": ["D003:b0007"],
     "notes": "..."}
  ]
}

Rules enforced here:
  * filters are hard constraints; a document missing the field is excluded (field_missing), never assumed to match
  * copies / old versions remain searchable but are marked independent=false and share evidence_group=work_id
  * identical blocks across versions are collapsed (canonical first), other copies go to `also_in`
  * when nothing satisfies the filters, we return status=not_found + filter blockers, plus an explicitly
    flagged `relaxation_preview` that is NOT an answer
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from skilllib import (append_op, find_quote_span, first_sentence, norm_key, norm_text, read_json, read_jsonl,
                      split_sentences, term_tokens, tokens, truncate, utcnow, write_json)  # noqa: E402

FILTER_ALIASES = {
    "project_id": "project", "projectid": "project", "program": "project", "study": "project",
    "type": "doc_type", "file_type": "file_type", "ext": "file_type", "format": "file_type", "extension": "file_type",
    "edition": "version", "revision": "version", "rev": "version", "ver": "version", "ver": "version",
    "access": "permission", "visibility": "permission", "acl": "permission",
    "batch_id": "batch", "run": "batch", "experiment": "batch",
    "author": "authors", "file": "path", "filename": "path", "name": "path", "file_name": "path",
    "date": "year", "publication_year": "year", "pub_year": "year", "published": "year",
    "tag": "tags", "keyword": "tags", "keywords": "tags",
    "lang": "language", "category": "doc_type",
}


def norm_filter_key(k):
    k = str(k).strip().lower().replace("-", "_").replace(" ", "_")
    return FILTER_ALIASES.get(k, k)


def norm_value(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    s = norm_text(str(v)).lower()
    return s


def norm_version(v):
    for s in (v, norm_value(v)):
        m = re.match(r"^v?\.?\s*(\d+(?:\.\d+)?)$", str(s).strip().lower())
        if m:
            return m.group(1)
    return norm_value(v)


def doc_view(doc, membership, work):
    meta = dict(doc.get("metadata") or {})
    view = dict(meta)
    view["doc_id"] = doc["doc_id"]
    view["path"] = doc["path"]
    view["title"] = doc.get("title") or meta.get("title") or Path(doc["path"]).stem
    view["file_type"] = (doc.get("ext") or Path(doc["path"]).suffix).lstrip(".").lower()
    view["ext"] = view["file_type"]
    view["type"] = doc.get("type")
    view["doc_type"] = meta.get("doc_type") or view["type"]
    view["year"] = meta.get("year")
    view["project"] = meta.get("project")
    view["batch"] = meta.get("batch")
    view["tags"] = meta.get("tags") if isinstance(meta.get("tags"), list) else (
        [x.strip() for x in str(meta.get("tags") or "").split(",") if x.strip()] if meta.get("tags") else [])
    view["authors"] = meta.get("authors") if isinstance(meta.get("authors"), list) else (
        [str(meta.get("authors"))] if meta.get("authors") else [])
    view["version"] = (membership or {}).get("version") or meta.get("version")
    view["permission"] = meta.get("permission") or meta.get("access") or ""
    view["status"] = doc.get("status")
    view["readable"] = bool(doc.get("readable"))
    view["work_id"] = (work or {}).get("work_id")
    view["canonical_doc_id"] = (work or {}).get("canonical_doc_id")
    view["role"] = (membership or {}).get("role")
    view["independent"] = bool((membership or {}).get("independent"))
    view["sha256"] = doc.get("sha256")
    view["_membership"] = membership or {}
    return view


def value_matches(view, key, required):
    """Return (ok, reason, actual). Strict: missing field -> field_missing."""
    reqs = required if isinstance(required, list) else [required]
    reqs = [r for r in reqs if r not in (None, "", [], {})]
    if not reqs:
        return True, "", None
    actual = view.get(key)
    # special "readable"/"unrestricted" semantics
    if key == "permission":
        return permission_matches(view, reqs)
    if key == "file_type":
        return any(fnmatch.fnmatch(norm_value(view.get("file_type") or ""), norm_value(r)) for r in reqs), "", actual
    if key == "doc_type":
        act = norm_value(view.get("doc_type") or "")
        if not act:
            return False, "field_missing", None
        return any(fnmatch.fnmatch(act, norm_value(r)) for r in reqs), "", actual
    if key == "version":
        return version_matches(view, reqs)
    if key == "tags":
        tags = [norm_value(t) for t in (view.get("tags") or [])]
        if not tags:
            return False, "field_missing", actual
        # list required = all must be present; single string may use wildcard
        return all(any(fnmatch.fnmatch(t, norm_value(r)) for t in tags) for r in reqs), "", actual
    if key == "authors":
        auths = [norm_value(a) for a in (view.get("authors") or [])]
        if not auths:
            return False, "field_missing", actual
        return any(any(norm_value(r) in a for a in auths) for r in reqs), "", actual
    if key == "year":
        if actual in (None, ""):
            return False, "field_missing", None
        try:
            ay = int(str(actual)[:4])
        except Exception:
            ay = norm_value(actual)
        for r in reqs:
            if isinstance(r, str) and re.match(r"^(19|20)\d{2}$", r.strip()):
                if ay == int(r.strip()):
                    return True, "", actual
            elif isinstance(r, str) and ("-" in r or ".." in r) and len(r) <= 11:
                try:
                    a, b = re.split(r"\.\.|-", r)[:2]
                    if int(a) <= int(ay) <= int(b):
                        return True, "", actual
                except Exception:
                    pass
            else:
                try:
                    if ay == int(r):
                        return True, "", actual
                except Exception:
                    pass
        return False, "value_mismatch", actual
    if actual in (None, "", [], {}):
        return False, "field_missing", None
    if key == "path":
        p = str(view.get("path") or "").lower()
        return any(fnmatch.fnmatch(p, norm_value(r).lower()) or norm_value(r).lower() in p for r in reqs), "", actual
    if isinstance(actual, list):
        acts = [norm_value(x) for x in actual]
        return any(any(fnmatch.fnmatch(a, norm_value(r)) or norm_value(r) == a for a in acts) for r in reqs), "", actual
    act = norm_value(actual)
    for r in reqs:
        rv = norm_value(r)
        if rv.startswith("~") or "*" in rv or "?" in rv:
            if fnmatch.fnmatch(act, rv):
                return True, "", actual
        elif rv == act or rv in act.split("|"):
            return True, "", actual
    return False, "value_mismatch", actual


def permission_matches(view, reqs):
    actual = view.get("permission")
    readable = view.get("readable")
    out = []
    for r in reqs:
        rv = norm_value(r)
        if rv in ("readable", "accessible", "可读", "可访问", "public", "open"):
            if not readable:
                return False, "permission_denied", actual
            if norm_value(actual) in ("restricted", "private", "denied", "no_access", "confidential", "受限", "私有"):
                return False, "permission_denied", actual
            out.append(True)
        elif rv in ("restricted", "private", "confidential", "limited", "受限", "私有", "内部"):
            if norm_value(actual) in ("restricted", "private", "confidential", "limited", "受限", "私有", "内部"):
                out.append(True)
            elif actual in (None, ""):
                return False, "field_missing", None
            else:
                return False, "value_mismatch", actual
        elif rv in ("any", "all", "*"):
            out.append(True)
        else:
            if actual in (None, ""):
                return False, "field_missing", None
            out.append(norm_value(actual) == rv)
    return any(out), "", actual


def version_matches(view, reqs):
    mem = view.get("_membership") or {}
    work_id = view.get("work_id")
    version = view.get("version")
    is_canonical = view.get("doc_id") == view.get("canonical_doc_id")
    for r in reqs:
        rv = norm_value(r)
        if rv in ("latest", "current", "newest", "最新", "最新版", "最新版本"):
            if is_canonical:
                return True, "", version
            continue
        if rv in ("old", "previous", "older", "prior", "旧版", "旧版本", "上一版"):
            if not is_canonical and mem.get("role") in ("version", "alias", "duplicate"):
                return True, "", version
            continue
        if rv in ("any", "all", "*"):
            return True, "", version
        if version in (None, ""):
            return False, "field_missing", None
        if norm_version(version) == norm_version(r):
            return True, "", version
        if fnmatch.fnmatch(norm_value(version), rv):
            return True, "", version
    return False, "value_mismatch", version


def apply_filters(views, filters):
    """Return (passed_views, audit). audit documents every exclusion."""
    filters = {norm_filter_key(k): v for k, v in (filters or {}).items() if v not in (None, "", [], {})}
    passed, excluded = [], []
    by_reason = {}
    for v in views:
        fails = []
        for key, req in filters.items():
            ok, reason, actual = value_matches(v, key, req)
            if not ok:
                fails.append({"filter": key, "required": req, "doc_value": actual, "reason": reason})
        if fails:
            excluded.append({"doc_id": v["doc_id"], "path": v["path"], "fails": fails})
            for f in fails:
                by_reason[f["filter"] + ":" + f["reason"]] = by_reason.get(f["filter"] + ":" + f["reason"], 0) + 1
        else:
            passed.append(v)
    audit = {"filters": filters, "total_docs": len(views), "passed": len(passed),
             "excluded_count": len(excluded), "excluded": excluded, "excluded_by_reason": by_reason}
    return passed, audit


# --------------------------------------------------------------------------- #
# query plan + concepts
# --------------------------------------------------------------------------- #


def load_plan(work, questions):
    plan = read_json(Path(work) / "query_plan.json", None)
    plan_qs = []
    if isinstance(plan, list):
        plan_qs = plan
    elif isinstance(plan, dict):
        for k in ("questions", "queries", "tasks", "unknowns", "plan"):
            if isinstance(plan.get(k), list):
                plan_qs = plan.get(k)
                break
    by_id = {q["id"]: q for q in plan_qs if isinstance(q, dict) and q.get("id")}
    merged = []
    seen = set()
    for q in questions:
        qq = dict(q)
        pq = by_id.get(q["id"])
        if pq:
            qq = merge_question(qq, pq)
        merged.append(qq)
        seen.add(qq["id"])
    seq = 0
    for pq in plan_qs:
        if not isinstance(pq, dict):
            continue
        seq += 1
        qid = str(pq.get("id") or pq.get("qid") or "P%d" % seq)
        ptext = str(pq.get("question") or pq.get("text") or pq.get("query") or "").strip()
        if qid in seen:
            continue
        # same question text under a different id -> merge into the existing case question
        match = next((i for i, q in enumerate(merged) if ptext and norm_key(q.get("question") or "") == norm_key(ptext)), None)
        if match is not None:
            merged[match] = merge_question(merged[match], pq)
            continue
        merged.append(merge_question({"id": qid, "question": "", "filters": {}, "required_aspects": []}, pq))
        seen.add(qid)
    # ensure unique ids
    used = set()
    for q in merged:
        base = q["id"]
        k = 1
        while q["id"] in used:
            q["id"] = "%s-%d" % (base, k)
            k += 1
        used.add(q["id"])
    return merged, plan is not None


def merge_question(base, pq):
    q = dict(base)
    for k in ("question", "text", "query"):
        if isinstance(pq.get(k), str) and pq.get(k).strip():
            q["question"] = pq[k].strip()
            break
    if isinstance(pq.get("filters"), dict):
        f = dict(q.get("filters") or {})
        f.update(pq["filters"])
        q["filters"] = f
    if isinstance(pq.get("required_aspects"), list):
        q["required_aspects"] = [str(x) for x in pq["required_aspects"]]
    for k in ("concepts", "must_include_all", "must_include_any", "candidate_blocks", "candidate_docs", "notes",
              "exact_phrase", "expected_output"):
        if k in pq:
            q[k] = pq[k]
    if "keywords" in pq and "concepts" not in pq and isinstance(pq["keywords"], (list, str)):
        q["concepts"] = pq["keywords"]
    return q


def build_concepts(q):
    raw = q.get("concepts")
    concepts = []
    if isinstance(raw, dict):
        raw = [{"name": k, "variants": v if isinstance(v, list) else [v]} for k, v in raw.items()]
    elif isinstance(raw, str):
        raw = [{"name": raw, "variants": [raw]}]
    if isinstance(raw, list):
        for it in raw:
            if isinstance(it, str):
                name = it.strip()
                variants = [it.strip()]
            elif isinstance(it, dict):
                name = str(it.get("name") or it.get("concept") or it.get("term") or "").strip()
                variants = it.get("variants") or it.get("synonyms") or it.get("terms") or it.get("aliases") or []
                if isinstance(variants, str):
                    variants = [variants]
                variants = [str(x).strip() for x in variants if str(x).strip()]
                if name and name not in variants:
                    variants.insert(0, name)
            else:
                continue
            if name or variants:
                concepts.append({"name": name or variants[0], "variants": variants or [name]})
    if not concepts:
        text = q.get("question") or ""
        toks = []
        for t in tokens(text):
            if t.startswith("phrase:"):
                continue
            if t not in toks:
                toks.append(t)
        # prefer longer words, then CJK bigrams
        toks = sorted(toks, key=lambda x: (-len(x), x))[:10]
        concepts = [{"name": t, "variants": [t]} for t in toks]
    # expand each concept: tokens + phrases
    out = []
    for c in concepts:
        phrases = []
        toks = set()
        for v in c["variants"]:
            nv = norm_key(v)
            if nv and len(nv) >= 2:
                phrases.append(nv)
            for t in term_tokens(v):
                if t.startswith("phrase:"):
                    p = t[len("phrase:"):]
                    if p and p not in phrases:
                        phrases.append(p)
                else:
                    toks.add(t)
        out.append({"name": c["name"], "variants": c["variants"], "phrases": phrases, "tokens": sorted(toks)})
    return out


def concept_match(con, ntext, nsec, ntitle, block_toks):
    hits = []
    for v in con["variants"]:
        nv = norm_key(v)
        if nv and (nv in ntext or nv in nsec or nv in ntitle):
            hits.append(v)
            continue
        tt = [t for t in term_tokens(v) if not t.startswith("phrase:")]
        if tt and any(t in block_toks for t in tt):
            hits.append(v)
    matched = bool(hits)
    # stronger if phrase hit in the block text itself
    strong = any(norm_key(v) in ntext for v in con["variants"] if norm_key(v))
    return matched, strong, hits[:4]


def build_index(blocks, views_by_doc):
    index = []
    df = {}
    lens = []
    for b in blocks:
        v = views_by_doc.get(b["doc_id"])
        if not v:
            continue
        text = b.get("text") or ""
        ntext = norm_key(text)
        nsec = norm_key(b.get("section") or "")
        ntitle = norm_key(v.get("title") or "")
        toks = tokens(text)
        tf = {}
        for t in toks:
            tf[t] = tf.get(t, 0) + 1
        for t in set(tf):
            df[t] = df.get(t, 0) + 1
        lens.append(max(1, len(toks)))
        index.append({"block": b, "view": v, "ntext": ntext, "nsec": nsec, "ntitle": ntitle,
                      "toks": set(tf), "tf": tf, "len": max(1, len(toks))})
    avgdl = (sum(lens) / len(lens)) if lens else 1.0
    return index, df, avgdl, len(index)


def search_blocks(q, index, df, avgdl, N, top_k=8, max_per_doc=3, max_per_work=4):
    concepts = build_concepts(q)
    must_all = [norm_key(x) for x in (q.get("must_include_all") or []) if str(x).strip()]
    must_any = [norm_key(x) for x in (q.get("must_include_any") or []) if str(x).strip()]
    cand_blocks = set(q.get("candidate_blocks") or [])
    cand_docs = set(q.get("candidate_docs") or [])
    k1, b = 1.5, 0.75
    scored = []
    for item in index:
        b_ = item["block"]
        ntext, nsec, ntitle = item["ntext"], item["nsec"], item["ntitle"]
        if b_.get("kind") == "heading" and b_["block_id"] not in cand_blocks and b_["doc_id"] not in cand_docs:
            continue  # headings are locators, not evidence paragraphs
        if must_all and not all(x in ntext or x in nsec or x in ntitle for x in must_all):
            continue
        if must_any and not any(x in ntext or x in nsec or x in ntitle for x in must_any):
            continue
        q_tokens = set()
        for c in concepts:
            q_tokens.update(c["tokens"])
        bm25 = 0.0
        for t in q_tokens:
            tf = item["tf"].get(t, 0)
            if not tf:
                continue
            idf = math.log(1 + (N - df.get(t, 0) + 0.5) / (df.get(t, 0) + 0.5))
            bm25 += idf * (tf * (k1 + 1)) / (tf + k1 * (1 - b + b * item["len"] / max(1.0, avgdl)))
        matched, strong, hit_variants = [], [], []
        for c in concepts:
            m, s, hv = concept_match(c, ntext, nsec, ntitle, item["toks"])
            if m:
                matched.append(c["name"])
            if s:
                strong.append(c["name"])
            hit_variants.extend(hv)
        coverage = (len(matched) / len(concepts)) if concepts else 0.0
        phrase_bonus = 0.0
        for c in concepts:
            for ph in c["phrases"]:
                if ph and ph in ntext:
                    phrase_bonus += 1.0
                    break
            if c["name"] in matched and any(ph and ph in nsec for ph in c["phrases"]):
                phrase_bonus += 0.4
            if c["name"] in matched and any(ph and ph in ntitle for ph in c["phrases"]):
                phrase_bonus += 0.3
        cand = b_["block_id"] in cand_blocks or b_["doc_id"] in cand_docs
        score = bm25 + 3.0 * coverage + 1.2 * phrase_bonus + (2.0 if cand else 0.0)
        # include if there is real signal
        if not cand and not (coverage >= 0.34 or phrase_bonus > 0 or bm25 >= 2.0):
            continue
        scored.append({"item": item, "bm25": round(bm25, 3), "coverage": round(coverage, 3),
                       "phrase_bonus": round(phrase_bonus, 3), "candidate": cand,
                       "matched_concepts": matched, "strong_concepts": strong,
                       "matched_variants": sorted(set(hit_variants))[:6], "score": round(score, 3)})
    scored.sort(key=lambda s: (-s["score"], -s["item"]["view"]["independent"], s["item"]["block"]["block_id"]))
    # collapse identical blocks within the same work; prefer canonical then higher score
    groups = {}
    for s in scored:
        v = s["item"]["view"]
        key = (v["work_id"] or v["doc_id"], s["item"]["ntext"][:400])
        groups.setdefault(key, []).append(s)
    chosen = []
    for key, items in groups.items():
        items.sort(key=lambda s: (-s["score"], -(s["item"]["block"]["doc_id"] == s["item"]["view"]["canonical_doc_id"]),
                                  -s["item"]["view"]["independent"]))
        primary = items[0]
        primary["also_in"] = [{"doc_id": o["item"]["block"]["doc_id"], "path": o["item"]["view"]["path"],
                               "role": o["item"]["view"].get("role"), "version": o["item"]["view"].get("version"),
                               "independent": o["item"]["view"]["independent"]}
                              for o in items[1:]]
        chosen.append(primary)
    chosen.sort(key=lambda s: (-s["score"], -s["item"]["view"]["independent"], s["item"]["block"]["block_id"]))
    # enforce per-doc / per-work limits
    picked, seen_doc, seen_work = [], {}, {}
    for s in chosen:
        v = s["item"]["view"]
        if seen_doc.get(v["doc_id"], 0) >= max_per_doc:
            continue
        wid = v["work_id"] or v["doc_id"]
        if seen_work.get(wid, 0) >= max_per_work:
            continue
        picked.append(s)
        seen_doc[v["doc_id"]] = seen_doc.get(v["doc_id"], 0) + 1
        seen_work[wid] = seen_work.get(wid, 0) + 1
        if len(picked) >= top_k:
            break
    return picked, concepts, {"candidate_blocks": len(cand_blocks), "candidate_docs": len(cand_docs),
                              "must_include_all": must_all, "must_include_any": must_any}


def choose_quote(block, q, concepts):
    """Pick the most query-relevant verbatim span (<= ~420 chars) from a block."""
    text = block.get("text") or ""
    q_toks = set(tokens(q.get("question") or ""))
    for c in concepts:
        for v in c.get("variants") or []:
            q_toks.update(tokens(v))
    if len(text) <= 480:
        return text, "block_full"
    sents = split_sentences(text)
    if len(sents) <= 1:
        return truncate(text, 420), "truncated"
    scored = []
    for i, s in enumerate(sents):
        st = set(tokens(s))
        sc = len(st & q_toks) / max(1.0, len(st) ** 0.5)
        phrase = sum(1 for c in concepts for v in c.get("variants") or [] if norm_key(v) and norm_key(v) in norm_key(s))
        scored.append((sc + phrase, i))
    scored.sort(reverse=True)
    idx = scored[0][1]
    pick = [sents[idx]]
    total = len(sents[idx])
    lo, hi = idx - 1, idx + 1
    while total <= 420:
        added = False
        if hi < len(sents) and total + len(sents[hi]) + 1 <= 420:
            pick.append(sents[hi]); total += len(sents[hi]) + 1; hi += 1; added = True
        if lo >= 0 and total + len(sents[lo]) + 1 <= 420:
            pick.insert(0, sents[lo]); total += len(sents[lo]) + 1; lo -= 1; added = True
        if not added:
            break
    quote = " ".join(pick)
    if norm_text(quote) not in norm_text(text):
        # fall back to verbatim block prefix
        quote = text[:420]
    return quote, "sentences"


def make_hit(idx, s, q, concepts):
    b = s["item"]["block"]
    v = s["item"]["view"]
    quote, qmethod = choose_quote(b, q, concepts)
    span = find_quote_span(b.get("text") or "", quote)
    qs, qe = (span if span else (0, min(len(b.get("text") or ""), len(quote))))
    text = b.get("text") or ""
    hit = {
        "hit_id": "%s-H%d" % (q["id"], idx),
        "rank": idx,
        "doc_id": b["doc_id"], "path": v["path"], "title": v.get("title"),
        "sha256": v.get("sha256"), "ext": v.get("ext"), "file_type": v.get("file_type"),
        "work_id": v.get("work_id"), "version": v.get("version"), "role": v.get("role"),
        "canonical_doc_id": v.get("canonical_doc_id"),
        "independent": bool(v.get("independent")), "evidence_group": v.get("work_id") or v["doc_id"],
        "is_canonical": b["doc_id"] == v.get("canonical_doc_id"),
        "page": b.get("page"), "printed_page": b.get("printed_page"), "section": b.get("section"),
        "block_id": b["block_id"], "block_kind": b.get("kind"),
        "quote": quote, "quote_method": qmethod, "quote_start": qs, "quote_end": qe,
        "first_sentence": first_sentence(b.get("text") or "", 220),
        "context_before": text[max(0, qs - 120):qs].strip(),
        "context_after": text[qe:qe + 120].strip(),
        "score": s["score"], "score_breakdown": {"bm25": s["bm25"], "coverage": s["coverage"],
                                                 "phrase_bonus": s["phrase_bonus"], "candidate": s["candidate"]},
        "concept_matches": s["matched_concepts"], "matched_variants": s["matched_variants"],
        "also_in": s.get("also_in") or [],
        "provenance": {"metadata_provenance": v.get("metadata_provenance"),
                       "extraction_route": (v.get("_doc") or {}).get("extraction_route")},
    }
    return hit


def aspect_coverage(q, hits):
    aspects = q.get("required_aspects") or []
    if not aspects:
        return [], []
    all_text = norm_key(" ".join((h["quote"] + " " + (h["section"] or "") + " " + (h["title"] or "")) for h in hits))
    hit_toks = set(tokens(all_text))
    covered, missing = [], []
    for a in aspects:
        atoks = [t for t in tokens(str(a)) if not t.startswith("phrase:")]
        if not atoks:
            missing.append({"aspect": str(a), "reason": "no_terms"})
            continue
        present = [t for t in set(atoks) if t in hit_toks or t in all_text]
        ratio = len(present) / max(1, len(set(atoks)))
        rec = {"aspect": str(a), "covered_ratio": round(ratio, 2), "matched_terms": present[:8],
               "evidence_hits": [h["hit_id"] for h in hits if any(t in norm_key(h["quote"]) for t in present[:8])][:5]}
        if ratio >= 0.5 or (len(set(atoks)) == 1 and present):
            covered.append(rec)
        else:
            missing.append(rec)
    return covered, missing


def run_question(q, index, df, avgdl, N, views, top_k, allow_relaxed=True):
    views_by_id = {v["doc_id"]: v for v in views}
    passed, audit = apply_filters(views, q.get("filters") or {})
    passed_ids = {v["doc_id"] for v in passed}
    # restrict index to passed docs
    sub_index = [it for it in index if it["block"]["doc_id"] in passed_ids]
    picked, concepts, qmeta = search_blocks(q, sub_index, df, avgdl, max(1, len(sub_index)), top_k=top_k)
    hits = [make_hit(i, s, q, concepts) for i, s in enumerate(picked, start=1)]
    covered, missing = aspect_coverage(q, hits)
    searchable_ids = {it["block"]["doc_id"] for it in sub_index}
    unsearchable = [{"doc_id": v["doc_id"], "path": v["path"], "status": v["status"]}
                    for v in passed if v["doc_id"] not in searchable_ids]
    independent_works = sorted({h["work_id"] for h in hits if h["independent"] and h["work_id"]})
    result = {
        "id": q["id"], "question": q.get("question") or "",
        "filters": audit["filters"], "filter_audit": audit,
        "query": {"concepts": [{"name": c["name"], "variants": c["variants"]} for c in concepts],
                  "must_include_all": qmeta["must_include_all"], "must_include_any": qmeta["must_include_any"],
                  "candidate_blocks": qmeta["candidate_blocks"], "candidate_docs": qmeta["candidate_docs"],
                  "searched_docs": sorted(passed_ids)},
        "hits": hits,
        "coverage": {
            "concepts_total": len(concepts),
            "concepts_matched_in_hits": sorted({m for h in hits for m in h["concept_matches"]}),
            "required_aspects": covered, "missing_aspects": missing,
        },
        "independent_evidence": {"distinct_works": independent_works, "count": len(independent_works),
                                 "documents": sorted({h["doc_id"] for h in hits if h["independent"]})},
        "unsearchable_after_filter": unsearchable,
    }
    if hits:
        result["status"] = "answered" if not missing else "partial"
        result["reason"] = "hits_found" if not missing else "partial_aspect_coverage"
    else:
        if audit["passed"] == 0:
            result["status"] = "not_found"
            result["reason"] = "filters_excluded_all_documents"
            result["filter_blockers"] = audit["excluded_by_reason"]
        elif not sub_index:
            result["status"] = "needs_review"
            result["reason"] = "no_searchable_text_after_filter"
            result["unsearchable_after_filter"] = unsearchable
        else:
            result["status"] = "not_found"
            result["reason"] = "no_block_matched_query"
            if unsearchable:
                result["needs_review_reason"] = "some_filtered_documents_have_no_searchable_text"
                result["status"] = "needs_review"
                result["reason"] = "no_match_but_unsearchable_documents_exist"
    # relaxation preview (never an answer)
    if allow_relaxed and (audit["filters"]) and (not hits or result["status"] != "answered"):
        q2 = dict(q)
        q2["filters"] = {}
        p2, audit2 = apply_filters(views, {})
        sub2 = [it for it in index if it["block"]["doc_id"] in {v["doc_id"] for v in p2}]
        pk2, concepts2, _ = search_blocks(q2, sub2, df, avgdl, max(1, len(sub2)), top_k=3)
        prev = [{"doc_id": s["item"]["view"]["doc_id"], "path": s["item"]["view"]["path"],
                 "quote": choose_quote(s["item"]["block"], q2, concepts2)[0],
                 "violated_filters": [f for ex in audit["excluded"] if ex["doc_id"] == s["item"]["view"]["doc_id"]
                                      for f in ex["fails"]]} for s in pk2]
        if prev:
            result["relaxation_preview"] = {
                "used_as_answer": False,
                "warning": "Filters ignored for diagnosis only. These candidates do NOT satisfy the hard filters and must not be cited as answers.",
                "candidates": prev,
            }
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--top-k", type=int, default=8)
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    work = Path(args.work)
    docs_obj = read_json(work / "library" / "documents.json", {}) or {}
    docs = docs_obj.get("documents") or []
    blocks = read_jsonl(work / "library" / "blocks.jsonl")
    versions = read_json(work / "library" / "versions.json", {}) or {}
    qobj = read_json(work / "questions.json", {}) or {}
    manifest = read_json(work / "input_manifest.json", {}) or {}
    membership = versions.get("doc_membership") or {}
    works_by_id = {w["work_id"]: w for w in versions.get("works") or []}
    views = []
    for d in docs:
        m = membership.get(d["doc_id"]) or {}
        w = works_by_id.get(m.get("work_id") or versions.get("doc_to_work", {}).get(d["doc_id"]))
        v = doc_view(d, m, w)
        v["_doc"] = d
        views.append(v)
    questions, plan_used = load_plan(work, qobj.get("questions") or [])
    if not questions:
        print("ERROR: no questions found in questions.json or query_plan.json.")
        print("       Read /input/case.json and /input/task.md, then write <work>/query_plan.json with questions[].")
        return 2
    index, df, avgdl, N = build_index(blocks, {v["doc_id"]: v for v in views})
    results = []
    for q in questions:
        res = run_question(q, index, df, avgdl, N, views, args.top_k)
        results.append(res)
        append_op(work, "search", "question", q["id"], res["status"],
                  "filters=%s passed=%d hits=%d distinct_works=%d" %
                  (json.dumps(res["filters"], ensure_ascii=False), res["filter_audit"]["passed"], len(res["hits"]),
                   res["independent_evidence"]["count"]))
    out = {
        "generated_at": utcnow(), "case_id": manifest.get("case_id"),
        "query_plan_used": plan_used,
        "corpus": {"documents": len(docs), "blocks": len(blocks),
                   "indexed_docs": len({it["block"]["doc_id"] for it in index}),
                   "searchable_blocks": N},
        "questions": results,
    }
    outpath = Path(args.out) if args.out else (work / "search_results.json")
    write_json(outpath, out)
    print("QUESTIONS:", len(results), "| plan_used:", plan_used)
    for r in results:
        print("  %s [%s/%s] hits=%d passed=%d/%d distinct_works=%d%s" % (
            r["id"], r["status"], r["reason"], len(r["hits"]), r["filter_audit"]["passed"],
            r["filter_audit"]["total_docs"], r["independent_evidence"]["count"],
            (" RELAXED_PREVIEW=" + str(len(r["relaxation_preview"]["candidates"]))) if r.get("relaxation_preview") else ""))
        for h in r["hits"]:
            print("     #%d %.2f %s %s p=%s sec=%s indep=%s: %s" % (
                h["rank"], h["score"], h["hit_id"], h["path"], h["page"], (h["section"] or "")[:40],
                h["independent"], h["quote"][:110].replace("\n", " ")))
        if r.get("filter_blockers"):
            print("     FILTER_BLOCKERS:", r["filter_blockers"])
    print("WROTE:", outpath)
    return 0


if __name__ == "__main__":
    sys.exit(main())
