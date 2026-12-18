# 覆盖、遗漏与失败降级（Coverage & limitations）

覆盖报告回答三件事：**哪些库/字段被覆盖了；哪些库/字段没覆盖；单库独有的文献是什么。**
它只在"提供的响应/导入状态"范围内成立，不做全网/最新/完整性声明。

## 指标定义

| 指标 | 定义 | 位置 |
|---|---|---|
| `per_db.records` | 该库解析出的原始记录数 | `coverage_report.json` |
| `per_db.clusters` | 该库参与的唯一作品数 | 同上 |
| `per_db.fields` | 该库记录中非空字段计数（title/authors/journal/year/volume/issue/pages/type/abstract/url/doi/pmid/pmcid/license） | 同上 |
| `per_db.single_db_only_clusters` | 只被该库收录的唯一作品数 | 同上 |
| `overlap_matrix[a][b]` | 同时含库 a 与 b 记录的唯一作品数（对角线=该库 clusters） | 同上 |
| `field_coverage[f]` | 合并后有该字段的作品数、占比、该字段实际由哪些库提供 | 同上 |
| `missing_fields[f]` | 合并后缺该字段的作品数 | 同上 |
| `single_db_clusters` | 仅单库收录的作品清单（cluster_id/db/title/year/doi） | 同上 + md |
| `failed_sources` | 状态为 error/parse_error/empty/missing_file 的文件及原因 | 同上 |
| `missing_dbs` | 任务要求的库中没有任何可用响应的库 | 同上 |
| `reference_coverage` | 提供的 reference graph/seed 文献被合并结果命中的比例；未命中的列出最佳候选 | 同上 |
| `dedup_report.conflict_counts_by_field` | 冲突按字段计数 | `dedup_report.json` |
| `arbitration_queue.pairs` | 未自动合并的边界对 | `arbitration_queue.json` |

## 解读要点

- **缺失字段**：`field_coverage.pct < 100%` 表示合并后仍有作品缺该字段。看
  `missing_fields` 与 `field_sources`：是"所有来源都没给"还是"某库有但优先级规则没选中"。
  "全部来源都没给" = 材料缺口（报告并保留）；"某库有但没选中" = 检查优先级/解析是否有 bug。
- **单库独有**：可能是其他库未收录（覆盖盲区），也可能是不相关噪声——两种情况都要保留在结果集
  并按需在报告中说明；不要因为"不在多数库出现"就删掉。
- **重叠率**：多库响应若几乎零重叠，先检查是不是不同查询/不同时间窗造成的；不要假设各库一定重叠。
- **失败库**：`missing_dbs` 不能当作"该库无结果"；在 `search_report.md` 顶部写清 `Status: partial`。
  允许重试（额度内）：新响应放在 `/input` 新文件里（保留旧文件与失败记录），重跑 Step 2–6；
  仍失败就保留失败记录与原因。
- **reference graph 覆盖**：`missed` 里的文献是"已知应覆盖但没出现"的证据。可按其标题/DOI 做定向
  补查（需授权/额度）或明确写进"遗漏说明"；不要直接把它塞进结果冒充已检出。
- **冲突**：字段冲突不是错误，是跨库语义不一致的正常现象；`conflicts.json` 保留全部值与消解规则，
  必要时在 `search_report.md` 说明哪些是高影响冲突（例如 DOI 不同、年份差 >1、作者完全不同）。
- **边界对**：未合并的边界对计入 `needs_review`，不算失败；在 `limitations.md` 与 `result.unresolved` 列出。

## 失败降级矩阵

| 情况 | 处置 | 产物 |
|---|---|---|
| 限流/429/5xx（`error`） | 记 `status=error`，记录响应体；重试≤2 次（退避）；不产出记录 | `parse_report.json`、`failed_sources`、`missing_dbs` |
| 空响应（`empty`） | 记 `status=empty`，0 条；不算"已覆盖"证据 | 同上 |
| 解析失败（`parse_error`） | 记原因；检查结构/编码，修正后重跑；修正不了如实报告 | 同上 |
| 字段缺失 | 记录进 `missing[]`；覆盖统计；不填假值 | 记录 + 覆盖报告 |
| 标识符冲突（DOI 不同 via PMID） | 保留 `doi_all`，写 conflict；按优先级取一个并在报告标注 | `conflicts.json` |
| 编码异常/截断/乱码 | 保留原响应；清洗后标题仍不可读则记 conflict/limitation；不编造 | `parse_report`/`limitations` |
| 撤稿/勘误 | `type` 保留 `retraction`/`erratum`；报告中提示复核，不从结果集删除 | 记录 + `search_report` |
| 库/字段访问受限 | `missing_dbs` / `limitations`；需要授权的内容不绕过 | `db_config.json`、`limitations.md` |
| 无存储响应且无网络/授权 | `execution_mode=live_retrieval_required`；不编造；`status=partial` | `query_plan.json`、`limitations.md` |

## 不做的声明

- 不声称"已检索所有文献"或"覆盖最新/完整"；不把提供的响应集当成全库快照。
- 不推理未给出的字段；不把引用数跨库求和；不把"库未返回"写成"该文献不存在"。
- 不将未授权数据汇总到未批准服务；输出中不出现账号/API Key/Token。
