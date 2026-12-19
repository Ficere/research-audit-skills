# 示例（合成自检案例，非正式案例答案）

- `synthetic_case/`：自造的虚构小麦盐胁迫 × 内生菌接种温室析因实验（3 个候选方案 v1/v2/v3、资源/价格/预约/伦理契约、有限参数域、10 条必需验证含 1 条本地自定义规则、效应量/功效要求）+ 协议摘录。
- `example_output/`：本 Skill 在该合成案例上的**示例输出**（`case_id=SELF-DESIGN-01`，不是正式案例结果），由 `scripts/selfcheck.py` 生成；`*.input.example.json` 为 Agent 按 schema 写入的输入。

复现：`python3 scripts/selfcheck.py --work /tmp/design-selfcheck`
