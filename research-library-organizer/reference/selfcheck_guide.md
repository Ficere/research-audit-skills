# 自检与验收指南

## 1. 合成案例（`examples/synthetic_case/`，9 个输入文件）

| 文件 | 角色 | 预期 |
|---|---|---|
| `paper_final_v3.txt` | 已发表正式版（DOI 10.5555/sleep.2024.001，2024，Journal of Sleep Research） | `articles/Smith-2024-Rhythmic-Light-Sleep-Onset-Randomized-Crossover.txt`；canonical（WF） |
| `Smith2023_preprint.txt` | 预印本（bioRxiv 2023，arXiv 2301.00001） | 归档 `_archive/versions/WF-../…-preprint.txt` |
| `smith_2023_duplicate_copy.txt` | 与预印本 sha256 相同的重复下载 | 归档 `_archive/duplicates/…/…-duplicate.txt`；`duplicate_of`=预印本 |
| `Kim2020_blue-light.txt` | 综述（DOI 10.5555/sleep.2020.043） | `reviews/Kim-2020-Blue-Light-Filters-Insomnia-Meta-Analysis.txt`；标签含 `meta-analysis` |
| `supplementary_table_S1.txt` | 补充材料（父为正式版） | `supplements/Smith-2024-…-Baseline-Characteristics.txt`；关系 `supplement_to` |
| `Jones2021_memory.txt` | 独立研究（DOI 10.5555/sleep.2021.017） | `articles/Jones-2021-Evening-Light-Working-Memory-Young-Adults.txt` |
| `old_scan.txt` | 0 字节空文件（模拟扫描件无文本） | `_quarantine/articles/Brown-1998-Archived-Sleep-Survey-1998.txt`；从 metadata.csv 恢复标题/作者/年份 |
| `metadata.csv` | 元数据目录（来源） | `_admin/metadata.csv`；自身 title/doi 为 null |
| `README_versions.md` | 管理版本笔记（别名/关系） | `_admin/README-versions.md` |

规则来自 `task.md`：模板 `{first_author}-{year}-{short_title}`、按类型分类、8 个问题；
`case.json` 给 `case_id=SELF-LIBRARY-01` 与 `output_contract`。

## 2. 自检命令

```bash
cd batch/harbor_sweep/challenge-666fefb0
PYTHONDONTWRITEBYTECODE=1 python3 outputs/scripts/selfcheck.py --work work/_selfcheck
```

输出应为 `RESULT: PASS (55/55 checks)`，覆盖：

- 发现：9 文件、7 文档 + metadata + admin notes、模板/维度/8 查询解析。
- 元数据：正式版标题/作者/年份/期刊/DOI、预印本版本与 arXiv、空扫描恢复、4 条管理关系、
  sha256 重复、别名、管理/元数据文件无垃圾元数据。
- 计划：分类目录、版本归档、重复归档、补充材料、隔离、管理目录、命名模板、标签规范化与 ≤8。
- 应用：9 个最终文件哈希一致、日志 9 条、`/input` 未改；幂等重跑 no-op；回滚恢复全部原路径+哈希。
- 查询：8 个意图与关键答案（published version/DOI/supplements/duplicates/insomnia/alias/quarantine/list）。
- 门禁/组装：校验 PASS、`status=partial`（有隔离/冲突，诚实）、契约字段、recovery、报告。
- 负例：缺最终文件、最终内容被改、重复最终路径、日志被篡改（不可逆）、空输入 → 全部被拒/诚实失败。

## 3. 验收清单（人工）

- [ ] `manifest.json` 每个输入文件都有记录，original→final 一一对应，sha256 与 `/input` 一致。
- [ ] 没有删除：重复/版本/隔离文件都在 `library/` 内可找到。
- [ ] `_journal.json` 覆盖每个被移动文件；`rollback.py` 能把 `library/` 还原到原布局（可对副本试）。
- [ ] 命名符合 task.md 模板；缺字段的降级有记录；没有非法字符/重名/超长。
- [ ] 分类目录/标签与元数据一致；标签不超过 8 个且已归一。
- [ ] 每个查询答案引自 manifest；不存在的 DOI/文件明说没有。
- [ ] `result.json` 含 `case_id` 与全部 `output_contract` 字段；`status` 没有拔高。
- [ ] 提交包 outputs 只含允许的文本扩展名（.md/.json/.py/.txt/.csv/.svg/.html/.yaml），无二进制/符号链接/缓存。
