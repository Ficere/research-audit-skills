# 科研选题与创新性评估报告 — SYN-TOPIC-01

- 生成时间：2026-12-19T00:44:47Z
- 评估完整度状态：**ok**（`ok`=六类覆盖齐全且无 `unclear` 创新点；`partial`=有缺口/待定；`failed`=缺评估或记录）
- 可行性结论：**conditionally_feasible**

## 0. 决策摘要

- 可检验问题：On the provided 1,200-abstract materials-science corpus with fixed splits, hybrid BM25+dense + cross-encoder reranking achieves higher recall@20 and F1 than BM25 alone by at least the pre-specified margin.
- 可证伪条件：if hybrid+reranker does not exceed BM25 by the pre-specified margin on held-out labels, the claim is false
- 创新点判定：本次共 3 条，covered=1；partially_covered=1；not_covered_in_scope=1；unclear=0。`not_covered_in_scope` 仅表示在所给记录范围内未覆盖，不表示全球首创。
- 可行性：conditionally_feasible；条件 3 条、阻断 0 条。

## 1. 研究问题定义（可检验）

| 要素 | 内容 |
|---|---|
| 研究对象 (object) | title/abstract screening of small materials-science corpora (<= 5,000 abstracts) |
| 关键变量/干预 (variables) | ["retrieval pipeline: BM25 vs hybrid BM25+dense with cross-encoder reranking", "evaluation metric: recall@20 and F1"] |
| 比较基线 (comparator) | BM25 baseline (R1) under the same corpus and metric |
| 预期结论 (expected_outcome) | hybrid+reranker increases recall@20/F1 over BM25 by a pre-specified margin |
| 可证伪条件 (falsification_condition) | if hybrid+reranker does not exceed BM25 by the pre-specified margin on held-out labels, the claim is false |
| 范围与边界 (scope) | materials-science title/abstract screening, English, provided records only; not full-text QA or annotation-cost outcomes |
| 可检验陈述 (testable_statement) | On the provided 1,200-abstract materials-science corpus with fixed splits, hybrid BM25+dense + cross-encoder reranking achieves higher recall@20 and F1 than BM25 alone by at least the pre-specified margin. |
| 原始研究问题 | Does a hybrid sparse+dense retrieval pipeline with a cross-encoder reranker improve small-corpus title/abstract screening accuracy over BM25 in materials science? |
| 原文定位 | case.json#research_question.original |

## 2. 检索/筛选协议与记录处置

- 纳入规则：["evaluated retrieval/screening component on title/abstract screening", "reports method, data and an evaluation metric"]
- 排除规则：["no screening evaluation", "non-research opinion", "different task (e.g. QA over full texts without screening)"]
- 协议来源：`case.json#screening_protocol`

| record | 决定 | 理由 | 定位 |
|---|---|---|---|
| R1 | include | BM25 baseline for title/abstract screening with recall@20 and WSS@95 evaluation | case.json#records[0].conclusion |
| R2 | include | cross-encoder reranking on title/abstract screening with F1 and recall evaluation | case.json#records[1].conclusion |
| R3 | include | hybrid BM25+dense retrieval on title/abstract screening with recall/nDCG evaluation | case.json#records[2].conclusion |
| R4 | include | labeled screening dataset release; included for the data-novelty claim, no method evaluation | case.json#records[3].conclusion |
| R5 | maybe | screening-adjacent but outcome is workload (labels to 95% recall), not fixed-pipeline accuracy; kept as adjacent | case.json#records[4].conclusion |
| R6 | exclude | full-text question answering, not title/abstract screening (exclusion rule: different task) | case.json#records[5].conclusion |

## 3. 已有工作比较矩阵

| record | 任务 | 方法 | 数据 | 评价 | 结论 | 可比性 | 不可比原因 | 定位 |
|---|---|---|---|---|---|---|---|---|
| R1 | title/abstract screening prioritization | BM25 | 3,000 English abstracts | recall@20, WSS@95 | BM25 strong baseline, recall@20 0.62 | comparable | — | case.json#records[0].conclusion |
| R2 | title/abstract screening prioritization | BM25 first stage + cross-encoder reranker | 5,000 English abstracts | F1, recall@20 | reranking +12 F1 over BM25 | comparable | — | sources/R2_reranker.md#b0003 |
| R3 | title/abstract screening prioritization | hybrid BM25+dense retrieval | 2,500 biomedical abstracts | recall@20, nDCG@10 | no recall gain over dense alone; reranking not tested | partially_comparable | hybrid first stage without reranking; different corpus and metric set | sources/R3_hybrid.md#b0006 |
| R4 | labeled dataset release for screening | manual dual annotation | 1,200 English abstracts | inter-annotator agreement 0.82 | small English-only labeled screening dataset | partially_comparable | data contribution only; no method accuracy comparison | case.json#records[3].conclusion |
| R5 | reducing screening workload under annotation budget | active learning | 4,000 abstracts across two reviews | labels to 95% recall | 30% fewer labels; fixed-pipeline accuracy not evaluated | not_comparable | outcome is annotation cost, not screening accuracy of a fixed retrieval pipeline | case.json#records[4].conclusion |

### 最近邻工作

| record | 关系 | 重叠 | 差异 | 定位 |
|---|---|---|---|---|
| R2 | closest | ["title/abstract screening", "BM25 first stage", "reranking evaluated"] | ["no dense retrieval stage", "different corpus; does not release labels"] | sources/R2_reranker.md#b0003 |
| R3 | closest | ["title/abstract screening", "hybrid BM25+dense retrieval"] | ["reranker not evaluated", "biomedical corpus", "no labeled dataset release"] | sources/R3_hybrid.md#b0006 |
| R1 | adjacent | ["BM25 baseline", "screening metrics"] | ["no reranking or hybrid retrieval", "not materials science"] | case.json#records[0].conclusion |
| R4 | adjacent | ["labeled screening data"] | ["data-only contribution", "no retrieval or reranking evaluation"] | case.json#records[3].conclusion |

## 4. 创新点识别

| claim | 陈述 | 类型 | 判定 | 被谁覆盖 | 理由 | 定位 |
|---|---|---|---|---|---|---|
| C1 | A hybrid BM25+dense pipeline with cross-encoder reranking improves small-corpus screening accuracy over BM25. | method | partially_covered | ["R2", "R3"] | Both components are individually covered in screening (R2 reranking; R3 hybrid first stage), but no provided record evaluates their combination on a small materials-science corpus. | sources/R2_reranker.md#b0003 |
| C2 | A labeled screening dataset of about 1,200 abstracts is released. | data | covered | ["R4"] | R4 already releases a 1,200-abstract labeled screening dataset (English-only). | case.json#records[3].conclusion |
| C3 | No provided record evaluates hybrid screening deployment in materials science (within the provided records). | application_transfer | not_covered_in_scope | [] | Within the provided records, R1-R4 are not materials-science deployments; this is a gap in the provided evidence, not a global novelty claim. | case.json#records[5].conclusion |

判定口径：`covered`=已有工作已覆盖；`partially_covered`=部分要素相似但存在差异；`not_covered_in_scope`=仅在本包给定记录范围内未找到覆盖（必须写明范围，不等于全球首创）；`unclear`=证据不足。

## 5. 可行性判断

**结论：conditionally_feasible**

| 前提 | 类别 | 状态 | 证据 | 说明 |
|---|---|---|---|---|
| labeled screening corpus | data | supported | case.json#records[3].data | 1,200 labeled English abstracts available (R4/constraint); materials-science labels must be checked |
| single GPU for 2 weeks | compute | assumed | — | no GPU reservation yet; schedule must be confirmed before comparing rerankers |
| one research assistant for 3 months | personnel | supported | case.json#constraints[2].status | RA time confirmed for annotation support |
| annotation time for 200 calibration abstracts | time | assumed | — | estimated at 2 weeks; to be confirmed with the RA |
| BM25 baseline implementation | experiment | supported | case.json#records[0].method | BM25 baseline evaluated in R1; can be re-run locally |

**条件**：
- Confirm the single-GPU reservation before starting reranker experiments (assumed compute).
- Confirm RA availability and the two-week annotation estimate for 200 calibration abstracts (assumed time).
- Pre-register the inclusion/exclusion protocol and the primary metric (recall@20 or F1) before running.

前提状态：`supported`=有材料/记录支持；`assumed`=当前按假设成立、必须写清条件；`missing`=缺失；`blocked`=明确受限。

## 6. 冲突证据与取舍

| id | 涉及记录/主张 | 冲突 | 处置 | 理由 | 定位 |
|---|---|---|---|---|---|
| CF1 | ["R2", "R3"] | R2 reports cross-encoder reranking +12 F1 over BM25; R3 reports hybrid BM25+dense gives no recall gain over dense alone and did not evaluate reranking. | kept_as_conflict | Different pipelines, corpora and metrics (F1 vs recall@20); cannot be combined into a single conclusion; keep both and test the exact combination. | ["case.json#records[1].conclusion", "case.json#records[2].conclusion"] |

处置：`kept_as_conflict`=并列保留不裁决；`source_preferred`=因来源/方法质量择优（写理由）；`insufficient`=证据不足，留给后续核实。

## 7. 研究空白与六类覆盖

| 空白/缺口 | 证据 | 说明 |
|---|---|---|
| No provided record evaluates the exact hybrid BM25+dense + cross-encoder reranker combination on a small materials-science screening corpus, nor reports the interaction between the two stages. | ["case.json#records[1].conclusion", "case.json#records[2].conclusion", "sources/R2_reranker.md#b0003"] | Gap is relative to the provided records; a global literature search is still required. |
| No provided record reports sensitivity of screening accuracy to corpus size (<=1,200 vs 5,000 abstracts). | ["case.json#records[0].conclusion", "case.json#records[1].conclusion"] | R1 uses 3,000, R2 uses 5,000, R4 releases 1,200; no head-to-head size study. |

| 覆盖类别 | 状态 | 证据 |
|---|---|---|
| question_definition | covered | ["case.json#research_question.original"] |
| search_coverage | covered | ["case.json#screening_protocol.include[0]", "case.json#records[0].title"] |
| evidence_backlink | covered | ["sources/R2_reranker.md#b0003", "sources/R3_hybrid.md#b0006"] |
| conflict_evidence | covered | ["case.json#conflicts[0].issue"] |
| synthesis | covered | ["case.json#records[2].conclusion", "case.json#records[1].conclusion"] |
| research_gap | covered | ["case.json#records[2].conclusion", "case.json#records[3].conclusion"] |

“检索未命中”只作为**给定记录范围内**的空白陈述；不得写成全球尚无人研究或首创。

## 8. 不确定性、限制与边界

- 不确定性：The effect of the exact hybrid+reranker combination is not measured in the provided records; R2 and R3 test different components.
- 不确定性：Global literature coverage is not established; only the provided records were screened.
- 不确定性：Materials-science labels in a 1,200-abstract corpus are not confirmed in the constraints; the dataset constraint may refer to a general corpus.
- 限制：Synthetic self-check case (6 records); organizer cases contain real source records and are not represented here.
- 限制：No live database search was performed; screening decisions rely on the provided protocol and records.
- 限制：No experiments were run; feasibility is a judgement from stated constraints, not a completed pilot.
- 评估仅基于 /input 提供的记录与材料；未进行联网全库检索，未运行新实验；所有文献存在性/结论以提供材料为准。

## 9. 复跑

```bash
python3 /skills/weekly-skill/scripts/probe_env.py --work /app/work --input /input
python3 /skills/weekly-skill/scripts/discover_input.py --work /app/work --input /input
python3 /skills/weekly-skill/scripts/extract_sources.py --work /app/work --input /input
# 读 materials.txt / records.json → 写 work/assessment.json
python3 /skills/weekly-skill/scripts/validate_assessment.py --work /app/work --input /input
python3 /skills/weekly-skill/scripts/assemble_outputs.py --work /app/work --input /input --output /app/output
```

每条判断都带 `locator`，可按 `文件#块号`/`文件#L行`/`case.json#路径` 回到材料；证据矩阵 `evidence_matrix.json` 汇总每条记录的筛选、比较、最近邻与创新点引用。
