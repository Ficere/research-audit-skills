# 实验方案比较与选择报告 — SELF-CMP-01

生成时间：2026-12-19T07:58:58+08:00  
推荐方案：**P2**（状态：selected，置信度：medium）

## 1. 研究问题与目标

Which analytical strategy can quantify the candidate serum biomarker in 80 stored samples with acceptable sensitivity, within a 12000 CNY budget and a 30-day window?

Select one of three candidate plans (P1 ELISA kits, P2 automated analyzer, P3 LC-MS/MS) for measuring the serum biomarker, balancing analytical sensitivity, hands-on time and cost per sample under budget/deadline/parameter/equipment/ethics constraints.

## 2. 比较口径（评价指标与权重）

| 指标 | 方向 | 单位 | 权重 | 归一化权重 | 来源 |
|---|---|---|---|---|---|
| analytical sensitivity (% spike recovery) (`M1`) | max | % | 0.35 | 0.35 | materials/preliminary_data.md#b0002 |
| hands-on time (h) (`M2`) | min | h | 0.4 | 0.4 | case.json#candidate_plans |
| cost per sample (CNY) (`M3`) | min | CNY | 0.25 | 0.25 | case.json#candidate_plans |

权重来源：**input**

## 3. 候选方案横向对比

| 方案 | 版本 | 总成本 | 预算 | 总工期(天) | 期限 | 风险分 | 高风险无兜底 | 得分 | 排名 | 判定 |
|---|---|---:|---|---:|---|---:|---|---:|---|---|---|
| P1 | v1 | 10400.0 | PASS | 20.0 | PASS | 6 | R1 | 0.5 | 2 | conditionally_feasible |
| P2 | v2 | 6600.0 | PASS | 23.0 | PASS | 7 | — | 0.65 | 1 | conditionally_feasible |
| P3 | v3 | 10400.0 | PASS | 32.0 | FAIL | 4 | — | 0.35 | — | infeasible |

### 3.1 硬约束与条件（逐方案）

**P1**（conditionally_feasible）
- 条件/待确认：high_risk_without_fallback: R1 has mitigation but no fallback

**P2**（conditionally_feasible）
- 条件/待确认：equipment_external: E2 requires external/purchase lead time 4 d；ethics_pending: approval needed, lead time 12 d

**P3**（infeasible）
- 阻断：parameter_out_of_domain: incubation_temp_C=60 outside [20.0, 40.0]；deadline_exceeded: total 32 d > limit 30 d
- 条件/待确认：equipment_wait: E3 booking wait 2 d

### 3.2 九字段比较矩阵

**目标与可检验问题** (`objective`)

- **P1**：Quantify the serum biomarker in 80 stored samples with a two-lot in-house ELISA on the existing plate reader.
- **P2**：Quantify the serum biomarker in 80 stored samples on the shared automated analyzer, minimizing hands-on time and cost per sample.
- **P3**：Quantify the serum biomarker by LC-MS/MS with stable-isotope internal standards for maximum sensitivity.

**假设** (`hypothesis`)

- **P1**：A two-lot ELISA workflow reaches at least 90% spike recovery in 80 stored serum samples.
- **P2**：The analyzer reaches at least 85% spike recovery with hands-on time below 8 h.
- **P3**：LC-MS/MS reaches at least 94% spike recovery with a 9-day instrument workflow.

**变量** (`variables`)

- **P1**：Analyte concentration (independent); kit lot and operator (controlled).
- **P2**：Analyte concentration (independent); analyzer booking day and operator (controlled).
- **P3**：Analyte concentration (independent); internal standard concentration and LC gradient (controlled).

**对照** (`controls`)

- **P1**：Spiked matrix blank, two kit lots, standard curve on every plate.
- **P2**：Vendor calibrators, two QC levels per run, blank carried through the workflow.
- **P3**：Stable-isotope internal standard, matrix-matched calibration, blank and carry-over check.

**步骤与判读标准** (`steps_readout`)

- **P1**：Thaw/aliquot, plate, incubate 37 C 2 h, wash/develop, read A450, 4PL fit; readout spike recovery and inter-plate CV <= 15%.
- **P2**：Aliquot, load samples/calibrators, run reagent protocol, review QC/recoveries; readout spike recovery and QC bias (accept 85-115%).
- **P3**：Digest/clean-up, add internal standard, run LC-MS/MS, integrate transitions; readout spike recovery and internal-standard CV <= 10%.

**参数与范围** (`parameters`)

- **P1**：incubation_temp_C=37 (domain 20-40), sample_volume_uL=50 (10-200), dilution_factor=2 (allowed 2/5/10); V1 and V2 pass.
- **P2**：incubation_temp_C=30 (20-40), sample_volume_uL=100 (10-200), dilution_factor=5 (allowed 2/5/10); V1 and V2 pass.
- **P3**：incubation_temp_C=60 is outside domain [20, 40] -> blocker; sample_volume_uL=50 and dilution_factor=2 pass V1/V2.

**资源、时间与成本** (`resources_time_cost`)

- **P1**：Cost 10400 CNY (10400 <= 12000); total 20 d = 6 d critical path + 14 d kit lead + 0 wait + 0 ethics; 20 <= 30 d. Plate reader E1 available.
- **P2**：Cost 6600 CNY (<= 12000); total 23 d = 4 d critical path + 3 d reagent lead + 4 d analyzer wait + 12 d IRB lead; 23 <= 30 d. Analyzer E2 is external with 4 d wait; IRB pending 12 d.
- **P3**：Cost 10400 CNY (<= 12000) but total 32 d = 9 d critical path + 21 d standard lead + 2 d LC-MS wait > 30 d -> blocker; LC-MS system E3 available.

**风险与异常** (`risks_exceptions`)

- **P1**：R1 medium-likelihood/high-impact kit-lot drift has mitigation but no fallback -> condition; P1 is conditionally feasible.
- **P2**：R2 high impact has full mitigation/fallback (manual ELISA on E1)/escalation; R3 low. P2 is conditionally feasible pending IRB and analyzer booking.
- **P3**：R4 medium/medium has mitigation and fallback; however P3 is infeasible because of two hard blockers (parameter domain, deadline).

**证据与来源** (`evidence`)

- **P1**：Pilot: 92% spike recovery at 50 uL (preliminary_data.md b0002); plan source case.json#candidate_plans[0].
- **P2**：Pilot: 88% recovery and 6 h hands-on time (preliminary_data.md b0003); plan source case.json#candidate_plans[1].
- **P3**：Pilot: 95% recovery but 21 d to source standards (preliminary_data.md b0004); plan source case.json#candidate_plans[2].

### 3.3 成本与时间核算

- **P1**：成本 10400.0 CNY（来源：line_items；明细：ELISA kit (two lots) 2.0 x 5000.0; 96-well plates 5.0 x 80.0）；物料最长货期 14 d，设备等待 0 d，伦理周期 0 d，关键路径 6.0 d → 总工期 20.0 d（上限 30.0 d，差值 10.0）。公式：critical_path(steps_timing) + max(material lead_days) + max(required equipment wait_days) + ethics lead_days if approval pending。
- **P2**：成本 6600.0 CNY（来源：line_items；明细：analyzer reagent kit 4.0 x 1200.0; analyzer consumables 2.0 x 300.0; core facility service (2 runs) 2.0 x 600.0）；物料最长货期 3 d，设备等待 4 d，伦理周期 12 d，关键路径 4.0 d → 总工期 23.0 d（上限 30.0 d，差值 7.0）。公式：critical_path(steps_timing) + max(material lead_days) + max(required equipment wait_days) + ethics lead_days if approval pending。
- **P3**：成本 10400.0 CNY（来源：line_items；明细：stable-isotope standards 1.0 x 8000.0; LC columns 2.0 x 1200.0）；物料最长货期 21 d，设备等待 2 d，伦理周期 0 d，关键路径 9.0 d → 总工期 32.0 d（上限 30.0 d，差值 -2.0）。公式：critical_path(steps_timing) + max(material lead_days) + max(required equipment wait_days) + ethics lead_days if approval pending。

## 4. 选择结论与理由

- 推荐：**P2**；状态：**selected**；置信度：**medium**
- 理由：P2 is the only plan that combines the lowest hands-on time (6 h) and lowest cost per sample (60 CNY) with a total cost of 6600 CNY and a 23-day timeline inside the 12000 CNY and 30-day limits, and it is the top-ranked weighted score (0.65 vs 0.50 for P1). It is conditionally feasible: close the IRB approval (12 d lead already counted) and the external analyzer booking (4 d wait already counted). P1 is feasible only with a similar condition and scores lower; P3 is blocked by an out-of-domain parameter and a 32-day timeline.
- 未选其他方案的原因：
  - **P1**：Conditionally feasible but lower weighted score (0.50 vs 0.65); dominated on hands-on time (18 h vs 6 h) and cost per sample (80 vs 60 CNY), and its high risk R1 lacks a fallback.
  - **P3**：Blocked by parameter_out_of_domain (incubation_temp_C=60 outside [20, 40]) and deadline_exceeded (32 d > 30 d); no feasible execution path without changing the protocol or contracts.
- 必须满足的限制（binding constraints）：deadline_exceeded, parameter_out_of_domain
- 推荐方案的前置条件：
  - equipment_external: E2 requires external/purchase lead time 4 d
  - ethics_pending: approval needed, lead time 12 d
- 接近平手时的决胜规则：not needed: score gap 0.15 > 0.02 near-tie tolerance
- 敏感性说明：Under equal weights or any single-weight scenario except weight_x2:M1, P2 stays first. If the analytical sensitivity weight M1 is doubled (scenario weight_x2:M1, M1 0.50/M2 0.25/M3 0.25), P1 overtakes P2 (0.536 vs 0.500). The recommendation therefore depends on the current weighting; lowering M1's relative weight or raising M2/M3 keeps P2.

## 5. 敏感性分析（替换/权重变化时是否换选）

| 场景 | 排名第一 | 是否改变推荐 |
|---|---|---|
| equal_weights | P2 | no |
| weight_x2:M1 | P1 | YES |
| weight_x0.5:M1 | P2 | no |
| weight_x2:M2 | P2 | no |
| weight_x0.5:M2 | P2 | no |
| weight_x2:M3 | P2 | no |
| weight_x0.5:M3 | P2 | no |

单指标最优：M1=P3, M2=P2, M3=P2

- P1 vs P2：metrics cross: neither plan dominates on these metrics（P1 更优：['M1']；P2 更优：['M2', 'M3']）

## 6. 风险与异常处置

| 方案 | 风险 | 描述 | 可能性 | 影响 | 触发条件 | 缓解 | 兜底 | 升级 |
|---|---|---|---|---|---|---|---|---|
| P2 | R2 | Analyzer downtime on the booked day | medium | high | Scheduled maintenance or analyzer fault on the booked day | book two analyzer slots and run daily QC | manual ELISA on the plate reader (E1) | lab manager and PI |
| P2 | R3 | Repeated freeze-thaw of serum aliquots | low | low | More than one freeze-thaw cycle for an aliquot | aliquot once before storage | exclude affected aliquots | study coordinator |
| P1 | R1 | ELISA kit lot drift between the two lots | medium | high | QC drift above 15% CV between plates | run two kit lots and a shared standard curve | switch to the analyzer plan P2 if the deadline allows | lab manager |
| P3 | R4 | Ion suppression in matrix | medium | medium | Internal-standard CV above 10% | matrix-matched calibration | re-extract with cleanup | core facility lead |

## 7. 确认项（安全、伦理、设备、采购、专家）

| 项目 | 原因 | 由谁确认 | 来源 |
|---|---|---|---|
| IRB approval for stored serum samples (P2) | case.json ethics status is pending; the 12-day lead is counted in the timeline but approval is not yet granted | PI / IRB office | case.json#candidate_plans[1].ethics |
| External booking of the shared automated analyzer (E2) | status external with a 4-day wait; book two slots in writing | lab manager / core facility scheduler | case.json#resources.E2 |
| Reagent lead time of 3 days | line-item lead_days=3 from the organizer prospective price contract; confirm with procurement | procurement | case.json#candidate_plans[1].line_items[0] |

## 8. 依据（逐字引文与来源定位）

| 方案 | 来源定位 | 引文 |
|---|---|---|
| P1 | materials/preliminary_data.md#b0002 | In the 12-sample pilot the ELISA workflow recovered 92% of spiked analyte at 50 uL. |
| P2 | materials/preliminary_data.md#b0003 | The automated analyzer recovered 88% of spiked analyte with 6 h of hands-on time in the pilot. |
| P3 | materials/preliminary_data.md#b0004 | LC-MS/MS achieved 95% recovery but required 21 days to source the internal standards. |

## 9. 未知、局限与假设

- 未知：Organizer resource/price/booking contracts are prospective planning inputs, not confirmed lab availability, real vendor quotes or safety approvals.
- 未知：IRB approval timing is taken from the supplied 12-day lead, not measured.
- 局限：Synthetic self-check demo; not an official case and not a real lab decision.
- 局限：Only the supplied 30-day/12000 CNY window is evaluated; other deadlines or budgets would change the ranking and are covered only through the weight sensitivity analysis.
- 局限：Analytical performance (M1) comes from the supplied preliminary data; no new experiments were run.
- 局限：No actual ethics, safety or vendor confirmation is represented as granted.
- 假设：Critical path = longest dependency chain in steps_timing; total days = critical path + max material lead time + max required equipment wait + ethics lead time while approval is pending.
- 假设：Cost totals are sum(qty x unit_price) from the organizer prospective price contract; no overhead or labour rate is added because none was supplied.
- 假设：Metrics (M1-M3) are the organizer-provided evaluation criteria and weights; weights are not re-tuned.

## 10. 复现与文件

- `comparison_matrix.json`
- `selection.json`
- `plan.json`
- `risks.json`
- `confirmations.json`
- `calculations.json`
- `evidence.json`
- `validation.json`
- `result.json`

重算：`python3 scripts/calc_compare.py --work /app/work && python3 scripts/validate_review.py --work /app/work && python3 scripts/assemble_outputs.py --input /input --work /app/work --output /app/output`
