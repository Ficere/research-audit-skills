# 筛选标准与留痕（screening_and_standards）

## 1. 先写标准再筛选

`criteria.clauses` 每条：`{id, type: include|exclude, rule, operationalisation, priority, hard}`。

- `rule` 必须可判定：人群/对象、暴露/干预、对照、结局、设计、时间、语言、可得全文等（用到哪些
  写哪些；未限定写“不限”）。
- `operationalisation`：筛选时如何判（摘要可判/需全文/缺信息算 unclear）。
- `hard=true` 的排除条款覆盖 include 条款；`priority` 数字小者优先。
- `conflict_policy`：条款互相冲突时怎么办（硬排除优先、含糊留 maybe、不得中途放宽）。
- `application_order`：同一套条款如何统一用于全部记录（先题录、再全文/来源确认；不逐条改标准）。
- 输入若自带纳排标准/标签词表，**以输入为准**：在 criteria 中保留并写明来源（`supplied_criteria_input`
  会存输入原样），用其条款/词表决定 reason_codes；如输入标准与任务书冲突，以 task.md 为准并写明。

## 2. 逐条筛选（`screening[]`）

`{record_id, decision, reason_codes, reason, quote, locator, notes}`

| 字段 | 说明 |
|---|---|
| `decision` | `include`（纳入正文/主题/证据）/`maybe`（信息不足或边界，留人工，不进正文证据）/`exclude`（按条款排除） |
| `reason` | 具体理由（≥8 字，写依据：哪条条款 + 摘要中什么事实） |
| `reason_codes` | 条款 id（I*/E*）或词表 code；exclude 必填；include 建议写命中条款 |
| `quote` | 驱动判断的摘要/来源逐字句；**include 必填**；exclude/maybe 有文本时建议给 |
| `locator` | 可选；`文件#bNNNN` 或 title/abstract |
| `notes` | 补全文/等作者/人工复核等 |

**边界记录处理**：
- **低相关/离题**：按条款 exclude + 对应原因码（`wrong_population`/`wrong_outcome`/`wrong_design`/
  `out_of_scope`/`not_primary` 等）+ 具体理由（引用摘要依据）。不要因为“可能有用”硬留。
- **重复/预印本/同研究多篇**：每条都筛（内容按实际，`duplicate`）；合并组只让 canonical 做
  证据行/主题归并计数；不丢记录、不把同一研究算两篇。报告写合并组与 ambiguities（同名不同作者
  不合并）。
- **只有摘要无全文**：按摘要能确认的条款判断；可 include（摘要报告了所需结局）但证据字段只能写
  摘要有的（无全文细节写 "not reported"）；无法确认关键要素 → `maybe` + `no_fulltext`/
  `abstract_only_unverifiable`；不得声称读了全文。
- **无摘要**：`maybe` + `no_abstract`（标题明显越界可 exclude + `no_abstract`/`out_of_scope` 并说明）；
  不进正文证据。
- **输入 opinions/标注冲突或 fixture**：不把其中一方当标准答案；保留 flags；筛选理由中写明；
  相关不确定项进 uncertainty/limitations；必要时 `maybe`。

## 3. 计数与留痕

`screening.json.counts`：`records_screened`、include/maybe/exclude、`works_included`、
`included_work_ids`、`duplicates_or_versions_merged`、`merge_groups`、`exclude_reason_counts`。
每条记录的 decision/理由/引文/主题归属都保留，`screening.csv` 可扁平复核。
`criteria.json` 保存标准、输入原标准与输入查询（原样），证明“标准先于写作且一致执行”。

## 4. 常见错误

- 标准写得抽象（“相关的文献”）→ 无法判定；用可观察条件重写。
- exclude 没给原因码/理由 → 门禁报错。
- include 没有引文 → 门禁报错（无文本时改 maybe）。
- 把重复预印本当两篇计入主题/证据 → 证据行必须用 canonical 代表记录；重复记录可进主题成员
  但不得单开证据行。
- 把 maybe 记录写进正文证据 → claims/conflicts 只能引用最终 include 的记录（门禁校验）。
