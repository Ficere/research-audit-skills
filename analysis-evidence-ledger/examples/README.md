# 合成示例（self-check fixture，非隐藏/正式案例答案）

`SELF-DA-01` 是自造数据，用来演示完整流程与接口；**不包含任何组织方正式案例数据**。

- `synthetic_case/input/`：`measurements.csv`（38 行，y=2x+1，含 3 条重复、3 条 y 缺失、1 条 x 缺失、1 条标注 excluded）、
  `schema.sql.txt`（SQLite 表结构；实际 `.sqlite` 文件由 `scripts/selfcheck.py` 运行时创建，**不随包提交二进制**）、
  `case.json`（`output_contract` 8 字段）、`task.md`、`data_dictionary.md`。
- `example_output/`：该输入一次真实运行的结果（`result.json`、`stats.json`、`analysis_log.json`、
  `tables/`、`figures/`、`clean/`、`analysis_plan.json`、`result_fields.json`、`validation.json`）。
  关键数字：清洗后 30 行（去重 3 / 去缺失 4 / 过滤 1），y 均值 32，Pearson r=1，Welch diff=-30（p<1e-6），
  回归截距 1 / 斜率 2 / R²=1，SQL 分组 A/B/C = 3/2/1 行。

复现：
```bash
python3 scripts/selfcheck.py --work /tmp/da-selfcheck
```
