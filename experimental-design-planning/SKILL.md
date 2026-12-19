---
name: experimental-design-planning
description: 把研究目标、资源/价格/预约/伦理契约与有限参数域变成可执行、可复核的实验方案设计：写清可检验问题与可证否假设、自变量/因变量/控制变量与随机化/盲法、对照与重复、步骤与参数；对多个候选方案确定性重算预算、关键路径工期（含采购/设备预约/伦理审批）、样本量与两组功效、参数域与必需验证；给出可行/有条件可行/不可行判定、推荐方案、判读标准、风险与异常处置、安全边界与确认项。适用于「帮我设计/比较实验方案」「这个方案预算和工期够吗、样本量够不够」「哪个候选方案更可行」「参数不能超限、必需验证要过」「实验安全/伦理要确认什么」等请求。输出 design_report.md、design_plan.json、comparison.json、calculations.json、risks.json、confirmations.json、evidence.json、checklist.json 与符合 output_contract 的 result.json。
---

# 实验方案设计：提出方案，也说明依据和风险

把研究目标 + 候选方案（通常 3 个版本）+ 资源/价格/预约/伦理契约 + 有限参数域 + 必需验证，
变成一份**能执行、能重算、能复核**的实验设计：先说清可检验问题/可证否假设与变量-对照结构，
再对每个候选方案重算预算/工期/样本/功效/参数/验证，按透明规则判 `feasible`/`conditionally_feasible`/
`infeasible`，推荐一个并写清前置条件、执行步骤、判读标准、风险与异常处置、安全边界和需人工确认项。

## 何时使用

- 「帮我设计这个实验，或比较这几个候选方案」「预算/工期/样本量/功效够不够」「哪些参数超了域」
  「必需验证过不过」「推荐哪个版本、依赖什么条件」「风险和安全审批是什么」。
- 输入：`/input/case.json`（研究目标、候选方案 v1/v2/v3、资源/价格/预约/伦理契约、参数有限域、
  必需验证、`design_requirements`、`output_contract` 等）、`/input/task.md`、`/input` 下的协议/设备清单/
  报价单/审批表单/SOP（PDF/DOCX/TXT/CSV/JSON…）。
- **不适用**：实际执行实验、采集/分析数据、最终伦理/安全合规裁定（只指出需哪级审批与材料并列为确认项）；
  编造价格/货期/审批周期/参数上限；把计划写成已完成结果。

## 不可违反的规则

1. **只认输入里的数字**：价格、数量、货期、预算、起止日期、预约等待、审批周期、样本可得量、参数上下限、
   效应量/α/功效必须来自输入或 `design_requirements`；输入没有的写缺失/待确认（`missing_info`/
   `confirmations`），不编造、不默认（脚本对缺失的 qty/price 记 `incomplete_items` 而不是按 0/1 处理）。
2. **没写 ≠ 满足**：设备状态、审批状态、参数值、样本来源未写明 → 条件/未知，不假定可用；契约里没有的
   设备记 `not_in_contract` → 条件。
3. **重算优先**：预算、工期、样本量、功效、参数域、必需验证由 `design_calc.py` 重算；评审判定必须与
   `calculations.json` 一致。与之不同的判定必须写 `override_reason` + `evidence_refs`，否则 `E_VERDICT_CONFLICT`。
   推荐方案绝不能是重算 `infeasible` 的方案（`E_RECOMMEND_INFEASIBLE`）。
4. **区分阻断与条件**：超预算/超工期/样本不足/参数越界或未设/必需验证失败/必需设备缺失/高严重度风险
   无 fallback/对照不足（有 min_controls 时）/必需随机化缺失/伦理未启动或被拒 = 阻断；
   审批待批或未提及、外协/采购/预约等待、未定价条目、缺失信息待确认 = 条件。不要把有条件可行写成可行。
5. **设计要素齐全**：可检验问题、可证否假设（statement/null/alternative/falsification）、自变量（各≥2 水平）、
   因变量（指标+测量方式）、控制变量、随机化、盲法（不适用要写理由）、≥2 个不同角色的对照（含阴性/空白/
   基线类）、≥3 个可执行步骤、判读标准（指标/阈值/达到与未达到时动作）、≥2 条风险（触发/缓解/fallback，
   高严重度要有升级路径）、安全边界（hazards/safety_measures/requires_training/expert_confirmation）、
   确认项（伦理/设备/采购/安全/专家，写清谁确认）。
6. **证据可回链**：设计输入与评审里的每个 `source_ref`（`case.json#路径`、`bNNNN`、`bNNNN#逐字引文`、
   `文件#定位`）必须可解析（`E_INPUT_REF`/`E_REVIEW_REF`）；参数/结论依据引原文；不伪造引用。
7. **区分方案版本与推荐条件**：逐一评估每个候选；推荐方案只能是 `feasible` 或 `conditionally_feasible`；
   若是 conditionally，`confirmations[]` 必须覆盖每个条件（`E_CONFIRM_MISSING`）；比较矩阵必须覆盖全部候选。
8. **不把建议写成批准**：伦理/安全/设备/采购/专家确认项写 `status`（needed/pending/obtained），
   不写「已批准」除非输入有据；`missing_info` 与 `limitations` 必填。
9. **自定义验证有出处**：`design_calc.py` 不认识的必需验证规则（如本地规则 `assessor_blinding`）必须在
   `design_review.custom_validation[]` 给出 `rule_id/pass/actual/note/source_ref`；与重算矛盾会被拒。
10. **诚实状态**：缺材料/解析失败/缺参数/只评估了部分方案/未做专家确认，都写进 `missing_info`、
    `limitations`、`run_notes` 与报告；不提交预置答案；三个固定案例各自从真实输入运行。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 目录 | `/skills/weekly-skill`（`SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`、`/input/task.md`、`/input` 下协议/清单/报价/审批材料 |
| 工作目录 / 输出 | `/app/work` → `/app/output`；`result.json` 必含 `case_id` + `output_contract` 每个字段 + `status`/`summary`/… |
| 预算 | 64 次模型请求、900 秒、每次 16384 token；先产出可交付结果再迭代 |
| 资源限制 | 文本资源 ≤50 文件、单文件 ≤500KB、总计 ≤2MB、无符号链接；脚本仅用 Python 3 标准库 |
| 输出 | `design_report.md`、`design_plan.json`、`comparison.json`、`calculations.json`、`risks.json`、`confirmations.json`、`evidence.json`、`checklist.json`、`result.json`（按 `output_contract` 映射文件名） |
| 状态 | `ok`=门禁通过；`partial`=有交付但门禁未过/材料不全/部分完成；`failed`=无候选方案/材料不可用。由 `assemble_outputs.py` 填 |

## 工作流（按顺序执行，命令可直接复制）

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
```

### Step 0 — 环境与输入侦察

```bash
python3 "$SKILL/scripts/probe_env.py" --work "$W" --input "$I"
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/extract_docs.py" --input "$I" --work "$W"
```

记下：`CASE_ID`、`OUTPUT_CONTRACT`、`TABLE` 列表（路径/行数/列名）、`DRAFT containers`、`DRAFT budget/deadline/ethics`、
`EXTRACT_ERROR`。**完整读 `$I/task.md` 与 `$W/case_facts.txt`**（研究目标、候选方案、契约、必需验证常在这里
及文档里）。`extract_docs.py` 已生成 `$W/draft_design_input.json`（启发式）：候选方案可能在
`candidates`/`price_items`/`resources`/`parameter_domains`/`required_validation`，带 `_source_ref`。

### Step 1 — 规范化 `design_input.json`

复制草稿并按 `$SKILL/reference/design_input_schema.md`（模板 `$SKILL/templates/design_input.template.json`）
改成 `$W/design_input.json`：

- `objective`、`research_question`、`sources`（材料与 `source_ref`）；
- `candidates[]`：每个候选一行——`plan_id`、`label`、`source_ref`；`factors`/`conditions`、
  `replicates_per_group`、`blocks`、`parameters`（全部有限域参数）、`sample_availability`、
  `line_items`（qty/unit_price/lead_time_days/equipment_id）、`steps`（duration_days/wait_days/depends_on/
  equipment_id）、`control_groups`（role/n/separate）、`variables`、`risks`、`ethics`；
- `contracts`：`budget{limit,currency,overhead_rate}`、`deadline{start_date,end_date,max_days}`、
  `resources[{equipment_id,status,booking_wait_days,lead_time_days}]`、`ethics{required,status,approval_days}`；
- `parameter_domains[]`（`parameter` + `min`/`max` 或 `allowed`）、`required_validation[]`
  （`rule_id`+`kind`+`target`/`text`，支持的 `kind` 见 `reference/calculation_rules.md`）、
  `design_requirements`（`effect_size{delta,sd,groups}`、`alpha`、`power`、`dropout_rate`、`min_controls`）；
- `assumptions`、`missing_info`。
- **数字逐项从材料抄入并标 `source_ref`**；材料没有的留空并写进 `missing_info`，不要填默认值。

### Step 2 — 确定性重算

```bash
python3 "$SKILL/scripts/design_calc.py" --work "$W"
```

读 `$W/calculations.json` 与终端输出：每个方案 `checks.budget/timeline/samples/power/parameters/validations/
controls/ethics/equipment`、`blockers`、`conditions`、`verdict`。若数字与材料不符：先修 `design_input.json`
再重跑（不要改输出让它「通过」）。未知 `kind` 的规则显示 `manual` → 在 Step 3 的 `custom_validation` 里给出。

### Step 3 — 写 `design_review.json`

按 `$SKILL/reference/design_review_schema.md`（模板 `$SKILL/templates/design_review.template.json`）写：

- `objective`、`testable_question`、`hypothesis{statement,null,alternative,falsification}`；
- `variables{independent[],dependent[],controlled[],randomization,blinding[,blocking]}`；
- `controls[]`（≥2 个不同角色，含阴性/空白/基线类）；`recommended_plan`；`plan_verdicts[]`（每个候选一条，
  verdict 与重算一致；`infeasible` 写 `blocking_reasons`，`conditionally_feasible` 写 `conditions`）；
- `justification{why,tradeoffs[],comparison_matrix[]}`（矩阵覆盖全部候选）
- `steps[]`（推荐方案 ≥3 步：name/action/parameters）、`decision_criteria[]`（metric/threshold/action_if_met/
  action_if_not_met）；
- `risks[]`（≥2 条，plan_id/risk/severity/trigger/mitigation/fallback，高严重度写 escalation；推荐方案的高
  严重度风险必须有 fallback）、`safety{hazards,safety_measures,requires_training,expert_confirmation}`、
  `confirmations[]`（item/why/who/status；覆盖推荐方案全部 conditions、伦理、设备、采购、安全/专家）、
  `custom_validation[]`（重算 `manual` 的规则）、`missing_info[]`、`limitations[]`、`run_notes`。

### Step 4 — 校验门禁

```bash
python3 "$SKILL/scripts/validate_design.py" --work "$W"
```

必须 `RESULT: PASS`。常见错误与修法：

- `E_VERDICT_CONFLICT` → 按 `calculations.json` 的 verdict 改 `plan_verdicts`（或写 `override_reason`+证据）；
- `E_RECOMMEND_INFEASIBLE` → 换推荐方案（只能推荐 feasible/conditionally_feasible）或回 Step 1/2 改方案
  参数/预算/工期/样本；
- `E_VERDICTS` / `E_CONDITIONS` / `E_BLOCKING_REASONS` → 每候选一条判定；infeasible 写阻断理由，
  conditionally 写条件；
- `E_CONTROLS` / `E_VARIABLES` / `E_HYPOTHESIS` / `E_TESTABLE_Q` / `E_JUSTIFICATION` → 补齐设计要素与比较依据；
- `E_CONFIRM_MISSING` / `E_CONFIRM_ETHICS` / `E_CONFIRM_EQUIPMENT` → 在 `confirmations[]` 加对应条目
  （或在条目里写 `condition_code`），写清 who；
- `E_RISKS` → 补触发/缓解/fallback；高严重度风险要有 fallback/升级；推荐方案至少 1 条风险；
- `E_CUSTOM_MISSING` / `E_CUSTOM_CONFLICT` / `E_CUSTOM_FAIL` → 对 `manual` 规则给 `custom_validation`，
  且不要与重算结果矛盾；
- `E_INPUT_REF` / `E_REVIEW_REF` → 修 `source_ref` 为可解析路径/块号；
- `E_SAFETY` / `E_DECISION` / `E_STEPS` / `E_MATRIX` / `E_MISSING_INFO` / `E_LIMITATIONS` → 按字段说明补齐。

警告也要处理：`W_CANDIDATES_FEW`（少于 3 个候选）、`W_BLOCKER_MENTION`（阻断理由未提及重算 blocker）、
`W_OVERRIDE`（判定了 override）、`W_CONTROLS_POS`（无阳性/参比对照，需说明）。

### Step 5 — 组装交付

```bash
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

输出 `ASSEMBLE: PASS` 且 `STATUS: ok` 才算完成。检查：`ls -l "$O"`（9 个产物 + 按契约映射的文件）；
`result.json` 含 `case_id`、全部 `output_contract` 字段、`recommended_plan`/`recommended_verdict`、
`plan_verdicts`、`key_calculations`、`risks`、`confirmations`、`validation`；报告十一节齐全（摘要 →
目标与可检验问题 → 变量对照 → 候选对比 → 推荐方案步骤 → 预算/工期/样本/功效/验证 → 判读标准 →
风险与安全 → 确认项 → 依据与局限 → 运行与校验）。报告数字由脚本渲染，不要手改。

### Step 6 — 收尾与异常

| 情况 | 处置 |
|---|---|
| 候选方案 schema 与模板不同 | 在 `design_input.json` 中映射到标准字段并保留 `source_ref`；不要丢弃候选 |
| 契约缺预算/截止/样本可得/设备状态 | 对应字段留空 → 计算器标 `not_assessable` 并加条件；`confirmations/missing_info` 写明需确认 |
| 缺少 qty 或单价 | 不默认 1/0：`incomplete_items` 记录；总价标为不完整并加条件，要求报价确认 |
| 参数域未给 | 不臆造域；`required_validation` 里不写 `param_in_domain` 或写 `missing_info`；参数仍要在报告中列出 |
| 误差/效应量未给 | 不编造功效：`design_requirements` 无 `effect_size` 时 `power` 标 not computed；在 `limitations` 说明 |
| 必需验证 rule kind 未知 | 在 `custom_validation` 写 `pass/actual/note/source_ref`；与重算规则不矛盾 |
| 伦理/安全状态未写 | 记为 `not_mentioned` → 条件 + 确认项；不写「已批准」 |
| 文档解析失败/缺页 | `materials.json`/`doc_index.json` 记错误；`limitations` 写明；不编造其内容 |
| 候选全不可行 | 如实判定全部 infeasible，推荐改为「暂不推荐任何方案」并在 `design_review` 写明需改什么；不要硬推一个 infeasible |
| 材料全无 | `assemble` 输出 `status=failed` 的诚实包并写明原因；不虚构方案 |
| `output_contract` 字段未知 | `discover_input.py` 映射文件名；`assemble` 写文件并在 `result.json` 填每个字段（`CONTRACT:` 可见） |

### 效率建议（64 请求 / 900 秒）

- Step 0 三条命令各跑一次；读 `task.md` + `case_facts.txt`（候选/契约/域/验证通常已展开），长协议用
  `grep`/read 片段；
- 草稿 → `design_input.json`（1–2 次 write）→ `design_calc`（1 次）→ `design_review.json`（1–2 次 write）→
  `validate`（1 次，失败修 1–2 次）→ `assemble`（1 次）；
- 报告/JSON/`result.json` 全部由脚本生成，不要手写整份报告；
- 接近上限时先写「候选+契约+域+验证」的最小 `design_input` 与 1 个推荐方案的 `design_review` 跑通全链，
  `run_notes.partial=true` 与 `limitations` 写清未完成部分，再补。

## 本地自检

```bash
python3 "$SKILL/scripts/selfcheck.py" --work /tmp/design-selfcheck
```

自造合成案例（虚构小麦盐胁迫 × 内生菌接种温室析因实验：3 个候选方案、资源/价格/预约/伦理契约、5 个有限域
参数、10 条必需验证含 1 条本地自定义规则、效应量/功效要求）跑通 抽取→草稿→重算→门禁→组装，验证：
v1 因样本 42<48 与功效 0.34<0.80 不可行；v2 样本 156/200、预算 23394/60000、工期 46/90、功效 0.88≥0.80
→ 有条件可行（伦理待批+外协设备预约）；v3 因预算 96306>60000、光照超域、伦理未启动、样本不足、对照不足
不可行。并测 22 个负例（判定矛盾、推荐不可行、仅 1 个对照、高风险无 fallback、缺零假设、缺自变量、
坏引用、自定义验证矛盾/缺失、缺伦理确认、缺安全、判读缺动作、步骤太少、缺判定、条件为空、矩阵缺候选、
缺 missing_info、推荐方案无风险、危害无专家确认、改价/改参数后重算变不可行）与缺输入时的诚实降级。
预期 `RESULT: PASS (83/83 checks)`。示例见 `examples/`（`case_id=SELF-DESIGN-01`，合成示例，非正式答案）。

## 文件分工

| 路径 | 作用 |
|---|---|
| `scripts/probe_env.py` | Python/PDF/DOCX 路线与 `/input` 清单 |
| `scripts/discover_input.py` | `case_id`、`output_contract` → 文件名映射、材料 |
| `scripts/extract_docs.py` | 材料切块 `[bNNNN]`；case.json facts/tables；`draft_design_input.json`（候选/契约/域/验证/资源/报价的启发式容器） |
| `scripts/design_calc.py` | 确定性算术：预算、关键路径工期（采购/预约/伦理）、样本量、两组功效、参数域、必需验证、对照/风险/设备，verdict/blockers/conditions |
| `scripts/validate_design.py` | 门禁：判定 vs 重算、设计要素、对照、步骤/判读、风险/安全、确认项、自定义验证、引用、缺失/局限 |
| `scripts/assemble_outputs.py` | 渲染十一节报告 + 8 个 JSON + `result.json`（按契约写文件） |
| `scripts/common.py` | IO、规范化、文档块提取、引用解析（纯 stdlib） |
| `scripts/selfcheck.py` | 合成案例端到端 + 20 负例 + 缺失输入降级 + 重算确定性 |
| `reference/design_input_schema.md` | `design_input.json` 字段与映射方法 |
| `reference/design_review_schema.md` | `design_review.json` 字段、判定/条件/确认项规则 |
| `reference/calculation_rules.md` | 预算/工期/样本/功效公式、必需验证 kind、verdict 规则 |
| `reference/checklist.md` | 交付前自查清单 |
| `templates/*.json` | 设计输入与评审模板 |
| `examples/` | 合成案例与示例输出（非正式答案） |

## 限制

- `design_calc.py` 按 `design_input.json` 的标准结构重算；隐藏案例 schema 不同，需要 Agent 正确映射并保留
  `source_ref`。映射错误会传导到重算，必须回材料核对后再下结论。
- 工期模型是保守近似：步骤关键路径 + max(采购货期) + max(设备预约等待) + 伦理审批周期（假设并行）；
  若输入有更细日历/资源排他约束，在 `steps`/`assumptions` 中体现并注明假设（`booking_wait_days_sum`
  也在输出中给出供敏感性检查）。
- 功效按两组均值比较（双侧、正态近似、可选脱落校正）；其他设计（多组 ANOVA、比例、整群、重复测量）
  需用 `custom_validation` 或 `limitations` 说明，不假装已算。
- 不执行实验、不做伦理/安全最终裁定；不联网；不换算币种（混币种时提示）。
- 数值/参数/审批状态未给时一律按缺失/条件处理，不替用户填默认。
