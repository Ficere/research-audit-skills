# 规范化输入/输出 schema（`subscription.json` / `records.json` / `state.json` → `run.json`）

`ingest.py` 会从 `case.json` 与 JSON/CSV 材料里自动猜出下面的结构；若字段名/位置不同，先看
`<work>/inventory.json` 的 STRUCTURE 输出，再**手工修正**这三个文件（不要改引擎）。所有字段都
是文本/JSON，确定性可重跑。

## 1. `subscription.json`

```json
{
  "case_id": "C01",
  "subscription_id": "SUB-01",
  "topic": "…",
  "query": "…",
  "queries": ["…"],
  "sources": ["crossref", "arxiv", "pubmed"],
  "timezone": "UTC",
  "window": {"start": "2026-11-01T00:00:00Z", "end": "2026-11-08T00:00:00Z"},
  "watermark": "2026-11-01T00:00:00Z",
  "alert_policy": {
    "max_items_per_digest": 20,
    "suppress_duplicates": true,
    "include_version_updates": true,
    "include_retractions": true,
    "include_corrections": true,
    "include_backfill": false,
    "cooldown_hours": 0
  }
}
```

- `window` 为半开区间 `[start, end)`；`timezone` 用于把无时区的日期按该时区解释后转 UTC。
- `watermark` 是上次看到的进度（通常等于上一窗口 end）；`continuity` 用 `state.last_window.end`
  与当前 `window.start` 比较：相等 `contiguous`、start 更晚 `gap`、start 更早 `overlap`。

## 2. `records.json`

```json
{
  "records": [
    {"source": "crossref", "source_id": "cr-123", "title": "…",
     "doi": "10.5555/x", "arxiv_id": "2411.00001", "pmid": "123",
     "journal": "…", "published": "2026-11-03", "online": "2026-11-02",
     "indexed_at": "2026-11-04T01:00:00Z", "updated": "2026-11-04",
     "type": "article|preprint|correction|retraction|erratum",
     "version": "v2", "retracts": "10.5555/old", "corrects_doi": "10.5555/x",
     "authors": [{"family": "Chen", "given": "L"}], "abstract": "…", "url": "…"}
  ],
  "sources_status": [
    {"source": "pubmed", "status": "rate_limited", "ok": false, "window_covered": false, "error": "HTTP 429"}
  ]
}
```

字段名可不同（`ingest.py` 识别 `doi/DOI/doi_url`、`arxiv_id/arxiv/eprint`、`pmid`、
`published/published_at/issued/date`、`indexed_at/indexed/added_at`、`updated/updated_at`、
`title/name`、`authors/author`、`journal/venue`、`type/kind` 等）。时间优先用 `indexed_at`
（来源何时把记录给到我们），其次 `updated/online/published`。

- 撤稿/更正记录：`type` 含 retraction/correction/erratum，或标题以 `Retraction:`/`Correction:`/
  `Erratum:` 开头；目标用 `retracts`/`retracts_doi`/`target_doi`/`corrects`/`corrects_doi` 给出
  （DOI/arXiv/标题）。没有目标标识时用标题前缀后的标题做匹配。
- 没有日期/标识的记录也保留，引擎会把它们标为 `undated`/`unlinked_notice` 并给警告，不猜。

## 3. `state.json`（上一窗口的状态）

```json
{
  "subscription_id": "SUB-01",
  "last_window": {"start": "2026-10-25T00:00:00Z", "end": "2026-11-01T00:00:00Z"},
  "watermark": "2026-11-01T00:00:00Z",
  "snapshot": {
    "doi:10.5555/old": {"work_key": "doi:10.5555/old", "aliases": ["doi:10.5555/old", "title:…"],
                        "title": "…", "doi": "10.5555/old", "arxiv": "", "pmid": "",
                        "published_state": "published", "status": "active",
                        "record_fingerprints": ["…"], "first_seen": "…", "last_seen": "…"}
  },
  "previous_records": [],
  "alerts": [{"window_key": "w_…", "digest_id": "D_…", "sent_at": "…", "items": [{"work_key": "…", "event_keys": ["…"]}]}],
  "alerted_event_keys": ["…"],
  "pending_alerts": []
}
```

- 第一窗口：`snapshot`/`previous_records` 为空、`last_window` 为空 → continuity `first_run`。
- `previous_records` 是原始上一快照记录，引擎会用同一套规范化聚类成 snapshot（按共享标识或
  无冲突标题匹配），因此不用手工算 work_key。
- `alerted_event_keys` 用于幂等：同一事件键第二次出现不会再提醒；`pending_alerts` 是上次因
  digest 配额延后的待发事件，会在下次运行优先发出。

## 4. `run.json` 输出结构（引擎确定性生成）

| 键 | 含义 |
|---|---|
| `window_key` | `w_` + `sha256(subscription_id|start|end)[:12]` |
| `continuity` | `{status: contiguous|gap|overlap|first_run|unknown, previous_end, start, gap_seconds…}` |
| `counts` | `records_in, works_in, events, new_discovery, version_update, metadata_update, retraction, correction, backfill_old, duplicate_existing, out_of_window, unchanged, undated, unlinked_notice, alert_items, deferred, suppressed_total` |
| `events[]` | 每个事件：`event_id`（E0001…，按 type/work/event_key 排序后编号）、`event_key`、`work_key`、`type`、`subtype`、`title/doi/arxiv/pmid/journal/published`、`aliases`、`alert`、`alert_reason`、`evidence[]`（来源记录） |
| `new_items[]` | `type=new_discovery` 的事件（已按工作去重、合并多来源） |
| `updates[]` | `version_update` + `metadata_update` |
| `retractions[]` / `corrections[]` | 对应事件 |
| `suppressed` | 按原因分组的 event_key：`duplicates`、`backfill`、`out_of_window`、`unchanged`、`undated`、`unlinked_notice`、`already_alerted`、`cooldown`、`deferred` |
| `digest` | 通知摘要：`digest_id`、`items[]`（每个 work 一条，合并多种事件类型，含 `types/event_keys/event_ids/events/summary`）、`deferred[]`、`suppressed_counts`、`policy` |
| `source_coverage` | `configured/observed/missing/status_events/incomplete/bad_status_count` |
| `state_next` | 下一窗口状态（snapshot 含全部本窗口作品 + 未见作品 carry-forward；out_of_window 不入快照；alerted keys、pending、alerts ledger、last_window、watermark） |
| `replay` | 步骤说明、输入输出计数、验证提示、alerted keys 哈希 |
| `warnings` | 窗口缺口/重叠、来源缺失/限流、无日期新工作、carry-forward 等 |

## 5. `result.json` 映射

`build_outputs.py` 生成 `result.json`，始终含 `case_id`、`status`（按 `output_contract.status` 枚举）、
`result`（订阅/窗口/连续性/计数/new_items/updates/retractions/corrections/digest/source_coverage）、
`claims`（每个事件一条：kind=事件类型、source_id=work_key、location=窗口+来源记录、evidence）、
`candidates`（new_items）、`events`、`digest`、`uncertainties`、`source_coverage`、`artifacts`；
契约其余键：`candidates/items/new_items/results/records`→new_items，`events/changes/updates`→events，
`digest/alerts/notifications/reminders`→digest，`queries/subscription/config`→subscription，
`evidence/sources`→evidence，其余取 `subscription.contract_fields[key]`。
