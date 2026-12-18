# 方法说明、约定与误判防护

## MathML → LaTeX 约定

| MathML | LaTeX | 说明 |
|---|---|---|
| `mfrac` | `\frac{num}{den}` | 保持分子/分母分组 |
| `msup` / `msub` / `msubsup` | `base^{sup}` / `base_{sub}` / `base_{sub}^{sup}` | 下标为函数名（max/min）时写 `\mathrm{max}`，避免被当作算子 |
| `msqrt` / `mroot` | `\sqrt{x}` / `\sqrt[n]{x}` | |
| `mfenced` | `\left( ... \right)` | 保留括号与分隔符 |
| `mtable` | `\begin{aligned} ... \end{aligned}` | 行内 `\\`、列间 `&` |
| `munder`/`mover`/`munderover` | 求和类：`\sum_{}^{}`；其余 `\underset`/`\overset` | |
| `mi`（希腊字母） | `\alpha` 等 | `\alpha` 等命令后加空格避免粘连 |
| `mo`（运算符） | `\times`, `\cdot`, `\le`, `\ge`, `\ne`, `\approx`, `\pm`, `\to`, `\in`, `\sum`, `\int` … | 命令后加空格；不可见运算符（U+2062 等）忽略 |
| `mtext` | `\text{...}` | 转义 `_ % # &` |
| `semantics` | 取第一个非 annotation 子节点 | annotation 文本保留在 `plain` 中供核对 |

`--check` 做三类检查：

1. **叶节点**：源 MathML 的每个叶（数字、标识符、运算符、文本）都出现在 LaTeX 中，且顺序不倒退
   （相邻单字母变量如 `RT`、`\mathrm{max}` 与 `\max` 有容差）。
2. **结构计数**：`\frac`、`\sqrt`、`\begin` 数量相等；`^` 与 `_` 数量不少于源。
3. **语义求值**：把两条 LaTeX 的右侧都转成 Python 并用相同的占位变量值求值；数值不同即报错
   （可发现 `\frac{a b}{c}+d` 与 `\frac{a b}{c+d}` 这类优先级错误）。变量切分不同
   （`RT` vs `R\cdot T`）时返回 not_comparable，仅做结构检查。

## 符号原子

- `msub`/`msubsup` 且基为 `mi`：原子 = `基_下标`（`K_m`、`V_max`、`E_a`）；下标为函数名
  （max/min）也一样合并，避免把 `max` 当独立符号。
- 其余 `mi`（单字母、希腊字母、多字母标识符）为独立原子；`mtext`/`mn`/`mo`/函数名不算。
- 符号表建议采用原子名；原文写成 `Vmax` 的，`symbol_extract.py` 会用变体（`Vmax`、`V max`、
  `V_{max}`）去找定义上下文。

## 单位引擎（units.py）

- 基：`m, g, s, mol, K, A, cd`；常见导出单位 `L, min, h, d, N, J, Pa, W, Hz, C, V, F, Ω, S, bar,
  atm, eV, Da, rpm, M( mol/L)` 等含词头（`n, µ/u, m, c, d, k, M, G, T, ...`）。
- `parse_unit("µmol/L/min")` → 量纲 `{mol:1, m:-3, s:-1}` 与换算因子。
- 单位核验：`derived_unit` 与 `claimed_unit` 量纲相同后，把 claimed 换算到 derived 单位再比较；
  若恰好差 10 的整数次幂，报告 `order-of-magnitude mismatch`。
- 未知单位 → `unverifiable` + 原因；不会猜测换算。

## 状态与诚实

- `ok` 只在：源有公式、全部公式覆盖、结构/语义/符号/推导/数值核验通过时由组装器判定。
- 无公式表示的案例：不得输出公式条目、不得反推、不得把未知写 0；核对明确报告指标（claims）
  后 `status=partial`；连明确指标也没有 → `insufficient_evidence`。
- `discrepancies` 是**发现**不是失败：公式/原文数值或单位不一致时如实报告，`expected_verdict`
  写 `mismatch`，并在 `explanation`/`notes` 中说明依据。

## 误判/编造防护

| 风险 | 防护 |
|---|---|
| 把文字描述“还原”成公式 | 公式只来自 MathML 节点；源无公式时校验器拒绝任何 equations 条目 |
| 符号按常识补单位 | 分型 + `unit: not_reported`；`basis` 必填 |
| 编造原文引文 | `quote` 逐字校验（规范化后仍须匹配；`...` 分段每段都要匹配） |
| 隐去不一致（改 claimed 迁就计算） | 重算独立执行；`expected_verdict`、`verified` 与重算不一致即报错 |
| 未知当 0 | `value=0` 且 `status` 为 unverifiable/not_reported 时校验报错 |
| 漏掉公式 | 覆盖校验（未覆盖必须在 `not_covered` 说明原因） |
| 全篇照抄 auto LaTeX 但不解释 | `explanation` ≥20 字、`name`、`justification`、`definition` 必填 |
| 抽取失败仍宣称完成 | `materials.json` 状态 + `missing_evidence`/`limitations` + `status` 规则 |
