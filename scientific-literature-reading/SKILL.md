---
name: scientific-literature-reading
description: 带证据定位的科研文献阅读：把 /input 里的论文/补充材料（PDF/DOCX/TXT/CSV/JSON）切成带文件+页码/段落/行号的 [bNNNN] 文本块，按阅读计划回答问题、抽取结构化字段、翻译段落、跨文核验与做可复算计算；每个关键结论回链到逐字引文与定位，材料未报告的内容明确写「未报告/无法判断」而不补猜，并对不可回答项给出已核查范围。适用于「帮我读这篇论文并回答这些问题」「提取方法与结果字段」「翻译这段并保留术语/数字」「这几篇结论一致吗」「哪些信息材料里没写」等请求。输出 reading_report.md、reading_plan.json、answers.json、evidence.json、source_locations.json、uncertainties.json、translations.json、extractions.json 与符合 output_contract 的 result.json。
---

# 科研文献阅读：回答问题，也给出依据

读取固定科研材料（论文正文、补充材料、表格、附录，PDF/DOCX/TXT/CSV/JSON），按阅读计划完成
**问答 / 结构化抽取 / 翻译 / 核验 / 计算 / 总结**，每个结论回链到 `[bNNNN]` 文本块（文件+定位）
与**逐字引文**；数值必须来自引文或已声明的推导；材料没写的写「未报告」，并给出已核查范围。

## 何时使用

- 「帮我读这篇论文，回答这几个问题」「提取种群/方法/参数/结果字段做成表」「翻译这一段，术语和数字保持一致」
  「这两篇的结论一致吗？给出双方原句」「这项信息材料里有没有？没有的话请明确说」「把结果整理成带页码的证据」。
- 输入：`/input/case.json`（可能的 `questions`/任务说明、材料清单、`output_contract`）、`/input/task.md`，
  以及 `/input` 下的材料（PDF/DOCX/TXT/MD/CSV/JSON/HTML…）。
- **不适用**：凭空补全材料未报告的数值/机制；替用户做领域外推断；把摘要当全文；翻译时改写数字/单位/结论强度；
  不做格式无关的「读后感」；不审稿给最终录用建议。

## 不可违反的规则

1. **先读材料，再回答**：只用 `/input` 中实际读到的内容；不依据文件名/标签猜内容；不引入材料外事实。
   每读到一处失败（PDF 扫描件、缺页、无法解析）都要如实记入限制。
2. **证据=定位+逐字引文**：`answers[].evidence[]` 每条含 `block_id`（`bNNNN`）+ `quote`（从该块**逐字**复制）
   + `file` + `locator`（`p.N` / `Lx-y` / `para N` / `row N` / `stream`）。`quote` 必须能在块文本中找到
   （校验器 `E_QUOTE_NOT_FOUND`）；不要改写引文或把多句拼接成非原文。
3. **数值有出处**：答案里的每个数字（含百分比、小数、n、p、年份）必须出现在引文、问题文本或 `derivation`
   （`formula`+`inputs`+`result`）里；`derivation.inputs` 的数字必须来自引文。允许四舍五入/百分数换算；
   不允许「约等于」式写一个没出处的数（`E_UNGROUNDED_NUMBER`）。
4. **不可回答 ≠ 失败**：材料未报告/无法判断时 `status="unanswerable"`，写 `why_unanswerable`（找了什么、
   为什么判断没报告）与 `searched_scope`（`files`+`queries` 非空），并给「未报告」的原文证据（若有）；
   不得猜一个数，也不得因为难答而标 unanswerable。
5. **部分完成要说明**：`status="partial"` 必须写 `limits`/`caveats`（缺什么、读了哪些、没读哪些）；
   `status="not_attempted"` 必须写原因。每份计划至少 1 个 `ok` 回答。
6. **翻译保真**：`type=translation` 的答案必须保留原句的所有数字与单位（校验器要求译文里的数字 ⊆ 原句数字），
   术语表 `glossary` 的源术语出现在原句时，译文必须使用对应 target_term；不得增删结论强度词。
7. **计划覆盖任务**：`reading_plan.questions[]` 覆盖 `case.json` 声明的每个问题（或 `task.md` 里的每个子任务）
   与所有 `questions.json` 自动识别出的问题；每个计划问题都必须有对应答案（`E_ANSWER_MISSING`）。
8. **计算展示过程**：计算/差值/比例类任务用 `derivation` 写出公式、输入（带出处）与结果；不要只给结果。
9. **结构化抽取用对象**：抽取/表格任务把 `answer` 写成对象或对象列表（字段名清晰、值保持原文单位/口径），
   并在 `evidence` 标明每个字段来自哪些块；未报告的字段写 `null` 并在 `caveats` 说明。
10. **诚实与边界**：不伪造页码（块定位为 `stream` 时不要写 `page`）；不把「我没找到」写成「不存在」；
    冲突证据保留双方原句与定位；不提交预置答案；三个固定案例各自从真实输入运行。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 目录 | `/skills/weekly-skill`（`SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`、`/input/task.md`、`/input` 下材料（PDF/DOCX/TXT/MD/CSV/JSON/HTML…） |
| 工作目录 / 输出 | `/app/work` → `/app/output`；`result.json` 必含 `case_id` + `output_contract` 每个字段 + `status`/`summary`/… |
| 预算 | 64 次模型请求、900 秒、每次 16384 token；先产出可交付结果再迭代 |
| 资源限制 | 文本资源 ≤50 文件、单文件 ≤500KB、总计 ≤2MB、无符号链接；脚本仅用 Python 3 标准库（PDF 优先 `pdftotext`，缺则 PyMuPDF/pdfplumber/pypdf/内置流回退；DOCX zip+XML） |
| 输出 | `reading_report.md`、`reading_plan.json`、`answers.json`、`evidence.json`、`source_locations.json`、`uncertainties.json`、`translations.json`、`extractions.json`、`result.json`（按 `output_contract` 映射文件名） |
| 状态 | `ok`=门禁通过；`partial`=有交付但门禁未过/材料不全/部分完成；`failed`=无可用材料。由 `assemble_outputs.py` 填写 |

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

记下：`CASE_ID`、`OUTPUT_CONTRACT`、`MATERIALS`（文件/大小）、`QUESTIONS_FROM_CASE`（case.json 声明的
问题，同时写入 `$W/questions.json`）、`FILE`/`BLOCKS`/route、`EXTRACT_ERROR`、`TABLE` 列表。
**完整读 `$I/task.md` 与 `$W/case_facts.txt`**（任务要求/输出字段/证据要求往往在这里）；
材料很长时用 `find_evidence.py` 定位，避免整篇反复读。

### Step 1 — 定位证据（按需）

```bash
python3 "$SKILL/scripts/find_evidence.py" --work "$W" --query "chilling stress field trial sites" --top 5
python3 "$SKILL/scripts/find_evidence.py" --work "$W" --grep "p\s*[=<>]\s*0\.\d+" --file paper_a --top 5
python3 "$SKILL/scripts/find_evidence.py" --work "$W" --page 3 --top 8        # 有页码时
python3 "$SKILL/scripts/find_evidence.py" --work "$W" --show b0007
python3 "$SKILL/scripts/find_evidence.py" --work "$W" --list-files
```
返回 `[bNNNN] 文件 | 定位` 与上下文。**引文从 `--show` 的块文本逐字复制**；先查原文再回答。
PDF 若走内置流回退（route=builtin-stream），定位是 `stream`，不能声称页码；在 `caveats` 说明。

### Step 2 — 写 `reading_plan.json` 与 `answers.json`

按 `$SKILL/reference/reading_plan_schema.md`（模板 `$SKILL/templates/reading_plan.template.json`、
`answers.template.json`）写：

- `reading_plan.json`：`case_id`、`task_summary`、`source_scope`（读了哪些文件）、`questions[]`
  （`question_id`、`type` ∈ qa/extraction/translation/verification/summary/table/calculation、`text`、
  `source_hint` 来源、`required_evidence`）、`glossary[]`（可选）、`uncertainties`（可选）。
- `answers.json`：`case_id`、`answers[]`（每题 `question_id`、`task_type`、`status`、`confidence`、`answer`、
  `evidence[]`、`derivation`（计算题）、`caveats`、`limits`、`why_unanswerable`、`searched_scope`）、
  `uncertainties`/`limitations`/`run_notes`（可选但推荐；`partial=true` 会降级状态）。

**任务覆盖**：`questions.json`/case.json 的每个问题都要在 `reading_plan.questions` 里有一项，并在
`answers.answers` 里有一个回答。类型判定：问事实/数值/原因 → `qa`；要字段/表格 → `extraction`/`table`；
翻译原句 → `translation`；比对多来源/验证 → `verification`；算差值/比例 → `calculation`；综合概述 → `summary`。

### Step 3 — 校验门禁

```bash
python3 "$SKILL/scripts/verify_answers.py" --work "$W"
```

必须 `RESULT: PASS`。常见错误与修法：

- `E_BLOCK` → `block_id` 不存在，重新用 `find_evidence.py` 找正确块；
- `E_QUOTE_NOT_FOUND` → 引文不是原文（改写/拼句）；从 `--show` 输出逐字复制；
- `E_NO_EVIDENCE` / `E_QUOTE_EMPTY` → ok/partial 回答必须有引文证据；
- `E_UNGROUNDED_NUMBER` → 答案数字无出处：补引文、改写不含该数字的措辞，或加 `derivation`
  （`inputs` 的数字必须来自引文）；
- `E_DERIVATION` → 计算题要写 `formula` + `inputs`（有出处）+ `result`；
- `E_UNANSWERABLE_SCOPE` / `E_UNANSWERABLE_WHY` → 补 `searched_scope{files,queries}` 与 `why_unanswerable`；
- `E_PAGE_UNVERIFIABLE` / `E_PAGE_MISMATCH` → 不要给无页码块（`stream`/`Lx-y`）写 `page`；有 `p.N` 时页码要一致；
- `E_TRANSLATION_NUMBER` → 译文数字必须与原句一致（不改单位/数值）；
- `E_GLOSSARY_TERM` → 术语表要求的译名没出现在译文中；
- `E_ANSWER_MISSING` / `E_PLAN_COVERAGE` / `E_PLAN_QTYPE` → 补齐计划/答案覆盖与类型；
- `E_LOCATOR_MISMATCH` → 证据的 `file`/`locator` 与该块不一致（从块抄 `file`+`locator`）；
- `E_PARTIAL_LIMITS` → partial 必须写 `limits`/`caveats`；`E_NO_OK` → 至少一题完整作答。

### Step 4 — 组装交付

```bash
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

输出 `ASSEMBLE: PASS` 且 `STATUS: ok` 才算完成。检查：`ls -l "$O"`（8 个产物 + `result.json`，按契约映射）；
`result.json` 含 `case_id`、每个 `output_contract` 字段、每题答案状态、证据列表；报告八节齐全
（任务与计划 → 材料与解析 → 逐题回答+证据+推导 → 翻译与术语 → 证据索引 → 无法回答/不确定性 →
运行状态与校验 → 方法与复现）。报告由脚本渲染，不要手改数字；不要把引文改写成非原文。

### Step 5 — 收尾与异常

| 情况 | 处置 |
|---|---|
| PDF 扫描件/无文本层/解析失败 | `extract_docs` 记 `EXTRACT_ERROR`/`blocks=0`；可用 OCR/渲染工具（若环境提供）或如实写限制；不编造内容 |
| 问题涉及图表/图片里的数值 | 用环境提供的 pdf-render/ocr 工具读取后引用图/表标题与定位（如 `table 2`/`figure 1`）；读不出就 `partial` + `limits` |
| 材料未报告某项 | `status="unanswerable"` + `searched_scope` + `why_unanswerable`；有条件时引用「未报告」的原句 |
| 两篇结论冲突 | `verification` 答案列出双方原句/定位，写 `caveats` 说明设计与口径差异；不强行裁决 |
| 术语/翻译歧义 | 建 `glossary` 并写译名依据；数字/单位必须原样保留；必要时 `partial` + `limits` |
| 超长材料 | 先按问题检索块，分批读；在 `source_scope.notes` 写清读了哪些块、哪些没读 |
| 材料全无 | `extract_docs` blocks 为空；`assemble` 输出 `status=failed` 的诚实包并写明原因，不虚构内容 |
| `output_contract` 字段未知 | `discover_input.py` 按关键字映射文件名；`assemble` 写出并在 `result.json` 填每个字段（`CONTRACT:` 输出可见） |

### 效率建议（64 请求 / 900 秒）

- Step 0 三条命令各跑一次；读 `task.md` + `case_facts.txt`（1–2 次 read）；用 `find_evidence` 定位而不是通读全文；
- 计划+答案一次写好（1–2 次 write）；`verify_answers` 1 次（失败修 1–2 次）；`assemble` 1 次；
- 报告/JSON/`result.json` 全部由脚本生成；不要手写整份报告；
- 接近上限时先写已核实的问题（至少 1 个 ok + 其余 unanswerable/partial 带范围声明）跑通全链，
  在 `run_notes.partial=true` 与 `limits` 写清未完成部分，再补。

## 本地自检

```bash
python3 "$SKILL/scripts/selfcheck.py" --work /tmp/read-selfcheck
```

自造合成案例（虚构 2 篇论文 + CSV + 动态生成的最小 PDF 附录；6 个任务：QA/抽取/不可回答/翻译/跨文核验/差值计算）
跑通 抽取→检索→门禁→组装，并测 18 个负例（引文非原文、无证据、数字无出处、坏块号、无页码却填 page、
unanswerable 无范围、计划漏问题、类型非法、缺摘要、翻译改数字、术语表缺译名、漏答案、重复答案、
推导输入无出处、case_id 不符、未知问题、partial 无限制、定位不符）与缺计划/答案的诚实降级。
预期 `RESULT: PASS (65/65 checks)`。示例见 `examples/`（`case_id=SELF-READ-01`，合成示例，非正式答案）。

## 文件分工

| 路径 | 作用 |
|---|---|
| `scripts/probe_env.py` | Python/PDF/DOCX 路线与 `/input` 清单 |
| `scripts/discover_input.py` | `case_id`、`output_contract` 映射、材料、`questions.json` 自动识别 |
| `scripts/extract_docs.py` | 文档 → `[bNNNN]` 块（文件+定位）；case.json → facts/tables；doc index |
| `scripts/find_evidence.py` | 按关键词/正则/页码检索块；`--show` 看整块；`--list-files` |
| `scripts/verify_answers.py` | 门禁：块/逐字引文/定位/页码、数值可追溯、推导、翻译数字、术语表、不可回答范围、计划覆盖 |
| `scripts/assemble_outputs.py` | 渲染八节报告 + 8 个 JSON 产物 + `result.json`（按契约写文件） |
| `scripts/common.py` | IO、规范化、PDF/DOCX/CSV/JSON 块提取、引用解析（纯 stdlib） |
| `scripts/selfcheck.py` | 合成案例端到端 + 18 负例 + 缺失计划/答案降级 |
| `reference/reading_plan_schema.md` | `reading_plan.json` / `answers.json` 字段与取值 |
| `reference/evidence_rules.md` | 定位、逐字引文、数值、不可回答与翻译的规则 |
| `reference/checklist.md` | 交付前自查清单 |
| `templates/*.json` | 计划与答案模板 |
| `examples/` | 合成案例与示例输出（非正式答案） |

## 限制

- 不联网；不读材料之外的知识；不替代领域专家做最终判断。
- PDF 文本抽取依赖环境路线：`pdftotext`→PyMuPDF→pdfplumber→pypdf→内置流；内置流无页码/不解析复杂排版、
  表格与公式；读不到就读不到，写成限制而不是猜测。扫描件需另用环境提供的 OCR 工具。
- 数字追溯是保守规则：改写/换算/推导必须通过引文或 `derivation` 显式给出；四舍五入与百分数换算会被容忍。
- 翻译只做忠实翻译与术语表检查，不做风格润色；译文评价仍需人工。
- 图表/表格的数值若只在图片里，文本抽取可能缺失；应使用环境提供的渲染/OCR 工具并在证据里写清图表定位。
