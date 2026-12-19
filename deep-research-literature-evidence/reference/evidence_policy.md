# 证据政策：逐字、定位、强度、冲突、空白、建议

## 1. 逐字引文与定位

- `quote` 必须是来源文本中**连续的一段**；允许空白归一化（连续空白折叠、弯引号转直引号、
  破折号/连字符统一）与大小写/标点宽松归一化（记为 `quote_match=loose`），但不得改词、增删
  词语、拼接两个不连续句子。跨块引文会被 D05 拒绝。
- `locator`：`{"type":"block","value":"b0003"}`（HTML/文本/Office 分块）或
  `{"type":"page","value":2}`（PDF 页）。用 `grep_sources.py` 打印的定位最稳。
- 引文应能支撑该 evidence 的 `paraphrase` 与 `direction`；不要用一句无关的话充数。
- `paraphrase` 用自己的话，保留范围/条件/数字，不把相关性写成因果。

## 2. 证据类型与强度

| 字段 | 取值 | 说明 |
|---|---|---|
| `evidence_type` | empirical / review / theoretical / protocol / other | 原始研究、系统综述、理论、实验方案、其他 |
| `strength` | high / medium / low | high：大样本/随机/直接测量；medium：中等样本/观察性/间接；low：个案/会议摘要/未核对 |
| `applies_to` | 文本 | 适用人群/学科/剂量/时长/干预版本 |
| `limits` | 文本 | 自选择、样本量、随访长度、仅短期结果、无法核对等 |

强度不是评分，而是你把「这条证据能撑多大结论」写清楚；结论的 `status` 要与它一致
（单一低强度证据不写 supported）。

## 3. 结论与回链

- 每个 claim 的 `text` 应可独立成句；`status`：`supported`（≥1 条直接支持且无同级反证）、
  `partially_supported`（支持但有关键限制/仅部分范围）、`contested`（有相反证据）、
  `unsupported`（证据不足，通常只在 synthesis 里出现）。
- `claim_type`：`fact`（来源直接陈述/报告的数字）、`inference`（跨来源推断）、
  `uncertain`（无法确定）。综合与建议中推断必须保持推断语气。
- `key_numbers`：把你写进 claim 的关键数字列出来；每个数字必须出现在其关联引文中（防止
  把数字编进结论）。
- 一条 claim 可跨多条证据/多个来源；但 evidence 的 `claim_id` 必须回指它。

## 4. 冲突证据

- 何时写 conflict：同一子问题下有方向相反的结果（如一项报告收益、另一项无显著差异），
  或结论只能在特定范围/剂量下成立。
- 必须列**双方**：`positions` 两条（supports/contradicts）各指向 claim 并写 summary；
  `evidence_ids` 至少两条且都真实存在。
- 处理方式：
  - `reconciled_by_scope`：差异来自范围（时长/剂量/人群/设计）；在 `resolution_text` 说明
    如何划界，并在 synthesis/claim 中保留两侧的适用范围。
  - `supports_majority` / `contradicts_majority`：证据数量/质量明显偏向一方；说明权重依据。
  - `unresolved_bounded`：确实无法判定；必须写 `bounds`（能说什么、不能说什么、需要什么
    证据才能解决）。禁止只写「仍存争议/需进一步研究」。
- 不得忽略反方证据或把它从证据表删掉；也不得用「尚存争议」代替分析。

## 5. 研究空白

- `evidence_gap`：纳入证据不足以回答（如仅 6/23 研究随访超过 30 天）；basis 引用相关
  证据/记录编号与事实。
- `search_gap`：检索范围/查询未覆盖（如只检索了 4 个教育/心理来源，没有工程/数学）；
  basis 说明查询范围与缺口。
- 禁止套话：`statement` 出现「需要更多研究/more research is needed」而 `basis` 没有具体
  编号/事实时判错。gap 必须挂到子问题；`no_evidence` 的 synthesis 必须挂 gap。

## 6. 有界建议（proposal）

- `actions` 是可执行的具体动作（谁/在哪里/做多久/测什么），不是「加强研究」。
- 逐条回应 `case.json.constraints`：`respected=true` 且 `how` 说明如何满足；如果某约束
  无法满足，就不应提出该建议（修改 actions 直到满足）。
- `evidence_claim_ids` 只引用已验证 claims；`not_claimed` 明确不声称什么（未测窗口/人群/
  学科/因果）；`uncertainty` 写主要不确定性；`bounded=true`。
- 不把建议写成已完成实验或已获得效果；不越过证据范围（如只有 7 天证据却声称长期有效）。

## 7. 诚实与局限

- `limitations` 写范围/来源/方法局限；`sources_not_used` 写未用来源及原因（如仅元数据、
  无全文、重复报告）。
- 无法核对的内容标 `uncertain`/低强度/limitation；不得编造缺失页码、样本量或结论。
