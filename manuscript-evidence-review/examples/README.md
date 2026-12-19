# 合成示例（self-check fixture，非隐藏/正式案例答案）

`SELF-MSR-01` 是自造稿件（约 1.5k 字符，7 块，6 个 section，2 条参考，含 6 个刻意埋设的问题与 1 个 needs_review 主张）。

- `synthetic_case/input/`：`manuscript.md`、`case.json`（7 个 review_facets、契约 8 字段、required_finding_fields）、`task.md`。
- `example_output/`：完整运行产物（`result.json`、`review_report.md`、`evidence.json`、`revisions.json`、
  `facet_status.json`、`findings.json`、`coverage.json`、`review.json`、`auto_checks.json`、`manuscript.json`、
  `manuscript_blocks.txt`、`facets.json`、`references.json`、`validation.json`）。
  关键结果：8 条 findings（6 major / 1 minor / 1 info；statistics_issue 3、citation_mismatch 2、method_gap 1、
  norm_issue 1、needs_review 1）；7 个 facet：5 issues / 1 needs_review / 1 pass；`result_status=issues_found`；
  `evidence.json.all_verified=true`；预检 14 条信号（摘要 25% vs 18%、n=120 vs 110、p 值无检验/统计量/CI、
  [3] 无参考、Smith (2019) 与 [2] 不符、Figure 1 无 caption、4 个披露缺失、未报告随机化/盲法）。

复现：`python3 scripts/selfcheck.py --work /tmp/msreview-selfcheck`（65 条断言）
