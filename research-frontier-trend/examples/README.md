# 示例（合成自检案例，非正式案例答案）

- `synthetic_case/`：自造虚构的 2016-2024 水稻冷害与根系微生物组文献集（14 条记录，含 1 条社论被排除、2 条 online_year 与 year 不同、2 条主题同义变体、1 条综述、2 条预印本、2 条缺被引数据）+ 检索协议 + notes。
- `example_output/`：本 Skill 在该合成案例上的**示例输出**（`case_id=SELF-TREND-01`，不是正式案例结果），由 `scripts/selfcheck.py` 生成；`analysis.input.example.json` 为 Agent 按 schema 写入的分析输入。

复现：`python3 scripts/selfcheck.py --work /tmp/trend-selfcheck`
