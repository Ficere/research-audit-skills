# `work/feasibility_review.json` — 审查结论（入口）

写好后跑 `validate_review.py`，必须 `RESULT: PASS`，再跑 `assemble_outputs.py`。

```json
{
  "case_id": "…",
  "summary": "结论摘要（含推荐版本与理由、条件、关键阻断）",
  "recommended_plan": "P2",
  "plan_verdicts": [
    {"plan_id": "P1", "version": "v1", "verdict": "infeasible",
     "blocking_reasons": ["…"], "source_ref": "case.json#candidate_plans[0]"},
    {"plan_id": "P2", "version": "v2", "verdict": "conditionally_feasible",
     "conditions": ["审批需在开始日期前完成", "…"], "source_ref": "…"},
    {"plan_id": "P3", "version": "v3", "verdict": "infeasible",
     "blocking_reasons": ["…"], "source_ref": "…"}
  ],
  "seven_constraints": {
    "assumptions_variables": {"status": "covered", "summary": "…", "finding_ids": []},
    "controls": {"status": "covered", "summary": "…", "finding_ids": []},
    "equipment_materials": {"status": "gap", "summary": "…", "finding_ids": ["F5"]},
    "time_cost": {"status": "gap", "summary": "…", "finding_ids": ["F4"]},
    "parameter_ranges": {"status": "gap", "summary": "…", "finding_ids": ["F1"]},
    "risk_exceptions": {"status": "gap", "summary": "…", "finding_ids": ["F2"]},
    "ethics_safety": {"status": "gap", "summary": "…", "finding_ids": ["F3"]}
  },
  "findings": [
    {"id": "F1", "plan_id": "P1", "category": "parameters", "type": "error", "severity": "critical",
     "title": "…", "evidence": {"source_ref": "case.json#candidate_plans[0].parameters", "quote": "（可选，逐字）"},
     "calculation": {"formula": "…", "inputs": {}, "result": 18000, "limit": 15000, "unit": "rpm", "verdict": "fail"},
     "why": "…", "suggestion": "…"}
  ],
  "plan": {
    "hypothesis": "可检验假设",
    "variables": {"independent": ["…"], "dependent": ["…"], "controlled": ["…"]},
    "controls": ["…"],
    "steps": [{"id": "S1", "name": "…", "duration_days": 10, "depends_on": [], "equipment_id": "EQ-CENT",
               "parameters": {}, "source_ref": "…"}],
    "parameters": {"centrifuge_rpm": 12000},
    "resources": ["…"],
    "decision_criteria": ["…"],
    "version_basis": "v2（P2）…"
  },
  "risks": [{"id": "R1", "plan_id": "P2", "risk": "…", "severity": "high", "trigger": "…",
             "mitigation": "…", "fallback": "…", "escalation": "PI"}],
  "confirmations": [{"id": "Q1", "item": "…", "why": "…", "who": "PI / IRB office",
                     "source_ref": "case.json#…"}],
  "missing_info": ["…"],
  "limitations": ["…"]
}
```

## 约束

- `plan_verdicts`：覆盖 `analysis.json` 的**每一个**候选方案；`verdict` ∈
  `feasible | conditionally_feasible | infeasible | not_assessable`，必须与
  `calc_checks.py` 的重算一致（不一致需 `override_reason` 且有证据）。
- `recommended_plan`：必须是 `feasible` 或 `conditionally_feasible`；`conditionally_feasible`
  必须列 `conditions`（谁、何时、需要什么确认）。
- `seven_constraints`：七个键一个不能少；`status` ∈ `covered | gap | unknown | not_applicable`；
  `finding_ids` 必须指向存在的 finding。
- `findings[]`：`category` ∈ `budget|timeline|samples|equipment|materials|parameters|controls|variables|risk|ethics|missing_info|source_consistency|other`；
  `type` ∈ `error|insufficient_evidence|suggestion|unverifiable`；`severity` ∈ `critical|major|minor`；
  必须有 `evidence.source_ref`（可解析到输入 JSON 路径或 `文件#块号`）、`why`（≥20 字，说明依据）、
  `suggestion`（可执行：改什么参数/采购/预约/确认/重算/换版本）；`calculation` 中的 `result`
  必须与重算值（实际/限值/差值）一致；若给 `quote` 必须逐字存在于输入材料。
- `plan`：推荐/可执行方案，必须有 `hypothesis`、`variables.independent/dependent`、`controls`、
  `steps`、`parameters`、`decision_criteria`；建议写 `version_basis`。
- `risks[]`：每个有 `risk`、`trigger`、`mitigation`、`fallback`（高严重度必须全部非空）。
- `confirmations[]`：至少一条（伦理/安全/设备可用性/专家确认项），写 `item`、`why`、`who`、`source_ref`。
- `missing_info` / `limitations`：如实列出缺失与未验证项；不要把未写的信息当作满足。

## 与输出契约

`assemble_outputs.py` 生成 `feasibility_report.md`、`findings.json`、`plan.json`、
`risks.json`、`calculations.json`、`evidence.json`、`checklist.json`、`result.json`；
若 `case.json.output_contract` 指定了其他字段/文件名，会按契约写出并在 `result.json`
填对应字段。`result.json` 必须含 `case_id` 与全部契约字段。
