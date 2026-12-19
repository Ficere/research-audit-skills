# 输出契约与字段说明

## 1. `result.json`

| 字段 | 说明 |
|---|---|
| `case_id` | 输入 case.json 的案例编号 |
| `result` | 主结果：answers、summary（n_raw/n_cleaned、numeric/categorical 列数、回归、ANOVA/卡方计数、图表、查询汇总、字典覆盖、行数对账）、quality、cleaning_rules、tests、charts、queries、snapshot_sources、missing_info、limitations、validation |
| `evidence` | 证据登记：answers 的 evidence + 每个查询（sql/status/row_count/error）+ 图表 + 快照来源（sha256） |
| `status` | `ok` / `partial` / `failed`；另给 `status_zh` 与 `status_reason` |
| `uncertainties` | answers.uncertainties + stats.notes + validation warnings + 未回答问题等 |
| `output_contract_map` | 每个 `output_contract` 字段 → 实际文件名/类型 |
| 其他 `output_contract` 字段 | 字段名不冲突时，以“相对文件名”写入 result 顶层（如 `sql_queries: "sql_queries.sql"`） |

## 2. `work/answers.json`

```json
{
  "case_id": "CASE-01",
  "answers": [
    {"question_id": "Q1", "question": "…", "answer": "…", "value": 41,
     "evidence": [{"type": "query", "ref": "Q1"}, {"type": "query", "ref": "Q4"}],
     "uncertainty": "…"}
  ],
  "uncertainties": ["…"],
  "limitations": ["…"]
}
```
- 案例 `questions` 非空时，每个 id 恰好一条；`answer` 非空、`evidence` 非空且可解析；
- 带 `value` 且证据为 `stat`/`group` 时，`value` 会被与重算值比较（容差 1e-3）；
- 证据类型：`query` / `stat` / `group` / `test` / `field` / `chart` / `quality` / `snapshot`（格式见
  `reference/analysis_workflow.md` §8）。

## 3. 标准输出文件（`/app/output`）

| 文件 | 内容 |
|---|---|
| `result.json` | 外层字段 + 主结果 + 契约字段映射 |
| `analysis_results.json` | 表/目标/特征/分组、问题与答案、描述统计、分组统计、相关、检验、质量摘要、清洗规则、图表、查询摘要、字典覆盖 |
| `cleaned_data.csv` | 清洗后的数据（列名与原表一致；缺失为空） |
| `summary_statistics.csv` | 数值列 n/缺失/均值/标准差/中位数/Q1/Q3/最小/最大/偏度/峰度 + 类别列 n |
| `quality_report.json` | 缺失、重复、键重复、异常、类别摘要、类型转换失败、行数对账、清洗规则、假设检查、查询问题 |
| `query_results.json` | 每个查询的 id/purpose/sql/status/error/suggestion/columns/rows/row_count/fanout_warning/elapsed_ms + summary |
| `query_log.jsonl` | 每次执行（含失败与修复后重试）的时间、id、状态、行数、错误 |
| `sql_queries.sql` | 全部可执行 SQL（带 id/用途/状态注释） |
| `charts_manifest.json` | 图表清单：id/type/file/title/columns/group_by/rationale/n_points/format |
| `charts/*.svg` | 依赖为零的 SVG 图（直方图/条形/箱线/散点/相关热图/折线） |
| `data_dictionary.json` | 从 case.json/文档解析的字典条目与覆盖率 |
| `field_dictionary.json/.md` | 每列的字段解释（文档说明或“按数据推断”）与画像 |
| `schema.md` | 快照表来源、表概览、连接候选与基数 |
| `answers.json` | 问题与答案（含证据/不确定度） |
| `evidence.json` | 扁平证据登记 |
| `code_manifest.json` | 脚本清单（名称/用途/sha256）、Python 版本、仅标准库 |
| `reproduce.sh` | 复现命令（从输入到输出） |
| `checklist.json` | 交付自检清单（每项 ok/gap + 证据） |
| `report.md` | 中文报告（12 节：结论、数据源、字段、质量、清洗、描述统计、分组、相关检验、图表、查询与代码、证据复现、缺失与限制） |
| `validation_results.json` | 门禁结果 |

`output_contract` 映射：`discover_input.py` 按字段名/文件名把字段映射到 kind
（`analysis_results`/`cleaned_data`/`summary_statistics`/`quality_report`/`query_results`/
`query_log`/`charts`/`code`/`dictionary`/`evidence`/`checklist`/`report`/`result`）；
`assemble_outputs.py` 复制对应标准文件到给定文件名。未知字段名回退到报告/JSON 摘要；
映射写入 `result.json["output_contract_map"]`。

## 4. `analysis_plan.json`（见 `analysis_workflow.md` §5）与 `queries.json`（§6）

`queries.json` 必须只含只读 SELECT；写/DDL 语句会被拒绝并保留在日志中（门禁要求其状态为
`rejected`，且不得以 ok 状态出现在结果里）。

## 5. `status` 取值

| 值 | 条件 |
|---|---|
| `ok` | 门禁通过：快照/质量/统计/清洗对账/图表/字段/查询/答案/证据全部一致 |
| `partial` | 门禁有未解决问题（用 `--allow-invalid` 交付时），写明原因 |
| `failed` | 无法产出结构化结果（无数据源/快照失败）；写明错误 |

“问题无答案”“查询失败但已修复或解释”“存在缺失/异常但已报告”都不是 `failed`：
如实写入 answers / query_notes / quality_report / uncertainties 即可。
