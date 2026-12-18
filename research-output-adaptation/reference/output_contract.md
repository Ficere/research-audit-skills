# 运行契约与输出映射（Output contract）

## 输入（运行时）

- `/input/case.json`：`case_id`、`task_instruction`、`output_contract`（字段→说明），以及读者/体裁/约束
  （字段名可能是 `audience`/`target_reader`/`constraints.max_words`/`required_sections` 等，不保证统一）。
- `/input/task.md`：完整任务说明（可能包含读者、字数、必含章节、禁止事项）。
- `/input` 下的其他材料：源文（md/txt/json/csv/pdf/docx）、术语表、风格说明等。
  **以实际文件为准；不假设字段名，不假设预抽取好的答案层。**
- Skill 安装位置：`/skills/weekly-skill`；工作目录 `/app/work`；输出目录 `/app/output`。

## 输出（本 Skill 约定）

| 文件 | 内容 |
|---|---|
| `deliverable.md` | **主产物**：可直接使用、可继续编辑的目标文稿（Markdown） |
| `preserved_facts.json` + `.md` | 每个必须保留的数字/引用/图表/条件：原值、单位、源定位、稿内定位、是否保留 |
| `evidence_map.json` | 稿件每句 → 源句定位/原文引文/匹配度；KEEP 论断 → 稿句（反向覆盖） |
| `change_log.md` + `.json` | 源句 keep/compress/drop + 理由；稿段→源段；人工确认项；未解决项；限制 |
| `audience_brief.md` | 读者、体裁、长度/章节约束、假设、线索来源 |
| `limitations.md` | 假设、需要复核的警告、未解决项、未本地验证范围 |
| `terminology.json` | 锁定术语、允许缩写/行话（来自 `$W/terminology.json` 或自动生成） |
| `fidelity_report.json` + `.md` | 核对明细（16 项检查、错误/警告与定位符） |
| `contract_fields/<field>.json` | 每个 `output_contract` 字段的独立摘要（字段名、说明、映射规则、状态、摘要） |
| `result.json` | 契约入口：`case_id` + 每个 contract 字段 + `artifacts` + `status` + 限制 |

## `result.json` 字段映射规则

`assemble.py` 读取 `case.json.output_contract` 的**每一个键**，按语义映射到产物相对路径
（`case_id` 原样保留；`status` 为 `ok|partial`）：

| 字段名关键词（不区分大小写） | 映射值 |
|---|---|
| `deliverable` / `manuscript` / `draft` / `article` / `adapt` / `rewrite` / `output_text` / 稿件 / 改写稿 / 目标文稿 / 正文 | `deliverable.md` |
| `preserved_fact(s)` / `preserved` / `fact(s)` / `fidelity` / `retention` / 保留 / 事实 | `preserved_facts.json` |
| `evidence_map` / `evidence` / `source_map` / `provenance` / `citation_map` / `trace` / 证据 / 来源 | `evidence_map.json` |
| `change_log` / `change(s)` / `diff` / `revision` / `modification` / 修改 / 改动 / 差异 | `change_log.md` |
| `terminolog*` / `term*` / `glossary` / 术语 | `terminology.json` |
| `audience` / `reader` / `profile` / `target` / 受众 / 读者 | `audience_brief.md` |
| `limitation*` / `uncertain*` / `unknown` / `gap` / `open_question` / `confirm` / 局限 / 不确定 / 待确认 | `limitations.md` |
| `status` / 状态 | `ok` 或 `partial` |
| 其他任意字段 | `contract_fields/<sanitized_key>.json`（含该字段说明与全部产物索引），并在 `mapping_log` 记录 |

每个 contract 字段另有 `contract_fields/<field>.json`，`result.json` 里的 `contract_field_artifacts`
给出对应关系。**如果评分器期望字段值是内联文本而不是路径**：仍保留该键，路径值指向的文件包含完整内容；
`result.json` 的 `summary` 也给出关键数字。不要删除任何 contract 键。

## 状态约定

- `status: "ok"`：核对无 ERROR，所有 contract 字段有值，主产物非空。
- `status: "partial"`：仍有未解决项（源文缺失/矛盾、核对 ERROR、工具不可用）。`unresolved` 列出每条
  未完成的内容，`limitations` 说明原因；**不伪造**已完成。
- 人工确认项放 `change_log.json.human_confirmations`，每条带 `issue`/`message`/`question`。

## 预算与资源

- 平台每个案例：3 个固定隐藏案例 × 3 次重复；模型请求 64 次、900 秒、每次响应 16384 tokens。
- Skill 资源：≤50 个 UTF-8 文本文件，单文件 ≤500KB，总计 ≤2MB，无符号链接、无二进制。
- 运行时可用的工具/路径以 `environment/resources.yaml` 为准；本 Skill 不依赖外部网络。
- 不提交预置答案/正式测试输出；不做基础 Agent 对照打分（由平台生成）。

## 可复现性

- 所有脚本确定性输出（无时间戳、无随机排序）；相同输入跑两次产物字节一致。
- 源文件 sha256 记录在 `result.json.sources` 与 `source_model.json`。
