#!/usr/bin/env python3
"""End-to-end self-check on a synthetic 4-paper corpus + negative tests.

Usage: python3 selfcheck.py --work /app/work [--examples-dir /skills/weekly-skill/examples]

Synthetic corpus (NOT hidden/formal cases): four fictional adsorption/photocatalysis papers.
  D1, D2: rhodamine B / TiO2 / dataset A / removal efficiency / percent / 500 USD / values 92, 95
          -> comparable group, pooled mean 93.5
  D3:     methylene blue / ZnO / dataset B / adsorption capacity / mg/g / 2000 USD / 120
          -> noncomparable with everyone
  D4:     rhodamine B / TiO2 / dataset C / residual concentration mg/L / budget not reported / 5.2
          -> noncomparable/unreported, never pooled
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
from skillkit import norm_ws, read_json, write_json  # noqa: E402

DOCS = {
    "D1": {
        "title": "TiO2 photocatalysis of rhodamine B in dataset A",
        "paras": [
            "TiO2 photocatalysis of rhodamine B in dataset A",
            "1. Introduction\nWe study the degradation of rhodamine B using TiO2 under UV irradiation.",
            "2. Methods\nExperiments used TiO2 (P25, 0.5 g/L) with 10 mg/L rhodamine B in dataset A at pH 7. The total material budget was 500 USD.",
            "3. Results\nAfter 30 min, the removal efficiency was 92.0 percent at 25 degrees C.",
            "4. Conclusion\nTiO2 achieved 92.0 percent removal efficiency of rhodamine B within 30 min.",
            "5. Limitations\nNo dark adsorption control was reported.",
        ],
        "cells": {
            "task": ("degrade rhodamine B", None, "reported", "We study the degradation of rhodamine B using TiO2"),
            "dataset": ("dataset A", None, "reported", "with 10 mg/L rhodamine B in dataset A at pH 7"),
            "material": ("TiO2", None, "reported", "using TiO2 under UV irradiation"),
            "pollutant": ("rhodamine B", None, "reported", "degradation of rhodamine B using TiO2"),
            "metric": ("removal efficiency", None, "reported", "the removal efficiency was 92.0 percent"),
            "units": ("percent", None, "reported", "92.0 percent at 25 degrees C"),
            "budget": ("500 USD", None, "reported", "The total material budget was 500 USD."),
            "value": (92.0, "percent", "reported", "92.0 percent at 25 degrees C"),
            "conclusion": ("TiO2 achieved 92.0 percent removal efficiency of rhodamine B within 30 min.",
                           None, "reported", "TiO2 achieved 92.0 percent removal efficiency of rhodamine B within 30 min."),
            "limitation": ("no dark adsorption control was reported", None, "reported",
                           "No dark adsorption control was reported."),
        },
    },
    "D2": {
        "title": "Repeated TiO2 photocatalysis of rhodamine B in dataset A",
        "paras": [
            "Repeated TiO2 photocatalysis of rhodamine B in dataset A",
            "1. Introduction\nWe evaluate the degradation of rhodamine B with TiO2 in a second laboratory.",
            "2. Methods\nThe reaction used TiO2 with 10 mg/L rhodamine B in dataset A at pH 7, and the material budget was 500 USD.",
            "3. Results\nThe removal efficiency was 95.0 percent after 30 min.",
            "4. Conclusion\nTiO2 reached 95.0 percent removal efficiency of rhodamine B.",
            "5. Limitations\nNo reusability cycles were tested.",
        ],
        "cells": {
            "task": ("degrade rhodamine B", None, "reported", "We evaluate the degradation of rhodamine B with TiO2"),
            "dataset": ("dataset A", None, "reported", "with 10 mg/L rhodamine B in dataset A at pH 7"),
            "material": ("TiO2", None, "reported", "The reaction used TiO2 with 10 mg/L rhodamine B"),
            "pollutant": ("rhodamine B", None, "reported", "degradation of rhodamine B with TiO2"),
            "metric": ("removal efficiency", None, "reported", "The removal efficiency was 95.0 percent"),
            "units": ("percent", None, "reported", "95.0 percent after 30 min"),
            "budget": ("500 USD", None, "reported", "the material budget was 500 USD."),
            "value": (95.0, "percent", "reported", "95.0 percent after 30 min"),
            "conclusion": ("TiO2 reached 95.0 percent removal efficiency of rhodamine B.", None, "reported",
                           "TiO2 reached 95.0 percent removal efficiency of rhodamine B."),
            "limitation": ("no reusability cycles were tested", None, "reported", "No reusability cycles were tested."),
        },
    },
    "D3": {
        "title": "ZnO adsorption of methylene blue in dataset B",
        "paras": [
            "ZnO adsorption of methylene blue in dataset B",
            "1. Introduction\nThis work investigates the removal of methylene blue by ZnO.",
            "2. Methods\nBatch adsorption used ZnO in dataset B with a project budget of 2000 USD.",
            "3. Results\nThe adsorption capacity was 120 mg/g for methylene blue.",
            "4. Conclusion\nZnO adsorbent reached 120 mg/g adsorption capacity.",
            "5. Limitations\nOnly one initial concentration was tested.",
        ],
        "cells": {
            "task": ("remove methylene blue", None, "reported", "investigates the removal of methylene blue by ZnO"),
            "dataset": ("dataset B", None, "reported", "Batch adsorption used ZnO in dataset B"),
            "material": ("ZnO", None, "reported", "used ZnO in dataset B"),
            "pollutant": ("methylene blue", None, "reported", "removal of methylene blue by ZnO"),
            "metric": ("adsorption capacity", None, "reported", "The adsorption capacity was 120 mg/g"),
            "units": ("mg/g", None, "reported", "120 mg/g for methylene blue"),
            "budget": ("2000 USD", None, "reported", "a project budget of 2000 USD."),
            "value": (120.0, "mg/g", "reported", "The adsorption capacity was 120 mg/g"),
            "conclusion": ("ZnO adsorbent reached 120 mg/g adsorption capacity.", None, "reported",
                           "ZnO adsorbent reached 120 mg/g adsorption capacity."),
            "limitation": ("only one initial concentration was tested", None, "reported",
                           "Only one initial concentration was tested."),
        },
    },
    "D4": {
        "title": "Low-concentration rhodamine B removal in dataset C",
        "paras": [
            "Low-concentration rhodamine B removal in dataset C",
            "1. Introduction\nWe measured the degradation of rhodamine B by TiO2 in dataset C.",
            "2. Methods\nExperiments used TiO2 with rhodamine B in dataset C at pH 7. The budget was not stated in this report.",
            "3. Results\nThe residual concentration fell to 5.2 mg/L for rhodamine B.",
            "4. Conclusion\nResidual rhodamine B concentration reached 5.2 mg/L with TiO2.",
            "5. Limitations\nBudget information was not reported.",
        ],
        "cells": {
            "task": ("degrade rhodamine B", None, "reported", "We measured the degradation of rhodamine B by TiO2"),
            "dataset": ("dataset C", None, "reported", "rhodamine B by TiO2 in dataset C"),
            "material": ("TiO2", None, "reported", "Experiments used TiO2 with rhodamine B"),
            "pollutant": ("rhodamine B", None, "reported", "degradation of rhodamine B by TiO2"),
            "metric": ("residual concentration", None, "reported", "The residual concentration fell to 5.2 mg/L"),
            "units": ("mg/L", None, "reported", "5.2 mg/L for rhodamine B"),
            "budget": (None, None, "not_reported", None),
            "value": (5.2, "mg/L", "reported", "5.2 mg/L for rhodamine B"),
            "conclusion": ("Residual rhodamine B concentration reached 5.2 mg/L with TiO2.", None, "reported",
                           "Residual rhodamine B concentration reached 5.2 mg/L with TiO2."),
            "limitation": ("budget information was not reported", None, "reported",
                           "Budget information was not reported."),
        },
    },
}

FIELDS = ["task", "dataset", "material", "pollutant", "metric", "units", "budget", "value", "conclusion", "limitation"]
DIMS = ["task", "metric", "units", "material", "pollutant", "budget", "dataset"]

WORKORDER = {
    "case_id": "SELF-CMP-01",
    "question": "Which papers support that TiO2 removes rhodamine B with >=90% removal efficiency under a 500 USD budget?",
    "documents": [{"source_document_id": k, "file": f"corpus/{k}.txt", "title": DOCS[k]["title"]} for k in DOCS],
    "fields": [{"name": f, "description": ""} for f in FIELDS],
    "comparability_dimensions": DIMS,
    "targets": [{"id": "Q1", "question": "Which papers are comparable and what is the pooled removal efficiency?"}],
    "output_contract": {
        "case_id": "原样保留",
        "comparison_matrix": "共同字段比较矩阵",
        "comparability": "可比性判定",
        "synthesis": "可比组内的定量整合",
        "evidence_cards": "证据卡片",
        "answers": "问题回答与证据",
        "report": "完整报告",
    },
}

TASK_MD = """# Synthetic multi-paper comparison task (self-check case)

Read /input/comparison-workorder.json and all corpus documents. Build a common-field
comparison matrix with exact source_document_id and paragraph_id, test comparability of
task, metric, units, material, pollutant, budget and dataset before any quantitative
synthesis, keep noncomparable and unreported conditions, and answer Q1 with evidence.
"""
CASE = {"case_id": "SELF-CMP-01", "task_instruction": TASK_MD, "output_contract": WORKORDER["output_contract"]}


def run(script, *args, expect=0):
    cmd = [sys.executable, str(SCRIPTS / script), *args]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if expect is not None and res.returncode != expect:
        print(f"--- unexpected exit {res.returncode} for {script}:")
        print(res.stdout[-2500:])
        print(res.stderr[-2500:])
    return res


def para_ref(corpus, did, marker):
    for d in corpus["documents"]:
        if d["source_document_id"] != did:
            continue
        for p in d["paragraphs"]:
            if marker in p["text"]:
                return p["paragraph_id"], p["text"]
    raise AssertionError(f"marker not found in {did}: {marker!r}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--examples-dir", default=None)
    args = ap.parse_args()
    root = Path(args.work) / "_selfcheck_cmp"
    if root.exists():
        shutil.rmtree(root)
    inp = root / "input"
    work = root / "work"
    out = root / "output"
    (inp / "corpus").mkdir(parents=True)
    work.mkdir(parents=True)
    out.mkdir(parents=True)
    checks = []

    def check(name, cond, detail=""):
        checks.append((name, bool(cond)))
        print(("PASS " if cond else "FAIL ") + name + ("" if cond else f" :: {detail}"))
        return bool(cond)

    write_json(inp / "case.json", CASE)
    (inp / "task.md").write_text(TASK_MD, encoding="utf-8")
    write_json(inp / "comparison-workorder.json", WORKORDER)
    for did, doc in DOCS.items():
        (inp / "corpus" / f"{did}.txt").write_text("\n\n".join(doc["paras"]), encoding="utf-8")

    r = run("discover_input.py", "--input", str(inp), "--work", str(work))
    check("discover exit 0", r.returncode == 0)
    r = run("corpus_extract.py", "--input", str(inp), "--work", str(work))
    check("corpus_extract finds 4 documents", "DOCUMENTS: 4" in r.stdout, r.stdout[-800:])
    corpus = read_json(work / "corpus.json")
    wo = read_json(work / "workorder_summary.json")
    check("workorder fields parsed", [f["name"] for f in wo["fields"]] == FIELDS, str([f["name"] for f in wo["fields"]]))
    check("workorder dimensions parsed", wo["dimensions"] == DIMS, str(wo["dimensions"]))
    check("4 docs with paragraphs", all(len(d["paragraphs"]) >= 4 for d in corpus["documents"]),
          str([(d["source_document_id"], len(d["paragraphs"])) for d in corpus["documents"]]))
    check("paragraph ids assigned p001...", all(d["paragraphs"][0]["paragraph_id"] == "p001" for d in corpus["documents"]))

    # build extractions from cell specs
    docs_out = []
    for did, doc in DOCS.items():
        fields = {}
        for fname, spec in doc["cells"].items():
            value, unit, status, marker = spec
            cell = {"status": status, "value": value, "unit": unit}
            if marker:
                pid, _ = para_ref(corpus, did, marker)
                cell["paragraph_id"] = pid
                cell["quote"] = marker
            if status == "not_reported":
                cell["note"] = "the report states the budget was not stated; searched all paragraphs"
            fields[fname] = cell
        docs_out.append({"source_document_id": did, "fields": fields})
    write_json(work / "extractions.json", {"documents": docs_out})

    r = run("build_matrix.py", "--work", str(work))
    check("build_matrix PASS", "RESULT: PASS" in r.stdout, r.stdout[-1500:])
    matrix = read_json(work / "matrix.json")
    check("matrix 4 docs x 10 fields = 40 cells", len(matrix["rows"]) == 40, str(len(matrix["rows"])))
    check("matrix counts reported=39 not_reported=1",
          matrix["counts"].get("reported") == 39 and matrix["counts"].get("not_reported") == 1, str(matrix["counts"]))
    check("matrix reported_documents = D1,D2,D3,D4", sorted(matrix["reported_documents"]) == ["D1", "D2", "D3", "D4"])

    r = run("check_comparability.py", "--work", str(work))
    check("check_comparability exit 0", r.returncode == 0, r.stdout[-800:])
    comp = read_json(work / "comparability.json")
    synth = read_json(work / "synthesis.json")
    groups = {tuple(g["documents"]) for g in comp["comparable_groups"]}
    check("comparable group is exactly (D1, D2)", groups == {("D1", "D2")}, str(groups))
    check("D3 noncomparable singleton", any(s["documents"] == ["D3"] for s in comp["noncomparable_singletons"]))
    check("D4 not pooled (unreported budget)", any("D4" in u["documents"] for u in comp["unreported_groups"]))
    pairmap = {(p["a"], p["b"]): p["verdict"] for p in comp["pairs"]}
    check("D1-D2 comparable", pairmap.get(("D1", "D2")) == "comparable", str(pairmap))
    check("D1-D3 noncomparable", pairmap.get(("D1", "D3")) == "noncomparable", str(pairmap))
    d14 = next(p for p in comp["pairs"] if {p["a"], p["b"]} == {"D1", "D4"})
    check("D1-D4 lists unreported budget gate", any(u["dimension"] == "budget" for u in d14.get("unreported_dimensions", [])),
          str(d14))
    check("synthesis pools only D1,D2", synth["pooled_documents"] == ["D1", "D2"], str(synth["pooled_documents"]))
    valstat = synth["groups"][0]["numeric_fields"].get("value") if synth["groups"] else {}
    check("pooled value mean=93.5", bool(valstat) and abs(valstat.get("mean", 0) - 93.5) < 1e-9,
          json.dumps(valstat, ensure_ascii=False)[:400])
    check("D3 excluded from synthesis", any("D3" in e["documents"] for e in synth["excluded"]))

    write_json(work / "overview.json", {
        "status": "ok",
        "summary": "Four papers were mapped onto ten common fields with paragraph-anchored quotes. D1 and D2 are "
                   "comparable (rhodamine B/TiO2/dataset A/removal efficiency/percent/500 USD) and their removal "
                   "efficiency pools to a mean of 93.5 percent; D3 (methylene blue/ZnO) and D4 (dataset C, mg/L, "
                   "unreported budget) are not pooled.",
        "limitations": ["Synthetic self-check corpus; not a hidden case.",
                        "Only reported numeric values are pooled; no meta-analysis weighting is applied."],
    })
    d1_pid, _ = para_ref(corpus, "D1", "92.0 percent at 25 degrees C")
    d2_pid, _ = para_ref(corpus, "D2", "95.0 percent after 30 min")
    write_json(work / "answers.json", {"answers": [{
        "id": "Q1", "kind": "synthesis", "cross_document": True,
        "question": WORKORDER["targets"][0]["question"],
        "answer": "D1 and D2 are comparable on all gates (task, metric, units, material, pollutant, budget, dataset) "
                  "and pool to a mean removal efficiency of 93.5 percent (92.0 and 95.0 percent). D3 differs in "
                  "pollutant/material/metric/units/budget/dataset and D4 differs in dataset, metric and units and "
                  "does not report a budget, so neither is pooled.",
        "evidence": [
            {"source_document_id": "D1", "paragraph_id": d1_pid, "quote": "92.0 percent at 25 degrees C"},
            {"source_document_id": "D2", "paragraph_id": d2_pid, "quote": "95.0 percent after 30 min"},
        ],
    }]})

    r = run("validate_outputs.py", "--work", str(work))
    check("validate PASS on good package", "RESULT: PASS" in r.stdout, r.stdout[-1500:] + r.stderr[-500:])
    val = read_json(work / "validation.json")
    check("validation counts docs=4 reported=4", val["counts"]["documents"] == 4 and
          val["counts"]["documents_with_reported_cells"] == 4, str(val["counts"]))

    r = run("assemble_outputs.py", "--input", str(inp), "--work", str(work), "--output", str(out))
    check("assemble PASS", "RESULT: PASS" in r.stdout, r.stdout[-1500:] + r.stderr[-500:])
    result = read_json(out / "result.json")
    check("result status ok", result.get("status") == "ok", str(result.get("status")))
    check("result has case_id + contract fields", result.get("case_id") == "SELF-CMP-01" and
          all(k in result["output_contract"] for k in CASE["output_contract"]), json.dumps(result.get("output_contract"), ensure_ascii=False))
    for k, fname in result["output_contract"].items():
        check(f"contract file exists: {k} -> {fname}", (out / fname).exists() and (out / fname).stat().st_size > 0)
    check("result pooled docs D1,D2", sorted(result["synthesis_summary"]["pooled_documents"]) == ["D1", "D2"],
          str(result.get("synthesis_summary")))
    check("result contract fields map to files", result["synthesis"] == "synthesis.json" and
          result["comparability"] == "comparability.json", str(result.get("synthesis")))
    bad_ext = {".png", ".jpg", ".jpeg", ".pdf", ".docx", ".xlsx", ".pptx", ".gif", ".zip", ".pyc"}
    check("no binary in output", not [p.name for p in out.iterdir() if p.suffix.lower() in bad_ext])
    rep = (out / "report.md").read_text(encoding="utf-8")
    check("report has matrix, comparability and synthesis", "D3" in rep and "93.5" in rep and "noncomparable" in rep and "未报告" in rep,
          rep[:400])
    cards = read_json(out / "evidence_cards.json")
    check("evidence cards contain verbatim quotes", any(c["quote"] == "92.0 percent at 25 degrees C"
                                                         for d in cards["documents"] for c in d["cards"]))

    # ---------------- negative tests ----------------
    def neg_direct(name, mutate, expect_substr):
        wd = root / "neg" / name
        if wd.exists():
            shutil.rmtree(wd)
        shutil.copytree(work, wd)
        mutate(wd)
        rr = run("validate_outputs.py", "--work", str(wd), expect=None)
        ok = rr.returncode != 0 and any(s in rr.stdout for s in expect_substr)
        check(f"negative[{name}] rejected", ok, rr.stdout[-1200:])
        return rr.stdout

    def m_pool(wd):
        s = read_json(wd / "synthesis.json")
        s["groups"][0]["documents"] = ["D1", "D2", "D3"]
        s["pooled_documents"] = ["D1", "D2", "D3"]
        write_json(wd / "synthesis.json", s)

    out_pool = neg_direct("pool_three_including_D3", m_pool, ["synthesis.json differs", "pools noncomparable", "pooled_documents"])
    check("negative[pool] message mentions D3 or recomputation", "D3" in out_pool or "recomputation" in out_pool)

    def m_comp(wd):
        c = read_json(wd / "comparability.json")
        for p in c["pairs"]:
            if {p["a"], p["b"]} == {"D1", "D3"}:
                p["verdict"] = "comparable"
        write_json(wd / "comparability.json", c)

    neg_direct("mark_D1_D3_comparable", m_comp, ["comparability.json differs", "not comparable"])

    def m_pid(wd):
        m = read_json(wd / "matrix.json")
        for r in m["rows"]:
            if r["source_document_id"] == "D1" and r["field"] == "value":
                r["paragraph_id"] = "b999"
        write_json(wd / "matrix.json", m)

    neg_direct("wrong_paragraph_id", m_pid, ["paragraph_id", "quote not verbatim"])

    def m_quote(wd):
        m = read_json(wd / "matrix.json")
        for r in m["rows"]:
            if r["source_document_id"] == "D2" and r["field"] == "value":
                r["quote"] = "The removal efficiency was 99.9 percent"
        write_json(wd / "matrix.json", m)

    neg_direct("fabricated_quote", m_quote, ["quote not verbatim"])

    def m_zero(wd):
        m = read_json(wd / "matrix.json")
        for r in m["rows"]:
            if r["source_document_id"] == "D4" and r["field"] == "budget":
                r["value"] = 0
        write_json(wd / "matrix.json", m)

    neg_direct("unreported_budget_as_zero", m_zero, ["unreported value recorded as 0"])

    def m_missing_cell(wd):
        m = read_json(wd / "matrix.json")
        m["rows"] = [r for r in m["rows"] if not (r["source_document_id"] == "D1" and r["field"] == "budget")]
        write_json(wd / "matrix.json", m)

    neg_direct("missing_matrix_cell", m_missing_cell, ["matrix missing cell"])

    def m_single(wd):
        m = read_json(wd / "matrix.json")
        for r in m["rows"]:
            if r["source_document_id"] != "D1" and r["status"] == "reported":
                r["status"] = "not_reported"
                r["value"] = None
                r["unit"] = None
                r["quote"] = None
                r["paragraph_id"] = None
                r["note"] = "not extracted in this negative test"
        write_json(wd / "matrix.json", m)

    out_single = neg_direct("single_paper_summary", m_single, ["single-paper summary", "synthesis.json differs"])
    check("negative[single] mentions single-paper", "single-paper summary" in out_single)

    def m_answer(wd):
        a = read_json(wd / "answers.json")
        a["answers"][0]["evidence"][0]["paragraph_id"] = "p999"
        write_json(wd / "answers.json", a)

    neg_direct("bad_answer_evidence", m_answer, ["evidence D1#p999 not found"])

    def m_answer_cross(wd):
        a = read_json(wd / "answers.json")
        a["answers"][0]["evidence"] = [a["answers"][0]["evidence"][0]]
        write_json(wd / "answers.json", a)

    neg_direct("cross_document_single_source", m_answer_cross, ["cross_document but evidence covers only"])

    # build_matrix negatives (mutate extractions in a cloned work dir and run build_matrix -> validate)
    def matrix_neg(name, mutate_ex, expect_substr):
        wd = root / "neg" / f"{name}_work"
        if wd.exists():
            shutil.rmtree(wd)
        shutil.copytree(work, wd)
        ex = read_json(wd / "extractions.json")
        mutate_ex(ex)
        write_json(wd / "extractions.json", ex)
        rb = run("build_matrix.py", "--work", str(wd), expect=None)
        ok_b = rb.returncode == 0 and "RESULT: FAIL" in rb.stdout
        rv = run("validate_outputs.py", "--work", str(wd), expect=None)
        ok_v = rv.returncode != 0 and any(s in rv.stdout for s in expect_substr)
        check(f"negative[{name}] rejected by build_matrix+validate", ok_b and ok_v, rb.stdout[-800:] + rv.stdout[-800:])

    def ex_no_quote(ex):
        ex["documents"][0]["fields"]["value"]["quote"] = ""

    matrix_neg("reported_without_quote", ex_no_quote, ["reported requires a verbatim quote", "quote not verbatim"])

    def ex_nr_no_note(ex):
        for d in ex["documents"]:
            if d["source_document_id"] == "D4":
                d["fields"]["budget"].pop("note", None)
                d["fields"]["budget"]["status"] = "not_reported"

    matrix_neg("not_reported_without_note", ex_nr_no_note, ["not_reported requires a note"])

    def ex_bad_pid(ex):
        ex["documents"][1]["fields"]["value"]["paragraph_id"] = "p999"

    matrix_neg("bad_paragraph_id", ex_bad_pid, ["not in D2 paragraphs", "paragraph_id"])

    # ---------------- examples ----------------
    if args.examples_dir:
        exd = Path(args.examples_dir)
        sc = exd / "synthetic_case"
        eo = exd / "example_output"
        for pth in (sc, eo):
            if pth.exists():
                shutil.rmtree(pth)
        (sc / "corpus").mkdir(parents=True)
        for src, dst in [(inp / "case.json", sc / "case.json"), (inp / "task.md", sc / "task.md"),
                         (inp / "comparison-workorder.json", sc / "comparison-workorder.json")]:
            shutil.copyfile(src, dst)
        for did in DOCS:
            shutil.copyfile(inp / "corpus" / f"{did}.txt", sc / "corpus" / f"{did}.txt")
        eo.mkdir(parents=True)
        for pth in sorted(out.iterdir()):
            if pth.is_file():
                shutil.copyfile(pth, eo / pth.name)
        (exd / "README.md").write_text(
            "# Examples (SYNTHETIC, not formal cases)\n\n"
            "`synthetic_case/` is a self-made 4-paper corpus on dye removal; `example_output/` is the output of\n"
            "running the scripts on it (case_id `SELF-CMP-01`). Illustrative only — NOT hidden test cases and NOT\n"
            "formal answers. Reproduce with `python3 scripts/selfcheck.py --work /tmp/cmp-selfcheck`.\n", encoding="utf-8")

    passed = sum(1 for _, c in checks if c)
    print(f"\nRESULT: {'PASS' if passed == len(checks) else 'FAIL'} ({passed}/{len(checks)} checks)")
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
