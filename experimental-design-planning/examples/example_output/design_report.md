# 实验方案设计报告：在盐浓度为 0/100/200 mM 时，与不接种相比，内生菌接种能否提高小麦地上部干重 0.45 g 以上？

- **case_id**：`SELF-DESIGN-01`　**状态**：`ok`　**生成**：2026-12-19T01:20:24Z
- **推荐方案**：`v2`（重算判定：**conditionally_feasible**）；候选 3 个；输入材料 1 个文档 / 2 块。
- 本报告数字全部来自 `design_input.json` 与 `calculations.json` 的确定性重算；方案未写明的约束记为缺失/条件，不默认满足。

## 摘要（结论先行）

- **为什么推荐 v2**：v2 is the only plan that meets the pre-specified power (>=0.80), sample (>=48), control (>=2) and domain rules within budget and deadline; it stays conditional only on biosafety approval and the external instrument booking.
- 取舍：v2 costs ~23.4k CNY and ~46 d versus v1's smaller footprint, because v1 cannot reach 80% power or 48 samples
- 取舍：v3 buys a field extension but exceeds budget, violates the light domain and leaves controls/randomization unspecified
- **有条件前置项**：`C_EQUIPMENT_EXTERNAL` equipment eq-reader is external: wait/procurement 5 d must be booked；`C_ETHICS` ethics approval required and status is pending: budget 10 d approval
- `v1`：infeasible（阻断 2，条件 2）
- `v2`：conditionally_feasible（阻断 0，条件 2）
- `v3`：infeasible（阻断 10，条件 1）

## 1. 研究目标与可检验问题

- **研究目标**：评估内生菌接种（2 水平）× 盐浓度（3 水平）对小麦幼苗地上部干重与叶绿素含量的影响，并在 90 天、60,000 CNY 约束内完成。
- **可检验问题**：在盐浓度为 0/100/200 mM 时，与不接种相比，内生菌接种能否提高小麦地上部干重 0.45 g 以上？

| 假设要素 | 内容 |
|---|---|
| H1（statement） | 接种内生菌在不加盐与盐胁迫条件下均能提高小麦地上部干重，且效应量至少为 0.45 g/株。 |
| 零假设（null） | 接种与不接种的地上部干重均值差为 0。 |
| 备择假设（alternative） | 接种组地上部干重均值高于未接种组 0.45 g/株以上。 |
| 可证否条件（falsification） | 若接种组相对未接种组的干重差 < 0.45 g 且 95% CI 跨 0，则假设被证否。 |

## 2. 变量、对照与设计结构

| 类别 | 变量 | 水平/指标/控制方式 | 单位 |
|---|---|---|---|
| 自变量 | inoculation | ["control", "inoculated"] |  |
| 自变量 | salt_mM | [0, 100, 200] | mM |
| 因变量 | shoot_dry_biomass | "shoot dry biomass per plant (g), day 21" |  |
| 因变量 | leaf_chlorophyll | "SPAD reading, day 21" |  |
| 控制变量 | genotype | "single cultivar (same seed lot)" |  |
| 控制变量 | light_hours | "14 h/day in climate chamber" |  |
| 控制变量 | chamber_temp_C | "22 °C" |  |

- **随机化**：stratified by block (bench position), randomized within block with a fixed seed
- **盲法**：assay assessor blind to treatment labels; pots coded
- **区组/批次**：3 blocks control greenhouse bench position

**对照组**：

| 名称 | 角色 | n/组 | 说明 |
|---|---|---|---|
| blank substrate (negative control) | negative | 12 | pots with substrate only, no seedlings: checks contamination |
| salt-free baseline | baseline | 8 | 0 mM NaCl with the same inoculation scheme: reference for salt effect |

## 3. 候选方案对比（确定性重算）

| 方案 | 判定 | 预算(总/限) | 工期(总/限) | 样本(需/可) | 功效 | 参数域 | 未过校验 | 阻断 | 条件 |
|---|---|---|---|---|---|---|---|---|---|
| v1 | infeasible | 11361/60000 | 43/90 | 42/48 | 0.34 | pass | V3,V4 | B_VALIDATION；B_VALIDATION | C_EQUIPMENT_EXTERNAL；C_ETHICS |
| v2 | conditionally_feasible | 23394/60000 | 46/90 | 156/200 | 0.88 | pass | - | - | C_EQUIPMENT_EXTERNAL；C_ETHICS |
| v3 | infeasible | 96306/60000 | 69/90 | 144/120 | 0.88 | fail | V1,V5,V8,V9 | B_BUDGET；B_ETHICS；B_SAMPLES；B_PARAM；B_CONTROLS；B_RISK；B_VALIDATION；B_VALIDATION；B_VALIDATION；B_VALIDATION | C_EQUIPMENT_EXTERNAL |

**对比矩阵（评审维度）**：

| 维度 | v1 | v2 | v3 |
|---|---|---|---|
| cost (CNY) | 11361 | 23394 | 96306 |
| total duration (d) | 43 | 46 | >90 |
| samples vs available | 42 vs 48 | 156 vs 200 | 144 vs 120 |
| power at planned n | 0.34 | 0.88 | 0.72 |

**逐方案判定与理由**：

- `v1` → **infeasible**；阻断：samples required 42 < 48 (V3 samples_ge fails)；planned n=6 per group gives ~0.34 power < 0.80 (V4 power_ge fails)
- `v2` → **conditionally_feasible**；条件：biosafety approval pending (10 d) must be obtained before inoculation；external spectrophotometer booking (5 d wait) must be reserved
- `v3` → **infeasible**；阻断：cost 87270 CNY exceeds 60000 limit (budget)；light_hours=18 outside domain [12,16]；biosafety approval not started；120 samples available < 144 required；only 1 control group < 2 required；randomization not specified (V9)

## 4. 推荐方案与执行步骤

| # | 步骤 | 操作 | 参数/条件 | 时长/依赖 |
|---|---|---|---|---|
| 1 | Prepare and autoclave substrate | autoclave substrate, fill 240 pots in 3 bench blocks and label codes | EQ-AUTOCLAVE; substrate bags 30 | 5 |
| 2 | Sow and raise seedlings | sow uniform wheat seeds, thin to one seedling per pot, 14 h light / 22 °C | light_hours=14; chamber_temp_C=22 | 10 |
| 3 | Inoculate | apply endophyte inoculant to inoculated pots; apply blank carrier to controls; keep assessor blind | inoculum_concentration_cfu_ml=5e6; 4 d | 4 |
| 4 | Salt treatment | irrigate with 0/100/200 mM NaCl solution for 3 d; randomize positions each block | salt_mM ∈ {0,100,200}; 3 d | 3 |
| 5 | Sample and assay | harvest at day 21, record shoot dry biomass and SPAD, send coded samples to assay | sampling_day=21; EQ-READER booking | 2 |

**推荐方案的重算参数**：

- 条件数：6；每组重复：8；区组：3；总样本需求：156

| 参数 | 取值 | 域 | 判定 |
|---|---|---|---|
| inoculum_concentration_cfu_ml | 5000000.0 | [1000000.0, 100000000.0] | pass |
| salt_mM | 200 | allowed=[0, 100, 200] | pass |
| chamber_temp_C | 22 | [20.0, 26.0] | pass |
| light_hours | 14 | [12.0, 16.0] | pass |
| sampling_day | 21 | [7.0, 30.0] | pass |

| 设备/资源 | 状态 | 预约等待(d) | 采购/货期(d) |
|---|---|---|---|
| eq-autoclave | available | 0 | 0 |
| eq-chamber | available | 2 | 0 |
| eq-reader | external | 5 | 0 |

## 5. 预算、工期、样本量与功效的重算

- **预算**：小计 22280 × (1 + overhead 0.05) = **23394** CNY；上限 60000；差额 36606；口径：line_items；判定：满足。

| 条目 | 数量 | 单价 | 小计 | 货期(d) |
|---|---|---|---|---|
| wheat seeds (bag) | 20 | 500 | 10000 | 3 |
| pots | 240 | 2 | 480 | 2 |
| endophyte inoculant | 2 | 300 | 600 | 5 |
| substrate (bag) | 30 | 40 | 1200 | 4 |
| chlorophyll assay kit | 4 | 2500 | 10000 | 7 |

- **工期**：critical_path 24 + procurement 7 + booking 5 + ethics 10 = 46；允许 90 d；余量 44 d；判定：满足。
- 关键路径：prepare substrate → sow and raise seedlings → inoculate → salt treatment → sample and assay
- **样本**：需求 156，可得 200；差 44；判定：充足。
- **功效/样本量**（两组均值比较，α=0.05，目标功效=0.8，脱落率=0.1）：每组需要 20（脱落校正后 23），总需 46；本方案每组 24，达到功效 0.876；判定：满足。
- 效应量输入：{"type": "two_group_mean", "delta": 0.45, "sd": 0.5, "groups": 2}（来自 design_requirements.effect_size）

**必需验证规则（推荐方案）**：

| 规则 | 类型 | 实际值 | 阈值 | 结果 | 原文要求 |
|---|---|---|---|---|---|
| V1 | budget_le | 23394 | 60000 | pass | total cost must stay within the budget limit |
| V2 | timeline_le | 46 | 90 | pass | total duration must fit the 90-day window |
| V3 | samples_ge | 156 | 48 | pass | at least 48 samples are needed for the assay |
| V4 | power_ge | 0.8765 | 0.8 | pass | planned design must reach 80% power |
| V5 | param_in_domain | 0 | n/a | pass | every parameter must stay in its finite domain |
| V6 | params_covered | 0 | n/a | pass | every finite-domain parameter must be set |
| V7 | replicates_ge | 24 | 6 | pass | at least 6 replicates per group |
| V8 | controls_ge | 2 | 2 | pass | at least 2 control groups |
| V9 | randomization_present | stratified by block, randomized within block (R seed 2027) | n/a | pass | randomization must be specified |
| V10 | assessor_blinding | n/a | n/a | manual | assay assessor must be blinded to treatment labels (custom local rule) |

- 自定义验证 `V10`：pass=True；actual=pots coded; assessor has no access to treatment key；note=blinding implemented by coding; unblinding only after assay export

## 6. 判读标准与决策规则

| 指标 | 判定阈值 | 时间点 | 达到时动作 | 未达到时动作 |
|---|---|---|---|---|
| shoot dry biomass difference (inoculated - control) | >= 0.45 g/plant with 95% CI excluding 0 | day 21 | support H1 and proceed to dose-response follow-up | do not claim benefit; inspect block/contamination controls and re-power |
| contamination in blank substrate (negative control) | 0 contaminated pots | every 7 days | continue | discard affected block and repeat |

## 7. 风险、异常处置与安全边界

| 方案 | 风险 | 严重度 | 触发条件 | 缓解 | 降级/替代 | 升级/负责人 |
|---|---|---|---|---|---|---|
| v2 | biosafety approval delayed beyond 10 d | high | approval not received by the planned inoculation date | submit paperwork before sowing | run batch-1 subset only and extend timeline | PI -> biosafety office |
| v2 | contamination in one bench block | medium | blank-substrate pots show growth or plates turn turbid | sterile technique, blank controls per block | drop affected block and repeat with spare pots | greenhouse manager |
| v2 | external spectrophotometer unavailable | medium | booking queue longer than 5 d | book early and confirm slot | use backup lab or extend sampling within day 21-24 | facility manager |

**安全边界**：

| 项 | 内容 |
|---|---|
| 危害（hazards） | 200 mM NaCl runoff (hypersaline waste)；biosafety level 1 live inoculant handling |
| 安全措施（safety_measures） | collect salt runoff for disposal；gloves/lab coat, autoclave waste；label pots by code |
| 培训/资质（requires_training） | biosafety level 1 training；autoclave operation |
| 专家确认（expert_confirmation） | biosafety officer for inoculant；greenhouse manager for bench safety |

## 8. 确认项（不把未经确认的建议写成已批准事实）

| 确认项 | 为什么 | 谁确认 | 状态 | 关联条件 |
|---|---|---|---|---|
| Biosafety / ethics approval | required before inoculation; status pending with 10 d review | institutional biosafety committee (PI submits) | pending | C_ETHICS |
| Spectrophotometer booking | external shared instrument with 5 d booking wait | facility manager | needed | C_EQUIPMENT_EXTERNAL |
| Greenhouse bench allocation | 3 blocks need bench space for ~30 d; not stated in contract | greenhouse manager | needed |  |
| Seed lot germination check | protocol assumes germination >= 80% | research assistant | needed |  |

- 伦理/安全审批：required=True，status=pending，计入工期 10 d。

## 9. 依据、缺失与局限

**缺失信息**：
- greenhouse bench availability not stated in the contract
- germination rate of the seed lot is assumed >= 80% (protocol)

**局限**：
- effect-size assumption (delta 0.45, sd 0.5) comes from the supplied protocol; a pilot may be needed
- timeline uses conservative parallel-wait assumptions; actual booking may differ
- biosafety status is pending at analysis time; recommendation is conditional

**假设**：
- procurement and equipment booking waits are assumed parallel to ethics review; the conservative max of booking waits is used
- overhead 5% applies to priced line items only

**证据与来源引用**：`design_input.json` 与 `design_review.json` 中的 source_ref 全部经校验器解析（见 `evidence.json`）；共有 32 条引用。

## 10. 运行状态与校验

- 校验门禁：ok=True，errors=0，warnings=2；推荐判定=conditionally_feasible。
- run_notes：`{"partial": false}`

**警告**：
- `W_CONTROLS_POS` [design_review] no positive/reference control: justify in controls or caveats
- `W_BLOCKER_MENTION` [design_review] v3: recomputed blocker B_RISK (high-severity risk without fallback: ['field permit rejected']) not clearly mentioned in blocking_reasons

