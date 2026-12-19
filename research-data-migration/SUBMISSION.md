# SUBMISSION — research-data-collection-migration（科研资料收集与迁移）

作品：**research-data-collection-migration**（`SKILL.md` + `scripts/` + `reference/` + `templates/` + `examples/`）
公开链接：https://github.com/Ficere/research-audit-skills/tree/main/research-data-migration

## 好任务

**真实问题**：一个课题组的资料分散在浏览器保存页、数据库检索结果、本地 JSON/CSV 导出、
文献库和内部台账里：字段命名、DOI/日期写法、作者格式、去重口径各不相同。人工复制粘贴
的结果既说不清每条记录来自哪个来源，也说不清哪些字段被错列、截断、覆盖或误合并；迁移到
一半中断只能从头再来；目标库里已有的旧数据被静默覆盖后无法恢复。

**为什么值得做**：科研资料迁移必须满足四件事——**可追溯**（每条记录回到来源文件+哈希+定位）、
**可审计**（字段映射/变换/去重依据/冲突处理全部留痕）、**可恢复**（写前备份、分批事务、
失败回滚、检查点续跑、幂等重跑）、**可核对**（迁移前后记录数/字段/关键值/来源副本逐项比对，
差异分「预期」与「缺陷」）。本 Skill 把“采集 → 字段映射 → 身份/别名 → 事务迁移 →
完整性校验”固化为可重复流程，平台用 3 个固定案例对比基础 Agent 与加载 Skill 的实际结果。

**边界**：不做文献精读、数据分析与论文写作；不联网补元数据（来源没有的字段留空/待确认，
不编造）；不提供预置答案——所有记录、目标表结构、契约字段都从 `/input` 的真实文件读取。

## 好作品

**入口**：`SKILL.md`（合法 `name`/`description` frontmatter；触发条件、10 条不变量、运行契约、
Step 0–6 可复制命令、C01–C10 FAIL 修法表、异常/降级表），读后即可独立照做。

**文件清单**（提交包全部为文本：md/json/py/csv/html，无二进制、无符号链接）：

| 目录 | 内容 |
|---|---|
| `SKILL.md` | 主流程、规则、错误修法、限制 |
| `scripts/probe_env.py` | Python/SQLite/PDF 路线探测（pdftotext/PyMuPDF/pypdf/pdfplumber/内置回退） |
| `scripts/discover_input.py` | 来源清单（类型/字节/sha）、目标 SQLite 表/列/主键/行数、契约键、操作提示 |
| `scripts/extract_sources.py` | JSON/JSONL/CSV/TSV/HTML 表格/BIB/RIS/PDF/文本/XLSX → 带来源与定位的记录 + 文档块 `[bNNNN]` |
| `scripts/draft_curation.py` | 目标表选择、字段映射（同义词+变换 year/date/doi/authors）、身份聚类（DOI/PMID/标题+年份+第一作者）、同名不同文献、疑似重复、来源/目标端冲突、别名 |
| `scripts/migrate.py` | 写前备份、分批事务（BEGIN IMMEDIATE…COMMIT）、幂等 upsert、别名、默认保留目标值+冲突留证、失败整批回滚、检查点、`--resume`、`--restore`、`--dry-run` |
| `scripts/validate_migration.py` | C01–C10 硬门禁：身份覆盖/合并依据/同标识不拆分/映射/必需列/DB 行/字段值/别名/冲突记录/行数等式 |
| `scripts/assemble_outputs.py` | 校验通过后组装报告、映射、去重、别名、日志、冲突、完整性、恢复记录、run_notes、`result.json` + `sources/` 副本；按 `output_contract` 映射文件名 |
| `scripts/common.py` | 通用 I/O、哈希、规范化、HTML 文本 |
| `scripts/selfcheck.py` | 合成案例端到端 + 幂等 + 恢复 + 失败回滚/续跑 + 5 个负例 |
| `reference/*.md` | 来源格式与映射同义词表、`curation.json` 与去重/冲突政策、迁移/恢复/契约模型、交付清单 |
| `templates/*.json` | curation / result 骨架 |
| `examples/synthetic_case/` | 自造 3 来源（JSON/CSV/HTML，10 条记录）+ `target_seed.json`（运行时建 SQLite） |
| `examples/example_output/` | 合成案例运行产物（**示例**，非正式案例答案） |

**关键设计（针对评分点）**：

- **闭环**：采集（保留来源副本与哈希）→ 映射（每个源字段 mapped/unmappable，变换可查）→
  去重/身份（强标识才合并，同名/疑似不静默合并）→ 迁移（事务、幂等、冲突政策、备份/恢复/
  续跑）→ 完整性（6 项检查 + 预期差异/缺陷）。每个环节都有 JSON+CSV/MD 产物可独立复核。
- **默认不覆盖**：目标端已有值冲突保留目标并记录；要覆盖必须审阅后 `apply=true/resolved`
  或 `overwrite=true`，旧值/新值/规则/证据进 `migration_conflicts.json`。
- **可恢复**：每批事务失败整体回滚；`migration_checkpoint` 让 `--resume` 跳过已提交批次；
  `restore_points.json` + `--restore <run_id|latest>` 校验 sha 恢复；重复运行不改数据。
- **异常诚实**：抽取失败/PDF 无文本/必需列未覆盖/来源 0 记录都写 warning 或 `partial`，不编造。

**最小调用示例**（合成输入，非正式案例）：

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/extract_sources.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/draft_curation.py" --work "$W"
# 审阅 $W/curation.draft.json → 保存 $W/curation.json
python3 "$SKILL/scripts/migrate.py" --work "$W" --batch-size 50
python3 "$SKILL/scripts/validate_migration.py" --work "$W"
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

复现：`python3 scripts/selfcheck.py --work work` → `RESULT: PASS (48/48 checks)`。

**适用条件**：`/input` 下有可解析的来源文件（或可登记为附件的来源）+ 一个初始 SQLite 目标
（或 `case.json` 指定路径）；来源 schema 不固定，由 `draft_curation.py` + Agent 审阅映射到
`curation.json`；脚本仅用 Python 3 标准库。

## 好效果

**本地真实执行证据（合成自备案例，不涉及任何隐藏/正式案例）**：

1. `python3 outputs/scripts/selfcheck.py --work work` → **`RESULT: PASS (48/48 checks)`**。
   合成案例：3 个来源（JSON 3 条 / CSV 3 条 / HTML 4 条 = 10 条源记录）+ 初始 SQLite 目标
   `records` 表 3 行种子（其中 R002 与来源 A1 同 DOI 但字段不同；R003 的 abstract 与来源冲突）。
2. 抽取：10 条记录全部带来源/哈希/定位；HTML 文档块可用；`article_title→title`、
   `DOI→doi(doi_norm)` 等同义映射自动给出。
3. 去重：6 个 canonical 分组——A1+B1 按 DOI 并入已有目标 R002；A3+B3 按 DOI 并入 R003；
   B2+C2+C3（同 DOI、标题不同）并入 R005；同标题不同年份的 C1 独立；不同 DOI 的近重复标题
   C4 独立并标 `suspected_duplicates`；`same_name_different_work` 记录 1 组。
4. 迁移：batch-size 2、6 条操作分 3 批；**3→7 行**（4 insert + 1 update + 1 conflict_kept +
   5 conflict_resolved（R002 overwrite=true））；R003 的 abstract 保留目标值并进入
   `migration_conflicts`；别名（record/doi/titleyear）写入 `record_aliases`。
5. 校验/组装：`validate_migration.py` PASS；`result.json` 含 `case_id=SYN-MIG-001` 与 9 个
   契约键且都指向真实文件；`integrity_report` status=pass（6 项检查）；3 个来源副本 sha 一致。
6. **幂等**：重跑 migrate → 0 insert / 0 update / 行数 7 不变、目标表内容逐行一致。
7. **恢复**：`--restore <first_run_id>` 回到迁移前备份（3 行）并校验 sha；再次 migrate 回到
   7 行；validate 仍 PASS。
8. **失败回滚 + 续跑**：`--simulate-failure-at 3 --batch-size 2` → 第 2 批整体回滚（行数 4 =
   3 种子 + 1 insert），状态 partial、退出码 2；`--resume` 跳过已提交批（checkpoint_skipped=1）
   完成到 7 行；validate PASS；`transaction_events.json` 保留 `batch_rolled_back`。
9. **5 个负例全部被拒**：漏记录 → C02；把不同 DOI 记录硬并入同组 → C03b；映射到不存在列 →
   C04b；目标库删行 → C05b；冲突 apply 值与库不符 → C08。

**尚未验证 / 限制（如实说明）**：

- 未在平台 3 个固定隐藏案例上运行，**没有平台分数**；未做本地“基础 Agent vs Skill Agent”
  对照——由平台在固定案例 × 3 次重复上产生；本包提供可复跑流程、合成自检与可复算的校验。
- 隐藏案例的来源格式/目标 schema/字段命名未知：`draft_curation.py` 是容错草案，Agent 需按
  `reference/comments` 审阅 `curation.json`；文本/PDF 的 `字段: 值` 启发式可能漏抽取，需按
  `reference/source_formats.md` 手工补录并标来源定位。
- 去重判据是确定性规则（DOI/PMID/标题+年份+第一作者）；无语义相似度模型，疑似重复只提示；
  合并决策仍需人工/Agent 判断。
- 冲突默认保留目标值；若业务要求来源覆盖，需显式 `overwrite/apply` 并复核
  `migration_conflicts`。
- 本文件与示例输出不含任何隐藏案例内容或 benchmark 分数。
