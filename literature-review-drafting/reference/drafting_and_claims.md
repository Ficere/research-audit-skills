# 草稿、冲突与空白（drafting_and_claims）

## 1. 草稿如何渲染（无需另写自由文本）

`assemble_outputs.py` 按以下结构生成 `draft.md`：

1. 标题（`draft_metadata.title`）；范围声明（`scope_statement`）与说明（有限快照/引用键用途）。
2. “引言与范围”：纳入工作数、主题列表、只陈述证据能支撑的结论。
3. 按 `sections.order` 输出每个章节标题；章节内按 `paragraphs` 顺序，每个段落的 claim 依次相连：
   `claim 文本 [record_id][record_id2]`；若 `strength ∈ weak/insufficient` 标注“证据强度：…”；
   若 `stance ∈ mixed/contradicts` 标注“立场：…”；若该 claim 关联 conflict，标注“冲突：X…”；
   若有反证，追加“（反证：[record_id]）”。这样每个句子都带引用与强度/冲突标记。
4. “争议与不一致（Conflicts）”：每个冲突并列各侧（`[record_id]` + position + 逐字 quote + locator）、
   状态（未解决/已解释）、说明、所需数据。
5. “研究空白（Gaps）”：每条 gap 对应主题名、kind、gap、what_would_fill。
6. “局限（Limitations）”：`limitations` + `draft_metadata.limitations`。
7. 附录“论断—证据对照”表：claim/paragraph/strength/type/stance/citations/evidence_ids。

因此**不要**在别的文件另写一份会与草稿冲突的文本；要改草稿内容就改 `analysis.json` 的
`claims`/`sections`/`paragraphs` 等并重跑。`report.md` 会内嵌同一份草稿并附流程（标准、筛选表、
主题表、证据表、段落映射）。

## 2. 论断写法

- **完整句、单一主张**：每条 claim 是一句可直接进正文的陈述（带必要限定语：人群/对照/时长）。
  不要把两个不同结论塞进一句；也不要把多个句子塞进一条 claim（可拆成多条同段落 claim）。
- **具体到证据**：写清人群（adults with obesity / type 2 diabetes）、对照（usual care /
  daily caloric restriction）、时长（12 weeks / 12 months）、结局（body weight / HbA1c /
  hepatic insulin sensitivity）。
- **措辞—强度一致**：
  - strong：可写“在…中一致显示/降低…”（避免超出证据的绝对化，如“治愈/对所有成人有效”）；
  - moderate：写“…可改善/与…相关”（给限定人群/条件）；
  - weak：写“可能/提示/初步显示/尚不一致”（may/suggest/preliminary）；
  - insufficient/unknown：写“尚无证据/无法确定/未见报告”（unknown）。
  - 证据强度为 weak/insufficient 时禁用 proves/demonstrates/confirms/establishes/causes/
    证明/证实/确证/毫无疑问；confidence interval 跨过 0 时不能说“显著降低”，要写“差异点估计为…
    但置信区间跨过 0”。
- **type 区分**：`fact`=材料直接读出（如“12 个月试验未发现显著差异”）；`inference`=跨研究综合
  或解释（如“效应取决于对照与时长”）；`unknown`=材料无法回答（如“对心血管事件的影响未知”）。
- **stance**：支持/反对/混合/中性；`mixed` 用于本身包含分歧的论断。
- **证据引用**：evidence 里的 quote 必须逐字且支撑该论断；不要引用只支持相邻结论的句子。
  多篇支持就列多条；`contradicting_evidence` 列相反方向/不同结论的证据。

## 3. 冲突（conflicts）

`{conflict_id, claim_id, description, sides:[{record_id, position, quote}], unresolved,
explanation, data_needed}`

- 何时建：纳入研究效应方向相反/显著性不同（CI 跨 0 vs 不跨）、同一结局不同对照/时长结论不同、
  方法互斥、机制与临床结果不一致等；只要 claim 有 `contradicting_evidence` 就必须建 conflict
  并填 `claim_id`。
- `sides` ≥2，各侧是纳入记录 + 简短立场 + 逐字引文（可给 `locator`）。
- `unresolved=true` 时必须写 `explanation`（可能原因，仅限材料支持或明确标为推断）或
  `data_needed`（需要什么研究/数据）；`unresolved=false` 必须写 `explanation` 说明为何可解释/
  裁定，并仍保留两侧引文。
- **不抹平**：草稿会把两侧并列；不要写成“总体有效”忽略 null 结果；也不要在没有新数据时
  自行“解决”冲突。

## 4. 研究空白（gaps）

`{gap_id, theme_id, gap, kind, what_would_fill, evidence_ids}`

- `gap`（≥10 字）具体：缺什么人群/时长/对照/结局/报告（如“≥12 个月头对头试验结果不一致，缺少
  心血管硬终点”），不能写“需要更多研究”。
- `kind`：`no_studies`（完全无研究）/`indirect_only`（仅间接证据）/`method_limited`（方法/报告
  不足）/`population_missing`（人群缺失）/`inconsistent`（结论不一致且无法解释）/
  `measurement_gap`（测量/结局缺失）/`other`。
- `what_would_fill`（≥6 字）：具体可执行的研究/数据/报告（设计、时长、对照、结局）。
- `theme_id` 必须是定义过的主题；`evidence_ids` 指向相关 record/evidence id。
- 至少 1 条（有纳入工作时）；空白来自证据表/冲突/局限的真实缺口，不是通用“未来展望”。

## 5. 草稿范围与诚实

- `draft_metadata.scope_statement` 写清：只基于给定文献集（多少条/多少篇独立工作）、覆盖哪些
  人群/结局、未在线检索、不声称全局完备；`audience` 写读者。
- `limitations` 与 `draft_metadata.limitations` 写具体局限（快照有限、合并的预印本、CI 跨 0、
  机制研究样本小、无法判定因果等），会在草稿“局限”节出现。
- 不编造文献/数据/效应量；不写平台分数或未发生的对照；不把 maybe 记录写进正文证据。
- 草稿由结构化论断渲染，文采有限；优先保证引用可回链、强度与措辞一致、冲突与空白诚实。
