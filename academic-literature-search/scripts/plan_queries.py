#!/usr/bin/env python3
"""Step 2: multi-round query plan with keyword/synonym/abbreviation expansion.

Builds, per database in scope, exact query strings (syntax-aware) for:
  round 1 core concepts (AND between concepts, OR within synonyms)
  round 2 expanded recall (synonyms/abbreviations/spelling variants; drop the weakest concept)
  round 3 gap-filling (terms provided in case.json keywords or work/next_round_terms.json)
  round 4 seed/snowball (if known/seed papers are provided: title/DOI lookups)

Writes `query_plan.json` (concepts, rounds, per-db queries/URLs, budgets, stop rules) and
`query_expansion.json` (term -> variants). It never claims execution: `execution_mode` is
`stored_results` when responses are provided, otherwise `live_retrieval_required`.

Usage:
  python3 plan_queries.py --input /input --brief /app/work/case_brief.json --work /app/work
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import quote_plus

DB_TEMPLATES = {
    "openalex": {
        "endpoint": "https://api.openalex.org/works",
        "build": lambda q, yf, yt, n: "https://api.openalex.org/works?filter=title_and_abstract.search:" + quote_plus(q) +
        (f",from_publication_date:{yf}-01-01" if yf else "") + (f",to_publication_date:{yt}-12-31" if yt else "") +
        f"&per-page={n}&select=id,doi,title,authorships,publication_year,primary_location,type,abstract_inverted_index,cited_by_count,ids",
        "syntax": "filter=title_and_abstract.search:(A AND B); per-page; select",
    },
    "crossref": {
        "endpoint": "https://api.crossref.org/works",
        "build": lambda q, yf, yt, n: "https://api.crossref.org/works?query.bibliographic=" + quote_plus(q) +
        "&rows=" + str(n) + (f"&filter=from-pub-date:{yf}-01-01,until-pub-date:{yt or 2100}-12-31" if (yf or yt) else "") +
        "&select=DOI,title,author,issued,container-title,type,abstract,URL",
        "syntax": "query.bibliographic;(filter from-pub-date/until-pub-date); rows",
    },
    "europepmc": {
        "endpoint": "https://www.ebi.ac.uk/europepmc/webservices/rest/search",
        "build": lambda q, yf, yt, n: "https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=" + quote_plus(
            q + (f" AND (FIRST_PDATE:[{yf}-01-01 TO {yt or 2100}-12-31])" if (yf or yt) else "")) + f"&format=json&pageSize={n}&resultType=core",
        "syntax": "query=...; resultType=core; pageSize",
    },
    "pubmed": {
        "endpoint": "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi",
        "build": lambda q, yf, yt, n: "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?db=pubmed&term=" + quote_plus(q) + f"&retmax={n}&retmode=json&sort=relevance",
        "syntax": "term=(A[Title/Abstract] AND B[Title/Abstract]); retmax; then esummary/efetch",
    },
    "semantic_scholar": {
        "endpoint": "https://api.semanticscholar.org/graph/v1/paper/search",
        "build": lambda q, yf, yt, n: "https://api.semanticscholar.org/graph/v1/paper/search?query=" + quote_plus(q) +
        f"&limit={n}" + (f"&year={yf or 1800}-{yt or 2100}" if (yf or yt) else "") +
        "&fields=title,authors,year,venue,externalIds,abstract,citationCount,publicationTypes,url",
        "syntax": "query; year; limit; fields",
    },
    "arxiv": {
        "endpoint": "http://export.arxiv.org/api/query",
        "build": lambda q, yf, yt, n: "http://export.arxiv.org/api/query?search_query=" + quote_plus(q) + f"&start=0&max_results={n}",
        "syntax": 'search_query=all:"term"+AND+all:"term"; max_results',
    },
    "web": {
        "endpoint": "(runtime web_search / browser tool)",
        "build": lambda q, yf, yt, n: q,
        "syntax": "plain query string; use the runtime's web/search tool and save results under work/results/",
    },
}


def db_syntax(db, query, include_title_abs=False):
    key = db.lower()
    if key == "pubmed":
        # wrap terms with field tags when the query is a boolean AND expression of simple terms
        if include_title_abs:
            def wrap(m):
                t = m.group(0).strip()
                return f'"{t}"[Title/Abstract]'
            q = re.sub(r'"[^"]+"', lambda m: f'{m.group(0)}[Title/Abstract]', query)
            return q
    return query


def expand_term(term, lex_syn):
    term = term.strip()
    variants = [term]
    low = term.lower()
    # spelling variants
    if " " in term:
        variants.append(term.replace(" ", "-"))
    if "-" in term:
        variants.append(term.replace("-", " "))
    if low.endswith("s"):
        variants.append(term[:-1])
    elif " " in term:
        head, last = term.rsplit(" ", 1)
        variants.append(f"{head} {last}s")
    else:
        variants.append(term + "s")
    # UK/US
    if "ise" in low:
        variants.append(term.replace("ise", "ize"))
    if "ize" in low:
        variants.append(term.replace("ize", "ise"))
    variants += lex_syn.get(low, [])
    # abbreviation/expansion pairs (e.g. "blood pressure" -> "BP")
    for k, vals in lex_syn.items():
        if k in low or low in k:
            variants += vals
    out = []
    for v in variants:
        v = str(v).strip()
        if v and v.lower() not in [x.lower() for x in out]:
            out.append(v)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--brief", default="/app/work/case_brief.json")
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    inp = Path(args.input)
    work = Path(args.work)
    brief = json.loads(Path(args.brief).read_text(encoding="utf-8"))
    lex_syn = {str(k).lower(): [str(x) for x in v] for k, v in (brief.get("synonyms") or {}).items() if isinstance(v, list)}
    # optional next-round terms from audit
    extra_terms = []
    nrt = work / "next_round_terms.json"
    if nrt.exists():
        try:
            d = json.loads(nrt.read_text(encoding="utf-8"))
            extra_terms = [str(x) for x in (d.get("terms") if isinstance(d, dict) else d) if str(x).strip()]
        except Exception:  # noqa: BLE001
            extra_terms = []
    concepts = []
    for c in brief.get("concepts") or []:
        label = c.get("label") or (c.get("terms") or [""])[0]
        terms = []
        for t in (c.get("terms") or [label]):
            terms += expand_term(str(t), lex_syn)
        terms = list(dict.fromkeys([t for t in terms if t]))
        concepts.append({"label": label, "terms": terms})
    extra_expanded = []
    for t in extra_terms:
        extra_expanded += expand_term(t, lex_syn)
    extra_expanded = list(dict.fromkeys(extra_expanded))

    cons = brief.get("constraints", {})
    yf, yt = cons.get("year_from"), cons.get("year_to")
    n = max(10, min(int(cons.get("max_results") or 50), 100))
    dbs = brief.get("databases") or ["openalex", "europepmc", "crossref"]
    if not dbs:
        dbs = ["openalex", "europepmc", "crossref"]
    max_queries = cons.get("max_queries") or (2 * len(dbs))
    per_db_budget = max(1, max_queries // max(1, len(dbs)))

    def core_query(terms_per_concept):
        parts = []
        for terms in terms_per_concept:
            ts = [t for t in terms if t][:6]
            if not ts:
                continue
            parts.append("(" + " OR ".join(f'"{t}"' for t in ts) + ")")
        return " AND ".join(parts) if parts else '"' + " ".join(brief.get("research_question", "").split()[:6]) + '"'

    rounds = []
    # round 1: primary term per concept (plus 1-2 top synonyms)
    r1 = [c["terms"][:3] for c in concepts]
    rounds.append({"round": 1, "goal": "core concepts (AND) with primary terms",
                   "formula": " AND ".join("(" + " OR ".join(f'"{t}"' for t in terms) + ")" for terms in r1)})
    # round 2: all expanded terms per concept (recall)
    r2 = [c["terms"][:8] for c in concepts]
    rounds.append({"round": 2, "goal": "synonym/abbreviation/spelling expansion (recall)",
                   "formula": " AND ".join("(" + " OR ".join(f'"{t}"' for t in terms) + ")" for terms in r2)})
    # round 3: drop the weakest concept (last) to widen, plus extra gap terms
    r3 = [c["terms"][:6] for c in concepts[:-1]] if len(concepts) > 1 else r2
    r3_q = core_query(r3)
    if extra_expanded:
        r3_q = f"({r3_q}) AND (" + " OR ".join(f'"{t}"' for t in extra_expanded[:8]) + ")"
    rounds.append({"round": 3, "goal": "gap-filling: drop the narrowest concept; add gap/case keywords",
                   "formula": r3_q, "extra_terms": extra_expanded[:16]})
    # round 4: seed snowball
    seeds = brief.get("seeds") or []
    if seeds:
        rounds.append({"round": 4, "goal": "seed/snowball: look up known key papers by exact title/DOI and expand from their references",
                       "formula": " OR ".join(f'"{re.sub(r"[^A-Za-z0-9 ]", " ", str(s))[:80]}"' for s in seeds[:5])})
    else:
        rounds.append({"round": 4, "goal": "seed/snowball (optional): if key papers become known, re-query their exact titles/DOIs",
                       "formula": "", "extra_terms": []})

    plan_dbs = []
    for round_index, r in enumerate(rounds, 1):
        if not r.get("formula"):
            continue
        for db in dbs:
            key = str(db).lower()
            tpl = DB_TEMPLATES.get(key)
            q = r["formula"]
            if key == "pubmed":
                q = re.sub(r'"([^"]+)"', lambda m: f'"{m.group(1)}"[Title/Abstract]', q)
            entry = {"db": key, "round": round_index, "query": q, "purpose": r["goal"]}
            if tpl:
                try:
                    entry["url"] = tpl["build"](q, yf, yt, n)
                except Exception:  # noqa: BLE001
                    entry["url"] = ""
                entry["endpoint"] = tpl["endpoint"]
                entry["syntax"] = tpl["syntax"]
            else:
                entry["endpoint"] = "(provider-specific; consult environment/resources.yaml)"
                entry["url"] = ""
                entry["syntax"] = "(use the provider's documented syntax)"
            plan_dbs.append(entry)

    plan = {
        "case_id": brief.get("case_id"),
        "research_question": brief.get("research_question"),
        "concepts": concepts,
        "execution_mode": "stored_results" if brief.get("has_stored_results") else "live_retrieval_required",
        "execution_note": (
            "Stored results are provided: the plan documents the intended query strategy; the actual queries that produced stored files are in evidence_log.json. Do not claim live execution you did not perform."
            if brief.get("has_stored_results") else
            "No stored results: execute the queries with the runtime's web/http/browser tools (respect rate limits), save every response or error under work/results/, record every request in work/results/queries.json, then rerun search_collect.py without --fetch (or use --fetch if the runtime permits network)."),
        "constraints": {"year_from": yf, "year_to": yt, "max_results": n, "max_queries": max_queries,
                        "per_db_query_budget": per_db_budget},
        "rounds": rounds,
        "queries": plan_dbs,
        "stop_rules": [
            "stop a database round when it adds < 5% new unique included records",
            "stop expansion when the last round's new included count is 0",
            "stop when all concept groups have >= 3 included candidates or the query budget is exhausted",
            "always keep within max_queries and mark any unexecuted planned query as not_run",
        ],
    }
    (work / "query_plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    (work / "query_expansion.json").write_text(json.dumps(
        {"concepts": concepts, "extra_terms": extra_expanded,
         "note": "Expansion = spelling/hyphen/plural/UK-US variants + case/lexicon synonyms; lock additions in case_brief.overrides.json if wrong."},
        ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"PLAN mode={plan['execution_mode']} concepts={[(c['label'], len(c['terms'])) for c in concepts]} "
          f"dbs={dbs} rounds={len(rounds)} queries={len(plan_dbs)} budget={max_queries}")
    print(f"WROTE {work}/query_plan.json and query_expansion.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
