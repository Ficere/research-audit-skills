#!/usr/bin/env python3
"""decompose_question.py — question decomposition, controlled term expansion and query planning.

Outputs:
  work/question_breakdown.json  structured subquestions, concepts, constraints, assumptions
  work/term_expansion.json      per-concept variants with source/verified flags (collision-checked)
  work/query_plan_draft.json    planned queries per (round, subquestion, database) + provided queries

The agent should review question_breakdown.json / term_expansion.json / query_plan_draft.json and
edit them (or the case hints) before collection if task.md adds constraints. No network is used.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import searchlib as L

FACET_CUES = {
    "mechanism": r"mechanis|pathway|why\b|how does|how do|explain|mediate|mediat|transfer|representation|机制|原理|为什么|原因|路径|通路|如何",
    "methods": r"method|measure|dataset|benchmark|evaluat|metric|diagnos|assay|tool|方法|测量|数据集|评测|指标|工具",
    "comparison": r"compar|versus|\bvs\b|effect|impact|associat|relationship|improve|benefit|efficacy|differ|比|影响|关系|效果|差异|有效性",
    "time": r"trend|temporal|over time|since|year|longitud|趋势|变化|时间|年份|长期",
    "risk": r"limit|risk|safety|side effect|bias|conflict|contradict|disagree|局限|风险|副作用|偏差|冲突|争议|反驳",
}
FACET_TERMS = {
    "core": [],
    "mechanism": ["mechanism", "pathway", "transfer", "representation", "mediate", "explanation"],
    "methods": ["method", "benchmark", "dataset", "measurement", "evaluation", "metric"],
    "comparison": ["compare", "versus", "effect", "impact", "outcome", "improvement"],
    "time": ["trend", "temporal", "time", "year", "longitudinal"],
    "risk": ["limitation", "risk", "negative", "conflict", "bias", "controversy"],
    "counter": ["limitation", "negative result", "no effect", "contradict", "conflict", "failure"],
}
FACET_QUESTIONS = {
    "core": "What does the available evidence show about: {q}",
    "mechanism": "What mechanisms or pathways explain the effect described in: {q}",
    "methods": "Which methods, datasets or measurement choices are used to study this, and how are outcomes measured? Question: {q}",
    "comparison": "What is the direction and size of the comparison/effect in: {q}",
    "time": "How does the evidence vary over time or across the stated time range? Question: {q}",
    "risk": "What risks, limitations, biases or contradicting findings are reported for: {q}",
    "counter": "What counter-evidence, negative results, conflicts or limitations exist for: {q}",
}
SPELLING_MAP = {
    "colour": "color", "colour": "color", "tumour": "tumor", "behaviour": "behavior", "favour": "favor",
    "modelling": "modeling", "labelled": "labeled", "labelling": "labeling", "ageing": "aging",
    "paediatric": "pediatric", "centre": "center", "programme": "program", "analyse": "analyze",
    "defence": "defense", "licence": "license", "organisation": "organization", "optimise": "optimize",
    "characterise": "characterize", "generalise": "generalize", "normalise": "normalize",
    "colour": "color", "neighbour": "neighbor", "fibre": "fiber", "metre": "meter",
}


def as_list(v) -> list:
    if v is None:
        return []
    if isinstance(v, list):
        return v
    return [v]


def concept_name(item) -> tuple:
    """Return (name, variants) from str/dict concept specs."""
    if isinstance(item, str):
        return item.strip(), []
    if isinstance(item, dict):
        name = item.get("name") or item.get("term") or item.get("concept") or item.get("label") or item.get("title") or ""
        variants = []
        for k in ("variants", "synonyms", "aliases", "terms", "alternative_terms", "abbreviations"):
            variants.extend(str(x).strip() for x in as_list(item.get(k)) if isinstance(x, (str, int)))
        return str(name).strip(), [v for v in variants if v]
    return "", []


def normalize_case_concepts(case_concepts) -> list:
    out = []
    for block in as_list(case_concepts):
        if isinstance(block, list):
            for it in block:
                n, v = concept_name(it)
                if n:
                    out.append({"name": n, "variants": v})
        elif isinstance(block, dict):
            # could be {"concepts": [...]} or mapping {name: [variants]}
            if isinstance(block.get("concepts"), list):
                for it in block["concepts"]:
                    n, v = concept_name(it)
                    if n:
                        out.append({"name": n, "variants": v})
            elif any(k in block for k in ("name", "term", "concept", "label")):
                n, v = concept_name(block)
                if n:
                    out.append({"name": n, "variants": v})
            else:
                for k, v in block.items():
                    if isinstance(k, str) and k.strip() and isinstance(v, (list, str, bool)):
                        out.append({"name": k.strip(), "variants": [str(x) for x in as_list(v) if isinstance(x, str)]})
        elif isinstance(block, str):
            n, v = concept_name(block)
            if n:
                out.append({"name": n, "variants": v})
    # dedupe by lower name, merge variants
    merged = {}
    for c in out:
        key = c["name"].lower()
        if key not in merged:
            merged[key] = {"name": c["name"], "variants": []}
        for v in c["variants"]:
            if v.lower() != key and v not in merged[key]["variants"]:
                merged[key]["variants"].append(v)
    return list(merged.values())


def auto_concepts(questions) -> list:
    toks = []
    for q in questions:
        for t in L.tokenize(q):
            if t in L.STOPWORDS_SEARCH or len(t) < 3 or t.isdigit():
                continue
            if t not in toks:
                toks.append(t)
    # prefer longer domain terms (len>=5), keep up to 5 in order of appearance
    chosen = [t for t in toks if len(t) >= 5][:5] or toks[:4]
    return [{"name": t, "variants": []} for t in chosen]


def extract_lexicon(case: dict) -> dict:
    """Map lowercase term -> variants from case-level lexicon fields."""
    lex = {}
    for k in ("term_expansion", "synonyms", "glossary", "abbreviations", "acronyms", "translations"):
        v = case.get(k) if isinstance(case, dict) else None
        if v is None:
            continue
        items = []
        if isinstance(v, dict):
            if isinstance(v.get("concepts"), (list, dict)):
                items.append(v["concepts"])
            else:
                items.append(v)
        else:
            items.append(v)
        for block in items:
            if isinstance(block, dict):
                for term, variants in block.items():
                    vals = []
                    if isinstance(variants, str):
                        vals = [variants]
                    elif isinstance(variants, list):
                        for x in variants:
                            if isinstance(x, str):
                                vals.append(x)
                            elif isinstance(x, dict):
                                for kk in ("term", "name", "synonym", "value", "text"):
                                    if isinstance(x.get(kk), str):
                                        vals.append(x[kk])
                    elif isinstance(variants, dict):
                        for kk in ("synonyms", "variants", "terms", "translations"):
                            vals.extend(str(x) for x in as_list(variants.get(kk)) if isinstance(x, str))
                    if term and vals:
                        lex.setdefault(str(term).strip().lower(), []).extend(vals)
            elif isinstance(block, list):
                for it in block:
                    if isinstance(it, dict):
                        term = it.get("term") or it.get("name") or it.get("concept") or ""
                        vals = []
                        for kk in ("variants", "synonyms", "aliases", "words", "translations"):
                            vals.extend(str(x) for x in as_list(it.get(kk)) if isinstance(x, str))
                        if term and vals:
                            lex.setdefault(str(term).strip().lower(), []).extend(vals)
    return lex


def acronym_of(term: str) -> str:
    words = [w for w in re.findall(r"[a-zA-Z][a-zA-Z0-9]+", term) if w.lower() not in L.STOPWORDS]
    if len(words) < 2:
        return ""
    ac = "".join(w[0] for w in words).upper()
    return ac if 2 <= len(ac) <= 6 else ""


def plural_variants(term: str) -> list:
    out = []
    words = term.split()
    if not words:
        return out
    last = words[-1]
    low = last.lower()
    if low.endswith("s") and not low.endswith("ss") and len(low) > 3:
        out.append(" ".join(words[:-1] + [last[:-1]]))
    elif not low.endswith(("ing", "tion", "sion", "ity", "ment", "ness", "ics", "sis", "us", "is", "ed")):
        if low.endswith("y") and len(low) > 2 and low[-2] not in "aeiou":
            out.append(" ".join(words[:-1] + [last[:-1] + "ies"]))
        else:
            out.append(" ".join(words[:-1] + [last + "s"]))
    return out


def spelling_variants(term: str) -> list:
    out = []
    low = term.lower()
    for k, v in SPELLING_MAP.items():
        if k in low:
            out.append(re.sub(k, v, low, flags=re.I))
    # generic ise/ize, yse/yze
    if re.search(r"\b[a-z]+is(e|es|ed|ing|ation)\b", low):
        out.append(re.sub(r"is(e|es|ed|ing|ation)\b", r"iz\1", low))
    if re.search(r"\b[a-z]+iz(e|es|ed|ing|ation)\b", low):
        out.append(re.sub(r"iz(e|es|ed|ing|ation)\b", r"is\1", low))
    return out


def hyphen_variants(term: str) -> list:
    out = []
    if "-" in term:
        out.append(term.replace("-", " "))
    elif " " in term:
        out.append(term.replace(" ", "-"))
    return out


def expand_terms(concepts, lexicon) -> dict:
    concepts_out = []
    all_terms = {}
    dropped = []
    for i, c in enumerate(concepts, 1):
        cid = "C%d" % i
        name = c["name"].strip()
        variants = []  # (term, source, verified)
        seen = set()

        def add(term, source, verified=False):
            if not isinstance(term, str):
                return
            t = term.strip()
            if not t or len(t) < 2:
                return
            key = t.lower()
            if key in seen:
                return
            seen.add(key)
            variants.append({"term": t, "source": source, "verified": bool(verified)})

        add(name, "case", True)
        # case-provided variants and lexicon entries (direct or reversed)
        for v in c.get("variants", []):
            add(v, "case", True)
        for key in [name.lower()] + [v.lower() for v in c.get("variants", [])]:
            for v in lexicon.get(key, []):
                add(v, "case-lexicon", True)
        # reverse lookup: if a lexicon key is a variant/canonical expansion of this concept
        for k, vals in lexicon.items():
            if any(k == x["term"].lower() for x in variants) or any(v.lower() == name.lower() for v in vals):
                for v in vals:
                    add(v, "case-lexicon", True)
                add(k, "case-lexicon", True)
        # rule-generated
        base_terms = [x["term"] for x in variants if x["source"] in ("case", "case-lexicon", "derived")]
        bases = [name] + [x["term"] for x in variants if x["source"] in ("case", "case-lexicon")]
        for base in bases:
            for v in [acronym_of(base)] + plural_variants(base) + spelling_variants(base) + hyphen_variants(base):
                if not v or v.lower() in (name.lower(),):
                    continue
                src = ("rule:acronym" if v == acronym_of(base) else
                       "rule:plural" if v in plural_variants(base) else
                       "rule:spelling" if v in spelling_variants(base) else "rule:hyphen")
                add(v, src, False)
        variants = variants[:12]
        # collision check against other concepts' canonical terms (handled after all built)
        concepts_out.append({"concept_id": cid, "name": name, "variants": variants,
                             "n_variants": len(variants)})
    # collision check: generated variant that equals another concept's canonical name is dropped
    canon = {c["name"].lower(): c["concept_id"] for c in concepts_out}
    for c in concepts_out:
        kept = []
        for v in c["variants"]:
            other = canon.get(v["term"].lower())
            if other and other != c["concept_id"] and v["source"].startswith("rule:"):
                dropped.append({"concept_id": c["concept_id"], "term": v["term"],
                                "reason": "collides with canonical name of " + other})
                continue
            kept.append(v)
            all_terms.setdefault(v["term"].lower(), []).append(c["concept_id"])
        c["variants"] = kept
        c["n_variants"] = len(kept)
    return {"concepts": concepts_out, "n_concepts": len(concepts_out),
            "n_terms": sum(c["n_variants"] for c in concepts_out),
            "collisions": dropped,
            "rules": ["acronym (multiword initials)", "plural/singular", "British/American spelling",
                      "hyphen/space variants"],
            "limitations": ["rule-generated variants are marked verified=false; cross-language variants only "
                            "when provided in the case lexicon; no query expansion outside the case + rules"]}


def parse_time_range(case: dict, questions) -> dict:
    tr = case.get("time_range") if isinstance(case, dict) else None
    yf = yt = None
    if isinstance(tr, dict):
        yf = tr.get("from") or tr.get("start") or tr.get("year_from")
        yt = tr.get("to") or tr.get("end") or tr.get("year_to")
    elif isinstance(tr, (list, tuple)) and len(tr) == 2:
        yf, yt = tr[0], tr[1]
    if isinstance(case, dict):
        yf = case.get("year_from") or case.get("from_year") or yf
        yt = case.get("year_to") or case.get("to_year") or yt
    text = " ".join(questions)
    if yf is None and yt is None:
        years = [int(y) for y in re.findall(r"(?:19|20)\d{2}", text)]
        if len(years) >= 2:
            yf, yt = min(years), max(years)
        elif len(years) == 1:
            y = years[0]
            low = text.lower()
            if any(w in low for w in ("since", "after", "from", "自", "以来")):
                yf = y
            elif any(w in low for w in ("before", "until", "prior", "之前", "以前")):
                yt = y
            else:
                yf = yt = y
    try:
        yf = int(yf) if yf is not None else None
        yt = int(yt) if yt is not None else None
    except (TypeError, ValueError):
        yf = yt = None
    return {"year_from": yf, "year_to": yt}


def derive_subquestions(questions, concepts, constraints) -> list:
    subs = []
    n = 0
    for qi, q in enumerate(questions):
        low = q.lower()
        facets = ["core"]
        for facet in ("mechanism", "comparison", "methods", "time", "risk"):
            if re.search(FACET_CUES[facet], low, re.I):
                facets.append(facet)
        for f in ("methods", "counter"):
            if f not in facets:
                facets.append(f)
        # order: core, mechanism, comparison, methods, time, risk, counter
        order = ["core", "mechanism", "comparison", "methods", "time", "risk", "counter"]
        facets = [f for f in order if f in facets][:6]
        for f in facets:
            n += 1
            text = FACET_QUESTIONS[f].format(q=q.strip())
            priority = "must" if f in ("core", "mechanism", "comparison") else "should"
            subs.append({
                "subquestion_id": "S%d" % n, "question_index": qi,
                "parent_question": q, "facet": f, "text": text,
                "priority": priority,
                "concepts": ["C%d" % (i + 1) for i in range(len(concepts))],
                "facet_terms": FACET_TERMS.get(f, []),
                "evidence_requirement": ("at least 2 independent included records covering the main concepts"
                                         if priority == "must" else "at least 1 included record"),
                "min_records": 2 if priority == "must" else 1,
                "source": "derived",
            })
    return subs


def normalize_case_subquestions(items, concepts) -> list:
    subs = []
    for i, it in enumerate(items, 1):
        if isinstance(it, str):
            text = it.strip()
            d = {}
        elif isinstance(it, dict):
            text = str(it.get("question") or it.get("text") or it.get("aspect") or it.get("title")
                       or it.get("name") or "").strip()
            d = it
        else:
            continue
        if not text:
            continue
        facet = str(d.get("facet") or d.get("type") or d.get("kind") or "").lower()
        if facet not in FACET_TERMS:
            facet = "core"
            for f, cue in FACET_CUES.items():
                if re.search(cue, text.lower(), re.I):
                    facet = f
                    break
        priority = str(d.get("priority") or ("must" if facet in ("core", "mechanism", "comparison") else "should")).lower()
        if priority not in ("must", "should"):
            priority = "should"
        min_records = d.get("min_records")
        try:
            min_records = int(min_records) if min_records is not None else (2 if priority == "must" else 1)
        except (TypeError, ValueError):
            min_records = 2 if priority == "must" else 1
        subs.append({
            "subquestion_id": str(d.get("subquestion_id") or d.get("id") or ("S%d" % i)),
            "question_index": 0, "parent_question": "", "facet": facet, "text": text,
            "priority": priority,
            "concepts": list(d.get("concepts") or ["C%d" % (k + 1) for k in range(len(concepts))]),
            "facet_terms": list(d.get("facet_terms") or FACET_TERMS.get(facet, [])),
            "evidence_requirement": str(d.get("evidence_requirement") or (
                "at least %d independent included record(s)" % min_records)),
            "min_records": min_records, "source": "case",
        })
    # ensure unique ids
    seen = {}
    for s in subs:
        sid = s["subquestion_id"]
        if sid in seen:
            seen[sid] += 1
            s["subquestion_id"] = "%s-%d" % (sid, seen[sid])
        else:
            seen[sid] = 1
    return subs


def build_query_string(concept_groups, facet_terms, db: str) -> str:
    groups = [[t for t in g if t][:4] for g in concept_groups if g]

    def group(g):
        return g[0] if len(g) == 1 else "(" + " OR ".join(g) + ")"

    if db == "pubmed":
        parts = []
        for g in groups:
            parts.append("(" + " OR ".join('"%s"[tiab]' % t for t in g) + ")")
        if facet_terms:
            parts.append("(" + " OR ".join('"%s"[tiab]' % t for t in facet_terms[:6]) + ")")
        return " AND ".join(parts)
    if db == "arxiv":
        parts = ["all:(%s)" % " OR ".join(g) for g in groups]
        if facet_terms:
            parts.append("all:(%s)" % " OR ".join(facet_terms[:6]))
        return " AND ".join(parts)
    parts = [group(g) for g in groups]
    if facet_terms:
        parts.append(group(facet_terms[:6]))
    return " AND ".join(parts)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    w = Path(a.work)
    case = L.read_json(Path(a.input) / "case.json") or {}
    summary = L.read_json(w / "case_summary.json") or {}
    questions = summary.get("questions") or []
    if not questions:
        # fall back to question sentences in task.md
        head = summary.get("task_md_head") or ""
        cand = [s.strip() for s in re.split(r"\n+", head) if s.strip().endswith(("?", "？"))]
        questions = cand[:3]
    case_concepts = normalize_case_concepts(summary.get("case_concepts") or [])
    concepts = case_concepts or auto_concepts(questions)
    lexicon = extract_lexicon(case)
    terms_doc = expand_terms(concepts, lexicon)
    constraints = parse_time_range(case, questions)
    for k in ("population", "intervention", "exposure", "comparison", "outcome", "evidence_requirement",
              "required_designs", "study_types", "languages"):
        if isinstance(case, dict) and k in case:
            constraints[k] = case[k]
    if "required_designs" not in constraints:
        req = str(constraints.get("evidence_requirement") or "")
        hits = [d for d in ("randomized", "rct", "cohort", "meta-analysis", "systematic review", "benchmark")
                if d in req.lower() or any(d in q.lower() for q in questions)]
        constraints["required_designs"] = hits
    subs = normalize_case_subquestions(summary.get("case_subquestions") or [], concepts) \
        if summary.get("case_subquestions") else derive_subquestions(questions, concepts, constraints)
    assumptions = []
    if not summary.get("case_subquestions"):
        assumptions.append("subquestions derived by deterministic facet rules from the question text; "
                           "review/edit question_breakdown.json or pass case subquestions")
    if not case_concepts:
        assumptions.append("concepts auto-extracted from question tokens (longest domain tokens); "
                           "add case concepts/synonyms for better coverage")
    if constraints.get("year_from") is None and constraints.get("year_to") is None:
        assumptions.append("no time range in case/question; no year filter applied")
    breakdown = {
        "schema": "research-question-breakdown/1.0", "case_id": summary.get("case_id") or "unknown",
        "questions": questions, "concepts": terms_doc["concepts"], "constraints": constraints,
        "subquestions": subs, "assumptions": assumptions,
        "source": "case+derived" if summary.get("case_subquestions") else "derived",
    }
    L.write_json(w / "question_breakdown.json", breakdown)
    L.write_json(w / "term_expansion.json", terms_doc)

    # ---------------- query plan draft
    dbs_raw = summary.get("case_databases") or []
    dbs = []
    for d in as_list(dbs_raw):
        if isinstance(d, dict):
            d = d.get("name") or d.get("database") or d.get("id") or ""
        d = str(d).strip().lower()
        if d and d not in dbs:
            dbs.append(d)
    if not dbs:
        dbs = ["openalex", "crossref", "europepmc", "pubmed"]
    dbs = dbs[:4]
    max_queries = 24
    if isinstance(case, dict):
        try:
            max_queries = int(case.get("max_queries") or case.get("query_budget") or 24)
        except (TypeError, ValueError):
            max_queries = 24
    concept_by_id = {c["concept_id"]: c for c in terms_doc["concepts"]}
    queries = []

    def q_terms(cid, maxn=4):
        c = concept_by_id.get(cid, {})
        terms = []
        for v in c.get("variants", []):
            if v["source"] in ("case", "case-lexicon") or not terms:
                terms.append(v["term"])
            if len(terms) >= maxn:
                break
        return terms or [c.get("name", "")]

    for round_no in (1, 2):
        for sub in subs:
            if round_no == 1:
                groups = [q_terms(cid) for cid in sub["concepts"]]
                facet_terms = []
                purpose = "core concepts for %s" % sub["subquestion_id"]
            else:
                if sub["facet"] in ("core",):
                    continue
                groups = [q_terms(cid, 2) for cid in sub["concepts"]][:2]
                facet_terms = sub.get("facet_terms", [])[:5]
                purpose = "%s-specific facet terms for %s" % (sub["facet"], sub["subquestion_id"])
            for db in dbs:
                if round_no == 2 and db not in dbs[:2]:
                    continue
                queries.append({
                    "query_id": "P%d-%02d" % (round_no, len(queries) + 1), "planned": True,
                    "provided": False, "round": round_no, "subquestion_id": sub["subquestion_id"],
                    "database": db, "query_string": build_query_string(groups, facet_terms, db),
                    "concepts": sub["concepts"], "purpose": purpose, "status": "planned",
                })
    # round 3: known / seed papers
    known = []
    if isinstance(case, dict):
        for k in ("known_papers", "seed_papers", "target_papers", "must_include"):
            for it in as_list(case.get(k)):
                if isinstance(it, dict):
                    ttl = it.get("title") or ""
                    if ttl:
                        known.append({"title": ttl, "doi": it.get("doi", ""),
                                      "subquestion_id": it.get("subquestion_id", "")})
                elif isinstance(it, str) and it.strip():
                    known.append({"title": it.strip(), "doi": "", "subquestion_id": ""})
    core_sub = next((s for s in subs if s["facet"] == "core"), subs[0] if subs else None)
    for it in known[:6]:
        for db in dbs[:2]:
            queries.append({
                "query_id": "P3-%02d" % (len(queries) + 1), "planned": True, "provided": False,
                "round": 3, "subquestion_id": it.get("subquestion_id") or (core_sub["subquestion_id"] if core_sub else ""),
                "database": db, "query_string": it["title"], "concepts": [],
                "purpose": "known-paper lookup: " + it["title"][:80], "status": "planned",
            })
    # budget trim (keep round 1 first, then round 2; drop tail if over)
    n_prov_expected = len(summary.get("case_queries") or [])
    if len(queries) > max(0, max_queries - n_prov_expected):
        pq = [q for q in queries if not q.get("provided")]
        pq = pq[:max(0, max_queries - n_prov_expected)]
        queries = pq
    # provided queries (read the original case query objects so declared mappings are preserved)
    plan_provided = []
    raw_case_queries = []
    if isinstance(case, dict):
        for k in ("queries", "query_inputs", "search_queries", "query_log", "search_log", "searches"):
            if isinstance(case.get(k), list):
                raw_case_queries = case[k]
                break
            if isinstance(case.get(k), dict) and isinstance(case[k].get("queries"), list):
                raw_case_queries = case[k]["queries"]
                break
    for i, q in enumerate(raw_case_queries):
        if not isinstance(q, dict):
            q = {"query": str(q)}
        qid = str(q.get("query_id") or q.get("id") or ("Q%02d" % (i + 1)))
        text = str(q.get("query") or q.get("query_string") or q.get("text") or q.get("q") or "")
        db = str(q.get("database") or q.get("source") or q.get("db") or "unspecified").lower()
        declared = q.get("subquestion_id") or q.get("subquestion")
        best = None
        if declared and any(s["subquestion_id"] == str(declared) for s in subs):
            best = (str(declared), "declared")
        else:
            bscore, sid = 0.0, ""
            for s in subs:
                sc = 0.0
                for cid in s["concepts"]:
                    c = concept_by_id.get(cid, {})
                    if any(L.contains_term(text, v["term"]) for v in c.get("variants", [])):
                        sc += 2.0
                sc += 0.5 * sum(1 for ft in s.get("facet_terms", []) if L.contains_term(text, ft))
                if sc > bscore:
                    bscore, sid = sc, s["subquestion_id"]
            best = (sid, "lexical") if bscore > 0 and sid else (core_sub["subquestion_id"] if core_sub else "", "default_core")
        purpose = q.get("purpose") or q.get("intent") or ("provided query input (search engine: %s)" % db)
        plan_provided.append({
            "query_id": qid, "planned": False, "provided": True, "round": int(q.get("round") or 1),
            "subquestion_id": best[0] if best else "", "database": db, "query_string": text,
            "concepts": [], "purpose": str(purpose)[:200], "status": "provided",
            "mapping_basis": best[1] if best else "unmapped",
            "results_reported": len(q.get("results") or q.get("records") or q.get("hits") or []),
        })
    # dedupe query ids (provided wins; planned get suffixed)
    used = set()
    final_queries = []
    for q in plan_provided + queries:
        qid = q["query_id"]
        if qid in used:
            base = qid
            n = 2
            while "%s_%d" % (base, n) in used:
                n += 1
            qid = "%s_%d" % (base, n)
            q["query_id"] = qid
        used.add(qid)
        final_queries.append(q)
    # round summaries
    rounds = []
    for r in sorted({q["round"] for q in final_queries}):
        rq = [q for q in final_queries if q["round"] == r]
        rounds.append({
            "round": r,
            "objective": {1: "core-concept queries for every subquestion",
                          2: "facet-specific gap queries (mechanism/method/counter-evidence/limitation)",
                          3: "known-paper and seed lookups"}.get(r, "additional round"),
            "query_ids": [q["query_id"] for q in rq],
            "planned": sum(1 for q in rq if not q["provided"]),
            "provided": sum(1 for q in rq if q["provided"]),
            "stop_rule": "stop this round's expansion when every must-have subquestion has >=2 independent included records AND new unique included records / new records < 0.2; escalate when a subquestion stays uncovered after its budget",
        })
    plan = {
        "schema": "research-query-plan/1.0", "case_id": summary.get("case_id") or "unknown",
        "questions": questions, "databases": dbs, "rounds": rounds, "queries": final_queries,
        "budget": {"max_queries": max_queries, "max_rounds": 3,
                   "planned_queries": sum(1 for q in final_queries if not q["provided"]),
                   "provided_queries": sum(1 for q in final_queries if q["provided"]),
                   "per_subquestion_min_records": {s["subquestion_id"]: s["min_records"] for s in subs}},
        "known_papers": known,
        "notes": ["provided queries are actual query inputs from the case and are never rewritten",
                  "planned query strings are deterministic boolean templates per database syntax; "
                  "edit query_plan_draft.json or the case lexicon to refine",
                  "no live search is executed by this skill; only stored responses are evaluated"],
    }
    L.write_json(w / "query_plan_draft.json", plan)
    print("DECOMPOSE questions=%d concepts=%d terms=%d subquestions=%d (source=%s)" % (
        len(questions), len(terms_doc["concepts"]), terms_doc["n_terms"], len(subs), breakdown["source"]))
    print("PLAN queries=%d planned=%d provided=%d databases=%s rounds=%d" % (
        len(final_queries), plan["budget"]["planned_queries"], plan["budget"]["provided_queries"],
        ",".join(dbs), len(rounds)))
    for s in subs:
        print("  subquestion %s [%s/%s] %s" % (s["subquestion_id"], s["facet"], s["priority"], s["text"][:120]))
    if not questions:
        print("DECOMPOSE_WARN no question found in case.json/task.md — edit question_breakdown.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
