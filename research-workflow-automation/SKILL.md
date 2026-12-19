---
name: research-workflow-automation
description: 科研文献库与 Datasette 的受控自动化：先只读勘察本地 SQLite 目标与组织方本地 Datasette 服务，备份后以事务方式执行采集/入库/迁移、身份合并与别名、删除恢复、冲突处理，并按要求完成 HTTP 分页/过滤/CSV/HTML 抓取；每一步记录 URL/页面版本、SQL 前后行、冲突与重试，输出最终数据库副本、可复核操作轨迹、失败恢复记录、来源/证据映射和符合 output_contract 的 result.json。适用于「把这 3 篇文献采进 SQLite 库/合并重复身份/恢复误删记录/处理冲突并回滚」「从本地 Datasette 拉全量分页数据、按条件过滤、导出 CSV/HTML 并留痕」等科研软件与自动化请求。
---

# 科研自动化：完成操作，也保留过程轨迹

在**组织方本地**的 SQLite 目标库和 Datasette HTTP 服务上完成受控操作：采集/迁移来源、
合并重复身份并保留别名、从备份恢复记录、用事务回滚/保存点处理冲突；对 Datasette 做真实
HTTP 分页、过滤、CSV、HTML 抓取。最终交出**目标状态**和**可逐步复核的轨迹**，失败可发现、
可解释、可接管。

本 Skill 不预置案例答案，不伪造数据库状态或网络结果；脚本只依赖 Python 3 标准库，任何输入
（缺库、缺服务、403/404、超时、跨域、字段变化、空材料）下都能产出含 `case_id` 与全部
`output_contract` 字段的 `result.json`。

## 何时使用

- 「把这三篇文献收进 collection X / 迁移到新表」「合并重复的作者/条目身份并保留别名或
  provenance」「恢复被误删的记录 / 从失败操作回滚」「插入/更新时遇到唯一键冲突、版本冲突，
  需要事务地处理」「从本地 Datasette 拉全量数据（分页）、按条件过滤、导出 CSV、保存 HTML」
  「把整个过程记录成可复核的操作轨迹和失败恢复记录」。
- 输入：`/input/case.json`（`case_id`、`task_instruction`、`output_contract`、可能的
  `database_path`/`datasette_url`/目标表名等）、`/input/task.md`、`/input` 下的 SQLite
  目标库、3 份来源文件（PDF/DOCX/TXT/…，含署名/DOI 等归属信息）、其他材料。
- **不适用**：访问公网/外部服务、绕过权限或跨域限制；为通过检查而伪造数据；需要人工登录
  才能完成的操作（停下来记录缺什么权限/凭据）。

## 不可违反的规则

1. **只操作输入给的本地目标**：数据库路径与服务 URL 只来自 `/input` 材料/参数；不调用外部
   网络，不跟随跨域重定向（客户端会拒绝并记录 `cross_origin_redirect`），不假设远程科研空间。
2. **先只读勘察、备份，再写**：任何写入前必须 `inspect_db.py` 成功并生成
   `work/backups/state_before.sqlite`；`apply_ops.py` 每次写前再备份
   `work/backups/before_ops.sqlite`。禁止绕过脚本直接改库。
3. **事务与显式策略**：写操作走 `apply_ops.py`（`BEGIN IMMEDIATE` + 逐操作 SAVEPOINT）。
   默认 `--mode atomic`：任一冲突/失败整笔回滚（目标 sha 不变）；确需并行独立操作才用
   `--mode per_op`（失败操作单独回滚、其余继续，失败必须留痕）。`--dry-run` 先模拟。
4. **冲突不静默**：插入重复用 `conflict_keys` + `on_conflict`（`fail` 记录冲突 / `ignore`
   幂等跳过 / `update` 丰富已有行）；更新/删除用 `expected` 做乐观校验；合并不确定时记
   `conflict`；不覆盖别人的值、不删除未核对的行。所有冲突/失败进 `failure_recovery.json`。
5. **身份合并可解释**：`merge` 只接受各匹配 1 行的 `keep`/`drop`；按 DOI/主键/可解释匹配
   选择保留对象，自动把声明了外键的引用行改指向 keep，必要时用 `refs` 补未声明外键，用
   `alias` 记录被合并身份（`{keep.<col>}`/`{drop.<col>}` 模板）；检查子表计数不变。
6. **恢复用真实备份**：`restore` 从 `state_before.sqlite` 读原行回填/更新，不手填值；整库
   回滚优先重跑备份或核对 `rolled_back`；手工恢复动作写 `journal.jsonl`。
7. **HTTP 要真的做到四项**：分页（跟随 `next_url`/`next`，防循环、`partial` 要标明）、过滤
   （条件在每一页保留、核对返回行）、CSV（真实 `.csv` 端点或注明 fallback）、HTML（保存并
   检查 `<table>`）；每次请求记录 URL/状态/字节/sha256/耗时/重试/失败类型。401/403 停止并
   说明缺权限；404 视为失败；5xx/超时有限重试后如实记录。
8. **三份来源保留归属**：`source_registry.py` 记录每个来源文件的 sha256、提取路线与元数据
   （标题/作者/年份/DOI 等）；启发式不对就改正元数据（**不要改 sha256**）；入库/证据映射
   引用真实 sha256 与文件路径，不编造归属。
9. **目标状态要验证**：按题面目标写 `work/checks.json`（真实 SQL + 明确期望），运行
   `verify_ops.py`；同时看 `integrity_check`、`foreign_key_check`、`state_diff`。检查失败
   不得删检查或改库凑通过；不能验证的写进 uncertainties。
10. **轨迹完整、诚实**：`operation_trace.jsonl` = HTTP 步骤 + SQLite 步骤（含 before/after）
    + journal；`result.json` 的每个 `output_contract` 字段都在；状态只有
    `ok|partial|failed`，由脚本按实情填写，缺库/缺服务/未验证/有未解决失败都要体现。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 目录 | `/skills/weekly-skill`（`SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`、`/input/task.md`、`/input` 下 SQLite 目标、来源文件、其他材料 |
| 工作目录 | `/app/work`（备份、抓取页、ops/checks、中间状态） |
| 输出目录 | `/app/output`（最终库副本、轨迹、失败恢复、证据、`result.json` 等） |
| 预算 | 64 次模型请求、900 秒、每次回复 16384 token；先保交付再改进 |
| 资源限制 | 文本资源 ≤50 个文件、单文件 ≤500KB、总计 ≤2MB、无符号链接；仅 Python 3 标准库 |
| 输出文件 | `workflow_state.sqlite`（或 `db_output_name`）、`workflow_result.json`、`workflow_report.md`、`operation_trace.jsonl/.md`、`failure_recovery.json`、`evidence_map.json`、`uncertainties.json`、`verification.json`、`state_after.json`、`result.json` |
| 状态 | `ok`（有目标状态且验证 PASS）｜`partial`（有部分产物或验证失败）｜`failed`（无库且无成功抓取）——由 `finalize.py` 填写 |

唯一必需工具：`python3`（标准库含 `sqlite3`/`urllib`/`zipfile`/`zlib`）。不要 `pip install`，
不要依赖 `sqlite3`/`curl` 命令行（仅作可选 `pdftotext` 抽取来源文本）。

## 工作流（按顺序；命令可直接复制）

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
```

### Step 0 — 环境与输入侦察

```bash
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
```

记下 `CASE_ID`、`OUTPUT_CONTRACT`、`DB_CANDIDATES`、`URLS`、`MATERIALS`。用 read 工具完整读
`$I/task.md` 与 `$W/case.json`；题面的目标状态、要执行的操作用词（collect/migrate/identity/
alias/restore/recover/conflict；pagination/filter/CSV/HTML）是任务清单，逐项落实。
`discover_input.py` 会按 SQLite 魔数、扩展名、`case.json` 字段与 `task.md` 路径提示找库，
并收集所有 `http(s)://` URL；服务 URL 通常就在其中（本地地址）。

### Step 1 — 只读检查数据库 + 备份 + 快照

```bash
python3 "$SKILL/scripts/inspect_db.py" --work "$W"
```

输出与 `$W/state_before.json`：`DB`、sha256、`integrity`、各表行数/列/主键/外键/触发器、
`CANDIDATE_TABLES`，并生成 `$W/backups/state_before.sqlite`。重点看：

- 哪些是文献记录表、collection/成员表、作者/creator 表、alias/identity 表、
  provenance/来源表、tags/notes 等；外键方向（谁引用谁）决定 merge 与迁移顺序；
- 主键/唯一约束/触发器（触发器可能在插入/删除时改别的表，计划要覆盖其影响）；
- `sqlite_sequence`、AUTOINCREMENT、视图等；当前行值与 `NULL` 情况。

**不要在这一步写库。**

### Step 2 — 来源登记（3 份来源的归属）

```bash
python3 "$SKILL/scripts/source_registry.py" --input "$I" --work "$W"
```

输出 `$W/source_registry.json`：每个来源文件的 `path/sha256/size/route/text_head/metadata/
attribution`。若标题/作者/年份/DOI 启发式不准确（扫描版 PDF、格式特殊），用 read 工具看
来源原文并在 `source_registry.json` 中改正 `metadata`/`attribution`（**保持 sha256 不变**）。
如果来源里有题面提到的 identifier（DOI/arXiv/ISBN），记下来供入库与验证用。

### Step 3 — 探测并抓取本地 Datasette（HTTP 四项）

```bash
python3 "$SKILL/scripts/datasette_client.py" probe --base-url "$BASE" --work "$W"
python3 "$SKILL/scripts/datasette_client.py" fetch --base-url "$BASE" --work "$W" \
  --database "$DB" --table "$TABLE" --out "$W/http/$TABLE" --size 50 --max-pages 50
```

- `probe`：根页面、数据库/表清单、`/-/versions.json` → `$W/datasette_probe.json`。
- `fetch`：JSON 分页全量（跟随 `next_url`/`next`，防循环）；输出 `records.json`、
  `raw/page_NNN.json`、`table.csv`、`page_001.html`、`fetch_summary.json`；请求记录进
  `$W/http_trace.jsonl` 与 `$W/http_fetches.json`。
- **过滤**：按题面要求再跑一次带过滤的抓取，例如
  `--filter "collection_id__exact=1"` 或 `--filter "doi__contains=10.xxxx"` 或
  `--filter "q=keyword"`；核对返回行满足条件、`filters` 保留在 summary 中。
- 结果看：`pages`（≥2 表示确实分页）、`rows`、`columns`、`partial`、`schema_changes`、
  `failures`、`csv.ok/rows`、`html.ok/has_table`。CSV 支持 `--no-csv`/`--no-html` 跳过。
- 对照 HTTP 行与 SQLite 现状（按 DOI/key/标题）：差异就是迁移/合并/恢复要做或要修的地方；
  把判断写进 `work/automation_plan.json`。如果服务不可达/403/404/超时/跨域：不要重试到
  超时耗尽；记录 `failure_recovery.json`（自动）与 `uncertainties.json`，继续本地库操作。

### Step 4 — 写计划与操作清单

1. `$W/automation_plan.json`（建议；模板 `templates/automation_plan.template.json`）：目标、
   目标表/集合、三份来源的落点、要合并的 keep/drop、要恢复的记录、冲突策略、HTTP 要求、
   `db_output_name`（题面要求特定数据库文件名时）。
2. `$W/ops_plan.json`（模板 `templates/ops_plan.template.json`；字段与语义见
   `reference/schemas.md` 与 `reference/workflow.md`）：
   - **采集/入库**：`insert` 带 `conflict_keys`（key/doi）与 `on_conflict`；需要 provenance
     就往对应表 `insert` 来源文件 + sha256；目标 collection 已存在则直接用其 id/key。
   - **迁移**：新表/新集合 `insert`，`update` 旧行字段或集合外键，按题面决定是否删除旧行；
     可加 `provenance`/`exec` 记录迁移；未知列会直接报错，按 schema 改计划。
   - **身份/别名**：`merge` keep/drop；`alias.table` + `values` 写入别名/合并理由；核对
     creators/tags/provenance 等子表计数；不确定哪条是 canonical 时先看 HTTP 与字段完整度。
   - **删除/恢复**：`delete`（`on_no_match: skip` 幂等）后 `restore` 从 `state_before.sqlite`
     回填；`restore` 可指向其他备份 `from_backup`。
   - **冲突**：预期无冲突用 `atomic`；明确要做"部分成功+部分回滚"时用 `per_op` 并在计划里
     说明；对已有行做幂等重跑用 `ignore`/`update` 与 `on_no_match: skip`。
   - **备选**：`exec` 原始 SQL 仅用于必要且明确的一步，前后要能验证。
3. `$W/checks.json`（模板 `templates/checks.template.json`）：每个题面目标状态一条真实 SQL +
   明确 `expect`（`equals/min/max/in/contains/exists/rows/...`）。建议覆盖：
   - 3 个来源都在目标集合/表中且各出现一次（按 DOI/key 查）；
   - 重复身份已删、别名行存在、子表引用改到 keep（计数守恒）；
   - 被删记录已从备份恢复（值与原备份一致）；
   - 无重复 DOI/唯一键；目标字段值正确；前后行数差与操作一致。
   运行前先用 `sqlite3`/Python 查询核对每条 SQL 语法与当前值，避免把期望写错。

### Step 5 — 执行（先 dry-run、再正式）

```bash
# 1) 模拟：执行后回滚，看每条 op 的 before/after/错误
python3 "$SKILL/scripts/apply_ops.py" --work "$W" --dry-run
# 2) 正式（默认 atomic；独立操作可用 --mode per_op）
python3 "$SKILL/scripts/apply_ops.py" --work "$W" --mode atomic
```

看 `$W/ops_trace.json`：`committed`、`rolled_back`、`summary`、每条 op 的 `status`
（`applied|updated_duplicate|restored|merged|skipped_duplicate|skipped_no_match|conflict|failed|
rolled_back`）、`before/after`、`error`、`state.integrity_check`、
`state.foreign_key_violations`、`before_sha256/after_sha256`。

- 冲突/失败：先读 `error`（unknown column / expected mismatch / UNIQUE / FK），回 Step 1/3 用
  `SELECT` 或 HTTP 数据核对真实值，改计划再跑；不要用 `exec` 绕过约束硬改。
- atomic 回滚后目标应完全不变（`changed:false`/sha 相同）；若计划里有预期内的冲突并希望保留
  其它操作，改成 `per_op` 或把冲突 op 改成幂等策略（`ignore`/`update`/`skip`）。
- 同一计划再跑一遍确认幂等（跳过或更新，不产生重复行/不报错）。

### Step 6 — 验证

```bash
python3 "$SKILL/scripts/verify_ops.py" --work "$W"
```

必须 `RESULT: PASS`（自动检查 `integrity_check`、`foreign_key_check` + `checks.json`）。
失败时看 `$W/verification.json` 的 actual/error → 回查数据库/HTTP → 修计划并重跑
`apply_ops`（必要时 `--mode per_op` 或先恢复再重做）。**不要删除失败的 check 或改库凑数**；
若某检查因输入缺失无法满足，保留它并在 `uncertainties.json` 说明，状态如实为 `partial`。

### Step 7 — 组装交付（任何情况下都跑）

```bash
python3 "$SKILL/scripts/finalize.py" --input "$I" --work "$W" --output "$O"
```

输出 `RESULT: PASS status=ok`（或 `PARTIAL`/`FAIL` + `LIMIT` 行）。检查 `$O`：

- `$O/result.json`：`case_id` + 全部 `output_contract` 字段（`workflow_result`、
  `operation_trace`、`failure_recovery`、`evidence_map`、`uncertainties`、`verification`、
  `database` 等自动映射到文件；未知字段用 `work/<field>.md|json` 或
  `work/contract_values.json`）；
- `$O/workflow_state.sqlite`（或 `db_output_name`）是执行后的目标库；`state_after.json`、
  `workflow_result.json`、`workflow_report.md`、`operation_trace.jsonl/.md`、
  `failure_recovery.json`、`evidence_map.json`、`uncertainties.json`、`verification.json`；
- 题面要求特定文件名/字段时，在 `automation_plan.json` 设 `db_output_name` 或写
  `work/<field>.*`；未知契约字段没有产物时脚本写 stub 并记入 `limitations`。

### 异常与降级（任何情况都要产出 result.json）

| 情况 | 处置 |
|---|---|
| 找不到 SQLite/库损坏/被锁 | `inspect_db.py` 如实记录 `error`；`apply_ops` 写空 ops_trace 继续；仍做来源登记/HTTP 抓取；`finalize` 输出 `partial`/`failed` 含全部契约字段，limitations 写明 |
| 服务不可达/超时/连接拒绝 | 客户端有限重试后记 `connection_refused`/`timeout`；不空等；继续本地 DB 操作；`failure_recovery`/`uncertainties` 记录 |
| 401/403 | 停止该端点，记 `auth_required`/`permission_denied`；在 uncertainties 写缺什么权限/凭据；不做越权尝试 |
| 404/表名不对 | 用 `probe` 重新确认数据库/表名；失败请求保留在 trace；更正后重新 `fetch` |
| 跨域重定向 | 客户端拒绝并记 `cross_origin_redirect`（含 Location）；不访问其他 origin；报告需要组织方修复 |
| 分页循环/schema change/partial | 记录 `pagination_loop`/`schema_changes`/`partial:true`；加 uncertainty；不把部分数据当完整 |
| 写冲突/UNIQUE/FK | 按 `error` 查真实行 → 改 `where/expected/conflict_keys` 或先 merge/repair 依赖；atomic 回滚后库不变；必要时 per_op 恢复 |
| 库结构与题面假设不符 | 以实际 `PRAGMA table_info`/HTTP columns 为准；在 `automation_plan` 记录映射；无法映射的项作为 uncertainty，不虚构表/列 |
| 计划执行到一半失败 | atomic 整笔回滚后重做；per_op 查看失败 op 的 savepoint 回滚与已提交操作，用 `restore`/新 op 修复后再 verify |
| 来源文件解析失败 | `source_registry` 仍记 sha256 + 元数据缺失；用 read 工具/其他工具读原文；无法归属则 uncertainties；不编造作者/年份/DOI |
| 预算/时间将尽 | 先跑完 `finalize.py` 保证 `result.json` + 轨迹 + 失败恢复落盘（`partial` 如实），有余量再修 ops/verify |
| 脚本异常 | 把异常写入 `journal.jsonl`/uncertainties；用已有 work 文件跑 `finalize.py`，不删已有产物；不编造数据库状态 |

### 效率建议（64 请求 / 900 秒内）

1. Step 0–3 各脚本各跑一次（`probe`/`fetch` 视表数量，通常 2–3 个表）；一个 `fetch` 同时拿
   到分页 JSON + CSV + HTML，不用逐页手工请求。
2. 先写 `automation_plan`/`ops_plan`/`checks` 各一次；`apply_ops --dry-run` 一次；正式
   `apply_ops` 1–2 次；`verify_ops` 1–2 次；`finalize` 一次。
3. 不要逐条手写 HTTP 或手抄数据库行；用脚本输出做决策。
4. 报告、轨迹、证据全部由 `finalize.py` 生成；不要手写 `result.json`。
5. 剩余请求用于复核 checks 是否覆盖题面每个目标（参考 `reference/checklist.md`）。

## 本地自检

```bash
python3 "$SKILL/scripts/selfcheck.py" --base /tmp/auto-selfcheck --keep
```

启动一个本地 Datasette 风格 HTTP 服务（分页 JSON、过滤、CSV、HTML、403/404、慢响应、跨域
重定向）并配一个合成 SQLite 文献库：跑通探测→抓取（分页/过滤/CSV/HTML）→来源登记→
insert/upsert/merge/alias/delete/restore/update/exec → 验证 → 组装；并测试原子回滚、per_op
恢复、dry-run、缺库+服务不可达、仅 task.md 的降级路径。预期
`RESULT: PASS (73/73 checks)`（以实际输出为准）。

## 文件分工

| 路径 | 作用 |
|---|---|
| `scripts/probe_env.py` | Python/sqlite3/urllib 与可选工具探测 |
| `scripts/discover_input.py` | 识别 `case_id`、`output_contract`、SQLite 候选、URL、材料 |
| `scripts/dbutil.py` | SQLite 只读快照/备份/表信息/外键/主键/内容指纹 |
| `scripts/inspect_db.py` | 只读检查目标库 + 一致性备份 + `state_before.json` |
| `scripts/source_registry.py` | 来源文件 sha256 + 提取路线 + 元数据/归属（启发式，可修正） |
| `scripts/datasette_client.py` | HTTP 探测/分页/过滤/CSV/HTML + 请求轨迹 + 失败分类 + 跨域拒绝 |
| `scripts/apply_ops.py` | 事务化操作：insert/upsert/update/delete/merge/alias/restore/exec；atomic/per_op/dry-run |
| `scripts/verify_ops.py` | 完整性/外键 + 任务 SQL 检查 + 前后状态差异 |
| `scripts/finalize.py` | 合并轨迹、失败恢复、证据、状态、`result.json`（任何情况都写） |
| `scripts/common.py` | JSON/哈希/时间/参数解析/SQLite 连接等共用函数 |
| `scripts/selfcheck.py` | 本地合成服务 + 数据库端到端自检（含负例与降级） |
| `reference/workflow.md` | 采集/迁移/身份/别名/恢复/冲突/Datasette 的模式、冲突策略表、常见错误 |
| `reference/schemas.md` | `ops_plan`/`checks`/`automation_plan`/`journal` 等字段与语义 |
| `reference/datasette_guide.md` | Datasette 端点、分页/过滤/CSV/HTML、失败类型与处理 |
| `reference/checklist.md` | 写前/写后/交付前检查清单与常见错误 |
| `templates/*` | ops_plan / checks / automation_plan / uncertainties / journal 模板 |
| `examples/synthetic_case/` | 合成输入（`init_db.sql.txt`、3 个来源文本、case/task；`selfcheck` 会建库） |
| `examples/example_output/` | 合成案例示意输出（文本产物；SQLite 副本为二进制，用 `selfcheck` 复现） |

## 限制

- 计划由 Agent 依据真实 schema/HTTP 数据编写；`apply_ops` 只执行显式操作，不理解业务语义。
- `merge` 自动改指向声明了外键的子表，未声明外键的关联表需在 `refs` 显式给出；多主键表按
  全部主键列匹配。
- HTTP 解析按 Datasette 的 JSON/CSV/HTML 常见形态；完全改版的 API 会记录 `invalid_json`/
  `schema_changes`，需要按实际响应调整表名/参数或手工核对（不伪造成功）。
- SQL 检查的期望由 Agent 编写；写错期望会被验证如实判 FAIL，不会自动放宽。
- 不联网访问外部服务；不做人工登录；不提供外部凭据；不验证来源文献的外部真实性。
- 未在隐藏案例上运行；不报告任何平台分数。
