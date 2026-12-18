# 跨库字段映射与规范化（Field mapping）

`normalize.py` 的规范字段与各库来源。字段名不保证统一：脚本按候选路径取值，**任何没取到的字段
进入 `missing[]`；绝不用另一库的语义去填**。输出 `field_mapping.json` 记录同一映射。

## 规范记录（`records.jsonl`）

```
record_uid, db, origin(new|existing_state), schema,
title, doi, pmid, pmcid, arxiv, openalex_id, s2_id,
authors[{family, given, name}], author_names[],
journal, year, date, volume, issue, pages,
type(article|review|preprint|book_chapter|proceedings|dataset|book|erratum|retraction|letter|editorial|comment|other|unknown),
type_raw, abstract, url, publisher, license, cited_by,
source_id, provenance{file, pointer, query, retrieved_at, embedded_queries, db_queries}, missing[]
```

## 逐字段来源

| 规范字段 | Crossref | Europe PMC | PubMed esummary | OpenAlex | Semantic Scholar | arXiv Atom | 通用/CSV |
|---|---|---|---|---|---|---|---|
| title | `title[]`（去 JATS/HTML） | `title` | `title` | `title` / `display_name` | `title` | `title` | title/Title/name |
| doi | `DOI` | `doi` | `articleids[idtype=doi].value` | `doi` / `ids.doi` | `externalIds.DOI` | `arxiv:doi` | DOI/doi |
| pmid | — | `pmid` | `uid` / `articleids[idtype=pubmed]` | `ids.pmid` | `externalIds.PubMed` | — | pmid/PMID |
| pmcid | — | `pmcid` | `articleids[idtype=pmc]` | `ids.pmcid` | `externalIds.PMC` | — | pmcid |
| arxiv | — | — | — | `ids.arxiv` | `externalIds.ArXiv` | `id`（去 `vN`） | arxiv |
| openalex_id | — | — | — | `id`（W 号）/ `ids.openalex` | — | — | openalex_id |
| s2_id | — | — | — | — | `paperId` | — | s2_id/paperId |
| authors | `author[].given/family` | `authorString`/`authorList` | `authors[].name` | `authorships[].author.display_name` | `authors[].name` | `author/name` | authors |
| journal | `container-title[]` | `journalTitle` | `source` | `primary_location.source.display_name` | `journal.name` / `venue` | `journal_ref` | journal/venue |
| year | `issued` / `published(.date-parts)` | `pubYear` / `firstPublicationDate` | `pubdate` / `sortpubdate` | `publication_year` | `year` | `published` | year |
| date | `published` / `issued` | `firstPublicationDate` | `pubdate` | — | — | `published` | date |
| volume/issue/pages | `volume` / `issue` / `page` | `journalVolume` / `journalIssue` / `pageInfo` | `volume` / `issue` / `pages` | `biblio.volume` / `issue` / `first_page+last_page` | `journal.volume` / `journal.pages` | — | volume/issue/pages |
| type | `type` | `pubType` | `pubtype` | `type` | `publicationTypes` | 常量 `preprint` | type |
| abstract | `abstract`（JATS → 纯文本） | `abstractText` | `abstractText`（若在响应中） | `abstract_inverted_index` → 按位置还原 | `abstract` | `summary` | abstract |
| url | `URL` | `fullTextUrlList...url` | — | `primary_location.landing_page_url` | `url` | `id` | url |
| publisher | `publisher` | — | — | `primary_location.source.host_organization_name` | — | — | publisher |
| license | `license[].URL` | `license` | — | `open_access.oa_status` | — | — | license |
| cited_by | `is-referenced-by-count` | `citedByCount` | — | `cited_by_count` | `citationCount` | — | cited_by |
| query | 查询日志按文件 / 响应内嵌 / 该库唯一 query | 同左 | 同左 | 同左 | 同左 | 同左 | 同左 |

## 规范化规则

- **DOI**：去掉 `https://doi.org/`、`doi:` 前缀，转小写，去尾部标点。`doi_all` 保留簇内所有不同 DOI。
- **PMID**：纯数字（4–9 位）。**PMCID**：`PMC` + 数字，大写。**arXiv**：去 `arXiv:` 前缀与 `vN` 版本。
- **OpenAlex id**：`W` + 数字。**S2 id**：`paperId` 原样。
- **标题**：去 HTML/JATS 标签与实体，压缩空白；比较时小写、去重音、`&`→`and`、去标点。
- **作者**：结构化字段优先；`family/given` 从中取；字符串按 `,`/`and`/`;` 拆分，句首/末缩写规则拆分
  （`Smith A` → family `Smith`, given `A`；`van der Berg J` → family `van der Berg`）；按规范化姓名去重。
- **年份**：从日期串取第一个 4 位年份。**页码**：各种破折号统一为 `-`。
- **类型**：`journal-article/research-article/article → article`；`review/review-article/systematic-review → review`；
  `posted-content/preprint → preprint`；`book-chapter/chapter → book_chapter`；`proceedings-article → proceedings`；
  `dataset → dataset`；其余保留 `other`，无值 `unknown`。
- **摘要**：去标签；OpenAlex `abstract_inverted_index` 按位置拼接。
- **缺失 vs 未知**：字段为空 → 记录在 `missing[]`（"该来源未提供"）；类型无法映射 → `unknown`。
- **引用数**：保留各来源原值在 `cited_by`（合并后为 `{db:record_uid: value}`），不求和。

## 非标准响应

若响应包装结构特殊（例如嵌套在 `data.hits.hits[]._source`），`normalize.py` 的通用递归会找"最大记录列表"；
仍解析不到时：把记录整理成 JSON 列表放到 `$W/extra_responses/<db>.json`，并在 `case_brief.overrides.json`
的 `files` 里追加 `{"path": "extra_responses/<db>.json", "kind": "response", "db_hint": "<db>"}`
（注意 `normalize.py` 从 `/input` 读文件；可把整理后的文件放回 `/input` 只读区不可写时，改为在
`$W/case_brief.overrides.json` 中写绝对路径的 `path`，脚本支持绝对路径）。
