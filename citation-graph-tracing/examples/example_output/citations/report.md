# 引文追踪与关联文献发现报告

- case_id: `SYN-CITE-01`
- 状态: **ok**
- 种子论文: **Graph Neural Networks for Molecular Property Prediction** (doi:10.5555/seed.2019, 2019)
- 检索范围: 仅 /input 内保留的引文快照（5 个文件、28 条原始记录 → 12 篇合并后作品、16 条引用边）
- 追踪方向: 后向（种子引用的文献）深度 2 / 前向（引用种子的文献）深度 2；每节点最多 12 条边
- 结果计数: 总 10 篇 ｜ {"seed": 1, "backward": 4, "forward": 3, "related": 2}

## 1. 文献集（按关系与跳数排序）

| # | 关系 | 后向跳 | 前向跳 | 层级 | 年份 | 标题 | 主标识 | 证据数 |
|---|---|---|---|---|---|---|---|---|
| 1 | seed | - | - | seed | 2019 | Graph Neural Networks for Molecular Property Prediction | doi:10.5555/seed.2019 | 3 |
| 2 | backward | 1 | - | core | 2018 | Molecular Graph Datasets Benchmark | doi:10.5555/bench.2018 | 2 |
| 3 | backward | 1 | - | core | 2017 | Message Passing Neural Networks | doi:10.5555/mpnn.2017 | 2 |
| 4 | backward | 1 | - | core | 2018 | Attention over Molecular Graphs | doi:10.5555/attn.2018 | 2 |
| 5 | backward | 2 | - | relevant | 2014 | Early Message Passing for Graphs | doi:10.5555/early.2014 | 2 |
| 6 | forward | - | 1 | core | 2021 | Graph Transformers for Molecular Property Prediction | doi:10.5555/f1.2021 | 2 |
| 7 | forward | - | 1 | core | 2021 | Benchmarking Graph Neural Networks for Molecules | doi:10.5555/f3.2021 | 1 |
| 8 | forward | - | 2 | relevant | 2022 | Uncertainty Aware Graph Networks for Molecular Property Prediction | doi:10.5555/f2.2022 | 2 |
| 9 | related | - | - | relevant | 2020 | Graph Kernel Methods for Molecular Property Prediction | doi:10.5555/p1.2020 | 6 |
| 10 | related | - | - | relevant | 2020 | Attention-Based Molecular Representation Learning | doi:10.5555/p2.2020 | 4 |

### 1.1 入选依据（每篇至少一条可回指证据）

- **doi:10.5555/seed.2019** [seed]：seed work
- **doi:10.5555/bench.2018** [backward]：backward hop 1: cited in the reference list of Graph Neural Networks for Molecular Property Prediction ｜ 证据: Crossref@crossref_backward.json#/message/items/0/reference/1 ; identity.json@#
- **doi:10.5555/mpnn.2017** [backward]：backward hop 1: cited in the reference list of Graph Neural Networks for Molecular Property Prediction ｜ 证据: Crossref@crossref_backward.json#/message/items/0/reference/0 ; identity.json@#
- **doi:10.5555/attn.2018** [backward]：backward hop 1: cited in the reference list of Graph Neural Networks for Molecular Property Prediction ｜ 证据: Crossref@crossref_backward.json#/message/items/0/reference/2 ; identity.json@#
- **doi:10.5555/early.2014** [backward]：backward hop 2: cited in the reference list of Message Passing Neural Networks ｜ 证据: Crossref@crossref_backward.json#/message/items/1/reference/0 ; identity.json@#
- **doi:10.5555/f1.2021** [forward]：forward hop 1: cites Graph Neural Networks for Molecular Property Prediction ｜ 证据: EuropePMC@europepmc_forward.json#/queries/0/results/0/references/0 ; identity.json@#
- **doi:10.5555/f3.2021** [forward]：forward hop 1: cites Graph Neural Networks for Molecular Property Prediction ｜ 证据: EuropePMC@europepmc_forward.json#/queries/0/results/2/references/0
- **doi:10.5555/f2.2022** [forward]：forward hop 2: cites Graph Transformers for Molecular Property Prediction ｜ 证据: EuropePMC@europepmc_forward.json#/queries/0/results/1/references/0 ; identity.json@#
- **doi:10.5555/p1.2020** [related]：shares 2 reference(s) with seed (bibliographic coupling); co-cited with seed by 1 work(s); title/abstract overlaps query terms (0.31); citation edge to 3 traced work(s) outside the traced path ｜ 证据: EuropePMC@europepmc_forward.json#/queries/0/results/3/references/1 ; EuropePMC@europepmc_forward.json#/queries/0/results/3/references/0 ; EuropePMC@europepmc_forward.json#/queries/0/results/0/references/0
- **doi:10.5555/p2.2020** [related]：shares 2 reference(s) with seed (bibliographic coupling); citation edge to 2 traced work(s) outside the traced path ｜ 证据: EuropePMC@europepmc_forward.json#/queries/0/results/4/references/0 ; EuropePMC@europepmc_forward.json#/queries/0/results/4/references/1 ; EuropePMC@europepmc_forward.json#/queries/0/results/4/references/0

## 2. 关联文献发现（不直接引用种子或未在追踪路径上）

| 标题 | 年份 | 分数 | 层级 | 共享参考文献 | 共被引 | 共享作者 | 主题重叠 | 依据 |
|---|---|---|---|---|---|---|---|---|
| Graph Kernel Methods for Molecular Property Prediction | 2020 | 7.375 | relevant | 2 | 1 | - | 0.312 | shares 2 reference(s) with seed (bibliographic coupling); co-cited with seed by 1 work(s); title/abstract overlaps query |
| Attention-Based Molecular Representation Learning | 2020 | 4.625 | relevant | 2 | 0 | - | 0.062 | shares 2 reference(s) with seed (bibliographic coupling); citation edge to 2 traced work(s) outside the traced path |

说明：关联文献不等于引用关系；共享参考文献=文献耦合，共被引=被同一批施引文献一起引用。分数为可解释加权和（耦合/共被引各 2 分、共享作者 1.5 分、主题 2 分、与追踪节点相连 0.25 分/条）。

## 3. 身份合并与版本处理

合并簇数: **0**；歧义组数: **1**


歧义（未合并，交给人工确认）:
- 《A Survey of Graph Neural Networks》— same title, different first author；候选: B. Chen(2020); A. Smith(2020)

## 4. 路径解释

### 目标: Uncertainty Aware Graph Networks for Molecular Property Prediction (doi:10.5555/f2.2022)

路径类型 **forward-chain**，2 跳。

1. `Graph Neural Networks for Molecular Property Prediction` → `Graph Transformers for Molecular Property Prediction` — **to cites from**（来源: EuropePMC@europepmc_forward.json#/queries/0/results/0/references/0）
2. `Graph Transformers for Molecular Property Prediction` → `Uncertainty Aware Graph Networks for Molecular Property Prediction` — **to cites from**（来源: EuropePMC@europepmc_forward.json#/queries/0/results/1/references/0）

### 目标: Attention-Based Molecular Representation Learning (doi:10.5555/p2.2020)

路径类型 **mixed-chain**，2 跳。

1. `Graph Neural Networks for Molecular Property Prediction` → `Molecular Graph Datasets Benchmark` — **from cites to**（来源: Crossref@crossref_backward.json#/message/items/0/reference/1）
2. `Molecular Graph Datasets Benchmark` → `Attention-Based Molecular Representation Learning` — **to cites from**（来源: EuropePMC@europepmc_forward.json#/queries/0/results/4/references/0）


## 5. 覆盖、停止条件与缺口

- 后向: 请求深度 2，实际到达 2，节点 5，停止原因 `no_more_neighbors`
- 前向: 请求深度 2，实际到达 2，节点 4，停止原因 `no_more_neighbors`
- 关联: 评估 2 篇，入选 2 篇，分数下限 4.625

### 缺口与限制

- 未解析目标: 无
- 深度边界上仍有未展开邻居的节点: 无
- 身份歧义: 1 项
  - {"title": "A Survey of Graph Neural Networks", "title_core_key": "a survey of graph neural networks", "reason": "same title, different first author", "action": "kept separate (no strong shared identifier)", "candidates":
- 撤稿/更正: 1 项
  - {"work_id": "wk_71ae0c8860", "title": "Benchmarking Graph Neural Networks for Molecules", "relation": "forward", "flags": ["retracted"]}
- 元数据缺失: 无
- 未识别出记录的文件: 1 项
  - "case.json"
- 被裁剪的边: 0 组（每节点分支上限内保留强来源/高相关边）
- 限制: Only the retained snapshot in /input was analysed; no live database coverage is claimed.
- 限制: Citation direction follows the source field semantics of the retained records; 1 undirected link record(s) were excluded from traversal.
- 限制: Absence from the snapshot is not evidence that a citation does not exist.

## 6. 复现与证据

- 仅使用 /input 内保留快照；无联网、无全局召回声称。
- 引用边方向统一为 `citing -> cited`（A cites B）；无方向的 related/links 字段被排除并记录在 gaps。
- 证据文件记录: `evidence_log.json`（输入文件 sha256、查询上下文、遍历与合并日志）；边表: `citation_edges.json`；去重: `identity_clusters.json`。
- 复跑: `python3 scripts/run_all.py --input /input --work /app/work --output /app/output`（或按 SKILL.md 分步执行）。

