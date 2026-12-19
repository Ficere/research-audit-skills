# 质量清单（运行后 / 提交前）

## A. 流程与事实

- [ ] `discover_input.py` 找到全部候选方案（每个版本一条）与全部契约（预算/期限/资源/
      价格/参数域/必需验证/指标权重）；`plan_outline.json` 可核对。
- [ ] `extract_docs.py` 读完所有材料；`probe.json.errors` 中每一项都已处理或在
      `missing_info` 说明。
- [ ] `analysis.json` 的每个数字/状态/上限来自输入且标了来源；没有猜的数值。
- [ ] 一个方案一个版本；版本/名称/来源清晰；输入有几个版本就判几个。

## B. 可比性与计算

- [ ] 所有方案使用同一组指标、方向、单位、权重与同一组硬约束。
- [ ] 成本 = Σ(qty×unit_price) 或输入总成本；预算检查有数字与差额。
- [ ] 工期 = 关键路径 + 物料货期 + 必需设备等待 + 待批伦理周期；期限检查有数字与余量。
- [ ] 参数对照有限域逐项求值；必需验证逐条 pass/fail/not_evaluable/not_evaluated。
- [ ] 设备状态（available/external/purchase/missing/not_specified）逐项核对；缺失/不明记条件或阻断。
- [ ] 伦理状态（approved/pending/rejected/未写）逐项核对；未写不默认通过。
- [ ] 高影响风险无缓解/兜底 → 阻断；有缓解无兜底 → 条件；review 给全四要素。

## C. 选择与敏感性

- [ ] 推荐方案不是 `infeasible`（除非 all infeasible → `none`）。
- [ ] `selection.recommended_plan` 与 `calculations.selection` 一致（或写了 override_reason+证据）。
- [ ] `why_not_others` 覆盖每个未选方案，且阻断方案的原因提到阻断项。
- [ ] 近平手写了 `tie_breaker_used`；`sensitivity_statement` 写明权重情景是否换选。
- [ ] 若权重默认等权，已在假设与 `limitations` 声明并做敏感性。
- [ ] 全部不可行时推荐 `none` 并给绑定约束与最小修复，不硬推。

## D. 证据、确认与诚实

- [ ] 每方案至少一条逐字引文（`case.json#…` 或 `材料#bNNNN`），能回查。
- [ ] `numbers_cited` 含推荐方案 `cost.total`/`timeline.total_days`/`score` 且与重算一致。
- [ ] `confirmations` 覆盖待批伦理、外协/采购/等待/状态不明设备；每条有 item/why/who。
- [ ] `unknowns`/`limitations` 非空；写明「组织方 prospective 契约非真实档期/报价/批文」。
- [ ] 没有把未确认写成已批准、没有编造设备可用/报价/预实验数据。

## E. 门禁与交付

- [ ] `validate_review.py` `RESULT: PASS`（warning 已尽量消除）。
- [ ] `assemble_outputs.py` `FINALIZE: PASS`。
- [ ] `/app/output` 10 个默认文件存在且非空；契约字段对应文件存在且写入 `result.json`。
- [ ] `result.json.status` 为脚本填写；`counts`/`closure`/`stage_status` 一致。
- [ ] 输出全为文本；运行时产生的 PDF/PNG 只放在 `/app/work`，不要放进提交包。

## F. 常见失败模式

| 症状 | 原因 | 修正 |
|---|---|---|
| `matrix[...] is empty` | 九字段没填全 | 每方案 9 字段都写（没有就写「输入未提供」） |
| `contradicts calculations` | 推荐与重算排名不一致 | 按 `calculations.selection` 改，或写 override_reason + 证据（不得选 infeasible） |
| `does not match recomputed` | 引用数字抄错/手算 | 抄 `calculations.json` 的值或修 `analysis.json` 重算 |
| `quote not verbatim` | 引文意译/拼接/引用了自写文件 | 从输入材料复制逐字片段，来源写 `材料#bNNNN` 或 `case.json#路径` |
| `high risk ... missing` | 推荐方案高风险没进 review.risks 或缺兜底 | 补全 trigger/mitigation/fallback/escalation |
| `confirmations empty` | 有条件/待批伦理/外协设备却没写确认项 | 列 item/why/who/source_ref |
| 成本/工期与输入不符 | 抄漏货期/等待/伦理周期/数量 | 对照 `case.tables.txt` 修 `analysis.json` 后重跑 |
| 不确定是否要阻断 | 条件 vs 阻断混淆 | 见 `selection_rules.md` 第 1 节 |
| 全不可行但仍推荐 | 排名只对非阻断方案；检查是否遗漏阻断 | 看 `blockers`；推荐 `none` + 修复 |
| 契约字段映射不对 | 输入契约形状特殊 | 手工复制文件为契约要求的名字并在 `result.json` 加字段，记录到 run_notes |
