# 数据结构（输入、中间、输出）

## 输入
- `/input/case.json`：`case_id`、`output_contract`、`review_facets`/`facets`/`checklist`/`review_requirements`（本题具体审查维度）、`required_*`（字段要求）、可选的 `manuscript`（文件名或内嵌文本）、`review_report`/`findings` 等字段名说明。
- `/input/task.md`：任务、契约、案例范围。
- 稿件：`manuscript`/`paper` 命名的 PDF/DOCX/HTML/MD/TXT，或 case 内嵌字符串。
- 记录字段别名（case 中可能的其它键）：`facets`/`review_checklist`/`audit_facets`/`requirements` → 都作为 facet 来源。

## 中间（/app/work）
| 文件 | 内容 |
|---|---|
| `manuscript.json` | `{case_id, source_file, sha256, method, title, n_chars, n_blocks, sections[], blocks[], references[]}`；块：`{block_id, section, section_id, text, start, end, line_start, line_end, n_chars, n_words, is_reference, is_abstract, is_heading}` |
| `manuscript_blocks.txt` | `[B0001|Abstract] text` 一行一块 |
| `references.json` | `[{ref_id, text, block_id}]` |
| `facets.json` | `{source, facets:[{facet, description, checklist}], requirements:{...}}` |
| `task_requirements.json` | case 中 requirement-like 字段 + output_contract + contract_fields |
| `auto_checks.json` | `{manuscript_sha256, n_blocks, n_signals, counts_by_kind, numbers{percentages,sample_sizes,p_values,confidence_intervals,citation_markers,reference_ids,figure_table_mentions,figure_table_captions}, signals[], note}` |
| `findings.json`（Agent 写） | `[finding]` 或 `{"findings": [...]}`（见 review_rules §3） |
| `coverage.json`（Agent 写） | `{facet: {checked: bool, notes: str}}` 或 `{"facets": {...}}` |
| `review.json`（validate 生成） | `{case_id, manuscript{...}, facets, facets_source, coverage{facet:{status,checked,notes,findings,n_findings}}, findings[...verified/offsets], summary, result_status, needs_review[], unchecked_facets[], validation{ok,errors,warnings}}` |
| `review_report.md`（可选 Agent 写） | 自写报告；finalize 优先采用 |
| `result_fields.json`（可选） | 无法自动推导的契约字段或覆盖值 |

## 输出（/app/output）
`result.json`（`case_id` + 契约字段 + `status`/`result_status`/`run_status` + `sources`/`uncertainty`/`change_records` + `missing_contract_fields`）、`review_report.md`、`evidence.json`、`revisions.json`、`facet_status.json`、`findings.json`、`coverage.json`、`review.json`、`auto_checks.json`、`manuscript.json`、`facets.json`、`references.json`、`input_manifest.json`、`validation.json`。

## 契约字段自动映射
| 契约常见名 | 来源 |
|---|---|
| `review_report` / `report` / `report_path` / `review_md` | `review_report.md` |
| `findings` / `issues` / `review_findings` / `finding_items` / `typed_findings` | review.findings（含 location/issue/evidence/revision/verified） |
| `evidence` / `evidence_map` / `locations` / `evidence_records` | evidence.json 的 evidence 列表（含 char_start/char_end/verified） |
| `revisions` / `revision_plan` / `suggested_revisions` | revisions.json 的 revisions 列表（按严重度） |
| `coverage` / `facet_coverage` / `checklist` / `facet_status` | facet→{status,checked,notes,findings} |
| `needs_review` / `pending_review` / `review_queue` | needs_review finding 列表（含 question） |
| `unchecked` / `not_checked` / `unchecked_facets` | 未查 facet 名列表 |
| `result_status` / `overall_status` / `review_status`（以及契约中的 `status`） | pass / issues_found / needs_review / partial |
| `summary` / `counts` | review.summary |
| `limitations` / `uncertainty` / `scope_limits` | finalize 生成的限制列表 |
| `manuscript` / `source` / `source_manuscript` | manuscript meta（sha/title/n_chars/n_blocks/n_sections/n_references/method） |
| `auto_checks` / `signals` / `pre_review_checks` | auto_checks summary（counts/numbers/signal_ids） |
| 其它 | `work/result_fields.json`（缺失则 FAIL，`--allow-missing` 仅记缺失） |

## evidence.json 条目
`{finding_id, facet, type, severity, block_id, section, quote, char_start, char_end, block_range:[start,end], issue, evidence, suggested_revision, question, verified}`
## revisions.json 条目
`{finding_id, severity, type, facet, block_id, char_start, char_end, revision, requires_human_review}`
