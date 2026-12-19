# 输入/输出 schema（schema）

## 1. 输入发现

`discover_input.py` 递归读取 `/input/case.json` 与 `/input` 下 `.json/.jsonl/.csv/.tsv` 边车，生成：

| 工作文件 | 内容 |
|---|---|
| `work/records.json` | 规范化记录（record_id/title/abstract/authors/year/venue/publication_type/doi/ids/source/container_id/container_query/source_location/supplied/opinions/flags/text） |
| `work/input_model.json` | case_id、research_question、record_arrays、sidecars、keys_top |
| `work/queries.json` | 输入提供的实际查询（`query_id/query/database/fields/date_range/language/filters`） |
| `work/criteria.json` | 输入提供的 criteria/inclusion/exclusion/eligibility/rubric/annotation/guideline/label/taxonomy/scope/pico/protocol/screening_rule/priority/conflict_rule 等字段及同名文件内容 |
| `work/constraints.json` | `constraints` 列表（constraint_id/text/source）、`scenario`、`proposal_request`、raw |
| `work/contract.json` | `output_contract` 解析为 `[{field, target, description}]` |
| `work/source_text.json` | 每个输入文件按块抽取的文本（`block_id = 相对路径#bNNNN`）、record_links（记录→来源文件/块） |
| `work/schema_report.md` / `work/source_inventory.md` | 人读摘要 |

> 记录数组识别：`records/candidates/papers/results/searches[].results/hits/...` 等；
> 记录 ID 缺失时由 DOI/arXiv/标题生成并保证唯一；重复完全相同的同位置记录只保留一次；
> 不同 container 的同内容记录**都保留**（作为重复导出参与全量筛选与合并）。

## 2. `work/analysis.json`（Agent 填写）

顶层键：`question_breakdown`、`criteria`、`search`、`appraisal_scale`、`screening`、`appraisal`、
`evidence`、`claims`、`conflicts`、`gaps`、`proposal`、`limitations`。

### question_breakdown
`{original_question, facets:[{id,name,terms:[...],exclusion_terms?:[...]}], subquestions:[{id,question,notes?}], scope_notes}`

### criteria
`{clauses:[{id,type:include|exclude,rule,operationalisation,priority,hard}], conflict_policy, screen_order}`

### search
`{databases:[{name,why,fields,status,limits}], queries:[{query_id,database,query,purpose,source,date_range?,language?,filters?}], limits:{date_range,language,publication_types,note}, concept_coverage?, rationale}`

### appraisal_scale
`{name, note, domains:[{id,name,question,weight}], thresholds:{high,moderate}, overall_rule}`

### screening[]
`{record_id, ta_decision, ta_reason_codes[], ta_reason, ta_quote, ta_locator, ft_decision, ft_reason_codes[], ft_reason, ft_quote, ft_locator, notes}`

### appraisal[]
`{record_id, domains:{<domain_id>:{judgement,rationale,quote,locator}}, overall_note}`（仅代表纳入研究需完整）

### evidence[]
`{record_id, design, population, intervention, comparator, outcomes, key_finding, limitations, quote, locator, evidence_id?}`

### claims[]
`{claim_id, claim, subquestion, type, stance, strength, evidence:[{record_id,quote,locator}], contradicting_evidence:[{record_id,quote,locator}]}`

### conflicts[]
`{conflict_id, claim_id, description, sides:[{record_id,position,quote,locator?}], unresolved, explanation, data_needed}`

### gaps[]
`{gap_id, subquestion, gap, kind, what_would_fill, evidence_ids[]}`

### proposal
`{requested, summary, constraints_addressed:[{constraint_id,status,rationale}], assumptions[], alternatives[], impossible_or_unknown[]}`

### limitations[]
`[str, ...]`

## 3. 输出（`/app/output`）

| 文件 | 必有内容 |
|---|---|
| `protocol.json` | protocol_version、created_utc、amendment_log、scope（question、breakdown、finite_snapshot、live_search_executed=false、human_dual_screening=false）、eligibility_criteria、search_plan、appraisal_plan（domains/thresholds/overall_rule）、quality_evaluation_impact、constraints、proposal_request、scenario |
| `search_strategy.json` | execution（live_search_executed=false、candidate_sources、container_queries、note）、supplied_queries、protocol_queries（source=input/proposed）、databases、limits、concept_coverage、gaps、rationale |
| `screening.json` | schema、policy、counts(=prisma)、records[]（两轮决定/理由/原因码/引文匹配/merge_group/is_canonical/missing_metadata） |
| `screening.csv` | 扁平表：record_id…ta/ft 列、final_decision、merge_group、flags 等 |
| `prisma.json` / `prisma.csv` | 计数与排除理由分布、merge_groups、ambiguities、note |
| `quality_appraisal.json` / `.csv` | instrument（量表/维度/阈值/规则）、studies[]（逐维度 judgement/rationale/quote/locator、total_score、max_score、score_ratio、level）、summary（质量分布、维度分布） |
| `evidence_matrix.json` / `.csv` | rows[]（evidence_id、record_id、题录、design/population/intervention/comparator/outcomes/key_finding/limitations、quote/quote_found/locator、appraisal_level、merge_group）、note |
| `claims.json` / `.csv` | claims[]（claim_id、claim、subquestion、type、strength、stance、evidence[]、contradicting_evidence[]、evidence_ids、appraisal_levels） |
| `synthesis.json` / `synthesis.md` | 按子问题组织的论断（带引文/定位/强度/类型）、冲突、空白、有界建议、评价摘要、限制、不确定性 |
| `conflicts.json` | count、items[]（conflict_id、claim_id、description、sides[]、unresolved、explanation、data_needed） |
| `gaps.json` | count、items[]（gap_id、subquestion、gap、kind、what_would_fill、evidence_ids） |
| `bounded_proposal.json` | requested、scenario、proposal_request、summary、constraints_addressed[]（constraint_text、status、rationale）、assumptions、alternatives、impossible_or_unknown |
| `uncertainty.json` | records_maybe、unresolved_conflicts、gaps、missing_metadata、scope |
| `audit_report.md` / `report.md` | 同一份完整报告（问题拆解/检索式/纳排/PRISMA/逐条筛选/质量评价/证据矩阵/综合/冲突/空白/有界建议/输入与复跑/局限） |
| `result.json` | `case_id` + 每个 `output_contract` 字段 + skill、status、summary、research_question、counts、included_records、maybe_records、claim_ids、conflict_ids、gap_ids、outputs、output_contract_fields、uncertainty、sources、run |

## 4. `output_contract` 映射

- 字段名优先匹配：`protocol/registration` → protocol；`search/query/database` → search_strategy；
  `prisma/flow/count/attrition` → prisma；`screening/screen/decision/adjudicat/sift/selection` →
  screening；`quality/appraisal/critical/risk_of_bias` → quality_appraisal；`matrix/extraction/
  evidence` → evidence_matrix；`claim` → claims；`synthesis/findings/conclusion` → synthesis；
  `conflict/disagree/oppos` → conflicts；`gap/future/unanswered` → gaps；`proposal/recommend/
  constraint/scenario/decision` → bounded_proposal；`uncertain/limitation/caveat` → uncertainty；
  `report/audit/readme/writeup` → report。
- 目标扩展名 `.csv` 选对应 CSV；`.md` 选 md（synthesis/report）；`.json` 选 json；不匹配时转换
  （JSON↔MD 代码块、列表→CSV）。
- 未匹配的 contract 字段生成 `<field>.json` 指针（含全部规范输出清单），不丢字段。
