#!/usr/bin/env python3
"""End-to-end self-check on the synthetic case (never a formal case).

Usage:
    python3 scripts/selfcheck.py --work work
    PYTHONDONTWRITEBYTECODE=1 python3 outputs/scripts/selfcheck.py --work work

Exercises: discovery -> extraction (JSON/CSV/HTML) -> curation draft (mapping,
identity clustering, conflicts) -> transactional migration -> validation ->
assembly -> idempotent rerun -> restore -> rollback + checkpoint resume ->
negative validation cases. Prints `RESULT: PASS (n/n checks)` on success.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
EXAMPLES = SKILL / "examples" / "synthetic_case"

from common import load_json, save_json, sha256_file  # noqa: E402
from validate_migration import validate_workspace  # noqa: E402

CHECKS: list[tuple[str, bool, str]] = []


def check(cid: str, cond: bool, msg: str):
    CHECKS.append((cid, bool(cond), msg))
    print(("  PASS " if cond else "  FAIL ") + f"{cid}: {msg}")


def run(script: str, *args, expect: int | tuple = 0, timeout: int = 120):
    env = dict(**__import__("os").environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    cmd = [sys.executable, str(HERE / script), *[str(a) for a in args]]
    res = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=timeout)
    ok_expect = res.returncode in ((expect,) if isinstance(expect, int) else tuple(expect))
    if not ok_expect:
        print(f"  [cmd failed rc={res.returncode}] {' '.join(cmd)}")
        print(res.stdout[-2000:])
        print(res.stderr[-2000:])
    return res


def build_target(input_dir: Path, seed: dict):
    db = input_dir / "target.sqlite"
    if db.exists():
        db.unlink()
    con = sqlite3.connect(db)
    con.executescript(seed["schema"])
    for row in seed["rows"]:
        cols = list(row.keys())
        con.execute(f"INSERT INTO records ({','.join(cols)}) VALUES ({','.join('?' for _ in cols)})",
                    [row[c] for c in cols])
    con.commit()
    con.close()


def db_rows(db: Path) -> dict:
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    rows = {r["id"]: dict(r) for r in con.execute("SELECT * FROM records")}
    con.close()
    return rows


def clone_work(src: Path, dst: Path, db_dst: Path) -> Path:
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    cur = load_json(dst / "curation.json")
    con = sqlite3.connect(db_dst)
    shutil.copy2(src.parent / "input" / "target.sqlite", db_dst) if False else None
    con.close()
    return dst


def prepare_input(root: Path) -> Path:
    inp = root / "input"
    if inp.exists():
        shutil.rmtree(inp)
    inp.mkdir(parents=True)
    shutil.copy2(EXAMPLES / "case.json", inp / "case.json")
    shutil.copy2(EXAMPLES / "task.md", inp / "task.md")
    shutil.copytree(EXAMPLES / "sources", inp / "sources")
    seed = load_json(EXAMPLES / "target_seed.json")
    build_target(inp, seed)
    return inp


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="work")
    a = ap.parse_args()
    root = Path(a.work).resolve() / "selfcheck"
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    inp = prepare_input(root)
    work = root / "work"
    out = root / "output"
    work.mkdir()

    print("[1] pipeline run")
    r = run("probe_env.py", "--work", work)
    check("S01", r.returncode == 0 and (work / "env_report.json").is_file(), "probe_env writes env_report")
    r = run("discover_input.py", "--input", inp, "--work", work)
    brief = load_json(work / "case_brief.json", {})
    check("S02", r.returncode == 0 and len(brief.get("sources", [])) == 3
          and brief.get("case_id") == "SYN-MIG-001", "discover: 3 sources + case_id")
    tgt = brief.get("targets", [{}])[0]
    tnames = [t["name"] for t in tgt.get("tables", [])]
    check("S03", "records" in tnames and tgt.get("rows") is None,
          f"discover: target table records found ({tnames})")

    r = run("extract_sources.py", "--input", inp, "--work", work)
    recs = load_json(work / "extracted" / "records.json", [])
    docs = load_json(work / "extracted" / "documents.json", [])
    check("S04", r.returncode == 0 and len(recs) == 10,
          f"extract: 10 records from 3 sources (got {len(recs)})")
    kinds = {d["kind"] for d in docs}
    check("S05", "html" in kinds and any(d["kind"] == "html" for d in docs),
          f"extract: html document blocks present (kinds={sorted(kinds)})")
    check("S06", {r["record_id"] for r in recs} >= {"S1-001", "S2-001", "S3-001", "S3-004"},
          "extract: stable record ids with source prefix")

    r = run("draft_curation.py", "--work", work)
    draft = load_json(work / "curation.draft.json", {})
    idents = draft.get("identities", [])
    by_canon = {x["canonical_id"]: x for x in idents}
    check("S07", r.returncode == 0 and len(idents) == 6, f"draft: 6 clusters (got {len(idents)})")
    r002 = by_canon.get("R002")
    check("S08", bool(r002) and len(r002.get("record_ids", [])) == 2
          and "doi" in r002.get("match_basis", []),
          "draft: A1+B1 merged into existing target R002 via DOI")
    r003 = by_canon.get("R003")
    check("S09", bool(r003) and len(r003.get("record_ids", [])) == 2,
          "draft: A3+B3 merged into existing target R003")
    merged = [x for x in idents if x.get("canonical_id") == "R005"]
    check("S10", bool(merged) and len(merged[0].get("record_ids", [])) == 3,
          "draft: B2+C2+C3 (same DOI, different titles) merged into R005")
    c4_alone = next((x for x in idents if "S3-004" in x.get("record_ids", [])), None)
    check("S11", bool(c4_alone) and len(c4_alone.get("record_ids", [])) == 1,
          "draft: near-duplicate C4 with a different DOI is kept separate")
    check("S12", any(s.get("record_id") == "S3-004" for x in idents
                     for s in x.get("suspected_duplicates", [])),
          "draft: C4 flagged as suspected duplicate, not merged")
    check("S13", len(draft.get("same_name_different_work", [])) >= 1,
          "draft: same-title different-year paper reported as keep_separate")
    title_map = next((m for m in draft["field_mapping"] if m["source_field"] == "article_title"), None)
    check("S14", bool(title_map) and title_map["target_field"] == "title"
          and title_map["status"] == "mapped",
          "draft: article_title -> title synonym mapping")
    doi_map = next((m for m in draft["field_mapping"] if m["source_field"] == "DOI"), None)
    check("S15", bool(doi_map) and doi_map["transform"] == "doi_norm",
          "draft: DOI mapped with doi_norm transform")
    recs_cur = {x["canonical_id"]: x for x in draft.get("records", [])}
    check("S16", any(fc["scope"] == "target" for fc in recs_cur["R002"]["field_conflicts"])
          and any(fc["scope"] == "target" for fc in recs_cur["R003"]["field_conflicts"]),
          "draft: target-side conflicts detected for R002/R003")
    check("S17", any(fc["scope"] == "source" for fc in recs_cur["R005"]["field_conflicts"]),
          "draft: source-side title conflict recorded for R005")
    check("S18", len(draft.get("aliases", [])) >= 10 and
          any(a["kind"] == "doi" for a in draft.get("aliases", [])),
          "draft: aliases include source record ids and DOI keys")

    # emulate the agent review: overwrite R002 from the authoritative source
    for x in draft["records"]:
        if x["canonical_id"] == "R002":
            x["overwrite"] = True
    save_json(work / "curation.json", draft)

    r = run("migrate.py", "--work", work, "--batch-size", 2)
    state = load_json(work / "migration_state.json", {})
    first_run_id = state.get("run_id")
    check("S19", r.returncode == 0 and state.get("status") == "completed",
          f"migrate: completed (rc={r.returncode}, status={state.get('status')})")
    c = state.get("counts", {})
    check("S20", c.get("inserted") == 4 and c.get("updated") == 1,
          f"migrate: 4 inserts + 1 update (got {c})")
    check("S21", state.get("rows_before") == 3 and state.get("rows_after") == 7,
          f"migrate: rows 3 -> 7 (got {state.get('rows_before')} -> {state.get('rows_after')})")
    check("S22", c.get("conflict_kept") == 1 and c.get("conflict_resolved") >= 5,
          "migrate: R003 abstract kept, R002 conflicts resolved by overwrite")
    rows = db_rows(inp / "target.sqlite")
    check("S23", rows["R002"]["title"] == "Graph Neural Networks for Molecular Property Prediction."
          and rows["R003"]["abstract"] == "Existing abstract",
          "migrate: DB mirrors overwrite vs keep-target policy")
    check("S24", rows["R005"]["doi"] == "10.1038/s41586-020-0001-x"
          and rows["R005"]["title"] == "Deep learning for protein structure prediction",
          "migrate: merged R005 has DOI and most complete title")
    check("S25", len(state.get("events", [])) == 3,
          f"migrate: 3 batch commits for 6 ops at batch-size 2 (got {len(state.get('events', []))})")
    check("S26", Path(state.get("backup", "")).is_file(),
          "migrate: pre-migration backup created")

    r = run("validate_migration.py", "--work", work)
    check("S27", r.returncode == 0 and "RESULT: PASS" in r.stdout,
          "validate: PASS after migration")

    r = run("assemble_outputs.py", "--input", inp, "--work", work, "--output", out)
    result = load_json(out / "result.json", {})
    print("  ... assemble output tail:", r.stdout.strip().splitlines()[-1] if r.stdout.strip() else "")
    expected_files = ["result.json", "migration_report.md", "source_inventory.json",
                      "field_mapping.json", "dedupe_report.json", "alias_map.json",
                      "migration_log.json", "migration_log.csv", "change_log.json",
                      "conflicts.json", "integrity_report.json", "recovery_log.json",
                      "run_notes.json", "source_files.json"]
    check("S28", r.returncode == 0 and all((out / f).is_file() for f in expected_files),
          "assemble: all deliverable files written")
    contract_keys = brief.get("output_contract_keys", [])
    check("S29", result.get("case_id") == "SYN-MIG-001"
          and all(k in result and (out / str(result[k])).is_file() for k in contract_keys),
          f"assemble: result.json has case_id + {len(contract_keys)} contract keys -> files")
    integ = load_json(out / "integrity_report.json", {})
    check("S30", integ.get("status") == "pass"
          and integ["record_counts"]["target_rows_after"] == 7
          and integ["record_counts"]["canonical_records"] == 6,
          f"assemble: integrity pass, 6 canonical + 1 seed row = 7 target rows "
          f"(got {integ.get('status')}, {integ['record_counts']})")
    check("S31", (out / "sources").is_dir()
          and len(list((out / "sources").glob("*"))) == 3,
          "assemble: 3 retained source copies under sources/")
    report_txt = (out / "migration_report.md").read_text(encoding="utf-8")
    check("S32", "R002" in report_txt and "冲突" in report_txt and "冲突记录" in report_txt,
          "report: mentions conflict record and conflict section")

    # idempotency ----------------------------------------------------------
    print("[2] idempotent rerun")
    before_rows = db_rows(inp / "target.sqlite")
    r = run("migrate.py", "--work", work, "--batch-size", 2)
    state2 = load_json(work / "migration_state.json", {})
    c2 = state2.get("counts", {})
    after_rows = db_rows(inp / "target.sqlite")
    check("S33", r.returncode == 0 and c2.get("inserted") == 0 and c2.get("updated") == 0
          and state2.get("rows_after") == 7,
          f"idempotent rerun: 0 inserts, 0 updates, rows=7 (got {c2})")
    check("S34", before_rows == after_rows, "idempotent rerun: target table content unchanged")
    r = run("validate_migration.py", "--work", work)
    check("S35", r.returncode == 0, "validate: still PASS after rerun")

    # restore to the first pre-migration backup ----------------------------
    print("[3] restore + re-migrate")
    points = load_json(work / "restore_points.json", [])
    r = run("migrate.py", "--work", work, "--restore", first_run_id)
    rows_after_restore = db_rows(inp / "target.sqlite")
    check("S36", r.returncode == 0 and len(rows_after_restore) == 3
          and (work / "restore_events.json").is_file(),
          "restore: first pre-migration backup restored (3 seed rows), event logged")
    r = run("migrate.py", "--work", work, "--batch-size", 2)
    check("S37", r.returncode == 0 and len(db_rows(inp / "target.sqlite")) == 7,
          "restore: second migration re-applies to 7 rows")
    r = run("validate_migration.py", "--work", work)
    check("S38", r.returncode == 0, "validate: PASS after restore + re-migration")

    # rollback + checkpoint resume on a fresh work dir ---------------------
    print("[4] rollback on failure + checkpoint resume")
    build_target(inp, load_json(EXAMPLES / "target_seed.json"))
    wrec = root / "work_recovery"
    wrec.mkdir()
    run("discover_input.py", "--input", inp, "--work", wrec)
    run("extract_sources.py", "--input", inp, "--work", wrec)
    run("draft_curation.py", "--work", wrec)
    drec = load_json(wrec / "curation.draft.json")
    for x in drec["records"]:
        if x["canonical_id"] == "R002":
            x["overwrite"] = True
    save_json(wrec / "curation.json", drec)
    r = run("migrate.py", "--work", wrec, "--batch-size", 2, "--simulate-failure-at", 3,
            expect=2)
    st = load_json(wrec / "migration_state.json", {})
    rows_partial = db_rows(inp / "target.sqlite")
    check("S39", r.returncode == 2 and st.get("status") == "partial"
          and st.get("failed_batch") and len(rows_partial) == 4,
          f"failure at op 3: batch rolled back, earlier batch kept (rows={len(rows_partial)})")
    r = run("migrate.py", "--work", wrec, "--batch-size", 2, "--resume")
    st2 = load_json(wrec / "migration_state.json", {})
    check("S40", r.returncode == 0 and st2.get("status") == "completed"
          and st2["counts"].get("checkpoint_skipped") == 1
          and len(db_rows(inp / "target.sqlite")) == 7,
          f"resume: skipped committed batch, finished (rows={len(db_rows(inp / 'target.sqlite'))})")
    r = run("validate_migration.py", "--work", wrec)
    check("S41", r.returncode == 0, "validate: PASS after rollback + resume")
    check("S42", (wrec / "transaction_events.json").is_file()
          and any(e.get("event") == "batch_rolled_back"
                  for e in load_json(wrec / "transaction_events.json", [])),
          "recovery: rolled-back batch event recorded")

    # negative validation cases --------------------------------------------
    print("[5] negative validation cases")
    base = root / "neg_base"
    shutil.copytree(work, base)
    # make sure the base DB is the migrated state and state sha matches
    build_target(inp, load_json(EXAMPLES / "target_seed.json"))
    run("discover_input.py", "--input", inp, "--work", work)
    run("extract_sources.py", "--input", inp, "--work", work)
    run("draft_curation.py", "--work", work)
    d2 = load_json(work / "curation.draft.json")
    for x in d2["records"]:
        if x["canonical_id"] == "R002":
            x["overwrite"] = True
    save_json(work / "curation.json", d2)
    run("migrate.py", "--work", work, "--batch-size", 2)
    r = run("validate_migration.py", "--work", work)
    check("S43", r.returncode == 0, "negative baseline: fresh migration validates PASS")
    if base.exists():
        shutil.rmtree(base)
    shutil.copytree(work, base)

    def neg_case(name: str, mutate, expect_check: str):
        d = root / f"neg_{name}"
        if d.exists():
            shutil.rmtree(d)
        shutil.copytree(base, d)
        db_copy = d / "target_copy.sqlite"
        shutil.copy2(inp / "target.sqlite", db_copy)
        cur = load_json(d / "curation.json")
        cur["target"]["db"] = str(db_copy)
        save_json(d / "curation.json", cur)
        # keep state row-equation consistent for DB-content mutations
        mutate(d, db_copy)
        res = validate_workspace(d)
        failed = [c["id"] for c in res["checks"] if not c["ok"]]
        check(f"N-{name}", (not res["ok"]) and expect_check in failed,
              f"negative {name}: rejected by {expect_check} (failed={failed[:5]})")

    def mut_drop_record(d, db):
        cur = load_json(d / "curation.json")
        for ident in cur["identities"]:
            if "S3-004" in ident["record_ids"]:
                ident["record_ids"].remove("S3-004")
        save_json(d / "curation.json", cur)

    def mut_bad_merge(d, db):
        cur = load_json(d / "curation.json")
        moved = None
        for ident in cur["identities"]:
            if "S3-004" in ident["record_ids"]:
                ident["record_ids"].remove("S3-004")
                moved = ident["record_ids"]
        for ident in cur["identities"]:
            if ident["canonical_id"] == "R002" and moved is not None:
                ident["record_ids"].append("S3-004")
        save_json(d / "curation.json", cur)

    def mut_bad_mapping(d, db):
        cur = load_json(d / "curation.json")
        cur["field_mapping"][0]["target_field"] = "nonexistent_column"
        save_json(d / "curation.json", cur)

    def mut_delete_row(d, db):
        con = sqlite3.connect(db)
        con.execute("DELETE FROM records WHERE id='R004'")
        con.commit()
        con.close()

    def mut_unlogged_conflict(d, db):
        cur = load_json(d / "curation.json")
        for r in cur["records"]:
            if r["canonical_id"] == "R003":
                for fc in r["field_conflicts"]:
                    if fc["scope"] == "target":
                        fc["apply"] = True
                        fc["resolved"] = "not-in-db-value"
        save_json(d / "curation.json", cur)

    neg_case("coverage", mut_drop_record, "C02")
    neg_case("badmerge", mut_bad_merge, "C03b")
    neg_case("mapping", mut_bad_mapping, "C04b")
    neg_case("dbrow", mut_delete_row, "C05b")
    neg_case("conflict", mut_unlogged_conflict, "C08")

    # schema / contract of selfcheck output --------------------------------
    passed = sum(1 for _, ok, _ in CHECKS if ok)
    total = len(CHECKS)
    print()
    if passed == total:
        print(f"RESULT: PASS ({passed}/{total} checks)")
        return 0
    print(f"RESULT: FAIL ({passed}/{total} checks)")
    for cid, ok, msg in CHECKS:
        if not ok:
            print(f"  - {cid}: {msg}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
