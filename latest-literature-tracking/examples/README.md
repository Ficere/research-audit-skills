# 示例（合成，非正式案例答案）

`synthetic_case/case.json` 是自造的合成输入（全部记录、标题、DOI 虚构），包含：

- `subscription`（主题/查询/来源/UTC 时区/窗口 `[2026-11-01, 2026-11-08)`/提醒策略）
- `previous_window` 与 `previous_snapshot`（2 条上一快照：一条已发表旧文、一条 arXiv 预印本）
- `records`（9 条本窗口记录：新论文的多来源与重复条目、预印本转正式版、撤稿公告、更正公告、
  旧文献延迟入库、窗口外旧预印本、已见旧文重复）
- `sources_status`（pubmed 限流 429 → 覆盖不完整）

`example_output/` 是 `scripts/selfcheck.py` 在该输入上真实跑出的文本产物：

- `tracking_report.md`、`new_items.json`、`events.json`、`digest.json`、`evidence.json`、
  `state.json`（= state_next）、`replay.json`、`run_notes.md`、`result.json`
- `subscription.input.example.json`、`records.input.example.json`、`state.input.example.json`
  （规范化输入）、`run.input.example.json`（引擎完整 run）

复现：

```bash
cd <skill-root>
PYTHONDONTWRITEBYTECODE=1 python3 scripts/selfcheck.py --work /tmp/llt_selfcheck
```

输出末尾应为 `RESULT: PASS (N/N checks)`。
