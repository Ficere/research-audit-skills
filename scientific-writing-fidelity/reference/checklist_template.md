# 保真核对表结构（每段 × 8 类）

`validate_rewrites.py` 自动生成 `checklist.generated.json` 的 `rows`，`assemble_outputs.py`
渲染成 `fidelity_checklist.md` 与 `result.json.result.checklist`。每行字段：

| 字段 | 说明 |
|---|---|
| `category` | 8 类之一（见下） |
| `verdict` | `preserved`（已保真）｜`needs_review`（需复核）｜`not_applicable`（本段不涉及） |
| `original_evidence` | 原句中的证据：数字/单位/引文/hedge/强词/状态/否定/范围/术语/锁定文本 |
| `rewrite_evidence` | 改稿中对应的证据 |
| `note` | 自动说明；或 Agent 在 `preserved_points`/`uncertainties` 中的语义说明 |

## 8 类核对类别

1. **事实与数据（数字/单位）**：原句每个数字在改稿中出现，且没有新数字。
2. **研究状态（计划/假设/示例/已完成）**：拟/将/假设/例如/正在/已完成 等标记不丢失、不新增。
3. **引文与归属**：作者-年份、编号引用、归属动词与落点不变（本段无引文 → `not_applicable`）。
4. **证据关系与论断强度**：hedge（可能/提示/相关/尚需…）、强表述（显著/证明/总是…）、
   因果措辞（导致/引起…）集合保持；相关不被写成因果，强度不被增强/削弱。
5. **否定、条件与范围**：不/未/无/仅/至少/范围内/in this sample 等保留。
6. **术语、单位与锁定文本**：缩写、单位、Greek/数学符号、锁定短语保留。
7. **编辑范围（仅该编号段）**：标签保留；不包含其他编号段内容；未编号段落不改。
8. **去 AI 味改写效果**：套话命中、重复 5-gram、名词化、字符数、长度的前后对比；
   保留原句时标 `not_applicable` 并写理由。

## Agent 需要补充的字段（逐段）

- `edit_goal`：该段编辑委托（来自 Word 的逐案要求/任务说明）；
- `ai_issues`：处理的 AI 特征（套话/拔高/机械结构/重复/名词化…）；
- `preserved_points`：该段必须保真的语义要点（数字、引文、状态、条件、强度等）；
- `confidence` / `uncertainties`：置信度与不确定项。

这些字段进入 `rewrites.json` 与 `result.json.result.targets[]`，与自动核对表互补：
自动核对管可机检的事实项，`preserved_points` 管无法机检的语义保真复核。
