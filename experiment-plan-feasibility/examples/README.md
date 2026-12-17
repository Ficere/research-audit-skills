# 示例（合成案例，非正式案例答案）

- `synthetic_case/`：自造的虚构 48 人唾液皮质醇研究（3 个版本 v1/v2/v3），含
  `case.json`（资源/价格/预算/期限/参数域/必需验证/候选方案）与 `protocol.txt`（协议摘录，
  给出参数上限与伦理要求）。故意设置：v1 参数越界 + 样本不足 + 高风险缺 fallback +
  伦理状态未写；v2 预算/工期刚好满足但 IRB 待批（20 天）+ 外协读板机等待 4 天；
  v3 样本 40 < 48。
- `example_output/`：用本 Skill 在合成案例上生成的**示例输出**：`feasibility_report.md`、
  `findings.json`、`plan.json`、`risks.json`、`calculations.json`、`evidence.json`、
  `checklist.json`、`result.json`；以及 Agent 写入的 `analysis.input.example.json`、
  `feasibility_review.input.example.json`。`case_id = SELF-FEAS-01`，**不是任何正式案例的结果**。

复现：

```bash
cd /path/to/skill   # 本目录的上一级（含 scripts/）
python3 scripts/selfcheck.py --work /tmp/feas-selfcheck
```
