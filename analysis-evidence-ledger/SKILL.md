---
name: analysis-evidence-ledger
description: 科研数据分析的“结果 + 计算依据”可复核工作流。用于对 CSV/TSV/JSON/SQLite 表格数据做清洗、描述统计、相关/组间比较/回归、只读 SQL 查询和确定性 SVG 画图，并交付带来源哈希、清洗规则日志、复算脚本与诚实异常说明的 result.json。当任务要求给出结果也保留计算依据、复算主要数字或记录缺失/异常处理时使用；不适用于文献检索、论文审查或纯写作。
---

# analysis-evidence-ledger — 科研数据分析：给出结果，也保留计算依据

版本 **1.0.0**。运行环境：Python 3.9+ 标准库（无第三方依赖；`numpy/pandas/scipy/matplotlib` 可用时不依赖它们）。
入口：本文件；脚本在 `scripts/`；规则/清单在 `reference/`；模板在 `templates/`；合成示例在 `examples/`。

## 0. 何时触发 / 不触发

**触发**（任一即可）：
- 输入是 `/input/case.json` + `/input/task.md` + 数据文件（CSV/TSV/JSON/SQLite），要求清洗、统计、检验、回归、SQL 查询、画图并交付可复核结果；
- 用户说「帮我分析这份数据」「复算这个指标」「保留计算依据」「图表要能复现」「解释缺失/异常怎么处理」；
- 任务评分含「可核验性 / 可复现 / 异常说明 / 原始快照」。

**不触发**：文献检索/筛选、论文写作/审查、纯表格排版、没有数据文件的纯概念问答（直接回答即可）。

## 1. 运行契约（先读，后动手）

| 项 | 约定 |
|---|---|
| 原始输入 | `/input/case.json`、`/input/task.md` 及数据/字典/说明文件；**只读，绝不修改/覆盖** |
| 工作区 | `/app/work`（计划、临时文件、`result_fields.json`） |
| 最终产物 | `/app/output`（`result.json` + 表/图/日志；**必须包含 `case_id` 和 `output_contract` 的全部字段**） |
| 预算 | 64 次模型请求、900 秒；**先保存最小可用产物，再增量改进** |
| Skill 资源 | 仅文本文件（本包全部为 .md/.py/.json/.csv/.sql/.txt/.svg） |
| 事实原则 | 数字只能来自实际读取/计算；不编造数据、不虚构工具状态、缺失就写缺失 |

**契约优先**：`case.json` 里的 `output_contract` 是权威字段表，`task.md` 是任务说明；二者冲突时以 `task.md` 的任务要求 + `output_contract` 字段名为准，并在 `result.json` 的 `status_note`/`uncertainty` 里说明。

## 2. 工作流（Step 0–6）

```bash
SKILL=/skills/weekly-skill; I=/input; W=/app/work; O=/app/output
mkdir -p "$W" "$O"
python3 "$SKILL/scripts/discover.py" --input "$I" --output "$O"
python3 "$SKILL/scripts/profile.py"  --input "$I" --out "$W/profile.json"
# 读 profile.json / task.md / 数据字典 → 写 $W/analysis_plan.json（模板见 templates/）
python3 "$SKILL/scripts/analyze.py"  --plan "$W/analysis_plan.json" --input "$I" --out "$O"
# 读 $O/stats.json、$O/tables/*、$O/figures/*、$O/checks.json → 写 $W/result_fields.json
python3 "$SKILL/scripts/finalize.py" --input "$I" --work "$W" --output "$O"
python3 "$SKILL/scripts/selfcheck.py" --work /tmp/da-selfcheck   # 可选：验证 Skill 自身
```

### Step 0 — 盘点与读契约（`discover.py`）
- 列出所有输入文件（路径/字节/sha256/类型）、`case_id`、`output_contract` 原始结构与字段名，写 `$O/input_manifest.json`；
- 打印 `contract_fields`（例如 `cleaning_summary`、`descriptive_statistics`…）。**把这些字段抄进 `$W/result_fields.json` 的待填清单**；
- 读 `task.md`：找出必须回答的问题、要求的统计口径、指定的字段/单位/图表、必须保留的证据；读数据字典/说明文档，**不要按文件名猜列含义**。
- 若 `case.json` 实际文件名不同，`discover.py` 会自动取 input 下第一个 JSON；若没有 `case.json`，`case_id` 从 task.md 标题取并写进 `result_fields.json`。

### Step 1 — 画像（`profile.py`）
逐表输出：行数/列数、列类型（numeric/text/date）、每列缺失数、唯一值数、数值汇总（n/mean/sd/min/q1/median/q3/max）、IQR 异常点计数与行号、负值/零值数、常数列、重复行数、类别 Top 值；SQLite 表结构与行数；文本材料清单。**把画像中每个缺失/重复/异常/常数列当作必须显式处理的决策点**（写进清洗规则或 `uncertainty`）。

### Step 2 — 写分析计划（`$W/analysis_plan.json`）
把「任务要求」逐条映射成 step id；每个 step 有 `id`、`type`、`dataset`、`description`（为什么这样做）与参数。可用类型：

| type | 作用 | 关键参数 |
|---|---|---|
| `clean` | 显式清洗（不改原始文件） | `rules`: `drop_duplicates` / `drop_columns` / `rename` / `drop_missing` / `fill_missing` / `replace` / `filter`(`cmp`: eq/ne/lt/le/gt/ge/in/not_null) / `coerce_numeric` / `clip`；`save` 默认 true → `clean/<dataset>.csv` |
| `describe` | 描述统计（可分组） | `columns`, `groupby`, `include` |
| `correlation` | Pearson / Spearman + 逐对 n、t、p | `columns`, `method`: `pearson`(默认)/`spearman` |
| `compare` | 两组 t 检验 / Mann-Whitney / χ²；多组 ANOVA / Kruskal-Wallis | `value`, `by`, `method`: `welch_t`(默认)/`student_t`/`mann_whitney`/`chi_square` |
| `regression` | OLS 多元线性回归 | `y`, `x`: [列名], `intercept` 默认 true |
| `sql` | 只读 SQLite 查询（自动拒绝写/DDL/多语句） | `db`, `query`, `params`, `limit` |
| `plot` | 确定性 SVG 文本图 | `kind`: `hist`/`bar`/`scatter`/`box`/`line`, `x`, `y`, `groupby`/`by`, `title`, `xlabel`, `ylabel`, `bins` |

规则：
- **只放真正执行了的步骤**；计划中没有的步骤，不要在报告里写出它的数字。
- 清洗规则逐条给理由；`drop_missing` / `fill_missing` 必须写明列与处理方式，并在 `result_fields.json` 的 `cleaning_summary` 里保留**每步前后行数与被删/被填数量**；
- 缺失值处理口径三选一并写明：完整病例（`drop_missing`）/ 可用病例（按列 `n_non_missing`）/ 显式填补（`fill_missing` + 方法）。不同列可不同，但报告要说明；
- 异常值用可复算判据（IQR 1.5×、边界、`clip`），只标记不私自删；确需排除时用 `filter` 并记 `rows_removed`；
- 组间比较先看 `profile.json` 的组样本量与缺失；两组用 Welch t（方差不齐更稳），非正态/有序/小样本用 Mann-Whitney，分类列用 χ²；多组用 ANOVA（或 Kruskal-Wallis）；
- 回归报告系数（含截距）、SE、t、p、R²、调整 R²、n、残差摘要；共线性导致奇异矩阵会直接报错，不要改用其它数字顶替；
- 图表必须从同一数据集生成；标题/轴标签带单位与样本量（脚本在页脚写 n 与数据源 sha256）；变量名即轴名时注意在 `xlabel`/`ylabel` 补充单位；
- 任何「相关 ≠ 因果」「观测数据」「组间差值 CI」边界写进 `findings` 与 `uncertainty`。

### Step 3 — 执行与检查（`analyze.py`）
- 输出：`stats.json`（所有 step 结果 + 数据集来源/加载行数/最终行数 + 状态）、`analysis_log.json`（每步参数/输入 sha/写出文件/错误）、`checks.json`、`tables/<id>.csv+json`、`clean/<dataset>.csv`、`figures/<id>.svg`；
- 退出码：0 成功或部分成功；`--strict` 时有 step 失败返回 4。**任何 step 失败都会把 `stats.json.status` 置为 `partial`，并在 `errors` 里记录原因**；
- 执行后先看 `stats.json.errors` 与 `checks.json`：出错就修计划或输入并重跑，**不要用旧结果冒充**；修不了就在 `result_fields.json` 的 `findings`/`uncertainty`/`status` 里如实写 partial 与原因。

### Step 4 — 解读并写 `$W/result_fields.json`
- 结构：`{ "<contract_field>": <值>, ..., "findings": [...], "status": "complete|partial|failed" }`；
- 每个契约字段的值必须**指向实际产物**（step id / 表文件名 / 图文件名 / 数字），不要只写泛泛方法描述；
- `findings` 每条含：结论、支撑的 step id、关键数字、适用范围、不确定性；避免超出证据的因果/推广表述；
- `uncertainty`（可选，或写在 `$W/uncertainty.json`）：缺失、异常点、口径选择、未做/未验证项、数据版本/来源疑问；
- `change_records` 可写 `$W/change_records.json`；不写时 `finalize.py` 自动从 `analysis_log.json` 的 clean 步骤生成；
- 若任务要求 `report.md` / `summary` 等文本字段：在 `$O/report.md` 写报告（数字只从 `stats.json`/`tables/` 取），并把相对路径写进对应契约字段。

### Step 5 — 组装与门禁（`finalize.py`）
- 生成 `$O/result.json`：`case_id`、`status`、**全部 `output_contract` 字段**（顺序与契约一致），外加 `artifacts`（输出文件+bytes+sha256）、`sources`（输入清单+sha256）、`uncertainty`、`change_records`、`missing_contract_fields`、`warnings`；
- 同时写 `$O/validation.json`（`gate: PASS/FAIL` 与逐项检查）；缺字段会 FAIL 并返回 1——补 `result_fields.json` 后重跑，**不要用 `--allow-missing` 冒充完成**（仅当隐藏字段确实无法从材料得到且需保留 partial 证据时才用，并在 `status_note` 写明）；
- 若 `stats.json` 有错误而 `status` 写成 `complete`，脚本自动降级为 `partial` 并记 warning——这是诚实状态，不要绕过。

### Step 6 — 交付前自检（30 秒清单）
1. `result.json` 有 `case_id`、`status`、契约字段一个不漏；
2. `stats.json` 无未处理错误；`checks.json.all_ok == true`；
3. 每个结论数字都能在 `tables/*.csv|json` / `stats.json` 找到；报告里的数字与产物一致；
4. 缺失/异常/清洗有记录；未做项在 `uncertainty` 里明说；
5. 图 SVG 可打开且含 n/来源；`analysis_plan.json` 与 `analysis_log.json` 已保存（可复算）；
6. 输入文件 sha256 未变（`sources` 与 `input_manifest.json` 一致）。

## 3. 异常处理

| 情况 | 处理 |
|---|---|
| 找不到 `case.json` / `output_contract` | 继续做；`case_id` 从 task.md 取；契约字段从 `task.md` 的「输出要求」表里抄成 `result_fields.json`；`validation.json` 会标 `contract_present=false` |
| 表格格式未知/编码异常 | `profile.py` 记录错误并继续其它表；用 Python 读原始文本确认编码/分隔符后，在 plan 的 datasets 里显式给 `format`/`delimiter` |
| 列为空/全缺失/常数列 | 不进入回归/相关（会报 undefined）；在 `findings`/`uncertainty` 说明 |
| 缺失不是 0 | 缺失 token（空、NA、N/A、NaN、null、none、?、.、-、missing）一律记为缺失，**绝不按 0 参与统计** |
| 主键/编号列 | 前导零或超长数字按文本保留（不转数值）；不要对 ID 做均值 |
| SQL 失败/写操作 | 自动拒绝写/DDL/多语句；只读查询出错时记录错误与原始 SQL，不编造结果；必要时改用 CSV 数据在 Python 里算并注明差异 |
| 分组样本 < 2 / 某组为空 | 不做检验，`test.note` 写明；在结果里如实列出组样本量 |
| 组内方差为 0 / 完全共线 | 统计量 undefined → 报告 `null` + 原因；不要替换成其它数字 |
| 图表无数据/只有一类 | 跳过该图并在 `uncertainty` 记录；不要手绘假图 |
| 脚本报错 | 读 stderr 修正计划/输入后重跑；保留 `stats.json.errors` 与 `analysis_log.json` 作为证据 |
| 时间不够 | 先写 `result_fields.json` 跑 `finalize.py` 保存 partial（`status: "partial"` + 未做项），再继续改进 |

## 4. 最小调用示例（合成示例，非正式案例）

`examples/synthetic_case/input/` 含 `measurements.csv`（38 行合成数据，y=2x+1，含重复/缺失/待排除行）、
`schema.sql.txt`、`case.json`、`task.md`、`data_dictionary.md`；`examples/example_output/` 是该输入的
示意产物（**示例，不是正式案例答案**）。完整复现：

```bash
python3 scripts/selfcheck.py --work /tmp/da-selfcheck
```

自检会真实执行 `discover → profile → analyze → finalize` 并断言：清洗后 30 行（去重 3 / 去缺失 4 / 过滤 1）、
y 均值 32、x-y 相关 r=1、Welch 检验 diff=-30 且 p<1e-6、回归截距 1/斜率 2/R²=1、SQL 分组行数 3、
4 张 SVG、同输入两次运行的 `stats.json` 字节相同、缺字段 finalize 退出 1、写 SQL 被拒且数据库未变。

## 5. 限制与边界
- 只做确定性表格分析；不做因果推断、抽样加权、复杂调查设计、生存分析、混合模型、多重插补、贝叶斯；若任务要求这些，用现有材料给出可复算的描述性/探索性结果，并在 `uncertainty` 说明未做的部分；
- 不做 Excel（.xlsx）直接解析（环境有 pandas/openpyxl 时可由 Agent 先转为 CSV 再用本流程，转出文件哈希写入 `sources`）；
- 不做扫描件/PDF 表格提取（交给 harness 的 PDF 工具，提取后再走本流程并标注来源）；
- 不读取/修改输入目录以外的个人文件；不联网；不预置任何隐藏案例答案；
- `stats.json` 中 p 值由本包实现的 t/F/χ² 尾概率计算（与常见统计软件在常规精度一致；极端尾或 df<1 可能返回 null，已在字段中显式标出）。
- 参考：`reference/analysis_rules.md`（口径/检验选择/清洗规则）、`reference/output_contract.md`（字段映射与 result 结构）、`reference/quality_checklist.md`（交付门禁）。
