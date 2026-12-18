---
name: multi-paper-comparison
description: 读取 comparison-workorder 与多篇论文语料，把同一研究问题下的论文落到统一的共同字段（task/dataset/material/pollutant/metric/units/budget/method/conclusion/limitation 等，按 workorder 为准），逐格抽取并保留精确的 source_document_id + paragraph_id 与逐字引文；定量整合前先逐门控检验可比性（任务、指标、单位、材料、污染物、预算、数据集），只对全部已报告且一致的组做合并，未报告与不可比条件全部保留、不跨数据集/染料/材料合并；回答 workorder 的问题并给出可回溯证据。适用于「比较这几篇论文 / 做一个对比表或方法矩阵 / 这些结果能不能放在一起比 / 结论冲突来自什么条件差异 / 综合多篇论文的证据」等请求；输出 comparison_matrix.json/csv/md、comparability.json、synthesis.json、evidence_cards.json、answers.md、report.md 与符合 output_contract 的 result.json。
---

# 多文档比较与整合：共同字段矩阵 + 可比性门控

先把多篇论文落到**同一套字段**上（每格有 `source_document_id#paragraph_id` 与逐字引文），再在
任何数字合并之前逐门控检验可比性（任务、指标、单位、材料、污染物、预算、数据集）；只有全部门控
都**已报告且一致**的论文才能进入同一可比组做定量整合；**未报告与不可比的条件全部保留**，不跨
数据集/材料/污染物合并，不用单篇总结冒充多文档比较。

## 何时使用

- 「比较这几篇论文」「做共同字段对比表 / 方法矩阵 / 证据卡片」「这些数字能不能放一起比」
  「为什么结论不一致」「综合多篇论文的证据」「哪几篇支持某个结论」。
- 输入：`/input/case.json`（`case_id`、`output_contract`）与 `/input/task.md`、
  **`/input/comparison-workorder.json`（字段、比较维度、文档清单、问题/目标、等价/别名词表）**，
  以及 `/input` 下的论文语料（PDF / XML / TXT / MD / JSON / CSV，可能在 `corpus/` 或
  `artifacts/` 下）。

**不适用**：只读一篇论文做摘要；把不同指标/单位/污染物的数字强行放进同一列比较；替用户下
领域结论而不回到原文；修改论文数字。**不提交预制答案**。

## 不可违反的规则

1. **先读 workorder**：字段（`fields`）、可比维度（`comparability_dimensions`）、文档清单
   （`documents`）、问题/目标（`targets`）、别名词表（`equivalence`/`aliases`）都以
   `workorder_summary.json` 为准；未给时用默认字段。**字段名必须与 workorder 完全一致**（大小写
   敏感），不要自创近似字段。
2. **逐格有来源**：每个 `(source_document_id, field)` 都必须有状态：
   `reported`（值 + `paragraph_id` + 逐字 `quote`）｜`not_reported`（`value=null` + `note` 说明
   在哪里找过/为何没有；**绝不能写 0**）｜`unclear`（`paragraph_id` + 逐字 `quote` + 说明）｜
   `not_applicable`（`note` 写原因）。引文必须来自该段原文（规范空白后可查；多段用 `...` 连接，
   每段都要能查到）。
3. **精确 ID**：`source_document_id` 用 workorder 给出的 ID；`paragraph_id` 用 `corpus.txt` 中
   `[ID#pNNN]` 的**原样**段落 id（XML/结构化 JSON 会给出来源自带 id，不要改写；纯文本/PDF 的
   `pNNN` 是抽取器分配的，照抄）。不要用文件名、行号、页码代替 `paragraph_id`。
4. **一个单元格一个事实**：`value` 只放该字段对应的值（数值字段保留数值，单位放 `unit`）；不要
   把一个单元格写成整段结论；`conclusion`/`limitation` 可放短句并带引文。
5. **可比性先于整合**：可比性由 `check_comparability.py` 确定性判定——两个文档在**所有**门控维度
   上都 `reported` 且归一化后相等才算可比；任何门控未报告 → 不合并；任何门控不同 → 不可比并列出
   差异维度。**不得手改 `comparability.json`/`synthesis.json`**，它们由矩阵重算得到；改了会被
   校验器发现。
6. **只合并可比组**：定量统计（n/min/max/mean/SD）只在可比组内计算；组内某数值字段单位不一致或
   缺失时该字段不合并；文本字段（conclusion 等）只并列展示。**不跨组、不跨数据集/染料/材料/
   污染物/预算合并**。
7. **单篇总结不算多文档比较**：至少两篇文档有 `reported` 单元格；不够时如实写 `partial` 并说明。
8. **保留未报告与不可比**：`excluded`、`unreported_gates`、`difference_reasons` 必须保留在交付
   中（脚本会自动写入报告）；不许为了“好看”把不可比文档塞进同一组。
9. **问题回答有证据**：workorder 有 `targets`/`questions` 时写 `work/answers.json`——每条
   `answer` + `evidence`（`source_document_id#paragraph_id` 或 `{source_document_id, paragraph_id, quote}`）；
   跨文档结论标 `"cross_document": true` 且证据须覆盖 ≥2 篇文档。不得写无来源数字或泛泛结论。
10. **诚实状态**：`ok`（≥2 篇有 reported 单元格、验证通过、可比性与整合已计算）｜`partial`
    （缺单元格/校验问题/文档不足 2 篇或声明不完整）｜`insufficient_evidence`｜`failed`。
    不编造缺失文档内容；workorder 列出但未提供的文档记为 `file_not_supplied`。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 目录 | `/skills/weekly-skill`（含 `SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`、`/input/task.md`、`/input/comparison-workorder.json`、语料文档（PDF/XML/TXT/MD/JSON/CSV） |
| 工作目录 | `/app/work` |
| 输出目录 | `/app/output` |
| 预算 | 64 次模型请求、900 秒、每次 16384 token；先出可交付结果再迭代 |
| 资源限制 | 文本资源 ≤50 文件、单文件 ≤500KB、总计 ≤2MB、无符号链接；仅 Python 3 标准库 |
| 输出 | `comparison_matrix.json`、`comparison_matrix.csv`、`comparison_matrix.md`、`comparability.json`、`synthesis.json`、`evidence_cards.json`、`answers.md`、`report.md`、`run_notes.json`、`result.json`；按 `output_contract` 映射 |
| result.json | **必含 `case_id` + 每个 `output_contract` 字段**；另含 `status`、`status_reason`、`documents`、`fields`、`dimensions`、`matrix_counts`、`comparability_summary`、`synthesis_summary`、`answers`、`limitations`、`missing_documents`、`sources`、`validation` |
| 状态 | `ok`｜`partial`｜`insufficient_evidence`｜`failed`（由 `assemble_outputs.py` 依事实填写） |

脚本仅用 Python 3 标准库；PDF 优先 `pdftotext`/PyMuPDF/pdfplumber/pypdf，缺失时内置回退；
DOCX 用 zip+XML；XML 用 ElementTree（保留元素 `id` 作为 `paragraph_id`）；结构化 JSON 语料
（`documents/papers` 下含 `paragraphs` 列表）直接保留其文档与段落 id。

## 工作流（按顺序执行，命令可直接复制）

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
```

### Step 0 — 环境与输入侦察

```bash
python3 "$SKILL/scripts/probe_env.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
```

读 `/input/task.md` **与 `/input/comparison-workorder.json` 原文**。记下 `CASE_ID`、
`OUTPUT_CONTRACT`、是否有 workorder、文档清单（`source_document_id` ↔ 文件）。

### Step 1 — 抽取语料（语料锚点 + workorder 归一化）

```bash
python3 "$SKILL/scripts/corpus_extract.py" --input "$I" --work "$W"
```

输出并阅读：

- `$W/workorder_summary.json`：`fields`、`dimensions`、`documents`、`targets`、`equivalence` 与
  原始 workorder（`raw_by_path`）。`defaulted_fields`/`defaulted_dimensions` 为 true 表示
  workorder 没给，用了默认字段——仍以 `raw_by_path` 的原文为准核对。
- `$W/corpus.json`：`documents[]`——`source_document_id`、`file`、`title`、`status`、
  `paragraphs[{paragraph_id, text, chars, anchor}]`；`missing_documents` 为 workorder 列出但未提供
  文件的条目。
- `$W/corpus.txt`：可读全文，段落前缀 `[source_document_id#paragraph_id]`——**后续引文从这个文件
  逐字复制**。

打印解读：`DOCUMENTS: N | PARAGRAPHS: M`；`MISSING_DOCUMENTS`；`less than 2 documents` 警告。
XML/结构化 JSON 的 `id_origin.paragraphs` 会标明 `source_or_assigned` 或 `element_id_or_assigned`；
若文档自带段落 id，**必须沿用**。

### Step 2 — 写逐格抽取 `extractions.json`

**通读 `corpus.txt` 全部文档**（长文用 read 分批读；不要只看摘要/标题）。按
`reference/schemas.md` 写 `$W/extractions.json`：每个文档 × **workorder 的每一个字段** 一个单元格。

字段名 = workorder 的 `fields[].name`（例如 `task`、`dataset`、`material`、`pollutant`、`metric`、
`units`、`budget`、`value`、`conclusion`、`limitation`——以 `workorder_summary.fields` 为准）。

抽取要点：

- 先抽取**门控维度**（`workorder_summary.dimensions`，如 `task`/`metric`/`units`/`material`/
  `pollutant`/`budget`/`dataset`）：它们的值必须来自原文，且尽量用原文措辞，使“相同条件”真的
  相同（例如两篇都写 `500 USD`、都写 `removal efficiency`、都写 `percent`）；不要为了凑可比把
  不同条件“翻译”成同一个值。
- 指标值（如 `value`）与 `metric`/`units` 分开：`metric` 写指标名称（`removal efficiency` /
  `adsorption capacity` / `residual concentration`），`units` 写单位（`percent` / `mg/g` /
  `mg/L`），`value` 写数值并在 `unit` 字段带单位。
- 原文没有的字段：`status: not_reported`，`value: null`，`note` 写“通读全文未见/只给范围没给数值”
  等；有模糊表述（如 “about 90%” 或互相矛盾的区间）→ `unclear` + 段落/引文 + 说明。
- 引文：从 `corpus.txt` 对应 `[ID#pNNN]` 段落**逐字复制**一段连续文本（不要改数字或单位）。
- 每个引文与 `paragraph_id` 必须能在 `corpus.json` 中解析；没有来源的“常识”不要填进单元格。

### Step 3 — 建矩阵并修正报错

```bash
python3 "$SKILL/scripts/build_matrix.py" --work "$W"
```

必须 `RESULT: PASS`。`$W/matrix.json` / `matrix.csv` 是矩阵；报错逐条修 `extractions.json` 重跑：

| 报错 | 修法 |
|---|---|
| `paragraph_id not in D1 paragraphs` | 抄 `corpus.txt` 里该文档的 `[D1#pNNN]` 原样 id |
| `reported requires a verbatim quote` / `quote not found in …` | 从该段逐字复制（可截连续片段） |
| `not_reported requires a note` | 写清检索范围/缺失原因 |
| `unreported value recorded as 0` | `value` 改 `null` |
| `cell (D1, budget): status … not in …` | 状态只用 `reported/not_reported/unclear/not_applicable` |
| `missing cell (D1, metric)` | 每个文档 × 字段都要有单元格 |
| `field not in workorder fields` | 字段名按 `workorder_summary.fields` 原样写 |
| `placeholder text` | 删掉 TODO/TBD/待补充 |

### Step 4 — 可比性判定与整合（确定性脚本，不要手改输出）

```bash
python3 "$SKILL/scripts/check_comparability.py" --work "$W"
```

输出 `$W/comparability.json`（每个文档的门控取值、两两判定、可比组、未报告组、不可比单例）与
`$W/synthesis.json`（只在可比组内做数值统计；`excluded` 列出未合并文档与原因）。阅读：

- `PAIRS: … comparable | … noncomparable | … unreported`；
- `COMPARABLE GROUP G1: [D1, D2]`、`NONCOMPARABLE SINGLETON`、`UNREPORTED GATE GROUP`；
- `SYNTHESIS G1 … numeric_pooled={...}` 与 `pooled_docs`。

规则（脚本实现）：可比 = 所有 `dimensions` 都 `reported` 且归一化后相等（应用 workorder 的
`equivalence`/`aliases`）；未报告门控 → 不合并；门控不同 → 不可比并列出差异。**不要**为了让更多
文档合并而修改 workorder/矩阵里的值；若发现抽取错误，回到 Step 2 修 `extractions.json`，再重跑
Step 3–4。

如果 workorder 给了别名词表（例如 `mg/L` 与 `mg L-1` 等价），`workorder_summary.equivalence`
会带入；没有就别词表时就按原文措辞判断（拿不准就保持不可比并说明，不要自行换算后合并）。

### Step 5 — 回答问题与写总览

- `$W/answers.json`（workorder 有 `targets`/`questions` 时必写）：每条
  `{id, question?, answer, evidence:[{source_document_id, paragraph_id, quote?}], cross_document?, note?}`。
  跨文档结论标 `"cross_document": true` 且证据覆盖 ≥2 篇；答案里每个数字都能在证据段落或
  `synthesis.json` 的组内统计中找到依据。
- `$W/overview.json`：`{status, summary, limitations}`。`status` 用 `ok` 只在 ≥2 篇有 `reported`
  单元格且校验能通过时；缺数据/文档不全用 `partial` 并写 `limitations`（如 workorder 列出的文档
  未提供、只覆盖部分字段）。

### Step 6 — 校验门禁

```bash
python3 "$SKILL/scripts/validate_outputs.py" --work "$W"
```

必须 `RESULT: PASS`。常见 `ERROR` 与修法：

| 报错 | 修法 |
|---|---|
| `matrix: …` | 按 Step 3 的表修 `extractions.json` 重跑 `build_matrix.py` |
| `quote not verbatim in D2#p004` | 从该段逐字复制；改回正确段落 id |
| `single-paper summary: only 1 document(s) have reported cells` | 把其余文档的 reported 单元格补齐（确实没有就保留 not_reported，但至少 2 篇要有可报告字段） |
| `unreported value recorded as 0` | `value` 改 `null` |
| `comparability.json differs from a fresh deterministic recomputation` / `synthesis.json differs …` | 不要手改这两个文件；重跑 `check_comparability.py`（先修矩阵） |
| `synthesis pools noncomparable/unreported document …` | 说明有人把不可比文档塞进组；以重算结果为准 |
| `answer Q1: evidence … not found in corpus` | 用 `corpus.txt` 中的 `[ID#pNNN]` |
| `answer Q1: marked cross_document but evidence covers only […]` | 跨文档结论给 ≥2 篇文档的证据 |
| `answer Q1: evidence list required` | 给每条答案加证据 |
| `workorder has questions/targets but answers.json has no answers`（warn） | 补 `answers.json` |
| `document … listed in workorder but no file supplied`（warn） | 在 `overview.limitations` 如实写明 |

### Step 7 — 组装交付

```bash
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

`RESULT: PASS` 才算完成。检查输出目录：矩阵三件套、`comparability.json`、`synthesis.json`、
`evidence_cards.json`、`answers.md`、`report.md`、`run_notes.json`、`result.json` 与契约字段映射
文件都存在；`result.json` 含 `case_id` + 全部 `output_contract` 字段；**输出目录只有文本文件**。

### Step 8 — 异常与降级

| 情况 | 处置 |
|---|---|
| workorder 字段未给/格式未知 | `workorder.py` 尽力解析并在 `raw_by_path` 保留原文；打印 `defaulted_fields` 时以原文为准，必要时在 `extractions.json` 直接用原文的字段名（校验器按 workorder 字段） |
| workorder 列出的文档没有文件 | `corpus.json` 标 `file_not_supplied`、矩阵自动填 `not_reported` + note、`missing_documents` 保留；在 `limitations` 写明，不编造该文档内容 |
| PDF 解析失败/低质量 | `probe_env` 显示路线；用 harness PDF 工具/OCR；仍不可读就在 `limitations` 写明，单元格记 `not_reported`（不猜） |
| 同一个值在两处写法不同（如摘要 92%、结论 92.0%） | 以最明确的一处为 `value` 并引文；另一处可在 `note` 提及；若互相矛盾且无法判定 → `unclear` + 说明 |
| 结论方向相反/强度不同 | 保留两篇的 `conclusion` 文本与引文；在 `answers.json`/`overview.summary` 说明差异来自哪些门控/条件；不要强行合并 |
| 文档主题不相关 | 仍按字段抽取（多为 `not_reported`）；在 `limitations` 说明；不要把无关文档与相关文档合并 |
| 同一论文多版本 | 视为不同文档/版本（不同 `source_document_id` 或 note 说明版本关系），不要重复计入同一可比组统计；必要时在 `overview.limitations` 说明 |
| 超长语料/文档多 | 先保证每篇 × 每个字段都有状态（`not_reported` 也算），再补全 reported 的引文与解释；保可交付 |

### 效率建议（64 请求 / 900 秒内）

- Step 0–1 各一条命令；读 `corpus.txt` 与 workorder 原文是主要阅读成本，之后一份 `extractions.json`
  写完（必要时拆成两份 write）。
- `build_matrix` 的报错通常集中在引文/段落 id；一次修完再重跑。
- `comparability`/`synthesis` 全自动；不要手写报告或统计表。
- `answers.json` 只回答 workorder 的问题（通常 1–3 条）；`overview.summary` 2–4 句。
- 时间不够时优先保住：完整矩阵（所有单元格有状态）→ 可比性 → 至少两篇的可比组 → answers →
  最后补解释与限制。

## 本地自检

```bash
python3 "$SKILL/scripts/selfcheck.py" --work /app/work
```

用合成 4 篇论文语料（D1/D2：罗丹明 B + TiO2 + dataset A + 去除效率 percent + 500 USD；
D3：亚甲基蓝 + ZnO + mg/g + dataset B；D4：dataset C、mg/L、预算未报告）跑通：抽取 → 矩阵 →
可比性（D1+D2 可比组，mean=93.5；D3/D4 不合并）→ 校验 → 组装；再跑 12 个负例（把 D3 塞进
可比组、手改可比性、错 paragraph_id、伪造引文、未报告写 0、缺单元格、单篇总结、错误答案证据、
跨文档单来源、reported 缺引文、not_reported 缺 note 等）。预期 `RESULT: PASS (51/51 checks)`。
合成案例**不是**隐藏/正式案例。

## 文件分工

| 路径 | 作用 |
|---|---|
| `scripts/skillkit.py` | 标准库工具：JSON/文本、PDF/DOCX/XML 抽取、输入发现、契约字段映射 |
| `scripts/probe_env.py` | 环境探测 |
| `scripts/discover_input.py` | 扫描 `/input`：`case_id`、`output_contract`、文件清单 |
| `scripts/workorder.py` | 解析 workorder/case：字段、维度、文档条目、targets、equivalence；保留原文 |
| `scripts/corpus_extract.py` | 语料 → `corpus.json`（精确文档/段落 id + 锚点）+ `corpus.txt` |
| `scripts/build_matrix.py` | `extractions.json` + corpus → `matrix.json/csv`，逐格校验（段落/引文/状态/占位符） |
| `scripts/check_comparability.py` | 门控归一化、两两判定、可比组/未报告组/不可比单例；可比组内统计；`comparability.json`/`synthesis.json` |
| `scripts/validate_outputs.py` | 硬门禁：矩阵完整性/引文、多文档要求、可比性与整合重算一致、不跨组合并、answers 证据、状态 |
| `scripts/assemble_outputs.py` | 生成全部交付、`result.json`、契约映射、二进制检查 |
| `scripts/selfcheck.py` | 合成 4 篇语料端到端自检（正例 + 14 负例） |
| `reference/input_contract.md` | 输入形态、workorder、锚点、输出契约、`result.json` |
| `reference/schemas.md` | `extractions.json`、`answers.json`、`overview.json` 与输出字段、校验规则 |
| `reference/comparability_rules.md` | 可比性规则、归一化/别名、合并边界、冲突与未报告处置、误判防护 |
| `templates/*.json` | `extractions`、`answers`、`overview` 起写模板 |
| `examples/` | 合成输入与示例输出（**标注示例，非正式案例答案**） |

## 限制

- 可比性判定是**字符串归一化**（小写、空白/标点归一、workorder 别名词表）后的相等判定，不做
  数值单位换算（例如 `mg/L` 与 `µg/L` 不自动视为等价），除非 workorder 的 `equivalence` 明确
  给出；这是保守设计，避免把不同口径合并。
- 定量整合只给可比组内同一数值字段的 n/min/max/mean/SD(pop)，不做加权、异质性检验或
  meta-analysis；组内字段单位缺失/不一致时该字段不合并。
- 段落切分：纯文本/PDF 按空行分块并分配 `pNNN`；若 workorder 或语料期望特定段落 id，须由
  XML/结构化 JSON 的原始 id 提供（抽取器会保留）。PDF 表格/图内数值不自动抽取，需人工从
  抽取文本核对；扫描件需 OCR。
- 若 workorder 的 schema 与默认字段不同（字段名/结构特殊），`workorder.py` 的启发式可能落回默认
  字段；此时以 `raw_by_path` 原文为准，在 `extractions.json` 使用原文的字段名并核对
  `workorder_summary.fields`（必要时可手工把字段列表写入 `workorder_summary.json` 的 `fields`，
  校验器按它检查）。
- 不联网、不下载；不解释领域结论的正确性，只保证比较过程与来源可复核。
