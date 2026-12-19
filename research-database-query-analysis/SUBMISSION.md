# SUBMISSION — 科研数据库查询与分析：给出结果，也保留计算依据

## 好任务

**真实问题**：科研人员要在授权数据库中稳定完成连接、查询、结果抽取、字段解释与跨表分析。
真正的难点不是写一句 SQL，而是：连接参数/表名字段名对不上；漏写连接条件导致行数膨胀；
把编码型字段当数值直接聚合；缺失值、重复记录、异常值没处理就进入统计；统计结果说不清
口径与假设；交付的表格回查不到原始查询；换个人复跑不出同一结果。现有 AI Agent 的典型
失败正是“跑不通/跑通了不对/对了却不可复核/失败后无法定位”。

**为什么值得做**：数据库分析要进入真实科研流程，必须同时满足三点：查询能在授权快照上
**直接执行**；结果能与独立复算对上（行数、统计、检验）；字段含义与关联路径能被他人
**按记录复核**。本 Skill 把“数据字典接地 → 带哈希的只读快照 → 字段画像与连接候选 →
只读 SQL 执行与错误定位/修复 → 显式清洗留痕 → 描述/分组/相关/回归/ANOVA/卡方与假设检查 →
按数据形状选图 → 带可解析证据的答案 → 硬门禁 → 结构化交付”固化为可重复流程，并由脚本
强制“数字可重算、写操作被拒、失败/膨胀可解释、缺失与限制如实”。

**边界**：不修改/写入原数据库；不编造缺失数据、字段含义、统计数字或未做的检验；
不作因果宣称/伦理裁定；不预置正式案例答案；不声称平台分数或未做对照。

## 好作品

**入口**：`SKILL.md`（合法 `name`/`description` frontmatter；触发词、运行契约、11 条不可
违反规则、Step 0–8 可复制命令、异常处理表、自检命令），加载后可逐步照做。

**文件分工**（≤50 文本文件、单文件 ≤500KB、总计 <0.5MB，仅 Python 3 标准库）：

| 文件 | 作用 |
|---|---|
| `SKILL.md` | 任务、规则、流程、异常、自检 |
| `scripts/probe_env.py` | 环境探测（Python、PDF/OCR 工具、模块） |
| `scripts/discover_input.py` | case_id、questions、DB/CSV/文档清单、`output_contract` 字段→kind/文件名 |
| `scripts/inspect_db.py` | 把 SQLite 表/视图与 CSV 装入 `work/snapshot.sqlite`（记来源+sha256）；逐表逐列画像（缺失/不同值/范围/Top/唯一键/重复组）；连接候选（同名列/`*_id`/声明外键 + 重叠值/覆盖率/基数/fan-out 风险）；字典解析（case.json + 文档 md/csv/json 表格与 `col: desc` 行）→ 每列字段解释与覆盖率 |
| `scripts/plan_analysis.py` | 按 case 提示/数据形状选主表、目标、特征、分组；默认清洗（去重+只报告缺失/异常）；按数据形状选图并写 rationale |
| `scripts/run_queries.py` | 只读执行 `queries.json`（mode=ro + query_only）；写/DDL 预拒绝；SQL 错误 + 最近列/表建议；修好同 id 重跑（日志保留尝试）；JOIN 的 cross/行数膨胀警告；结果 CSV/日志/`all_queries.sql` |
| `scripts/clean_and_stats.py` | 清洗规则引擎（去重/缺失 drop|impute/数值转换/异常 clip_iqr，全部留痕与行数对账）；描述统计、分组统计、Pearson 矩阵、OLS（正规方程+高斯消元+SE/R²/adj-R²）、单因素 ANOVA（F 分布 p 值）、卡方独立性（p 值）、假设检查；6 类 SVG 图 |
| `scripts/statslib.py` | 统计与分布：均值/标准差/分位/偏度/峰度/相关/OLS/ANOVA/卡方 + 不完全 beta/gamma |
| `scripts/charts_svg.py` | 零依赖 SVG：直方图/条形/箱线/散点/热图/折线 |
| `scripts/validate_outputs.py` | 硬门禁：从快照重算行数/缺失/重复；从清洗 CSV 重算 n/均值/标准差/中位数；对账平衡；清洗 CSV 行数；查询状态/写拒绝/失败已修复或解释/fan-out 已解释；答案全覆盖+证据可解析+数值一致；图表文件/理由；字段字典覆盖主表；报告主题覆盖；来源哈希；日志解析 |
| `scripts/assemble_outputs.py` | 生成 19 个标准文件 + 契约映射 + `result.json`（case_id、外层字段、契约字段→文件名） |
| `scripts/selfcheck.py` | 合成案例端到端自检（86 项，含 14 个负例） |
| `reference/*.md` | 流程接口、质量与统计/图表口径、输出契约、防作弊、交付清单 |
| `templates/*.json` | queries / answers / analysis_plan 模板 |
| `examples/` | 合成案例（含 schema/字段字典/计划/查询/答案）与示例输出（报告/统计/质量/图表） |

**关键设计（对应评分点）**：
- **字段解释**：字典（case.json `data_dictionary`/`codebook` + 文档表格/`col: desc`）落到
  每列；无说明的列标 `inferred_from_data`（只写可观察事实）；`dictionary_coverage` 写覆盖率。
- **连接正确**：`join_candidates` 给出重叠值/覆盖率/基数（1:1、1:N、N:1、N:M）与
  `fanout_risk`；例：measurements.batch_id → batches.batch_id 是 N:1（安全）；反向 1:N 提示先聚合。
- **SQL 可执行与自修复**：只读连接；写/DDL 预拒绝；`no such column/table` 给出最近候选；
  失败重试同 id，日志保留；cross join/行数膨胀警告必须解释。
- **清洗留痕**：默认只报告；要删/填/截断必须显式策略，`cleaning_rules` 记录影响行数/列/
  填充值/截断边界；行数对账必须平衡。
- **统计可复算**：门禁从 `cleaned_data.csv` 重算 n/均值/标准差/中位数并与 `summary_stats`
  比较；从快照重算 n/缺失/重复组；检验含 p 值与假设检查（样本量、偏度/峰度、异常值、
  R²、特征共线、独立性不可判定）。
- **图表选择**：按数据形状（数值→直方图；数值×类别→箱线；两数值→散点；多数值→相关热图；
  类别→条形；时间→折线），每图有 rationale/变量/点数；SVG 零依赖。
- **答案与证据**：每个问题一条答案，证据类型可解析（query/stat/group/test/field/chart/
  quality/snapshot），带 `value` 的 stat/group 答案与重算值核对；无法回答如实说明。
- **复现**：快照来源+sha256、`code_manifest.json`（脚本 sha256）、`reproduce.sh`、
  `query_log.jsonl`、`sql_queries.sql`、`evidence.json`、`checklist.json`。
- **异常/限制**：无数据源→failed；缺字典→推断标注；缺表/列/权限/空结果/fan-out/写尝试/
  类型转换失败均记录；未做的残差诊断/多重比较校正/因果推断写入 limitations。

**调用方式（合成示例，非正式案例）**：

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/inspect_db.py" --work "$W"
python3 "$SKILL/scripts/plan_analysis.py" --work "$W"
# 读 schema.md / field_dictionary.md / questions → 写 queries.json、analysis_plan.json
python3 "$SKILL/scripts/run_queries.py" --work "$W"
python3 "$SKILL/scripts/clean_and_stats.py" --work "$W"
# 读 stats_results.json / query_results.json → 写 answers.json、query_notes.json
python3 "$SKILL/scripts/validate_outputs.py" --work "$W"
python3 "$SKILL/scripts/assemble_outputs.py" --work "$W" --output "$O"
```

**复用到新案例**：换 `/input` 的数据库/CSV 与 case.json，重跑同一串命令；表名/列名/目标
不固定时由 `plan_analysis.py` 自动推断并在 `analysis_plan.json` 人工修正；连接路径看
`join_candidates`；问题在 `queries.json`/`answers.json` 中按案例填写。脚本不含案例硬编码
（不依赖 Concrete/Iris/Wine 的列名、表名或行数）。

## 好效果

**已做的本地验证**（合成案例 `SELF-DB-01`，自造，**非隐藏/正式案例**）：

```bash
python3 scripts/selfcheck.py --work /tmp/db-selfcheck
# RESULT: PASS (86/86 checks)
```

- **端到端**：现场生成 SQLite（`measurements` 41 行：含 1 行完全重复、2 个 yield 缺失、1 个
  temp 缺失、1 个 150% 异常值；`batches` 4 行主键 `batch_id`）+ `sites.csv` 2 行 + codebook；
  case 含 3 个问题与 10 字段 `output_contract`。
- **画像/连接**：3 张快照表、41/4/2 行；yield 缺失 2、重复组 1、异常 max=150；连接候选
  `measurements.batch_id → batches.batch_id` 为 N:1（声明外键、无 fan-out 风险）；字典覆盖
  ≥8 列，yield_pct 描述来自字典。
- **SQL**：Q1 按 treatment 分组 3 行；Q4 首次 `no such column: nonexistent_col`（错误+最近
  列建议），修好后 `COUNT(*)=41`；Q5 `DELETE` 被拒绝（`rejected`）；Q6 交叉连接计数触发
  fan-out 警告；日志保留失败与重试。
- **清洗/统计**：41 → 40（去重 1），对账平衡；yield n=38；OLS `yield_pct ~ temp_C +
  impurity_pct` 算出 R²/系数/SE；treatment 单因素 ANOVA 有 F/p；假设检查 5+ 项；6 张 SVG 图
  （直方图/箱线/散点/热图）。
- **门禁**：PASS；17 项组装检查（文件/契约/报告主题/文本-only）；14 个负例全部被拒
  （raw 行数不符、均值不符、缺答案、坏证据 ref、答案值与统计不一致、写 SQL 被标 ok、
  未解决查询、空图、字段字典缺列、清洗规则丢失、行数对账破坏、报告主题缺失、清洗 CSV
  行数不符等）。
- **文本约束**：`outputs/` 约 50 个文本文件、<0.5MB，无 PNG/PDF/DOCX/SQLite；示例数据库
  仅在 `work/` 现场生成。

**未做/限制（如实说明）**：
- 未在平台固定 3 案例（UCI Concrete 1030 / Iris 150 / Wine 178 及其 SQLite 快照）上运行
  （隐藏材料不可见；自述不替代平台 A/B 结果），**没有**平台分数或 A/B 增益数字。
- 支持输入：SQLite 表/视图 + CSV/TSV；xlsx/xls/parquet 未内置解析器（记 error，需转 CSV）。
- 统计引擎不含：残差诊断/异方差检验、多重比较校正、非参数检验、混合模型、分类模型
  （kNN/逻辑回归等）与缺失插补模型；需要时在答案/限制中写明未做，不假装做过。
- 字典解析是启发式（表格/`col: desc`/JSON 映射）；复杂文档可能漏项，需人工补
  `data_dictionary` 或接受“按数据推断”的标注。
- 图表为 SVG（无 matplotlib 依赖）；不生成 PNG/PDF。高级交互图/3D 图不支持。
- 答案质量取决于问题与 SQL 的编写：脚本保证可执行、可复算、证据可解析；领域解释
  （因果/临床意义）仍需人工判断并在 uncertainty 说明。
