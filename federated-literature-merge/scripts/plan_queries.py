#!/usr/bin/env python3
"""Step 2b: build a per-database query plan (syntax-aware, quota-aware) from the case.

This is the "multi-source query orchestration" artefact. It does NOT pretend to have
executed anything: it produces, for each database in scope, the exact query string,
documented endpoint, fields requested, pagination/quota allocation and the query-expansion
terms that produced it. When stored responses exist, the plan is a cross-check against
`query_log.json`; when the runtime has network, the agent may execute these requests and
must record the actual responses/query log.

Reads `case_brief.json` plus optional /input lexicon files (name containing synonym / lexicon /
terms / glossary / expansion / concepts) and writes `query_plan.json`.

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

STOP = set("""a an the of and or in on for to with from by at as is are was were be been being this that these those
what which how does do did can could may might should would will not no than then there their its it we our us
study studies research paper papers review systematic effect effects impact role influence association between among
evidence analysis evaluation assessment""".split())

DB_QUERY_TEMPLATES = {
    "crossref": {
        "endpoint": "https://api.crossref.org/works",
        "query_builder": lambda terms, synonym_groups, year_from, year_to, n: _crossref(terms, synonym_groups, year_from, year_to, n),
        "syntax": "query.bibliographic=<terms>; filter=from-pub-date,until-pub-date,type; rows=<n>; select=DOI,title,author,issued,container-title,volume,issue,page,type,abstract,publisher,URL",
        "notes": "Bibliographic search is fuzzy; use one query per concept block and combine rows; follow cursor=* for paging.",
    },
    "europepmc": {
        "endpoint": "https://www.ebi.ac.uk/europepmc/webservices/rest/search",
        "query_builder": lambda terms, synonym_groups, year_from, year_to, n: _epmc(terms, synonym_groups, year_from, year_to, n),
        "syntax": 'query=(term OR synonym) AND (...) AND (FIRST_PDATE:[Y-01-01 TO Y-12-31]); format=json; pageSize=<n>; resultType=core',
        "notes": "Field tags: TITLE_ABS, AUTH, JOURNAL; use resultType=core to get abstracts; cursorMark for paging.",
    },
    "pubmed": {
        "endpoint": "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi",
        "query_builder": lambda terms, synonym_groups, year_from, year_to, n: _pubmed(terms, synonym_groups, year_from, year_to, n),
        "syntax": 'term=("term"[Title/Abstract] OR synonym[Title/Abstract]) AND (...) AND ("Y/01/01"[Date - Publication] : "Y/12/31"[Date - Publication]); retmax=<n>; retmode=json; then esummary/efetch',
        "notes": "Run esearch then esummary (or efetch for abstracts); respect the 3 req/s limit and record run(s).",
    },
    "openalex": {
        "endpoint": "https://api.openalex.org/works",
        "query_builder": lambda terms, synonym_groups, year_from, year_to, n: _openalex(terms, synonym_groups, year_from, year_to, n),
        "syntax": "filter=title_and_abstract.search:<terms>,from_publication_date:Y-01-01,to_publication_date:Y-12-31,type:article; per-page=<n>; select=...",
        "notes": "Use title_and_abstract.search for precision; add a second query with fulltext.search only if recall is too low.",
    },
    "semantic_scholar": {
        "endpoint": "https://api.semanticscholar.org/graph/v1/paper/search",
        "query_builder": lambda terms, synonym_groups, year_from, year_to, n: _s2(terms, synonym_groups, year_from, year_to, n),
        "syntax": "query=<terms>; year=Y-Y; limit=<n>; fields=title,authors,year,venue,externalIds,abstract,citationCount,publicationTypes",
        "notes": "Unofficial rate limit is tight; back off on 429 and record the failed query rather than dropping it.",
    },
    "arxiv": {
        "endpoint": "http://export.arxiv.org/api/query",
        "query_builder": lambda terms, synonym_groups, year_from, year_to, n: _arxiv(terms, synonym_groups, year_from, year_to, n),
        "syntax": 'search_query=all:"term"+AND+all:"term"+AND+submittedDate:[YYYYMMDD0000+TO+YYYYMMDD2359]; start=0; max_results=<n>',
        "notes": "Preprint server: label results as preprints (not peer reviewed); keep titles/abstracts for screening.",
    },
}


def url_join(terms):
    return " ".join(f'"{t}"' for t in terms) if terms else "*"


def concept_groups(question: str, lexicon: dict, case: dict):
    q = str(question or "")
    groups = []
    concepts = lexicon.get("concepts") or case.get("concepts")
    if isinstance(concepts, list):
        for c in concepts:
            if isinstance(c, dict):
                g = {"label": c.get("label") or c.get("name") or "", "terms": []}
                for k in ("terms", "synonyms", "expansions", "keywords"):
                    if isinstance(c.get(k), list):
                        g["terms"] += [str(x) for x in c[k] if str(x).strip()]
                if c.get("term"):
                    g["terms"].insert(0, str(c["term"]))
                g["terms"] = list(dict.fromkeys(g["terms"]))
                if g["terms"]:
                    groups.append(g)
            elif isinstance(c, str) and c.strip():
                groups.append({"label": c.strip(), "terms": [c.strip()]})
    if groups:
        return groups
    # derive from the question text
    toks = [t for t in re.findall(r"[A-Za-z0-9][A-Za-z0-9\-]+", q.lower()) if len(t) >= 3 and t not in STOP]
    toks = list(dict.fromkeys(toks))
    for t in toks:
        syn = [t]
        if not t.endswith("s"):
            syn.append(t + "s")
        else:
            syn.append(t.rstrip("s"))
        if "-" in t:
            syn.append(t.replace("-", " "))
        for k, vals in lexicon.get("synonyms", {}).items():
            if k.lower() == t and isinstance(vals, list):
                syn += [str(v) for v in vals]
        groups.append({"label": t, "terms": list(dict.fromkeys(syn))})
    # coalesce too many single-term groups into blocks of up to 3? keep each as its own concept,
    # query builder ANDs the groups and ORs the terms within a group.
    return groups[:12]


def load_lexicon(input_dir: Path, case: dict):
    lex = {}
    for p in sorted(input_dir.rglob("*.json")):
        low = p.name.lower()
        if low in ("case.json", "task.md") or p.stat().st_size > 2_000_000:
            continue
        if not re.search(r"synonym|lexicon|term|glossary|expansion|concept|vocab", low):
            continue
        try:
            data = json.loads(p.read_text(encoding="utf-8", errors="replace"))
        except Exception:  # noqa: BLE001
            continue
        if isinstance(data, dict):
            if isinstance(data.get("synonyms"), dict):
                lex.setdefault("synonyms", {}).update(data["synonyms"])
            if isinstance(data.get("concepts"), list):
                lex.setdefault("concepts", []).extend(data["concepts"])
            # flat mapping term -> [synonyms]
            for k, v in data.items():
                if k not in ("synonyms", "concepts") and isinstance(v, list) and all(isinstance(x, str) for x in v):
                    lex.setdefault("synonyms", {}).setdefault(k, []).extend(v)
    # case.json may carry synonyms/expansions/concepts
    for key in ("synonyms", "expansions", "terms", "lexicon"):
        if isinstance(case.get(key), dict):
            for k, v in case[key].items():
                if isinstance(v, list):
                    lex.setdefault("synonyms", {}).setdefault(k, []).extend([str(x) for x in v])
        elif isinstance(case.get(key), list):
            lex.setdefault("concepts", []).extend(case[key])
    if isinstance(case.get("concepts"), list):
        lex.setdefault("concepts", []).extend(case["concepts"])
    return lex


def _all_terms(groups):
    out = []
    for g in groups:
        out += g["terms"]
    return list(dict.fromkeys(out))


def _crossref(terms, groups, yf, yt, n):
    url = "https://api.crossref.org/works?query.bibliographic=" + quote_plus(url_join(terms))
    filt = []
    if yf:
        filt.append(f"from-pub-date:{yf}-01-01")
    if yt:
        filt.append(f"until-pub-date:{yt}-12-31")
    if filt:
        url += "&filter=" + ",".join(filt)
    url += f"&rows={n}&select=DOI,title,author,issued,container-title,volume,issue,page,type,abstract,publisher,URL&mailto=research@example.org"
    return url


def _epmc(terms, groups, yf, yt, n):
    q = " AND ".join("(" + " OR ".join(f'"{t}"' for t in g["terms"][:6]) + ")" for g in groups)
    if yf or yt:
        f = f"FIRST_PDATE:[{yf or 1800}-01-01 TO {yt or 2100}-12-31]"
        q = f"({q}) AND {f}"
    return ("https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=" + quote_plus(q) +
            f"&format=json&pageSize={n}&resultType=core")


def _pubmed(terms, groups, yf, yt, n):
    q = " AND ".join("(" + " OR ".join(f'"{t}"[Title/Abstract]' for t in g["terms"][:6]) + ")" for g in groups)
    if yf or yt:
        q += f' AND ("{yf or 1800}/01/01"[Date - Publication] : "{yt or 2100}/12/31"[Date - Publication])'
    return ("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?db=pubmed&term=" + quote_plus(q) +
            f"&retmax={n}&retmode=json&sort=relevance")


def _openalex(terms, groups, yf, yt, n):
    q = " AND ".join("(" + " OR ".join(f'"{t}"' for t in g["terms"][:6]) + ")" for g in groups)
    filt = [f"title_and_abstract.search:{q}"]
    if yf:
        filt.append(f"from_publication_date:{yf}-01-01")
    if yt:
        filt.append(f"to_publication_date:{yt}-12-31")
    return ("https://api.openalex.org/works?filter=" + quote_plus(",".join(filt)) +
            f"&per-page={n}&select=id,doi,title,display_name,authorships,publication_year,primary_location,biblio,type,abstract_inverted_index,cited_by_count,ids")


def _s2(terms, groups, yf, yt, n):
    q = " AND ".join("(" + " OR ".join(f'"{t}"' for t in g["terms"][:5]) + ")" for g in groups)
    url = "https://api.semanticscholar.org/graph/v1/paper/search?query=" + quote_plus(q) + f"&limit={n}"
    if yf or yt:
        url += f"&year={yf or 1800}-{yt or 2100}"
    url += "&fields=title,authors,year,venue,journal,externalIds,abstract,citationCount,publicationTypes,url"
    return url


def _arxiv(terms, groups, yf, yt, n):
    q = "+AND+".join("(" + "+OR+".join(f"all:{quote_plus(t)}" for t in g["terms"][:4]) + ")" for g in groups)
    url = f"http://export.arxiv.org/api/query?search_query={q}&start=0&max_results={n}"
    if yf or yt:
        url += f"&sortBy=submittedDate&sortOrder=descending"
    return url


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--brief", default="/app/work/case_brief.json")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    inp = Path(args.input)
    work = Path(args.work)
    brief = json.loads(Path(args.brief).read_text(encoding="utf-8"))
    case = {}
    try:
        case = json.loads((inp / "case.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        case = {}
    lex = load_lexicon(inp, case)
    groups = concept_groups(brief.get("research_question", ""), lex, case)
    cons = brief.get("constraints", {})
    yf, yt = cons.get("year_from"), cons.get("year_to")
    max_records = cons.get("max_records") or 100
    n_per_db = max(10, min(int(max_records), 200))
    dbs = brief.get("databases") or []
    if not dbs:
        dbs = ["crossref", "europepmc", "openalex"]
    max_queries = cons.get("max_queries")
    per_db_queries = max(1, (max_queries // max(1, len(dbs))) if max_queries else 2)
    all_terms = _all_terms(groups)
    has_responses = bool(brief.get("response_files"))
    plan = {
        "case_id": brief.get("case_id"),
        "research_question": brief.get("research_question"),
        "concepts": groups,
        "all_terms": all_terms,
        "execution_mode": "stored_responses" if has_responses else "live_retrieval_required",
        "execution_note": (
            "Stored responses/import state are provided: use them as the evidence of what was retrieved; "
            "the plan below records the intended per-database syntax and should be reconciled with query_log.json. "
            "Do not claim live execution you did not perform."
            if has_responses else
            "No stored responses found: execute the requests with the available browser/HTTP tools, record every "
            "request URL/query, timestamp and response (or the exact error) under work/, then run normalize.py. "
            "Never fabricate results for a failed request."),
        "constraints": {"year_from": yf, "year_to": yt, "max_records": max_records,
                        "max_queries": max_queries, "per_db_max_results": n_per_db,
                        "per_db_query_budget": per_db_queries},
        "databases": [],
    }
    for db in dbs:
        key = str(db).lower()
        tpl = DB_QUERY_TEMPLATES.get(key)
        if tpl:
            try:
                url = tpl["query_builder"](all_terms, groups, yf, yt, n_per_db)
            except Exception as exc:  # noqa: BLE001
                url = ""
                plan.setdefault("errors", []).append(f"{db}: {exc}")
            plan["databases"].append({
                "db": key, "endpoint": tpl["endpoint"], "url": url,
                "syntax": tpl["syntax"], "notes": tpl["notes"],
                "query_budget": per_db_queries, "max_results": n_per_db,
                "query_variants": [
                    {"round": 1, "purpose": "core terms (AND between concepts, OR within synonyms)",
                     "query": " AND ".join("(" + " OR ".join(g["terms"][:6]) + ")" for g in groups)},
                    {"round": 2, "purpose": "recall: drop the most restrictive concept / add major synonyms",
                     "query": " OR ".join(f'"{t}"' for t in all_terms[:10])},
                    {"round": 3, "purpose": "precision: exact title phrase + year filter",
                     "query": " ".join(f'"{t}"' for t in all_terms[:5])},
                ],
            })
        else:
            plan["databases"].append({
                "db": key, "endpoint": "(provider-specific; consult the case/resources.yaml)",
                "url": "", "syntax": "(use the provider's documented query syntax)",
                "notes": "Unknown database: apply the same concept-AND / synonym-OR pattern with the provider's syntax; "
                         "record the exact request and response.",
                "query_budget": per_db_queries, "max_results": n_per_db,
                "query_variants": [{"round": 1, "purpose": "core terms",
                                    "query": " AND ".join("(" + " OR ".join(g["terms"][:6]) + ")" for g in groups)}],
            })
    plan["rounds"] = [
        {"round": 1, "goal": "core concepts per database", "stop_rule": "stop when a round adds <5% new unique records"},
        {"round": 2, "goal": "synonym/abbreviation expansion + broader terms", "stop_rule": "stop when new unique records <5 or budget reached"},
        {"round": 3, "goal": "targeted gap-filling from single-db-only works and missed seed references", "stop_rule": "stop when top concepts are covered"},
    ]
    out = Path(args.out) if args.out else work / "query_plan.json"
    out.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"QUERY PLAN mode={plan['execution_mode']} dbs={[d['db'] for d in plan['databases']]} concepts={len(groups)}")
    for d in plan["databases"]:
        print(f"  {d['db']}: budget={d['query_budget']} max_results={d['max_results']} url={d['url'][:160]}")
    print(f"WROTE {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
