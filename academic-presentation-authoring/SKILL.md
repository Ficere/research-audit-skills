---
name: academic-presentation-authoring
description: 学术汇报（PPT）作者 Skill：读取论文/研究材料（PDF/HTML/文本）与组织方给定的模板（master/layout 体系）和起始 deck，按固定受众、时长与页数要求设计页级主张、要点与讲稿，生成**可编辑的 PPTX**（复用模板版式、不栅格化、保留占位符/备注），为每页保留来源定位与逐字引文（页级证据映射），显式写出局限与不确定性，检查导出渲染（LibreOffice→PDF/PNG；无渲染器时诚实给出结构预览），并输出 slide_evidence_map、source_map、template_report、render_manifest、讲稿 notes.md、报告与含 case_id 及全部 output_contract 字段的 result.json。适用于「把这篇论文做成组会/答辩/课程汇报 PPT」「按模板和页数/时长要求改写起始 deck」「每页内容要能回到论文图表章节」「检查导出页数与渲染」等请求。
---

# 学术汇报：组织页面，也保留证据映射

把固定论文/研究材料组织成**结构清楚、证据可追溯、可编辑、符合模板**的学术汇报产物。
页面主线来自研究问题→方法→结果→限制，每页只承载一个主张；每页都有讲稿与来源/不确定脚注；
内容可回链到材料的页码/分块与逐字引文；输出必须是基于模板 master/layout 的真实 PPTX，
不是图片、不是文本草案。

## 何时使用

- 「把这篇论文/研究做成 5 页 8 分钟的汇报」「按这个模板做组会/答辩 PPT」「沿用现有 deck 改写」
- 「每页要有讲稿/备注」「每页内容对应论文哪张图/哪一节/哪一页」「限制与不确定性要讲清楚」
- 「交付可编辑的 PPTX，并检查导出 PDF/PNG 渲染」
- 输入：`/input/case.json`（受众、时长、页数、模板/起始 deck 提示、规则/约束、`output_contract`）、
  `/input/task.md`、`template.pptx`（master/layout 模板）、`starting_deck.pptx`（可选，需改编的
  起始 deck）、以及论文/材料（PDF/HTML/TXT/MD/DOCX/JSON/CSV）。

**不适用**：写论文/投稿、文献精读与事实审查、数据再分析；不生成材料中没有的数据或引用；
不把 PPT 做成图片/HTML 交付稿；不预置具体案例答案。

## 不可违反的规则（违反即缺陷）

1. **模板/版式真实复用**：成品 PPTX 必须由给定模板（或起始 deck，继承其 master）的
   master/layout 生成；每页 `layout` 用 `inspect_template.py` 列出的真实名称（或适配时沿用
   已有页版式）；不得自己画一张扁平图片冒充幻灯片。
2. **可编辑**：标题/正文/双栏/备注用占位符或文本框写入，文字可编辑；不得栅格化文字。
3. **每页有讲稿**：所有页 `notes` 非空（讲稿要能直接讲）；时长估算（中文 220 字/分 +
   英文 130 词/分）不得超过 `duration_min`（×1.05），且不应明显过短（<0.5×）。
4. **页数与受众**：`slide_count` 严格等于案例要求（未给则 plan 自洽）；标题页、内容页、
   限制/不确定性页必须存在；每页要点 ≤8 条、每条 ≤300 字（超 6 条给 warning）。
5. **页级证据**：每个内容/议程/限制页至少 1 条 evidence：`source_id` 真实、`locator`
   （`page` 或 `block`）可解析、`quote` 在定位块中逐字命中；`key_numbers` 里的每个数字必须
   出现在该页关联引文中；不得用材料里没有的数字/结论。
6. **来源与限定**：plan 必须写 `limitations[]`；每个内容页写 `uncertainty`；必须有 1 页
   role=`limitations`（或标题含 Limitations/不确定性/边界）；未被引用的材料要在
   `sources_not_used` 写原因；脚注 `SourceFooter` 在含证据/不确定性的页上必须存在。
7. **起始 deck 改编**：如果案例给了 starting deck 且 plan.mode=`adapt`，必须以其 master/
   layout 为底：版式匹配的现有页就地改写（旧文字被替换），版式不同的页重建，plan 多出的
   页用模板版式新建，多余的旧页删除；改动写入 `change_log.json`（复用/新建/重建/删除）。
8. **检查渲染**：`render_preview.py` 必须执行；有 LibreOffice 时输出真实 PDF（+PNG）且
   页数=页数；没有渲染器时生成结构预览 HTML，manifest 状态写 `unavailable`，`result.json`
   `status=partial` 并在 `uncertainty.preview`/`limitations` 诚实说明——不得谎称已渲染。
9. **校验先于组装**：`validate_deck.py --work … --output …` 必须 `RESULT: PASS`；
   assemble 拒绝在失败时组装；故障/缺件写 warning/partial。
10. **输出契约**：`/app/output/result.json` 必含 `case_id` 与全部 `output_contract` 字段
    （相对路径，文件真实存在）；契约里的 `.pptx` 文件名提示（如 `deck_final.pptx`）决定成品
    文件名；`work/contract_overrides.json` 可覆盖映射。不预置答案、不提交。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 目录 | `/skills/weekly-skill`（`SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`、`/input/task.md`、`template.pptx`、可选 `starting_deck.pptx`、材料 |
| 工作目录 | `/app/work` ｜ 输出目录 | `/app/output` |
| 依赖 | Python 3 + **python-pptx**（`probe_env.py` 探测；没有则 build/inspect 报错并说明）；渲染可选 LibreOffice + pdftoppm/PyMuPDF；仅用标准库其余部分 |
| 预算 | 64 次模型请求、900 秒、每次 16384 token；先出可交付结果再迭代 |
| 资源限制 | 文本资源 ≤50 文件、单文件 ≤500KB、总计 ≤2MB、无符号链接（成品 PPTX/渲染图只在运行时生成） |
| 输出 | 成品 PPTX（契约名或 `presentation.pptx`）、`slide_evidence_map.json/.csv`、`source_map.json`、`template_report.json`、`render_manifest.json`、`notes.md`、`deck_plan.json`、`change_log.json`、`presentation_report.md`、`validation_report.json`、`run_notes.json`、`result.json`、`preview/`（PDF/PNG 或 `deck_preview.html`） |
| result.json | `case_id` + 每个 `output_contract` 键（相对路径），另含 `status`、`deck`、`slide_count`、`audience`、`duration_min`、`summary`、`template`、`sources`、`uncertainty`、`limitations`、`run` |
| 状态 | `ok`（校验通过且渲染成功）｜`partial`（校验通过但无真实渲染/有缺口，见 limitations） |

## 工作流（按顺序执行，命令可直接复制）

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
```

### Step 0 — 环境、案例与材料

```bash
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/read_case.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/extract_sources.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/inspect_template.py" --work "$W"
```

- 记下 `python-pptx` 是否可用、渲染器、`CASE_ID`、`AUDIENCE`/`DURATION_MIN`/`SLIDE_COUNT`、
  `TEMPLATE`/`STARTING_DECK`、`SOURCES`（S1..）、`RULES`/`CONSTRAINTS`、`OUTPUT_CONTRACT_KEYS`。
- **完整读 `$I/task.md`**：每案可能有指定主线/受众/页数/必须包含的图或表、来源与不确定性的
  固定规则、契约字段。
- `inspect_template.py` 打印可用版式名与占位符（如 `Title Slide`、`Title and Content`、
  `Two Content`、`Title Only`、`Section Header`）以及起始 deck 现有页（layout/title/text/notes）。
  **plan 里的 `layout` 必须取自这里**；`inspect_template.py --json "$W/tpl.json"` 可存盘供查阅。

### Step 1 — 定位原文（取逐字引文与页码/分块）

```bash
python3 "$SKILL/scripts/grep_sources.py" --work "$W" --query "retention 30 days"
python3 "$SKILL/scripts/grep_sources.py" --work "$W" --query "limitation|uncertain" --regex
```

- 候选句输出 `source_id`、`block_id`/`page` 与逐字句子；把打印的定位作为
  `evidence[].locator`（`{"type":"block","value":"b0003"}` 或 `{"type":"page","value":2}`），
  引文逐字复制。
- 找不到换关键词/语言/`--regex`，或读 `$W/extracted/documents.json` 找原句；不改写引文。

### Step 2 — 写 `$W/deck_plan.json`（页面主线、讲稿、证据、版式）

按 `$SKILL/reference/plan_schema.md` 与模板 `templates/deck_plan.template.json`：

- 顶层：`case_id`、`mode`（`new` 从模板新建 / `adapt` 从起始 deck 改编）、`title`、`subtitle`、
  `audience`、`duration_min`、`slide_count`、`limitations[]`、`sources_not_used[]`、`slides[]`。
- 每页：`slide_no`、`role`（`title|agenda|section|content|limitations|closing|references|question`）、
  `layout`（模板版式名）、`title`、`subtitle`（标题页）、`bullets[]` 或 `left_bullets[]`/
  `right_bullets[]`（双栏）、`notes`（讲稿）、`evidence[]`（内容/限制页必填）、`uncertainty`
  （内容页必填）、`key_numbers[]`。
- `evidence[]` 每项：`source_id`、`locator`、`quote`（逐字）、`supports`（这条证据支撑本页哪句话）。
- 页面主线：标题（问题/对象）→ 背景/问题 → 方法/干预 → 结果 → 限制与不确定性 → 结论/下一步；
  每页一个主张，标题写成断言或问题；`limitations` 页列 2–4 条并对应证据。
- 讲稿：每页 80–220 词（按 `duration_min` 分配）；标题页/结尾页简短；总估算时长落在
  `[0.5×duration, 1.05×duration]`。
- 受众：`title`/`bullets` 用受众能懂的语言；不堆砌材料中的每个数字；未测内容写进
  `uncertainty`/`limitations`，不声称。

### Step 3 — 计划门禁

```bash
python3 "$SKILL/scripts/validate_deck.py" --work "$W"
```

必须 `RESULT: PASS`（P01–P09）。常见 FAIL 与修法：

| 检查 | 含义 | 修法 |
|---|---|---|
| P01 | 缺键/无标题页/无内容页/标题空/讲稿<5 字/角色非法 | 按 schema 补齐；每页写讲稿 |
| P02 | 页数≠case.slide_count 或 plan.slide_count 不一致 | 增删页到要求页数并改 slide_count |
| P03 | 讲稿预计时长超/过短（<0.5× 或 >1.05×） | 增删 `notes` 字数 |
| P04 | 内容页无要点/要点>8 条/单条>300 字 | 拆分页或压缩要点 |
| P05 | 内容页无证据/来源不存在/locator 解析不到/引文不逐字 | 用 `grep_sources.py` 重新取句与定位 |
| P06 | `key_numbers` 未出现在本页引文里 | 删掉或改回引文中的真实数字 |
| P07 | 缺 limitations 列表/缺限制页/内容页缺 uncertainty | 补限制页（role=limitations）、每页 uncertainty、顶层 limitations |
| P08 | 有材料未引用也未在 `sources_not_used` 说明 | 加证据或写未用原因 |
| P09 | layout 不是模板里的版式名 | 用 `inspect_template.py` 打印的真实名称 |

### Step 4 — 生成可编辑 PPTX

```bash
python3 "$SKILL/scripts/build_deck.py" --work "$W" --output "$O"
```

- `mode=new`：以模板为底，删除模板示例页，按 plan 每页用 `layout` 新建幻灯片，填标题/副标题/
  正文或双栏，写备注，加 `SourceFooter`（来源定位 + 不确定性 + 页码）；空占位符移除。
- `mode=adapt`（有 starting deck 时）：沿用起始 deck 的 master/layout；版式匹配的现有页就地
  改写（旧文字被替换），版式不同的页重建，多出的页用模板版式新建，多余的旧页删除，并按
  plan 顺序重排；输出 `build_state.json` 与 `change_log.json`（复用/新建/重建/删除/移除空占位）。
- 输出文件名取契约里的 `.pptx` 提示（如 `deck_final.pptx`），否则 `presentation.pptx`。
- 失败时看 stderr：plan 校验未过 → 先回 Step 3；缺模板/缺 python-pptx → 按提示处理。

### Step 5 — 渲染预览与检查

```bash
python3 "$SKILL/scripts/render_preview.py" --work "$W" --output "$O"
```

- 有 LibreOffice（`soffice`/`libreoffice`/`unoconv`/macOS 应用）→ `/app/output/preview/<deck>.pdf`
  （+ pdftoppm/PyMuPDF/sips 转 PNG）；`render_manifest.json` 记录渲染器、PDF 路径、页数（应=页数）、
  PNG 列表、`status=rendered`。
- 无渲染器 → 写 `preview/deck_preview.html`（结构预览），`status=unavailable`/`preview_mode=
  structural_html`，在 limitations 写明；**不要伪造 PDF/PNG**。

### Step 6 — 成品门禁与组装

```bash
python3 "$SKILL/scripts/validate_deck.py" --work "$W" --output "$O"
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

- 成品门禁 P10–P11：deck 存在/可打开、页数/标题/备注/脚注/版式与 plan 一致；render manifest
  与页数一致或诚实 fallback。
- 组装：`slide_evidence_map.json/.csv`（每页证据+匹配模式）、`source_map.json`（来源 sha/块数/
  被引页）、`template_report.json`（master/layouts/使用版式/改动）、`notes.md`、`deck_plan.json`、
  `change_log.json`、`render_manifest.json`、`presentation_report.md`、`validation_report.json`、
  `run_notes.json`、`result.json`。
- 契约键映射：presentation/deck/pptx/slides→成品 pptx；speaker_notes/notes→`notes.md`；
  slide_evidence_map/evidence/mapping→`slide_evidence_map.json`；source→`source_map.json`；
  template→`template_report.json`；render/preview→`render_manifest.json`；
  report/summary→`presentation_report.md`；result→`result.json`；不认识的键写 `<slug>.json`
  摘要。契约值里的文件名会被复制/使用（`work/contract_overrides.json` 可覆盖）。
- 检查：`ls -l "$O"`；`result.json` 含 `case_id` 与全部契约键且文件非空；报告含页级引文/限制；
  `preview` 下有 PDF/PNG 或结构预览。

### Step 7 — 异常与降级

| 情况 | 处置 |
|---|---|
| 没有 python-pptx | `probe_env` 报告 false；改用带 python-pptx 的运行时（如 scientific-python）；build/inspect 会明确报错，不产出假 PPTX |
| 有模板但无 starting deck | plan `mode=new`；所有页按模板版式新建 |
| 有 starting deck 但无模板 | `read_case.py` 把该 pptx 同时作为 template；`mode=adapt` 或 `new` 均可 |
| 模板版式名与 plan 不完全一致 | `build_deck.py` 名称模糊匹配并记录实际版式；plan 最好用 `inspect_template` 的真实名 |
| 模板示例页/起始 deck 多余页 | new 模式删除模板示例页；adapt 模式删除多余旧页（`change_log.json` 记录） |
| 材料是 PDF/扫描件 | `extract_sources.py` 多路线提取；无文本写 warning，不编造引文；在 limitations 说明 |
| 材料缺少某页/某图 | 不引用不存在内容；`sources_not_used` 或 limitations 写明；证据只来自可核对文本 |
| 无渲染器 | 结构预览 HTML + manifest `unavailable` + `result.status=partial` + limitations 说明 |
| 讲稿超时 | 删/压缩 notes；按页估算（P03 会给出每页分钟数） |
| 页数/时长约束冲突 | 以 case.json 的 slide_count 为硬约束，压缩/合并页面；时长靠 notes 控制 |
| 时间不够 | 先完成 title+content+limitations 页与 plan（含证据/讲稿/uncertainty）→ 校验 → build → assemble，保住可交付 PPTX 与 result.json；其余写 limitations |

### 效率建议（64 请求 / 900 秒内）

- Step 0 的 4 条命令各一次；`inspect_template` 输出一次读清可用版式与起始页。
- `grep_sources.py` 2–4 次批量找候选句（可 `--out` 存候选），读一次 `documents.json` 补上下文。
- `deck_plan.json` 写 1 次（每页 2–4 条要点、80–150 词讲稿、1–2 条证据、一句 uncertainty）；
  `validate_deck` 失败按表修 1–2 次；build/render/assemble 各一次；报告/notes/矩阵由脚本生成。

## 本地自检

```bash
PY=/path/to/python-with-pptx; PYTHONDONTWRITEBYTECODE=1 $PY "$SKILL/scripts/selfcheck.py" --work /app/work
```

用自造合成案例（运行时生成默认模板 + 3 页起始 deck；由文本生成 1 页 PDF 论文；8 分钟 / 5 页；
plan 为标题+2 内容（含双栏）+限制+结论，5 条逐字引文）跑通 发现→抽取→模板检查→计划校验→
adapt 构建（复用 3 页+新建 2 页）→渲染（本机无 LibreOffice 时走结构预览）→成品校验→组装，
并测 10 个负例（页数、引文、讲稿、uncertainty、数字、版式、来源、缺少限制页、无证据、
deck 缺失）。预期 `RESULT: PASS (38/38 checks)`。

## 文件分工

| 路径 | 作用 |
|---|---|
| `scripts/probe_env.py` | 探测 python-pptx、渲染器、PDF 工具与目录 |
| `scripts/read_case.py` | 发现受众/时长/页数、模板与起始 deck、材料（S1..）、规则/约束、契约 |
| `scripts/extract_sources.py` | 材料→分段文本块（`block_id`，PDF 带 `page`）+ 来源清单 |
| `scripts/grep_sources.py` | 在材料块中找候选原文句与定位（逐字复制用） |
| `scripts/inspect_template.py` | 列出模板 master/layouts/占位符与起始 deck 现有页 |
| `scripts/validate_deck.py` | P01–P09 计划门禁 + P10–P11 成品/渲染门禁 |
| `scripts/build_deck.py` | 基于模板/起始 deck 生成可编辑 PPTX（new/adapt），填占位符/备注/脚注 |
| `scripts/render_preview.py` | LibreOffice→PDF→PNG；无渲染器时结构预览 HTML |
| `scripts/assemble_outputs.py` | 组装证据映射、来源表、模板报告、notes、报告、`result.json` |
| `scripts/selfcheck.py` | 合成案例端到端 + 10 个负例（需 python-pptx） |
| `reference/plan_schema.md` | `deck_plan.json` 字段与 P01–P11 规则、设计规范 |
| `reference/template_and_render.md` | 模板版式/占位符、起始 deck 改编、渲染路线与诚实降级 |
| `reference/evidence_rules.md` | 页级证据、逐字引文、数字核对、不确定性与来源规则 |
| `reference/checklist.md` | 交付前检查清单与常见 FAIL 修法 |
| `templates/deck_plan.template.json` | plan 骨架 |
| `examples/synthetic_case/` | 合成案例输入（材料 + case + 合成 plan；模板/起始 deck 运行时生成） |
| `examples/example_output/` | 合成案例运行产物（文本部分；**示例，不含二进制 PPTX/渲染图**） |

## 限制

- 必须依赖 python-pptx（运行时由 scientific-python 等提供）；`probe_env.py` 会先报告。
- `build_deck.py` 的版式匹配按名称精确→包含→词集合相似度；模板版式名极不常见时请用
  `inspect_template.py` 的真实名称。复杂模板的 SmartArt/图表占位符以文本替换为主，不重绘图表。
- 无 LibreOffice 时只能做结构预览（HTML），不会伪造 PDF/PNG；`result.status` 会标 partial。
- 讲稿时长是估算（中文 220 字/分 + 英文 130 词/分），实际需试讲；要点/字数阈值是启发式。
- 引文逐字校验做空白/弯引号归一化，跨块拼接会被拒绝（按页/按块引用）。
- 不生成材料中没有的数据/引用；不联网；不把 PPT 做成图片稿。
