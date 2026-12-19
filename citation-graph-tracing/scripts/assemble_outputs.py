#!/usr/bin/env python3
"""assemble_outputs.py — turn work/graph.json into the final readable deliverables in /app/output.

Always writes: literature_set.json, literature_set.csv, citation_edges.json, identity_clusters.json,
paths.json, evidence_log.json, gaps.json, trace_report.md, result.json.
Also honours every field of the case's output_contract: the mapped file is written to the
requested relative path and result.json[field] = that path.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import citationlib as L

CSV_COLS = ["work_id", "primary_id", "title", "authors", "year", "venue", "type", "relation",
            "backward_hop", "forward_hop", "tier", "score", "retracted", "flags", "evidence_count"]


def safe_rel(target: str) -> str:
    t = (target or "").replace("\\", "/").lstrip("/")
    parts = [p for p in t.split("/") if p not in ("", ".", "..")]
    return "/".join(parts) if parts else "artifact.json"


def map_contract(key: str, target: str) -> str:
    k = (key + " " + (target or "")).lower()
    ext = Path(target or "").suffix.lower()
    if any(w in k for w in ("identity", "cluster", "dedup", "merge", "去重", "身份")):
        return "identity"
    if any(w in k for w in ("path", "chain", "route", "路径", "链路")):
        return "paths"
    if any(w in k for w in ("edge", "graph", "citation_edges", "引用边", "连线")):
        return "edges"
    if any(w in k for w in ("gap", "missing", "coverage", "缺口", "遗漏")):
        return "gaps"
    if any(w in k for w in ("evidence", "log", "audit", "证据", "记录")):
        return "evidence"
    if ext == ".csv":
        return "lit_csv"
    if ext == ".md" or any(w in k for w in ("report", "summary", "报告", "说明")):
        return "report"
    return "lit_json"


def works_csv(works) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(CSV_COLS)
    for x in works:
        w.writerow([
            x.get("work_id", ""), x.get("primary_id", ""), x.get("title", ""),
            "; ".join(x.get("authors", [])[:6]), x.get("year") or "", x.get("venue", ""),
            x.get("type", ""), x.get("relation", ""),
            x.get("hops", {}).get("backward") if x.get("hops") else "",
            x.get("hops", {}).get("forward") if x.get("hops") else "",
            x.get("tier", ""), x.get("score", ""), str(bool(x.get("retracted"))).lower(),
            ";".join(x.get("flags", [])), len(x.get("evidence", [])),
        ])
    return buf.getvalue()


def render_report(graph, lit, edges_doc, paths_doc, identity, gaps_doc) -> str:
    seed = graph.get("seed") or {}
    cov = graph.get("coverage") or {}
    st = graph.get("stopping") or {}
    works = lit.get("works", [])
    L_ = []
    L_.append("# 引文追踪与关联文献发现报告")
    L_.append("")
    L_.append("- case_id: `%s`" % lit.get("case_id", ""))
    L_.append("- 状态: **%s**" % lit.get("status", ""))
    L_.append("- 种子论文: **%s** (%s, %s)" % (seed.get("title") or "(no title)", seed.get("primary_id") or "no-id",
                                               seed.get("year") or "n.d."))
    L_.append("- 检索范围: 仅 /input 内保留的引文快照（%d 个文件、%d 条原始记录 → %d 篇合并后作品、%d 条引用边）" % (
        cov.get("files_scanned", 0), cov.get("n_raw_works", 0), cov.get("n_clusters", 0), cov.get("n_edges", 0)))
    L_.append("- 追踪方向: 后向（种子引用的文献）深度 %s / 前向（引用种子的文献）深度 %s；每节点最多 %s 条边" % (
        st.get("backward", {}).get("requested_depth", "-"), st.get("forward", {}).get("requested_depth", "-"),
        st.get("backward", {}).get("max_branch", graph.get("request", {}).get("max_branch", "-"))))
    counts = lit.get("counts", {})
    L_.append("- 结果计数: 总 %d 篇 ｜ %s" % (counts.get("total", 0), json.dumps(counts.get("by_relation", {}), ensure_ascii=False)))
    L_.append("")
    L_.append("## 1. 文献集（按关系与跳数排序）")
    L_.append("")
    L_.append("| # | 关系 | 后向跳 | 前向跳 | 层级 | 年份 | 标题 | 主标识 | 证据数 |")
    L_.append("|---|---|---|---|---|---|---|---|---|")
    for i, x in enumerate(works, 1):
        title = (x.get("title") or "").replace("|", "\\|")[:110]
        L_.append("| %d | %s | %s | %s | %s | %s | %s | %s | %d |" % (
            i, x.get("relation", ""), (x.get("hops") or {}).get("backward") or "-",
            (x.get("hops") or {}).get("forward") or "-", x.get("tier", ""), x.get("year") or "-",
            title or "(no title)", (x.get("primary_id") or "-").replace("|", "\\|"),
            len(x.get("evidence", []))))
    L_.append("")
    L_.append("### 1.1 入选依据（每篇至少一条可回指证据）")
    L_.append("")
    for x in works:
        if x.get("relation") == "seed":
            L_.append("- **%s** [seed]：%s" % (x.get("primary_id") or x.get("work_id"), "; ".join(x.get("reasons", [])) or "种子"))
            continue
        ev = x.get("evidence", [])
        locs = []
        for e in ev[:3]:
            loc = "%s@%s#%s" % (e.get("source", ""), e.get("file", ""), e.get("pointer", ""))
            locs.append(loc)
        L_.append("- **%s** [%s]：%s ｜ 证据: %s" % (
            x.get("primary_id") or x.get("work_id"), x.get("relation", ""),
            "; ".join(x.get("reasons", [])) or "-", " ; ".join(locs) or "identity-only"))
    L_.append("")
    L_.append("## 2. 关联文献发现（不直接引用种子或未在追踪路径上）")
    L_.append("")
    rel = [x for x in works if x.get("relation") == "related"]
    if rel:
        L_.append("| 标题 | 年份 | 分数 | 层级 | 共享参考文献 | 共被引 | 共享作者 | 主题重叠 | 依据 |")
        L_.append("|---|---|---|---|---|---|---|---|---|")
        for x in rel:
            s = x.get("signals") or {}
            L_.append("| %s | %s | %s | %s | %d | %d | %s | %s | %s |" % (
                (x.get("title") or "").replace("|", "\\|")[:80], x.get("year") or "-", x.get("score", "-"),
                x.get("tier", ""), len(s.get("shared_references", [])), len(s.get("co_cited_by", [])),
                ", ".join(s.get("shared_authors", [])) or "-", s.get("topic_overlap", "-"),
                "; ".join(x.get("reasons", []))[:120] or "-"))
        L_.append("")
        L_.append("说明：关联文献不等于引用关系；共享参考文献=文献耦合，共被引=被同一批施引文献一起引用。分数为可解释加权和（耦合/共被引各 2 分、共享作者 1.5 分、主题 2 分、与追踪节点相连 0.25 分/条）。")
    else:
        L_.append("（本快照中没有满足关联阈值且未进入追踪路径的候选。）")
    L_.append("")
    L_.append("## 3. 身份合并与版本处理")
    L_.append("")
    merged = [c for c in identity.get("clusters", {}).values() if len(c.get("raw_ids", [])) > 1] if isinstance(identity.get("clusters"), dict) else []
    L_.append("合并簇数: **%d**；歧义组数: **%d**" % (len(merged), len(identity.get("ambiguities", []))))
    L_.append("")
    for c in merged[:25]:
        L_.append("- `%s` %s（合并 %d 条记录；版本: %s）" % (
            c.get("work_id"), (c.get("title") or "").replace("|", "\\|")[:100], len(c.get("raw_ids", [])),
            "; ".join("%s/%s/%s" % (v.get("type_class") or v.get("type") or "?", v.get("venue") or "-", v.get("year") or "-")
                      for v in c.get("versions", [])[:4])))
    if identity.get("ambiguities"):
        L_.append("")
        L_.append("歧义（未合并，交给人工确认）:")
        for a in identity["ambiguities"][:15]:
            L_.append("- 《%s》— %s；候选: %s" % (
                (a.get("title") or "").replace("|", "\\|")[:90], a.get("reason", ""),
                "; ".join("%s(%s)" % (", ".join(c.get("authors", [])[:1]) or "?",
                                      c.get("year") or "?") for c in a.get("candidates", []))))
    L_.append("")
    L_.append("## 4. 路径解释")
    L_.append("")
    if paths_doc.get("requested"):
        for p in paths_doc["requested"]:
            if p.get("status") != "found":
                L_.append("- 目标 `%s`: **%s**%s" % (json.dumps(p.get("target"), ensure_ascii=False),
                                                    p.get("status"), (" — " + p.get("note", "")) if p.get("note") else ""))
                continue
            L_.append("### 目标: %s (%s)" % (p.get("target_title", ""), p.get("target_primary_id", "")))
            L_.append("")
            L_.append("路径类型 **%s**，%d 跳。" % (p.get("path_type"), p.get("n_hops", 0)))
            L_.append("")
            for i, h in enumerate(p.get("hops", []), 1):
                L_.append("%d. `%s` → `%s` — **%s**（来源: %s）" % (
                    i, (h.get("from_title") or h.get("from"))[:80], (h.get("to_title") or h.get("to"))[:80],
                    h.get("cites"), "; ".join("%s@%s#%s" % (s.get("source"), s.get("file"), s.get("pointer"))
                                              for s in h.get("sources", [])[:3]) or "-"))
            L_.append("")
    else:
        L_.append("（request.json 未指定 targets；文献集本身可作为结果，路径可按需补充目标后重跑 trace_graph.py。）")
    L_.append("")
    L_.append("## 5. 覆盖、停止条件与缺口")
    L_.append("")
    L_.append("- 后向: 请求深度 %s，实际到达 %s，节点 %s，停止原因 `%s`" % (
        st.get("backward", {}).get("requested_depth"), st.get("backward", {}).get("reached_depth"),
        st.get("backward", {}).get("nodes"), st.get("backward", {}).get("reason")))
    L_.append("- 前向: 请求深度 %s，实际到达 %s，节点 %s，停止原因 `%s`" % (
        st.get("forward", {}).get("requested_depth"), st.get("forward", {}).get("reached_depth"),
        st.get("forward", {}).get("nodes"), st.get("forward", {}).get("reason")))
    L_.append("- 关联: 评估 %s 篇，入选 %s 篇，分数下限 %s" % (
        st.get("related", {}).get("evaluated"), st.get("related", {}).get("included"),
        st.get("related", {}).get("cutoff_score")))
    L_.append("")
    L_.append("### 缺口与限制")
    L_.append("")
    gaps = gaps_doc.get("gaps", {})
    for key, label in (("unresolved_targets", "未解析目标"), ("frontier", "深度边界上仍有未展开邻居的节点"),
                       ("ambiguous_identities", "身份歧义"), ("retracted_or_corrected", "撤稿/更正"),
                       ("missing_metadata", "元数据缺失"), ("sources_without_records", "未识别出记录的文件")):
        v = gaps.get(key) or []
        L_.append("- %s: %s" % (label, ("%d 项" % len(v)) if v else "无"))
        for item in v[:6]:
            L_.append("  - %s" % json.dumps(item, ensure_ascii=False)[:220])
    L_.append("- 被裁剪的边: %s 组（每节点分支上限内保留强来源/高相关边）" % gaps.get("pruned_total", 0))
    for lim in gaps.get("limitations", []):
        L_.append("- 限制: %s" % lim)
    L_.append("")
    L_.append("## 6. 复现与证据")
    L_.append("")
    L_.append("- 仅使用 /input 内保留快照；无联网、无全局召回声称。")
    L_.append("- 引用边方向统一为 `citing -> cited`（A cites B）；无方向的 related/links 字段被排除并记录在 gaps。")
    L_.append("- 证据文件记录: `evidence_log.json`（输入文件 sha256、查询上下文、遍历与合并日志）；边表: `citation_edges.json`；去重: `identity_clusters.json`。")
    L_.append("- 复跑: `python3 scripts/run_all.py --input /input --work /app/work --output /app/output`（或按 SKILL.md 分步执行）。")
    L_.append("")
    return "\n".join(L_) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    a = ap.parse_args()
    w = Path(a.work)
    out = Path(a.output)
    L.ensure_dir(out)
    graph = L.read_json(w / "graph.json") or {}
    identity = L.read_json(w / "identity.json") or {}
    collect = L.read_json(w / "collect_report.json") or {}
    raw_edges = L.read_json(w / "raw_edges.json") or {}
    case_summary = L.read_json(w / "case_summary.json") or {}
    req = L.read_json(w / "request.json") or {}
    case_id = graph.get("case_id") or case_summary.get("case_id") or req.get("case_id") or "unknown"
    nodes = graph.get("nodes") or {}
    included = graph.get("included") or []
    works = [nodes[cid] for cid in included if cid in nodes]
    for x in works:
        x.setdefault("evidence", [])
    by_rel = {}
    for x in works:
        by_rel[x.get("relation", "unknown")] = by_rel.get(x.get("relation", "unknown"), 0) + 1
    seed = graph.get("seed") or {}
    paths = graph.get("paths") or []
    n_paths_found = sum(1 for p in paths if p.get("status") == "found")
    n_targets = len(paths)
    if graph.get("status") == "failed":
        status = "failed"
    elif graph.get("status") != "ok" or (n_targets and n_paths_found < n_targets) or not (graph.get("edges") or []):
        status = "partial"
    else:
        status = "ok"
    lit = {
        "schema": "citation-literature-set/1.0", "case_id": case_id, "status": status,
        "generated_at": L.now_iso(),
        "seed": {"work_id": seed.get("work_id", ""), "primary_id": seed.get("primary_id", ""),
                 "title": seed.get("title", ""), "authors": seed.get("authors", [])[:6],
                 "year": seed.get("year"), "ids": seed.get("ids", {})},
        "question": req.get("question", ""),
        "policy": {"edge_direction": "citing -> cited", "directions": req.get("directions", []),
                   "depth": req.get("depth", {}), "max_nodes": req.get("max_nodes"),
                   "max_branch": req.get("max_branch"), "identity_rules": "reference/tracing_policy.md"},
        "counts": {"total": len(works), "by_relation": by_rel,
                   "traced_backward": sum(1 for x in works if x.get("relation") in ("backward", "both")),
                   "traced_forward": sum(1 for x in works if x.get("relation") in ("forward", "both"))},
        "works": works,
    }
    edges_doc = {
        "schema": "citation-edges/1.0", "case_id": case_id, "described": "every edge is citing -> cited (citing cites cited)",
        "n_edges": len(graph.get("edges") or []),
        "edges": graph.get("edges") or [],
        "excluded": {"self_loops_dropped": (graph.get("coverage") or {}).get("self_loop_edges_dropped", 0),
                     "edges_with_unknown_cluster": (graph.get("coverage") or {}).get("edges_with_unknown_cluster", 0),
                     "unknown_direction_links": len(raw_edges.get("unknown_direction_links", []))},
    }
    merged_clusters = {cid: c for cid, c in (identity.get("clusters") or {}).items() if len(c.get("raw_ids", [])) > 1}
    identity_doc = {
        "schema": "identity-clusters/1.0", "case_id": case_id,
        "n_raw": identity.get("n_raw", 0), "n_clusters": identity.get("n_clusters", 0),
        "n_merged_clusters": identity.get("n_merged_clusters", 0),
        "merged_clusters": merged_clusters, "ambiguities": identity.get("ambiguities", []),
        "merge_rules": "shared strong identifier; or same title core + same first author + year diff<=1 (<=2 with a preprint); same title + different first author never merged",
    }
    paths_doc = {"schema": "citation-paths/1.0", "case_id": case_id, "seed": lit["seed"],
                 "requested": paths, "n_requested": n_targets, "n_found": n_paths_found}
    evidence_doc = {
        "schema": "citation-evidence-log/1.0", "case_id": case_id, "generated_at": L.now_iso(),
        "relevance_terms": graph.get("terms", []),
        "inputs": collect.get("files", []),
        "queries": (collect.get("queries") or [])[:200],
        "traversal": graph.get("stopping", {}),
        "identity_merge_log": (identity.get("merge_log") or [])[:300],
        "unknown_direction_links": (raw_edges.get("unknown_direction_links") or [])[:100],
        "seed_candidates": graph.get("seed_candidates", []),
    }
    gaps_doc = {"schema": "citation-gaps/1.0", "case_id": case_id,
                "coverage": graph.get("coverage", {}), "stopping": graph.get("stopping", {}),
                "gaps": graph.get("gaps", {})}
    report = render_report(graph, lit, edges_doc, paths_doc, identity_doc, gaps_doc)

    # canonical files
    files_written = []

    def put(rel, content):
        p = out / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, str):
            p.write_text(content, encoding="utf-8")
        else:
            L.write_json(p, content)
        files_written.append(rel)

    put("literature_set.json", lit)
    put("literature_set.csv", works_csv(works))
    put("citation_edges.json", edges_doc)
    put("identity_clusters.json", identity_doc)
    put("paths.json", paths_doc)
    put("evidence_log.json", evidence_doc)
    put("gaps.json", gaps_doc)
    put("trace_report.md", report)

    arts = {
        "lit_json": (lambda: lit), "lit_csv": (lambda: works_csv(works)), "edges": (lambda: edges_doc),
        "identity": (lambda: identity_doc), "paths": (lambda: paths_doc), "evidence": (lambda: evidence_doc),
        "gaps": (lambda: gaps_doc), "report": (lambda: report),
    }
    contract = case_summary.get("output_contract") or {}
    contract_map = {}
    for key, target in contract.items():
        rel = safe_rel(target if target else (key if "." in key else key + ".json"))
        art = map_contract(key, rel)
        put(rel, arts[art]())
        contract_map[key] = rel

    summary_text = (
        "Seed '%s' (%s): %d works in set (backward %d, forward %d, related %d), %d citation edges; "
        "%d/%d requested paths resolved; %d identity ambiguity group(s); %d undirected link record(s) excluded." % (
            seed.get("title", "(no title)"), seed.get("primary_id") or "no-id", len(works),
            by_rel.get("backward", 0) + by_rel.get("both", 0),
            by_rel.get("forward", 0) + by_rel.get("both", 0),
            by_rel.get("related", 0), len(graph.get("edges") or []), n_paths_found, n_targets,
            len(identity.get("ambiguities", [])), len(raw_edges.get("unknown_direction_links", [])))
    )
    result = {
        "case_id": case_id, "status": status, "summary": summary_text,
        "seed": lit["seed"], "counts": lit["counts"], "paths": {"requested": n_targets, "found": n_paths_found},
        "contract": contract_map, "files": sorted(set(files_written + ["result.json"])),
        "limitations": (graph.get("gaps") or {}).get("limitations", []),
        "run": {"skill": "citation-graph-tracing", "generated_at": L.now_iso(),
                "workflow": ["probe_env.py", "read_case.py", "make_request.py", "collect_sources.py",
                             "resolve_identity.py", "trace_graph.py", "assemble_outputs.py", "validate_output.py"]},
    }
    for k, v in contract_map.items():
        result[k] = v
    L.write_json(out / "result.json", result)
    print("ASSEMBLE status=%s works=%d edges=%d paths=%d/%d files=%d contract=%s" % (
        status, len(works), len(graph.get("edges") or []), n_paths_found, n_targets,
        len(result["files"]), ",".join(contract_map.keys()) or "-"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
