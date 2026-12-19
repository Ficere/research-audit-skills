# 追踪策略（tracing policy）

本文件是 `citationlib.py` / `collect_sources.py` / `resolve_identity.py` / `trace_graph.py` 的行为规范。
任何与代码不一致的地方以代码为准，并应更新本文件。

## 1. 边与方向

- 边表唯一语义：`citing -> cited`（A cites B）。字段：`edge_id`、`citing`、`cited`、`relation="cites"`、
  `evidence[{source,file,pointer,query?,semantics}]`、`n_sources`、`n_evidence`、`strength = n_sources + 0.5*n_evidence`。
- 证据来源：
  - 作品记录里的参考文献列表 → `citing = 该作品`，`cited = 条目`（条目可以是 DOI/arXiv/OpenAlex ID 字符串、
    带 `DOI/article-title/year` 的引用对象、或嵌套的 `citedPaper` 类包装）。
  - 作品记录里的施引列表（`cited_by`/`citations` 列表）→ `citing = 条目`，`cited = 该作品`。
  - 显式边记录（`citing/cited`、`citing_doi/cited_doi`、`source_id/target_id` 等）→ 按字段语义；
    带 `direction: cited_by|reverse|incoming` 时交换两端；`direction` 为 unknown/undirected/related 时不建边，
    记 `unknown_direction_links`。
  - 无方向字段 `related/similar/links/linked_works/neighbors/recommendations/related_works` 永不建有向边。
- 自环（同一作品引用自己）丢弃并计数；引用到同一合并簇的边也视为自环丢弃。
- 同一 (citing,cited) 的多条证据聚合成一条边，`n_sources` 统计不同数据源数。

## 2. 身份合并

输入：原始记录（可能来自多个库的重复导出）。输出：`work_id = "wk_" + sha1(排序后的 raw_ids)[:10]`。

- **R1 强标识符**：同一规范化 `doi / pmid / pmcid / arxiv（去 vN）/ openalex W-id / s2 40-hex / corpusid`
  合并，`merge_evidence = shared strong identifier ...`。
- **R2 版本变体**：标题核心（去 HTML/标点/小写；`:`、破折号、` - ` 之后视为副标题丢弃）+ 第一作者姓相同
  + 年份差 ≤1（若任一侧为 preprint 或 stub，可放宽到 ≤2）→ 合并为同一作品，记录年份/作者/标题核心。
- **R3 同名不同文**：同一标题核心下出现两个及以上不同第一作者姓 → **不合并**，写入 `ambiguities`
  （`reason = same title, different first author`，`action = kept separate (no strong shared identifier)`），
  相关簇打 `ambiguous_identity`。
- **R4 无作者 stub**：纯标题 stub（如纯字符串参考文献）只在标题组**只有一个**作者姓时吸收进该组；
  标题组已有作者冲突时不吸收，记 `unattributed_stubs`。
- **R5 同年限冲突**：同标题同第一作者但年份差 > 2 → 不合并，列入歧义（`year gap > 2`）。
- 合并后字段：标识符并集（列表）、代表记录取"信息最全"（非 stub、有标题/作者/年份/出处/摘要、来源多），
  标题/作者/年份/出处取代表记录，摘要取最长；`versions[]` 保留每条原始记录的类型/出处/年份/标识/是否 stub；
  `sources[]` 是去重后的全部 `{file,pointer,source,query,query_id}`。
- 标记 `flags`：`retracted`、`corrected`、`ambiguous_identity`、`missing_doi`、`stub_only`、`version_variants`。

## 3. 扩展：后向 / 前向

- 种子解析顺序：强标识符（DOI/PMID/PMCID/arXiv/OpenAlex/S2/CorpusID）> `work_id` > 标题相似度（阈值 0.86，
  完全一致得分更高）；可带 `year`/`first_author` 过滤。多个同分候选 → `seed_candidates` 保留，取首个并在
  报告"限制"里提示种子歧义。
- **后向 BFS**：从种子沿 `citing->cited`。hop 1 = 种子的参考文献；hop 2 = 参考文献的参考文献。
- **前向 BFS**：从种子沿 `cited->citing`。hop 1 = 直接施引；hop 2 = 施引文献的施引。
- 每层对邻居排序：`n_sources` 降序 → 标题/摘要与 `query_terms` 的相关性降序 → 年份降序 → work_id。
  每个节点最多保留 `max_branch` 条边（默认 12），多余记 `pruned_edges`（含 dropped_examples）。
- 全局节点预算 `max_nodes`（默认 80）；先跑后向再跑前向，前向预算 = `max_nodes - 已用`。
- 停止原因：`no_more_neighbors` / `depth_reached` / `budget_reached` / `skipped`（方向未请求）。
  `depth_reached` 且边界节点仍有未展开邻居 → 写入 `gaps.frontier`。
- 同时落在后向与前向的节点 `relation = both`，`hops` 两个值都保留。

## 4. 关联文献发现（不直接引用种子、或不在追踪路径上）

对每个未被追踪到的簇计算信号：

| 信号 | 定义 | 权重 |
|---|---|---|
| 文献耦合 `shared_references` | 种子引用的文献 ∩ 候选引用的文献 | 2.0 / 条 |
| 共被引 `co_cited_by` | 引用种子的作品 ∩ 引用候选的作品 | 2.0 / 篇 |
| 共享作者 `shared_authors` | 种子作者姓 ∩ 候选作者姓 | 1.5 / 个 |
| 同出处 `same_venue` | 规范化出处相同 | 0.5 |
| 主题重叠 `topic_overlap` | 候选标题+摘要命中 `query_terms` 的比例 | 2.0 × 比例 |
| 与追踪节点相连 `links_to_traced` | 候选与已追踪节点的边数（不含种子） | 0.25 / 条 |

- 入选条件：`score >= 1.0` 且（有图/作者信号，或主题重叠 ≥ 0.5）。
- 排序按 `score` 降序、`work_id` 升序，取前 `max_related`（默认 25）；未入选的评估数记录在 `stopping.related.evaluated`。
- `topic_only=true` 的关联只有主题依据，`tier=peripheral`，理由里必须写明主题重叠；不得称其为引用关系。
- `tier`：种子 `seed`；追踪 hop1 `core`、hop2 `relevant`、hop≥3 `peripheral`；
  关联中有耦合或共被引且 score≥2 → `relevant`，否则 `peripheral`。

## 5. 证据与路径

- 追踪节点证据：BFS 树边（`citation-edge`，附带 citing/cited 标题与来源定位）+ 与种子的额外边（最多 1 条）
  + 若为合并版本追加 `identity-merge`。种子证据：`seed-record`（每个来源一条，最多 5 条）。
- 关联节点证据：前 3 个共享参考文献的 `bibliographic-coupling`；前 1 个共被引作品的 `co-citation`；
  `author-overlap`；与追踪节点的 `citation-edge`（最多 2 条）；若上述都空则 `topic-overlap`。
- 路径：在**全部簇边**上做无向 BFS 求种子到 target 的最短跳数；每跳确定边的真实方向：
  - `from cites to`（沿 `citing->cited` 走，种子方向为"引用出去"）
  - `to cites from`（沿 `cited->citing` 走，种子方向为"被引用"）
  - `sources` 取该边证据（最多 5 条），带来源库/文件/pointer/查询上下文。
- `path_type`：1 跳 = `direct-reference`（from cites to）或 `direct-citation`；
  多跳全 from cites to = `backward-chain`；全 to cites from = `forward-chain`；混合 = `mixed-chain`。
- target 无法匹配 → `not_found`；能匹配但不在同一连通分量 → `not_connected`（同时给出关联信号，若有）。
- 路径是最短跳；同长度多路径时按邻接表排序（work_id）确定性选取，不声称"唯一"。

## 6. 诚实边界

- 只分析 `/input` 保留快照；`n_edges=0` 或种子缺失时 `status` 不得为 `ok`。
- 缺前向记录、缺参考文献列表、无方向字段、撤稿、身份歧义、元数据缺失都进入 `gaps`/`limitations`。
- 被引量/高引不等于高相关；本 Skill 不按被引数排序，只有 `n_sources` 用于同级排序稳定性。
- 不声称"该文献不存在"或"没有后续工作"；只能说"保留快照中没有找到"。
