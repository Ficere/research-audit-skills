# 数据结构（输入、中间、输出）

## 输入（平台提供，只读）
- `/input/case.json`：`case_id`、`output_contract`；可能包含 `research_questions`/`questions`、`queries`/`query_inputs`、`exports`/`results`/`records`、`papers`、`criteria`/`facets`、`opinions`/`conflicting_opinions` 等键。
- `/input/task.md`：任务说明、输出契约与案例范围（含 fixture 声明）。
- 其他导出：`*.json`（任意嵌套，`ingest.py` 递归找容器）、`*.csv`（每行一条记录）、论文 `*.pdf`/`*.txt`/`*.md`。
- 记录字段别名：title/paper_title/title_en；abstract/summary/snippet；authors/author；year/publication_year；venue/journal/container_title；doi；pmid；arxiv/arxiv_id；url/link；type；language；fulltext/text/body；rank/position；score。

## 中间（/app/work）
| 文件 | 内容 |
|---|---|
| `questions.json` | `[{question_id, text, source, facets?}]` |
| `queries.json` | 实际执行查询 `[{query_id, query, database, filters?, date_run?, n_results_reported?, n_results_observed?, derived_from_records?, source}]` |
| `records_raw.json` | `[{record_id, provenance{file,json_path,database,query,rank,extraction}, fields{...}, raw_keys}]` |
| `opinions.json` | `[{opinion_id, target, target_ref, claim, source, confidence, input_fixture, raw}]` |
| `criteria_from_case.json` | 输入自带的标准/facets/词表（若有） |
| `criteria.json` | **Agent 写**：facets/terms/year_min/preferred_designs/weights/inclusion_criteria/exclusion_criteria（见 templates） |
| `records_deduped.json` | 簇 `[{cluster_id, canonical{...}, members, provenance, databases, queries, field_conflicts, needs_human_arbitration, arbitration_reasons, evidence_text, has_fulltext, n_members, merge_reasons, title_collisions?}]` |
| `dedup_report.json` | `{n_records_raw, n_unique_clusters, n_merged_records, record_to_cluster, title_collisions_not_merged, rules, clusters}` |
| `screening_sheet.csv` | 每簇一行供 Agent 审阅（含 `signal_*` 词命中） |
| `screening_signals.json` | facets + 每簇词命中（仅辅助） |
| `screening_decisions.json` | **Agent 写**：`{cluster_id: {decision, facets_matched, design, confidence, evidence[{quote,locator}], reason_codes, notes}}` |
| `screening.json` | 校验后的决策 + coverage + validation |
| `ranking.json` | `{weights, formula, year_min, preferred_designs, included[{rank, cluster_id, score, components, evidence_strength, evidence, needs_human_arbitration}], maybe[...]}` |
| `ingest_report.json` | 抽取计数、fulltext_files、criteria_found、notes、records_missing |
| `result_fields.json`（可选） | 无法自动推导的契约字段（或覆盖自动值） |

## 输出（/app/output）
`result.json`（case_id + 契约字段 + sources/uncertainty/change_records/scope_statement）、`report.md`、`conflicts.json`、`omissions.json`、`evidence_log.json`、`screening.json`、`ranking.json`、`records_raw.json`、`records_deduped.json`、`dedup_report.json`、`questions.json`、`queries.json`、`criteria.json`、`opinions.json`、`screening_sheet.csv`、`screening_decisions.json`、`screening_signals.json`、`ingest_report.json`、`input_manifest.json`、`validation.json`。

## provenance 说明
- 每个簇保留所有成员记录的 `file/json_path/database/query/rank`；`record_to_cluster` 保证 raw→簇 一一映射（验证 `all_raw_records_accounted`）。
- `evidence_text` = 归一化(title + abstract + fulltext[:200k])；逐字引用校验以此为准。
- 时间/执行信息只来自输入字段；脚本不注入运行时间戳（保证重跑字节一致）。

## 最小示例（records_raw.json 手工入口）
```json
[{"record_id": "R001",
  "provenance": {"file": "manual.json", "json_path": "$", "database": "OpenAlex", "query": "concrete curing", "rank": 1},
  "fields": {"title": "…", "abstract": "…", "doi": "10.1000/a1", "year": 2020, "authors": "Smith J", "venue": "Materials"}}]
```
