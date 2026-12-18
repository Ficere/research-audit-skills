# 示例（合成，非正式案例答案）

`synthetic_case/` 是自造的虚构手稿（大学生睡眠时长与注意力横断面调查，人物、数字、DOI
全部虚构），用于演示输入契约与完整流程；`example_output/` 是 `scripts/selfcheck.py`
在该合成输入上真实跑出的产物，**不是**任何正式测试案例的答案。

- 输入：`case.json`（含 `output_contract`）、`task.md`、`material.md`
- 中间文件（自检生成）：`audit.input.example.json`（Agent 填写的 `audit.json` 示例，
  展示 9 条 finding 覆盖六类 + 待复核项）
- 产物：`audit_report.md`、`findings.json`、`claims.json`、`evidence.json`、
  `run_notes.md`、`result.json`

复现：

```bash
cd <skill-root>
PYTHONDONTWRITEBYTECODE=1 python3 scripts/selfcheck.py --work /tmp/ccv_selfcheck
```

该命令会重建 `examples/example_output/` 并打印 `RESULT: PASS (N/N checks)`。
