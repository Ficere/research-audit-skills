#!/usr/bin/env python3
"""Build a reviewable curation draft from extracted records + target schema.

Usage:
    python3 scripts/draft_curation.py --work /app/work [--out work/curation.draft.json]

What it does (deterministic, stdlib only):
  1. picks the target table from case_brief (hint or best candidate) and maps
     source fields to target columns with a synonym table + transforms;
  2. clusters records by DOI / PMID / exact title+year+first-author;
     flags suspected duplicates (high title similarity) and same-title
     different-work pairs instead of silently merging them;
  3. reuses an existing target row's primary key when the incoming cluster
     matches it (so re-running updates instead of duplicating);
  4. resolves merged field values by completeness/frequency and records every
     field conflict; compares with the existing target row and records
     target-side conflicts (default: keep target, `apply` false);
  5. emits aliases (doi/pmid/source record ids) for the identity map.

AGENT: read this draft, correct decisions, then save it as work/curation.json.
Never use the draft unreviewed if it contains needs_review / unresolved.
"""
from __future__ import annotations

import argparse
import difflib
import re
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

from common import load_json, norm_key, normalize_space, now_iso, rel, save_json

SYNONYMS = {
    "title": {"title", "titles", "article_title", "article title", "paper_title", "name",
              "题名", "标题", "record_title", "work_title"},
    "authors": {"author", "authors", "creator", "creators", "contributors", "author_list",
                "authors_list", "byline", "作者", "author names", "authorname"},
    "year": {"year", "pub_year", "pubyear", "publication_year", "publication year",
             "publish_year", "年份", "年"},
    "date": {"date", "published", "pub_date", "publication_date", "published_date",
             "issued", "publish_date", "发布日期", "日期"},
    "doi": {"doi", "doi_url", "doiurl", "digital_object_identifier"},
    "pmid": {"pmid", "pubmed_id", "pubmedid"},
    "pmcid": {"pmcid", "pmc_id"},
    "venue": {"journal", "venue", "source", "container_title", "container", "publication",
              "journal_title", "periodical", "期刊", "来源", "刊名"},
    "abstract": {"abstract", "summary", "摘要"},
    "url": {"url", "link", "href", "uri", "fulltext_url", "html_url", "链接"},
    "volume": {"volume", "vol", "卷"},
    "issue": {"issue", "number", "no", "期"},
    "pages": {"pages", "page", "page_range", "pp", "页码"},
    "publisher": {"publisher", "出版者", "出版社"},
    "keywords": {"keywords", "keyword", "tags", "subject", "subjects", "关键词"},
    "language": {"language", "lang", "语言"},
    "type": {"type", "article_type", "kind", "genre", "类型"},
    "id": {"id", "record_id", "identifier", "key", "local_id"},
}

AUTO_FILL_COLS = {
    "source": "source_ids", "source_id": "source_ids", "sources": "source_ids",
    "source_path": "source_paths", "provenance": "source_ids",
    "status": "migrated", "state": "migrated",
}
TIMESTAMP_COLS = {"created_at", "updated_at", "imported_at", "migrated_at", "collected_at",
                  "last_seen", "date_added", "created", "modified"}
AUX_TABLE_RE = re.compile(r"(migration|alias|audit|log|checkpoint|conflict|sqlite_|meta)",
                          re.I)


# ----------------------------------------------------------------- transforms
def norm_doi(v) -> str:
    s = normalize_space(v)
    s = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:\s*)", "", s, flags=re.I)
    m = re.search(r"10\.\d{4,9}/\S+", s)
    s = m.group(0) if m else s
    return s.rstrip(".,;)]}").lower()


def norm_pmid(v) -> str:
    m = re.search(r"\d{3,10}", normalize_space(v))
    return m.group(0) if m else ""


def norm_year(v):
    s = normalize_space(v)
    m = re.search(r"(?:19|20)\d{2}", s)
    if m:
        return int(m.group(0))
    try:
        n = int(float(s))
        if 1500 <= n <= 2100:
            return n
    except (TypeError, ValueError):
        pass
    return None


MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def norm_date(v) -> str:
    s = normalize_space(v)
    if not s:
        return ""
    m = re.match(r"^((?:19|20)\d{2})[-/.](\d{1,2})[-/.](\d{1,2})", s)
    if m:
        return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    m = re.match(r"^(\d{1,2})[-/.](\d{1,2})[-/.]((?:19|20)\d{2})", s)
    if m:
        return f"{int(m.group(3)):04d}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    m = re.match(r"^(\d{1,2})\s+([A-Za-z]{3,})\.?\s+((?:19|20)\d{2})", s)
    if m and m.group(2)[:3].lower() in MONTHS:
        return f"{int(m.group(3)):04d}-{MONTHS[m.group(2)[:3].lower()]:02d}-{int(m.group(1)):02d}"
    m = re.match(r"^([A-Za-z]{3,})\.?\s+(\d{1,2}),?\s+((?:19|20)\d{2})", s)
    if m and m.group(1)[:3].lower() in MONTHS:
        return f"{int(m.group(3)):04d}-{MONTHS[m.group(1)[:3].lower()]:02d}-{int(m.group(2)):02d}"
    m = re.match(r"^((?:19|20)\d{2})[-/.](\d{1,2})", s)
    if m:
        return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}"
    m = re.search(r"(?:19|20)\d{2}", s)
    return m.group(0) if m else s


def norm_authors(v) -> str:
    s = normalize_space(v)
    if not s:
        return ""
    if ";" in s:
        parts = [p.strip() for p in s.split(";") if p.strip()]
    elif " and " in s:
        parts = [p.strip() for p in s.split(" and ") if p.strip()]
    elif "|" in s:
        parts = [p.strip() for p in s.split("|") if p.strip()]
    else:
        parts = [s]
    return "; ".join(parts)


def first_author_surname(authors: str) -> str:
    a = normalize_space(authors)
    if not a:
        return ""
    first = re.split(r"[;|]| and ", a)[0].strip()
    if "," in first:
        return norm_key(first.split(",")[0])
    toks = first.split()
    return norm_key(toks[-1]) if toks else ""


def transform_for(col: str, ctype: str = "") -> tuple[str, callable]:
    c = col.lower()
    if c in ("year", "pub_year", "publication_year"):
        return "year_int", norm_year
    if c in ("date", "published", "pub_date", "publication_date", "issued"):
        return "date_iso", norm_date
    if c == "doi":
        return "doi_norm", norm_doi
    if c == "pmid":
        return "pmid_digits", norm_pmid
    if c in ("title", "article_title", "name"):
        return "whitespace", normalize_space
    if c in ("authors", "author", "creator"):
        return "authors_split", norm_authors
    if c in ("url", "link"):
        return "trim", lambda x: normalize_space(x)
    if c in ("abstract", "summary"):
        return "whitespace", normalize_space
    if c in ("keywords", "tags"):
        return "whitespace", normalize_space
    if ctype.upper() in ("INTEGER", "INT", "REAL", "NUMERIC"):
        def to_num(x):
            s = normalize_space(x)
            try:
                f = float(s)
                return int(f) if f.is_integer() else f
            except ValueError:
                return s
        return "numeric", to_num
    return "trim", lambda x: normalize_space(x)


# ------------------------------------------------------------------ discovery
def pick_target(brief: dict) -> dict:
    raw = brief.get("case_raw") or {}
    hint_table = ""
    if isinstance(raw, dict):
        for k in ("target_table", "table", "record_table", "database_table"):
            if isinstance(raw.get(k), str):
                hint_table = raw[k]
                break
    targets = [t for t in brief.get("targets", []) if t.get("role", "target") == "target"]
    if not targets:
        targets = brief.get("targets", [])
    if not targets:
        return {}
    t = targets[0]
    tables = t.get("tables", [])
    table = None
    if hint_table:
        table = next((x for x in tables if x["name"] == hint_table), None)
    if table is None:
        candidates = [x for x in tables if not AUX_TABLE_RE.search(x["name"])]
        if not candidates:
            candidates = tables
        record_like = [x for x in candidates if re.search(
            r"(record|paper|item|article|reference|library|publication|entry|work)", x["name"], re.I)]
        pool = record_like or candidates
        table = max(pool, key=lambda x: (len(x["columns"]), x.get("rows") or 0))
    alias_table = next((x for x in tables if re.search(r"alias", x["name"], re.I)), None)
    return {
        "db": t["path"], "db_name": Path(t["path"]).name, "table": table,
        "alias_table": alias_table,
    }


def map_fields(cols: list[dict], fields: list[str], target_table: str) -> tuple[list[dict], list[dict]]:
    tcols = {c["name"]: c for c in cols}
    lower_map = {c["name"].lower(): c["name"] for c in cols}
    mapping, auto_fill = [], []
    source_set = set(fields)
    used_targets = {}

    for sf in fields:
        low = sf.lower().strip()
        target, rule, conf = None, "unmapped", "low"
        if low in lower_map:
            target, rule, conf = lower_map[low], "exact_column_name", "high"
        else:
            for std, syns in SYNONYMS.items():
                if low in syns or norm_key(low) in {norm_key(s) for s in syns}:
                    if std in lower_map:
                        target, rule, conf = lower_map[std], f"synonym:{std}", "high"
                        break
                    # find a target column whose name contains the standard token
                    cand = [c for c in cols if re.search(std, c["name"], re.I)]
                    if cand:
                        target, rule, conf = cand[0]["name"], f"synonym:{std}", "medium"
                        break
        if target:
            c = tcols[target]
            tname, fn = transform_for(target, c.get("type", ""))
            entry = {
                "source_field": sf, "target_field": target, "transform": tname,
                "status": "mapped", "confidence": conf, "rule": rule,
                "occurrences": sum(1 for x in fields if x == sf),
                "target_type": c.get("type", ""),
            }
            mapping.append(entry)
            used_targets.setdefault(target, []).append(sf)
        else:
            mapping.append({
                "source_field": sf, "target_field": "", "transform": "",
                "status": "unmappable", "confidence": "low", "rule": "no synonym",
                "occurrences": sum(1 for x in fields if x == sf),
                "target_type": "", "note": "kept in provenance; not written to target",
            })

    # auto-fill contract columns that have no source mapping
    for c in cols:
        name = c["name"].lower()
        non_null_required = bool(c.get("notnull")) and c.get("dflt_value") is None and not c.get("pk")
        if non_null_required and name in ("created_at", "updated_at", "imported_at", "migrated_at"):
            auto_fill.append({"target_field": c["name"], "rule": "run_timestamp", "reason": "NOT NULL timestamp column"})
        elif non_null_required and name in ("status", "state"):
            auto_fill.append({"target_field": c["name"], "rule": "constant:migrated", "reason": "NOT NULL status column"})
        elif non_null_required and name in ("source", "source_id", "sources", "provenance"):
            auto_fill.append({"target_field": c["name"], "rule": "source_ids", "reason": "NOT NULL provenance column"})
    # timestamp / status columns that exist but aren't mapped get filled too (nullable ok)
    mapped_names = {m["target_field"] for m in mapping if m["status"] == "mapped"}
    for c in cols:
        name = c["name"]
        low = name.lower()
        if name in mapped_names or any(a["target_field"] == name for a in auto_fill):
            continue
        if low in TIMESTAMP_COLS:
            auto_fill.append({"target_field": name, "rule": "run_timestamp",
                              "reason": "audit timestamp column"})
        elif low in ("status", "state") and low not in {"status"} or (low == "status" and not any(
                m["source_field"].lower() == "status" for m in mapping)):
            auto_fill.append({"target_field": name, "rule": "constant:migrated",
                              "reason": "status column without a source field"})
        elif low in ("source", "source_id", "sources", "provenance"):
            auto_fill.append({"target_field": name, "rule": "source_ids",
                              "reason": "provenance column without a source field"})
    return mapping, auto_fill


# -------------------------------------------------------------------- clustering
def cluster_records(records: list[dict]) -> list[dict]:
    n = len(records)
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    keys = []
    for r in records:
        raw = r.get("raw", {})
        title = ""
        authors = ""
        year = None
        for k, v in raw.items():
            ek = norm_key(k)
            if ek in ("title", "articletitle", "papertitle", "recordtitle", "工作标题", "题名", "标题") or "title" in ek:
                if not title:
                    title = normalize_space(v)
            elif ek in ("authors", "author", "creator", "creators", "authorlist", "作者"):
                if not authors:
                    authors = normalize_space(v)
            elif ek in ("year", "pubyear", "publicationyear", "publishyear", "年份"):
                if year is None:
                    year = norm_year(v)
            elif ek in ("date", "published", "pubdate"):
                if year is None:
                    year = norm_year(v)
        doi = pmid = ""
        for k, v in raw.items():
            ek = norm_key(k)
            if ek == "doi" or "doi" in ek:
                doi = doi or norm_doi(v)
            if ek in ("pmid", "pubmedid"):
                pmid = pmid or norm_pmid(v)
        keys.append({"title": title, "ntitle": norm_key(title), "authors": authors,
                     "first": first_author_surname(authors), "year": year,
                     "doi": doi, "pmid": pmid})

    by_key = defaultdict(list)
    for i, k in enumerate(keys):
        if k["doi"]:
            by_key["doi:" + k["doi"]].append(i)
        if k["pmid"]:
            by_key["pmid:" + k["pmid"]].append(i)
        if k["ntitle"] and k["year"]:
            # title+year (+ first author when known)
            by_key[f"ty:{k['ntitle']}|{k['year']}"].append(i)
    for key, idxs in by_key.items():
        for i in idxs[1:]:
            if key.startswith("ty:"):
                a, b = keys[idxs[0]], keys[i]
                if a["first"] and b["first"] and a["first"] != b["first"]:
                    continue  # same title/year, different first author -> not merged automatically
                if a["doi"] and b["doi"] and a["doi"] != b["doi"]:
                    continue  # conflicting DOIs -> never merge on title alone
            union(idxs[0], i)

    groups = defaultdict(list)
    for i in range(n):
        groups[find(i)].append(i)

    belief = []
    for root, idxs in groups.items():
        basis = []
        dois = {keys[i]["doi"] for i in idxs if keys[i]["doi"]}
        pmids = {keys[i]["pmid"] for i in idxs if keys[i]["pmid"]}
        if len(dois) == 1 and len(idxs) > 1:
            basis.append("doi")
        if len(pmids) == 1 and len(idxs) > 1:
            basis.append("pmid")
        ty = defaultdict(list)
        for i in idxs:
            if keys[i]["ntitle"] and keys[i]["year"]:
                ty[(keys[i]["ntitle"], keys[i]["year"])].append(i)
        for (t, y), ii in ty.items():
            if len(ii) > 1:
                basis.append("title+year")
        if len(dois) > 1:
            basis.append("CONFLICT:multiple-dois")
        # suspected duplicates inside group vs outside
        suspected = []
        for i in idxs:
            for j in range(n):
                if j in idxs:
                    continue
                a, b = keys[i], keys[j]
                if not a["ntitle"] or not b["ntitle"]:
                    continue
                if a["year"] and b["year"] and a["year"] != b["year"]:
                    continue
                ratio = difflib.SequenceMatcher(None, a["ntitle"], b["ntitle"]).ratio()
                if ratio >= 0.92 and (not a["first"] or not b["first"] or a["first"] == b["first"]):
                    suspected.append({"record_id": records[j]["record_id"],
                                      "similarity": round(ratio, 3),
                                      "title": keys[j]["title"], "year": keys[j]["year"],
                                      "doi_differs": bool(a["doi"] and b["doi"]
                                                          and a["doi"] != b["doi"])})
        belief.append({
            "root": root, "idxs": idxs, "basis": basis,
            "suspected": suspected[:10],
            "keys": {"doi": sorted(dois), "pmid": sorted(pmids)},
        })
    belief.sort(key=lambda g: records[min(g["idxs"], key=lambda i: records[i]["record_id"])]["record_id"])
    return [{"group": g["idxs"], "records": [records[i] for i in g["idxs"]],
             "match_basis": g["basis"], "suspected": g["suspected"], "keys": g["keys"]}
            for g in belief]


# --------------------------------------------------------------- resolve value
def pick_value(values: list, col: str):
    """Choose the most complete/frequent non-empty value; deterministic."""
    vals = [v for v in values if v not in (None, "")]
    if not vals:
        return "", True
    cnt = Counter(str(v) for v in vals)
    if len(cnt) == 1:
        return vals[0], False
    # prefer the longest string when normalized forms are compatible, else frequency then order
    best = sorted(cnt.items(), key=lambda kv: (-kv[1], -len(kv[0]), kv[0]))[0][0]
    for v in vals:
        if str(v) == best:
            return v, True
    return best, True


def existing_pk_lookup(db_path: Path, table: str, pk_col: str, cluster: dict) -> str:
    if not db_path or not db_path.is_file():
        return ""
    try:
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        cols = [r[1] for r in con.execute(f'PRAGMA table_info("{table}")')]
        row = None
        lower = {c.lower(): c for c in cols}
        for k, col in (("doi", lower.get("doi")), ("pmid", lower.get("pmid"))):
            v = cluster["keys"].get(k) or []
            if col and v:
                row = con.execute(f'SELECT "{pk_col}" FROM "{table}" WHERE lower("{col}")=?',
                                  (v[0].lower(),)).fetchone()
                if row:
                    break
        if row is None and "title" in lower and "year" in lower:
            t = next((r for r in cluster["records"] if True), None)
            title = ""
            year = None
            for r in cluster["records"]:
                for kk, vv in r["raw"].items():
                    if "title" in norm_key(kk) and not title:
                        title = normalize_space(vv)
                    if norm_key(kk) in ("year", "pubyear", "publicationyear", "date"):
                        year = year or norm_year(vv)
            if title:
                q = f'SELECT "{pk_col}" FROM "{table}" WHERE lower(trim("{lower["title"]}"))=lower(?)'
                args = [title]
                if year:
                    q += f' AND cast("{lower["year"]}" as text)=?'
                    args.append(str(year))
                row = con.execute(q, args).fetchone()
        con.close()
        return str(row[0]) if row else ""
    except sqlite3.Error:
        return ""


def load_existing_row(db_path: Path, table: str, pk_col: str, pk: str) -> dict | None:
    if not db_path or not db_path.is_file() or not pk:
        return None
    try:
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        con.row_factory = sqlite3.Row
        row = con.execute(f'SELECT * FROM "{table}" WHERE "{pk_col}"=?', (pk,)).fetchone()
        con.close()
        return dict(row) if row else None
    except sqlite3.Error:
        return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    work = Path(a.work)
    brief = load_json(work / "case_brief.json")
    records = load_json(work / "extracted" / "records.json")
    if not brief or records is None:
        raise SystemExit("ERROR: run discover_input.py and extract_sources.py first")

    target = pick_target(brief)
    if not target or not target.get("table"):
        raise SystemExit("ERROR: no SQLite target table found under /input")
    table = target["table"]
    tname = table["name"]
    cols = table["columns"]
    pk_cols = table.get("primary_key") or []
    id_col = pk_cols[0] if pk_cols else (cols[0]["name"] if cols else "id")

    # union of source fields in first-seen order
    field_order, field_count = [], Counter()
    for r in records:
        for k in r["raw"].keys():
            if k not in field_count:
                field_order.append(k)
            field_count[k] += 1
    mapping, auto_fill = map_fields(cols, field_order, tname)
    field_to_target = {m["source_field"]: m for m in mapping if m["status"] == "mapped"}
    # source field -> transform fn
    tfns = {}
    for m in mapping:
        if m["status"] == "mapped":
            c = next(c for c in cols if c["name"] == m["target_field"])
            tfns[m["source_field"]] = transform_for(m["target_field"], c.get("type", ""))[1]

    clusters = cluster_records(records)
    db_path = Path(target["db"]) if target.get("db") else None
    identities, curated, aliases, unresolved = [], [], [], []
    seen_ids = set()

    # reserve existing target keys first so generated ids never collide with them
    existing_pks: set[str] = set()
    if db_path and db_path.is_file():
        try:
            con0 = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
            existing_pks = {str(r[0]) for r in con0.execute(f'SELECT "{id_col}" FROM "{tname}"')}
            con0.close()
        except sqlite3.Error:
            pass
    existing_for = [existing_pk_lookup(db_path, tname, id_col, cl) if db_path else ""
                    for cl in clusters]
    for existing in existing_for:
        if existing:
            seen_ids.add(existing)

    for ci, cl in enumerate(clusters, 1):
        existing = existing_for[ci - 1]
        if existing and existing in existing_pks:
            canonical = existing
        else:
            k = ci
            while f"R{k:03d}" in seen_ids or f"R{k:03d}" in existing_pks:
                k += 1
            canonical = f"R{k:03d}"
            seen_ids.add(canonical)
        rec_ids = [r["record_id"] for r in cl["records"]]

        # gather mapped target values
        values_by_target = defaultdict(list)
        for r in cl["records"]:
            for sf, v in r["raw"].items():
                m = field_to_target.get(sf)
                if not m:
                    continue
                try:
                    nv = tfns[sf](v)
                except Exception:  # noqa: BLE001
                    nv = normalize_space(v)
                values_by_target[m["target_field"]].append((nv, r["record_id"]))

        fields, conflicts = {}, []
        for tcol, pairs in values_by_target.items():
            vals = [p[0] for p in pairs]
            chosen, conflict = pick_value(vals, tcol)
            fields[tcol] = chosen
            if conflict:
                distinct = sorted({str(v) for v in vals if v not in (None, "")})
                # target-side comparison
                conflicts.append({
                    "field": tcol,
                    "values": [{"value": v, "record_id": rid} for v, rid in pairs
                               if v not in (None, "")],
                    "distinct": distinct,
                    "resolved": chosen,
                    "rule": "most_frequent_then_most_complete",
                    "apply": True,
                    "scope": "source",
                })
        # existing target row comparison
        row = load_existing_row(db_path, tname, id_col, canonical)
        if row:
            for tcol, newv in list(fields.items()):
                oldv = row.get(tcol)
                if str(oldv if oldv is not None else "") == str(newv if newv is not None else ""):
                    continue
                conflicts.append({
                    "field": tcol,
                    "values": [{"value": oldv, "record_id": f"target:{canonical}"},
                               {"value": newv, "record_id": ",".join(rec_ids)}],
                    "distinct": sorted({str(oldv), str(newv)}),
                    "resolved": oldv,
                    "incoming": newv,
                    "rule": "keep_target_default",
                    "apply": False,
                    "scope": "target",
                    "note": "default keeps the existing target value; set apply=true and "
                            "resolved=<incoming value> only when the source should win",
                })
                # fields[tcol] intentionally keeps the incoming value: migrate.py compares
                # it with the target row and preserves the target unless apply=true.

        # aliases
        for r in cl["records"]:
            raw = r["raw"]
            aliases.append({"alias": f"record:{r['record_id']}", "canonical_id": canonical,
                            "kind": "source_record"},)
            for kk, vv in raw.items():
                ek = norm_key(kk)
                if ek == "doi" or "doi" in ek:
                    d = norm_doi(vv)
                    if d:
                        aliases.append({"alias": f"doi:{d}", "canonical_id": canonical, "kind": "doi"})
                if ek in ("pmid", "pubmedid"):
                    pm = norm_pmid(vv)
                    if pm:
                        aliases.append({"alias": f"pmid:{pm}", "canonical_id": canonical, "kind": "pmid"})
            t = next((normalize_space(vv) for kk, vv in raw.items() if "title" in norm_key(kk)), "")
            if t:
                yv = next((norm_year(vv) for kk, vv in raw.items()
                           if norm_key(kk) in ("year", "pubyear", "publicationyear", "date")), None)
                aliases.append({"alias": f"titleyear:{norm_key(t)}|{yv or ''}",
                                "canonical_id": canonical, "kind": "title_year"})

        decision = "merge" if len(rec_ids) > 1 else "single"
        basis = cl["match_basis"] or (["unique"] if len(rec_ids) == 1 else [])
        if any(b.startswith("CONFLICT") for b in basis):
            decision = "needs_review"
            unresolved.append({"canonical_id": canonical, "issue": "multiple DOIs in one cluster",
                               "record_ids": rec_ids})
        if cl["suspected"]:
            unresolved.append({"canonical_id": canonical,
                               "issue": "suspected duplicates left outside cluster",
                               "candidates": cl["suspected"]})
        identities.append({
            "cluster_id": f"C{ci}", "canonical_id": canonical, "record_ids": rec_ids,
            "keys": cl["keys"], "match_basis": basis,
            "merge_confidence": "high" if any(b in ("doi", "pmid") for b in basis) else
                               ("medium" if "title+year" in basis else "low"),
            "decision": decision,
            "reason": ("same DOI/PMID" if any(b in ("doi", "pmid") for b in basis) else
                       ("same normalized title+year (and first author)" if "title+year" in basis
                        else "no duplicate signal")),
            "suspected_duplicates": cl["suspected"],
        })
        curated.append({
            "canonical_id": canonical, "record_ids": rec_ids,
            "target_table": tname, "fields": fields,
            "field_conflicts": conflicts,
            "action": "update_if_exists_else_insert",
            "overwrite": False,
        })

    # same-title different-work notes
    tours = defaultdict(list)
    for ci, cl in enumerate(clusters, 1):
        for r in cl["records"]:
            title = next((normalize_space(v) for k, v in r["raw"].items()
                          if "title" in norm_key(k)), "")
            if title:
                tours[norm_key(title)].append((ci, r["record_id"]))
    same_name = [{"title_key": t, "record_ids": [x[1] for x in v],
                  "decision": "keep_separate",
                  "reason": "records share a title but were not merged (year/author/DOI differ)"}
                 for t, v in tours.items() if len({x[0] for x in v}) > 1]

    # dedupe aliases
    uniq, seen = [], set()
    for al in aliases:
        key = (al["alias"], al["canonical_id"])
        if key not in seen:
            seen.add(key)
            uniq.append(al)

    draft = {
        "draft": True,
        "generated_at": now_iso(),
        "case_id": brief.get("case_id", ""),
        "target": {
            "db": target.get("db", ""),
            "db_name": target.get("db_name", ""),
            "table": tname,
            "id_column": id_col,
            "alias_table": (target.get("alias_table") or {}).get("name", ""),
            "alias_columns": [c["name"] for c in (target.get("alias_table") or {}).get("columns", [])],
            "create_missing_tables": True,
        },
        "required_operations": brief.get("operations_detected", []),
        "field_mapping": mapping,
        "auto_fill": auto_fill,
        "identities": identities,
        "records": curated,
        "aliases": uniq,
        "same_name_different_work": same_name,
        "unresolved": unresolved,
        "review_notes": [
            "Check field_mapping: unmappable source fields must stay unmappable or be mapped.",
            "Check identities with decision needs_review / suspected_duplicates.",
            "For target-side conflicts (scope=target) default keeps the existing value; "
            "set apply=true with resolved=incoming only when the source should win.",
            "Then save as work/curation.json (remove the draft flag or leave it; migrate ignores it).",
        ],
    }
    out = Path(a.out) if a.out else work / "curation.draft.json"
    save_json(out, draft)

    print("TARGET:", tname, "| id column:", id_col, "| alias table:",
          draft["target"]["alias_table"] or "(will create record_aliases)")
    print("FIELD MAPPING:", sum(1 for m in mapping if m["status"] == "mapped"), "mapped /",
          len(mapping), "source fields;", len(auto_fill), "auto-fill")
    print("IDENTITIES:", len(identities), "| merged clusters:",
          sum(1 for x in identities if x["decision"] == "merge"),
          "| needs_review:", sum(1 for x in identities if x["decision"] == "needs_review"),
          "| suspected outside clusters:", sum(len(x["suspected_duplicates"]) for x in identities))
    print("ALIASES:", len(uniq), "| unresolved:", len(unresolved),
          "| same-title different-work:", len(same_name))
    print("draft:", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
