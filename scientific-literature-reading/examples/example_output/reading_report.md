# 科研文献阅读报告：阅读 4 份合成材料（2 篇论文、1 个 CSV、1 个 PDF 附录），回答 6 个任务：QA、结构化抽取、不可回答识别、翻译、跨文核验与差值计算。

- **case_id**：`SELF-READ-01`　**状态**：`ok`　**生成**：2026-12-19T01:16:19Z
- **证据口径**：全部结论回链到输入材料的 `[bNNNN]` 文本块（文件 + 页码/段落/行号）；共 13 块、4 个文件；未引入材料外事实。

## 摘要

- 共 6 个阅读任务；回答状态：ok 5 / partial 0 / unanswerable 1 / not_attempted 0。
- 引文全部逐字校验（verbatim）与定位校验；数值均来自引文或已声明的推导；翻译保留数字与术语表。
- 校验门禁：ok=True，errors=0，warnings=0。

## 1. 任务理解与阅读计划

**任务摘要**：阅读 4 份合成材料（2 篇论文、1 个 CSV、1 个 PDF 附录），回答 6 个任务：QA、结构化抽取、不可回答识别、翻译、跨文核验与差值计算。

- **材料范围**：`['paper_a.txt', 'paper_b.txt', 'table_c.csv', 'appendix.pdf']`；全部材料均为虚构自检数据；未使用外部知识。

| 任务 | 类型 | 问题/任务 | 来源/依据 | 要求的证据形式 |
|---|---|---|---|---|
| Q1 | qa | Paper A 使用了什么冷害处理与田间设计？报告了怎样的根系微生物组多样性效应（均值±SD、n）？ | task.md#1 | verbatim quote + locator |
| Q2 | extraction | 从 Paper A 提取结构化字段：物种、冷害温度、持续时间、样点数、年份、每组样本量、Shannon 前后值、p 值。 | task.md#2 | structured fields + quotes |
| Q3 | qa | 所给材料是否报告了冷害处理的费用？ | task.md#3 | not-reported evidence or searched scope |
| Q4 | translation | 将 Paper A 的句子 "Seedlings were exposed to chilling stress at 10 °C for 7 d (n = 12 per group)." 翻译为中文。 | task.md#4 | source quote + glossary |
| Q5 | verification | Paper A 与 Paper B 对多样性变化方向的结论是否一致？给出双方证据。 | task.md#5 | both sides quoted |
| Q6 | calculation | 计算 Paper A 中 Shannon 指数处理前后之差（写出公式、输入与结果）。 | task.md#6 | formula + inputs from quotes |

- case.json 中声明的 6 个问题均已在计划中覆盖（见 `questions.json`）。

## 2. 材料与解析

| 文件 | 类型 | 解析路线 | 块数 | 定位样例 |
|---|---|---|---|---|
| appendix.pdf | pdf | builtin-stream | 1 | stream |
| paper_a.txt | txt | text | 7 | L1-1, L3-3, L5-5, L7-7, L9-9, L11-11, L13-13 |
| paper_b.txt | txt | text | 2 | L1-1, L3-3 |
| table_c.csv | csv | csv | 3 | header, row 1, row 2 |

## 3. 逐题回答（含证据与推导）

### Q1 · qa · Paper A 使用了什么冷害处理与田间设计？报告了怎样的根系微生物组多样性效应（均值±SD、n）？

- **状态**：`ok`；**置信度**：high
- **回答**：Paper A 在生长箱中用 10 °C、7 d 的冷害处理水稻幼苗，并在 2021、2022 年于两个样点开展田间试验；报告 Shannon 指数由 4.21 ± 0.18 降至 3.02 ± 0.21（每组 n = 12，p = 0.003）。

**证据**：

| 块 | 文件 | 定位 | 逐字引文 | 说明 |
|---|---|---|---|---|
| b0004 | paper_a.txt | L5-5 | exposed to chilling stress at 10 °C for 7 d in a growth chamber | 冷害处理条件 |
| b0004 | paper_a.txt | L5-5 | field trial at two sites was conducted in 2021 and 2022 | 田间设计 |
| b0007 | paper_a.txt | L11-11 | decreased from 4.21 ± 0.18 to 3.02 ± 0.21 (n = 12 per group, p = 0.003) | 多样性效应 |

- **注意事项/边界**：Shannon 指数为 alpha 多样性指标；未报告 beta 多样性。

### Q2 · extraction · 从 Paper A 提取结构化字段：物种、冷害温度、持续时间、样点数、年份、每组样本量、Shannon 前后值、p 值。

- **状态**：`ok`；**置信度**：high

```json
{
  "species": "Oryza sativa cv. Nipponbare",
  "chilling_temp_C": 10,
  "duration_days": 7,
  "sites": "two",
  "years": [
    2021,
    2022
  ],
  "n_per_group": 12,
  "shannon_before": 4.21,
  "shannon_after": 3.02,
  "p_value": 0.003
}
```

**证据**：

| 块 | 文件 | 定位 | 逐字引文 | 说明 |
|---|---|---|---|---|
| b0004 | paper_a.txt | L5-5 | exposed to chilling stress at 10 °C for 7 d in a growth chamber | 物种/温度/时长 |
| b0004 | paper_a.txt | L5-5 | field trial at two sites was conducted in 2021 and 2022 | 样点/年份 |
| b0007 | paper_a.txt | L11-11 | decreased from 4.21 ± 0.18 to 3.02 ± 0.21 (n = 12 per group, p = 0.003) | n/Shannon/p |

- **注意事项/边界**：sites 在原文中写作 two，未给出具体名称。

### Q3 · qa · 所给材料是否报告了冷害处理的费用？

- **状态**：`unanswerable`；**置信度**：high
- **材料是否报告**：未报告/无法判断 — Paper A 明确写 The cost of the cold treatment was not reported，PDF 附录也写明 No cost data were reported；其余材料不含费用信息。
- **检索/核查范围**：files=['paper_a.txt', 'paper_b.txt', 'table_c.csv', 'appendix.pdf']；queries=['cost', 'price', 'budget', 'fee', '费用']

**证据**：

| 块 | 文件 | 定位 | 逐字引文 | 说明 |
|---|---|---|---|---|
| b0008 | paper_a.txt | L13-13 | The cost of the cold treatment was not reported. | 原文明确未报告 |
| b0001 | appendix.pdf | stream | No cost data were reported for the cold treatment. | 附录同样未报告 |

- **限制**：未获取材料之外的补充信息或作者数据。

### Q4 · translation · 将 Paper A 的句子 "Seedlings were exposed to chilling stress at 10 °C for 7 d (n = 12 per group)." 翻译为中文。

- **状态**：`ok`；**置信度**：high
- **回答**：幼苗在 10 °C 下经历 7 天低温胁迫（每组 n = 12）。

**证据**：

| 块 | 文件 | 定位 | 逐字引文 | 说明 |
|---|---|---|---|---|
| b0005 | paper_a.txt | L7-7 | Seedlings were exposed to chilling stress at 10 °C for 7 d (n = 12 per group). | 待译原句 |

- **注意事项/边界**：n = 12 保留原写法；低温胁迫为 chilling stress 的术语表译名。

### Q5 · verification · Paper A 与 Paper B 对多样性变化方向的结论是否一致？给出双方证据。

- **状态**：`ok`；**置信度**：high
- **回答**：不一致。Paper A 报告 Shannon 指数显著下降（4.21 ± 0.18 降至 3.02 ± 0.21，p = 0.003，n = 12），Paper B 报告单点田间无显著变化（3.8 vs 3.7，p = 0.41，n = 10）。

**证据**：

| 块 | 文件 | 定位 | 逐字引文 | 说明 |
|---|---|---|---|---|
| b0007 | paper_a.txt | L11-11 | decreased from 4.21 ± 0.18 to 3.02 ± 0.21 (n = 12 per group, p = 0.003) | Paper A 结论 |
| b0010 | paper_b.txt | L3-3 | Shannon 3.8 vs 3.7, p = 0.41, n = 10 | Paper B 结论 |

- **注意事项/边界**：两者试验设计不同（多点多年 vs 单点单年），不能据此裁决真实效应。

### Q6 · calculation · 计算 Paper A 中 Shannon 指数处理前后之差（写出公式、输入与结果）。

- **状态**：`ok`；**置信度**：high
- **回答**：差值为 1.19（4.21 − 3.02）。

**证据**：

| 块 | 文件 | 定位 | 逐字引文 | 说明 |
|---|---|---|---|---|
| b0007 | paper_a.txt | L11-11 | decreased from 4.21 ± 0.18 to 3.02 ± 0.21 (n = 12 per group, p = 0.003) | 前后值来源 |

- **推导/计算**：`{"formula": "shannon_before - shannon_after = 4.21 - 3.02 = 1.19", "inputs": ["shannon_before = 4.21", "shannon_after = 3.02"], "result": "1.19"}`

- **注意事项/边界**：仅按报告均值相减，未考虑 SD。

## 4. 翻译与术语

| 源术语 | 译名 | 说明 |
|---|---|---|
| chilling stress | 低温胁迫 |  |
| alpha diversity | α多样性 |  |

翻译段落（数字、单位、术语与原句一致；逐字引文见第 3 节）：

- **Q4**：幼苗在 10 °C 下经历 7 天低温胁迫（每组 n = 12）。


## 5. 证据索引（块 → 引用位置）

| 块 | 文件 | 定位 | 用于任务 | 文本摘录 |
|---|---|---|---|---|
| b0001 | appendix.pdf | stream | Q3 | Supplementary Note: this appendix reports metadata only. No cost data were reported for the cold treatment. No |
| b0004 | paper_a.txt | L5-5 | Q1、Q2 | Rice (Oryza sativa cv. Nipponbare) seedlings were exposed to chilling stress at 10 °C for 7 d in a growth cham |
| b0005 | paper_a.txt | L7-7 | Q4 | Seedlings were exposed to chilling stress at 10 °C for 7 d (n = 12 per group). |
| b0007 | paper_a.txt | L11-11 | Q1、Q2、Q5、Q6 | Alpha diversity (Shannon index) decreased from 4.21 ± 0.18 to 3.02 ± 0.21 (n = 12 per group, p = 0.003). |
| b0008 | paper_a.txt | L13-13 | Q3 | The cost of the cold treatment was not reported. |
| b0010 | paper_b.txt | L3-3 | Q5 | In a single-site field trial in 2022, root microbiome alpha diversity showed no significant change under chill |

- 共引用 6 个文本块；未引用块 7 个（材料未被问及或未使用）。

## 6. 无法回答、材料缺失与不确定性

- **Q3（材料未报告/无法判断）**：Paper A 明确写 The cost of the cold treatment was not reported，PDF 附录也写明 No cost data were reported；其余材料不含费用信息。；已核查 {"files": ["paper_a.txt", "paper_b.txt", "table_c.csv", "appendix.pdf"], "queries": ["cost", "price", "budget", "fee", "费用"]}

**uncertainties**：
- Paper A 与 Paper B 的试验设计不同，无法判断差异来源。

## 7. 运行状态、限制与校验

- run_notes：`{"partial": false}`

## 8. 方法与复现

1. `discover_input.py`：解析 case_id、任务问题、`output_contract`；`extract_docs.py`：PDF/DOCX/TXT/CSV/JSON → `[bNNNN]` 块（文件+定位）。
2. `find_evidence.py`：按关键词/正则/页码检索文本块，返回 `[bNNNN]+文件+定位` 与上下文；引文必须从块中逐字复制。
3. `reading_plan.json`：任务清单（类型/来源/所需证据）+ 术语表；`answers.json`：每题答案 + 证据 + 推导 + 状态 + 边界。
4. `verify_answers.py`：逐字引文、定位/页码、块存在性、数值可追溯、翻译数字不变、术语表、不可回答的范围声明、计划覆盖。
5. `assemble_outputs.py`：渲染报告与机器可读产物。

> 规则：材料没有写的内容不补猜；不可回答 ≠ 失败，而是标注「未报告/无法判断」并说明已核查范围。

