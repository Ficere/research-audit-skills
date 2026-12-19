# 质量检查、清洗规则、统计口径与图表选择

## 1. 数据质量检查（`quality_report.json`）

| 检查 | 口径 | 处理 |
|---|---|---|
| 缺失 | 每列 `NULL`/空串计数与比例（raw 与 cleaned 各一份） | 默认只报告；`missing_policy` 才删除/填补，并记录规则与影响 |
| 完全重复行 | 所有列完全相同（按字符串化后 tuple 计数） | 默认 `drop_duplicates=true`，记录移除行数；否则只报告 |
| 键重复 | `key_columns`（唯一键候选/计划指定）中的重复值数与不同值数 | 报告；不静默去重 |
| 异常值 | 每数值列 IQR 1.5 围栏 `[Q1-1.5IQR, Q3+1.5IQR]` 与 \|z\|>3 计数 | 默认只报告；`clip_iqr` 才截断（记录截断数与边界） |
| 类型/编码 | 数值列声明 vs 实际存储类型；无法转数值的字符串计 `cast_failures`（置缺失并计数） | 记录；不猜测编码 |
| 行数对账 | `n_raw - removed_duplicates - removed_missing = n_cleaned`；`balanced` 必须为 true | 门禁：清洗后 CSV 行数、统计 n 与之一致 |
| 类别分布 | 每个文本列的不同值数与 Top10 | 报告 |

**禁止**：静默删行/填补/截断；把未写明的缺失值当 0；把重复键当唯一键；拿公众号/经验值补数据字典。

## 2. 清洗规则（`cleaning_rules[]`）

每条规则：`{rule, applied, rows_removed?, columns?, detail}`。支持：
- `drop_duplicates`（true/false）
- `drop_rows`（`missing_policy=drop_rows`，按 `required_columns`，未指定则全部列）
- `impute_median` / `impute_mean` / `impute_mode`（只对 `required_columns`，未指定则全部列；
  逐列记录 `missing_filled` 与 `fill_value`）
- `clip_iqr`（`outlier_policy=clip_iqr`，`iqr_k` 默认 1.5；对目标+特征数值列；记录每列截断数）
- 数值转换失败：`failures` 记录每列数量

顺序固定：去重 → 缺失策略 → 数值转换 → 异常策略。门禁要求：
- 必须记录重复规则、缺失策略、异常策略各至少一条（即使 `applied=false`）；
- 移除行数之和必须等于 `n_raw - n_cleaned`。

## 3. 描述统计（`summary_stats[]`）

对清洗后的数值列：`n`（非缺失）、`n_missing`、`mean`、`sd`（样本标准差，ddof=1）、
`median`、`q1`/`q3`（线性插值分位）、`min`/`max`、`skew`（总体偏度，n<3 → null）、
`kurtosis`（超额峰度，n<4 → null）。门禁会从 `cleaned_data.csv` **重算** n/mean/sd/median
并比较，不一致即拒绝。

## 4. 分组统计（`group_stats[]`）

对每个 `group_by` 列（≤50 组，>50 组跳过并记 notes）：每组 n + 每个数值列的
n/mean/sd/median/min/max。`group_by` 可为类别目标（分类任务）或处理/批次等分组变量。

## 5. 相关与检验（`tests`）

| 检验 | 前提 | 输出 | 说明 |
|---|---|---|---|
| Pearson 相关 | 数值列两两，成对完整 | 相关矩阵 + 最强相关对（含 n） | 只描述线性关联 |
| OLS 回归 | 目标为数值、有数值特征，n > p，设计矩阵可逆 | `regression`: target/features/n/r2/adj_r2/intercept/coefficients{coef,se}/method/notes | 正规方程 + 高斯消元；共线或样本不足时写 `error`；**关联性，不作因果宣称**；残差诊断不在引擎内（限制写明） |
| 单因素 ANOVA | `group_by` 的 2+ 组 × 数值列 | `group_comparison[]`: target/group_by/F/p/df1/df2/n/groups/sd_ratio_max_min | F 分布 p 值用不完全 beta；`sd_ratio_max_min` 提示方差齐性风险 |
| 卡方独立性 | 两个类别列，各 2–30 类 | `categorical_association[]`: a/b/chi2/p/dof/n/levels | 期望频数小(p<5)时 p 值仅供参考（在限制/notes 说明） |
| 假设检查 | — | `assumptions[]`: check/value/ok/note | 样本量、目标偏度/峰度、目标 IQR 异常数、R²、特征最大 \|r\|（共线）、独立/随机抽样“不可由表判定” |

**注意**：
- p 值由标准库数值算法计算（`statslib.py` 的 `gamaincc`/`betainc`），与 SciPy 实现思路一致，
  但极端参数下可能有数值误差；结论表述以效应量与 p 值并重。
- 不把“相关”写成“因果”；不把观察性/非随机数据当随机抽样；不擅自做多重比较校正（如需要
  在答案/限制中说明未校正）。
- 分组数 < 2 或某组 n<2 的 ANOVA 不计算（跳过，不编造 p）。

## 6. 图表选择规则（`plan_analysis.py` + `charts_manifest.json`）

| 数据情形 | 首选图 | 备选/说明 | 理由 |
|---|---|---|---|
| 单个数值变量 | 直方图 | 经验分布/ECDF | 看分布形状、偏度、异常值 |
| 数值变量 × 类别（2–20 组） | 箱线图 | 分组均值±SD 条形 | 比较中位数/离散度/异常值 |
| 两个数值变量 | 散点图 | 加分组着色 | 看关系方向/非线性/异方差 |
| 多个数值变量 | 相关热图 | 相关表 | 看方向/强度/共线性 |
| 单个类别变量 | 条形图 | 饼图（仅占比、类别≤5） | 计数/类别平衡；饼图不如条形可读，默认不用 |
| 多个类别变量 | 堆叠/分组条形或热图 | 卡方检验表 | 看列联结构 |
| 时间序列 | 折线图 | 按时间窗汇总后折线 | 看趋势/季节性（需时间列） |
| 目标为类别 | 目标分布条形 + 各数值特征按类箱线图 | — | 类别平衡 + 组间差异 |
| 目标为数值 | 目标直方图 + 按分组箱线 + 首个特征散点 + 相关热图 | — | 覆盖分布/组间/关系/共线 |

规则：图必须有 `rationale`（为什么选这种图、看什么）；最多 8–10 张避免堆砌；类别 >20 的
箱线图只取计数最多的 20 组；气泡/3D/双 Y 轴等花哨图不使用。图表文件用依赖为零的 SVG
（文本）；报告给出图表清单、变量、点数与选择理由。

## 7. 答案的写法（`answers.json`）

每个问题：
- `answer`：直接回答（一句或几句），含关键数字/方向/单位；
- `value`：若是单个关键数值，填它（门禁与 stat/group 证据核对）；
- `evidence`：1–3 条可解析证据（查询 id、统计列:指标、分组统计、检验、字段、图）；
- `uncertainty`：假设、缺失、异常值、未覆盖范围、是否做了清洗；
- 找不到答案/数据不足时如实写“无法从给定快照判断”，并给出缺少什么（证据可指向字段/质量报告）。

常见问题类型：
- 计数/筛选/排序 → SQL（`query` 证据）；
- 组均值/中位数/差异 → SQL 或 `group_stats`；
- 相关/回归/ANOVA/卡方 → `tests.*` 证据；
- 字段含义/取值范围 → `field` 证据 + 数据字典；
- 数据质量/清洗影响 → `quality` 证据 + `cleaning_rules`。
