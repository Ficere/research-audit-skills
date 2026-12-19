# 检索策略（search policy）

本文件是 `decompose_question.py` / `collect_results.py` / `screen_records.py` / `assess_results.py` 的行为规范。
与代码不一致处以代码为准，并更新本文件。

## 1. 问题拆解（decompose_question.py）

- 问题来源：`case.json` 的 `research_question / question / questions / research_questions`；无 case 问题时回退到
  `task.md` 里以问号结尾的句子。多问题各自拆解。
- 子问题来源优先级：
  1. case 显式 `subquestions / sub_questions / aspects / dimensions / facets / decomposition`（`source=case`）；
  2. 否则按 facet 规则从问题文本派生（`source=derived`）。
- 派生 facet 顺序：`core`（始终）、`mechanism`（问题含 mechanism/pathway/why/how/explain/transfer/representation/
  机制/原理/原因/路径/如何）、`comparison`（compare/versus/vs/effect/impact/association/improve/benefit/比/影响/
  关系/效果/差异）、`methods`（始终）、`time`（trend/temporal/since/year/趋势/时间）、`risk`（limit/risk/safety/
  conflict/contradict/局限/风险/冲突）、`counter`（始终）。最多 6 个，按上述顺序。
- 优先级：`core / mechanism / comparison` = must；其余 should。`min_records`：must 2、should 1（case 显式值优先）。
- `facet_terms` 是用于子问题映射的 facet 词表（每 facet 5–6 个词），见脚本 `FACET_TERMS`。
- 约束提取：`time_range`（dict/list/`year_from`/`year_to` 或问题文本年份）；`population/intervention/exposure/
  comparison/outcome/evidence_requirement/required_designs/study_types/languages` 来自 case 同名字段；
  `required_designs` 未给出时从证据要求/问题文本中找 randomized/rct/cohort/meta-analysis/systematic review/
  benchmark。
- 未给出子问题/概念/时间范围时写入 `assumptions`，不假装是题目要求。

## 2. 受控术语扩展（decompose_question.expand_terms）

- 来源：概念名本身 + case 概念变体（`variants/synonyms/aliases/terms/abbreviations`）+ case 级词表
  （`term_expansion/synonyms/glossary/abbreviations/acronyms/translations`，支持反向查找）。
- 规则生成（全部 `verified=false`，`source=rule:*`）：
  - `rule:acronym`：多词概念取首字母（去停用词），2–6 字母；
  - `rule:plural`：末词复数/单数（跳过 -ing/-tion/-ment/-ity/-ics 等）；
  - `rule:spelling`：小型英/美拼写表（colour/tumour/behaviour/modelling/labelled/paediatric/centre/optimise…）
    与通用 ise↔ize / yse↔yze；
  - `rule:hyphen`：空格↔连字符。
- 每个概念最多 12 个变体（canonical 第一）；规则变体与其它概念 canonical 名碰撞时丢弃并记 `collisions`。
- 不生成跨语言翻译（除非 case 词表提供），不凭常识补缩写；`limitations` 明示。

## 3. 查询规划（decompose_question 的 query plan）

- 数据库：case `databases/sources`（首 4 个）或默认 `openalex,crossref,europepmc,pubmed`。
- **provided**（case `queries/query_inputs/search_queries/query_log/search_log/searches`）：原样保留
  `query_string`、`database`、`round`、`purpose`、`results_reported`；子问题映射：声明 `subquestion_id/
  subquestion` 优先（`mapping_basis=declared`），否则词面匹配概念变体×2 + facet 词×0.5（`lexical`），
  无匹配落 `default_core`；都不行记 `unmapped`。`results` 内容由 collect_results 读取。
- **planned**：
  - Round 1：每个子问题 × 每个数据库，概念组之间 AND、组内 OR（每组最多 4 个变体）；数据库语法：
    pubmed 用 `"term"[tiab]`，arxiv 用 `all:(...)`，其余布尔串（OpenAlex/Crossref/EuropePMC 的常见检索语法）。
  - Round 2：非 core 子问题 × 前 2 个库，前 2 个概念组（每组 2 变体）AND facet 词（5 个）。
  - Round 3：case `known_papers/seed_papers/target_papers/must_include` 的标题 × 前 2 个库。
- 预算：`max_queries`（case `max_queries/query_budget`，默认 24）包含 provided 查询；超预算时先裁 planned 尾部
  （Round 3 → Round 2 → Round 1 的后部），保留 Round 1。
- 规划查询只是模板：本 Skill 不执行实时检索；`query_plan.json.queries[]` 在 assemble 时合并实际命中统计。

## 4. 收集与去重（collect_results.py）

- 查询包装识别：dict 同时含查询字符串（`query/query_string/query_text/search_query/q`）与结果列表
  （`results/records/hits/items/papers/works/documents/data`，或 `{data:[...]}`）；登记 query：
  `query_id`（`query_id/id/qid/name`，否则 `q_<hash>`）、`query`、`database`（`database/db/source/engine/...` 或文件名）、
  `round`、`purpose`、`n_results_reported`。结果列表内第 i 项 `rank=i+1`。
- 记录识别：有标题且（标识符/作者/年份/出处/摘要/声称/study_type/fixture 任一）或 有标识符+（年份/作者/摘要/声称）。
  每条记录保留全部 provenance：`file,pointer,database,query_id,query,rank`。
- 标注：有标识符/标题 + stance/claim 但不是完整记录的 dict → 挂到对应记录（按强标识符或标题核心）；
  未匹配的进 `unmatched_annotations`。
- 合并（union-find）：
  1. 同一强标识符（doi/pmid/pmcid/arxiv/openalex/s2/corpusid，规范化）；
  2. 同标题核心（去副标题/标点/小写）+ 同第一作者姓 + 年份差 ≤2 → 合并为重复导出/版本；
  3. 同标题但第一作者不同 → 不合并，`ambiguities`；
  4. 无作者同名记录只在只有一个作者姓时吸收。
- 合并记录：代表记录取信息最全（标题+摘要/年份、作者、非 preprint、年份、标识符、来源多）；字段并集；
  `raw_ids`、`merge_evidence`、`provenance`、`query_ids`、`databases`、`best_rank`、`n_hits`。
  摘要取最长；`claims` 合并去重；`stance` 优先显式字段（`stance/finding_direction/direction/opinion/conclusion/
  result/claim`），否则由标题+摘要首句分类；`sample_size` 优先字段，否则摘要正则；`study_type_class` 由
  `study_type/design/publication_type/type` 关键词映射（randomized/meta_analysis/systematic_review/cohort/
  case_control/benchmark/experiment/analysis/review/survey/opinion/preprint…）。
- 标记：`duplicate_exports`、`input_fixture`、`retracted`、`missing_abstract`、`missing_year`、`missing_doi`；
  `fixture_notes` 保留原始标注文本。

## 5. 全记录筛选（screen_records.py）

对每条去重记录计算（`score`）：

```
3.0 × concept_coverage  + 2.0 × title_coverage
+ 0.5（有摘要）/ −0.25（无摘要）
+ 0.25（年份在窗口内或未设窗口且有年份）
+ 0.75（研究类型命中 required_designs）
+ 0.25（有 claim/摘要首句主张）
+ 1.5（命中 case known_paper）
+ 0.25（stance ∈ positive/negative/null）
```

- `concept_coverage` = 命中概念数 / 概念总数（任一变体在 title+abstract+claim+keywords+字段文本中，ASCII 按词边界，
  且自动匹配复数）；`title_coverage` 同上但只看标题。
- 决策（按顺序）：
  1. `retracted` → `exclude / retracted_record`；
  2. 年份在窗口外且 `concept_coverage < 0.9` → `exclude / wrong_timeframe`；
  3. `concept_coverage < 0.25` → `exclude / off_topic`；
  4. `concept_coverage ≥ 0.5` 且 `score ≥ 2.2` → 有摘要或覆盖率 ≥0.75 → `include / relevance_threshold_met`；
     否则 `maybe / insufficient_metadata`；
  5. `concept_coverage ≥ 0.25` 且 `score ≥ 1.0` → `maybe / partial_concept_coverage`；
  6. 其余 → `exclude / low_relevance`。
  - 命中 known_paper 但不满足 include 且覆盖率 ≥0.25 → `maybe / known_paper_needs_review`。
- 子问题映射：`subscore = 2×concept_coverage + 0.75×facet 词命中数 + 0.25（在窗口）+ 0.5（类型命中）+
  facet 加分（core 覆盖≥0.5 加 0.5；methods 命中 dataset/benchmark/method/measure/evaluation 加 0.5；
  mechanism 命中 mechanism/pathway/transfer/representation/mediate 加 0.75；counter 且 stance ∈ negative/null 加 1.0）`；
  非 core facet 需有信号（facet 词命中，或 counter 的负向立场，或 methods/mechanism 的对应词）才分配；
  **core 优先保留**，最多 3 个子问题；`exclude` 记录不分配子问题。
- `evidence_role`：`excluded`；`counter_evidence`（counter 子问题且 stance negative/null）；`review_or_background`
  （review/systematic_review/meta_analysis/survey）；`method_or_data_evidence`（methods 子问题）；
  `direct_evidence`（include 且覆盖 ≥0.75 且 study_rank ≥3）；其余 `possibly_relevant`。
- `evidence_span`：摘要/标题中命中术语最多的句子（逐字，不改写）；`extracted`：study_type/sample_size/
  stance/claim/outcome/population 与抽取来源；`flags` 合并输入标记与 `wrong_timeframe`。

## 6. 覆盖、查询绩效、停止与冲突（assess_results.py）

- 查询绩效（每条 query）：`raw_hits`（provenance 行数）、`unique_records`、`include/maybe/exclude`、
  `precision=(include+maybe)/unique_records`（筛查代理，非金标准）、`produced_no_records`。
- 每轮：`records_hit`、`new_unique_records`、`new_included_records`、`marginal_yield=new/hit`、`executed`。
- 覆盖（每个子问题）：`assigned/included/maybe/direct_evidence/counter_evidence/reviews/method_evidence`；
  `concepts_covered/missing_concepts`；`designs_covered/design_gap`；`satisfied = included ≥ min_records 且
  无 design_gap`；`status = covered | partially_covered | gap`；`gaps` 与 `next_queries`（补同义词、
  facet 查询、负结果、所需设计）。
- 停止（每个子问题）：有冲突 → covered 时 `escalate_conflict_review`，未覆盖且预算剩余 →
  `continue_next_round_with_conflict`，否则 `escalate_conflict_and_budget`；无冲突 → covered
  `stop_evidence_sufficient`；未覆盖且预算剩余 `continue_next_round`；否则 `escalate_budget_exhausted`。
  预算 = `max_queries - provided_queries`。
- 全局决策：任一 continue → `continue_with_next_round`；否则有冲突且无 gap/partial → `stop_with_human_review`；
  否则有 gap/partial → `escalate_gap_or_budget`；否则 `stop_evidence_sufficient`。
  `human_review_required = 有冲突 或 任一子问题 escalate`。
  边际收益阈值：覆盖满足后 `marginal_yield < 0.2` 支持停止（记录在 `criteria` 中）。
- 冲突检测：对每个子问题，`stance=positive` 与 `stance∈{negative,null}` 同时存在 → 取证据最强的一对
  （`study_rank`, `sample_size`, `year`）生成 `directional` 冲突；case 的 `conflicts/opinions/disagreements/
  fixture_conflicts/conflicting_opinions` 直接生成 `case_provided` 冲突（`fixture` 透传；有 `topic` 时按概念/facet
  词面映射子问题）。所有冲突：`status=unresolved`、`auto_resolution="none (both sides retained; human review required)"`、
  附 `what_would_resolve`、双方 `record_id/title/year/study_type/sample_size/stance/claim/locator/fixture`。
- `fixture` 记录照常筛选/保留，但冲突含 fixture 时 `fixture=true`；不得以其为准。

## 7. 状态与诚实边界

- `failed`：无记录或无子问题；`partial`：无 include、任一 must 子问题未 satisfied、或全局 `escalate_gap_or_budget`；
  其他 `ok`。冲突与人工复核不会把 `ok` 降级，但 `stopping.global.human_review_required=true` 必须在报告中醒目。
- 只评估 `/input` 快照；不联网；不声称全局召回/最新性；未命中查询如实记录；`maybe` 需人工；未检测到冲突不等于一致。
