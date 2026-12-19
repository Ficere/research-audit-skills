# 字段字典与抽取规则

## 1. 当前论文引文字段（`citation.json`）

| 字段 | 含义 | 来源优先级（高→低） | 证据形态 |
|---|---|---|---|
| `title` | 论文标题 | JSON-LD `headline`/`name` → `meta[citation_title]` → `meta[dc.title]`/`og:title` → 主区 `h1` → `<title>`（去站点后缀） | `source` + `evidence.quote` + 定位器 |
| `authors` | 作者数组 `{family, given, full}` | 全部 `meta[citation_author]` 聚合 → JSON-LD `author` → `dc.creator`/`meta[author]` → 主区 byline（class 含 author/byline） | 同上；多个 `citation_author` 会合并为一个数组 |
| `journal` | 期刊/会议名 | `citation_journal_title` → `prism.publicationName` → `dc.source` → `citation_conference_title` → JSON-LD `isPartOf.name` | 同上 |
| `year` / `publication_date` | 年 / 原始日期 | `citation_publication_date` → `citation_date` → `prism.publicationDate` → `dc.date` → `article:published_time` → JSON-LD `datePublished` | `year` 为整数并保留 `raw_date` |
| `volume` / `issue` | 卷 / 期 | `citation_volume`/`citation_issue` → `prism.volumeNumber`/`prism.issueNumber` → JSON-LD | 同上 |
| `pages` | 起止页 | `citation_firstpage`+`citation_lastpage` → `prism.startingPage`/`endingPage` | 值为 `"210-224"` |
| `doi` | DOI | `citation_doi` → `prism.doi` → `dc.identifier` → JSON-LD `identifier` → `og:url` 中的 doi.org → 主区文本 DOI 正则 | 附 `checks.syntax_valid`、`checks.checksum` |
| `abstract` | 摘要 | `citation_abstract` → `dc.description` → JSON-LD `abstract` → 主区 `Abstract` 标题后的段落 | 长文本截断保留 |
| `keywords` | 关键词数组 | `citation_keywords`/`keywords`/`dc.subject` → JSON-LD `keywords` | 去重大小写不敏感 |
| `issn`/`pmid`/`pmcid`/`arxiv_id` | 标识 | 对应 `citation_*` meta；arXiv 也扫主区前 20 块 | 无则 `null` |
| `pdf_url`/`url`/`language` | 链接/语言 | `link[rel~=citation_pdf_url]`/`canonical`/`og:url`/`<html lang>` | — |

字段对象结构：

```json
{
  "value": "...",
  "source": "meta[citation_title] | jsonld[0].headline | h1@b0001",
  "confidence": "high | medium | low",
  "evidence": {"locator": "P1:meta[citation_title] | P1:b0001@0-50",
               "quote": "…逐字出现在锚点处…", "source_type": "meta|jsonld|html_block|pdf_block|title_tag|h1",
               "page_id": "P1", "dom_path": "..."},
  "conflicts": [{"value": "...", "source": "...", "evidence": {...}}],
  "conflict_note": "来源不一致时说明按优先级取值"
}
```

## 2. 排除规则（防止把别的文献当成当前论文）

- 参考文献/书目容器：`id`/`class` 含 `references`、`bibliography`、`ref-list`、`citation-list`、
  `literature-cited`、`works-cited`、`参考文献`，或 `<section id="references">`。
- 侧栏/相关推荐/导航/页脚/指标：`aside`、`nav`、`footer`、`role=complementary/navigation/contentinfo`、
  class/id 含 `related`、`recommend*`、`sidebar`、`promo`、`share`、`metrics`、`altmetric`、`toc` 等。
- 若某字段候选文本与任一参考文献条目逐字相同（空白/大小写归一后），丢弃并记入
  `title_checks.excluded_candidates`；校验器会拒绝把参考文献条目作为标题。
- `references` 单独抽取、单独输出，永不回流到 `citation`。

## 3. 人名解析

- `"Family, Given"` → `family=Family, given=Given, full="Given Family"`。
- `"Given Family"` → 最后一个 token 为 family，其余为 given；导出 RIS/BibTeX 用 `family given`。
- 保留 `full` 原文；不猜测 ORCID/机构；JSON-LD 有多语言/多机构时保留 `affiliation`（截断 200 字）。

## 4. DOI 校验

- 语法：`^10\.\d{4,9}/\S+$`；去掉尾部标点。
- 若后缀为 7 位数字 + 校验位（`10.xxxx/xxxxxxxX`），按 mod-11 规则校验并写入
  `checks.checksum = valid|invalid(expected X)|not_applicable`。
- 不联网解析 DOI；解析/元数据核对留给运行时工具，结果如与页面冲突要写 `conflicts`。

## 5. 参考文献条目（`references.json`）

```json
{
  "ref_id": "R001", "index": 1, "raw": "原文条目（保留）",
  "doi": "10.5555/smr.2021.056", "year": 2021,
  "authors": ["Alvarez, J.", "Patel, R."], "title": "...", "journal": "...",
  "volume": "56", "issue": null, "pages": "101-112",
  "parse_style": "author-year | numeric | unknown", "parse_confidence": "medium|low|very_low",
  "unparsed_fields": ["issue"], "source": "P1:references", "locator": "P1:ref#1",
  "dom_path": "...", "provenance": [{"page_id": "P1", "path": "..."}],
  "dedupe_id": "doi:10.5555/smr.2021.056", "duplicate_sources": []
}
```

- 去重键：有 DOI 用 `doi:<lower>`；否则 `title:<归一标题>:<year>`。
- 重复条目不删除：保留在 `entries` 的 `duplicate_sources` + 顶层 `duplicates_merged` 记录
  `{raw, merged_into, match}`。
- `parse_confidence` 规则：DOI+年份都有 → `medium`；只有年份 → `low`；都没有 → `very_low`。
- 结构化字段只作为便利索引；出处以 `raw` 为准。校验器会检查已解析字段是否出现在 `raw` 中。

## 6. 批量引用收集（`citations.json`）

- 所有“文章型”页面（有 `citation_title`/`meta`、article JSON-LD，或 ≥4 块且含 `h1`）各一条记录；
  `citation.json` 是主记录（case 指向的页面优先，其次正文块最多者）。
- 多页面（如详情页 + 参考文献导出页）不混合当前论文字段；各页面独立记录，参考文献跨页合并去重。
