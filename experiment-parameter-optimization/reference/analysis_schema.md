# `work/analysis.json` — 把输入整理成可重算的事实模型

`calc_param.py` 只认这份结构。它**不会**替你编价格、货期、日期、参数上限、响应值或目标；
必须从 `case.json`、协议、设备/材料清单、采购记录、SOP、历史数据中逐项抄入，并在
`source_ref` 标出来源（`case.json#路径` 或 `材料文件#bNNNN`）。拿不准的留空/省略，并写入
`missing_info`，不要填 0 或“默认值”。

`seed_analysis.py` 会把 **已知常见字段名** 自动映射成 `analysis.draft.json`（**草稿**）；
你必须对照原始输入核对：补上未识别的字段、删掉误映射的条目、把缺失写清楚，然后复制为
`work/analysis.json`。若时间紧，也可直接用草稿跑 `calc_param.py`（脚本优先读
`analysis.json`，否则读 `analysis.draft.json`），但要在 `limitations` 里如实说明。

## 结构

```json
{
  "case_id": "CASE-01",
  "title": "…",
  "objective": "研究目标（一句话：优化什么响应、在什么约束下）",
  "currency": "CNY",
  "plans": [
    {
      "plan_id": "P1", "version": "v1", "label": "候选参数集 v1",
      "source_ref": "case.json#candidate_plans[0]",
      "parameters": {"temperature_C": 37, "catalyst_mg": 2.0, "time_min": 45},
      "response_predictions": {"yield_pct": 72.0},
      "line_items": [
        {"item": "substrate", "qty": 2, "unit_price": 1200, "currency": "CNY",
         "lead_time_days": 4, "category": "material", "equipment_id": "",
         "source_ref": "case.json#candidate_plans[0].line_items[0]"}
      ],
      "steps": [
        {"id": "S1", "name": "charge and heat", "duration_days": 10, "runs": 1,
         "waiting_days": 0, "depends_on": [], "equipment_id": "EQ-REACTOR",
         "source_ref": "case.json#candidate_plans[0].steps[0]"}
      ],
      "samples": {"required": 24, "available": 30, "unit": "vials", "yield_factor": 1.0,
                  "source_ref": "case.json#candidate_plans[0].samples"},
      "control_groups": [{"id": "C1", "name": "blank", "present": true, "source_ref": ""}],
      "variables": {"independent": ["temperature_C"], "dependent": ["yield_pct"], "controlled": ["catalyst lot"]},
      "decision_criteria": ["yield_pct ≥ 80", "cost ≤ 6000"],
      "hypothesis": "提高温度与催化剂用量可提高 yield_pct，但受材料耐温与预算约束",
      "risks": [
        {"id": "R1", "risk": "exotherm at high temperature", "severity": "high",
         "likelihood": "medium", "trigger": "temperature > 35 C",
         "mitigation": "temperature probe + cooling bath", "fallback": "stop heating and quench",
         "escalation": "PI", "source_ref": "case.json#candidate_plans[0].risks[0]"}
      ],
      "ethics": {"humans": false, "hazardous_reagents": ["Pd catalyst"],
                 "approval_status": "approved", "approval_lead_days": 0, "source_ref": ""},
      "missing_info": []
    }
  ],
  "contracts": {
    "budget": {"limit": 6000, "currency": "CNY", "source_ref": "case.json#budget"},
    "deadline": {"start_date": "2027-03-01", "end_date": "2027-03-31", "max_days": 30,
                 "source_ref": "case.json#deadline"},
    "resources": [
      {"equipment_id": "EQ-REACTOR", "name": "jacketed reactor", "status": "available",
       "booking_wait_days": 2, "purchase_lead_days": 0, "max_runs": 20,
       "source_ref": "case.json#resource_contracts.resources[0]"}
    ],
    "domains": [
      {"parameter": "temperature_C", "min": 20, "max": 35, "unit": "°C", "kind": "protocol",
       "source_ref": "case.json#parameter_domains[0]"},
      {"parameter": "temperature_C", "max": 30, "kind": "material_heat_limit",
       "source_ref": "case.json#material_limits[0]"},
      {"parameter": "catalyst_mg", "min": 0.5, "max": 2.0, "step": 0.5, "unit": "mg",
       "source_ref": "case.json#parameter_domains[1]"},
      {"parameter": "time_min", "allowed": [15, 30, 45, 60], "unit": "min",
       "source_ref": "case.json#parameter_domains[2]"}
    ],
    "inferred_device_limits": [
      {"parameter": "temperature_C", "max": 35, "kind": "device_limit",
       "inferred_from": "EQ-REACTOR.max_temp_C", "source_ref": "case.json#resource_contracts.resources[0]",
       "note": "seeded by suffix match; verify against the manual"}
    ],
    "required_validation": [
      {"id": "V1", "type": "budget_leq", "limit": 6000, "source_ref": "case.json#required_validation[0]"},
      {"id": "V2", "type": "time_leq", "limit": 30, "source_ref": "case.json#required_validation[1]"},
      {"id": "V3", "type": "samples_geq", "limit": 24, "source_ref": "case.json#required_validation[2]"},
      {"id": "V4", "type": "param_in", "parameter": "temperature_C", "source_ref": "case.json#required_validation[3]"},
      {"id": "V5", "type": "response_geq", "metric": "yield_pct", "limit": 80, "source_ref": "case.json#required_validation[4]"},
      {"id": "V6", "type": "resource_available", "equipment_id": "EQ-HPLC", "source_ref": "case.json#required_validation[5]"}
    ],
    "response_metrics": [
      {"name": "yield_pct", "unit": "%", "direction": "max", "target": 80, "min_acceptable": 65,
       "max_acceptable": null, "measurement": "HPLC peak area ratio vs internal standard",
       "acceptable_variation": "±3% relative", "weight": 1, "source_ref": "case.json#response_metrics[0]"}
    ],
    "price_contracts": [
      {"item": "substrate", "unit_price": 1200, "currency": "CNY", "lead_time_days": 4,
       "source_ref": "case.json#price_contracts[0]"}
    ],
    "cost_per_run": {"amount": 500, "currency": "CNY", "includes": "reactor + consumables + HPLC",
                     "source_ref": "case.json#cost_per_run"},
    "time_per_point_days": null,
    "search_budget": {"max_points": 6, "max_rounds": 3, "initial_points": 3,
                      "points_per_round": 2, "min_improvement": 2.0, "max_time_days": 30,
                      "source_ref": "case.json#search_budget"}
  },
  "response_model": {"type": "linear", "metric": "yield_pct", "intercept": 20,
                     "coefficients": {"temperature_C": 1.2, "catalyst_mg": 12, "time_min": 0.4},
                     "source_ref": "case.json#response_model"},
  "historical_data": [
    {"id": "H1", "parameters": {"temperature_C": 22, "catalyst_mg": 0.5, "time_min": 15},
     "responses": {"yield_pct": 49.0}, "source_ref": "case.json#historical_data[0]"}
  ],
  "design": {
    "hypothesis": "", "variables": {}, "control_groups": [],
    "decision_criteria": [], "steps": [], "ethics": {}, "samples": null
  },
  "sources": [{"id": "SRC-1", "title": "Protocol excerpt", "path": "materials/protocol.txt"}],
  "assumptions": ["设备预约等待只计一次，置于排程前；材料货期与审批周期取 max 而非相加"],
  "missing_info": []
}
```

## 字段约定

- `plans[]`：每个候选版本一条（几个版本就几条）；`plan_id` 用输入 id，`version` 用 v1/v2/v3。
- `parameters`：只放**可优化参数**（键要与 `contracts.domains[].parameter` 一致）。不要混入价格/时间等契约量。
- `response_predictions`：输入明确给出的预测/预期响应（每个指标一个数值）；没有就留空。
  也可在 `case.json` 顶层用 `response_model`（线性/二次/按指标）或 `historical_data`
  （最近邻 k≤3 反距离加权，离散度为不确定度）来得到预测。
- `line_items[]`：`qty × unit_price` 计入成本；`lead_time_days` 取 max；`equipment_id` 非空
  表示该项也占用设备。`unit_price` 缺失 → 成本不可判定（`cost_unverified`），不要填 0。
  若计划只给 `price_contracts` 单价 + `materials` 数量，`seed_analysis.py` 会按名称自动 join；
  join 不上就手工补。
- `steps[]`：`duration = duration_days × runs + waiting_days`；`depends_on` 构成 DAG，
  取关键路径；有环会报 `step_cycle`。
- `samples`：可用量 = `available × yield_factor`（缺省 1.0），与 `required` 比较。
- `contracts.resources[].status`：`available` / `external` / `purchase` / `missing` / `not_specified`。
  `available`/`external` 才计 `booking_wait_days`；`purchase` 计 `purchase_lead_days`；
  `external`/`purchase`/`not_specified` 都是**条件**，`missing` 是阻断。
- `contracts.domains[]`：同一个参数可以有多条（协议域、设备上限、材料耐温、安全阈值、
  约束表达式），`calc_param.py` 会求**交集**（下界取 max、上界取 min、允许值取交集、步长取 max）；
  交集为空 → `domain_conflict`（阻断所有方案，`推荐=无`）。`kind` 记录来源类别；
  `source_ref` 必填（可追溯到具体条款）。
- `inferred_device_limits[]`：`seed_analysis.py` 按“max_/min_ + 参数后缀”从资源字段推断的
  设备上限；属于**待核对**信息。核对后保留或删除；保留会在 confirmations 里出现一条确认项。
- `required_validation[]` 支持类型（`type` 不区分大小写）：
  - `budget_leq`/`cost_leq`（`limit`，缺省用 budget.limit）
  - `time_leq`/`duration_leq`（`limit`，缺省用 deadline.max_days 或日期差）
  - `samples_geq`（`limit`，缺省用 plan.samples.required）
  - `param_in`/`param_between`（`parameter`，按交集后的域判定）
  - `resource_available`（`equipment_id`；available/external=通过，missing=失败，purchase/unknown=条件）
  - `response_geq`/`response_leq`/`response_target`（`metric`、`limit`/`target`、`direction`）
  - `risk_mitigation_required`（每个风险有 mitigation；含 "fallback" 时还要求 fallback）
  - `no_conflict`/`consistent`
  - 其他类型 → 记 `not_evaluated`（条件），必须人工核算并写进 findings。
- `contracts.cost_per_run`：搜索每个候选点的成本；缺省时从首个有 `cost.total` 与 `runs`
  的方案推导（`cost / runs`），并在 `cost_per_point_source` 记录。都没有 → 为 `null`
  （搜索预算退化为默认 6 点并写明假设）。
- `contracts.search_budget`：`max_points`/`max_rounds`/`initial_points`/`points_per_round`/
  `min_improvement`/`max_time_days`。缺省时 `max_points = floor(budget.limit / cost_per_run)`
  或默认 6（写入 assumption）。
- `response_metrics[]`：`name`/`unit`/`direction`(max|min)/`target`/`min_acceptable`/
  `max_acceptable`/`measurement`/`acceptable_variation`/`weight`/`formula`。
  **测量方法**是输出必填项；输入没给的写“not specified in input (confirm …)”并列入
  confirmations，不能编造仪器/检测方法。
- `response_model` 形状：
  `{"type":"linear","metric":"yield_pct","intercept":..,"coefficients":{"参数": 系数}}`；
  二次项可给 `"terms":[{"param":..,"power":2,"coef":..}]` 或 `"quadratic_coefficients"`；
  也可 `{"metrics": {"yield_pct": {...}, "cost": {...}}}`。缺参数会在 notes 里报告。
- `historical_data[]`：`{parameters: {...}, responses: {...}}`；无模型时按最近邻 k≤3 反距离
  加权预测，不确定度=近邻响应跨度（min/max/spread 写入 `prediction_neighbors`）。
- `design.ethics` / `design.samples`：全局伦理/样本契约（方案未给时合并使用）。
- `assumptions` / `missing_info`：写清默认口径与缺失项；`limitations` 在 review 中写。

## 填写流程（不假设固定 schema）

1. 跑 `discover_input.py` → `extract_docs.py`，得到 `case_tables.txt`、`case.pretty.json`、
   `materials.txt`、`facts.json`。
2. 跑 `seed_analysis.py` 得到 `analysis.draft.json`；对照 `case_tables.txt` 与 `materials.txt`
   核对每条 seeded 值（特别是 `source_ref`、单位、量纲、数量）。
3. 补齐：候选方案（`candidate_plans`/`plans`/`versions`/`proposals`/`candidate_points`）、
   参数域（`parameter_domains` + 设备/材料/安全限值）、价格/货期、预约等待、预算、期限、
   样本、伦理、必需验证、响应指标与目标、可选响应模型/历史数据、搜索预算。
4. 复制为 `work/analysis.json`（或直接使用 draft），运行 `calc_param.py`，核对
   `calculations.json` 的每个数字与输入一致；异常回原文查。
5. 读 `param_review.draft.json`，按实际材料修订（`why_recommended`、`key_parameters` 的
   依据/灵敏度/权衡、`design`、`risks`、`findings`、`missing_info`、`limitations` 等），
   另存为 `work/param_review.json`。

**禁止**：修改价格/货期/上限来让方案“通过”；把未写明的状态当 available/approved；
把缺失的响应预测当成已测量值；编造仪器/检测方法/响应目标。
