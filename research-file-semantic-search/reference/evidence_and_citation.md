# 证据与引用规范（evidence_and_citation）

## 1. 一条证据必须包含什么

| 字段 | 要求 |
|---|---|
| `block_id` | `D003:b0005`——文档 + 块号，唯一定位到段落/行 |
| `path` + `sha256` | 文件相对输入目录的路径 + 文件哈希（16 位以上可核对） |
| `version` + `role` + `canonical_doc_id` | 命中的版本/角色，及其作品的 canonical 文档；旧版本/副本必须 `independent=false` |
| `page` / `printed_page` | PDF 物理页码 / 可识别的印刷页码（非 PDF 为 null） |
| `section` | 标题路径（`A > B > C`）或 `sheet:名称`/`runs[1]`/`(root)`；无标题时 `(root)` |
| `quote` | **逐字**原文片段（≤约 420 字符），不做拼写/标点/数字改写 |
| `quote_start` / `quote_end` | quote 在块文本内的字符区间；`verify_outputs.py` 会复核 |
| `context_before/after` | 可选上下文，帮助人工复核，不替代 quote |
| `first_sentence` | 块首句（≤220 字符），用于快速浏览 |

## 2. 引文必须可复核

- `verify_outputs.py` 用规范化比较（NFKC、弯引号、短横线、空白折叠）确认 quote 逐字存在于块文本；**不允许省略号拼接**（原文自带省略号除外）。
- 数字、单位、百分比、年份、版本号必须原样保留（`7.5` 不能写 `7.50` 或 `~7.5`，除非原文如此）。
- 表格/CSV 证据以 `表头: 值 | 表头: 值` 的块文本给出，quote 必须与之逐字一致；同时保留所在 sheet/row。
- 扫描件经 OCR/sidecar 的证据：`provenance.extraction_route` 为 `sidecar-*`，块文本来自 OCR 文本；报告中标注为 OCR 来源与可能的字符误差；坐标/版面未提供时不编造。

## 3. 答案（answer_plan）写法

```json
{
  "answers": [{
    "id": "Q1", "status": "answered",
    "answer": "中文/英文综合结论（只写被引证据支持的内容）",
    "claims": [
      {"text": "Tris base 10 mM and NaCl 150 mM were dissolved in deionized water.", "hit_ids": ["Q1-H2"]},
      {"text": "The pH was adjusted to 7.5 with HCl and stored at 4 C.", "hit_ids": ["Q1-H1"]}
    ],
    "notes": "限制/跨版本说明"
  }]
}
```

- 每条 claim 必须 `hit_ids` 非空且属于该问题的 hits（`E6_claim_bad_hit`）。
- claim 中的数字/单位必须出现在被引 quote 或问题/过滤条件中（`E6_claim_unsupported_number`）；综合时若引用不同命中，把相关数字的命中都列上。
- claim 与引用原文应有词面重叠（跨语言总结会触发 `E6_claim_low_overlap` 警告）；建议 claim 直接摘一句原文或保留关键术语/数字，综合句放在 `answer`。
- 状态与命中一致：无命中不得 `answered`；有命中不得 `not_found`/`needs_review`。
- 未找到时：写清原因（过滤排除/无可检索文本/检索无命中），不要把 `relaxation_preview` 的候选当答案；用户要放宽时由用户明确决定后在 `query_plan` 改 filters 重跑。
- 可选 `missing_aspects`/`limitations` 写进 notes 或报告。

## 4. 独立证据计数

- `independent_evidence.distinct_works` 是独立来源数（按 `work_id` 去重，只计 `independent=true` 的 canonical 命中）。
- 同一个文档多个段落可以支持不同 claim，但只算一个来源。
- 不同版本/副本/改名文件是同一作品，不能写成「两份独立文件都支持」；如果旧版本内容不同（例如旧配方），可以引用它但必须标 `independent=false`，并写清版本差异。
- `evidence_group` 字段把同作品命中归组；`also_in` 列出被合并的副本/版本。

## 5. 报告中的定位展示

报告每个问题给出：状态/原因 → 硬过滤与审计 → 答案与 claims → 覆盖率与独立来源 → 命中表（#、hit、文件、版本、角色、独立、页/印刷页、章节、sha256）→ 每条命中的 quote 与回链（page/printed_page/section/quote_span/sha256）→ `also_in` → `relaxation_preview`（明确非答案）。用户按 `library_index.json` 的路径+哈希打开文件、按 `page/section/quote` 定位即可复核。
