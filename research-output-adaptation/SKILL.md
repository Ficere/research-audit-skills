---
name: research-output-adaptation
description: 把科研源材料（论文/摘要/技术报告）改写成面向指定读者与文体的可编辑稿件，同时逐项保住数字、单位、限定条件、引用、图表编号与结论强度，并交付逐句修改记录、来源映射与待确认项。适用于受众适配改写、论文改科普、技术报告改项目材料、摘要改写、跨文体转换；当任务要求"保留来源/事实不漂移/改动可复核/篇幅上限"时使用。
---

# 科研产出转化写作：换读者/换文体，事实与来源一分不丢

输入是一份（或多份）事实底稿 + 目标读者/文体/篇幅约束，输出是**可直接使用、可继续编辑**
的目标文稿，加上**能逐条回溯**的保留事实、来源映射、改动清单与待确认项。核心做法是先把
"必须保留什么"确定性列出来（retention plan），再写，再用脚本逐项核对源文与稿件的数字、
限定、引用、术语、论断强度与篇幅；**不是让模型"凭印象改写"**，也不是只给写作建议。

本 Skill 的链条：**受众画像 → 取舍策略 → 受约束起草 → 保真/受众核对 → 逐段对照与交付**。
它刻意把"读得懂 / 留得住 / 说得准 / 接得住"做成可运行的检查，而不是口号。

## 何时使用

触发示例：「把这篇论文改成面向公众的科普稿，数字不能变」「把技术报告改写成给管理层的两页简报」
「按这个读者和体裁改写，保留来源并给我改动清单」「adapt this research output for a different
audience/genre, preserve facts and citations」「摘要改写成项目申报材料，保留样本量和局限性」。

反例（不要用本 Skill）：需要补充/检索新材料（先用检索类 Skill）；纯格式排版（字体/版式）；
只翻译不换读者（用翻译 Skill）；需要新的科学判断（本 Skill 不新增结论）。

## 不变量（任何一步都不能破）

1. **事实只来自输入**：数字、单位、比较基准、样本量、p 值/置信区间、图表编号、引用、限定条件
   只能来自 `/input` 的材料；不补造文献、数据或结论，不凭"常识"修正源文。
2. **结论强度不升级**：源文说 *may / suggest / associated with / in vitro / in mice / preliminary /
   observational*，稿件不得改写成 *proves / causes / cures / always / guarantees*；不得删掉限定语。
3. **删的是冗余，不是证据**：结论、关键数据、限定条件、方法要点、样本信息、图表引用必须保留
   （由 `retention_plan.json` 的 KEEP 列表定义）；压缩/删除必须有理由并记入 `change_log.md`。
4. **缩写首次展开、术语一个说法**：每个在稿件中使用的缩写首次出现要给全称；同一概念全文统一。
   目标读者是公众/患者/政策读者时，统计与实验行话要么不用，要么就地用一句大白话解释。
5. **可继续编辑与可复核**：交真实 Markdown 稿件 + 逐句/逐段对照 + 改动原因 + 人工确认项；
   不交"建议/提纲/片段"，不把不确定处藏起来——写进 `change_log.md`、`limitations.md`。
6. **未知不编**：材料缺数据、数字自相矛盾、体裁与篇幅冲突、内容可能涉密/未发表时，
   在稿件中保留来源可支持的写法（或省略），并在结果里明确标注，不假装已知。

## 运行契约（以 `/input/case.json` 与 `/input/task.md` 为准）

- 输入：`/input/case.json`（含 `case_id`、`task_instruction`、`output_contract`、读者/文体/约束等，
  字段名可能不同）、`/input/task.md`、源材料（md/txt/json/pdf/docx 等，可能多个）。**先实际读文件。**
- 输出：`/app/output/`。`result.json` 必须含 `case_id` 与 `case.json.output_contract` 的**每个字段**；
  字段值用本 Skill 产出的相对路径（如 `"deliverable.md"`），详见 `reference/output_contract.md`。
- 工作目录：`/app/work`（所有中间产物）；Skill 目录：`/skills/weekly-skill`。
- 资源：只用 Python 3 标准库即可跑；≤50 个文本文件、单文件 ≤500KB、总计 ≤2MB；不放二进制。
- 执行预算：64 次模型请求 / 900 秒 / 每次响应 16384 tokens。**先保存一版可用结果，再迭代改进。**
- 不预置任何固定案例答案；同一流程换源文、换读者、换文体都要能跑。

## 工作流（按顺序执行，不要跳步）

设 `SKILL=/skills/weekly-skill`、`W=/app/work`、`O=/app/output`（本地自检时换成对应目录）。

### Step 0 — 侦察环境（约 5 秒）

```bash
mkdir -p "$W" "$O"
python3 "$SKILL/scripts/probe_env.py" --input /input --output "$O" --work "$W"
```

记下 `INPUT N files`、`text_capable`、`pdf_capable` 与模块列表。PDF 若 `pdf_capable=False`，
用运行时 PDF 工具把正文抽到 `$W/source.txt`，再在 Step 2 加 `--extra-text "$W/source.txt"`。

### Step 1 — 读题与发现契约

```bash
python3 "$SKILL/scripts/read_case.py" --input /input --work "$W"
```

**然后亲自完整读 `/input/case.json` 和 `/input/task.md`**（不要只看脚本摘要）。确认：
- `output_contract` 有哪些字段、每个字段的说明文字（它决定了要交什么产物）；
- 目标读者（知识背景、阅读目的）、目标文体、语言、篇幅上限/下限、必需章节、禁用表达；
- 哪些字段是硬约束、哪些只是暗示。脚本把从 `case.json` 键和 `task.md` 正则提取的线索放在
  `case_brief.json` 的 `hints` 里；**以原文为准**。

发现脚本解析错/漏（例如读者是"临床医生"、体裁是"policy brief"、篇幅"不超过 900 字"）时，
写 `$W/case_brief.overrides.json` 覆盖（只写要改的键；`constraints` 会做字典合并）：

```json
{"audience": "临床医生（熟悉术语，关注可操作性）", "genre": "policy brief",
 "constraints": {"max_words": 900, "required_sections": ["Summary", "Recommendations"]}}
```

### Step 2 — 建源文模型（带稳定定位符）

```bash
python3 "$SKILL/scripts/extract_source.py" --brief "$W/case_brief.json" --input /input \
  --out "$W/source_model.json"
# PDF 文本已另存时：
# python3 "$SKILL/scripts/extract_source.py" --brief "$W/case_brief.json" --input /input \
#   --out "$W/source_model.json" --extra-text "$W/source.txt"
```

输出块 `B01…`、句 `B03.S2`，以及数字（带单位）、引用、图表编号、限定语（hedging /
correlational / causal / certainty / conditions）和缩写展开。**定位符 `src:<file>:<block>.<sent>`
贯穿证据映射与改动记录**；源文件里的字段名、语种无所谓，脚本做启发式抽取后你必须通读核对。

- JSON/CSV 材料会被展平成可读文本；表格以 `kind=table` 的块保留。
- OCR/PDF 抽出的文本可能丢单位或断行：重要数字在 `source_model.json` 里核对一遍。

### Step 3 — 受众与文体画像（写进稿件计划，不是形式主义）

读 `reference/audience_profiles.md`，为当前案例确定：

| 维度 | 要定的事 |
|---|---|
| 读者 | 先验知识、阅读目的、与主题的距离（公众/患者/临床/跨学科/政策/专家） |
| 文体 | 结构模板、标题风格、是否允许第一人称、引用形式、段落长度 |
| 解释动作 | 需要展开的缩写/术语、必须给的类比或例子、公式是否改写为文字、行话白名单 |
| 篇幅 | 总字数/字符上限、各部分预算；上限优先于完整复述 |
| 保留 | 必须保留的证据元素（见 Step 4 KEEP 列表）+ 必须保留的强度词 |

把结论写进 `$W/audience_brief.json`（`{"audience": ..., "genre": ..., "moves": [...], "jargon_policy": "explain|allow|define_once", "section_budget": {...}}`），
`assemble.py` 会输出 `audience_brief.md`。若材料里没有可直接采信的读者/文体信息，按 `read_case.py`
的假设执行并把假设记入待确认项。

### Step 4 — 定取舍策略（KEEP / COMPRESS / DROP）

```bash
python3 "$SKILL/scripts/plan_retention.py" --source "$W/source_model.json" \
  --brief "$W/case_brief.json" --out "$W/retention_plan.json"
```

脚本逐句给出 `keep | compress | drop` 与理由，并汇总 `must_keep`（句子 id、数字、引用、图表、
条件、强度词）。**通读 KEEP 列表**：结果/结论、关键数据、样本与设计、限定条件、引用与图表必须保留；
背景/方法细节可压缩；致谢、基金、利益冲突、作者贡献、参考文献列表等样板可删。

启发式会犯错（例如把方法里的某句数字判成 KEEP、把某句关键局限判成 COMPRESS）。
用 `$W/retention_overrides.json` 修正，而不是在稿件里含糊处理：

```json
{"keep": ["B09.S15"], "compress": ["B04.S3"], "drop": [],
 "extra_must_keep_terms": ["baseline SBP", "single-centre"]}
```

判断标准：如果把这句话删掉，读者是否还能正确判断"结论是什么、有多强、在谁身上、怎么来的、
有什么局限？"不能 → KEEP；只是展开/重复 → COMPRESS；与科学内容无关 → DROP。

### Step 5 — 起草稿件（受约束写作）

输出写到 `$W/draft.md`（也可用 `deliverable.md`/`adapted.md` 等名字；`assemble.py` 自动发现）。
按以下顺序写：

1. **标题**：读者能懂、保留关键对象与强度（不写"革命性突破"）。
2. **开头**：用 1–2 句回答"这对读者意味着什么"，不引入源文没有的新事实。
3. **主体**：按 KEEP 列表逐条覆盖——每条关键结论都要出现；有数据的结论必须带数字与单位；
   有比较的结论必须带比较对象；有样本/设计的结论要带样本量与设计（如 RCT/队列/动物/体外）；
   有局限的结论要带限定（样本、时长、人群、模型、观察性）。
4. **限定与局限**：保留源文的 hedging（may/suggest/associated with）与适用范围；
   不要用"证明/治愈/彻底/一定"等源文不支持的词。
5. **术语**：首次出现的缩写写全称 `全称 (ABBR)`；同一概念全文只用一个说法；
   公众/患者/政策读者：行话要么换大白话，要么 `术语（一句解释）`。可把锁定结果写成
   `$W/terminology.json`（见 `reference/fidelity_rules.md`）。
6. **引用与图表**：源文的引用编号/作者-年份、Figure/Table 编号必须原样出现；
   不要新增参考文献，不要把 Figure 2 写成"下图"而不给编号。
7. **篇幅**：先按上限留 10% 余量。超限时**压缩背景/方法细节/重复**，不要删结论数字与限定。
8. **不新增**：不引入新数字、新数据、新文献、新因果判断、新结论；不确定就删除或标"待确认"。

**体裁模板**见 `templates/`：`news_summary.md`（公众科普）、`policy_brief.md`（政策简报）、
`plain_language_abstract.md`（通俗摘要）、`technical_brief.md`（技术/项目材料）。按目标文体选一个并
删除模板里不适用的小节；要求"翻译成另一个语言"时保持上述不变量并沿用该语言术语表。

不想套模板时，最小可靠结构：`标题 → 一句话结论 → 关键证据（≥1 条带数字）→ 适用范围/局限 → 备注`。

**先写完整稿再核对**，不要边写边改脚本；`verify_fidelity.py` 会给你精确到定位符的修稿清单。

### Step 6 — 保真与受众核对（核心循环）

```bash
python3 "$SKILL/scripts/verify_fidelity.py" --draft "$W/draft.md" --brief "$W/case_brief.json" \
  --source "$W/source_model.json" --retention "$W/retention_plan.json" --work "$W" \
  --out "$W/fidelity_report.json" --md "$W/fidelity_report.md"
```

输出 `FIDELITY status=fail …` 时退出码为 1。**逐条修 ERROR，再重跑，直到 errors=0**；WARNING 要么修，
要么在 `change_log` 的待确认项里写明理由（例如源文自身缺读者信息/字数冲突）。

| 错误码 | 含义 | 修法 |
|---|---|---|
| `length_exceeded` / `length_below_min` | 超/低篇幅 | 先删背景与方法细节、合并重复；不要删数字/限定 |
| `number_missing` | KEEP 数字没进稿 | 把数字和单位补回（保持原值，不改写单位） |
| `number_unsupported` | 稿里出现源文没有的数据型数字 | 删掉或改回源文数字；不能"约""翻倍"造新数 |
| `citation_missing` / `figure_ref_missing` | 引用/图表编号丢了 | 原样补回 `[n]` 或 `Figure n`/`Table n` |
| `condition_missing` | 限定条件（体外/小鼠/患者/单中心/观察性…）丢了 | 补回条件与适用范围 |
| `hedge_lost` | 源文的可能/相关语气全没了 | 用 may/suggest/associated with 等保留强度 |
| `causal_overclaim` | 稿里出现源文不支持的因果/绝对断言 | 改成相关/可能表达，或删去该句 |
| `abbrev_not_expanded` | 缩写首次出现没展开 | 首次写 `全称 (ABBR)`；确需保留则写入 `terminology.json` 的 `allowed_abbreviations` |
| `jargon_unexplained` | 对目标读者用了未解释的行话 | 换大白话或紧跟一句解释/括号；确属读者已知可加 `allowed_jargon` |
| `must_keep_claim_missing` | KEEP 论断在稿中几乎找不到 | 补写该论断（可压缩措辞但不能丢） |
| `term_missing` / `term_variant_used` | 术语未用/不一致 | 统一到 `terminology.json` 的 canonical |
| `section_missing` | 要求的章节缺失 | 按 `case_brief.constraints.required_sections` 加标题 |

`terminology.json`（可选，放 `$W`，会被 `assemble.py` 带进输出）：

```json
{"audience": "general public", "canonical": {"步行计划": ["走路项目", "健走计划"]},
 "allowed_abbreviations": ["SBP"], "allowed_jargon": ["BMI"], "must_terms": ["步行计划"]}
```

**人工复核清单**（脚本查不了语义，必须自己看）：
1. 每个 KEEP 论断在稿里是否**意思一致**（数字对不等于论断对；注意比较对象、时间点、人群）；
2. 源文的限定是否**贴着被限定的结论**，而不是堆在文末；
3. 读者不查背景能否读懂：每个未解释的术语/缩写/测量指标是否都有一句说明；
4. 有没有源文没有的"常识"补全、程度词（大幅/显著）或因果暗示；
5. 篇幅分配是否合理：结论与证据占主体，背景与方法不过半。

把人工确认/存疑写进 `$W/decisions.json`（可选）：`{"human_confirmations": [{"issue": "...", "message": "...", "question": "..."}], "unresolved": [...], "limitations": [...]}`。

### Step 7 — 组装交付物（门禁）

```bash
python3 "$SKILL/scripts/assemble.py" --input /input --work "$W" --output "$O"
```

它会重新跑核对，然后写出：`deliverable.md`（可编辑稿件）、`preserved_facts.json/.md`、
`evidence_map.json`（稿句→源句定位/引文，含 KEEP 论断反向覆盖）、`change_log.md/.json`
（逐句 keep/compress/drop+理由、稿段→源段、人工确认、未解决）、`audience_brief.md`、
`limitations.md`、`terminology.json`、`contract_fields/<字段>.json` 与 `result.json`。
**看到 `RESULT: PASS` 才算完成**；若 `RESULT: FAIL`，回到 Step 6 修稿，再重跑 Step 7。

### Step 8 — 收尾

- `ls -l "$O"` 对照 `output_contract` 每个字段确认；`result.json` 里每个 contract 键都要有值。
- 不要把源材料、草稿、内部报告之外的杂物放进 `/app/output`；不要提交/上传任何东西。
- 不确定、未做、假设都写在 `limitations.md` / `change_log.md`，状态用 `partial`，不要假装完成。

## 保真与受众规则（速查）

详见 `reference/fidelity_rules.md`。要点：

- **必须保留优先级**：结论 > 关键数字（带单位与分母）> 条件/局限 > 样本与设计 > 方法要点 >
  引用与图表编号 > 术语一致性 > 背景与动机。
- **强度阶梯**：`proves/causes/cures`（强因果，不得升到此）→ `shows/demonstrates`（确定性）→
  `is associated with / linked to`（相关）→ `may/might be associated with / suggests`（推测）→
  `in vitro/in mice/observational/single-centre/preliminary`（适用范围限制）。改写时**只能同级或更弱**。
- **数字规则**：不改数值、不换单位、不改小数点/百分比/置信区间；保留比较对象与时间点；
  `p = 0.002` 不能写成 "p<0.05" 之类的近似；不能把 "7.5%" 写成 "约 8%"（除非另标原文值）。
- **删改规则**：删减只针对背景展开、方法步骤细节、重复表述、样板段落；删减必须给理由并保留定位符。
- **受众适配**（公众/患者）：先给结论与意义；把机制换成动作与结果；把统计量换成可感知表述时
  **仍附原数字**（例如 "血压平均下降 7.5 mmHg"）；首次出现缩写写全称；行话就地解释。
- **受众适配**（临床/专家）：保留方法与统计细节，不删置信区间与 p 值，不口语化稀释限定。
- **受众适配**（政策/管理）：保留决策相关的结果、成本/规模/条件、不确定性与"尚不能推广"的边界；
  不要把观察性研究写成因果政策建议。

## 常见坑（来自真实失败模式）

1. **只给提纲/建议**：题目要"可直接使用的稿件"；`deliverable.md` 必须是完整可编辑成稿。
2. **压缩时删掉限定**：把"在老年社区人群中、观察性、12 周"删成"走路降血压"——`condition_missing`/`hedge_lost`。
3. **把相关写成因果**：源文 "associated with" → 稿 "leads to/causes"——`causal_overclaim`。
4. **四舍五入/换单位**：源文 7.5 mmHg → 稿 "约 8 mmHg"——`number_missing`/`number_unsupported`。
5. **缩写不展开或前后不一**：SBP 首次出现不给全称；同一概念 SBP/systolic BP 混用。
6. **字数是硬约束**：超 1 个字也算超；先删背景再删方法细节，最后才考虑合并限定（仍不得删）。
7. **新增文献/年份**：`change_log` 要记修改，不能借"补充引用"加源文没有的文献。
8. **源文冲突**（两个数字不一致、摘要与结果不一致）：不要悄悄选一个；保留差异并在
   `change_log`/`limitations` 里列为待确认。
9. **不要重跑 `plan_retention` 而丢掉 overrides**：overrides 文件一直在 `$W` 里，会自动应用。
10. **PDF/JSON 源**：先看 `extract_source.py` 的抽取统计与 `source_model.json` 块文本，别假设字段名。

## 环境与降级

- 正常路径：Python 3 + 标准库（`probe_env.py` 显示 `text_capable=True`）。
- PDF 文本：优先 `pdftotext`；否则 `pypdf`/`fitz`/`pdfminer`；都没有就用运行时 PDF 工具抽文本并
  `--extra-text`。抽不出文本时如实写进 `limitations.md`，不要编造源文数字。
- `docx`：用 `python-docx` 或 `zipfile` 解 `word/document.xml`（脚本已内置兜底）。
- JSON 源材料：展平为 `[key] value` 行；若关键数字在键名里（如 `{"n": 48}`），在 `source_model.json` 里
  确认是否抽到，必要时把该行补进 `--extra-text` 的文本文件。
- 无外部网络依赖；不需要生图/Office 渲染（本 Skill 只交文本产物）。

## 文件分工

| 文件 | 作用 |
|---|---|
| `scripts/probe_env.py` | 探测 Python/PDF/Office 能力与输入文件清单 |
| `scripts/read_case.py` | 发现 `case_id`、`output_contract`、读者/体裁/约束与源文件；合并 overrides |
| `scripts/extract_source.py` | 源文→块/句（稳定定位符）+ 数字/引用/图表/限定语/缩写 |
| `scripts/plan_retention.py` | 逐句 KEEP/COMPRESS/DROP + `must_keep` 汇总；支持 overrides |
| `scripts/verify_fidelity.py` | 确定性核对（数字/引用/图表/条件/强度/缩写/行话/篇幅/覆盖/可读性） |
| `scripts/assemble.py` | 对齐证据、生成保留事实/证据映射/改动记录/result.json + 交付门禁 |
| `scripts/selfcheck.py` | 合成样例端到端自检 + 12 个负例（不依赖隐藏案例） |
| `reference/audience_profiles.md` | 6 类读者的画像与改写动作 |
| `reference/fidelity_rules.md` | 保留优先级、强度阶梯、术语/行话政策、术语文件格式 |
| `reference/output_contract.md` | 运行契约、`result.json` 字段映射与状态约定 |
| `reference/quality_checklist.md` | 逐条对照评分维度的发布前检查清单 |
| `templates/*.md` | 4 种体裁的可编辑模板 |
| `examples/` | 合成示例（非正式案例）输入与示意输出 |

## 限制

- 脚本是**词法级**核对，不能判断语义等价、反讽、段落间逻辑；`evidence_map` 基于内容词重叠，
  弱匹配必须人工复核。
- 自动 KEEP 计划是启发式：方法/背景/讨论的边界与"关键限定"的判定可能漏或多，用 overrides 修正。
- 不新增材料、不做外部事实核查（除非运行时另有检索工具且任务允许）；引用真实性以源文为准。
- 只交文本产物，不负责版式渲染、生成图或 Office 二进制文档。
