#!/usr/bin/env python3
"""Discover claims to verify, output contract and source files.

The audit claims come from /input/claims-to-verify.json (organizer revision v2).
They are QUESTIONS, not authoritative facts. Flexible schema handling:
list | {claims|items|questions|claims_to_verify|audit_claims|records: [...]} |
mapping id -> text/dict. Writes <work>/claims.json and <work>/brief.json.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from srclib import jdump, jload, sha256_file, walk_files

CLAIM_FILE_CANDIDATES = ["claims-to-verify.json", "claims_to_verify.json", "claims.json",
                         "claims-to-audit.json", "audit-claims.json", "questions.json"]
LIST_KEYS = ["claims", "items", "questions", "claims_to_verify", "audit_claims", "records",
             "claimsToVerify", "to_verify", "tasks"]
TEXT_KEYS = ["claim", "text", "statement", "question", "assertion", "claim_text", "query",
             "hypothesis", "content"]
ID_KEYS = ["id", "claim_id", "qid", "key", "identifier", "case_id"]
KEEP_META = ["source", "sources", "paper", "paper_id", "target", "targets", "reference",
             "citation", "citations", "page", "pages", "section", "conditions", "context",
             "scope", "notes", "note", "type", "category", "points"]


def find_claims_file(inp: Path):
    for name in CLAIM_FILE_CANDIDATES:
        if (inp / name).is_file():
            return inp / name
    for p in sorted(inp.rglob("*.json")):
        rel = p.relative_to(inp).as_posix()
        if rel == "case.json" or rel.startswith(("output/", "submission/")):
            continue
        if "claim" in p.name.lower() or "question" in p.name.lower():
            d = jload(p, None)
            if d is not None:
                return p
    return None


def normalize_claims(doc, source_name):
    raw_items = None
    if isinstance(doc, list):
        raw_items = doc
    elif isinstance(doc, dict):
        for k in LIST_KEYS:
            if k in doc and isinstance(doc[k], list):
                raw_items = doc[k]
                break
        if raw_items is None:
            for k in LIST_KEYS:
                if k in doc and isinstance(doc[k], dict):
                    raw_items = []
                    for kk, vv in doc[k].items():
                        if isinstance(vv, dict):
                            vv = dict(vv)
                            vv.setdefault("id", kk)
                        else:
                            vv = {"id": kk, "claim": vv}
                        raw_items.append(vv)
                    break
        if raw_items is None:
            # a single claim object
            if any(k in doc for k in TEXT_KEYS):
                raw_items = [doc]
            else:
                # mapping id -> text
                vals = [v for v in doc.values() if isinstance(v, (str, dict))]
                if vals:
                    raw_items = []
                    for kk, vv in doc.items():
                        if isinstance(vv, dict):
                            vv = dict(vv)
                            vv.setdefault("id", kk)
                        else:
                            vv = {"id": kk, "claim": vv}
                        raw_items.append(vv)
    if not raw_items:
        return []
    out = []
    for i, it in enumerate(raw_items, start=1):
        if isinstance(it, str):
            out.append({"claim_id": f"C{i:02d}", "claim_text": it.strip(), "original_index": i,
                        "constraints": {}, "pre_split": []})
            continue
        if not isinstance(it, dict):
            continue
        cid = None
        for k in ID_KEYS:
            if it.get(k) not in (None, ""):
                cid = str(it[k])
                break
        text = None
        for k in TEXT_KEYS:
            if isinstance(it.get(k), str) and it[k].strip():
                text = it[k].strip()
                break
        if not text:
            # join a list of claim parts
            for k in ("sentences", "parts", "fragments"):
                if isinstance(it.get(k), list) and all(isinstance(x, str) for x in it[k]):
                    text = " ".join(x.strip() for x in it[k])
                    break
        if not text:
            continue
        cid = cid or f"C{i:02d}"
        meta = {k: it[k] for k in KEEP_META if k in it and it[k] not in (None, "")}
        pre = []
        for k in ("subclaims", "sub_claims", "atoms", "subquestions", "parts"):
            if isinstance(it.get(k), list) and it[k] and not all(isinstance(x, str) for x in it[k]):
                for x in it[k]:
                    if isinstance(x, dict):
                        t = next((x[tk] for tk in TEXT_KEYS if isinstance(x.get(tk), str)), None)
                        if t:
                            pre.append({"text": t.strip(), "meta": x})
                    elif isinstance(x, str):
                        pre.append({"text": x.strip()})
        out.append({"claim_id": cid, "claim_text": text, "original_index": i,
                    "constraints": meta, "pre_split": pre, "raw": it})
    # unique ids
    seen, dedup = {}, []
    for c in out:
        cid = c["claim_id"]
        if cid in seen:
            seen[cid] += 1
            c["claim_id"] = f"{cid}-{seen[cid]}"
        else:
            seen[cid] = 1
        dedup.append(c)
    return dedup


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    inp, work = Path(a.input), Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    case = jload(inp / "case.json", {}) or {}
    claims_doc = None
    task = ""
    for name in ("task.md", "TASK.md"):
        if (inp / name).is_file():
            task = (inp / name).read_text(encoding="utf-8", errors="replace")
            break
    cf = find_claims_file(inp)
    claims = []
    claims_source = ""
    if cf:
        doc = jload(cf, None)
        claims_doc = doc if isinstance(doc, dict) else None
        claims = normalize_claims(doc, cf.name)
        claims_source = cf.name
        if not claims:
            claims = normalize_claims(case.get("claims") or case.get("questions") or [], "case.json")
            claims_source = "case.json (fallback; claims file yielded no items)"
    else:
        claims = normalize_claims(case.get("claims") or case.get("questions") or
                                  case.get("claims_to_verify") or [], "case.json")
        claims_source = "case.json" if claims else "NONE"
    files = []
    for p in walk_files(inp):
        rel = p.relative_to(inp).as_posix()
        if rel.startswith(("output/", "submission/")):
            continue
        role = ("claims" if cf and p == cf else
                "task" if rel in {"task.md"} else
                "case_metadata" if rel in {"case.json"} else
                "source")
        files.append({"path": rel, "bytes": p.stat().st_size, "sha256": sha256_file(p)[:16],
                      "role": role,
                      "kind": p.suffix.lower().lstrip(".")})
    contract = case.get("output_contract") if isinstance(case.get("output_contract"), dict) else {}
    case_id = str(case.get("case_id") or case.get("id") or
                  (claims_doc.get("case_id") or claims_doc.get("id") if claims_doc else "") or "")
    if not case_id:
        # derive from claims file or task (recorded honestly)
        basis = (inp / claims_source).read_bytes() if claims_source and (inp / claims_source).is_file() \
            else (task.encode("utf-8") if task else b"")
        import hashlib
        case_id = "CASE-" + hashlib.sha256(basis).hexdigest()[:8]
    payload = {"case_id": case_id, "claims_source": claims_source, "claims": claims,
               "n_claims": len(claims), "n_sources": sum(1 for f in files if f["role"] == "source")}
    jdump(work / "claims.json", payload)
    brief = {
        "input_dir": str(inp), "case_id": case_id, "task_md_chars": len(task),
        "task_md_excerpt": task[:5000], "claims_source": claims_source,
        "n_claims": len(claims), "claim_ids": [c["claim_id"] for c in claims],
        "output_contract": contract, "output_contract_keys": list(contract.keys()),
        "case_keys": sorted(case.keys()) if isinstance(case, dict) else [],
        "files": files,
        "hints": {"target_values": case.get("target_values") or case.get("targets") or [],
                  "questions": case.get("questions") or []},
    }
    jdump(work / "brief.json", brief)
    print("CASE_ID", case_id)
    print("CLAIMS", len(claims), "source", claims_source)
    for c in claims:
        print(f"  {c['claim_id']}: {c['claim_text'][:140]}")
    print("FILES", len(files), "sources", payload["n_sources"])
    print("CONTRACT_KEYS", ", ".join(brief["output_contract_keys"]) or "(none)")
    print("WROTE", work / "claims.json", work / "brief.json")


if __name__ == "__main__":
    main()
