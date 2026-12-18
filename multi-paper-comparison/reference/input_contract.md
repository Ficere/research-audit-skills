# 输入契约与输出映射

## 运行时输入（/input）

| 路径 | 内容 | 用法 |
|---|---|---|
| `/input/case.json` | `case_id`、`task_instruction`、`output_contract` | `discover_input.py`；`output_contract` 每字段映射到输出文件并出现在 `result.json` |
| `/input/task.md` | 案例任务说明 | **完整读** |
| `/input/comparison-workorder.json` | 共同字段（`fields`）、可比维度（`comparability_dimensions`）、文档清单（`documents`，含 `source_document_id` 与文件名）、问题/目标（`targets`）、别名词表（`equivalence`/`aliases`）；**schema 不固定** | `workorder.py` 启发式解析并在 `workorder_summary.raw_by_path` 保留原文 |
| `/input` 下语料文件 | 论文全文（PDF/XML/TXT/MD/JSON/CSV；可能在 `corpus/`、`artifacts/`） | `corpus_extract.py` → `corpus.json` + `corpus.txt` |

题面明确要求（Concrete input interface v2）：

- 读取 `/input/comparison-workorder.json` 与全部语料文档；构建共同字段比较矩阵，
  每个单元格带**精确的 `source_document_id` 与 `paragraph_id`**；
- 在做**定量整合之前**先检验 task、metric、units、material、pollutant、budget 等的可比性；
- **保留所有不可比与未报告的条件**；**不得把不同数据集或不同染料合并**；
- 只给单篇论文总结不满足多文档比较；
- 公开示例是合成的；真实论文、具体目标值、隐藏预期读法与正式结论只在评测时提供。

## 文档与段落 ID

| 来源 | `source_document_id` | `paragraph_id` |
|---|---|---|
| workorder `documents[].source_document_id`/`doc_id`/`id` | 原样使用 | — |
| 文件名（未在 workorder 登记） | 文件名去扩展名 | — |
| XML（`p`/`para`/`title`/`caption`/`table-wrap`/`fig`/`list-item`/`disp-formula`/`abstract` 等） | workorder 或文件名茎 | 元素 `id` 属性；否则 `p001…`（`id_origin.paragraphs=element_id_or_assigned`） |
| 结构化 JSON（`documents[]`/`papers[]` 含 `paragraphs[]`，每项 `paragraph_id`/`id` + `text`/`content`） | 条目自身 id 或 workorder | 保留原 `paragraph_id`/`id`；缺失才分配 |
| TXT/MD/PDF/DOCX | workorder 或文件名茎 | 按空行/抽取块分配 `p001…`（`id_origin.paragraphs=assigned`） |

`corpus.txt` 段落前缀 `[source_document_id#paragraph_id]`；`corpus.json` 的 `paragraphs[].anchor`
同格式。**引用必须用这个格式**，不要用文件名/页码/行号代替。

## 输出文件与 output_contract 映射

| 字段名含 | 映射文件 |
|---|---|
| matrix / comparison / table / extraction / field / row | `comparison_matrix.json` |
| comparab / gate / pairwise | `comparability.json` |
| synthes / pool / stat | `synthesis.json` |
| evidence / card / source / citation / trace / map | `evidence_cards.json` |
| answer / question / finding / claim / conflict | `answers.md` |
| report / summary / deliverable / documentation / readme | `report.md` |
| change / log / run / status | `run_notes.json` |
| result / case_id | `result.json` |

未匹配字段 → 生成以字段命名的索引 `.md`（列出实质交付物与计数），保证每个契约字段都有非空文件。

## result.json 字段

必需：`case_id`（原样保留）＋ 每个 `output_contract` 字段（值为相对路径；`case_id` 字段值保留
原 case id）。另含：`status`、`status_reason`、`generated_at`、`summary`、`output_contract`、
`outputs`、`files`、`documents[]`、`fields`、`dimensions`、`matrix_counts`、`comparability_summary`、
`synthesis_summary`、`answers`、`limitations`、`missing_documents`、`sources`、`validation`、
`run_notes`。

## 状态语义

| status | 条件 |
|---|---|
| `ok` | ≥2 篇文档有 `reported` 单元格；矩阵校验通过；可比性与整合已确定性重算；answers 证据有效 |
| `partial` | 校验有问题/缺单元格/文档不足 2 篇有 reported/overview 声明 partial 或 insufficient_evidence |
| `insufficient_evidence` | 没有足够可报告证据（overview 声明） |
| `failed` | 没有可读文档 |
