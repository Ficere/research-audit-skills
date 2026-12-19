# 交付前检查清单

## A. 输入与来源
- [ ] 已完整读 `task.md`，确认本案例要求哪些操作（collect/migrate/identity/alias/
      restoration/recovery/conflict/integrity）与额外契约字段。
- [ ] `discover_input.py` 识别到全部来源（S1..）与目标 SQLite（表/列/主键/行数）。
- [ ] `extraction_report.json` 无未解释 warning；有 warning 时在 `run_notes`/报告说明。
- [ ] 每条源记录有 `source_id/source_path/source_sha256/source_locator`。

## B. 映射与身份
- [ ] `field_mapping.json` 覆盖所有源字段（mapped 或 unmappable），没有映射到不存在的列。
- [ ] 目标 NOT NULL 无默认列全覆盖（映射或 auto_fill）。
- [ ] 每个 identity 的 merge 有共享 DOI/PMID/标题+年份依据；无 `needs_review`。
- [ ] 同名不同文献保持独立；疑似重复仅提示或按依据合并。
- [ ] 同一 DOI/PMID 未被拆成两条；同标题+年份+第一作者未被漏合并。
- [ ] 目标端已有值冲突都体现在 `field_conflicts`（保留默认）或 `migration_conflicts`
      （apply=true / overwrite=true）。

## C. 迁移与恢复
- [ ] `migration_state.status=completed`；`rows_after = rows_before + inserted`。
- [ ] 备份路径存在于 `restore_points.json`；`recovery_log.json` 记录了备份/事务/续跑政策。
- [ ] （若 task.md 要求 restoration/recovery）实际执行过 `--restore` 与/或
      `--resume`，事件记录在 `restore_events.json` / `transaction_events.json`。
- [ ] 重跑幂等（0 insert/update，行数不变）。

## D. 输出与契约
- [ ] `validate_migration.py` 输出 `RESULT: PASS`。
- [ ] `result.json` 含 `case_id` 与全部 `output_contract` 键，值指向真实非空相对路径文件。
- [ ] `migration_report.md` 的数字与 `integrity_report.json` 一致；冲突/缺失/限制如实。
- [ ] `sources/` 来源副本齐全且 sha 与 `source_inventory.json` 一致。
- [ ] 输出目录无临时/调试文件；报告不写账号凭据；`run_notes.status` 与实际情况一致。

## E. 常见 FAIL → 修法
| 检查 | 症状 | 修法 |
|---|---|---|
| C02 | 漏记录/重复引用 | 补/删 identity 的 record_ids |
| C03a/b | 合并无依据 | 拆分 cluster；补 match_basis 依据 |
| C03c | 同标题跨年合并 | 拆分，写 same_name_different_work |
| C03d | 同 DOI 拆分 | 合并 identities + records |
| C03e | 应合并未合并 | 合并（或写 keep_separate 依据） |
| C04b | 映射到不存在列 | 修 target_field |
| C04c | 必需列未覆盖 | 加 mapping 或 auto_fill |
| C05b | 目标库缺记录 | 重跑 migrate（查 state.errors/failed_batch） |
| C06 | 值不符 | 统一 curation 与冲突政策，不要手改输出 |
| C07 | 别名未写/孤儿 | 重跑 migrate；修正 aliases/canonical_id |
| C08 | 冲突未记录/apply 未生效 | 统一 apply/resolved 与 DB 值 |
| C09a-e | 迁移未完成/行数/备份 | re-migrate / --resume / --restore 后重跑 |
