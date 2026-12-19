# 示例（合成自检案例，非正式案例答案）

- `synthetic_case/`：自造的 2 篇虚构论文 + 1 个 CSV（含材料未报告信息、跨文冲突、可翻译句与可计算前后值）；自检时还会在临时目录动态生成一个最小 PDF 附录来测试 PDF 解析（PDF 是二进制，不放进提交包）。
- `example_output/`：本 Skill 在该合成案例上的**示例输出**（`case_id=SELF-READ-01`，不是正式案例结果），由 `scripts/selfcheck.py` 生成。

复现：`python3 scripts/selfcheck.py --work /tmp/read-selfcheck`
