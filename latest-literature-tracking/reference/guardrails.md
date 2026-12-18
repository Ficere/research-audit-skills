# 边界、异常与诚实交付

## 1. 只依据输入

- 记录、订阅、窗口、上一快照、来源状态只来自输入；**不联网补写、不编造文献/DOI/日期**。
- 没有检索到的文献不会因为「主题相关」被补进结果；候选集只由 `records[]` 聚类而来。
- `ingest.py` 猜不到结构时：读 `inventory.json` STRUCTURE，手工把字段映射进
  `subscription.json`/`records.json`/`state.json`（schema 见 `tracking_schema.md`），不要改引擎
  去硬编码案例字段，也不要凭空造记录。
- 示例（`examples/`）是合成内容，不是正式案例答案。

## 2. 题面边界（课题负责与不负责）

- **负责**：主题订阅配置、按时间窗检索、与上次快照比对、增量识别、去重、更新判定（预印本→
  正式版、新版本、撤稿、更正）、提醒合并/抑制/幂等、失败重试与版本记录、可回放依据。
- **不负责**：全文阅读、自动写综述、未经授权的定时抓取、把提醒当科学结论。输入没有全文就
  不做全文判断；摘要等字段只作为元数据。

## 3. 诚实状态

- `status` 按 `output_contract.status` 枚举；`build_outputs.py` 的基准：
  - 无记录 → `insufficient_evidence`；
  - 来源覆盖不完整（缺失来源/限流/失败）或窗口 gap/overlap/unknown 或无窗口 → `partial`；
  - 其余 → `answered`。
  状态只能由脚本下调，Agent 不要手填高于实际完成度的 `answered`。
- 警告（`run.warnings`）与 `ingest_report.warnings` 必须进 `result.json.uncertainties` 和报告。

## 4. 异常处置

| 情况 | 处置 |
|---|---|
| 窗口缺失/无法解析 | `warnings` 记录；有日期的记录全当在范围内，但 `continuity=unknown`、状态 `partial`；不猜窗口 |
| 窗口与上一窗口有 gap | `continuity=gap` + 警告，建议回补 sweep（用上一窗口 end 到当前 start 的记录重跑）；不静默当连续 |
| 窗口重叠 | `continuity=overlap` + 警告；去重/幂等保证不重复提醒 |
| 上一快照没记录上一窗口 | `first_run` 或 `unknown`；若快照存在但窗口未知，警告「连续性未核实」 |
| 记录缺日期 | 不进 `new_discovery`；标 `undated`/`backfill` 或 `date_missing`（有索引时间时）并警告 |
| 记录缺 DOI/arXiv/标题 | 用 `rec:<source>:<id>` 作 work_key；不合并到别的作品；标注在 `source_ids` |
| 撤稿/更正公告无目标标识 | `unlinked_notice`（不提醒）+ 警告；不要挂到同名作品 |
| 来源限流/失败 | `sources_status` 记录；`incomplete=true`；状态 `partial`；不补造缺失来源记录；下窗口重试靠快照去重 |
| 配置来源在本窗口无记录 | `source_coverage.missing` + 警告；不代表该来源没有新论文，写明覆盖缺口 |
| 输入结构不是 `case.json`/records | 用 `discover_input.py` 看结构；手工映射；无记录时 `ingest.py` 退出码 2，不要编 |
| 重复运行/重试 | 幂等：同 `state_next` 重跑不重复提醒；deferred 事件走 pending 补发 |
| 超长/多来源 | 引擎确定性处理；报告只列前 N 条，完整见 `events.json`；不丢输入记录（`_ingest_path` 记录来源） |

## 5. 输出纪律

- `/app/output` 只放文本（`.md/.json/.txt`），不写凭证/密钥。
- 报告必须包含：订阅配置/窗口/连续性、来源覆盖、新发现、版本更新、撤稿/更正、被抑制项及
  原因、提醒 digest、快照状态、不确定性、回放步骤与事件键、运行记录。
- 所有计数必须与 `events.json`/`digest.json`/`state.json` 可对账（`validate_tracking.py` 会重算）。
