# 六类要素 + 判读标准 + 确认项（实验方案可执行性清单）

题面要求题集覆盖六类要素：**假设与变量、对照组、设备材料、时间成本、参数范围、风险和异常**；
输出还要有判读标准与人工确认项。`validate_plan.py` 用下面的硬规则检查（★）。

## 1. 假设与变量

- ★ 至少 1 条假设：`statement`（写清变量关系与条件，≥12 字/等价） + `falsifiable_by`
  （什么结果会证否它） + `basis`（`case.json#…`/`calc:…`/来源 id/材料路径，必须可解析）。
- ★ 至少 1 个自变量、1 个因变量、1 个混杂因素；每个变量：`operational_definition`（怎么操作/配液/
  测量）、`measurement`（仪器/读出/计算）、`unit`、`range`（范围/固定值，与 domain 一致）。
- 好例：`nanoparticle_conc_ug_mL`（independent）：0/25/50 µg/mL，由 1 mg/mL 母液新鲜稀释；range 0–100。
- 坏例："浓度"（无单位、无操作定义）；把"细胞活力"同时当自变量与因变量。

## 2. 对照组

- ★ ≥2 种对照；每个：`type`（blank/positive/negative/vehicle/dose_gradient/reference）、
  `description`、`excludes`（排除哪类混杂）。
- ★ 不能只有空白/阴性对照（`W_ONLY_BLANK_CONTROLS` 会提示加阳性或溶剂/剂量梯度）。
- 典型组合：vehicle（PBS，排除溶剂/载体效应）+ positive（Triton X-100 0.1%，标定 100% 释放与
  动态范围）+ blank（培养基+试剂背景）+ dose_gradient（0/25/50 序列本身）。
- 每个对照要说明"排除哪种替代解释"：例如阳性对照排除"检测体系灵敏度不足"，vehicle 排除
  "颗粒载体/溶剂效应"，blank 排除"试剂本底"。

## 3. 设备材料

- ★ 至少 1 条 `line_items`（物料/试剂，qty×合同单价）与 `steps` 里的 `equipment_id`（用到设备时）。
- 设备状态来自 `resource_contracts`（available/external/purchase/missing…）：external/purchase 要
  在确认项里列"谁能预约/采购、何时可用"；`missing` 不可写成已具备。
- 不写"已预约/已到货"除非输入证据如此；`booking_wait_days` 与 `lead_time_days` 计入工期。

## 4. 时间成本

- ★ ≥3 个步骤，每个 `duration_days`（数值）与 `criterion`/`outputs`（判读或产出）；`depends_on`
  引用必须存在（DAG，不能成环）。
- ★ `line_items` 用合同价；`recompute.py` 算 `cost_total = Σ qty×合同单价`，必须 ≤ `budget.limit`。
- 工期公式：`critical_path + max(物料最大货期, 审批周期) + 最大设备预约等待`（保守下界；若步骤
  给了显式 `start_day`/`end_day` 则按显式）。`duration_days` 必须 ≤ `deadline.window_days` 与
  `time_leq` 规则限值。
- 每个步骤写清输入/输出或判读标准；"准备样品—检测—分析"这种没有时长/设备的写法不合格。

## 5. 参数范围

- ★ `final_plan.parameters` 覆盖全部 `parameter_domains`（不适用者放 `not_applicable_parameters`
  并写理由）；每个参数 `parameter_sources[param]` 非空，写类别：`equipment_manual`
  （设备手册/量程）、`literature`（来源）、`pilot`（预实验）、`contract`（organizer 合同）、
  `protocol`（协议）。
- 参数必须同时在：domain（min/max/allowed）**与** 所用设备的 `max_*/min_*` 量程内
  （`capability_checks`）。取更严者；域内但超设备量程同样算 `equipment_limit_exceeded`。
- 域外/缺失/设备超限都会进入 `negatives`，必须换值/换候选/换设备，或写 `accepted_deviations`
  （含 justification 与 alternative），不能默认忽略。

## 6. 风险和异常

- ★ ≥3 条风险，每条：`risk`、`trigger`（可观察的触发判据：指标/时点/数值）、
  `alternative`（备选/止损路径，具体动作）、`severity`（high/medium/low）。
- 至少覆盖：设备排期/货期、样本或重复不足、阴性/无响应、污染或操作安全（按 case 具体情况）。
- 触发判据要能让人判断"现在该切换了"：如"复孔 CV >10%"、"50 µg/mL 相对溶剂差值 <5 个百分点"。

## 判读标准（decision_criteria）

- ★ 至少与假设数相同的条数（每条假设 ≥1 条）：`endpoint`/`metric`、`analysis`、
  `success_criterion`、`failure_criterion`；可带 `hypothesis_id`（须存在）。
- 成功/失败都要写成未来评估（"若…则…"），并给出达到失败判据时的动作（转哪条风险/备选）。
- 不写"达到国际先进水平"这类不可核验判据。

## 人工确认项（confirmations）

- ★ ≥3 条，且必须覆盖三类主题（按 `topic` 或问题文字匹配）：
  - 安全/伦理/生物安全/废弃物/审批；
  - 设备可用性/预约/排期/外协；
  - 专家/PI/负责人确认。
  （建议再加物料/货期/采购确认。）
- 每条：`question`（确认什么）、`why`（为什么必须人工、不确认的影响）、`owner`（谁确认）、
  `status`（open/pending）。未确认前不得在方案里写成已具备/已批准。

## 最小合格示例（片段）

```json
{"hypotheses": [{"id": "H1", "statement": "…浓度依赖性升高…", "falsifiable_by": "…差值 <5 个百分点",
                 "basis": "SRC-2"}],
 "variables": [{"name": "…", "role": "independent", "operational_definition": "…",
                "measurement": "…", "unit": "µg/mL", "range": "0, 25, 50"}],
 "controls": [{"id": "CT1", "type": "vehicle", "description": "…", "excludes": "溶剂/载体效应"}],
 "parameters": {"…": 0}, "parameter_sources": {"…": "equipment_manual（EQ-…）"},
 "steps": [{"id": "S1", "name": "…", "duration_days": 1, "depends_on": [], "equipment_id": "EQ-INC",
            "criterion": "…"}],
 "decision_criteria": [{"id": "D1", "hypothesis_id": "H1", "endpoint": "…", "analysis": "…",
                        "success_criterion": "…", "failure_criterion": "…"}],
 "risks": [{"id": "R1", "risk": "…", "trigger": "…", "alternative": "…", "severity": "medium"}],
 "confirmations": [{"id": "C1", "topic": "safety_ethics", "question": "…", "why": "…",
                    "owner": "…", "status": "open"}]}
```
