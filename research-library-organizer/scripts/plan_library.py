#!/usr/bin/env python3
"""Plan classification, tags, naming, deduplication and version archiving.

Inputs: work/records.json, work/files.json, work/brief.json, work/relations.json
Output: work/plan.json (no files are moved here).

Policies (documented in reference/organization_policy.md):
  * exact duplicates (same sha256) keep one canonical file; the other copies are archived
    under _archive/duplicates/<canonical_file_id>/ and never deleted;
  * same work (DOI or normalized title+first author+year or admin relation) with different
    versions: published > accepted > revised > conference > preprint > thesis > unknown
    is canonical; other versions archived under _archive/versions/<family_id>/;
  * supplements/errata stay as their own categories and keep a relation to the parent work;
  * unreadable/encrypted/scanned files go to _quarantine/ with honest status, keeping any
    metadata recovered from explicit sidecars;
  * admin/metadata files go to _admin/;
  * every final path is unique, sanitized and reversible via the journal.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from srclib import jdump, jload, norm_ws

TYPE_FOLDERS = {
    "journal-article": "articles", "review": "reviews", "preprint": "preprints",
    "supplement": "supplements", "thesis": "theses", "conference": "conference",
    "dataset": "datasets", "erratum": "errata", "book": "books", "other": "other",
}
VERSION_PRIORITY = {"published": 0, "accepted": 1, "revised": 2, "conference": 3, "preprint": 4,
                    "thesis": 5, "dataset": 6, "supplement": 7, "erratum": 8, "unknown": 9}
STOP = set("""a an the of in on at to for from by with without and or but not no is are was were be been
being this that these those it its their they them we our you your he she his her as than then so such into
over under between among across after before during while whereas however also only both each more most less
least had has have does do did can could may might will would should must about above below up down out off
study studies trial trials analysis analyses research paper article results result effect effects review
meta analysis systematic using used use new novel based approach methods method """.split())


def version_of(rec):
    v = rec.get("version") or "unknown"
    t = rec.get("doc_type") or "other"
    if rec["role"] in {"metadata", "admin_notes"}:
        return "admin"
    if v == "unknown":
        if t == "preprint":
            return "preprint"
        if t == "supplement":
            return "supplement"
        if t in {"journal-article", "review"}:
            return "published"
        if t in {"thesis", "conference", "dataset"}:
            return t
    return v


def work_key(rec):
    if rec["role"] in {"metadata", "admin_notes"}:
        return None
    doi = (rec.get("doi") or "").lower().strip()
    if doi:
        return "doi:" + doi
    arx = (rec.get("arxiv_id") or "").lower().strip()
    if arx:
        return "arxiv:" + arx
    title = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", (rec.get("title") or "").lower()).strip()
    if title and len(title) >= 10:
        au = rec.get("authors") or []
        first = ""
        if au:
            a = au[0]
            first = re.split(r"[,\s]+", a.strip())[0].lower() if a else ""
        return f"title:{title}:{first}:{rec.get('year') or 'nd'}"
    return "file:" + rec["file_id"]


def title_norm_key(rec):
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", (rec.get("title") or "").lower()).strip()


def sanitize(s, fallback="x", maxlen=80):
    s = unicodedata.normalize("NFKC", s or "")
    s = s.replace("&", "and")
    s = re.sub(r"[\\/:*?\"<>|#%{}^~`$!@+;=,]+", " ", s)
    s = re.sub(r"[\s_]+", "-", s.strip())
    s = re.sub(r"-{2,}", "-", s).strip("-._ ")
    s = s[:maxlen].strip("-._ ")
    return s or fallback


def slug_words(title, n=6, maxlen=60):
    if not title:
        return "untitled"
    title = norm_ws(title)
    # CJK: take first maxlen chars
    if re.search(r"[\u4e00-\u9fff]", title) and len(re.findall(r"[A-Za-z]", title)) < len(title) / 4:
        return sanitize(title, "untitled", maxlen)
    words = [w for w in re.findall(r"[A-Za-z0-9][A-Za-z0-9'\-]*", title) if w.lower() not in STOP]
    if not words:
        words = re.findall(r"[A-Za-z0-9]+", title)
    return sanitize("-".join(words[:n]), "untitled", maxlen)


def first_author_family(authors):
    if not authors:
        return None
    a = authors[0] if isinstance(authors, list) else str(authors)
    a = norm_ws(a)
    if not a:
        return None
    if "," in a:
        fam = a.split(",", 1)[0]
    else:
        toks = a.split()
        fam = toks[-1] if toks else a
    fam = re.sub(r"[^A-Za-z\u4e00-\u9fff'\-]", "", fam)
    return fam or None


def tags_for(rec):
    srcs = []
    kws = rec.get("keywords") or []
    tags = []
    for k in kws:
        srcs.append("metadata:keywords")
        tags.extend(tag_split(k))
    text = " ".join(x for x in [rec.get("title"), rec.get("abstract")] if x)
    if not tags and text:
        srcs.append("title/abstract terms")
        words = re.findall(r"[A-Za-z][A-Za-z\-]{3,}|[\u4e00-\u9fff]{2,4}", text)
        for w in words:
            lw = w.lower()
            if lw in STOP or len(lw) < 4:
                continue
            tags.append(lw)
    # normalize/merge
    norm = []
    for t in tags:
        t = unicodedata.normalize("NFKC", str(t)).lower().strip(" .,;:()[]{}\"'")
        t = re.sub(r"[\s_]+", "-", t)
        t = re.sub(r"-{2,}", "-", t)
        if len(t) < 3 or t in STOP or re.fullmatch(r"\d+", t):
            continue
        if t.endswith("s") and len(t) > 4 and not t.endswith(("ss", "is", "us", "sis")):
            t = t[:-1]
        if t not in norm:
            norm.append(t)
    # subsumption: drop a tag whose token set is a strict subset of another tag
    tokens = {t: set(t.split("-")) for t in norm}
    keep = []
    for t in norm:
        subsumed = any(t != o and tokens[t] < tokens[o] for o in norm)
        if not subsumed:
            keep.append(t)
    keep = keep[:8]
    return keep, sorted(set(srcs)) or ["none"]


def tag_split(k):
    if isinstance(k, list):
        return [str(x) for x in k]
    return [p for p in re.split(r"[;,|]", str(k)) if p.strip()]


def folder_for(rec, rules, tags):
    scheme = str(rules.get("organize_by") or "type").lower()
    tax = rules.get("taxonomy") or []
    custom = [t for t in tax if t.lower() not in TYPE_FOLDERS and t.lower() not in
              {"journal-article", "preprint", "supplement", "thesis", "conference", "dataset", "review",
               "erratum", "book", "other"}]
    if custom and scheme in {"topic", "subject", "theme", "type"}:
        text = " ".join(x for x in [rec.get("title"), rec.get("abstract"), " ".join(rec.get("keywords") or []),
                                    " ".join(tags)] if x).lower()
        best, score = None, 0
        for c in custom:
            kws = [w for w in re.findall(r"[a-z0-9\u4e00-\u9fff]+", c.lower()) if len(w) > 2]
            s = sum(1 for w in kws if w in text)
            if s > score:
                best, score = c, s
        if best and score >= 1:
            return f"topics/{sanitize(best, 'uncategorized')}"
        return "topics/uncategorized"
    if rec["role"] in {"metadata", "admin_notes"}:
        return "_admin"
    if rec["role"] != "document":
        return "_admin"
    if scheme == "year":
        return f"by-year/{rec.get('year') or 'unknown'}"
    if scheme == "topic":
        return f"topics/{sanitize(tags[0] if tags else 'uncategorized')}"
    if scheme == "journal":
        return f"journals/{sanitize(rec.get('venue') or 'unknown-journal')}"
    if scheme == "project":
        proj = (rec.get("fields", {}).get("project") or {}).get("value") if isinstance(rec.get("fields"), dict) else None
        return f"projects/{sanitize(proj or 'general')}"
    # type
    return TYPE_FOLDERS.get(rec.get("doc_type") or "other", "other")


def make_name(rec, template, version_label=None, fallback_prefix=""):
    t = template or "{first_author}-{year}-{short_title}"
    fam = first_author_family(rec.get("authors")) or "unknown-author"
    year = rec.get("year") or "nd"
    title = rec.get("title") or ""
    short = slug_words(title, 6, 60)
    full_title = sanitize(title or "untitled", "untitled", 80)
    doi = sanitize((rec.get("doi") or "no-doi").replace("/", "_").replace(".", "-"), "no-doi", 60)
    venue = sanitize(rec.get("venue") or "unknown-venue", "unknown-venue", 30)
    typ = rec.get("doc_type") or "other"
    ver = rec.get("version") or "unknown"
    authors = rec.get("authors") or []
    if len(authors) > 2:
        au = f"{fam}-et-al"
    elif len(authors) == 2:
        au = f"{fam}-and-{first_author_family([authors[1]]) or 'coauthor'}"
    else:
        au = fam
    values = {
        "first_author": fam, "author": fam, "authors": au, "year": str(year), "title": full_title,
        "short_title": short, "doi": doi, "venue": venue, "journal": venue, "type": typ,
        "version": ver, "id": rec["file_id"],
    }
    missing = []
    def repl(m):
        k = m.group(1)
        if k not in values:
            return ""
        v = values[k]
        if v in {"", None}:
            missing.append(k)
        return str(v)
    name = re.sub(r"\{([A-Za-z_]+)\}", repl, t)
    name = sanitize(name, f"untitled-{rec['file_id']}", 140)
    if version_label and version_label.lower() not in name.lower():
        name = f"{name}-{version_label}"
    if fallback_prefix and fallback_prefix.lower() not in name.lower():
        name = f"{fallback_prefix}-{name}"
    ext = rec.get("ext") or ""
    if ext and not name.lower().endswith(ext):
        name += ext
    return name, missing


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    work = Path(a.work)
    brief = jload(work / "brief.json", {}) or {}
    rules = brief.get("rules", {}) or {}
    records = (jload(work / "records.json", {}) or {}).get("records", [])
    relations = (jload(work / "relations.json", {}) or {}).get("relations", [])
    by_id = {r["file_id"]: r for r in records}
    template = rules.get("naming_template") or "{first_author}-{year}-{short_title}"
    relations_by_file = {}
    for rel in relations:
        relations_by_file.setdefault(rel["source_file"], []).append(rel)
        relations_by_file.setdefault(rel["target_file"], []).append(rel)

    # ---------------- union-find for work families
    parent = {r["file_id"]: r["file_id"] for r in records}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    # work key grouping (skip admin/metadata/supplements/errata and aliases)
    key_map = {}
    for r in records:
        if r["role"] != "document":
            continue
        if r.get("doc_type") in {"supplement", "erratum"}:
            continue
        k = work_key(r)
        if not k or k.startswith("file:"):
            continue
        if k in key_map:
            union(key_map[k], r["file_id"])
        else:
            key_map[k] = r["file_id"]
    # title+firstauthor+year fallback for records with proper titles but no DOI (only when title >= 15 chars)
    tkey_map = {}
    for r in records:
        if r["role"] != "document" or r.get("doi") or r.get("doc_type") in {"supplement", "erratum"}:
            continue
        tk = title_norm_key(r)
        if len(tk) >= 15 and r.get("year"):
            k = f"{tk}:{r.get('year')}"
            if k in tkey_map:
                union(tkey_map[k], r["file_id"])
            else:
                tkey_map[k] = r["file_id"]
    # admin relations (version families)
    admin_version_links = []
    for rel in relations:
        t = rel["type"]
        s, d = rel["source_file"], rel["target_file"]
        if s not in by_id or d not in by_id:
            continue
        if t in {"published_version_of", "preprint_of", "revised_version_of", "erratum_for"}:
            if by_id[s]["role"] == "document" and by_id[d]["role"] == "document":
                if by_id[s].get("doc_type") != "supplement" and by_id[d].get("doc_type") != "supplement":
                    union(s, d)
                    admin_version_links.append(rel)
        elif t == "alias_of":
            # alias files are the same work if hashes differ? keep relation but do not union
            pass

    def is_archive_candidate(r, fam):
        return r["role"] == "document" and r.get("doc_type") not in {"supplement", "erratum"} and r.get("status") == "ok"

    # ---------------- duplicate groups (sha256)
    dup_groups = []
    sha_groups = {}
    for r in records:
        sha_groups.setdefault(r["sha256"], []).append(r)
    duplicate_of = {}
    for sha, grp in sha_groups.items():
        if len(grp) < 2:
            continue
        # primary: keep the most-canonical version among the group (first by priority, file_id)
        grp_sorted = sorted(grp, key=lambda r: (VERSION_PRIORITY.get(version_of(r), 9), r["file_id"]))
        # prefer file referenced as target of admin relation (e.g. published) if present
        canonical = grp_sorted[0]
        for rel in relations:
            if rel["type"] == "published_version_of" and rel["target_file"] in [g["file_id"] for g in grp]:
                canonical = by_id[rel["target_file"]]
        for g in grp:
            if g["file_id"] != canonical["file_id"]:
                duplicate_of[g["file_id"]] = canonical["file_id"]
        if len(grp) > 1:
            dup_groups.append({"canonical_file_id": canonical["file_id"], "duplicates": [
                g["file_id"] for g in grp if g["file_id"] != canonical["file_id"]],
                "match": "sha256", "sha256": sha[:16],
                "evidence": [g["original_path"] for g in grp]})

    # ---------------- version families
    families = {}
    for r in records:
        if r["role"] != "document" or r.get("doc_type") in {"supplement", "erratum"}:
            continue
        root = find(r["file_id"])
        families.setdefault(root, []).append(r)
    fam_out, fam_of_file = [], {}
    for root, members in families.items():
        # canonical: prefer non-duplicate primary? choose published highest; if duplicates exist keep canonical
        def rank(r):
            v = version_of(r)
            return (VERSION_PRIORITY.get(v, 9), 0 if r["file_id"] not in duplicate_of else 1, r["file_id"])
        ms = sorted(members, key=rank)
        canonical = ms[0]
        # if canonical has duplicate_of, its canonical is better
        if canonical["file_id"] in duplicate_of:
            cand = by_id[duplicate_of[canonical["file_id"]]]
            if cand in members:
                canonical = cand
        fam_id = f"WF-{len(fam_out) + 1:02d}"
        for r in members:
            fam_of_file[r["file_id"]] = fam_id
        relations_in_family = [rel for rel in relations if rel["source_file"] in [m["file_id"] for m in members]
                               and rel["target_file"] in [m["file_id"] for m in members]]
        supps = [r["file_id"] for r in records if r.get("doc_type") == "supplement" and any(
            rel["source_file"] == r["file_id"] and rel["target_file"] in [m["file_id"] for m in members]
            for rel in relations)]
        errata = [r["file_id"] for r in records if r.get("doc_type") == "erratum" and any(
            rel["source_file"] == r["file_id"] and rel["target_file"] in [m["file_id"] for m in members]
            for rel in relations)]
        fam_out.append({"family_id": fam_id, "work_key": work_key(canonical) or f"family:{fam_id}",
                        "canonical_file_id": canonical["file_id"],
                        "title": canonical.get("title"), "doi": canonical.get("doi"),
                        "members": [{"file_id": m["file_id"], "version": version_of(m),
                                     "doc_type": m.get("doc_type"), "original_path": m["original_path"]} for m in ms],
                        "relations": [{"type": rel["type"], "source_file": rel["source_file"],
                                       "target_file": rel["target_file"], "locator": rel["locator"]}
                                      for rel in relations_in_family],
                        "supplements": supps, "errata": errata,
                        "decision": "keep canonical in its category; archive other versions under _archive/versions/"
                                    + fam_id})
    # supplement parent lookup
    supp_parent = {}
    errata_parent = {}
    for rel in relations:
        if rel["type"] == "supplement_to":
            supp_parent[rel["source_file"]] = rel["target_file"]
        if rel["type"] == "erratum_for":
            errata_parent[rel["source_file"]] = rel["target_file"]

    # ---------------- per-record plan
    plan_records = []
    used_paths = {}
    for r in records:
        tags, tag_src = tags_for(r)
        folder = folder_for(r, rules, tags)
        version = version_of(r)
        name, degraded = make_name(r, template)
        # inherit parent work metadata for supplements if missing
        parent_id = supp_parent.get(r["file_id"]) or errata_parent.get(r["file_id"])
        if parent_id and by_id.get(parent_id):
            p = by_id[parent_id]
            inherit = []
            if not r.get("title") and p.get("title"):
                r["title"] = p["title"]
                inherit.append("title")
            if not r.get("authors") and p.get("authors"):
                r["authors"] = p["authors"]
                inherit.append("authors")
            if not r.get("year") and p.get("year"):
                r["year"] = p["year"]
                inherit.append("year")
            if inherit:
                r["inherited_from_parent"] = {"parent_file_id": parent_id, "fields": inherit}
                name, degraded = make_name(r, template, version_label=("supplement" if r.get("doc_type") == "supplement" else "erratum"))
        status = r.get("status", "ok")
        role_final = "document"
        archive_reason = None
        if r["role"] == "metadata":
            folder, role_final = "_admin", "metadata"
            name = sanitize(Path(r["name"]).stem, "metadata", 80) + r["ext"]
        elif r["role"] == "admin_notes":
            folder, role_final = "_admin", "admin_notes"
            name = sanitize(Path(r["name"]).stem, "notes", 80) + r["ext"]
        elif r["role"] != "document":
            folder, role_final = "_admin", r["role"]
            name = sanitize(Path(r["name"]).stem, "file", 80) + r["ext"]
        elif r["file_id"] in duplicate_of:
            canon = by_id[duplicate_of[r["file_id"]]]
            fam = fam_of_file.get(canon["file_id"], "WF-XX")
            folder = f"_archive/duplicates/{sanitize(canon['file_id'] + '-' + (canon.get('title') or 'canonical'), 'canonical', 50)}"
            role_final = "archived_duplicate"
            archive_reason = "sha256 identical to " + canon["file_id"] + " (" + duplicate_of[r["file_id"]] + ")"
            name, _ = make_name(r, template, version_label="duplicate")
        elif r.get("doc_type") in {"supplement", "erratum"}:
            role_final = r.get("doc_type")
            # keep supplement/erratum in its folder; name already includes version label if inherited
            if r.get("doc_type") == "supplement" and "supp" not in name.lower():
                name, _ = make_name(r, template, version_label="supplement")
            if r.get("doc_type") == "erratum" and "errat" not in name.lower() and "corrig" not in name.lower():
                name, _ = make_name(r, template, version_label="erratum")
        elif status != "ok":
            folder = f"_quarantine/{sanitize(folder, 'unknown', 40)}"
            role_final = "quarantined"
            archive_reason = status + (": " + r.get("status_note", "") if r.get("status_note") else "")
        elif fam_of_file.get(r["file_id"]):
            fam = next(f for f in fam_out if f["family_id"] == fam_of_file[r["file_id"]])
            if fam["canonical_file_id"] != r["file_id"]:
                folder = f"_archive/versions/{fam['family_id']}"
                role_final = "archived_version"
                archive_reason = (f"{version} version archived; canonical is {fam['canonical_file_id']} "
                                  f"({version_of(by_id[fam['canonical_file_id']])})")
                if version.lower() not in name.lower() and version not in {"unknown"}:
                    stem, ext = (name[:-len(r["ext"])] if r["ext"] and name.lower().endswith(r["ext"]) else name), r["ext"]
                    name = sanitize(stem, "version", 130) + "-" + version + ext
            else:
                # canonical: add version tag only if it helps distinguish (e.g., only preprint exists)
                pass
        final_path = f"{folder}/{name}"
        # collision check (case-insensitive)
        key = final_path.lower()
        if key in used_paths and used_paths[key] != r["file_id"]:
            stem, ext = (name[:-len(r["ext"])] if r["ext"] and name.lower().endswith(r["ext"]) else name), r["ext"]
            name = sanitize(stem, "file", 120) + "-" + r["sha256"][:8] + ext
            final_path = f"{folder}/{name}"
            key = final_path.lower()
            n = 2
            while key in used_paths and used_paths[key] != r["file_id"]:
                name = sanitize(stem, "file", 120) + "-" + r["sha256"][:8] + f"-{n}" + ext
                final_path = f"{folder}/{name}"
                key = final_path.lower()
                n += 1
        used_paths[key] = r["file_id"]
        action = "move" if final_path != r["original_path"] else "keep"
        pr = {
            "file_id": r["file_id"], "original_path": r["original_path"], "final_path": final_path,
            "action": action, "role_final": role_final, "category": r.get("doc_type") or r["role"],
            "folder": folder, "tags": tags, "tag_sources": tag_src,
            "doc_type": r.get("doc_type"), "version": version, "status": r.get("status"),
            "title": r.get("title"), "authors": r.get("authors"), "year": r.get("year"),
            "venue": r.get("venue"), "doi": r.get("doi"), "arxiv_id": r.get("arxiv_id"),
            "keywords": r.get("keywords"), "aliases": r.get("aliases", []),
            "sha256": r["sha256"], "bytes": r["bytes"],
            "duplicate_of": duplicate_of.get(r["file_id"]),
            "family_id": fam_of_file.get(r["file_id"]),
            "archive_reason": archive_reason,
            "naming_degraded": degraded, "inherited_from_parent": r.get("inherited_from_parent"),
            "field_conflicts": r.get("field_conflicts", []),
            "recovered_fields": r.get("recovered_fields", []),
            "reason": ("admin/metadata file kept for provenance" if role_final in {"metadata", "admin_notes"} else
                       "exact duplicate archived (never deleted)" if role_final == "archived_duplicate" else
                       "non-canonical version archived; canonical kept" if role_final == "archived_version" else
                       "unreadable file quarantined with recovered metadata" if role_final == "quarantined" else
                       f"classified as {r.get('doc_type')} by {rules.get('organize_by', 'type')}; named by template"),
        }
        plan_records.append(pr)
    plan = {
        "case_id": brief.get("case_id"), "library_dir": brief.get("library_dir"),
        "rules": {"naming_template": template, "organize_by": rules.get("organize_by"),
                  "taxonomy": rules.get("taxonomy"), "archive_dir": rules.get("archive_dir", "_archive"),
                  "execute": rules.get("execute", True)},
        "n_records": len(plan_records), "n_documents": sum(1 for r in plan_records if r["role_final"] == "document"),
        "n_archived_duplicates": sum(1 for r in plan_records if r["role_final"] == "archived_duplicate"),
        "n_archived_versions": sum(1 for r in plan_records if r["role_final"] == "archived_version"),
        "n_supplements": sum(1 for r in plan_records if r["role_final"] == "supplement"),
        "n_quarantined": sum(1 for r in plan_records if r["role_final"] == "quarantined"),
        "n_admin": sum(1 for r in plan_records if r["role_final"] in {"metadata", "admin_notes"}),
        "records": plan_records, "duplicate_groups": dup_groups, "version_families": fam_out,
        "relations": relations, "aliases": (jload(work / "aliases.json", {}) or {}).get("aliases", {}),
        "note": "Plan is deterministic: unique final paths, never deletes; archives duplicates/versions; applies only to "
                "a working copy under /app/output/library; reversible via _journal.json.",
    }
    jdump(work / "plan.json", plan)
    print(f"PLAN records={len(plan_records)} docs={plan['n_documents']} duplicates={plan['n_archived_duplicates']} "
          f"versions={plan['n_archived_versions']} supplements={plan['n_supplements']} quarantine={plan['n_quarantined']} admin={plan['n_admin']}")
    for r in plan_records:
        print(f"  {r['file_id']} {r['role_final']:18} {r['original_path']} -> {r['final_path']}  tags={r['tags'][:4]}")
    print("WROTE", work / "plan.json")


if __name__ == "__main__":
    main()
