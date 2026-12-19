# Verification report — SELF-CLAIMS-01

- 生成时间（UTC）：2026-12-19T00:57:09Z
- 状态：`ok`；校验：`PASS`（passed 0, violations 0）
- 输入：8 条待核验论断（问题，不是事实）→ 9 个可独立核验的子判断；2 个来源（53 句候选）
- 判定分布：supported 2 / partially_supported 2 / contradicted 3 / insufficient_evidence 2；冲突 1

## 1. 总览

| 论断 | 子判断 | 判定 | 限定性判定 |
|---|---|---|---|
| C1: In the 2024 trial of 64 healthy adults, rhythmic light reduced sleep onset latency by 7.5  | C1.A1 = supported | supported | supported |
| C2: In the 2024 trial of 64 healthy adults, rhythmic light increased sleep onset latency by 7. | C2.A1 = contradicted | contradicted | contradicted |
| C3: Rhythmic light reduced sleep onset latency by 7.5 minutes in older adults with insomnia. | C3.A1 = partially_supported | partially_supported | partially_supported |
| C4: Rhythmic light improved memory performance after 12 months. | C4.A1 = insufficient_evidence | insufficient_evidence | insufficient_evidence |
| C5: In the 2024 trial, rhythmic light reduced sleep onset latency (p=0.004) and increased tota | C5.A1 = supported; C5.A2 = contradicted | partially_supported | partially_supported |
| C6: Rhythmic light reduces sleep onset latency in adults. | C6.A1 = partially_supported | partially_supported | partially_supported — supported in the 2024 healthy-adult trial but opposite dir |
| C7: In the 2024 trial, rhythmic light did not reduce sleep onset latency. | C7.A1 = contradicted | contradicted | contradicted |
| C8: Rhythmic light causes lasting improvements in sleep quality. | C8.A1 = insufficient_evidence | insufficient_evidence | insufficient_evidence |

## 2. 证据卡片（论断 → 子判断 → 证据 → 判定 → 理由）

### EC-C1.A1 · supported · confidence=high

- **原论断**：In the 2024 trial of 64 healthy adults, rhythmic light reduced sleep onset latency by 7.5 minutes compared with dim light (p=0.004).
- **子判断 [comparison]**：In the 2024 trial of 64 healthy adults, rhythmic light reduced sleep onset latency by 7.5 minutes compared with dim light (p=0.004).
- **保留约束**：comparator=reduced；direction=decrease；significance=p=0.004；quantities=64, 7.5 minutes, p=0.004；scope=of 64 healthy adults；conditions=In the 2024 trial of 64 healthy adults; compared with dim light (p=0
- **判定理由**：The 2024 trial enrolled 64 healthy adults and reported that rhythmic light reduced sleep onset latency by 7.5 minutes (95% CI 4.1-10.9; p=0.004) versus dim light; scope, direction and all quantities are present.
  - [supports] `S1:p1:b0003@0-172` (section: Abstract)：'In the 2024 trial, sixty-four healthy adults aged 18-45 years completed a randomized crossover trial of a 7-day rhythmic light condition versus a 7-day dim light condition.'
  - [supports] `S1:p1:b0003@173-285` (section: Abstract)：'Rhythmic light reduced sleep onset latency by 7.5 minutes (95% CI 4.1 to 10.9; p=0.004) compared with dim light.'

### EC-C2.A1 · contradicted · confidence=high

- **原论断**：In the 2024 trial of 64 healthy adults, rhythmic light increased sleep onset latency by 7.5 minutes compared with dim light.
- **子判断 [comparison]**：In the 2024 trial of 64 healthy adults, rhythmic light increased sleep onset latency by 7.5 minutes compared with dim light.
- **保留约束**：comparator=increased；direction=increase；quantities=64, 7.5 minutes；scope=of 64 healthy adults；conditions=In the 2024 trial of 64 healthy adults; compared with dim light
- **判定理由**：The source reports a reduction of 7.5 minutes, not an increase; the comparator direction is explicitly opposite to the claim while the trial, population and quantity match.
  - [contradicts] `S1:p1:b0003@173-285` (section: Abstract)：'Rhythmic light reduced sleep onset latency by 7.5 minutes (95% CI 4.1 to 10.9; p=0.004) compared with dim light.'

### EC-C3.A1 · partially_supported · confidence=medium

- **原论断**：Rhythmic light reduced sleep onset latency by 7.5 minutes in older adults with insomnia.
- **子判断 [comparison]**：Rhythmic light reduced sleep onset latency by 7.5 minutes in older adults with insomnia.
- **保留约束**：comparator=reduced；direction=decrease；quantities=7.5 minutes；scope=in older adults；conditions=in older adults with insomnia
- **判定理由**：The 7.5-minute reduction was observed in healthy adults aged 18-45; the trial explicitly did not test older adults or people with insomnia, so the population scope is not supported.
  - [supports] `S1:p1:b0003@173-285` (section: Abstract)：'Rhythmic light reduced sleep onset latency by 7.5 minutes (95% CI 4.1 to 10.9; p=0.004) compared with dim light.'
- **限制/未覆盖**：population scope (older adults with insomnia) not studied; source enrolled healthy adults aged 18-45
- **无法由原文确定**：effect in older adults with insomnia

### EC-C4.A1 · insufficient_evidence · confidence=low

- **原论断**：Rhythmic light improved memory performance after 12 months.
- **子判断 [comparison]**：Rhythmic light improved memory performance after 12 months.
- **保留约束**：comparator=improved；direction=increase；quantities=12 months；scope=after 12 months；conditions=after 12 months
- **判定理由**：The source says memory performance was not assessed and there was no follow-up beyond 14 days; the claim is unsupported rather than disproved.
- **限制/未覆盖**：memory performance not measured; no 12-month follow-up
- **无法由原文确定**：memory performance after 12 months

### EC-C5.A1 · supported · confidence=high

- **原论断**：In the 2024 trial, rhythmic light reduced sleep onset latency (p=0.004) and increased total sleep time.
- **子判断 [comparison]**：In the 2024 trial, rhythmic light reduced sleep onset latency (p=0.004)
- **保留约束**：comparator=reduced；direction=decrease；significance=p=0.004；quantities=p=0.004；conditions=In the 2024 trial; In the 2024 trial,
- **判定理由**：The 2024 trial reported a reduction in sleep onset latency with p=0.004; direction and significance match the claim.
  - [supports] `S1:p1:b0003@173-285` (section: Abstract)：'Rhythmic light reduced sleep onset latency by 7.5 minutes (95% CI 4.1 to 10.9; p=0.004) compared with dim light.'

### EC-C5.A2 · contradicted · confidence=high

- **原论断**：In the 2024 trial, rhythmic light reduced sleep onset latency (p=0.004) and increased total sleep time.
- **子判断 [comparison]**：In the 2024 trial, increased total sleep time.
- **保留约束**：comparator=increased；direction=increase；conditions=In the 2024 trial; In the 2024 trial,
- **判定理由**：The 2024 trial reports that total sleep time did not differ between conditions (p=0.41), which refutes the asserted increase in total sleep time.
  - [contradicts] `S1:p1:b0003@286-346` (section: Abstract)：'Total sleep time did not differ between conditions (p=0.41).'

### EC-C6.A1 · partially_supported · confidence=medium

- **原论断**：Rhythmic light reduces sleep onset latency in adults.
- **子判断 [comparison]**：Rhythmic light reduces sleep onset latency in adults.
- **保留约束**：comparator=reduces；direction=decrease；scope=in adults；conditions=in adults
- **判定理由**：The 2024 trial supports a reduction in adults, while a second community cohort reports an increase; both sources are kept with locations and the verdict is qualified, not averaged.
  - [supports] `S1:p1:b0003@173-285` (section: Abstract)：'Rhythmic light reduced sleep onset latency by 7.5 minutes (95% CI 4.1 to 10.9; p=0.004) compared with dim light.'
  - [contradicts] `S2:p1:b0016@87-162` (section: Abstract)：'In this cohort, rhythmic light increased sleep onset latency by 2.1 minutes'
  - （冲突源）`S2:p1:b0016@87-162`：'In this cohort, rhythmic light increased sleep onset latency by 2.1 minutes'
- **限制/未覆盖**：sources disagree on direction; population/device/protocol differ
- **无法由原文确定**：which direction generalizes outside these two cohorts

### EC-C7.A1 · contradicted · confidence=high

- **原论断**：In the 2024 trial, rhythmic light did not reduce sleep onset latency.
- **子判断 [numeric]**：In the 2024 trial, rhythmic light did not reduce sleep onset latency.
- **保留约束**：direction=decrease；negation=true；conditions=In the 2024 trial; In the 2024 trial,
- **判定理由**：The claim negates the reduction, but the 2024 trial affirmatively reports a 7.5-minute reduction with p=0.004; the affirmative result refutes the negative claim.
  - [contradicts] `S1:p1:b0003@173-285` (section: Abstract)：'Rhythmic light reduced sleep onset latency by 7.5 minutes (95% CI 4.1 to 10.9; p=0.004) compared with dim light.'

### EC-C8.A1 · insufficient_evidence · confidence=low

- **原论断**：Rhythmic light causes lasting improvements in sleep quality.
- **子判断 [causal]**：Rhythmic light causes lasting improvements in sleep quality.
- **保留约束**：direction=increase；conditions=in sleep quality
- **判定理由**：The source did not measure long-term sleep quality and did not test causal mechanisms; the causal claim is unsupported, not experimentally disproved.
- **限制/未覆盖**：long-term sleep quality not measured；causal mechanisms not tested
- **无法由原文确定**：lasting causal effect on sleep quality

## 3. 来源冲突

- C6/C6.A1：支持方 `S1:p1:b0003@173-285` vs 反对方 `S2:p1:b0016@87-162`；判定 partially_supported（partially_supported — supported in the 2024 healthy-adult trial but opposite direction in the community cohort; both locations kept）

## 4. 证据不足 / 部分支持 / 限制

- C2/C2.A1 [contradicted]：The source reports a reduction of 7.5 minutes, not an increase; the comparator direction is explicitly opposite to the claim while the trial, population and quantity match.
- C3/C3.A1 [partially_supported]：The 7.5-minute reduction was observed in healthy adults aged 18-45; the trial explicitly did not test older adults or people with insomnia, so the population scope is not supported.
- C4/C4.A1 [insufficient_evidence]：The source says memory performance was not assessed and there was no follow-up beyond 14 days; the claim is unsupported rather than disproved.
- C5/C5.A2 [contradicted]：The 2024 trial reports that total sleep time did not differ between conditions (p=0.41), which refutes the asserted increase in total sleep time.
- C6/C6.A1 [partially_supported]：The 2024 trial supports a reduction in adults, while a second community cohort reports an increase; both sources are kept with locations and the verdict is qualified, not averaged.
- C7/C7.A1 [contradicted]：The claim negates the reduction, but the 2024 trial affirmatively reports a 7.5-minute reduction with p=0.004; the affirmative result refutes the negative claim.
- C8/C8.A1 [insufficient_evidence]：The source did not measure long-term sleep quality and did not test causal mechanisms; the causal claim is unsupported, not experimentally disproved.

## 5. 方法与诚实边界

- 拆得开：`split_claims.py` 按句号/分号/转折与条件并列拆子判断，提取比较方向、否定、显著性、数量、范围、条件；组织方若提供 pre-split 则优先。
- 找得到：`retrieve_evidence.py` 句级/两句窗口检索，候选带 `locator`（`S源:p页:b块@起-止`）与逐字引文；`validate_assessment.py` 逐字复核。
- 判得准：四级判定（supported/partially_supported/contradicted/insufficient_evidence）；主题相关不等于支持；反证需明确相反信号；冲突并列双方位置并给限定性判定。
- 说得清：范围/样本/条件/因果 vs 关联/无法由原文确定写入每张卡与 uncertainties。
- 限制：only provided sources were used; no external literature lookup
- 限制：Verdicts are based only on the provided source materials; no external literature, retraction or supplementary-data lookup was performed.
- 限制：Unsupported extrapolation is reported as insufficient_evidence/partially_supported, never as experimentally disproved.
- 限制：Minimal-sufficient evidence is a single sentence or contiguous two-sentence window in one block; full context must be read for interpretation.
