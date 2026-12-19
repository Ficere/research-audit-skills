# 学术汇报报告：组织页面，也保留证据映射

- case_id: `SYN-PPT-001`
- 主题：Spaced Retrieval Practice in Undergraduate Biology
- 受众：Undergraduate biology course coordinators and teaching fellows ｜ 时长目标：8 分钟 ｜ 页数：5
- 模式：adapt ｜ 状态：**partial** ｜ 渲染：unavailable（structural_html）
- 生成时间：2026-12-19T01:27:49Z

## 1. 页面主线

| 页 | 角色 | 版式 | 标题 | 要点数 | 证据数 | 讲稿字数 | 预计分钟 |
|---:|---|---|---|---:|---:|---:|---:|
| 1 | title | Title Slide | Spaced Retrieval Practice in Undergraduate Biology | 0 | 0 | 564 | 0.67 |
| 2 | content | Title and Content | Research question and design | 3 | 2 | 1073 | 1.26 |
| 3 | content | Two Content | Intervention and outcomes | 6 | 2 | 1039 | 1.32 |
| 4 | limitations | Title and Content | Limitations and uncertainty | 3 | 1 | 1022 | 1.24 |
| 5 | closing | Title and Content | Takeaways for course design | 3 | 1 | 871 | 1.09 |

- 讲稿预计总时长：None 分钟（目标 8 分钟）

## 2. 页级证据映射（每页内容 → 材料定位 + 逐字引文）

| 页 | 标题 | 来源·定位 | 引文（verbatim） | 匹配 | 支撑的页面主张 |
|---:|---|---|---|---|---|
| 2 | Research question and design | S1 p.1 | Spaced retrieval practice improved 30-day retention by 18 percentage points compared with massed practice. | exact | The study reports an 18 percentage-point 30-day retention advantage for spaced retrieval. |
| 2 | Research question and design | S1 p.1 | The study included 214 students across three sections. | exact | The sample is 214 students in three sections. |
| 3 | Intervention and outcomes | S1 p.1 | Students in the spaced condition completed three short retrieval quizzes per week for six weeks. | exact | The intervention was three short quizzes per week for six weeks. |
| 3 | Intervention and outcomes | S1 p.1 | Massed study sessions were matched for total time on task. | exact | Spaced and massed conditions were matched on total time. |
| 4 | Limitations and uncertainty | S1 p.1 | The study followed students for 30 days only and did not measure performance beyond the end of the semester. | exact | The study did not measure retention beyond 30 days. |
| 5 | Takeaways for course design | S1 p.1 | Spaced retrieval practice improved 30-day retention by 18 percentage points compared with massed practice. | exact | The takeaway repeats the reported 30-day advantage. |

## 3. 不确定性与适用边界

- L1: Evidence comes from a single quasi-experimental study in one undergraduate biology course.
- L2: Retention was measured only at 30 days; no long-term or transfer outcomes were reported.
- L3: Students were not randomly assigned, so the 18-point difference may partly reflect self-selection.

| 页 | 不确定性/边界说明 |
|---:|---|
| 2 | Single course, quasi-experimental design; no randomized assignment. |
| 3 | Dose and schedule are specific to this course; effects beyond 30 days are untested. |
| 4 | No evidence beyond 30 days or in other STEM disciplines. |
| 5 | Causal claims require a randomized design; no claim beyond 30 days. |

## 4. 模板、可编辑性与改动记录

- 模板：`template.pptx` ｜ 页面尺寸：[10.0, 7.5] in
- 起始 deck：`starting_deck.pptx`
- 使用的版式：Title Slide ×1；Title and Content ×3；Two Content ×1
- 模板版式（可用）：Title Slide、Title and Content、Section Header、Two Content、Comparison、Title Only、Blank、Content with Caption、Picture with Caption、Title and Vertical Text、Vertical Title and Text
- 改动：复用 3 页；新建 2 页；重建 0 页；删除起始页 0 页；移除非空占位 0 个
- 每页均有讲稿备注（见 `notes.md`）与来源/不确定脚注（`SourceFooter` 文本框）。

## 5. 导出渲染与预览

- 状态：**unavailable** ｜ 模式：structural_html ｜ 渲染器：—
- PDF：`—` ｜ 页数：None ｜ PNG 数：0
- 结构预览：`/Users/dp/Coding/Arena/batch/harbor_sweep/ppt-9508e25f/work/selfcheck_ppt/output/preview/deck_preview.html`（非真实渲染，仅供文本检查）
- 说明：no LibreOffice/soffice renderer found; structural HTML preview written from deck_plan.json; install LibreOffice for real PDF/PNG previews

## 6. 来源清单

| 来源 | 类型 | 标题 | sha256(12) | 块数 | 引用页 |
|---|---|---|---|---:|---|
| S1 | pdf | paper | 519902167140 | 4 | 2, 3, 4, 5 |

## 7. 复跑命令

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/read_case.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/extract_sources.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/inspect_template.py" --work "$W"
# 写 $W/deck_plan.json（页级标题/要点/讲稿/证据/不确定性/版式）
python3 "$SKILL/scripts/validate_deck.py" --work "$W"
python3 "$SKILL/scripts/build_deck.py" --work "$W" --output "$O"
python3 "$SKILL/scripts/render_preview.py" --work "$W" --output "$O"
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

## 8. 限制与诚实说明

- 幻灯片内容来自 `/input` 提供的材料与 `deck_plan.json`；不生成材料中没有的数据/引用。
- 没有真实渲染器时仅生成结构预览（HTML），状态为 partial，并在 `result.json` 的 `uncertainty.preview` 中注明。
- 模板版式名称若与 plan 的 layout 不同，`build_deck.py` 按名称模糊匹配并在 `build_state.json` 记录实际使用的版式。
- 技能版本 1.0.0；生成于 2026-12-19T01:27:49Z。
