# plan.json — 字段参考与填写规则

`work/plan.json` 是唯一事实源：`check_plan.py` 校验它，`build_deck.py` 只按它建页，
`assemble_outputs.py` 用它生成 `evidence_map.json`、`speaker_notes.md`、`qa_prep.md`。模板见
`templates/plan.template.json`，校验结果见 `work/plan_validation.json`。

## 顶层

| 字段 | 必填 | 说明 |
|---|---|---|
| `schema` | 是 | `presentation-plan/v1` |
| `case_id` | 是 | 必须等于 `/input/case.json` 的 `case_id`（`discover_input.py` 会打印） |
| `title` | 是 | 汇报标题（不是论文标题的机械复制；可含讲者/场合） |
| `goal` | 是 | `objective`（这次汇报要达成什么）+ `success_criteria[]`（可检查）+ `desired_takeaway` |
| `audience` | 是 | `who` + `prior_knowledge` + `concerns[]` + `objections[]`；决定背景比例、术语解释和证据深度 |
| `constraints` | 是 | 从 `task.md` / `case.json` 读出的硬约束，**不得猜**（见下） |
| `narrative` | 是 | `arc[]`（起承转合）、`mainline[]`（关键页 id 顺序）、`tradeoffs[]`（删了什么、为什么） |
| `slides[]` | 是 | 逐页计划（见下） |
| `qa_prep[]` | 是 | 备用问答（≥3 条总计，含页面内 `qa`） |
| `limitations[]` | 是 | ≥1 条来自源材料的真实局限；不得只讲优点 |
| `uncertainties[]` / `source_gaps[]` | 建议 | 未写明、缺图、解析质量差、需要人确认的事项 |
| `change_log[]` | 建议 | 每个取舍/版式决定的动作 + 原因（进 `change_log.json`） |

### constraints

| 字段 | 说明 |
|---|---|
| `duration_min` | 汇报总时长（分钟），从 `task.md`/`case.json` 读取；所有 `time_sec` 之和须在 85%–110% 内 |
| `slide_count` | `{target,min,max}`；题面固定页数时 `target` 必须精确匹配（除非 `allow_variance:true` 且题面允许） |
| `language` | `zh` / `en` / `bilingual` |
| `template` / `starting_deck` | 由 `analyze_template.py` 确认的文件路径；可省略（脚本会从 `template_spec.json` 读） |
| `base_deck` | `template`（用模板母版/版式新建页面）或 `starting_deck`（在给定起始稿上改） |
| `required_sections` / `must_include` | 题面/案例要求必须覆盖的章节或内容（中英文关键词都可）；校验器会检查页标题/主张/要点/备注 |
| `deliverable_name` | 输出 pptx 文件名（默认 `deck.pptx`） |
| `qa_required` | 默认 true（≥3 条问答） |

## slides[] 每一项

| 字段 | 必填 | 说明 |
|---|---|---|
| `id` | 是 | `S01`、`S02`… 唯一、按讲述顺序 |
| `kind` | 是 | `title|section|background|question|method|result|discussion|conclusion|limitations|qa|agenda|references|other`；`title/section/qa/agenda/references` 可无证据，其余必须有证据 |
| `layout` | 否 | 目标模板的版式名（大小写不敏感子串匹配）；找不到时 `build_deck.py` 按 `kind` 回退并告警。先看 `template_spec.json` 的 `layouts[].name` |
| `source_slide` | 否 | `base_deck=starting_deck` 时，复用起始稿第 N 页（1 起）：保留其设计/图片，替换标题与正文占位符、删除非占位符旧文本框、清空未用页 |
| `title` | 是 | 页标题：一句主题，不是“Introduction”这类空标签（标题页可用汇报标题） |
| `claim` | 是* | **一页一句主张**（≤ ~28 词；>40 词报错）：这页讲完听众记住这一句。`title` 页可空 |
| `bullets` | 否 | ≤6 条，每条短句（≤ ~30 词）；整页 claim+bullets ≤ ~110 词，多出的进 `notes` |
| `evidence[]` | 是* | 内容页 ≥1 条：`{source_id, block, quote, supports, note, locator?}`。`quote` 必须**逐字**来自源材料（`check_plan.py` 会在该 `block` 起做规范化子串校验，找不到会给出相近 block 建议）；`supports` ∈ `strong|moderate|weak|contradicts|background`；`note` 写为什么支持该主张。`locator` 留空时由校验器自动填 `S01 p.2 §Results [b0012]` |
| `visual` | 否 | `{kind: figure|table|diagram|none, ref, caption, block?, asset?, note?}`。`ref` 写源图/表编号（如 `Figure 2`）；`block` 指向图注/表题所在 block；`asset` 是图片文件路径（存在则插入右侧）；图片缺失时写 `note: "figure asset not available in this case"`，会在页面右侧生成引用框并在 uncertainties 记录 |
| `notes` | 是 | 讲稿（说出来的话），≥20 字符；不能是 bullets 的复述（token 重叠 >90% 报错）；应落到本页 claim（未提到会告警） |
| `time_sec` | 是* | 本页预计秒数（>0）；所有页之和 vs `duration_min*60` 在 85%–110% |
| `strength` | 是* | 有证据页必须：`strong|moderate|weak`（与证据等级、措辞一致，写入页脚与备注） |
| `qa` | 否 | `[{question, answer, backup?}]` 本页问答；`backup` 指向备用页 id |

## 硬校验清单（`check_plan.py`）

- 页数 / 时长约束、id 唯一、kind 合法、title 非占位符；claim 一句话；bullets ≤6
- 内容页必须有 claim + ≥1 条证据；每个证据 `source_id`/`block` 存在、`quote` 逐字命中、`supports` 合法
- 有证据页必须有 `strength`；notes 必填、不作 bullets 复述
- `narrative.mainline` 存在且覆盖 `method`、`result`、`conclusion/discussion`
- `qa` + `qa_prep` 合计 ≥3，evidence 引文同样逐字校验
- 页面数字（claim/bullets 中的小数、百分比、带单位数值、≥2 位整数）必须出现在源文本中
- `must_include` / `required_sections` 全覆盖
- 源解析失败/低质量时，`uncertainties`/`source_gaps`/`limitations` 必须记录
- `limitations` ≥1 条

## 写作建议

- **听众适配**：给评审 → 提前讲创新点/对照/边界；给组会 → 进度、方法细节、风险；给答辩 →
  贡献点、证据强度、局限与下一步。背景比例与术语解释据此调整。
- **主张句**：`claim` 是页面上加粗的一句话（“X 说明 Y”），`title` 是主题（“X 的证据”），
  两者别重复；`notes` 是口语解释（“这一页我想让大家看到……”）。
- **证据强度**：从设计/样本/重复/一致性判断并写在 `strength` 与 `supports`；措辞匹配
  （strong: shows/demonstrates；moderate: suggests/indicates；weak: preliminary/may）。
- **取舍留痕**：把被删内容、合并页、顺序调整写进 `change_log`，评审可复核“从源材料到成稿”。
