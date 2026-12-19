# 交付质量清单（manuscript-evidence-review）

## A. 任务与契约
- [ ] 已读 `task.md`、`case.json` 的 `output_contract` 与 `review_facets`/requirements；每个 facet 都有 coverage 记录。
- [ ] `result.json` 含 `case_id`、契约全部字段（`validation.json.gate == "PASS"`）；`status`/`result_status` 语义正确。
- [ ] `review_report.md` 覆盖：稿件来源/sha、状态、facet 覆盖表、逐条 findings、needs_review、未查/限制、信号说明。

## B. 逐条 findings
- [ ] 每条：facet 合法、type/severity 合法、块号存在、引文逐字（≥6 字符）、issue/evidence 明确；非 needs_review 有可执行 revision；needs_review 有 question。
- [ ] 位置精确到 block_id 与字符偏移；`evidence.json.all_verified == true`。
- [ ] 类型区分清楚：事实/数字错误 vs 证据不足 vs 规范问题 vs 建议；不把推断写成事实。
- [ ] 没有编造的问题/引文/文献；0 条 findings 也合法（全部 pass）。
- [ ] 预检信号逐条核实；未采纳的误报在 coverage notes 说明；不把信号直接当 finding。

## C. 覆盖与诚实
- [ ] 未查的 facet `checked:false` 并在 `unchecked_facets`；此时 `result_status=partial`。
- [ ] 不能确认的条目用 `needs_review`（不猜、不硬判错误）；不确定项列为限制。
- [ ] 限制写明：只审提供文本、未联网核验外部文献/原始数据/图片；相关判断基于稿内参考列表与正文。
- [ ] 无编造平台分数/工具状态/数据。

## D. 可复现与复用
- [ ] 稿件 sha256、块 id、字符偏移、预检 `numbers` 与信号记录在产物；重跑确定性一致。
- [ ] 输入 schema/facet 变化只需改 `findings.json`/`coverage.json`；脚本无案例硬编码、仅标准库。
- [ ] 错误信息能指导修复（quote_not_in_block、unknown_block_id、unknown_facet、suggested_revision_missing、needs_review_question_missing、facet_missing_in_coverage 等）。
