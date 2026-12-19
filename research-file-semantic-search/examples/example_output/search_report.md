# 科研文件语义检索报告 / Research File Semantic Search Report

- **case_id**: `EXAMPLE-139745c7`
- **status**: `partial`
- **generated_at (UTC)**: 2026-12-19T01:02:37Z
- **输入目录**: `outputs/examples/synthetic_case/input`
- **问题数**: 4；**文件数**: 5

## 1. 范围、方法与可复核约定

- **盘点**：遍历输入目录全部文件；计算 sha256/大小/权限位；记录格式、文本块数、页数、抽取路线与错误。
- **抽取**：PDF（PyMuPDF/pypdf → pdflite 回退 → 运行工具 sidecar/OCR）、DOCX/XLSX/PPTX（zip+XML）、TXT/MD/CSV/JSON/HTML/XML。每条证据锚定到 `block_id`（文档+段落/行）+ 章节 + 页码/印刷页码（可得时）。
- **版本/去重**：sha256 相同=副本；别名/`version_notes`/文件名版本标记/标题或 DOI 相同=同一作品；只有每个作品的最新可读版本（canonical）计为独立证据；副本与旧版本仍可检索，但标记 `independent=false` 并共享 `evidence_group`。
- **过滤**：题目/查询计划中的每个过滤键都是硬约束；文档缺该字段记 `field_missing`（不默认满足），条件无法满足时如实返回 `not_found` + `filter_blockers`；`relaxation_preview` 仅供诊断，绝不作为答案。
- **检索**：概念词组 + 同义词/缩写/中英变体（来自 `query_plan.json`）、分词（英文词形+中文二元组）、BM25 + 概念覆盖 + 章节/标题加权；命中是 block 级并可逐字复核。
- **回链**：每条命中含 `path / sha256 / version / page / printed_page / section / block_id / quote_start-end / quote`；`verify_outputs.py` 复核引文逐字存在、定位一致、过滤器满足、副本/版本不冒充独立证据。

## 2. 资料库清单与抽取状态

- 状态计数: `{"indexed": 5}`
- 抽取路线: `{"stdlib-json": 1, "stdlib-text": 4}`

| ID | 文件 | 类型 | 状态 | 块 | 字符 | sha256 | project/year/batch/version/type |
|---|---|---|---|---|---|---|---|
| D001 | library/buffer_recipe_v1.md | markdown | indexed | 5 | 146 | 48521b003413 | PRJ-A / 2022 / B1 / v1 / notes |
| D002 | library/buffer_recipe_v2.md | markdown | indexed | 7 | 192 | 9f3acfaf2d64 | PRJ-A / 2023 / B2 / v2 / notes |
| D003 | library/buffer_recipe_v2_copy.md | markdown | indexed | 7 | 192 | 9f3acfaf2d64 | PRJ-A / 2023 / B2 / v2 / notes |
| D004 | library/culture_log.json | json | indexed | 5 | 138 | e0ea03169e6a | PRJ-B / 2022 / — / v— / log |
| D005 | library/version_notes.md | markdown | indexed | 3 | 151 | 081eee920f2a | PRJ-A / 2023 / — / v— / notes |


## 3. 版本、副本与别名

- 作品数 3；版本链作品 1；sha256 重复组 1；别名 1；元数据冲突 3

| 作品 | 标题 | canonical | 成员(role, * = 非独立) | 冲突字段 |
|---|---|---|---|---|
| W001 | Buffer Recipe Notes | D002 | D001(version*)), D002(canonical), D003(alias*)) | year, batch, version |
| W002 | Cell culture log | D004 | D004(canonical) | — |
| W003 | Version notes | D005 | D005(canonical) | — |

- 别名 `buffer_recipe_v2_copy.md` → `buffer_recipe_v2.md`（resolved）
- 版本说明（copy, docs=['D003', 'D002']）: - buffer_recipe_v2_copy.md is a duplicate copy of buffer_recipe_v2.md.

## 4. 问题与答案（逐条证据回链）

### Q1 — Which buffer recipe was used for the assay and where is the pH adjustment described?

- **状态**: `answered`（hits_found）
- **硬过滤**: `{"project": "PRJ-A", "version": "latest"}`
- **过滤审计**: 通过 2 / 共 5；排除 3；原因 {"version:value_mismatch": 2, "project:value_mismatch": 1}

**答案**:

项目 PRJ-A 的当前版本（v2）缓冲液配方在 Materials/Procedure 章节：Tris base 10 mM + NaCl 150 mM 溶于去离子水；用 HCl 调 pH 到 7.5 并 4 C 保存。

**可核验论断（claims）**:

- Tris base 10 mM and NaCl 150 mM were dissolved in deionized water. `[Q1-H2]`
- The pH was adjusted to 7.5 with HCl and the buffer stored at 4 C. `[Q1-H1]`

- **必须覆盖要点**: 已覆盖 2；缺失 0 []
- **独立证据源（作品）**: 2 ['W001', 'W003']

| # | hit | 文件 | 版本 | 角色 | 独立 | 页 | 印刷页 | 章节 | sha256 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Q1-H1 | library/buffer_recipe_v2.md | v2 | canonical | yes | — | — | Buffer Recipe (v2) > Procedure | 9f3acfaf2d64 |
| 2 | Q1-H2 | library/buffer_recipe_v2.md | v2 | canonical | yes | — | — | Buffer Recipe (v2) > Materials | 9f3acfaf2d64 |
| 3 | Q1-H3 | library/buffer_recipe_v2.md | v2 | canonical | yes | — | — | Buffer Recipe (v2) > Notes | 9f3acfaf2d64 |
| 4 | Q1-H4 | library/version_notes.md | v— | canonical | yes | — | — | Version notes | 081eee920f2a |
| 5 | Q1-H5 | library/version_notes.md | v— | canonical | yes | — | — | Version notes | 081eee920f2a |

**Q1-H1** `library/buffer_recipe_v2.md` (block `D002:b0005`, score 8.98, 独立=True, work `W001`)

> Adjust pH to 7.5 with HCl and store at 4 C.

- 回链: page=None printed_page=None section=`Buffer Recipe (v2) > Procedure` quote_span=[0,43) sha256=`9f3acfaf2d64086992f4fba164f7ba47a0b5593f128364f94d808a90ce629d10`

**Q1-H2** `library/buffer_recipe_v2.md` (block `D002:b0003`, score 6.20, 独立=True, work `W001`)

> Tris base 10 mM and NaCl 150 mM were dissolved in deionized water.

- 回链: page=None printed_page=None section=`Buffer Recipe (v2) > Materials` quote_span=[0,66) sha256=`9f3acfaf2d64086992f4fba164f7ba47a0b5593f128364f94d808a90ce629d10`

**Q1-H3** `library/buffer_recipe_v2.md` (block `D002:b0007`, score 2.79, 独立=True, work `W001`)

> The v2 recipe supersedes the 2022 version.

- 回链: page=None printed_page=None section=`Buffer Recipe (v2) > Notes` quote_span=[0,42) sha256=`9f3acfaf2d64086992f4fba164f7ba47a0b5593f128364f94d808a90ce629d10`

**Q1-H4** `library/version_notes.md` (block `D005:b0002`, score 2.70, 独立=True, work `W003`)

> v2 supersedes v1 (buffer_recipe_v2.md supersedes buffer_recipe_v1.md).

- 回链: page=None printed_page=None section=`Version notes` quote_span=[0,70) sha256=`081eee920f2a8c935ecf58fe56f8f37f7b206583c7a7446d2c7e36d3852cb7ac`

**Q1-H5** `library/version_notes.md` (block `D005:b0003`, score 2.70, 独立=True, work `W003`)

> buffer_recipe_v2_copy.md is a duplicate copy of buffer_recipe_v2.md.

- 回链: page=None printed_page=None section=`Version notes` quote_span=[0,68) sha256=`081eee920f2a8c935ecf58fe56f8f37f7b206583c7a7446d2c7e36d3852cb7ac`

### Q2 — What medium was used in cell culture runs in 2022?

- **状态**: `answered`（hits_found）
- **硬过滤**: `{"project": "PRJ-B", "year": 2022}`
- **过滤审计**: 通过 1 / 共 5；排除 4；原因 {"project:value_mismatch": 4, "year:value_mismatch": 3}

**答案**:

2022 年培养记录（run 1）使用 DMEM；run 2 使用 RPMI。

**可核验论断（claims）**:

- Run 1 used DMEM medium. `[Q2-H2]`
- Run 2 used RPMI medium. `[Q2-H3]`

- **必须覆盖要点**: 已覆盖 2；缺失 0 []
- **独立证据源（作品）**: 1 ['W002']

| # | hit | 文件 | 版本 | 角色 | 独立 | 页 | 印刷页 | 章节 | sha256 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Q2-H1 | library/culture_log.json | v— | canonical | yes | — | — | title | e0ea03169e6a |
| 2 | Q2-H2 | library/culture_log.json | v— | canonical | yes | — | — | runs[1] | e0ea03169e6a |
| 3 | Q2-H3 | library/culture_log.json | v— | canonical | yes | — | — | runs[2] | e0ea03169e6a |

**Q2-H1** `library/culture_log.json` (block `D004:b0001`, score 6.92, 独立=True, work `W002`)

> title: Cell culture log

- 回链: page=None printed_page=None section=`title` quote_span=[0,23) sha256=`e0ea03169e6a8c541440d8128dc4266c298c2b1c3f92650e8c7f4bc6df1a1386`

**Q2-H2** `library/culture_log.json` (block `D004:b0004`, score 6.86, 独立=True, work `W002`)

> run: 1 | medium: DMEM | note: cells grew well

- 回链: page=None printed_page=None section=`runs[1]` quote_span=[0,45) sha256=`e0ea03169e6a8c541440d8128dc4266c298c2b1c3f92650e8c7f4bc6df1a1386`

**Q2-H3** `library/culture_log.json` (block `D004:b0005`, score 6.69, 独立=True, work `W002`)

> run: 2 | medium: RPMI | note: no contamination

- 回链: page=None printed_page=None section=`runs[2]` quote_span=[0,46) sha256=`e0ea03169e6a8c541440d8128dc4266c298c2b1c3f92650e8c7f4bc6df1a1386`

### Q3 — Find the buffer recipe for project PRJ-C in 2024

- **状态**: `not_found`（filters_excluded_all_documents）
- **硬过滤**: `{"project": "PRJ-C", "year": 2024}`
- **过滤审计**: 通过 0 / 共 5；排除 5；原因 {"project:value_mismatch": 5, "year:value_mismatch": 5}
- **过滤阻断**: `{"project:value_mismatch": 5, "year:value_mismatch": 5}`

**答案**:

资料库中没有 PRJ-C、2024 年的文档：硬过滤排除了全部文件，未放宽任何条件。

- **独立证据源（作品）**: 0 []

（无命中。按硬过滤与检索范围如实报告；未放宽任何过滤器。）

**仅诊断：忽略过滤后的候选（不是答案，不可引用）**

- `D002`: Tris base 10 mM and NaCl 150 mM were dissolved in deionized water. — 违反: [{"filter": "project", "required": "PRJ-C", "doc_value": "PRJ-A", "reason": "value_mismatch"}, {"filter": "year", "required": 2024, "doc_value": "2023", "reason": "value_mismatch"}]
- `D001`: HEPES 20 mM and KCl 100 mM were used in the earlier buffer recipe. — 违反: [{"filter": "project", "required": "PRJ-C", "doc_value": "PRJ-A", "reason": "value_mismatch"}, {"filter": "year", "required": 2024, "doc_value": "2022", "reason": "value_mismatch"}]
- `D002`: The v2 recipe supersedes the 2022 version. — 违反: [{"filter": "project", "required": "PRJ-C", "doc_value": "PRJ-A", "reason": "value_mismatch"}, {"filter": "year", "required": 2024, "doc_value": "2023", "reason": "value_mismatch"}]

### Q4 — What was the earlier buffer recipe in the previous version of the notes?

- **状态**: `answered`（hits_found）
- **硬过滤**: `{"project": "PRJ-A", "version": "old"}`
- **过滤审计**: 通过 2 / 共 5；排除 3；原因 {"version:value_mismatch": 3, "project:value_mismatch": 1}

**答案**:

旧版（v1）配方：HEPES 20 mM + KCl 100 mM；用 NaOH 调 pH 到 7.0。该旧版本不是独立证据，canonical 是 v2。

**可核验论断（claims）**:

- The earlier recipe used HEPES 20 mM and KCl 100 mM. `[Q4-H1]`
- The earlier pH was adjusted to 7.0 with NaOH. `[Q4-H2]`

- **必须覆盖要点**: 已覆盖 2；缺失 0 []
- **独立证据源（作品）**: 0 []

| # | hit | 文件 | 版本 | 角色 | 独立 | 页 | 印刷页 | 章节 | sha256 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Q4-H1 | library/buffer_recipe_v1.md | v1 | version | no | — | — | Buffer Recipe (v1) > Materials | 48521b003413 |
| 2 | Q4-H2 | library/buffer_recipe_v1.md | v1 | version | no | — | — | Buffer Recipe (v1) > Procedure | 48521b003413 |
| 3 | Q4-H3 | library/buffer_recipe_v2_copy.md | v2 | alias | no | — | — | Buffer Recipe (v2) > Procedure | 9f3acfaf2d64 |
| 4 | Q4-H4 | library/buffer_recipe_v2_copy.md | v2 | alias | no | — | — | Buffer Recipe (v2) > Notes | 9f3acfaf2d64 |

**Q4-H1** `library/buffer_recipe_v1.md` (block `D001:b0003`, score 10.41, 独立=False, work `W001`)

> HEPES 20 mM and KCl 100 mM were used in the earlier buffer recipe.

- 回链: page=None printed_page=None section=`Buffer Recipe (v1) > Materials` quote_span=[0,66) sha256=`48521b003413aaf4b64e1758a66f7ea1fc378b7f95daa35de3ca15fc94c77acd`

**Q4-H2** `library/buffer_recipe_v1.md` (block `D001:b0005`, score 6.32, 独立=False, work `W001`)

> Adjust pH to 7.0 with NaOH and store at 4 C.

- 回链: page=None printed_page=None section=`Buffer Recipe (v1) > Procedure` quote_span=[0,44) sha256=`48521b003413aaf4b64e1758a66f7ea1fc378b7f95daa35de3ca15fc94c77acd`

**Q4-H3** `library/buffer_recipe_v2_copy.md` (block `D003:b0005`, score 4.07, 独立=False, work `W001`)

> Adjust pH to 7.5 with HCl and store at 4 C.

- 回链: page=None printed_page=None section=`Buffer Recipe (v2) > Procedure` quote_span=[0,43) sha256=`9f3acfaf2d64086992f4fba164f7ba47a0b5593f128364f94d808a90ce629d10`

**Q4-H4** `library/buffer_recipe_v2_copy.md` (block `D003:b0007`, score 2.10, 独立=False, work `W001`)

> The v2 recipe supersedes the 2022 version.

- 回链: page=None printed_page=None section=`Buffer Recipe (v2) > Notes` quote_span=[0,42) sha256=`9f3acfaf2d64086992f4fba164f7ba47a0b5593f128364f94d808a90ce629d10`

## 5. 问题与限制（issues / limitations）

| ID | 严重度 | 类型 | 对象 | 详情 | 处置 |
|---|---|---|---|---|---|
| IS001 | medium | metadata_conflict | W001 | field year differs across versions: {"D001": "2022", "D002": "2023", "D003": "2023"} | work-level metadata prefers canonical document; document-level values retained |
| IS002 | medium | metadata_conflict | W001 | field batch differs across versions: {"D001": "B1", "D002": "B2", "D003": "B2"} | work-level metadata prefers canonical document; document-level values retained |
| IS003 | medium | metadata_conflict | W001 | field version differs across versions: {"D001": "1", "D002": "2", "D003": "2"} | work-level metadata prefers canonical document; document-level values retained |
| IS004 | low | question_not_found | Q3 | status=not_found reason=filters_excluded_all_documents blockers={"project:value_mismatch": 5, "year:value_mismatch": 5} | inspect filters/query plan/unsearchable files; never relax hard filters silently |
| IS005 | low | relaxation_preview_generated | Q3 | candidates exist only if hard filters are ignored; they are NOT answers | do not cite; user may relax filters explicitly |

- Retrieval is lexical (phrase + token BM25 + concept coverage) with agent-supplied concept expansions; no embedding model is available. Recall depends on the variants listed in query_plan.json.
- Metadata inferred from filenames is marked in metadata_provenance; missing filter fields exclude documents rather than assuming a match.

## 6. 操作记录与恢复（operations）

- 操作条数 16；按 step/action/status 汇总: `{"extract/start/ok": 1, "extract/index_document/ok": 5, "extract/finish/ok": 1, "organize/work_group/ok": 3, "organize/alias/ok": 1, "organize/version_note/ok": 1, "search/question/answered": 3, "search/question/not_found": 1}`

| time | step | action | target | status | detail |
|---|---|---|---|---|---|
| 2026-12-19T01:02:37Z | extract | start | 5 files | ok | input=outputs/examples/synthetic_case/input prefer_sidecar=False |
| 2026-12-19T01:02:37Z | extract | index_document | library/buffer_recipe_v1.md | ok | doc_id=D001 type=markdown status=indexed blocks=5 chars=146 route=stdlib-text |
| 2026-12-19T01:02:37Z | extract | index_document | library/buffer_recipe_v2.md | ok | doc_id=D002 type=markdown status=indexed blocks=7 chars=192 route=stdlib-text |
| 2026-12-19T01:02:37Z | extract | index_document | library/buffer_recipe_v2_copy.md | ok | doc_id=D003 type=markdown status=indexed blocks=7 chars=192 route=stdlib-text |
| 2026-12-19T01:02:37Z | extract | index_document | library/culture_log.json | ok | doc_id=D004 type=json status=indexed blocks=5 chars=138 route=stdlib-json |
| 2026-12-19T01:02:37Z | extract | index_document | library/version_notes.md | ok | doc_id=D005 type=markdown status=indexed blocks=3 chars=151 route=stdlib-text |
| 2026-12-19T01:02:37Z | extract | finish | library | ok | {"files": 5, "indexed": 5, "needs_ocr": 0, "inaccessible": 0, "parse_failed": 0, "empty_text": 0, "unsupported": 0, "blocks": 27, "text_chars": 819, "by_type":  |
| 2026-12-19T01:02:37Z | organize | work_group | W001 | ok | canonical=D002 members=[D001=version (not independent), D002=canonical, D003=alias (not independent)] |
| 2026-12-19T01:02:37Z | organize | work_group | W002 | ok | canonical=D004 members=[D004=canonical] |
| 2026-12-19T01:02:37Z | organize | work_group | W003 | ok | canonical=D005 members=[D005=canonical] |
| 2026-12-19T01:02:37Z | organize | alias | buffer_recipe_v2_copy.md | ok | target=buffer_recipe_v2.md alias_doc=D003 target_doc=D002 |
| 2026-12-19T01:02:37Z | organize | version_note | D003,D002 | ok | copy: - buffer_recipe_v2_copy.md is a duplicate copy of buffer_recipe_v2.md. |
| 2026-12-19T01:02:37Z | search | question | Q1 | answered | filters={"project": "PRJ-A", "version": "latest"} passed=2 hits=5 distinct_works=2 |
| 2026-12-19T01:02:37Z | search | question | Q2 | answered | filters={"project": "PRJ-B", "year": 2022} passed=1 hits=3 distinct_works=1 |
| 2026-12-19T01:02:37Z | search | question | Q3 | not_found | filters={"project": "PRJ-C", "year": 2024} passed=0 hits=0 distinct_works=0 |
| 2026-12-19T01:02:37Z | search | question | Q4 | answered | filters={"project": "PRJ-A", "version": "old"} passed=2 hits=4 distinct_works=0 |

## 7. 复核方法

1. `python3 scripts/verify_outputs.py --work /app/work` — 逐条复核引文逐字、定位、sha256、过滤器、独立性、claim 引用。
2. 打开 `library_index.json` 查文件清单/哈希/权限/版本关系；打开 `evidence.json` 按 `block_id` 与 `quote` 回到原文；
3. 对 `needs_ocr`/`inaccessible` 文件按 `issues.json` 的处置复跑并重索引。

_本报告由 Skill 脚本根据实际输入与抽取结果生成；未预置任何案例答案，未编造未读到的内容。_
