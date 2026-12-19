---
name: research-data-collection-migration
description: 跨来源科研资料采集、字段映射、去重/身份解析、事务化迁移到 SQLite 目标库并做迁移前后完整性校验：从浏览器保存页/数据库结果/JSON/CSV/文献库导出/PDF 中抽取记录并保留来源与哈希，建立来源字段→目标字段映射与变换，按 DOI/PMID/标题+年份+第一作者合并去重并记录别名与同名不同文献，默认不覆盖目标端已有值（冲突留证），支持前置备份/恢复、分批事务回滚、检查点续跑与幂等重跑，最后输出迁移报告、字段映射、去重报告、别名表、迁移日志、冲突表、完整性差异与 result.json（含 case_id 与全部 output_contract 字段）。适用于「把这些来源合并进数据库/迁移文献台账/去重并保留来源/核对迁移前后是否丢记录/断点续跑/冲突怎么处理」等请求。
---

# 科研资料收集与迁移：完成操作，也保留过程轨迹

把分散在多个来源（浏览器保存页、数据库检索结果、JSON/CSV 导出、文献库、PDF）的科研记录，
**收拢成一份可核对的目标资料集**：每条记录都能回溯到来源文件和定位；每个字段的映射与变换
有据可查；去重有明确判据并区分精确重复/疑似重复/同名不同文献；写入目标 SQLite 走事务、
可幂等重跑、可从中断处续跑、可回滚到迁移前备份；迁移前后做记录数/字段/关键值/来源副本的
完整性比对，差异分为「预期差异」和「缺陷」；目标端已有值默认不被覆盖，冲突全部留证。

## 何时使用

- 「把这几份来源合并进这个 SQLite 库」「迁移文献/样本/台账」「字段名不一样怎么对上」
- 「去重并保留来源」「同名不同文献别误合并」「迁移日志/审计/可复跑/断点续跑/回滚」
- 「迁移前后有没有丢记录、字段截断、附件/来源丢失」「冲突怎么处理」
- 输入：`/input/case.json`、`/input/task.md`，以及 `/input` 下的来源文件
  （`.html/.htm`、`.json/.jsonl`、`.csv/.tsv`、`.txt/.md`、`.bib/.ris`、`.pdf`、`.xml`、
  `.xlsx`）和**初始 SQLite 目标库**（`*.sqlite/*.sqlite3/*.db`，或 `case.json` 里的路径）。

**不适用**：文献精读、数据分析结论、论文写作；不做与迁移无关的领域扩展；不联网补全元数据
（输入没有的字段写缺失/待确认，不编造）。

## 不可违反的规则（违反即缺陷）

1. **只认输入里的数据**：记录、字段、目标表结构、别名/身份规则都来自 `/input` 的真实文件；
   不按标题补造作者、年份、DOI；来源没有的字段留空/缺失，不编造。
2. **来源可回溯**：每条源记录带 `source_id + source_path + source_sha256 + locator`；
   输出 `sources/` 保留全部来源副本并校验 sha256；报告写清每条来源。
3. **抽取不洗数据**：`extract_sources.py` 保留原始字段名与原值；改名、归一只发生在字段映射
   与 `curation.json` 的变换里，并在 `field_mapping.json` 写清 `transform` 与规则。
4. **映射可审计**：每个源字段都要出现在 `field_mapping`（`mapped` 或 `unmappable`）；
   目标表的 NOT NULL 无默认列必须有映射或 `auto_fill`；目标列不存在不能映射。
5. **去重有判据、不静默合并**：只有共享 DOI / PMID / 归一化标题+年份（及已知第一作者）
   才合并；同标题不同年份/第一作者 → 独立记录（`same_name_different_work`）；
   标题高度相似但没有共享强标识 → `suspected_duplicates` 仅提示、不合并；
   同一 DOI/PMID 不得拆成两条。
6. **默认不覆盖目标端**：目标行已有非空值与来源不同 → 记入 `field_conflicts`（scope=target）
   并**保留目标值**，写入 `migration_conflicts`；只有审阅后设置 `apply=true` 且
   `resolved=<要采用的值>`，或记录 `overwrite=true`，才允许覆盖。覆盖必须留旧值/新值/规则。
7. **事务与恢复**：每批一个事务（`BEGIN IMMEDIATE … COMMIT`），失败整批回滚并记录失败事件；
   写入前备份目标库到 `work/backup/` 并登记 `restore_points.json`；`--restore` 可恢复并校验 sha；
   `--resume` 跳过检查点里已提交的批次；重跑必须幂等（不改数据、不重复行）。
8. **完整性校验先于组装**：`validate_migration.py` 必须 `RESULT: PASS`；
   `assemble_outputs.py` 的完整性检查有 FAIL/缺陷 → 状态写 `partial` 并在 `run_notes.json` /
   `result.json` 如实说明；不得把未做/失败写成通过。
9. **输出契约**：`/app/output/result.json` 必含 `case_id` 与 `output_contract` 每个字段（值为
   相对路径，文件真实存在）；契约字段按 `output_contract` 的键/文件名提示映射到产物，
   不认识的键用 `work/contract_overrides.json`（`{"键": "产物文件名"}`）覆盖。
10. **不预置答案、不提交**：3 个固定案例各自从真实输入跑；`examples/` 只是合成示例。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 目录 | `/skills/weekly-skill`（`SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`、`/input/task.md`、来源文件、初始 SQLite 目标库 |
| 工作目录 | `/app/work` | 输出目录 | `/app/output` |
| 预算 | 64 次模型请求、900 秒、每次 16384 token；先出可交付结果再迭代 |
| 资源限制 | 文本资源 ≤50 文件、单文件 ≤500KB、总计 ≤2MB、无符号链接；脚本仅用 Python 3 标准库 |
| 输出 | `migration_report.md`、`source_inventory.json`、`field_mapping.json`、`dedupe_report.json`、`alias_map.json`、`migration_log.json/.csv`、`change_log.json`、`conflicts.json`、`integrity_report.json`、`recovery_log.json`、`run_notes.json`、`result.json` + `sources/` 来源副本；按契约映射文件名 |
| result.json | 必含 `case_id` + `output_contract` 每个字段（相对路径），另含 `status`、`summary`、`target`、`sources`、`operations`、`uncertainty`、`limitations`、`run` |
| 状态 | `ok`（校验与完整性均通过）｜`partial`（有缺陷/冲突未决/材料不全）；由脚本按实情填写 |

## 工作流（按顺序执行，命令可直接复制）

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
```

### Step 0 — 环境与输入侦察

```bash
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
```

- 记下 `pdf_routes`、`CASE_ID`、`CASE_KEYS`、`OUTPUT_CONTRACT_KEYS`、`TARGET`（库/表/列/主键/
  现有行数）、`SOURCE`（S1.. 路径/类型/字节/sha）、`OPERATIONS_DETECTED`。
- **完整读 `$I/task.md`**：每案可能指定要做的操作（collect/migrate/identity/alias/
  restoration/recovery/conflict）与额外契约字段；记下并在 Step 2 审阅 curation 时体现。
- `$W/case_brief.json` 里 `case_hints` 保留了 `case.json` 的 aliases/identities/conflicts/
  required_operations/mapping 等键，按它核对。

### Step 1 — 抽取全部来源

```bash
python3 "$SKILL/scripts/extract_sources.py" --input "$I" --work "$W"
```

- 产出 `$W/extracted/records.json`（源记录 + 来源哈希/定位）、`documents.json`（PDF/HTML/文本的
  `[bNNNN]` 块文本）、`source_inventory.json`、`extraction_report.json`。
- 结构化来源（JSON/JSONL/CSV/TSV/HTML 表格/BIB/RIS）直接逐条成记录；文本/PDF 用
  `字段: 值` 启发式；不完整时看 `warnings`，按 `reference/source_formats.md` 人工补录或扩展
  解析；**不要**把文档全文当记录。

### Step 2 — 生成并审阅检索/映射/去重草案

```bash
python3 "$SKILL/scripts/draft_curation.py" --work "$W"
```

读 `$W/curation.draft.json`（结构见 `reference/mapping_and_dedupe.md`），**逐项审阅**后另存为
`$W/curation.json`：

1. `target`：`db/table/id_column/alias_table` 是否正确（`existing_pks` 已避开，canonical_id
   会复用目标库已有主键；新记录生成 `R001…` 且不与已有主键冲突）。
2. `field_mapping`：`mapped` 的 `target_field/transform` 是否合理；`unmappable` 是否应改映射
   （同义字段/拆分字段）；目标 NOT NULL 列是否有映射或 `auto_fill`。
3. `identities`：`merge` 是否有共享 DOI/PMID/标题+年份依据；`needs_review` 必须改判；
   `suspected_duplicates` 由 Agent 判断是否合并（合并需写 `decision=merge` + `match_basis`
   含共享强标识，并同步 `records` 的 canonical 分组）；`same_name_different_work` 默认保留独立。
4. `records[].field_conflicts`：
   - `scope=source`（同一规范记录的来源字段冲突）：`resolved` 为选定值、`apply=true`，
     默认规则「出现次数多 → 更长 → 字典序」；如领域规则不同（如以 PubMed 为准）手动改
     `resolved` 并保留 `rule` 说明。
   - `scope=target`（目标库已有值与来源不同）：**默认保留目标值**（`apply=false`）。审阅后
     若要采用来源值，改 `apply=true` 并把 `resolved` 写成来源值（必须与 `fields[field]` 一致）；
     或整条记录 `overwrite=true`。每处覆盖都会进入 `migration_conflicts`。
5. `auto_fill`：`run_timestamp`/`constant:migrated`/`source_ids` 只用于目标列没有来源映射时；
   若目标列有真实来源字段，请改 mapping。
6. `aliases`：每个源记录 `record:<record_id>`、DOI/PMID/标题+年份别名是否齐全。
7. `unresolved`：必须清空或写明原因（未决冲突会被记为 warning 并进入 `uncertainty`）。

> 没有规则强制“草案不可直接用”，但 `validate_migration.py` 会拒绝 `needs_review` 未解决、
> 无依据合并、同标识拆分、映射坏列、未覆盖必需列、未记录的目标冲突。

### Step 3 — 事务化迁移（可先 dry-run）

```bash
python3 "$SKILL/scripts/migrate.py" --work "$W" --dry-run          # 只看计划
python3 "$SKILL/scripts/migrate.py" --work "$W" --batch-size 50     # 正式写入
```

- 产出 `migration_state.json`（run_id/status/backup/counts/rows_before→after/events/errors）、
  `migration_log.json`、`migration_conflicts.json`、`transaction_events.json`、
  `restore_points.json`。
- 中途失败（退出码 2，status=partial）：看 `failed_batch.error`，修 `curation.json` 或目标库
  问题后 `--resume`（已提交批次由 `migration_checkpoint` 跳过）；如需回到迁移前：
  `--restore latest`（或 `--restore <run_id>`）。
- 重跑幂等：未变化字段 noop；别名 `INSERT OR IGNORE`；主键为 canonical_id 不会重复行。

### Step 4 — 校验门禁

```bash
python3 "$SKILL/scripts/validate_migration.py" --work "$W"
```

必须 `RESULT: PASS`。常见 FAIL 与修法：

| 检查 | 含义 | 修法 |
|---|---|---|
| `C02` | 有源记录没进任何 identity / 重复覆盖 | 补 identity 或删除重复引用，保持每条源记录恰好一次 |
| `C03a/b/c` | 合并无依据/无共享标识/同标题跨年误合并 | 拆分 cluster，按强标识重新聚类；同标题不同年份保留独立 |
| `C03d` | 同一 DOI/PMID 被拆到多个 canonical | 合并 identity 并重建 records 分组 |
| `C03e` | 同标题+年份+第一作者分在两条 | 合并（除非有 `same_name_different_work` 的明确理由） |
| `C04a/b/c` | 源字段漏列/映射到不存在列/必需列未覆盖 | 改 `field_mapping`/`auto_fill` |
| `C05b` | 目标库缺规范记录 | 重跑 `migrate.py`（看是否失败/被跳过） |
| `C06` | 字段值与 curation/冲突政策不符 | 改 curation 或目标端；不要手改输出数字 |
| `C07a/b` | 孤儿别名/别名未写入 | 重跑 migrate 写别名；改 aliases |
| `C08` | 冲突处理与记录不符（apply=true 但库里不是 resolved；kept 未记录） | 统一 apply/resolved 与 DB 值 |
| `C09a-e` | 迁移未完成/行数不满足等式/备份缺失/失败批次 | 重新 migrate 或 resume/restore；备份只是 warning |
| `C09h` | 未决（保留目标）冲突（warning） | 属正常；在报告/`uncertainty` 说明，需要时审阅后覆盖 |

### Step 5 — 组装交付

```bash
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

- 先跑校验门禁，失败则拒绝组装（退出码 1）；通过后写全部产物与 `sources/` 副本，并打印
  `CONTRACT: {...}`。
- 契约字段：`output_contract` 的键按语义自动映射（report→`migration_report.md`、
  mapping→`field_mapping.json`、dedupe/identity→`dedupe_report.json`、alias→`alias_map.json`、
  log/changelog→`migration_log.json`/`change_log.json`、conflict→`conflicts.json`、
  integrity/diff/validation→`integrity_report.json`、recover/restore→`recovery_log.json`、
  source/inventory→`source_inventory.json`、result→`result.json`）；文件名提示来自契约值
  （如 `"migration_report": "report_x.md"`）。不认识的键写一个摘要 JSON 并在 result 指过去；
  需要重定向时写 `$W/contract_overrides.json`（`{"key":"artifact.json"}`）。
- 检查：`ls -l "$O"`；`result.json` 含 `case_id` 与全部契约键且指向非空文件；报告中的数字与
  `integrity_report.json` 一致；`sources/` 副本 sha 与 `source_inventory.json` 一致。

### Step 6 — 收尾、异常与降级

| 情况 | 处置 |
|---|---|
| 来源是 PDF | `probe_env` 的 `pdf_routes` 选路（pdftotext/PyMuPDF/pypdf/pdfplumber → 内置回退）；扫描件无文本时写 warning + `missing_info`，不编造记录 |
| 来源是非结构化文本 | `字段: 值` 启发式；不足时把文档块 `[bNNNN]` 作为证据，由 Agent 手工补 `records`/`curation` 并标 locator |
| 某来源解析失败/0 记录 | `extraction_report.json` 记录 warning；`integrity_report` 的 `all_sources_extracted` FAIL → 状态 `partial`；在 limitation 说明 |
| 目标表不存在/无 SQLite 目标 | 按 curation 字段建最小表（`target.db` 不存在时）或报错退出给 `missing_required_columns`；不得臆造 schema 约束 |
| 目标列 NOT NULL 无映射 | `migrate` 报 `missing_required_columns`；补 mapping/auto_fill 再跑 |
| 目标端已有值冲突 | 默认保留目标 + 记 `migration_conflicts`；审阅后 `apply=true/resolved=<来源值>` 或 `overwrite=true` 重跑 |
| 迁移中断/失败 | 批次已回滚；`--resume` 从检查点续跑；必要时 `--restore <run_id|latest>` 回到备份（恢复后需重新 migrate） |
| 同名不同文献/疑似重复 | 不合并；写 `same_name_different_work`/`suspected_duplicates`，报告中标出待人工复核 |
| 没有篇幅/时间做完整流程 | 先完成 抽取→映射→迁移→组装，保住 `result.json` + 报告；缺项写入 `limitations`/`uncertainty` |

### 效率建议（64 请求 / 900 秒内）

- Step 0–1 共 4 条命令各跑一次；`extract_sources` 一次读完全部来源。
- 读 `curation.draft.json`（1 次 read）→ 必要时改少量决策 → 保存 `curation.json`（1 次 write）。
- `migrate` → `validate`（失败按上表修 1–2 次）→ `assemble`；报告/CSV/`result.json` 都由脚本生成，
  不要手写整份报告。
- 时间/请求接近上限时先跑通全链路并保存可交付结果，把未完成部分写进限制/不确定字段。

## 本地自检

```bash
python3 "$SKILL/scripts/selfcheck.py" --work /app/work
```

用自造合成案例（3 个来源 JSON/CSV/HTML、10 条源记录 + 初始 SQLite 目标 3 行）跑通
抽取→映射/去重草案→事务迁移→校验→组装，并测：幂等重跑、恢复指定备份后重迁移、
注入失败批次回滚 + 等待检查点续跑（`--resume`）、5 个负例（丢记录/无依据合并不合标识/
坏映射/库缺行/冲突未记录）。预期 `RESULT: PASS (48/48 checks)`。

## 文件分工

| 路径 | 作用 |
|---|---|
| `scripts/probe_env.py` | 探测 Python/SQLite/PDF 路线与目录 |
| `scripts/discover_input.py` | 发现来源、目标库（表/列/主键/行数）、契约键、操作提示 |
| `scripts/extract_sources.py` | 全来源→记录（带来源/哈希/定位）+ 文档块 + 抽取报告 |
| `scripts/draft_curation.py` | 字段映射（同义词/变换）、身份聚类、目标端冲突、别名、同名/疑似提示 |
| `scripts/migrate.py` | 备份、分批事务、幂等写入、别名、冲突留证、检查点、恢复、失败注入（自测） |
| `scripts/validate_migration.py` | 10 类硬门禁（覆盖/合并依据/映射/DB 行/字段值/别名/冲突/状态） |
| `scripts/assemble_outputs.py` | 校验后组装全部 JSON/MD/CSV、来源副本、契约映射与 `result.json` |
| `scripts/common.py` | 通用 I/O、哈希、规范化、HTML 文本 |
| `scripts/selfcheck.py` | 合成案例端到端 + 恢复/失败续跑/负例 |
| `reference/source_formats.md` | 各来源格式抽取行为、字段映射同义词、文本/PDF 补录方法 |
| `reference/mapping_and_dedupe.md` | `curation.json` 字段、去重/同名/疑似判据、冲突政策 |
| `reference/migration_model.md` | 目标表/辅助表、事务/备份/恢复/检查点/幂等语义、契约与输出字段 |
| `reference/checklist.md` | 交付前检查清单与常见 FAIL 修法 |
| `templates/*.json` | curation / result 骨架 |
| `examples/synthetic_case/` | 合成输入（3 来源 + target_seed.json） |
| `examples/example_output/` | 合成案例运行产物（**示例，不是正式案例答案**） |

## 限制

- 抽取对非结构化文本/PDF 依赖「字段: 值」启发式或外置 PDF 工具；版面复杂的表格/扫描件
  可能需要 Agent 手工补记录（并标来源定位）。
- 身份合并按 DOI/PMID/标题+年份（+第一作者）规则；没有强标识的疑似重复只提示不自动合并，
  仍需人工判断。`pick_value` 的默认冲突规则是统计性的，领域优先级请写进 `curation` 的
  `resolved/rule`。
- 默认保留目标端已有值；若业务要求来源覆盖全部目标值，需显式 `overwrite=true` 并复核
  `migration_conflicts`。
- 目标表结构以初始 SQLite 为准；新增辅助表（日志/检查点/冲突/别名）只增不改目标表结构。
- 不联网、不做与迁移无关的数据分析；文件名/字段名不在同义词表内时由 Agent 在 mapping 里补齐。
