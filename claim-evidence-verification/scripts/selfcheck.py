#!/usr/bin/env python3
"""End-to-end self-check on the SYNTHETIC claim-verification example.

Runs the real pipeline, builds a reviewed assessment fixture (quotes located from the
synthetic sources), validates it, assembles outputs, and runs negative gate tests.
Python 3 stdlib only. Usage: python3 scripts/selfcheck.py --work /tmp/claims-selfcheck
"""
from __future__ import annotations

import argparse
import copy
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
sys.path.insert(0, str(HERE))
from srclib import jload

CHECKS = []


def check(name, cond, detail=""):
    CHECKS.append({"name": name, "ok": bool(cond), "detail": str(detail)[:300]})
    print(("PASS " if cond else "FAIL ") + name + (f" :: {detail}" if detail and not cond else ""))


def run(cmd, expect=0):
    r = subprocess.run([sys.executable] + cmd, capture_output=True, text=True)
    if expect is not None and r.returncode != expect:
        print("CMD FAILED:", " ".join(map(str, cmd)), "rc=", r.returncode)
        print((r.stdout + r.stderr)[-1200:])
    return r


def write_json(p: Path, obj):
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def find_quote(sources, sub, relation="supports", prefer_source=None):
    for s in sources:
        if prefer_source and s["source_id"] != prefer_source:
            continue
        for pg in s.get("pages", []):
            for b in pg["blocks"]:
                i = b["text"].find(sub)
                if i < 0:
                    i = b["text"].lower().find(sub.lower())
                if i >= 0:
                    q = b["text"][i:i + len(sub)]
                    return {"relation": relation, "locator": f"{s['source_id']}:p{pg['page']}:{b['block_id']}@{i}-{i + len(q)}",
                            "quote": q, "source_id": s["source_id"], "page": pg["page"],
                            "block_id": b["block_id"], "section": b.get("section", "")}
    raise KeyError(f"quote not found: {sub[:80]}")


def derive_claim_verdict(atoms):
    vs = [a["verdict"] for a in atoms]
    if all(v == "supported" for v in vs):
        return "supported"
    if any(v == "supported" for v in vs):
        return "partially_supported"
    if any(v == "partially_supported" for v in vs):
        return "partially_supported"
    if any(v == "contradicted" for v in vs):
        return "contradicted"
    return "insufficient_evidence"


def build_fixture(skeleton, sources):
    FIX = {
        "C1.A1": {
            "verdict": "supported", "confidence": "high",
            "rationale": "The 2024 trial enrolled 64 healthy adults and reported that rhythmic light reduced sleep "
                         "onset latency by 7.5 minutes (95% CI 4.1-10.9; p=0.004) versus dim light; scope, direction "
                         "and all quantities are present.",
            "evidence": [("supports", "In the 2024 trial, sixty-four healthy adults aged 18-45 years completed a randomized crossover trial of a 7-day rhythmic light condition versus a 7-day dim light condition."),
                         ("supports", "Rhythmic light reduced sleep onset latency by 7.5 minutes (95% CI 4.1 to 10.9; p=0.004) compared with dim light.")],
            "conflicts": [], "limitations": [], "unverified": [],
        },
        "C2.A1": {
            "verdict": "contradicted", "confidence": "high",
            "rationale": "The source reports a reduction of 7.5 minutes, not an increase; the comparator direction is "
                         "explicitly opposite to the claim while the trial, population and quantity match.",
            "evidence": [("contradicts", "Rhythmic light reduced sleep onset latency by 7.5 minutes (95% CI 4.1 to 10.9; p=0.004) compared with dim light.")],
            "conflicts": [], "limitations": [], "unverified": [],
        },
        "C3.A1": {
            "verdict": "partially_supported", "confidence": "medium",
            "rationale": "The 7.5-minute reduction was observed in healthy adults aged 18-45; the trial explicitly did "
                         "not test older adults or people with insomnia, so the population scope is not supported.",
            "evidence": [("supports", "Rhythmic light reduced sleep onset latency by 7.5 minutes (95% CI 4.1 to 10.9; p=0.004) compared with dim light.")],
            "conflicts": [], "limitations": ["population scope (older adults with insomnia) not studied; source enrolled healthy adults aged 18-45"],
            "unverified": ["effect in older adults with insomnia"],
        },
        "C4.A1": {
            "verdict": "insufficient_evidence", "confidence": "low",
            "rationale": "The source says memory performance was not assessed and there was no follow-up beyond 14 "
                         "days; the claim is unsupported rather than disproved.",
            "evidence": [], "conflicts": [],
            "limitations": ["memory performance not measured; no 12-month follow-up"], "unverified": ["memory performance after 12 months"],
        },
        "C5.A1": {
            "verdict": "supported", "confidence": "high",
            "rationale": "The 2024 trial reported a reduction in sleep onset latency with p=0.004; direction and "
                         "significance match the claim.",
            "evidence": [("supports", "Rhythmic light reduced sleep onset latency by 7.5 minutes (95% CI 4.1 to 10.9; p=0.004) compared with dim light.")],
            "conflicts": [], "limitations": [], "unverified": [],
        },
        "C5.A2": {
            "verdict": "contradicted", "confidence": "high",
            "rationale": "The 2024 trial reports that total sleep time did not differ between conditions (p=0.41), "
                         "which refutes the asserted increase in total sleep time.",
            "evidence": [("contradicts", "Total sleep time did not differ between conditions (p=0.41).")],
            "conflicts": [], "limitations": [], "unverified": [],
        },
        "C6.A1": {
            "verdict": "partially_supported", "confidence": "medium",
            "rationale": "The 2024 trial supports a reduction in adults, while a second community cohort reports an "
                         "increase; both sources are kept with locations and the verdict is qualified, not averaged.",
            "evidence": [("supports", "Rhythmic light reduced sleep onset latency by 7.5 minutes (95% CI 4.1 to 10.9; p=0.004) compared with dim light."),
                         ("contradicts", "In this cohort, rhythmic light increased sleep onset latency by 2.1 minutes")],
            "conflicts": [("contradicts", "In this cohort, rhythmic light increased sleep onset latency by 2.1 minutes")],
            "limitations": ["sources disagree on direction; population/device/protocol differ"],
            "unverified": ["which direction generalizes outside these two cohorts"],
        },
        "C7.A1": {
            "verdict": "contradicted", "confidence": "high",
            "rationale": "The claim negates the reduction, but the 2024 trial affirmatively reports a 7.5-minute "
                         "reduction with p=0.004; the affirmative result refutes the negative claim.",
            "evidence": [("contradicts", "Rhythmic light reduced sleep onset latency by 7.5 minutes (95% CI 4.1 to 10.9; p=0.004) compared with dim light.")],
            "conflicts": [], "limitations": [], "unverified": [],
        },
        "C8.A1": {
            "verdict": "insufficient_evidence", "confidence": "low",
            "rationale": "The source did not measure long-term sleep quality and did not test causal mechanisms; the "
                         "causal claim is unsupported, not experimentally disproved.",
            "evidence": [], "conflicts": [],
            "limitations": ["long-term sleep quality not measured", "causal mechanisms not tested"], "unverified": ["lasting causal effect on sleep quality"],
        },
    }
    out = copy.deepcopy(skeleton)
    for claim in out["claims"]:
        for atom in claim["atoms"]:
            fx = FIX[atom["atom_id"]]
            ev = [find_quote(sources, sub, rel) for rel, sub in fx["evidence"]]
            cf = [find_quote(sources, sub, rel) for rel, sub in fx.get("conflicts", [])]
            atom.update({"verdict": fx["verdict"], "confidence": fx["confidence"], "rationale": fx["rationale"],
                         "evidence": ev, "conflicts": cf, "limitations": fx["limitations"],
                         "unverified_aspects": fx["unverified"]})
            atom.pop("hint", None)
            atom.pop("candidates", None)
        claim["verdict"] = derive_claim_verdict(claim["atoms"])
        if any(a["conflicts"] for a in claim["atoms"]):
            claim["verdict_qualified"] = ("partially_supported — supported in the 2024 healthy-adult trial but "
                                          "opposite direction in the community cohort; both locations kept")
        else:
            claim["verdict_qualified"] = claim["verdict"]
        claim["conflicts"] = [c for a in claim["atoms"] for c in a["conflicts"]]
        claim["limitations"] = [l for a in claim["atoms"] for l in a["limitations"]]
        claim["notes"] = "Reviewed against full quoted context (self-check fixture)."
    out["draft"] = False
    out["global_notes"] = {"searched": "2 provided sources, all sentences and 2-sentence windows (see search_log.json)",
                           "limitations": ["only provided sources were used; no external literature lookup"]}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/tmp/claims-selfcheck")
    a = ap.parse_args()
    base = Path(a.work)
    if base.exists():
        shutil.rmtree(base)
    w, o = base / "work", base / "out"
    w.mkdir(parents=True)
    case_dir = base / "case"
    shutil.copytree(SKILL / "examples" / "synthetic_case", case_dir)

    run([str(HERE / "probe_env.py"), "--work", str(w)])
    run([str(HERE / "discover_input.py"), "--input", str(case_dir), "--work", str(w)])
    run([str(HERE / "extract_docs.py"), "--input", str(case_dir), "--work", str(w)])
    run([str(HERE / "split_claims.py"), "--work", str(w)])
    run([str(HERE / "retrieve_evidence.py"), "--work", str(w)])
    run([str(HERE / "suggest_verdicts.py"), "--work", str(w), "--write"])

    brief = jload(w / "brief.json", {})
    claims = jload(w / "claims.json", {})
    atoms = jload(w / "atoms.json", {})
    cands = jload(w / "candidates.json", {})
    sources = jload(w / "sources.json", {})["sources"]
    skeleton = jload(w / "assessment_skeleton.json", {})
    # ---------------- decomposition checks
    check("case_id from claims file", brief.get("case_id") == "SELF-CLAIMS-01", brief.get("case_id"))
    check("8 claims parsed", claims.get("n_claims") == 8, claims.get("n_claims"))
    by = {a["atom_id"]: a for c in atoms["claims"] for a in c["atoms"]}
    check("compound clause split into two atoms (C5.A1/C5.A2)", "C5.A1" in by and "C5.A2" in by)
    check("C1 direction=decrease and scope includes 64 healthy adults",
          by["C1.A1"]["direction"] == "decrease" and any("64 healthy adults" in s for s in by["C1.A1"]["scope"]),
          (by["C1.A1"]["direction"], by["C1.A1"]["scope"]))
    check("C2 direction=increase (comparator preserved)", by["C2.A1"]["direction"] == "increase")
    check("C3 scope includes older adults", any("older adults" in s for s in by["C3.A1"]["scope"]), by["C3.A1"]["scope"])
    check("C4 quantity 12 months preserved", "12 months" in by["C4.A1"]["quantities"], by["C4.A1"]["quantities"])
    check("C7 negation=True", by["C7.A1"]["negation"] is True)
    check("C8 typed causal", by["C8.A1"]["type"] == "causal", by["C8.A1"]["type"])
    check("C1 quantities include 7.5 minutes and p=0.004",
          "7.5 minutes" in by["C1.A1"]["quantities"] and "p=0.004" in by["C1.A1"]["significance"],
          (by["C1.A1"]["quantities"], by["C1.A1"]["significance"]))
    check("retrieval produced candidates for all atoms",
          all(len(x["candidates"]) > 0 for x in cands["atoms"] if x["atom_id"] != "C4.A1") and len(cands["atoms"]) == 9,
          {x["atom_id"]: len(x["candidates"]) for x in cands["atoms"]})
    check("retrieval includes 7.5-minute reduction quote for C1",
          any("7.5 minutes" in c["quote"] and "reduced" in c["quote"] for c in next(x for x in cands["atoms"] if x["atom_id"] == "C1.A1")["candidates"]))
    check("retrieval includes second-source increase quote for C6",
          any("increased sleep onset latency by 2.1" in c["quote"] for c in next(x for x in cands["atoms"] if x["atom_id"] == "C6.A1")["candidates"]))

    # ---------------- reviewed fixture + gate + assembly
    fixture = build_fixture(skeleton, sources)
    write_json(w / "assessments.json", fixture)
    r = run([str(HERE / "validate_assessment.py"), "--work", str(w)], expect=0)
    val = jload(w / "validation.json", {})
    check("reviewed assessment passes hard gates", r.returncode == 0 and val.get("status") == "PASS", val.get("violations"))
    run([str(HERE / "assemble_outputs.py"), "--input", str(case_dir), "--work", str(w), "--output", str(o)])
    res = jload(o / "result.json", {})
    cards = (jload(o / "evidence_cards.json", {}) or {}).get("cards", [])
    conf = jload(o / "conflicts.json", {})
    unc = jload(o / "uncertainties.json", {})
    check("result status ok and case_id preserved", res.get("status") == "ok" and res.get("case_id") == "SELF-CLAIMS-01",
          (res.get("status"), res.get("case_id")))
    check("9 evidence cards assembled", len(cards) == 9, len(cards))
    vc = res.get("summary", {}).get("verdict_counts", {})
    check("verdict distribution: 2 supported, 2 partial, 3 contradicted, 2 insufficient",
          vc == {"supported": 2, "partially_supported": 2, "contradicted": 3, "insufficient_evidence": 2}, vc)
    cv = {c["claim_id"]: c["verdict"] for c in res.get("claims", [])}
    check("claim verdicts correct (C6 conflict qualified, C5 partial)",
          cv.get("C1") == "supported" and cv.get("C2") == "contradicted" and cv.get("C3") == "partially_supported"
          and cv.get("C4") == "insufficient_evidence" and cv.get("C5") == "partially_supported"
          and cv.get("C6") == "partially_supported" and cv.get("C7") == "contradicted"
          and cv.get("C8") == "insufficient_evidence", cv)
    check("C6 conflict keeps both locations", conf.get("n") == 1 and
          len(conf["conflicts"][0]["support"]) >= 1 and conf["conflicts"][0]["opposite"]["locator"].startswith("S"))
    check("uncertainties include scope/causal/insufficient items", unc.get("n", 0) >= 5, unc.get("n"))
    check("result has contract fields claims/evidence_cards/conflicts/uncertainties",
          all(k in res for k in ("claims", "evidence_cards", "conflicts", "uncertainties")))
    check("report mentions four-level verdicts and conflicts", "partially_supported" in
          (o / "verification_report.md").read_text(encoding="utf-8"))
    check("all output files are text extensions",
          all(p.suffix.lower() in {".md", ".json", ".py", ".txt", ".csv", ".svg", ".html", ".yaml", ".yml"}
              for p in o.rglob("*") if p.is_file()), [p.name for p in o.rglob("*") if p.is_file() and p.suffix.lower() not in {".md", ".json", ".txt"}])

    # ---------------- negative tests
    def neg(name, mutate, expect_check=None):
        d = base / f"neg_{name}"
        shutil.copytree(w, d)
        fx = copy.deepcopy(fixture)
        mutate(fx)
        write_json(d / "assessments.json", fx)
        r = run([str(HERE / "validate_assessment.py"), "--work", str(d)], expect=1)
        v = jload(d / "validation.json", {})
        ok = r.returncode == 1 and v.get("status") == "FAIL"
        if expect_check:
            ok = ok and any(expect_check in x["check"] or expect_check in x["detail"] for x in v["violations"])
        check(f"negative: {name} rejected", ok, v.get("violations", [])[:2])

    def mut_fake_quote(fx):
        fx["claims"][0]["atoms"][0]["evidence"][0]["quote"] = "Rhythmic light abolished sleep onset latency."
    neg("fabricated quote", mut_fake_quote, "not found verbatim")

    def mut_missing_quantity(fx):
        # C1 supported but only the results sentence (missing 64 healthy adults)
        fx["claims"][0]["atoms"][0]["evidence"] = [fx["claims"][0]["atoms"][0]["evidence"][1]]
    neg("supported with missing claimed quantity", mut_missing_quantity, "quantities")

    # build locator for the negated memory sentence from the real sources
    q_mem = find_quote(sources, "Memory performance was not assessed in this trial.", "contradicts")

    def mut_extra(fx):
        a = fx["claims"][3]["atoms"][0]
        a["verdict"] = "contradicted"
        a["rationale"] = "Memory was not assessed, so the claim is contradicted."
        a["evidence"] = [q_mem]
        fx["claims"][3]["verdict"] = "contradicted"
        fx["claims"][3]["verdict_qualified"] = "contradicted"
    neg("unsupported extrapolation reported as contradicted", mut_extra, "contradicted")

    def mut_conflict_unqualified(fx):
        c6 = fx["claims"][5]
        c6["verdict"] = "supported"
        c6["verdict_qualified"] = "supported"
        for a in c6["atoms"]:
            a["verdict"] = "supported"
            a["conflicts"] = []
            a["evidence"] = [e for e in a["evidence"] if e["relation"] == "supports"]
            a["limitations"] = []
    neg("conflict collapsed into plain supported", mut_conflict_unqualified, "qualified")

    def mut_claim_verdict(fx):
        fx["claims"][0]["verdict"] = "partially_supported"
    neg("claim verdict inconsistent with atoms", mut_claim_verdict, "consistency")

    def mut_drop_preserved(fx):
        fx["claims"][6]["atoms"][0]["preserved"]["negation"] = False
    neg("preserved constraint altered (negation)", mut_drop_preserved, "preserved")

    def mut_short_rationale(fx):
        fx["claims"][3]["atoms"][0]["rationale"] = "not sure"
    neg("short rationale", mut_short_rationale, "rationale")

    # empty input -> failed without inventing
    empty = base / "empty"
    (empty / "input").mkdir(parents=True)
    (empty / "input" / "case.json").write_text(json.dumps({"case_id": "SELF-EMPTY", "output_contract": {"case_id": "x", "status": "ok|partial|failed"}}), encoding="utf-8")
    (empty / "input" / "task.md").write_text("no claims or sources provided", encoding="utf-8")
    for cmd in (["discover_input.py", "--input", str(empty / "input"), "--work", str(empty / "w")],
                ["extract_docs.py", "--input", str(empty / "input"), "--work", str(empty / "w")],
                ["split_claims.py", "--work", str(empty / "w")],
                ["retrieve_evidence.py", "--work", str(empty / "w")],
                ["assemble_outputs.py", "--input", str(empty / "input"), "--work", str(empty / "w"),
                 "--output", str(empty / "out")]):
        run([str(HERE / cmd[0])] + cmd[1:])
    er = jload(empty / "out" / "result.json", {})
    check("negative: empty input -> failed with no invented claims",
          er.get("status") == "failed" and er.get("summary", {}).get("n_claims") == 0 and er.get("case_id") == "SELF-EMPTY",
          (er.get("status"), er.get("case_id"), er.get("summary")))

    npass = sum(1 for c in CHECKS if c["ok"])
    nfail = len(CHECKS) - npass
    print()
    print(f"RESULT: {'PASS' if nfail == 0 else 'FAIL'} ({npass}/{len(CHECKS)} checks)")
    write_json(base / "selfcheck_results.json", {"n": len(CHECKS), "passed": npass, "failed": nfail, "checks": CHECKS})
    return 0 if nfail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
