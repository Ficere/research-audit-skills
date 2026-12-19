# 科研问题驱动检索报告

- case_id: `SYN-SEARCH-01`
- 状态: **ok**
- 研究问题: Does graph neural network (GNN) pretraining improve molecular property prediction compared with training from scratch, and what mechanisms explain any gain?
- 约束: 年份窗口 2018–2024；必须设计 -；证据要求: each must-have subquestion needs at least 2 independent included records
- 范围: 仅 /input 保留快照（3 个数据文件，10 条去重记录）；不联网、不声称全局召回
- 结果: 总 10 条记录被逐条筛选（include 8 / maybe 0 / exclude 2）；子问题 5 个（covered 5 / partial 0 / gap 0）；未解决冲突 3 个

## 1. 问题拆解

| 子问题 | facet | 优先级 | 证据要求 | 拆解方式 |
|---|---|---|---|---|
| S1: What does the available evidence show about: Does graph neural network (GNN) pretraining improve molecular property prediction compared with training  | core | must | at least 2 independent included records covering the main concepts | derived |
| S2: What mechanisms or pathways explain the effect described in: Does graph neural network (GNN) pretraining improve molecular property prediction compare | mechanism | must | at least 2 independent included records covering the main concepts | derived |
| S3: What is the direction and size of the comparison/effect in: Does graph neural network (GNN) pretraining improve molecular property prediction compared | comparison | must | at least 2 independent included records covering the main concepts | derived |
| S4: Which methods, datasets or measurement choices are used to study this, and how are outcomes measured? Question: Does graph neural network (GNN) pretra | methods | should | at least 1 included record | derived |
| S5: What counter-evidence, negative results, conflicts or limitations exist for: Does graph neural network (GNN) pretraining improve molecular property pr | counter | should | at least 1 included record | derived |

概念: C1=graph neural network；C2=pretraining；C3=molecular property prediction。

假设与待确认: subquestions derived by deterministic facet rules from the question text; review/edit question_breakdown.json or pass case subquestions

## 2. 术语扩展与查询计划

| 概念 | 变体数 | 变体（来源） |
|---|---|---|
| C1 graph neural network | 6 | graph neural network[case]; GNN[case]; graph neural networks[case]; graph-neural-network[rule:hyphen]; GNNs[rule:plural]; graph-neural-networks[rule:hyphen] |
| C2 pretraining | 8 | pretraining[case]; pre-training[case]; self-supervised pretraining[case]; PT[rule:acronym]; pre training[rule:hyphen]; SSP[rule:acronym]; self-supervized pretraining[rule:spelling]; self supervised pretraining[rule:hyphen] |
| C3 molecular property prediction | 10 | molecular property prediction[case]; molecular property[case]; property prediction[case]; MPP[rule:acronym]; molecular-property-prediction[rule:hyphen]; MP[rule:acronym]; molecular properties[rule:plural]; molecular-property[rule:hyphen] |

查询计划（实际提供的查询输入不重写；planned 查询为可执行的布尔模板）:

| round | 目标 | 查询数(provided/planned) |
|---|---|---|
| 1 | core-concept queries for every subquestion | 18 (3/15) |
| 2 | facet-specific gap queries (mechanism/method/counter-evidence/limitation) | 6 (0/6) |

| query_id | 来源 | 数据库 | 子问题 | 查询式 | 命中(unique/incl+may) | precision |
|---|---|---|---|---|---|---|
| q1 | provided | openalex | S1 | graph neural network pretraining molecular property prediction | 3/2 | 0.667 |
| q2 | provided | europepmc | S1 | GNN self-supervised pretraining molecular property | 5/5 | 1.0 |
| q3 | provided | pubmed | S1 | graph neural network pretraining limitations negative results | 4/3 | 0.75 |
| P1-01 | planned | openalex | S1 | (graph neural network OR GNN OR graph neural networks) AND (pretraining OR pre-training OR self-supervised pretraining)  | 0/0 | 0.0 |
| P1-02 | planned | europepmc | S1 | (graph neural network OR GNN OR graph neural networks) AND (pretraining OR pre-training OR self-supervised pretraining)  | 0/0 | 0.0 |
| P1-03 | planned | pubmed | S1 | ("graph neural network"[tiab] OR "GNN"[tiab] OR "graph neural networks"[tiab]) AND ("pretraining"[tiab] OR "pre-training | 0/0 | 0.0 |
| P1-04 | planned | openalex | S2 | (graph neural network OR GNN OR graph neural networks) AND (pretraining OR pre-training OR self-supervised pretraining)  | 0/0 | 0.0 |
| P1-05 | planned | europepmc | S2 | (graph neural network OR GNN OR graph neural networks) AND (pretraining OR pre-training OR self-supervised pretraining)  | 0/0 | 0.0 |
| P1-06 | planned | pubmed | S2 | ("graph neural network"[tiab] OR "GNN"[tiab] OR "graph neural networks"[tiab]) AND ("pretraining"[tiab] OR "pre-training | 0/0 | 0.0 |
| P1-07 | planned | openalex | S3 | (graph neural network OR GNN OR graph neural networks) AND (pretraining OR pre-training OR self-supervised pretraining)  | 0/0 | 0.0 |
| P1-08 | planned | europepmc | S3 | (graph neural network OR GNN OR graph neural networks) AND (pretraining OR pre-training OR self-supervised pretraining)  | 0/0 | 0.0 |
| P1-09 | planned | pubmed | S3 | ("graph neural network"[tiab] OR "GNN"[tiab] OR "graph neural networks"[tiab]) AND ("pretraining"[tiab] OR "pre-training | 0/0 | 0.0 |
| P1-10 | planned | openalex | S4 | (graph neural network OR GNN OR graph neural networks) AND (pretraining OR pre-training OR self-supervised pretraining)  | 0/0 | 0.0 |
| P1-11 | planned | europepmc | S4 | (graph neural network OR GNN OR graph neural networks) AND (pretraining OR pre-training OR self-supervised pretraining)  | 0/0 | 0.0 |
| P1-12 | planned | pubmed | S4 | ("graph neural network"[tiab] OR "GNN"[tiab] OR "graph neural networks"[tiab]) AND ("pretraining"[tiab] OR "pre-training | 0/0 | 0.0 |
| P1-13 | planned | openalex | S5 | (graph neural network OR GNN OR graph neural networks) AND (pretraining OR pre-training OR self-supervised pretraining)  | 0/0 | 0.0 |
| P1-14 | planned | europepmc | S5 | (graph neural network OR GNN OR graph neural networks) AND (pretraining OR pre-training OR self-supervised pretraining)  | 0/0 | 0.0 |
| P1-15 | planned | pubmed | S5 | ("graph neural network"[tiab] OR "GNN"[tiab] OR "graph neural networks"[tiab]) AND ("pretraining"[tiab] OR "pre-training | 0/0 | 0.0 |
| P2-16 | planned | openalex | S2 | (graph neural network OR GNN) AND (pretraining OR pre-training) AND (mechanism OR pathway OR transfer OR representation  | 0/0 | 0.0 |
| P2-17 | planned | europepmc | S2 | (graph neural network OR GNN) AND (pretraining OR pre-training) AND (mechanism OR pathway OR transfer OR representation  | 0/0 | 0.0 |
| P2-18 | planned | openalex | S3 | (graph neural network OR GNN) AND (pretraining OR pre-training) AND (compare OR versus OR effect OR impact OR outcome) | 0/0 | 0.0 |
| P2-19 | planned | europepmc | S3 | (graph neural network OR GNN) AND (pretraining OR pre-training) AND (compare OR versus OR effect OR impact OR outcome) | 0/0 | 0.0 |
| P2-20 | planned | openalex | S4 | (graph neural network OR GNN) AND (pretraining OR pre-training) AND (method OR benchmark OR dataset OR measurement OR ev | 0/0 | 0.0 |
| P2-21 | planned | europepmc | S4 | (graph neural network OR GNN) AND (pretraining OR pre-training) AND (method OR benchmark OR dataset OR measurement OR ev | 0/0 | 0.0 |

无命中的查询: P1-01, P1-02, P1-03, P1-04, P1-05, P1-06, P1-07, P1-08, P1-09, P1-10, P1-11, P1-12, P1-13, P1-14, P1-15, P2-16, P2-17, P2-18, P2-19, P2-20, P2-21；未映射到子问题的 provided 查询: 无

## 3. 全记录筛选结果

每条去重记录都被筛过一遍（含重复导出合并说明）；include/maybe 都带匹配概念、子问题与来源定位。

### 3.1 纳入（include）

| 记录 | 年份 | 类型 | 角色 | 子问题 | 分数 | 匹配概念 | 立场 | 关键句/声称 |
|---|---|---|---|---|---|---|---|---|
| Systematic Review of Pretraining Strategies for Molecular Property Prediction with Graph N | 2024 | systematic review | review_or_background | S1,S3 | 6.0 | C1, C2, C3 | mixed | We systematically review pretraining strategies for graph neural networks in molecular property prediction. |
| Limitations of Pretraining in Graph Neural Networks for Molecular Property Prediction | 2023 | benchmark | counter_evidence | S1,S5,S3 | 6.25 | C1, C2, C3 | negative | We report limitations of graph neural network pretraining for molecular property prediction: pretraining can fail to generalize and yields no consistent improve |
| A Benchmark of Molecular Property Prediction Datasets | 2020 | benchmark | method_or_data_evidence | S4 | 3.667 | C1, C3 | unknown | We benchmark molecular property prediction datasets and evaluation metrics for graph neural networks, with recommendations for dataset splits. |
| Mechanisms of Graph Neural Network Pretraining: Transfer of Atom Representations | 2022 | analysis | direct_evidence | S1,S2 | 5.583 | C1, C2, C3 | positive | We analyze the mechanism of graph neural network pretraining: learned atom-level representations transfer across molecular property prediction tasks and explain |
| Pretraining Does Not Improve Molecular Property Prediction Generalization | 2023 | benchmark | counter_evidence | S1,S5,S4 | 5.583 | C1, C2, C3 | null | No significant improvement from pretraining. |
| Pretraining Graph Neural Networks for Molecular Property Prediction | 2021 | benchmark | method_or_data_evidence | S1,S2,S4 | 7.75 | C1, C2, C3 | positive | We study self-supervised pretraining of graph neural networks for molecular property prediction; pretraining improves accuracy. |
| Opinion: Graph Neural Network Pretraining Does Not Help Molecular Property Prediction | 2024 | opinion | counter_evidence | S1,S5 | 6.25 | C1, C2, C3 | negative | This opinion argues that graph neural network pretraining is not worth the cost and does not help molecular property prediction. |
| Self-Supervised Pretraining of Graph Neural Networks for Molecular Property Prediction | 2022 | benchmark | direct_evidence | S1,S2 | 6.25 | C1, C2, C3 | positive | Self-supervised pretraining improves molecular property prediction by 7% over training from scratch. |

### 3.2 可能相关（maybe，需全文/元数据确认）

（无）

### 3.3 排除（exclude）及理由

- `off_topic`（1 条）: Causal Inference for Epidemiological Cohort Studies
- `wrong_timeframe`（1 条）: Graph Neural Networks for Molecular Property Prediction

### 3.4 重复导出合并

- Pretraining Graph Neural Networks for Molecular Property Prediction（6 份导出合并；命中: -@case.json#/known_papers/0; q2@case.json#/queries/1/results/0; q1@case.json#/queries/0/results/0; q3@case.json#/queries/2/results/1; q1@case.json#/queries/0/results/1; -@case.json#/conflicts/0/sides/0）
- Opinion: Graph Neural Network Pretraining Does Not Help Molecular Property Prediction（2 份导出合并；命中: -@case.json#/conflicts/0/sides/1; q3@case.json#/queries/2/results/3）

### 3.5 输入夹具（input fixture）

- Opinion: Graph Neural Network Pretraining Does Not Help Molecular Property Prediction — 标注: synthetic conflicting opinion (input fixture, not expected answer)（作为输入夹具保留，不作为金标准）

## 4. 子问题证据覆盖

| 子问题 | 状态 | include | maybe | 直接证据 | 反证 | 满足? | 缺口 | 下一轮查询 |
|---|---|---|---|---|---|---|---|---|
| S1 | covered | 7 | 0 | 2 | 3 | yes | - | - |
| S2 | covered | 3 | 0 | 2 | 0 | yes | - | search negative results / null findings: S2 AND (no effect OR negative OR limitation) |
| S3 | covered | 2 | 0 | 0 | 1 | yes | - | - |
| S4 | covered | 3 | 0 | 0 | 1 | yes | - | - |
| S5 | covered | 3 | 0 | 0 | 3 | yes | - | - |

缺口汇总: []

## 5. 冲突与不确定性

### cf_3b8a808fad（directional）

- 子问题: S1
- A: Self-Supervised Pretraining of Graph Neural Networks for Molecular Property Prediction（2022, benchmark, stance=positive, N=4500）— Self-supervised pretraining improves molecular property prediction by 7% over training from scratch.
- B: Limitations of Pretraining in Graph Neural Networks for Molecular Property Prediction（2023, benchmark, stance=negative, N=800）— We report limitations of graph neural network pretraining for molecular property prediction: pretraining can fail to generalize and yields n
- 定位: A=case.json#/queries/0/results/2 ； B=case.json#/queries/2/results/0
- 处理: **未自动裁决**；需要人工复核/更多证据（pre-registered replication with a harmonized outcome definition；head-to-head comparison on the same datasets/population and evaluation metric；full-text/methods check for sample size, confounding and analysis choices）

### cf_bbd66e9c40（directional）

- 子问题: S4
- A: Pretraining Graph Neural Networks for Molecular Property Prediction（2021, benchmark, stance=positive, N=1200）— We study self-supervised pretraining of graph neural networks for molecular property prediction; pretraining improves accuracy.
- B: Pretraining Does Not Improve Molecular Property Prediction Generalization（2023, benchmark, stance=null, N=600）— No significant improvement from pretraining.
- 定位: A=case.json#/known_papers/0 ； B=case.json#/queries/1/results/1
- 处理: **未自动裁决**；需要人工复核/更多证据（pre-registered replication with a harmonized outcome definition；head-to-head comparison on the same datasets/population and evaluation metric；full-text/methods check for sample size, confounding and analysis choices）

### cf_8a64954914（case_provided，input fixture）

- 子问题: S1
- A: Pretraining Graph Neural Networks for Molecular Property Prediction（2021, benchmark, stance=positive, N=1200）— We study self-supervised pretraining of graph neural networks for molecular property prediction; pretraining improves accuracy.
- B: Opinion: Graph Neural Network Pretraining Does Not Help Molecular Property Prediction（2024, opinion, stance=negative, N=-）— This opinion argues that graph neural network pretraining is not worth the cost and does not help molecular property prediction.
- 定位: A=case.json#/known_papers/0 ； B=case.json#/conflicts/0/sides/1
- 处理: **未自动裁决**；需要人工复核/更多证据（pre-registered replication with a harmonized outcome definition；head-to-head comparison on the same datasets/population and evaluation metric；full-text/methods check for sample size, confounding and analysis choices）


## 6. 停止判断与人工接管

- 全局决策: **stop_with_human_review**；需要人工复核: True
- 依据: covered=5/5；unresolved_conflicts=3；remaining_query_budget=21；gap_or_partial_subquestions=0
- 预算: max_queries=24，provided=3，remaining=21

| 轮次 | 查询数 | 命中记录 | 新记录 | 新纳入 | 边际收益 |
|---|---|---|---|---|---|
| 1 | 18 | - | 10 | 8 | 1.0 |
| 2 | 6 | - | 0 | 0 | 0.0 |

| 子问题 | 状态 | 决策 | 理由 |
|---|---|---|---|
| S1 | covered | escalate_conflict_review | unresolved conflict requires human review |
| S2 | covered | stop_evidence_sufficient | evidence requirement met and no unresolved must-gap |
| S3 | covered | stop_evidence_sufficient | evidence requirement met and no unresolved must-gap |
| S4 | covered | escalate_conflict_review | unresolved conflict requires human review |
| S5 | covered | stop_evidence_sufficient | evidence requirement met and no unresolved must-gap |

## 7. 限制与可复现

- 仅评估 /input 中保留的快照与题目自带的查询输入；不执行实时数据库检索，不声称全局召回或最新性。
- 子问题拆解/概念提取在缺少 case 提示时按确定性规则生成，需人工核对；术语扩展的规则生成变体标记 verified=false，可能存在歧义缩写。
- 筛选基于标题/摘要/声称文本与规则分数，是筛查代理而非人工全文判断；maybe 需全文确认。
- 冲突检测只基于显式 stance/claim 字段与规则分类；未检测到冲突不代表证据一致。input fixture 仅作为输入夹具保留，不作金标准。
- 提取的样本量/研究类型来自显式字段或摘要正则（extraction 字段标注来源）；不补造数字。
- 复现: `python3 scripts/run_all.py --input /input --work /app/work --output /app/output`；输入文件 sha256 与查询上下文见 `evidence.json`/`query_plan.json`/`records.json`。

