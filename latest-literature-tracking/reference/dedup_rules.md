# 去重、版本链与增量判定规则

## 1. 稳定标识归一化（`normlib.py`）

| 标识 | 归一化 | 例子 |
|---|---|---|
| DOI | 去 `https://doi.org/`、`doi:` 前缀，小写，去尾部标点 | `https://doi.org/10.5555/ABC.2026.001` → `10.5555/abc.2026.001` |
| arXiv | 去 URL/`arXiv:` 前缀，**去版本后缀** `vN` | `arXiv:2411.99999v2` → `2411.99999` |
| PMID | 去 `pmid:`/PubMed URL | `pmid: 12345678` → `12345678` |
| 标题 key | NFKC、小写、`&`→`and`、去标签/标点、去英文停用词（a/an/the/of/and/or/for/in/on/to/with/by）→ SHA1[:12] | `Graph Neural Networks: For Materials Discovery!` 与 `Graph neural networks for materials discovery.` 同 key |
| 记录指纹 | `sha1(source|source_id|doi|arxiv|规范化标题|type|version|published)`[:12] | 用于和上一快照比较「哪些记录是新的」 |

别名集合：`doi:<x>`、`arxiv:<x>`、`pmid:<x>`、`title:<key>`。

## 2. 聚类（同一作品）

- **共享强标识**（DOI / arXiv 基础号 / PMID）→ 并为一簇。这是预印本与正式版合并的主渠道
  （如正式版记录同时带 DOI 与 arXiv 号）。
- **标题合并**只在强标识**不冲突**时允许：
  - 两侧都有强标识且类型重叠但值不同（两个不同 DOI，或两个不同 arXiv 号）→ 视为不同作品，
    即使标题相同（标题撞名很常见）。
  - 一侧没有强标识，或两侧分别是 DOI / arXiv（预印本只给 arXiv、正式版只给 DOI）→ 允许按
    标题（标题 key 相同或 token Jaccard ≥ 0.90）+ 第一作者姓氏/年份（相差 ≤1）合并。
- 撤稿/更正公告：目标是 DOI/arXiv 时只挂到该标识的作品；**不要**因为标题前缀后的标题与别的
  作品同名而误挂。只有公告没有任何目标标识时才用标题匹配。
- 无法归并的记录（无标识/无标题）保留，work_key 用 `rec:<source>:<id>`，并标 `undated` 等。

## 3. 增量判定（相对上一快照）

对每个当前作品（聚类后）：

| 情况 | 事件 `type` | 提醒？ |
|---|---|---|
| 上一快照无此作品，且来源首次暴露时间在窗口内、发表于窗口内（或无日期但索引在窗口） | `new_discovery` | 是 |
| 上一快照无此作品，首见于本窗口但**发表于窗口之前**（旧文献延迟入库） | `backfill_old`（附 `published_age_days`） | 默认否（`include_backfill` 可开） |
| 上一快照无此作品，来源暴露时间早于窗口（已入库旧记录）或发表于窗口结束后 | `out_of_window` | 否（不进快照） |
| 上一快照有，上一状态为预印本、当前出现正式发表记录（DOI/期刊） | `version_update` / `preprint_to_published` | 是 |
| 上一快照有，出现新版本（`version` 如 v2） | `version_update` / `new_version` | 是 |
| 上一快照有，出现新撤稿公告（记录指纹未见过） | `retraction` | 是（即使冷却） |
| 上一快照有，出现新更正/勘误公告 | `correction` | 是 |
| 上一快照有，新记录只是同标识/同标题的转载/重复条目 | `duplicate_existing` | 否 |
| 上一快照有，出现新的强标识但同一作品（元数据变化） | `metadata_update` | 否（记录但不提醒） |
| 上一快照有，窗口内只是再次出现同样记录 | `duplicate_existing` | 否 |
| 上一快照有，本窗口没有它的任何记录 | `unchanged`（保留在快照，标 `missing_in_current`） | 否 |
| 作品只有撤稿/更正公告且找不到目标 | `unlinked_notice` | 否，并警告 |
| 作品与记录都没有日期 | `undated` | 否，并警告 |

- **事件键** `event_key = <window_key>|<work_key>|<type specific>`（如 `|new`、`|version|<fps>`、
  `|retraction|<fps>`）。同一窗口重跑、同输入得到同一键；`state.alerted_event_keys` 里已有的键
  不再提醒。
- 上一快照状态存 `record_fingerprints`（全部记录指纹）与 `published_state`（preprint/published）、
  `status`（active/retracted/corrected），所以二次运行能判断「哪些记录真的新出现」。

## 4. 常见坑

1. **arXiv 版本号**：`2410.12345v1` 与 `v2` 是同一作品的新版本，不是新论文。
2. **标题大小写/标点/`for`**：合并前必须做 NFKC+停用词+标点归一化，否则同一论文重复提醒。
3. **标题撞名**：不同 DOI 的两篇论文可以有相同标题，绝不能仅凭标题合并（见上文冲突规则）。
4. **撤稿公告标题**：`Retraction: <原题>` 的标题 key 与原题相同，容易把撤稿挂到另一篇同名作品；
   优先用 `retracts`/`retracts_doi` 的强标识。
5. **数据库晚收录**：`indexed_at` 在窗口内但 `published` 很早 → `backfill_old`，不要当新发现。
6. **窗口边界**：半开区间 `[start, end)`；`end` 边界记录属于下一窗口。
7. **无日期记录**：不猜日期；进 `undated`/警告，不能当新发现提醒。
