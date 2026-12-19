# 实验参数优化报告 — SELF-OPT-01

**状态**：ok ｜ 推荐方案：P2

**题目**：Catalytic coupling yield optimisation (synthetic self-check case)  
**目标**：Maximise HPLC yield_pct of the coupling reaction by choosing temperature_C, catalyst_mg and time_min under a 6,000 CNY budget and a 30-day deadline.

## 1. 结论先行

- 推荐版本：**P2**（feasible）
- 理由：P2 is the highest-ranked feasible/conditionally feasible candidate (verdict=feasible; rank order: verdict > response targets met > response score > cost > duration). Ranking: #1 P2 (feasible); #2 P1 (infeasible); #3 P3 (infeasible)
- 成本 2825 / 预算上限 6000；工期 16 天 / 期限 30 天；参数域检查：通过

## 2. 候选方案对比

| 排名 | 方案 | 版本 | 判定 | 命中目标 | 预测得分 | 成本 | 工期(天) | 阻断 | 条件 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | P2 | v2 | feasible | 1/1 | 1.24 | 2825 | 16 | — | — |
| 2 | P1 | v1 | infeasible | 1/1 | 1.5 | 3150 | 16 | parameter_out_of_domain,param_out_of_domain | approval_not_started,approval_lead_unknown |
| 3 | P3 | v3 | infeasible | 1/1 | 1.4 | 6200 | 16 | over_budget,over_budget | — |

## 3. 关键参数与可行域

| 参数 | 单位 | 推荐值 | 可行域 | 允许值 | 步长 | 约束来源 | 灵敏度/依据 |
|---|---|---|---|---|---|---|---|
| catalyst_mg | mg | 1.5 | [0.5, 2] | — | 0.5 | case.json#parameter_domains[1] | model coefficient 12 (linear sensitivity; positive) |
| temperature_C | °C | 28 | [20, 30] | — | — | case.json#parameter_domains[0]; case.json#material_limits[0] | model coefficient 1.2 (linear sensitivity; positive) |
| time_min | min | 30 | [15, 60] | 15,30,45,60 | — | case.json#parameter_domains[2] | model coefficient 0.4 (linear sensitivity; positive) |

- 约束交集状态：**ok**

## 4. 响应指标与预测

| 指标 | 单位 | 方向 | 目标 | 预测值 | 是否达标 | 测量方法 | 可接受波动 | 预测方式 | 不确定度 |
|---|---|---|---|---|---|---|---|---|---|
| yield_pct | % | max | 80 | 83.6 | 是 | HPLC peak area ratio against an internal standard (3 injections) | ±3% relative | response_model(linear) | no uncertainty stated in input |

## 5. 搜索策略

- 方法：**model_assisted_sequential**
- 依据：response predictions are available (input predictions / explicit model / historical nearest-neighbour proxy); use a small initial design, then re-predict and exploit the best feasible points while keeping one diverse exploration point per round
- 可行空间规模：112；参数顺序：['catalyst_mg', 'temperature_C', 'time_min']

| 初始点 | 参数 | 选取依据 | 预测响应 | 成本 | 时间(天) |
|---|---|---|---|---|---|
| S1 | {"catalyst_mg": 1.5, "temperature_C": 28, "time_min": 30} | incumbent_plan | {"yield_pct": 83.6} | 500 | ? |
| S2 | {"catalyst_mg": 1.0, "temperature_C": 26.6666666667, "time_min": 60} | best_predicted | {"yield_pct": 88.00000000003999} | 500 | ? |
| S3 | {"catalyst_mg": 0.5, "temperature_C": 20.0, "time_min": 15} | maximin_diversity | {"yield_pct": 56.0} | 500 | ? |

- 后续轮次调整：observe round outcomes; re-predict the remaining feasible points with the model/historical proxy; pick the highest predicted point (exploitation) plus one max-min-distance exploration point; if all metric targets are met, stop ; observe round outcomes; re-predict the remaining feasible points with the model/historical proxy; pick the highest predicted point (exploitation) plus one max-min-distance exploration point; if all metric targets are met, stop
  - 第 2 轮（1 点，best_predicted）：observe round outcomes; re-predict the remaining feasible points with the model/historical proxy; pick the highest predicted point (exploitation) plus one max-min-distance exploration point; if all metric targets are met, stop
  - 第 3 轮（1 点，best_predicted）：observe round outcomes; re-predict the remaining feasible points with the model/historical proxy; pick the highest predicted point (exploitation) plus one max-min-distance exploration point; if all metric targets are met, stop
- 停止判据：
  - all required response-metric targets are met (and acceptable-variation criteria hold)
  - planned point budget reached: 5 point(s) (max_points=6; source: search_budget.max_points)
  - budget exhausted: total search cost 2500 reaches limit 6000
  - max rounds reached: 3
  - safety / constraint / device failure: stop immediately and use the fallback
  - two consecutive rounds without improvement beyond the minimum-improvement threshold (default 5% relative or 0.5 absolute)
- 预算：计划 5 点（上限 6，来源: search_budget.max_points）；单点成本 500；总成本 2500 / 预算上限 6000；单点时间 ? 天；总时间 ? 天 / 期限 30 天
- 回退：no feasible point: stop; report the conflicting constraints and ask the PI to approve a specific relaxation; never drop a safety/material/device limit silently | device error: switch to a listed backup/alternative resource with the same capability; if none, pause and escalate to the device manager | missing data (price, lead time, sample availability, response target): confirm before running; do not fill the gap with an assumed number | contradictory metrics: use the pre-registered primary metric/weights; re-measure the conflicting metric with replicates before deciding | permission/ethics not approved: do not start; record the required approval and lead time

## 6. 成本–时间权衡

- 摘要：recommended P2 (feasible); feasible/conditional candidates: ['P2']
- 已选权衡：P2 rank 1: targets 1/1, cost 2825, duration 16 d
- 规则：rank by feasibility first (feasible > conditionally_feasible > infeasible); never recommend an infeasible plan
- 规则：among feasible candidates, prefer meeting all response targets; then higher predicted response score; then lower cost; then shorter duration
- 规则：never trade a safety/material/device/ethics limit for response performance
- 规则：when the budget binds, reduce the number of search points (not the per-point quality control); keep at least one confirmation point
- 规则：when response targets cannot be met within budget, report the shortfall and ask for approval to relax the target/budget instead of silently relaxing constraints

## 7. 实验设计（推荐方案）

- 假设 / 可检验问题：not stated in input (state the testable hypothesis before running)
- 变量：{"independent": ["catalyst_mg", "temperature_C", "time_min"], "dependent": ["yield_pct"], "controlled": "not specified in input"}
- 对照：[{"note": "no control group specified in input; confirm whether a control/blank/reference run is required"}]
- 判读标准：["yield_pct: target 80.0 %"]
- 步骤：
  - S1 charge and heat（5 天 × 1；依赖 []；设备 EQ-REACTOR）
  - S2 HPLC analysis（4 天 × 1；依赖 ['S1']；设备 EQ-HPLC）
- 资源：
  - EQ-HPLC (available, 预约等待 3 天) case.json#resource_contracts.resources[1]
  - EQ-REACTOR (available, 预约等待 2 天) case.json#resource_contracts.resources[0]

## 8. 风险与异常处理

| 编号 | 方案 | 风险 | 严重度 | 触发 | 缓解 | 回退 | 升级 |
|---|---|---|---|---|---|---|---|
| R1 | P1 | exotherm at high temperature | high | temperature > 35 C | add a temperature probe and a cooling bath | stop heating and quench | PI |
| R2 | P2 | catalyst lot variability | high | blank yield deviation > 5% | use one lot and run a blank | re-run with a second lot | PI |
| R3 | P3 | prolonged heating degrades product | medium | degradation peak > 2% | monitor by TLC | stop at 45 min | PI |
| R4 | all | ethics/approval lead time: ethics approval status=not_mentioned | high | approval not granted before the planned start | submit approval early, track status | delay the start or switch to an approved alternative | PI / ethics office |
| R5 | all | ethics/approval lead time: approval lead time not specified | high | approval not granted before the planned start | submit approval early, track status | delay the start or switch to an approved alternative | PI / ethics office |

| 异常场景 | 触发条件 | 处置 | 停止/继续 |
|---|---|---|---|
| no_feasible_solution | no candidate plan has verdict feasible/conditionally_feasible | do not recommend any plan as-is; report the blockers and the minimum repair per plan; run the search only after a point satisfies all hard constraints | stop |
| constraint_conflict | a parameter's feasible domain is empty (min > max or allowed set empty) | report which limits conflict with their sources; ask the PI to approve a specific relaxation; never silently drop a safety/material/device limit | stop |
| missing_data | price, lead time, sample availability, duration or response target missing | confirm from the protocol/vendor/device before running; record as missing_info; do not assume a value | continue only for the parts that can be verified; otherwise stop |
| device_error | equipment fails or is unavailable at run time | switch to a listed backup/alternative with the same capability; if none, pause and escalate to the device manager; record the failed run | continue after fallback is confirmed |
| contradictory_metrics | two response metrics point in opposite directions or replicates disagree | use the pre-registered primary metric/weights; re-measure the conflicting metric with replicates; report both values | pause until the conflict is resolved |
| permission_denied | no authorisation / data-access / export permission | do not start; record the missing permission and owner; provide the partial plan only | stop |
| no_feasible_point_in_search | search pool is empty or budget cannot fund one point | fall back to the best feasible candidate plan; if none, escalate the conflict | stop |

## 9. 待确认项

- [C1] P1 ethics approval status/lead time — ethics/PI（needed）：confirm approval status and lead before scheduling
- [C2] P1 ethics approval status/lead time — ethics/PI（needed）：confirm approval status and lead before scheduling

## 10. 发现与修复建议

- **F1** [blocker] P1：P1 (infeasible): temperature_C=37: value 37 > feasible_max 30 → set temperature_C to 30.0 (currently 37)
- **F2** [blocker] P1：P1 (infeasible): value 37 > feasible_max 30 → set temperature_C to 30.0 (currently 37)
- **F3** [condition] P1：P1 condition: ethics approval status=not_mentioned → confirm the condition / record the responsible person and date before running
- **F4** [condition] P1：P1 condition: approval lead time not specified → confirm the condition / record the responsible person and date before running
- **F5** [note] P2：P2 passes all evaluated constraints → proceed under the stated assumptions
- **F6** [blocker] P3：P3 (infeasible): cost 6200 > budget 6000 → reduce cost by 200 or obtain budget approval
- **F7** [blocker] P3：P3 (infeasible): cost 6200 <= limit 6000 → reduce cost by 200 or obtain budget approval
- **F8** [repair] P1：set temperature_C to 30.0 (currently 37) → set temperature_C to 30.0 (currently 37)
- **F9** [repair] P3：reduce cost by 200 or obtain budget approval → reduce cost by 200 or obtain budget approval
- **F10** [repair] P3：reduce cost by ? or obtain budget approval → reduce cost by ? or obtain budget approval

## 11. 缺失信息、假设与限制

- 缺失信息：
  - P1: approval lead time not specified
- 假设：
  - equipment booking wait is counted once before the schedule; material lead time and approval lead overlap (max, not sum)
- 限制：
  - planning scenario only: the input is not a claim of actual lab/vendor quote/safety approval or measured future response

## 12. 证据与复现

- 输入 case：`SELF-OPT-01`；计算脚本：`calc_param.py`（确定性算术）；校验：`validate_review.py`。
- 来源：
  - SRC-1 Protocol excerpt materials/protocol.txt

> 本报告为规划场景下的参数优化建议：所有数字来自输入契约/材料并可重算；未声称实际实验室、供应商报价或安全审批；缺失数据不填数。
