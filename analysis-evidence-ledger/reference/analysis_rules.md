# 分析口径与规则（analysis-evidence-ledger v1.0.0）

## 1. 缺失值
- 缺失 token（大小写不敏感，trim 后）：空串、`na`、`n/a`、`nan`、`null`、`none`、`?`、`.`、`-`、`missing`。
- 载入时一律转 `None`，**绝不等于 0**；数值列中的缺失不计入 n。
- 处理口径三选一，逐列说明：
  1. 完整病例 `drop_missing`（记录删行数）；
  2. 可用病例（每列单独 `n_non_missing`，相关/回归按 pair 完整）；
  3. 显式填补 `fill_missing`（`method`: mean/median/mode 或 `value`；记录填了多少格、填了什么值）。
- 填补只用于明确写出理由的步骤（如「报告要求完整表」）；描述统计默认用实际观测值。

## 2. 类型
- `numeric`：所有非缺失值可解析为有限数字，且无前导零（`007`）、无超长整数（>15 位）——后两类视为编号，保持文本。
- `date`：`YYYY-MM-DD` 前缀；保持字符串，不做时区/日期运算（需要时由 Agent 明确转换并记录）。
- 其余为 `text`。

## 3. 清洗规则（`clean` step，逐条记录前后行数/改动格数）
| op | 语义 | 记录字段 |
|---|---|---|
| `drop_duplicates` | 按 `subset`（默认全部列）保留首次出现 | `rows_removed` |
| `drop_columns` | 删除列 | `columns_removed` |
| `rename` | `from`→`to` | `renamed` |
| `drop_missing` | 指定列任一缺失即删行 | `columns_checked`,`rows_removed` |
| `fill_missing` | 指定列填补：`value` 或 `method`(mean/median/mode) | `column`,`method`,`fill_value`,`cells_filled` |
| `replace` | 指定列值映射（数值列按数字写回） | `column`,`mapping`,`cells_replaced` |
| `filter` | 保留满足条件行：`cmp` ∈ eq/ne/lt/le/gt/ge/in/not_null | `column`,`predicate`,`value`,`rows_removed` |
| `coerce_numeric` | 指定列转为数值（不可解析→缺失） | `columns` |
| `clip` | 截断到 [low, high]，记录被截格数 | `column`,`low`,`high`,`cells_clipped` |

- 原始文件永不改写；清洗结果写 `clean/<dataset>.csv`（`save:false` 可关）。
- 异常值规则：数值列 IQR：`q1-1.5*iqr` / `q3+1.5*iqr`，`profile.py` 记录计数与行号；只标记不自动删除。
- 任何删除/填补都要在 `result_fields.json` 的 `cleaning_summary` 里体现。

## 4. 统计方法选择
| 目的 | 默认 | 备选/条件 |
|---|---|---|
| 描述单个数值列 | mean, sd(n-1), median, q1/q3(线性插值), min/max, n | 分类列 top 值计数；常数列标 `constant` |
| 两数值变量相关 | Pearson + t 检验（df=n-2，双侧） | 有序/重尾用 Spearman（秩平均处理并列） |
| 两组均值差 | Welch t（双侧，df≈Welch–Satterthwaite，95% CI，Cohen's d 用合并组内 sd） | 方差齐且想用经典口径用 `student_t`；非正态/有序/小样本用 `mann_whitney`（正态近似+并列校正+连续性校正） |
| 分类关联 | χ²（Pearson，完整对）+ Cramér's V | 期望频数过小（<5）时应注明并考虑合并类别，本脚本不自动合并 |
| 多组均值 | 单因素 ANOVA（F、η²） | 非正态/有序用 Kruskal-Wallis（并列校正） |
| 线性关系 | OLS：系数、SE、t、p、R²、调整 R²、n、残差汇总、F | 共线/奇异矩阵报错；不做变量选择/正则化；不宣称因果 |

- p 值统一双侧；所有统计量保留 JSON 原始浮点（序列化前轮 10 位小数）；`n` 必填。
- 样本量 n<2 的组不做检验；`test.note` 写明原因。
- 相关/回归只纳入完整对（pairwise/complete-case），并报告用了多少行、丢弃多少行。
- 效应量：Welch/Student 用 Cohen's d（合并组内 sd）；ANOVA 用 η²；χ² 用 Cramér's V。

## 5. 回归（`regression`）
- 模型：y = β0 + Σ βj xj；默认含截距；共线/常数预测列 → 奇异矩阵报错。
- 标准误：`sqrt(diag((X'X)^-1) * RSS/df)`；df = n - p；`adj_r2 = 1-(1-R²)(n-1)/df`。
- 残差全部写入 `residuals`；`n`、`dropped_incomplete` 必报。
- 完美拟合（R²=1）时 F 统计量记 note，不强行给数。

## 6. SQL（`sql` step）
- 只允许单条只读语句：`SELECT` / `WITH` / `PRAGMA` / `EXPLAIN`（前导注释可）；出现写/DDL/多语句即以只读守卫拒绝并记入 `stats.json.errors`。
- 连接为 `file:<abs>?mode=ro`；查询按原文执行并写 `tables/<id>.csv|json`；日志记录 db 路径、db sha256、SQL、参数、返回行数、是否截断。
- 不拼字符串参数：用 `params`（`?` 占位）。
- `EXPLAIN`/`PRAGMA` 也可用于核对索引/表结构，但不要修改数据库。

## 7. 图表（`plot` step，SVG 文本）
- `hist`：数值直方图，bins 默认 ceil(log2(n))+1，夹在 5–30；页脚写 n、bins、bin width。
- `bar`：分类计数（无 y）或均值（有 y）；类目过多时标签截断。
- `scatter`：数值 x-y，可按 `groupby` 着色并给图例；只画完整对。
- `box`：按 `by` 分组的箱线（含中位数/1.5×IQR 须）；单组可省略 `by`。
- `line`：按 x 排序折线（`sort:false` 保留输入顺序）。
- 每图带标题、轴标签、n、来源文件名与 sha256 前 12 位；颜色固定调色板，不使用随机数。
- 报告/字段里的图路径用相对 `/app/output` 的 `figures/<id>.svg`。

## 8. 可复算与哈希
- `discover.py` 对每个输入文件记 sha256；`analyze.py` 的 `datasets[*].source` 记路径/格式/表名/sha256/加载行数/最终行数。
- 同输入同计划连续运行，`stats.json`、表与 SVG 应逐字节一致（确定性自检覆盖）。
- `analysis_log.json` 记录每步：参数、数据集来源哈希、行数、写出文件、错误。
