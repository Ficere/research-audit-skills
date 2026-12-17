---
name: paper-logic-argument-audit
description: 对论文/科研稿件做逻辑与论证质量审查：抽取主张与证据、核对引用支持、方法设计、统计报告、论证链、学术规范与跨章节一致性，逐条产出带原文摘录、精确定位、可解释严重度和可执行修改建议的问题清单。适用于「审查这篇论文的逻辑/论证/证据/引用/统计/前后一致性」「审稿式质量检查」「找出结论超出数据、引用不支持、承诺未交付」等请求；输出 review_report.md、findings.json、evidence.json、checklist.json、claims.json 与符合 output_contract 的 result.json。
---

# 论文逻辑与论证审查：发现问题，也给出证据

把一个稿件变成一份**可复核的审查报告**：每条问题都能回到原文某一句话，有定位、有类型、
有可解释的严重度、有能直接执行的修改建议，并如实标出待复核项和未检查项。

流程：`发现输入 → 抽取带块锚点的全文 → 扫描候选线索 → 建主张-证据矩阵 → 六类检查+跨章节
一致性逐条审查 → 逐字引文/定位/建议门禁 → 组装交付`。脚本只做取证、候选提示和校验；
**判断由你（Agent）读完全文后做出**，不得把候选线索直接当结论，也不得套用任何预置答案。

## 何时使用

- 「审查这篇论文的论证/逻辑/证据链」「找出结论超出数据、引用不支持、统计分析有问题、
  前后不一致的地方」「像审稿人一样给逐条意见」「做一次论文质量审查」。
- 输入含论文 PDF/DOCX/全文文本 + `case.json`（`output_contract`）与 `task.md`。

**不适用（明确不做）**：文字润色/语言表达优化；查重与学术不端判定；参考文献格式规范；
原始数据重分析或统计复算；投稿策略/期刊选择；从零代写论文。

## 不可违反的规则

1. **只报真实存在的句子**：`quote` 必须逐字来自稿件（可用 `...` 连接同一段的两处）；
   `validate_findings.py` 会在规范化全文里匹配，匹配失败 = 必须改，不许绕过。
2. **定位到可核对粒度**：章节 + 页 + 段块 `block_id`（`paper.txt` 的 `[bNNNN]`）+ 句序号；
   不能只写“讨论部分”。
3. **区分四类**：事实/逻辑错误（`error`）、证据不足（`insufficient_evidence`）、规范问题
   （`norm`）、建议性意见（`suggestion`）；无法确认的标 `unverifiable` 或 `status=needs_review`。
4. **主张分来源**：作者自己的结论、转述他人观点（有引用）、明确标注的假设，三者不能混为一谈；
   不要把对照/假设/他人观点误报为作者自相矛盾。
5. **结论强度 ≤ 证据强度**：观察性/横断面/单臂设计不能支撑因果表述；小样本/单中心不能
   支撑“proves/first/always”。但作者已声明的局限不要再重复报成新问题。
6. **建议必须可执行**：写清改哪一句、改成什么表述、补哪项证据/报告、把哪个结论降级；
   禁止“建议加强论证/完善方法”这类空话。
7. **不编造**：参考文献、数据、图表数值、审稿意见都不臆造；找不到就标待复核/未检查。
8. **诚实状态**：没读完全文、没解析出图表、扫描件无文本，都写进 `unchecked`/`limitations`；
   状态只能是 `ok` / `partial` / `blocked` / `failed`（由脚本按实情生成）。
9. **不提交、不联网找答案**：只读 `/input` 与 Skill 自带资源，交付 `/app/output`。
10. **不预置答案**：本 Skill 不包含任何固定案例的结论；3 个案例各自从真实输入运行。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 目录 | `/skills/weekly-skill`（本包根目录，含 `SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`（含 `case_id`、`output_contract` 等；稿件可能是 `/input` 下的 PDF/DOCX/TXT/MD，或 `case.json` 内的长文本字段）、`/input/task.md` |
| 工作目录 | `/app/work`（所有中间产物） |
| 输出目录 | `/app/output`（最终交付） |
| 运行环境 | Python 3（脚本仅用标准库）；PDF 优先 `pdftotext`/PyMuPDF/pdfplumber/pypdf，缺失时用内置提取器；DOCX 用 zip+XML 解析 |
| 预算 | 64 次模型请求、900 秒、每次响应 16384 token（含推理）；**先保全可交付结果，再迭代** |
| 资源限制 | 文本资源 ≤50 个文件、单文件 ≤500KB、总计 ≤2MB；无二进制/符号链接 |

**输出**（脚本按 `case.json.output_contract` 映射文件名；默认同时写这些）：

- `/app/output/review_report.md`：审查报告（结论摘要、覆盖表、问题清单、逐条证据与建议、
  主张-证据矩阵、待复核、未检查/限制、方法记录）
- `/app/output/findings.json`、`evidence.json`、`checklist.json`、`claims.json`、`audit_log.md`
- `/app/output/result.json`：**必须含 `case_id` + `output_contract` 的每个字段**（值为相对路径），
  另含 `status`、`summary`、`finding_items`、`checks`、`pending_review`、`unchecked`、
  `limitations`、`sources`、`run`。

**结果状态**：`ok`（全文可读且已产出审查）｜`partial`（有发现但解析/覆盖不完整）｜
`blocked`（扫描件/无文本层，需 OCR）｜`failed`（未找到或无法读取稿件）。`review_status` 另记
`issues_found` / `no_findings_recorded`。**状态由 `assemble_outputs.py` 按解析与校验结果填写，
不要手改。**

## 工作流（按顺序执行；每步命令可直接复制）

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
```

### Step 0 — 侦察环境与输入（1–2 步）

```bash
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
```

- 记下 `PDF_ROUTE` / `OCR_ROUTE`；看 `CASE_ID`、`MATERIAL_FILES`、`OUTPUT_CONTRACT`（字段 → 文件名）。
- 完整读 `$I/task.md`（它可能给出每案的检查重点/facets；把其中要求逐条纳入审查）。
- `case.json` 可只读关键字段（`case_id`、`output_contract`、材料路径、题目约束），无需整段复述。
- 若 `discover_input.py` 没找到稿件文件，检查 `case.json` 里是否有长文本字段，
  `extract_paper.py` 会自动回退读取。

### Step 1 — 抽取带锚点的全文

```bash
python3 "$SKILL/scripts/extract_paper.py" --input "$I" --work "$W"
```

输出 `$W/paper.txt`（每段前缀 `[bNNNN]`，标题行也在其中）、`$W/paper.json`（来源、解析状态、
块、章节、参考文献列表、统计）。看 `PARSE_STATUS`、`SECTIONS`、`REFERENCES`、`WARNING`。

- `ok`：继续。
- `low_quality`：文本层可能乱码/字体编码问题。若 harness 提供 PDF 读取工具，用该工具读原文，
  `--material <文本文件>` 重新抽取；否则在限制中写明，仅基于可读部分审查。
- `empty_or_scanned`：无文本层。若 `OCR_ROUTE` 可用（`pdftoppm` + `tesseract`）先 OCR；
  仍不行则 `status=blocked`（见 Step 7 异常），**不要凭题面/文件名编造内容**。
- `failed`/`empty`：未找到可读稿件，走 Step 7。

### Step 2 — 通读全文（不可省略）

读 `$W/paper.txt` **全文**（长文用 read 工具的 offset/limit 分块读，直到最后一个 `[bNNNN]`）。
不要只读摘要和结论；跨章节问题只在全文比对时才能发现。记录：
- 总块数 / 已读块数（写入 `run_notes.json` 的 `coverage`）；
- 稿件类型（实证论文/综述/方法学/短文）、学科、章节结构、是否缺章节；
- 任何解析问题（参考文献为空、无表格、公式乱码）。

### Step 3 — 扫描候选线索（脚本给线索，不给结论）

```bash
python3 "$SKILL/scripts/scan_signals.py" --work "$W"
```

输出 `$W/sentences.json`（每句的 `sid`/块/章节/页）、`$W/signals.json`（主张种子、承诺句、
引用调用、数字、n 值、设计线索、缺失章节、缩写）、`$W/candidates.json`（候选线索 `C01…`，
每条带 quote/locator/why/verify）。

候选线索只是**待核对线索**：每条必须回原文确认（支持就转成 finding，不成立就丢弃），
并且**还要自己补充候选之外的语义问题**（例如方法自相矛盾、图表与正文不符、结论与摘要不同调）。
候选的 `verify` 字段写了该条具体怎么核实。

### Step 4 — 逐条审查（核心，按清单做）

先读 `$SKILL/reference/checklist.md` 与 `$SKILL/reference/severity_rubric.md`、
`$SKILL/reference/false_positive_guardrails.md`（落入上下文即可，不必逐字复述）。

**4.1 建主张—证据矩阵**：从摘要、引言、结果、讨论、结论抽 5–15 条核心主张，写 `$W/claims.json`
（`claim_type`: author_claim/cited_claim/hypothesis；`strength`: causal/associative/descriptive；
`evidence`、`support`、`linked_findings`）。每条主张回答：证据在哪？够不够支撑这个强度？

**4.2 六类检查 + 跨章节一致性**（每类至少留下覆盖记录）：

| 类别 | 必须问的问题 |
|---|---|
| `fact` 事实核验 | 摘要/结果/讨论/结论的数字、分组、时间窗是否一致？测量方式/设计/方法描述是否前后一致？ |
| `citation` 引用支持 | 正文引用在参考文献表存在吗？被引文献类型/对象真的支持该断言吗？ |
| `method` 方法设计 | 设计能回答研究问题吗？对照、随机化、样本量、混杂、重复测查说明了吗？方法→结果口径一致吗？ |
| `statistics` 统计报告 | 每个 p 值有检验/统计量/自由度/n/CI 吗？significant 与 p 值一致吗？“trend”是否过度解读？n 是否矛盾？ |
| `argument` 论证链 | 有因果表述但设计不能识别因果吗？结论强度超数据吗？替代解释未排除？前提→结论跳跃？ |
| `norms` 学术规范 | 伦理/知情同意、利益冲突、资助、数据可用性、局限节、缩写定义、无依据的“首次”？ |
| `consistency` 跨章节 | 引言/摘要承诺的分析/终点在结果交付了吗？摘要与正文结论同强度吗？方法口径与结果一致吗？图表与正文对应吗？ |

**4.3 对每个候选线索 + 每个自己发现的问题**：写 finding（字段见
`$SKILL/reference/finding_schema.md`、模板 `$SKILL/templates/findings.template.json`）：

- `quote`：从 `paper.txt` 复制原句（不改写/不翻译/不省略关键词）；
- `locator`：`block_id`（`[bNNNN]`）、`section`、`page`，能写就写 `sentence_index`/`sentence_id`；
- `why`：证据是什么/缺什么；引用另一处原文时用引号写明；
- `severity` + `severity_basis`：按三问（是否影响主结论 / 是否无需新实验可修 / 是否影响可复现性）
  在 critical/major/minor 中选；避免全部同一档；
- `suggestion`：具体可执行（改哪句→改成什么；补什么证据/报告；把哪个结论降级）；
- `confidence`（high/medium/low）与 `status`（open/needs_review）。

**4.4 误报防护**：逐条查 `false_positive_guardrails.md`——有意对照、明确假设、转述他人观点、
已声明局限、如实报告的不显著结果、亚组 n、通用缩写、图表中的数字，都**不能**直接当缺陷报。

**4.5 覆盖与诚实**：每类检查写成 `work/checklist.json` 的记录（`checked_no_issue` / `issues_found`）；
没读到的内容写进 `work/run_notes.json` 的 `unchecked`/`limitations`；长文没读全时
`coverage.full_text=false` 且 `blocks_read < blocks_total`，不要把部分审查写成全文审查。

### Step 5 — 写文件并过校验门禁

```bash
# 用模板写：work/findings.json（必写）、work/claims.json、work/checklist.json、work/run_notes.json
python3 "$SKILL/scripts/validate_findings.py" --work "$W"
```

必须 `RESULT: PASS`。若报 `ERROR`（引文不逐字、`block_id` 不存在、建议太空、类别/类型/严重度
不合法、重复条目），按提示修改后重跑。`WARNING` 也要逐条看：缺类别覆盖就补 `checklist.json`；
严重度扎堆就按 rubric 重新校准；`why` 太短就补证据。

### Step 6 — 组装交付并检查

```bash
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

输出 `RESULT: PASS` 才算完成。检查：

- `ls -l "$O"`：契约文件 + `result.json` 都在且非空；
- `result.json` 含 `case_id` 与 `output_contract` 每个字段，`status` 与实情相符；
- `review_report.md` 的覆盖表与 findings 数一致，每条 finding 有 quote/定位/依据/建议；
- 若门禁 `FAIL`：按 `GATE_ERROR` 修（通常是校验未过、契约文件缺失或 findings 缺 quote/locator），
  不要绕过脚本手改状态。

### Step 7 — 异常与降级（不要猜、不要编）

| 情况 | 处置 |
|---|---|
| 找不到稿件 / 解析 `failed` | 写 `work/findings.json` = `{"findings": []}`、`checklist.json` 全 `not_recorded`、`run_notes.json` 写明原因；`validate`（空列表在不可读时仅警告）→ `assemble` → `result.json.status=failed`，报告第 7 节列未检查项 |
| 扫描件/无文本层 | 先试 `OCR_ROUTE`（`pdftoppm -png` + `tesseract`，或 harness 自带 PDF 读取/视觉工具）；成功则用 `--material ocr.txt` 重抽；失败则 `status=blocked`，不输出审稿意见 |
| 文本层乱码 `low_quality` | 试 harness PDF 工具或 `--material` 提供可读文本；仍不行只审可读部分并在限制写明，不报引文匹配失败的条目 |
| 超长稿件 | 分块读完所有 `[bNNNN]`；若确因预算未读完，记录 `coverage` 并显式写未读章节，状态 `partial` |
| 章节缺失 | 在限制/覆盖记录中列明；不要把“缺章节”本身都当 critical（规范类多为 minor） |
| 引用/文献无法获取 | 相关条目 `type=unverifiable` / `status=needs_review`，不臆造文献内容 |
| 图表数值不可读 | 不报“数字不存在”；在 `unchecked`/限制中说明仅依据正文可读部分 |
| `output_contract` 字段未知 | `discover_input.py` 生成映射，`assemble_outputs.py` 按映射写文件并在 `result.json` 填字段；检查 `CONTRACT:` 输出与 `result.json` |

### 收尾清单（提交前自查）

- [ ] `paper.txt` 全文已读，`coverage` 已记录；
- [ ] 六类 + `consistency` 在 `checklist.json` 中都有记录（或明确 not_recorded+限制）；
- [ ] 每条 finding 通过 `validate_findings.py`（逐字引文、定位、建议可执行、类型/严重度合法）；
- [ ] 候选线索逐条确认/丢弃，且补了语义发现；没有把假设/他人观点/对照组/已声明局限误报；
- [ ] 严重度有区分且 `severity_basis` 一致；
- [ ] `assembly` 门禁 PASS，`result.json` 含 `case_id` 与全部契约字段；
- [ ] 待复核、未检查、限制如实写入报告；
- [ ] 不提交/不上传，只交 `/app/output`。

## 效率建议（在 64 请求 / 900 秒内）

- 先跑完 Step 0–3 的 4 条脚本命令（各 1 次），再读 `paper.txt` 全文（1–3 次 read）；
- `candidates.json` / `signals.json` 用一次读取即可，不需要逐文件长读；
- 写 `findings.json`（一次 write）、validate（1 次，失败再修 1–2 次）、assemble（1 次）；
- 不要反复重写整篇报告——报告与 result.json 由 `assemble_outputs.py` 生成，你只维护结构化的
  `findings.json` / `claims.json` / `checklist.json` / `run_notes.json`；
- 若时间/请求接近上限：先把已核实的 findings 写盘并跑通 validate+assemble，保住可交付结果，
  再补充未覆盖项；在 `run_notes.json` 写明未完成部分。

## 本地自检

```bash
python3 "$SKILL/scripts/selfcheck.py" --work /app/work
```

用自造的合成案例（虚构论文 + TXT/DOCX/PDF/内联 JSON 四种输入 + 正反校验）跑通全链路，
不依赖隐藏案例。预期 `RESULT: PASS (36/36 checks)`。

## 文件分工

| 路径 | 作用 |
|---|---|
| `scripts/probe_env.py` | 运行环境探测（PDF/OCR 路线、工具与模块） |
| `scripts/discover_input.py` | 扫描 `/input`：`case_id`、`output_contract`、材料文件 → `input_manifest.json` |
| `scripts/extract_paper.py` | 抽取全文为 `[bNNNN]` 块 + 章节/参考文献/引用列表；识别扫描件/乱码/失败 |
| `scripts/scan_signals.py` | 句子锚点 + 候选线索（因果语言、承诺未交付、引用缺失、统计措辞、摘要数字等） |
| `scripts/validate_findings.py` | 引文逐字匹配、定位存在、字段枚举、建议可执行、去重、严重度/覆盖警告 |
| `scripts/assemble_outputs.py` | 生成报告/证据/清单/主张/日志/`result.json`，按契约写文件并做交付门禁 |
| `scripts/auditlib.py` | 文本规范化、句子切分、JSON 读写等共享函数 |
| `scripts/selfcheck.py` | 合成案例端到端自检（含负例与异常路径） |
| `reference/checklist.md` | 六类检查 + 跨章节一致性的逐项问题清单 |
| `reference/severity_rubric.md` | 严重度三问与类型（error/insufficient_evidence/norm/suggestion/unverifiable）定义 |
| `reference/finding_schema.md` | `findings/claims/checklist/run_notes/result` 的字段与示例 |
| `reference/false_positive_guardrails.md` | 误报防护（对照/假设/引用他人/局限/不显著等）与范围边界 |
| `templates/*.json` | 可直接复制的 findings/claims/checklist/run_notes 模板 |
| `examples/` | 合成输入与“示例输出”（非正式案例答案，均已标注） |

## 限制

- 判断质量取决于是否读完原文并逐条核对；脚本的候选线索是启发式（英文 + 常见中文模式），
  可能漏报，也可能给出需人工排除的候选（全部带 `verify` 提示）。
- 内置 PDF 提取器面向简单文本 PDF；复杂字体/扫描件需 `pdftotext`/PyMuPDF/OCR 或 harness
  自带 PDF 工具。图表数值不会从图片中提取。
- 不做数据重算、统计复算、查重、参考文献格式检查、文字润色与投稿建议。
- 不访问互联网；需要外部文献全文时无法获取，相关引用只能标 `unverifiable`。
