# 合成示例（非正式案例答案）

本目录是 **自造合成案例** `SELF-OPT-01`：催化偶联反应产率优化（3 个候选版本、有限参数域 +
材料耐温限值、价格/货期/预约等待、预算 6,000 CNY、期限 30 天、6 条必需验证、线性响应模型、
搜索预算、output_contract）。用于演示接口与字段写法；**不是**平台固定 3 案例的答案。

| 路径 | 内容 |
|---|---|
| `synthetic_case/case.json` | 合成输入（3 方案 + 域/限值/价格/资源/验证/指标/模型/历史/搜索预算/契约） |
| `synthetic_case/protocol.txt` | 合成协议材料（extract_docs 可读） |
| `synthetic_case/task.md` | 合成任务说明 |
| `synthetic_case/analysis.draft.json` | `seed_analysis.py` 自动生成的草稿（事实模型） |
| `synthetic_case/param_review.example.json` | 校验通过的 `param_review.json` 示例（= draft） |
| `example_output/parameter_plan.json` | 推荐方案、关键参数、设计与权衡 |
| `example_output/feasible_domain.json` | 域交集结果（temperature_C 被材料限值收窄为 [20,30]） |
| `example_output/response_metrics.json` | yield_pct 指标：预测 83.6%、目标 80、线性模型 |
| `example_output/search_strategy.json` | 模型辅助序贯搜索：初始点/轮次/停止/预算/回退 |
| `example_output/cost_analysis.json` | 逐方案成本/工期/样本/必需验证 |
| `example_output/candidate_ranking.json` | 排序（P2 可行 → P3 超预算 → P1 越界） |
| `example_output/risks.json` | 风险、异常处置、确认项 |
| `example_output/findings.json` | 阻断/条件/修复/备注 |
| `example_output/calculations.json` | 全部重算中间量 |
| `example_output/validation_results.json` | 门禁结果 |
| `example_output/checklist.json` | 交付自检清单 |
| `example_output/report.md` | 完整中文报告 |
| `example_output/result.json` | 外层字段 + 主结果 + 契约映射 |
| `example_output/search_plan.json` / `ranking.json` | 由 output_contract 映射出的文件 |

## 合成案例要点

- **P1（v1）**：temperature_C=37 超出材料耐温 30 °C（协议域 20–35 也被越）→ infeasible；
  预测产率 106.4% 仅作参考，不参与推荐。
- **P2（v2）**：28 °C / 1.5 mg / 30 min，成本 2,825 CNY，工期 16 天（9 步 + 4 货期 + 3 预约），
  预测产率 83.6% ≥ 80 → **feasible，推荐 rank 1**。
- **P3（v3）**：25 °C / 1.0 mg / 60 min，预测产率 86.0% 但成本 6,200 > 6,000 → infeasible
  （超预算），给出修复建议。
- **搜索**：model_assisted_sequential；6 点上限（搜索预算）→ 实际计划 5 点（3 初始 + 2 轮×1），
  总成本 2,500 CNY ≤ 6,000；初始点 = incumbent(P2) + 模型最佳预测点 + maximin 多样点；
  第 2/3 轮按观测重预测并利用+探索；停止判据含目标达成、点数、预算、时间、轮数、无改善、故障。
- **约束交集**：协议域 [20,35] ∩ 材料耐温 [−∞,30] → [20,30]；catalyst 步长 0.5 → 4 个网格值；
  time 允许值 [15,30,45,60]。

## 复现

```bash
python3 scripts/selfcheck.py --work /tmp/opt-selfcheck
# 期望：RESULT: PASS (96/96 checks)
# 产物：/tmp/opt-selfcheck/case/output/ 等
```

自检还覆盖负例（15 条门禁拒绝）、域冲突分支（推荐=null、搜索 blocked）、预算不足分支
（搜索 unfunded）、无模型时的历史 kNN 预测、缺单价不编造成本、跨条目域冲突检测。
