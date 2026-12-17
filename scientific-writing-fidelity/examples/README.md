# 示例（合成案例，非正式案例答案）

- `synthetic_case/`：虚构中文稿件《城市绿地与地表温度关系研究》的文本表示
  （`doc.txt`，含 E01–E08 目标段、黄色高亮标记、编辑要求段、表格与未编号上下文段）、
  `case.json` 与 `task.md`。**原稿 .docx 未随包提交**（提交包只收文本文件）；可用
  `python3 scripts/selfcheck.py --work /tmp/rewrite-selfcheck` 在临时目录生成同类 docx 并复跑。
- `example_output/`：本 Skill 在合成案例上的**示例输出**：`replacement_text.md`、
  `fidelity_checklist.md/json`、`rewrites.json`、`rewrite_report.md`、`evidence.json`、
  `result.json` 与 Agent 输入的 `rewrites.input.example.json`。`case_id = SELF-RW-01`，
  **不是任何正式案例的结果**。

合成案例故意设置：E01 按约定保留原句并说明；E02 套话“值得注意的是”+重复；E03 括号内重复
“温差范围”；E04 假设/将于（待验证）；E05 示例（为例/e.g.）+尚未验证；E06 引文归属+否定；
E07 综上所述+拔高表态+未来计划；E08 In conclusion + 因果/强表述（需保留强度）。

复现：

```bash
cd /path/to/skill   # 本目录的上一级（含 scripts/）
python3 scripts/selfcheck.py --work /tmp/rewrite-selfcheck
```
