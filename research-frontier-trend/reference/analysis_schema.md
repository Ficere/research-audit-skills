# `analysis.json` 字段与约束

所有路径相对于 `$W`（默认 `/app/work`）。`validate_analysis.py` 逐条检查下表的「门禁」列。

## 顶层

| 字段 | 类型 | 必填 | 门禁/说明 |
|---|---|---|---|
| `case_id` | str | 是 | 必须等于 `input_manifest.json.case_id` |
| `research_question` | str | 是 | ≥10 字，具体可答（不是「分析 X 的趋势」这种标题） |
| `scope` | obj | 是 | `sources`、`date_range` 非空；`inclusion_rules`/`exclusion_rules` 为非空列表；`search_note` 建议写 |
| `time_basis` | obj | 是 | `primary_field` 必须出现在记录年份字段中（或 `year`）；`rationale` 非空；`caveats` 非空列表；`alternate_fields` 列出替代口径（如 `online_year`） |
| `term_map` | obj | 建议 | `{canonical: [variant, ...]}`；同一 variant 只能归到一个 canonical；不能与 `ignore_terms` 重叠 |
| `ignore_terms` | [str] | 否 | 不参与主题计数的标签（如太泛的词） |
| `excluded_records` | [obj] | 否 | `{record_id, reason}`；record 必须存在、reason ≥5 字 |
| `record_annotations` | obj | 否 | `{record_id: {topics:[...], type, object, scale, open_question, limitation_text, evidence:{field: ref}}}`；record 必须存在，`evidence` ref 必须可解析 |
| `periods` | [obj] | 是 | `[{id, label, start, end, rationale}]`；整数边界、`start<=end`、首尾相接无重叠、覆盖所有年份、每段至少 1 条记录；≥4 个不同年份且 ≥6 条记录时至少 2 段 |
| `representative_stages` | [obj] | 是 | 每个 period 都要有对应 `stage_id`；见下 |
| `gaps` | [obj] | 是 | ≥1 条；见 `gap_evidence_rules.md` |
| `conflicts` | [obj] | 否 | `{topic, claim_a, claim_b, records[], evidence_refs[], resolution}`；`records` 必须存在；`resolution` 写 `unresolved` 或裁决依据 |
| `claims` | [obj] | 是 | ≥3 条；至少 1 条时间趋势类 + 1 条主题类；见下 |
| `facts_vs_inference` | obj | 是 | `{facts:[], inferences:[], unknowns:[]}`，三列各自非空 |
| `limitations` | [str] | 是 | ≥1 条诚实的边界 |
| `run_notes` | obj | 否 | `{partial: bool, reason: str}`；`partial=true` 会把状态降为 `partial` |

## `representative_stages[]`

```json
{"stage_id": "P1", "label": "方法奠基期", "years": [2016, 2019],
 "representatives": [
   {"record_id": "R1", "criteria": ["first_topic", "method_originality"],
    "reasons": ["首个把冷害表型与根际微生物组放在同一研究中的工作"]}
 ],
 "coverage_note": "覆盖 2016-2019 的研究论文与综述；长尾/低被引工作已单列"}
```

- `stage_id` 必须等于某个 `periods[].id`；`representatives` 至少 1 条。
- 每条代表作的 `record_id` 必须存在于 corpus，且年份落在该阶段内（候选清单见 `stats.representative_stages`）。
- `criteria` 至少 2 个，且必须含 **非被引口径**。允许值：
  `first_topic`、`method_originality`、`dataset_or_benchmark`、`review_of_stage`、`long_tail`、
  `high_citation`、`boundary_shift`、`other_non_citation`。
- `reasons`（或 `reason`）≥12 字，写清「贡献/为什么是它」，不是「被引最高」。
- 全篇至少 1 条代表作使用 `long_tail`/`method_originality`/`first_topic`/`boundary_shift`（否则 E_REP_LONG_TAIL）。
- 若只有被引数据可用且某阶段只选 top-cited，E_REP_ONLY_CITATION；`coverage_note` ≥8 字。

## `claims[]` 支持的类型与复算

| kind | params | 复算值 |
|---|---|---|
| `year_count` | `{year}` | `stats.year_counts[year]`（按主年份口径） |
| `total_records` | `{}` | 纳入记录数（含无年份） |
| `topic_count` | `{topic}` | 该 canonical 主题的记录数 |
| `topic_first_year` | `{topic}` | 主题最早年份 |
| `topic_last_year` | `{topic}` | 主题最晚年份 |
| `topic_period_count` | `{topic, period_id}` | 该主题在阶段内的记录数 |
| `growth_delta` | `{start_year, end_year}` | 末年计数 − 首年计数（描述性） |
| `type_count` | `{type}` | 归一化类型（article/review/preprint/conference/chapter/thesis/report/dataset/editorial…）的记录数 |
| `coverage_years` | `{}` | 有记录的年份个数 |
| `period_count` | `{period_id}` | 阶段记录数 |
| `stage_count` | `{}` | 阶段数（= `len(periods)`） |
| `citation_median` | `{}` | 被引数中位数（无被引数据时为 null） |
| `topic_share` | `{topic}` | 100×主题记录数/纳入记录数（1 位小数） |

每条 claim：`{"claim_id":"C1","text":"...","kind":"year_count","params":{"year":2021},"value":2,
"evidence_refs":["case.json#records[8]","b0001"],"boundary":"仅统计所给文献集"}`。
`text` 必须非空；`evidence_refs` 至少 1 个且全部可解析。`value` 与 `computed` 不一致 → `E_CLAIM_VALUE`。
至少 3 条 claim，且时间类与主题类各至少 1 条。

## 证据引用格式（`evidence_refs` / `evidence`）

| 形式 | 例子 | 校验 |
|---|---|---|
| 文本块 | `b0003` | 必须来自 `blocks.json`（`materials.txt` 中 `[bNNNN]`） |
| 块+逐字引文 | `b0003#冷害胁迫显著降低` | 归一化后引文必须出现在该块文本中 |
| case.json 路径 | `case.json#search_protocol.queries`、`case.json#records[0].keywords` | 必须能解析 |
| 文件+定位/引文 | `notes.txt#L3-L5` 或 `notes.txt#某段原文` | 文件必须已抽取，定位/引文匹配成功 |

## 年份字段归一化

`extract_corpus.py` 解析 `year`、`online_year`、`print_year`（别名见脚本 `FIELD_ALIASES`），
把全部年份保存到 `record.years`；`primary_field` 取对应值。缺年份的记录保留在 corpus，
但不进入年度/阶段/主题统计，并列在 `coverage.records_without_year`。

## 类型归一化

`journal-article/article/research article/paper` → `article`；`review/meta-analysis/survey` → `review`；
`preprint/bioRxiv/medRxiv/arXiv` → `preprint`；`conference/proceedings` → `conference`；
`chapter/book` → `chapter`；`thesis` → `thesis`；`report` → `report`；`dataset/data paper` → `dataset`；
`editorial` 保持 `editorial`。原始值保存在 `type_raw`。
