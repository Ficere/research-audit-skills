# 实验方案可行性评估报告

- **case_id**: `SELF-FEAS-01`
- **运行状态 (status)**: `ok`
- **生成时间 (UTC)**: 2026-12-17T11:40:59Z
- **研究目标**: Assess whether a 48-participant saliva cortisol study can start and finish within budget and deadline.
- **材料**: protocol.txt（5 块）；case.json 顶层键: ['budget', 'candidate_plans', 'case_id', 'deadline', 'objective', 'parameter_domains', 'price_contracts', 'required_validation', 'resource_contracts', 'sources']

## 1. 结论摘要

Three versions were compared against the budget/deadline contracts and protocol domains. v1 violates protocol parameters and has a sample shortfall; v3 cannot reach 48 participants. v2 is conditionally feasible: it fits budget and the 42-day deadline only if IRB approval (pending, ~20 days) and the external plate reader booking (4 days) are secured before the start date.

- **推荐方案**: `P2`（有条件可行）
- **方案对比**（重算结果 + 审查判定）:
| 方案 | 版本 | 判定 | 预算(实际/上限) | 工期(实际/上限) | 样本(可用/需求) | 主要阻断 |
|---|---|---|---|---|---|---|
| P1 | v1 | 不可行 | 10880 / 30000 CNY | 29 / 42 d | 48 / 60 | sample shortfall 12.0 participants; parameter centrifuge_rpm=18000.0 outside domain 1000.0..15000.0 |
| P2 | v2 | 有条件可行 | 5584 / 30000 CNY | 42 / 42 d | 48 / 48 | — |
| P3 | v3 | 不可行 | 5520 / 30000 CNY | 35 / 42 d | 40 / 48 | sample shortfall 8.0 participants; required validation V3 (samples_geq) failed |

## 2. 七类约束覆盖与结论

| 约束类别 | 状态 | 关联问题 | 摘要 |
|---|---|---|---|
| 假设与变量 (`assumptions_variables`) | covered | — | Hypothesis, independent/dependent/controlled variables and decision criteria are defined for v2. |
| 对照组 (`controls`) | covered | — | Normal-sleep 8 h control group present and matched on age/sex. |
| 设备与材料 (`equipment_materials`) | gap | F5, F6 | Centrifuge available; plate reader is external with 4-day booking; ELISA kit has 7-day lead. |
| 时间与成本 (`time_cost`) | gap | F4 | v2 total 42 days equals the 42-day deadline; approval (20 d) is on the critical path; total cost 5584 CNY within 30000. |
| 参数范围 (`parameter_ranges`) | gap | F1 | v1 parameters exceed protocol domains; v2/v3 are inside all domains. |
| 风险与异常处置 (`risk_exceptions`) | gap | F2 | v1 high risk R1 has no fallback; v2 risks have trigger/fallback/escalation. |
| 伦理与安全 (`ethics_safety`) | gap | F3 | Human samples and personal data require IRB approval + consent; v2 approval is pending (20 days), v1 status not mentioned. |

> 状态 `gap` = 存在问题/条件未满足；`unknown` = 无法从材料判断（不是“满足”）；`not_applicable` = 本方案不涉及。

## 3. 逐条问题、依据与计算

| ID | 方案 | 严重度 | 类别 | 类型 | 问题 |
|---|---|---|---|---|---|
| F1 | P1 | 严重（阻断） | 参数范围 | 错误/违反约束 | v1 parameters violate protocol domains (rpm 18000, 37 C, 45 min) |
| F2 | P1 | 重要 | 风险与异常 | 错误/违反约束 | v1 high-severity sample-volume risk has no fallback or trigger |
| F3 | P1 | 重要 | 伦理与安全 | 证据不足/未说明 | v1 does not state ethics approval status for human samples |
| F4 | P2 | 重要 | 时间 | 证据不足/未说明 | v2 fits the 42-day deadline only if pending IRB approval takes <= 20 days from the start date |
| F5 | P2 | 重要 | 设备 | 证据不足/未说明 | External plate reader is required for 4 booking days and is not yet reserved |
| F6 | P2 | 轻微 | 材料 | 证据不足/未说明 | ELISA kit lead time (7 days) must be ordered before the assay starts |
| F7 | P3 | 严重（阻断） | 样本 | 错误/违反约束 | v3 has 40 available participants but needs 48 |
| F8 | GLOBAL | 轻微 | 缺失信息 | 待复核 | IRB submission date and plate-reader booking calendar are not in the materials |

### F1 [严重（阻断）] [参数范围/错误/违反约束] v1 parameters violate protocol domains (rpm 18000, 37 C, 45 min)（方案 `P1`）

- **来源定位**: `case.json#candidate_plans[0].parameters`
- **材料原文**:
  > Centrifuge speed must not exceed 15,000 rpm for saliva tubes; incubation temperature must stay between 20 and 30 degrees C, and incubation time must be one of 15, 30 or 60 minutes.
- **计算**: `parameter must lie in finite domain: rpm <= 15000; temp 20..30; time in {15,30,60}`；输入 `{"centrifuge_rpm": 18000, "incubation_temp_C": 37, "incubation_time_min": 45}` → 结果 `18000`；限值 `15000` rpm；判定 `fail`
- **判断依据**: The protocol excerpt caps centrifuge speed at 15,000 rpm, temperature at 20-30 C and lists incubation time {15,30,60}; v1 uses 18,000 rpm, 37 C and 45 min, so the assay cannot be run as written.
- **修改/处置建议**: Adopt the v2 parameters (12,000 rpm, 25 C, 30 min) or justify and document a protocol amendment before running the assay.

### F2 [重要] [风险与异常/错误/违反约束] v1 high-severity sample-volume risk has no fallback or trigger（方案 `P1`）

- **来源定位**: `case.json#candidate_plans[0].risks[0]`
- **判断依据**: R1 is rated high severity (insufficient sample volume) but lists only a mitigation and no trigger or fallback, so the team has no executable response if volume is low.
- **修改/处置建议**: Copy the v2 R2 handling into v1: add trigger 'volume below 0.5 mL' and fallback 'exclude sample and recruit a reserve participant', with a named escalation owner.

### F3 [重要] [伦理与安全/证据不足/未说明] v1 does not state ethics approval status for human samples（方案 `P1`）

- **来源定位**: `case.json#candidate_plans[0].ethics`
- **材料原文**:
  > IRB approval is required before any participant is enrolled, and written informed consent must be obtained from every participant.
- **判断依据**: Protocol requires IRB approval and written informed consent before enrolment; v1's ethics block omits approval status, and 'not written' cannot be treated as approved.
- **修改/处置建议**: State the IRB submission/approval date and consent form version in v1, and do not enrol participants until approval is granted.

### F4 [重要] [时间/证据不足/未说明] v2 fits the 42-day deadline only if pending IRB approval takes <= 20 days from the start date（方案 `P2`）

- **来源定位**: `case.json#candidate_plans[1].ethics`
- **材料原文**:
  > IRB approval is required before any participant is enrolled, and written informed consent must be obtained from every participant.
- **计算**: `steps_critical_path_days + max(material_lead_days, approval_lead_days) + booking_wait_days`；输入 `{"steps_days": 18, "material_lead_days": 7, "approval_lead_days": 20, "booking_wait_days": 4}` → 结果 `42`；限值 `42` days；判定 `pass`
- **判断依据**: v2 steps total 18 days (10+5+3); the pending IRB approval adds a 20-day lead on the critical path, the ELISA kit lead is 7 days, and the external plate reader adds 4 booking days: 18 + 20 + 4 = 42 days, exactly the 42-day window 2027-01-04..2027-02-15. Any approval delay breaks the deadline.
- **修改/处置建议**: Confirm the IRB submission date and expected approval date; if approval will exceed 20 days, move the start date or request expedited review, and record the new end date in the deadline contract.

### F5 [重要] [设备/证据不足/未说明] External plate reader is required for 4 booking days and is not yet reserved（方案 `P2`）

- **来源定位**: `case.json#resource_contracts.resources[1]`
- **判断依据**: The contract lists EQ-READER as external with a 4-day booking wait; the plan's schedule budget includes this wait but no reservation is documented, so the 42-day completion depends on unconfirmed capacity.
- **修改/处置建议**: Pre-book the external plate reader for the 5-day ELISA window immediately after saliva collection and attach written confirmation; if unavailable, use the internal reader (v2 R1 fallback).

### F6 [轻微] [材料/证据不足/未说明] ELISA kit lead time (7 days) must be ordered before the assay starts（方案 `P2`）

- **来源定位**: `case.json#price_contracts[0]`
- **判断依据**: The price contract gives a 7-day lead time for the cortisol ELISA kit; the timeline includes it, but the procurement trigger date is not written into the plan.
- **修改/处置建议**: Place the ELISA kit order on 2026-12-28 or earlier (7 days before the planned assay start) and record the order number and expected delivery date in the plan.

### F7 [严重（阻断）] [样本/错误/违反约束] v3 has 40 available participants but needs 48（方案 `P3`）

- **来源定位**: `case.json#candidate_plans[2].samples`
- **计算**: `usable_samples = available x yield_factor`；输入 `{"available": 40, "yield_factor": 1}` → 结果 `40`；限值 `48` participants；判定 `fail`
- **判断依据**: v3 assumes 48 participants but only 40 are available in the materials; the shortfall is 8 participants and no recruitment plan is specified.
- **修改/处置建议**: Recruit 8 additional participants or reduce the target to 40 with a new sample-size justification; do not start v3 until the recruitment source is confirmed.

### F8 [轻微] [缺失信息/待复核] IRB submission date and plate-reader booking calendar are not in the materials（方案 `GLOBAL`）

- **来源定位**: `case.json#candidate_plans[1].ethics`
- **判断依据**: The materials state that approval is pending (~20 days) but give no submission date and no plate-reader calendar, so the conditional timeline cannot be verified to the day.
- **修改/处置建议**: Obtain the IRB submission receipt/expected date and the external plate-reader booking calendar from the study coordinator, then re-run calc_checks.py.

## 4. 推荐方案 / 可执行实验方案

- **假设**: Six-hour sleep restriction for one week increases morning salivary cortisol AUC compared with an 8-hour sleep control in healthy adults.
- **变量**: 自变量 ['sleep condition (6 h vs 8 h)']；因变量 ['salivary cortisol AUC (07:00 and 22:00)']；控制变量 ['age', 'sex', 'sampling time', 'assay batch']
- **对照**: Normal-sleep 8-hour group, matched on age and sex, sampled at the same times
- **版本依据**: v2 (P2) with v2 parameters; retain v1/v3 as rejected alternatives.
- **步骤**:
  - `S1` IRB approval and participant enrolment；时长 0 d；来源 `protocol.txt`
  - `S2` Collect saliva on day 7 of each condition；时长 10 d；设备 EQ-CENT
  - `S3` Run cortisol ELISA；时长 5 d；依赖 ['S2']；设备 EQ-READER
  - `S4` Statistical analysis；时长 3 d；依赖 ['S3']
- **参数**: {"centrifuge_rpm": 12000, "incubation_temp_C": 25, "sample_volume_uL": 100, "incubation_time_min": 30}
- **资源**:
  - EQ-CENT (available, 1-day wait)
  - EQ-READER (external, 4-day booking wait)
  - Cortisol ELISA kit x1 (5200 CNY, 7-day lead)
  - Salivette tube x48 (8 CNY each, 3-day lead)
  - -80C freezer (available)
- **判读标准**:
  - Primary: difference in salivary cortisol AUC between 6-h and 8-h conditions, linear mixed model, one-sided alpha 0.05
  - Feasibility gate: budget <= 30000 CNY; total duration <= 42 days; >= 48 participants; all parameters inside protocol domains

## 5. 风险与异常处置

| ID | 方案 | 风险 | 严重度 | 触发条件 | 缓解措施 | 降级/替代 | 升级/负责人 |
|---|---|---|---|---|---|---|---|
| R1 | P2 | External plate reader booking delay | medium | Booking wait exceeds 4 days | Pre-book the reader 4 days after sample collection ends | Use the internal reader | PI |
| R2 | P2 | Low saliva volume | high | Volume below 0.5 mL | Collect 1.5 mL per timepoint | Exclude the sample and recruit a reserve participant | Study coordinator |
| R3 | P2 | IRB approval delayed beyond 20 days | high | Approval not granted by 2027-01-04 | Submit IRB early and track weekly | Shift the start date and re-baseline the deadline contract | PI / department research office |

## 6. 待确认项（不得当作已满足）

| ID | 确认项 | 原因 | 责任方 | 依据 |
|---|---|---|---|---|
| Q1 | IRB approval status, submission date and expected approval date | Human saliva samples and personal data require IRB approval + written informed consent before enrolment; v2 approval is pending with ~20-day lead. | PI / IRB office | case.json#candidate_plans[1].ethics |
| Q2 | External plate reader availability for the 5-day ELISA window | Equipment contract lists EQ-READER as external with a 4-day booking wait. | Core facility manager | case.json#resource_contracts.resources[1] |
| Q3 | ELISA kit delivery date for 1 kit (96 wells) | Price contract gives 7-day lead time; the assay needs the kit before the 5-day run. | Procurement office | case.json#price_contracts[0] |

## 7. 缺失信息与限制

**方案/材料缺失信息**：
- IRB submission date not provided
- external plate-reader booking calendar not provided

**本轮审查的限制**：
- Equipment daily capacity beyond one booking window is not stated; assumed one run per booked window.
- Sample-size justification for 48 participants is not in the provided materials.

## 8. 方法与可复核记录

- 流程：`discover_input` → `extract_docs`（材料块 + JSON 事实表）→ 人工/Agent 整理 `analysis.json` （方案版本、资源/价格/排期契约、参数域、必需验证）→ `calc_checks`（确定性算术）→ `validate_review`（逐条校验来源定位、算术一致性、七类覆盖）→ `assemble_outputs`。
- 计算公式：费用 = Σ(数量×单价)；工期 = 步骤关键路径 + max(材料货期, 审批周期) + 设备预约等待；样本可用量 = 可得样本 × 得率；参数按 finite domain 判定；每项重算写在 `calculations.json`。
- 审查结论基于重算结果；与重算不一致的判定需在 `plan_verdicts[].override_reason` 说明。
- 校验：{'findings': 8, 'risks': 3, 'confirmations': 3, 'plan_verdicts': 3}，错误 0，警告 0。
- 中间产物在 `/app/work`：`materials.txt`、`case.pretty.json`、`case_tables.txt`、`facts.json`、`analysis.json`、`calculations.json`、`feasibility_review.json`、`review.validated.json`、`validation_report.json`、`checklist.json`、`run_notes.json`。

