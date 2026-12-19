# 输出契约与字段说明

## 1. 外层字段

`result.json` 必须包含：

| 字段 | 说明 |
|---|---|
| `case_id` | 输入 case.json 的案例编号 |
| `result` | 主结果对象：推荐方案、关键参数、可行域、响应指标、搜索策略、成本时间权衡、候选排序、设计、风险、异常处理、确认项、findings、缺失/假设/限制 |
| `evidence` | 证据登记：finding 的 `source_ref`（+ 可选逐字引文/定位）+ 输入声明的 sources |
| `status` | `ok` / `partial` / `failed`；另给 `status_zh`（成功/部分完成/失败）与 `status_reason` |
| `uncertainties` | 缺失信息、限制、校验 warning；未量化/未确认的项都在这里可查 |
| `output_contract_map` | 每个 `output_contract` 字段 → 实际文件名/类型 |
| 其他 `output_contract` 字段 | 若字段名不冲突，直接以“相对文件名”写到 result 顶层（如 `ranking: "ranking.json"`） |

## 2. `work/param_review.json`（校验门禁的输入；可由 draft 修订而来）

```json
{
  "case_id": "CASE-01",
  "recommended_plan_id": "P2",
  "recommended_version": "v2",
  "recommendation_status": "recommend",
  "why_recommended": "…（≥10 字，给出排序逻辑与数值依据）",
  "key_parameters": [
    {"name": "temperature_C", "unit": "°C", "recommended_value": 28,
     "feasible_min": 20, "feasible_max": 30, "allowed_values": null, "step": null,
     "domain_status": "ok", "constraint_kinds": "protocol,material_heat_limit",
     "constraint_sources": ["case.json#parameter_domains[0]", "case.json#material_limits[0]"],
     "basis": "…", "sensitivity": "unknown (no response model / historical data for this parameter)",
     "tradeoff": "…"}
  ],
  "response_metrics": [
    {"name": "yield_pct", "unit": "%", "direction": "max", "target": 80,
     "min_acceptable": 65, "max_acceptable": null,
     "measurement": "HPLC peak area ratio vs internal standard", "acceptable_variation": "±3% relative",
     "how_predicted": "response_model(linear)", "predicted": 83.6, "target_met": true,
     "uncertainty": "no uncertainty stated in input", "source_ref": "case.json#response_metrics[0]"}
  ],
  "search_strategy": {
    "method": "model_assisted_sequential",
    "rationale": "…",
    "initial_points": [
      {"point_id": "S1", "parameters": {"temperature_C": 28, "catalyst_mg": 1.5, "time_min": 30},
       "basis": "incumbent_plan", "predicted": {"yield_pct": 83.6}, "predicted_score": 1.0,
       "cost": 500, "time_days": null}
    ],
    "adaptation": "…",
    "rounds": [{"round": 2, "rule": "…", "points_in_round": 1, "candidate_pool_head": [], "source": "best_predicted"}],
    "stopping_criteria": ["…", "…"],
    "budget": {"max_points": 6, "max_points_source": "search_budget.max_points",
               "initial_points": 3, "points_per_round": 1, "rounds": 3,
               "planned_points": 5, "cost_per_point": 500, "cost_per_point_source": "case.json#cost_per_run",
               "time_per_point_days": null, "total_cost": 2500, "cost_limit": 6000,
               "within_budget": true, "total_time_days": null, "time_limit": 30,
               "budget_reduced": false, "time_reduced": false},
    "fallback": "…"
  },
  "cost_time_tradeoff": {"summary": "…", "rules": ["…"], "chosen_tradeoff": "…"},
  "candidate_ranking": [
    {"plan_id": "P2", "version": "v2", "rank": 1, "verdict": "feasible",
     "targets_met": 1, "targets_total": 1, "response_score": 1.1,
     "cost": 2825, "duration_days": 16, "parameter_ok": true,
     "blockers": [], "conditions": [], "why": "rank 1: …"}
  ],
  "design": {
    "objective": "…", "hypothesis": "…",
    "variables": {"independent": ["…"], "dependent": ["…"], "controlled": ["…"]},
    "control_groups": [{"id": "C1", "name": "blank"}],
    "steps": [{"id": "S1", "name": "…", "duration_days": 5, "runs": 1, "depends_on": [], "equipment_id": "EQ-REACTOR"}],
    "readout_criteria": ["…"], "resources": [{"equipment_id": "EQ-REACTOR", "status": "available", "booking_wait_days": 2, "source_ref": "…"}]
  },
  "risks": [{"id": "R1", "plan_id": "P2", "risk": "…", "severity": "high", "likelihood": "medium",
             "trigger": "…", "mitigation": "…", "fallback": "…", "escalation": "PI", "source_ref": "…"}],
  "exception_handling": [{"scenario": "no_feasible_solution", "condition": "…", "action": "…",
                          "stop_or_continue": "stop", "source_ref": "calculations.ranking"}],
  "confirmations": [{"id": "C1", "item": "…", "who": "PI / device manager / ethics", "status": "needed", "action": "…", "source_ref": "…"}],
  "findings": [{"id": "F1", "type": "blocker|condition|repair|note", "code": "over_budget", "target": "P3",
                "statement": "…", "evidence": [{"source_ref": "case.json#candidate_plans[2]"}], "suggestion": "…",
                "calculation": {"key": "cost", "value": 6200}}],
  "missing_info": ["…"], "assumptions": ["…"], "limitations": ["…"]
}
```

校验规则见 `validate_review.py` 头部注释。要点：
- `recommended_plan_id` 必须等于 `calculations.recommended.plan_id`（没有可行方案时为 `null`）；
- 推荐值必须在可行域内，上下界/允许值必须与重算一致；
- 响应指标的 `predicted` 必须与重算一致，`target` 必须与输入一致，已声明指标必须全覆盖；
- 搜索点必须在可行域内，点数/成本/时间算术必须自洽且不超预算/期限；
- 排序必须覆盖全部方案、rank 为 1..n、verdict/成本/工期与重算一致，且不得丢掉 blockers；
- 计算得到的每个 blocker/condition code 必须在 findings 或 missing_info 中被处理；
- findings 的 `source_ref` 必须可解析（`case.json#…` 路径存在，或 `文件#bNNNN` 在提取块中）；
- 高风险输入风险必须保留；异常处理必须覆盖 6 类场景；确认项不能为空；
- 支持“无可行方案 / 域冲突 / 搜索不可负担”三种分支的合法输出。

## 3. 标准输出文件（`/app/output`）

| 文件 | 内容 |
|---|---|
| `result.json` | 外层字段 + 主结果 + 契约字段映射 |
| `parameter_plan.json` | 推荐方案、关键参数（推荐值/可行域/约束来源/灵敏度）、设计、权衡 |
| `feasible_domain.json` | 参数交集可行域、冲突、来源 |
| `response_metrics.json` | 指标定义、测量方法、预测值/方法/不确定度 |
| `search_strategy.json` | 方法、初始点、轮次规则、停止判据、预算、回退 |
| `cost_analysis.json` | 每方案成本明细、工期、样本、必需验证、搜索预算、修复建议 |
| `candidate_ranking.json` | 排序规则、推荐、逐方案排序 |
| `risks.json` | 风险（触发/缓解/回退/升级）、异常场景处置、确认项 |
| `findings.json` | 阻断/条件/修复/备注（含证据与建议） |
| `evidence.json` | 证据登记（source_ref 列表） |
| `calculations.json` | 全部重算中间量（可复核） |
| `validation_results.json` | 门禁结果 + 每方案必需验证求值 |
| `checklist.json` | 交付自检清单 |
| `report.md` | 完整可读报告（12 节：结论、对比、参数、指标、搜索、权衡、设计、风险、确认、findings、缺失/限制、复现） |

`output_contract` 字段→文件：`discover_input.py` 按字段名/文件名映射到标准文件（例如
`search_plan: "search_plan.json"` 复制 `search_strategy.json` 的内容）。未知字段名回退到
报告或 JSON 摘要；字段映射写入 `result.json["output_contract_map"]`。

## 4. `status` 取值

| 值 | 条件 |
|---|---|
| `ok` | 门禁通过（全部方案已算、排序/推荐/搜索/风险/确认/findings 齐全且一致） |
| `partial` | 门禁有未解决问题，或使用 `--allow-invalid` 交付部分结果；写明原因 |
| `failed` | 无法产出结构化结果（材料不可读等）；写明错误 |

无可行方案、域冲突、预算不足**不是** `failed`：它们是合法结论，状态仍可为 `ok`，
但必须在 `why_recommended`/findings/limitations 中如实说明。
