# `work/analysis.json` — 把输入整理成可重算的事实模型

`calc_checks.py` 只认这一份结构。它**不会**替你从输入猜价格/货期/日期；必须由你从
`case.json`、协议、设备清单、采购记录、SOP、审批表单中逐项抄入，并在 `source_ref` 标出
来源路径（`case.json#...` 或 `文件#块号`）。拿不准的字段留空/省略，并在 `missing_info` 说明。

```json
{
  "case_id": "…",
  "objective": "研究目标（一句话）",
  "currency": "CNY",
  "plans": [
    {
      "plan_id": "P1", "version": "v1", "label": "候选方案 v1", "source_ref": "case.json#candidate_plans[0]",
      "parameters": {"centrifuge_rpm": 18000, "incubation_temp_C": 37},
      "line_items": [
        {"item": "Cortisol ELISA kit", "qty": 2, "unit_price": 5200, "currency": "CNY",
         "lead_time_days": 7, "category": "material", "equipment_id": "", "source_ref": "case.json#price_contracts[0]"}
      ],
      "steps": [
        {"id": "S1", "name": "Collect saliva", "duration_days": 10, "runs": 1, "waiting_days": 0,
         "depends_on": [], "equipment_id": "EQ-CENT", "source_ref": "case.json#candidate_plans[0].steps[0]"}
      ],
      "samples": {"required": 60, "available": 48, "unit": "participants", "yield_factor": 1.0,
                  "source_ref": "case.json#candidate_plans[0].samples"},
      "control_groups": [{"id": "C1", "name": "Normal sleep", "present": true, "matches": "age/sex", "source_ref": ""}],
      "variables": {"independent": ["…"], "dependent": ["…"], "controlled": ["…"]},
      "decision_criteria": ["…"],
      "risks": [
        {"id": "R1", "risk": "…", "severity": "high", "likelihood": "medium",
         "mitigation": "…", "trigger": "…", "fallback": "…", "escalation": "PI", "source_ref": ""}
      ],
      "ethics": {"humans": true, "human_samples": true, "animals": false,
                 "hazardous_reagents": [], "personal_data": true,
                 "approval_status": "pending", "approval_lead_days": 20, "source_ref": "…"},
      "missing_info": ["…"]
    }
  ],
  "contracts": {
    "budget": {"limit": 30000, "currency": "CNY", "source_ref": "case.json#budget"},
    "deadline": {"start_date": "2027-01-04", "end_date": "2027-02-15", "max_days": 42, "source_ref": "case.json#deadline"},
    "resources": [
      {"equipment_id": "EQ-CENT", "name": "Centrifuge", "status": "available",
       "booking_wait_days": 1, "purchase_lead_days": 0, "max_runs": 0, "source_ref": "case.json#resource_contracts.resources[0]"}
    ],
    "domains": [
      {"parameter": "centrifuge_rpm", "min": 1000, "max": 15000, "source_ref": "case.json#parameter_domains[0]"},
      {"parameter": "incubation_time_min", "allowed": [15, 30, 60], "source_ref": "case.json#parameter_domains[1]"}
    ],
    "required_validation": [
      {"id": "V1", "type": "budget_leq", "limit": 30000, "source_ref": "case.json#required_validation[0]"},
      {"id": "V2", "type": "time_leq", "limit": 42, "source_ref": "case.json#required_validation[1]"},
      {"id": "V3", "type": "samples_geq", "limit": 48, "source_ref": "case.json#required_validation[2]"},
      {"id": "V4", "type": "param_in", "parameter": "centrifuge_rpm", "source_ref": "case.json#required_validation[3]"},
      {"id": "V5", "type": "resource_available", "equipment_id": "EQ-CENT", "source_ref": "case.json#required_validation[4]"}
    ]
  },
  "assumptions": ["设备预约等待只计一次、置于排期开始前；采购与审批可并行"],
  "missing_info": []
}
```

## 字段约定

- `plans[]`：**每个候选版本一条**（如 3 个版本 → 3 条）；`plan_id` 用输入里的 id，`version` 用 v1/v2/v3。
- `line_items[]`：费用/货期来源。`unit_price` 缺失 → 费用无法判定（记 `missing_info`），不要填 0 假装满足。
  `equipment_id` 非空表示该清单项也占用设备（会与 `resources` 对照）。
- `steps[]`：`duration_days` × `runs` + `waiting_days`；`depends_on` 构成 DAG（脚本按关键路径求和）。
- `samples`：`available` 为可得样本数，`yield_factor`（默认 1.0）为可用率；可用量 = available × yield_factor。
- `ethics.approval_status`：`approved` / `pending` / `not_started` / `not_mentioned`；`approval_lead_days` 来自审批周期契约。
- `contracts.resources[].status`：`available` / `external` / `purchase` / `missing` / `not_specified`。
- `contracts.domains[]`：同时收录协议参数域和设备能力上限（如转速、温度、体积、孔数）。
  参数名要与 `plans[].parameters` 完全一致，否则报 missing。
- `contracts.required_validation[]` 支持：`budget_leq`、`time_leq`、`samples_geq`、`param_in`、
  `resource_available`、`count_geq`、`risk_mitigation_required`；其他类型会标 `not_evaluated`，
  需要你手工核算并把结果写进 finding 的 `calculation`（附公式）。

## 计算口径（`calc_checks.py`）

| 量 | 公式 |
|---|---|
| 费用 | Σ `qty × unit_price`（所有有价格的 `line_items`）；与 `contracts.budget.limit` 比较 |
| 材料货期 | `max(line_items[].lead_time_days)` |
| 步骤工期 | 依赖 DAG 的关键路径（步长 = `duration_days × runs + waiting_days`）；环会报警 |
| 设备等待 | 步骤/清单用到的设备在 `resources` 中的 `booking_wait_days` 最大值（`available`/`external` 才计） |
| 审批周期 | 涉及人体/动物等且 `approval_status != approved` 时取 `ethics.approval_lead_days` |
| 总工期 | 步骤工期 + `max(材料货期, 审批周期)` + 设备等待；与 `deadline.max_days` 或起止日期差比较 |
| 样本 | 可用 = `available × yield_factor`；与 `required` 比较 |
| 参数 | 每个 `parameters[k]` 对照同名 domain（`min/max` 或 `allowed`） |

## 如何从任意输入填写（不假设固定 schema）

1. 先跑 `extract_docs.py` 得到 `case.pretty.json`、`case_tables.txt`、`materials.txt`、
   `materials.json`（JSON 叶子表 + 文档块表）。
2. 找候选方案：`candidate_plans` / `plans` / `versions` / `proposals` 等列表；每个 dict 一条。
3. 找契约：预算、截止日期/工期、设备/仪器清单与状态、价格/货期、预约等待、参数域、
   必需验证规则、样本来源/数量、伦理审批状态/周期。
4. 把输入字段名映射到上面的标准字段（缺的留空，在 `missing_info` 记录）。
5. 跑 `calc_checks.py`，核对输出数字与输入一致；如某方案数字异常，回到原始材料核对。
6. 记下所有假设到 `assumptions`（如并行采购/审批、等待只计一次）。

**禁止**：修改价格/货期/上限来让方案“通过”；把未写明的状态当作 available/approved；
不记录来源路径。
