# `design_input.json` 字段与映射

`design_calc.py` 只按本结构重算。隐藏案例的 `case.json` schema 不固定：先看 `case_facts.txt` /
`draft_design_input.json`，把候选方案、契约、参数域、必需验证**映射到下面的标准字段**，每个数字保留
`source_ref`（`case.json#路径`、`bNNNN`、`文件#定位`）。

## 顶层

```json
{
  "case_id": "SELF-DESIGN-01",
  "objective": "<研究目标原文或忠实转述，>=10 字>",
  "research_question": "<可检验问题（可先写草稿，最终在 design_review 定稿）>",
  "sources": [{"id": "S1", "title": "...", "path": "protocol.txt", "source_ref": "case.json#sources[0]"}],
  "candidates": [ /* 见下 */ ],
  "contracts": {
    "currency": "CNY",
    "overhead_rate": 0.05,
    "budget": {"limit": 60000, "currency": "CNY", "overhead_rate": 0.05, "source_ref": "case.json#budget"},
    "deadline": {"start_date": "2027-01-04", "end_date": "2027-04-03", "max_days": null, "source_ref": "case.json#deadline"},
    "resources": [
      {"equipment_id": "EQ-CHAMBER", "name": "climate chamber", "status": "available", "booking_wait_days": 2, "lead_time_days": 0, "source_ref": "case.json#resources[0]"}
    ],
    "ethics": {"required": true, "status": "pending", "approval_days": 10, "source_ref": "case.json#ethics"}
  },
  "parameter_domains": [
    {"parameter": "salt_mM", "allowed": [0, 100, 200], "source_ref": "case.json#parameter_domains[1]"},
    {"parameter": "light_hours", "min": 12, "max": 16, "source_ref": "case.json#parameter_domains[3]"}
  ],
  "required_validation": [
    {"rule_id": "V1", "kind": "budget_le", "text": "total cost must stay within budget", "source_ref": "case.json#required_validation[0]"},
    {"rule_id": "V4", "kind": "power_ge", "target": 0.8, "text": "80% power", "source_ref": "case.json#required_validation[3]"}
  ],
  "design_requirements": {
    "effect_size": {"type": "two_group_mean", "delta": 0.45, "sd": 0.5, "groups": 2},
    "alpha": 0.05, "power": 0.8, "dropout_rate": 0.1, "min_controls": 2
  },
  "assumptions": ["..."],
  "missing_info": ["..."]
}
```

## `contracts`

| 字段 | 说明 |
|---|---|
| `budget.limit` / `currency` / `overhead_rate` | 预算上限、币种、管理费率（0.05 或 5 均可，>1 按百分数处理） |
| `deadline.start_date` / `end_date` / `max_days` | 起止日期（`YYYY-MM-DD`）或直接给允许天数；有日期时允许天数 = 起止相差天数 + 1 |
| `resources[].equipment_id` / `status` / `booking_wait_days` / `lead_time_days` | 设备/场地状态：`available`、`external`、`purchase`、`missing`、`not_specified`；等待/货期天数（无则 0） |
| `ethics.required` / `status` / `approval_days` | 状态：`approved`、`pending`、`not_started`、`not_mentioned`、`rejected` 等；审批周期 |

## `candidates[]`

| 字段 | 说明 |
|---|---|
| `plan_id` / `label` / `source_ref` | 版本标识（如 v1/v2/v3）、名称、来源 |
| `factors` | `[{name, levels:[...]}]`；条件数 = 各因子水平数之积（未给 `conditions` 时） |
| `conditions` | 显式条件数（覆盖 factors 推导） |
| `replicates_per_group` / `blocks` | 每组重复数、区组/批次（默认 1 **仅用于 blocks**，重复数缺失则样本需求无法推导 → 条件） |
| `parameters` | 对象（或 `[{name,value}]`）：该方案的全部有限域参数值，用于参数域校验与必需验证 |
| `sample_availability` | `{available: N, unit: "..."}` 或数字；样本/反应单位可得量 |
| `line_items` | `[{item, qty, unit_price, lead_time_days, equipment_id}]`；qty 或单价缺失 → `incomplete_items`（不默认 1/0） |
| `steps` | `[{name, duration_days, wait_days, depends_on:[step name], equipment_id}]`；关键路径 = 依赖链上最长路径 |
| `control_groups` | `[{name, role, n, separate: true|false}]`；role ∈ negative/vehicle/untreated/baseline/sham/positive/reference/blinded/control；`separate=true` 表示不在析因条件内、需额外样本 |
| `variables` | `{randomization, blinding}`（用于规则的 `randomization_present`/`blinding_present`） |
| `risks` | `[{risk, severity: high|medium|low, fallback, ...}]`；高严重度无 fallback → 阻断 |
| `ethics` | 方案级伦理/安全状态（可选，缺省用 `contracts.ethics`） |

样本需求公式：`条件数 × replicates_per_group × blocks + Σ(separate=true 的对照 n)`；若给 `samples_required`
则以它为上限/替代（再加 separate 对照）。

## `parameter_domains[]`

`parameter` 与候选 `parameters` 的键做大小写不敏感匹配。`allowed`（列表）优先，否则 `min`/`max`。
域必须来自输入（协议/设备手册/约束契约）；输入未给域的参数不臆造。

## `required_validation[]` 支持的 `kind`

见 `reference/calculation_rules.md`。未知 `kind` 不做猜测：计算器标 `manual`，评审必须在
`design_review.custom_validation[]` 给出 `rule_id/pass/actual/note/source_ref`。

## 映射检查表（从 `case.json` 到标准字段）

- [ ] 候选列表找到了吗？（`candidate_plans`/`candidates`/`plans`/按版本分组的 dict 或 list）每个候选都有 `plan_id`
      与 `source_ref`；`factors`/`replicates`/`conditions` 能推出样本量，或用 `samples_required`；
- [ ] 价格是 qty×unit_price（带货期）还是只给总价（用 `total_cost`）？是否含 overhead？币种一致？
- [ ] 期限是日期还是天数？起止日期含首尾吗（工具按含首尾 +1 天）？
- [ ] 设备状态/预约等待/货期抄全；方案步骤里用到的设备有对应 resource 条目；
- [ ] 参数域与候选参数一一对应，未给值的参数会在 `C_PARAM_MISSING` 提示；
- [ ] 必需验证规则的类型是否都是计算器支持的 kind？未知的要准备 `custom_validation`；
- [ ] 效应量/α/功效/脱落率/最少对照数来自哪里？没有就在 `limitations` 写明未算功效；
- [ ] 输入中没有的信息写进 `assumptions` 或 `missing_info`，不填默认值。
