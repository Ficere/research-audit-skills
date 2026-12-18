# 编辑批注政策（source-grounded editorial annotation）

## 目标

在**不改动原文任何文字**的前提下，针对工作单指定的目标段落，增加一条有原文依据的
编辑批注，帮助作者/评审看到：这句话在什么条件下成立、有什么限制、与上下文/对照/
其他章节如何对应、哪些点需要人工确认。

## 一条好批注的组成

1. **对象**：明确指认原句/原数字/原条件（例如 “the 41.2 MPa value in this paragraph”）。
2. **依据**：引用 1–3 段**精确原文**（`evidence` 里逐字复制），优先来自目标块，其次
   来自相关块（同章节、方法/限制段、同一术语/数字）。
3. **科学内容**（至少一个）：
   - 实验条件（温度、层高、湿度、时间、样本量、盲法、仪器/速度）；
   - 限制（单批次、未做重复、未测长期性能、手动操作无不确定度、单一几何）；
   - 可追溯澄清（与同段对照值的关系、图表编号指向、术语在全文的用法）；
   - 源内冲突/未报告项（明确指出，不替作者选边）。
4. **边界/不确定性**：明确说哪些结论不能推出、哪些信息没报告、需要谁确认什么。
5. **身份标记**：批注是编辑意见，不是原文/新实验；正文不模仿作者口吻伪造结果。

## 推荐句式（英文稿示例）

- 条件/范围：`This value is reported for a single teaching batch at a fixed nozzle
  temperature (210 °C) and layer height (0.2 mm); it does not establish a general
  process–property relationship.`
- 与对照绑定：`The 41.2 MPa value should be read together with the 33.8 MPa control
  value in the same paragraph; ...`
- 限制：`The stated sample size (n = 6 per group) was chosen for a teaching
  demonstration rather than for statistical power, and the study explicitly did not
  evaluate long-term creep or moisture uptake.`
- 源内冲突：`The manuscript uses both "modelling" and "modeling" ...; this is a
  terminology inconsistency for the author to confirm, not silently normalised here.`

中文稿同理，用「本段报告……；该结果仅适用于……；原文未报告……」句式。

## 禁止

- 编造引文、页码、文献、实验条件、数字或「文献表明」类外部事实；
- 把「未报告」写成「满足/为零/不显著」；
- 静默改写原句、术语、单位、图表编号或引用；
- 空泛建议（「建议进一步研究」「语言需润色」）而没有具体对象和依据；
- 在非目标块写批注、同一目标重复批注、批注长度 < 30 字符或含 TODO/TBD；
- 把批注写成新的实验结果或冒充原作者原文。

## 引文验证

`propose` 对每条引文做 Unicode NFC + 空白规范化后的**子串**检查（大小写敏感）。
失败返回 `E_EVIDENCE_QUOTE_NOT_FOUND` 且不落盘。上下标、希腊字母、`°C`、连字符、
引号需与块原文一致。需要跨句引用时，复制连续原文，不要用 `...` 拼接多个片段；
多个片段就写多条 `evidence`。

## 一条目标一条 open/accepted 批注

评分工作单要求「每个 target 一条实质性批注」。`propose` 拒绝在已有 proposed/accepted
批注的目标上再提（`E_TARGET_BUSY`）。若第一版被拒，保留 rejected 记录，再在目标上
propose 新批注（新 `CHG-id`）并裁决，体现真实审稿过程。
