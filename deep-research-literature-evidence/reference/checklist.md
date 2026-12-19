# 交付前检查清单

## A. 问题拆解与协议
- [ ] `analysis.research_question` 与 `case.json` 一致。
- [ ] 子问题可独立检索，覆盖原问题的对象/机制/方法/时间/范围/比较等维度；依赖无环。
- [ ] `protocol.pre_registered=true`、`screening_stage`、`date`、`registration_note` 齐全。
- [ ] 每个子问题至少一条查询；查询含 query/scope/order/stop_condition；依赖无环。
- [ ] 纳排标准有编号（来自 case 或 analysis）；筛选覆盖全部记录、理由具体、标准对应。

## B. 证据与回链
- [ ] 每条 evidence 的 quote 在其 locator（block/page）中逐字命中（优先用 grep 的输出）。
- [ ] 每条 evidence 的 record 是 include，source 与记录来源一致；paraphrase/strength/type 齐全。
- [ ] 每条 claim 有 evidence_ids 且回指一致；supported 至少有 1 条 supports；
      key_numbers 都在关联引文中。
- [ ] 每条 include 的记录至少被一条 evidence 使用。
- [ ] 每个来源要么被证据使用、要么其记录全部排除、要么 `sources_not_used` 写明原因。

## C. 冲突、空白、综合
- [ ] 冲突列双方 claim/证据/positions，resolution 合法，resolution_text 有推理；
      unresolved_bounded 有 bounds。
- [ ] 每个子问题恰好一条 synthesis；answered/partially 挂 claim；no_evidence 挂 gap。
- [ ] 空白区分 evidence_gap/search_gap，basis 引用编号/事实；无套话无依据。
- [ ] 结论区分 fact/inference/uncertain；不把推断写成事实，不越过证据范围。

## D. 建议与契约
- [ ] proposal 的 actions 具体；逐条回应 `case.json.constraints`（respected=true + how）；
      bounded=true；not_claimed/uncertainty 非空；evidence_claim_ids 全部存在。
- [ ] `validate_evidence.py` 输出 `RESULT: PASS`。
- [ ] `result.json` 含 `case_id` 与全部 `output_contract` 键，值指向真实非空相对路径文件。
- [ ] 报告引文与证据矩阵一致；`quote_match` 为 exact/loose；无编造文献/数字。
- [ ] limitations 写明范围/来源/方法限制；未用来源有原因。

## E. 常见 FAIL → 修法
| 检查 | 症状 | 修法 |
|---|---|---|
| D03 | 未预注册/查询未覆盖 | 补 protocol/criteria；为缺查询的子问题加查询 |
| D04 | 漏筛/标准不对 | 每条记录一条判定；criterion 用编号（IC1/EC1） |
| D05 | 引文不逐字/locator 对不上 | 用 grep_sources 的句与定位；不改写引文 |
| D06 | 关联记录未纳入/来源不符 | 改 record_id/source_id 或筛选判定 |
| D07 | claim 无证据/数字不在引文 | 补 evidence 或删/改数字与状态 |
| D08 | 冲突缺一侧/缺理由 | 补 positions 与 resolution_text；未决写 bounds |
| D09 | synthesis 不全 | 每个子问题一条，状态与 claims/gaps 对应 |
| D10 | gap 套话/无依据 | 写具体 statement + basis（带编号）+ 关联 id |
| D11 | 约束未回应 | 按 case.constraints 逐条写 respected/how |
| D12 | include 记录未用 | 补证据或改 exclude 并写理由 |
| D13 | 来源未解释 | 加证据/排除其记录/写 sources_not_used |
| D14 | 研究问题不一致 | 抄 case.json 的 research_question |
