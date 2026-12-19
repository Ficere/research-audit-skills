# 合成示例（非正式案例答案）

本目录是**自造合成案例** `SELF-DB-01`：一个实验室反应产率数据库（SQLite：
`measurements` 41 行 + `batches` 4 行；CSV：`sites` 2 行），含缺失值、完全重复行、异常值、
外键连接、字典/文档说明与 output_contract。用于演示接口与字段写法；**不是**平台固定
案例（UCI Concrete / Iris / Wine）的答案。

| 路径 | 内容 |
|---|---|
| `synthetic_case/case.json` | 合成输入（questions、目标/分组提示、data_dictionary、output_contract） |
| `synthetic_case/codebook.md` | 合成 codebook（extract_docs/字典解析可读） |
| `synthetic_case/schema.md` | `inspect_db.py` 生成的表画像 + 连接候选（measurements→batches N:1） |
| `synthetic_case/field_dictionary.md` | 字段解释（含字典说明与覆盖率） |
| `synthetic_case/analysis_plan.json` | 清洗/目标/分组/图表计划 |
| `synthetic_case/queries.json` | 任务 SQL（含被拒绝的写操作、修复前后的失败查询、fan-out 演示） |
| `synthetic_case/query_notes.json` | 失败/膨胀查询的说明 |
| `synthetic_case/answers.json` | 3 个问题的答案 + 可解析证据（query/group/test） |
| `example_output/result.json` | 外层字段 + 主结果 + 契约映射 |
| `example_output/analysis_results.json` | 答案 + 描述/分组/相关/检验 + 质量摘要 |
| `example_output/report.md` | 完整中文报告（12 节） |
| `example_output/quality_report.json` | 缺失/重复/异常/对账/清洗规则/假设检查 |
| `example_output/summary_statistics.csv` | 数值列统计表 |
| `example_output/cleaned_data.csv` | 清洗后数据（40 行） |
| `example_output/query_results.json` | 各查询结果/状态/错误/fan-out 警告 |
| `example_output/sql_queries.sql` | 全部可执行 SQL |
| `example_output/charts_manifest.json` | 图表清单与选择理由 |
| `example_output/charts/*.svg` | 6 张 SVG 图（直方图/箱线/散点/热图） |

## 合成案例要点

- 数据库：`measurements` 41 行（含 1 行完全重复）、`batches` 4 行（`batch_id` 主键）、
  `sites` CSV 2 行。`yield_pct` 缺 2 行、`temp_C` 缺 1 行、`yield_pct` 有一个 150% 异常值。
- 清洗：默认只报告缺失/异常；`drop_duplicates=true` 移除 1 行 → 41 → 40；行数对账平衡。
- 查询：Q4 首次 `no such column: nonexistent_col`（记录错误+修复建议），修好后 41 行；
  Q5 `DELETE` 被只读守卫拒绝（`status=rejected`）；Q6 交叉连接触发 fan-out 警告，已在
  `query_notes.json` 解释。
- 统计：`yield_pct ~ temp_C + impurity_pct` OLS（n=37 完整行，R² 由数据算出）、
  treatment 单因素 ANOVA（F/p）、假设检查；结果与 `cleaned_data.csv` 可由门禁重算。
- 图表：目标直方图、按 treatment 箱线图、temp_C–yield 散点、相关热图、特征直方图，共 6 张。
- 门禁：`validate_outputs.py` PASS；14 个负例（行数/均值/答案/证据/值不一致/写 SQL/
  未解决查询/空图/字段缺失/规则丢失/对账破坏/报告主题缺失/清洗 CSV 行数）全部被拒。
- 不随包提交二进制 SQLite：数据库由 `scripts/selfcheck.py` 在 `work/` 现场生成。

## 复现

```bash
python3 scripts/selfcheck.py --work /tmp/db-selfcheck
# 期望：RESULT: PASS (86/86 checks)
# 产物：/tmp/db-selfcheck/case/output/
```
