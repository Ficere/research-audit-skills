#!/usr/bin/env python3
"""End-to-end self-check on the SYNTHETIC example (not a hidden organizer case).

Runs the real scripts, then asserts extraction / locator / dedupe / gate behaviour,
including negative cases (fabricated quote, reference-list title, missing page) and
an optional tiny PDF fallback. Python 3 stdlib only.

Usage: python3 scripts/selfcheck.py --work /tmp/browser-selfcheck
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True
import zlib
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


def make_tiny_pdf(path: Path):
    """A minimal text PDF (one page) for exercising the PDF fallback route."""
    lines = ["Effects of Rhythmic Light on Sleep Onset in Adults", "Figure 2. Sleep onset latency by condition.",
             "doi:10.5555/jsyn.2024.001"]
    content = "BT /F1 12 Tf 72 720 Td 14 TL " + " ".join(
        "(" + ln.replace("(", "\\(").replace(")", "\\)") + ") Tj T*" for ln in lines) + " ET"
    objs = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(content)} >>\nstream\n{content}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = "%PDF-1.4\n"
    offsets = []
    for i, o in enumerate(objs, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{o}\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n"
    for off in offsets:
        out += f"{off:010d} 00000 n \n"
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
    path.write_bytes(out.encode("latin-1"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/tmp/browser-selfcheck")
    a = ap.parse_args()
    base = Path(a.work)
    if base.exists():
        shutil.rmtree(base)
    w = base / "work"
    o = base / "out"
    w.mkdir(parents=True)
    case_dir = base / "case"
    shutil.copytree(SKILL / "examples" / "synthetic_case", case_dir)

    run([str(HERE / "probe_env.py"), "--work", str(w)])
    run([str(HERE / "discover_input.py"), "--input", str(case_dir), "--work", str(w)])
    run([str(HERE / "extract_docs.py"), "--input", str(case_dir), "--work", str(w)])
    run([str(HERE / "page_parser.py"), "--input", str(case_dir), "--work", str(w)])
    run([str(HERE / "extract_citation.py"), "--input", str(case_dir), "--work", str(w)])
    run([str(HERE / "locate_target.py"), "--work", str(w), "--from-brief"])
    r = run([str(HERE / "verify_evidence.py"), "--work", str(w)], expect=0)
    run([str(HERE / "browser_capture.py"), "--snapshot", str(case_dir / "publisher.html"),
         "--label", "publisher", "--work", str(w)])
    run([str(HERE / "record_op.py"), "--work", str(w), "--action", "user_confirmed",
         "--detail", "synthetic self-check: confirmed capture route is source_snapshot"])
    run([str(HERE / "make_mv3.py"), "--work", str(w)])
    run([str(HERE / "assemble_outputs.py"), "--input", str(case_dir), "--work", str(w), "--output", str(o)])

    brief = jload(w / "brief.json", {})
    pages = jload(w / "pages.json", [])
    page = pages[0]
    cit = jload(w / "citation.json", {})
    refs = jload(w / "references.json", {})
    locs = jload(w / "locators.json", {})
    val = jload(w / "validation.json", {})
    env = jload(w / "environment.json", {})
    result = jload(o / "result.json", {})
    perms = jload(o / "permissions.json", {})
    ops = jload(o / "operation_log.json", {})
    ext = jload(w / "extension.json", {})

    check("case_id discovered from case.json", brief.get("case_id") == "SELF-BROWSER-01", brief.get("case_id"))
    check("contract keys captured", set(brief.get("output_contract_keys", [])) ==
          {"case_id", "status", "citation", "references", "locators", "operations", "permissions",
           "evidence", "uncertainties"})
    check("targets discovered from explicit list only",
          [t["target"] for t in brief["hints"]["locate_targets"]] ==
          ["Figure 2", "Table 1", "Methods", "The response rate was 82.4%", "Figure 9"],
          brief["hints"]["locate_targets"])
    check("main node is article", page.get("main_tag") == "article", page.get("main_tag"))
    main_text = "\n".join(b["text"] for b in page["blocks"])
    check("reference list excluded from main blocks",
          "Light exposure timing and sleep architecture" not in main_text)
    check("sidebar excluded from main blocks", "A Randomized Trial of Blue Light Filters" not in main_text)
    check("reference entries captured separately", len(page["references"]) == 5,
          len(page["references"]))
    check("title is current paper, not sidebar/reference",
          cit["title"]["value"] == "Effects of Rhythmic Light on Sleep Onset in Adults: A Randomized Crossover Trial",
          cit["title"])
    check("title field not reference-like", cit["title_checks"]["chosen_is_reference_like"] is False)
    check("two authors aggregated from citation_author",
          [a["full"] for a in cit["authors"]["value"]] == ["Wei Chen", "Maria Garcia"],
          cit["authors"]["value"])
    check("journal/year/volume/issue/pages/doi correct",
          cit["journal"]["value"] == "Journal of Synthetic Sleep Research" and cit["year"]["value"] == 2024
          and cit["volume"]["value"] == "12" and cit["issue"]["value"] == "3"
          and cit["pages"]["value"] == "210-224" and cit["doi"]["value"] == "10.5555/jsyn.2024.001")
    check("doi checks carried", cit["doi"]["checks"]["syntax_valid"] is True)
    check("title evidence source is citation_title meta", cit["title"]["source"] == "meta[citation_title]")
    check("references deduped by DOI", refs["n_raw"] == 5 and refs["n_deduped"] == 4
          and refs["n_duplicates_merged"] == 1, (refs["n_raw"], refs["n_deduped"], refs["n_duplicates_merged"]))
    check("duplicate merge recorded", refs["duplicates_merged"][0]["match"] == "doi")
    check("structured reference parse has year+doi",
          any(e.get("doi") == "10.5555/smr.2021.056" and e.get("year") == 2021 for e in refs["entries"]))
    q = {x["target"]: x for x in locs["queries"]}
    check("Figure 2 located at caption block",
          q["Figure 2"]["status"] == "matched" and q["Figure 2"]["best"]["anchor"].startswith("P1:b")
          and q["Figure 2"]["best"]["quote"].startswith("Figure 2."))
    check("Table 1 located at caption block",
          q["Table 1"]["status"] == "matched" and q["Table 1"]["best"]["quote"].startswith("Table 1."))
    check("Methods section located at heading",
          q["Methods"]["status"] == "matched" and "Methods" in q["Methods"]["best"]["quote"]
          and q["Methods"]["best"]["section"] == "2. Methods")
    check("response-rate sentence located exactly",
          q["The response rate was 82.4%"]["status"] == "matched"
          and q["The response rate was 82.4%"]["best"]["quote"] == "The response rate was 82.4%")
    check("missing Figure 9 reported not_found with no anchor",
          q["Figure 9"]["status"] == "not_found" and q["Figure 9"]["best"] is None)
    check("figure/table ambiguity deduped across HTML+PDF copies",
          all(x["status"] != "ambiguous" for x in locs["queries"]))
    check("validation gate PASS", val.get("status") == "PASS" and not val.get("violations"), val.get("violations"))
    check("cross-origin iframe detected", len(page["iframes"]) == 2 and
          any(not f["same_origin_likely"] for f in page["iframes"]))
    check("cross-origin iframe recorded as restricted",
          any(b["kind"] == "cross_origin_iframe" for b in perms["blocked_or_restricted"]))
    check("minimal permissions activeTab/scripting/storage",
          [p["permission"] for p in perms["minimal_set"]] == ["activeTab", "scripting", "storage"])
    check("no wildcard host permission in extension manifest",
          ext["validation"]["status"] == "PASS" and manifest_ok(w / "extension" / "manifest.json"))
    check("JS syntax checks passed",
          all(c["ok"] is not False for c in ext.get("js_checks", [])))
    check("result.json has case_id + every contract field",
          result.get("case_id") == "SELF-BROWSER-01" and
          all(k in result for k in brief["output_contract_keys"]) and result.get("status") == "ok")
    check("operation log records capture route and page version",
          ops.get("routes") == ["source_snapshot"] and ops["page_versions"][0]["sha256"]
          and any(s["action"] == "locate_target" for s in ops["steps"]))
    check("manual operation recorded", any(s.get("action") == "user_confirmed" for s in ops["steps"]))
    check("outputs are text-only extensions",
          all(p.suffix.lower() in {".md", ".json", ".jsonl", ".py", ".csv", ".txt", ".svg", ".html",
                                   ".yaml", ".yml", ".ris", ".bib", ".js"} for p in o.rglob("*") if p.is_file()),
          [p.name for p in o.rglob("*") if p.is_file() and p.suffix.lower() not in {".md", ".json", ".txt"}])

    # ---------------- negative 1: fabricated quote fails the gate
    bad = base / "neg1"
    shutil.copytree(w, bad)
    c = jload(bad / "citation.json", {})
    c["title"]["evidence"]["quote"] = "Fabricated title not in the page"
    (bad / "citation.json").write_text(json.dumps(c, ensure_ascii=False, indent=2), encoding="utf-8")
    r = run([str(HERE / "verify_evidence.py"), "--work", str(bad)], expect=1)
    v = jload(bad / "validation.json", {})
    check("negative: fabricated quote rejected", r.returncode == 1 and v.get("status") == "FAIL"
          and any("title" in x["check"] for x in v.get("violations", [])))

    # ---------------- negative 2: reference-list title rejected
    bad2 = base / "neg2"
    shutil.copytree(w, bad2)
    c = jload(bad2 / "citation.json", {})
    c["title"]["value"] = "Blue light filters and insomnia: a meta-analysis"
    (bad2 / "citation.json").write_text(json.dumps(c, ensure_ascii=False, indent=2), encoding="utf-8")
    r = run([str(HERE / "verify_evidence.py"), "--work", str(bad2)], expect=1)
    v = jload(bad2 / "validation.json", {})
    check("negative: reference-list title rejected", r.returncode == 1 and
          any("reference-list" in x["detail"] for x in v.get("violations", [])))

    # ---------------- negative 3: missing page => honest partial, no invented citation
    empty = base / "empty"
    (empty / "input").mkdir(parents=True)
    (empty / "input" / "case.json").write_text(json.dumps(
        {"case_id": "SELF-EMPTY", "task_instruction": "no materials", "output_contract": {"case_id": "x", "status": "ok|partial|failed"}}),
        encoding="utf-8")
    (empty / "input" / "task.md").write_text("no materials provided", encoding="utf-8")
    for cmd in (["probe_env.py", "--work", str(empty / "work")],
                ["discover_input.py", "--input", str(empty / "input"), "--work", str(empty / "work")],
                ["extract_docs.py", "--input", str(empty / "input"), "--work", str(empty / "work")],
                ["page_parser.py", "--input", str(empty / "input"), "--work", str(empty / "work")],
                ["extract_citation.py", "--input", str(empty / "input"), "--work", str(empty / "work")],
                ["assemble_outputs.py", "--input", str(empty / "input"), "--work", str(empty / "work"),
                 "--output", str(empty / "out")]):
        run([str(HERE / cmd[0])] + cmd[1:])
    res_empty = jload(empty / "out" / "result.json", {})
    check("negative: empty input -> failed status, no invented title",
          res_empty.get("status") == "failed" and res_empty.get("primary_citation") == {}
          and res_empty.get("case_id") == "SELF-EMPTY")

    # ---------------- negative 4: missing HTML path handled by capture fallback
    r = subprocess.run([sys.executable, str(HERE / "browser_capture.py"), "--snapshot", str(base / "nope.html"),
                        "--label", "x", "--work", str(w)], capture_output=True, text=True)
    check("negative: missing snapshot returns code 2 and no fake capture",
          r.returncode == 2 and not (w / "capture_x.json").exists())

    # ---------------- PDF fallback route
    pdfcase = base / "pdfcase"
    (pdfcase / "in").mkdir(parents=True)
    make_tiny_pdf(pdfcase / "in" / "paper.pdf")
    (pdfcase / "in" / "case.json").write_text(json.dumps({"case_id": "SELF-PDF-01",
                                                          "output_contract": {"case_id": "x", "status": "ok|partial|failed"}}),
                                               encoding="utf-8")
    (pdfcase / "in" / "task.md").write_text("locate Figure 2 in the PDF", encoding="utf-8")
    for cmd in (["discover_input.py", "--input", str(pdfcase / "in"), "--work", str(pdfcase / "w")],
                ["extract_docs.py", "--input", str(pdfcase / "in"), "--work", str(pdfcase / "w")],
                ["page_parser.py", "--input", str(pdfcase / "in"), "--work", str(pdfcase / "w")],
                ["extract_citation.py", "--input", str(pdfcase / "in"), "--work", str(pdfcase / "w")],
                ["locate_target.py", "--work", str(pdfcase / "w"), "--target", "Figure 2", "--kind", "figure"],
                ["verify_evidence.py", "--work", str(pdfcase / "w")],
                ["assemble_outputs.py", "--input", str(pdfcase / "in"), "--work", str(pdfcase / "w"),
                 "--output", str(pdfcase / "out")]):
        run([str(HERE / cmd[0])] + cmd[1:])
    src = jload(pdfcase / "w" / "sources.json", {})
    pdf_src = [s for s in src.get("sources", []) if s["path"].endswith(".pdf")]
    l = jload(pdfcase / "w" / "locators.json", {}).get("queries", [])
    check("pdf fallback: text extracted from minimal PDF",
          bool(pdf_src) and pdf_src[0]["pages"] and pdf_src[0]["route"] != "failed", pdf_src and pdf_src[0].get("route"))
    check("pdf fallback: Figure 2 located with S-source anchor",
          bool(l) and l[0]["status"] == "matched" and l[0]["best"]["anchor"].startswith("S"),
          l and l[0].get("best"))
    check("pdf fallback: DOI found in PDF text",
          (jload(pdfcase / "w" / "citation.json", {}).get("doi") or {}).get("value") == "10.5555/jsyn.2024.001")

    npass = sum(1 for c in CHECKS if c["ok"])
    nfail = len(CHECKS) - npass
    print()
    print(f"RESULT: {'PASS' if nfail == 0 else 'FAIL'} ({npass}/{len(CHECKS)} checks)")
    (base / "selfcheck_results.json").write_text(json.dumps(
        {"n": len(CHECKS), "passed": npass, "failed": nfail, "checks": CHECKS}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    return 0 if nfail == 0 else 1


def manifest_ok(path: Path):
    try:
        m = json.loads(path.read_text(encoding="utf-8"))
        return m.get("manifest_version") == 3 and "<all_urls>" not in json.dumps(m)
    except Exception:
        return False


if __name__ == "__main__":
    sys.exit(main())
