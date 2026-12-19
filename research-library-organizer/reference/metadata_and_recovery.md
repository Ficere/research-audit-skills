# 元数据提取、管理笔记与恢复

## 1. 元数据字段与来源优先级

| 字段 | 别名 | 来源优先级（高→低） |
|---|---|---|
| `title` | title/name/paper_title/标题 | 显式元数据/管理笔记 > PDF XMP dc:title > PDF Info.Title > 首页文本 > 文件名 |
| `authors` | authors/author/creator/作者 | 同上；`;`/`and`/`|` 分隔；支持 `Family, Given` 与 `Given Family` |
| `year` | year/date/publication_year/年份 | 元数据 > XMP/Info CreationDate > 首页 "Published/© 2024" > 文件名 4 位年 |
| `venue` | journal/venue/container/publication | 元数据 > 首页文本（Journal of…/Proceedings of…/bioRxiv/arXiv） |
| `doi` | doi/DOI/identifier_doi | 元数据 > XMP prism:doi > 文本/首页 DOI 正则 > 文件名 DOI |
| `arxiv_id` | arxiv/arxiv_id | 元数据 > 文本 `arXiv:数字` / 文件名 |
| `doc_type` | type/doc_type/kind/category/类型 | 元数据 > 文本信号 > 文件名；规范值 journal-article/preprint/supplement/thesis/conference/dataset/review/erratum/book/other |
| `version` | version/status/版本 | 管理笔记关系 > 元数据 > 文本信号 > 文件名；published/accepted/preprint/supplement/revised/erratum/retracted/thesis/conference/dataset/unknown |
| `keywords` | keywords/tags/subjects/关键词 | 元数据 > PDF Info.Keywords；无则从标题/摘要抽词 |
| `abstract` | abstract/summary/摘要 | 元数据 > PDF Subject/XMP description |
| `volume`/`issue`/`pages`/`isbn`/`pmid`/`url`/`language` | 同名/中文 | 元数据优先 |
| `aliases` | aliases/alias/旧名/别名 | 元数据行与管理笔记别名 |
| `retracted` | retracted/is_retracted | 元数据/文本 |
| `project` | project/program | 元数据（用于 project 分类） |

每个字段对象：`{value, source, confidence: high|medium|low, evidence}`；冲突时 `field_conflicts`
保留 chosen + 其他候选与来源；`confidence`：显式元数据高、内嵌/文本中、文件名低。

**不编造**：没有来源的字段 kept null；文件名 `title_hint` 仅作最终低优先级兜底并在
`metadata_origins.filename=true` 下可见；DOI 只取元数据/文本/文件名中真实出现且满足
`10.\d{4,9}/\S+` 的值；不根据标题猜 DOI。

## 2. 显式元数据记录（CSV/JSON/JSONL/YAML）

- 全局文件：`metadata.csv`、`metadata.json`、`records.*`、`catalog.*`、`items.*` 等（文件名含
  metadata/catalog/records/items/library/inventory/manifest/aliases 或内容像记录列表）；
  也识别 `case.json` 里 `metadata_file` 指定的路径。
- 每行/每项通过字段 `file|filename|path|name|文件` 匹配到库文件（文件名、路径、stem、归一化后
  alnum 键），也支持唯一子串匹配；匹配不到 → `recovery.json.unmatched_metadata`（不静默丢弃）。
- CSV 表头别名按上表映射；未知列保留忽略（不臆造）；空字符串视为缺失。
- 每个值记录 `_origin`（如 `metadata.csv#row3`）作为 `source` 与 `evidence`。
- JSON 结构支持：list、`{records|items|files|documents|metadata|entries|library: [...]}`、
  映射 id→dict（id 作为 file 提示）。
- YAML 支持最小子集：`- file: ...` 列表映射、顶层 key: value。

## 3. 管理版本笔记（README/version notes/aliases）

- 行号作为 locator：`README_versions.md#L3`。
- 关系模式（英文/中文）：
  `is the published version of` / `is published as` / `正式版`；`is the preprint of` / `预印本`；
  `is supplementary material for` / `supplement to` / `补充材料`；`is a duplicate download of` /
  `copy of` / `重复`；`is the revised version of` / `修订版`；`is an erratum for` / `correction to` /
  `勘误`；`alias of` / `also known as` / `别名`。
- 别名形式：`Alias: old -> real-file`、`old -> new`、`old = new`、`old is an alias of new`、
  `X (alias of Y)`。左侧不是真实文件时作为别名 token 映射到右侧文件；两侧都是文件时映射 old→new。
- 关系引用的文件按 basename/去扩展名/路径/归一化键解析；引用不到的文件 → 忽略并 warning。
- 关系类型→版本覆盖：`published_version_of`（source=published, target=preprint）、
  `preprint_of`（source=preprint, target=published）、`supplement_to`（source=supplement）、
  `revised_version_of`（source=revised）、`erratum_for`（source=erratum）、`duplicate_of`、
  `alias_of`。覆盖与自动提取冲突时以管理笔记为准并记冲突。

## 4. 不可读 / 隔离 / 恢复

| 状态 | 检测 | 处置 | 恢复来源 |
|---|---|---|---|
| `empty` | 字节 0 或文本无块 | `_quarantine/<category>/` | 显式元数据/管理笔记字段 |
| `scanned_no_text` | PDF 有页但文本 <40 字 | quarantine | 同上；建议 OCR |
| `encrypted` | PDF 字节含 `/Encrypt` | quarantine | 同上；建议解密/重导出 |
| `corrupt` | `.pdf` 不以 `%PDF` 开头 | quarantine | 建议用原件核对 |
| `unreadable` | 解析报错/无块 | quarantine | 同上 |
| `encoding_issue` | 替换字符 `\ufffd` 比例 >5% | 保留但在 recovery 说明 | 优先 sidecar；重编码 |
| `ok` | 可读 | 正常分类 | — |

- `recovered_fields`：从显式来源得到的字段名列表；不把文件名猜测算“恢复”。
- `recovery.json`：`items`（文件/状态/已恢复字段/动作/人工跟进）、`repairs`（重命名/移动/重复归档/
  版本归档/名称降级/父元数据继承）、`unmatched_metadata`、`field_conflicts`。
- 不 OCR 造假、不把加密 PDF 当真文本、不删除隔离文件；用户运行 OCR/解密后重跑本流程即可归位。

## 5. 元数据质量自查

- 每份 document 至少应有 title 或可降级线索；title 过长/明显是乱码/自身 CSV 行 → 置空并 warning。
- DOI 满足 `^10\.\d{4,9}/\S+$`；年份 19xx/20xx；作者数组非空时首作者可解析出姓。
- 管理/元数据文件自身不携带论文元数据（title/doi 为 null），只作为来源。
- 冲突条数写入 `summary.n_field_conflicts`；冲突不是错误，但要保留并可见。
