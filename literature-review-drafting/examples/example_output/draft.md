# Time-restricted eating and cardiometabolic risk in adults: a structured review of the supplied evidence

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

