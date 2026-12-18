# 分析文件 schema 与校验规则

所有文件写在 `/app/work/`，字段名必须一致；未用字段可省略但必需字段不能缺。

## 1. equations.json

```json
{
  "case_id": "SELF-EQ-01",
  "status": "ok | partial | insufficient_evidence",
  "summary": "一句话总结（建议写）",
  "equations": [{
    "formula_id": "eq-mm",
    "latex": "v=\\frac{V_{\\mathrm{max}} \\cdot S}{K_{m}+S}",
    "explanation": "公式表达什么、量之间的关系（≥20 字）",
    "role": "rate law | definition | relation | ...",
    "notes": "适用条件/近似（可省）"
  }],
  "not_covered": [{"formula_id": "eq-9", "reason": "为什么未覆盖"}],
  "missing_evidence": ["无公式表示/无原始数据等缺失说明"],
  "limitations": ["方法与数据限制"],
  "derivations_note": "（仅在 derivations 为空时）为什么没有推导",
  "numeric_note": "（仅在无 numeric_checks 时）为什么无法数值核验"
}
```

校验：

- `formula_id` ∈ `formulas_raw.json`；重复/未知报错。
- `latex` 非空且通过 `check_latex_vs_mathml`：叶节点齐全且顺序一致、`\frac/\sqrt/\begin` 计数
  与源 MathML 相同、上下标数量不少于源、语义求值一致（变量切分不同时为 not_comparable）。
- `explanation` ≥20 字，无占位符（TODO/TBD/待补充）。
- 每个源公式必须在 `equations` 或在 `not_covered`（含 ≥8 字 `reason`）。
- 源公式数为 0：`equations` 必须为空、`missing_evidence` 非空、`status` 不得为 `ok`。
- `source_ref`（如写）必须等于 `formulas_raw.json` 中该节点的 `source_ref`。

## 2. symbols.json

```json
{"symbols": [{
  "symbol": "K_m",
  "name": "Michaelis constant",
  "unit": "mM",
  "range": "> 0（可省）",
  "definition": {
    "kind": "original_definition | context_inference | common_knowledge | not_defined_in_source",
    "source_ref": "artifacts/publisher-source.xml#b0003",
    "quote": "Km is the Michaelis constant in mM",
    "basis": "（context_inference/common_knowledge 必填）"
  },
  "notes": "（可省）"
}]}
```

- 符号原子来自 MathML：`msub/msubsup` 的 `mi` 基 + 下标（`V_max`、`K_m`、`E_a`），其余 `mi`
  单独成原子；函数名（`exp`/`sin`/`log`…）、数字、运算符不算符号。
- 覆盖率：被覆盖公式的每个符号原子都必须有一行（下划线与大小写敏感；大小写不同只给 warning，
  但建议精确）。
- 每行：`name` 非空；`unit` 必须是非空字符串（原文无单位写 `not_reported`）；同符号不可重复。
- `original_definition`：`source_ref` 可解析 + `quote` 逐字可查。
- `context_inference`：`source_ref` 可解析 + `basis` ≥8 字（`quote` 如写也须可查）。
- `common_knowledge`：`basis` ≥8 字；不得把常识说成原文定义。
- `not_defined_in_source`：`basis`/`note` ≥8 字。
- 所有文字字段不得含 TODO/TBD/待补充 等占位符。

## 3. derivations.json

```json
{
  "derivations": [{
    "id": "D1",
    "title": "推导标题",
    "result_formula_id": "eq-mm",
    "source_formula_ids": ["eq-mm"],
    "steps": [{
      "n": 1,
      "statement": "这一步的公式/等式（≥8 字）",
      "justification": "依据：规则/假设/边界（≥8 字）",
      "uses": ["A1", "eq-mm"]
    }],
    "assumptions": [{
      "id": "A1", "text": "假设内容（≥8 字）",
      "evidence": {"source_ref": "…", "quote": "…（可选）"}
    }],
    "boundary_conditions": "适用边界；无则写 none: algebraic identity",
    "status": "verified | plausible_unverified | insufficient_evidence",
    "notes": "（可省）"
  }],
  "derivations_note": "（当 derivations 为空且源有公式时必填）"
}
```

- `result_formula_id`、`source_formula_ids` ∈ 源公式；`uses` ∈ 源公式 ∪ 本推导假设 id ∪ result。
- 每步必须有 `statement` 与 `justification`；`steps` 非空。
- 假设 id 唯一、`text` 非空；带 `evidence.source_ref` 的必须可解析、`quote` 可查。
- `boundary_conditions` 必须显式（字符串非空或列表非空）。
- 源无公式：`derivations` 为空，`derivations_note` 说明无法推导（不得编造公式或步骤）。

## 4. numeric_checks.json

```json
{"checks": [{
  "id": "N1", "formula_id": "eq-mm",
  "expression": "V_max*S/(K_m+S)",
  "latex": "v=\\frac{V_{\\mathrm{max}} \\cdot S}{K_{m}+S}",
  "variables": {"V_max": {"value": 10.0, "unit": "µmol/L/min"}, "S": {"value": 3.0, "unit": "mM"}, "K_m": {"value": 2.0, "unit": "mM"}},
  "derived_unit": "µmol/L/min",
  "claimed_result": 6.0, "claimed_unit": "µmol/L/min",
  "rel_tol": 0.005,
  "expected_verdict": "pass | mismatch | unverifiable | error",
  "verified": true,
  "note": "数据来源/代入依据（示意值必须说明）"
}]}
```

- 优先 `expression`（显式 `*`）；`latex` 会自动转 Python，但相邻单字母乘积（`RT`）会成为一个
  变量名，需写成 `R\cdot T` 或使用 `expression`。取 `=` 右侧求值；`[S]` 视作 `S`。
- 允许函数：sin, cos, tan, asin, acos, atan, sinh, cosh, tanh, exp, log, ln, log10, log2, sqrt,
  abs, max, min, pow；常量 pi, e, tau。不支持求和/积分/矩阵（写进 `numeric_note`）。
- 重算 `verdict`：`pass`（数值在容差内且单位 ok/未提供）｜`pass_value_only`（数值对、单位不可比）｜
  `value_mismatch`｜`unit_mismatch`（维度不同或换算后数值不符）｜`unverifiable`（缺 claimed_result）｜
  `error`（表达式/变量错误）。
- 校验：`expected_verdict` 必须与重算类别一致（pass / mismatch / unverifiable / error）；
  `verified: true` 但重算非 pass → 报错；`error` → 报错；`mismatch` 类会进入 `discrepancies` 并在
  报告中列明（合法发现，不算校验失败）。
- 源无公式：`checks` 必须为空。

## 5. claims.json（明确报告的指标与条件）

```json
{"claims": [{
  "id": "C1",
  "statement": "Fitted maximum rate was 10 µmol/L/min with Km = 2 mM at 298.15 K.",
  "value": 10, "unit": "µmol/L/min", "condition": "assay conditions; 298.15 K",
  "status": "reported | derived | unverifiable | not_reported",
  "source_ref": "artifacts/publisher-source.xml#b0004",
  "quote": "the fitted maximum rate was 10 µmol/L/min with Km = 2 mM at 298.15 K",
  "reason": "（unverifiable 必填）", "note": "（not_reported 必填）"
}]}
```

- `reported`/`derived`：`source_ref` 可解析 + `quote` 逐字可查（`derived` 还应说明推导依据）。
- `unverifiable`：必须写 `reason`；`not_reported`：必须写 `note`。
- 未知值禁止写 0：`value` 用 `null`，配 `status`/`reason`。
- claims 不要求覆盖全部原文，只记录任务相关的明确指标/条件与无法判断项。
