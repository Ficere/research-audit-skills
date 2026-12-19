# 综合结论（证据回链版）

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

