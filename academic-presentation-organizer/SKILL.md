---
name: evidence-based-presentation-organizer
description: 把论文/研究材料组织成一份面向指定听众、时长、页数与模板的可编辑学术汇报（可编辑 PPTX）：先提取报告目标、听众关注与约束，再逐页设计唯一主张、逐字证据定位、图表引用、讲稿备注与问答准备，按给定母版/版式（或起始稿）生成页面，并产出页级证据映射、渲染预览与版本记录。适用于「组会/答辩/评审/基金的汇报怎么组织」「把这篇论文做成 10 页 slides」「按模板做学术汇报 PPT、每页保留论文出处」「starting deck 改编」「prepare an evidence-linked academic presentation/deck with speaker notes and Q&A」等请求；输出 deck.pptx、evidence_map.json、render_record.json、change_log.json、speaker_notes.md、qa_prep.md 与含 case_id 和全部 output_contract 字段的 result.json。
---

# 学术汇报内容组织：组织页面，也保留证据映射

把一个真实研究变成**能上台的页**：每一页只讲清一句主张，每个主张都有源材料里逐字的句子和
定位；顺序服务于听众与时长，而不是论文目录；模板/起始稿的母版、版式与元素被真正复用；
讲稿、问答、取舍与渲染记录都能被别人复核。

## 何时使用

- 「帮我把这篇论文做成组会/答辩/评审汇报」「固定 10 分钟 10 页」「按这个模板做 slides」
- 「在这份起始 deck 上改」「每页保留论文图表出处和证据强度」「准备讲稿和可能被问的问题」
- 输入：`/input/case.json`（`case_id`、`task_instruction`、`output_contract`、源信息）、
  `/input/task.md`、源论文（PDF/DOCX/HTML/TXT）、可能的模板/起始稿 PPTX、图片资源。
- 不适合：论文精读评论、写论文正文、画科研图（相邻课题）；不做正式案例的预制答案。

## 不可违反的规则

1. **先读真实输入**：`case.json`、`task.md`、模板/起始稿规格与源材料全文；`task.md` 可能有
   "Concrete editable presentation task" 等追加说明（固定听众/时长/页数、全源/不确定规则）。
2. **约束不猜**：`duration_min`、`slide_count`、必含章节/内容从 `task.md`/`case.json` 读取并写进
   `plan.constraints`；固定页数必须精确匹配。
3. **一页一主张**：每页 `claim` 是一句可讲的话（≤ ~28 词），`bullets` ≤6 条；其余进讲稿。
4. **证据逐字可回查**：内容页至少 1 条 `evidence`，`quote` 逐字来自源材料，`block` 在
   `blocks.json` 中存在；`supports` 与 `strength` 标注证据等级；没有证据页不写结论。
5. **数字溯源**：页面上的数字必须出现在源文本中；没有就删或写进 `uncertainties`。
6. **如实标注局限**：`limitations` ≥1 条来自源材料的真实局限；源材料没写的不当成立；
   缺图/解析失败/模板缺失/渲染不可用分别写进 `uncertainties`/`source_gaps`/`partial_reasons`。
7. **用模板**：有模板/起始稿就用其母版与版式（`analyze_template.py` 的 `layouts[]` 名称填
   `slides[].layout`）；起始稿改编用 `source_slide`；不要声称用了没给的模板。
8. **讲稿不是页面复读**：`notes` 是口语讲解，落到本页 claim；`qa_prep` + 页内 `qa` 合计 ≥3 条。
9. **时间预算**：所有 `time_sec` 之和在 `duration_min*60` 的 85%–110% 内。
10. **诚实状态**：每步脚本退出码与 `RESULT` 都要看；失败先修再继续，不绕过校验器；不编造打分。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 目录 | `/skills/weekly-skill`（含 `SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`、`/input/task.md`、源材料（PDF/DOCX/HTML/TXT/图片）、模板/起始稿（.pptx） |
| 工作目录 | `/app/work`；输出目录 `/app/output` |
| 预算 | 64 次模型请求、900 秒、每次 16384 token；**先保存可交付的早期版本再迭代** |
| 资源限制 | 文本资源 ≤50 文件、单文件 ≤500KB、总计 ≤2MB、无符号链接；脚本优先仅标准库，建稿/预览用 `python-pptx` + `Pillow`（`probe_env.py` 探测） |
| 必交输出 | 可编辑 `deck.pptx` + `preview/` 渲染图（PNG/PDF）+ `evidence_map.json` + `render_record.json` + `change_log.json` + `speaker_notes.md` + `qa_prep.md` + `deck_outline.md` + `uncertainties.json` + `result.json` |
| result.json | **必含 `case_id` + `output_contract` 每个字段**，另含 `status`、`summary`、`artifacts`、`sources`、`limitations`、`uncertainties`、`partial_reasons`、`run` |
| 状态 | `ok`（计划校验、建稿、渲染、组装全通过且无构建告警）｜`partial`（产物已出但有渲染/解析/告警限制，见 `partial_reasons`）｜`failed`（计划或建稿失败，拒绝组装） |

## 工作流（按顺序执行，命令可直接复制）

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
```

### Step 0 — 环境与输入侦察（3 条命令）

```bash
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
# 有模板/起始稿时（文件名以 discover_input 输出为准）
python3 "$SKILL/scripts/analyze_template.py" --work "$W" --role template "$I/<template>.pptx"
python3 "$SKILL/scripts/analyze_template.py" --work "$W" --role starting_deck "$I/<starting>.pptx"
```

- 记下 `PYTHON_EXE`（建稿/预览若系统 python3 缺 `python-pptx`/`PIL`，用 `env_report.json.python_exe`
  或提示里的解释器；不要假设）。
- 完整读 `$I/task.md`（通常含固定听众/时长/页数/模板/全源规则）和 `$I/case.json` 的
  `task_instruction`、`output_contract`、任何 `constraints`/`audience` 字段。
- `input_manifest.json.output_contract` 给出每个契约字段的 kind（deck/evidence_map/render_record/…）。

### Step 1 — 抽取源材料与清单

```bash
python3 "$SKILL/scripts/extract_materials.py" --input "$I" --work "$W"
```

输出：

- `$W/sources.json`：每个源文件的 `source_id`、解析路线/状态、页数、标题；
- `$W/blocks.json`：`[bNNNN]` 块（`source_id/page/section/text`），是引文定位的唯一依据；
- `$W/materials.txt`：按块编号的可读全文（长文用 read 工具分块读完，**不要只读摘要**）；
- `$W/inventory.json`：章节标题、图/表提及（含 block）、含数字的块、来源摘要；
- `$W/case.pretty.json`：`case.json` 可读副本。

看 `SOURCES`、`FIG/TABLE MENTIONS`、`NUMERIC BLOCKS`。解析失败/质量低时按“异常与降级”处理。

### Step 2 — 写 `$W/plan.json`（核心智力工作）

先定**报告目标与听众**，再定**叙事**，最后写**逐页**。完整字段见
`$SKILL/reference/plan_schema.md`，从 `$SKILL/templates/plan.template.json` 复制后填写：

- `title`、`goal{objective, success_criteria[], desired_takeaway}`；
- `audience{who, prior_knowledge, concerns[], objections[]}`；
- `constraints{duration_min, slide_count{target,min,max}, language, base_deck, template,
  starting_deck, required_sections?, must_include?, deliverable_name, qa_required}`；
- `narrative{arc[], mainline[], tradeoffs[]}`；
- `slides[]`：每页 `id/kind/title/claim/bullets/evidence[{source_id, block, quote, supports, note}]/
  visual{kind,ref,caption,block?,asset?,note?}/notes/time_sec/strength/qa[]`；
- `qa_prep[]`、`limitations[]`、`uncertainties[]`、`source_gaps[]`、`change_log[]`。

**怎么写好一页**（Rubric 要点）：

- `title` 是主题，`claim` 是这页要听众记住的那一句（“X 表明 Y，受限于 Z”）；别把摘要段落搬上来。
- `bullts` 是支撑 claim 的短句，每条 ≤~12 词；细节（方法参数、数字表）放 `notes`。
- `evidence[].quote` 从 `materials.txt` **逐字复制**（用起始 block 的 `block` id）；`supports` 注明
  这条证据是强/中/弱支持还是矛盾证据；`strength` 是本页整体证据等级，并与措辞匹配
  （strong→shows/demonstrates，moderate→suggests/indicates，weak→may/preliminary）。
- `visual`：源材料有图/表就写 `ref`（如 `Figure 2`）+ 图注所在 `block`；有图片文件给 `asset`；
  没有图片资产就写 `note: "figure asset not available in this case"`，右侧引用框会显示，切勿造图。
- `notes` 写你会怎么说（15–60 秒）：本页抓住什么、和上/下一页如何衔接、要提醒的强度或局限。
- `qa`：本页可能被追问的问题 + 答案（带证据）；`qa_prep` 准备跨页追问与备页。
- `change_log`：每个取舍/合并/调序/删图决定与原因（服务于听众与时长）。

### Step 3 — 计划门禁（构建前）

```bash
python3 "$SKILL/scripts/check_plan.py" --work "$W"
```

必须 `RESULT: PASS`（`plan_validation.json.ok=true`）。常见 `ERROR` 与修法：

- `evidence_quote_not_found` → 按提示的相近 block 重新逐字复制；跨段时 `block` 设起始段。
- `number_ungrounded` → 页面数字不在源文本：删掉、换源数字，或移进 `uncertainties`。
- `slide_count` / `timing` → 页数/时间不符约束：删/并页或调 `time_sec`（先服从题面固定值）。
- `slide_claim` / `claim_too_long` / `bullets_too_many` → 一页一主张，压缩或拆页。
- `notes_copy` / `slide_notes` → 写口语讲稿，不复述 bullets。
- `narrative_gap` → 补 method/result/conclusion 页。
- `qa_coverage` → 补到 ≥3 条问答。
- `uncertainty_missing` / `limitations_missing` → 如实记录源解析问题与真实局限。
- `must_include` / `required_section` → 补上题面要求的内容（可在标题/主张/要点/备注里）。

**不要改校验器或伪造数字让其通过**；改 plan 再跑。

### Step 4 — 建稿与渲染

```bash
python3 "$SKILL/scripts/build_deck.py" --work "$W"
python3 "$SKILL/scripts/render_deck.py" --work "$W"
```

- `build_deck.py` 输出 `WORK/deck.pptx` + `build_report.json`；看 `RESULT: PASS` 与 `WARNINGS`
  （版式回退、无正文占位符、视觉可能与文本重叠）。
- `render_deck.py` 输出 `preview/`（PNG，或 PDF）+ `render_report.json`；看 `RENDER` 路线与
  `overflow_warnings`。**用 read/看图工具检查**第一页、证据最多页、视觉页：标题/正文是否被截断、
  是否压住页脚、中文是否有字、图片是否正常。溢出就回 Step 2 缩短 claim/bullets，重建重渲染。
- 若 `python-pptx` 缺失：按提示安装或使用带该包的 Python（`env_report.json.python_exe`）；
  仍不可用则这是 `status=partial/failed` 的诚实限制，不要伪造 pptx。

### Step 5 — 组装交付

```bash
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

必须看到 `RESULT: PASS status=ok|partial`（`partial` 需有 `partial_reasons` 并在回复中说明）。
检查：

```bash
ls -l "$O" "$O/preview"
python3 -c "import json;d=json.load(open('$O/result.json'));print(d['status'], d['case_id'], [k for k in d])"
```

- `result.json` 含 `case_id`、全部 `output_contract` 字段、`status`、`artifacts`、`sources`、
  `limitations`、`uncertainties`、`partial_reasons`；
- `evidence_map.json`：每页 `slide_id/title/claim/strength/evidence[{source_id,block,locator,quote,supports}]`；
- `render_record.json`：渲染路线、图片、`deck_sha256`、模板与版本信息；
- `change_log.json`、`speaker_notes.md`、`qa_prep.md`、`deck_outline.md`、`uncertainties.json` 齐全；
- `$O/<deliverable_name>`（默认 `deck.pptx`）可打开、可编辑，`preview/slide-*.png` 与之一致。

### Step 6 — 收尾

- 回复中说明：页数/时长/听众适配、证据映射数量、Q&A 数量、模板/起始稿使用方式、渲染路线；
  `status=partial` 时逐条列 `partial_reasons`；列出产物路径。
- 不提交、不填分数；若平台后续要求提交，按组织方约定。

## 异常与降级

| 情况 | 处置 |
|---|---|
| PDF 解析失败/扫描件/文本很少 | `probe_env.py` 选路线（pdftotext/PyMuPDF/pdfplumber/pypdf/mutool）；仍不行用 harness 的 PDF 读取工具，或让 `extract_materials.py --include-meta` 读取 case.json 中的文本；在 `uncertainties` 写明哪页没读到，只做已读到的页 |
| 源材料缺图/图分辨率低 | 不造图；`visual.ref` + `note` 标注缺失；在 `source_gaps` 记录；页面上可只讲图表结论并指出“原图未随材料提供” |
| 模板/起始稿缺失 | `base_deck=none`/默认模板，`build_report.warnings` 记录；不声称用了机构模板 |
| 起始稿版式复杂/占位符缺失 | `build_deck.py` 会删旧文本框、在无正文占位符时加文本框并告警；检查图片、背景是否保留；必要时在 `layout` 里指定更合适版式或把 `base_deck` 换 `template` |
| 字体缺失/中文方框 | `env_report.json.fonts` 检查；预览图看字形；补字体或换模板主题字体，记录限制 |
| LibreOffice 不可用 | Pillow 对象预览并注明“非像素级渲染”；两者都没有时仅 HTML 文本预览 → `status=partial` |
| 页数/时长无法同时满足 | 固定页数优先；在 `partial_reasons`/`uncertainties` 写明冲突与取舍 |
| 输出契约字段未知 | `assemble_outputs` 会生成 `contract_<field>.md` 并在 `result.json` 填该字段；先读 `input_manifest.output_contract` 确认映射 |
| 材料全无 | `extract_materials` 无块；仍可写 title/qa/limitations 的诚实 plan？不行——没有证据无法通过 `check_plan`；此时 `assemble` 会写 `result.json.status=failed` 并说明“无源材料可组织”，不要编内容 |

## 效率建议（64 请求 / 900 秒内）

- Step 0–1 共 5 条命令；读 `input_manifest.json` + `materials.txt` 关键段（1–4 次 read），
  先看 `inventory.json` 的章节/图表/数字块定位。
- 写 `plan.json`（1 次 write，模板改写）；`check_plan`（1 次，失败照错误修 1–3 次）。
- `build_deck` + `render_deck`（各 1 次）；看图（1–2 次）；必要时改 plan 重跑（再 3 次）。
- `assemble`（1 次）。若逼近预算：先确保 `plan.json` 通过校验并 build 出 deck，再 `assemble`
  保住可交付，把未完成项写进 `uncertainties`（`status=partial` 可接受）。

## 本地自检

```bash
python3 "$SKILL/scripts/selfcheck.py" --work /tmp/pres-selfcheck
```

用合成案例（伪造的“无细胞蛋白表达优化”小论文 + 模板 pptx + 起始 deck，全部由脚本现场生成）
跑通 抽取→计划→校验→建稿→渲染→组装，并测负例：引文非逐字、数字无源、页数/时长不符、notes 复述、
缺 Q&A、缺局限、缺 must_include、模板缺失、起始稿复用。预期 `RESULT: PASS (… checks)`。
（自检需要 `python-pptx` + `Pillow`；没有时明确失败并打印原因。）

## 文件分工

| 路径 | 作用 |
|---|---|
| `scripts/skilllib.py` | 文本规范化、PDF/DOCX/PPTX 文本抽取、块锚定、逐字引文查找、JSON IO |
| `scripts/probe_env.py` | 探测 Python、PDF 工具、`python-pptx`/`Pillow`、LibreOffice、字体 |
| `scripts/discover_input.py` | 扫描 `/input`：`case_id`、`output_contract` 字段→kind、文件角色、task 约束线索 |
| `scripts/extract_materials.py` | 全部源材料 → `blocks.json`/`sources.json`/`materials.txt`/`inventory.json` |
| `scripts/analyze_template.py` | 模板/起始稿：页面尺寸、母版、版式、占位符、主题字体、现有页文本 |
| `scripts/check_plan.py` | 计划硬门禁（证据逐字、数字溯源、页数/时长、主张/要点/讲稿/问答/局限） |
| `scripts/build_deck.py` | 按模板/起始稿建可编辑 PPTX（标题、主张、要点、页脚、视觉、备注） |
| `scripts/render_deck.py` | 渲染预览（LibreOffice 路线 / Pillow 对象预览 / HTML）、溢出检测 |
| `scripts/assemble_outputs.py` | 生成证据映射、渲染记录、变更记录、讲稿、问答、大纲、`result.json` 并按契约命名 |
| `scripts/selfcheck.py` | 合成案例端到端 + 负例自检 |
| `reference/plan_schema.md` | `plan.json` 字段、规则、硬校验清单 |
| `reference/quality_checklist.md` | rubric 对照的交付质量清单 |
| `reference/template_and_render.md` | 模板/起始稿版式、建稿、渲染路线与降级 |
| `reference/guardrails.md` | 防编造/误判护栏（引文、数字、缺失、状态） |
| `templates/plan.template.json` | 可直接复制填写的计划模板 |
| `examples/` | 合成输入与示例输出（标注示例，非正式案例答案） |

## 限制

- 建稿/渲染依赖运行环境：`python-pptx` 用于可编辑 PPTX，`Pillow` 用于对象级预览，LibreOffice
  用于真实 PDF/PNG 渲染；缺失时如实降级（`status=partial`），不生成假文件。
- PDF 文本抽取质量取决于源文件（扫描件/复杂字体可能需 harness 的 PDF 工具或 OCR）。
- 页级规划与证据绑定由 Agent 阅读真实材料后写入 `plan.json`；脚本负责校验、建稿、记录，
  不替你做内容判断（这也是不能用预制答案的原因）。
- 3 个固定案例、基础 Agent 对照与评分由平台产生；本包只在合成案例上本地自检。
