# 分析报告（合成示例 SELF-DA-01；非正式案例）

- 数据：`measurements.csv`（38 行 × 5 列）；SQLite `lab.sqlite#measurements_raw`（6 行）。来源 sha256 见 `result.json.sources`。
- 清洗（`clean1`）：38 行 → 30 行：去重 3、因 x/y 缺失删 4、过滤 `note == "excluded"` 删 1。
- 描述（`desc1`）：x 均值 15.5；y 均值 32（y = 2x+1，n=30）。分组均值 A=17、B=47。
- 相关（`corr1`）：Pearson r = 1.000（n=30）。
- 组间（`cmp1`）：Welch t = -12.99，df≈28，双侧 p < 1e-6，均值差 A−B = -30（95% CI 不含 0），Cohen's d = -3.354。
- 回归（`reg1`）：y = 1 + 2x，R² = 1（n=30，残差全 0）。
- SQL（`sql1`）：`GROUP BY site` → A n=3 mean=7.0；B n=2 mean=8.0；C n=1 mean=11.0。
- 图：`figures/fig_hist.svg`、`fig_scatter.svg`、`fig_box.svg`、`fig_bar.svg`。

边界：合成数据为确定性线性关系，p 值与 R² 仅演示口径；不可外推因果。SQL 只读查询，数据库哈希已记录。
