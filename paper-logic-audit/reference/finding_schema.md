# 数据文件 schema（work/ 与 output/）

所有中间产物都在 `/app/work`，最终交付在 `/app/output`。JSON 一律 UTF-8。

## 1. `work/findings.json`（Agent 撰写，入口）

```json
{
  "findings": [
    {
      "id": "F1",
      "category": "argument",
      "type": "error",
      "severity": "critical",
      "title": "Causal conclusion from a cross-sectional survey",
      "quote": "Our findings demonstrate that short sleep causes impaired glucose tolerance.",
      "locator": {
        "block_id": "b0010",
        "section": "Discussion",
        "page": 4,
        "sentence_index": 1,
        "sentence_id": "b0010#s1"
      },
      "why": "Methods describe a cross-sectional survey with no randomisation or intervention, so the causal verb is not supported.",
      "evidence": {"kind": "design", "detail": "Methods: cross-sectional survey of 412 adults; not randomised."},
      "severity_basis": {
        "affects_main_conclusion": true,
        "fixable_without_new_experiment": true,
        "affects_reproducibility": false,
        "text": "The main causal conclusion is not supported by the design."
      },
      "suggestion": "Replace 'causes' with 'is associated with' and state in the Discussion that the cross-sectional design cannot establish causality.",
      "confidence": "high",
      "status": "open"
    }
  ]
}
```

字段约束：

| 字段 | 必须 | 取值/说明 |
|---|---|---|
| `id` | 是 | 唯一，`F1`、`F2`… |
| `category` | 是 | `fact` / `citation` / `method` / `statistics` / `argument` / `norms` / `consistency` |
| `type` | 是 | `error` / `insufficient_evidence` / `norm` / `suggestion` / `unverifiable` |
| `severity` | 是 | `critical` / `major` / `minor` |
| `title` | 是 | 一行摘要，说明问题而不是"审查发现" |
| `quote` | 是 | **逐字**原文摘录（可用 `...` 连接同一段的两个片段）；不要改写/翻译/省略关键词 |
| `locator` | 是 | `block_id` 必填（`paper.txt` 的 `[bNNNN]`）；`section` / `page` 由脚本校对；`sentence_index` / `sentence_id` 便于回到原句 |
| `why` | 是 | 判断依据：数据/设计/缺失了什么，为什么该主张不成立或证据不足 |
| `evidence` | 建议 | `{kind: text|missing|design|external|reference, detail: "..."}` |
| `severity_basis` | 建议 | 三个布尔 + `text`，解释严重度 |
| `suggestion` | 是 | 可执行：改哪句、怎么改、补什么证据/报告、如何降低强度；禁止"加强逻辑"式空话 |
| `confidence` | 是 | `high` / `medium` / `low` |
| `status` | 是 | `open`（已确认） / `needs_review`（待复核） |

`validate_findings.py` 会对每条：逐字核对 `quote`、检查 `block_id` 存在、枚举合法、建议可执行、
去重、严重度分布与覆盖。**必须先通过再跑 finalize**。

## 2. `work/claims.json`（主张—证据矩阵）

```json
{
  "claims": [
    {
      "claim_id": "C1",
      "claim": "Short sleep causes impaired glucose tolerance.",
      "locator": {"section": "Abstract", "block_id": "b0002", "sentence_id": "b0002#s4"},
      "claim_type": "author_claim",
      "strength": "causal",
      "evidence": "No experimental manipulation; cross-sectional survey.",
      "support": "challenged",
      "linked_findings": ["F1"]
    }
  ]
}
```
`claim_type` ∈ {`author_claim`,`cited_claim`,`hypothesis`}；`strength` ∈ {`causal`,`associative`,`descriptive`}；
`support` ∈ {`supported`,`partially_supported`,`challenged`,`not_assessable`}。5–15 条核心主张即可。

## 3. `work/checklist.json`（覆盖记录）

```json
{
  "checks": [
    {"category": "fact", "status": "checked_no_issue", "method": "全文比对摘要/结果数字", "note": ""},
    {"category": "statistics", "status": "issues_found", "method": "逐句核对 p 值与检验信息", "note": "F5, F6"}
  ]
}
```
`category` 必须是 7 个之一（六类 + `consistency`）；`status` ∈ {`checked_no_issue`,`issues_found`}。
缺失的类别在报告中显示 `not_recorded`（未检查），不会自动当作"无问题"。

## 4. `work/run_notes.json`（限制、未检查项、截断说明）

```json
{
  "coverage": {"blocks_total": 120, "blocks_read": 120, "full_text": true},
  "limitations": ["参考文献表为扫描图片，未解析", "图表数值未提取，仅依据正文"],
  "unchecked": ["图 3 原始数据不可见，未核对"],
  "truncated": false
}
```
如果因长度/工具限制没有读完全文：`blocks_read < blocks_total`、`full_text=false`，并在
`limitations` 写明；不要把部分审查写成全文审查。

## 5. 最终输出（`/app/output`）

`assemble_outputs.py` 生成：

| 文件 | 内容 |
|---|---|
| `review_report.md` | 人类可读报告：摘要 → 覆盖表 → 问题清单 → 逐条证据/建议 → 主张-证据矩阵 → 待复核 → 未检查/限制 → 方法记录 |
| `findings.json` | `{case_id, generated_at, status, summary, findings[]}` |
| `evidence.json` | 每条 finding 的引文/定位/证据，及待复核、未检查、限制 |
| `checklist.json` | 七类覆盖记录 |
| `claims.json` | 主张—证据矩阵 |
| `audit_log.md` | 运行与校验日志 |
| `result.json` | 机器可读总结果：`case_id` + `output_contract` 全部字段 + `status` + `summary` + `finding_items` + `checks` + `outputs` + 限制/来源 |

`result.json` 中的契约键与输出文件名一一对应（如 `"review_report": "review_report.md"`）；
若 `case.json` 的 `output_contract` 指定了不同文件名，`assemble_outputs.py` 会按契约写文件并在
`result.json` 填对应字段。**不要删除 `result.json` 的 `case_id` 与契约字段。**
