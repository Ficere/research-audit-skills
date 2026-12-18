# 可比性规则、整合边界与误判防护

## 门控维度

`workorder_summary.dimensions`（若 workorder 未给则默认 `task, metric, units, material,
pollutant, budget`）。常用字段语义：

| 维度 | 含义 | 取值示例（应尽量照原文） |
|---|---|---|
| `task` | 研究任务 | `degrade rhodamine B` / `remove methylene blue` |
| `dataset` | 数据集/来源 | `dataset A` |
| `material` | 材料/吸附剂/催化剂 | `TiO2` / `ZnO` |
| `pollutant` | 目标污染物/染料 | `rhodamine B` / `methylene blue` |
| `metric` | 指标名称 | `removal efficiency` / `adsorption capacity` / `residual concentration` |
| `units` | 指标单位 | `percent` / `mg/g` / `mg/L` |
| `budget` | 预算/成本口径 | `500 USD` |
| 其他 workorder 维度 | 按 workorder | 例如 `pH`、`temperature`、`dosage`（若在 fields 中） |

维度名来自 workorder；`workorder.py` 会把维度补进 `fields`，确保每个维度都有单元格可引用。

## 归一化与判定

1. 门控值 = 该文档该维度单元格的 `value`（若为空而 `unit` 有值则用 `unit`）。
2. 归一化：去首尾空白、压缩空白、转小写；再应用 workorder 的 `equivalence`/`aliases`
   （形如 `{"units": [["mg/L", "mg L-1"], ["percent", "%"]]}` 或 `{"units": {"mg l-1": "mg/l"}}`）。
3. 两篇文档在**所有**维度上 `status == reported` 且归一化值相等 → `comparable`；
   任何维度未报告 → 不合并（`not_comparable_unreported` / `unreported_groups`）；
   有维度不同 → `noncomparable`（列出差异维度；未报告维度也列出）。
4. 分组：按所有维度的归一化签名分组；全部门控报告的组且成员 ≥2 → `comparable_groups`
   （`G1, G2…`）；签名含未报告 → `unreported_groups`；单独一篇且门控全报告 → `noncomparable_singletons`
   （给出与其他文档的差异维度）。
5. 不做数值单位换算（`mg/L` 与 `µg/L` 不自动等价），除非 workorder 明确给出别名/等价。
   保守判定比错误合并安全。

## 整合边界

- 仅 `comparable_groups` 内做数值字段统计：`n, min, max, mean, std_population`（总体标准差），
  只统计同一数值字段、单位一致（或该字段无单位且组内一致）的 reported 值。
- 组内数值字段单位不一致或缺失 → 该字段 `pooled: false` 并给出 `reason` 与 `values`（不合并）。
- 文本字段（`conclusion`、`limitation` 等）只 `text_fields_side_by_side` 并列，不合并。
- 被排除的文档全部进入 `synthesis.excluded`：`noncomparable_singletons`（门控不同）与
  `unreported_groups`（门控未报告），并带原因；`pairwise_noncomparable` 列出每一对不可比原因。
- **不跨组**：不同组之间绝不合算；同一篇文档不会出现在两个可比组。

## 冲突与未报告

| 现象 | 处置 |
|---|---|
| 同一字段两处写法/数值不一致（摘要 vs 结论） | 选最明确/带具体条件的一处作为 `value` 并引文；在 `note` 说明另一处；无法判定 → `unclear` + 引文 |
| 同组两篇数值不同（92 vs 95） | 都保留为各自单元格；整合只给分布（n/min/max/mean/SD）；在 `answers`/`summary` 说明差异 |
| 结论方向相反 | 两篇 `conclusion` 保留原文；用门控（dataset/材料/指标/条件）解释差异；不要合并结论 |
| 门控未报告（如预算） | 不估算、不按常识补；`not_reported` + note；该文档不进入可比组 |
| workorder 列出但未提供文件 | `file_not_supplied`；矩阵自动 `not_reported` + note；`missing_documents` 与 `limitations` 保留 |
| 指标单位不同但看似可换算（`percent` vs `mg/L`） | 不可比（量纲不同）；不要通过改写 `units` 强行可比 |
| 不同数据集/染料/材料/污染物/预算 | 明确不可比；在报告与 answers 里说明差异来自哪些门控 |

## 误判/编造防护

| 风险 | 防护 | 位置 |
|---|---|---|
| 单元格没有来源 | reported/unclear 必须 `paragraph_id` + 逐字 `quote` | `build_matrix.py`、`validate_outputs.py` |
| 段落 id 编造/格式错误 | 逐格核对 `corpus.json` 段落表 | 同上 |
| 把未知写 0 | not_reported + value=0 → 报错 | 同上 |
| 漏单元格 | 文档 × 字段全覆盖校验 | 同上 |
| 单篇总结冒充多文档 | `single-paper summary` 错误（reported 文档 <2） | `validate_outputs.py` |
| 手改可比性/整合 | 校验器与重算结果逐项比较 | `validate_outputs.py` |
| 把不可比文档塞进组 | `pools noncomparable/unreported document` 错误 | `validate_outputs.py` |
| 跨文档结论只引 1 篇 | `cross_document: true` 需 ≥2 篇证据 | `validate_outputs.py` |
| 引文被改数字/单位 | 引文逐字（规范化空白后）匹配 | `build_matrix.py`、`validate_outputs.py` |
| 答案无证据 | 每条答案必须有 evidence 列表且可解析 | `validate_outputs.py` |
| 占位符/空话 | TODO/TBD 检测；answer ≥8 字 | 两者 |
