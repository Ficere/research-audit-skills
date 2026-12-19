# `deck_plan.json` 字段与校验规则（P01–P11）

`deck_plan.json` 是 Agent 读完案例与材料后写在工作目录的唯一内容事实源；`build_deck.py`、
`render_preview.py`、`assemble_outputs.py` 都从它生成成品与报告。

```jsonc
{
  "case_id": "与 case.json 一致",
  "mode": "new | adapt",                  // adapt = 以起始 deck 为底；new = 以模板新建
  "title": "汇报标题",
  "subtitle": "副标题（可选）",
  "audience": "受众",
  "duration_min": 8,
  "slide_count": 5,
  "sources_not_used": [{"source_id": "S2", "reason": "仅元数据、无正文可核对"}],
  "limitations": ["整体限制/不确定性（至少 1 条）"],
  "slides": [{
    "slide_no": 1,
    "role": "title | agenda | section | content | limitations | closing | references | question",
    "layout": "模板中的真实版式名（inspect_template.py 输出）",
    "title": "页标题（最好是断言或问题）",
    "subtitle": "仅标题页",
    "bullets": ["要点"],                  // 单栏内容页
    "left_bullets": ["左栏"],             // 双栏（Two Content）
    "right_bullets": ["右栏"],
    "notes": "讲稿（必填，可直接照讲）",
    "evidence": [{
      "source_id": "S1", "locator": {"type": "page", "value": 2},
      "quote": "逐字原文", "supports": "这条证据支撑本页哪句话"
    }],
    "uncertainty": "本页内容的边界/不确定性（内容页必填）",
    "key_numbers": ["18", "30"]            // 必须出现在本页引文中
  }]
}
```

## 各角色页面建议

| role | 版式 | 要点/证据 | 说明 |
|---|---|---|---|
| `title` | `Title Slide` | 无证据；subtitle 写数据/年份 | 标题页 |
| `agenda`/`section` | `Section Header`/`Title and Content` | 1 条证据 | 可选 |
| `content` | `Title and Content` / `Two Content` | 2–4 条要点；≥1 条证据；uncertainty | 每页一个主张；双栏用于对比/干预-结果 |
| `limitations` | `Title and Content` | 2–4 条；≥1 条证据；uncertainty | 必须有；对应 `plan.limitations` |
| `closing` | `Title and Content`/`Title Only` | ≤3 条；可选证据；uncertainty | 结论/下一步/致谢 |

## 设计规范

- 标题写成读者能读懂的结论或问题（「30 天保留率提高 18 个百分点」优于「结果」）；一页一个主张。
- 要点短（每条 ≤ 约 25 字/20 词），一页 3–5 条；数字只放最关键的 1–2 个。
- 讲稿 = 页面要点的口语展开：解释设计、限制、为什么重要；每页 80–150 词（按总时长缩放）。
- 受众/时长/页数为硬约束：`slide_count` 必须等于 case 要求；预计时长落在
  `[0.5×duration, 1.05×duration]`。
- 每页内容源自材料：证据 `quote` 逐字、`locator` 精确；`supports` 写清支撑页面的哪句话。

## 校验规则

| 代码 | 规则 |
|---|---|
| P01 | `deck_plan.json` 存在；含 title/slides/limitations；case_id 一致；mode∈new/adapt；slide_no 唯一；role 合法；每页 title 非空、notes≥5 字；有 title 页和 content 页；limitations 非空 |
| P02 | 有 case.slide_count 时页数必须相等；plan.slide_count 若给出须等于实际页数 |
| P03 | 讲稿预计时长 = Σ(中文字数/220 + 英文词数/130)；不得超过 `duration_min×1.05` 且不得低于 `0.5×`；plan.duration_min 与 case 一致 |
| P04 | 内容/议程/限制页必须有点；每页要点 ≤8 条（>6 warning）；每条 ≤300 字；无空要点 |
| P05 | 每个内容类页 ≥1 条 evidence：source 在材料里、locator（page/block）解析到块、quote 在其中逐字命中；`supports` 非空；report 文件需 `paraphrase` 或 `supports` |
| P06 | 每页 `key_numbers` 每个数字出现在本页关联引文中 |
| P07 | plan.limitations 非空；存在 limitations 页（role=limitations 或标题含 limitation/uncertainty/边界/局限/不确定/限制）；每个内容类页 `uncertainty` 非空（≥4 字） |
| P08 | 每个材料来源要么被证据引用，要么在 `sources_not_used` 写≥5 字原因 |
| P09 | plan 的 layout（非 `starting:`）能匹配模板真实版式（精确/包含/词集相似度≥0.5）；new 模式下每页必须有 layout |
| P10 | 成品 deck 存在且是有效 pptx；可打开时页数=plan、版式属于 master、标题出现在页文本中、每页 notes 与 plan 前 60 字一致且非空、含证据/uncertainty 的页有 `SourceFooter` |
| P11 | `render_manifest.json` 存在；rendered 时 PDF 存在、pages=页数、PNG 数=页数（如有）；unavailable/partial 时结构预览 HTML 存在（warning）；否则 error |

## 输出

成品 PPTX（契约提示文件名或 `presentation.pptx`）；`slide_evidence_map.json/.csv`（每页证据、
locator、quote、quote_match、supports、uncertainty、讲稿长度、预计分钟）；`source_map.json`
（来源 sha/块数/被引页/引文）；`template_report.json`（master/版式/占位符/使用版式/改动）；
`render_manifest.json`（渲染器/PDF/PNG/页数/状态/结构预览）；`notes.md`（逐页讲稿+来源）；
`deck_plan.json`、`change_log.json`、`presentation_report.md`、`validation_report.json`、
`run_notes.json`、`result.json`。
