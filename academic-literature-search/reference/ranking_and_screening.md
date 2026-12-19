# 相关性打分、筛选与去重（Ranking & screening）

目标：对每条候选给出**可解释、可复算**的相关性依据，稳定地排序并筛选，绝不靠"模型觉得相关"。

## 1. 概念命中（`rank.concept_hits`）

对每个概念，依次尝试其扩展词（已规范化为小写、去标点、含变体）：
- 术语短语出现在标题 → 1.0（`title_phrase`）
- 术语的所有词都出现在标题 → 0.8（`title_tokens`）
- 短语出现在摘要/关键词 → 0.6（`abstract_phrase`）
- 所有词都出现在摘要/关键词 → 0.4（`abstract_tokens`）
- 都没有 → 0（不命中；不用"单个词命中"冒充命中）

概念得分 = 取该概念所有扩展词中的最高分。输出 `matched_concepts`（概念、分数、位置、命中词）
与 `missing_concepts`（0 分的概念）。

## 2. 总分（0–100）

```
score = 100 * ( 0.58*concept_cov + 0.18*title_cov + 0.06*type_bonus
              + 0.06*metadata + 0.06*recency + 0.06*corroboration )
```
- `concept_cov`：所有概念得分的平均；
- `title_cov`：在标题命中（≥0.8）的概念数 / 概念总数；
- `type_bonus`：article/review=1.0；proceedings/book_chapter/book=0.8；preprint=0.6；unknown=0.5；
  other=0.4；erratum/retraction=0.3；
- `metadata`：`[title, authors, year, venue]` 非空数 + 有任一标识符 + 有 url，共 6 项的比例；
- `recency`：设定年份窗时窗内=1.0、窗外=0.2、年份未知=0.5；无年份窗时中性=0.5；
- `corroboration`：`min(1, (n_queries-1)/2)`（被多条不同查询/来源召回）。

权重与阈值可在 `$W/ranking_config.json` 覆盖：

```json
{"weights": {"concept": 0.58, "title": 0.18, "type": 0.06, "meta": 0.06, "recency": 0.06, "corr": 0.06},
 "include_threshold": 55.0, "maybe_threshold": 35.0,
 "include_min_concept_cov": 0.5, "maybe_min_concept_cov": 0.34}
```

## 3. 判定与顺序

- `include`：`score ≥ include_threshold` 且 `concept_cov ≥ include_min_concept_cov`；
- `maybe`：不满足 include，但 `score ≥ maybe_threshold` 或 `concept_cov ≥ maybe_min_concept_cov`；
- `exclude`：其余。
- 候选 = `include` 按分数降序（同分按 n_queries、年份、标题），取前 `max_results`（`candidates.json`）；
  `maybe` 单列（不占候选名额）；`exclude` 仍在 `screening_decisions.json` 保留理由。
- 每条决策都有 `reason`（命中了几个概念、位置、缺点、各项得分），可直接给评审复核。

**调参原则**：
- 概念多（≥4）时，1 个概念命中的记录通常应为 `maybe`/`exclude`；不要把明显不相关的记录塞进候选凑数；
- 高分记录若主题不符（例如只因为同词多义），把概念写得更准或在 `case_brief.overrides.json` 细化概念词；
- 召回不足（include < 3 或概念有 gap）：回 Step 2 扩展/补查，而不是降低阈值到"什么都算相关"。

## 4. 去重（`rank.cluster_records`）

- 标识符：DOI / PMID / PMCID / arXiv / OpenAlex id / S2 paperId 任一相同 → 合并；
- 无标识符时：`title_sim ≥ 0.92` 且（作者姓氏重叠 ≥1 或一方无作者）且年份差 ≤1 → 合并；
  `title_sim ≥ 0.96` 且年份差 ≤1 → 合并；`title_sim ≥ 0.90` 且作者重叠 ≥2 且同年 → 合并；
- `0.82 ≤ title_sim < 0.92` 且年份差 ≤1 → 只记录 `review_pairs`，**不合并**（人工核对后再决定）；
- `title_sim` = 0.55·SequenceMatcher + 0.25·token Jaccard + 0.20·token containment（规范化标题）；
- 代表记录：元数据最完整的一条（`completeness` 高者；并列按 db、rid 稳定排序）；
  合并成员的所有来源/查询保留在 `provenance_all` / `db_sources` / `n_queries`；
  标识符并集、标题变体 `title_variants` 保留；
- 不要只看标题合并（同名不同论文/评论/会议版）；不要只按 DOI（很多记录没有 DOI）。
