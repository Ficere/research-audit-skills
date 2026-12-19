# `design_review.json` 字段与判定规则

## 顶层

```json
{
  "case_id": "SELF-DESIGN-01",
  "objective": "<研究目标，>=10 字>",
  "testable_question": "<可检验问题，>=10 字，含比较对象/条件/指标>",
  "hypothesis": {
    "statement": "<H1：可证否的方向性陈述>",
    "null": "<零假设>",
    "alternative": "<备择假设>",
    "falsification": "<什么结果会证否 H1（阈值/区间/方向）>"
  },
  "variables": {
    "independent": [{"name": "inoculation", "levels": ["control", "inoculated"], "unit": "", "source_ref": "case.json#..."}],
    "dependent": [{"name": "shoot_dry_biomass", "metric": "dry biomass per plant (g), day 21"}],
    "controlled": [{"name": "genotype", "how": "single cultivar"}],
    "randomization": "<方案；不适用写 'not applicable: <理由>'>",
    "blinding": "<方案；不适用写 'not applicable: <理由>'>",
    "blocking": "<可选>"
  },
  "controls": [
    {"name": "blank substrate", "role": "negative", "n_per_group": 12, "description": "<>=8 字，测什么>"}
  ],
  "recommended_plan": "v2",
  "plan_verdicts": [
    {"plan_id": "v1", "verdict": "infeasible", "blocking_reasons": ["..."]},
    {"plan_id": "v2", "verdict": "conditionally_feasible", "conditions": ["..."]},
    {"plan_id": "v3", "verdict": "infeasible", "blocking_reasons": ["..."]}
  ],
  "justification": {
    "why": "<>=20 字：为什么推荐它而不是其它候选，引用重算数字>",
    "tradeoffs": ["<取舍>"],
    "comparison_matrix": [
      {"criterion": "cost (CNY)", "v1": "11361", "v2": "23394", "v3": "96306"}
    ]
  },
  "steps": [
    {"n": 1, "name": "...", "action": "<>=8 字，可执行>", "parameters": "...", "duration_days": 5}
  ],
  "decision_criteria": [
    {"metric": "...", "threshold": "...", "timepoint": "...", "action_if_met": "...", "action_if_not_met": "..."}
  ],
  "risks": [
    {"plan_id": "v2", "risk": "...", "severity": "high|medium|low", "trigger": "...", "mitigation": "...",
     "fallback": "...", "escalation": "...", "source_ref": "case.json#..."}
  ],
  "safety": {
    "hazards": ["..."], "safety_measures": ["..."], "requires_training": ["..."], "expert_confirmation": ["..."]
  },
  "confirmations": [
    {"item": "...", "why": "...", "who": "...", "status": "needed|pending|obtained|not_applicable",
     "condition_code": "C_ETHICS", "source_ref": "case.json#ethics"}
  ],
  "custom_validation": [
    {"rule_id": "V10", "pass": true, "actual": "...", "note": "...", "source_ref": "b0001"}
  ],
  "missing_info": ["..."],
  "limitations": ["..."],
  "run_notes": {"partial": false, "reason": ""}
}
```

## 规则（`validate_design.py`）

| 区域 | 规则 |
|---|---|
| 判定一致性 | `plan_verdicts` 每个候选一条；`verdict` 必须等于 `calculations.json` 的重算值。不同 → 必须写 `override_reason`（≥10 字）+ `evidence_refs`；否则 `E_VERDICT_CONFLICT` |
| infeasible | 必须有 `blocking_reasons`（非空、≥6 字）；建议逐条提及重算 blocker（`B_BUDGET/B_TIMELINE/B_SAMPLES/B_PARAM/B_VALIDATION/B_CONTROLS/B_EQUIPMENT/B_ETHICS/B_RISK`） |
| conditionally_feasible | 必须有 `conditions`（非空）；推荐方案的条件还必须被 `confirmations[]` 覆盖（见下） |
| 推荐 | `recommended_plan` 是候选 id；重算判定不能是 infeasible（`E_RECOMMEND_INFEASIBLE`）；`plan_verdicts` 中该方案也不能是 infeasible（除非 override） |
| 确认项覆盖 | 推荐方案每个 `C_*` 条件都要在 `confirmations[]` 的 item/why/who/condition_code 里出现对应关键词（伦理/设备/预算/工期/样本/参数/对照/采购等）；推荐方案条件 `C_ETHICS`/`C_EQUIPMENT_*` 等缺项 → `E_CONFIRM_MISSING` |
| 伦理 | 若推荐方案伦理 required → `confirmations[]` 必须有 ethics/IRB/IACUC/伦理/审批 条目（`E_CONFIRM_ETHICS`） |
| 设备 | 推荐方案使用外部/采购/未知/不在契约的设备 → 必须有 equipment/设备/预约/booking/外协/采购 条目（`E_CONFIRM_EQUIPMENT`） |
| 假设 | `statement`/`null`/`alternative`/`falsification` 都要 ≥6 字 |
| 变量 | `independent` ≥1 项且各 ≥2 水平（列表/`n_levels`/描述）；`dependent` ≥1 项含 name+metric；`controlled` ≥1；`randomization`/`blinding` 非空（不适用写理由） |
| 对照 | `controls[]` ≥2 条、角色来自 `negative/vehicle/untreated/baseline/sham/positive/reference/blinded/control`、角色至少 2 种、且含阴性/空白/基线类；无阳性/参比类给出警告需说明 |
| 比较 | `justification.why` ≥20 字、`tradeoffs` 非空、`comparison_matrix` ≥2 行且每行覆盖所有候选 id |
| 步骤 | `steps` ≥3 条，每条 name + action（≥8 字） |
| 判读 | `decision_criteria` ≥1 条：metric、threshold、action_if_met（或 action）、action_if_not_met 都要有 |
| 风险 | `risks` ≥2 条；每条 plan_id 有效、risk/trigger/mitigation/fallback 非空、severity ∈ high/medium/low；推荐方案至少 1 条风险；推荐方案 high 风险必须有 fallback；high 建议有 escalation（警告） |
| 安全 | `safety` 必需，四个列表都要存在；`hazards` 非空 → `safety_measures` 与 `expert_confirmation` 必须非空 |
| 自定义验证 | 计算器 `manual` 的规则，推荐方案必须有 `custom_validation` 条目（pass/actual/note）；计算器已算的规则若在 custom 中出现且 pass 矛盾 → `E_CUSTOM_CONFLICT`；custom pass=false 对推荐方案 → `E_CUSTOM_FAIL` |
| 引用 | 所有 `source_ref`/`evidence_ref`/`evidence_refs` 必须可解析（`case.json#路径`、`bNNNN`、`bNNNN#逐字引文`、`文件#定位`） |
| 诚实 | `missing_info`、`limitations` 非空列表；`run_notes.partial=true` 会降级状态 |

## 条件代码（`calculations.json` 产生）

| 代码 | 含义 | 需要确认什么 |
|---|---|---|
| `C_ETHICS` | 伦理/生物安全待批或未提及 | 审批机构、提交材料、复核周期、批准前能否开工 |
| `C_EQUIPMENT_EXTERNAL` | 外协/采购设备 | 预约/采购周期、押金、备用设备 |
| `C_EQUIPMENT_UNKNOWN` | 设备状态未指定或不在契约 | 可用性/排期/是否需采购 |
| `C_BUDGET_UNKNOWN` | 未给预算上限 | 预算额度 |
| `C_DEADLINE_UNKNOWN` / `C_TIMELINE_UNKNOWN` | 未给期限或步骤缺失 | 截止日期/排期 |
| `C_SAMPLES_UNKNOWN` | 样本可得量或需求无法确定 | 样本来源、可得量 |
| `C_PARAM_MISSING` | 有参数域但方案未设该参数 | 参数值依据 |
| `C_COST_INCOMPLETE` / `C_COST_UNKNOWN` | 条目缺 qty/单价或无报价 | 报价与数量 |
| `C_CONTROLS` | 未写对照组 | 对照设置 |
| `C_MISSING_INFO` | 输入缺失信息 | 待确认清单 |

## 推荐方案 conditionally_feasible 的写法示例

```json
"plan_verdicts": [{"plan_id": "v2", "verdict": "conditionally_feasible",
  "conditions": ["biosafety approval pending (10 d) before inoculation",
                 "external spectrophotometer booking (5 d wait) must be reserved"]}],
"confirmations": [
  {"item": "Biosafety / ethics approval", "why": "...", "who": "biosafety committee", "status": "pending", "condition_code": "C_ETHICS"},
  {"item": "Spectrophotometer booking", "why": "...", "who": "facility manager", "status": "needed", "condition_code": "C_EQUIPMENT_EXTERNAL"}
]
```
