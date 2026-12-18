# 输入与输出契约（学位论文与长文档写作）

## 输入（运行时）

- `/input/case.json`：`case_id`、`task_instruction`、`source`、`output_contract`（键可能变化）、
  常见 `organizer_edit_workorder`：
  - `target_ids`：本次只允许在这些段落加编辑批注；
  - `task` / `operation_requirements`：实际修改动作与必需回执；
  - `consistency_scope` / `boundaries` / `source_fidelity`：检查范围、边界与事实保真要求。
- `/input/task.md`：完整题面；不得只看摘要。
- 组织方材料：完整原稿的「分节可编辑工作章节」（Markdown/TXT/DOCX/PDF/LaTeX），
  以及工作单 JSON（可能独立文件，也可能内嵌在 case.json）。
- 运行时工具：`scientific-python`、`official-deepseek-harness`、`pdf-text-tool`、
  `pdf-render-tool`、`ocr-tool`、`latex-compiler`、`office-renderer`、`browser-automation`、
  `font-discovery`（见 `environment/resources.yaml`）。不联网补写。

## 发现的输入

`read_case.py` 会写：
- `case_facts.json`：case_id、output_contract 键、workorder、target_ids、manuscript_files、
  constraints；
- `source_index.json`：每个输入文件的 sha256、格式、抽取字符数、`no_text_layer`；
- `target_scan.json`：每个 target id 在材料中的出现次数。

稿件发现顺序：case/workorder 中显式路径 → 文件名含 manuscript/chapter/draft/source/
working/正文/章节/稿件/初稿 → 其他非元数据文档。多份章节按文件名排序合并。

## 输出（`/app/output`）

| 文件 | 说明 |
|---|---|
| `result.json` | 必须含 `case_id` 与 `output_contract` 的每个键；外加 `status`、`version`、`summary`、`uncertainties`、`files` |
| `revised_manuscript.md` | 可编辑修订稿：原稿全部块 + 已接受的编辑批注块（带 `Editorial annotation · CHG-xxx · not part of the original source` 标记） |
| `original_manuscript.md` | 由导入块重建的原稿（不含任何批注），用于逐字比对 |
| `evidence_map.json` | 每条已接受批注 → 目标块、精确引文、`verified`、定位、来源文件 |
| `change_log.json` | 所有 change（propose/accept/reject/reapply）、版本列表、回执摘要 |
| `preserved_facts.json` | 原稿块哈希与数量、被改动块数（应为 0）、目标段数字/引用/图表编号 |
| `version_diff.json` | 首版→当前版：块文本是否改变、批注增删、统一 diff |
| `uncertainties.json` | 材料不足、冲突、待人工确认、环境限制 |
| `export_preview.html` | 自包含 HTML 预览（打印友好；批注高亮；证据引文） |
| `deliverable_manifest.json` | 每个输出文件的字节数和 sha256 |

可选：`workflow_receipts.json`（复制 `$W/revision/import_receipt.json` 与
`fault_receipts.json` 摘要）；`--pdf` 且装有 weasyprint/pandoc 时 `export_preview.pdf`
（运行时二进制产物，不放进 Skill 提交包）。

## `result.json` 字段映射

`finalize.py` 按契约键映射：

- `case_id` → 原样保留；
- `deliverable` / `*manuscript*` / `*result*` / `*artifact*` → 修订稿对象
  （`path/format/original/preview/accepted_annotations/blocks`）；
- `preserved_facts` / `*fact*` → 保真摘要与目标清单；
- `evidence_map` / `*evidence*` / `*source*` / `*citation*` → 证据映射摘要；
- `change_log` / `*change*` / `*version*` / `*diff*` → 改动与版本摘要；
- `status` → `ok` / `partial`；
- `uncertainties` / `*limit*` / `*manual*` → 不确定性列表；
- 其他未知键：优先从 `$W/contract_extra.json` 取同名值；否则映射到最接近的交付物或
  指向 `deliverable_manifest.json`。**不得删键或改名**。

## 状态语义

- `ok`：所有 `target_ids` 都有 **accepted** 批注，且全部 target 已解析；
- `partial`：存在未解析 target、未被接受批注的 target、或没有任何 accepted 批注。
  `uncertainties` 必须写明缺什么、为什么、人工下一步。
