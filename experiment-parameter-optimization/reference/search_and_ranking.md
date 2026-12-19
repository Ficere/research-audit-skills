# 计算口径、排序规则与搜索设计

`calc_param.py` 的所有算术都是确定性的，输入里没有的数不会出现。本文件解释每个数字
怎么来、为什么这样排序、搜索策略如何选点与停止。

## 1. 成本与工期

| 量 | 公式 / 规则 |
|---|---|
| 方案成本 | Σ(`line_items[].qty × unit_price`)（全部有单价时）；若输入给了 `total_cost` 且与计算不符，用计算值并在 warning 记录 |
| 成本缺失 | 有 `line_items` 但部分缺 `unit_price` → `total=null`（`cost_unverified` 条件），不把缺价当 0；无 `line_items` 但有 `total_cost` → 用输入值（`stated`） |
| 材料货期 | `max(line_items[].lead_time_days)`（缺失项列出，用已知项最大值并 warning） |
| 步骤工期 | 步骤依赖 DAG 的关键路径：`duration = duration_days × runs + waiting_days`；有环 → `step_cycle` 阻断；有步骤缺时长 → `step_duration_missing` 条件；无步骤时可用 `stated_duration_days` |
| 设备等待 | 方案用到的设备（步骤或清单 `equipment_id`）：`available/external` 取 `booking_wait_days`，`purchase` 取 `purchase_lead_days`，取最大值；`missing` 阻断；`not_specified`/`not_listed` 条件 |
| 审批周期 | 涉及人体/动物/人体样本/危险试剂/个人数据等且状态非 approved 时取 `approval_lead_days`（缺失 → 条件 `approval_lead_unknown`）；approved → 0 |
| 总工期 | `关键路径 + max(材料货期, 审批周期) + 设备等待`（预约等待只计一次、采购/审批并行；写入 assumptions） |
| 期限 | `deadline.max_days`；缺失时用 `end_date - start_date` 的天数；都没有 → 期限未定（条件） |
| 样本 | `effective = available × yield_factor`（缺省 1.0）；`effective ≥ required` → sufficient，否则 insufficient（阻断）；缺任一项 → unknown（条件） |

## 2. 参数可行域（交集）

`contracts.domains` 中同一参数的多条约束求交集：
- 下界 = 所有 `min` 的最大值；上界 = 所有 `max` 的最小值；
- `allowed` 列表之间取交集；再按上下界过滤；允许值按数值排序；
- `step` 取最大值；有 `min` 时按 `(v - min) / step` 是否为整数判定（不在网格上 → `off_step_grid` 阻断）；
- 交集为空（`min > max` 或允许值被过滤光）→ `domain_conflict`：**所有方案都不可行**，
  推荐为 `null`，搜索状态 `blocked_by_conflict`；必须报告冲突来源，不能偷偷放宽某一约束；
- 某个参数在方案里出现但没有任何域声明 → 条件 `parameter_domain_missing`（不假定可行）；
- 方案没给某个已声明参数的值 → 该参数不参与检查（在报告中提示）。

可行域输出 `feasible_domain.parameters[]`：`feasible_min`/`feasible_max`/`allowed_values`/
`step`/`status`(ok|conflict|unbounded)/`kind`/`constraint_sources`/`entries`。

## 3. 响应指标与预测

| 方式 | 触发条件 | 输出 |
|---|---|---|
| 输入给定预测 | 方案带 `response_predictions`（或 `predicted_response`/`expected_response`/`responses` 等） | `prediction_method="input-stated prediction"` |
| 显式响应模型 | `response_model`（线性：`intercept + Σ coef·param`；二次/交互：`terms`；按指标字典） | `response_model(...)`；缺参数在 notes 说明 |
| 历史最近邻 | 无模型但有 `historical_data` | `historical kNN (k<=3, inverse-distance)`；近邻 id/距离/响应与跨度作为不确定度 |
| 都没有 | — | `unavailable`；指标 `status=unverified`，排名只用可行性/成本/工期，并在 limitations 写明 |

每个指标的结果（`response_eval`）：
- `predicted`、`target`、`direction`、`met`（max: predicted ≥ target；min: predicted ≤ target）、
  `acceptable`（min_acceptable/max_acceptable 检查）、`margin`（predicted - target 或反向）、
  `score`（归一化到 [0,1.5]：max 用 `(pred-min_acceptable)/(target-min_acceptable)` 或
  `pred/target`；min 用 `(max_acceptable-pred)/(max_acceptable-target)` 或 `target/pred`）。

## 4. 方案判定（verdict）

- **阻断（infeasible）**：`domain_conflict`、`parameter_out_of_domain`（含 off-step）、
  `over_budget`、`over_time`、`insufficient_samples`、`resource_missing`、`step_cycle`、
  必需验证失败（`budget_leq`/`time_leq`/`samples_geq`/`param_in`/`response_*` 等）、
  高严重度风险既无 mitigation 也无 fallback。
- **条件（conditionally_feasible）**：`resource_external`/`resource_purchase`/
  `resource_status_unknown`、`approval_pending`/`approval_not_started`/`approval_lead_unknown`、
  `cost_unverified`/`time_unverified`/`samples_unverified`、`parameter_domain_missing`、
  `validation_not_evaluated`、高风险无 fallback、`missing_info` 等；以及 `resource_available`
  返回 `purchase/unknown` 的验证。
- **可行（feasible）**：无阻断且无条件。
- 判定优先级：任一阻断 → infeasible；否则任一条件 → conditionally_feasible；否则 feasible。

## 5. 排序与推荐

排序键（从高到低）：
1. verdict：`feasible`(0) > `conditionally_feasible`(1) > `infeasible`(2)；
2. 命中的响应目标数（越多越好；仅当存在目标）；
3. 平均响应得分（`response_score`，按指标权重加权；越高越好；仅在可预测时）；
4. 成本（越低越好；未知排后）；
5. 工期（越短越好；未知排后）；
6. 输入顺序（稳定排序）。

推荐 = 排序第一且 verdict ∈ {feasible, conditionally_feasible} 的方案；若没有 → 推荐 `null`，
`recommendation_status="no_feasible_plan"`，并给出每个方案的**修复建议**
（`repair_suggestions`：参数改到最近允许值/边界、削减成本/工期/补样本/换设备等）。
**不得**推荐 infeasible 方案，也不得把条件可行写成可行：`why_recommended` 与 conditions 必须写清。

## 6. 搜索策略设计

### 6.1 参数空间与候选池
- 每个 `status=ok` 的参数取值：`allowed_values` 直接用；有 `min/max` 且有 `step` → 网格值；
  无 step → 7 个分位值（含端点）；单边界 → 端点 + 向内 2 个点。
- 若笛卡尔积 ≤ 3000 → 全枚举（`grid_enumeration`）；否则用 Halton 低差异序列生成 ≤500 点
  （`halton_screening`）。所有可行候选方案自身的参数向量（在域内者）也加入池。

### 6.2 方法选择
| 条件 | 方法 |
|---|---|
| 有输入预测/响应模型/历史数据 | `model_assisted_sequential`：小初始设计 → 预测 → 利用+探索 |
| 无预测，且池 ≤ max(12, 3×max_points) | `staged_grid_screening` |
| 无预测，池更大 | `sequential_coordinate_search`：从 incumbent/中心/多样边界点开始，单参数步进 |
| 只能负担 1 点 | `single_confirmation_run`（先验证 incumbent/中心） |
| 域冲突 / 无可行点 / 预算不足 | `blocked_by_conflict` / `no_feasible_point` / `unfunded`，不出点 |

### 6.3 初始点选法（`initial_points`）
按顺序补足 `initial_points` 个数：
1. **incumbent**：推荐的可行/条件可行方案参数（若在域内）；
2. **best_predicted**：模型/历史代理预测得分最高的可行点（若有预测）；
3. **domain_centre**：各参数中位/中点组成的中心点；
4. **maximin_diversity**：与已选点最小距离最大的点（参数按可行域跨度归一化）。

### 6.4 预算
- `max_points`：`search_budget.max_points` → 否则 `floor(budget.limit / cost_per_run)` → 否则 6（记 assumption）；
- `initial_points`：输入值 → 默认 `max(2, min(4, max_points))`；
- `rounds`：`search_budget.max_rounds` → 默认 2；`points_per_round`：输入值 → 默认
  `(max_points - initial) // (rounds - 1)`；
- 计划点数 = 初始 + 每轮 × (轮数 - 1)，并**不超过** `max_points`；若超预算或超时，
  自动缩减点数并在 `budget_reduced`/`time_reduced` 记录；
- `total_cost = planned_points × cost_per_point`；`cost_per_point` 来自 `contracts.cost_per_run`
  （缺省用首个方案 `cost/runs`），并在 `cost_per_point_source` 写明；
- `within_budget = total_cost ≤ budget.limit`；时间同理（`time_per_point_days` 可选）。

### 6.5 后续轮次（`rounds[].rule`）
- 有预测：观察本轮实测 → 用模型/历史代理重算剩余可行点 → 取预测最高点（利用）+ 1 个最大
  最小距离探索点；若所有目标已满足 → 停止；
- 无预测：围绕当前最优点做单参数坐标搜索，向改善方向移动到相邻允许值/步长；
  连续 2 轮改善低于阈值 → 停止。

### 6.6 停止判据（至少 2 条，通常 4–6 条）
- 所有必需响应指标达到目标（且可接受波动满足）；
- 达到计划点数 / `max_points`；
- 预算耗尽（`total_cost ≥ limit`）；
- 时间预算耗尽；
- 达到最大轮数；
- 连续 2 轮改善低于 `min_improvement`（默认 5% 相对或 0.5 绝对）；
- 安全/约束/设备故障 → 立即停止并走 fallback。

### 6.7 回退（必须写）
- 无可行解：停止、报告阻断与最小修复；经 PI 批准才放宽某个约束（绝不静默丢安全/材料/设备限值）；
- 约束冲突：同上报冲突来源（`constraint_sources`），请求具体放宽；
- 数据缺失：启动前确认，不填假设数；
- 设备报错：换同能力的备用设备，否则暂停升级设备管理员；
- 指标矛盾：按预注册的主指标/权重裁决，重复测量后再定；
- 权限/伦理未批：不启动，记录所需审批与周期。

## 7. 成本–时间权衡（review 必填）

`cost_time_tradeoff.rules` 至少包含：
1. 可行性优先（feasible > conditionally_feasible > infeasible），绝不推荐不可行方案；
2. 可行方案间：先看是否满足响应目标 → 预测响应得分 → 成本 → 工期；
3. 绝不为响应性能牺牲安全/材料/设备/伦理限值；
4. 预算受限时缩减搜索点数（不是降低单点质控），至少保留 1 个确认点；
5. 目标在预算内达不到时，报告缺口并请 PI 批准放宽目标/预算，而不是静默放宽约束。

`chosen_tradeoff` 写清所选方案的 rank、命中目标数、成本、工期。
