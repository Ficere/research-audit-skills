# `audit.json` schema（Agent 写完 → `validate_audit.py` → `build_audit.py`）

顶层：

| 键 | 必填 | 说明 |
|---|---|---|
| `case_id` | 是 | 原样保留 `case.json.case_id` |
| `status` | 否 | 只能把状态调低不能调高：`answered` / `partial` / `insufficient_evidence` / `input_error`（按契约枚举） |
| `review_targets` | 是 | 被审查对象列表：`{source_id, title, role, version, doi?, url?, identifier?, notes?}`；至少一个 `role=under_review` |
| `review_scope` | 是 | `{method?, sections:[{section,checked,note}], limits:[...]}`；至少 2 个 section，其中至少一个 method/results/discussion/abstract，`limits` 非空 |
| `category_coverage` | 是 | 六个类别全部给出 `{status: covered|no_issue_found|not_applicable, note}` |
| `findings` | 是 | 至少 3 条（覆盖要求见 `facets.md`） |
| `uncertainties` | 是 | 字符串列表（可为空，但建议列） |
| `contract_fields` | 否 | `output_contract` 中本 Skill 标准映射之外的字段，键→值 |

`findings[]` 字段：

| 字段 | 必填 | 说明 |
|---|---|---|
| `finding_id` | 是 | 唯一，如 `F01` |
| `title` | 建议 | 一句话标题 |
| `category` | 是 | 六个键之一 |
| `status` | 是 | `issue` / `no_issue` / `needs_review` |
| `severity` | 是 | `critical` / `major` / `minor` / `info`；非 issue 一律 `none` |
| `verdict` | 是 | 见 `verdict_severity.md`，必须与 status 匹配 |
| `confidence` | 是 | `high` / `medium` / `low` |
| `claim` | 是 | 被核验的主张/检查项（≥8 字符，尽量摘原文句） |
| `claim_location` | 是* | `{source_id, page, block_id, quote}` 或 `{locator, quote}`；`needs_review` 且无定位时可为空 |
| `evidence` | 是 | 对象列表；`issue` 至少一条本地证据。每项 `{source_id,page,block_id,quote,note}` 或 `{locator,quote,note}`，或 `{external_source:{...}}` |
| `why` | 是 | 判定依据（≥20 字符），写清「哪句话/数字/逻辑支持这个判定」 |
| `suggestion` | 是（issue/needs_review） | 可执行的修改：改哪句、补什么证据、怎么改设计/统计/声明 |
| `cited_work` | citation_support 必填 | 被引工作（作者+年份+标题/DOI/编号） |
| `support_gap` | citation_support 的 issue 必填 | 被引工作总结支持什么、不支持什么 |
| `quantities` | statistical_reporting 的 issue 必填 | `[{label, reported, elsewhere|recomputed, note}]` |
| `reviewer_note` | 否 | 复核备注/冲突处理 |

`status` 与 `verdict` 对应：`issue → partially_supported|not_supported|contradicted`；
`no_issue → supported|no_defect_found`；`needs_review → unverifiable`。

## 最小骨架

```json
{
  "case_id": "C01",
  "review_targets": [{"source_id": "S2", "title": "…", "role": "under_review"}],
  "review_scope": {
    "sections": [{"section": "methods", "checked": true, "note": "…"},
                 {"section": "results", "checked": true, "note": "…"}],
    "limits": ["未提供表格/原始数据"]
  },
  "category_coverage": {
    "factual_verification": {"status": "covered", "note": "…"},
    "citation_support": {"status": "covered", "note": "…"},
    "method_design": {"status": "covered", "note": "…"},
    "statistical_reporting": {"status": "covered", "note": "…"},
    "argument_chain": {"status": "covered", "note": "…"},
    "academic_norms": {"status": "no_issue_found", "note": "已核对声明，未发现问题"}
  },
  "findings": [ /* 见 templates/audit.template.json */ ],
  "uncertainties": ["…"],
  "contract_fields": {}
}
```

## result.json 映射

`build_audit.py` 生成 `result.json`，始终含：

- `case_id`、`status`（按 `output_contract.status` 枚举映射）
- `result`：`{review_targets, summary, findings, report:"audit_report.md"}`
- `claims`：逐条 claim（claim_id/category/claim/location/quote/verdict/status/severity/support_basis/suggestion）
- `uncertainties`
- `findings`、`artifacts`
- 契约里的其它字段：标准映射（`issues/audit_items/items`→findings，`evidence/sources`→evidence，
  `report`→`audit_report.md`），否则取 `contract_fields[key]`。
