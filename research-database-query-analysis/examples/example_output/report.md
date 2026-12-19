# 科研数据库查询与分析报告 — SELF-DB-01

**状态**：ok ｜ 主表：`measurements` ｜ 目标变量：`yield_pct`

## 1. 结论摘要

- **Q1** How many measurements are in the database, and how many per treatment?
  - 结论：41 rows raw (one exact duplicate); A=13, B=15, C=13
  - 数值：41
  - 依据：query:Q1；query:Q4
  - 不确定性：row count includes one exact duplicate row; 40 unique rows after the logged dedup rule
- **Q2** What is the mean yield_pct per treatment (after removing exact duplicate rows)?
  - 结论：Treatment A mean yield_pct after dedup = 78.2446 (group_stats); see summary/group stats.
  - 数值：78.2446
  - 依据：group:group_stats:treatment:A:yield_pct:mean；query:Q2
  - 不确定性：means use raw missing handling (report; no imputation); outlier 150% retained in mean
- **Q3** What is the R-squared of the OLS regression of yield_pct on temp_C and impurity_pct?
  - 结论：OLS R^2 = 0.1455 on n=37 complete rows (temp_C + impurity_pct).
  - 数值：0.1455
  - 依据：test:tests.regression.r2
  - 不确定性：associational fit; residual diagnostics not computed

## 2. 数据源与快照

- 快照表 `batches` ← `lab.sqlite` 表 `batches`（sqlite, rows=4, sha256=`008ec3776b15ae04…`）
- 快照表 `measurements` ← `lab.sqlite` 表 `measurements`（sqlite, rows=41, sha256=`008ec3776b15ae04…`）
- 快照表 `sites` ← `sites.csv` 表 `sites`（csv, rows=2, sha256=`5b56f9ed4ba954fb…`）
- 快照文件：`work/_selfcheck/case/snapshot.sqlite`（工作目录副本；原始文件不改写）

## 3. 字段解释与数据字典

- 字典覆盖：12/15 列有文档说明；其余为“由数据推断”，未编造含义。

| 表 | 字段 | 类型 | 单位 | 缺失 | 不同值 | 范围 | 说明 | 来源 |
|---|---|---|---|---|---|---|---|---|
| batches | batch_id | text | — | 0 (0.0%) | 4 | — | Batch identifier (primary key) | case.json#data_dictionary |
| batches | operator | text | — | 0 (0.0%) | 4 | — | Operator who ran the batch | case.json#data_dictionary |
| batches | reactor | text | — | 0 (0.0%) | 2 | — | Reactor identifier | case.json#data_dictionary |
| batches | site | text | — | 0 (0.0%) | 2 | — | Site code; joins to sites.site | case.json#data_dictionary |
| batches | started_on | text | — | 0 (0.0%) | 4 | — | Batch start date | case.json#data_dictionary |
| measurements | sample_id | text | — | 0 (0.0%) | 40 | — | Unique sample identifier | case.json#data_dictionary |
| measurements | batch_id | text | — | 0 (0.0%) | 4 | — | Batch identifier; joins to batches.batch_id | case.json#data_dictionary |
| measurements | treatment | text | — | 0 (0.0%) | 3 | — | Catalyst treatment arm (A/B/C) | case.json#data_dictionary |
| measurements | temp_C | numeric | °C | 1 (2.439%) | 39 | 20.25 ~ 30 | Reaction temperature | case.json#data_dictionary |
| measurements | yield_pct | numeric | % | 2 (4.878%) | 37 | 65.94 ~ 150 | HPLC yield of the target product | case.json#data_dictionary |
| measurements | impurity_pct | numeric | % | 0 (0.0%) | 7 | 0.8 ~ 1.7 | Total impurity area percent | case.json#data_dictionary |
| measurements | measured_at | text | — | 0 (0.0%) | 28 | — | Measurement date (YYYY-MM-DD, synthetic) | case.json#data_dictionary |
| sites | site | text | — | 0 (0.0%) | 2 | — | （未在字典中说明；按数据推断） | — |
| sites | country | text | — | 0 (0.0%) | 1 | — | （未在字典中说明；按数据推断） | — |
| sites | region | text | — | 0 (0.0%) | 1 | — | （未在字典中说明；按数据推断） | — |

### 连接候选与基数（避免行数膨胀）

| 左 | 右 | 依据 | 重叠值 | 覆盖(L/R) | 基数 | fan-out | 提示 |
|---|---|---|---|---|---|---|---|
| measurements.batch_id | batches.batch_id | declared foreign key | 4 | 1.0/1.0 | N:1 | no | ok |
| batches.batch_id | measurements.batch_id | same column name | 4 | 1.0/1.0 | 1:N | yes | aggregate the N side first |
| batches.site | sites.site | same column name | 2 | 1.0/1.0 | N:1 | no | ok |

## 4. 数据质量

- 原始行数 41 → 清洗后 40；行数对账：`41 - 1 - 0 = 40`（balanced=True）
- 完全重复行组：1；作为重复移除：1

### 缺失值（原始数据）

| 字段 | 缺失数 | 缺失比例 |
|---|---|---|
| temp_C | 1 | 2.439% |
| yield_pct | 2 | 4.878% |

### 异常值（IQR 1.5 / |z|>3）

| 字段 | IQR 下界 | IQR 上界 | IQR 异常数 | z>3 数 | n |
|---|---|---|---|---|---|
| temp_C | 14.9062 | 35.1562 | 0 | 0 | 40 |
| yield_pct | 62.96 | 83.8 | 1 | 1 | 39 |
| impurity_pct | 0.05 | 2.45 | 0 | 0 | 41 |

## 5. 清洗规则（每一步留痕）

- `drop_duplicates` applied=True：exact duplicate rows on all columns removed；影响 1 行
- `missing_policy` applied=False：missing values reported, not dropped/imputed
- `outlier_policy` applied=False：outliers reported, not clipped/dropped

## 6. 描述统计（清洗后）

| 字段 | n | 缺失 | 均值 | 标准差 | 中位数 | Q1 | Q3 | 最小 | 最大 | 偏度 | 峰度 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| temp_C | 39 | 1 | 25.109 | 2.959 | 25 | 22.625 | 27.625 | 20.25 | 30 | 0.0162 | -1.2421 |
| yield_pct | 38 | 2 | 75.155 | 13.0452 | 73.015 | 70.7075 | 76.1375 | 65.94 | 150 | 5.1356 | 27.1037 |
| impurity_pct | 40 | 0 | 1.25 | 0.2942 | 1.25 | 0.95 | 1.55 | 0.8 | 1.7 | 0 | -1.1973 |

### 类别分布

- `sample_id`（40 类）：S010: 2；S001: 1；S002: 1；S003: 1；S004: 1；S005: 1
- `batch_id`（4 类）：B1: 11；B2: 10；B3: 10；B4: 10
- `treatment`（3 类）：B: 15；C: 13；A: 13
- `measured_at`（28 类）：2027-02-11: 3；2027-02-02: 2；2027-02-03: 2；2027-02-04: 2；2027-02-05: 2；2027-02-06: 2

## 7. 分组统计

| 分组字段 | 组 | n | 指标 | 均值 | 标准差 | 中位数 | 最小 | 最大 |
|---|---|---|---|---|---|---|---|---|
| treatment | A | 13 | temp_C | 25.25 | 2.9208 | 25.25 | 20.75 | 29.75 |
| treatment | A | 13 | yield_pct | 78.2446 | 21.8549 | 71.62 | 65.94 | 150 |
| treatment | A | 13 | impurity_pct | 1.2846 | 0.2947 | 1.25 | 0.8 | 1.7 |
| treatment | B | 14 | temp_C | 25.125 | 3.1375 | 25.125 | 20.25 | 30 |
| treatment | B | 14 | yield_pct | 75.0307 | 3.7807 | 74.75 | 69.59 | 81.21 |
| treatment | B | 14 | impurity_pct | 1.25 | 0.3113 | 1.25 | 0.8 | 1.7 |
| treatment | C | 13 | temp_C | 24.9375 | 3.0416 | 24.625 | 20.5 | 29.5 |
| treatment | C | 13 | yield_pct | 71.6618 | 3.4717 | 71.03 | 66.4 | 77.91 |
| treatment | C | 13 | impurity_pct | 1.2154 | 0.2947 | 1.25 | 0.8 | 1.7 |

## 8. 相关性与统计检验

- 最强相关对（Pearson，成对完整）：
  - temp_C ~ yield_pct: r=0.3659 (n=37)
  - yield_pct ~ impurity_pct: r=-0.0692 (n=38)
  - temp_C ~ impurity_pct: r=0.0534 (n=39)
- 回归（OLS via normal equations (listwise complete cases)）：target=yield_pct，n=37，R²=0.1455，adj-R²=0.0953
  - temp_C: β=1.6743 (SE=0.7091)
  - impurity_pct: β=-4.7562 (SE=6.9851)
  - intercept: 38.94
  - 注意：系数是关联性的；需结合假设检查与设计判断，不作因果宣称。
- 单因素 ANOVA（group_by 对数值变量）：
  - temp_C ~ treatment: F(2,36)=0.0333，p=0.967248，n=39，组数=3，SD 比=1.0742
  - yield_pct ~ treatment: F(2,35)=0.7493，p=0.48012，n=38，组数=3，SD 比=6.2952
  - impurity_pct ~ treatment: F(2,37)=0.1724，p=0.842348，n=40，组数=3，SD 比=1.0565
- 卡方独立性检验（类别变量两两）：
  - batch_id × treatment: χ²(6)=0.7473，p=0.993414，n=40
  - batch_id × measured_at: χ²(81)=72，p=0.752452，n=40
  - treatment × measured_at: χ²(54)=43.956，p=0.833634，n=40
- 统计假设检查：
  - sample size：值=40，ok=True — n>=30 is a rule-of-thumb for CLT-based inference, not a guarantee
  - target skewness：值=5.1356，ok=False — |skew|<1 is a rough symmetry check; consider a transform if strongly skewed
  - target kurtosis (excess)：值=27.1037，ok=False — heavy tails can affect OLS/ANOVA p-values
  - target IQR outliers：值=1，ok=False — outliers were reported; test sensitivity with/without them
  - regression R^2：值=0.1455，ok=True — R^2 is descriptive; residual diagnostics are not computed by the stdlib engine
  - max |correlation| among features：值=0.0534，ok=True — pair temp_C~impurity_pct r=0.053; |r|>0.9 suggests collinearity
  - independence / random sampling：值=not testable from the table，ok=None — verify the study design; no test can establish independence from the snapshot alone

## 9. 图表

| 图 | 类型 | 文件 | 变量 | 选择理由 | 点数 |
|---|---|---|---|---|---|
| CH1 | histogram | charts/CH1_histogram.svg | yield_pct | target distribution shape / skew / outliers before modelling | 38 |
| CH2 | boxplot | charts/CH2_boxplot.svg | yield_pct, treatment | compare target distribution across groups (median/spread/outliers) | 38 |
| CH3 | scatter | charts/CH3_scatter.svg | temp_C, yield_pct | inspect relationship and non-linearity between the first predictor and the target | 37 |
| CH4 | heatmap | charts/CH4_heatmap.svg | temp_C, impurity_pct | correlation matrix across numeric variables (direction/magnitude/ collinearity) | 40 |
| CH5 | histogram | charts/CH5_histogram.svg | temp_C | check predictor distribution (skew/outliers) before regression | 39 |
| CH6 | histogram | charts/CH6_histogram.svg | impurity_pct | check predictor distribution (skew/outliers) before regression | 40 |

## 10. 查询与代码执行

- 查询：共 6，成功 5，失败 0，被拒（写操作）1
  - Q1: ok，rows=3，0.13ms — count measurements per treatment
  - Q2: ok，rows=3，0.04ms — mean yield_pct per treatment (raw; duplicates visible)
  - Q3: ok，rows=5，0.07ms — join measurements to batches (operator) — limited
  - Q4: ok，rows=1，0.01ms — count rows (fixed: unknown column removed); returns 41 raw rows, 40 after duplicate removal
  - Q5: rejected，rows=0，0.0ms — attempted delete must be rejected (read-only)；error=write/DDL statement rejected: this skill runs only read-only SELECT queries on the snapshot
  - Q6: ok，rows=1，0.03ms — cross join count (fan-out demo)；⚠ join without an equality condition (cross join): rows are multiplied by the other table; use a join key and aggregate the N side before joining
- 全部 SQL 见 `sql_queries.sql`；执行日志见 `query_log.jsonl`；只读连接（mode=ro + PRAGMA query_only）执行。
- 代码与步骤见 `code_manifest.json` 与 `reproduce.sh`。

## 11. 证据与复现

- case：`SELF-DB-01`；快照：`work/_selfcheck/case/snapshot.sqlite`；脚本哈希见 `code_manifest.json`。
- `batches` sha256=`008ec3776b15ae046ee3a9cae7325c635053c49b43893f6d7a202d4f1283bb4f`
- `measurements` sha256=`008ec3776b15ae046ee3a9cae7325c635053c49b43893f6d7a202d4f1283bb4f`
- `sites` sha256=`5b56f9ed4ba954fbd0d9a62b291ad592f36f1d356b351ec05c1f1a8c520efb09`

## 12. 缺失、异常与限制

- Q5 write attempt rejected by read-only guard
- Q6 cross-join fan-out warning is expected and explained in query_notes
- warning: report.md not found yet (assembler creates it); topic coverage not checked

> 结果来自输入快照的可执行查询与可复算统计；缺失/异常/失败查询均保留记录，不静默修改或掩盖。
