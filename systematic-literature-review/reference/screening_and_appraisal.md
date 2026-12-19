# 筛选与质量评价（screening_and_appraisal）

## 1. 两轮筛选

每条记录一条 `screening`：

| 字段 | 说明 |
|---|---|
| `ta_decision` | 题录阶段：`include`（进入全文/可评估）、`maybe`（信息不足/边界，进入全文或待定）、`exclude`（题录即可排除） |
| `ta_reason` | 具体理由（依据哪条条款 + 摘要中的什么事实） |
| `ta_reason_codes` | 条款 id（I*/E*）或词表 code；exclude 必填至少 1 个 |
| `ta_quote` | 驱动题录判断的摘要逐字句；记录有摘要时必填；无摘要留空 + `no_abstract` |
| `ta_locator` | 可选；`文件#bNNNN` 或 title/abstract |
| `ft_decision` | 全文阶段：题录 include 必填 include/maybe/exclude；题录 exclude 必须为空 `""`；题录 maybe 可空或给决定 |
| `ft_reason` / `ft_reason_codes` | 全文决定理由；ft exclude 必须给原因码 |
| `ft_quote` | 全文 include 必须给逐字证据句（来自摘要/供给全文/链接来源块） |
| `ft_locator` | 可选；`文件#bNNNN` |
| `notes` | 后续动作（补全文、等作者回复等） |

**最终决定** = `ft_decision` 非空则取它，否则 `ta_decision`（脚本计算，不手写）。

**边界规则**：
- 题录阶段只要摘要明确违反硬排除（动物/非目标人群/综述/无对照等）→ exclude + 原因码；
- 摘要看起来可能符合但缺设计/结局细节 → include 进全文（若可得全文）或 maybe；
- **没有全文/无法获取**：不得假装读完全文。可 `ft_decision=maybe` + `no_fulltext`（留人工），
  或证据明确不足时 `ft_decision=exclude` + `no_fulltext`；纳入必须基于可读全文/来源，否则降为 maybe。
- **无摘要**：`ta_decision=maybe` + `no_abstract`；若标题已明显越界（动物/其他疾病/评论）可
  exclude + `no_abstract`/`out_of_scope` 并在理由说明；不要凭标题编造摘要内容。
- 重复/预印本：内容按实际判断；原因码 `duplicate`；合并组的代表记录做质量评价/证据行。
- 输入标注冲突（opinions/reviewer 不一致）：不把其中一方当标准答案；在 `notes`/理由中写明冲突并
  倾向 `maybe` 或经全文证实后按条款决定；相关冲突写入 limitations/uncertainty（如输入标为 fixture，
  保留 flags）。

## 2. 默认质量评价量表（适配通用清单）

维度 id/名称/问题见 `make_analysis.py` 的默认 D1–D6；输入若提供 quality/appraisal/risk-of-bias
工具（在 `work/criteria.json` 或 task.md 中出现），**以输入为准**：把其维度/问题/阈值填进
`analysis.appraisal_scale`，并在 `name`/`note` 写明来源。

每维度 `{judgement, rationale, quote, locator}`：
- `judgement ∈ yes / partial / no / unclear`；
- `rationale` 写具体依据（报告了什么/没报告什么），不能只写“质量较高/较低”；
- `quote` 逐字引文：`yes`/`partial` 必须有；`no`/`unclear` 可留空但 rationale 必须说明缺什么；
- `locator` 给 `文件#bNNNN` 或 title/abstract（尽量定位到段落）。
- `overall_note` 可选；总体 `total_score/score_ratio/level` 由脚本按权重计算：
  `yes=2, partial=1, no=0, unclear=0`；`ratio = Σ(w·v)/(2Σw)`；`high≥0.75, moderate≥0.5, else low`。

常见维度判断的要点：
- 设计（D2）：RCT/对照/队列/定性等方法是否与问题匹配；case series/单臂/无对照 → no/partial；
- 抽样/来源（D3）：样本量、招募、中心数、选择偏倚；
- 测量/结局（D4）：暴露/干预与结局定义、效度、是否报告效应量与置信区间；
- 分析/偏倚（D5）：随机化、分配隐藏、盲法、混杂、缺失数据、选择性报告；
- 局限/可复现（D6）：局限陈述、方案注册、数据/材料可得性。
- `unclear` 不等于 no：只是输入没报告；要在结论/证据使用时体现不确定性。

**等级如何使用**：等级带入 `evidence_matrix` 每行（`appraisal_level`）与 claims 的
`appraisal_levels`；主要由 low 研究支撑的论断 strength 不应是 strong；报告里说明质量分布与
它对结论的影响。低质量但唯一的研究可以作为 weak/insufficient 证据出现，并在 conflicts/gaps 说明。

## 3. 证据矩阵

每个代表纳入研究 ≥1 行（可按不同结局/随访多行）：

| 字段 | 要求 |
|---|---|
| `record_id` | 代表记录（合并组的 canonical）；必须最终 include |
| `design` | 研究设计（如 single-centre randomised sham-controlled trial, n=540） |
| `population` | 人群/对象、样本量、关键纳入条件 |
| `intervention` | 干预/暴露及剂量/时程（如报告） |
| `comparator` | 对照（sham/standard care/无对照写 "not applicable"） |
| `outcomes` | 测量指标与时间窗 |
| `key_finding` | 关键结果（含效应量/CI 若报告；方向不能反） |
| `limitations` | 研究局限（作者自述 + 你从评价维度看到的） |
| `quote` | 支持 key_finding 的逐字原文句 |
| `locator` | 可选；`文件#bNNNN` 或 title/abstract |

字段缺数据写 "not reported"；不要把多篇研究的结果混进一行。复杂研究可加多行，每行独立引文。

## 4. 异常与留痕

- 缺元数据：记入 `missing_metadata`（自动进 uncertainty）；不因缺年份/作者就虚构。
- 输入 opinions 冲突：保留在原记录 `flags`；筛选理由写明未擅自裁定；不在 appraisal 里替某一方背书。
- 所有判断写入 `work/analysis.json`（唯一可复核台账）；`build_slr.py` 只做校验/计算，不改写判断。
