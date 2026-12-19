# Library report — SELF-LIBRARY-01

- 生成时间（UTC）：2026-12-19T01:06:17Z
- 状态：`partial`；门禁：`PASS`（passed 6, violations 0）
- 工作副本：`library/`（原 `/input` 只读；`apply_mode=applied`）
- 命名模板：`{first_author}-{year}-{short_title}`；组织方式：`type`；分类词表：preprint, supplement

## 1. 计数

| 项 | 数量 |
|---|---:|
| n_files | 9 |
| n_documents | 7 |
| n_admin | 2 |
| n_archived_duplicates | 1 |
| n_archived_versions | 1 |
| n_supplements | 1 |
| n_quarantined | 1 |
| n_relations | 4 |
| n_aliases | 7 |
| n_queries | 8 |
| n_field_conflicts | 10 |

## 2. 分类 / 命名 / 归档映射

| file_id | 类型 | 版本 | 角色 | 标签 | 原路径 → 最终路径 | 理由 |
|---|---|---|---|---|---|---|
| F01 | journal-article | published | document | evening-light, working-memory, young-adult | `Jones2021_memory.txt` → `articles/Jones-2021-Evening-Light-Working-Memory-Young-Adults.txt` | classified as journal-article by type; named by template |
| F02 | review | published | document | blue-light, insomnia, meta-analysis, filter | `Kim2020_blue-light.txt` → `reviews/Kim-2020-Blue-Light-Filters-Insomnia-Meta-Analysis.txt` | classified as review by type; named by template |
| F03 | admin_notes | admin | admin_notes |  | `README_versions.md` → `_admin/README-versions.md` | admin/metadata file kept for provenance |
| F04 | preprint | preprint | archived_version | rhythmic-light, sleep-onset, pilot | `Smith2023_preprint.txt` → `_archive/versions/WF-03/Smith-2023-Rhythmic-Light-Sleep-Onset-Pilot-preprint.txt` | non-canonical version archived; canonical kept |
| F05 | metadata | admin | metadata |  | `metadata.csv` → `_admin/metadata.csv` | admin/metadata file kept for provenance |
| F06 | journal-article | published | quarantined | sleep-survey, archive | `old_scan.txt` → `_quarantine/articles/Brown-1998-Archived-Sleep-Survey-1998.txt` | unreadable file quarantined with recovered metadata |
| F07 | journal-article | published | document | rhythmic-light, sleep-onset, randomized-trial, circadian | `paper_final_v3.txt` → `articles/Smith-2024-Rhythmic-Light-Sleep-Onset-Randomized-Crossover.txt` | classified as journal-article by type; named by template |
| F08 | preprint | preprint | archived_duplicate | rhythmic-light, sleep-onset, pilot | `smith_2023_duplicate_copy.txt` → `_archive/duplicates/F04-Rhythmic-Light-and-Sleep-Onset-A-Pilot-Study/Smith-2023-Rhythmic-Light-Sleep-Onset-Pilot-duplicate.txt` | exact duplicate archived (never deleted) |
| F09 | supplement | supplement | supplement | baseline-characteristic, supplementary | `supplementary_table_S1.txt` → `supplements/Smith-2024-Supplementary-Table-S1-Baseline-Characteristics.txt` | classified as supplement by type; named by template |

## 3. 重复与版本

- 重复组（sha256）：保留 `F04`；归档 `F08`；来源 ['Smith2023_preprint.txt', 'smith_2023_duplicate_copy.txt']
- 版本族 WF-01：Evening Light and Working Memory in Young Adults；canonical=`F01`；成员：F01(published)
- 版本族 WF-02：Blue Light Filters and Insomnia: A Meta-Analysis；canonical=`F02`；成员：F02(published)
- 版本族 WF-03：Rhythmic Light and Sleep Onset: A Randomized Crossover Trial；canonical=`F07`；成员：F07(published); F04(preprint); F08(preprint)；补充材料：['F09']
- 版本族 WF-04：Archived Sleep Survey 1998；canonical=`F06`；成员：F06(published)

## 4. 查询与答案

- **Which file is the published version of Smith 2023?**（version_query）→ Canonical (published) is F07 -> articles/Smith-2024-Rhythmic-Light-Sleep-Onset-Randomized-Crossover.txt; other versions: F04 (preprint), F08 (preprint); supplements: F09
- **Do we have DOI 10.5555/sleep.2020.043?**（doi_lookup）→ Found 1 file(s) with DOI 10.5555/sleep.2020.043: F02 -> reviews/Kim-2020-Blue-Light-Filters-Insomnia-Meta-Analysis.txt (published)
- **List all supplements.**（supplements）→ 1 supplement file(s): F09 -> supplements/Smith-2024-Supplementary-Table-S1-Baseline-Characteristics.txt
- **Which files are duplicates?**（duplicates）→ 1 duplicate file(s) archived; 1 duplicate group(s): F04 <- F08 (sha256 match)
- **Find studies about insomnia.**（search）→ 1 matching file(s): F02 (Blue Light Filters and Insomnia: A Meta-Analysis, 2020, published)
- **What is the alias publisher_final.pdf?**（alias_lookup）→ Alias 'publisher_final' resolves to F07 -> articles/Smith-2024-Rhythmic-Light-Sleep-Onset-Randomized-Crossover.txt
- **Which files are unreadable or quarantined?**（recovery_status）→ 1 file(s) quarantined/unreadable: F06 (empty, path=_quarantine/articles/Brown-1998-Archived-Sleep-Survey-1998.txt)
- **List all files.**（list）→ 9 files in the library: F01->articles/Jones-2021-Evening-Light-Working-Memory-Young-Adults.txt; F02->reviews/Kim-2020-Blue-Light-Filters-Insomnia-Meta-Analysis.txt; F03->_admin/README-versions.md; F04->_archive/versions/WF-03/Smith-2023-Rhythmic-Light-Sleep-Onset-Pilot-preprint.txt; F05->_admin/metadata.csv; F06->_quarantine/articles/Brown-1998-Archived-Sleep-Survey-1998.txt; F07->articles/Smith-2024-Rhythmic-Light-Sleep-Onset-Randomized-Crossover.txt; F08->_archive/duplicates/F04-Rhythmic-Light-and-Sleep-Onset-A-Pilot-Study/Smith-2023-Rhythmic-Light-Sleep-Onset-Pilot-duplicate.txt; F09->supplements/Smith-2024-Supplementary-Table-S1-Baseline-Characteristics.txt

## 5. 恢复 / 隔离 / 无法读取

- F06 `_quarantine/articles/Brown-1998-Archived-Sleep-Survey-1998.txt` status=empty：quarantined; metadata recovered from explicit sources; manual OCR/re-export recommended before returning to the main library；已恢复字段：title, authors, year, venue, doc_type, version, keywords, abstract, notes；人工跟进：verify recovered metadata against the original

## 6. 回滚

- 每次移动都记在 `library/_journal.json` 与 `journal.json`（original_path、final_path、sha256、理由）。
- 回滚命令：`python3 scripts/rollback.py --library /app/output/library --output /app/output`
- 回滚按逆序把 final_path 移回 original_path 并校验 sha256；不删除文件；冲突目标保留并报告。

## 7. 限制与需人工确认

- 分类/命名基于元数据与规则；无法读文本的扫描/加密 PDF 只按显式 sidecar/管理笔记归类并隔离，不做 OCR 伪造。
- 字段冲突按优先级（显式元数据/管理笔记 > PDF 内嵌 > 首页文本 > 文件名）取值并保留全部冲突来源；本次有字段冲突，见 recovery.json。
- PDF 文本/内嵌元数据提取依赖运行时工具（pdftotext/pypdf/fitz/pdfplumber 或内置回退）；无文本层时标 scanned_no_text。
- 版本判定依据管理笔记/DOI/标题+作者+年份与文本/文件名信号；同一工作的边界情况需人工复核。
- 本 Skill 只在 /app/output 的工作副本上移动，不修改 /input；查询基于最终 manifest，不联网。
- 未做加载/不加载 Skill 的对照分数（由平台产生）。
