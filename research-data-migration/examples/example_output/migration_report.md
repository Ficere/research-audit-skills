# 科研资料收集与迁移报告

- case_id: `SYN-MIG-001`
- 生成时间: 2026-12-19T01:16:18Z
- 迁移状态: **completed**（dry_run=False）
- 目标: `/Users/dp/Coding/Arena/batch/harbor_sweep/challenge-71c94fb7/work/selfcheck/input/target.sqlite` / 表 `records`

## 1. 来源与归属

| 来源 | 类型 | 字节 | sha256(12) | 记录数 | 输出副本 |
|---|---|---:|---|---:|---|
| S1 sources/source_a_bibliography.json | json | 838 | dfb1d56a40d7 | 3 | sources/S1_source_a_bibliography.json |
| S2 sources/source_b_table.csv | csv | 639 | 1f778d64e339 | 3 | sources/S2_source_b_table.csv |
| S3 sources/source_c_page.html | html | 1264 | 467708e3ac94 | 4 | sources/S3_source_c_page.html |

## 2. 字段映射

| 来源字段 | 目标字段 | 变换 | 状态 | 置信度 |
|---|---|---|---|---|
| Title | title | whitespace | mapped | high |
| Authors | authors | authors_split | mapped | high |
| Year | year | year_int | mapped | high |
| DOI | doi | doi_norm | mapped | high |
| Journal | venue | trim | mapped | high |
| Abstract | abstract | whitespace | mapped | high |
| article_title | title | whitespace | mapped | high |
| creator | authors | authors_split | mapped | high |
| publication_year | year | year_int | mapped | high |
| journal | venue | trim | mapped | high |
| abstract | abstract | whitespace | mapped | high |

自动补齐（目标列无来源字段时）：
- `status` ← constant:migrated（status column without a source field）
- `source` ← source_ids（provenance column without a source field）
- `created_at` ← run_timestamp（audit timestamp column）
- `updated_at` ← run_timestamp（audit timestamp column）

## 3. 身份与去重

| cluster | canonical_id | 源记录 | 依据 | 置信度 | 判定 | 理由 |
|---|---|---|---|---|---|---|
| C1 | R002 | S1-001, S2-001 | doi+title+year | high | merge | same DOI/PMID |
| C2 | R004 | S1-002 | unique | low | single | no duplicate signal |
| C3 | R003 | S1-003, S2-003 | doi+title+year | high | merge | same DOI/PMID |
| C4 | R005 | S2-002, S3-002, S3-003 | doi+title+year | high | merge | same DOI/PMID |
| C5 | R006 | S3-001 | unique | low | single | no duplicate signal |
| C6 | R007 | S3-004 | unique | low | single | no duplicate signal |

同名不同文献（保留为独立记录）：
- S1-001, S2-001, S3-001：records share a title but were not merged (year/author/DOI differ)

疑似重复（未自动合并，待人工复核）：
- R005 ← S3-004 (sim=0.988, Deep learning for protein structure predictions, 2020)
- R007 ← S3-002 (sim=0.988, Deep learning for protein structure prediction, 2020)

## 4. 迁移执行（事务 / 幂等 / 备份 / 恢复）

- 批次：batch_size=50；操作数 6；提交批次 3
- 计数：insert=4 update=1 fill=0 noop=1 conflict_kept=1 conflict_resolved=5 aliases_added=23
- 行数：3 → 7
- 迁移前备份：`/Users/dp/Coding/Arena/batch/harbor_sweep/challenge-71c94fb7/work/selfcheck/work/backup/target.before-20261219T011618114569Z.sqlite`
- 恢复命令：`python3 scripts/migrate.py --work /Users/dp/Coding/Arena/batch/harbor_sweep/challenge-71c94fb7/work/selfcheck/work --restore latest`
- 续跑命令：`python3 scripts/migrate.py --work /Users/dp/Coding/Arena/batch/harbor_sweep/challenge-71c94fb7/work/selfcheck/work --resume`
- 事务事件：
  - batch_committed batch=8596b0bf3f14 n=2 last=R004
  - batch_committed batch=06df115229c0 n=2 last=R005
  - batch_committed batch=173e06dd2d85 n=2 last=R007

## 5. 完整性校验（迁移前后）

| 检查 | 结果 | 说明 |
|---|---|---|
| I01 row_equation | PASS | before=3 + inserted=4 == after=7 |
| I02 all_canonical_records_present | PASS | missing=[] |
| I03 no_orphan_aliases | PASS | orphans=[] |
| I04 no_duplicate_doi_in_target | PASS | duplicate_dois={} |
| I05 source_copies_sha_match | PASS | 3 sources copied |
| I06 all_sources_extracted | PASS | 3/3 sources yielded records |

- 提取源记录 10 → 规范记录 6 → 目标表行 7；唯一 DOI 7
- 字段覆盖：映射 11 / 11 个源字段，不可映射 0
- 预期差异：新增 4 条、更新 1 条、回填字段 0 个、解决冲突 5 个
- 缺陷：无

## 6. 冲突记录

| canonical_id | 字段 | 目标值 | 来源值 | 处理 | 规则 |
|---|---|---|---|---|---|
| R002 | title | Conflicting title from target | Graph Neural Networks for Molecular Property Prediction. | source_wins | record_overwrite |
| R002 | authors | Old, Author | Zhang, Wei; Liu, Yan | source_wins | record_overwrite |
| R002 | year | 2020 | 2022 | source_wins | record_overwrite |
| R002 | venue | Target Journal | Journal of Chemical Information and Modeling | source_wins | record_overwrite |
| R002 | abstract | Existing target abstract | We study message-passing graph neural networks for molecular property prediction. | source_wins | record_overwrite |
| R003 | abstract | Existing abstract | Methods for causal inference in observational data. | kept_target | default_preserve_target |

## 7. 运行命令（可复跑）

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/extract_sources.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/draft_curation.py" --work "$W"
# 审阅 work/curation.draft.json → 保存 work/curation.json
python3 "$SKILL/scripts/migrate.py" --work "$W"
python3 "$SKILL/scripts/validate_migration.py" --work "$W"
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

## 8. 限制与不确定

- 脚本只依据 /input 的真实文件与初始 SQLite 目标；没有联网补充元数据。
- 源记录抽取对非结构化文本使用 '字段: 值' 启发式，抽取不足时见 `extracted/extraction_report.json` 的 warnings，需人工补录或按 reference/source_formats.md 扩展解析。
- 保留目标值的冲突 1 个（见 conflicts.json），需业务方/作者确认后改 curation 的 apply/resolved 再重跑。
- 技能版本 1.0.0；生成于 2026-12-19T01:16:18Z。
