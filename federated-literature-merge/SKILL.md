---
name: federated-literature-merge
description: 多数据库联合检索与合并：读取 Crossref / Europe PMC / PubMed / OpenAlex / Semantic Scholar / arXiv 等库的响应（或已保存的检索结果、增量导入状态），做跨库字段归一、可解释的去重、按来源优先级的字段合并与冲突消解、覆盖/遗漏比较和逐条来源回溯，并明确报告失败库与缺口。适用于多库联合检索、文献去重合并、题录字段标准化、检索结果覆盖比较、增量导入合并、reference graph 覆盖审计；当任务要求"每条记录可回溯到库与原始响应、不静默掉数据"时使用。
---

# 多数据库联合检索：归并成一份可核对、不重复、来源可追溯的记录集

输入是一个研究问题/检索任务 + 多个数据库的响应（真实响应快照、检索结果文件、或组织方本地的
增量导入状态），输出是一份**去重合并后的结果集**、**逐条来源回溯**、**重复判定依据**、
**字段冲突与消解**、**覆盖与遗漏说明**，以及**失败降级记录**。核心不是"多发几次请求"，而是把
"库 → 请求 → 原始响应 → 字段映射 → 去重 → 合并"整条链路做成可复核、可复跑的确定性流程。

本 Skill 的链条：**范围发现 → 响应解析与字段归一 → 查询编排核对 → 标识符+模糊去重 →
字段合并与冲突消解 → 覆盖/遗漏/失败报告 → 合同产物**。

## 何时使用

触发示例：「把这些 Crossref/Europe PMC/PubMed/OpenAlex 的响应合并成一份不重复的文献表」
「同一篇论文在三个库里写法不同，去重并保留每条字段来自哪个库」「做多库联合检索，说明哪些库/字段
没覆盖到」「合并增量导入的文献集，标出新增/更新/已存在」「compare coverage across databases and
produce a deduplicated merged record set with provenance」。

反例（不要用本 Skill）：只查一个库并直接给清单（用学术文献检索类 Skill）；只按关键词排序
（本 Skill 不负责排序/相关性打分，只负责合并与覆盖）；只读单篇论文全文；绕过服务限制/未授权抓取。

## 不变量（任何一步都不能破）

1. **不补造记录**：只使用 `/input` 提供的响应/导入状态；不虚构论文、DOI、作者、年份；失败的库
   写成失败，不补出"看起来合理"的条目。
2. **不静默丢数据**：每个解析到的原始记录都必须进入某个合并簇（或被明确记录为无法解析/跳过及原因）；
   空响应、限流、解析失败进入 `failed_sources` / `missing_dbs`，不当作"0 条结果"糊弄过去。
3. **合并可解释**：自动合并只基于两类依据——(a) 相同标识符（DOI/PMID/PMCID/arXiv/OpenAlex/S2 任一），
   或 (b) 标题相似度 ≥ 阈值且作者/年份支持；**模糊边界对不自动合并**，进 `arbitration_queue.json`
   等人工决定。每条边记录"凭什么"（`merge_reasons`）。
4. **字段来源可追溯**：每个选中字段记录来源库、记录、文件与 JSON 指针（`field_sources`）；
   每个合并记录保留全部成员来源（`provenance`）；冲突保留所有值 + 取值规则（`conflicts`）。
5. **缺失 ≠ 未知 ≠ 没有**：某库没给某字段 → 该记录 `missing` 里列出，覆盖报告里统计；不填假值。
   不同库的引用数不可相加/对比，保留为 per-source `cited_by`。
6. **不越权/不存凭据**：只用运行时授权的访问与提供的响应；输出里不放账号、Cookie、API Key；
   不做未授权数据汇总。
7. **诚实声明范围**：覆盖只在提供的响应/导入文件范围内计算；不声称"已覆盖全网/最新/完整"，
   没有实时检索就不说实时检索。

## 运行契约（以 `/input/case.json` 与 `/input/task.md` 为准）

- 输入：`/input/case.json`（`case_id`、`task_instruction`、`output_contract`、研究问题、库清单、
  约束等，字段名可能不同）、`/input/task.md`、以及材料文件：
  - 各库响应（json / jsonl / xml / csv）：Crossref `message.items[]`、Europe PMC `resultList.result[]`、
    PubMed esummary `result.uids/result[uid]`、OpenAlex `results[]`、Semantic Scholar `data[]`、
    arXiv Atom、或任意"记录列表"；
  - 已有的增量导入状态/既有记录（文件名或字段含 existing/import/state 等）；
  - 查询日志/请求记录（queries/search_log/request_log 等）；
  - 保留的 reference graph / seed 文献列表（references/nodes/edges 等）。
  **先实际读文件，不按文件名猜内容；字段名不统一。**
- 输出：`/app/output/`；`result.json` 必须含 `case_id` + `output_contract` 的每个字段；字段值为
  对应产物的相对路径（见 `reference/output_contract.md`）。
- 工作目录：`/app/work`；Skill 目录：`/skills/weekly-skill`。
- 资源：Python 3 标准库即可；≤50 个 UTF-8 文本文件、单文件 ≤500KB、总计 ≤2MB；不放二进制/凭据。
- 预算：64 次模型请求 / 900 秒 / 每次响应 16384 tokens；**先保存一版可用的合并结果，再迭代**。

## 工作流（按顺序执行，不要跳步）

设 `SKILL=/skills/weekly-skill`、`W=/app/work`、`O=/app/output`。

### Step 0 — 侦察环境

```bash
mkdir -p "$W" "$O"
python3 "$SKILL/scripts/probe_env.py" --input /input --output "$O" --work "$W"
```

确认 `/input` 文件清单、Python 能力。**然后亲自通读 `/input/case.json` 和 `/input/task.md`**，
记下：研究问题、要求的库集合、输出字段（`output_contract`）、每库/总记录上限、年份/语言/文献类型
约束、是否提供既有导入状态或 reference graph。

### Step 1 — 发现契约与文件分类

```bash
python3 "$SKILL/scripts/read_case.py" --input /input --work "$W"
```

输出 `case_brief.json`：`case_id`、`output_contract`、`research_question`、`databases[]`、
`constraints`、`files[]`（每文件分类为 `response | existing | query_log | references | text | brief`）、
`assumptions`。脚本用文件名+内容形状做分类；若分错（例如某个响应被当成查询日志），
在 `$W/case_brief.overrides.json` 里改 `files` 的 `kind`/`db_hint`，或直接把该文件重命名（只改副本）
后重跑。**以你读到的真实内容为准。**

### Step 2 — 解析响应 → 规范记录（字段归一）

```bash
python3 "$SKILL/scripts/normalize.py" --input /input --brief "$W/case_brief.json" --work "$W"
```

输出 `records.jsonl`（每条：`record_uid, db, origin, title, doi, pmid, pmcid, arxiv, openalex_id,
s2_id, authors[{family,given,name}], author_names, journal, year, date, volume, issue, pages, type,
abstract, url, publisher, license, cited_by, source_id, provenance{file,pointer,query,row}, missing[]`）
与 `parse_report.json`（每文件 `status=ok|empty|error|parse_error|skipped`、`schema`、`db`、记录数、
错误原因；`query_log` 与 `query_by_db`；`failed_files`）。

- 自动识别 Crossref / Europe PMC / PubMed esummary / OpenAlex（含 `abstract_inverted_index` 还原）/
  Semantic Scholar / arXiv Atom / JSONL 分页 / CSV / 任意记录列表。
- 限流/错误载荷（`error`、HTTP 4xx/5xx、`rate limit` 等）→ 文件状态 `error`，不产出假记录。
- 查询来源：优先 `query_log` 里按文件对应的 query；其次响应内嵌 query；再次该库的唯一 query。
  拿不到就留空（`query: ""`），**不编造**。
- 原文件里的既有记录（`existing_state`）也解析进同一 `records.jsonl`，`origin=existing_state`，
  用于增量合并（新增/更新/已存在）。
- 检查 `parse_report.json`：若某库的 `status=ok` 但记录数明显不对（例如少解析了一个列表层级），
  打开原响应看结构，必要时用 `--debug` 思路在 issue 中记录并手工把响应整理为 JSON 列表放进
  `$W/extra_responses/`（用 `case_brief.overrides.json` 的 `files` 追加）。**不要跳过校验。**

### Step 3 — 查询编排核对（per-db query plan）

```bash
python3 "$SKILL/scripts/plan_queries.py" --input /input --brief "$W/case_brief.json" --work "$W"
```

输出 `query_plan.json`：每个库的检索式（按该库语法：Crossref `query.bibliographic`、Europe PMC
`TITLE_ABS`/`FIRST_PDATE`、PubMed `[Title/Abstract]`、OpenAlex `title_and_abstract.search`、
Semantic Scholar `year/fields`、arXiv `search_query`）、概念→同义词组、配额/分页、3 轮规划与停止规则。

- **有存储响应时**：`execution_mode=stored_responses`；计划用于核对"这些响应应该由什么查询产生"，
  与 `query_log.json` 对照；**不声称执行过计划中的实时查询**。
- **无存储响应、需要实时检索时**：`execution_mode=live_retrieval_required`；用运行时可用的
  浏览器/HTTP 工具按计划执行（必要时换成等价查询），把每个请求的 URL/查询式、时间、响应或错误
  原样存到 `$W/live/<db>_<n>.json`（并写 `queries.json`），再重跑 Step 2；失败也要记请求。
  超出授权/额度/网络不可用时如实写进 `limitations.md`，不编造结果。
- 研究问题含多个概念时，AND 连接概念、OR 连接同义词；召回不足再按 `rounds` 放宽，别把同一条
  查询机械复制到所有库（各库语法/字段不同）。

### Step 4 — 去重与合并（本 Skill 的核心）

```bash
python3 "$SKILL/scripts/dedupe_merge.py" --input /input --brief "$W/case_brief.json" --work "$W"
```

输出：

| 文件 | 内容 |
|---|---|
| `merged_records.json` | 每个唯一作品一条：合并字段、`sources`、`field_sources`、`provenance`、`merge_reasons`、`conflicts`、`merge_type`、`state_status`、`member_uids` |
| `dedup_report.json` | 输入/唯一/重复数、簇大小分布、标识符合并 vs 模糊合并、冲突计数、阈值与规则、状态统计 |
| `arbitration_queue.json` | **未自动合并**的边界对（标题相似度 0.82–0.92 且有作者/年份支持）：待人工判定 |
| `conflicts.json` | 每个字段冲突的值（含库/记录）与消解规则 |
| `coverage_report.json/.md` | 每库/每字段覆盖、重叠矩阵、仅单库作品、失败/缺失库、reference graph 覆盖 |
| `provenance.json` | cluster → 成员（db/file/pointer/query）→ 字段来源 → 合并理由 |
| `query_log.json` | 每库查询与记录数、`execution_mode` |

**去重规则（可解释、确定性）**：
1. **标识符优先**：DOI / PMID / PMCID / arXiv / OpenAlex id / Semantic Scholar paperId 任一相同 → 合并。
2. **标题+作者+年份**：`title_sim ≥ 0.92` 且（作者姓氏重叠 ≥1 或一方无作者）且年份差 ≤1 → 合并；
   `title_sim ≥ 0.96` 且年份差 ≤1 → 合并；`title_sim ≥ 0.90` 且作者重叠 ≥2 且同年 → 合并。
3. **边界对**：`0.82 ≤ title_sim < 0.92` 且有作者或年份支持 → 进 `arbitration_queue.json`，**不合并**；
   由人工决定：在 `$W/arbitration_decisions.json` 写 `{"merge": [["M001","M002"]]}` 后按
   `annotate` 流程手工处理（或在复核后把两簇的标识符补齐再重跑）。没有人工决定就不合并。

**合并规则**：
- 优先级：`publisher/crossref > pubmed/europepmc > openalex > semantic_scholar > arxiv > 其他 > existing_state`。
  （各库强项不同：Crossref 题录/期刊全称、PubMed/Europe PMC 有 PMID/PMCID、Europe PMC 摘要、
  OpenAlex 摘要与开放获取信息；不要用一个库的缺失覆盖另一个库的可用值。）
- 标题：取最高优先级来源的标题，其余规范化变体放 `title_variants`（不丢）。
- 作者：取最高优先级的结构化作者表；姓氏不一致时写 conflict；作者字符串解析为 `family/given`。
- 期刊/卷/期/页：按优先级取非空值，不一致写 conflict（保留全部值）。
- 年份：按优先级取值；所有来源年份放 `year_by_source`；差 >1 年写 conflict。
- 摘要：取**最长且干净**的一条；类型：按规范词表映射（article/review/preprint/book_chapter/...）。
- 标识符：取并集；不同来源的 DOI 不同 → conflict，所有值进 `doi_all`。
- 引用数：按来源保留 `cited_by`，**不相加**。
- 每条记录标 `state_status`：`new`（全新）/`updated`（与既有状态合并）/`existing_only`（只在既有状态里）。

**冲突与仲裁的处置**：不要为了"干净"静默选一个值——`conflicts.json` 要保留所有候选值与取值规则；
`arbitration_queue.json` 要在 `search_report.md` / `result.json.unresolved` 里点名，标 `needs_review`。
若人工给了决定（`$W/arbitration_decisions.json`，格式 `{"merge": [["record_uid_a","record_uid_b"]]}`），
可在 `dedupe_merge.py` 后手工把对应簇合并，或使用 `--auto-merge-review`（仅在明确记录"已人工确认"时用）。

### Step 5 — 检查覆盖、遗漏与降级

打开 `coverage_report.md` 与 `parse_report.json` 逐项确认：

- **每库**：解析到多少记录、参与多少唯一作品、单库独有作品有哪些（可能被其他库漏收）；
- **字段覆盖**：哪些关键字段（DOI/PMID/摘要/作者/年份/期刊）在合并后仍有缺失、由哪个库提供；
- **重叠矩阵**：库间重复程度，重复率过高/过低是否合理；
- **失败/缺失库**：`failed_sources`、`missing_dbs`（例如限流/空响应/解析失败）——在报告里明确写出，
  不要把它写成"该库无结果"；如能重试（额度允许），重试并把新响应放进 `/input` 追加文件后重跑；
- **reference graph 覆盖**：`reference_coverage` 给出保留的 seed/关键文献是否被命中、漏了哪些
  （`missed` 列表 + 最佳候选），据此决定是否补一轮查询；
- **仅单库收录**：单库独有作品清单是"覆盖盲区"的证据，不是噪声；不要为了数量删掉它们。

### Step 6 — 组装交付物（门禁）

```bash
python3 "$SKILL/scripts/assemble.py" --input /input --work "$W" --output "$O"
```

写出：`merged_records.json/.csv`、`provenance.json/.md`、`dedup_report.json/.md`、
`arbitration_queue.json`、`coverage_report.json/.md`、`conflicts.json`、`query_log.json`、
`query_plan.json`、`search_plan.md`、`db_config.json`、`field_mapping.json`、`search_report.md`、
`limitations.md`、`contract_fields/<字段>.json` 与 `result.json`。

- 看到 `RESULT: PASS` 或 `RESULT: PASS (with gaps: see limitations.md / coverage_report.md)` 才完成；
  `status` 为 `ok`（无失败源）或 `partial`（有失败/缺失库，但合并结果仍可用）。
- `result.json` 必须含 `case_id` 与 `output_contract` **每个字段**（值为相对产物路径）；
  同时给出 `artifacts`、`summary`、`degraded`、`needs_review`、`unresolved`、`limitations`。
- 若 `RESULT: FAIL`：通常是没有任何可解析记录或解析全部失败——回到 Step 2 查 `parse_report.json`。

### Step 7 — 收尾

- `ls -l "$O"` 对照 `output_contract` 逐字段确认；不要放凭据、原始响应大文件或无关杂物。
- 不要提交/上传；只交 `/app/output`。
- 任何没做到/失败/未确认的内容写进 `limitations.md` 与 `result.json.unresolved`，不假装完成。

## 字段归一映射（速查）

详见 `reference/field_mapping.md` 与输出的 `field_mapping.json`。

| 规范字段 | Crossref | Europe PMC | PubMed | OpenAlex | Semantic Scholar | arXiv |
|---|---|---|---|---|---|---|
| doi | `DOI` | `doi` | `articleids[idtype=doi].value` | `doi`/`ids.doi` | `externalIds.DOI` | `arxiv:doi` |
| pmid | — | `pmid` | `uid`/`articleids` | `ids.pmid` | `externalIds.PubMed` | — |
| title | `title[]` | `title` | `title` | `title`/`display_name` | `title` | `title` |
| authors | `author[].given/family` | `authorString` | `authors[].name` | `authorships[].author.display_name` | `authors[].name` | `author/name` |
| journal | `container-title[]` | `journalTitle` | `source` | `primary_location.source.display_name` | `journal.name`/`venue` | `journal_ref` |
| year | `issued/published.date-parts` | `pubYear`/`firstPublicationDate` | `pubdate` | `publication_year` | `year` | `published` |
| vol/issue/pages | `volume/issue/page` | `journalVolume/journalIssue/pageInfo` | `volume/issue/pages` | `biblio.*` | `journal.volume/pages` | — |
| type | `type` | `pubType` | `pubtype` | `type` | `publicationTypes` | constant `preprint` |
| abstract | `abstract` (JATS) | `abstractText` | efetch/`abstractText` | `abstract_inverted_index` | `abstract` | `summary` |
| cited_by | `is-referenced-by-count` | `citedByCount` | — | `cited_by_count` | `citationCount` | — |

## 常见坑（真实失败模式）

1. **把"每库都查过"当成"合并好了"**：不去重 → 同一篇 4 条；不保留字段来源 → 说不清哪库覆盖了哪个字段。
2. **只按 DOI 去重**：缺 DOI 的 PubMed/EPMC 记录、预印本/正式版、DOI 大小写/前缀写成 URL → 漏合并或错合并；
   反过来只看标题 → 把不同研究合并。用"标识符优先 + 标题/作者/年份"并保留仲裁队列。
3. **标题相同就合并**：同一标题的评论/勘误/不同年份会议版；至少要有作者或年份支持；边界对进人工队列。
4. **冲突静默选值**：期刊缩写 vs 全称、online-first 年 vs print 年、不同 DOI（via PMID 关联）——都要记 conflict。
5. **失败静默**：429/空响应/解析失败被忽略 → 覆盖报告声称"该库已查"；实际上缺一个库。
   必须写 `failed_sources` 与 `missing_dbs`。
6. **把缺失当没有**：某库没摘要 → 填 ""；不要把另一库的摘要"顺手"标成该库的；`field_sources` 记真实来源。
7. **把引用数相加**：不同库的 citation count 口径/时间不同，保留 per-source，不做总量。
8. **覆盖过度声明**：只基于提供的响应算覆盖，不写"全网/最新/完整"；`limitations` 里说明。
9. **增量状态处理错**：既有记录也要参与去重（否则同一篇变成"新"）；标 `new/updated/existing_only`，
   不要把既有记录重复输出成两条。
10. **查询/响应不可追溯**：`provenance` 要有 file + JSON pointer（+ query 若已知）；不要只写"来自 Crossref"。
11. **凭据进输出**：`db_config.json` 只写库状态与配额说明，不写 token/key/cookie。
12. **超大文件**：不去重不截断地堆原始响应进输出；`merged_records.json` 是结果集，原始响应留在 `/input`。

## 环境与降级

- 正常路径：Python 3 标准库；输入为提供好的响应/导入状态（本 Skill 的主路径）。
- 实时检索：仅当 `/input` 没有响应且运行时有授权网络/浏览器工具时；记录每个请求与响应，遵守限流
  （429 → 退避重试，最多 2 次；仍失败 → 记录失败并继续其他库）。
- 某库不可用/额度耗尽/字段缺失/编码异常/撤稿标记：`parse_report`/`coverage_report` 记缺口；
  撤稿/勘误可见于 `type`/`pubtype`，保留原值并在报告提示复核。
- 无网络、无对应库访问：不编造响应，`execution_mode` 如实写，`limitations` 说明。

## 文件分工

| 文件 | 作用 |
|---|---|
| `scripts/probe_env.py` | 探测 Python/输入文件/输出目录 |
| `scripts/read_case.py` | 契约/研究问题/库范围/文件分类/约束与假设 → `case_brief.json` |
| `scripts/normalize.py` | 响应解析（Crossref/EPMC/PubMed/OpenAlex/S2/arXiv/JSONL/CSV/通用）→ `records.jsonl` + `parse_report.json` |
| `scripts/plan_queries.py` | 每库查询式/语法/配额/轮次与停止规则 → `query_plan.json` |
| `scripts/dedupe_merge.py` | 标识符+模糊聚类、字段合并、冲突、覆盖、reference 覆盖 → 合并/去重/覆盖/仲裁/冲突/回溯/查询日志 |
| `scripts/assemble.py` | 合同字段映射与交付门禁 → `result.json` 与全部输出文件 |
| `scripts/selfcheck.py` | 合成 5 库响应+失败+既有状态+reference graph 的端到端自检与阈值单测（43 项） |
| `reference/field_mapping.md` | 各库字段映射与规范化细则 |
| `reference/dedup_merge_rules.md` | 去重阈值、合并优先级、冲突与仲裁、增量状态 |
| `reference/coverage_and_limitations.md` | 覆盖指标定义、失败降级、缺口报告口径 |
| `reference/output_contract.md` | 运行契约、字段映射与状态约定 |
| `reference/quality_checklist.md` | 对照评分维度的发布前检查清单 |
| `templates/*.json` | `result` / `record` / `arbitration_decision` / `query_log` 模板 |
| `examples/` | 合成示例输入与示意输出（非平台案例） |

## 限制

- 自动字段映射按各库常见响应结构实现，非标准/私有字段会被记为缺失；看 `parse_report.json` 与原始响应修正。
- 标题相似度用词面相似（SequenceMatcher + token 交并/包含），不做语义/翻译匹配；跨语言/改写很大的
  同一作品主要依赖标识符或人工仲裁。
- 不做相关性排序/筛选（那是检索类 Skill 的职责）；超出给定库/字段的覆盖无法保证。
- 实时检索是否可行取决于运行时工具与授权；本 Skill 不绕过限制、不伪造结果。
