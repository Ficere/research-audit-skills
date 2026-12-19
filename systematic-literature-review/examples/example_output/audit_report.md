# 系统性文献综述报告：综合证据，也说明边界

- case_id: `SYN-SLR-01`
- 协议版本: `1.0`（2026-12-19T00:48:56Z）
- 研究问题: In adults with acute ischaemic stroke, does remote ischaemic conditioning reduce 90-day disability compared with sham or standard care?
- 范围: 有限输入快照（7 条记录 / 6 篇工作）；未执行在线检索、未声称全局召回、未编造人工双筛。

## 1. 问题拆解与检索式

### 1.1 概念要素

| facet | 名称 | 检索词/同义词 | 被检索式覆盖 |
|---|---|---|---|
| `F1` | population | adults, acute ischaemic stroke, acute ischemic stroke | True |
| `F2` | intervention | remote ischaemic conditioning, remote ischemic preconditioning, RIPC | True |
| `F3` | comparator | sham, standard care | True |
| `F4` | outcome | 90-day disability, modified Rankin Scale, mRS | True |
| `F5` | design | randomised controlled trial, randomized | True |

### 1.2 子问题

- **Q1**: Does remote ischaemic conditioning reduce 90-day disability in adults with acute ischaemic stroke compared with sham or standard care?
- **Q2**: Are the included trials consistent in population, intervention and outcome ascertainment?

### 1.3 检索式（原文；输入给的标 source=input，提案标 source=proposed）

| id | database | source | query | purpose |
|---|---|---|---|---|
| search01 | OpenAlex | input | `("remote ischaemic conditioning" OR "remote ischemic preconditioning") AND "acute ischaemic stroke" AND (randomised OR randomized)` | supplied by case (preserved verbatim) |
| search02 | PubMed | input | `remote ischaemic conditioning stroke disability 90 days` | supplied by case (preserved verbatim) |
| P1 | PubMed | proposed | `("remote ischaemic conditioning" OR RIPC) AND stroke AND ("modified Rankin Scale" OR 90-day disability) AND (sham OR "standard care")` | outcome- and comparator-anchored supplementary query to cover F3/F4 |

- 数据库/字段计划：[{"name": "OpenAlex", "why": "broad indexed coverage of stroke trials", "fields": "title, abstract, fulltext", "status": "supplied", "limits": "no date limit"}, {"name": "PubMed", "why": "curated biomedical index", "fields": "title, abstract, MeSH", "status": "supplied", "limits": "no date limit"}]
- 限制：{"date_range": "inception to 2026-12", "language": "English", "publication_types": "randomised controlled trials, protocols, reviews, animal studies", "note": "no live execution; supplied snapshot only"}
- 检索覆盖检查：[]

## 2. 纳排标准（先于筛选写定）

| id | 类型 | 条款 | 判定方式 | 优先级 | 硬约束 |
|---|---|---|---|---:|---|
| I1 | include | Adults (>=18 years) with acute ischaemic stroke. | Population is adults with acute ischaemic stroke at enrolment. | 1 | False |
| I2 | include | Randomised controlled trial comparing remote ischaemic conditioning with sham or standard care. | Randomised allocation with a concurrent control group. | 2 | False |
| I3 | include | Reports 90-day disability measured by the modified Rankin Scale. | Outcome reported at approximately 90 days. | 3 | False |
| E1 | exclude | Non-randomised designs, case series, protocols without results, reviews, editorials and animal-only studies. | Exclude at title/abstract if design is clearly non-randomised or non-human; otherwise confirm at full text. | 1 | True |
| E2 | exclude | No report of 90-day disability or no control group. | Exclude when the outcome or comparator is absent. | 2 | True |

- 条款冲突处理：Hard exclusion clauses (E1/E2) override inclusion clauses; if a record meets I1-I3 but an exclusion applies, it is excluded with the exclusion clause id. Ambiguous records stay maybe pending full text.

## 3. 筛选记录与 PRISMA 计数

| 阶段 | 数量 |
|---|---:|
| 识别记录 | 7 |
| 重复/版本合并（记录数） | 1 |
| 题录筛选 | 7 |
| 题录排除 | 2 |
| 进入全文 | 5 |
| 全文评估 | 5 |
| 全文排除 | 1 |
| 最终纳入记录 | 3 |
| 纳入独立工作 | 2 |
| 仍待定（maybe） | 1 |

- 题录排除理由分布：E1=2; not_primary=1; wrong_population=1
- 全文排除理由分布：E1=1; E2=1; wrong_design=1

### 逐条筛选记录

| record | TA | TA codes | FT | FT codes | final | quote / locator | title |
|---|---|---|---|---|---|---|---|
| `rct-1` | include | in_scope | include | included_via_ft | **include** | The trial was single-centre and allocation concealment was adequate. (sources/rct-1.txt#b0002) | Remote ischaemic conditioning after acute ischaemic stroke: a randomised sham-controlled… |
| `preprint-1` | include | duplicate | include | duplicate, included_via_ft | **include** | At 90 days, the modified Rankin Scale score was lower (common odds ratio 1.42, 95% CI 1.0… (title/abstract) | Remote ischaemic conditioning after acute ischaemic stroke: a randomised sham-controlled… |
| `rct-2` | include | in_scope | include | included_via_ft | **include** | At 90 days there was no significant difference in the modified Rankin Scale (common odds… (title/abstract) | Remote ischaemic conditioning in acute ischaemic stroke: a multicentre randomised trial |
| `review-1` | exclude | E1, not_primary | — | — | **exclude** | This narrative review summarises preclinical and clinical studies of remote ischaemic con… (title/abstract) | Remote ischaemic conditioning for stroke: a narrative review |
| `animal-1` | exclude | E1, wrong_population | — | — | **exclude** | In male Sprague-Dawley rats subjected to middle cerebral artery occlusion, remote ischaem… (title/abstract) | Remote ischaemic conditioning reduces infarct volume in a rat model of stroke |
| `case-1` | include | in_scope | exclude | E1, wrong_design, E2 | **exclude** | no control group was included and disability was not compared. (title/abstract) | Remote ischaemic conditioning for acute ischaemic stroke: a single-centre case series |
| `noabs-1` | maybe | no_abstract, E1 | maybe | no_abstract, abstract_only_unverifiable | **maybe** | — () | Remote ischaemic conditioning in acute ischaemic stroke: protocol for a pilot randomised… |

逐条理由全文（ta_reason/ft_reason）与定位见 `screening.json`；CSV 见 `screening.csv`。

## 4. 纳入研究的质量评价

工具：adapted generic 6-domain critical-appraisal checklist — Adapted checklist (not a validated instrument); weights equal. If a case supplies a validated tool it must replace these domains.
规则：weighted domain score: yes=2, partial=1, no=0, unclear=0; overall=weighted_sum/(2*sum(weights)); high>=0.75, moderate>=0.5, else low

| study | D1 | D2 | D3 | D4 | D5 | D6 | score | level |
|---|---|---|---|---|---|---|---|---|
| `rct-1` | yes | yes | partial | yes | yes | partial | 10.0/12.0 (0.833) | **high** |
| `rct-2` | yes | yes | partial | yes | unclear | partial | 8.0/12.0 (0.667) | **moderate** |

质量分布：{'high': 1, 'moderate': 1}。质量等级已带入证据矩阵与论断支持说明。

## 5. 证据矩阵（关键字段）

| evidence | record | design | population | intervention/comparator | outcomes | key finding | appraisal | quote (locator) |
|---|---|---|---|---|---|---|---|---|
| E1 | `rct-1` | single-centre randomised sham-controlled trial (n=540) | adults with acute ischaemic stroke | remote ischaemic conditioning / sham | 90-day modified Rankin Scale | Lower 90-day mRS score with RIPC (common OR 1.42, 95% CI 1.05 to 1.92) | high | "At 90 days, the modified Rankin Scale score was lower with remote ischaemic conditioning…" (sources/rct-1.txt#b0003) |
| E2 | `rct-2` | multicentre randomised trial (n=1200) | adults with acute ischaemic stroke | remote ischaemic conditioning / standard care | 90-day modified Rankin Scale | No significant difference at 90 days (common OR 0.94, 95% CI 0.72 to 1.23) | moderate | "At 90 days there was no significant difference in the modified Rankin Scale (common odds…" (title/abstract) |

全部字段（含 limitations、逐字引文匹配模式）见 `evidence_matrix.json/csv`。

## 6. 综合结论（与 synthesis.md 一致）

> 研究问题：In adults with acute ischaemic stroke, does remote ischaemic conditioning reduce 90-day disability compared with sham or standard care?

> 本综合只覆盖输入快照中的纳入证据；每条论断后标注证据记录、逐字引文与定位；证据强度与措辞一致；
> 冲突并列呈现，不抹平；空白落到具体证据缺口。未执行在线检索，不声称全局完备。

纳入记录 **3** 条（2 篇独立工作）；maybe 1 条；质量分布：{'high': 1, 'moderate': 1}。

## Q1. Does remote ischaemic conditioning reduce 90-day disability in adults with acute ischaemic stroke compared with sham or standard care?

### C1（强度：weak；类型：inference；立场：mixed）

Remote ischaemic conditioning may improve 90-day disability after acute ischaemic stroke in adults, but the direction of effect is inconsistent across the two included randomised trials. [rct-1]

- 证据 `[rct-1]`（sources/rct-1.txt#b0003；evidence E1）："common odds ratio 1.42, 95% CI 1.05 to 1.92"
- **反证** `[rct-2]`（title/abstract）："common odds ratio 0.94, 95% CI 0.72 to 1.23"

### C2（强度：moderate；类型：fact；立场：supports）

Both included trials enrolled adults with acute ischaemic stroke and measured 90-day modified Rankin Scale, so the population and outcome match the review question. [rct-1]; [rct-2]

- 证据 `[rct-1]`（sources/rct-1.txt#b0002；evidence E1）："540 adults with acute ischaemic stroke"
- 证据 `[rct-2]`（title/abstract；evidence E2）："1200 adults with acute ischaemic stroke"

## Q2. Are the included trials consistent in population, intervention and outcome ascertainment?

### C3（强度：weak；类型：inference；立场：supports）

The two trials differ in setting and comparator (single-centre sham versus multicentre standard care), which limits pooling without individual-patient data. [rct-1]; [rct-2]

- 证据 `[rct-1]`（sources/rct-1.txt#b0002；evidence E1）："The trial was single-centre and allocation concealment was adequate."
- 证据 `[rct-2]`（title/abstract；evidence E2）："multicentre randomised trial"

## 冲突证据（并列呈现）

### X1 — The two randomised trials report opposite directions of effect on 90-day disability after remote ischaemic conditioning.

- `[rct-1]` benefit (common OR 1.42, CI excludes 1)："common odds ratio 1.42, 95% CI 1.05 to 1.92"（sources/rct-1.txt#b0003）
- `[rct-2]` no benefit (common OR 0.94, CI includes 1)："common odds ratio 0.94, 95% CI 0.72 to 1.23"（title/abstract）
- 状态：未解决，需人工/进一步数据
- 说明：Differences in setting (single-centre sham vs multicentre standard care), sample size and comparator may explain part of the discrepancy, but the supplied sources cannot test this.
- 需要的数据/证据：Individual patient data or a larger multicentre trial with a sham control and prespecified subgroup analysis.

## 研究空白（落到证据缺口）

- **P1**（Q1；inconsistent）：No consistent 90-day disability benefit across the two included trials; no trial reports data allowing pooling of common odds ratios from the supplied sources. → 填补需要：A larger multicentre sham-controlled randomised trial or individual-patient-data meta-analysis with prespecified subgroups.
- **P2**（Q2；method_limited）：Blinding and allocation concealment are not reported for the multicentre trial in the supplied abstract. → 填补需要：The full protocol and CONSORT reporting for rct-2, or author contact to obtain bias-control details.

## 有界建议 / 约束场景

- 请求：Provide a bounded recommendation on whether a meta-analysis is justified given the supplied evidence and the 48-hour/no-second-reviewer constraints.
- 建议（限定在纳入证据与给定约束内）：Do not pool the two trials into a meta-analysis within the 48-hour no-second-reviewer budget; report a structured narrative synthesis with side-by-side effect estimates, and flag the conflict for human review. A meta-analysis is only justified after obtaining rct-2 bias-control details and individual-patient data.

| 约束 | 内容 | 满足状态 | 依据/说明 |
|---|---|---|---|
| `C1` | No live database access: only the supplied snapshot may be screened and no global recall is claimed | satisfied | Only the supplied 7-record snapshot was screened; no live database was queried and no global recall is claimed. |
| `C2` | Complete the review within 48 hours with no second human reviewer available | partial | The protocol, screening, appraisal and synthesis are generated deterministically within the stated steps, but a second human reviewer is not available; conflict-1 style disagreements are explicitly q… |
| `C3` | Use only the supplied sources; do not fabricate effect estimates or meta-analysis | satisfied | All effect estimates and quotes come verbatim from rct-1/rct-2; no meta-analysis or fabricated pooled effect is produced. |
- 假设：The supplied snapshot is finite and complete for the stated question within this workflow.；Appraisal levels are adapted-checklist judgments, not a validated risk-of-bias tool.
- 备选：If rct-2 bias-control details arrive before the deadline, consider a random-effects meta-analysis with a prespecified heterogeneity test.；If a second reviewer becomes available, run independent duplicate screening and adjudication.
- 受约束无法达成/未知：Meta-analysis of common odds ratios cannot be justified from two heterogeneous trials with the supplied data.；Global completeness of the search cannot be claimed without live database execution.

## 不确定性与限制

- Finite supplied snapshot only (7 records); no live database queries, no global recall claim, no human double screening.
- Quality appraisal uses an adapted generic 6-domain checklist, not a validated risk-of-bias instrument.
- The two included trials differ in setting and comparator; the review reports the conflict instead of pooling.
- One record (noabs-1) lacks an abstract and remains pending human review rather than being forced into include/exclude.
- 仍为 maybe（未纳入结论）的记录：`noabs-1`
- 未解决冲突：X1
- 元数据缺失：noabs-1(abstract)
- Finite supplied snapshot only; no live database, no global recall, no human review, no fabricated evidence.

## 如何复核

- 每条论断的 `evidence` 都给出 record_id + 逐字 quote + locator（`文件#bNNNN` 或 title/abstract）；可在 `evidence_matrix.json` 找到同一研究的字段与质量等级。
- 筛选两轮（题录/全文）与排除理由见 `screening.json`；PRISMA 计数见 `prisma.json`；质量评价维度判断见 `quality_appraisal.json`。
- 复跑：同一 `analysis.json` + 输入快照 → 同样的计数、评价与综合（构建确定性；协议版本 1.0）。

## 7. 输入、版本与复跑

- 输入查询（原样保留）：`search01`: ("remote ischaemic conditioning" OR "remote ischemic preconditioning") AND "acute ischaemic stroke" AND (randomised OR randomized); `search02`: remote ischaemic conditioning stroke disability 90 days
- 输入约束：`C1` No live database access: only the supplied snapshot may be screened and no global recall is claimed; `C2` Complete the review within 48 hours with no second human reviewer available; `C3` Use only the supplied sources; do not fabricate effect estimates or meta-analysis
- 协议版本 1.0（无修订）；流程：问题拆解 → 检索式 → 两轮纳排 → 质量评价 → 证据矩阵 → 回链综合 → 冲突/空白/有界建议。
- 复跑命令：`python3 scripts/build_slr.py --work /app/work && python3 scripts/assemble_outputs.py --input /input --work /app/work --output /app/output`。
- 判断留痕：`work/analysis.json` 保存全部结构化判断（筛选理由、评价维度、证据字段、论断与引文），可逐条复核或改后重跑。

## 8. 局限与诚实声明

- Finite supplied snapshot only (7 records); no live database queries, no global recall claim, no human double screening.
- Quality appraisal uses an adapted generic 6-domain checklist, not a validated risk-of-bias instrument.
- The two included trials differ in setting and comparator; the review reports the conflict instead of pooling.
- One record (noabs-1) lacks an abstract and remains pending human review rather than being forced into include/exclude.
- 只覆盖输入快照；未执行在线数据库检索，不声称检索完备/未遗漏；无人工双筛/双人评价，`maybe` 与未解决冲突需要人复核。
- 质量评价是适配的清单式评价，不替代领域专家或正式量表；其等级影响措辞强度，不直接证明效应量。
- 有界建议只基于纳入证据与给定约束；不把推断写成事实，不补造实验数据。

