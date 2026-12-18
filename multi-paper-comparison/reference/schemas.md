# 分析文件 schema 与校验规则

所有文件写在 `/app/work/`。

## 1. extractions.json

推荐形状（也支持 `extractions[]` 平铺与 `{documents: {D1: {field: cell}}}`）：

```json
{
  "documents": [
    {
      "source_document_id": "D1",
      "fields": {
        "task":    {"status": "reported", "value": "degrade rhodamine B", "unit": null,
                    "paragraph_id": "p002", "quote": "We study the degradation of rhodamine B using TiO2"},
        "value":   {"status": "reported", "value": 92.0, "unit": "percent",
                    "paragraph_id": "p004", "quote": "the removal efficiency was 92.0 percent"},
        "budget":  {"status": "reported", "value": "500 USD", "unit": null,
                    "paragraph_id": "p003", "quote": "The total material budget was 500 USD."},
        "limitation": {"status": "reported", "value": "no dark adsorption control was reported",
                       "unit": null, "paragraph_id": "p006", "quote": "No dark adsorption control was reported."}
      }
    },
    {
      "source_document_id": "D4",
      "fields": {
        "budget": {"status": "not_reported", "value": null, "unit": null,
                   "note": "full text searched; report only states the budget was not stated"}
      }
    }
  ]
}
```

cell 字段：

| 字段 | reported | not_reported | unclear | not_applicable |
|---|---|---|---|---|
| `value` | 必填，非空（数值用数字） | 必须为 `null`（**不能是 0**） | 可省 | 可省 |
| `unit` | 数值字段的建议单位 | — | — | — |
| `paragraph_id` | 必填，存在 | 可选（给出检索到的相关段） | 必填，存在 | 可省 |
| `quote` | 必填，逐字 | 可选（如给出须逐字） | 必填，逐字 | — |
| `note` | 可选 | 必填（在哪里找过/为何没有） | 建议写歧义点 | 必填（原因） |

规则：

- 每个 `(source_document_id, field)` 必须出现；缺 → `matrix.json` 报 `missing cell`，校验失败。
- 字段名与 workorder `fields[].name` 完全一致；文档 id 与 `corpus.json` 完全一致。
- `quote` 逐字：允许连续片段；用 `...`/`…` 连接的多段，每段都必须在同一段原文中按顺序出现。
- 占位符（TODO/TBD/待补充/XXX/…）出现在任何文字字段 → 报错。
- 不支持的状态（如 `unknown`/`present`）→ 报错。

## 2. answers.json（workorder 有 targets/questions 时必写）

```json
{
  "answers": [
    {
      "id": "Q1",
      "kind": "synthesis",
      "cross_document": true,
      "question": "Which papers are comparable and what is the pooled value?",
      "answer": "D1 and D2 are comparable on all gates and pool to mean 93.5 percent; D3/D4 are not pooled because ...",
      "evidence": [
        {"source_document_id": "D1", "paragraph_id": "p004", "quote": "92.0 percent at 25 degrees C"},
        {"source_document_id": "D2", "paragraph_id": "p004", "quote": "95.0 percent after 30 min"}
      ],
      "note": ""
    }
  ]
}
```

- `answer` 非空、≥8 字、无占位符；`evidence` 必须是非空列表。
- 每条证据：`{source_document_id, paragraph_id, quote?}` 或字符串 `"D1#p004"`；
  `source_document_id`+`paragraph_id` 必须存在于 `corpus.json`；带 `quote` 须逐字可查。
- `cross_document: true` 的答案，其证据必须覆盖 ≥2 篇不同文档。
- 答案里的统计数字应与 `synthesis.json` 的可比组统计一致（校验器不强制匹配文字，但报告与
  answers 会被人工/模型评审对照，别写没有依据的数）。

## 3. overview.json

```json
{
  "status": "ok",
  "summary": "2–4 句：比较范围、可比组与整合结果、哪些不合并、主要不确定性",
  "limitations": ["workorder 列出的 D5 未提供文件", "只覆盖了 8 个字段中的 ..."]
}
```

- `status`: `ok`｜`partial`｜`insufficient_evidence`。写 `ok` 时校验器要求 ≥2 篇有 reported 单元格、
  没有缺失单元格、无校验错误；否则自动降为 `partial`。
- `limitations` 必须是字符串列表；缺失文档、解析失败、无法判定的冲突都写在这里。

## 4. 脚本生成的输出（不要手改）

| 文件 | 生成者 | 内容 |
|---|---|---|
| `matrix.json` / `matrix.csv` | `build_matrix.py` | 每格 `{source_document_id, field, value, unit, status, paragraph_id, quote, note, anchor}`；`errors[]`；`counts`；`reported_documents` |
| `comparability.json` | `check_comparability.py` | `dimensions`、`documents[].gates`、`pairs[]`（comparable / noncomparable / not_comparable_unreported + 差异/未报告维度）、`comparable_groups`、`unreported_groups`、`noncomparable_singletons`、`counts` |
| `synthesis.json` | `check_comparability.py` | `groups[]`（`group_id`、`signature`、`documents`、`numeric_fields`（仅可比组内 pooled 统计）、`text_fields_side_by_side`）、`excluded[]`、`pairwise_noncomparable`、`pooled_documents` |
| `evidence_cards.json` | `assemble_outputs.py` | 每篇文档的 `(field, paragraph_id, quote)` 卡片 + answers |
| `report.md` / `answers.md` | `assemble_outputs.py` | 人读报告与问答（含证据锚点） |
| `result.json` | `assemble_outputs.py` | `case_id` + 契约字段 + 计数/摘要/校验 |

`comparability.json`/`synthesis.json` 由矩阵确定性重算；校验器会把它们与重算结果逐项比较，
**手改会被拒绝**（修矩阵后重跑脚本即可）。

## 5. 校验器关键规则

- `build_matrix` 的 `errors` 全部进入校验错误。
- 每个 reported 单元格重新做段落存在性与引文逐字校验；unclear 同；not_reported 必须有 note 且
  不能 value=0；not_applicable 必须有 note。
- 至少 2 篇文档有 reported 单元格，否则 `single-paper summary` 错误。
- 两两/分组判定与 `comparability.json` 一致；任一 `pools noncomparable/unreported document`
  或 `pooled_documents` 越界 → 错误。
- answers 证据必须可解析；`cross_document` 需覆盖 ≥2 篇；`targets` 存在但无 answers 时给 warning。
- overview `status=ok` 但 <2 篇 reported 或有缺失单元格 → 错误。
