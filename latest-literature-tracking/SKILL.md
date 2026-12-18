---
name: latest-literature-tracking
description: 最新文献发现与追踪：固定主题/来源/时区与时间窗，读取上一窗口快照和本窗口来源记录，按稳定标识（DOI/arXiv 去版本/PMID/标题规范化）去重并合并预印本与正式版，识别相对上一快照的新发现、版本更新、撤稿/更正、旧文献延迟入库与重复条目，按提醒策略合并/抑制/限流延后生成可回放的提醒 digest，保存窗口、快照、去重键与投递记录，重跑幂等。适用于「跟踪这个主题的新论文/按周给增量/哪些是新增、修订、撤稿/去重合并预印本与正式版/上次看到哪里/不要重复提醒」等请求；输出 tracking_report.md、new_items.json、events.json、digest.json、evidence.json、state.json、replay.json、run_notes.md 与含 case_id 及 output_contract 字段的 result.json。
---

# 最新文献发现与追踪：找到文献，也保留筛选依据

把「主题订阅」做成**可按时执行的追踪链路**：配置订阅 → 按窗口读取来源记录 → 与上一快照按
稳定标识比对 → 产出增量（新增/版本更新/撤稿/更正/被抑制项）→ 按规则合并/抑制/延后提醒 →
保存窗口、去重键、投递记录，使任何一次增量都可复算、重跑不重复推送。

## 何时使用

- 「跟踪这个主题每周的新论文」「从上次快照到现在的增量」「哪些是预印本转正式版/新版本/撤稿/
  更正」「同一论文多个来源怎么合并」「哪些只是旧文献延迟入库或重复条目」「提醒太多怎么合并抑制」
  「重跑会不会重复提醒」「给我可回放的窗口记录」。
- 输入：`/input/case.json` + `/input/task.md` + 材料（订阅配置、上一窗口快照/状态、本窗口来源记录
  JSON/CSV、来源状态/限流信息、`output_contract`）。
- 输出：`/app/output/tracking_report.md`、`new_items.json`、`events.json`、`digest.json`、
  `evidence.json`、`state.json`、`replay.json`、`run_notes.md`、`result.json`。

**不负责**：全文阅读、自动写综述、未经授权的定时抓取、把提醒内容当科学结论；输入没有的信息不补造。

## 不可违反的规则

1. **只用输入记录**：候选集只由 `records[]` 聚类而来；不联网补文献，不凭主题相关性加条目，
   不编造 DOI/日期/作者。`ingest.py` 猜不到结构就手工映射到规范化文件（不要改引擎、不造数据）。
2. **窗口固定且半开**：`window=[start, end)`，按 `timezone` 解释后转 UTC；`end` 边界记录属于下
   一窗口。记录事件时间优先 `indexed_at`（来源何时给出），其次 `updated/online/published`。
3. **去重与合并**：共享 DOI/arXiv 基础号/PMID 必合并；标题合并必须满足「强标识不冲突」+
   标题归一化相同/高度相似 + 作者年份相容；撤稿/更正公告优先按目标标识挂靠，不因同名标题误挂。
4. **增量分类**：上一快照无 + 发表于窗口内 → `new_discovery`；无 + 首见本窗口但发表于窗口前 →
   `backfill_old`（默认不提醒）；无 + 来源暴露早于窗口/发表于窗口后 → `out_of_window`（不进快照）；
   有 + 预印本→正式版/新版本 → `version_update`；新撤稿/更正公告 → `retraction`/`correction`；
   同标识重复 → `duplicate_existing`；无变化 → `unchanged`/`duplicate_existing`。
5. **提醒只发追踪事件**：默认提醒 `new_discovery`/`version_update`/`retraction`/`correction`；
   抑制重复、旧文献、窗口外、无变化、无日期、未关联公告、元数据更新；策略可改（`include_*`）。
6. **合并/配额/延后**：同作品多事件合并为一条 digest item；超过 `max_items_per_digest` 的进
   `deferred` + `state_next.pending_alerts`，下次优先发，不丢不重。
7. **幂等**：事件键稳定；已提醒的键写入 `alerted_event_keys`；用 `state_next` 重跑同窗口同记录，
   digest 不再新增（仅补发 pending）。`alerts` 台账保留窗口/digest/时间/事件键。
8. **窗口连续**：与 `state.last_window` 比对 → `contiguous`/`gap`/`overlap`/`first_run`/`unknown`；
   gap/overlap 必须写入警告与报告并降级状态，不静默当连续。
9. **来源覆盖诚实**：`sources_status` 中限流/超时/失败/未覆盖 → `source_coverage.incomplete=true`，
   状态 `partial`，报告与 `uncertainties` 说明；不补造缺失来源记录；下次重试靠快照去重。
10. **可回放、文本交付**：`replay.json` 记录步骤与事件键；`/app/output` 只放 `.md/.json/.txt`；
    不预置答案，不写凭证。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 目录 | `/skills/weekly-skill`（`SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`、`/input/task.md`、材料（订阅/快照/来源记录/来源状态） |
| 工作目录 | `/app/work`（`environment.json`、`inventory.json`、`subscription.json`、`records.json`、`state.json`、`ingest_report.json`、`run.json`、`digest.json`、`events.json`、`new_items.json`、`state_next.json`） |
| 输出目录 | `/app/output` |
| 预算 | 64 次模型请求、900 秒、每次 16384 token；先出可回放最小结果再补 |
| 资源限制 | 文本资源 ≤50 文件、单文件 ≤500KB、总计 ≤2MB、无符号链接；仅 Python 3 标准库 |
| 输出文件 | `tracking_report.md`、`new_items.json`、`events.json`、`digest.json`、`evidence.json`、`state.json`、`replay.json`、`run_notes.md`、`result.json` |
| 状态 | `answered`｜`partial`｜`insufficient_evidence`｜`input_error`（按契约枚举） |

## 工作流（按顺序执行，命令可直接复制）

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
```

### Step 0 — 环境、输入结构与契约

```bash
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
```

看 `CASE_ID`、`CONTRACT_FIELDS`、`STATUS_ENUM`、`INSTRUCTION`、`FILES`、`STRUCTURE`
（subscription/window/records/previous/snapshot/alerts/sources_status 各在哪个键）。读 `$I/task.md`。

### Step 1 — 规范化输入

```bash
python3 "$SKILL/scripts/ingest.py" --input "$I" --work "$W"
```

输出 `subscription.json`（含 `alert_policy`）、`records.json`（`records[]` + `sources_status[]`）、
`state.json`（`previous_records`/`snapshot`/`last_window`/`alerted_event_keys`）、`ingest_report.json`。
**核对**打印的 `CURRENT_RECORDS / PREVIOUS_RECORDS / PREVIOUS_WINDOW / SOURCES_STATUS / WARNINGS`：

- 窗口/来源/策略字段名不同或没识别出来 → 按 `reference/tracking_schema.md` 手工改
  `subscription.json`；
- 记录/上一快照被归错或漏 → 手工整理 `records.json` / `state.json`（用 `templates/` 骨架）；
- `ingest.py` 退出码 2 = 没找到当前记录：先读 `inventory.json` 或 `$I/task.md`，手工建
  `records.json`，不要编造记录。

### Step 2 — 跑窗口引擎

```bash
python3 "$SKILL/scripts/track.py" --work "$W" --now "2026-11-08T00:00:00Z"
```

输出 `run.json`（事件/new_items/updates/retractions/corrections/suppressed/digest/state_next/
counts/continuity/source_coverage/replay/warnings）、`digest.json`、`events.json`、`new_items.json`、
`state_next.json`。看 `COUNTS / DIGEST / SUPPRESSED / WARNINGS`：

- 新发现/版本更新/撤稿/更正是否落在预期作品（看 work_key/标题/DOI）？
- 重复条目、旧文献延迟入库、窗口外是否被抑制且原因清楚？
- 来源缺失/限流是否让状态降为 `partial`？
- 同一作品多种事件是否合并成一条提醒？
- 若分类不对，多半是输入规范化问题（窗口/时区/记录类型/撤稿目标字段/上一快照内容），
  回 Step 1 修数据，而不是改结果。

### Step 3 — 复算与幂等门禁

```bash
python3 "$SKILL/scripts/validate_tracking.py" --work "$W"
```

它用同样输入重算并与 `run.json` 比对（事件、计数、digest、快照、连续性、警告），检查证据来源、
合并/配额/抑制规则，并把 `state_next` 当上一状态重跑确认不重复提醒。`RESULT: PASS` 才继续。

### Step 4 — 组装交付物

```bash
python3 "$SKILL/scripts/build_outputs.py" --work "$W" --out "$O" --input "$I"
```

生成 `tracking_report.md`（摘要/配置/连续性/新发现/版本更新/撤稿更正/被抑制项/digest/快照/
不确定性/回放/运行记录）、`new_items.json`、`events.json`、`digest.json`、`evidence.json`、
`state.json`、`replay.json`、`run_notes.md`、`result.json`。

### Step 5 — 交付自检

- `tracking_report.md` 能按窗口/快照/去重键/提醒记录独立回放；事件都有来源记录；
- `result.json` 含 `case_id`、`status` 与全部 `output_contract` 字段；`claims`/`candidates`/`events`/
  `digest` 与 `events.json`/`digest.json` 对账；
- `status` 不高于实际（来源不完整/窗口 gap → `partial`）；状态/缺口写进 `uncertainties`；
- `state.json` 是 `state_next`（下一窗口可直接接续）；outputs 只有文本。

## 输出契约（result.json）

```json
{
  "case_id": "原样保留",
  "status": "answered|partial|insufficient_evidence|input_error",
  "result": {"subscription": {}, "window": {}, "window_key": "w_…", "continuity": {},
             "counts": {}, "new_items": [], "updates": [], "retractions": [], "corrections": [],
             "digest": {}, "suppressed_counts": {}, "source_coverage": {},
             "report": "tracking_report.md"},
  "claims": [{"claim_id": "E0001", "kind": "new_discovery|version_update|retraction|correction|…",
              "claim": "…", "source_id": "work_key", "location": "window …; records=…", "evidence": []}],
  "candidates": [],
  "events": [],
  "digest": {},
  "uncertainties": ["…"],
  "source_coverage": {},
  "artifacts": {"report": "tracking_report.md", "new_items": "new_items.json", "events": "events.json",
                "digest": "digest.json", "evidence": "evidence.json", "state": "state.json",
                "replay": "replay.json", "run_notes": "run_notes.md"}
}
```

契约里 `result`/`claims`/`uncertainties` 按上表；其它键按 `tracking_schema.md` §5 映射或
`subscription.contract_fields` 提供。

## 异常与降级

| 情况 | 处置 |
|---|---|
| 窗口缺失/无法解析 | 引擎警告 + `continuity=unknown` + 状态 `partial`；不猜窗口；有日期的记录按全范围处理 |
| 窗口 gap / overlap | `continuity` 标出 + 警告；报告说明缺口/重叠；状态 `partial`；重叠靠去重与幂等防重复提醒 |
| 无上一快照 | `first_run`；所有窗口内作品按 new/backfill/out 分类；不把旧文献当新发现 |
| 上一快照存在但无上一窗口 | 连续性 `first_run`/`unknown` + 警告「未核实」；不假定连续 |
| 记录缺日期 | `undated` 或 `date_missing`（有索引时间时）+ 警告；不当新发现乱猜 |
| 记录缺标识/标题 | `rec:<source>:<id>` work_key，不错误合并；在 evidence 保留 source_id |
| 撤稿/更正无目标标识 | `unlinked_notice`（不提醒）+ 警告；不挂到同名作品 |
| 来源限流/超时/失败 | `source_coverage.incomplete` + 状态 `partial` + 警告；不补造记录；下次重试靠快照去重 |
| 配置来源无记录 | `source_coverage.missing` + 警告；写明覆盖缺口 |
| 输入结构特殊 | `discover_input.py` 看 STRUCTURE；手工映射规范化文件；无记录时 `ingest.py` 退出码 2 不要编 |
| 重复运行/重试 | 幂等：`state_next` 重跑不重复提醒；deferred 走 `pending_alerts` 补发 |
| 超长/多来源 | 引擎全量处理；报告只列前 N 条，完整见 `events.json`；来源路径保留在 evidence.provenance |

规则细节见 `reference/dedup_rules.md`（去重/版本链/增量）、`reference/alert_policy.md`
（提醒合并/抑制/幂等/回放）、`reference/tracking_schema.md`（schema）、
`reference/guardrails.md`（边界/异常/诚实交付）。

## 自查与示例

- 合成示例：`examples/synthetic_case/case.json`（订阅 + 上一窗口 + 9 条窗口记录 + 限流状态）+
  `examples/example_output/`（完整产物，明确标为示例，**不是**正式案例答案）。
- 一键自检（完整流程 + 幂等/gap/cap/边界/归一化 + 16 个负例）：

```bash
python3 "$SKILL/scripts/selfcheck.py" --work /app/work
```

脚本只读 `$I`、只写 `$W` 与 `$O`；不联网、不调用模型、仅 Python 3 标准库。
