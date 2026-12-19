# 来源格式、抽取行为与字段映射

## 1. 抽取行为（extract_sources.py）

| 来源类型 | 扩展名 | 记录抽取 | 文档块 |
|---|---|---|---|
| JSON | `.json` | 列表，或 `records/items/results/data/entries/papers/publications/rows/articles/references` 数组，或 id→object 映射 | — |
| JSONL | `.jsonl/.ndjson` | 每行一个对象（坏行跳过并 warning） | — |
| CSV/TSV | `.csv/.tsv` | 首行为表头，其余每行一条记录（自动判断 `,`/`\t`） | — |
| HTML | `.html/.htm` | `<table>` 首个 `<tr>` 为表头；无表格时用 `Key: value` 启发式 | 可见文本按空行分块 `[bNNNN]`，含 `<title>` 与链接 |
| BibTeX | `.bib` | `@type{key, field = {value}}` 每条记录 | — |
| RIS | `.ris` | `TY`…`ER`，标签→值数组 | — |
| PDF | `.pdf` | 每页文本按 `字段: 值` 启发式 | 每页 `[p.N]` 文本 |
| 文本/MD | `.txt/.md` | `字段: 值` 启发式（`Title/Author/Year/DOI/Journal/Date/Abstract/URL` 等键） | 按空行分块 |
| XLSX | `.xlsx` | 每个工作表：首行表头，其余行记录（需 openpyxl；没有则 warning） | — |
| 其他 | — | 仅登记来源与哈希（附件），不抽记录 | — |

- 记录 ID 稳定：`S{来源序号}-{序号:03d}`；每条带 `record_id/source_id/source_path/source_sha256/source_locator`。
- 原始字段名、原值原样保留在 `raw`；改名/归一化只发生在字段映射（`draft_curation.py`）里。
- 抽取后看 `extracted/extraction_report.json`：`warnings`、每来源 `records` 数、`route`（PDF 路线）。

## 2. 字段映射规则（draft_curation.py 的 `field_mapping`）

1. 字段名（小写）与目标列名精确相同 → `exact_column_name`；
2. 命中同义词表 → `synonym:<标准字段>`（目标表有该列直接映射，否则找列名包含该词的列，置信度 medium）；
3. 都不命中 → `unmappable`（保留在来源记录与 provenance，不写目标）；
4. `transform` 由目标列名/类型决定：

| 目标列 | transform | 行为 |
|---|---|---|
| `year` / `pub_year` / `publication_year` | `year_int` | 正则取 `(19|20)\d{2}` 转 int，取不到留空 |
| `date` / `published` / `pub_date` / `issued` | `date_iso` | `YYYY-MM-DD`、`YYYY/MM/DD`、`DD Mon YYYY`、`Mon DD, YYYY`、`YYYY-MM` → 规范 ISO 前缀；失败保留原串 |
| `doi` | `doi_norm` | 去掉 `https://doi.org/`、`doi:` 前缀，取 `10.\d{4,9}/…`，去尾标点，转小写 |
| `pmid` | `pmid_digits` | 取 3–10 位数字 |
| `title` / `article_title` | `whitespace` | 仅合并空白，不改写/不删词 |
| `authors` / `author` / `creator` | `authors_split` | 按 `;` / ` and ` / `|` 拆成 `; ` 连接（不动 `Last, First` 内部逗号） |
| `url` / `link` | `trim` | 去首尾空白 |
| 其他文本 | `trim` | 去首尾空白、合并空白 |
| 数值列（INTEGER/REAL/NUMERIC） | `numeric` | 能转成数值则转，否则保留字符串 |

同义词表（节选，完整见脚本 `SYNONYMS`）：`title`（title/article_title/paper_title/题名/标题）、
`authors`（author/creator/contributors/作者）、`year`（year/pub_year/publication_year/年份）、
`date`（published/pub_date/issued/日期）、`doi`（doi/doi_url）、`pmid`、`pmcid`、`venue`
（journal/venue/source/container_title/期刊/来源）、`abstract`（summary/摘要）、`url`（link/href）、
`volume`、`issue`、`pages`、`publisher`、`keywords`、`language`、`type`、`id`。

不在表内的字段名：Agent 在 `curation.json` 的 `field_mapping` 手动补 `target_field/transform`
（若目标表没有合适列则标 `unmappable` 并说明）。**目标表 NOT NULL 且无默认值的列必须有映射或
`auto_fill`，否则迁移报错。**

## 3. 文本/PDF 来源人工补录

当 `text_records()` 抽不到记录（如叙述性网页、PDF 段落）时：

1. 读 `extracted/documents.json` 的块文本（`block_id` = `bNNNN`，PDF 为 `[p.N]`）；
2. 在 `curation.json` 里补 `records`（新增 canonical 记录）与 `identities`（对应 `record_ids`
   可为 `manual:<slug>`，并设置 `match_basis: ["manual"]` 时需在 `reason` 写依据）；
3. 记录的字段仍按映射写入目标；来源定位写进 `record_locator` 或报告。
   注意：`validate_migration.py` 的 C02 允许 `manual:` 记录 id（不计入提取覆盖），但每条
   提取记录仍须恰好被一个 identity 覆盖。

## 4. 附件/来源副本

无论来源是否可解析，`assemble_outputs.py` 都会把所有来源复制到 `/app/output/sources/`
（`{source_id}_{原文件名}`），写入 `source_inventory.json` 与 `source_files.json`，并校验 sha256。
二进制来源（PDF 等）在运行时可作为产物保留；**提交包 outputs 中只允许文本文件**（本技能包
本身不含任何二进制/来源副本）。
