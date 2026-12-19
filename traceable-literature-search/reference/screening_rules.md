# 筛选、证据与排序规则（traceable-literature-search v1.0.0）

## 1. 先标准后筛选
- 写 `criteria.json` 前已读：`task.md` 的研究问题与范围、`case.json` 的问题/facets、数据字典/说明。标准先于结果固定。
- facets：从问题拆出可判定的维度（population / intervention 或 exposure / outcome / study_design / time / other）；每个 facet 写 `description` + `terms`（同义词、缩写、拼写变体、必要时中英对照）。
- `terms` 只用于 `screening_signals.json` 的命中提示，**不用于自动判定**。
- `year_min`、`preferred_designs`、`weights` 记录在 criteria.json，作为排序/范围的可审计参数。
- 若标准必须修改：写 `work/criteria_changes.json`（old/new/reason/step），保留旧版并在报告说明影响。

## 2. 每条记录的判断
| decision | 含义 | 必填 |
|---|---|---|
| `include` | 研究问题直接相关且证据支持 | `evidence`≥1（逐字、≥12 字符、可在 title/abstract/fulltext 找到）、`facets_matched`≥1、`notes` |
| `maybe` | 相关但证据/设计/范围存疑，交人工 | 同上（证据可较弱） |
| `exclude` | 不相关/不合范围/不可用 | `reason_codes`≥1、`notes` |

- 判断依据是研究问题与证据，不是标题关键词；每一条簇都必须有一条 decision（全记录筛选，不做“只筛命中的”）。
- 拿不准用 `maybe`；不要为了“好看”把证据不足的记录写成 include。
- 证据引用必须逐字（脚本在空白/大小写/标点归一化后做子串校验）；`locator` 写 `title`/`abstract`/`fulltext`，脚本按实际位置校验并计算强度。

### 原因码（exclude 只能从这里选）
| code | 何时用 |
|---|---|
| `out_of_scope` | 不在研究问题/范围（人群/对象/情境） |
| `wrong_population` | 对象群体不符 |
| `wrong_intervention_or_method` | 干预/暴露/方法不符 |
| `wrong_outcome` | 结局不符 |
| `wrong_study_design` | 设计不符（如数据集、纯意见、非实验） |
| `opinion_or_nonresearch` | 评论/观点/非研究 |
| `insufficient_metadata` | 缺标题/摘要/作者等，无法判断 |
| `no_access` | 无全文/无权限（仅在任务要求全文且不可得时） |
| `duplicate_version` | 去重后的重复版本（脚本会警告：去重应已合并） |
| `off_topic` | 完全跑题 |
| `other` | 其他（`notes` 必写明） |

## 3. 证据强度
| 来源 | strength | 分值 |
|---|---|---|
| 全文 (fulltext) 的逐字引用 | strong | 1.0 |
| 摘要 (abstract) 的逐字引用 | medium | 0.6 |
| 仅标题 (title) | weak | 0.3 |
- Agent 可写 `evidence_strength`，但不得高于证据实际来源（自报更高会被降回并记 warning）。
- 只有摘要/标题（无全文）的纳入记录会列入 `omissions.included_without_fulltext`。

## 4. 排序公式（仅 include；maybe 单独列出）
`score = 0.40*facet_coverage + 0.25*evidence_strength + 0.15*metadata_completeness + 0.10*design_match + 0.10*recency`
（权重可被 `criteria.json.weights` 覆盖，实际权重写入 `ranking.json`）
- `facet_coverage = |facets_matched ∩ facets| / |facets|`
- `evidence_strength`：见上表
- `metadata_completeness = |{title, authors, year, venue, doi, abstract} 非空| / 6`
- `design_match`：有 `preferred_designs` 时命中=1.0、给出但不在=0.3、未给=0.5；无则 0.5
- `recency`：`year >= year_min` → 1.0；否则 `max(0, 1 - (year_min-year)/10)`；year 缺 → 0.25
- 同分排序：证据条数多 → 年份新 → cluster_id 升序（稳定、可复现）
- 排序不代表“质量裁定”；`needs_human_arbitration` 的簇在排名里明确标出。

## 5. 冲突 / fixture 纪律
- 合并簇内字段不一致：`field_conflicts` 列出每个值与其 record_id/来源；canonical 只是展示值，不宣称解决冲突。
- 身份字段（doi/year/venue/authors/title）冲突、同题不同作者 → `needs_human_arbitration=true`。
- 输入附带的意见（opinions / conflicting_opinions）：一律记录为 `unresolved`；fixture 标记（`is_fixture`/`synthetic` 或文本含 fixture/synthetic）→ `input_fixture: true` + `label: input_fixture_not_ground_truth`；**不进入筛选判定，不作为真值**。
- 同题不同第一作者的记录不合并，分别筛选并在 conflicts 登记 `title_collision_not_merged`。

## 6. 遗漏与范围
- `omissions.json` 必含：`scope_limits`（有限快照/无实时库/无全局召回/无虚构人工复核）、`zero_hit_queries`、`databases_without_records`、`metadata_gaps.counts_missing_raw_records`、`included_without_fulltext`、`excluded_for_metadata_or_access_or_opinion`、`clusters_needing_human_arbitration`、`unresolved_conflicts`、`facets_without_included_records`、`next_round_queries`（标 `proposed_not_executed`）、`not_claimed`。
- 下一轮查询建议只基于未覆盖 facet 与问题核心词/同义词；不得写成已执行。
