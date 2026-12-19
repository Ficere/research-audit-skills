# examples

- `synthetic_case/` — 自造的合成输入（**不是**正式案例，也不是答案）：
  - `sources/source_a_bibliography.json`（3 条 JSON 书目记录）
  - `sources/source_b_table.csv`（3 条 CSV 导出，字段名/DOI URL/日期格式不同）
  - `sources/source_c_page.html`（4 行 HTML 表格，含重复 DOI、同 DOI 不同标题、
    同标题不同年份、不同 DOI 的近重复标题）
  - `target_seed.json` — 初始 SQLite 目标库的 schema + 种子行；运行时由 `selfcheck.py`
    生成 `target.sqlite`（提交包不放二进制 DB）
  - `case.json` / `task.md` — 合成契约与任务说明
- `example_output/` — 对 `synthetic_case` 运行完整流程得到的产物（`case_id=SYN-MIG-001`），
  用于说明输出结构与 `result.json` 的契约映射，**仅为示例**。其中 `sources/` 是来源副本。
- 复跑：

```bash
python3 scripts/selfcheck.py --work work
# → RESULT: PASS (48/48 checks)
```
