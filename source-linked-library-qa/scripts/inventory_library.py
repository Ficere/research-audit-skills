#!/usr/bin/env python3
"""Build the document inventory: hashes, metadata, aliases, administrative
version notes, version graph, duplicate groups, permissions and readability."""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from libqa import (DOC_EXT, TEXT_EXT, extract_text, now_iso, read_json, read_text,  # noqa: E402
                   sha256_file, write_json, write_text)

STATUS_ALIASES = {
    "current": "current", "active": "current", "latest": "current", "approved": "current",
    "authoritative": "current", "current_version": "current", "usable": "current",
    "superseded": "superseded", "obsolete": "superseded", "old": "superseded",
    "replaced": "superseded", "retired": "superseded", "deprecated": "superseded",
    "draft": "draft", "wip": "draft", "working": "draft", "provisional": "draft",
    "archived": "archived", "archive": "archived",
    "restricted": "restricted", "private": "restricted", "no_read": "restricted",
    "embargoed": "restricted", "unknown": "unknown",
}
CONTROL_NAMES = {"case.json", "task.md"}
META_NAME = re.compile(r"(^|/)(metadata|manifest|catalog|library|index)[^/]*\.(json|csv|ya?ml)$", re.I)
VERSION_TOKEN = re.compile(r"[_\-.]((?:v|ver|version)[_\-]?\d+(?:\.\d+)?|draft|final|old|deprecated|archived|copy)(?=[_\-.]|$)", re.I)


def norm_rel(p):
    p = str(p or "").strip().replace("\\", "/")
    for pref in ("/input/", "input/", "./"):
        if p.startswith(pref):
            p = p[len(pref):]
    return p.lstrip("/")


def norm_status(s):
    if s is None:
        return None
    k = str(s).strip().lower().replace(" ", "_").replace("-", "_")
    return STATUS_ALIASES.get(k, k if k else None)


def as_list(v):
    if v is None:
        return []
    if isinstance(v, list):
        return [str(x) for x in v]
    if isinstance(v, str):
        return [x.strip() for x in re.split(r"[;,]", v) if x.strip()]
    return [str(v)]


def norm_entry(e):
    if not isinstance(e, dict):
        return None
    path = None
    for k in ("path", "file", "filename", "location", "relative_path", "href"):
        if e.get(k):
            path = norm_rel(e[k])
            break
    title = e.get("title") or e.get("name")
    if not path and title:
        # try title as filename if it looks like one
        if re.search(r"\.(md|txt|csv|json|pdf|docx|html?|ya?ml)$", str(title), re.I):
            path = norm_rel(title)
    if not path:
        return None
    return {
        "path": path,
        "doc_id": e.get("doc_id") or e.get("id") or e.get("record_id") or e.get("key"),
        "logical_id": e.get("logical_id") or e.get("document_id") or e.get("group") or e.get("family"),
        "title": title, "version": e.get("version"),
        "status": norm_status(e.get("status") or e.get("state") or e.get("lifecycle") or e.get("lifecycle_state")),
        "aliases": as_list(e.get("aliases") or e.get("alias")),
        "supersedes": as_list(e.get("supersedes") or e.get("replaces") or e.get("previous")),
        "superseded_by": as_list(e.get("superseded_by") or e.get("replaced_by") or e.get("next")),
        "permissions": e.get("permissions") or e.get("access") or e.get("restricted"),
        "sha256": e.get("sha256") or e.get("checksum") or e.get("hash"),
        "date": e.get("date") or e.get("updated") or e.get("modified"),
        "raw": e,
    }


def entries_from_obj(obj):
    """Find metadata entries and alias/notes maps in a JSON object."""
    entries, aliases, notes = [], {}, []
    if isinstance(obj, list):
        for x in obj:
            if isinstance(x, dict):
                entries.append(x)
        return entries, aliases, notes
    if isinstance(obj, dict):
        for k, v in obj.items():
            lk = str(k).lower()
            if isinstance(v, list) and v and all(isinstance(x, dict) for x in v) and any(
                    any(pk in x for pk in ("path", "file", "filename", "location")) for x in v):
                entries.extend(v)
            elif lk in ("aliases", "alias_map", "alias") and isinstance(v, dict):
                for a, tgt in v.items():
                    aliases[str(a)] = as_list(tgt)
            elif "version_note" in lk or lk == "notes":
                notes.extend(v if isinstance(v, list) else [v])
            elif isinstance(v, dict):
                e2, a2, n2 = entries_from_obj(v)
                entries.extend(e2)
                aliases.update(a2)
                notes.extend(n2)
        return entries, aliases, notes
    return entries, aliases, notes


def read_csv_entries(path: Path):
    out = []
    with open(path, encoding="utf-8", errors="replace", newline="") as f:
        for row in csv.DictReader(f):
            out.append(row)
    return out


def parse_version_notes(doc_paths, root: Path):
    """Parse administrative version note lines into hints (not silently trusted)."""
    notes = []
    for rel in doc_paths:
        p = root / rel
        txt = read_text(p)
        for i, line in enumerate(txt.splitlines(), 1):
            s = line.strip()
            if not s:
                continue
            low = s.lower()
            if re.search(r"(supersed|replace|obsolete|deprecat|current|authoritative|approved|draft|archiv|alias|renam|restrict| embargo|权限|版本|替代|作废|当前|别名)", low):
                notes.append({"file": rel, "line": i, "locator": f"{rel}#L{i}", "text": s[:400],
                              "mentions_current": bool(re.search(r"current|authoritative|approved|当前|生效", low)),
                              "mentions_superseded": bool(re.search(r"supersed|replace|obsolete|deprecat|archiv|替换|作废", low)),
                              "mentions_alias": "alias" in low or "别名" in s or "->" in s})
    return notes


def apply_notes(notes, docs_by_path, alias_map):
    applied = []
    for n in notes:
        line = n["text"]
        for rel, d in docs_by_path.items():
            base = Path(rel).name
            stem = Path(rel).stem
            if base in line or stem in line:
                if n["mentions_superseded"] and not re.search(r"not\s+(supersed|obsolete|deprecat)", line, re.I):
                    if not d.get("status_meta"):
                        d["status"] = "superseded"
                        d["status_source"] = n["locator"]
                        applied.append({"doc": rel, "status": "superseded", "evidence": n["locator"]})
                elif n["mentions_current"] and not d.get("status_meta"):
                    d["status"] = "current"
                    d["status_source"] = n["locator"]
                    applied.append({"doc": rel, "status": "current", "evidence": n["locator"]})
        m = re.search(r"(?:alias(?:es)?|别名)\s*[:=]?\s*([\w .\-]+?)\s*(?:->|=>|→|:|：)\s*([\w./\-]+)", line, re.I)
        if m:
            alias_map.setdefault(m.group(1).strip(), []).append(norm_rel(m.group(2).strip()))
    return applied


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    root, work = Path(a.input), Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    manifest = read_json(work / "input_manifest.json", {}) or {}
    files = manifest.get("files", [])
    case = read_json(root / "case.json", {}) or {}

    # ---- collect metadata entries ----
    meta_entries, alias_map, meta_notes = [], {}, []
    e, al, nt = entries_from_obj(case)
    meta_entries.extend(e)
    alias_map.update(al)
    meta_notes.extend(nt)
    for mf in manifest.get("metadata_files", []):
        p = root / mf
        if p.suffix.lower() == ".csv":
            meta_entries.extend(read_csv_entries(p))
        elif p.suffix.lower() in (".json", ".yaml", ".yml"):
            obj = read_json(p, None)
            if obj is not None:
                e, al, nt = entries_from_obj(obj)
                meta_entries.extend(e)
                alias_map.update(al)
                meta_notes.extend(nt)

    meta_by_path = {}
    for raw_e in meta_entries:
        ne = norm_entry(raw_e)
        if ne:
            meta_by_path.setdefault(ne["path"], ne)

    version_note_files = list(manifest.get("version_note_files", []))
    version_notes = parse_version_notes(version_note_files, root)

    # ---- docs ----
    docs, issues = [], []
    for f in files:
        rel = f["path"]
        p = root / rel
        name = Path(rel).name
        ext = p.suffix.lower()
        m = meta_by_path.get(rel, {})
        if rel in CONTROL_NAMES:
            kind = "control"
        elif META_NAME.search(rel):
            kind = "metadata"
        elif rel in version_note_files:
            kind = "version_notes"
        else:
            kind = "document"
        readable = bool(f.get("readable"))
        access_reason = None
        perm = m.get("permissions")
        if perm in (True, "restricted", "private", "no_read", "embargoed", "none") or str(perm).lower() in ("restricted", "private", "no_read", "embargoed", "false", "0"):
            readable = False
            access_reason = f"metadata declares restricted access ({perm})"
        if not readable and not access_reason:
            access_reason = "file not readable (permission or missing)"
        # version from filename
        stem = p.stem
        vm = VERSION_TOKEN.search(stem)
        fname_token = vm.group(1).lower() if vm else None
        version = m.get("version") or fname_token or "unspecified"
        base = stem
        if vm:
            base = (stem[:vm.start()] + stem[vm.end():]).strip("_- .") or stem
        logical_id = m.get("logical_id") or f"{str(Path(rel).parent).replace('.', '')}/{base}".strip("/").lower()
        status = m.get("status")
        status_src = "metadata" if status else None
        if status is None and fname_token:
            if fname_token in ("draft",):
                status, status_src = "draft", "filename"
            elif fname_token in ("old", "deprecated"):
                status, status_src = "superseded", "filename"
            elif fname_token in ("archived",):
                status, status_src = "archived", "filename"
        title = m.get("title") or stem
        extraction = {"route": None, "error": None}
        if kind != "control" and readable:
            txt, route, err = extract_text(p)
            extraction = {"route": route, "error": err}
            if ext in TEXT_EXT and txt is not None and title == stem:
                first = next((ln.lstrip("# ").strip() for ln in (txt or "").splitlines() if ln.strip()), None)
                if first:
                    title = first[:200]
        docs.append({
            "doc_id": str(m.get("doc_id") or f"D{len(docs)+1:02d}"),
            "path": rel, "kind": kind, "ext": ext, "bytes": f.get("bytes"),
            "sha256": f.get("sha256"), "title": title, "logical_id": logical_id,
            "version": str(version), "version_status": status or "unknown",
            "status_meta": bool(m.get("status")), "status_source": status_src,
            "aliases": m.get("aliases") or [], "supersedes": m.get("supersedes") or [],
            "superseded_by": m.get("superseded_by") or [], "date": m.get("date"),
            "readable": readable, "access_reason": access_reason,
            "extraction": extraction,
            "metadata_present": bool(m),
        })
        if not readable:
            issues.append({"path": rel, "issue": "unreadable_or_restricted", "reason": access_reason})
        elif extraction.get("error"):
            issues.append({"path": rel, "issue": "extraction_error", "reason": extraction["error"]})

    docs_by_path = {d["path"]: d for d in docs}

    # ---- apply version-note hints where metadata did not decide ----
    applied_notes = apply_notes(version_notes, docs_by_path, alias_map)

    # ---- infer version statuses inside logical groups without any status ----
    groups = {}
    for d in docs:
        if d["kind"] not in ("document", "version_notes"):
            continue
        groups.setdefault(d["logical_id"], []).append(d)
    inferred = []
    for lid, ds in groups.items():
        if any(str(x.get("version_status")) not in ("unknown",) for x in ds):
            continue
        if len(ds) < 2:
            continue
        num = []
        for x in ds:
            mm = re.search(r"(\d+(?:\.\d+)?)", str(x.get("version")))
            num.append((float(mm.group(1)) if mm else -1, x))
        if all(n >= 0 for n, _ in num):
            top = max(num, key=lambda t: t[0])
            for n, x in num:
                if x is top[1]:
                    x["version_status"] = "current_inferred"
                    x["status_source"] = "inferred:highest version in group (verify against version notes)"
                else:
                    x["version_status"] = "superseded_inferred"
                    x["status_source"] = "inferred:lower version in group (verify against version notes)"
                inferred.append({"doc": x["path"], "status": x["version_status"]})
        else:
            for x in ds:
                x["status_source"] = "multiple versions, no metadata/notes status"

    # ---- duplicates by content hash ----
    by_sha = {}
    for d in docs:
        if d["kind"] == "control" or not d["sha256"]:
            continue
        by_sha.setdefault(d["sha256"], []).append(d)
    dup_groups = []
    for sha, ds in by_sha.items():
        if len(ds) < 2:
            continue
        def _copy_pen(x):
            return 1 if re.search(r"(copy|old|backup|dup)", Path(x["path"]).stem, re.I) else 0
        ordered = sorted(ds, key=lambda x: (
            _copy_pen(x), "current" not in str(x.get("version_status")),
            not x.get("metadata_present"), not x.get("readable"), len(x["path"])))
        canonical = ordered[0]
        for x in ordered[1:]:
            x["duplicate_of"] = canonical["path"]
        dup_groups.append({"sha256": sha, "files": [x["path"] for x in ordered],
                           "canonical": canonical["path"], "reason": "identical bytes (sha256)"})
    write_json(work / "duplicate_report.json", {"generated_at": now_iso(), "duplicate_groups": dup_groups})

    # ---- logical groups / version graph ----
    version_graph = {"generated_at": now_iso(), "nodes": [], "edges": [], "alias_map": {},
                     "inferred_statuses": inferred}
    for lid, ds in sorted(groups.items()):
        current = [d["path"] for d in ds if str(d.get("version_status")) == "current" and not d.get("duplicate_of")]
        if not current:
            current = [d["path"] for d in ds if str(d.get("version_status")) == "current_inferred" and not d.get("duplicate_of")]
        node = {"logical_id": lid, "title": next((d["title"] for d in ds if d["kind"] == "document"), None),
                "versions": [{"doc_id": d["doc_id"], "path": d["path"], "title": d["title"],
                              "version": d["version"], "version_status": d["version_status"],
                              "status_source": d.get("status_source"), "sha256": d["sha256"],
                              "readable": d["readable"], "aliases": d.get("aliases", []),
                              "duplicate_of": d.get("duplicate_of")} for d in ds],
                "current_candidates": current,
                "current_confirmed": bool(any(str(d.get("version_status")) == "current" for d in ds))}
        version_graph["nodes"].append(node)
        for d in ds:
            for sup in d.get("supersedes") or []:
                tgt = docs_by_path.get(norm_rel(sup))
                version_graph["edges"].append({"from": d["path"], "to": norm_rel(sup),
                                               "doc_from": d["doc_id"],
                                               "doc_to": tgt["doc_id"] if tgt else None,
                                               "relation": "supersedes",
                                               "evidence": f"{d['path']}#metadata"})
            for nb in d.get("superseded_by") or []:
                version_graph["edges"].append({"from": norm_rel(nb), "to": d["path"],
                                               "doc_from": None, "doc_to": d["doc_id"],
                                               "relation": "supersedes", "evidence": f"{d['path']}#metadata"})
    # alias map -> doc ids
    alias_resolved = {}
    for alias, targets in alias_map.items():
        ids = []
        for t in targets:
            t = norm_rel(t)
            if t in docs_by_path:
                ids.append(docs_by_path[t]["doc_id"])
            else:
                for d in docs:
                    if (d["logical_id"] == t or Path(d["path"]).stem == t
                            or Path(d["path"]).name == t or d["title"] == t):
                        ids.append(d["doc_id"])
        alias_resolved[alias] = {"targets": targets, "doc_ids": ids}
    version_graph["alias_map"] = alias_resolved

    # version notes lines also carry locators into the indexed docs
    for n in version_notes:
        n["doc_id"] = docs_by_path.get(n["file"], {}).get("doc_id")

    status_count = {}
    for d in docs:
        status_count[d["version_status"]] = status_count.get(d["version_status"], 0) + 1
    inv = {
        "generated_at": now_iso(), "case_id": manifest.get("case_id"), "root": str(root),
        "docs": docs, "version_notes": version_notes, "applied_note_hints": applied_notes,
        "alias_map": alias_resolved, "duplicate_groups": dup_groups,
        "issues": issues, "summary": {
            "files": len(files), "documents": sum(1 for d in docs if d["kind"] == "document"),
            "version_note_docs": sum(1 for d in docs if d["kind"] == "version_notes"),
            "metadata_docs": sum(1 for d in docs if d["kind"] == "metadata"),
            "control": sum(1 for d in docs if d["kind"] == "control"),
            "logical_groups": len(groups), "duplicate_groups": len(dup_groups),
            "unreadable": sum(1 for d in docs if not d["readable"]),
            "versions_by_status": status_count,
        },
    }
    write_json(work / "library_inventory.json", inv)
    write_json(work / "version_graph.json", version_graph)
    print("INVENTORY " + json.dumps({
        "summary": inv["summary"], "issues": issues,
        "logical_groups": [{"logical_id": n["logical_id"],
                            "versions": [(v["path"], v["version"], v["version_status"]) for v in n["versions"]],
                            "current": n["current_candidates"]} for n in version_graph["nodes"]][:20],
        "aliases": {k: v["targets"] for k, v in alias_resolved.items()},
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
