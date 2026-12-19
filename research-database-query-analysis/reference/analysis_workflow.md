# 数据库查询与分析流程（事实模型与接口）

## 1. 运行布局

```
/input/case.json           # case_id、questions、table/target/features/group_by 提示、data_dictionary、output_contract
/input/task.md             # 任务说明
/input/**/*.sqlite|.db     # 研究数据库（Concrete/Iris/Wine 等；只读）
/input/**/*.csv|.tsv       # 附表/快照（也可作为表加载）
/input/**/*.md|.txt        # 数据字典/协议/说明
/app/work                  # 中间产物（快照、schema、SQL、统计、图）
/app/output                # 最终交付
```

## 2. 快照（`work/snapshot.sqlite`）

`inspect_db.py` 把输入里的每个 SQLite 表/视图与 CSV/TSV 复制进一个工作快照：
- 每个快照表记录来源文件、来源表、类型、行数、**sha256**（`schema.json.table_sources`）；
- 同名冲突时加前缀（`<dbstem>__<table>`）；CSV 列名清洗为合法标识符并推断数值/文本类型；
- 只读原文件、不改写；后续所有 SQL 与统计都针对快照，**版本可追溯**。
- 不支持的格式（xlsx/xls/parquet 等未安装解析器时）记录在 `schema.errors`，需先转 CSV。

## 3. Schema 与字段画像（`schema.json` / `schema.md`）

对每个表：行数、列名/声明类型、每列缺失数/缺失率、不同值数、最小/最大（数值列）、
Top5 取值、是否唯一键候选（`unique_key_candidate`）、整行重复组数、样例行。
`field_dictionary.json/.md`：**每一列**一行，包含推断类型、缺失、不同值、范围、
Top 取值、字典说明（来自 `case.json` 的 `data_dictionary`/`codebook`/`field_descriptions` 或
文档里的表格/行），以及 `dictionary_status`（`documented` / `inferred_from_data`）。
未在字典中说明的列写“按数据推断”，**不编造含义**；`dictionary_coverage` 记录覆盖率。

### 数据字典解析

支持：
- `case.json` 中 `data_dictionary` / `codebook` / `field_descriptions` / `column_descriptions`：
  - `{"table": {"column": {"description": "...", "unit": "...", "type": "..."}}}` 或
  - `{"column": "description"}` 或
  - `[{"table": "...", "column": "...", "description": "...", "unit": "..."}]`；
- 文档文件（md/txt/csv/json）中的 Markdown 表格行 `| column | type | description |`、
  `column: description`、`column (unit): description` 行；
- YAML 只按行解析（不依赖 PyYAML）。

## 4. 连接候选（`join_candidates`）

避免“漏写连接条件导致行数膨胀”，`join_candidates` 对每对表的列给出：
- 匹配依据（同名列、`*_id`→`id`、同 `*_id`/`*_key`/`*_code`、声明的外键 `PRAGMA foreign_key_list`）；
- 两侧不同值数、重叠值数、覆盖率（overlap/left_distinct、overlap/right_distinct）；
- 两侧是否有重复（`left_has_duplicates`/`right_has_duplicates`）；
- **基数**：`1:1` / `1:N` / `N:1` / `N:M`；`fanout_risk` 标记 `1:N`/`N:M`；
- `safe_join_hint`：`1:N`/`N:M` 时提示“先聚合 N 侧”。

用法：写 JOIN 前先看候选，选 `N:1` 方向（多的一侧 join 唯一键）或在子查询里按连接键聚合。
`run_queries.py` 对 `JOIN ... ON 1=1`/`CROSS JOIN` 或结果行数超过最大被引用表的 JOIN 记录
`fanout_warning`；必须在 `query_notes.json` 或 `answers.uncertainties` 解释。

## 5. 分析计划（`work/analysis_plan.json`）

`plan_analysis.py` 生成 `analysis_plan.draft.json`：

```json
{
  "case_id": "CASE-01",
  "table": "measurements",
  "target": "yield_pct",
  "features": ["temp_C", "impurity_pct"],
  "group_by": ["treatment"],
  "key_columns": ["sample_id"],
  "cleaning": {
    "drop_duplicates": true,
    "required_columns": [],
    "missing_policy": "report",
    "outlier_policy": "report",
    "iqr_k": 1.5
  },
  "charts": [
    {"id": "CH1", "type": "histogram", "column": "yield_pct", "rationale": "..."}
  ]
}
```

- 表：`case.json` 的 `table`/`dataset`/`main_table` 提示，否则最大表；
- 目标：`target`/`label`/`response`/`outcome` 提示，否则按列名（class/quality/strength/species 等）猜；
- 特征：提示的 `features`/`predictors`，否则全部数值列（除目标）；
- 分组：提示的 `group_by`/`groups`；否则若目标为类别列则用目标；再否则低基数类别列（2–20 类）；
- 清洗默认：`drop_duplicates=true`（记录移除行数）、缺失/异常**只报告不删除不填补**；要清洗时
  必须在计划里明确写 `missing_policy`（`drop_rows`/`impute_median`/`impute_mean`/`impute_mode`）
  或 `outlier_policy`（`clip_iqr`），脚本会记录规则与影响行数；
- 图表：`plan_analysis.py` 按数据类型选（见 `quality_and_stats.md`）；可增删改，每个图要有
  `rationale`（选择理由）。

## 6. 任务 SQL（`work/queries.json`）

```json
{"queries": [
  {"id": "Q1", "purpose": "count measurements per treatment",
   "sql": "SELECT treatment, COUNT(*) AS n FROM measurements GROUP BY treatment ORDER BY treatment"},
  {"id": "Q2", "purpose": "join measurements to batches (safe N:1 direction)",
   "sql": "SELECT b.operator, AVG(m.yield_pct) AS mean_yield FROM measurements m JOIN batches b ON m.batch_id = b.batch_id GROUP BY b.operator"}
]}
```

`run_queries.py`：
- 只读连接（`file:...?mode=ro` + `PRAGMA query_only=ON`）；写/DDL（INSERT/UPDATE/DELETE/DROP/
  ALTER/CREATE/ATTACH/…）在执行前拒绝并记录 `status="rejected"`；
- 出错记录 SQLite 错误 + **修复建议**（最接近的列名/表名）；修好后用**同一 id**重跑，
  `query_log.jsonl` 保留每次尝试，`query_results.json` 为最新结果；未修复的失败必须在
  `work/query_notes.json` 或 `answers.uncertainties` 解释（门禁要求）；
- 记录 columns/rows（默认最多 2000 行，`truncated` 标记）/row_count/耗时/执行时间；
- JOIN 的 fan-out 警告（见上）；每个查询导出 `work/query_outputs/<id>.csv`；
- 汇总写出 `work/query_results.json`、`work/query_log.jsonl`、`work/all_queries.sql`。

## 7. 清洗、统计与图表（`work/stats_results.json`）

`clean_and_stats.py` 读取 `analysis_plan.json`（无则用 draft）：
- 清洗：去重 → 缺失策略 → 数值转换 → 异常策略；每步写入 `cleaning_rules`（rule/applied/
  rows_removed/columns/detail）；行数对账 `n_raw - removed_duplicates - removed_missing = n_cleaned`
  必须成立；清洗后的数据写入 `work/cleaned_data.csv`（带列名，缺失为空）；
- 质量：`quality.missing_raw/missing_cleaned`、`duplicates`、`key_duplicates`、`outliers`（IQR 1.5
  与 |z|>3）、`categorical_summary`、`cast_failures`、`row_count_reconciliation`；
- 统计：`summary_stats`（数值列 n/均值/标准差/中位数/Q1/Q3/最小/最大/偏度/峰度）、
  `group_stats`（按组给数值指标的 n/mean/sd/median/min/max）、`correlations`（Pearson 矩阵 +
  最强相关对）、`tests`（见 `quality_and_stats.md`）；
- 图表：`charts/*.svg` + `charts_manifest.json` + `chart_selection.json`（每图有 type/columns/
  rationale/n_points）。

## 8. 回答（`work/answers.json`）

案例 `questions` 非空时，**每个问题恰好一条答案**：

```json
{"case_id": "CASE-01", "answers": [
  {"question_id": "Q1", "question": "…", "answer": "…", "value": 41,
   "evidence": [{"type": "query", "ref": "Q1"}, {"type": "query", "ref": "Q4"}],
   "uncertainty": "…"}
], "uncertainties": ["…"], "limitations": ["…"]}
```

`evidence` 类型（至少一条，均可由门禁解析）：
- `{"type": "query", "ref": "<query id>"}`（该查询必须存在且状态 ok/ok_empty）
- `{"type": "stat", "ref": "summary_stats:<column>:<metric>"}`（metric：n/mean/sd/median/q1/q3/min/max/skew/kurtosis/n_missing）
- `{"type": "group", "ref": "group_stats:<group_by>:<group>:<column>:<metric>"}`
- `{"type": "test", "ref": "tests.regression.r2"}` / `tests.group_comparison` / `tests.categorical_association` / `tests.assumptions`
- `{"type": "field", "ref": "<table>.<column>"}`
- `{"type": "chart", "ref": "<chart id>"}`
- `{"type": "quality", "ref": "missing_raw"}` / `duplicates` / `outliers` / `row_count_reconciliation`
- `{"type": "snapshot", "ref": "<snapshot table>"}`

若答案带 `value` 且证据是 `stat`/`group`，门禁会把 `value` 与重算值比较（容差 1e-3）。
`answer` 用自然语言写结论；`uncertainty` 写假设、边界、缺失/异常、未覆盖部分。

## 9. 门禁与交付

`validate_outputs.py`（必须 PASS）随后 `assemble_outputs.py` 写出 `/app/output`：
`result.json`、`analysis_results.json`、`cleaned_data.csv`、`summary_statistics.csv`、
`quality_report.json`、`query_results.json`、`query_log.jsonl`、`sql_queries.sql`、
`charts_manifest.json`、`charts/*.svg`、`data_dictionary.json`、`field_dictionary.{json,md}`、
`schema.md`、`answers.json`、`evidence.json`、`code_manifest.json`、`reproduce.sh`、
`checklist.json`、`report.md`、`validation_results.json`，并按 `output_contract` 复制映射文件。
