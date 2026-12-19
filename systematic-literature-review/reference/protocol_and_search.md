# 方案与检索（protocol_and_search）

## 1. 问题拆解

- `question_breakdown.original_question`：输入原文（不改写语义；task.md 有补充就写进 `scope_notes`）。
- `facets`：把问题拆成可检索的概念要素（PICO/PEO/SPIDER 或等效），每个要素：
  `{id, name, terms:[...]}`。`terms` 至少含：核心词、同义词/缩写/拼写变体（英式/美式）、必要时
  受控词（MeSH/Emtree）。可加 `exclusion_terms`（排除词）。
- `subquestions`：1–4 个可判定子问题（Q1…），覆盖原问题；后面 claims/gaps 必须引用这些 id。
- 若输入自带标准/量表/约束，原文保留在 `criteria` / `appraisal_scale` / `proposal` 并注明来源。

## 2. 纳排条款

`criteria.clauses` 每条：`{id, type: include|exclude, rule, operationalisation, priority, hard}`。

- 规则必须**可判定**：写清对象/人群、干预/暴露、对照、结局、设计、时间、语言、可得全文等
  条件（用到哪些写哪些，未限定的写“不限”而不是省略）。
- `operationalisation`：在筛选时怎么判（摘要可判/需全文/缺失算 unclear）。
- `priority`：数字越小越优先；`hard=true` 的排除条款覆盖 include 条款。
- `conflict_policy`：写条款冲突时的处理（硬排除优先；含糊/缺信息 → maybe；不得筛选途中放宽）。
- 至少有 1 条 include 与 1 条 exclude；只有纳入标准时，把“不满足 I1..In”形式化为 E1。

## 3. 检索式

- **输入已有查询必须原样保留**：`discover_input.py` 从 case 提取到 `work/queries.json`；脚本自动
  并入 `search_strategy.protocol_queries` 并标 `source=input`。不要替换/丢弃真实查询输入。
- **自己补的检索式**：写入 `analysis.search.queries`，`source="proposed"`（或 recommended），
  必须写 `purpose`（这段检索式想覆盖哪个 facet / 为什么这样组合）、`database`、可选的日期/语言/
  过滤。写清字段、布尔逻辑、同义词/受控词、截断/邻近算符；不同数据库语法差异分别写。
- `databases`：`{name, why, fields, status: supplied|recommended, limits}`；只列输入提供的或
  明确标注推荐的库，不声称连过数据库。
- `limits`：`{date_range, language, publication_types, note}`；没有限制写 "none/不限" 并说明。
- `concept_coverage`：可留空由脚本算（每个 facet 的 terms 是否至少一词出现在任一查询原文），
  未覆盖项进入 `search_strategy.gaps` 并影响 `rationale` 的局限说明。
- `rationale`：总体构式逻辑（分块组合、如何平衡查全/查准、已知覆盖局限）。

**诚实边界**：本流程不执行在线检索；`search_strategy.execution.live_search_executed=false`，
`execution_status` 写明“prospective protocol over supplied finite snapshot”。不编造命中数、
数据库检索日期或未提供的库；输入快照之外不声称覆盖。

## 4. 记录、去重与 PRISMA 风计数

- 记录规范化：每条保留 `record_id`、题录、`container_id`（来自哪轮查询/导出）、`source_location`、
  `flags`、`opinions`（若有）等；不丢未识别字段（放 `supplied`）。
- 合并规则：DOI（规范化）/arXiv/PMID/PMCID 相同；或规范化标题相同且第一作者相容/年份相差 ≤1。
  标题相同但第一作者不同且无共享标识 → 不合并（ambiguities）。canonical 优先正式发表版 >
  预印本 > 元数据更完整 > source_rank 靠前 > record_id。
- **合并只影响计数与评价/证据的归属；每条输入记录仍逐条筛选**（重复导出的决定与 canonical 一致，
  原因码含 duplicate）。
- PRISMA 风计数（`prisma.json`，基于输入快照）：
  - `records_identified` = 输入记录总数
  - `records_duplicate_or_version_merged` = 记录数 − 合并后的工作组数（说明口径）
  - `records_screened_title_abstract` = 全部记录（每条都筛）
  - `records_excluded_title_abstract` / `records_advanced_to_fulltext`
  - `records_assessed_fulltext` / `records_excluded_fulltext`
  - `records_included` / `records_maybe`
  - `works_included` = 含 ≥1 纳入记录的合并组数
  - 排除理由分布按原因码统计。
- 计数不一致时先查：是否漏筛、是否把 exclude 也给了 ft_decision、是否把重复当两篇计数。
- `prisma.note` 必须保留“仅有限快照、未执行在线检索、未声称人工双筛”的声明。
