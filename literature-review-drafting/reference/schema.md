# 输入/输出 schema（schema）

## 1. 输入发现（`discover_input.py`）

从 `/input/case.json` 与 `/input` 下 `.json/.jsonl/.csv/.tsv` 边车递归发现：

| 工作文件 | 内容 |
|---|---|
| `work/records.json` | 规范化记录：record_id/title/abstract/authors/year/venue/publication_type/doi/ids/source/container_id/container_query/source_location/supplied/opinions/flags/text |
| `work/input_model.json` | case_id、research_question、record_arrays、sidecars、keys_top |
| `work/queries.json` | 输入实际查询（query_id/query/database/fields/date_range/language/filters） |
| `work/criteria.json` | 输入提供的 criteria/inclusion/exclusion/eligibility/rubric/annotation/guideline/label/taxonomy/scope/pico/protocol/priority/conflict_rule 等 |
| `work/constraints.json` | 输入 constraints/scenario/proposal_request（保留但本 Skill 不强制使用） |
| `work/contract.json` | `output_contract` → `[{field, target, description}]` |
| `work/source_text.json` | 输入文件按块抽取（`block_id=相对路径#bNNNN`）+ `record_links`（记录→来源文件/块） |
| `work/schema_report.md` / `work/source_inventory.md` | 人读摘要 |

记录数组识别：`records/candidates/papers/results/searches[].results/hits/...`；缺 ID 时由 DOI/
标题生成；同一位置完全相同的记录只留一次；不同 container 的同内容记录都保留（重复导出）。

## 2. `work/analysis.json`（Agent 填写）

```
criteria:       {clauses:[{id,type,rule,operationalisation,priority,hard}], conflict_policy, application_order, version}
screening:      [{record_id, decision, reason_codes[], reason, quote, locator, notes}]
themes:         [{theme_id, name, definition, inclusion_rule, boundary_note, member_records[], subthemes[], overlaps_with[]}]
evidence:       [{record_id, theme_id, design, population, intervention, comparator, outcomes, key_finding, limitations, evidence_strength, quote, locator, evidence_id?}]
sections:       [{section_id, heading, theme_id, order}]
paragraphs:     [{paragraph_id, section_id, theme_id, topic, claim_ids[]}]
claims:         [{claim_id, claim, theme_id, paragraph_id, type, strength, stance, evidence:[{record_id,quote,locator}], contradicting_evidence:[...]}]
conflicts:      [{conflict_id, claim_id, description, sides:[{record_id,position,quote,locator?}], unresolved, explanation, data_needed}]
gaps:           [{gap_id, theme_id, gap, kind, what_would_fill, evidence_ids[]}]
draft_metadata: {title, audience, scope_statement, abstract_summary, limitations[]}
limitations:    [str, ...]
```

枚举：decision ∈ include/maybe/exclude；type ∈ fact/inference/unknown；
strength ∈ strong/moderate/weak/insufficient；stance ∈ supports/contradicts/mixed/neutral；
evidence_strength ∈ strong/moderate/weak；gap kind ∈ no_studies/indirect_only/method_limited/
population_missing/inconsistent/measurement_gap/other。

## 3. 输出（`/app/output`）

| 文件 | 内容 |
|---|---|
| `criteria.json` | version、criteria（clauses/conflict_policy/application_order）、supplied_criteria_input、supplied_queries、note（标准先于筛选且一致执行） |
| `screening.json` / `.csv` | standards、schema、counts（records_screened/include/maybe/exclude/works_included/included_work_ids/duplicates_or_versions_merged/merge_groups/exclude_reason_counts）、records[]（decision/reason_codes/reason/evidence(quote/found/locator)/themes/merge_group/is_canonical/in_included_work/flags/missing_metadata/source_location）、merge_groups[]、ambiguities[] |
| `themes.json` / `.csv` | note、induction_basis、themes[]（theme_id/name/definition/inclusion_rule/boundary_note/member_records/subthemes/overlaps_with/n_records/n_evidence_rows/evidence_strength_counts）、coverage（included_work_ids/covered_works/uncovered） |
| `evidence_table.json` / `.csv` | rows[]（evidence_id/record_id/theme_id/题录/design/population/intervention/comparator/outcomes/key_finding/limitations/evidence_strength/quote/quote_found/match_mode/locator） |
| `claims.json` / `.csv` | claims[]（claim_id/claim/theme_id/paragraph_id/type/strength/stance/evidence[]/contradicting_evidence[]/evidence_ids[]/evidence_strength_summary/claim_conflict_required） |
| `paragraph_map.json` | sections[]（section_id/heading/theme_id/order/paragraphs[]）→ paragraphs（paragraph_id/topic/theme_id/claim_ids/claims[{claim,type,strength,stance,citations,evidence_ids,evidence,contradicting_evidence}]） |
| `conflicts.json` | count、items[]（conflict_id/claim_id/description/sides[]/unresolved/explanation/data_needed） |
| `gaps.json` | count、items[]（gap_id/theme_id/gap/kind/what_would_fill/evidence_ids） |
| `uncertainty.json` | records_maybe、unresolved_conflicts、gaps、missing_metadata、scope |
| `draft.md` | 标题/范围/引言/章节段落（引用键+强度/冲突标注）/冲突/空白/局限/论断—证据对照 |
| `audit_report.md` / `report.md` | 同一份流程报告：标准、筛选表、主题表、证据表、段落映射、完整草稿、输入/复跑、诚实声明 |
| `result.json` | `case_id` + 每个 `output_contract` 字段 + skill、status、summary、research_question、draft_title、counts、included_work_ids、theme_ids、claim_ids、conflict_ids、gap_ids、outputs、output_contract_fields、uncertainty、sources、run |

## 4. `output_contract` 映射

- 字段名优先匹配：`criteria/standard/protocol/eligibility/inclusion` → criteria；
  `screening/screen/selection/filter/decision` → screening；
  `theme/topic/synthesis_theme` → themes；
  `evidence/extraction/matrix/table` → evidence_table；
  `paragraph/mapping/claim_evidence/trace` → paragraph_map；
  `claim/claims` → claims；
  `draft/manuscript/review_text/review_draft/article/paper` → draft；
  `conflict/disagree/oppos` → conflicts；`gap/future/unanswered` → gaps；
  `uncertain/limitation/caveat` → uncertainty；`report/audit/readme/writeup` → audit_report。
- 目标扩展名 `.csv` 取对应 CSV；`.md` 取 md；`.json` 取 json；不匹配做转换（JSON↔MD 代码块、
  列表→CSV）。未匹配字段生成 `<field>.json` 指针（列全部规范输出），不丢字段。
