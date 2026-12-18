# 去重、合并、冲突与仲裁规则（Dedup & merge rules）

## 1. 聚类（Union-Find，可解释）

**第一层：标识符精确匹配**（任一相同即合并，记录边 `kind=identifier`）

| 标识符 | 规范化 | 说明 |
|---|---|---|
| DOI | 小写、去 resolver 前缀 | 最可靠；注意 URL 形式 `https://doi.org/10.xxx` |
| PMID | 纯数字 | PubMed/Europe PMC 共有 |
| PMCID | `PMC` + 数字大写 | Europe PMC/OpenAlex/S2 |
| arXiv | 去版本号 | 预印本与正式版可能各有 DOI，可经 arXiv 或标题连接 |
| OpenAlex id | `W\d+` | 同一 OpenAlex 工作 |
| S2 paperId | 原样 | 同论文不同库出现时同一 paperId |

标识符相同但年份/标题/作者不一致（例如 online-first 与 print）仍合并，差异写入 `conflicts`/`title_variants`。

**第二层：标题相似 + 作者/年份支持**（无标识符匹配时才做；有标识符冲突不在此处理）

相似度 `title_sim = 0.55·SequenceMatcher + 0.25·token Jaccard + 0.20·token containment`（对规范化标题）。
作者重叠 = 规范化姓氏集合交集大小。年份差 = |year_a − year_b|。

| 条件 | 动作 |
|---|---|
| `sim ≥ 0.96` 且 `year_diff ≤ 1`（或其一缺年份） | 自动合并 |
| `sim ≥ 0.92` 且（作者重叠 ≥1 或一方无作者）且 `year_diff ≤ 1` | 自动合并 |
| `sim ≥ 0.90` 且作者重叠 ≥2 且 `year_diff = 0` | 自动合并 |
| `0.82 ≤ sim < 0.92` 且 `year_diff ≤ 1`（作者重叠或年份支持） | **不合并**，进 `arbitration_queue.json` |
| 其他 | 保持独立 |

阈值是 `dedupe_merge.py` 顶部常量与 `dedup_report.json.thresholds`；改阈值需同步更新报告。
预筛用标题词倒排 + (第一作者姓氏, 年份) 分块，避免 O(n²) 全比较；实际比较仍逐对计算。

**边界对人工仲裁**：`arbitration_queue.json` 每条给出 a/b 记录 uid、库、标题、作者、年份、
相似度与"是否 DOI 冲突"。人工决定：
- 同一作品 → 在 `$W/arbitration_decisions.json` 写 `{"merge": [["db:00001","db:00042"]]}`
  （或先补 DOI/PMID 到证据里重跑）；在 `search_report.md` 记录决定与依据。
- 不同作品 → 写 `{"keep_separate": [["db:00001","db:00042"]]}`，两簇保留、不合并。
- 没有决定 → 保持不合并并在 `unresolved` 列出（`needs_review=true`）。

## 2. 合并（字段级优先级 + 冲突保留）

**来源优先级**（数值大者优先）：
`publisher(11) > crossref(10) > pubmed(9) = europepmc(9) > openalex(8) > scopus/wos(7) = semantic_scholar(7) > arxiv/doaj/cnki/dblp(6) > existing_state(3)`。
同一优先级按 `db` 字典序、`record_uid` 排序，保证确定性。

| 字段 | 取值规则 | 不一致时 |
|---|---|---|
| title | 最高优先级来源的非空标题 | 其余放 `title_variants`（含库名） |
| authors | 最高优先级的结构化作者表（无则 authorString 解析） | 姓氏完全不相交 → conflict（resolution=保留高优先级） |
| journal | 最高优先级非空值 | 规范化后不同 → conflict（保留所有值） |
| year | 最高优先级年份 | 差值 >1 → conflict；所有来源值在 `year_by_source` |
| volume/issue/pages | 最高优先级非空值 | 不同 → conflict |
| type | 最高优先级非 unknown 的规范类型 | 不同 → conflict（severity=info） |
| abstract | 最长干净摘要；并列取优先级 | 不写冲突（不同库摘要长度不同是正常的）；来源记 `field_sources.abstract` |
| identifiers | 各取一个（最高优先级来源），并集存 `*_all` | 多个不同值 → conflict |
| url / publisher / license | 最高优先级非空值 | 不同 → conflict（若规范化后不同） |
| cited_by | 各来源原值 `{db:record_uid: value}` | 不相加、不比较 |
| field_sources | 每个选中字段记 `{db, record_uid, file, pointer}`（abstract 附 rule） | — |

**确定性**：合并按固定优先级 + 稳定排序；同一输入重复运行输出字节一致；簇 id 按
`(规范化标题, 年, 第一作者, DOI)` 排序生成 `M001…`。

## 3. 增量导入状态（organizer-local incremental import states）

- 文件名/字段含 `existing|import|state|inventory|previous|already|baseline` 的响应按 `existing` 解析，
  记录 `origin=existing_state`，参与同样的聚类与合并。
- `state_status`：
  - `new`：簇里全是本次解析的新记录；
  - `updated`：簇里既有本次新记录也有既有状态记录（新信息合入）；
  - `existing_only`：只在既有状态中出现（仍输出，不删除；`new_unique` 不含它）。
- `dedup_report.state` 与 `coverage_report.totals` 汇总三者数量；`changed` 记录（新增/更新）见合并记录。
- 不要把既有记录重复输出成两条：它们与本次响应共享标识符/标题时会被同一簇吸收。

## 4. 记录级别的不变量

- 每个原始记录恰好属于一个簇；`n_records = Σ 簇大小`；`duplicate_records_removed = 输入数 − 唯一数`。
- 每条合并记录 `provenance` 至少 1 条且有 `db/file/pointer`；多来源时字段级来源必须能解释取值为谁所供。
- 失败文件（`error`/`parse_error`/`missing_file`）不会产生记录，也不会被算成"已覆盖"。
