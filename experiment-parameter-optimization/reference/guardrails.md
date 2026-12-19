# 防编造与边界（hard guardrails）

本任务的核心失败模式是“看起来合理的参数建议”在真实约束下不可执行，或数字没有来源。
以下规则由脚本部分强制、部分需要在 `param_review.json` 中自觉遵守。

## 1. 只认输入

- 价格、货期、预约等待、预算、日期、样本量、参数上下限/允许值/步长、响应值/目标、
  响应模型系数、历史数据、伦理状态与审批周期：**全部来自输入**。输入没有的写
  `missing_info`/确认项/`unknown`，不编造、不填默认 0。
- 不把“输入没写”当成“满足”：设备状态未写 → 条件；审批状态未写 → 条件；参数无域 → 条件；
  响应目标未写 → 指标 `unverified` 并在 limitations 说明。
- 不修改输入数字来让方案通过；不把 `purchase`/`external`/`not_specified` 当作 `available`。
- 不宣称实际实验室、供应商报价、安全审批或未来实测响应；这是**规划场景**
  （limitations 里写明）。“历史数据/响应模型”是输入给的代理，不是本 Skill 实测的。

## 2. 约束优先于响应

- 任何方案先过硬约束（参数域交集、预算、期限、样本、设备、必需验证、安全/伦理），
  再看响应/成本/工期排序。
- 绝不推荐 `infeasible` 方案；`conditionally_feasible` 必须在 `why_recommended` 与
  `findings` 里写清条件（谁确认什么）。
- 约束冲突（域交集为空）时：不跑搜索、不出初始点、不推荐方案；报告冲突参数与来源，
  请 PI 批准具体放宽。不得静默删除安全/材料/设备限值。
- 高风险（high/critical）风险：无 mitigation 且无 fallback → 阻断；只有 mitigation
  无 fallback → 条件。

## 3. 搜索与预算

- 搜索点必须落在可行域内（`param_in`/交集后的范围/允许值/网格）。
- 计划点数不得超过 `max_points`；总成本不得超过预算（`total_cost = planned_points × cost_per_point`）；
  超了就自动减点并在 `budget_reduced/time_reduced` 记录；预算连 1 点都不够 →
  `unfunded`、不出点、不编造搜索计划。
- 没有响应模型/历史数据时，如实写 `sequential_coordinate_search` 或 `staged_grid_screening`，
  不假装有预测；`predicted` 留空、`how_predicted` 写 unavailable。
- 停止判据必须可操作（目标达成、点数、预算、时间、轮数、无改善、故障），不能只写“收敛后停止”。
- 后一轮选点必须依赖本轮观测（利用+探索 / 坐标搜索），不能把全部点一次性预先写死。

## 4. 缺失、矛盾与失败

- 缺价/缺货期/缺样本/缺时长：`cost_unverified`/`time_unverified`/`samples_unverified` 等条件，
  写入 missing_info 与确认项；不要用同类方案的平均值悄悄补。
- 设备报错、无可行解、约束冲突、指标互相矛盾、权限不足：`exception_handling` 六类都要有，
  每类写清触发条件、处置、是否停止。
- 指标矛盾：用预注册主指标/权重，重复测量；不得只报对自己有利的指标。
- 指标无测量方法：输出必须写“not specified in input (confirm …)”并列确认项，不编造检测方法。

## 5. 证据与可复跑

- 每个 finding 必须有 `evidence[].source_ref`，可以是 `case.json#a.b[0]` 路径、
  材料 `文件#bNNNN` 块、或计算文件引用；校验器会解析 `case.json` 路径与块 id。
- 关键数字（成本/工期/预算/搜索点数/预测值）必须与 `calculations.json` 一致；
  findings 若带 `calculation.key/value` 会被交叉核对。
- 不预置正式案例答案；3 个固定案例由平台运行。本包示例是合成的、明确标注。

## 6. 交付纪律

- 只交文本文件（`.md/.json/.py/.yaml/.csv/.txt` 等）；PNG/PDF/DOCX/PPTX/ZIP 等二进制
  出现在提交包会导致不合法。
- 文本资源 ≤50 文件、单文件 ≤500KB、总计 ≤2MB、无符号链接；仅 Python 3 标准库。
- 不在任何文件写账号、密码、令牌或 API Key；不声称未做的基准分数。
