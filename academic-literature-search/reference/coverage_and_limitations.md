# 覆盖、遗漏、关键文献召回与失败降级（Coverage & limitations）

审计基于**实际采集到的候选记录**，回答：哪些概念/来源/查询覆盖到了？哪些没覆盖？哪些关键文献
漏了？哪些结果文件失败了？下一轮该查什么？它**不是**对全网文献量的估计。

## 1. 指标口径

| 指标 | 定义 | 位置 |
|---|---|---|
| `counts.identified_records` | 解析到的原始记录数 | `coverage_audit.json` |
| `counts.unique_records` | 去重后的唯一作品数 | 同上 |
| `counts.included / maybe / excluded` | 三个筛选判定数 | 同上 |
| `counts.candidates_returned` | 返回的候选数（受 max_results 截断） | 同上 |
| `concept_coverage[label].records_any` | 全部唯一作品中命中该概念（score>0）的条数 | 同上 |
| `concept_coverage[label].included_hits` | 入选候选中命中该概念的条数 | 同上 |
| `concept_coverage[label].included_pct` | included_hits / included 总数（×100） | 同上 |
| `gaps` | included_pct < 30% 或 included_hits=0 的概念及原因 | 同上 |
| `query_effectiveness[]` | 每条查询的 records（挂该查询的唯一作品数）、unique、included、precision_proxy=included/unique | 同上 |
| `planned_but_not_executed_round1` | 查询计划 R1 中在证据日志里找不到对应查询的项 | 同上 |
| `source_coverage[db]` | 每库 unique / included / include_rate / single_db_only / records_parsed | 同上 |
| `metadata_gaps_included[field]` | 入选候选中缺该字段的条数与存在率 | 同上 |
| `year_distribution_included` | 入选候选按年份分布 | 同上 |
| `seed_coverage` | n_seeds / matched_included / matched_maybe / missed / seed_recall=matched_included/n_seeds | `seed_coverage.json` |
| `failed_files` | 状态为 error/parse_error/empty/missing_file 的结果文件 | `coverage_audit.json` |
| `next_round_suggestions` | 针对 gap 概念、missed seed、入选过少、年份窗无覆盖的具体查询建议 | `next_round_queries.json` |

`precision_proxy` 是"该查询召回被入选的比例"，不是人工相关性判断；`seed_recall` 只在输入提供
关键文献清单时计算。

## 2. 怎么读

- **概念 gap**：某概念 included_pct < 30% → 该方面覆盖不足。先检查是"检索召回不够"（R3 补查）
  还是"概念词写错了"（`query_expansion.json`）；下一轮用 `next_round_terms.json` 让 `plan_queries.py`
  生成补充查询并执行。
- **seed missed**：关键文献没被召回 → 用其完整标题/DOI 定点查询（`next_round_queries.json` 已给）；
  若系统里有但被判为 `maybe`/`exclude`，检查概念词/阈值是否过严（在 `ranking_config.json` 调）。
- **元数据缺口**：入选候选中缺 DOI/年份/摘要 → 在报告里说明；用另一来源（若可补查）补，**不要猜填**。
- **来源覆盖**：某库 `documents parsed` 高但 `unique` 低，可能是重复/同一批；单源独有记录是其他库
  未覆盖的证据，不应因为只在一个库出现就删除。
- **查询效果**：precision proxy 低说明查询太宽（加概念/换字段）；included 低说明查询太窄或无结果
  （加同义词/去限定）；某查询 0 unique 说明没召回（记录并在下一轮调整）。
- **失败文件**：`failed_files` 不能当"该库无结果"；`status=partial` 会在 `result.json` 标出。
  能重试就在额度内重试（429 退避），把新响应放 `$W/results/` 后重跑；仍失败保留记录并写入 `limitations.md`。
- **年份窗**：窗外记录不删除，只在 recency 降权；若窗内 0 条，建议下一轮放宽年份或换查询。
- **停止条件**：关键概念都有覆盖、seed 召回可接受（或已解释 missed）、或预算用完；在报告里写明
  用了多少查询、为什么停止。

## 3. 失败降级矩阵

| 情况 | 处置 | 产物 |
|---|---|---|
| 429/5xx/超时（`error`） | 记录响应体与状态；退避重试≤2；不产出假记录 | `ingest_report.json`、`failed_files`、`limitations.md` |
| 空响应（`empty`） | 记 0 条；不算"该查询/该库已覆盖" | 同上 |
| 解析失败（`parse_error`） | 记原因，核对结构/编码，修正后重跑；修不了如实报告 | 同上 |
| 无任何结果文件/无网络 | `mode=no_results_found` / `live_retrieval_required`；不编造；`status=partial` | `limitations.md`、`result.json` |
| 字段缺失 | 记 `missing[]`；元数据缺口统计；不猜填 | `ranked.json`、`coverage_audit.json` |
| 查询未执行 | 计划里有、证据里没有 → `planned_but_not_executed_round1`、`limitations.md` | `coverage_audit.json` |
| 同题多版本（预印本/正式版） | 去重规则合并或保留为不同记录；标题变体保留 | `dedupe_report.json` |
| 去重边界对 | 列 `review_pairs`，不自动合并；人工决定 | `dedupe_report.json` |

## 4. 非声明（写进 `limitations.md` / `result.json`）

- 不声称"已检索全部文献/最新"；覆盖只在已采集记录上计算。
- 不把未召回写成不存在；missed seed 是"未召回"，不是"没有"。
- 不把 precision proxy 当人工相关性结论；评分是词面规则。
- 不伪造查询、结果、DOI、元数据；没执行的查询/没网络的环境如实标注。
- 不绕过付费墙、权限或服务限制。
