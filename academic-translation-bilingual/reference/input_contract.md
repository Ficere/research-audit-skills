# 输入契约与输出映射

## 运行时输入（/input）

| 路径 | 内容 | 用法 |
|---|---|---|
| `/input/case.json` | `case_id`、`task_instruction`、`output_contract`、可能的 `target_language`、`source{title,doi}` | `discover_input.py`；`output_contract` 每字段映射到输出文件并出现在 `result.json` |
| `/input/task.md` | 任务说明（目标语言、纯译文/双语对照/修订标记、格式与术语要求） | **完整读**；决定 `target_language` 与输出形态 |
| `/input/manuscript.*` / `paper.*` / `artifacts/…` | 源稿（PDF/DOCX/TXT/MD/XML/JSON） | `source_extract.py` → `source_segments.json` + `source.txt`（`[sNNN]` 句段） |
| `/input/glossary.csv|json`、`terms.*`、`terminology.*` | 可选输入术语表（`source,target[,note]` 或 JSON 列表/映射） | `glossary_extract.py` → `glossary_input.json`（**锁定**，agent 必须沿用） |

公开示例（interface-example）字段：`case_id`、`task_instruction`、`output_contract{case_id,
deliverable, preserved_facts, evidence_map, change_log}`、`source{title,doi}`；`case_id` 原样保留。
题面说明：正式测试案例、白板与评分由平台提供，公开示例是合成的；作者不提交预制答案。

## 源段落与锚点

`source_extract.py` 产出 `segments[]`：`segment_id`（`s001…`）、`para_id`（`pNNN`）、`section`、
`kind`（`title|heading|paragraph|reference|formula|table`）、`text`、`source_ref`（`file#sNNN`）。
锚点格式统一为 `segment_id`（如 `s004`），`evidence_map.json` 用 `source_ref` 与 `segment_id`。
参考文献整段不拆句，公式/表格行单独成段；正文按句拆分（英文按 `.?!` + 大写起始；中文按
`。！？`；保护 `et al.`、`e.g.`、`Fig.` 等缩写）。

## 输出文件与 output_contract 映射

| 字段名含 | 映射文件 |
|---|---|
| deliverable / translation / transl / manuscript / draft / target / 译文 | `translation.md` |
| bilingual / align / 对照 / parall | `bilingual.md` |
| preserved / preserve / fact / number / terminolog / glossary / term | `preserved_facts.json` |
| evidence / source / map / citation | `evidence_map.json` |
| change / log / modif / revision / track / diff | `change_log.json` |
| report / summary / review / qa / check | `report.md` |
| result / case_id | `result.json` |

未匹配字段 → 以字段名命名的索引 `.md`（列实质交付物与计数），保证契约字段均有非空文件。

## result.json 字段

必需：`case_id`（原样保留）＋ 每个 `output_contract` 字段（值为相对路径；`case_id` 字段值保留
原 case id）。另含：`status`、`status_reason`、`generated_at`、`summary`、`output_contract`、
`outputs`、`files`、`source_language`、`target_language`、`counts`、`flags{by_type,
unacknowledged, acknowledged}`、`glossary`、`claims`、`human_confirmations`、`unresolved`、
`limitations`、`sources`、`validation`、`run_notes`。

## 状态语义

| status | 条件 |
|---|---|
| `ok` | 全部源段落已译；校验通过（无未确认标记、无术语冲突）；无 `omissions`、无 `unresolved`；overview 声明 ok |
| `partial` | 有 `omissions`、`unresolved`、校验问题，或 overview 声明 partial/insufficient_evidence |
| `insufficient_evidence` | overview 声明（例如稿件无法读取/无法确定目标语言） |
| `failed` | 没有抽取到任何源段落 |
