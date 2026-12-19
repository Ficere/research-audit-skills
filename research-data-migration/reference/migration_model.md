# 迁移模型：目标库、辅助表、事务、恢复与输出契约

## 1. 目标库与辅助表

- 目标库由 `/input` 提供（`*.sqlite/*.sqlite3/*.db`，或 `case.json` 的 `target_db` 等路径提示）。
  表结构与现有数据以真实文件为准：`discover_input.py` 输出表名/列（类型/notnull/默认值/pk）
  与行数，`draft_curation.py` 选记录表（排除名字含 migration/alias/audit/log/checkpoint/conflict
  的辅助表，优先 record/paper/item/article/reference/library/publication/entry/work）。
- 主键列：表主键第一列，否则第一列；记录 canonical_id 写入该列。已有主键被复用/避开。
- 迁移时**只增**辅助表，不改目标表结构（除非目标库不存在，按 curation fields 建最小表）：
  - `migration_log(id INTEGER PK AUTOINCREMENT, ts, canonical_id, action, field, old_value,
    new_value, source, detail)` — 每次 insert/update/fill/conflict_*/noop/source_collected/aliases；
  - `migration_checkpoint(batch_id PK, last_record, ts, status, n_ops)` — 每批提交后写；
  - `migration_conflicts(id, ts, canonical_id, field, existing_value, incoming_value,
    resolved_value, resolution, rule, evidence)` — 目标端冲突；
  - `record_aliases(alias, canonical_id, kind, source, PRIMARY KEY(alias, canonical_id))`
    （仅在目标没有别名表时创建）。
- 注意：`migration_log` 等表与 `migration_log.json` 同名不同物；JSON 是权威日志，DB 表供 SQL
  复核。重复运行时 checkpoint 增删会改变 DB 文件字节，但**目标表内容不变**。

## 2. 事务、失败与续跑

- `--batch-size N`（默认 50）：每 N 条 canonical 操作一个 `BEGIN IMMEDIATE … COMMIT` 事务；
  批次内含记录写入 + 别名写入 + checkpoint 写。
- 任一步异常 → `ROLLBACK` 整批；`transaction_events.json` 追加 `batch_rolled_back`；
  `migration_state.status=partial`，`failed_batch` 含 batch/start/n/error；退出码 2；
  已提交的先前批次保留。
- `--resume`：读 `migration_checkpoint`，跳过 `committed` 的批次（state.counts.checkpoint_skipped++），
  继续后面的批次；全部完成后清除检查点（状态 completed）。
- 成功一次后再次普通运行（不加 `--resume`）：幂等重放，全部值一致 → noop。
- 自测接口：`--simulate-failure-at K` 在全局第 K 个操作前抛出异常（仅用于 selfcheck）。

## 3. 备份与恢复

- 每次实际写入（非 dry-run）前：目标库复制到 `work/backup/<stem>.before-<run_id>.sqlite`；
  `work/restore_points.json` 追加 `{backup, db, created_at, run_id, sha256, rows_before}`。
- `--restore latest` 或 `--restore <run_id|备份路径>`：把备份复制回目标库，校验 sha256，
  写 `work/restore_events.json`；退出码 0（成功）/2（sha 不匹配）/1（找不到）。
- 恢复后 DB 回到备份时状态；如需迁移结果请再次运行 `migrate.py`（幂等、可重放）。
- `--dry-run`：不备份、不写库，只生成 `migration_plan.json` 与 state(status=dry_run)。

## 4. 幂等与冲突

- 插入：主键=canonical_id；存在则走更新路径。
- 更新：仅当字段不同才写；目标端冲突默认保留目标（见 mapping_and_dedupe.md §4）。
- auto_fill：`run_timestamp`/`constant:*`/`source_ids` 只补空列；不覆盖已有时间戳/来源。
- 重复运行：数据不变；状态/日志/事务事件为 append-only 历史（`migration_log.json`、
  `transaction_events.json` 追加；`migration_conflicts.json` 仅当前运行）。

## 5. 输出（/app/output）

| 文件 | 内容 |
|---|---|
| `migration_report.md` | 8 节：来源/映射/身份/迁移与恢复/完整性/冲突/复跑命令/限制 |
| `source_inventory.json` | 每个来源：kind/bytes/sha256/attribution/records_extracted/text_blocks/output_copy |
| `source_files.json` | 来源副本复制结果 + sha 校验 |
| `sources/` | 全部来源副本（`S1_文件名`…） |
| `field_mapping.json` | mapping + auto_fill + 覆盖率 |
| `dedupe_report.json` | 方法、identities、同名不同文献、疑似重复、summary |
| `alias_map.json` | 全部别名（alias, canonical_id, kind） |
| `migration_log.json` / `.csv` | 事件日志（append-only） |
| `change_log.json` | 按 canonical_id 分组的变更 |
| `conflicts.json` | curation 冲突 + migration_conflicts + unresolved/resolved + policy |
| `integrity_report.json` | 前后行数/操作计数/记录数/字段覆盖/6 项检查/预期差异/缺陷/status |
| `recovery_log.json` | 备份、恢复点、恢复事件、事务事件、续跑/恢复命令、政策 |
| `run_notes.json` | status、env、抽取 warnings、limits、未决冲突数 |
| `result.json` | `case_id`、`status`、`summary`、`target`、`sources`、`operations`、`uncertainty`、`limitations`、`run` + 每个 `output_contract` 键 → 相对路径 |

`result.json` 的契约键映射：`assemble_outputs.py` 的 `artifact_for_key()` 按关键词匹配；
`work/contract_overrides.json` 可覆盖（`{"<契约键>": "<输出文件名>"}`）；契约值里带文件名
（如 `"report_x.md"`）时会另存一份该名字的文件并在 result 指向它；完全未知的键写
`<slug>.json` 摘要（case_id/summary/artifacts）保证字段非空且文件存在。

## 6. 状态语义

- `ok`：validation PASS 且 `integrity_report.status=pass`。
- `partial`：任一完整性检查 FAIL、有缺陷或抽取不全；`limitations`/`uncertainty` 写明。
- 永远保留已产出文件，不因部分失败删除结果。
