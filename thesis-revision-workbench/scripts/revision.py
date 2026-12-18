#!/usr/bin/env python3
"""revision.py — deterministic local revision workflow for long manuscripts.

Commands (all state lives in <work>/revision/):
  import    parse the supplied manuscript into stable paragraph blocks + receipt + v001
  propose   propose one editorial annotation on a work-order target (verified exact quotes)
  accept    individually accept a proposed change (new version)
  reject    individually reject a proposed change (new version, manuscript unchanged)
  reapply   re-accept a change after a rollback (alias of accept, recorded as reapply)
  compare   block/annotation diff between two versions
  rollback  restore a previous version's content as a new version (auditable)
  status    current state summary
  verify    snapshot/state integrity check
  fault-demo  run deliberate invalid operations and record unchanged-state receipts

All validation failures exit 2 with a JSON error and leave every file byte-identical.
Only the Python standard library is used.
"""
from __future__ import annotations

import argparse
import copy
import difflib
import json
import os
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mslib  # noqa: E402

SCHEMA = "thesis-revision-workbench/v1"


class OpError(Exception):
    def __init__(self, code, message, detail=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.detail = detail or {}


def fail(code, message, detail=None):
    raise OpError(code, message, detail)


def rev_dir(work):
    return Path(work) / "revision"


def load_state(work):
    p = rev_dir(work) / "state.json"
    state = mslib.read_json(p)
    if not isinstance(state, dict) or state.get("schema") != SCHEMA:
        fail("E_NO_WORKSPACE", "No revision workspace found; run `import` first.", {"state": str(p)})
    return state


def load_snapshot(work, version):
    p = rev_dir(work) / "versions" / f"{version}.json"
    snap = mslib.read_json(p)
    if not isinstance(snap, dict):
        fail("E_VERSION_NOT_FOUND", f"Version {version} does not exist.", {"version": version})
    return snap


def canon_sha(obj):
    return mslib.sha256_text(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")))


def save_version(state, work, blocks, changes, op, meta=None):
    """Append a new snapshot for the given content (never mutates on validation errors)."""
    counters = state.setdefault("counters", {"version": 0, "change": 0})
    counters["version"] = int(counters.get("version", 0)) + 1
    vid = f"v{counters['version']:03d}"
    parent = state.get("current_version")
    snap = {
        "schema": SCHEMA,
        "version": vid,
        "case_id": state.get("case_id"),
        "parent": parent,
        "op": op,
        "created_at": mslib.now_iso(),
        "blocks": copy.deepcopy(blocks),
        "changes": copy.deepcopy(changes),
        "target_map": state.get("target_map", {}),
        "content_sha256": canon_sha({"blocks": blocks, "changes": changes}),
    }
    if meta:
        snap["meta"] = meta
    vpath = rev_dir(work) / "versions" / f"{vid}.json"
    mslib.write_json(vpath, snap)
    entry = {
        "id": vid,
        "parent": parent,
        "op": op,
        "created_at": snap["created_at"],
        "snapshot": f"versions/{vid}.json",
        "sha256": snap["content_sha256"],
    }
    if meta:
        entry["meta"] = meta
    state.setdefault("versions", []).append(entry)
    state["current_version"] = vid
    state["changes"] = copy.deepcopy(changes)
    return vid, snap


def persist(state, work, blocks=None):
    """Write state.json atomically (the single commit point of every mutating command)."""
    if blocks is not None:
        mslib.write_json(rev_dir(work) / "manuscript.json", {"blocks": blocks, "case_id": state.get("case_id")})
    tmp = rev_dir(work) / "state.json.tmp"
    mslib.write_json(tmp, state)
    os.replace(tmp, rev_dir(work) / "state.json")


def cmd_import(a):
    work = Path(a.work)
    input_dir = Path(a.input)
    work.mkdir(parents=True, exist_ok=True)
    rdir = rev_dir(work)
    if (rdir / "state.json").exists() and not a.reset:
        fail("E_WORKSPACE_EXISTS", "Workspace already exists; pass --reset to rebuild it.", {"dir": str(rdir)})
    if a.reset and rdir.exists():
        # delete only the revision workspace we own
        if rdir.name != "revision":
            fail("E_SAFETY", "Refusing to reset a non-revision directory.")
        shutil.rmtree(rdir)
    rdir.mkdir(parents=True, exist_ok=True)
    (rdir / "versions").mkdir(exist_ok=True)

    facts = mslib.read_json(work / "case_facts.json", {}) or {}
    case = mslib.read_json(input_dir / "case.json", {}) or {}
    if not facts:
        facts = {"case_id": case.get("case_id", "UNKNOWN"), "target_ids": [], "manuscript_files": [], "workorder": {}}
        facts["target_ids"] = case.get("target_ids") or []
    case_id = facts.get("case_id") or case.get("case_id") or "UNKNOWN"
    workorder = facts.get("workorder") or case.get("organizer_edit_workorder") or {}
    target_ids = list(facts.get("target_ids") or workorder.get("target_ids") or [])

    if a.manuscripts:
        ms_files = [Path(p) if Path(p).is_absolute() else input_dir / p for p in a.manuscripts.split(",") if p.strip()]
        discovery = "cli"
    else:
        ms_files = [input_dir / rel for rel in (facts.get("manuscript_files") or [])]
        discovery = facts.get("manuscript_discovery", "case_facts")
    ms_files = [p for p in ms_files if p.exists() and p.is_file()]
    if not ms_files:
        fail("E_NO_MANUSCRIPT", "No manuscript file found. Run read_case.py, then pass --manuscripts.", {"input": str(input_dir)})

    all_blocks = []
    file_records = []
    for p in ms_files:
        doc = mslib.extract_document(p)
        if doc["no_text_layer"]:
            file_records.append({"path": str(p), "format": doc["format"], "sha256": mslib.sha256_file(p),
                                 "engine": doc["engine"], "no_text_layer": True, "blocks": 0})
            continue
        blocks = mslib.parse_blocks(doc["text"], source_file=str(p))
        prefix = re.sub(r"[^A-Za-z0-9]+", "-", p.stem)[:12].upper() + "-"
        for b in blocks:
            if any(x["id"] == b["id"] for x in all_blocks):
                b["id"] = prefix + b["id"]
            b["source_sha256"] = mslib.sha256_file(p)
        all_blocks.extend(blocks)
        file_records.append({"path": str(p), "format": doc["format"], "sha256": mslib.sha256_file(p),
                             "engine": doc["engine"], "no_text_layer": False, "blocks": len(blocks)})
    if not all_blocks:
        fail("E_EMPTY_MANUSCRIPT", "All manuscript files yielded zero text blocks (scanned PDF?). OCR is needed; do not fabricate text.", {"files": file_records})

    # resolve workorder targets
    target_map = {}
    resolution = {}
    explicit = {}
    if a.target_map:
        tm = mslib.read_json(a.target_map, {}) or {}
        if "target_map" in tm and isinstance(tm["target_map"], dict):
            tm = tm["target_map"]
        explicit = {str(k): str(v) for k, v in tm.items()}
    ids = {b["id"] for b in all_blocks}
    for tid in target_ids:
        if tid in explicit:
            if explicit[tid] in ids:
                target_map[tid] = explicit[tid]
                resolution[tid] = {"method": "explicit_map", "block_id": explicit[tid]}
            else:
                resolution[tid] = {"method": "unresolved", "reason": "explicit map points to unknown block"}
        elif tid in ids:
            target_map[tid] = tid
            resolution[tid] = {"method": "exact_id", "block_id": tid}
        else:
            hits = [b for b in all_blocks if tid in b["text"]]
            if len(hits) == 1:
                target_map[tid] = hits[0]["id"]
                resolution[tid] = {"method": "occurrence_in_block", "block_id": hits[0]["id"]}
            else:
                resolution[tid] = {"method": "unresolved", "reason": f"{len(hits)} candidate blocks contain the id"}

    # safety: manuscript files must not be overwritten; we work from copies in work/
    state = {
        "schema": SCHEMA,
        "case_id": case_id,
        "workorder_id": workorder.get("id") or case.get("workorder_id") or "",
        "target_ids": target_ids,
        "target_map": target_map,
        "target_resolution": resolution,
        "current_version": None,
        "versions": [],
        "changes": [],
        "faults": [],
        "counters": {"version": 0, "change": 0},
        "created_at": mslib.now_iso(),
        "input_dir": str(input_dir.resolve()),
    }
    vid, snap = save_version(state, work, all_blocks, [], "import", {"files": [f["path"] for f in file_records]})
    persist(state, work, all_blocks)
    receipt = {
        "kind": "import_receipt",
        "case_id": case_id,
        "workorder_id": state["workorder_id"],
        "input_dir": str(input_dir),
        "manuscript_files": file_records,
        "manuscript_discovery": discovery,
        "blocks": len(all_blocks),
        "headings": sum(1 for b in all_blocks if b["kind"] == "heading"),
        "target_ids": target_ids,
        "target_map": target_map,
        "target_resolution": resolution,
        "version": vid,
        "created_at": mslib.now_iso(),
    }
    mslib.write_json(rdir / "import_receipt.json", receipt)
    print("IMPORT " + json.dumps({"ok": True, "version": vid, "blocks": len(all_blocks), "targets_resolved": len(target_map),
                                  "targets_total": len(target_ids), "unresolved": [k for k, v in resolution.items() if v["method"] == "unresolved"],
                                  "files": [f["path"] for f in file_records]}, ensure_ascii=False))
    return 0


def _current(work):
    state = load_state(work)
    snap = load_snapshot(work, state["current_version"])
    return state, snap


def _resolve_target(state, blocks, target):
    """Resolve an organizer target id or block id to (target_id, block_id)."""
    target_ids = state.get("target_ids") or []
    tmap = state.get("target_map") or {}
    if target in tmap:
        return target, tmap[target]
    ids = {b["id"] for b in blocks}
    if target in ids:
        if target_ids and target not in target_ids:
            # a block id: allow only if it is the mapped block of a target
            rev = {v: k for k, v in tmap.items()}
            if target in rev:
                return rev[target], target
            fail("E_TARGET_OUT_OF_SCOPE", f"Block {target} is not a work-order target.", {"target": target, "target_ids": target_ids})
        return target, target
    fail("E_TARGET_NOT_FOUND", f"Target {target} was not found.", {"target": target, "target_ids": target_ids, "known_blocks": len(ids)})


def _parse_evidence(args, blocks):
    bmap = {b["id"]: b for b in blocks}
    raw = []
    if args.evidence_file:
        data = mslib.read_json(args.evidence_file)
        if isinstance(data, dict) and "evidence" in data:
            data = data["evidence"]
        if not isinstance(data, list):
            fail("E_BAD_EVIDENCE", "evidence-file must contain a JSON list of {block_id, quote}.")
        raw.extend(data)
    for spec in args.evidence or []:
        if "::" not in spec:
            fail("E_BAD_EVIDENCE", "Each --evidence must be BLOCK_ID::EXACT_QUOTE.", {"spec": spec})
        bid, quote = spec.split("::", 1)
        raw.append({"block_id": bid.strip(), "quote": quote.strip()})
    if not raw:
        fail("E_EVIDENCE_REQUIRED", "At least one verified source quote is required (--evidence BLOCK::QUOTE or --evidence-file).")
    out = []
    for ev in raw:
        if not isinstance(ev, dict):
            fail("E_BAD_EVIDENCE", "Evidence items must be objects with block_id and quote.")
        bid = str(ev.get("block_id", "")).strip()
        quote = str(ev.get("quote", "")).strip()
        if bid not in bmap:
            fail("E_EVIDENCE_BLOCK_NOT_FOUND", f"Evidence block {bid} not found.", {"block_id": bid})
        if not quote:
            fail("E_EVIDENCE_QUOTE_EMPTY", "Empty evidence quote.", {"block_id": bid})
        if not mslib.quote_in_text(quote, bmap[bid]["text"]):
            fail("E_EVIDENCE_QUOTE_NOT_FOUND", "The quote is not an exact substring (whitespace/unicode-normalized) of the cited block.",
                 {"block_id": bid, "quote": quote[:200]})
        out.append({
            "block_id": bid,
            "quote": quote,
            "quote_sha256": mslib.sha256_text(mslib.norm_quote(quote)),
            "verified": True,
            "locator": {"block_id": bid, "block_order": bmap[bid]["order"], "section": bmap[bid].get("section", "")},
        })
    return out


def cmd_propose(a):
    work = Path(a.work)
    state, snap = _current(work)
    blocks = snap["blocks"]
    changes = copy.deepcopy(snap["changes"])
    target_id, block_id = _resolve_target(state, blocks, a.target)
    text = a.text or ""
    if a.text_file:
        text = Path(a.text_file).read_text(encoding="utf-8", errors="replace")
    text = text.strip()
    if not text:
        fail("E_EMPTY_ANNOTATION", "Annotation text is empty (use --text-file or --text).")
    if len(text) < 30:
        fail("E_ANNOTATION_TOO_SHORT", "Annotation must be substantive (>= 30 characters) and explain a condition, limitation, or traceable clarification.", {"chars": len(text)})
    if len(text) > 6000:
        fail("E_ANNOTATION_TOO_LONG", "Annotation exceeds 6000 characters; split it or move detail into a reference.", {"chars": len(text)})
    if re.search(r"\b(TODO|TBD|FIXME|PLACEHOLDER)\b", text, re.I):
        fail("E_PLACEHOLDER_TEXT", "Annotation contains a placeholder marker.")
    # one open/accepted annotation per target block
    for c in changes:
        if c.get("target_block_id") == block_id and c.get("status") in ("proposed", "accepted"):
            fail("E_TARGET_BUSY", f"Target {target_id} already has an open/accepted change ({c['id']}); reject or roll it back first.",
                 {"change_id": c.get("id"), "status": c.get("status")})
    evidence = _parse_evidence(a, blocks)
    # scope check: do not annotate outside the work order
    target_ids = state.get("target_ids") or []
    if target_ids and target_id not in target_ids:
        fail("E_TARGET_OUT_OF_SCOPE", f"{target_id} is not listed in the work order targets.", {"target": target_id})
    counters = state.setdefault("counters", {"version": 0, "change": 0})
    counters["change"] = int(counters.get("change", 0)) + 1
    cid = f"CHG-{counters['change']:03d}"
    change = {
        "id": cid,
        "type": a.kind,
        "target_id": target_id,
        "target_block_id": block_id,
        "target_section": next((b.get("section", "") for b in blocks if b["id"] == block_id), ""),
        "annotation": text,
        "rationale": (a.rationale or "").strip(),
        "evidence": evidence,
        "status": "proposed",
        "created_at": mslib.now_iso(),
        "created_by": a.created_by,
        "decided_at": None,
        "decided_by": None,
        "decision_reason": None,
        "history": [{"at": mslib.now_iso(), "op": "propose", "by": a.created_by}],
        "labels": ["editorial", "not-original-source"],
    }
    changes.append(change)
    vid, snap2 = save_version(state, work, blocks, changes, "propose", {"change_id": cid, "target": target_id})
    persist(state, work, blocks)
    print("PROPOSE " + json.dumps({"ok": True, "change_id": cid, "target": target_id, "block_id": block_id,
                                   "evidence": len(evidence), "version": vid}, ensure_ascii=False))
    return 0


def _find_change(changes, cid):
    for i, c in enumerate(changes):
        if c.get("id") == cid:
            return i, c
    fail("E_CHANGE_NOT_FOUND", f"Change {cid} does not exist.", {"change_id": cid})


def _decide(a, decision, op):
    work = Path(a.work)
    state, snap = _current(work)
    blocks = snap["blocks"]
    changes = copy.deepcopy(snap["changes"])
    cid = a.id
    i, c = _find_change(changes, cid)
    if c["status"] != "proposed":
        fail("E_INVALID_STATE", f"Change {cid} is {c['status']}; only proposed changes can be {decision}.", {"change_id": cid, "status": c["status"]})
    if decision == "accepted":
        c["status"] = "accepted"
    else:
        c["status"] = "rejected"
    c["decided_at"] = mslib.now_iso()
    c["decided_by"] = a.by
    c["decision_reason"] = (getattr(a, "reason", None) or "").strip() or None
    c["history"].append({"at": c["decided_at"], "op": op, "by": a.by, "reason": c["decision_reason"]})
    vid, snap2 = save_version(state, work, blocks, changes, op, {"change_id": cid, "target": c["target_id"]})
    persist(state, work, blocks)
    print(json.dumps({"ok": True, "op": op, "change_id": cid, "status": c["status"], "version": vid}, ensure_ascii=False))
    return 0


def cmd_accept(a):
    return _decide(a, "accepted", "accept")


def cmd_reapply(a):
    return _decide(a, "accepted", "reapply")


def cmd_reject(a):
    return _decide(a, "rejected", "reject")


def _render(blocks, changes):
    accepted = [c for c in changes if c["status"] == "accepted"]
    by_block = {}
    for c in accepted:
        by_block.setdefault(c["target_block_id"], []).append({"change_id": c["id"], "text": c["annotation"], "evidence": c["evidence"]})
    return mslib.blocks_to_markdown(blocks, by_block)


def cmd_compare(a):
    work = Path(a.work)
    state = load_state(work)
    frm = a.frm or "v001"
    to = a.to or state["current_version"]
    s1 = load_snapshot(work, frm)
    s2 = load_snapshot(work, to)
    b1 = {b["id"]: b for b in s1["blocks"]}
    b2 = {b["id"]: b for b in s2["blocks"]}
    blocks_changed = []
    for bid in sorted(set(b1) | set(b2), key=lambda x: (b1.get(x, b2.get(x, {})).get("order", 0), x)):
        if bid not in b1:
            blocks_changed.append({"block_id": bid, "change": "added"})
        elif bid not in b2:
            blocks_changed.append({"block_id": bid, "change": "removed"})
        elif b1[bid]["text"] != b2[bid]["text"]:
            blocks_changed.append({"block_id": bid, "change": "modified"})
    c1 = {c["id"]: c for c in s1["changes"]}
    c2 = {c["id"]: c for c in s2["changes"]}
    added = [cid for cid in c2 if cid not in c1]
    status_delta = []
    for cid, c in c2.items():
        if cid in c1 and c1[cid]["status"] != c["status"]:
            status_delta.append({"change_id": cid, "from": c1[cid]["status"], "to": c["status"], "target": c.get("target_id")})
    ann_added = [c["id"] for c in s2["changes"] if c["status"] == "accepted" and (c["id"] not in c1 or c1[c["id"]]["status"] != "accepted")]
    ann_removed = [c["id"] for c in s1["changes"] if c["status"] == "accepted" and (c["id"] not in c2 or c2[c["id"]]["status"] != "accepted")]
    md1 = _render(s1["blocks"], s1["changes"]).splitlines()
    md2 = _render(s2["blocks"], s2["changes"]).splitlines()
    udiff = list(difflib.unified_diff(md1, md2, fromfile=frm, tofile=to, lineterm="", n=2))
    result = {
        "from": frm,
        "to": to,
        "blocks_added": [x for x in blocks_changed if x["change"] == "added"],
        "blocks_removed": [x for x in blocks_changed if x["change"] == "removed"],
        "blocks_modified": [x for x in blocks_changed if x["change"] == "modified"],
        "changes_added": added,
        "change_status_delta": status_delta,
        "annotations_added": sorted(ann_added),
        "annotations_removed": sorted(ann_removed),
        "manuscript_changed": _render(s1["blocks"], s1["changes"]) != _render(s2["blocks"], s2["changes"]),
        "unified_diff": udiff,
    }
    if a.out:
        lines = [f"# Version comparison {frm} → {to}", ""]
        lines.append(f"- blocks modified: {len(result['blocks_modified'])}; added: {len(result['blocks_added'])}; removed: {len(result['blocks_removed'])}")
        lines.append(f"- annotations added: {', '.join(result['annotations_added']) or 'none'}; removed: {', '.join(result['annotations_removed']) or 'none'}")
        lines.append(f"- manuscript_changed: {result['manuscript_changed']}")
        lines.append("")
        lines.append("```diff")
        lines.extend(udiff or ["(no manuscript text difference)"])
        lines.append("```")
        mslib.write_text(a.out, "\n".join(lines) + "\n")
    if a.json_out:
        mslib.write_json(a.json_out, result)
    print(json.dumps({k: v for k, v in result.items() if k != "unified_diff"}, ensure_ascii=False))
    return 0


def cmd_rollback(a):
    work = Path(a.work)
    state, snap = _current(work)
    versions = {v["id"]: v for v in state.get("versions", [])}
    if a.to not in versions:
        fail("E_VERSION_NOT_FOUND", f"Version {a.to} does not exist.", {"version": a.to, "versions": list(versions)})
    if a.to == state["current_version"]:
        fail("E_ROLLBACK_NOOP", f"Already at {a.to}; rolling back requires an older version.", {"version": a.to})
    target_snap = load_snapshot(work, a.to)
    blocks = copy.deepcopy(target_snap["blocks"])
    changes = copy.deepcopy(target_snap["changes"])
    # keep counters monotonic; never delete change records or versions
    vid, snap2 = save_version(state, work, blocks, changes, "rollback", {"to": a.to, "reason": (a.reason or "").strip()})
    persist(state, work, blocks)
    print(json.dumps({"ok": True, "op": "rollback", "to": a.to, "new_version": vid,
                      "accepted": [c["id"] for c in changes if c["status"] == "accepted"],
                      "proposed": [c["id"] for c in changes if c["status"] == "proposed"]}, ensure_ascii=False))
    return 0


def cmd_status(a):
    work = Path(a.work)
    state, snap = _current(work)
    changes = snap["changes"]
    accepted = [c for c in changes if c["status"] == "accepted"]
    proposed = [c for c in changes if c["status"] == "proposed"]
    rejected = [c for c in changes if c["status"] == "rejected"]
    targets = state.get("target_ids") or []
    covered = sorted({c["target_id"] for c in accepted})
    summary = {
        "ok": True,
        "case_id": state.get("case_id"),
        "current_version": state["current_version"],
        "versions": [v["id"] for v in state.get("versions", [])],
        "blocks": len(snap["blocks"]),
        "targets": targets,
        "targets_covered": covered,
        "targets_uncovered": [t for t in targets if t not in covered],
        "accepted": [c["id"] for c in accepted],
        "proposed": [c["id"] for c in proposed],
        "rejected": [c["id"] for c in rejected],
        "accepted_by_target": {c["target_id"]: c["id"] for c in accepted},
    }
    if a.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print("STATUS " + json.dumps(summary, ensure_ascii=False))
    return 0


def cmd_verify(a):
    work = Path(a.work)
    state = load_state(work)
    problems = []
    if state.get("current_version") not in {v["id"] for v in state.get("versions", [])}:
        problems.append("current_version_missing")
    for v in state.get("versions", []):
        p = rev_dir(work) / v["snapshot"]
        snap = mslib.read_json(p)
        if not isinstance(snap, dict):
            problems.append(f"{v['id']}:snapshot_missing")
            continue
        sha = canon_sha({"blocks": snap["blocks"], "changes": snap["changes"]})
        if sha != v.get("sha256"):
            problems.append(f"{v['id']}:sha_mismatch")
    print(json.dumps({"ok": not problems, "problems": problems, "versions": len(state.get("versions", []))}, ensure_ascii=False))
    return 0 if not problems else 2


def cmd_fault_demo(a):
    """Deliberately perform invalid operations; record codes and prove state is unchanged."""
    work = Path(a.work)
    state, snap = _current(work)
    state_path = rev_dir(work) / "state.json"
    before = mslib.sha256_file(state_path)
    receipts = []

    def capture(op, args):
        try:
            rc = args()
            receipts.append({"operation": op, "exit_code": rc, "error_code": None, "state_unchanged": False})
        except OpError as e:
            after = mslib.sha256_file(state_path)
            receipts.append({"operation": op, "exit_code": 2, "error_code": e.code, "message": e.message, "state_unchanged": after == before})

    class A:
        pass
    # 1) accept unknown change
    x = A(); x.work = str(work); x.id = "CHG-9999"; x.by = "fault-demo"
    capture("accept_unknown_change", lambda: cmd_accept(x))
    # 2) rollback to nonexistent version
    x = A(); x.work = str(work); x.to = "v999"; x.reason = "fault-demo"
    capture("rollback_nonexistent_version", lambda: cmd_rollback(x))
    # 3) propose on unknown target with valid-looking text
    x = A(); x.work = str(work); x.target = "NO-SUCH-TARGET-999"; x.text = "Fault injection annotation text that is long enough to pass length checks but targets nothing."; x.text_file = None; x.rationale = "fault-demo"; x.evidence = []; x.evidence_file = None; x.kind = "editorial_annotation"; x.created_by = "fault-demo"
    capture("propose_unknown_target", lambda: cmd_propose(x))
    # 4) reject an unknown change
    x = A(); x.work = str(work); x.id = "CHG-9998"; x.by = "fault-demo"; x.reason = "fault-demo"
    capture("reject_unknown_change", lambda: cmd_reject(x))
    # need actual content for quote failure: pick first block
    blk = snap["blocks"][0] if snap["blocks"] else {"id": "NONE"}
    x = A(); x.work = str(work); x.target = blk["id"]; x.text = "Fault injection annotation text that is long enough to pass length checks but carries a bad quote."; x.text_file = None; x.rationale = "fault-demo"; x.evidence = [f"{blk['id']}::THIS QUOTE DOES NOT EXIST IN THE SOURCE BLOCK 987654321"]; x.evidence_file = None; x.kind = "editorial_annotation"; x.created_by = "fault-demo"
    capture("propose_unverified_quote", lambda: cmd_propose(x))
    all_ok = all(r.get("state_unchanged") for r in receipts if r.get("error_code"))
    record = {"at": mslib.now_iso(), "state_sha256_before": before, "state_sha256_after": mslib.sha256_file(state_path),
              "all_unchanged": all_ok, "receipts": receipts}
    payload = mslib.read_json(rev_dir(work) / "fault_receipts.json", {"receipts": []})
    payload["receipts"] = payload.get("receipts", []) + [record]
    mslib.write_json(rev_dir(work) / "fault_receipts.json", payload)
    print(json.dumps({"ok": all_ok, "fault_receipts": len(receipts), "all_state_unchanged": all_ok}, ensure_ascii=False))
    return 0 if all_ok else 2


def build_parser():
    ap = argparse.ArgumentParser(description="Local manuscript revision workflow")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("import")
    p.add_argument("--input", default="/input")
    p.add_argument("--work", default="/app/work")
    p.add_argument("--manuscripts", default="", help="comma-separated manuscript paths (override discovery)")
    p.add_argument("--target-map", default="", help="JSON {target_id: block_id} or {target_map: {...}}")
    p.add_argument("--reset", action="store_true")
    p.set_defaults(func=cmd_import)

    p = sub.add_parser("propose")
    p.add_argument("--work", default="/app/work")
    p.add_argument("--target", required=True)
    p.add_argument("--text", default="")
    p.add_argument("--text-file", default="")
    p.add_argument("--rationale", default="")
    p.add_argument("--evidence", action="append", default=[])
    p.add_argument("--evidence-file", default="")
    p.add_argument("--kind", default="editorial_annotation")
    p.add_argument("--created-by", default="skill")
    p.set_defaults(func=cmd_propose)

    p = sub.add_parser("accept")
    p.add_argument("--work", default="/app/work"); p.add_argument("--id", required=True); p.add_argument("--by", default="author")
    p.set_defaults(func=cmd_accept)

    p = sub.add_parser("reapply")
    p.add_argument("--work", default="/app/work"); p.add_argument("--id", required=True); p.add_argument("--by", default="author")
    p.set_defaults(func=cmd_reapply)

    p = sub.add_parser("reject")
    p.add_argument("--work", default="/app/work"); p.add_argument("--id", required=True); p.add_argument("--by", default="author"); p.add_argument("--reason", default="")
    p.set_defaults(func=cmd_reject)

    p = sub.add_parser("compare")
    p.add_argument("--work", default="/app/work"); p.add_argument("--from", dest="frm", default="v001"); p.add_argument("--to", default="")
    p.add_argument("--out", default=""); p.add_argument("--json-out", default="")
    p.set_defaults(func=cmd_compare)

    p = sub.add_parser("rollback")
    p.add_argument("--work", default="/app/work"); p.add_argument("--to", required=True); p.add_argument("--reason", default="")
    p.set_defaults(func=cmd_rollback)

    p = sub.add_parser("status")
    p.add_argument("--work", default="/app/work"); p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("verify")
    p.add_argument("--work", default="/app/work")
    p.set_defaults(func=cmd_verify)

    p = sub.add_parser("fault-demo")
    p.add_argument("--work", default="/app/work")
    p.set_defaults(func=cmd_fault_demo)
    return ap


def main(argv=None):
    ap = build_parser()
    a = ap.parse_args(argv)
    try:
        return a.func(a)
    except OpError as e:
        print(json.dumps({"ok": False, "error": {"code": e.code, "message": e.message, "detail": e.detail}}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
