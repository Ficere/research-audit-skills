# 交付质量清单（逐项勾选）

## A. 任务与契约
- [ ] 已读 `task.md`、`case.json` 的 `output_contract`、数据字典与说明材料（不是只看文件名）。
- [ ] `result.json` 含 `case_id`、`status` 与契约全部字段（`validation.json.gate == "PASS"`）。
- [ ] 契约要求的每个对象/步骤/字段/格式都覆盖（列出对照表：任务要求 → step id → 产物）。
- [ ] 任务明确要求的数字/表格/图/查询在 `tables/`、`figures/`、`stats.json` 有对应物。

## B. 正确性
- [ ] 主数字可复算：同一 `analysis_plan.json` 重跑结果一致（确定性）。
- [ ] 清洗规则每步有前后行数与改动数；原始文件 sha256 不变。
- [ ] 缺失不是 0；缺失处理口径明确并记录。
- [ ] 异常点按可复算判据标记/处理，不私自删值。
- [ ] 统计方法选择有理由（样本量、分布、类型），n 与丢失行数都报告。
- [ ] 相关/回归不写成因果；回归报系数/SE/p/R²/n。
- [ ] SQL 为只读且查询原文、参数、返回行数、db sha256 已记录。
- [ ] 图从同一数据生成，含标题/轴标签/n/来源。

## C. 可核验性
- [ ] `input_manifest.json` / `sources` 含每个输入文件 sha256；
- [ ] `analysis_log.json` 每步有参数、输入来源哈希、输出文件；
- [ ] `result.json.artifacts` 列出产物并含 sha256；报告数字与产物一致；
- [ ] `findings` 每条指到 step id 与实际数字。

## D. 诚实性
- [ ] `status` 与 `stats.json`/`checks.json` 一致（有错就 partial）；`uncertainty` 写明未做/未验证/口径选择。
- [ ] 缺数据、缺工具、失败查询、无法解释项分别说明；没有把规划写成已完成。
- [ ] 无编造文献/数据/工具状态/平台分数。

## E. 复用与体验
- [ ] 输入 schema 变化时只需改 `analysis_plan.json`；没有案例硬编码；
- [ ] 脚本仅标准库，路径参数化（`--input/--work/--out`）；
- [ ] 错误信息能指导修复（缺文件、未知 dataset、SQL 守卫、奇异矩阵等）。
