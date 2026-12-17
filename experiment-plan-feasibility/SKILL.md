---
name: experiment-plan-feasibility-review
description: 在设备、材料、时间、样本、参数、伦理与安全约束下审查实验方案（含多个版本）的可行性：把研究目标转成假设/变量/对照，逐一对照资源清单、价格/排期契约、参数有限域与必需验证，重算预算/工期/样本并给出「可行/有条件可行/不可行」判定、逐条证据、风险与异常处置和待确认项。适用于「评估这个实验方案能不能开工/预算和排期够不够/设备材料到位吗/方案版本对比/伦理与安全审批路径」等请求；输出 feasibility_report.md、plan.json、findings.json、risks.json、calculations.json 与符合 output_contract 的 result.json。
---

# 实验方案可行性评估：提出方案，也说明依据和风险

把一个或几个候选实验方案变成**可执行、可复核的可行性结论**：每个约束都落到方案的具体
章节、参数和清单行；所有数字来自输入契约并能重算；方案没写的当作缺失而不是满足；
推荐版本写清条件、风险处置和需要别人确认的事项。

## 何时使用

- 「这个实验方案可行吗」「预算/工期/样本/设备够不够」「哪个方案版本更好」「伦理/安全
  审批要多久」「帮我核对设备清单与方案」「建议方案并说明风险」。
- 输入：`/input/case.json`（研究目标、候选方案（可能多个版本）、资源/价格/排期契约、
  参数有限域、必需验证、`output_contract` 等）与 `/input/task.md`，以及 `/input` 下的
  协议/设备清单/采购记录/SOP/审批表单（PDF/DOCX/TXT/JSON/CSV 等）。

**不适用**：实际执行实验、数据分析、文献综述、论文写作；伦理/安全的最终合规裁定
（只指出需要哪级审批与材料并列为确认项）；不做与方案无关的领域知识扩展。

## 不可违反的规则

1. **只认输入里的数字**：价格、货期、预算、日期、预约等待、产能、样本量、参数上限必须
   来自输入材料/契约；输入没有的写待确认，不编造、不默认。
2. **没写 ≠ 满足**：设备状态、审批状态、参数上限、等待天数、样本来源未写明时，记为
   缺失/待确认（`missing_info`/`confirmations`/`unverifiable`）。
3. **重算优先**：预算、工期、样本、参数范围、必需验证由 `calc_checks.py` 重算；审查结论与
   重算一致（不一致必须写 `override_reason` 并给出证据）。
4. **版本全覆盖**：输入给几个候选版本就逐版本判定；推荐版本只能是重算的 `feasible` 或
   `conditionally_feasible`，并写清前置条件；不要把有条件可行写成可行。
5. **区分阻断与条件**：超预算/超工期/样本不足/参数越界/必需设备缺失/必需验证失败/
   高严重度风险无 fallback/审批赶不上 = 阻断（infeasible）；审批待批、外协/采购在途、
   缺失信息待确认 = 条件（conditionally_feasible）。
6. **逐条可复核**：每条 finding 必须有 `evidence.source_ref`（`case.json#路径` 或
   `文件#块号`，可解析）、`why`（依据）和可执行的 `suggestion`（改参数/采购/预约/确认/
   换版本/重算）；有计算的写公式+输入+结果+限值。
7. **风险可执行**：每个风险有触发条件、缓解措施、降级/替代路径、升级/负责人；
   高严重度缺 fallback 不算通过。
8. **七类约束全覆盖留痕**：假设与变量、对照、设备与材料、时间与成本、参数范围、
   风险与异常、伦理与安全——每类在 `checklist.json` 与 `seven_constraints` 有记录
   （含 `covered/gap/unknown/not_applicable`）。
9. **诚实状态**：缺页/缺参数/设备不明/伦理未定/方案自相矛盾/超长文档，都在
   `missing_info`、`confirmations`、`limitations` 与 `run_notes.json` 写清；没读到的
   不写“已核对”。
10. **不预置答案、不提交**：3 个固定案例各自从真实输入运行；只交 `/app/output`。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 目录 | `/skills/weekly-skill`（含 `SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`（研究目标、候选方案版本、资源/价格/排期契约、参数域、必需验证、`output_contract`）、`/input/task.md`、`/input` 下材料（PDF/DOCX/TXT/JSON/CSV…） |
| 工作目录 | `/app/work` |
| 输出目录 | `/app/output` |
| 预算 | 64 次模型请求、900 秒、每次 16384 token；先出可交付结果再迭代 |
| 资源限制 | 文本资源 ≤50 文件、单文件 ≤500KB、总计 ≤2MB、无符号链接；仅用 Python 3 标准库 |
| 输出 | `feasibility_report.md`（= `review_report.md`）、`findings.json`、`plan.json`、`risks.json`、`calculations.json`、`evidence.json`、`checklist.json`、`result.json`；按 `output_contract` 映射文件名 |
| result.json | **必含 `case_id` + `output_contract` 每个字段**（值为相对路径），另含 `status`、`summary`、`recommended_plan`、`plan_verdicts`、`seven_constraints`、`finding_items`、`plan`、`risks`、`confirmations`、`missing_info`、`limitations`、`sources`、`run` |
| 状态 | `ok`（材料可读且已产出审查）｜`partial`（有发现但材料/覆盖不完整）｜`failed`（无材料可读）。由 `assemble_outputs.py` 填写，不手改 |

脚本只依赖 Python 3 标准库（PDF 优先 `pdftotext`/PyMuPDF/pdfplumber/pypdf，缺失时内置回退；
DOCX 用 zip+XML）。

## 工作流（按顺序执行，命令可直接复制）

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
```

### Step 0 — 环境与输入侦察（1–2 步）

```bash
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
```

- 记下 `PDF_ROUTE`/`OCR_ROUTE`、`CASE_ID`、`MATERIAL_FILES`、`OUTPUT_CONTRACT`。
- 完整读 `$I/task.md`（每案的检查重点/必须验证项往往写在这里）。

### Step 1 — 抽取全部材料

```bash
python3 "$SKILL/scripts/extract_docs.py" --input "$I" --work "$W"
```

输出：

- `$W/materials.txt`：所有文档按 `[bNNNN]` 块锚定的全文（PDF/DOCX/文本/CSV 摘要）；
- `$W/case.pretty.json`：`case.json` 可读副本；`$W/case_tables.txt`：`case.json` 中所有
  对象列表（候选方案、设备/价格契约、参数域、验证规则等）逐行展开；
- `$W/facts.json`：全部 JSON 叶子（路径→值）与表清单；`$W/materials.json`：文档块/表索引。

看输出里的 `CASE_KEYS`、`JSON_TABLES`（路径、行数、列名）、`DOCUMENTS`。如果文档解析失败
（`ERRORS`），按第 "异常与降级" 处理。

### Step 2 — 通读材料，建立事实模型 `analysis.json`

读 `$W/case_tables.txt`、`$W/materials.txt`（长文用 read 工具分块读完）、`$W/case.pretty.json`
相关部分与 `task.md`，按 `$SKILL/reference/analysis_schema.md` 写 `$W/analysis.json`
（模板 `$SKILL/templates/analysis.template.json`）：

- `plans[]`：**每个候选版本一条**，包含 `parameters`、`line_items`（数量/单价/货期/
  `equipment_id`）、`steps`（时长/次数/等待/依赖/设备）、`samples`（需求/可得/单位/得率）、
  `control_groups`、`variables`、`decision_criteria`、`risks`、`ethics`、`missing_info`；
- `contracts`：`budget`、`deadline`（起止日期或 `max_days`）、`resources`（设备状态/预约等待/
  采购周期）、`domains`（协议与设备参数上限/允许值）、`required_validation`（输入里明确
  要求的验证规则）；
- `assumptions` / `missing_info`：写下所有假设（如“审批与采购并行”“等待只计一次”）。

**规则**：价格/货期/状态/上限必须逐项从材料抄入并在 `source_ref` 标明来源；材料没写的
留空并记录，不填默认值。设备状态分 `available`/`external`/`purchase`/`missing`/
`not_specified`；审批状态 `approved`/`pending`/`not_started`/`not_mentioned`。

### Step 3 — 确定性重算

```bash
python3 "$SKILL/scripts/calc_checks.py" --work "$W"
```

读取 `$W/calculations.json`，逐方案核对：

- `checks.budget`：总费用/分类/限值/差额/未定价项；
- `checks.timeline`：步骤关键路径（`finish_by_step`/`critical_step`）、材料货期、审批周期、
  设备等待、总工期、限值、预计结束日期；
- `checks.samples`：可用量/需求量/缺口；
- `checks.parameters`：每个参数与 domain 的 pass/fail；
- `checks.equipment`：每台设备在契约中的状态与判定；
- `checks.required_validation`：每个必需验证规则的 pass/fail（含实际值）；
- `checks.ethics`：所需审批、状态、周期；
- `blockers` / `conditions` / `verdict`。

若某个数字与原始材料不符：先修 `analysis.json` 再重跑（不要改输出数字让它“通过”）。
若输入中还有 `calc_checks.py` 不支持的验证类型，手工重算并把公式/输入/结果写进 finding 的
`calculation`，同时在校验报告中说明。

### Step 4 — 写审查结论 `feasibility_review.json`

按 `$SKILL/reference/review_schema.md` 与模板写 `$W/feasibility_review.json`：

- `plan_verdicts`：每个候选版本一条，`verdict` 与重算一致；`infeasible` 列 `blocking_reasons`，
  `conditionally_feasible` 列 `conditions`（谁/何时/需要什么）；与重算不同的判定写
  `override_reason` 并给出证据；
- `seven_constraints`：七个键都要有（`status` + `summary` + `finding_ids`）；
- `findings[]`：逐条问题/风险/缺口。每条有 `plan_id`、`category`、`type`、`severity`、`title`、
  `evidence.source_ref`、`why`、可执行 `suggestion`；涉及计算时填 `calculation`（公式/输入/
  结果/限值/判定，结果须与重算值一致）；
- `plan`：推荐版本的可执行实验方案——`hypothesis`、`variables`、`controls`、`steps`、
  `parameters`、`resources`、`decision_criteria`、`version_basis`；
- `risks[]`：推荐方案（及必要时的其他版本）的风险登记表：`trigger`/`mitigation`/`fallback`/
  `escalation`；
- `confirmations[]`：伦理/安全/设备可用性/采购/专家确认项（写 `item`/`why`/`who`/`source_ref`）；
- `missing_info`、`limitations`：缺失与未验证项。

写作要点见 `$SKILL/reference/checklist.md`、`severity_rubric.md`、`guardrails.md`。

### Step 5 — 校验门禁

```bash
python3 "$SKILL/scripts/validate_review.py" --work "$W"
```

必须 `RESULT: PASS`。常见 `ERROR` 与修法：

- `verdict contradicts recomputation` → 用 `calculations.json` 的 verdict/blockers/conditions
  改判定，或写 `override_reason` 并给证据；
- `calculation.result does not match recomputed values` → 抄重算值（实际/限值/差值）或修
  `analysis.json` 后重跑 `calc_checks.py`；
- `evidence.source_ref unresolved` → 改成可解析路径（`case.json#candidate_plans[0].parameters`）
  或 `文件#bNNNN`；
- `quote is not verbatim` → 从材料逐字复制；
- `suggestion missing/generic` → 写清改什么参数/采购/预约/确认/换版本；
- `seven_constraints missing ...` → 补齐七类记录；
- `missing verdict for candidate plan` → 每个版本都要判。

### Step 6 — 组装交付

```bash
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

输出 `RESULT: PASS` 才算完成。检查：

- `ls -l "$O"`：契约文件 + `result.json` 存在非空；
- `result.json` 含 `case_id`、全部 `output_contract` 字段、`recommended_plan`、`plan_verdicts`、
  `finding_items`、`plan`；
- `feasibility_report.md` 的对比表数字与 `calculations.json` 一致；七类覆盖表齐全；
  逐条 finding 有来源/依据/计算/建议；风险表与确认项完整；缺失/限制如实。
- 可选：写 `$W/checklist.json`（七类检查记录）与 `$W/run_notes.json`
  （`partial`/`truncated`/`limitations`/`unchecked`）；不写时报告按 findings 自动推导，
  未记录的类别标 `not_recorded`。

### Step 7 — 收尾与异常

| 情况 | 处置 |
|---|---|
| 材料缺失/缺页/参数缺失 | 在 `missing_info`、`confirmations` 与 finding（`type=unverifiable`）写明；相关约束判 `unknown`，不默认满足 |
| 设备信息不明/契约无该设备 | `resources` 里无条目 → 条件“状态未知”；判 `not_assessable` 或条件，不假定可用 |
| 伦理状态未定 | `confirmations` 列 IRB/伦理审批与周期；工期按审批周期计；未获批不写“可行” |
| 方案自相矛盾（数字/单位/版本不一致） | 以契约为事实，报 `source_consistency` finding 并给计算 |
| 超长文档/PDF 解析失败 | `materials.txt` 分块读完；PDF 见 `probe_env.py` 路线与内置回退；仍不可读则在限制/`missing_info` 写明，不编造材料内容 |
| 材料全无 | `extract_docs` 会报错；仍写空的 `analysis.json`/`feasibility_review.json`（或跳过），`assemble` 输出 `status=failed` 的诚实包；不虚构方案 |
| `output_contract` 字段未知 | `discover_input.py` 自动映射文件名；`assemble_outputs.py` 按映射写文件并在 `result.json` 填字段，检查 `CONTRACT:` 输出 |

### 效率建议（64 请求 / 900 秒内）

- Step 0–1 共 4 条命令各跑一次；读 `case_tables.txt` 与 `materials.txt`（1–3 次 read）；
- 写 `analysis.json`（1–2 次 write）、`calc_checks`（1 次）；写 `feasibility_review.json`
  （1 次 write）、`validate_review`（1 次，失败再修 1–2 次）、`assemble`（1 次）；
- 不要手写整份报告——报告/表格/`result.json` 由 `assemble_outputs.py` 生成；
- 时间/请求接近上限时先把已核实的分析写盘并跑通 calc→validate→assemble，保住可交付结果，
  在 `limitations` 写明未完成部分。

## 本地自检

```bash
python3 "$SKILL/scripts/selfcheck.py" --work /app/work
```

用自造合成案例（虚构 48 人唾液皮质醇研究，3 个版本 v1/v2/v3、资源/价格/预算/期限/参数域/
必需验证）跑通抽取→重算→校验→组装，并测负例（判定与重算矛盾、错误算术、坏 source_ref、
泛泛建议、伪造引文、缺约束类别）与缺失 `analysis.json` 路径。预期
`RESULT: PASS (34/34 checks)`。

## 文件分工

| 路径 | 作用 |
|---|---|
| `scripts/probe_env.py` | 探测 Python、PDF/OCR 路线与工具 |
| `scripts/discover_input.py` | 扫描 `/input`：`case_id`、`output_contract` 映射、材料清单 |
| `scripts/extract_docs.py` | 全部材料 → `[bNNNN]` 块文本 + `case.json` 事实表/叶子 + 文档索引 |
| `scripts/calc_checks.py` | 确定性算术：预算、关键路径工期、样本、参数域、设备状态、必需验证、风险/伦理缺口、verdict |
| `scripts/validate_review.py` | 审查结论门禁：字段、七类覆盖、版本判定 vs 重算、来源路径、引文、算术、可执行建议 |
| `scripts/assemble_outputs.py` | 生成报告/计划/风险/计算/证据/清单/`result.json` 并按契约写文件 |
| `scripts/auditlib.py` | 文本规范化、JSON 读写 |
| `scripts/selfcheck.py` | 合成案例端到端自检 |
| `reference/checklist.md` | 七类约束逐项问题清单与状态定义 |
| `reference/severity_rubric.md` | verdict 与 finding 严重度/类型/计算字段规则 |
| `reference/analysis_schema.md` | `analysis.json` 字段、计算公式、从任意输入填写的步骤 |
| `reference/review_schema.md` | `feasibility_review.json` 字段与约束、输出契约 |
| `reference/guardrails.md` | 误判/编造防护（没写≠满足、版本意识、条件 vs 阻断） |
| `reference/report_template.md` | 报告结构说明 |
| `templates/*.json` | analysis/checklist/risk_register 模板 |
| `examples/` | 合成输入与示例输出（标注示例，非正式案例答案） |

## 限制

- 重算引擎按 `analysis.json` 的标准结构工作；输入 schema 不固定，需要 Agent 正确映射并标
  来源。映射错误会传导到重算，因此必须回原始材料核对。
- `calc_checks.py` 的工期模型是“步骤关键路径 + max(货期, 审批周期) + 设备预约等待”的保守
  估算；若输入给出更细的日历/资源约束，可在 `analysis.json` 中体现为步骤/等待并注明假设。
- 不执行实验、不做数据分析与伦理最终裁定；伦理/安全只给出所需审批类型与确认项。
- 币种不换算；混币种只提示。图表/图片数值不提取；不联网。
