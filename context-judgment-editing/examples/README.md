# 合成示例（非正式案例答案）

本目录是一个**自造的合成案例** `C99`，用于复现接口、演示字段写法；它**不是**平台固定
案例（C01–C03）的答案，也不包含任何隐藏材料。正式评测时 3 个固定案例由平台提供。

| 路径 | 内容 |
|---|---|
| `synthetic_case/input.json` | 合成案例的 `case.json`（含 `candidate_groups`、`output_contract`） |
| `synthetic_case/task.md` | 合成任务说明 |
| `synthetic_case/document.txt` | 合成 Word 的提取文本（`[¶n]` 段号、高亮/批注/表格标记） |
| `synthetic_case/candidates.md` | 候选上下文卡片（6 个候选，其中 `C99-6` 为组候选） |
| `synthetic_case/expected_judgments.json` | 合成案例的期望判断（2 应修改 + 4 应保留） |
| `example_output/result.json` | 组装后的最终结果（外层五字段 + 逐候选） |
| `example_output/judgments.json` | 归一化逐候选判断 |
| `example_output/evidence.json` | 逐字证据登记 |
| `example_output/candidate_table.md` | 一候选一行的核对表 |
| `example_output/judgment_report.md` | 完整可读报告 |
| `example_output/analysis_report.md` | 由 `output_contract` 字段 `analysis_report` 映射出的报告 |

合成 docx 不随包提交（二进制不允许）；它由 `scripts/selfcheck.py` 在 `work/` 现场生成
（标题、黄色高亮、原生批注、候选清单表格、锁定段落、组候选）。复现：

```bash
python3 scripts/selfcheck.py --work /tmp/ctx-selfcheck
# 期望：RESULT: PASS (44/44 checks)
# 产物：/tmp/ctx-selfcheck/synth/output/ 与 .../fallback/
```

## 合成案例要点

- `C99-1`“值得注意的是”：句首强调包装，删除后信息完整 → **应修改**（仅删强调语）。
- `C99-2`“显著高于”：统计比较结果 → **应保留**。
- `C99-3`“综上所述”：纯收束套语，后面有限定 → **应修改**（删套语、保留限定）。
- `C99-4`“仅适用于”：适用范围边界 → **应保留**。
- `C99-5`“提供了重要依据”：位于【锁定】段落，作者范围外 → **应保留**。
- `C99-6`“其一/其二/其三”：同段机制枚举，`candidate_groups` 合并为一个候选 → **应保留**
  （段内枚举不作为段首序数模板）。
