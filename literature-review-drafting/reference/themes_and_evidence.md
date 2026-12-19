# 主题归纳与证据表（themes_and_evidence）

## 1. 主题从这批文献长出来

写主题前先逐篇读 evidence 字段（design/population/intervention/comparator/outcomes/key_finding/
limitations）与结论分歧，再按“方法/对象/结论”的**实际分布**归纳，而不是套 `Background /
Methods / Challenges / Future` 通用框架。

每个主题：`{theme_id, name, definition, inclusion_rule, boundary_note, member_records,
subthemes, overlaps_with}`。

- `name`：领域具体的主题名（如 “Glycaemic control in adults with type 2 diabetes”），
  **不是**通用词（门禁拒绝 Background/Introduction/Methods/Results/Discussion/Challenges/
  Future directions/背景/引言/方法/结果/讨论/挑战/展望 等）。
- `definition`（≥10 字）：这个主题覆盖什么（对象/设计/结局/争议）。
- `inclusion_rule`（≥8 字）：什么研究/论断属于这个主题（可复核的判定）。
- `boundary_note`（≥6 字）：**不包含**什么、与相邻主题怎么分。
- `member_records`：该主题覆盖的纳入记录（可用 duplicate 记录，但每篇纳入**工作**的代表记录
  必须至少在一个主题里；`coverage.uncovered` 必须为空）。
- `subthemes`：可选，列子主题名（同样要具体）。
- `overlaps_with`：如果有研究属于多个主题，至少在其中一侧列入另一主题 id；门禁会检查共享成员
  是否已声明重叠。也可选择让每篇工作只落在一个主主题，减少重叠。
- 主题数量：纳入工作 ≥2 时至少 2 个主题（不能一个“大杂烩”）；无纳入时可为空。
- 不要为了凑数硬拆：一个主题至少要有定义清楚、可判定的边界；一个主题只有 1 篇也可以，但要在
  definition/boundary 说明它为何独立（如唯一机制研究）。

## 2. 证据表

每个代表纳入工作 ≥1 行（多个发现可多行）：

| 字段 | 要求 |
|---|---|
| `record_id` | 代表纳入记录（合并组 canonical）；模板里非纳入/重复记录的行留空或删除 |
| `theme_id` | 该记录所属主题，且 `member_records` 包含它 |
| `design` | 设计（RCT/队列/机制喂养研究…）、样本量、时长 |
| `population` | 人群/对象（如 adults with obesity, n=120） |
| `intervention` | 干预/暴露与时程（如 8-hour time-restricted eating, 12 weeks） |
| `comparator` | 对照（usual care/daily caloric restriction/matched isocaloric window；无对照写 "not applicable"） |
| `outcomes` | 测量指标与时间点（如 body weight change at 12 weeks） |
| `key_finding` | 关键结果，含效应量/CI（若报告），方向/数值不能与原文相反 |
| `limitations` | 研究局限（样本、随访、对照、报告缺口） |
| `evidence_strength` | `strong`/`moderate`/`weak`：strong=大样本低偏倚且估计精确；moderate=设计匹配但有限制/单中心/CI 较宽；weak=小样本/CI 跨 0/报告不足/仅间接 |
| `quote` | 支持 key_finding 的逐字原文句 |
| `locator` | 可选；`文件#bNNNN` 或 title/abstract |

缺数据写 "not reported"（如 population 未报告），不要留空、不要编。一个研究发现多个结局可拆多行，
每行独立引文。行 `evidence_id` 可省略（脚本自动 E1..）。

## 3. 论断—证据回链

初稿正文由 `claims` 渲染。每条 claim 写成**完整、可独立阅读的综述句子**，并绑定：

- `theme_id`、`paragraph_id`（与段落一致）；
- `type`：`fact`（材料可直接读出）/`inference`（由证据综合推断）/`unknown`（证据不足）；
- `strength`：`strong/moderate/weak/insufficient`；
- `stance`：`supports/contradicts/mixed/neutral`；
- `evidence`：≥1 条 `{record_id, quote, locator}`（纳入记录 + 逐字引文）；unknown+insufficient 可空；
- `contradicting_evidence`：与论断不一致的纳入证据（逐字+定位），非空必须建 conflict。

**强度定义**：
- strong：多项一致、高质量直接证据（多个独立研究/大样本/低偏倚/CI 明确）；
- moderate：≥1 项设计匹配的研究直接支持，但有限制/单一研究/间接性；
- weak：初步/单一/小样本/CI 跨无效应/质量偏低/结论不一致；
- insufficient：证据不足以判断（常与 type=unknown 配对）。

**证据强度与措辞一律由门禁校验**：weak/insufficient 禁用 proves/demonstrates/confirms/
establishes/causes/证明/证实 等强词；inference 用可能/may/suggest/提示；`moderate` 用强词会给
warning；论断不要超出证据范围（如单中心 12 周 RCT 不能写成“已被证明长期有效”）。

## 4. 段落映射

- `sections`：`{section_id, heading, theme_id, order}`；每节 ≥1 段；heading 是领域标题。
- `paragraphs`：`{paragraph_id, section_id, theme_id, topic, claim_ids}`；topic 是段落焦点；
  claim_ids 非空；每条 claim **恰好**列在一个段落里；claim.theme_id 必须等于段落 theme。
- 段落内 claim 按 `claim_ids` 顺序连接成段（同一段可放多个句子；建议 2–4 句一段）。
- `paragraph_map.json` 记录每段→claim→citation/evidence_ids/引文；`draft.md` 由它渲染，所以
  映射正确就保证草稿中每句都能回链。
