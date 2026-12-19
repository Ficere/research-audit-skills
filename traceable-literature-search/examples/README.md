# 合成示例（self-check fixture，非隐藏/正式案例答案）

`SELF-LIT-01` 是自造案例：1 个研究问题、3 条实际查询（含 1 条零命中 Crossref 查询）、
3 个数据库导出（10 条原始记录，含 DOI 相同的重复导出但 year/venue 冲突）、1 篇 `provided_paper` 全文
（`paper_g7.txt`）、1 条标题存在但缺作者/摘要的记录、2 条 `is_fixture=true` 的冲突意见。
`criteria.json` 与 `screening_decisions.json` 是示例 Agent 的筛选标准与逐条决策（标为示例）。

- `synthetic_case/input/`：`case.json`、`extra_export.json`、`paper_g7.txt`、`task.md`（**不含组织方隐藏数据**）。
- `example_output/`：完整运行产物（`result.json`、`report.md`、`conflicts.json`、`omissions.json`、
  `evidence_log.json`、`screening.json`、`ranking.json`、`dedup_report.json`、`records_raw.json`、
  `records_deduped.json`、`screening_sheet.csv`、`criteria.json`、`screening_decisions.json` 等）。
  关键结果：10 条原始记录 → 8 个唯一簇（合并 2：DOI 重复 + 全文归并；同题不同作者不合并 → 2 簇）；
  include 3（分数 0.9 全文 strong / 0.8 / 0.8）、maybe 1、exclude 4；冲突 4 条全部 unresolved，
  其中 1 条 fixture 意见标 `input_fixture_not_ground_truth`。

复现：`python3 scripts/selfcheck.py --work /tmp/lit-selfcheck`（59 条断言）
