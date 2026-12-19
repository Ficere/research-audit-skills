# 选择规则：硬约束、评分、支配、平手、敏感性

## 1. 判定等级

| 判定 | 条件 | 是否可推荐 |
|---|---|---|
| `feasible` | 无阻断、无条件 | 可 |
| `conditionally_feasible` | 无阻断，但有条件（待批伦理、外协/采购/设备等待、状态不明、缺指标、验证不可评估） | 可（必须列出条件与确认项；条件未关闭不得执行） |
| `infeasible` | 至少一个阻断（超预算、超期、参数越界、必需设备缺失、必需验证失败、高影响风险无缓解/兜底、伦理被拒） | **不可** |

**没写 ≠ 满足**：设备/伦理/参数/等待/指标未写明 → 条件或 unknown，不默认通过；但也不自动
升级为阻断（除非契约显示 missing/rejected/越界）。

## 2. 评分（只在非阻断方案中排名）

- 指标方向 `max` 或 `min`；跨全部方案做 min-max 归一化（全相等记 0.5）。
- `score = Σ(w_i × norm_i) / Σ(w_i 已知)`；权重先归一化到和为 1。
- 某方案缺某指标 → 该指标不计入该方案的分母，记 `score_partial`（条件）与 `score_coverage`；
  `score_coverage < 0.75` 时 `selection.confidence = low`。
- 没有指标/权重 → 权重默认等权（`weights_source=default_equal`）并在假设声明；完全没有
  可量化指标 → `score=null`，`ranking` 为空，仍需按硬约束与成本/时间/风险给选择理由。

## 3. 排名与支配

- 排名（`ranking`）：非 `infeasible` 且有分数的方案按
  `score 降序 → 总成本升序 → 总工期升序 → 风险分升序 → plan_id` 排序。
- 接近平手：前两名分差 < 0.02 → 两者 `near_tie=true`；`review.selection.tie_breaker_used`
  必须写透明规则（同上顺序），推荐仍取排序第一，但必须说明是「按规则」而非「凭感觉」。
- 帕累托支配（`dominated_by`）：方案 Y 在所有指标（方向修正后）不差于 X、成本/工期不高于 X，
  且至少一项严格更好 → Y 支配 X。被推荐方案支配的方案是强淘汰理由；被不可行方案支配不
  构成淘汰理由（不可行不能替代可行方案）。

## 4. 选择

- `selected`：从非阻断方案中取排名第一；`rationale` 说明：
  1) 推荐方案满足哪些硬约束、成本/工期余量（数字与 `calculations.json` 一致）；
  2) 它在加权指标上的优势与取舍（哪些指标不如对手、为何仍选它）；
  3) 它的全部条件与确认项；
  4) 每个未选方案的具体原因（阻断项/得分差/被支配）。
- `no_feasible_plan`：全部方案 `infeasible` 时：`recommended_plan="none"`，列绑定约束、
  各方案阻断项与**最小修复**（降量/换设备/加预算/延期/改参数/补审批），不推荐不可行方案。
- 覆盖（override）：仅在非阻断方案之间可覆盖计算推荐；必须写 `override_reason` +
  逐字证据；覆盖后仍要列每个未选方案理由与数字引用。

## 5. 敏感性

引擎对每个指标做权重扰动场景（`weight_x2:<id>`、`weight_x0.5:<id>`）与 `equal_weights`，
并给出每个指标的单指标最优（`metric_winners`）和两两 tradeoffs。
`changes_on_other_weights` 列出会让第一名改变的场景；`review.selection.sensitivity_statement`
必须说明：
- 当前权重下谁第一；
- 哪些权重/指标情景会反超、反超给谁（引用场景名或指标 id）；
- 哪些前提（价格、等待天数、期限、指标值）若变化需要重算重选。
若 `changes_on_other_weights` 为空，也要写一句「在上述单权重扰动下推荐保持不变」并说明
未测试的范围（例如同时改多个权重、改价格）。

## 6. 风险闸门

- `high` 影响且缓解与兜底都空 → 阻断（`high_without_fallback_blocks=true`，默认）。
- `high` 有缓解无兜底 → 条件；`high` 缺触发/缓解 → 条件；`medium` 无缓解无兜底 → 条件。
- 风险分仅用于排序参考，不替代闸门：低风险分不能抵消阻断。
- review 必须给推荐方案所有 high 风险写全 trigger/mitigation/fallback/escalation。

## 7. 证据与不确定性

- 每个方案至少一条逐字引文；指标、契约、验证规则在 `analysis.json` 标 `source_ref`。
- 指标来自预实验/文献摘录/设备手册：区分实测与估计；输入未给的不估算。
- 组织方 prospective 契约（资源/价格/排期）不是真实档期、报价或批文；结果必须声明。
- 推荐置信度：`high` 需要无条件、非平手、指标覆盖完整；有条件下/近平手 → `medium`；
  指标覆盖 <0.75 或关键数字未知 → `low`。
