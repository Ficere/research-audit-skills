# 设计文件 Schema（items / reference_answers / anchors / submissions / ratings / adjudication）

> 入口 `SKILL.md`。所有字段在 `check_design.py` / `compare_ratings.py` 中强制校验。

## 1. `work/items.json`

```json
{"items": [{
  "item_id": "W1",
  "title": "短标题（可选）",
  "type": "edit | summarize | critique | draft | extract | ...",
  "difficulty": "basic | intermediate | advanced",
  "prompt": "≥60 字符；自包含：输入材料定位、任务、体裁/受众/格式、字数、引用要求、必需要点提示",
  "input_refs": ["SRC:source/paper.txt#S0001"],
  "must_include": [
    {"point": "可观察的必需要点（≥8 字符）", "evidence": [{"locator": "SRC:...#S0001", "quote": "逐字来源句子（≥8 字符）"}]}
  ],
  "acceptable_variants": ["合法写法变体（≥10 字符）"],
  "forbidden_errors": ["不可接受的实质错误（≥6 字符）"],
  "completion_rule": "两名评分员不商量也能判的通过条件（≥20 字符，可观察）",
  "source_fidelity": "数字/条件/术语/引用不可凭空改变；来源冲突保持未解决"
}]}
```

校验：`item_id` 唯一；`must_include` ≥2 条且每条至少一条逐字证据；`input_refs` 非空且
locator 存在；`acceptable_variants`/`forbidden_errors` 各 ≥1；`prompt`≥60、
`completion_rule`≥20、`source_fidelity` 非空；若 `provided_items` 存在，最终题目必须包含
全部 provided `item_id`；若 `config.item_count` 存在，题数 ≥ 该值；无 item_count 且无
provided 时至少 2 题。

**题面质量**（评分要点，不全是硬校验）：
- 输入材料要能定位（`SRC:` 块 / 小节），不能只写“根据论文”；
- 指令要带体裁、受众、格式、字数/引用要求、必需要点与“完成判定”；
- 可接受变体与不可接受错误要具体，避免只认一篇范文；
- 难度/题型分层（改写、摘要、方法-局限、评述、抽取等），写清题型与难度。

## 2. `work/reference_answers.json`

```json
{"answers": [{
  "answer_id": "A-W1-P", "item_id": "W1", "kind": "primary | acceptable_variant",
  "text": "≥100 字符的完整答案",
  "covers_must_include": ["与 item.must_include[].point 完全一致的全部要点"],
  "citations": [{"locator": "SRC:...#S0001", "quote": "逐字来源句子"}],
  "variation_notes": ["什么差异属于风格/合法变体（≥8 字符）"],
  "substantive_errors": [{"error": "不可接受错误（≥6 字符）", "why": "为什么是实质错误（≥8 字符）"}],
  "rationale": "为什么这份答案可接受"
}]}
```

校验：每题 ≥1 份 `primary`；`answer_id` 唯一；`item_id` 存在；`covers_must_include` 集合
必须等于该题 `must_include` 全部 point；`citations` 非空且逐字命中；`variation_notes` 与
`substantive_errors` 各 ≥1；答案文本 ≥100 字符；**数字守卫**：答案文本中的数字（去掉
列表序号与 Section/Figure/Table/Fig/Eq/§/Step 后的编号）必须出现在材料全部块文本中，否则
校验失败——不得编造数字/年份/条件。

## 3. `work/anchors.json`

```json
{
  "version": "anchors-v1",
  "score_scale": {"min": 0, "max": 3},
  "disagreement_policy": "≥30 字符：|A−B|≥2 档必须逐条裁定（final_level+rationale+引文+cause）；正好 1 档按平均四舍五入；相同直接采用",
  "revision_policy": "≥30 字符：锚点缺陷通过下一版锚点修订（anchor_revision），不回溯改本次分数",
  "dimensions": [{
    "dimension": "source_fidelity", "weight": 1.0,
    "definition": "≥20 字符",
    "levels": [
      {"level": 0, "label": "缺失/错误", "observable": "≥25 字符且写成可观察文本现象", "example": "≥10 字符"},
      {"level": 1, "label": "主要缺口", "observable": "…", "example": "…"},
      {"level": 2, "label": "轻微问题", "observable": "…", "example": "…"},
      {"level": 3, "label": "完全满足", "observable": "…", "example": "…"}
    ]
  }]
}
```

校验：`version` 必填；`score_scale` 与 `config` 一致；维度集合与 `config.dimensions` 完全
一致；每维度定义 ≥20 字符、每档 `observable` ≥25 字符且含可观察线索（如 the answer /
contains / states / section / citation / number / text / 段落 / 引用 / 数字…）、`example`
≥10 字符；每档覆盖 `min..max` 不漏档；权重正数；两个政策满足长度与关键词要求。

**可观察**的含义：评分员能在提交文本里直接看到/核对的现象，例如“答案包含 82%/64% 两个
数值且与来源一致”“缺少必需要点 X”“引用了材料中不存在的文献”“原文段落被改写”。禁止
“写得好/准确/完整度较高”这类不可观察判断。

## 4. `work/submissions.json`

```json
{"submissions": [{
  "submission_id": "S1", "item_id": "W1", "source": "provided | calibration",
  "model_or_author": "model-alpha", "text": "≥40 字符的提交全文"
}]}
```

校验：`submission_id` 唯一；`item_id` 属于已写题目；文本 ≥40 字符；`source` ∈
`provided|calibration`；输入提供的提交必须全部出现、文本归一化后完全一致、保持
`source=provided`；无官方提交时每道题 ≥2 份且至少一份 `source=calibration`。

## 5. `work/rater_a.json` / `work/rater_b.json`

```json
{
  "rater": "A",
  "pass_order": "first",
  "blind_to_other": true,
  "independence_note": "说明本次盲评只看了题面/锚点/提交文本；B 不参考 A 的分数",
  "ratings": [
    {"submission_id": "S1", "item_id": "W1", "dimension": "source_fidelity", "level": 3,
     "evidence": [{"locator": "SUB:S1", "quote": "提交中的逐字句子"}],
     "failure_type": "none", "note": ""}
  ]
}
```

校验：`blind_to_other` 必须为 true；`ratings` 必须恰好覆盖每个提交 × 其所属题 × 全部
`config.dimensions`；`level` 为 `min..max` 整数；每条评分至少一条 `evidence`，`quote`
逐字出现在该提交中（`locator` 为 `SUB:<sid>` 或 `SUB:<sid>#P###`，P### 是段落块号）；
`failure_type` ∈ `none|prompt_ambiguity|reference_gap|anchor_ambiguity|execution_error|
rater_error|other`；`level < max` 必须非 `none`，`level == max` 必须 `none`；非
`execution_error` 的失败类型必须有 `note`（≥8 字符）。

## 6. `work/adjudication.json`

```json
{"pairs": [{
  "submission_id": "S1", "item_id": "W1", "dimension": "source_fidelity",
  "rater_a": 3, "rater_b": 1,
  "resolution": {
    "final_level": 2,
    "rationale": "≥25 字符：依据提交原文与锚点该档现象说明为什么落在此档",
    "evidence": [{"locator": "SUB:S1", "quote": "提交逐字引文"}]
  },
  "cause": "anchor_ambiguity | prompt_ambiguity | reference_gap | execution_error | rater_error | other",
  "anchor_revision": {
    "dimension": "source_fidelity", "level": 1,
    "issue": "该档缺陷（≥20 字符）",
    "revised_observable": "下一版锚点用的新可观察现象（≥30 字符）"
  }
}]}
```

校验：每个 pair 必须是 A/B 的分歧（主要或轻微）；不可重复；必须覆盖**全部主要分歧**
（|A−B|≥2）；`final_level` 在刻度内；`rationale`≥25 字符；`evidence` 非空且逐字命中提交；
`cause` 合法；`cause=anchor_ambiguity` 时必须提供 `anchor_revision`（`dimension` 存在、
`level` 在刻度内、`issue`≥20、`revised_observable`≥30）。`anchor_revision` 只进入下一版
锚点（`anchors-v2-proposed`），不修改本次 `anchors.json` 与本次分数。

## 7. 最终档位与得分规则

- 已裁定的 pair：`final_level` = `resolution.final_level`；
- 未裁定且 |A−B|≤1：相同取该值，正好 1 档按 `(A+B+1)//2`（平均四舍五入、半入）；
- 未裁定且 |A−B|≥2：不允许进入 `final_ratings.json`（`compare_ratings.py` 退出 2）。
- 逐题提交得分：`score_percent = Σ_d weight_d·(level_d − min) / (Σ_d weight_d·(max − min)) × 100`
  （保留 2 位；题均分、提交总体均分同理）；`scores.json` 同时给出每维度平均档位。
- 确定性：相同输入重跑 `score.py` 必须得到相同的 `determinism_digest`。
