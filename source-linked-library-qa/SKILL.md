---
name: source-linked-library-qa
description: 科研资料库问答与版本化证据回链：盘点多文件/多版本资料库（哈希、元数据、别名、行政版本备注、重复副本、权限/不可读、提取失败），维护版本图并做可复核的恢复/整理/索引操作，对每个问题检索可读资料并用逐字引用回链到文件+版本+块/页定位，自动区分当前版/被替代版/草稿、标记历史引用与版本冲突，对证据不足、资料未覆盖、权限受限或无法读取的问题明确说「没有」并说明缺什么；输出 qa_report.md、answers.json、citations.json、inventory.json、version_graph.json、duplicate_report.json、search_log.json、library_ops.json、evidence_map.json 与含 output_contract 全部字段的 result.json。适用于「从资料库里查答案并给引用/这个说法出自哪一版哪一段/哪个是现行版本/SOP 别名指哪份/整理知识库并建索引/哪些文件重复或被替代」等请求。
---

# 科研知识库问答：回答每个问题，也指到具体版本的具体一段

在一组跨目录、跨格式、含重复副本与历史版本的科研资料里，先建立可复核的资料清单与
版本关系，再对每个问题检索、引用与回链：引用必须是**文件 + 版本 + 块/页**处的逐字原文；
现行问题不能拿被替代版/草稿当依据；库里没有的答案要敢说没有并写清查过什么、缺什么；
受限/不可读文件只能被登记为不可用，不能被当成证据。

## 何时使用

- 「从这些资料回答这个问题，并给出处 / 这段话出自哪份文件的哪一版哪一段 / 现在的
  SOP 是哪个版本、旧版怎么说 / 别名 X 指向哪份文件 / 哪些文件重复、哪些被替代了 /
  帮我把资料库整理建索引并记录操作 / 资料库里有没有关于 X 的依据」。
- 输入：`/input/case.json`（问题/检索任务、可能带 `conflicts`/`output_contract`）与
  `/input/task.md`，以及 `/input` 下的资料库（多目录、md/txt/csv/json/html/pdf/docx）、
  元数据（metadata/manifest/catalog 等 JSON/CSV）与行政版本备注（version/changelog/notes）。
- 组织方固定 3 个案例；本 Skill 不预置答案、不编造文献或资料内容。

**不适用**：联网检索并宣称资料库已穷尽、对不可读/受限内容作推测、在没有原文时用领域
记忆补答案；也不替代法律/伦理层面的最终合规判定。

## 不可违反的规则

1. **只引用可读且已索引的内容**：每条引用必须落到 `index.json` 的 chunk（`文件#bNNNN`
   或 `文件#pN`），`quote` 必须是该 chunk 的**逐字子串**（空白规范化后）；不可读/受限/
   提取失败的文件不进入索引、不得作为证据。
2. **版本优先与显式历史**：问「current/最新/现行/现在」时，只能以 `current`（或元数据
   未定时的 `current_inferred`，需在限制/版本依据中说明）版本为依据；被替代版/草稿/
   归档版只有在 `historical_context=true` 且回答明确说明是历史时才能引用。若同一
   logical group 已有现行版，引用旧版支撑当前结论会被门禁拒绝。
3. **别名与版本关系要落到元数据/备注**：别名（如 SOP、SOP-1、旧名）解析到具体文件/文档
   并记录依据；版本关系（supersedes/superseded_by、行政备注行）写入 `version_graph.json`；
   仅凭文件名推断的状态必须标注为推断，不得当作唯一依据。
4. **重复副本**：内容哈希相同的文件归一组，指定 canonical（优先非 copy/old 命名且元数据
   完备的现行版）；引用重复副本只算 warning，但回答应优先引用 canonical，并在版本依据
   里说明重复关系。
5. **权限/不可读/提取失败不静默跳过**：在 `inventory.json` 与 `library_ops.json` 记录
   跳过原因；若问题只能由受限文件回答，状态写 `unreadable`（或 `partial`），`missing`
   必须点名该文件并说明「无法读取/受限，不得引用」，不得猜其内容。
6. **证据不足要敢说没有**：`not_in_library` / `insufficient_evidence` 状态必须给出
   `looked_for[]`（实际检索过的查询）与 `missing[]`（缺什么），且 `search_log.json` 中
   有该问题实际执行的检索记录；不得用相邻内容拼凑答案。
7. **论断逐句回链**：每个 `claim` 至少一条引用；`support` 区分 `direct`（原文直述）与
   `inferred`（跨段推断）与 `uncertain`；`answered/partial` 至少有一条 `direct` 论断。
   引用格式：`{"doc_id","file","version","locator","quote","historical_context"}`。
8. **版本冲突显式登记**：同一问题引用了多个版本且结论不同/不一致时必须写
   `conflict_notes` 说明哪个版本现行、哪个仅历史；输入声明 `conflicts` 时
   `answers.conflicts[]` 必须登记（涉及问题、冲突内容、处置、定位）。
9. **操作可复核**：恢复/整理/索引只操作 `/app/work` 中的资料副本（`/input` 只读），
   记录 `library_ops.json`（copy/classify/dedupe/alias_resolve/skip_unreadable 等每步的
   来源、结果、证据）；失败/跳过写清原因，不把未完成写成完成。
10. **诚实边界**：只基于提供资料库；未联网全库检索、未补写缺失内容、未编造平台分数。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 目录 | `/skills/weekly-skill`（`SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`、`/input/task.md`、资料库与元数据/版本备注 |
| 工作目录 | `/app/work`（索引、检索、恢复副本、回答草稿） |
| 输出目录 | `/app/output` |
| 预算 | 64 次模型请求、900 秒、每次 16384 token；先落可交付结果再完善 |
| 资源限制 | 文本资源 ≤50 文件、单文件 ≤500KB、总计 ≤2MB、无符号链接；脚本仅用 Python 3 标准库 |
| 输出 | `qa_report.md`、`answers.json`、`citations.json`、`inventory.json`、`version_graph.json`、`duplicate_report.json`、`search_log.json`、`library_ops.json`、`evidence_map.json`、`result.json`；按 `output_contract` 映射文件名 |
| result.json | 必含 `case_id` + `output_contract` 每个字段（相对路径）；另含 `status`、`summary`、`answers`、`issues`、`limitations`、`uncertainties` |
| 状态 | `ok`（所有问题 `answered` 且无不可读/提取失败）｜`partial`（有 not_in_library/insufficient/unreadable/partial 或不可读文件）｜`failed`（无回答）——由脚本计算 |

## 工作流（命令可直接复制）

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
```

### Step 0 — 环境与输入侦察

```bash
python3 "$SKILL/scripts/probe_env.py" --work "$W" --input "$I"
python3 "$SKILL/scripts/discover_input.py" --work "$W" --input "$I"
```

记下 `questions_count`、`metadata_files`、`version_note_files`、`unreadable`、
`output_contract`、`extractors`（PDF 若 `null`，需用运行时 PDF 工具提取后再索引）。
读 `$I/task.md` 全文（每案的具体要求/输出契约/检索问题可能只写在那里）。

### Step 1 — 盘点资料库与版本关系

```bash
python3 "$SKILL/scripts/inventory_library.py" --work "$W" --input "$I"
```

产物：`library_inventory.json`（每个文件的 doc_id/path/title/logical_id/version/version_status/
status_source/aliases/supersedes/superseded_by/sha256/readable/access_reason/extraction/
duplicate_of，`version_notes[]` 行政备注原文行，`issues[]`）、`version_graph.json`
（logical groups、版本列表、current_candidates、supersedes 边、alias_map、inferred
statuses）、`duplicate_report.json`。

元数据来源：`case.json` 中的 documents/library/files 列表，`metadata/`、`manifest`、
`catalog` 等 JSON/CSV；行政版本备注（`version/changelog/notes/history` 文件）逐行解析
superseded/current/draft/restricted/alias 提示。文件名中的 `v1/v2/draft/old/copy` 只作
推断并在 `status_source` 标记。

### Step 2 — 恢复 / 整理 / 建索引 / 检索

```bash
python3 "$SKILL/scripts/recover_library.py" --work "$W" --input "$I"
python3 "$SKILL/scripts/build_index.py" --work "$W" --input "$I"
python3 "$SKILL/scripts/search_library.py" --work "$W" --input "$I"
```

- `recover_library.py` 在 `$W/recovered/` 建立：`library/`（完整副本）、`current/`、
  `superseded/`、`drafts/`、`archived/`、`duplicates/`、`unclassified/`（按 logical_id
  分目录）、`aliases.json`；跳过不可读文件并记入 `library_ops.json`。支持可选
  `repair_plan.json`（`canonical_override`、`alias_add`、`exclude`）——只在确有必要时写。
- `build_index.py` 把可读文档切块：文本 `文件#bNNNN`，PDF `文件#pN`；每块带 doc_id/
  logical_id/version/version_status/duplicate_of/标题；不可读/提取失败进 `skipped`。
- `search_library.py` 对 `case.json` 的每个问题做 BM25（含中文双字），自动给「current/
  最新/现行」类问题加 current-only 过滤；输出 `search_results.json`（查询、过滤、命中、
  命中版本状态、no_hit）。可用 `$W/search_plan.json` 覆盖查询/过滤（`top_k`、
  `current_only`）。**先看检索结果与 index 原文，再写回答**。

### Step 3 — 写 `answers.json`

按 `$SKILL/reference/answers_schema.md` 写 `$W/answers.json`（模板
`$SKILL/templates/answers.template.json`）：

- 每个问题一条：`question_id`、`question`、`status`、`answer`、`claims[]`、
  `version_basis`（`used_doc_ids`、`why_current`、`locator`）、`conflict_notes`、
  `missing[]`、`looked_for[]`、`notes`；
- 每个 claim：`claim_id`、`text`、`support`（direct/inferred/uncertain）、`citations[]`
  （`doc_id`、`file`、`version`、`locator`、`quote`、`historical_context`）；
- `quote` 从 `index.json` 对应块的 `text` 复制（可截取连续子串，空白规范化后必须逐字
  匹配，不要改写、不要用省略号）；
- 顶层 `conflicts[]`、`uncertainties[]`、`limitations[]`。

状态选择：`answered`（有直接证据）、`partial`（部分回答，有 `missing`）、
`insufficient_evidence`（线索不足，不强行作答）、`not_in_library`（资料库无依据，写
`looked_for` + `missing`）、`unreadable`（只能由受限/不可读/提取失败文件回答，点名文件）。

### Step 4 — 门禁校验

```bash
python3 "$SKILL/scripts/verify_answers.py" --work "$W" --input "$I"
```

必须 `RESULT: PASS`。常见拒绝与修法：

| 错误 | 修法 |
|---|---|
| `questions without an answer` | 给 `case.json` 的每个 question_id 写回答 |
| `not a verbatim substring of chunk` | 从 `index.json` 对应块复制原文作为 `quote` |
| `current-version question cites superseded/draft` | 换现行版引用；旧版只能 `historical_context=true` 且说明是历史 |
| `while current version exists` | 引用现行版（看 `version_graph.json` 的 current_candidates） |
| `cites multiple versions ... without conflict_notes` | 写 `conflict_notes` 说明哪个现行、哪个历史 |
| `unreadable answer must name the unreadable/restricted file` | `missing` 点名该文件并说明不得引用 |
| `not_in_library requires looked_for[]` / `requires missing[]` | 写实际检索过的查询与缺失内容 |
| `no executed search in search_results.json` | 先跑 `search_library.py`（或补充 searched 查询） |
| `case.json declares 'conflicts' but answers.conflicts is empty` | 补顶层 `conflicts[]`（问题、冲突、处置、定位） |
| `locator not found in index` | 用 `index.json` 中真实 locator；不可读文件不能引用 |
| `claim without citation` / `quote too short` | 补引用；引文至少 15 个字符 |
| `version_basis.locator does not resolve` | 用可解析的 `文件#L行`/`文件#块号`/`case.json#路径` |

### Step 5 — 组装输出

```bash
python3 "$SKILL/scripts/assemble_outputs.py" --work "$W" --input "$I" --output "$O"
```

生成报告与全部 JSON，并按 `output_contract` 映射到 `result.json.contract_fields`；
`status` 由回答状态与不可读/提取问题计算。最后读 `result.json` 确认每个契约字段存在、
`answers.json` 每条断言的引用都能按 `locator` 回到 `index.json`。

### Step 6 — 自查

对照 `$SKILL/reference/quality_checklist.md`：每条判断能落到文件+版本+块/页；现行问题
无旧版引用；不可读文件只登记不引用；「没有」的答案写了查过什么；版本冲突已登记；
操作记录完整；重复副本已归组；限制里写清只查了提供资料库。

## 判定口径

**版本状态**：`current`（元数据/备注明确现行）｜`current_inferred`（仅按组内最高版本
推断，需核实）｜`superseded`/`superseded_inferred`｜`draft`｜`archived`｜`restricted`｜
`unknown`。`current_confirmed=false` 的组必须在回答/限制中说明依据不足。

**引用类型**：`direct`=原文直接表述该论断；`inferred`=由多段原文推出（写清前提）；
`uncertain`=证据边缘/存在冲突，答案中标注不确定。

**缺失分级**：资料确实没有（`not_in_library`）｜有相关但不足以回答（`insufficient_evidence`）
｜只能由受限/不可读文件回答（`unreadable`）｜部分可答（`partial`）。四种情况都必须
写 `missing[]` 与 `looked_for[]`（`partial` 可只写 missing + 已答部分）。

## 异常与降级

| 情形 | 处置 |
|---|---|
| 文件不可读/权限不足/元数据标 restricted | 不进入索引；`inventory` 与 `library_ops` 记原因；相关问题的回答标 `unreadable` 或 `partial` 并点名文件 |
| PDF 无提取器/扫描件无文本 | `probe_env.py` 显示 `extractors.pdf=null` 时用运行时 PDF/OCR 工具提取为文本并放入工作目录再索引；提取失败进 `skipped` 与 `missing`，不猜内容 |
| DOCX | 脚本内置 zip+XML 提取；失败记 `extraction_error` |
| 别名未解析/多个候选 | 在 `library_ops`/报告记录未解析；回答里写清别名指代及依据，不默认 |
| 重复副本 | 按 sha256 归组，指定 canonical；引用重复副本会给 warning，回答优先引 canonical |
| 版本冲突/草稿混入 | 保留为冲突（`kept_as_conflict`）或按元数据/备注择优（`source_preferred`）并写理由；不静默采信方便的一方 |
| 检索为空 | 该问题 `no_hit=true`；回答用 `not_in_library`/`insufficient_evidence`，写 `looked_for` 与 `missing`，不要换题或编造 |
| 元数据缺失 | 由文件名推断版本状态并标 `current_inferred`/`unknown`；回答的 `version_basis` 写清推断依据；限制中提示需人工核实 |
| 目录很大/文件很多 | 先看 `discover_input`/`inventory` 统计；只对与问题相关的文件深入阅读；索引与检索全量执行（有界） |
| 输出契约含未见文件名 | 按字段语义映射到上述文件并写 `result.json.contract_fields`；缺失留 `null` 并在报告说明 |

## 资源说明

- `scripts/probe_env.py`：环境与提取器（text/docx/pdf/html）可用性。
- `scripts/discover_input.py`：输入清单、问题、元数据/版本备注文件、输出契约、不可读项。
- `scripts/inventory_library.py`：哈希、元数据合并、别名、行政版本备注解析、版本图、重复组、
  权限/提取问题、状态推断（含推断来源）。
- `scripts/recover_library.py`：在副本上做镜像/分类/去重/别名解析/跳过不可读，输出
  `library_ops.json` 与 `recovered/`。
- `scripts/build_index.py`：块级索引（doc_id/logical_id/version/version_status/locator）。
- `scripts/search_library.py`：逐问题 BM25 检索（当前版过滤、版本标注、no_hit）。
- `scripts/verify_answers.py`：逐字引用、索引定位、版本规则、冲突、缺失、权限与版本依据 gates。
- `scripts/assemble_outputs.py`：报告/JSON 组装、output_contract 映射、status。
- `scripts/libqa.py`：文本/HTML/DOCX/PDF 提取、分块、分词（含 CJK 双字）、BM25、引用解析。
- `scripts/selfcheck.py`：合成资料库端到端自检（含 12 个负例门禁）。
- `reference/`：`answers_schema.md`、`version_and_citation_rules.md`、`quality_checklist.md`。
- `templates/answers.template.json`：可复制模板（占位）。
- `examples/synthetic_case/` 与 `examples/example_output/`：**合成示例**，不是任何正式
  案例的答案；`examples/README.md` 说明复跑。

脚本仅依赖 Python 3 标准库；PDF 需 `pdftotext` 或 `pypdf/PyPDF2`（由运行时提供），
DOCX 用标准库 `zipfile` 提取。
