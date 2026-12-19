# 重算规则（`design_calc.py`）

所有数值来自 `design_input.json`；缺失值报 not_assessable/条件，不填默认值（`blocks` 缺省按 1 仅表示单一区组，
可在 assumptions 说明）。`calculations.json` 是唯一算术事实源，评审判定必须与之一致。

## 1. 预算

- `subtotal = Σ(qty × unit_price)`（仅完整定价的 `line_items`；缺 qty 或单价 → `incomplete_items`，不计入）
- `total = subtotal × (1 + overhead_rate)`；或 `plan.total_cost × (1 + overhead_rate)`（无 line_items 时）
- `delta = limit − total`；`within = total ≤ limit`；超限 → 阻断 `B_BUDGET`；
  无条件上限 → 条件 `C_BUDGET_UNKNOWN`；条目缺价 → 条件 `C_COST_INCOMPLETE`；无报价 → 条件 `C_COST_UNKNOWN`
- `overhead_rate`: `0.05` 或 `5`（>1 按百分数 /100）；币种不换算，混币种时提示

## 2. 工期（关键路径 + 并行等待）

- 步骤图：`dependency` 用步骤名/序号；`finish(step) = max(finish(deps)) + wait_days + duration_days`；
  有环时忽略环边并警告；无步骤 → 工期未知（`C_TIMELINE_UNKNOWN`）
- `procurement_wait = max(line_items[].lead_time_days)`（没有为 0）
- `booking_wait = max(使用设备的 booking_wait/lead_time)`；使用设备 = 步骤/条目中 `equipment_id` 的并集；
  若都没有标 equipment_id，则保守地把契约全部资源视为需要并说明假设；`booking_wait_days_sum` 也给出供敏感性检查
- `ethics_approval = approval_days`：伦理 required 且状态非 approved/exempt 时计入；
  `not_started`/`rejected` → 阻断 `B_ETHICS`；`pending`/`not_mentioned` → 条件 `C_ETHICS`
- `total_days = critical_path + procurement_wait + booking_wait + ethics_approval`
- `allowed_days = max_days` 或 `end_date − start_date + 1`；`within = total ≤ allowed`；超期 → 阻断 `B_TIMELINE`；
  未给期限 → 条件 `C_DEADLINE_UNKNOWN`

## 3. 样本量

- `conditions = conditions 或 Π(各因子水平数)`
- `required = conditions × replicates_per_group × blocks + Σ(separate=true 的对照 n)`
  （若给 `samples_required` 则用它代替公式部分，再加 separate 对照）
- `available` 来自 `sample_availability`；`sufficient = available ≥ required`；不足 → 阻断 `B_SAMPLES`；
  任一侧缺失 → `C_SAMPLES_UNKNOWN`
- 缺 `replicates_per_group`/`conditions`/`samples_required` → 需求无法确定 → 条件

## 4. 样本量与功效（两组均值比较，双侧正态近似）

输入 `design_requirements.effect_size = {delta, sd, groups}`、`alpha`（默认 0.05）、`power`（默认 0.80）、
`dropout_rate`（默认 0）。`n_per_group_used = candidates.n_per_group 或 replicates_per_group × blocks`。

- 所需每组样本：`n = ceil(2 × ((z_{1−α/2} + z_{power}) × sd / |delta|)^2)`；
  脱落校正：`n_adj = ceil(n / (1 − dropout_rate))`；`required_total = n_adj × groups`
- 实际功效：`power = Φ(|delta|/(sd·√(2/n)) − z_{1−α/2}) + Φ(−|delta|/(sd·√(2/n)) − z_{1−α/2})`
- `adequate = achieved_power ≥ target_power`
- 没有 `effect_size{delta,sd}` → 不计算（`power.note`），在 `limitations` 说明；多组/比例/重复测量设计
  不按两组公式假装计算（用 custom_validation + 说明）

## 5. 参数有限域

- 域：`allowed` 列表（数字按容差相等、字符串相等）优先；否则 `min ≤ value ≤ max`（数字）；
  都没有 → `not_assessable`
- 方案 `parameters` 缺该参数 → `not_specified` → 条件 `C_PARAM_MISSING`；越界/不在允许集合 → 阻断 `B_PARAM`

## 6. 必需验证规则（`required_validation[].kind`）

| kind | 实际值 | 通过条件 |
|---|---|---|
| `budget_le` | 预算 total | total ≤ target（缺省=limit） |
| `timeline_le` | 总工期 | total_days ≤ target（缺省=allowed） |
| `samples_ge` | 样本需求（`use:"available"` 时用可得量） | actual ≥ target |
| `power_ge` | 达到功效 | actual ≥ target（缺省=power） |
| `param_in_domain` | 越界参数个数 | == 0（有域时） |
| `params_covered` | 未设参数个数 | == 0（有域时） |
| `replicates_ge` | n_per_group | ≥ target |
| `controls_ge` | 对照数 | ≥ target |
| `randomization_present` | variables.randomization | 非空且不是 none/no/not_applicable |
| `blinding_present` | variables.blinding | 同上 |
| `ethics_status` | 伦理状态 | 未要求 或 状态 == target（默认 approved） |
| `condition_count_ge` | 条件数 | ≥ target |
| `cost_per_sample_le` | total / required | ≤ target |
| 其它（如 `assessor_blinding`） | — | `status="manual"`：评审在 `custom_validation` 提供 pass/actual/note |

结果：`pass` → 通过；`fail` → 阻断 `B_VALIDATION`；`not_assessable`（缺输入 → 条件另计）；`manual` →
需 custom_validation；推荐方案 custom pass=false → 阻断。

## 7. 对照、风险、设备

- 对照：`min_controls` 给出时，少于该数 → 阻断 `B_CONTROLS`；未给且无对照 → 条件 `C_CONTROLS`；
  无阴性/空白/基线类 → 阻断（有 min_controls）或条件
- 风险：候选 `risks[]` 中 `severity=high` 且无 `fallback` → 阻断 `B_RISK`
- 设备：使用设备 `status=missing` → 阻断 `B_EQUIPMENT`；`external/purchase` → 条件 `C_EQUIPMENT_EXTERNAL`；
  `not_specified` 或不在契约 → 条件 `C_EQUIPMENT_UNKNOWN`

## 8. 判定

- `infeasible`：任一阻断 `B_*`
- `conditionally_feasible`：无阻断、有任一条件 `C_*`
- `feasible`：无阻断、无条件
- 不在计算器内、但在设计评审中出现的判断（如专家/盲法）用 `custom_validation`，不能推翻重算的阻断。

## 9. 重算自查

- [ ] 预算合计 = 逐条 qty×unit_price 之和 × (1+overhead)，与 `calculations.json` 一致；
- [ ] 关键路径与总工期逐项可加；允许天数 = 起止含首尾（+1）；
- [ ] 样本需求 = 条件数×重复×区组 + 独立对照；n/组 = 重复×区组；
- [ ] 每组所需样本 (含脱落) 与达到功效与 `calculations.json` 一致；
- [ ] 每个参数域逐项通过/越界；每条必需验证规则有 pass/fail/manual 结果；
- [ ] 推荐方案 verdict 与重算一致，且不是 infeasible。
