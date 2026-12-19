# `reading_plan.json` 与 `answers.json` 字段

## `reading_plan.json`

```json
{
  "case_id": "SELF-READ-01",
  "task_summary": "一句话说明读了哪些材料、要完成哪些阅读任务（>=10 字）",
  "source_scope": {"files": ["paper_a.pdf", "supplement.xlsx"], "notes": "读了哪些部分/没读哪些"},
  "questions": [
    {"question_id": "Q1", "type": "qa", "text": "任务原文（尽量保留 case.json/task.md 的表述）",
     "source_hint": "task.md#1 或 case.json#questions[0]", "required_evidence": "quote+locator"},
    {"question_id": "Q2", "type": "extraction", "text": "...", "source_hint": "task.md#2"},
    {"question_id": "Q3", "type": "qa", "text": "..."},
    {"question_id": "Q4", "type": "translation", "text": "..."},
    {"question_id": "Q5", "type": "verification", "text": "..."},
    {"question_id": "Q6", "type": "calculation", "text": "..."}
  ],
  "glossary": [{"source_term": "chilling stress", "target_term": "低温胁迫", "note": "术语依据"}],
  "uncertainties": ["可选：计划层面的不确定性"]
}
```

| 字段 | 规则 |
|---|---|
| `case_id` | 必须等于 `input_manifest.json.case_id` |
| `task_summary` | 非空 ≥10 字 |
| `questions[]` | 非空；`question_id` 唯一；`type` ∈ `qa, extraction, translation, verification, summary, table, calculation`；`text` ≥5 字；建议写 `source_hint` |
| 覆盖 | `questions.json`/`case.json` 的每个问题都要被某个计划问题覆盖（id 相同、文本互相包含或词 Jaccard≥0.5） |
| `glossary[]` | 可选；每项 `source_term` + `target_term` 非空；用于翻译一致性校验 |

## `answers.json`

```json
{
  "case_id": "SELF-READ-01",
  "answers": [
    {
      "question_id": "Q1", "task_type": "qa", "status": "ok", "confidence": "high",
      "question": "（可选）任务原文",
      "answer": "中文/英文答案；抽取题可为对象或对象列表",
      "evidence": [
        {"block_id": "b0003", "file": "paper_a.pdf", "locator": "p.2",
         "quote": "从该块逐字复制的原文", "note": "这处证据支持什么"}
      ],
      "derivation": {"formula": "4.21 - 3.02 = 1.19", "inputs": ["before=4.21", "after=3.02"], "result": "1.19"},
      "caveats": ["边界/不确定性"],
      "limits": "partial 时必填：缺什么、读了什么没读什么"
    },
    {
      "question_id": "Q3", "task_type": "qa", "status": "unanswerable",
      "answer": "未报告：...",
      "why_unanswerable": "找了哪些位置、为何判断材料未报告",
      "searched_scope": {"files": ["paper_a.pdf"], "queries": ["cost", "price", "费用"]},
      "evidence": [{"block_id": "b0005", "quote": "原文明确写 not reported", "file": "paper_a.pdf", "locator": "p.3"}]
    }
  ],
  "uncertainties": ["..."], "limitations": ["..."], "conflicts": ["..."],
  "run_notes": {"partial": false, "reason": ""}
}
```

| 字段 | 规则 |
|---|---|
| `case_id` | 必须等于 manifest |
| `question_id` | 必须存在于计划；每个计划问题恰好一个答案；不得重复 |
| `status` | `ok`（完整回答，≥1 证据）/`partial`（有证据但缺部分，写 `limits` 或 `caveats`）/`unanswerable`（写 `why_unanswerable` + `searched_scope`）/`not_attempted`（写原因）；至少一个 `ok` |
| `evidence[]` | 每项：`block_id`（存在）+ `quote`（≥5 字、逐字来自该块）+ `file` + `locator`（与块一致）；`page` 仅当块定位为 `p.N` 时使用且必须一致 |
| `answer` | ok/partial 必填；抽取/表格题用对象/列表；数字必须有出处（见下） |
| `derivation` | 计算/差值：`formula`、`inputs`（数字来自引文）、`result`；答案里的新数字须出现在 derivation 中 |
| `caveats` / `limits` | 边界、未覆盖部分、冲突 |
| `why_unanswerable` / `searched_scope` | unanswerable 必填；`searched_scope.files` 或 `queries` 非空 |
| `confidence` | `high` / `medium` / `low` 或省略 |

## 证据格式

- `block_id`：`b0003`（来自 `blocks.json` / `materials.txt` 的 `[b0003]`）。
- `quote`：从该块**原样**复制的一段（可跨句），不能改词、改数字、拼接不同块。
- `file` + `locator`：从块中抄（`p.2`、`L10-12`、`para 4`、`row 3`、`stream`）。
- 同一结论可由多个块支持 → 在 `evidence[]` 里逐条列出。
- 页数/段落/行号是读者回查原文的路径；`materials.txt` 每块头部都写了 `(文件 | 定位)`。

## 数值规则（`E_UNGROUNDED_NUMBER`）

答案中每个数字都要能被以下任一来源"覆盖"：
1. 该题 `evidence[].quote` 中出现的数字（含四舍五入到 0/1/2 位、百分数↔小数换算）；
2. 问题文本中的数字（如题目给的阈值、年份）；
3. `derivation` 的 `formula`/`inputs`/`result`（inputs 的数字还要能回到引文）。

导出值（差值、总和、比例）必须写 `derivation`；不要写「约 30%」却不能指出 30% 的来源。

## 翻译规则

- 译文数字必须**逐一**出现在原句/证据引文中（不能 10 °C 译成 11 °C，也不能把 n=12 改成 13）；
- `glossary` 的源术语出现在原句时，译文必须含对应 `target_term`（大小写不敏感）；
- 保留单位、条件、否定、结论强度（significant/not significant、may 等）；必要时 `caveats` 说明；
- 答案文本不要混入解释性长段（解释放 `caveats`）；逐字原句放 `evidence.quote`。
