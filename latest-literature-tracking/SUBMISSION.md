# SUBMISSION — 最新文献发现与追踪：找到文献，也保留筛选依据

## 好任务

**真实问题**：研究者需要持续跟踪一个领域的新论文、版本更新和研究方向变化，但一次性的主题
检索覆盖不了增量变化；而「新」本身并不干净——数据库入库有滞后，同一篇论文可能先以预印本出现、
再正式发表、之后有修订版或勘误/撤稿，同一批结果里还混着刚被索引到的旧文献、多源转载的重复条目。
把这些都当新发现推给用户，订阅很快失去价值：重复让人懒得看、延迟提醒错过时机、误报直接消耗
信任。现有 AI 做「追踪」常常只是改名的主题检索：没有水位/快照，没有稳定去重键，不能区分预印本
与正式版，重跑就重复推送，判断也拿不出可回放的依据。

**为什么值得做**：追踪链路要按时执行并进入真实科研工作流，必须满足三件事：每个窗口相对上次快照
真的找出新增；重复与误报被压住；每次增量判定能拿出可回放的依据（订阅配置、窗口起止、查询式、
来源快照、去重键、投递记录）。本 Skill 把「订阅配置 → 时间窗 → 与上一快照比对 → 增量分类 →
去重/合并版本链 → 提醒合并抑制 → 状态与回放」做成确定性引擎 + 校验门禁。

**边界**：不负责全文阅读、自动写综述、未经授权的定时抓取，不把提醒内容当科学结论；只依据
输入记录，不联网补造文献。

## 好作品

**入口**：`SKILL.md`（合法 `name`/`description` frontmatter；触发条件、运行契约、Step 0–5
可复制命令、去重/版本链/增量/提醒/幂等规则、异常与降级）。

**文件清单**（文本文件约 16 个，约 105 KB，无二进制、无符号链接）：

| 目录 | 内容 |
|---|---|
| `SKILL.md` | 主流程与全部规则 |
| `scripts/probe_env.py` | 环境探测（工具/库/路由） |
| `scripts/discover_input.py` | 输入清单 + 结构摘要（subscription/window/records/previous/snapshot/alerts/sources_status 在哪） |
| `scripts/normlib.py` | DOI/arXiv（去版本）/PMID/标题归一化、稳定标题 key、记录指纹用日期解析、时区处理、作者/年份/类型推断 |
| `scripts/ingest.py` | 从 case.json + JSON/CSV 自动抽取订阅、窗口、当前记录、上一快照、提醒台账、来源状态 → 规范化文件（可手工修正） |
| `scripts/track.py` | 确定性追踪引擎：聚类去重（强标识 + 无冲突标题）、预印本/正式版/撤稿/更正/旧文献/重复分类、事件键、提醒合并/抑制/配额延后/冷却、幂等台账、窗口连续性、来源覆盖、状态快照、回放记录 |
| `scripts/validate_tracking.py` | 硬门禁：重算比对（事件/计数/digest/快照/连续性/warnings/幂等）、证据来源、合并/配额/抑制规则、快照别名、连续性独立核对、幂等重跑 |
| `scripts/build_outputs.py` | 生成 `tracking_report.md`、`new_items.json`、`events.json`、`digest.json`、`evidence.json`、`state.json`、`replay.json`、`run_notes.md`、`result.json` |
| `scripts/selfcheck.py` | 合成案例端到端自检（90 项断言：正例/幂等/gap/cap/边界/归一化/CSV/16 个负例） |
| `reference/tracking_schema.md` | 规范化输入/run/result schema 与映射 |
| `reference/dedup_rules.md` | 标识归一化、聚类、增量分类、版本链、常见坑 |
| `reference/alert_policy.md` | 提醒对象、合并、抑制原因、配额延后、冷却、幂等、回放 |
| `reference/guardrails.md` | 只依据输入、题面边界、诚实状态、异常处置、输出纪律 |
| `templates/*.json` | subscription / records / state 模板 |
| `examples/` | 合成输入（9 条窗口记录 + 2 条上一快照 + 限流状态）+ 示例输出（明确标注示例） |

**关键设计（对准评分点）**：

- **实际效果·完成度**：一个窗口的完整闭环：订阅/窗口 → 来源记录 → 与快照比对 → 增量分类 →
  提醒 digest → 下一状态（快照/水位/已提醒键/待处理）；事件类型覆盖新发现、版本更新（预印本→
  正式版/新版本）、撤稿、更正、旧文献延迟入库、重复、窗口外、无变化、无日期、未关联公告。
- **正确性**：DOI 归一化、arXiv 去版本号、标题 NFKC+停用词+标点归一；共享强标识必合并；
  标题合并仅在强标识不冲突时允许（防止同名不同 DOI 的两篇论文误合并）；撤稿/更正优先按目标
  DOI/arXiv 挂靠；旧文献（发表于窗口前但窗口内才被索引）归 `backfill_old` 不作为新发现；
  窗口 `[start, end)` 半开；`duplicate_existing` 与 `version_update` 由记录指纹与上一快照差异判定。
- **完整性**：`new_items`/`updates`/`retractions`/`corrections`/`suppressed` 全量输出；未覆盖来源、
  限流状态、无日期记录、未关联公告、未在当前记录出现的旧快照作品都进入报告/警告，不丢失。
- **可核验性**：每个事件带 `event_key`（窗口+作品+类型+记录指纹）、来源记录证据（source/
  source_id/标题/DOI/事件时间/来源路径）、`event_id`；`digest` 记录每个条目的事件键；
  `replay.json` 给出步骤、输入输出计数、alerted 键哈希；`validate_tracking.py` 用同一输入重算
  并与 `run.json` 逐项比对（计数、事件、digest、快照、连续性、警告）。
- **提醒与幂等**：同作品多事件合并为一条；按策略抑制重复/旧文献/窗口外/无变化/冷却；超过
  `max_items_per_digest` 的进 `deferred` + `pending_alerts` 下次优先发；已提醒事件键落台账，
  用 `state_next` 重跑同窗口同记录不再提醒（校验器专门做幂等重跑检查）。
- **创新增益**：把「新」拆成 10+ 类事件并强制给出判定依据；标题合并的标识冲突规则、撤稿/更正
  目标标识挂靠、旧文献 vs 新发现的时间判定、事件键幂等与延后补发，都是主题检索/常规提醒服务
  缺失的可复算能力。
- **可靠体验**：Step 0–5 命令可复制；`ingest.py` 自动识别结构，猜不到时退出码 2 / 给出 STRUCTURE；
  异常表覆盖窗口缺失/gap/overlap、无快照、缺日期、缺标识、告警无目标、来源限流、无记录、重复
  运行；状态只下调不上调；输出只文本。
- **生态贡献**：规范化 schema + 模板 + 去重/提醒规则 + 合成案例 + 90 项自检 + 公开 GitHub 目录；
  无案例硬编码，可换主题/窗口/来源直接复用。

## 好效果

**本地证据（真实执行）**：macOS，Python 3.14.6，仅标准库。

```bash
cd batch/harbor_sweep/challenge-1e85736f
PYTHONDONTWRITEBYTECODE=1 python3 outputs/scripts/selfcheck.py --work work --publish-example
```

最终输出：`RESULT: PASS (90/90 checks)`。

合成案例（自造，非正式案例）：窗口 `[2026-11-01, 2026-11-08)` UTC，3 个来源（pubmed 报 429
限流），上一快照 2 条，本窗口 9 条记录：

- **正例**：9 条记录聚成 5 个作品；事件 7 条 = 新发现 1（DOI `10.5555/gnn.2026.001`，合并
  正式版+预印本+同 DOI 转载共 3 条证据，并合并 1 条更正公告）+ 版本更新 1（arXiv 预印本
  `2410.12345` → 正式版 `10.5555/gnn.2026.002`，`preprint_to_published`）+ 撤稿 1（
  `10.5555/old.2020.001`）+ 更正 1 + 旧文献延迟入库 1（2019 论文，不提醒）+ 已见重复 1 +
  窗口外 1（`arxiv:2601.00006`，不入快照）；digest 3 条合并提醒（延后 0）；快照 4 个作品；已提醒
  事件键 4 个；`source_coverage.incomplete=true` → `result.json.status=partial`，报告写明限流。
- **幂等**：用 `state_next` 重跑同窗口同记录 → digest 0 条，已提醒事件不再提醒；快照稳定。
- **窗口**：gap（start 晚 1 天）、overlap（start 早 1 天）、first_run 分别正确识别；边界测试
  确认 `start` 包含、`end` 排除。
- **配额延后**：`max_items_per_digest=2` → 2 条提醒 + 1 条 `deferred` 入 pending；下次运行以
  `carried_from_pending` 补发；再下次 0 条。
- **归一化/CSV**：DOI URL、arXiv 版本号、PMID、标题大小写/标点/停用词、retraction/correction/
  preprint/published 类型、CSV 记录读取均通过单元断言。
- **负例（16 个，均被拒）**：计数篡改、digest 漏条目、digest 含 alert=false 事件、digest 含
  被策略抑制的 backfill、同事件出现在两条提醒、超出上限、已提醒键被删、连续性写错、快照条目
  缺别名、证据引用不存在的来源记录、new_items 重复作品、新发现不在快照、重复 event_key、
  提醒引用不存在事件、事件无证据、篡改 run 后构建被拒。
- **无二进制**：示例输出只含 `.md/.json`。

**与基础 Agent 的对照（设计）**：平台在 3 个固定案例上各跑基础 Agent 与 Skill Agent（3 次重复）。
本 Skill 的预期增益：稳定标识去重与预印本/正式版合并减少重复与误报；窗口/快照/事件键使
增量判定可复核且重跑幂等；旧文献延迟入库与撤稿/更正被单独分类而不是混进新发现；来源限流
诚实降级。**当前未提交、未在平台隐藏案例运行，无平台分数**；以上数字全部来自合成材料。
