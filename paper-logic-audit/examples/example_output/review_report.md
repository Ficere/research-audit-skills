# 论文逻辑与论证审查报告

- **case_id**: `SELF-01`
- **运行状态 (status)**: `ok`
- **生成时间 (UTC)**: 2026-12-17T11:34:26Z
- **稿件来源**: `work/_selfcheck/caseA/paper.txt`（txt, extractor=plain-text, sha256=637d2d4c94769ab4…）
- **解析状态 (parse_status)**: `ok`；段落块 14，词数 369，页数 1

## 1. 审查结论摘要

本轮审查共报告 **8** 个可定位问题：严重 1 个、重要 6 个、轻微 1 个（已确认 8，待复核 0）。六类检查 + 跨章节一致性中，已记录完成 7/7 项。

**优先处理（按严重度）**：
- `F1` [严重] Causal conclusion from a cross-sectional survey（Discussion · b0010 · p.1）
- `F2` [重要] Abstract reports 63% not present in the Results（Abstract · b0002 · p.1）
- `F3` [重要] Promised incident-diabetes analysis is not delivered（Introduction · b0004 · p.1）

## 2. 检查项覆盖与结果（六类 + 跨章节一致性）

| 检查项 | 状态 | 发现 | 说明 |
|---|---|---|---|
| 事实核验 (`fact`) | 已检查，未记录问题 | — | full-text reading + signal scan |
| 引用支持 (`citation`) | 发现问题 | F4 | full-text reading + signal scan |
| 方法设计 (`method`) | 发现问题 | F7 | full-text reading + signal scan |
| 统计报告 (`statistics`) | 发现问题 | F5, F6 | full-text reading + signal scan |
| 论证链 (`argument`) | 发现问题 | F1 | full-text reading + signal scan |
| 学术规范 (`norms`) | 发现问题 | F8 | full-text reading + signal scan |
| 跨章节一致性 (`consistency`) | 发现问题 | F2, F3 | full-text reading + signal scan |

> 覆盖表说明：`not_recorded` 表示本轮没有留下该检查项的实际检查记录；评审不得把它当成“无问题”。

## 3. 问题清单（按严重度排序）

| ID | 严重度 | 类别 | 类型 | 标题 | 定位（章节/页/块） | 置信度 | 状态 |
|---|---|---|---|---|---|---|---|
| F1 | 严重 | 论证链 | 事实/逻辑错误 | Causal conclusion from a cross-sectional survey | Discussion · p.1 · b0010 | high | open |
| F2 | 重要 | 跨章节一致性 | 证据不足 | Abstract reports 63% not present in the Results | Abstract · p.1 · b0002 | high | open |
| F3 | 重要 | 跨章节一致性 | 证据不足 | Promised incident-diabetes analysis is not delivered | Introduction · p.1 · b0004 | high | open |
| F4 | 重要 | 引用支持 | 事实/逻辑错误 | Citation [7] has no reference entry | Discussion · p.1 · b0010 | high | open |
| F5 | 重要 | 统计报告 | 证据不足 | p-value reported without test name, statistic, or n | Results · p.1 · b0008 | high | open |
| F6 | 重要 | 统计报告 | 事实/逻辑错误 | 'Significantly associated' with p = 0.11 | Results · p.1 · b0008 | high | open |
| F7 | 重要 | 方法设计 | 事实/逻辑错误 | Discussion claims objective sleep measures but Methods used self-report | Discussion · p.1 · b0010 | high | open |
| F8 | 轻微 | 学术规范 | 规范问题 | No limitations section and no data availability statement | Discussion · p.1 · b0010 | high | open |

## 4. 逐条证据与修改建议

### F1 [严重] [论证链/事实/逻辑错误] Causal conclusion from a cross-sectional survey

- **定位**: Discussion · p.1 · 块 `b0010` · 句 1 · 句柄 `b0010#s1`
- **原文摘录**（逐字核对）:
  > Our findings demonstrate that short sleep causes impaired glucose tolerance.
- **判断依据**: Methods report a cross-sectional survey with no randomisation or intervention, yet Discussion states that short sleep causes impaired glucose tolerance.
- **证据/来源**: kind=`design`；Methods: cross-sectional survey of 412 adults; not randomised.
- **严重度依据**: 影响主结论=True；无需新实验即可修正=True；影响可复现性=False；The main causal conclusion is not supported by the design.
- **修改建议（可执行）**: Replace 'causes' with 'is associated with' and state explicitly in the Discussion that the cross-sectional design cannot establish causality.
- **置信度 / 状态**: high / open

### F2 [重要] [跨章节一致性/证据不足] Abstract reports 63% not present in the Results

- **定位**: Abstract · p.1 · 块 `b0002` · 句 3 · 句柄 `b0002#s3`
- **原文摘录**（逐字核对）:
  > We found that short sleep causes impaired glucose tolerance, and 63% of short sleepers reported daytime dysfunction.
- **判断依据**: The Abstract reports 63%, while Results state that 58% of short sleepers reported daytime sleepiness; the value 63% appears nowhere else in the text.
- **证据/来源**: kind=`text`；Results: 'Among short sleepers, 58% reported daytime sleepiness.'
- **严重度依据**: 影响主结论=False；无需新实验即可修正=True；影响可复现性=True；Abstract-body numeric inconsistency.
- **修改建议（可执行）**: Change the Abstract value 63% to 58% to match the Results, or report the source of 63% in the Results and a table.
- **置信度 / 状态**: high / open

### F3 [重要] [跨章节一致性/证据不足] Promised incident-diabetes analysis is not delivered

- **定位**: Introduction · p.1 · 块 `b0004` · 句 4 · 句柄 `b0004#s4`
- **原文摘录**（逐字核对）:
  > In this study, we aimed to investigate whether sleep duration predicts incident diabetes over five years.
- **判断依据**: The Introduction promises a five-year incident diabetes analysis, but Methods and Results contain only a cross-sectional fasting-glucose analysis and no incident-diabetes outcome.
- **证据/来源**: kind=`missing`；No incident diabetes, follow-up, or five-year outcome appears in Methods or Results.
- **严重度依据**: 影响主结论=True；无需新实验即可修正=True；影响可复现性=False；Stated aim differs from delivered analysis.
- **修改建议（可执行）**: Either add the five-year incident diabetes analysis to Methods and Results, or rewrite the aim to the cross-sectional association actually tested and remove 'predicts incident diabetes over five years'.
- **置信度 / 状态**: high / open

### F4 [重要] [引用支持/事实/逻辑错误] Citation [7] has no reference entry

- **定位**: Discussion · p.1 · 块 `b0010` · 句 3 · 句柄 `b0010#s3`
- **原文摘录**（逐字核对）:
  > This is consistent with previous reports [7], which found similar associations.
- **判断依据**: The reference list contains entries [1]-[6]; there is no entry [7], so the claim cannot be traced to a source.
- **证据/来源**: kind=`text`；References section ends at [6].
- **严重度依据**: 影响主结论=False；无需新实验即可修正=True；影响可复现性=True；Unsupported citation.
- **修改建议（可执行）**: Add the missing reference entry for [7] or renumber the citation to an existing entry that supports the statement about previous reports.
- **置信度 / 状态**: high / open

### F5 [重要] [统计报告/证据不足] p-value reported without test name, statistic, or n

- **定位**: Results · p.1 · 块 `b0008` · 句 2 · 句柄 `b0008#s2`
- **原文摘录**（逐字核对）:
  > Short sleepers had higher fasting glucose than long sleepers (6.8 vs 5.9 mmol/L; p = 0.03).
- **判断依据**: The comparison gives a p-value but no test name, test statistic, degrees of freedom, group sizes, or confidence interval; the analysis cannot be reproduced from the text.
- **证据/来源**: kind=`missing`；No t/F statistic or 95% CI reported in Results.
- **严重度依据**: 影响主结论=False；无需新实验即可修正=True；影响可复现性=True；Reproducibility gap.
- **修改建议（可执行）**: Report the test used, the test statistic with df, group sizes for short and long sleepers, and 95% CI for the difference alongside p = 0.03.
- **置信度 / 状态**: high / open

### F6 [重要] [统计报告/事实/逻辑错误] 'Significantly associated' with p = 0.11

- **定位**: Results · p.1 · 块 `b0008` · 句 5 · 句柄 `b0008#s5`
- **原文摘录**（逐字核对）:
  > Sleep duration was significantly associated with fasting glucose in the fully adjusted model (p = 0.11).
- **判断依据**: The Results label the association 'significant' but report p = 0.11, which exceeds the 0.05 threshold; the wording contradicts the reported p-value.
- **证据/来源**: kind=`text`；Same sentence: p = 0.11.
- **严重度依据**: 影响主结论=False；无需新实验即可修正=True；影响可复现性=False；Wording contradicts its own statistic.
- **修改建议（可执行）**: Change 'was significantly associated' to 'was not significantly associated' and report the p = 0.11 and 95% CI for that fully adjusted model.
- **置信度 / 状态**: high / open

### F7 [重要] [方法设计/事实/逻辑错误] Discussion claims objective sleep measures but Methods used self-report

- **定位**: Discussion · p.1 · 块 `b0010` · 句 4 · 句柄 `b0010#s4`
- **原文摘录**（逐字核对）:
  > The strengths of this study include a large sample and objective measures of sleep.
- **判断依据**: Methods state that sleep duration was self-reported with a questionnaire, while the Discussion lists objective measures of sleep as a strength.
- **证据/来源**: kind=`text`；Methods: 'Sleep duration was self-reported with a validated questionnaire.'
- **严重度依据**: 影响主结论=False；无需新实验即可修正=True；影响可复现性=True；Methods and Discussion contradict each other.
- **修改建议（可执行）**: Remove 'objective measures of sleep' from the strengths sentence or replace it with a statement that sleep was self-reported and note this as a measurement limitation.
- **置信度 / 状态**: high / open

### F8 [轻微] [学术规范/规范问题] No limitations section and no data availability statement

- **定位**: Discussion · p.1 · 块 `b0010` · 句 5 · 句柄 `b0010#s5`
- **原文摘录**（逐字核对）:
  > We did not examine incident diabetes, which is a limitation.
- **判断依据**: Limitations are mentioned only in one sentence in the Discussion; the manuscript has no Limitations heading, no data availability statement, and no conflict-of-interest statement.
- **证据/来源**: kind=`missing`；No 'Limitations', 'Data Availability', or 'Conflict of Interest' section detected.
- **严重度依据**: 影响主结论=False；无需新实验即可修正=True；影响可复现性=False；Reporting-norm gap.
- **修改建议（可执行）**: Add a Limitations subsection that lists the cross-sectional design, self-reported sleep, and single-centre sampling, plus data availability and conflict-of-interest statements.
- **置信度 / 状态**: high / open

## 5. 主张—证据矩阵

| 主张 ID | 主张（摘录） | 定位 | 证据/支撑状态 | 备注 |
|---|---|---|---|---|
| C1 | Our findings demonstrate that short sleep causes impaired glucose tolerance. | Discussion b0010 b0010#s1 | challenged | Methods report a cross-sectional survey with no randomisation or intervention, yet Discussion states that short sleep causes impaired glucose tolerance. |
| C2 | We found that short sleep causes impaired glucose tolerance, and 63% of short sleepers reported daytime dysfunction. | Abstract b0002 b0002#s3 | challenged | The Abstract reports 63%, while Results state that 58% of short sleepers reported daytime sleepiness; the value 63% appears nowhere else in the text. |
| C3 | In this study, we aimed to investigate whether sleep duration predicts incident diabetes over five years. | Introduction b0004 b0004#s4 | challenged | The Introduction promises a five-year incident diabetes analysis, but Methods and Results contain only a cross-sectional fasting-glucose analysis and no inciden |
| C4 | This is consistent with previous reports [7], which found similar associations. | Discussion b0010 b0010#s3 | challenged | The reference list contains entries [1]-[6]; there is no entry [7], so the claim cannot be traced to a source. |
| C5 | Short sleepers had higher fasting glucose than long sleepers (6.8 vs 5.9 mmol/L; p = 0.03). | Results b0008 b0008#s2 | challenged | The comparison gives a p-value but no test name, test statistic, degrees of freedom, group sizes, or confidence interval; the analysis cannot be reproduced from |
| C6 | Sleep duration was significantly associated with fasting glucose in the fully adjusted model (p = 0.11). | Results b0008 b0008#s5 | challenged | The Results label the association 'significant' but report p = 0.11, which exceeds the 0.05 threshold; the wording contradicts the reported p-value. |
| C7 | The strengths of this study include a large sample and objective measures of sleep. | Discussion b0010 b0010#s4 | challenged | Methods state that sleep duration was self-reported with a questionnaire, while the Discussion lists objective measures of sleep as a strength. |
| C8 | We did not examine incident diabetes, which is a limitation. | Discussion b0010 b0010#s5 | norm | Limitations are mentioned only in one sentence in the Discussion; the manuscript has no Limitations heading, no data availability statement, and no conflict-of- |

## 6. 待复核项（needs_review / unverifiable）

- 无

## 7. 未检查项、限制与缺失材料

- 无额外限制记录；仍建议按第 7 节逐项人工复核。

## 8. 方法与可复核记录

- 工作流：discover_input → extract_paper（分块锚点 [bNNNN]）→ scan_signals（候选线索，仅供核对）→ 全文逐段审查（主张/证据/推理链/跨章节/统计/引用/规范）→ validate_findings（逐字引文与定位门禁）→ assemble_outputs。
- 引文可复核：每条 `quote` 均经 `validate_findings.py` 在规范化全文里逐字匹配；`locator.block_id` 指向 `paper.txt` 的块。
- 定位粒度：章节 + 页码 + 段块 ID + 句序号 + 句柄。评审可按 `locator` 回到原文核对。
- 每条发现保留「类型（错误/证据不足/规范/建议/待复核）」与「严重度依据（是否影响主结论、是否可修正、是否影响可复现性）」。
- 校验结果：8 条，错误 0，警告 2。
- 原始输入与脚本输出保存在 `/app/work`（paper.txt、paper.json、sentences.json、signals.json、candidates.json、findings.validated.json、validation_report.json、claims.json、checklist.json）。

