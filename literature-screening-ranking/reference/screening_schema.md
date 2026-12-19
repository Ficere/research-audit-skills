# 输出与输入字段说明（screening_schema）

## 1. 输入（只读）

`/input/case.json` 的形状由组织方给定，不假设固定 schema：脚本会递归发现记录数组
（`records`、`candidates`、`papers`、`results`、`searches[].results` 等）、查询（`query` 字段）、
标准/词表（`inclusion`、`exclusion`、`criteria`、`labels`、`annotation_guideline` 等）与
`output_contract`。发现的候选记录统一规范化为 `work/records.json`：

| 字段 | 含义 |
|---|---|
| `record_id` | 记录唯一标识（缺省由 id/DOI/标题生成；冲突自动加后缀） |
| `title` / `abstract` / `authors` / `year` / `venue` / `publication_type` | 题录字段（缺失为空） |
| `doi` / `ids` / `url` | 标识符（DOI 规范化；arXiv/PMID/PMCID/OpenAlex 等） |
| `source` / `source_rank` / `source_score` | 来源数据库与原始排名/分数（若有） |
| `container_id` / `container_label` / `container_query` | 来自哪一轮检索/导出（如 search01、search09） |
| `source_location` | 在 case.json 中的 JSON 路径 |
| `supplied` | 其余未识别字段原样保留（防止丢信息） |
| `opinions` | 输入提供的 reviewer/label/note 意见（冲突检测用） |
| `flags` | fixture / synthetic / conflict 等输入标记路径 |
| `text` | 标题+摘要+供给全文（引文校验的基准文本） |

**默认不改写输入**：简繁/分词不改变；引文校验允许空白与标点差异，但词语与数字必须一致。

## 2. `work/judgments.jsonl`（Agent 填写）

每行一个 JSON 对象，字段：

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `record_id` | str | 是 | 必须与 `records.json` 中一致；每条记录恰好一条 |
| `decision` | `include`/`maybe`/`exclude` | 是 | 见 decision_rules |
| `tier` | `core`/`method`/`background`/`none` | 是 | include 用前三者；maybe/exclude 用 `none` |
| `label` | str | 可选 | 输入给了 label 词表时必须取词表值 |
| `directness` | int 0–3 | include/maybe 必填 | 直接回答问题的程度 |
| `object_match` | int 0–2 | include/maybe 必填 | 研究对象/人群匹配 |
| `method_fit` | int 0–2 | include/maybe 必填 | 设计/方法匹配 |
| `evidence_strength` | int 0–2 | include/maybe 必填 | 证据强度（结果/对照/统计） |
| `recency_fit` | int 0–1 | include/maybe 必填 | 时间范围匹配 |
| `confidence` | float 0–1 | include/maybe 必填 | 对判断的把握 |
| `reason` | str | 是 | ≥8 字的具体理由（不能是 DRAFT 占位） |
| `evidence_quotes` | list[str 或 {quote,locator}] | include 必填 | 逐字引文；脚本会定位到块 |
| `criteria_hits` | list[str] | 建议 | 命中的纳排条款/问题要素 |
| `reason_codes` | list[str] | 建议 | 词表见 SKILL.md |
| `version_of` / `duplicate_of` | str | 可选 | 指向另一条 record_id（须存在；不合并入已被合并的组也可以，由规则决定） |
| `needs_human_review` | bool | 冲突时必填 true | 升级人工复核 |
| `override_reason` | str | 覆盖冲突时必须 | 说明凭什么覆盖并给证据 |
| `missing_metadata` | list[str] | 建议 | 缺失字段名 |
| `notes` | str | 可选 | 补看/后续动作 |

## 3. 输出（`/app/output`）

### `screening.json`
`case_id`、`research_question`、`scope`（输入记录数、containers、finite_snapshot、
live_database_queried=false）、`taxonomy`（decision/tier/reason_codes/输入词表）、`scoring`（公式、
范围、平局键、k 及依据）、`counts`、`records[]`（每条：decision/tier/label/score/confidence/
components/reason/criteria_hits/reason_codes/evidence_quotes/needs_human_review/flags/merge_group/
canonical_record_id/is_canonical/missing_metadata/source_location）、`ranking_groups[]`、`top_k[]`。

### `screening.csv`
扁平表，每条记录一行；列含：record_id,title,year,type,container,decision,tier,label,score,confidence,
各分项,reason_codes,criteria_hits,evidence_quote,evidence_locator,needs_human_review,flags,
merge_group,canonical_record_id,is_canonical,reason,source_location。

### `ranking.json` / `ranking.csv`
按 group 排序：`rank_all`（全部）、`rank_included`（仅 include）、`group_id`、
`canonical_record_id`、`group_decision`、`group_tier`、`group_score`、`group_confidence`、
`member_record_ids`、`merge_basis`、canonical 元数据。`ranked_ids` 为 include 的 canonical 顺序；
`top_k` 为前 k 个 include group；`k` 与 `tie_breaker` 明示。

### `evidence_log.json` / `evidence_log.csv`
每条输入记录一行：判断全文 + 证据数组（`quote`、`found`、`match_mode`、`locator`）+ 分项 +
formula。locator 为 `文件#bNNNN`（链接来源块）或 `title/abstract`。

### `merge_report.json` / `merge_report.csv`
`n_input_records`、`n_groups`、`n_merged_groups`、`rules[]`、`groups[]`（group_id、canonical、
members 及 role：primary/duplicate_export/preprint_version/alternate_version）、`ambiguities[]`。

### `conflicts.json`
`policy`、`count`、`items[]`（record_id、title、container、flags、supplied_opinions、
conflict_detected、agent_decision、agent_reason、needs_human_review、override_reason、queue）。

### `omissions.json`
`scope_note`、`missing_metadata[]`、`no_abstract[]`、`uncertain_maybe[]`、`exclude_reason_counts`、
`exclude_reason_records`、`unresolved_version_links`、`keyword_traps_excluded`、
`included_without_title_keyword_overlap`、`not_retrieved`、`fixtures[]`。

### `audit_report.md` / `report.md`
同一份完整报告：摘要、top-k、方法（公式/平局/合并/冲突）、逐条依据、合并、冲突队列、缺失与遗漏、
关键词偏差检查、输入/范围/复跑说明、局限。

### `result.json`
必含 `case_id` + 每个 `output_contract` 字段（值为输出目录内相对路径）。另含：
`skill`（name/version）、`status`、`summary`、`research_question`、`counts`、`k`、`ranked_ids`、
`top_k`、`outputs`（规范文件名）、`output_contract_fields`（映射记录）、`uncertainty`、
`sources`（输入文件与 sha256）、`run`（版本/时间/python/脚本/warnings）。

### `work/validation_report.json`、`work/run_notes.json`
校验结果（errors/warnings）与运行说明；不进最终输出包（或在输出里引用）。

## 4. `output_contract` 映射规则

- 字段名/描述含 `screening/screen/decision/adjudicat/filter` → screening；
  含 `rank/ranking/priorit/order/top_k/shortlist` → ranking；含 `evidence/rationale/reason/trace` →
  evidence_log；含 `merge/duplicate/version/dedup` → merge；含 `conflict/opinion/human_review` →
  conflicts；含 `omission/missing/gap/recall` → omissions；含 `report/summary/audit` → report。
- 目标文件名由 `output_contract` 指定；扩展名 `.csv` 时自动映射到对应 CSV；`.md`/`.json` 不匹配时
  做包装转换（JSON↔Markdown）。
- 未匹配任何规范名的字段：生成 `<field>.json` 指针（列出全部规范输出），不丢字段、不编内容。
