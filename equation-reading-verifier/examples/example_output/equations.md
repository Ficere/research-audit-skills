# 公式解析、推导与数值核验报告

- **case_id**: `SELF-EQ-01`
- **status**: `ok` — all source formulas covered; LaTeX structure, symbol provenance, derivations and numeric checks validated
- **generated_at**: 2026-12-18T23:07:16Z
- **source formulas**: 2 (covered 2, not covered 0)
- **symbol rows**: 9 | **derivations**: 1 | **numeric checks**: 2 | **discrepancies**: 0

## 摘要

Two formula nodes were extracted from the publisher XML, explained symbol by symbol with source-backed definitions, and checked by numeric substitution.

## 覆盖情况

| formula_id | source_ref | status | reason |
|---|---|---|---|
| eq-mm | artifacts/publisher-source.xml#eq-mm | covered |  |
| eq-arr | artifacts/publisher-source.xml#eq-arr | covered |  |

## 公式解析

### eq-mm（artifacts/publisher-source.xml#eq-mm）

```latex
v=\frac{V_{\mathrm{max}}\cdot S}{K_{m}+S}
```

- 说明：Michaelis-Menten rate law: reaction rate v is the maximum rate Vmax times substrate concentration S divided by the sum of the Michaelis constant Km and S.
- 角色：rate law
- 注意：valid under initial-velocity steady-state conditions
- 结构校验：源 MathML 结构 {}；LaTeX 结构 {}；变量原子 ['v', 'V_max', 'S', 'K_m']
- 上下文：section: Kinetics | label: 1 | container: 1 v=Vmax⋅SKm+S

### eq-arr（artifacts/publisher-source.xml#eq-arr）

```latex
k=A\exp (-\frac{E_{a}}{RT})
```

- 说明：Arrhenius relation: the rate constant k equals the pre-exponential factor A times the exponential of minus the activation energy Ea divided by R times the absolute temperature T.
- 角色：temperature dependence
- 注意：Ea is in J/mol and R in J mol-1 K-1 so the exponent is dimensionless
- 结构校验：源 MathML 结构 {}；LaTeX 结构 {}；变量原子 ['k', 'A', 'E_a', 'R', 'T']
- 上下文：section: Temperature dependence | label: 2 | container: 2 k=A⁢exp(−EaRT)

## 符号表

| symbol | name | unit | 定义类型 | 来源 | 原文/依据 |
|---|---|---|---|---|---|
| v | reaction rate | µmol/L/min | original_definition | artifacts/publisher-source.xml#b0003 | The reaction rate v follows the Michaelis-Menten form |
| V_max | maximum rate | µmol/L/min | original_definition | artifacts/publisher-source.xml#b0003 | Vmax is the maximum rate in µmol/L/min |
| K_m | Michaelis constant | mM | original_definition | artifacts/publisher-source.xml#b0003 | Km is the Michaelis constant in mM |
| S | substrate concentration | mM | original_definition | artifacts/publisher-source.xml#b0003 | S is the substrate concentration in mM |
| k | rate constant | s−1 | original_definition | artifacts/publisher-source.xml#b0006 | The rate constant k follows the Arrhenius expression |
| A | pre-exponential factor | s−1 | original_definition | artifacts/publisher-source.xml#b0006 | A is the pre-exponential factor in s−1 |
| E_a | activation energy | J/mol | original_definition | artifacts/publisher-source.xml#b0006 | Ea is the activation energy in J/mol |
| R | gas constant | J mol−1 K−1 | original_definition | artifacts/publisher-source.xml#b0006 | R is the gas constant (8.314 J mol−1 K−1) |
| T | absolute temperature | K | original_definition | artifacts/publisher-source.xml#b0006 | T is the absolute temperature in K |

## 推导

### D1 Michaelis-Menten rate law from the steady-state approximation

- 结果公式：eq-mm；来源公式：['eq-mm']
- 边界/适用条件：initial velocity v0; steady state for [ES]; free substrate ≈ total substrate; not applicable to the Arrhenius relation Eq. 2.

| # | 步骤 | 依据（规则/假设/边界） |
|---|---|---|
| 1 | Scheme: E + S ⇌ ES (k1, k-1) and ES → E + P (k2). | standard enzyme-kinetics scheme; not stated in the source and recorded as assumption A1 |
| 2 | d[ES]/dt = k1[E][S] - (k-1 + k2)[ES] = 0, so k1[E][S] = (k-1 + k2)[ES]. | steady-state approximation A1 |
| 3 | v = k2[ES] and [E]T = [E] + [ES]; eliminate free [E] and [ES]. | rate definition and enzyme mass conservation |
| 4 | v = Vmax S / (Km + S), with Vmax = k2[E]T and Km = (k-1 + k2)/k1. | algebraic rearrangement; equals Eq. 1 with the lumped constants A2 |

假设：
- **A1**: steady-state approximation (d[ES]/dt = 0) under initial-velocity conditions ([P] ≈ 0). 
- **A2**: Vmax and Km denote the lumped constants as named in Eq. 1. 

备注：The source states Eq. 1 only; the four steps are the textbook derivation, labelled as assumptions rather than as source claims.

## 数值核验

| id | formula | 表达式 | 计算值 | 声明值 | 单位检查 | 判定 |
|---|---|---|---|---|---|---|
| N1 | eq-mm | V_max*S/(K_m+S) | 6.0 | 6.0 | ok | pass |
| N2 | eq-arr | A*exp(-E_a/(R*T)) | 17373.670060849625 | 17373.7 | ok | pass |


## 明确报告的结果与条件（claims）

| id | 陈述 | 值 | 单位 | 状态 | 来源 | 原文 |
|---|---|---|---|---|---|---|
| C1 | Fitted maximum rate was 10 µmol/L/min with Km = 2 mM at 298.15 K. | 10 | µmol/L/min | reported | artifacts/publisher-source.xml#b0008 | the fitted maximum rate was 10 µmol/L/min with Km = 2 mM at 298.15 K |

## 缺失、未覆盖与限制

- 限制：Synthetic self-check case: the article contains only two formula nodes and one reported metric.

## 来源

- `artifacts/notes.txt` (text, ok, text-read, 215 chars)
- `artifacts/publisher-source.xml` (xml, ok, xml-flatten, 647 chars)
- `artifacts/publisher-source.xml#eq-mm` (display formula)
- `artifacts/publisher-source.xml#eq-arr` (display formula)
