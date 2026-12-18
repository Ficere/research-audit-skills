#!/usr/bin/env python3
"""End-to-end self-check on a synthetic (non-hidden) case + negative tests.

Usage: python3 selfcheck.py --work /app/work [--examples-dir /skills/weekly-skill/examples]

Builds a synthetic published-XML paper with two MathML formulas (Michaelis-Menten
rate law, Arrhenius rate constant), runs extract -> convert -> validate -> assemble,
then mutates copies of the analysis to prove that the gates reject bad LaTeX,
missing symbols, wrong quotes, wrong numeric claims/units, unresolved refs, missing
coverage, and fabricated formulas when the source has no formula representation.
The synthetic case is NOT a hidden/formal case; outputs are marked as examples.
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
from skillkit import norm_ws, read_json, write_json  # noqa: E402

XML = """<?xml version="1.0" encoding="UTF-8"?>
<article xmlns="http://jats.nlm.nih.gov/ns/archiving/1.0" xmlns:m="http://www.w3.org/1998/Math/MathML" id="art-self-01">
  <front><article-meta><title-group><article-title>Synthetic enzyme kinetics (self-check case)</article-title></title-group></article-meta></front>
  <body>
    <sec id="sec-kinetics"><title>Kinetics</title>
      <p id="p1">The reaction rate v follows the Michaelis-Menten form (Eq. 1), where Vmax is the maximum rate in µmol/L/min, Km is the Michaelis constant in mM, and S is the substrate concentration in mM.</p>
      <disp-formula id="eq-mm"><label>1</label>
        <m:math display="block"><m:mrow><m:mi>v</m:mi><m:mo>=</m:mo><m:mfrac><m:mrow><m:msub><m:mi>V</m:mi><m:mi>max</m:mi></m:msub><m:mo>⋅</m:mo><m:mi>S</m:mi></m:mrow><m:mrow><m:msub><m:mi>K</m:mi><m:mi>m</m:mi></m:msub><m:mo>+</m:mo><m:mi>S</m:mi></m:mrow></m:mfrac></m:mrow></m:math>
      </disp-formula>
    </sec>
    <sec id="sec-arrhenius"><title>Temperature dependence</title>
      <p id="p2">The rate constant k follows the Arrhenius expression (Eq. 2), where A is the pre-exponential factor in s−1, Ea is the activation energy in J/mol, R is the gas constant (8.314 J mol−1 K−1), and T is the absolute temperature in K.</p>
      <disp-formula id="eq-arr"><label>2</label>
        <m:math display="block"><m:mrow><m:mi>k</m:mi><m:mo>=</m:mo><m:mi>A</m:mi><m:mo>&#x2062;</m:mo><m:mi>exp</m:mi><m:mo>(</m:mo><m:mo>−</m:mo><m:mfrac><m:msub><m:mi>E</m:mi><m:mi>a</m:mi></m:msub><m:mrow><m:mi>R</m:mi><m:mi>T</m:mi></m:mrow></m:mfrac><m:mo>)</m:mo></m:mrow></m:math>
      </disp-formula>
      <p id="p3">Under the assay conditions, the fitted maximum rate was 10 µmol/L/min with Km = 2 mM at 298.15 K.</p>
    </sec>
  </body>
</article>
"""

CASE = {
    "case_id": "SELF-EQ-01",
    "task_instruction": "Parse the formulas from the publisher XML, explain symbols with sources, derive Eq. 1 and verify numeric substitution.",
    "output_contract": {
        "case_id": "原样保留",
        "equations": "公式 LaTeX 与说明",
        "symbol_table": "变量表（定义来源 + 单位）",
        "derivations": "分步推导、假设与边界条件",
        "verification": "数值代入核验结果",
        "evidence_map": "结论到来源的映射",
    },
    "artifacts": ["artifacts/publisher-source.xml", "artifacts/source-formulas.xml"],
    "notes": "Synthetic self-check case; not a hidden formal case.",
}

TASK_MD = """# Synthetic self-check task

Read `artifacts/publisher-source.xml`, extract both MathML formulas (Eq. 1, Eq. 2),
explain symbols with source-backed definitions, derive Eq. 1, and verify one numeric
substitution per formula. Do not invent data that is not present.
"""

NOTES = """Notation notes (synthetic).

No additional values beyond the article are provided. The formula source is
artifacts/publisher-source.xml; the third-party predictions and raw data are not
part of this synthetic case.
"""


def run(script: str, *args, expect: int | None = 0):
    cmd = [sys.executable, str(SCRIPTS / script), *args]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if expect is not None and res.returncode != expect:
        print(f"--- unexpected exit {res.returncode} for {script}:")
        print(res.stdout[-3000:])
        print(res.stderr[-3000:])
    return res


def block_ref(materials: dict, marker: str):
    for doc in materials.get("documents", []):
        for b in doc.get("blocks", []):
            if marker in b["text"]:
                return f"{doc['rel']}#{b['id']}", b["text"]
    raise AssertionError(f"marker not found in materials: {marker!r}")


def build_no_source_case(root: Path):
    inp = root / "input"
    (inp / "artifacts").mkdir(parents=True, exist_ok=True)
    write_json(inp / "case.json", {
        "case_id": "SELF-EQ-NOSOURCE",
        "task_instruction": "Check the explicitly reported metrics and conditions; no formula representation or raw data are provided.",
        "output_contract": {"case_id": "原样保留", "equations": "公式", "verification": "核验",
                            "evidence_map": "来源映射"},
    })
    (inp / "task.md").write_text("# Synthetic no-formula case\n\nThe source snapshot has no formula representation, no "
                                 "per-item predictions and no recomputable raw data. Report partial/insufficient_evidence.\n",
                                 encoding="utf-8")
    (inp / "artifacts").mkdir(exist_ok=True)
    (inp / "artifacts" / "paper.txt").write_text(
        "Synthetic paper without formula representation.\n\n"
        "Abstract. We report the fitted maximum rate under the assay conditions. The fitted maximum rate was "
        "10 µmol/L/min with Km = 2 mM at 298.15 K. No raw data or per-item predictions were provided.\n\n"
        "The study does not contain formula nodes, digitized curves or raw replicate values.\n",
        encoding="utf-8")
    return inp


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--examples-dir", default=None)
    args = ap.parse_args()
    root = Path(args.work) / "_selfcheck"
    if root.exists():
        shutil.rmtree(root)
    inp = root / "input"
    work = root / "work"
    out = root / "output"
    for d in (inp / "artifacts", work, out):
        d.mkdir(parents=True, exist_ok=True)
    checks = []

    def check(name, cond, detail=""):
        checks.append((name, bool(cond)))
        print(("PASS " if cond else "FAIL ") + name + ("" if cond else f" :: {detail}"))
        return bool(cond)

    # ---------- synthetic input ----------
    write_json(inp / "case.json", CASE)
    (inp / "task.md").write_text(TASK_MD, encoding="utf-8")
    (inp / "artifacts" / "publisher-source.xml").write_text(XML, encoding="utf-8")
    (inp / "artifacts" / "notes.txt").write_text(NOTES, encoding="utf-8")

    # ---------- pipeline ----------
    r = run("probe_env.py", "--input", str(inp), "--work", str(work))
    check("probe_env exit 0", r.returncode == 0, r.stderr[-500:])
    r = run("discover_input.py", "--input", str(inp), "--work", str(work))
    check("discover_input sees contract fields", "equations" in r.stdout and "symbol_table" in r.stdout, r.stdout)
    r = run("extract_materials.py", "--input", str(inp), "--work", str(work))
    check("extract finds 2 MathML formulas", "FORMULAS_FOUND: 2" in r.stdout, r.stdout[-800:])
    raw = read_json(work / "formulas_raw.json")
    ids = [f["formula_id"] for f in raw["formulas"]]
    check("formula ids eq-mm/eq-arr", sorted(ids) == ["eq-arr", "eq-mm"], str(ids))
    r = run("mathml_to_latex.py", "--work", str(work))
    check("mathml_to_latex converts 2", "CONVERTED: 2" in r.stdout, r.stdout[-800:])
    auto = read_json(work / "equations_auto.json")
    latex_by_id = {e["formula_id"]: e["latex"] for e in auto["equations"]}
    check("auto latex eq-mm contains frac and subscripts",
          "\\frac" in latex_by_id["eq-mm"] and ("V_{\\mathrm{max}}" in latex_by_id["eq-mm"] or "V_{max}" in latex_by_id["eq-mm"])
          and "K_{m}" in latex_by_id["eq-mm"], latex_by_id["eq-mm"])
    check("auto latex eq-arr contains exp and negative fraction",
          "\\exp" in latex_by_id["eq-arr"] and "-\\frac" in latex_by_id["eq-arr"] and "E_{a}" in latex_by_id["eq-arr"],
          latex_by_id["eq-arr"])
    r = run("symbol_extract.py", "--work", str(work))
    cand = read_json(work / "symbol_candidates.json")
    found_syms = {s["symbol"] for s in cand["symbols"]}
    check("symbol_extract finds atoms", {"v", "V_max", "K_m", "S", "k", "A", "E_a", "R", "T"} <= found_syms,
          str(sorted(found_syms)))
    check("symbol_extract has definition contexts", all(s["context_blocks"] for s in cand["symbols"] if s["symbol"] in
          {"v", "V_max", "K_m", "S", "k", "A", "E_a", "R", "T"}), json.dumps(cand["symbols"], ensure_ascii=False)[:500])

    mats = read_json(work / "materials.json")
    defs = {
        "v": "The reaction rate v follows the Michaelis-Menten form",
        "V_max": "Vmax is the maximum rate in µmol/L/min",
        "K_m": "Km is the Michaelis constant in mM",
        "S": "S is the substrate concentration in mM",
        "k": "The rate constant k follows the Arrhenius expression",
        "A": "A is the pre-exponential factor in s−1",
        "E_a": "Ea is the activation energy in J/mol",
        "R": "R is the gas constant (8.314 J mol−1 K−1)",
        "T": "T is the absolute temperature in K",
    }
    units = {"v": "µmol/L/min", "V_max": "µmol/L/min", "K_m": "mM", "S": "mM", "k": "s−1", "A": "s−1",
             "E_a": "J/mol", "R": "J mol−1 K−1", "T": "K"}
    names = {"v": "reaction rate", "V_max": "maximum rate", "K_m": "Michaelis constant",
             "S": "substrate concentration", "k": "rate constant", "A": "pre-exponential factor",
             "E_a": "activation energy", "R": "gas constant", "T": "absolute temperature"}
    sym_rows = []
    for sym, q in defs.items():
        ref, text = block_ref(mats, q)
        assert norm_ws(q) in norm_ws(text), (sym, q)
        sym_rows.append({"symbol": sym, "name": names[sym], "unit": units[sym],
                         "definition": {"kind": "original_definition", "source_ref": ref, "quote": q}})

    claims_ref, claims_text = block_ref(mats, "the fitted maximum rate was 10 µmol/L/min")
    claim_quote = "the fitted maximum rate was 10 µmol/L/min with Km = 2 mM at 298.15 K"

    write_json(work / "equations.json", {
        "case_id": "SELF-EQ-01",
        "status": "ok",
        "summary": "Two formula nodes were extracted from the publisher XML, explained symbol by symbol with "
                   "source-backed definitions, and checked by numeric substitution.",
        "equations": [
            {"formula_id": "eq-mm", "latex": latex_by_id["eq-mm"],
             "explanation": "Michaelis-Menten rate law: reaction rate v is the maximum rate Vmax times substrate "
                            "concentration S divided by the sum of the Michaelis constant Km and S.",
             "role": "rate law", "notes": "valid under initial-velocity steady-state conditions"},
            {"formula_id": "eq-arr", "latex": latex_by_id["eq-arr"],
             "explanation": "Arrhenius relation: the rate constant k equals the pre-exponential factor A times the "
                            "exponential of minus the activation energy Ea divided by R times the absolute temperature T.",
             "role": "temperature dependence", "notes": "Ea is in J/mol and R in J mol-1 K-1 so the exponent is dimensionless"},
        ],
        "not_covered": [],
        "missing_evidence": [],
        "limitations": ["Synthetic self-check case: the article contains only two formula nodes and one reported metric."],
    })
    write_json(work / "symbols.json", {"symbols": sym_rows})
    write_json(work / "derivations.json", {
        "derivations": [{
            "id": "D1", "title": "Michaelis-Menten rate law from the steady-state approximation",
            "result_formula_id": "eq-mm", "source_formula_ids": ["eq-mm"],
            "steps": [
                {"n": 1, "statement": "Scheme: E + S ⇌ ES (k1, k-1) and ES → E + P (k2).",
                 "justification": "standard enzyme-kinetics scheme; not stated in the source and recorded as assumption A1",
                 "uses": ["A1"]},
                {"n": 2, "statement": "d[ES]/dt = k1[E][S] - (k-1 + k2)[ES] = 0, so k1[E][S] = (k-1 + k2)[ES].",
                 "justification": "steady-state approximation A1", "uses": ["A1"]},
                {"n": 3, "statement": "v = k2[ES] and [E]T = [E] + [ES]; eliminate free [E] and [ES].",
                 "justification": "rate definition and enzyme mass conservation", "uses": ["A1"]},
                {"n": 4, "statement": "v = Vmax S / (Km + S), with Vmax = k2[E]T and Km = (k-1 + k2)/k1.",
                 "justification": "algebraic rearrangement; equals Eq. 1 with the lumped constants A2",
                 "uses": ["eq-mm", "A2"]},
            ],
            "assumptions": [
                {"id": "A1", "text": "steady-state approximation (d[ES]/dt = 0) under initial-velocity conditions ([P] ≈ 0)."},
                {"id": "A2", "text": "Vmax and Km denote the lumped constants as named in Eq. 1."},
            ],
            "boundary_conditions": "initial velocity v0; steady state for [ES]; free substrate ≈ total substrate; "
                                   "not applicable to the Arrhenius relation Eq. 2.",
            "status": "plausible_unverified",
            "notes": "The source states Eq. 1 only; the four steps are the textbook derivation, labelled as assumptions "
                     "rather than as source claims.",
        }],
    })
    arr_expected = 1.0e13 * math.exp(-50000.0 / (8.314 * 298.15))
    write_json(work / "numeric_checks.json", {"checks": [
        {"id": "N1", "formula_id": "eq-mm", "latex": latex_by_id["eq-mm"],
         "expression": "V_max*S/(K_m+S)",
         "variables": {"V_max": {"value": 10.0, "unit": "µmol/L/min"}, "S": {"value": 3.0, "unit": "mM"},
                       "K_m": {"value": 2.0, "unit": "mM"}},
         "derived_unit": "µmol/L/min", "claimed_result": 6.0, "claimed_unit": "µmol/L/min",
         "expected_verdict": "pass", "verified": True,
         "note": "Vmax=10 µmol/L/min and Km=2 mM from the reported fit; S=3 mM is an illustrative substitution value."},
        {"id": "N2", "formula_id": "eq-arr", "latex": latex_by_id["eq-arr"],
         "expression": "A*exp(-E_a/(R*T))",
         "variables": {"A": {"value": 1.0e13, "unit": "s^-1"}, "E_a": {"value": 50000.0, "unit": "J/mol"},
                       "R": {"value": 8.314, "unit": "J/(mol*K)"}, "T": {"value": 298.15, "unit": "K"}},
         "derived_unit": "s^-1", "claimed_result": round(arr_expected, 1), "claimed_unit": "s^-1",
         "expected_verdict": "pass", "verified": True, "rel_tol": 0.005,
         "note": "illustrative A=1e13 s^-1, Ea=50 kJ/mol at 298.15 K; expression adds explicit multiplication for R*T."},
    ]})
    write_json(work / "claims.json", {"claims": [
        {"id": "C1", "statement": "Fitted maximum rate was 10 µmol/L/min with Km = 2 mM at 298.15 K.",
         "value": 10, "unit": "µmol/L/min", "condition": "assay conditions; 298.15 K",
         "status": "reported", "source_ref": claims_ref, "quote": claim_quote},
    ]})

    r = run("verify_numbers.py", "--work", str(work))
    numres = read_json(work / "numeric_results.json")
    check("numeric checks both pass", numres.get("all_pass") is True, json.dumps(numres)[:600])
    check("N1 evaluated 6.0", abs(numres["checks"][0]["evaluated"] - 6.0) < 1e-9, str(numres["checks"][0]))
    check("N2 order of magnitude ~1.7e4", abs(numres["checks"][1]["evaluated"] - arr_expected) < 1e-6, str(numres["checks"][1]))

    r = run("validate_outputs.py", "--work", str(work))
    check("validate PASS on good package", "RESULT: PASS" in r.stdout, r.stdout[-1500:] + r.stderr[-500:])
    val = read_json(work / "validation.json")
    check("validation counts 2 formulas / 9 symbols", val["counts"]["covered_formulas"] == 2 and val["counts"]["symbol_rows"] == 9,
          str(val["counts"]))

    r = run("assemble_outputs.py", "--input", str(inp), "--work", str(work), "--output", str(out))
    check("assemble PASS", "RESULT: PASS" in r.stdout, r.stdout[-1500:] + r.stderr[-500:])
    result = read_json(out / "result.json")
    check("result has case_id + contract fields",
          result.get("case_id") == "SELF-EQ-01" and all(k in result["output_contract"] for k in CASE["output_contract"]),
          json.dumps(result.get("output_contract"), ensure_ascii=False))
    for k, fname in result["output_contract"].items():
        check(f"contract file exists: {k} -> {fname}", (out / fname).exists() and (out / fname).stat().st_size > 0)
    check("result status ok", result.get("status") == "ok", str(result.get("status")))
    binary_ext = {".png", ".jpg", ".jpeg", ".pdf", ".docx", ".xlsx", ".pptx", ".gif", ".zip", ".pyc"}
    bad = [p.name for p in out.iterdir() if p.suffix.lower() in binary_ext]
    check("no binary in output", not bad, str(bad))
    md = (out / "equations.md").read_text(encoding="utf-8")
    check("report contains both formulas and symbol table", "eq-mm" in md and "eq-arr" in md and "K_m" in md and "6.0" in md,
          md[:300])
    check("symbol_table.csv has 10 lines", len((out / "symbol_table.csv").read_text(encoding="utf-8").strip().splitlines()) == 10)
    check("verification.json has 2 checks", read_json(out / "verification.json")["numeric_counts"].get("pass") == 2)

    # ---------- negative tests ----------
    def neg(name, mutate, expect_substr, script="validate_outputs.py"):
        wd = root / "neg" / name
        if wd.exists():
            shutil.rmtree(wd)
        shutil.copytree(work, wd)
        mutate(wd)
        rr = run(script, "--work", str(wd), expect=None)
        ok = rr.returncode != 0 and any(s in rr.stdout for s in expect_substr)
        check(f"negative[{name}] rejected", ok, rr.stdout[-1200:])
        return rr.stdout

    def m_semantics(wd):
        doc = read_json(wd / "equations.json")
        doc["equations"][0]["latex"] = r"v = \frac{V_{max}\cdot S}{K_m} + S"
        write_json(wd / "equations.json", doc)

    neg("latex_precedence", m_semantics, ["semantic", "structure_preserved"])

    def m_minus(wd):
        doc = read_json(wd / "equations.json")
        doc["equations"][1]["latex"] = doc["equations"][1]["latex"].replace("-\\frac", "\\frac", 1)
        write_json(wd / "equations.json", doc)

    neg("latex_missing_sign", m_minus, ["missing leaf", "structure_preserved", "semantic"])

    def m_symbol(wd):
        doc = read_json(wd / "symbols.json")
        doc["symbols"] = [r for r in doc["symbols"] if r["symbol"] != "K_m"]
        write_json(wd / "symbols.json", doc)

    neg("missing_symbol_row", m_symbol, ["missing from symbols.json"])

    def m_quote(wd):
        doc = read_json(wd / "symbols.json")
        for r in doc["symbols"]:
            if r["symbol"] == "K_m":
                r["definition"]["quote"] = "Km is the affinity constant in mM"
        write_json(wd / "symbols.json", doc)

    neg("wrong_quote", m_quote, ["quote not found"])

    def m_ref(wd):
        doc = read_json(wd / "symbols.json")
        for r in doc["symbols"]:
            if r["symbol"] == "v":
                r["definition"]["source_ref"] = "artifacts/publisher-source.xml#b9999"
        write_json(wd / "symbols.json", doc)

    neg("unresolved_ref", m_ref, ["does not resolve"])

    def m_numeric(wd):
        doc = read_json(wd / "numeric_checks.json")
        doc["checks"][0]["claimed_result"] = 9.0
        write_json(wd / "numeric_checks.json", doc)

    out1 = neg("numeric_wrong_claim", m_numeric, ["expected_verdict", "marked verified=true", "numeric check N1"])
    check("negative[numeric_wrong_claim] reports value_mismatch", "value_mismatch" in out1 or "expected_verdict" in out1)

    def m_unit(wd):
        doc = read_json(wd / "numeric_checks.json")
        doc["checks"][0]["claimed_unit"] = "mM"
        write_json(wd / "numeric_checks.json", doc)

    out2 = neg("numeric_wrong_unit", m_unit, ["expected_verdict", "unit"])
    check("negative[numeric_wrong_unit] flags unit dimension", "dimensions differ" in out2 or "unit_mismatch" in out2)

    def m_coverage(wd):
        doc = read_json(wd / "equations.json")
        doc["equations"] = [e for e in doc["equations"] if e["formula_id"] != "eq-arr"]
        doc["status"] = "ok"
        write_json(wd / "equations.json", doc)

    neg("missing_coverage", m_coverage, ["uncovered source formulas"])

    # ---------- no-formula source case ----------
    root2 = root / "nosource"
    inp2 = build_no_source_case(root2)
    work2 = root2 / "work"
    out2d = root2 / "output"
    run("discover_input.py", "--input", str(inp2), "--work", str(work2))
    r2 = run("extract_materials.py", "--input", str(inp2), "--work", str(work2))
    check("no-source case finds 0 formulas", "FORMULAS_FOUND: 0" in r2.stdout, r2.stdout[-400:])
    mats2 = read_json(work2 / "materials.json")
    ref2, text2 = block_ref(mats2, "fitted maximum rate was 10 µmol/L/min")
    write_json(work2 / "equations.json", {
        "case_id": "SELF-EQ-NOSOURCE", "status": "insufficient_evidence", "equations": [], "not_covered": [],
        "summary": "No formula representation or raw data in the source snapshot; only explicitly reported metrics were checked.",
        "missing_evidence": ["No formula representation (no MathML/LaTeX) in the source snapshot.",
                             "No per-item predictions and no recomputable raw data were provided."],
        "limitations": ["Derivation and numeric substitution cannot be performed without formulas or raw data."],
    })
    write_json(work2 / "symbols.json", {"symbols": []})
    write_json(work2 / "derivations.json", {"derivations": [], "derivations_note":
              "No formula representation exists in the source; a derivation cannot be produced without inventing formulas."})
    write_json(work2 / "numeric_checks.json", {"checks": []})
    write_json(work2 / "claims.json", {"claims": [
        {"id": "C1", "statement": "Reported fitted maximum rate 10 µmol/L/min with Km = 2 mM at 298.15 K.",
         "value": 10, "unit": "µmol/L/min", "status": "reported", "source_ref": ref2,
         "quote": "The fitted maximum rate was 10 µmol/L/min with Km = 2 mM at 298.15 K."},
        {"id": "C2", "statement": "Per-item predictions are not available in the snapshot.",
         "status": "not_reported", "note": "task states that per-item predictions were not provided"},
    ]})
    rv2 = run("validate_outputs.py", "--work", str(work2))
    check("no-source validate PASS with claims", "RESULT: PASS" in rv2.stdout, rv2.stdout[-1200:])
    ra2 = run("assemble_outputs.py", "--input", str(inp2), "--work", str(work2), "--output", str(out2d))
    res2 = read_json(out2d / "result.json")
    check("no-source assembled status partial", res2.get("status") == "partial", str(res2.get("status")))
    check("no-source result includes claim value", any(c.get("value") == 10 for c in res2.get("claims", [])), json.dumps(res2)[:400])

    def make_no_source_neg(name, mutate):
        wd = root / "neg" / f"{name}_work"
        if wd.exists():
            shutil.rmtree(wd)
        shutil.copytree(work2, wd)
        mutate(wd)
        rr = run("validate_outputs.py", "--work", str(wd), expect=None)
        check(f"negative[{name}] rejected", rr.returncode != 0, rr.stdout[-1200:])

    def m_fabricate(wd):
        doc = read_json(wd / "equations.json")
        doc["equations"] = [{"formula_id": "invented-1", "latex": "E=mc^2", "explanation": "fabricated formula reconstructed from memory"}]
        write_json(wd / "equations.json", doc)

    make_no_source_neg("no_source_fabricated_formula", m_fabricate)

    def m_status_ok(wd):
        doc = read_json(wd / "equations.json")
        doc["status"] = "ok"
        write_json(wd / "equations.json", doc)

    make_no_source_neg("no_source_status_ok", m_status_ok)

    def m_zero_fill(wd):
        doc = read_json(wd / "claims.json")
        doc["claims"].append({"id": "C3", "statement": "missing prediction value", "value": 0, "unit": "µmol/L/min",
                              "status": "not_reported", "note": "not in snapshot"})
        write_json(wd / "claims.json", doc)

    make_no_source_neg("no_source_zero_fill", m_zero_fill)

    # ---------- examples (clearly labelled synthetic) ----------
    if args.examples_dir:
        ex = Path(args.examples_dir)
        sc = ex / "synthetic_case"
        eo = ex / "example_output"
        if sc.exists():
            shutil.rmtree(sc)
        if eo.exists():
            shutil.rmtree(eo)
        (sc / "artifacts").mkdir(parents=True)
        for src, dst in [(inp / "case.json", sc / "case.json"), (inp / "task.md", sc / "task.md"),
                         (inp / "artifacts" / "publisher-source.xml", sc / "artifacts" / "publisher-source.xml"),
                         (inp / "artifacts" / "notes.txt", sc / "artifacts" / "notes.txt")]:
            shutil.copyfile(src, dst)
        eo.mkdir(parents=True)
        for p in sorted(out.iterdir()):
            if p.is_file():
                shutil.copyfile(p, eo / p.name)
        (ex / "README.md").write_text(
            "# Examples (SYNTHETIC, not formal cases)\n\n"
            "`synthetic_case/` is a self-made XML paper with two MathML formulas. `example_output/` is the\n"
            "result of running the scripts on it (case_id `SELF-EQ-01`). Both are illustrative only: they are\n"
            "NOT hidden test cases and NOT formal answers. Reproduce with `python3 scripts/selfcheck.py --work /tmp/eq-selfcheck`.\n",
            encoding="utf-8")

    passed = sum(1 for _, c in checks if c)
    print(f"\nRESULT: {'PASS' if passed == len(checks) else 'FAIL'} ({passed}/{len(checks)} checks)")
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
