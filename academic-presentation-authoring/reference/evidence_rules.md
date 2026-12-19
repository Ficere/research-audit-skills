# 页级证据、逐字引文与不确定性规则

## 1. 每页内容都要能回到材料

- 每个 `role` ∈ {content, agenda, limitations, section} 的页面至少 1 条 `evidence`：
  `source_id`（材料编号）、`locator`（`{"type":"block","value":"b0003"}` 或
  `{"type":"page","value":2}`）、`quote`（连续逐字原文）、`supports`（支撑本页哪句话/哪个数字）。
- 证据应页级对应：这页用哪段材料支撑，就引哪段；不要一页堆无关引文或同一句反复凑数。
- 标题/结尾页可无证据，但结论页若给出事实性主张也建议引用。

## 2. 逐字引文与定位

- `quote` 必须在 locator 指向的块/页文本中**连续**出现；允许空白归一化（合并连续空白、
  弯引号/破折号统一），其次大小写/标点宽松匹配（`quote_match=loose`）；不得改词、增删、拼接
  两个不连续句子（跨块拼接会被判错）。
- 定位用 `grep_sources.py` 打印的 `block_id`/`page`；PDF 用页码，其他用块号。
- `supports` 写清这条引文支撑页面上的哪个要点或数字（不是重复引文）。
- `key_numbers`：本页展示的关键数字（如 "18", "30", "214"）必须出现在该页至少一条引文中；
  材料没有的数字不得出现在页面上。

## 3. 不确定性与限制（必须显式）

- 每个内容类页面 `uncertainty` 非空：写本页的适用边界/设计局限（如「单一课程、非随机」）
  ——不要写「无」。
- 顶层 `limitations[]` 至少 1 条（通常 2–4 条）：证据范围、随访时长、设计、外推性、未测量结果。
- 必须有 1 页 role=`limitations`（或标题含 limitations/uncertainty/边界/局限/不确定/限制）：
  列出限制并对应证据（例如「随访止于 30 天」引原文）。
- 这些文字同时写入演讲者备注（notes），并由 `build_deck.py` 放到每页脚注 `SourceFooter`
  （`来源: S1 p.1 ｜ 不确定: … ｜ 2/5`），导出后仍可核对。
- 未引用的材料写在 `sources_not_used`（原因），不要静默忽略。

## 4. 不越过材料

- 不把关联说成因果（非随机设计）、不把 30 天结果说成长期效果、不把单课程结果推广到所有学科。
- 材料没给的数字/图表/结论不编造；无法核对的（如扫描件 PDF 无文本）在 limitations 说明，
  不引用。
- 页面标题/要点/讲稿三处口径一致；讲稿可补充细节，但不得引入未在材料中出现的数字。

## 5. 与报告/映射的关系

- `slide_evidence_map.json` 逐页列出 evidence（含 quote_match、locator_text、supports）、
  uncertainty、讲稿长度与预计分钟；CSV 便于审阅。
- `source_map.json` 记录每个来源的 sha256、块数/页数、被引页与引文。
- `presentation_report.md` 的页级证据表与局限表直接来自这些数据；报告中的引文与
  `evidence_matrix` 一致。
