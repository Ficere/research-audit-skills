# 输出文件与字段契约

## 1. `/app/output` 交付物

| 文件 | 内容 | 何时必须 |
|---|---|---|
| `comparison_matrix.json` | 统一矩阵：9 字段×每方案、指标与权重、契约、每方案重算列（成本/工期/风险/分数/排名/判定/阻断/条件）与完整度 | 总是 |
| `comparison_report.md` | 人读报告：口径、横向表、九字段矩阵、成本/工期核算、选择与理由、敏感性、风险、确认项、逐字证据、未知/局限、文件 | 总是 |
| `selection.json` | 推荐方案、排名、分数、判定、理由、未选原因、绑定约束、条件、平手规则、敏感性、置信度 | 总是 |
| `plan.json` | 推荐方案可执行画像（字段/参数/成本/工期/条件/阻断）；全不可行时为 `none` + 绑定约束/最小修复 | 总是 |
| `risks.json` | 评审风险表 + 重算风险分与闸门结果 | 总是 |
| `confirmations.json` | 人工确认项 + 自动识别的待确认（伦理/外协/等待） | 总是 |
| `calculations.json` | 全部重算明细（成本、关键路径、设备、伦理、参数域、验证、风险、分数、排名、支配、敏感性、选择） | 总是 |
| `evidence.json` | 逐方案来源定位、逐字引文、指标来源、材料索引 | 总是 |
| `validation.json` | review 门禁结果（错误/警告/检查计数） | 总是 |
| `result.json` | 结构化总结果（见下） | 总是 |

若输入 `output_contract` 给出字段/文件名，`assemble_outputs.py` 按字段关键词映射/复制文件，
并把每个契约字段写进 `result.json`。

## 2. `result.json`

| 字段 | 说明 |
|---|---|
| `case_id` | 来自输入（必填） |
| `status` | `ok` / `partial` / `failed` |
| `task` | 本 Skill 任务说明 |
| `research_question` / `objective` | 来自输入/analysis |
| `recommended_plan` | 推荐方案 id（全不可行时 `none`） |
| `selection_status` | `selected` / `no_feasible_plan` |
| `ranking` | 非阻断方案按分数的排名 |
| `verdicts` | 每方案 `feasible`/`conditionally_feasible`/`infeasible` |
| `scores` / `costs` / `total_days` | 每方案分数/总成本/总工期 |
| `binding_constraints` | 阻断出现的约束类别 |
| `confidence` | 推荐置信度 |
| `outputs` | 契约字段 → 文件名（无契约时默认文件清单） |
| `sources` | case 路径/哈希、方案 source_ref、材料文件、证据文件 |
| `uncertainties` | 条件、平手、低置信度、unknown |
| `missing_info` | 缺成本/工期/权重等 |
| `limitations` | 非真实报价/批文/档期、模型与范围限制、run_notes 追加 |
| `change_records` | 权重来源与取值、判定结果、推荐与覆盖理由、run_notes 追加 |
| `stage_status` | discover/extract/calc/validate/assemble |
| `validation` | 门禁 ok/errors/warnings |
| `run` | work/output 目录、生成时间、工具标识 |
| `<contract_field>` | 输入 `output_contract` 的每个字段 → 文件名 |

## 3. `comparison_matrix.json`

- `fields`：九字段 id + 中文标签；
- `metrics`：指标 + 方向 + 单位 + 原始/归一化权重；
- `plans[]`：`plan_id/version/name/source_ref`、`cells[field] = {text, status}`、
  `computed = {cost_total, cost_source, budget_ok, total_days, deadline_ok, risk_score,
  high_risks_without_fallback, score, score_coverage, rank, verdict, blockers, conditions,
  ethics, equipment}`；
- `completeness`：`cells_filled/cells_total/ratio`（必须 1.0）。

## 4. `calculations.json` 关键字段

`plans[].cost{total,source,line_items,material_lead_days}`、`budget_check`、
`timeline{steps_days,material_lead_days,equipment_wait_days,ethics_lead_days,total_days,
limit_days,ok,margin_days,formula}`、`equipment[]`、`ethics{required,status,lead_days,result}`、
`parameter_checks[]`、`validations[]`、`risk{risk_score,high_without_fallback,items}`、
`metrics`、`score`、`score_coverage`、`metrics_missing`、`metric_scores`、`rank`、
`near_tie`、`dominated_by`、`verdict`、`blockers`、`conditions`、`unknowns`；
顶层 `weights_source`、`ranking`、`selection`、`sensitivity`、`binding_constraints`、
`closure{plans_in,plans_evaluated,verdicts,all_plans_judged}`。

## 5. 与任务输出要求的对应

| 任务要求 | 落点 |
|---|---|
| 实验方案：假设/变量/对照/步骤/参数/资源/判读标准 | 九字段矩阵 + `comparison_report.md` 3.2 + `plan.json` |
| 依据与风险：文献/设备/历史记录依据、风险与异常处置 | `evidence.json` 逐字引文 + `risks.json` + 报告第 6/8 节 |
| 确认项：安全/伦理/设备/专家确认，不写成已确认事实 | `confirmations.json` + 报告第 7 节 + `limitations` |
| 比较与选择：可比矩阵、数字来源、选择与舍弃理由 | `comparison_matrix.json` + `selection.json` + 报告第 3/4 节 |
| 敏感性与前提 | `calculations.sensitivity` + `selection.sensitivity_statement` + 报告第 5 节 |
