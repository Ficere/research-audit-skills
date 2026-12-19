# `review.json` 字段与九字段矩阵

`review.json` 是 Agent 的比较结论与人可读分析。`validate_review.py` 用它对照
`calculations.json` 做门禁；`assemble_outputs.py` 用它生成报告与 `selection.json`。
模板见 `templates/review.template.json`。

## 1. 结构

```json
{
  "case_id": "…",
  "matrix": {"plans": {"P1": {"objective": "…", "hypothesis": "…", "variables": "…", "controls": "…",
      "steps_readout": "…", "parameters": "…", "resources_time_cost": "…", "risks_exceptions": "…", "evidence": "…"}, "…": {}}},
  "selection": {
    "recommended_plan": "P2", "status": "selected",
    "rationale": "至少 30 字：为什么是它、它需要哪些条件、其他为什么不行",
    "why_not_others": {"P1": "具体原因（分数差/被支配/阻断项）", "P3": "…"},
    "binding_constraints": ["deadline_exceeded", "parameter_out_of_domain"],
    "tie_breaker_used": "若 near_tie=true 必填：分数→成本→工期→风险→plan_id 的次序",
    "sensitivity_statement": "权重变化/情景下谁会反超；与 sensitivity.changes_on_other_weights 一致",
    "confidence": "high|medium|low",
    "override_reason": null,
    "evidence": []
  },
  "numbers_cited": [{"label": "P2 total cost", "plan_id": "P2", "field": "cost.total", "value": 6600, "unit": "CNY"}],
  "evidence_quotes": [{"plan_id": "P1", "source_ref": "materials/preliminary_data.md#b0002", "quote": "逐字片段"}],
  "risks": [{"plan_id": "P2", "id": "R2", "description": "…", "likelihood": "medium", "impact": "high",
             "trigger": "…", "mitigation": "…", "fallback": "…", "escalation": "…"}],
  "confirmations": [{"item": "…", "why": "…", "who": "…", "source_ref": "case.json#…"}],
  "unknowns": ["…"], "limitations": ["至少一条"]
}
```

## 2. 九字段（每个方案每项必须有内容）

| 字段 | 写什么 | 完成标准 |
|---|---|---|
| `objective` | 该方案的研究目标与可检验问题 | 具体到样本/指标/终点，不是泛泛目标 |
| `hypothesis` | 可证否的假设 | 含阈值或预期方向 |
| `variables` | 自变量、因变量、控制变量 | 列出并说明控制方式 |
| `controls` | 对照组/空白/校准/内参 | 至少写清一个对照或说明输入未提供 |
| `steps_readout` | 步骤与判读标准（接受阈值） | 执行者能照着做或知道缺什么 |
| `parameters` | 关键参数取值 + 有限域/V 规则结果 | 数值与域一致，越界必须写 |
| `resources_time_cost` | 设备状态/等待、成本、工期、期限对比 | 数字与 `calculations.json` 一致 |
| `risks_exceptions` | 主要风险、触发条件、缓解/兜底与异常处置 | 高风险必须有可执行处置 |
| `evidence` | 证据与来源定位（`case.json#…` / `材料#bNNNN`） | 能回查逐字引文 |

> 「七类字段」的覆盖：目标（objective）、假设/变量/对照（hypothesis/variables/controls）、
> 步骤与判读（steps_readout）、参数（parameters）、资源/时间/成本（resources_time_cost）、
> 风险与异常（risks_exceptions）、证据（evidence）；另有九字段形式把 variables/controls 分开。
> 报告与矩阵同时给出，确保任何分档口径都能找到对应内容。

## 3. `numbers_cited`

- `field` 只支持：`cost.total`、`cost.material_lead_days`、`timeline.total_days`、
  `timeline.limit_days`、`timeline.steps_days`、`timeline.equipment_wait_days`、
  `timeline.ethics_lead_days`、`score`、`rank`、`risk.risk_score`。
- **推荐方案的 `cost.total`、`timeline.total_days`、`score` 必须被引用且值相等**（容差 1e-6）。
- 计算值为 null 时引用只能记 null 并进 warnings；不得编数。

## 4. `evidence_quotes`

- 每方案至少一条。`source_ref` 二选一：
  - `case.json#<JSON 路径>`（如 `case.json#candidate_plans[0].evidence[0].quote`）；
  - `<材料相对路径>#bNNNN`（`materials.txt` 中的块锚，如 `materials/preliminary_data.md#b0002`）。
- `quote` 必须是该定位文本的逐字子串（空白差异可归一化）；查找不区分引号样式。
- 禁止拼接两个字段/两段话；禁止引用自己写的 review 或分析文件（只能引用输入材料）。

## 5. 选择与覆盖规则

- `recommended_plan` 必须等于 `calculations.selection.recommended_plan`；要覆盖时必须：
  - 写 `override_reason`；
  - `selection.evidence` 给逐字证据；
  - 被覆盖到的方案不能是 `infeasible`；
  - `numbers_cited` 引用被推荐方案的核心数字。
- `status` 与 `calculations.selection.status` 一致（`selected` 或 `no_feasible_plan`）。
- `why_not_others` 覆盖所有未选方案；对阻断方案的原因要提到阻断项（引擎/验证器会检查关键词）。
- `binding_constraints` 与 `calculations.binding_constraints` 一致（否则仅 warning，但建议一致）。
- `near_tie=true` 时 `tie_breaker_used` 必填。
- `sensitivity.changes_on_other_weights` 非空时 `sensitivity_statement` 必填，并提到会反超的指标/情景。

## 6. 风险、确认项、未知与局限

- `risks`：推荐方案的**所有 high 影响风险**必须在其中，且 `trigger/mitigation/fallback/escalation`
  都非空；medium 风险至少给 `mitigation` 或 `fallback`；所有条目至少要有 `trigger` 与
  `mitigation`。推荐方案之外的方案风险可选（建议列主要风险）。
- `confirmations`：只要推荐方案有条件、或任何方案有 pending/未知伦理、或有外协/采购/等待/
  状态不明设备，就至少要有一条；每条必须有 `item`、`why`、`who`，最好带 `source_ref`。
- `unknowns`：输入缺失、不可验证项、对「非真实档期/报价/批文」的声明。
- `limitations`：至少一条；如实写模型/数据/适用范围限制，不写未做过的验证。

## 7. 写作要点

- 每个数字都能在 `calculations.json` 找到；不要写「大约」「估计」而不给依据。
- 比较要有取舍：至少指出一个「A 在什么指标上更好、为什么仍然选 B」或「指标间可互换」
  （tradeoffs 由引擎给出，可引用）。
- 「什么前提变化会换选」写清：权重、约束、价格、等待天数、指标值。
- 不可行方案不写「建议改进后选用」而不说明还需要什么变更；全不可行时不选任何方案。
