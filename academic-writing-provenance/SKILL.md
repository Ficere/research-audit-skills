---
name: academic-writing-provenance
description: 学术写作与改稿的「完成产物、保留来源」工作流：把任务说明与科研材料（PDF/DOCX/TXT/MD/JSON/CSV/BibTeX/RIS）抽成块锚定语料，先定计划再产出可编辑稿件/改写/润色/格式转换/引用整理/双语或结构化写作产物，并生成逐条事实→来源证据映射（逐字引文+块定位）、句子级修改记录、不确定性与符合 output_contract 的 result.json。适用于「按材料起草/改写摘要或章节」「保留事实和引用的润色」「按期刊格式改引文/参考文献」「中英双语或结构化摘要」「核对数字/引文/术语并留痕」等学术写作请求。
---

# 学术写作：完成产物，也保留来源

把写作任务变成**可编辑、可复核、可继续协作**的产物：先读事实底稿、受众、文体和格式约束，
再产出正文；每个数字、统计量、引用和关键论断都能回溯到材料块或明确记为推导/待确认；
改稿留句子级记录；材料不足、冲突和需要作者确认的内容明确标注。

本 Skill 不预置任何案例答案，也不伪造数据；它提供**流程、抽取/台账/门禁/组装脚本与文档**，
实际正文由 Agent 阅读材料后撰写。所有脚本只依赖 Python 3 标准库，任何输入下都能产出
`result.json`（含 `case_id` + `output_contract` 全部字段）。

## 何时使用

- 「用这些材料写摘要/背景/方法/讨论/cover letter」「把这份草稿改好并说明改了什么」
  「润色但不要改变事实」「按 XX 风格整理引用和参考文献」「翻译成中文/写成中英双语摘要」
  「把正文整理成结构化摘要/表格/JSON」「核对稿件里的数字、引用、术语来源」。
- 输入：`/input/case.json`（通常有 `case_id`、`task_instruction`、`output_contract`、
  可能的 `audience`/`genre`/`source` 等）、`/input/task.md`、`/input` 下任意材料
  （事实表、原稿、参考文献 .bib/.ris/.json/.csv、数据表、PDF/DOCX 等）。
- **不适用**：纯编程/数据分析任务；需要联网检索新文献才能回答的问题（本 Skill 只读输入材料）；
  需要作者本人决定的伦理/署名/利益冲突（只列为待确认项）。

## 不可违反的规则

1. **只认输入里的数字**：样本量、均值、SD、CI、p 值、日期、剂量、单位、篇幅数字等必须来自
   材料块；输入没有的写待确认或避开，不编造、不四舍五入成新数。计算得到的新数字必须写入
   `writing_plan.json` 的 `derivations`（公式+输入+结果+来源块），否则校验判失败。
2. **强度不升级**：关联≠因果；"may/suggests/in this sample/preliminary" 不能改成肯定语气；
   不能把单研究写成临床建议；改写/润色不得删掉局限性或置信区间。原文强度改变必须说明理由。
3. **引用跟着论断走**：重写句子时保留其引用标记；合并/拆分句子时引用跟随其所支持的论断；
   不添加材料不支持的引用；参考文献条目从材料中的 BibTeX/RIS/CSV/JSON 元数据构建，缺字段
   写不确定性，不编造作者/年份/卷期/页码/DOI。
4. **改稿逐条留痕**：revision/polish/format/citation/bilingual 任务，每条实质修改写
   `change_log.json`（`before` 逐字来自草稿、`after` 逐字来自交付物、`reason`、`locator`）；
   起草任务写 `source_decision`（哪段来自哪个块）与 `omission`（有意省略的事实）。
5. **证据逐字可核**：`evidence_map.json` 的每条 `quote` 必须是源块的逐字子串、`block_id`
   必须存在、`claim` 必须出现在交付物中（可用 `…` 连接两个逐字片段）。数字与引用的证据由脚本
   自动从台账生成，关键论断/定义由 Agent 补充。
6. **角色和格式服从题面**：动作类型（生成/改写/润色/格式/引用/双语/结构化）、体裁、受众、
   语言、篇幅、必需章节/字段、引用风格、输出文件名一律以 `task.md`/`case.json` 为准；
   题面没写才用 `reference/workflow.md` 的默认值。`output_contract` 的每个字段都必须出现在
   `result.json` 里；脚本不支持的未知字段用 `work/<field>.md|json` 或 `work/contract_values.json` 提供。
7. **诚实状态**：材料缺失/解析失败/相互冲突/指令含糊/需要作者确认 → 写进 `uncertainties.json`
   和 `limitations`；没读到的内容不写"已核对"；`status` 只有 `ok|partial|failed`，由脚本按实情填。
8. **不提交预制答案**：3 个固定案例各自从真实输入运行；只交 `/app/output` 的本次产物。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 目录 | `/skills/weekly-skill`（`SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`、`/input/task.md`、`/input` 下材料 |
| 工作目录 | `/app/work` |
| 输出目录 | `/app/output`（最终产物；`result.json` 必含 `case_id` + 全部 `output_contract` 字段） |
| 预算 | 64 次模型请求、900 秒、每次回复 16384 token；先保存可交付结果，再迭代改进 |
| 资源限制 | 文本资源 ≤50 个文件、单文件 ≤500KB、总计 ≤2MB、无符号链接；仅 Python 3 标准库 |
| 输出文件 | `deliverable.md`、`evidence_map.json`、`change_log.json`、`uncertainties.json`、`sources.json`、`references.json`、`verification.json`、`result.json`（+ 题面要求的文件名/契约字段文件） |
| 状态 | `ok`（有交付物且校验 PASS）｜`partial`（有交付物但校验有问题/有未覆盖）｜`failed`（无交付物）——由 `assemble_outputs.py` 填写 |

唯一必需的外部工具是 `python3`（标准库）。PDF 抽取优先 `pdftotext`，其次 PyMuPDF/
pdfplumber/pypdf，最后内置回退；若都失败，按「异常与降级」处理。**不要安装第三方包**。

## 工作流（按顺序；命令可直接复制）

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
```

### Step 0 — 环境与输入侦察（2 条命令）

```bash
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
```

记下输出：`CASE_ID`、`OUTPUT_CONTRACT`、`MATERIALS`、`TASK_MD`。用 read 工具完整读
`$I/task.md` 和 `$W/case_text.txt`（`case.json` 全部字符串叶子，带 JSON 路径）。
`case.json` 里可能有 `task_instruction`、`output_contract`、`audience`、`genre`、
`constraints`、`requirements`、`source` 等键；只信真实内容，不靠键名猜答案。

### Step 1 — 抽取全部材料为块锚定语料

```bash
python3 "$SKILL/scripts/extract_materials.py" --input "$I" --work "$W"
```

输出：

- `$W/materials.txt`：按 `[bNNNN]` 块锚定的全部材料（含 `case.json` 字符串、`task.md`），
  每个块头写明 `文件 | 定位`（PDF 页码 / JSON 路径 / block）；
- `$W/materials.json`：块索引（`id, file, locator, text`）+ 文件清单（sha256、字节数、抽取路线）+ `errors`；
- 看输出里的 `FILES=`/`BLOCKS=`/`ERRORS=`。PDF 页文本若乱码（内置回退质量有限），
  先用 harness 的 PDF/OCR 工具或 `pdftotext` 重抽；仍不可读则在不确定性里列出。

### Step 2 — 建立写作计划 `$W/writing_plan.json`（写之前先定契约）

读 `materials.txt` 的关键块与 `task.md`，按 `reference/workflow.md` 分类任务并写计划
（模板 `templates/writing_plan.template.json`，字段见 `reference/schemas.md`）：

- `task_type`：`draft|revision|polish|format|citation|bilingual|structured|mixed`；
- `language`、`genre`、`audience`、`deliverable_file`（默认 `deliverable.md`）、
  `deliverable_output_name`（题面要求特定文件名时填）；
- `constraints`：`min_words`/`max_words`、`required_sections`（题面要求的章节/字段名）、
  `must_include`、`must_avoid`、`required_format`、`require_citations`、
  `require_change_log`、`require_uncertainties`、`allow_new_numbers`（尽量留空）；
- `terminology`：[{preferred, avoid}]（术语一致性）；
- `sources_of_truth`：事实表/参考文献等主要来源文件；
- `derivations`：交付物里任何计算得到的新数字（公式、输入、结果、来源块；没有则 `[]`）。

**先写计划再写正文**，避免写完才发现篇幅/章节/引用风格不对而返工。题面没写的约束不要
凭空加严；不确定的假设写进 `notes` 并在 `uncertainties.json` 记为 `format_assumption`。

### Step 3 — 写交付物 `$W/deliverable.md`

这是核心工作，脚本不会代写内容。按任务类型照 `reference/writing_guide.md` 写：

- **起草**：从材料重建结构；每个事实句对应来源块；引用紧跟论断；数字保持原精度与单位；
  题面要求的章节/字段名原样使用；语言、受众、篇幅服从题面。
- **改写/润色**：逐句对照草稿改；修事实错误、过强断言、缺引用、结构、清晰度、术语；
  保留原意、数字、引用和局限；每条实质修改进 change log。
- **格式/引用**：按目标风格重排章节与引用；从 BibTeX/RIS/CSV/JSON 元数据生成参考文献
  （编号按首次引用顺序；作者-年份规则；保留 DOI/卷期页）；只写材料里有的元数据。
- **双语/翻译**：保留数字、单位、专名、试验编号、引用标记；用题面术语表；必要时双语对照。
- **结构化**：字段名/顺序完全照题面；缺值用 `null` + 不确定性，不编造。

时间紧时先写出可交付的完整草稿并跑通组装（见 Step 7 效率建议），再迭代。

### Step 4 — 事实与引用台账（确定性）

```bash
python3 "$SKILL/scripts/build_ledger.py" --work "$W"
```

读输出与 `$W/ledger.json`：

- `UNTRACEABLE` 行 = 交付物里的数字在材料/推导/声明新数里都找不到 → 回到材料找到真实来源
  并改写句子/引用，或删掉该数字，或（若确为计算值）在计划 `derivations` 写公式+输入+来源块；
- `unit_mismatch` = 数值在材料里出现但单位不同 → 回材料核对单位，不要改单位凑数；
- `references` = 从 BibTeX/编号参考列表解析出的条目；`deliverable.citations` = 交付物里的
  数字引用/作者-年份/DOI/arXiv 标记；
- `evidence_auto.json` 由脚本按值/标识符自动生成（每个数字/引用对应真实源块+逐字引文）。

若输入材料里同一事实有冲突（如草稿写 45 人、事实表写 48 人），以事实表/原始数据为准，
在 `uncertainties.json` 记 `conflict`，edit 任务同时在 change log 记录替换。

### Step 5 — 写三份结构化文件

1. `$W/evidence_map.json`（模板 `templates/evidence_map.template.json`）：补充**关键论断/
   定义/方法描述**的 claim 级证据。每条：`claim`（交付物中的逐字句/片段，可用 `…` 连接两段
   逐字文本）、`source_file`、`block_id`、`quote`（源块逐字子串）、`kind`、`strength`。
   数字和引用已由 `evidence_auto` 覆盖，不必重复；但题面要求的关键判断、对比、局限性陈述
   应有条目。`kind: "assumption"` 用于确实无来源的过渡句，并同步进 uncertainties。
2. `$W/change_log.json`（模板 `templates/change_log.template.json`）：
   - edit 类任务：`replace`/`insert`/`delete`，`before`/`after` 逐字、`reason` 写清改什么/为什么、
     `locator` 指草稿块或交付物章节；至少 1 条。
   - 起草类任务：`source_decision`（某段/某事实来自哪个块）+ `omission`（有意省略的源事实）；
     至少 2–3 条，覆盖主要来源决定。
3. `$W/uncertainties.json`（模板 `templates/uncertainties.template.json`）：材料缺失/解析失败、
   材料冲突、作者才能决定的事项（署名、伦理、利益冲突、临床措辞）、无法核实的说法、
   格式假设；每条有 `item`、`type`、`detail`、`impact`，能写 `source_ref` 就写。
   材料有抽取错误或存在不可追溯数字时**必须非空**；否则若确实没有，写 `[]`（校验会提示）。

其他按需：`$W/derivations.json`（计算的数字）；`$W/contract_values.json`（未知契约字段）。

### Step 6 — 校验门禁

```bash
python3 "$SKILL/scripts/verify_writing.py" --work "$W"
```

必须 `RESULT: PASS`（允许 warning）。常见 `ERROR` 与修法：

| ERROR | 修法 |
|---|---|
| `deliverable_exists` | 先写 `$W/deliverable.md`（真实正文，不是提纲/计划） |
| `numbers_traceable` | 按 Step 4：找真实来源块改写/引用，或删数字，或加 derivation |
| `numeric_citations_resolve` | 补 `## References` 对应编号条目，或按首次引用顺序重编号 |
| `doi_citations_resolve`/`author_year_resolve` | 从材料补正确的 DOI/条目，或改引用使之匹配已提供文献 |
| `required_sections`/`must_include`/`must_avoid` | 按题面补齐/改写章节与措辞 |
| `no_placeholders` | 替换 TODO/TBD/[insert…] 为真实内容或明确的不确定性说明 |
| `evidence_items` | 修 `claim` 使其在交付物中逐字出现；`quote` 从源块逐字复制；校对 block_id/source_file |
| `evidence_nonempty` | 至少补一条关键论断的证据或保证有数字/引用自动证据 |
| `change_log` | 补条目；`before` 从草稿逐字复制；`after` 在交付物中逐字存在；写 reason |
| `uncertainties` | 材料有错/冲突/缺字段时写明；`type` 用合法枚举 |
| `terminology` | 用 `preferred` 术语，删 `avoid` 变体 |
| `word_count` | 按 `min_words`/`max_words` 调整（或修正计划里写错的限制） |

判定与材料不符时先改正文/结构化文件，不要为了让校验通过而改脚本或改数字。

### Step 7 — 组装交付（任何情况下都跑）

```bash
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

输出 `RESULT: PASS status=ok`（或 `PARTIAL`/`FAIL` + `LIMIT` 行）。检查：

- `$O/deliverable.md` 是最终可编辑文本；`$O/evidence_map.json` 含逐条证据（agent + auto）；
- `$O/result.json` 含 `case_id`、全部 `output_contract` 字段、`status`、`summary`、
  `verification`、`artifacts`、`files`、`limitations`；
- 题面若要求特定文件名（如 `/app/output/manuscript.md`），在计划里设
  `deliverable_output_name` 或自行复制一份到 `$O/`；
- 未知契约字段没有对应产物时脚本会写 stub 并列入 `limitations`；尽量用
  `work/<field>.md|json` 或 `work/contract_values.json` 提供真实内容。

### 异常与降级（任何一步失败都要继续到 result.json）

| 情况 | 处置 |
|---|---|
| `case.json` 缺失/格式怪 | `discover_input.py` 用 `UNKNOWN` + 默认契约字段继续；用 `writing_plan` 记录实际任务信息 |
| `task.md` 缺失 | 只用 `case.json` 的任务指令；没有任务指令就写 `uncertainties` 说明并尽量产出能产出的部分 |
| 材料为空/全部不可读 | 不要编造正文：`deliverable.md` 留空或写一段诚实的说明（说明无法产出的事实依据），仍跑 `build_ledger`→`assemble_outputs`，`status=failed`、`limitations` 写明；`result.json` 字段齐全 |
| PDF/DOCX 抽取失败 | 试 harness 的 PDF/OCR/Office 工具；仍失败 → 排除于证据、写 `uncertainties`（`missing_material`）与 `limitations`；其他材料继续 |
| 没有材料给出所需信息 | 写能支持的部分 + 在正文避免该事实 + uncertainties；不要补造 |
| 校验报错但时间/请求将尽 | 先保证 `deliverable.md` + `evidence_map.json` + `change_log.json` + `uncertainties.json` 落盘并跑 `assemble_outputs.py`（会 `status=partial` 并在 `verification.json`/`limitations` 如实记录），之后有余量再修 |
| 未知 `output_contract` 字段 | 先看题面/`task.md` 该字段的含义，写对应文件到 `$W`（脚本按字段名复制）或 `contract_values.json`；实在没有则接受 stub+limitation，不编内容 |
| 题面要求 DOCX/PDF/PPTX/LaTeX 等格式 | 以 `deliverable.md` 为单一事实源，用 harness 的 office/LaTeX 工具转换并把生成文件放进 `/app/output`；二进制产物可保留，但 `deliverable.md` 与结构化文件仍要齐全；转换失败/缺工具如实记录在 `limitations`/`uncertainties`，不要伪造可编辑 Office 文件 |
| 脚本报 Python 异常 | 记录到 `limitations`（可写 `$W/run_notes.json`），仍手工保证 `result.json` 存在且含全部契约字段（用已有 work 文件组装；不要删已有产物） |

### 效率建议（64 请求 / 900 秒内）

1. Step 0–1 各 1 条命令；读 `task.md`、`case_text.txt` 与 `materials.txt`（用 read 分段读，
   读前先看块头决定读哪些）。
2. 写 `writing_plan.json` + `deliverable.md` 是最主要的两三次 write；不要先写长报告再写正文。
3. `build_ledger` 一次；按输出修 1–2 轮；写三份结构化文件各一次；`verify` 最多修 2 轮；
   `assemble` 一次。
4. 报告/证据/结果文件全部由脚本生成，不要手写 `result.json`。
5. 剩余请求留给质量复核（按 `reference/quality_checklist.md` 通读一遍交付物）。

## 本地自检

```bash
python3 "$SKILL/scripts/selfcheck.py" --base /tmp/write-selfcheck --keep
```

用自造合成案例（虚构睡眠-记忆事实表 + 2 条 BibTeX + 草稿）跑通起草/改写/结构化三条链路，
并测负例（编造数字、非逐字引文、缺章节、占位符、未解析引用、空 change log、术语违规、
草稿 before 不在原文）以及缺交付物/缺 case.json 的降级路径。预期
`RESULT: PASS (45/45 checks)`（以实际输出为准）。

## 文件分工

| 路径 | 作用 |
|---|---|
| `scripts/probe_env.py` | Python/工具/文档抽取路线探测 |
| `scripts/discover_input.py` | `case_id`、`output_contract`、材料清单、`case.json` 摘要 → `input_manifest.json` |
| `scripts/extract_materials.py` | 全部材料 → `[bNNNN]` 块语料 + 索引（PDF/DOCX/XLSX/HTML/JSON/BibTeX…，标准库回退） |
| `scripts/build_ledger.py` | 数字/引用/参考条目台账、自动证据、不可追溯与单位不一致检测 |
| `scripts/verify_writing.py` | 写作门禁：存在性、篇幅、章节、逐字证据、数字可追溯、引用解析、change log、不确定性、术语、占位符 |
| `scripts/assemble_outputs.py` | 合并证据、映射 `output_contract`、写 `result.json`（缺交付物也写） |
| `scripts/common.py` | JSON/哈希/空白规范化等共用函数 |
| `scripts/selfcheck.py` | 合成案例端到端自检 + 负例 + 降级路径 |
| `reference/workflow.md` | 任务类型配方、来源保真规则、引用风格、体裁默认结构、材料冲突处理 |
| `reference/schemas.md` | `writing_plan`/`evidence_map`/`change_log`/`uncertainties`/`derivations` 字段与约束 |
| `reference/writing_guide.md` | 起草/改稿/引用转换/双语/结构化的写作方法 |
| `reference/quality_checklist.md` | 对照评分维度的交付前检查清单与常见故障修法 |
| `templates/*.json` | 计划/证据/修改记录/不确定性模板 |
| `examples/synthetic_case/` | 合成输入（明确标注示例，非正式案例答案） |
| `examples/example_output/` | 合成案例的示意输出（含 `result.json`） |

## 限制

- 正文质量取决于 Agent 对材料的理解；脚本只做确定性抽取、对账与门禁，不替你写正文、不做
  语义润色判断（强度是否升级需按 `quality_checklist.md` 人工复核）。
- 数字对账按数值（忽略千分位/尾零）匹配，不自动做单位换算；单位不一致给 warning，需人工核对。
- 引用解析基于 BibTeX/编号列表/作者-年份/DOI/arXiv 的常见格式；非常规引用格式可能漏识别，
  此时用 `evidence_map` 补 claim 证据并在 uncertainties 说明。
- PDF 内置回退只适用于简单文本 PDF；复杂排版/扫描件依赖外部提取器或 harness 工具；失败如实记录。
- 不联网、不检索新文献、不验证外部真实性（只保证与输入材料一致）。
- 未在隐藏案例上运行；不报告任何平台分数。
