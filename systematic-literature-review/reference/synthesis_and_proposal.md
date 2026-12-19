# 综合、冲突、空白与有界建议（synthesis_and_proposal）

## 1. 论断（claims）

每条 `{claim_id, subquestion, type, strength, stance, claim, evidence[], contradicting_evidence[]}`：

- `claim`：可判断真伪的完整陈述句；一条论断只讲一件事；结论只能覆盖纳入证据能支撑的范围。
- `subquestion`：必须是 `question_breakdown.subquestions` 的 id（Q1…）。
- `type`：
  - `fact`：输入材料中可直接读出的结果/事实（如“两试验均报告 90 天 mRS”）；
  - `inference`：由证据综合/外推得到的判断（用可能/提示/suggests/may 等措辞）；
  - `unknown`：证据不足/未报告（配合 `strength=insufficient`，可以没有 evidence 但必须对应 gap）。
- `strength`：`strong / moderate / weak / insufficient`，定义：
  - strong：多项一致的高质量直接证据（多个独立研究/大样本/低偏倚）支持；
  - moderate：至少 1 项设计匹配的研究直接支持，但证据有限/有间接性；
  - weak：初步、单一、间接、质量偏低或结论方向不一致；
  - insufficient：证据不足以判断。
- `stance`：`supports / contradicts / mixed / neutral`（相对于该论断）。
- `evidence`：至少 1 条 `{record_id, quote, locator}`（unknown+insufficient 除外）；`record_id`
  必须是最终纳入记录；`quote` 必须逐字（证据句支撑的是论断本身，不是相邻结论）。
- `contradicting_evidence`：与论断相反/不一致的纳入证据，同样逐字+定位；非空时必须写一条
  `conflicts`（`claim_id` 指向该论断）。
- **措辞—强度一致**：weak/insufficient 不得用 proves/demonstrates/confirms/establishes/causes/
  证明/证实/确证/毫无疑问；moderate 尽量用 suggests/indicates/可能/提示；推断避免因果断言。
  脚本会对强词与弱强度直接报错、对 moderate+强词给 warning。
- 质量等级已带入每个论断的 `appraisal_levels`；若主要证据为 low，应降 strength 或标 mixed。

## 2. 冲突（conflicts）

`{conflict_id, claim_id, description, sides:[{record_id, position, quote}], unresolved,
explanation, data_needed}`：

- `sides` ≥2，每侧是纳入研究 + 其立场 + 逐字引文；并列呈现，不取平均、不抹平、不选边。
- `unresolved=true` 时必须写 `explanation`（可能原因，仅限材料支持/明确标为推断）或 `data_needed`。
- `unresolved=false` 必须写 `explanation` 说明为何分歧已可解释/裁定（例如同一队列不同随访），
  仍保留两侧证据。
- 冲突常见来源：效应方向相反、显著性不同、人群/剂量/对照/随访不同、方法互斥、相同数据不同
  分析。`synthesis.md` 会把两侧与所需数据并列输出。

## 3. 研究空白（gaps）

`{gap_id, subquestion, gap, kind, what_would_fill, evidence_ids}`：

- `gap` 要具体：缺哪类证据/人群/结局/方法/数据；不能写“需要更多研究”这类套话。
- `kind`：`no_studies`（完全没有研究）、`indirect_only`（只有间接证据）、`method_limited`
  （方法/报告不足）、`population_missing`（人群缺失）、`inconsistent`（结论不一致且无法解释）、
  `measurement_gap`（测量/结局缺失）、`other`。
- `what_would_fill`：要什么研究/数据/报告才能填补（可执行、可验证）。
- `evidence_ids`：相关的 record_id 或 evidence_id；至少 1 条 gap（有纳入研究时）。
- 空白来自证据矩阵与冲突的实际缺口，不是通用“未来展望”。

## 4. 有界建议 / 约束场景（bounded_proposal）

当输入提供 constraints/scenario/proposal_request 时：

```json
{
  "requested": true,
  "summary": "限定在纳入证据与给定约束内的建议（不做超出证据的推论）",
  "constraints_addressed": [
    {"constraint_id": "C1", "status": "satisfied|partial|not_feasible|unknown", "rationale": "具体如何满足/为何受限"}
  ],
  "assumptions": ["..."],
  "alternatives": ["..."],
  "impossible_or_unknown": ["..."]
}
```

- 每个输入 `constraint_id` 必须逐一出现（脚本会检查）；`status` 必须如实：例如“48 小时/无第二评审”
  下要求双人独立筛选 → partial/not_feasible，并说明替代（单人+冲突队列+人工复核）。
- `summary` 要回答输入的问题（例如“是否值得做 meta 分析”），并给条件：何时才可做、需要什么
  数据/证据、在约束内替代方案是什么。
- `assumptions` 列明建议依赖的前提；`alternatives` 列备选路径；`impossible_or_unknown` 列约束下
  无法达成/输入无法确定的事项；不能把 unknown 写成 satisfied。
- 不得编造效应量/合并结果；如果要提 meta 分析，写清可行性条件与数据需求。
- 输入没给约束/场景时：`requested=false`，可留空；`bounded_proposal.json` 仍输出（requested=false）。

## 5. 综述文本

`synthesis.md` 与 `report.md` 由脚本根据结构化判断生成（保证每条论断都带引文与定位），无需另写
自由文本。报告必须覆盖：题录/全文两轮筛选记录与排除理由、PRISMA 计数、质量评价量表与逐研究
等级、证据矩阵、按子问题的论断（含强度/类型/立场/引文）、冲突并列、空白、约束建议、不确定性与
限制、复核方式；明确写出“有限快照、未在线检索、无人工双筛、无全局召回声明”。

## 6. 诚实与边界

- 不声称做过输入之外的事（数据库查询、双人筛选、效应量合并、外部验证）。
- 输入材料不足时用 `unknown`/`insufficient`/gaps 表达，不用空泛结论填空。
- 不在报告或 result 中写平台评分、对照分数或未发生的实验。
- 引用数据/数字与原文一致（方向、CI、单位），不四舍五入到改变含义。
