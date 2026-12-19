# 文献综述生成报告：从筛选、主题、证据表到可回链草稿

- case_id: `SYN-LR-01`
- 研究问题: In adults with obesity or type 2 diabetes, what are the effects of time-restricted eating on body weight, glycaemic control and cardiometabolic risk, and what mechanisms are supported by the supplied literature?
- 草稿标题: Time-restricted eating and cardiometabolic risk in adults: a structured review of the supplied evidence
- 范围: 给定文献集有限快照（8 条记录）；未在线检索、未全局召回、未人工双筛。

## 1. 筛选标准（先于写作写明）与筛选结果

- 应用顺序：All records screened against the same clause set; include only when I1-I3 are met and no hard exclude applies; duplicates merged but every record screened.
- 冲突处理：Hard exclusion clauses (E1/E2) override inclusion; ambiguous records stay maybe (no_abstract) and never enter the draft as evidence.

| id | 类型 | 条款 | 判定方式 | 优先级 | 硬约束 |
|---|---|---|---|---:|---|
| I1 | include | Adults (>=18 years) with obesity or type 2 diabetes. | Human adult population with obesity or T2D stated in title/abstract. | 1 | False |
| I2 | include | Time-restricted eating or intermittent fasting as the exposure/intervention. | An eating-window or fasting intervention is compared or examined. | 2 | False |
| I3 | include | Reports body weight/body composition, glycaemic control (HbA1c) or insulin sensitivity/cardiometabolic risk. | At least one relevant outcome is reported with a result. | 3 | False |
| E1 | exclude | Animal-only studies, narrative reviews/editorials, protocols without results. | Exclude at screening if design is clearly non-human, non-primary or result-free. | 1 | True |
| E2 | exclude | No relevant human adult outcome reported. | Exclude when no weight/glycaemic/insulin-sensitivity outcome is reported. | 2 | True |

筛选计数：include **5** 条记录（4 篇独立工作）· maybe **1** · exclude **2**；合并重复/版本记录 1 条。

| record | decision | reason codes | quote (locator) | reason | themes | title |
|---|---|---|---|---|---|---|
| `trial-1` | **include** | in_scope, I1, I2, I3 | At 12 weeks, time-restricted eating reduced body weight by 3.1 kg vs 1.2 kg with usual ca… (sources/trial-1.txt#b0003) | Randomised trial in 120 adults with obesity reporting 12-week body weight with 8-hour time-restricted eating versus usual care. | T1 | Time-restricted eating and cardiometabolic risk in adults with obesity: a rando… |
| `preprint-1` | **include** | in_scope, duplicate, I1, I2, I3 | At 12 weeks, time-restricted eating reduced body weight by 3.1 kg vs 1.2 kg (difference -… (title/abstract) | Preprint version of trial-1 (same title, DOI, authors and results); merged into one work for themes/evidence. | T1 | Time-restricted eating and cardiometabolic risk in adults with obesity: a rando… |
| `null-1` | **include** | in_scope, I1, I2, I3 | At 12 months, there was no significant difference in weight change between time-restricte… (title/abstract) | 12-month randomised trial in 300 adults with obesity comparing time-restricted eating with daily caloric restriction and reportin… | T1 | Time-restricted eating in adults with obesity: a 12-month randomised trial |
| `trial-2` | **include** | in_scope, I1, I2, I3 | At 16 weeks, HbA1c decreased by 0.3 percentage points with time-restricted eating versus… (title/abstract) | Randomised trial in 90 adults with type 2 diabetes reporting 16-week HbA1c for early time-restricted eating versus standard dieta… | T2 | Early time-restricted eating in adults with type 2 diabetes: a randomised trial |
| `mech-1` | **include** | in_scope, I1, I2, I3, method_reference | 4 weeks of time-restricted eating improved hepatic insulin sensitivity by 23% compared wi… (title/abstract) | Mechanistic within-person feeding study in 20 adults with obesity reporting hepatic insulin sensitivity under time-restricted eat… | T3 | Time-restricted eating improves hepatic insulin sensitivity in adults: a mechan… |
| `review-1` | **exclude** | E1, not_primary | This narrative review summarises observational and trial evidence on intermittent fasting (title/abstract) | Narrative review, not a primary study and reports no new weight, HbA1c or insulin-sensitivity result. | — | Intermittent fasting and cardiometabolic health: a narrative review |
| `animal-1` | **exclude** | E1, wrong_population | In diet-induced obese mice, 8-hour time-restricted feeding improved glucose tolerance (title/abstract) | Diet-induced obese mice, not human adults; animal-only study. | — | Time-restricted feeding improves glucose tolerance in diet-induced obese mice |
| `noabs-1` | **maybe** | no_abstract, E1 | — () | No abstract supplied; title indicates a pilot study protocol, so results and eligibility cannot be verified. | — | Time-restricted eating in adults with obesity: protocol for a pilot randomised… |

- 排除理由分布：E1=2; not_primary=1; wrong_population=1

## 2. 主题归纳（从文献中长出来，不是通用框架）

| theme | 名称 | 定义 | 纳入规则 | 边界 | 成员 | 子主题 | 重叠声明 |
|---|---|---|---|---|---|---|---|
| T1 | **Weight change with time-restricted eating in adults with obesity** | Trials in adults with obesity reporting body weight change under time-restricted eating compared with usual care or daily caloric restriction, including short-… | Included human trial in adults with obesity with a weight or body-composition outcome under a time-restricted eating window. | Excludes glycaemic-only trials in type 2 diabetes and mechanistic feeding studies without weight change outcomes. | trial-1, preprint-1, null-1 | short-term weight loss (12 weeks), longer-term comparison with caloric restrict… | — |
| T2 | **Glycaemic control in adults with type 2 diabetes** | Randomised trials in adults with type 2 diabetes reporting HbA1c or glucose outcomes under early time-restricted eating versus standard dietary advice. | Included human trial in adults with type 2 diabetes with an HbA1c or glucose outcome under an eating-window intervention. | Excludes trials in adults with obesity without diabetes and mechanistic studies in non-diabetic adults. | trial-2 |  | — |
| T3 | **Mechanistic evidence on hepatic insulin sensitivity** | Mechanistic human feeding studies testing whether time-restricted eating changes hepatic insulin sensitivity independent of weight loss. | Included human mechanistic feeding study reporting insulin sensitivity under an isocaloric time-restricted versus control eating window. | Excludes clinical trials reporting only weight or HbA1c and excludes animal studies. | mech-1 |  | — |

覆盖：4/4 篇纳入工作已归入主题；未覆盖：无。

## 3. 证据表（可定位、可回链）

| evidence | record | theme | design | population | intervention/comparator | outcomes | key finding | strength | quote (locator) |
|---|---|---|---|---|---|---|---|---|---|
| E1 | `trial-1` | T1 | single-centre randomised controlled trial (n=120, 12 weeks) | adults with obesity | 8-hour time-restricted eating / usual care | body weight change at 12 weeks | Greater weight loss with time-restricted eating (-1.9 kg difference, 95% CI -2.8 to -1.0) | moderate | "At 12 weeks, time-restricted eating reduced body weight by 3.1 kg vs 1.2 kg with usual ca…" (sources/trial-1.txt#b0003) |
| E2 | `null-1` | T1 | 12-month randomised trial (n=300) | adults with obesity | time-restricted eating / daily caloric restriction | weight change at 12 months | No significant difference versus daily caloric restriction (-0.2 kg, 95% CI -1.3 to 0.9) | moderate | "At 12 months, there was no significant difference in weight change between time-restricte…" (title/abstract) |
| E3 | `trial-2` | T2 | randomised trial (n=90, 16 weeks) | adults with type 2 diabetes | early time-restricted eating (08:00-15:00) / standard dietary advice | HbA1c change at 16 weeks | HbA1c -0.2 percentage points lower than standard advice (95% CI -0.4 to 0.0) | weak | "At 16 weeks, HbA1c decreased by 0.3 percentage points with time-restricted eating versus…" (title/abstract) |
| E4 | `mech-1` | T3 | within-person mechanistic feeding study (n=20, 4 weeks) | adults with obesity | time-restricted eating / matched isocaloric eating window | hepatic insulin sensitivity | 23% improvement in hepatic insulin sensitivity without weight change | moderate | "4 weeks of time-restricted eating improved hepatic insulin sensitivity by 23% compared wi…" (title/abstract) |

完整字段（含 limitations、引文匹配模式）见 `evidence_table.json/csv`。

## 4. 段落—论断—证据对应

### S1 Weight outcomes: short-term loss but inconsistent long-term comparisons（T1）
- 段落 **P1**（12-week weight loss versus 12-month null comparison and unknown cardiovascular outcomes）：claims C1, C2, C3；证据 C1→trial-1; C2→null-1; C3→
### S2 Glycaemic control in type 2 diabetes（T2）
- 段落 **P2**（small HbA1c reduction with confidence interval reaching zero）：claims C4；证据 C4→trial-2
### S3 Mechanistic evidence on hepatic insulin sensitivity（T3）
- 段落 **P3**（hepatic insulin sensitivity improvement without weight change）：claims C5；证据 C5→mech-1

## 5. 综述草稿（与 draft.md 一致）

> 综述草稿 · 基于给定文献集的有限快照（8 条记录；纳入 5 条 / 4 篇独立工作；1 条待定未纳入正文）。
> 引用键 `[record_id]` 可回链到 `evidence_table.json` 的逐字引文与定位；每条论断的强度/类型/立场与段落对应见 `paragraph_map.json`。

This review is based only on the supplied 8-record snapshot (4 included works). It synthesises weight, glycaemic and mechanistic outcomes of time-restricted eating in adults with obesity or type 2 diabetes; no live database search, global completeness or human dual screening is claimed.

## 引言与范围

本综述在既定纳排标准下纳入 4 篇独立工作，按文献实际分布归纳为 3 个主题：**Weight change with time-restricted eating in adults with obesity**（trial-1, preprint-1, null-1）；**Glycaemic control in adults with type 2 diabetes**（trial-2）；**Mechanistic evidence on hepatic insulin sensitivity**（mech-1）。以下各节只陈述纳入证据能够支撑的内容；证据强度不足或存在分歧之处在句中及文末标明。

## Weight outcomes: short-term loss but inconsistent long-term comparisons

Time-restricted eating may reduce body weight over 12 weeks in adults with obesity compared with usual care, but the difference is not consistent with longer-term comparisons against daily caloric restriction. [trial-1]（证据强度：weak；立场：mixed；冲突：X1）（反证：[null-1]） In adults with obesity, a 12-month randomised trial found no significant weight difference between time-restricted eating and daily caloric restriction. [null-1] Whether time-restricted eating reduces cardiovascular events in adults is unknown from the supplied literature. （证据强度：insufficient）

## Glycaemic control in type 2 diabetes

In adults with type 2 diabetes, early time-restricted eating may produce a small reduction in HbA1c compared with standard dietary advice, although the confidence interval reaches zero. [trial-2]（证据强度：weak）

## Mechanistic evidence on hepatic insulin sensitivity

Mechanistic human feeding studies suggest that time-restricted eating improves hepatic insulin sensitivity independently of weight change. [mech-1]（证据强度：weak）

## 争议与不一致（Conflicts）

### X1 — Short-term 12-week weight loss versus a 12-month null comparison against daily caloric restriction; the effect on body weight depends on duration and comparator.

- `[trial-1]` **greater 12-week weight loss versus usual care (-1.9 kg, CI excludes 0)**：“difference -1.9 kg, 95% CI -2.8 to -1.0”（sources/trial-1.txt#b0003）
- `[null-1]` **no 12-month difference versus daily caloric restriction (-0.2 kg, CI includes 0)**：“difference -0.2 kg, 95% CI -1.3 to 0.9”（title/abstract）
- 状态：未解决，需进一步数据/人工复核
- 说明：The trials differ in follow-up (12 weeks vs 12 months) and comparator (usual care vs daily caloric restriction); the supplied sources cannot separate these explanations.
- 需要的数据/证据：A head-to-head randomised trial of time-restricted eating versus daily caloric restriction with >=12-month follow-up and cardiovascular endpoints.

## 研究空白（Gaps）

- **P1 / Weight change with time-restricted eating in adults with obesity**（inconsistent）：Long-term (>=12 months) head-to-head trials are inconsistent and no trial reports cardiovascular events, so the effect of time-restricted eating on cardiometabolic hard outcomes cannot be determined. → 填补需要：A >=12-month randomised trial comparing time-restricted eating with daily caloric restriction and reporting cardiovascular events and adherence.
- **P2 / Glycaemic control in adults with type 2 diabetes**（measurement_gap）：The HbA1c confidence interval reaches zero and continuous glucose monitoring/hypoglycaemia data are missing in adults with type 2 diabetes. → 填补需要：A larger, longer randomised trial reporting continuous glucose monitoring metrics and hypoglycaemia events.

## 局限（Limitations）

- Finite supplied snapshot (8 records, 4 included works); no live search, global recall claim or human dual screening.
- One preprint was merged with its published version; evidence rows are attached to the published record only.
- The type 2 diabetes trial's HbA1c confidence interval reaches zero; the long-term weight comparison is null.
- Mechanistic evidence comes from a small within-person feeding study and is not established in type 2 diabetes.
- Draft rendered from structured claims; literature set is a finite snapshot and may miss relevant studies.
- Confidence intervals for HbA1c and long-term weight include no effect.

## 附：论断—证据对照

| claim | paragraph | strength | type | stance | citations | evidence_ids |
|---|---|---|---|---|---|---|
| C1 | P1 | weak | inference | mixed | trial-1 | E1 |
| C2 | P1 | moderate | fact | supports | null-1 | E2 |
| C3 | P1 | insufficient | unknown | neutral | — | — |
| C4 | P2 | weak | inference | supports | trial-2 | E3 |
| C5 | P3 | weak | inference | supports | mech-1 | E4 |

## 6. 输入、版本与复跑

- 输入查询（原样保留）：`search01`: ("time-restricted eating" OR "time restricted feeding" OR "intermittent fasting") AND (obesity OR "type 2 diabetes"); `search02`: time-restricted eating HbA1c weight adults randomised
- 流程：写定 standard → 逐条筛选 → 主题归纳 → 证据表 → 论断（带引文/强度/类型/立场）→ 段落映射 → 渲染草稿。
- 复跑：`python3 scripts/build_lr.py --work /app/work && python3 scripts/assemble_outputs.py --input /input --work /app/work --output /app/output`；同一 `analysis.json` + 快照 → 相同草稿与计数（渲染确定性）。
- 判断留痕：`work/analysis.json` 保存全部筛选理由、主题定义、证据字段、论断与段落安排，可逐条复核或改后重跑。

## 7. 诚实声明

- 只覆盖给定文献快照；未执行在线检索/全局召回/人工双筛；`maybe` 记录未进入正文结论。
- 草稿由结构化论断渲染，引用键可回链到逐字证据；论断强度与措辞由门禁校验；冲突并列呈现，空白落到证据缺口。
- 不输出平台分数或未发生的对照；不补造文献、数据或效应量。

