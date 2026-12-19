---
name: research-library-organizer
description: 对混杂的科研资料库做真正的批量整理：按哈希清点全部文件，从 PDF/文档内嵌元数据、首页文本、伴随元数据（CSV/JSON/YAML）与管理版本笔记中提取有出处的标题/作者/年份/期刊/DOI/类型/版本（缺失不编造），按类型/年份/主题/期刊/项目分类并生成受控标签，按模板（如 {first_author}-{year}-{short_title}）规范命名并处理缺字段降级与重名冲突，按 sha256/DOI/标题+作者+年份识别重复下载并归档（绝不删除），区分预印本/正式版/补充材料/修订版/勘误并挂版本族，把扫描件/加密/损坏/空文件隔离并恢复显式元数据，输出可逆的移动日志（逐条 original→final 与 sha256，支持回滚）、最终清单/索引/检索答案、恢复记录和带 case_id 与全部 output_contract 字段的 result.json。适用于「整理这个文献库/给文件分类命名/去重/区分预印本和正式版/生成清单和索引/回答库里有哪些文件」等请求。
---

# 科研资料库整理：真正改动目录，也保留版本关系与回滚记录

把一堆“文件名混乱、夹杂预印本/正式版/补充材料/扫描件/元数据表/管理笔记”的科研文件变成可核对、
可检索、可回滚的资料库：每份文件的归属与标签能回到元数据/原文；改名、去重、归档留下操作日志；
换一批同类文件重跑一致；不可读文件被隔离而不是被编造或被删除。

## 何时使用

- 「整理这个文献库：按类型分类、规范命名、去重、区分预印本与正式版、补充材料」
- 「根据 metadata.csv / 版本笔记 核对每份文件；生成清单/索引；回答库里有哪些文件」
- 「扫描件/加密/损坏文件怎么归档；元数据缺失怎么降级；改错名怎么回滚」
- 输入：`/input` 下资料文件（PDF/DOCX/EPUB/TXT/MD/HTML…）、元数据（CSV/JSON/JSONL/YAML）、
  管理笔记（README/version notes/aliases）、`case.json`（规则/合同/查询）、`task.md`。

**不适用**：单篇论文精读/翻译/综述写作；文献检索发现（不联网）；替用户删除文件；重新生成/伪造
PDF 内容或 OCR 结果；修改 `/input` 原件。收到这类请求说明边界，不硬做。

## 不可违反的规则

1. **只认输入**：文件清单、哈希、元数据、别名、版本关系只能来自 `/input` 的文件、显式元数据记录
   或管理笔记；缺失的标题/作者/年份/DOI 留空或按模板降级命名，**不猜、不补默认 DOI/年份**。
2. **不改 `/input`、不删除**：所有改动发生在 `/app/output/library` 的工作副本；重复文件与
   非 canonical 版本移入 `_archive/duplicates/`、`_archive/versions/`，**绝不删除**；任何覆盖前先比较哈希。
3. **可回滚**：每次移动写入 `library/_journal.json`：`original_path`、`final_path`、`sha256`、理由；
   回滚按逆序把 final 移回 original 并校验哈希（`rollback.py`）。重跑同一计划幂等（no-op）。
4. **字段有出处**：元数据字段记录 `source`（`metadata.csv#row…`、`sidecar`、`pdf:Info.Title`、
   `text:first_page`、`filename:*`）与优先级（显式元数据/管理笔记 > PDF 内嵌/XMP > 首页文本 >
   文件名）；冲突保留全部候选（`recovery.json`/records `field_conflicts`）。
5. **重复与版本分得清**：
   - `sha256` 完全相同 → 重复下载（保留一份 canonical，其余归档，记录 `duplicate_of`）；
   - 同一工作（DOI，或标题+第一作者+年份，或管理笔记关系）不同内容 → 版本族；canonical 优先级
     published > accepted > revised > conference > preprint > thesis；其余归档并记关系；
   - 补充材料/勘误留在 `supplements/`/`errata/` 并关联 parent；预印本与正式版都保留（一个归档），不误删。
6. **分类与标签有依据**：按规则/契约（`organize_by`：type/year/topic/journal/project；自定义
   taxonomy 关键词匹配）分类；缺元数据的放入 `other`/`uncategorized` 并写明；标签只取关键词/
   标题/摘要（同义合并：大小写、连字符/空格、单复数；subsumption 去泛词；≤8 个，不爆炸）。
7. **命名可复现**：模板 `{first_author}-{year}-{short_title}`（或 `{authors}`/`{title}`/`{doi}`/
   `{venue}`/`{type}`/`{version}`/`{id}`）；缺字段降级为 `unknown-author`/`nd`/`untitled`/`no-doi`
   并把 `naming_degraded` 记入清单；文件名净化非法字符、截断长度、保持唯一；重名加 `-<sha8>`；
   不覆盖既有文件。
8. **不可读文件诚实处理**：0 字节/空文本、加密 PDF（`/Encrypt`）、无文本层扫描件（`scanned_no_text`）、
   损坏（缺 `%PDF` 头）、编码替换字符 → `_quarantine/<category>/`，状态写清；**只从显式 sidecar/管理笔记
   恢复元数据**并记 `recovered_fields`，不伪造 OCR；给出人工跟进（运行 OCR/解密/重导出）。
9. **查询基于最终清单**：只回答库里实际存在的文件/关系；找不到就说没有，不编造；DOI/别名/版本问题
   给 file_id、最终路径与依据（family/alias/relation）。
10. **不预置答案**：示例只作接口演示（`SELF-LIBRARY-01`），不是正式案例答案；`result.json` 必含
    `case_id` 与 `output_contract` 每个字段；不联网；只交 `/app/output`。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 目录 | `/skills/weekly-skill`（`SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input` 下资料库目录（或 `case.json` 指定的 `library_dir`）；`/input/case.json`（`case_id`、`output_contract`、可选 `naming_template`/`organize_by`/`taxonomy`/`queries`/`metadata_file`/`notes_file`）；`/input/task.md` |
| 工作目录 | `/app/work`（`brief.json`、`files.json`、`sources.json`、`materials.txt`、`records.json`、`aliases.json`、`relations.json`、`plan.json`、`apply_result.json`、`index.json`、`manifest.json/csv`、`search_results.json`、`validation.json`） |
| 输出目录 | `/app/output`（`library/` 工作副本 + 报告/清单/日志/索引/查询/恢复/`result.json`） |
| 预算 | 64 次模型请求、900 秒、每次 16384 token；先出可交付结果再迭代 |
| 资源限制 | Skill 文本资源 ≤50 文件、单文件 ≤500KB、总计 ≤2MB、无符号链接；脚本仅 Python 3 标准库（PDF 优先 `pdftotext`/`pypdf`/`fitz`/`pdfplumber`，缺失时内置回退；DOCX 用 zip+XML） |
| 输出文件 | `result.json`、`manifest.json`、`manifest.csv`、`duplicates.json`、`versions.json`、`relations.json`、`aliases.json`、`journal.json`、`index.json`、`search_results.json`、`recovery.json`、`library_report.md`、`run_notes.json`、`validation.json`、`library/`（实际整理后的副本 + `_journal.json`/`_manifest.json`/`_state.json`） |
| 状态 | `ok`（全部门禁 PASS，无隔离/字段冲突/未匹配元数据）｜`partial`（门禁 PASS 但存在隔离文件/字段冲突/未匹配元数据，或校验未过）｜`failed`（无输入文件）。若契约声明枚举则映射 |

## 工作流（按顺序执行，命令可直接复制）

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
```

### Step 0 — 环境 / 资料库清点 / 规则发现

```bash
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
```

- 读 `$W/brief.json` 的 `rules`（`naming_template`、`organize_by`、`taxonomy`、`metadata_file`、
  `notes_file`、`queries`、`execute` 及 `sources`）、`files`（role: document/metadata/admin_notes）。
- **完整读 `$I/task.md`**：命名的精确模板、分类维度、是否要求实际移动/输出目录/查询/回滚/保留原件、
  额外字段。若 task.md 的规则未被 `rules` 捕获（例如自定义目录结构），在后续 `plan.json` 手动修正
  或按 task.md 调整 `brief.json.rules` 后重跑 `plan_library.py`。
- 识别元数据表（CSV/JSON/YAML）与管理版本笔记（README/version notes/aliases）；它们也是资料库
  文件（归入 `_admin/`），不是论文。

### Step 1 — 抽取文档文本（PDF/DOCX/TXT…）

```bash
python3 "$SKILL/scripts/extract_docs.py" --input "$I" --work "$W"
```

- `sources.json`：每文件哈希、路由（pdftotext/pypdf/内置…）、页/块 `[bNNNN]`、章节、errors；
  `materials.txt` 可读全文。记录 `ERRORS`（扫描/加密/空文件），后续进入 quarantine 与 recovery。
- 本机无外部 PDF 工具时走内置回退；真实 PDF 提取失败时不要编造文本。

### Step 2 — 提取元数据、别名与版本关系

```bash
python3 "$SKILL/scripts/extract_metadata.py" --input "$I" --work "$W"
```

- `$W/records.json`：每文件 `doc_type`、`version`、`title`、`authors`、`year`、`venue`、`doi`、
  `arxiv_id`、`keywords`、`status`（ok/empty/encrypted/scanned_no_text/corrupt/unreadable/encoding_issue）、
  `recovered_fields`、`fields`（每个字段带 source/confidence/evidence）、`field_conflicts`；
  `relations`（管理笔记声明的 published_version_of/preprint_of/supplement_to/duplicate_of/
  revised_version_of/erratum_for/alias_of，带原文 locator）、`aliases`。
- 读输出中的 `RELATIONS/ALIASES/CONFLICTS`。若管理笔记格式特殊未被识别（例如表格列 "file | relation | parent"），
  在 `$W/relations.json` 手动补关系（保持 `type/source_file/target_file/locator` 字段），重跑 Step 3。
- 检查 `unmatched_metadata`（元数据行未匹配到文件）：可能是别名/拼写差异；修正元数据 `file` 字段
  或在 `records.json` 绑定，否则它进入 `recovery.json` 供人工核对。

### Step 3 — 规划分类、标签、命名、去重与版本归档

```bash
python3 "$SKILL/scripts/plan_library.py" --work "$W"
```

读 `$W/plan.json` 并按 task.md 核对：

- 每个文件的 `role_final`（document / supplement / archived_duplicate / archived_version /
  quarantined / metadata / admin_notes / errata）、`category`、`folder`、`final_path`、`tags`。
- 分类方案是否符合题面（`organize_by=type/year/topic/journal/project` 或自定义 taxonomy）。
- 重复组（sha256）与版本族（canonical + 成员 + supplements + relations）是否符合管理笔记/DOI/标题匹配。
- 文件名是否按模板、缺字段降级（`naming_degraded`）、无非法字符、无重名；归档路径是否在
  `_archive/duplicates|versions/`；隔离是否在 `_quarantine/`；管理/元数据在 `_admin/`。
- 不满意可在 `$W/plan.json` 手工修正（保持 `file_id`/`sha256` 不变），再继续；不要把文档移出
  `_archive` 却不处理 canonical 关系。

### Step 4 — 实际应用（在工作副本上移动；记录可回滚日志）

```bash
python3 "$SKILL/scripts/apply_library.py" --input "$I" --work "$W" --output "$O"
```

- 先把资料库复制到 `$O/library/_inprogress/`，再移动到最终路径；`/input` 只读；不覆盖（重名自动加
  sha 后缀并更新 manifest）；重复/版本/隔离/管理文件全部按 plan 归档/隔离。
- 产出 `$O/library/_journal.json`（逐条 move：original_path/final_path/sha256/理由）、
  `_manifest.json`、`_state.json`、`$O/journal.json`、`$W/index.json`、`$W/manifest.*`。
- 重跑同一计划：`mode=idempotent_noop`（不重复移动）。不同计划：旧 `library/` 移到
  `$O/_superseded/library-<hash>/` 保留，然后重建，不丢旧结果。

### Step 5 — 查询/回答问题

```bash
python3 "$SKILL/scripts/query_library.py" --input "$I" --work "$W" --output "$O"
# 额外问题（task.md 里未被自动解析的）：
python3 "$SKILL/scripts/query_library.py" --work "$W" --output "$O" --query "Which file is the published version of Smith 2023?"
```

- 支持：DOI 查询、重复文件、某工作的 published/preprint 版本、补充材料、隔离/不可读/缺元数据、
  别名解析、按作者/年份/类型/标签/关键词检索、列出全部。
- 答案必须引用最终 manifest 中存在的 file_id/路径；找不到就明确说没有。

### Step 6 — 硬门禁（覆盖/哈希/唯一/来源/可回滚/查询）

```bash
python3 "$SKILL/scripts/verify_library.py" --input "$I" --work "$W" --output "$O"
```

- 必须 `PASS` 才能交付。会拦住：漏文件、`/input` 被改、最终文件缺失/内容变化、重复最终路径、
  非法文件名、重复/版本归档缺失或悬空、canonical 不唯一、元数据无来源、DOI 非法、未隔离的不可读
  文件、日志不可逆（逆序模拟后原路径/哈希不一致）、查询引用不存在的文件。
- 若 `plan.json` 被手工修改且新路径未在日志中，重跑 Step 4（不同计划会把旧工作副本移到 `_superseded`）。

### Step 7 — 回滚（需要时）

```bash
python3 "$SKILL/scripts/rollback.py" --library "$O/library" --output "$O"
```

- 按逆序把 final_path 移回 original_path 并校验 sha256；输出 `_rollback_log.json` /
  `rollback_log.json`；冲突目标不删除、保留并报告。**不要用 `rm` 回滚。**

### Step 8 — 组装交付

```bash
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

- 生成 `result.json`（含 `case_id`、`status`、全部 `output_contract` 字段与 `contract_field_map`）、
  `manifest.json/csv`、`duplicates.json`、`versions.json`、`relations.json`、`aliases.json`、
  `journal.json`、`index.json`、`search_results.json`、`recovery.json`、`library_report.md`、
  `run_notes.json`、`validation.json`；实际整理结果仍在 `$O/library/`。
- 读 `$O/library_report.md` 与 `run_notes.json` 自查：状态未拔高、每个原文件有去向、重复/版本/
  隔离/冲突/未匹配写清、回滚命令可用。

## 输出契约（关键字段）

`result.json`：

| 字段 | 含义 |
|---|---|
| `case_id`、`status`、`summary` | 输入标识、诚实状态、计数（文件/文档/管理/重复归档/版本归档/补充/隔离/查询/关系/别名/冲突） |
| `rules` | 使用的命名模板、分类维度、taxonomy、archive 目录 |
| `manifest`/`records` | 每个文件的 original_path、final_path、sha256、category/doc_type、version、tags、元数据、状态、duplicate_of、family_id、archive_reason、恢复字段、字段冲突、理由 |
| `duplicates` | sha256 重复组、canonical、归档项（绝不删除） |
| `versions` | 版本族：canonical、成员（版本/类型）、supplements、errata、关系；归档策略 |
| `relations`/`aliases` | 管理笔记/元数据声明的版本关系与别名（含原文 locator） |
| `journal` | 操作日志（`journal.json`）与回滚命令 |
| `searches` | 每个查询的 intent、answer、matches、evidence |
| `recovery` | 隔离/不可读文件、已恢复字段、人工跟进、修复动作、未匹配元数据、字段冲突 |
| `index` | 可检索索引（`index.json`） |
| `library` | 工作副本根目录、`input_read_only=true`、apply 模式、哈希一致计数 |
| `validation` | 门禁结果（status/violations/warnings） |
| `files`/`deliverables` | 产物清单与说明 |
| `output_contract`/`contract_field_map` | 原契约与每个字段的落点 |

**状态判定**：门禁 PASS 且所有最终文件存在/哈希一致、无隔离/字段冲突/未匹配元数据 → `ok`；
存在隔离/冲突/未匹配但门禁 PASS（或校验未过）→ `partial`；无输入文件 → `failed`。

## 异常与恢复（必须写清）

| 情况 | 识别 | 处置 |
|---|---|---|
| 空文件/无文本 | `status=empty` / 0 字节 | `_quarantine/<category>/`；从显式 sidecar 恢复字段；人工重导出 |
| 加密 PDF | `/Encrypt` | quarantine/encrypted；不尝试破解；人工解密后重跑 |
| 扫描件无文本层 | PDF 有页但文本 < 40 字 | quarantine/scanned_no_text；如有 sidecar 元数据保留；人工 OCR |
| PDF 损坏/非 PDF | 缺 `%PDF` 头 | quarantine/corrupt；用原件核对 |
| 编码乱码 | 替换字符比例高 | status=encoding_issue；不把乱码当标题；优先 sidecar |
| 元数据缺失 | 字段为 null | 模板降级（unknown-author/nd/untitled/no-doi）并记 `naming_degraded`；不猜 DOI/年份 |
| 元数据冲突 | sidecar vs PDF vs 文本 | 按优先级取值，保留全部候选与 `field_conflicts` |
| 元数据行未匹配到文件 | `unmatched_metadata` | 写入 recovery，人工核对别名/拼写；不静默丢弃 |
| 同名不同内容 | 目标路径已存在 | 不覆盖；追加 `-<sha8>` 并记冲突；重跑幂等 |
| 同名不同版本 | 同一工作多版本 | 归入版本族；published canonical；其余归档 `_archive/versions/` |
| 重复下载 | sha256 相同 | 保留 canonical；副本归档 `_archive/duplicates/` 并记 `duplicate_of` |
| 缺失管理笔记/别名文件 | 无 notes/metadata | 仍按内嵌/文本/文件名提取；无法判定的版本记 `unknown` |
| 损坏/不支持的格式 | 读取异常 | 清单保留；quarantine；不编造分类依据 |
| 查询无匹配 | 没有任何字段命中 | 回答“没有匹配文件”，不编造 |
| 回滚冲突 | 目标已存在不同内容 | 报告冲突并保留双方，不删除；人工处理 |

## 限制（诚实边界）

- 元数据/版本/关系判断依赖输入材料与显式记录；同名不同来源、跨库版本等边界情况需人工复核。
- PDF 文本/内嵌元数据库依赖运行时工具；无文本层/加密 PDF 只做隔离与显式恢复，不做 OCR/破解。
- 分类是规则/关键词驱动；自定义 taxonomy 只做关键词匹配，复杂主题需按 task.md 修正 plan。
- 标签来自关键词/标题/摘要，同义合并是启发式；不发明领域同义词表。
- 查询是确定性检索/意图规则，不做语义嵌入；同义改写可能漏检，用别名/DOI/作者/标题补充。
- 不联网、不修改 /input、不删除文件；对照分数由平台在隐藏案例产生。

## 参考与示例

- `reference/organization_policy.md`（分类/命名模板/降级/重名/标签/去重/版本/归档/回滚规则）
- `reference/metadata_and_recovery.md`（元数据优先级、字段字典、管理笔记关系、不可读处理）
- `reference/query_intents.md`（查询意图与答案格式）、`reference/selfcheck_guide.md`
- `templates/plan.template.json`、`templates/manifest.template.json`、`templates/journal.template.json`
- 合成示例：`examples/synthetic_case/`（9 文件：预印本/正式版/重复副本/综述/补充材料/独立研究/
  空扫描/元数据表/版本笔记 + case/task），`examples/example_output/`（**仅示例**，由 selfcheck 生成；
  实际整理副本在运行时的 `output/library/`）
- 自检：`python3 scripts/selfcheck.py --work /tmp/library-selfcheck`（55 项，含幂等、回滚、4 组负例）
