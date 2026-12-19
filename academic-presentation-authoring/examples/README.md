# examples

- `synthetic_case/` — 自造合成输入（**不是**正式案例，也不是答案）：
  - `materials/paper.txt`（合成论文文本；`selfcheck.py` 运行时转成 `materials/paper.pdf`）
  - `case.json`（受众、8 分钟 / 5 页、模板/起始 deck 提示、规则/约束、output_contract）
  - `task.md`
  - `deck_plan.synthetic.json`（仅自检用：5 页 = 标题 + 2 内容（含双栏）+ 限制 + 结论；
    6 条逐字引文、每页讲稿与 uncertainty）
  - `template.pptx` / `starting_deck.pptx` **不在本目录**：由 `selfcheck.py` 用 python-pptx 在运行时
    生成（提交包只收文本文件，二进制不能入库）
- `example_output/` — 对合成案例跑完整流程的**文本部分**产物（`case_id=SYN-PPT-001`）：
  `result.json`、`presentation_report.md`、`slide_evidence_map.json/.csv`、`source_map.json`、
  `template_report.json`、`render_manifest.json`、`notes.md`、`speaker_notes.md`、`deck_plan.json`、
  `change_log.json`、`validation_report.json`、`run_notes.json`、`preview/deck_preview.html`。
  成品 `deck_final.pptx` 与真实渲染图是运行时二进制，不在示例内。
- 复跑（需 python-pptx，例如打包的 runtime python）：

```bash
PY=/path/to/python-with-pptx
PYTHONDONTWRITEBYTECODE=1 $PY scripts/selfcheck.py --work work
# → RESULT: PASS (38/38 checks)
```
