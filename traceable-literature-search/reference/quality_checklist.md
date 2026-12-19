# 交付质量清单（traceable-literature-search）

## A. 范围与契约
- [ ] 已读 `task.md` 与 `case.json`；`result.json` 含 `case_id`、`status`、全部 `output_contract` 字段（`validation.json.gate == "PASS"`）。
- [ ] 研究问题、检索范围与筛选标准写明；标准先于筛选结果；facet 与 criteria 可查。
- [ ] 实际执行查询逐条保留（原文/数据库/命中数）；未执行的下轮建议明确标 `proposed_not_executed`。
- [ ] 不声称实时数据库、全局召回、虚构人工复核；有限快照写进报告与 `uncertainty`/`scope_limits`。

## B. 记录与去重
- [ ] 所有原始记录（含各数据库重复导出）都被计入；`all_raw_records_accounted`。
- [ ] 去重规则可解释；合并簇保留全部来源/成员；字段冲突全部记录，不静默取一个值。
- [ ] 同题不同第一作者未合并并标待人工裁决。
- [ ] 全文材料（若有）被正确归并（DOI/标题）并用于证据；提取失败如实记录。

## C. 全记录筛选
- [ ] 每个簇恰好一条 decision（include/maybe/exclude），不遗漏、不重复。
- [ ] include/maybe 均有 ≥1 条逐字引用（长度 ≥12 字符），脚本校验通过；locator 与实际位置一致。
- [ ] exclude 均有合法原因码；`notes` 写明依据；拿不准用 maybe。
- [ ] 输入 opinions/fixture 未作为真值或筛选依据；冲突保持 unresolved 并标 fixture。

## D. 排序、冲突、遗漏
- [ ] 排序公式/权重/每条分项与证据写入 `ranking.json`；evidence_strength 不高于证据来源。
- [ ] `conflicts.json` 覆盖字段冲突、同题碰撞、supplied opinions（含 fixture label、unresolved）；无 opinion 被丢掉。
- [ ] `omissions.json` 覆盖零命中查询、无记录数据库、元数据缺口、无全文纳入、待裁决簇、未覆盖 facet、下轮建议、范围限制。
- [ ] `report.md` 数字与 JSON 一致（raw→簇→screened→include/maybe/exclude）。

## E. 可复现与诚实
- [ ] `evidence_log.json` 记录 ingest/dedupe/screening/ranking/conflicts 链；输入 sha256 在 manifest/sources。
- [ ] 重跑 ingest→dedupe→screen→finalize 结果一致（确定性自检）。
- [ ] 失败/缺失/未做项分别说明；没有把 proposed 写成 executed、把 fixture 写成事实、把 maybe 写成 include。
