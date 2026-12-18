# 实验方案（生成与优化）：A549 细胞二氧化硅纳米颗粒 LDH 释放实验（优化方案）

> 边界声明：本方案仅依据 case 合同与合成来源撰写；organizer 资源/价格/排期合同是规划口径，不是实际实验室/供应商/审批结论；表内参数与成本均可由 calculations.json 复核；未确认的安全/设备/专家事项保持 open。

- 方案 id：`FP1`；基于候选版本：`P2`；状态：**ready_with_confirmations**
- 研究目标：在 42 天时间窗与 24,000 CNY 预算内，生成并优化一套可执行的 96 孔板 LDH 释放实验方案：检验二氧化硅纳米颗粒对 A549 细胞 LDH 释放的浓度依赖性，并排除溶剂或细胞密度差异造成的假象。
- 成本：**4310 CNY**（预算上限 24000）；工期：**16.5 天** = 关键路径 7.5 + max(物料货期 6, 审批 0) + 设备等待 3；时间窗 42 天

## 1. 假设（可检验、可证否、有依据）

| ID | 假设陈述 | 什么结果会证否它 | 依据（锚点） |
|---|---|---|---|
| H1 | 在 24 h 暴露下，二氧化硅纳米颗粒（0/25/50 µg/mL）使 A549 细胞 LDH 释放相对溶剂对照呈浓度依赖性升高。 | 三个浓度间无单调升高趋势，或 50 µg/mL 相对溶剂的 LDH 释放差值 < 5 个百分点。 | SRC-2 |
| H2 | 观察到的 LDH 释放差异不是由溶剂（PBS）或孔间细胞密度差异造成的。 | 溶剂对照相对空白 > 10 个百分点，或接种密度孔间 CV > 15%。 | calc:candidates.P2.viable |

## 2. 变量（操作定义、测量方式、单位、取值范围）

| 变量 | 角色 | 操作定义 | 测量方式 | 单位与范围 |
|---|---|---|---|---|
| nanoparticle_conc_ug_mL | independent | 暴露培养基中二氧化硅纳米颗粒的名义浓度（0、25、50 µg/mL），由 1 mg/mL 母液新鲜稀释。 | 按稀释系列配液并在暴露记录表登记 | µg/mL；0, 25, 50（参数域 0–100） |
| ldh_release_percent | dependent | 上清 LDH 活性相对 Triton X-100 最大裂解对照的百分比，按 (样本−空白)/(阳性−空白)×100 计算。 | 酶标仪 490 nm 吸光度（650 nm 参比），复孔均值 | %；0–100 |
| seeding_density_per_well | confounder | 暴露前 24 h 每孔接种的 A549 细胞数（优化后 8,000 cells/well）。 | 血细胞计数板计数×稀释倍数，暴露记录表登记 | cells/well；5,000–20,000（参数域）；优化值 8,000 |
| exposure_time_h | confounder | 纳米颗粒暴露持续时间，固定 24 h。 | 暴露开始/结束时间登记 | h；24（固定） |

## 3. 对照（每个对照排除哪类混杂）

| ID | 类型 | 怎么做 | 排除的混杂 |
|---|---|---|---|
| CT1 | vehicle | 0 µg/mL 组加入等体积 PBS 暴露 24 h。 | 溶剂/载体效应（而非颗粒本身）导致的 LDH 升高 |
| CT2 | positive | 0.1% Triton X-100 裂解 30 min 作为最大释放对照。 | 检测体系动态范围不足与 100% 释放标定偏差 |
| CT3 | blank | 仅培养基与 LDH 试剂、无细胞，作为吸光度空白。 | 培养基与试剂本底吸光度 |

## 4. 参数、允许范围与依据

| 参数 | 取值 | 单位 | 允许范围（organizer domain） | 依据来源 |
|---|---|---|---|---|
| centrifuge_rpm | 4000 | rpm | 500–15000 | equipment_manual（EQ-CENT max_rpm 15000）与方案 4,000 rpm 10 min（SRC-1） |
| incubation_temp_C | 37 | C | 20–37 | equipment_manual（EQ-INC max_temp_C 37）与 SRC-1 协议 37 °C |
| incubation_time_min | 30 | min | [15, 30, 45] | SRC-1 协议：30 min；参数域允许 [15,30,45] |
| seeding_density_per_well | 8000 | cells/well | 5000–20000 | SRC-1 协议 5,000–20,000 cells/well；优化到 8,000 以降低孔间差异 |
| nanoparticle_conc_ug_mL | 50 | ug/mL | 0–100 | SRC-2：0/25/50 µg/mL 24 h（参数域 0–100） |
| assay_volume_uL | 100 | uL | 50–150 | SRC-1：转移 50 µL 上清；参数域 50–150 |

## 5. 步骤、设备、时间与判读

| ID | 步骤 | 时长(天) | 依赖 | 设备 | 输入/输出或判读标准 |
|---|---|---|---|---|---|
| S1 | Seed A549 cells at 8,000 cells/well in 96-well plates; incubate 24 h | 1 | — | EQ-INC | 单层汇合度 ≥90%、孔间计数 CV <5%（D2 判据） |
| S2 | Expose cells to silica NP dilution series (0/25/50 ug/mL) for 24 h | 2 | S1 | EQ-INC | 剂量记录完整、无污染；溶剂对照与阳性对照按 CT1/CT2 设置 |
| S3 | Centrifuge plates at 4,000 rpm for 10 min and collect supernatant | 0.5 | S2 | EQ-CENT | 上清澄清、细胞沉淀完整；4,000 rpm ≤ EQ-CENT max_rpm 15,000 |
| S4 | Transfer 50 uL supernatant and run LDH assay (30 min, 37 C) | 1 | S3 | EQ-INC | kit blank < 0.1 OD；反应 30 min、37 °C（参数域内） |
| S5 | Read absorbance 490/650 nm on plate reader | 1 | S4 | EQ-READER | 复孔 CV ≤10%（D2 判据）；外协设备等待 3 天计入工期 |
| S6 | Analysis: %LDH release, ANOVA and trend test; report | 2 | S5 | — | 按 D1/D2 判读并归档可复核的中间产物 |

## 6. 样本与物料成本（按 organizer 价格合同重算）

- 样本：需要 48，可得 48，缺口 0（单位 wells）

| 物料/试剂 | 规格 | 数量 | 合同单价 | 小计 | 货期(天) | 价格合同定位 |
|---|---|---|---|---|---|---|
| LDH assay kit | 96-well | 1 | 3600 | 3600 | 6 | case.json#price_contracts[0] |
| 96-well culture plate | flat bottom, sterile | 6 | 45 | 270 | 2 | case.json#price_contracts[1] |
| Triton X-100 | 100 mL | 1 | 380 | 380 | 3 | case.json#price_contracts[2] |
| PBS | 500 mL | 1 | 60 | 60 | 2 | case.json#price_contracts[3] |
| **合计** |  |  |  | **4310** | 预算 24000 |  |

## 7. 判读标准（成功/失败与后续动作）

| ID | 假设 | 终点/指标 | 分析 | 成功判据 | 失败判据 |
|---|---|---|---|---|---|
| D1 | H1 | %LDH release at 0/25/50 µg/mL (vehicle-adjusted) | 单因素 ANOVA + 线性趋势检验（n=3 复孔/组） | 相对溶剂对照，50 µg/mL 的 %LDH 升高 ≥15 个百分点且趋势检验 p < 0.05 | 无单调趋势或 50 µg/mL 差值 <5 个百分点；记录为零响应并转入风险 R3 的 48 h 复测路径 |
| D2 | H2 | 溶剂对照 LDH 与孔间接种密度 CV | 描述统计与复孔 CV | 溶剂相对空白 <5 个百分点且接种密度 CV ≤10% | 溶剂 >10 个百分点或 CV >15%；按风险 R2 排除/重接种后重算 |

## 8. 风险、触发判据与备选路径

| ID | 风险 | 触发判据 | 备选/止损路径 | 等级 |
|---|---|---|---|---|
| R1 | 外协酶标仪预约延期导致读板超窗 | S4 结束前 EQ-READER 未确认预约（等待 >3 天） | 把读板顺延 ≤2 天并优先改用内部酶标仪（校准核查后）；仍不行则重读备用板 | medium |
| R2 | 孔间细胞密度差异 >15% 引入 LDH 假差异 | 暴露前计数 CV >15% 或复孔 CV >10% | 暴露前重接种受影响板并记录排除；分析按记录剔除并报告敏感性分析 | high |
| R3 | 24 h 暴露下未观察到 LDH 释放响应（假阴性） | 50 µg/mL 相对溶剂差值 <5 个百分点（D1 失败判据） | 在 42 天窗口内把暴露延长至 48 h 并在同一参数域内复测 50 µg/mL；仍无响应则报告零结果，不扩大到参数域之外 | medium |

## 9. 人工确认项（未确认前不得写成已具备事实）

| ID | 类别 | 确认什么 | 为什么/影响 | 谁确认 | 状态 |
|---|---|---|---|---|---|
| C1 | safety_ethics | A549 细胞与二氧化硅纳米颗粒废液是否需要生物安全或危废特殊处置审批？ | 涉及生物材料与纳米颗粒废液；未确认前不能把处置流程写成已批准。 | 实验室生物安全负责人 | open |
| C2 | equipment_availability | 第 9 天的外协酶标仪 EQ-READER 是否可预约？等待 3 天是否准确？ | 外协设备为唯一读板路径；排期变化会改变工期与风险 R1 的触发。 | 平台设备管理员 | open |
| C3 | expert | PI 是否确认 50 µg/mL 为最高测试浓度、8,000 cells/well 为优化接种密度？ | 参数来自文献与协议的允许区间；最终取值需专家确认后用于执行。 | 项目负责人（PI） | open |
| C4 | materials | LDH 试剂盒货期 6 天与 6 块 96 孔板库存能否在第 1 天到位？ | 物料货期是工期项；短缺会触发采购替代与延期。 | 采购/实验室管理员 | open |

## 10. 约束核验（由 recompute.py 重算）

| ID | 规则 | 参数 | 限值 | 重算值 | 结果 | 说明 |
|---|---|---|---|---|---|---|
| V1 | budget_leq |  | 24000 | 4310 | PASS | cost 4310 <= 24000.0 |
| V2 | time_leq |  | 42 | 16.5 | PASS | duration 16.5 d <= 42.0 d |
| V3 | samples_geq |  | 48 | 48 | PASS | available samples 48 >= 48.0 |
| V4 | param_in | centrifuge_rpm | — | 4000 | PASS | centrifuge_rpm=4000 in 500.0..15000.0 allowed=None -> ok |
| V5 | param_in | incubation_time_min | — | 30 | PASS | incubation_time_min=30 in None..None allowed=[15, 30, 45] -> ok |
| V6 | param_in | incubation_temp_C | — | 37 | PASS | incubation_temp_C=37 in 20.0..37.0 allowed=None -> ok |

- 硬约束违背：0 项（无）

## 11. 版本比较与优化记录（为什么选它、改了什么）

| 候选 | 版本 | 成本 | 工期(天) | 样本需/得 | 硬约束违背 | 未通过必需验证 | 判定 | 理由 |
|---|---|---|---|---|---|---|---|---|
| P1 | v1 | 8090 | 20 | 60/48 | samples_shortage, param_out_of_domain, param_out_of_domain, equipment_limit_exceeded | V3, V4, V5 | rejected | 离心 18,000 rpm 超出参数域上限 15,000 且超过 EQ-CENT 量程；孵育 58 min 不在允许域 [15,30,45]；需求 60 孔 > |
| P2 | v2 | 4310 | 16.5 | 48/48 | — | — | recommended | 全部参数在域内且满足 EQ-INC/EQ-CENT 上限（37 °C、4,000 rpm）；成本 4,310 CNY ≤ 24,000；工期 16.5 天 ≤  |
| P3 | v3 | 4310 | 16.5 | 52/48 | samples_shortage, param_out_of_domain, equipment_limit_exceeded | V3, V6 | rejected | 孵育 40 °C 超出域上限 37 且超过 EQ-INC max_temp_C 37；需求 52 孔 > 可用 48 孔 |

- 推荐版本：**P2**；最终方案基于：**P2**

### 优化（refinements）

| 改动字段 | 原值 | 新值 | 原因 | 证据 |
|---|---|---|---|---|
| parameters.seeding_density_per_well | 10000 | 8000 | 降低孔间密度差异（R2 的触发阈值 CV 15%），仍落在参数域 5,000–20,000 与协议 SRC-1 范围内。 | SRC-1 |

### 假设与不确定性

- organizer 资源合同（EQ-READER external、等待 3 天）是规划口径，不代表已预约成功。
- LDH 释放百分比按 SRC-1 公式 (样本−空白)/(阳性−空白)×100 计算，取复孔均值。
- 工期按保守下界模型估算：关键路径 + max(货期, 审批) + 设备等待。

## 12. 依据与来源

- 合同（价格/资源/预算/期限/参数域/必需验证）与候选版本均来自 `case.json`；重算见 `calculations.json`，锚点解析见 `evidence.json`。
- 本方案不声称真实实验室/供应商/审批已就绪；organizer 合同是可复核的规划口径。
