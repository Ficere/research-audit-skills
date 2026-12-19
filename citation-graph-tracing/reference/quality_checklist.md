# 交付前质量核对表（quality checklist）

逐项确认后再交付；任何一项不满足都要修数据/请求/规则后重跑 `validate_output.py`（不得手改校验结果）。

## A. 方向与扩展

- [ ] 边表每条边都是 `citing -> cited`；后向=沿边正向、前向=沿边反向，二者在报告里分开列。
- [ ] 无方向字段（`related/similar/links/neighbors/...`）没有进入有向边；`unknown_direction_links` 有计数与样例。
- [ ] hop1 是种子的直接参考文献/直接施引；hop2 是"参考文献的参考文献"/"施引的施引"；没有把 hop1 误标为 hop2。
- [ ] `depth`、`max_branch`、`max_nodes` 写进了 `result.json`/报告；停止原因（`no_more_neighbors`/`depth_reached`/`budget_reached`）可见。
- [ ] 截断/裁剪（`frontier`、`pruned_edges`）没有被静默丢掉；报告提醒提高预算可继续。

## B. 身份合并

- [ ] 同一 DOI/arXiv/PMID/OpenAlex 的多条记录合并为一篇，`merge_evidence` 有共享强标识符。
- [ ] 预印本 + 会议版 + 期刊版 + 增补版：标题核心 + 第一作者姓 + 年份兼容才合并；`versions[]` 保留每种版本。
- [ ] 同标题不同第一作者**没有**被合并，`ambiguities` 两个候选都在，`ambiguous_identity` 标记存在。
- [ ] 无作者 stub 没在歧义标题组里乱吸收。
- [ ] 合并后 `primary_id`/`ids`/`sources` 是并集，主记录信息最全。

## C. 证据与可核验性

- [ ] 每篇非种子入选文献有 ≥1 条 `evidence`；无证据候选被拒绝（负例自检覆盖）。
- [ ] 每条 `citation-edge/seed-record/bibliographic-coupling/co-citation` 证据含 `source + file + pointer`，且 `file` 在 `/input` 存在。
- [ ] 关联文献的 `signals`（共享参考文献/共被引/作者/主题/连接）与实际边一致，`topic_only` 诚实标注。
- [ ] 路径每跳有 `cites`（`from cites to`/`to cites from`）与 `sources`；首跳从种子出发、末跳到达 target、相邻跳首尾相接。
- [ ] 引文路径与 `path_type` 一致（全后向=`backward-chain`、全前向=`forward-chain`、混合=`mixed-chain`）。
- [ ] 不可达 target 写 `not_found`/`not_connected`，没有编路径；有缺口时 `status=partial`。

## D. 异常与诚实

- [ ] 种子找不到 → `status=failed`、空文献集、`limitations` 说明；validate 仍 PASS（诚实失败）。
- [ ] 撤稿/更正在 `retracted_or_corrected` 与 `flags` 中；未把撤稿文献当正常推荐。
- [ ] 元数据缺失（无 DOI/年份/作者/出处）写进 `missing_fields` 与 `gaps.missing_metadata`；不补造。
- [ ] 无前向记录（新预印本）在 `coverage.has_forward_records=false` 与限制中说明。
- [ ] 输入解析失败的文件出现在 `collect_report.errors` 与报告限制中。

## E. 契约与复现

- [ ] `result.json` 有 `case_id` 与 `output_contract` 的**每一个字段**，每个字段指向的文件真实存在。
- [ ] `result.json.files` 中列出的文件都存在；`counts.total == len(works) == CSV 行数 == 报告里的"总 N 篇"`。
- [ ] `result.json.status` 与图结果一致：`ok` 要求有边且所有请求目标找到；否则 `partial`/`failed`。
- [ ] `evidence_log.json` 含输入文件 sha256、查询上下文、合并日志、遍历/停止记录。
- [ ] `trace_report.md` 含文献集（每篇依据）、关联文献、身份合并/歧义、路径解释、缺口与限制、复现步骤。
- [ ] 同一输入重跑两次：`works` 与 `paths.requested` 一致（自检内置断言）。
- [ ] `outputs/` 仅文本（MD/JSON/CSV/PY），无 PNG/PDF/DOCX/pyc/符号链接；文件数 ≤50、单文件 ≤500KB、总计 ≤2MB。

## 常见误判（不要这样写）

| 误判 | 正确做法 |
|---|---|
| 把共被引/文献耦合写成"引用关系" | `relation=related`，`signals` 写清依据，不放进 `citation_edges.json` |
| 同标题两篇论文直接合并 | 第一作者不同 → 保留两篇 + `ambiguities` |
| 把 `cited_by_count` 当引用边 | 只把施引**列表**当边；计数只进覆盖统计/不建边 |
| 把 `related_works`/`links` 当引用边 | 归入 `unknown_direction_links`，不遍历 |
| 没前向记录就说"没有后续研究" | 只能说"保留快照中未找到前向记录" |
| 找不到种子仍输出 `ok` | `status=failed`，文献集为空，写明限制 |
| 手工把 `status` 改成 `ok` 让校验通过 | 修请求/数据；校验器按实际结果判定 |
