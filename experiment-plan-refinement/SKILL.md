---
name: experiment-plan-refinement
description: 从研究目标与组织方资源/价格/排期合同、有限参数域和必需验证出发，比较多个带版本的候选实验方案，重算成本/工期/样本/参数域/设备量程，生成并优化一份可排期、可执行的实验方案（假设与变量、对照、设备材料、时间成本、参数范围、风险与异常、判读标准、人工确认项），并保留版本判定与逐项优化记录；适用于实验方案生成、方案优化/迭代、候选方案比选、实验设计可执行性细化（experimental plan generation and refinement, revise a lab protocol, compare candidate plans, resource-constrained experimental design）。
---

# 实验方案生成与优化：把研究目标落成能排期、能执行、能复核的方案

给定研究目标 + organizer 的资源/价格/排期合同 + 有限参数域 + 必需验证 + 3 个带版本的候选方案，
本 Skill 的产出不是"看起来完整"的通用流程，而是一份**六类要素齐全、每个数字都能重算、每个
假设都能证否、每条风险都有触发判据与备选路径**的最终方案，以及**为什么选它、相对候选改了什么**
的版本记录。做法分两段：先用 `recompute.py` 把所有候选变成确定性的数字（成本、工期、样本、
参数域、设备量程、必需验证），再让手写的 `final_plan.json` 与 `revisions.json` 通过硬门禁。

## 何时使用

- 输入包含 `case.json`（研究目标 `objective`、`candidate_plans`/`plans` 带版本的候选、`resource_contracts`、
  `price_contracts`、`budget`、`deadline`、`parameter_domains`、`required_validation`、`sources`）
  与 `task.md`、材料（协议、报告等）。
- 要求「生成/优化/迭代实验方案」「比较候选方案」「给出可执行方案与依据、风险、确认项」。
- 英译触发词：generate and refine an experimental plan, revise a protocol under resource constraints,
  compare versioned candidate plans, plan with finite parameter domains and required validation.
- **不要用**：只做可行性审查/审查表而不产出方案（那是姐妹 Skill experiment-plan-feasibility）；
  实验执行、数据分析、文献综述、论文写作；替代安全/伦理审查（本 Skill 只把未确认事项列为确认项）。

## 不变量（任何一步都不能破）

1. **数值只来自输入**：成本/工期/样本/参数值/阈值只来自 `case.json` 合同、候选计划字段或材料原文；
   重算由 `recompute.py` 做。材料未报告的不补写；买不到/排不上的设备写确认项，不写成"已具备"。
2. **候选版本要逐版判定**：`revisions.json` 给每个候选版本（P1/P2/P3…）一个与重算一致的 verdict
   （viable/recommended/conditional/rejected）与理由；推荐版本必须无硬约束失败。
3. **最终方案相对候选的每处改动都要有理由**：`refinements` 逐项写 `field/from/to/reason/evidence`；
   改了参数/样本/物料数量却不记录 ⇒ `E_UNDOCUMENTED_REFINEMENT`。
4. **六类要素齐全**：假设与变量、对照组、设备材料、时间成本、参数范围、风险和异常；另有
   **判读标准**（成功/失败判据）与**人工确认项**（安全/伦理、设备、专家至少各一项）。
5. **指标是计划不是结果**：所有判读标准写成未来评估（"若…则…"），不写"已达到/保证"；
   未确认事项保持 `open`；`accepted_deviations` 只用于确实无法避免的偏差并给出理由与替代路径。
6. **交付真实产物**：`experimental_plan.md`（可执行方案）+ `plan.json` + `calculations.json` +
   `revisions.json` + `result.json`（含 `case_id` 与 `output_contract` 每个字段）；`validate_plan.py`
   必须 `PASS` 才组装。

## 运行契约（以 `/input/case.json` 为准）

- Skill 挂载 `/skills/weekly-skill`；输入 `/input`（`case.json`、`task.md`、来源材料）；工作目录
  `/app/work`；输出 `/app/output`。
- 输入字段（本 family 公开修订说明：`generate_and_revise_plan`，真实科学来源 + organizer 前瞻性
  资源/价格/排期合同 + 每 case 3 个带版本候选 + 有限参数域 + 真实算术 + 必需验证）：
  `objective`、`sources`、`resource_contracts`、`price_contracts`、`budget`、`deadline`、
  `parameter_domains`、`required_validation`、`candidate_plans`/`plans`、`output_contract`；
  候选里通常有 `plan_id`/`version`/`parameters`/`samples`/`line_items`/`steps`/`risks`/`ethics`。
- 输出（`/app/output`）：`experimental_plan.md`、`plan.json`、`calculations.json`、`revisions.json`、
  `risks.json`、`confirmations.json`、`evidence.json`、`audit_report.md`、`validation.json`、
  `change_log.json`、`result.json`。
- 预算：64 次模型请求、900 秒；资源 ≤50 个 UTF-8 文本文件、单文件 ≤500KB、总计 ≤2MB。
- 依赖：Python 3 标准库（PDF 文本抽取用 `pdftotext`/PyMuPDF/pypdf/pdfplumber → 内置 `pdf_text.py`
  回退）。不联网。

## 工作流（按顺序执行，不要跳步）

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output
mkdir -p "$W" "$O"
```

### Step 0 — 环境探测

```bash
python3 "$SKILL/scripts/probe_env.py" --work "$W"
```

### Step 1 — 读 case 与材料

```bash
python3 "$SKILL/scripts/read_case.py" --input /input --work "$W"
```

- 写 `$W/case_brief.json`（`objective`、`plan_keys`、`contract_keys`、`counts`、`sources`、
  `output_contract`）与 `$W/materials/`（PDF/DOCX/JSON/CSV/TXT 抽取文本）。
- **通读 `/input/task.md`、`case_brief.json` 与材料**。若 `counts` 为 0（字段名不同），看
  `case_brief.plan_keys`/`contract_keys` 与 `$W/case.json` 的实际键名，必要时在
  `extract_plan.py` 的候选键列表里补上并重跑；`read_case.py` 已兼容常见别名。

### Step 2 — 归一 contracts 与候选版本

```bash
python3 "$SKILL/scripts/extract_plan.py" --work "$W"
```

- `$W/contracts.json`：`resources`（设备 id/状态/预约等待/量程 `max_*`/`min_*`）、`price_contracts`
  （条目/规格/单价/货期/库存）、`budget`（上限/币种）、`deadline`（起止日期/窗口天数）、
  `parameter_domains`（min/max 或 allowed）、`required_validation`（规则 id/类型/限值/参数）、
  `sources`（来源 id/标题/路径）。
- `$W/plans.json`：每个候选 `{plan_id, version, parameters, samples, line_items, steps, risks,
  ethics, controls, hypotheses, variables, decision_criteria}` + `source_ref`；`version_diffs.json`
  给相邻版本逐字段差异（用于写版本记录）。
- 读输出摘要，确认：候选数（通常 3）、预算、窗口天数、域、规则。**缺字段/单位冲突/日期无法解析
  会在 `notes` 里**；按 task.md 与材料核对，必要时手改 `contracts.json`/`plans.json` 后重跑 Step 3。

### Step 3 — 确定性重算全部候选

```bash
python3 "$SKILL/scripts/recompute.py" --work "$W"
```

读 `$W/calculations.json` 的 `candidates.<P>`：
- `cost_total`（=Σ qty×**合同**单价）、`items`（含 `price_mismatch`/货期）、`budget_within`；
- `duration_days` = 关键路径(+显式 start/end) + max(物料最大货期, 审批周期) + 最大设备预约等待
  （`duration_formula` 与各分量都写出）；
- `critical_path_days`（depends_on DAG 最长路）、`lead_time_max_days`、`booking_wait_days`、
  `approval_lead_days`；
- `samples`（required/available/shortage）；`domain_checks`（每个参数在域内？）；
  `capability_checks`（设备 `max_*/min_*` 对参数，如 `EQ-CENT max_rpm 15000`）；
- `negatives`（硬约束违背：`budget_exceeded`/`duration_exceeded`/`samples_shortage`/
  `param_out_of_domain`/`param_missing`/`equipment_limit_exceeded`/`equipment_unavailable`/
  `ethics_unaddressed`）、`conditions`（需确认项：审批 pending、外协/采购设备、状态未知）；
- `validation_results`（每条必需验证 `passed` true/false/**null=无法自动判定**）、
  `failed_validations`、`unverified_validations`、`viable`。
- 推荐顺序：优先 `viable` 且成本/工期余量足、条件少的候选；否决的候选在
  `revisions.json` 里引用这些重算数字（`calc:candidates.P1.negatives` 等）。

### Step 4 — 写最终方案 `$W/final_plan.json`

按 `templates/final_plan.template.json` 与 `reference/plan_schema.md`。至少包含：

- `plan_id`、`title`、`based_on`（候选 plan_id）、`origin`、`objective`、`status`
  （`ready_with_confirmations`/`ready`/`partial`）、`boundary_statement`；
- `hypotheses[]`：`id`、`statement`（可检验）、`falsifiable_by`（什么结果会证否）、`basis`
  （锚点：`case.json#…`/`calc:…`/`SRC-1`/材料路径）；
- `variables[]`：`name`、`role`（independent/dependent/confounder/control）、
  `operational_definition`、`measurement`、`unit`、`range`；
- `controls[]`（≥2，类型 blank/positive/negative/vehicle/dose_gradient…，每个 `excludes`）；
- `parameters`（覆盖全部 domain 参数；不适用者放 `not_applicable_parameters` 并写理由）、
  `parameter_sources`（每个参数写来源类别：equipment_manual/literature/pilot/contract/协议）；
- `steps[]`（≥3：`id`、`name`、`duration_days`、`depends_on`、`equipment_id`、`criterion`
  或 `outputs`）；`samples`（required/available/unit）；`line_items`（用合同单价）；
- `decision_criteria[]`（每条假设至少 1 条：`endpoint`、`analysis`、`success_criterion`、
  `failure_criterion`）；
- `risks[]`（≥3：`risk`、`trigger`、`alternative`、`severity`）；
- `confirmations[]`（≥3：安全/伦理、设备可用性、专家各至少一项；`question`、`why`、`owner`、
  `status:"open"`）；
- 可选：`assumptions`、`uncertainties`、`accepted_deviations`、`manual_validations`。
- **数字必须与重算一致**：建议直接在候选的 `parameters`/`samples`/`line_items`/`steps` 上复制修改，
  不要手算覆盖 `cost_total`/`duration_days`（写了就必须等于重算值）。

### Step 5 — 写版本与优化记录 `$W/revisions.json`

按 `templates/revisions.template.json`：

```json
{"versions": [{"plan_id": "P1", "version": "v1", "verdict": "rejected",
               "reasons": ["…"], "constraint_failures": ["param_out_of_domain:centrifuge_rpm", "…"],
               "evidence": "calc:candidates.P1.negatives"}, …],
 "recommended": "P2",
 "refinements": [{"field": "parameters.seeding_density_per_well", "from": 10000, "to": 8000,
                  "reason": "…", "evidence": "SRC-1"}],
 "notes": "…"}
```

- 每个候选都要有 verdict 与 reasons；`viable/recommended/conditional` 不得用在重算仍有
  negatives/failed validations 的候选上（`E_REVISION_CONTRADICTS_CALC`）。
- `recommended` 必须是可行候选；最终方案的 `based_on` 通常等于它。
- 最终方案相对 `based_on` 的每个改动（parameters/samples/line_items qty）都要在 `refinements`
  里出现，且 `from`/`to` 与实际一致；无改动时用 `no_change_reason` 或空 refinements 说明。

### Step 6 — 重算最终方案 + 校验（循环到 PASS）

```bash
python3 "$SKILL/scripts/recompute.py" --work "$W"      # 每次改 final_plan 后都要重跑
python3 "$SKILL/scripts/validate_plan.py" --work "$W"
```

`validate_plan.py` 检查：目标、假设（可证否 + basis 可解析）、变量（角色/操作定义/单位/范围）、
对照（≥2、每项 excludes、非只有空白）、参数（域内 + parameter_sources）、步骤（≥3/时长/DAG/判读）、
样本、成本与合同价（`E_PRICE_MISMATCH`）、判读标准、风险（≥3/trigger/alternative）、确认项
（≥3 且含安全伦理+设备+专家）、必需验证与 negatives（需 `accepted_deviations` 或 `manual_validations`）、
版本判定与重算一致、refinements 完整、锚点可解析（`case.json#路径`/`calc:路径`/来源 id/材料路径，
给 `quote` 时须为原文）。写 `validation.json`、`evidence.json`、`audit_report.md`。按 violations
修复后重跑，**直到 `VALIDATION PASS`**。

| 码 | 含义 | 修法 |
|---|---|---|
| `E_PLAN_MISSING` / `E_REVISIONS_MISSING` | 未写最终方案/版本记录 | 按 Step 4/5 写 JSON（先跑 extract_plan/recompute） |
| `E_OBJECTIVE_THIN` / `E_BAD_BASED_ON` | 目标过短 / based_on 非候选 | 补 objective；based_on 用候选 plan_id |
| `E_HYPOTHESIS_*` | 假设缺可证否/依据/太短 | 补 `falsifiable_by` 与可解析 `basis` |
| `E_VAR_*` / `E_NO_*_VAR` | 变量字段不全/缺角色 | 补 operational_definition/measurement/unit/range；含自变量、因变量、混杂 |
| `E_CONTROLS_TOO_FEW` / `E_CONTROL_*` | 对照不足/缺 excludes/类型不对 | ≥2 种对照，每项写 `excludes`；建议加阳性/溶剂/dose_gradient |
| `E_PARAM_MISSING` / `E_PARAM_NO_SOURCE` | 参数缺值/缺来源 | 覆盖 domain 参数并写 `parameter_sources`；不适用者放 `not_applicable_parameters` |
| `E_STEP_*` | 步骤缺时长/依赖不存在/缺判读 | 补 duration_days/criterion/outputs；修正 depends_on |
| `E_SAMPLES_*` | 样本不足/缺字段 | 改 required≤available 或写 accepted_deviations（需 justification）；补 unit |
| `E_PRICE_MISMATCH` | 物料单价与合同不一致 | 把 line_items 的 unit_price 改为合同价（recompute 以合同价为准） |
| `E_DECLARED_MISMATCH` | 手写 cost/duration 与重算不符 | 删掉手写合计或改成重算值 |
| `E_NEGATIVE_CONSTRAINT` / `E_VALIDATION_FAILED` | 最终方案仍有硬约束失败 | 换可行候选/调参数到域内/补样本；确实不可避免再写 `accepted_deviations`（justification+alternative） |
| `E_VALIDATION_UNVERIFIED` | 必需验证无法自动求值 | 在 `manual_validations` 写 `{id, method, result:"pass", evidence}`（附可核验方法） |
| `E_DC_*` | 判读标准缺 endpoint/成功失败判据 | 每条假设至少 1 条含 success_criterion 与 failure_criterion 的标准 |
| `E_RISKS_TOO_FEW` / `E_RISK_*` | 风险不足/缺触发/缺备选 | ≥3 条，每条 trigger + alternative + severity |
| `E_CONFIRMATIONS_TOO_FEW` / `E_CONF_*` | 确认项不足/缺类别/状态不对 | ≥3 且含安全伦理+设备+专家；status 保持 open |
| `E_SIX_ELEMENTS_MISSING` | 六类要素不全 | 按 details 补 |
| `E_REVISION_*` / `E_RECOMMENDED_*` | 版本判定缺失/与重算矛盾/推荐不可行 | 每个候选给 verdict+reasons；推荐 viable 候选；证据用 `calc:` |
| `E_UNDOCUMENTED_REFINEMENT` / `E_REFINEMENT_*` | 改了未记录/记录不符/缺理由/证据 | 每个改动写 `field/from/to/reason/evidence` |
| `E_UNKNOWN_ANCHOR` / `E_QUOTE_NOT_IN_SOURCE` / `E_TOO_FEW_ANCHORS` | 锚点解析失败/引文不符/锚点太少 | 用 `case.json#…`、`calc:…`、来源 id 或材料路径；≥3 个可解析锚点 |

### Step 7 — 组装交付

```bash
python3 "$SKILL/scripts/assemble.py" --work "$W" --output "$O"
```

- 仅当 `validation.status == "PASS"` 且 `final_plan.json`/`revisions.json`/`calculations.json`
  自校验后未改动时才组装（否则报错，回到 Step 6）。
- 写 11 个文件（见运行契约）；`experimental_plan.md` 是把假设/变量/对照/参数/步骤/成本/判读标准/
  风险/确认项/核验/版本比较拼在一起的可执行方案；`result.json` 含 `case_id` 与合同字段。
- 补充修改记录：在 `$W/change_log_extra.json` 写 `{"edits":[…],"unresolved":[…],"assumptions":[…]}` 后重跑。

### Step 8 — 最终自检（30 秒）

1. `validation.json` 是 `PASS` 且 hashes 与组装一致；
2. `experimental_plan.md` 的 12 节齐全、数字与 `calculations.json` 一致；
3. `result.json` 有 `case_id` 与 `output_contract` 全部键；
4. `confirmations.json` / `change_log.json` 的 open 项与 unresolved 对得上；
5. 没有把未确认的安全/伦理/设备/专家事项写成已具备事实。

## 输出契约（`/app/output`）

| 文件 | 内容 |
|---|---|
| `experimental_plan.md` | 可执行实验方案（12 节：目标→假设→变量→对照→参数→步骤→样本成本→判读→风险→确认→核验→版本比较→来源） |
| `plan.json` | 最终方案 + 重算摘要（成本/工期分量/样本/negatives/验证结果） |
| `calculations.json` | 全部候选与最终方案的确定性重算（成本明细、关键路径、货期/等待/审批、域检查、量程检查、规则求值） |
| `revisions.json` | 版本判定、refinements、相邻版本差异、候选重算对照 |
| `risks.json` / `confirmations.json` | 风险（trigger+alternative）/ 人工确认项（open） |
| `evidence.json` | 锚点解析（case.json#/calc:/来源 id）与合同/来源定位 |
| `audit_report.md` | 版本对照表、必需验证表、检查项、violations/warnings |
| `validation.json` | 机器可读校验结果（含 six_elements、stats、inputs_sha256） |
| `change_log.json` | 生成/修改动作、人工确认项、未解决问题、假设 |
| `result.json` | `case_id` + `output_contract` 每个字段 + summary + deliverables + uncertainty |

`result.json` 字段映射：`case_id` 原样；键名含 plan/experimental/protocol/deliverable/main →
`experimental_plan.md`；含 risk/basis → `risks.json`；含 confirm/human → `confirmations.json`；
含 evidence/source/trace → `evidence.json`；含 revision/refine/version → `revisions.json`；
含 calcul/cost/budget/time/schedule/validation → `calculations.json`；含 change/log → `change_log.json`；
含 audit → `audit_report.md`；其余 → `experimental_plan.md`。可在 `$W/attachments.json` 覆盖。

## 异常处理

| 情况 | 处置 |
|---|---|
| 字段名与假设不同 | 看 `case_brief.json` 的 `plan_keys`/`contract_keys` 与 `case.json`；必要时补 `extract_plan.py` 的键别名并重跑 Step 2 |
| 候选计划缺参数/样本/物料/步骤 | `extract_plan.py` 保留空值与 `notes`；方案中必须补齐或写 `not_applicable_parameters`/确认项，不能编造合同数值 |
| 必需验证类型无法自动判定（`passed:null`） | 在 `final_plan.manual_validations` 写 `{id, method, result:"pass", evidence}`；或把未知类型补进 `recompute.evaluate_rules` |
| 参数域与设备量程冲突（域内但超设备上限） | 取更严者；方案参数须同时满足 domain 与设备 `max_*/min_*`，并在 `parameter_sources` 写明依据；无可行值 → 换候选或列确认项 |
| deadline 是日期而非天数 | `extract_plan` 按含首尾计算 `window_days`；无法解析时看 `notes`，手填 `contracts.deadline.window_days` 后重跑 |
| 币种/单位不统一 | 不换算，按合同币种；单位以合同为准；冲突写入 `notes` 与 `change_log.unresolved` |
| 设备不在资源合同里 | `recompute` 记 `not_in_contract` 并提示；方案应换设备或列为确认项（不能写成已具备） |
| 物料无价格合同匹配 | 用计划内单价并告警 `W_UNCONTRACTED_ITEM`；在方案中说明 |
| 所有候选都不可行 | 选最接近者并 `accepted_deviations`（justification+alternative）或 `status:"partial"`，在 `change_log.unresolved` 写清；不得伪造可行性 |
| 时间/请求预算紧 | 先保证：`final_plan`（六要素+判读标准+确认项）→ `revisions` → recompute → validate PASS → assemble |
| PDF 材料抽不出 | `probe_env` 查后端；用 harness PDF/OCR 工具把文本存 `work/materials_extra/*.txt`（锚点用 `source:` 或材料路径并给逐字 `quote`） |

## 可复用与维护

- 规则集中在 `reference/`（六要素、schema、合同算术、质量清单）；模板在 `templates/`；
  合成自检在 `examples/synthetic_case/`（自造 LDH 实验 case，**非隐藏案例**），
  `examples/example_output/` 为自检产物（**示例**，不是预置答案）。
- 换 case 只换 `/input`；脚本无案例硬编码。改规则后跑
  `python3 scripts/selfcheck.py --work <work>` 应保持 `RESULT: PASS (43/43 checks)`。
- 公开仓库目录见 `GITHUB_URL.txt`。版本 v1.0（与本包脚本/文档一致）。

## 已知限制

- 工期是**保守下界**（关键路径 + max(货期,审批) + 最大设备等待），不是日历级多设备排程；
  若输入提供显式 start/end 天则按显式计算。
- 成本以合同单价为准（不使用计划内不一致的报价，会报 `E_PRICE_MISMATCH`）；不含未提供的费用
  （人工、场地），这些只在 `notes` 说明。
- 规则求值覆盖常见类型与通用 `parameter+operator+limit`；未知类型必须人工核验
  （`manual_validations`），不会默认判通过。
- 对照/变量/假设/判读标准的科学质量仍需作者与专家确认；本 Skill 保证的是结构完整、数字可重算、
  依据可定位、未确认项不越界。
- 隐藏 3 个案例的字段名、单位、规则类型未见过：本包按公开修订说明设计并用合成案例验证，
  **未在隐藏案例上运行**。
