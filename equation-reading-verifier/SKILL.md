---
name: equation-reading-verifier
description: 读取科研论文/出版商 XML 中的公式，把 MathML 公式无损还原为 LaTeX（保留分式、上下标、括号层级、希腊字母与运算符），为每个符号建立带原文定义、单位与取值范围的变量表（区分原文定义/上下文推断/常识补充），给出分步推导及假设与边界条件，并用确定性脚本做数值代入与单位/数量级核验；发现不一致如实报告，不反推缺失公式、不以 0 填充未知。适用于「解析这篇论文的公式 / 公式转 LaTeX / 解释符号含义与单位 / 推导这一步怎么来 / 代入数值核对结果 / 检查符号、单位或数量级是否一致」等请求；输出 equations.json、equations.md、symbol_table.json/csv、derivations.md、verification.json、evidence.json 与符合 output_contract 的 result.json。
---

# 论文公式解析、推导与数值核验

把论文里的公式变成**可核验、可复用**的成果：LaTeX 与源 MathML 结构逐项对齐；每个符号的定义
能指回原文位置；推导拆成带依据的步骤并写明假设/边界；可计算的公式用脚本代入复算并检查单位与
数量级。**没有公式表示、没有可复算数据的材料，只核对明确报告的结果和条件，并如实报告
partial / insufficient_evidence。**

## 何时使用

- 「解析论文里的公式」「把这个 MathML/公式转成 LaTeX」「这些符号是什么含义、单位是什么」
  「这一步推导怎么来的、用了什么假设」「代入数值算一下对不对、单位/量级有没有错」
  「检查公式里的符号与前文定义是否一致」。
- 输入：`/input/case.json`（含 `case_id`、`output_contract`、可能的任务约束）与 `/input/task.md`，
  以及 `/input` 下的论文材料（PDF / XML / TXT / MD / JSON / CSV；常见为
  `artifacts/publisher-source.xml`、`artifacts/source-formulas.xml`、PDF）。

**不适用**：给出与原文无关的教科书推导当作原文结论；重写/翻译整篇论文；调整论文结论；
从图片模糊处猜符号（看不清就标注为不可判定）。**不提交预制答案**——所有输出都从当次 `/input` 运行
得到。

## 不可违反的规则

1. **公式只来自有来源的公式节点**：LaTeX 必须来自材料中的 MathML（或明确的有来源公式），
   用 `mathml_to_latex.py` 自动转换得到初稿；不得根据文字描述反推、补全不存在的公式。
   源材料**没有**公式表示（`FORMULAS_FOUND: 0`）时，`equations` 必须为空数组，
   `missing_evidence` 非空，`status` 只能是 `partial` 或 `insufficient_evidence`。
2. **结构必须一一对应**：LaTeX 的分式、上下标、根号、矩阵、括号层级、希腊字母与运算符要和源
   MathML 一致；改过 LaTeX 必须运行 `mathml_to_latex.py --check`。丢失叶节点、计数不符或
   语义求值不同都会被 `validate_outputs.py` 拒绝。
3. **每个符号都要有来源分型**：`original_definition`（原文明确给出定义，必须带可解析的
   `source_ref` 与逐字 `quote`）｜`context_inference`（由上下文推断，必须写 `basis`）｜
   `common_knowledge`（常识补充，必须写 `basis`，不得说成原文定义）｜`not_defined_in_source`
   （原文未给出，写 `note`）。单位同样如实：原文没给单位就写 `not_reported`，不要按常识补一个
   看似合理的单位而不加区分。
4. **推导可检查**：每一步都有 `statement` 与 `justification`（规则/假设/边界）；`uses` 只能引用
   本项推导的假设 id 或源公式 id；`assumptions` 写清假设，`boundary_conditions` 必须显式写
   （纯代数恒等式写 `none: algebraic identity`）。原文没有给的推导步骤只能标为
   `plausible_unverified`，不能冒充原文结论。
5. **数值核验用脚本重算**：`claimed_result` 与 `claimed_unit` 必须来自输入或明确标注为示例代入
   值；`verify_numbers.py` 重算得到的 `verdict` 才是权威。不一致（值、单位维度、数量级）要作为
   `discrepancies` 记录并解释，**不能把 expected_verdict 写成 pass** 来掩盖。
6. **未知不填 0**：未报告/无法判断的结果用 `status: unverifiable`/`not_reported` 与 `reason`；
   `value` 写 `null`，绝不写 0 或编造具体数。
7. **覆盖要完整**：源材料里的每个公式节点都必须进入 `equations`，或在 `not_covered` 写明原因；
   不得静默遗漏。
8. **逐条可回溯**：引用锚点格式 `相对路径#bNNNN`（材料文本块）或 `相对路径#公式ID`
   （MathML 节点），必须能在 `materials.json` / `formulas_raw.json` 中解析；`quote` 要逐字
   （可只取原文连续片段，或用 `...` 连接多个片段）。
9. **诚实状态**：`ok`（公式全覆盖、结构/符号/推导/数值核验全部通过）｜`partial`（有已核实
   成果但不完整，或材料无公式表示但核对了明确指标）｜`insufficient_evidence`（无公式表示且无
   可核实的明确指标）｜`failed`（无材料可读）。不得把 partial 写成 ok。
10. **只交文本**：输出目录只写 `.json/.md/.csv/.txt` 等文本文件，不生成 PNG/PDF/DOCX 等二进制；
    不联网、不执行外部代码、不写入凭据。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 目录 | `/skills/weekly-skill`（含 `SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`、`/input/task.md`、`/input` 下材料（PDF/XML/TXT/MD/JSON/CSV，常见 `artifacts/publisher-source.xml`、`artifacts/source-formulas.xml`） |
| 工作目录 | `/app/work` |
| 输出目录 | `/app/output` |
| 预算 | 64 次模型请求、900 秒、每次 16384 token；先出可交付结果再迭代 |
| 资源限制 | 文本资源 ≤50 文件、单文件 ≤500KB、总计 ≤2MB、无符号链接；脚本仅用 Python 3 标准库 |
| 输出 | `equations.json`、`equations.md`、`symbol_table.json`、`symbol_table.csv`、`derivations.md`、`verification.json`、`evidence.json`、`run_notes.json`、`result.json`；按 `output_contract` 映射文件 |
| result.json | **必含 `case_id` + 每个 `output_contract` 字段**；另含 `status`、`status_reason`、`summary`、`output_contract`、`formula_ids`、`symbols_count`、`derivations_count`、`numeric`、`claims`、`missing_evidence`、`limitations`、`sources`、`validation` |
| 状态 | `ok`｜`partial`｜`insufficient_evidence`｜`failed`（由 `assemble_outputs.py` 依事实填写） |
| 语言 | 优先使用与 `task.md` 一致的语言（中文任务用中文解释；公式/符号/字段名保留原文） |

脚本只依赖 Python 3 标准库。PDF 优先 `pdftotext`/PyMuPDF/pdfplumber/pypdf，缺失时用内置回退；
DOCX 用 zip+XML；XML/HTML 用 ElementTree + 文本扁平化；MathML 用专用转换器。

## 工作流（按顺序执行，命令可直接复制）

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
```

### Step 0 — 环境与输入侦察（2 步）

```bash
python3 "$SKILL/scripts/probe_env.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
```

记下 `PDF_ROUTE`、`CASE_ID`、`OUTPUT_CONTRACT` 字段、材料清单（是否含 `publisher-source.xml` /
`source-formulas.xml`）。**完整读 `/input/task.md`**：评分重点、必须输出字段、特殊约束常写在这里。

### Step 1 — 抽取材料与公式节点

```bash
python3 "$SKILL/scripts/extract_materials.py" --input "$I" --work "$W"
```

输出并阅读：

- `$W/materials.txt`：全部材料按 `[相对路径#bNNNN]` 锚定的文本（用 read 工具分块读完）；
- `$W/materials.json`：每个文件的抽取状态（`ok`/`ok_low_confidence`/`failed`）与块；
- `$W/formulas_raw.json`：**全部 MathML 公式节点**——`formula_id`、`source_file`、
  `source_ref`、`display`、`section`、`label`、`context`、`mathml`、`plain`；
- `$W/no_mathml_files.json`：没有 MathML 的文件；`$W/case.pretty.json`、`$W/facts.json`。

打印信息解读：

- `FORMULAS_FOUND: K` = 0 → 材料没有公式表示。**不要反推公式**：跳到 Step 4 的「无公式材料」路径。
- `FORMULA_SOURCES: artifacts/source-formulas.xml(12)` → 公式节点来源与数量。
- 若 `status` 不是 `ok`（扫描 PDF/抽取失败），在 `missing_evidence`/`limitations` 如实写明，不要补写内容。

### Step 2 — 自动转换 + 符号候选

```bash
python3 "$SKILL/scripts/mathml_to_latex.py" --work "$W"
python3 "$SKILL/scripts/symbol_extract.py" --work "$W"
```

- `$W/equations_auto.json` / `equations_auto.md`：每个公式的自动 LaTeX（`latex`）、叶节点
  （`leaves`）、结构计数（`stats`/`expected_stats`）与上下文。**LaTeX 以自动结果为准**，说明文字
  可以改写。若源 `source-formulas.xml` 与 `publisher-source.xml` 对同一公式给出不同 ID，二者都会
  出现在 `formulas_raw.json` 中；按 ID 分别覆盖（不可遗漏，也不要把同一公式的两个 ID 只写一个
  而另一个不说明原因）。
- `$W/symbol_candidates.json`：每个符号（如 `V_max`、`K_m`、`S`、`E_a`）出现次数、所在公式、
  原文上下文片段（含 `source_ref`）与单位线索。**上下文片段是检索辅助**：逐条回 `materials.txt`
  核对，按原文定义 / 上下文推断 / 常识补充 / 未定义 分型。

### Step 3 — 写三份分析文件

按 `reference/schemas.md` 与 `templates/` 写（都在 `$W` 下）：

1. `$W/equations.json` — 每个源公式一条：`formula_id`、`latex`（拷自动结果；如改写必须能过
   `mathml_to_latex.py --check`）、`explanation`（≥20 字，说明公式表达什么、符号关系）、
   `role`、`notes`；`not_covered`、`status`、`summary`、`missing_evidence`、`limitations`。
2. `$W/symbols.json` — **每个公式里的每个符号原子**一条（原子=变量名+下标，例：
   `V_max`、`K_m`、`E_a`；函数名/数字/运算符不是符号）：`symbol`、`name`、`unit`（或
   `not_reported`）、`range`、`definition{kind, source_ref, quote, basis}`。`quote` 从
   `materials.txt` 对应块**逐字复制**。
3. `$W/derivations.json` — 至少一条分步推导（源材料只有定义式而无推导过程时，写
   `derivations_note` 说明，并把常识推导标 `plausible_unverified` 且逐步标明 `uses` /
   `assumptions` / `boundary_conditions`）。

可选：`$W/claims.json` — 材料中**明确报告**的指标/条件（如「fitted maximum rate was
10 µmol/L/min ... 298.15 K」）逐条记录：`statement`、`value`、`unit`、`condition`、`status`、
`source_ref`、`quote`。无公式材料时它是主要交付；有公式材料时用于复核原文报告值。

### Step 4 — 数值核验

把每个可计算公式的代入写成 `$W/numeric_checks.json`（模板见 `templates/numeric_checks.template.json`），
然后：

```bash
python3 "$SKILL/scripts/verify_numbers.py" --work "$W"
```

字段：`id`、`formula_id`、`expression`（**推荐**；显式写 `*`，如 `V_max*S/(K_m+S)`）或
`latex`（自动转 Python，但相邻单字母乘积如 `RT` 需写成 `R\cdot T` 或用 `expression`）、
`variables{name:{value, unit}}`、`derived_unit`（计算结果单位，显式写如 `µmol/L/min`、`s^-1`）、
`claimed_result`、`claimed_unit`、`rel_tol`（默认 0.005）、`expected_verdict`、`verified`、`note`。

- `claim` 来自原文的写原文值；代入值若原文没给数字（例如取 S=3 mM 做示例），**在 `note`
  里写明是示意代入值**，不能写成原文报告值。
- `verdict`：`pass`｜`pass_value_only`｜`value_mismatch`｜`unit_mismatch`｜`unverifiable`｜`error`。
  `value_mismatch`/`unit_mismatch` 是合法发现（公式/原文不一致）：保留并在
  `expected_verdict` 里如实写 `mismatch` 类，或在文字里说明；脚本与校验器会把它们作为
  `discrepancies` 输出。`expected_verdict` 与重算不符、或 `verified:true` 但重算未通过 → 校验失败。
- 单位引擎支持常见 SI 单位与词头（`m, g, s, mol, K, A, L, min, h, N, J, Pa, W, Hz, C, V, F, Ω, S, M,
  µM, mM, nM, ...`）；未知单位会报 `unverifiable` 并说明，不会瞎猜。

**无公式材料（FORMULAS_FOUND: 0）**：`numeric_checks.json` 写 `{"checks": []}`；在 `claims.json`
中核对原文明确报告的结果和条件；`equations.json` 的 `status` 写 `partial`（有可核实 claim）或
`insufficient_evidence`（无可核实内容），`missing_evidence` 至少两条（无公式表示 / 无逐条预测或
可复算原始数据），`limitations` 说明无法推导/复算。**不得写任何公式条目。**

### Step 5 — 校验门禁

```bash
python3 "$SKILL/scripts/validate_outputs.py" --work "$W"
```

必须 `RESULT: PASS`。常见 `ERROR` 与修法：

| 报错 | 修法 |
|---|---|
| `LaTeX does not preserve MathML structure: missing leaf tokens / frac count / sup count` | 用 `equations_auto.json` 的 `latex`（或 `mathml_to_latex.py --work $W` 重新转换）替换；不要手改结构 |
| `semantic check: ... evaluate differently` | 公式优先级/括号与源不一致；改用自动 LaTeX |
| `uncovered source formulas` | 补进 `equations`，或在 `not_covered` 写原因 |
| `symbols used in covered formulas are missing from symbols.json` | 按 `symbol_candidates.json` 补齐（原子名如 `V_max`） |
| `original_definition source_ref ... does not resolve` | 换成 `materials.txt` 中的 `[相对路径#bNNNN]` 或 `相对路径#公式ID` |
| `quote not found in ...` | 从对应块逐字复制（可截连续片段或用 `...` 连接） |
| `expected_verdict='pass' but recomputation gives 'value_mismatch'` | 核对变量/公式；值错就如实写 `expected_verdict: "mismatch"` 并在说明中解释；或修正错误输入 |
| `unknown value recorded as 0` | 改成 `null` + `status: unverifiable` + `reason` |
| `no formula representation ... equations` | 删掉公式条目，按无公式路径写 `missing_evidence` |
| `status "ok" but ... uncovered` / `status ok/complete is impossible without formula representation` | 状态改成 `partial`/`insufficient_evidence` |
| `derivations_note` / `boundary_conditions missing` | 按 schema 补齐或写明 `none: algebraic identity` |

### Step 6 — 组装交付

```bash
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

`RESULT: PASS` 才算完成。检查：

- `ls -l "$O"`：`equations.json`、`equations.md`、`symbol_table.json`、`symbol_table.csv`、
  `derivations.md`、`verification.json`、`evidence.json`、`run_notes.json`、`result.json` 与
  契约字段映射文件存在且非空；
- `result.json` 含 `case_id` 与全部 `output_contract` 字段（值为相对路径）；
- `equations.md` 的公式/符号/推导/核验数字与 JSON 一致；`status` 与事实一致；
- 输出目录**只有文本文件**（assemble 会检查二进制并报错）。

### Step 7 — 异常与降级

| 情况 | 处置 |
|---|---|
| PDF 解析失败/低质量 | `probe_env` 显示路线；用 harness 的 PDF 工具读取后写入材料，或改用 publishers XML；在 `missing_evidence`/`limitations` 写明，不凭标签补内容 |
| XML 解析失败（实体/截断） | `extract_materials` 会报告；尝试可读的片段；公式不计入，不伪造 |
| 公式节点只有 TeX annotation 无 MathML | 可在 `formulas_raw` 之外手工补充 LaTeX 条目并把 `source_ref` 指向可解析节点；仍受结构校验约束；无来源就写 `missing_evidence` |
| 无公式表示（第三类案例） | 只核对明确指标/条件：`claims.json` + `missing_evidence` + `partial/insufficient_evidence` |
| 符号在原文无定义 | `kind: not_defined_in_source` + `note`；单位 `not_reported`；不按常识补成原文定义 |
| 代入无解/公式不可计算 | `numeric_note` 说明原因；不编造数值 |
| 公式/原文数值不一致 | 作为 `discrepancy` 报告，给出来源与重算过程；不擅自改原文 |
| 超长文档/公式很多 | 先覆盖全部公式节点（哪怕解释简短），保住覆盖；再逐个补符号与推导；时间不够把未完成项写进 `not_covered`/`limitations` |

### 效率建议（64 请求 / 900 秒内）

- Step 0–1 各一条命令；`extract_materials` 后读 `formulas_raw.json` 的 `count`/ID 列表与
  `equations_auto.md`（不必逐条读 MathML 原文，除非要核对上下文）。
- 用 `symbol_candidates.json` 一次拿全符号与上下文，减少反复 grep 原文。
- 公式覆盖优先：先把所有 `formula_id` 写进 `equations.json`（LaTeX 直接拷自动结果），再补
  `explanation`、`symbols.json`、`derivations.json`、`numeric_checks.json`。
- 不要把整份报告手写进 `/app/output`——报告由 `assemble_outputs.py` 生成。
- 时间/请求接近上限时，先生成并校验已有内容，把未完成项如实写入 `not_covered`、
  `missing_evidence`、`limitations`，保住诚实可交付结果。

## 本地自检

```bash
python3 "$SKILL/scripts/selfcheck.py" --work /app/work
```

用合成案例（虚构 XML 论文：Michaelis–Menten 速率方程 + Arrhenius 速率常数、9 个符号、7 类负例、
无公式材料分支）跑通抽取→转换→校验→组装；预期 `RESULT: PASS (44/44 checks)`。负例覆盖：
LaTeX 优先级语义错误、缺负号、缺符号行、错误引文、无法解析的 source_ref、错误数值声明、
单位维度不符、未覆盖公式、无公式材料里伪造公式、无公式材料写 `status: ok`、把未知填 0。
自检合成案例**不是**隐藏/正式案例。

## 文件分工

| 路径 | 作用 |
|---|---|
| `scripts/skillkit.py` | 标准库工具：JSON/文本、PDF/DOCX/XML 抽取、输入发现、契约字段映射 |
| `scripts/probe_env.py` | 环境探测（PDF/OCR/LaTeX 工具、模块、resources.yaml） |
| `scripts/discover_input.py` | 扫描 `/input`：`case_id`、`output_contract`、材料清单 |
| `scripts/extract_materials.py` | 全部材料 → `[file#bNNNN]` 块文本 + MathML 公式节点目录（`formulas_raw.json`） |
| `scripts/mathml_to_latex.py` | MathML→LaTeX 规则转换 + 结构/叶节点/语义保留检查（`--check`） |
| `scripts/symbol_extract.py` | 公式符号原子 + 原文定义上下文检索（含 V_max↔Vmax 等变体） |
| `scripts/units.py` | 单位量纲/词头引擎（m,g,s,mol,K,A,cd 基；常见 SI 导出单位与词头） |
| `scripts/verify_numbers.py` | LaTeX/表达式 → 安全求值；数值、单位、数量级核验；verdict |
| `scripts/validate_outputs.py` | 硬门禁：覆盖、结构、符号分型/引文/来源、推导、数值重算一致性、claims、状态 |
| `scripts/assemble_outputs.py` | 生成全部交付文件与契约映射、`result.json`、二进制检查 |
| `scripts/selfcheck.py` | 合成案例端到端自检（正例 + 负例 + 无公式材料分支） |
| `reference/input_contract.md` | 输入形态、锚点、输出契约、`result.json` 字段 |
| `reference/schemas.md` | `equations/symbols/derivations/numeric_checks/claims` 字段与校验规则 |
| `reference/method_notes.md` | MathML→LaTeX 约定、结构/语义检查、符号原子、单位引擎、状态语义、误判防护 |
| `templates/*.json` | 各分析文件的起写模板 |
| `examples/` | 合成输入与示例输出（**明确标注示例，非正式案例答案**） |

## 限制

- MathML→LaTeX 转换覆盖常见结构（mfrac/msup/msub/msubsup/msqrt/mroot/mfenced/mtable/
  munder/mover/munderover/mrow/mi/mn/mo/mtext/semantics）；罕见结构（如 mlongdiv、menclose
  变体）可能转换不完整，会保留原文并提示，需人工核对。
- 结构校验是“叶节点 + 结构计数 + 语义求值”的组合检查，不替代人工审读；语义检查在
  变量切分不同（如 `RT` 与 `R\cdot T`）时返回 not_comparable，仅做结构检查。
- 数值核验只支持可用 LaTeX→Python 表达的公式（四则、幂、根、常见初等函数）；求和/积分/矩阵
  不自动求值，需在 `numeric_note` 说明。
- 单位引擎覆盖常见 SI 单位与词头；未知单位如实报 `unverifiable`。
- 不联网、不下载、不执行外部代码；解释文字由 Agent 依据原文与结构写，脚本不生成领域解释。
