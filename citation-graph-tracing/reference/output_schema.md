# 输出字段与契约（output schema）

所有文件为 UTF-8 文本（JSON 2 空格缩进；CSV 带表头）。所有 `file` 定位都是相对 `/input` 的路径，
`pointer` 是 JSON Pointer（`""` 为根，`/a/0/b`）；CSV/JSONL 用 `row:N` / `line:N`。

## 1. `literature_set.json`

```json
{
  "schema": "citation-literature-set/1.0",
  "case_id": "…",
  "status": "ok|partial|failed",
  "generated_at": "UTC ISO8601",
  "seed": {"work_id": "wk_…", "primary_id": "doi:…", "title": "…", "authors": ["…"], "year": 2019, "ids": {...}},
  "question": "…",
  "policy": {"edge_direction": "citing -> cited", "directions": [...], "depth": {...}, "max_nodes": 80, "max_branch": 12},
  "counts": {"total": 10, "by_relation": {"seed": 1, "backward": 4, "forward": 3, "related": 2},
             "traced_backward": 4, "traced_forward": 3},
  "works": [
    {"work_id": "wk_…", "primary_id": "doi:…", "ids": {"doi": ["…"], "arxiv": ["…"]},
     "title": "…", "authors": ["…"], "year": 2021, "venue": "…", "type": "…", "type_class": "journal",
     "retracted": false, "flags": ["version_variants"],
     "relation": "seed|backward|forward|both|related",
     "hops": {"backward": 1, "forward": null},
     "tier": "seed|core|relevant|peripheral", "score": 1.42,
     "reasons": ["backward hop 1: cited in the reference list of …"],
     "signals": {"shared_references": ["wk_…"], "co_cited_by": ["wk_…"], "shared_authors": ["zhou"],
                 "same_venue": false, "topic_overlap": 0.5, "links_to_traced": ["wk_…"]},
     "topic_only": false,
     "evidence": [{"type": "citation-edge", "source": "Crossref", "file": "crossref.json",
                   "pointer": "/message/items/0/reference/0", "detail": "…", "query": "optional"}],
     "missing_fields": ["venue"], "sources": [{"file": "…", "pointer": "…", "source": "…", "query": ""}]}
  ]
}
```

- `relation` 取 `seed / backward / forward / both / related`；`hops.backward|forward` 为跳数或 `null`。
- `evidence[].type` 取 `citation-edge / seed-record / bibliographic-coupling / co-citation /
  author-overlap / topic-overlap / identity-merge`。前四种必须带 `source+file+pointer`。
- `primary_id` 形如 `doi:10.…` / `arxiv:…` / `openalex:W…`；没有强标识时为空字符串。

## 2. `literature_set.csv`

列：`work_id, primary_id, title, authors, year, venue, type, relation, backward_hop, forward_hop, tier, score, retracted, flags, evidence_count`。
一行一篇，行数等于 `counts.total`；作者用 `; ` 连接，flags 用 `;` 连接。

## 3. `citation_edges.json`

```json
{"schema": "citation-edges/1.0", "case_id": "…",
 "described": "every edge is citing -> cited (citing cites cited)",
 "n_edges": 16,
 "edges": [{"edge_id": "e_…", "citing": "wk_…", "cited": "wk_…", "relation": "cites",
            "n_sources": 1, "n_evidence": 1, "strength": 1.5,
            "evidence": [{"source": "Crossref", "file": "…", "pointer": "…", "query": "",
                          "semantics": "citing->cited"}]}],
 "excluded": {"self_loops_dropped": 0, "edges_with_unknown_cluster": 0, "unknown_direction_links": 1}}
```

## 4. `identity_clusters.json`

```json
{"schema": "identity-clusters/1.0", "case_id": "…",
 "n_raw": 28, "n_clusters": 12, "n_merged_clusters": 8,
 "merged_clusters": {"wk_…": {"raw_ids": ["r_…", "s_…"], "ids": {...}, "title": "…", "year": 2019,
                              "versions": [{"type_class": "journal", "venue": "…", "year": 2019, "ids": {...}}],
                              "merge_evidence": [{"raw_ids": ["r_…", "s_…"], "reason": "shared strong identifier doi:…"}]}},
 "ambiguities": [{"title": "…", "reason": "same title, different first author",
                  "action": "kept separate (no strong shared identifier)",
                  "candidates": [{"raw_ids": ["r_…"], "authors": ["A. Smith"], "year": 2020, "ids": {...},
                                  "work_ids": ["wk_…"]}]}],
 "merge_rules": "…"}
```

## 5. `paths.json`

```json
{"schema": "citation-paths/1.0", "case_id": "…", "seed": {...},
 "requested": [
  {"target": {"doi": "10.5555/f2.2022"}, "status": "found|not_found|not_connected",
   "target_work_id": "wk_…", "target_title": "…", "target_primary_id": "doi:…",
   "n_hops": 2, "path_type": "forward-chain", "connected": true,
   "hops": [{"from": "wk_seed", "to": "wk_f1", "from_title": "…", "to_title": "…",
             "cites": "to cites from", "edge_relation": "cites", "strength": 1,
             "sources": [{"source": "EuropePMC", "file": "…", "pointer": "…", "context": "…"}]}],
   "explanation": "…"}],
 "n_requested": 2, "n_found": 2}
```

## 6. `evidence_log.json`

```json
{"schema": "citation-evidence-log/1.0", "case_id": "…", "generated_at": "…",
 "relevance_terms": ["graph", "neural", "…"],
 "inputs": [{"file": "crossref.json", "kind": "json", "sha256": "…", "bytes": 1234, "works_added": 5, "edges_added": 6}],
 "queries": [{"file": "europepmc.json", "pointer": "/queries/0", "query": "…", "query_id": "q1", "source": "EuropePMC"}],
 "traversal": {"backward": {"requested_depth": 2, "reached_depth": 2, "nodes": 4, "reason": "no_more_neighbors", "budget": 80, "max_branch": 12},
               "forward": {...}, "related": {"evaluated": 3, "included": 2, "max_related": 25, "cutoff_score": 4.2}},
 "identity_merge_log": [{"a": "r_…", "b": "s_…", "reason": "…"}],
 "unknown_direction_links": [{"kind": "undirected-link", "field": "related_works", "work": "r_…", "other": "s_…", "file": "…", "pointer": "…"}],
 "seed_candidates": [{"work_id": "wk_…", "score": 3.0, "how": "doi:…"}]}
```

## 7. `gaps.json`、`trace_report.md`

- `gaps.json`：`{"schema", "case_id", "coverage": {...}, "stopping": {...}, "gaps": {"unresolved_targets": [...],
  "frontier": [...], "pruned_edges": [...], "pruned_total": n, "ambiguous_identities": [...],
  "retracted_or_corrected": [...], "missing_metadata": [...], "sources_without_records": [...],
  "unknown_direction_links": [...], "limitations": [...]}}`。
- `trace_report.md` 章节：1 文献集（含每篇依据）、2 关联文献发现、3 身份合并与版本、4 路径解释、
  5 覆盖/停止/缺口与限制、6 复现与证据。必须含"缺口"与"限制"字样、种子标识与 `总 N 篇` 计数。

## 8. `result.json` 与 `output_contract`

```json
{"case_id": "SYN-CITE-01", "status": "ok", "summary": "…",
 "seed": {...}, "counts": {...}, "paths": {"requested": 2, "found": 2},
 "contract": {"citation_set": "citations/candidate_set.json", "…": "…"},
 "files": ["literature_set.json", "…", "citations/candidate_set.json", "result.json"],
 "limitations": ["…"],
 "run": {"skill": "citation-graph-tracing", "generated_at": "…", "workflow": ["probe_env.py", "…"]},
 "citation_set": "citations/candidate_set.json",
 "edge_table": "citations/edges.json",
 "identity_report": "citations/identity.json",
 "paths": "citations/paths.json",
 "report": "citations/report.md"}
```

- **每个 `output_contract` 字段都是 result.json 的顶层键**，值为实际写出的相对路径；文件按映射写到
  `/app/output/<target>`。映射规则（`assemble_outputs.map_contract`）：
  - 含 `identity/cluster/dedup/merge/去重/身份` → `identity_clusters.json`
  - 含 `path/chain/route/路径/链路` → `paths.json`
  - 含 `edge/graph/citation_edges/引用边/连线` → `citation_edges.json`
  - 含 `gap/missing/coverage/缺口/遗漏` → `gaps.json`
  - 含 `evidence/log/audit/证据/记录` → `evidence_log.json`
  - 扩展名 `.csv` → `literature_set.csv`；`.md` 或含 `report/summary/报告/说明` → `trace_report.md`
  - 其余（`citation_set/works/candidates/literature/…`）→ `literature_set.json`
- 标准输出文件固定写出（无论契约是否提到）；`status` 由 `assemble_outputs.py` 依据图结果判定。
- 校验器 `validate_output.py` 检查：文件存在、契约字段与文件、计数一致、每篇非种子证据、证据定位文件存在、
  边引用已知作品、边证据计数、合并证据、歧义候选、路径连续性与起止、report 关键数字、状态诚实。
