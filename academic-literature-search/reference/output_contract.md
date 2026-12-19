# 运行契约与输出映射（Output contract）

## 输入（运行时）

- `/input/case.json`：`case_id`、`task_instruction`、`output_contract`（字段→说明）、研究问题
  （`research_question`/`question`/`topic`）、可选 `concepts`/`keywords`/`synonyms`/`abbreviations`、
  约束（`max_results`/`year_from`/`year_to`/`language`/`recency`）、可选 `seed_papers`/`known_papers`。
- `/input/task.md`：完整任务说明（含检索范围、要覆盖的方面、输出要求）。
- `/input` 下的材料：已保存的检索结果（json/jsonl/xml/csv）、关键文献清单、查询日志、词表、
  其他说明文档。**以实际文件为准；不假设文件名/字段名；不假设有预抽取答案。**
- Skill 安装位置：`/skills/weekly-skill`；工作目录 `/app/work`；输出目录 `/app/output`。

## 输出（本 Skill 约定）

| 文件 | 内容 |
|---|---|
| `candidates.json` | 排序后的候选文献（include）：每条含 `rank`/`candidate_rank`、题录字段、`relevance`（分数、命中概念、缺失概念、理由）、`provenance_all`、`queries`、`db_sources` |
| `candidates.csv` | 候选扁平表（rank, score, title, year, venue, doi, matched concepts, reason…） |
| `ranked.json` | 所有唯一候选（含 maybe/exclude）及完整打分拆分、配置、计数 |
| `screening_decisions.json` | 每条唯一候选的 include/maybe/exclude、分数、理由 |
| `evidence_log.json` | 查询日志条目（db/query/file/round）、每库查询、每库记录数、记录来源 |
| `query_plan.json` | 概念与扩展、4 轮目标、按库查询/URL/语法、预算与停止规则 |
| `query_expansion.json` | 概念→扩展词表 |
| `search_strategy.md` | 可读版检索策略（概念、轮次、查询、实际查询） |
| `coverage_audit.json` / `.md` | 概念/查询/来源/元数据覆盖、gaps、seed 召回、PRISMA-like 计数、下一轮建议 |
| `seed_coverage.json` | 关键文献逐条命中/include/maybe/missed + 最佳候选 |
| `dedupe_report.json` | 去重簇、阈值、review 对 |
| `next_round_queries.json` | 下一轮补查建议（gap 概念、missed seed、放宽查询） |
| `search_report.md` | 一页总览：范围、策略、流程计数、Top 候选与理由、覆盖/缺口、query 效果、seed 召回、下一轮、如何复核、限制 |
| `limitations.md` | 失败文件、概念/元数据缺口、seed missed、假设、非声明、未执行查询 |
| `contract_fields/<field>.json` | 每个 contract 字段的独立摘要 |
| `result.json` | 契约入口：`case_id` + 每个 contract 字段 + `artifacts`/`summary`/`status`/`degraded`/`needs_more_search`/`next_round_suggestions`/`unresolved` |

## `result.json` 字段映射（`assemble.py`）

| 字段名关键词 | 值 |
|---|---|
| `candidate(s)` / `papers` / `literature` / `results` / `检索结果` / `候选` / `文献` | `candidates.json` |
| `ranked` / `ranking` / `scores` / `排序` | `ranked.json` |
| `screening` / `screen` / `decisions` / `筛选` | `screening_decisions.json` |
| `evidence` / `query_log` / `search_log` / `log` / `provenance` / `trace` / 证据 / 检索记录 / 来源 | `evidence_log.json` |
| `query_plan` / `strategy` / `query` / `queries` / `plan` / 检索策略 / 查询 | `query_plan.json` |
| `seed` / `known` / `gold` / `known_paper` / 关键文献 | `seed_coverage.json`（优先于 coverage 规则） |
| `coverage` / `audit` / `gap` / `missing` / `recall` / 覆盖 / 遗漏 | `coverage_audit.json` |
| `dedup` / `dedupe` / `duplicate` / 去重 | `dedupe_report.json` |
| `next_round` / `follow_up` / `iteration` / `next` / 下一轮 / 补充 | `next_round_queries.json` |
| `report` / `summary` / 说明 / 报告 | `search_report.md` |
| `limitation` / `uncertain` / `unknown` / 局限 / 不确定 | `limitations.md` |
| `status` / 状态 | `ok` 或 `partial` |
| 其他 | `contract_fields/<sanitized>.json`（含字段说明与产物索引） |

每个 contract 字段另有 `contract_fields/<field>.json`；`result.json.contract_field_artifacts` 给出对应。
**保持每个 contract 键存在且值非空**；不删除、不改名。

## 状态约定

- `status: "ok"`：有入选候选、无失败文件、所有 contract 字段有值。
- `status: "partial"`：有失败文件、无入选候选、或没有可用记录（`assemble.py` 在无候选时退出 1）。
  `degraded`/`needs_more_search`/`next_round_suggestions`/`unresolved`/`limitations` 如实写出。
- `needs_more_search=true`：存在概念 gap、missed seed、入选过少等；下一轮建议在
  `next_round_queries.json` 与 `result.json.next_round_suggestions`。
- 失败文件：`ingest_report.json.files[].status ∈ {error, parse_error, empty, missing_file}`。

## 预算与资源

- 平台：3 个固定案例 × 3 次重复；模型请求 64 次、900 秒、每次响应 16384 tokens。
- Skill 资源：≤50 个 UTF-8 文本文件，单文件 ≤500KB，总计 ≤2MB；无符号链接、无二进制、无凭据。
- 运行时工具/路径以 `environment/resources.yaml` 为准；本 Skill 主路径只用保存结果（离线可复现），
  实时检索取决于工具与授权，需记录每个请求/响应或错误。

## 可复现性

- 所有脚本确定性（无时间戳、无随机排序）；同输入重跑产物字节一致。
- 源文件 sha256 记录在 `result.json.sources` 与 `case_brief.json.files`。
