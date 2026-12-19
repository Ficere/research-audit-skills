# 输出字段与契约（output schema）

所有文件为 UTF-8 文本（JSON 2 空格缩进；CSV 带表头）。`file` 是相对 `/input` 的路径，`pointer` 是 JSON Pointer
（`""` 根，`/a/0/b`）；CSV/JSONL 用 `row:N` / `line:N`。

## 1. `research_question.json`

```json
{
  "schema": "research-question-breakdown/1.0",
  "case_id": "…",
  "questions": ["…"],
  "concepts": [{"concept_id": "C1", "name": "…", "variants": [{"term": "GNN", "source": "case", "verified": true}]}],
  "constraints": {"year_from": 2018, "year_to": 2024, "population": "…", "required_designs": ["benchmark"],
                  "evidence_requirement": "…"},
  "subquestions": [{"subquestion_id": "S1", "question_index": 0, "parent_question": "…", "facet": "core|mechanism|comparison|methods|time|risk|counter",
                    "text": "…", "priority": "must|should", "concepts": ["C1", "C2"],
                    "facet_terms": ["…"], "evidence_requirement": "…", "min_records": 2,
                    "source": "case|derived"}],
  "assumptions": ["…"],
  "source": "case+derived|derived"
}
```

## 2. `term_expansion.json`

```json
{"schema": "research-term-expansion/1.0" (implied), "concepts": [{"concept_id": "C1", "name": "graph neural network",
  "variants": [{"term": "graph neural network", "source": "case", "verified": true},
               {"term": "GNN", "source": "case", "verified": true},
               {"term": "graph neural networks", "source": "rule:plural", "verified": false}],
  "n_variants": 3}],
 "n_concepts": 3, "n_terms": 15, "collisions": [{"concept_id": "C1", "term": "…", "reason": "…"}],
 "rules": ["acronym (multiword initials)", "plural/singular", "British/American spelling", "hyphen/space variants"],
 "limitations": ["…"]}
```

规则：canonical 第一；case/lexicon 来源 `verified=true`；`rule:*` 来源 `verified=false`；逐概念 ≤12 变体；
生成变体与其它概念 canonical 冲突时丢弃并记 `collisions`。

## 3. `query_plan.json`

```json
{"schema": "research-query-plan/1.0", "case_id": "…", "questions": ["…"],
 "databases": ["openalex", "europepmc", "pubmed"],
 "rounds": [{"round": 1, "objective": "…", "query_ids": ["q1", "P1-01", "…"], "planned": 15, "provided": 3, "stop_rule": "…"}],
 "queries": [{"query_id": "q1", "planned": false, "provided": true, "round": 1, "subquestion_id": "S1",
              "database": "openalex", "query_string": "…", "concepts": [], "purpose": "…", "status": "provided",
              "mapping_basis": "declared|lexical|default_core|unmapped", "results_reported": 4,
              "raw_hits": 4, "unique_records": 3, "include": 2, "maybe": 0, "exclude": 1,
              "precision": 0.667, "produced_no_records": false}],
 "budget": {"max_queries": 24, "max_rounds": 3, "planned_queries": 21, "provided_queries": 3,
            "per_subquestion_min_records": {"S1": 2, "…": 1}},
 "known_papers": [{"title": "…", "doi": "…", "subquestion_id": ""}],
 "performance": {"by_database": {"openalex": {"queries": 4, "unique_records": 9, "included_hits": 3}},
                 "by_round": [{"round": 1, "query_ids": ["…"], "records_hit": 10, "new_unique_records": 10,
                               "new_included_records": 8, "marginal_yield_new_of_hit": 1.0, "executed": true}],
                 "totals": {"queries": 27, "provided": 3, "planned": 24, "queries_without_records": 24,
                            "unique_records": 10, "records_with_provenance": 10},
                 "notes": ["…"]},
 "notes": ["…"]}
```

- `provided=true` 表示题目实际的查询输入（`query_string` 不重写）；`planned=true` 为可执行模板。
- `queries[].subquestion_id` 可空（`mapping_basis=unmapped`）；但 validator 要求 `case_queries` 的 query_id 都在计划中。
- `precision = (include+maybe)/unique_records` 是筛查代理；`marginal_yield = new_unique/hit`。

## 4. `records.json`

```json
{"schema": "research-records/1.0", "case_id": "…", "counts": {"raw_records": 16, "unique_records": 10, "…": 0},
 "records": [{"record_id": "rec_…", "primary_id": "doi:…", "ids": {"doi": ["…"], "arxiv": ["…"]},
              "title": "…", "authors": ["…"], "year": 2021, "year_min": 2021, "year_max": 2022,
              "venue": "…", "type": "…", "study_type": "benchmark", "study_type_class": "benchmark", "study_rank": 3,
              "abstract": "…", "keywords": ["…"], "claims": [{"text": "…", "source": "…", "file": "…", "pointer": "…"}],
              "claim": "…", "stance": "positive|negative|null|mixed|unknown", "stance_text": "…", "stance_source": "…",
              "stance_explicit": true, "sample_size": 1200, "sample_size_source": "field:sample_size",
              "population": "", "outcome": "", "fields": {"…": "…"}, "retracted": false, "fixture": false,
              "fixture_notes": [], "raw_ids": ["r_…", "…"], "merge_evidence": [{"raw_ids": ["r_…", "r_…"], "reason": "…"}],
              "flags": ["duplicate_exports", "input_fixture", "…"], "provenance": [{"file": "…", "pointer": "…",
              "database": "openalex", "query_id": "q1", "query": "…", "rank": 1}],
              "query_ids": ["q1", "…"], "databases": ["openalex", "…"], "best_rank": 1, "n_hits": 4,
              "decision": "include|maybe|exclude", "decision_code": "relevance_threshold_met|off_topic|wrong_timeframe|retracted_record|insufficient_metadata|partial_concept_coverage|low_relevance",
              "reasons": [{"code": "matched_concepts", "detail": "…"}, {"code": "relevance_threshold_met", "detail": "…"}],
              "concept_hits": {"C1": ["GNN"], "C2": ["pretraining"]}, "concept_coverage": 1.0, "title_coverage": 1.0,
              "matched_terms": ["GNN", "…"], "score": 7.75, "subquestions": ["S1", "S2"],
              "subquestion_scores": [{"subquestion_id": "S1", "score": 2.75, "facet": "core", "facet_hits": [], "signal": true}],
              "evidence_role": "direct_evidence|method_or_data_evidence|counter_evidence|review_or_background|possibly_relevant|excluded",
              "evidence_span": "…", "extracted": {"study_type": "…", "sample_size": 1200, "…": "…"}}]}
```

`records.json.records` 与 `screening.json.records` 同集合（含决策字段）；`counts` 来自收集阶段。
`flags` 取值：`duplicate_exports`、`input_fixture`、`retracted`、`missing_abstract`、`missing_year`、`missing_doi`、`wrong_timeframe`。

## 5. `screening.json` / `screening.csv`

```json
{"schema": "research-screening/1.0", "case_id": "…",
 "counts": {"total_records": 10, "include": 8, "maybe": 0, "exclude": 2, "by_role": {"direct_evidence": 2, "…": 1}},
 "by_subquestion": {"S1": {"include": 7, "maybe": 0, "exclude": 0}},
 "rules": {"include": "…", "maybe": "…", "exclude": "…", "score": "…", "all_records_screened": true},
 "duplicates": [{"record_id": "rec_…", "primary_id": "doi:…", "title": "…", "n_raw": 6,
                 "raw_ids": ["r_…", "…"], "merge_evidence": [{"raw_ids": ["…"], "reason": "…"}],
                 "hits": [{"file": "case.json", "pointer": "/queries/0/results/0", "query_id": "q1",
                           "database": "openalex", "rank": 1}]}],
 "records": [ "...同 records.json.records（含决策字段）..." ]}
```

CSV 列：`record_id, primary_id, title, year, venue, study_type, decision, decision_code, score,
concept_coverage, title_coverage, subquestions, evidence_role, stance, sample_size, fixture, retracted,
matched_terms, n_hits, best_rank, flags`；行数 = `counts.total_records`。

## 6. `evidence.json`

```json
{"schema": "research-evidence/1.0", "case_id": "…",
 "subquestions": [{"subquestion_id": "S1", "question": "…", "facet": "core", "priority": "must",
                   "status": "covered", "satisfied": true,
                   "included": [{"record_id": "rec_…", "primary_id": "doi:…", "title": "…", "year": 2021,
                                 "study_type": "benchmark", "evidence_role": "direct_evidence", "decision": "include",
                                 "stance": "positive", "claim": "…", "matched_terms": ["GNN", "…"], "score": 7.75,
                                 "fixture": false, "retracted": false, "query_ids": ["q1"], "databases": ["openalex"],
                                 "locator": {"file": "case.json", "pointer": "/queries/0/results/0",
                                             "query_id": "q1", "database": "openalex"}}],
                   "maybe": [], "gaps": ["…"], "next_queries": ["…"],
                   "concept_coverage": {"covered": ["C1", "C2"], "missing": []}}],
 "known_papers": [{"title": "…", "doi": "…", "status": "include|maybe|exclude|not_retrieved",
                   "record_id": "rec_…", "evidence_role": "direct_evidence", "note": "…"}],
 "records_by_role": {"direct_evidence": ["rec_…"], "…": []},
 "totals": {"included": 8, "maybe": 0, "exclude": 2}}
```

## 7. `coverage.json`、`stopping.json`、`conflicts.json`

- `coverage.json`：`{"schema": "research-coverage/1.0", "case_id", "constraints", "subquestions": [{"subquestion_id",
  "question", "facet", "priority", "status", "min_records", "assigned", "included", "maybe", "direct_evidence",
  "counter_evidence", "reviews", "method_evidence", "records": [{"record_id", "decision", "evidence_role", "title",
  "year"}], "concepts_covered", "missing_concepts", "designs_covered", "design_gap", "satisfied", "gaps",
  "next_queries"}], "totals": {"subquestions", "must", "covered", "partially_covered", "gap", "must_gaps",
  "must_uncovered", "records_screened", "included_records", "maybe_records"}, "gaps": [{"subquestion_id", "gaps",
  "next_queries"}]}`。
- `stopping.json`：`{"schema": "research-stopping/1.0", "case_id", "criteria": {"coverage", "marginal_yield", "conflict",
  "budget"}, "budget": {"max_queries", "provided_queries", "remaining", "rounds"}, "rounds": [{"round", "query_ids",
  "provided", "planned", "records_hit", "new_unique_records", "new_included_records",
  "marginal_yield_new_of_hit", "executed"}], "subquestions": [{"subquestion_id", "status", "decision", "conflicts",
  "planned_queries_remaining", "rationale"}], "global": {"decision", "human_review_required", "reasons"}, "iterations":
  [{"round", "queries", "new_unique_records", "new_included_records", "marginal_yield"}]}`。
  `decision` 取值：`stop_evidence_sufficient / continue_next_round / continue_next_round_with_conflict /
  escalate_conflict_review / escalate_conflict_and_budget / escalate_budget_exhausted`；`global.decision` 取值：
  `stop_evidence_sufficient / stop_with_human_review / continue_with_next_round / escalate_gap_or_budget`。
- `conflicts.json`：`{"schema": "research-conflicts/1.0", "case_id", "n_conflicts", "conflicts": [{"conflict_id",
  "subquestion_ids", "type": "directional|case_provided", "source", "fixture", "why_conflict", "sides": {"a": {"record_id",
  "primary_id", "title", "year", "study_type", "study_type_class", "sample_size", "stance", "claim", "fixture",
  "locator": {"file", "pointer", "database", "query_id", "rank"}}, "b": {…}}, "status": "unresolved",
  "auto_resolution": "none (both sides retained; human review required)", "what_would_resolve": ["…"],
  "detection": {"positive_record", "opposing_record", "rule"}}, …], "policy": "…", "note": "…"}`。

## 8. `search_report.md`

章节：1 问题拆解（子问题表/概念/假设）；2 术语扩展与查询计划（变体表/轮次表/查询表/无命中与未映射）；
3 全记录筛选结果（include 表、maybe、exclude 理由码、重复导出合并、input fixture）；4 子问题证据覆盖
（状态/计数/缺口/下一轮查询）；5 冲突与不确定性（双方记录/定位/未自动裁决/证据要求）；6 停止判断与人工接管
（全局决策/预算/轮次边际收益/子问题决策）；7 限制与可复现。必须含"总 N 条记录"、"缺口"、"限制"、"冲突"、"停止"。

## 9. `result.json` 与 `output_contract`

```json
{"case_id": "SYN-SEARCH-01", "status": "ok", "summary": "…",
 "counts": {"records": 10, "include": 8, "maybe": 0, "exclude": 2, "subquestions": 5, "covered": 5, "conflicts": 3},
 "stopping": {"decision": "stop_with_human_review", "human_review_required": true, "reasons": ["…"]},
 "contract": {"question_breakdown": "plan/question_breakdown.json", "…": "…"},
 "files": ["research_question.json", "…", "plan/question_breakdown.json", "result.json"],
 "limitations": ["…"],
 "run": {"skill": "research-question-search", "generated_at": "…", "workflow": ["probe_env.py", "…"]},
 "question_breakdown": "plan/question_breakdown.json",
 "query_plan": "plan/query_plan.json",
 "screening_table": "plan/screening.csv",
 "evidence_map": "plan/evidence.json",
 "coverage": "plan/coverage.json",
 "conflicts": "plan/conflicts.json",
 "report": "plan/report.md"}
```

- **每个 `output_contract` 字段都是 result.json 的顶层键**，值为实际写出的相对路径；文件写到
  `/app/output/<target>`。映射（`assemble_outputs.map_contract`，匹配 key + target 文件名）：
  1. `conflict/disagree/opinion/controvers` → `conflicts.json`
  2. `stopping/stop/iterat/marginal` → `stopping.json`
  3. `coverage/gap/saturat` → `coverage.json`
  4. `term/expansion/synonym/vocab/glossary` → `term_expansion.json`
  5. `query/search_plan/strategy/plan` → `query_plan.json`
  6. `question/decomp/breakdown/subquestion/aspect` → `research_question.json`
  7. `screen/decision/candidate` → `screening.csv`（.csv）或 `screening.json`
  8. `record/literature/works/corpus/retriev` → `records.json`
  9. `.csv` → `screening.csv`；`.md` 或 `report/summary` → `search_report.md`
  10. `evidence/support` 或默认 → `evidence.json`
- 标准输出文件固定写出；`status` 由 `assemble_outputs.py` 依据记录、must 子问题满足与全局停止决策判定。
- `validate_output.py`（61 项）检查：文件存在、契约字段与文件、case_id 一致、问题/子问题/概念、术语变体标志、
  查询唯一性与 provided 查询保留、记录/CSV/计数一致、每条记录 provenance、include/maybe 证据与子问题、exclude 理由码、
  重复簇合并证据、覆盖计数与筛选一致、must 子问题与 `ok` 一致性、停止枚举与轮次、冲突双方与定位、证据项定位、
  报告数字与章节、状态诚实。
