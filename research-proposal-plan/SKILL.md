---
name: research-proposal-plan
description: 从课题指南、前期数据与文献材料生成可编辑的开题报告与研究计划书（Markdown + Word, 含 PDF/PNG 预览）：七要素齐全（研究背景与缺口、研究问题、目标、技术路线、阶段计划、风险与备选方案、预期成果），目标-问题-路线-里程碑-风险-成果逐项对应，里程碑/预算落在给定周期与经费内，每条关键论断带引用或源数据摘录映射。适用于「写开题报告」「写研究计划书」「research proposal / study plan」「基金申请计划」「项目计划书」「把课题指南＋前期数据写成开题」等请求。
---

# 开题报告与研究计划书（七要素对齐 + 计划可行性 + 证据映射）

把一组材料（课题指南/申报要求、前期数据、文献与组内讨论、周期/经费/人员/数据/伦理
约束）变成一份**立得住、对得上、排得开、说得清**的开题报告与研究计划书：问题可证伪、
目标可考核、路线可执行、里程碑落在周期内、预算不超上限、风险有触发信号与备选方案、
每个关键论断能追溯到真实引用或源数据。核心做法：先把材料抽成 `proposal.json`
（约束 + 七要素 + 论断证据），用 `validate_proposal.py` 做结构/对齐/可行性门禁，再渲染
可编辑 Markdown + Word 与真实预览，最后 `finalize.py` 出 `result.json`。

## 何时使用

触发：「帮我把这份课题指南和前期数据写成开题报告」「写研究计划书/项目计划书」
「写 proposal/study plan」「目标、路线、里程碑、风险要一一对应」「预算要落在 60 万以内并
给出考核指标」等。

不适用（换别的流程）：只做文献检索/综述整合；只修改一篇已成稿论文的语言/格式；
只做实验方案可行性审查（用实验方案评估 Skill）；只做演示文稿（用 PPT Skill）；
只要研究想法卡（用想法卡/构思流程）。

## 硬不变量

1. **事实与数字不凭空改变**：材料里的数字、条件、术语、引用只能原样引用并带来源；
   不新增材料外的事实。材料没给的信息（如入组速度）写成 `assumption`/`judgment` 并进
   `uncertainties`，或写进风险与备选方案。
2. **七要素齐全**：研究背景与问题缺口、研究问题（1–3 个、可证伪）、研究目标（指标/
   阈值/样本/对照/时间点、对应某个问题）、技术路线（工作包：输入/方法/输出/依赖、
   覆盖问题）、阶段计划（里程碑：月份/工作包/交付物/验收标准）、风险与备选方案
   （数据/方法/进度/伦理或合规；触发信号/影响/备选/决策点）、预期成果（对应目标、
   考核方式、时间）。
3. **对得上**：每个问题至少有 1 个目标；每个目标至少被 1 个成果覆盖；每个工作包被
   至少 1 个里程碑调度；每个问题至少被 1 个工作包覆盖；目标/成果/里程碑/决策点/预算
   月数都 ≤ 给定周期；预算合计 ≤ 给定上限；工作包依赖无环。
4. **说得清**：每条关键论断有证据——`citation`（必须在该材料引用列表里，最好
   `verified`）、`source_data`（`file#Lx` + 原文摘录 `quote`，校验回读核对）、或显式
   标注 `assumption`/`judgment`（写 `why`）。不允许无标签断言。
5. **可编辑交付**：`proposal.json`（事实源）→ `proposal.md`（可编辑 Markdown）+
   `proposal.docx`（真实 Word，标题/段落/表格）+ `preview.png` 等真实页面预览 +
   `proposal.pdf`；`evidence_map.json`、`change_log.json`、`changes.md`、`result.json`。
6. **诚实**：未核验引用、材料缺口、假设、周期/预算缺口、学科规范冲突都要写进
   `uncertainties`/`exceptions`；不编造平台分数或评测结论。

## 运行契约

- 输入：`/input/case.json`、`/input/task.md`，以及材料（课题指南/申报要求、前期数据、
  文献、组内讨论、数据清单等 `.md/.txt/.docx/.pdf/.csv`）与可能的
  `artifacts/*workorder*.json`（`read_case.py` 读取并记录）。
- `output_contract` 可能是字段→说明字典（如 `{"case_id":"原样保留","deliverable":
  "可编辑的目标文稿/结构化产物","preserved_facts":"…","evidence_map":"…",
  "change_log":"…"}`），也可能是字段→文件路径；`core.parse_contract` 自动区分，
  `finalize.py` 回填结果字段。
- 输出：`/app/output/`：`proposal.md`、`proposal.docx`、`preview.png`（多页时
  `preview_p2.png`…）、`proposal.pdf`、`evidence_map.json`、`change_log.json`、
  `changes.md`、`result.json`（以及契约要求的别名文件）。
- 工作目录：`/app/work/`；Skill：`/skills/weekly-skill/`。
- 预算 64 请求 / 900 秒 / 16384 tokens。每步先落盘。
- 依赖：Python 3 标准库；`python-docx`（生成 Word）、Pillow（预览页）为推荐依赖；
  `soffice`/`libreoffice` 可选（Word→PDF 矢量转换）。缺失时按「环境降级」处理。

## 工作流

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; IN=/input
mkdir -p "$W" "$O"
```

### Step 0 — 侦察环境

```bash
python3 "$SKILL/scripts/probe_env.py" --work "$W"
```

记下 `python-docx`、Pillow、`soffice` 是否可用。无 `python-docx` 时仍交 `proposal.md` +
预览 PNG/PDF，并把 Word 缺失写进 `exceptions`（或按契约调整）。

### Step 1 — 读题 + 清点材料与契约

```bash
python3 "$SKILL/scripts/read_case.py" --input "$IN" --work "$W"
```

产出 `case_digest.json`（`case_id`、`output_contract_files`、
`output_contract_result_fields`、`workorder`、材料清单+sha256、`task.md` 摘要）与
`materials_text/`（可读材料纯文本，带行号可对照）。**完整读 `/input/task.md`** 与指南，
确认：周期、经费上限、人员/数据条件、伦理/合规要求、截止日期、必须回答的问题、
交付格式与语言。

### Step 2 — 抽取约束与候选证据

```bash
python3 "$SKILL/scripts/extract_proposal.py" --input "$IN" --work "$W" --write-skeleton
```

产出 `extracted_proposal.json`（解析出的 `duration_months`、`budget_total`、`currency`、
`personnel`、`data`、`ethics_required`、`deadline`、候选引用/事实/人员/数据行，全部带
`file#Lx`）与 `proposal.draft.json`（约束已填、其余为空的骨架）。**必须核对**：

- 周期：读「执行期 24 个月」「2 年」等，换算成 `duration_months`；找不到时不要猜——
  在 `uncertainties` 写明假设并请用户确认（或写 `constraints` 里注明来源）。
- 预算：读「总经费 60 万元」→ `budget_total=600000`、`currency="CNY"`；不要把设备上限
  当总预算。
- 伦理：出现「伦理审查/知情同意/IRB」→ `ethics_required: true`（风险必须覆盖伦理）。
- 数据/人员：把材料里的可用数据、样本量、人员条件原文写进 `constraints`（带来源）。
- 引用：只用材料里真实出现的引用（DOI/URL/作者年份）；无法核验的标
  `verified: false` 并列入 `uncertainties`，不得编造 DOI/作者。

### Step 3 — 写 `proposal.json`（单一事实源）

schema 见 `reference/proposal_model.md`，写作规则与证据映射见
`reference/writing_rules.md`，检查表见 `reference/quality_checklist.md`。

- `constraints`：`duration_months`、`budget_total`、`currency`、`personnel`、`data`、
  `ethics_required`、`deadline`、`sources`（file#Lx）。
- `background`：`gap`（已知—未知—待验证的缺口陈述，不是文献罗列）、`known[]`、
  `unknown[]`、`claims[]`（论断 id）。
- `research_questions`（1–3 个）：每个 `{id, question, falsifiable, claims[]}`；
  `falsifiable` 写清「什么观察会否定它」（含阈值/样本/时间口径）。
- `objectives`：每个 `{id, maps_to, objective, metric, threshold, sample, control,
  timepoint, timepoint_month?, claims[]}`；五项缺一不可，`maps_to` 指向问题。
- `technical_route.work_packages`：每个 `{id, name, covers[], inputs[], methods[],
  outputs[], depends_on[]}`；输入来自上一步输出；依赖无环；覆盖所有问题。
- `milestones`：每个 `{id, month, wp, deliverable, acceptance}`；`month` ≤ 周期；
  每个工作包至少一个里程碑；交付物和验收标准要能判定。
- `risks`：每个 `{id, category: data|method|schedule|ethics|compliance|other, risk,
  trigger, impact, fallback, decision_point, decision_month}`；至少覆盖数据、方法、
  进度与伦理/合规；`decision_month` ≤ 周期。
- `expected_outcomes`：每个 `{id, outcome, maps_to[], verification, timeline, month}`；
  覆盖所有目标；`month` ≤ 周期。
- `budget`：`{item, category, amount, months, basis}`；合计 ≤ `budget_total`；数值来自
  材料或写明估算依据（`basis`）；设备费≤上限之类要求写进 `basis`。
- `citations`：`{id, ref, source?, verified, note?}`；`citations` 只列材料里出现的。
- `claims`：`{id, text, evidence: [{type, ...}], confidence}`；`type` ∈
  `citation`（`ref`: 引用 id）、`source_data`（`ref`: `file#Lx` + `quote` 原文摘录）、
  `assumption` / `judgment`（写 `why`）。
- `change_log`（修改动作/原因/人工确认）、`uncertainties`（未核验引用、假设、缺口）、
  `provenance`。

**写作口径**：立得住（缺口来自材料、问题具体可证伪、有阈值与否定条件）；对得上
（问题→目标→路线→里程碑→成果逐一对应，使用 `[K…]`/`[C…]` 标记）；排得开（里程碑与
预算落在 24 个月/60 万元之类约束内；月数与样本量、功效、入组速度一致）；说得清（每条
关键论断有证据、风险有触发信号与决策点、材料不足处明确标出）。

### Step 4 — 校验（结构 + 对齐 + 可行性 + 证据）

```bash
python3 "$SKILL/scripts/validate_proposal.py" \
  --canonical "$W/proposal.json" --input "$IN" --work "$W"
```

必须 `RESULT: PASS`。拦下：缺七要素；问题>3 或不可证伪；目标缺指标/阈值/样本/对照/
时间点；目标未映射问题、问题无目标、成果未映射目标、目标无成果；工作包缺输入/输出、
依赖环、未覆盖问题、无里程碑；里程碑/目标时间点/成果/风险决策月超过周期；预算超上限、
金额非数字、有预算项却无上限；风险缺触发/影响/备选/决策点、缺数据/方法/进度/伦理（或
合规）类别；引用未列出、源数据摘录与来源行不符、证据类型非法；`constraints` 缺周期等。
警告（未核验引用、里程碑早于周期 80%、预算不足 30%、claim 未被引用等）逐条看并处理。

### Step 5 — 渲染可编辑文稿与预览

```bash
python3 "$SKILL/scripts/render_proposal.py" \
  --proposal "$W/proposal.json" --out-dir "$O" --report "$W/render_report.json"
```

产出：

- `proposal.md`：编号章节（摘要、1 研究背景与问题缺口、2 研究问题与可证伪性、3 研究
  目标与考核指标、4 技术路线、5 阶段计划与里程碑、6 预算与资源契合度、7 风险与备选
  方案、8 预期成果与考核方式、9 证据与引用、10 不确定性与人工确认、11 修改记录），
  表格 + 证据标记 `[K…]`/`[C…]`，可直接继续编辑。
- `proposal.docx`：真实 Word（Heading 1/2、正文、List Bullet、Table Grid 表格；
  `Arial Unicode MS`/`Microsoft YaHei` 字体；核心属性 title/subject/comments），可在
  Word 里继续改。
- `preview.png`（及 `preview_p2.png`…）：按 A4 页面用 Pillow 真实排版的 PNG 预览（标题/
  章节/表格/页脚页码）。
- `proposal.pdf`：有 LibreOffice 时用 docx→pdf（真实文字）；否则 Pillow 页面图 PDF。
- `evidence_map.json`：claim → evidence → citation/source 的机器可读映射、引用使用表。

### Step 6 — 检查成稿

打开 `preview.png`（逐页）按 `reference/quality_checklist.md` 检查：

1. 标题/摘要/七要素齐全、编号连续；每个问题至少一个目标；每个目标有成果；预算合计
   不超过上限并写明剩余/占比；
2. 数字与材料一致（log2FC、p 值、样本量、生存率、经费、月数）；没有凭空新增事实；
3. 每个关键论断有 `[K]`/`[C]` 证据标记；`assumption`/`judgment` 明确标注未证实；
4. 风险表每行有触发信号、影响、备选方案、决策点（含月份）；
5. 里程碑月份 ≤ 周期、每工作包有里程碑、依赖关系合理；暴露的关键路径说明；
6. Word/PDF/PNG 可打开，表格完整，中文无缺字。
   发现问题改 `proposal.json` 后重跑 Step 4–5；不要只手改 `proposal.md`（会与
   evidence_map 脱节）。

### Step 7 — 交付门禁

可选写 `/app/work/changes_spec.json`（`summary`、`actions`、`limitations`）。然后：

```bash
python3 "$SKILL/scripts/finalize.py" --input "$IN" --work "$W" --output "$O"
```

`finalize.py` 会：

1. 按契约生成别名文件（如 `deliverable` → `proposal.md`/`proposal.docx`）并回填结果字段
   （`deliverable`、`preserved_facts`、`evidence_map`、`change_log`、`case_id`、`status`、
   `sources`、`exceptions`…）；
2. 写 `changes.md`（来源与修改记录：约束/可行性、七要素覆盖、论断证据表、引用、交付/
   导出检查、校验结果、不确定性、修改记录）与 `change_log.json`；
3. 门禁：`proposal.md` 标题+11 个章节齐全；`proposal.docx` 是合法 zip、有
   `word/document.xml`、≥15 段落、≥3 表格；`preview.png` 合法非空白且 ≥600px；
   `proposal.pdf` `%PDF` 且 ≥1 页；`validation_report.ok`；契约必需文件存在非空；
4. `result.json`：`case_id`、`status`、契约字段、`proposal`（约束/计数/预算）、`checks`、
   `sources`、`exceptions`、`files`（sha256）。

**`RESULT: PASS` 才交付**；`FAIL` 按 `FAIL:` 逐条修。

## 异常处理

| 情况 | 处理 |
|---|---|
| 材料没给周期/经费 | 不编：`constraints` 只写材料给的；缺的写入 `uncertainties` 并在正文
  用「如按 24 个月估算」+来源；`validate_proposal.py` 要求 `duration_months` 与
  `budget_total`（有预算项时）——请向用户索要或在 `constraints` 里给出有依据的假设。
| 周期过短、目标在周期内不可达 | 降目标/分期（例如把 O3 的验证提前到第 18 月并说明）；
  里程碑压缩但保留验收标准；把冲突写进 `uncertainties` 或风险（schedule）。 |
| 指标不可达/无依据 | 阈值必须来自材料或写明估算依据（功效计算/文献）；无依据的写
  `assumption`/`judgment` + `why`，不伪装成已证实。 |
| 引用无法获取/DOI 无效 | `verified: false` + `uncertainties` + `change_log`；关键论断不
  只依赖未核验引用（补源数据或标 assumption）。 |
| 学科规范冲突（样本量/伦理/命名） | 以指南与伦理要求为准，在 `constraints`/风险中
  体现，并在 `changes.md` 记录冲突与取舍。 |
| 缺 `python-docx` | 仍生成 `proposal.md` + 预览 PNG/PDF；`exceptions` 写明 Word 未生成；
  若契约要求 docx 而无法生成，`finalize` 会 FAIL——安装 python-docx 或改契约别名。 |
| 缺 Pillow | 无法出预览 PNG/PDF：优先用系统工具（soffice 转 PDF、`sips`/`magick` 转图）；
  仍无则交 md/docx，标 partial 并写明限制。 |
| 缺 LibreOffice | `proposal.pdf` 用 Pillow 页面图 PDF（可打开、可打印）；
  `render_report.pdf.backend` 记录 `pillow-pages`；说明 PDF 文字不可选。 |
| 输入含扫描版 PDF 无文本层 | `read_case` 标 `pdf-no-text-layer`；用运行时 OCR/看图工具读；
  读不到的写 `uncertainties`，不凭常识补造。 |
| 材料自相矛盾（样本量/时间/预算） | 不擅自合并：保留有来源的版本；冲突写入
  `uncertainties` 与风险；在 `changes.md` 列两种说法与出处。 |
| 预算超上限 | 优先削减/延后非关键项并在 `basis` 说明；或调整成果范围（分期交付）；不要
  改上限数值来「凑平」。 |
| 时间不够 | 先跑 validate+render+finalize 保住 `proposal.md`/预览/`result.json`
  （status 可能 partial），再迭代；每步先落盘。 |

## 环境降级

- Word：`python-docx` 可用则生成真实 `.docx`；不可用则只交 `proposal.md`（可编辑）+ 预览
  PNG/PDF，并在 `changes.md`/`exceptions` 写明。
- PDF：`soffice`/`libreoffice` → docx→pdf（真实文字）；否则 Pillow 页面图 PDF（多页）。
- 预览：Pillow + CJK 字体（Noto/Source Han/Arial Unicode/STHeiti…；可用
  `SCI_FIG_CJK_FONT`/`SCI_FIG_CJK_FONT_BOLD` 指定）；找不到 CJK 字体时先设字体变量，
  仍无则在 `changes.md` 说明中文可能缺字。
- 脚本只用标准库 + 可选 python-docx/Pillow；只读 `/input`；不联网。

## 限制

- 本 Skill 生成并校验「结构完整、对齐、可核验」的开题方案；科学新颖性与领域判断仍需
  作者/导师确认（`change_log` 里的 `manual_confirmation` 记录人工确认项）。
- 模板按 24 个月/60 万元之类约束校验数值与月份；跨学科特殊规范（如临床试验注册、
  动物伦理编号）需在 `constraints`/风险中自行补充。
- 预览 PNG 与 PDF（无 LibreOffice 时）是排版预览，不是 Word 的像素级一致渲染；以
  `proposal.docx` 为准。
- 不检索数据库/网络，只使用输入材料里的引用；未核验引用如实标注。
- 隐藏案例未在本地复现；`examples/` 为合成自检样例，不代表正式结果。

## 示例与文件地图

- `examples/synthetic_case/`：`guidelines.md`（24 个月/60 万元/伦理/人员/数据/截止）、
  `prelim_data.md`（前期 log2FC、生存率、样本量、捕获数）、`references.md`（C1–C3）、
  `task.md`、`case.json`（字段→说明契约）、`proposal.json`（2 问题/3 目标/3 工作包/
  4 里程碑/4 风险/3 成果/6 预算项（合计 56 万）/8 论断/3 引用）。
- `examples/example_output/`：合成样例的 `proposal.md`、`proposal.docx`、`preview.png`
  （+ `preview_p2.png`/`preview_p3.png`）、`proposal.pdf`、`evidence_map.json`、
  `change_log.json`、`changes.md`、`result.json`、`proposal.json`、
  `validation_report.json`（**示意输出，非正式案例结果**）。
- `reference/proposal_model.md`、`reference/writing_rules.md`、
  `reference/input_contract.md`、`reference/quality_checklist.md`。
- `scripts/probe_env.py`、`read_case.py`、`extract_proposal.py`、
  `validate_proposal.py`、`render_proposal.py`、`finalize.py`、`selfcheck.py`、
  `core.py`、`figlib.py`。
- 一键自检（合成样例 + 16 个反例门禁 + Markdown/证据映射确定性）：

```bash
python3 /skills/weekly-skill/scripts/selfcheck.py --work /app/work/selfcheck
```

## 最短落地顺序

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; IN=/input
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/read_case.py" --input "$IN" --work "$W"
python3 "$SKILL/scripts/extract_proposal.py" --input "$IN" --work "$W" --write-skeleton
# 读指南/前期数据/引用，核对周期、预算、伦理、真实引用后写 $W/proposal.json
python3 "$SKILL/scripts/validate_proposal.py" --canonical "$W/proposal.json" --input "$IN" --work "$W"
python3 "$SKILL/scripts/render_proposal.py" --proposal "$W/proposal.json" --out-dir "$O" --report "$W/render_report.json"
# 打开 $O/preview.png 逐页检查；有问题改 proposal.json 重跑
python3 "$SKILL/scripts/finalize.py" --input "$IN" --work "$W" --output "$O"
```
