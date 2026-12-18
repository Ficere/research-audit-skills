# 保真规则（Fidelity rules）

这些规则是 `verify_fidelity.py`、`plan_retention.py` 与人工复核的共同口径。**事实以源文为准，规则只帮你不漏。**

## 1. 必须保留的优先级（高 → 低）

1. **结论与论断强度**：源文说了什么、有多确定、与谁比较。
2. **关键数字**：效应量、比例/百分比、置信区间、p 值、样本量、剂量、时长、时间点；**带单位与比较对象**。
3. **限定条件**：体外/体内/动物/人群、年龄/性别/共病、单中心、观察性、回顾性、样本量小、随访短、初步。
4. **样本与设计**：多少人、怎么分组、随机/对照、随访多久、主要终点。
5. **方法要点**：测量了什么、怎么测（压缩为一句也要保留）。
6. **引用与图表编号**：`[n]`、`(Author, 2024)`、`Figure n`、`Table n`、补充材料编号。
7. **术语一致性**：同一概念一个说法；缩写首次展开。
8. **背景与动机**：可压缩到一句，允许删除重复。

删减只允许落在优先级 5–8 的展开部分。**优先级 1–4 的任何元素丢失都必须被视为错误。**

## 2. 强度阶梯（不能升级，只能同级或更弱）

| 级别 | 源文典型表达 | 可改写成 | 不可改写成 |
|---|---|---|---|
| L4 强因果/绝对 | proves, causes, cures, guarantees, always, never | 保持或降级 | —（源文支持时才可用） |
| L3 确定性 | demonstrates, confirms, shows, significantly | 保持或降级 | L4 |
| L2 相关 | is associated with, is linked to, correlates with, higher/lower among | 相关类表达 | causes, leads to, results in, prevents, improves |
| L1 推测/可能 | may, might, could, suggests, indicates, likely, potentially | 同级或更弱（might/could） | 去掉模糊词把它写成事实（除非同时保留 hedging） |
| 适用边界 | in vitro, in vivo, in mice, in patients, observational, single-centre, preliminary, pilot | 原样或同义 | 删掉；扩大适用范围 |

**检查方式**：`must_keep.hedges` 记录 KEEP 句中出现的 hedging/correlational 词；稿件里相应类别一个都没有
→ `hedge_lost`。稿件出现源文没有的因果/绝对词（proves/cures/causes/leads to/always…）→ `causal_overclaim`
（否定语境如 "does not prove" 会被忽略）。**注意**：即使类别层面还有 hedging，把某一句的 `may` 去掉也可能
构成偷换强度，需人工对齐（`evidence_map.json` 给出稿句↔源句）。

## 3. 数字规则

- **原值原单位**：不改数值、不四舍五入、不换单位（7.5 mmHg ≠ 约 8 mmHg；12 周 ≠ 3 个月）。
- **比较对象与时间点要保留**：与"常规照护"比较、在"12 周时"、"基线校正后"。
- **统计量原样**：`p = 0.002`、`95% CI 4.2–10.8`、`n = 120` 不能换成阈值式或约数。
- **算术换算仅限源文数字的忠实换算**（如 7.5% ≈ 每 100 人 7.5 人），且**保留原数字**；不引入新数据。
- **新数字 = 错误**：稿件出现源文没有的数据型数字 → `number_unsupported`（标题编号、年份、列表序号除外）。
- 单位缩写统一：`kg/m²`、`mmHg`、`°C`、`%`；中文稿保留原单位符号。

## 4. 术语与行话

- **缩写首次展开**：首次写 `全称 (ABBR)`；之后可只用 ABBR。源文已定义但稿件首次出现未展开 → `abbrev_not_expanded`。
  特例：确属目标读者已知的缩写，写入 `terminology.json` 的 `allowed_abbreviations`。
- **一个概念一个说法**：确定 canonical 词，变体（含同义表达）列在 `terminology.json` 的
  `canonical: {"canonical": ["variant1", "variant2"]}`，稿件统一用 canonical；`must_terms` 里的词必须出现。
- **行话政策**（`jargon_policy`）：
  - `explain`（公众/患者/政策默认）：每个统计/实验行话要么不用，要么紧跟解释句/括号；
    未解释 → `jargon_unexplained`（`allowed_jargon` 可豁免确属读者已知者）。
  - `define_once`（跨学科/临床）：首次给简短定义或全称即可。
  - `allow`（专家）：可直接使用原术语。
- 行话清单（强）：hazard ratio, odds ratio, confidence interval, p-value, statistically significant,
  in vitro, in vivo, cohort, randomized controlled trial, biomarker, efficacy, preclinical,
  meta-analysis, heterogeneity, confounder, relative/absolute risk, standard deviation,
  interquartile range, logistic regression, dose-response, placebo-controlled, double-blind,
  open-label, incidence, prevalence, mortality, morbidity, odds, hazard, multivariate, univariate,
  regression, forest plot, subgroup analysis, intention-to-treat, power calculation 及对应中文
  （置信区间、风险比、优势比、统计学显著、随机对照试验、生物标志物、队列、荟萃分析等）。

## 5. `terminology.json` 格式（可放 `$W`，可选）

```json
{
  "audience": "general public",
  "canonical": {
    "步行计划": ["走路项目", "健走计划"],
    "收缩压": ["高压"]
  },
  "allowed_abbreviations": ["SBP"],
  "allowed_jargon": ["BMI"],
  "must_terms": ["步行计划", "收缩压"],
  "abbreviations": [{"abbr": "SBP", "expansion": "systolic blood pressure"}]
}
```

- `canonical` 也可写成 `[{"canonical": "...", "variants": ["..."]}]`。
- `must_terms` 缺失 → `term_missing`（错误）；变体出现 → `term_variant_used`（警告）。
- `assemble.py` 会把该文件带进 `/app/output/terminology.json`；没有时自动从源文缩写生成。

## 6. 篇幅与结构

- `max_words` / `max_chars` 是硬上限（词数 = 拉丁词 + 中文字符；字符数 = 非空白字符）；超了 → `length_exceeded`。
- `min_words` / `min_chars` 低于 → `length_below_min`；未给出时不要自己设限，报实际长度。
- 超限时的删减顺序：背景铺陈 → 方法步骤细节 → 重复表述 → 合并同类限定（**不删限定内容**）。
- `required_sections` 是硬要求（章节标题关键词需出现）；其余结构从体裁模板选。
- 可读性：公众目标平均句长 ≤ 24 词、长句（>35 词）占比 ≤ 25%；超出为警告，不是硬错。

## 7. 什么时候写"待确认"而不是自己决定

- 源文数字互相矛盾、摘要与正文不一致、单位缺失（只写 "7.5" 没单位）。
- 体裁/读者/篇幅要求相互冲突（例如"不超过 200 字"但要求保留 10 个数字）。
- 材料可能涉密/未发表、或包含个人身份信息。
- 源文有断言但没有引用、或引用只给了作者-年份未给完整出处。

这些情况：**稿件按最保守的源文表述写**，在 `change_log.md` / `limitations.md` 明确列出待人工确认的问题，
`result.json` 的 `status` 标 `partial`（若影响完成度）。
