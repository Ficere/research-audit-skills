# 最新文献发现与追踪报告 — SYN-L01

> 由 `latest-literature-tracking` Skill 生成；每个事件都带来源记录与窗口/快照依据，可按窗口与版本复算。示例输出不代表任何正式案例答案。

## 0. 结论摘要

- 订阅：`SYN-SUB-01`；主题：Graph neural networks for materials discovery
- 窗口：`[2026-11-01T00:00:00Z, 2026-11-08T00:00:00Z)`（UTC）；window_key `w_3b54833728c9`
- 连续性：`contiguous`（上一窗口结束 2026-11-01T00:00:00Z → 本窗口开始 2026-11-01T00:00:00Z）
- 输入记录 9 条 → 作品 5 个；事件 7 条；新发现 1、版本更新 1、撤稿 1、更正 1、旧文献延迟入库 1、已见重复 1、窗口外 1、无日期 0、无变化 0
- 提醒：digest `D_0f62d8681d66`，3 条合并提醒、0 条延后、3 个事件被抑制
- 来源覆盖：配置 3、观测 3、缺失 0、状态异常 1

## 1. 订阅配置与窗口

- 查询：graph neural networks materials discovery；queries=['graph neural networks materials discovery', 'GNN interatomic potentials']
- 来源：crossref, arxiv, pubmed
- 提醒策略：`{"max_items_per_digest": 10, "include": {"new_discovery": true, "version_update": true, "retraction": true, "correction": true, "backfill_old": false}, "cooldown_hours": 0.0}`
- 水位：`2026-11-01T00:00:00Z`；上一窗口：``

## 2. 窗口连续性与来源覆盖

- 连续性：`contiguous`
- 来源状态记录：
  - `crossref`: ok
  - `arxiv`: ok
  - `pubmed`: rate_limited，error=HTTP 429 after 3 retries

## 3. 新发现（相对上一快照新增，且发表于本窗口）

| work_key | 标题 | DOI / arXiv | 首次发表 | 来源记录 | 日期来源 |
|---|---|---|---|---|---|
| `doi:10.5555/gnn.2026.001` | Graph neural networks for materials discovery | 10.5555/gnn.2026.001 / 2411.99999 | 2026-11-02T00:00:00Z | crossref:cr-new-100, arxiv:arx-2411.99999v2, crossref:cr-w2-dup | published |

## 4. 版本更新 / 更新判定

- **Graph Neural Networks for Materials Discovery**（`arxiv:2410.12345`，preprint_to_published）：DOI=10.5555/gnn.2026.002，证据 crossref:cr-upd-200；提醒=是（preprint_to_published）

## 5. 撤稿 / 更正

- **撤稿**：Old work on sleep and attention（`doi:10.5555/old.2020.001`，DOI=10.5555/old.2020.001）；证据 crossref:cr-retract-400；提醒=是（new_retraction_notice）
- **更正/勘误**：Graph neural networks for materials discovery（`doi:10.5555/gnn.2026.001`，DOI=10.5555/gnn.2026.001）；证据 crossref:cr-corr-500；提醒=是（new_correction_notice）

## 6. 被抑制 / 未提醒的事件（重复、旧文献、窗口外、已提醒、冷却、延后）

- 计数：duplicates 1、backfill 1、out_of_window 1
- **已见重复**（1）：
  - `doi:10.5555/old.2020.001` Old work on sleep and attention（w_3b54833728c9|doi:10.5555/old.2020.001|dup|73485c2b9925）
- **旧文献延迟入库（未当新发现提醒）**（1）：
  - `doi:10.5555/old.2019.300` A very old paper on attention（w_3b54833728c9|doi:10.5555/old.2019.300|backfill）
- **窗口外**（1）：
  - `arxiv:2601.00006` An earlier 2026 preprint outside the window（w_3b54833728c9|arxiv:2601.00006|out）

## 7. 提醒 digest（合并/抑制后的提醒内容）

- digest id：`D_0f62d8681d66`；策略上限 10 条；本窗口合并 3 条，延后 0 条
- 提醒**只表示追踪事件（新增/更新/撤稿/更正），不是科学结论**。

### A001 · Old work on sleep and attention

- work_key：`doi:10.5555/old.2020.001`；类型：撤稿；DOI：10.5555/old.2020.001；arXiv：—；首次发表：2020-05-01T00:00:00Z
- 摘要：retraction notice
  - 撤稿：event_id E0006；来源 crossref:cr-retract-400

### A002 · Graph neural networks for materials discovery

- work_key：`doi:10.5555/gnn.2026.001`；类型：更正/勘误, 新发现；DOI：10.5555/gnn.2026.001；arXiv：2411.99999；首次发表：2026-11-02T00:00:00Z
- 摘要：correction/erratum notice; new to the tracker in this window
  - 更正/勘误：event_id E0002；来源 crossref:cr-corr-500
  - 新发现：event_id E0004；来源 crossref:cr-new-100, arxiv:arx-2411.99999v2, crossref:cr-w2-dup

### A003 · Graph Neural Networks for Materials Discovery

- work_key：`arxiv:2410.12345`；类型：版本更新；DOI：10.5555/gnn.2026.002；arXiv：2410.12345；首次发表：2026-11-05T00:00:00Z
- 摘要：version update (preprint_to_published)
  - 版本更新（preprint_to_published）：event_id E0007；来源 crossref:cr-upd-200

## 8. 快照状态（下一窗口的去重/水位依据）

- 快照作品数：4；其中本窗口未见但保留：0
- 已提醒事件键：4；待处理 pending：0
- 快照保留别名（DOI/arXiv/PMID/title key）与记录指纹，用于下窗口合并预印本/正式版/重复条目。

## 9. 不确定性与限制

- 1 source fetch/status problem(s) reported; coverage may be incomplete
- 提醒/事件分类依据输入记录的时间字段（优先 indexed_at，其次 updated/online/published）；记录未报告日期或来源覆盖不完整时已标记，不补造。

## 10. 回放与复算（replay）

- 回放步骤：
  1. normalize identifiers (DOI lower/strip URL; arXiv base id without version; title key: NFKC lowercase, punctuation removed, stopwords dropped)
  2. cluster current records via shared aliases (DOI/arXiv/PMID/title) + fuzzy title bridge
  3. match clusters to previous snapshot aliases; unmatched clusters are new works
  4. classify: new work -> new_discovery if first publication >= window.start else backfill_old; existing -> diff records vs snapshot fingerprints
  5. retraction/correction notices attach to target work via retracts/corrects DOI or 'Retraction:/Correction:' title prefix
  6. alert candidates filtered by policy; event keys already in alerted_event_keys are suppressed; cap items per digest; remainder pending
- 本窗口事件键（7 个，前 40 个）：
  - `w_3b54833728c9|doi:10.5555/old.2019.300|backfill`（backfill_old，alert=False，reason=published_before_window）
  - `w_3b54833728c9|doi:10.5555/gnn.2026.001|correction|12b785d912be`（correction，alert=True，reason=new_correction_notice）
  - `w_3b54833728c9|doi:10.5555/old.2020.001|dup|73485c2b9925`（duplicate_existing，alert=False，reason=same_identity_already_seen）
  - `w_3b54833728c9|doi:10.5555/gnn.2026.001|new`（new_discovery，alert=True，reason=new_work）
  - `w_3b54833728c9|arxiv:2601.00006|out`（out_of_window，alert=False，reason=indexed_before_window）
  - `w_3b54833728c9|doi:10.5555/old.2020.001|retraction|792686bf77de`（retraction，alert=True，reason=new_retraction_notice）
  - `w_3b54833728c9|arxiv:2410.12345|version|a42d520fea65`（version_update，alert=True，reason=preprint_to_published）
- 复算命令：`python3 scripts/track.py --work <work> --state <work>/state.json`（同输入应得到同一 run）；`python3 scripts/validate_tracking.py --work <work>`（重算比对 + 幂等检查）。

## 11. 运行记录

- 流程：probe_env → discover_input → ingest → Agent 核对/修正规范化文件 → track → validate_tracking → build_outputs。
- 产物：`tracking_report.md`、`new_items.json`、`events.json`、`digest.json`、`evidence.json`、`state.json`（state_next，可用于下一窗口/回放）、`replay.json`、`run_notes.md`、`result.json`。
- 生成文件清单：build_outputs.py, discover_input.py, ingest.py, normlib.py, probe_env.py, selfcheck.py, track.py, validate_tracking.py

