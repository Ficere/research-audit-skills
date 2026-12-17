# `work/rewrites.json`（Agent 撰写的入口）与输出契约

## 输入：`work/rewrites.json`

```json
{
  "case_id": "…",
  "targets": [
    {
      "target_id": "E02",
      "replacement": "E02 ……（整段可直接替换原稿 E02 段；开头保留 E02 标签）",
      "kept_original": false,
      "keep_reason": "",
      "edit_goal": "来自 Word/任务说明的该段编辑委托（一句话）",
      "ai_issues": ["套话（值得注意的是）", "重复（仍需进一步研究）"],
      "preserved_points": ["保留 r=-0.62、p=0.008、n=36", "保留 Li et al., 2023 落点", "保留‘可能提示’的推断强度"],
      "confidence": "high",
      "uncertainties": []
    }
  ],
  "uncertainties": ["整案的待复核/不确定项"]
}
```

- `targets`：**每个 E## 一条**，顺序不限；`replacement` 为整段替换文本（含编号标签）。
- `kept_original=true` 只用于保留原句（如 C01 E01）——必须给 `keep_reason`；改稿不同则不需要。
- 不要写 `original`（脚本从 Word 取，写了也会以 Word 为准并校验）。
- 不确定的语义判断写入 `uncertainties`，不要靠改原文猜测。

## 输出（`assemble_outputs.py` 生成）

| 文件 | 内容 |
|---|---|
| `replacement_text.md` | 逐段替换稿（E01–E08，可直接粘贴），每段 `## E##（pNNN）` + 替换文本 |
| `fidelity_checklist.md` / `fidelity_checklist.json` | 每段 × 8 类核对：结论（preserved/needs_review/not_applicable）、原稿依据、改稿依据、备注 |
| `rewrites.json` | 每段原稿/改稿/是否保留/编辑委托/AI 问题/保真要点/风格指标 |
| `rewrite_report.md` | 摘要、目标对照表、逐段前后对照、保真核对表、校验记录、不确定项、方法 |
| `evidence.json` | 原稿 sha256、目标段高亮、校验记录、风格指标、不确定项 |
| `checklist.json` | 同 `fidelity_checklist.json`（契约别名） |
| `result.json` | **统一外层字段**：`case_id`、`result`（targets + checklist）、`evidence`、`status`、`uncertainties`；并包含 `output_contract` 的全部字段映射 |

`status`（任务状态）：`success`（全部目标通过保真校验）｜`partial`（缺目标或有校验错误）｜
`failed`（未找到可读 Word/目标）。`result.json` 同时保留 `status_reason`、`summary`。

若 `case.json` 的 `output_contract` 指定了其他字段/文件名，`assemble_outputs.py` 按映射写出
并在 `result.json` 填对应字段；检查 `CONTRACT:` 输出。`result` 字段按统一外层约定保留，
不会被契约字段覆盖（契约里若另有 `result` 文件字段，写入 `result_file`）。
