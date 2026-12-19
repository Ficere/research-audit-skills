---
name: experiment-plan-comparison
description: Compare multiple versioned experimental plans on one common matrix and select a defensible one — fixed comparison fields (objective/hypothesis/variables/controls/steps-readout/parameters/resources-time-cost/risks/evidence), deterministic arithmetic for cost, critical-path timeline, equipment waits, ethics lead time, finite parameter domains and required validation, hard-constraint gates vs weighted scoring, Pareto dominance, near-tie tie-breakers, weight-sensitivity re-ranking, verbatim source quotes, and mandatory human confirmations. Use when asked to compare/choose between experimental plans, pick which protocol to run, justify why a plan was rejected, or report what would change the choice.
---

# 实验方案比较与选择：提出方案，也说明依据和风险

把 2–5 个候选实验方案放到**同一张可比矩阵**上：先固定口径与硬约束，再逐方案核算成本、
工期、设备/伦理条件、参数有限域与必需验证，用可复核的算术得出「可行/有条件可行/不可行」，
在可行方案中按加权指标排序、给出可辩护的选择与具体舍弃理由，并用权重敏感性说明
**推荐依赖哪些前提、前提变化时是否换选**。**不把 planning 契约写成真实设备/报价/批文，不编造数据。**

## 何时使用

- 「这几个实验方案选哪个」「为什么淘汰 X」「预算/工期/设备/参数/伦理约束下哪个最可行」
  「比较不同版本方案」「推荐对哪些前提敏感」「写一份方案比较报告」。
- 输入：`/input/case.json`（研究目标、2–5 个带版本候选方案、预算/期限/资源/价格/排期/
  参数有限域/必需验证等契约、可能的评价指标与权重、`output_contract`）、`/input/task.md`
  与 `/input` 下的材料（文献摘录、预实验记录、设备手册、报价单等，PDF/DOCX/TXT/MD/JSON/CSV）。

**不适用**：从零创新实验设计、单篇文献综述/翻译、实验数据统计分析、替 PI 做最终批准；
伦理/安全只指出需要哪级审批与材料；不执行实验、不联网查报价。

## 不可违反的规则

1. **只认输入里的数字**：价格、货期、等待、预算、期限、参数上下限、指标值、权重必须来自
   输入材料；缺失写 `unknown`/待确认，不编造、不默认满足。
2. **可比矩阵先定口径**：所有方案用同一套指标、方向、单位、权重与同一组硬约束比较；
   不允许每个方案各用一套结构。权重来自输入；输入没给时用**等权**并在 `weights_source`
   与假设中声明，同时给敏感性。
3. **硬约束 vs 加权分分开**：预算超支、超期、参数越界、必需设备缺失、必需验证失败、
   高影响风险无缓解/兜底、伦理被拒 = **阻断（infeasible）**；审批待批、外协/采购在途、
   设备预约等待、状态不明、指标缺失 = **条件（conditionally_feasible）**。不可行方案不得
   被推荐，也不能靠高分掩盖阻断。
4. **算术可复核**：成本 = Σ(数量×单价)；工期 = 关键路径 + 物料最长货期 + 必需设备等待 +
   待批伦理周期（见 `calc_compare.py`）；参数对照有限域；必需验证逐条求值。全部由
   `calc_compare.py` 从 `analysis.json` 重算，review 中引用的数字必须与重算一致。
5. **逐字证据与来源定位**：每个方案至少一条可回查引文（`case.json#路径` 或
   `材料文件#bNNNN`），`quote` 必须逐字存在；指标/标准/契约写 `source_ref`。
6. **推荐必须站得住**：从非阻断方案中选；说明未选每个方案的具体原因（阻断项/得分差/
   被支配）；接近平手（分数差 <0.02）时写清确定性决胜规则；权重变化会导致换选时必须在
   `sensitivity_statement` 写明；全部不可行时推荐 `none` 并给绑定约束与最小修复，不硬推。
7. **风险与确认项可执行**：每个风险有触发条件、缓解、兜底、升级；高影响风险缺缓解/兜底
   不能通过；安全/伦理/设备/采购/专家确认项逐条列出（`item/why/who/source_ref`），
   **不把未确认写成已确认**。
8. **九字段矩阵全覆盖**：`objective`、`hypothesis`、`variables`、`controls`、
   `steps_readout`、`parameters`、`resources_time_cost`、`risks_exceptions`、`evidence`
   每方案每字段都要有内容（没有的写「输入未提供/待补充」，不能留空）。
9. **诚实状态**：缺页/缺参数/设备不明/伦理未定/权重缺失/指标缺失/验证类型不支持，都在
   `conditions`/`unknowns`/`missing_info`/`limitations`/`result.json.status` 写明。
10. **不提交预制答案**：3 个固定案例各自从真实输入运行；`examples/` 只是合成示例。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 目录 | `/skills/weekly-skill`（`SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`、`/input/task.md`、`/input` 下材料 |
| 工作目录 | `/app/work`；输出目录 `/app/output` |
| 预算 | 64 次模型请求、900 秒、单次响应 ≤16384 token；先保存最小可交付结果再迭代 |
| 依赖 | 仅 Python 3 标准库；PDF 提取按 pdftotext→PyMuPDF→pdfplumber→pypdf→内置回退；不联网 |
| result.json | **必含 `case_id` + `output_contract` 每个字段**（若给出），另含 `status`、`recommended_plan`、`selection_status`、`ranking`、`verdicts`、`scores`、`costs`、`total_days`、`binding_constraints`、`confidence`、`outputs`、`sources`、`uncertainties`、`missing_info`、`limitations`、`change_records` |
| 状态 | `ok`（review 门禁通过且全部方案已判定）｜`partial`（有产出但门禁未过或有方案未判定）｜`failed`（无候选方案） |

## 工作流（按顺序，命令可直接复制）

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
```

### Step 0 — 侦察

```bash
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
```

读输出与 `$W/input_map.json` / `$W/plan_outline.json`：`CASE_ID`、各方案列表的路径与
方案 id/版本、`CONTRACT_SHAPES`（budget/deadline/resources/parameter_domains/
required_validation/…）、`OUTPUT_CONTRACT`、`MATERIAL_FILES`。**完整读 `$I/task.md`**
（检查重点、白板口径、必须满足的约束常写在这里）。

### Step 1 — 抽取材料

```bash
python3 "$SKILL/scripts/extract_docs.py" --input "$I" --work "$W"
```

产出 `$W/materials.txt`（`[bNNNN]` 块锚定全文）、`materials.json`、`case.tables.txt`
（`case.json` 每个对象表逐行展开，方便抄方案/契约）、`case.leaves.txt`（叶子路径=值）、
`probe.json`。若 `probe.json` 有 `errors`（扫描 PDF / 二进制 Office），用运行时文档工具
提取后把文本存到 `$W/` 并在 `run_notes.json` 记录；不要用猜的内容当证据。

### Step 2 — 写事实模型 `analysis.json`

通读 `case.tables.txt`、`materials.txt`、`case.pretty.json` 与 task.md，按
`$SKILL/reference/analysis_schema.md` 写 `$W/analysis.json`（模板
`templates/analysis.template.json`）。核心：

- `candidate_plans[]`：**每个方案版本一条**，含 `fields`（objective/hypothesis/variables/
  controls/steps/readout/parameters/resources/risks/evidence）、`metrics`（指标 id→数值）、
  `line_items`（item/qty/unit_price/lead_days）、`steps_timing`（days/depends_on）、
  `equipment`（id/required）、`ethics`（required/status/lead_days）、`source_ref`；
- `budget`、`deadline`（`max_days` 或起止日期）、`resources`（设备状态 available/external/
  purchase/missing + wait_days）、`parameter_domains`（min/max 或 allowed）、
  `required_validation`（range/allowed/equals/present）、`evaluation_metrics`
  （id/name/direction/unit/weight/source_ref）、`risk_gate`、`assumptions`。

**抄录规则**：数字/状态/上限从材料逐项抄入并标来源；材料没写的留空（引擎记条件/unknown），
不要填默认值；单位/币种写清，不换算未给的汇率。

### Step 3 — 确定性比较

```bash
python3 "$SKILL/scripts/calc_compare.py" --work "$W"
```

读 `$W/calculations.json`（逐方案）核对：`cost.total`、`budget_check`、`timeline`（关键路径/
货期/设备等待/伦理周期/总工期/限值）、`equipment`、`ethics`、`parameter_checks`、
`validations`、`risk.risk_score`、`blockers`、`conditions`、`verdict`、`score`、`rank`、
`dominated_by`；以及 `selection`（推荐/绑定约束/置信度）与 `sensitivity`（权重情景、
单指标最优、方案间 tradeoffs）。

- 数字与材料不一致 → 修 `analysis.json` 后重跑，不要改输出结果。
- 若某必需验证的类型引擎不支持（`status=not_evaluated`）→ 自己按材料重算写入 finding/
  review，并在 `unknowns` 说明，不得当通过。
- 若权重来自输入且单位/方向可疑 → 复核对齐 `direction`（max/min）与 `unit`。

### Step 4 — 写比较结论 `review.json`

按 `$SKILL/reference/review_schema.md` 与模板 `templates/review.template.json` 写
`$W/review.json`：

- `matrix.plans[<plan_id>]`：九个字段每项一段可比较的文字（逐方案同一口径；没写就明说）；
- `selection`：`recommended_plan`（必须等于 `calculations.selection.recommended_plan`，除非
  写 `override_reason` + 证据且不得选不可行方案）、`status`、`rationale`、
  `why_not_others`（每个未选方案一条具体原因）、`binding_constraints`、`tie_breaker_used`、
  `sensitivity_statement`、`confidence`；
- `numbers_cited`：引用重算值的清单（推荐方案的 `cost.total`、`timeline.total_days`、
  `score` 必填；可加 `risk.risk_score`、`rank` 等）；
- `evidence_quotes`：**每个方案至少一条**逐字引文 + 来源定位；
- `risks`：推荐方案每个高影响风险必须有触发/缓解/兜底/升级；其他方案主要风险也列；
- `confirmations`：安全/伦理/设备/采购/专家确认项（`item/why/who/source_ref`）；
- `unknowns`、`limitations`（必须非空，如实说明不是真实报价/批文/实测）。

### Step 5 — 校验门禁

```bash
python3 "$SKILL/scripts/validate_review.py" --work "$W"
```

必须 `RESULT: PASS`。常见报错与修法：

| 报错 | 修法 |
|---|---|
| `matrix missing plan` / `matrix[...] is empty` | 补齐每方案九个字段 |
| `selection.recommended_plan ... contradicts` | 按 `calculations.json` 改推荐，或写 `override_reason` + 逐字证据（不得选 infeasible） |
| `wrong number` / `does not match recomputed` | 抄 `calculations.json` 的值（或修 `analysis.json` 重算） |
| `evidence quote not verbatim` / `source_ref cannot be resolved` | 用 `case.json#路径` 或 `材料#bNNNN` + 逐字片段 |
| `high risk ... missing from review.risks` / `fallback empty` | 给推荐方案高影响风险补触发/缓解/兜底/升级 |
| `confirmations empty` | 有待批伦理/外协设备/等待/条件时补确认项 |
| `tie_breaker_used` 缺失 | 平手时写透明决胜规则 |
| `sensitivity_statement missing` | 说明哪个权重/指标情景会换选、换给谁 |

### Step 6 — 组装交付

```bash
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

必须 `FINALIZE: PASS`。生成：`comparison_matrix.json`、`comparison_report.md`、
`selection.json`、`plan.json`（推荐方案可执行画像；全不可行时给绑定约束与最小修复）、
`risks.json`、`confirmations.json`、`calculations.json`、`evidence.json`、
`validation.json`、`result.json`；按输入 `output_contract` 字段复制/映射文件并写入
`result.json`。检查 `result.json` 含 `case_id`、`status`、`recommended_plan`、
`selection_status`、`ranking`、`verdicts`、`scores`、`costs`、`total_days`、
`binding_constraints`、`outputs`、`sources`、`uncertainties`、`missing_info`、
`limitations`、`change_records`，以及契约字段。

### Step 7 — 异常与收尾

| 情况 | 处置 |
|---|---|
| 输入缺权重 | `calc_compare` 用等权并记 `weights_source=default_equal`；review 写敏感性说明并在 `assumptions` 声明 |
| 指标缺值 | 评分只用已知指标并记 `score_partial`（条件）；列入 `unknowns`，不猜值 |
| 设备不可得/状态不明 | `resources` 无条目或 `not_specified` → 条件 `equipment_status_unknown`；`missing` → 阻断 |
| 耗材超预算/工期超限 | 引擎阻断 `budget_exceeded`/`deadline_exceeded`；review 解释并给最小修复（减量/换方案/加预算/延期），不硬推 |
| 参数窗口冲突 | `parameter_out_of_domain` 阻断；如为笔误，回材料核对后改 `analysis.json` 重算 |
| 参数有限域/验证类型不支持 | 记 `not_evaluated` + 条件，手工按材料求值并留公式；不默认通过 |
| 伦理未批/未写 | pending → 条件并把 lead 计入工期；未写 → `ethics_not_specified` 条件 + 列入确认项 |
| 全部方案不可行 | `recommendation=none`、`selection_status=no_feasible_plan`、`plan.json` 给绑定约束/最小修复；不得推荐不可行方案 |
| 方案数字自相矛盾 | 以契约为事实并报冲突；在 review 与 `unknowns` 说明，不静默取一个 |
| PDF/DOCX 解析失败 | `probe.json` 报错；用运行时工具提取到 `work/`，引文来源写 `文件#bNNNN` 或页码；仍不可读写 missing_info |
| 没有候选方案 | `discover` 会警告；按 task.md/case.json 手写 `analysis.json`，或输出 `status=failed` 的诚实包，不编造方案 |

### 效率建议（64 请求 / 900 秒内）

- Step 0/1/3/5/6 各 1 条命令；读 `case.tables.txt`、`materials.txt`、`calculations.json`，
  不要整份打印长文档给用户；
- `analysis.json`、`review.json` 各 1–2 次 write；门禁失败按报错定位修改后重跑；
- 报告/矩阵/`result.json` 全部由 `assemble_outputs.py` 生成，不手写；
- 临近上限：先保证 `calc_compare` 有结果 + `review` 九字段/选择/证据 + 门禁通过，再补细节。

## 本地自检

```bash
python3 "$SKILL/scripts/selfcheck.py" --work /tmp/compare-selfcheck
```

包内**合成**案例（3 方案：P1 条件可行但高风险无兜底、P2 条件可行且得分最高、P3 参数越界+超期；
预算 12000/30 天；权重敏感性可让 P1 反超）跑通全流程，并测负例（缺矩阵字段、数字不符、伪造引文、
推荐矛盾、覆盖到不可行方案、缺高风险、缺确认项、缺局限、超预算重算、参数越界、未知验证类型、
契约映射）。预期 `RESULT: PASS (32/32 checks)`。

## 文件分工

| 路径 | 作用 |
|---|---|
| `scripts/clib.py` | JSON/路径/逐字引文/文本归一化工具 |
| `scripts/discover_input.py` | 扫描输入：方案列表、契约形状、材料、输出契约 |
| `scripts/extract_docs.py` | PDF/DOCX/文本 → `[bNNNN]` 块；`case.tables.txt`/`case.leaves.txt` |
| `scripts/calc_compare.py` | 成本/工期/设备/伦理/参数域/验证/风险/判定/评分/排名/敏感性/推荐 |
| `scripts/validate_review.py` | review 门禁：矩阵完整性、推荐一致性、数字、引文、风险、确认项 |
| `scripts/assemble_outputs.py` | 生成矩阵/报告/选择/计划/风险/确认/证据/`result.json` 与契约映射 |
| `scripts/selfcheck.py` | 合成案例端到端 + 负例自检 |
| `reference/analysis_schema.md` | `analysis.json` 字段、公式、从任意输入映射的步骤 |
| `reference/review_schema.md` | `review.json` 字段与约束、九字段定义 |
| `reference/selection_rules.md` | 硬约束/条件、评分、支配、平手、敏感性、全不可行规则 |
| `reference/output_contract.md` | 交付物与 `result.json`/`calculations.json` 字段 |
| `reference/quality_checklist.md` | 运行后/提交前质量清单与失败模式 |
| `templates/*.json` | analysis、review、run_notes 模板 |
| `examples/` | 合成案例与示例输出（**示例，非正式案例答案**） |

## 限制

- 引擎按 `analysis.json` 的标准结构重算；输入 schema 不固定，需要 Agent 正确映射并标来源。
  映射错误会传导到结果，因此必须回原始材料核对数字。
- 工期模型是「关键路径 + 物料最长货期 + 必需设备等待 + 待批伦理周期」的保守估算；
  更细的日历/资源冲突需在 `steps_timing`/`equipment` 中表达并写假设。
- 评价指标/权重与指标原始值来自输入；引擎不重新设计实验、不推断未测性能。
- 不执行实验、不做统计建模、不联网查报价、不替代伦理/安全/采购的正式确认。
- 所有规划契约均为组织方 prospective 输入，不代表真实实验室档期、供应商报价或已获批件。
