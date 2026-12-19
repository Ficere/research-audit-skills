---
name: research-database-query-analysis
description: 对科研数据库做可复核的查询与分析：先读数据字典/字段语义/约束，把 SQLite/CSV 数据装入带哈希的只读快照；生成字段画像、连接候选（重叠/基数/fan-out 风险）与字段解释；编写并在只读连接上执行 SQL（写操作拒绝、报错可定位与修复、行数膨胀警告）；按显式规则清洗（去重/缺失/异常/类型转换）并留痕；计算描述统计、分组统计、Pearson 相关、OLS 回归、单因素 ANOVA、卡方独立性与假设检查；按数据形状选择并生成 SVG 图表；对任务问题给出带可解析证据的答案，交付 result.json、analysis_results.json、cleaned_data.csv、summary_statistics.csv、quality_report.json、query_results.json、sql_queries.sql、charts、data_dictionary.json、evidence.json、report.md。适用于「查询这个数据库」「统计/分组/相关/回归/检验」「哪些字段/表能连接」「缺失、重复、异常值怎么处理」「跑 SQL/修 SQL」「数据字典/字段解释」「画图并给结论」等请求。
---

# 科研数据库查询与分析：给出结果，也保留计算依据

**一句话**：在授权数据快照上，先读字典→再查→再清洗/统计/检验→再给带证据的答案；每一步
（SQL、清洗规则、图、统计、哈希）都可被他人复跑与核对；缺失、异常、失败和不确定如实说明。

## 何时使用

触发（中/英）：
- 「查询这个数据库/表」「SQL 怎么写/为什么报错」「按组统计/求均值/计数/排序」
- 「字段是什么意思/数据字典/单位和编码」「两个表怎么连接，会不会重复计数」
- 「缺失值/重复记录/异常值怎么处理」「清洗后数据给一份」
- 「做个回归/相关/ANOVA/卡方」「统计假设检查」「画图/选什么图」
- 「回答这些问题并给出依据」「数据快照版本/复现」
- "query and analyse a research database", "SQL over SQLite", "data quality report"

输入（运行时）：
- `/input/case.json`：`case_id`、`questions`/`tasks`、`table`/`target`/`features`/`group_by` 提示、
  `data_dictionary`/`codebook`、`output_contract`；
- `/input/task.md`；
- 数据库文件（`.sqlite`/`.db`/`.sqlite3`）与 `.csv`/`.tsv` 附表；
- 文档（md/txt/pdf/docx）中的字典/协议/说明。

**不适用**：修改/写入原数据库；编造缺失数据；把相关当因果；替用户做伦理/合规/临床决策；
未提供数据时“根据常识”生成数字。

## 不可违反的规则

1. **只读**：只查工作快照（`mode=ro` + `PRAGMA query_only=ON`）；写/DDL 一律拒绝并记录
   `rejected`；原 `/input` 数据不改写。
2. **先读字典与约束**：启动后先看 `schema.md`、`field_dictionary.md`、`data_dictionary.json`、
   `case.json` 的字段含义/单位/取值约束；字典未说明的列标“按数据推断”，不编造含义。
3. **可执行、可复算**：答案用可执行的 SQL 或脚本重算出的统计；不许手填数字。门禁会从
   快照重算行数/缺失/重复、从 `cleaned_data.csv` 重算 n/均值/标准差/中位数。
4. **连接正确**：JOIN 前看 `join_candidates`（基数/覆盖率/是否唯一）；`1:N`/`N:M` 先聚合 N 侧
   或选 `N:1` 方向；`JOIN ... ON 1=1`/结果行数超过最大被引用表的 JOIN 会记 `fanout_warning`，
   必须在 `query_notes.json` 或 `answers.uncertainties` 解释。
5. **SQL 报错要修或说明**：记下错误与修复建议；修好后用**同一 id**重跑（日志保留失败尝试）；
   确实不能修的，在 `query_notes.json` 或 `answers.uncertainties` 解释原因与影响。
6. **清洗留痕**：默认只报告缺失/异常/重复；要删/填/截断必须在 `analysis_plan.json` 写明确
   策略；每步写入 `cleaning_rules`（规则/影响行数/列/填充值/截断边界）；行数对账
   `n_raw - removed_duplicates - removed_missing = n_cleaned` 必须平衡；**绝不静默修改数据**。
7. **统计诚实**：只报引擎算出的值；报告"显著"要给统计量/p 值/效应量；相关不等于因果；
   非随机样本不称随机抽样；未做的残差诊断/多重比较校正在 limitations 写明；检验前提
   （样本量、偏度/峰度、方差齐性、共线性、独立性不可判定）写入 `tests.assumptions`。
8. **字段与图表**：每个主表列都有字段解释（文档说明或数据推断）；图表按数据形状选，
   每张图有 `rationale` 与变量/点数；类别太多（>20）只取 Top20 并在 notes 说明。
9. **答案带证据**：`answers.json` 每个问题恰好一条；`evidence` 可解析（query/stat/group/
   test/field/chart/quality/snapshot）；带 `value` 且证据为 stat/group 时须与重算值一致；
   无法回答时如实写“无法判断”并说明缺什么。
10. **异常说明**：缺失、重复、异常值、类型转换失败、键重复、空结果、连接失败、权限不足、
    字段歧义、fan-out、无法解释的结果都必须在 `quality_report.json`/`query_notes.json`/
    `answers.uncertainties`/限制中记录；不掩盖。
11. **只交文本**：输出目录默认全文本/SVG（图用 SVG）；不写凭证/API Key；不预置正式答案。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 目录 | `/skills/weekly-skill`（`SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`、`/input/task.md`、数据库/CSV/文档 |
| 工作目录 | `/app/work`；输出 `/app/output` |
| 预算 | 64 次模型请求、900 秒、每次响应 16384 tokens；先出可交付结果再迭代 |
| 资源限制 | ≤50 文本文件、单文件 ≤500KB、总计 ≤2MB、无符号链接；**仅 Python 3 标准库** |
| 输出 | `result.json`（`case_id` + `result`/`evidence`/`status`/`uncertainties` + 契约字段映射）、`analysis_results.json`、`cleaned_data.csv`、`summary_statistics.csv`、`quality_report.json`、`query_results.json`、`query_log.jsonl`、`sql_queries.sql`、`charts_manifest.json`、`charts/*.svg`、`data_dictionary.json`、`field_dictionary.{json,md}`、`schema.md`、`answers.json`、`evidence.json`、`code_manifest.json`、`reproduce.sh`、`checklist.json`、`report.md`、`validation_results.json`；并按 `output_contract` 复制映射文件 |

## 工作流（Step 0–8）

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/inspect_db.py" --work "$W"
python3 "$SKILL/scripts/plan_analysis.py" --work "$W"
```

**Step 0 — 发现输入**：`discover_input.py` → 读 `work/input_manifest.json`：`case_id`、
`questions`、`db_files`/`data_files`/`doc_files`、`output_contract`（字段→文件名/类型）、
`target_hints`。

**Step 1 — 快照与画像**：`inspect_db.py` → `work/snapshot.sqlite`、`schema.json/schema.md`、
`field_dictionary.json/.md`、`data_dictionary.json`。**先读** `schema.md`（表/列/缺失/不同值/
范围/连接候选/基数）与 `field_dictionary.md`（字段含义/单位/覆盖率）；读 `case.json` 的
`questions` 与 `data_dictionary`。若某列无字典说明，记录“按数据推断”，不猜含义。

**Step 2 — 分析计划**：`plan_analysis.py` → `analysis_plan.draft.json`（表/目标/特征/分组/
默认清洗/自动图表）。对照任务与字典修订并保存 `work/analysis_plan.json`（若沿用草稿，
在 `limitations`/notes 说明）。需要清洗时显式写 `missing_policy`/`outlier_policy` 等。

**Step 3 — 写任务 SQL**：根据每个问题写 `work/queries.json`（唯一 id、用途、只读 SQL）。
用 `schema.md` 的连接候选选连接路径（`N:1`；`1:N` 先聚合）。先跑 `run_queries.py`：
- 看 `query_results.json` 的 `status`/`error`/`suggestion`/`fanout_warning`；
- 失败则修 SQL 并用**同一 id**重跑（日志保留失败尝试）；不能修的写 `work/query_notes.json`；
- `rejected` 是写操作被拒（正常安全行为），在 `query_notes.json` 或 uncertainties 解释。

**Step 4 — 清洗/统计/图表**：`clean_and_stats.py` → `stats_results.json`、`cleaned_data.csv`、
`summary_statistics.csv`、`charts_manifest.json`、`charts/*.svg`。核对：行数对账是否平衡、
清洗规则是否与计划一致、缺失/异常/重复是否报告、回归/ANOVA/卡方是否合理、假设检查是否
列出、图表是否覆盖关键变量。必要时改计划重跑（规则会重新留痕）。

**Step 5 — 写答案**：按 `templates/answers.template.json` 写 `work/answers.json`：
每个 question id 恰好一条；`answer` 直接回答（数字/方向/单位）；`value` 填关键数值；
`evidence` 1–3 条可解析引用（优先 query/stat/group/test）；`uncertainty` 写清洗影响、
缺失、异常值、假设与未覆盖范围；无法回答的如实写。同时写 `work/query_notes.json`
（失败/膨胀查询的说明）。

**Step 6 — 门禁**：`validate_outputs.py --work "$W"`。必须 PASS：快照重算行数/缺失/重复一致、
清洗对账平衡、清洗 CSV 行数与统计重算一致、查询状态合法/写被拒/失败已修复或解释、
答案全覆盖且证据可解析、数值与统计一致、图表文件/理由齐全、字段字典覆盖主表、
报告覆盖缺失/重复/异常/假设/图表/查询/字段/连接、来源哈希一致。按报错修改后重跑。

**Step 7 — 组装**：`assemble_outputs.py --work "$W" --output "$O"`；生成标准文件 +
`output_contract` 映射 + `result.json`（`case_id`、外层字段、契约字段→文件名）。
若门禁未通过只能用 `--allow-invalid` 诚实标注 `partial`，并写明原因（不要绕过）。

**Step 8 — 交付前自检**：对照 `reference/checklist.md`；确认 `/app/output` 只有文本/SVG；
确认每个问题有答案+证据；确认失败/膨胀查询有说明；确认限制与不确定度已写。

## 异常处理

| 情形 | 处置 |
|---|---|
| 无数据库/CSV 源 | `inspect_db` 报错 → `status=failed`，写清缺项；不编数据 |
| xlsx/parquet 解析器缺失 | 记 `schema.errors`；改用 CSV 或提示转换；不假造内容 |
| 表/列名未知 | 看 `schema.md`；用 `field_dictionary` 区分易混字段；不确定时写不确定度 |
| 字段无字典说明 | 标 `inferred_from_data`；只写可观察事实（类型/范围/缺失/不同值）；不编含义 |
| SQL 报错 | 记录错误+建议；修好同 id 重跑；无法修复写 `query_notes.json`/uncertainties |
| 写/DDL 语句 | 只读守卫拒绝（`rejected`）；解释是安全拒绝，不重试执行 |
| JOIN 行数膨胀 | 看 `fanout_warning` 与 `join_candidates`；改为正确连接键/先聚合 N 侧；确属故意交叉计数则在 notes 说明 |
| 空结果 | 保留 `status=ok_empty`；在答案/notes 说明“查询无行”及原因；不编数值 |
| 缺失/异常/重复很多 | 报告全部数量；按任务决定是否清洗（显式策略+留痕）；在 limitations 说明影响 |
| 目标为类别/无目标 | 不做 OLS；用分组统计/卡方/箱线图/条形图；答案解释选型 |
| 数据量很大 | SQL 聚合/分页；统计读全表但只写必要的 CSV；大结果截断并标 `truncated` |
| 微信/公众号“常识”补字段 | 禁止；只以数据字典/文档为准 |
| 权限不足/快照不可读 | `status=partial/failed`；写清权限/文件问题；不绕过 |

## 自检

```bash
python3 /skills/weekly-skill/scripts/selfcheck.py --work /tmp/db-selfcheck
```
合成案例 `SELF-DB-01`（**非隐藏/正式案例**）：SQLite `measurements` 41 行（含 1 行完全重复、
2 个 yield 缺失、1 个 temp 缺失、1 个 150% 异常值）+ `batches` 4 行 + `sites.csv`；
3 个问题；`output_contract` 10 字段。预期 **86/86 checks PASS**：快照/画像（连接候选
measurements→batches N:1）、SQL 错误定位与修复、写拒绝、fan-out 警告、清洗对账 41→40、
OLS/ANOVA/卡方/假设、6 张 SVG 图、答案+证据、门禁 PASS、14 个负例全部被拒。

## 核心参考

- `reference/analysis_workflow.md` — 快照/字典/连接候选/分析计划/SQL/统计/答案/门禁接口（先读）
- `reference/quality_and_stats.md` — 质量检查、清洗规则、统计公式与假设、图表选择
- `reference/output_schema.md` — answers/result/输出文件/契约映射/状态
- `reference/guardrails.md` — 只读、不编造、异常与证据、交付纪律
- `reference/checklist.md` — 评分点对照与交付前检查
- `templates/` — queries / answers / analysis_plan 模板
- `examples/` — 合成案例与示例输出（**示例，非正式案例答案**）
