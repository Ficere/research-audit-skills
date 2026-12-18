# 提醒策略、合并抑制与幂等

## 1. 提醒对象

只有**追踪事件**才提醒：`new_discovery`、`version_update`、`retraction`、`correction`；默认抑制
`backfill_old`、`duplicate_existing`、`out_of_window`、`unchanged`、`undated`、`unlinked_notice`、
`metadata_update`。提醒内容只是「相对上次快照发生了什么」，**不是科学结论**。

策略键（`alert_policy`）：

| 键 | 默认 | 作用 |
|---|---|---|
| `max_items_per_digest` | 20 | 单个 digest 最多合并多少条（按 work 合并算一条）；超出进 `deferred`/`pending_alerts` |
| `suppress_duplicates` | true | 同作品/同标识重复条目合并（去重规则见 `dedup_rules.md`） |
| `include_version_updates` | true | 预印本→正式版、新版本是否提醒 |
| `include_retractions` | true | 撤稿是否提醒 |
| `include_corrections` | true | 更正/勘误是否提醒 |
| `include_backfill` | false | 旧文献延迟入库是否也提醒 |
| `cooldown_hours` | 0 | 同一作品非撤稿事件在冷却期内再次出现时抑制（`cooldown`）；撤稿不受冷却限制 |

## 2. 合并

- 同一作品在窗口内的多种事件（如新发现 + 更正）**合并为一条 digest item**，`types` 列出全部
  类型，`event_keys/event_ids` 列出组成事件；避免对同一论文连发多条通知。
- 多个来源的同一论文通过聚类合并为一个 work（证据保留所有来源记录）。
- 排序：撤稿 > 更正 > 版本更新 > 新发现 > 旧文献；同优先级按 work_key。
- `deferred` 的事件进 `state_next.pending_alerts`，下次运行优先发出（`carried_from_pending`），
  不丢事件也不重复提醒。

## 3. 抑制原因（`alert=false` 的 `alert_reason`）

| 原因 | 含义 |
|---|---|
| `type_suppressed_by_policy` | 策略关闭了该类型（如 backfill） |
| `already_alerted` | 事件键已在 `alerted_event_keys`（重复运行/跨窗口不重复提醒） |
| `cooldown` | 同作品冷却期内 |
| `deferred_cap` | digest 配额已满，转 pending 下次发 |
| `published_before_window` | 旧文献延迟入库（backfill），默认不提醒 |
| `indexed_before_window` / `published_after_window` / `event_time_outside_window` | 窗口外 |
| `same_identity_already_seen` / `already_in_snapshot` | 已见重复条目 |
| `no_changes` | 上一快照已有且无新记录 |
| `no_dates` / `notice_target_not_in_input` | 无日期 / 公告无目标 |
| `preprint_to_published` / `new_version` / `new_retraction_notice` / `new_correction_notice` / `new_work` / `metadata_changed` | 是提醒原因而非抑制（`alert=true` 时） |

## 4. 幂等（idempotency）

- 每个事件有稳定 `event_key`；digest 发送后，其 `event_keys` 写入 `state_next.alerted_event_keys`。
- 用 `state_next` 再跑同一窗口同样记录：所有已发事件变为 `already_alerted`/`duplicate_existing`
  （`alert=false`），`digest.items` 为 0（除上次延后的 `pending_alerts`）。
- 提醒投递记录（`state_next.alerts`）保留窗口键、digest id、发送时间、条目与事件键，可回放
  「哪些事件在哪个窗口被提醒过」。
- 失败/限流：`sources_status` 里 `rate_limited/timeout/error/ok=false/window_covered=false` 会
  让 `source_coverage.incomplete=true`，`build_outputs.py` 把状态降为 `partial`，并在报告/不确定性
  列出；引擎不补造缺失来源的记录；下个窗口可重试并依靠快照去重，不会重复提醒。

## 5. 回放

`replay.json` 记录：窗口键、digest id、步骤说明、输入计数、输出计数、`alerted_event_keys`
哈希、验证提示。任何人都可用 `subscription.json + records.json + state.json` 重跑 `track.py`
得到同一 `run.json`（`validate_tracking.py` 就是这么做的），再按 `event_keys`、`digest` 和
`state_next.snapshot` 检查每次增量判定。
