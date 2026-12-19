# SUBMISSION — research-workflow-automation（科研自动化：完成操作，也保留过程轨迹）

## 好任务

**真实问题**：科研资料库和 Datasette 这类本地数据服务上的自动化，失败很少是"跑不通"，
而是**做完以后说不清**：三篇来源入库后分不清哪条对应哪个文件；重复身份合并时只删了重复
行，却没把 creators/tags/provenance 的引用改过去；误删的记录想恢复却只能手填；插入/更新
撞上唯一键或版本冲突时整库半截状态、也没有回滚记录；Datasette 拉数据只抓了第一页、
过滤条件翻页丢了、CSV/HTML 没保存；超时、401/403、跨域、分页循环和字段变化被当成"空结果"。
结果是任务看似完成，却无法复核、无法接管、无法复现。

**为什么值得做**：平台用 3 个固定案例、基础 Agent 与 Skill Agent 对照（3 次重复）评分：
实际效果 40（完成度/正确性/完整性/可核验性）、使用增益 25、创新 15、可靠体验 10、生态
贡献 10。本题的具体要求是：3 份真实来源及完整保留文件/归属、真实初始 SQLite 目标上的
**事务化采集/迁移/身份/别名/恢复/冲突**操作、真实 **Datasette HTTP 分页/过滤/CSV/HTML**，
服务为组织方本地而非公网。本 Skill 把"只读勘察 → 备份 → 来源登记 → HTTP 抓取 → 计划 →
事务执行 → 验证 → 组装轨迹/恢复记录/证据/契约结果"固定为可重复流程，让每次操作都有
before/after、每条失败都有去向、每个来源都有 sha256 归属。

**边界**：只操作输入给的本地目标与本地服务，不访问公网、不跟随跨域重定向、不绕权限；
不做人工登录；不理解业务语义（计划由 Agent 按真实 schema/HTTP 数据编写）；不验证来源文献
的外部真实性。

## 好作品

**入口**：`SKILL.md`（合法 `name`/`description` YAML frontmatter；触发条件、10 条不可违反
规则、运行契约、Step 0–7 工作流、操作配方与冲突策略、Datasette 四项要求、异常与降级表、
效率建议、限制）。实际计划与检查由 Agent 根据真实输入编写；脚本不预置答案、不伪造数据。

**文件清单**（48 个文本文件，约 400 KB，无二进制/符号链接；含合成示例与示例输出）：

| 目录 | 内容 |
|---|---|
| `SKILL.md` | 主流程、硬规则、命令、操作配方、异常处理、文件分工 |
| `scripts/probe_env.py` | Python/sqlite3/urllib 与可选工具探测 |
| `scripts/discover_input.py` | `case_id`、`output_contract`、SQLite 候选（魔数/扩展名/字段/路径提示）、服务 URL、材料 |
| `scripts/dbutil.py` | 只读快照、在线备份、表/主键/外键/触发器/索引、schema 指纹、内容指纹 |
| `scripts/inspect_db.py` | 只读检查 + `state_before.sqlite` 备份 + `state_before.json` |
| `scripts/source_registry.py` | 来源文件 sha256 + 提取路线（PDF/DOCX/XLSX/文本）+ 元数据/归属启发式（可修正） |
| `scripts/datasette_client.py` | 探测、JSON 分页全量（`next_url`/`next`、防循环）、过滤（每页保留）、CSV（真实端点/fallback）、HTML 快照；请求轨迹、失败分类、跨域拒绝、有限重试 |
| `scripts/apply_ops.py` | `BEGIN IMMEDIATE` + 逐操作 SAVEPOINT；insert/upsert/update/delete/merge(自动外键重指+alias)/restore/exec；atomic/per_op/dry-run；before/after、冲突与完整性记录 |
| `scripts/verify_ops.py` | 完整性/外键自动检查 + `checks.json` 真实 SQL/声明式期望 + 前后状态差异 |
| `scripts/finalize.py` | 复制最终库、状态快照、合并 HTTP/SQLite/journal 轨迹、失败恢复、证据、Markdown 报告、`result.json`（任何情况都写） |
| `scripts/common.py` | JSON/哈希/时间/参数解析/SQLite 连接 |
| `scripts/selfcheck.py` | 本地 Datasette 风格服务 + 合成库端到端自检（含失败模式、回滚、per_op、dry-run、降级） |
| `reference/workflow.md` | 采集/迁移、身份/别名、恢复/回滚、冲突策略表、Datasette 要求、验证与组装 |
| `reference/schemas.md` | `ops_plan`/`checks`/`automation_plan`/`source_registry`/`journal`/`uncertainties` 字段与语义 |
| `reference/datasette_guide.md` | 端点、分页/过滤/CSV/HTML、输出文件、失败类型与处理 |
| `reference/checklist.md` | 写前/操作质量/HTTP/证据诚实/常见错误检查清单 |
| `templates/*` | ops_plan / checks / automation_plan / uncertainties / journal 模板 |
| `examples/synthetic_case/` | 合成输入（`init_db.sql.txt` 建库、3 个来源文本、case/task/ops/checks；明确标注示例） |
| `examples/example_work/`、`examples/example_output/` | 合成运行的中间记录与文本产物（二进制 DB 不随包，`selfcheck` 可复现） |

**关键设计（对应评分点）**：

- **实际效果 40**：真实 SQLite 事务与真实 HTTP；来源登记含 sha256+归属；`merge` 自动按
  `PRAGMA foreign_key_list` 重指子表并写 alias；`restore` 从真实备份回读；`verify_ops` 用
  Agent 编写的真实 SQL 检查目标状态 + 完整性/外键；`finalize` 复制最终库并给出前后 sha256、
  state diff、操作 summary、验证结果。
- **使用增益 25**：一个 `fetch` 同时完成分页 JSON + 过滤 + CSV + HTML 并记录每页 hash；
  一个 `ops_plan` 批量事务执行（dry-run→atomic→verify→finalize）；来源哈希/归属、状态快照、
  轨迹、失败恢复、证据、契约结果全部脚本生成，Agent 只做判断与计划。
- **创新增益 15**：通用 schema 自适应的 `merge`（外键自动重指 + 模板化 alias + 幂等跳过）、
  `restore`（真实备份回填）、atomic/per_op 双模式与 dry-run、声明式 SQL 检查、HTTP 失败分类
  （timeout/auth/permission/not_found/cross-origin/pagination_loop/schema_change）与每页版本 hash。
- **可靠体验 10**：标准库、无外网；任何输入下 `result.json` 含全部契约字段；缺库/服务不可达
  → 记录 `no_database`/`connection_refused` 并继续能做的工作；401/403 不重试、跨域拒绝、
  分页防循环、schema 变化与 partial 如实标注；未知列/约束冲突回滚并留 before/after。
- **生态贡献 10**：SKILL.md 说明触发/输入/输出/流程/异常/限制；reference 可独立复用；模板与
  合成示例+本地自检可复现；GitHub 公开目录。

**最小调用示例**（合成，非正式案例）：

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/inspect_db.py" --work "$W"
python3 "$SKILL/scripts/source_registry.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/datasette_client.py" probe --base-url "$BASE" --work "$W"
python3 "$SKILL/scripts/datasette_client.py" fetch --base-url "$BASE" --work "$W" \
  --database "$DB" --table "$TABLE" --out "$W/http/$TABLE" --size 50
# 读 state_before.json / fetch_summary.json / records.json → 写 automation_plan.json、ops_plan.json、checks.json
python3 "$SKILL/scripts/apply_ops.py" --work "$W" --dry-run
python3 "$SKILL/scripts/apply_ops.py" --work "$W" --mode atomic
python3 "$SKILL/scripts/verify_ops.py" --work "$W"      # 期望 RESULT: PASS
python3 "$SKILL/scripts/finalize.py" --input "$I" --work "$W" --output "$O"
```

示例输入在 `examples/synthetic_case/`，示意输出在 `examples/example_output/`
（`case_id=SELF-AUTO-01`，**仅为示例**）；复现：
`python3 scripts/selfcheck.py --base /tmp/auto-selfcheck --keep`。

**适用条件**：一份可读 SQLite 目标库（任意 schema，脚本自适应）、组织方本地 Datasette 风格
HTTP 服务（`/db/table.json|.csv|` HTML）、3 份来源文件；`output_contract` 为字段列表或字典。

## 好效果

**本地真实执行证据（合成服务+合成库，不涉及任何隐藏/正式案例）**：

```bash
PYTHONDONTWRITEBYTECODE=1 python3 batch/harbor_sweep/challenge-912f63bd/outputs/scripts/selfcheck.py \
  --base batch/harbor_sweep/challenge-912f63bd/work/selfcheck_tmp --keep
# → RESULT: PASS (73/73 checks)
```

1. **来源登记**：3 个合成来源文本全部登记（sha256、route=text、标题/作者/年份/DOI 启发式
   命中，`count=3`）。
2. **Datasette 抓取**：`probe` 发现数据库 `lib` 与表 `items/collections/creators/
   item_aliases/provenance`；`fetch --size 2` 分页 **3 页/5 行**（服务端强制每页 2 行），
   `columns=6`，CSV 端点 5 行、HTML 含 `<table>`；带 `--filter year__exact=2024` 抓到 2 行且
   全部满足条件；缺失表 `nope` 记为 `not_found` 而非空成功。
3. **失败模式真实触发并记录**：跨域 302 → `cross_origin_redirect`（不跟随）；慢响应 →
   `timeout`；403 → `permission_denied`；404 → `not_found`；全部进 `http_trace.jsonl` 与
   `failure_recovery.json`（`failure_recovery.json` 中保留这些合成测试产生的失败记录）。
4. **事务操作（atomic）**：7 条 op —— insert 新来源、重复 insert 按 `on_conflict: ignore`
   跳过、update（`expected` 命中）、`merge`（`dup-b`→`src-b`，creators 重指 1 行、写入
   alias 行）、delete、restore（从 `state_before.sqlite` 恢复原行）、exec；结果
   `applied=6, skipped=1, committed=true`，`integrity_check=ok`、外键违规 0；`state_diff`
   只显示 `item_aliases` +1（被删后又恢复的行不产生净变化）。
5. **验证**：9 项 PASS（自动完整性/外键 + 7 条自定义 SQL：新来源在、重复行已删、alias 正确、
   creators 计数=2、恢复行存在、无重复 DOI、3 个来源各一行）；重复运行 `verify_ops.py` 结果
   一致；再跑同一 ops 计划幂等（重复 insert 跳过等）。
6. **负例**：atomic 计划中更新 `expected` 不匹配 → `committed=false`、`rolled_back=true`、
   前后 sha256 相同、前面的 insert 未落库；per_op 模式下冲突 update 回滚到 savepoint、后续
   insert 提交（状态 `["conflict","applied"]`）；`--dry-run` 模拟 `applied=1` 但库 sha 不变。
7. **降级路径**：无库 + 服务 `127.0.0.1:1` → `finalize` 仍产出 `status=partial/failed` 的
   `result.json`（契约字段齐全），`failure_recovery.json` 含 `no_database` 与
   `connection_refused`，`uncertainties.json` 含 SQLite 缺失；只有 `task.md` 时用 `UNKNOWN`
   + 默认契约继续，`result.json` 字段齐全、状态 `failed`。
8. **组装**：`result.json` 9 个契约字段全部存在且映射到真实文件（`workflow_result.json`、
   `operation_trace.jsonl`、`failure_recovery.json`、`evidence_map.json`、
   `uncertainties.json`、`verification.json`、`workflow_state.sqlite`）；轨迹步骤连续
   `step_order=1..N`，同时含 `http` 与 `sqlite` 阶段与 before/after；`evidence_map` 含 3 个
   来源 sha256/归属、全部 HTTP 请求 hash、SQL 前后值与验证查询。
9. **确定性**：脚本无随机、无外网；同一输入重复运行得到相同的结构、计数与检查结果（时间戳/
   临时端口除外）。

**尚未验证 / 限制（如实说明）**：

- 未在平台 3 个固定隐藏案例上运行，**没有平台分数**；本报告不含任何 benchmark 分数；
- 未做本地"基础 Agent vs Skill Agent"对照——该对照由平台在固定案例 × 3 次重复产生；
- 隐藏案例的 SQLite schema、表名、服务端口和任务目标未知：操作计划/检查 SQL 需 Agent 按
  `state_before.json` 与 HTTP 数据编写；脚本只执行显式操作，不理解业务语义；
- `merge` 只自动重指声明了外键的子表，未声明外键的关联表必须在 `refs` 显式给出（SKILL 与
  reference 已写明）；复合主键按全部主键列匹配；
- HTTP 解析针对 Datasette 常见 JSON/CSV/HTML 形态；完全改版或非 Datasette 的服务会如实记录
  `invalid_json`/`schema_changes`，不会伪造成功；
- 来源归属抽取是启发式（PDF 版式/扫描件可能不准），SKILL 要求用 read 工具核对并修正元数据，
  保留 sha256；
- 自检中的失败模式（跨域/超时/403/404）是刻意注入的合成场景，用于验证记录与恢复逻辑；正式
  案例是否出现同样情况由环境决定。
