#!/usr/bin/env python3
"""End-to-end self-check on a synthetic trend-analysis case (self-authored, fictional).

Runs discovery -> corpus extraction -> analysis schema -> stats -> validation gate ->
assembly, then 13 negative mutations that must each trip the intended gate. Also tests
the missing-analysis path. Writes example inputs/outputs when --examples-dir is given.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import read_json, write_json, write_text  # noqa: E402
from trend_stats import build_stats, build_view, check_claims  # noqa: E402
from validate_analysis import run_validation  # noqa: E402

TASK_MD = """# 合成自检案例：水稻冷害胁迫与根系微生物组的研究趋势（2016-2024）

请基于所给文献记录与协议，分析该方向的产出趋势、主题演化、各阶段代表作与研究空白。
本文件为 Skill 自检用的虚构材料，不是正式案例。
"""

NOTES_TXT = """# Reading notes (synthetic self-check material)

Open question (reported by R6): whether the root microbiome mediates chilling tolerance in rice remains untested under multi-year field conditions.

R4 reports that chilling stress reduced root microbiome alpha diversity, whereas R9 reports no significant change under a single site.

The supplied corpus covers 2016-2024 and mixes journal articles, preprints and reviews; citation counts are incomplete.
"""

RECORDS = [
    {"id": "R1", "title": "Chilling tolerance and rhizosphere microbiome of rice seedlings: a first survey", "year": 2016,
     "type": "journal-article", "venue": "Plant Stress", "keywords": ["chilling tolerance", "rhizosphere microbiome"],
     "cited_by_count": 12, "abstract": "First survey linking chilling tolerance phenotypes and rhizosphere microbiome in rice seedlings."},
    {"id": "R2", "title": "Low-temperature tolerance QTL revisited in a minor rice panel", "year": 2017,
     "type": "article", "venue": "Field Crops Research", "keywords": ["low-temperature tolerance", "MAS"],
     "cited_by_count": 3, "abstract": "A small panel QTL study; limited citations, early methodological contribution."},
    {"id": "R3", "title": "Root microbiota shifts under cold stress: a controlled seedling assay", "year": 2018,
     "type": "article", "venue": "Rice Science", "keywords": ["root microbiota", "chilling tolerance"],
     "cited_by_count": 21, "abstract": "Controlled seedling assay."},
    {"id": "R4", "title": "Chilling reduces root microbiome diversity in a two-season trial", "year": 2019,
     "type": "article", "venue": "Environmental Microbiology", "keywords": ["root microbiome", "cold tolerance"],
     "cited_by_count": 30, "abstract": "Two-season trial; diversity decreased."},
    {"id": "R5", "title": "A benchmark dataset for rice root microbiome under cold stress", "year": 2022, "online_year": 2021,
     "type": "article", "venue": "Scientific Data", "keywords": ["root microbiome", "chilling tolerance"],
     "cited_by_count": 44, "abstract": "Benchmark dataset and pipeline."},
    {"id": "R6", "title": "Microbiome-mediated chilling tolerance: a review of hypotheses", "year": 2020,
     "type": "review", "venue": "Trends in Plant Science", "keywords": ["cold tolerance", "rhizosphere microbiome", "transcriptomics"],
     "cited_by_count": 58, "abstract": "Review of hypotheses; mechanisms untested."},
    {"id": "R7", "title": "Transcriptomic and microbiome correlation under low-temperature stress", "year": 2021,
     "type": "article", "venue": "BMC Genomics", "keywords": ["transcriptomics", "chilling tolerance"],
     "cited_by_count": 18, "abstract": "Correlation only."},
    {"id": "R8", "title": "Preprint: marker-assisted selection for chilling tolerance in rice", "year": 2021,
     "type": "preprint", "venue": "bioRxiv", "keywords": ["MAS", "low-temperature tolerance"],
     "cited_by_count": None, "abstract": "Preprint."},
    {"id": "R9", "title": "No significant change in root microbiome diversity under field chilling: a single-site study", "year": 2022,
     "type": "article", "venue": "Field Crops Research", "keywords": ["rhizosphere microbiome", "cold tolerance"],
     "cited_by_count": 8, "abstract": "Single site; no significant change."},
    {"id": "R10", "title": "Conference abstract: cold tolerance loci and root microbiota", "year": 2022,
     "type": "conference-paper", "venue": "Rice Genetics Symposium", "keywords": ["cold tolerance", "root microbiota"],
     "cited_by_count": 1, "abstract": "Conference abstract."},
    {"id": "R11", "title": "Multi-year field validation of chilling tolerance and root microbiome", "year": 2023, "online_year": 2023,
     "type": "article", "venue": "New Phytologist", "keywords": ["chilling tolerance", "root microbiome"],
     "cited_by_count": 27, "abstract": "Multi-year field validation."},
    {"id": "R12", "title": "Root microbiome assembly under cold stress: a greenhouse time series", "year": 2024,
     "type": "article", "venue": "Plant Cell & Environment", "keywords": ["root microbiota", "low-temperature tolerance"],
     "cited_by_count": 5, "abstract": "Greenhouse time series."},
    {"id": "R13", "title": "Preprint: field chilling and rhizosphere microbiome, a multi-site report", "year": 2024,
     "type": "preprint", "venue": "bioRxiv", "keywords": ["rhizosphere microbiome", "cold tolerance"],
     "cited_by_count": 2, "abstract": "Preprint, multi-site."},
    {"id": "R14", "title": "Editorial: rice stress biology in a changing climate", "year": 2023,
     "type": "editorial", "venue": "Rice", "keywords": ["cold tolerance"],
     "cited_by_count": 0, "abstract": "Editorial, not a research study."},
]

OBJECTS = {"R1": ("seedling", "lab"), "R3": ("seedling", "lab"), "R4": ("field", "trial"),
           "R7": ("seedling", "lab"), "R9": ("field", "trial"), "R11": ("field", "trial"),
           "R12": ("seedling", "lab")}


def make_case(case_dir: Path):
    case_dir.mkdir(parents=True, exist_ok=True)
    case = {
        "case_id": "SELF-TREND-01",
        "task_instruction": "合成自检案例（虚构）：分析 2016-2024 年水稻冷害与根系微生物组文献的趋势、主题演化、代表作与空白。",
        "search_protocol": {
            "sources": ["OpenAlex", "Europe PMC"],
            "date_range": "2016-2024",
            "queries": ["(rice OR Oryza) AND (chilling tolerance OR cold tolerance) AND (root microbiome OR rhizosphere microbiome)"],
            "inclusion": "research articles, preprints, reviews, conference papers on rice cold stress and root microbiome",
            "exclusion": "editorials, non-rice studies, no year information",
            "retrieved_at": "2025-01-15",
        },
        "output_contract": ["case_id", "status", "result", "evidence", "uncertainties", "source_locations"],
        "records": RECORDS,
    }
    write_json(case_dir / "case.json", case)
    write_text(case_dir / "task.md", TASK_MD)
    write_text(case_dir / "notes.txt", NOTES_TXT)


def make_analysis(corpus, base_stats):
    recs = {r["record_id"]: r for r in corpus["records"]}
    a = {
        "case_id": "SELF-TREND-01",
        "research_question": "2016-2024 年水稻冷害胁迫与根系微生物组研究的时间趋势、主题演化、各阶段代表作与研究空白是什么？",
        "scope": {
            "sources": "OpenAlex + Europe PMC（case.json#search_protocol.sources）",
            "date_range": "2016-2024",
            "search_note": "使用 case.json 声明的检索式一次性检索，得到 14 条记录；未做补充检索",
            "inclusion_rules": ["研究论文/预印本/综述/会议论文", "对象为水稻冷害胁迫或根系微生物组"],
            "exclusion_rules": ["社论/非研究性文本", "非水稻研究", "无可判定年份"],
        },
        "time_basis": {
            "primary_field": "year",
            "rationale": "以期刊发表年（预印本为首次上线年）为主口径；online_year 仅用于口径敏感性检查",
            "alternate_fields": ["online_year"],
            "caveats": ["online_year 会把 R5 从 2022 提前到 2021；2021/2022 的年度边界对口径敏感",
                         "14 条记录中 13 条纳入，计数很小，年度变化仅为描述"],
        },
        "term_map": {
            "cold tolerance": ["cold tolerance", "chilling tolerance", "low-temperature tolerance"],
            "root microbiome": ["root microbiome", "rhizosphere microbiome", "root microbiota"],
            "marker-assisted selection": ["marker-assisted selection", "MAS"],
        },
        "ignore_terms": [],
        "excluded_records": [{"record_id": "R14", "reason": "社论（editorial），非研究论文，符合排除规则"}],
        "record_annotations": {rid: {"object": o, "scale": s} for rid, (o, s) in OBJECTS.items()},
        "periods": [
            {"id": "P1", "label": "方法奠基期", "start": 2016, "end": 2019,
             "rationale": "首批描述性与 QTL 研究，年度产出 1-2 篇，尚无组学规模数据集"},
            {"id": "P2", "label": "组学扩张期", "start": 2020, "end": 2022,
             "rationale": "综述、基准数据集、转录组关联与首次田间试验集中出现"},
            {"id": "P3", "label": "田间验证期", "start": 2023, "end": 2024,
             "rationale": "出现多年/多点田间验证与后续预印本"},
        ],
        "facts_vs_inference": {
            "facts": ["14 条记录中 13 条纳入统计（R14 为社论被排除）", "纳入记录年份跨度 2016-2024，其中 1 条有 online_year 且与 year 不同"],
            "inferences": ["2020-2022 年产出抬升可能与组学测序成本下降有关（推断，输入未提供直接证据）"],
            "unknowns": ["检索是否穷尽未知（仅使用 case.json 声明的检索协议）", "有 2 条记录缺被引数据，阶段内被引序不完整", "部分结论仅基于摘要，未读全文"],
        },
        "limitations": [
            "仅 13 条纳入记录，年度计数离散，不做显著性或因果推断",
            "主题标签来自输入关键词，未归并的同义标签可能造成主题计数偏差",
            "空白判断限于所给检索范围与材料，不代表全球研究空白",
        ],
        "run_notes": {"partial": False},
    }
    reps = {
        "P1": [
            {"record_id": "R1", "criteria": ["first_topic", "method_originality"],
             "reasons": ["首批把冷害表型与根际微生物组放进同一研究的工作（首个相关主题记录）"]},
            {"record_id": "R2", "criteria": ["long_tail", "first_topic"],
             "reasons": ["小样本 QTL 复检，被引低但最早补充遗传定位线索（长尾方法工作）"]},
        ],
        "P2": [
            {"record_id": "R5", "criteria": ["dataset_or_benchmark", "high_citation"],
             "reasons": ["公开的冷胁迫根系微生物组基准数据集，为后续复用提供数据基础"]},
            {"record_id": "R6", "criteria": ["review_of_stage", "high_citation"],
             "reasons": ["阶段综述，系统列出微生物介导冷害耐受的假设与未解问题"]},
            {"record_id": "R9", "criteria": ["long_tail", "boundary_shift"],
             "reasons": ["首个单点田间报告且报告“无显著变化”，与室内结果形成边界冲突"]},
        ],
        "P3": [
            {"record_id": "R11", "criteria": ["first_topic", "boundary_shift"],
             "reasons": ["首个多年田间验证，把结论从控制条件推进到多年田间尺度"]},
            {"record_id": "R13", "criteria": ["long_tail", "boundary_shift"],
             "reasons": ["低被引预印本但报告多点田间结果，属于易被总被引排序遗漏的长尾证据"]},
        ],
    }
    a["representative_stages"] = []
    for p in a["periods"]:
        a["representative_stages"].append({
            "stage_id": p["id"], "label": p["label"], "years": [p["start"], p["end"]],
            "representatives": reps[p["id"]],
            "coverage_note": f"覆盖 {p['start']}-{p['end']} 的研究论文、综述与预印本；长尾/低被引工作已单列",
        })
    a["conflicts"] = [{
        "topic": "冷害对根系微生物组多样性的影响方向",
        "claim_a": "R4 报告两季试验中根系微生物组 alpha 多样性下降",
        "claim_b": "R9 报告单点田间条件下多样性无显著变化",
        "records": ["R4", "R9"], "evidence_refs": ["case.json#records[3]", "case.json#records[8]"],
        "resolution": "unresolved：样本量、测序深度与冷害强度口径不同，输入未给出可裁决的统一测量",
    }]
    a["gaps"] = [
        {
            "gap_id": "G1", "type": "method_limitation",
            "statement": "在所给文献集内，冷害胁迫对根系微生物组的多年多点田间验证覆盖不足（仅单点或单季）",
            "scope": {"sources": "OpenAlex + Europe PMC（case.json#search_protocol.sources）", "date_range": "2016-2024",
                      "query_or_selection": "case.json#search_protocol.queries 的检索式 + 纳入/排除规则"},
            "existing_work_checked": [
                {"record_id": "R1", "covered": "室内苗期冷害表型与根际微生物组调查"},
                {"record_id": "R5", "covered": "公开基准数据集（控制条件）"},
                {"record_id": "R9", "covered": "单点单季田间报告"},
            ],
            "why_not_covered": "R1/R5 为控制条件，R9 仅单点单季且未检验多年冷害处理；均未回答多年多点田间条件下的效应与稳定性。",
            "search_exhaustiveness": "bounded", "confidence": "medium",
            "evidence_refs": ["b0001", "case.json#search_protocol.queries"],
            "boundary_note": "结论仅相对于 case.json 声明的检索范围与所给 14 条记录，不代表全球研究空白。",
        },
        {
            "gap_id": "G2", "type": "unanswered_question",
            "statement": "在所给文献集内，根系微生物组是否中介水稻冷害耐受仍缺少可检验的中介证据",
            "scope": {"sources": "OpenAlex + Europe PMC", "date_range": "2016-2024",
                      "query_or_selection": "检索式含 microbiome + chilling tolerance；纳入与排除规则同 G1"},
            "existing_work_checked": [
                {"record_id": "R6", "covered": "综述列出中介机制假设与待验证问题"},
                {"record_id": "R7", "covered": "转录组与微生物组的相关分析"},
            ],
            "why_not_covered": "R6 只提出假设未检验；R7 仅做相关分析，未设计中介/因果实验，无法确认中介路径。",
            "search_exhaustiveness": "bounded", "confidence": "low",
            "evidence_refs": ["b0001", "case.json#records[5]"],
            "boundary_note": "仅相对于所给文献集的检索范围；未做全文阅读，可能遗漏材料未收录的验证工作。",
        },
    ]
    return a


def build_claims(stats, analysis):
    tm = stats["topics"]
    ct = tm.get("cold tolerance", {})
    rm = tm.get("root microbiome", {})
    yc = stats["year_counts"]
    c1 = {"claim_id": "C1", "kind": "year_count", "params": {"year": 2021},
          "value": yc.get("2021", 0), "text": "2021 年所给文献集中有若干纳入记录（按发表年计）",
          "evidence_refs": ["case.json#records[8]"], "boundary": "仅统计所给文献集"}
    c2 = {"claim_id": "C2", "kind": "total_records", "params": {},
          "value": stats["coverage"]["n_records_included"], "text": "纳入统计的记录总数",
          "evidence_refs": ["case.json#search_protocol.inclusion"], "boundary": "存在 1 条被排除的社论"}
    c3 = {"claim_id": "C3", "kind": "topic_count", "params": {"topic": "cold tolerance"},
          "value": ct.get("total"), "text": "归并后使用 cold tolerance 主题的记录数",
          "evidence_refs": ["case.json#records[0]"], "boundary": "主题来自输入关键词并归并同义变体"}
    c4 = {"claim_id": "C4", "kind": "topic_first_year", "params": {"topic": "root microbiome"},
          "value": rm.get("first_year"), "text": "root microbiome 主题在语料中的首次出现年份",
          "evidence_refs": ["case.json#records[0]"], "boundary": "以所给文献集为限"}
    c5 = {"claim_id": "C5", "kind": "growth_delta", "params": {"start_year": 2016, "end_year": 2024},
          "value": yc.get("2024", 0) - yc.get("2016", 0), "text": "末年与首年记录数之差（描述性）",
          "evidence_refs": ["case.json#records[11]"], "boundary": "不是显著性检验"}
    c6 = {"claim_id": "C6", "kind": "topic_period_count", "params": {"topic": "cold tolerance", "period_id": "P2"},
          "value": (ct.get("counts_per_period") or {}).get("P2"), "text": "组学扩张期（P2, 2020-2022）cold tolerance 主题记录数",
          "evidence_refs": ["case.json#records[6]"], "boundary": "阶段边界由分析者定义并给出依据"}
    c7 = {"claim_id": "C7", "kind": "type_count", "params": {"type": "preprint"},
          "value": sum(1 for r in stats["record_index"].values() if r["type"] == "preprint"),
          "text": "纳入记录中预印本数量（提示检索口径含预印本）",
          "evidence_refs": ["case.json#records[7]"], "boundary": "预印本可能后续正式发表"}
    return [c1, c2, c3, c4, c5, c6, c7]


def run_cmd(args, expect=0):
    r = subprocess.run(args, capture_output=True, text=True)
    if r.returncode != expect:
        raise AssertionError(f"cmd failed rc={r.returncode} (expected {expect}): {' '.join(map(str, args))}\nSTDOUT:\n{r.stdout[-2000:]}\nSTDERR:\n{r.stderr[-2000:]}")
    return r


def copy_work(src: Path, dst: Path):
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True)
    for name in ("corpus.json", "blocks.json", "materials.txt", "materials.json", "input_manifest.json"):
        if (src / name).exists():
            shutil.copy2(src / name, dst / name)
    return dst


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default=None)
    ap.add_argument("--examples-dir", default=None)
    a = ap.parse_args()
    tmp_root = Path(a.work) if a.work else Path(tempfile.mkdtemp(prefix="trend-selfcheck-"))
    if tmp_root.exists():
        shutil.rmtree(tmp_root)
    tmp_root.mkdir(parents=True)
    inp = tmp_root / "input"
    work = tmp_root / "work"
    out = tmp_root / "output"
    make_case(inp)

    results = []

    def check(name, cond, detail=""):
        results.append({"name": name, "ok": bool(cond), "detail": detail})
        print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail and not cond else ""))

    # --- positive path through the CLIs
    r = run_cmd([sys.executable, str(HERE / "probe_env.py"), "--work", str(work), "--input", str(inp)])
    check("probe_env runs", (work / "env.json").exists())
    r = run_cmd([sys.executable, str(HERE / "discover_input.py"), "--input", str(inp), "--work", str(work)])
    man = read_json(work / "input_manifest.json")
    check("discover: case_id", man["case_id"] == "SELF-TREND-01", str(man.get("case_id")))
    kinds = {v.get("kind") for v in man["output_contract"].values()}
    check("discover: contract mapped", "result" in man["output_contract"] and
          {"result", "evidence_matrix", "uncertainties"} <= kinds, str(man["output_contract"]))
    r = run_cmd([sys.executable, str(HERE / "extract_corpus.py"), "--input", str(inp), "--work", str(work)])
    corpus = read_json(work / "corpus.json")
    check("extract: 14 records", len(corpus["records"]) == 14, str(len(corpus["records"])))
    check("extract: blocks from notes", corpus["n_blocks"] >= 1 and any(b["file"] == "notes.txt" for b in read_json(work / "blocks.json")))
    check("extract: years parsed", sum(1 for x in corpus["records"] if x["year"]) == 14)

    analysis = make_analysis(corpus, None)
    write_json(work / "analysis.json", analysis)
    view = build_view(corpus, analysis)
    base = build_stats(corpus, analysis, view)
    analysis["claims"] = build_claims(base, analysis)
    write_json(work / "analysis.json", analysis)
    r = run_cmd([sys.executable, str(HERE / "trend_stats.py"), "--work", str(work)])
    stats = read_json(work / "stats.json")
    check("stats: year counts sum == dated included", sum(stats["year_counts"].values()) == stats["coverage"]["n_dated"])
    check("stats: excluded R14", stats["coverage"]["n_records_excluded"] == 1)
    check("stats: 3 periods computed", [p["count"] for p in stats["periods"]] and len(stats["periods"]) == 3)
    check("stats: topic variants merged", set(stats["topics"].get("root microbiome", {}).get("variants", [])) >=
          {"root microbiome", "rhizosphere microbiome", "root microbiota"})
    check("stats: gap matrix has cells", len(stats["gap_matrix"].get("cells", [])) > 0)
    check("stats: claims all matched", all(c["match"] for c in stats["claims_check"]) and len(stats["claims_check"]) == 7,
          str([(c["claim_id"], c["declared"], c["computed"]) for c in stats["claims_check"] if not c["match"]]))
    check("stats: alt-year discrepancy detected", any(d["field"] == "online_year" and d["moved_records"] for d in stats["year_field_discrepancies"]))

    r = run_cmd([sys.executable, str(HERE / "validate_analysis.py"), "--work", str(work)])
    val = read_json(work / "validation.json")
    check("validate: PASS", val["ok"], json.dumps(val.get("errors"), ensure_ascii=False)[:500])
    r = run_cmd([sys.executable, str(HERE / "assemble_outputs.py"), "--input", str(inp), "--work", str(work), "--output", str(out)])
    names = {p.name for p in out.iterdir() if p.is_file()}
    for need in ("trend_report.md", "result.json", "year_counts.json", "topic_evolution.json",
                 "representative_works.json", "gaps.json", "claims.json", "uncertainties.json", "evidence_matrix.csv"):
        check(f"assemble: {need}", need in names and (out / need).stat().st_size > 0)
    res = read_json(out / "result.json")
    check("result: status ok", res["status"] == "ok", res.get("status"))
    check("result: case_id", res["case_id"] == "SELF-TREND-01")
    for f in ("case_id", "status", "result", "evidence", "uncertainties", "source_locations"):
        check(f"result: contract field {f}", f in res)
    check("result: contract outputs materials", all((out / f).exists() for f in res.get("outputs", {}).values()))
    rep_md = (out / "trend_report.md").read_text()
    for sec in ("## 1.", "## 2.", "## 3.", "## 4.", "## 5.", "## 6.", "## 7.", "## 8.", "## 9.", "## 10."):
        check(f"report: section {sec}", sec in rep_md)
    check("report: no global gap wording", "完全空白" not in rep_md and "无人研究" not in rep_md)
    check("report: year basis caveat", "online_year" in rep_md)
    check("report: recompute table", "复算值" in rep_md)
    em = (out / "evidence_matrix.csv").read_text().splitlines()
    check("evidence_matrix: header+rows", len(em) == 15 and em[0].startswith("record_id,"), str(len(em)))

    # --- negative mutations
    def mutate(name, fn, expect_codes, expect_ok=False):
        neg = copy_work(work, tmp_root / ("neg_" + name))
        an = json.loads(json.dumps(analysis))
        fn(an)
        write_json(neg / "analysis.json", an)
        res_ = run_validation(neg)
        codes = {e["code"] for e in res_["errors"]}
        ok = all(c in codes for c in expect_codes) and (res_["ok"] == expect_ok)
        check(f"negative[{name}] -> {expect_codes}", ok,
              f"got {sorted(codes)}")
        return res_

    mutate("claim_value", lambda x: x["claims"][0].__setitem__("value", (x["claims"][0]["value"] or 0) + 1), ["E_CLAIM_VALUE"])
    mutate("gap_no_existing", lambda x: x["gaps"][0].__setitem__("existing_work_checked", []), ["E_GAP_EXISTING"])
    mutate("gap_overclaim", lambda x: x["gaps"][0].__setitem__("statement", "该问题完全空白，无人研究"), ["E_GAP_OVERCLAIM"])
    mutate("gap_soft_overclaim", lambda x: x["gaps"][0].__setitem__("statement", "在所给文献集中该方向尚无研究"), ["E_GAP_OVERCLAIM"])
    mutate("rep_unknown", lambda x: x["representative_stages"][0]["representatives"][0].__setitem__("record_id", "R99"), ["E_REP_RECORD_UNKNOWN"])
    mutate("rep_citation_only", lambda x: (x["representative_stages"][0].__setitem__("representatives",
           [{"record_id": "R4", "criteria": ["high_citation"], "reasons": ["被引最高的一条记录，作为代表作"]}])), ["E_REP_ONLY_CITATION", "E_REP_CRITERIA"])
    mutate("period_coverage", lambda x: x["periods"][-1].__setitem__("end", 2023), ["E_PERIODS_COVERAGE"])
    mutate("claim_bad_ref", lambda x: x["claims"][0].__setitem__("evidence_refs", ["b9999"]), ["E_CLAIM_REFS"])
    mutate("term_dup", lambda x: x["term_map"].__setitem__("cold stress", ["cold tolerance"]), ["E_TERM_MAP_DUP"])
    mutate("excluded_unknown", lambda x: x["excluded_records"].append({"record_id": "R99", "reason": "unknown record"}), ["E_EXCLUDED_RECORD"])
    mutate("no_facts_inference", lambda x: x.pop("facts_vs_inference", None), ["E_FACTS_INFERENCE"])
    mutate("time_caveats_empty", lambda x: x["time_basis"].__setitem__("caveats", []), ["E_TIME_BASIS"])
    mutate("gap_scope_empty", lambda x: x["gaps"][0]["scope"].__setitem__("sources", ""), ["E_GAP_SCOPE"])
    def _all_citation(x):
        for st in x["representative_stages"]:
            st["representatives"] = [{"record_id": st["representatives"][0]["record_id"],
                                      "criteria": ["high_citation"],
                                      "reasons": ["被引排序靠前，仅作示例记录展示"]}]
    mutate("all_citation_only", _all_citation, ["E_REP_LONG_TAIL"])
    mutate("gap_unknown_record", lambda x: x["gaps"][0]["existing_work_checked"][0].__setitem__("record_id", "R99"), ["E_GAP_RECORD_UNKNOWN"])
    mutate("stage_missing", lambda x: x["representative_stages"].pop(0), ["E_REP_STAGE_MISSING"])
    mutate("conflict_no_refs", lambda x: x["conflicts"][0].__setitem__("evidence_refs", []), ["E_CONFLICT_REFS"])

    # --- missing analysis path (honest partial/failed)
    noan = copy_work(work, tmp_root / "noanalysis")
    out2 = tmp_root / "output_noanalysis"
    r = run_cmd([sys.executable, str(HERE / "assemble_outputs.py"), "--input", str(inp), "--work", str(noan), "--output", str(out2)])
    res2 = read_json(out2 / "result.json")
    check("missing analysis: status partial", res2["status"] == "partial", res2.get("status"))
    check("missing analysis: honest limitation recorded", any("analysis.json" in e["msg"] for e in res2["validation"]["errors"]))
    check("missing analysis: report still written", (out2 / "trend_report.md").exists())

    # --- determinism of stats (same inputs -> same stats without claims_check order)
    s1 = build_stats(corpus, analysis)
    s2 = build_stats(corpus, analysis)
    check("determinism: stats identical", s1["year_counts"] == s2["year_counts"] and s1["topics"] == s2["topics"])

    # --- summary
    n_ok = sum(1 for x in results if x["ok"])
    print(f"RESULT: {'PASS' if n_ok == len(results) else 'FAIL'} ({n_ok}/{len(results)} checks)")
    write_json(tmp_root / "selfcheck_results.json", {"ok": n_ok == len(results), "checks": results})

    # --- examples
    if a.examples_dir:
        ex = Path(a.examples_dir)
        syn = ex / "synthetic_case"
        eo = ex / "example_output"
        for d in (syn, eo):
            if d.exists():
                shutil.rmtree(d)
            d.mkdir(parents=True)
        for f in ("case.json", "task.md", "notes.txt"):
            shutil.copy2(inp / f, syn / f)
        for p in out.iterdir():
            if p.is_file():
                shutil.copy2(p, eo / p.name)
        shutil.copy2(work / "analysis.json", eo / "analysis.input.example.json")
        shutil.copy2(work / "validation.json", eo / "validation.output.example.json")
        write_text(ex / "README.md",
                   "# 示例（合成自检案例，非正式案例答案）\n\n"
                   "- `synthetic_case/`：自造虚构的 2016-2024 水稻冷害与根系微生物组文献集（14 条记录，含 1 条社论被排除、"
                   "2 条 online_year 与 year 不同、2 条主题同义变体、1 条综述、2 条预印本、2 条缺被引数据）+ 检索协议 + notes。\n"
                   "- `example_output/`：本 Skill 在该合成案例上的**示例输出**（`case_id=SELF-TREND-01`，不是正式案例结果），"
                   "由 `scripts/selfcheck.py` 生成；`analysis.input.example.json` 为 Agent 按 schema 写入的分析输入。\n\n"
                   "复现：`python3 scripts/selfcheck.py --work /tmp/trend-selfcheck`\n")
    sys.exit(0 if n_ok == len(results) else 1)


if __name__ == "__main__":
    main()
