# 交付前自查清单

## A. 设计任务（对应「实际效果 40」）

- [ ] 研究目标/可检验问题/可证否假设（H0/H1/证否条件）齐全，且与输入目标一致。
- [ ] 自变量（≥2 水平）、因变量（指标+测量方式）、控制变量、随机化、盲法（不适用有理由）齐全；
      对照 ≥2 个不同角色且含阴性/空白/基线类。
- [ ] 候选方案（通常 3 个版本）逐一评估，未遗漏；每个判定（feasible/conditionally/infeasible）与
      `calculations.json` 一致；infeasible 写阻断理由、conditionally 写条件。
- [ ] 推荐方案的重算判定为 feasible 或 conditionally_feasible；推荐理由与取舍基于重算数字；
      比较矩阵覆盖全部候选。
- [ ] 执行步骤 ≥3 步（name/action/参数/时长），参数在有限域内且有依据；预算/工期/样本/功效数字与
      `calculations.json` 一致（报告由脚本渲染，不手改）。
- [ ] 判读标准有指标/阈值/达到与未达到时动作；风险 ≥2 条含触发/缓解/fallback（高严重度有升级）；
      推荐方案高严重度风险有 fallback。
- [ ] 安全边界四列表齐全（有危害时必须有措施与专家确认）；确认项覆盖推荐方案全部条件、伦理、设备、
      采购、安全/专家，写清谁确认与状态。
- [ ] 输入没有的数字/状态没有编造；缺失项在 `missing_info`/`limitations` 与报告第 9 节写明。

## B. 可复算与证据（对应「使用增益」）

- [ ] 关键路径、总工期公式、预算合计、样本需求、每组所需样本、达到功效都能在报告第 5 节与
      `calculations.json` 对照复算。
- [ ] 每个 `source_ref` 可解析（`case.json#路径`/`bNNNN`/`文件#定位`）；材料中的协议/报价/审批引用准确。
- [ ] 换了人只凭 `design_input.json` + `calculations.json` + 材料，能复核判定与数字。
- [ ] 重算确定性：同输入重跑得到同样数字（`selfcheck` 已验证）。

## C. 方法改进（对应「创新增益」）

- [ ] 预算/工期/样本/功效/参数域/必需验证全部自动重算，并给出逐方案 blockers/conditions。
- [ ] 区分阻断与条件（超预算/超期/样本不足/参数越界/验证失败 = 阻断；审批待批/外协/未定价 = 条件）。
- [ ] 证据引用解析门禁（`E_INPUT_REF`/`E_REVIEW_REF`）与推荐方案不可为 infeasible 的门禁。
- [ ] 未知验证规则用 `custom_validation` 补齐且不与重算冲突。

## D. 可靠体验（对应「可靠体验 10」）

- [ ] 缺预算/期限/报价/设备状态/参数域/效应量/审批状态都有处置（条件/未知/限制），不默认满足。
- [ ] 候选全不可行时如实说明，不硬推；文档解析失败写进限制与 `missing_info`。
- [ ] 命令行可复制；每步输出摘要；错误码有修法；门禁不过时状态 partial 且报告可继续修。
- [ ] 不联网、仅用标准库、不依赖个人文件。

## E. 生态贡献（对应「生态贡献 10」）

- [ ] `SKILL.md` 写清用途/适用/不适用/规则/工作流/异常/限制；`reference/` 给出 schema 与重算公式；
      `examples/` 有合成案例并标注非正式答案。
- [ ] 脚本无案例硬编码、无预置答案；`output_contract` 自动映射；产物全部文本（无 PDF/DOCX/PNG 进 outputs）。
- [ ] `SUBMISSION.md` 三节与提交版本一致；`GITHUB_URL.txt` 未登录可访问。
- [ ] 提交包仅文本扩展名（.md/.json/.py/.csv/.txt/.svg/.html/.yaml），≤50 文件，≤2MB。

## 常见返工点

1. 推荐了重算 infeasible 的方案 → 换可行方案，或修参数/预算/样本后重跑 `design_calc`。
2. 判定写成了 conditionally_feasible 但没写 conditions / confirmations 没覆盖条件 → 补齐。
3. 缺阴性/空白对照、缺随机化/盲法说明、盲法不适用没写理由 → 按 schema 补。
4. 只用被引/直觉写比较 → 用 `comparison_matrix` 引用重算数字，`tradeoffs` 说明取舍。
5. 高严重度风险无 fallback、推荐方案无风险登记 → 补齐。
6. 自定义验证缺失或与重算冲突 → 对 `manual` 规则补 `custom_validation`，不改重算结果。
7. 输入没给的数字被"补"上了 → 删除，写 `missing_info`/`limitations`。
