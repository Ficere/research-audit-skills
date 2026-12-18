# 输入契约与输出映射

## 运行时输入（/input）

| 路径 | 内容 | 用法 |
|---|---|---|
| `/input/case.json` | `case_id`、`task_instruction`、`output_contract`、可能的任务约束/字段说明 | `discover_input.py` 解析；`output_contract` 每个字段都会映射到输出文件并在 `result.json` 出现 |
| `/input/task.md` | 案例任务说明、检查重点、材料范围 | **完整读完**；评分重点常在这里 |
| `/input/artifacts/publisher-source.xml` | 已提供原始出版商 XML 的原样副本（含 MathML 公式节点，带来源 ID） | `extract_materials.py` 抽取公式节点 + 文本块 |
| `/input/artifacts/source-formulas.xml` | 上述 XML 中实际公式节点的派生子集，保留 MathML 分式/上下标/来源 ID | 公式目录；**不是**线性化答案或推导 |
| 其他 PDF/DOCX/TXT/JSON/CSV | 论文正文、补充材料、报告、约束 | 扁平化为 `[file#bNNNN]` 文本块；JSON 原样保留为文本 |

关键事实（题面明确说明）：

- 本题有 3 个固定案例；其中两个提供保留 MathML 结构的出版商公式节点（`publisher-source.xml`
  与 `source-formulas.xml`），**另一个案例没有公式表示、没有逐条预测、也没有可复算的原始数据**。
- 对没有公式表示的案例：可以核对**明确指标与条件**；需要缺失对象的推导/复算必须报告
  `partial` 或 `insufficient_evidence`；**不得反推公式，不得把未知填 0**。
- 不按旧学科标签补写数学对象：一切以实际论文内容为准。

## 锚点（source_ref）

| 形态 | 指向 | 合法示例 |
|---|---|---|
| `相对路径#bNNNN` | `materials.json` 中该文件的第 NNNN 个文本块 | `artifacts/publisher-source.xml#b0003` |
| `相对路径#公式ID` | `formulas_raw.json` 中以该 ID 为 `formula_id` 的 MathML 节点（`source_file` 为路径） | `artifacts/publisher-source.xml#eq-mm` |
| `case.json#路径` | `facts.json` 中的 JSON 叶子（`$.a.b` 形式） | `case.json#$.constraints.rpm_max` |
| `materials.txt#bNNNN` | 全局唯一块 id 时可用（有歧义则不可解析） | `materials.txt#b0001` |

`quote` 必须逐字（允许只取连续片段；多段用 `...` 连接，每段都要能在来源中找到）。

## output_contract → 生成文件

`assemble_outputs.py` 按字段名关键词映射；未知字段生成一个以字段命名的索引 `.md`，保证每个契约
字段都有非空文件。

| 字段名含 | 映射文件 |
|---|---|
| equation / latex / formula | `equations.json` |
| symbol / variable / glossary | `symbol_table.json` |
| derivation / reasoning | `derivations.md` |
| verif / numeric / check / calc / comput / recomput | `verification.json` |
| evidence / source / trace / map | `evidence.json` |
| report / summary / answer / documentation / readme / deliverable | `equations.md`（deliverable 映射到 `equations.json`） |
| change / log / run / status | `run_notes.json` |
| claim / metric | `verification.json` |
| result / case_id | `result.json` |

## result.json 字段

必需：`case_id`（原样保留）、每个 `output_contract` 字段（值为相对路径；`case_id` 字段值
保留原 case id）。

另含：`status`、`status_reason`、`generated_at`、`summary`、`output_contract`（字段→文件）、
`outputs`（同）、`files`、`source_formula_count`、`formula_ids`、`covered_formula_ids`、
`not_covered`、`symbols_count`、`derivations_count`、`numeric{count,counts,discrepancies}`、
`claims`、`missing_evidence`、`limitations`、`sources`、`validation{ok,errors,warnings}`、
`run_notes`。

## 状态语义

| status | 条件 |
|---|---|
| `ok` | 有公式表示；全部公式节点覆盖；LaTeX 结构/语义、符号分型/引文、推导、数值核验均通过校验 |
| `partial` | 有公式表示但覆盖/校验未全部完成，或声明 partial；无公式表示但核对了至少一条明确指标/条件 |
| `insufficient_evidence` | 无公式表示且没有可核实的明确指标/条件 |
| `failed` | 没有任何可读材料 |

`status` 由 `assemble_outputs.py` 依据事实判定；Agent 在 `equations.json` 里写 `ok` 时校验器会
核对覆盖与无公式材料规则。
