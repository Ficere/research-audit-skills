# 运行契约与输出映射（Output contract）

## 输入（运行时）

- `/input/case.json`：`case_id`、`task_instruction`、`output_contract`（字段→说明）、研究问题、
  数据库清单、约束（记录上限/查询次数/年份/语言…）。字段名可能不同（`research_question`/`topic`/
  `question`；`databases`/`sources`；`constraints`/`limits`）。
- `/input/task.md`：完整任务说明。
- `/input` 下的响应/导入状态/查询日志/reference graph/术语或字段说明文件（json/jsonl/xml/csv）。
  **以实际文件为准；不假设文件名/字段名；不假设预抽取的答案层。**
- Skill 安装位置：`/skills/weekly-skill`；工作目录 `/app/work`；输出目录 `/app/output`。

## 输出（本 Skill 约定）

| 文件 | 内容 |
|---|---|
| `merged_records.json` | 去重合并后的记录集（`records[]`：合并字段 + `field_sources`/`provenance`/`merge_reasons`/`conflicts`/`merge_type`/`state_status`） |
| `merged_records.csv` | 同上扁平表（cluster_id, title, doi, pmid, … n_sources, sources, merge_type, state_status） |
| `provenance.json` / `.md` | 每个 cluster → 成员记录（db/file/pointer/query）→ 字段来源 → 合并理由 |
| `dedup_report.json` / `.md` | 输入/唯一/重复数、簇大小、合并类型、阈值与规则、冲突统计、状态统计 |
| `arbitration_queue.json` | 未自动合并的边界对（待人工判定） |
| `coverage_report.json` / `.md` | 每库/每字段覆盖、重叠矩阵、单库独有、失败/缺失库、reference 覆盖、限制 |
| `conflicts.json` | 字段冲突（值、来源、消解规则） |
| `query_log.json` | 每库查询、记录数、`execution_mode`、query log 原始条目 |
| `query_plan.json` / `search_plan.md` | 每库查询式/语法/配额/轮次（计划，非执行声明） |
| `db_config.json` | 库范围、每库可用状态、配额说明（**不含凭据**） |
| `field_mapping.json` | 规范字段 ← 各库来源字段、规范化规则 |
| `search_report.md` | 一页总览：来源、去重/合并、覆盖、冲突、失败、reference 覆盖、如何复核 |
| `limitations.md` | 失败源、缺失库、假设、非声明、待确认 |
| `contract_fields/<field>.json` | 每个 contract 字段的独立摘要 |
| `result.json` | 契约入口：`case_id` + 每个 contract 字段 + `artifacts`/`summary`/`status`/`degraded`/`needs_review`/`unresolved` |

## `result.json` 字段映射（`assemble.py`）

| 字段名关键词 | 值 |
|---|---|
| `merged` / `record` / `results` / `result_set` / `corpus` / `deduplicat` / `unique` / 合并 / 结果集 | `merged_records.json` |
| `provenance` / `trace` / `source_trace` / `evidence` / 来源 / 回溯 | `provenance.json` |
| `coverage` / `gap` / `missing` / 覆盖 / 遗漏 | `coverage_report.json` |
| `dedup` / `dedupe` / `duplicate` / 去重 | `dedup_report.json` |
| `arbitration` / `manual_review` / `borderline` / 仲裁 | `arbitration_queue.json` |
| `conflict` / 冲突 | `conflicts.json` |
| `query_log` / `queries` / `search_log` / `query` / 查询 | `query_log.json`（`query_plan`/`plan` 关键词 → `query_plan.json`） |
| `db_config` / `databases` / `library_config` / 库配置 | `db_config.json` |
| `field_mapping` / `mapping` / `schema` / 字段映射 | `field_mapping.json` |
| `report` / `summary` / 说明 / 报告 | `search_report.md` |
| `limitation` / `uncertain` / `unknown` / 局限 / 不确定 | `limitations.md` |
| `status` / 状态 | `ok` 或 `partial` |
| 其他 | `contract_fields/<sanitized>.json`（含字段说明与产物索引） |

每个 contract 字段另有 `contract_fields/<field>.json`；`result.json.contract_field_artifacts` 给出对应。
**保持每个 contract 键存在且值非空**；不删除、不改名。

## 状态约定

- `status: "ok"`：合并结果非空、无失败/缺失库、所有 contract 字段有值。
- `status: "partial"`：合并结果可用，但有失败/缺失库、边界对待人工确认、或没有可用记录（后者
  `assemble.py` 退出 1 并打印 `RESULT: FAIL`）。`degraded`/`needs_review`/`unresolved`/`limitations`
  必须如实写出——这比"看起来完整"更重要。
- 失败源 `parse_report.files[].status ∈ {error, parse_error, missing_file, empty}`；
  `missing_dbs` 包含任务要求但没有可用响应的库。

## 预算与资源

- 平台：3 个固定案例 × 3 次重复；模型请求 64 次、900 秒、每次响应 16384 tokens。
- Skill 资源：≤50 个 UTF-8 文本文件，单文件 ≤500KB，总计 ≤2MB，无符号链接、无二进制、无凭据。
- 运行时工具/路径以 `environment/resources.yaml` 为准；本 Skill 主路径只用提供好的响应，
  不要求外部网络。

## 可复现性

- 所有脚本确定性（无时间戳、无随机排序）；同输入重跑产物字节一致。
- 源文件 sha256 记录在 `result.json.sources` 与 `case_brief.json.files`。
