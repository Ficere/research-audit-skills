# `analysis.json` 字段与映射步骤

`analysis.json` 是 Agent 读完输入后写的**事实模型**：只做抄录/结构映射，不做估计。
`calc_compare.py` 从它重算所有数字。模板见 `templates/analysis.template.json`。

## 1. 顶层

| 字段 | 说明 |
|---|---|
| `case_id` | 来自输入 |
| `research_question` / `objective` | 研究问题与比较目标（来自 case.json/task.md） |
| `evaluation_metrics[]` | 评价指标：`id`、`name`、`direction`(max/min)、`unit`、`weight`、`source_ref`、`note`；输入没给指标/权重时可为空数组或权重留空（引擎等权） |
| `candidate_plans[]` | 每个方案版本一条（见下） |
| `budget` | `{amount, currency}` 或 `{limit, currency}` |
| `deadline` | `{max_days}` 或 `{start_date, end_date}`（ISO 日期） |
| `resources` | 设备契约：`{设备id: {status, wait_days, label}}`；`status` ∈ available / external / purchase / missing / not_specified |
| `parameter_domains` | 有限域：`{参数: {min,max}}` 或 `{参数: {allowed:[...]}}` |
| `required_validation[]` | 必需验证：`{id, type, parameter|metric|field, min/max|allowed/values|value|expected, source_ref}`；`type` ∈ range / allowed / equals / present |
| `risk_gate` | `{high_without_fallback_blocks: true|false}`；风险分级 high/medium/low |
| `currency` | 可选，缺省用 budget.currency |
| `assumptions[]` | 明确假设（权重等权、工期公式、未给人力成本等） |

## 2. `candidate_plans[]` 每条

| 字段 | 说明 |
|---|---|
| `plan_id` / `version` / `name` | 方案 id、版本、名称 |
| `fields` | 九字段的源内容：`objective`、`hypothesis`、`variables`、`controls`、`steps`、`readout`、`parameters`、`resources`、`risks`、`evidence`（`steps` 是文字步骤；时间在 `steps_timing`） |
| `metrics` | `{指标id: 数值}`（从输入抄；缺失就不写） |
| `line_items[]` | `{item, qty, unit_price, lead_days}`（成本=Σ qty×unit_price；物料最长货期=max lead_days） |
| `cost` | 只有当输入直接给总成本而没有明细时用；两者都有时用 `line_items` 并核对合计 |
| `steps_timing[]` | `{id, days, depends_on:[...]}`；关键路径由依赖关系求最长链；没有时可用 `time_days` |
| `time_days` | 没有 `steps_timing` 时的总时长（不含货期/等待/审批） |
| `equipment[]` | `{id, required}`（id 指向 `resources` 契约；也可直接内联 `status`/`wait_days`） |
| `ethics` | `{required, status, lead_days}`；`status` ∈ approved / pending / not_started / rejected / not_required / not_mentioned / not_specified |
| `source_ref` | 方案在输入中的定位（如 `case.json#candidate_plans[0]`） |

## 3. 计算规则（与 `calc_compare.py` 一致）

**成本**：`total = Σ(qty × unit_price)`（`line_items` 存在时）；否则取 `cost`。缺单位/数量 → 条件 `cost_incomplete`。
**预算**：`total > budget.amount` → 阻断 `budget_exceeded`；成本缺 → 条件 `cost_unknown`；预算缺 → 记录但不阻断。

**关键路径**：对 `steps_timing` 的 DAG 取最长依赖链时长；循环依赖报错。
**总工期** = 关键路径 + 物料最长货期（`max lead_days`）+ 必需设备最大等待（`wait_days`）+ 待批伦理周期（`status` ∈ pending/not_started/submitted/in_review 时的 `lead_days`）。
**期限**：`total_days > deadline.max_days`（或起止日差）→ 阻断 `deadline_exceeded`；时间缺 → 条件 `time_unknown`；期限缺 → 记录。

**设备**（每个 `required:true` 的 `equipment` 查 `resources[id]`）：
- `missing` → 阻断 `equipment_missing`
- `external`/`purchase` → 条件 `equipment_external` + 等待计入工期
- `available` 且 `wait_days>0` → 条件 `equipment_wait` + 等待计入工期
- 缺契约/`not_specified` → 条件 `equipment_status_unknown` + 记 unknown

**伦理**：`required` 为真且 `approved/exempt/not_required/waived` → 通过；pending/not_started/submitted/in_review → 条件 `ethics_pending` + `lead_days` 计入工期；rejected → 阻断；未写/未知 → 条件 `ethics_not_specified`/`ethics_status_unknown`。
**注意**：`required` 为 false/空且 `status=not_required` 才算不适用；完全没写伦理字段不能默认不需要。

**参数域**：对 `parameter_domains` 中出现的每个 `parameters` 键：数值区间 `[min,max]` 或 `allowed` 列表；越界 → 阻断 `parameter_out_of_domain`。参数不在任何域里只记录（`ok=null`）。

**必需验证**：逐条求值 `range`/`allowed`/`equals`/`present`：
- 通过 → `pass`；不通过 → 阻断 `validation_failed`
- 目标值缺失 → `not_evaluable` + 条件 `validation_not_evaluable`
- 不支持的类型 → `not_evaluated` + 条件 `validation_not_evaluated`（必须人工/Agent 按材料求值并写进 review，不得默认通过）

**风险**：`risk_score = Σ likelihood×impact`（high=3, medium=2, low=1）。`high` 影响且缓解与兜底都缺 → 阻断 `high_risk_without_fallback`（`risk_gate.high_without_fallback_blocks=true` 时）；有缓解但无兜底 → 条件；高影响缺触发/缓解 → 条件；中影响无缓解且无兜底 → 条件。
**判定**：有阻断 → `infeasible`；否则有条件 → `conditionally_feasible`；否则 `feasible`。

## 4. 从任意输入映射的步骤

1. 读 `case.tables.txt` / `case.pretty.json` / `materials.txt` / `task.md`，列出每个方案版本及其全部字段；
2. 把目标、假设、变量、对照、步骤、判读标准、参数、资源、风险、证据逐项抄进 `candidate_plans[].fields`（每项标来源）；
3. 把预算/期限/设备状态与等待/价格与货期/参数域/必需验证抄进顶层契约字段；
4. 把指标定义（名称、方向、单位、权重）抄进 `evaluation_metrics`，方案指标值抄进 `metrics`；
5. 任何输入没给的值留空并写进 `assumptions`/`run_notes.json`；不要编造；
6. 运行 `calc_compare.py`，把报的条件/阻断回材料核对；如抄错就修 `analysis.json` 再跑。

## 5. 输入形态举例

- `candidate_plans` 可能叫 `plans`/`options`/`alternatives`；每个方案可能把参数放在 `parameters` 或 `fields.parameters`、把步骤放在 `steps`（带 `days`/`depends_on`）或 `procedure`；
- 价格契约可能是 `price_contracts: {kit: {unit_price, lead_days}}`，需要按方案 `line_items` 的 item id 查表后再写入 `analysis.json` 的 `line_items`（把单价/货期合并进每条）；
- 设备契约可能是 `resources` 或 `equipment_contract`/`booking_contract`，单位是"天"；不得把等待天数省略；
- 期限可能用起止日期，`deadline` 保留起止日或换算好 `max_days`（写明假设）。
