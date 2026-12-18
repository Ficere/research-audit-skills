# 合同算术：成本、工期、样本、参数域、设备量程与必需验证

`recompute.py` 只做算术与规则求值，不判断科学合理性；所有输入来自 `contracts.json`（来自
case.json）与 `plans.json`/`final_plan.json`。任何结果都能在 `calculations.json` 里逐项复算。

## 1. 成本

```
cost_total = Σ_items  qty × unit_price_used
unit_price_used = price_contracts[match(item)].unit_price      （合同价优先）
```

- 条目匹配：规范化名称后精确/包含匹配（`LDH assay kit` ↔ `LDH assay kit`）；匹配不到用计划内
  `unit_price` 并记 `match: plan_only` 与 `W_UNCONTRACTED_ITEM`。
- 计划列出的单价与合同不一致 → `price_mismatch` 记录，`validate_plan.py` 报 `E_PRICE_MISMATCH`
  （必须把清单价改成合同价）。
- `budget_within = cost_total ≤ budget.limit`；`currency` 不换算；未提供的费用（人工/场地）不计，
  在 `notes` 说明。
- 货期：`lead_time_max = max(lead_time_days of items with qty>0)`，合同货期优先。

## 2. 工期（保守下界）

```
duration_days = critical_path_days
              + max(lead_time_max_days, approval_lead_days)
              + booking_wait_days
```

- `critical_path_days`：步骤 `depends_on` DAG 的最长路（`duration_days` 求和）；若所有步骤都有
  显式 `start_day`/`end_day`，则用 `max(end_day) − min(start_day)`（`method` 字段标注）。
  循环依赖/未知依赖会进 `critical_path_notes`。
- `approval_lead_days`：`ethics.approval_lead_days`，仅当 `ethics.approval_status` 不是
  `approved`/`not_required`/`exempt` 时计入。
- `booking_wait_days`：步骤用到的每台设备（`equipment_id` 匹配资源合同）的
  `booking_wait_days` 最大值。
- `time_within = duration_days ≤ deadline.window_days`；日期窗口按含首尾日计算
  `(end − start).days + 1`。
- 这是**保守下界**，不是日历级多设备排程；并行步骤只按 DAG 计。若输入给显式起止天或更细日历，
  用显式字段表达并在方案假设里说明。

## 3. 样本

```
shortage = max(0, samples.required − samples.available)
```

- `shortage > 0` → `negatives: samples_shortage`；判读标准与风险里应有补样/排除的替代路径。
- `samples_geq` 规则按 **available ≥ limit** 判，但若同时 `shortage>0` 该规则也判失败（`shortage`
  写在 detail 里）。

## 4. 参数域

对每个 `parameter_domains` 条目：

```
ok  ⇔  (min is None or value ≥ min) and (max is None or value ≤ max)
       and (allowed is None or value ∈ allowed)
```

- 状态：`ok` / `out_of_domain` / `missing_value`。`negatives` 分别记
  `param_out_of_domain` / `param_missing`。
- 参数值不在任何 domain 中 → `W_PARAM_NO_DOMAIN` 提醒确认（不阻断）。
- 允许值列表可能是整数/字符串；比较用原始 JSON 值。

## 5. 设备量程（capability）

资源合同里 `max_*`/`min_*`（或 `*_max`/`*_min`、`limits{}` 内的数值）与方案参数匹配：
键名去掉 `max_`/`min_` 后的基名（如 `rpm`、`temp_C`、`rpm`）与参数名（`centrifuge_rpm`、
`incubation_temp_C`）规范化后互相包含即匹配。

```
max_<x>: value ≤ limit ;  min_<x>: value ≥ limit
```

- 超限 → `negatives: equipment_limit_exceeded`（带 parameter/value/limit/equipment_id）。
- 设备只对**步骤实际用到**的设备检查（`steps[].equipment_id`）。
- 参数域与设备量程不一致时取更严者；方案参数必须同时满足两者。

## 6. 必需验证规则（`required_validation[]`）

`evaluate_rules` 支持的类型（大小写/连字符不敏感）：

| 类型 | 计算 | 通过条件 |
|---|---|---|
| `budget_leq` / `budget_within` / `cost_leq` | `cost_total` | ≤ limit（缺省用 budget.limit） |
| `time_leq` / `duration_leq` / `within_window` | `duration_days` | ≤ limit（缺省用 deadline.window_days） |
| `samples_geq` / `samples_available_geq` | `samples.available` | ≥ limit（且 shortage=0） |
| `samples_required_leq_available` / `samples_enough` | `samples.required` | shortage = 0 |
| `param_in` / `param_in_domain` / `param_range` | 参数 | 在 domain 内（min/max/allowed） |
| `param_leq` / `param_max` / `param_geq` / `param_min`（或带 `parameter`+`operator`+`limit` 的任意类型） | 参数 | 按 operator 比较 limit |
| `equipment_available` / `resources_available` | 设备 | 步骤用到的设备无 unavailable；状态未知时 `passed=null` |
| `ethics_approved` | ethics | `approved`/`not_required` 为 True；pending 为 null；未写为 False |
| `lead_time_leq` | `lead_time_max_days` | ≤ limit |
| `booking_wait_leq` | `booking_wait_days` | ≤ limit |
| 通用兜底 | `raw.parameter` + `raw.operator` + `raw.limit/max/threshold` | 按 operator |
| 其它 | — | `passed = null` → `E_VALIDATION_UNVERIFIED`，需 `manual_validations` |

规则结果 `{id, type, parameter, limit, computed, passed, detail, formula, source_ref}` 写入
`calculations.json#candidates.<P>.validation_results` / `#final_plan.validation_results`。
`passed=null` 不会默认通过。

## 7. `negatives` / `conditions` 一览

- 硬违背 `negatives`：`budget_exceeded`、`duration_exceeded`、`samples_shortage`、
  `param_out_of_domain`、`param_missing`、`equipment_limit_exceeded`、`equipment_unavailable`、
  `ethics_unaddressed`。
- 需确认 `conditions`（不是硬违背）：`ethics_pending`、`equipment_condition`（external/purchase/
  to_book 等）、`equipment_status_unknown`。确认项与风险预案要覆盖它们。
- 候选 `viable = (negatives 为空) and (failed_validations 为空) and (unverified 为空)`。
- 最终方案若仍有 negatives/failed validations：必须写入 `accepted_deviations`（含 justification 与
  alternative）→ 降级为 warning；`unverified` 必须用 `manual_validations` 人工核验并留方法/证据。
